# Shot → GenerationUnit 映射契约（shot-unit-map/1）

> **P2-02 交付物** ｜ 负责人：Handoff owner（唯一 Accountable）｜ 依赖：P2-01（[SHOT-PACKAGE.md](./SHOT-PACKAGE.md)）
> **JSON Schema**：[`schemas/shot-unit-map.schema.json`](./schemas/shot-unit-map.schema.json)
> **可运行校验**：[`_verify/validate_contract.py`](./_verify/validate_contract.py) ｜ **样例**：[`_verify/samples/shot-unit-map.valid.json`](./_verify/samples/shot-unit-map.valid.json)
>
> **来源标记**：`[R]` = 评审报告；`[U]` = 已实测的上游/平台实物；`[新增·待裁决]` = 本文提出但 `[R]` 未给依据的字段。

---

## 1. 这个契约解决什么

`[R]` L701–L703 把「Shot→GenerationUnit 的一对一/聚合/拆分规则与稳定 ID」列为 ShotPackage 必须补充的**第 1 项**。`[R]` L472 给出原因：

> 「与 Shot→GenerationUnit 映射的关系：映射是**版本化**的（`shot_map_revision`），因为一个 GenerationUnit 可能聚合多个 Shot（见 §10.3 回执分层）；`ShotExecutionReceipt.shot_ids[]` 必须与该映射版本一致，否则回执无法证明『这一镜由哪次执行产出』。」

`[R]` L634 给出回执形态：

> 「R5 每个 GenerationUnit 完成后生成 ShotExecutionReceipt{shot_set_hash, generation_unit_id, shot_ids[], shot_map_revision, t5_run_id, attempt_id, artifact_hashes[], payload_hash, status}；**一个 GenerationUnit 聚合多个 Shot 时，shot_ids[] 保留全部映射，不强制一对一**」

因此本契约回答两个问题：

1. **一个 Shot 与一个 GenerationUnit 是什么关系？**（一对一 / 聚合 / 拆分 —— 显式声明，不靠猜）
2. **映射变了，历史回执怎么办？**（版本化 —— 旧回执仍指向旧 revision，不被静默改写）

---

## 2. 聚合 / 拆分规则

### 2.1 三种关系（`aggregation` 枚举）

| 值 | 含义 | 形态 | `[R]` 依据 |
|---|---|---|---|
| `one_to_one` | 一 Shot 对一 Unit | `unit.shot_ids` 长度 = 1，且该 shot 不出现在其他 unit | 常规情形 |
| `many_to_one` | **多 Shot 合成一 Unit** | 一个 unit 的 `shot_ids` 长度 > 1 | L472「一个 GenerationUnit 可能聚合多个 Shot」；L634「shot_ids[] 保留全部映射，不强制一对一」 |
| `one_to_many` | **一 Shot 拆成多 Unit** | 同一 `shot_id` 出现在**多个** unit 的 `shot_ids` 中 | L701 第 1 项明确要求区分「聚合/拆分」 |

> **为什么必须显式声明 `aggregation`**：回执侧需要能区分「这个 unit 覆盖了 3 个镜头」与「这个 unit 是某镜的第 2 段」。若不声明，回执只能靠数 `shot_ids` 的长度去猜 —— 遇到「1 个 shot 被拆成 2 个 unit」时，`len(shot_ids)==1` 与 `one_to_one` 无法区分。

### 2.2 双向索引不变量

映射文档内含**两处** shot↔unit 关系，**必须互为逆映射**：

```
units[].shot_ids[]          ←→   shot_index[].(shot_id, unit_id)
```

| 不变量 | 校验方式 |
|---|---|
| `shot_index` 与 `units.shot_ids` 互为逆映射 | 语义层（`check_shot_unit_map`）实测通过 |
| 映射引用的 `shot_id` **均存在于** ShotPackage | 语义层实测：3 个 shot 全部命中 |
| ShotPackage 的**每个** shot **都被**映射到某 unit | 语义层实测：无漏映射 |
| `unit.shot_ids` 非空 | schema（`minItems: 1`），实测空数组被拒 |

> **「不得漏映射」是硬不变量**：漏掉的镜头**永远不会产出回执**，从 T6 镜头墙看是「漏了一镜」，从证据链看是「无执行事实」。这与 `[R]` L890 的「逐单元 ShotExecutionReceipt 能映射 shot_ids[]」要求直接对应。

### 2.3 拆分场景下的索引

`shot_index` 的**条目**按 `(shot_id, unit_id)` 唯一 —— 同一 `shot_id` 可以有**多条**不同 `unit_id` 的索引项（拆分场景）。每条带 `ordinal_in_unit` 表示该 shot 在该 unit 内的位置。

样例（拆分场景，由 §5.2 的测试构造）：

```
shot_index: [
  {shot_id: shot-0001, unit_id: unit-a,  ordinal_in_unit: 1},
  {shot_id: shot-0002, unit_id: unit-a,  ordinal_in_unit: 2},
  {shot_id: shot-0003, unit_id: unit-b,  ordinal_in_unit: 1},
]
```

---

## 3. 稳定 ID 规则

### 3.1 `shot_id`（继承 P2-01）

见 [SHOT-PACKAGE.md §3.3](./SHOT-PACKAGE.md#33-shot_id--稳定身份规则)。要点：**不靠列表下标**；单镜重拍 = 同 id + 新 revision。

### 3.2 `unit_id` —— GenerationUnit 的稳定标识

**规则**：

| # | 规则 | 理由 |
|---|---|---|
| R1 | **跨 `shot_map_revision` 必须稳定** | 若每次改映射都重新生成 unit_id，则历史回执指向的 `generation_unit_id` 全部失效，`[R]` L472 的「回执必须与该映射版本一致」就无从谈起 |
| R2 | **只有当该 unit 的镜头集合真的改变时才改变** | 集合未变而 id 变了 = 无意义的断裂 |
| R3 | 格式 `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` | 与 `shot_id` 同族，便于交叉引用 |
| R4 | **不携带 ordinal** | `unit.ordinal` 是**排序依据**，随时间线调整而变；把它编进 id 会让排序调整变成身份变更 |

> **R1 与 R2 的实际含义**：改映射时，**新增/删除 unit 要新 id；仅调整顺序或参数则 id 不变**。若一个聚合 unit 被拆成两个，**原 id 归给其中一个（保持不变），另一个取新 id**（如 `unit-a` + `unit-a.b`）—— 这样指向原 unit 的旧回执仍然指得对。

### 3.3 `unit_key` —— T5 Run 内的节点键

| 项 | 规则 | 依据 |
|---|---|---|
| 格式 | `^[A-Za-z0-9][A-Za-z0-9_-]{0,15}$` | `[U]` `ExecutionAttempt.node_key` 是 `max_length=16` |
| 用途 | 在 T5 Run 内标识该 unit 对应的节点 | `[U]` `ExecutionAttempt.node_key` |
| 与 `unit_id` 的关系 | **两个不同的东西**：`unit_id` 是跨映射稳定身份，`unit_key` 是 Run 内寻址 | 跨 Run 时 `unit_key` 可复用，`unit_id` 不可 |

> **为什么分开**：`unit_key` 是**运行期寻址**（Run 内），`unit_id` 是**契约期身份**（跨映射、跨回执）。若混用，Run 重建时 `unit_key` 变化会连带打断历史回执。

---

## 4. `shot_map_revision` —— 映射版本化机制

### 4.1 定义

`shot_map_revision` = 映射文档**规范化序列化后的 SHA-256**（64 位小写十六进制）。
规范化口径与 `shot_set_hash` 一致（键排序 + 紧凑分隔符 + UTF-8），见 [SHOT-PACKAGE.md §3.1](./SHOT-PACKAGE.md#31-shot_set_hash)。

**改变映射 ⇒ 产生新 `shot_map_revision`；revision 本身即映射的身份。**

### 4.2 「映射变更不静默改历史回执」的确切机制

这是本契约最核心的一条。机制由**四个约束**共同保证：

| # | 约束 | 机制作用 |
|---|---|---|
| C1 | **回执携带 `shot_map_revision`** | `[R]` L634 的回执形态已含该字段。回执因此**自带它所依据的映射版本**，不依赖「当前映射」 |
| C2 | **旧 revision 的映射文档必须仍可解析** | 历史回执指向旧 revision 时，旧映射文档本身仍是合法实例（实测：`旧 revision 的映射文档仍是合法实例（可回放）`） |
| C3 | **新映射不覆盖旧映射** | 映射变更 = **新增**一份带新 revision 的映射文档，旧文档不被修改。语义上等同于 `[R]` L715「解锁只改变当前有效指针，**不改旧 Artifact**；历史恢复创建新 revision」 |
| C4 | **回执对象不被任何写操作改写** | 改映射的操作**只写新映射**，不触碰既有回执行 |

> **关键区分**：**「当前有效指针」与「历史 revision」是两个概念**。
> - 当前有效指针 → 指向最新 revision 的映射（可随创作进展变化）；
> - 历史 revision → 不可变，旧回执永远指向它。
>
> 这与 `[R]` L715–716 的上游锁稿失效传播原则同构：「旧产物可追溯，但不得作为当前版本继续生成或发布」。

### 4.3 两条路径的对照

| | 旧回执 | 新回执 |
|---|---|---|
| `shot_map_revision` | 旧 revision（**不变**） | 新 revision |
| `shot_ids[]` | 旧映射下的 shot 集合（**不变**） | 新映射下的 shot 集合 |
| `generation_unit_id` | 旧 unit_id | 新 unit_id（若 unit 被拆/并） |
| `payload_hash` / `attempt_id` | 原值 | 新值 |

> **这就是「不静默改写」的具体含义**：映射变更**不追溯修改**任何已产生的回执；新执行产生新回执，指向新 revision。回执之间通过 `shot_set_hash` + `shot_map_revision` 两个哈希可以互相区分。

### 4.4 与平台幂等的接口（P2-05 交接）

`[U]` 平台 `ExecutionAttempt` 有 `job_key`（max_length=160, db_index）与 `Outbox.job_key`（unique）。
建议：**幂等键包含 `shot_map_revision`**，即 `job_key = f(..., shot_map_revision)`。

理由：
- **映射没变** → `shot_map_revision` 不变 → 同一 job 正确识别为重复 → 幂等拦截生效；
- **映射变了**（如镜头集合调整）→ `shot_map_revision` 变 → 视为**新任务**而非重复 → 不会因映射变更而误吞合法的新执行；
- 反之，若幂等键**不含** revision，则「映射变了但镜头内容没变」的场景会被误判为重复而丢弃合法执行。

> **本条为建议，具体方案待 P2-04/P2-05 定稿**（P2-04 依赖 P2-01/02/03，本任务不越界）。

---

## 5. 验收证据

### 5.1 验收①：一个 Unit 可聚合多个 Shot，且映射可版本化

**实测输出**：

```
[PASS] 一个 Unit 可聚合多个 Shot（验收①）  -- 聚合 unit: [('unit-a', ['shot-0001', 'shot-0002'])]
[PASS] 改映射后 shot_map_revision 改变  -- 45566df69e81… -> b18b8fe81812…
[PASS] 旧 revision 的映射文档仍是合法实例（可回放）
```

样例中 `unit-a` 聚合 `shot-0001` + `shot-0002`（`aggregation: many_to_one`），`unit-b` 直连 `shot-0003`（`one_to_one`）—— 一份映射内**同时**存在聚合与直连两种关系。

### 5.2 验收②：映射变更不静默改历史回执

**实测输出**：

```
[PASS] 旧回执未被静默改写（对象内容不变）  -- shot_map_revision 仍为 45566df69e81…
[PASS] 旧回执的 shot_map_revision 仍是旧 revision（未跟随新映射）  -- 旧=45566df69e81… 新=b18b8fe81812…
[PASS] 旧回执的 shot_ids[] 未被新映射改写  -- 旧 shot_ids=['shot-0001', 'shot-0002'] / 新映射下同 shot 的 unit=['unit-a']
[PASS] 旧 revision 的映射文档仍是合法实例（可回放）
```

**测试构造**（`check_revision_immutability()`）：

1. 取样例映射，把聚合 unit `unit-a` **拆成两个**：`unit-a`（保留 shot-0001）与新 unit `unit-a.b`（承接 shot-0002），`aggregation` 置为 `one_to_many`；
2. 重算 `shot_map_revision` → 变化 ✅；
3. 构造一份「历史回执」（含 `shot_set_hash` / `generation_unit_id` / `shot_ids[]` / `shot_map_revision` / `attempt_id` / `payload_hash` / `status`，形态照 `[R]` L634）；
4. 执行改映射操作后，断言：
   - 旧回执**对象内容完全不变**；
   - 旧回执的 `shot_map_revision` **仍是旧值**（未跟随新映射）；
   - 旧回执的 `shot_ids[]` **未被新映射改写**；
   - 旧 revision 的映射文档**仍是合法 schema 实例**（可回放）。

### 5.3 校验命令

```powershell
$root='C:\AI\Ai_Agent\AI自媒体赛道'
$py="$root\platform\.venv\Scripts\python.exe"
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
Push-Location $root
& $py docs\contract\_verify\validate_contract.py
Pop-Location
```

实测：**52 项全 PASS，EXIT=0**（完整输出见 [SHOT-PACKAGE.md §5.1](./SHOT-PACKAGE.md#51-校验命令与实测输出)）。

映射相关的实测条目：

```
[PASS] ShotUnitMap 正例通过 schema 校验
[PASS] shot_index 与 units.shot_ids 互为逆映射  -- units 侧={'shot-0001': ['unit-a'], 'shot-0002': ['unit-a'], 'shot-0003': ['unit-b']} / index 侧={'shot-0001': ['unit-a'], 'shot-0002': ['unit-a'], 'shot-0003': ['unit-b']}
[PASS] 映射引用的 shot_id 均存在于 ShotPackage  -- 3 个 shot 全部命中
[PASS] ShotPackage 的每个 shot 都被映射到某 unit  -- 无漏映射
[PASS] 一个 Unit 可聚合多个 Shot（验收①）  -- 聚合 unit: [('unit-a', ['shot-0001', 'shot-0002'])]
[PASS] 缺必填被拒: ShotUnitMap.schema
[PASS] 缺必填被拒: ShotUnitMap.shot_map_revision
[PASS] 缺必填被拒: ShotUnitMap.shot_set_hash
[PASS] 缺必填被拒: ShotUnitMap.source_project
[PASS] 缺必填被拒: ShotUnitMap.target_pipeline_version
[PASS] 缺必填被拒: ShotUnitMap.units
[PASS] 缺必填被拒: ShotUnitMap.shot_index
[PASS] 空 unit.shot_ids 被拒  -- units/0/shot_ids: [] should be non-empty
[PASS] 非法 aggregation 被拒  -- units/0/aggregation: 'some_to_some' is not one of ['one_to_one', 'one_to_many', 'many_to_one']
```

---

## 6. 字段表

### 6.1 包级

| 字段 | 类型 | 必填 | 依据 | 说明 |
|---|---|---|---|---|
| `schema` | `const "shot-unit-map/1"` | ✅ | 口径对齐 `decision.schema.json` `[U]` | 契约版本 |
| `shot_map_revision` | `^[0-9a-f]{64}$` | ✅ | `[R]` L472 | **映射版本标识**，见 §4 |
| `shot_set_hash` | `^[0-9a-f]{64}$` | ✅ | `[R]` L634 | 所覆盖的 ShotPackage 的哈希；**跨 shot_set_hash 的映射非法** |
| `source_project` | object | ✅ | `[R]` L686 | 与 ShotPackage 同 |
| `target_pipeline_version` | string ≥1 | ✅ | `[R]` L710 | 目标管线版本 |
| `units` | array ≥1 | ✅ | `[R]` L634 | GenerationUnit 列表 |
| `shot_index` | array ≥1 | ✅ | §2.2 | Shot 侧反向索引 |

### 6.2 单元级

| 字段 | 类型 | 必填 | 依据 | 说明 |
|---|---|---|---|---|
| `unit_id` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` | ✅ | §3.2 | **稳定身份**，跨 revision 保持 |
| `unit_key` | `^[A-Za-z0-9][A-Za-z0-9_-]{0,15}$` | ✅ | `[U]` `node_key` max_length=16 | Run 内寻址 |
| `ordinal` | int ≥1 | ✅ | `[R]` L890（时间线顺序） | 顺序，非身份 |
| `shot_ids` | array ≥1 | ✅ | `[R]` L634 | 本 unit 覆盖的 shot（**可多**） |
| `aggregation` | enum(3) | ❌ | `[R]` L701 | 聚合类型，见 §2.1 |
| `duration` | number >0 | ❌ | `[R]` L469 | 单元总时长 |
| `content_map` | object | ❌ | `[R]` L634/L704 | O2 产出；**生成规则未覆盖**（见 §7） |
| `reference_bindings` | array | ❌ | `[R]` L634/L704 | O3 产出；**允许为空**（不虚构每镜有图） |
| `reference_bindings[].slot` | string ≥1 | ✅ | `[U]` R3 notes | 槽位名 |
| `reference_bindings[].asset_id` | string ≥1 | ✅ | `[U]` R3 notes | 平台资产 id |
| `reference_bindings[].asset_sha256` | `^[0-9a-f]{64}$` | ❌ | `[U]` Artifact 哈希口径 | 钉住内容 |
| `reference_bindings[].scope` | `unit \| run` | ❌ | `[R]` L704 | **Run 级 vs 单元级**（该缺口的形态部分） |
| `source_mode` | `original \| remake` | ❌ | `[R]` L699 | 与包级一致 |

---

## 7. 未覆盖项与「新增·待裁决」

### 7.1 新增·待裁决

| 字段 | 提出理由 | 建议裁决人 | 风险 |
|---|---|---|---|
| `aggregation` 枚举三值 | `[R]` L701 要求区分「一对一/聚合/拆分」，但未给枚举名 | 集成 owner + Handoff owner | 命名与 T5 既有术语不一致 → 跨方理解偏差 |
| `reference_bindings[].scope`（`unit`/`run`） | `[R]` L704 明确要求明确「R3 Run 级和单元级 bindings」的区别，但未给标记方式 | 集成 owner | 若两级混在一层 → 资产归属错乱 |
| `shot_index`（显式反向索引） | `[R]` 未要求显式索引。可从 `units[].shot_ids` 反推 | 集成 owner | 冗余字段 → 两处不一致；**本文用语义层强制互为逆映射来消除该风险** |
| `unit.duration` | 单元总时长的聚合方式（求和 / 按拆分比例）未定义 | 集成 owner | 口径不一 → 成片时长与镜头时长对不上 |
| `unit.ordinal` | 单元顺序与 `shot_ids` 内顺序的关系未定义 | 前端 owner | 双重顺序源 → 排序歧义 |

### 7.2 未覆盖（`[R]` L704 缺口 #2 的剩余部分）

- **`content_map` 的合法生成方式**：形态已定（对象），**生成规则未覆盖**。O2 产出。
- **Run 级与单元级 bindings 的分工规则**：`scope` 字段能**标记**级别，但**何时该用哪级**的规则未覆盖。O3 产出。
- **无资产槽位如何表达为「合法缺失」**：`reference_bindings` 允许为空数组，但「某槽位本应有资产却没绑」的区分需要额外的 `content_map` 语义，未覆盖。

### 7.3 未覆盖：帧数/成本档

- `[R]` L706（帧上限映射）与 L708（成本档）**均不在本契约**。成本档属 O2 `[R]` L699。

---

## 8. 未覆盖场景与风险

| # | 场景 | 影响 | 处置 |
|---|---|---|---|
| 1 | **`unit_id` 稳定性靠约定**，无机制强制 | 创作方若随意改 id，历史回执的 `generation_unit_id` 失指 | 建议 O1 validator 校验：unit_id 在新旧 revision 间**未变**除非集合真变；本文只能定义规则，无法强制 |
| 2 | **映射与 ShotPackage 的绑定只靠 `shot_set_hash` 字符串** | 若创作方同时改了镜头内容并复用旧 `shot_set_hash`，映射与包就对不上 | `shot_set_hash` 必须随镜头内容重算（§3.1 口径）；建议 O1 校验 |
| 3 | **旧 revision 的映射文档存哪儿** | 若只保留「当前有效指针」，旧回执就回放不了 | 需持久化所有 revision（append-only），非本文定义，但**是本机制成立的前提** |
| 4 | **拆分场景下 `ordinal_in_unit` 的语义** | 同一 shot 拆成多段时，各段的先后 | 已给字段，具体语义待裁决（§7.1） |
| 5 | `unit_key` 在 Run 重建后变化 | 旧回执按 `unit_id` 指认，按 `unit_key` 寻址会指错 | 这正是 §3.3 要求两者分开的理由；**回执应引用 `unit_id` 而非 `unit_key`** |

---

## 附录：文件清单

| 文件 | 用途 |
|---|---|
| `schemas/shot-unit-map.schema.json` | 映射 JSON Schema（draft-07） |
| `_verify/validate_contract.py` | 校验器（`check_shot_unit_map` + `check_revision_immutability`） |
| `_verify/samples/shot-unit-map.valid.json` | 正例样例（聚合 + 直连） |
| [SHOT-PACKAGE.md](./SHOT-PACKAGE.md) | P2-01 契约文档（字段表、哈希口径、待裁决清单） |
