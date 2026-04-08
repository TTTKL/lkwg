"""Smoke, determinism, heuristic-policy, and env-interface tests."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.heuristic_policy import HeuristicPolicy
from ai.random_policy import RandomPolicy
from engine.action_gen import ACTION_SPACE_SIZE, generate_actions
from engine.env import BattleEnv
from engine.loader import ATK, DEF, HP, MATK, MDEF, SPD, DataLoader
from engine.models import BattleSideState, BattleState, PetDefinition, SkillDefinition, StatusInstance, TeamPetSelection
from engine.resolver import build_pet_state
from engine.simulator import simulate_battle


class FirstSwitchPolicy:
    def __init__(self) -> None:
        self.used = False

    def choose_action(self, state, side_index, actions, rng=None):
        if not self.used:
            for action in actions:
                if action.kind == "switch":
                    self.used = True
                    return action
        for action in actions:
            if action.kind == "skill":
                return action
        return actions[0]


class LoaderFixtureMixin:
    def setUp(self) -> None:
        self.loader = DataLoader(ROOT)
        self.teams = self.loader.list_non_empty_teams()
        if self.teams:
            self.team_a = self.teams[0]
            self.team_b = self.teams[1] if len(self.teams) > 1 else self.teams[0]
        else:
            self.team_a = ROOT / 'tmp_batch' / 'team_a.json'
            self.team_b = ROOT / 'tmp_batch' / 'team_b.json'


class EngineBattleTest(LoaderFixtureMixin, unittest.TestCase):
    def test_simulate_battle_is_deterministic_for_same_seed(self) -> None:
        result_1 = simulate_battle(self.team_a, self.team_b, RandomPolicy(), RandomPolicy(), seed=42, max_turns=6, loader=self.loader)
        result_2 = simulate_battle(self.team_a, self.team_b, RandomPolicy(), RandomPolicy(), seed=42, max_turns=6, loader=self.loader)

        log_1 = [(e.turn, e.phase, e.event_type, e.side, e.actor, e.target, e.action, e.value, tuple(sorted(e.details.items()))) for e in result_1.battle_log]
        log_2 = [(e.turn, e.phase, e.event_type, e.side, e.actor, e.target, e.action, e.value, tuple(sorted(e.details.items()))) for e in result_2.battle_log]
        self.assertEqual(result_1.winner_name, result_2.winner_name)
        self.assertEqual(result_1.turns, result_2.turns)
        self.assertEqual(log_1, log_2)

    def test_switch_action_is_supported_and_logged(self) -> None:
        result = simulate_battle(self.team_a, self.team_b, FirstSwitchPolicy(), RandomPolicy(), seed=5, max_turns=3, loader=self.loader)
        self.assertTrue(any(event.event_type == "switch" for event in result.battle_log))

    def test_battle_produces_structured_log(self) -> None:
        result = simulate_battle(self.team_a, self.team_b, RandomPolicy(), RandomPolicy(), seed=11, max_turns=4, loader=self.loader)
        self.assertGreaterEqual(result.turns, 1)
        self.assertTrue(result.battle_log)
        self.assertTrue(all(hasattr(event, "event_type") for event in result.battle_log))


class BattleEnvTest(LoaderFixtureMixin, unittest.TestCase):
    def test_env_reset_step_clone_and_encode(self) -> None:
        env = BattleEnv(loader=self.loader)
        state = env.reset(self.team_a, self.team_b, seed=123)
        self.assertEqual(state.turn, 1)
        legal_a = env.get_legal_actions(0)
        legal_b = env.get_legal_actions(1)
        self.assertTrue(legal_a)
        self.assertTrue(legal_b)

        cloned = env.clone()
        self.assertEqual(cloned.encode_state(0)["action_mask"], env.encode_state(0)["action_mask"])
        step_result = env.step(legal_a[0], legal_b[0])
        self.assertIn("events", step_result)
        obs = env.encode_state(0)
        self.assertEqual(len(obs["action_mask"]), ACTION_SPACE_SIZE)
        self.assertIn("self", obs)
        self.assertIn("enemy", obs)
        self.assertEqual(obs["action_mask"], env.get_action_mask(0))

    def test_env_clone_is_independent(self) -> None:
        env = BattleEnv(loader=self.loader)
        env.reset(self.team_a, self.team_b, seed=321)
        cloned = env.clone()

        cloned.step(cloned.get_legal_actions(0)[0], cloned.get_legal_actions(1)[0])

        self.assertEqual(env.state.turn, 1)
        self.assertEqual(cloned.state.turn, 2)
        self.assertEqual(env.encode_state(0)["turn"], 1)
        self.assertEqual(cloned.encode_state(0)["turn"], 2)

    def test_env_rejects_team_larger_than_six(self) -> None:
        env = BattleEnv(loader=self.loader)
        team = self.loader.load_team(self.team_a) if isinstance(self.team_a, str) else self.loader.load_team_file(self.team_a)
        other = self.loader.load_team(self.team_b) if isinstance(self.team_b, str) else self.loader.load_team_file(self.team_b)
        oversized = (team * 2)[:7]
        with self.assertRaises(ValueError):
            env.reset(oversized, other, seed=1)

    def test_encode_state_includes_statuses(self) -> None:
        burn = self._skill(
            "burn",
            "状态",
            1,
            0,
            battle={"damage_type": None, "base_power": 0, "energy_cost": 1, "hits": 1, "priority": 0, "damage_reduction": 0, "effects": [], "counters": [], "element": "普通", "category": "状态"},
        )
        actor = self._pet_state("ally", skills=[burn])
        actor.statuses.append(StatusInstance(kind="poison", target="enemy", stacks=2, duration=3))
        enemy = self._pet_state("enemy", skills=[self._skill("poke", "物攻", 1, 20)])
        state = BattleState(sides=[BattleSideState(name="A", roster=[actor]), BattleSideState(name="B", roster=[enemy])])
        env = BattleEnv(loader=self.loader)

        obs = env.encoder.encode(state, 0, rules=env.rules)
        self.assertEqual(obs["self"]["active"]["statuses"][0]["kind"], "poison")
        self.assertEqual(obs["self"]["active"]["statuses"][0]["stacks"], 2)

    def test_faint_limit_four_sets_terminal_and_winner(self) -> None:
        attacker = self._pet_state("attacker", skills=[self._skill("nuke", "物攻", 1, 300)], atk=180)
        backup = self._pet_state("backup", skills=[self._skill("chip", "物攻", 1, 10)])
        defenders = [
            self._pet_state(f"defender_{i}", skills=[self._skill(f"poke_{i}", "物攻", 1, 10)], defense=20, current_hp=40)
            for i in range(5)
        ]
        env = BattleEnv(loader=self.loader)
        env.state = BattleState(
            sides=[
                BattleSideState(name="A", roster=[attacker, backup]),
                BattleSideState(name="B", roster=defenders),
            ],
            faint_limit=4,
        )

        for _ in range(4):
            env.step(env.get_legal_actions(0)[0], env.get_legal_actions(1)[0])

        self.assertTrue(env.is_terminal())
        self.assertEqual(env.get_winner(), 0)

    def _skill(self, name: str, category: str, energy: int, power: int, battle=None, desc: str = "") -> SkillDefinition:
        return SkillDefinition(name=name, category=category, energy=energy, power=power, type="普通", desc=desc, battle=battle or {"damage_type": "physical", "base_power": power, "energy_cost": energy, "hits": 1, "priority": 0, "damage_reduction": 0, "effects": [], "counters": [], "element": "普通", "category": category})

    def _pet_state(self, name: str, *, hp_stat: int = 80, atk: int = 80, matk: int = 80, defense: int = 60, mdef: int = 60, spd: int = 60, skills=None, current_hp: int | None = None, energy: int = 10):
        pet = PetDefinition(
            pet_id=name,
            name=name,
            types=["普通"],
            stats={HP: hp_stat, ATK: atk, MATK: matk, DEF: defense, MDEF: mdef, SPD: spd},
            skills=skills or [],
        )
        selection = TeamPetSelection(pet=pet, chosen_skills=skills or [], effective_stats={HP: hp_stat, ATK: atk, MATK: matk, DEF: defense, MDEF: mdef, SPD: spd})
        state = build_pet_state(selection, initial_energy=energy)
        if current_hp is not None:
            state.current_hp = current_hp
        return state


class HeuristicPolicyTest(unittest.TestCase):
    def _skill(self, name: str, category: str, energy: int, power: int, battle=None, desc: str = "") -> SkillDefinition:
        return SkillDefinition(name=name, category=category, energy=energy, power=power, type="普通", desc=desc, battle=battle or {"damage_type": "physical", "base_power": power, "energy_cost": energy, "hits": 1, "priority": 0, "damage_reduction": 0, "effects": [], "counters": [], "element": "普通", "category": category})

    def _pet_state(self, name: str, *, hp_stat: int = 80, atk: int = 80, matk: int = 80, defense: int = 60, mdef: int = 60, spd: int = 60, skills=None, current_hp: int | None = None, energy: int = 10):
        pet = PetDefinition(
            pet_id=name,
            name=name,
            types=["普通"],
            stats={HP: hp_stat, ATK: atk, MATK: matk, DEF: defense, MDEF: mdef, SPD: spd},
            skills=skills or [],
        )
        selection = TeamPetSelection(pet=pet, chosen_skills=skills or [], effective_stats={HP: hp_stat, ATK: atk, MATK: matk, DEF: defense, MDEF: mdef, SPD: spd})
        state = build_pet_state(selection, initial_energy=energy)
        if current_hp is not None:
            state.current_hp = current_hp
        return state

    def test_heuristic_policy_prefers_kill(self) -> None:
        kill = self._skill("kill", "物攻", 2, 220)
        buff = self._skill("buff", "状态", 1, 0, battle={"damage_type": None, "base_power": 0, "energy_cost": 1, "hits": 1, "priority": 0, "damage_reduction": 0, "effects": [{"type": "buff", "target": "self", "stat": "atk", "layers": 8, "per_layer": 0.1}], "counters": [], "element": "普通", "category": "状态"})
        actor = self._pet_state("ally", skills=[kill, buff], atk=120)
        enemy = self._pet_state("enemy", skills=[self._skill("poke", "物攻", 1, 20)], current_hp=80, defense=40)
        state = BattleState(sides=[BattleSideState(name="A", roster=[actor]), BattleSideState(name="B", roster=[enemy])])
        actions = generate_actions(state.sides[0], 0)
        choice = HeuristicPolicy().choose_action(state, 0, actions)
        self.assertEqual(choice.skill.name, "kill")

    def test_heuristic_policy_prefers_heal_when_low_hp(self) -> None:
        heal = self._skill("heal", "状态", 2, 0, battle={"damage_type": None, "base_power": 0, "energy_cost": 2, "hits": 1, "priority": 0, "damage_reduction": 0, "effects": [{"type": "heal", "target": "self", "percent": 0.4}], "counters": [], "element": "普通", "category": "状态"})
        weak_hit = self._skill("weak_hit", "物攻", 1, 30)
        actor = self._pet_state("ally", skills=[heal, weak_hit], current_hp=40, hp_stat=100)
        enemy = self._pet_state("enemy", skills=[self._skill("threat", "物攻", 1, 120)], atk=140)
        state = BattleState(sides=[BattleSideState(name="A", roster=[actor]), BattleSideState(name="B", roster=[enemy])])
        actions = generate_actions(state.sides[0], 0)
        choice = HeuristicPolicy().choose_action(state, 0, actions)
        self.assertEqual(choice.skill.name, "heal")

    def test_heuristic_policy_considers_switch_when_disadvantaged(self) -> None:
        weak = self._skill("weak", "物攻", 1, 20)
        strong = self._skill("strong", "物攻", 1, 180)
        active = self._pet_state("active", skills=[weak], current_hp=60, atk=50, defense=40)
        bench = self._pet_state("bench", skills=[strong], current_hp=500, atk=140, defense=80)
        enemy = self._pet_state("enemy", skills=[self._skill("threat", "物攻", 1, 160)], atk=150, defense=50)
        side_a = BattleSideState(name="A", roster=[active, bench])
        side_b = BattleSideState(name="B", roster=[enemy])
        state = BattleState(sides=[side_a, side_b])
        actions = generate_actions(state.sides[0], 0)
        choice = HeuristicPolicy().choose_action(state, 0, actions)
        self.assertEqual(choice.kind, "switch")
        self.assertEqual(choice.switch_index, 1)


if __name__ == "__main__":
    unittest.main()

