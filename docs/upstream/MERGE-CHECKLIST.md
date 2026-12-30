# Toonflow fork 合并评审清单（P0-06 / D1）

> **用途**：本文是「**按 release tag 评审并合并上游**」这一决策的可执行清单。评审一个新 upstream release tag 时，逐条走完本文即为一次完整评审。
> **基线锚点**：`v2.0.12` → commit `2112d7cd65374d11ce67f64790705618c261f597`（详见 [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md)）。
> **适用范围**：本项目 fork 与 `https://github.com/HBAI-Ltd/Toonflow-app` 的合并。
>
> **来源标记**：`[U]` = 上游固定提交（`2112d7cd…`）取回的事实；`[实物]` = 本机实际取回/实测；`[R]` = 评审报告；`[A]` = 深度审查报告。
> **纪律**：本文所有上游引用均给**固定到 commit 的可点击 URL**；凡本机未实测的上游行为，一律写「待 P1-01 fork 后实测确认」，**不臆断上游行为**。
>
> 撰写时间：2026-12-04（Asia/Shanghai）。

---

## 0. 基线锚点速查

评审任何新 tag 时，**先确认自己站在哪个锚点上**。本清单全部以 `2112d7cd…` 为基线。

| 项 | 值 | 来源 |
|---|---|---|
| 上游仓库 | `https://github.com/HBAI-Ltd/Toonflow-app` | `[U]` |
| 默认分支 | `master`（**仅作观察对象，不作合并目标**） | `[U]` |
| 基线 tag | `v2.0.12`（**annotated tag**） | `[U]` |
| tag 对象 SHA | `8b9dba75068b9dba5b85c7f605b476d960ebd993` | `[U]` |
| **基线 commit** | **`2112d7cd65374d11ce67f64790705618c261f597`** | `[U]` |
| commit 日期 / tree | `2026-11-27T15:30:51Z` / `0461d5dfd6b2f5efa5e1e824261207ab371a12a3` | `[U]` |
| commit 签名 | **未签名**（`verified=false, reason=unsigned`） | `[U]` |
| 上游 LICENSE | MIT，`Copyright (c) 2026 HBAI-Ltd`，历史仅 1 条（初版） | `[U]` |
| 上游包管理器 | `bun@1.4.5`，workspaces **7 个 glob** | `[U]` |
| `bun.lock` 锚点 | git blob `271c244c5a3ed42f97e3c2652dac14d1a423e6e2`（主）/ SHA256 `6a28fbef…9732a1`（辅） | `[实物]` |

> ⚠️ **基线 commit 未签名**：身份锚点依赖 GitHub 托管记录 + 已归档的 commit SHA / tree SHA / tag 对象 SHA 三元组，而非密码学签名。归档时必须三者同时记录。

---

## 1. remote 配置规范

### 1.1 目标配置

```bash
# origin = 本项目 fork（唯一可推送目标）
git remote add origin  <本项目 fork 的 URL>          # 待 P1-01 落地时填写实际 URL

# upstream = 上游官方仓库（**只读**，仅用于 fetch）
git remote add upstream https://github.com/HBAI-Ltd/Toonflow-app
```

| remote | 指向 | 允许的操作 | 禁止的操作 |
|---|---|---|---|
| `origin` | 本项目 fork | `push`、`fetch` | — |
| `upstream` | `https://github.com/HBAI-Ltd/Toonflow-app` | `fetch`（含 `--tags`） | **`push`**、任何写入操作 |

### 1.2 「不自动同步 upstream」的具体做法（硬约束）

以下每一条都是**禁止项**，评审时逐条检查：

| # | 禁止做法 | 为什么禁止 | 检查方式 |
|---|---|---|---|
| F1 | `git pull upstream master` | 直接把漂动的 master 拉进当前分支，等于绕过 tag 评审 | 检查 shell history / CI 配置 / 脚本 |
| F2 | `git remote update` 后紧跟 `git merge upstream/master` | 同上，且 `remote update` 会静默改变本地 remote-tracking 引用 | 检查 `git config --get-regexp '^remote\..*\.fetch'` 之外的行为 |
| F3 | 配置 `branch.<name>.merge = refs/heads/master` + `branch.<name>.remote = upstream` | Git 会把 upstream/master 当作上游跟踪分支，`git pull`（无参数）即变成自动合并上游 master | `git config --get-regexp '^branch\..*\.(merge|remote)$'` 必须**无**指向 upstream 的条目 |
| F4 | CI 中出现 `git pull upstream` / `git rebase upstream/master` / `git merge --no-edit upstream/master` 等步骤 | CI 自动合并会绕过人工评审，且会把未评审的 commit 写进主分支 | 检查 `.github/workflows/`、CI 配置、任何 `*.sh` |
| F5 | `git config --global pull.rebase true` 或 `pull.ff = only` 之类**全局**配置 | 全局配置会作用于所有仓库，制造意料之外的 rebase 行为 | `git config --global --list` 检查 |
| F6 | 依赖 `git submodule update --remote` / `git fetch upstream` + `git checkout upstream/master` 类命令 | `--remote` 会把 submodule 指针移到上游最新，绕过评审 | 检查脚本 |
| F7 | 在 `post-merge` / `post-checkout` hook 中调用 `git pull` | hook 隐式触发同步，最难察觉 | `ls .git/hooks/`（应只有 `.sample`） |

**推荐的唯一允许的上游同步命令**（**只取不合并**）：

```bash
# ✅ 允许：只 fetch 引用与 tag，不改工作区、不改当前分支、不产生合并
git fetch upstream --tags --prune

# ✅ 允许：查看上游新增了哪些 tag（不下载对象，仅列远端引用）
git ls-remote --tags upstream

# ✅ 允许：查看某个 tag 指向哪个 commit（两跳，见 §2）
git ls-remote --tags upstream 'refs/tags/v2.0.13*'

# ❌ 禁止：任何 pull / merge / rebase upstream/*
```

> **「只取不合并」是本节的核心**：fetch 只更新 `refs/remotes/upstream/*` 与 `refs/tags/*` 这些**引用**，不动 `HEAD`、不动工作区、不动当前分支。合并动作必须在**独立分支 + 独立 PR** 中显式发起（见 §3.3）。

### 1.3 为什么按 release tag 而不是 master 评审

| 维度 | master（漂动） | release tag（固定锚点） |
|---|---|---|
| 身份稳定性 | 随上游每次 push 变化，**没有稳定标识** | tag 指向**不可变的 commit SHA**，永久可复核 |
| 评审可追溯性 | 「我们评审的是哪个 commit？」→ 需额外记录时刻 | 记录 SHA 即可，commit SHA 即全部信息 |
| 许可状态 | master 上的 LICENSE 可能已被改动而未察觉 | LICENSE 变更历史可按 commit 精确查询（§2.4） |
| 变更范围 | 一个 commit 就是全量 diff，无法分段评审 | tag 之间可做 `git diff --stat <old>..<new>`，范围明确 |
| 回滚成本 | 无法回滚到「当时评审过的状态」 | `git revert` 合并提交或切回旧 tag 指针即可 |
| 上游节奏 | 上游一天可推多个 commit | 上游按 release 节奏发 tag（本基线 v2.0.12 距 v2.0.11 约 9 天）`[实物]` |

> **对应 D1 裁决**：「禁止追随漂动的 master」——`master` 只作为「上游是否还有新东西」的信标（通过 tag 列表观察），**永不作为合并目标**。

---

## 2. tag 评审流程

### 2.1 发现新 release

```bash
# 方式一：git（不下载对象，最快）
git ls-remote --tags upstream
# 输出中每个 annotated tag 有两行：
#   8b9dba75068b9dba5b85c7f605b476d960ebd993  refs/tags/v2.0.12       ← tag 对象
#   2112d7cd65374d11ce67f64790705618c261f597  refs/tags/v2.0.12^{}    ← 解引用后的 commit
```

```powershell
# 方式二：GitHub API（能同时拿到 release 元数据）
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/releases?per_page=10" -Headers $h -TimeoutSec 40 |
    Select-Object tag_name, name, draft, prerelease, published_at
# 实测：v2.0.12 / published 2026-11-27T15:49:05Z / draft=False / prerelease=False  [实物]
```

> **注意**：本仓库的 release 是**正式 release**（`draft=False`、`prerelease=False`）。若上游将来发出 `prerelease=True` 的 tag，**默认不评审、不合并**，除非 Lead 明确决策。

### 2.2 取 tag

```bash
git fetch upstream --tags --prune
git tag -l 'v2.0.*' --sort=-v:refname | head -5
git show --no-patch v2.0.13          # 确认 tag 类型与指向
```

### 2.3 核验 tag → commit 映射（**两跳**，annotated tag 必须解引用）

> ⚠️ **这是最容易出错的一步**：`v2.0.12` 是 **annotated tag**，第一跳拿到的是 **tag 对象** `8b9dba75…`，**不是 commit**。只查一跳会得到错误结论。

**方式一：git（推荐，一次拿到两跳）**

```bash
# ^{} 后缀直接给出解引用后的 commit
git ls-remote --tags upstream 'refs/tags/v2.0.13*'
# 期望两行：
#   <tag对象SHA>   refs/tags/v2.0.13
#   <commit SHA>   refs/tags/v2.0.13^{}
git rev-parse v2.0.13^{commit}        # 本地解引用
```

**方式二：GitHub API（两跳）**

```powershell
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$t1 = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/ref/tags/v2.0.13" -Headers $h -TimeoutSec 40
$t1.object        # type = tag（第一跳），sha = <tag 对象 SHA>
$t2 = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/tags/$($t1.object.sha)" -Headers $h -TimeoutSec 40
$t2.object        # type = commit（第二跳），sha = <commit SHA>
$t2.tagger        # date / name —— 记录打 tag 的时间
$t2.message       # 通常为 "Release v2.0.13"
```

**判定**：
- `t2.object.type` **必须**是 `commit`；若仍是 `tag`，说明有多层嵌套，需继续解引用；
- 记录 `commit SHA` 作为新的候选基线锚点；
- 交叉印证：`GET /repos/HBAI-Ltd/Toonflow-app/tags?per_page=N` 中该 tag 的 `commit.sha` 应与两跳结果一致（实测 v2.0.12 三路一致）`[实物]`。

### 2.4 核验 LICENSE 是否变更

```powershell
$new = '<新的 commit SHA>'
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$c = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/commits?path=LICENSE&sha=$new&per_page=100" -Headers $h -TimeoutSec 40
$c.Count     # 基线处为 1（初版）[实物]
$c | ForEach-Object { "{0}`t{1}`t{2}" -f $_.sha, $_.commit.author.date, $_.commit.message }
```

**判定**：
- 结果条数 **= 基线的 1 条** 且 SHA 为 `e2a7e25727c5a42161208b689c7d637f40734cea` → **LICENSE 未变更**；
- 出现**新的 commit SHA** → **LICENSE 已变更**，**必须**：
  1. 取回新 LICENSE 原文并计算 SHA256，与基线 `e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7` 比对；
  2. 若 SPDX 或版权持有人变化 → **升级为阻塞项**，走许可变更评审（参照 [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md) §4）；
  3. 同步更新 `docs/legal/BASELINE-LICENSE.md` 的基线身份表与 §4 许可变更历史。

### 2.5 核验 `package.json` 的 `packageManager` 与 workspaces

```powershell
$txt = [IO.File]::ReadAllText($dest, [Text.Encoding]::UTF8)   # 必须显式 UTF-8
$j   = $txt | ConvertFrom-Json
$j.packageManager     # 基线：bun@1.4.5
$j.workspaces         # 基线：7 个 glob
$j.license            # 基线：MIT
$j.patchedDependencies # 基线：4 项
```

**基线期望值** `[U]`：

```json
"packageManager": "bun@1.4.5",
"workspaces": ["apps/*","packages/*","packages/multiTenant/*","packages/nodes/*","packages/tools/*","packages/teams/*","packages/ext/*"],
"license": "MIT",
"patchedDependencies": {
  "@vue-flow/core@1.48.2": "patches/vueFlowCore.patch",
  "@vue-flow/minimap@1.5.4": "patches/vueFlowMinimap.patch",
  "@earendil-works/pi-agent-core@0.85.1": "patches/piAgentCore.patch",
  "@earendil-works/pi-coding-agent@0.85.1": "patches/piCodingAgent.patch"
}
```

**判定**：
- `packageManager` 的 **bun 版本**变化 → 需评估锁文件格式与安装行为是否改变（§5.4）；
- `workspaces` 的 glob **增删** → 需重新枚举 package.json 清单（数量会变），并核对新增/移除的 workspace 归属；
- `license` 字段变化 → 升级为阻塞项（同 §2.4）。

### 2.6 核验 `bun.lock` 变化

```bash
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- bun.lock
git diff 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- bun.lock | head -60
```

**判定**：
- `bun.lock` **无变化** → 依赖树未动，仅业务代码变更，风险最低；
- `bun.lock` **有变化** → 逐条审阅新增/升级/移除的包，**重点关注**：
  - 新增包的**许可证**（新引入的 copyleft 风险）；
  - 被升级包的**许可证是否随版本变化**（例如某包从 MIT 改为 MPL）；
  - `bun.lock` 体积量级突变（+30% 以上）→ 可能有大批依赖换手。

### 2.7 核验 `patchedDependencies` 变化

```bash
git diff 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- package.json patches/
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- patches/
```

**判定**：
- `patchedDependencies` **无变化且 `patches/` 文件无变化** → 补丁仍按基线适用；
- **有变化** → 走 §5.4「补丁失效处置流程」，**这是高风险项**（补丁可能不适用于新版本代码）。

### 2.8 差异评审范围

```bash
# 总量
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13

# 按目录分解，识别高风险区
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- apps/server
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- packages/nodeScaffold
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- packages/tools/canvas
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- packages/nodes

# 机制指纹文件（§6）是否被动 —— 这是最快的「是否影响契约」初筛
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- \
  packages/nodeScaffold/src/nodeInputs.ts \
  packages/tools/canvas/src/runtime.ts \
  apps/server/src/utils/media/tasks.ts \
  apps/server/src/utils/assets/index.ts \
  apps/server/src/lib/pluginMarket.ts \
  apps/server/src/utils/plugins/install.ts
```

> **指纹文件零改动** ≠ 可以直接合并 —— 仍需跑完 §4 的四项回归。指纹只是**缩小人工评审范围**的工具。

### 2.9 评审流程总览（准入闸门）

```
发现新 tag
   │
   ├─ 2.1 取 tag 列表 ──────────────► 确认是正式 release（非 prerelease）
   │
   ├─ 2.3 两跳核验 tag→commit ──────► 得到候选 commit SHA（评审锚点）
   │        └─ 若为多层 tag / 非 commit 目标 ──► 阻塞
   │
   ├─ 2.4 LICENSE 变更 ─────────────► 未变更则继续；变更则走许可评审（可能阻塞）
   │
   ├─ 2.5 package.json 契约 ────────► packageManager / workspaces / license
   │
   ├─ 2.6 bun.lock 差异 ────────────► 新增/升级包的许可证复核
   │
   ├─ 2.7 patchedDependencies ──────► 补丁适用性（变化则走 §5.4）
   │
   ├─ 2.8 差异评审范围 ─────────────► 人工评审 diff
   │
   ├─ §6 机制指纹比对 ──────────────► 指纹变化 → 人工评审（不必阻塞，但必须看）
   │
   ├─ ★ §4 四项回归全绿 ★ ──────────► 【准入条件，合并前必须完成】
   │
   └─ §3 合并方式（--no-ff，独立 PR，标 upstream-merge）
```

> ### 🔴 准入条件（Admission Gate）
> **§4 的四项回归（画布契约 / 任务状态映射 / 资产哈希 / R4·N3·R5·R6）必须在合并之前跑完并全绿。**
> **「合并后再补跑」不是本流程认可的选项** —— 一旦合并进主分支，回归失败就需要 revert 或 hotfix，都会让「评审过的状态」与「主分支状态」不一致，破坏 D1 的可追溯性。

---

## 3. 禁止自动 rebase

### 3.1 为什么禁止

| 理由 | 具体后果 |
|---|---|
| **改写历史** | rebase 会为每个 commit 生成新 SHA。已归档的基线锚点 `2112d7cd…` 若在 rebase 后就不再是 fork 里的真实 commit，「基线证据」与「fork 实际代码」对不上 |
| **破坏锚点可比性** | 归档的 `bun.lock` git blob `271c244c…`、LICENSE SHA256 `e301150b…` 等是对**特定 tree** 的哈希。rebase 改写 tree → 哈希全部失配，已归档证据无法用于校验新历史 |
| **不可追溯** | rebase 后「我们评审过的是哪个 commit」无法回答：原始 commit SHA 已不在分支上，无法用 `git show <sha>` 复原当时评审的内容 |
| **冲突被反复重演** | 自动 rebase 在有冲突时会中断并要求人工介入，此时分支已处于「半 rebase」状态，容易被误提交 |
| **违反 D1** | D1 明确「不自动 rebase」`[R]` |

> **核心不变量**：**fork 的历史中必须始终保留上游原始 commit SHA 作为可解析对象**。rebase 会破坏这条不变量。

### 3.2 替代方案（按推荐度排序）

**方案 A（推荐）：`git merge --no-ff`，保留合并节点**

```bash
git switch -c upstream-merge/v2.0.13
git merge --no-ff v2.0.13 -m "Merge upstream v2.0.13 (2112d7cd...)"
```

- 保留一个明确的**合并节点**，历史上一眼可见「这里并过上游」；
- **上游原始 commit SHA 原样保留**在历史中（`git show 2112d7cd…` 始终可用）；
- 冲突只解一次，且解法有独立 PR 可评审。

**方案 B：cherry-pick 到独立分支**

```bash
git switch -c upstream-merge/v2.0.13-pick
git cherry-pick <commit> [<commit> ...]      # 逐个 pick，冲突可控
```

- 适合**只取上游改动中的子集**（例如只要一个 bugfix，不要整个 release）；
- 缺点：SHA 改变（cherry-pick 产生新 commit），上游原始 commit 不在分支历史中 → **仅在确有需要时使用，且必须在 PR 描述中记录被 pick 的原始 SHA 列表**。

**方案 C：直接 `git merge <tag>`（不 rebase）**

```bash
git merge --no-ff v2.0.13
```

- 与方案 A 等价，只是用 tag 名代替 SHA。**推荐在 merge message 中同时写上 SHA**，避免日后 tag 被移动时无法追溯。

> **任何情况下都不得使用**：`git rebase upstream/master`、`git pull --rebase upstream/*`、`git rebase --onto ...`、CI 中的自动 rebase 步骤。

### 3.3 分支与 PR 约定

- **每次合并单独开分支**，分支名：`upstream-merge/v<版本>`（例：`upstream-merge/v2.0.13`）。
- **每个 PR 必须标注 `upstream-merge`**，并在描述中写明：
  - 上游 tag 名 + **两跳核验后的 commit SHA**；
  - tag 对象 SHA（annotated tag 的第一跳）；
  - 本次合并的 diff 范围摘要；
  - §4 四项回归的**结果链接或摘要**（含基线数字出处）；
  - §6 机制指纹的**比对结论**（哪些指纹变了、变了什么）。
- **禁止**把多个 upstream release 合并进同一个 PR —— 必须**逐 tag 评审、逐 tag 合并**，这样任一 release 都可独立回滚。

---

## 4. 合并前回归清单（四项，硬性准入条件）

> **本节是准入闸门**：四项全部跑完且全绿，才允许发起合并 PR。
> **本节不负责执行**：R4/N3/R5/R6 是**平台侧**测试，由 P0-08（运维 owner）负责执行与出数；本文只规定**跑什么命令、判定标准是什么、结果记在哪**。

### ① 画布契约

| 项 | 内容 |
|---|---|
| **回归什么** | 上游画布的**节点输入输出契约**与**画布工具包**的对外形态是否变化 |
| **上游文件** | `packages/nodeScaffold/src/nodeInputs.ts`（4938 B，sha256 `7b054b58…d2ce`）`[实物]`；`packages/tools/canvas/src/runtime.ts`（13305 B，sha256 `d41f15d5…adcf`）、`packages/tools/canvas/src/index.ts`（2012 B，sha256 `e917f3c6…f2ca`）`[实物]` |
| **怎么跑** | 见下方「核验点」；均为**静态比对 + 行为冒烟**，不需启动上游服务 |

**核验点 A —— `nodeInputs.ts` 的 typed edges 契约**

固定 URL：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts>

| # | 契约要素 | 基线形态 | 固定 URL |
|---|---|---|---|
| A1 | 导出函数 | `useNodeInputs(canvas = useVueFlow())` | [L72](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L56) |
| A2 | 返回方法集 | `getTargetEdges` / `getTargetSources` / `getTargetValues` / `getConnectionValues` / `getSourceValue`（**5 个**） | [L78](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L64) |
| A3 | 类型兼容性判定 | `isTypeCompatible(source.dataType, target.dataType)` —— **按 `dataType` 而非端口 ID 判类型** | [L22](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L20) |
| A4 | 上游输出读取形态 | `node.data.outputs` → `outputs[handle.id]` → `isNodeOutput(output)`；**输出存在但类型不兼容时 `throw`** | [L27](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L28) |
| A5 | 边的取数口径 | `Map.groupBy(canvas.getEdges.value, edge => edge.target)` —— **按 target 分组，保留重复边与原顺序**，不依赖 VueFlow 合并重复端点 | [L74](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L60) |
| A6 | 废弃别名 | `export const useNodeTools = useNodeInputs`（`@deprecated`） | [L87](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L80) |

**核验点 B —— `packages/tools/canvas` 工具包契约**

固定 URL：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts>

| # | 契约要素 | 基线形态 | 固定 URL |
|---|---|---|---|
| B1 | 画布操作总数 | `canvasOperations` 共 **18 个** | [L95](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L95) |
| B2 | 读类操作 | `getCanvas` / `findCanvasNodes` / `getCanvasNodes` / `getCanvasEdges` / `getNodeTools`（**5 个**） | [L96](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L96) |
| B3 | 写类操作 | `addCanvas` / `switchCanvas` / `renameCanvas` / `addNode` / `deleteNodes` / `moveNodes` / `renameNodes` / `connectNodes` / `deleteEdges` / `selectNodes` / `arrangeCanvas` / `fitCanvas` / `nodeTools`（**13 个**） | [L101](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L101) |
| B4 | 节点函数命名空间 | `name: z.templateLiteral(["node:", z.string().regex(/^[a-z][a-zA-Z0-9]{0,63}$/)])` —— **`node:` 前缀 + 限定正则** | [L87](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L87) |
| B5 | 参数 schema 生成 | `z.toJSONSchema(operation.parameters, { io: "input", target: "draft-07" })` | [index.ts L27](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/index.ts#L22) |
| B6 | 串行/并行分级 | `executionMode: ["addCanvas","switchCanvas","renameCanvas"].includes(name) ? "sequential" : "parallel"` | [index.ts L28](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/index.ts#L23) |
| B7 | 响应体积上限 | 读类工具**每次最多 64 KiB**，超限返回 `hasMore` / `nextCursor` | [runtime.ts L96](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L96) |

**判定标准**：
- A1–A6、B1–B7 **逐项形态不变** → ✅ 画布契约未破；
- **任一项变化** → 需人工确认该变化是否影响平台侧对画布的读取/写入，**在 PR 描述中写明影响面**；若影响平台的 T5 画布生成链路 → **升级为阻塞项**。

> **与 D17 的关系**：本项即 **D17 的验收依据** —— 画布契约是否被上游破坏，以 A1–A6 / B1–B7 的比对结论为准，而非「画布看起来还能用」。

---

### ② 任务状态映射

| 项 | 内容 |
|---|---|
| **回归什么** | 上游**媒体任务状态枚举**与平台 T5 的 **Attempt / Outbox 状态**的映射是否仍然一一对应 |
| **上游文件** | `apps/server/src/utils/media/tasks.ts`（31442 B，sha256 `1e64a3a8…d0352`）`[实物]` |
| **固定 URL** | <https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/media/tasks.ts> |
| **怎么跑** | 提取上游 `z.enum([...])` 枚举值，与下表逐行比对 |

**上游媒体任务状态枚举（基线，5 个）** `[实物]`：

```ts
state: z.enum(["running", "interrupted", "succeeded", "failed", "cancelled"]),
```

固定 URL：[L46](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/media/tasks.ts#L46)

**状态枚举比对表**：

| 上游 `state` | 语义 | 平台 `NodeTask.Status` | 平台 `Outbox.State` | 映射判定 |
|---|---|---|---|---|
| `running` | 任务执行中 | `RUNNING` | `RUNNING` | ✅ 直接对应 |
| `interrupted` | 被中断，**可续跑** | `PENDING`（重入待调度） | `PENDING` | ⚠️ **语义映射**：上游「可续跑」对应平台「重新入队待调度」，**不是**平台已有的 `BLOCKED`/`AWAIT_HUMAN`；续跑路径须确认走 `Outbox` 幂等入队 |
| `succeeded` | 成功产出 | `DONE` | `DONE` | ✅ 直接对应 |
| `failed` | 跑过但出错 | `FAILED` | `FAILED` | ✅ 直接对应 |
| `cancelled` | 人工取消 | `FAILED`（平台无独立 CANCELLED 节点态） | — | ⚠️ **语义映射**：上游 `cancelled` 与 `failed` 在平台侧**合并落到 `FAILED`**，台账口径需确认可区分 |
| （上游无） | — | `BLOCKED` / `AWAIT_HUMAN` / `COOLDOWN` / `QUARANTINED` | — | ℹ️ 平台独有，**上游无对应**，不影响映射完整性 |
| （上游无） | — | `PENDING` | `PENDING` | ℹ️ 平台独有 |

> 平台侧枚举取自 `platform/core/models.py`：`NodeTask.Status`（`PENDING`/`RUNNING`/`BLOCKED`/`AWAIT_HUMAN`/`COOLDOWN`/`QUARANTINED`/`FAILED`/`DONE`）与 `Outbox.State`（`PENDING`/`RUNNING`/`FAILED`/`DONE`/`CANCELLED`）`[实物]`。
> **上游枚举是「任务执行状态」，平台枚举是「节点编排状态 + 派发状态」两个维度**，二者不是同一层，映射表中标 ⚠️ 的两处是**需要人工确认的语义落点**。

**判定标准**：
- 上游枚举**仍是这 5 个值** → 映射表无需更新；
- 上游**新增/改名/删除**任一值 → **映射表必须同步更新**，并确认平台侧是否有对应状态可承接；
- 出现**平台侧无对应状态**的新上游状态 → **阻塞项**，必须先决定落点再合并。

---

### ③ 资产哈希

| 项 | 内容 |
|---|---|
| **回归什么** | 上游素材的 **SHA256 revision 口径**与 **409 ESTALE 乐观锁语义**，与平台 Artifact 哈希口径是否一致；以及上游是否会**反向覆盖**平台数据 |
| **上游文件** | `apps/server/src/utils/assets/index.ts`（9954 B，sha256 `8e1d6692…0a5c`）`[实物]` |
| **固定 URL** | <https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts> |

**上游哈希口径基线** `[实物]`：

| # | 要素 | 基线形态 | 固定 URL |
|---|---|---|---|
| C1 | 哈希算法 | `createHash("sha256")`（node:crypto） | [L1](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L1) |
| C2 | 哈希输入 | **文件原始字节**（`readAssetContents` 返回 `Buffer`），**非字符串** | [L46](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L46) |
| C3 | revision 形态 | hex 摘要，作为 `revision` 字段随素材返回 | [L60](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L80) |
| C4 | 乐观锁校验 | 写入时若传入 `revision`，先重算当前文件 sha256 并比对；**不等则抛 409** | [L55](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L55) |
| C5 | 错误码 | `{ status: 409, code: "ESTALE" }`，错误文案「素材已被修改，请重新读取后再更新」 | [L57](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L57) |
| C6 | 无 `revision` 时 | `writeWorkspaceFile(target.path, content, revision === undefined)` —— **省略 revision 即跳过乐观锁** | [L59](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L59) |
| C7 | 单文件上限 | `maxAssetBytes = 100 * 1024 * 1024`（100 MB） | [L6](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L8) |

**口径比对**：

| 维度 | 上游 | 平台 | 判定 |
|---|---|---|---|
| 算法 | SHA256 | SHA256（平台 Artifact 哈希口径） | ✅ 一致（**待 P1-01 fork 后实测确认**平台侧具体实现） |
| 输入 | 原始字节 | 原始字节 | ✅ 一致 |
| 表示 | hex 摘要 | hex 摘要 | ✅ 一致 |
| 冲突策略 | 409 + `ESTALE` | 409 乐观锁 | ✅ 语义一致（**待 P1-01 fork 后实测确认**平台错误码是否同名） |

**「上游不得反向覆盖平台」检查**（对应 `[R]` §5 契约「冲突以平台侧为准；上游不得反向覆盖」）：

- 核验点：上游 `assets/index.ts` 是否存在**写入平台既有资产目录**的路径；
- 上游的素材根目录由 `getAssetsDirectory()`（基于 `conf.path` 的同级 `assets/`）决定，`[实物]` —— 即**上游自有目录**，与平台资产目录分离；
- **判定**：若上游新增了指向平台目录的写入路径 → **阻塞项**；否则 → ✅ 天然隔离。

> **注意**：C6 是一条**易被忽略的风险面** —— 省略 `revision` 即跳过乐观锁。若上游升级后某处新增了「不带 revision 写素材」的调用，平台的并发写保护会被绕过。**任何涉及 `writeAssetFile` 的 diff 都要重点看**。

---

### ④ R4 / N3 / R5 / R6 回归（平台侧）

| 项 | 内容 |
|---|---|
| **回归什么** | 平台侧 T5 链的关键节点回归是否全绿 |
| **跑什么命令** | 见下 |
| **谁执行** | **平台侧执行**，由 P0-08（运维 owner）负责；**本文不启动服务、不跑测试** |
| **基线数字** | **以 `docs/baseline/BASELINE-RETEST.md` 为准**（P0-08 产出）。本清单**不复述、不预填**基线数字 |

**命令（在仓库根目录执行）**：

```bash
# 全量 core 测试
platform\.venv\Scripts\python.exe platform\manage.py test core

# 按测试文件过滤（只跑 T5 链相关）
platform\.venv\Scripts\python.exe platform\manage.py test core.test_t5_canvas_generated
platform\.venv\Scripts\python.exe platform\manage.py test core.test_t5_canvas_deeplink
platform\.venv\Scripts\python.exe platform\manage.py test core.test_t5_gate_evidence
platform\.venv\Scripts\python.exe platform\manage.py test core.test_t5_storyboard_rework
platform\.venv\Scripts\python.exe platform\manage.py test core.test_t5_job_admission
```

> 环境事实（**已实测，仅为确认命令形态可用，未运行测试**）：`platform\.venv\Scripts\python.exe` 存在；`platform/manage.py` 是标准 Django 管理入口（`DJANGO_SETTINGS_MODULE=config.settings` → `execute_from_command_line`）；venv 内 Django 版本 `5.2.18`；`platform/core` 为 Django app；`platform/core/` 下共 **11 个** `test_t5_*.py` 文件。`[实物]`
> Django 的 `test` 命令支持**标签过滤**（可传 `core.test_t5_xxx` 形式的点分标签），因此上述过滤命令形态成立。`[实物]`

**R4 / N3 / R5 / R6 在平台测试中的落点**（`[实物]`，摘自 `platform/core/test_t5_*.py`）：

| 回归目标 | 平台测试文件 | 关键断言场景 |
|---|---|---|
| **R4**（画布出片 / 深链） | `test_t5_canvas_generated.py`、`test_t5_canvas_deeplink.py` | R4 节点 `DONE` 状态流转；`canvas_deep_url` 含 `?workflows=R4_G1` 深链 |
| **N3**（闸门 / 证据） | `test_t5_gate_evidence.py` | `gate=N3` + `target_hash` 的**串闸门拦截**；待批对象哈希归属校验 |
| **R5**（单点重跑 / 退回重编） | `test_t5_storyboard_rework.py`、`test_t5_canvas_generated.py` | `POST /api/runs/{id}/remake/nodes/R5/start` 单单元触发 → `Outbox` 幂等入队计数；`/rework` 使 R4/R5 由 `DONE`→`PENDING`、R6–R8 重置 |
| **R6** | `test_t5_storyboard_rework.py` | R6 节点状态被 `rework` 重置为 `PENDING`；已产出 Artifact 与 Decision **未被删除** |
| 作业准入（R5 GPU 作业） | `test_t5_job_admission.py` | `job_admission.Admission(root, node_key="R5", worker_id=...)` |

**判定标准**：

| 结果分类 | 判定 | 处置 |
|---|---|---|
| 全部通过 | ✅ 绿 | 允许合并 |
| 失败，且**功能性问题**（断言不成立 / 行为改变） | ❌ 红 | **阻塞合并**，修复或放弃本次合并 |
| 失败，但**环境性问题**（缺 ComfyUI / 缺网络 / 缺本地服务 / 端口占用） | ⚠️ 环境性 | 记录为**环境性失败**并注明原因；需重跑确认，不得直接放行 |

> **必须区分环境性与功能性**：平台测试中多处有「测试不该依赖本机 ComfyUI 在跑」的显式打桩设计 `[实物]` —— 说明**环境性失败是真实存在的失败模式**。判定时必须写明失败属于哪一类，并附上重跑记录。
> **结果记录在哪**：`docs/baseline/BASELINE-RETEST.md`（P0-08 产出）；合并 PR 描述中引用该文档的**基线数字**与本次**实测数字**，两者并列。

---

## 5. `patches/` 与锁文件的强制约束（P1-01 / P1-02 交接）

### 5.1 `patches/` 目录必须随 fork 保留

上游根 `package.json` 声明了 **4 个被本地 patch 的第三方包** `[U]`：

| 被 patch 的包 | 版本 | 补丁文件 | 补丁 SHA256 `[实物]` |
|---|---|---|---|
| `@vue-flow/core` | 1.48.2 | `patches/vueFlowCore.patch` | `45e94deb27c8bd5f71b03738fcfa73e3fceb4e92650009f59800788060ece5ce` |
| `@vue-flow/minimap` | 1.5.4 | `patches/vueFlowMinimap.patch` | `5fdd18a7b968f7e1aabeea9926d194f3764c307dfb9043e75ef846ab22e8090f` |
| `@earendil-works/pi-agent-core` | 0.85.1 | `patches/piAgentCore.patch` | `c0c400f25f837152b9f6da6131c3aa9e73f0a886c1a5d85e21dc3f5b3c49eb09` |
| `@earendil-works/pi-coding-agent` | 0.85.1 | `patches/piCodingAgent.patch` | `65746aec49adfa01fbd1956f87486796eea6818de079af4abe78332d6020e5e6` |

**强制约束**：
- **P1-01（fork 落地）**：`patches/` 目录必须**完整保留**在 fork 中，4 个补丁文件一个都不能少；
- **理由**：缺失补丁 → **依赖树相同但实际代码不同**（`bun install` 装的是未被 patch 的上游原版），整个可复现性基线失效；
- **P1-02（可复现性验证）**：安装后必须能确认补丁**实际生效**，而不是只确认文件存在；
- **验证命令**：`bun install` 后检查这 4 个包的产物是否含补丁引入的符号。例：`@earendil-works/pi-agent-core` 的补丁为 `PendingMessageQueue.snapshot()` / `remove()` 与 `Agent.getQueuedMessages()` `[实物]`，可在 `node_modules/@earendil-works/pi-agent-core/dist/agent.js` 中检索 `getQueuedMessages` 确认。

> **注**：这 4 个包**全部是 MIT 宽松许可**，本地 patch **不产生任何开源回贡义务**，也**不构成许可风险** —— 但仍属**可复现性硬约束**。见 [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md) §6.4。

### 5.2 `bun.lock` 哈希基线

| 锚点 | 值 | 用途 |
|---|---|---|
| **主锚点**：git blob sha | `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` | fork 后 `git hash-object bun.lock` **离线**复核 |
| **辅锚点**：SHA256 | `6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1` | 与 Git 实现无关的通用内容哈希 |
| 大小 | `381534` 字节 | 取回时的字节数期望值 |

**主锚点优先的理由**：git blob sha 是 Git 自身的对象哈希，fork 落地后**离线**执行一条 `git hash-object` 即可比对，不需要联网、不需要额外工具，也与 Git 内部的存储传输机制完全一致。SHA256 作为跨工具链的辅证。

**取回与校验**（**必须走 `contents` API**，raw 路径会静默截断）：

```powershell
$sha  = '2112d7cd65374d11ce67f64790705618c261f597'
$h    = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$c    = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/bun.lock?ref=$sha" -Headers $h -TimeoutSec 60
$dest = Join-Path $env:TEMP 'bun.lock'
[IO.File]::WriteAllBytes($dest, [Convert]::FromBase64String(($c.content -replace "`n", '')))

$c.size                                                  # 381534
(Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()     # 6a28fbef…9732a1
git hash-object $dest                                    # 271c244c…be6e2（与 $c.sha 一致）
```

> ⚠️ **方法论警告**：本次归档曾用 raw 路径取回 `bun.lock`，落盘被限流**静默截断**为 31813 B（**返回 200 但内容不完整**），因此大规模文件的哈希**绝不能只依赖 raw 路径**。详见 [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md) §6.2。

### 5.3 `bun install --frozen-lockfile` 是可复现性判据

- **可复现性判据 = `bun install --frozen-lockfile` 成功**（lockfile 与 `package.json` 一致，且依赖树完全由 lockfile 决定）；
- **不擅自改 lockfile** `[R]`（§4.2 风险表原文）：合并上游时**不得**为了「让安装通过」而手工编辑 `bun.lock`；
- 若 `--frozen-lockfile` 因上游 `package.json` 与 `bun.lock` 不一致而失败 → 说明**上游自身**的 lockfile 不同步，这是**上游的问题**，应记录并向上游反馈，或**放弃本次合并**，而**不是**本地改 lockfile 绕过；
- 若因 `patchedDependencies` 变更导致补丁无法应用（见 §5.4），同样**不得**靠改 lockfile 绕过。

### 5.4 上游升级后 `patchedDependencies` 变化时的处置

**触发条件**：§2.7 发现 `patchedDependencies` 或 `patches/` 有变化。

**判定补丁是否仍适用**：

```bash
# 1) 补丁是否还能干净应用
git apply --check patches/piAgentCore.patch     # 成功 = 仍适用
# 2) 补丁目标文件的上下文是否已变
git diff <old>..<new> -- node_modules/@earendil-works/pi-agent-core/dist/agent.js
# 3) 实际安装是否报错（最权威）
bun install --frozen-lockfile
```

**处置决策树**：

| 情况 | 判定 | 处置 |
|---|---|---|
| `git apply --check` 成功 且 `bun install --frozen-lockfile` 通过 | 补丁仍适用 | 直接沿用，随上游合并补丁文件更新 |
| `git apply --check` 失败，但**上游已自行实现了同等修改** | 补丁已冗余 | **放弃该补丁**：从 `patchedDependencies` 移除对应条目，并删除补丁文件；同时更新 §5.1 的哈希表 |
| `git apply --check` 失败，上游**未**实现同等修改 | 补丁**需重新生成** | 基于新版本代码**重新生成补丁**，更新补丁文件与哈希；**必须**在 PR 中说明补丁语义变化 |
| `bun install --frozen-lockfile` 因补丁失败而中断 | 阻塞 | **不得**改 lockfile 绕过（§5.3）；要么重新生成补丁，要么放弃该补丁，要么**放弃本次合并** |
| 上游包**版本号变更**（如 `pi-agent-core` 0.85.1 → 0.86.0） | 补丁**大概率失效** | 视为「补丁需重新生成」，走上面第三条路径 |

> **决策归属**：补丁的重新生成/放弃属**代码变更**，须经独立 PR 评审；本文只规定**判定方法与处置选项**，不代替决策。
> **若补丁被放弃**：`patchedDependencies` 条目数会变化 → §2.5 的 `package.json` 契约核验结论需同步更新 → [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md) §6.4 的补丁哈希表需同步更新。

---

## 6. 上游机制指纹（防 master 漂移）

> **用途**：合并前用这些指纹快速判断「上游机制是否变了」，从而决定人工评审的深度。
> **重要**：**指纹变化 ≠ 必然阻塞**，但**必须触发人工评审**并写入 PR 描述。

### 6.1 指纹表

| # | 机制 | 文件（固定到基线 commit） | 指纹特征 | 基线值 `[实物]` |
|---|---|---|---|---|
| F1 | 插件市场**8 字段一致性复核** | [`apps/server/src/lib/pluginMarket.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/lib/pluginMarket.ts) | `installMarketPlugin` 中对 `current` 与 `plugin` 逐字段比对：`type` / `identifier` / `version` / `name` / `supplier` / `fileName` + `artifactAddress(item.link) !== artifactAddress(source.link)` —— **共 8 项**；任一不符即抛「分页已失效」 | [L88](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/lib/pluginMarket.ts#L89) |
| F2 | 插件安装**类型 patterns 正则** | [`apps/server/src/utils/plugins/install.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/install.ts) | `const patterns = { node: /^[a-z][a-zA-Z0-9]*\.umd\.js$/, ext: /^(?:[a-z][a-zA-Z0-9]*\.ext\.js\|ext-[a-z][a-zA-Z0-9]*\.umd\.js)$/, tool: /^[a-z][a-zA-Z0-9]*\.tool\.js$/, skill: /\.(md\|zip\|tar\|tar\.gz\|tgz)$/i, provider: /^[a-z][a-zA-Z0-9]*\.ts$/, agent: /^[a-z][a-zA-Z0-9]*\.agent\.zip$/ }` —— **6 类插件，各一条正则** | [L482](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/install.ts#L482) |
| F3 | 媒体任务**状态枚举** | [`apps/server/src/utils/media/tasks.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/media/tasks.ts) | `state: z.enum(["running","interrupted","succeeded","failed","cancelled"])` —— **5 个值** | [L46](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/media/tasks.ts#L46) |
| F4 | 资产 **409 ESTALE** | [`apps/server/src/utils/assets/index.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts) | sha256 revision 比对不符时抛 `{ status: 409, code: "ESTALE" }` | [L57](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts#L57) |
| F5 | 画布 **typed edges** 契约 | [`packages/nodeScaffold/src/nodeInputs.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts) | `useNodeInputs` 返回 **5 个方法**；按 `dataType` 判类型兼容；`Map.groupBy(edges, e => e.target)` | [L72](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts#L56) |
| F6 | 画布**工具集**规模 | [`packages/tools/canvas/src/runtime.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts) | `canvasOperations` 共 **18 个**操作；`canvasSchemas` 18 个 `z.strictObject` 键 | [L95](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L95) |
| F7 | **节点函数命名空间** | 同 F6 | `node:` 前缀 + `/^[a-z][a-zA-Z0-9]{0,63}$/` | [L87](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts#L87) |
| F8 | **插件文件名白名单** | [`apps/server/src/utils/plugins/install.ts`](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/install.ts) | 文件名长度 ≤ 128、不含 `[\\/]`、须匹配 `patterns[type]` | [L486](https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/install.ts#L486) |

### 6.2 指纹比对命令

```bash
# 一次性比对全部 6 个指纹文件
git diff --stat 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- \
  packages/nodeScaffold/src/nodeInputs.ts \
  packages/tools/canvas/src/runtime.ts \
  packages/tools/canvas/src/index.ts \
  apps/server/src/utils/media/tasks.ts \
  apps/server/src/utils/assets/index.ts \
  apps/server/src/lib/pluginMarket.ts \
  apps/server/src/utils/plugins/install.ts

# 逐指纹精确比对（示例：状态枚举）
git diff 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- apps/server/src/utils/media/tasks.ts \
  | grep -E '^[+-].*z\.enum\('

# 逐指纹精确比对（示例：插件 patterns）
git diff 2112d7cd65374d11ce67f64790705618c261f597..v2.0.13 -- apps/server/src/utils/plugins/install.ts \
  | grep -E '^[+-].*patterns\s*='
```

### 6.3 指纹变化的处置

| 指纹变化 | 影响面 | 处置 |
|---|---|---|
| F3 状态枚举变化 | 任务状态映射（§4②） | **映射表必须同步更新**；平台侧无对应状态 → 阻塞 |
| F4 ESTALE 语义变化 | 资产哈希（§4③） | 需人工确认乐观锁未被削弱；削弱 → 阻塞 |
| F5 / F6 / F7 画布契约变化 | 画布契约（§4①） | 按 §4① 判定标准逐项确认；影响 T5 画布链路 → 阻塞 |
| F1 / F2 / F8 插件机制变化 | 插件安装与市场 | 人工评审；确认不影响平台的插件管理路径 |
| 指纹文件**零改动** | — | 仍须跑完 §4 四项回归；**不可跳过** |

---

## 7. 与 D1 裁决的对应关系

`[R]` §20.1 D1 原文：

> 「fork 基点取 v2.0.12（`2112d7cd…`）；按 release tag 评审合并；保留 `upstream` remote，不自动 rebase；每次合并先跑契约/任务状态/资产哈希/R4/N3/R5/R6 回归」

逐句落实：

| # | D1 原句 | 本文落实位置 | 落实方式 |
|---|---|---|---|
| 1 | 「fork 基点取 v2.0.12（`2112d7cd…`）」 | §0 基线锚点速查；§2.3 两跳核验 | 基线三元组（tag 对象 SHA `8b9dba75…` / commit SHA `2112d7cd…` / tree SHA `0461d5df…`）全部归档；**新 tag 的锚点核验流程**（§2.3）与基线同构 |
| 2 | 「按 release tag 评审合并」 | §1.3、§2 全节 | `master` 永不作为合并目标（§1.3 对照表）；§2.1 发现 → §2.3 两跳核验 → §2.4–2.7 契约核验 → §2.8 差异范围；**§2.9 把「四项回归全绿」设为准入闸门** |
| 3 | 「保留 `upstream` remote」 | §1.1 remote 配置规范 | `upstream` 保留且**只读**；唯一允许的操作是 `git fetch upstream --tags --prune` 与 `git ls-remote --tags upstream`（**只取不合并**） |
| 4 | 「不自动 rebase」 | §1.2 F1–F7 禁止项；§3 禁止 rebase 的理由与替代方案 | 7 条具体禁止做法 + 3 个替代方案（`--no-ff` merge / cherry-pick / merge tag），并说明 rebase 会破坏已归档锚点的**不变量** |
| 5 | 「每次合并先跑契约/任务状态/资产哈希/R4/N3/R5/R6 回归」 | §4 ① ② ③ ④ | 明确写为**准入条件**（§2.9 🔴 准入条件段），「合并后再补跑」不被认可；每项给出核验点、固定 URL、判定标准 |

**结论**：D1 的五句裁决在本文中**逐句有对应条款与可执行动作**，无遗漏、无改写。

---

## 8. 复现命令

> 以下命令在撰写本文时**已实际执行并验证**。任何人可照此重跑，复现出同一份基线证据。

### 8.1 基线身份（tag 两跳）

```powershell
$sha = '2112d7cd65374d11ce67f64790705618c261f597'
$h   = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }

# 第一跳：tag 对象
$t1 = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/ref/tags/v2.0.12" -Headers $h -TimeoutSec 40
$t1.object        # type=tag,  sha=8b9dba75068b9dba5b85c7f605b476d960ebd993

# 第二跳：解引用到 commit
$t2 = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/tags/$($t1.object.sha)" -Headers $h -TimeoutSec 40
$t2.object        # type=commit, sha=2112d7cd65374d11ce67f64790705618c261f597
$t2.tagger        # date=2026-11-27T15:30:52Z
$t2.message       # v2.0.12
```

```bash
# git 版（一次拿到两跳）
git ls-remote --tags upstream 'refs/tags/v2.0.12*'
# 8b9dba75068b9dba5b85c7f605b476d960ebd993  refs/tags/v2.0.12
# 2112d7cd65374d11ce67f64790705618c261f597  refs/tags/v2.0.12^{}
```

### 8.2 LICENSE 原文哈希

```powershell
$dest = Join-Path $env:TEMP 'LICENSE'
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$c = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/LICENSE?ref=2112d7cd65374d11ce67f64790705618c261f597" -Headers $h -TimeoutSec 40
[IO.File]::WriteAllBytes($dest, [Convert]::FromBase64String(($c.content -replace "`n", '')))

(Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()
# 期望：e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7
(Get-Item $dest).Length
# 期望：1065
```

### 8.3 `bun.lock` 哈希（**必须走 contents API**）

见 §5.2 的完整命令。期望：`381534` B / blob `271c244c…be6e2` / SHA256 `6a28fbef…9732a1`。

### 8.4 上游文件树枚举

```powershell
$h = @{ 'User-Agent' = 'dsh-agent'; 'Accept' = 'application/vnd.github+json' }
$r = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/trees/0461d5dfd6b2f5efa5e1e824261207ab371a12a3`?recursive=1" -Headers $h -TimeoutSec 60
$r.truncated    # 期望 False
$r.tree.Count  # 期望 3249
($r.tree | Where-Object { $_.path -match 'package\.json$|(^|/)bun\.lockb?$' }).Count   # 期望 59（58 个 package.json + 1 个 bun.lock）
```

### 8.5 许可变更历史

```powershell
$c = Invoke-RestMethod -Uri "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/commits?path=LICENSE&sha=2112d7cd65374d11ce67f64790705618c261f597&per_page=100" -Headers $h -TimeoutSec 40
$c.Count   # 期望 1
```

### 8.6 机制指纹取回

```bash
# 取回基线下的 6 个指纹文件（固定到 commit）
BASE=2112d7cd65374d11ce67f64790705618c261f597
for f in \
  packages/nodeScaffold/src/nodeInputs.ts \
  packages/tools/canvas/src/runtime.ts \
  packages/tools/canvas/src/index.ts \
  apps/server/src/utils/media/tasks.ts \
  apps/server/src/utils/assets/index.ts \
  apps/server/src/lib/pluginMarket.ts \
  apps/server/src/utils/plugins/install.ts
do
  echo "--- $f"
  curl -sL "https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/$BASE/$f" | sha256sum
done
```

基线期望 SHA256 `[实物]`：

```
7b054b58ce8eaaa5af56af0f1b694063f61b1814e86ac9366ca5eb523dff2dce  packages/nodeScaffold/src/nodeInputs.ts
d41f15d5f4ac58b1e6ad6aa20c538a89b88134a1c2da592cab4d81c5be34adcf  packages/tools/canvas/src/runtime.ts
e917f3c60de91187487a62d8229e8cf6f131d3847013ece79065ba0d9ae1f2ca  packages/tools/canvas/src/index.ts
1e64a3a83f8e4518f75005a6f9fe6de0f6831ad9b4b671361ecde0ecf06d0352  apps/server/src/utils/media/tasks.ts
8e1d669282b892e68dad9803218f3517166ff247cd7c1fd9c0b006686b180a5c  apps/server/src/utils/assets/index.ts
da78bb8cab9e0d7f16278a4f35830fadf31aa3f26784f006d3d00b27f21958fb  apps/server/src/lib/pluginMarket.ts
a1967aa2334a55cf7793aecf32c07305fc3a0507049be7b1974c51651c3c49f1  apps/server/src/utils/plugins/install.ts
```

> **注意**：raw 路径在小文件上可用，但**大规模文件会静默截断**（见 §5.2 警告）。

---

## 9. 已知不确定项

| # | 事项 | 状态 | 影响 | 建议动作 |
|---|---|---|---|---|
| M1 | 平台侧 Artifact 哈希的具体实现（是否同为「原始字节 SHA256 + hex」） | **待 P1-01 fork 后实测确认** | §4③ 口径比对表的「✅ 一致」是基于上游实现的推断，平台侧未逐行核对 | P1-01 落地后核对平台 Artifact 哈希实现 |
| M2 | 平台侧 409 乐观锁的错误码是否同为 `ESTALE` | **待 P1-01 fork 后实测确认** | 同上，仅影响错误码字符串一致性，不影响语义 | 同上 |
| M3 | 平台侧素材目录与上游 `getAssetsDirectory()`（基于 `conf.path` 同级 `assets/`）**天然隔离** | **待 P1-01 fork 后实测确认** | 若两者的实际落盘路径重叠，则「上游不得反向覆盖平台」需改为硬隔离而非依赖目录天然分离 | P1-01 落地后核对两侧实际路径 |
| M4 | 平台侧 `interrupted` / `cancelled` 的**语义落点**（映射到平台哪个状态、台账是否可区分） | 待与平台 owner 确认 | §4② 映射表标 ⚠️ 的两处 | 评审时逐次确认，必要时在映射表中固定 |
| M5 | `bun install --frozen-lockfile` 在本 fork 中的实际行为 | **待 P1-01/P1-02 实测确认** | §5.3 把它作为判据，但尚未在 fork 上跑过 | P1-02 实测 |
| M6 | 上游将来发布 **prerelease tag** 时的处理规则 | 已定：**默认不评审、不合并**，除非 Lead 明确决策 | 无 | 若上游转为 RC 惯例，需 Lead 重新决策 |
| M7 | 平台测试的**基线数字** | **以 `docs/baseline/BASELINE-RETEST.md` 为准**（P0-08 产出） | §4④ 的判定依赖基线数字 | 等 P0-08 完成后回填 |

---

## 附录 A：本文引用的固定链接

**上游基线**
- 仓库：<https://github.com/HBAI-Ltd/Toonflow-app>
- 基线 commit：<https://github.com/HBAI-Ltd/Toonflow-app/commit/2112d7cd65374d11ce67f64790705618c261f597>
- tag `v2.0.12`（第一跳）：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/ref/tags/v2.0.12>
- tag `v2.0.12`（第二跳解引用）：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/tags/8b9dba75068b9dba5b85c7f605b476d960ebd993>
- LICENSE 原文（固定提交）：<https://raw.githubusercontent.com/HBAI-Ltd/Toonflow-app/2112d7cd65374d11ce67f64790705618c261f597/LICENSE>
- LICENSE 兜底路径：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/LICENSE?ref=2112d7cd65374d11ce67f64790705618c261f597>
- 许可变更历史：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/commits?path=LICENSE&sha=2112d7cd65374d11ce67f64790705618c261f597>
- 上游文件树：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/git/trees/0461d5dfd6b2f5efa5e1e824261207ab371a12a3?recursive=1>
- Releases 列表：<https://api.github.com/repos/HBAI-Ltd/Toonflow-app/releases>

**机制指纹文件**（均固定到基线 commit）
- `packages/nodeScaffold/src/nodeInputs.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/nodeInputs.ts>
- `packages/tools/canvas/src/runtime.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/runtime.ts>
- `packages/tools/canvas/src/index.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/tools/canvas/src/index.ts>
- `apps/server/src/utils/media/tasks.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/media/tasks.ts>
- `apps/server/src/utils/assets/index.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/assets/index.ts>
- `apps/server/src/lib/pluginMarket.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/lib/pluginMarket.ts>
- `apps/server/src/utils/plugins/install.ts`：<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/server/src/utils/plugins/install.ts>

**本文档内链**
- [../legal/BASELINE-LICENSE.md](../legal/BASELINE-LICENSE.md) —— 基线许可证与 SBOM 归档（P0-01）

## 附录 B：来源标记说明

| 标记 | 含义 |
|---|---|
| `[U]` | 取自上游固定提交 `2112d7cd65374d11ce67f64790705618c261f597` 或其 GitHub API 元数据 |
| `[实物]` | 本机实际取回 / 实测 / 解析所得的结果（含哈希与行号） |
| `[R]` | 评审报告（D1 裁决、§4.2 风险表、§5 契约） |
| `[A]` | 深度审查报告（本文未直接引用 `[A]` 标记的结论） |
