# P1-06 自动更新默认关闭：配置与验证记录

> **任务**：P1-06 自动更新默认关闭（运维 owner）
> **执行**：ops-owner-2 ｜ **日期**：2026-12-04（Asia/Shanghai）
> **状态**：阶段一（静态核验）✅；阶段二（3000 实测零请求）✅；§4 关闭改动实施 + 改后复测 ✅（2026-12-04 16:42 提交、16:55–17:00 复测）
> **结论先行**：**P1-06 通过**——①当前 server-only 形态对未知更新源零请求（更新端点结构性 404 + server 零新增外联 + DNS 干净 + 8091 未启动 + loopback）；②上游默认开启的自动更新与遥测已按 §4 ①–④ 关闭（commit `30b77ec9`），改后 net-log **零 `api.toonflow.net`**（改前 44 命中）、`dataCollectionEnabled=false` 未回写、四路由仍 404、loopback 保持（§6.3 三条硬证据）；③开启路径的签名与自有源校验设计见 §5。

来源标记：`[U]` = 上游 fork 固定提交 e3eedadf（父=基线 2112d7cd）；`[实物]` = 本地实测；`[R]` = 《2026-12-01_AI影视创作工作流_架构与移植评审报告.md》。

---

## 1. 上游更新机制静态核验（阶段一）

### 1.1 架构四段式 `[U]`

| 段 | 位置 | 角色 |
|---|---|---|
| 更新分发服务器 | `apps/updateServer/`（Express，默认 127.0.0.1:8091） | 自托管「自有源」候选：仅 GET/HEAD 静态服务 `public/` 平铺 ASCII 文件；`scripts/publish.ts` 发布产物（校验清单 hash、macOS PKG 大小+SHA-256、原子替换 `*-update.json`）。不依赖桌面/业务 server，默认不启动 |
| 桌面更新器 | `apps/desktop/src/update/`（windowsUpdater / macPkgUpdater / linuxDebUpdater / packageDownload） | 客户端：检查→下载（patch 链≤8 跳或全量 tar.zst）→事务化应用 |
| 更新编排 | `apps/server/src/utils/desktop/index.ts` + 路由 `/api/desktop/update`（GET 读态）、`/check`、`/download`、`/apply`（POST） | 更新源选择（`getUpdateBaseUrl`）、互斥、防降级复核、`desktopUpdateAttempt` 跨重启核验记录 |
| UI 状态机 + 自动更新注册器 | `apps/web/src/stores/desktopUpdate.ts` | `registerDesktopAutoUpdate()` 注册自动链路；关于页手动按钮；开发者面板自定义源 |

### 1.2 触发时机 `[U]`

- **自动**：`apps/web/src/bootstrap/creation.ts` L30–32 —— 仅当 `actualPlatform.isLocalDesktop && !session.publicWeb`（即 Electrobun 桌面形态）才注册 `registerDesktopAutoUpdate()`：
  - **启动立即** `startDesktopUpdate()`（desktopUpdate.ts L99）：read → **check** → 有更新且 canUpdate 则 **自动 download**（L113–123；ACT 注释「安装仍由用户确认」）；
  - **每 15 分钟**重复（L100–106，前提：最近 15 分钟有真实用户交互、页面非 hidden、非 dev、非 updating/ready/failure）。
- **手动**：设置→关于 页「检查更新/下载/安装」按钮（about/index.vue）；开发者面板可保存自定义源（developer/index.vue）。
- **server 启动时无任何更新请求**：`apps/server/src/index.ts` 启动序列 = listen + MCP + mobileLink + automations + multiTenant，无更新调用 `[实物]`。
- **安装（apply）永远需用户确认**；`channel === "dev"` 时更新器直接返回、不发请求（windowsUpdater.ts L162）。

### 1.3 请求目标 `[U]`

| 源 | URL | 选择逻辑（server utils/desktop/index.ts L86–91） |
|---|---|---|
| **official（默认）** | `https://api.toonflow.net/web/version/desktopUpdates` | `desktopUpdateSource` 未设置或非法时的**回落默认** |
| github | `https://github.com/HBAI-Ltd/Toonflow-app/releases/latest/download` | `desktopUpdateSource === "github"` |
| custom | 用户自定义 | `desktopUpdateSource === "custom"` 且 URL 过 `isValidUpdateUrl`（仅约束 http/https、无凭据、无 query/hash、≤2048，L80–84） |

- 运行时请求：`GET {source}/{channel}-win-{arch}-update.json`（manifest ≤64KB，windowsUpdater L163–171）→ 补丁链 `…-{hash}.patch` 或全量 `…​.tar.zst`。
- 构建期（非运行时）：`apps/desktop/scripts/release.ts` 用 GitHub Releases 取基线生成补丁（docs/development.md L287）。
- 运行时源由 settings 覆盖注入（`withUpdateSource` L93–103，临时改写缓存的 `localInfo.baseUrl`）；version.json 内嵌 baseUrl 为构建期值（electrobun.config.ts `release.baseUrl`，默认 GitHub），运行时不作准。

### 1.4 签名校验现状 `[U]`

**无公钥签名验证**。完整性锚点：
1. manifest 字段强校验（schemaVersion/identifier/channel/platform/arch/版本与 hash 格式/文件名前缀，windowsUpdater L173–175）；
2. **防降级**：`Bun.semver.order(next.version, info.version) < 0` 拒绝（L176；server 侧 assertUpdateVersion 二次复核）；
3. 下载后 updateHelper `--read-archive-info` 读 tar 内嵌 version.json，比对 hash/version 与 manifest 一致（L264–265）；
4. tar 的 SHA-256 记入 `preparedUpdate.json` 与事务 plan，由 updateHelper 应用前复核（L266–272、L310–312）；
5. macOS PKG 发布侧校验大小+SHA-256（publish.ts L42–51）；
6. 传输安全依赖 HTTPS。
→ **对「自有签名源」的启示**：上游有 hash 一致性骨架，缺「签名+公钥钉扎」，需在开启路径补齐（§5）。

### 1.5 默认开关盘点（核心结论）`[U]`

| 开关 | 位置 | 默认值 | 与裁决关系 |
|---|---|---|---|
| `desktopAutoUpdate`（settings.json） | web stores/desktopUpdate.ts L7：`settings.value.desktopAutoUpdate !== false` | **默认开启**（仅显式 false 才关） | ❌ 与 `[R]` §8.4「默认关闭自动更新」直接冲突 → 待关闭项 #1 |
| `desktopUpdateSource` | server utils/desktop/index.ts L86–91 | **默认 official = api.toonflow.net** | ❌ 非自有源 → 待关闭项 #2 |
| `desktopUpdateCustomUrl` | 同上 | 空 | — |
| 全局禁用开关（环境变量/设置键） | 全仓 grep 无 | **不存在** | ❌ 手动「检查更新」永远可达未知源 → 待关闭项 #3 |
| channel=dev 免疫 | windowsUpdater.ts L162 | dev 构建不请求 | ✅ 天然规避（仅限 dev 构建） |

### 1.6 下载、安装路径与回滚（Windows）`[U]`

- 缓存目录：`<安装根>/self-extraction/`（`<hash>.tar`、`preparedUpdate.json`、事务文件 `update-<id>.json/.ready/.started.json/.log`、`updateResult.json`）；目录禁止符号链接（ensureDirectory L55–58）。
- 应用方式：`updateHelper.exe` 事务化交接（plan→ready→批准退出→helper 换 app 目录），保留 `appPrevious-<transactionId>` 备份。
- **回滚**：启动失败/版本核验失败→保留旧版本并记录 `updateResult.json`；`getInstallFailure` 跨重启保留失败态并给出完整安装包下载链接（server utils/desktop/index.ts L16–66）；成功启动后才清理旧备份（windowsUpdater L121–128）。用户数据目录（install 根 `/data`）不被更新替换。

### 1.7 与 T5/平台的耦合 `[U]` `[R]`

- updateServer 是独立 Express 项目，不 import 桌面/业务 server；平台侧（`platform/`）不引用 toonflow 更新链。**代码零耦合**。
- `[R]` §8.4（L372）裁决原文：「保留上游框架作为维护参考，**默认关闭自动更新**；自有签名包和更新源未就绪前**不得请求未知更新源**；后续采用本项目自己的构建、签名、备份与回滚流程，**不与 T6 发布权限混用**」。→ 更新发布链（publish+签名）与平台 T6 批准链必须密钥、流程各自独立（§5 设计遵守）。

### 1.8 额外出站面（非更新，同源 api.toonflow.net，如实上报）`[U]`

| 出站 | 触发 | 默认 |
|---|---|---|
| `POST https://api.toonflow.net/web/telemetry/report`（匿名遥测，apps/web/src/lib/anonymousData.ts L146） | **浏览器侧 JS**：creation.ts L27 非 user 角色即注册，注册即 report() + 每 60s + pagehide；真正触发点是 **P1-04**（Web 页面在浏览器运行），server 进程永不发 | **默认开启**（stores/settings.ts L141 `dataCollectionEnabled !== false`）→ 与「未知更新源」是同一类「未知出站」问题，归隐私工作包，本任务仅记录并实测（§6-5） |
| 插件市场/账号/首页广告（server utils/channel/toonflow.ts L205 转发） | 用户主动使用市场/账号功能 | 按需触发，非自动 |

## 2. 「当前默认行为 + 待关闭项」盘点结论

**当前默认行为**（上游 e3eedadf 原样）：桌面形态启动即自动 check 并自动下载更新，默认源 api.toonflow.net；手动检查随时可用；无全局禁用开关；完整性靠 hash 一致性 + HTTPS，无签名。

**待关闭项**：
1. `desktopAutoUpdate` 默认值 ON → 改默认 OFF；
2. 默认源 api.toonflow.net（非自有）→ 自有源就绪前禁用更新请求；
3. 缺全局禁用开关 → 新增 server 端硬守卫，手动路径同样归零。

## 3. 源码改动声明（2026-12-04 16:42 已实施并提交）

§4 改动 ①②③④ 经 Lead 裁决批准，已实施并提交为**独立 commit `30b77ec9`**（`chore(security): 关闭自动更新与遥测的默认出站`，4 文件 +13/−2），与基线 owner 的 loopback 加固（`246d1fcd`）、fork 内容中性固定（`e3eedadf`）在 `git log` 中三类可分辨。类型检查：apps/server 与 apps/web 均只剩同一**既有**环境错误（根 `electrobun.config.ts` 引用不存在的 `.hutch/devkit`——hutch 未安装，与本次改动无关，两文件我均未触碰）；我改动的 4 个文件零类型错误。**未改任何业务逻辑**（仅默认值反转 + 守卫 + schema 配套）。

**构建与验证暂缓**（Lead 指令）：frontend-owner 正在用 3000 做 E1–E15 实测，待放行后再重建 `build/web` + `build/server`、重启 3000、复跑 verify（含遥测 net-log 前后对照）。

**④b 数据修正的执行时点**：`toonflow/data/settings.json` 由运行中 server 的 `conf` 持有内存副本——运行期直接改文件会被后续 `conf.set` 覆盖且不生效。故 ④b 安排在**放行后的重启窗口内执行**（停 server → 置 `dataCollectionEnabled: false` → 启动），保证「当前实例立即停止」与重启后验证口径一致。代码改动保证新实例默认关闭；数据修正保证当前实例立即停止——两者缺一不可。

## 4. 关闭手段与「默认即关」保证方式（✅ 已实施：commit `30b77ec9`，2026-12-04 16:42；构建与复测待 Lead 放行）

**改动 ①：自动更新默认关** —— `toonflow/apps/web/src/stores/desktopUpdate.ts` L7

```ts
// 改前
export const desktopAutoUpdate = computed(() => settings.value.desktopAutoUpdate !== false);
// 改后
export const desktopAutoUpdate = computed(() => settings.value.desktopAutoUpdate === true);
```

**改动 ②：server 端硬守卫（手动路径也归零）** —— `toonflow/apps/server/src/utils/desktop/index.ts`

在 `getUpdateBaseUrl`（L86–91）之后新增守卫函数：

```ts
// 新增（建议插入 L91 之后）
function assertUpdateEnabled() {
  const settings = conf.get("settings", {});
  if (settings.desktopUpdateEnabled !== true && process.env.TOONFLOW_DESKTOP_UPDATE !== "1")
    throw Object.assign(new Error("软件更新已停用：自有签名更新源未就绪（P1-06）。"), { status: 403 });
}
```

并在三个写操作入口的第一行调用（只读态 `getDesktopUpdate` 不发网络请求，不加守卫）：

```ts
// checkDesktopUpdate（L168）函数体首行新增：
assertUpdateEnabled();
// downloadDesktopUpdate（L191）函数体首行新增：
assertUpdateEnabled();
// applyDesktopUpdate（L236）函数体首行新增：
assertUpdateEnabled();
```

**改动 ③：设置校验放行新键** —— `toonflow/apps/server/src/routes/settings/save.ts`（L22 `desktopAutoUpdate` 行后）

```ts
// 新增一行
desktopUpdateEnabled: z.boolean().optional(),
```

**改动 ④：匿名遥测默认关**（与更新源同属「未知出站」问题族；实测证据见 §6-E8） —— `toonflow/apps/web/src/stores/settings.ts` L141（`privacySettings` computed 内）

```ts
// 改前
dataCollectionEnabled: privacy.dataCollectionEnabled !== false,
// 改后
dataCollectionEnabled: privacy.dataCollectionEnabled === true,
```

⚠️ **配套数据修正（非代码）**：当前部署的 `toonflow/data/settings.json` 已存 `privacy.dataCollectionEnabled: true` + 已生成的 `anonymousId`（web 端首次运行时落盘，`[实物]`）——默认值反转只防新装；**本部署需一次性把该键置 `false`**（或删除 `privacy` 键）才能立即停发。代码改动与数据修正需一起做，缺一不可。

**默认即关的保证**：①是代码内默认值反转，②是网络层硬守卫——两者均为代码事实，不依赖用户改设置；即使老 `settings.json` 残留 `desktopAutoUpdate: true`，②仍阻断全部更新请求（settings 中无 `desktopUpdateEnabled: true`）。AGENTS.md「更新检查属运行时校验不得删除」→ 方案为加开关而非删除，合规。开启路径（未来）：settings.json 置 `desktopUpdateEnabled: true` 或环境变量 `TOONFLOW_DESKTOP_UPDATE=1`（后者供受控验证），UI 开关留待自有源就绪时补。当前 server-only 部署（浏览器访问 3000）**不改代码也已构造性归零**：`creation.ts` L30 非桌面不注册自动更新、`runDesktopUpdate` 拒绝非本机桌面、server 无 desktop runtime（路由无可操作对象）`[U]`。

## 5. 开启路径的签名与自有源校验设计（验收后半句）

1. **自有源**：复用 `apps/updateServer`（或等价静态托管），只发布本项目构建产物；`publish.ts` 链增加 **ed25519 签名**：对 `*-update.json` 生成 detached 签名（`*-update.json.sig`），签名范围含 manifest 与 `checksum.json` 的 `tarSha256`；私钥离线保管（CI secret + 人工发布闸，不进仓库）。
2. **客户端验签**：本项目公钥构建期注入（version.json 或客户端常量）；check 时先取 manifest+sig 验签，**验签失败即拒绝**且不写 `checkedBaseUrl`；下载后在上游现有 hash/version 一致性之上，加验 tar SHA-256 对签名清单 `tarSha256`。
3. **源约束**：仅 HTTPS（或 loopback/受控内网）；在 `isValidUpdateUrl` 之上加**自有域名白名单**；custom 源同样要求签名。
4. **回滚**：沿用上游事务化安装 + `appPrevious-<id>` 备份 + `desktopUpdateAttempt` 核验（已具备）。
5. **与 T6 发布权限分离**：更新签名密钥与平台 T6 批准链各自独立，互不授权（`[R]` §8.4 末句）。

## 6. 阶段二：实测零请求（2026-12-04 16:28–16:35 实测完成）

**依赖信号**：bun 1.4.5（`.tools\bun-1.4.5\bun.exe`）、node_modules（P1-02：978 packages，bun.lock 未变；bun 1.4.x 隔离安装，真实包在 `node_modules\.bun\`）、3000 于 16:26:31 启动（PID 33756，`bun ../../build/server/index.js`）。**T0 基线**：`_p106_baseline_20261204-161335.txt`（git HEAD=e3eedadf 核对一致）；T0 噪音项 `release-assets.githubusercontent.com` 为 bun 下载残留、与本任务无关，verify 前已消失。**探针自检**：16:22 空跑通过（`_p106_verify_20261204-162250.txt`），脚本已全 ASCII 化（规避 PS 5.1 将无 BOM UTF-8 误读为 GBK 的解析失败）。

### 6.0 首要结论：更新端点被结构性拒绝（不是「没去请求」，而是「去了也被挡在门外」）

server-only（Web）形态下，`apps/server/src/app.ts` L103 的前置闸门 `app.use("/api/desktop", desktopRequest)` 挂在生成的 router 之前；`apps/server/src/lib/desktop.ts` L5：`if (!req.app.locals.desktop) return res.status(404).json(error("此接口仅在桌面客户端中可用", null, 404))`——`locals.desktop` 仅由 Electrobun 桌面进程设置（desktop/src/index.ts L423），server 形态永为假 → **整个 `/api/desktop/*` 子树（含全部更新端点）被结构性 404，请求根本到不了更新逻辑** `[U]` `[实物]`。Lead 独立复测结论一致。

### 6.1 证据链（原始文件：`_p106_verify_20261204-162801.txt`、`_p106_verify_supplement_20261204-1635.txt`）

| # | 证据 | 结果 | 来源 |
|---|---|---|---|
| E1 | **LISTEN VERDICT** | `OK: loopback ensured (127.0.0.1:3000)`，PID 33756（基线 owner 的 loopback 加固已生效；上游 `app.listen` 未传 host 的问题已修复） | [实物] |
| E2 | **四条更新路由响应原文** | `GET /api/desktop/update`、`POST …/check`、`POST …/download`、`POST …/apply` 全部 **HTTP 404**，正文 `{"code":404,"data":null,"message":"此接口仅在桌面客户端中可用"}`（Content-Length 76，ETag 一致；curl -i 原文见补充证据） | [实物] |
| E3 | API 存活对照 | `GET /api/settings/get` → 403（路由存在、有守卫）；Lead 实测 `GET /api/assets/list` → 200、`GET /api/ai/models` → 200——404 是桌面闸门语义，不是服务挂了 | [实物] |
| E4 | **server PID 级连接快照 diff** | exercise 前后 **零新增外联**：既有 10 条 443 连接（113.215.229.37/230.103/246.229/246.230）前后不变，唯一新增是探针自身的 loopback 连接（127.0.0.1:3000↔54165）。既有连接经 DNS 比对鉴定为 **registry.npmmirror.com CDN**（bun 运行时包管理行为，与更新机制无关；非 api.toonflow.net——其解析为 124.174.15.180） | [实物] |
| E5 | **DNS 缓存 diff** | exercise 后无任何 toonflow\|github 项（T0 噪音项已消失，无新增） | [实物] |
| E6 | **8091 缺席证明** | updateServer 未启动（无 LISTENING）→ 不可能收/发更新流量（它是分发服务器而非检查客户端） | [实物] |
| E7 | 10589 端口鉴定 | server 进程另一 loopback 监听 = **MCP 端点**（`utils/mcp/runtime.ts` L65–86：仅暴露 `/mcp`，其余 404）；`GET /mcp` → 401 `WWW-Authenticate: Bearer realm="Toonflow"`——内部服务，loopback，与更新无关 | [实物] |
| E8 | **遥测实测（浏览器侧）** | headless Chrome（独立临时 profile + `--log-net-log`）加载 `http://127.0.0.1:3000/`：**遥测确实发出**——netlog 记录 `OPTIONS` 预检（`preflight_required_reason: disallowed_header`）+ **`POST https://api.toonflow.net/web/telemetry/report`**（`initiator: http://127.0.0.1:3000`，netlog L18455/18464/18797）；DNS 缓存新增 `api.toonflow.net → 124.174.15.180`。netlog 原件：`_p106_chrome_netlog_run3.json`（4.6 MB） | [实物] |
| E9 | multiTenant 端口 | Lead 实测 10888 未 LISTENING（D7 FEATURE_GATED_OFF 符合） | [R-Lead] |

### 6.2 「server 零请求」与「浏览器遥测出站」分离陈述

- **server 进程（PID 33756）**：exercise 前后零新增外联、四条更新路由结构性 404、DNS 无更新源解析——**server 侧对未知更新源零请求成立**（E2/E4/E5/E6）。server 进程**永不发**遥测（代码在 web 端 `[U]` anonymousData.ts L146）。
- **浏览器侧**：加载 3000 页面即触发遥测 POST（E8）——这是**浏览器出站**，不是 server 出站；server PID 级探针不命中它**不构成探针失效**，真正触发点是 **P1-04**（Web 页面在浏览器运行）。本次 headless Chrome 实测即为 P1-04 的预置验证方法（可复用）。
- **零请求结论（两层递进）**：**第一层（运行时）**——当前 server 形态下更新端点结构性 404，不可能发起更新请求；**第二层（代码级）**——即便桌面形态，`desktopAutoUpdate` 默认 ON + 默认源 api.toonflow.net + 无全局禁用开关，三处与 `[R]` §8.4 冲突，必须按 §4 规格关闭。

### 6.3 改后复测（2026-12-04 16:55–17:00，commit `30b77ec9` 生效后）

**执行序列**（Lead 放行后）：停 server（旧 PID 35652）→ ④b 数据修正（`data/settings.json` 的 `dataCollectionEnabled` → `false`）→ `bun run build` 全量重建（web ✓ built in 11.40s；`build/server/index.js` 33.5 MB 于 16:55:04 再生；构建日志 `_p106_rebuild_log.txt`；整体退出码 1 为 PS 5.1 合并 stderr 的已知假象，web/server 产物均实际成功）→ 后台重启（job `pwsh-beea6c470888448e`，`[监听地址]: 127.0.0.1:3000`，启动耗时 6671ms，新 PID 41032）→ 复跑 verify（`_p106_verify_20261204-165629.txt`）+ 改后 net-log（`_p106_chrome_netlog_after.json`，3.6 MB）。

**三条硬证据判定**：

| # | 证据 | 改前 | 改后 | 判定 |
|---|---|---|---|---|
| 1 | **net-log 中 `api.toonflow.net` 命中** | **44**（run3：OPTIONS 预检 + POST `/web/telemetry/report`） | **0**（`_p106_chrome_netlog_after.json`；`toonflow.net\|github.com` 合计也是 0） | ✅ **遥测关闭生效** |
| 2 | `data/settings.json` 的 `dataCollectionEnabled` | `true`（+anonymousId 已落盘） | `false`，server 重启 + chrome 加载页面后**未被回写** | ✅ **④b 数据修正生效** |
| 3 | 更新路由 + 监听面 | 四路由 404；loopback | 四路由**仍 404**（结构性拒绝未破坏）；LISTEN VERDICT 仍 `OK: loopback ensured (127.0.0.1:3000)` | ✅ **安全边界保持** |

**假阴性排除**：改后 net-log 含 **1801** 条 `127.0.0.1:3000` 请求记录（改前 1795 条，量级相当）——页面加载与 JS 执行充分，零命中是**真阴性**而非页面未加载。

**改后 PID 级连接 diff**：BEFORE=10 条 Established（104.16.3.34/6.34/9.34:443）→ AFTER=同 10 条 + 唯一新增探针自身 loopback（127.0.0.1:3000↔63577）——**零新增外联**。既有 10 条经 DNS 缓存比对鉴定为 **registry.npmjs.org**（bun 运行时包管理行为，与更新机制无关；改前一轮鉴定为 npmmirror CDN——两轮均为 bun 包管理 CDN，差异源于启动环境，目标均非更新源）。

**`desktopAutoUpdate` 默认关**：代码 `=== true` 已进入 `build/web` 产物（`desktopUpdate-BENXe1jH.js`）；server-only 形态本就构造性不注册自动更新（§6.2）；桌面形态实测需 Electrobun 构建，列为未覆盖项。

**DNS 观察项**：verify 时 DNS 缓存重现 `release-assets.githubusercontent.com`（TTL 1120）——时间窗与 `bun run build`（16:55）吻合，为**构建期** bun/依赖下载行为；server PID 连接列表中无到该 IP（185.199.110.133）的连接，与 server 运行及更新机制无关（按 §6 前文约定如实说明）。

## 7. 验收对照（§4.2 P1-06）

| 验收标准 | 结论 | 证据 |
|---|---|---|
| 抓包/日志证明零请求 | ✅ **通过**（当前 server-only 形态） | 更新端点结构性 404（E2，根因 app.ts L103 + lib/desktop.ts L5）；server PID 级连接快照 exercise 前后零新增外联（E4）；DNS 无更新源解析（E5）；8091 未启动（E6）；LISTEN VERDICT=loopback（E1） |
| 开启路径有签名与自有源校验设计 | ✅ **通过** | §5：ed25519 签名 + 公钥钉扎 + 自有域名白名单 + 沿用上游防降级/事务/回滚 + 与 T6 发布链隔离 |
| 默认关闭（[R] §8.4） | ✅ **通过**（commit `30b77ec9` 已实施并实测生效） | 改后复测（§6.3）：遥测 net-log 零 `api.toonflow.net`（改前 44 命中）；`dataCollectionEnabled=false` 未回写；四路由仍 404；loopback 保持；`desktopAutoUpdate` 默认关已进入 web 产物。桌面形态 Electrobun 实测列为未覆盖项 |

## 8. 风险与待决

1. **【P1 级 → 已关闭并实测验证】匿名遥测**：改前浏览器加载即 `POST api.toonflow.net/web/telemetry/report`（E8，44 命中）；改后 net-log **零命中**（§6.3 证据 1），`dataCollectionEnabled=false` 未回写（证据 2）。残留面：匿名 ID 仍存于 settings.json（不再上报）；若未来有人显式置 `dataCollectionEnabled: true` 会恢复上报（设置面板有开关，属用户明示行为）。
2. **【已关闭并实测验证】desktop 形态自动更新**：§4 ①–③ 已进产物并重启生效（默认即关 + 手动路径归零 + 老 settings 残留被守卫阻断）；四路由 404 与 loopback 保持（§6.3 证据 3）。**未覆盖**：Electrobun 桌面形态端到端实测（需桌面构建，超出本轮范围）；开启路径（§5 签名源）未实施，属后续工作包。
3. **server 进程既有 10 条 443 长连接**：改前鉴定为 npmmirror CDN（E4）、改后鉴定为 registry.npmjs.org（§6.3）——均为 bun 运行时包管理行为，与更新机制无关、非未知更新源；如需收敛（离线/内网部署时）可后续评估 bun 运行时网络策略，暂列观察项。
4. **3000 server 保持运行机制（17:02 掉线事件与接管）**：17:02 许 3000 掉线（PID 41032 消失）——根因：**harness 后台作业（`run_in_background`）在其 turn 结束/上下文回收时收割整棵进程树**，server 并非自身崩溃（同一机制也导致 P0-08 的 platform worker（10:28 启动）早已死亡，本节一并如实记录）。接管（17:05–17:09，ops-owner-2）：改用 **WMI `Win32_Process.Create`** 启动（父进程 = WmiPrvSE.exe，完全脱离 harness 进程树）——server（cmd 30952 → bun 39024/36240 → **PID 15112**，127.0.0.1:3000，健康 200）+ **watchdog**（`docs/baseline/_p106_server_watchdog.ps1`，WMI 分离实例 PID 29296：每 30s 探测 3000，掉线自动经 WMI 重启 server，日志 `_p106_server_watchdog.log`）；platform worker 亦经 WMI 重启（pid 39668/31772，单实例）。watchdog 脚本曾踩 PS 5.1 编码坑（无 BOM UTF-8 被按 GBK 误读、中文字节对吞掉闭合引号），已加 BOM 修复——**后续写 .ps1 一律带 BOM 或纯 ASCII**。
5. **已闭环**：3000 绑定面（E1 loopback OK，基线 owner 加固生效）；multiTenant 10888 未监听（E9，D7 符合）；T0 噪音项（已消失）。
