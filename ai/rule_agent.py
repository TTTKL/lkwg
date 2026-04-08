"""Rule-based env-only agent for Stage 2 dual-AI battles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ai.base_agent import BaseAgent
from engine.env import BattleEnv
from engine.models import Action

LOW_HP_THRESHOLD = 0.35
HEAL_THRESHOLD = 0.45
KILL_BONUS = 10_000.0
WAIT_PENALTY = -200.0
CHARGE_BASELINE = -15.0
SWITCH_BASELINE = -25.0


@dataclass(frozen=True)
class RuleScore:
    action: Action
    score: float
    reasons: list[str]


class RuleAgent(BaseAgent):
    def __init__(self, name: str = "rule", seed: int | None = None) -> None:
        super().__init__(name=name, seed=seed)
        self.last_scores: list[RuleScore] = []

    def choose_action(self, env: BattleEnv, player_id: int) -> Action:
        observation = self.observe(env, player_id)
        legal = env.get_legal_actions(player_id)
        ranked = [score_action_from_observation(observation, action) for action in legal]
        ranked.sort(key=lambda item: (-item.score, item.action.kind, item.action.label))
        self.last_scores = ranked
        return ranked[0].action


def score_action_from_observation(observation: dict[str, Any], action: Action) -> RuleScore:
    if action.kind == "skill" and action.skill is not None:
        return _score_skill(observation, action)
    if action.kind == "switch":
        return _score_switch(observation, action)
    if action.kind == "charge":
        return _score_charge(observation, action)
    return RuleScore(action=action, score=WAIT_PENALTY, reasons=["wait_penalty"])


def score_observation(observation: dict[str, Any], player_id: int | None = None) -> float:
    side = observation["self"]
    enemy = observation["enemy"]
    winner = observation.get("winner")
    actual_player = observation.get("player_id") if player_id is None else player_id
    if winner == actual_player:
        return 1_000_000.0
    if winner is not None and winner != actual_player:
        return -1_000_000.0

    our_team = side["team"]
    enemy_team = enemy["team"]
    our_hp = sum(pet["hp_ratio"] for pet in our_team if pet["alive"])
    enemy_hp = sum(pet["hp_ratio"] for pet in enemy_team if pet["alive"])
    our_alive = sum(1 for pet in our_team if pet["alive"])
    enemy_alive = sum(1 for pet in enemy_team if pet["alive"])
    active_bonus = side["active"]["hp_ratio"] * 120.0 - enemy["active"]["hp_ratio"] * 120.0
    return (our_hp - enemy_hp) * 500.0 + (our_alive - enemy_alive) * 250.0 + active_bonus


def _score_skill(observation: dict[str, Any], action: Action) -> RuleScore:
    skill = action.skill
    assert skill is not None
    reasons: list[str] = []
    self_active = observation["self"]["active"]
    enemy_active = observation["enemy"]["active"]
    hp_ratio = self_active["hp_ratio"]

    damage = _estimate_skill_damage_from_observation(self_active, enemy_active, action)
    score = damage * 1.2
    if damage:
        reasons.append(f"damage:{damage:.1f}")
    if damage >= enemy_active["hp"] and damage > 0:
        score += KILL_BONUS
        reasons.append("kill")

    energy_cost = skill.energy
    if energy_cost:
        score -= energy_cost * 4.0
        reasons.append(f"energy_cost:{energy_cost}")

    priority = int(skill.battle.get("priority", 0) or 0)
    if priority:
        score += priority * 20.0
        reasons.append(f"priority:{priority}")

    heal_bonus = _heal_bonus(self_active, action)
    if heal_bonus:
        score += heal_bonus
        reasons.append(f"heal:{heal_bonus:.1f}")
        if hp_ratio <= LOW_HP_THRESHOLD:
            score += 80.0
            reasons.append("low_hp_heal_bonus")

    utility_bonus = _utility_bonus(action)
    if utility_bonus:
        score += utility_bonus
        reasons.append(f"utility:{utility_bonus:.1f}")

    shield_bonus = _shield_bonus(enemy_active, action)
    if shield_bonus:
        score += shield_bonus
        reasons.append(f"shield:{shield_bonus:.1f}")

    return RuleScore(action=action, score=score, reasons=reasons)


def _score_switch(observation: dict[str, Any], action: Action) -> RuleScore:
    reasons = ["switch_baseline"]
    score = SWITCH_BASELINE
    team = observation["self"]["team"]
    active = observation["self"]["active"]
    enemy_active = observation["enemy"]["active"]
    if action.switch_index is None or action.switch_index >= len(team):
        return RuleScore(action=action, score=-9999.0, reasons=["invalid_switch"])

    candidate = team[action.switch_index]
    if not candidate["alive"]:
        return RuleScore(action=action, score=-9999.0, reasons=["switch_to_fainted"])

    if active["hp_ratio"] <= LOW_HP_THRESHOLD:
        score += 120.0
        reasons.append("low_hp_switch")

    improvement = _bench_pressure(candidate) - _bench_pressure(active)
    score += improvement
    reasons.append(f"pressure_delta:{improvement:.1f}")

    enemy_pressure = _bench_pressure(enemy_active)
    if enemy_pressure >= active["hp"] * 0.7:
        score += 90.0
        reasons.append("danger_switch")

    return RuleScore(action=action, score=score, reasons=reasons)


def _score_charge(observation: dict[str, Any], action: Action) -> RuleScore:
    active = observation["self"]["active"]
    score = CHARGE_BASELINE
    reasons = ["charge_baseline"]
    affordable = [skill for skill in active["skills"] if skill["energy"] <= active["energy"]]
    if active["energy"] <= 2:
        score += 40.0
        reasons.append("low_energy")
    if not affordable:
        score += 90.0
        reasons.append("no_affordable_skills")
    return RuleScore(action=action, score=score, reasons=reasons)


def _estimate_skill_damage_from_observation(self_active: dict[str, Any], enemy_active: dict[str, Any], action: Action) -> float:
    skill = action.skill
    if skill is None:
        return 0.0
    damage_type = skill.battle.get("damage_type")
    if damage_type not in {"physical", "magical"}:
        return 0.0
    attack_key = "物攻" if damage_type == "physical" else "魔攻"
    defense_key = "物防" if damage_type == "physical" else "魔防"
    stage_key = "atk" if damage_type == "physical" else "matk"
    enemy_stage_key = "def" if damage_type == "physical" else "mdef"
    attack = _effective_stat(self_active, attack_key, stage_key)
    defense = _effective_stat(enemy_active, defense_key, enemy_stage_key)
    power = float(skill.battle.get("base_power", 0) or skill.power or 0)
    if power <= 0:
        return 0.0
    hits = float(skill.battle.get("hits", 1) or 1)
    stab = 1.25 if skill.type in self_active["types"] else 1.0
    reduction = 0.0
    if enemy_active.get("shield"):
        reduction = float(enemy_active["shield"].get("reduction", 0.0) or 0.0)
    return max(1.0, (attack / max(1.0, defense)) * 0.9 * power * hits * stab * (1.0 - reduction))


def _effective_stat(pet: dict[str, Any], stat_name: str, stage_key: str) -> float:
    base = float(pet["stats"].get(stat_name, 1) or 1)
    stage = float(pet["stat_stages"].get(stage_key, 0) or 0)
    flat = float(pet["stat_flats"].get(stage_key, 0) or 0)
    return max(1.0, base * max(0.1, 1.0 + stage * 0.1) + flat)


def _heal_bonus(self_active: dict[str, Any], action: Action) -> float:
    skill = action.skill
    if skill is None:
        return 0.0
    total = 0.0
    for effect in skill.battle.get("effects", []):
        effect_type = effect.get("type")
        if effect_type in {"heal", "heal_hp"} and effect.get("target", "self") == "self":
            if "percent" in effect:
                raw = float(effect.get("percent", 0.0) or 0.0)
                ratio = raw / 100.0 if raw > 1 else raw
                amount = self_active["max_hp"] * ratio
            else:
                amount = float(effect.get("value", 0.0) or 0.0)
            missing = self_active["max_hp"] - self_active["hp"]
            total += min(missing, amount) * (2.2 if self_active["hp_ratio"] <= HEAL_THRESHOLD else 0.6)
        elif effect_type == "energy_restore" and effect.get("target", "self") == "self":
            total += float(effect.get("value", 0.0) or 0.0) * 10.0
    return total


def _utility_bonus(action: Action) -> float:
    skill = action.skill
    if skill is None:
        return 0.0
    total = 0.0
    for effect in skill.battle.get("effects", []):
        effect_type = effect.get("type")
        if effect_type in {"buff", "debuff", "self_buff", "enemy_debuff"}:
            total += abs(float(effect.get("layers", 0.0) or 0.0)) * 10.0
        elif effect_type in {"buff_flat", "debuff_flat"}:
            total += abs(float(effect.get("value", 0.0) or 0.0)) / 6.0
        elif effect_type == "status_ailment":
            total += 35.0 + abs(float(effect.get("layers", 1.0) or 1.0)) * 8.0
        elif effect_type == "power_permanent_bonus":
            total += float(effect.get("value", 0.0) or 0.0) * 0.8
        elif effect_type == "energy_cost_permanent":
            total += abs(float(effect.get("value", 0.0) or 0.0)) * 12.0
    return total


def _shield_bonus(enemy_active: dict[str, Any], action: Action) -> float:
    skill = action.skill
    if skill is None:
        return 0.0
    reduction = float(skill.battle.get("damage_reduction", 0.0) or 0.0)
    if reduction <= 0:
        return 0.0
    enemy_pressure = _bench_pressure(enemy_active)
    return enemy_pressure * reduction * 0.9


def _bench_pressure(pet: dict[str, Any]) -> float:
    best = 0.0
    for skill in pet["skills"]:
        if skill["category"] in {"物攻", "魔攻"}:
            best = max(best, float(skill.get("power", 0) or 0))
    return best + pet["hp_ratio"] * 80.0 + pet["energy"] * 5.0
