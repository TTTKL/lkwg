"""Run a Stage 3 regression evaluation from the command line."""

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
from metrics import compute_regression_deltas
from report import console_summary, write_json_report
from result_schema import AggregateMetrics, MatchRecord, MatchupEvaluation, RegressionEvaluation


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
    parser = argparse.ArgumentParser(description="Run a Stage 3 regression evaluation.")
    parser.add_argument("--label", default="stage3_regression")
    parser.add_argument("--team-a", help="Team name or team JSON path for side A")
    parser.add_argument("--team-b", help="Team name or team JSON path for side B")
    parser.add_argument("--agent-a", choices=["random", "rule", "greedy"], default="rule")
    parser.add_argument("--agent-b", choices=["random", "rule", "greedy"], default="greedy")
    parser.add_argument("-n", "--num-battles", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-turns", type=int, default=50)
    parser.add_argument("--baseline-json", help="Optional baseline matchup JSON")
    parser.add_argument("--json-output", help="Optional regression JSON output path")
    args = parser.parse_args()

    loader = DataLoader(ROOT)
    default_team_a, default_team_b = fallback_teams(loader)
    team_a = _coerce_team_input(args.team_a, default_team_a)
    team_b = _coerce_team_input(args.team_b, default_team_b)

    arena = Arena(loader=loader)
    current = arena.evaluate_matchup(
        team_a,
        team_b,
        build_agent(args.agent_a, args.seed),
        build_agent(args.agent_b, args.seed + 1000),
        num_battles=args.num_battles,
        seed=args.seed,
        max_turns=args.max_turns,
    )
    baseline = None
    if args.baseline_json:
        baseline = load_matchup_evaluation(Path(args.baseline_json).resolve())

    deltas = compute_regression_deltas(current.metrics_a, None if baseline is None else baseline.metrics_a)
    regressions = []
    if deltas.get("win_rate", 0.0) < -0.05:
        regressions.append("win_rate_drop")
    if deltas.get("average_turns", 0.0) > 5.0:
        regressions.append("average_turns_spike")

    evaluation = RegressionEvaluation(
        label=args.label,
        current=current,
        baseline=baseline,
        deltas=deltas,
        regressions=regressions,
    )

    print(console_summary(evaluation))
    if args.json_output:
        path = write_json_report(Path(args.json_output).resolve(), evaluation)
        print(f"json saved to: {path}")
    return 0


def load_matchup_evaluation(path: Path) -> MatchupEvaluation:
    payload = json.loads(path.read_text(encoding="utf-8"))
    metrics_a = AggregateMetrics(**payload["metrics_a"])
    metrics_b = AggregateMetrics(**payload["metrics_b"])
    records = [MatchRecord(**record) for record in payload["records"]]
    return MatchupEvaluation(
        evaluation_type=payload["evaluation_type"],
        agent_a=payload["agent_a"],
        agent_b=payload["agent_b"],
        team_a=payload["team_a"],
        team_b=payload["team_b"],
        seed_start=payload["seed_start"],
        max_turns=payload["max_turns"],
        mirror_enabled=payload["mirror_enabled"],
        swap_enabled=payload["swap_enabled"],
        metrics_a=metrics_a,
        metrics_b=metrics_b,
        records=records,
        metadata=payload.get("metadata", {}),
    )


def _coerce_team_input(raw: str | None, fallback: object) -> object:
    if not raw:
        return fallback
    candidate = Path(raw)
    if candidate.exists():
        return candidate.resolve()
    return raw


if __name__ == "__main__":
    raise SystemExit(main())
