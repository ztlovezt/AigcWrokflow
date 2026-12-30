"""P4-09：T1/T5 **双入口**与证据接线（original ↔ remake）。

== 契约来源（不新造口径）==

`config/pipelines/original.h3.local_to_api.v1.json` 写明了本任务的硬约束：

* `no_remake_run_entry.required_entrypoint` = `core.film_bridge.adapter.create_original_run`
  —— **O 链建 Run 必须走独立入口**，不得经过 `remake_create` 的 `source_path` 必填检查；
* `no_remake_run_entry.forbidden_entrypoint` = `core.remake_views.remake_create`
  —— 原创链**不得**调用它；
* `original_chain.downstream_guard` = R4 入口必须校验
  `units[*].provenance.mode == "original"` 且 `shot_set_hash` 非空
  —— 见 `platform/core/film_bridge/provenance.py`；
* `shared_tail` = O0–O3 之后进入**共享的 R4 尾部**（与 remake 链同一批节点定义，
  由 original 链的 Run 承载）；O 链产出被尾部消费的字段是
  `units` / `content_map` / `reference_bindings`。

== 本模块做什么 ==

1. **`adapter.py`**（本模块所在）：P2-05 约定的 seam 入口 ——
   `create_original_run` / `handoff` 的**别名导出**（实现体在 `handoff_t5.py`，
   **不写第二份逻辑**：D2 不双写）。
2. **O0–O3 的执行体**（`original_chain.py`）：把 ShotPackage 变成
   `units` / `content_map` / `reference_bindings`，并**带上 provenance**。
3. **original 链的编排入口**（`orchestration.py`）：`start_original` ——
   按管线定义推进 O0→O3，随后可进入共享 R4 尾部。
4. **R4 入口的 provenance 守卫**：`remake_views._body_R4` 增加
   `require_original_provenance` 校验（**仅当** Run 是 original 链时）。

== 两条路径的隔离（验收要求「不混写 source_mode」）==

| 路径 | 建 Run 入口 | source_mode | 前置语义 |
|---|---|---|---|
| **original**（T6 原创） | `adapter.create_original_run` | `original` | ShotPackage → O0–O3（**不**伪造 breakdown） |
| **remake**（T5 复刻） | `remake_views.remake_create` | `remake` | 源视频 → R0–R3 拆解 |

两条路径**各自建 Run**，**不混写** `source_mode`、**不伪造 breakdown**。
"""
from __future__ import annotations

from .handoff_t5 import (  # noqa: F401 —— 别名导出（实现体只在 handoff_t5 一处）
    HandoffKey,
    HandoffRejected,
    ORIGINAL_PIPELINE_KEY,
    assert_no_remake_entry_used,
    create_original_run,
    find_run_by_handoff_key,
    handoff,
    handoff_key,
)

__all__ = [
    "HandoffKey",
    "HandoffRejected",
    "ORIGINAL_PIPELINE_KEY",
    "assert_no_remake_entry_used",
    "create_original_run",
    "find_run_by_handoff_key",
    "handoff",
    "handoff_key",
]
