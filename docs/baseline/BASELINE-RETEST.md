# P0-08 平台基线复测报告（BASELINE-RETEST）

> **任务**：P0-08 恢复既有平台基线并复测（重派；前任 ops-owner 启动阶段失败）
> **执行**：ops-owner-2 ｜ **复测时间**：2026-12-04 10:26–10:50（Asia/Shanghai）
> **结论先行**：✅ **P0-08 通过**——四组复测数字与 `[D]` L312–321 历史基线一致；仅有的 2 条后端 skip 为环境性，非功能回退。

来源标记约定：`[D]` = 《2026-12-01_AI视频全链路平台化项目阶段性交付说明.md》；`[实物]` = 本次复测一手采集（命令/探针/文件）；`[R]` = 历史回执。

---

## 1. 环境指纹（复测当时）

| 项 | 值 | 来源 |
|---|---|---|
| OS | Windows 11 专业工作站版 10.0.22631 (build 22631) | [实物] Win32_OperatingSystem |
| GPU | NVIDIA GeForce RTX 2080 Ti，11264 MiB，驱动 596.49 | [实物] nvidia-smi |
| RAM | 63.9 GB（ComfyUI 报 ram_total 68,628,774,912 B） | [实物] Win32_ComputerSystem + `/system_stats` |
| 磁盘 | C: 可用 645 GB / 已用 4355 GB | [实物] Get-PSDrive |
| 平台解释器 | `platform\.venv` Python 3.11.0 + Django 5.2.18 | [实物] venv 内 `python -c` |
| rea-video 解释器 | `rea-video\.venv` Python 3.13.14 | [实物] `--version` |
| Node / npm | v26.1.0 / 10.5.0 | [实物] |
| ComfyUI | 0.45.0（frontend 1.58.5 / templates 0.11.105），`http://127.0.0.1:8188` | [实物] `/system_stats` |
| 平台 DB | sqlite3（`PIPELINE_DB` 默认分支；WAL + busy_timeout=20000） | [实物] `platform/config/settings.py` L38–64 |
| ffmpeg | 8.0.1（gyan.dev essentials） | [实物] `ffmpeg -version` |
| MINIMAX_API_KEY | **未配置**（`/api/services`：minimax_key = not_configured） | [实物] `/api/services` |

## 2. 服务状态记录

| 服务 | pid | 启动时间 | 探针结果 | 来源 |
|---|---|---|---|---|
| Django 8000 | 25568（父：23652 venv stub） | 2026-12-03 18:24:07 | `/static/workbench/index.html` → 200 (len=553)；`/api/services` → 200 (len=1746)；`/api` 裸路径 → 404（路由根是 `/api/`，见 `platform/config/urls.py`：`path("api/", include("core.urls"))`，裸 `/api` 无路由属正常） | [实物] |
| ComfyUI 8188 | 27252 | 2026-12-04 09:58:19 | `/system_stats` → 200 (len=1133)，版本 0.45.0 | [实物] |
| remake_worker | 13196（stub）/ 10556（子） | 2026-12-04 10:28:34（**本次复测启动**） | 命令：`platform\.venv\Scripts\python.exe manage.py remake_worker --worker-id local --poll-sec 3`；后台作业 `pwsh-0a56899b47c14ad2`，运行中、无报错输出（空闲轮询不打日志） | [实物] |
| DSH Web GUI 3000 | — | — | 无 LISTENING（未占用，符合要求） | [实物] netstat |

### 2.1 「系统 Python 跑 Django」差异的定性（Lead 预检提出的关键差异）

- **现象**：8000 进程命令行是 `C:\Program Files\Python311\python.exe manage.py runserver`，而 `[D]` §9.1 写的是 `platform\.venv\Scripts\python.exe`。
- **核查**：pid 25568 的父进程是 pid 23652（`platform\.venv\Scripts\python.exe manage.py runserver …`），23652 又由 `nohup.exe` 拉起；`platform\.venv\pyvenv.cfg` 的 `home = C:\Program Files\Python311`。即 **venv 的 python.exe 是重 exec stub，真实工作是它 fork 的基座解释器子进程**，子进程继承 venv 环境。
- **铁证**：系统 Python 3.11 自身 **没有安装 Django**（`import django` 失败），而 8000 的 Django 应用正常服务（`/api/services` 返回真实业务 JSON）——其 Django 5.2.18 只能来自 `platform\.venv` 的 site-packages。
- **结论**：运行环境 = `platform\.venv`，与历史基线环境**一致**；命令行显示基座解释器路径只是 venv 重 exec 的表象。**环境性表象差异，非环境分叉。** [实物]
- 按任务要求，未重启该服务；测试中全部显式使用 `platform\.venv\Scripts\python.exe`。

### 2.2 worker 状态

派工时**无 worker 在跑**（全机仅 2 个 runserver 进程 + 1 个 ComfyUI 进程）[实物]。已按 `[D]` §9.1 用后台作业启动（job `pwsh-0a56899b47c14ad2`），进程存活至今，poll-sec=3 空闲轮询。P1+M2 验收 C3/C4 另在测试内验证了 outbox 幂等领取与 fencing 语义 [实物]。

## 3. 四组测试：本次实测 vs 历史基线

历史基线出处：`[D]` L312–321（回执记载值，`[R]` R-23/R-25）；`[D]` L321 明确要求服务在线后重跑，本次为重跑实测。

| 层 | 历史基线 `[D]` L312–321 | 本次实测（2026-12-04） | 耗时 | 对照结论 |
|---|---|---|---|---|
| 后端 `manage.py test core` | **833/833**（含 4 条 BasicGuider） `[R]` | **Ran 833，OK，0 失败，skipped=2**（831 pass + 2 环境性 skip） | 232.9s（P0/P1M2 内部回归又各复跑一遍：133.3s / OK skipped=2，均全绿） | ✅ 总数与失败数一致；2 条 skip 见 §4 逐条定性 |
| 前端 `npm test`（vitest run） | **270/270** `[R]` | **36 文件 270/270 通过，exit=0** | 142.2s（复跑确认 50.2s） | ✅ 一致 |
| P0 验收 `acceptance_p0.py` | **13/13** `[R]` | **13/13 通过，exit=0**（A 六类注入 6 条 + B 历史翻转 3 条 + C 三次一致 1 条 + D 回归 1 条 + E 基线 1 条 + F 目录隔离 1 条） | 约 2m30s（10:33:54→10:36:24） | ✅ 一致 |
| P1+M2 联合验收 `acceptance_p1m2.py` | **19/19** `[R]` | **19/19 通过，exit=0**（A 共享底座 4 + B M2 线 6 + C P1 线 5 + D 跨线 2 + E 回归 2） | 约 3m00s（10:36:30→10:39:30） | ✅ 一致 |

> 历史回执仅作对照，未直接当作当前通过：以上「本次实测」列全部为服务在线下的真实重跑结果，原始输出见 §8 附录。

## 4. 差异逐条说明（不允许只写「有差异」）

| # | 差异 | 分类 | 说明与证据 |
|---|---|---|---|
| 1 | 后端出现 **skipped=2**（历史回执按 833/833 全绿记载，未提 skip） | **环境性** | ① `core.test_p2_recipe.IdentityConsistencyTest.test_missing_dependency_yields_not_established`：skip 原因「本机已装齐质检依赖（该分支需在缺依赖环境验证）」——本机 mediapipe + face_landmarker.task 装齐，缺依赖分支在本机无法构造（`test_p2_recipe.py` L87–91）；② `core.test_p4_prompt_expand.PromptExpansionLiveTest.test_llm_expansion_differs_from_template`：skip 原因「联网测试默认跳过（设 P4_PROMPT_LLM_TEST=1 开启）」——脚本默认策略。两条均为环境/策略性跳过，**非断言失败**；测试集总数 833 与基线相同。 |
| 2 | 8000 命令行显示系统 Python 而非 venv | **环境性（表象）** | 见 §2.1：venv 重 exec 子进程，运行环境即 venv，与基线一致。 |
| 3 | 前端首跑退出码为 1，但 vitest 汇总 270/270 | **环境性（shell 假象）** | PowerShell `2>&1` 合并原生命令 stderr（Vue warn 噪音）触发 `NativeCommandError`，退出码被污染；不复现合并 stderr 复跑：**exit=0，270/270**。判定以 vitest 汇总与复跑退出码为准。 |
| 4 | 后端测试输出含 `[collector] 进度写库失败：database table is locked`、`_beat` 线程 OperationalError traceback 等噪音 | **环境性（测试内构造场景）** | 为用例故意构造的 sqlite 并发锁/心跳场景日志，对应断言全部通过（结果 OK）；不是产品缺陷的新证据。 |
| 5 | `MINIMAX_API_KEY` 未配置（`/api/services` 探针 not_configured） | **环境性（已知待办）** | `[D]` §8.1 已列「R8 付费成片需 MINIMAX_API_KEY，未配置前不得宣称成本闭环」；不在 P0-08 四组复测范围内，不影响本次结论。 |

**失败项清单**：本次复测 **0 条功能性失败**；仅 §4-1 的 2 条环境性 skip。影响面：缺依赖分支与联网 LLM 分镜两路行为本次未在实机断言（见 §7 未覆盖项），其余 831 条后端断言、270 条前端断言、13+19 条验收断言全部通过。

## 5. 已知踩坑规避情况（`[D]` §7 前 6 条）

| 踩坑（`[D]` §7） | 规避机制 | 本次复测证据 | 来源 |
|---|---|---|---|
| 提示词内容污染 | 中性兜底 / 通用映射 / 闸门绑实审对象 + 内容完整性测试 | `core/test_prompt_content_integrity.py` 在 833 内执行通过 | [实物] |
| 显存卡死 | 本机 probe 实测帧上限，超限继续切或标无解 | `core/test_p2_local_caps.py` 在 833 内执行通过；`/api/services` meta.vram_mb=11264 与 nvidia-smi 一致 | [实物] |
| 参考图全共用 | 按单元镜次抽帧 + 跨单元重图强约束 | `core/test_t5_unit_ref_frames.py` 通过；测试日志可见守卫实发：「参考图绑定是一份『全 Run 共用』的绑定……拒绝生成」 | [实物] |
| BasicGuider 连线错槽位 | 连线按 inputs 数组下标 + dry-run 校验 + 回归测试 | `core/test_t5_basic_guider_wiring.py` 4 条（槽位正确性 / inputs 一致性 / API prompt 映射）全部通过，833 总数含此 4 条与 `[R]` R-25 口径一致 | [实物] |
| 机器被打满 | 同源复用 + worker 准入（并发上限 + 同源互斥） | `core/job_admission.py` 存在；测试日志可见「并发上限已满（本机同时最多 1 条 DECOMPOSE）→ 退回等待」「同源已有成功拆解 → 复用，不重拆」 | [实物] |
| 状态/批准链不一致 | 按钮与后端守卫同源 / AWAIT_HUMAN→rerun / plan 带 revision+hash | P1M2 验收实测：C4 旧 fencing token commit 被拒（RECONCILE_REQUIRED）、B4 非法决议三类 400、D1/D2 两链批准同表同结构 | [实物] |

## 6. 结论

**P0-08 通过。** 服务基线已恢复（8000 / 8188 / worker 均在线），四组复测数字与 `[D]` L312–321 一致：后端 833（0 失败，2 条环境性 skip）、前端 270/270、P0 13/13、P1+M2 19/19。无必须先修的环境问题。

## 7. 未覆盖 / 未验证项

1. **R8 付费成片链路**：`MINIMAX_API_KEY` 未配置，未验证（`[D]` §8.1 待办）。
2. **R6/R7 本机实跑**：`[D]` §8.1 标注「已实现未实跑」，本次未触发。
3. **前端 E2E**（`npm run test:e2e` → `tests/e2e/run_all.py`）：未单独执行；当前版 `acceptance_p1m2.py` E 组实测仅 E1 后端 + E2 前端两项（与脚本现行输出一致）。
4. **worker 真实出片（R5 样片）**：仅验证进程在线与测试内 outbox/fencing 语义，未触发真实生成作业。
5. **两条默认 skip 的分支行为**：缺依赖环境的配方结论分支、联网 LLM 分镜（需 `P4_PROMPT_LLM_TEST=1`）。
6. **MySQL 分支**：本次按默认 sqlite 分支复测，`PIPELINE_DB=mysql` 未验证。
7. **旧样片全量重出**（`[D]` §8.2 待办）：不在本任务范围。

## 8. 复现命令（本次实际执行）

```powershell
cd C:\AI\Ai_Agent\AI自媒体赛道

# 0. 服务（复测时 8000/8188 已在线；worker 由本次启动）
platform\.venv\Scripts\python.exe platform\manage.py remake_worker --worker-id local --poll-sec 3   # 后台常驻

# 1. 后端测试（833，OK，skipped=2，232.9s）
platform\.venv\Scripts\python.exe platform\manage.py test core

# 2. 前端测试（270/270，exit=0）
cd platform\frontend; npm.cmd test; cd ..\..

# 3. P0 验收（13/13，exit=0）
rea-video\.venv\Scripts\python.exe _tools\p0\acceptance_p0.py

# 4. P1+M2 联合验收（19/19，exit=0）
platform\.venv\Scripts\python.exe _tools\p1m2\acceptance_p1m2.py
```

## 9. 附录：原始证据文件

| 文件 | 内容 |
|---|---|
| `docs/baseline/_backend_test_output.txt` | 后端 833 测试完整输出（Ran 833 / OK skipped=2） |
| `docs/baseline/_frontend_test_output.txt` | 前端 vitest 完整输出（270/270） |
| `docs/baseline/_p0_acceptance_output.txt` | P0 验收 13/13 完整输出 |
| `docs/baseline/_p1m2_acceptance_output.txt` | P1+M2 验收 19/19 完整输出 |
| `output/review/p0_acceptance_20261204-103354.json` | P0 验收机器可读报告 |
| `output/review/p1m2_acceptance_20261204-103630.json` | P1+M2 验收机器可读报告 |
| `output/logs/p0_regression_acceptance.log` | P0 内部回归（833 全绿）日志 |
| `output/review/approval_baseline_20261204-103624.md` | P0-E 形式批准率基线（本次重建并上墙） |
