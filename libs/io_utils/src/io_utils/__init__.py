from __future__ import annotations

from collections.abc import Iterable
import numpy as np

from .parquet_io import StreamingParquetSink, write_table_atomic
from .seed_registry import SeedMap, SeedRegistry, SubstreamRNGPool


def make_rng(seed: int) -> np.random.Generator:
    """Cria um gerador PCG64 determinístico a partir de uma semente."""
    return np.random.Generator(np.random.PCG64(int(seed)))


class _SeedMapDict(dict[str, list[int]]):
    """Dicionário de sementes por cenário compatível com Pydantic e PyArrow int64."""

    _MAX_INT64 = (1 << 63) - 1

    def __init__(self, seed_map: SeedMap) -> None:
        formatted: dict[str, list[int]] = {}
        for scn_id in seed_map.scenario_ids:
            replica_dict = seed_map.paired_scenario_replica_seeds.get(scn_id, {})
            ordered_seeds = [
                int(replica_dict[idx]) & self._MAX_INT64 or 1
                for idx in sorted(replica_dict.keys())
            ]
            formatted[scn_id] = ordered_seeds
        super().__init__(formatted)
        self._seed_map = seed_map

    def to_dict(self) -> dict[str, object]:
        return self._seed_map.to_dict()


def derive_scenario_seeds(
    master_seed: int,
    replicates: int | None = None,
    scenarios: Iterable[str] | None = None,
    *,
    n_seeds: int | None = None,
    scenario_ids: Iterable[str] | None = None,
) -> _SeedMapDict:
    """Deriva mapa determinístico de sementes usando SeedRegistry."""
    resolved_replicates = (
        n_seeds if n_seeds is not None else (replicates if replicates is not None else 30)
    )
    raw_scenarios = (
        scenario_ids
        if scenario_ids is not None
        else (scenarios if scenarios is not None else ("scn_baseline",))
    )
    scenario_tuple = tuple(raw_scenarios) or ("scn_baseline",)

    registry = SeedRegistry(master_seed=int(master_seed))
    seed_map = registry.build_seed_map(
        master_seed=int(master_seed),
        scenarios=scenario_tuple,
        replicates=int(resolved_replicates),
    )
    return _SeedMapDict(seed_map)