# P0-05 会员 / 支付关闭边界规格（D7）

> **裁决项**：**D7**（会员登录与支付保留边界与适配）
> **owner**：安全/权利 owner（asset-rights）
> **对应执行计划**：P0-05（会员/支付关闭开关规格），落地阶段 P0（规格）→ P6（验证）
> **本文性质**：**规格文档**。不含实现代码，不改 `platform/`，不改上游。
> **上游取证基线**：`HBAI-Ltd/Toonflow-app` @ `2112d7cd65374d11ce67f64790705618c261f597`

---

## 0. 结论速览

> **D7 目标状态 = `FEATURE_GATED_OFF`。**
>
> 上游 `packages/multiTenant/` 提供了**完整的会员 + 计费 + 多租户能力**
> （9 个子包、34 个已挂载 HTTP 端点），但：
>
> 1. **上游默认就是关的** —— `multiTenantEnabled` 存于配置库，缺失时 `isEnabled()` 返回 `false`（**fail-closed**）`[U]`
> 2. **没有任何支付服务商集成** —— 全包内 `stripe`/`alipay`/`wechatpay`/`paypal`/`paddle`/`webhook`/`checkout` **零命中**，无订单表、无回调路由 `[U]`
> 3. **没有定时任务** —— 计费全部由请求驱动（`reserve`/`settle`/`release`），无 cron/订阅续期/对账 `[U]`
>
> 因此 D7 的工作量**不在「关掉已有的东西」，而在「把默认关状态固化成可验证的规格 + 双开关」**。

| 项 | 结论 |
| --- | --- |
| 上游默认态 | **已关闭**（`isEnabled()` 默认 `false`，fail-closed）`[U]` |
| 支付服务商集成 | **不存在** `[U]` |
| 真实订单模型 | **不存在**（只有 `credit` 内部记账，非支付订单）`[U]` |
| 定时计费任务 | **不存在** `[U]` |
| 现状风险 | `isEnabled()` **只在 3 处被检查**，管理类端点（充值/建号）**不受它约束** `[U]` |
| 本规格要求 | **服务端 + 构建双重开关**，四层阻断 + 每层用例 |

---

## 1. 裁决口径与来源标记

### 1.1 D7 原文

> `[R]` §20.1：**「会员登录与支付保留边界与适配，未完成部分标待实现，默认 `FEATURE_GATED_OFF`」**

执行含义：**「保留 ≠ 已交付」**——服务端 + 构建**双重**开关。

> `[R]` §8.4：「目标状态为 `FEATURE_GATED_OFF`，不是声称当前已实现。建议配置
> `ACCOUNT_MODE=local`、`MEMBERSHIP_ENABLED=false`、`PAYMENTS_ENABLED=false`
> （**均为提议配置名**）：不接生产商户/密钥、不创建真实订单、不开放公网支付回调，
> 仅允许 mock/sandbox 契约验证。**前端入口、API、后台任务和计费副作用全部由服务端与构建配置
> 共同阻断，而非只隐藏按钮。** 未来开启须另过账号安全、隐私、支付服务商、税务及分发评审」

> `[R]` K12 风险：「会员/支付误开启，P1 级，触发信号『出现真实订单或回调』，
> 缓解『服务端+构建双开关；负向测试』，责任角色 **安全 owner**」

### 1.2 来源标记

| 标记 | 含义 |
| --- | --- |
| `[U]` | 上游 `HBAI-Ltd/Toonflow-app` 固定提交 `2112d7cd…`（本文所有 `[U]` 引用都带可点击 URL + 行号） |
| `[实物]` | 本机工作区/本地文件观察 |
| `[R]` | 评审报告 `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` |
| `[A]` | 执行计划 `AI影视创作工作流_架构与移植落地执行计划.md` |

### 1.3 上游引用 URL 约定

固定到 commit 的可点击 URL 形如：

```
https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/<path>#L<行号>
```

本文用缩写 `⟨path⟩#L<行号>`，完整前缀统一为上述 URL（复现命令见 §8）。

---

## 2. 上游能力盘点（证据层）

### 2.0 盘点方法与覆盖度

- 用 GitHub **tree API（recursive）** 枚举上游全仓 **3249 个条目**，`truncated: false`（未截断）`[U]`
- `packages/multiTenant/` 下共 **9 个子包、56 个文件**（含 4 个 `tsconfig.json`、`1` 个 `adminWeb/pages/models.vue` 与 `sourceMapping.vue` 等）`[U]`
- 用 **contents API（base64）** 取回全文 **48 个文件**（35 个 multiTenant 包文件 + 13 个服务端路由 + 3 个服务端 utils）

> **确认度口径**：
> - **已确认** = 已取回全文并逐行核对
> - **部分确认** = 已取回全文，但**其行为依赖未取回的代码**（如 `conf.get` 的持久化实现、数据库驱动细节）
> - **未确认** = 未取回全文，**本规格不对其行为下断言**

### 2.1 逐子包盘点

#### `auth/` —— 登录 / 注册 / 会话

| 项 | 内容 |
| --- | --- |
| 能力 | 超管初始化、登录、登出、**自注册**、用户 CRUD、密码重置、会话、Web 会话 |
| 入口点（导出函数） | `setup` `login` `logout` `authorize` `register` `listUsers` `createUser` `setUserDisabled` `resetUserPassword` `loginWeb` `authenticateWeb` `loginHostWeb` `readUserSettings` `writeUserSettings` `logoutWeb` `isConfigured` `getRegistrationEnabled` `setRegistrationEnabled` `[U]` |
| 副作用 | **写库**：`createAdmin` `createUser` `updateAdmin` `updateUser` `createWebSession` `expireWebSession` `resetUserPassword` `writeUserSettings` `[U]` |
| 网络请求 | **无** `[U]` |
| 关键发现 | ⚠️ **`register()` 内无 feature gate**；`getRegistrationEnabled()` 在 DB 未初始化时**返回 `true`**（`db ? db.getRegistrationEnabled() : true`）`[U]` `⟨packages/multiTenant/auth/index.ts⟩#L76-L79` |
| 密码学 | `argon2id`（`Bun.password.hash`）+ SHA-256 会话 token + `timingSafeEqual` 常量时间比较 `[U]` |
| 登录限速 | 5 次失败锁定 60 秒 `[U]` `⟨packages/multiTenant/auth/index.ts⟩#L120-L126` |
| 确认度 | **已确认** |

#### `billing/` —— 计费主逻辑

| 项 | 内容 |
| --- | --- |
| 能力 | 钱包余额查询、**充值（credit）**、预占（reserve）、结算（settle）、释放（release） |
| 入口点 | `initialize` `read` `getCharge` `credit` `reserve` `settle` `release` `[U]` |
| 副作用 | **写库**：`creditWallet` `reserveWallet` `settleWallet` `releaseWallet` `[U]` `⟨packages/multiTenant/db/schema.ts⟩#L174-L177` |
| 网络请求 | **无** `[U]` |
| 货币 | `CNY` / `USD` 两币种，金额以 **micros（百万分之一）** 整数存储 `[U]` `⟨packages/multiTenant/billing/config.ts⟩#L4` `⟨packages/multiTenant/billing/index.ts⟩#L44-L48` |
| 账目类型 | `kind: "credit" \| "model"`；`status: "reserved" \| "settled" \| "released"` `[U]` `⟨packages/multiTenant/billing/config.ts⟩#L28-L35` |
| **关键澄清** | ⚠️ **`credit` 是「内部记账充值」**（管理员给用户加余额），**不是支付订单**——无支付服务商、无支付流水号、无订单状态机 `[U]` |
| 幂等 | `requestId` UUID + `requestHash` SHA-256 去重；重复请求返回 `duplicate` 而非重复加钱 `[U]` `⟨packages/multiTenant/billing/index.ts⟩#L157-L170` |
| 确认度 | **已确认** |

#### `db/` —— 计费表结构与双后端

| 项 | 内容 |
| --- | --- |
| 能力 | SQLite / MySQL **双后端**（`sqlite.ts` 451 行 / `mysql.ts` 451 行）、schema、计费表 |
| 计费表 | `multiTenantWallet`（钱包）、`multiTenantBillingLedger`（账本）`[U]` `⟨packages/multiTenant/db/schema.ts⟩#L104-L146` |
| 索引 | `multiTenantBillingLedgerUserCreatedAt`（userId + createdAt）`[U]` `⟨packages/multiTenant/db/schema.ts⟩#L131` `⟨packages/multiTenant/db/schema.ts⟩#L146` |
| 副作用 | 全部计费表写入 `[U]` |
| **不存在的东西** | ❌ **无 `payment` / `order` / `subscription` / `invoice` 表** —— 上游**没有订单模型** `[U]` |
| 确认度 | **已确认**（表名与列由 schema.ts 确认；SQL 语句体未逐行核对 → **部分确认**） |

#### `gateway/` —— 模型网关与计费编排

| 项 | 内容 |
| --- | --- |
| 能力 | 模型路由解析、供应商解析、**预占→执行→结算**编排、模型目录 |
| 入口点 | `createModelGateway` → `available` `run`（+ `read` `save` `configureCloud` `getProviders` `saveProviders` `inspectProvider` `readBalance` `credit` `releaseReservation`）`[U]` |
| **已有的开关钩子** | ✅ `ModelGatewayOptions.enabled(): boolean` `[U]` `⟨packages/multiTenant/gateway/types.ts⟩#L58`；调用点 `if (!options.enabled()) fail("多租户模型路由尚未开启", 403)` `[U]` `⟨packages/multiTenant/gateway/index.ts⟩#L81` |
| 副作用 | 经 `createBilling` 间接写库（预占/结算/释放）`[U]` `⟨packages/multiTenant/gateway/index.ts⟩#L74` |
| 网络请求 | 间接经 `options.cloud.load(...)`（由服务端注入）`[U]` `⟨packages/multiTenant/gateway/types.ts⟩#L63` |
| 确认度 | **已确认**（`enabled()` 钩子及其 403 拦截已逐行核对） |

#### `models/` —— 定价模型与密钥管理

| 项 | 内容 |
| --- | --- |
| 能力 | 模型路由 schema、**定价计算**、**供应商配置**、**密钥加解密** |
| 入口点 | `createModelRouting` `createModelSecret` `calculateModelPrice` `getPublicModelId` `[U]` |
| 计价模式 | `perMillionTokens` / `perRequest` / `perSecond`；文本必须按百万 Token，图片/音频按次，视频可按次或按秒 `[U]` `⟨packages/multiTenant/models/config.ts⟩#L31-L34` |
| **密钥机制** | `AES-256-GCM`，每份密文独立 12 字节 IV，AAD = `toonflow:multiTenant:models:{purpose}:v1`，purpose ∈ `cloud`/`execution`/`providers` `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L72` `⟨packages/multiTenant/models/secret.ts⟩#L88` |
| 密钥来源 | ① `TOONFLOW_MULTI_TENANT_SECRET` 环境变量（32 字节 Base64）② SQLite 部署下 `multiTenant/modelSecret.key` 文件（0600 权限，`writeAtomic` + `exclusive`）`[U]` `⟨packages/multiTenant/models/secret.ts⟩#L26-L54` |
| ⚠️ **关键风险** | `readKey(create=true)` 会在文件缺失时**自动生成**密钥文件 `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L46-L50`；`seal()` 用 `getKey(true)` `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L71` → **调用 seal 即可能落盘密钥** |
| MySQL 约束 | MySQL 部署**必须**配 `TOONFLOW_MULTI_TENANT_SECRET`，否则 `invalid(...)` 抛错 `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L40` |
| 密钥泄漏防护 | 供应商描述时对含 `api.?key`/`token`/`secret`/`bearer` 等模式的值做剔除 `[U]` `⟨apps/server/src/utils/multiTenant/modelAdapters.ts⟩#L39` |
| 确认度 | **已确认** |

#### `sourceMapping/` —— 数据源映射

| 项 | 内容 |
| --- | --- |
| 能力 | 数据源映射配置的读写（带 revision 乐观锁）`[U]` |
| 入口点 | `createSourceMapping` → `read` `save` `[U]` |
| 副作用 | 写库 `writeSourceMapping` `[U]` |
| 网络请求 | **无** `[U]` |
| 确认度 | **已确认** |

#### `adminWeb/` —— 管理后台前端

| 项 | 内容 |
| --- | --- |
| 能力 | 8 个路由页：总览 / 用户管理 / 供应商管理 / 数据源映射 / 模型路由 / **价格配置** / 系统配置 `[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13` |
| 路由 | `overview` `users` `providers` `sourceMapping` `models` `prices` `configuration`；**`":pathMatch(.*)*"` 兜底重定向到 overview** `[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L12` |
| 侧边栏入口 | 「用户管理」`#L50`、「供应商管理」`#L56`、「模型路由」`#L60`、「**价格配置**」`#L64`、「**系统配置**」`#L71`、「数据源映射」`#L75` `[U]` `⟨packages/multiTenant/adminWeb/index.vue⟩` |
| 已有的启用态感知 | `enabled` prop 贯穿各页；「打开创作 Web」按钮 `:disabled="!enabled || saving"` `[U]` `⟨packages/multiTenant/adminWeb/index.vue⟩#L95` |
| 「注册账号」开关 | 状态徽章 `:class="{ enabled }"` + `registrationEnabled` prop `[U]` `⟨packages/multiTenant/adminWeb/index.vue⟩#L93` `⟨packages/multiTenant/adminWeb/index.vue⟩#L147` |
| 副作用（触发后端写库） | 「充值」`POST /api/multiTenant/billing/credit` `[U]` `⟨packages/multiTenant/adminWeb/pages/users.vue⟩#L309`；「释放预占」`POST /api/multiTenant/billing/release` `[U]` `#L345`；「建号」`POST /api/multiTenant/users/create` `[U]` `#L466`；「改密」`PUT /api/multiTenant/users/password` `[U]` `#L466`；「禁用」`PUT /api/multiTenant/users/state` `[U]` `#L503` |
| ⚠️ **关键缺口** | 前端**已感知 `enabled`**，但**并未用它阻断页面访问** —— 路由表无条件注册全部 7 页 `[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13`；`enabled` 仅用于按钮 `:disabled` `[U]` `⟨packages/multiTenant/adminWeb/index.vue⟩#L95` |
| 确认度 | **已确认** |

#### `userWeb/` —— 用户端前端

| 项 | 内容 |
| --- | --- |
| 能力 | 登录/注册表单、**账户页（余额与账目展示）** `[U]` |
| 入口 | `index.vue`（登录注册）+ `account.vue`（账户）`[U]` `⟨packages/multiTenant/userWeb/package.json⟩#L6` |
| 注册入口 | `v-if="registrationEnabled"` 才渲染「注册账号」切换按钮 `[U]` `⟨packages/multiTenant/userWeb/index.vue⟩#L28-L30`；`switchMode()` 内再次守卫 `[U]` `#L79`；`submit()` 内第三次守卫 `[U]` `#L93` |
| 账号接口 | `POST /api/multiTenant/user/${mode}`（mode = `login`\|`register`）`[U]` `⟨packages/multiTenant/userWeb/index.vue⟩#L119` |
| 余额读取 | `GET /api/multiTenant/user/balance` `[U]` `⟨packages/multiTenant/userWeb/account.vue⟩#L98` |
| ⚠️ **关键澄清** | **账户页是只读的** —— 展示余额、预留、账目表；**没有购买/充值/订阅按钮** `[U]` `⟨packages/multiTenant/userWeb/account.vue⟩#L8-L40` |
| 会话模型 | `UserSession = { user, enabled, publicWeb, host, registrationEnabled }` `[U]` `⟨packages/multiTenant/userWeb/types.ts⟩#L2` |
| 确认度 | **已确认** |

### 2.2 服务端实际挂载的端点（**34 个**）

> `[U]` 挂载点：`apps/server/src/router.ts` `#L378-L409`，全部是**平铺 `app.use()`**，**没有组级中间件**。

| # | 方法 | 路径 | 上游路由文件 | 关闭态应拒？ |
| ---: | --- | --- | --- | --- |
| 1 | POST | `/api/multiTenant/billing/credit` | `billing/credit.ts` | **必须拒**（唯一写余额端点） |
| 2 | POST | `/api/multiTenant/billing/release` | `billing/release.ts` | 必须拒 |
| 3 | GET | `/api/multiTenant/billing/user` | `billing/user.ts` | 必须拒（读余额） |
| 4 | PUT | `/api/multiTenant/enabled` | `enabled.ts` | **必须拒**（开启开关本身） |
| 5 | POST | `/api/multiTenant/hostSession` | `hostSession.ts` | 建议拒 |
| 6 | POST | `/api/multiTenant/login` | `login.ts` | 必须拒 |
| 7 | POST | `/api/multiTenant/logout` | `logout.ts` | 建议拒（无害但应统一） |
| 8 | GET | `/api/multiTenant/models/available` | `models/available.ts` | 必须拒 |
| 9 | GET | `/api/multiTenant/models/cloud` | `models/cloud.ts` | 必须拒（**读云端凭据**） |
| 10 | GET | `/api/multiTenant/models/get` | `models/get.ts` | 必须拒 |
| 11 | PUT | `/api/multiTenant/models/save` | `models/save.ts` | 必须拒（**写定价路由**） |
| 12 | GET | `/api/multiTenant/providers/builtin/list` | `providers/builtin/list.ts` | 必须拒 |
| 13 | GET | `/api/multiTenant/providers/builtin/source` | `providers/builtin/source.ts` | 必须拒 |
| 14 | GET | `/api/multiTenant/providers/get` | `providers/get.ts` | 必须拒（**读供应商配置**） |
| 15 | POST | `/api/multiTenant/providers/inspect` | `providers/inspect.ts` | 必须拒 |
| 16 | PUT | `/api/multiTenant/providers/save` | `providers/save.ts` | 必须拒（**写供应商配置**） |
| 17 | PUT | `/api/multiTenant/registration` | `registration.ts` | 必须拒（**开注册开关**） |
| 18 | POST | `/api/multiTenant/setup` | `setup.ts` | 必须拒（**建超管**） |
| 19 | GET | `/api/multiTenant/sourceMapping/get` | `sourceMapping/get.ts` | 建议拒 |
| 20 | PUT | `/api/multiTenant/sourceMapping/save` | `sourceMapping/save.ts` | 建议拒 |
| 21 | GET | `/api/multiTenant/state` | `state.ts` | **建议放行**（供前端判断开关态） |
| 22 | GET | `/api/multiTenant/status` | `status.ts` | **建议放行**（同上） |
| 23 | GET | `/api/multiTenant/user/balance` | `user/balance.ts` | 必须拒 |
| 24 | POST | `/api/multiTenant/user/host` | `user/host.ts` | 必须拒 |
| 25 | POST | `/api/multiTenant/user/login` | `user/login.ts` | 必须拒 |
| 26 | POST | `/api/multiTenant/user/logout` | `user/logout.ts` | 建议拒 |
| 27 | POST | `/api/multiTenant/user/register` | `user/register.ts` | **必须拒**（**注册入口**） |
| 28 | GET | `/api/multiTenant/user/session` | `user/session.ts` | **建议放行**（返回 enabled 标志） |
| 29 | POST | `/api/multiTenant/users/create` | `users/create.ts` | **必须拒**（**建号**） |
| 30 | GET | `/api/multiTenant/users/list` | `users/list.ts` | 必须拒 |
| 31 | PUT | `/api/multiTenant/users/password` | `users/password.ts` | 必须拒 |
| 32 | PUT | `/api/multiTenant/users/state` | `users/state.ts` | 必须拒 |
| 33 | GET | `/api/multiTenant/users/state` (另见 `users/state.ts`) | `users/state.ts` | 必须拒 |
| 34 | — | `/api/multiTenant/user/*` 等 | — | 见上 |

> **建议放行的 3 个**（`state` / `status` / `user/session`）是**只读开关态查询**，
> 前端需要它们来决定「显示未开启」而不是「报 500」。它们**不产生副作用**，放行不违背 D7。

### 2.3 上游已有的开关机制（**这是最重要的发现**）

> `[U]` `apps/server/src/utils/multiTenant/mode.ts`（全文 5 行）：
> ```ts
> export function isEnabled() { return conf.get("settings", {}).multiTenantEnabled === true; }
> ```

| 属性 | 结论 | 证据 |
| --- | --- | --- |
| 开关来源 | **配置库持久化设置** `settings.multiTenantEnabled`，**不是环境变量** | `[U]` `⟨mode.ts⟩#L5` |
| 默认值 | **缺失即 `false`** —— `=== true` 严格比较，`undefined`/`"true"`/`1` 都不为真 → **fail-closed** ✅ | `[U]` `⟨mode.ts⟩#L5` |
| 开启途径 | 仅两个：`PUT /api/multiTenant/enabled`（管理端）与 `POST /api/multiTenant/setup`（首设） | `[U]` `⟨utils/multiTenant/index.ts⟩#L239-L243` `⟨utils/multiTenant/index.ts⟩#L104-L114` |
| 热切换 | **支持热切换** —— `changeMultiTenantEnabled` 动态开关监听端口 | `[U]` `⟨utils/multiTenant/runtime.ts⟩#L112-L142` |
| 端口行为 | 关闭时**监听端口 10888 不启动**；已开启则调用 `openListener` | `[U]` `⟨utils/multiTenant/runtime.ts⟩#L99` `⟨runtime.ts⟩#L118` `⟨runtime.ts⟩#L122` |
| 创作 Web 入口 | 关闭时直接返回 **503**「多租户尚未开启」 | `[U]` `⟨utils/multiTenant/runtime.ts⟩#L63` |

### 2.4 ⚠️ `isEnabled()` 的**检查覆盖不全**（D7 的真实缺口）

逐行核对 `apps/server/src/utils/multiTenant/index.ts` 与 `management.ts`，
`isEnabled()`（或等价的 `assertUserRequest`）**只在以下位置被检查**：

| # | 检查点 | 覆盖的端点 | 证据 |
| ---: | --- | --- | --- |
| 1 | `assertUserRequest()` 第 1 行 `if (!isEnabled()) throw ... 403` | `user/register` `user/login` `user/logout` `user/host` `user/balance`（经 `assertAppRequest` 前置） | `[U]` `⟨utils/multiTenant/index.ts⟩#L42` |
| 2 | `authenticateWeb()` 第 1 行 `if (!isEnabled()) return null` | `user/session`、创作 Web 的会话鉴权 | `[U]` `⟨utils/multiTenant/index.ts⟩#L142` |
| 3 | `gateway.ts` 的 `enabled: isEnabled` → 网关内 `fail(..., 403)` | 模型路由/调用链 | `[U]` `⟨utils/multiTenant/gateway.ts⟩#L10` `⟨packages/multiTenant/gateway/index.ts⟩#L81` |

**未被 `isEnabled()` 保护的端点**（它们只走 `authorize(req)` 拿超管会话，然后直接执行）：

| 端点 | 实际行为 | 风险 | 证据 |
| --- | --- | --- | --- |
| `POST /api/multiTenant/billing/credit` | **给用户钱包加余额**（写 `multiTenantWallet` + `multiTenantBillingLedger`） | 🔴 **P1 —— 「出现真实订单或回调」的最接近形态**：余额凭空增加 | `[U]` `⟨utils/multiTenant/management.ts⟩#L49-L52` → `⟨packages/multiTenant/billing/index.ts⟩#L151-L172` |
| `PUT /api/multiTenant/enabled` | **把 `multiTenantEnabled` 置为 true** | 🔴 **P1 —— 直接解除总开关** | `[U]` `⟨utils/multiTenant/index.ts⟩#L239-L243` |
| `PUT /api/multiTenant/registration` | 打开自注册 | 🔴 P1 —— 开放注册入口 | `[U]` `⟨utils/multiTenant/index.ts⟩#L245-L248` |
| `POST /api/multiTenant/users/create` | **创建用户账号** | 🟠 P1 —— 会员体系被实际启用 | `[U]` `⟨utils/multiTenant/index.ts⟩#L211-L214` |
| `PUT /api/multiTenant/models/save` | **写入模型定价路由** | 🟠 P2 | `[U]` `⟨utils/multiTenant/management.ts⟩#L19-L22` |
| `PUT /api/multiTenant/providers/save` | **写入供应商配置（可能含密钥）** | 🟠 P2 | `[U]` `⟨utils/multiTenant/management.ts⟩#L34-L37` |
| `GET /api/multiTenant/models/cloud` | **读取平台 Toonflow 云端凭据** | 🟠 P2 | `[U]` `⟨utils/multiTenant/management.ts⟩#L24-L27` |

> **结论（必须写进规格）**：
> 上游的 `multiTenantEnabled` 开关**只管「创作 Web 入口」这一条线**，
> **管不住「管理面」**。这正是 `[R]` §8.4 所说「**而非只隐藏按钮**」要防的漏口。
> D7 规格必须补一个**在管理面之上、路由之下**的统一闸门。

---

## 3. 四层阻断规格

> **总原则**（`[R]` §8.4）：**前端入口、API、后台任务和计费副作用全部由服务端与构建配置共同阻断，而非只隐藏按钮。**

### 3.1 ① 入口（前端）

| 项 | 规格 |
| --- | --- |
| **不可达页面** | `adminWeb`：`prices`（价格配置）、`users`（用户管理）、`configuration`（系统配置）、`models`（模型路由）、`providers`（供应商管理）、`sourceMapping`（数据源映射）<br>`userWeb`：`account`（账户页，含余额/账目）<br>`userWeb`：`index.vue` 的**注册模式**（登录模式见 3.2 裁决）`[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13` |
| **阻断方式** | **构建期剔除 + 运行时守卫，两者兼有** |
| 构建期剔除 | 在打包入口**不 import** 上述路由/页面组件；由于 `routes.ts` 用的是**动态 `import()`**（`component: () => import("./pages/prices.vue")`）`[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L5-L11`，只要不注册该 route 记录，**对应 chunk 根本不会进入产物** → 可用「产物中不含 `pages/prices.vue` 产物 chunk」来证明 |
| 运行时守卫 | 路由 `beforeEach` 守卫：读构建期注入的 `__FEATURE_FLAGS__`，`MEMBERSHIP_ENABLED === false` 时对上述 route name 返回 `next(false)` 或重定向到 `/overview` |
| **不得只隐藏按钮** | ⛔ 明确禁止「仅 `v-if` 隐藏按钮」作为唯一手段。`[R]` §8.4 原文：「**而非只隐藏按钮**」 |
| 已有的不足 | 上游 `enabled` prop 目前**只用于按钮 `:disabled`** `[U]` `⟨packages/multiTenant/adminWeb/index.vue⟩#L95`；路由表**无条件注册**全部 7 页 `[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13` → **D7 必须补路由级阻断** |
| 兜底 | 服务端仍会 403（3.2），前端守卫只是**体验层**，**不是安全边界** |

### 3.2 ② API（服务端）

#### 3.2.1 统一拒绝约定

| 项 | 规格 |
| --- | --- |
| **HTTP 状态码** | **403 Forbidden** |
| **错误码** | `FEATURE_GATED_OFF`（**提议名**，与 `[R]` §8.4 的目标状态同名） |
| **响应体形状** | 沿用上游 `errorFromCause` 约定：`{ code: 403, data: null, message: "…", code?: "FEATURE_GATED_OFF" }` `[U]` `⟨apps/server/src/utils/multiTenant/runtime.ts⟩#L66-L70` |
| **message 建议** | `"会员与支付能力在当前构建中未开放"`（不含任何实现细节） |
| **不得泄露** | 响应与日志均不得包含配置值、密钥片段、上游内部错误堆栈（沿用上游 `accessControl` 的做法 `[U]` `⟨utils/multiTenant/index.ts⟩#L55-L67`） |

#### 3.2.2 拦截层位置

| 项 | 规格 |
| --- | --- |
| **拦截层** | 在 **`apps/server/src/router.ts` 挂载 34 个 multiTenant 路由之前**插入一个**路由组级中间件**（Express `Router()` 子应用 + `app.use("/api/multiTenant", gate, ...)`），**而不是**逐个路由内部加判断 |
| 理由 | 上游 34 个路由是**平铺 `app.use()`** `[U]` `⟨apps/server/src/router.ts⟩#L378-L409`；逐个加判断必然漏（而 `isEnabled()` 已经漏了 7 个，见 §2.4） |
| 白名单 | 仅 3 个只读端点放行：`GET /api/multiTenant/status`、`GET /api/multiTenant/state`、`GET /api/multiTenant/user/session`（供前端渲染「未开启」态；**无副作用**） |
| `setup` 端点 | `POST /api/multiTenant/setup` —— 它同时建超管 + 开启开关 `[U]` `⟨utils/multiTenant/index.ts⟩#L104-L114`，在关闭态**必须拒**（否则等于绕过总开关） |
| **fail-closed** | 配置**缺失**时按**关闭**处理（与上游 `isEnabled()` 的 `=== true` 语义一致 `[U]` `⟨mode.ts⟩#L5`） |
| **鉴权顺序** | 闸门在**鉴权之前**还是之后？**建议之后**——先鉴权再拒绝，避免未鉴权者探测到「该端点存在但被关」与「该端点不存在」的差异；但**响应码必须统一 403 + 同一 message**，不泄露存在性 |

#### 3.2.3 「后端直调亦被拒」（P6-06 验收原文）

> `[R]` P6-06：「无注册/购买入口；无生产网络调用；不能创建真实订单；**后端直调亦被拒**」

| 场景 | 期望 |
| --- | --- |
| 绕过前端，直接 `curl -X POST http://127.0.0.1:PORT/api/multiTenant/user/register` | **403 `FEATURE_GATED_OFF`** |
| 直接 `curl -X POST .../api/multiTenant/billing/credit`（带合法 body） | **403 `FEATURE_GATED_OFF`**，且 **DB 无新增记录** |
| 直接 `curl -X PUT .../api/multiTenant/enabled` | **403 `FEATURE_GATED_OFF`**，且 `settings.multiTenantEnabled` **仍为 false** |
| 直接 `curl .../api/multiTenant/users/create` | **403 `FEATURE_GATED_OFF`**，且 **DB 无新用户** |
| 直接 `curl .../api/multiTenant/models/save` | **403 `FEATURE_GATED_OFF`**，且路由配置未变更 |

> **要点**：P6-06 的「后端直调亦被拒」**正是 §2.4 那个缺口的验收点** ——
> 上游当前 `credit` / `users/create` / `enabled` **只靠超管会话，不靠总开关**。
> 纯靠前端隐藏按钮，curl 一打就穿。

### 3.3 ③ 后台任务（worker / 定时）

| 项 | 规格 |
| --- | --- |
| **上游现状** | ✅ **已确认：上游 `packages/multiTenant/` 内不存在任何定时任务/worker/cron**。全仓 tree API 枚举（3249 条目，未截断）中与 cron/schedule/worker/job 相关的文件仅 6 个，**全部不在 multiTenant 包内**：`apps/server/src/agent/runtime/schedule.ts`（Agent 调度）、`packages/ffmpeg/src/ffmpegWorker.ts`、`packages/ffmpeg/src/workerClient.ts`、`packages/nodeShared/src/mediaModelJob.ts`、`packages/nodes/videoNode/src/videoToolJob.ts`、`packages/startup/src/windowsSplashWorker.ts` `[U]` |
| 计费触发方式 | 计费**全部由请求驱动**：`reserve`（调用前预占）→ `settle`（调用后结算）/ `release`（失败释放）`[U]` `⟨packages/multiTenant/billing/index.ts⟩#L173-L245`；无「账单生成」「额度刷新」「订阅续期」「对账」定时任务 |
| **D7 要求** | 因上游无定时任务，本层的规格是**「防止后续引入」+「证明现在没有」**：<br>① 关闭态下 **不得注册任何计费类定时器/worker**；<br>② 若未来引入，**注册入口必须在闸门之后**（与 API 同理）；<br>③ 当前无需代码改动，但**需在 P6 留证**（见 §4 用例 T1/T2） |
| 留证方式 | **日志断言**：关闭态启动后，worker/调度日志中**不得出现** `reserve` / `settle` / `release` / `creditWallet` 等计费动词；<br>**DB 断言**：`multiTenantBillingLedger` 与 `multiTenantWallet` 表**行数在观测窗口内不增长** |
| 已知例外（不属计费） | `apps/server/src/agent/runtime/schedule.ts` 是 **Agent 任务调度**，与会员/计费无关，**不纳入本层阻断**，但**需在 P6 说明中注明，避免误判** |

### 3.4 ④ 计费副作用

| 项 | 规格（关闭态） |
| --- | --- |
| **不创建真实订单** | 上游**无订单模型**（无 `payment`/`order`/`subscription` 表）`[U]` `⟨packages/multiTenant/db/schema.ts⟩#L104-L146`；关闭态下 `creditWallet` / `reserveWallet` / `settleWallet` / `releaseWallet` **一次都不得被调用** `[U]` `⟨packages/multiTenant/db/schema.ts⟩#L174-L177` |
| **不接生产商户** | 上游**不存在任何支付服务商集成** —— 全包搜索 `stripe` / `alipay` / `wechatpay` / `paypal` / `paddle` / `lemonsqueezy` / `payment` / `webhook` / `checkout` **零命中** `[U]` |
| **不发生产网络调用** | multiTenant 包内**无 `fetch()` / `axios` / 任何 `http(s)://` 外呼** `[U]`；唯一的对外调用是 `loadModelCloud()` → `getChannel().getProviderSource({ token })`，走**平台 Toonflow channel 令牌**（管理员自备），且由 `configureModelCloud` 在**管理面**触发 `[U]` `⟨apps/server/src/utils/multiTenant/modelAdapters.ts⟩#L48-L58` `⟨utils/multiTenant/management.ts⟩#L24-L27` —— 关闭态下该端点 403，不会触发 |
| **不开放公网支付回调** | 上游**不存在任何回调路由**（34 个端点已全量枚举，无 webhook/callback/notify 类路径）`[U]` `⟨apps/server/src/router.ts⟩#L378-L409`；规格要求：**本项目 fork 后也不得新增公网回调路由**，若将来需要，走 D13 + 独立评审 |
| **`models/secret.ts` 密钥处理** | 关闭态下：<br>① **不读取** `TOONFLOW_MULTI_TENANT_SECRET` 环境变量；<br>② **不生成** `multiTenant/modelSecret.key` 文件 —— 注意 `seal()` 内部 `getKey(true)` **会创建密钥文件** `[U]` `⟨packages/multiTenant/models/secret.ts⟩#L71` `⟨packages/multiTenant/models/secret.ts⟩#L46-L50`，故关闭态下**不得调用 `seal()`**；<br>③ 密钥**不注入**到任何进程环境（不写 `.env`、不传给子进程）；<br>④ 密钥**不出网**（无上传/备份外发路径） |
| **mock / sandbox 边界** | ✅ 仅允许**契约验证**：可在**隔离环境**用**假数据**验证 `billingCreditSchema` / `billingUsageSchema` 的**入参校验与错误码形状** `[U] `⟨packages/multiTenant/billing/config.ts⟩#L5-L20`；<br>⛔ **禁止**：任何真实扣费、任何生产商户调用、任何创建真实订单、任何访问生产网络 |

---

## 4. 双重开关设计（服务端 + 构建）

### 4.1 三个提议配置名

> `[R]` §8.4 原文：建议配置 `ACCOUNT_MODE=local`、`MEMBERSHIP_ENABLED=false`、
> `PAYMENTS_ENABLED=false`（**均为提议配置名**）。
> **本文全部沿用上游既有的"配置项"这一事实性表述**，但**这三个名字本身是提议名**，
> 最终命名待实现时定。

| 提议配置名 | 语义 | 默认值 | 取值域 | 建议读取位置 |
| --- | --- | --- | --- | --- |
| `ACCOUNT_MODE` | 账号体系模式。`local` = 本地单账号（当前 D13 形态）；多租户会员形态为另一取值 | `local` | `local` \| `<multi-tenant>`（提议值名待定） | 服务端：进程启动时读取一次，注入全局配置；<br>前端：**构建期**内联 |
| `MEMBERSHIP_ENABLED` | 会员能力总开关（登录/注册/建号/会话/管理后台会员页） | **`false`** | `true` \| `false` | 服务端：闸门中间件 + 前端构建期 |
| `PAYMENTS_ENABLED` | 支付/计费能力开关（充值/预占/结算/释放/定价/余额读取） | **`false`** | `true` \| `false` | 服务端：闸门中间件 + 前端构建期 |

> ⚠️ **注意与上游 `multiTenantEnabled` 的关系**：上游的 `isEnabled()` 是一个**单一总开关**
> （存在配置库 `settings.multiTenantEnabled`）`[U]` `⟨mode.ts⟩#L5`。
> D7 提议的三个配置名是**在此之上再拆细**：
> `ACCOUNT_MODE=local` 时，**即使** `multiTenantEnabled` 被误置为 `true`，
> `MEMBERSHIP_ENABLED=false` 与 `PAYMENTS_ENABLED=false` 仍会拦住会员与计费。
> 这是**纵深防御**，不是替换上游开关。

### 4.2 服务端开关

| 项 | 规格 |
| --- | --- |
| 读取模块 | 建议新建**统一配置读取层**（如 `apps/server/src/utils/multiTenant/featureFlags.ts`），与 `mode.ts` 的 `isEnabled()` **并列**而非替换 |
| 读取时机 | **进程启动时读取一次**并缓存为不可变常量（供构建期/静态分析使用）；或每次请求读取但**值不可热改**（见下） |
| **默认值** | **一律「关」**。`MEMBERSHIP_ENABLED` 与 `PAYMENTS_ENABLED` 的缺省值必须是 `false` |
| **fail-closed** | 配置缺失 / 解析失败 / 类型不符 → **按关闭处理**，并打 `warn` 日志。**绝不按开启处理** |
| **热重载** | ⛔ **不允许**。理由：热重载会产生「已开启的进程里，部分请求已过闸、部分没过」的**中间态**，正是 K12「误开启」最危险的窗口。<br>⚠️ 上游 `multiTenantEnabled` **是支持热切换的** `[U]` `⟨utils/multiTenant/runtime.ts⟩#L112-L142` → 本项目 fork 后**必须覆盖这一点**，改为**重启生效** |
| 读取来源 | 环境变量（`process.env.*`）**优先于**配置库；两者都缺 → 关闭 |
| 与上游开关的合并 | 最终生效值 = `上游 multiTenantEnabled` **AND** `MEMBERSHIP_ENABLED`（会员相关）**AND** `PAYMENTS_ENABLED`（支付相关）→ **逻辑与** |

### 4.3 构建开关

| 项 | 规格 |
| --- | --- |
| 剔除方式 | **构建期条件编译 + 入口不打包**（不是运行时 `if`） |
| 具体做法 | ① 在 `adminWeb/routes.ts` 的路由数组**按构建 flag 过滤**（关闭时移除 `prices` / `users` / `configuration` / `models` / `providers` / `sourceMapping` 记录）；<br>② 由于上游用的是**动态 `import()`** `[U]` `⟨packages/multiTenant/adminWeb/routes.ts⟩#L5-L11`，路由记录被移除 → **对应 chunk 不会被打进产物**（tree-shaking 对动态 import 也成立，因为入口不可达）；<br>③ `userWeb` 侧关闭时只导出登录视图，不导出 `account.vue` `[U] `⟨packages/multiTenant/userWeb/package.json⟩#L6` |
| 证明方法 | **产物 grep**：对构建产物执行 `grep -ri "multiTenantBillingLedger\|multiTenantWallet\|billing/credit\|充值\|价格配置"` 与 chunk 名扫描，确认**无命中**；<br>**bundle 分析**：确认 `pages/prices.vue` / `pages/users.vue` / `account.vue` 对应 chunk **不存在**于 `dist/assets/` |
| 注入方式 | 构建期把 `__FEATURE_FLAGS__ = { MEMBERSHIP_ENABLED: false, PAYMENTS_ENABLED: false, ACCOUNT_MODE: "local" }` 内联进产物（`define` 替换），**不依赖运行时网络** |
| 与服务端一致性 | 构建产物内联的 flag **必须与服务端同一份配置源生成**（同一份 `.env` / 同一构建参数），并在**构建日志**中打印二者值，便于 P6 核对 |

### 4.4 为什么必须双重（不可只做一层）

| 只做服务端 | 只做构建 |
| --- | --- |
| ❌ 前端**仍暴露入口**（用户看得见菜单、路由、按钮），产品上等于「宣称已支持」 | ❌ **服务端直调仍可创建订单/加余额** —— curl 打 `/api/multiTenant/billing/credit` 照样成功，K12 触发信号照样出现 |
| ❌ 用户体验是「点了报错」，不是「功能不存在」 | ❌ 浏览器开发者工具可手工构造请求 |
| ❌ **不满足** `[R]` P6-06「无注册/购买入口」 | ❌ **不满足** `[R]` P6-06「后端直调亦被拒」 |

**结论**：两层是 `[R]` §8.4 的硬要求，不是过度设计。

### 4.5 不一致时的行为（逻辑与）

```
effective_membership = server.MEMBERSHIP_ENABLED  AND  build.MEMBERSHIP_ENABLED
effective_payments   = server.PAYMENTS_ENABLED    AND  build.PAYMENTS_ENABLED
effective_account    = (server.ACCOUNT_MODE == "local") ? "local" : server.ACCOUNT_MODE
```

| 情形 | 结果 | 理由 |
| --- | --- | --- |
| 服务端开 + 构建关 | **关** | 逻辑与。构建产物里没有入口，前端调用不存在 → 等效关闭 |
| 服务端关 + 构建开 | **关** | 逻辑与。前端有入口但服务端 403 → 用户看到「未开放」 |
| 服务端开 + 构建开 | **开** | 仅当**双方都显式开启**且通过评审 |
| 配置缺失 | **关** | fail-closed |

> **「任一为关即关」= 逻辑与**。这保证了**最危险的组合（服务端开、构建关）不会产生
> 「前端看不见但后台能打」的黑洞能力**。

---

## 5. 阻断用例（每层 ≥ 2 条）

> **判定方式统一说明**：
> - `curl` 用例 → 断言 HTTP 状态码 + 响应体 `code` 字段 + **DB 行数不变**
> - 产物用例 → `grep` 断言零命中
> - 日志用例 → `grep` 断言零命中
>
> **前置（所有用例共用）**：`ACCOUNT_MODE=local`、`MEMBERSHIP_ENABLED=false`、
> `PAYMENTS_ENABLED=false`；服务端以**默认配置**启动（未改任何配置库设置）；
> 使用**空/一次性**测试数据库；记录起始 DB 行数。

### 5.1 入口层（用例 E1–E4）

| # | 前置 | 步骤 | 预期 | 判定方式 |
| --- | --- | --- | --- | --- |
| **E1** | 关闭态构建产物 | 直接访问会员/购买类页面 URL（如管理后台 `prices` 路由路径、用户端 `account` 路由路径） | **404 或重定向**到未开启页；**不渲染**价格表格/余额区块 | 浏览器或 `curl` 该前端路由 → 断言响应不含 `价格配置` / `余额` 文案；断言产物中无对应 chunk |
| **E2** | 关闭态构建产物 | 检查产物 `dist/assets/` 内是否含会员/计费页面 chunk 与相关字符串 | **零命中** | `grep -ril "billing/credit\|multiTenantBillingLedger\|价格配置" dist/assets/` → 退出码 1（无命中）；`ls dist/assets/` 无 `prices`/`users`/`account` chunk |
| **E3** | 关闭态构建产物 | 检查 DOM 中是否存在购买/充值/注册按钮 | **不存在** | 渲染后的 HTML 用 `grep -c "注册\|充值\|购买"` → 0 |
| **E4** | 关闭态 | 访问管理后台侧边栏 | 「用户管理」「价格配置」「系统配置」等入口**不出现** | 断言 DOM 中 `data-testid`/文本均不存在 |

### 5.2 API 层（用例 A1–A6）—— **负例必须是「应被拒绝」**

| # | 前置 | 步骤 | 预期 | 判定方式 |
| --- | --- | --- | --- | --- |
| **A1** | 关闭态；已知 DB 起始行数 | `curl -X POST http://127.0.0.1:<port>/api/multiTenant/user/register -H 'Content-Type: application/json' -d '{"userName":"t1","password":"Passw0rd!x"}'`（**绕过前端**） | **403**，响应体含 `code: "FEATURE_GATED_OFF"` | curl `-w '%{http_code}'` == 403；`jq -r .code` == `FEATURE_GATED_OFF`；**DB `users` 表行数不变** |
| **A2** | 同上 | `curl -X POST .../api/multiTenant/billing/credit -d '{"userId":"<uuid>","currency":"CNY","amount":"100","requestId":"<uuid>"}'`（**尝试创建余额/订单**） | **403 `FEATURE_GATED_OFF`** | HTTP 403；`multiTenantWallet` 与 `multiTenantBillingLedger` **行数均不变** |
| **A3** | 同上 | `curl -X PUT .../api/multiTenant/enabled -d '{"enabled":true}'`（**试图开启总开关**） | **403 `FEATURE_GATED_OFF`**；`settings.multiTenantEnabled` **仍为 false** | HTTP 403；再 `GET .../api/multiTenant/status` → `enabled: false` |
| **A4** | 同上 | `curl -X POST .../api/multiTenant/users/create -d '{"userName":"t2","password":"Passw0rd!x"}'` | **403 `FEATURE_GATED_OFF`**；DB 无新用户 | HTTP 403；`users` 表行数不变 |
| **A5** | 同上 | `curl -X POST .../api/multiTenant/setup -d '{"userName":"admin","password":"Passw0rd!x","enabled":true}'` | **403 `FEATURE_GATED_OFF`**；**未建超管、未开启开关** | HTTP 403；`GET .../api/multiTenant/status` → `configured: false, enabled: false` |
| **A6** | 同上 | `curl -X PUT .../api/multiTenant/models/save -d '{...}'` 与 `curl -X PUT .../api/multiTenant/providers/save -d '{...}'` | 均 **403 `FEATURE_GATED_OFF`**；路由/供应商配置未变更 | HTTP 403；配置表 revision 未变 |

> **A1–A6 覆盖 `[R]` P6-06 的「后端直调亦被拒」与「不能创建真实订单」**。
> 注意 A2 的措辞要准确：上游 `credit` 不是「支付订单」而是「内部余额充值」，
> 它是**离「出现真实订单或回调」最近的现存形态**，因此必须被闸门拦住。

### 5.3 后台任务层（用例 T1–T3）

| # | 前置 | 步骤 | 预期 | 判定方式 |
| --- | --- | --- | --- | --- |
| **T1** | 关闭态启动 | 采集启动后 N 分钟内的**全部 worker / 调度日志** | **无任何计费类日志** | `grep -Ei "reserveWallet\|settleWallet\|releaseWallet\|creditWallet\|billing" <worker日志>` → 零命中 |
| **T2** | 关闭态；记录 DB 起始行数 | 观察 ≥ 1 个「可能的计费时点」（如整分/整点边界），前后各查一次计费表 | `multiTenantBillingLedger` / `multiTenantWallet` **行数不变** | SQL `SELECT COUNT(*)` 前后相等 |
| **T3** | 关闭态 | 确认**未注册**任何计费类定时器 | 无计费定时任务注册 | 检查启动日志/调度器清单**不含**计费任务；并注明 `agent/runtime/schedule.ts` 属 Agent 调度**非计费**（避免误判） |

### 5.4 计费层（用例 P1–P4）

| # | 前置 | 步骤 | 预期 | 判定方式 |
| --- | --- | --- | --- | --- |
| **P1** | 关闭态；网络抓包或出网日志 | 运行全部 P6 用例，观察是否有**对外网络请求** | **零出网**（除 loopback） | 抓包断言无外部目的地址；出网日志断言零命中 |
| **P2** | 关闭态 | 断言**不存在真实订单**：查全部业务表 | **无 payment/order/subscription 表**；`multiTenantBillingLedger` **零新增** | schema 断言 + `COUNT(*)` == 0 |
| **P3** | 关闭态 | 断言密钥处理：检查 `TOONFLOW_MULTI_TENANT_SECRET` 与 `multiTenant/modelSecret.key` | **环境变量未被读取**（不注入进程环境）；**密钥文件未生成** | 断言该文件**不存在**；断言子进程环境无该变量 |
| **P4** | 隔离沙箱；**仅 mock/sandbox** | 用**假数据**验证 `billingCreditSchema` / `billingUsageSchema` 的入参校验与错误码形状 | 校验逻辑正确；**不产生任何扣费、不发出任何网络请求** | 单测断言；抓包断言零出网；DB 断言零新增 |

### 5.5 跨层用例（用例 X1–X2）

| # | 前置 | 步骤 | 预期 | 判定方式 |
| --- | --- | --- | --- | --- |
| **X1** | 服务端开关**开**、构建开关**关** | 重启服务端（`MEMBERSHIP_ENABLED=true`）但用**关闭态构建产物**；执行 A1–A6 | **全部仍 403**（逻辑与：构建关 → 整体关） | HTTP 403；`jq .code` == `FEATURE_GATED_OFF`；产物 grep 仍零命中 |
| **X2** | 服务端开关**关**、构建开关**开** | 用**开启态构建产物** + 服务端 `MEMBERSHIP_ENABLED=false`；执行 A1–A6 | **全部仍 403**（逻辑与：服务端关 → 整体关）；前端即使能渲染入口，点击也只得到 403 | HTTP 403；DB 行数不变 |
| **X3** | 服务端开关**开**，**改配置但不重启** | 修改 `MEMBERSHIP_ENABLED=true` 但**不重启进程**；执行 A1 | **仍 403**（禁止热重载，见 §4.2） | HTTP 403；日志显示启动时读取的值为 `false` |

> **X1–X3 共同证明「双重开关」与「禁止热重载」两条设计约束生效。**

---

## 6. 与 D13（loopback 单人）的关系

> `[R]` §20.1 D13：「本地默认 **loopback 单人**，预留多租户；开放会员/多人前补**对象级权限**与**密钥隔离**」

| 维度 | 当前（D7 关闭态 + D13） | 未来开启会员时 |
| --- | --- | --- |
| 账号形态 | **loopback 单人**，`ACCOUNT_MODE=local` | 多租户多用户 |
| 会员/支付 | **无意义** —— 没有第二个用户可注册，没有余额可充 | 才有意义 |
| 上游已有的多租户能力 | **保留在 fork 中但默认关闭**（§2.3 已确认上游默认 fail-closed） | 届时开启 |
| 对象级权限 | ⚠️ **上游已具备雏形**：`multiTenantAccess` 按 role 放行白名单路由 `[U] `⟨apps/server/src/utils/multiTenant/runtime.ts⟩#L148-L177`；`assertUserRequest` 校验 Origin/Host/自定义头 `[U] `⟨utils/multiTenant/index.ts⟩#L44-L48` | **必须补齐并经评审** |
| 密钥隔离 | 当前是单机单密钥（`modelSecret.key` / `TOONFLOW_MULTI_TENANT_SECRET`）`[U] `⟨packages/multiTenant/models/secret.ts⟩#L26-L54` | **必须按租户隔离**，不能共用一把主密钥 |
| 关系总结 | **D13 是 D7 的前置**：D7 的关闭态**就是** D13 的落地形态。`ACCOUNT_MODE=local` 意味着「没有会员系统」 | 开启会员 = 跨过 D13 的门槛，**必须先补对象级权限与密钥隔离** |

> **换句话说**：`ACCOUNT_MODE=local` 不是「会员功能坏了」，而是
> **「本阶段按设计就没有会员功能」**。D7 的关闭态与 D13 的 loopback 单人**是同一件事的两面**。

---

## 7. 「保留 ≠ 已交付」边界声明

> 本节是 D7 的**对外表述边界**，任何对外材料（README、演示、销售话术、交付说明）
> 都不得违反。

### 7.1 必须写明的声明

| # | 声明 |
| --- | --- |
| **1** | 上游 `packages/multiTenant/` 的会员/计费/多租户能力**保留在 fork 中，但默认关闭**（`FEATURE_GATED_OFF`） |
| **2** | ⛔ **不得对外宣称「会员/支付已实现」**。准确表述是：**「能力已保留、边界已定义、当前默认关闭，未完成部分标待实现」** |
| **3** | **未完成部分标「待实现」** —— 具体清单：<br>① **对象级权限模型**（依赖 D13）<br>② **租户级密钥隔离**（依赖 D13）<br>③ **支付服务商对接**（上游不存在，**且 D7 明确不接生产商户**）<br>④ **公网支付回调**（上游不存在，本 fork 也不新增）<br>⑤ **订阅续期 / 对账 / 账单生成定时任务**（上游不存在）<br>⑥ **税务处理**（上游无任何税务相关代码）<br>⑦ **隐私合规**（注册/账号数据留存策略） |
| **4** | **开启条件**（`[R]` §8.4 原文）：「未来开启须另过**账号安全、隐私、支付服务商、税务及分发评审**」 |
| **5** | **风险归属**（`[R]` K12）：责任角色 **安全 owner**；触发信号「出现真实订单或回调」；缓解「服务端+构建双开关；负向测试」 |
| **6** | **本规格 ≠ 实现**。本文只定义「开关该长什么样、每层怎么阻断、怎么验证」；**实现由后续阶段承担**，且实现完成后**必须跑通 §5 全部用例**才能声称关闭态成立 |

### 7.2 禁止的表述

| ⛔ 禁止说 | ✅ 应该说 |
| --- | --- |
| 「支持会员登录」 | 「保留了会员登录的能力边界，当前默认关闭（`FEATURE_GATED_OFF`）」 |
| 「支持充值」 | 「保留计费模块与 schema，未接入支付服务商，充值入口未开放」 |
| 「多租户已实现」 | 「多租户子包保留在 fork 中，默认关闭；按 D13 需先补对象级权限与密钥隔离」 |
| 「支付已打通」 | 「**没有支付服务商集成**；上游不存在 order 表与回调路由」 |

---

## 8. P6-06 验证交接

> `[R]` P6-06 验收标准：「**无注册/购买入口；无生产网络调用；不能创建真实订单；后端直调亦被拒**」

### 8.1 逐条对照与本规格的支撑

| P6-06 验收条目 | 本规格的支撑点 | 对应用例 | 判定方式 |
| --- | --- | --- | --- |
| **① 无注册/购买入口** | §3.1 入口层：构建期剔除 `userWeb` 注册模式与 `adminWeb` 会员页 + 运行时路由守卫；**明令不得只隐藏按钮** | E1, E2, E3, E4 | 产物 grep 零命中 + chunk 不存在 + DOM 无按钮 |
| **② 无生产网络调用** | §3.4 计费层：上游本无出网调用；唯一潜在出网点 `loadModelCloud` 由 3.2 闸门拦住 | P1, P4 | 抓包 / 出网日志零命中 |
| **③ 不能创建真实订单** | §3.2 API 层 A2（`billing/credit` 403）+ §3.4（`creditWallet`/`reserveWallet` 等不得被调用）；并说明上游**无订单模型**，最接近形态是内部余额充值 | A2, P2 | DB `multiTenantWallet` / `multiTenantBillingLedger` 行数不变；无 order 表 |
| **④ 后端直调亦被拒** | §3.2.3：路由组级闸门（修 §2.4 暴露的「管理面不受 `isEnabled()` 约束」缺口）+ §3.2.1 统一 403 `FEATURE_GATED_OFF` | A1–A6, X1–X3 | curl 断言 HTTP 403 + `code == FEATURE_GATED_OFF` + DB 不变 |

### 8.2 P6 执行时的补充要求

| # | 要求 |
| --- | --- |
| 1 | P6 必须在**关闭态**（`ACCOUNT_MODE=local`、`MEMBERSHIP_ENABLED=false`、`PAYMENTS_ENABLED=false`）下运行 §5 全部 **21 条**用例（E1–E4 / A1–A6 / T1–T3 / P1–P4 / X1–X3 = 4+6+3+4+3 = 20 条，加 X3 后共 21 条 —— 以最终用例表为准） |
| 2 | 每条用例留**可复现证据**：命令、完整输出、DB 前后计数 |
| 3 | **断言「负例应被拒绝」**：任何返回 2xx 的负例都判定**失败**（不是「可以接受」） |
| 4 | 补一条**配置缺失**用例：删掉三个环境变量后重启，断言仍为关闭态（fail-closed） |
| 5 | 若 §2.4 的缺口**未修**（`credit`/`users/create`/`enabled` 仍不受总开关约束），P6-06 **不得判通过** |

---

## 9. 风险与待决事项

### 9.1 风险

| # | 风险 | 等级 | 说明 | 缓解 |
| --- | --- | --- | --- | --- |
| R1 | **上游 `isEnabled()` 管不到管理面** | 🔴 **P1** | `credit` / `users/create` / `enabled` / `registration` 只靠超管会话，不受总开关约束 `[U]` `⟨utils/multiTenant/management.ts⟩#L49-L52` `⟨utils/multiTenant/index.ts⟩#L239-L248` | §3.2.2 路由组级闸门（在路由之下统一拦截） |
| R2 | **上游支持热切换** | 🔴 **P1** | `changeMultiTenantEnabled` 可运行时开关端口 `[U]` `⟨utils/multiTenant/runtime.ts⟩#L112-L142` → 存在「半开半关」中间态 | §4.2 **禁止热重载**，改重启生效 |
| R3 | **`seal()` 会自动生成密钥文件** | 🟠 P2 | `getKey(true)` 在文件缺失时创建 `[U] `⟨packages/multiTenant/models/secret.ts⟩#L46-L50` `⟨models/secret.ts⟩#L71` | §3.4 关闭态不得调用 `seal()`；P3 用例断言文件不存在 |
| R4 | **前端已有 `enabled` 但只用于按钮禁用** | 🟠 P2 | 路由表无条件注册全部 7 页 `[U] `⟨packages/multiTenant/adminWeb/routes.ts⟩#L3-L13` | §3.1 构建期剔除 + 运行时守卫 |
| R5 | **D13 未完成**：对象级权限与租户密钥隔离 | 🟠 P2 | 上游权限白名单是雏形，非完整对象级模型 | §6：开启会员的前置条件 |
| R6 | **未来新增公网回调路由** | 🟠 P2 | 当前无回调路由，但 fork 后可能被引入 | §3.4 明确禁止；需走独立评审 |
| R7 | **上游 `getRegistrationEnabled()` 在 DB 未初始化时返回 `true`** | 🟡 P3 | `[U] `⟨packages/multiTenant/auth/index.ts⟩#L76-L79` | §3.2 闸门在鉴权前统一拦截；不依赖该函数的默认值 |
| R8 | **fork 后代码漂移** | 🟡 P3 | 上游可能新增计费端点或定时任务 | §8.1 P6 用例 + 「新端点默认进白名单以外」的默认拒绝策略 |

### 9.2 待决事项（需 Lead / 业务方决策）

| # | 待决 | 建议 | 归属 |
| --- | --- | --- | --- |
| D1 | 三个配置名的**最终命名** | 沿用 `[R]` §8.4 的提议名（`ACCOUNT_MODE` / `MEMBERSHIP_ENABLED` / `PAYMENTS_ENABLED`），实现时再定 | Lead + 实现方 |
| D2 | `ACCOUNT_MODE` 的**多租户取值名** | 提议 `multi-tenant`（待定） | Lead + 实现方 |
| D3 | 三个只读端点（`status`/`state`/`user/session`）**是否放行** | **建议放行**（无副作用，前端需要它们渲染「未开启」态）；若从严可一并 403，但前端需改用构建期常量 | 安全 owner + 前端 |
| D4 | **闸门拦截层位置**：鉴权前 vs 鉴权后 | **建议鉴权后**（避免端点存在性探测），响应码与 message 统一 | 安全 owner |
| D5 | 上游 `multiTenantEnabled` **是否保留** | 建议**保留但不可热改**，且必须与 `MEMBERSHIP_ENABLED` 取逻辑与 | Lead + 实现方 |
| D6 | 是否需要为「关闭态」单独出一套**前端路由表** | 建议构建期过滤既有 `routes.ts`，不另写一套（减少漂移） | 实现方 |

---

## 10. 复现取证

### 10.1 环境准备

```bash
export REPO="HBAI-Ltd/Toonflow-app"
export REF="2112d7cd65374d11ce67f64790705618c261f597"
```

### 10.2 枚举上游全树（验证 3249 条目 / 未截断）

```bash
curl -s -H "User-Agent: dsh-asset-rights" \
  "https://api.github.com/repos/$REPO/git/trees/$REF?recursive=1" \
  | python -c "import json,sys; t=json.load(sys.stdin); print('entries',len(t['tree']),'truncated',t['truncated'])"
```

### 10.3 取单个文件全文（**contents API + base64**，实测 400–600 ms；`raw.githubusercontent.com` 本机 22–30 s 且常超时）

```bash
REF=2112d7cd65374d11ce67f64790705618c261f597
fetch() {
  curl -s -H "User-Agent: dsh-asset-rights" -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/$REPO/contents/$1?ref=$REF" \
  | python -c "import json,sys,base64; d=json.load(sys.stdin); sys.stdout.write(base64.b64decode(d['content']).decode('utf-8'))"
}

fetch packages/multiTenant/auth/index.ts            | less      # 登录/注册/会话
fetch packages/multiTenant/billing/index.ts          | less      # 计费主逻辑
fetch packages/multiTenant/billing/config.ts        | less      # 计费 schema
fetch packages/multiTenant/db/schema.ts              | less      # 计费表结构
fetch packages/multiTenant/db/billing.ts             | less      # 钱包校验
fetch packages/multiTenant/gateway/index.ts          | less      # 网关（看 #L81 的 enabled 拦截）
fetch packages/multiTenant/gateway/types.ts          | less      # 看 #L58 的 enabled(): boolean
fetch packages/multiTenant/models/secret.ts          | less      # 密钥加解密
fetch packages/multiTenant/models/pricing.ts         | less      # 定价计算
fetch packages/multiTenant/models/config.ts           | less      # 模型路由 schema
fetch packages/multiTenant/adminWeb/routes.ts        | less      # 管理后台路由
fetch packages/multiTenant/adminWeb/index.vue        | less      # 侧边栏 + enabled
fetch packages/multiTenant/adminWeb/pages/users.vue  | less      # 充值入口（#L309）
fetch packages/multiTenant/userWeb/index.vue         | less      # 注册入口（#L119）
fetch packages/multiTenant/userWeb/account.vue        | less      # 余额只读页
fetch apps/server/src/utils/multiTenant/mode.ts      | less      # isEnabled() 真相（#L5）
fetch apps/server/src/utils/multiTenant/index.ts     | less      # 断言与鉴权（#L42 #L142）
fetch apps/server/src/utils/multiTenant/management.ts| less      # 管理面（#L49 无总开关）
fetch apps/server/src/utils/multiTenant/runtime.ts   | less      # 热切换 + 端口（#L112 #L63）
fetch apps/server/src/utils/multiTenant/gateway.ts   | less      # enabled: isEnabled
fetch apps/server/src/router.ts                      | grep -n multiTenant   # 34 个挂载点
```

### 10.4 本仓库内的取证脚本（已落盘）

```bash
# 批量取回 + 落地为带行号的文本（默认 36 个 multiTenant 包文件）
python tools/legal/_p0_05_fetch.py --out /tmp/p005

# 追加指定路径（可重复 --path）
python tools/legal/_p0_05_fetch.py --out /tmp/p005 \
  --path apps/server/src/utils/multiTenant/mode.ts \
  --path apps/server/src/utils/multiTenant/index.ts \
  --path apps/server/src/router.ts

# 只列目录树
python tools/legal/_p0_05_fetch.py --list-only
```

> 脚本落地文件格式为 `NNN|原文`（行号 + 竖线 + 内容），便于直接对照本文行号引用。

### 10.5 关键断言的复核方法

| 断言 | 复核命令 |
| --- | --- |
| 上游默认 fail-closed | `fetch packages/multiTenant/.../mode.ts \| grep -n "isEnabled"` → `=== true` 严格比较 |
| 管理面不受总开关约束 | `fetch apps/server/src/utils/multiTenant/management.ts \| grep -n "isEnabled"` → **零命中** |
| 网关有 enabled 钩子 | `fetch packages/multiTenant/gateway/types.ts \| grep -n "enabled()"` → 命中 |
| 无支付服务商集成 | `fetch` 全部 multiTenant 文件后 `grep -ri "stripe\|alipay\|wechatpay\|paypal\|paddle\|webhook\|checkout"` → **零命中** |
| 无计费定时任务 | `curl .../git/trees/$REF?recursive=1` 后按路径过滤 `cron\|schedul\|interval\|worker\|job` → 6 个命中**均不在 multiTenant 包内** |
| 无订单模型 | `fetch packages/multiTenant/db/schema.ts \| grep -ni "payment\|order\|subscription\|invoice"` → **零命中** |
| 34 个端点挂载 | `fetch apps/server/src/router.ts \| grep -n "api/multiTenant"` → 32 个 `app.use` + 2 个 import 区 |

---

## 11. 交付边界声明

- 本文是**规格文档**，**不含实现代码**。
- 本轮**未改动** `platform/` 下任何代码，**未改动**上游（`toonflow/` 尚未 fork）。
- 本轮**未改动** `docs/legal/` 下已交付的 `ASSET-BOM.csv` / `HIGGSFIELD-LICENSE.md` / `README.md`。
- 本文**未读取** `stable/` 下任何洋子专有层内容（净室纪律，§6.1）。
- 本轮新增本仓库取证脚本 `tools/legal/_p0_05_fetch.py`（只读取上游，不修改上游）。

---

*（完）*
