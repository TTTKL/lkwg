# BattleEnv 第一阶段重构说明

## 目标

- 把旧的“手动点击驱动对战流程”收口为 `engine/` 下的纯逻辑环境。
- 保留现有规则语义，不改玩法判定。
- 提供可直接给 AI、搜索和自博弈使用的统一接口。

## 推荐目录结构

- `engine/models.py`
  - 纯数据模型。
  - 负责 `BattleState`、`BattleSideState`、`BattlePetState`、`Action`、`BattleEvent`、`BattleResult`。
- `engine/loader.py`
  - 数据装载层。
  - 负责把 `Calculator/Data/*.json` 和阵容文件转换为引擎对象。
- `engine/type_chart.py`
  - 属性克制查表层。
  - 负责把 `common.json` 中的克制关系转为可复用、可注入的只读对象。
- `engine/action_gen.py`
  - 固定动作空间。
  - 负责技能位、换宠位、聚能、等待和 action mask。
- `engine/rules.py`
  - 规则门面。
  - 负责合法动作、动作空间、终局判断和把上下文传给结算层。
- `engine/resolver.py`
  - 单回合结算核心。
  - 负责先手判定、伤害、换宠、状态、回合结束效果、胜负判定。
- `engine/encoder.py`
  - AI 观察编码层。
  - 负责把状态编码成统一结构和 action mask。
- `engine/env.py`
  - 环境编排层。
  - 负责 `reset / get_legal_actions / get_action_mask / step / clone / is_terminal / get_winner / encode_state`。
- `engine/simulator.py`
  - 高层模拟入口。
  - 负责策略驱动的整局运行和战报收集。
- `ai/`
  - 策略层。
  - 只消费 `BattleEnv`/`BattleState`，不直接依赖 UI。
- `Calculator/index.html`
  - UI 展示层。
  - 只保留交互、选择、渲染、日志展示，不再承载战斗规则源。

## 需要迁移的旧模块与依赖关系

### 旧 UI 中仍应逐步迁出的逻辑

- `Calculator/index.html`
  - `simulateTurn`
  - `buildAct`
  - `resolveOrder`
  - `execSwap`
  - `execAction`
  - `applyEff`
  - 这几组函数现在仍然是旧的前端内联 battle engine。

### 已经可以复用的新引擎模块

- `engine/env.py`
  - 统一环境入口。
- `engine/rules.py`
  - 动作合法性和终局判断。
- `engine/action_gen.py`
  - 固定动作空间与 mask。
- `engine/resolver.py`
  - 单回合结算。
- `engine/encoder.py`
  - AI 状态编码。
- `engine/loader.py`
  - 团队与技能数据装载。

### 依赖方向

- UI -> 只调用 `BattleEnv` 或后续的适配层。
- `BattleEnv` -> `loader`、`rules`、`encoder`。
- `BattleRules` -> `action_gen`、`resolver`、`type_chart`。
- `resolver` -> `models`、`type_chart`。
- `ai/*` -> `BattleEnv`、`BattleState`、`estimate_skill_damage`。

## 旧代码保留与迁移建议

### 应保留

- `Calculator/server.py`
  - 静态资源服务和队伍保存接口。
- `Calculator/Data/*`
  - 现有宠物、技能、战斗规则和队伍数据。
- `engine/*`
  - 作为后续双 AI 和自博弈的唯一规则源。
- `ai/*`
  - 作为环境调用方保留。

### 应迁移

- `Calculator/index.html` 中所有参与结算的 battle engine 函数。
  - 先迁移调用路径。
  - 后删除重复规则实现。

### 暂不迁移

- 纯展示逻辑。
  - 技能详情展示。
  - 对战日志渲染。
  - 面板切换和导入阵容。

## 本阶段最小可运行版本

- 直接使用 `engine.env.BattleEnv`。
- 或使用 `scripts/run_match.py` 作为无 UI 对战入口。
- `BattleEnv` 当前支持：
  - `reset(team_a, team_b, seed=None)`
  - `get_legal_actions(player_id)`
  - `get_action_mask(player_id)`
  - `step(action_a, action_b=None)`
  - `clone()`
  - `is_terminal()`
  - `get_winner()`
  - `encode_state(player_id)`

## 验证步骤

1. 运行 `python -m unittest discover -s tests -p "test_*.py"`。
2. 运行 `python scripts/run_match.py --seed 42 --max-turns 10`。
3. 重点检查：
   - 同 seed 是否可复现。
   - `clone()` 后副本推进是否不污染原环境。
   - `action_mask` 是否与合法动作一致。
   - `4` 只精灵力竭是否正确判负。
   - `先手等级 > 速度 > 随机` 是否正确。

