"""Random baseline agent for Stage 2 dual-AI battles."""

from __future__ import annotations

from ai.base_agent import BaseAgent
from engine.env import BattleEnv
from engine.models import Action


class RandomAgent(BaseAgent):
    def __init__(self, seed: int | None = None, name: str = "random") -> None:
        super().__init__(name=name, seed=seed)

    def choose_action(self, env: BattleEnv, player_id: int) -> Action:
        legal = env.get_legal_actions(player_id)
        if not legal:
            raise ValueError("No legal actions available for RandomAgent.")
        return self.rng.choice(list(legal))
