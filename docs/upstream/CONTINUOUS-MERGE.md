# 上游持续合并 Runbook（P7-04）

> **用途**：把「定期评审并合并上游 `HBAI-Ltd/Toonflow-app`」从一次性动作变成**可重复执行的流程**。
> **基线锚点**：见 [MERGE-CHECKLIST.md](./MERGE-CHECKLIST.md) §0（`v2.0.12` → commit `2112d7cd65374d11ce67f64790705618c261f597`）。
> **本次收口**：2026-12-29 在分支 `feature/p8-batch1-p606-p704` 上提交 P8 批次一与 P6-06 的全部既有改动，固化干净基线。
> **纪律**：本 Runbook 与 [MERGE-CHECKLIST.md](./MERGE-CHECKLIST.md) 配套 —— 本文件管**流程与次序**，Checklist 管**逐条评审项**。

---

## 0. 角色与节奏

| 项 | 内容 |
|---|---|
| **评审节奏** | **按上游 release tag 触发**，不按固定日历。收到上游新 tag 公告后启动一次完整评审与合并 |
| **执行人** | Toonflow 基线 owner（fork 维护者） |
| **复核人** | 平台侧 owner（画布契约 / 任务状态映射 / 资产哈希口径把关） |
| **发起方式** | 在本文件「合并记录」表登记一行 → 按 §2 顺序执行 → 勾选 §3 回归清单 → 登记 §5 记录 |
| **不做** | 不做每日/每周自动合并；**禁止** `git pull upstream master` 一类自动同步（见 §2.2 F1–F3） |

---

## 1. 合并前基线检查（硬前置）

> 任一条不满足即**停止合并**，先修基线。

| # | 检查项 | 判定方式 | 不满足时 |
|---|---|---|---|
| 1 | **工作树干净** | `git status --short` 输出为空 | 先把既有改动归属到分支提交（见 §1.1），**不得**在脏工作树上合并 |
| 2 | **当前分支正确** | `git branch --show-current` 为本次合并分支 | 切到 `master` 或专用合并分支 |
| 3 | **remote 方向正确** | `git remote -v` 中 `upstream` 为 `https://github.com/HBAI-Ltd/Toonflow-app` 且 **push URL 为 `DISABLED_READ_ONLY_UPSTREAM`** | 恢复只读 push 保护（见 §2.2） |
| 4 | **基线可回退** | `git rev-parse HEAD` 已记录，且该 commit 在本地存在 | 先打基线备份（见 §2.1） |
| 5 | **运行数据不入库** | `git ls-files apps/data` 输出为空 | 该目录含 CLI 登录态，须已在 `.gitignore` 内 |
| 6 | **依赖可装** | `bun install --frozen-lockfile` 成功（仓库要求 `bun@1.4.5`） | 先修依赖环境，不得在依赖不全时合并 |

### 1.1 脏工作树收口（本项目 P7-04 的既定做法）

本项目 fork 的既有业务改动**长期**分布在多个批次（画布契约、九阶段、Timeline、审片台、总导演、WorkBuddy 等），
合并上游前必须先把这些改动**归属到分支提交**，避免与上游改动混成一团：

```bash
# 1) 建专用分支承载本项目改动（不直接在 master 上堆提交）
git checkout -b feature/<批次>-<主题>

# 2) 确认运行数据与密钥文件不入库
git check-ignore -v apps/data        # 必须命中 .gitignore 规则
git ls-files | grep -Ei '\.(key|pem|p12|pfx)$'   # 必须为空

# 3) 暂存并复核暂存清单
git add -A
git diff --cached --name-only         # 逐条核对：不得含运行数据、密钥、构建产物

# 4) 提交（粒度 = 一个批次一个提交，提交信息写明批次号与交付物）
git commit -m "chore(fork): 收口 <批次号>（<交付物摘要>）"
```

> **不得**使用 `git add -A` 后不核对就提交；**不得**使用 `git commit -a`（会漏掉新增文件，掩盖真实改动面）。

---

## 2. 合并执行顺序

### 2.1 备份与锚点

```bash
# 记录合并前基线（写进合并记录表，出问题可精确回退）
git rev-parse HEAD > /tmp/merge-base.txt

# 合并前基线备份：仓库根 .film-backups/ 或等价目录（不要放进仓库）
# ACT: 备份只新增文件，不覆盖、不删除任何既有产物。
```

### 2.2 只读上游与禁止项

```bash
git fetch upstream --tags          # 只 fetch，不 push、不 merge
git fetch origin --tags
```

| # | 禁止做法 | 为什么禁止 |
|---|---|---|
| F1 | `git pull upstream master` | 绕过 tag 评审，把漂动的 master 直接拉进当前分支 |
| F2 | `git remote update` 后紧跟 `git merge upstream/master` | remote-tracking 引用会被静默改变 |
| F3 | 配置 `branch.<name>.merge = refs/heads/master` + `remote = upstream` | `git pull`（无参数）即变成自动合并上游 master |
| F4 | 关闭 upstream 的只读 push 保护 | 一旦可写，误推会污染上游仓库 |

> 本项目 `upstream` 的 push URL 已固定为 `DISABLED_READ_ONLY_UPSTREAM`（read-only），**任何合并流程都不得改回可写**。

### 2.3 合并与冲突消解

```bash
git checkout -b merge/upstream-<tag>
git merge --no-ff upstream/<tag>     # 保留合并记录，便于回溯
```

冲突消解时按 §4 的**定制保护清单**优先保留本项目定制；无法机械判定的冲突**停手并升级**给平台侧 owner，
不在无人复核的情况下自行取舍。

---

## 3. 回归清单（每次合并必须复跑并留证）

> 与 [MERGE-CHECKLIST.md](./MERGE-CHECKLIST.md) §5 的评审项配套。**任一项失败即不得合并**。

| # | 回归项 | 判定方式 | 证据归档 |
|---|---|---|---|
| R1 | **画布契约** | 画布保存/加载/连接/编排契约用例全过（平台侧 pytest） | `output/verification/<日期>_merge_<tag>/canvas.txt` |
| R2 | **任务状态映射** | 九阶段状态机映射用例全过（平台侧 pytest） | 同上 `stages.txt` |
| R3 | **资产哈希** | 资产登记/确认/版本用例全过，哈希口径未变 | 同上 `assets.txt` |
| R4 | **R4 缺口** | 主计划 R4 项对应的已知限制未因合并而回退 | 同上 `r4.txt` |
| R5 | **R5 缺口** | 同上 | 同上 `r5.txt` |
| R6 | **R6 缺口** | 同上 | 同上 `r6.txt` |
| R7 | **类型检查与构建** | `bun run typecheck`（server / web / 各 multiTenant 包）仅允许既有 `.hutch/devkit` 基线错误 | 同上 `typecheck.txt` |
| R8 | **路由生成** | `bun run routes` 成功，`router.ts` 变更与新增路由一致 | 同上 `routes.txt` |
| R9 | **关闭态硬闸（P6-06）** | `output/verification/p606_<日期>/` 复跑仍全过 | 同上 `p606.txt` |
| R10 | **fork 无测试文件** | `git diff --name-only <base>..HEAD` 中无 `.test.ts` / `check*.ts` / 自检脚本 | 同上 `noTestFiles.txt` |

> **命令口径**：本机 `bun` 需为 **1.4.5**（仓库 `packageManager` 声明）；旧版 bun 会在 `fast-glob` / `intl-messageformat` 处假失败。

---

## 4. 定制保护清单（冲突时优先保留）

| # | 定制区域 | 说明 |
|---|---|---|
| C1 | `apps/server/src/agent/tools/manifest.ts` | 工具权限清单层，合并上游工具时**必须**同步补登 manifest，否则缺注解的工具按写操作 + 人工审批从严处理 |
| C2 | `apps/server/src/utils/filmBridge/`、`apps/server/src/agent/bridge/filmBridge.ts` | 平台侧（Django）桥接与调用封装 |
| C3 | `packages/nodeShared/` | 跨插件共享组件与业务逻辑 |
| C4 | `packages/tools/`（自有增强） | 工具包自有增强与 manifest 补登 |
| C5 | `packages/multiTenant/` | 多租户领域包（`db`/`auth`/`adminWeb`/`userWeb`/`sourceMapping`/`models`/`billing`/`gateway`） |
| C6 | `apps/server/src/routes/agent/dsh/`、`apps/server/src/agent/dsh/` | 自由模式与 DSH 桥接 |
| C7 | `docs/`（本项目文档） | 与上游文档目录冲突时保留本项目版本 |
| C8 | `config/providers/registry.json` | 统一 Provider/CLI 注册表（P5-05 唯一事实源） |
| C9 | `packages/multiTenant/*/models/secret.ts` | 关闭态不得落密钥文件的约束（P6-06） |

> **判据**：上游与本项目定制**同名文件**冲突时，先看该文件是否在上表；不在上表的按「保留本项目语义 + 吸收上游修复」处理，
> 并在合并记录中逐条登记。

---

## 5. 合并记录表

| 日期 | 上游 tag / commit | 本地基线 | 合并分支 | 冲突消解 | 回归结论 | 复核人 |
|---|---|---|---|---|---|---|
| 2026-12-15 | `upstream/develop`（PR #441 / #431） | `f65b6f47` | `master` | 见 `docs/upstream/P6-05_合并差异登记.md` | P6-05 契约/资产哈希/生产链回归 7/7 通过 | 平台侧 owner |
| 2026-12-29 | 未合并上游（收口本项目改动） | `2d9ab4bf` | `feature/p8-batch1-p606-p704` | 无（单方提交） | P8 批次一 + P6-06 验证通过（见各任务验证报告） | 待负责人复核 |

---

## 6. 回退

```bash
# 合并未推送：直接回到基线
git reset --hard <合并前基线 commit>

# 合并已推送：revert 合并提交（保留历史，不改写他人已拉取的历史）
git revert -m 1 <merge commit>
```

> 回退**只回退本项目分支**；任何情况下都**不得**对上游仓库执行写入或删除操作。
