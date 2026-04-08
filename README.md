# new_lkwg

`new_lkwg` 是从当前工作区中的 `old_lkwg` 迁移出来的新项目目录，保留了旧项目原有结构，同时新增了独立的 Python 战斗引擎，用于后续 AI 对战、胜率测算和批量模拟。

## 项目说明

当前项目由四部分组成：

- 前端展示层
  - 位于 `Calculator/`
  - 使用原生 HTML、CSS、JavaScript
- 本地服务层
  - 位于 `Calculator/server.py`
  - 使用 Python 自带 `http.server`
  - 提供静态资源服务和队伍保存接口
- 数据工程层
  - 位于项目根目录和 `scripts/`
  - 包括抓取、补录、修复、战斗规则解析、前端数据生成等 Python 脚本
- 战斗引擎层
  - 位于 `engine/`、`ai/`、`scripts/`、`tests/`
  - 用于单局模拟、批量对战和后续策略迭代

## 当前目录分类

- `Calculator/`
  - 主应用目录
  - 包含页面、服务、数据文件、图片资源
- `Calculator/Data/`
  - 核心业务数据
  - 包括 `pets.json`、`skills.json`、`common.json`、`battle_data.json`、`my_teams.json`
- `Calculator/Image/`
  - 宠物图片、技能图片、通用 UI 资源、字体文件
- `engine/`
  - 战斗引擎核心模块
  - `models.py`：领域模型与对战结果结构
  - `loader.py`：从现有 JSON / 阵容文件加载引擎对象
  - `action_gen.py`：生成合法动作（技能 / 换宠）
  - `resolver.py`：单回合结算与战斗日志记录
  - `simulator.py`：`simulate_battle(...)` 主入口与对局循环
- `ai/`
  - 策略模块
  - `random_policy.py`：随机策略基线
  - `heuristic_policy.py`：第一版启发式策略
  - `scoring.py`：动作评分层，后续可替换为搜索或强化学习策略
- `scripts/`
  - 工具脚本
  - `run_match.py`：单局对战演示入口
  - `run_batch.py`：批量模拟两套阵容并输出统计 JSON
  - `normalize_battle_data.py`：非破坏式归一化 `battle_data.json`
- `docs/`
  - 文档目录
  - `battle_schema.md`：战斗规则统一 schema 说明
  - `battle_mechanics_reference.md`：对战机制整理与不确定项清单
  - `battle_engine_gap_plan.md`：战斗引擎机制差距清单与分阶段迭代计划
- `tests/`
  - 引擎相关测试
  - 当前包含单局模拟、启发式策略、批量模拟的 smoke tests
- `scrape_all.py`
  - 批量抓取宠物基础信息
- `scrape_browser.py`
  - 使用 Playwright 进行浏览器抓取
- `scrape_missing.py`
  - 补抓缺失数据
- `scrape_fix.py`
  - 修复异常抓取结果
- `scrape_traits.py`
  - 补录宠物特性
- `scraper_extra.py`
  - 采集额外图片和补充信息
- `fix_data.py`
  - 修复宠物数据和进化链
- `fix_all_defense.py`
  - 修复防御类技能的结构化战斗数据
- `fix_battle_counters.py`
  - 修复技能应对 / 反制规则
- `parse_battle.py`
  - 将技能描述解析为结构化战斗数据
- `gen_js_data.py`
  - 将 JSON 转为前端可直接加载的 JS 数据文件
- `check_data.py`
  - 检查数据完整度和样本状态
- `*_log.txt` / `*_err.txt`
  - 历史抓取和修复日志

## 技术栈

- 前端
  - HTML5
  - CSS3
  - 原生 JavaScript
  - `fetch`
  - `localStorage`
- 后端 / 本地服务
  - Python 3
  - `http.server`
- 数据抓取
  - `requests`
  - `beautifulsoup4`
  - `playwright`
- 数据存储
  - JSON 文件
- 战斗引擎
  - Python 3
  - `dataclasses`
  - 可复现随机种子控制
  - 结构化 battle log

## 战斗引擎现状

当前战斗引擎优先保证“结构清晰、结果可复现、便于测试”，已支持：

- 技能选择
- 换宠与强制换宠
- 先手 / 速度判定
- 伤害结算
- buff / debuff
- 回复
- 护盾减伤
- 回合结束效果
- 战斗结束判断
- battle log 输出
- 单局与批量模拟

当前策略：

- `RandomPolicy`
  - 随机合法动作，用于基线对照
- `HeuristicPolicy`
  - 第一版启发式策略
  - 优先击杀、高收益技能、低血回复、明显劣势换宠、buff / debuff 价值评分

## 启动前端项目

### 1. 进入项目目录

```powershell
cd E:\ai_app\lkwg\new_lkwg
```

### 2. 安装依赖

```powershell
pip install -r requirements.txt
playwright install
```

### 3. 启动本地服务

```powershell
cd Calculator
python server.py
```

看到下面这类输出说明启动成功：

```text
Server running at http://localhost:5173
```

### 4. 浏览器访问

打开：

```text
http://localhost:5173
```

## 常用开发命令

### 重新生成前端数据文件

```powershell
cd E:\ai_app\lkwg\new_lkwg
python gen_js_data.py
```

### 运行数据检查

```powershell
cd E:\ai_app\lkwg\new_lkwg
python check_data.py
```

### 重新解析战斗数据

```powershell
cd E:\ai_app\lkwg\new_lkwg
python parse_battle.py
python gen_js_data.py
```

### 归一化 battle_data（非破坏原始数据）

```powershell
cd E:\ai_app\lkwg\new_lkwg
python scripts\normalize_battle_data.py
```

### 运行单局模拟

```powershell
cd E:\ai_app\lkwg\new_lkwg
python scripts\run_match.py --seed 42 --max-turns 10
```

### 运行批量模拟

需要准备两份阵容 JSON 文件，例如 `team_a.json`、`team_b.json`。

```powershell
cd E:\ai_app\lkwg\new_lkwg
python scripts\run_batch.py ^
  --team-a path\to\team_a.json ^
  --team-b path\to\team_b.json ^
  -n 100 ^
  --seed 42 ^
  --policy-a heuristic ^
  --policy-b random ^
  --max-turns 50 ^
  --output results\batch_report.json
```

输出内容包括：

- 胜率
- 平局率
- 平均回合数
- 每只宠物的出场 / 击杀 / 存活统计
- 技能使用频率

### 运行测试

```powershell
cd E:\ai_app\lkwg\new_lkwg
python -m unittest discover -s tests -p "test_*.py"
```

## 阵容文件格式

`run_batch.py` 当前支持以下 JSON 形状：

- 直接是数组
- `{ "team": [...] }`
- `{ "members": [...] }`
- `{ "pets": [...] }`

每个成员项沿用前端保存阵容的结构，核心字段通常包括：

- `petId`
- `skills`
- `nature`
- `bloodline`
- `iv`

## 迁移说明

本次迁移采用的是“保留旧结构复制到新项目”的方式：

- 已新建 `E:\ai_app\lkwg\new_lkwg`
- 已将 `E:\ai_app\lkwg\old_lkwg` 内容复制到 `new_lkwg`
- 已在新项目中加入本 README
- 已新增独立战斗引擎与策略目录，但不破坏现有前端启动方式

这样做的好处是：

- 不影响旧项目继续保留
- 新项目可以立即启动
- 旧脚本里的相对路径不需要额外修改
- 可以并行推进前端和战斗引擎开发

## 后续建议

如果你后面准备继续迭代，我建议按这个顺序继续推进：

1. 完善 `battle_data` 的结构化规则覆盖率
2. 为 `run_batch.py` 增加多进程并行执行
3. 增加切宠收益评估、状态管理和更完整的 counter 语义
4. 为启发式策略增加对位、能量节奏和残局处理逻辑
5. 给前端和引擎之间补统一的数据接口层
