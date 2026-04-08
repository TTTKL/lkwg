"""Run one reproducible battle-engine match from project data."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.random_policy import RandomPolicy
from engine.loader import DataLoader
from engine.simulator import simulate_battle


def _fallback_team_paths() -> tuple[Path, Path]:
    return ROOT / 'tmp_batch' / 'team_a.json', ROOT / 'tmp_batch' / 'team_b.json'


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one minimal engine match.")
    parser.add_argument("--team-a", help="Team name for side A")
    parser.add_argument("--team-b", help="Team name for side B")
    parser.add_argument("--seed", type=int, default=7, help="Shared battle seed")
    parser.add_argument("--max-turns", type=int, default=20, help="Turn cap")
    args = parser.parse_args()

    loader = DataLoader(ROOT)
    teams = loader.list_non_empty_teams()

    if teams:
        team_a = args.team_a or teams[0]
        team_b = args.team_b or (teams[1] if len(teams) > 1 else teams[0])
    else:
        team_a, team_b = _fallback_team_paths()

    result = simulate_battle(team_a, team_b, RandomPolicy(), RandomPolicy(), seed=args.seed, max_turns=args.max_turns, loader=loader)

    print(f"match: {team_a} vs {team_b}")
    print(f"winner: {result.winner_name}")
    print(f"turns: {result.turns}")
    print(f"ended_reason: {result.ended_reason}")
    print("last events:")
    for event in result.battle_log[-8:]:
        print(f"  T{event.turn} | {event.phase} | {event.event_type} | side={event.side} | actor={event.actor} | target={event.target} | action={event.action} | value={event.value} | details={event.details}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
