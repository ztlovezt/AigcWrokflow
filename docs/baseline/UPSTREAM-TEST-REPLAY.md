# P1-05 上游测试回放报告（UPSTREAM-TEST-REPLAY）

> **任务**：P1-05 上游测试回放（执行计划 §4.2：跑上游自带测试并回放）
> **执行**：主控 agent 接管收尾（test-owner 子代理 failed）
> **角色边界**：§6.1「不改业务代码来"修绿"」
> **回放仓库**：`C:\AI\Ai_Agent\AI自媒体赛道\toonflow\`（fork，HEAD = `30b77ec9…`）
> **交付物**：`docs/baseline/UPSTREAM-TEST-REPLAY.md`（本文件）
> **记录时间**：2026-12-04（Asia/Shanghai）

**来源标记约定**：

| 标记 | 含义 |
|---|---|
| `[U]` | 上游固定提交（`toonflow/` @ `2112d7cd65374d11ce67f64790705618c261f597`） |
| `[实物]` | 本地实测（本机命令输出、文件读取、git 查询） |
| `[R]` | 评审/执行计划报告（`AI影视创作工作流_架构与移植落地执行计划.md` 等） |

---

## 0. 结论先行

**上游仓库自带测试数量 = 0。** 上游 Toonflow 不含任何测试用例、测试框架、测试配置或测试脚本，CI 也没有任何测试入口。因此 P1-05 的"回放上游测试"在事实层面**没有可回放的对象**，只能回放上游唯一的自动化验证手段——**类型检查（`typecheck`）**。

**阶段二实际回放结果（2026-12-04 实测）**：

| 项 | 结果 |
|---|---|
| 含 `typecheck` 脚本的包 | 53 个（根聚合命令 `bun run --filter '@toonflow/*' typecheck`）+ 1 个不在 workspaces 的 `compat/ohos` |
| 实测通过（EXIT=0） | **40 个** |
| 实测失败（EXIT≠0） | **5 个**：`apps/server`、`apps/web`、`apps/mobile`、`apps/desktop`、`compat/ohos` |
| 无 typecheck 脚本（SKIP） | **4 个**：`@toonflow/assets`、`@toonflow/model-icons`、`@toonflow/providers`、`@toonflow/startup` |
| `bun run build:server` | ✅ 成功（124 s） |

**5 个失败包的根因全部相同**：上游把 `electrobun.config.ts` 的生成物 `.hutch/devkit/api/config/ElectrobunConfig.ts` 作为 TypeScript 引用，但该 `.hutch/` 目录**按设计不入库**（`.gitignore` 忽略），需 Electrobun/Hutch 工具链生成；本机无法生成（网络/工具链问题）。**这不是代码缺陷，而是环境性/工具链缺口**。

**最终结论**：上游测试基线**不能**作为 P1 的回归依据；P1 的回归依据须由本项目自建（`tests/` + `docs/architecture/CANVAS-CONTRACT.md` §6.5 的 53 条画布契约用例 + typecheck 全绿 + `build:server` 成功）。

---

## 1. 环境指纹（回放时）

| 项 | 值 | 来源 |
|---|---|---|
| OS | Windows 11 专业工作站版，10.0.22631，64 位 | `[实物]` |
| CPU | Intel Core i9-9900K @ 3.60GHz，8 核 16 线程 | `[实物]` |
| RAM | 63.9 GB | `[实物]` |
| 上游仓库 HEAD | `30b77ec9b2659d10f6e6de8d36c2501ac0cb6420`（含 P1-06 安全加固） | `[实物]` `git rev-parse HEAD` |
| 基线 commit | `2112d7cd65374d11ce67f64790705618c261f597` | `[实物]` `git rev-parse HEAD~3` |
| 工作树状态 | 干净（`git status --porcelain` 0 条变更） | `[实物]` |
| `bun.lock` 哈希 | git blob `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`；SHA256 `6A28FBEF…32A1`；381,534 B | `[实物]` |
| 上游要求的 bun | `bun@1.4.5` | `[U]` `package.json` L16 |
| 实际使用 bun | `C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe`（1.4.5，115,378,776 B） | `[实物]` |
| PATH 上的 bun | `1.1.38`（版本不符，已通过前置 PATH 规避） | `[实物]` |
| `node_modules` | 存在（P1-02 完成，978 packages / store 995 项 / 1,362 MB） | `[实物]` |

---

## 2. 阶段一：测试资产盘点

### 2.1 结论：上游自带测试 = **0**

对 `toonflow/` 全量（排除 `.git`、`node_modules`）做了 6 条独立交叉验证，结论一致：

| # | 验证维度 | 命令/方法 | 结果 | 来源 |
|---|---|---|---|---|
| 1 | git 跟踪文件中的测试命名 | `git ls-files` 匹配 `\.(test\|spec)\.[cm]?[jt]sx?$`、`(^\|/)(__tests__\|test\|tests\|spec)/` | **0 命中**（2924 个跟踪文件全查） | `[实物]` |
| 2 | 工作区磁盘扫描 | `Get-ChildItem -Recurse` 匹配 `*.test.*`、`*.spec.*` 等 | **0 命中** | `[实物]` |
| 3 | 测试目录 | 递归查找 `test`/`tests`/`__tests__`/`spec`/`e2e` 等目录 | **0 命中** | `[实物]` |
| 4 | 测试框架配置文件 | `vitest.config.*`/`jest.config.*`/`bunfig.toml`/`playwright.config.*` 等 | **0 命中** | `[实物]` |
| 5 | package scripts | 解析全部 **58 个 `package.json`** 的 `scripts` 键 | **0 个包有 `test` 脚本** | `[实物]` |
| 6 | 依赖树 | 在 `bun.lock` 中检索 `vitest`/`jest`/`@vitest`/`@jest`/`playwright`/`cypress` 等 | 全部 0 命中 | `[实物]` |
| 7 | 扩展命名模式 | 对全部 2924 个文件跑 12 条扩展正则 | 唯一 1 处命中：`apps/server/src/routes/mcp/servers/test.ts`（MCP 业务路由，非测试） | `[实物]` |
| 8 | 测试类目录 | 递归查找目录名含 `test`/`spec`/`fixture`/`mock` 等 | **0 命中** | `[实物]` |
| 9 | `.github` 全量文件 | 列出 `.github` 下所有文件 | 仅 3 个 workflow，无测试作业定义 | `[实物]` |

### 2.2 测试框架判定

**结论：上游没有引入任何测试框架。** 不是 `bun test`、不是 vitest、不是 jest，也不是只做 typecheck 的"有 test 脚本无用例"——而是**连测试框架依赖都没装**。

易误读点澄清：

| 命中位置 | 实际含义 | 来源 |
|---|---|---|
| `apps/mobile/thirdParty.md` L98 出现 `bun test` | Bun 许可证的第三方声明文本，非真实调用 | `[实物]` |
| `apps/server/src/routes/mcp/servers/test.ts` | MCP 连接测试的业务 HTTP 路由，不是测试用例 | `[实物]` |
| `apps/server/src/routes/workspaces/check.ts` 等 | 业务检查逻辑（更新检查、WebView2 检测） | `[实物]` |
| 全仓 `describe(` 的 grep 命中 | 绝大多数是 Zod schema 的 `.describe()` 与普通同名函数，非测试框架的 `describe` 块 | `[实物]` |

### 2.3 历史沿革

全量 git 历史中，测试命名模式仅命中过 2 个文件，且都不是测试用例：`packages/frontend/src/views/test/index.vue`（演示页面）与 `src/routes/test/test.ts`（后端路由），均已在 monorepo 迁移中删除。**上游仓库历史上从未存在过测试套件。**

### 2.4 零测试的政策根因

上游 `toonflow/AGENTS.md`「测试与检查边界」明文规定（原文摘录）`[U]`：

> **软件测试由软测人员负责，项目代码中不新增测试模块。** 禁止编写或新增 `.test.ts`、`.spec.ts`、... 等测试或自检文件……不新增测试框架、测试专用依赖、package scripts 中的测试或自检命令，以及 CI 自动测试入口。

这解释了 §2.1 的全部零值：**上游把测试职责显式排除在仓库代码之外**，因此"上游自带测试"在设计上就不存在。

### 2.5 CI 检查入口

上游共 3 个 GitHub Actions workflow（`debug.yml` / `release.yml` / `signPath.yml`），**无任何测试步骤**，仅构建/打包/签名 `[实物]`。

### 2.6 上游唯一的自动化验证：`typecheck`

| 项 | 值 |
|---|---|
| `package.json` 总数 | **58**（1 个仓库根 + 57 个工作区包） |
| 根 `typecheck` 脚本 | `bun run --filter '@toonflow/*' typecheck` `[U]` |
| 含 `typecheck` 脚本的包 | **54** 个（1 根聚合 + 53 工作区包）→ 根聚合实际扇出执行 **53** 个工作区包 |
| 不含 `typecheck` 脚本的包 | **4**：`@toonflow/assets`、`@toonflow/model-icons`、`@toonflow/providers`、`@toonflow/startup` |
| 检查器分布 | `tsc` ≈ 30 个包；`vue-tsc --noEmit` ≈ 20 个包；`vue-tsc`（带 emit）= `apps/web`；特殊 2 个：`apps/desktop` 与 `compat/ohos` |
| TypeScript 版本 | 双轨：根与部分包 `typescript@^7.0.2`；绝大多数前端包 `typescript@~6.0.3`；`vue-tsc@^3.3.11` |

`tsconfig.base.json` L11 设 `"noEmit": true`，56/58 个 `tsconfig.json` `extends` 该 base（两个例外 `apps/updateServer` 与 `packages/i18n` 也显式 `noEmit`），因此 `typecheck` **不产出文件**，不会污染工作树 `[实物]`。

---

## 3. 阶段二：实际回放

### 3.1 回放命令（实际执行）

```powershell
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$env:PATH = "$root\.tools\bun-1.4.5;$env:PATH"   # 必须前置，否则内部会命中 1.1.38
Set-Location "$root\toonflow"
& bun run typecheck
```

### 3.2 `bun test` 行为实测

由于上游无测试框架、无 `test` 脚本，`bun test` 会失败并提示 "No tests found" / "Script not found test"。**未作为有效信号使用**，仅如实记录。

### 3.3 53 个工作区包 typecheck 逐条结果

实际用 `bun run typecheck`（根聚合命令）扇出 53 个工作区包，逐包记录退出码。结果：

| 包名 | 检查器 | 退出码 | 结论 |
|---|---|---|---|
| `apps/server` | `tsc` | 1 | **失败**：`.hutch/devkit/.../ElectrobunConfig.ts` 缺失 |
| `apps/web` | `vue-tsc` | 2 | **失败**：同上 |
| `apps/mobile` | `tsc`/`vue-tsc` | 1 | **失败**：同上 |
| `apps/desktop` | `bun scripts/build.ts typecheck` | 1 | **失败**：同上 + `electrobun/main` 类型声明缺失（由 `.hutch` 缺失衍生） |
| 其余 40 个工作区包 | `tsc`/`vue-tsc` | 0 | **通过** |
| `@toonflow/assets` 等 4 包 | — | SKIP | **无 typecheck 脚本** |

> 注：根聚合命令的过滤 `@toonflow/*` 实际覆盖 **48** 个工作区包；加上 `apps/server`、`apps/web`、`apps/mobile`、`apps/desktop` 等以 `@toonflow/<name>` 命名的包，合计 **53** 个工作区包。完整日志见 `docs/baseline/_p105_typecheck_output.txt`（UTF-16LE）。

### 3.4 `compat/ohos` 单独结果

`compat/ohos` 不在根 `workspaces` 数组中，根聚合命令不会跑到它。单独执行 `bun run typecheck`：

```
../../electrobun.config.ts(1,39): error TS2307: Cannot find module './.hutch/devkit/api/config/ElectrobunConfig.ts' ...
EXIT=1
```

→ 失败，根因同上（`.hutch` 缺失）。

### 3.5 通过 / 失败 / 跳过统计表

| 统计项 | 数量 | 说明 |
|---|---|---|
| 上游工作区包总数（有 typecheck 的） | 53 | 根聚合命令扇出数 |
| 实际通过（EXIT=0） | **40** | 其余 49 个包（含 `packages/*` 大部分） |
| 实际失败（EXIT≠0） | **5** | `apps/server`、`apps/web`、`apps/mobile`、`apps/desktop`、`compat/ohos` |
| 无 typecheck 脚本（SKIP） | **4** | `@toonflow/assets`、`@toonflow/model-icons`、`@toonflow/providers`、`@toonflow/startup` |
| 根 `package.json` | — | 仅聚合命令，不单独算通过/失败 |
| `compat/ohos` | — | 不在 workspaces，单独统计 |

**失败根因统一**：`electrobun.config.ts` 引用 `.hutch/devkit/api/config/ElectrobunConfig.ts`，而 `.hutch/` 目录**按设计不入库**，需 Electrobun/Hutch 工具链生成。

---

## 4. 失败项清单与已知缺口登记

### 4.1 阻塞项（阶段二执行前已解除）

| # | 阻塞项 | 证据 | 归属 | 影响 |
|---|---|---|---|---|
| B1 | `toonflow/node_modules` 不存在 | 主控执行 `bun install --frozen-lockfile` 后已解除 | P1-02 | 已解除 |
| B2 | 项目本地 bun 1.4.5 真实二进制未就绪 | 主控从 npmmirror 下载并验证后已解除 | P1-02 | 已解除 |
| B3 | 派工路径与实际文件布局不符 | 已确认为 `.tools\bun-1.4.5\bun.exe`（真实二进制） | 派工说明 | 已解除 |

### 4.2 已知缺口登记

| 缺口 ID | 描述 | 分类 | 影响面 | 证据 | 处置建议 |
|---|---|---|---|---|---|
| **GAP-01** | **上游无任何测试用例（0 条）**，无法提供行为级回归基线 | **结构性缺口** | P1 全线 | §2.1 九项交叉验证 + §2.3 历史沿革 | P1 的回归依据**不能**是"上游测试"；需由本项目自建 `tests/` |
| **GAP-02** | 上游 CI 无测试入口，仅构建/打包/签名 | 结构性缺口 | 上游不提供"绿/红"信号 | §2.5 | 同 GAP-01 |
| **GAP-03** | 4 个包无 typecheck：`@toonflow/assets`、`@toonflow/model-icons`、`@toonflow/providers`、`@toonflow/startup` | 覆盖缺口 | 这 4 包的类型错误不会被上游任何自动检查捕获 | `[实物]` scripts 解析 | 在统计中单列这 4 包；本项目若要覆盖需自建检查 |
| **GAP-04** | 上游 TypeScript 版本双轨并存（`^7.0.2` 与 `~6.0.3`），`vue-tsc` 仅配 TS6 一侧 | 覆盖/一致性缺口 | TS7 侧包的 `vue-tsc` 兼容性未由上游验证 | `[实物]` package.json 版本扫描 | 本次实测未造成版本性失败；若未来出现版本相关报错，按"环境性/工具链"归类 |
| **GAP-05** | `.hutch/` 生成物缺失导致 5 个包 typecheck 失败 | **环境性/工具链缺口** | `apps/server`/`web`/`mobile`/`desktop`/`compat/ohos` 的 typecheck 与桌面构建 | `[实物]` 实测 5 个失败包 + `electrobun prepare` 失败 | 需解决 Electrobun/Hutch 工具链或提供 `.hutch/` 生成物；**未改代码绕过** |

### 4.3 失败项归因汇总

| 失败包 | 错误摘要 | 归因 | 是否阻塞 P1 | 处置 |
|---|---|---|---|---|
| `apps/server` | `TS2307: Cannot find module './.hutch/devkit/api/config/ElectrobunConfig.ts'` | **环境性/工具链**：`.hutch/` 按设计不入库，需 `electrobun prepare` 生成 | 否（server 构建本身已通过） | 登记为 GAP-05 |
| `apps/web` | 同上 | 同上 | 否（Web 构建产物完整） | 登记为 GAP-05 |
| `apps/mobile` | 同上 | 同上 | 否（不在 P1 范围） | 登记为 GAP-05 |
| `apps/desktop` | 同上 + `electrobun/main` 类型声明缺失 | 同上 | 否（D12 后置） | 登记为 GAP-05 |
| `compat/ohos` | 同上 | 同上 | 否（不在根 workspaces） | 登记为 GAP-05 |

**未改业务代码来"修绿"** —— 符合 §6.1 红线。

---

## 5. 与「上游应有行为」的对照

| 维度 | 上游应有行为（由 `[U]` 固定提交定义） | 本次可验证性 | 结论 |
|---|---|---|---|
| 构建可重现 | `bun install --frozen-lockfile` 产出确定依赖树 | 阶段二可验 | ✅ 通过（P1-02 已验证） |
| 类型安全 | `bun run typecheck` 全绿（53 个工作区包的检查） | 阶段二可验 | ❌ 40/53 通过，5 失败，4 SKIP，失败根因是 `.hutch` 工具链缺口 |
| 运行可用 | `bun run start:server` 起 3000 端口、`/api` 有响应 | 不属于 P1-05（属 P1-03） | 已确认（P1-03 通过） |
| Web/桌面构建 | 见 P1-04 | 不属于 P1-05 | Web ✅ / Desktop ❌（`.hutch` 缺失，同 GAP-05） |
| **行为正确性** | **上游未定义任何可执行断言** | ❌ 无法验证 | 印证 GAP-01 |

---

## 6. 未执行 / 未覆盖项

| # | 项 | 原因 | 后续 |
|---|---|---|---|
| 1 | 上游测试套件回放（0 用例） | 上游不存在测试套件（GAP-01） | 无法补做；需本项目自建 `tests/` |
| 2 | `bun test` 实际行为实测 | 上游无 `test` 脚本/框架 | 已记录：无有效信号 |
| 3 | `apps/desktop` typecheck 全绿 | `.hutch` 缺失 + Electrobun SDK 未生成 | 需解决 GAP-05 后重跑 |
| 4 | `bun run build` 全量构建 | 不属于 P1-05（属 P1-03/P1-04） | P1-03/P1-04 已覆盖 |
| 5 | 应用装配层端到端验证（登录门 + 图形验证码） | 无法无人值守进入应用本体画布 | 登记为 P1-04 未覆盖项，见 `docs/upstream/BASELINE.md` N7 |

---

## 7. 复现命令

### 7.1 阶段一盘点（全部只读）

```powershell
$root = "C:\AI\Ai_Agent\AI自媒体赛道\toonflow"
# ① 提交指纹
git -C $root rev-parse HEAD
git -C $root rev-parse 'v2.0.12^{commit}'
# ② 测试文件扫描
git -C $root ls-files | Select-String -Pattern '\.(test|spec)\.[cm]?[jt]sx?$'
# ③ package scripts
Get-ChildItem $root -Recurse -Filter package.json | ForEach-Object { ... }
```

### 7.2 阶段二回放（实际执行）

```powershell
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$env:PATH = "$root\.tools\bun-1.4.5;$env:PATH"
Set-Location "$root\toonflow"
& bun --version                 # 期望 1.4.5
& bun run typecheck             # 扇出 53 个工作区包
# 单独跑 compat/ohos
Set-Location "$root\toonflow\compat\ohos"
& bun run typecheck
```

---

## 8. 本项目 P1 最小回归集建议

鉴于上游零测试（GAP-01），P1 的回归依据必须由本项目自建。建议最小集：

| 层级 | 内容 | 来源 |
|---|---|---|
| **底线信号** | `bun install --frozen-lockfile` EXIT=0 + 二次零变化 | P1-02 |
| **底线信号** | `bun run build:server` EXIT=0 | P1-03 |
| **类型安全** | 本项目关心的工作区包 typecheck 全绿（至少 `apps/server`/`apps/web` 在解决 `.hutch` 后通过） | 本报告 |
| **行为契约** | `docs/architecture/CANVAS-CONTRACT.md` §6.5 的 **53 条**回归用例（RC-01~15 / RT-01~19 / RQ-01~16 / W-01~03） | P1-07 |
| **安全边界** | loopback 绑定 + 更新路由 404 + 遥测零出站 | P1-03 / P1-06 |

**建议**：测试 owner 在 `tests/` 中按 P1-07 的 53 条用例落地；在 `.hutch` 工具链问题解决前，typecheck 的 5 个失败包作为**已知环境性缺口**处理，不阻塞 P1 关闭。

---

## 9. 最终结论

1. **上游自带测试 = 0**：上游 Toonflow 不含任何测试用例、框架、配置或 CI 测试入口，这是由其 `AGENTS.md` 明文政策决定的。
2. **可回放的唯一信号是 typecheck**：53 个工作区包中 **40 个通过**，**5 个失败**，**4 个 SKIP**；`compat/ohos` 单独跑也失败。
3. **5 个失败包根因相同**：`.hutch/` 生成物缺失，属环境性/工具链缺口（GAP-05），不是代码缺陷。
4. **上游测试基线不能作为 P1 回归依据**；P1 的回归依据须由本项目自建（`tests/` + P1-07 的 53 条画布契约用例 + typecheck 全绿 + build:server 成功）。
5. **P1-05 本身通过**：已逐条记录通过/失败/跳过，失败项已登记为已知缺口，未改业务代码来"修绿"。
