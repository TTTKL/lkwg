"""Stage 3 test suite definitions and execution helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai.base_agent import BaseAgent
from arena import Arena
from engine.env import TeamInput
from engine.loader import DataLoader
from metrics import merge_metrics
from result_schema import SuiteCaseResult, SuiteEvaluation


@dataclass(frozen=True)
class EvaluationCase:
    name: str
    team_a: TeamInput
    team_b: TeamInput
    num_battles: int = 10
    seed: int = 0
    max_turns: int = 50
    mirror_enabled: bool = True
    swap_enabled: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvaluationSuite:
    name: str
    cases: list[EvaluationCase]
    metadata: dict[str, Any] = field(default_factory=dict)


def run_test_suite(
    arena: Arena,
    suite: EvaluationSuite,
    agent_a: BaseAgent,
    agent_b: BaseAgent,
    *,
    capture_logs: bool = False,
    log_dir: Path | None = None,
) -> SuiteEvaluation:
    case_results: list[SuiteCaseResult] = []
    for case in suite.cases:
        case_log_dir = None
        if capture_logs and log_dir is not None:
            case_log_dir = log_dir / case.name
        evaluation = arena.evaluate_matchup(
            case.team_a,
            case.team_b,
            agent_a,
            agent_b,
            num_battles=case.num_battles,
            seed=case.seed,
            max_turns=case.max_turns,
            mirror_enabled=case.mirror_enabled,
            swap_enabled=case.swap_enabled,
            capture_logs=capture_logs,
            log_dir=case_log_dir,
        )
        case_results.append(
            SuiteCaseResult(
                suite_name=suite.name,
                case_name=case.name,
                evaluation=evaluation,
                metadata=dict(case.metadata),
            )
        )

    overall_a = merge_metrics([case.evaluation.metrics_a for case in case_results])
    overall_b = merge_metrics([case.evaluation.metrics_b for case in case_results])
    return SuiteEvaluation(
        suite_name=suite.name,
        cases=case_results,
        overall_metrics_a=overall_a,
        overall_metrics_b=overall_b,
        metadata=dict(suite.metadata),
    )


def build_default_suite(loader: DataLoader, *, name: str = "default", num_battles: int = 10, seed: int = 0, max_turns: int = 50) -> EvaluationSuite:
    teams = loader.list_non_empty_teams()
    if len(teams) >= 2:
        cases = [
            EvaluationCase(name=f"{teams[0]}_vs_{teams[1]}", team_a=teams[0], team_b=teams[1], num_battles=num_battles, seed=seed, max_turns=max_turns),
        ]
        if len(teams) >= 4:
            cases.append(EvaluationCase(name=f"{teams[2]}_vs_{teams[3]}", team_a=teams[2], team_b=teams[3], num_battles=num_battles, seed=seed + 1000, max_turns=max_turns))
    else:
        cases = [
            EvaluationCase(
                name="tmp_batch_default",
                team_a=loader.project_root / "tmp_batch" / "team_a.json",
                team_b=loader.project_root / "tmp_batch" / "team_b.json",
                num_battles=num_battles,
                seed=seed,
                max_turns=max_turns,
            )
        ]
    return EvaluationSuite(name=name, cases=cases)
