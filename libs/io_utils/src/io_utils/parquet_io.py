from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence

import pyarrow as pa
import pyarrow.parquet as pq


class PairedResultLike(Protocol):
    scenario_id: str
    replica_idx: int
    replica_seed: int
    traj_full: Any
    decomposed_series: List[Dict[str, float]]


class ExperimentBundleLike(Protocol):
    experiment_id: str
    paired_results: Sequence[PairedResultLike]
    metadata: Dict[str, Any]


def write_table_atomic(table: pa.Table, target_path: Path, compression: str = "zstd") -> Path:
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f".{target_path.stem}.tmp{target_path.suffix}")
    pq.write_table(table, tmp_path, compression=compression)
    tmp_path.replace(target_path)
    return target_path


def write_json_atomic(payload: Dict[str, Any], target_path: Path) -> Path:
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f".{target_path.stem}.tmp{target_path.suffix}")
    tmp_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    tmp_path.replace(target_path)
    return target_path


def infer_schema_from_rows(rows: Sequence[Dict[str, Any]]) -> pa.Schema:
    """Infere um schema PyArrow estável a partir de uma amostra de linhas."""
    if not rows:
        return pa.schema([])
    sample = pa.Table.from_pylist(list(rows[: min(len(rows), 50)]))
    fields: List[pa.Field] = []
    for field in sample.schema:
        if pa.types.is_integer(field.type):
            fields.append(pa.field(field.name, pa.float64()))
        else:
            fields.append(field)
    return pa.schema(fields)


class StreamingParquetSink:
    """
    Streams row-dictionaries into Parquet files without accumulating full
    Monte Carlo trajectories in memory.
    """

    def __init__(
        self,
        file_path: Path,
        schema: Optional[pa.Schema] = None,
        compression: str = "zstd",
        flush_batch_size: int = 250,
    ) -> None:
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema = schema
        self.compression = compression
        self._writer: Optional[pq.ParquetWriter] = None
        self._buffer: List[Dict[str, Any]] = []
        self._flush_batch_size = max(1, int(flush_batch_size))

    def append(self, row: Dict[str, Any]) -> None:
        self._buffer.append(row)
        if len(self._buffer) >= self._flush_batch_size:
            self.flush()

    def extend(self, rows: Sequence[Dict[str, Any]]) -> None:
        if not rows:
            return
        self._buffer.extend(rows)
        if len(self._buffer) >= self._flush_batch_size:
            self.flush()

    def flush(self) -> None:
        if not self._buffer:
            return
        if self.schema is None:
            self.schema = infer_schema_from_rows(self._buffer)
        table = pa.Table.from_pylist(self._buffer, schema=self.schema)
        if self._writer is None:
            self._writer = pq.ParquetWriter(
                self.file_path, schema=self.schema, compression=self.compression
            )
        self._writer.write_table(table)
        self._buffer.clear()

    def close(self) -> None:
        try:
            self.flush()
        finally:
            if self._writer is not None:
                self._writer.close()
                self._writer = None

    def __enter__(self) -> "StreamingParquetSink":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


def write_experiment_bundle(
    bundle: ExperimentBundleLike,
    output_dir: Path,
    compression: str = "zstd",
    metrics_schema: Optional[pa.Schema] = None,
    snapshots_schema: Optional[pa.Schema] = None,
) -> Dict[str, str]:
    """
    Conector compatível com MonteCarloRunner.bind_artifact_writer(...).
    Grava metrics.parquet, snapshots.parquet (quando houver) e metadata.json.
    """
    exp_dir = Path(output_dir) / str(bundle.experiment_id)
    exp_dir.mkdir(parents=True, exist_ok=True)

    metrics_path = exp_dir / "metrics.parquet"
    snapshots_path = exp_dir / "snapshots.parquet"
    metadata_path = exp_dir / "metadata.json"

    has_snapshots = any(
        bool(getattr(res.traj_full, "snapshots", None)) for res in bundle.paired_results
    )

    with StreamingParquetSink(
        metrics_path, schema=metrics_schema, compression=compression
    ) as metrics_sink:
        snapshots_ctx = (
            StreamingParquetSink(
                snapshots_path, schema=snapshots_schema, compression=compression
            )
            if has_snapshots
            else None
        )
        try:
            for res in bundle.paired_results:
                for row in res.decomposed_series:
                    enriched_row: Dict[str, Any] = {
                        "experiment_id": str(bundle.experiment_id),
                        "scenario_id": str(res.scenario_id),
                        "replica_idx": int(res.replica_idx),
                        "replica_seed": int(res.replica_seed),
                        **row,
                    }
                    metrics_sink.append(enriched_row)

                if snapshots_ctx is not None:
                    for snap in getattr(res.traj_full, "snapshots", []) or []:
                        enriched_snap: Dict[str, Any] = {
                            "experiment_id": str(bundle.experiment_id),
                            "scenario_id": str(res.scenario_id),
                            "replica_idx": int(res.replica_idx),
                            "replica_seed": int(res.replica_seed),
                            **snap,
                        }
                        snapshots_ctx.append(enriched_snap)
        finally:
            if snapshots_ctx is not None:
                snapshots_ctx.close()

    artifacts: Dict[str, str] = {
        "metrics_parquet": str(metrics_path),
        "metadata_json": str(metadata_path),
    }
    if has_snapshots and snapshots_path.exists():
        artifacts["snapshots_parquet"] = str(snapshots_path)

    enriched_metadata = {
        **dict(bundle.metadata),
        "artifacts": artifacts,
    }
    write_json_atomic(enriched_metadata, metadata_path)
    return artifacts