from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from contracts.schemas import ScenarioConfig, SweepConfig
from economic_explorer.olap import DuckDBExplorer
from economic_scenario.runner import run_experiment_sweep
from scenario_generator.generator import generate_t0_state


class ABMSFCClient:
    def prepare_t0(self, config: ScenarioConfig, t0_dir: Path, seed_t0: int | None = None) -> Path:
        t0_path, _ = generate_t0_state(config=config, out_dir=t0_dir, seed_override=seed_t0)
        return t0_path

    def run_sweep(self, base_config: ScenarioConfig, sweep_config: SweepConfig, out_dir: Path, master_seed: int, t0_dir: Path | None = None) -> Path:
        return run_experiment_sweep(base_config=base_config, sweep_config=sweep_config, out_dir=out_dir, master_seed=master_seed, t0_dir=t0_dir)

    def query_bands(self, results_dir: Path, metric: str = "gdp") -> List[Dict[str, Any]]:
        return DuckDBExplorer(results_dir).query_monte_carlo_bands(metric=metric)
