# WorkBuddy CLI 前端接入与扫码登录适配 · 补充交接（2026-12-15）

| 项 | 内容 |
|---|---|
| **承接文档** | `docs/handover/WorkBuddy-CLI适配交接文档_2026-12-14.md`（R1–R5、T1–T6） |
| **参考样本** | `C:\Users\Administrator\AppData\Local\local.aiStudio.yoko\stable\`（AI STUDIO 洋子 0.1.48，Craft Anything Deep 模式只读静态分析） |
| **本轮交付** | ① 首页大输入卡片框模型选择接入 WorkBuddy CLI 会员模型；② 原创工作台对话栏上方「连接配置」+ 输入框上方模型选择器（与首页同一组件）；③ 连接配置弹窗（登录/扫码/换号 + 二维码 + 站点选择 + 状态轮询）；④ 平台出稿支持 `provider_id="workbuddyCli"` 真实走 CLI |
| **实测结论** | **文本/模型目录/登录态检查/出稿全链路已通**；平台 pytest **523 passed / 2 skipped**；fork build **exit 0**；`vue-tsc` **1**（仅上游 `.hutch/` 缺口）；浏览器端到端 **7/7** |

---

## 1. 从洋子 0.1.48 挖到的真实实现（Craft Anything 证据）

| 机制 | 事实 | 证据 |
|---|---|---|
| **私有账号目录** | `HOME`/`USERPROFILE`/`APPDATA`/`LOCALAPPDATA`/`XDG_*` 指向 `<dataDir>/nativeAccounts/workbuddy/`，设 `CODEBUDDY_CONFIG_DIR=<config>`、`CODEBUDDY_HOME=<home>`；**剔除所有 `*_API_KEY` / `*_BASE_URL` / `*_TOKEN` / `NODE_PATH`**，强制走订阅 session | `ev_aed965ab…` |
| **账号状态 / 退出** | `--acp --serve --auth password --host 127.0.0.1` + 随机 `CODEBUDDY_GATEWAY_PASSWORD`；从 stdout 解析 `Endpoint http://127.0.0.1:<port>` → `GET /api/v1/auth/account/status` / `POST /api/v1/auth/account/logout`（头 `x-codebuddy-request: 1` + `Authorization: Bearer <随机密码>`） | `ev_7014c5c3…` |
| **登录 / 扫码 / 换号** | stdio ACP：`--acp --tools "" --strict-mcp-config --mcp-config '{"mcpServers":{}}' --no-session-persistence` → `initialize`（取 `authMethods`）→ 未登录/换号时 `authenticate`，监听通知 **`_codebuddy.ai/authUrl`**（白名单 `workbuddy.cn`/`workbuddy.ai`/`codebuddy.cn`/`copilot.tencent.com`/`open.weixin.qq.com` 等 https 域名）；结果 `_meta["codebuddy.ai/userinfo"]` 取昵称 | `ev_d9ed2b65…` |
| **模型目录** | ACP `session/new` 返回 **`models.availableModels`**（过滤 `hidden` / `isHidden` / `custom-local:`） | `ev_8c46922c…` |
| **文本对话** | `-p --model <id> --tools "" … --input-format stream-json --output-format stream-json --include-partial-messages --verbose`，stdin 单行 JSON `{type:'user',message:{role:'user',content}}`；解析 `stream_event.delta.text_delta` / `assistant` / `result` | `ev_8c46922c…` |
| **会员生图** | `--agent cli --tools ImageGen,ToolSearch,DeferExecuteTool` + `CODEBUDDY_IMAGE_GEN_ENABLED=1` + `control_request` 初始化与 `can_use_tool` 权限审批，从 `output_dir` 读真实图片 | `ev_8c46922c…` |

---

## 2. 排清的根因（为什么之前一直卡住）

1. **系统 CLI 与 Node 版本不兼容（新发现的 P0 根因）**：
   - 系统 `node` 为 **v26.1.0**，npm 全局 `@tencent-ai/codebuddy-code` 为 **1.0.10**；
   - 直接运行 `codebuddy --version` 即抛 `TypeError: Cannot read properties of undefined (reading 'prototype')`；
   - 且 Windows 下 `codebuddy` 是 `.ps1` / `.cmd` shim。
   - **解决**：`resolveWorkbuddyRuntime()` 直接以「`node` 可执行文件 + `bin/codebuddy` 入口」启动，优先用本机随包 **Node v24.19.0 + CLI 2.184.0**（亦可用 `WORKBUDDY_NODE_PATH` / `WORKBUDDY_CLI_ENTRY` 指定）；探测时校验 CLI ≥ 2.0（或 Node < 25），不满足则显式报 `cli_missing`，不静默崩溃。
2. **R3（死常量 `CODEBUDDY_AUTH_TOKEN`）**：已核实 CLI 实际走 session 存储，注册表 `secretRef` 已改为私有目录说明。
3. **R4（Windows 进程树残留）**：适配器在超时/取消/完成时统一用 `taskkill /PID <pid> /T /F` 回收整棵进程树（实测取消后无残留 CLI 子进程）。
4. **同名模型消歧**：官方目录同时返回 `hy4flash` 与 `hy4flash-free`（名称均为 `Hy4 flash`）⇒ 重名时 UI 标签自动附 `· <modelId>`，不臆造名称。

---

## 3. 变更清单

### 3.1 新增文件

| 文件 | 说明 |
|---|---|
| `toonflow/apps/server/src/utils/providers/workbuddyNative.ts` | 运行时解析、私有环境隔离、gateway 状态/退出、ACP 登录状态机、模型目录、stream-json 对话、`generateWorkbuddyImage` |
| `toonflow/apps/server/src/routes/providers/workbuddy/status.ts` | `GET /api/providers/workbuddy/status`（支持 `?cached=1` 毫秒级轮询） |
| `toonflow/apps/server/src/routes/providers/workbuddy/login.ts` | `POST /api/providers/workbuddy/login` |
| `toonflow/apps/server/src/routes/providers/workbuddy/loginCancel.ts` | `POST /api/providers/workbuddy/loginCancel` |
| `toonflow/apps/server/src/routes/providers/workbuddy/logout.ts` | `POST /api/providers/workbuddy/logout` |
| `toonflow/apps/server/src/routes/providers/workbuddy/models.ts` | `GET /api/providers/workbuddy/models` |
| `toonflow/apps/server/src/routes/providers/workbuddy/v1/chat/completions.ts` | **本机回环 OpenAI 兼容桥**（仅接受 `127.0.0.1`/`::1` 来源；支持 `stream` SSE 与非流式；未登录返回 401 `auth_required`） |
| `toonflow/apps/web/src/components/workbuddyConnectDialog.vue` | 共用连接配置弹窗（`<q-r-code>` 复用 `tdesign-vue-next` 现有依赖，零新增包） |

### 3.2 修改文件（只增不改 / 最小侵入）

| 文件 | 改动 |
|---|---|
| `toonflow/apps/server/src/utils.ts` | 导出 `workbuddyNative` |
| `toonflow/apps/server/src/utils/ai/index.ts` | `listAiModels()` 追加 `workbuddyCli` 分组；`getConfiguredModel("workbuddyCli", …)` 走本地回环桥 |
| `toonflow/apps/server/src/utils/providers/workbuddyCli.ts`、`registry.ts` | 修复既有 `readFile(path, true)` 与 `outcome` 类型错误（server typecheck 新增代码 0 错误） |
| `toonflow/apps/server/src/routes/filmBridge/workbench/generateJob.ts` | 透传可选 `provider_id` / `model_id` |
| `platform/core/film_bridge/{generation.py,generation_jobs.py,generation_api.py}` | `generate-jobs` 支持可选 `provider_id="workbuddyCli"` + `model_id`；**缺省仍走 `rea_video_vlm.env`，行为逐字不变** |
| `toonflow/apps/web/src/components/modelPopover.vue` | 新增「WorkBuddy CLI · 会员」分组、底部连接状态行与「连接配置」入口 |
| `toonflow/apps/web/src/features/originalWorkbench/stageChat.vue`、`index.vue` | 对话栏上方「连接配置」+ 输入框上方 `<modelPopover>`（`v-model:chatModel`，持久化到 `settingsStorage`），出稿时透传通道与模型 |
| `toonflow/config/providers/registry.json`、`docs/reference/PROVIDER-MATRIX.md` | `workbuddyCli` 文本通道升 `verified`；修正 `secretRef`；追加 12-15 补正 |

---

## 4. 实测证据

目录：`output/verification/workbuddy_yoko_ref/`

| 验证 | 结果 |
|---|---|
| `backend_http_verify.json` | 状态 200（CLI 2.184.0）；未登录回环桥 **401 `auth_required`**；`login` 拿到真实授权链接 `https://copilot.tencent.com/login?platform=CLI&state=…`；取消 200 |
| `frontend_e2e_verify.json` | **7/7 通过**：首页与工作台均列出并选中 `Hy4 flash · hy4flash-free`；平台作业 `job-a58bd5eedb1643be` ⇒ **`succeeded`，artifact 433**；无 JS 异常 |
| 免费模型直连对话 | `hy4flash-free` 13.9s 返回 `"已通"`；`/api/ai/models` 返回 17 个 `workbuddyCli` 模型 |
| 截图 `shots/07`、`shots/08` | 首页大输入卡片与工作台对话栏的模型选择与「WorkBuddy 会员已连接」状态 |

> **说明（未擅自操作用户账号）**：实测时本机已存在会员登录态（账号「灵魂深处」），按洋子协议点「登录」直接识别本机登录、不重复弹码；二维码授权链接已在未登录态实测拿到。「换号」会退出当前账号，需用户在弹窗中二次确认后手动触发，验证过程未擅自退出。

---

## 5. 仍未闭合 / 后续事项

| # | 事项 | 状态 |
|---|---|---|
| 1 | ~~WorkBuddy 会员生图接媒体路由~~ —— **已于 2026-12-15 16:30 完成并实测**（见 §6） | ✅ 已闭合 |
| 2 | **WorkBuddy 视频生成**：CLI 2.184.0 `--help` 仅有 `--text-to-image-model` / `--image-to-image-model`，**无视频生成能力** ⇒ `video: false` 保持 | 🔒 上游 CLI 不支持 |
| 3 | `workbuddyCli.ts`（旧 `--print --output-format json` 适配器）保留给 `mockLlm` 异常路径用例；真实会员通道走 `workbuddyNative.ts` | ✅ 并存，职责已分清 |
| 4 | 当前已登录态若过期，出稿会 fail-closed 返回 401 `auth_required`，用户到「连接配置」重新扫码即可 | ✅ 已按 Q4 红线处理 |

---

## 6. 追加（2026-12-15 16:30）：登录/换号「进程已退出」根因修复 + 会员生图接入

### 6.1 点击「登录 / 扫码」提示「WorkBuddy CLI 进程已退出」的根因与修复

| 根因 | 说明 | 修复 |
|---|---|---|
| **控制面重入死锁（主因）** | 引入互斥队列后，`fetchWorkbuddyModels` 持有 `withControlLock`，内部又调用同样带锁的 `queryAccount("read")` ⇒ Promise 链**自己等自己**，请求永久挂起，CLI 子进程被超时清理后报「进程已退出」 | **只有最外层入口拿锁**，锁内一律调用 `queryAccountUnlocked` / `fetchWorkbuddyModelsUnlocked` |
| **子进程未退净即启动下一进程** | `queryAccount` 的 `finish()` 原先 `void killProcessTree(proc)` 后立即 resolve，logout 后马上 spawn 新 ACP 进程，两个进程并发读写同一 `CODEBUDDY_CONFIG_DIR` 的 `.lock` / session 文件 | `finish()` 改为 **`await` 进程退出（最长 3s）后再 resolve**；换号 logout 后对齐洋子**等待 600ms** 再发起授权 |
| **并发请求无互斥 + 无缓存** | `/status` 全量、`/models`、登录、退出可同时 spawn 多个 CLI 进程；WorkBuddy 桌面客户端在线时易触发多实例让位（`Another instance has taken over`） | 控制面统一走 `withControlLock` 串行；`/status` 与 `/models` 增加 **60s 真实回包缓存**（`?force=1` 供手动「刷新模型」强制重拉）；ACP 启动即退出自动重试 1 次；stderr 尾部与退出码纳入错误消息 |

**实测**：6 路并发探测全部 HTTP 200（17 个模型）；连接配置弹窗秒开、状态正常；浏览器 5/5 通过，无 JS 异常。

### 6.2 WorkBuddy 会员生图接入媒体节点与资产库

| 层 | 落点 | 说明 |
|---|---|---|
| **本机回环生图桥** | `POST /api/providers/workbuddy/v1/images/generations`（`routes/providers/workbuddy/v1/images/generations.ts`） | 仅接受 loopback 来源；支持文生图 + 最多 3 张参考图（PNG/JPEG/WebP 魔数校验）；调 `generateWorkbuddyImage`（官方 ImageGen 工具）；未登录 401，失败非 200 |
| **fork 媒体供应商（媒体节点 / 画布图片节点）** | `utils/media/workbuddyImage.ts` + `POST /api/providers/media/installWorkbuddyImage`（幂等安装） | 模型 `workbuddy-image-generator`（`官方图片工具 · WorkBuddy会员`），支持 `auto`/`1024x1024`/`1024x1536`/`1536x1024` 与 7 种画幅；连接弹窗「刷新模型」成功时自动幂等安装 |
| **平台资产库** | `image_provider.generate_workbuddy_image()` + `workbuddy_endpoint()`；`assets_api.py` 单张/批量支持 `provider="workbuddy"`（默认 `comfyui` 不变） | 真实出图落盘、记录 `workbuddy.cli` 通道与 sha256；**仍按 D10 只登记为自动候选**（`SYSTEM_AUTO`/`pending`/`locked=false`），失败即停、不自动切付费 |
| **前端资产库面板** | `assetLibrary.vue` 出图通道下拉（`本地 ComfyUI` / `WorkBuddy 会员生图`） | 单张与批量出图均透传 `provider` |

**真实出图证据**：项目 `proj-f741cf4def0a` 资产 `PROP-wb-test` 生成 rev1/rev2 两张候选图：
- 尺寸 **1024×1024 PNG**，耗时 **36.2s**，带官方「AI生成 WORKBUDDY」水印；
- sha256 `28100085651d78d43dbebc009ce2ad3b7e4a196745db23060986f1177881d714`；
- `/api/ai/media/models` 已返回 `workbuddyImage`；平台全量 pytest **523 passed / 2 skipped**。
- 证据文件：`output/verification/workbuddy_yoko_ref/browser_fix_and_asset_verify.json`、截图 `shots/09_dialog_after_fix.png`、`shots/10_asset_library_workbuddy.png`。

---

## 7. 追加（2026-12-17）：`code=0` 正常退出根因修复 + 一键启动 v3 与健康监控

### 7.1 「WorkBuddy CLI 进程已退出（code=0）」根因

通过 CLI bundle 静态分析 + ACP 全生命周期 trace 日志（`output/logs/workbuddy-cli.log`）定位：

1. **`code=0` 不是崩溃，而是 CLI 主动正常退出**：
   - CLI 的 `AcpAgent.authenticate` **内部已实现「若已登录则先 `authManager.logout()` 再 `login()`」**；
   - 我们此前在 `switchAccount: true` 外层**先调了一次 `queryAccount("logout")`**（spawn `--serve` 进程登出并杀进程），紧接着又调 `authenticate`（内部**再次登出**）⇒ **重复登出 + 进程/文件竞态**；
   - 叠加本机 WorkBuddy 桌面客户端在线（实测 13 个 `WorkBuddy-app` 进程，`~/.workbuddy/epoch-marker-<pid>.json` 单实例 epoch 机制），CLI 在会话被接管或登出竞态时主动以 **`code=0`** 结束进程（或 stdin EOF / 空闲回收时事件循环清空自然退出 `0`）。
2. **修复**：
   - **去掉外层多余的 `queryAccount("logout")`**，换号直接由 `authenticate` 内部完成「先登出再授权」；
   - **`code=0` 自动恢复**：遇到 `进程已退出（code=0）` 自动重建 ACP 会话重试（最多 3 次，退避 800ms×n），不再直接甩错；
   - **桌面客户端占用识别**：新增 `isWorkbuddyDesktopRunning()`（洋子 `ga6` 同款），若重试后仍 `code=0` 且桌面端在线，明确提示「点『刷新模型』直接读取桌面端登录态，或暂时退出桌面客户端后再扫码」。

**实测**：桌面客户端 13 进程在线环境下，换号流程 ~3s 拿到官方授权链接（`awaitingUser`），无残留 CLI 子进程。

### 7.2 一键启动 v3（`启动项目.ps1`）与健康监控

此前 `启动项目.ps1`（v2，2026-12-14）**未纳入 WorkBuddy CLI**。现升级为 **v3（2026-12-17，UTF-8 with BOM）**：

| 环节 | 行为 |
|---|---|
| **一键启动带起** | 等 3000 就绪后，自动调用 `GET /api/providers/workbuddy/health?probe=1` **真实体检**（CLI 运行时 + 登录态 + 模型目录 + 桌面进程数），并幂等调用 `POST /api/providers/media/installWorkbuddyImage` 确保会员生图供应商就绪 |
| **周期健康监控** | fork server（`src/index.ts`）启动时调用 `startWorkbuddyHealthMonitor()`：启动 1.5s 后真实体检，之后**每 60s 轻量巡检**（运行时 + 桌面进程 + 登录态），每 10 分钟复核一次真实登录态；快照原子写入 **`output/logs/workbuddy-health.json`** |
| **前端可视** | 连接配置弹窗底部显示健康监控摘要（最近检查时间、桌面客户端进程数）；新增只读接口 `GET /api/providers/workbuddy/health` |
| **失败口径** | Django / 前端 / ComfyUI 未就绪仍 `exit 1`；WorkBuddy 未登录或被桌面端占用**不阻断**其它功能，但在启动结果中明确标出（`已连接` / `可用·待登录` / `桌面端占用` / `未安装`） |

**实测 `启动项目.ps1`（exit 0）**：
```
✓ WorkBuddy CLI 体检完成（CLI 2.184.0，桌面进程 13 个）：已连接（灵魂深处），17 个会员模型可用
  WorkBuddy CLI　 ：已连接 · 已连接（灵魂深处），17 个会员模型可用
✓ 全部服务就绪
```
`output/logs/workbuddy-health.json`：`healthy=true, state="ready", runtimeVersion="2.184.0", authenticated=true, accountLabel="灵魂深处", modelsCount=17, desktopProcesses=13`。


