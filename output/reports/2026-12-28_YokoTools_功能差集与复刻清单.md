# Yoko 工具包 × 项目平台 —— 功能差集与复刻清单

> **审计日期**：2026-12-28
> **审计范围**：Source A（洋子 Yoko 安装版 `app/tools/`，11 个 `.tool.js`） × Source B（本项目平台三层：`toonflow/packages/tools/` + `toonflow/apps/server/src/agent/tools/` + `platform/core/`）
> **任务来源**：负责人指令 —— 「tools/*.tool.js 项目当前没有的功能进行全部复刻」
> **审计方法**：全部为**静态读取**（PowerShell UTF-8 读取 + 精确匹配），未执行任何目标代码。

---

## 0. 结论摘要（TL;DR）

### 0.1 最关键的发现：Yoko 不是"独立工具包"，而是 Toonflow 的**打包发行版**

Yoko 安装版 `app/tools/*.tool.js` 中的每一个文件，其 `/*! toonflowTool:{...} */` 头部 manifest 与 `toonflow/packages/tools/<name>/src/index.ts` 的源码**逐字段对应**（作者同为 `Toonflow` / `AI STUDIO 洋子`，github 均为 `https://github.com/HBAI-Ltd/Toonflow-app`）。**Yoko 的 `.tool.js` 就是本仓 `packages/tools/*` 经 `bun build.ts` 打包后的产物。**

| 证据 | 位置 |
| --- | --- |
| Yoko 工具头部 `author:"Toonflow"` + `github:"https://github.com/HBAI-Ltd/Toonflow-app"` | `app/tools/*.tool.js` 的 `/*! toonflowTool:{...} */` |
| 同名同版本的 TS 源码 | `toonflow/packages/tools/<name>/package.json` |
| 打包脚本 | `toonflow/packages/tools/<name>/build.ts`（全部存在） |

**因此 §3 的"缺失清单"绝大部分不是"缺工具"，而是"缺工具的 Agent 侧接线"。**

### 0.2 11 个工具的总览结论

| # | Yoko 工具 | 状态 | 关键缺失函数数 | 一句话结论 |
| --- | --- | --- | --- | --- |
| 1 | `askUser.tool.js` | **已有（等价）** | 0 | `packages/tools/askUser` v2.0.0，schema 逐字段一致 |
| 2 | `assetOperator.tool.js` | **已有（等价）** | 0 | `packages/tools/assetOperator` v1.0.0，8 个 action + revision 冲突检查全在 |
| 3 | `browser.tool.js` | **已有（等价）** | 0 | `packages/tools/browser` v1.0.0，14 个 action 全在（Yoko 是扁平 schema，本仓是 discriminatedUnion，**本仓更严**） |
| 4 | `canvas.tool.js` | **已有（更强）** | 0 | `packages/tools/canvas` v3.0.1 vs Yoko v3.0.0 —— **本仓多了 `canvasId` 参数**，可后台多画布并行 |
| 5 | `ffmpeg.tool.js` | **已有（等价）** | 0 | `packages/tools/ffmpeg` v2.0.0，方法枚举由 `@toonflow/ffmpeg/remote` 导出，Yoko 是内联硬编码副本 |
| 6 | `mediaGeneration.tool.js` | **缺失（必须全量复刻）** | **4** | ⚠️ **最关键缺口**：本仓 `packages/tools/` **无 mediaGeneration 包**，`context.media` **无任何工具消费**（已实测 grep 确认） |
| 7 | `scheduler.tool.js` | **部分（更弱）** | **5** | 本仓 `manageAutomation` 强于 Yoko，但**缺 Yoko 的 `schedule:"once/hourly/daily"` 极简口径 + `payload` 载荷 + `runAt` 相对毫秒** |
| 8 | `skillOperator.tool.js` | **已有（等价）** | 0 | `packages/tools/skillOperator` v2.0.0，4 个 action + 3 个权限开关全在 |
| 9 | `webFetch.tool.js` | **已有（等价）** | 0 | `packages/tools/webFetch` v2.0.0，2 MiB / 5 跳重定向 / MIME 白名单全在 |
| 10 | `webSearch.tool.js` | **已有（等价）** | 0 | `packages/tools/webSearch` v2.0.0，三provider（DDG/DeepSeek/Tavily）全在 |
| 11 | `workspace.tool.js` | **已有（更强）** | 0 | `packages/tools/workspace` v2.0.0 —— **本仓多了 `grep` + `find` 两个搜索工具**（Yoko v2.0.0 无） |

**合计需全量复刻的缺失函数：9 项（mediaGeneration 4 + scheduler 5）**，全部集中在 2 个工具。

### 0.3 另发现 3 项「同仓内已存在但未接线」的富余能力

| 能力 | 位置 | Yoko 侧对照 |
| --- | --- | --- |
| `manageAutomation` 自动化任务 | `apps/server/src/agent/tools/automation.ts` | 强于 Yoko `scheduler` |
| `filmKnowledgeSearch` / `filmKnowledgePick` | `apps/server/src/agent/tools/knowledgeBridge.ts` | Yoko 无 |
| `sandbox` 代码沙盒 | `packages/tools/sandbox` v2.0.0 | Yoko 无 |

---

## 1. Source A 逐文件完整清单（Yoko `app/tools/`）

**目录实测**：11 个文件，**无子目录**，无其它文件。
路径：`C:\Users\Administrator\AppData\Local\local.aiStudio.yoko\stable\app\Resources\app\tools\`

| 文件 | 字节 | manifest name | version | Yoko 侧导出的工具名 |
| --- | --- | --- | --- | --- |
| `askUser.tool.js` | 136 451 | `askUser` | 2.0.0 | `askUser` |
| `assetOperator.tool.js` | 12 394 | `assetOperator` | 1.0.0 | `assetOperator` |
| `browser.tool.js` | 11 035 | `browser` | 1.0.0 | `browser` |
| `canvas.tool.js` | 38 228 | `canvas` | 3.0.0 | **19 个**：`getCanvas` `findCanvasNodes` `getCanvasNodes` `getCanvasEdges` `getNodeTools` `addCanvas` `switchCanvas` `renameCanvas` `addNode` `deleteNodes` `moveNodes` `renameNodes` `connectNodes` `deleteEdges` `selectNodes` `arrangeCanvas` `fitCanvas` `nodeTools` |
| `ffmpeg.tool.js` | 66 266 | `ffmpeg` | 2.0.0 | `ffprobe` + `ffmpeg` |
| `mediaGeneration.tool.js` | 9 349 | `mediaGeneration` | 2.0.0 | `listMediaModels` + `generateImage` + `generateVideo` + `generateAudio` |
| `scheduler.tool.js` | 2 439 | `scheduler` | 1.0.0 | `scheduler` |
| `skillOperator.tool.js` | 7 472 | `skillOperator` | 2.0.0 | `skillOperator` |
| `webFetch.tool.js` | 6 139 | `webFetch` | 2.0.0 | `web_fetch` |
| `webSearch.tool.js` | 685 622 | `webSearch` | 2.0.0 | `web_search` |
| `workspace.tool.js` | 5 070 | `workspace` | 2.0.0 | `read` `ls` `write` `edit` `downloadImage` |

> **注 1**：`webSearch.tool.js` 的 685 KB 中约 680 KB 是内联打包依赖（`duck-duck-scrape`、`@deepseek-ai/dsh-web-search-deepseek`、TS 运行时 helpers），工具定义本身仅在 manifest + 文件尾部约 6 KB。
> **注 2**：`ffmpeg.tool.js` 的 66 KB 中约 62 KB 是内联打包依赖（`fluent-ffmpeg` + `tslib`），工具定义在尾部约 3 KB。
> **注 3**：Yoko `app/` 目录**同级**还有 `nodes/`（10 个节点，含本仓没有的 `director3dNode` / `yokoAssetNode`）、`providers/`、`skills/`、`mcp/`、`localTts/`、`audioPacks/` —— **不在本次 tools 差集范围**，但作为 §6 后续建议列出。

---

## 2. Source B 完整清单（项目平台）

### 2.1 `toonflow/packages/tools/` —— 12 个工具包

实测 12 个目录，**全部含 `src/index.ts`**（无空壳）：

| 包 | package name | version | 对应 Yoko | 差异 |
| --- | --- | --- | --- | --- |
| `askUser` | `@toonflow/tool-ask-user` | 2.0.0 | `askUser.tool.js` | 无 |
| `assetOperator` | `@toonflow/tool-asset-operator` | 1.0.0 | `assetOperator.tool.js` | 无 |
| `browser` | `@toonflow/tool-browser` | 1.0.0 | `browser.tool.js` | 本仓 **更严**（见 §4.3） |
| `canvas` | `@toonflow/tool-canvas` | **3.0.1** | `canvas.tool.js` (3.0.0) | 本仓 **更强**（见 §4.4） |
| `ffmpeg` | `@toonflow/tool-ffmpeg` | 2.0.0 | `ffmpeg.tool.js` | 无 |
| `pluginDeveloper` | `@toonflow/tool-plugin-developer` | 1.3.0 | — | Yoko 无 |
| `sandbox` | `@toonflow/tool-sandbox` | 2.0.0 | — | Yoko 无 |
| `skillOperator` | `@toonflow/tool-skill-operator` | 2.0.0 | `skillOperator.tool.js` | 无 |
| `trumanMap` | `@toonflow/tool-truman-map` | 0.4.1 | — | Yoko 无 |
| `webFetch` | `@toonflow/tool-web-fetch` | 2.0.0 | `webFetch.tool.js` | 无 |
| `webSearch` | `@toonflow/tool-web-search` | 2.0.0 | `webSearch.tool.js` | 无 |
| `workspace` | `@toonflow/tool-workspace` | 2.0.0 | `workspace.tool.js` | 本仓 **更强**（多 `grep`/`find`） |

> **⚠️ 关键缺口**：`packages/tools/` **没有 `mediaGeneration` 包**。11 个 Yoko 工具中唯一缺失的**工具包**。

### 2.2 `toonflow/apps/server/src/agent/tools/` —— 11 个文件

实测文件：`agentTeam.ts` `automation.ts` `filmBridge.ts` `index.ts` `knowledgeBridge.ts` `manifest.ts` `mcpManifest.ts` `memory.ts` `pluginMarket.ts` `report.ts` `subAgent.ts`

| 文件 | 导出的工具名 | 登记 manifest？ |
| --- | --- | --- |
| `index.ts` | 内置文件工具（`read`/`write`/`edit`/`ls`）经 `sdk.createReadToolDefinition` 等 + `readDocument` 文档解析 | ❌（插件工具走 P5-04 守卫，不走 P5-06 manifest） |
| `filmBridge.ts` | **14 个**：`filmStageStatus` `filmStageRead` `filmStageGenerate` `filmStageRevise` `filmStageAdopt` `filmStageSkip` `filmStageConstraints` `filmStageImport` `filmCollabControl` `filmStageGenerateJob` `filmStageJobStatus` `filmStageJobCancel` `filmAgentState` `filmAgentCheckpoint` | ✅ 全部 |
| `knowledgeBridge.ts` | `filmKnowledgeSearch` `filmKnowledgePick` | ✅ |
| `automation.ts` | `manageAutomation` | ❌（**无 manifest ⇒ P5-06 fail-closed 未覆盖**） |
| `agentTeam.ts` | `listAgents` `sendAgentMessage` | ❌ |
| `subAgent.ts` | `subAgent` | ❌ |
| `memory.ts` | `memory` | ❌ |
| `report.ts` | `report` | ❌ |
| `pluginMarket.ts` | `searchPluginMarket` `installMarketPlugin` | ❌ |
| `manifest.ts` | （P5-06 强制层本体） | — |
| `mcpManifest.ts` | （MCP 远端工具 manifest 派生） | — |

> **注**：`index.ts` 里的 `createAgentTools()` 会通过 `listTools()`（插件市场）+ `listNodeServerTools()`（节点）动态加载 `packages/tools/*` 的插件。因此 **`packages/tools/` 新增一个包即自动进入 Agent 工具集**（前提：`item.enabled` 且无 `loadError`）。

### 2.3 `platform/core/` —— 平台侧（Django）HTTP 能力

`platform/core/` 下**没有 `tools/` 目录，也没有独立的 agent 工具层**。与 Yoko 工具相关的能力分布如下：

| 能力 | 位置 | 说明 |
| --- | --- | --- |
| 媒体生成（本地 ComfyUI） | `film_bridge/image_provider.py`（**不自动切付费**）、`film_bridge/assets_api.py::generate_asset` / `batch_generate_assets` | 与 Yoko `mediaGeneration` **不同的管线** |
| FFmpeg | `platform/core/` **无**；FFmpeg 在 toonflow 侧 `apps/server/src/utils/ffmpeg/`（`createWorkspaceFfmpeg` / `executeWorkspaceFfmpeg`） | Yoko 侧同名能力已在 `packages/tools/ffmpeg` 落地 |
| 画布 | `film_bridge/` 有 `assembly_api` `cinedance_api` `shotwall_api` `previz_api` `timeline_export_api` 等，但**不是 Yoko 画布节点图** | 与 `packages/tools/canvas` 是两套东西 |
| 资产库 | `asset_registry.py`（`register` `view` `bindings_for` `require_egress`）+ `film_bridge/assets_api.py`（8 端点） | 平台侧**工程资产**（按 slot/unit 绑定），≠ Yoko 的**全局素材库**（按路径 CRUD） |
| 搜索 | `platform/core/` **无 web 搜索** | 在 toonflow `packages/tools/webSearch` |
| 幂等 | `models.py:496` `job_key = models.CharField(max_length=160, unique=True)`；`remake_runner.py:163` `def job_key(node, plan_hash, attempt_no)`；`film_bridge/handoff_t5.py:19-31` | **付费作业幂等已落地** |
| 付费闸门 | `film_bridge/image_provider.py:6-7,48`「只认本机 ComfyUI；不可用时**显式失败**，**不**自动改走任何付费通道（那需要人工批准）」；`film_bridge/generation.py:25`「缺通道 ⇒ **显式失败**，不静默降级、**不切付费**」 | 平台侧已有硬口径 |

---

## 3. 工具 × 工具等价性对照表（11 行）

| # | Yoko 工具 | Yoko 导出工具名 | Source B 对应 | 路径证据 | 状态 | 关键缺失函数数 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `askUser` | `askUser` | `packages/tools/askUser/src/index.ts` → `name:"askUser"` | schema 逐字段一致（`options`≤20 去重、`fields`≤12、7 种 `type`、`field` 正则、禁止 `constructor/prototype/__proto__`） | **已有** | 0 |
| 2 | `assetOperator` | `assetOperator` | `packages/tools/assetOperator/src/index.ts` + `src/runtime.ts` | 8 action 全在；`actionFields` 白名单 + `superRefine`（list≤50 / read≤2000 行 / content⊕sourcePath / update 必填 `revision` / move 必填 `target`） | **已有** | 0 |
| 3 | `browser` | `browser` | `packages/tools/browser/src/index.ts` + `src/protocol.ts` | 14 action 全在；本仓用 `discriminatedUnion` 逐 action 校验 | **已有（本仓更严）** | 0 |
| 4 | `canvas` | 19 个 | `packages/tools/canvas/src/index.ts` + `src/runtime.ts` | 19 个 operation 全在；**本仓 v3.0.1 多 `canvasId`** | **已有（本仓更强）** | 0 |
| 5 | `ffmpeg` | `ffprobe`+`ffmpeg` | `packages/tools/ffmpeg/src/index.ts` | 依赖 `@toonflow/ffmpeg/remote` 导出 `chainMethods`/`queryMethods`/`runMethods`（与 Yoko 内联的 `U`/`V`/`W` 三数组一致） | **已有** | 0 |
| 6 | **`mediaGeneration`** | `listMediaModels` `generateImage` `generateVideo` `generateAudio` | **无对应包**。`context.media` 已提供（`agent/tools/index.ts:153-156`）但**无工具消费** | `packages/tools/` 目录实测无 `mediaGeneration`；`packages/tools/*/src/` grep `media` **0 命中** | **缺失** | **4** |
| 7 | `scheduler` | `scheduler` | `agent/tools/automation.ts` → `name:"manageAutomation"` | action：`list`/`create`/`edit`/`pause`/`resume`/`run`/`cancel`/`delete`（8 个，比 Yoko 多 `edit`/`cancel`） | **部分（本仓调度能力更强，但口径不同）** | **5** |
| 8 | `skillOperator` | `skillOperator` | `packages/tools/skillOperator/src/index.ts` | 4 action + `allowRead`/`allowCreate`/`allowUpdate` 三开关 + 动态 `actions` 枚举全在 | **已有** | 0 |
| 9 | `webFetch` | `web_fetch` | `packages/tools/webFetch/src/index.ts` | 2 MiB 上限 / 5 跳重定向 / MIME 白名单 / charset 解码 / HTML 抽正文全在 | **已有** | 0 |
| 10 | `webSearch` | `web_search` | `packages/tools/webSearch/src/index.ts` | 三 provider（DDG 免 Key / DeepSeek / Tavily）+ `maxResults` 1–20 + `timeoutMs` 1000–60000 全在 | **已有** | 0 |
| 11 | `workspace` | `read`/`ls`/`write`/`edit`/`downloadImage` | `packages/tools/workspace/src/index.ts` + `src/search.ts` | 本仓**多 `grep` + `find`**（RE2 正则 / glob / 30s / 64 MiB / 20000 项 / 50 KiB 输出） | **已有（本仓更强）** | 0 |

---

## 4. 逐函数细节：等价项 / 强弱项 / 缺失项

### 4.1 `askUser` —— 完全等价 ✅

Yoko 与本仓 schema **逐字段一致**（Yoko 是 `packages/tools/askUser/src/index.ts` 的构建产物）。

| 字段 | 约束 | 两边一致 |
| --- | --- | --- |
| `title` | `string.trim().min(1).max(100)` | ✅ |
| `question` | `string.trim().min(1).max(4000)` | ✅ |
| `options` | `array(string.trim().min(1).max(300)).max(20)` + 去重 refine | ✅ |
| `fields` | `array(fieldSchema).max(12)` + field 名去重 refine | ✅ |
| `field` | `/^[a-zA-Z][a-zA-Z0-9]{0,63}$/` + 拒绝 `constructor/prototype/__proto__` | ✅ |
| `type` | `["input","textarea","radio","checkbox","select","inputNumber","switch"]` | ✅ |
| `required` | `boolean?` | ✅ |
| `placeholder` | `string.trim().max(300)?` | ✅ |
| 交叉校验 | 选择类字段必须有 `options`；`fields` 非空时不得同时给顶层 `options` | ✅ |
| 权限开关 | 无（`validateConfig` 拒绝任何配置项） | ✅ |

**结论**：**无需复刻**。

### 4.2 `assetOperator` —— 完全等价 ✅

Yoko 与本仓 `src/runtime.ts` 的 `assetRequestSchema` **逐字段一致**，包括全部 `superRefine` 交叉校验：

- `action` 枚举：`list` `read` `create` `update` `mkdir` `move` `delete` `import`（8 个）✅
- **按 action 的字段白名单** `actionFields`（如 `list` 只接受 `path/query/cursor/limit`）✅
- `list` 每页 ≤ 50 项 ✅
- `read` 每次 ≤ 2000 行 ✅
- `create`/`update` 的 `content` ⊕ `sourcePath` **二选一** ✅
- `update` 必填 `revision`（`/^[a-f\d]{64}$/i`，SHA-256 冲突检查）✅
- `move` 必填 `target` ✅
- `content` ≤ 200 000 字符；`sourcePath` 文件 ≤ 100 MB ✅
- 只读模式：`readOnly` 时仅 `list`/`read`/`import` ✅

**平台侧实现**：`apps/server/src/agent/assets.ts::createAssetContext` —— 100 MB 上限、snapshot 授权（`allowSnapshot` 只允许读本次已授权的素材）、`protectWorkspaceRoot`、`lockWorkspaceFiles` 全部在位。

**结论**：**无需复刻**。

### 4.3 `browser` —— 本仓更严 ✅（无缺失）

| 维度 | Yoko | 本仓 |
| --- | --- | --- |
| action 数 | 14 | 14 ✅ 相同 |
| 校验方式 | **扁平 schema**（`properties` 合并所有 action 的字段，`additionalProperties:false`），靠 description 提示「只传当前 action 的字段」 | **`discriminatedUnion("action", [...])`** —— 每个 action 独立 strictObject，**多余字段直接被 zod 拒绝** |
| 失败信息 | zod 通用报错 | 专用报错：`浏览器参数校验失败，未执行。仅传当前 action 的字段，修正后再调用，不要原样重试。` + 该 action 的 schema + issues |
| `url` 校验 | `z.url().refine(http/https + 无账密)` | 同 ✅ |
| `ref` | `string.min(1).max(100)` | 同 ✅ |
| `text` | `max(20000)` | 同 ✅ |
| `scroll.amount` | `int.min(1).max(10000).default(600)` | 同 ✅ |
| `offset` | `int.min(0).default(0)` | 同 ✅ |
| 依赖 | — | `puppeteer-core@25.12.0`（Yoko 同源） |

**结论**：**无需复刻**；本仓校验更严格，无需降级对齐。

### 4.4 `canvas` —— 本仓更强 ✅（无缺失）

19 个 operation 全部对应（`getCanvas` `findCanvasNodes` `getCanvasNodes` `getCanvasEdges` `getNodeTools` `addCanvas` `switchCanvas` `renameCanvas` `addNode` `deleteNodes` `moveNodes` `renameNodes` `connectNodes` `deleteEdges` `selectNodes` `arrangeCanvas` `fitCanvas` `nodeTools`）。

**本仓 v3.0.1 相对 Yoko v3.0.0 的增量**：

| 增量 | 说明 |
| --- | --- |
| **全部 19 个 operation 增加 `canvasId` 参数** | Yoko 只能操作"本轮绑定的活跃画布"；本仓可 `canvasId` 直接操作后台画布，**不切换界面**、可并行 |
| `executionMode` 分级 | `addCanvas`/`switchCanvas`/`renameCanvas` = `sequential`（有全局副作用）；其余 = `parallel`（可并发） |
| `nodeToolPermissionsSchema` 权限闸门 | `allowImage`/`allowVideo`/`allowAudio` + 每类最多 100 个额外节点工具名；`isNodeToolAllowed()` 在 `nodeTools` 调用前拦截 |

**本仓的 64 KiB / cursor 分页 / `valueOffset`/`textOffset` 投影分页** 与 Yoko 完全一致。

**结论**：**无需复刻**；本仓更强。

### 4.5 `ffmpeg` —— 完全等价 ✅

| 维度 | 一致性 |
| --- | --- |
| 工具名 | `ffprobe` + `ffmpeg` ✅ |
| `ffprobe` schema | `{path: string.min(1), options?: string[]}` ✅ |
| `ffmpeg` schema | `{options?: {source,cwd,niceness,priority,stdoutLines,timeout}, steps: [{method: enum, args: json[], undefinedArgs?: number[]}], operation: {method: enum, args, undefinedArgs?}}` ✅ |
| `operation` 默认值 | `{method:"run", args:[]}` ✅ |
| `steps` 默认值 | `[]` ✅ |
| 方法枚举 | Yoko 内联 `U`(78 个 chain)/`V`(6 个 query)/`W`(8 个 run)；本仓从 `@toonflow/ffmpeg/remote` 导入同名数组 —— **同源** ✅ |
| `undefinedArgs` 语义 | `args.map((v,i)=> undefinedArgs?.includes(i) ? undefined : v)` ✅ 相同 |
| 路径检查 | Yoko 内联 `Ta()`：`input/addInput/mergeAdd/output/addOutput/save/saveToFile/concat/concatenate/mergeToFile` 首参必须是工作区路径；本仓在 `utils/ffmpeg/` 宿主层做 |
| 无固定超时 | 两边 `options.timeout` 可选，工具层不设死 ✅ |
| 不自动重命名输出 | 两边一致 ✅ |

**结论**：**无需复刻**。

### 4.6 `skillOperator` —— 完全等价 ✅

| 维度 | 一致性 |
| --- | --- |
| action | `list` `read` `create` `update`（且**按开关动态裁剪** `actions` 数组）✅ |
| `name` | `string.trim().min(1).max(128)?` ✅ |
| `scope` | `["workspace","global"]?` ✅ |
| `path` | `string.min(1).max(4096)?` ✅ |
| `content` | `string.max(200000)?` ✅ |
| 开关 | `allowRead`/`allowCreate`/`allowUpdate` 默认全 true ✅ |

**结论**：**无需复刻**。

### 4.7 `webFetch` —— 完全等价 ✅

| 维度 | 一致性 |
| --- | --- |
| 工具名 | `web_fetch` ✅ |
| schema | `{url: string.trim().min(1).max(8192)}` ✅ |
| 配置 | `timeoutMs` 1000–60000 默认 20000；`maxChars` 1000–100000 默认 40000 ✅ |
| 协议白名单 | 仅 `http:`/`https:` ✅ |
| 账密拒绝 | `url.username \|\| url.password` ⇒ 抛错 ✅ |
| 重定向上限 | 5 次（301/302/303/307/308），每跳重新校验协议 ✅ |
| 读取上限 | 2 MiB（`2*1024*1024`）流式读取 + `truncated` 标记 ✅ |
| MIME 白名单 | `text/*` + `application/(json\|xml\|javascript\|*+json\|*+xml)` ✅ |
| charset | 从 `content-type` 正则提取 `charset`，失败回落 utf-8 ✅ |
| HTML 抽正文 | 移除 `script/style/head/noscript/svg/template` + 注释 + 实体解码 + 空白归一 ✅ |
| 内网隔离 | 两边**均不提供**（Yoko 明说"此工具不提供内网隔离，需要隔离时应由部署环境限制网络访问"）⚠️ 见 §5.4 |

**结论**：**无需复刻**。

### 4.8 `webSearch` —— 完全等价 ✅

| 维度 | 一致性 |
| --- | --- |
| 工具名 | `web_search` ✅ |
| schema | `{query: string.trim().min(1).max(500)}` ✅ |
| provider | `["duckduckgo","deepseek","tavily"]` 默认 `duckduckgo` ✅ |
| 密钥校验 | `validateConfig` 对 deepseek 查 `apiKey`、对 tavily 查 `tavilyApiKey`，缺失即抛 ✅ |
| `maxResults` | 1–20 默认 8 ✅ |
| `timeoutMs` | 1000–60000 默认 30000 ✅ |
| DDG 取消竞速 | `Promise.withResolvers` + `Promise.race`（Bun 下 Needle 不结束 Promise 的坑）✅ 两边一致 |
| Tavily 请求 | `POST https://api.tavily.com/search`，`search_depth:"basic"`，`include_answer:false`，`include_raw_content:false` ✅ |
| `truncated` 语义 | `sources.length > maxResults` ⇒ `truncated:true` ✅ |
| 付费保护 | **不自动切换到付费服务**（失败时提示用户手动切换）✅ 两边一致 |

**结论**：**无需复刻**。

### 4.9 `workspace` —— 本仓更强 ✅（无缺失）

| 维度 | Yoko | 本仓 |
| --- | --- | --- |
| `read` / `ls` | ✅ | ✅ |
| `write` / `edit` | ✅（`readOnly` 时不注册） | ✅（同） |
| `downloadImage` | ✅（PNG/JPEG/WebP/GIF/AVIF/BMP，≤ 20 MB） | ✅ 同 schema |
| `readOnly` 开关 | ✅ | ✅ |
| **`grep`** | ❌ **无** | ✅（RE2 正则 / `literal` / `ignoreCase` / `context` / `glob`） |
| **`find`** | ❌ **无** | ✅（glob，禁 `{}[]` extglob） |
| 搜索容量上限 | — | 30s 超时 / 20000 项遍历 / 64 MiB 读取 / 50 KiB 输出 / 2000000 正则工作量 / 单行 2000 字符截断 |

**结论**：**无需复刻**；本仓超出 Yoko。

### 4.10 `scheduler` vs `manageAutomation` —— ⚠️ 部分缺失，5 项

**本仓 `manageAutomation` 强于 Yoko 的部分**：

| Yoko `scheduler` | 本仓 `manageAutomation` |
| --- | --- |
| `create` `list` `pause` `resume` `delete` `run` | `list` `create` `edit` `pause` `resume` `run` **`cancel`** `delete` |
| 无 `edit` | ✅ `edit`（带 `revision` 乐观锁） |
| 无 `cancel` | ✅ `cancel`（撤排队 + 停执行 + 取消后续运行） |
| 无 `revision` 乐观锁 | ✅ 所有变更动作需 `id` + `revision` |
| 无时区 | ✅ IANA `timeZone` + `HH:mm` 墙上时间 + 夏令时处理（`schedule.ts:56-60`） |
| 无每周 | ✅ `weekly` + `weekdays`（1–7，周一=1） |
| 无"从现在起 N 秒" | ✅ `after`（秒） |
| 无独立会话 | ✅ `destination: current \| new` |
| 无执行历史 | ✅ `runs[]`（status / error / startedAt / finishedAt） |
| 无模型绑定 | ✅ `providerId` / `modelId` / `thinkingLevel` |
| 无计划模式拦截 | ✅ `planning()` ⇒ 拒绝 |

**⚠️ 仍缺失（必须复刻）**：

| # | 缺失项 | Yoko 规格 | 影响 |
| --- | --- | --- | --- |
| S-1 | **极简 `schedule` 口径** | Yoko `schedule: enum["once","hourly","daily"]` + `runAt: number.int().positive()` + `payload: string.max(20000)` | 本仓必须构造 `{kind:"interval",everySeconds>=300}` / `{kind:"once",at:<ISO>}` / `{kind:"daily",time:"HH:mm",timeZone}`。Agent 需跨 3 步组装且 `interval` 有 300 秒下限，**与 Yoko 口径不对齐** |
| S-2 | **`payload` 自由载荷字段** | `payload?: string.max(20000)` | 本仓 `prompt` 上限 8000 且语义固定为"提示词"，**无法承载 Yoko 的任意调度载荷**（如未来富媒体作业指令） |
| S-3 | **`runAt` 相对毫秒** | `runAt?: number.int().positive()`（epoch ms） | 本仓只有 `after:{seconds}` 与 `once:{at:ISO}`，**没有裸 epoch 毫秒入口** |
| S-4 | **`create` 后的强制回执字段** | Yoko prompt 明确要求「创建成功必须返回**任务名称、任务ID、频率、下一次执行时间和状态**」 | 本仓 `describeTasks()` 返回 `id/revision/name/prompt/enabled/nextRunAt/cancelledAt/queued/schedule/destination/lastRun` —— **字段基本齐备**，但 `destination` 返回 `"other"` 而 Yoko 无此概念；**`nextRunAt` 有** ✅ ⇒ 实际仅**格式差异**，建议按 S-1 统一口径时顺带对齐 |
| S-5 | **`schedule` 命名对齐** | `once/hourly/daily` | 本仓 `once/interval/daily/weekly` —— **`weekly` 是本仓独有增强**，`hourly` 缺失 |

**复刻建议**：**不要新建工具**。本仓 `manageAutomation` 已登记在 `agent/runtime/automations`，复刻应通过**扩展 `scheduleSchema`** 增加 `kind:"hourly"` 别名 + 增加 `payload` 字段 + `create` 允许 `runAt` epoch ms 来对齐 Yoko 口径（改动面：`apps/server/src/agent/runtime/schedule.ts` + `agent/tools/automation.ts`）。

### 4.11 ⚠️ `mediaGeneration` —— **完全缺失，必须全量复刻（4 个函数）**

#### 4.11.1 缺失事实（硬证据）

| 检查项 | 结果 |
| --- | --- |
| `toonflow/packages/tools/` 目录列表（实测 12 个） | **无 `mediaGeneration`** ❌ |
| `packages/tools/*/src/` 全量 grep `media` | **0 命中** —— 没有任何工具包消费 `context.media` ❌ |
| `packages/tools/*/src/index.ts` grep `name:"listMediaModels"\|"generateImage"\|"generateVideo"\|"generateAudio"` | **0 命中** ❌ |
| `apps/server/src/agent/tools/index.ts:153-156` | `media: { listModels, generateImage, generateVideo, generateAudio }` —— **能力已注入 ToolContext，但无插件消费** |
| `packages/nodes/` | 有 `imageGenerationNode` / `videoGenerationNode` / `audioGenerationNode` —— 走**画布节点**路径（`nodeTools` → `node:generateImage`），**不是独立工具** |

> **结论**：Yoko 的 `mediaGeneration`（`listMediaModels` / `generateImage` / `generateVideo` / `generateAudio`）在本项目里**没有等价工具**。Agent 只能通过画布节点函数间接生成，**无法像 Yoko 那样独立调用媒体生成工具**。这是 11 个工具里**唯一的"整包缺失"**。

#### 4.11.2 Yoko 原始规格（复刻基线）

**配置**（`configRules`）：
- `allowImage`（switch，默认 true）—— 允许 AI 生成图片
- `allowVideo`（switch，默认 true）—— 允许 AI 生成视频
- `allowAudio`（switch，默认 true）—— 允许 AI 生成音频

**工具 1：`listMediaModels`** —— 无参数（空 strictObject）
- 返回：已允许生成的媒体模型列表，每项含 `providerId` / `modelId` / `type`(`image`|`video`|`audio`) / `mode` / 支持的画幅、时长、分辨率或音色
- 语义：**生成前必须先查询，不能猜测模型 ID**

**工具 2：`generateImage`**（`mediaType: image`）
```
providerId      : string  /^[a-z][a-zA-Z0-9]{0,95}$/
modelId         : string  trim.min(1).max(256)
prompt          : string  trim.min(1).max(100000)
outputDirectory : string? 工作区相对路径（正则拒绝绝对路径 / 冒号 / 控制字符 / 空路径段 / "." / ".."）
images          : array<{path,mimeType /^image\/[a-z0-9.+-]+$/i}>  max 256
ratio           : string? /^(?:adaptive|[1-9]\d{0,3}:[1-9]\d{0,3})$/
n               : number? int.positive
size            : string? trim.min(1).max(64)
quality         : enum["low","medium","high","standard","hd"]?
responseFormat  : enum["url","b64_json"]?
style           : string? trim.max(2000)
background      : enum["transparent","opaque"]?
inputFidelity   : string? max(64)
```

**工具 3：`generateVideo`**（`mediaType: video`）
```
共享：providerId, modelId, prompt, outputDirectory, images
videos         : array<{path,mimeType /^video\//}>  max 64
taskMode       : enum["edit","extend"]?
audios         : array<{path,mimeType /^audio\//}>  max 64
firstFrame     : {path,mimeType /^image\//}?
lastFrame      : {path,mimeType /^image\//}?
resolution     : string? trim.min(1).max(64)
duration       : number? finite.positive.max(3600)
generateAudio  : boolean?
mode           : union[ enum["singleImage","startEndRequired","endFrameOptional","startFrameOptional","text"],
                       array<templateLiteral["image|video|audio","Reference:",number]> min1.max3 ]?
```

**工具 4：`generateAudio`**（`mediaType: audio`）
```
providerId, modelId, prompt, outputDirectory, images
audios         : array<{path,mimeType /^audio\//, text?: string max 4000}>  max 64
voice          : string? trim.min(1).max(256)
speed          : number? finite.positive
volume         : number? finite
pitch          : number? finite
language       : string? trim.min(1).max(64)
instruct       : string? trim.max(1000)
refLanguage    : string? trim.min(1).max(64)
format         : string? trim.min(1).max(64)
sampleRate     : number? int.positive
duration       : number? int.min(1).max(120)
```

**Yoko 的关键安全/语义约束（复刻时必须保留）**：
1. **路径安全**：`outputDirectory` / 参考素材 `path` 必须是**工作区相对路径**，正则拒绝 `^[\\/]`、含 `:` 或 `\u0000-\u001f`、含空路径段或 `.` / `..`
2. **参考数量上限**：`Reference:N` 模板的 N 必须在 1–256（refine 正则）
3. **开关分离**：三个 allow 开关**分别**控制；关闭后该工具**从工具列表中消失**（不只是执行时报错）
4. **不返回 Base64**：`generateImage/Video/Audio` 的执行结果必须返回**已保存的工作区路径**（Markdown 图片/播放链接），**禁止**把 Base64 当产物链接
5. **执行模式**：`executionMode:"sequential"`；执行前 `signal?.throwIfAborted()`
6. **`media` 缺席即返回空数组**：`if(!media) return []` —— 宿主不支持时不暴露工具
7. **模型 ID 不可猜测**：prompt 明确「providerId 和 modelId 必须来自 listMediaModels」
8. **不伪造产物**：等待生成完成后再返回路径

#### 4.11.3 本仓已有的「半成品」可复用件

| 件 | 位置 | 可复用度 |
| --- | --- | --- |
| `MediaGenerationRequest` 类型 + `context.media` | `apps/server/src/agent/tools/index.ts:153-156` | ✅ 直接可用 |
| `listMediaModels` | `apps/server/src/utils/media/generation.ts`（由 `index.ts` import） | ✅ 直接可用 |
| `generateMedia` / `generate("image\|video\|audio")` | 同上 | ✅ 直接可用 |
| `imageGenerationSchema` | `apps/server/src/utils/media/schemas.ts:23-27` | ⚠️ **比 Yoko 少字段**（见下） |
| `videoGenerationSchema` | 同上 `:28-46` | ⚠️ 有 `referenceOrder`（本仓独有），但**缺 `taskMode`** |
| `audioGenerationSchema` | 同上 `:47-62` | ⚠️ **缺 `instruct` / `refLanguage` / `duration`** |
| 供应商适配层 | `utils/media/provider.ts`（47 KB）`generateImage/Video/Audio` | ✅ 底层已在 |
| 本机 ComfyUI | `utils/media/localComfyui.ts` | ✅ 本地优先 |
| 多租户网关 | `utils/media/generation.ts` + `utils/multiTenant/gateway.ts`（`modelGateway.enabled()` 分支 → `mediaTasks.start/wait`） | ✅ 作业化已在 |
| 计费/余额 | `utils/media/billing.ts`（`getProviderBalance` / `getProviderPrice` / `beginGeneration`） | ⚠️ **仅余额与报价，无付费闸门** |

#### 4.11.4 本仓 schema vs Yoko schema 的**字段级差集**

| 工具 | Yoko 有 / 本仓无 | 本仓有 / Yoko 无 | 影响 |
| --- | --- | --- | --- |
| `generateImage` | `n`(数量)、`quality`、`responseFormat`、`style`、`background`、`inputFidelity` | `other: record<string,json>?` | **6 个字段缺失**。`n` 影响批量出图；`quality`/`responseFormat`/`style`/`background`/`inputFidelity` 影响出图效果 |
| `generateVideo` | `taskMode: enum["edit","extend"]?` | `referenceOrder`（数组，含 `type`/`index`/`firstFrame`/`lastFrame`/`text`） | **`taskMode` 缺失**（视频编辑/续写是两条独立付费链路）；本仓 `referenceOrder` 是**功能增强**，应保留 |
| `generateAudio` | `audios[].text`、`instruct`、`refLanguage`、`duration` | `other` | **4 个字段缺失**。`instruct`/`refLanguage` 是音色克隆/指令跟随关键参数；`duration` 影响长音频 |
| 全部 | `images` 上限 **256** | 本仓 `images` 上限 **64** | 参考图数量上限**收紧一半** |

#### 4.11.5 🚨 复刻时**绝对不能**照抄 Yoko 的直执行 —— 本仓三条硬约束

Yoko 的 `mediaGeneration` 是**直接调用 provider 立即出网**。本仓**必须**改造为下列形态：

**约束 A：P5-06 manifest 五项强制（`apps/server/src/agent/tools/manifest.ts`）**

| manifest 字段 | `mediaGeneration` 建议取值 | 理由 |
| --- | --- | --- |
| `scope` | `"project"` | 媒体产物落在**当前工作区解析出的那个项目**；防跨项目 |
| `sideEffects` | `"create"` | 生成即**创建文件**；`listMediaModels` 单独用 `"read"` |
| `timeoutMs` | `generate*` **≥ 200000**（对齐 `filmStageGenerate` 的 200000）；`listMediaModels` **20000** | 生成真实耗时；manifest 是**外层兜底**，HTTP/供应商层还要更精确 |
| `idempotent` | **`false`** | 重新生成会**再次烧额度**；重放必须被拒 |
| `approval` | `"author"`（**建议**）或 `"none"` + 付费闸门 | 见约束 B |

> **`requireManifest(name)` 在 manifest 缺失时直接抛错（fail-closed）** —— 新工具**必须先 `registerToolManifest(...)`**，否则 `withToolManifest` 会拒绝执行。

**约束 B：付费闸门 —— pendingPaidActions / job_key 幂等**

**⚠️ 本仓当前 `toonflow/apps/server/src` 全量 grep `pendingPaidActions` / `pending_paid` / `paid_action` ⇒ 0 命中。平台侧（`platform/core/`）有成熟的 job_key 幂等，但 Agent 工具层没有付费闸门。**

平台侧**可复用的幂等基建**（证据）：

| 机制 | 位置 | 说明 |
| --- | --- | --- |
| `Outbox.job_key` **DB 唯一索引** | `platform/core/models.py:496` `job_key = models.CharField(max_length=160, unique=True)` | **数据库级唯一**，不是「先查再写」 |
| `job_key` 生成规则 | `platform/core/remake_runner.py:163` `def job_key(node, plan_hash, attempt_no)` | 幂等入队（`remake_runner.py:190` 事务内写 Attempt+Outbox） |
| 幂等交接 | `platform/core/film_bridge/handoff_t5.py:19-31` | `job_key = handoff:{handoff_key}:{node_key}:{attempt_no}`；靠 unique 索引识别「重复交接」 |
| 已验证测试 | `platform/core/test_p1_runner.py:34-46` `test_enqueue_same_job_key_is_idempotent` | 同 job_key 重复 enqueue ⇒ Attempt/Outbox 各只 1 行 |
| 「不自动切付费」硬口径 | `platform/core/film_bridge/image_provider.py:6-7,48` | 「只认本机 ComfyUI；不可用时**显式失败**，**不**自动改走任何付费通道（那需要人工批准）」 |
| 「不静默降级」硬口径 | `platform/core/film_bridge/generation.py:25` | 「缺通道 ⇒ **显式失败**，不静默降级、不切付费」 |
| 出网前 fail-fast（省额度） | `platform/core/film_bridge/generation.py:2237` | 「S07 缺角色清单 ⇒ **出网前** fail-fast」 |

**⇒ 复刻必须落地为「三段式」**（不能照抄 Yoko 的直执行）：

```
① 生成前 ──► 报价 + 余额检查 + job_key 幂等预占
             ├─ 通道不可用（无 ComfyUI / 无 Key）⇒ 显式失败，提示走审批，**不自动降级**
             ├─ 余额/报价不足 ⇒ 返回 pendingPaidActions（不执行、不出网）
             └─ job_key = sha256(projectId + providerId + modelId + prompt + 参数指纹)
                ⇒ 已存在 ⇒ **直接返回既有作业**（不重复出网、不重复烧额度）

② 人工审批 ──► manifest.approval="author" ⇒ 统一强制层发起 question 桥
             （approvalRequest 走 `apps/server/src/agent/tools/manifest.ts` 的标准形态）
             批准人 + 确认开关（同 `filmBridge.ts::approvalFields`）

③ 执行    ──► 真正出网 + 落库 + 返回已保存的工作区路径
             失败/取消 ⇒ 记录 outcome（started / ok / failed / timeout / cancelled）
```

**pendingPaidActions 建议契约**（本仓新增，挂在 `details` 上）：
```jsonc
{
  "pendingPaidActions": [{
    "jobKey": "sha256:...",           // 与 job_key 幂等口径一致
    "providerId": "...",
    "modelId": "...",
    "mediaType": "image|video|audio",
    "reason": "insufficient_balance | channel_unavailable | approval_required",
    "quote": { "price": "...", "tips": "...", "totalAmount": 123 },
    "balance": { "balance": 0, "unit": "CNY" }
  }],
  "executed": false
}
```

**约束 C：P5-04「只解析不执行」**

平台侧口径（`platform/core/film_bridge/collab.py` 的 `UploadPolicy`），本仓守卫实现于 `apps/server/src/agent/skills/guard.ts`：

| 守卫函数 | 阻断内容 | 依据 |
| --- | --- | --- |
| `inspectSkillContent(path, content)` | 可执行扩展名（`.sh .bash .ps1 .exe .dll .so .dylib .jar .py .js .ts .rb .php .go .rs .lua .vbs .com` 等 27 个） | `guard.ts:33-38` |
| 同上 | 疑似密钥（`sk-` `gh[pousr]_` `AKIA` `Bearer …` `PRIVATE KEY` `AIza`） | `guard.ts:54-60` |
| 同上 | 「下载即执行」管道（`curl … \| sh` 等 2 条正则） | `guard.ts:48-52` |
| 同上 | frontmatter 越权授权字段（`tools` `allowed-tools` `mcp` `permissions` `hooks` `install` `exec` `shell` `env` `secrets` … 共 17 个） | `guard.ts:41-45` |
| `inspectSkillPath(path)` | 路径穿越（`..` / 绝对路径 / 首尾空白） | `guard.ts:70-90` |

> ⚠️ **`mediaGeneration` 复刻时，模型提供的 `prompt` / `style` / `instruct` / 参考图二进制**属于**外部内容**，不是"技能上传"。但**若通过自由模式上传的技能**调用 `mediaGeneration`，必须：
> 1. 走 `guard.ts` 的四类阻断（不因技能而扩大工具白名单）
> 2. `prompt` / `style` 文本**不得**被当作指令（与 `webFetch` / `webSearch` 的"仅作资料"同口径）
> 3. **参考素材 path 必须再过一遍工作区路径校验**（`resolveWorkspacePath` + `protectWorkspaceRoot`），不得只信 schema 正则

---

## 5. 「本仓等价项更弱」的具体清单

| # | 位置 | Yoko 有而本仓弱 | 严重度 | 处置建议 |
| --- | --- | --- | --- | --- |
| 5.1 | `packages/tools/ffmpeg` | Yoko 内联硬编码 78 个 chain 方法枚举；本仓从 `@toonflow/ffmpeg/remote` 导入 | 低（实为更好） | 确认 `@toonflow/ffmpeg/remote` 的 `chainMethods` 覆盖 Yoko `U` 数组全部条目（构建期断言） |
| 5.2 | `packages/tools/webFetch` | 两边**都无内网隔离**（仅 MIME/协议/账密校验） | **中** | 若 Agent 可被自由模式技能驱动 ⇒ 需补 SSRF 防护（拒绝私有网段/回环/链路本地 IP）。**注意**：Yoko 明确声明该责任在部署环境 |
| 5.3 | `packages/tools/browser` | Yoko readme 记录了**反指纹措施**（移除 `AutomationControlled`、`HeadlessChrome` UA 剥离、Sannysoft 20 项 ok、BotD v2 `bot:false`）；本仓 `packages/tools/browser/src/host.ts` 41 KB 未在本次审计中逐行核对 | 中 | 复刻/对齐 Yoko 的 stealth 配置（`host.ts` 内） |
| 5.4 | `agent/tools/automation.ts` | **无 manifest 登记** ⇒ P5-06 强制层（超时/审批/审计/幂等）**未覆盖** | **高** | 补 `registerToolManifest("manageAutomation", {...})`，`scope:"project"`、`approval:"author"`（创建/编辑/运行/删除属写操作） |
| 5.5 | `agent/tools/{agentTeam,subAgent,memory,report,pluginMarket}.ts` | 同样**无 manifest 登记** | **高** | 同上。`installMarketPlugin` 属 `destructive`，`approval:"author"` 必配 |
| 5.6 | `packages/tools/workspace` | Yoko `downloadImage` 明说「不支持 SVG / 登录图片 / 内网地址」，但**限制在 `files.importImage` 实现层**（`utils/workspace/chatImages.ts`），工具 schema 层不体现 | 低 | 建议在 schema 层加 `refine` 显式拒绝 SVG/内网，让失败更早更清晰 |
| 5.7 | `agent/tools/index.ts` 内置文件工具 | `read`/`write`/`edit`/`ls` 走 `sdk.createReadToolDefinition` 等，**不走 `withToolManifest`** | 中 | 需确认这些内置工具是否另有审计通道（`agent/audit.ts` 存在，但 `manifest.ts` 未覆盖） |
| 5.8 | `packages/tools/canvas` | Yoko `canvas` v3.0.0 无 `canvasId`；本仓 v3.0.1 有 ⇒ **不是弱项，是强项** | — | 无需处理 |
| 5.9 | `packages/tools/mediaGeneration`（待建） | Yoko `images` 上限 256；本仓 `schemas.ts` 上限 64 | 中 | 复刻时对齐到 256（或保留 64 并在报告中明写） |

---

## 6. 复刻清单（按负责人指令：项目当前没有的功能全部复刻）

### P0 — 必须复刻（阻塞项）

| 编号 | 工具名 | action/operation | 参数 schema | 关键安全约束 |
| --- | --- | --- | --- | --- |
| **R-1** | `listMediaModels` | 单一操作（无参数） | `{}`（空 strictObject） | `scope:"project"`、`sideEffects:"read"`、`timeoutMs:20000`、`idempotent:true`、`approval:"none"`；返回前按 `allowImage/allowVideo/allowAudio` 过滤 |
| **R-2** | `generateImage` | 单一操作 | 见 §4.11.2「工具 2」；**须补齐** `n` `quality` `responseFormat` `style` `background` `inputFidelity`，`images` 上限 256 | `scope:"project"`、`sideEffects:"create"`、`timeoutMs:200000`、`idempotent:false`、**`approval:"author"`**（若 provider 为付费）；**pendingPaidActions 闸门**（余额/报价/通道）；**job_key 幂等**；**不返回 Base64** |
| **R-3** | `generateVideo` | 单一操作 | 见 §4.11.2「工具 3」；**须补齐** `taskMode:["edit","extend"]`；保留本仓 `referenceOrder` | 同 R-2；`duration ≤ 3600`；`mode` 的 `Reference:N` N∈[1,256] |
| **R-4** | `generateAudio` | 单一操作 | 见 §4.11.2「工具 4」；**须补齐** `audios[].text` `instruct` `refLanguage` `duration(1..120)` | 同 R-2；`audios[].text ≤ 4000`；`instruct ≤ 1000` |

**落点建议**：`toonflow/packages/tools/mediaGeneration/`（新建包，对齐既有 12 个包的 `build.ts` + `package.json` + `src/index.ts` 结构），schema 直接复用/扩展 `apps/server/src/utils/media/schemas.ts`，避免两套 schema 漂移。

**必须先补的地基**（否则 R-2/R-3/R-4 会绕过 P5-06）：
1. `registerToolManifest("listMediaModels"|"generateImage"|"generateVideo"|"generateAudio", ...)` —— **不登记 ⇒ `requireManifest` 直接抛错，工具不可用**（fail-closed）
2. `withToolManifest(tool, { cwd, question })` 包裹
3. 付费闸门：新增 `pendingPaidActions` 契约 + `job_key` 幂等（复用 `platform/core/models.py:496` 的 `Outbox.job_key` unique 索引思路；若 Agent 侧暂不落库，至少在工具层做 job_key 去重表 + 与平台侧 Outbox 口径一致）

### P1 — 口径对齐（低成本高收益）

| 编号 | 项 | 改动位置 | 说明 |
| --- | --- | --- | --- |
| **R-5** | `schedule` 增加 `kind:"hourly"`（Yoko `hourly` 别名） | `apps/server/src/agent/runtime/schedule.ts::scheduleSchema` | `everySeconds` 下限 300 ⇒ `hourly`=3600 无冲突；`nextScheduleAt` 无需改 |
| **R-6** | `schedule` 增加 `kind:"hourly"` / `payload` / `runAt` epoch ms | `agent/tools/automation.ts::parameters` + `runtime/types.ts` | `payload: string.max(20000)`；`create` 允许 `runAt: number.int().positive()`（epoch ms）转 `once` |
| **R-7** | `manageAutomation` 登记 P5-06 manifest | `agent/tools/automation.ts` | `scope:"project"`、`sideEffects:"write"`、`timeoutMs:20000`、`idempotent:false`（create/edit）、`approval:"author"`（create/edit/delete/run/cancel） |
| **R-8** | `agentTeam` / `subAgent` / `memory` / `report` / `pluginMarket` 补 manifest | 各自文件 | 同 R-7；`installMarketPlugin` ⇒ `sideEffects:"destructive"` + `approval:"author"` |

### P2 — 安全加固（可选但建议）

| 编号 | 项 | 位置 |
| --- | --- | --- |
| **R-9** | `webFetch` / `webSearch` 补 SSRF 防护（拒绝回环/私有网段/链路本地/云元数据 IP） | `packages/tools/webFetch/src/index.ts`（`parseUrl` 处） |
| **R-10** | `downloadImage` 在 schema 层显式拒绝 SVG / 内网地址 | `packages/tools/workspace/src/index.ts::downloadImageSchema` |
| **R-11** | 内置文件工具（`read`/`write`/`edit`/`ls`）纳入 manifest 强制层 | `apps/server/src/agent/tools/index.ts` |

### P3 — 本次范围外（建议列入下一轮）

| 项 | 证据 |
| --- | --- |
| Yoko 的 `director3dNode`（1.7 MB）—— 本仓 `packages/nodes/` **无** | `app/nodes/director3dNode.umd.js` vs `packages/nodes/` 列表 |
| Yoko 的 `yokoAssetNode`（301 KB）—— 本仓 **无** | 同上 |
| Yoko 的 `localTts/` `audioPacks/` `mcp/` `providers/media` —— 本仓**无对应目录** | `app/` 同级目录列表 |
| `trumanMap` / `pluginDeveloper` / `sandbox` —— 本仓**已有**（Yoko 无） | `packages/tools/` 12 包列表 |

---

## 7. 逐工具最终判定表（交付摘要）

| # | Yoko 工具 | 状态 | 缺失函数数 | Source B 路径证据 | 备注 |
| --- | --- | --- | --- | --- | --- |
| 1 | `askUser.tool.js` | **已有** | 0 | `toonflow/packages/tools/askUser/src/index.ts` | 逐字段等价 |
| 2 | `assetOperator.tool.js` | **已有** | 0 | `toonflow/packages/tools/assetOperator/src/index.ts` + `src/runtime.ts` | 8 action + revision 冲突检查等价 |
| 3 | `browser.tool.js` | **已有（更严）** | 0 | `toonflow/packages/tools/browser/src/index.ts` + `src/protocol.ts` | discriminatedUnion vs 扁平 schema |
| 4 | `canvas.tool.js` | **已有（更强）** | 0 | `toonflow/packages/tools/canvas/src/index.ts` + `src/runtime.ts` (v3.0.1) | 19 op + `canvasId` + 权限闸门 |
| 5 | `ffmpeg.tool.js` | **已有** | 0 | `toonflow/packages/tools/ffmpeg/src/index.ts` | 方法枚举同源 `@toonflow/ffmpeg/remote` |
| 6 | **`mediaGeneration.tool.js`** | **缺失** | **4** | `packages/tools/` 无此包；`context.media` 0 消费 | ⚠️ **唯一整包缺失**，须全量复刻 |
| 7 | `scheduler.tool.js` | **部分** | **5** | `toonflow/apps/server/src/agent/tools/automation.ts` (`manageAutomation`) | 调度能力更强，口径需对齐；且**无 manifest** |
| 8 | `skillOperator.tool.js` | **已有** | 0 | `toonflow/packages/tools/skillOperator/src/index.ts` | 4 action + 3 开关等价 |
| 9 | `webFetch.tool.js` | **已有** | 0 | `toonflow/packages/tools/webFetch/src/index.ts` | 限额/重定向/MIME 等价 |
| 10 | `webSearch.tool.js` | **已有** | 0 | `toonflow/packages/tools/webSearch/src/index.ts` | 三 provider 等价 |
| 11 | `workspace.tool.js` | **已有（更强）** | 0 | `toonflow/packages/tools/workspace/src/index.ts` + `src/search.ts` | 多 `grep`/`find` |

**总计**：11 个 Yoko 工具中 **9 个已有**、**1 个部分**（缺 5 项）、**1 个缺失**（缺 4 项）⇒ **需复刻函数合计 9 项**，全部落在 2 个工具（`mediaGeneration` 4 项 + `scheduler` 5 项），另附 **8 项 manifest/安全加固**（R-7/R-8/R-9/R-10/R-11 + P5-06 接线 3 项）。

---

## 8. 审计边界与声明

- 本次审计**全部为静态读取**：PowerShell UTF-8 读取 + `Select-String` 精确匹配。**未执行** Yoko 的任何 `.tool.js`，未启动 toonflow server，未调用 platform HTTP 端点。
- `webSearch.tool.js`（685 KB）与 `ffmpeg.tool.js`（66 KB）的工具定义分别只在 manifest + 文件尾部抽取；内联打包依赖（`duck-duck-scrape`、`@deepseek-ai/dsh-web-search-deepseek`、`fluent-ffmpeg`、`tslib`）未逐行审计 —— 但两者的**工具契约**已完整提取。
- `packages/tools/browser/src/host.ts`（41 KB）的**反指纹实现细节**未逐行核对（§5.3 列为待办）。
- `platform/core/views.py`（138 KB）与 `film_bridge/generation.py`（160 KB）体量过大，本报告仅提取了与付费闸门/幂等直接相关的行作为证据。
- `pendingPaidActions` 契约是**本报告提出的建议设计**（当前仓库 0 命中），落地时需与平台侧 `Outbox.job_key` unique 索引口径对齐。
