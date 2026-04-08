"""Normalize legacy battle_data.json into a simulator-friendly schema.

This script is intentionally non-destructive:
- reads Calculator/Data/battle_data.json and skills.json
- writes a new normalized JSON file
- writes a migration report with unresolved items

Responsibility boundary:
- canonicalize the existing parsed battle data
- preserve legacy/raw fields for traceability
- do not overwrite original project data
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "Calculator" / "Data"

COUNTER_TRIGGER_MAP = {
    "应对攻击": "on_counter_attack",
    "应对防御": "on_counter_defense",
    "应对状态": "on_counter_status",
}

KNOWN_EFFECT_TYPES = {
    "dynamic_power",
    "energy_restore",
    "power_permanent_bonus",
    "energy_cost_permanent",
    "power_bonus",
    "power_multiply",
    "consume_all_energy",
    "buff",
    "heal",
    "debuff",
    "buff_flat",
    "debuff_flat",
    "status_ailment",
}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def build_normalized_dataset(battle_data: Dict[str, Any], skills_data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    normalized_skills: Dict[str, Any] = {}
    report_by_skill: Dict[str, List[Dict[str, Any]]] = {}
    issue_counter: Counter[str] = Counter()

    for skill_name, legacy_skill in battle_data.get("skills", {}).items():
        skill_meta = skills_data.get(skill_name, {})
        normalized_skill, issues = normalize_skill(skill_name, legacy_skill, skill_meta)
        normalized_skills[skill_name] = normalized_skill
        if issues:
            report_by_skill[skill_name] = issues
            for issue in issues:
                issue_counter[issue["code"]] += 1

    report = {
        "summary": {
            "skill_count": len(normalized_skills),
            "issue_counts": dict(issue_counter),
        },
        "skills": report_by_skill,
    }

    normalized = {
        "schema_version": "0.1.0",
        "source": {
            "battle_data": "Calculator/Data/battle_data.json",
            "skills": "Calculator/Data/skills.json",
        },
        "rules": battle_data.get("rules", {}),
        "skills": normalized_skills,
    }
    return normalized, report


def normalize_skill(skill_name: str, legacy_skill: Dict[str, Any], skill_meta: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    issues: List[Dict[str, Any]] = []

    damage_modifiers: List[Dict[str, Any]] = []
    heal_entries: List[Dict[str, Any]] = []
    buffs: List[Dict[str, Any]] = []
    debuffs: List[Dict[str, Any]] = []
    statuses: List[Dict[str, Any]] = []
    cost_modifiers: List[Dict[str, Any]] = []
    recoil_entries: List[Dict[str, Any]] = []

    for effect in legacy_skill.get("effects", []):
        effect_type = effect.get("type")
        if effect_type not in KNOWN_EFFECT_TYPES:
            issues.append(_issue("unknown_effect_type", details={"effect": effect}))
            continue

        if effect_type == "heal":
            heal_entries.append(
                {
                    "resource": "hp",
                    "target": effect.get("target", "self"),
                    "mode": "percent" if "percent" in effect else "flat",
                    "value": effect.get("percent", effect.get("value", 0)),
                }
            )
        elif effect_type == "energy_restore":
            heal_entries.append(
                {
                    "resource": "energy",
                    "target": effect.get("target", "self"),
                    "mode": "flat",
                    "value": effect.get("value", 0),
                }
            )
        elif effect_type in {"buff", "buff_flat"}:
            buffs.append(_normalize_stat_effect(effect, flat=(effect_type == "buff_flat")))
        elif effect_type in {"debuff", "debuff_flat"}:
            debuffs.append(_normalize_stat_effect(effect, flat=(effect_type == "debuff_flat")))
        elif effect_type == "status_ailment":
            statuses.append(
                {
                    "kind": effect.get("ailment"),
                    "target": effect.get("target", "enemy"),
                    "stacks": effect.get("layers", 1),
                    "chance": 1.0,
                    "duration": None,
                }
            )
            if effect.get("target") == "self":
                issues.append(_issue("status_target_suspicious", details={"effect": effect}))
        elif effect_type in {"power_bonus", "power_multiply", "power_permanent_bonus", "dynamic_power"}:
            damage_modifiers.append(
                {
                    "kind": effect_type,
                    "value": effect.get("value"),
                    "conditional": bool(effect.get("conditional")),
                    "desc": effect.get("desc", ""),
                    "note": effect.get("note", ""),
                }
            )
            if effect.get("conditional"):
                issues.append(_issue("conditional_damage_modifier", details={"effect": effect}))
            if effect_type == "dynamic_power":
                issues.append(_issue("dynamic_power_formula_missing", details={"effect": effect}))
        elif effect_type == "energy_cost_permanent":
            cost_modifiers.append(
                {
                    "kind": "energy_cost_delta",
                    "mode": "permanent",
                    "value": effect.get("value", 0),
                }
            )
            issues.append(_issue("persistence_scope_unspecified", details={"effect": effect}))
        elif effect_type == "consume_all_energy":
            cost_modifiers.append(
                {
                    "kind": "consume_all_energy",
                    "mode": "instant",
                    "value": True,
                    "note": effect.get("note", ""),
                }
            )
            issues.append(_issue("energy_scaling_formula_missing", details={"effect": effect}))

    counters: List[Dict[str, Any]] = []
    for counter in legacy_skill.get("counters", []):
        normalized_counter, counter_issues = _normalize_counter(counter)
        counters.append(normalized_counter)
        issues.extend(counter_issues)

    if legacy_skill.get("hits", 1) > 1:
        multi_hit = {
            "mode": "fixed",
            "count": legacy_skill.get("hits", 1),
        }
    else:
        multi_hit = None

    damage = None
    if legacy_skill.get("damage_type") or legacy_skill.get("base_power") or damage_modifiers:
        damage = {
            "kind": legacy_skill.get("damage_type"),
            "power": legacy_skill.get("base_power", 0),
            "target": "enemy",
            "modifiers": damage_modifiers,
        }

    shield = None
    if legacy_skill.get("damage_reduction", 0):
        shield = {
            "kind": "damage_reduction",
            "target": "self",
            "reduction": legacy_skill.get("damage_reduction", 0),
            "duration": "this_turn",
        }

    if skill_meta.get("desc") and any(word in skill_meta.get("desc", "") for word in ("反噬", "自伤", "扣除自身生命")):
        issues.append(_issue("recoil_not_structured", details={"desc": skill_meta.get("desc", "")}))

    normalized = {
        "name": skill_name,
        "element": legacy_skill.get("element", skill_meta.get("type")),
        "category": legacy_skill.get("category", skill_meta.get("category")),
        "cost": {
            "energy": legacy_skill.get("energy_cost", 0),
            "modifiers": cost_modifiers,
        },
        "damage": damage,
        "heal": heal_entries,
        "buff": buffs,
        "debuff": debuffs,
        "priority": {
            "value": legacy_skill.get("priority", 0),
            "guaranteed_first": legacy_skill.get("priority", 0) >= 99,
        },
        "multi_hit": multi_hit,
        "recoil": recoil_entries,
        "counter": counters,
        "shield": shield,
        "status": statuses,
        "legacy": legacy_skill,
    }

    return normalized, issues


def _normalize_counter(counter: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    issues: List[Dict[str, Any]] = []
    trigger = COUNTER_TRIGGER_MAP.get(counter.get("type"), "unknown")
    if trigger == "unknown":
        issues.append(_issue("unknown_counter_type", details={"counter": counter}))

    effect_entries: List[Dict[str, Any]] = []
    for effect in counter.get("effects", []):
        effect_type = effect.get("type")
        if effect_type in {"buff", "buff_flat"}:
            effect_entries.append({"kind": "buff", **_normalize_stat_effect(effect, flat=(effect_type == "buff_flat"))})
        elif effect_type in {"debuff", "debuff_flat"}:
            effect_entries.append({"kind": "debuff", **_normalize_stat_effect(effect, flat=(effect_type == "debuff_flat"))})
        elif effect_type == "heal":
            effect_entries.append({
                "kind": "heal",
                "resource": "hp",
                "target": effect.get("target", "self"),
                "mode": "percent" if "percent" in effect else "flat",
                "value": effect.get("percent", effect.get("value", 0)),
            })
        elif effect_type == "energy_restore":
            effect_entries.append({
                "kind": "heal",
                "resource": "energy",
                "target": effect.get("target", "self"),
                "mode": "flat",
                "value": effect.get("value", 0),
            })
        elif effect_type in {"hits_set", "hits_multiply"}:
            effect_entries.append({"kind": "multi_hit_modifier", "mode": effect_type, "value": effect.get("value", 0)})
        elif effect_type == "power_multiply":
            effect_entries.append({"kind": "damage_modifier", "mode": "power_multiply", "value": effect.get("value", 0)})
        elif effect_type == "priority_bonus":
            effect_entries.append({"kind": "priority_modifier", "value": effect.get("value", 0)})
        elif effect_type == "force_switch":
            effect_entries.append({"kind": "force_switch", "target": "enemy"})
        else:
            issues.append(_issue("unknown_counter_effect", details={"effect": effect, "counter": counter}))

    if counter.get("desc") and not effect_entries:
        issues.append(_issue("counter_desc_without_structured_effect", details={"counter": counter}))

    normalized = {
        "trigger": trigger,
        "raw_type": counter.get("type"),
        "effects": effect_entries,
        "raw_desc": counter.get("desc", ""),
    }
    return normalized, issues


def _normalize_stat_effect(effect: Dict[str, Any], flat: bool) -> Dict[str, Any]:
    if flat:
        return {
            "target": effect.get("target", "self"),
            "stat": effect.get("stat"),
            "mode": "flat",
            "value": effect.get("value", 0),
        }
    return {
        "target": effect.get("target", "self"),
        "stat": effect.get("stat"),
        "mode": "layers",
        "layers": effect.get("layers", 0),
        "per_layer": effect.get("per_layer", 0.1),
    }


def _issue(code: str, details: Dict[str, Any]) -> Dict[str, Any]:
    return {"code": code, "details": details}


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize battle_data.json without overwriting the source file.")
    parser.add_argument("--battle-data", type=Path, default=DATA_DIR / "battle_data.json")
    parser.add_argument("--skills", type=Path, default=DATA_DIR / "skills.json")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "battle_data.normalized.json")
    parser.add_argument("--report", type=Path, default=DATA_DIR / "battle_data.normalization_report.json")
    args = parser.parse_args()

    battle_data = load_json(args.battle_data)
    skills_data = load_json(args.skills)
    normalized, report = build_normalized_dataset(battle_data, skills_data)

    args.output.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"wrote normalized data -> {args.output}")
    print(f"wrote migration report -> {args.report}")
    print(f"skills: {report['summary']['skill_count']}")
    print(f"issue counts: {report['summary']['issue_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
