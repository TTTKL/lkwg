"""Gym-like battle environment for search and self-play workflows."""

from __future__ import annotations

import copy
import random
from pathlib import Path
from typing import Sequence

from engine.encoder import Encoder
from engine.loader import DataLoader
from engine.models import Action, BattleEvent, BattleSideState, BattleState, TeamPetSelection
from engine.resolver import build_pet_state
from engine.rules import BattleRules

TeamInput = str | Path | Sequence[TeamPetSelection]


class BattleEnv:
    def __init__(self, loader: DataLoader | None = None, rules: BattleRules | None = None, encoder: Encoder | None = None) -> None:
        self.loader = loader or DataLoader(Path(__file__).resolve().parents[1])
        self.rules = rules or BattleRules(faint_limit=4, type_chart=self.loader.load_type_chart())
        self.encoder = encoder or Encoder()
        self.initial_energy = int(self.loader.battle_rules.get("initial_energy", 10) or 10)
        self.initial_priority = int(self.loader.battle_rules.get("initial_priority", 1) or 1)
        self.team_size_limit = 6
        self.rng = random.Random()
        self.state: BattleState | None = None

    def reset(self, team_a: TeamInput, team_b: TeamInput, seed: int | None = None) -> BattleState:
        actual_seed = 0 if seed is None else int(seed)
        self.rng = random.Random(actual_seed)
        side_a = BattleSideState(
            name=self._team_name(team_a, 0),
            roster=[build_pet_state(sel, self.initial_energy, self.initial_priority) for sel in self._coerce_team(team_a)],
        )
        side_b = BattleSideState(
            name=self._team_name(team_b, 1),
            roster=[build_pet_state(sel, self.initial_energy, self.initial_priority) for sel in self._coerce_team(team_b)],
        )
        if not side_a.roster or not side_b.roster:
            raise ValueError("Both teams must contain at least one pet.")
        self.state = BattleState(sides=[side_a, side_b], seed=actual_seed, faint_limit=self.rules.faint_limit)
        self._log_initial_deploys()
        return self.state

    @property
    def action_space_size(self) -> int:
        return self.rules.action_space_size

    def get_legal_actions(self, player_id: int) -> list[Action]:
        state = self._require_state()
        return self.rules.legal_actions(state, player_id)

    def get_action_mask(self, player_id: int) -> list[int]:
        state = self._require_state()
        return self.rules.legal_action_mask(state, player_id)

    def step(self, action_a, action_b=None) -> dict[str, object]:
        state = self._require_state()
        chosen = [self._coerce_action(0, action_a), self._coerce_action(1, action_b)]
        events = self.rules.resolve(state, chosen, self.rng)
        return {
            "turn": state.turn - 1,
            "events": events,
            "terminal": self.is_terminal(),
            "winner": self.get_winner(),
            "action_ids": [action.action_id for action in chosen],
        }

    def clone(self) -> "BattleEnv":
        cloned = BattleEnv(loader=self.loader, rules=copy.deepcopy(self.rules), encoder=self.encoder)
        cloned.initial_energy = self.initial_energy
        cloned.initial_priority = self.initial_priority
        cloned.team_size_limit = self.team_size_limit
        cloned.state = copy.deepcopy(self.state)
        cloned.rng.setstate(self.rng.getstate())
        return cloned

    def is_terminal(self) -> bool:
        state = self._require_state()
        return self.rules.is_terminal(state)

    def get_winner(self) -> int | None:
        state = self._require_state()
        return self.rules.get_winner(state)

    def encode_state(self, player_id: int) -> dict[str, object]:
        state = self._require_state()
        legal = self.rules.legal_actions(state, player_id)
        return self.encoder.encode(state, player_id, rules=self.rules, legal_actions=legal)

    def _coerce_team(self, team: TeamInput) -> list[TeamPetSelection]:
        if isinstance(team, Path):
            roster = self.loader.load_team_file(team)
        elif isinstance(team, str):
            roster = self.loader.load_team(team)
        else:
            roster = list(team)
        if len(roster) > self.team_size_limit:
            raise ValueError(f"Each team may contain at most {self.team_size_limit} pets.")
        return roster

    def _team_name(self, team: TeamInput, side_index: int) -> str:
        if isinstance(team, Path):
            return team.stem
        if isinstance(team, str):
            return team
        return f"side_{side_index}"

    def _coerce_action(self, player_id: int, action_like) -> Action:
        legal = self.get_legal_actions(player_id)
        if action_like is None:
            for action in legal:
                if action.kind == "wait":
                    return action
            return legal[0]
        if isinstance(action_like, Action):
            for legal_action in legal:
                if legal_action == action_like:
                    return legal_action
            raise ValueError(f"Illegal action object for player {player_id}: {action_like}")
        if isinstance(action_like, int):
            for legal_action in legal:
                if legal_action.action_id == action_like:
                    return legal_action
            raise ValueError(f"Illegal action id for player {player_id}: {action_like}")
        raise TypeError(f"Unsupported action payload: {type(action_like)!r}")

    def _require_state(self) -> BattleState:
        if self.state is None:
            raise RuntimeError("BattleEnv has not been reset.")
        return self.state

    def _log_initial_deploys(self) -> None:
        state = self._require_state()
        for side_index, side in enumerate(state.sides):
            active = side.active
            state.history.append(
                BattleEvent(
                    turn=0,
                    phase="start",
                    event_type="deploy",
                    side=side_index,
                    actor=active.base.pet.name,
                    details={"slot_index": side.active_index, "initial": True},
                )
            )

