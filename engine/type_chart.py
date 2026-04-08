"""Type matchup helpers for the standalone battle engine."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Sequence


@dataclass(frozen=True)
class TypeChart:
    """Readonly type chart used by rules and search simulations."""

    types: tuple[str, ...]
    chart: Mapping[str, tuple[float, ...]]

    @classmethod
    def from_common_data(cls, common_data: Mapping[str, object]) -> "TypeChart":
        raw_types = tuple(str(item) for item in common_data.get("types", []) or [])
        raw_chart = common_data.get("chart", {}) or {}
        chart = {
            str(attack_type): tuple(_coerce_multiplier(value) for value in row)
            for attack_type, row in raw_chart.items()
        }
        return cls(types=raw_types, chart=chart)

    def effectiveness(self, attack_type: str, target_type: str) -> float:
        try:
            index = self.types.index(target_type)
        except ValueError:
            return 1.0

        row = self.chart.get(attack_type, ())
        if index >= len(row):
            return 1.0
        return float(row[index])

    def compressed_effectiveness(self, attack_type: str, target_types: Sequence[str]) -> float:
        multiplier = 1.0
        for target_type in target_types or ["普通"]:
            multiplier *= self.effectiveness(attack_type, target_type)
        if multiplier >= 4:
            return 3.0
        if multiplier >= 2:
            return 2.0
        if multiplier <= 0.25:
            return 0.25
        if multiplier <= 0.5:
            return 0.5
        return 1.0


@lru_cache(maxsize=1)
def get_default_type_chart(project_root: str | None = None) -> TypeChart:
    """Fallback chart for callers that do not inject one explicitly."""

    from engine.loader import DataLoader  # noqa: WPS433

    root = Path(project_root) if project_root else Path(__file__).resolve().parents[1]
    loader = DataLoader(root)
    return loader.load_type_chart()


def _coerce_multiplier(value: object) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 1.0

