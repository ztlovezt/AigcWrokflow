# P1-08 上游多租户包边界核查

> **任务**：P1-08（上游多租户包边界核查）
> **owner**：安全/权利 owner（asset-rights）
> **验收标准**（执行计划 §4.2 原文）：「确认 auth/db/gateway/billing 范围；判断与 Django 的重叠与缺口」
> → 交付物验收：「**明确『可继承的』 vs 『必须由 Django 承担』的清单**」
> **上游取证基线**：`HBAI-Ltd/Toonflow-app` @ `2112d7cd65374d11ce67f64790705618c261f597`
> **本文性质**：**边界文档**。不含实现代码，不改 `platform/`，不改 `toonflow/`。

---

## 0. 结论速览

> **上游 `packages/multiTenant/` 与 Django 平台是「两个正交的东西」，不是两套同类实现。**
>
> 上游做的是**「谁可以用、可以用多少、付多少」**（账号 / 配额 / 定价 / 密钥 / 多租户）；
> Django 做的是**「做了什么、依据是什么、谁批准的、证据在哪」**（Run / Artifact / Decision / Attempt / 证据链 / 审批 / 频次 / 熔断 / 资产血缘）。
>
> 二者**唯一的真实交集是「成本与额度」**（上游 wallet vs Django `quota_model.budget_quota`），
> 且两者口径不同、**不可互相替代**（详见 §4.3）。

| 判定类别 | 条目数 | 说明 |
| --- | ---: | --- |
| **① 已有等价物**（Django 侧已有同等或更强能力） | **0** | ⚠️ **本项为空** —— 逐项核对 30 项后**没有一条**是「Django 已有等价物且上游不必继承」。原因见 §4.4 |
| **② 需适配**（两边都有，需桥接/对齐） | **6** | 模型路由、密钥、来源映射、模型目录、成本/预算口径、执行编排 |
| **③ 必须由 Django 承担**（上游**不**承担，且不可继承） | **11** | 证据链、outbox、状态机、审批锁稿、决策预算、产物血缘、资产哈希、频次、熔断、台账、能力声明 |
| **④ 上游独有、Django 无** | **12** | 账号体系、自助注册、钱包、定价模型、密钥管理、来源映射、多租户运行时、管理后台、用户端、Web 会话、双后端数据源、开关语义 |
| ⛔ 不在本文范围 | **1** | 画布/节点/工具框架（D17 专项，与 multiTenant 无交集） |

> **判定表共 30 条**，逐项见 §4.2。

| 关键结论 | |
| --- | --- |
| 上游 multiTenant 在**关闭态**下仍会**加载** | `mode.ts` / `runtime.ts` / `index.ts` / `management.ts` / `gateway.ts` 5 个模块；**且 `db/index.ts` 的 `openDatabase()` 会在 `create=true` 时创建目录与 SQLite 文件** |
| 上游 multiTenant 在关闭态下仍会**产生副作用** | ⚠️ **会**：管理面端点（`billing/credit`、`users/create`、`enabled`、`registration`）**不受 `isEnabled()` 约束** → 见 §5.3 |
| Django 侧**完全缺失**的能力 | **账号/用户/租户/钱包/支付/订单模型**（`models.py` 9 个模型类中**无一个**是账号类）；**密钥管理模块**（`settings.py` 只有 `SECRET_KEY` 环境变量兜底） |
| D17 影响 | 上游 fork **自带 VueFlow 画布** —— 与 multiTenant **无关**，不在本文范围（另见 D17 专项） |

---

## 1. 来源标记与取证方法

### 1.1 来源标记

| 标记 | 含义 |
| --- | --- |
| `[U]` | 上游 `HBAI-Ltd/Toonflow-app` 固定提交 `2112d7cd65374d11ce67f64790705618c261f597` |
| `[实物]` | 本机工作区/本地 checkout 的实际观察 |
| `[R]` | 评审报告 `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` |
| `[A]` | 执行计划 `AI影视创作工作流_架构与移植落地执行计划.md` |

### 1.2 上游引用 URL 约定

```
https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/<path>#L<行号>
```

本文用缩写 `⟨path⟩#L<行号>`，完整前缀同上。

### 1.3 取证覆盖度（两阶段均已完成）

**阶段一 —— 远程静态盘点（contents API，base64）**

| 项 | 值 |
| --- | --- |
| 枚举方式 | GitHub **tree API（recursive）**，全仓 **3249 条目**，`truncated: false`（未截断）`[U]` |
| `packages/multiTenant/` 规模 | **9 个子包 / 48 个文件**（含 7 个 `tsconfig.json`）`[U]` |
| 取回全文 | **37 个内容文件**（`package.json`/`tsconfig.json` 另计）`[U]` |
| 取回途径 | `contents API` + base64 解码（实测 400–600 ms；`raw.githubusercontent.com` 本机 22–30 s 且常超时） |

**阶段二 —— 本地 checkout 实物核对（`toonflow/` 已就绪）**

| 项 | 值 | 结果 |
| --- | --- | --- |
| 依赖信号 | `toonflow/.git` 出现 | ✅ 已就绪 |
| 本地 HEAD | `2112d7cd65374d11ce67f64790705618c261f597` | ✅ **与期望提交完全一致** `[实物]` |
| `packages/multiTenant/` | 48 个文件全部就位 | ✅ `[实物]` |
| `apps/server/src/utils/multiTenant/` | 9 个文件全部就位（`context/gateway/index/management/mode/modelAdapters/providerAdapters/runtime/settings`） | ✅ `[实物]` |
| **远程 vs 本地逐文件比对** | 37 个内容文件 | ✅ **SAME = 37，DIFF = 0，MISSING = 0** —— **本地 checkout 与远程固定提交内容完全一致** `[实物]` |

> **结论**：阶段一的远程取证**可被本地 checkout 独立复核**，两者零差异。
> 本文所有 `[U]` 引用均同时具备「远程 URL」与「本地路径」双重可核对性。

**关于本地 checkout 后续变动** `[实物]`

本文撰写期间，基线 owner 把本地 `toonflow/` 推进到新提交 `e3eedadf`
（`chore(fork): 固定行尾策略，保证 bun.lock/patches/LICENSE 归档哈希可复现`）。
经核对：

| 核对项 | 结果 |
| --- | --- |
| `git diff 2112d7cd..e3eedadf -- packages/multiTenant apps/server/src/utils/multiTenant apps/server/src/routes/multiTenant` | **输出为空** —— multiTenant **相对基线零变更** |
| `mode.ts#L5`（`isEnabled()` 真相） | 仍为 `=== true` 严格比较 ✅ |
| `index.ts#L42` / `#L142`（两处 `isEnabled()` 检查点） | 仍成立 ✅ |

> **即**：基线 owner 的新提交**只动行尾策略**，不触及 multiTenant。
> 本文的全部 `[U]` 引用**在新 HEAD 下依然成立**。

---

## 2. 上游能力盘点（逐包）

> 每个子包给出：职责 / 对外导出 / 依赖 / 数据存储 / 鉴权模型 / 网络行为 / **与 Django 平台的边界**。
> **依赖图**（由 `package.json` 的 `workspace:*` 依赖推出）`[U]`：

```
auth ──────────────┐
                   ├──> db ──> (@toonflow/file, drizzle-orm, mysql2)
billing ──> models ┘        ↑
   │             │          │
   └──> models ──┴──> db    └──> sourceMapping ──> db
              │
gateway ──> models + billing
```

### 2.1 `auth/` —— 账号与会话

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 超管初始化、登录/登出、**自注册**、用户 CRUD、密码重置、Web 会话、用户设置读写 | `[U]` `⟨packages/multiTenant/auth/index.ts⟩` |
| **对外导出** | `createMultiTenant` + 19 个方法：`setup` `login` `logout` `authorize` `register` `listUsers` `createUser` `setUserDisabled` `resetUserPassword` `loginWeb` `authenticateWeb` `loginHostWeb` `readUserSettings` `writeUserSettings` `logoutWeb` `isConfigured` `getRegistrationEnabled` `setRegistrationEnabled` | `[U]` `⟨packages/multiTenant/auth/index.ts⟩#L71-L283` |
| **依赖** | `@toonflow/multi-tenant-db`、`zod@^4.6.2`（**无原生依赖**） | `[U]` `⟨packages/multiTenant/auth/package.json⟩#L8-L11` |
| **数据存储** | `multiTenant` SQLite/MySQL：`multiTenantAdmin` / `multiTenantUser` / `multiTenantWebSession` | `[U]` `⟨packages/multiTenant/db/schema.ts⟩` |
| **鉴权模型** | `argon2id` 密码哈希（`Bun.password.hash`）+ SHA-256 token + `timingSafeEqual` 常量时间比较；会话 8 小时过期；5 次失败锁 60 秒；**单一超管会话**（重新登录替换旧会话） | `[U]` `⟨packages/multiTenant/auth/index.ts⟩#L51` `#L61` `#L120-L131` `#L142` |
| **网络行为** | **无出网** | `[U]` |
| **与 Django 的边界** | 🚫 **完全不重叠**。Django 侧**无任何账号模型**（`models.py` 9 个模型类：`Run` `NodeTask` `Artifact` `LedgerEntry` `Decision` `Asset` `ExecutionAttempt` `Outbox` `CircuitBreaker`，**无 `User`/`Account`/`Tenant`**）`[实物]` `⟨platform/core/models.py⟩#L9-L479` |

### 2.2 `db/` —— 数据层（双后端）

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 数据源配置解析、SQLite/MySQL 双后端连接、表初始化、计费表读写 | `[U]` `⟨packages/multiTenant/db/index.ts⟩` |
| **对外导出** | `openDatabase(dataDirectory, create)` + 13 个类型 + `dataSourceSchema` | `[U]` `⟨packages/multiTenant/db/index.ts⟩#L6-L18` |
| **依赖** | `@toonflow/file`、`drizzle-orm@^0.45.4`、`mysql2@^3.24.6`、`zod@^4.6.2` | `[U]` `⟨packages/multiTenant/db/package.json⟩#L8-L13` |
| **数据存储** | `dataSource.json`（provider 判别：`sqlite`/`mysql`）+ `multiTenant.sqlite`；**表**：`multiTenantAdmin` `multiTenantUser` `multiTenantWebSession` `multiTenantWallet` `multiTenantBillingLedger` `multiTenantSourceMapping` `multiTenantModelRouting` | `[U]` `⟨packages/multiTenant/db/schema.ts⟩#L104-L146` |
| **鉴权模型** | 无（纯数据层）；**文件级安全**：`dataSource.json` 与 SQLite 文件 `0600`、目录 `0700`；拒绝符号链接；SQLite 文件必须位于多租户目录内（`realpath` 校验） | `[U]` `⟨packages/multiTenant/db/index.ts⟩#L21` `#L30` `#L36` `#L50-L56` |
| **网络行为** | MySQL 后端**会连数据库**（非出网 HTTP） | `[U]` `⟨packages/multiTenant/db/index.ts⟩#L44-L47` |
| **与 Django 的边界** | 🔀 **需适配（数据层不继承）**。Django 用 **ORM + 迁移**（`platform/core/migrations/`），上游用 **drizzle-orm + 运行时建表**。**两套 schema 不共库、不共表** |

### 2.3 `models/` —— 定价、密钥、模型路由

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 模型路由 schema 与持久化、定价计算、**密钥加解密**、供应商配置 | `[U]` `⟨packages/multiTenant/models/index.ts⟩` |
| **对外导出** | `createModelRouting`（10 方法）、`createModelSecret`（`seal`/`open`）、`calculateModelPrice`、`getPublicModelId`、11 个 schema | `[U]` `⟨packages/multiTenant/models/index.ts⟩#L8-L10` `#L58-L99` |
| **依赖** | `@toonflow/file`、`@toonflow/multi-tenant-db`、`zod` | `[U]` `⟨packages/multiTenant/models/package.json⟩#L8-L15` |
| **数据存储** | `multiTenantModelRouting`（单条 JSON：`routes` + `cloudCipher` + `providerCipher` + `revision`）；密文存库、密钥存文件/环境变量 | `[U]` `⟨packages/multiTenant/models/index.ts⟩#L13-L14` `#L75` `#L88` |
| **鉴权模型** | 无（数据层）；**密钥保护**：`AES-256-GCM`，12 字节 IV，AAD = `toonflow:multiTenant:models:{purpose}:v1`；purpose ∈ `cloud`/`execution`/`providers` | `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L72` `#L88` `#L12` |
| **网络行为** | 无出网 | `[U]` |
| **与 Django 的边界** | 🔀 **需适配**。Django 侧**无密钥管理模块** —— `platform/core/` 下**无任何 secret/key/credential 模块**；`settings.py` 只有 `SECRET_KEY = os.environ.get("PIPELINE_SECRET", "m1-dev-only-not-for-prod")`（**带开发兜底默认值**）`[实物]` `⟨platform/config/settings.py⟩#L14` |

### 2.4 `billing/` —— 计费与钱包

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 余额查询、**充值**、预占、结算、释放 | `[U]` `⟨packages/multiTenant/billing/index.ts⟩` |
| **对外导出** | `createBilling`（8 方法）+ 3 个 schema + 11 个类型 | `[U]` `⟨packages/multiTenant/billing/index.ts⟩#L11-L12` `#L141-L246` |
| **依赖** | `@toonflow/multi-tenant-db`、`@toonflow/multi-tenant-models`、`zod` | `[U]` `⟨packages/multiTenant/billing/package.json⟩#L11-L15` |
| **数据存储** | `multiTenantWallet`（`balanceMicros`/`reservedMicros`）+ `multiTenantBillingLedger`（`kind`=credit/model，`status`=reserved/settled/released） | `[U]` `⟨packages/multiTenant/db/schema.ts⟩#L104-L146` |
| **鉴权模型** | 无（数据层）；**金额精度**：micros（百万分之一）整数运算，`BigInt` 防溢出 | `[U]` `⟨packages/multiTenant/billing/index.ts⟩#L44-L59` |
| **网络行为** | 无出网；**无支付服务商**（全包搜 `stripe`/`alipay`/`wechatpay`/`paypal`/`paddle`/`webhook`/`checkout` 零命中）`[U]` |
| **与 Django 的边界** | 🔀 **需适配**。Django 侧**无 Wallet/Payment/Order 模型**，但**有预算口径** `quota_model.budget_quota`（美元/月 + GPU-min/日）——**语义不同**，详见 §4.3 |

### 2.5 `gateway/` —— 模型网关与计费编排

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 路由解析、供应商解析、**预占→执行→结算/释放**编排、模型目录 | `[U]` `⟨packages/multiTenant/gateway/index.ts⟩` |
| **对外导出** | `createModelGateway` + 11 个类型（`ModelGatewayOptions` 含 `enabled(): boolean`） | `[U]` `⟨packages/multiTenant/gateway/types.ts⟩#L57-L71` |
| **依赖** | `@toonflow/multi-tenant-models`、`@toonflow/multi-tenant-billing`、`zod` | `[U]` `⟨packages/multiTenant/gateway/package.json⟩#L11-L15` |
| **数据存储** | 间接经 billing 写库 | `[U]` `⟨packages/multiTenant/gateway/index.ts⟩#L74` |
| **鉴权模型** | ✅ **已有开关钩子**：`enabled(): boolean` → `if (!options.enabled()) fail("多租户模型路由尚未开启", 403)` | `[U]` `⟨packages/multiTenant/gateway/types.ts⟩#L58` `⟨packages/multiTenant/gateway/index.ts⟩#L81` |
| **网络行为** | 间接触发 `options.cloud.load(...)`（由服务端注入具体实现） | `[U]` `⟨packages/multiTenant/gateway/types.ts⟩#L63` |
| **与 Django 的边界** | 🔀 **需适配（模型路由配置结构）**。路由 schema（`publicId`/`label`/`type`/`target`/`providerId`/`upstreamModelId`/`salePrice`/`costPrice`/`enabled`）**形态可继承**，但 Django 侧**无对应模型** —— 需落为 Django 侧的「配方/能力档案」或独立配置表 |

### 2.6 `sourceMapping/` —— 来源映射

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | **四类资源来源的目标映射**（models / providers / plugins / community → `backend` \| `toonflowCloud`）+ 乐观锁 revision | `[U]` `⟨packages/multiTenant/sourceMapping/config.ts⟩` |
| **对外导出** | `createSourceMapping`（`read`/`save`）+ 3 个 schema + 3 个类型 | `[U]` `⟨packages/multiTenant/sourceMapping/index.ts⟩` |
| **依赖** | `@toonflow/multi-tenant-db`、`zod` | `[U]` `⟨packages/multiTenant/sourceMapping/package.json⟩` |
| **数据存储** | `multiTenantSourceMapping`（单条 JSON + revision） | `[U]` `⟨packages/multiTenant/db/schema.ts⟩` |
| **鉴权模型** | 无 | `[U]` |
| **网络行为** | 无出网 | `[U]` |
| **与 Django 的边界** | 🔀 **需适配**。Django 侧**有类似概念但不同层**：`source_ref.py` / `platform/config/schemas/source-ref.schema.json` 管的是**单个来源的可追溯引用**；上游管的是**「资源类型 → 走哪个后端」的路由决策**。**二者不是同一件事** |

### 2.7 `adminWeb/` —— 管理后台前端

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 8 个管理页：总览 / 用户管理 / 供应商管理 / 数据源映射 / 模型路由 / 价格配置 / 系统配置 | `[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13` |
| **对外导出** | `index.vue`（默认导出）+ `routes.ts`（`adminRoutes`） | `[U]` `⟨packages/multiTenant/adminWeb/package.json⟩#L6-L9` |
| **依赖** | `@toonflow/i18n`、`@toonflow/multi-tenant-billing`、`@toonflow/multi-tenant-models`、`@toonflow/multi-tenant-source-mapping`、`@toonflow/provider-web`；peer: `vue@^3.5.42`、`vue-router@^5.3.1`、`element-plus@^2.14.5`、`@tabler/icons-vue` | `[U]` `⟨packages/multiTenant/adminWeb/package.json⟩#L13-L25` |
| **数据存储** | 无（前端） | `[U]` |
| **鉴权模型** | 前端**不做**鉴权，只透传 `request` 回调；`enabled` prop 贯穿各页 | `[U]` `⟨packages/multiTenant/adminWeb/index.vue⟩#L95` `#L146-L147` |
| **网络行为** | 全部经 `props.request(...)` 走调用方注入的客户端 | `[U]` |
| **与 Django 的边界** | 🔀 **仅形态参考**。管理后台的**界面形态**（侧边栏 + 表格 + 抽屉编辑）可参考；**其管理对象**（用户、钱包、定价、密钥、来源映射）在 Django 侧**不存在**，故后台页面**不可原样继承** |

### 2.8 `userWeb/` —— 用户端前端

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **职责** | 登录/注册表单 + 账户页（余额与账目**只读**展示） | `[U]` `⟨packages/multiTenant/userWeb/index.vue⟩` `⟨packages/multiTenant/userWeb/account.vue⟩` |
| **对外导出** | `index.vue`、`account.vue`、`types.ts`（`UserSession`） | `[U] `⟨packages/multiTenant/userWeb/package.json⟩#L6` |
| **依赖** | `@toonflow/i18n`、`@toonflow/multi-tenant-billing`；peer: `vue`、`element-plus` | `[U]` `⟨packages/multiTenant/userWeb/package.json⟩#L8-L9` |
| **数据存储** | 无（前端） | `[U]` |
| **鉴权模型** | 前端 `registrationEnabled` 三重守卫（`v-if` / `switchMode` / `submit`）；**无购买按钮** | `[U] `⟨packages/multiTenant/userWeb/index.vue⟩#L28-L30` `#L79` `#L93` |
| **网络行为** | 经 `props.request`；`POST /api/multiTenant/user/${mode}` | `[U] `⟨packages/multiTenant/userWeb/index.vue⟩#L119` |
| **与 Django 的边界** | 🔀 **仅形态参考**。D13 下本地单人，**用户端登录/注册界面本身不需要**；且 `userWeb` 依赖的 `multi-tenant-billing` 在关闭态下不可用 |

### 2.9 第 9 个子包：无独立 manifest 的 `multiTenant` 根

| 维度 | 内容 | 证据 |
| --- | --- | --- |
| **事实** | `packages/multiTenant/` **没有根 `package.json`** —— contents API 返回 **404** `[U]` |
| **含义** | multiTenant **不是一个可整体安装的 workspace 包**，而是 **9 个彼此独立的私有包**（`"private": true`，`"version": "0.0.0"`）`[U]` |
| **对 fork 的影响** | ✅ **逐包引入即可**，不需要整体安装；也意味着**没有「一键禁用整个 multiTenant」的开关** —— 必须逐包/逐端点控制（这正是 P0-05 规格要补的路由组级闸门） |

---

## 3. Django 侧实际能力盘点（只读核对）

> 本节所有条目**逐行核对自本机源码**，标注具体行号。**未修改任何文件**。

### 3.1 数据模型（9 个）

| 模型 | 关键字段与约束 | 定位 |
| --- | --- | --- |
| `Run` | `stage`(P0–P6) / `status`(PENDING·RUNNING·GATE_REVIEW·DONE·FAILED·**VOID**) / `current_node` / `params` / `pipeline_key`+`pipeline_version`+`definition_snapshot` / `orchestration`（含 `db_default={}`） | 一次流水线运行 `[实物]` `⟨platform/core/models.py⟩#L9-L50` |
| `NodeTask` | `run` FK(CASCADE) / `node_key` / `status`(7 态) / `adapter` / `attended` / `input_artifacts`·`output_artifacts` / `progress` / `reason_code`·`reason_text` / `cool_until`；**`unique_together("run","node_key")`** | 节点任务 `[实物]` `#L53-L88` |
| `Artifact` | `run` FK(CASCADE) / `node_task` FK(SET_NULL, **可空**) / `type` / `path` / **`asset_key`**(db_index) / `schema_version` / **`checksum`** / `material_class`(public·own·client) / `status`(draft·ok·partial) / `scoring_path` / `meta`；**`unique_together("run","type","path")`** | 产物登记 `[实物]` `#L91-L125` |
| `LedgerEntry` | `task_id` / `phase`(**intent**·**receipt**·**void**) / `date`·`platform`·`mode`·`query`·`count`·`minutes` / `purpose`·`path`·`account`·`desensitize`·`anomaly`·`operator`·`note` / `run` FK(SET_NULL,可空) / **`violation`**；**`unique_together("task_id","phase")`** | 采集台账双段 `[实物]` `#L128-L168` |
| `Decision` | `gate`(N1·N2·N3·N4·N5·N6·L0·**N4.5**·CAL) / `target_type`(breakdown·plan·qa·assembly·release·analysis·capability) / `target_hash` / `verdict`(approve·partial·revise·reject) / `reason`·`operator`·`at` / `supersedes_hash` / `decision_budget_index` / `legacy` / **`review_evidence`** / `batch` / `per_finding_decisions`；索引 `(gate,target_hash)`；**`save()` 强制 schema 校验（fail-closed）** | 人工批准记录 `[实物]` `#L171-L297` |
| `Asset` | `asset_id`(unique) / `asset_type`(product·character·scene·prop) / `path` / `views` / `rendering` / `immutable`·`mutable` / `source` / `moderation` / **`content_sha256`** / `material_class` / **`run` FK(CASCADE, null=True, 可空)** | 资产登记 `[实物]` `#L300-L369` |
| `ExecutionAttempt` | `run` FK / `node_key`·`node` FK / **`plan_hash`** / `attempt_no` / `state`(9 态含 RECONCILE_REQUIRED) / `job_key`·`request_key`(db_index) / `code_hash`·`config_hash`·`payload_hash` / `external_id` / `lease_owner`·`lease_expires_at`·**`fencing_token`** / `pid`·`log_path`·`exit_code`·`error`·`heal` | 执行尝试 `[实物]` `#L372-L424` |
| `Outbox` | **`job_key`(unique)** / `node_key`·`node` FK / `run` FK / `plan_hash` / `attempt_no` / `state`(PENDING·DISPATCHED·SKIPPED·FAILED) / `dispatched_at`·`attempts`·`last_error` | 事务性 outbox `[实物]` `#L427-L457` |
| `CircuitBreaker` | `platform` / `month_bucket` / `fail_count` / `state`(ok·cooldown·quarantined) / `cool_until`；**`unique_together("platform","month_bucket")`** | 熔断计数 `[实物]` `#L460-L479` |

> **两个已知事实的实物确认**：
> - ✅ **`Decision` 无 Run 外键、无「唯一当前锁」** —— 字段表中**确无** `run` FK，**确无** `unique`/`unique_together` 约束（只有 `indexes = [Index(fields=["gate","target_hash"])]`）`[实物]` `⟨platform/core/models.py⟩#L228-L230`
> - ✅ **`Asset.run` 可空** —— `run = models.ForeignKey(Run, ..., null=True, blank=True)` `[实物]` `⟨platform/core/models.py⟩#L345-L346`

### 3.2 状态机（8 态 15 迁移）

`[实物]` `⟨platform/core/statemachine.py⟩#L16-L33`：

```
PENDING     ──start_ok──> RUNNING      ──success──> DONE
   │  ↑                     │  │              │  ↑
   │  └──resolved──> BLOCKED │  └──error──> FAILED  │
   │                        │  │                    │
   │                        │  └──need_human──> AWAIT_HUMAN
   │                        │                        │
   │                        │        approve/partial ─┘ (→DONE)
   │                        │        revise ──> RUNNING
   │                        │        reject  ──> FAILED
   │                        │        rerun  ──> PENDING
   │              fuse ──> COOLDOWN ──thaw──> PENDING
   │                        └──refail──> QUARANTINED ──month_thaw──> PENDING
   └── rerun ──> PENDING (from DONE)
```

- **8 态**：`PENDING` `RUNNING` `BLOCKED` `AWAIT_HUMAN` `COOLDOWN` `QUARANTINED` `FAILED` `DONE` `[实物]` `#L16-L33`
- **单一入口** `transition(task, event, *, reason_code, reason_text)`，越界抛 `InvalidTransition` `[实物]` `#L43-L47`
- **迁移守卫**：`revise`/`reject` 必须带 `reason_text`；`start_fail` 必须带 `reason_code`；`fuse` 的 `reason_code` 必须 ∈ `{captcha, login_expired, empty_data}` `[实物]` `#L50-L58`
- **熔断联动**：`fuse` 委托 `compliance.breaker_on_fail()`，决定进 `COOLDOWN` 还是 `QUARANTINED` `[实物]` `#L81-L89`
- **Run 状态同步** `sync_run_status()`：任一节点 BLOCKED/FAILED → Run 保持 RUNNING；全链 DONE → Run=DONE `[实物]` `#L101-L130`

### 3.3 PipelineDefinition 与决策预算

`[实物]` `⟨platform/core/pipeline_definition.py⟩`：

| 项 | 值 | 行号 |
| --- | --- | --- |
| `MAX_HUMAN_GATES` | **6** | `#L31` |
| 闸门 kind | `HUMAN="human"` / `MACHINE="machine"` | `#L34-L35` |
| 加载契约 | `config/pipelines/<key>.json` + schema 校验，**非法即抛**（fail-closed） | `#L59-L88` |
| 一致性校验 | 节点键唯一、依赖可解析、闸门已登记、**人工闸门 ≤ 6** | `#L90-L118` |
| `definition_sha256` | 规范化哈希，**参与 ExecutionPlan 哈希** → 「用哪版定义跑的」永远可追 | `#L158-L161` |
| `decision_budget()` | 返回 `human_gates` / `count` / `max` / `exceeded` / `machine_gates` | `#L164-L173` |

### 3.4 decision.schema.json（固定枚举）

`[实物]` `⟨config/schemas/decision.schema.json⟩`：

| 项 | 值 | 行号 |
| --- | --- | --- |
| `required` | `["schema","gate","target_type","target_hash","verdict","operator","at"]` —— **`review_evidence` 不在 required 内** | `#L6` |
| `gate` 枚举 | `N1` `N2` `N3` `N4` `N5` `N6` `L0` `N4.5` `CAL` | `#L10` |
| `target_type` 枚举 | `breakdown` `plan` `qa` `assembly` `release` `analysis` `capability` | `#L11` |
| `verdict` 枚举 | `approve` `partial` `revise` `reject` | `#L14` |
| `review_evidence` | `anyOf` **三种互斥形态**：`frames_sampled`(minItems 1) / `reviewed_objects`(minItems 1) / `artifacts` | `#L25-L87` |
| 语义说明 | 「**按闸门分三种口径**……缺失即『形式批准』，不计入有效决策」 | `#L27` |

> ⚠️ **与 `Decision.is_formal_only` 的对应**：`models.py` 按闸门分流校验形态
> （N1 → `frames_sampled`；N2/N3/N5/N6 → `reviewed_objects`；N4.5 → `reviewed_findings`/`artifacts`）`[实物]` `⟨platform/core/models.py⟩#L270-L294`。
> **`review_evidence` 不在 schema 的 `required` 里**，但**在 `models.py#save()` 里 fail-closed 校验**——即「schema 宽松 + 模型层严格」的双层设计。

### 3.5 compliance.py —— 频次与熔断（**不是计费**）

`[实物]` `⟨platform/core/compliance.py⟩#L1-L5` 模块 docstring 明确：

> 「compliance：频次引擎 + 熔断计数（方案 §5.2 规则 2 的单一真相源，§9.2.6 约定 3）。
> - 频次数据来源：台账 CSV（读校验，约定 2）+ ledger_entry 表（库内登记），两边合并计数。
> - 熔断：circuit_breaker 表，支持注入式伪造（B3 验收用例）。」

| 项 | 内容 | 证据 |
| --- | --- | --- |
| 频次口径 | 合并 CSV 台账 + `LedgerEntry` 表；**平台名归一**（`xiaohongshu`→`xhs`） | `[实物]` `#L17-L22` `#L38-L46` |
| **void 行不计入频次** | 「没采集就不该占周额度」 | `[实物]` `#L49-L53` |
| 熔断 | `CircuitBreaker` 表；`BREAKER_COOLDOWN_HOURS=48`、`BREAKER_MONTH_MAX_FAILS=2` | `[实物]` `⟨platform/config/settings.py⟩#L92-L93` |
| ⚠️ **与计费的边界** | **这是「采集频次」（平台侧配额红线），不是「计费/余额」**。Django 侧的**成本口径另在** `quota_model.py` | `[实物]` `⟨platform/core/quota_model.py⟩#L1-L17` |

### 3.6 quota_model.py —— 两类配额（**这是 Django 侧真正的「额度」机制**）

`[实物]` `⟨platform/core/quota_model.py⟩#L1-L17` docstring：

> 「**配额模型泛化（频次型 + 预算型）· P2**。
> T1–T4 是**采集**任务，红线是「每周 ≤3 次 / 间隔 ≥24h」（`compliance.check_frequency`）。
> T5 是**复刻**任务——B 站**没有周配额红线**，拿采集频次去卡它既无依据也挡不住真正的成本
> （本地 ComfyUI 出片吃 GPU，2K 成片吃钱）。所以配额模型必须从「一种」泛化成「两种」」

| 类型 | 口径 | 谁用 | 行号 |
| --- | --- | --- | --- |
| `frequency` | 次/周 + 间隔 + 单次条数/时长上限 | T1–T4（采集） | `#L26` `#L76` |
| `budget` | **美元/月 + GPU-min/日** | T5（复刻） | `#L27` `#L135` |
| 轨道 | `LANE_COLLECT="C"` / `LANE_REMAKE="R"` | 任务卡须明示所属轨道 | `#L30-L31` |

`budget_quota()` 实现 `[实物]` `#L135-L175`：

| 项 | 数据来源 | 行号 |
| --- | --- | --- |
| GPU 分钟 | `ExecutionAttempt` 中 `node_key="R5"` 的实际 `started_at`→`finished_at` 时长 | `#L97-L114` |
| 美元支出 | `Artifact(type="plan").meta.plan.cost_estimate.paid_usd`，按月 bucket 汇总 | `#L116-L133` |
| 阻断/预警 | ≥100% → `blocks`；≥80% → `warns`；**`frequency_applied: False`**（T5 不套采集频次） | `#L137-L166` |

> 🔑 **这是与上游 billing 最接近、但语义不同的一处** —— 详见 §4.3。

### 3.7 ledger.py / asset_registry.py / recipe_capability.py

| 模块 | 核心能力 | 关键行号 |
| --- | --- | --- |
| `ledger.py` | N0 事前登记（`register_intent`）/ N8 事后闭环（`close_receipt`）/ N8 作废闭环（`close_void`）/ **按 Run 关联判定**（`has_intent_for_run`，避免 task_id 写法歧义）/ 登记即回写（`_sync_run_task_id`） | `[实物]` `⟨platform/core/ledger.py⟩#L81` `#L135` `#L188` `#L251` `#L256` `#L267` |
| `asset_registry.py` | 全文件流式 SHA256（`file_sha256`）/ `register` / **出网纪律**（`egress_of`·`egress_allowed`·`require_egress`，客户素材默认不出网）/ `bindings_for`（缺 asset_id 一律拒绝）/ `publish_to_comfyui_input` | `[实物]` `⟨platform/core/asset_registry.py⟩#L66` `#L90` `#L192` `#L200` `#L209` `#L257` `#L355` |
| `recipe_capability.py` | 配方能力声明读写 / **三条硬纪律**（依赖装不上→结论不成立；偏差超阈值→写 unsupported；写清单须同步 `recipe_version`）/ `capability_view` 对外视图 | `[实物]` `⟨platform/core/recipe_capability.py⟩#L29` `#L33` `#L43` `#L50` `#L93` `#L206` `#L308` `#L382` |

### 3.8 Django 侧**不存在**的能力（缺口）

| 缺口 | 核对方法 | 结论 |
| --- | --- | --- |
| **账号 / 用户 / 租户模型** | `models.py` 全文搜 `class User|Account|Tenant` → **零命中** | 🚫 **完全缺失** `[实物]` |
| **钱包 / 支付 / 订单 / 订阅模型** | 搜 `class Wallet|Payment|Order|Subscription|Invoice` → **零命中** | 🚫 **完全缺失** `[实物]` |
| **密钥管理模块** | `platform/core/` 下无 `secret`/`key`/`credential` 模块；`settings.py` 仅 `SECRET_KEY = os.environ.get("PIPELINE_SECRET", "m1-dev-only-not-for-prod")` | 🚫 **仅有环境变量兜底，无加解密/隔离/轮换** `[实物]` `⟨platform/config/settings.py⟩#L14` |
| **对象级权限模型** | Django 侧有 `Decision`/`operator`/`review_evidence`，但**无「某用户能否访问某对象」的 ACL 表** | 🚫 **缺失** `[实物]` |

---

## 4. 重叠 / 缺口逐项对照（**核心产出**）

### 4.1 判定口径

| 类别 | 定义 |
| --- | --- |
| **① 已有等价物** | Django 侧**已有同等或更强**的能力；上游该能力**不必继承** |
| **② 需适配** | 两边都有，但**形态/口径不同**，需桥接或对齐 |
| **③ 必须由 Django 承担** | 上游**不**承担、且**不可继承**（证据链/审批/血缘/合规） |
| **④ 上游独有、Django 无** | Django 侧**没有**；需判断在 D13（loopback 单人）下**是否需要** |

### 4.2 逐项判定表（30 项）

| # | 能力 | 上游 | Django | 判定 | 依据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 账号/用户体系 | ✅ `auth/` | ❌ 无 | **④** | `⟨packages/multiTenant/auth/index.ts⟩#L71-L283` vs `models.py` 无 `User` 类 `[实物]` |
| 2 | 自助注册 | ✅ `register()` | ❌ 无 | **④** | `⟨packages/multiTenant/auth/index.ts⟩#L152-L163` |
| 3 | 钱包/余额 | ✅ `multiTenantWallet` | ❌ 无 | **④** | `⟨packages/multiTenant/db/schema.ts⟩#L104-L117` |
| 4 | 计费账本（credit/model） | ✅ `multiTenantBillingLedger` | ⚠️ 只有 `Artifact(meta.plan.cost_estimate)` | **④**（部分） | `⟨packages/multiTenant/db/schema.ts⟩#L118-L146` vs `⟨platform/core/quota_model.py⟩#L116-L133` |
| 5 | 定价模型（3 种计价模式） | ✅ `models/pricing.ts` | ❌ 无 | **④** | `⟨packages/multiTenant/models/pricing.ts⟩#L42-L61` |
| 6 | 模型路由配置 | ✅ `models/` | ⚠️ `recipe_capability` 管能力声明，不管路由 | **②** | `⟨packages/multiTenant/models/config.ts⟩#L20-L34` vs `⟨platform/core/recipe_capability.py⟩#L382` |
| 7 | 供应商配置 + 密钥加密 | ✅ `models/secret.ts` AES-256-GCM | ❌ 无密钥模块 | **②**（形态可继承，落库需 Django 侧设计） | `⟨packages/multiTenant/models/secret.ts⟩#L67-L93` vs `⟨platform/config/settings.py⟩#L14` |
| 8 | 来源映射（资源→后端路由） | ✅ `sourceMapping/` | ⚠️ `source_ref.py` 是**单来源可追溯引用**，不同层 | **②** | `⟨packages/multiTenant/sourceMapping/config.ts⟩#L5-L10` vs `⟨config/schemas/source-ref.schema.json⟩` |
| 9 | 多租户运行时（端口 10888） | ✅ `runtime.ts` | ❌ 无 | **④** | `⟨apps/server/src/utils/multiTenant/runtime.ts⟩#L58-L82` |
| 10 | 管理后台 UI | ✅ `adminWeb/` | ❌ 无管理后台 | **④**（仅形态参考） | `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13` |
| 11 | 用户端登录/注册 UI | ✅ `userWeb/` | ❌ 无 | **④**（D13 下不需要） | `⟨packages/multiTenant/userWeb/index.vue⟩#L1-L42` |
| 12 | 模型目录/可用模型 | ✅ `gateway.available()` | ⚠️ `recipe_capability.capability_view` | **②** | `⟨packages/multiTenant/gateway/index.ts⟩#L125-L130` vs `⟨platform/core/recipe_capability.py⟩#L382` |
| 13 | **执行证据链**（plan_hash/code_hash/config_hash/payload_hash/fencing_token） | ❌ 无 | ✅ `ExecutionAttempt` | **③** | `⟨platform/core/models.py⟩#L395-L404` |
| 14 | **事务性 outbox / 幂等派发** | ❌ 无 | ✅ `Outbox`（`job_key` unique） | **③** | `⟨platform/core/models.py⟩#L440` |
| 15 | **8 态 15 迁移状态机** | ❌ 无 | ✅ `statemachine.py` | **③** | `⟨platform/core/statemachine.py⟩#L16-L33` |
| 16 | **人工审批 + 复核痕迹** | ❌ 无（仅登录/权限） | ✅ `Decision` + `review_evidence` 三形态 | **③** | `⟨platform/core/models.py⟩#L171-L297` `⟨config/schemas/decision.schema.json⟩#L25-L87` |
| 17 | **决策预算（≤6 人工闸门）** | ❌ 无 | ✅ `MAX_HUMAN_GATES=6` | **③** | `⟨platform/core/pipeline_definition.py⟩#L31` `#L114-L118` |
| 18 | **产物登记 + 幂等 + 血缘** | ❌ 无 | ✅ `Artifact`（`asset_key`/`checksum`/`unique_together`） | **③** | `⟨platform/core/models.py⟩#L102-L122` |
| 19 | **资产哈希 + 出网纪律** | ❌ 无（`seal` 是**加密**非**哈希**） | ✅ `asset_registry.file_sha256` + `require_egress` | **③** | `⟨platform/core/asset_registry.py⟩#L66` `#L192-L226` |
| 20 | **采集频次红线** | ❌ 无 | ✅ `compliance.check_frequency` | **③** | `⟨platform/core/compliance.py⟩#L1-L5` |
| 21 | **熔断 / 月度停采** | ❌ 无 | ✅ `CircuitBreaker` + `breaker_on_fail` | **③** | `⟨platform/core/models.py⟩#L460-L479` `⟨platform/core/statemachine.py⟩#L81-L89` |
| 22 | **采集台账双段（intent/receipt/void）** | ❌ 无 | ✅ `LedgerEntry` | **③** | `⟨platform/core/models.py⟩#L128-L168` `⟨platform/core/ledger.py⟩#L81-L188` |
| 23 | **成本/预算口径** | ⚠️ 上游是**余额扣减** | ✅ `quota_model.budget_quota`（美元/月 + GPU-min/日） | **②** | 见 §4.3 |
| 24 | **配方能力声明 + unsupported 清单** | ❌ 无 | ✅ `recipe_capability` | **③** | `⟨platform/core/recipe_capability.py⟩#L382-L394` |
| 25 | 模型执行编排（预占→执行→结算） | ✅ `gateway` | ⚠️ Django 有 `orchestrator` 但**不结算** | **②** | `⟨packages/multiTenant/gateway/index.ts⟩#L173-L245`（上游） vs `⟨platform/core/statemachine.py⟩`（Django，无计费） |
| 26 | Web 会话（8h）+ 限速锁定 | ✅ `auth` | ❌ 无 | **④** | `⟨packages/multiTenant/auth/index.ts⟩#L50-L54` `#L120-L126` |
| 27 | 源映射/数据源配置（SQLite+MySQL 双后端） | ✅ `db/` | ❌ 无（只有单一 Django DB） | **④** | `⟨packages/multiTenant/db/index.ts⟩#L8-L16` |
| 28 | 画布 / 节点 / 工具框架 | ✅ fork 自带（**非 multiTenant**） | ❌ 无 | ⛔ **不在本文范围** | D17 专项另议；`packages/multiTenant/` 内无画布代码 `[U]` |
| 29 | 创作 Web 端口隔离（10888） | ✅ `runtime.ts` | ❌ 无 | **④** | `⟨apps/server/src/utils/multiTenant/runtime.ts⟩#L58-L82` |
| 30 | `enabled` 开关语义 | ✅ `mode.ts` `=== true`（fail-closed） | ❌ 无 | **④**（但**语义值得继承**） | `⟨apps/server/src/utils/multiTenant/mode.ts⟩#L5` |

### 4.3 「成本与额度」—— 唯一的真实交集（**必须讲清**）

| 维度 | 上游 `billing` | Django `quota_model.budget_quota` |
| --- | --- | --- |
| 语义 | **钱包余额扣减**（预占→结算） | **预算上限闸**（超限阻断 / 80% 预警） |
| 货币 | `CNY` / `USD`，micros 整数 | `USD` 单币种，浮点 |
| 计量对象 | **模型调用**（`kind="model"`，按 token/次/秒计价） | **GPU 分钟**（R5 节点 Attempt 时长）+ **USD 支出**（plan 的 `paid_usd`） |
| 存储 | `multiTenantWallet` + `multiTenantBillingLedger`（**独立库**） | `Artifact.meta.plan.cost_estimate`（**证据库**） |
| 余额归属 | **按 userId**（多租户） | **按 Run/平台**（单人，无用户维度） |
| 阻断点 | 网关执行前预占 | 任务卡展示 + 编排层拦截 |

> **判定**：**② 需适配**。
>
> **上游 billing 不能继承到 Django 侧**（D13 无多用户、无支付、无独立库）；
> **Django 的 budget_quota 也不能替代上游 wallet**（Django 是「闸」，上游是「账」）。
> 未来若开启会员（D7 解封），**两套并存且必须对账** —— 否则会出现
> 「Django 说没超预算、Toonflow 说余额不足」这类不可解释的不一致。
> **这属于 P2/P6 的强制约束**（见 §7）。

### 4.4 为什么「① 已有等价物」为 0 条

「① 已有等价物」的定义是：**Django 侧已有同等或更强的能力，上游该能力不必继承**。
逐项核对 30 项后，**没有一条落入此类**，原因有三：

| 原因 | 说明 | 对应条目 |
| --- | --- | --- |
| **上游的 12 项独有能力，Django 侧确实完全没有** | 账号、钱包、定价、密钥管理……不是「Django 有个弱化版」，而是**根本不存在对应模型或模块** `[实物]`（`models.py` 无 `User`/`Wallet`/`Payment`/`Order`/`Tenant` 类；`platform/core/` 无 secret 模块） | ④ 的 12 项 |
| **Django 的 11 项核心能力，上游根本不做** | 证据链、状态机、审批、血缘、频次、熔断、台账……这些是「创作生产治理」，与「多租户商业化」正交 | ③ 的 11 项 |
| **6 项交集全部是「形态不同、口径不同」** | 模型路由、密钥、来源映射、模型目录、成本、执行编排 —— 没有一项是「同一件事的重复实现」 | ② 的 6 项 |

> **结论**：上游 multiTenant 与 Django 平台**没有冗余**，只有**正交的分工**。
> 这正是 D2「创作归 Toonflow，证据与正式生产归 Django」得以成立的前提 ——
> **如果两边有重复实现，D2 的「不双写」就无法执行。**

### 4.5 「上游独有但 Django 缺失」清单（13 项，含 D13 下是否需要）

| # | 能力 | D13（loopback 单人）下**是否需要** | 理由 |
| ---: | --- | --- | --- |
| 1 | 账号/用户体系 | ❌ **不需要** | D13 = loopback 单人，本地无需登录 |
| 2 | 自助注册 | ❌ **不需要** | 单人无注册对象 |
| 3 | 钱包/余额 | ❌ **不需要** | 无第二个用户，无人可充 |
| 4 | 计费账本（credit/model） | ❌ **不需要** | 无付费行为；Django 的 `paid_usd` 已够记账 |
| 5 | 定价模型（3 种计价模式） | ❌ **不需要** | 本地不向用户售卖；Django 侧只需 `cost_estimate` |
| 6 | 密钥管理（AES-256-GCM 原语 + 租户隔离） | ⚠️ **部分需要** | D13 明确「开放多人前补**密钥隔离**」→ **即使单人，也需要密钥不落明文、不入库**（Django 侧目前只有 env 兜底 `[实物]` `⟨platform/config/settings.py⟩#L14`） |
| 7 | 来源映射（资源→后端） | ❌ **不需要** | Django 有自己的来源可追溯模型（`source_ref.py`） |
| 8 | 多租户运行时 + 10888 端口隔离 | ❌ **不需要** | 单人本地无需第二入口 |
| 9 | 管理后台 UI | ❌ **不需要** | 无多用户、无定价、无自助注册 |
| 10 | 用户端登录/注册 UI | ❌ **不需要** | D13 下无「用户」概念 |
| 11 | Web 会话（8h）+ 限速锁定 | ❌ **不需要** | 单人本地无需会话体系 |
| 12 | 数据源配置（SQLite + MySQL 双后端） | ❌ **不需要** | Django 侧只有单一 DB（ORM + 迁移） |
| 13 | `enabled` 开关语义（fail-closed） | ⚠️ **语义值得继承** | 上游 `=== true` 的 fail-closed 写法可作 Django 侧闸门参考；但**上游开关可热切换**，D7 要求禁止热重载 → **改造后继承** |

> **13 项中 11 项在 D13 下不需要**（可保留在 fork 中但默认关闭、默认不加载），
> **两项有实质需求**：
> - **#6 密钥保护** —— D13 把它列为「开放多人前的 P0 前置」；
> - **#13 开关语义** —— fail-closed 的写法值得 Django 侧闸门借鉴（但需改造热切换）。
>
> ⚠️ **注意**：#6 的需求**不能靠继承上游 `models/secret.ts` 解决** ——
> 上游的密钥模型是「**多租户共享一把主密钥**」（`TOONFLOW_MULTI_TENANT_SECRET` 或
> `multiTenant/modelSecret.key`）`[U]` `⟨packages/multiTenant/models/secret.ts⟩#L26-L54`，
> **D13 要求的「密钥隔离」比它更严**（按租户/按用途隔离）。详见 §6。

---

## 5. 与十七项裁决的对应

### 5.1 D2 —— 创作归 Toonflow，证据与正式生产归 Django；桥接只做映射，不双写

> `[R]`：「**创作交互归 Toonflow，证据/正式生产归 Django**。桥接只做映射，不双写真相」
> `[R]` 附注：「**禁止 Toonflow 内部对象充当 Run/Artifact/Decision**；创作锁与生产批准分层」

| multiTenant 能力 | 在 D2 下的归属 | 判定 |
| --- | --- | --- |
| `adminWeb` / `userWeb`（创作与管理界面） | **Toonflow 侧**（创作交互） | 🚫 **不得**把上游的用户/会话对象桥接成 Django 的 `User` |
| `auth` 的会话与角色 | **Toonflow 侧**（访问控制） | 🚫 **不得**充当 Django 的权限依据 |
| `billing` 的账本 | **Toonflow 侧**（运行时账务） | 🚫 **不得**充当 Django 的成本证据（`Artifact.meta.plan.cost_estimate` 才是） |
| `models` 的模型路由与定价 | **Toonflow 侧**（执行配置） | 🔀 可**单向映射**到 Django 的 `recipe_capability` 能力声明（**Django → Toonflow 单向**，Toonflow 不回写） |
| `gateway` 的执行编排 | **Toonflow 侧** | 🔀 桥接只把「本次执行的 plan_hash / 产物」映射给 Django 落 `ExecutionAttempt` / `Artifact`，**不反向写 Toonflow 状态** |

> **结论**：multiTenant **整体落在「Toonflow 侧」**。
> Django 侧**唯一**该做的是**单向映射**：Toonflow 的执行事实 → Django 的证据表。
> **「不双写」的具体含义**：Django 不得写回 Toonflow 的 `multiTenantUser` /
> `multiTenantWallet` / `multiTenantBillingLedger`。

### 5.2 D7 —— 会员支付保留边界，默认 `FEATURE_GATED_OFF`

> `[R]`：「**保留实现边界与适配**，未完成部分标待实现，默认 `FEATURE_GATED_OFF`」
> `[R]` 附注：「入口/API/worker/计费统一阻断；开启另过评审」

> 详细规格见 **`docs/legal/MEMBERSHIP-BOUNDARY.md`**（P0-05 交付，已验收）。本节只给**边界视角**的补充。

| 边界问题 | 结论 |
| --- | --- |
| multiTenant 在关闭态下**哪些代码仍会加载** | **5 个服务端模块**：`mode.ts`（`isEnabled`）、`runtime.ts`（端口管理）、`index.ts`（鉴权门面）、`management.ts`（管理面）、`gateway.ts`（网关装配）+ **9 个包**全部在 `apps/server` 的依赖图里 `[实物]` |
| 关闭态下**是否产生副作用** | ⚠️ **会**——见 §5.3 |
| 关闭态下**是否产生计费副作用** | ✅ **不会**（无定时任务；`billing` 只在请求路径被调用，而相关端点受 `isEnabled()` 或路由闸门约束） |

### 5.3 ⚠️ 关闭态下的副作用缺口（P0-05 发现，本任务复用）

`[U]` `⟨apps/server/src/utils/multiTenant/mode.ts⟩#L5`：

```ts
export function isEnabled() { return conf.get("settings", {}).multiTenantEnabled === true; }
```

`isEnabled()`（或等价的 `assertUserRequest`）**只在 3 处被检查**：

| # | 检查点 | 覆盖 | 行号 |
| ---: | --- | --- | --- |
| 1 | `assertUserRequest()` | `user/*` 系列 | `⟨apps/server/src/utils/multiTenant/index.ts⟩#L42` |
| 2 | `authenticateWeb()` | `user/session`、创作 Web 会话 | `⟨apps/server/src/utils/multiTenant/index.ts⟩#L142` |
| 3 | `gateway.ts` 的 `enabled: isEnabled` | 模型路由/调用 | `⟨apps/server/src/utils/multiTenant/gateway.ts⟩#L10` |

**未被保护的端点（关闭态仍可执行，只要持有超管会话）**：

| 端点 | 副作用 | 边界判定 |
| --- | --- | --- |
| `POST /api/multiTenant/billing/credit` | **给钱包加余额**（写 `multiTenantWallet` + `multiTenantBillingLedger`） | 🔴 违反 D7「不创建真实订单」的**最接近形态** |
| `PUT /api/multiTenant/enabled` | **打开总开关** | 🔴 直接解除 D7 闸门 |
| `PUT /api/multiTenant/registration` | 打开自助注册 | 🔴 开放 D7「无注册入口」 |
| `POST /api/multiTenant/users/create` | **创建用户账号** | 🟠 实质启用会员体系 |
| `PUT /api/multiTenant/models/save` | 写模型定价路由 | 🟠 |
| `PUT /api/multiTenant/providers/save` | 写供应商配置（可能含密钥） | 🟠 |
| `GET /api/multiTenant/models/cloud` | 读平台云端凭据 | 🟠 |

> **边界结论**：D7 的闸门**必须落在路由组级**（`app.use("/api/multiTenant", gate, ...)`），
> 而**不能**依赖上游已有的 `isEnabled()` —— 后者的覆盖是不完整的。
> 完整规格与 21 条用例见 `docs/legal/MEMBERSHIP-BOUNDARY.md` §3.2.2 / §5。

### 5.4 D13 —— 默认 loopback 单人，预留多租户

> `[R]`：「**默认 loopback 单人**。开放会员或多人前，对象级权限、密钥隔离和账号体系是 P0」

| 维度 | 上游 multiTenant（关闭态） | Django 平台 | 边界结论 |
| --- | --- | --- | --- |
| 账号 | 超管 + 用户表（D13 下**只有本地一个人**） | 无账号概念 | 🚫 **账号体系归 Toonflow**；Django 不引入账号表 |
| 权限 | 角色（admin/user）+ Origin/Host 头校验 `[U]` `⟨apps/server/src/utils/multiTenant/index.ts⟩#L41-L53` | `Decision.operator` + `review_evidence` | 🚫 **两套权限不混用**：Toonflow 管「谁能进」，Django 管「谁批的、批了什么」 |
| 对象级权限 | ❌ **上游没有**（只有角色级） | ❌ **Django 也没有** | ⚠️ **双方都缺** → D13 的「P0 前置」**必须新建**，见 §6 |
| 密钥隔离 | 单主密钥（env 或文件），**不按租户隔离** `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L26-L54` | 仅 `SECRET_KEY` env 兜底 `[实物]` `⟨platform/config/settings.py⟩#L14` | ⚠️ **双方都缺租户级隔离** → 必须新建 |
| 多租户预留 | ✅ 包结构已就位（9 包独立，可逐包引入） | — | ✅ **「预留」在包结构上成立** |

> **D13 的落地含义**：multiTenant **整体可留在 fork 中但默认关闭**；
> 13 项「上游独有」能力中 11 项在 D13 下不需要（§4.5）。

### 5.5 D17 —— 画布技术路线（**不在 multiTenant 范围**）

> `[R]`：「**先验收 fork 自带 VueFlow 画布与 typed edges**，只有出现可证明差距才新选型」

| 事实 | 证据 |
| --- | --- |
| `packages/multiTenant/` 内**无任何画布代码** | 全 48 个文件逐一枚举，无 canvas/VueFlow/edge 相关 `[U]` `[实物]` |
| 画布在 fork 的**其他位置** | `packages/` 下另有 `nodes/`、`nodeShared/` 等包（`mediaModelJob.ts` / `videoToolJob.ts` 等）`[U]` |

> **结论**：D17 **与 multiTenant 边界无交集**。本文**不做**画布选型判断，另见 D17 专项。

---

## 6. D13 / P1-08 的后续影响：Django 侧必须补什么

> D13 原文：「开放会员或多人前，对象级权限、**密钥隔离**和账号体系是 **P0**」

### 6.1 Django 侧必须补的三项（开启会员/多人前）

| # | 缺口 | Django 侧必须补什么 | 为何不能靠继承上游 |
| ---: | --- | --- | --- |
| **G1** | **对象级权限** | 面向「用户 × 资源对象」的 ACL 模型（当前 `Decision.operator` 只是**署名**，不是**授权**）`[实物]` `⟨platform/core/models.py⟩#L216` | 上游只有**角色级**（admin/user），**无对象级** `[U]` `⟨packages/multiTenant/auth/index.ts⟩#L19` |
| **G2** | **密钥隔离** | 密钥**不落明文、不入库、可轮换、按用途/租户分离**的模块（当前仅 `SECRET_KEY` env 兜底）`[实物]` `⟨platform/config/settings.py⟩#L14` | 上游是**单一主密钥**（`TOONFLOW_MULTI_TENANT_SECRET` 或 `modelSecret.key`），**不按租户隔离** `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L26-L54` |
| **G3** | **账号体系**（若要 Django 侧也识别用户） | Django 侧**是否**引入用户表 —— **建议不引入**（账号归 Toonflow，Django 只持**外部身份引用**） | 若 Django 引入用户表，就与 Toonflow 的 `multiTenantUser` **双写**账号，**违反 D2「不双写」** |

> **建议**：G1、G2 属 **P2/P6 强制约束**；G3 **建议不引入 Django 用户表**，
> 改为在 `Artifact`/`ExecutionAttempt` 上增加一个**外部身份引用字段**（如 `operator` 之外的 `actor_ref`），
> 指向 Toonflow 的 userId，**单向引用、不回写**。

### 6.2 P2 / P6 阶段的强制约束

| 阶段 | 强制约束 | 判定依据 |
| --- | --- | --- |
| **P2** | ① bridge **只做单向映射**（Toonflow 执行事实 → Django 证据表），**禁止** Django 回写 `multiTenantUser`/`multiTenantWallet`/`multiTenantBillingLedger` | D2 `[R]` |
| **P2** | ② 若引入 multiTenant，**路由组级闸门**必须在 P2 落地（不得只靠 `isEnabled()`） | D7 + §5.3 的 7 个未保护端点 |
| **P2** | ③ multiTenant 的 **9 个包逐包引入**，不做整体安装（无根 `package.json`，本就不能整体装） | §2.9 `[U]` |
| **P6** | ④ **成本口径对账**：Django `budget_quota` 与 Toonflow wallet 若同时存在，必须有一致性断言 | §4.3 |
| **P6** | ⑤ **关闭态留证**：37 个包的加载清单、7 个未保护端点的 403 断言、`multiTenantBillingLedger` 零新增 | D7 + `docs/legal/MEMBERSHIP-BOUNDARY.md` §5 |
| **P6** | ⑥ **密钥不落盘**：关闭态下 `multiTenant/modelSecret.key` **不存在**（注意 `seal()` 内部 `getKey(true)` 会自动创建）`[U]` `⟨packages/multiTenant/models/secret.ts⟩#L46-L50` `#L71` | D7 + D13 G2 |

---

## 7. 「可继承的」vs「必须由 Django 承担」两张清单

> **验收硬要求**。每条给出判定依据 + 证据引用，并区分「**代码继承**」与「**仅形态参考**」。

### 7.1 清单 A —— 可从 fork 直接继承（**7 条**）

| # | 能力 | 继承方式 | 判定依据 | 边界条件 |
| ---: | --- | --- | --- | --- |
| **A1** | `models/config.ts` 的**定价 schema 结构**（`perMillionTokens`/`perRequest`/`perSecond` 三模式 + `salePrice`/`costPrice` + `modelRouteSchema` 的 9 字段） | **代码继承**（schema 可直接复用） | `[U]` `⟨packages/multiTenant/models/config.ts⟩#L11-L34` | ❗ 仅**结构**继承；**计价执行**（`calculateModelPrice`）在 D13 下无消费方 |
| **A2** | `models/secret.ts` 的 **AES-256-GCM 加解密原语**（`seal`/`open`，带 AAD 与 purpose 区分） | **代码继承**（原语） | `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L67-L93` | ❗ 但**主密钥模型不可继承**（单主密钥 vs D13 要求租户隔离）→ 见 G2 |
| **A3** | `gateway/types.ts` 的 `ModelGatewayOptions.enabled(): boolean` **开关钩子形态** | **代码继承**（接口形态） | `[U]` `⟨packages/multiTenant/gateway/types.ts⟩#L58` | ❗ 上游该钩子**只覆盖模型路由**，不覆盖管理面（§5.3）→ 必须**扩展**而非直接用 |
| **A4** | `mode.ts` 的 **fail-closed 开关语义**（`=== true` 严格比较，缺失即关） | **代码继承**（语义） | `[U] `⟨apps/server/src/utils/multiTenant/mode.ts⟩#L5` | ❗ 上游开关**可热切换**（`runtime.ts#L112-L142`），D7 要求**禁止热重载** → 需改造 |
| **A5** | `db/index.ts` 的**数据源文件安全规范**（`0600`/`0700`/拒绝符号链接/realpath 校验/路径逃逸拒绝） | **代码继承**（安全实践） | `[U] `⟨packages/multiTenant/db/index.ts⟩#L21-L56` | ⚠️ Django 侧用 ORM + 迁移，该规范**当前不适用**；但若将来引入独立库则适用 |
| **A6** | `adminWeb` 的**管理界面形态**（侧边栏 + 表格 + 抽屉式价格编辑器 + 状态徽章） | **仅形态参考** | `[U] `⟨packages/multiTenant/adminWeb/index.vue⟩#L46-L95` `⟨packages/multiTenant/adminWeb/pages/components/priceEditor.vue⟩` | ❗ 管理对象在 Django 侧**不存在** → **页面不可原样继承** |
| **A7** | `userWeb` 的**登录表单形态**（登录/注册双模式 + `registrationEnabled` 三重守卫） | **仅形态参考** | `[U] `⟨packages/multiTenant/userWeb/index.vue⟩#L28-L30` `#L79` `#L93` | ❗ D13 下不需要用户端；且依赖 `multi-tenant-billing`（关闭态不可用） |

> **A1–A5 是「代码继承」**（可直接取用上游实现）；
> **A6–A7 是「仅形态参考」**（界面语言可借鉴，对象与数据不可继承）。
> ⚠️ **注意 A2/A3/A4 三条都带「必须改造」的条件** —— **直接继承会引入缺陷**。

### 7.2 清单 B —— 必须由 Django 承担（**11 条**）

| # | 能力 | Django 侧落点 | 判定依据 | 不可继承的理由 |
| ---: | --- | --- | --- | --- |
| **B1** | **执行证据链**（`plan_hash` / `code_hash` / `config_hash` / `payload_hash` / `request_key` / `fencing_token`） | `ExecutionAttempt` | `[实物]` `⟨platform/core/models.py⟩#L395-L404` | 上游**只记账**，不记「执行的是哪一版计划」——D2 要求「正式生产归 Django」 |
| **B2** | **幂等派发**（事务性 outbox，`job_key` unique） | `Outbox` | `[实物]` `⟨platform/core/models.py⟩#L440` | 上游无 outbox 概念；Django 需防「DB 已 RUNNING 但 job 没入队」 |
| **B3** | **8 态 15 迁移状态机**（单一入口 `transition()`） | `statemachine.py` | `[实物]` `⟨platform/core/statemachine.py⟩#L16-L33` `#L43-L47` | 上游**无节点状态机**；上游的多租户是「账户/额度」维度，与「节点执行」正交 |
| **B4** | **人工审批 + 复核痕迹**（`Decision` + `review_evidence` 三形态 + `is_formal_only`） | `Decision` + `decision.schema.json` | `[实物]` `⟨platform/core/models.py⟩#L171-L297` `⟨config/schemas/decision.schema.json⟩#L25-L87` | 上游只有「能不能进」，**没有「批了什么、看过什么」**；D2 明令「禁止 Toonflow 内部对象充当 Decision」 |
| **B5** | **决策预算**（`MAX_HUMAN_GATES=6` + `decision_budget()`） | `pipeline_definition.py` | `[实物]` `⟨platform/core/pipeline_definition.py⟩#L31` `#L114-L118` `#L164-L173` | 上游无闸门概念 |
| **B6** | **产物登记 + 幂等 + 血缘**（`Artifact` + `asset_key` + `checksum` + `unique_together`） | `Artifact` | `[实物]` `⟨platform/core/models.py⟩#L102-L122` | 上游**无产物登记**；D2「正式生产归 Django」 |
| **B7** | **资产哈希 + 出网纪律**（全文件 SHA256 + `require_egress` + 客户素材默认不出网） | `asset_registry.py` | `[实物]` `⟨platform/core/asset_registry.py⟩#L66` `#L192-L226` | 上游的 `seal` 是**加密**不是**哈希**；且无出网纪律概念 |
| **B8** | **采集频次红线**（`check_frequency`，CSV + 库双源合并，void 不计数） | `compliance.py` | `[实物]` `⟨platform/core/compliance.py⟩#L1-L53` | 与上游 billing **完全正交**（§4.3 已区分） |
| **B9** | **熔断 / 月度停采**（`CircuitBreaker` + `breaker_on_fail` + 48h/2 次阈值） | `CircuitBreaker` | `[实物]` `⟨platform/core/models.py⟩#L460-L479` `⟨platform/config/settings.py⟩#L92-L93` | 上游无熔断 |
| **B10** | **采集台账双段**（intent / receipt / **void** + `violation` 标记 + 按 Run 关联判定） | `LedgerEntry` + `ledger.py` | `[实物]` `⟨platform/core/models.py⟩#L128-L168` `⟨platform/core/ledger.py⟩#L81-L188` | 上游的账本是**钱的账**，与**采集许可的账**不是一回事 |
| **B11** | **配方能力声明 + unsupported 清单**（依赖装不上→结论不成立；偏差→写清单；写清单须同步版本） | `recipe_capability.py` | `[实物]` `⟨platform/core/recipe_capability.py⟩#L29-L50` `#L93` `#L308` `#L382` | 上游无「能力边界声明」 |

> **B1–B11 全部与 D2「证据/正式生产归 Django」直接相关。**
> 上游 multiTenant **一项都不覆盖**，因此**没有任何一项可以从 fork 继承**。

### 7.3 清单 C —— 上游独有但 Django 缺失（**13 项**，见 §4.5）

| # | 能力 | D13 下需要？ | 处置 |
| ---: | --- | --- | --- |
| C1 | 账号/用户体系 | ❌ | 保留在 fork、默认关闭 |
| C2 | 自助注册 | ❌ | 保留在 fork、默认关闭 |
| C3 | 钱包/余额 | ❌ | 保留在 fork、默认关闭 |
| C4 | 计费账本 | ❌ | 保留在 fork、默认关闭 |
| C5 | 定价模型 | ❌ | 保留在 fork、默认关闭 |
| **C6** | **密钥管理** | ⚠️ **部分需要** | **加解密原语可继承（A2）**，但**主密钥模型必须由 Django 侧重新设计**（G2） |
| C7 | 来源映射 | ❌ | 保留在 fork、默认关闭 |
| C8 | 多租户运行时 + 10888 端口 | ❌ | 保留在 fork、默认关闭 |
| C9 | 管理后台 UI | ❌ | 仅形态参考（A6） |
| C10 | 用户端 UI | ❌ | 仅形态参考（A7） |
| C11 | Web 会话 + 限速锁定 | ❌ | 保留在 fork、默认关闭 |
| C12 | SQLite/MySQL 双后端数据源 | ❌ | 保留在 fork、默认关闭 |
| **C13** | **`enabled` 开关语义（fail-closed）** | ⚠️ **语义值得继承** | 继承**语义**（改造热切换），见 A4 |

> **C1–C12 共 12 项在 D13 下不需要**；**C6 与 C13 两项有实质需求**。

---

## 8. 风险与待决事项

### 8.1 风险

| # | 风险 | 等级 | 说明 | 缓解 |
| --- | --- | --- | --- | --- |
| **R1** | **成本口径双轨** | 🔴 **P1** | Django `budget_quota`（USD/月 + GPU-min/日）与上游 wallet（CNY/USD + micros）**并存但不通**；会员解封后会出现「两边说法不一致」 | §6.2 P6 ④ 一致性断言；P2 起即固定单一真相源（Django 侧为证据源） |
| **R2** | **关闭态仍能加余额** | 🔴 **P1** | `billing/credit` 等 7 个端点不受 `isEnabled()` 约束 | §5.3；路由组级闸门（P2 强制约束 ②） |
| **R3** | **密钥管理缺口** | 🔴 **P1** | Django 侧仅 `SECRET_KEY` env 兜底（**带开发默认值**）`[实物]` `⟨platform/config/settings.py⟩#L14`；上游是单主密钥 `[U]` | G2 列为 D13 P0 前置 |
| **R4** | **「双写」风险** | 🟠 P2 | 若为「让 Django 认识用户」而引入 Django 用户表 → 与 `multiTenantUser` 双写，违反 D2 | G3 建议：**不引入 Django 用户表**，改单向 `actor_ref` |
| **R5** | **`Decision` 无 Run 外键 / 无唯一当前锁** | 🟠 P2 | 已知事实，实物确认 `[实物]` `⟨platform/core/models.py⟩#L228-L230`；若 bridge 把 Toonflow 审批映射进 Decision，**多 Run 并发批准可能互相覆盖** | bridge 侧补 `run` 引用（**不改上游 Django 模型**，走 Django 侧扩展） |
| **R6** | **`Asset.run` 可空** | 🟠 P2 | 已知事实 `[实物]` `⟨platform/core/models.py⟩#L345-L346`；无 Run 归属的资产**无法进入证据链** | bridge 侧强制补 run 引用或标记为「游离资产」 |
| **R7** | **上游 fork 后漂移** | 🟡 P3 | 本地 checkout 已确认与固定提交一致 `[实物]`，但上游后续提交可能新增计费端点/定时任务 | 每次 fork 更新后重跑 §9.3 的核对命令；新增端点**默认进拒绝白名单** |
| **R8** | **`seal()` 自动创建密钥文件** | 🟡 P3 | `getKey(true)` 在文件缺失时创建 `[U] `⟨packages/multiTenant/models/secret.ts⟩#L46-L50` | 关闭态不得调用 `seal()`；P6 断言文件不存在 |

### 8.2 待决事项（需 Lead 决策）

| # | 待决 | 建议 | 归属 |
| --- | --- | --- | --- |
| **D1** | **Django 侧是否引入用户表** | **建议不引入**（G3）；改用单向 `actor_ref` 指向 Toonflow userId | Lead + 架构 |
| **D2** | **成本真相源归属** | 建议 **Django 侧为证据源**（`Artifact.meta.plan.cost_estimate`），上游 wallet 仅作**运行时余额**，两者**不做双写**、只做**单向对账** | Lead + 架构 |
| **D3** | **A1（定价 schema）是否现在就用** | 建议**现在就继承结构**（零成本、无副作用），但**不启用计价执行** | Lead + 实现方 |
| **D4** | **A2（密钥加解密原语）是否现在就用** | 建议**继承原语但改造主密钥模型**（G2），避免后续重写 | 安全 owner + Lead |
| **D5** | **multiTenant 9 个包的引入粒度** | 建议**全部保留在 fork、默认不引入 server 装配**（即 `apps/server/src/utils/multiTenant/` 不挂载），直到 P2 明确需要 | Lead + 实现方 |
| **D6** | **A6/A7（UI 形态）是否进设计稿** | 建议**进**（作为 Toonflow 侧界面语言参考），但**不承诺功能** | Lead + 前端 |

---

## 9. 复现取证

### 9.1 阶段一：远程静态盘点（contents API + base64）

```bash
export REPO="HBAI-Ltd/Toonflow-app"
export REF="2112d7cd65374d11ce67f64790705618c261f597"

# 枚举全仓（3249 条目，未截断）
curl -s -H "User-Agent: dsh-asset-rights" \
  "https://api.github.com/repos/$REPO/git/trees/$REF?recursive=1" \
| python -c "import json,sys; t=json.load(sys.stdin); print('entries',len(t['tree']),'truncated',t['truncated'])"

# 取单个文件全文（400–600ms；raw.githubusercontent.com 本机 22–30s 且常超时）
fetch() {
  curl -s -H "User-Agent: dsh-asset-rights" -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/$REPO/contents/$1?ref=$REF" \
  | python -c "import json,sys,base64; d=json.load(sys.stdin); sys.stdout.write(base64.b64decode(d['content']).decode('utf-8'))"
}

fetch packages/multiTenant/auth/index.ts            # 账号/注册/会话
fetch packages/multiTenant/db/index.ts               # 数据源与文件安全
fetch packages/multiTenant/db/schema.ts              # 计费表
fetch packages/multiTenant/billing/index.ts          # 计费主逻辑
fetch packages/multiTenant/billing/config.ts        # 计费 schema
fetch packages/multiTenant/models/config.ts          # 定价/路由 schema
fetch packages/multiTenant/models/pricing.ts         # 计价
fetch packages/multiTenant/models/secret.ts          # 密钥加解密
fetch packages/multiTenant/models/index.ts           # 路由持久化
fetch packages/multiTenant/gateway/index.ts          # 网关编排
fetch packages/multiTenant/gateway/types.ts          # enabled() 钩子
fetch packages/multiTenant/sourceMapping/config.ts   # 来源映射
fetch packages/multiTenant/adminWeb/routes.ts        # 管理后台路由
fetch packages/multiTenant/adminWeb/index.vue        # 侧边栏与 enabled
fetch packages/multiTenant/userWeb/index.vue         # 注册入口
fetch packages/multiTenant/userWeb/account.vue        # 余额只读页
fetch apps/server/src/utils/multiTenant/mode.ts      # isEnabled() 真相
fetch apps/server/src/utils/multiTenant/index.ts     # 鉴权门面
fetch apps/server/src/utils/multiTenant/management.ts # 管理面（无总开关）
fetch apps/server/src/utils/multiTenant/runtime.ts   # 热切换与端口
fetch apps/server/src/utils/multiTenant/gateway.ts   # enabled: isEnabled
fetch apps/server/src/router.ts                      # 34 个挂载点
```

### 9.2 本仓库内的取证脚本（复用 P0-05）

```bash
# 批量取回 + 落地为带行号的文本（"NNN|原文"）
python tools/legal/_p0_05_fetch.py --out /tmp/p008

# 追加指定路径
python tools/legal/_p0_05_fetch.py --out /tmp/p008 \
  --path apps/server/src/utils/multiTenant/mode.ts \
  --path apps/server/src/utils/multiTenant/index.ts \
  --path apps/server/src/router.ts

# 只列目录树
python tools/legal/_p0_05_fetch.py --list-only
```

### 9.3 阶段二：本地 checkout 实物核对

```bash
# 1) HEAD 是否等于固定提交
git -C toonflow rev-parse HEAD
#   期望：2112d7cd65374d11ce67f64790705618c261f597

# 2) multiTenant 全文件清单
find toonflow/packages/multiTenant -type f | sort

# 3) 服务端挂载入口
ls toonflow/apps/server/src/utils/multiTenant/

# 4) 远程 vs 本地逐文件比对（应输出 SAME=37 DIFF=0 MISSING=0）
python - <<'PY'
import hashlib, pathlib, sys
local_root, remote_root = pathlib.Path('toonflow'), pathlib.Path(sys.argv[1])
same = diff = missing = 0
for rp in sorted(remote_root.glob('packages__multiTenant__*')):
    lp = local_root / rp.name.replace('__', '/')
    if not lp.exists():
        missing += 1; print('MISSING', rp.name); continue
    stripped = '\n'.join(
        l.split('|', 1)[1] if '|' in l.split('\n')[0] else l
        for l in rp.read_text(encoding='utf-8', errors='replace').split('\n'))
    same_now = stripped.replace('\r\n', '\n').strip() == lp.read_text(encoding='utf-8', errors='replace').replace('\r\n', '\n').strip()
    same += same_now; diff += (not same_now)
    print('SAME' if same_now else 'DIFF', rp.name.replace('__', '/'))
print('SAME=%d DIFF=%d MISSING=%d' % (same, diff, missing))
PY
```

### 9.4 Django 侧核对命令（只读）

```bash
# 模型类清单（应得 9 个，无 User/Account/Tenant/Wallet/Payment/Order）
grep -n '^class ' platform/core/models.py

# 状态机（8 态 15 迁移）
grep -n 'TRANSITIONS = {' -A 20 platform/core/statemachine.py

# 决策预算
grep -n 'MAX_HUMAN_GATES' platform/core/pipeline_definition.py

# decision schema 枚举与 required
grep -n 'required\|"enum"' config/schemas/decision.schema.json

# compliance 是频次不是计费
head -5 platform/core/compliance.py

# 预算口径（美元 + GPU）
grep -n 'def budget_quota\|def usd_spent_this_month\|def gpu_minutes_used_today' platform/core/quota_model.py

# 密钥管理缺口（只有 env 兜底）
grep -n 'SECRET_KEY' platform/config/settings.py
```

---

## 10. 交付边界声明

- 本文是**边界文档**，**不含实现代码**。
- 本轮**未改动** `platform/` 下任何代码（全部为只读核对）。
- 本轮**未改动** `toonflow/` 目录（基线 owner 正在其中安装依赖）。
- 本轮**未改动** `docs/legal/` 下已交付的 `MEMBERSHIP-BOUNDARY.md` / `ASSET-BOM.csv` / `HIGGSFIELD-LICENSE.md` / `README.md`。
- 本轮**未改动** `docs/baseline/` / `docs/upstream/`（其他 owner 在写）。
- 本文**未读取** `stable/` 下任何洋子专有层内容（净室纪律，§6.1）。
- 复用了 P0-05 的取证脚本 `tools/legal/_p0_05_fetch.py`（只读取上游，不修改上游）。

---

*（完）*
