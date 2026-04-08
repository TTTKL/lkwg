"""Battle log collector for Stage 2 automated matches."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import json

from engine.models import BattleResult


class BattleLogger:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.payload: dict[str, Any] = {}

    def start_match(self, *, seed: int, team_a: str, team_b: str, agent_a: str, agent_b: str) -> None:
        self.payload = {
            "seed": seed,
            "team_a": team_a,
            "team_b": team_b,
            "agent_a": agent_a,
            "agent_b": agent_b,
            "turns": [],
        }

    def log_turn(self, *, turn: int, action_a: dict[str, Any], action_b: dict[str, Any], step_result: dict[str, Any]) -> None:
        if not self.enabled:
            return
        self.payload.setdefault("turns", []).append(
            {
                "turn": turn,
                "action_a": action_a,
                "action_b": action_b,
                "terminal": step_result.get("terminal", False),
                "winner": step_result.get("winner"),
                "event_types": [event.event_type for event in step_result.get("events", [])],
                "events": [
                    {
                        "turn": event.turn,
                        "phase": event.phase,
                        "event_type": event.event_type,
                        "side": event.side,
                        "actor": event.actor,
                        "target": event.target,
                        "action": event.action,
                        "value": event.value,
                        "details": event.details,
                    }
                    for event in step_result.get("events", [])
                ],
            }
        )

    def finish_match(self, result: BattleResult) -> dict[str, Any]:
        if not self.enabled:
            return {}
        self.payload["result"] = {
            "winner_side": result.winner_side,
            "winner_name": result.winner_name,
            "turns": result.turns,
            "ended_reason": result.ended_reason,
            "seed": result.seed,
            "team_snapshots": [
                {
                    "side": snapshot.side,
                    "name": snapshot.name,
                    "pets": snapshot.pets,
                }
                for snapshot in result.team_snapshots
            ],
        }
        return self.payload

    def write_json(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
