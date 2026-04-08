"""Structured result schema for Stage 3 evaluation workflows."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class MatchRecord:
    match_index: int
    seed: int
    side_a_agent: str
    side_b_agent: str
    side_a_team: str
    side_b_team: str
    winner_side: int | None
    winner_agent: str
    winner_team: str
    turns: int
    ended_reason: str
    first_player: int = 0
    mirrored: bool = False
    swapped: bool = False
    log_path: str = ""
    diagnostics: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AggregateMetrics:
    num_matches: int
    wins: int
    losses: int
    draws: int
    win_rate: float
    loss_rate: float
    draw_rate: float
    average_turns: float
    median_turns: float
    min_turns: int
    max_turns: int
    std_turns: float
    decisive_rate: float
    non_draw_rate: float
    seeded: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MatchupEvaluation:
    evaluation_type: str
    agent_a: str
    agent_b: str
    team_a: str
    team_b: str
    seed_start: int
    max_turns: int
    mirror_enabled: bool
    swap_enabled: bool
    metrics_a: AggregateMetrics
    metrics_b: AggregateMetrics
    records: list[MatchRecord]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["metrics_a"] = self.metrics_a.to_dict()
        payload["metrics_b"] = self.metrics_b.to_dict()
        payload["records"] = [record.to_dict() for record in self.records]
        return payload


@dataclass(frozen=True)
class SuiteCaseResult:
    suite_name: str
    case_name: str
    evaluation: MatchupEvaluation
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "case_name": self.case_name,
            "evaluation": self.evaluation.to_dict(),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class SuiteEvaluation:
    suite_name: str
    cases: list[SuiteCaseResult]
    overall_metrics_a: AggregateMetrics
    overall_metrics_b: AggregateMetrics
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "cases": [case.to_dict() for case in self.cases],
            "overall_metrics_a": self.overall_metrics_a.to_dict(),
            "overall_metrics_b": self.overall_metrics_b.to_dict(),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class RegressionEvaluation:
    label: str
    current: MatchupEvaluation
    baseline: MatchupEvaluation | None
    deltas: dict[str, float]
    regressions: list[str]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "current": self.current.to_dict(),
            "baseline": None if self.baseline is None else self.baseline.to_dict(),
            "deltas": dict(self.deltas),
            "regressions": list(self.regressions),
            "metadata": dict(self.metadata),
        }
