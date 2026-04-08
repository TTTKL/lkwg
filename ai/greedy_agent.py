"""Greedy one-step lookahead agent for Stage 2 dual-AI battles."""

from __future__ import annotations

from dataclasses import dataclass

from ai.base_agent import BaseAgent
from ai.rule_agent import RuleAgent, score_action_from_observation, score_observation
from engine.env import BattleEnv
from engine.models import Action


@dataclass(frozen=True)
class GreedyScore:
    action: Action
    score: float
    enemy_reply: dict[str, object]


class GreedyAgent(BaseAgent):
    def __init__(self, name: str = "greedy", seed: int | None = None, opponent_model: BaseAgent | None = None) -> None:
        super().__init__(name=name, seed=seed)
        self.opponent_model = opponent_model or RuleAgent(name="rule_proxy")
        self.last_scores: list[GreedyScore] = []

    def choose_action(self, env: BattleEnv, player_id: int) -> Action:
        observation = self.observe(env, player_id)
        legal = env.get_legal_actions(player_id)
        enemy_id = 1 - player_id
        scored: list[GreedyScore] = []

        for action in legal:
            cloned = env.clone()
            enemy_action = self.opponent_model.choose_action(cloned, enemy_id)
            if player_id == 0:
                cloned.step(action, enemy_action)
            else:
                cloned.step(enemy_action, action)
            next_obs = cloned.encode_state(player_id)
            future_score = score_observation(next_obs, player_id=player_id)
            local_score = score_action_from_observation(observation, action).score * 0.05
            scored.append(
                GreedyScore(
                    action=action,
                    score=future_score + local_score,
                    enemy_reply={
                        "action_id": enemy_action.action_id,
                        "kind": enemy_action.kind,
                        "label": enemy_action.label,
                    },
                )
            )

        scored.sort(key=lambda item: (-item.score, item.action.kind, item.action.label))
        self.last_scores = scored
        return scored[0].action
