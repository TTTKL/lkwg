# Battle Data Normalization Schema

## Purpose

This document defines a simulator-friendly schema for normalizing the current `Calculator/Data/battle_data.json` into a format that a Python battle engine can execute directly.

The normalization goal is conservative:

- keep `battle_data.json` untouched
- preserve every legacy field for traceability
- move directly executable semantics into stable top-level slots
- push uncertain or under-specified semantics into migration reports instead of guessing

## Current Data Sources

### Frontend / runtime entry

- `Calculator/index.html`
- `Calculator/Data/pets.json`
- `Calculator/Data/skills.json`
- `Calculator/Data/common.json`
- `Calculator/Data/battle_data.json`
- `Calculator/Data/my_teams.json`

### Rule parse source

- `parse_battle.py`

### Team persistence

- `Calculator/server.py`
- `Calculator/Data/my_teams.json`
- browser `localStorage`

## Current `battle_data.json` Field Inventory

Current top-level battle skill shape is uniform across all 491 skills:

```json
{
  "damage_type": "physical | magical | null",
  "base_power": 0,
  "energy_cost": 0,
  "hits": 1,
  "priority": 0,
  "damage_reduction": 0.0,
  "effects": [],
  "counters": [],
  "element": "普通",
  "category": "物攻 | 魔攻 | 防御 | 状态"
}
```

### Observed top-level fields

- `damage_type`
- `base_power`
- `energy_cost`
- `hits`
- `priority`
- `damage_reduction`
- `effects`
- `counters`
- `element`
- `category`

### Observed `effects[].type`

- `dynamic_power`: 1
- `energy_restore`: 19
- `power_permanent_bonus`: 13
- `energy_cost_permanent`: 12
- `power_bonus`: 16
- `power_multiply`: 8
- `consume_all_energy`: 1
- `buff`: 36
- `heal`: 11
- `debuff`: 13
- `buff_flat`: 5
- `status_ailment`: 26

### Observed `counters[].type`

- `应对攻击`: 46
- `应对防御`: 25
- `应对状态`: 41

## Problems In Current Shape

## 1. Missing fields

The current shape does not have first-class fields for:

- direct `damage` object
- direct `heal` object with resource type
- direct `shield` object
- direct `multi_hit` object
- direct `recoil` object
- direct `status` object with chance/duration/stacks
- direct `counter.trigger` enum usable by engine code
- effect timing (`on_cast`, `on_hit`, `persistent`, `on_counter`)
- effect persistence scope (`this_turn`, `until_switch`, `permanent_in_battle`)

## 2. Inconsistent fields

### Damage is split across multiple locations

- `damage_type` is top-level
- `base_power` is top-level
- `hits` is top-level
- `power_bonus`, `power_multiply`, `dynamic_power` are buried in `effects[]`
- counter damage modifiers live inside `counters[].effects[]`

### Shield is not modeled as shield

- shield-like skills are represented only by top-level `damage_reduction`
- there is no duration field except what can be inferred from hardcoded rules

### Heal is not modeled consistently

- HP recovery uses `heal`
- energy recovery uses `energy_restore`
- both are semantically recovery effects, but use different type systems

### Buff / debuff units are mixed

- `buff` / `debuff` use layered percent semantics
- `buff_flat` / `debuff_flat` use flat numeric values
- the current shape does not express whether these can stack, replace, or persist

### Counter effects are mixed representations

- `counters[].type` is a human-domain string, not a stable engine enum
- `counters[].desc` may contain real semantics even when `counters[].effects` is empty
- 77 counters currently have description text but no structured effect payload

## 3. Semantic conflict / ambiguity

### Status target inference is often suspicious

Current parser infers status targets heuristically from text. Audit result:

- `status_ailment` count: 26
- `target == self`: 24

Examples such as `剧毒`, `毒针`, `火焰护盾`, `引燃` suggest several of these are likely not true self-target statuses in engine semantics.

### Conditional damage modifiers are under-specified

There are 24 conditional modifiers such as:

- `power_bonus`
- `power_multiply`
- `dynamic_power`
- `consume_all_energy`

These need runtime conditions, but current data only marks some of them with `conditional: true` or a free-text `desc` / `note`.

### Permanent mutation semantics are unclear

- `power_permanent_bonus`
- `energy_cost_permanent`

These likely mean a skill mutates for the rest of battle, but the current data does not define scope explicitly.

### Counter text carries meaning not reflected in structured fields

Examples found during audit:

- `火焰护盾`: counter desc says enemy gets 6 burn stacks, but counter effect list is empty
- `快速移动`: counter desc says speed bonus changes to 160, but this is replacement semantics, not simple additive semantics
- `镜像反射`: desc implies skill substitution, not just a scalar buff

## Normalized Schema

Each normalized skill should expose simulator-ready top-level sections.

```json
{
  "name": "技能名",
  "element": "普通",
  "category": "物攻",
  "cost": {
    "energy": 2,
    "modifiers": []
  },
  "damage": {
    "kind": "physical",
    "power": 65,
    "target": "enemy",
    "modifiers": []
  },
  "heal": [],
  "buff": [],
  "debuff": [],
  "priority": {
    "value": 0,
    "guaranteed_first": false
  },
  "multi_hit": null,
  "recoil": [],
  "counter": [],
  "shield": null,
  "status": [],
  "legacy": {}
}
```

## Canonical field definitions

### `cost`

```json
{
  "energy": 2,
  "modifiers": [
    {
      "kind": "consume_all_energy | energy_cost_delta",
      "mode": "instant | permanent",
      "value": true
    }
  ]
}
```

### `damage`

```json
{
  "kind": "physical | magical",
  "power": 65,
  "target": "enemy",
  "modifiers": [
    {
      "kind": "power_bonus | power_multiply | power_permanent_bonus | dynamic_power",
      "value": 2,
      "conditional": false,
      "desc": "",
      "note": ""
    }
  ]
}
```

### `heal`

Recovery is normalized into one list with resource typing.

```json
[
  {
    "resource": "hp | energy",
    "target": "self | enemy | ally",
    "mode": "flat | percent",
    "value": 0.3
  }
]
```

### `buff` / `debuff`

```json
[
  {
    "target": "self | enemy",
    "stat": "atk | matk | def | mdef | spd",
    "mode": "layers | flat",
    "layers": 7,
    "per_layer": 0.1,
    "value": 80
  }
]
```

### `priority`

```json
{
  "value": 99,
  "guaranteed_first": true
}
```

### `multi_hit`

```json
{
  "mode": "fixed",
  "count": 2
}
```

If absent, use `null`.

### `recoil`

```json
[
  {
    "resource": "hp | energy",
    "target": "self",
    "mode": "flat | percent",
    "value": 0.1,
    "timing": "after_hit"
  }
]
```

Current legacy data does not provide structured recoil yet, so this list will usually be empty and unresolved in reports.

### `counter`

```json
[
  {
    "trigger": "on_counter_attack | on_counter_defense | on_counter_status",
    "raw_type": "应对攻击",
    "effects": [
      {
        "kind": "buff | debuff | heal | damage_modifier | multi_hit_modifier | priority_modifier | force_switch",
        "...": "..."
      }
    ],
    "raw_desc": "本次技能威力变为3倍"
  }
]
```

### `shield`

```json
{
  "kind": "damage_reduction",
  "target": "self",
  "reduction": 0.7,
  "duration": "this_turn"
}
```

### `status`

```json
[
  {
    "kind": "burn | poison | freeze | paralyze | confuse | stun",
    "target": "enemy",
    "stacks": 3,
    "chance": 1.0,
    "duration": null
  }
]
```

## Migration Strategy

### Rule 1: never overwrite original data

The migration script must write to new files only:

- `Calculator/Data/battle_data.normalized.json`
- `Calculator/Data/battle_data.normalization_report.json`

### Rule 2: preserve original semantics under `legacy`

Every normalized skill keeps a full `legacy` payload so later parser work can trace back to old fields.

### Rule 3: normalize only what is directly safe

Safe direct mappings:

- `damage_type` -> `damage.kind`
- `base_power` -> `damage.power`
- `energy_cost` -> `cost.energy`
- `hits` -> `multi_hit`
- `priority` -> `priority.value`
- `damage_reduction` -> `shield.reduction`
- `heal` / `energy_restore` -> `heal[]`
- `buff` / `buff_flat` -> `buff[]`
- `debuff` / `debuff_flat` -> `debuff[]`
- `status_ailment` -> `status[]`
- `counters[].type` -> `counter[].trigger`

### Rule 4: report, do not guess

Unclear semantics must go into the report instead of being silently converted.

Report-worthy examples:

- conditional power changes
- dynamic power formulas
- permanent skill mutation scope
- counter text with no structured effect payload
- suspicious self-target statuses
- recoil wording found only in raw skill description

## Delivered Migration Script Draft

A non-destructive draft migration script is provided at:

- `scripts/normalize_battle_data.py`

It:

- reads legacy `battle_data.json`
- reads `skills.json`
- writes normalized output to a new file
- writes an issue report for unresolved semantics

## Recommended Next Step

After normalization, the next safe step is not to expand simulator logic first.
The next safe step is:

1. review `battle_data.normalization_report.json`
2. fix high-volume parser gaps in `parse_battle.py`
3. regenerate normalized data
4. only then let the engine depend on normalized fields as a stable API
