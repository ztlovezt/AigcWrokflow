# 前端团队项目梳理（AI 影视创作工作流）

> **读者**：接手本项目**前端设计与功能展示优化**的 agent 团队。
> **写法**：每条结论都指到**可点开的位置**（文件 / 目录 / 接口 / 行号锚点）；
> **资料未明确的写「待确认」，不臆造**。
> **依据**：`AI影视创作工作流_架构与移植落地执行计划.md`（v3.0）、
> `docs/reference/YOKO-FEATURE-MAP.md`、`docs/reference/TOONFLOW-INHERITANCE.md`、
> `docs/reference/SOURCE-LICENSE-MAP.md`、
> `docs/planning/2026-12-09_P5_下一阶段任务执行计划.md`。
> **核查时间**：2026-12-10（文中所有路径、接口、计数均为该日实测；文末 §11 有复核方法）。

---

## 目录

| § | 内容 | 读者最关心时看这里 |
|---|---|---|
| 1 | 项目定位与整体目标 | 第一次接手 |
| 2 | 当前完成状态与关键成果 | 汇报进展 |
| 3 | 整体框架与业务架构 | 理解为什么这么拆 |
| 4 | 前端 / 后端目录结构与职责 | **动手前必读** |
| 5 | 核心页面与组件清单 | **改哪个文件** |
| 6 | 组件关系与复用情况 | 避免重复造轮子 |
| 7 | 数据流 / 接口 / 状态管理 | **对接后端** |
| 8 | 与 T1/T5、YOKO、Toonflow 的对应关系 | 做全量复刻对照 |
| 9 | 可优化点与注意事项 | **开工前必读** |
| 10 | 待确认清单 | 遇到「资料没说」时查 |
| 11 | 证据索引与复核方法 | 验证文档没写错 |

---

## 1. 项目定位与整体目标

### 1.1 一句话

把 **Toonflow（fork 的 AI 创作工作台）** 与**自研的 Django 平台侧（`film_bridge`）**整合成一条
「**AI 写剧本 → 锁稿 → 资产 → 分镜出片 → 拼接 → 工程导出**」的**可追责**生产流水线；
界面形态是**参考「洋子工作台」的九阶段创作台**。

### 1.2 为什么要拆成两个仓（D2 不双写）

主计划「§0.2 四条硬性约束」里最关键的一条是**创作态与证据态分离**：

| 侧 | 职责 | 位置 | 运行时 |
|---|---|---|---|
| **创作态** | 画布、节点、对话、白模预演、媒体 provider | `toonflow/`（Vue3 + Bun + Express） | 端口 `3000` |
| **证据态** | 阶段闸门、锁稿、Attempt/Decision/Outbox、回执、产物登记 | `platform/`（Django 5.2） | 端口 `8000` |

* **`platform/` 里没有任何页面**；前端只存在于 `toonflow/`。
* 两侧靠 HTTP 通信，**由前端 server 代理**（`toonflow/apps/server/src/utils/filmBridge/index.ts`），
  浏览器**不直连 8000**（避免跨域与两套鉴权）。
* 创作事实（锁稿、版本、镜序、哈希）**只在平台侧有一份**；前端是**只读投影 + 触发写动作**。

### 1.3 整体目标结构（主计划「§1.3 四层目标」）

| 层 | 目标 | 当前落点 |
|---|---|---|
| L1 基础契约 | 阶段 schema、锁稿、证据链可追 | **仓库根 `config/film/stages/S01–S09.json`**（9 个文件）+ `platform/core/film_bridge/stages.py`（`STAGES_DIR`）、`lock_service.py` |
| L2 创作主链 | 九阶段 + 四入口 + 双链 | `generation.py`（77 KB）、`original_chain.py`、`orchestration.py`、`mapping.py` |
| L3 全量复刻 | Y1–Y18 / T1–T7 对照实现 | `docs/reference/YOKO-FEATURE-MAP.md`（权威编号与状态） |
| L4 生产硬化 | 拼接、工程导出、发布回滚 | `assembly.py`、`davinci_export.py`、`cmx3600_export.py` |

---

## 2. 当前完成状态与关键成果

### 2.1 阶段进度（主计划「§4.1–§4.8」）

| 阶段 | 范围 | 状态 |
|---|---|---|
| P0 | 决策与权利基线 | ✅ |
| P1 | Toonflow 基座就位 | ✅ |
| P2 | 证据与交接契约（最高风险） | ✅ |
| P3 | 创作主链、参考复刻总账、页面纵切 | ✅ 主体完成 |
| P4 | 视觉资产、双入口、单镜出片纵切 | ✅ 主体完成 |
| **P5** | **全量复刻覆盖、生态适配、功能对照验收** | 🟡 **进行中（本批次主战场）** |
| P6 | 生产硬化、整链验收与发布 | 🟡 部分（拼接/工程导出已通，R8 未接） |
| P7 | 可选桌面分发与生态 | ⏳ 不阻塞交付 |

### 2.2 已闭合的关键成果（**均有实测证据**）

| 成果 | 事实 | 证据位置 |
|---|---|---|
| 九阶段主链 | S01–S09 真实出网到 ShotPackage；四入口矩阵（11 / 11 / 6 / 6 次出网） | `output/verification/2026-12-09_p5_00b_four_entries.json` |
| 锁稿与版本 | 20 并发只 1 当前锁 + 19×409；切回生成新 head、旧版保留 | `platform/core/film_bridge/tests/test_fb_p3_chain.py` |
| 资产库（D10） | 首图自动候选 + 人工锁；真实 GPU 批量 **3 成功 / 1 失败**（失败显式、**未登记候选**） | `output/verification/2026-12-09_p5_00d_gpu_batch_r2.json` |
| **多镜全链（P6-01）** | **9 镜逐镜真实出片**（864×480@24fps、158 帧、含原生音轨）；**9 镜视频流 MD5 互不相同** | `out/runs/run-243/`；`output/verification/p6_01_multi_shot/finish_evidence.json` |
| **拼接（P5-08）** | `assembly.mp4`（9 镜 / 26.364 s / 12,899 KB），`output_kind=preview` **不冒充成片** | `out/runs/run-243/assembly/assembly.mp4` |
| **工程导出（P6-02）** | `project.xml`（FCP7 XML，9 clipitem / 1422 帧）+ `project.edl`（CMX3600 EDL，9 事件） | `out/runs/run-243/assembly/` |
| **T2 白模预演** | Kiln 1.6.0 真实下载（299.3 MB）→ render（7 部件 / 84 面）→ inspect → export 真实 GLB（3,376 B） | `output/verification/p6_02_t2_kiln/` |
| **T3 本地 provider** | 图像 10.1 s 出图；**视频 374.8 s 出片**（107 帧 / 4.458 s / aac 2ch） | `output/verification/2026-12-10_u4_video_generate/summary.json` |

### 2.3 当前未闭合（前端团队要知道「哪些还空着」）

| 项 | 状态 | 与前端的关系 |
|---|---|---|
| U2 DaVinci Resolve 真实导入 | 🔒 等负责人一次 GUI 导入（本机未装 Resolve） | **前端入口已做**（§5.3 的「在 Resolve 中导入」） |
| U3 T2 一句话自动搭景 | 🟡 **两条通道都已实现**，但**真实 GLB 仍未产出**（`kiln-scenes/` 为空） | **前端模型选择器已可见**（通道 A）+ **直连 authoring 路由已注册**（通道 B，§4.4） |
| U6 R8 拼回（正式 Final） | ⏳ 后续阶段 | 所有产物保持 `preview` 口径（前端文案不能写「成片」） |
| P5-10 对照表签字 | 🟡 表与清单已产出，待负责人签字 | 清单：`output/verification/2026-12-10_p5_10_signoff_checklist.md` |
| **Y8 / Y9 / Y10 / Y15 / Y17 / T3 / T5 / T6** | ⏳ 负责人 2026-12-10 指示「**全部实现**」⇒ **P5 批次强制交付** | 落点见 §8.1 与 P5 计划「§8.1b P5 批次主表」 |

---

## 3. 整体框架与业务架构

### 3.1 数据流总览

```
                 甲方 / 负责人 ──浏览器──┐
                                        ▼
┌─────────────── toonflow/ (前端 3000) ───────────────────────────────────────┐
│ apps/web/src/                                                               │
│   pages/home/pages/{home,projects,assets,explore,trumanMap}   ← Toonflow 原生│
│   features/originalWorkbench/                          ★ 本项目新增的主工作台 │
│     index.vue · assetLibrary.vue · shotWall.vue · progressPanel.vue          │
│ apps/server/src/                                                            │
│   utils/filmBridge/index.ts      ← 唯一桥接出口（GET/POST + 超时 + 错误契约） │
│   routes/filmBridge/**           ← 34 个代理接口（一接口一文件）            │
│   utils/media/localComfyui.ts    ← ★ 本地 ComfyUI provider（图像 + 视频）    │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │ axios → /api/filmBridge/*（同源，3000）
                                    ▼
┌────────────── platform/ (Django 8000) ─────────────────────────────────────┐
│ core/urls.py            33 条 film-bridge 路由（全部包在 film-bridge/ 下）  │
│ core/film_bridge/**     38 个模块（创作主链 / 证据锁 / 资产 / 交接 / 产物）  │
│ core/models.py          Run · NodeTask · ExecutionAttempt · Decision ·      │
│                         Artifact · Outbox（证据链的表结构）                 │
│ core/e4_scorer.py       质检评分（PASS=85 / REVIEW=70）                     │
│ core/comfyui_runner.py  本机 ComfyUI 执行 + GPU 租约（单卡串行）           │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │ HTTP（回环）
┌────────────── ComfyUI (8188) ───────────────────────────────────────────────┐
│ 本机 H3 视频模型：UNET 20,999 MB + CLIP 14,960 MB（在 H: 外置盘）+           │
│ LoRA 1,866 MB + 双 VAE；自定义节点 ComfyUI-YCNodes-MiniMax-H3               │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 三条横切纪律（前端改动必须知道）

| 纪律 | 含义 | 前端怎么体现 |
|---|---|---|
| **D2 不双写** | 创作事实只在平台侧有一份 | 前端**只读投影**：镜头墙的镜序来自平台 O2 单元，前端**不另造镜序** |
| **fail-closed** | 缺输入即拒，不猜、不补默认值 | 前端**不造默认值**：接口 4xx 时把平台的 `reason_code` 显示出来（§7.2） |
| **只增不改** | 纠错用新记录补正，不改历史 | 前端只追加：切回版本生成**新 head**，旧版本保留；「人工跳过」是新增 Decision 不是删除 |

---

## 4. 前端与后端目录结构及职责

### 4.1 前端 `toonflow/apps/web/src/`

```
src/
├─ features/                    ★ 本项目新增的业务模块（**唯一**）
│  └─ originalWorkbench/        原创工作台（九阶段主链的前端）
│     ├─ index.vue        28.5 KB  主工作台：阶段卡片/档位/模式/路线/约束/导入/版本
│     ├─ assetLibrary.vue 18.6 KB  资产库：导入/出图/批量/确认/选用/换回/锁/收集
│     ├─ shotWall.vue     12.2 KB  镜头墙：逐镜状态/重拍/跳过/拼接/导出/Resolve 指引
│     └─ progressPanel.vue 4.6 KB  项目进展与成果看板（甲方/负责人看的那一屏）
├─ pages/
│  ├─ home/pages/               首页各页（Toonflow 原生，**我们只加不改**）
│  │  ├─ home/ · projects/ · assets/ · explore/
│  │  └─ trumanMap/             ★ 白模预演（U3 的战场，见 §5.5）
│  ├─ workspace/                工作区（components/ + panels/）
│  ├─ hello/                    首次引导
│  └─ multiTenant/              多租户（**D7 不做**，保留关闭态）
├─ components/                  通用组件
│  ├─ modelPopover.vue          ★ 模型选择器（白模预演用它显示 MiniMax 直连模型）
│  ├─ videoPlayer.vue           样片播放
│  ├─ singleAgentDialog.vue     站内 Agent 对话
│  ├─ generationCostDialog.vue  生成费用提示
│  └─ workspacePicker.vue       工作目录选择器（白模预演用；在 `pages/home/` 下）
├─ stores/                      Pinia：workspace / settings / hello / multiTenant /
│                                developer / desktopUpdate
├─ lib/
│  ├─ workspaceFiles.ts         前端工作区文件读写**唯一入口**（useWorkspaceFiles）
│  ├─ mobile.ts                 设备能力探测（其 404 属**设计性**，不是缺陷）
│  └─ i18n/                     多语言（**含构建期插件**，见 §9.2 N8）
├─ router/index.ts              前端路由（**禁止手改**）
├─ bootstrap/  assets/  types/
```

### 4.2 后端 `platform/core/film_bridge/`（40 个模块，按职责分组）

| 组 | 模块（大小） | 职责 |
|---|---|---|
| **创作主链** | `stages.py`(32 KB)、`generation.py`(77 KB)、`generation_api.py`、`original_chain.py`、`orchestration.py`、`mapping.py` | S01–S09 出稿；O0–O3 原创链；镜序与 content_map |
| **证据与锁** | `lock_service.py`(24 KB)、`db_locking.py`、`revisions.py`、`scope.py`、`binding.py`、`provenance.py` | 采用/锁稿、版本链、切回、stale 传播、来源标注 |
| **资产** | `assets.py`(23 KB)、`assets_api.py`(20 KB)、`asset_context.py`、`image_provider.py`、`rights.py` | D10 资产身份/修订/选用、ContextManifest、本机 ComfyUI 通道、许可 |
| **交接与回执** | `handoff_t5.py`、`handoff_api.py`、`adapter.py`、`receipts.py`、`manifest.py`、`contract.py` | O→T5 交接、run/job_key 幂等、回执与契约校验 |
| **工作台接口** | `workbench_api.py`、`workbench_write_api.py`(22 KB)、`collab.py`、`constraints.py`、`import_anchor.py`、`projects.py`、`projects_api.py` | 阶段/档位/模式/路线/约束/导入/项目登记 |
| **镜头墙与产物** | `shotwall.py`、`shotwall_api.py`、`assembly.py`、`assembly_api.py`、`davinci_export.py`、`cmx3600_export.py`、`previz.py`、`previz_api.py` | 镜头墙投影、重拍/跳过、拼接、FCP7 XML + CMX3600 EDL、白模预演 |
| **其他** | `errors.py`、`progress_api.py` | 统一错误类型、进展快照 |

> **精确计数**：`platform/core/film_bridge/` 下 **40 个业务模块**（41 个 `.py` 减去 `__init__.py`）。

**平台侧非 film_bridge 的执行层**（`platform/core/` 顶层）：
`models.py`（Run/NodeTask/ExecutionAttempt/Decision/Artifact/Outbox）、
`e4_scorer.py`（质检）、`comfyui_runner.py`（ComfyUI 执行 + GPU 租约）、
`remake_runner.py` / `remake_views.py`（T5 链 R4–R8）、`creative_slots.py`（提示词槽位）、
`sample_qa.py`（逐镜质检报告）。

### 4.3 仓库根 `config/`（**平台与前端共用的配置层**）

| 路径 | 内容 |
|---|---|
| `config/film/stages/S01–S09.json` | **九阶段定义**（各 2.7–4.5 KB；含 `output_schema`、可跳性、关键依赖）。`stages.py` 的 `STAGES_DIR = Path(__file__).resolve().parents[3]/"config"/"film"/"stages"` ⇒ **在仓库根，不在 `platform/` 下**；缺目录即 fail-closed |
| `config/film/output_kind_copy.json` | **Preview / Final / R8 文案**登记处（前端文案口径以此为准） |
| `config/pipelines/` `config/prompts/` `config/recipes/` `config/schemas/` `config/constraints.yaml` | 管线定义 / 提示词 / 配方 / schema / 约束 |
| `config/calibration/` | 校准（candidates / approvals / diffs / versions / known_conflicts.json） |

### 4.4 fork server `toonflow/apps/server/src/`

| 路径 | 职责 | 关系 |
|---|---|---|
| `utils/filmBridge/index.ts` | **唯一桥接出口**：`fetchFilmBridge(path, params)` / `postFilmBridge(path, body)`；读取超时 15 s、写超时 180 s；非 JSON ⇒ `bridge_invalid_json` | ★ 我们新增 |
| `routes/filmBridge/**` | **34 个代理接口**：workbench 12 / assets 10 / assembly 4 / shotwall 3 / handoff 2 / previz 3 / projects 1 / progress 1 | ★ 我们新增 |
| `utils/media/localComfyui.ts` | 本地 ComfyUI 媒体 provider（`generateImage` 9 节点 / `generateVideo` 18 节点 H3 图） | ★ 我们新增 |
| `routes/providers/media/installLocalComfyui.ts` | provider **幂等安装**（已装则按 revision 原地更新，不删文件） | ★ 我们新增 |
| `utils/ai/` | 文本模型 provider：`provider.ts`（`providerSchema` / `customProviders`）、`models.ts`、`billingUsage.ts` | 用来接 MiniMax 直连（§7.5） |
| `utils/media/minimax.ts`（4.7 KB） | **MiniMax Chat Completions 调用封装**（OpenAI 兼容）。**密钥只从环境变量 `MINIMAX_API_KEY` 读**（用户注入）；model 枚举含 `MiniMax-M3.1-Flash`（M3.1-Flash 强制开 thinking） | ★ 另一窗口 2026-12-10 10:07 新增 |
| `routes/filmBridge/previz/generateScene.ts`（5.6 KB） | **U3 直连 authoring 路由**：一句描述 → MiniMax 生成 Kiln 程序源码 → 本地 `kiln validate` → `kiln render` → **GLB + 六视图落工作区**。逐段 `reason_code`（`kiln_not_found` / `validate_failed` / `render_failed` / `glb_missing`），**不伪造 GLB** | ★ 同上 10:16 新增；**已注册** `router.ts` route126 |

**两条 MiniMax 通道并存（前端要知道区别）**：

| 通道 | 路径 | 用途 | 密钥来源 |
|---|---|---|---|
| **A · provider 注册** | `settings.customProviders` ⇒ `/api/ai/models` | 让**模型选择器**能选到 MiniMax（白模预演走 **Toonflow 自带 agent**） | `settings.json`（Git 忽略） |
| **B · 直连 authoring 路由** | `POST /api/filmBridge/previz/generateScene` | **不经 agent**，直接 MiniMax → Kiln → GLB | 环境变量 `MINIMAX_API_KEY` |

> ⚠️ **B 通道截至 2026-12-10 12:00 尚未产出 GLB**（`toonflow/data/kiln-scenes/` 为空）⇒ U3 仍未闭合。

**命名风格差异（不是缺接口）**：fork 侧文件用**驼峰**（`exportDavinci.ts` / `batchGenerate.ts` / `openFolder.ts` / `davinciFiles.ts`），
平台侧路径用**短横线**（`assembly/export-davinci` / `assets/batch-generate` / `assembly/open-folder` / `assembly/davinci-files`）。

---

## 5. 核心页面与组件清单

### 5.1 ★ 原创工作台 `features/originalWorkbench/index.vue`（28.5 KB）

一个页面承载 Y1–Y18 的多个写面。区块与接口：

| 区块（自上而下） | 功能 | 前端调用 |
|---|---|---|
| 工作区条 | 登记并加载项目（账号/容器前缀 + 目录） | `POST /api/filmBridge/projects/register` |
| 九阶段卡片 | S01–S09：出稿 / 采用锁稿 / 历史版本 / 切回 | `workbench/generate`、`workbench/adopt`、`workbench/versions`、`workbench/restore` |
| 合作档位 | 新手 / 进阶 / 高手 | `workbench/mode` |
| 工作模式 | guided / quick / free（free ⇒ `uses_stage_gate=false`） | `workbench/workflow` |
| 作品路线 | 切路线 ⇒ 下游标脏（`route_changed`） | `workbench/route` |
| 本步需求 | 阶段约束保存（进真实 payload + hash） | `workbench/constraints` |
| 导入入口 | 已有剧本 / 已有资产起步 | `workbench/import` |
| 档位与导入面板 | 只读展示（`current_mode` / `current_workflow` 跟随下拉） | `GET workbench/overview` |
| 资产库 / 镜头墙 / 进展看板 | 三个子组件（见 §5.2–§5.4） | —— |

### 5.2 ★ 资产库 `assetLibrary.vue`（18.6 KB）

| 功能 | 前端调用 | 口径（**后端定，前端照呈现**） |
|---|---|---|
| 本地通道出图 | `assets/generate` | 首图 = `SYSTEM_AUTO` + `pending` + `locked=false`；**未确认不得选用**（409） |
| 批量出图 | `assets/batch-generate` | **fail-fast**：失败即停、未跑项 `not_run`、**已成功候选保留** |
| 导入自有图片 | `assets/import` | 导入 ≠ 采用（`user_import` 来源） |
| 确认候选 | `assets/confirm` | 确认后进 `AssetSelection` |
| 选用 | `assets/select` | 未锁清单时 S08/S09 禁出稿（Q2 门禁） |
| 换回旧版 | `assets/select` + `expected_revision` | **版本不符 ⇒ `selection_conflict`**，**不静默覆盖** |
| 收集到工作区 / 锁清单 | `assets/collect` / `assets/lock` | 回执带 `asset_provenance`（D10 可辨识） |

### 5.3 ★ 镜头墙 `shotWall.vue`（12.2 KB）

| 区块 / 按钮 | 功能 | 前端调用 |
|---|---|---|
| 逐镜表格 | 镜序 / shot_id / 单元 / 状态 / 帧数 / 版本 / QA | `GET /api/filmBridge/shotwall?run_id=<id>` |
| 状态三态 | `generated`（已出片）/ `skipped`（人工跳过）/ `missing`（缺镜） | 来自平台 `shotwall.shot_wall()` |
| 重拍 | 单镜重拍（**新增 Attempt**，旧版本保留） | `shotwall/retake` |
| 人工跳过 | **必须带 `approved_by`**（平台落 `Decision` N4/PARTIAL，可追责） | `shotwall/skip` |
| 一键拼接 | 只排已有视频、**不触发生成**；缺镜时按钮禁用 | `assembly/assemble` |
| 导出 DaVinci 工程 | FCP7 XML + CMX3600 EDL 同批产出；回显镜数/帧数/导入验证状态 | `assembly/exportDavinci` |
| **在 Resolve 中导入** | 弹窗：两份工程路径 + 5 步指引 + 「复制 XML 路径」+「打开所在文件夹」；**如实标注「待安装后人工确认」** | `assembly/davinciFiles`、`assembly/openFolder` |

> **前端闸**：缺镜（`wall.summary.missing > 0`）时「一键拼接」「导出 DaVinci 工程」**禁用**。

### 5.4 ★ 进展看板 `progressPanel.vue`（4.6 KB）

供甲方 / 负责人看的「一屏」：

| 区块 | 内容 | 来源 |
|---|---|---|
| 统计 | Run / 执行 Attempt / Decision / 产物 Artifact（**取自数据库真实记录**） | `GET /api/filmBridge/progress` |
| 关键成果 | 拼接预览、FCP7 XML、CMX3600 EDL 的**真实路径与体积** | 同上 |
| 仍待闭合 | U2 / U3 / U6 / P5-10 及各自下一步 | 同上（口径来自 P5 计划「§7.3 当前状态与阻塞」） |

### 5.5 Toonflow 原生页面（**未改动，属继承**）

`pages/home/pages/`：`home`、`projects`、`assets`、`explore`、`trumanMap`（白模预演）；
插件市场在 `components/settings/panels/pluginMarket/`。

**白模预演关键文件**（U3 的战场）：

| 文件 | 作用 |
|---|---|
| `pages/home/pages/trumanMap/index.vue` | 页面主体；`generate()`（L147–166）把 `prompt.value` + 目录 + 模型 + 画幅 + 时长组装成 `sceneRequest` |
| `pages/home/pages/trumanMap/sceneComposer.vue` | 描述输入框（placeholder「写下场景布局、人物走位和镜头运动…」）+「生成预演」按钮（L18–25）+ **模型选择器**（L8 `modelPopover`） |
| `packages/tools/trumanMap/src/index.ts` | **工具侧**注册入口（`kilnPrepare` / `kilnTool` / `kilnExport` 三个工具） |
| `packages/nodes/trumanMap/` | **节点侧**：`package.json`、`readme.md`、`nodeCompression.ts`、`animationDataCompaction.ts`、`extractI18n.ts`、`tsconfig.json`（**该目录下没有 `index.ts`** —— 节点入口由构建产物 `data/nodes/trumanMap.umd.js` 提供） |
| `packages/tools/trumanMap/src/kilnRuntime.ts` | 真实 Kiln 运行时（版本 1.6.0 校验、Node ≥22.2、依赖准备） |

> **U3 的现实边界**：Kiln 只是**渲染器 / 校验器 / 导出器**，场景源码由 agent 自己写
> ⇒ **不需要** `kiln generate`，也**不需要** `@strands-agents/sdk`（这是此前误判的归因）。

---

## 6. 组件关系与复用情况

### 6.1 原创工作台内部

```
index.vue
 ├─ assetLibrary.vue   props: projectId      （自取数据）
 ├─ shotWall.vue       props: operator       （自取数据）
 └─ progressPanel.vue  无 props               （自取数据）
```

三个子组件**互不通信**，各自用 `axios` 直接取数
⇒ **目前没有跨组件 store**（前端团队可优化点 O1）。
共享的只有**后端事实**（平台是唯一真相源）。

### 6.2 与 Toonflow 原生组件的复用

| 复用组件 | 用在哪 |
|---|---|
| `components/modelPopover.vue` | 白模预演的模型选择器（**MiniMax 直连模型就是它显示的**）、Agent 对话 |
| `components/videoPlayer.vue` | 样片播放 |
| `components/singleAgentDialog.vue` | 站内 Agent 对话 |
| `pages/home/workspacePicker.vue` | 白模预演选空文件夹（**注意：它在 `pages/home/` 下，不在 `components/`**） |
| `lib/workspaceFiles.ts` | 前端工作区文件读写的**唯一入口**（**不要另包 Axios**） |
| `stores/workspace.ts` | 当前项目目录与项目列表 |

### 6.3 复用与不复用的边界（`toonflow/AGENTS.md` 硬规则）

| 规则 | 内容 |
|---|---|
| 命名 | 自有函数/变量/组件/文件**一律小驼峰**（`showBox.vue`、`<showBox />`）；第三方库标签可用 kebab（`<el-button />`） |
| 文件顺序 | `.vue` 必须 `<template>` → `<script>` → `<style>` |
| 一接口一文件 | `routes/` 下每个文件只注册**一个** HTTP 方法与路径；文件名不重复业务前缀 |
| 路由生成 | 在 `apps/server` 执行 `bun run routes` **再生** `apps/server/src/router.ts`；**禁止手改** imports/注册项/hash |
| 禁止删除 | **未经用户针对具体操作确认，禁止删除任何线上 OSS 文件/目录/对象/版本，禁止删除数据库、表或记录**（含软删、级联、`DELETE`、`TRUNCATE`、`DROP`）；**不得**通过上传失败回滚、替换素材清理、定时任务、迁移、脚本或业务接口间接执行删除 |
| 不新增测试模块 | 前端侧**不写** `.test.ts` / `.spec.ts` / `check*.ts`；验证用真实请求 + 构建 + 类型检查 |
| 文件操作 | 统一走 `@toonflow/file`；前端工作区走 `useWorkspaceFiles`；保存用 `writeAtomic` |
| 响应格式 | 复用 `success` / `error`（`{ code, data, message }`），**不在单个接口另造格式** |

---

## 7. 主要数据流 / 接口 / 状态管理

### 7.1 接口清单（前端 → fork server → 平台）

**前端只调 `/api/filmBridge/*`（34 个代理）**，全部由 fork server 转发到平台 `/api/film-bridge/*`（33 条路由）。

| 分组 | 前端路径 | 平台端点 |
|---|---|---|
| 工作台 | `workbench/overview`、`workbench/generate`、`workbench/adopt`、`workbench/versions`、`workbench/restore`、`workbench/mode`、`workbench/workflow`、`workbench/route`、`workbench/constraints`、`workbench/import` | 同名（另有 `workbench/collab` 平台侧，前端**未代理**） |
| 资产 | `assets/overview`、`assets/generate`、`assets/batch-generate`、`assets/import`、`assets/confirm`、`assets/select`、`assets/collect`、`assets/lock`、`assets/file` | 同名 |
| 镜头墙 | `shotwall`、`shotwall/retake`、`shotwall/skip` | 同名 |
| 拼接导出 | `assembly/assemble`、`assembly/exportDavinci`、`assembly/davinciFiles`、`assembly/openFolder` | `assembly/export-davinci`、`assembly/davinci-files`、`assembly/open-folder` |
| 其他 | `projects/register`、`progress`、`previz/build`、`previz/export`、`previz/generateScene`、`handoff/original`、`handoff/entries` | `projects/register`、`progress`、`previz/build`、`previz/export`、`handoff/*` |

**平台 33 条 `film-bridge` 路由全表**（`platform/core/urls.py`，2026-12-10 实测）：

```
assembly/assemble      assembly/davinci-files   assembly/export-davinci
assembly/open-folder   assets/batch-generate    assets/confirm
assets/file            assets/generate          assets/import
assets/lock            assets/overview          assets/select
handoff/entries        handoff/original         previz/build
previz/export          progress                 projects/lookup
projects/register      shotwall                 shotwall/retake
shotwall/skip          workbench/adopt          workbench/collab
workbench/constraints  workbench/generate       workbench/import
workbench/mode         workbench/overview       workbench/restore
workbench/route        workbench/versions       workbench/workflow
```

> `shotwall` 与 `progress` 是**无子路径的单级路由**（前端对应 `/api/filmBridge/shotwall`、`/api/filmBridge/progress`）。
> **两个 fork 代理没有同名平台路由**（实测确认，不是笔误）：
> * `assets/collect` —— 它**自己直连**平台的 `film-bridge/assets/file` 取字节，
>   再落工作区 `assets/filmBridge/<sha256>.<ext>`（所以没有自己的平台端点）；
> * `previz/generateScene` —— **纯 fork 侧实现**（不经过平台，见 §4.4）。

**调用示例**（`shotWall.vue` 的一键拼接）：

```ts
const { data } = await axios.post<{ data: {
  assembly_path: string; sha256: string; bytes: number;
  clip_count: number; shot_order: string[][]; skipped_shots: unknown[];
  ffprobe: { duration_sec: number }; output_kind: string;
} }>("/api/filmBridge/assembly/assemble", { run_id: wall.value.run_id });
```

### 7.2 错误展示口径（前端必须遵守）

后端失败统一返回 `{ code, data: { reason_code }, message }`。
`shotWall.vue` 的 `errorText(err)` 会把 `reason_code` 拼在消息后面
⇒ **页面应同时显示人类可读 message 与 reason_code**，便于追责与排查。

平台侧常见 `reason_code`（前端不要自行改写其含义）：
`project_id_missing`、`selection_conflict`、`missing_shots`、`expected_revision_invalid`、
`not_run`（批量未跑项）、`bridge_invalid_json`。

### 7.3 状态管理现状

| 层 | 现状 |
|---|---|
| 前端 | Pinia：`workspace` / `settings` / `hello` / `multiTenant` / `developer` / `desktopUpdate` |
| 前端工作台 | **无专用 store**：`originalWorkbench` 三个子组件各自 `axios` 取数（O1 可优化） |
| 平台 | Django ORM：`Run` / `NodeTask` / `ExecutionAttempt`（字段是 **`state`**，不是 `status`；含 `lease_expires_at` / `fencing_token`）/ `Decision`（含 `reason` / `operator` / `at` / `review_evidence` / `supersedes_hash`）/ `Artifact` / `Outbox` |
| 平台真相源 | 锁稿在 `lock_service.py` + `db_locking.py`；stale 传播在 `revisions.propagate_stale`（**路线切换复用同一接口，不新建逻辑**） |

### 7.4 媒体生成链路（T3，前端相关）

```
前端 / 上游节点 → POST /api/ai/media/generate (mediaType=image|video)
                  → fork server: utils/media/generation.ts
                  → provider（localComfyui.ts：我们写的本地 provider）
                  → 本机 ComfyUI 8188（图像 9 节点 / 视频 18 节点 H3 图）
                  → /history 轮询 → /view 取回字节 → 落工作区 assets/generated/
```

**真实出片证据**：视频 HTTP 200 / 374.8 s ⇒ h264 864×480@24fps / **107 帧** / 4.458 s / aac 2ch。
**回收坑（已在 provider 里避掉）**：`SaveVideo` 把视频放在 **`images`** 列表而不是 `files`
⇒ 只认 `files` 会漏掉视频（平台侧曾漏过一次）。

### 7.5 文本模型通道（U3 补充通道）

| 通道 | 配置位置 | 状态 |
|---|---|---|
| **A · MiniMax-M3.1-Flash provider 注册** | `toonflow/data/settings.json` → `settings.customProviders`（协议 `openai-completions`，`https://api.minimax.chat/v1`） | ✅ 端点实测 HTTP 200；**前端模型选择器可见且默认选中** |
| **B · MiniMax 直连 authoring 路由** | `apps/server/src/routes/filmBridge/previz/generateScene.ts` + `utils/media/minimax.ts`；密钥从**环境变量 `MINIMAX_API_KEY`** 读 | ⚠️ 路由已注册（route126），**尚未产出 GLB** |
| Ollama 本地兜底 | 同 A 可加（`http://127.0.0.1:11434/v1`，`llama3:8b`） | ✅ 端点实测 200 |
| 账号 provider | `settings.toonflowProvider` | 当前 `null` |

> ⚠️ **切换是人工动作**，Agent 不自动改配置。
> 密钥只落在 **Git 忽略**的 `data/settings.json`，**不进仓库、不进日志**。
> 读设置的接口是 `GET /api/settings/get` —— 返回的 **`data` 就是设置对象本身**（不是 `data.settings`），
> 而 `PUT /api/settings/save` 是**整份快照覆盖** ⇒ 解析错会清掉 `privacy/stores/helloCompleted`（**已发生过一次**）。

---

## 8. 与 T1/T5 框架、YOKO 洋子工作台、Toonflow 的对应关系

### 8.1 三方概念对照（Y1–Y18 / T1–T7）

| 本项目概念 | 洋子工作台（`[R]`/`[M]`） | Toonflow fork（`[U]`） | 本项目实现位置 |
|---|---|---|---|
| 九阶段 | Y1 九阶段（S01–S09） | ——（Toonflow 无此概念） | `config/film/stages/` + `platform/core/film_bridge/stages.py` + `platform/core/film_bridge/generation.py` |
| 锁稿（绿勾） | Y2 绿勾锁稿 | —— | `lock_service.py` + `db_locking.py`（拆为**创作锁 + 不可变 Artifact**，批准与哈希分离） |
| 版本与切回 | Y3 历史版本与切回 | —— | `revisions.py`（`revise_stage_artifact` / `restore_stage` / `propagate_stale`） |
| 合作档位 | Y4 三档（新手/进阶/高手） | —— | `collab.py` + `workbench/mode` |
| 工作模式 | Y5 引导 / 自由 | —— | `collab.get_workflow` + `workbench/workflow` |
| 本步需求 | Y6 阶段约束 | —— | `constraints.py` + `workbench/constraints` |
| 作品路线 | Y7 三选一路线 | —— | `constraints.switch_route`（复用 `propagate_stale`） |
| 知识库 | Y8 三态知识库 | —— | ⏳ **P5-03** |
| 71 技能 | Y9 导演技能 | —— | ⏳ **P5-01** |
| 色卡 | Y10 导演色卡 | —— | ⏳ **P5-02** |
| 资产库 | Y11 本剧资产库 | —— | `assets.py` + `assets_api.py` + `assetLibrary.vue` |
| 画布 | Y12 全屏画布 | **T1** 无限画布（VueFlow + dagre + typed edges） | ✅ **fork 继承**；本项目加 typed edges 契约（`docs/architecture/CANVAS-CONTRACT.md`） |
| 白模预演 | Y13 空间预演 | **T2** `packages/nodes/trumanMap`（three.js） | 部分继承 + 本项目加 Kiln 引擎、导出与 ShotPackage 关联 |
| 视频墙 / 剪辑 | Y14 分镜视频墙 | T1 镜头卡 + 基础时间线 | `shotwall.py` + `assembly.py` + `davinci_export.py` |
| Agent 助手 | Y15 站内 Agent | **T5** `apps/server/src/agent`（Agent/MCP/A2A） | 部分继承；⏳ **P5-06**（桥接权限与审计） |
| 模型通道 | Y16 通道与 CLI | **T4** Provider 框架 | 平台 `image_provider.py` + fork `localComfyui.ts` |
| 日志打码 | Y17 日志与打码 | —— | ⏳ **P5-11** |
| 已有剧本 / 资产 | Y18 起步 | —— | `import_anchor.py` + `workbench/import` |
| 插件市场 | —— | **T6** `pluginMarket.ts` | ⏳ **P5-07** |
| 多租户 / 计费 | —— | **T7** `packages/multiTenant` | ❌ **不做**（D7，保留关闭态 `FEATURE_GATED_OFF`） |

### 8.2 T5 链（平台侧自撰，R0–R8）

`platform/core/remake_*.py` + `handoff_t5.py`：

| 节点 | 作用 | 前端可见性 |
|---|---|---|
| R4 | 提示词六段式 + workflow build + E3 契约校验 | ❌ 不直接可见（体现为「出稿 / 采用」） |
| R5 | 出片（**每 Unit 独立 Attempt**） | ✅ 镜头墙逐镜状态 / 版本 / QA |
| R6 | E4 质检（**PASS=85 / REVIEW=70**） | ✅ 镜头墙 QA 列（FAIL / WARN / PASS） |
| R8 | 拼回成片 | ⏳ 未接 ⇒ 产物一律 `preview` |

**关键纪律**：预览与成片**必须分型**（`output_kind`）；R8 未接前**不产出「成片」口径**。

### 8.3 继承 vs 移植（依据 `docs/reference/TOONFLOW-INHERITANCE.md`）

| 类别 | 内容 |
|---|---|
| **fork 继承（未改动）** | 画布 + typed edges、白模预演 UI、Provider 框架、Agent/MCP/A2A、插件框架、多租户基础设施（关闭态） |
| **本项目移植 / 适配** | 九阶段主链与锁稿、资产 D10、镜头墙 + 拼接 + 工程导出、白模预演的 Kiln 引擎与导出、**原创工作台整页**、本地 ComfyUI provider |
| **fork 本地偏离（3 处）** | 见 `TOONFLOW-INHERITANCE.md`「§1.3」——**具体内容待确认**（§10 Q1） |

### 8.4 许可与来源（依据 `docs/reference/SOURCE-LICENSE-MAP.md`）

| 对象 | 许可 |
|---|---|
| Toonflow fork | **MIT**（v2.0.12 基线） |
| 洋子工作台参考行为 | `PROPRIETARY（洋子专有·负责人授权）` |
| 本项目实现物 | `L-SELF`（自撰） |
| 导演色卡肖像 / 姓名 | **对外分发须律师复核** |

---

## 9. 可优化点与注意事项

### 9.1 前端团队可做的优化（按性价比排序）

| # | 优化点 | 依据 | 注意事项 |
|---|---|---|---|
| **O1** | **原创工作台抽 Pinia store**：三个子组件各自取数 ⇒ 重复请求、状态不同步 | §6.1 | 只做前端缓存层，**不改后端口径** |
| **O2** | **进展看板加筛选与快照导出**（按 Run / 时间线过滤） | §5.4（`progress_api.py` 已给结构化数据） | 「成果」必须仍**只列已落盘文件** |
| **O3** | **镜头墙虚拟滚动 + 抽帧缩略图**（9 镜已可上千镜） | §5.3 | 抽帧需平台侧出图口 —— **接口尚未存在**（§10 Q3） |
| **O4** | **错误提示统一化**：现在只有 `shotWall.vue` 有 `errorText()` | §7.2 | 抽公共 `errorText`，**保留 `reason_code` 展示** |
| **O5** | **Resolve 导入指引做成图示步骤**（现为文字 5 步） | §5.3 | 图示**不得**暗示「已验证导入」 |
| **O6** | **模型选择器补「通道说明」**（直连 / 本地 / 付费候选） | §7.5 | 切换须人工；**不得自动改配置** |
| **O7** | **空态与首次使用引导**（新建工作台 / 资产库为空 / 无 Run） | 各面板现有空态文案 | —— |

### 9.2 注意事项（**改错即返工**）

| # | 事项 |
|---|---|
| **N1** | **不臆测**：任何「已完成」都要有证据；前端同理 —— 没有实测截图就别写「功能通过」 |
| **N2** | **Preview 不冒充 Final**：所有拼接产物 `output_kind=preview`；R8 未接前不出现「成片」口径 |
| **N3** | **人工闸门不代签**：签字 / 裁决 / 采用 / 跳过都要 `approved_by` + `Decision` |
| **N4** | **fail-closed 展示**：平台 4xx 时**保留 `reason_code`**，不要吞成「暂无数据」 |
| **N5** | **不删任何记录**（含前端触发的后端删除类操作） |
| **N6** | **改 `routes/` 后必须 `bun run routes`**；`router.ts` **禁止手改** |
| **N7** | **`.vue` 三段顺序 + 小驼峰命名**；`el-*` 第三方标签可用 kebab |
| **N8** | **模板表达式避免嵌套引号**：`:disabled="x !== ''"` 会让 i18n 插件的表达式解析器报 `Unterminated string constant` ⇒ **构建 exit 1**（用 `!!x`） |
| **N9** | **Vue 里用了 `reactive` 必须导入**：漏导入 ⇒ **整个组件 setup 抛错、页面整块不渲染**，而**构建与 vue-tsc 都不报错** ⇒ 只能靠浏览器实测发现 |
| **N10** | **前端回显断言要给足等待**：导出工程要 ~9 s ⇒ 断言前等 ≥20 s，否则误判功能缺陷（实测平台接口 HTTP 201 正常，只是页面还没回显） |
| **N11** | **PowerShell 脚本用 UTF-8 with BOM**：PS 5.1 按 ANSI 读会弄坏中文引号 |
| **N12** | **改代码后必须重启对应服务**：改 `platform/` ⇒ 重启 8000；改 fork ⇒ `bun run build` 并重启 3000，否则页面拿旧代码 |
| **N13** | **创作类脚本不要中途清空工作区**：会打断正在跑的 agent 会话（会话末条会写「上次没有生成完，已中断。」） |

### 9.3 环境与启动（前端团队本地跑）

```powershell
# 一键启动（桌面也有快捷方式）：平台 8000 + 前端 3000 + ComfyUI 8188，自动打开前端
powershell -NoProfile -ExecutionPolicy Bypass -File .\启动项目.ps1
```

| 组件 | 地址 | 启动方式 |
|---|---|---|
| 前端 | `http://127.0.0.1:3000/#/original-workbench` | `toonflow/` 下 `bun run start:server`（需 `.tools/bun-1.4.5` 在 PATH） |
| 平台 | `http://127.0.0.1:8000` | `platform/.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000 --noreload` |
| ComfyUI | `http://127.0.0.1:8188` | `D:\MiniMaxH3_ComfyUI\ComfyUI_windows_portable\python_embeded\python.exe -s ComfyUI\main.py` |

**验证命令（改完必跑，全绿才算完）**：

```powershell
cd platform; .\.venv\Scripts\python.exe manage.py test                                   # 899 OK (skipped=2)
cd <repo>; .\.platform\.venv\Scripts\python.exe -m pytest platform/core/film_bridge/tests/ -q   # 343 passed, 2 skipped
cd toonflow; ..\.tools\bun-1.4.5\bun.exe run build                                       # exit 0
cd toonflow/apps/web; .\node_modules\.bin\vue-tsc.exe --noEmit -p tsconfig.json           # 1（仅上游 .hutch/ 缺口）
```

> ⚠️ Django 有 **1 条用例需要 ComfyUI 在跑**，否则报连接拒绝。
> ⚠️ `vue-tsc` 必须带 `-p tsconfig.json`（在仓库根跑只输出 help，**不等于 0 错误**）。
> ⚠️ `bun` 必须用 `.tools/bun-1.4.5/bun.exe` 并 prepend PATH。

---

## 10. 待确认清单（资料未明确，**不要臆造**）

| # | 待确认 | 应向谁确认 |
|---|---|---|
| Q1 | `TOONFLOW-INHERITANCE.md`「§1.3」的**三处 fork 本地偏离**具体内容（本文未展开） | 查该节原文 |
| Q2 | 原创工作台**是否要抽 Pinia store**（会影响前端团队重构范围） | 负责人 |
| Q3 | **抽帧缩略图接口**是否新增（O3 的前置） | 负责人 / 平台侧 |
| Q4 | ~~平台 33 条与 fork 34 个代理的逐条对应表~~ —— **已核实**：平台 33 条 / fork 34 个；差异是两个 fork 代理**没有同名平台路由**（`assets/collect` 直连 `assets/file`；`previz/generateScene` 纯 fork 侧实现），**不是缺接口** | ——（已闭合） |
| Q5 | `progress_api.py` 的统计口径是否要扩（按阶段 / 时间线） | 负责人 |
| Q6 | **P7 桌面分发**是否进入前端范围（影响是否做 Electron 适配） | 负责人 |
| Q7 | ~~阶段配置目录~~ —— **已核实**：仓库根 `config/film/stages/S01–S09.json`（9 个文件，2.7–4.5 KB）；`stages.py` 的 `STAGES_DIR` 由 `parents[3]` 推出 ⇒ **不在** `platform/` 下 | ——（已闭合） |
| Q8 | 白模预演「工具未安装或已停用」的**具体提示与启用路径**（影响 U3 排障） | 查插件市场启用态 |

---

## 11. 证据索引与复核方法

### 11.1 证据索引

| 内容 | 位置 |
|---|---|
| 主计划（阶段框架 / 裁决 / 执行记录） | `AI影视创作工作流_架构与移植落地执行计划.md` |
| Y1–Y18 / T1–T7 总账（权威编号与状态） | `docs/reference/YOKO-FEATURE-MAP.md` |
| Toonflow 继承盘点 | `docs/reference/TOONFLOW-INHERITANCE.md` |
| 来源与许可 | `docs/reference/SOURCE-LICENSE-MAP.md` |
| 画布契约 | `docs/architecture/CANVAS-CONTRACT.md` |
| 多租户边界 | `docs/architecture/MULTITENANT-BOUNDARY.md` |
| 当前阶段计划（P5） | `docs/planning/2026-12-09_P5_下一阶段任务执行计划.md` |
| 前端验收清单 F1–F15 | 同上「§8.1c 前端页面人工功能验收清单」 |
| P5-10 签字清单 | `output/verification/2026-12-10_p5_10_signoff_checklist.md` |
| 前端实测证据（F6–F9 10/10 + 看板截图） | `output/verification/2026-12-10_frontend_acceptance/` |
| U3 直连证据 | `output/verification/2026-12-10_u3_minimax_authoring/u3_status.json` |
| U4 视频出片证据 | `output/verification/2026-12-10_u4_video_generate/summary.json` |
| 9 镜产物（拼接 / XML / EDL） | `out/runs/run-243/assembly/` |

### 11.2 复核方法（本文的事实都可复跑）

```powershell
# ① 平台路由数（应为 33）
(Select-String -Path platform\core\urls.py -Pattern 'path\("film-bridge' -AllMatches).Matches.Count
# ② fork 代理数（应为 34）
(Get-ChildItem toonflow\apps\server\src\routes\filmBridge -Recurse -File -Filter *.ts).Count
# ③ 阶段定义目录（应为 9 个文件）
Get-ChildItem config\film\stages -File
# ④ 本项目前端组件（4 个）
Get-ChildItem toonflow\apps\web\src\features\originalWorkbench -File
# ⑤ 三个服务的端口
foreach ($p in 3000,8000,8188) { Test-NetConnection -ComputerName 127.0.0.1 -Port $p -WarningAction SilentlyContinue -InformationLevel Quiet }
```

---

*本文由主控依据源码与实测生成；每条路径、接口、计数均可按 §11.2 复跑核对。*

---

## 12. 前端优化更新记录

### 12.1 2026/12/10 优化记录

#### 12.1.1 资料提炼

| 项 | 内容 |
|---|---|
| 需求 | 统一首页、原创工作台及其他功能模块/跳转页的表现层；首页参考即梦首页复刻的整体视觉与元素设计，主视觉和大输入卡参考 local.aiStudio 表现层与用户截图；保持现有业务逻辑、路由、接口可用，优先复用现有组件。 |
| 参考材料 | ① 即梦 AI 首页复刻交付说明：<https://www.workbuddy.cn/space/d/jjzzvrFEad6ntOKQlkddwR>；② 前端 HTML 样式：<https://www.workbuddy.cn/space/d/ixvOWfPVwNbfur6jrRDijy>；③ local.aiStudio 复刻方案：<https://www.workbuddy.cn/space/d/UZ1bODjAZhRLv2dXx2GnfA?source=3>；④ 本文 §1–§11（项目定位、目录职责、组件复用、数据流、T1/T5、YOKO/Toonflow 对应关系、注意事项与复核方法）。 |
| 页面目标 | 首页成为统一创作入口：固定侧栏负责模块切换，顶栏负责全局入口，大输入卡承载创作请求，快捷胶囊与功能卡负责能力分发，内容区负责项目/探索预览；原创工作台与跳转页沿用同一视觉语言。 |
| 核心设计令牌 | 页面 `#121212`、侧栏 `#171717`、卡片 `#1a1a1a`、强调色 `#009efa`、Hot `#ff9230`；正文 12–14px；4px 间距栅格；12px 圆角；侧栏 240px、内容宽 1120px；阴影 `0 4px 12px rgba(0,0,0,.06)`。 |
| 架构取向 | local.aiStudio 的「端口-适配器 + 插件化 Skill 管道」中，本次只迁移表现层组织方式：顶栏/固定栏/内容区 + 三栏工作台语义；编排层、能力层、平台证据链不变。 |

#### 12.1.2 修改文件

**新增**

| 路径 | 作用 |
|---|---|
| `toonflow/apps/web/src/assets/studio-shell.scss` | 统一深色表现层 token；定义 `.studioSurface`、`.studioTopbar`、`.studioSidebar`、`.studioContent`、`.studioPill`、`.studioEntryCard` 等共享样式，并覆盖 Element Plus 暗色变量。 |
| `toonflow/apps/web/src/components/studioChrome.vue` | 非首页模块复用的顶栏 + 侧栏壳层；包含生成/画布/原创工作台入口与模块跳转。 |
| `toonflow/apps/web/public/media/studio-hero-loop.mp4` | 首页动态主视觉循环视频，4.5 MB / 1600×900 / 19.8 s / 594 帧，**完整取自仓库既有原片** `out/rea_video_zaotao/remake/remake.mp4`（未截断），本地资源、无外链。 |
| `toonflow/apps/web/public/media/studio-hero-poster.jpg` | 视频封面，81 KB；视频不可用或用户开启减少动效时兜底。 |

**修改**

| 路径 | 作用 |
|---|---|
| `toonflow/apps/web/src/main.ts` | 全局引入 `studio-shell.scss`，让所有页面可复用统一 token。 |
| `toonflow/apps/web/src/pages/home/index.vue` | 首页外壳新增统一顶栏；侧栏移除 LOGO/品牌名并新增「原创工作台」入口；移除 logo 雾背景；支持 `?section=` 路由参数同步到当前 section。 |
| `toonflow/apps/web/src/pages/home/pages/home/index.vue` | 首页主体重做：动态视频 hero、大输入卡、快捷指令胶囊、功能入口卡、内容区 Tab/搜索；保留附件拖拽/粘贴、工作目录选择、模型选择、发送等原逻辑。 |
| `toonflow/apps/web/src/features/originalWorkbench/index.vue` | 接入 `studioChrome` 与 `studioSurface/studioPage/studioContent`；阶段卡、控制栏、版本面板、资产/镜头/进展面板统一卡片语言。 |
| `toonflow/apps/web/src/pages/hello/index.vue` | 首次引导/跳转页接入统一 token，移除可见 LOGO 与品牌文案。 |

**删除**：无源文件删除。仅移除首页、hello 页对 LOGO 的引用与展示；`@toonflow/assets/logo.svg` 仍保留供其他既有页面使用。

#### 12.1.3 关键调整点

**首页结构与组件布局**

- 首页外壳由「活动条 + 侧栏 + 内容滚动区」扩展为「活动条 + 顶栏 + 侧栏 + 内容滚动区」，顶栏与侧栏均使用统一 `studioTopbar/studioSidebar` 样式。
- 首页主体按参考重排为：动态视频 hero → 大输入卡 → 快捷指令胶囊 → 功能入口卡 → 内容 Tab/搜索 → 项目/探索预览。
- 大输入卡按截图还原为「左上上传位 + 右侧文本域 + 底部工具栏」；工具栏保留 Agent 模式入口、技能入口、工作目录选择、模型选择器、语音提示按钮与发送按钮。
- 功能入口卡片区复刻「1 张大卡 + 多张中卡」的信息层级，入口全部指向已有路由或已有 section，不新增业务页面。

**样式**

- 统一深色 token：页面/侧栏/卡片三层背景、强调色、Hot 色、文字透明度、hairline、radius、shadow 全部由 `studio-shell.scss` 集中声明。
- Element Plus 控件在 studio 外壳内统一暗色变量，避免首页深色背景上出现亮色输入框/下拉。
- 动态视频仅做背景层，叠加深色渐变遮罩；`prefers-reduced-motion` 下隐藏视频，只保留封面与渐变。
- **主视觉视频口径（12/10 第二轮调整）**：素材改为整片原片 `remake.mp4` 全量 19.8 s / 594 帧，不截断，`autoplay + muted + loop + playsinline + preload="auto"` 自动循环；提亮用 `eq=brightness=0.055:contrast=1.03:saturation=1.06` + 页面层 `opacity .72 / brightness(1.04)`，高光未过曝；按视频 16:9 比例把 hero 区向两侧外扩 `--heroBleed: clamp(0px, 2.6vw, 44px)`，外扩量始终小于页面栏距，**不产生横向滚动**。

**交互**

- 保留全部已有交互：附件点击/拖拽/粘贴、文本附件取回、工作目录选择、模型与 reasoning effort、发送创建项目、项目打开、探索详情。
- 快捷胶囊点击后把对应提示词片段写入输入框并聚焦；「探索灵感」「更多技能」跳到既有 section。
- 语音按钮只给出「当前版本暂未开放语音输入」提示，不冒充已实现能力。
- 顶栏/侧栏「原创工作台」跳 `/original-workbench`；工作台内复用 `studioChrome` 的「返回创作」回 `/home`。

**路由与数据接入**

- 路由表未改：`/home`、`/original-workbench`、`/workspace`、`/hello` 均保持原注册。
- 新增首页 `route.query.section` 监听，`/home?section=assets`、`?section=trumanMap`、`?section=pluginMarket` 等可直接打开对应 section，便于跨模块跳转。
- 无新增接口、无字段改名、无请求 payload 变更；原有 `/api/filmBridge/*`、`/api/channel/*` 调用保持原样。
- 平台仍是创作事实与证据链唯一真相源；前端视觉改造不改变 D2 不双写、fail-closed、只增不改三条纪律。

#### 12.1.4 启动及查看使用

**依赖安装（首次或依赖缺失时）**

```powershell
# 在 toonflow/ 下安装 workspace 依赖
$env:PATH = "C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5;$env:PATH"
bun install
```

**启动**

```powershell
# 项目根目录一键启动：平台 8000 + 前端 3000 + ComfyUI 8188
powershell -NoProfile -ExecutionPolicy Bypass -File .\启动项目.ps1
```

或分别启动：

```powershell
# 平台
cd platform
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload

# 前端
cd toonflow
$env:PATH = "C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5;$env:PATH"
bun run start:server
```

**访问地址与入口**

| 页面 | 地址 |
|---|---|
| 首页 | `http://127.0.0.1:3000/#/home` |
| 原创工作台 | `http://127.0.0.1:3000/#/original-workbench` |
| 画布 | `http://127.0.0.1:3000/#/workspace` |
| 首次引导 | `http://127.0.0.1:3000/#/hello` |

**查看步骤**

1. 打开首页，确认：顶栏、固定侧栏、动态视频主视觉、大输入卡、快捷胶囊、功能入口卡、内容 Tab/搜索均正常显示；页面上不再出现 LOGO/品牌名。
2. 点击顶栏或侧栏「原创工作台」，确认跳转后仍有同一套顶栏/侧栏，阶段卡、资产库、镜头墙、进展看板为同一深色卡片语言。
3. 在工作台点击「返回创作」，确认回到 `/home`；再测试 `/home?section=explore`、`/home?section=assets` 等直达链接是否打开对应 section。
4. 在首页输入卡测试：附件上传、拖拽/粘贴、选择工作目录、模型选择、点击发送；不应出现接口 404 或字段缺失。
5. 运行构建复核：在 `toonflow/` 下执行 `bun run build`。

**注意事项**

- 改了 fork 前端代码必须 `bun run build` 并重启 3000，否则页面拿旧代码（见本文 §9.2 N12）。
- 本机首次构建若因 Vite 清空 `toonflow/build/web` 触发 sandbox safe-delete 超时，删除该输出目录后重跑即可；与源码无关。
- `vue-tsc` 必须带 `-p tsconfig.json`；当前仓库仍有 1 条上游 `electrobun.config.ts` 缺失类型错误，与本次前端优化无关。
- 视频素材是本地文件，不依赖外网；不要改成外链 CDN，保持 file/localhost 可复现。
- 语音输入未实现，按钮只做提示；不要把它当作已接入能力验收。
