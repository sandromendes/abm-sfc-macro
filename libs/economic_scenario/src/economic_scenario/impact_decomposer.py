from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from contracts.execution_mode import DecompositionLockMode, ExecutionModeConfig
from io_utils.seed_registry import SubstreamRNGPool
from sfc_core.simulation_engine import (
    ChannelLockContext,
    SimulationEngine,
    TrajectoryOutput,
)


@dataclass
class PairedDecompositionResult:
    """Resultado completo de uma réplica pareada com decomposição de impacto."""

    scenario_id: str
    replica_idx: int
    replica_seed: int
    traj_base: TrajectoryOutput
    traj_direct: TrajectoryOutput
    traj_indirect: TrajectoryOutput
    traj_full: TrajectoryOutput
    decomposed_series: list[dict[str, float]]
    max_identity_error: float


class ImpactDecomposer:
    """Calcula a decomposição aditiva direto/indireto/induzido por réplica pareada."""

    def __init__(
        self,
        engine: SimulationEngine,
        execution_config: ExecutionModeConfig | None = None,
        metrics_to_decompose: tuple[str, ...] = ("gdp",),
    ) -> None:
        self.engine = engine
        self.config = execution_config or ExecutionModeConfig()
        self.metrics_to_decompose = metrics_to_decompose

    def run_paired_replica(
        self,
        theta_0: dict[str, Any],
        theta_k: dict[str, Any],
        seed_m: int,
        t0_state: dict[str, Any] | None = None,
        replica_idx: int = 1,
    ) -> PairedDecompositionResult:
        cfg_base = copy.deepcopy(theta_0)
        cfg_shock = copy.deepcopy(theta_k)
        scenario_id = str(
            cfg_shock.get("scenario_id")
            or cfg_shock.get("experiment_id")
            or "scn_shock"
        )

        # [1] Linha de base theta_0 (sem trava)
        pool_0 = SubstreamRNGPool.from_execution_config(seed_m, self.config)
        traj_base = self.engine.run(cfg_base, t0_state=t0_state, rng_pool=pool_0, lock=None)

        # [2] Canal Direto theta_k -> y^(1)
        lock_direct = ChannelLockContext.create(
            DecompositionLockMode.DIRECT_ONLY, reference_trajectory=traj_base
        )
        pool_1 = SubstreamRNGPool.from_execution_config(seed_m, self.config)
        traj_direct = self.engine.run(
            cfg_shock, t0_state=t0_state, rng_pool=pool_1, lock=lock_direct
        )

        # [3] Canal Indireto (IO) theta_k -> y^(2)
        lock_indirect = ChannelLockContext.create(
            DecompositionLockMode.DIRECT_AND_IO, reference_trajectory=traj_base
        )
        pool_2 = SubstreamRNGPool.from_execution_config(seed_m, self.config)
        traj_indirect = self.engine.run(
            cfg_shock, t0_state=t0_state, rng_pool=pool_2, lock=lock_indirect
        )

        # [4] Trajetória Completa theta_k -> y_k (todos os canais ativos)
        pool_k = SubstreamRNGPool.from_execution_config(seed_m, self.config)
        traj_full = self.engine.run(cfg_shock, t0_state=t0_state, rng_pool=pool_k, lock=None)

        decomposed_series, max_err = self._compute_telescopic_deltas(
            scenario_id=scenario_id,
            replica_idx=replica_idx,
            replica_seed=seed_m,
            traj_base=traj_base,
            traj_direct=traj_direct,
            traj_indirect=traj_indirect,
            traj_full=traj_full,
        )

        return PairedDecompositionResult(
            scenario_id=scenario_id,
            replica_idx=replica_idx,
            replica_seed=seed_m,
            traj_base=traj_base,
            traj_direct=traj_direct,
            traj_indirect=traj_indirect,
            traj_full=traj_full,
            decomposed_series=decomposed_series,
            max_identity_error=max_err,
        )

    def _compute_telescopic_deltas(
        self,
        *,
        scenario_id: str,
        replica_idx: int,
        replica_seed: int,
        traj_base: TrajectoryOutput,
        traj_direct: TrajectoryOutput,
        traj_indirect: TrajectoryOutput,
        traj_full: TrajectoryOutput,
    ) -> tuple[list[dict[str, float]], float]:
        n_months = min(
            len(traj_base.monthly_metrics),
            len(traj_direct.monthly_metrics),
            len(traj_indirect.monthly_metrics),
            len(traj_full.monthly_metrics),
        )
        rows: list[dict[str, float]] = []
        max_err = 0.0

        for i in range(n_months):
            m0 = traj_base.monthly_metrics[i]
            m1 = traj_direct.monthly_metrics[i]
            m2 = traj_indirect.monthly_metrics[i]
            mk = traj_full.monthly_metrics[i]
            month_val = float(mk.get("month", float(i + 1)))

            row: dict[str, float] = {
                "replica": float(replica_idx),
                "replica_seed": float(replica_seed),
                "month": month_val,
            }
            for metric_name in self.metrics_to_decompose:
                y0 = float(m0.get(metric_name, 0.0))
                y1 = float(m1.get(metric_name, 0.0))
                y2 = float(m2.get(metric_name, 0.0))
                yk = float(mk.get(metric_name, 0.0))

                dy_total = yk - y0
                dy_direct = y1 - y0
                dy_indirect = y2 - y1
                dy_induced = yk - y2

                reconstructed = dy_direct + dy_indirect + dy_induced
                err = abs(dy_total - reconstructed)
                if err > max_err:
                    max_err = err

                if err > self.config.decomposition_identity_tol:
                    raise RuntimeError(
                        f"Violação da identidade telescópica em {scenario_id} "
                        f"(réplica={replica_idx}, mês={month_val}, métrica={metric_name}): "
                        f"erro={err:.3e} > tol={self.config.decomposition_identity_tol:.3e}"
                    )

                row[f"{metric_name}_baseline"] = y0
                row[f"{metric_name}_counterfactual"] = yk
                row[f"delta_{metric_name}_total"] = dy_total
                row[f"delta_{metric_name}_direct"] = dy_direct
                row[f"delta_{metric_name}_indirect"] = dy_indirect
                row[f"delta_{metric_name}_induced"] = dy_induced

            rows.append(row)

        return rows, max_err