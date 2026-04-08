"""Run reproducible batch battles between two team JSON files.

Responsibility boundary:
- Load two explicit team files and run many simulated matches.
- Aggregate JSON-friendly statistics for evaluation and debugging.
- Keep single-battle rules inside the engine; multiprocessing is a later extension.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.heuristic_policy import HeuristicPolicy
from ai.random_policy import RandomPolicy
from engine.loader import DataLoader
from engine.models import TeamPetSelection
from engine.simulator import simulate_battle

TEAM_LABELS = {0: "team_a", 1: "team_b"}


def build_policy(name: str):
    policy_name = name.strip().lower()
    if policy_name == "random":
        return RandomPolicy()
    if policy_name == "heuristic":
        return HeuristicPolicy()
    raise ValueError(f"Unsupported policy: {name}")


def run_batch(
    team_a_path: Path,
    team_b_path: Path,
    num_battles: int,
    seed: int,
    policy_a_name: str,
    policy_b_name: str,
    output_path: Path,
    max_turns: int = 50,
    workers: int = 1,
    loader: DataLoader | None = None,
) -> Dict[str, Any]:
    if num_battles <= 0:
        raise ValueError("num_battles must be positive")

    battle_loader = loader or DataLoader(ROOT)
    team_a = battle_loader.load_team_file(team_a_path)
    team_b = battle_loader.load_team_file(team_b_path)

    if workers == 1:
        report = _run_batch_serial(
            team_a=team_a,
            team_b=team_b,
            num_battles=num_battles,
            seed=seed,
            policy_a_name=policy_a_name,
            policy_b_name=policy_b_name,
            max_turns=max_turns,
            loader=battle_loader,
        )
    else:
        report = _run_batch_parallel(
            team_a=team_a,
            team_b=team_b,
            num_battles=num_battles,
            seed=seed,
            policy_a_name=policy_a_name,
            policy_b_name=policy_b_name,
            max_turns=max_turns,
            loader=battle_loader,
            workers=workers,
        )

    report["team_a"]["source"] = str(team_a_path)
    report["team_b"]["source"] = str(team_b_path)
    report["output_path"] = str(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _run_batch_serial(
    team_a: List[TeamPetSelection],
    team_b: List[TeamPetSelection],
    num_battles: int,
    seed: int,
    policy_a_name: str,
    policy_b_name: str,
    max_turns: int,
    loader: DataLoader,
) -> Dict[str, Any]:
    pet_stats = {
        "team_a": _init_pet_stats(team_a),
        "team_b": _init_pet_stats(team_b),
    }
    skill_counts = {
        "team_a": {},
        "team_b": {},
        "overall": {},
    }
    totals = {
        "team_a_wins": 0,
        "team_b_wins": 0,
        "draws": 0,
        "turns": 0,
    }

    for battle_index in range(num_battles):
        match_seed = seed + battle_index
        result = simulate_battle(
            team_a,
            team_b,
            build_policy(policy_a_name),
            build_policy(policy_b_name),
            seed=match_seed,
            max_turns=max_turns,
            loader=loader,
        )
        _accumulate_result(result, pet_stats, skill_counts, totals)

    return {
        "team_a": {
            "policy": policy_a_name.lower(),
            "pets": _finalize_pet_stats(pet_stats["team_a"], num_battles),
        },
        "team_b": {
            "policy": policy_b_name.lower(),
            "pets": _finalize_pet_stats(pet_stats["team_b"], num_battles),
        },
        "config": {
            "num_battles": num_battles,
            "seed": seed,
            "max_turns": max_turns,
            "workers": 1,
            "execution_mode": "serial",
            "parallel_entrypoint": "_run_batch_parallel",
        },
        "summary": {
            "team_a_win_rate": totals["team_a_wins"] / num_battles,
            "team_b_win_rate": totals["team_b_wins"] / num_battles,
            "draw_rate": totals["draws"] / num_battles,
            "average_turns": totals["turns"] / num_battles,
            "team_a_wins": totals["team_a_wins"],
            "team_b_wins": totals["team_b_wins"],
            "draws": totals["draws"],
        },
        "skill_usage": _finalize_skill_usage(skill_counts),
    }


def _run_batch_parallel(
    team_a: List[TeamPetSelection],
    team_b: List[TeamPetSelection],
    num_battles: int,
    seed: int,
    policy_a_name: str,
    policy_b_name: str,
    max_turns: int,
    loader: DataLoader,
    workers: int,
) -> Dict[str, Any]:
    raise NotImplementedError("Multiprocess batch simulation is reserved for a later iteration.")


def _init_pet_stats(team: List[TeamPetSelection]) -> List[Dict[str, Any]]:
    stats: List[Dict[str, Any]] = []
    for slot_index, selection in enumerate(team):
        stats.append(
            {
                "slot_index": slot_index,
                "pet_name": selection.pet.name,
                "appearances": 0,
                "kills": 0,
                "survivals": 0,
            }
        )
    return stats


def _accumulate_result(result, pet_stats: Dict[str, List[Dict[str, Any]]], skill_counts: Dict[str, Dict[str, int]], totals: Dict[str, int]) -> None:
    totals["turns"] += result.turns
    if result.winner_side == 0:
        totals["team_a_wins"] += 1
    elif result.winner_side == 1:
        totals["team_b_wins"] += 1
    else:
        totals["draws"] += 1

    for event in result.battle_log:
        if event.side not in TEAM_LABELS:
            continue
        team_label = TEAM_LABELS[event.side]

        if event.event_type == "deploy":
            slot_index = _safe_int(event.details.get("slot_index"))
            _increment_pet_stat(pet_stats[team_label], slot_index, "appearances")
        elif event.event_type == "switch":
            slot_index = _safe_int(event.details.get("to_index"))
            _increment_pet_stat(pet_stats[team_label], slot_index, "appearances")
        elif event.event_type == "use_skill" and event.action:
            _increment_counter(skill_counts[team_label], event.action)
            _increment_counter(skill_counts["overall"], event.action)
        elif event.event_type == "faint":
            killer_side = event.details.get("killer_side")
            killer_slot = _safe_int(event.details.get("killer_slot"))
            if killer_side in TEAM_LABELS:
                _increment_pet_stat(pet_stats[TEAM_LABELS[killer_side]], killer_slot, "kills")

    for snapshot in result.team_snapshots:
        team_label = TEAM_LABELS.get(snapshot.side)
        if team_label is None:
            continue
        for pet in snapshot.pets:
            if pet.get("alive"):
                _increment_pet_stat(pet_stats[team_label], _safe_int(pet.get("slot_index")), "survivals")


def _increment_pet_stat(pets: List[Dict[str, Any]], slot_index: int | None, field: str) -> None:
    if slot_index is None:
        return
    if 0 <= slot_index < len(pets):
        pets[slot_index][field] += 1


def _increment_counter(counter: Dict[str, int], key: str) -> None:
    counter[key] = counter.get(key, 0) + 1


def _finalize_pet_stats(pets: List[Dict[str, Any]], num_battles: int) -> List[Dict[str, Any]]:
    finalized: List[Dict[str, Any]] = []
    for pet in pets:
        item = dict(pet)
        item["appearance_rate"] = item["appearances"] / num_battles
        item["survival_rate"] = item["survivals"] / num_battles
        item["kills_per_battle"] = item["kills"] / num_battles
        finalized.append(item)
    return finalized


def _finalize_skill_usage(skill_counts: Dict[str, Dict[str, int]]) -> Dict[str, List[Dict[str, Any]]]:
    finalized: Dict[str, List[Dict[str, Any]]] = {}
    for scope, counts in skill_counts.items():
        total = sum(counts.values())
        rows = []
        for skill_name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            rows.append(
                {
                    "skill_name": skill_name,
                    "count": count,
                    "usage_rate": (count / total) if total else 0.0,
                }
            )
        finalized[scope] = rows
    return finalized


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run batch simulations for two explicit team JSON files.")
    parser.add_argument("--team-a", required=True, help="Path to team_a.json")
    parser.add_argument("--team-b", required=True, help="Path to team_b.json")
    parser.add_argument("-n", "--num-battles", type=int, required=True, help="Number of simulated matches")
    parser.add_argument("--seed", type=int, default=0, help="Base random seed")
    parser.add_argument("--policy-a", choices=["random", "heuristic"], default="heuristic", help="Policy for side A")
    parser.add_argument("--policy-b", choices=["random", "heuristic"], default="random", help="Policy for side B")
    parser.add_argument("--max-turns", type=int, default=50, help="Turn cap for each simulated match")
    parser.add_argument("--workers", type=int, default=1, help="Reserved multiprocessing switch; only 1 is implemented now")
    parser.add_argument("--output", required=True, help="Path to save aggregated JSON results")
    args = parser.parse_args()

    report = run_batch(
        team_a_path=Path(args.team_a).resolve(),
        team_b_path=Path(args.team_b).resolve(),
        num_battles=args.num_battles,
        seed=args.seed,
        policy_a_name=args.policy_a,
        policy_b_name=args.policy_b,
        output_path=Path(args.output).resolve(),
        max_turns=args.max_turns,
        workers=args.workers,
    )

    summary = report["summary"]
    print(f"team_a win rate: {summary['team_a_win_rate']:.3f}")
    print(f"team_b win rate: {summary['team_b_win_rate']:.3f}")
    print(f"draw rate: {summary['draw_rate']:.3f}")
    print(f"average turns: {summary['average_turns']:.2f}")
    print(f"saved to: {report['output_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
