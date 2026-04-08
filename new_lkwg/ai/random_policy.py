"""Very small baseline policy.

Responsibility boundary:
- Choose one legal action from the generated action list.
- No search, planning, or learning; this is only a deterministic baseline.
"""

from __future__ import annotations

import random
from typing import Sequence

from engine.models import Action, BattleState


class RandomPolicy:
    def __init__(self, seed: int | None = None) -> None:
        self.fallback_rng = random.Random(seed)

    def choose_action(
        self,
        state: BattleState,
        side_index: int,
        actions: Sequence[Action],
        rng: random.Random | None = None,
    ) -> Action:
        chooser = rng or self.fallback_rng
        if not actions:
            raise ValueError("actions must not be empty")
        return chooser.choice(list(actions))
