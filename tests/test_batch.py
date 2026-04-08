"""Batch simulation tests."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.loader import DataLoader
from scripts.run_batch import run_batch


class BatchSimulationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.loader = DataLoader(ROOT)
        self.teams = self.loader.list_non_empty_teams()
        self.teams_raw = self.loader.load_teams_raw().get("teams", {})
        if self.teams:
            self.team_a_name = self.teams[0]
            self.team_b_name = self.teams[1] if len(self.teams) > 1 else self.teams[0]
        else:
            self.team_a_name = None
            self.team_b_name = None

    def _write_team_file(self, directory: Path, team_name: str, filename: str) -> Path:
        path = directory / filename
        path.write_text(json.dumps({"team": self.teams_raw[team_name]}, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def test_run_batch_saves_reproducible_json_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir_name:
            tmp_dir = Path(tmp_dir_name)
            if self.team_a_name and self.team_b_name:
                team_a_path = self._write_team_file(tmp_dir, self.team_a_name, "team_a.json")
                team_b_path = self._write_team_file(tmp_dir, self.team_b_name, "team_b.json")
                expected_a_len = len(self.teams_raw[self.team_a_name])
                expected_b_len = len(self.teams_raw[self.team_b_name])
            else:
                team_a_path = ROOT / 'tmp_batch' / 'team_a.json'
                team_b_path = ROOT / 'tmp_batch' / 'team_b.json'
                expected_a_len = len(json.loads(team_a_path.read_text(encoding='utf-8'))['team'])
                expected_b_len = len(json.loads(team_b_path.read_text(encoding='utf-8'))['team'])
            output_a = tmp_dir / "batch_a.json"
            output_b = tmp_dir / "batch_b.json"

            report_a = run_batch(
                team_a_path=team_a_path,
                team_b_path=team_b_path,
                num_battles=3,
                seed=123,
                policy_a_name="heuristic",
                policy_b_name="random",
                output_path=output_a,
                max_turns=6,
                loader=self.loader,
            )
            report_b = run_batch(
                team_a_path=team_a_path,
                team_b_path=team_b_path,
                num_battles=3,
                seed=123,
                policy_a_name="heuristic",
                policy_b_name="random",
                output_path=output_b,
                max_turns=6,
                loader=self.loader,
            )

            self.assertTrue(output_a.exists())
            saved_report = json.loads(output_a.read_text(encoding="utf-8"))
            self.assertEqual(saved_report["summary"], report_a["summary"])
            self.assertEqual(report_a["summary"], report_b["summary"])
            self.assertEqual(report_a["skill_usage"], report_b["skill_usage"])
            self.assertEqual(len(report_a["team_a"]["pets"]), expected_a_len)
            self.assertEqual(len(report_a["team_b"]["pets"]), expected_b_len)
            self.assertIn("average_turns", report_a["summary"])
            self.assertIn("overall", report_a["skill_usage"])


if __name__ == "__main__":
    unittest.main()
