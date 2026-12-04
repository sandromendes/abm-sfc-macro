from __future__ import annotations

from enum import Enum
from typing import Dict, List
import pyarrow as pa
from pydantic import BaseModel, Field, model_validator


class Sector(str, Enum):
    INDUSTRIA = "INDUSTRIA"
    COMERCIO = "COMERCIO"
    SERVICOS = "SERVICOS"


class FirmSize(str, Enum):
    PME = "PME"
    GRANDE = "GRANDE"


class EmploymentStatus(str, Enum):
    FORMAL = "FORMAL"
    INFORMAL = "INFORMAL"
    UNEMPLOYED = "UNEMPLOYED"


class ShockSpec(BaseModel):
    scenario_id: str = Field(..., min_length=1)
    description: str = ""
    wage_shock: float = Field(default=0.0, ge=-0.9, le=5.0)
    transfer_shock: float = Field(default=0.0, ge=-0.9, le=10.0)
    interest_rate_delta: float = Field(default=0.0, ge=-0.1, le=0.5)
    productivity_shock: float = Field(default=0.0, ge=-0.9, le=3.0)


class ScenarioConfig(BaseModel):
    experiment_name: str = "baseline_macro_sfc"
    n_households: int = Field(default=500, ge=10, le=5_000_000)
    n_firms: int = Field(default=60, ge=3, le=500_000)
    months: int = Field(default=24, ge=1, le=600)
    seed_t0: int = Field(default=42, ge=0)
    income_lognormal_mu: float = 7.8
    income_lognormal_sigma: float = Field(default=0.55, gt=0.0)
    pareto_alpha: float = Field(default=2.4, gt=1.05)
    pareto_quantile_threshold: float = Field(default=0.85, gt=0.0, lt=1.0)
    base_informality_rate: float = Field(default=0.36, ge=0.0, le=0.99)
    minimum_wage: float = Field(default=1518.0, gt=0.0)
    income_tax_rate: float = Field(default=0.12, ge=0.0, le=0.9)
    consumption_tax_rate: float = Field(default=0.15, ge=0.0, le=0.9)
    payroll_tax_rate: float = Field(default=0.20, ge=0.0, le=0.9)
    base_interest_rate_monthly: float = Field(default=0.0085, ge=0.0, le=0.5)
    government_spending_monthly: float = Field(default=45000.0, ge=0.0)
    transfer_budget_monthly: float = Field(default=18000.0, ge=0.0)
    io_matrix: Dict[str, Dict[str, float]] = Field(default_factory=lambda: {
        "INDUSTRIA": {"INDUSTRIA": 0.22, "COMERCIO": 0.08, "SERVICOS": 0.12},
        "COMERCIO": {"INDUSTRIA": 0.18, "COMERCIO": 0.06, "SERVICOS": 0.10},
        "SERVICOS": {"INDUSTRIA": 0.08, "COMERCIO": 0.05, "SERVICOS": 0.14},
    })

    @model_validator(mode="after")
    def validate_io_matrix(self) -> "ScenarioConfig":
        for sec in Sector:
            if sec.value not in self.io_matrix:
                raise ValueError(f"Setor ausente na matriz insumo-produto: {sec.value}")
            total_coef = sum(self.io_matrix[sec.value].values())
            if total_coef >= 0.95:
                raise ValueError(
                    f"Soma de coeficientes técnicos do setor {sec.value} ({total_coef:.2f}) deve ser < 0.95 para estabilidade."
                )
        return self


class SweepConfig(BaseModel):
    experiment_id: str = "exp_default"
    n_seeds: int = Field(default=10, ge=1, le=10_000)
    max_workers: int = Field(default=4, ge=1, le=128)
    snapshot_every_n_months: int = Field(default=3, ge=1, le=600)
    scenarios: List[ShockSpec] = Field(min_length=1)


class ExperimentMetadata(BaseModel):
    experiment_id: str
    seed_t0: int
    master_seed: int
    n_households: int
    n_firms: int
    months: int
    n_seeds: int
    scenarios: List[str]
    seed_map: Dict[str, List[int]]
    sfc_max_abs_imbalance: float
    schema_version: str = "1.0.0"


HOUSEHOLDS_T0_SCHEMA = pa.schema([
    ("household_id", pa.int64()),
    ("base_income", pa.float64()),
    ("mpc", pa.float64()),
    ("cash_deposit", pa.float64()),
    ("employment_status", pa.string()),
    ("employer_firm_id", pa.int64()),
    ("wage", pa.float64()),
])

FIRMS_T0_SCHEMA = pa.schema([
    ("firm_id", pa.int64()),
    ("sector", pa.string()),
    ("size_class", pa.string()),
    ("revenue_base", pa.float64()),
    ("cash_deposit", pa.float64()),
    ("loan_debt", pa.float64()),
    ("inventory", pa.float64()),
    ("price", pa.float64()),
    ("headcount_target", pa.int64()),
])

METRICS_SCHEMA = pa.schema([
    ("experiment_id", pa.string()),
    ("scenario_id", pa.string()),
    ("seed", pa.int64()),
    ("month", pa.int32()),
    ("gdp", pa.float64()),
    ("consumption", pa.float64()),
    ("government_spending", pa.float64()),
    ("price_index", pa.float64()),
    ("inflation_mom", pa.float64()),
    ("unemployment_rate", pa.float64()),
    ("informality_rate", pa.float64()),
    ("wage_bill", pa.float64()),
    ("fiscal_balance", pa.float64()),
    ("impact_direct", pa.float64()),
    ("impact_indirect", pa.float64()),
    ("impact_induced", pa.float64()),
    ("sfc_imbalance", pa.float64()),
    ("sfc_is_balanced", pa.bool_()),
])

SNAPSHOTS_SCHEMA = pa.schema([
    ("experiment_id", pa.string()),
    ("scenario_id", pa.string()),
    ("seed", pa.int64()),
    ("month", pa.int32()),
    ("sector", pa.string()),
    ("size_class", pa.string()),
    ("firm_count", pa.int32()),
    ("total_revenue", pa.float64()),
    ("total_cash", pa.float64()),
    ("total_debt", pa.float64()),
    ("total_inventory", pa.float64()),
    ("avg_household_cash", pa.float64()),
])
