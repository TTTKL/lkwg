"""Run Stage 2 dual-AI automated battles from the command line."""

from __future__ import annotations

import argparse
import json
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


def build_agent(name: str, seed: int | None) -> object:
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
    parser = argparse.ArgumentParser(description="Run Stage 2 dual-AI automated battles.")
    parser.add_argument("--team-a", help="Team name or team JSON path for side A")
    parser.add_argument("--team-b", help="Team name or team JSON path for side B")
    parser.add_argument("--agent-a", choices=["random", "rule", "greedy"], default="rule")
    parser.add_argument("--agent-b", choices=["random", "rule", "greedy"], default="greedy")
    parser.add_argument("-n", "--num-battles", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-turns", type=int, default=50)
    parser.add_argument("--capture-logs", action="store_true")
    parser.add_argument("--output", help="Optional JSON file for arena summary and match payloads")
    args = parser.parse_args()

    loader = DataLoader(ROOT)
    default_team_a, default_team_b = fallback_teams(loader)
    team_a = _coerce_team_input(args.team_a, default_team_a)
    team_b = _coerce_team_input(args.team_b, default_team_b)

    arena = Arena(loader=loader)
    result = arena.run_series(
        team_a,
        team_b,
        build_agent(args.agent_a, args.seed),
        build_agent(args.agent_b, args.seed + 1000),
        num_battles=args.num_battles,
        seed=args.seed,
        max_turns=args.max_turns,
        capture_logs=args.capture_logs,
    )

    print(f"agent_a: {result.summary['agent_a']}")
    print(f"agent_b: {result.summary['agent_b']}")
    print(f"agent_a win rate: {result.summary['agent_a_win_rate']:.3f}")
    print(f"agent_b win rate: {result.summary['agent_b_win_rate']:.3f}")
    print(f"draw rate: {result.summary['draw_rate']:.3f}")
    print(f"average turns: {result.summary['average_turns']:.2f}")

    if args.output:
        payload = {
            "summary": result.summary,
            "matches": [match.log_payload for match in result.matches if match.log_payload is not None],
        }
        output_path = Path(args.output).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"saved to: {output_path}")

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
