# Toonflow fork 基线（本地实物记录）

> **本文件记录的是本机 fork 仓库的实测状态**，不是上游仓库的描述。所有值均为本机实际命令输出。
> 上游基线的许可与 SBOM 归档见 [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md)（P0-01）。
> 合并评审流程见 [MERGE-CHECKLIST.md](./MERGE-CHECKLIST.md)（P0-06）。
>
> **来源标记**：`[U]` = 上游固定提交事实；`[实物]` = 本机实测；`[R]` = 评审报告。
> 记录时间：2026-12-04（Asia/Shanghai）。

---

## 1. fork 仓库身份

| 项 | 值 | 来源 |
|---|---|---|
| fork 目录 | `C:\AI\Ai_Agent\AI自媒体赛道\toonflow\` | `[实物]` |
| clone 来源 | `https://github.com/HBAI-Ltd/Toonflow-app` | `[实物]` |
| clone 耗时 | 38 s，2923 个文件检出 | `[实物]` |
| **基线 tag** | `v2.0.12`（annotated tag） | `[U]`/`[实物]` |
| **tag 对象 SHA（第一跳）** | `8b9dba75068b9dba5b85c7f605b476d960ebd993` | `[实物]` |
| **基线 commit SHA（第二跳）** | `2112d7cd65374d11ce67f64790705618c261f597` | `[实物]` |
| **基线 tree SHA** | `0461d5dfd6b2f5efa5e1e824261207ab371a12a3` | `[实物]` |
| commit 信息 | `fix: 修复片段重拍面板的主题适配` | `[U]` |
| commit 签名 | **未签名**（`%G?` = `N`） | `[实物]` |
| 上游历史提交数 | 134 | `[实物]` |
| 跟踪文件数 | 2923 | `[实物]` |
| `package.json` 数 | 58（与 tree API 枚举一致） | `[实物]` |
| 本地 tag 数 | 34 | `[实物]` |

### 1.1 tag → commit 两跳核验（实测输出）

```
$ git rev-parse v2.0.12
8b9dba75068b9dba5b85c7f605b476d960ebd993          ← 第一跳：tag 对象
$ git cat-file -t v2.0.12
tag

$ git rev-parse 'v2.0.12^{commit}'
2112d7cd65374d11ce67f64790705618c261f597          ← 第二跳：commit
$ git cat-file -t 'v2.0.12^{}'
commit

$ git for-each-ref refs/tags/v2.0.12 --format='%(refname) | %(objecttype) | %(objectname) | tagger=%(taggername) %(taggerdate) | %(contents:subject)'
refs/tags/v2.0.12 | tag | 8b9dba75068b9dba5b85c7f605b476d960ebd993 | tagger=ACT丶流星雨 Fri Nov 27 23:30:52 2026 +0800 | Release v2.0.12
```

**结论：两跳核验通过，`v2.0.12` 精确指向 `2112d7cd65374d11ce67f64790705618c261f597`，与 P0-01 归档值逐字符一致。** `[实物]`

> **附带事实**：本次 `git fetch upstream --tags --prune` 实测显示，**上游 `master` 的 tip 恰好等于基线 commit** `2112d7cd…` `[实物]`。即当前上游 master 尚未有基线之后的新提交。这是**当前时点的事实，不构成「master 稳定」的假设** —— D1 禁止追随 master 的理由不变（master 随时会漂移）。

---

## 2. 本 fork 的 HEAD 与分支

| 项 | 值 | 来源 |
|---|---|---|
| 当前分支 | `master` | `[实物]` |
| **当前 HEAD** | `30b77ec9b2659d10f6e6de8d36c2501ac0cb6420`（`chore(security): 关闭自动更新与遥测的默认出站`） | `[实物]` |
| HEAD 的父 commit | `246d1fcd5683555d5f4d18bd2639651823c0753e`（P1-03 loopback 加固） | `[实物]` |
| 基线 commit | `2112d7cd65374d11ce67f64790705618c261f597`（= `v2.0.12^{commit}`，即 `HEAD~3`） | `[实物]` |
| 基线 commit 的 tree SHA | `0461d5dfd6b2f5efa5e1e824261207ab371a12a3` | `[实物]` |
| 工作区状态 | **clean**（`git status --porcelain` 输出为空） | `[实物]` |
| 基线 commit 可达性 | `git cat-file -t 2112d7cd…` → `commit` ✅ | `[实物]` |

> **关键不变量已建立**：基线 commit `2112d7cd…` 在 fork 历史中**原样保留**（未被 rebase、未被 squash），`git show 2112d7cd…` 始终可用。这正是 D1「不自动 rebase」要保住的东西，也是 [MERGE-CHECKLIST.md](./MERGE-CHECKLIST.md) §3 的不变量。

### 2.1 fork 提交历史：三个阶段的内容状态（**必须区分**）

> ⚠️ **本 fork 现在有三个本地提交，性质不同**：
> - **`e3eedadf`（P1-01 阶段）= 内容中性**，只解决行尾污染，不触碰任何上游内容；
> - **`246d1fcd`（P1-03 阶段）= 有意的本地 fork 偏离**，是一处**安全加固**（绑定 loopback）；
> - **`30b77ec9`（P1-06 阶段）= 有意的本地 fork 偏离**，关闭自动更新与遥测的默认出站（由运维 owner 实施）。
>
> 因此**不能再笼统地说「上游内容零改动」** —— 准确表述如下。

#### 阶段一：P1-01 —— 内容中性提交 `e3eedadf`（仅 `.gitattributes`）

**① 基线锚点仍是 `2112d7cd…`** —— fork 从基线 commit 直接长出提交，无中间插入：

```
$ git rev-parse HEAD~2
2112d7cd65374d11ce67f64790705618c261f597
$ git rev-parse 'v2.0.12^{commit}'
2112d7cd65374d11ce67f64790705618c261f597
```

**② 内容中性证明** —— `git diff 2112d7cd..e3eedadf --name-status` 输出**仅一行**：

```
A	.gitattributes

变更文件数 = 1 | 新增(A) = 1 | 修改(M) = 0 | 删除(D) = 0
```

**上游内容零改动**：无任何 `M`（modified）、无任何 `D`（deleted）、无任何上游文件被触碰 `[实物]`。

**③ 归档哈希实测（基线内容逐字节未变）**：

| 对象 | 实测值 | 归档锚点 | 匹配 |
|---|---|---|---|
| `bun.lock` git blob | `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` | 同左 | ✅ |
| `bun.lock` SHA256 | `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1` | 同左 | ✅ |
| `LICENSE` SHA256 | `e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7` | 同左 | ✅ |
| `patches/vueFlowCore.patch` | `45e94deb27c8bd5f71b03738fcfa73e3fceb4e92650009f59800788060ece5ce` | 同左 | ✅ |
| `patches/vueFlowMinimap.patch` | `5fdd18a7b968f7e1aabeea9926d194f3764c307dfb9043e75ef846ab22e8090f` | 同左 | ✅ |
| `patches/piAgentCore.patch` | `c0c400f25f837152b9f6da6131c3aa9e73f0a886c1a5d85e21dc3f5b3c49eb09` | 同左 | ✅ |
| `patches/piCodingAgent.patch` | `65746aec49adfa01fbd1956f87486796eea6818de079af4abe78332d6020e5e6` | 同左 | ✅ |

**结论：基线内容逐字节未变，可复现性锚点全部保住。** `[实物]`

> **为什么 tree SHA 与基线 tree 不同**：`0461d5df…` → `4dccf2a9…` 的差异**完全来自新增的 `.gitattributes` 这一个文件**。基线 tree `0461d5df…` 本身仍可独立解析（`git rev-parse '2112d7cd…^{tree}'`），未被改写。

#### 阶段二：P1-03 —— 有意的本地 fork 偏离 `246d1fcd`（loopback 绑定加固）

**这是本 fork 对上游的第二处内容改动**，性质是**安全加固**，完整声明见 §9。

```
$ git diff e3eedadf..246d1fcd --name-status
M	apps/server/src/index.ts

变更文件数 = 1 | 修改(M) = 1 | 新增(A) = 0 | 删除(D) = 0
```

**改动前（上游原文，`apps/server/src/index.ts`）**：

```ts
const startTime = Date.now();
const realPort = Number(process.env.TOONFLOW_SERVER_PORT || 3000);
if (!Number.isInteger(realPort) || realPort < 1 || realPort > 65535) throw new Error("TOONFLOW_SERVER_PORT 必须是 1–65535 之间的整数");
// ...
const server = app.listen(realPort, async (error?: Error) => {
  if (error) throw error;
  await initializeMcpRuntime(app, `http://127.0.0.1:${realPort}`, ...);
  ...
  console.log(`[服务启动成功]: http://localhost:${realPort}`);
});
```

**改动后（本 fork）**：

```ts
const startTime = Date.now();
const realPort = Number(process.env.TOONFLOW_SERVER_PORT || 3000);
if (!Number.isInteger(realPort) || realPort < 1 || realPort > 65535) throw new Error("TOONFLOW_SERVER_PORT 必须是 1–65535 之间的整数");
// 本地 fork 绑定加固：默认只监听 loopback，避免把无鉴权的开发服务暴露到局域网。
// 上游原实现未传 host，Node/Bun 会默认绑定 0.0.0.0。
const listenHost = process.env.TOONFLOW_SERVER_HOST || "127.0.0.1";
// ...
const server = app.listen(realPort, listenHost, async (error?: Error) => {
  if (error) throw error;
  await initializeMcpRuntime(app, `http://127.0.0.1:${realPort}`, ...);
  ...
  console.log(`[服务启动成功]: http://localhost:${realPort}`);
  console.log(`[监听地址]: ${listenHost}:${realPort}`);
});
```

**逐行对照**：

| 位置 | 改动 |
|---|---|
| `apps/server/src/index.ts` L8（新增 3 行） | 注释 2 行 + `const listenHost = process.env.TOONFLOW_SERVER_HOST \|\| "127.0.0.1";` |
| `apps/server/src/index.ts` L33 | `app.listen(realPort, ...)` → `app.listen(realPort, listenHost, ...)` |
| `apps/server/src/index.ts` L39（新增 1 行） | 启动日志打印实际监听地址 |

`git diff --numstat` = **5 增 / 1 删**，单文件，**零业务逻辑改动**（不触碰任何路由、鉴权、数据处理逻辑）。

> **设计说明**：保留并沿用了上游「用环境变量控制端口」的惯例，把 host 也做成环境变量（`TOONFLOW_SERVER_HOST`），**默认值为安全的 `127.0.0.1`**。既满足 loopback 硬约束，又保留必要时显式改绑的能力，且不需要硬编码。

#### 阶段三：P1-06 —— 有意的本地 fork 偏离 `30b77ec9`（关闭自动更新与遥测的默认出站）

**这是本 fork 对上游的第三处内容改动**，性质是**安全加固**，由运维 owner 实施，完整声明见 §9.5。

```
$ git diff 246d1fcd..30b77ec9 --name-status
M	apps/server/src/routes/settings/save.ts
M	apps/server/src/utils/desktop/index.ts
M	apps/web/src/stores/desktopUpdate.ts
M	apps/web/src/stores/settings.ts

变更文件数 = 4 | 修改(M) = 4 | 新增(A) = 0 | 删除(D) = 0
```

`git diff --numstat` = **13 增 / 2 删**（4 个文件）。

**四处改动的核心内容**：

| # | 文件 | 行号 | 改动 | 性质 |
|---|---|---|---|---|
| ① | `apps/web/src/stores/desktopUpdate.ts` | L7 | `desktopAutoUpdate !== false` → `desktopAutoUpdate === true` | 自动更新默认 ON → 默认 OFF |
| ② | `apps/server/src/utils/desktop/index.ts` | L90 后 | 新增 `assertUpdateEnabled()` 硬守卫；`check/download/apply` 三入口调用 | 手动路径归零，老 settings 残留 true 被阻断 |
| ③ | `apps/server/src/routes/settings/save.ts` | L22 后 | `desktopUpdateEnabled: z.boolean().optional()` | 配套 schema 放行 |
| ④ | `apps/web/src/stores/settings.ts` | L141 | `privacy.dataCollectionEnabled !== false` → `privacy.dataCollectionEnabled === true` | 遥测默认 ON → 默认 OFF |
| ④b | `data/settings.json`（运行时数据，非 git） | — | 停 server → `dataCollectionEnabled` 置 `false` → 重启 | 配套数据修正，缺一不可 |

> **效果验证**（运维 owner 的 net-log 前后对照）：
> - 改前：`api.toonflow.net` 命中 44 次（OPTIONS 预检 + POST `/web/telemetry/report`）
> - 改后：`api.toonflow.net` 命中 **0** 次（`toonflow.net|github.com` 合计也 0）
> - `data/settings.json` 改后 `dataCollectionEnabled: false`，重启+页面加载后**未被回写** ✅
> - 四条更新路由仍 404（结构性拒绝未破坏），LISTEN VERDICT 仍 loopback OK ✅

#### 三个阶段合起来的完整偏离面（**复盘用**）

```
$ git diff 2112d7cd65374d11ce67f64790705618c261f597..HEAD --name-status
A	.gitattributes
M	apps/server/src/index.ts
M	apps/server/src/routes/settings/save.ts
M	apps/server/src/utils/desktop/index.ts
M	apps/web/src/stores/desktopUpdate.ts
M	apps/web/src/stores/settings.ts

变更文件数 = 6 | 新增(A) = 1 | 修改(M) = 5 | 删除(D) = 0

$ git diff 2112d7cd..HEAD --numstat
35	0	.gitattributes
5	1	apps/server/src/index.ts
1	0	apps/server/src/routes/settings/save.ts
10	0	apps/server/src/utils/desktop/index.ts
1	1	apps/web/src/stores/desktopUpdate.ts
1	1	apps/web/src/stores/settings.ts
```

| 提交 | 阶段 | 文件数 | 增/删 | 性质 | 负责人 |
|---|---|---|---|---|---|
| `e3eedadf` | P1-01 | 1 | +35 / -0 | **内容中性**：只约束 Git 行尾处理 | Toonflow 基线 owner |
| `246d1fcd` | P1-03 | 1 | +5 / -1 | **有意的本地 fork 偏离**：loopback 绑定加固 | Toonflow 基线 owner |
| `30b77ec9` | P1-06 | 4 | +13 / -2 | **有意的本地 fork 偏离**：关闭自动更新与遥测默认出站 | 运维 owner |

> **准确的偏离面表述**：本 fork 相对上游基线共有 **6 个文件**的差异 —— **1 个新增的构建基础设施文件**（`.gitattributes`，内容中性）+ **5 个单文件改动**（loopback 加固 + 出站关闭）。
> **除这 6 个文件外，上游内容逐字节未变**；§4 的全部归档哈希（`bun.lock` / 4 个补丁 / `LICENSE`）**全部保持匹配**。
> ⚠️ **不得再笼统地说「上游内容零改动」** —— 日后复盘须以上表为准。

---

## 3. remote 配置（实测输出）

```
$ git remote -v
origin    C:\AI\Ai_Agent\AI自媒体赛道\.git\forks\toonflow.git (fetch)
origin    C:\AI\Ai_Agent\AI自媒体赛道\.git\forks\toonflow.git (push)
upstream  https://github.com/HBAI-Ltd/Toonflow-app (fetch)
upstream  DISABLED_READ_ONLY_UPSTREAM (push)
```

### 3.1 `origin` 的现状（如实说明）

> **本机没有远端 fork。** `origin` 指向的是一个**本地 bare 仓库** `C:\AI\Ai_Agent\AI自媒体赛道\.git\forks\toonflow.git`，由 `git clone --bare . <path>` 从克隆结果创建，用作**本项目的 fork 载体**。
>
> - 该 bare 仓库**已推送成功**，包含全部 **34 个 tag** 与基线 commit `2112d7cd…`（`git --git-dir=... cat-file -t` 验证）`[实物]`；
> - 它可以正常接收 `git push`，因此 `origin` 语义上是「本项目的 fork」而非上游；
> - **但它不是 GitHub 上的可见远端 fork**，也不是多机共享的协作仓库。若将来要在 GitHub 建真正的 fork，只需把 `origin` 的 URL 换成该仓库地址即可，**仓库内容与历史无需任何迁移**。
>
> **换言之：`origin` 现在是「本地 fork 载体」，不是「远端 fork」。这一点不得被误解为已建立 GitHub fork。**

### 3.2 `upstream` 只读加固

`upstream` 的 **push URL 被显式置为无效占位符** `DISABLED_READ_ONLY_UPSTREAM` `[实物]`：

```bash
git remote set-url --push upstream DISABLED_READ_ONLY_UPSTREAM
```

效果：任何 `git push upstream ...` 会立即因地址无效而失败，**从机制上杜绝**误推上游。`fetch` 仍指向真实上游地址，正常可用。

> 这比「只是不推」更强：它把「不写上游」从**约定**变成了**技术阻断**。

### 3.3 F1–F7 禁止项自检（对照 MERGE-CHECKLIST §1.2）

| # | 禁止项 | 实测结果 | 结论 |
|---|---|---|---|
| F1 | `git pull upstream master` | 未在任何脚本/配置中出现 | ✅ |
| F2 | `remote update` 后自动 merge | 无此类脚本 | ✅ |
| F3 | `branch.*.merge = refs/heads/master` 指向 upstream | `branch.master.remote = origin`、`branch.master.merge = refs/heads/master` —— **remote 是 `origin` 不是 `upstream`** | ✅ **符合**：跟踪本地 fork，不追随上游 master |
| F4 | CI 中自动 rebase/merge upstream | `.github/workflows/` 中无 `upstream` / `rebase` / `merge ... master` 命中 | ✅ |
| F5 | 全局 `pull.rebase` / `pull.ff` | `git config --global --get-regexp '^pull\.'` 无输出 | ✅ |
| F6 | `submodule update --remote` | 无 submodule 使用 | ✅ |
| F7 | `post-merge` / `post-checkout` hook 调 pull | `.git/hooks/` 下无非 `.sample` 文件 | ✅ |

**唯一允许的上游同步命令**（只取不合并）已实测可用：

```bash
git fetch upstream --tags --prune
# 实测：新增 upstream/develop、upstream/solo、upstream/2.0-old-test 等 remote-tracking 引用
# fetch 后 HEAD 不变、git status 仍为 clean —— 未产生任何合并
```

---

## 4. 归档哈希实测（全部匹配）

### 4.1 `bun.lock`

| 锚点 | 期望值 | 实测值 | 匹配 |
|---|---|---|---|
| **git blob sha（主锚点）** | `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` | `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` | ✅ |
| SHA256（辅锚点） | `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1` | `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1` | ✅ |
| 大小 | 381534 B | 381534 B | ✅ |

### 4.2 `patches/` 四个补丁（**P1-01 的可复现性根基**）

| 补丁文件 | 大小 | SHA256 | 匹配归档值 |
|---|---|---|---|
| `patches/vueFlowCore.patch` | 63712 B | `45e94deb27c8bd5f71b03738fcfa73e3fceb4e92650009f59800788060ece5ce` | ✅ |
| `patches/vueFlowMinimap.patch` | 7715 B | `5fdd18a7b968f7e1aabeea9926d194f3764c307dfb9043e75ef846ab22e8090f` | ✅ |
| `patches/piAgentCore.patch` | 5470 B | `c0c400f25f837152b9f6da6131c3aa9e73f0a886c1a5d85e21dc3f5b3c49eb09` | ✅ |
| `patches/piCodingAgent.patch` | 11463 B | `65746aec49adfa01fbd1956f87486796eea6818de079af4abe78332d6020e5e6` | ✅ |

**4/4 全部匹配，与 P0-01 归档值逐字符一致。** `[实物]`

对应 `patchedDependencies` 声明（根 `package.json`，**实测 4 个条目**）`[实物]`：

```json
"patchedDependencies": {
  "@vue-flow/core@1.48.2": "patches/vueFlowCore.patch",
  "@vue-flow/minimap@1.5.4": "patches/vueFlowMinimap.patch",
  "@earendil-works/pi-agent-core@0.85.1": "patches/piAgentCore.patch",
  "@earendil-works/pi-coding-agent@0.85.1": "patches/piCodingAgent.patch"
}
```

### 4.3 `LICENSE`

| 项 | 期望 | 实测 | 匹配 |
|---|---|---|---|
| SHA256 | `e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7` | 同左 | ✅ |
| 大小 | 1065 B | 1065 B | ✅ |
| 首行 | `MIT License` | `MIT License` | ✅ |
| 版权行 | `Copyright (c) 2026 HBAI-Ltd` | 同左 | ✅ |

### 4.4 根 `package.json` 契约

| 字段 | 基线值 | 实测 | 匹配 |
|---|---|---|---|
| `packageManager` | `bun@1.4.5` | `bun@1.4.5` | ✅ |
| `license` | `MIT` | `MIT` | ✅ |
| `workspaces` | 7 个 glob | `apps/*`, `packages/*`, `packages/multiTenant/*`, `packages/nodes/*`, `packages/tools/*`, `packages/teams/*`, `packages/ext/*` | ✅ |
| `patchedDependencies` | 4 项 | 4 项 | ✅ |

---

## 5. P1-01 阶段的仓库改动：`.gitattributes`（行尾策略）

### 5.1 为什么必须改

**本机 Git 的 system 级 `core.autocrlf = true`** `[实物]`，会把仓库内 LF 文件在检出时转成 CRLF。首次 clone 后实测：

| 文件 | 归档期望大小 | 首次检出大小 | 差异 |
|---|---|---|---|
| `bun.lock` | 381534 B | **384936 B** | +3402 = CRLF 转换的 LF 行数 |
| `LICENSE` | 1065 B | **1086 B** | +21 |
| `patches/vueFlowCore.patch` | 63712 B | **65064 B** | +1352 |
| `patches/vueFlowMinimap.patch` | 7715 B | **7853 B** | +138 |
| `patches/piAgentCore.patch` | 5470 B | **5584 B** | +114 |
| `patches/piCodingAgent.patch` | 11463 B | **11727 B** | +264 |

**全仓库共 2874 个文件被 CRLF 转换** `[实物]`。这会让 §4 的全部归档哈希失配，**直接破坏 P1-02 的可复现性基线**。

### 5.2 采取的措施

1. **仓库级**（不动全局、不动系统）：
   ```bash
   git config core.autocrlf false
   git config core.eol lf
   ```
   `[实物]` 复验后：`git config core.autocrlf` → `false`；`git config --global core.autocrlf` → 空（**全局未改**）；`git config --system core.autocrlf` → 仍为 `true`（**系统级未改**）。

2. **新增 `.gitattributes`**（唯一新增文件，已提交 `e3eedadf`）：

   ```gitattributes
   * text=auto eol=lf

   # 锁文件与补丁必须逐字节保持上游原样，禁止任何转换
   bun.lock        -text
   bun.lockb       -text
   patches/**      -text
   LICENSE         -text

   # 二进制资产
   *.png binary
   *.jpg binary
   ... （woff2/ttf/mp4/wasm 等）
   ```

### 5.3 效果验证

| 验证项 | 结果 |
|---|---|
| `git ls-files --eol` 中 `w/crlf` 文件数 | **0**（修复前 2874）`[实物]` |
| §4 全部 6 项哈希 | **全部匹配** `[实物]` |
| `git hash-object bun.lock` | `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` ✅ `[实物]` |
| `git status` | clean ✅ `[实物]` |

### 5.4 边界声明

- `.gitattributes` 是**新增的构建基础设施文件**，**不修改任何上游业务代码**，不触碰 `apps/server` 业务逻辑，不违反 §6.1 角色红线 `[R]`；
- 唯一改动是一个 commit `e3eedadfeae7a745a01dfd6112439976ac27a148`，父 commit 即基线 `2112d7cd…`，**diff 只有一个新文件**；
- 已推送到 `origin`（本地 fork bare 仓库）`[实物]`。

> **未改动的**：全局 Git 配置、系统级 Git 配置、PATH 上的 bun（1.1.38 未动）、`platform/`、任何 `docs/` 文件。

---

## 6. P1-02 依赖安装可复现性（验收收口）

### 6.1 安装执行与镜像说明

| 项 | 值 | 来源 |
|---|---|---|
| 安装命令 | `bun install --frozen-lockfile` | `[实物]` |
| bun | `C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe`（1.4.5） | `[实物]` |
| **registry 镜像** | `https://registry.npmmirror.com` | `[实物]` |
| 第一次安装 | `978 packages installed [295.52s]` EXIT=0 | `[实物]`（主控执行） |
| 第二次安装 | `Checked 1087 installs across 1155 packages (no changes) [434ms]` EXIT=0 | `[实物]`（主控执行） |

> **为什么用镜像**：本机到 GitHub Releases 与官方 npm registry 的下载实测约 **2 KB/s**（52 MB 需数小时），npmmirror 实测约 **0.85 MB/s**（62 秒下完）。
> **镜像只影响下载速度、不影响依赖解析结果**；依赖树与 `bun.lock` 的严格一致性由 **`--frozen-lockfile`** 保证 —— 它要求 `bun.lock` 与 `package.json` 完全匹配，且**不允许在安装过程中改写 lockfile**。
> **这是本机网络环境的加速手段，不是上游源变更。**

### 6.2 二次安装一致性（验收核心）

第二次安装输出 `Checked 1087 installs across 1155 packages (no changes)`，EXIT=0：
- **依赖树零变化**（no changes）；
- **lockfile 零改写** —— 安装后 `bun.lock` 的双锚点仍与归档值逐字符一致（见 §6.3）；
- `git status` 仍为 clean，**未产生任何工作区改动**。

### 6.3 lockfile 双锚点（安装后实测）

| 锚点 | 归档值 | 安装后实测 | 匹配 |
|---|---|---|---|
| **git blob sha（主）** | `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` | 同左 | ✅ |
| SHA256（辅） | `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1` | 同左 | ✅ |
| 大小 | 381534 B | 381534 B | ✅ |
| `git status` | clean | clean | ✅ |

> **未擅自改 lockfile** `[R]`（§4.2 风险表原文）：全程 `--frozen-lockfile`，安装前后 `bun.lock` 哈希完全一致。

### 6.4 补丁生效实测（验证 MERGE-CHECKLIST §5.1 的方法确实可用）

bun 1.4.x 采用**隔离安装**（store + 符号链接）：顶层 `node_modules` 仅 7 项（`.bin` / `.bun` / `@toonflow` / `@types` / `postcss` / `postcss-pxtorem` / `typescript`），`node_modules/.bun/` store 共 **995** 项，总体积 1362 MB。
**找包路径**：`node_modules\.bun\<pkg>@<ver>+<hash>\node_modules\<pkg>\`。

**4 个被 patch 的包在 store 中均带 `+<hash>` 补丁标识** `[实物]`：

```
@earendil-works+pi-agent-core@0.85.1+231a9f27722a98d1
@earendil-works+pi-coding-agent@0.85.1+231a9f27722a98d1
@vue-flow+core@1.48.2+7ef784a486a7875f
@vue-flow+minimap@1.5.4+5663249ef093d0eb
```

**逐个补丁的目标文件与符号实测**：

| 补丁 | 目标文件（补丁头声明） | 实测符号 | 结果 |
|---|---|---|---|
| `piAgentCore.patch` | `dist/agent.js` | `getQueuedMessages()` | ✅ 命中（L190） |
| `piCodingAgent.patch` | `dist/agent.js` | `snapshot()` / `getQueuedMessages` | ✅ 命中 |
| `vueFlowCore.patch` | `dist/vue-flow-core.js` | `createHandleIndex`（2 处）、`isValidConnection`（26 处） | ✅ 命中 |
| `vueFlowMinimap.patch` | `dist/vue-flow-minimap.js` | 补丁新增行（`miniMapNodes` 等） | ✅ 命中 |

> **结论：4 个补丁全部实际落入安装产物**，不是「文件存在」而是「内容生效」。这验证了 MERGE-CHECKLIST §5.1 给出的验证方法（检索补丁引入的符号）在 bun 隔离安装布局下**切实可用**。

### 6.5 失败项归因

**本次无失败项**：两次安装均 EXIT=0，无跳过、无报错、无警告升级为错误。

---

## 7. P1-03 Server 构建与启动（验收收口）

### 7.1 构建

| 项 | 值 | 来源 |
|---|---|---|
| 命令 | `bun run build:server`（= `bun apps/server/scripts/buildStandalone.ts`） | `[实物]` |
| 结果 | **EXIT = 0**，耗时 124 s | `[实物]` |
| `build/server` | 490 文件 / 64.2 MB | `[实物]` |
| `build/web` | 1252 文件 / 34.8 MB | `[实物]` |
| `build/mcp` | 6 文件 / 22.4 MB | `[实物]` |
| `build/tools` | 12 文件 / 6.8 MB | `[实物]` |
| `build/nodes` | 9 文件 / 23.9 MB | `[实物]` |
| `build/ext` | 已生成（`canvasNode.ext.js` 92405 B、`image.ext.js` 98531 B、`md.ext.js` 140240 B） | `[实物]` |
| `build/skills` | 已生成 | `[实物]` |

> **一次失败记录（环境性，已解决）**：首次执行 `bun run build:server` 报 `Cannot find package 'stubborn-utils'`。**根因是 PATH 上的 bun 1.1.38**（旧版不识别文本格式 `bun.lock` 的隔离安装布局），不是依赖缺失 —— `stubborn-utils@1.0.2` 确实在 store 中且符号链接可解析。把 1.4.5 放到 PATH 首位后同一命令 EXIT=0。
> **归因：环境性（bun 版本错误），非功能性、非上游缺陷。**
> **教训（已写入 §6.1）**：本 fork 的任何 bun 命令都必须用 `C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe` 绝对路径，或把它置于 PATH 首位。

### 7.2 端口与鉴权边界（**验收标准原文项**）

**原始证据（`Get-NetTCPConnection`）** `[实物]`：

```
LocalAddress LocalPort OwningProcess  State
------------ --------- -----------  ------
127.0.0.1         3000         33756 Listen
```

全量查询（确认**无** `0.0.0.0` 绑定）：

```
LocalAddress LocalPort       State  OwningProcess
------------ ---------       -----  ------------
127.0.0.1         3000 Established         33756
127.0.0.1         3000      Listen         33756
```

**进程链** `[实物]`：

```
监听 PID = 33756
ProcessId  : 33756
ParentProcessId: 29748
Name       : bun.exe
CommandLine: C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe ../../build/server/index.js
```

**multiTenant 端口 10888** `[实物]`：

```
10888 无任何连接（未启动）✅
```

→ 这是 D7「`FEATURE_GATED_OFF`」在 P1 阶段的**实物证据**。

**鉴权边界（关键结论）** `[实物]`：

| 端点 | 无 token 结果 |
|---|---|
| `GET /api/assets/list` | **HTTP 200** `{"code":200,"data":{"entries":[]},"message":"成功"}` |
| `GET /api/ai/models` | **HTTP 200** `{"code":200,"data":[],"message":"成功"}` |

> ### 🔴 3000 上的 API 当前**无鉴权** → **必须保持 loopback 绑定**
>
> 实测证明：这两个端点**不带任何 token 即返回 200**。因此若把 3000 绑到 `0.0.0.0`（上游原始行为），**等同于把一个无鉴权的服务暴露到整个局域网**。
> **这正是 §9 绑定加固的直接理由**，也是 D13 / D7 的硬约束所在。

### 7.3 `/api` 真实路由结构

**路由根 = `/api/<路由名>`**（不是裸 `/api`）`[实物]`：

- 生成规则（`apps/server/src/core.ts` L31）：`app.use("/api${routePath}", ${varName});`，`routePath` 由 `routes/**/*.ts` 的文件名派生（`index.ts` → 该目录本身，`[param]` → `:param`）；
- **路由总数 = 236**（`router.ts` 中 `app.use` 条数 236，与 `routes/` 下 `.ts` 文件数 236 一致）`[实物]`。

**实测探针结果**：

| 路径 | 结果 | 说明 |
|---|---|---|
| `GET /api/assets/list` | **200** | 真实路由，无鉴权 |
| `GET /api/ai/models` | **200** | 真实路由，无鉴权 |
| `GET /api/settings/get` | **403**（无 Origin 头） | 该路由有 `assertAppRequest` 守卫 |
| `GET /api/settings/get` + `Origin: http://127.0.0.1:3000` + `x-toonflow-workspace: 1` | **200** | 返回 `{"code":200,"data":{"multiTenantEnabled":false,...},"message":"成功"}` |
| `GET /api` | 404 | **正常** —— 无对应路由文件，裸路径 404 不代表服务故障 |
| `GET /api/` | 404 | 同上 |
| `GET /api/agent/list` | 400 | 路由存在，但缺少必需参数 |

**鉴权机制（实测得出的两层要求）** `[实物]` —— `apps/server/src/utils/mcp/control.ts`：

1. `getAppOrigin()`（L40–47）：请求须带 `Origin` 或 `Referer` 头，且其 origin 的 host 必须等于请求的 `Host` 头，否则 403；
2. `assertAppRequest()`（L61–63）：在上述之外，还须带 `x-toonflow-workspace: 1` 头，否则 403；
3. `allowedHost()`（L36–37）：`req.hostname` 必须是 `localhost` / `127.0.0.1` / `[::1]`（或为 multiTenant / mobileLink 请求）。

> **结论**：鉴权是**按端点分级**的 —— 一部分端点（`assets/list`、`ai/models`）无守卫，另一部分（`settings/get`）要求同源头 + 工作区头。**因此「3000 上整体无鉴权」不精确，准确表述是「存在无鉴权端点」**；这已足以支撑「必须 loopback」的结论。

### 7.4 R2 遥测端点实测

| 项 | 结果 | 来源 |
|---|---|---|
| server 运行期间对 `api.toonflow.net` 的请求 | **未发现持续性请求** | `[实物]` |
| 实测方法 | `Get-NetTCPConnection -OwningProcess 33756` 观测该进程全部 TCP 连接 | `[实物]` |
| DNS | `api.toonflow.net` → `124.174.15.180` | `[实物]` |
| 观测到的连接 | 启动早期曾出现一条到 `124.174.15.180:443` 的 Established 连接（**短时存在，随后自行关闭**） | `[实物]` |
| 复现测试 | 再次请求 `GET /api/settings/get`（200）后连续观测 5 次 × 2 s，**出站 443 连接数始终为 0** | `[实物]` |

**定位结论** `[实物]`：
- 该出站连接**不是**遥测端点触发的 —— 遥测代码位于 `apps/web/src/lib/anonymousData.ts` L146，是**浏览器侧 axios.post**，server 侧无此调用；
- server 侧对 `api.toonflow.net` 的请求只经由 `apps/server/src/utils/channel/toonflow.ts` L205 的 `fetch`，其**全部调用点均为请求触发**（`routes/providers/builtin/list.ts`、`routes/multiTenant/providers/builtin/list.ts`、`utils/media/builtin.ts`、`utils/multiTenant/modelAdapters.ts`、`lib/pluginMarket.ts`、`lib/channelRequest.ts`），**启动链上无调用**；
- 因此该连接最可能是启动阶段的**一次性**外部调用（具体触发点未穷尽定位，**如实标注为未完全定位**）。

> **P1-03 的实测结论**：**server 启动与稳态运行期间，没有持续性、重复的 `api.toonflow.net` 出站请求**。遥测的真正触发点是 **P1-04**（Web 页面在浏览器中运行）。
> **不凭推断下结论**：以上均为实测观察；唯一未穷尽的是那条启动早期连接的精确调用点。

---

## 8. P1-04 Web 与 Desktop 构建

### 8.1 Web —— ✅ 成功

| 项 | 值 | 来源 |
|---|---|---|
| 构建产物 | `build/web/` **1252 个文件 / 34.8 MB** | `[实物]` |
| `index.html` | **存在**，2874 B | `[实物]` |
| `assets/` | **1251 个文件 / 34.8 MB** | `[实物]` |
| `index.html` 内容有效性 | 含 `<title>Toonflow</title>` + `<script type="module" crossorigin src="/assets/index-DXPTsZv4.js">` + 多个 `modulepreload` | `[实物]` |

**结论：Web 构建产物完整（`index.html` + assets 齐备），P1-04 的 Web 验收项通过。** `[实物]`

> 未启动 Vite dev server —— 8000 已被 Django 平台占用，改用构建产物验证，避免端口冲突与额外进程。

### 8.2 Desktop —— ❌ 失败（如实记录，D12 后置不阻塞）

**命令**：`bun run build:desktop` → `bun run --cwd apps/desktop build` → `bun scripts/build.ts build`
**结果**：**EXIT = 1**

**完整错误** `[实物]`：

```
22 |   if (!entry || !/^\d+\.\d+\.\d+$/.test(catalog.version)
23 |     || ![entry.archiveSize, entry.executableSize].every(value => Number.isSafeInteger(value) && value > 0)
24 |     || ![entry.archiveSha256, entry.executableSha256].every(value => /^[a-f0-9]{64}$/.test(value))) {
25 |     throw new Error(`缺少经过核对的必要运行时元数据：${target}。`);
26 |   }
27 |   const dependencies = JSON.parse(readFileSync(resolve(projectDirectory, ".hutch/dependencies.lock"), "utf8")) as {
                                       ^
ENOENT: no such file or directory, open 'C:\AI\Ai_Agent\AI自媒体赛道\toonflow\.hutch\dependencies.lock'
    path: "C:\AI\Ai_Agent\AI自媒体赛道\toonflow\.hutch\dependencies.lock"
 syscall: "open"
    errno: -4058
      code: "ENOENT"
      at prepareRuntime (apps\desktop\scripts\prepareRuntime.ts:27:35)
      at build (apps\desktop\scripts\build.ts:92:9)
Bun v1.4.5 (Windows x64)
error: script "build" exited with code 1
error: script "build:desktop" exited with code 1
```

**失败归因（已定位到根因）** `[实物]`：

| 项 | 结论 |
|---|---|
| 直接原因 | `apps/desktop/scripts/prepareRuntime.ts` L27 读取 `<repo>/.hutch/dependencies.lock` 失败（ENOENT） |
| **根因** | `.hutch/` 是 **Electrobun/Hutch 工具链在构建时生成的依赖锁目录**。实测：**上游仓库 tree 中不存在 `.hutch/` 任何文件**（`git ls-tree -r HEAD` 无命中），且 `.gitignore` 明确忽略 `/.hutch/` —— 即**它按设计不入库**，只能由 Electrobun 的 `prepare` 步骤生成 |
| **归因类别** | **上游缺陷 / 环境性**：不是本 fork 的改动引入的，也不是依赖安装失败（`bun install` 两次均 EXIT=0）；上游的桌面打包流程依赖一个需要额外 `electrobun prepare` 生成步骤的 `.hutch/` 产物 |
| 缺失的生成命令 | `bun apps/desktop/node_modules/electrobun/bin/electrobun.cjs prepare`（**集成与测试 owner 正在执行**，会写入 `.hutch/` —— 该目录被 `.gitignore` 忽略，**不触碰任何被 git 跟踪的文件**） |
| 是否阻塞 | **不阻塞** —— D12 明确 Electrobun 桌面端后置；Web 已成功，本阶段目标达成 |
| 是否改代码绕过 | **否**。按要求**未为让它通过而改任何代码** |

> **本条目在集成与测试 owner 的 `prepare` 执行完成后应重跑 `build:desktop` 复核** —— 本记录是 prepare **之前**的实测结果，如实标注于此。

**附带交叉验证（意外收获）** `[实物]`：

`apps/desktop/runtimeInfo.json` 的 `windows-x64.executableSize` = **115378776**，与本机 `.tools\bun-1.4.5\bun.exe` 的实测大小 **完全一致** —— 独立印证我们使用的 bun 二进制就是上游 `runtimeInfo.json` 所指定的那一版（1.4.5）。

---

## 9. loopback 绑定加固声明（R1，本 fork 对上游的第二处偏离）

### 9.1 为什么这是必需的

| 事实 | 证据 | 来源 |
|---|---|---|
| 上游 `app.listen(realPort, ...)` **未传 host** | `apps/server/src/index.ts` L30（改前） | `[实物]` |
| Node/Bun 省略 host 时默认绑 `0.0.0.0` | 标准网络行为 | `[实物]` |
| 上游**只有** `TOONFLOW_SERVER_PORT`，**无任何 host 环境变量** | `apps/server/src/index.ts` L6（改前） | `[实物]` |
| 上游**自身意图就是 loopback** | 同文件 L32 `initializeMcpRuntime(app, \`http://127.0.0.1:${realPort}\`)`、L35 日志 `http://localhost:${realPort}` | `[实物]` |
| 3000 上**存在无鉴权端点** | `GET /api/assets/list`、`GET /api/ai/models` 无 token 即 200 | `[实物]` |
| 与裁决冲突 | `[R]` §20.1 **D13**（本地默认 loopback 单人）、§8.5-5（默认仅 loopback）、**D7**（不暴露到不可信网络） | `[R]` |

**结论**：上游把 `listen` 的 host 漏掉了，而同文件内部两处都用 `127.0.0.1`/`localhost` —— 说明**上游意图本就是 loopback**，只是漏传。加上 3000 存在无鉴权端点，若不加固，等于把无鉴权服务开放到整个局域网。

### 9.2 改动内容

见 §2.1「阶段二」的**改前/改后完整代码块**与**逐行对照表**。摘要：

- 文件：`apps/server/src/index.ts`（**仅此 1 个文件**）
- `git diff --numstat` = **5 增 / 1 删**
- 提交：`246d1fcd5683555d5f4d18bd2639651823c0753e`，父提交 `e3eedadf`
- **零业务逻辑改动**：不触碰路由、鉴权、数据处理、插件加载、multiTenant 逻辑

### 9.3 效果验证（实测原始输出）

```
LocalAddress LocalPort OwningProcess  State
------------ --------- -----------  ------
127.0.0.1         3000         33756 Listen
```

**监听地址为 `127.0.0.1`，非 `0.0.0.0`** ✅ —— D13 / §8.5-5 / D7 满足。

### 9.4 边界声明

- 这是**有意的本地 fork 偏离**，**不是**「上游内容零改动」—— 准确表述见 §2.1；
- 变更可**随时回退**：`git revert 246d1fcd` 即可恢复上游原始行为；
- 该偏离**不影响** §4 的任何归档哈希（`bun.lock` / `patches/` / `LICENSE` 全部未变），因为它只改 `.ts` 源文件、不触及锁文件与补丁；
- 变更已提交、可追溯，符合 [MERGE-CHECKLIST.md](./MERGE-CHECKLIST.md) §3.3 的「每次合并单独 PR 并标注」精神。

### 9.5 关闭自动更新与遥测的默认出站（R2/R3，本 fork 对上游的第三处偏离）

#### 9.5.1 为什么这是必需的

| 事实 | 证据 | 来源 |
|---|---|---|
| 上游 `desktopAutoUpdate` 默认 ON | `apps/web/src/stores/desktopUpdate.ts` L7 `!== false` | `[实物]` |
| 上游默认更新源为 `api.toonflow.net` | `apps/server/src/utils/desktop/index.ts` 默认 `official` | `[实物]` |
| 上游**无全局禁用开关** | 检查 `apps/server/src/utils/desktop/index.ts` 与相关配置，无总开关 | `[实物]` |
| 上游遥测默认开启 | `apps/web/src/stores/settings.ts` L141 `dataCollectionEnabled: privacy.dataCollectionEnabled !== false` | `[实物]` |
| 遥测实际发出 | net-log 实测：`POST https://api.toonflow.net/web/telemetry/report`（initiator=127.0.0.1:3000） | `[实物]` |
| 与裁决冲突 | `[R]` §8.4「软件自动更新默认关闭、不得请求未知更新源」；D7「不暴露到不可信网络」；遥测属未知出站 | `[R]` |

**结论**：上游默认会把更新请求和匿名遥测发到 `api.toonflow.net`，自有签名更新源未就绪前必须关闭。

#### 9.5.2 改动内容

见 §2.1「阶段三」的**逐行对照表**。摘要：

- 文件：4 个（`apps/server/src/routes/settings/save.ts`、`apps/server/src/utils/desktop/index.ts`、`apps/web/src/stores/desktopUpdate.ts`、`apps/web/src/stores/settings.ts`）
- `git diff --numstat` = **13 增 / 2 删**
- 提交：`30b77ec9b2659d10f6e6de8d36c2501ac0cb6420`，父提交 `246d1fcd`
- **零业务逻辑改动**：仅反转默认值、加硬守卫、放行 schema 键、配套运行时数据修正

#### 9.5.3 效果验证（实测原始输出）

运维 owner 的 net-log 前后对照：

| 指标 | 改前（run3） | 改后（after） | 结论 |
|---|---|---|---|
| `api.toonflow.net` 命中数 | 44 | **0** | ✅ 遥测关闭生效 |
| `data/settings.json` 中 `dataCollectionEnabled` | `true` | `false` 且未回写 | ✅ ④b 生效 |
| 更新路由响应 | 404「此接口仅在桌面客户端中可用」 | 仍 404 | ✅ 安全边界保持 |
| 监听地址 | `127.0.0.1:3000` | `127.0.0.1:3000` | ✅ loopback 保持 |
| server PID 级连接 diff | 零新增外联 | 零新增外联 | ✅ 无隐藏出站 |

**结论**：P1-06「抓包/日志证明零请求」与「默认关闭」均已实测通过。

#### 9.5.4 边界声明

- 这是**有意的本地 fork 偏离**，**不是**「上游内容零改动」；
- 变更可**随时回退**：`git revert 30b77ec9` 即可恢复上游原始行为；
- 该偏离**不影响** §4 的任何归档哈希；
- 开启路径（ed25519 签名 + 公钥钉扎 + 自有源校验）的设计见 `docs/baseline/AUTO-UPDATE-OFF.md` §5，**当前未实施**；
- 运行时数据修正（`data/settings.json` 置 `dataCollectionEnabled=false`）**不进入 git**，仅用于当前实例；新实例由代码默认值保证关闭。

---

## 10. 环境指纹

| 项 | 值 | 来源 |
|---|---|---|
| OS | Windows（PowerShell） | `[实物]` |
| git | `2.55.0.windows.2` | `[实物]` |
| node | `v26.1.0` | `[实物]` |
| npm | `10.5.0` | `[实物]` |
| **bun（PATH）** | **`1.1.38`** ⚠️ **不可用于本 fork**（不识别文本格式 `bun.lock` 的隔离安装布局，会导致 `Cannot find package` 类解析失败） | `[实物]` |
| **bun（项目本地，P1-02 起使用）** | `C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe` —— `--version` = **1.4.5**，大小 `115378776` B，SHA256 `e06ad0864463c68892ae71a2a64af7eae1585cac5dd9b80bc042f45605587cb1` | `[实物]` |
| ⚠️ 废弃路径 | `.tools\bun-1.4.5\package\bin\bun.exe` 是 npm postinstall 的 **450 B 占位 shim**（内容为 "Error: Bun's postinstall script was not run."），**不是 Windows 二进制，调用会失败** | `[实物]` |
| 上游声明的包管理器 | `bun@1.4.5`（根 `package.json` `packageManager`） | `[U]` |
| git `core.autocrlf`（仓库级） | `false` | `[实物]` |
| git `core.autocrlf`（全局 / 系统） | 未设置 / `true`（**均未改**） | `[实物]` |
| C 盘空闲 | 645.07 GB | `[实物]` |
| fork 目录体积 | 409.5 MB（clone 后） | `[实物]` |
| `node_modules` 体积 | 1362 MB（store 995 项 + 符号链接） | `[实物]` |
| 端口 3000 | **被本 fork 的 server 占用**（PID 33756，仅绑 127.0.0.1） | `[实物]` |
| 端口 10888 | FREE（multiTenant 关闭态**未启动**） | `[实物]` |
| 端口 8000 | **已占用**（PID 25568）= Django 平台，**不动** | `[实物]` |
| 端口 8188 | **已占用**（PID 27252）= ComfyUI，**不动** | `[实物]` |
| server 构建耗时 | 124 s（EXIT=0） | `[实物]` |

---

## 11. 复现命令

> ### ⚠️ 0. 【必须先做】把目标版本 bun 前置到 PATH
>
> **本机 PATH 原生的 bun 是 1.1.38，它不识别文本格式 `bun.lock` 的隔离安装布局**，会产生**假阴性**失败：
> `apps/desktop` 的 typecheck 报 `Cannot find package 'stubborn-utils'`，而该包在 `bun.lock` 与 bun store 中**确实存在** —— 这不是依赖缺失，而是 bun 版本不匹配导致的解析差异。
>
> **P1 全部后续任务的标准前置动作**：
>
> ```powershell
> $root = 'C:\AI\Ai_Agent\AI自媒体赛道'
> $bun  = "$root\.tools\bun-1.4.5\bun.exe"
> $env:PATH = "$root\.tools\bun-1.4.5;$env:PATH"   # ← 必须前置
> ```
>
> 前置后校验：
>
> ```powershell
> & $bun --version                 # 必须是 1.4.5
> (Get-Command bun).Source         # 必须指向 .tools\bun-1.4.5\bun.exe
> ```
>
> **注意**：某些脚本内部会再调 `bun`（例如 `bun run build:server` → `bun apps/server/scripts/buildStandalone.ts`，以及各包的 `typecheck` 脚本），此时**光用绝对路径调用外层命令不够**，必须把 1.4.5 前置到 PATH，否则内层调用会命中旧版 bun。
>
> **禁用路径**：`.tools\bun-1.4.5\package\bin\bun.exe` 是 npm postinstall 的 **450 B 占位 shim**，不是 Windows 二进制，调用会报「不是本 OS 平台的有效应用程序」。

### 11.1 复现本 fork 的建立

```bash
# 1) clone（38 s）
git clone https://github.com/HBAI-Ltd/Toonflow-app toonflow
cd toonflow

# 2) 两跳核验 tag → commit
git rev-parse v2.0.12                    # 8b9dba75068b9dba5b85c7f605b476d960ebd993
git rev-parse 'v2.0.12^{commit}'         # 2112d7cd65374d11ce67f64790705618c261f597

# 3) 建立本地 fork 载体并配置 remotes
git clone --bare . ../.git/forks/toonflow.git
git remote set-url origin <本地 bare 路径>
git remote add upstream https://github.com/HBAI-Ltd/Toonflow-app
git remote set-url --push upstream DISABLED_READ_ONLY_UPSTREAM

# 4) 固定行尾（必须，否则哈希全失配）
git config core.autocrlf false
git config core.eol lf
# 新增 .gitattributes 后：
git checkout -f HEAD -- .
```

### 11.2 复核归档哈希

```bash
# bun.lock
git hash-object bun.lock     # 271c244c5a3ed42f97e3c2652dac14d1a423e6e2

# 4 个补丁 + LICENSE（PowerShell）
Get-FileHash bun.lock, LICENSE, patches\vueFlowCore.patch, patches\vueFlowMinimap.patch, patches\piAgentCore.patch, patches\piCodingAgent.patch -Algorithm SHA256
```

### 11.3 复核无 CRLF 污染

```bash
git ls-files --eol | grep -c 'w/crlf'    # 期望 0
```

### 11.4 复核 remote 与禁止项

```bash
git remote -v
git config --get-regexp '^branch\..*\.(merge|remote)$'   # branch.master.remote 必须是 origin
git config --global --get-regexp '^pull\.'                  # 期望无输出
ls .git/hooks/ | grep -v '\.sample$'                       # 期望无输出
```

### 11.5 复核安装可复现性

```powershell
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$bun  = "$root\.tools\bun-1.4.5\bun.exe"
$env:PATH = "$root\.tools\bun-1.4.5;$env:PATH"        # ← 见 §11.0，必须前置
$env:npm_config_registry = 'https://registry.npmmirror.com'   # 仅镜像加速，不影响解析结果
Push-Location "$root\toonflow"
& $bun install --frozen-lockfile      # 期望 EXIT=0
git hash-object bun.lock              # 期望 271c244c5a3ed42f97e3c2652dac14d1a423e6e2
& $bun install --frozen-lockfile      # 期望 Checked ... (no changes)，lockfile 哈希不变
Pop-Location
```

### 11.6 复核补丁生效

```powershell
$nm = "$root\toonflow\node_modules\.bun"
# pi-agent-core
Select-String -Path "$nm\@earendil-works+pi-agent-core@0.85.1+*\node_modules\@earendil-works\pi-agent-core\dist\agent.js" -Pattern 'getQueuedMessages'
# vue-flow core
Select-String -Path "$nm\@vue-flow+core@1.48.2+*\node_modules\@vue-flow\core\dist\vue-flow-core.js" -Pattern 'createHandleIndex'
```

### 11.7 复核端口绑定与鉴权边界

```powershell
Get-NetTCPConnection -LocalPort 3000 -State Listen      # 期望 LocalAddress = 127.0.0.1
Get-NetTCPConnection -LocalPort 10888                   # 期望无输出（multiTenant 关闭态）
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3000/api/assets/list   # 期望 200（无鉴权）
```

---

## 12. P1 阶段验收结论

| 任务 | 状态 | 结论 |
|---|---|---|
| **P1-01** fork 与 remote | ✅ 通过 | SHA 精确匹配；`patches/` 4/4 匹配；`bun.lock` 双锚点匹配；upstream push 已技术阻断；基线 commit 原样保留 |
| **P1-02** 依赖可重现 | ✅ 通过 | 两次 `--frozen-lockfile` 均 EXIT=0，二次零变化；lockfile 未被改写；**4 个补丁实测生效**；无失败项 |
| **P1-03** Server | ✅ 通过 | `build:server` EXIT=0（124 s）；3000 **仅绑 127.0.0.1**；`/api` 真实路由 200；**10888 未启动**；R2 无持续出站 |
| **P1-04** Web/Desktop | ✅ Web 通过 / ⚠️ Desktop 失败（如实记录） | Web 产物完整（1252 文件 + index.html）；Desktop 因上游 `.hutch/` 未生成而失败，**归因上游缺陷/环境性，D12 后置不阻塞** |

### 12.1 失败与跳过项归因汇总

| 项 | 归因 | 是否阻塞 | 处置 |
|---|---|---|---|
| `build:server` 首次失败（`Cannot find package 'stubborn-utils'`） | **环境性** —— PATH 上 bun 1.1.38 不支持文本格式 `bun.lock` 的隔离安装布局 | 否 | 把 bun 1.4.5 置于 PATH 首位后 EXIT=0 |
| `build:desktop` 失败（`.hutch/dependencies.lock` ENOENT） | **上游缺陷/环境性** —— `.hutch/` 按设计不入库（`.gitignore` L14 忽略），需特定工具链生成 | 否（D12 后置） | **未改代码绕过**；如实记录完整错误 |
| server 启动早期一条到 `api.toonflow.net:443` 的短时连接 | **未完全定位** —— 已确认非遥测（遥测为浏览器侧）；server 侧 `api.toonflow.net` 的全部调用点均为请求触发，启动链无调用 | 否 | 已实测确认**无持续性请求**；触发点标注为未完全定位 |

### 12.2 风险与待决

| # | 事项 | 状态 |
|---|---|---|
| N1 | **3000 上存在无鉴权端点**（`assets/list`、`ai/models`） | 已由 loopback 加固封住；**若将来需改绑非 loopback，必须先给这些端点加鉴权** |
| N2 | `.hutch/` 缺失导致桌面打包不可复现 | 需上游的 Electrobun 工具链生成步骤；D12 后置 |
| N3 | `origin` 是本地 bare 载体，不是 GitHub 远端 fork | 若需多人协作，需先把 `origin` 换成真实远端（历史无需迁移） |
| N4 | 遥测（`anonymousData.ts` L146，默认开启）在 **Web 运行期**才会触发 | **已由 P1-06 关闭**：`30b77ec9` 反转默认值 + 数据修正 `data/settings.json` 置 `false`，net-log 实测改后零命中 |
| N5 | 启动早期那条外部连接未完全定位 | 建议 P1-06 的零请求探针顺带确认 |
| N6 | **上游语义陷阱**（前端 owner 发现） | 已记录，留作 P5 Agent 提示词/工具描述工作：① 权限白名单实为排除表（`allowImage=false` 时白名单内工具反被拒）；② 64 KiB 分支不可达（分页/投影预算先生效） |
| N7 | **应用装配层未端到端验证**（登录门 + 图形验证码） | 登记为 P1-04 未覆盖项；建议后续准备固定验证码/测试账号方案，或改在 P5 真实用户测试中补齐 |
| N8 | 本项目 P1 最小回归集 | 上游测试 = 0，须由本项目在 `tests/` 自建；建议纳入 `docs/architecture/CANVAS-CONTRACT.md` §6.5 的 53 条画布契约用例 + typecheck 全绿 + build:server 成功 |

### 12.3 后台作业

| job id | 内容 | 状态 |
|---|---|---|
| `pwsh-c09a1bc2cc9b4939` | `bun run start:server`（3000，PID 33756） | **已停止** —— 2026-12-05 10:29 机器重启致全部 WMI 进程死亡（含 PID 33756）；该后台作业记录仅作历史留档 |

> **不主动停止/重启 3000 server**；如需变更，先告知主控。
> （2026-12-05 更正：原记「保持运行」已过时 —— 该进程因 10:29 机器重启而死亡，详见上表。）

### 12.4 阻塞项

**无。**
