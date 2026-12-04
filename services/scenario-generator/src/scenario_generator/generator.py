from __future__ import annotations

import json
from pathlib import Path
from typing import Tuple
import numpy as np
import pyarrow as pa

from contracts.schemas import (
    EmploymentStatus,
    FIRMS_T0_SCHEMA,
    FirmSize,
    HOUSEHOLDS_T0_SCHEMA,
    ScenarioConfig,
    Sector,
)
from io_utils.parquet_io import write_table_atomic
from io_utils.seeds import make_rng


def _sample_lognormal_pareto_income(
    rng: np.random.Generator,
    n: int,
    mu: float,
    sigma: float,
    pareto_alpha: float,
    quantile_threshold: float,
) -> np.ndarray:
    """
    Generates an asymmetric income distribution: Log-Normal core up to `quantile_threshold`
    and Pareto upper tail above `quantile_threshold`.
    """
    u = rng.uniform(0.0, 1.0, size=n)
    # Approximate inverse CDF of lognormal via quantile mapping
    ln_samples = np.exp(mu + sigma * rng.standard_normal(size=max(n * 4, 2000)))
    cutoff = float(np.quantile(ln_samples, quantile_threshold))
    ln_core = np.exp(mu + sigma * rng.standard_normal(size=n))
    # For upper tail indices, draw Pareto scaled to cutoff
    tail_mask = u >= quantile_threshold
    n_tail = int(np.sum(tail_mask))
    incomes = np.clip(ln_core, 300.0, cutoff)
    if n_tail > 0:
        pareto_draws = cutoff * (1.0 + rng.pareto(pareto_alpha, size=n_tail))
        incomes[tail_mask] = pareto_draws
    return incomes


def generate_t0_state(config: ScenarioConfig, out_dir: Path, seed_override: int | None = None) -> Tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seed = config.seed_t0 if seed_override is None else seed_override
    rng = make_rng(seed)

    # Households (t=0)
    nh = config.n_households
    incomes = _sample_lognormal_pareto_income(
        rng=rng,
        n=nh,
        mu=config.income_lognormal_mu,
        sigma=config.income_lognormal_sigma,
        pareto_alpha=config.pareto_alpha,
        quantile_threshold=config.pareto_quantile_threshold,
    )
    med_inc = float(np.median(incomes))
    # Lower income / lower liquidity households have higher MPC in (0.25, 0.95]
    rel_inc = np.clip(incomes / max(med_inc, 1.0), 0.2, 10.0)
    mpc = np.clip(0.88 - 0.14 * np.log1p(rel_inc) + rng.normal(0.0, 0.04, size=nh), 0.25, 0.96)
    hh_cash = incomes * rng.uniform(0.5, 3.0, size=nh)

    # Initial occupational status
    u_emp = rng.uniform(0.0, 1.0, size=nh)
    unemp_rate_t0 = 0.08
    inf_rate_t0 = config.base_informality_rate
    statuses: list[str] = []
    wages = np.zeros(nh, dtype=np.float64)
    for i in range(nh):
        if u_emp[i] < unemp_rate_t0:
            statuses.append(EmploymentStatus.UNEMPLOYED.value)
            wages[i] = 0.0
        elif u_emp[i] < unemp_rate_t0 + inf_rate_t0 * (1.0 - unemp_rate_t0):
            statuses.append(EmploymentStatus.INFORMAL.value)
            wages[i] = max(incomes[i] * 0.75, config.minimum_wage * 0.7)
        else:
            statuses.append(EmploymentStatus.FORMAL.value)
            wages[i] = max(incomes[i], config.minimum_wage)

    hh_table = pa.Table.from_pydict({
        "household_id": np.arange(1, nh + 1, dtype=np.int64),
        "base_income": incomes.astype(np.float64),
        "mpc": mpc.astype(np.float64),
        "cash_deposit": hh_cash.astype(np.float64),
        "employment_status": statuses,
        "employer_firm_id": np.zeros(nh, dtype=np.int64),
        "wage": wages.astype(np.float64),
    }, schema=HOUSEHOLDS_T0_SCHEMA)

    # Firms (t=0)
    nf = config.n_firms
    sectors_list = [s.value for s in Sector]
    firm_sectors = rng.choice(sectors_list, size=nf, p=[0.25, 0.35, 0.40])
    is_large = rng.uniform(0.0, 1.0, size=nf) < 0.15
    size_classes = [FirmSize.GRANDE.value if flag else FirmSize.PME.value for flag in is_large]

    rev_base = np.where(
        is_large,
        rng.lognormal(mean=11.2, sigma=0.5, size=nf),
        rng.lognormal(mean=9.0, sigma=0.55, size=nf),
    )
    firm_cash = rev_base * np.where(is_large, rng.uniform(0.8, 2.0, size=nf), rng.uniform(0.25, 0.9, size=nf))
    firm_debt = rev_base * np.where(is_large, rng.uniform(0.2, 0.8, size=nf), rng.uniform(0.3, 1.2, size=nf))
    inventory = rev_base * rng.uniform(0.15, 0.5, size=nf)
    prices = np.ones(nf, dtype=np.float64)
    headcount_target = np.maximum(1, np.round(rev_base / max(config.minimum_wage * 1.4, 1.0))).astype(np.int64)

    firm_table = pa.Table.from_pydict({
        "firm_id": np.arange(1, nf + 1, dtype=np.int64),
        "sector": list(firm_sectors),
        "size_class": size_classes,
        "revenue_base": rev_base.astype(np.float64),
        "cash_deposit": firm_cash.astype(np.float64),
        "loan_debt": firm_debt.astype(np.float64),
        "inventory": inventory.astype(np.float64),
        "price": prices.astype(np.float64),
        "headcount_target": headcount_target,
    }, schema=FIRMS_T0_SCHEMA)

    # Save combined t0 parquet with metadata or separate files
    t0_path = out_dir / "agents_t0.parquet"
    # Store households and firms as two row-group / auxiliary files for clean typed loading
    write_table_atomic(hh_table, out_dir / "households_t0.parquet")
    write_table_atomic(firm_table, out_dir / "firms_t0.parquet")
    # Also write agents_t0.parquet unifying entity_type so the canonical filename always exists
    unified_rows = []
    for i in range(nh):
        unified_rows.append({
            "entity_type": "HOUSEHOLD",
            "entity_id": int(i + 1),
            "sector": "NONE",
            "size_class": str(statuses[i]),
            "value_primary": float(incomes[i]),
            "cash_deposit": float(hh_cash[i]),
            "secondary_metric": float(mpc[i]),
        })
    for j in range(nf):
        unified_rows.append({
            "entity_type": "FIRM",
            "entity_id": int(j + 1),
            "sector": str(firm_sectors[j]),
            "size_class": str(size_classes[j]),
            "value_primary": float(rev_base[j]),
            "cash_deposit": float(firm_cash[j]),
            "secondary_metric": float(firm_debt[j]),
        })
    write_table_atomic(pa.Table.from_pylist(unified_rows), t0_path)

    cfg_payload = config.model_dump()
    cfg_payload["active_seed_t0"] = seed
    cfg_path = out_dir / "config.json"
    cfg_path.write_text(json.dumps(cfg_payload, indent=2), encoding="utf-8")
    return t0_path, cfg_path
