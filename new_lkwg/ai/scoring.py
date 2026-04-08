"""Heuristic action scoring for the battle simulator."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Sequence

from engine.models import Action, BattlePetState, BattleState
from engine.resolver import estimate_skill_damage

STAT_WEIGHTS = {
    "atk": 18.0,
    "matk": 18.0,
    "def": 12.0,
    "mdef": 12.0,
    "spd": 14.0,
}
KILL_BONUS = 10_000.0
SWITCH_BASELINE = -25.0
WAIT_BASELINE = -200.0
CHARGE_BASELINE = -15.0
LOW_HP_THRESHOLD = 0.35
HEAL_THRESHOLD = 0.45


@dataclass(frozen=True)
class ActionScore:
    action: Action
    score: float
    reasons: List[str] = field(default_factory=list)


def score_actions(state: BattleState, side_index: int, actions: Sequence[Action]) -> List[ActionScore]:
    return [score_action(state, side_index, action) for action in actions]


def score_action(state: BattleState, side_index: int, action: Action) -> ActionScore:
    side = state.sides[side_index]
    enemy = state.sides[1 - side_index]
    actor = side.active
    target = enemy.active

    if action.kind == "skill" and action.skill is not None:
        return _score_skill_action(actor, target, action)
    if action.kind == "switch":
        return _score_switch_action(side, enemy, action)
    if action.kind == "charge":
        return _score_charge_action(actor, action)
    return ActionScore(action=action, score=WAIT_BASELINE, reasons=["wait_penalty"])


def _score_skill_action(actor: BattlePetState, target: BattlePetState, action: Action) -> ActionScore:
    skill = action.skill
    assert skill is not None

    score = 0.0
    reasons: List[str] = []
    predicted_damage = estimate_skill_damage(actor, target, skill)
    target_hp = target.current_hp
    hp_ratio = actor.current_hp / max(1, actor.max_hp)

    if predicted_damage >= target_hp and predicted_damage > 0:
        score += KILL_BONUS + predicted_damage
        reasons.append(f"kill:{predicted_damage}")
    else:
        score += predicted_damage * 1.2
        if predicted_damage:
            reasons.append(f"damage:{predicted_damage}")

    if skill.energy:
        score -= skill.energy * 4.0
        reasons.append(f"energy_cost:{skill.energy}")

    heal_value = _heal_score(actor, skill)
    if heal_value:
        score += heal_value
        reasons.append(f"heal:{heal_value:.1f}")
        if hp_ratio <= LOW_HP_THRESHOLD:
            score += 80.0
            reasons.append("low_hp_heal_bonus")

    utility = _utility_score(skill)
    if utility:
        score += utility
        reasons.append(f"utility:{utility:.1f}")

    shield_value = _shield_score(actor, target, skill)
    if shield_value:
        score += shield_value
        reasons.append(f"shield:{shield_value:.1f}")

    status_value = _status_score(skill)
    if status_value:
        score += status_value
        reasons.append(f"status:{status_value:.1f}")

    return ActionScore(action=action, score=score, reasons=reasons)


def _score_switch_action(side, enemy, action: Action) -> ActionScore:
    score = SWITCH_BASELINE
    reasons: List[str] = ["switch_baseline"]

    current = side.active
    candidate = side.roster[action.switch_index] if action.switch_index is not None else None
    if candidate is None or not candidate.alive:
        return ActionScore(action=action, score=-9999.0, reasons=["invalid_switch"])

    current_matchup = _matchup_score(current, enemy.active)
    candidate_matchup = _matchup_score(candidate, enemy.active)
    hp_ratio = current.current_hp / max(1, current.max_hp)
    danger = _best_damage(enemy.active, current)

    if _is_obviously_disadvantaged(current, enemy.active):
        score += 250.0
        reasons.append("disadvantaged_switch")
    if hp_ratio <= LOW_HP_THRESHOLD:
        score += 120.0
        reasons.append("low_hp_switch")

    improvement = candidate_matchup - current_matchup
    score += improvement
    reasons.append(f"matchup_improvement:{improvement:.1f}")

    if danger >= current.current_hp:
        score += 200.0
        reasons.append("incoming_ko_risk")

    return ActionScore(action=action, score=score, reasons=reasons)


def _score_charge_action(actor: BattlePetState, action: Action) -> ActionScore:
    affordable = [skill for skill in actor.base.chosen_skills if skill.energy <= actor.energy]
    score = CHARGE_BASELINE
    reasons = ["charge_baseline"]
    if actor.energy <= 2:
        score += 40.0
        reasons.append("low_energy")
    if not affordable:
        score += 90.0
        reasons.append("no_affordable_skills")
    return ActionScore(action=action, score=score, reasons=reasons)


def _heal_score(actor: BattlePetState, skill) -> float:
    hp_ratio = actor.current_hp / max(1, actor.max_hp)
    total = 0.0
    for effect in skill.battle.get("effects", []):
        effect_type = effect.get("type")
        if effect_type in {"heal", "heal_hp"} and effect.get("target", "self") == "self":
            if "percent" in effect:
                amount = actor.max_hp * (float(effect.get("percent", 0.0)) / 100.0 if float(effect.get("percent", 0.0)) > 1 else float(effect.get("percent", 0.0)))
            else:
                amount = float(effect.get("value", 0.0))
            missing_hp = actor.max_hp - actor.current_hp
            total += min(missing_hp, amount) * (2.2 if hp_ratio <= HEAL_THRESHOLD else 0.6)
        elif effect_type == "energy_restore" and effect.get("target", "self") == "self":
            total += float(effect.get("value", 0.0)) * 10.0
    return total


def _utility_score(skill) -> float:
    total = 0.0
    for effect in skill.battle.get("effects", []):
        effect_type = effect.get("type")
        if effect_type in {"buff", "debuff", "self_buff", "enemy_debuff"}:
            stat = effect.get("stat")
            layers = float(effect.get("layers", 0.0) or 0.0)
            total += STAT_WEIGHTS.get(stat, 8.0) * layers * 0.6
        elif effect_type in {"buff_flat", "debuff_flat"}:
            stat = effect.get("stat")
            value = abs(float(effect.get("value", 0.0) or 0.0))
            total += STAT_WEIGHTS.get(stat, 8.0) * (value / 50.0)
        elif effect_type == "power_permanent_bonus":
            total += float(effect.get("value", 0.0) or 0.0) * 0.8
        elif effect_type == "energy_cost_permanent":
            total += abs(float(effect.get("value", 0.0) or 0.0)) * 12.0
    return total


def _status_score(skill) -> float:
    total = 0.0
    for effect in skill.battle.get("effects", []):
        if effect.get("type") != "status_ailment":
            continue
        stacks = float(effect.get("layers", 1.0) or 1.0)
        if effect.get("target", "enemy") == "enemy":
            total += 35.0 + stacks * 8.0
        else:
            total -= 25.0 + stacks * 6.0
    return total


def _shield_score(actor: BattlePetState, target: BattlePetState, skill) -> float:
    reduction = float(skill.battle.get("damage_reduction", 0.0) or 0.0)
    if reduction <= 0:
        return 0.0
    expected_incoming = _best_damage(target, actor)
    return expected_incoming * reduction * 0.9


def _is_obviously_disadvantaged(actor: BattlePetState, target: BattlePetState) -> bool:
    our_best = _best_damage(actor, target)
    enemy_best = _best_damage(target, actor)
    hp_ratio = actor.current_hp / max(1, actor.max_hp)
    return enemy_best > our_best * 1.3 or enemy_best >= actor.current_hp * 0.7 or hp_ratio <= LOW_HP_THRESHOLD


def _matchup_score(actor: BattlePetState, target: BattlePetState) -> float:
    best_attack = _best_damage(actor, target)
    expected_incoming = _best_damage(target, actor)
    hp_ratio = actor.current_hp / max(1, actor.max_hp)
    return best_attack * 1.1 - expected_incoming * 0.9 + hp_ratio * 80.0


def _best_damage(actor: BattlePetState, target: BattlePetState) -> int:
    affordable = [skill for skill in actor.base.chosen_skills if skill.energy <= actor.energy]
    if not affordable:
        return 0
    return max(estimate_skill_damage(actor, target, skill) for skill in affordable)
