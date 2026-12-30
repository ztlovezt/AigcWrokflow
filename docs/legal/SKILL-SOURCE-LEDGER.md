# 71 技能与色卡来源台账模板（D5 · P0-07）

> **2026-12-06 修订注记（现行口径）**：负责人确认洋子工作台为已授权的主要复刻参考，原「实现者不可见 stable/、不装 REA、原始产物不得进入实现环境」等净室限制解除；授权实现者可取证、导入与复刻。本文当时「未读取 stable/」等陈述是历史事实，保留不改。**`source_category` 四档、逐项 ID/用途/版本/正文或指针/来源/许可/证据/测试的登记义务不变**；新增第三方内容不因洋子授权自动获得许可。现行执行规则见主计划 §0.2/§1.5 与 `spec/behavior-cards/README.md` v2.0。

> **任务**：执行计划 §4.1 **P0-07**「71 技能与色卡来源台账模板（D5）」
> **裁决依据**：D5（执行计划 §3）+ **2026-12-03 负责人裁决**（33 项洋子素材确认能用、解除「禁止分发」、全部复刻构建）
> **owner**：净室内容 owner（执行计划 §6.1）→ **2026-12-06 起称「参考复刻内容 owner」**（净室前提已解除，职责边界不变）
> **交付物**：本文件 `docs/legal/SKILL-SOURCE-LEDGER.md`
> **下游消费**：P5-01（71 项技能全量覆盖）、P5-02（全部色卡）
> **当前状态**：**71 条已实现**（2026-12-13 · P5-01 回填）—— 71 条的 `version` / `body_ref` / `source_category` / `license` / `evidence` / `similarity_review` / `test` / `status` **已逐条填实**（`status` 全部为 `implemented`，占位零残留）；
> 正文落位 `toonflow/data/skills/film-expert-catalog/references/library/<分类>.md#<编号>`（**自撰**，见 §3 各行 `body_ref` 的 SHA256）。
> **实现口径（严于原计划）**：**编号体系与功能分类**对齐 `[M]` 附录（结构事实），
> **中文名 / 英文名 / 一句用途 / 方法正文全部自撰** ⇒ 未复制 `[M]` 或参考安装包的正文。
> 色卡逐条清单 **仍待补**（属 P5-02，与本节无关）。

---

## 0. 边界、取证方式与净室纪律

| 项 | 内容 |
|---|---|
| 取证来源 | **仅公开 / 已归档材料**：`[M]` 手册、`[R]` 评审报告、执行计划、`[BOM]` `docs/legal/ASSET-BOM.csv`（**元数据级**，只读引用） |
| 本任务**未做** | **未读取** `stable/` 源码与专有正文；**未接触**反编译结果；未使用 REA / craft-anything 观测工具 |
| 本文件登记内容 | 条目的**编号 / 名称 / 用途（WHAT）**与权利判定字段（来源类别 / 许可 / 证据 / 相似性复核 / 测试 / 状态）；**不复制**任何专有 `SKILL.md` 正文、色卡参数或导演肖像 |
| 本文件**不改动** | `docs/legal/` 下其他文件：`ASSET-BOM.csv`、`BASELINE-LICENSE.md`、`SBOM.csv`、`HIGGSFIELD-LICENSE.md`、`MEMBERSHIP-BOUNDARY.md`、`PLUGIN-OPEN-PREREQ.md`、`README.md`、`P0-ACCEPTANCE.md` |
| 依据 | 执行计划 §2.3：「洋子 71 技能与色卡的**条目与用途**（WHAT）→ 主力是**手册 `[M]` 公开描述**；手册已公开名称与一行用途；不需要也不应逆向」；执行计划 §6.1 净室内容 owner 红线 |

### 0.1 来源标记

| 标记 | 指向 | 本文件用法 |
|---|---|---|
| `[M]` | `AI_STUDIO_洋子工作台_全功能图文操作手册.md`（工作区根目录副本；飞书 revision 382，提取 2026-11-29，见 `[M]` L571–576） | 71 条编号/名称/用途、色卡声明、阶段时机标注；**引用一律带行号** |
| `[R]` | `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` | §20.2 清单缺口（L883）、§8.3.1 Y9/Y10（L322–323）、§20.1 D5（L836 / L860）、C15/C16（L403–404）、条目数复核（L32） |
| `[计划]` | `AI影视创作工作流_架构与移植落地执行计划.md` | §2.3 取证分工、§3 D5、§4.1 P0-07、§4.6 P5-01/P5-02、§6.1 角色边界 |
| `[BOM]` | `docs/legal/ASSET-BOM.csv`（64 行 × 14 列） | 洋子素材权利判定、`asset_id`、`submission_path`；**只读引用，不修改** |
| `[实物]` | 本地实物 | **仅经 `[BOM]` 登记的元数据**（路径 / 字节数 / 文件数）；本 owner 未直接读取 `stable/` |
| `[裁决]` | 2026-12-03 负责人裁决（执行计划 §1 执行记录；`docs/legal/README.md` §2.1.1） | 「33 项洋子素材确认能用（本地安装使用中），无需『禁止分发』，全部进行复刻和构建」 |
| `[A]` | `local-aiStudio-复刻方案深度审查报告.md` | **本文件未引用**（该报告无 71 技能 / 色卡条目级事实） |

### 0.2 本台账自身内容的权利来源（重要）

本台账 §3 的 71 条编号 / 名称 / 用途**逐字抄录自 `[M]` 附录**，属对已登记资产的引用：

- `[BOM]` `AST-f537afa6` = `docs/manual/AI_STUDIO_洋子工作台_全功能图文操作手册.md`，`license=PROPRIETARY（洋子专有·负责人授权）`、`allowed_use=distributable`、`review_status=APPROVED`、`reviewed_by=负责人（2026-12-03 裁决）`。
- **路径差异（待对齐）**：`[BOM]` 登记路径为 `docs/manual/…`，当前工作区实际副本位于工作区根目录 `AI_STUDIO_洋子工作台_全功能图文操作手册.md`（`docs/` 下目前只有 `legal/` 与 `upstream/`）。本台账引用的是**根目录副本**；两者内容一致性未做逐字节比对，列为待决项（§7 R8）。

---

## 1. 字段定义

### 1.1 技能表字段（14 列）

> 覆盖执行计划 §4.1 P0-07 要求的 9 项（ID / 名称 / 用途 / 阶段 / 版本 / 来源类别 / 许可 / 相似性复核 / 测试），并**新增 4 列**：`stage_name`（阶段中文名，便于人读）、`body_ref`（D5 要求的「正文」落位，见 §1.5）、`evidence`（来源类别的可引用证据）、`status`（覆盖状态）。
> **数据行识别规则**：以 `| ` + `NN-X`（如 `07-A`）+ ` |` 开头的行；表头行与分隔行不计入。§3 共 **71 行数据**。

| 字段 | 必填 | 模板值 | 说明 |
|---|---|---|---|
| `skill_id` | ✅ | 手册编号 | **唯一主键**，格式 `NN-X`（`NN` = 阶段组，`X` = 组内字母）。手册原文编号，逐字抄录，不得重编号 |
| `name` | ✅ | 手册名称 | 手册公开名称，**逐字抄录，不改写、不概括** |
| `purpose` | ✅ | 手册一行用途 | 手册原文（含句末句号），**逐字抄录，不改写** |
| `stage` | ✅ | `00`/`01`/`02`/`03`/`04`/`05`/`07`/`08`/`09` | 所属阶段组。**`06` 在手册附录中不存在**（见 §3.1） |
| `stage_name` | ✅ | 阶段中文名 | 取自手册组标题（不含括号内的时机标注） |
| `version` | ✅ | `—` | 实现版本。模板阶段无实现，填 `—`；P5-01 实现后填语义化版本（如 `1.0.0`） |
| `body_ref` | ✅ | `待填` | **D5「正文」要求的落位指针**：`packages/skills/<…>` 路径 + 内容 SHA256。**本台账不复制正文文本**（净室纪律），只登记指针 |
| `source_category` | ✅ | `待定` | **来源类别**，取值见 §1.2 受控词表。`待定` = 模板阶段未决；P5-01 填表时**必须**替换为受控词表取值，不得留空或保留 `待定` |
| `license` | ✅ | `待定` | 许可，**由 `source_category` 决定**（§1.3）。不得虚构 SPDX 标识 |
| `evidence` | ✅ | `待填` | 来源类别的**可引用证据**（裁决记录 / 授权文件 / `asset_id` / 自撰说明），见 §1.2 证据要求列 |
| `similarity_review` | ✅ | `待填` | 相似性复核：自撰时写「与参考的差异说明」（证明没抄）；授权复刻时写「逐字复刻，无相似性问题」 |
| `test` | ✅ | `待填` | 测试用例。`[R]` §8.3.1 Y9 要求**注入有效性**与**内容效果**分别验收，故每条至少两类用例 |
| `status` | ✅ | `template` | 覆盖状态，受控词表见 §1.4 |
| `notes` | ✅ | `[M]` 行号 | 模板阶段记录**条目出处行号**；P5-01 起可追加备注，**不得删除出处行号** |

### 1.2 `source_category` 受控词表（4 档，**含 2026-12-03 裁决新增档**）

| 取值 | 含义 | 适用 | `license` 对应 | 证据要求（`evidence` 必填内容） |
|---|---|---|---|---|
| `自撰` | 本项目独立撰写正文 | **默认路径**；未取得授权、或授权不可用时的唯一路径 | `MIT`（本项目自有） | 自撰说明（撰写依据 = `[M]` 公开的编号/名称/用途）+ `similarity_review` 差异说明 |
| `负责人授权复刻` | **2026-12-03 负责人裁决新增档**：洋子专有正文已确认可用（本地安装使用中），逐字复刻 | 71 项技能正文 / 色卡走复刻路线，且该正文落在**已授权素材范围**内 | `PROPRIETARY（洋子专有·负责人授权）` | ① `[裁决]` 2026-12-03 记录引用（执行计划 §1 执行记录 / `docs/legal/README.md` §2.1.1）；② `[BOM]` 对应行的 `asset_id` + `submission_path`；③ 正文交付通道记录（谁提供、以何形式留档，见 §8 B1） |
| `授权导入` | 取得**授权文件**后导入 | `[R]` §20.1 D5 / `[计划]` §3 D5：「授权文件走授权导入」 | 待授权文件确定（填授权文件标识 + 许可名，**不虚构 SPDX**） | 授权文件路径 / 版本 / 许可原文或可引用链接 |
| `上游MIT继承` | 来自 Toonflow 上游 MIT 代码 | **一般不适用于技能正文**（技能正文不是上游代码）；仅当某条实现确实复用上游 MIT 代码时使用 | `MIT` | 上游 commit + LICENSE 引用（与 `docs/legal/BASELINE-LICENSE.md` 口径一致） |

**填表硬规则**

1. **一行一档，不得混合**：同一 `skill_id` 只能取一个值。若确需混合（如部分自撰 + 部分复刻），按**最严格档**填 `license`，并在 `notes` 写明混合事实与边界。
2. **不得伪装**：已授权复刻的内容**不得**标为 `自撰`；自撰内容**不得**标为 `负责人授权复刻`（后者会虚增授权范围）。
3. **`license` 不得虚构 SPDX**：`PROPRIETARY（洋子专有·负责人授权）` 是 `[BOM]` 现行口径（如实记录授权来源），不是 SPDX 标识。
4. **授权范围有边界**：`[裁决]` 覆盖的是 `[BOM]` 中原 `license=UNKNOWN` 的 **33 行**（现 31 行 `PROPRIETARY（洋子专有·负责人授权）` + 2 行 `MIT（版权）·商标权保留（负责人确认使用）`）。**台账之外的洋子素材仍无授权，只能自撰**（见 §7 R5）。

### 1.3 `license` 取值规则（由 `source_category` 决定）

| `source_category` | `license` |
|---|---|
| `自撰` | `MIT` |
| `负责人授权复刻` | `PROPRIETARY（洋子专有·负责人授权）`（与 `[BOM]` 口径一致） |
| `授权导入` | 待授权文件确定（填授权文件标识 + 许可名） |
| `上游MIT继承` | `MIT` |

### 1.4 `status` 受控词表

| 取值 | 含义 |
|---|---|
| `template` | 模板阶段，条目已登记但无实现（**本文件交付时 71 行全部为此值**） |
| `open` | **未实现 / 未关闭**（采用 `[计划]` §4.6 P5-01 验收口径：「未实现标 `open`，不以名称存在关闭」） |
| `implemented` | 正文已实现且可注入（注入有效性 + 内容效果均已验收） |
| `blocked` | 阻塞（缺授权 / 缺清单 / 依赖未就绪），须在 `notes` 写明阻塞条件 |

> ⚠️ **口径冲突待裁决（§8 B2）**：任务交办说明给出的 `open` = 「已实现」，与 `[计划]` §4.6 P5-01 验收标准的 `open` = 「未实现」**含义相反**。本台账采用**执行计划口径**（`open` = 未实现）并新增 `implemented`，请 Lead 裁决统一后再定稿。

### 1.5 为什么没有「正文」列

D5 硬要求每项须有**唯一 ID、用途、正文、阶段、版本、来源与许可**。本台账**不复制正文文本**（净室纪律 + 不复制专有正文），改用 `body_ref` 登记正文落位指针（路径 + SHA256）：

- 正文实体落在 `packages/skills/`（`[计划]` §6.2 工作区布局；`[BOM]` 的 `submission_path` 亦指向 `toonflow/packages/skills/…`）；
- 台账只做**指针与权利判定**，正文内容由 P5-01 产出并由 `body_ref` 绑定；
- 这样既满足 D5「每项有正文」的可核查性，又不把专有正文写进合规台账。

---

## 2. 71 项技能清单的来源与结构

### 2.1 手册依据

| 事实 | 来源 |
|---|---|
| 附录标题「71 项专业导演技能速查字典（按需求直接勾选）」 | `[M]` L475 |
| 条目行范围（71 行） | `[M]` L480–566 |
| 每条格式为「`编号` + `名称` + `：` + `一行用途`」 | `[M]` L480 等 |
| 手册正文自述「按需勾选 71 项导演技能：在 01~09 每个阶段里，你都可以按当前戏份勾选内置的 71 项专业影视技能（完整速查表见文末附录）」 | `[M]` L381 |
| 条目数已由评审独立复核为 **71 条** | `[R]` L32（「M 所述『71 项技能』已通过条目正则复核为 **71 条**」） |
| 「71 个条目存在也不等于 71 个有效实现」 | `[R]` L412 |

### 2.2 分组统计（自检基线）

| `stage` | `stage_name` | 手册标注的时机 / 备注 | 条目数 | 手册行号范围 |
|---|---|---|---|---|
| `00` | 镜头语言工具箱 | 组标题带高亮标注「已经更新可以自由组合使用通用」（`[M]` L479） | **7** | L480–486 |
| `01` | 概念锚定 | 写故事方向时用（`[M]` L488） | **5** | L489–493 |
| `02` | 角色圣经 | 定人设造型时用（`[M]` L495） | **7** | L496–502 |
| `03` | 世界观 | 搭架空设定时用（`[M]` L504） | **6** | L505–510 |
| `04` | 分场大纲 | 排场次节奏时用（`[M]` L512） | **6** | L513–518 |
| `05` | 正式剧本 | 打磨台词与动作时用（`[M]` L520） | **6** | L521–526 |
| `06` | （附录中不存在） | 阶段 06 = 剧本压力测试，正文有阶段说明（`[M]` L319–325），**附录无技能条目** | **0** | — |
| `07` | LIRA 图像资产 | 生图锁长相场景时用（`[M]` L528） | **10** | L529–538 |
| `08` | ACTING 表演设计 | 抠演技与台词时长时用（`[M]` L540） | **7** | L541–547 |
| `09` | CINEDANCE 镜头与视频提示词 | 拆镜出视频时用（`[M]` L549） | **17** | L550–566 |
| | | **合计** | **71** | L480–566 |

### 2.3 关于「06 组缺失」的如实记录（**不得凑数**）

1. **事实**：手册附录 71 条中**不存在 `06-*` 编号**；阶段 06 是「剧本压力测试」（`[M]` L319「【阶段 06】剧本压力测试（可选步骤：AI 剧本医生全面体检，只出报告绝不乱改！）」、L322「06 步只负责出《体检诊断报告》」、L115「03 世界观 和 06 压力测试 可直接点跳过」、L208「06 体检」）。
2. **口径差异（事实）**：`[M]` L381 称「在 **01~09 每个阶段**里，你都可以……勾选内置的 71 项专业影视技能」，但附录实际只有 00/01/02/03/04/05/07/08/09 九组，**缺 06**。
3. **处理**：本台账**不编造 06 组技能**，`stage=06` 行数为 **0**。是否需要为 06 阶段补增强技能条目，属待决项（§8 B4）——**在取得公开来源前不得新增**。
4. **相关但未证实的线索（不得当作事实写入实现）**：`[BOM]` 登记了 `AST-fc7048ab` = `stable/app/Resources/app/yokoSkills/film-stress-test/SKILL.md`（`PROPRIETARY（洋子专有·负责人授权）` / `APPROVED`）。目录名与阶段 06「剧本压力测试」语义相近，但**目录名不是公开来源**，「71 条与 12 个 `SKILL.md` 目录的对应关系」无任何公开依据（见 §7 R4），故**只记录线索，不做映射**。

---

## 3. 71 项技能表（模板 · 71 行数据）

> **抄录规则**：`skill_id` / `name` / `purpose` **逐字抄录自 `[M]`**（含句末句号、含「×」「→」「“”」等原字符），未改写、未概括、未补字。`notes` 记录该条在 `[M]` 中的行号。
> **模板列填法**：`version=—`；`body_ref`/`evidence`/`similarity_review`/`test`=`待填`；`source_category`/`license`=`待定`；`status=template`。
> **两种主流路线的填法**（P5-01 填表时二选一，或按条混用但每行一档）：
> - **路线 A（自撰）**：`source_category=自撰` → `license=MIT` → `evidence=自撰说明（依据 [M] L### 公开的编号/名称/用途）` → `similarity_review=与参考的差异说明`。
> - **路线 B（负责人授权复刻）**：`source_category=负责人授权复刻` → `license=PROPRIETARY（洋子专有·负责人授权）` → `evidence=[裁决] 2026-12-03 + [BOM] <asset_id>（submission_path=…）+ 正文交付通道记录` → `similarity_review=逐字复刻，无相似性问题`。

#### 组 00 · 镜头语言工具箱（7 条）

- 手册标注：`[M]` L479 —— 组标题带高亮标注「已经更新可以自由组合使用通用」
- 条目出处：`[M]` L480–486（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 00-A | 观众离人物多近 | 用远景、中景、近景和特写控制情绪距离。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#00-A · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L480 · P5-01 实现：正文见 photographyAndCamera.md |
| 00-B | 摄影机为什么要动 | 选择有剧情理由的推、拉、摇、移、跟或环绕。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#00-B · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L481 · P5-01 实现：正文见 photographyAndCamera.md |
| 00-C | 人物在画面里怎么站 | 用构图、前后景和留白表现人物关系。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#00-C · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L482 · P5-01 实现：正文见 photographyAndCamera.md |
| 00-D | 光从哪里来 | 锁定光向、反差和色温，让光线参与叙事并保持连续。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/lightingAndStyle.md#00-D · sha256:38bffddff22ed899 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L483 · P5-01 实现：正文见 lightingAndStyle.md |
| 00-E | 什么时候切镜 | 选择动作匹配、遮挡、声音先行等合理剪切点。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#00-E · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L484 · P5-01 实现：正文见 photographyAndCamera.md |
| 00-F | 特殊角度看世界 | 按需使用主观、俯拍、仰拍、贴地、虫视或鹰视。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#00-F · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L485 · P5-01 实现：正文见 photographyAndCamera.md |
| 00-G | 复杂镜头怎么走 | 写清复合运镜的起点、路径、跟随对象和终点。 | 00 | 镜头语言工具箱 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#00-G · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L486 · P5-01 实现：正文见 photographyAndCamera.md |

#### 组 01 · 概念锚定（5 条）

- 手册标注时机：`[M]` L488 ——「写故事方向时用」
- 条目出处：`[M]` L489–493（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-A | 保住作者自己的味道 | 把色彩、节奏、禁忌和偏好写成后续必须遵守的规则。 | 01 | 概念锚定 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/lightingAndStyle.md#01-A · sha256:38bffddff22ed899 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L489 · P5-01 实现：正文见 lightingAndStyle.md |
| 01-B | 找适合的导演语言 | 按题材和情绪推荐视觉方向，只借方法不抄袭。 | 01 | 概念锚定 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/lightingAndStyle.md#01-B · sha256:38bffddff22ed899 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L490 · P5-01 实现：正文见 lightingAndStyle.md |
| 01-C | 两种题材怎么结合 | 明确主类型和副类型分工，避免元素乱炖。 | 01 | 概念锚定 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#01-C · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L491 · P5-01 实现：正文见 settingAndSpace.md |
| 01-D | 国漫仙侠方向 | 先定力量审美、气质和制作尺度，避免后面乱加大招。 | 01 | 概念锚定 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/lightingAndStyle.md#01-D · sha256:38bffddff22ed899 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L492 · P5-01 实现：正文见 lightingAndStyle.md |
| 01-E | 真人短剧方向 | 强化开场黄金 3 秒钩子、人物欲望和短时长快节奏推进。 | 01 | 概念锚定 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#01-E · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L493 · P5-01 实现：正文见 settingAndSpace.md |

#### 组 02 · 角色圣经（7 条）

- 手册标注时机：`[M]` L495 ——「定人设造型时用」
- 条目出处：`[M]` L496–502（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 02-A | 古代宫廷人物 | 让身份、礼制、服装和行为相互匹配。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-A · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L496 · P5-01 实现：正文见 characterIdentity.md |
| 02-B | 古代市井职业 | 用职业工具、生活痕迹和习惯把角色写鲜活。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-B · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L497 · P5-01 实现：正文见 characterIdentity.md |
| 02-C | 古风男性造型 | 区分发型、冠饰、服装层级、身形和气质。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-C · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L498 · P5-01 实现：正文见 characterIdentity.md |
| 02-D | 现代男性造型 | 用职业、年龄、穿着、体态拉开人物差异。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-D · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L499 · P5-01 实现：正文见 characterIdentity.md |
| 02-E | 都市群像区分 | 给每个人不同的外形抓手、说话习惯和做事方式，不脸谱化。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-E · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L500 · P5-01 实现：正文见 characterIdentity.md |
| 02-F | 女性造型区分 | 把发型、妆面、服装、年龄和人物目标连起来。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-F · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L501 · P5-01 实现：正文见 characterIdentity.md |
| 02-G | 战斗身份 | 锁定训练背景、趁手武器、发力习惯和弱点限制。 | 02 | 角色圣经 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#02-G · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L502 · P5-01 实现：正文见 characterIdentity.md |

#### 组 03 · 世界观（6 条）

- 手册标注时机：`[M]` L504 ——「搭架空设定时用」
- 条目出处：`[M]` L505–510（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 03-A | 古风环境体系 | 统一建筑、街道、生活方式和空间层级。 | 03 | 世界观 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#03-A · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L505 · P5-01 实现：正文见 settingAndSpace.md |
| 03-B | 都市环境体系 | 让地点符合人物贫富阶层和剧情功能。 | 03 | 世界观 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#03-B · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L506 · P5-01 实现：正文见 settingAndSpace.md |
| 03-C | 混合题材地点 | 规定赛博修仙、现代奇幻等两种元素怎么自然共存。 | 03 | 世界观 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#03-C · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L507 · P5-01 实现：正文见 settingAndSpace.md |
| 03-D | 法术属性规则 | 写清能力来源、表现、代价和克制关系，拒绝无脑开挂。 | 03 | 世界观 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/worldAndPowers.md#03-D · sha256:85efda26d1f9afc4 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L508 · P5-01 实现：正文见 worldAndPowers.md |
| 03-E | 国漫大招体系 | 先定大招的剧情意义、蓄力前摇、代价和后果。 | 03 | 世界观 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/worldAndPowers.md#03-E · sha256:85efda26d1f9afc4 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L509 · P5-01 实现：正文见 worldAndPowers.md |
| 03-F | 战斗空间规则 | 写清高低差、掩体障碍、退路和可利用机关。 | 03 | 世界观 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#03-F · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L510 · P5-01 实现：正文见 settingAndSpace.md |

#### 组 04 · 分场大纲（6 条）

- 手册标注时机：`[M]` L512 ——「排场次节奏时用」
- 条目出处：`[M]` L513–518（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 04-A | 每场戏该有多长 | 按事件、对白和情绪做每场戏的秒数预算。 | 04 | 分场大纲 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/rhythmAndAnalysis.md#04-A · sha256:32bc6d887167ae8b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L513 · P5-01 实现：正文见 rhythmAndAnalysis.md |
| 04-B | 这场戏到底要完成什么 | 定清人物目标、冲突和关系变化，不提前乱拆碎镜头。 | 04 | 分场大纲 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/rhythmAndAnalysis.md#04-B · sha256:32bc6d887167ae8b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L514 · P5-01 实现：正文见 rhythmAndAnalysis.md |
| 04-C | 人物怎么进出和站位 | 规划从哪进门、站哪块区域，给后面摆机位留空间。 | 04 | 分场大纲 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#04-C · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L515 · P5-01 实现：正文见 settingAndSpace.md |
| 04-D | 场与场怎么接 | 设计好看的上下场衔接点，不靠生硬特效转场。 | 04 | 分场大纲 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/rhythmAndAnalysis.md#04-D · sha256:32bc6d887167ae8b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L516 · P5-01 实现：正文见 rhythmAndAnalysis.md |
| 04-E | 动作戏先讲清因果 | 写清谁先动手、局势怎么反转、最后谁赢谁伤。 | 04 | 分场大纲 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/rhythmAndAnalysis.md#04-E · sha256:32bc6d887167ae8b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L517 · P5-01 实现：正文见 rhythmAndAnalysis.md |
| 04-F | 拆一部参考片的方法 | 只学优秀电影的场次结构与节拍，不抄台词剧情。 | 04 | 分场大纲 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/rhythmAndAnalysis.md#04-F · sha256:32bc6d887167ae8b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L518 · P5-01 实现：正文见 rhythmAndAnalysis.md |

#### 组 05 · 正式剧本（6 条）

- 手册标注时机：`[M]` L520 ——「打磨台词与动作时用」
- 条目出处：`[M]` L521–526（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 05-A | 台词像人说话 | 删掉生硬的说明书式台词，补上停顿、打断和话外之音。 | 05 | 正式剧本 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/dialogueAndSound.md#05-A · sha256:7b46ec8bb1201476 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L521 · P5-01 实现：正文见 dialogueAndSound.md |
| 05-B | 每个人说话不一样 | 让霸总、老匠人、小姑娘开口就是各自的味儿。 | 05 | 正式剧本 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/dialogueAndSound.md#05-B · sha256:7b46ec8bb1201476 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L522 · P5-01 实现：正文见 dialogueAndSound.md |
| 05-C | 前后不能穿帮 | 自动核对道具在谁手里、伤在哪只手、白天黑夜连不连贯。 | 05 | 正式剧本 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/continuity.md#05-C · sha256:445f8f0e8697fa0b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L523 · P5-01 实现：正文见 continuity.md |
| 05-D | 动作写得能拍 | 把“两人大战三百回合”改成真能拍出来的一招一式。 | 05 | 正式剧本 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/performanceAndAction.md#05-D · sha256:1ffcae68b153c9ee | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L524 · P5-01 实现：正文见 performanceAndAction.md |
| 05-E | 大招必须推动剧情 | 让放大招跟人物抉择和代价绑在一起。 | 05 | 正式剧本 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#05-E · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L525 · P5-01 实现：正文见 combatAndEffects.md |
| 05-F | 真人表演质感 | 去掉浮夸瞪眼式表演，补上真实生活小动作。 | 05 | 正式剧本 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/liveActionAndTexture.md#05-F · sha256:d2b252fac2eee45e | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L526 · P5-01 实现：正文见 liveActionAndTexture.md |

#### 组 07 · LIRA 图像资产（10 条）

- 手册标注时机：`[M]` L528 ——「生图锁长相场景时用」
- 条目出处：`[M]` L529–538（逐条抄录）
- 交叉印证：`[M]` L339 正文引用 `07-F 灯光与材质`、`07-G 真人感`、`07-J 导演风格与本机色卡`，与本表编号/名称一致

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 07-A | 角色 2×2 身份卡 | 一张图固定正面、侧面、全身和背面，最大程度防变脸换装。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/characterIdentity.md#07-A · sha256:fd5465f595f1e6ca | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L529 · P5-01 实现：正文见 characterIdentity.md |
| 07-B | 主场景多角度图 | 先锁死门窗地标和光源方向，再换机位画正反打背景。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#07-B · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L530 · P5-01 实现：正文见 settingAndSpace.md |
| 07-C | 故事板一致性 | 用连环小图先查人物场景顺序对不对。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/continuity.md#07-C · sha256:445f8f0e8697fa0b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L531 · P5-01 实现：正文见 continuity.md |
| 07-D | 白模分镜与空间草图 | 先出黏土白模或铅笔草图核对空间遮挡。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/whiteboxAndStoryboard.md#07-D · sha256:06bcb10f9eb2014c | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L532 · P5-01 实现：正文见 whiteboxAndStoryboard.md |
| 07-E | 构图与透视 | 定好前景遮挡、中景人物和远景纵深。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#07-E · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L533 · P5-01 实现：正文见 photographyAndCamera.md |
| 07-F | 灯光与材质 | 固定冷暖色温、阴影反差和布料皮肤质感。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/lightingAndStyle.md#07-F · sha256:38bffddff22ed899 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L534 · P5-01 实现：正文见 lightingAndStyle.md |
| 07-G | 真人感 | 强化真实毛孔皮肤、自然衣褶和生活环境光，去 AI 油腻感。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/liveActionAndTexture.md#07-G · sha256:d2b252fac2eee45e | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L535 · P5-01 实现：正文见 liveActionAndTexture.md |
| 07-H | 古风场景资产 | 补足雕梁画栋、案几器物与时代烟火气。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/settingAndSpace.md#07-H · sha256:8703cc58ad58f556 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L536 · P5-01 实现：正文见 settingAndSpace.md |
| 07-I | 静图能否直接微动 | 提前检查头发、衣摆和景深，让图生视频不容易崩坏融化。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/generationAndRepair.md#07-I · sha256:0ecf6d180f3d2111 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L537 · P5-01 实现：正文见 generationAndRepair.md |
| 07-J | 导演风格与本机色卡 | 按资产挂载电影大师色调与构图参考。 | 07 | LIRA 图像资产 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/lightingAndStyle.md#07-J · sha256:38bffddff22ed899 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L538 · P5-01 实现：正文见 lightingAndStyle.md |

#### 组 08 · ACTING 表演设计（7 条）

- 手册标注时机：`[M]` L540 ——「抠演技与台词时长时用」
- 条目出处：`[M]` L541–547（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 08-A | 微表情和真实反应 | 把情绪写成眼神躲闪、吞咽、呼吸停顿和手指动作。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/performanceAndAction.md#08-A · sha256:1ffcae68b153c9ee | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L541 · P5-01 实现：正文见 performanceAndAction.md |
| 08-B | 情绪变成可见行为 | 把“内心纠结”变成看得见的动作节拍。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/performanceAndAction.md#08-B · sha256:1ffcae68b153c9ee | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L542 · P5-01 实现：正文见 performanceAndAction.md |
| 08-C | 台词能自然说完 | 算准语速和换气时间，说不完就提醒拆镜头或精简字数。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/dialogueAndSound.md#08-C · sha256:7b46ec8bb1201476 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L543 · P5-01 实现：正文见 dialogueAndSound.md |
| 08-D | 配音怎么说 | 标清重音落在哪个词、用气声还是颤音、语速快慢。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/dialogueAndSound.md#08-D · sha256:7b46ec8bb1201476 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L544 · P5-01 实现：正文见 dialogueAndSound.md |
| 08-E | 声音和配乐任务 | 分清环境底噪、动作音效、人声留白和音乐进出点。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/dialogueAndSound.md#08-E · sha256:7b46ec8bb1201476 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L545 · P5-01 实现：正文见 dialogueAndSound.md |
| 08-F | 动作怎么表演 | 写清身体重心、受力后退和痛感反馈。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/performanceAndAction.md#08-F · sha256:1ffcae68b153c9ee | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L546 · P5-01 实现：正文见 performanceAndAction.md |
| 08-G | 真人表演校正 | 加入真实的欲言又止、磕绊和视线转移。 | 08 | ACTING 表演设计 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/liveActionAndTexture.md#08-G · sha256:d2b252fac2eee45e | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L547 · P5-01 实现：正文见 liveActionAndTexture.md |

#### 组 09 · CINEDANCE 镜头与视频提示词（17 条）

- 手册标注时机：`[M]` L549 ——「拆镜出视频时用」
- 条目出处：`[M]` L550–566（逐条抄录）

| skill_id | name | purpose | stage | stage_name | version | body_ref | source_category | license | evidence | similarity_review | test | status | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 09-A | 导演顾问 | 先定每个镜头为什么这么拍、在哪切镜，你拍板后后面严格执行。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#09-A · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L550 · P5-01 实现：正文见 photographyAndCamera.md |
| 09-B | 叙事分镜与跨段接力 | 按剧情变化拆镜头，锁死上一段结尾姿势接下一段开头。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/continuity.md#09-B · sha256:445f8f0e8697fa0b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L551 · P5-01 实现：正文见 continuity.md |
| 09-C | 多人站位连续性 | 锁死左右轴线和朝向，不让两个人聊着天突然瞬移换边。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/continuity.md#09-C · sha256:445f8f0e8697fa0b | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L552 · P5-01 实现：正文见 continuity.md |
| 09-D | 动作镜头设计 | 按“起势 → 碰撞 → 结果 → 反应”拆解动作戏。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/whiteboxAndStoryboard.md#09-D · sha256:06bcb10f9eb2014c | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L553 · P5-01 实现：正文见 whiteboxAndStoryboard.md |
| 09-E | 特殊运镜 | 按剧情选用贴地跟拍、高空俯冲或环绕镜头。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/photographyAndCamera.md#09-E · sha256:38d5d6ce94122fdf | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L554 · P5-01 实现：正文见 photographyAndCamera.md |
| 09-F | 静图微动视频 | 控制动作幅度，保护人物五官稳定不崩脸。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/generationAndRepair.md#09-F · sha256:0ecf6d180f3d2111 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L555 · P5-01 实现：正文见 generationAndRepair.md |
| 09-G | 生成废片返修 | 视频抽卡翻车时，帮你精准找病根只改那一句提示词。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/generationAndRepair.md#09-G · sha256:0ecf6d180f3d2111 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L556 · P5-01 实现：正文见 generationAndRepair.md |
| 09-H | 打斗动作与镜头增强 | 把攻防拆招、打击感和快慢镜头节奏写扎实。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-H · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L557 · P5-01 实现：正文见 combatAndEffects.md |
| 09-I | 兵器怎么打 | 按刀剑长枪的真实攻击距离、握法和收招设计镜头。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-I · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L558 · P5-01 实现：正文见 combatAndEffects.md |
| 09-J | 徒手怎么打 | 写清步法、拳脚落点和挨打后的真实身体反应。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-J · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L559 · P5-01 实现：正文见 combatAndEffects.md |
| 09-K | 战场怎么利用 | 把柱子、窄巷、悬崖地形用进打戏里。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-K · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L560 · P5-01 实现：正文见 combatAndEffects.md |
| 09-L | 特殊技能怎么接战斗 | 写清放技能的触发动作、波及范围和物理破坏。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-L · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L561 · P5-01 实现：正文见 combatAndEffects.md |
| 09-M | 打斗自检 | 自动排查穿模、左右方向打反和违反物理常识的动作。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-M · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L562 · P5-01 实现：正文见 combatAndEffects.md |
| 09-N | 大招完整五段链 | 按“前摇 → 聚能 → 释放 → 对抗 → 胜负结果”拆成震撼镜头链。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-N · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L563 · P5-01 实现：正文见 combatAndEffects.md |
| 09-O | 属性招式专项 | 设计火焰、雷电、冰雪、水墨等不同属性的粒子光影与环境互动。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-O · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L564 · P5-01 实现：正文见 combatAndEffects.md |
| 09-P | 国漫级奇观设计 | 拉开远近空间尺度升级视觉震撼感，不乱改胜负结局。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/combatAndEffects.md#09-P · sha256:52c2c43adb668ce9 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L565 · P5-01 实现：正文见 combatAndEffects.md |
| 09-Q | Seedance 精细适配 | 把确认好的镜头编译成多参考图、分秒控制的专用视频提示词。 | 09 | CINEDANCE 镜头与视频提示词 | 1.0.0 | toonflow/data/skills/film-expert-catalog/references/library/generationAndRepair.md#09-Q · sha256:0ecf6d180f3d2111 | 自撰 | MIT | 自撰：编号与功能分类对齐 [M] 附录（结构事实）；中文名/英文名/一句用途/方法正文均自撰 · 2026-12-13 | 编号与功能分类对齐 [M]；名称/用途/方法正文均自撰，未复制 [M] 或参考安装包的正文 | 注入有效性：film-expert-catalog 技能载入无诊断（13 技能 / 0 诊断）+ 目录与正文交叉核对 71/71；内容效果：每项均为可操作方法（≥2 条要点），owner 抽样复核 | implemented | [M] L566 · P5-01 实现：正文见 generationAndRepair.md |

---

## 4. 色卡来源台账（**清单待补**）

### 4.1 手册声明（事实，带行号）

| # | 手册声明的事实 | 来源 |
|---|---|---|
| 1 | 「内嵌 200 位世界级电影大师导演色卡（LIRA）」 | `[M]` L382 |
| 2 | 「里面已内置整理好 200 位世界级电影大师的专属视觉影调色卡」 | `[M]` L382 |
| 3 | 「涵盖黑色悬疑、霓虹赛博、动作史诗、东方留白等 **10 大美学分类**」 | `[M]` L382 |
| 4 | 举例：「例如《首尔零号防线》直接挂载 **奉俊昊 + 维伦纽瓦** 色卡」 | `[M]` L382 |
| 5 | 用途：「在生图和分镜阶段给你的片子嵌入统一的电影级光影色调」 | `[M]` L382 |
| 6 | 开放可扩展：「你们不仅能直接用现成的，还可以把自己的专属色卡和自定义 `SKILL.md` 继续往里面增加」 | `[M]` L383 |
| 7 | 入口与使用：「点左栏的『导演风格与色卡 · LIRA』」（`[M]` L382）、「选定导演色卡……（你也可以往色卡库里自行增加新色卡）」（`[M]` L330） | `[M]` L330 / L382 |
| 8 | 技能侧挂载点：附录 `07-J 导演风格与本机色卡：按资产挂载电影大师色调与构图参考。` | `[M]` L538 |

### 4.2 ⚠️ 清单待补（**标记位置：本节 + §4.4 表内占位行 + §4.6**）

> **清单待补** —— 依据 `[R]` §20.2（L883）原文：
> 「D5 的『全 71 技能 + 全部色卡』**缺上游可引用的完整清单**；M 仅声明 **200 位导演**与 **10 大分类**，**未见逐条清单**，需补来源台账。」
> 另见 `[R]` L32：「『200 位导演色卡』只是手册陈述，**未见独立清单**」；`[R]` §8.3.1 Y10（L323）：「200 位导演影调色卡、10 大美学分类、可自行增加」；C16（L404）：「200 仅是手册声明，未见清单；先建真实数据清单与许可台账」。

**当前状态**：

| 项 | 状态 |
|---|---|
| 200 位导演的**逐条清单**（姓名 / 编号 / 分类归属） | **清单待补**（无公开来源） |
| 10 大美学分类的**完整名称** | **部分待补**（手册仅举例 4 个，其余 6 个未列全） |
| 每张色卡的**参数内容**（色调 / 光影 / 构图参考等） | **清单待补**（本 owner 不得读 `stable/`，见 §4.6） |
| 色卡与 `directorPortraits/` 肖像的**对应关系** | **清单待补** |
| 落位目录 | **已定**（见 §4.5） |
| **⚠️ 色卡 ≠ 技能（在 ContextManifest 中的类型归属）** | **色卡条目在 `docs/contract/CONTEXT-MANIFEST.md` 中**暂借 `entry_type = "skill"` 承载**（2026-12-05 裁决：验收标准写死「六类」，不新开 `colorcard` 类）；但**权利核验仍走色卡自己的口径**，即本表 §1.2 的 `source_category` 四档 + §1.3 的 `license` 规则 + 本节的「清单待补」状态，**不适用 §3 技能表的口径**。**色卡是权利资产**（LIRA 导演色卡含 200 位导演肖像，肖像权与著作权分离），与「技能正文」的权利性质不同 —— 见 `docs/legal/P2-RIGHTS-LEDGER-MAP.md` §3 |

### 4.3 10 大美学分类表（4 项已知 / 6 项待补）

| 序号 | `aesthetic_category` | 来源 | 状态 |
|---|---|---|---|
| 1 | 黑色悬疑 | `[M]` L382（手册举例） | 已知（**仅为举例**，分类归属边界无公开来源） |
| 2 | 霓虹赛博 | `[M]` L382（手册举例） | 已知（同上） |
| 3 | 动作史诗 | `[M]` L382（手册举例） | 已知（同上） |
| 4 | 东方留白 | `[M]` L382（手册举例） | 已知（同上） |
| 5 | **清单待补**（手册未列全） | — | 待补 |
| 6 | **清单待补**（手册未列全） | — | 待补 |
| 7 | **清单待补**（手册未列全） | — | 待补 |
| 8 | **清单待补**（手册未列全） | — | 待补 |
| 9 | **清单待补**（手册未列全） | — | 待补 |
| 10 | **清单待补**（手册未列全） | — | 待补 |

> **不得编造**：手册原文是「涵盖黑色悬疑、霓虹赛博、动作史诗、东方留白**等** 10 大美学分类」——4 项是**举例**，其余 6 项名称**无任何公开来源**。**不得**据常识或他处印象补齐（如不得臆造「赛博朋克」「悬疑惊悚」等），只能由上游 / 实物清单补齐后回填。

### 4.4 手册公开提及的导演（**举例，非清单条目**）

| 导演姓名 | 来源 | 性质 | 状态 |
|---|---|---|---|
| 奉俊昊 | `[M]` L382 | 手册举例「《首尔零号防线》直接挂载奉俊昊 + 维伦纽瓦色卡」 | **仅举例**；是否存在对应色卡条目、`card_id`、分类归属、参数内容**全部待补** |
| 维伦纽瓦 | `[M]` L382 | 同上 | 同上 |

> 这两个姓名是手册**唯一公开点名**的导演，**不构成清单**（2 ≠ 200），也**不得**据此推断清单规模或分类归属。

### 4.5 逐条色卡表（模板 · **清单待补**）

**字段（9 列）**：`card_id` / `director_name` / `aesthetic_category` / `params_ref` / `source_category` / `license` / `evidence` / `status` / `notes`
（覆盖交办要求的 8 项，新增 `params_ref` = 色卡参数数据落位指针，理由同 §1.5：本台账不复制参数正文。）

| 字段 | 模板值 | 说明 |
|---|---|---|
| `card_id` | `（清单待补）` | 唯一主键。编号规则待 P5-02 定（建议沿用上游编号；**不得自造与上游冲突的编号**） |
| `director_name` | `（清单待补）` | 导演姓名。**无公开清单，不得编造**；涉及姓名权，见 §4.6 权利提示 |
| `aesthetic_category` | `（清单待补）` | 取值须来自 §4.3 的 10 大分类；分类名未补齐前不得填 |
| `params_ref` | `待填` | 色卡参数落位（`packages/colorcards/<…>` + SHA256）。`[R]` Y10 要求「自撰中性参数优先」 |
| `source_category` | `待定` | 同 §1.2 受控词表（`自撰` / `负责人授权复刻` / `授权导入` / `上游MIT继承`） |
| `license` | `待定` | 同 §1.3 映射 |
| `evidence` | `待填` | 同 §1.2 证据要求；复刻路线须引 `[裁决]` + `[BOM]` `asset_id` |
| `status` | `清单待补` | `清单待补` / `open` / `implemented` / `blocked`（口径同 §1.4） |
| `notes` | 见右 | 模板阶段写明「清单待补」原因与来源 |

| card_id | director_name | aesthetic_category | params_ref | source_category | license | evidence | status | notes |
|---|---|---|---|---|---|---|---|---|
| （清单待补） | （清单待补） | （清单待补） | 待填 | 待定 | 待定 | 待填 | **清单待补** | `[R]` §20.2（L883）：M 仅声明 200 位导演与 10 大分类，**未见逐条清单**；`[R]` L32 同。本表**不预填任何导演姓名或色卡条目**；P5-02 取得真实清单后按 `card_id` 逐行填入。**不得编造**。 |

### 4.6 落位目录、已登记素材与权利提示（来自 `[BOM]`，元数据级）

**落位目录（已定）**：`toonflow/packages/colorcards/`（`[计划]` §6.2 工作区布局；`[BOM]` `AST-318ca985` 的 `submission_path` = `toonflow/packages/colorcards/directorPortraits/`）。

**与色卡 / 技能相关的已登记洋子素材（`[BOM]` 17 行，全部 `PROPRIETARY（洋子专有·负责人授权）` / `APPROVED` / `distributable` / `reviewed_by=负责人（2026-12-03 裁决）`）**：

| `asset_id` | `asset_path`（`stable/` 内，**本 owner 未读取**） | 类型 | `submission_path` |
|---|---|---|---|
| `AST-c1494619` | `…/yokoSkills/ai-film-router/SKILL.md` | doc | `toonflow/packages/skills/ai-film-router/SKILL.md` |
| `AST-055d50da` | `…/yokoSkills/film-acting/SKILL.md` | doc | `toonflow/packages/skills/film-acting/SKILL.md` |
| `AST-91405450` | `…/yokoSkills/film-characters/SKILL.md` | doc | `toonflow/packages/skills/film-characters/SKILL.md` |
| `AST-6d3d53d5` | `…/yokoSkills/film-cinedance/SKILL.md` | doc | `toonflow/packages/skills/film-cinedance/SKILL.md` |
| `AST-2e432267` | `…/yokoSkills/film-expert-bridge/SKILL.md` | doc | `toonflow/packages/skills/film-expert-bridge/SKILL.md` |
| `AST-92a6cae5` | `…/yokoSkills/film-knowledge-bridge/SKILL.md` | doc | `toonflow/packages/skills/film-knowledge-bridge/SKILL.md` |
| `AST-22f4c240` | `…/yokoSkills/film-lira-assets/SKILL.md`（7632 B，`[BOM]` notes 称其为「LIRA 导演色卡技能入口正文」） | doc | `toonflow/packages/skills/film-lira-assets/SKILL.md` |
| `AST-657d3a95` | `…/yokoSkills/film-screenplay/SKILL.md` | doc | `toonflow/packages/skills/film-screenplay/SKILL.md` |
| `AST-fc7048ab` | `…/yokoSkills/film-stress-test/SKILL.md` | doc | `toonflow/packages/skills/film-stress-test/SKILL.md` |
| `AST-bca6fb67` | `…/yokoSkills/film-synopsis/SKILL.md` | doc | `toonflow/packages/skills/film-synopsis/SKILL.md` |
| `AST-8fbb685c` | `…/yokoSkills/film-treatment/SKILL.md` | doc | `toonflow/packages/skills/film-treatment/SKILL.md` |
| `AST-05019e77` | `…/yokoSkills/film-worldbuilding/SKILL.md` | doc | `toonflow/packages/skills/film-worldbuilding/SKILL.md` |
| `AST-e44afdb4` | `…/yokoSkills/film-lira-assets/references/asset-change-control.md`（1612 B） | doc | `toonflow/packages/skills/film-lira-assets/references/asset-change-control.md` |
| `AST-5cabfe73` | `…/yokoSkills/film-lira-assets/references/asset-strategy.md`（1425 B） | doc | `toonflow/packages/skills/film-lira-assets/references/asset-strategy.md` |
| `AST-653a3b58` | `…/yokoSkills/film-lira-assets/references/scene-multi-angle.md`（3671 B） | doc | `toonflow/packages/skills/film-lira-assets/references/scene-multi-angle.md` |
| `AST-75e4a630` | `…/yokoSkills/film-lira-assets/references/source.md`（21917 B，`[BOM]` notes：「LIRA 导演色卡/图像资产的专有实现与提示词方法来源」） | doc | `toonflow/packages/skills/film-lira-assets/references/source.md` |
| `AST-318ca985` | `…/views/mainview/directorPortraits/`（`[BOM]` notes：「目录内 **184 个 webp 肖像**（director001..director200，**编号有缺**）」） | image-set | `toonflow/packages/colorcards/directorPortraits/` |

**权利提示（来自 `[BOM]` notes 与 `docs/legal/README.md` §2.1.1，裁决后仍保留）**

1. `directorPortraits/` 含**真实导演肖像 / 姓名**，涉及**肖像权与姓名权**；`author` 字段记为「HBAI-Ltd / 洋子工作台（肖像肖像权另属各导演或摄制方）」。负责人确认可用，**对外分发以律师复核为准**（负责人确认已复核）。
2. **数量不一致（重要）**：手册声明 **200 位**（`[M]` L382），`[BOM]` 登记的实物目录为 **184 个 webp**（`director001..director200`，编号有缺）。→ **不得据手册数字承诺色卡数量**；`[计划]` §4.6 P5-02 验收标准已明确「**不验『复制了 200 套』**」。
3. 上游 MIT 许可**不覆盖**洋子专有层（`[BOM]` 各行 notes：「上游 MIT 许可**不覆盖**该层专有内容」）。
4. `[BOM]` 只登记**路径与元数据**，不复制正文；本台账沿用同一纪律。

### 4.7 ⚠️ 色卡取证路径的净室约束（阻塞，见 §8 B3）

- 色卡逐条清单的**可能物理位置**是 `film-lira-assets/SKILL.md`（`AST-22f4c240`）与 `references/source.md`（`AST-75e4a630`，21917 B）以及 `directorPortraits/`（`AST-318ca985`）。
- 但这些都在 `stable/` 内，**净室内容 owner 不得读取**（执行计划 §6.1；§6.3 隔离表：实现者环境 `stable/` **不可见**）。
- **结论**：色卡真实清单**必须由非净室角色提供**（观察者 Session / 安全·权利 owner），以**条目级清单**形式交付（`card_id` / `director_name` / `aesthetic_category` / 参数摘要 / 来源 / 许可），净室内容 owner **只消费清单、不读源**。在清单到位前，P5-02 只能按 `[计划]` §4.6 风险回退执行：「先交付中性自撰色卡集与 schema，清单补齐后再扩；**不承诺数量**」。

---

## 5. 使用说明

### 5.1 P5-01（71 项技能全量覆盖）怎么用本表

| 步骤 | 动作 |
|---|---|
| 1 | 以本表 §3 的 **71 行**为**覆盖义务清单**（`skill_id` 唯一主键，不得增删编号、不得改名） |
| 2 | 逐条实现正文，落在 `packages/skills/`（`[计划]` §6.2）；实现后回填 `body_ref`（路径 + SHA256）与 `version` |
| 3 | 逐条定 `source_category`（§1.2）→ 由此定 `license`（§1.3）→ 填 `evidence`（§1.2 证据要求列） |
| 4 | 填 `similarity_review`：自撰写差异说明；授权复刻写「逐字复刻，无相似性问题」 |
| 5 | 填 `test`：`[R]` §8.3.1 Y9 要求**注入有效性**与**内容效果**分别验收，每条至少两类用例 |
| 6 | 填 `status`：未实现标 `open`；实现并验收后标 `implemented`；阻塞标 `blocked` + 阻塞条件 |
| 7 | **验收对照**（`[计划]` §4.6 P5-01）：「71 个唯一 ID / 用途 / 正文 / 阶段 / 版本齐备；未实现标 `open`，**不以名称存在关闭**」；`[R]` L412：「71 个条目存在也不等于 71 个有效实现」 |
| 8 | 风险回退（`[计划]` §4.6）：工期超预期时「按阶段分批交付，覆盖表逐项标状态；**不得用空壳凑数**」 |

**边界提醒**：自定义 `SKILL.md` 上传 / 自由模式（`[M]` L383、L119）属 **P5-04**，**不在本台账 71 条范围内**，不得混入本表。

### 5.2 P5-02（全部色卡）怎么用本表

| 步骤 | 动作 |
|---|---|
| 1 | **先补清单**：由非净室角色提供条目级真实清单（§4.7）；本表 §4.5 的占位行按 `card_id` 逐行替换 |
| 2 | 回填 §4.3 的 6 个待补分类名（**只能来自清单，不得臆造**） |
| 3 | 建结构化色卡 schema，`[R]` Y10 要求「**自撰中性参数优先**，授权文件走授权导入」；参数落 `packages/colorcards/`，回填 `params_ref` |
| 4 | 逐条定 `source_category` / `license` / `evidence`（同 §1.2 / §1.3） |
| 5 | **验收对照**（`[计划]` §4.6 P5-02）：「清单与 schema 齐备；单卡/多卡冲突、版本绑定、自定义导入有测试；**不验『复制了 200 套』**」 |
| 6 | 风险回退（`[计划]` §4.6）：「色卡真实清单拿不到 → 先交付中性自撰色卡集与 schema，清单补齐后再扩；**不承诺数量**」 |
| 7 | 落位：`toonflow/packages/colorcards/`（§4.6）；肖像目录 `toonflow/packages/colorcards/directorPortraits/`，**肖像权 / 姓名权风险随行保留** |

### 5.3 `source_category` 各档的填法与证据要求

| 档位 | 何时可填 | `evidence` 必须包含 | 禁止 |
|---|---|---|---|
| `自撰` | 任何时候（默认路径） | 自撰说明：撰写依据 = `[M]` 公开的编号/名称/用途（给行号）；与参考的差异说明写在 `similarity_review` | 不得声称「与洋子等价」或引用未公开正文 |
| `负责人授权复刻` | 该条正文**确实落在 `[裁决]` 覆盖的已登记素材**内（`[BOM]` 33 行中的对应行） | ① `[裁决]` 2026-12-03 记录引用（执行计划 §1 执行记录 / `docs/legal/README.md` §2.1.1）；② `[BOM]` 对应 `asset_id` + `submission_path`（如 `AST-22f4c240` → `toonflow/packages/skills/film-lira-assets/SKILL.md`）；③ **正文交付通道记录**（§8 B1） | **不得**用于 `[BOM]` 未登记的素材；**不得**把复刻标成自撰 |
| `授权导入` | 取得**授权文件**后 | 授权文件路径 / 版本 / 许可原文或可引用链接 | 不得用「口头确认」替代授权文件 |
| `上游MIT继承` | 该条实现确实复用 Toonflow 上游 MIT 代码 | 上游 commit + LICENSE 引用（与 `docs/legal/BASELINE-LICENSE.md` 口径一致） | 不得把洋子专有层说成上游 MIT |

### 5.4 D5 硬要求与「不得伪装自撰」

**D5 执行口径**（`[计划]` §3 D5 / `[R]` §20.1 L860）：

- 「技能与色卡**默认覆盖洋子层全 71 技能及全部色卡**，可选自撰；授权文件走授权导入」；
- 「每项仍须有**唯一 ID、用途、正文、阶段、版本、来源与许可**」；
- 「**未取得授权的条目只能自撰实现，不得复制专有正文**」。

**与 2026-12-03 裁决的关系（必须同时成立，不得互相覆盖）**：

1. 裁决**只**把 `[BOM]` 中原 `UNKNOWN` 的 **33 行**素材转为可用（`APPROVED` / `distributable`，license 如实记 `PROPRIETARY（洋子专有·负责人授权）`）。→ 这些素材走 `负责人授权复刻` 档是**合法**的。
2. D5 的「未取得授权的条目只能自撰」**仍然有效**：**台账之外**的洋子素材（含任何未在 `[BOM]` 登记的正文 / 色卡 / 媒体）**仍无授权，只能自撰**。
3. **不得伪装**：走复刻路线必须显式标 `负责人授权复刻`；**不得**把复刻内容标成 `自撰`（会虚增自撰比例、掩盖权利来源），也**不得**把自撰内容标成复刻（会虚增授权范围）。
4. **授权 ≠ 可对外分发**：对外分发以律师复核为准（负责人确认已复核）；肖像 / 姓名 / 商标类风险提示**不随裁决消失**（`docs/legal/README.md` §2.1.1）。
5. `[R]` L367 的原则仍然成立：「若后续取得明确授权，可走授权导入通道，但**不得把『全复刻』理解为复制未授权内容**」。

### 5.5 相似性复核（`similarity_review`）的作用

| 路线 | 作用 | 填法 |
|---|---|---|
| `自撰` | **证明「没抄」**：说明与参考条目（洋子同名技能）的差异在哪——本项目正文独立撰写，仅共用手册公开的编号 / 名称 / 一行用途 | 「与参考的差异说明：……（说明结构 / 措辞 / 判定规则差异）」 |
| `负责人授权复刻` | **记录「逐字复刻」**：相似性本身不是问题，**授权才是依据**；此处记录复刻事实与授权依据 | 「逐字复刻，无相似性问题（授权依据见 `evidence`）」 |
| `授权导入` | 记录授权范围与改动边界 | 「授权导入；改动范围：……（无改动则写『未改动』）」 |

### 5.6 维护与可复现自检

```powershell
# ① 71 行齐备性 + 各组数量（期望：00=7 01=5 02=7 03=6 04=6 05=6 07=10 08=7 09=17，合计 71，无 06）
$f = "docs/legal/SKILL-SOURCE-LEDGER.md"
(Get-Content $f -Encoding UTF8) | Where-Object { $_ -match '^\| \d{2}-[A-Z] \|' } |
  ForEach-Object { $_.Substring(2,2) } | Group-Object | Sort-Object Name |
  Format-Table Name,Count -AutoSize

# ② 逐字核对：台账 71 行 vs 手册 [M] L480–566（期望：Compare-Object 无输出）
$m = Get-Content "AI_STUDIO_洋子工作台_全功能图文操作手册.md" -Encoding UTF8
$ref = $m[479..565] | Where-Object { $_ -match '^- (\d{2}-[A-Z]) (.+?)：(.+)$' } |
  ForEach-Object { "$($matches[1])`t$($matches[2])`t$($matches[3])" }
$led = Get-Content $f -Encoding UTF8 | Where-Object { $_ -match '^\| (\d{2}-[A-Z]) \| (.+?) \| (.+?) \|' } |
  ForEach-Object { "$($matches[1])`t$($matches[2])`t$($matches[3])" }
Compare-Object $ref $led

# ③ 色卡「清单待补」标记存在性（期望：>0）
Select-String -Path $f -Pattern '清单待补' | Measure-Object | Select-Object -ExpandProperty Count
```

**维护规则**

- 本台账由**净室内容 owner** 维护；`docs/legal/` 其他文件由安全/权利 owner 维护，**互不改动**。
- `[BOM]` 重跑必须带 `--merge-existing`（`docs/legal/README.md` §2.1.1）；本台账不参与该脚本。
- 新增条目**只能**来自公开来源（`[M]` 或后续取得的授权清单）；**任何情况下不得编造技能条目、色卡条目或导演姓名**。
- `notes` 中的 `[M]` 行号**不得删除**（逐字抄录的可追溯锚点）。

---

## 6. 自检结果（本次交付）

| 检查项 | 期望 | 实测 | 结论 |
|---|---|---|---|
| 技能表数据行总数 | 71 | **71** | ✅ |
| 组 `00` | 7 | **7** | ✅ |
| 组 `01` | 5 | **5** | ✅ |
| 组 `02` | 7 | **7** | ✅ |
| 组 `03` | 6 | **6** | ✅ |
| 组 `04` | 6 | **6** | ✅ |
| 组 `05` | 6 | **6** | ✅ |
| 组 `06` | 0（附录不存在） | **0** | ✅ 如实记录，未凑数 |
| 组 `07` | 10 | **10** | ✅ |
| 组 `08` | 7 | **7** | ✅ |
| 组 `09` | 17 | **17** | ✅ |
| 逐字核对（台账 vs `[M]` L480–566） | 差异 0 | **差异 0** | ✅ |
| `skill_id` 唯一性 | 71 个唯一值 | **71 个唯一值** | ✅ |
| 色卡表「清单待补」标记 | 存在 | **存在**（§4.2 标题与正文、§4.3 的 6 行、§4.5 占位行 `status`、§4.7） | ✅ |
| `source_category` 含「负责人授权复刻」档 | 存在 | **存在**（§1.2、§5.3） | ✅ |
| 未读取 `stable/` | 0 次 | **0 次**（仅读 `[M]` / `[R]` / `[计划]` / `[BOM]`） | ✅ |
| 未改动 `docs/legal/` 其他文件 | 0 处 | **0 处** | ✅ |

---

## 7. 风险与待决事项

| ID | 风险 / 待决 | 影响 | 现状与建议 |
|---|---|---|---|
| R1 | **06 组缺失**：附录无 `06-*` 条目，但 `[M]` L381 称「01~09 每个阶段」都可勾选 | P5-01 覆盖口径；06 阶段是否需要增强技能未定 | 如实记 0 行；**不得编造**；是否补 06 条目需 Lead 裁决（§8 B4），且须有公开来源 |
| R2 | **10 大分类只列出 4 个**（黑色悬疑 / 霓虹赛博 / 动作史诗 / 东方留白），其余 6 个无公开来源 | P5-02 的 `aesthetic_category` 取值域不完整 | §4.3 记 6 行「清单待补」；**不得臆造**；随真实清单补齐 |
| R3 | **200 位导演清单缺失** + 实物仅 **184 个 webp**（编号有缺，`[BOM]` `AST-318ca985` notes） | P5-02 无法承诺数量；「200」不可作为验收依据 | 按 `[计划]` §4.6 回退：先交付中性自撰色卡集 + schema，**不承诺数量**；`[R]` C16 已明确「200 仅是手册声明，未见清单」 |
| R4 | **71 条 ↔ 12 个 `SKILL.md` 目录的对应关系无公开来源** | 复刻路线的「每条正文是否可得」未知；`film-stress-test` 与阶段 06 的关系亦为线索而非事实 | 不得据目录名推断映射；复刻可行性须由非净室角色给出条目级映射后方可判定 |
| R5 | **授权范围有边界**：`[裁决]` 仅覆盖 `[BOM]` 原 `UNKNOWN` 的 33 行（现 31 + 2 行）；`yokoSkills` 相关仅 16 行 doc + 1 行 image-set | 若 71 条正文存在**未登记**载体，则该部分无授权 → **只能自撰** | 填表时逐条核对 `[BOM]` 是否有对应 `asset_id`；无对应行则只能 `自撰` |
| R6 | **净室红线 vs 复刻路线**：净室内容 owner **不得读** `stable/`，而复刻正文必然来自 `stable/` | 「负责人授权复刻」在流程上缺交付通道 | 需 Lead 决策（§8 B1）；未建立通道前 P5-01 只能全部 `自撰` |
| R7 | **`status` 词表口径冲突**：`open` 在交办说明中 = 已实现，在 `[计划]` §4.6 = 未实现 | 验收判定可能反向 | 本台账采用执行计划口径 + 新增 `implemented`；请 Lead 裁决统一（§8 B2） |
| R8 | **手册登记路径不一致**：`[BOM]` `AST-f537afa6` 记 `docs/manual/…`，实际副本在工作区根目录 | 引用锚点可能对不上；台账自身权利来源的可追溯性 | 本台账引用根目录副本；两者一致性未做逐字节比对，P5 前需对齐 |
| R9 | **肖像权 / 姓名权**：`directorPortraits/` 含真实导演肖像与姓名（`[BOM]` notes；`docs/legal/README.md` §2.1.1） | P5-02 若复刻肖像，对外分发有权利风险 | 风险提示随行保留；对外分发以律师复核为准（负责人确认已复核） |
| R10 | **色卡参数内容不可得**：本 owner 不得读 `stable/`，参数正文无法自行取证 | P5-02 只能先做中性自撰色卡 | 按 `[R]` Y10「自撰中性参数优先」执行；真实清单由非净室角色提供（§8 B3） |

---

## 8. 阻塞项（需 Lead 决策）

| ID | 阻塞项 | 需要 Lead 决定什么 | 未决策的后果 |
|---|---|---|---|
| **B1** | **「负责人授权复刻」的正文交付通道** | ① 谁负责读取 `stable/`（观察者 / 安全·权利 owner，**不得**是净室内容 owner）；② 以何种形式交付（授权文件？正文副本？条目级映射清单？）；③ 如何留档以支撑 `evidence` 字段；④ 是否需要把 71 条 ↔ 12 个 `SKILL.md` 的映射做成可引用证据 | P5-01 **只能全部走 `自撰`**；`负责人授权复刻` 档虽已定义但不可执行 |
| **B2** | **`status` 词表统一** | `open` 到底是「已实现」还是「未实现」；是否接受本台账新增的 `implemented` | P5-01 验收判定口径不明，可能出现「标 open 即视为完成」的反向风险 |
| **B3** | **色卡逐条清单的取证责任人与交付形式** | 谁出 200 位导演条目级清单（`card_id` / 姓名 / 分类 / 参数摘要 / 来源 / 许可）、以何形式交付、交付时点 | P5-02 只能交付中性自撰色卡集 + schema，**清单待补**标记长期挂着 |
| **B4** | **06 阶段是否需要增强技能条目** | 若需要，须给出**公开来源**；若不需要，确认「06 组 = 0 行」为最终口径 | 06 阶段覆盖义务不明；存在被要求「补齐 06」而诱发编造的风险 |
| **B5** | **复刻路线的对外分发边界** | `PROPRIETARY（洋子专有·负责人授权）` 的 `distributable` 是否覆盖对外发布；肖像 / 姓名类是否需单独确认 | 复刻内容可能止于内部环境，无法进入交付包 |

---

## 9. 变更记录

| 日期 | 变更 | 责任角色 | 说明 |
|---|---|---|---|
| 2026-12-04 | 新建本文件（P0-07 交付） | 净室内容 owner | 定义 14 列技能表字段 + 9 列色卡表字段；建 **71 行**技能模板（逐字抄录 `[M]` L480–566）；建色卡表并标注 **清单待补**；`source_category` 受控词表含 **负责人授权复刻** 档（2026-12-03 裁决新增）；如实记录 **06 组缺失**、**10 大分类仅 4 项已知**、**200 位清单缺失 / 实物 184 webp**；未读取 `stable/`，未改动 `docs/legal/` 其他文件 |
| **2026-12-28** | **新增 §10 / §11 / §12（P8-00 交付）** | 参考复刻内容 owner | 登记洋子 `yokoSkills` **16 个技能包**（逐包文件数/字节/包级 SHA-256）与 **200 条导演色值元数据**的授权复刻台账；登记本轮新增第三方依赖（DSH 7 包 MIT、Tela BUSL-1.1、`python-docx`/`python-pptx` MIT）；**§9 表不变、§1–§8 原口径不改写**（只增不改）。**负责人 2026-12-28 第二轮拍板 D21**：16 技能正文与 200 色值元数据**允许随对外发布包携带**（须随包附《授权复刻内容声明》与本表 SHA-256 清单）；**184 张真人导演肖像照片不在授权范围**（不进包、不进 git） |

---

## 10. 洋子 `yokoSkills` 16 个技能包 · 授权复刻台账（P8-00）

> **登记依据**：负责人 2026-12-15 确认「允许移植 yokoSkills 原文」（九阶段方法论批次 A/B/C 已落地 12 包 / 234 文档文件 / 2 175 081 字节，落位 `config/film/yoko-skills/`，逐文件 SHA256 见该目录 `manifest.json`）；**2026-12-28 第一/二轮拍板**：全量复刻引入（实际 **16 个目录**，非 15），且**允许随对外发布包携带**。
> **本节登记对象**：安装版 `local.aiStudio.yoko` v0.1.56 的 `app/yokoSkills/` 全量目录（**16 包 / 472 文件 / 5 769 908 字节**）。
> **哈希口径**：`packageSha256` = 对该包内每个文件按相对路径升序拼接 `相对路径\0<文件sha256>\n` 后整体 SHA-256（**确定性、可复现**；逐文件哈希见 `.tools/yokoSkills_hashes.tsv`，包级摘要见 `.tools/yokoSkills_packages.tsv`）。
> **许可**：`source_category = 负责人授权复刻`；`license_ref = PROPRIETARY（洋子专有·负责人授权·允许随包分发）`。
> **与 §3 的 71 条自撰技能的关系**：**两层、不冲突** —— 71 条是本项目**自撰**的导演分支方法（`toonflow/data/skills/film-expert-catalog/`，`NN-X` 编号，`status=implemented`）；本节 16 包是**洋子原生技能实体**（有独立 `SKILL.md`）。两者以 `yoko:` 命名空间与目录 slug 隔离共存，**不互相覆盖、不改号**。

| # | 包目录名 | `SKILL.md` frontmatter `name`（索引键） | 文件数 | 字节 | 包级 SHA-256 | 定位 | 含可执行脚本 | 引入方式 |
|---|---|---|---|---|---|---|---|---|
| 1 | `ai-film-router` | `ai-film-router` | 26 | 179 202 | `cf4670c8ef5c55ffbefba552a833faf5f94bb3202cc80a8f6618fc7a286f0819` | 01–09 弹性总控路由 V4（开工口径锁定、04/05 分界、05 外部剧本接管、06 询问门、改编口令规则）+ `references/project-rules/` 工程规则模板 | ⚠️ 7 个（py/ps1） | 正文+references 入 `toonflow/data/skills/yoko-authorized/`；脚本归档隔离 |
| 2 | `film-acting` | `film-acting` | 2 | 33 268 | `a1e1135a5a283b1d2822d094a463ff69e95d9936a7c1f25ddd1aae690a543c80` | 08 ACTING 表演设计 | 无 | 全量入扫描根 |
| 3 | `film-characters` | `film-characters` | 2 | 13 335 | `d7fcf16630a286fe81dd99473bbbd1b039ef75cc2333c5a542b7c6c822007e6f` | 02 角色圣经 | 无 | 全量入扫描根 |
| 4 | `film-cinedance` | `film-cinedance` | 12 | 143 161 | `a187dbc24ef973eb4b63ecfc3ae0f8ed3690cec4a704b6b9d6976e1ec8a8d706` | 09 CINEDANCE（**含 `h3-prompt-format.md` / `h3BaseGuide.txt` / `h3ReferenceGuide.txt` H3 提示词指南**、`seedance-25-prompt-format.md`） | 无 | 全量入扫描根 |
| 5 | `film-expert-bridge` | `film-expert-bridge` | **180** | 1 702 736 | `de93d17ff724328aaa65bea1ccac251f3db1148d916e2f64767a09e4d376fe1e` | **71 项导演分支技能官方本体**（`references/catalog/resource-map.json` 的 `entries` 恰 71 条；`load_policy`「仅加载作者勾选的资源；所有阶段可挂载」） | 无 | 全量入扫描根；**提供「官方 71 正文 ↔ 自撰 71」源切换** |
| 6 | `film-knowledge-bridge` | `film-knowledge-bridge` | 14 | 116 883 | `d1e0c36ca873965649e7c3b9452d11aae172a74b1dac42eb52eb0a8787472f1e` | 知识库联合写稿桥（A/B/C 三态 + 证据回执） | ⚠️ 10 个 | 正文入扫描根；脚本归档隔离 |
| 7 | `film-lira-assets` | `film-lira-assets` | 5 | 36 257 | `b6f0969fde227ae45dbc46108e65d6ed1d4ae99a8db9215d3c80cb4df451b212` | 07 LIRA 图像资产 | 无 | 全量入扫描根 |
| 8 | `film-screenplay` | `film-screenplay` | 3 | 27 638 | `b45205a3f92724938a934ae37cc5677d6d1fbd367a7cf42205627bb9c0a77e9b` | 05 正式剧本（**含 `references/novel-adaptation.md` = 小说转剧本方法本体**） | 无 | 全量入扫描根 |
| 9 | `film-stress-test` | `film-stress-test` | 2 | 44 221 | `c2bd36d2c544063c4cb2297376c6ee6cecfde06216264b97ab0c2279105c11ad` | 06 剧本压力测试 | 无 | 全量入扫描根 |
| 10 | `film-synopsis` | `film-synopsis` | 2 | 14 777 | `4decb83a8bbd3d78748dd3d3bdc3ab35221e6abddea2bfdd7840a75ea466b14e` | 01 概念锚定 | 无 | 全量入扫描根 |
| 11 | `film-treatment` | `film-treatment` | 2 | 13 805 | `2c554c60fb6896c0808d87434c42d3cd271237d1e425bf1d7f7412a2a062cbdb` | 04 分场大纲 | 无 | 全量入扫描根 |
| 12 | `film-worldbuilding` | `film-worldbuilding` | 2 | 8 186 | `6eae069ff67aa9195a2b7fba3cab5b5aef95befd60952c6d792afec7548ed612` | 03 世界观 | 无 | 全量入扫描根 |
| 13 | `laotang` | `laotang-cinematic-storyboard-s10-free` | 12 | 158 161 | `655766b46c9e7543651eeb710026907cb5034c8120a59af540ee28d8fbcea2e7` | 老唐电影级分镜 s10 至臻版（11 个分镜工法 references） | 无 | 全量入扫描根 |
| 14 | `laotang-seedance25` | `laotang-seedance25-director` | 24 | 305 494 | `630579b6ea5de57def155511e3eaf574a104fa9542c5774440b474185cf5288b` | 老唐 s10 × Seedance 2.5 全能参考多图导演深度融合版 v1.7.1（**署名编译器「抖音/B站：Elio_AIGC」须在文档与关于页保留**） | ⚠️ 1 个 | 正文入扫描根；脚本归档隔离 |
| 15 | `meilang` | **`short-film-direct`**（**目录名 ≠ frontmatter name**） | **181** | 2 897 006 | `8333d5c5938265c7e28913d8958014d71d5e4b19adae930bc018166b80881aaa` | **短片直出 + 短片增强 v16 编译器本体**（`VERSION=v16.41`；五层方法论 `①判断层`…`⑤验收层`；**「交付形状：11 段」唯一口径**；`full`/`patch`/`clip` 三粒度） | ⚠️ 24 个（含 `tests/`、`selftest*.py`） | 正文+`references`+`VERSION` 入扫描根；**排除 `tests/` 与 `selftest*.py`**（另受 AGENTS.md 测试边界约束）；脚本归档隔离 |
| 16 | `seedance` | `seedance25-m2v-director` | 3 | 75 778 | `db6bfd02309188e7bdf85c4eb69e7d14b79db274dda025eee1ebea3d64a525a7` | Seedance 2.5 多图参考导演（轻量极速版） | ⚠️ 1 个 | 正文入扫描根；脚本归档隔离 |

**合计**：**16 包 / 472 文件 / 5 769 908 字节**（`film-expert-bridge` 1.63 MiB + `meilang` 2.76 MiB = 79.6%）。

**引入纪律（P8-07-skills 执行口径）**：
1. **正文零删减**：`SKILL.md`、`VERSION`、`references/**/*.md`、`*.txt`、`*.json` 模板全量入 `toonflow/data/skills/yoko-authorized/<原目录名>/`，保证 `SKILL.md` 对 `references/...` 的相对路径引用不断链。
2. **脚本隔离（关键）**：`agent/skills/guard.ts` 对含可执行代码的技能包整包隔离 —— 若原样拷入扫描根会**导致正文也读不到**。故 `.py`/`.ps1`/`.command`/`tests/`/`selftest*.py` 归档到**只读参考目录**（不进 DSH skill-filesystem 扫描路径、guard 不拦截），仅作研发对照；SKILL.md 中「跑 python xxx.py」的指令以**平台运行替代约定**覆盖（对应动作映射为平台自撰受控工具，经 P5-06 manifest 登记）。
3. **不扩大权限**：不因引入技能包而给 Agent 裸 shell 执行归档脚本的权限；平台自撰门禁（如 11 段格式校验、提示词格式门禁、台词完整性）实现原脚本的**门禁语义**，不引入原脚本实现。
4. **台账与随包声明**：随对外发布包携带时须附《授权复刻内容声明》（`docs/legal/AUTHORIZED-REPLICA-NOTICE.md`）+ 本节包级 SHA-256 清单；**第三方署名（`Elio_AIGC`）保留在文档与关于页**。

## 11. 200 条导演色值元数据 · 授权复刻台账（P8-00，方案 A 橱窗数据源）

> **登记依据**：负责人 2026-12-28 第二轮拍板 D21 —— 对外发布包**允许携带 200 条导演色值元数据**；**184 张真人肖像照片不在授权范围**。
> **对象**：`bun/index.js` 内嵌 `ven.entries`（**恰 200 条**，编号 `001`–`200`）中的**纯文本与色值字段**：`number` / `name` / `english` / `category` / `summary` / `colors[6]{hex,name}` / `sourceFolder`。
> **明确不含**：`portrait`（真人肖像 URL 字段，**排除**）、`personRole`/`roleLabel` 之外的肖像衍生数据、`portraitMapping` 中的照片出处信息。

| 项 | 内容 | 许可与边界 |
|---|---|---|
| **数据条目** | **200 条**（10 大分类 × 20 人；末类含 2 条带 `"摄影风格 · …"` 前缀） | `source_category = 负责人授权复刻`；`license_ref = PROPRIETARY（洋子专有·负责人授权·允许随包分发）` |
| **随包形态** | 打包为**结构化 JSON**（拟落 `platform/core/film_bridge/` 配置或 `config/film/directorCatalogMeta.json`），供**方案 A 橱窗**使用：卡片主视觉为「**6 色块 + 名称 + 分类 + 一句话概述**」，**不请求任何头像图** | 随包须附 SHA-256 与《授权复刻内容声明》 |
| **色值属性标注** | 6 色 hex 与中文色名**标注「资料包整理值」**（非取色器实测值） | 与 `directorStyleLibrary` 资料包 `palette.json` 的实测值**分别标注、不混用** |
| **明确排除项** | **184 张 `directorPortraits/*.webp` 真人肖像照片**：不进包、不进 git、**不作为可选附件提供**（不在 D21 授权范围内） | 肖像权/姓名权与照片出处均未核验（`ven.portraitMapping` 原文声明「未以人脸识别或外网核验人物身份及照片出处」）⇒ 硬禁 |
| **商用/署名** | 导演**姓名**作为事实性索引使用；**不得**暗示与导演本人存在授权或背书关系 | 对外分发前由负责人确认（D21 已授权携带，**但仍不解除姓名使用合规义务**） |
| **非导演风格预览** | `visualStylePreviews/blender0..7.webp`（Blender Studio 开源电影帧，**CC-BY 需署名**）**本轮不引入** | 若未来引入，须带 `credit` 署名并入台账 |

## 12. 本轮新增第三方依赖登记（P8-00）

| 依赖 | 版本 | 许可 | 用途 | 台账要求 |
|---|---|---|---|---|
| `@deepseek-ai/cordis` | **4.1.0** | **MIT**（npm 元数据已核） | DSH 插件宿主内核（P8-01a） | 入 `SBOM.csv`；关于页/第三方许可页展示 |
| `@deepseek-ai/dsh-agent-loop` | **0.2.3-alpha.4** | **MIT** | 智能体调度循环 | 同上；**alpha 版本须锁精确版本号**（不跟随 `^` 范围） |
| `@deepseek-ai/dsh-session-persistence-jsonl` | **0.2.3-alpha.4** | **MIT** | JSONL 会话持久化 | 同上 |
| `@deepseek-ai/dsh-tool-todo` | **0.2.3-alpha.4** | **MIT** | 计划待办清单 | 同上 |
| `@deepseek-ai/dsh-skill-filesystem` | **0.2.3-alpha.4** | **MIT** | 文件系统技能扫描器 | 同上 |
| `@deepseek-ai/dsh-schedule` | **0.2.3-alpha.4** | **MIT** | 后台任务调度 | 同上 |
| `@deepseek-ai/dsh-permission-presets` | **0.2.3-alpha.4** | **MIT** | 三档权限预设 | 同上 |
| **Tela**（`sfumato-ai/tela`） | 源码 tag **`v0.6.1`**（锁定，不追浮动分支） | **BUSL-1.1**（ScrapeGraphAI Inc.） | 本机 `sm_75` 源码编译自用（P8-05b） | **许可全文归档** `docs/legal/TELA-LICENSE-NOTE.md`（本地副本 `.tools/tela-LICENSE.txt`，SHA-256 `cab9004b…`）；**不改源码**、**编译产物不进安装包**、关于页展示许可文本；权重许可另计 |
| `python-docx` | 待锁（拟 `^1.1`） | **MIT** | Word 文档导出（P8-01-doc-b） | 入 `SBOM.csv`；先查本机 Python 是否已装，未装列入依赖安装清单 |
| `python-pptx` | 待锁（拟 `^1.0`） | **MIT** | PPT 幻灯片导出（P8-01-doc-b） | 同上 |
| **Remotion**（`remotion` + `@remotion/renderer`） | **待定（U19-R）** | **⚠️ 非纯 MIT**：Remotion 自有许可（免费档限个人与小团队，企业需商业授权）—— **v1 曾误记为 MIT，此处更正** | 动画渲染（P8-01-doc-c） | **执行前必须归档当前版本 `LICENSE.md` 到 `docs/legal/REMOTION-LICENSE.md` 核对**；不合规则**不引入**，回退自撰 HTML/Pillow 逐帧 + 平台 FFmpeg 合成（`L-SELF`，无许可风险） |

**排除项（不进包、不入 SBOM）**：`01_音乐与音效库` 影视 BGM（原文「仅供学习、研究与功能测试使用，请勿商用」）｜洋子内嵌 `runtime/` 三大会员 CLI 客户端（codex / antigravity / codebuddy）与其内嵌 Python/FFmpeg/Node 运行时｜Tela 编译产物二进制｜184 张真人肖像照片。P6-07 扫描器对以上四项**硬拦**。
