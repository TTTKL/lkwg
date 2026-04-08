"""Battle rules facade for env-style battle execution."""

from __future__ import annotations

from random import Random
from typing import List, Sequence

from engine.action_gen import ACTION_SPACE_SIZE, action_mask, generate_actions, generate_forced_switch_actions
from engine.models import Action, BattleState
from engine.resolver import resolve_turn
from engine.type_chart import TypeChart, get_default_type_chart


class BattleRules:
    def __init__(self, *, faint_limit: int = 4, type_chart: TypeChart | None = None) -> None:
        self.faint_limit = faint_limit
        self.type_chart = type_chart or get_default_type_chart()

    @property
    def action_space_size(self) -> int:
        return ACTION_SPACE_SIZE

    def legal_actions(self, state: BattleState, player_id: int) -> List[Action]:
        side = state.sides[player_id]
        if side.active.alive:
            return generate_actions(side, player_id)
        return generate_forced_switch_actions(side, player_id)

    def legal_action_mask(self, state: BattleState, player_id: int) -> List[int]:
        return action_mask(self.legal_actions(state, player_id))

    def resolve(self, state: BattleState, actions: Sequence[Action], rng: Random) -> List:
        state.faint_limit = self.faint_limit
        return resolve_turn(state, actions, rng, type_chart=self.type_chart)

    def is_terminal(self, state: BattleState) -> bool:
        return state.winner is not None or bool(state.ended_reason)

    def get_winner(self, state: BattleState) -> int | None:
        return state.winner

