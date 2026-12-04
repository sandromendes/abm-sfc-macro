from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List
import json
import numpy as np
import pyarrow.parquet as pq

from contracts.schemas import EmploymentStatus, FirmSize, ScenarioConfig, Sector, ShockSpec
from io_utils.seeds import make_rng
from sfc_core.ledger import SFCLedger


@dataclass
class SimulationStepOutput:
    month: int
    gdp: float
    consumption: float
    government_spending: float
    price_index: float
    inflation_mom: float
    unemployment_rate: float
    informality_rate: float
    wage_bill: float
    fiscal_balance: float
    impact_direct: float
    impact_indirect: float
    impact_induced: float
    sfc_imbalance: float
    sfc_is_balanced: bool
    sector_snapshots: List[Dict[str, object]] = field(default_factory=list)


class InMemoryABMSFCEngine:
    """
    Pure in-memory (RAM) ABM + Input-Output + SFC engine.
    Performs zero disk I/O during step() execution and enforces SFC zero-sum accounting
    every simulated month t_1 -> t_N.
    """

    def __init__(self, config: ScenarioConfig, shock: ShockSpec, seed: int, t0_dir: Path | None = None) -> None:
        self.config = config
        self.shock = shock
        self.seed = seed
        self.rng = make_rng(seed)
        self.ledger = SFCLedger(tolerance=1e-8)
        self.price_index = 1.0
        self._load_initial_state(t0_dir)

    def _load_initial_state(self, t0_dir: Path | None) -> None:
        nh = self.config.n_households
        nf = self.config.n_firms

        if t0_dir is not None and (Path(t0_dir) / "households_t0.parquet").exists():
            hh_tbl = pq.read_table(Path(t0_dir) / "households_t0.parquet")
            self.hh_income = hh_tbl["base_income"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.hh_mpc = hh_tbl["mpc"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.hh_cash = hh_tbl["cash_deposit"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.hh_status = np.array(hh_tbl["employment_status"].to_pylist(), dtype=object)
            self.hh_wage = hh_tbl["wage"].to_numpy(zero_copy_only=False).astype(np.float64)
        else:
            self.hh_income = self.rng.lognormal(mean=self.config.income_lognormal_mu, sigma=0.5, size=nh)
            self.hh_mpc = np.clip(0.85 - 0.1 * np.log1p(self.hh_income / np.median(self.hh_income)), 0.25, 0.95)
            self.hh_cash = self.hh_income * 1.5
            self.hh_status = np.array([EmploymentStatus.FORMAL.value] * nh, dtype=object)
            self.hh_wage = np.maximum(self.hh_income, self.config.minimum_wage)

        if t0_dir is not None and (Path(t0_dir) / "firms_t0.parquet").exists():
            f_tbl = pq.read_table(Path(t0_dir) / "firms_t0.parquet")
            self.firm_sector = np.array(f_tbl["sector"].to_pylist(), dtype=object)
            self.firm_size = np.array(f_tbl["size_class"].to_pylist(), dtype=object)
            self.firm_rev_base = f_tbl["revenue_base"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.firm_cash = f_tbl["cash_deposit"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.firm_debt = f_tbl["loan_debt"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.firm_inventory = f_tbl["inventory"].to_numpy(zero_copy_only=False).astype(np.float64)
            self.firm_price = f_tbl["price"].to_numpy(zero_copy_only=False).astype(np.float64)
        else:
            sectors = [s.value for s in Sector]
            self.firm_sector = self.rng.choice(sectors, size=nf)
            self.firm_size = np.array([FirmSize.PME.value] * nf, dtype=object)
            self.firm_rev_base = self.rng.lognormal(mean=9.5, sigma=0.5, size=nf)
            self.firm_cash = self.firm_rev_base * 0.5
            self.firm_debt = self.firm_rev_base * 0.4
            self.firm_inventory = self.firm_rev_base * 0.2
            self.firm_price = np.ones(nf, dtype=np.float64)

    @classmethod
    def from_t0_directory(cls, t0_dir: Path, shock: ShockSpec, seed: int) -> "InMemoryABMSFCEngine":
        t0_path = Path(t0_dir)
        cfg_raw = json.loads((t0_path / "config.json").read_text(encoding="utf-8"))
        cfg = ScenarioConfig(**cfg_raw)
        return cls(config=cfg, shock=shock, seed=seed, t0_dir=t0_path)

    def step(self, month: int) -> SimulationStepOutput:
        self.ledger.reset_month()
        prev_price = self.price_index

        # 1. Labor market & occupational transitions (formal / informal / unemployed)
        shock_noise = float(self.rng.normal(0.0, 0.015))
        prod_factor = max(0.5, 1.0 + self.shock.productivity_shock + shock_noise)
        wage_mult = max(0.5, 1.0 + self.shock.wage_shock)
        transfer_mult = max(0.0, 1.0 + self.shock.transfer_shock)
        interest_rate = max(0.0, self.config.base_interest_rate_monthly + self.shock.interest_rate_delta)

        # Occupational transition probabilities sensitive to macro conditions & shocks
        p_to_inf = np.clip(self.config.base_informality_rate * 0.08 + max(0.0, self.shock.interest_rate_delta) * 5.0, 0.01, 0.35)
        p_to_unemp = np.clip(0.03 - 0.1 * self.shock.transfer_shock + max(0.0, -self.shock.productivity_shock) * 0.4, 0.005, 0.25)

        u_draws = self.rng.uniform(0.0, 1.0, size=len(self.hh_status))
        for i in range(len(self.hh_status)):
            r = u_draws[i]
            if r < p_to_unemp:
                self.hh_status[i] = EmploymentStatus.UNEMPLOYED.value
                self.hh_wage[i] = 0.0
            elif r < p_to_unemp + p_to_inf:
                self.hh_status[i] = EmploymentStatus.INFORMAL.value
                self.hh_wage[i] = max(self.hh_income[i] * 0.75 * wage_mult, self.config.minimum_wage * 0.7 * wage_mult)
            else:
                self.hh_status[i] = EmploymentStatus.FORMAL.value
                self.hh_wage[i] = max(self.hh_income[i] * wage_mult, self.config.minimum_wage * wage_mult)

        formal_mask = self.hh_status == EmploymentStatus.FORMAL.value
        informal_mask = self.hh_status == EmploymentStatus.INFORMAL.value
        unemp_mask = self.hh_status == EmploymentStatus.UNEMPLOYED.value

        gross_wage_bill = float(np.sum(self.hh_wage[formal_mask | informal_mask]))
        formal_wage_bill = float(np.sum(self.hh_wage[formal_mask]))
        payroll_tax = formal_wage_bill * self.config.payroll_tax_rate
        income_tax = gross_wage_bill * self.config.income_tax_rate

        # Government transfers (higher for lower-income / unemployed / informal households)
        total_transfers_budget = self.config.transfer_budget_monthly * transfer_mult
        weights = np.where(unemp_mask, 2.5, np.where(informal_mask, 1.6, 0.5)) / max(float(np.sum(np.where(unemp_mask, 2.5, np.where(informal_mask, 1.6, 0.5)))), 1.0)
        hh_transfers = weights * total_transfers_budget

        # Record wage & transfer flows in SFC ledger
        self.ledger.record_transfer(month, "wages", "FIRMS", "HOUSEHOLDS", gross_wage_bill)
        self.ledger.record_transfer(month, "payroll_tax", "FIRMS", "GOVERNMENT", payroll_tax)
        self.ledger.record_transfer(month, "income_tax", "HOUSEHOLDS", "GOVERNMENT", income_tax)
        self.ledger.record_transfer(month, "transfers", "GOVERNMENT", "HOUSEHOLDS", total_transfers_budget)

        # 2. Household consumption decision
        disposable_income = np.maximum(0.0, self.hh_wage + hh_transfers - (self.hh_wage * self.config.income_tax_rate))
        planned_cons = np.minimum(self.hh_cash + disposable_income, disposable_income * self.hh_mpc)
        total_consumption = float(np.sum(planned_cons))
        cons_tax = total_consumption * self.config.consumption_tax_rate
        net_consumption_to_firms = max(0.0, total_consumption - cons_tax)

        self.ledger.record_transfer(month, "consumption_net", "HOUSEHOLDS", "FIRMS", net_consumption_to_firms)
        self.ledger.record_transfer(month, "consumption_tax", "HOUSEHOLDS", "GOVERNMENT", cons_tax)

        # 3. Government spending & intermediate input-output demand
        gov_spend = self.config.government_spending_monthly * prod_factor
        self.ledger.record_transfer(month, "gov_spending", "GOVERNMENT", "FIRMS", gov_spend)

        total_final_demand = net_consumption_to_firms + gov_spend
        # Input-output multiplier approximation across sectors
        io_coefs = []
        for sec in Sector:
            io_coefs.append(sum(self.config.io_matrix[sec.value].values()))
        avg_io = float(np.mean(io_coefs))
        intermediate_demand = total_final_demand * avg_io * prod_factor

        # Inter-firm intermediate settlements (zero-sum within FIRMS, tracked for indirect channel)
        self.ledger.record_transfer(month, "intermediate_io", "FIRMS", "FIRMS", intermediate_demand)

        # 4. Banking interest & credit flows
        interest_on_debt = float(np.sum(self.firm_debt)) * interest_rate
        deposit_interest_hh = float(np.sum(self.hh_cash)) * (interest_rate * 0.4)
        deposit_interest_firms = float(np.sum(self.firm_cash)) * (interest_rate * 0.4)

        self.ledger.record_transfer(month, "loan_interest", "FIRMS", "BANK", interest_on_debt)
        self.ledger.record_transfer(month, "deposit_interest_hh", "BANK", "HOUSEHOLDS", deposit_interest_hh)
        self.ledger.record_transfer(month, "deposit_interest_firms", "BANK", "FIRMS", deposit_interest_firms)

        # Balance bank interest flow so BANK net flow is exact zero-sum
        net_bank_flow = interest_on_debt - deposit_interest_hh - deposit_interest_firms
        if net_bank_flow >= 0:
            self.ledger.record_transfer(month, "bank_dividend_gov", "BANK", "GOVERNMENT", net_bank_flow)
        else:
            self.ledger.record_transfer(month, "bank_recap_gov", "GOVERNMENT", "BANK", abs(net_bank_flow))

        # Update cash balances consistently with recorded flows
        net_flows = self.ledger._month_flows
        self.hh_cash = np.maximum(0.0, self.hh_cash + net_flows["HOUSEHOLDS"])
        self.firm_cash = np.maximum(0.0, self.firm_cash + net_flows["FIRMS"])

        # Update price index based on demand vs productivity
        demand_pressure = (total_final_demand / max(self.config.government_spending_monthly + np.sum(self.firm_rev_base) * 0.15, 1.0)) - 1.0
        inflation_mom = float(np.clip(0.002 + 0.015 * demand_pressure - 0.02 * self.shock.productivity_shock + shock_noise * 0.2, -0.05, 0.15))
        self.price_index = max(0.1, prev_price * (1.0 + inflation_mom))
        self.firm_price = self.firm_price * (1.0 + inflation_mom)

        # Update firm revenues & inventory
        sector_weights = np.array([
            0.35 if s == Sector.INDUSTRIA.value else (0.35 if s == Sector.COMERCIO.value else 0.30)
            for s in self.firm_sector
        ])
        sector_weights = sector_weights / np.sum(sector_weights)
        firm_rev_new = (total_final_demand + intermediate_demand) * sector_weights
        self.firm_rev_base = 0.7 * self.firm_rev_base + 0.3 * firm_rev_new
        self.firm_inventory = np.maximum(0.0, self.firm_inventory + (firm_rev_new - total_final_demand * sector_weights) * 0.1)

        # Audit SFC zero-sum invariant
        audit = self.ledger.audit_month(month)

        n_total_hh = max(len(self.hh_status), 1)
        unemployment_rate = float(np.sum(unemp_mask)) / n_total_hh
        informality_rate = float(np.sum(informal_mask)) / n_total_hh
        gdp = float(total_consumption + gov_spend)

        total_tax_collected = payroll_tax + income_tax + cons_tax
        total_gov_outflow = gov_spend + total_transfers_budget + (abs(net_bank_flow) if net_bank_flow < 0 else 0.0)
        fiscal_balance = float(total_tax_collected + (net_bank_flow if net_bank_flow > 0 else 0.0) - total_gov_outflow)

        # Impact decomposition: Direct, Indirect (IO), Induced (Household MPC/consumption)
        impact_direct = float(gov_spend * self.shock.productivity_shock + total_transfers_budget * self.shock.transfer_shock)
        impact_indirect = float(intermediate_demand * (self.shock.productivity_shock + 0.5 * self.shock.wage_shock))
        impact_induced = float(total_consumption * float(np.mean(self.hh_mpc)) * (self.shock.wage_shock + self.shock.transfer_shock))

        # Build sector & size class snapshots
        snapshots: List[Dict[str, object]] = []
        for sec in Sector:
            for sz in FirmSize:
                mask = (self.firm_sector == sec.value) & (self.firm_size == sz.value)
                cnt = int(np.sum(mask))
                snapshots.append({
                    "sector": sec.value,
                    "size_class": sz.value,
                    "firm_count": cnt,
                    "total_revenue": float(np.sum(self.firm_rev_base[mask])) if cnt > 0 else 0.0,
                    "total_cash": float(np.sum(self.firm_cash[mask])) if cnt > 0 else 0.0,
                    "total_debt": float(np.sum(self.firm_debt[mask])) if cnt > 0 else 0.0,
                    "total_inventory": float(np.sum(self.firm_inventory[mask])) if cnt > 0 else 0.0,
                    "avg_household_cash": float(np.mean(self.hh_cash)),
                })

        return SimulationStepOutput(
            month=month,
            gdp=gdp,
            consumption=total_consumption,
            government_spending=gov_spend,
            price_index=self.price_index,
            inflation_mom=inflation_mom,
            unemployment_rate=unemployment_rate,
            informality_rate=informality_rate,
            wage_bill=gross_wage_bill,
            fiscal_balance=fiscal_balance,
            impact_direct=impact_direct,
            impact_indirect=impact_indirect,
            impact_induced=impact_induced,
            sfc_imbalance=audit.max_abs_imbalance,
            sfc_is_balanced=audit.is_balanced,
            sector_snapshots=snapshots,
        )
