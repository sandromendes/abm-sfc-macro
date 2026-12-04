from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, runtime_checkable

from contracts.execution_mode import ChannelMode, DecompositionLockMode
from io_utils.seed_registry import SubstreamRNGPool

SECTORS_INSTITUTIONAL = ("HOUSEHOLDS", "FIRMS", "GOVERNMENT", "BANK", "EXTERNAL")


@runtime_checkable
class SFCAuditResultProtocol(Protocol):
    """Contrato mínimo de resultado de auditoria mensal do livro-razão SFC."""

    month: int
    net_flows_by_sector: dict[str, float]
    max_abs_imbalance: float
    is_balanced: bool
    tolerance: float


@runtime_checkable
class SFCLedgerProtocol(Protocol):
    """Conector para o livro-razão SFC de fechamento de soma zero."""

    tolerance: float

    def reset_month(self) -> None: ...

    def record_transfer(
        self, month: int, channel: str, payer: str, receiver: str, amount: float
    ) -> None: ...

    def audit_month(self, month: int) -> SFCAuditResultProtocol: ...


@dataclass
class TrajectoryOutput:
    """Resultado de uma execução completa da simulação em memória."""

    scenario_id: str
    replica_seed: int
    months: int
    monthly_metrics: list[dict[str, float]]
    snapshots: list[dict[str, Any]]
    sfc_max_abs_imbalance: float
    sfc_violations_count: int
    sfc_audits_by_month: dict[int, dict[str, Any]] = field(default_factory=dict)

    def get_month_reference(self, month_t: int) -> dict[str, float]:
        for row in self.monthly_metrics:
            if int(row.get("month", -1)) == int(month_t):
                return dict(row)
        return {}


@dataclass
class ChannelLockContext:
    """Aplica travas de canais (IO e feedback induzido) contra a trajetória base."""

    mode: DecompositionLockMode
    io_propagation_mode: ChannelMode
    induced_feedback_mode: ChannelMode
    reference_by_month: dict[int, dict[str, float]] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        mode: DecompositionLockMode,
        reference_trajectory: TrajectoryOutput | None = None,
    ) -> "ChannelLockContext":
        ref_map: dict[int, dict[str, float]] = {}
        if reference_trajectory is not None:
            for row in reference_trajectory.monthly_metrics:
                m_idx = int(row.get("month", 0))
                ref_map[m_idx] = dict(row)

        if mode == DecompositionLockMode.DIRECT_ONLY:
            return cls(
                mode=mode,
                io_propagation_mode=ChannelMode.BASELINE_LOCKED,
                induced_feedback_mode=ChannelMode.BASELINE_LOCKED,
                reference_by_month=ref_map,
            )
        if mode == DecompositionLockMode.DIRECT_AND_IO:
            return cls(
                mode=mode,
                io_propagation_mode=ChannelMode.ACTIVE,
                induced_feedback_mode=ChannelMode.BASELINE_LOCKED,
                reference_by_month=ref_map,
            )
        raise ValueError(f"Modo de decomposição não suportado: {mode}")

    def apply_locks(
        self,
        month_t: int,
        state: dict[str, Any],
        step_metrics: dict[str, float],
    ) -> tuple[dict[str, Any], dict[str, float]]:
        """Aplica as travas configuradas ao estado/métricas do mês t."""
        ref_row = self.reference_by_month.get(month_t, {})
        locked_state = dict(state)
        locked_metrics = dict(step_metrics)

        if self.io_propagation_mode == ChannelMode.BASELINE_LOCKED:
            locked_state["io_propagation_active"] = False
            if "indirect_output" in ref_row:
                locked_metrics["indirect_output"] = float(ref_row["indirect_output"])

        if self.induced_feedback_mode == ChannelMode.BASELINE_LOCKED:
            locked_state["induced_feedback_active"] = False
            if "induced_consumption" in ref_row:
                locked_metrics["induced_consumption"] = float(ref_row["induced_consumption"])
            if "induced_income" in ref_row:
                locked_metrics["induced_income"] = float(ref_row["induced_income"])

        return locked_state, locked_metrics


# Conector de passo mensal:
# (month_t, scenario_cfg, state, rng_pool, lock_ctx, ledger) -> (next_state, step_metrics, snapshot_dict | None)
StepConnector = Callable[
    [
        int,
        dict[str, Any],
        dict[str, Any],
        SubstreamRNGPool,
        ChannelLockContext | None,
        SFCLedgerProtocol | None,
    ],
    tuple[dict[str, Any], dict[str, float], dict[str, Any] | None],
]

# Conector opcional de telemetria em tempo real por passo mensal
StepTelemetryConnector = Callable[[dict[str, Any]], None]


class SimulationEngine:
    """Motor mensal em memória com conectores de passo, auditoria SFC e telemetria."""

    def __init__(
        self,
        sfc_tolerance: float = 1e-8,
        step_connector: StepConnector | None = None,
        ledger_connector: SFCLedgerProtocol | None = None,
        telemetry_connector: StepTelemetryConnector | None = None,
        strict_sfc: bool = False,
    ) -> None:
        self.sfc_tolerance = float(sfc_tolerance)
        self._step_connector = step_connector or self._default_step_connector
        self._ledger = ledger_connector
        self._telemetry = telemetry_connector
        self.strict_sfc = bool(strict_sfc)

    def bind_step_connector(self, connector: StepConnector) -> None:
        """Conecta externamente o núcleo real do passo macro/ABM."""
        self._step_connector = connector

    def bind_ledger_connector(self, ledger: SFCLedgerProtocol) -> None:
        """Conecta externamente o SFCLedger do motor."""
        self._ledger = ledger

    def bind_telemetry_connector(self, telemetry: StepTelemetryConnector | None) -> None:
        """Conecta ou remove um observador não bloqueante de eventos mensais."""
        self._telemetry = telemetry

    @staticmethod
    def _default_step_connector(
        month_t: int,
        scenario_cfg: dict[str, Any],
        state: dict[str, Any],
        rng_pool: SubstreamRNGPool,
        lock_ctx: ChannelLockContext | None,
        ledger: SFCLedgerProtocol | None,
    ) -> tuple[dict[str, Any], dict[str, float], dict[str, Any] | None]:
        """Conector de referência/protótipo para um mês de simulação com registro SFC."""
        _ = rng_pool.substream("labor")
        _ = rng_pool.substream("consumption")
        _ = rng_pool.substream("io")
        _ = rng_pool.substream("credit")

        fiscal = scenario_cfg.get("fiscal_and_financial", {})
        labor = scenario_cfg.get("labor_market", {})
        pop = scenario_cfg.get("population", {})

        g_spend = float(fiscal.get("government_spending_monthly", 45000.0))
        transfers = float(fiscal.get("transfer_budget_monthly", 18000.0))
        min_wage = float(labor.get("minimum_wage", 1518.0))
        mpc_base = float(pop.get("mpc_base", 0.72))

        io_active = True if lock_ctx is None else (lock_ctx.io_propagation_mode.value == "ACTIVE")
        induced_active = True if lock_ctx is None else (lock_ctx.induced_feedback_mode.value == "ACTIVE")

        direct_output = g_spend + transfers + 0.15 * min_wage
        indirect_output = (0.35 * direct_output) if io_active else 0.0
        induced_consumption = (
            (mpc_base * (direct_output + indirect_output) * 0.40) if induced_active else 0.0
        )
        gdp = direct_output + indirect_output + induced_consumption

        if ledger is not None:
            ledger.record_transfer(month_t, "gov_spending", "GOVERNMENT", "FIRMS", g_spend)
            ledger.record_transfer(month_t, "gov_transfers", "GOVERNMENT", "HOUSEHOLDS", transfers)
            ledger.record_transfer(
                month_t, "household_consumption", "HOUSEHOLDS", "FIRMS", induced_consumption
            )
            ledger.record_transfer(
                month_t, "io_intermediation", "FIRMS", "FIRMS", indirect_output
            )

        next_state = dict(state)
        next_state["last_month"] = month_t
        next_state["cum_gdp"] = float(state.get("cum_gdp", 0.0)) + gdp

        metrics = {
            "month": float(month_t),
            "gdp": float(gdp),
            "direct_output": float(direct_output),
            "indirect_output": float(indirect_output),
            "induced_consumption": float(induced_consumption),
            "induced_income": float(induced_consumption * 0.85),
        }
        snapshot = {
            "month": month_t,
            "gdp": float(gdp),
            "cum_gdp": float(next_state["cum_gdp"]),
        }
        return next_state, metrics, snapshot

    def _audit_sfc_month(self, month_t: int, tol: float) -> tuple[float, bool, dict[str, Any] | None]:
        """Audita o mês corrente via SFCLedger.audit_month e limpa o mês em seguida."""
        if self._ledger is None:
            return 0.0, True, None

        audit_res = self._ledger.audit_month(month_t)
        imbalance = float(audit_res.max_abs_imbalance)
        effective_tol = min(tol, float(getattr(audit_res, "tolerance", tol)))
        is_balanced = bool(audit_res.is_balanced) and (imbalance <= effective_tol)

        audit_payload = {
            "month": int(audit_res.month),
            "net_flows_by_sector": dict(audit_res.net_flows_by_sector),
            "max_abs_imbalance": imbalance,
            "is_balanced": is_balanced,
            "tolerance": effective_tol,
        }
        self._ledger.reset_month()
        return imbalance, is_balanced, audit_payload

    def run(
        self,
        scenario_config: dict[str, Any],
        t0_state: dict[str, Any] | None = None,
        rng_pool: SubstreamRNGPool | None = None,
        lock: ChannelLockContext | None = None,
    ) -> TrajectoryOutput:
        scenario_id = str(
            scenario_config.get("scenario_id")
            or scenario_config.get("experiment_id")
            or "scn_unknown"
        )
        months = int(scenario_config.get("months", 24))
        snapshot_interval = max(1, int(scenario_config.get("snapshot_interval_months", 3)))
        tol = float(scenario_config.get("sfc_tolerance", self.sfc_tolerance))

        pool = rng_pool or SubstreamRNGPool.from_replica_seed(42)
        state = dict(t0_state) if t0_state is not None else {}

        if self._ledger is not None:
            self._ledger.reset_month()

        monthly_metrics: list[dict[str, float]] = []
        snapshots: list[dict[str, Any]] = []
        sfc_audits_by_month: dict[int, dict[str, Any]] = {}
        max_imbalance = 0.0
        violations = 0

        for month_t in range(1, months + 1):
            state, step_metrics, snap = self._step_connector(
                month_t, scenario_config, state, pool, lock, self._ledger
            )
            if lock is not None:
                state, step_metrics = lock.apply_locks(month_t, state, step_metrics)

            imbalance, is_balanced, audit_payload = self._audit_sfc_month(month_t, tol)
            if audit_payload is not None:
                sfc_audits_by_month[month_t] = audit_payload

            if imbalance > max_imbalance:
                max_imbalance = imbalance
            if not is_balanced or imbalance > tol:
                violations += 1
                if self.strict_sfc:
                    raise RuntimeError(
                        f"Violação SFC em {scenario_id} no mês {month_t}: "
                        f"imbalance={imbalance:.3e} > tol={tol:.3e}"
                    )

            monthly_metrics.append(step_metrics)
            if snap is not None and (month_t % snapshot_interval == 0 or month_t == months):
                snapshots.append(snap)

            if self._telemetry is not None:
                self._telemetry(
                    {
                        "scenario_id": scenario_id,
                        "replica_seed": pool.replica_seed,
                        "month": month_t,
                        "lock_mode": lock.mode.value if lock is not None else "NONE",
                        "sfc_imbalance": imbalance,
                        "sfc_balanced": is_balanced,
                        "metrics": dict(step_metrics),
                    }
                )

        return TrajectoryOutput(
            scenario_id=scenario_id,
            replica_seed=pool.replica_seed,
            months=months,
            monthly_metrics=monthly_metrics,
            snapshots=snapshots,
            sfc_max_abs_imbalance=max_imbalance,
            sfc_violations_count=violations,
            sfc_audits_by_month=sfc_audits_by_month,
        )