"""Data loading helpers for the standalone battle engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from engine.models import PetDefinition, SkillDefinition, TeamPetSelection

if TYPE_CHECKING:
    from engine.type_chart import TypeChart

HP = "生命"
ATK = "物攻"
MATK = "魔攻"
DEF = "物防"
MDEF = "魔防"
SPD = "速度"
STAT_NAMES = [HP, ATK, MATK, DEF, MDEF, SPD]


class DataLoader:
    def __init__(self, project_root: Optional[Path] = None) -> None:
        self.project_root = Path(project_root or Path(__file__).resolve().parents[1])
        self.data_dir = self.project_root / "Calculator" / "Data"
        self._pets: Optional[List[PetDefinition]] = None
        self._pets_by_id: Optional[Dict[str, PetDefinition]] = None
        self._skills_raw: Optional[Dict[str, Any]] = None
        self._battle_raw: Optional[Dict[str, Any]] = None
        self._common_raw: Optional[Dict[str, Any]] = None
        self._type_chart: Optional["TypeChart"] = None

    def _read_json(self, name: str) -> Any:
        with (self.data_dir / name).open("r", encoding="utf-8") as handle:
            return json.load(handle)

    @property
    def battle_rules(self) -> Dict[str, Any]:
        return self.load_battle_data().get("rules", {})

    def load_skills_raw(self) -> Dict[str, Any]:
        if self._skills_raw is None:
            self._skills_raw = self._read_json("skills.json")
        return self._skills_raw

    def load_battle_data(self) -> Dict[str, Any]:
        if self._battle_raw is None:
            self._battle_raw = self._read_json("battle_data.json")
        return self._battle_raw

    def load_common_data(self) -> Dict[str, Any]:
        if self._common_raw is None:
            self._common_raw = self._read_json("common.json")
        return self._common_raw

    def load_type_chart(self) -> "TypeChart":
        if self._type_chart is None:
            from engine.type_chart import TypeChart  # noqa: WPS433

            self._type_chart = TypeChart.from_common_data(self.load_common_data())
        return self._type_chart

    def get_nature_mods(self, nature: str) -> Dict[str, float]:
        mods = {name: 0.0 for name in STAT_NAMES}
        nature_data = self.load_common_data().get("natures", {}).get(nature, {})
        for stat_name in STAT_NAMES:
            try:
                mods[stat_name] = float(nature_data.get(stat_name, 0.0) or 0.0)
            except (TypeError, ValueError):
                mods[stat_name] = 0.0
        return mods

    def calc_effective_stats(self, stats: Dict[str, Any], iv: Dict[str, Any], nature: str) -> Dict[str, int]:
        nature_mods = self.get_nature_mods(nature)
        iv_multiplier = int(self.load_common_data().get("iv_rules", {}).get("pvp_multiplier", 6) or 6)
        result: Dict[str, int] = {}
        for stat_name in STAT_NAMES:
            base_value = _to_int(stats.get(stat_name))
            iv_value = _to_int(iv.get(stat_name))
            nat_mod = float(nature_mods.get(stat_name, 0.0) or 0.0)
            result[stat_name] = _calc_stat(base_value, iv_value, nat_mod, stat_name == HP, iv_multiplier)
        return result

    def load_pets(self) -> List[PetDefinition]:
        if self._pets is not None:
            return self._pets

        raw_pets = self._read_json("pets.json")
        skills_raw = self.load_skills_raw()
        battle_raw = self.load_battle_data().get("skills", {})
        pets: List[PetDefinition] = []
        pets_by_id: Dict[str, PetDefinition] = {}

        for pet in raw_pets:
            pet_skills: List[SkillDefinition] = []
            for skill in pet.get("skills", []):
                skill_name = skill.get("name", "")
                skill_raw = skills_raw.get(skill_name, {})
                battle = battle_raw.get(skill_name, {})
                pet_skills.append(
                    SkillDefinition(
                        name=skill_name,
                        category=skill.get("category") or skill_raw.get("category", ""),
                        energy=_to_int(skill.get("energy") or skill_raw.get("energy")),
                        power=_to_int(skill.get("power") or skill_raw.get("power")),
                        type=skill.get("type") or skill_raw.get("type", ""),
                        desc=skill.get("desc") or skill_raw.get("desc", ""),
                        icon=skill.get("icon") or skill_raw.get("icon", ""),
                        battle=battle,
                    )
                )
            definition = PetDefinition(
                pet_id=str(pet.get("id", "")),
                name=pet.get("name", ""),
                types=list(pet.get("types", [])),
                stats={k: _to_int(v) for k, v in pet.get("stats", {}).items()},
                skills=pet_skills,
                raw=pet,
            )
            pets.append(definition)
            pets_by_id[definition.pet_id] = definition

        self._pets = pets
        self._pets_by_id = pets_by_id
        return pets

    def get_pet_by_id(self, pet_id: str) -> PetDefinition:
        if self._pets_by_id is None:
            self.load_pets()
        assert self._pets_by_id is not None
        return self._pets_by_id[str(pet_id)]

    def load_teams_raw(self) -> Dict[str, Any]:
        return self._read_json("my_teams.json")

    def load_team(self, team_name: str) -> List[TeamPetSelection]:
        teams_raw = self.load_teams_raw().get("teams", {})
        return self.build_team_from_slots(teams_raw.get(team_name, []))

    def build_team_from_slots(self, slots: List[Dict[str, Any]]) -> List[TeamPetSelection]:
        skills_raw = self.load_skills_raw()
        battle_raw = self.load_battle_data().get("skills", {})
        team: List[TeamPetSelection] = []

        for slot in slots:
            pet = self.get_pet_by_id(str(slot.get("petId", "")))
            chosen_skills: List[SkillDefinition] = []
            raw_skills = slot.get("skills") or [
                {
                    "name": skill.name,
                    "category": skill.category,
                    "energy": skill.energy,
                    "power": skill.power,
                    "type": skill.type,
                    "desc": skill.desc,
                    "icon": skill.icon,
                }
                for skill in pet.skills[:4]
            ]
            for skill in raw_skills:
                skill_name = skill.get("name", "")
                skill_meta = skills_raw.get(skill_name, {})
                chosen_skills.append(
                    SkillDefinition(
                        name=skill_name,
                        category=skill.get("category") or skill_meta.get("category", ""),
                        energy=_to_int(skill.get("energy") or skill_meta.get("energy")),
                        power=_to_int(skill.get("power") or skill_meta.get("power")),
                        type=skill.get("type") or skill_meta.get("type", ""),
                        desc=skill.get("desc") or skill_meta.get("desc", ""),
                        icon=skill.get("icon") or skill_meta.get("icon", ""),
                        battle=battle_raw.get(skill_name, {}),
                    )
                )
            nature = slot.get("nature", "")
            iv = {k: _to_int(v) for k, v in slot.get("iv", {}).items()}
            team.append(
                TeamPetSelection(
                    pet=pet,
                    chosen_skills=chosen_skills[:4],
                    nature=nature,
                    bloodline=slot.get("bloodline", ""),
                    iv=iv,
                    effective_stats=self.calc_effective_stats(pet.stats, iv, nature),
                )
            )
        return team

    def load_team_file(self, path: Path) -> List[TeamPetSelection]:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)

        if isinstance(payload, list):
            slots = payload
        elif isinstance(payload, dict):
            if isinstance(payload.get("team"), list):
                slots = payload["team"]
            elif isinstance(payload.get("members"), list):
                slots = payload["members"]
            elif isinstance(payload.get("pets"), list):
                slots = payload["pets"]
            else:
                raise ValueError(f"Unsupported team file shape: {path}")
        else:
            raise ValueError(f"Unsupported team file shape: {path}")

        return self.build_team_from_slots(slots)

    def list_non_empty_teams(self) -> List[str]:
        teams_raw = self.load_teams_raw().get("teams", {})
        return [name for name, members in teams_raw.items() if members]


def _calc_stat(base: int, iv: int, nat_mod: float, is_hp: bool, iv_multiplier: int) -> int:
    iv_pvp = max(0, iv) * iv_multiplier
    if is_hp:
        return round((1.7 * base + iv_pvp * 0.85 + 70) * (1 + nat_mod)) + 100
    return round((1.1 * base + iv_pvp * 0.55 + 10) * (1 + nat_mod)) + 50


def _to_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

