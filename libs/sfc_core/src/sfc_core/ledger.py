from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


SECTORS_INSTITUTIONAL = ("HOUSEHOLDS", "FIRMS", "GOVERNMENT", "BANK", "EXTERNAL")


@dataclass
class SFCFluxRecord:
    month: int
    channel: str
    payer: str
    receiver: str
    amount: float


@dataclass
class SFCAuditResult:
    month: int
    net_flows_by_sector: Dict[str, float]
    max_abs_imbalance: float
    is_balanced: bool
    tolerance: float


@dataclass
class SFCLedger:
    """
    Stock-Flow Consistent (SFC) zero-sum transaction matrix auditor.
    Every monetary transfer from `payer` to `receiver` is recorded symmetrically
    so that sum across all institutional sectors equals zero up to floating-point tolerance.
    """
    tolerance: float = 1e-8
    records: List[SFCFluxRecord] = field(default_factory=list)
    _month_flows: Dict[str, float] = field(default_factory=lambda: {k: 0.0 for k in SECTORS_INSTITUTIONAL})
    max_observed_imbalance: float = 0.0

    def reset_month(self) -> None:
        self._month_flows = {k: 0.0 for k in SECTORS_INSTITUTIONAL}
        self.records.clear()

    def record_transfer(self, month: int, channel: str, payer: str, receiver: str, amount: float) -> None:
        if payer not in self._month_flows or receiver not in self._month_flows:
            raise ValueError(f"Setor institucional inválido: payer={payer}, receiver={receiver}")
        if amount < 0:
            raise ValueError(f"Montante de transferência deve ser não-negativo, recebido: {amount}")
        if amount == 0.0:
            return
        self._month_flows[payer] -= amount
        self._month_flows[receiver] += amount
        self.records.append(SFCFluxRecord(month=month, channel=channel, payer=payer, receiver=receiver, amount=amount))

    def audit_month(self, month: int) -> SFCAuditResult:
        total_sum = sum(self._month_flows.values())
        max_sector_abs = max(abs(v) for v in self._month_flows.values()) if self._month_flows else 0.0
        imbalance = max(abs(total_sum), max_sector_abs if abs(total_sum) > self.tolerance else abs(total_sum))
        # Zero-sum check across all institutional sectors:
        zero_sum_error = abs(sum(self._month_flows.values()))
        if zero_sum_error > self.max_observed_imbalance:
            self.max_observed_imbalance = zero_sum_error
        return SFCAuditResult(
            month=month,
            net_flows_by_sector=dict(self._month_flows),
            max_abs_imbalance=zero_sum_error,
            is_balanced=(zero_sum_error <= self.tolerance),
            tolerance=self.tolerance,
        )
