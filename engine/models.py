"""Domain models for the standalone battle engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class SkillDefinition:
    name: str
    category: str
    energy: int
    power: int
    type: str
    desc: str = ""
    icon: str = ""
    battle: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PetDefinition:
    pet_id: str
    name: str
    types: List[str]
    stats: Dict[str, int]
    skills: List[SkillDefinition]
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TeamPetSelection:
    pet: PetDefinition
    chosen_skills: List[SkillDefinition]
    nature: str = ""
    bloodline: str = ""
    iv: Dict[str, int] = field(default_factory=dict)
    effective_stats: Dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Action:
    actor_side: int
    kind: str
    action_id: int = -1
    skill: Optional[SkillDefinition] = None
    skill_index: Optional[int] = None
    switch_index: Optional[int] = None

    @property
    def label(self) -> str:
        if self.kind == "skill" and self.skill is not None:
            return self.skill.name
        if self.kind == "switch" and self.switch_index is not None:
            return f"switch:{self.switch_index}"
        return self.kind


@dataclass
class StatusInstance:
    kind: str
    target: str
    stacks: int = 1
    duration: Optional[int] = None


@dataclass
class ShieldState:
    reduction: float
    source: str
    expires_end_turn: bool = True


@dataclass
class BattlePetState:
    base: TeamPetSelection
    stats: Dict[str, int]
    current_hp: int
    max_hp: int
    energy: int
    alive: bool = True
    priority_stage: int = 1
    stat_stages: Dict[str, int] = field(default_factory=dict)
    stat_flats: Dict[str, int] = field(default_factory=dict)
    statuses: List[StatusInstance] = field(default_factory=list)
    shield: Optional[ShieldState] = None
    skill_cooldowns: List[int] = field(default_factory=list)
    fainted_turn: Optional[int] = None


@dataclass
class BattleSideState:
    name: str
    roster: List[BattlePetState]
    active_index: int = 0

    @property
    def active(self) -> BattlePetState:
        return self.roster[self.active_index]

    def has_remaining(self) -> bool:
        return any(p.alive for p in self.roster)

    def fainted_count(self) -> int:
        return sum(1 for pet in self.roster if not pet.alive)


@dataclass
class BattleEvent:
    turn: int
    phase: str
    event_type: str
    side: Optional[int] = None
    actor: str = ""
    target: str = ""
    action: str = ""
    value: float = 0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TeamSnapshot:
    side: int
    name: str
    pets: List[Dict[str, Any]]


@dataclass
class BattleState:
    sides: List[BattleSideState]
    turn: int = 1
    history: List[BattleEvent] = field(default_factory=list)
    winner: Optional[int] = None
    ended_reason: str = ""
    seed: int = 0
    faint_limit: int = 4


@dataclass
class BattleResult:
    winner_side: Optional[int]
    winner_name: str
    turns: int
    battle_log: List[BattleEvent]
    ended_reason: str
    seed: int
    team_snapshots: List[TeamSnapshot]
