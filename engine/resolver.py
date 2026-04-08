"""Turn resolution primitives for the standalone battle engine."""

from __future__ import annotations

import re
from random import Random
from typing import Dict, List, Sequence, Tuple

from engine.loader import ATK, DEF, HP, MATK, MDEF, SPD
from engine.models import Action, BattleEvent, BattlePetState, BattleState, ShieldState, StatusInstance, TeamPetSelection
from engine.type_chart import TypeChart, get_default_type_chart

STAT_KEYS = {"atk": ATK, "matk": MATK, "def": DEF, "mdef": MDEF, "spd": SPD}
END_OF_TURN_STATUS = {"burn": 0.03, "poison": 0.04}


def build_pet_state(selection: TeamPetSelection, initial_energy: int, initial_priority: int = 1) -> BattlePetState:
    stats = dict(selection.effective_stats or selection.pet.stats)
    max_hp = max(1, int(stats.get(HP, 100) or 100))
    skill_count = max(4, len(selection.chosen_skills))
    return BattlePetState(
        base=selection,
        stats=stats,
        current_hp=max_hp,
        max_hp=max_hp,
        energy=initial_energy,
        priority_stage=initial_priority,
        skill_cooldowns=[0] * skill_count,
    )


def resolve_turn(state: BattleState, actions: Sequence[Action], rng: Random, *, type_chart: TypeChart | None = None) -> List[BattleEvent]:
    start_index = len(state.history)
    chart = type_chart or get_default_type_chart()
    ordered = sorted(actions, key=lambda action: _sort_key(state, action, actions, rng), reverse=True)
    for action in ordered:
        if state.winner is not None:
            break

        side = state.sides[action.actor_side]
        if not side.active.alive:
            continue

        enemy_side = state.sides[1 - action.actor_side]
        enemy_action = _find_enemy_action(actions, action.actor_side)

        if action.kind == "switch":
            _apply_switch(state, action.actor_side, action.switch_index, phase="action")
        elif action.kind == "charge":
            _apply_charge(state, action.actor_side)
        elif action.kind == "skill" and action.skill is not None:
            _apply_skill_action(state, action, enemy_action=enemy_action, type_chart=chart)
        else:
            _apply_wait(state, action.actor_side)

        _check_winner(state)

    if state.winner is None:
        _apply_end_of_turn(state)
        _check_winner(state)

    for side in state.sides:
        active = side.active
        if active.shield and active.shield.expires_end_turn:
            active.shield = None
        _tick_cooldowns(active)

    _promote_fainted_actives(state)
    _check_winner(state)
    state.turn += 1
    return state.history[start_index:]


def estimate_skill_damage(actor: BattlePetState, target: BattlePetState, skill, enemy_action: Action | None = None, *, type_chart: TypeChart | None = None) -> int:
    return _estimate_damage(actor, target, skill, enemy_action, mutate_actor=False, type_chart=type_chart or get_default_type_chart())[0]


def _sort_key(state: BattleState, action: Action, actions: Sequence[Action], rng: Random) -> Tuple[int, int, float]:
    side = state.sides[action.actor_side]
    actor = side.active
    enemy_action = _find_enemy_action(actions, action.actor_side)
    counter_first = 1 if _is_counter_first(action, enemy_action) else 0
    priority = _effective_priority(actor, action)
    speed = _effective_stat(actor, SPD)
    return (counter_first, priority, speed, rng.random())


def _find_enemy_action(actions: Sequence[Action], actor_side: int) -> Action | None:
    enemy_side = 1 - actor_side
    for action in actions:
        if action.actor_side == enemy_side:
            return action
    return None


def _effective_priority(actor: BattlePetState, action: Action) -> int:
    bonus = 0
    if action.kind == "skill" and action.skill is not None:
        bonus = int(action.skill.battle.get("priority", 0) or 0)
    return int(actor.priority_stage) + bonus


def _is_counter_first(action: Action, enemy_action: Action | None) -> bool:
    if action.kind != "skill" or action.skill is None or enemy_action is None or enemy_action.kind != "skill" or enemy_action.skill is None:
        return False
    counters = action.skill.battle.get("counters", [])
    if not counters:
        return False
    enemy_category = enemy_action.skill.battle.get("category") or enemy_action.skill.category
    trigger_key = _counter_trigger_for_skill(enemy_category)
    return any(counter.get("type") == trigger_key for counter in counters)


def _apply_wait(state: BattleState, side_index: int) -> None:
    actor = state.sides[side_index].active
    _log(state, side_index, "action", "wait", actor=actor.base.pet.name)


def _apply_charge(state: BattleState, side_index: int) -> None:
    actor = state.sides[side_index].active
    before = actor.energy
    actor.energy = min(10, actor.energy + 5)
    _log(state, side_index, "action", "charge", actor=actor.base.pet.name, value=actor.energy - before, details={"energy_before": before, "energy_after": actor.energy})


def _apply_switch(state: BattleState, side_index: int, switch_index: int | None, phase: str) -> None:
    side = state.sides[side_index]
    if switch_index is None or switch_index < 0 or switch_index >= len(side.roster):
        return
    target = side.roster[switch_index]
    if not target.alive or switch_index == side.active_index:
        return
    old_name = side.active.base.pet.name
    side.active_index = switch_index
    _clear_on_switch(side.active)
    _log(state, side_index, phase, "switch", actor=old_name, target=side.active.base.pet.name, details={"to_index": switch_index})


def _apply_skill_action(state: BattleState, action: Action, enemy_action: Action | None, *, type_chart: TypeChart) -> None:
    actor_side = action.actor_side
    target_side = 1 - actor_side
    actor = state.sides[actor_side].active
    target = state.sides[target_side].active
    skill = action.skill
    if skill is None:
        return

    actor.energy = max(actor.energy - skill.energy, 0)
    _log(state, actor_side, "action", "use_skill", actor=actor.base.pet.name, target=target.base.pet.name, action=skill.name, details={"energy_after": actor.energy})

    if skill.category == "防御" and action.skill_index is not None:
        _set_defense_cooldown(actor)
    if skill.category == "防御" and skill.battle.get("damage_reduction", 0):
        actor.shield = ShieldState(reduction=float(skill.battle.get("damage_reduction", 0) or 0), source=skill.name)
        _log(state, actor_side, "action", "shield", actor=actor.base.pet.name, action=skill.name, value=actor.shield.reduction)

    total_damage, consumed_energy_bonus = _estimate_damage(actor, target, skill, enemy_action, mutate_actor=True, type_chart=type_chart)
    if consumed_energy_bonus:
        _log(state, actor_side, "effect", "consume_all_energy", actor=actor.base.pet.name, action=skill.name, value=consumed_energy_bonus, details={"energy_after": actor.energy})

    dealt_damage = 0
    if total_damage > 0:
        dealt_damage = _deal_damage(state, actor_side, target_side, skill.name, total_damage)

    _apply_skill_effects(state, actor_side, target_side, skill)
    _apply_recoil_if_any(state, actor_side, skill, dealt_damage)


def _estimate_damage(actor: BattlePetState, target: BattlePetState, skill, enemy_action: Action | None, mutate_actor: bool, *, type_chart: TypeChart) -> Tuple[int, int]:
    damage_type = skill.battle.get("damage_type") or _damage_type_from_category(skill.category)
    if damage_type not in {"physical", "magical"}:
        return 0, 0

    base_power = int(skill.battle.get("base_power", 0) or skill.power or 0)
    bonus_power = 0
    consumed_energy = 0
    for effect in skill.battle.get("effects", []):
        effect_type = effect.get("type")
        if effect_type == "power_permanent_bonus":
            bonus_power += int(effect.get("value", 0) or 0)
        elif effect_type == "consume_all_energy":
            power_per_energy = int(effect.get("power_per_energy", 21) or 21)
            consumed_energy = actor.energy
            base_power += consumed_energy * power_per_energy
            if mutate_actor:
                actor.energy = 0

    if base_power <= 0 and bonus_power <= 0:
        return 0, consumed_energy

    hit_count = int(skill.battle.get("hits", 1) or 1)
    counter_multiplier = _counter_damage_multiplier(skill, enemy_action)
    power_multiplier = 1.0 + actor.stat_stages.get("power", 0) * 0.1
    attack_stat_name = MATK if damage_type == "magical" else ATK
    defend_stat_name = MDEF if damage_type == "magical" else DEF
    attack_stage_key = "matk" if damage_type == "magical" else "atk"
    defend_stage_key = "mdef" if damage_type == "magical" else "def"

    atk_value = actor.stats.get(attack_stat_name, 1)
    def_value = max(1, target.stats.get(defend_stat_name, 1))
    attack_layers = actor.stat_stages.get(attack_stage_key, 0)
    defend_layers = target.stat_stages.get(defend_stage_key, 0)
    ability_multiplier = (1 + max(0, attack_layers) * 0.1 + max(0, -defend_layers) * 0.1) / (1 + max(0, -attack_layers) * 0.1 + max(0, defend_layers) * 0.1)
    stab = 1.25 if skill.type in actor.base.pet.types else 1.0
    type_effect = type_chart.compressed_effectiveness(skill.type, target.base.pet.types)
    reduction = max(0.0, min(0.95, target.shield.reduction if target.shield else 0.0))
    damage_packet = ((base_power * counter_multiplier) + bonus_power) * ability_multiplier * power_multiplier * stab * type_effect
    damage = max(1, round((atk_value / def_value) * 0.9 * damage_packet * hit_count * (1 - reduction)))
    return damage, consumed_energy


def _counter_damage_multiplier(skill, enemy_action: Action | None) -> float:
    if enemy_action is None or enemy_action.kind != "skill" or enemy_action.skill is None:
        return 1.0
    enemy_category = enemy_action.skill.battle.get("category") or enemy_action.skill.category
    trigger_key = _counter_trigger_for_skill(enemy_category)
    for counter in skill.battle.get("counters", []):
        if counter.get("type") == trigger_key:
            return float(counter.get("power_multiplier", 1.0) or 1.0)
    return 1.0


def _apply_skill_effects(state: BattleState, actor_side: int, target_side: int, skill) -> None:
    actor = state.sides[actor_side].active
    target = state.sides[target_side].active

    for effect in skill.battle.get("effects", []):
        effect_type = effect.get("type")
        if effect_type in {"power_permanent_bonus", "consume_all_energy"}:
            continue

        recipient = actor if effect.get("target", "self") == "self" else target
        recipient_side = actor_side if recipient is actor else target_side

        if effect_type in {"buff", "self_buff", "debuff", "enemy_debuff"}:
            _apply_layer_effect(recipient, effect)
            _log(state, recipient_side, "effect", effect_type, actor=recipient.base.pet.name, action=skill.name, details={"stat": effect.get("stat"), "layers": effect.get("layers", 0) or _layers_from_value(effect)})
        elif effect_type in {"buff_flat", "debuff_flat"}:
            _apply_flat_effect(recipient, effect)
            _log(state, recipient_side, "effect", effect_type, actor=recipient.base.pet.name, action=skill.name, details={"stat": effect.get("stat"), "value": effect.get("value", 0)})
        elif effect_type in {"heal_hp", "heal"}:
            healed = _heal(recipient, effect)
            _log(state, recipient_side, "effect", "heal", actor=recipient.base.pet.name, action=skill.name, value=healed)
        elif effect_type == "energy_restore":
            before = recipient.energy
            recipient.energy = min(10, recipient.energy + int(effect.get("value", 0) or 0))
            _log(state, recipient_side, "effect", "restore_energy", actor=recipient.base.pet.name, action=skill.name, value=recipient.energy - before)
        elif effect_type == "status_ailment":
            status = StatusInstance(kind=effect.get("ailment", "unknown"), target=effect.get("target", "enemy"), stacks=int(effect.get("layers", 1) or 1), duration=effect.get("duration"))
            recipient.statuses.append(status)
            _log(state, recipient_side, "effect", "status", actor=recipient.base.pet.name, action=skill.name, details={"kind": status.kind, "stacks": status.stacks, "duration": status.duration})


def _apply_recoil_if_any(state: BattleState, actor_side: int, skill, dealt_damage: int) -> None:
    actor = state.sides[actor_side].active
    desc = skill.desc or ""
    percent_match = re.search(r"失去(\d+)%生命", desc)
    flat_match = re.search(r"扣除自身(\d+)点生命", desc)
    recoil = 0
    if percent_match:
        recoil = max(1, actor.max_hp * int(percent_match.group(1)) // 100)
    elif flat_match:
        recoil = int(flat_match.group(1))
    if recoil:
        actor.current_hp = max(0, actor.current_hp - recoil)
        _log(state, actor_side, "effect", "recoil", actor=actor.base.pet.name, action=skill.name, value=recoil, details={"dealt_damage": dealt_damage, "hp_after": actor.current_hp})
        if actor.current_hp <= 0:
            _set_pet_fainted(state, actor_side, actor, source=skill.name, killer_side=actor_side, killer_name=actor.base.pet.name, killer_slot=state.sides[actor_side].active_index)


def _deal_damage(state: BattleState, actor_side: int, target_side: int, action_name: str, amount: int) -> int:
    attacker = state.sides[actor_side].active
    target = state.sides[target_side].active
    dealt = max(0, int(amount))
    before = target.current_hp
    target.current_hp = max(0, target.current_hp - dealt)
    _log(state, actor_side, "resolution", "damage", actor=attacker.base.pet.name, target=target.base.pet.name, action=action_name, value=dealt, details={"hp_before": before, "hp_after": target.current_hp})
    if target.current_hp <= 0:
        _set_pet_fainted(state, target_side, target, source=action_name, killer_side=actor_side, killer_name=attacker.base.pet.name, killer_slot=state.sides[actor_side].active_index)
    return dealt


def _apply_end_of_turn(state: BattleState) -> None:
    for side_index, side in enumerate(state.sides):
        pet = side.active
        if not pet.alive:
            continue
        for status in list(pet.statuses):
            ratio = END_OF_TURN_STATUS.get(status.kind)
            if ratio:
                damage = max(1, int(pet.max_hp * ratio * max(1, status.stacks)))
                before = pet.current_hp
                pet.current_hp = max(0, pet.current_hp - damage)
                _log(state, side_index, "end", "status_damage", actor=pet.base.pet.name, value=damage, details={"status": status.kind, "stacks": status.stacks, "hp_before": before, "hp_after": pet.current_hp})
                if pet.current_hp <= 0:
                    _set_pet_fainted(state, side_index, pet, source=f"status:{status.kind}", killer_side=None, killer_name="", killer_slot=None)
            if status.duration is not None:
                status.duration -= 1
        pet.statuses = [status for status in pet.statuses if status.duration is None or status.duration > 0]


def _tick_cooldowns(pet: BattlePetState) -> None:
    pet.skill_cooldowns = [max(0, cooldown - 1) for cooldown in pet.skill_cooldowns]


def _promote_fainted_actives(state: BattleState) -> None:
    for side_index, side in enumerate(state.sides):
        if side.active.alive:
            continue
        _promote_next_pet(state, side_index)


def _promote_next_pet(state: BattleState, side_index: int) -> None:
    side = state.sides[side_index]
    current_index = side.active_index
    for index, pet in enumerate(side.roster):
        if pet.alive:
            if index != current_index:
                old_name = side.roster[current_index].base.pet.name if current_index < len(side.roster) else ""
                side.active_index = index
                _clear_on_switch(side.active)
                _log(state, side_index, "forced_switch", "switch", actor=old_name, target=pet.base.pet.name, details={"to_index": index, "forced": True})
            return


def _clear_on_switch(pet: BattlePetState) -> None:
    pet.priority_stage = 1
    pet.stat_stages.clear()
    pet.stat_flats.clear()
    pet.shield = None


def _check_winner(state: BattleState) -> None:
    fainted = [side.fainted_count() for side in state.sides]
    if fainted[0] >= state.faint_limit and fainted[1] >= state.faint_limit:
        state.winner = None
        state.ended_reason = "double_faint_limit"
        return
    if fainted[0] >= state.faint_limit:
        state.winner = 1
        state.ended_reason = "faint_limit"
        return
    if fainted[1] >= state.faint_limit:
        state.winner = 0
        state.ended_reason = "faint_limit"
        return
    alive = [side.has_remaining() for side in state.sides]
    if alive == [True, False]:
        state.winner = 0
        state.ended_reason = "all_opponents_fainted"
    elif alive == [False, True]:
        state.winner = 1
        state.ended_reason = "all_opponents_fainted"
    elif alive == [False, False]:
        state.winner = None
        state.ended_reason = "double_faint"


def _effective_stat(pet: BattlePetState, stat_name: str) -> int:
    base = int(pet.stats.get(stat_name, 0) or 0)
    short = _short_stat_name(stat_name)
    layered = 1 + pet.stat_stages.get(short, 0) * 0.1
    flat = pet.stat_flats.get(short, 0)
    return max(1, int(base * max(0.1, layered) + flat))


def _apply_layer_effect(pet: BattlePetState, effect: Dict[str, int]) -> None:
    short = _short_stat_name(effect.get("stat"))
    if not short:
        return
    delta = int(effect.get("layers", 0) or _layers_from_value(effect))
    if effect.get("type") in {"debuff", "enemy_debuff"}:
        delta *= -1
    pet.stat_stages[short] = pet.stat_stages.get(short, 0) + delta


def _apply_flat_effect(pet: BattlePetState, effect: Dict[str, int]) -> None:
    short = _short_stat_name(effect.get("stat"))
    if not short:
        return
    delta = int(effect.get("value", 0) or 0)
    if effect.get("type") == "debuff_flat":
        delta *= -1
    pet.stat_flats[short] = pet.stat_flats.get(short, 0) + delta


def _heal(pet: BattlePetState, effect: Dict[str, int]) -> int:
    before = pet.current_hp
    if "percent" in effect:
        percent_value = float(effect.get("percent", 0) or 0)
        ratio = percent_value / 100.0 if percent_value > 1 else percent_value
        amount = int(pet.max_hp * ratio)
    else:
        amount = int(effect.get("value", 0) or 0)
    pet.current_hp = min(pet.max_hp, pet.current_hp + max(0, amount))
    return pet.current_hp - before


def _set_pet_fainted(state: BattleState, side_index: int, pet: BattlePetState, source: str, killer_side: int | None, killer_name: str, killer_slot: int | None) -> None:
    if not pet.alive:
        return
    pet.alive = False
    pet.current_hp = 0
    pet.fainted_turn = state.turn
    _log(state, side_index, "resolution", "faint", actor=pet.base.pet.name, action=source, details={"killer_side": killer_side, "killer": killer_name, "killer_slot": killer_slot})


def _damage_type_from_category(category: str) -> str | None:
    if category == "魔攻":
        return "magical"
    if category == "物攻":
        return "physical"
    return None


def _counter_trigger_for_skill(category: str) -> str:
    if category == "防御":
        return "应对防御"
    if category == "状态":
        return "应对状态"
    return "应对攻击"


def _short_stat_name(stat_name: str | None) -> str:
    if not stat_name:
        return ""
    for short, full in STAT_KEYS.items():
        if full == stat_name or short == stat_name:
            return short
    mapping = {"攻击": "atk", "防御": "def", "特攻": "matk", "特防": "mdef", "速度": "spd", "威力": "power", "生命": HP}
    return mapping.get(stat_name, stat_name)


def _layers_from_value(effect: Dict[str, int]) -> int:
    value = int(effect.get("value", 0) or 0)
    return round(value / 10) if value else 0



def _set_defense_cooldown(pet: BattlePetState) -> None:
    for index, skill in enumerate(pet.base.chosen_skills):
        if skill.category == "防御":
            if index >= len(pet.skill_cooldowns):
                pet.skill_cooldowns.extend([0] * (index + 1 - len(pet.skill_cooldowns)))
            pet.skill_cooldowns[index] = 2


def _log(state: BattleState, side: int, phase: str, event_type: str, actor: str = "", target: str = "", action: str = "", value: float = 0, details: Dict[str, object] | None = None) -> None:
    state.history.append(
        BattleEvent(
            turn=state.turn,
            phase=phase,
            event_type=event_type,
            side=side,
            actor=actor,
            target=target,
            action=action,
            value=value,
            details=details or {},
        )
    )


