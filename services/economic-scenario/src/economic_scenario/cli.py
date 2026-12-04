from __future__ import annotations

import argparse
import json
from pathlib import Path

from contracts.schemas import ScenarioConfig, SweepConfig
from economic_scenario.runner import run_experiment_sweep


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Monte Carlo scenario sweep for ABM+SFC.")
    parser.add_argument("--t0-dir", type=Path, required=True, help="Directory containing config.json and t0 parquet.")
    parser.add_argument("--sweep", type=Path, required=True, help="Path to sweep JSON configuration.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for experiment results.")
    parser.add_argument("--master-seed", type=int, default=202601, help="Master seed for SeedSequence.")
    args = parser.parse_args()

    cfg = ScenarioConfig(**json.loads((args.t0_dir / "config.json").read_text(encoding="utf-8")))
    sweep = SweepConfig(**json.loads(args.sweep.read_text(encoding="utf-8")))
    out = run_experiment_sweep(base_config=cfg, sweep_config=sweep, out_dir=args.out_dir, master_seed=args.master_seed, t0_dir=args.t0_dir)
    print(f"Experiment completed and persisted to: {out}")


if __name__ == "__main__":
    main()
