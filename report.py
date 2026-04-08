"""Structured report exporters for Stage 3 evaluation outputs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from result_schema import MatchupEvaluation, RegressionEvaluation, SuiteEvaluation


def write_json_report(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_to_serializable(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def write_csv_report(path: Path, payload: MatchupEvaluation | SuiteEvaluation) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = flatten_records(payload)
    if not rows:
        rows = [{"empty": True}]
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def console_summary(payload: MatchupEvaluation | SuiteEvaluation | RegressionEvaluation) -> str:
    if isinstance(payload, MatchupEvaluation):
        return (
            f"matchup: {payload.agent_a} vs {payload.agent_b}\n"
            f"team_a win rate: {payload.metrics_a.win_rate:.3f}\n"
            f"team_b win rate: {payload.metrics_b.win_rate:.3f}\n"
            f"draw rate: {payload.metrics_a.draw_rate:.3f}\n"
            f"average turns: {payload.metrics_a.average_turns:.2f}"
        )
    if isinstance(payload, SuiteEvaluation):
        return (
            f"suite: {payload.suite_name}\n"
            f"cases: {len(payload.cases)}\n"
            f"agent_a win rate: {payload.overall_metrics_a.win_rate:.3f}\n"
            f"agent_b win rate: {payload.overall_metrics_b.win_rate:.3f}\n"
            f"draw rate: {payload.overall_metrics_a.draw_rate:.3f}\n"
            f"average turns: {payload.overall_metrics_a.average_turns:.2f}"
        )
    return (
        f"regression: {payload.label}\n"
        f"regressions: {len(payload.regressions)}\n"
        f"delta win rate: {payload.deltas.get('win_rate', 0.0):.3f}\n"
        f"delta average turns: {payload.deltas.get('average_turns', 0.0):.2f}"
    )


def flatten_records(payload: MatchupEvaluation | SuiteEvaluation) -> list[dict[str, Any]]:
    if isinstance(payload, MatchupEvaluation):
        return [record.to_dict() for record in payload.records]
    rows: list[dict[str, Any]] = []
    for case in payload.cases:
        for record in case.evaluation.records:
            row = record.to_dict()
            row["suite_name"] = payload.suite_name
            row["case_name"] = case.case_name
            rows.append(row)
    return rows


def _to_serializable(payload: Any) -> Any:
    if hasattr(payload, "to_dict"):
        return payload.to_dict()
    return payload
