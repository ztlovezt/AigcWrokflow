# P3 派工冻结契约（P3-FREEZE）

> **性质**：**冻结契约** —— P3-02 / P3-03 / P3-04 / P3-05 四项任务实现时**必须遵守**的口径。
> **冻结日期**：2026-12-07（主控）
> **上游依据**：主计划 §4.4 任务表与 §4.4.2 派工口径；`docs/baseline/P3-EXECUTION-DISPATCH.md` §6 通用纪律；
> `docs/reference/YOKO-FEATURE-MAP.md`（功能总账）· `docs/contract/STAGES.md`（P3-01 九阶段定义）。
> **冲突处理**：本文与主计划冲突时**以主计划为准**；本文与已冻结的 `docs/contract/**` 冲突时**以更早冻结者为准**并回报。
>
> **为什么需要本文**：四项任务并行开工时，若各自定义「revision 怎么算」「stale 谁来判」「payload 从哪进」
> 「锚点覆盖到哪」，会出现**同一语义两套实现**——这正是 P2-06 之后必须避免的形态。
> 本文把**跨任务共享的部分**一次冻结，各任务只实现自己的部分。

---

## 0. 适用与不适用

| 项 | 内容 |
|---|---|
| **适用** | P3-02、P3-03、P3-04、P3-05 的**实现口径**与**接口边界**；P3-09 集成这些接口时的对接约定 |
| **不适用** | 具体代码实现（属各任务）；阶段定义与校验规则（属 `STAGES.md`，**本文不改**）；生产链与出片（属 P4/P5/P6） |
| **不豁免** | D2 不双写 · D9 完整必需链 · D10 人工批准 · D11 Preview/Final 分型 · fail-closed · 幂等 · 回执 · 批准与哈希分离 |

---

## 1. P3-02 · revision / stale 接口冻结

> **归属**：后端 Agent（阶段链）。**P3-04 的「切路线标脏」复用本文接口**，不得另造一套。

### 1.1 术语与既有基线

| 术语 | 定义 | 既有实现位置 |
|---|---|---|
| **创作锁（CreativeLock）** | 某 `(project_id, stage)` 的**唯一当前锁**；作用域见 `[P2-06]` | `platform/core/film_bridge/lock_service.py`、`db_locking.py`、`scope.py` + 迁移 `0008` |
| **expected revision / CAS** | 写操作须携带期望 revision，不匹配即拒绝（**不覆盖先提交者**） | 同上（`[P2-06]` 已验收：20 并发 → 当前锁 1、其余 19×409） |
| **Artifact revision** | 不可变产物版本；`restore` 生成**新头**并让旧行 `supersedes` 指向源行 | `platform/core/film_bridge/`（`[P2-06]` restore 链） |
| **stage 状态** | 九阶段之一；`S06` 的 `counts_as_lock = false` | `config/film/stages/*.json`（P3-01） |

### 1.2 冻结的判定口径

| # | 冻结项 | 口径 |
|---|---|---|
| **F2-1** | **stale 的唯一触发源** | 上游阶段产物被**新 revision 取代**时，其**下游阶段**的既有产物标记为 `stale`。**只有这一条触发源**；不得由「时间过了」「人工点了一下」等其它理由产生 stale |
| **F2-2** | **stale 的传播方向** | **严格向下游**，沿 `STAGE_ORDER`（S01→…→S09）传播；**不向上游、不横向**。S06 的 `counts_as_lock=false` ⇒ **S06 的 stale 不传播给 S07/S08/S09**（它本就不锁稿、不被消费） |
| **F2-3** | **stale 的粒度** | 按 `(project_id, stage, artifact_revision)` 标记；**不整链清空**，未受影响的阶段保持原状 |
| **F2-4** | **restore（切回历史版本）** | 生成**新的 head revision**；旧 Artifact **不被覆盖、不被删除**；`supersedes` 链指向源行；**切回不改历史** |
| **F2-5** | **旧产物不覆盖** | 任何写路径都**不得**修改已存在的 Artifact 内容；「改稿」= 新增 revision |
| **F2-6** | **批准与哈希分离** | 锁稿/采用（批准）不产生内容哈希，内容哈希不表达批准；二者**不合并为一个字段** |
| **F2-7** | **S06 特殊规则** | S06 是**只出报告**阶段：其产物**永不**成为上游约束、**不计入锁稿**、**不参与** stale 传播的锁定链 |

### 1.3 冻结的可观测字段

stale 必须**可被页面读到**，且页面**只读投影**本项目事实（禁止前端自行推算完成态 —— 主计划 §4.4 依赖风险表）。

| 字段 | 含义 | 取值 |
|---|---|---|
| `stage` | 被标记的阶段 | S01…S09 |
| `stale` | 是否失效 | `true` / `false` |
| `stale_reason` | 失效来源 | `upstream_revised`（上游改稿）／`route_changed`（P3-04 切路线）／`import_replaced`（P3-05 导入替换） |
| `stale_from_revision` | 由哪个 revision 触发 | 上游阶段的新 head revision 号 |
| `blocking` | 是否阻断下游消费 | `true` 时下游**不得消费**该阶段产物 |

### 1.4 与 P3-03 / P3-04 / P3-05 / P3-09 的接口关系

| 谁 | 用本文的什么 |
|---|---|
| **P3-03** | 档位切换**不得**绕过锁稿：切档**不默认继承锁稿**、跨阶段产物只进沙箱草稿；沙箱草稿**不产生** stale 传播 |
| **P3-04** | 切路线 ⇒ `stale_reason = route_changed`，按 **F2-2** 向下游传播；**复用同一接口**，不新建路线专用状态 |
| **P3-05** | 导入替换 ⇒ `stale_reason = import_replaced`；`BYPASSED_IMPORT` 阶段**不参与** stale 传播链 |
| **P3-09** | 页面**读** `stale` / `blocking` / `stale_reason` 字段渲染「待办 / 失效」状态；**不推算** |

### 1.5 P3-02 的验收必测项（对应主计划 §4.4）

1. S05 改稿后，旧 S06 产物被标 `stale`（`stale_reason = upstream_revised`）；
2. 旧 Artifact 内容**逐字节未变**（不覆盖）；
3. `restore` 生成新 head revision，历史行仍在（不删历史）；
4. S06 `counts_as_lock=false` ⇒ 不锁稿、不传播；
5. CAS 语义沿用 `[P2-06]`：并发只有 1 个成功，其余 **409**，**不覆盖先提交者**；
6. **负向**：伪造 revision、错 revision、缺依赖清单各自被拒，且**无半截产物**。

---

## 2. P3-03 · 待确认差异冻结

> **归属**：参考复刻内容 owner。**处置原则**：**未确认项不得实现为既定行为** —— 只做骨架、开关与用例，行为留待证据/签字。

### 2.1 BC-003 的差异逐条定性

> **定性依据优先级（2026-12-07 取证后确立）**：
> `yokoSkills/ai-film-router/references/cooperationModes.md` 开头明写
> 「以 APP 本轮 `cooperationMode` 或作者最新明确选择为准……**旧资料中"确认后才进入下一步""先给菜单并停止"等表述按以下方式执行**，
> 不能成为讨论、试写或返回的硬门禁」。
> 故**安装版实测口径优先于手册 `[M]`**；两者不一致处**登记为证据冲突**（§5 `E-CONFLICT-01`），**不静默改判**。

| # | 差异点 | 定性 | 是否需负责人签字 | 未确认时的实现约束 |
|---|---|---|---|---|
| **D-03-1** | 新手档：必要澄清**仍发生**，直接给完整首版 | **授权复刻**（安装版一致） | 否 | 已实现 |
| **D-03-2** | 进阶档：**只询问真正阻塞的问题**，先给可用内容 | **授权复刻**（安装版口径）；**与手册 `[M]`「列 A/B/C 方案并给利弊由用户选」存在证据冲突** → 见 `E-CONFLICT-01` | 否（冲突项按 §2.3 处置） | 已实现，按安装版 |
| **D-03-3** | 高手档：用户掌镜，跨阶段只产 **SandboxDraft** | **授权复刻**（安装版：允许自由切换、先试后定、随时返回，**不锁阶段**） | 否 | 已实现 |
| **D-03-4** | **切档不丢稿**：切档本身**不改写确认稿** | **授权复刻**（安装版实测确认） | 否 | 已实现 |
| **D-03-5** | **切档与锁稿的耦合边界**：切换**不重问**已保存的路线与档位；「高手不锁阶段」；**自由模式不走九阶段门禁**，但**原项目文件和确认稿保留** | **参考侧行为已取证**；「三档改变合作深度，**不改变九阶段的职责**」为参考侧明示 | 否（行为已有依据） | 已实现 |
| **D-03-5b** | 本项目**新增**：切档**不得默认继承锁稿**、跨阶段产物只进沙箱草稿 | **本项目新增边界** | ~~是~~ → **2026-12-07 负责人已签字** | **已实现**（`cross_stage_goes_sandbox=True`，既定行为） |
| **D-03-6** | 自由模式：直接聊天、不走九阶段门禁；可挂载已选分支正文 | **授权复刻**（安装版实测） | 否 | 已实现 |
| **D-03-7** | 自由模式上传：**含可执行代码或疑似密钥的上传包会隔离，不能直接运行** | **授权复刻**（安装版实测已有该行为）—— **不再需要单独签字** | 否 | 已实现；本项目仍按 P5-04 的更严口径验收 |
| **D-03-8** | 自由模式与九阶段的锁稿**是否互继承** | **授权复刻（不互继承）**：安装版「不走九阶段门禁和自动推进」+「原项目文件和确认稿保留」 | 否 | 已实现；总账 `U5` 相应收敛 |
| **D-03-9** | 可见提问/选项的具体形态 | **2026-12-07 已运行时取证定稿**：取自 `yokoSkills/ai-film-router/references/screenplay-intake.md` 与 `stage-entry-and-paths.md` 的公开行为口径（`QUESTION_COPY`） | — | 已实现 |
| **D-03-10** | 自由模式上传**失败表现** | **2026-12-07 已运行时取证定稿**：取自用户手册「自由模式和工作流」节（`FAILURE_COPY`） | — | 已实现 |
| **D-03-11** | 「本步需求」保存语义：**仅填文本框但未保存，不算已交给模型**；保存需求 ≠ 模型已写完 ≠ 作者已确认 | **授权复刻**（手册 + 安装版一致） | 否 | 已实现；直接支撑 P3-04「未保存的约束不生效」 |

### 2.2 冻结的实现纪律

| # | 纪律 |
|---|---|
| **F3-1** | 差异表中标「**是**（需负责人签字）」的行，**只实现结构、不冻结行为**；不得在代码或文档中写成既定规则 |
| **F3-2** | 标「**待确认**」的行，实现时**必须留可替换点**（配置项 / 策略对象 / 文案槽位），并**显式标注**该处默认值未经确认 |
| **F3-3** | **不得猜参考侧文案**：可见文案一律留空槽 + 取证占位，取证后由**新记录**回填（不改历史记录） |
| **F3-4** | 档位切换**必须**调用 §1 的锁稿接口，**不得**在 collab 模块内另建一套锁/解锁 |
| **F3-5** | 每条差异在交付时须给出**对应行号 + 处置 + 证据/待确认标记**；**未确认 ≠ 已适配** |
| **F3-6** | **证据冲突**（安装版 vs 手册）按 §5 的登记格式记为 `E-CONFLICT-*`，**按安装版实现**并**保留手册口径**，冲突不消解、只登记；由 P5-10 对照阶段统一裁决 |

### 2.3 P3-03 的取证前置（解除 R1 对 P3-03 的阻塞）

**2026-12-07 已解除大部分阻塞**：安装版只读取证已完成，档位的**键名、标签、描述、guidance 全文、存储位置**均已取得（§5 `E-Y4-01`～`E-Y4-04`），
自由模式的**隔离行为与不丢稿**已取得（`E-Y5-01`、`E-Y5-02`）。

**剩余阻塞（仅限文案级）**：`D-03-9` 的**具体提问文案**与 `D-03-10` 的**失败文案**仍需运行时取证。
故 P3-03 的**状态机、档位规则、锁稿边界、隔离行为**可立即实现并冻结；
**文案槽位**保持可替换，不得以推测填充。

---

## 3. P3-04 · 真实 payload 入口冻结

> **归属**：参考复刻内容 owner（约束侧）+ Provider owner（序列化侧）。

### 3.0 F4-8 出口确认（2026-12-07，负责人授权验证）

> **结论**：创作链的 provider 适配在 Toonflow fork 侧（`packages/providers` 只有类型/报价工具，
> **无 LLM 文本出口**）；平台侧的**已注册单文本通道适配器出口** =
> **`core.storyboard_llm._post_chat`**（OpenAI 兼容 `/chat/completions`，`[P2-05]` 已验收出站路径）。
> **P3-06 端到端经此出口做真实出网**；平台侧**不自建**重复适配器，**复用**既有已验收出口。

### 3.1 唯一入口

| # | 冻结项 | 口径 |
|---|---|---|
| **F4-1** | **真实 payload 的唯一入口** | 阶段约束（`本步需求`）进入 provider 请求**只能**经 `ContextManifest` 装配路径；**禁止**另建旁路直接拼进请求体 |
| **F4-2** | **留 hash 的位置** | 约束进入 Manifest 后，**对最终 provider payload** 计算 hash 并随请求留痕（内容寻址）；**不是**对约束片段单独留 hash |
| **F4-3** | **重放一致性** | 用同一 Manifest + 同一 `revision` 重放，应得**同一 payload hash**；hash 变了即说明装配不确定 → **阻断** |
| **F4-4** | **不切付费** | 通道选择**不得**因限流/超时自动切换到付费通道；缺通道时**显式失败**并提示用户，不静默降级 |
| **F4-5** | **不自动切档** | 约束变更**不得**隐式改变档位；档位由用户显式切换（P3-03） |
| **F4-6** | **切路线 ⇒ 标脏** | 切路线按 §1 的**同一接口**传播 `stale_reason = route_changed`；**不新建**路线专用状态 |

### 3.2 「真实 payload」的判定（防止用自造 JSON 冒充）

| # | 判定项 | 要求 |
|---|---|---|
| **F4-7** | **真实序列化入口** | payload 必须由**已注册的 provider 适配器**实际序列化产生；**自造 JSON 字符串不算** |
| **F4-8** | **通道必须真实** | 至少一个文本通道**真实连通**；若全部不可用，只能走**显式失败**路径，**不得**用 mock 通道产生「已验证」结论 |
| **F4-9** | **证据形态** | 交付须含：payload **hash**、**序列化后请求体**（可脱敏）、**请求/响应留痕**、**重放两次 hash 相同**的证据 |
| **F4-10** | **canary 前置** | payload 留痕前先过 `[P2-03]` 的 canary 口径（**不只查 included 哈希列表** —— P2-03 场景 5 反证） |

### 3.3 P3-04 的验收必测项

1. 约束**进入真实 payload** 且**留 hash**（F4-1/F4-2）；
2. **重放两次 hash 相同**（F4-3）；
3. 切路线 ⇒ 下游按 §1 标脏，且 `stale_reason = route_changed`（F4-6）；
4. **负向**：未保存的约束不生效；缺通道显式失败**不静默降级**、**不切付费**（F4-4）；
5. payload 经 **canary** 检查，泄漏即阻断（**在真实序列化请求与工具响应中查**，非 included 列表）。

---

## 4. P3-05 · 锚点边界冻结

> **归属**：后端 Agent（阶段链）。

### 4.1 覆盖的三类输入

| # | 输入 | 锚点要求 |
|---|---|---|
| **F5-1** | **已有剧本** | 保留**原文 byte 与 hash**（`content_hash`）；登记来源、版本、映射 |
| **F5-2** | **已有资产** | 保留**来源与批准锚点**；登记来源、版本、映射、批准 |
| **F5-3** | **T1 brief** | **有版本**（`brief_version`）；保留原文 hash、来源、映射 |

### 4.2 边界：**不**覆盖的内容（防止越界抢做 P4）

| # | 不覆盖项 | 归属 |
|---|---|---|
| **F5-4** | 资产身份/版本/选用模型（`AssetIdentity` / `AssetRevision` / `AssetSelection`） | **P4-01** |
| **F5-5** | 首图自动候选 + AssetManifest 人工锁（D10）与资产库页面 | **P4-02 / P4-08** |
| **F5-6** | T1 brief → T6、T1/已有拆解 → T5 remake 的**双入口接线** | **P4-09** |
| **F5-7** | 资产**实际入库**与批次生成 | P4 |

> P3-05 只做**锚点、映射、批准与登记**；**不**实现资产版本库，**不**实现资产库页面。

### 4.3 `BYPASSED_IMPORT` 的适用范围

| # | 阶段 | 处置 | 约束 |
|---|---|---|---|
| **F5-8** | **S01 / S02 / S04** | 已有剧本 / 已有资产起步时标 `BYPASSED_IMPORT`（跳过 AI 出稿，直接进入已有内容） | 必须是**真实跳过**，不是「出稿后覆盖」 |
| **F5-9** | **S05** | **不得**因导入而跳过：正式剧本仍需走阶段校验与锁稿 | —— |
| **F5-10** | **S08** | **不得**因导入而跳过 | 主计划 §4.4 P3-05 验收标准原文：「S08 不跳过」 |
| **F5-11** | **S06 / S09** | 不在 `BYPASSED_IMPORT` 范围 | —— |

### 4.4 冻结的禁止项

| # | 禁止 | 理由 |
|---|---|---|
| **F5-12** | **不伪造绿勾** | 导入不等于用户采用；锁稿状态只能由**真实用户确认**产生（BC-001 §禁止、D10） |
| **F5-13** | **不改原文字节** | 导入的原剧本**只读**；任何修订都走正常阶段链产生新 revision |
| **F5-14** | **不静默跳过** | `BYPASSED_IMPORT` 必须**留记录**（理由 + 来源 + 批准），并可查（与 S03/S06 的 `SKIPPED` 记录同构） |
| **F5-15** | **不在 T1 侧另建采集** | 复刻功能**不得**在 T1 侧另建一套采集链路（总账 §3.2 责任唯一性） |

### 4.5 P3-05 的验收必测项

1. 原剧本 **byte / hash 前后完全一致**（真实样本，非字段存在性检查）；
2. S01 / S02 / S04 标 `BYPASSED_IMPORT` 且**留可查记录**；
3. **S05 不跳过**、**S08 不跳过**；
4. T1 brief **有版本**，且有 hash；
5. **负向**：篡改导入内容被拒；缺来源/缺映射/缺批准各自被拒，**无半截锚点**。

---

## 5. R1 · 安装版取证的登记格式（附）

> **授权依据**：负责人 2026-12-06 确认（实现者可读取/挂载/复制/索引安装目录，可用 REA / craft-anything）。
> **纪律**：**大证据只登记路径、版本与摘要**，不整体嵌入文档；**不得用常识或推测填平缺口**。

### 5.1 取证登记字段（每条一行）

| 字段 | 说明 |
|---|---|
| `evidence_id` | 稳定 ID（如 `E-Y4-01`） |
| `feature_id` | 对应 Y 编号或 U 编号（**不新编号**） |
| `install_path` | 安装目录内的**相对路径**（不写绝对路径，跨机不可复现） |
| `version` | 取证对象的版本/构建号 |
| `summary` | **行为摘要**（≤ 200 字），只写**观察到**的行为 |
| `observation_method` | `read` / `runtime` / `screenshot` / `rea` / `craft-anything` |
| `captured_at` | 观测时间戳 |
| `confidence` | `observed`（直接观察）／`documented`（官方文档）／`inferred`（**推断，须显式标注，不得当证据**） |

### 5.2 边界

| # | 边界 |
|---|---|
| **F1-1** | `confidence = inferred` 的条目**不得**用于「已复刻/已适配」结论，只能标「待确认」 |
| **F1-2** | 取证**只用于**登记参考侧行为；**不**改变「授权复刻不豁免登记、第三方许可、安全与证据闸」 |
| **F1-3** | 取证结果**不自动关闭**总账 `U1`–`U15`；每个缺口须**逐项**判定为「已补齐 / 部分补齐 / 仍缺」并留理由 |
| **F1-4** | **不复制**专有正文、参数或肖像到项目文档；只登记路径与摘要 |

### 5.3 与「已复刻」结论的关系

> **取证 ≠ 验收**。取证只证明「参考侧**是**这样表现的」；
> 「本项目**复刻**了它」需要**本项目侧**的实现 + 实测证据（用例 + 机器结果）。
> 两者分别留痕，**不得互相替代**。

### 5.4 取证登记表（2026-12-07 已执行 · R1 处置）

> **取证对象**：洋子安装版 `local.aiStudio.yoko/stable/`（版本 **0.1.48**，负责人 2026-12-06 授权范围内）。
> **方式**：只读文件 + 关键词定位（`read`）；**未**使用 REA / craft-anything 的运行时观测（文案级证据仍缺）。
> **纪律**：只登记**路径、版本与行为摘要**；**不复制**专有正文全文；**不**写入任何肖像或色卡参数。
> **相对路径基准**：`app/Resources/app/`（下表 `install_path` 即相对该目录）。

#### 5.4.1 Y4 / Y5 合作档位与工作模式

| `evidence_id` | `feature_id` | `install_path` | `summary` | `observation_method` | `confidence` |
|---|---|---|---|---|---|
| **E-Y4-01** | Y4 | `views/mainview/assets/documentFormats-BFBYS4VP.js` | 三档**键名与标签**：`beginner` / `新手 · 快速出片`（描述：八步制作，采用剧本后直接进入图像资产，已确认稿可返回修改）；`advanced` / `进阶 · 一起打磨`（可跳步试写；确认稿保护，明确修改就解锁，新稿另存）；`expert` / `高手 · 自由掌镜`（自由切换与试写，不锁阶段；旧稿保留，采用新版才更新依据） | read | **observed** |
| **E-Y4-02** | Y4 | 同上（三档 `guidance` 字段全文） | 行为规则：新手=给一个推荐做法和下一步、少问关键问题、**不堆多套菜单**、05 采用后直接进入 07 图像资产不引导到 06、缺材料**只问真正阻塞当前目标的一项**；进阶=确认后同样保护已采用稿、按当前目标组织、允许先写后定/跨阶段试写/返回、**不要求按 01–09 顺序或先确认全部前序**、**不默认先列选项再停下来等选择**；高手=允许自由切换/先试后定/随时返回、**不锁阶段**、仍保留旧稿修改另存、采用新版才更新正式依据、**不把假设伪装为已确认事实** | read | **observed** |
| **E-Y4-03** | Y4 | `views/mainview/assets/yokoMemberLogin-DqrFrSrY.js` | 档位**存储位置**：`state.settings.mode`，取值 `beginner`（默认）/ `advanced` / `expert`；侧栏显示 `新手 · 快速出片` 等标签 | read | **observed** |
| **E-Y4-04** | Y4 | `yokoSkills/ai-film-router/references/cooperationModes.md` | **合作方式权威规则**：以本轮 `cooperationMode` 或作者最新明确选择为准，**不重问已保存的路线和档位**；旧资料中「确认后才进入下一步」「先给菜单并停止」等表述**不能成为讨论、试写或返回的硬门禁**；三档确认后均保护已采用版本，改稿另存草稿、**只返回查看不自动解锁**、**三个档位都不能替作者采用新版**、采用新版本后才标记**真实受影响**的下游复核、**高手不锁阶段** | read | **observed** |
| **E-Y4-05** | Y4 | `views/mainview/yokoHandbook.html`（章节「04 新手进阶高手怎么选」） | 用户可见口径：新手少问关键问题、先给完整专业可核对的首版，**不等于省略角色因果/质量守卫/降低模型思考强度**，已有作者路线不因选择新手被覆盖；进阶**展示关键选项、理由和取舍**；高手保留已确定导演方案与作者改法、开放更细分支与自定义拍法；**三档改变合作深度，不改变九阶段的职责**，不等同于某家模型的推理档位；**切档本身不改写确认稿**，改设置需等任务结束或主动停止并核对已生成成果 | read | **observed** |
| **E-Y5-01** | Y5 | `views/mainview/yokoHandbook.html`（章节「自由模式和工作流」） | 自由模式：**直接聊天，不走九阶段门禁和自动推进**；可在 71 项分支中勾选当前需要的方法，或「上传 Skill」导入自己的 `SKILL.md` 或单工作流 ZIP；**勾选后自动保存、直接回对话使用**；**只挂载已选正文，原项目文件和确认稿保留**；**含可执行代码或疑似密钥的上传包会隔离，不能直接运行** | read | **observed** |
| **E-Y5-02** | Y5 | `views/mainview/assets/yokoMemberLogin-DqrFrSrY.js` + `views/mainview/web-preview/local-data.js` | 工作模式**内部键**为 `workflow.mode`：`free` / `guided`（另有 `quick` 归入引导流程）；标签 `自由模式 · 自己的工作流` / `九阶段 · 引导创作` | read | **observed** |

#### 5.4.2 Y1 / Y3 / Y7 / Y11 / Y18 —— 支撑 P3-02 / P3-04 / P3-05 的口径

| `evidence_id` | `feature_id` | `install_path` | `summary` | `observation_method` | `confidence` |
|---|---|---|---|---|---|
| **E-Y3-01** | Y3 | `views/mainview/yokoHandbook.html`（章节「05 把故事方向交给创作对话」） | 改稿语义：点「修改本阶段」或说「修改这里」「修改第03步」⇒ 开启该阶段修改，**旧稿保留，新稿另存**，满意后再采用；**高手可自由试写和切换，正式采用仍由作者决定**；已明确跳过的 03 或 06 **折叠保留**，不为填菜单硬造内容；**已经选过的路线、档位和知识库方式不应重复询问** | read | **observed** |
| **E-Y3-02** | Y3 | `yokoSkills/ai-film-router/references/project-rules/artifact-registry.md` | 恢复语义：同一阶段恢复时读取「当前草稿 ＋ 最新已确认」；正式制作默认读取**最新已确认版**；进阶/高手或作者明确要求试写时可读取上游草稿与片段，**须列明未确认状态、不虚构有效依赖**、不因仅为草稿而阻断讨论；**新草稿在确认后才升级为「最新已确认」** | read | **observed** |
| **E-Y7-01** | Y7 | `views/mainview/assets/documentFormats-BFBYS4VP.js` | 存在 `workflow.revisionRoute`（含 `stages[]` 与 `resumeStage`）与 `workflow.completed[stage].sha256` ⇒ 参考侧以**路线 + 每阶段完成 sha256** 记录推进状态 | read | **observed** |
| **E-Y11-01** | Y11 | `views/mainview/assets/documentFormats-BFBYS4VP.js` | 候选选择结构：`candidates[]` + `currentCandidateId`（**人工选定**）+ `preferredCandidateId`（**自动首选**，`quick` 模式下生效）+ `linkedSlotIds` / `manualSlotId` / `suggestedSlotId` + `sourceSha256`（与剧本 hash 绑定）⇒ 参考侧对「自动首选」与「人工选定」**分字段存**，是 D10 口径的参考实现结构 | read | **observed** |
| **E-Y18-01** | Y18 | `views/mainview/assets/documentFormats-BFBYS4VP.js` | 导入锚点：`localProjectScan.selectedScript.sourceSha256` ⇒ 导入剧本以 **sha256** 作为锚点字段 | read | **observed** |
| **E-Y18-02** | Y18 | `views/mainview/yokoHandbook.html`（章节「连接本地知识库」） | 导入行为：点「添加剧本」或把 MD 放入所选目录后点「更新索引」；**原文保持可见**；表格用相对路径、换电脑后选择实际下载文件夹；**加速索引不把整库原文再复制一遍，空占位文件不会当成正文**，不要把整库压成一个 MD | read | **observed** |
| **E-Y6-01** | Y1 | `views/mainview/assets/documentFormats-BFBYS4VP.js` | 阶段跳转口径：非 `quick` 模式下 **05 之后直接进入 07 图像资产**（不引导到 06 压力测试）；`workflow.skippedStages` 记录已跳过阶段 | read | **observed** |

#### 5.4.3 证据冲突登记（**不消解，只登记**）

| `evidence_id` | 冲突内容 | 处置 |
|---|---|---|
| **E-CONFLICT-01** | **进阶档的选项行为**：手册 `[M]` 与用户手册（`E-Y4-05`）称「进阶**会展示关键选项**、理由和取舍」；安装版权威规则（`E-Y4-02`/`E-Y4-04`）称「**不默认先列选项再停下来等选择**」，且明示旧资料的「先给菜单并停止」**不能成为硬门禁** | **按安装版实现**（`F3-6`）；手册口径**保留**在案；冲突由 **P5-10 对照阶段**统一裁决。本项目取「**阻塞时才问一项，非阻塞直接给可用内容**」 |

#### 5.4.4 本轮取证的**未取得**项（**不得推测**）

| # | 未取得项 | 影响 | 后续 |
|---|---|---|---|
| 1 | **提问/选项的具体文案**（问句文本、选项数量与呈现位置） | D-03-9 仍为「部分解冻」 | 需**运行时**取证（REA / craft-anything 或实机操作），本轮只做只读文件取证 |
| 2 | **自由模式上传失败的错误文案** | D-03-10 仍「待确认」 | 同上 |
| 3 | **多标签页同时确认同一阶段**的可见行为 | 总账 `U12` 未闭合 | 运行时取证 |
| 4 | **71 项技能在参考侧的生效实测**、**生成节点链路实测** | 总账 `U13`/`U14` 未闭合 | 属 P5-01 / P4-03 范围 |
| 5 | **色卡逐条清单与参数**、**导演肖像对应关系** | 总账 `U1` 未闭合 | 按 `U1-R6` 处置；**不承诺数量** |

> **本轮未使用** REA / craft-anything 的运行时观测；上文 5.4.1–5.4.3 全部为**只读文件取证**，
> `confidence` 均为 `observed`（直接观察到的文件内容），**无 `inferred` 条目**。

---

## 6. 冻结变更

| 日期 | 变更 | 主责 |
|---|---|---|
| 2026-12-07 | **首次冻结**（R1/R2/R3/R6 评审结论）：§1 P3-02 revision/stale 接口 · §2 P3-03 待确认差异（10 条）· §3 P3-04 真实 payload 入口 · §4 P3-05 锚点边界 · §5 R1 取证登记格式 | 主控（参考复刻内容 owner / 后端 Agent / Provider owner 口径） |
| 2026-12-07 | **口径更正（§1 F2-7）** —— 实现阶段发现：F2-7 原文「S06 的 stale 不传播给 S07/S08/S09」与 **P3-01 已定稿**的 `S05.invalidation.stale_on_change = ["S06","S07","S08","S09"]` **不一致**。**裁定：以 P3-01 定稿为准** —— S05 改稿时 S07/S08/S09 **仍全标**；F2-7 的正确含义是「**S06 不计入锁稿**（`counts_as_lock=false`）、其产物不被下游**消费**」，**不是**「S06 改稿不向下游传播」。实现落点：`revisions.propagate_stale()` 的范围**直接取** `stages.invalidation_plan(stage)["stale"]`，**不另造规则** | 主控（口径裁定）；实现者：主控 |
| 2026-12-07 | **实现登记** —— §1–§4 已在平台侧实现并实测通过：`platform/core/film_bridge/revisions.py`（P3-02）/ `collab.py`（P3-03）/ `constraints.py`（P3-04）/ `import_anchor.py`（P3-05）；用例 `platform/core/film_bridge/tests/test_fb_p3_chain.py` **30 passed**；机器结果 `output/verification/2026-12-07_p3chain_results.json`；交付报告 `docs/baseline/P3-02-04-05-implementation.md`。**零新增模型、零新增迁移**，**P2-06 已验收语义逐字未改** | 主控 |
| 2026-12-07 | **四项决定落地（负责人 2026-12-07 确认）** —— ① **目录命名**：主计划 P3-09 路径改为 `toonflow/apps/web/src/features/originalWorkbench/`（小驼峰，遵上游 `AGENTS.md`）；② **F4-8 出口确认**：平台侧单文本通道适配器出口 = `core.storyboard_llm._post_chat`（`[P2-05]` 已验收出站），不自建重复适配；③ **D-03-9/D-03-10 已运行时取证定稿**：`QUESTION_COPY` / `FAILURE_COPY` 取自 `screenplay-intake.md` / `stage-entry-and-paths.md` / 用户手册，落 `collab.py`；④ **D-03-5b 已签字**：`cross_stage_goes_sandbox=True` 为既定行为。**P3-09 纵切落地**：`platform/core/film_bridge/workbench_api.py`（只读 bridge API，2 端点挂 `core/urls.py`）+ `toonflow/apps/web/src/features/originalWorkbench/index.vue` + 路由 `/original-workbench`；用例 **35 passed**；fork 前端 `typecheck`（除既有 `.hutch/` 缺口）与 `build` **均通过** | 主控 |
| 2026-12-08 | **① 代理路由打通 + ② 项目登记回传（负责人 2026-12-08 两项指示落地）** —— ① fork server 代理：`toonflow/apps/server/src/utils/filmBridge/index.ts`（`fetchFilmBridge`/`postFilmBridge`，fail-closed 保留平台 `reason_code`）+ `routes/filmBridge/workbench/{overview,collab}.ts` + `routes/filmBridge/projects/register.ts`；`bun run routes` 重新生成 `router.ts`（3 路由）；页面改调 `/api/filmBridge/workbench/overview`（经 vite 代理到 fork 3000，不再直连 platform 8000）。**端到端实测**：缺 `project_id` ⇒ 400 fail-closed 传播；带 id ⇒ 200 九阶段链。② **platform 侧登记后回传**：新模型 `ProjectRegistry`（`workspace_key` unique ⇒ `project_id` 确定性派生 `proj-<sha256[:12]>`，幂等）+ 迁移 `0010` + `platform/core/film_bridge/projects.py`（`normalize_workspace_key`/`derive_project_id`/`register_project`）+ `projects_api.py`（POST register / GET lookup，fail-closed 400 `workspace_key_missing`）；fork 侧 `projects/register` 代理。**用例 20 passed**（`test_fb_p3_projects.py`）；Django 全量 **833 tests OK (skipped=2)**；前端 `originalWorkbench` 改为「登记并加载」（登记→回传 id→读总览闭环）。⚠️ 事故留痕：`platform/core/models.py` 曾被误覆盖，已凭「10 个迁移重放 + 生产库反查 + `MULTITENANT-BOUNDARY.md` §3.1 字段盘点」三条独立证据恢复，`makemigrations --check` 无漂移，证据存 `output/verification/2026-12-08_models_recovery_*.txt` | 主控 |
| 2026-12-08 | **P3-06 端到端 + P3-07 隔离验收 + P3-09 写交互落地** —— **P3-06**：新增 `platform/core/film_bridge/generation.py`（九阶段生成引擎；真实出网经 `storyboard_llm._post_chat`，**不 mock**）；**真实跑通 S01→S09 全链**（11 次真实出网 / 144.2 s / 9 镜 ShotPackage 通过 `shot-package.schema.json`），证据 `output/verification/2026-12-08_p3_06_e2e.json`。**P3-07**：新增 `platform/core/film_bridge/tests/test_fb_p3_isolation.py`（7 条，四类隔离源；canary 在**真实序列化 provider 请求**上检出，含反向对照）；**过程中修出 3 个真实隔离缺陷**：① `collect_locked_context` 只按 stage 匹配、未校验 `project_id` ⇒ 跨项目产物被误归类；② 只按 `project_id` 判 ⇒ **同项目其他 Run** 的产物被误当本 Run 草稿；③ excluded **未按 entry_id 去重** ⇒ 违反 **C6**；并补 **C5** 保护（已锁上游产物不得同时进 excluded）。**P3-09**：新增 `platform/core/film_bridge/generation_api.py`（`POST workbench/generate` 出稿 / `POST workbench/adopt` 采用锁稿）+ `platform/core/test_p3_09_write_api.py`（14 条）；fork 侧新增 `routes/filmBridge/workbench/generate.ts` / `adopt.ts`，`apps/web/src/features/originalWorkbench/index.vue` 增加出稿/采用按钮与状态可见性。| 主 |
| 2026-12-08 | **B0 + B1 落地（下一阶段第一批）** —— 新增 `platform/core/film_bridge/workbench_write_api.py`（六个写面）、`assets.py`（资产库三模型 + D10 人工锁）、`image_provider.py`（本机 ComfyUI 真实出图）、`assets_api.py`；迁移 `0011_p4_01_asset_library`；fork 新增 11 条代理路由（workbench 6 + assets 5）；前端新增 `originalWorkbench/assetLibrary.vue`。**口径更正（D10 细化）**：manifest 的条目集 = **已选用版本**（下游消费集），**未选用的 pending 候选不阻断锁定** —— 否则「锁后再生图只增候选」不成立。**Q2/Q4 决策落地**：S07 manifest 未锁 ⇒ S08/S09 禁止出稿；ComfyUI 本地优先、**不自动切付费**。证据：`output/verification/2026-12-08_b0_b1_{django,pytest}.txt`、`2026-12-08_b0_b1_e2e.txt`（HTTP 34/34）、`2026-12-08_b0_b1_browser.json`（浏览器 20/20）+ 截图目录 | 主 |

> **改本文须回报并留痕**：冻结后任何口径变更须在 §6 追加记录，**不得就地改写**历史条目。
