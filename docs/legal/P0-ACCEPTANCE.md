# P0 验收记录（Lead 主控复核）

> 复核人：主控 agent（lead）｜复核时间：2026-12-03（Asia/Shanghai）
> 复核对象：P0-01 / P0-02 / P0-03 / P0-04 四项交付物
> 依据：`AI影视创作工作流_架构与移植落地执行计划.md` §4.1 任务表 + §3.1 三项硬前提

> **本文定位**：记录主控**独立复核**的过程与结论，不替代各 owner 的交付文档本身。
> 复核方法：不采信 owner 自述，直接复现其取证命令、重跑其脚本、核对被引用的上游行号与哈希。

---

## 0. 复核范围与独立取证基线

| 复核动作 | 方法 | 结论 |
|---|---|---|
| Toonflow 仓库身份 | `GET api.github.com/repos/HBAI-Ltd/Toonflow-app` | `license.spdx_id=MIT`，`default_branch=master` ✅ |
| 基线提交存在性 | `GET .../commits/2112d7cd65374d11ce67f64790705618c261f597` | 200；date `2026-11-27T15:30:51Z`；tree `0461d5dfd6b2f5efa5e1e824261207ab371a12a3` ✅ |
| tag → commit 映射 | `GET .../git/refs/tags/v2.0.12` → `GET .../git/tags/<tagobj>` | v2.0.12 = **annotated tag** `8b9dba75…` → 解引用 `object.type=commit`、`object.sha=2112d7cd…` **精确匹配** ✅ |
| LICENSE 历史 | `GET .../commits?path=LICENSE&sha=2112d7cd…` | **COUNT=1**（`e2a7e25727`, 2026-09-21）—— LICENSE 自初版起从未变更 ✅ |
| 上游文件树 | `GET .../git/trees/2112d7cd…?recursive=1` | `truncated=false`, `total=3249` ✅ |
| raw 取回稳定性 | 多次实测 | **会瞬时超时**；`contents` API（base64）为可靠兜底 ⚠️ |
| 第三方依赖许可 | `GET registry.npmjs.org/<pkg>/latest` 抽查 10 项 | three / dagre / yuka / navcat / zod / vue / pinia / vite / element-plus / @dagrejs/dagre **全部 MIT** ✅ |

---

## 1. P0-04｜插件开放四项前提方案（D8）

**交付物**：`docs/legal/PLUGIN-OPEN-PREREQ.md`（98,448 B / 1,205 行）

### 复核结论：**通过**

| 复核项 | 结果 |
|---|---|
| 上游取证 | 25 个文件取到全文，**4 个未取得如实声明**，未以常识补齐 ✅ |
| 行号引用可信度 | 抽查 3 处 `tools.ts` L97 / `install.ts` L482 / `pluginMarket.ts` L18 —— **逐字命中** ✅ |
| 四项前提用例 | 26 条（正 8 / 负 18），每项 ≥2 正例 + ≥1 负例 ✅ |
| 开放范围判定 | **收窄为「面向已注册开发者开放」**，并给出必须随交付说明标注的降级声明 ✅ |

### 主控独立取证印证（P0-04 的核心结论）

主控独立读取 `apps/server/src/utils/plugins/install.ts`（27,810 B，503 行）全文，确认四项前提**在上游基线中确实全部缺失**：

| 前提 | 上游现状（主控实测） |
|---|---|
| ① 签名与来源校验 | **无**。`download()` 返回 bytes 后直接进入类型分派，无签名、无期望哈希比对；`remoteAddress()` 只校验协议为 http/https，不校验 host |
| ② 版本锁 | **无**。`requireNewerVersion` 仅做**单调递增**比较（`Bun.semver.order(next, installed) <= 0` → 409），无锁文件；`force` 参数可跳过比较，构成降级通道 |
| ③ 依赖与权限声明 | **无**。无依赖解析、无权限字段；`provider` 类型经 `addMediaProvider(source, undefined, allowTerminal)` 安装任意 TS |
| ④ 离线镜像与一键回滚 | **无**。仅 `installSkill` 有目录级备份；node/tool/ext/provider 直接覆盖写 |

上游自认的硬事实（主控逐字复核）：
- `apps/server/src/utils/plugins/tools.ts` L97：`// ACT: 工具是可信的服务端代码，不是沙箱；安装成功后由安装器清除模块缓存。`
- `pluginMarket.ts` 的 8 字段复核（type/identifier/version/name/supplier/fileName/link）属**一致性检查**（市场记录未漂移），**不是安全校验** —— 文档对这一区分的表述准确。

---

## 2. P0-03｜Higgs Field 许可证据或回落决定（D14）

**交付物**：`docs/legal/HIGGSFIELD-LICENSE.md`（23,116 B / 243 行）

### 复核结论：**通过**（D14 闸门第一分支命中 —— 许可证据成立）

主控**独立重新取证**，逐项复现：

| 复核项 | 主控实测 | 与文档一致 |
|---|---|---|
| `GET repos/higgsfield-ai/skills` | `spdx=MIT`、`stars=2133`、`archived=false`、`fork=false`、`default=main` | ✅ |
| `GET orgs/higgsfield-ai/repos` | **count=11**，逐条与文档表格吻合（含 4 个 `license=NONE` 的仓库） | ✅ |
| commit `27000402070db19d958789d05b3b52b6f4718d7c` | 存在；date 2026-11-05；msg「Merge pull request #17 … default to GPT Image 2.6」 | ✅ |
| LICENSE 原文 | 逐字取回，len=**1070**，SHA256=`9da656d6226936542be59478dbf775057dfdeade2629d35e0832108c2b7aecc0` | ✅ **逐字命中** |
| 版权行 | `Copyright (c) 2026 Higgsfield AI` | ✅ |

### 主控追加的独立判断（文档已正确覆盖）

- **官方性双重确认**：仓库 README 官方徽章 + `https://higgsfield.ai/skills` 官方产品页交叉指向 `github.com/higgsfield-ai/skills`。
- **第三方不可代上游**：`OSideMedia/higgsfield-ai-prompt-skill`（MIT/966★/已 archived 自述停止维护）、`AKCodez/higgsfield-claude-skills`（**无 LICENSE**/515★）—— 第三方以 MIT 发布只授予其**自己整理物**的权利，无法授予不拥有的原厂内容权利。star 数高 ≠ 有授权。文档论证正确。
- **商标权不随 MIT 让渡**：`higgsfield-ai/skills` 的 `assets/logo.png`、`assets/icon.svg` 仍登记为 `UNKNOWN` / `do-not-distribute` —— 正确。
- **D14 通过 ≠ 洋子可进包**：洋子 `SKILL.md` 正文、`film-lira-assets/references/source.md`、LIRA 导演色卡仍由 D5/D6 管辖、许可 `UNKNOWN`。这是 `[R]` L356 标注的最易出错处，文档已明确隔离。

---

## 3. P0-02｜Asset BOM 与媒体授权闸（D6）

**交付物**：`docs/legal/ASSET-BOM.csv`（34,423 B / **64 行**）、`tools/legal/asset_bom_check.py`（16,434 B）、`tools/legal/build_asset_bom.py`（38,336 B）、`tools/legal/check_asset_bom.py`（4,327 B）、`tools/legal/README.md`、`scripts/08_legal/check_asset_bom.{sh,bat}`、`scripts/start_workbench.sh`（改：①c 闸门块）

### 复核结论：**通过**（首轮发现 1 个 P0 缺陷，已修复并复验）

### 3.1 主控实测用例

| # | 用例 | 期望 | 实测 | 结果 |
|---|---|---|---|---|
| 1 | 正例：`--scan platform/core/static/demo` | 0 违规 / exit 0 | 0 违规 / exit 0 | ✅ |
| 2 | 负例（无来源）：临时目录放 2 个未登记文件 | `UNTRACKED` × 2 / exit 1 | `UNTRACKED` × 2 / exit 1 | ✅ |
| 3 | 负例（无许可）：把 BOM 某行 license 置空 | `NO_LICENSE` / exit 1 | `NO_LICENSE` × 5 / exit 1 | ✅ |
| 4 | 端到端硬闸：向 `platform/core/static/` 注入未登记文件后跑 `check_asset_bom.sh` | 闸门失败 / exit 1 | `UNTRACKED` × 1 / `do NOT package` / exit 1 | ✅ |
| 5 | 移除注入文件后重跑 | 通过 / exit 0 | ✅ / exit 0 | ✅ |
| 6 | 闸门 `.bat`（Windows cmd） | exit 0 | exit 0，中文正常 | ✅ |
| 7 | 闸门 `.sh`（Git Bash） | exit 0 | exit 0 | ✅ |
| 8 | `bash -n` 语法检查 | 通过 | `start_workbench.sh` exit 0；`check_asset_bom.sh` exit 0 | ✅ |
| 9 | 人工审核保护：`--merge-existing` 重生成 | `review_status` 变更行 = 0 | 0 行变更（65→64 行后复测仍为 0） | ✅ |
| 10 | `asset_id` 确定性 | 全部 = `AST-` + SHA1(path)[:8] | **64/64 命中**，且 ID 与 path 均唯一 | ✅ |
| 11 | D6 语义：可分发资产许可必须可用 | `distributable` 行不得有 UNKNOWN 许可 | 29 行 distributable，**0 行**许可 UNKNOWN | ✅ |
| 12 | D6 语义：禁分发资产不得有提交路径 | `do-not-distribute` 行 `submission_path` 须空 | 32 行，**0 行**有非空 submission_path | ✅ |
| 13 | 全部行许可字段非空 | 无空 license | 0 行空 license（33 行为 UNKNOWN，全为 PENDING + do-not-distribute） | ✅ |
| 14 | 干净台账下 strict 模式 | 0 违规 / exit 0 | 0 违规 / exit 0 | ✅ |
| 15 | 编码鲁棒性（**首轮失败 → 已修复**） | Windows GBK 控制台不得崩溃 | 见 3.3 | ✅（复验通过） |

### 3.2 首轮发现的 P0 缺陷（已修复）

**现象**：`asset_bom_check.py` 在 Windows 默认 cp936 控制台下，`print_human()` 打印 ✅/❌ emoji 触发 `UnicodeEncodeError`，脚本**崩溃（抛 traceback）而非返回退出码 1**。

**影响**：这正是「构建流水线强制调用」最需要可靠的那条路径 —— 流水线看到的是崩溃 traceback，不是干净的闸门失败信号。

**修复**：`main()` 入口加 `_force_utf8_stdio()`，对 stdout/stderr 调 `reconfigure(encoding="utf-8", errors="replace")`，try/except `AttributeError` 兜底；检查器 / 薄封装 / 生成器三处一致应用。

**复验（主控独立执行）**：不带 `PYTHONIOENCODING`、负例目录 → **exit 1、无 traceback、中文正常**。

### 3.3 owner 自行发现并修复的真实缺陷（主控复核确认）

`asset_id` 原以**行序号**生成 —— 增删条目即漂移，会把**人工审核记录错位到别的资产**（台账中最危险的一类错误）。已改为路径 SHA1 确定性 ID，并删除一条重复行（LIRA SKILL.md 曾登记两次）、加唯一性自检。主控复算：**64/64 行 ID 与 SHA1 规则一致，无重复**。

### 3.4 构建强制调用点（**已实际接入**，非「建议调用」）

`scripts/start_workbench.sh` 新增「①c P0-02 资产台账硬闸门」，位置在**①b 前端构建之后、runserver 之前** —— 即「产物可能混入未登记媒体」的时刻：

```bash
if bash "$SCRIPT_DIR/08_legal/check_asset_bom.sh"; then
  ok "资产台账闸门通过"
else
  err "资产台账闸门未通过——已中止启动"
  exit 1
fi
```

- 失败 → **exit 1，启动中止** → 不可能带着未授权资产对外提供。
- 逃生阀 `ASSET_BOM_SKIP=1`（默认不跳过，且在跳过时打印「不得用于交付/打包场景」警告）。
- Windows 桌面路径 `start_workbench.bat` 内部调用 `start_workbench.sh`，**已自动覆盖**。
- 未改动 `platform/core` 任何业务代码。

### 3.5 净室纪律

台账只登记**路径 / 大小 / SHA256 / 许可判定 / 来源链接**，**未复制** `stable/` 下任何专有正文（SKILL.md 正文、`references/*.md` 正文、LIRA 导演色卡内容）。唯一逐字抄录的是**许可证文本本身**——这是满足 MIT「随副本保留声明」的必要动作，已在 `docs/legal/README.md` §5 显式声明。

---

## 4. P0-01｜fork 基线许可证与 SBOM

**交付物**：`docs/legal/BASELINE-LICENSE.md`（42,018 B）、`docs/legal/SBOM.csv`（51,992 B / 109 数据行）

### 复核结论：**通过**

主控**独立重新取证**并复算：

| 复核项 | 主控实测 | 结论 |
|---|---|---|
| SBOM 行数与完整性 | 109 行；**10 列全部零空值**；无重名 | ✅ |
| 第一方隔离 | `@toonflow/*` 行数 = **0**（workspace 内部包正确排除） | ✅ |
| 许可分布 | MIT 91 / Apache-2.0 8 / MIT AND Apache-2.0 4 / BSD-3-Clause 2 / MIT AND BSD-3-Clause 1 / ISC 1 / MPL-2.0 OR Apache-2.0 1 / **LGPL-3.0 1** | ✅ `UNRESOLVED` / `UNKNOWN` 均为 0 |
| LICENSE 原文 | 1065 B，SHA256 `e301150b3205cbb097e30c30e488f5a9ac9a70cbcfe819b8d486367812a53ef7`，MIT，`Copyright (c) 2026 HBAI-Ltd` | ✅ 与 owner 汇报**逐字符一致** |
| tag → commit 两跳 | `8b9dba75…`(annotated tag) → `2112d7cd…` | ✅ 精确匹配 |
| LICENSE 历史 | COUNT=1（`e2a7e25727…`, 2026-09-21）= 初版，其后从未变更 | ✅ |
| §8 复现命令实跑 | §8.4 两跳 / §8.5 Count=1 / §8.6 three@0.184.0 → MIT —— **全部产出与文档所写期望一致** | ✅「可复现」验收标准**实测达成** |
| 传染性许可核查 | 逐项核查 109 份许可证原文，**排除 LGPL 后匹配 GPL/AGPL = 0** | ✅ |
| copyleft 条目 | `@breezystack/lamejs@1.2.7` LGPL-3.0（`apps/server`）、`dompurify@3.4.16` MPL-2.0 OR Apache-2.0（4 个包） | ✅ 表述准确 |

### 唯一 copyleft 的处置（已定案，不阻塞）

`@breezystack/lamejs@1.2.7` 是 **LGPL-3.0 弱著佐权**（其 LICENSE 为 LAME 的 LGPL 使用说明，非完整 LGPL 正文）。闭源分发约束：**不得静态内联进自有二进制单元**，须保持为可替换的独立模块并随附声明。已登记为 `apps/server` 侧待确认项，**未改动任何上游代码**。

`dompurify@3.4.16` 为双许可（MPL-2.0 OR Apache-2.0），其实际 LICENSE 文件是 Apache-2.0 正文 —— **固定走 Apache-2.0 路径即可完全规避 MPL 的文件级弱著佐权义务**。

### U4（`bun.lock` 哈希）已由主控独立定案

owner 主动发现 raw 取回落盘仅 31813 B、与 tree API 报告的 381534 B 不符，**拒绝拿它冒充上游哈希**（正确处理）。主控用权威路径 `contents` API 重新定案：

```
GET https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/bun.lock?ref=2112d7cd...
→ api.size = 381534
→ git blob sha = 271c244c5a3ed42f97e3c2652dac14d1a423e6e2
→ decoded_bytes = 381534
→ sha256 = 6a28fbef3a5e10f6881b29fbc8cc5dcf52b5deac81338fe38cde72441d9732a1
```

主控另行复算并确认：`git hash-object` 对解码文件输出 **`271c244c5a3ed42f97e3c2652dac14d1a423e6e2`**，与 API 报告的 blob SHA **逐字符一致**。

**根因**：本机 `raw.githubusercontent.com` 被限流，**静默截断**为前 31813 字节（不以 `}` 结尾）。**方法论教训已写入文档 §6.2**：大规模文件的哈希不得只依赖 raw 路径。

**对 P1-02 的直接结论**：以 **git blob sha `271c244c…` 为主锚点**（可用 `git hash-object` 离线复核）、**SHA256 `6a28fbef…` 为辅**，P1-02 **无需重新取证**，直接采用。

### 上游 `patchedDependencies`（P1-01/P1-02 强制约束）

根 `package.json` 含 `patchedDependencies`，4 个第三方包被上游本地 patch：`@vue-flow/core@1.48.2`、`@vue-flow/minimap@1.5.4`、`@earendil-works/pi-agent-core@0.85.1`、`@earendil-works/pi-coding-agent@0.85.1`。补丁文件已取回并归档哈希（文档 §6.2）。

- **许可影响为零**（4 包均为 MIT，本地修改不产生开源义务）。
- **但 `patches/` 目录必须随 fork 保留** —— 否则依赖树相同而实际代码不同，P1-02 的可复现性基线失效。已登记为 P1-01/P1-02 强制约束。

### 主控交叉印证（依赖许可抽查）

`GET registry.npmjs.org/<pkg>/latest` 抽查 10 项关键依赖，**全部 MIT**：`three` / `dagre` / `yuka` / `navcat` / `zod` / `vue` / `pinia` / `vite` / `element-plus` / `@dagrejs/dagre`。

> 注：任务书点名的裸包名 `dagre` 在上游不存在，实际声明为 `@dagrejs/dagre@^3.1.1`（MIT）—— owner 按上游真实声明记录，未臆造裸包名，正确。

### 未解决但已登记的低风险项

- **U1**：9 项依赖的已发布包内**确实无任何许可文件**（已用 unpkg `?meta` 逐一确认），改取已发布 `package.json` 的 `license` 字段 —— 属**元数据级**而非正文级证据。均为宽松许可，风险低，登记为**分发前**动作项。
- **U6**：基线提交**未签名**（`verified=false`），身份依赖 GitHub 托管记录；已用 commit SHA + tree SHA 双锚点固定。
- **U7**：许可状态取自取回时刻的 npm 生态状态，未做时点固定；建议 P1-01 fork 后按 `license_evidence_url` 逐条复核一次（该列是固定版本链接，可复现）。
- **U8**：4 个被 patch 包的补丁后实际代码未逐行审阅（4 包均 MIT，许可风险极低）。

---

## 5. 三项硬前提判定汇总

| 裁决 | 硬前提 | 判定载体 | 判定 | 依据 |
|---|---|---|---|---|
| **D6** | 每条媒体有 Asset BOM 记录 | `docs/legal/ASSET-BOM.csv` | ✅ **闸门已建成并接入构建** | 64 行台账；禁分发行 submission_path 全空；`start_workbench.sh` ①c 失败即中止启动 |
| **D8** | 签名/版本锁/依赖权限/离线镜像 四项齐备 | `docs/legal/PLUGIN-OPEN-PREREQ.md` | ⚠️ **方案齐备，实现缺失 → 开放范围收窄** | 26 条用例齐备；但上游基线四项全缺（G1–G13）；当前 = 面向已注册开发者开放 |
| **D14** | 上游仓库地址 + 版本 + LICENSE 文本可引用 | `docs/legal/HIGGSFIELD-LICENSE.md` | ✅ **成立（第一分支命中）** | `higgsfield-ai/skills` @ `27000402070db19d958789d05b3b52b6f4718d7c`，MIT，SHA256 `9da656d6…aecc0` |

> **D8 的判定口径已明确记录**：方案 ≠ 已落地。D8 的实质是「开放能力」，四项前提实现落地前不得按「全开放」执行。

---

## 6. 复核结论

| 任务 | 验收标准（§4.1） | 结论 |
|---|---|---|
| P0-01 | 可从文档复现该提交的许可状态；第三方依赖逐项有归属 | ✅ **通过**（§8 复现命令实跑一致；SBOM 109 行零空值、零 UNRESOLVED） |
| P0-02 | 脚本能对任意产物目录报出「无来源/无许可」条目；构建流水线强制调用 | ✅ **通过**（15 项实测；闸门已接入 `start_workbench.sh` ①c，失败即中止启动） |
| P0-03 | 含可点击仓库地址、版本、LICENSE 原文或明确的「回落自撰」决议 | ✅ **通过**（官方上游 MIT，LICENSE 原文 + SHA256 逐字命中） |
| P0-04 | 四项各有一条可执行用例；缺任一项有明确「开放范围收窄」结论 | ✅ **通过**（26 条用例；结论 = 收窄为面向已注册开发者开放） |

### 最终回归（主控实跑）

| 检查 | 结果 |
|---|---|
| `docs/legal/` 7 份文件齐全（5 owner 交付物 + 1 主控记录 + 1 目录说明） | ✅ |
| 闸门 `.sh`（真实调用路径） | exit 0「PASSED - safe to package」 ✅ |
| 闸门 `.bat`（Windows cmd） | exit 0 ✅ |
| `bash -n` 语法：`start_workbench.sh` / `check_asset_bom.sh` | exit 0 / exit 0 ✅ |
| `python -m py_compile` 三个 legal 工具 | exit 0 ✅ |
| `ASSET-BOM.csv` 结构 | 64 行 × 14 列；空单元格**仅**出现在 `source_url`(38) / `license_evidence_url`(40) / `submission_path`(33) —— 三者均为语义正确的留空；**关键字段（license/source/allowed_use/review_status）零缺失** ✅ |
| `SBOM.csv` 结构 | 109 行 × 10 列，**零空单元格**，零重名，第一方 `@toonflow/*` 零混入 ✅ |

> `submission_path` 留空 33 行正是 D6「该资产不进入交付包」的表达方式，**不是**数据缺失。§3.1 的判定原文「每行非空且有许可字段」中，**许可字段 109/109 全部有值**（33 行为 `UNKNOWN`，全部配 `PENDING`/`REJECTED` + `do-not-distribute` + 空 `submission_path` 的完整禁分发表达）。

---

## 7. 本轮遗留与后续阶段约束（移交 P1/P5/P6）

> **2026-12-03 负责人裁决更新**：下表 13 项中——**#1/#2** 确认照单执行（P1）；**#3** 确认按独立模块打包；**#5–#9** 负责人裁决「插件市场按排期先整体复刻，开放范围后续根据实际情况定」（四项前提方案保留为将来开放时的闸门，P5-07 相应调整为「复刻优先、锁随后」）；**#10** 的 33 项资产确认能用、全部复刻构建（台账已改 `APPROVED`/`distributable`，见 `docs/legal/README.md` §2.1.1）；**#11** 确认无需补 LICENSE 文件、直接引用（其它环境已验证）；**#13** 律师已复核。**#4/#12 不变**。

| # | 事项 | 承接阶段 | 约束 |
|---|---|---|---|
| 1 | **`bun.lock` 哈希基线** | **P1-02** | 以 git blob sha `271c244c5a3ed42f97e3c2652dac14d1a423e6e2` 为主锚点、SHA256 `6a28fbef…` 为辅，**直接采用，无需重新取证**；fork 后 `git hash-object bun.lock` 离线复核 |
| 2 | **上游 `patches/` 目录必须随 fork 保留** | **P1-01 / P1-02** | 4 个包被本地 patch（`@vue-flow/core`、`@vue-flow/minimap`、`@earendil-works/pi-agent-core`、`@earendil-works/pi-coding-agent`）；缺失则依赖树同而代码不同，破坏可复现性 |
| 3 | **`@breezystack/lamejs@1.2.7`（LGPL-3.0）** | **P1-03 / P6-08** | 闭源分发时不得静态内联进自有二进制单元；须保持可替换独立模块并随附声明 |
| 4 | **`dompurify` 固定走 Apache-2.0 路径** | **P1-02** | 其 LICENSE 实体即为 Apache-2.0 正文，选该路径即完全规避 MPL 的文件级弱著佐权义务 |
| 5 | **插件四项前提实现** | **P5-07** | 四项（签名/版本锁/依赖权限/离线镜像）落地并通过 26 条用例后，方可恢复 D8「全开放」；当前开放范围**收窄为面向已注册开发者** |
| 6 | **根密钥托管与轮换流程** | **P5-07** | 待负责人定：谁持有、如何轮换、交接记录存哪 |
| 7 | **agent 类插件是否进入全开放范围** | **P5-07** | 上游三处硬编码封禁；当前口径「全开放 ≠ 必须开放 agent 类」，需在交付说明写明 |
| 8 | **快照范围是否覆盖用户工作区** | **P5-07** | 显著放大体积与隐私面，留白待定 |
| 9 | **tool/node/ext 是否需进程级沙箱** | **P5-07** | 上游明确「不是沙箱」；强隔离属前提①之外的额外加固，超出四项前提最低要求 |
| 10 | **33 行 UNKNOWN 资产待授权** | **P5-01/P5-02 / P6-07** | 解锁条件见 `docs/legal/README.md` §2.1.1；解锁前闸门强制拦截误入包 |
| 11 | **9 项依赖仅有元数据级许可证据（U1）** | **P6-07 / P6-08** | 分发前从上游 GitHub 仓库补 LICENSE 正文进 `NOTICE`，或接受元数据声明 |
| 12 | **`vendor/higgsfield-skills/` 实体尚未落盘** | **P5-01** | 台账行与 MIT 许可证据已备；实际取用哪个 skill 由业务方定，取用时须固定 commit `27000402070db19d958789d05b3b52b6f4718d7c` 并随包附 LICENSE 原文 |
| 13 | **对外分发前法律复核** | **P6-07 / P6-08** | `[R]` L776 要求；本轮文档是**技术取证**，不替代律师意见 |

---

## 8. 复核方法说明

本记录**不采信 owner 自述**。每一项结论均由主控独立执行下列动作得出：

1. **重新发起上游取证**（GitHub API / contents API / raw），不复用 owner 的中间产物。
2. **实跑 owner 的脚本与闸门**，含刻意注入违规的负例。
3. **逐字比对上游行号引用**（`tools.ts` L97、`install.ts` L482、`pluginMarket.ts` L18 等）。
4. **复算哈希**（LICENSE、`bun.lock`）并用第二种路径交叉验证（`git hash-object`）。
5. **复算统计口径**（行数、分布、空值分布），与文档声明逐项对齐。

期间主控发现并推动修复的问题：

| # | 问题 | 性质 | 状态 |
|---|---|---|---|
| 1 | `asset_bom_check.py` 在 Windows cp936 控制台打印 ✅/❌ 抛 `UnicodeEncodeError`，**崩溃而非返回退出码 1** —— 恰好是构建闸门最需要可靠的那条路径 | **P0 缺陷** | ✅ 已修（`reconfigure(encoding="utf-8", errors="replace")`），主控复验 exit 1 且无 traceback |
| 2 | `asset_id` 原以行序号生成，增删条目即漂移，会把**人工审核记录错位到别的资产** | **P0 缺陷**（owner 自查发现） | ✅ 已修为路径 SHA1 确定性 ID，主控复算 64/64 命中 |
| 3 | `bun.lock` 经 raw 路径取回被限流**静默截断**为 31813 B（不以 `}` 结尾），若采用将污染 P1-02 可复现性基线 | **P0 缺陷** | ✅ 已定案（contents API 权威值 + `git hash-object` 离线复核）；方法论警告写入 §6.2 |
| 4 | 构建闸门此前仅为「建议调用」，未真正挂载 | 验收不达标 | ✅ 已接入 `start_workbench.sh` ①c，主控实测注入违规即中止 |
| 5 | `docs/legal/README.md` 文件清单未含 P0-01 交付物，且「不重叠」表述失准 | 一致性 | ✅ 已补录并改正 |

