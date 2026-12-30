# 来源与许可映射（P3-08 · 安全/权利 owner）

> **交付物**：`docs/reference/SOURCE-LICENSE-MAP.md` —— P3-08 派工单 §4.6 指定的「来源与许可映射」。
> **性质**：**映射表**，不新增权利判定、不改写任何既有台账。
> **上游既有台账（本文只读引用，不修改）**：
> `docs/legal/ASSET-BOM.csv`（64 行资产权利判定）·
> `docs/legal/SKILL-SOURCE-LEDGER.md`（71 技能 + 色卡条目级登记）·
> `docs/legal/BASELINE-LICENSE.md` + `SBOM.csv`（Toonflow 基线与 109 项第三方依赖）·
> `docs/legal/HIGGSFIELD-LICENSE.md`（D14 许可证据）·
> `docs/legal/MEMBERSHIP-BOUNDARY.md` · `docs/legal/PLUGIN-OPEN-PREREQ.md`。
> **下游消费**：P3-08 总账 `docs/reference/YOKO-FEATURE-MAP.md`（许可/授权列）·
> P5-01 / P5-02（71 技能与色卡全量覆盖）· **P6 发布合规口径（零未登记/未授权项）**。
>
> **口径变更（2026-12-06，负责人确认）**：洋子工作台为**已授权的主要复刻参考**，
> 原「实现者不可见 `stable/`、不装 REA、原始产物不得进入实现环境」等净室限制**已解除**。
> 本表按现行口径登记；**授权复刻不豁免**来源登记、第三方许可、P2 证据契约、
> D10 人工批准、安全与付费边界。

---

## 0. 一句话结论

> **五类来源全部有据可查**：自撰（MIT）／Toonflow 继承（MIT + 109 项依赖逐项归属）／
> 洋子工作台（`PROPRIETARY（洋子专有·负责人授权）`，`distributable`，62/64 行 APPROVED）／
> Higgs Field（MIT，固定 commit）／第三方素材（Blender CC-BY、Noto OFL-1.1 等，随素材登记）。
> **剩余 2 行为 D6 降级占位**（自制中性替代物，`allowed_use=placeholder`，不含洋子像素）——
> **不是未授权项**，但**不得**在 P6 发布物中宣称为洋子原物。

---

## 1. 来源类别与总口径

| # | 来源类别 | 许可 / 授权 | 登记载体 | 引用边界 | 本项目状态 |
|---|---|---|---|---|---|
| **S1** | **自撰**（本项目团队产物） | MIT | `ASSET-BOM.csv`（`source=自撰`，5 行）· `ASSET-BOM.csv` D6 占位（2 行） | 无限制，随仓许可分发 | 已登记 |
| **S2** | **Toonflow 上游继承** | **MIT**（仓库级 `spdx_id=MIT`） | `BASELINE-LICENSE.md` · `SBOM.csv`（109 项第三方依赖逐项归属） | MIT 全文随分发保留 | 已登记（基线 `v2.0.12` → commit `2112d7cd65374d11ce67f64790705618c261f597`） |
| **S3** | **洋子工作台（授权复刻）** | `PROPRIETARY（洋子专有·负责人授权）` | `ASSET-BOM.csv`（**31 行**）· `SKILL-SOURCE-LEDGER.md`（71 条 + 色卡） | 仅限**负责人授权范围内**的复刻与构建；不主张所有权 | 已登记（2026-12-03 负责人裁决：可用、免「禁止分发」） |
| **S4** | **Higgs Field** | **MIT**（Copyright (c) 2026 Higgsfield AI） | `HIGGSFIELD-LICENSE.md`（LICENSE 原文 + SHA256 `9da656d6…`） | **固定 commit `27000402070db19d958789d05b3b52b6f4718d7c`、`VERSION 0.14.0`**；**不含商标资产**（logo/icon 仍 `do-not-distribute`） | 已登记（D14 闸门通过，无需回落自撰） |
| **S5** | **第三方素材**（随素材登记） | CC-BY / CC-BY-SA / OFL-1.1 / CC0 / MIT（版权）· 商标权保留 | `ASSET-BOM.csv`（12 行） | 逐条按其许可条款署名与标注 | 已登记 |

### 1.1 `ASSET-BOM.csv` 实测分布（64 行 × 14 列，2026-12-07 主控复核）

| 维度 | 分布 |
|---|---|
| `license` | `MIT` 21 · `PROPRIETARY（洋子专有·负责人授权）` 31 · `CC-BY` 6 · `OFL-1.1` 2 · `MIT（版权）·商标权保留（负责人确认使用）` 2 · `CC-BY-SA` 1 · `CC0` 1 |
| `review_status` | `APPROVED` **62** · `FALLBACK_PLACEHOLDER` **2** |
| `allowed_use` | `distributable` **62** · `placeholder` **2** |
| `asset_type` | `doc` 28 · `image` 16 · `logo` 4 · `license` 4 · `html`/`js`/`css` 各 2/2/1 · `icon-set` 1 · `video` 2 · `font` 2 · `image-set` 2 |
| `platform/core/film_bridge/assembly.py`（P5-08） | `L-SELF` | —— | 随仓 | 镜头墙拼接（只排已有视频，PreviewMP4 不冒充 Final） |
| `platform/core/film_bridge/davinci_export.py`（P6-02） | `L-SELF` | —— | 随仓 | DaVinci 可导入的 FCP7 XML 导出 |
| `platform/core/film_bridge/assembly_api.py` | `L-SELF` | —— | 随仓 | 拼接/导出 HTTP 出口 |
| `platform/core/film_bridge/workspace_mapping.py`（P5-09） | `L-SELF` | —— | 随仓 | 上游媒体/资产工作区映射（平台侧权威，上游只读；复用 P5-00-A 资产事实） |
| `platform/core/film_bridge/workspace_api.py` | `L-SELF` | —— | 随仓 | 工作区映射与单资产解析的只读 HTTP 出口 |
| `platform/core/film_bridge/r8_final.py`（A4 / U6(R8) / N6） | `L-SELF` | —— | 随仓 | R8 正式 2K 拼回 + N6 发布批准 + Final 产物/回执 |
| `platform/core/film_bridge/r8_api.py` | `L-SELF` | —— | 随仓 | R8 正式拼回的 HTTP 出口 |
| `platform/core/film_bridge/tests/test_fb_p508_assembly.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `platform/core/film_bridge/tests/test_fb_gpu_holder.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `toonflow/apps/server/src/utils/media/localComfyui.ts`（T3） | `L-SELF` | —— | 2026-12-09 负责人确认 | 本地 ComfyUI 媒体 provider 源码模板（无密钥、只走本地算力） |
| `toonflow/apps/server/src/routes/providers/media/installLocalComfyui.ts` | `L-SELF` | —— | 2026-12-09 负责人确认 | 幂等安装/更新本地 provider |
| `platform/core/film_bridge/tests/test_fb_p601_per_shot_prompt.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位**（逐镜提示词必须不同） |
| `platform/core/film_bridge/cmx3600_export.py`（U2 · P6-02 扩展） | `L-SELF` | —— | 2026-12-10 负责人定案 | CMX3600 EDL 导出；**格式口径复用** Toonflow trumanMap `shotList.ts::createEdl`（MIT fork 内自撰代码，仅复刻行为），实现自撰；轨道列扩为 `AV`（本项目样片含音轨） |
| `platform/core/film_bridge/tests/test_fb_p602_cmx3600.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位**（双格式同批产出 + 独立验证器闭环） |
| `scripts/verify_export_formats.py` | `L-SELF` | —— | 2026-12-10 负责人定案 | **独立**导出格式验证器（不复用任何生成器代码；XML/EDL 解析、时间码换算、ffprobe 测帧全部独立实现，三方交叉核对） |
| `toonflow/apps/server/src/utils/media/minimax.ts`（U3） | `L-SELF` | —— | 2026-12-10 负责人定案 | MiniMax OpenAI 兼容对话调用（M3.1-Flash）；API key 仅从 `MINIMAX_API_KEY` 环境变量读取（用户注入），不写入代码/文档/日志 |
| `toonflow/apps/server/src/routes/filmBridge/previz/generateScene.ts`（U3） | `L-SELF` | —— | 2026-12-10 负责人定案 | 一句话搭景 AI authoring（MiniMax 生成 Kiln 程序 → 本地 kiln validate/render，离线渲染无密钥）；Toonflow 自带 agent 路径**保持不变** |
| `platform/config/film/palettes/palettes.json`（P5-02 / Y10） | `L-SELF` | —— | 2026-12-13 负责人定案 | 导演风格与色卡清单（**中性自撰**，不使用真实导演姓名/肖像以规避肖像权与姓名权；**不承诺数量**，不写 200 套）；含 catalog_version/版本/许可块/source_category |
| `platform/config/film/palettes/schema.json` | `L-SELF` | —— | 随仓 | 色卡清单 JSON Schema（id 唯一 / SemVer / 必填字段） |
| `platform/core/film_bridge/palettes.py`（P5-02） | `L-SELF` | —— | 2026-12-13 负责人定案 | 色卡加载+schema 校验、多选冲突检测（fail-closed）、manifest/payload 注入留 hash（复用 constraints/manifest 通道）、自定义导入只解析不执行 |
| `platform/core/film_bridge/palettes_api.py` | `L-SELF` | —— | 随仓 | 色卡 HTTP 出口（list/select/import） |
| `platform/core/film_bridge/tests/test_fb_p502_palettes.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位**（schema/冲突/注入 hash/导入隔离） |
| `toonflow/apps/server/src/agent/tools/mcpManifest.ts`（T-07 / P5-06） | `L-SELF` | —— | 2026-12-14 计划 T-07 | MCP 远端工具 manifest 派生（**缺注解从严按写操作+人工审批**；readOnly/destructive/idempotent 注解映射）+ 统一强制层接入（与本地工具同口径：超时/审批/审计/脱敏） |
| `toonflow/apps/server/src/agent/a2a/audit.ts`（T-07） | `L-SELF` | —— | 随仓 | A2A 任务级审计（与工具同一 JSONL 口径；任务正文截断 200 + 按键名/值形态脱敏） |
| `toonflow/apps/server/src/agent/a2a/index.ts`（T-07 改动） | `L-MIT`（改） | —— | 上游 MIT 文件增量修改 | 在 execute 路径接入任务审计（started/ok/failed/cancelled），不改协议行为 |
| `toonflow/apps/server/src/utils/workspacePresence.ts`（T-07） | `L-SELF` | —— | 2026-12-14 计划 T-07 | 跨窗口冲突检测（心跳登记 + 30s TTL 过期；**只读提示，不做自动合并**） |
| `toonflow/apps/server/src/routes/workspaces/presence.ts`（T-07） | `L-SELF` | —— | 随仓 | presence HTTP 出口（本机请求守卫；目录为不透明冲突键，不碰文件系统） |
| `toonflow/apps/server/src/utils/mcp/servers.ts`（T-07 改动） | `L-MIT`（改） | —— | 上游 MIT 文件增量修改 | 工具定义附带服务器名与 MCP 注解，供 manifest 派生（不改连接行为） |
| `toonflow/apps/server/src/agent/tools/index.ts`（T-07 改动） | `L-MIT`（改） | —— | 上游 MIT 文件增量修改 | MCP 工具统一过 manifest 强制层（此前裸露追加） |
| `toonflow/apps/server/tests/t5_enforcement_check.ts`（T-07 验收） | `L-SELF` | —— | 随仓 | 测试正文为**自撰**（12 用例：审批/越权/注入/脱敏/超时/取消/重放/A2A 审计）；MCP 服务端为本地 mock 如实标注 |
| `toonflow/apps/web/src/features/originalWorkbench/index.vue`（T-07 改动） | `L-MIT`（改） | —— | 上游 MIT 文件增量修改 | 跨窗口冲突横幅 + presence 心跳（提示级，不打断主流程） |
| `toonflow/config/providers/registry.json`（P5-05 / Y16/T4） | `L-SELF` | —— | 2026-12-14 负责人定案 | 统一 Provider/CLI 注册表（能力/secret_ref/预算/四态/安装指引）；WorkBuddy CLI 对齐已实现、真实调用受沙箱 reg 黑名单阻断如实标注；Google/Codex 为预留位 |
| `toonflow/apps/server/src/utils/providers/registry.ts`（P5-05） | `L-SELF` | —— | 随仓 | 注册表加载 + schema + 存在性探测（只查存在性不读密钥值）+ 四态矩阵（声明态+当前环境附注） |
| `toonflow/apps/server/src/utils/providers/workbuddyCli.ts`（P5-05） | `L-SELF` | —— | 随仓 | WorkBuddy CLI 适配器（headless JSON 契约/超时/取消/重复订单拦截/台账脱敏/**不自动切付费**） |
| `toonflow/apps/server/src/routes/providers/matrix.ts`、`probe.ts`（P5-05） | `L-SELF` | —— | 随仓 | 四态矩阵与单通道探测的只读 HTTP 出口 |
| `toonflow/apps/server/tests/t13_provider_matrix_check.ts`、`mock_workbuddy_cli.mjs`（P5-05 验收） | `L-SELF` | —— | 随仓 | 测试正文为**自撰**（13 用例）；mock 如实标注 |
| `platform/core/film_bridge/skill_catalog.py`（P5-01 / T-11） | `L-SELF` | —— | 2026-12-14 负责人定案 | 71 项目录解析 + 按 id 解析正文（零上下文保证）+ 逐阶段注入段装配 + 载荷 hash |
| `platform/core/film_bridge/skills_api.py`、`tests/test_fb_p501_skills.py`（P5-01） | `L-SELF` | —— | 随仓 | 技能勾选 HTTP 出口与 10 条自撰用例 |
| `platform/core/film_bridge/backup_restore.py`（P6-04 新增） | `L-SELF` | —— | 随仓 | 内容寻址备份 + sha256 校验恢复（只写独立目录、不覆盖既有文件）+ reconciler（missing_file / duplicate_version / stale_attempt 三类问题**只报告不自动改**） |
| `platform/core/film_bridge/tests/test_fb_p604_backup.py`（P6-04） | `L-SELF` | —— | 随仓 | 8 条自撰用例（RPO=0 / RTO / 幂等 / 损坏拒恢复 / reconciler） |
| `output/verification/p6_03/p603_perf_bench.py`、`p6_04/p604_restore_drill.py`、`p6_05/p605_merge_regression.py`（Stage 6 验收） | `L-SELF` | —— | 随仓 | 自撰实测脚本（性能六闸 / 真实备份恢复演练 / 合并回归闸） |
| `docs/upstream/P6-05_合并差异登记.md`（P6-05） | `L-SELF` | —— | 随仓 | 上游合并差异登记（冲突 2 处处置 + 类型适配 6 项 + 回归对照 + 遗留 6 项） |
| `platform/core/film_bridge/agent_state.py`、`workbench_api.py`、`generation.py`（P5-01 改动） | `L-SELF`（改） | —— | 本项目自研文件增量修改 | `agent_skill_selection` 白名单 key（只增）+ 只读接口 + 出稿提示词注入技能段（未勾选逐字不变） |
| `toonflow/apps/server/src/routes/filmBridge/skills/{catalog,selection,injectPreview}.ts`（P5-01） | `L-SELF` | —— | 随仓 | 技能端点 fork 代理 |
| `toonflow/apps/server/src/routes/filmBridge/workbench/agentStateSave.ts`（T-12 改动） | `L-MIT`（改） | —— | 上游 MIT 文件增量修改 | 白名单补 agent_knowledge/agent_skill_selection 透传（修补过期缺口，双层 fail-closed 不变） |
| `toonflow/apps/server/src/routes/filmBridge/palettes/{list,select,import}.ts` | `L-SELF` | —— | 随仓 | 色卡 fork 代理路由（一接口一文件） |
| `toonflow/apps/server/src/routes/agent/logs.ts`（P5-11 / Y17） | `L-SELF` | —— | 2026-12-13 负责人定案 | 中文日志端点（读工作区审计 jsonl，中文原因+恢复建议；**复用** `agent/audit.ts` 的 `redactAuditValue`/`redactAuditArgs` 打码，不另写第二套） |
| `toonflow/apps/web/src/features/originalWorkbench/index.vue`（P5-02/P5-11 面板） | `L-SELF` | —— | 2026-12-13 负责人定案 | 「导演风格与色卡」面板（多选+冲突提示+自定义导入只解析不执行）与「日志」面板（中文列表+复制已打码文本+重复扣费提示+防连点） |

### 1.2 两条占位行（D6 降级路径，**非未授权项**）

| `asset_id` | 路径 | 性质 | P6 口径 |
|---|---|---|---|
| `AST-6a88e4b4` | `platform/core/static/brand/mark-placeholder.svg` | 自制/中性 Logo 占位 —— 不复制洋子标识造型、不使用其配色与字形 | **不得**宣称为洋子 Logo |
| `AST-523b6d22` | `platform/core/static/brand/media-placeholder-set/` | 替代洋子官方影片/二维码/公示图的**自制中性占位图集**，不含任何洋子媒体像素 | **不得**宣称为洋子原媒体 |

> 依据：`[R]` **D6 降级路径** —— 未取得洋子 Logo 明确授权前用自制中性替代物。
> **这是「主动降级」而非「缺登记」**：P6 的「零未登记/未授权项」口径**成立**，
> 但发布物必须保留占位标识，不得以占位冒充授权原件。

---

## 2. 与参考功能总账（Y1–Y18）的许可映射

> 总账 `docs/reference/YOKO-FEATURE-MAP.md` 的「许可/授权」列引用本表 §3 的 `license_ref` 代号。
> **状态枚举**（只用这六个）：`fork继承 / 授权复刻 / 适配 / 差异实现 / 不做 / 未验证`。

| `license_ref` | 指向 | 适用对象 | 授权依据 |
|---|---|---|---|
| `L-SELF` | 自撰，MIT | 平台自有代码、自有静态产物、自制占位 | 随仓许可 |
| `L-TOONFLOW-MIT` | Toonflow 上游，MIT | 画布（`@vue-flow/core` 等）、桌面壳、工作台骨架 | `BASELINE-LICENSE.md` §1（基线 `v2.0.12`） |
| `L-TOONFLOW-SBOM` | Toonflow 第三方依赖，109 项逐项 | 前端依赖树 | `SBOM.csv`（逐项版本/作用域包/许可标识/证据链接） |
| `L-YOKO-AUTH` | 洋子专有，`PROPRIETARY（洋子专有·负责人授权）` | Y1–Y18 中标注「授权复刻」的功能与素材 | 2026-12-03 负责人裁决 + 2026-12-06 授权复刻确认 |
| `L-YOKO-PUBLIC` | 洋子公开手册 `[M]`（引用其**公开描述**） | 71 技能条目名/用途、阶段时机标注 | 手册公开内容；`ASSET-BOM.csv` 行 `license=PROPRIETARY`、`allowed_use=distributable`、`APPROVED` |
| `L-HIGGS-MIT` | Higgs Field，MIT（固定 commit） | 技能正文的**上游可引用部分** | `HIGGSFIELD-LICENSE.md`（D14 通过） |
| `L-THIRD-PARTY` | 第三方素材逐条许可 | Blender 缩略（CC-BY）· Noto CJK（OFL-1.1）· 其他 | `ASSET-BOM.csv` 逐行 |

### 2.1 Y1–Y18 的许可归属（摘要，逐项明细见总账）

| 功能 ID | 名称 | 许可/授权 | 备注 |
|---|---|---|---|
| Y1 | 九阶段主链 | `L-YOKO-AUTH`（行为语义） + `L-SELF`（实现） | 本项目实现为自撰，仅复刻**行为** |
| Y2 | 绿勾锁稿 | `L-YOKO-AUTH` | 对接 P3-02；锁稿边界为本项目自定（见 BC-001） |
| Y3 | 历史版本与切回 | `L-YOKO-AUTH` | P5 阶段 |
| Y4 | 三档合作档位 | `L-YOKO-AUTH` | BC-003；**切档不丢稿**与本项目锁稿边界的差异必须写清 |
| Y5 | 两种工作模式 | `L-YOKO-AUTH` | BC-003 |
| Y6 | 本步需求 | `L-YOKO-AUTH` | — |
| Y7 | 作品路线 | `L-YOKO-AUTH` | — |
| Y8 | 剧本知识库联合写稿 | `L-YOKO-AUTH` | 对接 P5-03 + P2-03 知识版本 |
| Y9 | 71 项导演技能 | `L-YOKO-PUBLIC`（编号与功能分类＝结构事实） + `L-SELF`（**名称/用途/正文自撰**） | **逐条**登记见 `SKILL-SOURCE-LEDGER.md` §3 —— **2026-12-13 已回填 71 行，全部 `implemented`**；正文落位 `toonflow/data/skills/film-expert-catalog/references/library/<分类>.md#<编号>`（含 SHA256）。**实现口径严于原计划**：连目录措辞也未沿用参考实现 |
| Y10 | 导演色卡 | `L-YOKO-AUTH`（LIRA 专有层） + `L-HIGGS-MIT` | **U1 缺口**：200 位导演逐条清单等**无公开来源**，P5-02 不得承诺数量（见总账 §缺口表 U1） |
| Y11 | 本剧资产库（首图自动候选 + 人工锁） | `L-SELF` + `L-YOKO-AUTH`（行为） | **D10 口径**：首图自动候选标 `SYSTEM_AUTO`，人工锁需显式确认；不得伪装用户批准（BC-005） |
| Y12 | 全屏项目画布 | `L-TOONFLOW-MIT`（画布运行时） + `L-SELF`（宿主） | 已实测，见 `docs/architecture/CANVAS-CONTRACT.md` |
| Y13 | 空间预演 / 3D 导演台 | `L-TOONFLOW-MIT` | — |
| Y14 | 分镜视频墙与多轨剪辑时间线 | `L-TOONFLOW-MIT` | — |
| Y15 | 站内 Agent 协作助手 | `L-TOONFLOW-MIT` | — |
| Y16 | 模型通道与 CLI 适配 | `L-TOONFLOW-MIT` | — |
| Y17 | 日志自查与密钥打码 | `L-SELF` | 本项目自研能力，非复刻 |
| Y18 | 已有剧本/已有资产起步 | `L-SELF` + `L-YOKO-AUTH`（入口行为） | 对应 T1 brief / 已有资产入口 |

### 2.2 Toonflow 继承能力（`fork 继承`）的许可

全部 `fork 继承` 项归 `L-TOONFLOW-MIT`；其**运行时第三方依赖**归 `L-TOONFLOW-SBOM`。
逐项清单见 `docs/reference/TOONFLOW-INHERITANCE.md` 与 `docs/legal/SBOM.csv`。

**补丁的许可处理**：`toonflow/patches/` 下 4 个补丁（`vueFlowCore.patch` 63,712 B ·
`vueFlowMinimap.patch` 7,715 B · `piCodingAgent.patch` 11,463 B · `piAgentCore.patch` 5,470 B）
是对 **MIT 上游**的本地修改 → **修改后仍按 MIT 分发**，须随分发保留 MIT 原文与变更说明。
（`vueFlowCore.patch` 的字节级等同性由 P3-10 的 RC-13/RC-14/RC-15 持续回归。）

---

## 3. T1 / T5 接口的来源与许可

| 对象 | 来源 | 许可 | 登记/证据 |
|---|---|---|---|
| T1 brief（用户一句话 / T1 brief / 已有剧本 / 已有资产） | **用户输入** | 用户自有 | 不外发、不入仓；仅作输入 |
| 参考片 / 抽帧 / 拆解结果 | 客户提供或公开来源 | 随片提供方授权 | 登记在 `ASSET-BOM.csv` 或随片说明 |
| 拆解产物（`film-lira-assets/references/*.md` 等） | **自撰**方法 + 授权输入 | `L-SELF` + `L-YOKO-AUTH` | `ASSET-BOM.csv` 已登记 |
| T5 R0–R8 / worker / Decision / Attempt / Outbox | **自撰**（本项目 T5 拆解链） | `L-SELF` | 本仓库 `platform/core/` |
| **D2 不双写** | 创作态归 Toonflow，证据/正式生产归 Django；桥接只做映射 | — | 两侧**均不复制**对方产物 → 许可上不产生双重授权义务 |

---

## 4. 行为卡的 `license_ref` 口径

首批 5 张卡（BC-001…BC-005）的 `license_ref` 现行写法为：

> 参考侧行为描述 `PROPRIETARY（洋子专有·负责人授权）`；本项目实现为自撰

**该写法与本表一致**，并对应 §2.1 的 `L-YOKO-AUTH` + `L-SELF`。
**首批 5 张仍为「待签字 · 参考草案」，不得标记已签或已验收。**
签字台账见 `spec/behavior-cards/cards/SIGN-OFF-LOG.md`（**首批 0 张已签**）。

---

## 5. 未决项与「不豁免」清单

| # | 事项 | 状态 | 归属 |
|---|---|---|---|
| R1 | **U1 色卡缺口**：200 位导演逐条清单、10 大分类其余 6 项、每张色卡参数、色卡与肖像对应关系**均无公开来源** | P5-02 **不得承诺数量**；许可待定 | 参考复刻内容 owner |
| R2 | **Higgs Field 商标**：MIT 只覆盖版权，logo/icon 仍 `do-not-distribute` | 引用时**只用正文/代码**，不带商标资产 | 安全/权利 owner |
| R3 | **`SKILL-SOURCE-LEDGER.md` 的 71 条 `version` / `body_ref` / `similarity_review` / `test`** 仍为模板占位 | P5-01 实现后逐条回填 | 参考复刻内容 owner |
| R4 | **手册路径差异**：`[BOM]` 登记 `docs/manual/…`，实际副本在工作区根目录；两者**未做逐字节比对** | 待比对 | 参考复刻内容 owner |
| R5 | **2 条 D6 占位** | 已在台账登记；P6 发布物须保留占位标识 | 安全/权利 owner |
| R6 | **`docs/legal/README.md` §3 构建强制调用点**（`tools/legal/asset_bom_check.py`）在 CI 里的实际生效状态 | 待与 P6 发布流水线核对 | 运维/发布 owner |

**授权复刻不豁免**：来源登记 · 第三方许可 · P2 证据契约 · **D10 人工批准** · 安全与付费边界。
**P6 合规口径 = 零未登记/未授权项** —— 依据 §1.1 的 `APPROVED 62 + 占位 2`，当前**成立**。

---

## 6. 复现命令

```powershell
# 资产权利分布（本文 §1.1）
cd C:\AI\Ai_Agent\AI自媒体赛道
python -c "import csv,collections;rows=list(csv.DictReader(open('docs/legal/ASSET-BOM.csv',encoding='utf-8-sig')));print(len(rows));print(collections.Counter(r['license'] for r in rows));print(collections.Counter(r['review_status'] for r in rows))"

# 机器可读闸门结果
python tools/legal/asset_bom_check.py --bom docs/legal/ASSET-BOM.csv --out output/verification/asset_bom_check.json
```

> 本文所列计数为 **2026-12-07 主控实测**；既有台账内容由各 owner 维护，本文不改动。

---

## 7. 修订记录

| 日期 | 修订 | 主责 |
|---|---|---|
| 2026-12-07 | **首次产出**（P3-08 收尾）：五类来源口径 · 与 Y1–Y18 的 `license_ref` 映射 · T1/T5 接口 · 行为卡口径 · 6 项未决 | 安全/权利 owner（主控代写） |
| 2026-12-07 | **P3-02/03/04/05 实现回写** —— 四个新增模块**全部为本项目自撰实现**，`license_ref` 统一为 **`L-SELF`**（随仓许可）；**不引入任何新的专有正文、色卡参数或肖像**。参考侧**行为描述**仍由 `L-YOKO-AUTH` 覆盖，**二者不混同**：代码是自撰的，行为口径是授权复刻 | 安全/权利 owner（主控代写） |
| 2026-12-07 | **P3-09 纵切回写** —— 新增 `workbench_api.py`（只读 bridge API）、`urls.py` +2 路由、`originalWorkbench/index.vue`、`router/index.ts` +1 路由，均 **`L-SELF`**；**不复制专有正文**；`ASSET-BOM.csv` / `SKILL-SOURCE-LEDGER.md` 仍**无需新增行** | 安全/权利 owner（主控代写） |
| 2026-12-08 | **① 代理路由 + ② 项目登记回传** —— 平台侧新增 `models.py`（`ProjectRegistry` 模型 + 迁移 `0010`）、`film_bridge/projects.py`、`film_bridge/projects_api.py`、`film_bridge/tests/test_fb_p3_projects.py`、`urls.py` +2 路由；fork 侧新增 `apps/server/src/utils/filmBridge/index.ts`、`apps/server/src/routes/filmBridge/workbench/overview.ts`、`collab.ts`、`apps/server/src/routes/filmBridge/projects/register.ts`、`apps/server/src/router.ts`（生成物）；前端 `originalWorkbench/index.vue` 改为「登记并加载」。以上**全部为本项目自撰实现**，`license_ref` 统一 **`L-SELF`**；**不引入任何新的专有正文**；`ASSET-BOM.csv` / `SKILL-SOURCE-LEDGER.md` 仍**无需新增行** | 安全/权利 owner（主控代写） |
| 2026-12-08 | **P3-06 / P3-07 / P3-09 新增文件登记** —— 新增 `platform/core/film_bridge/generation.py`、`platform/core/film_bridge/generation_api.py`、`platform/core/film_bridge/tests/test_fb_p3_isolation.py`、`platform/core/test_p3_09_write_api.py`、fork `routes/filmBridge/workbench/generate.ts`、`routes/filmBridge/workbench/adopt.ts`；修改 `platform/core/film_bridge/workbench_api.py`、`platform/core/urls.py`、fork `utils/filmBridge/index.ts`、`apps/web/src/features/originalWorkbench/index.vue`。**出网口径不变**：经 F4-8 已确认的 `storyboard_llm._post_chat` 出口，**不引入新第三方** | 主 |

---

## 8. P3-02/03/04/05 新增实现物的许可登记（2026-12-07）

> **原则**：本轮新增的是**本项目自撰的代码**（`L-SELF`）。它们**复刻的是行为口径**，
> **不含**参考侧的专有正文、参数、素材或肖像 ⇒ **不新增任何授权义务**，
> 但**也不因此豁免**「来源登记 / 第三方许可 / 证据契约 / 安全与付费边界」。

| 交付物 | `license_ref` | 覆盖的参考侧行为 | 授权依据 | 备注 |
|---|---|---|---|---|
| `platform/core/film_bridge/revisions.py`（P3-02） | `L-SELF` | `L-YOKO-AUTH`（Y2/Y3 行为口径：采用即锁、切回另存、改稿另存） | 2026-12-06 负责人确认（授权参考复刻） | **零新增模型/迁移**；P2-06 语义逐字未改 |
| `platform/core/film_bridge/collab.py`（P3-03） | `L-SELF` | `L-YOKO-AUTH`（Y4/Y5 行为口径）+ `L-YOKO-PUBLIC`（档位标签与 `guidance` 属手册/安装版公开描述） | 同上 | 档位规则取自**安装版实测**（`E-Y4-01`…`E-Y4-05`）；**未复制专有正文全文**，只落**行为口径 + 标签/描述** |
| `platform/core/film_bridge/constraints.py`（P3-04） | `L-SELF` | `L-YOKO-AUTH`（Y7 行为口径）+ `L-YOKO-PUBLIC`（「未保存不生效」等手册公开描述） | 同上 | 「未保存不生效」「切回不改历史」等均为**公开口径**；序列化口径参照平台自有 `storyboard_llm.py` |
| `platform/core/film_bridge/import_anchor.py`（P3-05） | `L-SELF` | `L-YOKO-AUTH`（Y18 入口行为） | 同上 | 锚点只存**哈希 + 相对路径 + 来源元数据**，**不复制原剧本正文**；用户素材权利归用户 |
| `platform/core/film_bridge/tests/test_fb_p3_chain.py` | `L-SELF` | —— | 随仓 | 测试夹具中的样本正文为**自撰占位** |
| `platform/core/film_bridge/workbench_api.py`（P3-09） | `L-SELF` | `L-YOKO-AUTH`（Y1/Y2/Y4 行为口径） | 同上 | **只读** bridge API；不复制专有正文 |
| `platform/core/urls.py`（+2 路由） | `L-SELF` | —— | 随仓 | 路由登记 |
| `toonflow/apps/web/src/features/originalWorkbench/index.vue`（P3-09） | `L-SELF` | `L-YOKO-AUTH`（页面行为口径） | 同上 | 自撰 Vue 组件；遵上游小驼峰规范 |
| `toonflow/apps/web/src/router/index.ts`（+1 路由） | `L-SELF` | —— | 随仓 | 路由登记 |
| `docs/baseline/P3-02-04-05-implementation.md` | `L-SELF` | —— | 随仓 | 交付文档 |
| `platform/core/models.py`（`ProjectRegistry` 模型，2026-12-08） | `L-SELF` | —— | 随仓 | 登记映射表，**不含**创作事实；迁移 `0010` |
| `platform/core/migrations/0010_projectregistry.py` | `L-SELF` | —— | 随仓 | Django 生成迁移 |
| `platform/core/film_bridge/projects.py`（2026-12-08） | `L-SELF` | —— | 随仓 | 登记逻辑（规范化 + 确定性派生 + 幂等） |
| `platform/core/film_bridge/projects_api.py`（2026-12-08） | `L-SELF` | —— | 随仓 | 登记端点（fail-closed） |
| `platform/core/film_bridge/tests/test_fb_p3_projects.py` | `L-SELF` | —— | 随仓 | 测试夹具为自撰占位 |
| `toonflow/apps/server/src/utils/filmBridge/index.ts`（2026-12-08） | `L-SELF` | —— | 随仓 | fork 桥接出口（只读 + 登记 POST） |
| `toonflow/apps/server/src/routes/filmBridge/workbench/overview.ts`、`collab.ts`（2026-12-08） | `L-SELF` | —— | 随仓 | fork 代理路由 |
| `toonflow/apps/server/src/routes/filmBridge/projects/register.ts`（2026-12-08） | `L-SELF` | —— | 随仓 | fork 登记代理 |
| `toonflow/apps/server/src/router.ts`（2026-12-08 重新生成） | `L-SELF` | —— | 随仓 | `bun run routes` 生成物 |
| `toonflow/apps/web/src/features/originalWorkbench/index.vue`（2026-12-08 改） | `L-SELF` | `L-YOKO-AUTH`（页面行为口径） | 同上 | 改为「登记并加载」 |
| `platform/core/film_bridge/generation.py`（P3-06） | `L-SELF` | —— | 随仓 | 九阶段生成引擎；**自撰**实现，输出内容由真实模型出网产生；不含参考侧专有正文 |
| `platform/core/film_bridge/generation_api.py`（P3-09） | `L-SELF` | `L-YOKO-AUTH`（Y1/Y2 采用即锁行为口径） | 同上 | 写面 bridge API；采用走 P2-06 唯一当前锁，**不另造锁语义** |
| `platform/core/film_bridge/tests/test_fb_p3_isolation.py`（P3-07） | `L-SELF` | —— | 随仓 | 隔离验收用例；canary 哨兵为**自撰占位字符串** |
| `platform/core/test_p3_09_write_api.py`（P3-09） | `L-SELF` | —— | 随仓 | 写面 fail-closed 用例；测试正文为**自撰占位** |
| `toonflow/apps/server/src/routes/filmBridge/workbench/generate.ts`（P3-09） | `L-SELF` | —— | 随仓 | fork 代理路由；只代理平台侧出网，**不复制**参考侧逻辑 |
| `toonflow/apps/server/src/routes/filmBridge/workbench/adopt.ts`（P3-09） | `L-SELF` | —— | 随仓 | 同上 |
| `platform/core/film_bridge/workbench_write_api.py`（B0） | `L-SELF` | `L-YOKO-AUTH`（Y3/Y4/Y5/Y6/Y7/Y18 行为口径） | 2026-12-06 负责人确认（授权参考复刻） | **委托**既有平台接口实现，**不新造**版本/失效/档位/导入语义 |
| `platform/core/film_bridge/assets.py`（B1 / P4-01+02） | `L-SELF` | `L-YOKO-AUTH`（Y11 资产库行为口径） | 同上 | D10 **有意差异**（首图自动候选 + AssetManifest 人工锁）；用户导入图片权利归用户 |
| `platform/core/film_bridge/image_provider.py`（B1 / P4-03） | `L-SELF` | —— | 随仓 | **本机 ComfyUI** 本地通道（`qwen_image_2.1_turbo` 等，模型权利归各自作者）；**不引入付费通道** |
| `platform/core/film_bridge/assets_api.py`（B1） | `L-SELF` | —— | 随仓 | 资产库写面出口 |
| `platform/core/migrations/0011_p4_01_asset_library.py` | `L-SELF` | —— | 随仓 | 资产库三表迁移 |
| `platform/core/test_p3_09b_write_api.py`（B0） | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `platform/core/test_p4_asset_library.py`（B1） | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `toonflow/apps/web/src/features/originalWorkbench/assetLibrary.vue`（B1） | `L-SELF` | —— | 随仓 | 自撰 Vue 组件 |
| `toonflow/apps/server/src/routes/filmBridge/workbench/{versions,restore,mode,constraints,route,import}.ts`（B0） | `L-SELF` | —— | 随仓 | fork 代理路由（**只代理**，不含业务语义） |
| `toonflow/apps/server/src/routes/filmBridge/assets/{overview,generate,confirm,select,lock}.ts`（B1） | `L-SELF` | —— | 随仓 | 同上 |
| `platform/core/film_bridge/adapter.py`（P4-09） | `L-SELF` | —— | 随仓 | P2-05 seam 别名导出（不写第二份逻辑） |
| `platform/core/film_bridge/original_chain.py`（P4-09） | `L-SELF` | —— | 随仓 | O0–O3 编排（语义层复用 rights/contract/mapping/binding） |
| `platform/core/film_bridge/orchestration.py`（P4-09） | `L-SELF` | —— | 随仓 | original 起跑 + 共享尾部组装 |
| `platform/core/film_bridge/handoff_api.py`（P4-09） | `L-SELF` | —— | 随仓 | 双入口 HTTP 出口 |
| `platform/core/film_bridge/shotwall.py` + `shotwall_api.py`（P4-06） | `L-SELF` | —— | 随仓 | 镜头墙/重拍/缺镜跳过 |
| `platform/core/film_bridge/previz.py` + `previz_api.py`（P4-04） | `L-SELF` | `L-YOKO-AUTH`（trumanMap 许可登记：Holodeck MIT / Quaternius CC0） | 2026-12-06 负责人确认 | 预演清单/导出；渲染归 fork trumanMap |
| `platform/core/film_bridge/tests/test_fb_p4{04,06,07,08,09}*.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `toonflow/apps/web/src/features/originalWorkbench/shotWall.vue`（P4-06） | `L-SELF` | —— | 随仓 | 自撰 Vue 组件 |
| `toonflow/apps/server/src/routes/filmBridge/{shotwall,handoff,previz}/**`、`assets/{import,file,collect,batchGenerate}.ts` | `L-SELF` | —— | 随仓 | fork 代理路由（只代理） |
| `platform/core/film_bridge/asset_context.py`（P5-00-A） | `L-SELF` | —— | 随仓 | ContextManifest 资产来源条目（已选用资产 ⇒ included；pending/旧版/他项目 ⇒ excluded） |
| `platform/core/film_bridge/tests/test_fb_p500a_asset_context.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `platform/core/film_bridge/previz.py` + `previz_api.py`（P4-04） | `L-SELF` | `L-YOKO-AUTH`（trumanMap 许可登记：Holodeck MIT / Quaternius CC0） | 2026-12-06 负责人确认 | 白模预演清单/导出；渲染归 fork trumanMap |
| `platform/core/film_bridge/tests/test_fb_p404_previz.py` | `L-SELF` | —— | 随仓 | 测试正文为**自撰占位** |
| `platform/config/film/output_kind_copy.json`（P5-00-E） | `L-SELF` | —— | 随仓 | Preview/Final 与 R8 阻塞文案（负责人 2026-12-09 确认） |
| `platform/core/film_bridge/knowledge.py`（P5-03 / C6） | `L-SELF` | —— | 随仓 | 本地知识库索引/三态检索/按 id 解析可借内容；**唯一实现** |
| `platform/core/film_bridge/tests/test_fb_c6_knowledge.py`（P5-03 / C6） | `L-SELF` | —— | 随仓 | 知识桥用例；**测试正文为自撰占位**（临时库） |
| `platform/core/film_bridge/{agent_state,agent_state_api,workbench_api,generation}.py`（P5-03 增补） | `L-SELF` | —— | 随仓 | `agent_knowledge` 白名单（**只增**）+ 知识检索端点 + 已勾选条目注入（含出网披露） |
| `toonflow/apps/server/src/agent/tools/knowledgeBridge.ts` + `routes/filmBridge/workbench/knowledgeSearch.ts`（P5-03 / C6） | `L-SELF` | —— | 随仓 | fork 侧两个工具 + 前端代理路由（**只代理**） |
| `toonflow/data/skills/film-synopsis\|film-characters\|film-worldbuilding\|film-treatment\|film-screenplay\|film-stress-test\|film-lira-assets\|film-acting\|film-cinedance/SKILL.md`（P4 / C4） | `L-SELF` | —— | 随仓 | **九阶段技能正文自撰**；落运行时数据目录（Git 忽略），不进仓库源码 |
| `toonflow/data/skills/film-expert-catalog/**`（P5-01 / C5） | `L-SELF` | —— | 随仓 | **71 项增强目录**：编号与功能分类对齐 `[M]` 附录（结构事实），**中文名/英文名/一句用途/方法正文全部自撰**；逐条登记见 `SKILL-SOURCE-LEDGER.md` §3（71 行 `implemented`） |
| `toonflow/data/knowledge/**`（P5-03 / C6 种子库） | `L-SELF` | —— | 随仓 | 知识库种子文件（方法书 + 参考作品）**自撰**；参考作品含「不可借」段落演练过滤 |
| `toonflow/apps/server/src/agent/audit.ts` + `agent/tools/manifest.ts` + `agent/skills/guard.ts`（P5-06 / P5-04） | `L-SELF` | —— | 随仓 | 审计与脱敏、工具权限清单与强制层、上传守卫（**自撰**） |

### 8.1 边界重申（**不因「自撰」而豁免**）

| # | 边界 |
|---|---|
| 1 | `L-SELF` **只覆盖代码与文档本身**，**不覆盖**参考侧行为描述的**授权状态** —— 后者仍需 `L-YOKO-AUTH` |
| 2 | 本轮**未新增**任何第三方代码、素材、色卡参数或肖像 ⇒ `ASSET-BOM.csv` **无需新增行** |
| 3 | 本轮**未复制**任何专有 `SKILL.md` 正文 ⇒ `SKILL-SOURCE-LEDGER.md` **无需新增行** |
| 4 | **出网/provider 侧**（P3-04 的 F4-8）尚未接入 ⇒ **不涉及**第三方 API 条款；接入时须按 P5-05 矩阵登记 |
| 5 | **色卡（Y10/U1）** 状态**不变** —— 仍为 `未验证`，仍受 `U1-R6` 处置条款约束 |
