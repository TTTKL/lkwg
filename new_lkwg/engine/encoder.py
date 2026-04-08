"""State encoder for AI-facing battle observations."""

from __future__ import annotations

from typing import Dict, List

from engine.models import Action, BattlePetState, BattleState
from engine.rules import BattleRules


class Encoder:
    def encode(self, state: BattleState, player_id: int, *, rules: BattleRules, legal_actions: List[Action] | None = None) -> Dict[str, object]:
        legal = legal_actions if legal_actions is not None else rules.legal_actions(state, player_id)
        enemy_id = 1 - player_id
        return {
            "turn": state.turn,
            "player_id": player_id,
            "winner": state.winner,
            "self": self._encode_side(state.sides[player_id], player_id),
            "enemy": self._encode_side(state.sides[enemy_id], enemy_id),
            "action_mask": rules.legal_action_mask(state, player_id),
            "legal_action_ids": [action.action_id for action in legal],
        }

    def _encode_side(self, side, player_id: int) -> Dict[str, object]:
        active = side.active
        return {
            "player_id": player_id,
            "name": side.name,
            "active_index": side.active_index,
            "fainted_count": side.fainted_count(),
            "active": self._encode_pet(active, active_flag=True),
            "team": [self._encode_pet(pet, active_flag=index == side.active_index) for index, pet in enumerate(side.roster)],
        }

    def _encode_pet(self, pet: BattlePetState, *, active_flag: bool) -> Dict[str, object]:
        return {
            "name": pet.base.pet.name,
            "types": list(pet.base.pet.types),
            "alive": pet.alive,
            "active": active_flag,
            "hp": pet.current_hp,
            "max_hp": pet.max_hp,
            "hp_ratio": 0.0 if pet.max_hp <= 0 else pet.current_hp / pet.max_hp,
            "energy": pet.energy,
            "priority_stage": pet.priority_stage,
            "stats": dict(pet.stats),
            "stat_stages": dict(pet.stat_stages),
            "stat_flats": dict(pet.stat_flats),
            "statuses": [
                {
                    "kind": status.kind,
                    "target": status.target,
                    "stacks": status.stacks,
                    "duration": status.duration,
                }
                for status in pet.statuses
            ],
            "shield": None if pet.shield is None else {"reduction": pet.shield.reduction, "source": pet.shield.source},
            "cooldowns": list(pet.skill_cooldowns),
            "skills": [
                {
                    "name": skill.name,
                    "type": skill.type,
                    "category": skill.category,
                    "energy": skill.energy,
                    "power": skill.power,
                    "priority": int(skill.battle.get("priority", 0) or 0),
                }
                for skill in pet.base.chosen_skills
            ],
        }

