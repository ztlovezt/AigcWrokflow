# AI 短视频流水线平台设计方案 v1.0（R1 优化版）

| 项 | 内容 |
| --- | --- |
| 编制日期 | 2026-10-30 |
| 修订记录 | **R10（2026-11-03）：文首新增「交付物覆盖核对」章节（N 系列执行文档 8 项）+ §9.1 M2 行更新 + 新增 §9.6「下一阶段双轨并行计划」**——① 覆盖核对章节收录 N4.5 报告/N6-N8 调试记录/平台端执行方案三项（自 Q1-A 清单副本移入）+ N 系列检索补收 5 项（后端交接计划/N-02 起点快照/batch_plan/对照/覆盖核查），与 Q1-A 清单分工：Q1-A 管业务交付物（16 项）、本节管平台化执行文档（8 项）；② M2 行标注前端底座已由 N-05a/N-05b 提前交付（Inbox 可见 ✅、进度条有数 ✅），M2 剩余核心 = N4.5 本体；③ §9.6 新增 W45 末~W46 的轨道 A（P1 业务）× 轨道 B（M2 平台化）并行计划（目标/关键任务/时间节点/里程碑）。<br>**R9（2026-11-03）：N-04 真实在场验收（主用例①全达成）回写 + N-05b 真实数据联调验收回执**——§9.2.10「N-04 真实在场验收回执」补 T3 实测结果（N3-T3 真实在场 **1m52s**、contents **1 行** / comments **10 行**、N0→N3→N4 全链 DONE、台账 receipt `violation=false`）与**最终判定：口径① 翻 ✅ → M1 由 🟡 改 ✅**；§9.1 M1 行验收标准补【R9】段「主用例①已达成」并把里程碑标记 **🟡 → ✅**。**引擎频次口径订正**：平台 `compliance.check_frequency` 的 `interval_24h` 判定为**日期粒度**（`(today - last[0]).days < 1`）→ 11-03 00:00 后即放行；本次按**真实 ≥24h 纪律**在 11-03 12:46 执行（距 T1-W1-02 落产物 11-02 12:47 约 **24h00m**），未早于纪律下限。**契约偏差订正**：交接单 §8.3 记录的「`POST /nodes/N3/start` 响应不含 `preflight` → 前端『前置脚本步骤』区块恒为空」**实测不成立**——现码 `orchestrator.start_node` 返回 `{started, semi_managed, commands, preflight, node}`，`node.progress.preflight` 亦为 1 步数组，浏览器实测弹层**「前置脚本步骤」区块正常渲染**；该偏差结论作废（前端未改一字）。平台侧单测仍 **26/26 通过**，证据回查 **26 项通过 / 0 项不符**。**不改设计结论。**<br>**R8（2026-11-02）：N-04 真实在场验收（部分达成）回写**——新增 §9.2.10「N-04 真实在场验收回执」（4 条前置实况核对 + N3-T1 真跑结果 + N3-T3 被 `interval_24h` 拦截的处置 + 补齐的 2 处 M1 实现缺口 + 口径①「需两个跨日窗口」的实测注记）；§9.1 M1 行验收标准补【R8】段。**M1 仍为 🟡**：主用例①的 N3-T3 待 11-03 12:45 窗口（已排一次性自动化）。平台侧 22 → **26** 个单测（新增 detail 变体 / creator 拒绝 / detail 缺参 / 平台名映射），全量 26/26 通过。<br>**R7（2026-11-02）：§9.1 里程碑总表按 N-01～N-03 执行回执逐行更新 + 环境偏差闭合**——M1 行三字段各补一处（轨道A：第十步拉片 P0 侧收口，`verify` 回 9/9；轨道B：browser-manager 唯一真源，`probe()` 委托 `start_debug_browser.py`；验收标准：探测并轨 + 环境偏差 #3 闭合，`python manage.py test core` 22/22 通过）；M2 行轨道A 补「P1 开工闸门已开 + 入池判定 / creator 补采 / 景别工时三项决策待裁决」；M3 行轨道A 补「拉片草稿链路已闭环（`draft`/`promote`/`verify` + `待核验` 四档 + `--require-clean`）」、轨道B 补「N7 拉片表 promote 闸门已就绪」；M0 与 M4–M6 行未受影响，保持原样。§9.2.9 环境偏差 #3 由「待补跑」改为**已闭合**（Django 5.2.18 + DRF 3.18.3 + jsonschema 4.26.0 装齐，22/22 通过；全量 pytest 164 passed / 0 skipped）。**不改设计结论。**<br>**R6（2026-11-01）：N-01～N-03 三项执行回执回写**——新增 §9.2.9「N-01～N-03 执行回执」（三项结果 + 交付物清单 + 一处环境偏差）；**重要策略记录第 1 条**「下一步：让它成为 browser-manager 的 CLI 出口、收紧 `--kill-squatter` 边界、加 `--run-batch` 拆批模式」标注已全部完成；§2.1 节点清单 N7 行补「AI 草稿 + 人工抽检」的实际机制（原表述「人工为主、单条约 30 分钟」已过时）；§6.2 产物定义表 P0 行补 17 列草稿 + 13 列确认卡 + `待核验` 分级；§9.2.8 批 4 行补「探测已委托脚本、唯一真源」；§9.1 M1 行补 P1 开工闸门已开。<br>**R5（2026-11-01）：M1 批 1–4 + 批 5 封装执行回执回写**——新增 §9.2.8「M1 执行回执」（批次核对表 + 三处实现期修正 + 两项环境偏差）；修复 §9.3 风险表残留（删重复表头、T2/T4 两行自 §9.4.4 实际并入，9.4.4 改为指针）；§9.1 M1 行标 🟡（批 5 在场验收待约）；§9.2.7 主用例补注「N3-T1 与 N3-T3 各跑一次」；§10.1 增「M1 实现」列标注实际路径。<br>**R4（2026-10-31）：新增 §9.5「迭代裁定」并修复 §9.3/§9.4 结构错乱**——核查结论：P1 双图逻辑与 T1–T4 整合**成立**，「架构零新增」收敛为「零新增独立模块 + 五处增量」；修复 9.3 风险表误混 T2/T4 两行、9.4.4 空标题、9.4.5 错位；裁定 6 处需迭代（2 处已做、3 处留待 P1 实测、1 处复用现有 API）。<br>**R3（2026-10-31）：新增 §9.4「采集任务模板（T1–T4）整合评估」**——结论：架构零新增（N0/频次引擎/适配器/产物注册四块底座已备），需加「TaskTemplate 任务模板」语义层（5 处增量改动）；按实测状态分两批整合：T1/T3 进 M1 批 5、T2/T4 等 P1 实测后进 M2/M3；并追加 T2 拆批、T4 xhs 风控两条风险。<br>**R2（2026-10-31）：§9.2 重编为「M1 并行开工决策记录」。**原「M1–M2 具体开工顺序」8 步不再单独成节，改按并行条件重排为六批执行序列（原步号保留、内容未删），并新增：四子模块并行条件判定表、5 项可并行清单、3 个阻塞点（浏览器半托管 / 存量产物不回填 / 熔断缺真实样本）、四条双轨协调约定、三条 M1 验收口径。判定依据为轨道 A 实际进度（P0 已跑通 N1→N8，超出 M1 原定「N0→N3→N4」口径）。<br>**R1（2026-10-30）：依据《Q1-A_冷启动执行方案_v1.0.md》系统性评审回写，共 10 项修改。**① 台账拆为 N0 事前登记 + N8 事后闭环（修正「回填台账」与 §1.2「先登记再跑」的语义错位）；② 澄清 N4.5 与 N5 的执行序（N5 内核作为 N4.5 子步骤，approve 后固化）；③ 声明 N4.5 与 B1 的诊断职责边界（Q1-A §4.3 禁区三）；④ 频次引擎补全四组遗漏参数（mc 四件套 / 时段窗 / 拆批量控 / 月度熔断）；⑤ 新增 N9 视频号人工抽样节点；⑥ 新增素材分级与出网路由强制（§4.4，公理 A4）；⑦ 新增成本台账与月度预算闸门；⑧ 新增 §7「前端操作路径与体验设计」整章；⑨ SADAdapter 补 A4 数据层降级链；⑩ 评分卡产物与实体补 `scoring_path` 字段。原 §7–§9 顺延为 §8–§10，章节交叉引用已同步更新 |
| 定位 | 《Q1-A_冷启动执行方案_v1.0.md》§7「Q2 管线 V1」的具体化设计；把 P0–P6 人工流水线固化为**人机协同流水线平台** |
| 上游依据 | Q1-A 方案（P0–P6 六阶段、§5.1.1 五层能力映射、§4.3 能力路由四问、§1.7.1 账号性质三判、「P0 节点性质与产物路径对照表」）；P0_W1 全部产物；Skills/ 工具集（MediaCrawler / social-account-doctor / viral-video-decomposer / transcript-critic） |
| 核心主线 | **发现 → 理解 → 诊断 → 建模 → 再生产**（Q1-A §4.2 四段链路，建模层单列） |
| 执行模式 | **双轨并行**：轨道 A＝按 Q1-A 现有计划完成每阶段功能与流水调试；轨道 B＝每完成一个阶段就把该阶段功能平台化 |
| 版本 | v1.0-R10（只设计到可开发程度，不含实现代码） |

> 文中标注约定：**【新增】**＝R1 新增内容；**【修改】**＝R1 修改内容（附修改原因）；未标注者为 v1.0 原文保留。**R2 仅重编 §9.2，以「9.2.1–9.2.7」小节承载，不再逐句加标注。****R6 的新增内容集中在 §9.2.9 与四处既有落点的补注，不改设计结论。****R7 只改 §9.1 的 M1/M2/M3 三行与 §9.2.9 的环境偏差状态，不改设计结论。**所有「§x.y」引用若未注明文档名，指本文档；「Q1-A §x.y」指冷启动执行方案。

---

## 重要策略记录

| 项 | 内容 |
| --- | --- |
| **主题** | 节点 1/2 启动脚本、轨道 B M1 验收状态、前端化落地——三项评估结论的整合与策略统一 |
| **记录日期** | 2026-11-01 |
| **记录性质** | 方案与策略负责人评审意见，供两轨（轨道 A 业务 / 轨道 B 平台化）后续执行对齐 |

**主题内容展开说明**：

三条评估指向同一判断——**轨道 A 的 P0 已收口（Gate 达成：对标池 234 账号、T1 首轮 255 条内容 + 2395 条评论），轨道 B 的 M1 已代码闭环（22/22 单测 + 13 端点 + API 冒烟，待一次真实验收），二者下一步的交汇点是「把已验证的后端能力用最小前端暴露出来」**。

1. **节点 1/2 启动脚本 `start_debug_browser.py`**：高价值。它以 WMI `Win32_Process.Create` 拉起 Chrome、绕过会话回收，把 P0 阶段最痛的手工债（GUI 启动 + 三态探测 + 僵尸清理 + 登录态检查）固化成了可复现脚本——这是「浏览器不进平台」公理（§1.3）下最正确的一次能力固化。**【R6 更新：以下三步已于 2026-11-01 全部完成】**① 成为 browser-manager 的 CLI 出口——`platform/core/browser_manager.py::probe()` 已改为**委托**本脚本的三态实现（唯一真源，平台侧不再自带一份）；② 收紧 `--kill-squatter` 边界——双闸门：占位者带 `--remote-debugging-port`（是调试实例）**拒绝 kill**，且须再加 `--yes-kill` 二次确认；③ 加 `--run-batch` 拆批模式——就绪后直接产出可执行批次清单（抖音 4 批 ×3 词 + 小红书 2 批 ×5 词，每批附采集命令与台账登记命令）。另补「登录态失效自愈引导」（三步可执行恢复步骤）。详见 §9.2.9。

2. **轨道 B M1 验收状态**：🟡 标得准确。M1 是「代码闭环」而非「业务闭环」——负向用例（未登记 BLOCKED）与盲区用例（注入熔断）已硬通过（§9.2.7），主用例真实在场验收待约；三处「执行中修正」（台账手写值解析、守卫顺序、产物目录）是设计反哺而非 bug（§9.2.8）。遗留风险：SQLite→MySQL 切换债（中）、批 5 频次窗口约束（低但硬）、前端体验债（高）。**R13 已记录 P0 Gate 收口，批 5 真实验收的前置业务条件已就绪。**

3. **前端化落地**：方向正确，但必须按「最小可用闭环」三步走，不照方案 §7 完整版起步。第一步做静态只读工作台（单 HTML + fetch 轮询，不上 Vue3/WS）；第二步把 N4.5 决议与 N6 候选搬上页面；第三步做 N7 拉片表可视化。主线锁死在「四张任务卡（T1–T4）+ 六阶段进度条」，不让用户看到 N0/N3/N4.5 节点编号（§9.4.1「节点是工程视角，任务是用户视角」）。

**引用文档出处**：① `Q1-A_冷启动执行方案_v1.0.md`（R13）；② `AI短视频流水线平台设计方案_v1.0.md`（R5，§1.3 / §3.4 / §7 / §9.2.7 / §9.2.8 / §9.3 / §10.1）；③ `scripts/lib/start_debug_browser.py`；④ `platform/README.md` + `platform/core/`；⑤ `P0_W1/P0-06_第十步拉片自动化交接单.md` §8；⑥ `P0_W1/P0-07_评估后任务清单.md`。整合全文见 `output/重要策略记录_三项评估结论整合_20261101.md`。

---

## 交付物覆盖核对（N 系列执行文档，R16 新增）

> **本节由 Q1-A《冷启动执行方案》的「交付物覆盖核对」对齐而来（R16，2026-11-03）**：平台侧同样需要一个交付物清单，回答「平台化工作产出了哪些文档、各自证明什么、状态如何」。收录范围为 **N 系列执行文档**（以节点/任务编号命名的交付物与执行记录），以及与 N 系列任务直接绑定的对照/核查件。
> 与 Q1-A 清单的分工：**Q1-A 管「业务交付物」**（P0 的十六项），**本节管「平台化执行文档」**（轨道 B 的 N 系列）；两份清单互补，不重复计数。

| # | 交付物 | 性质 | 来源（生成节点 / 触发动作） | 覆盖的核心内容 | 对应节点 / 任务 | 一句话结论 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **《N4.5 数据分析报告》**（自 Q1-A 第 6 项副本移入）<br>`output/review/T1-W1-00/` | ✅ 已交付 | **N4.5**（人工确认 + LLM 分析节点，R7） | 两张表各自「有什么」+ 4 条白话结论 + 风险与下一步 + 证据回查；含 LLM 版与规则版双份；`review_request.md` / `findings.json` / `stats.json` 三件套 | **N4.5** | 4/4 证据回查通过；LLM 版与规则版版式一致、方向一致——是 N4.5 节点「可上线」的判据 |
| 2 | **《N6-N8 分支调试记录》（R8 新增）**（自 Q1-A 第 7 项副本移入）<br>`output/review/N6-N8_调试记录.md` | ✅ 已交付 | **N6→N7→N8 单条深挖分支**（`aweme_id=7700063781140942080` 实跑触发） | 链路产物（N6 视频+9 帧+manifest / N7 拉片表 9 行 13 列 + brief / N8 台账行）；4 个缺陷的根因与修复（抽帧不适配长视频 / 残留旧帧 / `required=int` 误写 / 周频次算入未来日期）+ 认知修正；缺陷—根因—修复—验证四段式 | **N6、N7、N8** | 链路跑通、4 缺陷全修；四段式调试记录范式由此固化 |
| 3 | **《平台端下一阶段执行方案_M1收口与M2启动》（R14 新增）**（自 Q1-A 第 10 项副本移入）<br>`平台端下一阶段执行方案_M1收口与M2启动_v1.0.md` | ✅ **已执行（N-01~N-05 全闭环，6/8）** | 2026-11-02 轨道 B 的 M1 收口 + M2 启动排期 | 任务总表 8 项（N-01~N-08）+ 逐项任务卡（目标/步骤/验收/执行回执）+ W45–W46 周历与依赖图 + 风险与三条「不做」+ §1.5 策略记录覆盖核查（18 条任务性条目）+ §2.1 审查结论及改进建议 | **轨道 B（N-01~N-08）** | **N-01~N-05 全闭环**（R15 更新）：N-04 真实验收全达成（M1 🟡→✅）、N-05a 前端三件套、N-05b 联调五项全过；N-06/N-07/N-08 未开工 |
| 4 | **《后端交接计划_N04到N05b》**（N 系列检索补收）<br>`output/后端交接计划_N04到N05b_20261102.md` | ✅ 已执行（驱动 N-04/N-05b 闭环） | 2026-11-02 晚前端三件套交付后，为后端 agent 写的执行计划 | N-04 剩余窗口的前置检查/步骤/验收/阻塞解除；N-05b 联调 6 步 + 5 项验收；风险 R-1~R-4；**前后端同步契约表**（7 端点口径，含 run_id 错位教训）；交接清单 7 项 | **N-04、N-05b** | 后端 agent 按此计划完成 N-04 与 N-05b；契约表成为前后端口径唯一真相源 |
| 5 | **《N-02 起点快照》**（N 系列检索补收）<br>`output/review/N-02_起点快照.md` | ✅ 已交付 | **N-01/N-02**（备份原始草稿 → 闭合配对断裂） | 5 份对标卡产物的 SHA256 起点快照（draft/draft.json/confirmed/confirmed_brief/_draft_raw_run4），verify 9/9 的验收集基线 | **N-01、N-02** | 配对断裂闭合的哈希基线；verify 9/9 的「起点证据」 |
| 6 | **《batch_plan 批次清单》**（N 系列检索补收）<br>`output/review/batch_plan_20261101_1910.md` | ✅ 已交付 | **N-03**（`--run-batch` 批次清单产出） | 抖音 4 批 ×3 词 + 小红书 2 批 ×5 词的可执行批次清单，每批附采集命令 + 台账登记命令；成为 N-04 第 3 条前置 | **N-03** | 批次拆分的可执行清单，供 N-04 窗口免看屏幕抄命令 |
| 7 | **《对照_LLM版_vs_规则版》**（N4.5 伴随产物，N 系列检索补收）<br>`output/review/对照_LLM版_vs_规则版.md` | ✅ 已交付 | **N4.5 双模式对照**（LLM 版 vs 规则版同版式对照） | 四条结论逐项对照；修正规则版一处事实错误（「全是」→ 实际 10.8%）；结论：规则版只该搬数字，程度判断必须交 LLM 或人 | **N4.5** | N4.5 的 mode 兜底策略实证依据（第 1 项的伴随产物） |
| 8 | **《策略记录与任务总表覆盖核查》**（N 系列检索补收）<br>`output/策略记录与任务总表覆盖核查_20261102.md` | ✅ 已交付 | **N-01~N-03 执行回执的三项收口核查**（2026-11-02） | 三项评估记录的 18 条任务性条目 → 总表 N-01~N-08 的覆盖核查（已覆盖 14 / 部分 3 / 未覆盖 1）；平台方案 R6→R7 的回写依据 | **N-01~N-03 + 总表覆盖核查** | 「总表维持不变」结论的核查底稿；防任务漏项的对账件 |

> **覆盖自检（R16 口径）**：8 项均已在上表出现，每项至少对应 1 个节点/任务——**清单侧 8/8**。其中第 1~3 项为 Q1-A 清单的副本移入（双文档对齐），第 4~8 项为本次 N 系列检索补收（后端交接计划 / N-02 快照 / batch_plan / 对照 / 覆盖核查）。
> **未收录说明**：`P0_W1/P0-06`、`P0-07` 属 P0 业务交付物，归 Q1-A 清单（第 8、9 项）管，不在本节重复；`scripts/tests/` 的测试套件是代码资产非文档，不入本清单。

---

## 0. 摘要：一句话方案

> **把 Q1-A 的八个节点变成平台里的九种「节点类型」，把「人工确认」变成一等公民状态（AWAIT_HUMAN），把 LLM 变成每个分析环节的「草稿作者」而不是「决策者」，把台账变成事前放行闸门——于是 P0 验证过的东西直接进平台，P1–P6 每跑通一段就固化一段。**

四条从 P0 实践中来的设计公理（不是拍脑袋，每条都有出处）：

| 公理 | 出处 | 平台落法 |
| --- | --- | --- |
| A1 人工闸门不可省 | 节点⑥（选片/选帧）与节点⑧（台账）实测无法自动化；Q1-A §1.2「无台账不执行」 | 节点状态机内置 `AWAIT_HUMAN`；台账 = **事前**放行闸门（N0），事后补录视为违规 |
| A2 LLM 只出草稿不出结论 | Q1-A §4.3 路由四问；P0-05 的论点全部带数据出处 | LLM 分析产物强制携带「证据引用」字段；无引用论点标「待验证」 |
| A3 能力边界写死 | Q1-A §5.1.1 五层映射、§4.3「不做」清单 | 每个适配器声明 `can_do / cannot_do`，越界调用直接拒绝 |
| **A4 素材分级路由（【新增】）** | Q1-A §5.7-P5「客户素材零出网、B3 禁止处理客户素材」；§4.3 路由四问 Q3 | 每个 Artifact 声明 `material_class`（public / own / client）；client 素材路由到外部 API 时 orchestrator 直接拒绝，只允许 B6 本地推理（§4.4） |

---

## 1. 总体架构

### 1.1 架构图【修改：补 budget 模块、Inbox 视图、降级链与熔断计数】

```mermaid
flowchart TB
    subgraph FE["前端 SPA（Vite + Vue 3）"]
        UI0["统一收件箱 Inbox ★新增<br/>（聚合 AWAIT_HUMAN / BLOCKED / FAILED / Gate）"]
        UI1["工作台<br/>Run 列表 / P0–P6 进度"]
        UI2["运行详情<br/>节点时间线 / 状态 / 进度"]
        UI3["数据确认页<br/>（N4.5 人工审核，四档决议）"]
        UI4["台账页<br/>（N0 事前登记 + N8 闭环）"]
        UI5["资产库<br/>对标卡 / brief / 拉片表"]
        UI6["设置<br/>适配器 / LLM / 频次与预算参数"]
    end

    subgraph BE["后端（Django 5 ASGI + DRF + Channels）"]
        ORCH["orchestrator<br/>工作流状态机（含 COOLDOWN/QUARANTINED/GATE_REVIEW）"]
        ANLZ["analyzer<br/>N4.5 LLM 分析"]
        LEDG["ledger<br/>台账 / N0 事前放行闸门"]
        COMP["compliance ★改<br/>频次引擎 6 参数 / 熔断与月度停采计数 / 脱敏 / 留存"]
        BUDG["budget ★新增<br/>LLM·ASR 成本台账 / 月度预算闸门"]
        ARTS["artifact-store<br/>产物注册 + schema 校验 + 素材分级"]
        BRWM["browser-manager<br/>CDP 状态探测"]
        NOTI["notify<br/>WebSocket 推送 + 断线降级"]
    end

    subgraph SKILLS["能力层（Skills 适配器）"]
        AD1["MediaCrawlerAdapter<br/>search/creator/detail"]
        AD1B["SAD 数据层降级链 ★新增编排<br/>浏览器 > opencli > TikHub > mc"]
        AD2["DeriveAdapter<br/>_derive_t1.py"]
        AD3["MediaAdapter<br/>视频下载 + ffmpeg 抽帧"]
        AD4["VVDAdapter<br/>拉片表 + brief（有人值守）"]
        AD5["SADAdapter<br/>诊断 / compose（待 key）"]
        AD6["ManualEntryAdapter ★新增<br/>视频号人工抽样表单"]
    end

    subgraph DATA["数据层"]
        DB[("MySQL 8.4<br/>run/task/artifact/review/ledger/budget ★budget 表新增")]
        RED[("Redis 7.4 ★熔断计数新增<br/>队列 / 缓存 / 频次计数 / 熔断与月度停采计数")]
        FS[("文件产物<br/>output/cache output/media P0_W1/cards")]
        LLM["LLM 端点<br/>OpenAI 兼容（多模态）"]
    end

    UI0 & UI1 & UI2 & UI3 & UI4 & UI5 & UI6 <-->|"REST + WebSocket"| ORCH
    ORCH --> ANLZ & LEDG & COMP & BUDG & ARTS & BRWM
    ORCH --> NOTI --> UI0 & UI2 & UI3
    ORCH --> AD1 & AD2 & AD3 & AD4 & AD5 & AD6
    AD1 -.->|"登录态失效时逐档降级 ★新增"| AD1B
    COMP -->|"频次 / 熔断计数读写 ★新增"| RED
    AD1 & AD3 --> FS
    AD2 --> FS
    AD4 --> FS
    ANLZ <--> LLM
    ANLZ & AD4 & AD5 -->|"调用逐笔记账 ★新增"| BUDG
    BE --> DB & RED
    AD1 -.->|"CDP 9222"| CHR["Chrome 调试实例<br/>（用户手动启动）"]
```

> **修改标注**：★新增＝R1 引入的模块/连线（UI0 Inbox、BUDG budget、AD1B 降级链、AD6 ManualEntry、budget 表、Redis 熔断计数、四条 ★ 连线）；★改＝compliance 职责扩写。其余结构与 v1.0 相同。

<details>
<summary>📎 图源备份（与上图完全同源的 mermaid 源码，Markdown 直接渲染；上图渲染异常时展开此份）</summary>

```mermaid
flowchart TB
    subgraph FE["前端 SPA（Vite + Vue 3）"]
        UI0["统一收件箱 Inbox ★新增<br/>（聚合 AWAIT_HUMAN / BLOCKED / FAILED / Gate）"]
        UI1["工作台<br/>Run 列表 / P0–P6 进度"]
        UI2["运行详情<br/>节点时间线 / 状态 / 进度"]
        UI3["数据确认页<br/>（N4.5 人工审核，四档决议）"]
        UI4["台账页<br/>（N0 事前登记 + N8 闭环）"]
        UI5["资产库<br/>对标卡 / brief / 拉片表"]
        UI6["设置<br/>适配器 / LLM / 频次与预算参数"]
    end

    subgraph BE["后端（Django 5 ASGI + DRF + Channels）"]
        ORCH["orchestrator<br/>工作流状态机（含 COOLDOWN/QUARANTINED/GATE_REVIEW）"]
        ANLZ["analyzer<br/>N4.5 LLM 分析"]
        LEDG["ledger<br/>台账 / N0 事前放行闸门"]
        COMP["compliance ★改<br/>频次引擎 6 参数 / 熔断与月度停采计数 / 脱敏 / 留存"]
        BUDG["budget ★新增<br/>LLM·ASR 成本台账 / 月度预算闸门"]
        ARTS["artifact-store<br/>产物注册 + schema 校验 + 素材分级"]
        BRWM["browser-manager<br/>CDP 状态探测"]
        NOTI["notify<br/>WebSocket 推送 + 断线降级"]
    end

    subgraph SKILLS["能力层（Skills 适配器）"]
        AD1["MediaCrawlerAdapter<br/>search/creator/detail"]
        AD1B["SAD 数据层降级链 ★新增编排<br/>浏览器 > opencli > TikHub > mc"]
        AD2["DeriveAdapter<br/>_derive_t1.py"]
        AD3["MediaAdapter<br/>视频下载 + ffmpeg 抽帧"]
        AD4["VVDAdapter<br/>拉片表 + brief（有人值守）"]
        AD5["SADAdapter<br/>诊断 / compose（待 key）"]
        AD6["ManualEntryAdapter ★新增<br/>视频号人工抽样表单"]
    end

    subgraph DATA["数据层"]
        DB[("MySQL 8.4<br/>run/task/artifact/review/ledger/budget ★budget 表新增")]
        RED[("Redis 7.4 ★熔断计数新增<br/>队列 / 缓存 / 频次计数 / 熔断与月度停采计数")]
        FS[("文件产物<br/>output/cache output/media P0_W1/cards")]
        LLM["LLM 端点<br/>OpenAI 兼容（多模态）"]
    end

    UI0 & UI1 & UI2 & UI3 & UI4 & UI5 & UI6 <-->|"REST + WebSocket"| ORCH
    ORCH --> ANLZ & LEDG & COMP & BUDG & ARTS & BRWM
    ORCH --> NOTI --> UI0 & UI2 & UI3
    ORCH --> AD1 & AD2 & AD3 & AD4 & AD5 & AD6
    AD1 -.->|"登录态失效时逐档降级 ★新增"| AD1B
    COMP -->|"频次 / 熔断计数读写 ★新增"| RED
    AD1 & AD3 --> FS
    AD2 --> FS
    AD4 --> FS
    ANLZ <--> LLM
    ANLZ & AD4 & AD5 -->|"调用逐笔记账 ★新增"| BUDG
    BE --> DB & RED
    AD1 -.->|"CDP 9222"| CHR["Chrome 调试实例<br/>（用户手动启动）"]
```

</details>

### 1.2 模块职责划分【修改：ledger/compliance 职责重写，新增 budget 行】

| 模块 | 职责 | 对应现有资产 |
| --- | --- | --- |
| orchestrator | 流水线定义、节点状态机（含 COOLDOWN/QUARANTINED/GATE_REVIEW）、断点续跑、双分支调度、素材分级路由强制 | Q1-A §5.2 的 P0–P6 骨架 |
| analyzer | **新增 N4.5**：contents/comments 的 LLM 分析与论点生成；只出单批次概况，不做账号级归因（§3.5） | P0-05 的格式与三段结构 |
| ledger【修改】 | **N0 事前登记**（未登记则采集类节点 BLOCKED）+ N8 事后闭环（补脱敏/异常列）+ 频次自查视图 | P0_W1/templates/采集台账.csv（14 列）；Q1-A「⑧回填台账管什么」四条职能 |
| compliance【修改】 | 频次硬约束全集（§5.2 规则 2 的 6 组参数）、熔断与月度停采计数、脱敏管道、90 天留存 | P0-04 第三、四节；Q1-A §1.8 |
| **budget【新增】** | LLM/ASR 调用次数与金额台账、月度预算闸门（超 ¥2000/月即降级为 A3 单通道） | Q1-A §4.4 成本口径、§6 风险表「多模态成本超预算」行 |
| artifact-store【修改】 | 产物注册、schema 校验（brief/拉片表/derived）、版本管理、`material_class` 素材分级、失败现场 `partial` 产物保留 | P0_W1/templates/ 三个 schema |
| browser-manager | 探测 9222 是否可用、登录态（5 cookie）检查、失效告警与自助修复引导 | `P0_W1/_check_douyin_login.py` |
| adapters【修改】 | 七个适配器（含 SAD 数据层降级链、ManualEntry）的统一调用封装（CLI/脚本/对话式/表单式） | Skills/ 目录 + scripts/ |
| notify【修改】 | 节点状态变更实时推送（含「待确认」提醒）；WebSocket 断线时前端自动降级轮询，恢复后对账 | — |

### 1.3 一个刻意的架构决定：浏览器不进平台

P0 实测：由自动化会话派生的 GUI 子进程会在会话结束时被回收；且扫码登录必须本人。因此 **browser-manager 只做「探测 + 提示」，不做「启动」**——用户从独立终端启动调试浏览器（登录态持久化在 `C:\AI\chrome-debug`，重启免扫码），平台检测到 9222 可用才允许采集类节点启动。这与 Q1-A §5.2.2 环境事实②一致，避免平台去解决一个不属于它的问题。

> 【新增】配套体验约定：浏览器不可用时，平台在前端给「三步自助修复卡」（① 复制启动命令 → ② 本人终端执行并扫码 → ③ 点击「重新探测」），而非一句「失败」。详见 §7.5。

---

## 2. 节点模型：原 8 节点 + N4.5 + N0 + N9

### 2.1 节点清单（含新增）【修改：新增 N0、N9；澄清 N4.5/N5 执行序；标注值守属性】

| 节点 | 名称 | 类型 | 输入 | 输出 | 平台化后变化 |
| --- | --- | --- | --- | --- | --- |
| **N0（新增）** | **台账事前登记** | **人工（30 秒）** | 拟执行的平台/关键词/用途 | 台账草稿行（状态=已登记未执行） | **未登记则 N3 直接 BLOCKED**；修正 v1.0 把台账仅放在末尾的语义错位（Q1-A：「先登记再跑，事后补录视为违规」） |
| N1 | 启动调试浏览器 | 人工（平台外） | — | CDP 端点 + 登录态 | 平台只探测不代劳；不可用时给三步修复卡（§7.5） |
| N2 | 扫码登录 | 人工（一次性） | 小号 | 5 个 cookie | 平台校验登录态有效性 |
| N3 | T1 采集 | 半自动 | 关键词池（**任务模板默认拆批 3 词/批**） | contents.jsonl / comments.jsonl | 频次引擎前置校验（6 组参数，§5.2）；stdout 进度上报（§7.3） |
| N4 | 数据落盘 | 自动 | N3 结果 | 两份 jsonl（18+11 字段） | artifact-store 注册 + schema 校验 + 脱敏（删 nickname/avatar/ip） |
| N4.5（新增） | 人工确认 + LLM 分析 | 人机协同 | 两份 jsonl + **N5 内核算的统计** | 分析报告（P0-05 格式）+ 结构化论点 JSON + 审核决议（**四档**） | 本文档 §3 详述 |
| N5 | 派生字段计算 | 自动 | contents.jsonl | derived.csv + summary.json | **执行序澄清：N5 内核先作为 N4.5 的子步骤跑一次（产出供分析），approve 后结果固化为正式 N5 产物；N5 不在 N4.5 之前独立 gating** |
| N6 | 下载选中视频 + 抽帧 | **人工分支** | N4.5 approve 后的候选列表 | video.mp4 + 9 帧 jpg | 平台提供「候选对比视图 + 一键深挖」，选择权在人（§7.4） |
| N7 | 拉片表 + brief | **人机协同【R6 修改：机制已变】**（原表述「人工为主、单条约 30 分钟」已过时——实测已改为「AI 出草稿 + 人工抽检」，单条 9 帧实测 24–33s 出草稿，人工核对量从「写 63 格」降到「核 9 行」） | 帧 + 逐帧观察 | 对标卡 CSV + brief JSON（**R6**：含 17 列草稿 CSV + 13 列确认卡 + `待核验` 四档分级） | LLM 草稿语义列（`无`/`轻微`/`关键`/`失败` 四档分级 + 帧路径证据），人按分级抽检；`--require-clean` 阻断关键行；schema 自动校验 |
| N8 | 台账闭环 | 人工（强制） | 全部产物 + N0 草稿行 | 台账完整行 | 平台自动预填 12/14 列，人只补「脱敏处理/异常/备注」；**补录的是执行结果，不是许可——许可在 N0** |
| **N9（新增）** | **视频号人工抽样** | **人工（周提醒 + 表单）** | 10 个视频号 × 最近 10 条 | 抽样表（点赞/转发/评论/标题） | Q1-A §1.4 末段的固定 30 分钟/周任务的平台化；ManualEntryAdapter，每周一 09:00 生成待办 |

> **N4.5 与 N5 关系的最终口径（【修改】，消除 v1.0 的环形依赖歧义）**：DAG 上的真实顺序是 `N3 → N4 → N4.5（内含 N5 内核试算）→ approve → {N5 产物固化, N6 候选生成}`。N5 作为「产物节点」在 approve 后才算 DONE；此前它的输出只是 N4.5 的输入草稿。节点时间线上 N5 显示为「待确认后固化」。

### 2.2 节点状态机（后端流程控制的核心）【修改：新增 COOLDOWN / QUARANTINED；新增阶段级 GATE_REVIEW】

```mermaid
stateDiagram-v2
    [*] --> PENDING: 创建节点任务
    PENDING --> RUNNING: 前置节点 DONE + N0 已登记 + 合规校验通过
    PENDING --> BLOCKED: 未登记台账 / 频次超限 / 浏览器不可用 / 缺前置产物 / 素材路由被拒
    BLOCKED --> PENDING: 阻塞原因解除（登记完成 / 余量恢复 / 探测通过）
    RUNNING --> DONE: 产物落盘 + 注册成功
    RUNNING --> FAILED: 异常
    RUNNING --> AWAIT_HUMAN: 需人工（N4.5 分析完成 / N6 候选待选 / N8 待闭环 / N9 待填报）
    AWAIT_HUMAN --> DONE: 审核通过（approve，含部分通过 partial）
    AWAIT_HUMAN --> RUNNING: 修改后通过（revise，附修订意见）
    AWAIT_HUMAN --> FAILED: 驳回重跑（reject，记入复盘；已落盘产物保留为 partial）
    FAILED --> COOLDOWN: 触发熔断（验证码 / 登录失效 / 空数据）
    COOLDOWN --> PENDING: 满 48h 自动解冻（仅 1 次）
    COOLDOWN --> QUARANTINED: 本月第 2 次异常 → 本月停采（Q1-A §1.8）
    QUARANTINED --> PENDING: 次月 1 日自动解除 + 人工确认
    FAILED --> PENDING: 非熔断类错误，人工点「从失败节点复跑」
    DONE --> [*]
    note right of PENDING
        本图为节点级（node_task）状态机；
        阶段级 GATE_REVIEW 是 Run 级状态，
        见下方「状态—事件—迁移条件总表」附注
    end note
```

<details>
<summary>📎 图源备份（与上图完全同源的 mermaid 源码，Markdown 直接渲染）</summary>

```mermaid
stateDiagram-v2
    [*] --> PENDING: 创建节点任务
    PENDING --> RUNNING: 前置节点 DONE + N0 已登记 + 合规校验通过
    PENDING --> BLOCKED: 未登记台账 / 频次超限 / 浏览器不可用 / 缺前置产物 / 素材路由被拒
    BLOCKED --> PENDING: 阻塞原因解除（登记完成 / 余量恢复 / 探测通过）
    RUNNING --> DONE: 产物落盘 + 注册成功
    RUNNING --> FAILED: 异常
    RUNNING --> AWAIT_HUMAN: 需人工（N4.5 分析完成 / N6 候选待选 / N8 待闭环 / N9 待填报）
    AWAIT_HUMAN --> DONE: 审核通过（approve，含部分通过 partial）
    AWAIT_HUMAN --> RUNNING: 修改后通过（revise，附修订意见）
    AWAIT_HUMAN --> FAILED: 驳回重跑（reject，记入复盘；已落盘产物保留为 partial）
    FAILED --> COOLDOWN: 触发熔断（验证码 / 登录失效 / 空数据）
    COOLDOWN --> PENDING: 满 48h 自动解冻（仅 1 次）
    COOLDOWN --> QUARANTINED: 本月第 2 次异常 → 本月停采（Q1-A §1.8）
    QUARANTINED --> PENDING: 次月 1 日自动解除 + 人工确认
    FAILED --> PENDING: 非熔断类错误，人工点「从失败节点复跑」
    DONE --> [*]
    note right of PENDING
        本图为节点级（node_task）状态机；
        阶段级 GATE_REVIEW 是 Run 级状态，
        见下方「状态—事件—迁移条件总表」附注
    end note
```

</details>

**【新增】状态—事件—迁移条件总表**（后端流程控制的完整判定依据，与状态机一一对应）

① 状态清单（节点级 8 态 + 初/终态）

| 状态 | 语义 | 持久性 | 前端徽章（§7.2） |
| --- | --- | --- | --- |
| PENDING | 已创建，待前置条件满足 | 持久 | 灰 |
| RUNNING | 适配器执行中 | 持久（重启可恢复） | 蓝（呼吸） |
| BLOCKED | 被前置条件拦截，**必须带原因码** | 持久 | 黄 |
| AWAIT_HUMAN | 等待人工决议，**永不超时** | 持久（公理 A1） | 橙（常亮+计数） |
| COOLDOWN | 熔断冷却中，带解冻时刻 | 持久（48h 倒计时） | 紫（倒计时） |
| QUARANTINED | 本月停采（该平台第 2 次异常） | 持久（跨月） | 红 |
| FAILED | 执行异常终止，现场保留 | 持久 | 红（带复跑钮） |
| DONE | 产物落盘并注册成功 | 持久 | 绿 |

② 迁移条件全表（事件 → 判定逻辑）

| 起点 → 终点 | 事件 | 迁移条件（代码判定） |
| --- | --- | --- |
| `[*]` → PENDING | `node_task` 创建 | Run 到达该节点 |
| PENDING → RUNNING | 启动校验通过 | ① 前置节点 DONE；② 采集类须 N0 台账 intent 已登记；③ compliance 六参数全过；④ 素材路由校验过（client→外部 API 拒绝，公理 A4）；⑤ attended=true 节点已提示用户在场 |
| PENDING → BLOCKED | 启动校验失败 | 上述任一条不满足；写入原因码与「出路」文案（§7.5） |
| BLOCKED → PENDING | 阻塞解除 | 原因码对应动作完成（N0 登记 / 余量恢复 / 重新探测通过 / 改用合规通道）★新增迁移 |
| RUNNING → DONE | 适配器返回成功 | 产物文件存在 + 过 schema + artifact-store 注册成功（三者缺一不可） |
| RUNNING → FAILED | 适配器异常 / 超时 | 异常信息落库；已落盘产物标 `partial`（§2.3） |
| RUNNING → AWAIT_HUMAN | 需人工节点产出就绪 | N4.5 论点校验完成 / N6 候选列表生成 / N8 预填完成 / N9 表单待填 |
| AWAIT_HUMAN → DONE | `approve` / `partial` | 决议落 review_decision；partial 时否决论点标 `rejected` |
| AWAIT_HUMAN → RUNNING | `revise` | 修订意见非空（必填）且未超 2 轮；超轮强制人工定稿 |
| AWAIT_HUMAN → FAILED | `reject` | 驳回原因非空（必填）；产物保留为 `partial` |
| FAILED → COOLDOWN | 熔断判定 | 异常类型 ∈ {验证码, 登录失效, 空数据}（Q1-A §1.8） |
| FAILED → PENDING | 人工复跑 | 非熔断类错误 + 用户点「从失败节点复跑」（可选复用 partial） |
| COOLDOWN → PENDING | 冷却到期 | `now ≥ cool_until`（48h），自动解冻 + Inbox「可复跑」待办；**仅 1 次** |
| COOLDOWN → QUARANTINED | 冷却期内再异常 / 当月第 2 次熔断 | `circuit_breaker.fail_count ≥ 2`（同 platform 同月，Q1-A §1.8） |
| QUARANTINED → PENDING | 月度解冻 | 次月 1 日自动解冻 + **人工确认**（不提供「强制继续」按钮） |

③ 终态定义

| 层级 | 终态 | 说明 |
| --- | --- | --- |
| 节点级唯一成功终态 | **DONE** | 不可逆；产物进入下游 |
| 节点级可恢复终态 | **FAILED / QUARANTINED** | 非终局：FAILED 可复跑，QUARANTINED 跨月解冻；两者都不自动消失 |
| Run 级附注 | **GATE_REVIEW** | 不属节点状态机：阶段末节点 DONE 后 Run 进入 GATE_REVIEW，展示 Q1-A §5.2.1 Gate 材料，人工确认才可创建下一阶段 Run（规则 5） |

状态机规则（对应公理 A1、A4）：

1. **`AWAIT_HUMAN` 是持久状态**：平台重启、会话断开都不丢；用户回来还能继续审。
2. **`revise` 必须带意见**：修订内容与原始论点一起留痕（review_decision 表），供 Q2 复盘「LLM 错在哪」。
3. **`BLOCKED` 必须给原因与出路**：频次超限显示「本周该平台已用 2/3 次、下次可用时间」；未登记台账显示「去 N0 登记（30 秒）」按钮；浏览器不可用显示探测结果 + 三步修复卡；素材路由被拒显示「client 素材仅允许本地推理通道」（公理 A4）。
4. **【新增】`COOLDOWN` 显示倒计时**，到点自动解冻并在 Inbox 生成「可复跑」待办；**`QUARANTINED` 是月度状态**，解冻需人工确认——对应 Q1-A §1.8「连续 2 次异常则本月停采」，v1.0 状态机无此建模。
5. **【新增】阶段级 `GATE_REVIEW`**：每个阶段（P0–P6）末节点 DONE 后，Run 进入 GATE_REVIEW，展示 Q1-A §5.2.1 的 Gate 判定材料（如 P0：落盘正常 + 对标池 ≥30），人工确认后才允许创建下一阶段 Run。v1.0 只有节点级确认，缺阶段级闸门。

### 2.3 断点续跑与幂等【修改：补失败现场保留】

- 每个 NodeTask 完成即注册 Artifact（路径 + 类型 + schema 版本 + material_class）；重跑前先查同 key 产物，存在则跳过（幂等）。
- Run 级别记录「当前激活节点」，平台重启后从该节点恢复——对应 P0 的实际体验：浏览器被回收、会话断开，都不该丢进度。
- **【新增】失败现场保留**：FAILED/QUARANTINED 时已落盘的半成品产物标 `status=partial` 保留于资产库（带灰标），复跑时可选择「复用 partial 续跑」或「废弃重采」。对应 P0 实测：采集中途断连时已落的 13 条内容是有效资产，不应随 Run 失败被丢弃。

---

## 3. 新增节点 N4.5 详细设计（本文档核心）

### 3.1 它解决什么问题

现状：N4 落盘两份 jsonl 后**直接分叉**去 N5（算数字）和 N6（下视频），中间没有「看一眼这批数据值不值得继续」的环节。P0-05 是人工事后补的分析，价值已被验证（三个结论：成本焦虑主旋律 / 求剧名强钩子 / 收藏猛评论弱），但没有进流程——下次采集完还是要人重新写一遍。

N4.5 把这件事变成流水线的**标准动作**：落盘 → 自动统计 → LLM 依 P0-05 模板出分析 → **弹人工确认界面** → 审核通过才放行 N5 固化 / N6。

### 3.2 后端流程（时序）【修改：决议改四档；N5 内核位置明示】

```mermaid
sequenceDiagram
    autonumber
    participant ORC as orchestrator
    participant DRV as DeriveAdapter(N5 内核)
    participant FS as 文件产物(jsonl)
    participant ANLZ as analyzer
    participant LLM as LLM 端点
    participant BUDG as budget
    participant ART as artifact-store
    participant NOTI as notify
    participant U as 用户(前端)

    Note over ORC: 触发：N4 落盘完成事件（产物已注册并过 schema）
    ORC->>DRV: ① 调用统计内核（试算，结果标 draft）
    DRV->>FS: 读 contents/comments.jsonl
    FS-->>DRV: 原始行数据
    DRV-->>ORC: derived_summary.json（中位数/爆款线/收藏率/意向率，draft）
    ORC->>ANLZ: ② 提交两份 jsonl 样本 + 统计 + 高频词 + 意向命中
    ANLZ->>LLM: ③ 第一段 prompt：数据概况（只归纳）
    LLM-->>ANLZ: data_overview / metric_snapshot / audience_snapshot
    ANLZ->>LLM: ④ 第二段 prompt：交叉对比论点（强制带 evidence）
    LLM-->>ANLZ: 论点草稿（≤5 条，三字段）
    ANLZ->>BUDG: ⑤ 本次 LLM 调用记账 ★新增
    ANLZ->>FS: ⑥ 证据回查：aweme_id / 数字逐条核对 ★新增
    FS-->>ANLZ: 核对结果
    ANLZ->>ANLZ: ⑦ 标注「⚠待验证 / ❌引用错误」
    ANLZ->>ART: ⑧ 注册 review_request（md 报告 + findings.json）
    ART-->>ORC: 注册成功（artifact_id）
    ORC->>NOTI: ⑨ 节点状态置 AWAIT_HUMAN
    NOTI->>U: WS 推送「待确认」+ Inbox 待办
    U->>ORC: ⑩ 决议：approve / partial / revise(附意见) / reject
    alt approve
        ORC->>ART: N5 产物固化（draft → ok）★修改
        ORC->>ORC: 生成 N6 候选列表 + 台账预填（N8）
    else partial ★新增
        ORC->>ART: 勾选论点固化；否决论点标 rejected
        ORC->>ORC: N5 固化 + N6 候选照常放行
    else revise
        ORC->>ANLZ: 带修订意见重生成（≤2 轮，记录 diff）
        ANLZ->>ART: 更新 review_request（版本+1）
        NOTI->>U: 重新推送待审（回到 ⑨）
    else reject
        ORC->>ORC: Run=FAILED，记录驳回原因；产物保留为 partial ★修改
    end
```

> **修改标注**：按后端真实调用顺序重绘——① 统计内核试算与 ⑥ 证据回查显式画出对文件产物的读写；⑤ 成本记账、partial 分支为 ★新增；「approve 后 N5 由 draft 固化」「reject 保留 partial 现场」为 ★修改。参与者由 5 个增至 9 个（补 FS / ANLZ / LLM 分离、BUDG、NOTI）。

<details>
<summary>📎 图源备份（与上图完全同源的 mermaid 源码，Markdown 直接渲染）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant ORC as orchestrator
    participant DRV as DeriveAdapter(N5 内核)
    participant FS as 文件产物(jsonl)
    participant ANLZ as analyzer
    participant LLM as LLM 端点
    participant BUDG as budget
    participant ART as artifact-store
    participant NOTI as notify
    participant U as 用户(前端)

    Note over ORC: 触发：N4 落盘完成事件（产物已注册并过 schema）
    ORC->>DRV: ① 调用统计内核（试算，结果标 draft）
    DRV->>FS: 读 contents/comments.jsonl
    FS-->>DRV: 原始行数据
    DRV-->>ORC: derived_summary.json（中位数/爆款线/收藏率/意向率，draft）
    ORC->>ANLZ: ② 提交两份 jsonl 样本 + 统计 + 高频词 + 意向命中
    ANLZ->>LLM: ③ 第一段 prompt：数据概况（只归纳）
    LLM-->>ANLZ: data_overview / metric_snapshot / audience_snapshot
    ANLZ->>LLM: ④ 第二段 prompt：交叉对比论点（强制带 evidence）
    LLM-->>ANLZ: 论点草稿（≤5 条，三字段）
    ANLZ->>BUDG: ⑤ 本次 LLM 调用记账 ★新增
    ANLZ->>FS: ⑥ 证据回查：aweme_id / 数字逐条核对 ★新增
    FS-->>ANLZ: 核对结果
    ANLZ->>ANLZ: ⑦ 标注「⚠待验证 / ❌引用错误」
    ANLZ->>ART: ⑧ 注册 review_request（md 报告 + findings.json）
    ART-->>ORC: 注册成功（artifact_id）
    ORC->>NOTI: ⑨ 节点状态置 AWAIT_HUMAN
    NOTI->>U: WS 推送「待确认」+ Inbox 待办
    U->>ORC: ⑩ 决议：approve / partial / revise(附意见) / reject
    alt approve
        ORC->>ART: N5 产物固化（draft → ok）★修改
        ORC->>ORC: 生成 N6 候选列表 + 台账预填（N8）
    else partial ★新增
        ORC->>ART: 勾选论点固化；否决论点标 rejected
        ORC->>ORC: N5 固化 + N6 候选照常放行
    else revise
        ORC->>ANLZ: 带修订意见重生成（≤2 轮，记录 diff）
        ANLZ->>ART: 更新 review_request（版本+1）
        NOTI->>U: 重新推送待审（回到 ⑨）
    else reject
        ORC->>ORC: Run=FAILED，记录驳回原因；产物保留为 partial ★修改
    end
```

</details>

### 3.3 LLM 分析的两段式 Prompt 设计

**第一段：数据概况（「有什么」）**——纯事实层，LLM 只做归纳不做推断：

| 输入 | 输出（结构化 JSON 字段） |
| --- | --- |
| contents 13 行全量（字段截断到 80 字） | `data_overview`：条数、时间窗、字段覆盖（18/18？非空率）、规模（点赞跨度）、冗余字段提示 |
| derived_summary.json | `metric_snapshot`：中位数、爆款线与命中、收藏率分布、评论率分布 |
| comments 130 行 + jieba 高频词 | `audience_snapshot`：高频词 Top10、意向信号命中率、二级评论缺失说明 |

**第二段：交叉对比（「内容表现 × 观众反馈」）**——论点层，每条论点强制三字段：

```json
{
  "finding": "收藏率 ≥15% 的 9 条内容，评论率全部 <2%——观众在收藏当教程，不在讨论",
  "evidence": ["aweme_id:7701257483843743483 收藏率38.7%/评论率0.9%", "derived_summary.collect_ratio_ge15=9"],
  "action": "下一轮采集优先抓'清单/表格'型内容,验证'可收藏性'假设"
}
```

**论点校验规则（后端代码做，不信 LLM 自觉）**：

1. `evidence` 为空的论点 → 前端标灰显示「⚠ 待验证」，不计入确认依据。
2. `evidence` 里的 aweme_id / 数字 → 后端回查 jsonl 核对，对不上的论点标「❌ 引用错误」。
3. 论点数量上限 5 条——P0-05 实测 3 条就够了，多则稀释。

### 3.4 前端：人工确认界面设计【修改：决议四档化；证据跳转；与 Inbox 打通】

```text
┌──────────────────────────────────────────────────────────────────────┐
│ 数据确认 · Run #12 · T1-W1-00 · douyin/AI短剧            [待你审核] │
│ （来自 Inbox · 已等待 04:32 · AWAIT_HUMAN 永不超时，可随时离开）     │
├───────────────────────────────────────────────────────┬──────────────┤
│                                                       │  本批快照    │
│  ▍报告（Markdown 渲染，P0-05 格式）                   │  ┌────────┐  │
│                                                       │  │ 13 内容 │  │
│  一、这批数据「有什么」                                │  │ 130 评论│  │
│   · 时间窗 10-09 ~ 10-29（20 天）                     │  │ 爆款 2  │  │
│   · 字段 18/18 非空（title=desc 冗余）                │  │ 收藏≥15%│  │
│   · 点赞跨度 3,194 ~ 475,782                          │  │  9 条   │  │
│                                                       │  └────────┘  │
│  二、交叉对比论点（3/3 已验证）         全选 ▣         │              │
│   ▣ ① 成本焦虑是主旋律 ─────── [证据▸]                │  ┌────────┐  │
│   ▣ ② 求剧名=强钩子 ────────── [证据▸]                │  │原始数据 │  │
│   □ ③ 收藏猛评论弱 ──────────── [证据▸][❌引用错误]   │  │jsonl▸  │  │
│                                                       │  │derived▸│  │
│  三、风险与建议                                        │  └────────┘  │
│   · 采样深度 10 条/作品,不足以代表全量评论             │              │
│                                                       │ [通过勾选项] │
│                                                       │ [修改后通过] │
│                                                       │ [驳回重跑]  │
└───────────────────────────────────────────────────────┴──────────────┘
```

交互细节：

| 操作 | 行为 | 留痕 |
| --- | --- | --- |
| **通过（勾选项）**【修改】 | 勾选的论点固化、N5 产物固化、N6 候选列表生成、台账预填、状态 → DONE；未勾选论点标 `rejected` | review_decision(approve/partial) + 逐论点决议 |
| **修改后通过** | 弹修订框，用户改论点/建议 → 后端带意见重生成（≤2 轮）→ 再审 | review_decision(revise) + 修订 diff |
| **驳回重跑** | 必填驳回原因 → Run 标 FAILED，采集参数回显供调整；**已落盘 jsonl 保留为 partial 可复用** | review_decision(reject) + 原因 |
| 点「证据▸」 | 展开 evidence 数组，aweme_id 可点击跳原始 jsonl 行 | — |
| 超时 | 不自动通过——`AWAIT_HUMAN` 永不超时（公理 A1）；页面顶部持续显示已等待时长 | — |

> 快照区故意放**结论数字**而不是图表：审核场景要的是「一眼核对」，不是「看板」。

### 3.5【新增】N4.5 与 B1 的诊断职责边界（防违反 Q1-A §4.3 禁区三）

| 维度 | N4.5（analyzer） | B1 social-account-doctor（P3 起） |
| --- | --- | --- |
| 结论范围 | **单批次数据概况**：这批数据有什么、哪几条值得深挖 | **账号级 / 跨批次归因**：为什么爆、为什么不爆、下周改什么 |
| 产物类型 | `review_request`（analysis-batch） | 周度诊断报告（analysis-account） |
| 署名纪律 | 论点只覆盖本批 contents/comments，**不得跨批次外推** | 账号诊断唯一责任方；N4.5 论点可作为其输入，不得另出账号结论 |
| 禁区对应 | 不产出「可复制公式」（那是 P1 的 B2 主责） | 不重复计算本批概况（直接引用 N4.5 已确认论点） |

一句话：**N4.5 回答「这批货怎么样」，B1 回答「这个号怎么办」**——同一结论不重复产出（Q1-A §4.3 禁区三），争议时回 Q1-A §4.3 四问重判。

---

## 4. LLM 与 AI Agent 在各节点中的角色

### 4.1 角色总表（谁在什么节点干什么）【修改：补 N0/N9 行】

| 节点 | 工具/脚本 | LLM 角色 | Agent 角色 | 人 |
| --- | --- | --- | --- | --- |
| **N0 登记** | ledger | — | 按 Run 参数预填草稿 | **确认登记（30 秒）** |
| N3 采集 | MediaCrawler | — | 进度解析上报 | 触发 + 参数确认 |
| N4 落盘 | artifact-store | — | schema 校验（代码）+ 脱敏 | — |
| **N4.5 分析** | analyzer | **主笔**：概况归纳 + 论点草稿 | **校对**：证据回查、引用核对 | **终审**：四档决议 |
| N5 派生 | _derive_t1.py | — | — | — |
| N6 深挖 | MediaAdapter | — | 候选排序建议（按爆款倍数） | **选片 + 选帧点** |
| N7 建模 | VVDAdapter（有人值守） | **草稿**：narrative_function / variable_slot / original_risk 初填 | schema 校验 + MIT 护栏检查 | **定稿**：逐帧核对后改 |
| N8 闭环 | ledger | — | 预填 12/14 列 | **闭环确认** |
| **N9 视频号** | ManualEntryAdapter | — | 周提醒 + 表单校验 | **填报（30 分钟/周）** |
| P1–P6 各阶段 | — | 见 4.2 | — | 阶段 GATE_REVIEW 终审 |

### 4.2 LLM 的三种用法（边界随用法收紧）

| 用法 | 场景 | LLM 输出地位 | 强制约束 |
| --- | --- | --- | --- |
| **分析型** | N4.5 数据论点 | 草稿 → 人审后成结论 | 证据引用 + 后端回查（§3.3）+ 单批次边界（§3.5） |
| **判别型** | Q1-A §1.7.1 账号性质三判的预判 | 建议 → 人工裁定（铁律：回查 aweme_id） | 三判信号由代码算，LLM 只综合 |
| **生成型** | N7 拉片表语义列、P2 脚本骨架（adapt/compose） | 初稿 → 人改定稿 | 过 Q1-A §2.2 禁忌清单 + originality_guard |

> 与 Q1-A §4.3 路由四问的关系：四问决定「用哪个工具」，本表决定「LLM 在该工具里管到哪一步」。两张表叠加后，任何一步都能回答「这是谁的决定」。

### 4.3 Agent 协作协议（orchestrator 与适配器之间）

- 适配器是**无状态**的：输入参数 + 输出产物路径，不保存上下文；上下文由 orchestrator 的 Run 记录承担。
- 每个 Adapter 必须声明：`can_do[]`、`cannot_do[]`（照抄 Q1-A §4.3「不做」清单）、`prerequisites[]`（如 MediaCrawlerAdapter 依赖 CDP 可用 + N0 已登记）、`cost_estimate`（预计耗时/条数/LLM 调用次数），orchestrator 据此做 BLOCKED 判定。
- **单主责原则进代码**（Q1-A §0.1 纪律一）：同一 NodeTask 只允许一个主 Adapter，补充 Adapter 必须声明独立交付物，否则 orchestrator 拒绝编排。
- **【新增】值守属性声明**：适配器声明 `attended: true/false`。VVDAdapter 为 `true`（对话式，依赖宿主 Agent 在场），orchestrator 在其启动时提示用户「本节点需要你在场约 30 分钟」；`false` 的节点支持「启动后可离开，完成通知」。

### 4.4【新增】素材分级与出网路由强制（公理 A4 的落地）

| 素材级别 `material_class` | 含义 | 允许的通道 | 强制规则（代码级） |
| --- | --- | --- | --- |
| `public` | 公开采集内容（已脱敏） | 全部适配器 | 台账 N0 登记为前提 |
| `own` | 自有素材 | 全部适配器（含 B3 / 外部 LLM） | 过 Q1-A §2.2 禁忌清单 |
| `client` | 客户素材 | **仅 B6 transcript-critic（本地推理）** | 路由到任何外部 API（B3 / 多模态端点）时 orchestrator 直接拒绝并提示「客户素材仅允许本地通道」；P5 案例对外展示另需客户书面授权登记（授权编号挂 artifact） |

- `material_class` 在 Artifact 注册时必填，默认 `public`；升为 `client` 需人工确认（防误标）。
- 脱敏管道（N4 删 nickname/avatar/ip）只对 `public` 自动执行；`client` 素材**不脱敏副本不出本机**，出网检查在 budget 模块留痕（每次 LLM 调用记录素材级别，client + 外部端点 = 拒绝 + 告警）。

---

## 5. 与现有节点及 Skills 的集成方式

### 5.1 适配器的调用方式【修改：新增 SAD 数据层降级链与 ManualEntry 两行】

| Adapter | 底层 | 调用方式 | 已知工程坑（平台封装掉） |
| --- | --- | --- | --- |
| MediaCrawlerAdapter | `Skills/mediacrawler/main.py` | 子进程 CLI（venv python）+ stdout 进度解析 | ① `--crawler_max_notes_count` 只控翻页，量控靠「任务模板默认拆批 3 词/批」+ 频次引擎；② CDP 直连 404 会自动回落（已验证）；③ pypi 走清华镜像 |
| **SAD 数据层降级链【新增】** | social-account-doctor 数据层 | 编排式：浏览器 > opencli > TikHub > mc 逐档尝试，全部失败才 BLOCKED | 仅在 MediaCrawler 登录态失效且已核实「mc」指向时启用（Q1-A §5.1.1 L1 / §5.7-P0）；mc 档只用小号 |
| DeriveAdapter | `scripts/05_reporting/_derive_t1.py` | 进程内 import（纯 Python 无外部依赖） | 计数是 str 需转 int |
| MediaAdapter | MediaCrawler `--type detail` + ffmpeg | 子进程 | `ENABLE_GET_MEDIA` 用后改回 False；抽帧时间点由用户传 |
| VVDAdapter | `Skills/viral-video-decomposer/`（SKILL.md 工作流） | **对话式（经宿主 Agent），attended=true**，产物文件由平台监听目录收取 | 技能名是 `video-structure-analyzer`（Skills/README §3 命名差异）；**页面常驻显示「值守中」状态与预期时长** |
| SADAdapter | `~/.agents/skills/social-account-doctor/` | venv python + 脚本 | bin/mc、bin/tikhub 是 Python 脚本，Windows 须 `python <脚本>`；多模态真实调用待 key |
| **ManualEntryAdapter【新增】** | 平台内置表单 | 表单式（N9 视频号抽样等人工任务） | 字段校验 + 周提醒；抽样表 schema 对齐 Q1-A §1.4 末段「点赞/转发/评论/标题」四列 |

### 5.2 集成的硬规则【修改：规则 2 参数补全为 6 组；新增规则 4、5】

1. **产物握手靠文件 + schema，不靠内存**：所有跨节点传递都经 artifact-store 注册的文件（jsonl/csv/json/md），schema 版本化（brief schema 已有实测教训：required 只留 source+shots）。
2. **频次引擎是采集类节点的强制前置【参数补全】**——六组参数全部进 Redis 计数，超限直接 BLOCKED 并显示余量与下次可用时间：
   - ① 每平台每周 ≤3 次；② 单次 ≤300 条；③ 两次任务间隔 ≥24h（Q1-A §1.8 三条）；
   - ④ **mc 四件套**：30min 冷却 / 10min 退避 / 单实例锁 / 3–6s 随机抖动 + `stale_data` 拦截（Q1-A §5.2.2 P0 第 7 项，P0-04 已代码化）；
   - ⑤ **时段窗**：22:00–次日 08:00 低峰运行，单次时长 ≤40 分钟（Q1-A §1.8）——时段外启动采集类节点给「建议改约到夜间」的二次确认，不强制阻止（人工判断优先）；
   - ⑥ **拆批量控**：任务模板默认「3 词/批、≤2 账号/批」——P0 冒烟实测 `--crawler_max_notes_count` 只控翻页、首页一次返回 13 条，量控不能只靠参数（Q1-A P0 遗留问题 1）。
   - **熔断升级**：单平台当月第 2 次异常（验证码/登录失效/空数据）→ 该平台 Run 全部置 QUARANTINED，次月 1 日解冻 + 人工确认（Q1-A §1.8「连续 2 次异常则本月停采」）。
3. **脱敏在入库前**：字段裁剪（删 nickname/avatar/ip）在 N4 落盘即执行，平台库里不存个人信息（P0-04 四步脱敏的第一步自动化）。
4. **【新增】成本闸门**：每次 LLM/ASR 调用由 budget 模块记账（节点 × 调用次数 × 单价）；月累计 >¥2000 时，后续转录类节点自动降级为 A3 单通道（Q1-A §6 风险表对策原文），并在 Inbox 提示「本月多模态预算已超限，已降级」；季度累计对照 ¥3000–8000 区间出预警。
5. **【新增】降级链显式编排**：采集类节点失败先走 COOLDOWN/熔断，登录态失效场景由 orchestrator 按「浏览器 > opencli > TikHub > mc」逐档重试并留痕用了哪一档——不允许「换工具硬跑」绕过熔断（Q1-A §5.7-P0 切换条款）。

---

## 6. 各阶段数据流转与产物定义（P0–P6 全景）

### 6.1 数据流总图【修改：补 N0 事前闸、N9 横切、N4.5/N5 真实执行序】

```mermaid
flowchart LR
    subgraph P0["P0 准备"]
        A0["N0 台账事前登记 ★新增<br/>（未登记则 N3 BLOCKED）"]
        A0 -->|"已登记·放行"| A3C["N3 T1 采集"]
        A3C --> A1["N4 落盘<br/>contents/comments.jsonl"]
        A1 --> A45["N4.5 分析+人工确认<br/>（内部先跑 N5 内核试算，标 draft）"]
        A45 -->|"① approve/partial 后固化 ★修正执行序"| A3["N5 产物固化<br/>derived.csv"]
        A45 -->|"② approve/partial 后生成候选"| A4["N6 视频+帧<br/>（人工选片）"]
        A4 --> A5["N7 对标卡+brief"]
        A0 & A1 & A5 --> A6[("N8 台账闭环 ★改<br/>（补执行结果，非许可）")]
    end
    subgraph P1["P1 对标"]
        B1[creator 全量+T3 评论] --> B2[transcripts/]
        B2 --> B3[爆款要素清单]
        B3 --> B4[变量槽库+JSON brief 批量]
    end
    subgraph P2["P2 定位"]
        C1[结构卡#1..#N] --> C2[8 条脚本+溯源列]
    end
    subgraph P3P4["P3–P4 起量/迭代"]
        D1[发布数据] --> D2["周度诊断(B1)+阈值校准表"]
    end
    subgraph P5P6["P5–P6 转化/收口"]
        E1[案例三件套] --> E2[Q2 接口 8 项]
    end
    N9["N9 视频号抽样 ★新增横切<br/>（周频人工表单）"] -.->|"分发策略参考"| P3P4
    A5 -->|"结构卡#1"| C1
    A6 -->|"频次/审计"| B1
    B4 -->|"唯一结构来源"| C2
    D2 -->|"砍尾部依据"| E1
```

> **修改标注**：★新增＝N0 事前闸门（含「未登记则 N3 BLOCKED」语义）与 N9 周频横切节点；★修正执行序＝P0 内链路由 v1.0 的「N4 分叉 → N5/N6」改为「N4 → N4.5（内含 N5 内核试算）→ approve/partial → N5 固化 / N6 候选」，N5 不再是 N4.5 的旁路；★改＝N8 标注为「补执行结果」（许可在 N0）。

<details>
<summary>📎 图源备份（与上图完全同源的 mermaid 源码，Markdown 直接渲染）</summary>

```mermaid
flowchart LR
    subgraph P0["P0 准备"]
        A0["N0 台账事前登记 ★新增<br/>（未登记则 N3 BLOCKED）"]
        A0 -->|"已登记·放行"| A3C["N3 T1 采集"]
        A3C --> A1["N4 落盘<br/>contents/comments.jsonl"]
        A1 --> A45["N4.5 分析+人工确认<br/>（内部先跑 N5 内核试算，标 draft）"]
        A45 -->|"① approve/partial 后固化 ★修正执行序"| A3["N5 产物固化<br/>derived.csv"]
        A45 -->|"② approve/partial 后生成候选"| A4["N6 视频+帧<br/>（人工选片）"]
        A4 --> A5["N7 对标卡+brief"]
        A0 & A1 & A5 --> A6[("N8 台账闭环 ★改<br/>（补执行结果，非许可）")]
    end
    subgraph P1["P1 对标"]
        B1[creator 全量+T3 评论] --> B2[transcripts/]
        B2 --> B3[爆款要素清单]
        B3 --> B4[变量槽库+JSON brief 批量]
    end
    subgraph P2["P2 定位"]
        C1[结构卡#1..#N] --> C2[8 条脚本+溯源列]
    end
    subgraph P3P4["P3–P4 起量/迭代"]
        D1[发布数据] --> D2["周度诊断(B1)+阈值校准表"]
    end
    subgraph P5P6["P5–P6 转化/收口"]
        E1[案例三件套] --> E2[Q2 接口 8 项]
    end
    N9["N9 视频号抽样 ★新增横切<br/>（周频人工表单）"] -.->|"分发策略参考"| P3P4
    A5 -->|"结构卡#1"| C1
    A6 -->|"频次/审计"| B1
    B4 -->|"唯一结构来源"| C2
    D2 -->|"砍尾部依据"| E1
```

</details>

### 6.2 产物定义表（每阶段的「完成 = 这些文件存在且过 schema」）【修改：补 scoring_path、material_class、N0/N9 产物】

| 阶段 | 产物 | 类型 | schema/格式 | 下游消费者 |
| --- | --- | --- | --- | --- |
| P0 | **台账草稿行（N0）** | ledger | 14 列中「许可字段」先行 | N3 放行依据 |
| P0 | contents/comments.jsonl | raw | 18/11 字段（P0-05），注册时标 material_class=public | N4.5、N5 |
| P0 | derived.csv + summary.json | derived | 17 列（_derive_t1） | N4.5、N6 候选排序 |
| P0（新增） | review_request.md + findings.json | analysis（**batch 级**） | §3.3 三字段论点 + 逐论点决议 | 人工确认、Q2 复盘 |
| P0 | 对标卡 CSV + brief JSON | asset | 13 列 / brief schema（**R6**：另有 17 列草稿 CSV `_draft.csv` + sidecar `_draft.json`，第 15 列 `待核验` 四档分级） | P2 结构卡 |
| P0 | **评分卡 v2 打分结果【补字段】** | derived | **必含 `scoring_path: A\|B`**（Q1-A §1.6：跨路径分数不可直接比较，判定须注明路径） | P1 深拆名单 |
| P0 | 台账完整行（N8 闭环） | ledger | 14 列（含脱敏/异常） | compliance、Q2 审计 |
| P1 | transcripts/ 数据集 | raw | 三段式 + transcript_status（missing 时不硬猜） | B2 拉片 |
| P1 | 爆款要素清单（12 条） | analysis（**account/要素级，B1/B2 署名**） | 每条带秒点出处 | P2 选题 |
| P1 | 变量槽库 + brief 批量 | asset | brief schema | Q2 生成契约 |
| **横切【新增】** | **N9 视频号抽样表** | raw-manual | 点赞/转发/评论/标题四列 × 10 号 | P3 分发策略 |
| P2 | 8 条脚本（含溯源列） | asset | 四段式 + 抄/改标注 | P3 拍摄 |
| P3–P4 | 周度诊断报告 + 阈值校准表 | analysis（account 级，B1 署名） | B1 输出 + 偏差记录 | P4 减法、Q2 诊断参数 |
| P5–P6 | 案例三件套 + Q2 接口 8 项 | asset（client 素材挂授权编号） | Q1-A §7 清单 | 产品化 |

### 6.3 核心实体（库表草案）【修改：ledger 拆两段、新增 budget/对账字段】

| 实体 | 关键字段 | 说明 |
| --- | --- | --- |
| `run` | id, stage(P0..P6), status（含 GATE_REVIEW）, current_node | 一次流水线执行 |
| `node_task` | run_id, node_key, status(状态机全集), adapter, attended, input_artifacts, output_artifacts, progress_json【新增：进度三要素】 | 节点任务 |
| `artifact` | id, run_id, type, path, schema_version, checksum, **material_class**, **status(ok/partial)**, scoring_path(可空) | 产物注册（幂等依据 + 素材分级 + 失败现场） |
| `review_request` | node_task_id, report_md, findings_json | N4.5 产物 |
| `review_decision` | request_id, action(**approve/partial**/revise/reject), comment, revised_findings, **per_finding_decisions(json)**【新增：逐论点决议】 | 留痕（revise 带 diff） |
| `ledger_entry`【修改】 | task_id, **phase(intent/receipt)**【新增：N0 登记=intent，N8 闭环=receipt，缺 intent 的 receipt 视为违规补录并告警】, 14 列照抄 P0-04 | 事前放行闸门 + 事后闭环 |
| `browser_state` | cdp_ok, login_ok, checked_at | browser-manager 探测快照 |
| **`budget_entry`【新增】** | id, node_task_id, kind(llm/asr), calls, unit_price, amount, month_bucket | 成本台账；月聚合触发降级规则（§5.2 规则 4） |
| **`circuit_breaker`【新增】** | platform, month_bucket, fail_count, state(ok/cooldown/quarantined), cool_until | 熔断与月度停采计数（§5.2 规则 2-⑥） |

---

## 7.【新增章】前端操作路径与体验设计

> 本章回答一个问题：**用户每天打开平台，看到什么、点哪里、等多久、出错怎么办。** 每一条体验要求都给出前后端支撑（§7.6 映射表）。

### 7.1 信息架构：一个收件箱 + 三个工作区

```text
┌─────────────────────────────────────────────────────────────┐
│ 顶栏：🔔 Inbox(3) │ 浏览器:✅已连接 │ 本月预算:¥310/2000      │
├──────────┬──────────────────────────────────────────────────┤
│ 侧栏      │  主区                                             │
│ ▸ Inbox  │  （随侧栏切换）                                    │
│ ▸ 工作台  │   · Inbox：全部「待我处理」聚合列表               │
│ ▸ 资产库  │   · 工作台：P0–P6 阶段进度条 + Run 卡片列表       │
│ ▸ 台账    │   · 资产库：对标卡/brief/拉片表/抽样表            │
│ ▸ 设置    │   · 台账：intent/receipt 双段视图 + 频次余量      │
└──────────┴──────────────────────────────────────────────────┘
```

**设计要点**：Inbox 是默认首页，不是 Run 列表。用户的日常动作是「处理等着我的事」，不是「视察流水线」。Inbox 条目类型只有四种：**待审核**（AWAIT_HUMAN）、**待修复**（BLOCKED，带原因与一键动作）、**可复跑**（COOLDOWN 解冻 / FAILED）、**阶段 Gate 待确认**（GATE_REVIEW）。每条点击进入对应工作页，处理后自动消失。

### 7.2 任务状态可见性

| 场景 | 前端呈现 | 后端支撑 |
| --- | --- | --- |
| 任意时刻「系统整体好不好」 | 顶栏三枚全局徽标：浏览器连接态 / 本月预算消耗 / Inbox 未读数 | `GET /api/browser/state`（60s 轮询）、budget 月聚合、Inbox 计数 |
| 「这个 Run 走到哪了」 | Run 卡片：阶段色块 + 当前节点名 + 状态徽章；详情页为节点时间线（N0→N8，每节点状态 + 耗时） | `GET /api/runs/{id}` + WS `/ws/runs/{id}` |
| 「整个 Q1 走到哪了」 | 工作台顶部 P0–P6 阶段进度条：每阶段显示 Gate 状态（未开始/进行中/待确认/已过） | run.stage + GATE_REVIEW 聚合 |
| 状态徽章语义统一 | 8 态固定配色：PENDING 灰 / RUNNING 蓝(呼吸) / AWAIT_HUMAN 橙(常亮+计数) / BLOCKED 黄 / COOLDOWN 紫(倒计时) / QUARANTINED 红 / FAILED 红(带复跑钮) / DONE 绿 | 状态机（§2.2）单一来源，前端不做状态推断 |
| 视频号等人工周期任务 | Inbox 每周一 09:00 出现「视频号抽样」待办，完成前每周三再提醒一次 | ManualEntryAdapter 定时生成 node_task |

**规则**：用户**永远不需要刷新页面**知道状态变了（WS 推送）；WS 断线时顶栏显示「连接中断，已切轮询」，恢复后自动对账（§7.5-⑤）。

### 7.3 等待与进度反馈

**进度三要素（所有 RUNNING 节点统一呈现）**：`已处理 X / 预估总量 Y · 已耗时 m 分 · 预计还需 n 分`。

| 节点 | 进度来源 | 预估依据 | 等待体验设计 |
| --- | --- | --- | --- |
| N3 采集（1–40 分钟） | 解析子进程 stdout（「已保存 N 条」）+ 产物 jsonl 行数轮询（5s） | 批次数 × 每批预估条数；单次时长上限 40 分钟 | 进度条 + 「可在时段窗内后台运行，完成会进 Inbox」；接近 40 分钟上限时提示「将按上限截断」 |
| N4.5 LLM 分析（1–3 分钟） | analyzer 内部分段回调（概况→论点→校验） | 历史均值 | 分步指示器（①统计②论点③证据回查），卡在哪步看得见 |
| N7 拉片（约 30 分钟/条） | 目录监听：产物文件出现即更新 | attended=true，启动前明示「需你在场约 30 分钟」 | 「值守中」常显条 + 可随时「挂起」（状态存盘，下次继续） |
| N9 抽样（30 分钟） | 表单填写进度（10 号 × 4 列） | 固定 | 表单自动保存草稿，可分两次填完 |

**两条体验纪律**：① 任何超过 60 秒的节点必须给进度或心跳（无进度条则给「仍在运行 · 已耗时 mm:ss」+ 最近一行日志尾部）；② `attended=false` 的节点启动后明确告诉用户「可以离开了」——预期管理比进度条本身更重要。

### 7.4 中间结果的人工干预与回溯

| 能力 | 交互 | 留痕 |
| --- | --- | --- |
| **逐论点决议**（N4.5） | 每条论点独立勾选通过/否决；否决须选原因（证据不足/引用错误/不同意） | per_finding_decisions |
| **修订留痕** | revise 弹diff 视图（原论点 vs 修订后），最多 2 轮，超限强制人工定稿 | review_decision(revise) + diff |
| **N6 候选对比视图** | 候选列表并排展示：封面缩略 + 爆款倍数 + 收藏比 + 评论比 + 高频意向词；点选即触发下载抽帧 | node_task.input 记录选了哪条、依据哪个排序 |
| **Run 级回溯** | 任意两次 Run 可并排对比 derived_summary（中位数/爆款线/收藏比变化）；审核历史按时间线可回放（谁、何时、改了哪条论点） | review_request/decision 全量保留 |
| **失败现场复跑** | FAILED 卡片两个按钮：「从失败节点复跑（复用 partial 产物）」/「废弃重采」 | partial 产物标灰可查 |

### 7.5 异常兜底提示（逐场景）

| # | 场景 | 前端兜底设计 |
| --- | --- | --- |
| ① | 未登记台账就发起采集 | N3 启动按钮即禁用，旁注「先在 N0 登记（30 秒）→」一键跳转，草稿已由 Run 参数预填 |
| ② | 浏览器不可用 / 登录失效 | BLOCKED 卡 = 三步修复：「1. 复制启动命令（一键复制 `chrome --remote-debugging-port=9222 --user-data-dir=C:\AI\chrome-debug`）→ 2. 本人终端执行并扫码 → 3. 点『重新探测』」；探测成功后自动解除 BLOCKED |
| ③ | 频次超限 | BLOCKED 卡显示余量语义化文案：「抖音本周已用 2/3 次，单次余量 287/300 条，下次可跑：周六 22:00 后」 |
| ④ | 熔断 / 月度停采 | COOLDOWN 卡显示倒计时（「47:12:33 后自动解冻」）；QUARANTINED 卡显示「本月已 2 次异常，按方案本月停采（Q1-A §1.8），次月 1 日可申请解冻」——**不提供「强制继续」按钮** |
| ⑤ | WebSocket 断线 | 顶栏黄条「连接中断，已切 5s 轮询」；恢复后自动拉全量状态对账，对出差异则整页刷新一次 |
| ⑥ | 转录失败 / 空数据 | 产物卡标 `transcript_status=missing`，文案「该条无字幕无音轨，已按方案退回标题+互动数，不硬猜」（Q1-A §1.10 规则 4）；不弹错误框 |
| ⑦ | 预算超限 | Inbox 提示「本月多模态已 ¥2,0xx/2000，转录已自动降级为 A3 单通道」；设置页可查看逐月明细 |
| ⑧ | 客户素材误路由 | 启动即拒：「该产物标记为 client 素材，仅允许本地推理通道（B6）。如需外部分析，请先取得客户书面同意并改用自有副本」 |

### 7.6 前后端支撑映射表

| 体验要求 | 前端组件 | API / WS 事件 | 表/字段 |
| --- | --- | --- | --- |
| Inbox 聚合 | Inbox 列表 + 顶栏计数 | `GET /api/inbox`（聚合四类待办）；WS `inbox.add/inbox.resolve` | node_task.status、run.status、circuit_breaker.state |
| 状态徽章与时间线 | 徽章组件 + 时间线组件 | `GET /api/runs/{id}`；WS `node.status_changed` | node_task.status |
| 进度三要素 | 进度条 + 心跳条 | WS `node.progress`（progress_json）；产物行数 `GET /api/artifacts/{id}/stat` | node_task.progress_json |
| 四档决议 + 逐论点 | 确认页（§3.4） | `POST /api/reviews/{id}/decision`（action + per_finding_decisions） | review_decision |
| 修订 diff | diff 视图 | `GET /api/reviews/{id}/history` | review_decision.revised_findings |
| 失败现场复跑 | FAILED 卡双按钮 | `POST /api/runs/{id}/resume?reuse_partial=true` | artifact.status=partial |
| 三步修复卡 | BLOCKED 卡 | `GET /api/browser/state`、`POST /api/browser/recheck` | browser_state |
| 频次余量文案 | BLOCKED 卡 / 台账页 | `GET /api/compliance/quota?platform=` | Redis 计数 |
| 冷却倒计时 | COOLDOWN 卡 | `GET /api/compliance/breakers` | circuit_breaker.cool_until |
| 预算顶栏 + 降级提示 | 顶栏徽标 + Inbox | `GET /api/budget/month`；WS `budget.downgraded` | budget_entry 月聚合 |
| 素材路由拒绝提示 | 启动确认弹窗 | 启动接口 409 返回 `{reason: "material_class=client"}` | artifact.material_class |
| WS 断线降级 | 顶栏黄条 + 轮询 hook | 前端心跳检测 → `GET /api/runs/{id}` 轮询 → 恢复后全量对账 | — |

---

## 8. 技术选型（原 §7，顺延）

| 层 | 选型 | 理由 | 备选 |
| --- | --- | --- | --- |
| 后端框架 | **Django 5（ASGI/Uvicorn）+ DRF** | 与已运维的 TestHub 同构（MySQL 8.4 + Redis 7.4 + Django-Q2），运维心智零成本；DRF 快出 REST | FastAPI（若异步占比过高再迁） |
| 任务队列 | **Django-Q2** | 同 TestHub；节点任务天然是异步 job | Celery（Q2 上量再换） |
| 实时推送 | **Django Channels（WebSocket）+ 前端轮询降级【修改】** | AWAIT_HUMAN 提醒、节点状态/进度变更；断线自动降级 5s 轮询并对账（§7.5-⑤） | SSE |
| 前端 | **Vite + Vue 3 + Pinia + Element Plus** | 与 TestHub 前端同构；进度条/时间线/diff 视图组件现成 | React |
| 图表 | ECharts | 双周报/derived 可视化、Run 对比视图 | — |
| 数据库 | MySQL 8.4（结构化）+ 文件系统（产物） | 产物走文件 + 注册表，不塞库 | PG |
| 缓存/计数 | Redis 7.4 | 频次引擎 + 熔断计数器 | — |

> **【R5 注】M1 本机实现偏差**：本机无 MySQL/Redis 服务，M1 实际用 **SQLite + `circuit_breaker` 库表计数**（功能等价、22/22 单测通过）；代码已留 `PIPELINE_DB=mysql` env 开关，Q2 部署切回上表选型。TestHub 模板本机不存在，配置为**重建同构**而非复用。详见 §9.2.8 偏差说明。
| 进度采集【新增行】 | 子进程 stdout 解析 + 产物文件行数轮询 | 不改 Skills 本体，零侵入 | 给 Skills 提 PR（Q2 再议） |
| LLM | OpenAI 兼容端点（多模态） | 沿用 SAD `.env` 的 `VIDEO_ANALYSIS_*` 配置模式；key 管理与 SAD 一致；**调用统一过 budget 模块记账** | — |
| 部署 | Windows 本机（现阶段）→ Docker Compose（Q2） | CDP 浏览器在本机，平台先行本机跑 | — |

> 选型总原则：**不引入 TestHub 没有的中间件**。本阶段平台的价值在流程与人机协同，不在基础设施炫技。

---

## 9. 落地实施步骤（双轨并行，原 §8 顺延）

### 9.1 里程碑总表【修改：M1/M2 补 R1 新增项；M3 补 N9；风险表顺延至 9.3】【R7 修改：M1/M2/M3 三行按 N-01～N-03 执行回执补状态与内容——M1 轨道A 补「第十步拉片 P0 侧收口」、轨道B 补「browser-manager 唯一真源」、验收标准补「探测并轨 + 环境偏差闭合」；M2 轨道A 补「P1 开工闸门已开 + 三项待决决策」；M3 轨道A 补「拉片草稿链路已闭环」、轨道B 补「N7 promote 闸门已就绪」；M0 与 M4–M6 行不受回执影响，保持原样】

| 里程碑 | 轨道 A（业务，按 Q1-A 计划） | 轨道 B（平台化交付） | 验收标准（两轨同时过） |
| --- | --- | --- | --- |
| **M0（已完成）** | P0 七项动作 + 冒烟验证 | 已有素材：8 节点跑通、P0-05 模板、3 个 schema、台账 | ✅ 2026-10-30 达成 |
| **M1（W1 末）** | 补 P0 收尾：浏览器重启免扫码验证、**词云 pandas+jieba 替代（Q1-A P0 待修项）**、**第十步拉片 P0 侧收口（草稿 ↔ 正式卡配对断裂闭合，`verify` 回 9/9，§9.2.9 N-01/N-02）** | **平台骨架**：run/node_task/artifact/ledger 四表 + 状态机（含 COOLDOWN/QUARANTINED）+ **N0 事前登记** + N3/N4 适配器接真 + **拆批任务模板** + **browser-manager 唯一真源（`probe()` 委托 `start_debug_browser.py`，N-03）** | ✅ **批 1–4 + 批 5 真实在场验收全达成（2026-11-03，主用例①翻 ✅，回执见 §9.2.10）**。**【R6】批 5 的第 3、4 条前置已满足（`--run-batch` 批次清单已产出、浏览器经脚本启动且 5 cookie 通过），剩余只是窗口（首选 W45 周三 11-04）；N-02 已闭合 → **P1 批量拉片开工闸门已开**（§9.2.9）**。**【R7】平台侧探测已并轨为脚本唯一真源（三态逐项一致，脚本缺失归 `cdp_error` 不假报 ok）；环境偏差 #3 已闭合——本机补装 Django 5.2.18 + DRF 3.18.3 后 `python manage.py test core` **22/22 通过、0 失败**（§9.2.9 四）**。**【R8】批 5 真实在场验收已跑前半（2026-11-02）：N3-T1 真跑通过——平台半托管下发命令 → 本机执行 9m13s → 产物注册（contents 67 行 / comments 640 行），N0→N3→N4 全链 DONE；N3-T3 因频次红线「间隔 ≥24h」被引擎按**真实台账**拦截（`interval_24h`，409 + 原因码 + 余量 1/3），顺延至 11-03 12:45 窗口（§9.2.10）**。**【R9】N3-T3 已于 2026-11-03 12:46 真实在场跑通——平台下发 detail 变体命令 → 本机执行 **1m52s**（rc=0）→ 产物注册（contents **1 行** / comments **10 行**，均 `status=ok` / `material_class=public`）→ **N0→N3→N4 全链 DONE**，台账 receipt `violation=false`；**主用例①已达成**（N3-T1 11-02 + N3-T3 11-03 各真跑一次，两条 Run 全链 DONE、产物均注册）→ **M1 由 🟡 翻 ✅**（§9.2.10 七）**。**标准原文：一条 Run 在平台上跑完 N0→N3→N4 并注册产物；未登记时 N3 被 BLOCKED**|
| **M2（W2 初）** | P1：T2 全量 + T3 深挖（**开工闸门已开**，§9.2.9；入池判定口径 / creator 补采轮次 / **景别人工全改的工时**三项决策待裁决，N-07 开工前定） | **N4.5 上线**：DeriveAdapter + analyzer 两段式 prompt + 确认界面（四档决议）+ review 留痕 + **Inbox + 进度上报**——**【R10】前端底座已提前交付（N-05a/N-05b，11-02~11-03）**：Inbox 顶栏徽标、Run 列表节点时间线、任务卡（T1–T4 + 频次余量）、触发流（建 Run→N0 台账→N3 启动→收产物）、浏览器修复卡均已上线并经真实数据联调五项全过（§9.2.10 七）；**M2 剩余核心 = N4.5 本体**（analyzer 接入平台 + review_* 表 + 决议界面） | 真实采集一轮，人工确认走完 approve/partial 全流程；**Inbox 可见 ✅、进度条有数 ✅（R10 提前达成，N-05a/N-05b）**；N4.5 决议全流程待做 |
| **M3（W2 末）** | P1：转录 + 拉片批量（**拉片草稿链路已闭环**：`draft`/`promote`/`verify` 三子命令 + `待核验` 四档分级 + `--require-clean` 闸门；机器标出可疑行、人只核可疑行——N-02 实测逐帧核 7 张图、改 5 行 + 统一 1 行，§9.2.9） | **N6/N7/N9 上线**：候选对比视图 + 一键深挖 + VVDAdapter 收件 + schema 校验 + **视频号抽样表单与周提醒** + **N7 拉片表 promote 闸门已就绪（`--require-clean`，N-02 交付）** | 平台产出 ≥3 份对标卡（含 1 份 LLM 草稿人改）；N9 首轮抽样表入库 |
| **M4（W3）** | P2：8 条脚本 + adapt | **P2 节点化**：结构卡库 + 脚本溯源列管理 + **素材分级路由强制（material_class）** | 脚本在平台生成并带溯源；client 素材路由外部 API 被拒的用例通过 |
| **M5（W3–W8）** | P3–P4：发布 + 周诊断 | **诊断闭环**：SADAdapter（届时 key 应到位）+ 双周报自动生成 + **预算闸门** + **降级链编排** | 周报由平台出，人只改结论；预算超限自动降级用例通过 |
| **M6（W9–W12）** | P5–P6：转化 + 收口 | **资产库 + Q2 接口导出**：8 项接口一键导出 + **GATE_REVIEW 全量启用** | Q2 需求文档由平台数据直接生成 |

### 9.2 M1 并行开工决策记录（原「M1–M2 具体开工顺序」整合重编）

> **决策日期**：2026-10-31　**决策依据**：轨道 A 实际进度（P0 已跑通 N1→N8 全链路）+ 本方案 §2 节点状态机、§5 集成规则、§6 产物定义、§7 前端体验
> **本节与原 9.2 的关系**：原「8 步开工顺序」不再单独成节，已按「并行条件」重新编排为 §9.2.5 的**六批执行序列**——原步号逐一保留在括号内，内容未删减，只调整了先后与并串关系。原 9.2 末尾的 9.3 风险表编号不变。

#### 9.2.1 决策结论（一句话）

**M1 的四个子模块全部具备并行开工条件，轨道 A 无须停下等它。**

原因不是「M1 拆得够细」，而是**轨道 A 已超额完成前置**：本方案给 M1 定的验收口径是「一条 Run 在平台上跑完 N0→N3→N4」，而轨道 A 的 P0 实际已跑通 **N1→N8 全部节点**（含 N4.5 人工确认分析、N6→N8 单条深挖分支），并沉淀了 3 个可复跑的 CLI 脚本、1 个 analyzer 原型、3 份 schema。**M1 要固化的业务内容已全部具备且经真实数据验证，不存在「等业务先行」的空窗期。**

但同时要承认两个边界，不要让绿灯变成盲目乐观：

| 边界 | 内容 |
| --- | --- |
| **唯一硬协调点** | M1 验收环节「N3→N4 跑通」需**本人在场**启动调试浏览器并保持在线（GUI 回收 + 扫码不可代劳，见 §1.3 与 Q1-A §5.2.2 环境事实②） |
| **唯一技术盲区** | `COOLDOWN` / `QUARANTINED` 两条熔断迁移**缺真实触发样本**（P0 只跑过成功采集），只能编码、无法端到端验证，须补「注入式异常钩子」 |

#### 9.2.2 并行条件判定（四个子模块逐个过）

M1 按原 9.2 拆为四块：**① Django 四张表 + 状态机**、**② N0 事前登记**、**③ MediaCrawlerAdapter**、**④ artifact-store + REST**。逐块判断是否具备并行条件：

| 子模块 | 依赖轨道 A 的什么 | 当前是否具备 | 能否并行 | 判断依据（可追溯） |
| --- | --- | --- | --- | --- |
| **① 四张表 + 状态机** | 8 态语义（尤其 `AWAIT_HUMAN` 持久态、`COOLDOWN`/`QUARANTINED` 熔断态） | ✅ **设计已冻结** | ✅ **可立即并行** | §2.2 状态—事件—迁移条件总表已逐条给出代码判定逻辑，无需再等业务结论 |
| **② N0 事前登记** | 台账 14 列字段、频次 6 组参数、双段登记语义 | ✅ **字段与校验已跑通** | ✅ **可立即并行** | `scripts/09_ledger/append_ledger.py` 已在 N8 实跑（`T2-W1-01` 写入成功、重复登记被拒），本模块本质是「把已验证的脚本逻辑搬进 Django」 |
| **③ MediaCrawlerAdapter** | N3/N4 采集命令、CDP 探测、stdout 进度解析、降级链 | ✅ **命令与降级链已固化** | ✅ **可并行**（探测部分全自动；采集执行走半托管） | P0 冒烟实测（1 词 80 秒 / 13 内容 + 130 评论）+ N6→N8 实测（detail + `--get_media yes`）；CDP 404 自动回落 `/json/version` 的降级链已观察到 |
| **④ artifact-store + schema** | derived.csv、两份 jsonl、拉片表、brief 的 schema | ✅ **3 份 schema 已落地** | ✅ **可立即并行** | `video_generation_brief.schema.json`（required 为 source+shots，经官方两示例实测收紧）、拉片表 13 列、台账 14 列均已产出并校验通过 |

> **判定口径说明**：本表「能否并行」问的是「该子模块开工是否被轨道 A 阻塞」，不是「该子模块自身是否有风险」。三个阻塞点见 §9.2.4。

#### 9.2.3 可并行项清单（5 项，可同时开工）

| # | 并行项 | 为什么可以并行 | 复用的既有资产 |
| --- | --- | --- | --- |
| 1 | Django 项目初始化 + 四张表 | 纯后端基建，不碰轨道 A 任何产物 | 复用 TestHub 模板（MySQL 8.4 + Redis 7.4 + Q2） |
| 2 | 状态机编码（8 态 + 迁移条件） | 纯逻辑实现，无外部 IO 依赖 | §2.2 迁移条件总表 + §7.2 状态徽章 |
| 3 | N0 登记模块 | 字段与校验规则可从脚本反向提取，属「搬家」不属「新造」 | `append_ledger.py` 的 isocalendar 同周校验、幂等拒重 |
| 4 | browser-manager 探测部分 | 只读探测，不触发采集 | `P0_W1/_check_douyin_login.py`（5 cookie + 登录按钮 + 标题三判） |
| 5 | artifact-store 的 schema 校验 | 3 份 schema 已存在，直接接入 | `P0_W1/templates/video_generation_brief.schema.json` 等 |

#### 9.2.4 阻塞点与依赖冲突（3 项，必须明写）

| # | 阻塞 / 冲突 | 根因（含实测依据） | 影响 | 对策 |
| --- | --- | --- | --- | --- |
| **B1** | Adapter 的**采集执行**不能做到全自动 | 两条 P0 硬事实：① GUI 浏览器由自动化会话派生启动后会被回收（启动 8 秒内 CDP 可用、下一命令即消失）；② 扫码必须本人在场 | M1 验收「跑完 N3→N4」这一环**必须有人在场** | 按 §9.2.5 批 5「半托管」执行：平台下发命令 + 探测 + 收产物，**不代跑**；验收单独约一次在场窗口（约 40 分钟） |
| **B2** | 四张表与**存量产物**的注册边界未定 | 轨道 A 已产生 `output/cache/dy/*.jsonl`、`P0_W1/cards/*.csv`、`采集台账.csv` 等存量产物，且部分缺 `material_class` / schema 版本字段 | 若全量回填 → 需一次性迁移脚本，拖慢 M1；若完全不回填 → 平台 Run 列表为空，像「没用过」 | **M1 只注册新产生产物，P0 存量不回填**；平台另设「历史归档」只读入口，指向现有目录 |
| **B3** | `COOLDOWN` / `QUARANTINED` 无真实触发数据 | 触发条件为「验证码 / 登录失效 / 空数据」，P0 只跑过成功采集（1 次冒烟 + 1 次单条深挖），**没撞到过熔断** | 两条迁移「写完但没验证过」，属盲区 | 状态机照常编码，另加**注入式测试钩子**（伪造 `fail_count` / `cool_until`）做端到端模拟；M1 验收必须包含该用例 |

> **一条容易忽略的连带冲突**：频次校验逻辑当前存在两份——`append_ledger.py` 里一份、M1 的 `compliance` 模块将新写一份。若不管，会出现「脚本说可以、平台说超限」的打架。处置见 §9.2.6 约定 3。

#### 9.2.5 六批执行序列（原 8 步重排，原步号保留）

编排原则：**先无依赖 → 后依赖人**；同批内可并行，批间按依赖箭头推进。

| 批次 | 内容（原步号） | 依赖 | 需人在场 | 完成判定（可勾选） |
| --- | --- | --- | --- | --- |
| **批 1**<br>可立即 | Django 项目初始化（原 1）+ 四张表 run/node_task/artifact/ledger_entry + 状态机 8 态 + REST `POST /api/runs`、`GET /api/runs/{id}`（原 2） | 无 | ❌ | `migrate` 通过；能创建一条 Run 并查到节点状态；状态机迁移单测覆盖 8 态 |
| **批 2**<br>与批 1 并行 | artifact-store：文件监听 + schema 校验 + material_class + partial 保留，先接 derived.csv 与两份 jsonl（原 5） | 依赖批 1 的 artifact 表 | ❌ | 一份真实 jsonl 能被注册、schema 不符能被拒、partial 能标灰 |
| **批 3**<br>与批 1/2 并行 | **N0 事前登记**（原 3，双段登记）+ Inbox **后端聚合接口**（原 6 的后端部分） | 依赖批 1 的 ledger 表 | ❌ | 未登记时 N3 返回 `BLOCKED` + 原因码 + 出口文案；`GET /api/inbox` 能列出待办 |
| **批 4**<br>与批 1/2 并行 | MediaCrawlerAdapter **探测部分**（原 4 前半）：子进程封装骨架 + browser-manager 探测 | 依赖批 1 | ❌ | `GET /api/browser/state` 能正确区分「端口无监听 / 有监听但 CDP 404 / CDP 可用且已登录」三态 |
| **批 5**<br>需在场 | MediaCrawlerAdapter **采集执行**（原 4 后半）：stdout 进度解析 + 半托管下发命令 + 收产物 | 依赖批 2/3/4 全绿 | ✅ **需要** | 一条 Run 跑完 N0→N3→N4 并注册产物（**M1 验收动作**） |
| **批 6**<br>M2 首日 | analyzer 第一段 prompt 先行（原 7）+ 确认界面「只读报告 + 三按钮」（原 8） | 依赖批 5；analyzer 已有原型 | ❌ | 报告能在页面渲染；三按钮可写回 review_decision |

> 原步 7 的第二段（论点 + 证据回查）与原步 8 的四档决议 / 证据展开 / revise diff，按原计划留在 **M2** 内迭代，不在 M1 范围。

#### 9.2.6 四条协调约定（双轨不打架）

| # | 约定 | 具体做法 | 违反后果 |
| --- | --- | --- | --- |
| 1 | **产物路径以轨道 A 现有目录为准** | artifact-store 直接注册 `output/media/dy/{id}/`、`output/cache/dy/`、`P0_W1/cards/`、`P0_W1/templates/采集台账.csv`，**不另立一套新目录** | 平台说一个路径、业务脚本写另一个路径，产物永远对不上 |
| 2 | **台账「读 CSV 校验 + 写库登记」，不做双写** | M1 阶段 N0 读现有 CSV 做频次校验、写 `ledger_entry` 表；CSV 降级为过渡输入，Q2 切纯库 | 两处同时写会互相覆盖，台账失去「唯一凭证」地位 |
| 3 | **频次校验单一真相源 = M1 的 compliance 模块** | `append_ledger.py` 的校验逻辑在 M1 上线后**逐步退役**，只保留写 CSV 能力 | 出现「脚本放行、平台拦截」的双口径，合规结论不可信 |
| 4 | **不预开发纪律（§9.3 风险表同名项）** | M1 只固化 N0/N3/N4 三个**已跑通**节点；N4.5/N6/N7/N9 的代码不提前写进 M1 | 平台开发挤占内容产能，且会固化了还没验证过的设计 |

#### 9.2.7 M1 验收口径（三条，缺一不算过）

1. **主用例**：一条 Run 在平台上跑完 **N0→N3→N4** 并成功注册产物（批 5，需在场一次）。**【R5 补注】自 R3 起主用例扩为 N3-T1 与 N3-T3 各跑一次（§9.4.2 第 5 项），两者均有 P0 实测前科。**
2. **负向用例**：未做 N0 登记时，启动 N3 必须返回 `BLOCKED` + 原因码 + 「去 N0 登记（30 秒）」出口，而非直接失败。
3. **盲区用例**：用注入钩子伪造 `fail_count ≥ 2` 与 `cool_until`，验证 `FAILED → COOLDOWN → QUARANTINED` 两条迁移与倒计时显示正确（补 §9.2.4-B3）。

> **与 9.1 里程碑表的对应**：本节不改变 9.1 对 M1 的验收标准，只回答「怎么排、谁先谁后、哪一步必须人在场」。原表 M1 行「补 P0 收尾（浏览器重启免扫码验证、词云 pandas+jieba 替代）」仍属轨道 A，可与批 1–4 完全并行。

#### 9.2.8【新增】M1 执行回执（R5，2026-11-01；体例对齐 Q1-A §5.2.2「P0 执行回执」）

**交付物**：`platform/`（Django 5.2 工程，13 个 REST 端点，22 个单元测试），交付说明与操作指引见 `platform/README.md`。

**一、批次核对表**（完成判定照引 §9.2.5 原文，只写可复核证据）

| 批次 | 完成判定（§9.2.5 原文） | 实际证据 | 结论 |
| --- | --- | --- | --- |
| 批 1 | `migrate` 通过；能创建 Run 并查节点状态；状态机单测覆盖 8 态 | migrate OK；`StateMachineTest` 7 用例覆盖 8 态 15 迁移（含 revise 无意见被拒、reject 无原因被拒、非法迁移被拒） | ✅ |
| 批 2 | 真实 jsonl 能注册、schema 不符被拒、partial 能标灰 | `ArtifactStoreTest` 4 用例：注册 + 幂等跳过、坏 jsonl 抛 `bad_jsonl`、缺文件抛 `missing`、partial 置灰 | ✅ |
| 批 3 | 未登记时 N3 返回 BLOCKED + 原因码 + 出口文案；`/api/inbox` 列出待办 | API 实测返回 `reason_code=no_ledger_intent` +「去 N0 登记（30 秒）」；Inbox 聚合「待修复」正确入列；重复登记返回 409 | ✅ |
| 批 4 | `/api/browser/state` 区分三态 | 实测恰逢 9222 有监听但 CDP 404，正确报 `cdp_error` + 修复命令（三态之二经实况验证）**【R6】探测实现已统一：平台 `probe()` 委托 `scripts/lib/start_debug_browser.py`（唯一真源），三态逐项一致；脚本加载失败时归入 `cdp_error` 不假报 ok** | ✅ |
| 批 5 | 一条 Run 跑完 N0→N3→N4 并注册产物 | **机械验证通过**（`FullFlowMechanicalTest`：mock 浏览器探测 + 真实 jsonl 注册 + N4 自动 DONE）；命令计划按 3 词/批自动拆 + 3–6s 抖动 | 🟡 封装完成，**真实在场验收待约窗口**（B1） |
| 批 6 | — | 属 M2 范围，未开工 | ⏸ |

**二、验收口径核对**（§9.2.7 三条）

| 口径 | 状态 | 证据 |
| --- | --- | --- |
| ① 主用例（R5 扩为 N3-T1 + N3-T3 各跑一次） | 🟡 机械验证通过；**真实在场验收待约**（频次引擎对真实台账生效，窗口须与上次 douyin 任务间隔 ≥24h） | 测试见上表批 5；操作指引见 `platform/README.md` §5 |
| ② 负向用例 | ✅ 通过（单测 + API 实测双重验证） | `test_n3_blocked_without_intent` + 冒烟返回原文 |
| ③ 盲区用例 | ✅ 通过（5 个注入用例） | 冷却 48h 倒计时实测 >47h；当月第 2 次 fuse → 任务置 QUARANTINED；次月解冻需 `confirm=true` |

**三、执行中的三处修正**（现象 → 修正 → 对设计的反哺）

1. **台账 CSV 混写**：真实台账存在 `13（+130 条评论）` 手写值，`int()` 直接崩 → 改前导数字提取（`_lead_num`）→ 反哺：§5.2 规则 2 的频次引擎必须容忍人工台账的非规范写法。
2. **守卫顺序**：前置节点检查若先于台账检查，「未登记」会被报成「前置未完成」→ 台账 intent 判定前移 → 反哺：证明 §2.2 规则 3「BLOCKED 必须给原因与出路」中**原因码的措辞本身就是验收口径**，不能含糊。
3. **产物目录名**：真实 MediaCrawler 落盘为 `data/douyin/jsonl` 而非 `data/dy/` → 扫描与测试对齐 → 反哺：§9.2.6 约定 1「产物路径以轨道 A 现有目录为准」应以实际落盘目录为最终口径。

**四、偏差说明**（如实记录，不改设计结论）

| # | 偏差 | 处置 |
| --- | --- | --- |
| 1 | TestHub 配置模板未复用：本机全盘检索无 TestHub 代码库（仅有评审文档） | 按 §8 技术选型表**重建同构配置**；若日后找到模板可对比合入 |
| 2 | 默认 SQLite 而非 MySQL 8.4：本机无 MySQL/Redis 服务 | M1 用 SQLite + `circuit_breaker` 库表计数；`PIPELINE_DB=mysql` env 开关已备，Q2 部署切换（§8 对应行已加注） |

### 9.2.9【新增】N-01～N-03 执行回执（R6，2026-11-01）

来自《平台端下一阶段执行方案_M1收口与M2启动_v1.0.md》的三项任务卡（本周关键路径 `N-01 → N-02` 与 `N-03 → N-04` 的前段）。
**三项全部闭环**；体例对齐 §9.2.8 与 Q1-A §5.2.2「执行回执」。

**一、三项结果**

| 任务 | 目标 | 实测结果 | 判定 |
| --- | --- | --- | --- |
| **N-01**<br>备份机器原始草稿 | 为验收 #9 保留**非空**验收集（机器原始草稿会被重跑覆盖，而 #9 恰恰需要它） | `_draft_raw_run4.csv`（5,383 B，SHA256 `c2ab7eea…`）+ `_draft_raw_run4.json`（17,535 B，SHA256 `19022d35…`）落盘，与当轮 `_draft.csv`/`_draft.json` **逐字符一致**（含 S02=关键行）；台账未登记（非采集任务） | ✅ |
| **N-02**<br>闭合草稿↔正式卡配对断裂 | `verify` 附加#4 恢复 PASS，总验收回 9/9（P1 开工闸门） | 断裂实为 **4 行**（S02/S04/S05/S06），非原估的 1 行——因附加#4 早先只比「关键/失败」行（口径与 §5 验收 #10 原文「**每行**」不符）→ 已改逐行比对，4 行全暴露。人工逐帧核 7 张图、改 5 行 + 统一 1 行，分布 无5/轻微3/关键1 → **无9/轻微0/关键0**；`promote --force --require-clean` exit 0 → **`verify` 通过 9/9**，`make_card check` ✓ 语义完整度 100%，§5 十条判定 **10 过 / 0 不过 / 0 空真** | ✅ |
| **N-03**<br>`start_debug_browser.py` 平台化 | 消除脚本与平台两份同口径代码的漂移 | ① `browser_manager.probe()` 已**委托**脚本三态实现（唯一真源，平台侧不再自带），三态逐项一致，脚本缺失时归 `cdp_error` **不假报 ok**；② `--kill-squatter` 双闸门（调试实例拒绝 kill + `--yes-kill` 二次确认）；③ `--run-batch` 产出批次清单（抖音 4 批×3 词 + 小红书 2 批×5 词，每批附采集命令与台账命令）；④ 登录态失效自愈引导（三步可执行） | ✅ |

**二、交付物清单**

| 档 | 路径 | 说明 |
| --- | --- | --- |
| 代码 | `scripts/08_asset/fill_card.py` | AI 拉片草稿生成（`draft`/`promote`/`verify` 三子命令）；含 `待核验` 四档分级与 `--require-clean` 闸门 |
| 代码 | `scripts/lib/start_debug_browser.py` | 调试浏览器：WMI 常驻启动、三态探测、`--run-batch`、`--kill-squatter` 双闸门、登录态自愈 |
| 代码 | `platform/core/browser_manager.py` | **改为委托脚本**（N-03 的唯一真源改造） |
| 代码 | `scripts/08_asset/make_card.py` | 抽出 `derive_rows()` 供复用，行为不变 |
| 单测 | `scripts/tests/test_fill_card.py`（67）/ `test_start_debug_browser.py`（29）/ `test_browser_manager_parity.py`（8） | 全量 **163 passed / 1 skipped**（2026-11-01 记录）；**【R7】补装 Django 后复跑为 164 passed / 0 skipped**——原 skipped 的平台一致性用例（skip 条件为「平台代码不在」）已实跑 **8/8 PASSED** |
| 产物 | `P0_W1/cards/_draft_raw_run4.{csv,json}` | N-01 的常设验收集（含 S02=关键行） |
| 产物 | `P0_W1/cards/对标卡-dy-7700063781140942080_draft.csv`（17 列）+ `_draft.json`（sidecar） | 人工抽检后的草稿（SHA256 `22dec42a…`） |
| 产物 | `P0_W1/cards/对标卡-dy-7700063781140942080_confirmed.csv`（13 列）+ `_confirmed_brief.json` | promote 产物，与草稿**同源**（SHA256 `07a90c56…`） |
| 产物 | `output/review/batch_plan_*.md` | N-04 可直接照跑的采集批次清单 |
| 文档 | `P0-06` §7.5 补注·续 / §7.6 / §7.1；`Q1-A` 遗留表；`P0-07` §7.1；`platform/README.md` §4.1；本节 | 回写四份 + 本文档 |

**三、不可改动的两个哈希不变量（本轮未动，已写成单测常量）**

```
e993dd0c3170ba564d1ca9b6e7b1d7f0eccbf7e07d2d323ff071af8755950e9b  对标卡-dy-7700063781140942080.csv（人写的正式卡）
5b14615e3464ef6898ce4acab2597b4544270272376b0771dedafa16df9b4142  对标卡-dy-7700063781140942080_vvd草稿版.csv（基准）
```

**四、一处环境偏差（如实记录，不改设计结论）**

| # | 偏差 | 处置 |
| --- | --- | --- |
| 3 | **本机未装 Django**（2026-11-01 记录：系统 3.13 / mediacrawler venv / SAD venv 三个环境均无 django，pip 安装因网络受限未完成） | §9.2.8 的「22/22 单测通过」是**当时环境**的记录，非本机现状。故 N-03 的一致性验证改用**不依赖 Django** 的方式（stub 掉 `django.conf.settings`）——**验收标准未被削弱**（三态一致 / 字段契约 / 脚本缺失降级 / 平台不得自带探测逻辑 四条断言全在，8 个用例）；装上 Django 后补跑 `python manage.py test core`。<br>**【R7 已闭合，2026-11-02】** 本机 pip 装上 Django 5.2.18 + DRF 3.18.3 + jsonschema 4.26.0（`platform/README.md` §6 列的三项依赖齐备），`python manage.py test core` 实跑 **22/22 通过、0 失败**（2.5s）；N-03 一致性用例由「skip（平台代码不在）」转为**实跑 8/8 PASSED**，`scripts/tests` 全量由 163 passed / 1 skipped 变为 **164 passed / 0 skipped**。**设计结论未变**：唯一真源改造与 `--require-clean` 闸门均按原口径实现，偏差影响范围仅限「平台侧测试能否在本机复跑」这一条 |

**五、对设计的两处反哺（不是 bug，是设计该跟着改）**

1. **验收口径必须与实现逐字对齐**：§5 验收 #10 原文写「每行 `note` 以 `待核验：{等级}｜` 开头」，但实现只比「关键/失败」行——**口径不一致时，检查会在该判 FAIL 时静默通过**（N-02 的 3 行断裂就是这么漏掉的）。凡是写成「每行/每个/全部」的验收项，实现必须逐字对齐，不能取子集。
2. **「轻微」档不等于「没事」**：N-02 实测 3 行「轻微」里，**S06 的错误与「关键」行同级**（把「围坐分食」说成「相互搀扶」）。若只按「关键」行抽检，这一行会漏进正式卡 → §2.1 N7 行的分级语义须按「轻微也要人眼过一遍」执行。

**六、给 N-04 与 P1 的状态**

- **N-04（批 5 真实在场验收）**：第 3、4 条前置**已满足**（批次清单已产出、浏览器经脚本启动且 5 cookie 通过）；剩余只是窗口——首选 W45 周三 11-04（与 11-01 的 T1-W1-01 间隔 ≥24h 已满足）。⚠️ **频次预算**：W45 本周 douyin 已用 4/3 次（超 1 次），N-04 占 2 次（T1+T3）后本周到头。
- **P1（Q1-A 侧批量拉片）**：**开工闸门已开**（N-01 + N-02 闭环，§5 十条 10 过 / 0 空真）。但 P1 自身的三项决策仍待定（P0-07 §7.2）：入池判定只用 32 个实测频次账号、creator 补采轮次、**景别人工全改的工时**——最后一条提醒：别按「抽检 3 分钟」估，景别这列每条都要人工细化。

### 9.2.10【新增】N-04 真实在场验收回执（R8，2026-11-02；R9 补 T3 实测与最终判定，2026-11-03）

来自《平台端下一阶段执行方案_M1收口与M2启动_v1.0.md》的 **N-04（🔴 本人，Gate 级）**——把 M1 主用例从 🟡 翻 ✅ 的那条路径。**本次为部分达成**：T1 真跑通过；T3 因频次红线顺延到次日窗口。体例对齐 §9.2.8 / §9.2.9。

**一、前置检查（4 条，逐条实况核对）**

| # | 前置（§三 N-04 原文） | 实测 | 结论 |
| --- | --- | --- | --- |
| 1 | 与上次 douyin 采集任务间隔 ≥24h | 上次为 2026-11-01（产物时间戳 11:51 / 12:15），本次 11-02 12:37 起 → 实际间隔 **24h22m** | ✅ |
| 2 | W45 本周 douyin 采集预算 ≤3 次 | 引擎实测 `weekly_used=0/3`。**口径更正**：11-01 的 4 次属 **W44**（已记「超上限 1 次」异常），W45 到本次为止是 **0** 次——此前文档写的「W45 已用 4/3」属周次错记，已订正 | ✅ |
| 3 | N-03 完成（`--run-batch` 批次清单，免看屏幕抄命令） | 清单在 `output/review/batch_plan_20261101_1910.md`；本次命令改由**平台侧** `adapters.build_commands` 生成（比脚本清单更靠前一步） | ✅ |
| 4 | 浏览器经脚本启动且 `check_login()` 5 cookie 通过 | 脚本 WMI 拉起 Chrome 155（pid 8436，CDP 就绪）；`--check` → **登录态就绪 5/5**（`passport_csrf_token` / `sessionid` / `sessionid_ss` / `sid_tt` / `uid_tt`）；平台侧 `GET /api/browser/state` 亦返回 `state=ok, login_ok=true` | ✅ |

**二、N3-T1 真跑结果（主用例①的前半）**

| 项 | 实测 |
| --- | --- |
| 平台下发 | `POST /api/runs/create` → `POST /api/ledger/intent` → `POST /api/runs/1/nodes/N3/start` 全部 2xx；下发命令 `uv run main.py --platform dy --lt qrcode --type search --keywords "AI短剧,AI漫剧,短剧制作" --crawler_max_notes_count 20 --get_comment yes --save_data_option jsonl`，抖动 4.4s |
| 执行 | 本机终端跑 MediaCrawler（CDP 接管既有登录态、**免扫码**），耗时 **9m13s**，rc=0，`Douyin Crawler finished` |
| 收产物 | `POST collect` → `collected=true`；**N3 → DONE、N4 → DONE**，Run `current_node=N4` |
| 注册 | artifact-store 新增 2 条：`search_contents_2026-11-02.jsonl`（**67 行**）、`search_comments_2026-11-02.jsonl`（**640 行**），`status=ok`、`material_class=public` |
| 台账 | `POST /api/ledger/receipt` → 201，`violation=false`；库内台账 2 条（intent + receipt）。**CSV 未双写**（§9.2.6 约定 2：CSV 降级为过渡输入，Q2 切纯库） |

**三、N3-T3 的处置（未达成项与原因）**

| 项 | 内容 |
| --- | --- |
| 现象 | `POST /api/runs/2/nodes/N3/start` → **409**：`reason_code=interval_24h`，`与上次任务（T1-W1-02）同日，间隔 <24h（本周已用 1/3 次）` |
| 判定 | **不是缺陷，是红线生效**：§5.2 规则 2-③「两次任务间隔 ≥24h」。主用例①要求「N3-T1 与 N3-T3 各跑一次」，而这两条**各占一次频次预算**，故主用例①实际需要**两个跨日窗口**，不能压在同一场（执行方案 §1.4 策略要点 5「频次红线优先于验收进度」） |
| 处置 | 顺延至 **11-03 12:45** 窗口（已排一次性自动化）。平台侧准备今日已完成：Run id=2、N0 intent 已登记、detail 命令已验证生成正确 |
| 顺带收获 | 该拦截是**验收负向用例的现网（非 mock）实证**：守卫链对**真实台账**生效，返回 409 + 原因码 + 频次余量 |

**四、执行中补齐的两处 M1 实现缺口（批 5 兑现所必需，非预开发）**

| # | 缺口 | 现象 | 处置 |
| --- | --- | --- | --- |
| 1 | **N3 缺 detail 变体** | `build_commands` 只按 `--keywords` 生成命令，而 §9.2.7 口径① 要求 N3-T3（detail）也真跑一次；MediaCrawler 的 detail 参数是 `--specified_id`，**不是** `--keywords` | 补 detail 变体 + 变体白名单：creator（T2）按 §9.5.3「不预开发」明确 BLOCKED（`unsupported_mode` + 出路文案）；detail 缺内容 ID → BLOCKED（`bad_params`） |
| 2 | **平台名口径漂移** | Run 参数的 `platform` 取 "dy" 则台账查不到历史（频次检查失真）；取 "douyin" 则 MediaCrawler CLI 不认——而 jsonl 真实落在 `data/douyin/jsonl/`（`data/dy/` 只是媒体下载目录） | 拆成两个口径：Run 参数与台账/落盘用 `douyin`，CLI 侧用 `MC_PLATFORM_ID` 映射到 `dy`；补单测钉住 |
| — | 用例数 | 22 → **26**（新增 4 个：detail 变体 / creator 拒绝 / detail 缺参 / 平台名映射） | `python manage.py test core` **26/26 通过** |

**五、对验收口径的一条实测注记（不改结论）**

§9.2.7 口径①原文为「N3-T1 与 N3-T3 各跑一次」。实测结论：**两条各占一次频次预算，两窗口之间须 ≥24h** → 口径①的执行成本是**两个跨日窗口**（T1 约 10 分钟、T3 约 3–5 分钟），而非原估的「一个 40 分钟窗口」。本轮已用一次窗口完成 T1，T3 顺延至 11-03。

**六、当前判定**（R9 更新：口径①已翻 ✅）

| 口径（§9.2.7） | 状态 |
| --- | --- |
| ① 主用例（N3-T1 + N3-T3 各跑一次） | ✅ **全达成**（2026-11-03）：N3-T1（11-02 12:37）+ N3-T3（11-03 12:46）各真跑一次，两条 Run 的 N0→N3→N4 **全链 DONE**、产物均已注册、台账 receipt 均 `violation=false` → **M1 由 🟡 翻 ✅** |
| ② 负向用例 | ✅ 通过，且本轮拿到**现网（非 mock）**证据：间隔不足 → 409 + 原因码 + 频次余量 |
| ③ 盲区用例 | ✅ 通过（5 个注入用例，本轮未改动） |

**七、R9 补记：N3-T3 真实在场实测（2026-11-03，第二个跨日窗口）**

**前置解锁**：11-03 12:45 查 `GET /api/compliance/quota?platform=douyin` → `blocks=[]`（`interval_24h` 已放行）、`weekly_used=1/3`、`warns=[time_window]`（**仅告警不阻断**，符合 §5.2 规则 2-⑤「窗口外只警告，人工判断优先」）；`python manage.py test core` → **26/26 通过**；脚本 `--check` → **登录态就绪（5/5 cookie）**；平台 `GET /api/browser/state` → `state=ok, login_ok=true`；`GET /api/browser/preflight` → `ok=true, blocking=false`。

**执行链路（全部用平台下发的命令原文，未自行改写）**

| 步骤 | 实测 |
| --- | --- |
| 启动 | `POST /api/runs/2/nodes/N3/start`（`{"semi_managed":true}`）→ **200**，`started=true`；平台先 `resolved` 再重走守卫链，**本次放行**；下发命令 `uv run main.py --platform dy --lt qrcode --type detail --specified_id "7673851043746221352" --get_comment yes --save_data_option jsonl`（cwd=`Skills/mediacrawler`，抖动 5.10s） |
| 执行 | 本机终端按原文跑 MediaCrawler（CDP 接管既有登录态、**免扫码**），**1m52s**（12:46:33 → 12:48:25），**rc=0**，`Douyin Crawler finished` |
| 收产物 | `POST /api/runs/2/nodes/N3/collect` → `collected=true`；**N3 → DONE、N4 → DONE**，Run#2 `status=DONE`、`current_node=N4` |
| 注册 | artifact-store 新增 **2 条**：`detail_contents_2026-11-03.jsonl`（**1 行**）、`detail_comments_2026-11-03.jsonl`（**10 行**），均 `status=ok`、`material_class=public` |
| 台账 | `POST /api/ledger/receipt` → **201**，`violation=false`；`count=11`（1+10）、`minutes=1.9`；库内台账 5 行（T1-W1-02 intent+receipt、T3-W1-01 intent+receipt、T1-20261102-2113 intent） |

**采集内容**：目标为 T1-W1-01 爆款候选《AI短片〈反正也没时间活〉》（aweme_id `7673851043746221352`），contents 1 条 + 评论 10 条（`creator_hash` 已哈希、昵称已脱敏）。

**两条口径订正（R9，据实记录，不改设计结论）**

| # | 订正项 | 原记录 | 实测 |
| --- | --- | --- | --- |
| 1 | 引擎的 `interval_24h` 判定粒度 | §二.5 与本节五均按「真实 ≥24h」写「最早 11-03 12:37 后」 | 平台 `compliance.check_frequency` 实为**日期粒度**（`(today - last[0]).days < 1`）→ **11-03 00:00 后即放行**。本次**按更严的纪律执行**（12:46 起，距 11-02 12:47 落产物约 24h00m），未利用引擎的宽松粒度 |
| 2 | `POST /nodes/N3/start` 的返回结构与前端「前置脚本步骤」区块 | 交接单 §8.3 记「返回 `{started, semi_managed, commands, node}`，**不含** `preflight` → 前端该区块**恒为空**」 | **该偏差不成立**。现码 `orchestrator.start_node` 返回 `{started, semi_managed, commands, **preflight**, node}`，`node.progress.preflight` 为 **1 步数组**；浏览器实测点 Run#2 的 N3 节点，弹层**「前置脚本步骤（先跑它，再跑采集）」区块正常渲染**（显示 `python "scripts\lib\start_debug_browser.py" --check`）。**前端未改一字**，偏差结论作废 |

**八、交付物**

| 档 | 路径 | 说明 |
| --- | --- | --- |
| 产物 | `Skills/mediacrawler/data/douyin/jsonl/search_contents_2026-11-02.jsonl`（67 行）/ `search_comments_2026-11-02.jsonl`（640 行） | N3-T1 真实采集产出，已注册 |
| 产物 | `Skills/mediacrawler/data/douyin/jsonl/detail_contents_2026-11-03.jsonl`（1 行）/ `detail_comments_2026-11-03.jsonl`（10 行） | **N3-T3 真实采集产出（R9），已注册** |
| 产物 | `platform/db.sqlite3` | Run 1（N3-T1，全链 DONE）+ Run 2（N3-T3，**全链 DONE**）+ 台账 intent/receipt（5 行） |
| 代码 | `platform/core/adapters.py` | 补 detail 变体 + `MC_PLATFORM_ID` 映射 |
| 代码 | `platform/core/orchestrator.py` | 守卫链补变体白名单（creator / detail 缺参 → BLOCKED + 出路） |
| 单测 | `platform/core/tests.py` | 22 → 26 例，全量 **26/26 通过**（R9 复跑仍 26/26） |
| 文档 | 本节 + §9.1 M1 行 + 执行方案 N-04 卡 + `platform/README.md` §4.2 | 回写四处 |

> **一条条件性 skip 的说明（避免被当成回归）**：`scripts/tests` 全量在本轮跑出 **163 passed / 1 skipped**（此前 164 passed / 0 skipped）。被跳过的是 `test_fetch_video.py:196`，其**自身 skip 条件**为「本机 9222 正在监听（调试浏览器开着），此用例不适用」——本轮为 N-04 前置拉起了调试浏览器，故该用例按设计跳过；浏览器未启动时复跑为 164 passed / 0 skipped。**与本轮改动无关，也非失败**。证据回查 `_verify_r13_claims.py` 仍为 **26 项通过 / 0 项不符**（其断言为「零失败且用例数 ≥142 基线」）。

### 9.3 风险与对策【R1 新增 3 行；R5 修复重复表头、并入 T2/T4 两行（自 §9.4.4 移入）】

| 风险 | 概率 | 对策 |
| --- | --- | --- |
| LLM 论点引用幻觉 | 高 | §3.3 后端回查是代码级强制，不是 prompt 恳求 |
| 采集风控（账号被限） | 中 | 频次引擎 6 组参数 + COOLDOWN/QUARANTINED + 台账异常列；小号可弃 |
| SAD 多模态 key 不到位 | 中 | M5 前补；P3 诊断可先用自有后台数据过渡 |
| 平台开发挤占内容产能（Q1-A §6 风险表同名项） | 高 | 双轨纪律：**平台只固化已跑通的阶段，不预开发**（M0–M6 全部后置于业务验收之后） |
| Windows 环境子进程/GUI 坑 | 已知 | 浏览器不进平台；适配器全部走「文件握手」而非进程树常驻 |
| **LLM/ASR 成本失控【新增】** | 中 | budget 模块逐笔记账 + 月 ¥2000 闸门自动降级（§5.2 规则 4）；顶栏常显消耗 |
| **对话式适配器值守依赖（VVD 需人在场）【新增】** | 中 | attended 属性进编排：启动前明示预期时长；支持挂起/续跑；长期看 Q2 评估非对话式替代 |
| **体验债：状态不可见导致用户不敢离开** | 中 | §7 整章是验收项：M2 验收必须包含「采集全程不刷新页面可知进度」 |
| **T2 creator 单账号 90 天作品量超单次 300 条上限【R3 追加，R5 自 §9.4.4 移入】** | 高 | TaskTemplate 自带拆批策略（按账号分批，每批 ≤2 账号，台账各记一行）；M2 实测后把实测均值写回模板 |
| **T4 xhs 路径登录态 / SSR 风控不可控【R3 追加，R5 自 §9.4.4 移入】** | 中 | 首轮仅 3 词试探（Q1-A §5.2.2 P1 第 6 项已排）；不通则降级为「人工抽样 + ManualEntryAdapter」，与视频号 N9 同模式，不硬上 |

---

### 9.4【新增】采集任务模板（T1–T4）整合评估（R3，2026-10-31）

**评估问题**：Q1-A §1.4 把采集固化为四类任务（T1 关键词扫榜 / T2 对标账号全量 / T3 爆款评论深挖 / T4 图文长尾），每类有确定的输入、模式、产出与频次。要让 Q1 策略用户**从页面上感知并使用**这四类功能（即用 T1–T4 串起 P0–P6 的工作流水），把它们整合进本方案是否可行？

#### 9.4.1 结论：可行，无需新增独立架构模块——缺的是「任务模板」这一层语义（R4 收敛：措辞由「零新增」改为「零新增独立模块」）

平台现有的四块基础设施，恰好是 T1–T4 落地所需的全部底座，**一一对应、无一缺失**：

| T1–T4 需要什么 | 平台已有对应 | 证据落点 |
| --- | --- | --- |
| 四类任务各有固定模式与参数（search/creator/detail/xhs） | MediaCrawlerAdapter 的子进程封装 | §5.1 |
| 四类任务各有频次（T1 每周 / T2 每 2 周 / T3 每 2 周 / T4 每周） | compliance 频次引擎 6 组参数 + Redis 计数 | §5.2 规则 2 |
| 每次执行须先登记 | N0 事前登记（ledger 双段），台账「采集模式」列的枚举值（search/detail/creator/manual）**已经覆盖** T1–T4 的全部模式 | §2.1、Q1-A §1.4 |
| 四类任务产物各异 | artifact-store 的「类型 + schema + 注册」机制 | §6.2 |
| 用户要在页面上看到「这是什么任务、还剩几次、上次何时跑的」 | `GET /api/compliance/quota` + Inbox 待办 + §7.2 状态徽章 | §10.1、§7 |

所以整合的本质是：**在编排层之上加一层「任务模板」（TaskTemplate），把 T1–T4 做成四个预置模板**，而不是新增第四个采集适配器。用户在页面看到的是四张任务卡（扫榜 / 账号全量 / 评论深挖 / 图文长尾），点开即预填 N0 台账与采集参数——**底层节点语言不变，展示层换成任务语言**。这与 §7.1 信息架构（一个收件箱 + 三个工作区）天然一致：节点是工程视角，任务是用户视角。

#### 9.4.2 具体改动清单（五处，均为增量）

| # | 改动 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | 新增 `TaskTemplate` 实体（code=T1..T4 / mode / 平台 / 默认参数 / 频次规则 / 产物 schema 引用 / 拆批策略） | §6.3 核心实体 | 一张表 + 一个注册机制；`POST /api/runs` 增加可选参数 `template=T1` |
| 2 | N3 拆出四个任务变体 **N3-T1 / N3-T2 / N3-T3 / N3-T4**，各自声明 `can_do / cannot_do / prerequisites / cost_estimate` | §2.1 节点清单 | 对齐 Q1-A §1.4 的四行定义；T4 单独声明 xhs 前置（登录态 + SSR/OCR 路径） |
| 3 | §6.2 产物定义表补两行：T2 的 creator 作品表、T4 的 xhs 笔记表（含收藏/评论字段） | §6.2 | 这两类产物 schema 目前缺失，需 P1 实测后定型 |
| 4 | 前端工作台加「任务卡」视图：四张卡各显示频次余量、上次执行时间、预计耗时、拆批进度 | §7.1 | 数据全部来自已有 API（quota / runs / inbox），无新接口 |
| 5 | §9.2.5 批 5 的 M1 验收扩为「**N3-T1 与 N3-T3 各跑一次**」（两者已有实测）；N3-T2 进 M2/M3（P1 平台化时固化）；N3-T4 排 M3 之后 | §9.2.5 | 见 9.4.4 的分批理由 |

#### 9.4.3 与「不预开发」纪律的相容性（这是本评估的关键约束）

§9.3 风险表规定「平台只固化已跑通的阶段」。四类任务的实测状态不同，**必须分批整合，不能一次全上**：

| 任务 | 流水实测状态 | 整合时机 |
| --- | --- | --- |
| T1（search） | ✅ **已实测**（P0 冒烟 13 条 + 130 评论，全链路含 N4.5/N5） | M1（批 5） |
| T3（detail） | ✅ **机械部分已实测**（N6 深挖 362s 视频 + 54 个失败路径用例） | M1（批 5） |
| T2（creator） | ⛔ **完全未实测**（creator 模式一次没跑；且 40 账号 × 90 天作品可能超单次 300 条上限，需拆批设计） | **P1 实测通过后**，进 M2/M3 |
| T4（xhs） | ⛔ **完全未实测**（chrome-debug 无小红书登录态；xhs 走 SSR/OCR 路径，风控更严） | **P1 实测通过后**，进 M3 之后 |

> 附带收益：T2 的实测正好是遗留问题「评分卡 B 路径频次维度」的补数据动作——creator 模式拿到 30 天更新节奏后，B 路径才能用于 ≥70 分绝对入池判定。**一次实测，关两个缺口。**

#### 9.4.4 两条风险与对策（R5 起已并入 §9.3 风险表，本节只留指针）

T2 拆批与 T4 xhs 风控两条风险原定于本节追加进 §9.3；R4 修复结构错乱时内容滞留在本节、§9.3 未实际并入。**R5 已将两行移入 §9.3 风险表（末尾两行，标注「R3 追加」），本节不再重复持有**，避免两处各执一份。风险内容本身未改动：T2 按账号拆批（每批 ≤2 账号）、T4 首轮 3 词试探不通则降级 ManualEntryAdapter。

#### 9.4.5 一句话评估结论

**T1–T4 整合进平台：架构上零新增（全部底座已备）、语义上加一层任务模板、节奏上分两批（T1/T3 进 M1，T2/T4 等 P1 实测）**——用户将在工作台看到四张任务卡，从卡片发起即自动完成 N0 预填、参数装配、频次校验与产物注册，P0–P6 的阶段流水由此从「命令行 + 文档」变成「页面可感知、可点击、可追溯」的操作。

> **但「零新增」应限定为「零新增独立架构模块」，不等于「零改动」**：新增的 `TaskTemplate` 实体、N3 拆分的四个任务变体、T2/T4 两份产物 schema，都是对既有模块的**增量改动**，而非新建并行系统。本节结论只回答「无需新增适配器/引擎」，不掩盖「确有五处增量」。详见 §9.5（R4 迭代裁定）。

### 9.5【新增】迭代裁定：P1 双图逻辑与 T1–T4 整合结论是否成立（R4，2026-10-31）

> 本节是对 §9.2（M1 并行开工）、§9.4（T1–T4 整合）与 Q1-A「P1 双视角流程图」三项新增设计的**回头核查**，回答一个问题：**这些结论是否需要推翻原平台设计，还是只需在原设计上迭代？**

#### 9.5.1 总体裁定：成立，但「零新增」表述不准确，须收敛为「零新增独立模块 + 五处增量」

| 结论 | 裁定 |
| --- | --- |
| P1 双视角流程图的新增逻辑（7 适配器、13 步、人工闸门 1→3） | ✅ **成立，与原设计兼容**，无需迭代架构，仅需两处小补 |
| T1–T4 整合进平台可行 | ✅ **成立**，底座（N0/频次引擎/适配器/产物注册）确已备齐 |
| 「架构上零新增」 | ⚠️ **表述需收敛**：准确说法是「零新增**独立模块**」，但确有 5 处**增量改动**，不能归零 |

**理由**：§9.4.1 的「零新增」结论经得起「有无重复造轮子」的拷问——四块底座（N0 台账枚举、compliance 六参数、MediaCrawlerAdapter、artifact-store）确实已经覆盖了 T1–T4 的绝大部分需求，不存在"要再写一个采集引擎"或"再写一个频次校验器"。但「零新增」容易被读成「零改动」，而 9.4.2 自己列了 5 处增量（新增 TaskTemplate 实体、N3 拆四变体、补 2 份 schema、前端任务卡、验收口径），**自相矛盾**。因此收敛表述，而非推翻结论。

#### 9.5.2 无需迭代的范围（4 项，原设计已正确覆盖）

| # | 项 | 为何无需迭代 | 证据 |
| --- | --- | --- | --- |
| 1 | **节点状态机**（8 态 + 迁移条件） | P1 的「人工闸门 1→3」只是 AWAIT_HUMAN 的复用，不是新状态；T1–T4 复用 RUNNING/BLOCKED/COOLDOWN 全链路 | §2.2 状态机已含 AWAIT_HUMAN×4 触发（N4.5/N6/N8/N9） |
| 2 | **compliance 频次引擎** | T1–T4 的四类频次都能用现有 6 组参数表达，无需新增"频次类型" | §5.2 规则 2 六参数（每平台每周/单次/间隔/mc 四件套/时段窗/拆批） |
| 3 | **N0 台账双段** | T1–T4 的"先登记后执行"语义已由 intent/receipt 双段承载，采集模式枚举已覆盖 search/detail/creator/manual | §6.3 ledger_entry.phase；§2.1 N0 |
| 4 | **浏览器不进平台 / 产物文件握手** | P1 的 T2/T4 同样适用，不因多平台而改变 | §1.3、§5.2 规则 1 |

#### 9.5.3 需迭代的范围（6 项，逐项给落点）

| # | 需迭代项 | 性质 | 具体改动 | 落点 |
| --- | --- | --- | --- | --- |
| 1 | **"零新增"表述** | 措辞收敛 | 改为「零新增独立模块 + 五处增量」，已在本节 9.5.1 与 §9.4.5 补注 | §9.4.1、§9.4.5（已改） |
| 2 | **TaskTemplate 实体** | 真缺失 | §6.3 核心实体表**目前无此实体**，须补一行（code/mode/平台/默认参数/频次规则/schema 引用/拆批策略） | §6.3（**待补**，本次未写，留待 M1 建模时定型字段） |
| 3 | **N3 拆四变体** | 真缺失 | §2.1 节点清单的 N3 目前只写「T1 采集」，未显式列出 N3-T2/T3/T4；须补四个变体行或加注 | §2.1（**待补**） |
| 4 | **T2/T4 产物 schema** | 真缺失 | §6.2 产物表有 transcripts/爆款要素/变量槽，但**无 creator 作品表、xhs 笔记表**两行；P1 实测后定型 | §6.2（**待补**，依赖 P1 实测数据，不预定义字段） |
| 5 | **前端任务卡视图** | 半缺失 | §7.1 信息架构只有 Inbox/工作台/资产库/台账，**无"任务卡"入口**；但数据可复用 quota/runs/inbox API | §7.1（**待补**）+ §10.1 无需新增 API |
| 6 | **结构错乱** | 编辑错误（本次已修） | §9.3 风险表误混入 T2/T4 两行、§9.4.4 空标题、§9.4.5 错位到 900 行 | §9.3、§9.4（**已修复**） |

#### 9.5.4 为什么「待补」而不是「现在补」

三个「待补」项（TaskTemplate 实体字段、N3 四变体、T2/T4 schema）的共同点：**它们的字段定义依赖 P1 的实测数据，现在写死等于预开发**，违反 §9.3「平台只固化已跑通的阶段」。

| 待补项 | 卡住它的实测缺口 | 何时补 |
| --- | --- | --- |
| TaskTemplate 字段 | T2 creator 单账号 90 天作品量未知 → 拆批策略的粒度写不准 | M2（P1 平台化）时定型 |
| N3 四变体 can/cannot | T4 xhs 的 SSR/OCR 路径、登录态前置未实测 | T4 首轮试探后补 |
| T2/T4 schema | creator 作品表、xhs 笔记表的真实字段名未落地 | P1 实测落盘后照实定义 |

#### 9.5.5 一句话裁定

**三项新增设计都不需要推翻原平台架构；「零新增」应收敛为「零新增独立模块」，并补 6 处增量——其中 2 处是措辞与编辑修复（已做）、3 处是真实缺失但依赖 P1 实测故留待补、1 处（前端任务卡）可复用现有 API 零新接口。原设计的四块底座（状态机/频次引擎/N0/产物握手）全部经得起 P1 与 T1–T4 的叠加，无需返工。**

### 9.6【新增】下一阶段双轨并行计划（R10，2026-11-03：依据 N-04/N-05b 完成实况）

> **【R11 指针｜2026-11-04】** 本节全部内容 + M1 收口方案 §2.0 关联结论已合订为执行层文档**《P1 业务 × M2 平台 双轨并行执行方案_v1.0.md》**（根目录），业务端/平台端 agent 以该文档为执行依据；同日起 `interval_24h` 联调期临时解除（机制见该文档 §十 / P0-04 §六）。本节保留为设计层原文，不再更新执行状态。

> **起点状态（2026-11-03 收口后）**：轨道 A 的 P0 已收口（Gate 达成）、轨道 B 的 M1 已翻 ✅（N-04 真实验收全达成）、前端底座已由 N-05a/N-05b 提前交付（M2 的「Inbox 可见、进度条有数」两项验收标准**提前达成**）。本周 douyin 频次 **2/3 已用**，下次采集需 **11-04 12:48 后**；xhs 频次 0/3（可用）。
> **计划窗口**：W45 剩余（11-03~11-09）+ W46（11-09~11-15）。

#### 9.6.1 两条轨道的目标

| 轨道 | 阶段目标 | 成功判据（Gate） |
| --- | --- | --- |
| **轨道 A（业务，按 Q1-A P1 对标 W2）** | 把 234 个对标池账号变成「可复制的生产证据」：T2 creator 全量补频次维度 + T3 Top 20 评论深挖 + Top 20 拉片（draft→抽检→promote）+ 账号性质三判 + 评分卡打分 | Q1-A §5.2.1 P1 Gate：**≥3 条「可复制公式」各被验证 ≥2 次**；对标卡 ≥12 份 |
| **轨道 B（平台化，M2）** | **N4.5 本体上线**：analyzer 接入平台（第一段 prompt 先行）+ review_request/review_decision 两表落地 + 确认界面「只读报告 + 三按钮」写回留痕 | 方案 §9.1 M2 验收：真实采集一轮，人工确认走完 approve/partial 全流程 |

**两轨的咬合点**：轨道 A 的 N4.5 真实分析产物（P1 批次报告）是轨道 B「确认界面」的真实数据来源——**轨道 B 不做空壳界面，等轨道 A 的真实报告进来再联调**。

#### 9.6.2 关键任务分解

| # | 任务 | 轨道 | 负责 | 时间 | 依赖 |
| --- | --- | --- | --- | --- | --- |
| A-1 | **T2 creator 全量补采**（频次维度数据，评分卡 B 路径解锁前置） | A | 本人（在场） | **11-04 12:48 后**（频次窗口） | 频次余量 1/3；账号列表按评分卡排序取 Top |
| A-2 | **T4 小红书 3 词试探**（首轮挂 P1，§5.2.2 P1 第 6 项） | A | 本人（在场） | 11-04~11-05 | chrome-debug 补扫小红书登录态；xhs 余量 3/3 |
| A-3 | **T3 Top 20 爆款评论深挖**（分批，≤2 账号/批） | A | 本人（在场） | 11-05~11-07 | A-1 完成后拿到候选清单 |
| A-4 | **Top 20 拉片批量**（fill_card draft → 人工抽检 → promote） | A | agent 起草 + 本人抽检 | 11-05~11-08 | A-3 产物；景别「人工全改」工时预算（N-02 教训：勿按「抽检 3 分钟」估） |
| A-5 | **N4.5 批次报告**（analyzer 跑 P1 批次，人工确认） | A | agent + 本人确认 | 11-06 | A-3 落盘；产出 review_request（轨道 B 的真实数据源） |
| A-6 | **三项开工前决策**（入池口径 / creator 补采轮次 / 景别工时） | A | **本人裁决** | 11-04 前 | P0-07 §7.2；未裁决前禁用 ≥70 分绝对判定 |
| B-1 | **N-06 规矩沉淀**（频次按任务计数 + 回写回查常设化） | B | agent | 11-06（W45 周五） | 无 |
| B-2 | **review_* 两表落地**（review_request/review_decision + 迁移） | B | agent | 11-09~11-10 | 表结构按 §6.3 设计；**承接 A-5 的真实报告格式** |
| B-3 | **N-07 M2 批 6**：analyzer 第一段 prompt 接入平台 + 只读报告页 + 三按钮写回 review_decision | B | agent | 11-10~11-13 | B-2；A-5 的真实报告做联调数据 |
| B-4 | **M2 批 6 联调验收**（approve/partial 全流程走通） | B | agent + 本人 | 11-13 | B-3；**验收用真实 Run（A-5 产物）** |
| B-5 | **N-08 Q2 切换预演**（熔断计数迁 Redis + 盲区用例回归） | B | agent | 11-11 起（独立支线） | 不阻塞 M2；Q2 部署前完成即可 |

#### 9.6.3 时间节点（周历）

| 日期 | 轨道 A（业务） | 轨道 B（平台） | 需本人在场 |
| --- | --- | --- | --- |
| 11-03（周二，今天） | 收尾核对 + 本计划评审 | —（已收口） | ✅ 评审 |
| 11-04（周三） | **A-6 三项决策** → A-1 T2 补采（12:48 后） | B-1 准备 | ✅ 决策 + 采集 |
| 11-05（周四） | A-2 T4 试探 → A-3 T3 首批 | B-1 规矩沉淀 | ✅ 采集 |
| 11-06（周五） | A-3 继续 → A-5 N4.5 批次报告 | B-1 收尾 + B-2 表设计 | ✅ N4.5 确认 |
| 11-07~08（周末） | A-4 拉片批量（draft 自动生成 + 人工抽检） | — | 抽检工时 |
| 11-09（周一） | A-3/A-4 收尾 | B-2 review_* 表落地 | ❌ |
| 11-10（周二） | 账号性质三判 + 评分卡打分 | B-3 analyzer 接入 + 报告页 | ❌ |
| 11-11（周三） | 对标卡整理（≥12 份） | B-3 继续 + B-5 起 | ❌ |
| 11-12~13（周四五） | **P1 Gate 评审**（≥3 公式 ×2 验证） | B-4 M2 批 6 联调验收 | ✅ 两次评审 |
| 11-14~15（周末） | 缓冲 / 补漏 | 缓冲 / 补漏 | — |

#### 9.6.4 里程碑

| 里程碑 | 判据 | 时点 |
| --- | --- | --- |
| **P1 Gate（轨道 A）** | ≥3 条可复制公式各验证 ≥2 次；对标卡 ≥12 份；评分卡 B 路径频次维度解锁（A-1 数据落盘） | 11-12~13 |
| **M2（轨道 B）** | N4.5 本体上线：真实采集一轮 + 人工确认 approve/partial 全流程走通 + review_decision 留痕可查 | 11-13 |
| **双轨咬合验证** | B-4 的联调数据 = A-5 的真实 N4.5 报告（不是 mock） | 11-13 |

#### 9.6.5 风险与不做

| 风险 | 级别 | 对策 |
| --- | --- | --- |
| 频次预算卡死 A-1/A-3（本周 douyin 只剩 1/3） | 高 | A-1 优先占 11-04 窗口；A-3 排下周；不绕频次（红线） |
| A-6 三项决策拖延 → P1 拉片工时失真 | 中 | 11-04 前必须裁决；未裁决前只做相对排序，不做绝对入池 |
| B-3 抢跑（在 A-5 真实报告出来前做确认界面） | 中 | **轨道 B 等轨道 A 的真实数据**——B-2 表结构可先落，界面联调必须等 A-5 |
| 景别人工全改工时超估（N-02 教训：7 张图改 5 行） | 中 | A-4 预算按「每张图约 4~6 分钟」估，不按「抽检 3 分钟」估 |

**三条不做**：① 不在频次窗口外硬采（红线）；② 不让 B-3 用 mock 数据验收 M2（联调必须真实）；③ 不在 A-6 未裁决前用 ≥70 分做绝对入池判定。

---


## 10. 附录（原 §9，顺延）

### 10.1 API 草案（核心 12 个）【修改：由 8 个扩为 12 个；R5 增「M1 实现」列——设计草案列保持不动，实现现状单独标注】

| 方法 | 路径 | 说明 | M1 实现（R5） |
| --- | --- | --- | --- |
| POST | `/api/runs` | 创建流水线（stage + 参数；自动预填 N0 台账草稿） | ✅ 已实现，实际路径 `/api/runs/create`（避免与 GET 列表同路径冲突） |
| GET | `/api/runs/{id}` | Run 详情 + 节点状态 + 进度 | ✅ 已实现（另加 `GET /api/runs` 列表） |
| POST | `/api/runs/{id}/nodes/{key}/start` | 启动某节点（过 N0/合规/素材路由校验；拒绝返回 409 + 原因码） | ✅ 已实现，冒烟实测 409 + `no_ledger_intent` / `interval_24h` |
| **POST** | **`/api/runs/{id}/resume`【新增】** | **从失败节点复跑（`reuse_partial=true/false`）** | ✅ 已实现（空数据失败 → 复跑用例通过） |
| **GET** | **`/api/inbox`【新增】** | **四类待办聚合（待审核/待修复/可复跑/Gate）** | ✅ 已实现 |
| GET | `/api/tasks/{id}/review` | 取 N4.5 审核材料 | ⏸ M2（批 6） |
| POST | `/api/reviews/{id}/decision` | approve / **partial** / revise / reject（含 per_finding_decisions） | ⏸ M2（批 6） |
| GET | `/api/artifacts?type=&run_id=` | 产物列表与下载（含 partial 标灰） | ✅ 已实现（列表 + status 字段；下载 M2） |
| GET | `/api/browser/state` | CDP + 登录态探测 | ✅ 已实现，三态实测（含 9222 有监听但 CDP 404 的 `cdp_error` 实况） |
| **GET** | **`/api/compliance/quota`、`/api/compliance/breakers`【新增】** | **频次余量 / 熔断状态与倒计时** | ✅ 已实现（quota 对真实台账生效实测）；另加 `POST /api/compliance/breakers/thaw` 人工解冻 |
| **GET** | **`/api/budget/month`【新增】** | **当月 LLM/ASR 消耗与降级状态** | ⏸ M2（随 analyzer 记账一起落） |
| WS | `/ws/runs/{id}` | 状态/进度推送（含 AWAIT_HUMAN 提醒、inbox.add、budget.downgraded） | ⏸ M2（Channels 随前端一起落） |
| —（草案外补充） | `/api/ledger/intent`、`/api/ledger/receipt`、`/api/ledger`、`/api/runs/{id}/nodes/{key}/collect`、`/api/tasks/{id}` | N0/N8 双段、半托管收产物、单节点查询 | ✅ 已实现（M1 批 3/批 5 封装所需，草案未列） |

### 10.2 与既有文档的关系【修改：补 R1 新增章节】

| 本文档章节 | 上游依据 |
| --- | --- |
| §2 节点模型（N0/N4.5/N9） | Q1-A「P0 节点性质与产物路径对照表」（N0=N8 的事前半段；N9=§1.4 末段） |
| §3 N4.5（含 §3.5 边界） | P0-05（格式与三段结构）+ Q1-A §4.3 禁区三（B1 唯一诊断责任方） |
| §4 LLM 角色 + §4.4 素材分级 | Q1-A §4.3 路由四问 + §0.1 三条纪律 + §5.7-P5（客户素材零出网） |
| §5 集成（降级链/频次 6 参数） | Skills/README + P0-01 §8（工程坑）+ Q1-A §5.2.2 P0 第 7 项 + §1.8 |
| §6 产物定义（scoring_path） | Q1-A §7 Q2 接口清单（8 项）+ §1.9 五份资产 + §1.6 双路径口径 |
| §7 前端体验（R1 新增） | Q1-A「图 B 用户视角流程图」+ 本次评审的四项体验要求 |
| §9 里程碑 | Q1-A §5.2.1 六阶段 Gate |

### 10.3【新增】R1 评审结论摘要（2026-10-30）

**赞同并保留的 8 项设计**：① 浏览器不进平台（§1.3，依据 Q1-A §5.2.2 环境事实②）；② AWAIT_HUMAN 一等持久状态（§2.2，依据节点⑥⑧人工性质实测）；③ 证据后端回查（§3.3，与 §1.7.1 铁律同源）；④ LLM 三用法草稿地位递减（§4.2，对应五层边界）；⑤ 适配器 can/cannot 声明（§4.3）；⑥ 文件+schema 握手（§5.2-1，P0-03 实测教训）；⑦ 复用 TestHub 技术栈（§8）；⑧ 双轨不预开发纪律（§9.3）。

**存疑并已修复的 10 项**（详见过往评审记录，修复落点）：

| # | 存疑点 | 修复落点 |
| --- | --- | --- |
| 1 | N8「回填台账」违背「先登记再跑」 | 拆为 N0 事前登记 + N8 闭环（§2.1、§6.3 ledger 双段） |
| 2 | N4.5 与 N5 环形依赖 | §2.1 最终口径：N5 内核作 N4.5 子步骤，approve 后固化 |
| 3 | N4.5 与 B1 结论重复风险 | §3.5 职责边界表（批次概况 vs 账号归因） |
| 4 | 频次引擎参数缺 4 组 | §5.2 规则 2 补全为 6 组 + 熔断升级 |
| 5 | 视频号人工抽样缺席 | N9 + ManualEntryAdapter（§2.1、§5.1） |
| 6 | 客户素材零出网无平台保障 | §4.4 素材分级路由强制 + 公理 A4 |
| 7 | 成本有声明无闸门 | budget 模块 + 月 ¥2000 自动降级（§5.2 规则 4、§6.3） |
| 8 | 前端体验四项缺失 | §7 整章（Inbox/进度三要素/逐论点决议+现场保留/八类异常兜底） |
| 9 | SAD 数据层降级链未编排 | §5.1 降级链 Adapter + §5.2 规则 5 |
| 10 | 双路径评分卡口径未进 schema | §6.2/§6.3 补 `scoring_path` 字段 |

> 本方案不改动 Q1-A 方案的任何既有结论；它只做一件事——把已经验证过的东西，变成不用每次重新解释的软件。

### 10.4【新增】R2 决策摘要（2026-10-31，M1 并行开工）

**一句话**：M1 四子模块全部可并行开工，轨道 A 不停等；因为轨道 A 的 P0 已跑通 N1→N8，**超出 M1 原定「N0→N3→N4」的验收范围**。

| 维度 | 结论 | 落点 |
| --- | --- | --- |
| 并行条件 | 四子模块全绿（表+状态机 / N0 登记 / Adapter / artifact-store） | §9.2.2 |
| 可并行项 | 5 项，其中 4 项零依赖可立刻开工 | §9.2.3 |
| 阻塞点 | ① 采集执行需人在场（半托管）② 存量产物不回填 ③ 熔断两态缺真实样本 | §9.2.4 |
| 执行序列 | 六批，前四批可并行，批 5 需在场，批 6 属 M2 | §9.2.5 |
| 协调约定 | 产物路径以现有目录为准 / 台账不做双写 / 频次校验单一真相源 / 不预开发 | §9.2.6 |
| 验收口径 | 主用例 + 负向用例（未登记被 BLOCKED）+ 盲区用例（注入熔断） | §9.2.7 |

> **对 9.1 的影响**：里程碑验收标准不变，仅明确「谁先谁后、哪一步必须人在场」。原 M1 行中的「P0 收尾两项（浏览器重启免扫码、词云 pandas+jieba）」属轨道 A，可与批 1–4 完全并行，不占 M1 平台工时。
