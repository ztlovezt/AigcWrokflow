# 回执契约（ShotExecutionReceipt + ProductionReceipt）

> **P2-07 交付物** ｜ 负责人：Handoff owner（唯一 Accountable）｜ 依赖：P2-05
> **实现**：[`platform/core/film_bridge/receipts.py`](../../platform/core/film_bridge/receipts.py)
> **可运行验收**：[`docs/contract/_verify/p207_receipts.py`](./_verify/p207_receipts.py)
> 相关：[SHOT-PACKAGE.md](./SHOT-PACKAGE.md)（P2-01）、[SHOT-UNIT-MAP.md](./SHOT-UNIT-MAP.md)（P2-02）
>
> **来源标记**：`[R]` = 评审报告；`[实物]` = 本机实测；`[新增·待裁决]` = 本文提出但 `[R]` 未给依据的字段。

---

## 0. 规范依据（逐字）

`[R]` §10.3 L591 原文 —— 本契约的**全部**语义依据：

> 「**回执分层**：`ShotExecutionReceipt` 是逐 GenerationUnit/Attempt 的执行事实，使用 `shot_ids[] + shot_map_revision` 保留一对多镜头映射，**R5 即可产生**；R6/R7 追加质检与成本状态；R8 只有成功时才追加最终发布产物与批准。`ProductionReceipt` 是整包聚合，包含 `items[]` 与 `aggregate_status`，**可在任意阶段只读返回**。它**不是只在 R8 才存在的 FinalReceipt**，也不要求 R8 可用才能同步中间状态。」

`[R]` L634 / L636 给出两个回执的字段形态：

> L634：「R5 每个 GenerationUnit 完成后生成 ShotExecutionReceipt{shot_set_hash, generation_unit_id, shot_ids[], shot_map_revision, t5_run_id, attempt_id, artifact_hashes[], payload_hash, status}；**一个 GenerationUnit 聚合多个 Shot 时，shot_ids[] 保留全部映射，不强制一对一**」
>
> L636：「聚合为 ProductionReceipt{shot_set_hash, t5_run_id, items[ShotExecutionReceipt], aggregate_status, receipt_revision}」

---

## 1. 两层的分工（不可合并）

| | `ShotExecutionReceipt` | `ProductionReceipt` |
|---|---|---|
| **粒度** | 逐 GenerationUnit / Attempt | 整包 |
| **回答的问题** | 「这一镜由哪次执行产出」 | 「这批镜头现在整体什么状态」 |
| **何时可产生** | **R5 即可** | **任意阶段**（R5/R6/R7 都可只读返回） |
| **何时完整** | 随 R6/R7/R8 逐段追加 | 随阶段推进 `receipt_revision` 递增 |
| **字段** | 9 个必填（见 §2） | 5 个必填（见 §3） |

> **为什么不可合并**：合并会丢掉「同一批镜头里**哪几个单元**跑成了」这个事实。
> 逐 Unit 状态是「定位问题」的基础 —— 只看整包 `SUCCEEDED` 无法回答「是哪个镜头的哪次执行出的问题」。
> 实测断言：`ShotExecutionReceipt.as_dict()` **不含** `items` / `aggregate_status`；
> `ProductionReceipt.as_dict()` **含** `items` / `aggregate_status`（`p207_receipts.py`）。

---

## 2. `ShotExecutionReceipt` 字段级定义

| # | 字段 | 类型 | 必填 | 依据 | 说明 |
|---|---|---|---|---|---|
| 1 | `shot_set_hash` | `^[0-9a-f]{64}$` | ✅ | `[R]` L634 | 所属 ShotPackage 的哈希 |
| 2 | `generation_unit_id` | string | ✅ | `[R]` L634 | 单元稳定身份（跨映射 revision 稳定，见 SHOT-UNIT-MAP §3.2） |
| 3 | `shot_ids[]` | string[] ≥1 | ✅ | `[R]` L634/L472 | **一个 unit 聚合多个 shot 时保留全部映射，不强制一对一** |
| 4 | `shot_map_revision` | `^[0-9a-f]{64}$` | ✅ | `[R]` L472/L634 | 映射版本。**必须与生成时的映射一致**，否则回执无法证明「这一镜由哪次执行产出」 |
| 5 | `t5_run_id` | int | ✅ | `[R]` L634 | 证据域 Run |
| 6 | `attempt_id` | int | ✅ | `[R]` L634 | 执行尝试 |
| 7 | `artifact_hashes[]` | string[] | ✅ | `[R]` L634 | 产物哈希 |
| 8 | `payload_hash` | `^[0-9a-f]{64}$` | ✅ | `[R]` L634 | 实际提交负载哈希（与 `ExecutionAttempt.payload_hash` 口径一致） |
| 9 | `status` | enum(4) | ✅ | `[R]` L634 | 逐 Unit 状态，见 §2.1 |
| 10 | `unit_key` | string | ❌ | **`[新增·待裁决]`** | Run 内寻址（对齐 `ExecutionAttempt.node_key`） |
| 11 | `qa` | object | ❌ | `[R]` L591 | **R6 追加**：质检状态 |
| 12 | `cost` | object | ❌ | `[R]` L591 | **R7 追加**：成本状态 |
| 13 | `release` | object | ❌ | `[R]` L591 | **R8 成功才追加**：最终产物与批准 |

### 2.1 `status` 枚举

由 `ExecutionAttempt.State` 映射（`receipts.py` `_ATTEMPT_STATE_MAP`）：

| Attempt.State | 回执 status |
|---|---|
| `QUEUED` | `pending` |
| `STARTING` / `SUBMITTING` / `SUBMITTED` / `RUNNING` / `HEALING` | `running` |
| `SUCCEEDED` | `succeeded` |
| `FAILED` / `RECONCILE_REQUIRED` / `CANCELLED` | `failed` |

> **`CANCELLED` 归入 `failed`** —— 它是「这次执行没成」，不是「还在跑」。
> 若把它算作 `running`，整包会永远停在 `IN_PROGRESS`。

### 2.2 「未追加的段**不出现在**回执里」

`qa` / `cost` / `release` 在未到达该阶段时，**键直接不存在**（而不是填 `null`）。

理由：回执是**执行事实**的记录。「没有质检结论」与「质检结论为 null」是两件事 ——
后者会让人误以为质检跑过且结果为空。

实测断言：`p207_receipts.py` →「逐 Unit 回执不带 qa/cost/release 键（R5 阶段尚未追加）」。

---

## 3. `ProductionReceipt` 字段级定义

| # | 字段 | 类型 | 必填 | 依据 | 说明 |
|---|---|---|---|---|---|
| 1 | `shot_set_hash` | `^[0-9a-f]{64}$` | ✅ | `[R]` L636 | 整包所属 ShotPackage |
| 2 | `t5_run_id` | int | ✅ | `[R]` L636 | 证据域 Run |
| 3 | `items[]` | `ShotExecutionReceipt[]` | ✅ | `[R]` L636 | 逐条回执 |
| 4 | `aggregate_status` | enum(5) | ✅ | `[R]` L636 | 聚合状态，见 §3.1 |
| 5 | `receipt_revision` | int ≥1 | ✅ | `[R]` L636 | 聚合版本号；内容变化即递增 |
| 6 | `target_pipeline_version` | string | ❌ | **`[新增·待裁决]`** | 目标管线版本（便于按管线聚合） |
| 7 | `shot_map_revision` | `^[0-9a-f]{64}$` | ❌ | **`[新增·待裁决]`** | 整包所依据的映射版本 |

### 3.1 `aggregate_status` 枚举与聚合规则

| 值 | 含义 |
|---|---|
| `IN_PROGRESS` | 进行中 / 中间态（R5–R7 已完成但尚未到 R8 也是这个） |
| `SUCCEEDED` | 全链路走完（含 R8 成功） |
| `PARTIAL` | 部分成功（**当前未由 `aggregate_status()` 产出**，见 §3.2） |
| `FAILED` | 失败 |
| **`BLOCKED_R8`** | **R8 该跑但不可用** |

**聚合规则表**：

| 条件 | 结果 |
|---|---|
| 无 item | `IN_PROGRESS` |
| 任一 item 非 `succeeded` | `IN_PROGRESS` |
| 全部 `succeeded` 但**尚未到 R8**（`r8_reached=False`） | `IN_PROGRESS`（**中间态**，不是阻塞） |
| 全部 `succeeded` 且**已到 R8**（`r8_reached=True`）但 R8 不可用 | **`BLOCKED_R8`** |
| 全部 `succeeded` 且已到 R8 且 R8 可用 | `SUCCEEDED` |

> ### ⚠️ `r8_reached` 与 `r8_available` 必须分开
>
> **「还没到 R8」（中间态，`IN_PROGRESS`）** 与 **「到了 R8 但 R8 不可用」（真阻塞，`BLOCKED_R8`）**
> 是两件不同的事。混为一谈会让 R5–R7 的中间态被误报成阻塞 ——
> 那恰好违背 `[R]` L591「**可在任意阶段只读返回**」的要求。
>
> **这是实现过程中被验收脚本实测发现的一个真实语义缺陷**（初版 `aggregate_status()`
> 只看 `r8_available`，导致 R5 中间态被判成 `BLOCKED_R8`），已修正并加了专门断言：
> 「『还没到 R8』与『到了 R8 但不可用』是两种状态（不混淆）」。

### 3.2 `PARTIAL` 为什么当前未产出

`PARTIAL` 在枚举里但 `aggregate_status()` **不产出**它。当前语义下：
「部分 item 失败」归入 `IN_PROGRESS`（还在跑或有失败项，整包未结束）。

**留 `PARTIAL` 的理由**：`Decision.Verdict` 已有 `partial` 档（`models.py` L210），
下游按状态分派时可能需要区分「部分失败待返工」与「还在跑」。
**但 `IN_PROGRESS` 与 `PARTIAL` 的边界需要裁决** —— 见 §6。

---

## 4. 阶段的推进关系

```
R5  ──→ ShotExecutionReceipt 产生（逐 Unit）──→ ProductionReceipt 可只读返回（IN_PROGRESS）
R6  ──→ 追加 qa 段                        ──→ 仍是 IN_PROGRESS（尚未到 R8）
R7  ──→ 追加 cost 段（qa 仍在）            ──→ 仍是 IN_PROGRESS（尚未到 R8）
R8  ──→ 成功才追加 release 段              ──→ SUCCEEDED
      └─ R8 不可用                        ──→ BLOCKED_R8
```

**「追加」而非「替换」**：R7 之后 R6 的 `qa` 段**仍在**（实测断言：「R7 后 R6 的 qa 段仍在（追加而非替换）」）。

---

## 5. 不双写（D2）

`[R]` §20.1 L857：「创作归 Toonflow，证据与正式生产归 Django，桥接只做映射、不双写」。

本模块**只读** `Run` / `ExecutionAttempt` / `Artifact` / `Decision`，
把既有执行事实**映射**成回执：

| 纪律 | 具体做法 |
|---|---|
| **不新建第二套执行事实** | 回执的 `attempt_id` / `artifact_hashes[]` / `payload_hash` 全部**引用**既有行的 id 与哈希，不复制执行结果 |
| **不回写 Toonflow** | 本模块不 import 任何 `toonflow` 模块，不在创作域建表 |
| **回执本身也不落库** | 回执是**只读投影**（由执行事实算出），不新增表 —— 避免「回执表」成为第二份真相 |
| **不写生产库** | 验收脚本用**独立临时库**，生产库哈希/行数前后比对（§7） |

> **为什么回执不落库**：回执的全部字段都从 `ExecutionAttempt` / `Artifact` / `Decision`
> 可完全重算。落一份冗余表就等于多一份可能漂移的真相。若后续需要「回执快照不可变」，
> 应落**内容寻址的快照**（`receipt_hash`）而不是可变表 —— 这也是本文提供
> `receipt_hash` 属性（内容寻址）的原因。

---

## 6. 「新增·待裁决」清单

| # | 项 | 提出理由 | 建议裁决人 | 风险 |
|---|---|---|---|---|
| 1 | `ShotExecutionReceipt.unit_key` | `[R]` L634 的字段清单**没有** `unit_key`，但回执若只有 `generation_unit_id`（跨 revision 稳定身份）则**无法在 Run 内寻址** —— 两个 id 是不同用途 | 集成 owner | 与 `generation_unit_id` 混用 → 定位错单元 |
| 2 | `ProductionReceipt.target_pipeline_version` | `[R]` L636 的字段清单没有，但整包回执若不带管线版本，按管线聚合时要回查 Run | 集成 owner | 缺失 → 聚合查询要跨表 join |
| 3 | `ProductionReceipt.shot_map_revision` | 同上；整包所依据的映射版本对「这批回执是哪版映射产出的」很关键 | 集成 owner | 缺失 → 无法证明整包与逐条同版 |
| 4 | `status` 枚举的**具体取值**（`pending`/`running`/`succeeded`/`failed`） | `[R]` 只说「status」，未给词表 | 集成 owner | 词表不一致 → 下游分派漏状态 |
| 5 | `IN_PROGRESS` 与 `PARTIAL` 的边界 | §3.2 —— 当前 `PARTIAL` 未产出 | 集成 owner + 安全 owner | 边界不清 → 「有失败项」被当成「还在跑」，掩盖失败 |
| 6 | `qa` / `cost` / `release` 三段的**内部字段** | `[R]` 只说「追加质检与成本状态」「追加最终发布产物与批准」，未给结构 | 安全 owner（质检/许可相关） | 字段不足 → 回执证明不了「看过」 |
| 7 | `receipt_hash`（内容寻址哈希） | `[R]` 未提；但回执若要作为不可变快照被引用，需要一个内容寻址锚点 | 集成 owner | 无锚点 → 快照无法对账 |

---

## 7. 验收证据

### 7.1 命令

```powershell
$root='C:\AI\Ai_Agent\AI自媒体赛道'
Push-Location "$root\platform"
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
& "$root\platform\.venv\Scripts\python.exe" "$root\docs\contract\_verify\p207_receipts.py"
Pop-Location
```

**实测：27 项全 PASS，EXIT=0。**

### 7.2 四条验收标准逐条对照

| 验收标准 | 结论 | 实测输出 |
|---|---|---|
| ① **R5 即产生逐镜回执** | ✅ | `[PASS] **R5 即产生逐镜回执**（验收①）  -- R5 阶段产出 2 条逐 Unit 回执` |
| ② **R6/R7 追加状态** | ✅ | `[PASS] **R6 追加质检状态**（验收②）  -- 每条逐 Unit 回执都带 qa 段`<br>`[PASS] **R7 追加成本状态**（验收②）`<br>`[PASS] R7 后 R6 的 qa 段仍在（追加而非替换）` |
| ③ **R8 成功才追加最终产物** | ✅ | `[PASS] **R8 成功才追加最终产物与批准**（验收③）  -- release 段含 final_video_sha256 + approval_hash`<br>`[PASS] R8 未发生时 release 段不存在（不是 null 占位）`<br>`[PASS] R8 成功后 aggregate_status=SUCCEEDED` |
| ④ **R8 不可用 → BLOCKED_R8** | ✅ | `[PASS] **R8 不可用 → aggregate_status=BLOCKED_R8**（验收④）`<br>`[PASS] BLOCKED_R8 不是 FAILED`<br>`[PASS] 『还没到 R8』与『到了 R8 但不可用』是两种状态（不混淆）  -- R5 中间态=IN_PROGRESS / R8 阻塞=BLOCKED_R8` |

### 7.3 生产库未污染（可执行证据）

脚本把 Django 的数据库指向**独立临时 SQLite 文件**（`%TEMP%\p207_testdb_*\p207_test.sqlite3`），
跑完即删；并在运行前后比对生产库。

**实测输出**：

```
生产库哈希（前）：773a3466e359cd0e30abc1be63ead348e7ea8b518e952d71d41a8af413f8254c
生产库哈希（后）：773a3466e359cd0e30abc1be63ead348e7ea8b518e952d71d41a8af413f8254c
[PASS] **生产库文件哈希逐字节不变**
[PASS] **生产库各表行数不变**  -- 前={'core_run': 79, 'core_executionattempt': 137,
  'core_outbox': 137, 'core_decision': 58, 'core_artifact': 69, 'core_nodetask': 414, ...}
  后={'core_run': 79, 'core_executionattempt': 137, 'core_outbox': 137,
  'core_decision': 58, 'core_artifact': 69, 'core_nodetask': 414, ...}
```

> **不重复 P2-06 的坑**：P2-06 owner 的验收脚本曾往生产库写 13 行残留。
> 本脚本**不用** `django.test.TestCase`（它默认连生产库除非配 `TEST['NAME']`），
> 而是**显式改写 `DATABASES['default']['NAME']` 指向临时文件**后再 `migrate`。
> 双重保险：临时库 + 生产库哈希/行数断言。

---

## 8. 风险与未覆盖场景

| # | 场景 | 影响 | 处置 |
|---|---|---|---|
| 1 | **`IN_PROGRESS` 与 `PARTIAL` 边界未定** | 「有失败项」被当成「还在跑」→ 掩盖失败 | 见 §6 第 5 项，**待裁决**。当前 `PARTIAL` 在枚举里但未产出 |
| 2 | **回执不落库** | 回执是**投影**，历史 Attempt/Artifact 若被改写，回执会跟着变 | 已用 `receipt_hash`（内容寻址）提供对账锚点；若需不可变快照，应落**内容寻址快照**而非可变表 |
| 3 | **`shot_map_revision` 依赖上游契约** | P2-02 的映射契约变了，本模块的字段语义要跟着复核 | 契约有冻结快照（测试 owner 的 `FROZEN_SHAPE`），改动会先炸那里 |
| 4 | **`artifact_hashes[]` 的顺序** | 当前按调用方传入顺序，**未排序** | 若下游要对账哈希，建议**排序**后存 —— **待裁决** |
| 5 | **未与 `Decision` 的 `review_evidence` 交叉校验** | 回执的 `qa` 段与 `Decision.review_evidence` 是两套 | 质检与批准都是安全 owner 范围，**本文未越界合并** |
| 6 | **R8 的「不可用」判定依赖外部信号** | `r8_available` 由调用方传入 | 判定依据（服务探测？付费 Key？）属 R8 自身的准入逻辑，不在回执层 |

---

## 9. 回退方案

- 回执模块（`receipts.py`）是**纯新增文件**，**不新增表、不改既有模型** → 回退 = 删除该文件；
- 验收脚本（`p207_receipts.py`）只读、只写临时库 → 回退 = 删除该文件；
- 对既有系统**零影响**：没有迁移、没有 schema 变更、没有既有调用方。

---

## 附录：与 P2-05 的关系

| | P2-05（幂等交接） | P2-07（回执分层） |
|---|---|---|
| 回答的问题 | 「这批镜头**交接过没有**」 | 「这批镜头**执行成什么样了**」 |
| 锚点 | `handoff_key`（三元组） | `shot_set_hash` + `shot_map_revision` |
| 产物 | Run / NodeTask / ExecutionAttempt / Outbox | **只读投影**（不落库） |
| 落库 | ✅（证据域） | ❌（可重算，避免第二份真相） |

两者共享 `shot_set_hash` —— 交接时固化，回执时引用，保证「回执属于哪次交接」可追。
