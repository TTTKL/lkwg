"""Base agent interface for Stage 2 dual-AI battles."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from typing import Any

from engine.env import BattleEnv
from engine.models import Action


class BaseAgent(ABC):
    """All Stage 2 agents must interact only through BattleEnv public APIs."""

    def __init__(self, name: str, seed: int | None = None) -> None:
        self.name = name
        self._base_seed = seed
        self.rng = random.Random(seed)

    def reset(self, player_id: int, seed: int | None = None) -> None:
        actual_seed = self._base_seed if seed is None else seed
        self.rng = random.Random(actual_seed)
        self.on_reset(player_id=player_id, seed=actual_seed)

    def on_reset(self, *, player_id: int, seed: int | None) -> None:
        """Hook for subclasses that keep episode-local state."""

    @abstractmethod
    def choose_action(self, env: BattleEnv, player_id: int) -> Action | int:
        """Choose an action using only the BattleEnv public interface."""

    def observe(self, env: BattleEnv, player_id: int) -> dict[str, Any]:
        return env.encode_state(player_id)
