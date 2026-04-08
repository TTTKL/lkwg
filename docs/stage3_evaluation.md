# Stage 3：评估系统 / 基准测试平台

## 目标

- 在 Stage 2 双 AI 自动对战系统之上建立标准化评估平台。
- 支持稳定比较多个 Agent 强度。
- 支持固定 seed、镜像评测、换位评测、测试套件、结果报告、回归评测。

## 模块结构

- `result_schema.py`
  - 定义单局记录、matchup、suite、regression 的统一结构。
- `metrics.py`
  - 统一聚合指标与 delta 计算。
- `arena.py`
  - 新增 `evaluate_matchup(...)`。
- `matchup.py`
  - 生成 `primary / mirror / swap / mirror_swap` 评测变体。
- `test_suites.py`
  - 定义 suite case 与 suite 执行器。
- `report.py`
  - 导出 JSON / CSV / 控制台摘要。
- `diagnostics.py`
  - 标注异常对局。
- `scripts/run_matchup.py`
  - 单个 matchup 评测入口。
- `scripts/run_suite.py`
  - suite 评测入口。
- `scripts/run_regression.py`
  - regression 评测入口。

## 评估能力

### 固定 seed

所有 matchup / suite / regression 入口都接受 `--seed`，保证结果可复现。

### 镜像评测

- `primary`
- `mirror`

用于消除座位顺序偏差。

### 换位评测

- `swap`
- `mirror_swap`

用于比较 Agent 在换边与换队条件下的表现差异。

### 结果结构

所有输出都可转为结构化字典，并支持 JSON / CSV 导出，便于后续训练阶段接入。

## 典型命令

### 单个 matchup

```powershell
python scripts\run_matchup.py --agent-a rule --agent-b greedy -n 10 --seed 42 --max-turns 50
```

### suite 评测

```powershell
python scripts\run_suite.py --agent-a rule --agent-b greedy --suite-name default -n 10 --seed 42 --max-turns 50
```

### regression 评测

```powershell
python scripts\run_regression.py --label nightly --agent-a rule --agent-b greedy -n 20 --seed 42 --max-turns 50 --baseline-json results\baseline_matchup.json --json-output results\nightly_regression.json
```

## 异常对局诊断

当前可识别：

- `too_short`
- `hit_turn_cap`
- `no_damage`
- `repeated_actions`
- `stalled_match`

## 当前边界

- 不改 `BattleEnv` 规则语义。
- 复用 Stage 2 的 `BattleRunner` / `BattleLogger` / `Arena` 主体。
- Agent 仍然只能通过 `BattleEnv` 公共接口交互。

## 后续建议

- Elo / TrueSkill 排名
- 并行评测
- 更细粒度诊断
- 自动生成回归基线
- 与训练阶段共享 dataset schema
