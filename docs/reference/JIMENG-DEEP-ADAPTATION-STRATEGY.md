# 即梦核心思想深度适配拓展方案（九阶段工作流 · 平台 Agent · 平台画布 · 专业生成 Skills）

| 项 | 内容 |
|---|---|
| **文档日期** | 2026-12-24 |
| **基准文档** | `docs/reference/JIMENG-CLI-REPLICATION-PLAN.md`（下称《解析与复刻方案》），以 **§5.2 能力适配映射表** 为基准点做深度拓展 |
| **指定吸收的六组核心思想** | ① 画布 CLI：**Agent 优化、创作 Skill、常用创作能力、进阶创作**；② 短剧 CLI：**亮点能力、开启短剧制作（四步流）**；③ 素材来源边界：**推理引擎不能、素材来源能（`external_generated` 官方导入正道）**；④ 执行边界：**桌面宿主专属能力绕不到服务端 + 官方 CLI 作为受控子进程走 JSON 协议（不裸拼私有 HTTP）** |
| **四大增强目标域** | **域一** 现有平台的九阶段工作流｜**域二** 平台的 Agent 能力｜**域三** 平台的画布能力｜**域四** 更专业的影视制作及生成 Skills |
| **性质** | 架构与策略深化方案（落到具体文件、字段、状态机、接口与验收判据）；**本文件只做策略设计，不改动生产代码**。文中所有现状描述均已对照 2026-12-24 代码核实。 |

---

## 0. 设计总纲：学什么、不学什么

即梦双 CLI 的护城河**不在模型**（模型本来就在字节服务端），而在于四件“编排与协议工程”：

1. **面向 Agent 的确定性契约**：命令可自描述（`schema`）、本地预检零副作用（`--dry-run`）、预检结果**显式声明哪些还没验证**（`unverified: [model_specification, …]`）、不同层状态绝不混为一谈（`submissionStatus` / `status` / `canvas.status`）。
2. **把“花钱与不可逆”做成状态机而非文案提醒**：先保存草稿 → 权威报价 → 人工批准 `ceiling` → 超限/未批准挂起（退出码 10）→ 只查不重提（`submitId`）→ 只重做问题节点（不动已确认部分）。
3. **可寻址的剧组生产对象**：不是一堆匿名图片和视频，而是 `cast/<角色>.<造型>`、`story/E01`、`E01/S01` 这样有类型、有造型版本、有唯一职责（`usage`/`sole_duty`）、有连线的生产对象。
4. **诚实的执行分层**：云端模型推理在云端；浏览器 3D 渲染在本机浏览器；审片拼图与拼接在本地命令行；**外部模型产物不冒充内部推理能力，而是走显式导入（`external_generated`）成为素材**。

映射到本项目，必须守住我们自己的架构底座（否则借鉴即变成破坏）：

- **D2 不双写**：证据、锁稿、采用、积分决策与审计在平台 `platform/core/film_bridge/`；画布与交互执行在 fork `toonflow/`。
- **H1 零新增库表 / 只增不改**：优先用既有模型字段与 `meta` / JSON 配置 / Artifact 扩展；外部渠道失败、取消、导入纠错用新记录补正。
- **锁稿是 `(project_id, stage)` 唯一当前锁**：借鉴即梦的“多方案分支 / 批量生产”时，**绝不能**在我方造出两个并行的“当前锁稿”；多方案只能是**分支候选草稿**，人工选定后才提升为正式草稿并走 `CreativeLock`。
- **D10 / N6 人工闸门不可被 Agent 代签**：`AssetRevision.add_candidate()` 代码里已硬编码 `approval="pending", locked=False` 且不创建 `AssetSelection`——任何外部素材导入**天然自动满足 D10**，我们要做的是把“来源”与“权利审查”信息如实写进 `meta`，绝不放宽。

### 0.1 四域 × 六组思想总映射图

| 即梦核心思想（来源） | 域一 九阶段工作流 | 域二 平台 Agent | 域三 平台画布 | 域四 专业生成 Skills |
|---|---|---|---|---|
| **① Agent 优化**（`schema` / `--dry-run` / `unverified` / 三层状态 / 最小 job state） | D1-2 返修结果三层状态；局部任务只查不重提 | **D2-1** 工具 `mode=plan` 预演 + 三层状态强制；D2-2 受控 JSON 协议 | D3-1 批事务预检返回 `skippedUnchanged` / 冲突明细 | D4-2 编译产物输出槽位绑定回执与未验证项 |
| **② 创作 Skill**（内置基础 Skill + 官方/个人在线 `skill list` + 镜头配方文档） | 阶段方法论与技法分层 | **D2-4** Agent 只读检索技能 → 作者确认入白名单（保留零上下文底线） | 节点右键推荐可用派生配方 | **D4-1** 三层 Skill 分工；**D4-3** 造型配方库 |
| **③ 常用创作能力**（图/视频/音频/3D、样片、后编辑、时间轴） | D1-1 四步流闸门；480p 样片试拍接 S09 | 预演/后编辑工具参数 schema 化 | D3-3 后编辑派生新节点（原图不动） | D4-1 模型能力 `requires` 门控 |
| **④ 进阶创作**（工作流模板 + `combos` 批量 + `snapshotDigest` 快照锁 + 导演台 `pull/apply/push`） | **D1-4** 多方案分支草稿（不碰唯一锁）+ 精细两档失效 | 分支变量生成计划工具 | **D3-1** 声明式原子批事务 + `push` 版本乐观锁 | 变量槽位模板化编译 |
| **⑤ 短剧亮点与四步流**（角色造型卡、用户原文只读、四步确认门、`{{别名}}` 职责、`stateId`/造型版本、本地审片与局部返修） | **D1-1** 四步×九阶段映射与确认门；**D1-2** 局部返修 + 用户原文锚点守卫 | 会话参考记忆（D2-4）记录用户不可改事实 | **D3-2** 造型视图分层 + 参考边 `reference_role` | **D4-2** 参考槽位确定性绑定；**D4-3** `stateId` 跨场造型连续性 |
| **⑥ 模型边界与执行边界**（推理不能/素材能 `external_generated`；宿主专属不在服务端；官方 CLI 走受控子进程 JSON） | **D1-3** 素材来源正道（`meta.material_source` + D10 候选 + 权利预检） | **D2-2** CLI 子进程安全五闸；**D2-3** Execution Locus 分层 + `HostTaskTicket` | **D3-3** 画布「外部素材可见未采用」标识 | 后编辑/外部配方执行位置前置校验 |

---

## 1. 基准拓展总表（以《解析与复刻方案》§5.2 每一行为基准点）

> 下表**完整承接 §5.2** 的 13 行，给出每行在「四域专业性增强」视角下的**深化拓展方向**与对应详述编号。

| §5.2 基准项（原映射） | 基准落点 | 本次深化拓展（新增思想与具体落点） | 关联拓展编号 |
|---|---|---|---|
| 1. 即梦云端模型作为新 Provider 通道 | `registry.json` / `image_provider` / CLI 子进程 | 从「多一个出图渠道」深化为：**推理通道（怎么生成）与素材来源（从哪来）解耦**；模型可用性分 `catalog_visible`（目录可见）与 `runtime_verified`（实测生成）两列显示 | D1-3、D4-1、D2-1 |
| 2. `--credit-ceiling` + 退出码 10 报价暂停 | 平台 `generation_jobs` / `Decision` | 从「外部积分预算」深化为：**统一的「可付费动作审批挂起协议」**（文本模型、出图、后编辑共用 `approval_pending` 状态与 `plan` 回执），并纳入 Agent 工具层，Agent 拿不到报价就拒调 `execute` | D2-1、D2-2 |
| 3. 本地模型产出 `external_generated` 导入后编辑 | `image_provider` / 画布导入 / D10 候选 | 从「本地图传去即梦超清」双向拓展：**外部 → 我方**（本地/外部/即梦产物进入我方资产库与画布的正道）与**我方 → 外部**（本地低成本样片送外部后编辑）共用同一 `material_source` 血缘与权利审查协议 | **D1-3**、D3-3 |
| 4. 角色/场景卡 `cast/<角色>.<造型>` + 可读 key + 自动连线 | 平台 `asset_key` / 画布 `assetRef` | 从「命名规范」深化为：**造型状态 `stateId` 与参考职责 `usage` 进入画布边类型契约与 S09 选图逻辑**；上画布改为**原子批事务 + 防覆盖手改（`superseded`）** | **D3-1、D3-2、D4-3** |
| 5. 精选 58 项 `node tool`（8 项） | fork 媒体节点 / 平台后编辑 | 从「接 8 个工具」深化为：**「画布框选 → 声明式派生任务 → 报价 → 新候选」的统一后编辑管道**，工具参数走 Recipe 编译而非自由拼参，结果一律进 D10 候选 | D3-3、D4-1 |
| 6. Draft 样片 → Final 两段式省积分 | 镜头墙样片 / `r8_final` | 从「先低清后高清」深化为：**「视觉预演（白模）→ 低清样片（Draft）→ 模型确认单元 → 高清正片（Final）」四级质量阶梯**，每一级产物类型（`spec` / `previz_mp4` / `draft_video` / `final_video`）严格分型与绑定 | D1-1、D1-4、D4-2 |
| 7. 本地零积分 `frames`/`compose` + `transcribe` | 镜头墙审片 / 时间线导出 | 从「加两张拼图」深化为：**本地执行面（Locus=local_host）的标准审片回执**——审片拼图 hash、镜头覆盖清单（哪些已审、哪些未审）回写平台 `review_evidence`，审片记录可追溯 | D2-3、D3-3 |
| 8. 工作流模板 + `snapshotDigest` 快照锁 | 平台 `CAS` / 多 SKU 批产 | 从「电商多 SKU」拓展到**九阶段「多方案分支草稿 + 最小失效集」**：多方案不碰唯一锁；改画幅/时长与改故事文本分开标失效 | **D1-4** |
| 9. 导演台（场景 JSON + `apply` + 本机浏览器导出） | fork `trumanMap` / `previz.py` | 从「借鉴声明式场景操作」深化为：**宿主执行分层（Locus=browser）+ S09 `scene_space_map` 确定性编译进 `trumanMap`**，平台不假装能在后端渲染浏览器画面 | **D2-3、D1-4** |
| 10. 短剧 `previs/` 本地白模脚本 | fork `trumanMap` 自动运镜 MP4 | 借鉴「分镜 JSON → 场景 → MP4」管线，明确执行在本地渲染宿主，输出挂 `shot_set_hash` 且只标 `preview` | D1-4、D2-3 |
| 11. DreamScript 云端写剧本 | 保持可选输入源 | 不替代九阶段文本链；借鉴其**按字段文件化传参（`--*-file`）**规范，规范我方长文本在 Agent 工具调用与 CLI 之间的传输（禁超长参数塞命令行） | D2-2 |
| 12. 个人/团队空间与企业 OpenAPI | 守 T7（D7）不建多租户 | 外部 CLI 的空间参数只存运行上下文；平台 `account` 与 `space` 不做业务账本 | 约束（§7） |
| 13. 官方随包 Skill 与 Agent 协议设计 | `skill_catalog` / `skills_api` | 深化为：**域四三层 Skill 体系 + 域二 `mode=plan` 预演 + `old/` 不覆盖留档纪律全面进平台出稿与导出** | D2-1、D4-1 |

---

## 2. 域一：现有平台九阶段工作流的专业性增强

### D1-1 四步流 × 九阶段融合：统一「阶段闸门状态机」与四级质量阶梯

**① 四步流与九阶段的精确对应（不是另起炉灶，而是给现有九阶段标注「四步视角」）**

| 即梦短剧四步流 | 我方九阶段对应区间 | 阶段内确认门（Gate） | 现状已有机制 / 缺口 |
|---|---|---|---|
| **第一步：准备故事**（有稿无稿都能起） | S01 概念锚定 → S02 角色圣经 → S03 世界观（可跳） → S04 分场大纲 | 方向对齐门（澄清 → 候选 → 选定方向） | 已有 `mode=clarify / draft` 两段式与 `positioning`（A–E）；S01–S04 状态分散在 overview，缺一个统一命名的「当前闸门阶段」字段 |
| **第二步：确认剧本**（人工确认台词与节奏，原文只读） | S05 正式剧本 → S06 剧本压力测试（可跳、只出报告） | **剧本定稿门**（S05 锁稿是唯一权威文本源） | S05 锁稿 + `asset_manifest_not_locked` 已有；缺四步视角的统一「剧本未确认前，S07 下游生产稿不得定稿」显式状态解释（平台已强制门禁，前端状态语言可统一） |
| **第三步：角色与场景资产**（角色卡 + 造型版本） | S07 图像资产（LIRA）+ `asset_manifest` 锁清单 | **资产确认与锁清单门（D10）** | 已有 `approval`/`AssetSelection`/`assets.lock`；缺造型状态 `stateId` 在 UI 与参考映射中的显式表达（见 D4-3） |
| **第四步：分镜生成与合成**（试拍→审片→返修→成片） | S08 表演设计 → S09 CINEDANCE（三轮复核） → 画布镜头卡出片 → 剪辑时间线 → R8 Final | **三级确认门**：① 单元/镜头确认（S09 复核 2）；② 提示词确认（S09 复核 3）；③ 样片/正片确认与发布（N6） | `cinedance.py` 已有 `can_advance_review` / 三轮复核与 `r8_final` 的 N6 `Decision`；缺「试拍样片 → 审片 → 只重拍问题镜头 → 放行正片」的显式桥接 |

**② 深度适配策略 A：统一对外投影 `gate_state`（不改内部表，只增只读聚合投影）**
- 在 `workbench_api.py` 的 overview / `agent_state` 投影中增加派生字段 `gate_state`（纯计算，不新增字段写库）：
  `clarifying`（对齐中）→ `drafting`（出稿中）→ `awaiting_review`（草稿待审，含未锁草稿）→ `locked`（当前锁有效且非 stale）→ `partial_return`（局部待返修，见 D1-2）→ `stale`（上游变更失效）。
- **价值**：平台 Agent（`filmStageStatus`）和前端九阶段卡片统一用同一套状态语言回答「现在卡在哪道门、在等谁拍板」，不再由前端自己拼条件猜测（当前 `index.vue` 里用 `has_current_artifact && !stale` 拼标签，容易与 `stage_sessions` 的澄清态打架）。
- **纪律**：`gate_state` 是**只读派生**，锁稿事实仍只看 `lock_service`；严禁前端把 `gate_state=awaiting_review` 当作「已锁稿」。

**③ 深度适配策略 B：四级质量阶梯（把「样片不冒充成片」升级为全链路产物分型协议）**

即梦短剧把「480p 样片试拍 → 审片 → 转 1080p/4K 成片」拆成两个独立计费、靠 `draft_task_id` 关联的阶段。我方现只有 `Preview` 与 `Final` 二分，导致「白模参考视频」「模型低清试拍」「拼接预览」都挤在 `preview` 里，前端与 Agent 容易混淆。

拓展 `Artifact` 的 `meta.output_stage_tier`（复用 `meta` JSON，不改 `classify_artifact_kind` 的 Preview/Final 大类判定，向后完全兼容）：

| `output_stage_tier` | 含义 | 来源 | 平台分类大类 | 能否进入 R8 正式 Final |
|---|---|---|---|---|
| `spec` | 纯参数/关键帧规格（未渲染） | `previz.py` 降级规格 | Preview | 否 |
| `previz_video` | 白模预演视频（three.js/Blender 渲染） | `trumanMap` 本地渲染 | Preview | 否（只作机位/动作参考） |
| `draft_video` | **模型低清试拍样片**（如本地 H3 480p 或即梦 `Seedance_2.5_draft`） | 本地或外部模型 Draft | Preview | 否（只能用于审片与批准转正） |
| `stitched_preview` | 已有镜头按序拼接预览（无裁切重排保证） | `assembly.py` | Preview | 否 |
| `final_shot` | 单镜高清正片（转正后） | `node finalize` / 本地高清直出 | 单镜素材 | **候选，需经 R8 与 N6 批准** |
| `final_video` | 整片 2K 正式成片 | `r8_final.py` | Final | 终态交付 |

**关联字段**：`draft_task_ref`（记录样片外部任务 ID 或本地 Attempt ID）+ `promoted_from_artifact_id`（高清正片由哪条样片转正而来），实现即梦 `--draft-task-id` 同款血缘：**正片必须能追溯到一条被人工批准过的样片**（本地直出 Final 则记录 `direct_final: true` 并经显式确认），杜绝「没看样片直接烧高清积分」。

---

### D1-2 局部返修协议与用户原文锚点守卫（只改问题镜头，不动全稿与已确认部分）

**现状痛点（代码核实）**：
- `generation.py` 的改稿路径（`instruction` 非空）以**整阶段**为单位重出 JSON：`build_stage_prompt` 塞入 `_current_draft_block`（当前稿全文）+ 修改指令，LLM 重出整份 JSON 后 `_normalize` 覆盖式落新草稿。
- 虽然 12-16 修过「提示词措辞自锁」问题，但**LLM 重出全稿天然存在「改了场 2，顺手把没让改的场 4 也改了」的漂移风险**；平台已有 `manual_revision_api.py`（人工结构化修订）与 `cinedance_compile.apply_compiled_prompts`（局部写回编译结果），但缺**由 Agent 发起的「针对指定 shot/场的局部返修并做差集守卫」**。

**深度适配策略**：

**① 新增「定向局部返修」接口（只增不改）**：`POST /api/film-bridge/workbench/revise-items`（同步或挂 `generate-jobs` 异步任务）
- 入参：`{ project_id, stage, target_ids: ["E01-S03", "E01-S04"]（或场 ID / shot_id 列表）, instruction, approved_by? }`。
- 流程（纯平台侧确定性控制，LLM 只产出局部补丁）：
  1. 取当前稿（当前锁优先，未锁取最新草稿）`base_artifact`；
  2. 抽取 `target_ids` 对应子项原文 + 必要邻场上下文摘要作为 prompt（**不把未选中项交给 LLM 重写**）；
  3. LLM 输出仅包含这些 `target_id` 的新子项数组（JSON Schema 约束 `items` 的 `id` 必须 ⊆ `target_ids`）；
  4. 平台确定性合并：`merged_items = [new_map.get(id, old_item) for id, old_item in old_items]` —— **未选中的子项按对象原样深拷贝回写**，一个字节都不会被模型顺手改掉；
  5. 语义守卫：若 `target_ids` 中的镜头台词引用了 S05 台词，复用现有逐字校验；若改后总时长超出 `target_duration_sec` 容差，给出**压时长建议清单**（列出建议删减的「非原文新增动作描述」，不静默删用户指定台词——见②）；
  6. 落库为**新草稿版本 Artifact**（旧稿保留，不自动锁稿），`meta.revision_scope = {"target_ids": [...], "mode": "partial"}`；`stageFeedback` 与 `filmStageStatus` 将该阶段标为 `awaiting_review`（局部返修草稿待审），人工在审阅弹窗看到**高亮变更的那几行**（前端复用已有版本对比视图，自动预选「旧版 vs 本次返修版」对比）。

**② 用户原文锚点守卫（`user_fact_anchors`）——把短剧「铁律 2 用户原文只读」从文档纪律变成数据**
- 在 `ProjectRegistry.meta["user_fact_anchors"]` 记录**显式标记为用户不可改事实**的条目（在导入原文、编辑 brief 或用户点「锁定此设定」时写入）：
  ```json
  {"anchors": [{"id": "fa-1", "kind": "duration_total|dialogue_exact|plot_beat|scene_count|prop_spec", "value": "片长 90 秒", "source": "user_brief|import_text|manual_pin"}]}
  ```
- **装配层**：`generation._stage_inputs` / `build_stage_prompt` 增加 `_fact_anchors_block()`（放在 system 或最高优先级 user 约束块），逐条写明「**硬约束（不得擅改，只可围绕它展开）**」。
- **守卫层（语义校验器扩展）**：在 `stages.validate_stage` 之后追加 `validate_user_anchors(stage_id, normalized, anchors)`：
  - 若锚点是数值（总时长、集数）：检查 `normalized.duration_sec` 或场次数与锚点的偏差，超出容差 → **不直接 500/拒绝，而是返回结构化差异报告 `anchor_conflicts: [...]`** 给前端，提示作者「你锁定的总时长是 90 秒，当前稿合计 112 秒（超出 24%）：[A] 压掉 AI 新增过场（推荐方案如下）[B] 修改锁定总时长 [C] 保留当前稿」——把决定权交回作者，避免模型偷偷删台词凑时长；
  - 若锚点是台词逐字：复用 S08 已有的 `S08-DIALOGUE-VERBATIM` 匹配引擎扩展到 S05/S04 导入台词，发现改动即标红。
- **边界**：默认不凭空生成锚点（避免误锁用户随口一句话）；只有 `import` 导入原文字段与作者显式点「锁定数值/锁定台词」的内容进入锚点集。

---

### D1-3 素材来源正道协议：「推理通道」与「素材来源」解耦（落实第 3 点思想）

即梦给我们的核心启发不是「怎么把外部图传上去」，而是**把模型推理权和素材使用权拆开**：哪怕一个画面根本不是即梦模型生的，只要通过官方导入通道登记、带来源标识、在画布上成为合法素材，就能进入后续的参考图连线、后编辑和合成工作流。它的代价与边界是：**导入不等于获得版权，也不等于云端后编辑免费，更不等于素材已被作者采用。**

对照我方平台真实代码，现状是：
- `AssetRevision.origin` 有严格白名单 `ORIGIN_CHOICES = ("SYSTEM_AUTO", "user_import", "generated")` 且 `max_length=16`（`assets.py` L80–93）——**`external_generated` 长达 18 字符且不在 choices 里，直接写 `origin="external_generated"` 会被 `add_candidate` 当场抛 `AssetError("非法 origin")`，而且改 choices 违反 H1 零迁移与既有口径！**
- `add_candidate` 已有参数：`origin`、`provider`（64 字符）、`model_id`（128 字符）、`prompt`、`meta`（JSONField）；且函数内部**强制写死 `approval="pending", locked=False`，绝不建 `AssetSelection`**（`assets.py` L222–228）。
- `asset_context.py` 负责把「已选用」资产纳入 `included`、把未确认/他项目/旧版本放进 `excluded`；`rights.py` 管许可；`provenance.py` 有严格的 `generated-from-shotpackage` 链校验。

**深度适配策略：不碰 `origin` 字段枚举，用 `meta.material_source` + 现有 `provider/model_id` 建立完整的「素材来源血缘层」**

**① 数据结构规范（零迁移，只用 `meta`）**

所有进入平台的图片/视频/音频候选，`AssetRevision` 字段与 `meta` 按以下规范写入：

| 素材来源类别 | `origin`（沿用受控三选一） | `provider` 字段 | `model_id` 字段 | `meta` 扩展字段（新规范） |
|---|---|---|---|---|
| 九阶段出稿自动产出 | `SYSTEM_AUTO` | `comfyui.local` / `workbuddy.cli` 等真实推理通道 | 真实模型 ID | `material_source: "internal_auto"`, `source_stage: "S07"` |
| 作者在工作台点击工具出图 | `generated` | 真实推理通道 ID | 真实模型 ID | `material_source: "internal_generated"` |
| **本地/自定义模型在外部跑完，拿成品导入**（如本地 ComfyUI 手动用另一套 LoRA 出的图、训练好的角色模型产物） | `user_import`（手工导入）或 `generated`（由本机工具批量拉入） | `external.local.comfyui`（或实际执行通道，**写真实外部通道，不冒充平台内部链**） | 用户声明的模型/LoRA 名（可空，空则写 `"unspecified"` 并记 `model_id_declared=false`） | **`material_source: "external_generated"`**、`origin_channel`（如 `comfyui_local_custom` / `external_sdxl`）、`imported_by`、`rights_attestation`（见②） |
| **外部云 CLI / 第三方画布生成后回流**（如即梦画布、Runway 生成后下载/同步回来） | `generated`（平台工具调用回流）或 `user_import` | `jimeng.canvas.cli` / `external.cloud` | 外部模型 key（如 `seedream_5_5`） | **`material_source: "external_generated"`**、`external_task_ref`（外部 `submitId`/`run_id` 脱敏引用）、`external_canvas_ref`（外部 `projectId`，仅作血缘） |

**② 「导入正道五道关」服务函数（新增纯编排函数 `register_external_material()`，落点建议 `assets.py` 新增函数或新模块 `external_materials.py`）**

1. **来源真实申报闸**：`meta.material_source` 必填且只能从受控词表取（`internal_auto` / `internal_generated` / `external_generated` / `user_upload`）；`provider` 不得把外部产物伪填为 `comfyui.local`（若外部通道自报了 provider，加 `origin_channel` 区分外部原始工具与回流包装器）。
2. **权利与合规声明闸（落 `meta.rights_attestation`）**：
   - 导入本地或外部第三方生成图时，要求（或在 UI 勾选）三项确认：① 拥有或获授权使用该素材；② 若含真人肖像/声音，已取得本人授权（关联 `rights.py` 既有许可检查）；③ **AI 生成标识合规声明**：素材自带「AI生成」水印的，平台后续导出/合成默认保留并声明，不做抹除处理（对应 C6）。
   - 文件格式与像素真实探测（PIL/Pillow 或 ffprobe 读真实宽高、sha256 实算写入 `content_sha256`），**不信调用方自报的 `width`/`height`**。
3. **D10 自动候选闸（白送的硬保护）**：统一走 `assets.add_candidate(...)` ⇒ 自动 `approval="pending"`, `locked=False`、不建 `AssetSelection`。**外部素材进入资产库后，必须人工确认（`confirm_candidate`）并人工选用（`select`）后，才会被 `asset_context.collect_asset_context()` 放进 `included`。** 画布上显示它时也只能显示「外部素材 · 待确认」。
4. **内容哈希去重与缓存闸**：同项目、同 `asset_key` 下若已存在 `content_sha256` 完全相同的 `AssetRevision`，**不新建重复版本行**，直接复用已有 `revision_id` 并在返回中注明 `dedup_hit: true`（借鉴即梦「按内容哈希缓存参考上传」和短剧「重复上传不重新传」思想，但保留不可变账本：重复导入只复用指针，不修改旧行任何字段）。
5. **S09 素材职责与「计划态 vs 可用态」严格分流闸**：
   - 当前 `cinedance_assets.py` 已有优秀纪律：`adopted_assets_with_manifest` 只取已采用资产，`build_reference_map_from_assets` 每项写 `sole_duty`、`must_keep`、`must_not_affect`，未读图核对时 `visual_verified=False`。
   - 拓展两点：
     - **`reference_map` 增加 `planned_external` 只读清单**（来自 S07 未锁草稿或作者填的「计划补一张外部道具图」需求）：格式为 `[{ plan_key, expected_kind, prompt_hint, status: "planned_not_imported" }]`。Agent 与前端看得到「还缺一张什么图」，但**提示词编译器（`cinedance_compile`）严禁把 `planned_external` 的条目当参考图编号输出**（没有 `asset_id` 就不分配 `<Picture N>`）。
     - **外部来源标记随喂图传递**：对已采用的 `material_source="external_generated"` 资产，在 `reference_map` 项的 `must_keep` 或附加字段 `provenance_label`（如「外部导入·未读图核验」）中标注来源，防止下游评审误以为是平台 S07 管线统一画风产出。

---

### D1-4 进阶创作的阶段级落地：多方案分支草稿、精细两档失效与空间预演闭环

**① 多方案 / 多变量分支草稿（`stage_variants`，绝不污染主线唯一锁）**
- **来源**：画布工作流 `combos` 变量组合批量报价 + 导演台分组复用 + 短剧「新手直接给完整首版 / 进阶给 A/B/C 方案」的需求。
- **现状约束**：我方 `CreativeLock` 保证 `(project_id, stage)` **只有一个当前锁**（20 并发测试 19×409 已验证）。若做「三个故事方向并行出稿」，用普通出稿接口会产生 3 个草稿，`latest_draft` 互相覆盖混乱，LLM 和用户都搞不清哪版在哪。
- **适配设计**：
  - 新增「分支出稿」可选参数 `branch_key`（如 `variant-A`、`variant-B`、`variant-C`），只在请求显式传入时生效；不传则**行为与现在逐字一致**。
  - 产物仍落不可变 `Artifact`（天然只增不改），在 `Artifact.meta["variant"] = { "key": "variant-A", "label": "悬疑强反转", "base_lock_id": null, "shared_upstream_hash": "…" }` 标记分支身份；`ProjectRegistry.meta["stage_variants"]` 只存 `{ stage: { branch_key: latest_artifact_id } }` 索引（H1 不建新表）。
  - `overview` 对每个阶段额外投影 `variants: [{ key, label, artifact_id, created_at, is_promoted }]`，前端在阶段卡 / 审阅弹窗中以「方案对比页签」并排展示，并提供**同一组 `field_paths` 的横向 diff**（复用现有版本对比组件）。
  - **提升（Promote）动作**：作者选中某分支点「采用此方案并锁稿」⇒ 走**既有** `adopt_stage`（`lock_draft`）把该分支的 `artifact_id` 设为唯一当前锁（`meta.variant.promoted_to_lock = true`），其余分支保留在 Artifact 历史中可查但**不再自动进入下游上下文**（下游 `collect_locked_context` 只认当前锁，天然满足！）。
  - **共享上游锁校验**：分支生成时记录 `shared_upstream_hash`（S01–S(n-1) 的锁稿哈希）；如果生成中途上游被改并重新锁稿，这些分支提升时按 CAS 原则提示「上游已变更，需先确认差异」（复用 `lock_service` 既有依赖哈希检查）。

**② 精细两档失效（`stale` 拆为「文本事实失效」与「呈现参数待更新」）**
- **现状**：`revisions.propagate_stale` 以阶段为单位传播 stale（如切路线 `route_id` 改画幅 → 下游标脏）。影视生产中，作者把画幅从 `9:16` 改成 `16:9` 时，**角色圣经、人物小传、剧本对白并没有变错**，真正要重做的是 S07 构图比例与 S09 镜头画幅/运镜参数；若界面只给一个笼统「失效·阻断」，作者会误以为整本剧本都要重写重锁。
- **适配设计（只增展示与分类，不削弱阻断安全）**：
  - 新建配置文件 `config/film/stale-impact-policy.json`（平台侧受控配置，版本化）定义变更源对各下游维度的影响类型：
    - `text_facts`（事实设定：主题、角色、世界观、剧情）：受影响 ⇒ **硬阻断 `stale_blocking=True`**（维持现有行为）；
    - `visual_params`（画幅、分辨率、风格词、镜头时长预算）：受影响 ⇒ **新增派生态 `param_stale=True`，文本锁稿保留（`has_current_artifact` 不变、不推翻已确认剧情）**。
  - 举例：改画幅比例 ⇒ 对 S01/S02/S04/S05 **不改锁稿状态**，只在 S09 的 `target_params` 和镜头出片单元上挂 `param_stale`（提示「需按新画幅重新编译 S09 提示词与参数」）；改主题 brief 或 S05 锁稿文本 ⇒ 仍按现有 `propagate_stale` 对下游文本与资产全量标 `stale` 阻断（**安全红线不放松**）。
  - **边界**：`param_stale` 默认仅对「画幅 / 渲染分辨率 / 模型选择」三类非剧情参数开启，且只有「重新编译 S09（`compile` 是纯计算重排提示词）+ 前端一键确认更新镜头参数」即可清除，**不需要作者把前面 7 个阶段重新点一遍采用**；该豁免必须由负责人确认签字后启用（写入 `P5-10` 差异/口径补正）。

**③ S09 `scene_space_map` → `trumanMap` 白模预演确定性编译闭环（进阶导演能力内化）**
- **来源**：画布进阶创作 `director`（场景空间 + 站位 + 镜头 + `director apply` 原子操作）+ 短剧 `previs`（分镜 JSON → 本地渲染 MP4）+ 我方 S09 八节交付里的 `scene_space_map` 字段。
- **现状缺口**：S09 已经产出结构化的 `scene_space_map`（场景空间图）与 `shots` / `generation_units`（含机位、构图描述），平台 `previz.py` 能生成关键帧规格（≥2 机位）并与 `shot_set_hash` 绑定，但中间缺「从 S09 已锁字段自动生成 `trumanMap` 可执行场景与运镜轨道」的桥，仍需人工在预演页重新写一句话。
- **适配设计**：
  - 新增纯函数编译模块 `platform/core/film_bridge/previz_bridge.py`：`compile_previz_scene_from_s09(s09_payload, scene_id)` → 输出**确定性场景构建计划 JSON**（地板/参考物尺寸来自 `scene_space_map`、角色占位体初始位置与朝向来自站位描述、镜头相机列表来自 `shots[].camera`、时间轴轨道来自 `shots[].duration_sec`）。
  - 前端点击 S09 或镜头墙「送白模预演」⇒ 打开 `trumanMap` 并自动载入该计划（经 fork agent `trumanMap` 的场景编辑工具 `sceneEdit` 精确落地对象与相机轨道，**不需要 LLM 重新猜一遍站位**）→ 渲染关键帧或预览视频。
  - 产物回执：`previz.py` 记录 `scene_snapshot_sha256` 与 S09 锁稿 `content_hash` 绑定；若 S09 后续改了机位导致 `content_hash` 变化，对应预演标记为 `previz_outdated`（预演过期），镜头卡上提示「白模预演对应旧版镜头」。
  - 若用户在预演里手动调好了站位，可「导出关键帧 PNG」经 **D1-3 的素材导入正道**回流入平台作为分镜参考候选（`material_source="previz_render"`, `output_stage_tier="previz_video"/"spec"`），**注明它是预演参考、非正式角色定妆图**，且必须人工确认后才可用于 S09 首帧参考。

---

## 3. 域二：平台 Agent 能力增强（契约化、受控子进程与宿主分层）

### D2-1 借鉴 `--dry-run` / `plan` / 三层状态：让 Agent「先报计划与未知项，再动手花钱」

**现状核实**：
- fork `toonflow/apps/server/src/agent/tools/filmBridge.ts` 已有 **14 个工具**，其中 `filmStageAdopt` / `filmStageSkip` / `filmStageImport` 已用 `approvalRequest` 弹出人工确认卡（含批准人）——**这套 HITL 机制已就绪且很好**。
- 缺口在于：**付费生成类工具没有「只出计划、不出网」的预演参数**。`filmStageGenerate` / `filmStageGenerateJob` 一旦 `execute` 就真实调用 LLM 消耗额度；工具只能靠 `description` 文字劝 Agent「只在用户明确要求时调用」。
- 状态模型也只有 `running/succeeded/failed/cancelled`，未区分「提交被拒（未扣费）」与「提交超时（可能已扣费）」。

**深度适配策略**：

**① 工具入参统一增加可选 `mode?: "plan" | "execute"`（缺省 `"execute"`，老调用逐字不变）**
- 首批覆盖工具：`filmStageGenerate` / `filmStageGenerateJob` / `filmStageRevise`（以及后续新增的资产出图、局部返修、后编辑工具）。
- `mode="plan"` 返回统一结构（由平台纯函数生成，**零 LLM 调用、零出网**）：
  ```json
  {
    "mode": "plan",
    "executable": true,
    "plan_summary": "为 S07 生成图像资产草稿，预计调用 LLM 1–2 次（含一次不合格重试），使用文本通道 X；出稿后落未锁草稿，不自动采用。",
    "steps": ["assemble_context", "quote_or_estimate", "llm_call", "schema_validate"],
    "cost": { "kind": "token_estimate|external_credits", "estimated": null, "note": "内部 LLM 按 token 计费，不预估金额；外部渠道先报价" },
    "unverified": ["model_upstream_availability", "output_schema_pass_on_first_try", "subjective_quality"],
    "will_change": ["project:<id>.stage:S07.draft（新增草稿版本，不改当前锁）"],
    "requires_human_approval_to_execute": false
  }
  ```
- 对**外部付费图像/视频生成工具**（如后接即梦、WorkBuddy 生图等），`mode="plan"` 额外触发上游的只读报价接口（如外部 CLI 的 `quote` / `credit estimate`），返回 `estimated_credits` 与 `quote_valid_until`。
- **前端协同**：前端对话栏在 Agent 发起 `execute` 类付费工具前，优先让它先跑 `mode="plan"`（写入工具 `promptSnippet` 与系统提示：「首次发起一批生成或超预算时先 plan，向用户报清计划与花费再 execute」）。

**② 移植短剧「三层状态严格分离」，杜绝「unknown 当失败重提导致重复扣费」**
- 扩展平台作业记录与工具返回 JSON（新增字段，旧字段保留）：
  - **`submission_state`**（提交受理态）：`not_submitted`（本地前置校验拒绝，没发出去）/ `accepted`（已确认对方受理）/ `rejected_no_charge`（对方明确拒绝，未计费）/ **`unknown_pending_verify`**（请求超时、断连或响应丢失，对方**可能**已受理）。
  - **`artifact_state`**（本地稿件态）：`none` / `draft_saved`（已落草稿，未锁）/ `locked`（已锁）/ `superseded`（已有更新版本，未覆盖）。
- **Agent 强制纪律（写进 `filmStageGenerateJob` / 外部生成工具的 description 与工具层硬编码）**：
  - 当返回 `submission_state="unknown_pending_verify"` 时，工具**返回的 `next_action` 字段固定写成查询原任务**（如 `{ tool: "filmStageJobStatus", args: { job_id } }`），并在工具内部增加**防重提闸**：同一 `idempotency_key`（或 `project_id + stage + brief_hash` 在短窗口内且上一单为 `unknown_pending_verify`）再次调用 `execute` ⇒ **直接拒绝返回 `duplicate_blocked_while_unverified`**，要求先查原任务状态。
  - 只有上游明确回传 `rejected_no_charge`（如外部 CLI 的 `submissionStatus="rejected"`）时，才允许在修正参数后换新幂等键重提。

---

### D2-2 外部 CLI / 工具一律走「受控子进程 + JSON 协议」，不裸拼私有 HTTP（落实第 4 点后半句）

**原则直接源自即梦解析结论**：绕开官方 CLI 去拼私有 HTTP 请求，不仅要自己处理签名/cookie 刷新与私有字段，还会撞上服务端风控、桌面专属能力缺失和 ToS 风险；而官方 CLI 已经把认证、重试分类、JSON envelope、模型参数拼装与幂等恢复封装好了。**这个原则同样适用于本项目未来接任何外部 CLI 工具（即梦 CLI、WorkBuddy、Codex 等）。**

**深度适配设计：在 fork server 侧建立统一的 `cliSubprocessRunner` 受控执行器（平台侧只通过既有 `filmBridge` HTTP 代理调用，平台 Python 代码不直接 `subprocess` 外部生成 CLI）**

> 职责分工理由（守 D2）：平台管账本与决策，fork server 管进程执行与环境（fork 已有 Bun 运行时、工具路径管理与 WorkBuddy 适配经验）。若平台侧需要留证据，由 fork 返回结构化执行回执 JSON，平台落 `Artifact`/`Decision`/`meta`，**账本只在平台一处**。

**受控子进程五道安全闸（逐条落地规范）**：

| 闸 | 规范内容 | 反例（禁止做法） |
|---|---|---|
| **G1 命令与路径白名单** | 在 `toonflow/config/providers/cli-allowlist.json` 显式声明允许执行的 CLI 名称与定位方式（绝对路径或固定安装目录解析，如 `~/.local/bin/...`、通过固定入口 `node <cli.js>` 启动），拒绝裸写 PATH 里同名脚本；禁止 `cmd /c` 或 shell 字符串拼接 | 用 `exec("codebuddy " + userPrompt)` 造成引号逃逸与命令注入 |
| **G2 参数 Schema 与传参隔离** | 用 `spawn(cmd, argsArray, { shell: false })`；用户长提示词/剧本**一律写临时文件走 `--prompt-file` / `--*-file` 或走 stdin**（借鉴短剧 `--prompt-file` 规范）；强制追加 `--format json`（或 `-j`）与 `--non-interactive`（若支持）；强制幂等键（`--submit-id` / `--request-id`） | 把长 Markdown 拼进命令行位置参数，超过 Windows 8191 字符命令行上限导致截断 |
| **G3 积分与付费硬闸** | 付费类外部 CLI 每次 `execute` 必须显式传 `--credit-ceiling <approved_n>`（或经确认后下发的 `--credit-token`）；**代码硬编码拒绝 `--yes` / `-y`**（无条件确认参数列入参数黑名单）；外部返回退出码 `10`（报价挂起）时转成平台的 `credit_approval_required` 状态交人工 | 为了让批处理跑通而默认加 `--yes`，结果积分失控 |
| **G4 进程树、超时与取消语义** | 超时或收到 `AbortSignal` 时用 `taskkill /PID <pid> /T /F`（Windows）杀整棵进程树并**确认退出**后再释放锁；**杀本地子进程 ≠ 服务端任务取消** ⇒ 只要未拿到明确「未受理」回执，杀掉后状态标 `unknown_pending_verify` 并返回原 `submitId`，引导用只读查询（`operation status` / `node result`）跟进 | 杀掉本地 bun/python 进程就回报「服务端已取消、未扣费」（重演 WorkBuddy 踩坑） |
| **G5 文件沙箱与秘密脱敏** | 工作目录（`cwd`）限定在指定临时运行目录或工作区子目录（路径校验防 `..` 与符号链接/junction——借鉴即梦安装器 `Clear-SkillEntry` 与 novel `install.py` 解包防穿越检查）；下载产物先落临时文件再原子 `writeAtomic` 落位，重名移 `old/` 不覆盖；stdout/stderr 与日志用正则脱敏（`Bearer`、`sk-`、signed URL query 参数） | 把带签名 URL 或 token 的原始回包整段写进平台日志和 LLM 上下文 |

**返回统一契约（对齐即梦 `schemaVersion` envelope 精神）**：返回给平台与 Agent 的对象统一包含 `{ ok, exitCode, envelopeVersion, data, error: { code, message, retryable, invocationId }, meta: { durationMs, cliVersion, logId, redacted: true } }`；原始 stdout 落本地受限日志文件（仅保存脱敏后文本），进平台库和进 LLM 上下文的只是结构化摘要字段。

---

### D2-3 「桌面宿主专属」分层：建立 Execution Locus 与 `HostTaskTicket` 宿主工单协议（落实第 4 点前半句）

即梦的导演台图片/视频导出与 `localModel` 任务**绕不到服务端**，因为服务端没有 three.js 渲染环境、没有本机文件系统句柄、没有本地模型运行时。照搬到我方平台，**我们同样有一堆「平台 Django 进程做不到、必须在特定执行位置做」的事**！

**现状风险（代码实证）**：
- 平台 `previz.py` 的 docstring 写明：平台只产关键帧规格，渲染依赖 fork `trumanMap`（three.js）；没有可用渲染器时标 `render_status="degraded_specs_only"`。但如果上层 Agent 只看状态字段或者不看降级标记，就可能向用户汇报「白模预演已生成」——其实只有一份 JSON 规格，**连一张渲染图都没有**。
- S07/S09「上画布」是前端函数直接改画布 JSON 文件，如果让后端 Agent 去调类似逻辑，后端根本操作不到浏览器里打开的 Vue Flow 实例。

**深度适配策略：能力执行位置矩阵（Execution Locus Matrix）+ 显式宿主任务工单**

**① 全平台能力执行位置（Locus）显式分类**

| Locus 代码 | 真实执行者 | 适合承担的能力 | 不能承担的事 |
|---|---|---|---|
| `platform` | 平台 Django（8000） | 九阶段上下文装配与 LLM 调用、Schema/语义守卫、锁稿与版本、Decision/Artifact 账本、哈希与契约编译、ffmpeg 纯服务端拼接（有本机 ffmpeg 时） | 操作浏览器里正在打开的 Vue Flow 画布 UI 状态；跑浏览器 three.js 实时场景 |
| `browser_host` | 用户当前打开的浏览器标签页（Vue / three.js / `trumanMap` / 画布画布内核） | `trumanMap` 白模场景加载与截图/录屏预览、导演台镜头预览、把节点在画布上排版定位并呈现给用户看 | 关机后无人值守批量跑（浏览器关了就没法跑） |
| `local_host` | 本机 fork server（3000）及其受控子进程 / 本机服务（ComfyUI 8188、ffmpeg、外部官方 CLI、Kiln） | 本地模型出图出片、Kiln 离线建模渲染 GLB、外部官方 CLI 子进程执行、本地抽帧拼图与剪辑合成、文件落盘 | 保证外部云端任务取消（外部云端任务只能去查状态） |
| `external_cloud` | 外部厂商云端（即梦云、MiniMax 云等） | 云端模型生成、外部云画布持久化与 `workflow` 云端调度 | 使用本机文件路径（除非先上传成 resource 或用 HTTPS 公网链接） |

**② `HostTaskTicket`（宿主任务工单）协议设计**

当平台 Agent 收到一个需要非平台 Locus 执行的任务（例如「把这个场景做成白模预览视频」或「把资产摆上画布并排好」），平台**不直接硬跑、也不返回假成功**，而是返回或创建一个工单结构：

```json
{
  "ticket_id": "ht-<uuid>",
  "locus": "browser_host",
  "kind": "previz_render",
  "project_id": "proj-xxx",
  "input_spec": { "source_artifact_id": 512, "scene_id": "S04-S01", "spec_sha256": "…" },
  "expected_outputs": { "min_keyframes": 2, "media_kind": "video", "output_kind": "preview" },
  "status": "dispatched_to_host",
  "fallback": "degraded_specs_only_if_host_unavailable",
  "created_at": "…"
}
```

- **流转机制**：
  - `locus="browser_host"`：通过前端轮询 / 现有页面上下文拉取待办工单（在 `ProjectRegistry.meta["host_task_tickets"]` 存最近 N 条状态，H1 不建新表），前端对应组件（`trumanMap` / 画布宿主）领取执行 → 执行完上传产物或写入工作区 → 调平台 `POST /api/film-bridge/host-tasks/complete`（带产物路径与实算 sha256）→ 平台核对回执后**才创建 Artifact** 并把工单置 `completed`。
  - `locus="local_host"`：平台转调 fork server 的受控本地执行路由（同 D2-2 的子进程或本地 ffmpeg / Kiln），拿到落盘文件与 sha256 后再登记 Artifact。
- **对 Agent 与 UI 的诚实回执**：在宿主真正完成回执之前，平台工具统一返回 `status: "dispatched_to_host"` + 人类可读提示「已生成预演任务单，需在当前打开的浏览器白模页完成渲染（若浏览器未打开，可先打开预演页）」，**绝不返回「已生成完成」**。宿主长时间不在线 ⇒ 工单超时标 `expired_host_absent`，若走了降级规格则显式返回 `degraded_specs_only` 并把「未渲染视频/图片，仅生成规格」写进给用户的正文（**不藏在 JSON 小字段里**）。

**③ 借鉴即梦 `director pull / apply / push` 改造白模与场景编辑的 Agent 工作流**
- 白模场景不再让 Agent 一句话重写整个场景：支持导出场景编辑计划（`scene_pull`）→ Agent 生成**声明式操作列表**（`[{ op: "move_object", target: "courier", to: [1.2,0,2.5] }, { op: "set_camera_keyframe", shot: "S03", pos: [...] }]`，对齐 `director apply`）→ `trumanMap` 在 `browser_host` 上原子应用这组操作（任一操作引用不存在对象则整批不执行）→ 回传应用结果与新的场景快照 sha256。
- 这让 Agent 对三维场景的修改**可审查、可复现、可回滚**，而不是每次靠 LLM 重新生成一大段 3D 代码（U3 踩过的模型写不出通过校验源码的坑直接绕开）。

---

### D2-4 会话参考记忆 + 专业 Skill「Agent 检索推荐 → 作者入白名单」路由

**① 补齐 `agent_state.py` 留空的「参考记忆」缺口（增强平台 Agent 长期记忆）**
- **代码现状**：`agent_state.py` 的映射表明确列了洋子的 `reference-memory.md` 和 `expert-memory.md`，并标注「—— P5，本期不做」。当前只做了 `routing` 与 `checkpoint`（存未确认想法、待作者决定事项、下一步）。
- **缺口后果**：剧组项目跨几十轮对话后，「主角右眉有疤」「包裹内是一颗倒计时的星星（用户指定核心道具）」这类**已拍板事实**只留在历史对话或旧锁稿里；`filmAgentCheckpoint` 的提示只让 Agent 存「未确认想法与待决定事项」，不存「已确认的参考细节」，导致后续改稿/写提示词时设定漂移。
- **深度适配（只增 meta key，H1 零迁移）**：
  - 在 `ProjectRegistry.meta["reference_memory"]` 存受控结构：`{ items: [{ id, kind: "character_trait|prop_fact|visual_anchor|user_rule", text, source_artifact_id, confirmed_by_user: true, created_at }] }`（上限如 80 条，超出时提示整理合并而非静默丢弃）；
  - `agent_state.py` 增加 `merge_reference_memory()`；fork `filmAgentCheckpoint` 工具 schema 增加可选 `reference_additions: [{ kind, text, evidence_stage }]`（带审批或直接写「用户已确认」来源标注，写入时校验长度 ≤200 字，防塞长指令注入）；
  - 在 `generation.build_stage_prompt_with_method` 增加 `_reference_memory_block()`：只读注入 `confirmed_by_user=True` 的条目（格式：`项目已确认参考事实（须保持一致，不得冲突）：…`）；同时若与当前已锁上游字段冲突，**以锁稿 `CreativeLock` 为准并在 `_fact_anchors` 提示差异**（锁稿优先级高于会话记忆，防止记忆污染锁稿事实）。

**② 专业 Skill 的「按需检索推荐 + 白名单确认」路由（解决 71 技能「躺在库里没人勾」与「全塞会爆炸」的两难）**
- **现状红线**：`skill_catalog.py` 严格遵守「平台**只**读取作者已勾选的条目 id；未勾选根本不被读入」，这保障了「零上下文污染」，但也意味着**普通用户如果不知道 71 项里该勾哪条，就永远享受不到增强**；而 Agent 目前也没有专门工具去检索 71 项目录（只有约束接口和前端下拉）。
- **即梦创作 Skill 的启发**：即梦不是把所有 Skill 一次塞进上下文，而是 `skill list --source official --keyword "商品"` **先按需检索目录元数据**，由 Agent 挑选并**按需获取**内容。
- **深度适配设计（在不破坏零上下文红线的前提下增加第三条路）**：
  1. **新增只读检索工具 `filmSkillSearch`（fork 代理 → 平台 `skills_api` 新增只读查询）**：入参 `{ stage?, keyword?, limit ≤ 10 }`，返回 `[{ id, name_cn, summary, preferred_stage }]` —— **只返回目录摘要与 id，不返回正文，也不改变出稿上下文**。
  2. **Agent 推荐 → 用户确认上白名单**：Agent 根据当前阶段剧情（如检测到「雨夜追车 + 近景特写」）调用 `filmSkillSearch` 找到 2–3 条匹配技法，用**提问卡（复用 `approvalRequest` 原生确认机制）**向作者展示「推荐启用这 2 项技法：[动作悬念延迟]、[雨夜反光构图]，是否加入本阶段勾选？」——作者点同意后，才写入既有的 `agent_skill_selection`（与手动勾选走**同一个存储与校验函数** `validate_selection_shape`）。
  3. **出稿仍由平台按 id 解析正文**：写入后，出稿时 `skill_catalog.resolve_items` 依旧只认白名单 id、从平台受控 `library_file` 读正文。**外部 Skill 文本永远无法绕过白名单进入 prompt**（区别于「允许 Agent 直接传自定义 skill 正文」的危险设计）。
  4. **与档位联动**：`collab` 新手档（新手少问多干）可允许「Agent 自动勾选但可在阶段卡看到并一键取消」（每次自动写入在阶段卡留「AI 已为你勾选 X、Y」气泡，可随时一键移除恢复零注入）；高手档则必须弹确认卡才入白名单。这与我方 Y4 三档合作档位的既有哲学完全一致。

---

## 4. 域三：平台画布能力增强（原子事务、职责类型与外部素材视图）

### D3-1 上画布升级为「声明式原子批事务 + 版本乐观锁 + 防覆盖手改（superseded）」

**现状痛点（代码核实，这是本次最值得马上修的工程短板之一）**：
- 前端 `originalWorkbench/index.vue` 的 `publishStageAssetsToCanvas()` 和 `stageShots.ts` 的 `publishS09ShotsToCanvas()`：在浏览器里读取画布 JSON 文件 → 用纯函数 `mergeAssetsIntoCanvas` / `mergeShots` 合并 → 直接 `files.writeJson(canvas.id, { ...canvas.data, nodes: merged.nodes })` 写回整个文件，然后发浏览器事件通知画布重载。
- 对比 `docs/architecture/CANVAS-CONTRACT.md` 里 `@toonflow/tool-canvas` 已有的 **`canvasOperations`（W1–W13）**：W8 `connectNodes` 明确设计了「先在候选边集上逐条 `validateConnection`，**任一失败则整体不执行**」的原子事务语义，而我方现在的「上画布」绕过了这层连接校验与画布内核事务，且直接覆盖文件——如果画布在另一个窗口或独立窗口（项目已实现画布独立窗口）同时被编辑，整文件回写就可能产生竞态覆盖。

**借鉴即梦的两个机制**：`node batch`（整批先校验再一次提交节点+分组+连线，无效输入不写入）+ 导演台 `push`（带预期版本原子更新）与短剧 `canvas.status: superseded`（不覆盖人工后续改动）。

**深度适配设计（落点：fork server 画布受控接口 + 前端 `stageAssets.ts` / `stageShots.ts` 改为调接口而非直接写文件）**：

1. **受控批同步接口**（在 fork server 新增如 `POST /api/workspaces/canvas/sync-batch`，或复用现有画布保存桥接层走 `@toonflow/file` 原子写与文件锁）：
   - 入参：
     ```json
     {
       "canvasId": "画布1.json",
       "expectedFileHash": "<读取时的画布文件 sha256>",
       "stageSource": { "stage": "S09", "artifactId": 530, "artifactSha256": "…" },
       "upserts": [ { "clientKey": "asset:CHAR-courier:默认", "type": "remote-imageGenerationNode", "matchBy": {"data.assetId":"…"}, "positionPolicy": "append_grid", "data": { … }, "preserveKeysIfUserEdited": ["prompt","promptModel"] } ],
       "edges": [ { "sourceClientKey": "asset:CHAR-courier:默认", "targetClientKey": "shot:S04-S01", "sourceHandle": "asset:image", "targetHandle": "shot:in", "data": { "reference_role": "identity_ref" } } ],
       "dryRun": false
     }
     ```
   - **预检与原子写**：
     - 校验所有 `upserts` 的节点类型在画布已注册类型表中、所有 handle 符合 typed handles `dataType`（用 `@toonflow/tool-canvas` 的校验函数或 `validateConnection` 同源逻辑）；
     - **先查冲突（`dryRun: true` 供前端预演）**：返回 `created / updated / unchanged / conflicts` 四类清单，以及所有未通过 handle 校验的边及原因——前端先弹预览或直接处理，不让无效输入进文件；
     - **乐观锁**：比对当前画布文件 sha256 与 `expectedFileHash`，不一致（说明画布刚被人动过）⇒ 返回 **409 `canvas_revision_conflict`** 并附最新节点列表，由前端基于最新画布重新 merge（绝不用旧快照整文件覆盖）。
2. **`superseded` 防覆盖人工修改保护（核心体验升级）**：
   - 当 S07/S09 生成新稿并同步到已存在的画布镜头节点时，检查节点 `data.prompt` 是否等于**上次从阶段稿同步过去的 `data.sourcePrompt`**（或对比 `lastSyncedPromptHash`）：
     - 相等 ⇒ 用户在画布上没改过提示词 ⇒ 允许随新稿更新 `data.prompt` 与 `data.promptFormat`；
     - 不相等 ⇒ **用户在画布上手改过这条镜头的提示词/参数** ⇒ 本次同步**不覆盖 `data.prompt`**，只在返回 `data.syncStatus = "superseded"` 与 `data.incomingPrompt`（新稿建议值暂存）并在镜头卡角标显示「S09 有新稿，未覆盖你的手动修改」，提供「一键采纳新稿」按钮。
   - 这直接落实项目既定剪辑原则「**自动排列/同步不能静默覆盖人工剪辑/修改**」。
3. **连线职责入边数据**：边的 `data` 写 `reference_role` 与 `sourceArtifactId`（见 D3-2），保证画布上的每条连线都有可追溯的语义来源（是 S07 身份图，还是 S09 指定严格首帧）。

---

### D3-2 造型/视图分层与参考边「唯一职责」标签（把 `sole_duty` 从文档承诺变成画布契约）

**现状痛点**：
- `cinedance_assets.py` docstring 明确了一条洋子纪律：**「不得同时把同一张图片既当身份参考又含糊地当作首帧」**，并在 `reference_map` 里给每个资产写了 `sole_duty`。
- 但在画布上，我方目前连线只是 `asset:image → shot:in`（`stageShots.ts` 注释）——**同一张图连了两条边还是一条边？这条边是身份参考还是严格首帧？模型出片 payload 装配时分不清**，只能靠代码按顺序猜。

**深度适配策略**：
- **边数据契约扩展（向后兼容，缺省按现有规则推导）**：在画布 Edge 的 `data` 中增加可选字段 `reference_role`：
  - `"identity"`（角色身份参考：保脸与服装特征，**不代表构图/首帧**）；
  - `"first_frame"`（严格首帧：出片第 0 帧必须从此图开始，**模型需支持首尾帧或图生视频首帧模式**）；
  - `"last_frame"`（尾帧：必须与 `first_frame` 配对出现且模型支持）；
  - `"scene_layout"`（场景空间/环境参考：只借场景与光效，不照搬角色）；
  - `"storyboard_layout"`（分镜构图参考：只借构图与机位，**明确不冒充首帧**）；
  - `"motion_style"`（动作/运镜参考视频或序列）。
- **UI 交互**：连入镜头卡节点时，若节点类型支持（`remote-videoGenerationNode`），弹出轻量小下拉（默认 `identity`；若用户显式连到 `firstFrame` 专用 handle，则自动标 `first_frame`）或在镜头抽屉「参考图职责」栏中逐项可改（正好与我方 S09 第 3 轮「素材职责与质检门」对应，做到**画布与 S09 双向同步**）。
- **出片装配层确定性校验（在平台/ fork payload 组装时执行）**：
  - 若同一张图（同一 `asset_id` 或同一 `content_sha256`）同时被标了 `identity` 和 `first_frame` ⇒ 触发 `cinedance_assets` 已有的「不双职责」原则处理：默认 `first_frame` 优先并告警，或拒绝并提示作者确认（建议：**非严格首帧模式下拒绝同图兼任两个语义冲突职责，报 `reference_duty_conflict`**）；
  - 若标了 `last_frame` 但缺 `first_frame` ⇒ 直接 fail-closed（短剧 schema 同样规定「尾帧需同时提供首帧」）；
  - 若模型模式声明不支持 `m2v` 却连了 `motion_style` 视频参考（参考前面模型表：Kling 4.5 Preview 不支持 `m2v`）⇒ 在报价前做模型模式预检 `validate_model_mode_compatibility(model_id, refs_by_role)`，在本地/平台给出明确原因而不是发给上游报错。

---

### D3-3 画布内外部素材「可见未采用」镜像与后编辑派生闭环

**设计目标**：落实「素材来源能进画布，但不能把画布上出现等同于平台已采用」。

1. **外部素材落画布的视觉与数据双标识**：
   - 任何通过文件拖入、外部同步（`external_generated`）或 AI 后编辑产生的新节点，进入画布时在 `data` 写入 `assetBinding: { identityId, assetKey, revisionId, approval: "pending", materialSource: "external_generated", provider: "…" }`。
   - 节点卡片角标直接渲染平台回写的 `approval`：`待确认（外部）` / `已确认·未选用` / `✓ 已选用` / `已锁清单`。
   - **同步铁律（D2 不双写）**：画布节点 `data.approval` 只是平台 `AssetRevision.approval` 的**只读投影缓存**；在画布上双击图片或标记 `onCandidateBoard`（我方已有候选板标记）时，**不会直接改库里的 approval**——必须调平台的 `assets/confirm`（带 `approved_by`）/`assets/select` 才会真正生效，再反向刷新画布角标。这样无论用户在画布上怎么拖节点，S08/S09 的 D10 门禁都不会被绕过。
2. **后编辑派生管道（借鉴 `node tool` 的「保留源节点、派生新节点」与 `request-id` 恢复）**：
   - 画布图片节点右键菜单挂「专业后编辑」子菜单：局部重绘（框选矩形）、扩图（四边像素）、三视图、超清、抠图、打光调整（首批精选这几项即可）。
   - 点击后统一走一个前端流程组件 `<deriveTaskDialog>`：
     ① 填参数（矩形坐标在图上框选得到 `{x,y,w,h}`，不让用户手填 JSON）→ ② `mode="plan"` 报价与计划预演（标明执行位置 Locus：本地免费模型 or 外部积分通道）→ ③ 作者确认预算（外部积分显示上限）→ ④ 提交后台作业（幂等 `request_id`）→ ⑤ 产物落盘并注册为平台 D10 候选 → ⑥ 自动在源节点右侧按网格摆位生成**新派生节点**并自动连线（用 D3-1 的原子批事务），源节点与源候选**纹丝不动**。
3. **本地审片拼图（`frames` 思想的自研实现）进镜头墙**：
   - 用本机已有 ffmpeg（项目 `assembly.py` 的 `assembly.tool_exe()` 已解决空壳 ffmpeg 坑）在平台或 fork 本地侧实现纯自研「抽帧拼审片图」接口（`POST /api/film-bridge/shotwall/review-sheet`）：
     - 输入 `run_id` 或指定 `shotIds`、每镜抽帧数（1/3/5 帧）、布局（3 列拼图），用 `ffmpeg -ss <t> -i <clip> -frames:v 1` 抽帧 + Pillow 拼接并在图上画文件名与 `HH:MM:SS:FF` 时间码水印（**加审片用时间码水印不是去除 AI 水印，不冲突**；不裁掉角落原有 AI 标识）；
     - 纯本地零积分；把拼图落盘并把 `artifact_id` 挂到镜头墙 `review_sheet` 类型（若新增 Artifact.type 注意唯一约束 `(run_id,type,path)`），供作者与 Agent 快速浏览 9 镜甚至 60 镜的整体影调、穿帮与跳轴情况，再决定「只返修哪几镜」（与 D1-2 的局部返修联动）。

---

## 5. 域四：更专业的影视制作及生成 Skills 增强

### D4-1 建立三层 Skill 体系分工与「模型能力前置声明」

**现状问题**：项目里现在同时存在三套「Skill / 技能」名词，新加入的 Agent 很容易混淆：
1. `methodology.py` + `config/film/yoko-skills/`：12 个阶段方法论技能包（跟着 S01–S09 固定映射走，`assemble` 进 system 段，带 SHA256 完整性校验）；
2. `skill_catalog.py` + `toonflow/data/skills/film-expert-catalog/`：71 项导演增强目录（作者手动勾选才注入，按 id 从 13 份正文库提取）；
3. fork 插件市场的 Agent Skills（`toonflow/data/skills/` 下的运行技能，给平台通用 Agent 调工具用）。

**深度适配策略：三层各管一段，职责不交叉（写成 `docs/architecture/SKILL-THREE-LAYERS.md` 架构契约，本方案给出核心内容）**

| 层级 | 名称与职责 | 唯一事实源与加载者 | 何时进 prompt / 何时生效 | 安全闸 |
|---|---|---|---|---|
| **L1 阶段方法论层（Methodology）** | 决定「本阶段是干什么的、要交什么格式的稿、遵循什么工作原则」（如 `film-synopsis`） | `config/film/yoko-skills/` + `stage-methodology.json`（`methodology.py`） | 出稿轮（`draft`）与对齐轮（`clarify`）固定进入 system 段 | SHA256 manifest 校验，超限不截断直接失败；12 包之外路径拒读 |
| **L2 专家技法白名单层（Techniques）** | 决定「本阶段用什么具体技法加分」（如某种运镜、某种表演张力技巧）——**可选增强** | `skill_catalog.py` + `film-expert-catalog/` 13 份正文库 | **仅注入作者/经授权勾选白名单里的 id**；未勾选一字不进（红线保留） | 平台按 id 解析正文，拒绝外部传入自由文本；`D2-4` 只让 Agent 推荐 id 走白名单 |
| **L3 生成配方层（Generation Recipes）** | 决定「一个已确认的生成单元/镜头，针对某个具体模型该怎么组装提示词与参数结构」（如 Seedance 多参考五段、局部重绘参数约束、多机位参考图布局规则） | **新建** `config/film/recipes/`（JSON/YAML，纳入 Git/配置版本管理）+ 平台 `recipe_compiler.py`（纯函数） | **不在出文本稿时灌给文本 LLM 当废话，而是在把 S09 已确认单元编译为模型 payload / 提示词时调用**（正好接 `cinedance_compile.py`） | 配方声明 `requires` 能力门；`allowed_fields` 白名单，模型不支持的参数绝不硬塞 |

**L3 配方的 `requires` 能力前置声明（直接吸收即梦 `model_specification` 与常用创作能力的边界思想）**：
每个配方 JSON 显式声明自己的适用条件，编译时平台/ fork 先按目标 Provider 的**已登记能力声明**匹配，不匹配就 fail-closed 或给出替代配方，**不盲目把参数透传给不认它的模型**：
```json
{
  "id": "ref2va.identity_closeup.v1",
  "version": "1.0.0",
  "label": "角色身份多参考近景配方",
  "applies_to": { "modality": "video", "modes": ["m2v", "reference_generation"] },
  "requires": { "min_image_refs": 1, "max_image_refs": 3, "supports_first_frame_with_refs": false },
  "prompt_structure": ["总控与素材职责", "主体身份锁定", "逐时段镜头与动作", "声音", "连续性约束"],
  "param_defaults": { "ratio": "16:9", "resolution": "720p" },
  "param_constraints": { "duration": {"min": 4, "max": 15}, "allowed_resolutions": ["480p", "720p"] }
}
```
- **模型能力声明表**：在 `toonflow/config/providers/` 的通道登记或平台侧模型能力表中维护**具体模型的参数规格**（可从即梦 `model describe` 与本地 H3 工作流节点输入实测整理，标来源与核实日期，**未核实的写 `null` 表示待实测，不猜值**）。平台编译前跑 `check_recipe_compatibility(recipe, model_capability, unit_refs)`，返回 `compatible: bool` 与具体不兼容原因（如「该配方需要 2 张角色参考图，但目标模型当前仅允许 1 张」）。

---

### D4-2 提示词文本与参考图槽位的「确定性绑定表（ReferenceSlotBinding）」编译

**这是解决真实出片「人物错位/换脸/参考图没生效」的专业核心改造**（直接吸收短剧 `{{别名}}` + `references[].usage` + `model_specification` 的工程逻辑）。

**现状隐患**：
- `cinedance_compile.py` 负责把 S09 生成单元编译成 Seedance 2.5 五段 / Seedance 2.0 十二段 / MiniMax H3 五段文本，并在有参考图时引用 `<Picture 1>` / `<Picture 2>`（Ref2VA 六段里的 `Picture 1`、`Picture 2` 编号）。
- 但目前**文本里的编号是模型生成或模板字符串拼出来的，而实际调用模型时传给 API 的图片列表（如 `--image 图1 图2` 或 ComfyUI `image_1/image_2` 槽位）是下游按文件顺序传的**。只要两处排序逻辑不一致、或模型写提示词时把编号写错（比如写了 `<Picture 3>` 实际只有 2 张图）、或者把未采用的图排进去，就会造成「提示词里 `<Picture 1>` 指张三，模型收到的第 1 张图却是李四」。

**深度适配策略：LLM 只写「逻辑引用 Key」，槽位编号与图片顺序由平台确定性绑定**

**① 两阶段编译（LLM 写结构，平台绑物理槽位）**
1. **逻辑引用层（LLM 产出）**：在 `cinedance_compile` 的编译输出 schema 中，要求模型写参考标签时使用逻辑标识（如 `{{ref:asset_12}}` 或 `<Ref asset_key="CHAR-courier">`），**严禁模型自己写 `<Picture 3>` 这种物理序号**。
2. **物理绑定层（平台纯函数 `bind_reference_slots()` 执行，无 LLM 参与）**：
   - 输入：目标通道支持的参考槽位协议（`slot_syntax`: 如 `"<Picture {n}>"` / `"{{ref_{n}}}"` / `"@图片{n}"`）+ 该单元的参考需求列表（逻辑 key + 期望 `usage` 职责）+ 平台从 DB 查到的**已确认且已选用资产真实文件列表**。
   - 按规范顺序（身份参考优先、首帧单独槽位——具体顺序严格对齐目标通道上传参数顺序）生成 `bindings`：
     ```json
     {
       "unit_id": "U04",
       "model_id": "…",
       "slots": [
         { "index": 1, "token": "<Picture 1>", "logical_ref": "CHAR-courier", "asset_id": "…", "revision_id": 41, "content_sha256": "…", "path": "…", "usage": "identity" }
       ],
       "compiled_prompt": "…替换后的最终提示词…",
       "unbound_refs": [],
       "unused_assets": ["PROP-umbrella"],
       "visual_verified": false
     }
     ```
   - **确定性字符串替换**：把 `compiled_prompt` 里的 `{{ref:CHAR-courier}}` 全部替换为对应 `token`（`<Picture 1>`）；替换后用正则扫描全文，检查是否残留任何未替换的逻辑 token 或模型手滑写的游离 `<Picture N>`（若有游离编号且超出 `slots` 数量 ⇒ **fail-closed 报错拒提交**，绝不让编号错位的提示词出网扣费）。
   - **图片列表同源产出**：返回结构里同时给出 `ordered_files: [slot1.path, slot2.path, …]`（按 `index` 升序），**出图/出片执行器只允许读这个数组去喂模型**，保证「文本第 N 个标签 == 模型第 N 张图」100% 一致。
3. **槽位唯一职责校验（与 D3-2 闭环）**：
   - 同一 `asset_id` 默认只能出现在一个逻辑槽位；若首帧模式需要把某张图用作首帧，则它的 `usage="first_frame"` 且**提示词中不再用 `<Picture N>` 把它当身份参考复述**（针对首帧图单独写「首帧构图严格遵循输入首帧」类指令），从机制上执行「角色图负责身份、首帧负责构图，不得含糊双用」。
4. **血缘与审计**：编译结果连同 `slots` 绑定表一起写进出片任务 `Artifact.meta["reference_slots"]`（含每张图的 `revision_id` 与 `sha256`）——事后审片发现脸不对，能立刻查到「这次生成第 1 槽位到底喂的是哪一版图片的 sha256」，而不是翻旧聊天记录猜。

---

### D4-3 S07→S09 跨场造型状态连续性（`stateId` 造型变体与专业角色资产包）

**来源**：短剧 `cast/<角色>.<造型>` 的可读造型版本 key + 角色三视图/多表情宫格工具 + 我方 `asset_manifest` 已有的 `stateId` 字段（`asset_manifest.py` 的 `yoko-assets` 协议里本来就有 `stateId` 与 `scenes`！）。

**现状缺口**：
- `asset_manifest.py` 的 `yoko-assets` 块已解析 `stateId`，但 `cinedance_assets.py` 的 `adopted_assets_with_manifest` 主要按 `asset_id` 匹配清单场次归属，出片选图主要依赖 `ordered_feed_assets`（把已采用角色图排序后全喂）。
- 后果：主角在 E01 前半集穿干净白衬衣（造型 A），后半集淋雨湿透（造型 B）；如果两个造型的图都已选用，模型每次收到全部角色图，**不知道该让这一场用干衣服还是湿衣服**，出现跨镜服装瞬移。

**深度适配策略**：

**① S07 造型状态显式建模（扩展 `asset_manifest.entries[]` 字段，向后兼容）**
- 每个资产条目在现有 `id, label, kind, stateId, scenes, descriptor, prompt` 上明确使用规范：
  - `id`（identity 逻辑 ID）保持稳定，如 `CHAR-courier`；
  - `stateId`（造型状态标识）显式区分，如 `state-clean`（日常干衣）/ `state-rain`（淋雨湿透）；没有变体时默认 `state-default`（**缺省补全在 `asset_manifest` 解析器里做确定性默认值，不强迫老项目迁移数据**）；
  - `scenes`（适用场次/集数列表）明确列出该造型在哪些场次生效。
- **平台 `AssetIdentity` / `AssetRevision`**：同一逻辑角色的不同造型建议通过 `asset_key` 或 `identity.meta` 关联 `base_asset_key`（例如 `asset_key` 存 `CHAR-courier`，`identity.meta["state_id"]` 存造型状态，或 `asset_key` 用 `CHAR-courier.rain` 且 `meta.base_asset_key="CHAR-courier"`——**推荐后者 `asset_key=CHAR-courier.rain` 可读 key**，与短剧 `cast/<角色>.<造型>` 完全一致，因为 `asset_key` 本身在项目内就是身份键，不同造型作为独立 identity 管理选用最干净，同时在 `meta.base_asset_key` 串联角色族）。
- **前端资产库**：同一 `base_asset_key` 的角色卡在 UI 上折叠为一个「角色族」卡片，内页按造型状态分页签展示（日常装 / 雨夜装），每个造型独立走 D10 候选→确认→选用流程（互不顶替选用状态）。

**② S09 按场次精确选图（改 `cinedance_assets` 与 `cinedance` 的引用解析）**
- 在 `adopted_assets_with_manifest(project_id)` 中把清单里的 `stateId` 与 `scenes` 正确合并到每个资产字典（补齐目前 `stateId` 在合并时若丢字段的问题）。
- S09 构建 `shots[]` 时，每个镜头除了 `assetIds` 外，要求标注 `state_refs: [{ "asset_key": "CHAR-courier", "state_id": "state-rain" }]`（或由平台根据 `scene_id` 在该角色 `scenes` 列表中**自动匹配当前场所属的造型状态**作为默认值，减少 LLM 负担）。
- **平台自动兜底规则**：当镜头 `scene_id` 在角色某造型的 `scenes` 中唯一命中 ⇒ 自动选该造型图；若多个造型都声称覆盖该场或都没覆盖 ⇒ 列入 `consistency_check` 警告「角色造型状态未明确」并提示人工选定，**不盲目全塞**。
- 选定造型后，把选中的具体 `asset_id + state_id` 写进 `shots[].assetIds` 和 D4-2 的 `ReferenceSlotBinding` —— 保证 S09 第 3 轮编译出的提示词、参考图槽位与场次造型三者锁定一致。

**③ 角色造型一致性生产工具集（Recipe 化接入 L3 层）**
为 S07 提供几个内置的「造型资产配方」（走 D4-1 L3 配方与 D3-3 后编辑派生管道）：
- **三视图配方**：基于已选定的正面定妆图（`usage="identity"`），生成正/侧/背三视图参考（输出登记为该角色 `stateId` 下的辅助资产 `view_role="three_view"`，注意 `reference_map` 中标记为辅助参考，避免一次喂太多图超模型上限）；
- **造型变体配方**：以已锁定的基础定妆图为参考（`i2i`），明确「只改变服装状态/湿度/战损，保持五官、发型轮廓与体型不变」生成变体候选（进 D10 候选，作者确认后绑定到对应的 `stateId`）；
- **跨场一致性核对项**：在 S06 压力测试或 S09 第 1 轮 `consistency_check` 中增加一条确定性规则检查：「同一角色在不同 `stateId` 切换的场次边界处，是否有剧情依据（如淋雨戏发生在哪两场之间）」，把造型跳变从随机事故变成**剧本里有据可查的设计**。

---

## 6. 实施路线图、文件清单与验收方案

### 6.1 分批实施路线（与四域协同，不搞大爆炸重写）

**P0 批次：安全契约、血缘正道与防覆盖地基（纯工程加固，不改任何既有生成效果默认行为）**

| 子项 | 涉及拓展 | 主要改动文件（新增标 ★） | 关键验收判据（可测、可证） |
|---|---|---|---|
| **P0-1 素材来源正道（`material_source` 元数据 + 外部导入候选闸）** | D1-3、D3-3 | ★`platform/core/film_bridge/external_materials.py`；`assets.py`（**不改** `ORIGIN_CHOICES`）；`assets_api.py`（加可选来源说明与去重命中标识）；`asset_context.py`（included/excluded 证据里展示 `material_source`）；前端 `assetLibrary` / 资产库弹窗加「来源通道」标签 | ① 外部导入图 100% 为 `approval=pending, locked=False`、不建 `AssetSelection`；② `origin` 只取受控三值，无迁移（`makemigrations --check` 通过）；③ 同 hash 重复导入不新增版本行（`dedup_hit=True`）；④ 未 confirm/select 的外部图绝不进入 `S08/S09` `included` 集 |
| **P0-2 S07/S09 上画布改走原子批事务 + `superseded` 防覆盖手改** | D3-1 | ★fork `apps/server/src/routes/workspaces/canvasSyncBatch.ts`（走 `bun run routes` 生成注册）；`web` 侧 `stageAssets.ts` / `stageShots.ts` / `index.vue` 的 `publishStageAssetsToCanvas` 改为调用批事务接口 | ① `dryRun:true` 不写文件且准确报出非法 handle 边；② 传入过期 `expectedFileHash` 返回 409 不覆盖画布文件；③ 用户手改某镜头 `prompt` 后重发 S09 同步，该镜头 `data.prompt` 保持不变且 `syncStatus="superseded"`；④ 幂等重复同步 2 次节点/边数零增长 |
| **P0-3 参考边职责标签与槽位确定性绑定（先落地绑定核心）** | D3-2、D4-2 | `cinedance_assets.py`（补 `state_id` 透传与槽位计划）；★`platform/core/film_bridge/reference_binding.py`；`cinedance_compile.py`（逻辑 key → 平台绑 token）；`stageShots.ts` 写边 `data.reference_role` | ① 给定 2 张已采用图，编译后 `compiled_prompt` 中每个槽位 token 与 `ordered_files` 下标一一对应；② 提示词出现超范围 `<Picture 3>` 或未替换逻辑 key ⇒ 抛错拒编译不扣费；③ `last_frame` 无 `first_frame`、同图兼任冲突职责被明确拦截 |
| **P0-4 Agent 工具 `mode=plan` 预演 + 防 unknown 重提闸** | D2-1、D2-2 | `toonflow/apps/server/src/agent/tools/filmBridge.ts`（`filmStageGenerate/GenerateJob/Revise` 加可选 `mode`）；平台 `generation.py` / `generation_jobs.py` 增加计划构造器（纯函数）；外部 CLI 调用封装 ★`cliSubprocessRunner.ts`（安全五闸） | ① 默认不传 `mode` 的行为与当前逐字一致（既有回归全过）；② `mode="plan"` 全程 0 LLM 调用、0 Artifact 新增、返回 `unverified` 非空数组；③ 同一幂等键上一单为 `unknown_pending_verify` 时再次 `execute` 被工具层直接拒绝并返回查询指引；④ `--yes` 等无上限参数被 runner 黑名单拦截 |

**P1 批次：局部返修、造型连续性、白模闭环与技能推荐（显著提升生产可控性与专业度）**

| 子项 | 涉及拓展 | 主要改动文件 | 关键验收判据 |
|---|---|---|---|
| **P1-1 定向局部返修（`revise-items`）与用户原文锚点** | D1-2 | ★`revision_items.py`；`urls.py` + fork 代理路由 + ★`reviseItems.ts`；前端审阅弹窗「只返修选中镜/场」入口；`stages.py` 或独立守卫函数 | ① 对 10 镜中的 2 镜返修，落库新稿里其余 **8 镜 JSON 与旧稿逐字节一致**；② 用户锁定的台词/总时长超出容差时输出 `anchor_conflicts` 建议清单而不静默删用户台词；③ 新稿为草稿不自动锁，版本对比默认高亮返修项 |
| **P1-2 角色造型状态 `stateId` 连续性** | D4-3、D4-1 | `asset_manifest.py`（缺省 `state-default` 补齐）；`cinedance_assets.py`（按 `scene_id` 匹配 `state_id`）；`cinedance.py`（`consistency_check` 加造型边界提示）；前端资产族分页签 | ① 角色两套造型分别绑定不同场次时，各场镜头选中的 `revision_id` 只对应本场造型；② 未指定造型的旧稿自动补 `state-default` 且老测试全过；③ 场次造型多义时给出明确警告并允许人工选定 |
| **P1-3 宿主任务工单 `HostTaskTicket` 与白模确定性编译** | D2-3、D1-4 | ★`platform/core/film_bridge/host_tasks.py` + `previz_bridge.py`；`previz.py` 回执扩展；`trumanMap` 声明式操作执行接口（`sceneOps`）；前端预演页工单轮询与回执 | ① S09 锁稿生成的场景计划导入 `trumanMap` 后对象数量/相机轨道一致且不需 LLM 重猜；② 渲染未完成前平台状态为 `dispatched_to_host`，不产生视频 Artifact；③ 宿主渲染 MP4 落盘后 sha256 与 S09 hash 绑定，产物分类为 Preview 而非 Final |
| **P1-4 `reference_memory` 会话记忆 + Skill 检索推荐入白名单** | D2-4 | `agent_state.py`；`skills_api.py` / `urls.py`（只读技能检索）；`filmBridge.ts` 新增 `filmSkillSearch` 并扩展 `filmAgentCheckpoint`；`generation.py` 的 `_reference_memory_block` | ① 未勾选/未确认白名单时 `reference_memory` 与技能均一字不进 prompt（注入用例验证）；② Agent 推荐的技能未经确认不会进入 `agent_skill_selection`；③ 记忆条目与锁稿冲突时锁稿优先且提示差异 |
| **P1-5 本地零积分审片拼图与四级质量阶梯标注** | D1-1、D3-3 | `shotwall.py` / `shotwall_api.py`（`review-sheet`）；`artifact_meta` 写 `output_stage_tier`（默认补齐不影响旧数据）；前端镜头墙审片弹窗 | ① 对 9 镜真实视频生成带时间码拼图，耗时本地秒级完成且 0 云端扣费，原视频不动、AI 角标未裁；② `preview` 产物进 R8 正式 Final 仍被平台拒绝（`r8_final` 规则不破） |

**P2 批次：分支多方案、精细失效与 L3 配方库规模化（体验升级，须负责人先拍板口径）**

- **P2-1 多方案分支草稿 `branch_key`**（D1-4）：分支互不影响主线 `CreativeLock`，方案对比页签可横向 diff，`promote` 走既有锁稿 CAS。
- **P2-2 两档失效 `param_stale`**（D1-4）：**前置条件——负责人书面确认「改画幅/分辨率不判文本阶段锁稿失效」这一口径变更**；未签字前维持现有 `propagate_stale` 行为一字不动。实现后用 pytest 证明剧情类变更 100% 仍触发硬阻断。
- **P2-3 L3 配方库与画布右键后编辑全套**（D4-1、D3-3）：补齐 `config/film/recipes/` 首批 10 个模型配方（本地 H3、Seedance 系、超清/局部重绘/扩图等），并在画布镜头卡与图片卡挂统一 `<deriveTaskDialog>`。

### 6.2 回归基线与测试纪律（必须遵守）

- **平台**：改完跑 `cd platform; .\.venv\Scripts\python.exe manage.py test` 与 `pytest platform/core/film_bridge/tests/ -q`（当前基线 565 passed / 2 skipped，跑前实测确认最新基线）；`manage.py makemigrations --check --dry-run` 必须为 `No changes detected`（验证 H1 零迁移）。
- **fork 规范**：
  - 新增路由文件**一接口一文件、小驼峰命名**（如 `syncBatch.ts`），跑 `bun run routes` 再生 `router.ts`，**绝不手改 `router.ts`**；
  - 文件操作统一用 `@toonflow/file` 的 `writeAtomic`；前端工作区文件统一用 `useWorkspaceFiles`；
  - **不在项目代码内新增 `.test.ts` / `check*.ts` 测试模块**（fork AGENTS.md 硬规定）——fork 侧验证用真实 HTTP 调用、构建（`bun run build`）与类型检查（`vue-tsc --noEmit -p tsconfig.json`，允许上游 `.hutch/` 基线 1 条，零新增）；需要写验证脚本时用一次性 Python 脚本放 `output/tmp/` 跑完清理，证据 JSON 与截图存 `output/verification/`。
- **真实付费验证纪律**：涉及外部积分渠道（即梦/WorkBuddy 生图等）的任何 `execute` 级验收，先用 `mode="plan"` 验证计划正确，再**向负责人报清预计积分上限并拿到单次批准后**才真跑一次最小样本，保留报价与实扣回执。

---

## 7. 边界与红线约束总表（本方案全程不可突破）

| # | 红线 | 在本方案中的具体落点保护 |
|---|---|---|
| **R1** | **H1 零新增库表与只增不改** | 所有状态扩展（`material_source`、`state_id`、`variants`、`reference_memory`、`host_task_tickets`）一律落既有模型的 `meta` JSON、新配置文件或新 Artifact 行；绝不修改 `AssetRevision.ORIGIN_CHOICES`（外部来源写 `meta.material_source`）；纠错用新版本补正 |
| **R2** | **锁稿唯一与人工闸门（D10 / N6 / Y2）** | 多方案分支不碰唯一 `CreativeLock`；局部返修产物仍是未锁草稿；外部素材（含本地模型、外部 CLI、白模参考图回流）100% 以 `pending` 候选入资产库；正片发布仍需 `Decision(gate="N6", approved_by=…)`；Agent 无代签权限 |
| **R3** | **未勾选零上下文与防提示词注入** | Skill 新增推荐机制**只传 id 走白名单**，外部 Skill 正文或 `reference_memory` 自由文本绝不绕过平台解析；`reference_memory` 与 `user_fact_anchors` 仅收录作者确认事实且与锁稿冲突时锁稿优先；白名单未经确认保持逐字不变 |
| **R4** | **Preview 不冒充 Final 与四级产物诚实标注** | `spec` / `previz_video` / `draft_video` / `stitched_preview` 均归 Preview 类；宿主渲染未完成前返回 `dispatched_to_host` 工单态而非成功；降级只出规格必须显式告知用户「仅规格未渲染」；`r8_final.py` 的 Final 门禁不放宽 |
| **R5** | **Q4 不自动切付费与受控子进程调用** | 本地模型与外部云端模型严格走「素材导入」互通，互不自动改道；外部工具/CLI 一律在 fork 侧经受控子进程 + JSON envelope 调用（白名单、禁 shell 拼接、禁 `--yes`、显式 `--credit-ceiling`、杀树后按原 ID 只查不重提），**平台与 Agent 不裸拼外部私有 HTTP 请求** |
| **R6** | **模型能力边界诚实** | 不宣称平台内部支持任意第三方私有模型即插即用；模型可用性区分「目录可见」与「实测生成」；L3 配方的 `requires` 参数必须核对通道能力声明，未实测参数标 `null`（待实测）不猜值 |
| **R7** | **AI 水印合规与肖像/版权** | 外部素材导入须带权利与 AI 标识确认；本地审片拼图、剪辑合成与 R8 成片**不抹除、不裁切原素材角落的「AI生成」标识**，并按法规保留显式 AI 生成声明；真人肖像/IP 限制在 `rights.py` 与各 Recipe 持续生效 |
| **R8** | **第三方闭源与私有协议边界** | 若调外部官方 CLI（如即梦/WorkBuddy），只通过其公开命令行参数与 JSON 输出交互；不反编译复制其代码分发、不抓包伪造 `X-Tt-Cli-*` 私有头；随产品分发其二进制前必须取得授权（默认让用户自装） |

---

*本方案是 `docs/reference/JIMENG-CLI-REPLICATION-PLAN.md` §5.2 的深度拓展版，二者配合阅读：前者提供即梦原始能力与边界事实依据，本文提供映射到本项目四域的具体工程策略与实施路线。*
