"""P3-10 · 画布回归（浏览器层）—— **15 条**，一条命令跑通。

```
cd platform && python -m pytest core/film_bridge/tests/test_canvas_browser_regression.py -v
```

**15 条的构成**（编号取自 `docs/architecture/CANVAS-CONTRACT.md` §6.5，不得自生编号）：

| 层 | 编号 | 断言锚点 |
|---|---|---|
| T-B（真实浏览器 UI 拖拽） | RT-15 / RT-16 | 类型拒绝 / 放行 + `valid` 高亮 |
| T-C（真实浏览器写路径） | RT-14 / RT-17 / RT-18 | 端口收缩剪边 / 落库边 5 字段 / 写侧去重 vs 读侧保留 |
| T-C | RQ-09 ~ RQ-12 | 返回结构 / 原子性 / 落盘 / 错误文案 |
| T-C | W-01 ~ W-03 | 错误文案 / 原子性 / 落盘副作用 |
| 文件指纹 | RC-13 / RC-14 / RC-15 | 补丁字节级 / 特征串 / 入口覆盖 |

**纪律**：环境缺失 ⇒ **失败并报缺失项**（不 skip —— 按 P3-10 验收标准第 3 条，
「不得以 skip 冒充通过」）；只读 `toonflow/` 与 `tests/canvas/`，不写上游、不写生产库。
"""
from __future__ import annotations

import pytest

from _canvas_browser import ASSERTIONS, canvas_browser_results  # noqa: F401 —— fixture 由共享模块提供


@pytest.mark.snapshot
def test_rc_13_patch_byte_equivalence(canvas_browser_results):
    """RC-13：补丁字节级等同性（离线可判部分）。"""
    ASSERTIONS["RC-13"](canvas_browser_results)


@pytest.mark.snapshot
def test_rc_14_patch_fingerprint_counts(canvas_browser_results):
    """RC-14：补丁特征串计数（createHandleIndex ×2 / showConnectionIndicator ×2 /
    activeHandleDrags ×5 / isConnectionValid ×0）。"""
    ASSERTIONS["RC-14"](canvas_browser_results)


@pytest.mark.snapshot
def test_rc_15_patch_entry_coverage(canvas_browser_results):
    """RC-15：补丁入口覆盖范围（import / require 已打补丁；iife 为 CDN 入口，本项目不加载）。"""
    ASSERTIONS["RC-15"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_14_handle_contraction_prunes_edges(canvas_browser_results):
    """RT-14：端口集合收缩 → 指向它的边被 `removeEdges` 剪除。"""
    ASSERTIONS["RT-14"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_15_ui_level_type_rejection(canvas_browser_results):
    """RT-15：UI 级类型拒绝（真实拖拽 `STRING` → `IMAGE`：0 条边、目标端口无 `valid`）。"""
    ASSERTIONS["RT-15"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_16_ui_level_type_acceptance(canvas_browser_results):
    """RT-16：UI 级类型放行 + `valid` 高亮（`STRING` → `STRING,IMAGE`：1 条边）。"""
    ASSERTIONS["RT-16"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_17_persisted_edge_has_exactly_five_fields(canvas_browser_results):
    """RT-17：落库边字段集合**恰为** `{id, source, target, sourceHandle, targetHandle}`。"""
    ASSERTIONS["RT-17"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_18_write_dedup_vs_read_keep(canvas_browser_results):
    """RT-18：写侧同端点去重（复用边 id、仅 1 条），读侧保留重复边、顺序不变。"""
    ASSERTIONS["RT-18"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_09_write_operation_structures(canvas_browser_results):
    """RQ-09：写操作返回结构（addNode / connectNodes / moveNodes / renameNodes /
    selectNodes / deleteEdges / arrangeCanvas / fitCanvas / nodeTools）。"""
    ASSERTIONS["RQ-09"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_10_write_atomicity(canvas_browser_results):
    """RQ-10：写操作原子性（connectNodes / moveNodes / renameNodes / deleteEdges /
    deleteNodes 任一项校验失败 → 整体不执行）。"""
    ASSERTIONS["RQ-10"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_11_write_persistence(canvas_browser_results):
    """RQ-11：除 `selectNodes` 外，所有写操作结束即 `flushSave()`。"""
    ASSERTIONS["RQ-11"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_12_error_messages(canvas_browser_results):
    """RQ-12：错误文案逐字断言（连接无效 / 节点不允许连接 / 节点不存在 /
    请先选择画布 / Agent 已禁止调用节点函数 / 目标画布已切换）。"""
    ASSERTIONS["RQ-12"](canvas_browser_results)


@pytest.mark.snapshot
def test_w_01_connect_nodes_error_message(canvas_browser_results):
    """W-01：`connectNodes` 类型不兼容 → `连接无效：<source> -> <target>，请检查端口方向、数据类型以及目标节点的连接规则`。"""
    ASSERTIONS["W-01"](canvas_browser_results)


@pytest.mark.snapshot
def test_w_02_write_atomicity(canvas_browser_results):
    """W-02：批次内含 1 组不兼容 → **整体抛错且不落任何边**。"""
    ASSERTIONS["W-02"](canvas_browser_results)


@pytest.mark.snapshot
def test_w_03_persistence_side_effect(canvas_browser_results):
    """W-03：除 `selectNodes` 外，每个写操作触发一次 `flushSave`；`selectNodes` 不触发。"""
    ASSERTIONS["W-03"](canvas_browser_results)
