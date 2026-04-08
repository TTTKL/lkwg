"""Action generation for the standalone battle engine."""

from __future__ import annotations

from typing import List

from engine.models import Action, BattleSideState

SKILL_SLOTS = 4
TEAM_SLOTS = 6
ACTION_SKILL_START = 0
ACTION_SWITCH_START = ACTION_SKILL_START + SKILL_SLOTS
ACTION_CHARGE = ACTION_SWITCH_START + TEAM_SLOTS
ACTION_WAIT = ACTION_CHARGE + 1
ACTION_SPACE_SIZE = ACTION_WAIT + 1


def generate_actions(side: BattleSideState, actor_side: int) -> List[Action]:
    active = side.active
    if not active.alive:
        return _forced_switch_actions(side, actor_side)

    actions: List[Action] = []
    for skill_index in range(SKILL_SLOTS):
        if skill_index >= len(active.base.chosen_skills):
            continue
        skill = active.base.chosen_skills[skill_index]
        cooldown = active.skill_cooldowns[skill_index] if skill_index < len(active.skill_cooldowns) else 0
        if skill.energy <= active.energy and cooldown <= 0:
            actions.append(
                Action(
                    actor_side=actor_side,
                    kind="skill",
                    action_id=ACTION_SKILL_START + skill_index,
                    skill=skill,
                    skill_index=skill_index,
                )
            )

    if active.energy < 10:
        actions.append(Action(actor_side=actor_side, kind="charge", action_id=ACTION_CHARGE))

    actions.extend(_switch_actions(side, actor_side))
    if actions:
        return actions
    return [Action(actor_side=actor_side, kind="wait", action_id=ACTION_WAIT)]


def generate_forced_switch_actions(side: BattleSideState, actor_side: int) -> List[Action]:
    return _forced_switch_actions(side, actor_side)


def action_mask(actions: List[Action]) -> List[int]:
    mask = [0] * ACTION_SPACE_SIZE
    for action in actions:
        if 0 <= action.action_id < ACTION_SPACE_SIZE:
            mask[action.action_id] = 1
    return mask


def _switch_actions(side: BattleSideState, actor_side: int) -> List[Action]:
    actions: List[Action] = []
    for index in range(min(TEAM_SLOTS, len(side.roster))):
        pet = side.roster[index]
        if index == side.active_index or not pet.alive:
            continue
        actions.append(
            Action(
                actor_side=actor_side,
                kind="switch",
                action_id=ACTION_SWITCH_START + index,
                switch_index=index,
            )
        )
    return actions


def _forced_switch_actions(side: BattleSideState, actor_side: int) -> List[Action]:
    actions = _switch_actions(side, actor_side)
    if actions:
        return actions
    return [Action(actor_side=actor_side, kind="wait", action_id=ACTION_WAIT)]
