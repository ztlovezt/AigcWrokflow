# P2-08 · 平台侧契约测试集

> **角色**：集成与测试 owner（§6.1「契约测试、回归、需求→证据映射」；**不改业务代码来"修绿"**）
> **交付物**：`platform/core/film_bridge/tests/**`
> **写范围**：本目录（含 `_fixtures/**`、`conftest.py`、`pytest.ini`）
> **不碰**：`platform/core/film_bridge/` 下非 tests 的文件、`platform/core/models.py`、
> `platform/core/remake_views.py`、`docs/contract/**`、`toonflow/`

---

## 1. 怎么跑

```powershell
cd C:\AI\Ai_Agent\AI自媒体赛道\platform
.venv\Scripts\python.exe -m pytest core/film_bridge/tests -v
```

只跑某一类：

```powershell
.venv\Scripts\python.exe -m pytest core/film_bridge/tests -m failclosed -v
.venv\Scripts\python.exe -m pytest core/film_bridge/tests -m snapshot -v
.venv\Scripts\python.exe -m pytest core/film_bridge/tests -m "unauthorized or concurrency or idempotent" -v
```

依赖：Python 3.11（`platform/.venv`）、pytest 9.0.2、pytest-django 4.14.0、jsonschema 4.26.0。
`pytest-django` 是本轮为「按 Lead 指定的命令可跑」而装入 `platform/.venv` 的（上游 Toonflow 仓库**未新增任何依赖**）。

`pytest.ini` 放在**本目录**而不是 `platform/` 根：pytest 的 rootdir 解析是
「从入参的祖先目录向上找 ini 文件」，`core/film_bridge/tests/pytest.ini` 会被优先命中，
因此**不需要改动 `platform/` 根目录**（写范围只含本目录）。

---

## 2. 测试库隔离 —— 机制与自证

### 2.1 机制（三层）

| 层 | 做法 | 位置 |
|---|---|---|
| **① 显式临时文件库** | 会话开始时把 `DATABASES['default']['TEST']['NAME']` 指向系统临时目录里的 `p208-test-<pid>-<rand>.sqlite3`；pytest-django 随后建库并 `migrate`；会话结束**删文件**。<br>**不用 Django 默认的内存库** —— 内存库进程退出即消失，事后无从自证；文件库可自证「跑在哪个库上」，且用完即删 | `conftest.py::explicit_file_test_database`（session 级 autouse，**不依赖** `django_db_setup`，因此一定在建库**之前**执行） |
| **② 事务回滚** | 每个带 `django_db` 的用例跑在事务里，结束即回滚 → 用例之间互不残留 | pytest-django 内置 |
| **③ 生产库哈希守卫** | 会话开始记录 `platform/db.sqlite3` 的 SHA256，会话结束比对；**任何一次写入都让守卫失败** | `conftest.py::guard_production_db_untouched`（session 级 autouse） |

### 2.2 可复用的独立测试库夹具（集成 owner 的接口约定，本套件落地）

```python
from _fixtures.dbstate import IsolatedTestDb, file_sha256

isolated_test_db.name                     # 生效的测试库名
isolated_test_db.production_path          # 生产库路径（只读参照）
isolated_test_db.is_production            # 是否误用生产库
isolated_test_db.assert_isolated()        # 断言：生效库不是生产库、且是内存库
isolated_test_db.assert_production_untouched()   # 断言：生产库逐字节未变
```

任何一条用例都可以调用 `isolated_test_db.assert_production_untouched()` 自证没污染生产库。

### 2.3 副作用快照（负向用例的「无副作用」怎么断言）

`_fixtures/dbstate.py` 对 8 张证据态表（`Run` / `NodeTask` / `Artifact` /
`ExecutionAttempt` / `Decision` / `Asset` / `Outbox` / `LedgerEntry`）同时记录：

* **行数** —— 证明「没新建 Run / Attempt / Artifact」；
* **全行规范化摘要 SHA256** —— 证明「**既有行没被改写**」（只比行数会漏掉「当前锁被覆盖」）。

```python
before = snapshot_state()
... 被测调用（预期被拒绝）...
assert_no_side_effects(before)      # 行数 + 摘要都必须不变
assert_only_new_rows(before, expected_new={"Run": 1})   # 幂等类正向：只允许新增指定行数
```

### 2.4 实测证明

| 项 | 实测 |
|---|---|
| 运行前后 `platform/db.sqlite3` 的 SHA256 | `773A3466E359CD0E30ABC1BE63EAD348E7EA8B518E952D71D41A8AF413F8254C` → **同一值**（逐字节未变） |
| 运行前后生产库行数 | Decision **58** / Artifact **69** / creativelock **0** → **完全一致**（Lead 的 `_lead_db_guard.py` 独立复核：`OK 生产库行数未变`） |
| 生效测试库 | **显式临时 SQLite 文件**（`%TEMP%\p208-test-<pid>-<rand>.sqlite3`），会话结束**已删除**（实测目录内 0 个残留） |
| 守卫用例 | `FB-INFRA-01`（生效库 ≠ 生产库且是文件库）、`FB-INFRA-01b`（独立夹具自证：库是文件、生产库未变）、`FB-INFRA-02`（生产库确实存在 —— 否则隔离断言失去意义） |
| 探测器非空转 | `FB-INFRA-03`（能发现新增行）、`FB-INFRA-04`（能发现既有行被改写）、`FB-INFRA-05`（空闲时无差异） |

> **历史坑（不要重蹈）**：集成 owner 的 `_verify/p206_*.py` 曾**直接往生产库**
> `platform/db.sqlite3` 写测试残留（Decision +4 / Artifact +9 / creativelock +4）。
> 本套件是 pytest 路线，不经过那类脚本路径；且守卫会把任何写入当场暴露。

---

## 3. 目录树

```
platform/core/film_bridge/tests/
├── README.md                      # 本文件
├── pytest.ini                     # DJANGO_SETTINGS_MODULE / 收集规则 / marker 注册
├── conftest.py                    # 路径装配 + 隔离守卫 + 公共 fixture
├── base.py                        # 测试基类：真负向断言助手（assert_rejected 等）
├── _fixtures/
│   ├── __init__.py
│   ├── contracts.py               # 契约装载器（docs/contract/** 只读）
│   ├── dbstate.py                 # 副作用快照 + 独立测试库夹具（IsolatedTestDb）
│   ├── domain.py                  # 平台侧证据态构造器（Run/Decision/Artifact/…）
│   ├── manifest.py                # ContextManifest 夹具（合法清单 + 破坏）
│   └── seam.py                    # 适配点清单（P2-05/06/07 的唯一期望接口）
├── test_fb_infrastructure.py      # 骨架自检（FB-INFRA-*）
├── test_fb_contract_snapshot.py   # 契约形态快照（FB-SNAP-*）
├── test_fb_contract_negative.py   # P2-01/02/03 负向 + 语义层（FB-CN-*）
├── test_fb_p204_failclosed.py     # P2-04 O0–O3 fail-closed（FB-P204-*）
├── test_fb_p205_p207.py           # P2-05 幂等 + P2-07 回执分层（FB-P205-* / FB-P207-*）
├── test_fb_align_check.py         # 跨契约哈希对齐（FB-ALIGN-*）
├── test_fb_failclosed.py          # ContextManifest fail-closed（FB-FAIL-*）
├── test_fb_negative_matrix.py     # 五类负向矩阵（FB-SNAPB/UNAUTH/CONC/IDEM/FAILB-*）
├── test_canvas_contract_regression.py   # 画布契约 53 条（RC/RT/RQ/W）
└── _canvas_runner/
    └── runner.ts                  # bun 观测器：驱动**上游真实模块**，只吐观测值
```

---

## 4. 命名规范

| 对象 | 规范 | 例 |
|---|---|---|
| 用例文件 | `test_<域>_<主题>.py` | `test_fb_contract_negative.py`、`test_canvas_contract_regression.py` |
| 用例函数 | `test_<类>_<编号>_<行为>` | `test_fb_cn_05_validator_passed_false_is_rejected_by_semantic_layer` |
| 用例编号 | `FB-<域>-<序号>`（本套件）/ `RC/RT/RQ/W`（画布契约，沿用 §6.5 编号） | `FB-P204-01` / `RC-14` |
| 标记 | `snapshot` / `unauthorized` / `concurrency` / `idempotent` / `failclosed` / `pending_contract` | `pytest -m failclosed` |
| 观测器 | `_canvas_runner/runner.ts` —— **只观测、不断言**；断言一律写在 Python 侧 | |

**编号纪律**：画布契约用例沿用 `CANVAS-CONTRACT.md` §6.5 的 `RC/RT/RQ/W` 编号，
便于与 P1-07 的实测逐项回填；本套件自造的用例用 `FB-*` 前缀，两套互不串号。

---

## 5. fixture 设计

| fixture | 作用域 | 作用 |
|---|---|---|
| `contract_paths` | session | 契约目录位置（`docs/contract/**`） |
| `production_db_path` | session | 生产库路径（只读参照） |
| `test_database_name` | session | 生效测试库名 + **断言不是生产库** |
| `isolated_test_db` | session | 独立测试库句柄（`IsolatedTestDb`），提供隔离自证接口 |
| `guard_production_db_untouched` | session autouse | 生产库哈希守卫 |
| `cm` / `validator` | module | P2-03 `context_manifest` / P2-01 `validate_contract` 模块 |
| `package` / `unit_map` / `good` / `manifest` | function | 合法样本副本（破坏操作的基线） |
| `canvas_obs` | session | 跑一次 bun 观测器，返回 `{caseId: 观测值}` 与 `{caseId: 错误}` |

---

## 6. 五类验收的用例清单与状态

| 类别 | 编号 | 用例 | 状态 |
|---|---|---|---|
| **契约快照** | FB-SNAP-01~11 | ShotPackage / ShotUnitMap 的 schema 合法性、必填冻结、顶层封闭、哈希格式、跨文档一致 | ✅ 已写 · 可执行 |
| | RC-01~RC-15 | 画布契约 15 条（文件指纹 / 结构 / 版本 / 补丁 / `.iife.js` 未打补丁的既有结论） | ✅ 已写 · 可执行 |
| | FB-SNAPB-01 | 交接产出的证据态与契约一致 | ✅ 已写 · 可执行（P2-05 落地后激活） |
| **越权** | FB-UNAUTH-01~03 | 缺 unit / 缺 binding / 缺批准 → 拒绝且无副作用 | ✅ 已写 · 可执行（P2-05 落地后激活） |
| **并发** | FB-CONC-01 | 并发锁稿只有一个当前锁（CAS，过期 revision 被拒且不覆盖先提交者） | ✅ 已写 · 可执行（P2-07 落地后激活） |
| **幂等** | FB-IDEM-01~02 / FB-P205-01~03 | 重复交接幂等 / 错 hash 拒绝 / 幂等由**数据库唯一索引**保证 / 不同三元组不误吞 | ✅ 已写 · 可执行 |
| **fail-closed** | FB-FAIL-00~14 | ContextManifest 的 C1–C10 + canary 扫描 | ✅ 已写 · 可执行 |
| | FB-CN-01~16 | ShotPackage / 映射 / ContextManifest 的快照与负向（含**语义层** `validator.passed=false`） | ✅ 已写 · 可执行 |
| | FB-P204-01~11 | O0–O3：**缺 input schema / 缺 validator / 缺 gate** 三类分别被拒 + 各节点缺必填 | ✅ 已写 · 可执行 |
| | FB-P207-01~07 | 回执分层：R5 逐镜 / R6 追加 qa / R7 追加 cost / R8 成功才追加 release / R8 不可用 → `BLOCKED_R8` / 未到 R8 是 `IN_PROGRESS` / 回执不落库 | ✅ 已写 · 可执行 |
| | FB-ALIGN-01~04 | 跨契约哈希对齐（`align-check`） | ✅ 已写 · 可执行 |
| | RQ-06 / RQ-14 / RQ-15 | 64 KiB 三层行为 | ✅ 已写 · 可执行（RQ-06 的 64 KiB 上限分支**不可达**，按 §4.3 D-2 如实断言） |

**适配点（seam）**：按主控裁定**不建别名导出**（一个模块一份实现，避免两份真相），
测试直接指向实际实现模块：

| seam | 实际模块 |
|---|---|
| `handoff` | `core.film_bridge.handoff_t5.handoff` |
| `current_lock` / `lock_current_draft` | `core.film_bridge.lock_service.find_current_lock` / `.lock_draft` |
| `validate_shot_package` | `core.film_bridge.contract.validate_shot_package` |
| `map_units` / `bind_assets` | `core.film_bridge.mapping.build_content_map` / `core.film_bridge.binding.build_manifest` |

### 待覆盖（**环境边界**，非「因为难」）

全部 14 条 skip 都属于下面三类，逐条注明了对应的 CANVAS-CONTRACT 条目：

| 编号 | 边界 | 复现路径 |
|---|---|---|
| RT-14 / RT-17 / RT-18 / RQ-09~RQ-12 / W-01~W-03（**13 条**） | 画布**写路径** —— 需要装配 `apps/web` 的画布宿主 + VueFlow 运行时 | `CANVAS-CONTRACT.md` §4.1.1 **T-C** |
| RT-15 / RT-16（**2 条**） | UI 级拖拽 —— 需要 headless Chrome 真实拖拽环境 | `CANVAS-CONTRACT.md` §4.1.1 **T-B** |
| RQ-06（**1 条**） | 64 KiB 上限分支在当前实现下**不可达** —— 52 KiB 单页预算与 36 KiB 投影预算总是先触发 | `CANVAS-CONTRACT.md` §4.3 **D-2**（结论固化在 `test_rq_14_64kib_branch_unreachable` 里） |
| FB-ALIGN-04（**1 条**） | `align-check` 本轮两法一致 → 没有打印递归版对照行 | 该用例是**条件式**：两法不一致时才会打印对照 |

---

## 7. 画布契约 53 条的落地方式（G-1）

`CANVAS-CONTRACT.md` §6.5 的 53 条回归用例，原先只有 P1-07 的一次性实测（259 项断言、
原始输出未落盘）。本套件把它落成**可重复执行**的回归集：

* **T-A 源码级 headless** —— `_canvas_runner/runner.ts` 用 **bun 1.4.5** 直接
  `import` **上游真实源码**（`packages/nodeScaffold/src/{connection,values,nodeInputs}.ts`、
  `packages/tools/canvas/src/runtime.ts`、`apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts`、
  `apps/web/src/pages/workspace/canvasFile.ts`），以 mock 数据驱动**真实实现**，
  **只吐观测值**（JSON）；**断言全部写在 Python 侧**，逐条对应 §6.5 的 oracle。
* **静态指纹** —— RC-01~03 / RC-08 / RC-11~15 直接对上游文件与 `bun.lock` 取证。

**D2 边界**：本套件只**观测**上游契约行为，**不把任何 Toonflow 对象写进 Django**，
也不在 Django 侧断言 Toonflow 内部对象；Django 侧的证据态断言在 `test_fb_*.py`。

---

## 8. 三条硬纪律（落在代码里）

1. **禁止改业务代码让测试变绿** —— 本套件只读 `platform/core/film_bridge/**`；
   实现不到位就 `skip`（写明缺什么、归谁）或 `fail`（写明失败原因），
   **绝不改 `platform/core/**` 的实现迁就测试**。
2. **真负向** —— `base.FilmBridgeContractTest.assert_rejected()` 要求
   **抛异常**且**无副作用**；返回错误码 / 返回 False / 返回带 error 字段的字典，
   **都不算拒绝**。
3. **不双写（D2）** —— 本套件不提供任何 Toonflow 内部对象的构造器，
   `FB-INFRA-07` 还会静态扫描本目录源码，确保没有 `import toonflow`。
