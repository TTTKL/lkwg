"""Tests for the Stage 3 evaluation platform."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.random_agent import RandomAgent
from arena import Arena
from battle_logger import BattleLogger
from battle_runner import BattleRunner, BattleRunnerResult
from diagnostics import detect_match_diagnostics
from engine.loader import DataLoader
from metrics import compute_aggregate_metrics, compute_regression_deltas
from report import console_summary, write_csv_report, write_json_report
from result_schema import MatchRecord, RegressionEvaluation
from test_suites import build_default_suite, run_test_suite


class MetricsTest(unittest.TestCase):
    def test_compute_aggregate_metrics(self) -> None:
        records = [
            MatchRecord(0, 1, "a", "b", "ta", "tb", 0, "a", "ta", 3, "win"),
            MatchRecord(1, 2, "a", "b", "ta", "tb", 1, "b", "tb", 5, "win"),
            MatchRecord(2, 3, "a", "b", "ta", "tb", None, "draw", "draw", 7, "draw"),
        ]
        metrics = compute_aggregate_metrics(records, perspective_agent="a")
        self.assertEqual(metrics.wins, 1)
        self.assertEqual(metrics.losses, 1)
        self.assertEqual(metrics.draws, 1)
        self.assertAlmostEqual(metrics.average_turns, 5.0)

    def test_compute_regression_deltas(self) -> None:
        baseline = compute_aggregate_metrics([MatchRecord(0, 1, "a", "b", "ta", "tb", 0, "a", "ta", 3, "win")], perspective_agent="a")
        current = compute_aggregate_metrics([MatchRecord(0, 1, "a", "b", "ta", "tb", 1, "b", "tb", 6, "win")], perspective_agent="a")
        deltas = compute_regression_deltas(current, baseline)
        self.assertLess(deltas["win_rate"], 0.0)
        self.assertGreater(deltas["average_turns"], 0.0)


class EvaluationPlatformTest(unittest.TestCase):
    def setUp(self) -> None:
        self.loader = DataLoader(ROOT)
        teams = self.loader.list_non_empty_teams()
        if teams:
            self.team_a = teams[0]
            self.team_b = teams[1] if len(teams) > 1 else teams[0]
        else:
            self.team_a = ROOT / 'tmp_batch' / 'team_a.json'
            self.team_b = ROOT / 'tmp_batch' / 'team_b.json'

    def test_evaluate_matchup_emits_variant_records(self) -> None:
        arena = Arena(loader=self.loader)
        evaluation = arena.evaluate_matchup(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), num_battles=2, seed=10, max_turns=5)
        self.assertEqual(len(evaluation.records), 8)
        self.assertEqual(evaluation.metadata["variant_count"], 4)

    def test_run_test_suite_returns_case_results(self) -> None:
        arena = Arena(loader=self.loader)
        suite = build_default_suite(self.loader, num_battles=1, seed=4, max_turns=5)
        evaluation = run_test_suite(arena, suite, RandomAgent(seed=1), RandomAgent(seed=2))
        self.assertTrue(evaluation.cases)
        self.assertGreaterEqual(evaluation.overall_metrics_a.num_matches, 1)

    def test_report_exports_json_and_csv(self) -> None:
        arena = Arena(loader=self.loader)
        evaluation = arena.evaluate_matchup(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), num_battles=1, seed=3, max_turns=5)
        with tempfile.TemporaryDirectory() as tmp_dir_name:
            tmp_dir = Path(tmp_dir_name)
            json_path = write_json_report(tmp_dir / "matchup.json", evaluation)
            csv_path = write_csv_report(tmp_dir / "matchup.csv", evaluation)
            self.assertTrue(json_path.exists())
            self.assertTrue(csv_path.exists())
            self.assertIn("matchup:", console_summary(evaluation))

    def test_diagnostics_flags_turn_cap(self) -> None:
        logger = BattleLogger(enabled=True)
        runner = BattleRunner(loader=self.loader, logger=logger)
        result = runner.run(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), seed=5, max_turns=1)
        diagnostics = detect_match_diagnostics(result)
        self.assertIn("hit_turn_cap", diagnostics)

    def test_regression_evaluation_console_summary(self) -> None:
        arena = Arena(loader=self.loader)
        current = arena.evaluate_matchup(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), num_battles=1, seed=7, max_turns=5)
        regression = RegressionEvaluation(label="demo", current=current, baseline=None, deltas={}, regressions=[])
        self.assertIn("regression:", console_summary(regression))


if __name__ == "__main__":
    unittest.main()
