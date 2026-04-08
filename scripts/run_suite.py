"""Run a Stage 3 evaluation suite from the command line."""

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
from test_suites import build_default_suite, run_test_suite


def build_agent(name: str, seed: int | None):
    normalized = name.strip().lower()
    if normalized == "random":
        return RandomAgent(seed=seed)
    if normalized == "rule":
        return RuleAgent(seed=seed)
    if normalized == "greedy":
        return GreedyAgent(seed=seed)
    raise ValueError(f"Unsupported agent: {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Stage 3 evaluation suite.")
    parser.add_argument("--agent-a", choices=["random", "rule", "greedy"], default="rule")
    parser.add_argument("--agent-b", choices=["random", "rule", "greedy"], default="greedy")
    parser.add_argument("--suite-name", default="default")
    parser.add_argument("-n", "--num-battles", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-turns", type=int, default=50)
    parser.add_argument("--capture-logs", action="store_true")
    parser.add_argument("--log-dir", help="Optional directory for per-case logs")
    parser.add_argument("--json-output", help="Optional JSON output path")
    parser.add_argument("--csv-output", help="Optional CSV output path")
    args = parser.parse_args()

    loader = DataLoader(ROOT)
    arena = Arena(loader=loader)
    suite = build_default_suite(loader, name=args.suite_name, num_battles=args.num_battles, seed=args.seed, max_turns=args.max_turns)
    evaluation = run_test_suite(
        arena,
        suite,
        build_agent(args.agent_a, args.seed),
        build_agent(args.agent_b, args.seed + 1000),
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


if __name__ == "__main__":
    raise SystemExit(main())
