from __future__ import annotations

from pathlib import Path
import json
import pyarrow.parquet as pq

from contracts.schemas import ScenarioConfig, ShockSpec, SweepConfig
from economic_engine.engine import InMemoryABMSFCEngine
from economic_scenario.runner import run_experiment_sweep
from io_utils.seeds import derive_scenario_seeds
from scenario_generator.generator import generate_t0_state


def test_sfc_zero_sum_across_months() -> None:
    cfg = ScenarioConfig(n_households=120, n_firms=18, months=12, seed_t0=101)
    shock = ShockSpec(scenario_id="stress_shock", wage_shock=0.15, transfer_shock=0.4, interest_rate_delta=0.01, productivity_shock=-0.05)
    engine = InMemoryABMSFCEngine(config=cfg, shock=shock, seed=202)
    for m in range(1, cfg.months + 1):
        out = engine.step(m)
        assert out.sfc_is_balanced, f"SFC imbalance at month {m}: {out.sfc_imbalance}"
        assert out.sfc_imbalance <= 1e-8


def test_seed_derivation_and_reproducibility(tmp_path: Path) -> None:
    s1 = derive_scenario_seeds(master_seed=999, scenario_ids=["base", "shock"], n_seeds=4)
    s2 = derive_scenario_seeds(master_seed=999, scenario_ids=["base", "shock"], n_seeds=4)
    assert s1 == s2

    cfg = ScenarioConfig(n_households=60, n_firms=9, months=4, seed_t0=77)
    t0_dir = tmp_path / "t0"
    generate_t0_state(cfg, t0_dir)

    sweep = SweepConfig(
        experiment_id="exp_repro_test",
        n_seeds=2,
        max_workers=1,
        snapshot_every_n_months=2,
        scenarios=[ShockSpec(scenario_id="base")],
    )
    out_a = run_experiment_sweep(cfg, sweep, tmp_path / "run_a", master_seed=555, t0_dir=t0_dir)
    out_b = run_experiment_sweep(cfg, sweep, tmp_path / "run_b", master_seed=555, t0_dir=t0_dir)

    tbl_a = pq.read_table(out_a / "metrics.parquet")
    tbl_b = pq.read_table(out_b / "metrics.parquet")
    assert tbl_a.to_pydict() == tbl_b.to_pydict()
    meta = json.loads((out_a / "metadata.json").read_text(encoding="utf-8"))
    assert meta["sfc_max_abs_imbalance"] <= 1e-8
