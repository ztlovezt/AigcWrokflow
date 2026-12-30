# 四仓提交规范（AI 自媒体赛道）

> **读者**：执行 V3.5/V3.6 迭代任务的 Agent / 开发者。
> **前置阅读**：`output/reports/2026-12-30_洋子V3.5V3.6_迭代方案_v3_四仓落点修订版.md`（落点前缀约定）。
> **规范效力**：本规范是**强制**的。冲突时以本规范为准；本规范未覆盖处，以 v2 迭代方案 §6.1 开发规范为准。

---

## 0. 五分钟速览

```bash
# 进入某仓（工作区根 C:\AI\Ai_Agent\AI自媒体赛道）
cd toonflow            # tf: Toonflow-app
cd platform            # pf: AigcPlatform
cd .tools/contract_stage  # ct: AigcContract
cd .tools/gov_stage      # gv: AigcGovernance

# 标准提交流程（以任意仓为例）
git status --porcelain -uall          # 1. 确认工作树干净，只看自己该改的
git switch -c feature/p8-<批次号>-<简述>   # 2. 从默认分支切特性分支
# …改代码…
git add -- <明确的路径>                 # 3. 只 add 自己的文件，绝不 git add .
git diff --cached --stat               # 4. 复核暂存内容
# 5. 过门禁（见 §5）
git commit -F <提交信息文件>            # 6. 用文件传提交信息（见 §4.2）
git push <remote> <分支>                # 7. 推送
git ls-remote --heads <remote>          # 8. **必须**独立复核，不看 exit code
```

---

## 1. 五仓速查表

| 前缀 | 仓库 | 可见性 | 本地路径 | 默认分支 | GitHub remote 名 | 内容 |
|---|---|---|---|---|---|---|
| `tf:` | `ztlovezt/Toonflow-app` | private | `toonflow/` | `master` | `github` | Toonflow fork 主体（apps/、packages/、config/providers/）+ 149 提交历史 |
| `pf:` | `ztlovezt/AigcPlatform` | private | `platform/` | `master` | `github` | Django/DRF 后端 + film_bridge + 平台前端（393 文件） |
| `ct:` | `ztlovezt/AigcContract` | private | 工作区根 `config/`、`scripts/` | `main` | `origin` | 共享契约 + 阶段脚本库（383 文件） |
| `gv:` | `ztlovezt/AigcGovernance` | private | 工作区根 `docs/`、`output/` | `main` | `origin` | 治理文档 + 交付报告 + 验收证据（632 文件） |
| — | `ztlovezt/AigcWrokflow` | **public** | `.tools/push_stage/` | `main` | `origin` | 对外公开镜像（门面） |

### `toonflow/` 仓的三个 remote（**不要搞混**）

| remote | URL | 用途 |
|---|---|---|
| `github` | `https://github.com/ztlovezt/Toonflow-app.git` | ✅ **推送目标**（你的私有 fork） |
| `origin` | `C:\AI\Ai_Agent\AI自媒体赛道\.git\forks\toonflow.git` | 本地裸库，只读保护 |
| `upstream` | `https://github.com/HBAI-Ltd/Toonflow-app` | 上游只读；**push URL = `DISABLED_READ_ONLY_UPSTREAM`** |

> **推 `tf:` 一律用 `git push github <分支>`**，不要用 `origin`（那是本地裸库）。

---

## 2. 落点前缀约定（v3 新增，必须遵守）

每张任务卡的落点列用四前缀书写，路径**相对该前缀的仓根**：

| 前缀 | 路径写法 | 实际位置 |
|---|---|---|
| `tf:` | `tf:apps/server/src/routes/agent/session/createSession.ts` | `toonflow/apps/server/...` |
| `pf:` | `pf:core/film_bridge/paid_gate.py` | `platform/core/film_bridge/...` |
| `ct:` | `ct:config/film/stages/S01.json` | 工作区根 `config/...` |
| `gv:` | `gv:docs/legal/SBOM.csv` | 工作区根 `docs/...` |

### 三个同名 `config/`（最容易错的地方）

| 写法 | 指向 | 仓 |
|---|---|---|
| `ct:config/...` | 工作区根 config/ —— 共享契约（单一事实源） | AigcContract |
| `tf:config/...` | `toonflow/config/` —— 仅 `providers/registry.json` | Toonflow-app |
| `pf:config/...` | `platform/config/` —— Django settings/urls/asgi + film/palettes | AigcPlatform |

### 命名规范（v2 §6.1，不因分仓改变）

| 范围 | 规范 | 反例 |
|---|---|---|
| `tf:` 自有代码 | **小驼峰** lowerCamelCase；不用全大写常量 | `prompt_refine_dialog.py`、`REQUEST_TIMEOUT` |
| `pf:` Python | **蛇形** | `paid_gate.py` ✅ |
| `tf:` Vue 组件 | `<template>` → `<script>` → `<style>`；props 用小驼峰，不用 kebab-case、不用 PascalCase | `<PromptRefineDialog />` ❌ |
| `tf:` 路由 | 一个接口一个文件（`src/routes/<业务>/<动作>.ts`）；改完跑 `bun run routes` | 手改 `src/router.ts` ❌ |

### 测试边界（v2 §6.1 第 1 条，硬约束）

- **`tf:` 内严禁新增测试模块** —— 禁 `.test.ts`、`.spec.ts`、`scripts/check.ts`、测试 fixture、
  测试专用导出、package.json `test` 脚本 / 测试依赖 / CI 自动测试入口；
  也不允许把自检断言嵌进业务源码或注释里。
- fork 侧验证方式 = `typecheck` + `bun run build` + 一次性手动 HTTP/浏览器验证
  （**临时脚本跑完即删，不留在仓库**）。
- **`pf:` 侧不受此约束** —— 沿用既有 pytest 体系，测试放 `pf:core/film_bridge/tests/`。
- 永久测试用例只提需求清单交软测实现。

---

## 3. 分支策略

| 规则 | 说明 |
|---|---|
| 起点 | 从该仓**默认分支**切（`tf:`/`pf:` → `master`；`ct:`/`gv:` → `main`） |
| 命名 | `feature/p8-<批次号>-<简述>`，例：`feature/p8-batch1-p606-p704` |
| 跨仓 | 同一批次在多仓用**同名分支**（便于 PR 互引） |
| 一卡一分支 | 一个任务卡一张分支，不夹带其他任务 |
| 合并 | 走 PR 合并到默认分支；`tf:` 的 `master` 与 `feature/…` 分支并存 |
| 推送目标 | `tf:` → `github`；其余 → `origin` |

---

## 4. 提交信息规范

### 4.1 格式

```
<type>(<scope>): <祈使句摘要>

<正文：为什么这么做、边界在哪、影响什么>

P8: <子任务 ID>
契约: ct@<commit-sha>        （仅当本批依赖或变更了共享契约）
依赖: <另一仓的 PR 链接>      （仅当跨仓）
```

- **摘要用祈使句**（"修复 X" 而非"已修复 X"），中文 ≤ 50 字。
- **正文说明「为什么」与「边界」**，不是罗列文件。
- **trailer 必填 `P8:`** —— 子任务 ID 让验收证据能反查提交。

### 4.2 用文件传提交信息（Windows 必读）

```bash
# PowerShell 的 -m 参数在多行与中文上会出问题，一律用 -F
printf '...' > /tmp/msg.txt      # 或用 Node 写 UTF-8（无 BOM）
git commit -F /tmp/msg.txt
```

> ⚠️ **BOM 陷阱**：PowerShell 的 `Set-Content -Encoding UTF8` 会写入 UTF-8 BOM。
> BOM 落在 `.gitignore` 首行会让首条规则失效（实测过）。
> **写任何文本文件一律用 Node 的 `writeFileSync(path, text, "utf-8")`（无 BOM）**。

### 4.3 type 取值（沿用仓内既有习惯）

`feat` `fix` `docs` `test` `refactor` `chore` `build` `ci` `perf` `merge`

scope 用仓标识：`tf` / `pf` / `ct` / `gv`，或更细的域（`tf:agent`、`pf:film-bridge`）。
> 仓内既有用法：`chore(fork):` `chore(platform):` `feat(contract):` `docs(governance):` `test(governance):`

### 4.4 四条禁止

| 禁止 | 原因 |
|---|---|
| ❌ `git add .` / `git add -A` | 会把运行态、备份、构建产物一并纳入 |
| ❌ 提交信息写「功能已验证通过」 | `typecheck` / `build` 通过**只能**说类型检查/编译通过 |
| ❌ 一次提交混多个任务卡 | 验收无法逐卡对账，回滚粒度失控 |
| ❌ 在 `tf:` 仓内新增测试文件 | v2 §6.1 硬约束 |

---

## 5. 提交前三道门禁（缺一不可）

### A. 凭据扫描（命中数必须为 0）

```bash
git grep -I -l -E \
  -e 'gho_[A-Za-z0-9]{36}' -e 'ghp_[A-Za-z0-9]{36}' \
  -e 'github_pat_[A-Za-z0-9_]{20,}' -e 'AIza[A-Za-z0-9_-]{30,}' \
  -e 'AKIA[0-9A-Z]{16}' -e 'BEGIN [A-Z ]*PRIVATE KEY' \
  -e 'sk-[A-Za-z0-9]{32,}' HEAD
```

已知误报：`tf:` 侧 `sk-canaryT5Abcdef123456`（测试 canary 假值，长度 <32）不计。

> 🔴 **历史泄露只有一个解**：`git rm` 只改当前树，历史 blob 仍可按 commit SHA 下载。
> 若凭据进过历史 → **必须 orphan 重建或 filter-repo**。
> 重建流程见《四仓提交规范》附录 B。

### B. 文件性质审计

| 类别 | 模式 | 处置 |
|---|---|---|
| 备份 | `*.bak` `*.bak_*` `.bak_<日期>` `*.bak_p206_*` | 不入库 |
| 数据库 | `*.sqlite3` `*.db` `*.sqlite3-*` | 不入库 |
| 临时/退役 | `*.timestamp-*` `*.retired` | 不入库 |
| 运行日志 | `*.log` | 不入库 |
| 抓包/登录态 | `*netlog*.json` `**/.cookies/` | 不入库 |
| 依赖缓存 | `node_modules/` `__pycache__/` `.venv/` `*.pyc` | 不入库 |
| 构建产物备份 | 目录名含 `bak` | 不入库（`gv:` 用 `**/*bak*/` 通用规则） |

> **写规则要用通用模式，不要枚举变体**。实测教训：`*.bak` 漏 `.bak_<日期>`；
> `web_assets_backup` 漏 `web_assets_bak` 与 `web_assets_premerge_bak`。

### C. 体积与残留

```bash
git diff --cached --stat              # 复核暂存内容
git status --porcelain -uall          # 提交后必须为空
git count-objects -vH                 # size-pack 不应异常膨胀
```

- 单文件 > 5 MB → 不入库（除非有明确验收价值且已登记）
- `tf:` 仓特别检查：`apps/data/`、`data/`（除放行目录）、`build/`、`dist/` 是否被误纳

---

## 6. 跨仓协同（29 张任务卡中 13 张跨仓）

跨仓改动**无法原子提交**。两侧接口必须对同一份契约达成一致。

### 三件套

1. **同一批次号贯穿两仓** —— 分支同名 `feature/p8-<批次号>-<简述>`，PR 描述互相引用。
2. **契约版本锚定** —— 涉及 `ct:` 契约或跨仓接口的任务，PR 描述必须写 `契约: ct@<commit-sha>`。
3. **合并顺序** —— 先合 `ct:`（若涉及）→ 再合一端 → 另一端在 CI 通过后合。

### 典型跨仓任务与两侧落点

| 任务 | `tf:` 侧 | `pf:` 侧 |
|---|---|---|
| P8-01b | `src/agent/dsh/{sessions.ts,turnInput.ts}`、`src/routes/agent/session/*.ts` | `core/urls.py`、`core/film_bridge/agent_session_api.py` |
| P8-01c | `src/agent/dsh/planAndBranchBridge.ts` | `core/film_bridge/{director_master.py,director_actions.py,director_master_api.py}` |
| P8-02a/b | `apps/web/src/components/resourceBundlePanel/index.vue` | `core/film_bridge/{resource_bundle.py,resource_bundle_api.py}`、`core/urls.py` |
| P8-05a | `config/providers/registry.json` | `core/service_registry.py`、`core/film_bridge/provider_registry_api.py` |
| P8-05c | `apps/server/src/utils/media/telaLocal.ts` | `core/film_bridge/{tela_provider.py,tela_manager.py}` |
| P8-06 | 前端 `voiceDrawer.vue` | `core/film_bridge/{voice_catalog.py,voice_service.py,voice_api.py}` |
| P8-07-pal | `packages/nodeShared/src/components/directorStyleDialog.vue` | `core/film_bridge/{director_palettes.py,director_palettes_api.py}` |
| P8-07-skills | `data/skills/yoko-authorized/`、`src/agent/skills/` | `core/film_bridge/{skill_catalog.py,skills_api.py}` |
| P8-07-timeline | `apps/web/src/features/originalWorkbench/timeline/` | `core/film_bridge/{canvas_assemble.py,smart_music.py,…}` |

### 明确不做

- ❌ **不用 submodule 强耦合** —— `ct:` 保持独立仓，消费方用 CI 拉取 + 校验。
- ❌ **不手工复制契约文件到其他仓** —— 契约只存在于 `ct:`。

---

## 7. 已知故障与排查（都是实测踩过的）

| 症状 | 根因 | 解法 |
|---|---|---|
| `git rm` 删了文件，泄露仍在 | `git rm` 只改当前树，历史 blob 仍可按 SHA 下载 | **orphan 重建或 filter-repo**（附录 B） |
| `push` 报 `Recv failure: Connection was reset` | hosts 把 github.com 钉在失效边缘 IP | 换可用 IP + `git config --global http.curloptResolve` |
| `push` 报 `schannel: failed to receive handshake` | 本机出网 HTTPS 中断（不只 GitHub） | 检查 `curl https://example.com`；间歇性恢复，重试即可 |
| `Filename too long` | Windows 260 字符路径上限 + 中文文件名被 Git 八进制转义 | `git config core.longpaths true` |
| `.gitignore` 首行规则失效 | PowerShell `Set-Content -Encoding UTF8` 写入 BOM | 用 Node `writeFileSync(..., "utf-8")` 重写 |
| 放行链写不生效 | Git 不允许在被排除的**目录**内重新包含文件 | 把 `/data/` 改成 `/data/*` + 逐级 `!` 放行 |
| `git status` 永远不干净 | 工作目录里有被 gitignore 排除的文件 | 删掉磁盘上的残留，或把规则写对 |
| 推送显示成功但远端没变 | 网络间歇中断 + 只看 exit code | **必须** `git ls-remote --heads <remote>` 独立复核 |
| `gh auth status` 报未登录 | 用户级 `GITHUB_TOKEN` 抢占 `hosts.yml` 的 `gho_` 令牌 | 清除用户级 `GITHUB_TOKEN`（`gh` 凭据优先级：env > hosts.yml） |

---

## 附录 A · 命令速查

```bash
# 状态
git status --porcelain -uall
git log --oneline -10
git diff --stat

# 分支
git switch -c feature/p8-<批次号>-<简述>
git switch master && git branch -d feature/xxx

# 暂存（只 add 明确路径）
git add -- apps/server/src/routes/agent/session/createSession.ts
git add -- docs/legal docs/reference
git diff --cached --name-only
git diff --cached --stat

# 提交
git commit -F msg.txt
git commit --amend -F msg.txt        # 尚未推送时可改
git reset --soft HEAD~1               # 撤销上一次提交但保留改动

# 推送与复核
git push github feature/p8-xxx
git ls-remote --heads github          # ★ 必须独立复核

# 凭据扫描
git grep -I -l -E -e 'gho_[A-Za-z0-9]{36}' -e 'ghp_[A-Za-z0-9]{36}' \
  -e 'github_pat_[A-Za-z0-9_]{20,}' -e 'AIza[A-Za-z0-9_-]{30,}' \
  -e 'AKIA[0-9A-Z]{16}' -e 'BEGIN [A-Z ]*PRIVATE KEY' -e 'sk-[A-Za-z0-9]{32,}' HEAD

# 忽略规则验证（用真实文件，别只看规则文本）
git check-ignore -v <path>            # 退出码 0 = 被忽略

# 体量
git count-objects -vH
```

## 附录 B · 历史泄露的清除（orphan 重建）

```bash
git switch --orphan release/clean     # 丢弃历史，保留工作树
git rm -rf --cached .                 # 清索引
git add -- <明确的保留集>              # 逐路径 add，不要用 .
git commit -F msg.txt
git branch -M release/clean main
git push origin main:main --force     # 覆盖旧历史
git ls-remote --heads origin          # 复核
```

保留集按 §2 前缀从对应仓取；`gv:` 侧排除 `**/*bak*/`、`*.log`、`*netlog*.json`、`__pycache__/`。

---

*本规范随 V3.5/V3.6 迭代同步维护。发现规范与实际不符，以**实测**为准并修正本文件。*
