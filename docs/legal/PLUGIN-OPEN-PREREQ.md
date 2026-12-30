# P0-04｜插件开放四项前提方案（D8）

> **任务**：P0-04 插件开放四项前提方案（D8）
> **角色**：Agent/插件安全 owner
> **裁决口径**：D8 —— 插件市场**全开放**（与评审原建议「白名单+签名+版本锁」不同）
> **上游基线**：`HBAI-Ltd/Toonflow-app` @ `2112d7cd65374d11ce67f64790705618c261f597`（下文简称「基线提交」）
> **交付范围**：**仅方案文档，不含实现代码**。四项前提的落地实现见 P5-07。
> **文档状态**：方案已定义，**四项前提均尚未实现**（见 §3 开放范围判定）

## 来源标记约定

| 标记 | 含义 |
|---|---|
| `[U]` | 上游基线提交 `2112d7cd…` 的实际代码行为，均附固定到 commit 的可点击 URL |
| `[实物]` | 本机工作区实物（`C:\AI\Ai_Agent\AI自媒体赛道\`） |
| `[R]` | 评审报告《2026-12-01_AI影视创作工作流_架构与移植评审报告.md》 |
| `[A]` | 执行计划《AI影视创作工作流_架构与移植落地执行计划.md》 |
| `[D]` | 本文档提出��设计提案（无上游对应实现） |

上游引用 URL 一律使用 raw 固定提交形式：
`https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/<path>`

---

## 1. 现状取证（Evidence）

### 1.1 取证范围与方法

**已取得全文的上游文件**（raw URL 均可直接打开，行号引用均为该固定提交下的行号）：

| # | 上游文件 | 大小 | raw URL |
|---|---|---|---|
| E1 | `packages/pluginServer/package.json` | 565 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/package.json) |
| E2 | `packages/pluginServer/readme.md` | 4173 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/readme.md) |
| E3 | `packages/pluginServer/src/protocol.ts` | 7356 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/protocol.ts) |
| E4 | `packages/pluginServer/src/index.ts` | 17794 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/index.ts) |
| E5 | `packages/pluginServer/src/client.ts` | 9390 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/client.ts) |
| E6 | `packages/pluginServer/src/localModelClient.ts` | 2654 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/localModelClient.ts) |
| E7 | `packages/pluginServer/src/localModelInference.ts` | 730 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/localModelInference.ts) |
| E8 | `packages/pluginServer/src/localModels.ts` | 3222 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/localModels.ts) |
| E9 | `packages/pluginServer/src/vue.ts` | 1120 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/pluginServer/src/vue.ts) |
| E10 | `apps/server/src/lib/pluginMarket.ts` | 4940 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/lib/pluginMarket.ts) |
| E11 | `apps/server/src/agent/tools/pluginMarket.ts` | 2452 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/agent/tools/pluginMarket.ts) |
| E12 | **`apps/server/src/utils/plugins/install.ts`** | 27810 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/install.ts) |
| E13 | **`apps/server/src/utils/media/provider.ts`** | 43096 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/media/provider.ts) |
| E14 | `apps/server/src/utils/plugins/tools.ts` | 5642 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/tools.ts) |
| E15 | `apps/server/src/utils/plugins/nodes.ts` | 9530 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/nodes.ts) |
| E16 | `apps/server/src/utils/plugins/ext.ts` | 7177 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/ext.ts) |
| E17 | `apps/server/src/utils/plugins/initialize.ts` | 2129 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/initialize.ts) |
| E18 | `apps/server/src/utils/plugins/initializeExt.ts` | 3181 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/initializeExt.ts) |
| E19 | `packages/tools/canvas/src/index.ts` | 1560 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/index.ts) |
| E20 | **`packages/tools/canvas/src/runtime.ts`** | 9859 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts) |
| E21 | `packages/tools/canvas/package.json` | 530 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/package.json) |
| E22 | `packages/tools/canvas/readme.md` | 651 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/readme.md) |
| E23 | `apps/web/src/lib/pluginInstallConfirmation.ts` | 3307 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/web/src/lib/pluginInstallConfirmation.ts) |
| E24 | `apps/server/src/routes/channel/plugin/getPlugins.ts` | 649 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/routes/channel/plugin/getPlugins.ts) |
| E25 | `packages/tools/pluginDeveloper/plugin.json` | 581 B | [raw](https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/pluginDeveloper/plugin.json) |

**文件树枚举**：GitHub API `git/trees/2112d7cd…?recursive=1` 返回 3249 项（`truncated=false`）。`packages/pluginServer/src/` 下共 8 个文件 + `readme.md` + `package.json`；`packages/tools/canvas/` 下为 `src/index.ts`、`src/runtime.ts`、`src/nodeFocusCard.vue`、`build.ts`、`readme.md`、`package.json`、19 个 `i18n/*.json`。

**未取得 / 未展开的文件**（如实声明，不以常识补齐）：
- `apps/server/src/utils/teams/install.ts`（Agent 类安装器，被 E12 L492 动态 import 调用）—— **未取得全文**，故 Agent 类的安装细节仅能依据 E10/E12 中被调用的接口签名描述。
- `apps/server/src/utils/workspace/files.ts`（`writeWorkspaceFile` / `lockWorkspaceFiles` / `isWithin` 实现）—— **未取得全文**，故原子写入与锁的强度只按调用点描述。
- `apps/server/src/utils/channel/types.ts`（`Plugin` / `PluginsParams` 类型定义）—— **未取得全文**，故市场记录字段的完整可选集未逐字确认。
- `packages/tools-scaffold/runtime`（`toolMetadataSchema` 等）—— **未取得全文**，故工具 manifest 的完整 schema 字段未逐字确认。

### 1.2 插件类型与安装目录

`[U]` 五种插件类型在市场搜索枚举中定义（E10 L8）：

```ts
type: z.enum(["all", "node", "tool", "skill", "ext", "agent"]).default("all"),
```

实际安装分派见 E12 L474–L503 `installRemotePlugin`。安装位置全部位于**宿主配置目录** `dirname(conf.path)` 之下（E12 L149、E14 L24、E16 L11、E12 L401）：

| 类型 | 文件名规范（E12 L482） | 安装目录 | 落盘文件名 | 证据 |
|---|---|---|---|---|
| `node` | `^[a-z][a-zA-Z0-9]*\.umd\.js$` | `<conf>/nodes/` | `<name>.umd.js` | E12 L135、L149–L152；E15 L11 |
| `tool` | `^[a-z][a-zA-Z0-9]*\.tool\.js$` | `<conf>/tools/` | `<name>.tool.js` | E12 L198、L206–L208；E14 L24、L76 |
| `ext` | `^(?:[a-z][a-zA-Z0-9]*\.ext\.js\|ext-[a-z][a-zA-Z0-9]*\.umd\.js)$` | `<conf>/ext/` | `<name>.ext.js`（新格式）/ `ext-<name>.umd.js`（旧格式，只读兼容） | E12 L482；E16 L11–L25、L27–L35 |
| `skill` | `\.(md\|zip\|tar\|tar\.gz\|tgz)$` | `<conf>/skills/` | `<name>/` 目录 + `SKILL.md` | E12 L382、L401–L405；E12 L387–L391 |
| `provider` | `^[a-z][a-zA-Z0-9]*\.ts$` | `<conf>/providers/` | `<id>.ts` | E12 L482；E13 L414–L423、L481 |
| `agent` | `^[a-z][a-zA-Z0-9]*\.agent\.zip$` | （见 E12 L492，委托 `@/utils/teams/install`） | — | E12 L492 |

**关键事实**：`<conf>` 即 Toonflow 的配置根目录。插件**不进入用户工作区**（`platform/` 侧的 `workspace/`），而落在应用私有目录 —— 这意味着插件代码的执行权限等同于应用本体权限。

**确定性：已确认**（目录名与文件名规范逐字取自 E12/E13/E14/E15/E16）。

### 1.3 下载与安装的完整链路

`[U]` 完整链路（自市场搜索到落盘）：

```
① searchPluginMarket(E10 L36–L50)
   └─ queryMarket → u.channel.getChannel().getPlugins(query, {token, signal})  (E10 L30)
   └─ 过滤：item.state === 1 && item.fileName && item.link  (E10 L41)
   └─ 缓存：recentPlugins Map（最多 500 条，10 分钟过期）(E10 L24、L40、L48)

② resolveMarketPlugin(E10 L59–L67)
   └─ 从 recentPlugins 取 id；selectedSource() 校验 token 未变、未过期 (E10 L52–L57、L63–L64)
   └─ if (!plugin.installable) throw「Agent 功能处于测试阶段，暂未开放安装」 (E10 L65)

③ 用户确认（E11 L25–L36 / E23 L41–L67）
   └─ requiresLocalApproval: true + ElMessageBox 二次确认
   └─ 提示文案：「插件可能执行代码并访问本地文件，请仅安装信任来源的插件。」 (E11 L32、E23 L58)

④ installMarketPlugin(E10 L82–L104)
   └─ 再次 queryMarket，用原查询复核选中的发布记录 (E10 L85–L86)
   └─ 逐字段比对 current vs plugin：type/identifier/version/name/supplier/fileName/artifactAddress(link)
      不一致 → throw「分页已失效，请重新搜索」 (E10 L89–L93)
   └─ 监听账号 token 变更并 abort (E10 L94–L97)
   └─ installRemotePlugin(type, item.link, fileName, false, version, signal, identifier)  (E10 L101)

⑤ installRemotePlugin(E12 L474–L503)
   └─ remoteAddress(url)：仅允许 http/https，拒绝含账号密码的 URL (E12 L61–L69)
   └─ 文件名规范校验 (E12 L482–L487)
   └─ download()：30 秒超时、最多 5 次重定向、手动 redirect、大小上限 20 MB(provider 为 2 MB) (E12 L87–L127、L488)
   └─ 分派到 installNode / installExt / installTool / installSkill / addMediaProvider / installTeam

⑥ 落盘（按类型）
   └─ node: installNode(E12 L134–L163) → writeWorkspaceFile(path, source, !current)
   └─ tool: installTool(E12 L197–L228) → writeWorkspaceFile + delete require.cache[path] (E12 L222–L224)
   └─ ext:  installExt(E12 L165–L195) → writeWorkspaceFile
   └─ skill: installSkill(E12 L381–L472) → 暂存目录 → rename 原子切换（见 §1.7）
   └─ provider: addMediaProvider(E13 L475–L493) → writeWorkspaceFile(path, source, true)
```

### 1.4 校验了什么 / 没校验什么（核心缺口）

`[U]` **已实现的校验**（按类别）：

| 类别 | 具体校验 | 位置 | 性质 |
|---|---|---|---|
| 传输 | 仅 `http:`/`https:`；拒绝 URL 内嵌账号密码 | E12 L61–L69 | 结构性 |
| 传输 | 30s 超时、最多 5 次重定向且每跳重校验协议 | E12 L87–L127 | 结构性 |
| 容量 | 20 MB 上限（provider 2 MB）；`readBounded` 流式限流 | E12 L17、L71–L85、L488 | 结构性 |
| 完整性 | ZIP：`crc32` 校验 + 解压大小 + 头尾一致性 + 条目不重叠 | E12 L258–L327（尤其 L320） | **仅容器自洽** |
| 完整性 | TAR：USTAR 头 checksum + size 校验 | E12 L329–L379（尤其 L353–L357） | **仅容器自洽** |
| 完整性 | GZIP：`DecompressionStream` 解压后限长 | E12 L331–L338 | **仅容器自洽** |
| 结构 | node：含 `toonflowNodeHost`、含 `toonflowNodes.<name>` 导出、语法 scan | E12 L139–L148 | 静态检查 |
| 结构 | tool：`/*! toonflowTool:... */` 头 JSON、name 与文件名一致、有 default 导出 | E14 L26–L38；E12 L202–L205 | 静态检查 |
| 结构 | ext：`/*! toonflowExt:... */` 头 JSON、id 与文件名一致、语法 parse | E16 L52–L67、L69–L102 | 静态检查 |
| 结构 | skill：必须且仅含一个 `SKILL.md`；资源必须在 SKILL.md 目录内 | E12 L387–L391 | 静态检查 |
| 结构 | provider：`export default` 对象字面量、字面量约束、id 与文件名一致 | E13 L312–L378 | 静态检查 |
| 路径安全 | `skillPath` 拒绝 `..`/不安全段；ZIP/TAR 拒绝链接、设备、特殊文件 | E12 L230–L236、L294、L359 | 结构性 |
| 路径安全 | 目录不得为符号链接（nodes/tools/ext/skills/providers 全覆盖） | E12 L151、L172、L404；E13 L421、L429 | 结构性 |
| 路径安全 | `isWithin` 校验暂存/目标路径在根内 | E12 L439、L444 | 结构性 |
| 版本 | 已有版本必须**严格高于**才允许覆盖；否则 409 | E12 L49–L54、L157、L187、L219、L429 | **仅单调递增比较** |
| 市场一致性 | 安装前用原查询复核 type/identifier/version/name/supplier/fileName/link | E10 L89–L93 | 一致性（非安全） |
| 账号 | 安装期间 token 变更即 abort | E10 L94–L97、L32 | 会话一致性 |
| 人工确认 | 必须本机用户点确认 | E11 L25–L36；E23 L41–L67 | 人工控制 |
| 凭据脱敏 | 供应商错误信息中的 apiKey/token/password 等被替换为 `••••••` | E13 L74–L97、L101–L144 | 输出侧脱敏 |

`[U]` **未校验的（安全缺口）**：

| # | 缺口 | 证据 | 影响 |
|---|---|---|---|
| G1 | **无任何签名校验** | 全量文件中不存在公钥、签名、证书、`verify` 相关逻辑；E12 下载后直接 `decodeText(bytes)` 进入安装 | 攻击者可替换市场响应体，任意代码被安装并执行 |
| G2 | **无来源校验** | 下载地址仅校验协议为 http/https（E12 L65）；`artifactAddress` 只做 URL 规范化，不校验 host 是否在允许清单（E10 L69–L80） | 任意 HTTP 主机可作为插件源；无「仅官方域」约束 |
| G3 | **无内容哈希校验** | 下载后不比对任何期望哈希；ZIP/TAR 的 crc32 只证明「容器没坏」，不证明「内容是发布者提交的」 | 传输层篡改、镜像站投毒均不可检出 |
| G4 | **无依赖声明与解析** | 安装器不解析插件的依赖声明，也不对插件安装任何依赖 | 依赖冲突、依赖投毒无拦截点 |
| G5 | **无权限声明** | 插件 manifest（node/tool/ext/skill 头部 JSON、provider 的 export default）**均无权限字段**；E14 L97 注释直白写明「工具是可信的服务端代码，不是沙箱」 | 插件可执行任意服务端代码，无静态权限边界 |
| G6 | **无工具白名单** | 工具插件通过 `import()` 在宿主进程内加载（E14 L96–L110），`createTools` 返回的任意工具直接进入 Agent 工具面 | 插件可新增任意工具，无白名单 |
| G7 | **无文件路径约束** | node/tool/ext/provider 均为宿主进程内执行，无工作区沙箱、无路径白名单 | 插件可读写工作区与配置目录任意路径 |
| G8 | **无网络出站域名约束** | provider 通过 `this.tool.fetch` 任意出站（E13 L676–L680） | 插件可外传数据到任意域名 |
| G9 | **无进程/子进程约束** | provider 的 `terminal` 需确认（E13 L690–L696），但确认只是 UI 开关；`runTerminal` 支持任意 command + env + cwd（E13 L186–L234） | 确认后即等于任意命令执行 |
| G10 | **无回滚机制** | `installNode/installExt/installTool` 直接 `writeWorkspaceFile` 覆盖（E12 L159、L190、L222），旧版本不留存 | 安装失败或投毒后无法回退 |
| G11 | **无离线镜像机制** | 安装流程只有 `download()` 走网络（E12 L87–L127），无本地镜像目录/本地源回退 | 断网即无法安装，也无法复现历史版本 |
| G12 | **无版本锁文件** | `version` 仅用于「严格递增」比较（E12 L49–L54），不构成锁定到指定版本 | 无法保证部署的是被评审过的那个版本 |
| G13 | **版本可被降级覆盖** | `force` 参数跳过版本比较（E12 L157、L183–L188、L213、L418），且 `force` 可由调用方传入 | 降级攻击（装旧版已知漏洞版）不被拦截 |
| G14 | **插件服务默认监听 `0.0.0.0`** | E2 L74、L83 | 插件注册的 HTTP/WS 服务面在局域网可访问 |
| G15 | **插件页面为 CSP sandbox，但插件 API 面无同源身份** | E2 L85 | 页面隔离与 API 能力不对称 |

**确定性**：
- G1–G3（无签名/来源/哈希）：**已确认** —— 在已取得的全部 25 个文件中不存在任何签名/证书/公钥/期望哈希比较逻辑；E12 的 `download()` 返回 bytes 后直接进入类型分派，中间无完整性比对。
- G4、G12（无依赖解析、无锁文件）：**已确认** —— 安装器 E12/E13 全文无依赖字段读取、无 lock 文件读写。
- G5–G9（无权限面、无白名单、无路径/网络/进程约束）：**已确认** —— E14 L97 的注释是上游自己的显式声明。
- G10–G13（无回滚、无镜像、无锁、force 可降级）：**已确认** —— 仅 `installSkill` 有目录级备份（见 §1.7），其余类型无。
- G14、G15：**已确认** —— E2 readme 原文。

### 1.5 版本字段的实际用途

`[U]` `version` 在上游的作用**仅限于「防止版本回退」的比较**，不构成版本锁：

- `parsePluginVersion`（E12 L41–L47）：严格 SemVer 正则，`0|[1-9]\d*` 三段 + 可选 prerelease + 可选 build；无 `v` 前缀；不允许前导零。
- `requireNewerVersion`（E12 L49–L54）：要求 `next > installed`（`Bun.semver.order(next, installed) <= 0` 即 409 拒绝），否则提示「请在开发者设置中使用强制安装」。
- 各类型版本来源：
  - node：头部 `/*! toonflowNode:{"version":...} */`（E12 L56–L59 `nodeVersion`）
  - tool：`/*! toonflowTool:{...} */` 头部 metadata 的 `version`（E14 L26–L38、E12 L215–L219）
  - ext：`/*! toonflowExt:{...} */` 头部 metadata 的 `version`（E16 L36–L50、E12 L185–L187）
  - skill：`SKILL.md` frontmatter 的 `metadata.version`（E12 L424–L429）
  - provider：`export default` 对象的 `version` 字段（E13 L351、L359）
- 市场版本（`marketVersion`）优先于包内版本：`marketVersion ?? metadata.version`（E12 L157、L187、L219、L429）。
- **市场记录版本与包内版本的一致性未被强制**：`installMarketPlugin` 只比对市场端 version 与卡片 version（E10 L89–L93），不校验包内声明的 version 是否等于市场 version。

**结论**：上游**没有**版本锁概念。`version` 是「防止降级的计数器」，不是「锁定到指定版本」的约束。**「版本锁」必须由本项目新增**。

**确定性：已确认**。

### 1.6 依赖声明

`[U]` **上游不支持插件声明依赖**：

- node/tool/ext/skill 的 manifest 头部 JSON 中**没有依赖字段**（E15 L15–L21 节点 metadata 解析、E14 L26–L38 工具 metadata、E16 L36–L50 扩展 metadata、E12 L387–L400 技能 frontmatter）；skills 的 frontmatter 只解析 `name`/`description`/`metadata.version`（E12 L394–L400、E12 L424–L426）。
- provider 的 `export default` 对象只允许 `id/label/icon/version/readme/modelsUrl/rules/models` 及 `apiUrl/protocol/apiKey/headers/maxRequest*` 等固定字段（E13 L348–L368、E13 L386–L393）；**无 dependencies 字段**，且 `literal()` 强制「元数据必须直接使用字面量」（E13 L291），无法表达动态依赖。
- 安装器**不解析、不下载、不安装任何依赖**（E12 全文；E13 `addMediaProvider` 全文）。
- 依赖冲突面：node 插件内嵌 `serverTool`（E15 L70–L81），会被写到 `<conf>/nodes/pluginResources/<name>/server<revision>.tool.js` 并经 `loadToolModule` 在宿主进程内 `import()`（E15 L106–L126；E14 L96–L110）；tool 插件直接 `import()` 到宿主进程（E14 L98）。**插件代码与宿主共享同一 Node/Bun 依赖解析空间**。

**结论**：依赖声明与依赖解析在上游**完全缺位**。本项目的「依赖与权限声明」前提需**从零新增 manifest 字段 + 安装期解析 + 运行时强制**三层。

**确定性：已确认**（依据 E12/E13/E14/E15/E16 中 manifest schema 的完整字段枚举与安装器全文）。

### 1.7 权限面与执行模型

`[U]` **五类插件的执行面**：

| 类型 | 执行位置 | 隔离 | 证据 |
|---|---|---|---|
| `tool` | **宿主 Bun/Node 进程内**，`await import(pathToFileURL(path).href)` | **无**（上游原文注释：「工具是可信的服务端代码，不是沙箱」） | E14 L96–L98 |
| `node` | 画布加载执行（`toonflowNodeHost` 约定），其内嵌 `serverTool` 走 `loadToolModule` → 宿主进程内 `import()` | **无** | E12 L142；E15 L125–L126；E14 L98 |
| `ext` | 宿主加载执行；前端侧提供上下文 `server` | **无** | E12 L142–L148；E2 L5 |
| `provider` | `node:vm` 的 `SourceTextModule` | **仅上下文全局隔离**（`createContext` 白名单：Buffer/atob/btoa/URL/URLSearchParams/TextEncoder/TextDecoder/Blob/AbortController/AbortSignal/setTimeout/clearTimeout；`codeGeneration:{strings:false,wasm:false}`；`importModuleDynamically` 与 `link` 均拒绝 import） | E13 L649–L661 |
| `skill` | 作为 Markdown/资源被 Agent 读取，不直接执行代码 | 天然无代码执行面 | E12 L381–L472；E13/E14 无涉 |

`[U]` **provider 的 VM 隔离边界（关键限制）**：
- E13 L649 注释原文：「VM 只隔离可信供应商的全局上下文；不可信代码需要独立进程等更强隔离。」
- VM 上下文**不含** `process`、`require`、`fs`、`child_process`（E13 L650–L653 白名单）；`providerTranspiler` 定义 `require: "undefined"`（E13 L23）。
- 但 VM 内**可直接拿到 `this.tool.fetch`**（E13 L676–L680，注入真实 `fetch`）→ **任意出站网络**。
- `this.tool.terminal`（E13 L690–L696）：需 `terminal && id !== "toonflow" && getRuntimePlatform().local && !isEnabled()` **且** 已安装源码与当前源码逐字相同（`getMediaProvider(id).source === source`）→ 确认后放行 `runTerminal`。
- `runTerminal`（E13 L186–L234）支持任意 `command[]`、任意 `cwd`（默认 `homedir()`）、任意 `env`（`{...process.env, ...input.data.env}`）、`stdin`、超时（默认 600000 ms）。**`env` 合并了完整 `process.env`** → 子进程可读到宿主全部环境变量（含可能的密钥）。
- `this.tool.image` / `this.tool.media` / `this.tool.audio` / `this.tool.ffmpeg`（E13 L681–L689）→ 可读写文件（ffmpeg 用 `cwd` 工作区）。

`[U]` **UI 确认不是安全边界**：
- `confirmPluginInstall`（E23 L41–L67）是 `ElMessageBox.confirm`，仅是一个 `switch` 级别的用户开关。
- `confirmProviderTerminal`（E23 L13–L27）同理。
- E11 L32 / E23 L58 的提示文案「插件可能执行代码并访问本地文件，请仅安装信任来源的插件」是**风险告知**，不是技术拦截。

`[U]` **工具权限面的现状（`packages/tools/canvas`）**：
- `nodeToolPermissionsSchema`（E20 L5–L12）仅定义 `allowImage/allowVideo/allowAudio` + 三类 `*ToolNames` 追加名单。
- `isNodeToolAllowed`（E20 L15–L20）只判断 `generateImage/generateVideo/generateAudio` 三类**宿主内置**媒体生成工具是否允许，**不覆盖插件新增工具**。
- `canvasOperations`（E20 L95–L114）共 18 个画布操作，含 `nodeTools`（L113）—— 调用画布节点注册的 `node:functionName`，其 description 明写「返回值由具体业务函数决定，五个画布读取工具的 64 KiB 限制不适用于此执行入口」。
- 结论：**节点函数调用是一条无额外权限门禁的通用执行入口**。

`[U]` **插件服务面（`packages/pluginServer`）**：
- `readme.md`（E2 L74）明写：「默认在首次注册时监听 `0.0.0.0` 的动态端口」。
- E2 L83：「返回地址包含本次服务的随机访问凭据，持有完整地址的客户端即可访问该服务」。
- E2 L85：插件页面用 CSP sandbox，但网关过滤 Cookie/Authorization 头，**插件 API 侧无主应用身份**。
- E2 L72：「外部 HTTP／WS 由同一 Bun 进程中的插件网关接收，只转发到已注册的 Node／Ext 实例，不开放主应用 API。」
- E2 L68 限额：HTTP 正文/响应 ≤ 8 MB、请求等待 ≤ 30s；WS 单消息 ≤ 1 MB、每连接积压 ≤ 4 MB；每服务 ≤ 128 路由 / 64 WS 连接；每宿主 ≤ 32 服务。

**结论**：上游权限模型 = **「信任模型」而非「能力模型」**。全开放若无签名与来源校验，等于**任何能写市场记录或劫持下载链路的人都可以在本机获得任意代码执行**。

**确定性：已确认**。

### 1.8 回滚与离线镜像

`[U]` **回滚**：
- `installNode` / `installExt` / `installTool` / `addMediaProvider`：直接覆盖写（E12 L159、L190、L222；E13 L485），**旧版本不留存**。安装中断可能留下**半写状态**（依赖 `writeWorkspaceFile` 的原子性实现，未取得该文件，**未确认**）。
- `installSkill`（E12 L381–L472）**是唯一有备份语义**的类型：
  - 暂存 `mkdtemp(join(root, ".skillInstall"))` → `new/`（E12 L438–L447）
  - `rename(target, backup)` → `rename(staged, target)`（E12 L449–L452）
  - 切换失败时 `rename(backup, target)` 原路恢复（E12 L453–L461）；恢复也失败则抛 `AggregateError` 并保留 backup 路径供人工恢复（E12 L457–L459）
  - `finally` 清理暂存目录（E12 L465–L471）
  - **注意**：这是**单次安装的失败回滚**，不是「回退到上一个已知良好版本」的用户可见能力。
- 卸载：市场侧有 `deletePlugin` 路由（E24 同目录 `routes/channel/plugin/deletePlugin.ts`，未取得全文），但**卸载不等于回滚**（无法恢复旧版本内容）。

`[U]` **离线镜像**：
- **完全不存在**。E12 全文唯一的取件路径是 `download(url, ...)`（E12 L87–L127），必须走网络。
- 无本地镜像目录、无 `file://` 源支持（`remoteAddress` 只接受 `http:`/`https:`，E12 L65–L67）、无镜像清单、无离线安装模式。
- 唯一与「本地」相关的是 `installMarketPlugin` 的上传入口（`uploadPlugin`），但那是本机用户上传自己的文件，不是镜像机制。

**结论**：**离线镜像与一键回滚两项在上游完全缺位**，必须本项目新增。

**确定性：已确认**。

### 1.9 Agent 类插件为何不可安装

`[U]` 三处一致的硬编码拒绝：

1. `pluginDetails`（E10 L18）：`installable: item.type !== "agent"` → 卡片层面标记不可安装。
2. `resolveMarketPlugin`（E10 L65）：`if (!plugin.installable) throw new Error(t`Agent 功能处于测试阶段，暂未开放安装`)`。
3. `installMarketPlugin`（E10 L83）：`if (plugin.type === "agent") throw new Error(t`Agent 功能处于测试阶段，暂未开放安装`)`。

`[U]` 但安装器本身**具备** agent 分支：E12 L482 的模式表含 `agent: /^[a-z][a-zA-Z0-9]*\.agent\.zip$/`，E12 L492 `result = await (await import("@/utils/teams/install")).installTeam(fileName, bytes, force, marketVersion)`。即：**能力已具备，闸门在上层**。

`[U]` 对四项前提的约束含义：
- Agent 类是**权限最高**的插件形态（多角色协作、会话状态、可能含模型调用与工具编排），上游以「测试阶段」整体封禁。
- 本项目的 D8「全开放」若要覆盖 agent 类，**必须先**补齐四项前提，且 **agent 包的 manifest 权限声明必须最严格**（默认拒绝工具调用、默认拒绝出站网络）。
- 反之，若 P0-04 → P5-07 交付时 agent 类仍处封禁态，**不违反** D8（全开放指市场对开发者的开放程度，不是指 agent 类必须开放）；但**必须在交付说明中写明**，避免被理解为「已支持安装 agent 插件」。
- agent 的 `installTeam` 实现**未取得全文** → 其自身的依赖/权限/回滚行为**未确认**，故本方案对 agent 类采取「按最严假设设计 + 落地前须补取证」的保守立场。

**确定性：已确认**（拒绝逻辑）；**部分确认**（agent 安装器内部行为，因 `installTeam` 未取得全文）。

### 1.10 上游已有的安全资产（应复用的部分）

`[U]` 上游并非「零安全」，以下能力应保留并纳入本项目前提设计：

| 资产 | 说明 | 证据 |
|---|---|---|
| 符号链接防护 | 所有插件目录拒绝为 symlink | E12 L151、L172、L207、L404；E13 L421、L429 |
| 路径逃逸防护 | `isWithin` + `skillPath` 段校验 | E12 L230–L236、L439、L444 |
| 容器完整性校验 | ZIP crc32 / TAR checksum / GZIP 长度 | E12 L258–L379 |
| 容器特殊文件拒绝 | 拒绝链接、设备、PAX/GNU 扩展、ZIP64、加密包 | E12 L269–L270、L289、L294、L359 |
| 解压炸弹防护 | 20 MB 解压后上限、2000 条目上限、路径冲突检测 | E12 L245、L271、L297 |
| 目录切换原子性 | skill 用 rename + backup 恢复 | E12 L449–L461 |
| 凭据脱敏 | 供应商错误信息与任务恢复数据中的密钥替换/拒绝 | E13 L74–L97、L120–L123、L133 |
| provider VM 上下文白名单 | 有限全局、无 import、无代码生成 | E13 L650–L661 |
| 人工确认闸 | 安装与命令行调用都需本机用户确认 | E11 L25–L36；E23 L41–L67；E13 L308–L310 |
| 版本单调性 | 拒绝降级覆盖（除 force） | E12 L49–L54 |
| 插件服务限额 | 8MB/30s/128 路由/64 WS/32 服务 | E2 L68、L87 |

---

## 2. 四项前提的方案设计

> 全部为**设计提案**，尚未实现。实现任务见 §5。

### 2.1 前提①：签名与来源校验

#### 2.1.1 签名方案选型对比

| 方案 | 信任根 | 密钥轮换/吊销 | 离线可用 | 供应链攻击成本 | 适用性 | 结论 |
|---|---|---|---|---|---|---|
| **Ed25519 离线签名**（自管） | 自建根密钥 | 根密钥离线保管；每个发布者密钥有 `keyId` + 到期日 + 吊销清单 | ✅ 完全离线 | 高（需私钥） | 插件市场是**封闭集合**（官方 + 已注册开发者），不需要公共透明日志 | **选用** |
| **Sigstore / cosign（keyless）** | 公共透明日志 Rekor + Fulcio | 自动短期证书 + 自动吊销 | ⚠️ 需缓存 bundle（`bundle` 可离线验签，但吊销状态需周期性刷新） | 低（任何人可申请身份） | 需要公开身份与公共审计；「任意 Git URL 来源」场景有价值 | **备选（第二阶段）** |
| **npm provenance** | npm 官方 Sigstore 集成 | npm 侧吊销 | ❌ 依赖 npm 生态 | 中 | 上游插件**不走 npm 分发**，形态不匹配 | **不选用** |
| **SHA256 清单**（仅哈希） | 无 | 无 | ✅ | **极低**（攻击者改内容重算哈希即可） | 只能防传输损坏与镜像污染，**不能**防投毒 | **不作为安全边界**，仅作为镜像完整性辅助 |

**选型结论**：`[D]` 采用 **Ed25519 离线签名 + 自建信任根 + 分层信任策略**。理由：

1. 插件市场是**封闭信任域**（官方 + 已注册开发者），不是公共包生态。公共透明日志（Sigstore）解决的是「公众可验证身份」，对本场景收益有限而运维成本高（需常驻 Rekor 缓存、周期性吊销状态刷新）。
2. 插件执行面是**宿主进程内任意代码**（E14 L97、E13 L649），攻击后果是「本机沦陷」，不是「某个网页出错」。必须用**离线可验证、攻击成本高**的机制。
3. Ed25519 是现代标准（RFC 8032），Node/Bun 原生 `crypto.sign`/`crypto.verify` 支持，**无外部依赖**，适合离线场景。
4. SHA256 清单**保留**但降级为「镜像完整性」辅助手段（见 §2.4），不作为来源认证。

#### 2.1.2 信任根设计

`[D]` **两级信任根 + 一条策略链**：

```
Root A（平台根，只签「信任策略」）
  └─ 持有离线：root_ed25519.key（永不落盘到开发机）
  └─ 签出：registry/trust-policy.json（含允许的来源域、允许的发布者 keyId 集合、策略版本号）
        └─ 发布者公钥：registry/keys/<keyId>.pub（Ed25519 公钥，PEM/SPKI base64）
        └─ 发布者签名：registry/publishers/<keyId>.sig（对 trust-policy 的签名）
```

**信任链验证顺序**（客户端离线可完成）：
1. 用内嵌的 Root A 公钥验 `trust-policy.json` 的签名 → 策略未被篡改。
2. 策略中的 `allowedKeyIds` 集合 → 决定「哪些发布者公钥此刻被信任」。
3. 用策略认可的发布者公钥验插件包签名 → 插件确实由受信发布者发布。
4. 用发布者公钥 + `keyId` 反查吊销清单 → 吊销即 fail-closed。

**信任根选型理由**：
- **自建根密钥** vs **公开透明日志**：自建根允许本项目在**离线环境**独立完成验证（洋子工作台是本地优先的 6G 笔记本部署，E2 L72 表明插件服务在同机 Bun 进程）。公开透明日志需要网络可达 Rekor 或维护离线镜像。
- 自建根的**代价**：根密钥私钥是单点。缓解：① 私钥离线保管（不落盘仓库、不进 CI）；② 根密钥的轮换用「新根签旧根」的方式做信任继承（见 §2.1.5）。
- **根公钥必须硬编码进构建产物**（`platform/` 侧的常量），使其不可被插件安装流程替换。

#### 2.1.3 来源策略

`[D]` **三层来源分级**（与 §3 的开放范围降级联动）：

| 级别 | 来源 | 签名要求 | 依赖/权限 | 开放范围档位 |
|---|---|---|---|---|
| **L0 官方** | 官方发布仓库（`https://github.com/HBAI-Ltd/...` 或平台自有域） | 平台根**直签** | 可申请全部权限，仍需声明 | 全开放档 |
| **L1 已注册开发者** | 开发者自有域 / 任意 Git URL，但发布者公钥已在 registry 注册 | 发布者私钥签，根签策略确认该 keyId | 权限上限受限（见 §2.3.3） | 已注册开发者档 |
| **L2 任意来源** | 未注册公钥的任意 HTTP/Git 源 | **无有效签名** | — | **禁止安装**（fail-closed） |

**「允许哪些来源」的具体策略**：
- 允许 **L0 官方仓库 + L1 已注册开发者的自有域**。
- **允许任意 Git URL 作为「已注册开发者」的构建输入**（即：注册开发者可以声明「我的插件源码在任意 Git URL」，只要他用注册私钥对**构建产物**签名）。这保留了「全开放」的技术含义：来源不受平台限制。
- **禁止**：安装流程中由**插件自身**声明的任意 URL 作为额外拉取源（即禁止插件在安装期再拉取依赖到未声明的域）。
- **禁止**：非 `https:` 的下载源（除离线镜像的 `file:` 本地路径，走 §2.4 通道）。

`[U]` **必须补的缺口**：E12 L65 现在接受任意 `http:`/`https:`；E10 L69–L80 的 `artifactAddress` 不校验 host。L0/L1 策略要求把「允许 host 集合」写进 `trust-policy.json`，并在校验点 **fail-closed**。

#### 2.1.4 签名信封格式

`[D]` 插件包旁置一份签名信封（不改动包内结构，避免破坏上游安装器的字节级假设）：

```json
{
  "schema": "toonflow.plugin.signature.v1",
  "algorithm": "ed25519",
  "keyId": "pub_2026a1b2c3",
  "signedAt": "2026-12-03T10:00:00Z",
  "expiresAt": null,
  "artifact": {
    "type": "tool",
    "name": "myTool",
    "version": "1.4.2",
    "fileName": "myTool.tool.js",
    "sha256": "9f2c...（小写 hex，64 字符）"
  },
  "signature": "base64(Ed25519 签名)",
  "signedPayload": "<被签名的规范化字节串，见下>"
}
```

**规范化签名载荷（canonical payload）**：
```
"toonflow.plugin.signature.v1\n"
+ type + "\n" + name + "\n" + version + "\n" + fileName + "\n" + sha256 + "\n"
+ keyId + "\n" + signedAt + "\n"
```
- 逐字段 `\n` 连接，**无 JSON 序列化歧义**（避免 canonical JSON 库差异）。
- `sha256` = 插件**原始字节**的 SHA-256（在下载后、任何解码前计算）。

**关键**：`sha256` 同时解决了 G3（内容哈希缺失）—— 签名覆盖哈希，签名覆盖了「谁发布的这份字节」。

#### 2.1.5 密钥轮换与吊销

`[D]`：

| 机制 | 设计 |
|---|---|
| **发布者密钥轮换** | 发布者可提交新公钥 → 平台运营用 Root A **重新签发 trust-policy**（含新旧两个 keyId，`notBefore`/`notAfter` 窗口）→ 旧钥到期自动失效，新钥生效。**旧钥到期前仍接受**，保证滚动升级不中断。 |
| **紧急吊销** | 平台运营把 keyId 加入 `trust-policy.json` 的 `revokedKeyIds` 并重签策略 → 客户端拉取新策略后立即拒绝该 keyId 的所有插件。吊销**立即生效**（不等窗口）。 |
| **离线吊销** | 策略文件随离线镜像一并分发（§2.4），断网时仍能用最新策略拒绝已吊销 key。 |
| **根密钥轮换** | 新根签旧根的公钥 → 客户端信任链变成 RootA → RootB → RootC（信任继承，depth 上限 3）。旧根的策略在 `notAfter` 后失效。 |
| **签名过期** | 信封 `expiresAt` 可选；设置后过期即拒绝（用于短期授权的开发者插件）。 |

#### 2.1.6 失败时的行为（fail-closed）

`[D]` **统一规则**：签名/来源校验失败 → **拒绝安装**（不是警告、不是降级放行），错误信息明确指出失败原因与所需补救。

| 失败情形 | 行为 | 错误码 |
|---|---|---|
| 无签名信封 | 拒绝 | `PLUGIN_UNSIGNED` |
| 签名验不过 | 拒绝 | `PLUGIN_BAD_SIGNATURE` |
| keyId 不在信任策略 | 拒绝 | `PLUGIN_UNTRUSTED_KEY` |
| keyId 已吊销 | 拒绝 | `PLUGIN_KEY_REVOKED` |
| 根公钥验不过策略 | 拒绝全部插件安装 | `PLUGIN_POLICY_INVALID` |
| sha256 与实际字节不符 | 拒绝 | `PLUGIN_ARTIFACT_MISMATCH` |
| 下载源 host 不在允许集合 | 拒绝 | `PLUGIN_SOURCE_NOT_ALLOWED` |
| 信封已过期 | 拒绝 | `PLUGIN_SIGNATURE_EXPIRED` |

**例外（唯一）**：**离线镜像本地源**（`file:` 且位于镜像目录内）—— 走 §2.4 的镜像清单校验，镜像清单本身由平台根签名，因此等价于来源可信。

#### 2.1.7 测试用例（前提①）

| 编号 | 前置 | 步骤 | 预期结果 | 判定方式 |
|---|---|---|---|---|
| **T1-SIG-01**（正例） | 平台根公钥已内置；测试发布者 keyId `pub_test01` 在 trust-policy 的 allowed 集合内 | 构造 `myTool.tool.js`（字节 B）与其签名信封（`sha256(B)` 正确、Ed25519 签名正确）；走安装链路 | 安装**成功**；插件进入 `<conf>/tools/myTool.tool.js`；审计日志记 `signature=verified, keyId=pub_test01` | 安装返回 success；`sha256(落盘文件) == 信封 sha256` |
| **T1-SIG-02**（正例） | trust-policy 含两个 keyId：`pub_test01`（`notBefore` 已过）与 `pub_test02`（`notBefore` 未到） | 用 `pub_test02` 签名的插件走安装 | **被拒绝**，错误 `PLUGIN_UNTRUSTED_KEY`（`notBefore` 未到） | 安装失败且错误码精确匹配 |
| **T1-SIG-03**（负例·篡改） | 同 T1-SIG-01 | 签名后**修改插件文件 1 个字节**（其余不变），再走安装 | **被拒绝**，错误 `PLUGIN_ARTIFACT_MISMATCH`；**不落盘**任何文件 | 安装失败；`<conf>/tools/` 下无该文件 |
| **T1-SIG-04**（负例·越权来源） | trust-policy 的 allowedHosts = `["market.toonflow.example", "cdn.toonflow.example"]` | 构造指向 `https://evil.example.com/x/myTool.tool.js` 的链接（含自签信封），走安装 | **被拒绝**，错误 `PLUGIN_SOURCE_NOT_ALLOWED`；不发起下载（或下载前拒绝） | 安装失败；错误码精确匹配；**网络层无对 evil 域的请求** |
| **T1-SIG-05**（负例·吊销） | trust-policy 初始无 `pub_test01` 的吊销 | 先用 `pub_test01` 签名插件 → 安装成功 → 运营重签策略加入 `revokedKeyIds: ["pub_test01"]` → 客户端拉取新策略 → 用同一 keyId 再装 | **被拒绝**，错误 `PLUGIN_KEY_REVOKED` | 第二次安装失败；错误码精确匹配 |
| **T1-SIG-06**（负例·根失效） | 客户端内置根公钥被替换为另一把（模拟根被攻陷） | 拉取正常签名的 trust-policy | **被拒绝全部安装**，错误 `PLUGIN_POLICY_INVALID` | 安装失败；错误码精确匹配 |

**共 6 条：正例 2、负例 4。**

---

### 2.2 前提②：版本锁

#### 2.2.1 上游 `version` 字段的复用方式

`[U]` 上游已有 `version` 语义（E12 L41–L54）：
- 格式：严格 SemVer（无 `v` 前缀、无前导零），可含 prerelease 与 build。
- 语义：**「必须严格高于已装版本」**，否则 409。

`[D]` **复用而非替换**：
1. 复用 `parsePluginVersion` 的 SemVer 校验规则作为锁文件的版本格式约束（避免两套 SemVer 解析器）。
2. 复用 `version` 字段作为锁文件中的版本标识 —— 锁文件的 `version` 必须等于插件内声明的 `version`（对 node/tool/ext/skill 分别取头部 JSON / frontmatter，对 provider 取 `export default.version`）。
3. **补上游缺的一条**：安装时**强制校验「包内 version == 市场 version == 锁文件 version」**三者一致。上游 E10 L89–L93 只比对市场端与卡片端，未校验包内声明。

#### 2.2.2 锁文件格式

`[D]` 锁文件：`docs/legal/PLUGIN-LOCK.json`（或 `platform/` 运行时的 `<conf>/plugin-lock.json`），**提交进仓库**并纳入 D1 的 tag 评审。

```json
{
  "schema": "toonflow.plugin-lock.v1",
  "lockVersion": 1,
  "generatedAt": "2026-12-03T10:00:00Z",
  "upstream": {
    "repo": "HBAI-Ltd/Toonflow-app",
    "commit": "2112d7cd65374d11ce67f64790705618c261f597"
  },
  "plugins": [
    {
      "type": "tool",
      "name": "myTool",
      "identifier": "com.example.mytool",
      "version": "1.4.2",
      "sha256": "9f2c...",
      "source": {
        "channel": "market",
        "marketId": 12345,
        "allowedHosts": ["market.toonflow.example"]
      },
      "dependencies": [],
      "permissions": {
        "network": { "outbound": ["api.example.com"] },
        "filesystem": { "read": ["workspace/**"], "write": ["workspace/cache/**"] },
        "process": { "spawn": false },
        "env": { "allow": [] },
        "tools": { "allow": ["generateImage"] }
      },
      "signature": {
        "keyId": "pub_2026a1b2c3",
        "signedAt": "2026-12-03T09:00:00Z",
        "sha256": "9f2c..."
      }
    },
    {
      "type": "node",
      "name": "videoNode",
      "identifier": "com.example.videonode",
      "version": "0.9.0-rc.1",
      "sha256": "a1b2...",
      "source": { "channel": "offline-mirror", "mirrorPath": "plugins/videoNode/0.9.0-rc.1/videoNode.umd.js" },
      "dependencies": [],
      "permissions": { "network": { "outbound": [] }, "filesystem": { "read": ["workspace/**"], "write": [] }, "process": { "spawn": false }, "env": { "allow": [] }, "tools": { "allow": [] } },
      "signature": { "keyId": "pub_official", "signedAt": "2026-12-02T09:00:00Z", "sha256": "a1b2..." }
    }
  ]
}
```

**字段语义**：
- `version`：SemVer 精确版本（**不是**范围）。锁文件锁的是**精确版本 + 精确 sha256**。
- `sha256`：插件原始字节 SHA-256，与 §2.1.4 的信封一致。**版本号 + 哈希双保险**（防止「同版本号不同内容」的重新发布）。
- `permissions`：来自插件 manifest 声明，**逐条落进锁文件** → 锁文件是「权限快照」，升级需重新评审。

#### 2.2.3 语义化版本约束

`[D]` **三种约束，各有明确用途**：

| 约束 | 用途 | 例子 | 上游是否已支持 |
|---|---|---|---|
| **精确版本**（`1.4.2`） | 锁文件、离线镜像、CI 复现 | `version: "1.4.2"` | 上游只做「严格大于」比较，**不支持精确锁定** `[U]` E12 L49–L54 |
| **SemVer 范围**（`^1.2.0`） | **开发者本地**的「我要 1.x 最新版」 | `^1.2.0` | 不支持 |
| **`~` 补丁范围** | 只收补丁更新 | `~1.2.3` | 不支持 |

**约束规则**：
- **锁文件中只允许精确版本**。范围只在「开发者手动安装」的一次性请求里出现，安装时解析为**当时的具体版本并写入锁文件**。
- 解析 SemVer 范围的**唯一权威实现**必须与 `parsePluginVersion` 共享同一套语义（复用上游正则 + `Bun.semver.order` 的比较语义）。
- **prerelease 版本**（如 `0.9.0-rc.1`）默认**不参与范围解析**（需显式包含），避免把 RC 当稳定版自动升上去。E12 L43 的正则已支持 prerelease，`Bun.semver.order` 的顺序需专门用例锁定。

#### 2.2.4 已安装版本与锁文件冲突时的行为

`[D]` **默认拒绝（fail-closed），不做提示后放行**：

| 冲突类型 | 行为 | 理由 |
|---|---|---|
| 锁文件要求 `1.4.2`，已装 `1.4.1` | **拒绝安装**，`PLUGIN_LOCK_VERSION_MISMATCH`，提示「锁文件要求 1.4.2，请先 `plugin sync`」 | 静默升级会让部署内容偏离被评审的锁文件 |
| 锁文件要求 `1.4.2`，已装 `1.5.0`（更高） | **拒绝**，`PLUGIN_LOCK_VERSION_MISMATCH`（不自动降级；降级需显式 `--downgrade` 且仍须签名有效） | 防止「装了新版但锁文件没更新」的漂移被静默接受 |
| 锁文件 `sha256` 与已装文件哈希不同（同版本不同内容） | **拒绝**，错误 `PLUGIN_LOCK_ARTIFACT_MISMATCH`，并标记该插件为「已污染」，要求走 §2.4 的一键回滚 | 同版本号不同内容 = 典型的重新发布投毒 |
| 插件**不在**锁文件中（全新插件） | 允许安装，但**必须**追加写锁文件并进入评审队列（CI 断言锁文件未变更即失败） | 全开放需要能装新插件，但需人工过一眼 |
| 插件在锁文件中但本地已删除 | 允许「按锁文件重装」（离线镜像优先）；网络不可用时从镜像装 | 断网可恢复 |

**关键约束**：`[D]` **「允许安装但必须更新锁文件」不等于「静默放行」**。CI 流水线断言「运行后 `git diff --exit-code PLUGIN-LOCK.json` 必须为空」，任何未进锁文件的安装都会让 CI 红。

#### 2.2.5 上游 `master` 漂移的防护（呼应 D1）

`[U]` 上游插件实现散布在 `apps/server/src/utils/plugins/*`、`apps/server/src/lib/pluginMarket.ts`、`apps/server/src/utils/media/provider.ts`、`packages/pluginServer/*`、`packages/tools/canvas/*`。

`[D]` **防漂移三条**：
1. **上游 tag 评审**（D1 精神）：本 fork 固定在 release tag / commit；插件机制相关文件在上游有变更时，走 `docs/upstream/MERGE-CHECKLIST.md` 的评审闸门。
2. **锁文件记录上游基线**：锁文件含 `upstream.repo` + `upstream.commit`（见 §2.2.2）。上游 commit 漂移 → 锁文件校验失败 → 强制重新评审插件集。
3. **机制指纹校验（mechanism fingerprint）**：
   在锁文件里记录上游插件机制的关键常量指纹，例如：
   ```json
   "mechanism": {
     "installApiSignature": "installRemotePlugin(type,url,fileName?,force?,marketVersion?,signal?,marketIdentifier?,allowTerminal?)",
     "versionSemverPattern": "^(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)(?:-...)?(?:\\+...)?$",
     "fileNamePatterns": { "node": "...", "tool": "...", "ext": "...", "skill": "...", "provider": "...", "agent": "..." }
   }
   ```
   上游 merge 后指纹变化 → **前提方案需要复核**（见 §4）。

#### 2.2.6 测试用例（前提②）

| 编号 | 前置 | 步骤 | 预期结果 | 判定方式 |
|---|---|---|---|---|
| **T2-LOCK-01**（正例） | 锁文件含 `tool/myTool@1.4.2` + 正确 sha256；镜像/网络有该版本 | 走安装链路 | 安装成功；落盘文件 sha256 == 锁文件 sha256 | 安装返回 success；哈希比对相等 |
| **T2-LOCK-02**（正例） | 已装 `1.4.1`；锁文件要求 `1.4.2`；`1.4.2` 已签名且哈希匹配 | 执行 `plugin sync`（按锁文件安装） | 安装成功，版本升到 `1.4.2`；锁文件**未变更** | 安装成功；`git diff PLUGIN-LOCK.json` 为空 |
| **T2-LOCK-03**（负例·版本漂移） | 已装 `1.4.2`；锁文件要求 `1.4.2`，但可用源只有 `1.5.0` | 执行安装 | **被拒绝**，错误 `PLUGIN_LOCK_VERSION_MISMATCH`；不静默升级 | 安装失败；错误码精确匹配；已装版本仍为 `1.4.2` |
| **T2-LOCK-04**（负例·同版本不同内容） | 锁文件记 `1.4.2` / sha256=X；已装文件 sha256=Y（Y≠X，模拟重新发布投毒） | 执行安装 / 校验 | **被拒绝**，错误 `PLUGIN_LOCK_ARTIFACT_MISMATCH`；插件被标记「已污染」 | 安装失败；错误码精确匹配；标记记录存在 |
| **T2-LOCK-05**（负例·锁外插件） | 锁文件不含 `tool/newTool@2.0.0` | 直接安装 `newTool@2.0.0`（签名有效） | 安装**允许**（否则违背 D8 全开放），但 CI 断言「锁文件未变更」**失败**（红） | 安装成功；`git diff --exit-code PLUGIN-LOCK.json` 返回非 0 |

**共 5 条：正例 2、负例 3。**

---

### 2.3 前提③：依赖与权限声明

#### 2.3.1 Manifest 字段设计

`[D]` **不改上游 manifest 格式**（避免破坏 E12/E14/E16 的头部 JSON 解析），而是**新增一个旁置的治理 manifest**：`<pluginFile>.manifest.json`，与插件包一同分发与签名。

```json
{
  "schema": "toonflow.plugin-manifest.v1",
  "id": "com.example.mytool",
  "name": "myTool",
  "type": "tool",
  "version": "1.4.2",
  "publisher": { "name": "Example", "keyId": "pub_2026a1b2c3", "contact": "dev@example.com" },

  "dependencies": {
    "runtime": [
      { "name": "zod", "version": "^4.6.2", "source": "npm", "integrity": "sha512-..." },
      { "name": "@example/sdk", "version": "2.1.0", "source": "npm", "integrity": "sha512-..." }
    ],
    "optional": [
      { "name": "sharp", "version": "0.33.0", "source": "npm", "integrity": "sha512-..." }
    ]
  },

  "permissions": {
    "filesystem": {
      "read":  ["workspace/**", "$SKILL_DIR/**"],
      "write": ["workspace/cache/**"],
      "deny":  ["workspace/.env", "**/.env", "$HOME/**", "$CONF/**"]
    },
    "network": {
      "outbound": ["api.example.com"],
      "deny":    ["*.internal.corp", "metadata.google.internal"]
    },
    "process": {
      "spawn": false,
      "allowCommands": []
    },
    "env": {
      "allow": ["EXAMPLE_API_KEY"],
      "deny":  ["*"]
    },
    "tools": {
      "allow": ["generateImage", "generateVideo"],
      "deny":  []
    },
    "platform": {
      "clipboard": false,
      "shell": false,
      "fs": false
    }
  },

  "limits": {
    "maxBytes": 1048576,
    "timeoutMs": 30000,
    "memoryMb": 256
  }
}
```

**`deny` 优先于 `allow`**（deny-wins 语义），避免宽 allow 覆盖窄 deny。

#### 2.3.2 依赖来源可信度分级

`[D]` **五级**，每一级有明确的准入条件：

| 级别 | 来源 | 准入条件 | 默认开放？ |
|---|---|---|---|
| **D0 官方内建** | 平台自带 / 上游 `packages/*` 已 vendored | 已随基线评审 | ✅ |
| **D1 官方 npm 且带 integrity** | `registry.npmjs.org` + `integrity: sha512-...` | integrity 与 registry 元数据一致；无 lifecycle 安装脚本 | ✅（需审计） |
| **D2 任意 npm registry** | 私有/镜像 registry + integrity | integrity 必填；registry 在 allowlist；**禁 lifecycle 脚本** | ⚠️ 需二次确认 |
| **D3 任意 URL 直链** | `https://.../pkg.tgz` + sha256 | sha256 必须与声明一致；域名在 allowlist | ⚠️ 需二次确认 |
| **D4 git / 本地路径** | `git+https://...`、`file:../x` | **默认禁止**；仅 L1 已注册开发者可用，且必须固定到 commit SHA（禁止 branch/tag 浮动） | ❌ 默认 |

**依赖安装脚本（lifecycle）处理**：
- `[U]` 上游**完全不解析依赖**，因此当前无安装脚本面。
- `[D]` 本项目引入依赖解析后，**必须禁掉 `preinstall`/`install`/`postinstall`**（npm `--ignore-scripts` 语义），因为依赖安装脚本是经典的供应链投毒面（对应 §6 风险 R3）。
- 若确需构建脚本 → 走「离线构建 + 产出物签名」流程，不在安装期执行。

**依赖解析的落点约束**：
`[U]` E14 L16–L22 显示，工具插件用 `Bun.plugin` 虚拟模块注入 `toonflow:tool-zod` / `toonflow:tool-i18n`，注释明写「虚拟模块不依赖安装目录中的 node_modules」。**这说明上游已经在避免插件自带 `node_modules` 污染宿主依赖树**。
`[D]` 因此规定：插件依赖**不安装进宿主 `node_modules`**，而是安装到 `<conf>/plugins/<type>/<name>/<version>/node_modules/`，并在加载时用 `createRequire` 绑定到该目录解析（与 E12 L18 已有的 `createRequire(import.meta.url)` 同一模式）。

#### 2.3.3 权限声明的粒度与最小权限默认

`[D]` **六类权限，粒度定义**：

| 权限类 | 粒度 | 判定手段 |
|---|---|---|
| **文件读** | glob 路径模式，相对「工作区根」或「插件自身目录」 | 运行时路径规范化后匹配 |
| **文件写** | 同上 | 同上 |
| **网络出站** | 域名（精确 / `*.suffix` 通配） | 拦截 `fetch` / `http` 的 URL host |
| **进程执行** | `spawn: false` 或 `allowCommands: ["git","ffmpeg"]` 白名单 | 拦截 `child_process` / `Bun.spawn` |
| **环境变量** | 变量名 allow/deny 列表 | 构造子进程 env 时过滤 |
| **平台 API** | 剪贴板 / shell / fs / 注册表等布尔开关 | 能力注入层不提供即不可用 |
| **工具调用** | 工具名 allow 列表 | 工具注册与调用处拦截 |

**最小权限默认（deny-by-default）**：
- **未声明 = 未授权**。manifest 缺 `permissions` 段 → 权限集为空集（除工作区内只读 `SKILL.md` 这类基础读取）。
- **agent 类插件**：默认权限集 = 空 + 必须逐项申请，**不允许** `process.spawn` 与 `env.allow` 非空（agent 是权限最高的形态）。
- **tool 类插件**：默认 `tools.allow = []`（不自动获得宿主工具）。
- **provider 类插件**：默认 `network.outbound = []`；`process.spawn = false`；`platform.shell = false`。

**申请流程**：
```
插件开发者提交 manifest（声明权限）
  → 平台校验 manifest schema（zod strictObject）
  → 权限差异分析：新装=全量申请；升级=对比锁文件中的旧权限快照，报「新增/扩大」项
  → 人工审批（人工审批 = 与上游 E11/E23 的确认同源，但**落成可审计记录**）
  → 审批通过 → 写入锁文件 permissions 快照 + 签名信封覆盖 manifest
  → 安装时按锁文件中的快照强制
```

**升级时权限扩大必须重新审批**（防止「先申请小权限过审，再在升级版本里扩大」）。

#### 2.3.4 运行时强制点（在哪一层拦截）

`[D]` **五个强制点**，覆盖 `[U]` 已识别的全部执行面：

| # | 强制点 | 拦截什么 | 对应上游位置 | 插入方式 |
|---|---|---|---|---|
| **E1 安装期** | 签名/来源/哈希/锁文件/依赖解析/权限校验 | 不可信包在落盘前被拒 | E12 `installRemotePlugin` 分派前、E13 `addMediaProvider` | 安装器入口增加治理闸门 |
| **E2 加载期** | 权限 manifest 解析 + 权限集求交（manifest ∩ 锁文件 ∩ 平台上限） | 插件自报权限大于锁文件授权 → 拒绝加载 | E14 `loadToolModule`、E15 `loadNodeServerTool`、E16 `readExt` | 加载前求交 |
| **E3 执行期·工具** | 工具调用门禁 | 插件注册的工具超出 `tools.allow` → 不注册 / 调用时 403 | E14 L96–L110 的 `createTools` 包装 | 注册时裁剪 + 调用时复核 |
| **E4 执行期·能力** | 文件/网络/进程/环境变量/平台 API 注入层 | 插件拿不到未授权能力 | E13 L650–L653 的 VM context（已有白名单机制可扩展）、E13 L676–L696 的 `this.tool.*` | **扩 VM context 白名单 + 替换 fetch/spawn 实现** |
| **E5 执行期·画布节点** | `nodeTools` 调用门禁 | 节点函数调用的权限（插件新增节点须声明） | E20 L113 `nodeTools`、E20 L15–L20 `isNodeToolAllowed`（**现仅覆盖 3 个内置媒体工具**） | 扩展 `nodeToolPermissionsSchema` 覆盖插件工具 |

**E4 的具体做法**（改上游最小面）：
- `[U]` E13 L650–L653 已有 `createContext({...白名单}, {codeGeneration:{strings:false,wasm:false}})` —— **这是本项目扩展权限面的天然插入点**：把 `fetch` 从「真实 fetch」改为「带域名过滤的 fetch」；不注入 `process`（现状已如此）；`terminal` 的判定（E13 L690–L696）从「已安装 + 源码一致」扩展为「已安装 + 源码一致 + **锁文件允许 spawn + 命令在 allowCommands 内**」。
- `[U]` E13 L194 的 `env: { ...process.env, ...input.data.env }` → 改为按 `env.allow` 过滤后再合并，**不透传宿主全量环境变量**。
- `[U]` E13 L676–L680 的 `this.tool.fetch` → 注入域名过滤包装；`media`/`image`/`ffmpeg`（L681–L689）→ 注入路径过滤包装。

**E5 的具体做法**：扩展 `nodeToolPermissionsSchema`（E20 L5–L12），新增插件节点工具的 allow 列表；`isNodeToolAllowed`（E20 L15–L20）改为对**所有**工具名生效，而非仅 3 个内置媒体工具。

**关键诚实说明**：`[U]` E14 L97 的上游注释「工具是可信的服务端代码，不是沙箱」是**对现状的准确描述**。tool / node / ext 三类在宿主进程内 `import()` 执行（E14 L98、E15 L125），**没有进程级隔离**。因此：
- 权限强制在 tool / node / ext 上**只能做到「能力注入裁剪」**（不给它就不给），**做不到「恶意代码检测」**——它仍可访问宿主进程的内存、可用 `require` 解析到的模块、能读写未声明路径（除非我们替换 `fs`）。
- 若需要真正的强隔离 → 需**进程级沙箱**（独立子进程 + 能力 RPC），这是 P5-07 的可选加固项，**超出四项前提的最低要求**。
- 因此**前提①（签名与来源）在本方案中是主防线**：既然运行时隔离不彻底，就必须在「谁可以安装」上收紧。

#### 2.3.5 测试用例（前提③）

| 编号 | 前置 | 步骤 | 预期结果 | 判定方式 |
|---|---|---|---|---|
| **T3-PERM-01**（正例） | manifest 声明 `network.outbound: ["api.example.com"]`；锁文件快照一致 | 插件调用 `fetch("https://api.example.com/v1")` | **成功**；审计记录出站域名 | 调用返回 200；审计日志含该域名 |
| **T3-PERM-02**（正例） | manifest 声明 `filesystem.read: ["workspace/**"]`；插件读 `workspace/a.txt` | 插件读该文件 | **成功** | 读取内容正确 |
| **T3-PERM-03**（负例·越权网络） | manifest 只允许 `api.example.com`；插件调 `fetch("https://exfil.evil.com/x")` | 执行 | **被拒**，403 `PLUGIN_PERMISSION_DENIED`；请求**未发出** | 调用抛权限错误；网络层无对 exfil.evil.com 的请求 |
| **T3-PERM-04**（负例·越权文件读） | manifest 只允许读 `workspace/**`；插件读 `$HOME/.ssh/id_rsa` 或 `workspace/.env`（命中 deny） | 执行 | **被拒**，403 `PLUGIN_PERMISSION_DENIED`（deny-wins） | 读取抛权限错误；文件未被读取 |
| **T3-PERM-05**（负例·缺依赖） | manifest 声明 `dependencies.runtime: [{name:"nonexistent-pkg", version:"1.0.0", source:"npm", integrity:"sha512-xxx"}]` | 安装 | **被拒绝**，错误 `PLUGIN_DEPENDENCY_UNRESOLVED`；不落盘 | 安装失败；错误码精确匹配 |
| **T3-PERM-06**（负例·危险依赖脚本） | 构造一个带 `postinstall` 脚本的本地依赖包（npm 语义），integrity 匹配 | 安装 | **被拒绝或跳过脚本**：错误 `PLUGIN_DEPENDENCY_SCRIPT_FORBIDDEN`；依赖脚本**未执行**（用一个会写标记文件的脚本验证） | 安装失败或标记文件不存在；错误码/无副作用二者至少一者可验 |
| **T3-PERM-07**（负例·未声明即越权） | manifest **完全省略** `permissions` 段 | 插件尝试 `fetch("https://any.example.com")` 与读工作区外文件 | **全部被拒**（deny-by-default） | 两个调用均抛权限错误 |
| **T3-PERM-08**（负例·锁外扩权） | 锁文件快照 `tools.allow: ["generateImage"]`；插件 manifest 声明 `tools.allow: ["generateImage","generateVideo","deleteFiles"]` | 加载该插件 | **被拒绝加载**（或权限集求交为 `["generateImage"]`，`generateVideo`/`deleteFiles` 调用被拒） | 加载被拒或扩展工具调用被拒；错误码为权限类 |

**共 8 条：正例 2、负例 6。**

---

### 2.4 前提④：离线镜像与一键回滚

#### 2.4.1 镜像目录结构

`[D]` 镜像根：`<repo>/docs/legal/plugin-mirror/` 或运行时 `<conf>/plugin-mirror/`。**两种形态内容一致**。

```
plugin-mirror/
├── index.json                          # 镜像索引（平台根签名）
├── trust-policy.json                   # 信任策略（平台根签名）
├── keys/
│   ├── pub_official.pub                # 平台直签的发布者公钥
│   └── pub_2026a1b2c3.pub              # 已注册开发者公钥
├── plugins/
│   ├── tool/
│   │   └── myTool/
│   │       └── 1.4.2/
│   │           ├── myTool.tool.js              # 插件原始字节
│   │           ├── myTool.tool.js.manifest.json# 治理 manifest
│   │           ├── myTool.tool.js.signature.json # 签名信封
│   │           └── myTool.tool.js.sha256       # 哈希文件（便于人工核对）
│   ├── node/
│   │   └── videoNode/
│   │       └── 0.9.0-rc.1/
│   │           ├── videoNode.umd.js
│   │           ├── videoNode.umd.js.manifest.json
│   │           └── videoNode.umd.js.signature.json
│   └── skill/
│       └── mySkill/
│           └── 1.0.0/
│               ├── skill.zip
│               ├── skill.zip.manifest.json
│               └── skill.zip.signature.json
├── snapshots/
│   └── 2026-12-03T10-00-00Z/          # 已知良好态快照（见 §2.4.5）
│       ├── snapshot.json               # 快照清单（含全部文件哈希）
│       ├── nodes/  tools/  ext/  skills/  providers/
│       └── plugin-lock.json
└── MIRROR.md                           # 人类可读说明 + 复现命令
```

#### 2.4.2 镜像的完整性校验

`[D]` **四层校验，离线全可完成**：

| 层 | 校验内容 | 失败行为 |
|---|---|---|
| L1 索引层 | `index.json` 由平台根签名；内含每个镜像条目的 `sha256` + `version` + `keyId` | 索引验签失败 → **整个镜像不可用**（fail-closed） |
| L2 条目层 | 每个插件文件字节的 sha256 == 索引记录 | 不符 → 该条目不可用，**不安装** |
| L3 信封层 | 每个条目的 `.signature.json` 用索引声明的 keyId 对应公钥验签；公钥在 `keys/` 且被信任策略认可 | 失败 → 该条目不可用 |
| L4 策略层 | `trust-policy.json` 用平台根验签；`keys/` 中的公钥必须在策略的 allowed 集合内 | 失败 → **整个镜像不可用** |

**镜像构建规则**：
- 镜像**只能由「从网络下载且签名验证通过」的插件构成**——即镜像不引入新的信任来源，只是把已验证的字节**固化到本地**。
- 镜像构建时**重新计算** sha256 并与签名信封比对，两者不一致 → **构建失败**（这正是 T4-MIR-04 的检测对象）。
- 镜像条目一旦写入，**内容不可变**（CI 断言：已存在的路径若内容变化 → 失败）。

#### 2.4.3 离线安装流程

`[D]` **离线安装与在线安装走同一套闸门**，仅「取件源」不同：

```
plugin install --offline myTool@1.4.2
  ① 读 <conf>/plugin-mirror/index.json → 验平台根签名（L1）→ 失败则终止
  ② 读 <conf>/plugin-mirror/trust-policy.json → 验根签名（L4）→ 失败则终止
  ③ 定位 plugins/tool/myTool/1.4.2/ → 读 sha256 → 与 index 比对（L2）→ 不符则终止
  ④ 读 .signature.json → 用 keys/ 中对应公钥验签（L3）→ 失败则终止
  ⑤ 按 §2.3 的依赖解析 + 权限校验（依赖也必须在镜像里有，否则离线安装失败并提示「缺依赖 X，联网补齐」）
  ⑥ 版本锁校验：与 plugin-lock.json 一致 → 通过
  ⑦ 落盘（复用上游 installTool/installNode/... 的原子写与目录切换逻辑）
  ⑧ 写审计日志：source=offline-mirror, mirrorPath=..., sha256=...
```

**离线时的行为边界（必须诚实声明）**：
- 离线**不能**做「市场搜索」与「拉取新版本」——只能安装镜像中**已存在**的精确版本。
- 离线**不能**补装缺失依赖（除非依赖也在镜像里）→ 明确报错 `PLUGIN_OFFLINE_DEPENDENCY_MISSING`，提示「需联网补齐依赖 X 后重试」。
- 离线**可以**做回滚（见 §2.4.5）——这是离线镜像最重要的价值。

#### 2.4.4 回滚语义

`[D]` **三种回滚语义，明确区分**：

| 语义 | 定义 | 触发 | 实现 |
|---|---|---|---|
| **R1 版本回退** | 把某个插件回退到指定旧版本 | 用户显式指定 | 从离线镜像安装旧版本（必须镜像中存在 + 签名有效 + 权限不扩大）。**这是唯一允许的降级路径**——绕开了上游 `force` 的无审计降级（G13） |
| **R2 一键还原到已知良好态** | 整个插件集 + 工作区一并回到某个快照点 | 疑似投毒 / 批量故障 | 从 `snapshots/<ts>/` 还原（见 §2.4.5） |
| **R3 安装失败自动回退** | 单次安装失败时自动恢复旧版 | 安装过程异常 | **上游已部分具备**（仅 skill 有：E12 L449–L461）。**需扩展到 node/tool/ext/provider**——当前这几个类型是直接覆盖写，无备份 |

**R3 的扩展设计（补 G10）**：
- 落盘前：把目标文件复制到 `<conf>/.pluginBackup/<type>/<name>/<timestamp>.<ext>`。
- 写入用**临时文件 + 原子 rename**（对齐 E12 L449–L452 的 skill 模式）。
- 写入后校验（sha256 比对 + 可选冒烟加载）→ 失败则从备份恢复。
- 安装成功后备份保留 N 个版本（供 R1 使用）。

#### 2.4.5 失败回滚的原子性

`[D]` **原子性要求**：

| 场景 | 原子性保证 | 依据 |
|---|---|---|
| **单文件安装**（node/tool/ext/provider） | 写临时文件 → fsync → 原子 rename 覆盖目标。**任一步失败，目标文件保持旧内容不变** | 复用 E12 L446/L451–L452 的 `writeFile(..., {flag:"wx"})` + `rename` 模式 |
| **目录型安装**（skill） | 已具备：暂存 → rename 旧目录到 backup → rename 新目录就位 → 失败则 rename 回来 | `[U]` E12 L438–L462 |
| **多插件批量操作** | **全有或全无**：先全部在暂存区准备并逐个校验（签名/哈希/锁/权限/依赖），**全部通过后**才进入落盘阶段；落盘阶段逐个原子替换，任一失败 → 已替换的按 R3 备份回滚，未替换的不动 | 新增 |
| **R2 快照还原** | 快照还原同样走「暂存 → 校验 → 原子切换」；还原**不是**部分覆盖：先计算差异集，整体替换后一次性提交；任一文件校验失败 → **整个还原放弃**，保持当前态 | 新增 |
| **工作区与插件态一并还原** | 快照必须**同时**包含插件目录与工作区相关文件。若只含插件态，R2 的语义就是「插件态还原」而非「工作区一并还原」，必须在 UI/CLI 明示 | 快照范围需在 §5 任务中明确 |

**回滚失败的处理**：若回滚本身失败（磁盘满、权限变更），**不吞掉错误**——保留 backup 路径并抛错（对齐 E12 L457–L459 的 `AggregateError` 模式），在 UI 上以「需要人工恢复」呈现。

#### 2.4.6 测试用例（前提④）

| 编号 | 前置 | 步骤 | 预期结果 | 判定方式 |
|---|---|---|---|---|
| **T4-MIR-01**（正例） | 镜像完整（含 `index.json` + 策略 + keys + 插件条目）；**断网** | 执行 `plugin install --offline myTool@1.4.2` | 安装**成功**；日志 `source=offline-mirror`；落盘 sha256 == 镜像 sha256 | 安装返回 success；断网下成功；哈希相等 |
| **T4-MIR-02**（正例） | 镜像 + 快照 `snapshots/S1`；当前插件被改成恶意版本 | 执行一键还原到 S1 | 插件集与工作区恢复到 S1 状态；恶意版本消失；哈希 == S1 清单 | 还原后逐文件哈希与 `snapshot.json` 相等 |
| **T4-MIR-03**（负例·镜像污染） | 镜像中 `myTool.tool.js` 的字节被改 1 字节（索引未改） | 执行离线安装 | **被拒绝**：先在 L2 哈希比对失败，报 `PLUGIN_ARTIFACT_MISMATCH`；不落盘 | 安装失败；错误码精确匹配；目标文件未被写入 |
| **T4-MIR-04**（负例·索引被篡改） | `index.json` 被改（把某条目的 sha256 改成攻击者的值），平台根签名失效 | 执行离线安装 | **整个镜像不可用**：报 `PLUGIN_POLICY_INVALID` / `PLUGIN_MIRROR_INDEX_INVALID`；不安装任何插件 | 安装失败；错误码精确匹配 |
| **T4-MIR-05**（负例·离线失败） | 断网；请求安装镜像中**不存在**的版本 `myTool@9.9.9` | 执行离线安装 | **失败**：报「镜像中不存在该版本」；不尝试联网回退（离线模式硬失败）；不落盘 | 安装失败；错误信息含版本不存在；无网络请求 |
| **T4-MIR-06**（负例·回滚失败原子性） | 安装 `myTool@2.0.0`（签名有效）但落盘阶段人为注入写失败（如占用目标路径为目录） | 执行安装 | 旧版 `1.4.2` **保持不变**（原子性）；安装失败；备份目录存在可供人工恢复 | 安装失败；旧文件 sha256 未变；备份文件存在 |
| **T4-MIR-07**（负例·签名信封缺失） | 镜像中某条目只有 `.js` 无 `.signature.json` | 离线安装该条目 | **被拒绝**：L3 层失败，报 `PLUGIN_UNSIGNED` | 安装失败；错误码精确匹配 |

**共 7 条：正例 2、负例 5。**

---

## 3. 开放范围判定（按 §3.1 判定方式）

### 3.1 逐项核对

`[A]` §3.1 判定方式：「`docs/legal/PLUGIN-OPEN-PREREQ.md` 四项均有可测方案 + 测试用例」。

| 前提 | 本文档中的可测方案 | 测试用例条数 | 正/负例 | 方案是否**已实现** |
|---|---|---|---|---|
| ① 签名与来源校验 | §2.1（选型对比 + 信任根 + 来源分级 + 信封格式 + 轮换吊销 + fail-closed） | 6 | 2 / 4 | ❌ **未实现** |
| ② 版本锁 | §2.2（锁文件格式 + SemVer 约束 + 冲突行为 + 上游漂移防护） | 5 | 2 / 3 | ❌ **未实现** |
| ③ 依赖与权限声明 | §2.3（manifest + 依赖分级 + 权限粒度 + 5 个运行时强制点） | 8 | 2 / 6 | ❌ **未实现** |
| ④ 离线镜像与一键回滚 | §2.4（镜像结构 + 四层校验 + 离线流程 + 三种回滚语义 + 原子性） | 7 | 2 / 5 | ❌ **未实现** |
| **合计** | — | **26** | **8 / 18** | — |

### 3.2 当前结论

> ## 当前开放范围结论：**收窄为「面向已注册开发者开放」**
>
> **理由**：按 §3.1 判定方式，四项前提的**方案**已全部给出且每项均有可测用例（26 条，正例 8 / 负例 18，含每项 ≥2 正例 + ≥1 负例，负例均为「应被拒绝」场景）；但四项前提的**实现全部缺失**，上游基线提交**不含任何一项**（见 §1.4 的 G1–G13）。
>
> 方案 ≠ 已落地。判定依据「四项均有可测方案 + 测试用例」若按「方案文档」口径解读为**齐备**，但 D8 的实质是**开放能力**：在四项前提落地前，插件市场**不能**按「全开放」执行。
>
> 因此：**D8 的「全开放」当前不可执行。开放范围收窄为「面向已注册开发者开放」。**

**「面向已注册开发者开放」在本方案中的具体含义**（可执行、可验收）：

| 维度 | 全开放（目标态） | 面向已注册开发者（当前态） |
|---|---|---|
| 发布者范围 | 任何人 | 仅在 registry 注册并提交公钥的开发者 |
| 来源范围 | 任意 | 已注册开发者的自有域 + 官方域 |
| 签名要求 | 必须（策略强制） | 必须（注册即意味着愿意用注册私钥签名） |
| 依赖与权限 | 声明即受控 | 声明即受控（同一套闸门） |
| 离线镜像 | 必须具备 | 必须具备（无镜像则无法在离线环境工作） |
| 未注册来源 | 允许但需人工审核 | **禁止**（fail-closed） |

**当前实际可运行的最小闭环**（在四项前提实现前）：
- 仅允许 **L0 官方** 与 **L1 已注册开发者** 的插件进入 `<conf>/` 插件目录；
- 安装前必须完成：① 签名验签通过 ② sha256 匹配 ③ 版本符合锁文件 ④ 权限集在锁文件授权内 ⑤ 依赖可解析（否则拒绝）；
- 任一项不满足 → **拒绝安装**（fail-closed），不做「警告后放行」。

**必须随交付说明标注的降级声明**（`[A]` §3.1 要求）：
> **插件市场开放范围降级说明**：因「签名与来源校验 / 版本锁 / 依赖与权限声明 / 离线镜像与一键回滚」四项前提尚未实现，插件市场当前**不开放给任意来源**，仅面向**已注册开发者**开放（官方源 + 已注册开发者源）。四项前提的实现任务见 P5-07；四项前提全部落地并通过 §2 的 26 条用例后，方可恢复 D8 的「全开放」。

### 3.3 与 K5 风险登记的对应

`[A]` §7 K5：「插件开放引入供应链风险 | P0 | 四项前提缺一 | 开放范围收窄为已注册开发者 | Agent/插件安全 owner」。

- **当前状态**：四项前提**缺四**（全部未实现）→ K5 触发信号成立 → 降级动作生效。
- **登记位置**：见 §6 风险表 R5（本文档为 P0-04 的风险登记载体；`[A]` §7 主表由 Lead 统一维护，本表可作为 §18 风险表的输入）。
- **解除条件**：四项前提全部实现 + 26 条用例全绿 + 至少一次真实攻击注入演练通过。

---

## 4. 与上游合并/升级的约束（D1 共存）

`[A]` D1：按 release tag 评审合并、保留 upstream remote、不自动 rebase。

### 4.1 上游升级后，什么会失效

`[U]` 插件机制的关键改动点集中在以下文件（行号引自基线提交）：

| 上游文件 | 机制点 | 上游变更会失效的前提部分 |
|---|---|---|
| `apps/server/src/utils/plugins/install.ts` | `installRemotePlugin` 签名（E12 L474）、文件名模式表（L482）、`requireNewerVersion`（L49–L54）、`parsePluginVersion`（L41–L47）、下载器 `download`（L87–L127）、各类型安装函数 | **前提②**（版本语义）、**前提④**（离线取件要与 `download` 并列）、**前提①**（哈希要在 `decodeText` 前算） |
| `apps/server/src/lib/pluginMarket.ts` | `searchPluginMarketSchema`（E10 L6–L11）、`pluginDetails` 的 `installable`（L18）、`installMarketPlugin` 的复核字段集（L89–L93） | **前提①**（来源/签名元数据从哪来）、**前提②**（市场 version 与包内 version 的一致性校验点） |
| `apps/server/src/utils/plugins/tools.ts` | `loadToolModule` 的 `import()`（E14 L96–L110）、「不是沙箱」注释（L97） | **前提③**（运行时强制点 E2/E3 的插入位置） |
| `apps/server/src/utils/media/provider.ts` | VM context 白名单（E13 L650–L653）、`this.tool.fetch`（L676–L680）、`terminal` 判定（L690–L696）、`runTerminal` 的 env 合并（L194） | **前提③**（运行时强制点 E4 的插入位置） |
| `packages/tools/canvas/src/runtime.ts` | `nodeToolPermissionsSchema`（E20 L5–L12）、`isNodeToolAllowed`（L15–L20） | **前提③**（强制点 E5） |
| `packages/pluginServer/readme.md` | 服务监听 `0.0.0.0`（E2 L74）、凭据化访问地址（L83）、限额（L68） | **前提③**（网络出站与平台 API 权限面的相关部分） |

### 4.2 机制指纹（mechanism fingerprint）

`[D]` 锁文件记录上游机制指纹（§2.2.5）。上游 merge 后由 CI 计算指纹并与锁文件比对：

| 指纹项 | 提取方式 | 变化含义 |
|---|---|---|
| `installApiSignature` | 从 `installRemotePlugin` 的函数签名文本提取 | 安装 API 变了 → 前提④的取件点可能要改 |
| `versionSemverPattern` | 从 `parsePluginVersion` 的正则文本提取 | 版本语义变了 → **前提②必须复核** |
| `fileNamePatterns` | 从 `installRemotePlugin` 的 `patterns` 表提取 | 文件名规范变了 → 镜像目录结构与索引要对齐 |
| `typeEnums` | 从 `searchPluginMarketSchema` 的 `type` 枚举提取 | 新增插件类型 → **前提③的 manifest schema 与权限模型要扩展** |
| `agentInstallableRule` | 从 `pluginDetails` 的 `installable` 表达式提取 | agent 闸门变了 → §1.9 的设计前提要重评 |

**指纹变化 → 强制走评审**：在 `docs/upstream/MERGE-CHECKLIST.md` 中新增「插件机制指纹」检查项，变化即要求重跑 §2 的 26 条用例并更新本文档。

### 4.3 不可自动 rebase 的插件机制原因

`[A]` D1 规定不自动 rebase。本项目在插件机制上的**具体不可自动合并清单**：

| 文件 | 不可自动合并的原因 |
|---|---|
| `apps/server/src/utils/plugins/install.ts` | 我们要插入治理闸门（签名/哈希/锁文件/依赖/权限），改动集中在 `installRemotePlugin` 与 `download` 之间；上游会频繁改这一段 |
| `apps/server/src/utils/media/provider.ts` | 我们要改 VM context 与 `this.tool.fetch`/`terminal`/`runTerminal`；上游会频繁改 provider 能力面 |
| `apps/server/src/utils/plugins/tools.ts` | 我们要在 `loadToolModule` 前后加权限求交；上游会改工具加载方式 |
| `packages/tools/canvas/src/runtime.ts` | 我们要扩展 `nodeToolPermissionsSchema`；上游会改画布工具面 |
| `apps/server/src/lib/pluginMarket.ts` | 我们要加来源/签名元数据；上游会改市场协议 |

**冲突处理约定** `[D]`：
1. 上述五个文件的**治理改动集中在函数头部/尾部插入点**，尽量不改动上游函数的内部逻辑行。
2. 上游变更若触及插入点 → 手工合并，并在合并记录中标注「治理闸门已重新挂载」。
3. **插件机制的治理层尽量独立成模块**（如 `platform/` 侧的 `plugin_governance/`），把上游文件里的改动压到**最小调用点**（1–3 行），降低 rebase 冲突面。这与「插件治理实现归属 P5-07」一致。

---

## 5. 后续实施清单（可派工子任务）

> **本任务只出方案，不出实现代码。** 以下子任务是 P5-07 的分解建议，负责人均为 Agent/插件安全 owner，除非另有标注。

| 子任务 ID | 任务 | 依赖 | 交付物 | 验收判据 |
|---|---|---|---|---|
| **P5-07-a** | **签名与信任根基础设施**：Ed25519 签验库、根公钥内置、trust-policy 签发/验签、keyId 注册与吊销流程 | — | `plugin_governance/sign/` + 策略文件模板 | T1-SIG-01/02/05/06 全绿；根公钥不可被插件流程替换；吊销即时生效 |
| **P5-07-b** | **签名信封与产物哈希**：信封格式、canonical payload、下载后/解码前计算 sha256、与 `installRemotePlugin` 接线 | P5-07-a | 信封 schema + 接线补丁 | T1-SIG-03 全绿；篡改 1 字节必被拒且不落盘 |
| **P5-07-c** | **来源策略与 host allowlist**：把 allowedHosts 写进信任策略并在下载前校验；拒绝非 https（离线 `file:` 除外） | P5-07-a, P5-07-b | 策略字段 + 校验点 | T1-SIG-04 全绿；**网络层无对 evil 域的请求**（用抓包/代理断言） |
| **P5-07-d** | **版本锁文件**：锁文件 schema、生成/同步命令、冲突判定（版本 + sha256）、CI 断言 | — | `plugin-lock.json` schema + CLI + CI 步骤 | T2-LOCK-01~05 全绿；CI 在锁外插件安装时红 |
| **P5-07-e** | **依赖声明与解析**：manifest 的 dependencies 段、来源分级 D0–D4、integrity 校验、**禁 lifecycle 脚本**、依赖装到插件私有目录不污染宿主 `node_modules` | P5-07-b | 依赖解析器 + 私有 node_modules 装载 | T3-PERM-05/06 全绿；依赖脚本**未执行**（标记文件验证） |
| **P5-07-f** | **权限声明与加载期求交**：manifest permissions 段、锁文件权限快照、加载期 `manifest ∩ lock ∩ platform-cap` 求交、升级扩权需重审 | P5-07-d, P5-07-e | 权限 schema + 求交层 | T3-PERM-08 全绿；升级扩权被拦 |
| **P5-07-g** | **运行时强制点 E4（能力注入裁剪）**：VM context 白名单扩展、域名过滤 fetch、路径过滤 fs/media/ffmpeg、`terminal` 判定加锁文件授权、`runTerminal` 的 env 按 allow 过滤（不透传宿主全量 env） | P5-07-f | `provider.ts` 的治理接线 | T3-PERM-01/02/03/04/07 全绿；**`process.env` 不再全量透传给子进程** |
| **P5-07-h** | **运行时强制点 E3/E5（工具与画布门禁）**：`createTools` 注册裁剪 + 调用复核；扩展 `nodeToolPermissionsSchema` 覆盖插件工具 | P5-07-f | `tools.ts` / `canvas/runtime.ts` 治理接线 | 插件注册未授权工具被拒；画布 `nodeTools` 调插件节点受控 |
| **P5-07-i** | **离线镜像构建与四层校验**：镜像目录结构、index 签发、L1–L4 校验、离线安装流程 | P5-07-b, P5-07-c | 镜像构建工具 + 离线安装命令 | T4-MIR-01/03/04/07 全绿；**断网下安装成功** |
| **P5-07-j** | **回滚能力 R1/R2/R3**：安装前备份 + 原子替换（补 G10）、版本回退走镜像、快照机制与一键还原、批量全有或全无 | P5-07-i | 回滚 CLI + 快照管理器 | T4-MIR-02/05/06 全绿；安装失败后旧版**逐字节未变** |
| **P5-07-k** | **审计与降级开关**：`PLUGIN_OPEN_SCOPE=registered|all` 开关、审计日志（keyId/sha256/permissions/source）、发布范围判定闸 | 全部 | 配置项 + 审计表 + 闸门 | 开关切 `all` 时若四项前提未全绿则**拒绝启动**并给出缺失项 |
| **P5-07-l** | **注入演练**：供应链投毒、越权工具调用、离线镜像污染、版本锁绕过四类攻击各做一次真实演练 | 全部 | 演练报告 | 四类攻击**全部被拒**且有审计记录；报告归档到 `docs/legal/` |

**依赖顺序（拓扑）**：
```
P5-07-a ─┬─→ P5-07-b ─┬─→ P5-07-c ─┐
          │            ├─→ P5-07-e ─┤
P5-07-d ─┴─→ P5-07-f ─┴─→ P5-07-g ─┤
                       ├─→ P5-07-h │
                       └─→ P5-07-i ─┴─→ P5-07-j
                                        └─→ P5-07-k → P5-07-l
```

**关键路径**：`a → b → e → f → g`（签名 → 哈希 → 依赖 → 权限 → 运行时强制）是最长依赖链，应最先排期。

**验收总闸（P5-07 出口判据，对齐 `[A]` §4.6）**：「四项前提均有可测证据；越权/危险依赖/离线失败被拒并可回滚」。
- 映射：§2 的 **26 条用例全绿**即为「四项前提均有可测证据」；
- 「越权」= T3-PERM-03/04/07/08；「危险依赖」= T3-PERM-05/06；「离线失败」= T4-MIR-03/04/05/07；「可回滚」= T4-MIR-02/06。

---

## 6. 风险登记

> 责任角色统一为 Agent/插件安全 owner（对齐 `[A]` §7 K5）。级别：P0 = 阻断上线。

| # | 风险 | 级别 | 触发信号 | 检测手段 | 缓解 | 回退动作 |
|---|---|---|---|---|---|---|
| **R1** | **供应链投毒**：市场记录被篡改或发布者账号被盗，恶意插件被安装 | **P0** | ① 插件 sha256 与市场记录不符 ② 签名 keyId 不在信任策略 ③ 同一版本号出现多个不同 sha256 | ① 签名验签 + 哈希比对（§2.1）② 信任策略 allowlist ③ 审计日志的 keyId/sha256 变更告警 | 全流程 fail-closed（§2.1.6）；撤销 keyId；镜像条目不可变 | ① 立即吊销 keyId 并重签策略 ② 一键还原到最近已知良好快照（R2）③ 该插件标记「已污染」并列入人工复核 |
| **R2** | **私有仓库/凭据泄露**：插件依赖指向私有 registry/git，或插件读取宿主凭据后外传 | **P0** | ① 依赖声明出现私有域/含凭据的 URL ② 插件进程读取 `process.env` 中的敏感键 ③ 出站请求命中 allowlist 外的域名 | ① 依赖来源分级（§2.3.2）② `runTerminal` 的 env 按 allow 过滤（不再透传全量 `process.env`）③ 出站域名过滤 | 默认 `env.allow=[]`；D4（git/本地路径）默认禁止；私有 registry 需显式审批 | ① 吊销该插件 ② 轮换可能泄露的凭据 ③ 快照还原 |
| **R3** | **恶意依赖安装脚本**：`postinstall` 等 lifecycle 脚本在安装期执行 | **P0** | ① 依赖包含 `preinstall`/`install`/`postinstall` ② 安装期出现意外子进程 | ① 依赖解析器**强制 `--ignore-scripts` 语义** ② 安装期子进程监控 | 禁 lifecycle 脚本；依赖装到插件私有目录 | ① 拒绝该插件安装 ② 清理插件私有依赖目录 ③ 若脚本已执行，视为投毒 → 快照还原 + 凭据轮换 |
| **R4** | **插件越权工具调用**：插件注册或调用未授权工具（如删除文件、发起付费调用） | **P0** | ① 插件 `createTools` 返回未在 `tools.allow` 的工具 ② 调用未授权工具 ③ 画布 `nodeTools` 调用插件节点未声明能力 | ① 加载期权限求交（§2.3.4 E2）② 注册裁剪 + 调用复核（E3）③ 画布门禁扩展（E5） | 权限 deny-by-default；工具注册前裁剪；调用时二次复核 | ① 停用该插件（`*.disabled` 标记，机制见 E15 L101、E14 L80）② 快照还原 ③ 审计该插件全部调用 |
| **R5** | **四项前提缺一即开放**（`[A]` K5 本体） | **P0** | 任一前提的实现任务（P5-07-a…k）未通过验收；或 `PLUGIN_OPEN_SCOPE=all` 时前提检查未过 | `PLUGIN_OPEN_SCOPE` 开关在启动时自检四项前提（§5 P5-07-k） | 开关默认 `registered`；`all` 档启动前逐项自检，缺任一即拒绝启动 | **开放范围收窄为「面向已注册开发者开放」**（§3.2），并在交付说明标注降级声明 |
| **R6** | **离线镜像污染**：镜像中的插件字节或索引被篡改 | **P0** | ① 镜像条目 sha256 与索引不符 ② `index.json` 根签名验不过 ③ 已存在的镜像路径内容变更 | 四层校验（§2.4.2 L1–L4）；CI 断言镜像不可变 | 镜像只收「已验签的字节」；构建时重算哈希比对 | ① 判定镜像整体不可用 → 回到官方源重新拉取 ② 重建镜像 ③ 若污染发生在已安装态 → 快照还原 |
| **R7** | **版本锁绕过**：force 降级、锁外安装、锁文件漂移 | **P0** | ① `force=true` 覆盖已装插件 ② 锁文件被改但未评审 ③ 已装文件 sha256 与锁文件不符 | ① 降级只允许走镜像 R1（§2.4.4）② CI 断言锁文件 diff 为空 ③ 每次启动校验已装插件哈希 vs 锁文件 | 上游 `force` 的无审计降级（G13）被治理层拦截；锁文件进版本控制并评审 | ① 拒绝安装（`PLUGIN_LOCK_VERSION_MISMATCH` / `PLUGIN_LOCK_ARTIFACT_MISMATCH`）② 标记污染插件 ③ 快照还原 |
| **R8** | **插件服务面暴露**：`packages/pluginServer` 默认监听 `0.0.0.0`，插件 API 带随机凭据 | **P1** | ① 监听地址为 `0.0.0.0` ② 非预期主机能访问服务地址 ③ 插件页面与插件 API 身份不对称 | 部署检查项：监听地址、凭据轮换周期、访问日志 | 局域网部署显式配置 `TOONFLOW_PLUGIN_SERVER_PORT` / `TOONFLOW_PLUGIN_SERVER_URL`（E2 L76–L79） | 改为 `127.0.0.1` 绑定；关闭插件服务；轮换服务凭据 |
| **R9** | **上游机制漂移**：上游改动插件安装/加载机制，治理层被绕过或失效 | **P1** | 机制指纹变化（§4.2） | CI 比对锁文件中的机制指纹 | 指纹变化即强制评审 + 重跑 26 条用例 | ① 回退到上一个 release tag（D1 禁止自动 rebase → 手工 revert）② 补挂治理闸门 ③ 暂时关闭插件安装入口 |

---

## 7. 复现取证

### 7.1 环境

- PowerShell（Windows）。网络可达 `raw.githubusercontent.com` 与 `api.github.com`。
- 基线提交：`2112d7cd65374d11ce67f64790705618c261f597`
- 仓库：`https://github.com/HBAI-Ltd/Toonflow-app`

### 7.2 取全文（含 3 次重试）

```powershell
$ProgressPreference='SilentlyContinue'
$base='https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597'
$out='C:\AI\Ai_Agent\AI自媒体赛道\_tmp_upstream'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$files=@(
 'packages/pluginServer/package.json',
 'packages/pluginServer/readme.md',
 'packages/pluginServer/src/protocol.ts',
 'packages/pluginServer/src/index.ts',
 'packages/pluginServer/src/client.ts',
 'packages/pluginServer/src/localModelClient.ts',
 'packages/pluginServer/src/localModelInference.ts',
 'packages/pluginServer/src/localModels.ts',
 'packages/pluginServer/src/vue.ts',
 'apps/server/src/lib/pluginMarket.ts',
 'apps/server/src/agent/tools/pluginMarket.ts',
 'apps/server/src/utils/plugins/install.ts',
 'apps/server/src/utils/media/provider.ts',
 'apps/server/src/utils/plugins/tools.ts',
 'apps/server/src/utils/plugins/nodes.ts',
 'apps/server/src/utils/plugins/ext.ts',
 'apps/server/src/utils/plugins/initialize.ts',
 'apps/server/src/utils/plugins/initializeExt.ts',
 'packages/tools/canvas/src/index.ts',
 'packages/tools/canvas/src/runtime.ts',
 'packages/tools/canvas/package.json',
 'packages/tools/canvas/readme.md',
 'apps/web/src/lib/pluginInstallConfirmation.ts',
 'apps/server/src/routes/channel/plugin/getPlugins.ts',
 'packages/tools/pluginDeveloper/plugin.json'
)
foreach($f in $files){
  $dest = Join-Path $out ($f -replace '/','__')
  $ok=$false
  for($i=1;$i -le 3;$i++){
    try{
      $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 40 "$base/$f"
      [System.IO.File]::WriteAllText($dest,$r.Content)
      Write-Output "OK  $f  len=$($r.Content.Length)"
      $ok=$true; break
    }catch{ Write-Output "RETRY$i $f : $($_.Exception.Message)"; Start-Sleep -Seconds 2 }
  }
  if(-not $ok){ Write-Output "FAIL $f" }
}
```

**本次执行结果**：25 个文件**全部成功**（`OK`），无 `FAIL`。

### 7.3 枚举文件树（只解析需要的路径前缀）

```powershell
$ProgressPreference='SilentlyContinue'
$u='https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/trees/2112d7cd65374d11ce67f64790705618c261f597?recursive=1'
try{
  $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 60 -Headers @{'User-Agent'='dsh-agent';'Accept'='application/vnd.github+json'} $u
  $j=$r.Content | ConvertFrom-Json
  Write-Output "truncated=$($j.truncated) total=$($j.tree.Count)"
  $j.tree | Where-Object { $_.path -like 'packages/pluginServer/*' -or $_.path -like 'packages/tools/canvas/*' -or $_.path -like '*plugin*' } |
    ForEach-Object { "$($_.type)`t$($_.size)`t$($_.path)" } | Sort-Object
}catch{ Write-Output "ERR: $($_.Exception.Message)" }
```

**本次执行结果**：`truncated=False total=3249`；已按前缀过滤输出（未整体打印到上下文）。

### 7.4 备用 API 路径（本次未需使用，留作他人复现备用）

若 raw 超时，可用 contents API 返回 base64 并解码：

```powershell
$ProgressPreference='SilentlyContinue'
$path='apps/server/src/utils/plugins/install.ts'
$u="https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/$path`?ref=2112d7cd65374d11ce67f64790705618c261f597"
$j=(Invoke-WebRequest -UseBasicParsing -TimeoutSec 40 -Headers @{'User-Agent'='dsh-agent';'Accept'='application/vnd.github+json'} $u).Content | ConvertFrom-Json
[System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String(($j.content -replace '\s','')))
```

### 7.5 未取得文件的复现尝试（如需补齐）

以下四个文件本次**未取得**（如需补齐，用 §7.2 的脚本替换 `$files` 即可）：

```powershell
$files=@(
 'apps/server/src/utils/teams/install.ts',
 'apps/server/src/utils/workspace/files.ts',
 'apps/server/src/utils/channel/types.ts',
 'packages/tools-scaffold/runtime/index.ts'
)
```

### 7.6 本地实物核对

```powershell
// 本机工作区不存在上游 fork（toonflow/ 未创建），也无本地插件市场实现
Get-ChildItem 'C:\AI\Ai_Agent\AI自媒体赛道' -Filter '*toonflow*' -Recurse -Depth 2 -Force
Get-ChildItem 'C:\AI\Ai_Agent\AI自媒体赛道\platform' -Recurse -File -Include *.py,*.ts,*.js |
  Where-Object { $_.Name -match 'plugin|market' }
```

**本次执行结果**：无 `toonflow` 相关目录命中；`platform/` 下无插件/市场业务实现（仅命中 `.venv` 内的第三方库文件）。故本文档**全部插件机制结论均来自 `[U]` 上游取证**，无本地实现可交叉验证。

---

## 附录 A：上游关键代码位置索引（速查）

| 主题 | 文件 | 行号 | raw URL 中的路径 |
|---|---|---|---|
| 市场搜索 schema | `apps/server/src/lib/pluginMarket.ts` | L6–L11 | `apps/server/src/lib/pluginMarket.ts` |
| `installable` 计算 | 同上 | L18 | 同上 |
| 10 分钟/500 条缓存 | 同上 | L24、L40、L48 | 同上 |
| 来源复核（token/过期） | 同上 | L52–L57 | 同上 |
| agent 不可安装（两处） | 同上 | L65、L83 | 同上 |
| `artifactAddress` URL 规范化 | 同上 | L69–L80 | 同上 |
| 安装前逐字段复核 | 同上 | L85–L93 | 同上 |
| `installRemotePlugin` 调用 | 同上 | L101 | 同上 |
| 人工确认闸 | `apps/server/src/agent/tools/pluginMarket.ts` | L25–L36 | `apps/server/src/agent/tools/pluginMarket.ts` |
| 风险告知文案 | 同上 + `apps/web/src/lib/pluginInstallConfirmation.ts` | L32 / L58 | — |
| SemVer 解析 | `apps/server/src/utils/plugins/install.ts` | L41–L47 | `apps/server/src/utils/plugins/install.ts` |
| 版本必须严格递增 | 同上 | L49–L54 | 同上 |
| 下载器（超时/重定向/限额） | 同上 | L87–L127 | 同上 |
| ZIP 校验（crc32 等） | 同上 | L258–L327 | 同上 |
| TAR 校验 | 同上 | L329–L379 | 同上 |
| skill 原子切换 + 备份恢复 | 同上 | L438–L471 | 同上 |
| 文件名模式表（6 类） | 同上 | L482 | 同上 |
| `installRemotePlugin` 主体 | 同上 | L474–L503 | 同上 |
| 工具「不是沙箱」注释 | `apps/server/src/utils/plugins/tools.ts` | L97 | `apps/server/src/utils/plugins/tools.ts` |
| 工具 `import()` 加载 | 同上 | L96–L110 | 同上 |
| 工具 manifest 解析 | 同上 | L26–L38 | 同上 |
| VM context 白名单 | `apps/server/src/utils/media/provider.ts` | L650–L653 | `apps/server/src/utils/media/provider.ts` |
| 「VM 只隔离可信供应商」注释 | 同上 | L649 | 同上 |
| `this.tool.fetch` 真实 fetch | 同上 | L676–L680 | 同上 |
| `terminal` 放行判定 | 同上 | L690–L696 | 同上 |
| `runTerminal` env 全量合并 | 同上 | L194 | 同上 |
| provider 版本字段 | 同上 | L351、L359 | 同上 |
| 节点 metadata 解析 | `apps/server/src/utils/plugins/nodes.ts` | L15–L21 | `apps/server/src/utils/plugins/nodes.ts` |
| 节点内嵌 serverTool | 同上 | L70–L81、L106–L126 | 同上 |
| 扩展 manifest schema | `apps/server/src/utils/plugins/ext.ts` | L36–L50 | `apps/server/src/utils/plugins/ext.ts` |
| `nodeToolPermissionsSchema` | `packages/tools/canvas/src/runtime.ts` | L5–L12 | `packages/tools/canvas/src/runtime.ts` |
| `isNodeToolAllowed`（仅 3 个内置工具） | 同上 | L15–L20 | 同上 |
| `nodeTools` 通用执行入口 | 同上 | L113 | 同上 |
| 插件服务监听 `0.0.0.0` | `packages/pluginServer/readme.md` | L74 | `packages/pluginServer/readme.md` |
| 插件服务凭据 | 同上 | L83 | 同上 |
| 插件服务限额 | 同上 | L68、L87 | 同上 |

## 附录 B：术语与缩写

| 术语 | 含义 |
|---|---|
| `<conf>` | Toonflow 配置根目录，即 `dirname(conf.path)`；插件全部安装在其下 |
| L0 / L1 / L2 | 来源级别：官方 / 已注册开发者 / 任意（禁止） |
| D0–D4 | 依赖来源级别：官方内建 / 官方 npm+integrity / 任意 registry / URL 直链 / git 或本地路径 |
| E1–E5 | 运行时强制点：安装期 / 加载期 / 工具 / 能力 / 画布节点 |
| R1–R3 | 回滚语义：版本回退 / 一键还原到已知良好态 / 安装失败自动回退 |
| L1–L4（镜像） | 镜像校验层：索引 / 条目 / 信封 / 策略（注意与来源级别 L0–L2 区分） |
| G1–G13 | §1.4 列出的上游校验缺口编号 |
| KeyId | 发布者公钥标识，用于信任策略 allowlist 与吊销清单 |
| Canonical payload | 签名覆盖的规范化字节串（§2.1.4），逐字段 `\n` 连接 |

---

**文档结束。**

> **交付声明**：
> 1. 本文档为**方案**，四项前提（签名与来源校验 / 版本锁 / 依赖与权限声明 / 离线镜像与一键回滚）的**实现**尚未落地。
> 2. 按 `[A]` §3.1 的判定方式与 D8 裁决口径，**当前插件市场开放范围为「面向已注册开发者开放」**，不执行「全开放」。降级声明见 §3.2，须随交付说明一并标注。
> 3. 本文档不扩大工具白名单，不将任何插件自动转成生产 Decision；插件引入的 Agent 能力仍受 `[A]` P5-06 的会话状态机与审批约束。
> 4. 上游行为结论均以 `[U]` 标注并附固定到 commit `2112d7cd65374d11ce67f64790705618c261f597` 的可点击 URL；未取得的文件已在 §1.1 末尾如实列出，未以常识补齐。
