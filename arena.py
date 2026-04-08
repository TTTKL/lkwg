"""Arena for Stage 2 and Stage 3 automated dual-AI battles."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai.base_agent import BaseAgent
from battle_logger import BattleLogger
from battle_runner import BattleRunner, BattleRunnerResult
from diagnostics import detect_match_diagnostics
from engine.env import TeamInput
from engine.loader import DataLoader
from matchup import build_matchup_variants
from metrics import compute_aggregate_metrics
from result_schema import MatchRecord, MatchupEvaluation


@dataclass
class ArenaResult:
    matches: list[BattleRunnerResult]
    summary: dict[str, Any]


class Arena:
    def __init__(self, loader: DataLoader | None = None) -> None:
        self.loader = loader or DataLoader(Path(__file__).resolve().parent)

    def run_series(
        self,
        team_a: TeamInput,
        team_b: TeamInput,
        agent_a: BaseAgent,
        agent_b: BaseAgent,
        *,
        num_battles: int,
        seed: int = 0,
        max_turns: int = 50,
        capture_logs: bool = False,
    ) -> ArenaResult:
        if num_battles <= 0:
            raise ValueError("num_battles must be positive")

        matches: list[BattleRunnerResult] = []
        totals = {
            "agent_a_wins": 0,
            "agent_b_wins": 0,
            "draws": 0,
            "turns": 0,
        }

        for index in range(num_battles):
            logger = BattleLogger(enabled=capture_logs)
            runner = BattleRunner(loader=self.loader, logger=logger)
            result = runner.run(
                team_a,
                team_b,
                agent_a,
                agent_b,
                seed=seed + index,
                max_turns=max_turns,
            )
            matches.append(result)
            battle = result.battle_result
            totals["turns"] += battle.turns
            if battle.winner_side == 0:
                totals["agent_a_wins"] += 1
            elif battle.winner_side == 1:
                totals["agent_b_wins"] += 1
            else:
                totals["draws"] += 1

        summary = {
            "num_battles": num_battles,
            "seed": seed,
            "max_turns": max_turns,
            "agent_a": agent_a.name,
            "agent_b": agent_b.name,
            "agent_a_wins": totals["agent_a_wins"],
            "agent_b_wins": totals["agent_b_wins"],
            "draws": totals["draws"],
            "agent_a_win_rate": totals["agent_a_wins"] / num_battles,
            "agent_b_win_rate": totals["agent_b_wins"] / num_battles,
            "draw_rate": totals["draws"] / num_battles,
            "average_turns": totals["turns"] / num_battles,
        }
        return ArenaResult(matches=matches, summary=summary)

    def evaluate_matchup(
        self,
        team_a: TeamInput,
        team_b: TeamInput,
        agent_a: BaseAgent,
        agent_b: BaseAgent,
        *,
        num_battles: int,
        seed: int = 0,
        max_turns: int = 50,
        mirror_enabled: bool = True,
        swap_enabled: bool = True,
        capture_logs: bool = False,
        log_dir: Path | None = None,
    ) -> MatchupEvaluation:
        if num_battles <= 0:
            raise ValueError("num_battles must be positive")

        records: list[MatchRecord] = []
        variants = build_matchup_variants(
            team_a,
            team_b,
            agent_a,
            agent_b,
            mirror_enabled=mirror_enabled,
            swap_enabled=swap_enabled,
        )

        match_index = 0
        for battle_offset in range(num_battles):
            match_seed = seed + battle_offset
            for variant in variants:
                logger = BattleLogger(enabled=capture_logs)
                runner = BattleRunner(loader=self.loader, logger=logger)
                result = runner.run(
                    variant.side_a_team,
                    variant.side_b_team,
                    variant.side_a_agent,
                    variant.side_b_agent,
                    seed=match_seed,
                    max_turns=max_turns,
                )
                log_path = ""
                if capture_logs and log_dir is not None:
                    filename = f"{variant.key}_{battle_offset:04d}_seed_{match_seed}.json"
                    log_path = str(logger.write_json(log_dir / filename))

                battle = result.battle_result
                winner_agent = "draw"
                winner_team = "draw"
                if battle.winner_side == 0:
                    winner_agent = variant.side_a_agent.name
                    winner_team = variant.side_a_team_name
                elif battle.winner_side == 1:
                    winner_agent = variant.side_b_agent.name
                    winner_team = variant.side_b_team_name

                records.append(
                    MatchRecord(
                        match_index=match_index,
                        seed=match_seed,
                        side_a_agent=variant.side_a_agent.name,
                        side_b_agent=variant.side_b_agent.name,
                        side_a_team=variant.side_a_team_name,
                        side_b_team=variant.side_b_team_name,
                        winner_side=battle.winner_side,
                        winner_agent=winner_agent,
                        winner_team=winner_team,
                        turns=battle.turns,
                        ended_reason=battle.ended_reason,
                        first_player=_first_player_from_result(result),
                        mirrored=variant.mirrored,
                        swapped=variant.swapped,
                        log_path=log_path,
                        diagnostics=detect_match_diagnostics(result),
                        metadata={"variant": variant.key},
                    )
                )
                match_index += 1

        metrics_a = compute_aggregate_metrics(records, perspective_agent=agent_a.name)
        metrics_b = compute_aggregate_metrics(records, perspective_agent=agent_b.name)
        return MatchupEvaluation(
            evaluation_type="matchup",
            agent_a=agent_a.name,
            agent_b=agent_b.name,
            team_a=variants[0].side_a_team_name,
            team_b=variants[0].side_b_team_name,
            seed_start=seed,
            max_turns=max_turns,
            mirror_enabled=mirror_enabled,
            swap_enabled=swap_enabled,
            metrics_a=metrics_a,
            metrics_b=metrics_b,
            records=records,
            metadata={"variant_count": len(variants), "num_battles": num_battles},
        )


def _first_player_from_result(result: BattleRunnerResult) -> int:
    for event in result.battle_result.battle_log:
        if event.turn == 1 and event.phase == "action" and event.side is not None:
            return int(event.side)
    return 0
