"""Diagnostics helpers for suspicious or low-signal matches."""

from __future__ import annotations

from battle_runner import BattleRunnerResult


STALL_ACTION_THRESHOLD = 6
NO_DAMAGE_TURN_THRESHOLD = 8
SHORT_MATCH_THRESHOLD = 1


def detect_match_diagnostics(result: BattleRunnerResult) -> list[str]:
    diagnostics: list[str] = []
    battle = result.battle_result
    payload = result.log_payload or {}
    turns = payload.get("turns", [])

    if battle.turns <= SHORT_MATCH_THRESHOLD:
        diagnostics.append("too_short")
    if battle.ended_reason == "max_turns":
        diagnostics.append("hit_turn_cap")
    if not any(event.event_type == "damage" for event in battle.battle_log):
        diagnostics.append("no_damage")

    longest_repeat = _longest_repeat_streak(turns)
    if longest_repeat >= STALL_ACTION_THRESHOLD:
        diagnostics.append("repeated_actions")

    no_damage_turns = _longest_no_damage_streak(turns)
    if no_damage_turns >= NO_DAMAGE_TURN_THRESHOLD:
        diagnostics.append("stalled_match")

    return diagnostics


def _longest_repeat_streak(turns: list[dict]) -> int:
    if not turns:
        return 0
    best = 1
    streak = 1
    previous = _turn_signature(turns[0])
    for turn in turns[1:]:
        current = _turn_signature(turn)
        if current == previous:
            streak += 1
            best = max(best, streak)
        else:
            streak = 1
            previous = current
    return best


def _longest_no_damage_streak(turns: list[dict]) -> int:
    best = 0
    streak = 0
    for turn in turns:
        event_types = set(turn.get("event_types", []))
        if "damage" in event_types:
            streak = 0
            continue
        streak += 1
        best = max(best, streak)
    return best


def _turn_signature(turn: dict) -> tuple:
    action_a = turn.get("action_a", {})
    action_b = turn.get("action_b", {})
    return (
        action_a.get("action_id"),
        action_b.get("action_id"),
        tuple(turn.get("event_types", [])),
    )
