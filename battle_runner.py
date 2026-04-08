"""Battle runner for Stage 2 env-driven dual-AI matches."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ai.base_agent import BaseAgent
from battle_logger import BattleLogger
from engine.env import BattleEnv, TeamInput
from engine.loader import DataLoader
from engine.models import Action, BattleResult, TeamSnapshot


@dataclass
class BattleRunnerResult:
    battle_result: BattleResult
    log_payload: dict | None = None


class BattleRunner:
    def __init__(self, loader: DataLoader | None = None, logger: BattleLogger | None = None) -> None:
        self.loader = loader or DataLoader(Path(__file__).resolve().parent)
        self.logger = logger or BattleLogger(enabled=False)

    def run(
        self,
        team_a: TeamInput,
        team_b: TeamInput,
        agent_a: BaseAgent,
        agent_b: BaseAgent,
        *,
        seed: int = 0,
        max_turns: int = 50,
    ) -> BattleRunnerResult:
        env = BattleEnv(loader=self.loader)
        state = env.reset(team_a, team_b, seed=seed)
        agent_a.reset(player_id=0, seed=seed)
        agent_b.reset(player_id=1, seed=seed + 1)
        self.logger.start_match(
            seed=seed,
            team_a=state.sides[0].name,
            team_b=state.sides[1].name,
            agent_a=agent_a.name,
            agent_b=agent_b.name,
        )

        while not env.is_terminal() and state.turn <= max_turns:
            chosen_a = self._coerce_action(env, 0, agent_a.choose_action(env, 0))
            chosen_b = self._coerce_action(env, 1, agent_b.choose_action(env, 1))
            turn_no = state.turn
            step_result = env.step(chosen_a, chosen_b)
            self.logger.log_turn(
                turn=turn_no,
                action_a=self._action_summary(chosen_a),
                action_b=self._action_summary(chosen_b),
                step_result=step_result,
            )

        if not env.is_terminal():
            remaining = [sum(p.current_hp for p in side.roster if p.alive) for side in state.sides]
            if remaining[0] == remaining[1]:
                state.winner = None
            else:
                state.winner = 0 if remaining[0] > remaining[1] else 1
            state.ended_reason = "max_turns"

        result = BattleResult(
            winner_side=state.winner,
            winner_name="draw" if state.winner is None else state.sides[state.winner].name,
            turns=max(0, state.turn - 1),
            battle_log=state.history,
            ended_reason=state.ended_reason or ("draw" if state.winner is None else "win"),
            seed=seed,
            team_snapshots=self._build_snapshots(state),
        )
        payload = self.logger.finish_match(result)
        return BattleRunnerResult(battle_result=result, log_payload=payload or None)

    def _coerce_action(self, env: BattleEnv, player_id: int, action_like: Action | int) -> Action:
        legal = env.get_legal_actions(player_id)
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

    def _action_summary(self, action: Action) -> dict:
        return {
            "action_id": action.action_id,
            "kind": action.kind,
            "label": action.label,
            "skill_index": action.skill_index,
            "switch_index": action.switch_index,
        }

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
