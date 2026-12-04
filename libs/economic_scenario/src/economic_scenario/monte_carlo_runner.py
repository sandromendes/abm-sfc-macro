from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from contracts.execution_mode import ExecutionModeConfig
from economic_scenario.impact_decomposer import ImpactDecomposer, PairedDecompositionResult
from io_utils.parquet_io import write_experiment_bundle
from io_utils.seed_registry import SeedMap, SeedRegistry
from sfc_core.simulation_engine import SimulationEngine


@dataclass
class ExperimentRunBundle:
    """Saída consolidada do MonteCarloRunner pronta para persistência e auditoria."""

    experiment_id: str
    seed_map: SeedMap
    paired_results: list[PairedDecompositionResult]
    metadata: dict[str, Any]


ArtifactWriterConnector = Callable[[ExperimentRunBundle], dict[str, str]]


class MonteCarloRunner:
    """Orquestra sementes CRN, decomposição de impacto e exportação de artefatos."""

    def __init__(
        self,
        engine: SimulationEngine | None = None,
        execution_config: ExecutionModeConfig | None = None,
        artifact_writer: ArtifactWriterConnector | None = None,
        metrics_to_decompose: tuple[str, ...] = ("gdp",),
    ) -> None:
        self.execution_config = execution_config or ExecutionModeConfig()
        self.engine = engine or SimulationEngine(
            sfc_tolerance=self.execution_config.sfc_tolerance
        )
        self.decomposer = ImpactDecomposer(
            engine=self.engine,
            execution_config=self.execution_config,
            metrics_to_decompose=metrics_to_decompose,
        )
        self._artifact_writer = artifact_writer

    def bind_artifact_writer(self, writer: ArtifactWriterConnector) -> None:
        """Conecta gravador externo para metrics.parquet, snapshots.parquet e metadata.json."""
        self._artifact_writer = writer

    def bind_parquet_output(
        self,
        output_dir: Path | str,
        compression: str = "zstd",
    ) -> None:
        """Conecta a gravação atômica em Parquet/JSON via io_utils.parquet_io."""
        target_dir = Path(output_dir)
        self._artifact_writer = lambda bundle: write_experiment_bundle(
            bundle,
            output_dir=target_dir,
            compression=compression,
        )

    @staticmethod
    def _materialize_scenario_config(
        base_config: dict[str, Any], scenario_spec: dict[str, Any]
    ) -> dict[str, Any]:
        cfg = copy.deepcopy(base_config)
        scn_id = str(scenario_spec.get("scenario_id", "scn_custom"))
        cfg["scenario_id"] = scn_id
        cfg["scenario_name"] = str(scenario_spec.get("name", scn_id))

        overrides = scenario_spec.get("overrides", {})
        if isinstance(overrides, dict):
            for dot_path, val in overrides.items():
                parts = dot_path.split(".")
                target = cfg
                for part in parts[:-1]:
                    if part not in target or not isinstance(target[part], dict):
                        target[part] = {}
                    target = target[part]
                target[parts[-1]] = copy.deepcopy(val)
        return cfg

    def run_experiment(
        self,
        base_config: dict[str, Any],
        scenarios: list[dict[str, Any]] | None = None,
        t0_state: dict[str, Any] | None = None,
    ) -> ExperimentRunBundle:
        experiment_id = str(base_config.get("experiment_id", "exp_macro_sfc"))
        master_seed = int(base_config.get("master_seed", 20261201))
        replicates = int(base_config.get("replicates_per_scenario", 10))

        scenario_list = (
            list(scenarios)
            if scenarios is not None
            else list(base_config.get("scenarios", []))
        )
        baseline_id = str(base_config.get("baseline_scenario_id", "scn_baseline"))
        counterfactual_specs = [
            s for s in scenario_list if str(s.get("scenario_id", "")) != baseline_id
        ]
        if not counterfactual_specs and scenario_list:
            counterfactual_specs = scenario_list

        scenario_ids = [
            str(s.get("scenario_id", f"scn_{idx}"))
            for idx, s in enumerate(counterfactual_specs, start=1)
        ] or ["scn_counterfactual"]

        seed_registry = SeedRegistry(
            master_seed=master_seed,
            pairing_mode=self.execution_config.seed_pairing_mode,
        )
        seed_map = seed_registry.build_seed_map(
            master_seed=master_seed,
            scenarios=scenario_ids,
            replicates=replicates,
        )

        paired_results: list[PairedDecompositionResult] = []
        max_identity_err = 0.0
        max_sfc_imbalance = 0.0
        total_sfc_violations = 0

        for spec in counterfactual_specs:
            theta_k = self._materialize_scenario_config(base_config, spec)
            scn_id = str(theta_k["scenario_id"])

            for m in range(1, replicates + 1):
                seed_m = seed_registry.get_replica_seed(m, scenario_id=scn_id)
                res = self.decomposer.run_paired_replica(
                    theta_0=base_config,
                    theta_k=theta_k,
                    seed_m=seed_m,
                    t0_state=t0_state,
                    replica_idx=m,
                )
                paired_results.append(res)
                if res.max_identity_error > max_identity_err:
                    max_identity_err = res.max_identity_error

                for traj in (
                    res.traj_base,
                    res.traj_direct,
                    res.traj_indirect,
                    res.traj_full,
                ):
                    if traj.sfc_max_abs_imbalance > max_sfc_imbalance:
                        max_sfc_imbalance = traj.sfc_max_abs_imbalance
                    total_sfc_violations += traj.sfc_violations_count

        metadata: dict[str, Any] = {
            "experiment_id": experiment_id,
            "t0_id": base_config.get("t0_id"),
            "seed_t0": base_config.get("seed_t0"),
            "master_seed": master_seed,
            "replicates_per_scenario": replicates,
            "seed_pairing_mode": self.execution_config.seed_pairing_mode.value,
            "decomposition_method": "NESTED_COUNTERFACTUAL_CHANNELS_V1",
            "decomposition_max_identity_error": max_identity_err,
            "sfc_max_abs_imbalance": max_sfc_imbalance,
            "sfc_violations_count": total_sfc_violations,
            "seed_map": seed_map.to_dict(),
        }

        bundle = ExperimentRunBundle(
            experiment_id=experiment_id,
            seed_map=seed_map,
            paired_results=paired_results,
            metadata=metadata,
        )

        if self._artifact_writer is not None:
            self._artifact_writer(bundle)

        return bundle