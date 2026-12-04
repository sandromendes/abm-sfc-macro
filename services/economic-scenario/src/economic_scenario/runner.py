from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from contracts.schemas import ExperimentMetadata, METRICS_SCHEMA, SNAPSHOTS_SCHEMA, ScenarioConfig, ShockSpec, SweepConfig
from economic_engine.engine import InMemoryABMSFCEngine
from io_utils.parquet_io import StreamingParquetSink
from io_utils.seeds import derive_scenario_seeds


def _execute_single_trajectory(args: Tuple[Dict[str, Any], Dict[str, Any], int, str | None, str, int]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], float]:
    cfg_dict, shock_dict, seed, t0_dir_str, experiment_id, snap_every = args
    cfg = ScenarioConfig(**cfg_dict)
    shock = ShockSpec(**shock_dict)
    t0_path = Path(t0_dir_str) if t0_dir_str else None
    engine = InMemoryABMSFCEngine(config=cfg, shock=shock, seed=seed, t0_dir=t0_path)

    metric_rows: List[Dict[str, Any]] = []
    snap_rows: List[Dict[str, Any]] = []
    max_imb = 0.0

    for m in range(1, cfg.months + 1):
        out = engine.step(m)
        if out.sfc_imbalance > max_imb:
            max_imb = out.sfc_imbalance
        metric_rows.append({
            "experiment_id": experiment_id,
            "scenario_id": shock.scenario_id,
            "seed": int(seed),
            "month": int(m),
            "gdp": float(out.gdp),
            "consumption": float(out.consumption),
            "government_spending": float(out.government_spending),
            "price_index": float(out.price_index),
            "inflation_mom": float(out.inflation_mom),
            "unemployment_rate": float(out.unemployment_rate),
            "informality_rate": float(out.informality_rate),
            "wage_bill": float(out.wage_bill),
            "fiscal_balance": float(out.fiscal_balance),
            "impact_direct": float(out.impact_direct),
            "impact_indirect": float(out.impact_indirect),
            "impact_induced": float(out.impact_induced),
            "sfc_imbalance": float(out.sfc_imbalance),
            "sfc_is_balanced": bool(out.sfc_is_balanced),
        })
        if m % snap_every == 0 or m == cfg.months:
            for snap in out.sector_snapshots:
                snap_rows.append({
                    "experiment_id": experiment_id,
                    "scenario_id": shock.scenario_id,
                    "seed": int(seed),
                    "month": int(m),
                    "sector": str(snap["sector"]),
                    "size_class": str(snap["size_class"]),
                    "firm_count": int(snap["firm_count"]),
                    "total_revenue": float(snap["total_revenue"]),
                    "total_cash": float(snap["total_cash"]),
                    "total_debt": float(snap["total_debt"]),
                    "total_inventory": float(snap["total_inventory"]),
                    "avg_household_cash": float(snap["avg_household_cash"]),
                })

    return metric_rows, snap_rows, max_imb


def run_experiment_sweep(
    base_config: ScenarioConfig,
    sweep_config: SweepConfig,
    out_dir: Path,
    master_seed: int = 202601,
    t0_dir: Path | None = None,
) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scenario_ids = [s.scenario_id for s in sweep_config.scenarios]
    seed_map = derive_scenario_seeds(master_seed=master_seed, scenario_ids=scenario_ids, n_seeds=sweep_config.n_seeds)

    tasks = []
    cfg_dict = base_config.model_dump()
    t0_str = str(t0_dir) if t0_dir is not None else None
    for shock in sweep_config.scenarios:
        for s in seed_map[shock.scenario_id]:
            tasks.append((cfg_dict, shock.model_dump(), s, t0_str, sweep_config.experiment_id, sweep_config.snapshot_every_n_months))

    metrics_path = out_dir / "metrics.parquet"
    snaps_path = out_dir / "snapshots.parquet"
    global_max_imbalance = 0.0

    with StreamingParquetSink(metrics_path, METRICS_SCHEMA) as m_sink, StreamingParquetSink(snaps_path, SNAPSHOTS_SCHEMA) as s_sink:
        if sweep_config.max_workers > 1 and len(tasks) > 1:
            try:
                with ProcessPoolExecutor(max_workers=sweep_config.max_workers) as pool:
                    for m_rows, s_rows, max_imb in pool.map(_execute_single_trajectory, tasks):
                        m_sink.extend(m_rows)
                        s_sink.extend(s_rows)
                        if max_imb > global_max_imbalance:
                            global_max_imbalance = max_imb
            except Exception:
                # Fallback sequential execution if process pool is restricted in sandbox
                for t in tasks:
                    m_rows, s_rows, max_imb = _execute_single_trajectory(t)
                    m_sink.extend(m_rows)
                    s_sink.extend(s_rows)
                    if max_imb > global_max_imbalance:
                        global_max_imbalance = max_imb
        else:
            for t in tasks:
                m_rows, s_rows, max_imb = _execute_single_trajectory(t)
                m_sink.extend(m_rows)
                s_sink.extend(s_rows)
                if max_imb > global_max_imbalance:
                    global_max_imbalance = max_imb

    meta = ExperimentMetadata(
        experiment_id=sweep_config.experiment_id,
        seed_t0=base_config.seed_t0,
        master_seed=master_seed,
        n_households=base_config.n_households,
        n_firms=base_config.n_firms,
        months=base_config.months,
        n_seeds=sweep_config.n_seeds,
        scenarios=scenario_ids,
        seed_map=seed_map,
        sfc_max_abs_imbalance=global_max_imbalance,
    )
    meta_path = out_dir / "metadata.json"
    meta_path.write_text(json.dumps(meta.model_dump(), indent=2), encoding="utf-8")
    return out_dir
