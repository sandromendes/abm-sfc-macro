from __future__ import annotations

from pathlib import Path

from contracts.schemas import ScenarioConfig, ShockSpec, SweepConfig
from economic_explorer.olap import DuckDBExplorer
from economic_scenario.runner import run_experiment_sweep
from scenario_generator.generator import generate_t0_state


def test_end_to_end_t0_sim_parquet_duckdb(tmp_path: Path) -> None:
    cfg = ScenarioConfig(n_households=80, n_firms=12, months=6, seed_t0=12)
    t0_dir = tmp_path / "t0"
    generate_t0_state(cfg, t0_dir)

    sweep = SweepConfig(
        experiment_id="exp_e2e",
        n_seeds=3,
        max_workers=1,
        snapshot_every_n_months=3,
        scenarios=[
            ShockSpec(scenario_id="baseline"),
            ShockSpec(scenario_id="fiscal_boost", transfer_shock=0.2, wage_shock=0.05),
        ],
    )
    res_dir = run_experiment_sweep(cfg, sweep, tmp_path / "results", master_seed=2026, t0_dir=t0_dir)
    explorer = DuckDBExplorer(res_dir)

    bands = explorer.query_monte_carlo_bands(metric="gdp")
    assert len(bands) == 12  # 2 scenarios * 6 months
    for row in bands:
        assert row["p10"] <= row["p50"] <= row["p90"]

    impacts = explorer.query_impact_decomposition()
    assert len(impacts) == 2

    audit = explorer.query_sfc_audit()
    assert audit["is_fully_balanced"] is True
