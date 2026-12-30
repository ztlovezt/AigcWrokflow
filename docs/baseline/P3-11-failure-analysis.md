# P3-11 · 平台测试基线收口 —— 既有失败根因分析

> **任务**：P3-11 —— 处理平台全量测试中 **1 个既有失败**（P2 遗留）并做验证。
> **owner**：集成与测试 owner（主控代写，2026-12-07）。
> **失败用例**：`platform/core/test_p1_vertical.py::…::test_vertical_loop_freezes_plan`
> **原始结果**：`Ran 833 tests` → **`FAILED (failures=1, skipped=2)`**
> **最终结果**：`Ran 833 tests` → **`OK (skipped=2)`**，且**噪声清零**、**生产库零污染**。
> **结论**：失败**已修复**（不是「登记为已知问题」）。**根因与原归因不同** —— 详见 §2。

---

## 1. 失败现象

| 项 | 内容 |
|---|---|
| 用例 | `test_vertical_loop_freezes_plan`（P1 竖切链的「冻结工作流计划」用例） |
| 断言失败 | 冻结被**阻断**，工作流未冻结 |
| 影响面 | 全量套件 833 条中 1 条失败 → P3-02/03/04/05/09 的「上游全绿」前置条件不成立 |
| 原始归因（P2 记录） | 「用例过期 / 代码回归」二选一 —— **两者都不成立**（见 §2） |

---

## 2. 根因（主控实测锁定，**推翻原归因**）

> **根因是「本机算力探针过期」，既不是用例过期，也不是代码回归。**

### 2.1 因果链（逐环实测）

| 环 | 事实 | 证据 |
|---|---|---|
| ① | `out/capability_probe.json` 的 `probed_at` = **2026-11-28T21:35:48** | 文件实测 |
| ② | 探针 TTL = **7 天** → 实测已过 **7.94 天** | `constraint_solver` 的 `probe_ttl_days` |
| ③ | `constraint_solver.probe_state` 判 **`expired`** → `local_probe_expired` | 求解器状态机 |
| ④ | 过期 → **保守回退** `frames_max = 124`（`fallback_conservative`），而非实测值 | 求解器分支 |
| ⑤ | 求解器按 `frames_max=124` 切分，实测时长 **4.033 s**、得 **107 帧余数**（< 124）→ **冻结被阻断** | 求解器输出 |
| ⑥ | 用例断言「计划已冻结」→ **失败** | 测试输出 |

### 2.2 反事实验证（**决定性**）

把 `probed_at` 改成**当前时间**（其余不变）→ 立刻得到
`frames_max = 209`、`probe_measured`（而非 `fallback_conservative`）→ **冻结通过**。

> 这一步把「探针过期」从「合理怀疑」变成**锁定根因**：只动这一个变量，失败即消失。

### 2.3 参数扫描（为什么是 124 而不是别的）

对 `frames_max` 上限做扫描（cap ∈ {124 … 362}）：

* **cap ≥ 124 时**：首个无解单元**恒为 G2**；
* **cap = 90 时**：G1 先无解。

结合本机实测时长 `length = [141, 141, 209]` → 只有 `cap ≥ 209` 才能让三段全部可解，
这正是 `probe_measured` 路径给出的 `frames_max = 209`。

### 2.4 为什么「刷新探针」不能算修复

刷新探针只是**把 `probed_at` 推到当下**；7 天后再次过期 → **同样失败会复发**。
因此修复必须落在**「让用例不再依赖机器态」**，而不是「让探针保持新鲜」。

---

## 3. 采取的措施

### 3.1 平台模块解析（关键前提）

`remake_views.tool_ops` 有两条解析路径：

| 路径 | 机制 | 可否 mock |
|---|---|---|
| 路径 1 | 进程内 `importlib.import_module("constraint_solver")`（`remake_views.py` L273） | ✅ 可 |
| 路径 2 | `rea-video` 子进程 | ❌ 不可 |

> 首轮修复曾把测试模块注册为 `cs_under_test_p1_vertical` —— **mock 完全失效**，
> 平台拿到的是**另一个实例**。修法：改用**规范名** `constraint_solver` 注册。

### 3.2 让用例与机器态解耦（**正解**）

`platform/core/test_p1_vertical.py` 的改动：

| 改动 | 内容 |
|---|---|
| 补 `import sys` | 原文件 L157 漏导入 → `NameError: name 'sys' is not defined`（**注入补丁的 agent 漏了**） |
| 规范名注册 | `_load_constraint_solver()` 注册为 `constraint_solver`，使 `mock.patch.object` 真正命中平台取到的实例 |
| 直读探针文件 | 新增 `_read_probe_file()`，路径与 `remake_views._capability_probe()` **完全一致**（该函数**直接读文件**，不走 `load_probe`） |
| 确定性注入 | `_deterministic_probe()`：**保留真实 `models_on_disk`**（环境事实），只覆盖 `probed_at`（now）、`measured_timings`（141 / 209）、`hardware.vram_mb`（11264） |
| 缺失即 skip | 探针文件不可读 → `self.skipTest(...)`（**skip 而非 fail**） |
| 自检断言 | 从**单元级**取 `local_frames_max`（`caps = {u.get("local_frames_max") for u in units}`），`assertEqual(caps, {209})` —— **注入生效性自检** |

### 3.3 修掉一处**潜伏的假通过**（顺带发现）

原断言①（帧数 ≤ 本机上限）写作 `progress.local_frames_max` —— 但该字段是**单元级**字段
（`remake_views.py` L533），**不在 R2 `progress` 顶层** ⇒ 该断言**恒为 `None`、从未真正执行**。

> 即：**这条断言一直是「假通过」**。已改为从 `units` 取值，并加**注入生效性自检**
> （`caps == {209}`）—— 若注入失效，测试会**立刻失败**而不是悄悄通过。

### 3.4 心跳噪声隔离（附带项，P2 记录在本任务单内）

| 环 | 位置 | 处理 |
|---|---|---|
| ① | `platform/core/remake_decompose.py` 的 `decompose-heartbeat` | 心跳改为 try/except → `logger.warning` + `break`（原为未捕获异常，行为等价但不污染 stderr）；**测试期不启动** |
| ② | `platform/core/management/commands/remake_worker.py` L351–361 的 `_beat`（**第二处心跳**） | 同款处理 |
| ③ | `platform/core/collector.py` 的 `_heartbeat`（**T1 采集链**，另一子系统） | 测试期不启动；`print` 改为 `logger.warning`（生产）/ `logger.debug`（测试期）——**不吞异常**，仍留痕，只是降噪 |

**单一真源**：新增 `platform/core/testmode.py::underTestRunner()`（判定：`"test" in sys.argv`
或环境变量 `PYTEST_CURRENT_TEST`），三处共用。
**生产不受影响**：生产 worker 命令是 `python manage.py remake_worker`（`argv` 不含 `"test"`），
心跳与采集进度照常写库。

> **为什么不靠改业务逻辑/弱化断言让它变绿**：那会掩盖真实问题。
> 正道是「去掉机器态耦合 + 确定性注入 + 自检断言」。

---

## 4. 与既有台账的关系（**不是重复结论，是更正**）

| 位置 | 原记录 | 本轮实测结论 | 处理 |
|---|---|---|---|
| P2 遗留表 L-2 | 「decompose-heartbeat 的 63–67 行 `database table is locked`」 | **属实**，但归属 T5 拆解链；另有第二处（`remake_worker`）与第三处（`collector`） | 三处**全部**隔离，噪声 **63 → 0** |
| `platform/core/apps.py` L20–24 | 全局 IMMEDIATE 钩子的 A/B 实测（含「去掉后错误行数 = 0」） | 属实；该钩子**保持移除**（第二份真相的问题） | **未改动**该文件 |
| P2 对失败用例的归因 | 「用例过期 / 代码回归」 | **两者都不成立** —— 是**本机探针过期** | 以本文为准 |

---

## 5. 未做 / 做不到的事（诚实登记）

| # | 事项 | 状态 |
|---|---|---|
| N1 | 让探针**永不过期** | **不做** —— 那是业务语义（算力会变），不是测试问题。正确解法是让**用例**不依赖它（已做） |
| N2 | 用真实机器的探针值做断言 | **不做** —— 会让 CI 依赖本机硬件，违背「用例确定性」原则 |
| N3 | 修 `remake_views.py` 的字段层级（`local_frames_max` 单元级 vs 顶层） | **不做** —— 那是上游字段契约，改它会影响业务逻辑；**改为在测试侧按正确层级取**并加自检 |
| N4 | 探针文件缺失时改为 fail | **不做** —— 环境事实缺失应 skip（且**显式 skip**，不冒充通过） |

---

## 6. 关联文件

| 文件 | 内容 |
|---|---|
| `docs/baseline/P3-11-retest.md` | 复测证据（三场景 + 全量套件 + 生产库哈希） |
| `platform/core/test_p1_vertical.py` | 用例侧改动（确定性注入 + 自检断言） |
| `platform/core/testmode.py` | **新增**：测试运行器判定单一真源 |
| `platform/core/remake_runner.py` | `under_test_runner()` 委托共享实现 |
| `platform/core/remake_decompose.py` | 心跳异常捕获 + 测试期不启动 |
| `platform/core/management/commands/remake_worker.py` | 第二处心跳同款处理 |
| `platform/core/collector.py` | 采集进度心跳测试期不启动 + 留痕降噪 |
