# Stage 2：双 AI 自动对战系统

## 目标

- 基于 `BattleEnv` 构建不依赖 UI 的双 AI 自动对战系统。
- 保持 Stage 1 的规则语义不变。
- 所有 Agent 只能通过 `BattleEnv` 公共接口交互。

## 模块组成

- `ai/base_agent.py`
  - Stage 2 Agent 抽象基类。
- `ai/random_agent.py`
  - 最小随机 baseline。
- `ai/rule_agent.py`
  - 基于 observation 的规则启发式 Agent。
- `ai/greedy_agent.py`
  - 基于 `env.clone()` 的一层 lookahead Agent。
- `battle_runner.py`
  - 单局双 AI 对战驱动器。
- `battle_logger.py`
  - 单局结构化日志收集器。
- `arena.py`
  - 多局对战与 benchmark 聚合器。
- `scripts/run_stage2_arena.py`
  - 命令行 demo / benchmark 入口。

## 设计边界

- Agent 只允许调用：
  - `env.get_legal_actions(player_id)`
  - `env.get_action_mask(player_id)`
  - `env.encode_state(player_id)`
  - `env.clone()`
  - `env.step(...)`
  - `env.is_terminal()`
  - `env.get_winner()`
- Agent 不允许直接读取 `BattleState`。
- `BattleRunner` 只负责一局。
- `Arena` 只负责多局统计。
- `BattleLogger` 只负责记录，不参与决策。

## 验证命令

### 10 局 demo

```powershell
python scripts\run_stage2_arena.py --agent-a rule --agent-b greedy -n 10 --seed 42 --max-turns 50
```

### 100 局 benchmark

```powershell
python scripts\run_stage2_arena.py --agent-a rule --agent-b greedy -n 100 --seed 42 --max-turns 50
```

### 带日志输出

```powershell
python scripts\run_stage2_arena.py --agent-a random --agent-b greedy -n 10 --seed 42 --max-turns 50 --capture-logs --output results\stage2_demo.json
```

## 当前完成范围

- 已完成 env-only Agent 抽象与 3 个 Stage 2 Agent。
- 已完成单局 Runner、多局 Arena、结构化 Logger。
- 已补充 Stage 2 tests。
- 已补充命令行 demo / benchmark 脚本。
- 当前尚未实现：
  - 并行 Arena
  - Elo / ladder
  - 自博弈训练循环
  - MCTS / 多步搜索
