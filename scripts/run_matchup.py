"""Run a Stage 3 matchup evaluation from the command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.greedy_agent import GreedyAgent
from ai.random_agent import RandomAgent
from ai.rule_agent import RuleAgent
from arena import Arena
from engine.loader import DataLoader
from report import console_summary, write_csv_report, write_json_report


def build_agent(name: str, seed: int | None):
    normalized = name.strip().lower()
    if normalized == "random":
        return RandomAgent(seed=seed)
    if normalized == "rule":
        return RuleAgent(seed=seed)
    if normalized == "greedy":
        return GreedyAgent(seed=seed)
    raise ValueError(f"Unsupported agent: {name}")


def fallback_teams(loader: DataLoader) -> tuple[object, object]:
    teams = loader.list_non_empty_teams()
    if teams:
        return teams[0], teams[1] if len(teams) > 1 else teams[0]
    return ROOT / 'tmp_batch' / 'team_a.json', ROOT / 'tmp_batch' / 'team_b.json'


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Stage 3 matchup evaluation.")
    parser.add_argument("--team-a", help="Team name or team JSON path for side A")
    parser.add_argument("--team-b", help="Team name or team JSON path for side B")
    parser.add_argument("--agent-a", choices=["random", "rule", "greedy"], default="rule")
    parser.add_argument("--agent-b", choices=["random", "rule", "greedy"], default="greedy")
    parser.add_argument("-n", "--num-battles", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-turns", type=int, default=50)
    parser.add_argument("--no-mirror", action="store_true")
    parser.add_argument("--no-swap", action="store_true")
    parser.add_argument("--capture-logs", action="store_true")
    parser.add_argument("--log-dir", help="Optional directory for per-match logs")
    parser.add_argument("--json-output", help="Optional JSON output path")
    parser.add_argument("--csv-output", help="Optional CSV output path")
    args = parser.parse_args()

    loader = DataLoader(ROOT)
    default_team_a, default_team_b = fallback_teams(loader)
    team_a = _coerce_team_input(args.team_a, default_team_a)
    team_b = _coerce_team_input(args.team_b, default_team_b)

    arena = Arena(loader=loader)
    evaluation = arena.evaluate_matchup(
        team_a,
        team_b,
        build_agent(args.agent_a, args.seed),
        build_agent(args.agent_b, args.seed + 1000),
        num_battles=args.num_battles,
        seed=args.seed,
        max_turns=args.max_turns,
        mirror_enabled=not args.no_mirror,
        swap_enabled=not args.no_swap,
        capture_logs=args.capture_logs,
        log_dir=None if not args.log_dir else Path(args.log_dir).resolve(),
    )

    print(console_summary(evaluation))

    if args.json_output:
        path = write_json_report(Path(args.json_output).resolve(), evaluation)
        print(f"json saved to: {path}")
    if args.csv_output:
        path = write_csv_report(Path(args.csv_output).resolve(), evaluation)
        print(f"csv saved to: {path}")
    return 0


def _coerce_team_input(raw: str | None, fallback: object) -> object:
    if not raw:
        return fallback
    candidate = Path(raw)
    if candidate.exists():
        return candidate.resolve()
    return raw


if __name__ == "__main__":
    raise SystemExit(main())
