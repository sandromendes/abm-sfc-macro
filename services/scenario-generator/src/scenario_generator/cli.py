from __future__ import annotations

import argparse
import json
from pathlib import Path

from contracts.schemas import ScenarioConfig
from scenario_generator.generator import generate_t0_state


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic t0 state for ABM+SFC.")
    parser.add_argument("--config", type=Path, required=True, help="Path to scenario JSON config.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for t0 artifacts.")
    parser.add_argument("--seed-t0", type=int, default=None, help="Optional override for seed_t0.")
    args = parser.parse_args()

    raw = json.loads(args.config.read_text(encoding="utf-8"))
    cfg = ScenarioConfig(**raw)
    t0_path, cfg_path = generate_t0_state(cfg, args.out_dir, seed_override=args.seed_t0)
    print(f"Generated t0 state: {t0_path} and {cfg_path}")


if __name__ == "__main__":
    main()
