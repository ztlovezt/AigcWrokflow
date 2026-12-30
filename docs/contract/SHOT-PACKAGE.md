# ShotPackage 交接契约（shot-package/1）

> **P2-01 交付物** ｜ 负责人：Handoff owner（唯一 Accountable）｜ 依赖：无
> **JSON Schema**：[`schemas/shot-package.schema.json`](./schemas/shot-package.schema.json)
> **可运行校验**：[`_verify/validate_contract.py`](./_verify/validate_contract.py) ｜ **样例**：[`_verify/samples/shot-package.valid.json`](./_verify/samples/shot-package.valid.json)
> 配套：[SHOT-UNIT-MAP.md](./SHOT-UNIT-MAP.md)（P2-02）
>
> **来源标记**：`[R]` = 评审报告（`2026-12-01_AI影视创作工作流_架构与移植评审报告.md`）；`[U]` = 已实测的上游/平台实物；`[新增·待裁决]` = 本文提出但 `[R]` 未给依据的字段。

---

## 0. 这个契约是什么，不是什么

`[R]` L699–L701 给出了 ShotPackage 的**定位**，本文严格照此，不扩张：

> 「本次明确采用**独立 original 管线**（提议 `original.h3.local_to_api.v1`）：复刻链继续使用现有 R0–R3；原创链新建 Original Run，以原创前置节点 **O0 来源与权利校验 → O1 ShotPackage/上下文校验 → O2 GenerationUnit 与成本档 → O3 资产绑定与 manifest** 产出共享 R4 所需的 units/content_map/reference_bindings，再进入 R4/N3 与后续 worker。它不是跳过 R0–R3，也不是伪造 breakdown，而是**受控替换原创场景下的前置语义**」
>
> 「因此 `ShotPackage` 仍是**待 spike 验证的候选共享契约**，必须补充：…」

所以本文做的是三件事，**且只有这三件**：

| 本文做的 | 本文**不做**的 |
|---|---|
| 定义 ShotPackage 的**字段形态**与**校验规则**（fail-closed） | ❌ 不定义创作态与证据态的归属（D2：创作态归 Toonflow，证据态归 Django；契约只做映射） |
| 把 `[R]` L701–708 列出的 6 项缺口逐条对应到字段或登记为待裁决 | ❌ 不伪造参考片 breakdown；不把等价字段当作原 R0–R3 已完成 |
| 给出可运行的校验与负例证据 | ❌ 不新增平台侧模型（`platform/core/models.py` 不在写范围） |

> **D2 不双写** `[R]` §20.1 L857：本文只定义**交接边界上的形态**。ShotPackage 由创作域（T6 / Toonflow fork）产出并**只读**交接到证据域（T5 / Django）；交接后证据域的回执、Attempt、Outbox 由平台自己写，创作域不回写。

---

## 1. 字段总表

### 1.1 包级（ShotPackage）

| 字段 | 类型 | 必填 | 依据 | 说明 |
|---|---|---|---|---|
| `schema` | `const "shot-package/1"` | ✅ | 口径对齐 `config/schemas/decision.schema.json` 的 `"schema": {"const": "video/decision/1"}` `[U]` | 契约版本标识 |
| `shot_set_hash` | `^[0-9a-f]{64}$` | ✅ | `[R]` L686/L710 | 全体 shot 的规范化内容哈希；handoff 唯一性键三要素之一 |
| `source_mode` | `original \| remake` | ✅ | `[R]` L699 | **创作来源模式**，见 §1.3 |
| `source_project.toonflow_project_id` | string ≥1 | ✅ | `[R]` L686 | 创作域项目 id |
| `source_project.film_project_id` | string ≥1 | ✅ | `[R]` L686 | 证据域项目 id（**两系统模型不可直接互认**） |
| `target_pipeline_version` | string ≥1 | ❌ | `[R]` L710 | 目标管线键+版本 |
| `settings_revision` | string ≥1 | ❌ | `[R]` §14 行为闭环 3 | 入队时固化的设置快照版本 |
| `shots` | array[shot] ≥1 | ✅ | `[R]` L469/L634 | 镜头列表 |
| `validators` | array[validator] ≥1 | ✅ | `[R]` L701/L708 | **校验记录**，见 §1.4 |
| `context_manifest_hash` | `^[0-9a-f]{64}$` | ✅ | `[R]` L688/L708 | ContextManifest 哈希 |

### 1.2 镜头级（shot）

| 字段 | 类型 | 必填 | 依据 | 说明 |
|---|---|---|---|---|
| `shot_id` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` | ✅ | `[R]` L469 | **稳定身份**，规则见 §3.3 |
| `ordinal` | int ≥1 | ✅ | `[R]` L469 | 顺序号（**排序依据，非身份**） |
| `duration` | number >0 | ✅ | `[R]` L469/L706 | 目标时长（秒） |
| `fps` | int 1..240 | ✅ | `[R]` L469/L706 | 帧率 |
| `aspect` | `^[0-9]{1,3}:[0-9]{1,3}$` | ✅ | `[R]` L469 | 画幅 |
| `prompt_ir` | object | ✅ | `[R]` L707 | 提示词中间表示，见 §1.5 |
| `prompt_ir.segments` | array ≥1 | ✅ | `[R]` L707 | 分段提示词 |
| `prompt_ir.segments[].role` | enum(6) | ✅ | `[U]` `config/pipelines/remake.h3.local_to_api.v1.json` R4 notes「提示词六段式」 | subject/action/environment/camera/lighting/style |
| `prompt_ir.segments[].text` | string ≥1 | ✅ | — | 段文本 |
| `prompt_ir.segments[].node_ref` | string ≥1 | ❌ | `[U]` CANVAS-CONTRACT §1.1 Node.id | 回指创作态画布节点 |
| `prompt_ir.negative` | string[] | ❌ | `[R]` L707 | 负面提示词（负向冗余） |
| `negative` | string[] | ❌ | `[R]` L707 | 负面提示词（正向冗余） |
| `seed` | int 0..2³²−1 | ✅ | `[R]` L707 | **必填** —— 缺 seed 即不可复算，fail-closed 拒绝 |
| `workflow_template.workflow_id` | string ≥1 | ✅ | `[R]` L707 | workflow 模板引用（**非 workflow 本体**） |
| `workflow_template.version` | string ≥1 | ❌ | `[R]` L699「必须显式版本化」 | 模板版本 |
| `workflow_template.params` | object | ❌ | — | 模板参数（允许空对象） |
| `dialogue` | object \| null | ❌ | `[R]` L389/L426 | 台词；**允许 null**（空镜/旁白） |
| `asset_bindings` | array | ❌ | `[R]` L705 | **允许空数组** —— 不虚构「每镜必须有图」 |
| `asset_bindings[].slot` | string ≥1 | ✅ | `[R]` L704 | content_map 槽位名 |
| `asset_bindings[].asset_id` | string ≥1 | ✅ | `[U]` R3 notes「按 content_map 槽位从资产库绑定 asset_id」 | 平台资产 id |
| `asset_bindings[].asset_sha256` | `^[0-9a-f]{64}$` | ❌ | `[U]` 平台 Artifact 哈希口径 | 钉住资产内容 |
| `asset_bindings[].role` | enum(5) | ❌ | **`[新增·待裁决]`** | 资产角色，见 §4.1 |
| `asset_bindings[].optional` | boolean | ❌ | **`[新增·待裁决]`** | 绑定是否可选，见 §4.1 |
| `continuity` | object | ❌ | `[R]` L426 | 跨镜连续性显式声明 |
| `continuity.axis` | enum(4) | ❌ | **`[新增·待裁决]`** | 左右轴线，见 §4.1 |
| `continuity.pose_handoff_from` | string ≥1 | ❌ | `[R]` L426「姿势接力」 | 接力来源 shot_id |
| `continuity.notes` | string | ❌ | — | 备注 |
| `source_mode` | `original \| remake` | ✅ | `[R]` L699 | **镜头级冗余**，用于单镜独立校验，见 §1.3 |
| `revision.revision` | int ≥1 | ✅ | `[R]` L470 | 该 shot_id 的第几版 |
| `revision.payload_hash` | `^[0-9a-f]{64}$` | ✅ | `[U]` `ExecutionAttempt.payload_hash`（max_length=64） | 实际提交 payload 哈希 |
| `revision.plan_hash` | `^[0-9a-f]{64}$` | ❌ | `[U]` `ExecutionAttempt.plan_hash` | 所属 plan 哈希 |
| `references` | array | ❌ | `[U]` CANVAS-CONTRACT §1.1/§1.2 | 创作态引用（节点/边/技能/资产），**不参与生产证据** |

### 1.3 `source_mode`（`original | remake`）—— 必填且跨层一致

`[R]` L699 明确原创链与复刻链是**两条不同的前置语义**，且「不得调用要求 `source_path` 的现有 remake 建 Run 入口」。因此 `source_mode` 是**必填**，不是可选标注。

**为什么包级与镜头级都带**：

| 层级 | 作用 | 校验方式 |
|---|---|---|
| 包级 `source_mode` | 声明整包的来源模式 | 必填；决定适配器走原创 O0–O3 还是复刻 R0–R3 |
| 镜头级 `source_mode` | 让**单个镜头被抽出**（如单镜重拍、单元级校验）时仍可判定来源 | 必填；**必须等于包级**（语义层强制） |

> **为什么镜头级也要必填而不是可选**：fail-closed 原则 —— 若镜头级可缺，则单镜抽出后无法判定来源，而「无法判定」必须表现为**拒绝**而非「放行」。可选字段会退化成默认放行。

### 1.4 `validators` —— 校验记录，fail-closed 的载体

`[R]` L701 要求补「校验记录和批准哈希」，L699 要求「校验与批准必须显式版本化」。

| 字段 | 必填 | 说明 |
|---|---|---|
| `validator_id` | ✅ | 校验器标识。O1 产出的记录应带此 id |
| `version` | ❌ | 校验器版本（**建议必填**，理由见 §4.1） |
| `passed` | ✅ | **必须为 `true`**；任一条为 `false` 即整体拒绝 |
| `input_hash` | ❌ | 被校验输入哈希，使记录可复算 |
| `detail` | ❌ | 说明 |

> **draft-07 的局限与应对**：JSON Schema draft-07 **无法**表达「数组中所有元素的 `passed` 都为 `true`」。这不是可以忽略的 —— 忽略就等于给 fail-closed 开一个洞。
> 应对：schema 保证结构与类型，**跨字段/跨元素语义由校验器的语义层承担**（见 §5.2）。两层都通过才算通过。

### 1.5 `prompt_ir` —— 中间表示，不是最终 prompt

`[R]` L707 要求交接「创作意图」。**最终 prompt 由 T5 的 R4 生成**（`[U]` R4 notes：「提示词六段式 + workflow build + E3 契约校验」），不在本契约内。

因此 `prompt_ir` 是**创作域的结构化意图**，交接后仍可复算 —— 这正是 `[R]` L511 的判据：「T5 能用**同一 ShotPackage** 复算出生成计划、执行记录、质检和交付证据」。

`role` 枚举对应 R4 的六段式；`node_ref` 回指画布节点，但**不参与**稳定身份。

---

## 2. 字段与 `[R]` L701 六项缺口的对应

`[R]` L701–L708 列出 ShotPackage「必须补充」的 6 项。本文逐条给出落点：

| # | `[R]` 缺口原文 | 本文落点 | 状态 |
|---|---|---|---|
| 1 | 「Shot→GenerationUnit 的一对一/聚合/拆分规则与稳定 ID」 | → **[SHOT-UNIT-MAP.md](./SHOT-UNIT-MAP.md)**（P2-02，独立文档 + 独立 schema） | ✅ 已定义（独立契约） |
| 2 | 「`content_map`、R3 Run 级和单元级 bindings 的合法生成方式」 | `asset_bindings[].slot`（槽位名）+ 映射侧 `content_map` / `reference_bindings[].scope`（`unit`/`run`）**形态**已定义；**生成方式**属 O2/O3 职责 | ⚠️ **形态已定，生成规则未覆盖**（见 §4.2） |
| 3 | 「哪些镜头/模型允许无参考图，不能虚构『每镜必须有图』的规则」 | `asset_bindings` **允许空数组**；`optional` 标记；**未**引入任何「必须有图」的强制 | ✅ **明确不虚构**（§6.1） |
| 4 | 「帧数/秒数/fps/画幅/模型能力与本机帧上限映射」 | `duration`/`fps`/`aspect` 三者必填且类型受约束；**帧数上限映射未做** | ⚠️ **部分覆盖**（见 §4.3） |
| 5 | 「创作意图、负面提示、seed、workflow 模板、上下文与技能版本」 | 创作意图→`prompt_ir`；负面提示→`negative` + `prompt_ir.negative`；seed→`seed`；workflow 模板→`workflow_template`；上下文→`context_manifest_hash`；**技能版本未覆盖** | ⚠️ **缺『技能版本』**（见 §4.4） |
| 6 | 「权利来源、出网许可、成本档、校验记录和批准哈希」 | 校验记录→`validators`；批准哈希→`revision.plan_hash`/`payload_hash`；**权利来源/出网许可/成本档未覆盖** | ⚠️ **部分覆盖**（见 §4.5） |

> **诚实口径**：6 项中 **1 项完全覆盖**（#3）、**1 项由 P2-02 独立覆盖**（#1）、**4 项部分覆盖并已登记未覆盖部分**。未覆盖部分**不在本契约内伪造**，逐条列在 §4。

---

## 3. 哈希与标识的口径

### 3.1 `shot_set_hash`

- **输入**：ShotPackage 中 `shots[]` 的**规范化序列化**（键排序、无多余空白、UTF-8）。
- **算法**：SHA-256，输出 64 位小写十六进制。
- **校验**：schema 的 `^[0-9a-f]{64}$`。
- **用途**：handoff 唯一性键 `(source_project, shot_set_hash, target_pipeline_version)` 三要素之一 `[R]` L710；防止重复交接。
- **与回执的关系**：必须与 `ShotExecutionReceipt.shot_set_hash` **逐字符一致** `[R]` L634。

> **本契约只定义口径，不规定实现**：具体序列化函数（是否含 `ordinal`、是否含 `revision`）属实现细节，但**同一实现内必须稳定**。本文 `_verify/validate_contract.py` 中的 `stable_json()` 是一个参考实现（键排序 + 紧凑分隔符），**仅用于演示与自检，不是生产实现**。

### 3.2 `context_manifest_hash`

ContextManifest（创作上下文锁定清单）的哈希。与 `shot_set_hash` 分开，因为二者会**独立演进**：上下文变了但镜头没变是常见情形（换了一段参考图），此时 `shot_set_hash` 不变而 `context_manifest_hash` 变。

### 3.3 `shot_id` —— 稳定身份规则

> `[R]` L469：「**FilmShot** = 逻辑镜头的稳定身份：shot_id、ordinal、所属 shot_set_hash、关联资产绑定、目标时长/fps/画幅 ｜ **交接、回执与重拍都要稳定指向『同一镜』，不能靠列表下标**」

**规则**：

1. `shot_id` **不依赖列表下标**。`ordinal` 是排序依据，`shot_id` 才是身份 —— 两者严格分离。
2. **包内唯一**（语义层强制）。重复 `shot_id` 即拒绝。
3. **单镜重拍不换 id**。重拍 = 同一 `shot_id` 的**新 revision**（`revision.revision` 递增），不是新增一个 id。
4. **跨 shot 包保持稳定**：同一逻辑镜头在后续 ShotPackage 中仍用同一 `shot_id`（否则回执无法证明「同一镜」）。
5. **字符集**：`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` —— 便于嵌入路径、URL 与 T5 的 `node_key`（max_length=16）等受限字段。

> **格式未强行绑定 UUID**：UUID 能保证唯一但可读性差，且 `[R]` 未要求。**前缀+序号**（如 `shot-0001`）在创作场景更可维护，同时靠「包内唯一 + 跨包稳定」保证语义正确。**若后续要求全局唯一，可加 `source_project` 前缀** —— 这是**格式层面的可演化点**，schema 已允许。

### 3.4 帧数 / 秒数 / fps

- 总帧数 = `round(duration * fps)`。
- schema 保证 `duration > 0`、`fps ∈ [1,240]`、`aspect` 形如 `W:H`。
- **本机帧上限的映射未做** —— 见 §4.3（`[R]` L706 缺口 #4 的未覆盖部分）。

### 3.5 `source_mode` 跨层一致（语义层强制）

包级 `source_mode` 必须等于每个镜头级 `source_mode`。不一致 → 拒绝（语义层拦截，实测见 §5.2）。

---

## 4. 「新增·待裁决」字段与未覆盖项

> **纪律**：以下每一项都**没有** `[R]` 依据，或虽有依据但本文未覆盖。**不得当作既定事实使用。**

### 4.1 新增·待裁决字段清单

| 字段 | 提出理由 | 建议裁决人 | 风险 |
|---|---|---|---|
| `asset_bindings[].role` | `[R]` 未给资产角色枚举。`[U]` R3 notes 只说「按 content_map 槽位从资产库绑定 asset_id」，未定义槽位的角色分类。但区分 `reference`/`style`/`character` 对 R3 的槽位绑定语义必要 | 安全 owner + 集成 owner | 枚举过窄 → 真实资产无法归类；过宽 → 语义失效 |
| `asset_bindings[].optional` | `[R]` L705 要求「哪些镜头/模型允许无参考图」需**显式声明**。仅靠「数组为空」无法区分「本镜确实不需要参考」与「忘了绑定」 | Handoff owner + 安全 owner | 不显式 → 漏绑与不需要不可区分 |
| `continuity.axis` | `[R]` L426 要求「左右轴线…显式声明」，但未给取值集合。`unknown` 与 `neutral` 的区分很关键 —— 「作者未声明」≠「声明为中立」 | 前端 owner + Handoff owner | 把 `unknown` 当 `neutral` → 轴线约束被静默放宽 |
| `validator.version`（建议必填） | `[R]` L699 要求「校验…必须显式版本化」，但当前仅 `validator_id` 必填 | Handoff owner | 版本不固定 → 同一 validator_id 在不同版本下语义不同，记录不可比 |
| `references[].data_type` | `[U]` CANVAS-CONTRACT §1.2 明确「边上不携带 `dataType`」，类型由两端节点 handle 决定。故若引用的是**边**，此处无类型可填 | 前端 owner | 误导 —— 让人以为边自带类型 |
| `workflow_template.params`（允许空对象） | `[U]` R4 的 workflow 由 adapter 依 units/content_map 生成，参数未必全部在创作态确定 | 集成 owner | 空对象被误读为「无参数」 |

### 4.2 未覆盖：`content_map` 与 bindings 的**合法生成方式**（`[R]` L704）

- **已覆盖**：`asset_bindings[].slot`（槽位名形态）、映射侧 `content_map` 对象与 `reference_bindings[].scope`（`unit`/`run` 区分 Run 级与单元级）。
- **未覆盖**：槽位集合**如何生成**、Run 级与单元级 bindings **如何分工**、无资产的槽位如何表达为「合法缺失」。
- **归属**：O2（GenerationUnit 与成本档）与 O3（资产绑定与 manifest）的 validator 职责 `[R]` L699。本契约**只做形态**，不越界规定生成算法。

### 4.3 未覆盖：模型能力与本机帧上限映射（`[R]` L706）

- **已覆盖**：`duration`/`fps`/`aspect` 的类型与取值约束。
- **未覆盖**：某模型/某机器能跑多少帧、画幅与帧数的组合是否被本机能力支持、**哪些镜头允许无参考图**的模型级声明（`[R]` L705 的模型侧部分）。
- **归属**：属模型能力矩阵与设备能力探测，不在交接契约内。

### 4.4 未覆盖：**技能版本**（`[R]` L707）

- `[R]` L707 要求交接「…上下文与**技能版本**」。
- **本文未覆盖**：ShotPackage 内没有携带 skill 版本的字段。
- **候选落点**：`context_manifest_hash` 所指代的 ContextManifest 内（若其覆盖技能版本），或 `references[].kind == "skill"` 的条目上增设版本字段。
- **裁决前建议**：**不要**在本文臆造字段；由 ContextManifest 的定义方（净室层）明确其是否已含技能版本，再决定是否在 ShotPackage 内冗余携带。

### 4.5 未覆盖：权利来源 / 出网许可 / 成本档 / 批准哈希（`[R]` L708）

| `[R]` L708 项 | 本文状态 |
|---|---|
| 权利来源 | ❌ 未覆盖 —— 属 **O0 来源与权利校验** `[R]` L699 的产物，不在 ShotPackage |
| 出网许可 | ❌ 未覆盖 —— 同上，属 O0 |
| 成本档 | ❌ 未覆盖 —— 属 **O2 GenerationUnit 与成本档** `[R]` L699 |
| 校验记录 | ✅ `validators` |
| 批准哈希 | ⚠️ 部分 —— `revision.plan_hash` 是 plan 哈希；**N3 批准对象本身的哈希未携带**（批准是证据域的事，`[R]` D2：证据态归 Django） |

---

## 5. 验收证据

### 5.1 校验命令与实测输出

```powershell
$root='C:\AI\Ai_Agent\AI自媒体赛道'
$py="$root\platform\.venv\Scripts\python.exe"
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
Push-Location $root
& $py docs\contract\_verify\validate_contract.py
Pop-Location
```

**实测输出（节选，完整 52 项全 PASS，EXIT=0）**：

```
========================================================================
P2-01 / P2-02 契约校验
schema 目录 : C:\AI\Ai_Agent\AI自媒体赛道\docs\contract\schemas
样例目录   : C:\AI\Ai_Agent\AI自媒体赛道\docs\contract\_verify\samples
========================================================================
[PASS] schema 自检合法: shot-package.schema.json
[PASS] schema 自检合法: shot-unit-map.schema.json
[PASS] ShotPackage 正例通过 schema 校验
[PASS] ShotPackage source_mode 包级/镜头级一致  -- 全部 3 镜一致
[PASS] 缺必填被拒: ShotPackage.schema  -- <root>: 'schema' is a required property
[PASS] 缺必填被拒: ShotPackage.shot_set_hash  -- <root>: 'shot_set_hash' is a required property
[PASS] 缺必填被拒: ShotPackage.source_mode  -- <root>: 'source_mode' is a required property
[PASS] 缺必填被拒: ShotPackage.source_project  -- <root>: 'source_project' is a required property
[PASS] 缺必填被拒: ShotPackage.shots  -- <root>: 'shots' is a required property
[PASS] 缺必填被拒: ShotPackage.validators  -- <root>: 'validators' is a required property
[PASS] 缺必填被拒: ShotPackage.context_manifest_hash  -- <root>: 'context_manifest_hash' is a required property
[PASS] 缺必填被拒: shots[0].shot_id  -- shots/0: 'shot_id' is a required property
[PASS] 缺必填被拒: shots[0].ordinal  -- shots/0: 'ordinal' is a required property
[PASS] 缺必填被拒: shots[0].duration  -- shots/0: 'duration' is a required property
[PASS] 缺必填被拒: shots[0].fps  -- shots/0: 'fps' is a required property
[PASS] 缺必填被拒: shots[0].aspect  -- shots/0: 'aspect' is a required property
[PASS] 缺必填被拒: shots[0].prompt_ir  -- shots/0: 'prompt_ir' is a required property
[PASS] 缺必填被拒: shots[0].seed  -- shots/0: 'seed' is a required property
[PASS] 缺必填被拒: shots[0].workflow_template  -- shots/0: 'workflow_template' is a required property
[PASS] 缺必填被拒: shots[0].source_mode  -- shots/0: 'source_mode' is a required property
[PASS] 非法 source_mode 被拒  -- source_mode: 'mixed' is not one of ['original', 'remake']
[PASS] 空 validators 被拒（fail-closed）  -- validators: [] should be non-empty
[PASS] validator.passed=false 被拒（fail-closed，schema+语义层）  --  / 语义层: validators[0](shotpackage.shape.v1).passed != true：校验未通过的包不得进入交接
[PASS] source_mode 包级/镜头级不一致被拒（跨字段不变量）  --  / 语义层: shots[shot-0001].source_mode(remake) != 包级 source_mode(original)
[PASS] seed 类型不符被拒  -- shots/0/seed: 'not-a-number' is not of type 'integer'
[PASS] shot_set_hash 格式不符被拒  -- shot_set_hash: 'NOT_A_HASH' does not match '^[0-9a-f]{64}$'
[PASS] 允许无参考图（asset_bindings=[] 通过）
[PASS] 允许无台词（dialogue=null 通过）
...
========================================================================
通过 52 项，失败 0 项
全部符合预期。
EXIT = 0
```

### 5.2 三条验收标准逐条对照

| 验收标准 | 结论 | 实测证据 |
|---|---|---|
| ① **Schema 可校验**（给出可运行命令与实测输出） | ✅ | 上方命令 + 完整输出；`jsonschema 4.26.0` / `Draft7Validator`；两个 schema 均通过 `Draft7Validator.check_schema()` 自检；正例通过 |
| ② **缺必填即拒绝**（给出缺字段被拒的实测用例） | ✅ | 包级 **7 个**必填逐个删除全部被拒；镜头级 **9 个**必填逐个删除全部被拒；另有 4 类负例（非法 `source_mode`、空 `validators`、`passed=false`、`source_mode` 跨层不一致、类型/格式不符） |
| ③ **含 `source_mode: original \| remake`** | ✅ | 包级 `source_mode` 与镜头级 `source_mode` **均为必填**，枚举 `["original","remake"]`；`mixed` 被拒；跨层不一致被拒 |

### 5.3 一个必须记录的过程事实

**首次运行校验器时，正例被判定为 FAIL —— 原因是我手写的样例哈希长度不是 64（63/65/66 位）。**
这正是「Schema 必须真能跑、不能只贴文本」的意义：若只贴 Schema 文本不跑，这个错误会一路带到下游。

处置：
1. 写了 `_verify/fix_sample_hashes.py`，用 `sha256("toonflow-p2-sample/<tag>")` 生成**确定性**占位值，保证可复现；
2. 该脚本自带 `verify()`，复验所有哈希字段为 64 位十六进制（实测 `BAD = 0`）；
3. 校验器新增 `check_semantic_layer()`，把 schema 表达不了的跨字段不变量独立测一遍。

> **顺带暴露的一个契约设计问题**：`validator.passed=false` 在 draft-07 里**无法**用 schema 表达拒绝。若只做 schema 校验，这会是一个**静默放行的 fail-closed 洞**。已由语义层补上（§1.4）。

---

## 6. 不做的事（明确的否定清单）

### 6.1 不虚构「每镜必须有参考图」

`[R]` L705 原文：「**哪些镜头/模型允许无参考图，不能虚构『每镜必须有图』的规则**」。
`[R]` §20.1 L903：「允许无参考图的模型/镜头在 schema 显式声明」。

本文做法：`asset_bindings` **允许空数组**，且**不设** `minItems ≥ 1`。实测：`asset_bindings=[]` 的样例**通过**校验。
「哪些模型允许无参考图」是**模型能力矩阵**的事（§4.3），不在本契约内断言。

### 6.2 不伪造 breakdown

`[R]` L699：「它不是跳过 R0–R3，也不是**伪造 breakdown**」。
本文的 `content_map` 出现在**映射契约**（SHOT-UNIT-MAP）中，由 **O2** 产出；ShotPackage **不含**任何声称「这是从参考片拆解出来的」的字段。`source_mode` 显式区分 `original` 与 `remake`，让「原创前置」与「复刻拆解」在数据上不可混淆。

### 6.3 不双写（D2）

`[R]` §20.1 L857：D2 = 创作态归 Toonflow，证据态归 Django；契约只做映射。
本文**不定义**任何平台侧模型；`revision.payload_hash` / `plan_hash` 与平台 `ExecutionAttempt` 的同名字段**口径对齐**（均为 64 位十六进制、max_length=64），但**由证据域写入**，创作域只提供只读快照。

---

## 7. 与平台侧字段的口径对齐

| ShotPackage 字段 | 平台对应 `[U]` `platform/core/models.py` | 对齐点 |
|---|---|---|
| `revision.payload_hash` | `ExecutionAttempt.payload_hash`（`max_length=64`） | 同名同长同为十六进制；**语义是「实际提交的负载」**，与 `[R]` L690「实际 payload 必须与批准对象一致」呼应 |
| `revision.plan_hash` | `ExecutionAttempt.plan_hash`（`max_length=64`） | 同上 |
| `source_project.film_project_id` | `Run`（证据域项目） | 桥接层**必须同时保留**两侧 id `[R]` L686 |
| `target_pipeline_version` | `Run.pipeline_version` / `pipeline_key` | 目标管线版本 |
| `settings_revision` | `ExecutionAttempt` 固化的 settings | `[R]` §14 行为闭环 3「入队时把 settings_revision 固化进 Attempt」 |
| `shot_map_revision`（见 SHOT-UNIT-MAP） | `Outbox.job_key` / `ExecutionAttempt.job_key` | 幂等与版本化口径，见 P2-02 §4 |

> **P2-05（幂等）需要 `shot_map_revision` 的位置**：回执侧携带 `shot_map_revision` 后，幂等键可由 `(job_key, shot_map_revision)` 组合，避免「映射变了导致同一 job 被误判为重复」或「映射没变却被当成新任务」。具体方案待 P2-04/P2-05 定义。

---

## 8. 未覆盖场景与风险

| # | 场景 | 影响 | 处置 |
|---|---|---|---|
| 1 | 帧上限/模型能力映射未做（§4.3） | 不合规的 duration×fps 可能流到 R4 才被拒 | O1 的 validator 应补；**契约层不越界断言** |
| 2 | 技能版本未携带（§4.4） | 交接后无法证明「用哪版技能创作」 | 待 ContextManifest 定义方裁决 |
| 3 | O0 的权利来源/出网许可未携带（§4.5） | ShotPackage 单独看**不能**证明权利合规 | 设计如此：O0 的产物在 O1 之前完成，权利校验不是 ShotPackage 的职责 |
| 4 | `shot_set_hash` 序列化口径未标准化 | 不同实现算出的哈希不同，交接对不上 | 本文明确定义口径（§3.1）但**未指定唯一实现**；P2-03/P2-04 需要统一实现 |
| 5 | `shot_id` 跨包稳定性靠约定 | 若创作方每次重排都换 id，回执链断裂 | 靠 `revision.revision` 递增 + `ordinal` 分离来约束；**建议平台侧在 O1 校验 id 稳定性** |
| 6 | 单镜重拍的 payload_hash 与批准对象一致性 | `[R]` L690 指出这是平台既有痛点 | 本文只携带哈希，**一致性校验属证据域** |

---

## 附录：文件清单

| 文件 | 用途 |
|---|---|
| `schemas/shot-package.schema.json` | ShotPackage JSON Schema（draft-07） |
| `schemas/shot-unit-map.schema.json` | Shot→Unit 映射 JSON Schema（P2-02） |
| `_verify/validate_contract.py` | 可运行校验器（正例 + 负例 + 语义层 + 修订不变性） |
| `_verify/fix_sample_hashes.py` | 样例哈希确定性生成 + 长度复验 |
| `_verify/samples/shot-package.valid.json` | ShotPackage 正例样例（3 镜） |
| `_verify/samples/shot-unit-map.valid.json` | 映射正例样例（1 聚合 unit + 1 直连 unit） |
