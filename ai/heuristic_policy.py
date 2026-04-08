"""First-pass heuristic policy.

Responsibility boundary:
- Select actions using deterministic hand-written heuristics.
- Keep scoring logic delegated to `ai.scoring` so future search / RL policies can
  replace only the decision layer.
"""

from __future__ import annotations

import random
from typing import Sequence

from ai.scoring import ActionScore, score_actions
from engine.models import Action, BattleState


class HeuristicPolicy:
    def __init__(self) -> None:
        self.last_ranked_actions: list[ActionScore] = []

    def choose_action(
        self,
        state: BattleState,
        side_index: int,
        actions: Sequence[Action],
        rng: random.Random | None = None,
    ) -> Action:
        ranked = score_actions(state, side_index, actions)
        ranked.sort(key=lambda item: (-item.score, item.action.kind, item.action.label))
        self.last_ranked_actions = ranked
        return ranked[0].action
