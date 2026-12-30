# P3-01 · 九阶段定义与校验规格（STAGES）

> **任务**：执行计划 §4.4 **P3-01**「九阶段 schema 与 validator」
> **交付物**：`config/film/stages/S01..S09.json`（9 个定义）+ `platform/core/film_bridge/stages.py`（校验器）+ `docs/contract/STAGES.md`（本文）
> **用例**：`platform/core/film_bridge/tests/test_fb_stages.py`（40 条）
> **状态**：**已定稿**（总账 `docs/reference/YOKO-FEATURE-MAP.md` 已落地，见 §6）

---

## 1. 阶段链

```
S01 概念锚定 → S02 角色圣经 → S03 世界观(可跳) → S04 分场大纲 → S05 正式剧本
   → S06 剧本压力测试(可跳·只出报告) → S07 LIRA 图像资产 → S08 ACTING 表演设计
   → S09 CINEDANCE 镜头与提示词 → ShotPackage
```

权威依据：`[R]` §9.1.1 的 S01–S09 表 + 表下**阶段链硬规则**。

| 阶段 | 名称 | 必做 | 可跳 | 核心产物 | 关键依赖 |
|---|---|:--:|:--:|---|---|
| S01 | 概念锚定 | ✅ | ❌ | 故事立项书：主角、核心冲突/钩子、全片时长、画风与结局 | 主题、路线、画幅、目标时长 |
| S02 | 角色圣经 | ✅ | ❌ | 角色档案：年龄、五官、发型发色、服装、口癖、性格 | 角色外观锚点（供 S07 锁脸） |
| S03 | 世界观 | ❌ | ✅ | 设定文档：空间规则、战力等级、时代风貌 | 仅当题材需要架空规则 |
| S04 | 分场大纲 | ✅ | ❌ | 分场表：场次、时空、出场人物、每场秒数预算、走位与情绪转折 | **场次结构与秒数预算**（S05 依赖） |
| S05 | 正式剧本 | ✅ | ❌ | 可拍剧本：可见动作 + 自然台词 | 场景、动作、台词、人物关系 |
| S06 | 剧本压力测试 | ❌ | ✅ | 体检诊断报告 | **无**（只出报告，绝不修改 S05） |
| S07 | LIRA 图像资产 | ✅ | ❌ | 资产清单 + 四类图 + AssetManifest | **锁定资产哈希**（供 S08/S09 与 T5 绑定） |
| S08 | ACTING 表演设计 | ✅ | ❌ | 表演指导：微表情、受力反应、配音语气、环境音、**每句台词自然时长** | **台词时长与镜头时长预算**（S09 依赖） |
| S09 | CINEDANCE 镜头与提示词 | ✅ | ❌ | 镜头清单：景别、运镜、关联参考图、时长、视频提示词 | **ShotPackage**（交 T5） |

**硬规则**（`[R]` §9.1.1 表下）：

1. **S04 与 S08 是必做节点**，不能以「快速出片」为由在 MVP 中省略其产物；
2. **S03 与 S06 是可跳过节点**，跳过须留**合法 `SKIPPED` 记录与原因**；
3. **S06 不是剧本定稿，不参与「锁稿」计数**（实现：`counts_as_lock = false`）。

---

## 2. 三层校验（fail-closed）

| 层 | 做什么 | 失败表现 |
|---|---|---|
| **① inputs** | 检查 `required_inputs`：缺失 / 为空 / 类型不符 | `StageRejected(layer="inputs")` |
| **② schema** | draft-07 结构校验（`output_schema`） | `StageRejected(layer="schema")` |
| **③ semantic** | `semantic_failures()` —— draft-07 **表达不了**的那部分不变量 | `StageRejected(layer="semantic")` |

**层序即根因序**：后续层不再执行（最早失败层即根因，省算力且避免噪声掩盖根因）。

### 2.1 为什么语义层是契约的组成部分

P2-01 已确认的洞：**draft-07 无法表达 `validator.passed=false`**。因此「语义层」不是可选增强，而是与 schema 层并列的**必做层**。本模块沿用同一思路：`semantic_failures()` 返回失败列表，任一非空即 `passed=false`。

### 2.2 声明与实现同源（防「文档写了但不执行」）

阶段 JSON 的每条 `semantic_rules[].rule_id` 都必须在 `stages.py` 有对应实现，**反之亦然**。由 `rule_coverage()` 自检：

```python
cov = stages.rule_coverage()
assert cov["declared_without_impl"] == []
assert cov["impl_without_declared"] == []
```

当前 **15 条规则**全部双向对齐（用例 `test_rule_coverage_both_ways`）。

### 2.3 「不填默认值兜底」

需要外部约束的规则，**拿不到约束就拒绝**，而不是用默认值：

| 规则 | 缺的上下文 | 行为 |
|---|---|---|
| `S01-DURATION-MATCH-ROUTE` | `route_target_duration_sec` | 拒绝：「无法判定时长与路线是否一致」 |
| `S04-TOTAL-DURATION-WITHIN-ROUTE` | `route_target_duration_sec` | 拒绝 |
| `S08-OVERLONG-LINE-HINT` | `max_line_duration_sec` | 拒绝 |
| `S06-NO-WRITE-BACK` | `s05_hash_before` / `s05_hash_after` | 拒绝：「无法证明 S06 前后 S05 hash 不变」 |

---

## 3. 语义规则清单

| rule_id | 阶段 | 判据 | 出处 |
|---|---|---|---|
| `S01-CONCRETE_SETTING` | S01 | 五个设定字段不得为空、不得是空泛形容词 | `[R]` S01「禁空泛形容词」 |
| `S01-DURATION-MATCH-ROUTE` | S01 | `duration_sec` 与路线目标一致 | `[R]` S01；Y7 |
| `S02-CONCRETE-APPEARANCE` | S02 | 每个角色的外观字段具体到可画 | `[R]` S02「避免『很帅』类表述」 |
| `S03-NO-FAKE-LOCKED` | S03 | 跳过时不得带出任何「已锁正文」内容 | `[R]` S03 |
| `S04-SCENE-BUDGET-PRESENT` | S04 | 每场 `duration_budget_sec > 0` | `[R]` S04 |
| `S04-TOTAL-DURATION-WITHIN-ROUTE` | S04 | 分场秒数合计 = 路线目标 | `[R]` S04；Y7 |
| `S05-ACTION-NOT-ABSTRACT` | S05 | 每场有可见动作 | `[R]` S05 |
| `S05-LINE-DURATION` | S05 | 每条台词有说话人与正文 | `[R]` S05 |
| `S06-NO-WRITE-BACK` | S06 | 产物不含剧本字段；前后 S05 hash 不变 | `[R]` S06；L892 |
| `S07-FIRST-CANDIDATE-SYSTEM-AUTO` | S07 | `origin=SYSTEM_AUTO` 的条目 `approval` 只能 `pending`/`human_confirmed`；标 `human_confirmed` 必须有 `approved_by` | **D10**（2026-12-06 已确认）；Y11 |
| `S07-MANIFEST-LOCKED` | S07 | `locked=true` 时每条都必须已人工确认 | D10；Y11 |
| `S08-LINE-DURATION-PRESENT` | S08 | 每句台词有自然时长与误差区间 | `[R]` S08 |
| `S08-OVERLONG-LINE-HINT` | S08 | 超上限的台词必须有 `split_hint` | `[R]` S08 |
| `S09-SHOT-ORDER-COMPLETE` | S09 | `ordinal` 1..N 连续；每镜有景别/运镜/时长/提示词 | `[R]` S09 |
| `S09-CONTINUITY-DECLARED` | S09 | 非首镜必须声明 `continuity`（轴线或姿势接力） | `[R]` S09 |

### 3.1 「空泛形容词」的判定口径

**保守**：只有当**整个字段**就是一个空泛表达时才判失败；字段里包含空泛词但整体有实质内容时**不判失败**（避免误杀合法文案）。

判据（正则锚定 `[R]` 明示的例子「很帅」）：

- `^(很|非常|特别|极其|相当|挺|好)[一-鿿]{0,2}$`
- `^(震撼|史诗|顶级|酷炫|好看|漂亮|帅|美|棒|牛|绝了)$`
- 长度 < 2 也算空泛。

---

## 4. skip 语义

| 项 | 规则 |
|---|---|
| 不可跳阶段 | `build_skip_record()` 直接拒绝（`stage_not_skippable`） |
| 可跳阶段 | 必须给**非空** `reason` 与**非空** `approved_by`，否则拒绝 |
| 跳过记录 | `{"stage_id", "name", "status": "SKIPPED", "reason", "approved_by", "counts_as_lock": false}` |
| 跳过 ≠ 伪造 | S03 跳过时不得带出 `space_rules`/`power_levels`/`era_style`（`S03-NO-FAKE-LOCKED`） |

---

## 5. 失效传播

| 阶段 | 上游改稿 → 标脏 |
|---|---|
| S05 | **S06、S07、S08、S09** |

- **S05 改稿 → 旧 S06 报告也必须 `stale`**（`[R]` L714）——S06 虽是「只出报告」的阶段，仍是 S05 的下游。
- **切回（restore）生成新头版本，不改历史**；旧 Artifact 不被覆盖；旧镜头保留来源 hash（`[R]` Y3）。
- `invalidation_plan(stage_id)` 返回 `{downstream, stale, on_self_change, restore, history_policy}`。

---

## 6. 与参考实现的关系（适配差异）

参考侧（洋子工作台）提供**行为**，本项目提供**语义与校验**：

| 阶段 | 适配差异 |
|---|---|
| S01 | 阶段序列与必做性照 `[R]` Y1；以阶段 schema + validator + fail-closed 落实现，**不复制参考实现的阶段内部机制** |
| S02 | 追加「外观锚点供 S07 锁脸」的依赖绑定与 fail-closed 校验 |
| S03 | 跳过表达为带原因与批准人的 `SKIPPED` 记录；跳过时不得带出伪造正文 |
| S04 | 把「每场秒数预算 + 合计对路线」变成**可判定**约束（S05 依赖它） |
| S05 | 要求未人工勾选的知识库内容不进上下文；S05 改稿必须把旧 S06 标 stale |
| S06 | **有意差异**：不参与锁稿计数；以 S05 前后 hash 相同为**机器可判定**证据 |
| S07 | **有意差异（D10，2026-12-06 负责人已确认）**：首图自动候选 + AssetManifest 人工锁；首张标 `SYSTEM_AUTO`；未确认时 S08/S09 不消费；候选未锁是**常规状态** |
| S08 | 把「每句台词自然时长 + 误差区间 + 超长提示」变成 S09 可依赖的机器可判定约束 |
| S09 | 追加「S09 产出 ShotPackage 交 T5」的硬约束；跨镜连续性变成显式字段。交接契约见 `docs/contract/SHOT-PACKAGE.md`（已冻结） |

**定稿前置**：总账 `docs/reference/YOKO-FEATURE-MAP.md` 必须已落地（用例 `test_feature_map_exists` 强制校验）——总账未落地时**不得**标记 P3-01 完成。

---

## 7. 用法

```python
from core.film_bridge import stages

# ① 查阶段定义
st = stages.load_stage("S04")
st.required_input_keys        # ('s03_state', 'character_list', 'route', 'target_duration_sec')
st.semantic_rules             # 声明的语义规则

# ② 校验（fail-closed，不通过抛 StageRejected）
res = stages.validate_stage(
    "S04", payload,
    context={"route_target_duration_sec": 120},
    inputs={"s03_state": "LOCKED", "character_list": ["沈砚"],
            "route": "竖屏短剧", "target_duration_sec": 120},
)
res["passed"]                  # True

# ③ 跳过（仅 S03 / S06）
rec = stages.build_skip_record("S03", "题材不需架空规则", "负责人")

# ④ 失效传播
stages.invalidation_plan("S05")["stale"]   # ['S06','S07','S08','S09']
```

---

## 8. 与既有契约的关系

| 既有契约 | 关系 |
|---|---|
| `docs/contract/SHOT-PACKAGE.md`（P2-01） | S09 的产物；**已冻结**，本任务不改 |
| `docs/contract/CONTEXT-MANIFEST.md`（P2-03） | 承载 S01–S09 的上下文条目；**已冻结**，本任务不改 |
| `docs/contract/RECEIPTS.md`（P2-07） | P4/P5 阶段用；本任务不涉及 |
| `platform/core/film_bridge/lock_service.py`（P2-06） | S01–S09 的**锁稿**执行面；本任务只定义**哪些阶段可锁、哪些 stale**，不改锁稿实现 |

> **D2 不双写**：本模块是**阶段语义层**（定义「一个阶段要什么、产出什么、怎么算通过」），
> 不写库、不写文件、不产出 Run/Artifact/Decision。锁稿与证据链仍归 P2-06/P2-07。
