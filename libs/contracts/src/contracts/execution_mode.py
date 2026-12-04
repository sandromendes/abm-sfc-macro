from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, Field, model_validator


class SeedPairingMode(str, Enum):
    """Política de derivação e acoplamento de sementes entre cenários e réplicas."""

    COMMON_RANDOM_NUMBERS = "COMMON_RANDOM_NUMBERS"
    INDEPENDENT = "INDEPENDENT"


class ChannelMode(str, Enum):
    """Estado de operação de um canal endógeno durante um passo mensal."""

    ACTIVE = "ACTIVE"
    BASELINE_LOCKED = "BASELINE_LOCKED"


class DecompositionLockMode(str, Enum):
    """Estágio de liberação de canais na decomposição contrafactual aninhada."""

    DIRECT_ONLY = "DIRECT_ONLY"
    DIRECT_AND_IO = "DIRECT_AND_IO"


class ExecutionModeConfig(BaseModel):
    """Configuração contratual de sementes, canais e tolerância da decomposição."""

    seed_pairing_mode: SeedPairingMode = SeedPairingMode.COMMON_RANDOM_NUMBERS
    io_propagation_mode: ChannelMode = ChannelMode.ACTIVE
    induced_feedback_mode: ChannelMode = ChannelMode.ACTIVE
    decomposition_enabled: bool = True
    decomposition_identity_tol: float = Field(default=1e-10, gt=0.0, le=1e-4)
    sfc_tolerance: float = Field(default=1e-8, gt=0.0, le=1e-4)
    substreams: tuple[str, ...] = ("labor", "consumption", "io", "credit")

    @model_validator(mode="after")
    def _validate_substreams(self) -> "ExecutionModeConfig":
        if not self.substreams:
            raise ValueError("substreams deve conter ao menos um identificador de gerador.")
        return self