"""Matchup planning helpers for Stage 3 evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ai.base_agent import BaseAgent
from engine.env import TeamInput


@dataclass(frozen=True)
class MatchupVariant:
    key: str
    side_a_team: TeamInput
    side_b_team: TeamInput
    side_a_team_name: str
    side_b_team_name: str
    side_a_agent: BaseAgent
    side_b_agent: BaseAgent
    mirrored: bool = False
    swapped: bool = False


def build_matchup_variants(
    team_a: TeamInput,
    team_b: TeamInput,
    agent_a: BaseAgent,
    agent_b: BaseAgent,
    *,
    mirror_enabled: bool,
    swap_enabled: bool,
) -> list[MatchupVariant]:
    name_a = team_input_name(team_a, default="team_a")
    name_b = team_input_name(team_b, default="team_b")
    variants = [
        MatchupVariant(
            key="primary",
            side_a_team=team_a,
            side_b_team=team_b,
            side_a_team_name=name_a,
            side_b_team_name=name_b,
            side_a_agent=agent_a,
            side_b_agent=agent_b,
        )
    ]

    if mirror_enabled:
        variants.append(
            MatchupVariant(
                key="mirror",
                side_a_team=team_b,
                side_b_team=team_a,
                side_a_team_name=name_b,
                side_b_team_name=name_a,
                side_a_agent=agent_b,
                side_b_agent=agent_a,
                mirrored=True,
            )
        )

    if swap_enabled:
        variants.append(
            MatchupVariant(
                key="swap",
                side_a_team=team_a,
                side_b_team=team_b,
                side_a_team_name=name_a,
                side_b_team_name=name_b,
                side_a_agent=agent_b,
                side_b_agent=agent_a,
                swapped=True,
            )
        )

    if mirror_enabled and swap_enabled:
        variants.append(
            MatchupVariant(
                key="mirror_swap",
                side_a_team=team_b,
                side_b_team=team_a,
                side_a_team_name=name_b,
                side_b_team_name=name_a,
                side_a_agent=agent_a,
                side_b_agent=agent_b,
                mirrored=True,
                swapped=True,
            )
        )

    return variants


def team_input_name(team: TeamInput, *, default: str) -> str:
    if isinstance(team, Path):
        return team.stem
    if isinstance(team, str):
        return team
    if isinstance(team, Sequence):
        return default
    return default
