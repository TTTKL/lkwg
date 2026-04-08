"""Shared evaluation metrics for Stage 3 benchmarking workflows."""

from __future__ import annotations

from statistics import median, pstdev
from typing import Sequence

from result_schema import AggregateMetrics, MatchRecord


def compute_aggregate_metrics(records: Sequence[MatchRecord], *, perspective_agent: str) -> AggregateMetrics:
    if not records:
        return AggregateMetrics(
            num_matches=0,
            wins=0,
            losses=0,
            draws=0,
            win_rate=0.0,
            loss_rate=0.0,
            draw_rate=0.0,
            average_turns=0.0,
            median_turns=0.0,
            min_turns=0,
            max_turns=0,
            std_turns=0.0,
            decisive_rate=0.0,
            non_draw_rate=0.0,
        )

    turns = [record.turns for record in records]
    wins = sum(1 for record in records if record.winner_agent == perspective_agent)
    draws = sum(1 for record in records if record.winner_side is None)
    losses = len(records) - wins - draws
    decisive = len(records) - draws
    total = len(records)
    return AggregateMetrics(
        num_matches=total,
        wins=wins,
        losses=losses,
        draws=draws,
        win_rate=wins / total,
        loss_rate=losses / total,
        draw_rate=draws / total,
        average_turns=sum(turns) / total,
        median_turns=float(median(turns)),
        min_turns=min(turns),
        max_turns=max(turns),
        std_turns=float(pstdev(turns)) if total > 1 else 0.0,
        decisive_rate=decisive / total,
        non_draw_rate=decisive / total,
    )


def compute_regression_deltas(current: AggregateMetrics, baseline: AggregateMetrics | None) -> dict[str, float]:
    if baseline is None:
        return {}
    return {
        "win_rate": current.win_rate - baseline.win_rate,
        "loss_rate": current.loss_rate - baseline.loss_rate,
        "draw_rate": current.draw_rate - baseline.draw_rate,
        "average_turns": current.average_turns - baseline.average_turns,
        "median_turns": current.median_turns - baseline.median_turns,
        "decisive_rate": current.decisive_rate - baseline.decisive_rate,
    }


def merge_metrics(metrics_list: Sequence[AggregateMetrics]) -> AggregateMetrics:
    if not metrics_list:
        return compute_aggregate_metrics([], perspective_agent="")

    num_matches = sum(item.num_matches for item in metrics_list)
    if num_matches <= 0:
        return compute_aggregate_metrics([], perspective_agent="")

    weighted_average_turns = sum(item.average_turns * item.num_matches for item in metrics_list) / num_matches
    weighted_median_turns = sum(item.median_turns * item.num_matches for item in metrics_list) / num_matches
    weighted_std_turns = sum(item.std_turns * item.num_matches for item in metrics_list) / num_matches
    return AggregateMetrics(
        num_matches=num_matches,
        wins=sum(item.wins for item in metrics_list),
        losses=sum(item.losses for item in metrics_list),
        draws=sum(item.draws for item in metrics_list),
        win_rate=sum(item.wins for item in metrics_list) / num_matches,
        loss_rate=sum(item.losses for item in metrics_list) / num_matches,
        draw_rate=sum(item.draws for item in metrics_list) / num_matches,
        average_turns=weighted_average_turns,
        median_turns=weighted_median_turns,
        min_turns=min(item.min_turns for item in metrics_list),
        max_turns=max(item.max_turns for item in metrics_list),
        std_turns=weighted_std_turns,
        decisive_rate=sum((item.num_matches - item.draws) for item in metrics_list) / num_matches,
        non_draw_rate=sum((item.num_matches - item.draws) for item in metrics_list) / num_matches,
    )
