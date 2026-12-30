# P3-11 · 复测证据

> **对应**：`docs/baseline/P3-11-failure-analysis.md`（根因分析）。
> **owner**：集成与测试 owner（主控代写，2026-12-07）。
> **环境**：Python 3.11（`platform/.venv`）· Django 测试运行器 `manage.py test`。
> **结论**：**既有失败已修复**；全量套件 **833 条 / OK (skipped=2) / 0 失败**；
> stderr 噪声 **清零**；生产库 **逐字节未变**。

---

## 1. 复测对象与判定口径

| 项 | 内容 |
|---|---|
| 被复测的失败 | `test_vertical_loop_freezes_plan`（P2 遗留，原始 `FAILED (failures=1, skipped=2)`） |
| 判定 | **修复**，且修复**不得**依赖「让机器态保持新鲜」这种会复发的手段 |
| 附带口径 | stderr 噪声（`database table is locked` / `Exception in thread`）归零；生产库零污染 |
| 禁止 | 改业务逻辑求绿、弱化断言、删用例、以 skip 冒充通过 |

---

## 2. 三场景验证（用例已与 7 天 TTL 及 ComfyUI 历史解耦）

| # | 场景 | 探针状态 | 期望 | 实测 | 判定 |
|---|---|---|---|---|---|
| **①** | 探针**在位** | `probed_at` = 当日，`measured_timings` 有效 | 用例正常执行并通过 | `OK`（EXIT=0） | ✅ |
| **②** | 探针**移除** | 文件不存在 | **skip 而非 fail**（环境事实缺失） | `OK (skipped=1)`（EXIT=0） | ✅ |
| **③** | 探针**人为过期 60 天** | `probed_at` = 60 天前 | 用例**仍通过**（注入的是确定性探针） | `OK`（EXIT=0） | ✅ |

> 场景 ③ 是关键：即使真实探针过期，用例也**不受影响** —— 因为它不再依赖机器态。
> 场景 ② 保证「环境缺失 → skip」而非「环境缺失 → fail 冒充真实问题」。

---

## 3. 全量套件（P2 基线 + 4 次递进）

| # | 轮次 | 结果 | 耗时 | `database table is locked` | `Exception in thread` | 证据文件 |
|---|---|---|---|---|---|---|
| 1 | **修复前基线**（P2 遗留） | `FAILED (failures=1, skipped=2)` | 本轮未实测 | 本轮未实测 | 本轮未实测 | P2 记录 + 主计划 §4.3 |
| 2 | 用例修复后（心跳未隔离） | `OK (skipped=2)` | 204.352 s | 54 | 1 | `2026-12-07_p311_fullsuite.txt` |
| 3 | 心跳隔离后（T5 拆解链） | `OK (skipped=2)` | 135.077 s | 63 | 1 | `2026-12-07_p311_fullsuite_after_heartbeat.txt` |
| 4 | 第二处心跳隔离后 | `OK (skipped=2)` | 125.176 s | 53 | **0** | `2026-12-07_p311_fullsuite_final.txt` |
| 5 | **采集链隔离后（最终）** | **`OK (skipped=2)`** | 138.766 s | **0** | **0** | `2026-12-07_p311_fullsuite_v2.txt` |

**结论**：

* ✅ **833 条全绿**，0 失败 —— P3-02/03/04/05/09 的「上游全绿」前置条件**成立**。
* ✅ 噪声：`database table is locked` **首轮实测 54 → 峰值 63 → 0**；`Exception in thread` **1 → 0**；
  `[collector]` **59 → 0**（采集链，末轮才隔离）。
* ✅ 耗时 **204 s → 139 s**（心跳线程不再与测试事务争锁，省下约 65 s）。
* ✅ 剩余 **2 条 skip** 是**既有的、设计性的**（非本任务引入）。

> 轮次 3 的 `lock` 反而升到 63，是因为「第二处心跳（`remake_worker`）」与「采集链心跳」
> 仍在跑 —— 它们此前被第一处心跳的 traceback 淹没。**逐环隔离**才看得清。

> **更正（2026-12-07）**：本表初版把**首轮实测**的噪声计数（`54` / `1`）误填在「修复前基线」行。
> 该行在本轮**没有**实测计数（未重跑修复前的套件），已改为「本轮未实测」；
> 结论行的噪声口径同步改为「首轮实测 54 → 峰值 63 → 0」，并补记 `[collector]` 计数。

---

## 4. 生产库零污染

| 项 | 值 |
|---|---|
| 路径 | `platform/db.sqlite3` |
| P2 基线 SHA256 | `a596fe30e927047d665af66c376f78876a01304812c6f30c0bbd5aeac609d52f` |
| 本轮复测后 SHA256 | `a596fe30e927047d665af66c376f78876a01304812c6f30c0bbd5aeac609d52f` |
| 结论 | **逐字节一致** —— 测试未写生产库 |

> 平台测试用**独立测试库**（Django 测试框架按 `test_<库名>` 建库并在结束时销毁），
> 且 `conftest.py` 另有 `guard_production_db_untouched` 会话级 fixture 做守门。

---

## 5. 改动清单（可复核）

| 文件 | 改动 | 性质 |
|---|---|---|
| `platform/core/test_p1_vertical.py` | 补 `import sys`；规范名注册 `constraint_solver`；新增 `_read_probe_file()` / `_deterministic_probe()`；断言改从**单元级**取 `local_frames_max` 并加**注入生效性自检** | 用例侧（不改业务） |
| `platform/core/testmode.py` | **新增**：`underTestRunner()` —— 测试运行器判定**单一真源** | 新增 |
| `platform/core/remake_runner.py` | `under_test_runner()` 改为委托共享实现 | 重构 |
| `platform/core/remake_decompose.py` | 心跳异常捕获（`logger.warning` + `break`）；测试期不启动心跳线程 | 隔离 |
| `platform/core/management/commands/remake_worker.py` | 第二处 `_beat` 同款处理 | 隔离 |
| `platform/core/collector.py` | 采集进度心跳测试期不启动；`print` → `logger`（生产 WARNING / 测试 DEBUG，**不吞异常**） | 隔离 + 降噪 |

**未改动**：`platform/core/apps.py`（P2-06 的 `ready()` 钩子保持移除）·
`platform/core/remake_views.py`（上游字段契约）· 任何业务逻辑。

---

## 6. 复现命令

```powershell
cd C:\AI\Ai_Agent\AI自媒体赛道\platform

# 全量套件
& .\platform\.venv\Scripts\python.exe manage.py test 2>&1 | Tee-Object -FilePath ..\output\verification\2026-12-07_p311_fullsuite_v2.txt

# 单点复测（三场景）
& .\platform\.venv\Scripts\python.exe manage.py test core.test_p1_vertical -v
```

**探针现状（实测）**：`out/capability_probe.json`
`probed_at = 2026-12-06T20:15:16.653582+08:00` · `measured_timings` = 742.7 s / 1092.4 s ·
`hardware.vram_mb = 11264` · `models_on_disk` = 7 项 · 23,720 B。

---

## 7. 剩余 skip 清单（**非本任务引入**，逐条登记）

| 用例 | 跳过原因 | 归属 |
|---|---|---|
| `test_rq_06_64kib_three_layers` | 64 KiB 上限分支在当前实现下**不可达**（`CANVAS-CONTRACT.md` §4.3 D-2：52 KiB 单页预算与 36 KiB 投影预算总是先触发） | 设计性；留待 RQ-14 |
| `test_fb_align_check.py` 的 align-check 对照 | 本轮两法一致，**无对照行**可打印（双哈希原语等价的回归闸） | 条件性 |

---

## 8. 结论

> **P3-11 的既有失败 = 已修复**（不是「登记为已知问题」）。
> 修复路径为「**去掉机器态耦合 + 确定性注入 + 自检断言**」——
> **未**改业务逻辑、**未**弱化断言、**未**删用例、**未**靠让探针保持新鲜来掩盖问题。
> 全量套件 **833 条全绿 / 0 失败 / 噪声清零**，生产库 **零污染**。
