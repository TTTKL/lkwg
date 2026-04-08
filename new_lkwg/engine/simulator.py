"""High-level battle loop and public simulation interface."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Protocol, Sequence

from engine.env import BattleEnv, TeamInput
from engine.loader import DataLoader
from engine.models import Action, BattleResult, TeamSnapshot


class Policy(Protocol):
    def choose_action(self, state, side_index: int, actions: Sequence[Action], rng: random.Random | None = None) -> Action: ...


class BattleSimulator:
    def __init__(self, loader: DataLoader | None = None) -> None:
        self.loader = loader or DataLoader(Path(__file__).resolve().parents[1])

    def build_state(self, team_a: TeamInput, team_b: TeamInput, seed: int) -> object:
        env = BattleEnv(loader=self.loader)
        return env.reset(team_a, team_b, seed=seed)

    def run(self, team_a: TeamInput, team_b: TeamInput, policy_a: Policy, policy_b: Policy, seed: int = 0, max_turns: int = 50) -> BattleResult:
        env = BattleEnv(loader=self.loader)
        state = env.reset(team_a, team_b, seed=seed)

        while not env.is_terminal() and state.turn <= max_turns:
            actions: list[Action] = []
            for side_index, policy in enumerate((policy_a, policy_b)):
                available = env.get_legal_actions(side_index)
                actions.append(self._choose(policy, state, side_index, available, env.rng))
            env.step(actions[0], actions[1])

        if not env.is_terminal():
            remaining = [sum(p.current_hp for p in side.roster if p.alive) for side in state.sides]
            if remaining[0] == remaining[1]:
                state.winner = None
            else:
                state.winner = 0 if remaining[0] > remaining[1] else 1
            state.ended_reason = "max_turns"

        winner_name = "draw" if state.winner is None else state.sides[state.winner].name
        return BattleResult(
            winner_side=state.winner,
            winner_name=winner_name,
            turns=max(0, state.turn - 1),
            battle_log=state.history,
            ended_reason=state.ended_reason or ("draw" if state.winner is None else "win"),
            seed=seed,
            team_snapshots=self._build_snapshots(state),
        )

    def _choose(self, policy: Policy, state, side_index: int, actions: Sequence[Action], rng: random.Random) -> Action:
        try:
            choice = policy.choose_action(state, side_index, actions, rng=rng)
        except TypeError:
            choice = policy.choose_action(state, side_index, actions)
        if choice not in actions:
            return actions[0]
        return choice

    def _build_snapshots(self, state) -> list[TeamSnapshot]:
        snapshots: list[TeamSnapshot] = []
        for side_index, side in enumerate(state.sides):
            pets = []
            for pet_index, pet in enumerate(side.roster):
                pets.append(
                    {
                        "slot_index": pet_index,
                        "pet_name": pet.base.pet.name,
                        "alive": pet.alive,
                        "current_hp": pet.current_hp,
                        "max_hp": pet.max_hp,
                        "energy": pet.energy,
                        "active": pet_index == side.active_index,
                    }
                )
            snapshots.append(TeamSnapshot(side=side_index, name=side.name, pets=pets))
        return snapshots


def simulate_battle(team_a: TeamInput, team_b: TeamInput, policy_a: Policy, policy_b: Policy, seed: int = 0, max_turns: int = 50, loader: DataLoader | None = None) -> BattleResult:
    simulator = BattleSimulator(loader)
    return simulator.run(team_a=team_a, team_b=team_b, policy_a=policy_a, policy_b=policy_b, seed=seed, max_turns=max_turns)
