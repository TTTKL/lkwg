"""Stage 2 tests for env-only dual-AI battle modules."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.greedy_agent import GreedyAgent
from ai.random_agent import RandomAgent
from ai.rule_agent import RuleAgent
from arena import Arena
from battle_logger import BattleLogger
from battle_runner import BattleRunner
from engine.env import BattleEnv
from engine.loader import ATK, DEF, HP, MATK, MDEF, SPD, DataLoader
from engine.models import BattleSideState, BattleState, PetDefinition, SkillDefinition, TeamPetSelection
from engine.resolver import build_pet_state


class Stage2FixtureMixin:
    def setUp(self) -> None:
        self.loader = DataLoader(ROOT)
        self.teams = self.loader.list_non_empty_teams()
        if self.teams:
            self.team_a = self.teams[0]
            self.team_b = self.teams[1] if len(self.teams) > 1 else self.teams[0]
        else:
            self.team_a = ROOT / 'tmp_batch' / 'team_a.json'
            self.team_b = ROOT / 'tmp_batch' / 'team_b.json'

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

    def _env_from_state(self, side_a: BattleSideState, side_b: BattleSideState) -> BattleEnv:
        env = BattleEnv(loader=self.loader)
        env.state = BattleState(sides=[side_a, side_b], faint_limit=4)
        return env


class RandomAgentTest(Stage2FixtureMixin, unittest.TestCase):
    def test_random_agent_returns_legal_action(self) -> None:
        env = BattleEnv(loader=self.loader)
        env.reset(self.team_a, self.team_b, seed=7)
        agent = RandomAgent(seed=11)
        agent.reset(player_id=0, seed=11)
        action = agent.choose_action(env, 0)
        self.assertIn(action, env.get_legal_actions(0))


class RunnerAndLoggerTest(Stage2FixtureMixin, unittest.TestCase):
    def test_battle_runner_runs_match_and_collects_log(self) -> None:
        logger = BattleLogger(enabled=True)
        runner = BattleRunner(loader=self.loader, logger=logger)
        result = runner.run(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), seed=5, max_turns=4)
        self.assertGreaterEqual(result.battle_result.turns, 1)
        self.assertIn("turns", result.log_payload)
        self.assertIn("result", result.log_payload)

    def test_battle_logger_can_write_json(self) -> None:
        logger = BattleLogger(enabled=True)
        runner = BattleRunner(loader=self.loader, logger=logger)
        result = runner.run(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), seed=8, max_turns=3)
        with tempfile.TemporaryDirectory() as tmp_dir_name:
            path = Path(tmp_dir_name) / "battle_log.json"
            logger.write_json(path)
            self.assertTrue(path.exists())
            self.assertIn("winner_name", result.log_payload["result"])


class ArenaTest(Stage2FixtureMixin, unittest.TestCase):
    def test_arena_aggregates_series(self) -> None:
        arena = Arena(loader=self.loader)
        result = arena.run_series(self.team_a, self.team_b, RandomAgent(seed=1), RandomAgent(seed=2), num_battles=3, seed=9, max_turns=4)
        self.assertEqual(len(result.matches), 3)
        total = result.summary["agent_a_wins"] + result.summary["agent_b_wins"] + result.summary["draws"]
        self.assertEqual(total, 3)


class RuleAndGreedyAgentTest(Stage2FixtureMixin, unittest.TestCase):
    def test_rule_agent_prefers_kill(self) -> None:
        kill = self._skill("kill", "物攻", 1, 220)
        buff = self._skill("buff", "状态", 1, 0, battle={"damage_type": None, "base_power": 0, "energy_cost": 1, "hits": 1, "priority": 0, "damage_reduction": 0, "effects": [{"type": "buff", "target": "self", "stat": "atk", "layers": 8}], "counters": [], "element": "普通", "category": "状态"})
        actor = self._pet_state("ally", skills=[kill, buff], atk=120)
        enemy = self._pet_state("enemy", skills=[self._skill("poke", "物攻", 1, 20)], current_hp=80, defense=40)
        env = self._env_from_state(BattleSideState(name="A", roster=[actor]), BattleSideState(name="B", roster=[enemy]))
        agent = RuleAgent()
        action = agent.choose_action(env, 0)
        self.assertEqual(action.skill.name, "kill")

    def test_greedy_agent_prefers_kill(self) -> None:
        kill = self._skill("kill", "物攻", 1, 240)
        poke = self._skill("poke", "物攻", 1, 30)
        actor = self._pet_state("ally", skills=[kill, poke], atk=130)
        enemy = self._pet_state("enemy", skills=[self._skill("threat", "物攻", 1, 20)], current_hp=90, defense=30)
        env = self._env_from_state(BattleSideState(name="A", roster=[actor]), BattleSideState(name="B", roster=[enemy]))
        agent = GreedyAgent()
        action = agent.choose_action(env, 0)
        self.assertEqual(action.skill.name, "kill")


if __name__ == "__main__":
    unittest.main()
