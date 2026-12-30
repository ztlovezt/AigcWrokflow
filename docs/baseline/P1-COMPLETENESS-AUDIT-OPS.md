# P1 阶段完成度审查（运维 owner 独立复核 · OPS 版）

> **任务**：P2 批次 R-1（独立复核）+ R-2（P2 测试与运行环境保障）
> **执行**：ops-owner-2 ｜ **日期**：2026-12-05（Asia/Shanghai）
> **性质**：只读审查 + 环境保障记录；**未修改任何 P1 交付物**
> **写范围**：`docs/baseline/P1-COMPLETENESS-AUDIT-OPS.md`（本文件）、`output/backups/**`、`output/logs/**`

来源标记：`[实物]` = 本次复核一手采集；`[文档]` = P1 交付物原文；`[计划]` = 《AI影视创作工作流_架构与移植落地执行计划.md》。

---

## 第一部分：P1-01~P1-08 逐项核对

| 项 | 交付物（路径） | 行数/大小 `[实物]` | 验收结论原文位置 `[文档]` | 与 [计划] 台账差异 |
|---|---|---|---|---|
| P1-01 fork 与 remote | `docs/upstream/BASELINE.md` | **909 行** / 49,218 B | §12 验收结论表 L869–876（P1-01 行 L873「✅ 通过」）；§1 两跳核验结论 L47 | [计划] 记 767 行 → 实际 909 行（后续增补 P1-02/03/04/06 收口章节），**内容只增不减** |
| P1-02 依赖可重现 | 同上（§6 验收收口 L404+） | 同上 | §12 L874「✅ 通过」；§6.2 二次安装一致性 L420–434；4 补丁生效 L456–461 | 无独立交付物文件，结论并入 BASELINE.md（[计划] 台账 L329 有完整数字） |
| P1-03 Server 构建启动 | 同上（§7 验收收口 L469+） | 同上 | §12 L875「✅ 通过」；§7.2 端口与鉴权边界 L489+；loopback 结论 L678 | 同上 |
| P1-04 Web/Desktop 构建 | 同上（§8 L587+） | 同上 | §12 L876「✅ Web 通过 / ⚠️ Desktop 失败（如实记录）」；§8.1 L587–596；Desktop 归因 L629–636 | 同上 |
| P1-05 上游测试回放 | `docs/baseline/UPSTREAM-TEST-REPLAY.md` | **286 行** / 17,709 B | §0 结论先行 L20–36；§9 最终结论 L280–286（5 条） | [计划] 记 248 行 → 实际 286 行 |
| P1-06 自动更新默认关闭 | `docs/baseline/AUTO-UPDATE-OFF.md` | **225 行** / 25,820 B | §7 验收对照 L187–193（三项 ✅）；§6.3 改后复测三条硬证据；§6.0 结构性 404 首要结论 | 与 [计划] 台账 L333 一致 |
| P1-07 画布能力基线 | `docs/architecture/CANVAS-CONTRACT.md` | **1560 行** / 131,001 B | L8「D17 判定（最终）：A」；§5 L1013+；§9 验收对照 L1537–1553；完成度声明 L1559 | 与 [计划] 台账 L334 一致（1560 行 / 131001 B 精确匹配） |
| P1-08 多租户边界 | `docs/architecture/MULTITENANT-BOUNDARY.md` | **811 行** / 67,486 B | §0 结论速览 L12–37；§7 清单 A/B L591–651；§10 交付边界声明 L799–807 | [计划] 记 569 行 → 实际 811 行（增补） |

**附加交付物**（P1 阶段产出，不在 8 项台账内）：`docs/baseline/P1-UI-CANVAS-DEMO.md`（211 行，P1 实机走查，结论 L5/L16/L128「三项均通过」）；`docs/baseline/P1-SHOWCASE-LAUNCHER.md`（158 行，一键启动器，12-05 12:24）。

**核对结论**：8 项交付物**全部存在**、验收结论**全部落在文档原文**（位置如上）、台账数字与实测行数的三处差异（767→909、248→286、569→811）均为**后续增补**所致，无交付物缺失或结论悬空。

## 第二部分：遗留风险清单

| # | 风险 | 出处 | 等级 |
|---|---|---|---|
| 1 | **P1-06 签名开启路径未实施**：§5 仅有设计（ed25519+公钥钉扎+白名单），自有签名源与开启流程未落地 | AUTO-UPDATE-OFF §5/§8-2 | 中（后续工作包） |
| 2 | **P1-08 待决 6 项**（Lead 点名「三个待决」，原文实为 **§8.2 D1–D6 六项**；另有 §8.1 风险 R1–R3 为 🔴 P1 级：成本口径双轨 / 关闭态仍能加余额 / 密钥管理缺口） | MULTITENANT-BOUNDARY §8.1/§8.2 | 🔴 P1×3 + 待决×6 |
| 3 | **`.hutch/` 缺口**：5 包 typecheck 失败（GAP-05）+ Desktop 构建失败（P1-04）；本机 `electrobun prepare` 未能生成 | UPSTREAM-TEST-REPLAY §0/§9；BASELINE §12.1 | 中（D12 后置） |
| 4 | **P1-04 应用装配层未端到端验证**（登录门+图形验证码） | BASELINE §12.2 N7；CANVAS R-13 | 中（建议 P5 补齐或固定验证码方案） |
| 5 | 3000 存在无鉴权端点（assets/list、ai/models）——loopback 已封，改绑非 loopback 前必须先加鉴权 | BASELINE §12.2 N1 | 中（已缓解） |
| 6 | `origin` 是本地 bare 载体非 GitHub 远端 fork（多人协作前需换远端） | BASELINE §12.2 N3 | 低 |
| 7 | 上游语义陷阱：节点函数权限白名单实为排除表（R-11）；64 KiB 分支不可达（R-12） | CANVAS-CONTRACT §4.3/§8 | 中（P5 提示词工作） |
| 8 | 上游测试 = 0，P1 回归集须本项目自建（53 条画布用例 + typecheck + build:server） | UPSTREAM-TEST-REPLAY §9-4；BASELINE N8；CANVAS R-14 | 中（P2-08 相关） |
| 9 | 启动早期一条到 `api.toonflow.net:443` 的短时连接触发点**未完全定位**（已实测无持续性请求） | BASELINE §12.1 第 3 行 | 低（诚实标注在案） |

## 第三部分：未记录事项（P1 做过但未写进交付物的动作）

| # | 动作 | 记录现状 |
|---|---|---|
| 1 | P1-06 全部探针/证据文件（`_p106_*` 11 个文件：探针脚本、三轮 verify、两份 netlog、补充证据、构建日志、watchdog 脚本+日志） | 已在 AUTO-UPDATE-OFF §6/§8-4 索引主要内容；**文件清单本身无独立索引** |
| 2 | headless Chrome 残留清理（两轮共 36 个进程 kill、0 字节 DOM 删除） | 未写入交付物（仅 Lead 回报中提及） |
| 3 | platform worker 两次死亡与重启（harness 作业收割根因、WMI 重启） | AUTO-UPDATE-OFF §8-4 已记；**P0-08 的 BASELINE-RETEST.md 未回补**（该文仍写「worker 保留运行」） |
| 4 | 基线 owner 的 bun install / build:server / build:web **原始日志** | BASELINE.md 只有摘要数字（见第四部分证据缺口） |
| 5 | frontend-owner 的 E1–E15 实测脚本与产物（`_p1_*.mjs` ×6、`_p1_*_result.json` ×4、`_shot_*.png` ×10，均在 `docs/baseline/`） | P1-UI-CANVAS-DEMO §7 有复现步骤；**文件与结论的逐条映射未索引** |
| 6 | 12-05 10:29 **机器重启**导致全部 WMI 分离进程（server/watchdog/worker）死亡、服务由 showcase 启动器与 Lead 手工恢复 | 无任何文档记录（本报告首次记录） |
| 7 | 主控 17:03 临时重启 server（job `pwsh-fa773b490dd9417a`） | 未写入交付物 |
| 8 | 本次 R-2 动作（-Stop 复验、ComfyUI WMI 直起、db 备份） | 已写入本报告 §R-2 |

## 第四部分：证据缺口（只有过程记录、无可复核产物）

| # | 结论 | 缺口 |
|---|---|---|
| 1 | P1-02「978 packages / 295s / 二次 no changes 434ms」 | **安装原始日志未落盘**（仅 BASELINE.md §6 摘要与 [计划] 台账数字） |
| 2 | P1-03「build:server 124s EXIT=0」 | 构建原始日志未落盘（仅摘要） |
| 3 | P1-04「Web 1252 文件 / 34.8MB」 | 构建原始日志与文件清单未落盘（产物本身在 `build/web/` 可复核） |
| 4 | P1-08「30 项四类判定」 | 取证脚本 `tools/legal/_p0_05_fetch.py` 的原始输出未落盘（文档有逐项结论） |
| 5 | BASELINE.md §12.3 后台作业表 | **已过时**：`pwsh-c09a1bc2cc9b4939`（PID 33756）「保持运行」——该进程早已死亡；当前 3000 = PID 26300（watchdog 重启） |
| 6 | P1-06 桌面形态（Electrobun）端到端实测 | 未覆盖（已在 AUTO-UPDATE-OFF §8-2 声明，需桌面构建） |
| 7 | P1-05 typecheck 53 包逐包结果 | 有 `_p105_typecheck_output.txt`（14,174 B）✅ 此项**有**证据，无缺口 |

---

## R-2：P2 测试与运行环境保障（执行记录）

### R-2.1 环境核实（命令 + 结果）

| 项 | 命令 | 结果 `[实物]` |
|---|---|---|
| Python 解释器 | `platform\.venv\Scripts\python.exe --version` | **Python 3.11.0** ✅ |
| pytest 可用性 | `python -m pytest --version` | ~~❌ No module named pytest~~ **更正（2026-12-05 15:00 复核）**：**pytest 9.0.2 可用**（`platform\.venv\Lib\site-packages\pytest`；`platform/core/film_bridge/tests/__pycache__/` 有 `cpython-311-pytest-9.0.2.pyc`，test-owner 已用它跑通）。我 14:43 的「缺失」是**检查时点的真实结果**（pytest 系此后由 test-owner 装入），按 Lead 更正以当前事实为准 |
| DB 现状 | `Get-Item platform\db.sqlite3` | 1,937,408 B，mtime 2026-12-04 22:28:19；既有备份 `db.sqlite3.bak_20261125_163525`、`db.sqlite3.bak_20261125_pre_cleanup_164908` |
| .pytest_cache | `Get-ChildItem platform\.pytest_cache` | 存在，4 项，**2026-11-10 陈旧**（近一月未跑 pytest） |

### R-2.2 数据库备份（P2-06 前置）

- **方式**：sqlite3 在线备份 API（`src.backup(dst)`，活库安全拷贝，非文件复制）
- **路径**：`output\backups\db.sqlite3.bak_20261205_144631`
- **大小**：1,937,408 B（与源库一致）
- **SHA256**：`68F23F62565EDC5C9BE7B542A4D9DE2679695DBDDAA92A296FBAB7ED6EDAE1F4`

### R-2.3 三服务最终状态（全部 HTTP 200）

| 服务 | 地址 | PID | 来源 |
|---|---|---|---|
| Toonflow | 127.0.0.1:3000 `/api/assets/list` → 200 | **26300** | watchdog 14:46:48 自动重启（日志实证） |
| Django 平台 | 127.0.0.1:8000 `/api/services` → 200 | **19660** | 10:38 启动，全程未被触碰 |
| ComfyUI | 127.0.0.1:8188 `/system_stats` → 200 | **31428** | 本次经 WMI 分离直起（~25s 就绪） |

keep-alive：watchdog（PID 24812，WMI 分离）守 3000；8000/8188 无守护（见风险 ②）。

### R-2.4 `-Stop` 复验结论（不误杀平台 ✅）

- 复验前 pid 文件：`toonflow-showcase-comfyui.pid=7868`、`toonflow-showcase-server-3000.pid=16180`（均为启动器自启服务）
- 执行 `start_toonflow_showcase.ps1 -Stop`：停 3000(16180) + 8188(7868)；**8000(19660) 全程存活**——与脚本 L128–143 的设计一致（只按 pid 文件停自启服务；平台无 pid 文件且不触碰）
- 附带实证：watchdog 在 31s 内自动重启 3000（日志 `14:46:48 3000 DOWN -> restarting server` → 26300）；ComfyUI 由本人经 WMI 直起恢复（31428）

## 风险与待决

1. ~~**`scripts/start_comfyui.ps1` 经 bat 启动 ComfyUI 失败**~~ **根因更正（2026-12-05 D-2 复核）**：我此前「bat 相对路径在 WMI 下落空」的判断**有误**。实际失败命令 `powershell -File scripts\start_comfyui.ps1 -TimeoutSec 120` → 报错「超时：120 秒内 ComfyUI 未就绪」；`%TEMP%\comfyui-showcase.log` L521–665 实证：该次启动中 **ComfyUI-Manager 访问 raw.githubusercontent.com / comfyregistry 连续 WinError 121 超时**（当时段 GitHub 网络极慢），管理器转 local mode 后 **python 未走到 "Starting server" 即退出**，bat 落 `pause` 挂住。脚本本身 CWD 处理正确（L89 `cd /d` 到 portable 目录），且 L81–88 已有非 ASCII 日志路径回落 %TEMP% 的保护。**复验**：15:05 启动器冷启动（`start_toonflow_showcase.ps1 -NoBrowser`）经同一路径 **20 秒就绪**（与 Lead 实测一致）——启动器路径当前可用，14:47 失败属**当时段网络性事件**。
2. ~~**8000/8188 无 keep-alive 守护**~~ **已闭环（D-1，2026-12-05 15:06）**：新建 `docs/baseline/_p2_watchdog.ps1`（不改 P1 归档的 `_p106_server_watchdog.ps1`），守护 3000/8000/8188 三端口（30s 间隔，可配），WMI 分离运行（pid 21744），日志 `output/logs/p2-watchdog.log`（端口/pid/原因/时间）。实测：杀 8000（19660）→ 30s 周期内自动拉起（wrapper 21048 → 新 pid 28656，/api/services 200）。P1 watchdog（24812）已停。
3. ~~**pytest 缺失**~~ **已更正**：pytest 9.0.2 可用（见 §R-2.1 更正行）。
4. **机器重启无自动恢复**：12-05 10:29 重启后全部 WMI 进程死亡，靠人工+启动器恢复；如需开机自启，需计划任务/服务化（待 Lead 决策）。
5. **BASELINE.md §12.3 作业表过时**（PID 33756「保持运行」）：属基线 owner 写范围，请 Lead 协调更正。

## 附：本次 R-2 产生的文件

| 文件 | 说明 |
|---|---|
| `output\backups\db.sqlite3.bak_20261205_144631` | DB 备份（1,937,408 B，SHA256 见 §R-2.2） |
| `output\logs\_comfy_diag.log` / `_comfy_diag.log.err` | ComfyUI 直起诊断日志 |
| `output\logs\_comfyui_wmi.log` | ComfyUI WMI 运行日志（持续写入） |
| `docs\baseline\_p106_server_watchdog.log` | watchdog 日志（含 14:46 自动重启记录） |
