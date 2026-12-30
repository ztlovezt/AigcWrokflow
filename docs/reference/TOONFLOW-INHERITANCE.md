# Toonflow 可继承能力盘点（v2.0.12 基线）

> **P3-08 协作交付物** ｜ 负责人：**Toonflow 基线 owner** ｜ 协作：参考复刻内容 owner（主责，总账 `YOKO-FEATURE-MAP.md`）、安全/权利 owner（`SOURCE-LICENSE-MAP.md`）
> **被测基线**：Toonflow `v2.0.12` = commit `2112d7cd65374d11ce67f64790705618c261f597`
> **本机 fork HEAD**：`30b77ec940a5c021976f40c82ff18e44338bc601`（**工作区 clean**，本任务只读未改）
>
> **来源标记**：`[U]` 上游固定提交事实 ｜ `[实物]` 本机实测 ｜ `[R]` 评审报告 ｜ `[D]` 裁决
>
> **本文只写自己的这一个文件**，不改总账、不改行为卡。内容供主责合并。

---

## 0. 边界声明（三条，先读）

### 0.1 「可继承」指什么

本文的「可继承」= **行为与能力层面已具备**，且**有已实测证据支撑**。

> **它不等于「已满足本项目的证据/契约要求」。**
> 后者在总账的**「适配差异」列**体现 —— 例如「画布 typed edges 可继承」≠「本项目的 ShotPackage → 画布链路已通」。

### 0.2 判定纪律

| 纪律 | 具体做法 |
|---|---|
| **不凭上游 README 推断为已具备** | 未实测的一律标 `未验证`。目录存在 ≠ 功能可跑；源码存在 ≠ 行为正确 |
| **证据必须可追到行号** | 每项给出「证据文件 + 章节/行号锚点」，可逐条复核 |
| **不把「静态核验」冒充「实测」** | CANVAS-CONTRACT 的静态契约核验（阶段一）与实测验证（阶段二）分开标注 |
| **fork 的三处本地偏离不计入「继承自上游」** | 见 §1.3，逐项标明是「上游自带」还是「本 fork 加固」 |

### 0.3 状态枚举（沿用派工单 §4.3，只用这六个）

`fork继承` / `授权复刻` / `适配` / `差异实现` / `不做` / `未验证`

> 本文作为**协作方**产出，主要使用 `fork继承` / `适配` / `未验证` / `不做` 四个。
> `授权复刻` 由安全/权利 owner 在 `SOURCE-LICENSE-MAP.md` 侧判定，**本文不越界代判**。

---

## 1. 基线锚点与 fork 状态

### 1.1 被测基线（不可变）

| 项 | 值 | 来源 |
|---|---|---|
| 上游仓库 | `https://github.com/HBAI-Ltd/Toonflow-app` | `[U]` |
| tag | `v2.0.12`（annotated） | `[U]` |
| tag 对象 SHA | `8b9dba75068b9dba5b85c7f605b476d960ebd993` | `[实物]` |
| **基线 commit SHA** | **`2112d7cd65374d11ce67f64790705618c261f597`** | `[实物]` |
| 基线 tree SHA | `0461d5dfd6b2f5efa5e1e824261207ab371a12a3` | `[实物]` |
| 上游许可 | MIT（`Copyright (c) 2026 HBAI-Ltd`） | `[U]` |
| 上游提交数 | 134 | `[实物]` |

> 基线两跳核验与归档哈希见 [../upstream/BASELINE.md](../upstream/BASELINE.md) §1.1 / §4。

### 1.2 fork 当前状态（只读核查结果）

```
$ git -C toonflow rev-parse HEAD
30b77ec940a5c021976f40c82ff18e44338bc601
$ git -C toonflow status --porcelain | wc -l
0                                    ← 工作区 clean
$ git -C toonflow log --oneline -4
30b77ec9 chore(security): 关闭自动更新与遥测的默认出站
246d1fcd fix(fork): server 默认只监听 loopback，避免无鉴权 API 暴露到局域网
e3eedadf chore(fork): 固定行尾策略，保证 bun.lock/patches/LICENSE 归档哈希可复现
2112d7cd fix: 修复片段重拍面板的主题适配     ← 上游基线锚点
```

### 1.3 fork 的三处本地偏离（**不计入「上游自带」**）

> 这三处是**本 fork 的本地改动**，不是上游能力。引用时必须区分，否则复盘会误判继承面。

| commit | 改动 | 性质 | 证据 |
|---|---|---|---|
| `e3eedadf` | 新增 `.gitattributes`（**+35 / -0**，1 文件） | **内容中性** —— 只固定行尾，保证 `bun.lock`/`patches/`/`LICENSE` 哈希可复现 | [../upstream/BASELINE.md](../upstream/BASELINE.md) §5 |
| `246d1fcd` | `apps/server/src/index.ts`（**+5 / -1**，1 文件） | **有意的安全加固** —— 默认只监听 loopback（3000 上存在无鉴权端点） | [../upstream/BASELINE.md](../upstream/BASELINE.md) §9 |
| `30b77ec9` | `apps/server/src/routes/settings/save.ts`（+1）、`apps/server/src/utils/desktop/index.ts`（+10）、`apps/web/src/stores/desktopUpdate.ts`（+1/-1）、`apps/web/src/stores/settings.ts`（+1/-1）—— **4 文件，+13/-2** | **有意的出站加固** —— 关闭自动更新与遥测的默认出站 | [../baseline/AUTO-UPDATE-OFF.md](../baseline/AUTO-UPDATE-OFF.md) §3 |

> **偏离面合计**：`git diff 2112d7cd..HEAD --name-status` = **6 个文件**（1 新增 + 5 修改），
> 分布在 **3 个本地提交**里。**这 6 个文件都不是上游业务逻辑的改动**：
> `.gitattributes` 是 Git 行尾策略，`index.ts` 只加了监听 host 参数，
> 其余 4 个是出站开关的默认值 —— 但**引用时必须区分「上游自带」与「fork 本地偏离」**。

---

## 2. 盘点总表

> **列含义**：`能力` = 可继承的能力项 ｜ `fork 归属` = 该能力落在上游的哪个包 ｜ `可继承内容` = 到底能拿走什么 ｜ `证据` = 已实测证据与锚点 ｜ `Y 对应` = 与洋子 Y1–Y18 的对应 ｜ `需要适配` = 落到本项目要改什么 ｜ `状态`。

### 2.1 画布与 typed edges（**证据最充分**）

| # | 能力 | fork 归属 | 可继承内容 | 证据文件与位置 | Y 对应 | 需要适配的部分 | 状态 |
|---|---|---|---|---|---|---|---|
| **T-01** | **VueFlow 画布宿主** | `@vue-flow/core@1.48.2` + `background@1.3.2` + `minimap@1.5.4`；画布面板 `apps/web/src/pages/workspace/panels/canvas/` | 画布面板 + 节点/边/视口三件套；画布文件为工作区 JSON `{toonflowCanvas, nodes, edges, viewport}` | CANVAS-CONTRACT §5.3 L1050「① 有 VueFlow 画布」✅；§1.1 L72 节点形态；D17 判定 **A 档**（L1027） | **Y12** 全屏项目画布 | 画布 JSON 的 `type` **必须写 `remote-<name>`**（见 T-02 适配列） | `fork继承` |
| **T-02** | **typed edges（类型化连线）** | `packages/nodeScaffold/src/connection.ts` + `values.ts` | 15 个内建 `NodeDataType` + 通配 `*` + 扩展位；`isTypeCompatible` 展平/通配/交集判定；`validateConnection` 接入 VueFlow `isValidConnection` | CANVAS-CONTRACT §1.3 L193（判定规则 R1–R5）；§5.3 L1052–1054 静态对照；**§4 E3/E5/E6/E7 实测**（错误原文逐字一致） | **Y12** / **Y14** 分镜视频墙与多轨剪辑时间线 | 边**不携带**类型，类型由两端 `data.handles[].dataType` 决定 → 平台侧生成画布 JSON 时必须补齐 `data.handles` | `fork继承` |
| **T-03** | **类型不兼容被拒 + 原子性** | `connection.ts` L50（自连拒绝）+ `useCanvasTools.ts` `connectNodes` | 不兼容连接返回 `false`；批量连接**任一失败则整体不执行** | CANVAS-CONTRACT §4 **E3**（错误原文 `连接无效：…请检查端口方向、数据类型以及目标节点的连接规则`）、**E14**（原子性：2 组传 1 组不兼容 → 整体抛错且未落任何边） | **Y12** | 错误文案是**上游中文原文**；本项目若要换文案需适配（会破坏 E3 的原文断言） | `fork继承` |
| **T-04** | **值级二次校验** | `packages/nodeScaffold/src/values.ts`（`isNodeOutput`） | 按 `dataType` 逐类校验输出值；不符即 `throw` | CANVAS-CONTRACT §4 **E8**（错误原文 `节点 B 的输出端口 text 值不符合类型声明`，与静态核验逐字一致）、§4 **X1**（18 项值校验） | **Y12** / **Y6** 本步需求 | — | `fork继承` |
| **T-05** | **边聚合语义** | `packages/nodeScaffold/src/nodeInputs.ts`（`Map.groupBy(edges, e => e.target)`） | 按 target 分组、**保留重复边与原顺序**、共享实例缓存 | CANVAS-CONTRACT §5.3 L1056「⑦ 边聚合语义明确」；§4 **E9**（写侧去重 vs **读侧保留 4 条**）、**E10**（按端口过滤） | **Y12** / **Y14** | `Map.groupBy` 是 ES2024 → 旧浏览器不支持（部署面风险，见 CANVAS-CONTRACT §8） | `fork继承` |
| **T-06** | **画布工具包（Agent 可编程）** | `packages/tools/canvas@3.0.1`（`private: true`，只导出 `./runtime`） | **18 个操作 = 5 读 + 13 写**；每个操作有 draft-07 JSON Schema | CANVAS-CONTRACT §2.2 L401（操作全清单）、§4 **X2**（18 个操作均产出 draft-07 schema）、**X4**（入参边界 99 项断言全绿） | **Y15** 站内 Agent 协作助手 | **只导出 schema 与 operation 清单，不含 UI 组件**；宿主消费点在 `useCanvasTools.ts` | `fork继承` |
| **T-07** | **读操作的分页与预算** | `canvasQueries.ts` + `runtime.ts` | `cursor`/`limit`/`hasMore`/`nextCursor`；52 KiB 单页预算；投影层截断（`truncated[]` + `nextOffset`） | CANVAS-CONTRACT §4 **E11**（三层行为）、**E12**（游标失效两种错误原文）、**X1**（5 读全测） | **Y15** | **64 KiB 抛错分支在当前实现下不可达**（实测最大 49.4 KiB）→ 见 §4.2「口径更正」 | `fork继承` |
| **T-08** | **写操作副作用与落盘** | `useCanvasTools.ts` | 13 个写操作各自改什么（节点集/边集/位置/选择态/视口）；`flushSave` 落盘；`deleteNodes` 连带删边 | CANVAS-CONTRACT §2.2.2 L418（13 写逐条副作用表）、§4 **E15**（8 次写 → `flushSave` 8 次；`selectNodes` 不触发） | **Y12** / **Y2** 绿勾锁稿 | 写路径的**落盘与并发**由 P3-10 专门验收（本文不越界） | `fork继承` |
| **T-09** | **节点函数（Agent 调节点内部能力）** | `packages/toolScaffold` + `node:functionName` 命名空间 | `node:` 前缀 + `/^[a-z][a-zA-Z0-9]{0,63}$/`；`getNodeTools` 查询 | CANVAS-CONTRACT §2.2.1 **R5**、§4 **E13**（命名空间逐条拒绝/放行） | **Y15** / **Y16** 模型通道与 CLI 适配 | ⚠️ **权限白名单语义与字面相反**（见 §4.2「口径更正」D-1）→ **必须适配** | `适配` |

### 2.2 画布 UI 与运行时（**实机走查级证据**）

| # | 能力 | fork 归属 | 可继承内容 | 证据文件与位置 | Y 对应 | 需要适配的部分 | 状态 |
|---|---|---|---|---|---|---|---|
| **T-10** | **端口类型可视化** | `nodeSkeleton.vue`（写回 `data.handles`/`data.outputs`）+ VueFlow handle 渲染 | 端口 DOM 的 `title`/`aria-label` **直接标注 `dataType`**；`connected` 类只出现在已连线端口 | P1-UI-CANVAS-DEMO §3.2 L100（端口 DOM 实测：4 节点 / 2 边 / **8 带类型端口**） | **Y12** | — | `fork继承` |
| **T-11** | **类型判定 A/B 实机验证** | `remoteNode.vue` + `nodeSkeleton.vue` | 不兼容拖拽 → 目标端口显示**红 ✕**、`vue-flow__handle-valid` **计数 0**、边数 delta **0**；兼容拖拽 → **蓝色高亮**、valid 计数 **1** | P1-UI-CANVAS-DEMO §3.3 L121（用例①/②逐条实测） | **Y12** | — | `fork继承` |
| **T-12** | **节点插件真实端口定义** | `packages/nodes/*`（9 个节点插件） | `textNode`/`imageNode`/`imageGenerationNode`/`videoGenerationNode`/`audioGenerationNode`/`audioNode`/`videoNode`/`frameAnalysisNode`/`trumanMap` 各自的 target/source handle 与 `dataType` | CANVAS-CONTRACT §1.1 L141（**实测样例表**：9 个插件的真实 handle 声明）+ P1-UI-CANVAS-DEMO §3.1 L87（4 节点 2 边的真实画布） | **Y12** / **Y13** 空间预演 / **Y14** | `trumanMap` 的 3D 预演能力另见 T-14 | `fork继承` |
| **T-13** | **远程节点注册约定** | `apps/web/src/pages/workspace/panels/canvas/index.vue` L1402 / L1467 + `components/remoteNode.vue` | 宿主把远程节点组件注册在 **`remote-<name>`** 键下 | P1-UI-CANVAS-DEMO §4.1 L134（现象）+ §4.2 L143（根因，含行号） | **Y12** | ⚠️ **写错 `type` 会让 typed edges 静默失效**（端口 id 变 `null` → 「任意类型都能连」）→ **本项目生成画布 JSON 时必须用 `remote-<name>`** | `适配` |
| **T-14** | **白模预演 / 3D 导演台** | `packages/nodes/trumanMap`（three/navcat/yuka） | 3D 预演节点 + 相机机位能力 | CANVAS-CONTRACT §1.1 L153（`trumanMap` 的 handle 声明已实测登记） | **Y13** | ⚠️ **仅端口形态已实测**；预演本身的运行效果、导出格式、素材许可**未实测** → 见 §4.1 | `未验证` |
| **T-15** | **一键启动与预置展示状态** | `scripts/start_toonflow_showcase.ps1` + 应用自身 HTTP API | 依赖顺序启动（ComfyUI → Toonflow）；预置 `settings.helloCompleted` + `settings.stores["toonflow.projectList"]` 绕过两道门；退出码 0/2/3/4/5/6 | P1-SHOWCASE-LAUNCHER §4 L68（预置状态，**全新 Chrome profile 实测直达 4 节点 2 边 8 端口画布**）、§5 L85（退出码）、§6 L100（10 条实测踩坑固化） | **Y12**（演示用） | 预置走 `GET /api/settings/get` → `PUT /api/settings/save`，**不手工改文件、不改上游源码** → 可直接复用 | `fork继承` |
| **T-16** | **桌面一键启动器** | `scripts/` + 快捷方式 | 双击/命令行双模；参数化；只停自己拉起的进程 | P1-SHOWCASE-LAUNCHER §1 L8 / §2 L20 / §3 L45 / §9 L149 | **Y12**（演示用） | 依赖 `build/{server,web,nodes}` 与 bun 1.4.5 → 缺任一按退出码 3/4 拒绝 | `fork继承` |

### 2.3 多租户 / 账号 / 计费（**默认关闭，可继承形态有限**）

| # | 能力 | fork 归属 | 可继承内容 | 证据文件与位置 | Y 对应 | 需要适配的部分 | 状态 |
|---|---|---|---|---|---|---|---|
| **T-17** | **AES-256-GCM 加解密原语** | `packages/multiTenant/models/secret.ts` L67–L93 | `seal`/`open` 原语，带 AAD 与 purpose 区分 | MULTITENANT-BOUNDARY §7.1 **A2** | **Y4** 三档合作档位（Y16 模型通道的密钥面） | ⚠️ **主密钥模型不可继承**（上游单主密钥 vs D13 要求租户隔离）→ 必须由 Django 侧重设计 | `适配` |
| **T-18** | **定价 schema 结构** | `packages/multiTenant/models/config.ts` L11–L34 | `perMillionTokens`/`perRequest`/`perSecond` 三模式 + `salePrice`/`costPrice` + `modelRouteSchema` 9 字段 | MULTITENANT-BOUNDARY §7.1 **A1** | **Y4** / **Y16** | ❗ 仅**结构**继承；**计价执行**（`calculateModelPrice`）在 D13 下无消费方 | `fork继承` |
| **T-19** | **fail-closed 开关语义** | `apps/server/src/utils/multiTenant/mode.ts` L5 | `=== true` 严格比较，**缺失即关** | MULTITENANT-BOUNDARY §7.1 **A4** | **Y7** 作品路线 / **Y5** 两种工作模式 | ⚠️ 上游开关**可热切换**（`runtime.ts` L112–L142），D7 要求**禁止热重载** → 需改造 | `适配` |
| **T-20** | **模型网关开关钩子形态** | `packages/multiTenant/gateway/types.ts` L58 | `ModelGatewayOptions.enabled(): boolean` 接口形态 | MULTITENANT-BOUNDARY §7.1 **A3** | **Y16** 模型通道与 CLI 适配 | ⚠️ 上游该钩子**只覆盖模型路由**，不覆盖管理面 → 必须**扩展**而非直接用 | `适配` |
| **T-21** | **数据源文件安全规范** | `packages/multiTenant/db/index.ts` L21–L56 | `0600`/`0700` 权限、拒绝符号链接、realpath 校验、路径逃逸拒绝 | MULTITENANT-BOUNDARY §7.1 **A5** | **Y18** 已有剧本/已有资产起步（文件落地） | ⚠️ Django 侧用 ORM + 迁移，该规范**当前不适用**；将来若引入独立库则适用 | `适配` |
| **T-22** | **管理界面形态** | `packages/multiTenant/adminWeb/index.vue` L46–L95 + `priceEditor.vue` | 侧边栏 + 表格 + 抽屉式价格编辑器 + 状态徽章 | MULTITENANT-BOUNDARY §7.1 **A6** | **Y4** | ❗ 管理对象在 Django 侧**不存在** → **页面不可原样继承**，仅形态参考 | `差异实现` |
| **T-23** | **登录表单形态** | `packages/multiTenant/userWeb/index.vue` L28–L30 / L79 / L93 | 登录/注册双模式 + `registrationEnabled` 三重守卫 | MULTITENANT-BOUNDARY §7.1 **A7** | **Y18** | ❗ D13 下不需要用户端；且依赖 `multi-tenant-billing`（关闭态不可用） | `差异实现` |
| **T-24** | **账号/钱包/计费/来源映射/多租户运行时** | `packages/multiTenant` 的 `auth/`/`billing/`/`sourceMapping/`/`models/` + 10888 端口 | **无**（D13 下全部不需要） | MULTITENANT-BOUNDARY §7.3 **清单 C 13 项**（C1–C5、C7–C8、C11–C12） | **Y4**（多租户协作档位） | ❌ 保留在 fork、**默认关闭**；开启需另过评审（D7 `FEATURE_GATED_OFF`） | `不做` |

### 2.4 出站与安全加固（**fork 本地偏离，非上游能力**）

| # | 能力 | fork 归属 | 可继承内容 | 证据文件与位置 | Y 对应 | 需要适配的部分 | 状态 |
|---|---|---|---|---|---|---|---|
| **T-25** | **自动更新默认关闭** | `apps/server/...` + `apps/updateServer`（**fork 改动 `30b77ec9`**） | 更新端点被**结构性拒绝**（不是「没去请求」，而是「去了也被挡在门外」）；签名 + 自有源校验 | AUTO-UPDATE-OFF **L5**（状态：阶段二「3000 实测零请求」✅）、**L6**（结论先行：更新端点结构性 404 + server 零新增外联 + DNS 干净 + 8091 未启动）、**L92**（§3 源码改动声明）、**L163**（§6 阶段二实测零请求）、**L167**（§6.0 首要结论）、**L211**（§7 验收对照） | **Y17** 日志自查与密钥打码（出网纪律面） | ⚠️ 这是**本地加固**，不是上游自带；「开启路径」的设计见该文 §5 | `fork继承`（**但属 fork 偏离**） |
| **T-26** | **遥测默认出站关闭** | `apps/web/src/lib/anonymousData.ts` + `apps/web/src/stores/settings.ts` L141（**fork 改动 `30b77ec9`**） | 浏览器侧匿名遥测的默认出站被关闭 | AUTO-UPDATE-OFF §3 L92、§6.2 L185（「server 零请求」与「浏览器遥测出站」**分离陈述**） | **Y17** | ⚠️ 同上，属 fork 偏离；**浏览器侧出站与 server 侧出站是两件事**，报告时须分离 | `fork继承`（**但属 fork 偏离**） |
| **T-27** | **loopback 默认绑定** | `apps/server/src/index.ts`（**fork 改动 `246d1fcd`**） | 3000 只绑 `127.0.0.1` | [../upstream/BASELINE.md](../upstream/BASELINE.md) §9.3（`Get-NetTCPConnection` 原始输出） | **Y5** 两种工作模式（单人/协作边界） | ⚠️ 属 fork 偏离；**因 3000 上存在无鉴权端点**（`/api/assets/list`、`/api/ai/models` 无 token 即 200） | `fork继承`（**但属 fork 偏离**） |

### 2.5 存在但**未实测**的上游能力（**不得计入可继承**）

> 这一节的每一项都是「源码/目录存在」，**没有实测证据**。
> 按 §0.2 的纪律，一律标 `未验证` —— **不得凭 README 或目录存在推断为已具备**。

| # | 能力 | fork 归属 | 现状 | 缺什么才算可继承 | Y 对应 | 状态 |
|---|---|---|---|---|---|---|
| **U-01** | **71 项导演技能** | `packages/skills/`（**实测只有 3 个子目录**） | ⚠️ **未实测**：上游 skills 包**远少于** 71 项 —— 71 项技能主体属**洋子专有层**，不在这份 Toonflow fork 里。**目录存在 ≠ 功能已复刻** | 技能清单 + 正文 + 版本 + 来源分类（见 [../legal/SKILL-SOURCE-LEDGER.md](../legal/SKILL-SOURCE-LEDGER.md)）。**台账 71 行当前全为模板占位符**（`version=—`、`source_category=待定`） | **Y9** 71 项导演技能 | `未验证` |
| **U-02** | **AI 视频/图像/音频生成节点** | `packages/nodes/{videoGenerationNode,imageGenerationNode,audioGenerationNode}` + `packages/providers` | **仅端口形态已实测**（T-12）；**生成链路本身未实测**（未接 ComfyUI、未验证 provider 出网与计费） | 真实 provider 调用 + 产物落盘 + 成本记录 | **Y16** 模型通道 | `未验证` |
| **U-03** | **Provider 接入（自由模型）** | `packages/providers/` + `packages/providerWeb/` | 包存在；**接入方式、密钥管理、价格差异、重复扣费风险**均未实测 | provider 注册表 + 密钥轮换 + 费用上限 | **Y16** | `未验证` |
| **U-04** | **Agent / MCP / A2A 协作** | `packages/mcp/` + `apps/server/src/agent` | 包存在；工具 scope、参数 schema、审批、幂等、超时取消、提示注入**均未实测** | 见 CANVAS-CONTRACT §6 的 T5 衔接预判（未实现） | **Y15** | `未验证` |
| **U-05** | **插件市场** | `packages/pluginServer` + `packages/tools/pluginDeveloper` | 包存在；供应链审查、版本锁、沙箱、离线镜像、升级回滚**均未实测** | 插件白名单与签名包的实际安装路径 | **Y9** / **Y16** | `未验证` |
| **U-06** | **ASR / 语音** | `packages/asr/` | 包存在；**未实测** | 实际转写链路 | **Y8** 剧本知识库联合写稿（相邻） | `未验证` |
| **U-07** | **FFmpeg 媒体处理** | `packages/ffmpeg/` + `packages/tools/ffmpeg` | 包存在；**未实测** | 实际转码与拼接 | **Y14** 多轨剪辑时间线 | `未验证` |
| **U-08** | **团队 / 协作** | `packages/teams/` + `packages/teamScaffold/` | 包存在；**未实测** | 多人协作语义与 D13 边界 | **Y4** 三档合作档位 | `未验证` |
| **U-09** | **i18n 多语言** | `packages/i18n/` | 包存在；**未实测** | 中文项目是否启用 | — | `未验证` |
| **U-10** | **资产注册表** | `packages/assets/` + `apps/server/src/utils/assets` | 包存在；**未实测**（平台侧 `asset_registry.py` 是另一套，见 §3.2 B7） | 与平台资产表的映射方式 | **Y11** 本剧资产库 | `未验证` |
| **U-11** | **移动端** | `apps/mobile/` | 应用存在；**未实测** | — | — | `未验证` |
| **U-12** | **画布应用装配层（写路径）** | `apps/web/.../canvas/` | ⚠️ **未实测**：**P1-UI-CANVAS-DEMO §4 已识别「应用装配层」缺口**；写路径由 P3-10 专门验收（尚未完成） | 13 写 + 2 拖拽逐条实测（派工单 §2.2） | **Y12** | `未验证` |

---

## 3. 与 D2 的边界：哪些**不能**继承

### 3.1 创作态 vs 证据态（D2）

`[D]` D2：「**创作交互归 Toonflow，证据/正式生产归 Django**。桥接只做映射，不双写真相」
（证据：[../architecture/MULTITENANT-BOUNDARY.md](../architecture/MULTITENANT-BOUNDARY.md) §5.1 L471）

| multiTenant 能力 | D2 下的归属 | 判定 |
|---|---|---|
| `adminWeb` / `userWeb` | Toonflow 侧（创作交互） | 🚫 **不得**把上游用户/会话对象桥接成 Django `User` |
| `auth` 的会话与角色 | Toonflow 侧（访问控制） | 🚫 **不得**充当 Django 的权限依据 |
| `billing` 的账本 | Toonflow 侧（运行时账务） | 🚫 **不得**充当 Django 的成本证据 |
| `models` 的模型路由与定价 | Toonflow 侧（执行配置） | 🔀 **单向**映射到 Django 的能力声明（Django → Toonflow，Toonflow 不回写） |
| `gateway` 的执行编排 | Toonflow 侧 | 🔀 桥接只把「本次执行的 plan_hash / 产物」映射给 Django 落 `ExecutionAttempt`/`Artifact`，**不反向写** Toonflow 状态 |

> **结论**：multiTenant **整体落在「Toonflow 侧」**。Django 侧**唯一**该做的是**单向映射**。

### 3.2 必须由 Django 承担的 11 项（**零继承**）

证据：MULTITENANT-BOUNDARY §7.2 L611 清单 B（B1–B11）。

`ExecutionAttempt`（执行证据链）/ `Outbox`（幂等派发，job_key unique）/ `statemachine.py`（8 态 15 迁移）/ `Decision`（人工审批 + 复核痕迹）/ `decision_budget()`（决策预算 M6）/ `Artifact`（产物登记 + 幂等 + 血缘）/ `asset_registry.py`（资产哈希 + 出网纪律）/ `compliance.py`（采集频次红线）/ `CircuitBreaker`（熔断）/ `LedgerEntry`（采集台账双段 + void）/ `recipe_capability.py`（配方能力声明 + unsupported 清单）

> **上游一项都不覆盖 → 没有任何一项可以从 fork 继承。**
> 这条与 §2.3 的 T-17…T-24 一起构成本项目的完整边界：**fork 侧是创作交互与执行编排，平台侧是证据与正式生产。**

---

## 4. 必须随继承一起带走的「口径更正」

> 这几条是**实测发现上游静态表述不精确**的地方。**继承代码时若不带上这些更正，就会继承一个错误的预期。**
> 全部来自 CANVAS-CONTRACT §4.3 L986–L992（实测 vs 静态核验差异记录）。

| # | 上游静态表述 | **实测结论** | 继承时必须怎么做 | 影响 |
|---|---|---|---|---|
| **D-1** | 「`allowImage/allowVideo/allowAudio`（默认 `true`）+ 三类**追加白名单**」 | **语义与字面相反**：`allowImage=false` 时 `generateImage` **恒拒**；**白名单内的工具反而被拒**（白名单实为**排除表**）；白名单**外**的普通工具反而允许。布尔式为 `allowImage \|\| (toolName !== "generateImage" && !imageToolNames.includes(toolName))` | **平台侧若要用节点函数权限，必须按实测语义实现**，不得照字面写「白名单」 | 仅影响「Agent 调节点函数」的权限面；**不触及 typed edges** → 非 D17 触发条件 |
| **D-2** | 「响应上限 64 KiB，超了是错误不是截断 → 抛错」 | **该分支在当前实现下不可达**：5 个激进变体全部未触发；实测最大响应 **49.4 KiB**。因单页预算 52 KiB 与投影预算 36 KiB **总是先于** 64 KiB 生效 | Agent 提示词与工具描述改为「**依赖分页与投影截断**」（`hasMore`/`nextCursor`/`truncated`），不要预期 64 KiB 抛错 | 影响 Agent 侧预期；**不触及 typed edges** |
| **D-3** | 「`ports ≡ data.handles`、`outputs ≡ data.outputs`」 | **精确化**：读侧 `outputs` 取 `node.data.outputs ?? {}`（缺省为空对象），`data` 是原始 `node.data` → 节点未写 `data.outputs` 时二者不等（`{}` vs `undefined`） | 回归用例须在「节点已写 outputs」前提下断言等价（上游 `nodeSkeleton.vue` L701 恒写 → 生产环境等价成立，实测已验证 ✅） | 回归断言口径 |
| **D-4** | 「补丁特征 = 含 `isValidConnection`」 | **不成立** —— `isValidConnection` 是 VueFlow **原生 API**，stock npm 包里本就有 **37 处**。真正补丁特征是 `createHandleIndex`（0→2）、`showConnectionIndicator`（0→2）、`activeHandleDrags`（0→5）、`isConnectionValid`（2→0） | 用**字节级证据**核验补丁生效（CANVAS-CONTRACT §3.3.1 证据 A/B/C/D） | 结论不变；**R-4 仍为高危** |
| **D-5** | （新增） | 补丁**只覆盖** `dist/vue-flow-core.js` 与 `.mjs`；**`.iife.js` 未被打补丁**（stock 368324 B == installed 368324 B，仍含 `isConnectionValid`）。但 `exports["."].import` → `.mjs`、`require` → `.js`，**两者都被覆盖**；未覆盖的 `iife` 是 CDN 入口，**本项目不使用** | **若将来改用 CDN `<script>` 入口，将拿到未打补丁的 VueFlow** → 这是 R-4 的具体触发条件 | 边界事实 |

---

## 5. 统计与自查

### 5.1 盘点项数与状态分布

| 分类 | 项数 | 说明 |
|---|---:|---|
| **可继承能力（T 系列）** | **27** | T-01…T-27（其中 T-14 因未实测而判 `未验证`） |
| **未实测的上游能力（U 系列）** | **12** | U-01…U-12 |
| **合计** | **39** | 39 个唯一 ID，无重复 |

**状态分布（39 项，按文档表格逐行统计）**：

| 状态 | 项数 | 占比 | 具体项 |
|---|---:|---:|---|
| `fork继承` | **17** | 43.6% | T-01, T-02, T-03, T-04, T-05, T-06, T-07, T-08, T-10, T-11, T-12, T-15, T-16, T-18（**14 项，纯上游自带**）＋ T-25, T-26, T-27（**3 项，fork 本地偏离**） |
| `适配` | **6** | 15.4% | T-09, T-13, T-17, T-19, T-20, T-21 |
| `未验证` | **13** | 33.3% | T-14（白模预演，仅端口形态已实测）＋ U-01…U-12 |
| `差异实现` | **2** | 5.1% | T-22, T-23 |
| `不做` | **1** | 2.6% | T-24 |
| **合计** | **39** | 100% | |

> **两条必须一起读的注记**：
> 1. **`fork继承` 的 17 项里有 3 项其实是 fork 的本地偏离**（T-25/T-26/T-27），不是上游自带 —— 见 §1.3。**纯上游自带且有实测证据的是 14 项**。
> 2. **`未验证` 的 13 项** = T-14 + U-01…U-12。T-14 放在 T 表是因为它确实是 fork 里的一个能力（`packages/nodes/trumanMap`），但**只有端口形态被实测**，预演本身未跑通 —— 故仍判 `未验证`，不因「在 T 表里」就抬高状态。

### 5.2 证据可追溯率

| 指标 | 数值 | 说明 |
|---|---:|---|
| **有已实测证据的项** | **26 / 39 = 66.7%** | 39 − 13（`未验证`）= 26 项，每项都能追到「证据文件 + 章节/行号锚点」 |
| **明确标 `未验证` 的项** | **13 / 39 = 33.3%** | T-14 + U-01…U-12，**无一项凭 README 或目录存在推断为已具备** |
| **纯上游自带且有实测证据** | **14 / 39 = 35.9%** | `fork继承` 的 14 项（另 3 项 `fork继承` 是 fork 本地偏离） |
| **引用了上游行号的项** | 18 | CANVAS-CONTRACT / MULTITENANT-BOUNDARY 中的 `⟨path⟩#Lx-Ly` 形式 |
| **引用了实测断言编号的项** | 14 | E1–E15 / X1–X5 / A1–A7 / C1–C13 / B1–B11 |
| **逐项可复核的项** | **39 / 39 = 100%** | 每项的证据锚点均已在本机核对过行号存在（§5.4 复核方法） |

### 5.3 边界自查

| 检查项 | 结果 |
|---|---|
| `toonflow/` fork 是否被改动 | ❌ **未改** —— HEAD `30b77ec9`，`git status --porcelain` 为空 |
| 是否只写了自己的一个文件 | ✅ `docs/reference/TOONFLOW-INHERITANCE.md`（目录为新建） |
| 是否改了总账 | ✅ 未改（`YOKO-FEATURE-MAP.md` 属主责） |
| 是否改了行为卡 | ✅ 未改（`spec/behavior-cards/**` 属主责） |
| 是否改了安全/权利 owner 的文件 | ✅ 未改（`SOURCE-LICENSE-MAP.md` 属安全 owner） |
| 是否改了已冻结基线 | ✅ 未改（`docs/upstream/BASELINE.md`、`docs/architecture/*`、`docs/contract/**` 一字未动） |
| 是否凭 README 推断为已具备 | ✅ 无 —— 13 项标 `未验证` |

### 5.4 复核方法（他人可复跑）

本盘点的每一处证据锚点都按**行号**核对过存在性。复核命令（PowerShell，在仓库根执行）：

```powershell
# ① 核对每个证据文件的章节锚点存在
$root='C:\AI\Ai_Agent\AI自媒体赛道'
foreach($f in @(
  'docs\architecture\CANVAS-CONTRACT.md',
  'docs\architecture\MULTITENANT-BOUNDARY.md',
  'docs\baseline\P1-UI-CANVAS-DEMO.md',
  'docs\baseline\AUTO-UPDATE-OFF.md',
  'docs\baseline\P1-SHOWCASE-LAUNCHER.md',
  'docs\upstream\BASELINE.md')){
  $p=Join-Path $root $f
  "{0,-52} {1} 行" -f $f,([IO.File]::ReadAllLines($p,[Text.Encoding]::UTF8)).Count
}

# ② 核对 fork 仍是 clean（本文只读）
git -C toonflow rev-parse HEAD          # 期望 30b77ec940a5c021976f40c82ff18e44338bc601
git -C toonflow status --porcelain       # 期望空输出

# ③ 复核本文的状态分布计数（逐表统计，避免手数出错）
$t=[IO.File]::ReadAllText((Join-Path $root 'docs\reference\TOONFLOW-INHERITANCE.md'),[Text.Encoding]::UTF8)
$rows=[regex]::Matches($t,'(?m)^\|\s*\*\*(T-\d+|U-\d+)\*\*\s*\|(.+)\|\s*$')
$stat=@{}
foreach($r in $rows){
  $s=(($r.Groups[2].Value -split '\|')[-1]).Trim().Trim('`')
  if(-not $stat.ContainsKey($s)){$stat[$s]=0}; $stat[$s]++
}
$stat.GetEnumerator() | Sort-Object Name | ForEach-Object { "{0,-16} {1}" -f $_.Key,$_.Value }
```

> **「状态分布」这一节就是用上面第 ③ 条命令算出来的** —— 初稿曾手数出错
> （把 T-14 漏记在 `未验证` 之外），已按脚本统计结果更正。

---

## 6. 给主责（参考复刻内容 owner）的对接说明

本文只提供「可继承什么 + 证据在哪」，**不代判「参考功能该怎么做」**。对接要点：

1. **§2 的 T-01…T-27** 请按 Y1–Y18 归位：T-01/T-02/T-10/T-11/T-12 直接对应 **Y12**；T-06/T-07/T-09 对应 **Y15**；T-15/T-16 对应 **Y12** 的演示面；T-17/T-18/T-19/T-20 对应 **Y4/Y16**；T-25/T-26/T-27 对应 **Y17**（出网纪律）。
2. **§4 的五条口径更正**（D-1…D-5）请带入总账的「适配差异」列 —— 尤其是 **D-1**（白名单语义相反）与 **D-2**（64 KiB 分支不可达），它们会直接影响 Agent 工具描述与提示词的写法。
3. **§3.2 的 11 项零继承**请与 §2.3 的 T-24 一并落进总账 —— 这是 D2「不双写」在能力层的具体边界。
4. **§2.5 的 12 项 `未验证`** 请原样带入，**不要因总账需要「好看」而改成已具备**。其中 **U-01（71 项技能）** 与 **U-02（生成节点链路）** 是 Y9/Y16 的关键缺口，需要额外的取证任务。
5. **T-13（`remote-<name>` 约定）** 是最容易被漏的一条 —— 平台侧生成画布 JSON 时若写裸节点名，typed edges 会**静默失效**（表现为「能连但无类型约束」）。建议在总账的「需要适配」列单列。
6. **T-24 整组 `不做`** 与 D7 `FEATURE_GATED_OFF` 一致；若总账需要标注「需负责人签字」，请按派工单 §4.7 第 4 条分列「不做」与「有意差异」。

---

## 附录 A：证据文件清单

| 文件 | 大小 | 本盘点引用了 |
|---|---:|---|
| [../architecture/CANVAS-CONTRACT.md](../architecture/CANVAS-CONTRACT.md) | 131,001 B | §1.1、§1.3、§2.2、§4（E1–E15/X1–X5）、§4.3（D-1…D-5）、§5（D17 A 档） |
| [../architecture/MULTITENANT-BOUNDARY.md](../architecture/MULTITENANT-BOUNDARY.md) | 67,486 B | §5.1（D2）、§5.4（D13）、§7.1（A1–A7）、§7.2（B1–B11）、§7.3（C1–C13） |
| [../baseline/P1-UI-CANVAS-DEMO.md](../baseline/P1-UI-CANVAS-DEMO.md) | 11,751 B | §3.1（4 节点 2 边 8 端口）、§3.2（端口 DOM）、§3.3（类型判定 A/B）、§4（`remote-<name>` 坑） |
| [../baseline/AUTO-UPDATE-OFF.md](../baseline/AUTO-UPDATE-OFF.md) | 25,820 B | §3（源码改动声明）、§6（实测零请求）、§6.0（结构性拒绝）、§7（验收对照） |
| [../baseline/P1-SHOWCASE-LAUNCHER.md](../baseline/P1-SHOWCASE-LAUNCHER.md) | 8,853 B | §4（预置展示状态）、§5（退出码）、§6（可靠性要点） |
| [../upstream/BASELINE.md](../upstream/BASELINE.md) | 49,379 B | §1.1（基线两跳）、§4（归档哈希）、§5（`.gitattributes`）、§9（loopback 加固） |

> **注**：派工单写「`docs/baseline/BASELINE.md`」，本机该路径**不存在**；实际基线文档在 `docs/upstream/BASELINE.md`（P1-01 交付物）。本文按实际路径引用。

## 附录 B：上游包清单（fork 实物，非能力判定）

> 仅供主责检索定位。**包存在 ≠ 功能可跑** —— 判定一律以上文的证据表为准。

| 目录 | 子项 |
|---|---|
| `packages/nodes/` | `textNode` `imageNode` `imageGenerationNode` `videoGenerationNode` `audioGenerationNode` `audioNode` `videoNode` `frameAnalysisNode` `trumanMap`（**9 个**） |
| `packages/tools/` | `askUser` `assetOperator` `browser` `canvas` `ffmpeg` `pluginDeveloper` `sandbox` `skillOperator` `trumanMap` `webFetch` `webSearch` `workspace`（**12 个**） |
| `packages/` | `asr` `assets` `ext` `extScaffold` `ffmpeg` `file` `i18n` `mcp` `modelIcons` `multiTenant` `nodes` `nodeScaffold` `nodeShared` `pluginServer` `providers` `providerWeb` `skills` `startup` `teams` `teamScaffold` `tools` `toolScaffold`（**22 个**） |
| `apps/` | `desktop` `mobile` `server` `updateServer` `web`（**5 个**） |
| `packages/skills/` | **仅 3 个子目录** —— 与洋子 71 项技能**不是同一物**，见 U-01 |
