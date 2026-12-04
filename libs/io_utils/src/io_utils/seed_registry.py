from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
import numpy as np

from contracts.execution_mode import ExecutionModeConfig, SeedPairingMode


@dataclass(frozen=True)
class SeedMap:
    """Mapa determinístico de sementes derivadas para auditoria em metadata.json."""

    master_seed: int
    pairing_mode: SeedPairingMode
    replicates: int
    scenario_ids: tuple[str, ...]
    replica_seeds: dict[int, int]
    paired_scenario_replica_seeds: dict[str, dict[int, int]]

    def to_dict(self) -> dict[str, object]:
        return {
            "master_seed": self.master_seed,
            "pairing_mode": self.pairing_mode.value,
            "replicates": self.replicates,
            "scenario_ids": list(self.scenario_ids),
            "replica_seeds": {str(k): int(v) for k, v in self.replica_seeds.items()},
            "paired_scenario_replica_seeds": {
                scn_id: {str(m): int(seed) for m, seed in mapping.items()}
                for scn_id, mapping in self.paired_scenario_replica_seeds.items()
            },
        }


class SeedRegistry:
    """Gera e consulta sementes determinísticas de Monte Carlo via SeedSequence."""

    def __init__(
        self,
        master_seed: int,
        pairing_mode: SeedPairingMode = SeedPairingMode.COMMON_RANDOM_NUMBERS,
    ) -> None:
        if master_seed < 0:
            raise ValueError("master_seed deve ser um inteiro não negativo.")
        self.master_seed = int(master_seed)
        self.pairing_mode = pairing_mode
        self._replica_seeds: dict[int, int] = {}
        self._by_scenario_replica: dict[tuple[str, int], int] = {}
        self._last_seed_map: SeedMap | None = None

    @staticmethod
    def _seq_to_uint64(seq: np.random.SeedSequence) -> int:
        state = seq.generate_state(1, dtype=np.uint64)
        return int(state[0])

    def build_seed_map(
        self,
        master_seed: int | None = None,
        scenarios: Iterable[str] = ("scn_baseline",),
        replicates: int = 30,
    ) -> SeedMap:
        if replicates <= 0:
            raise ValueError("replicates (M) deve ser maior que zero.")

        seed_root = self.master_seed if master_seed is None else int(master_seed)
        self.master_seed = seed_root
        scenario_tuple = tuple(scenarios) or ("scn_baseline",)

        root_seq = np.random.SeedSequence(seed_root)
        replica_seeds: dict[int, int] = {}
        paired_map: dict[str, dict[int, int]] = {sid: {} for sid in scenario_tuple}
        self._replica_seeds.clear()
        self._by_scenario_replica.clear()

        if self.pairing_mode == SeedPairingMode.COMMON_RANDOM_NUMBERS:
            child_seqs = root_seq.spawn(replicates)
            for idx, child_seq in enumerate(child_seqs, start=1):
                r_seed = self._seq_to_uint64(child_seq)
                replica_seeds[idx] = r_seed
                self._replica_seeds[idx] = r_seed
                for sid in scenario_tuple:
                    paired_map[sid][idx] = r_seed
                    self._by_scenario_replica[(sid, idx)] = r_seed
        else:
            total_slots = len(scenario_tuple) * replicates
            flat_seqs = root_seq.spawn(total_slots)
            pos = 0
            for sid in scenario_tuple:
                for idx in range(1, replicates + 1):
                    s_val = self._seq_to_uint64(flat_seqs[pos])
                    pos += 1
                    paired_map[sid][idx] = s_val
                    self._by_scenario_replica[(sid, idx)] = s_val
                    if idx not in replica_seeds:
                        replica_seeds[idx] = s_val
                        self._replica_seeds[idx] = s_val

        seed_map = SeedMap(
            master_seed=seed_root,
            pairing_mode=self.pairing_mode,
            replicates=replicates,
            scenario_ids=scenario_tuple,
            replica_seeds=replica_seeds,
            paired_scenario_replica_seeds=paired_map,
        )
        self._last_seed_map = seed_map
        return seed_map

    def get_replica_seed(self, replica_idx: int, scenario_id: str | None = None) -> int:
        if scenario_id is not None and (scenario_id, replica_idx) in self._by_scenario_replica:
            return self._by_scenario_replica[(scenario_id, replica_idx)]
        if replica_idx not in self._replica_seeds:
            raise KeyError(
                f"Réplica {replica_idx} não encontrada. Execute build_seed_map() antes."
            )
        return self._replica_seeds[replica_idx]


class SubstreamRNGPool:
    """Mantém geradores PCG64 isolados por subsistema a partir de uma semente de réplica."""

    DEFAULT_CHANNELS: tuple[str, ...] = ("labor", "consumption", "io", "credit")

    def __init__(
        self,
        replica_seed: int,
        generators: dict[str, np.random.Generator],
    ) -> None:
        self.replica_seed = int(replica_seed)
        self._generators = generators

    @classmethod
    def from_replica_seed(
        cls,
        replica_seed: int,
        channels: Iterable[str] | None = None,
    ) -> "SubstreamRNGPool":
        channel_list = list(channels) if channels is not None else list(cls.DEFAULT_CHANNELS)
        parent_seq = np.random.SeedSequence(int(replica_seed))
        child_seqs = parent_seq.spawn(len(channel_list))
        gens = {
            name: np.random.Generator(np.random.PCG64(child_seq))
            for name, child_seq in zip(channel_list, child_seqs)
        }
        return cls(replica_seed=int(replica_seed), generators=gens)

    @classmethod
    def from_execution_config(
        cls, replica_seed: int, config: ExecutionModeConfig
    ) -> "SubstreamRNGPool":
        return cls.from_replica_seed(replica_seed=replica_seed, channels=config.substreams)

    def substream(self, name: str) -> np.random.Generator:
        if name not in self._generators:
            raise KeyError(f"Substream RNG '{name}' não registrado neste pool.")
        return self._generators[name]

    def get(self, name: str) -> np.random.Generator:
        return self.substream(name)

    @property
    def channels(self) -> tuple[str, ...]:
        return tuple(self._generators.keys())