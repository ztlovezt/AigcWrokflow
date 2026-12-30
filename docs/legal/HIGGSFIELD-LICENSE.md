# P0-03 Higgs Field 许可证据与引用边界（D14）

> **裁决日期**：2026-12-03
> **owner**：安全/权利 owner（asset-rights）
> **对应执行计划**：P0-03（Higgs Field 许可证据或回落决定），裁决项 **D14**
> **证据文件**：本文件即 `docs/legal/HIGGSFIELD-LICENSE.md`，为 D14 硬前提的**归档证据本体**

---

## 0. 一句话结论

> ## ✅ 许可证据**成立** —— 可直接引用
>
> 官方上游已定位：**`higgsfield-ai/skills`**（GitHub 官方组织 `higgsfield-ai`），
> 许可 **MIT**，LICENSE 原文已逐字归档并附 SHA256。
> **D14 闸门通过**，无需回落自撰。
>
> **但引用边界严格限定在**：该 MIT 覆盖的**版权**范围内、**固定 commit**、
> 且**不含其商标资产**（logo/icon 仍为 `do-not-distribute`）。

---

## 1. 结论速览

| 项目 | 内容 |
| --- | --- |
| D14 裁定 | **成立**（许可证据取得，可直接引用） |
| 官方上游仓库 | [https://github.com/higgsfield-ai/skills](https://github.com/higgsfield-ai/skills) |
| 组织归属 | GitHub Organization `higgsfield-ai`（id `146205480`）—— 官方 |
| 许可 | **MIT License**, Copyright (c) 2026 Higgsfield AI |
| 版本 | `VERSION` = **0.14.0**；固定 commit = `27000402070db19d958789d05b3b52b6f4718d7c` |
| LICENSE 原文 | 已逐字归档（§4） |
| LICENSE SHA256 | `9da656d6226936542be59478dbf775057dfdeade2629d35e0832108c2b7aecc0` |
| 引用边界 | 见 §5 |
| 复现命令 | 见 §8 |

---

## 2. 证据来源表

| 标记 | 来源 | 说明 | 本文件中的用法 |
| --- | --- | --- | --- |
| `[U]` | 上游公开来源（GitHub API / 原始文件） | 仓库元数据、commit SHA、LICENSE 原文 | 许可证据本体 |
| `[M]` | 手册 `AI_STUDIO_洋子工作台_全功能图文操作手册.md` | L13 / L68 自述来源声明 | 待核命题 |
| `[R]` | 评审报告 `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` | L356 定性、L869 D14 配套项 | 裁决口径 |
| `[实物]` | 本机只读核验 | 项目内 `Higgs Field/` 整理稿、GitHub API 实测 | 溯源与排除 |
| `[A]` | 深度审查报告 `local-aiStudio-复刻方案深度审查报告.md` | §3.1 D14 判定方式 | 验收口径 |

### 2.1 待核命题（来自 `[M]`）

`[M]` L13 原文：

> 本工作台核心流程基于**全球顶尖 AI 电影团队 Higgsfield 的开源 Skill 架构**，经洋子数月深度定制，集成了 **01~09 九阶段严格上下文隔离工作流、71 项专业导演增强技能、……、200 位世界级电影大师 LIRA 导演色卡**……

`[M]` L68 复述：

> **【AI STUDIO 洋子】基于全球顶尖的 Higgsfield 开源电影技能架构深度重构**

**命题拆解**：`[M]` 声称存在一个「Higgsfield 的**开源 Skill 架构**」。
D14 要核的就是这个「开源」是否存在、是否官方、是否带可归档的 LICENSE。

### 2.2 `[实物]` 溯源：项目内整理稿给的「源链接」不是仓库

项目内 `Higgs Field/` 目录含两份飞书知识库整理稿。其中
`**【AI STUDIO 洋子】Higgs Field 5套核心SKILL 中文汉化版（飞书知识库原文整理）.md`（14972 B）
的 L21 给出：

> higgsfield 开源工程源链接：`https://higgsfield.ai/generate?projectId=85a0f627-285b-4c8a-ac20-bcfd309d54c5&brief=1&from=%2F%40higgsfield.studio%2Fprojects%2Foneiric`

`[实物]` **这是一个托管产品页链接（`higgsfield.ai/generate`），不是带 LICENSE 的代码仓库。**
它**不能**作为 D14 的许可证据 —— 托管产品页不授予代码复制权，也不发布许可证。

这也解释了为什么必须去 GitHub 官方组织实地查：整理稿作者的「开源工程」指的是
**托管产品的可访问性**，而非「有 LICENSE 的开源仓库」。

---

## 3. 候选逐一核验（官方组织全量枚举）

`[U]` 用 `GET https://api.github.com/orgs/higgsfield-ai/repos?per_page=100` 枚举
官方组织 `higgsfield-ai`（id 146205480）**全部 11 个仓库**，逐一核验：

| # | 仓库（可点击） | star | license | 有 LICENSE 原文 | 默认分支 | 结论 |
| ---: | --- | ---: | --- | --- | --- | --- |
| 1 | [higgsfield-ai/skills](https://github.com/higgsfield-ai/skills) | 2133 | **MIT** | ✅ 1070 B | `main` | ✅ **本次采用** —— 官方 Skill 仓，MIT，含 9 个 skill 目录 |
| 2 | [higgsfield-ai/higgsfield](https://github.com/higgsfield-ai/higgsfield) | 6417 | Apache-2.0 | ✅ | `main` | ❌ 排除：**GPU 编排/训练框架**（Jupyter/PyTorch），与「AI 电影技能架构」无关；且 `archived=true` |
| 3 | [higgsfield-ai/cli](https://github.com/higgsfield-ai/cli) | 733 | MIT | ✅ | `main` | ❌ 排除：**CLI 工具**，非技能架构本体（可作工具依赖，非 D14 命题所指） |
| 4 | [higgsfield-ai/higgsfield-client](https://github.com/higgsfield-ai/higgsfield-client) | 144 | Apache-2.0 | ✅ | `main` | ❌ 排除：Python API SDK，非技能 |
| 5 | [higgsfield-ai/higgsfield-js](https://github.com/higgsfield-ai/higgsfield-js) | 80 | **NONE** | ❌ | `main` | ❌ 排除：Node SDK；**该仓库未提供 LICENSE 文件，默认保留全部权利** |
| 6 | [higgsfield-ai/cursor-plugin](https://github.com/higgsfield-ai/cursor-plugin) | 37 | MIT | ✅ | `develop` | ❌ 排除：Cursor 插件封装，非技能架构 |
| 7 | [higgsfield-ai/higgsfield-video-engineer](https://github.com/higgsfield-ai/higgsfield-video-engineer) | 21 | MIT | ✅ | `main` | ❌ 排除：代码化影片渲染器（WebGPU path tracer），非九阶段技能架构；后创建（2026-10-27） |
| 8 | [higgsfield-ai/app-templates](https://github.com/higgsfield-ai/app-templates) | 16 | **NONE** | ❌ | `main` | ❌ 排除：shadcn 前端模板注册表；**该仓库未提供 LICENSE 文件，默认保留全部权利** |
| 9 | [higgsfield-ai/omagotchi](https://github.com/higgsfield-ai/omagotchi) | 10 | MIT | ✅ | `main` | ❌ 排除：桌面像素头像生成器，与创作流程无关 |
| 10 | [higgsfield-ai/homebrew-tap](https://github.com/higgsfield-ai/homebrew-tap) | 3 | **NONE** | ❌ | `develop` | ❌ 排除：Homebrew 打包仓库；**该仓库未提供 LICENSE 文件，默认保留全部权利** |
| 11 | [higgsfield-ai/terraform-aws-alternat](https://github.com/higgsfield-ai/terraform-aws-alternat) | 1 | MIT | ✅ | `main` | ❌ 排除：AWS NAT 高可用 Terraform（`fork=true`），与创作无关 |

**核验方法**：`GET /repos/{owner}/{repo}` 取 `license.spdx_id` / `archived` / `default_branch` /
`stargazers_count`；`GET /repos/{owner}/{repo}/contents/LICENSE?ref={sha}` 取 LICENSE 原文；
`GET /repos/{owner}/{repo}/commits/{branch}` 取 commit SHA。

### 3.1 为什么第三方 skill 仓库**不能**当官方上游

`[实物]` 两个最容易被误当作上游的第三方仓库：

| 仓库（可点击） | star | license | LICENSE 原文 | 状态 | 排除理由 |
| --- | ---: | --- | --- | --- | --- |
| [OSideMedia/higgsfield-ai-prompt-skill](https://github.com/OSideMedia/higgsfield-ai-prompt-skill) | 966 | MIT | ✅ MIT, Copyright (c) 2026 O-Side Media | `archived=true`；描述自述 **"No longer maintained (final release v3.42.0)"** | **第三方再发布**。许可归属人是 O-Side Media，**不是原厂 Higgsfield AI**。作者的 MIT 只覆盖他**自己的**创作与整理，不能代表原厂授权把其内容（含可能抄自原厂的提示词正文）再许可给第三方。且已归档停止维护。 |
| [AKCodez/higgsfield-claude-skills](https://github.com/AKCodez/higgsfield-claude-skills) | 515 | **NONE** | ❌ **未提供 LICENSE 文件，默认保留全部权利** | `archived=false`，但创建后仅 1 次 push | **第三方再发布且无许可证**。无 LICENSE = 默认保留全部权利 = 连「能否复制」都没解决，更谈不上原厂授权。 |

**原理**：许可只能由著作权人授予。第三方把自己的整理物用 MIT 发布，
**授予的是他自己对整理物的权利**；他无法授予他不拥有的原厂内容权利。
「上游仓库带 LICENSE」这一硬前提，检验的是**原厂是否以许可证形式发布了其内容**，
第三方仓库无论 stars 多高、许可多宽松，都**不满足**这一前提。

### 3.2 官方性的双重确认

`[U]` 除组织归属外，另有两项独立佐证 `higgsfield-ai/skills` 确为官方：

1. **仓库 README 自带官方徽章与安装路径** `[U]`：
   - `[![License: MIT](./LICENSE)]`、`[![Version](./VERSION)]`、`[![Skills: 9](#skills)]`
   - 官方安装方式：`npx skills add higgsfield-ai/skills`、
     `/plugin marketplace add higgsfield-ai/skills`、
     `gh skill install higgsfield@higgsfield`
2. **官方产品页交叉引用** `[U]`：
   - [https://higgsfield.ai/skills](https://higgsfield.ai/skills)（官方托管产品页）
     指向 `github.com/higgsfield-ai/skills` 为 **Higgsfield Bundled Skills** 官方仓库。

> ⚠️ 注意区分：`higgsfield.ai/skills` 是**官方产品页**（托管），
> `github.com/higgsfield-ai/skills` 是**官方代码仓库**（开源）。二者都已定位到，
> D14 要求的是后者。

---

## 4. 许可证据本体（LICENSE 原文逐字归档）

`[U]` 取回自 `higgsfield-ai/skills` @ commit `27000402070db19d958789d05b3b52b6f4718d7c`：

- **仓库地址**：https://github.com/higgsfield-ai/skills
- **固定 commit**：https://github.com/higgsfield-ai/skills/tree/27000402070db19d958789d05b3b52b6f4718d7c
- **LICENSE 取回 URL（固定到 commit）**：
  https://raw.githubusercontent.com/higgsfield-ai/skills/27000402070db19d958789d05b3b52b6f4718d7c/LICENSE
- **`license.spdx_id`**：`MIT`
- **`VERSION` 文件内容**：`0.14.0`
- **LICENSE 文件大小**：1070 B
- **LICENSE SHA256**：`9da656d6226936542be59478dbf775057dfdeade2629d35e0832108c2b7aecc0`
  （按 LF 归一化；原样 CRLF 计算结果相同）

### LICENSE 原文（逐字）

```text
MIT License

Copyright (c) 2026 Higgsfield AI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### 引用哈希留证（便于日后核验「引用的是哪一版」）

| 文件 | SHA256（LF 归一化） |
| --- | --- |
| `LICENSE` | `9da656d6226936542be59478dbf775057dfdeade2629d35e0832108c2b7aecc0` |
| `higgsfield-generate/SKILL.md` | `bd1c83b58d9d071befe06b02d888cfff092c5021bb37a50b381e9f763d4a3571` |

### 上游内容清单（`[U]`，commit 固定）

根目录 9 个 skill 目录 + 支持目录：

```
higgsfield-brandkit/            SKILL.md (12693 B) + agents/ references/ scripts/
higgsfield-faceless-video/      SKILL.md ( 3577 B) + references/ scripts/
higgsfield-generate/            SKILL.md (25621 B) + references/
higgsfield-marketplace-cards/   SKILL.md ( 3754 B)
higgsfield-product-photoshoot/  SKILL.md ( 9438 B)
higgsfield-soul-id/             SKILL.md ( 3621 B) + references/
higgsfield-video-explainer/     SKILL.md (  768 B)
higgsfield-websites/            SKILL.md (14951 B) + references/ scripts/
higgsfield-youtube-thumbnail/   SKILL.md (12011 B) + agents/ references/
assets/                         README.md (1413 B), icon.svg (1673 B), logo.png (83753 B)
CLAUDE.md  CONTRIBUTING.md  COOKBOOK.md  INSTALL.md  INSTALL_FOR_AGENTS.md
LICENSE  README.md  VERSION  setup  evals/  scripts/  .claude-plugin/  .codex-plugin/  .cursor-plugin/
```

> 登记进 `docs/legal/ASSET-BOM.csv` 的条目见 §7。

---

## 5. 引用边界（**必读**）

许可证据成立，**不等于**可以任意取用。D14 闸门通过，但引用必须同时满足以下**全部**条件：

### 5.1 必须满足（MIT 条款要求 + 版本固定要求）

| # | 约束 | 依据 |
| --- | --- | --- |
| B1 | **保留版权与许可声明**：任何分发副本必须包含 `Copyright (c) 2026 Higgsfield AI` 与 MIT 全文 | MIT 条款原文 |
| B2 | **固定版本**：只能引用 commit `27000402070db19d958789d05b3b52b6f4718d7c`（VERSION 0.14.0）；**不得**引用「上游最新版」无版本引用 | D14 要求「仓库地址 + 版本 + LICENSE 文本」可归档 |
| B3 | **逐文件留证**：每个引入的 skill 目录记入 `ASSET-BOM.csv`，`license=MIT`，`license_evidence_url` 指向固定到 commit 的 LICENSE URL | P0-02 台账要求 |
| B4 | **不得暗示背书**：不得使用「Higgsfield 官方合作 / 授权 / 移植」等表述 | MIT 无商标授予 |
| B5 | **不得单独售卖**：MIT 允许销售，但本项目不将 skill 内容作为独立商品出售 | 项目策略 |

### 5.2 **不允许**（越界即违反 D14 与 P0-02）

| # | 禁止项 | 原因 |
| --- | --- | --- |
| X1 | **不得引入 `assets/logo.png`、`assets/icon.svg`** | 仓库根 LICENSE 是 **MIT（版权许可）**，**不授予商标权**。品牌标识属商标，须另行授权。已在 BOM 中标 `allowed_use=do-not-distribute` / `review_status=PENDING` |
| X2 | **不得引入 `higgsfield-brandkit` 中面向品牌资产的部分** | brandkit 是「品牌系统生成」技能，其产出物可能与第三方品牌权利冲突；技能代码 MIT ≠ 产出物无商标风险 |
| X3 | **不得引入第三方仓库的内容**（`OSideMedia/higgsfield-ai-prompt-skill`、`AKCodez/higgsfield-claude-skills` 等） | 第三方再发布 ≠ 原厂授权（§3.1） |
| X4 | **不得把 `higgsfield.ai/generate?...` 的产品内素材**当开源内容取用 | 托管产品 ≠ 开源授权（§2.2） |
| X5 | **不得因 D14 通过而顺带放行洋子专有层** | D14 管 Higgsfield；洋子专有层（SKILL.md 正文、`film-lira-assets/references/source.md`、LIRA 导演色卡、品牌标识）由 **D5/D6** 单独管辖，**许可仍是 UNKNOWN** |

> **修订注记（2026-12-03 负责人裁决）**：X1 的禁止与 X5 的「许可仍是 UNKNOWN」均已被负责人裁决更新——
> 「洋子的技能正文、导演色卡、logo 等 33 样东西确认能用（本地安装使用中），无需『禁止分发』，全部进行复刻和构建」。
> 相关 33 行（含 `AST-0cbd2cb2` / `AST-09739063` / `AST-43630a36`）已在 `ASSET-BOM.csv` 改为
> `APPROVED` / `distributable`，license 如实记为「PROPRIETARY（洋子专有·负责人授权）」或
> 「MIT（版权）·商标权保留（负责人确认使用）」。**商标权不随 MIT/使用授权转移的法律事实不变**；
> 对外分发以律师复核为准（负责人确认律师已复核）。详见 `docs/legal/README.md` §2.1.1。

### 5.3 与 D5/D6 的关系（防止误解）

> D14 通过 **≠** 洋子媒体/正文可以进交付包。
>
> `[M]` 说的是「洋子**基于** Higgsfield 架构**深度定制**」——
> 上游骨架 MIT 可用，但**洋子的定制层是洋子的专有内容**，
> 其许可状态独立于上游 MIT，已单独登记为 `do-not-distribute`。
> 两者**不得混淆**，这是本次取证最容易出错的地方。

---

## 6. 结论与决议

### 6.1 D14 硬前提判定

执行计划 §3.1 对 D14 的硬前提判定方式：

> `docs/legal/HIGGSFIELD-LICENSE.md` 含**可点击仓库地址、版本、LICENSE 原文**，
> 或明确的「回落自撰」决议。

**判定：✅ 通过（第一分支命中）** —— 本文件含：

- 可点击仓库地址 → §1、§3、§4（`https://github.com/higgsfield-ai/skills`）
- 版本 → §1、§4（VERSION `0.14.0` + commit `27000402070db19d958789d05b3b52b6f4718d7c`）
- LICENSE 原文 → §4（逐字全文 + SHA256 + 固定到 commit 的取回 URL）

### 6.2 决议

> **D14 裁定：许可证据成立 —— 可直接引用。**
>
> 引用范围严格限定于：
> `higgsfield-ai/skills` @ `27000402070db19d958789d05b3b52b6f4718d7c`，
> 其 MIT 条款覆盖的**版权**范围，且**不含** §5.2 所列 X1–X5。
>
> **不需要**回落自撰。**但**「回落自撰」这一路径**并未被放弃**——
> 若 §7 触发条件出现（上游改许可 / 撤回 / 下架），本决议**自动失效**，
> 立即回落「自撰等价实现 + 不对外分发其内容」。

### 6.3 后续约束

1. **台账登记**：每个引入的 skill 目录必须已登记进 `docs/legal/ASSET-BOM.csv`
   （见 §7），`license=MIT`，`review_status=APPROVED`。
2. **随包附证**：交付包内须含 `vendor/higgsfield-skills/LICENSE`（MIT 全文原件）。
3. **构建闸门**：`scripts/08_legal/check_asset_bom.sh` 在打包前强制核对
   「产物目录每个文件都在 BOM 中登记且许可可用」，未登记的 skill 文件会报
   `UNTRACKED` 并阻断打包。
4. **对外分发前**仍需按 `[R]` L776 的要求做**法律复核**（本文件是技术取证，
   不替代律师意见）。

### 6.4 重新取证的触发条件

出现以下任一情况，**必须重跑 §8 的取证流程**并重签本决议：

| # | 触发条件 | 动作 |
| --- | --- | --- |
| T1 | 上游 `LICENSE` 变更（MIT → 其它，或版权人变更） | 重取 LICENSE + SHA256，更新 §4，更新 BOM 的 `license_evidence_url` |
| T2 | 上游仓库 archived / 私有化 / 删除 | 视为证据失效 → **回落自撰**，且不得对外分发其内容 |
| T3 | 需要引用**超出 §5.1 边界**的内容（如 `assets/` 品牌资产） | 先取得**单独的商标/品牌使用授权**，否则维持 `do-not-distribute` |
| T4 | 上游发布新 major 版本且本项目要跟进 | 固定新 commit SHA，重新记录 VERSION + SHA256，**不得**无版本升级 |
| T5 | 引入第三方仓库（§3.1 清单） | **禁止**。若确需，必须先向原厂取得书面授权并归档 |

---

## 7. 与 `docs/legal/ASSET-BOM.csv` 的对应

本裁决在 P0-02 台账中的对应条目（`vendor/higgsfield-skills/` 前缀）：

| asset_id | asset_path | license | allowed_use | review_status |
| --- | --- | --- | --- | --- |
| AST-0002edf7 | `vendor/higgsfield-skills/LICENSE` | MIT | distributable | APPROVED |
| AST-c2714022 | `vendor/higgsfield-skills/higgsfield-generate/SKILL.md` | MIT | distributable | APPROVED |
| AST-70bdd11f | `vendor/higgsfield-skills/higgsfield-brandkit/SKILL.md` | MIT | distributable | APPROVED |
| AST-280e5f4d | `vendor/higgsfield-skills/higgsfield-faceless-video/SKILL.md` | MIT | distributable | APPROVED |
| AST-678a5d7d | `vendor/higgsfield-skills/higgsfield-soul-id/SKILL.md` | MIT | distributable | APPROVED |
| AST-024d1d84 | `vendor/higgsfield-skills/higgsfield-product-photoshoot/SKILL.md` | MIT | distributable | APPROVED |
| AST-f4c7eab5 | `vendor/higgsfield-skills/higgsfield-marketplace-cards/SKILL.md` | MIT | distributable | APPROVED |
| AST-3b22c5aa | `vendor/higgsfield-skills/higgsfield-video-explainer/SKILL.md` | MIT | distributable | APPROVED |
| AST-fd9e0da7 | `vendor/higgsfield-skills/higgsfield-websites/SKILL.md` | MIT | distributable | APPROVED |
| AST-16e0a9d9 | `vendor/higgsfield-skills/higgsfield-youtube-thumbnail/SKILL.md` | MIT | distributable | APPROVED |
| AST-0cbd2cb2 | `vendor/higgsfield-skills/assets/logo.png` | **UNKNOWN** | **do-not-distribute** | **PENDING** |
| AST-09739063 | `vendor/higgsfield-skills/assets/icon.svg` | **UNKNOWN** | **do-not-distribute** | **PENDING** |

> **说明**：`asset_id` 采用**确定性规则**（`AST-` + asset_path 的 SHA1 前 8 位），
> 而非行序号 —— 行序号会随增删条目漂移，导致人工审核记录错位到别的资产上。
> 同一 `asset_path` 永远得到同一 `asset_id`，重建台账时人工审核结论能稳定对应回同一行。
> 重建台账请用 `python tools/legal/build_asset_bom.py`（**默认保留人工审核结论**）。

---

## 8. 复现命令

全部为只读 GET，可原样重跑以复核本文件的每一项事实。

```powershell
# 1) 枚举官方组织全部仓库（§3 的 11 行）
$r = Invoke-RestMethod -Uri "https://api.github.com/orgs/higgsfield-ai/repos?per_page=100" `
       -Headers @{ 'User-Agent'='dsh-asset-rights' }
$r | Select-Object name, stargazers_count, archived, @{n='lic';e={$_.license.spdx_id}}, default_branch, description

# 2) 取 skills 仓 HEAD commit（§4 的固定 SHA）
$c = Invoke-RestMethod -Uri "https://api.github.com/repos/higgsfield-ai/skills/commits/main" `
       -Headers @{ 'User-Agent'='dsh-asset-rights' }
$c.sha            # => 27000402070db19d958789d05b3b52b6f4718d7c

# 3) 取 LICENSE 原文（§4 全文）
$sha = "27000402070db19d958789d05b3b52b6f4718d7c"
Invoke-RestMethod -Uri "https://api.github.com/repos/higgsfield-ai/skills/contents/LICENSE?ref=$sha" `
  -Headers @{ 'User-Agent'='dsh-asset-rights'; 'Accept'='application/vnd.github.raw' }

# 4) 算 LICENSE SHA256（=> 9da656d6...cc0）
$lic = Invoke-RestMethod -Uri "https://api.github.com/repos/higgsfield-ai/skills/contents/LICENSE?ref=$sha" `
  -Headers @{ 'User-Agent'='dsh-asset-rights'; 'Accept'='application/vnd.github.raw' }
$b = [System.Text.Encoding]::UTF8.GetBytes(($lic -replace "`r`n","`n"))
[System.Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') }

# 5) 取 VERSION（=> 0.14.0）
Invoke-RestMethod -Uri "https://api.github.com/repos/higgsfield-ai/skills/contents/VERSION?ref=$sha" `
  -Headers @{ 'User-Agent'='dsh-asset-rights'; 'Accept'='application/vnd.github.raw' }

# 6) 核验第三方候选（§3.1）
foreach ($r in @('OSideMedia/higgsfield-ai-prompt-skill','AKCodez/higgsfield-claude-skills')) {
  Invoke-RestMethod -Uri "https://api.github.com/repos/$r" -Headers @{ 'User-Agent'='dsh-asset-rights' } |
    Select-Object full_name, stargazers_count, archived, @{n='lic';e={$_.license.spdx_id}}
}

# 7) 跑 P0-02 闸门，确认台账与产物一致
python tools/legal/asset_bom_check.py --bom docs/legal/ASSET-BOM.csv --scan platform/core/static --strict
```

---

## 9. 净室纪律声明

本文件为**权利台账/取证**文档：

- **未复制**任何 `stable/` 下的专有正文（SKILL.md 正文、`references/*.md` 正文、LIRA 导演色卡内容）；
- **未复制**上游 `higgsfield-ai/skills` 的 SKILL.md 正文（只登记路径、大小、SHA256 与许可判定）；
- 上游 LICENSE 全文的抄录属**许可证文本**本身，为满足 MIT「随副本保留声明」的要求所必需；
- 第三方候选仓库仅记录元数据（star / license / archived / commit SHA），未抄录其内容。

---

## 10. 相关文档

| 文档 | 关系 |
| --- | --- |
| `docs/legal/ASSET-BOM.csv` | 资产权利台账（本文件的 §7 对应条目在其内） |
| `docs/legal/HIGGSFIELD-LICENSE.md` | 本文件 |
| `tools/legal/asset_bom_check.py` | P0-02 台账闸门检查器 |
| `tools/legal/check_asset_bom.py` | 构建闸门薄封装 |
| `scripts/08_legal/check_asset_bom.sh` / `.bat` | 构建强制调用点 |
| `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` | `[R]` 裁决来源（L356 / L869） |
| `AI影视创作工作流_架构与移植落地执行计划.md` | 执行计划（§3.1 D14 判定 / §4.1 P0-03 验收） |
| `AI_STUDIO_洋子工作台_全功能图文操作手册.md` | `[M]` 待核命题来源（L13 / L68） |

---

*（完）*
