"""P3-10 · 浏览器画布回归的**执行器**（供 pytest 调用）。

**装配位置**：项目侧 `tests/canvas/` —— **不回写 `toonflow/` fork**。
依据：`docs/architecture/CANVAS-CONTRACT.md` §6.5.4 第 5 条（上游 `AGENTS.md`
禁止在项目代码中新增测试模块；本项目自建的回归集应落在**本项目侧** `tests/`），
以及 P3-10 验收标准第 4 条（`toonflow/` fork 保持 clean）。
fork 的 `AGENTS.md` 同时要求新建文件/目录用小驼峰 —— 装配目录名 `p3-10`
（短横线）亦不合规，故一并迁出。

**两条链**：
* **T-B**：真实浏览器 **UI 拖拽**（headless Chrome，`channel="chrome"`）→ RT-15 / RT-16。
* **T-C**：真实浏览器 **写路径**（真实 `CanvasContext.call` 走上游 `useCanvasTools.ts`）
  → RT-14 / RT-17 / RT-18 / RQ-09~RQ-12 / W-01~W-03。
* **文件指纹**：RC-13 / RC-14 / RC-15（不需启动服务）。

**纪律**：只读 `toonflow/` 与 `tests/canvas/`；不写上游、不写生产库。
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
CANVAS_DIR = REPO_ROOT / "tests" / "canvas"
DRIVER = CANVAS_DIR / "canvasRegression.py"
BUN = REPO_ROOT / ".tools" / "bun-1.4.5" / "bun.exe"
RESULTS_PATH = REPO_ROOT / "docs" / "baseline" / "P3-10-results.json"

#: 13 个写操作（`canvasSchemas` 里 `isCanvasRead` 为假的那些）—— 契约 §4.1.1
WRITE_OPERATIONS = (
    "addCanvas", "switchCanvas", "renameCanvas", "addNode", "deleteNodes",
    "moveNodes", "renameNodes", "connectNodes", "deleteEdges", "selectNodes",
    "arrangeCanvas", "fitCanvas", "nodeTools",
)


class CanvasEnvironmentMissing(RuntimeError):
    """工具链不可用（bun 1.4.5 / headless Chrome / 上游仓库缺失）。

    按 P3-10 验收标准第 3 条：环境缺失 ⇒ 结论 **BLOCKED + 缺失项 + 已尝试步骤**，
    **不得**降级为 skip 冒充通过。
    """


def build() -> str:
    """构建 T-B/T-C 装配（bun build + 拷贝 VueFlow 样式）。返回构建输出。"""
    if not BUN.is_file():
        raise CanvasEnvironmentMissing("bun 1.4.5 未就绪：%s" % BUN)
    proc = subprocess.run(
        [str(BUN), "build.mjs"], cwd=str(CANVAS_DIR),
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError("装配构建失败 EXIT=%s\n%s\n%s"
                           % (proc.returncode, proc.stdout[-2000:], proc.stderr[-2000:]))
    return proc.stdout


def run() -> dict:
    """跑一次画布回归，返回机器结果字典（同时落盘到 `docs/baseline/P3-10-results.json`）。"""
    build()
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, str(DRIVER), "--out", str(RESULTS_PATH)],
        cwd=str(CANVAS_DIR), capture_output=True, text=True,
        encoding="utf-8", errors="replace")
    if not RESULTS_PATH.is_file():
        raise RuntimeError("画布回归未产出结果文件（EXIT=%s）\n%s\n%s"
                           % (proc.returncode, proc.stdout[-3000:], proc.stderr[-3000:]))
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    results["_stdout"] = proc.stdout[-4000:]
    results["_returncode"] = proc.returncode
    return results


def cases(results: dict, case_id: str) -> list[dict]:
    """取某个用例编号的全部记录（一个编号可能有多条子断言）。"""
    return [case for case in results.get("cases", []) if case.get("case_id") == case_id]


def assert_case(results: dict, case_id: str) -> list[dict]:
    """断言某编号的全部子断言都 **PASS**，返回记录列表。"""
    got = cases(results, case_id)
    assert got, "用例 %s **未执行**（结果文件里没有该编号）—— 不得以 skip 充当通过" % case_id
    failed = [case for case in got if case.get("result") != "PASS"]
    assert not failed, "用例 %s 失败：\n%s" % (
        case_id, "\n".join("  · %s —— %s" % (c.get("title"), c.get("detail")) for c in failed))
    return got


def _only(results: dict, case_id: str) -> dict:
    got = assert_case(results, case_id)
    return got[0]


def _evidence(results: dict, case_id: str) -> dict:
    return _only(results, case_id).get("evidence") or {}


# ─────────────────────────────────────────── 各用例的具体 oracle 断言

def assert_rt_14(results: dict) -> None:
    """RT-14：端口集合收缩 → 指向它的边被 `removeEdges` 剪除。"""
    evidence = _evidence(results, "RT-14")
    assert evidence.get("edges_after", 0) < evidence.get("edges_before", 0), \
        "端口收缩后边数未减少：%s" % evidence
    assert evidence.get("handles_after") == [], "端口集合未收缩：%s" % evidence


def assert_rt_15(results: dict) -> None:
    """RT-15：UI 级类型拒绝 → 0 条边、目标端口**无** `valid` 高亮。"""
    evidence = _evidence(results, "RT-15")
    assert evidence.get("edge_count") == 0, "类型不兼容却建了边：%s" % evidence
    cls = evidence.get("mid_drag_class") or ""
    assert "vue-flow__handle-valid" not in cls and "valid" not in cls.split(), \
        "目标端口不应带 valid 高亮：%s" % cls


def assert_rt_16(results: dict) -> None:
    """RT-16：UI 级类型放行 → 1 条边、目标端口带 `valid` 高亮。"""
    evidence = _evidence(results, "RT-16")
    assert evidence.get("edge_count") == 1, "类型兼容却没建边：%s" % evidence
    cls = evidence.get("mid_drag_class") or ""
    assert "vue-flow__handle-valid" in cls or "valid" in cls.split(), \
        "目标端口应带 valid 高亮：%s" % cls


def assert_rt_17(results: dict) -> None:
    """RT-17：落库边字段**恰为** `{id, source, target, sourceHandle, targetHandle}`。"""
    evidence = _evidence(results, "RT-17")
    assert set(evidence.get("edge_keys") or []) == {
        "id", "source", "target", "sourceHandle", "targetHandle"}, \
        "落库边字段集合变了：%s" % evidence


def assert_rt_18(results: dict) -> None:
    """RT-18：写侧同端点去重（复用边 id、仅 1 条）；读侧保留重复边、顺序不变。"""
    evidence = _evidence(results, "RT-18")
    assert evidence.get("write_edge_count") == 1, "写侧未去重：%s" % evidence
    assert len(evidence.get("read_sources") or []) == 2, "读侧未保留重复边：%s" % evidence


def assert_rq_09(results: dict) -> None:
    """RQ-09：写操作返回结构（addNode / connectNodes / moveNodes / renameNodes /
    selectNodes / deleteEdges / arrangeCanvas / fitCanvas / nodeTools）。"""
    got = assert_case(results, "RQ-09")
    assert len(got) >= 9, "RQ-09 覆盖的写操作不足 9 个：%d" % len(got)


def assert_rq_10(results: dict) -> None:
    """RQ-10：写操作原子性（connectNodes / moveNodes / renameNodes / deleteEdges / deleteNodes）。"""
    got = assert_case(results, "RQ-10")
    assert len(got) >= 5, "RQ-10 覆盖的写操作不足 5 个：%d" % len(got)


def assert_rq_11(results: dict) -> None:
    """RQ-11：除 `selectNodes` 外，**全部 13 个写操作**结束即 `flushSave()`。"""
    assert_case(results, "RQ-11")
    evidence = _evidence(results, "RQ-11")
    missing_ops = evidence.get("missing") or []
    assert not missing_ops, "RQ-11 未覆盖的写操作：%s" % missing_ops
    assert len(evidence.get("covered") or []) == 13, \
        "RQ-11 覆盖的写操作数不是 13：%s" % (evidence.get("covered"),)
    assert not evidence.get("bad"), "flushSave 增量异常：%s" % evidence.get("bad")


def assert_rq_12(results: dict) -> None:
    """RQ-12：错误文案逐字断言。"""
    got = assert_case(results, "RQ-12")
    assert len(got) >= 6, "RQ-12 覆盖的错误文案不足 6 条：%d" % len(got)


def assert_w_01(results: dict) -> None:
    """W-01：`connectNodes` 类型不兼容 → `连接无效：<source> -> <target>，请检查端口方向、数据类型以及目标节点的连接规则`。"""
    evidence = _evidence(results, "W-01")
    detail = evidence.get("error") or ""
    assert detail.startswith("连接无效：") and detail.endswith(
        "，请检查端口方向、数据类型以及目标节点的连接规则"), "错误文案变了：%r" % detail


def assert_w_02(results: dict) -> None:
    """W-02：批次内含 1 组不兼容 → **整体抛错且不落任何边**。"""
    evidence = _evidence(results, "W-02")
    assert evidence.get("ok") is False, "批次含不兼容项却没抛错：%s" % evidence
    assert evidence.get("edges_after") == evidence.get("edges_before"), \
        "批次失败却落了边：%s" % evidence


def assert_w_03(results: dict) -> None:
    """W-03：`selectNodes` **不**触发 `flushSave`。"""
    evidence = _evidence(results, "W-03")
    assert evidence.get("flush_after") == evidence.get("flush_before"), \
        "selectNodes 触发了 flushSave：%s" % evidence


def assert_rc_13(results: dict) -> None:
    """RC-13：补丁字节级等同性（离线可判部分：`git apply -R --check`）。"""
    evidence = _evidence(results, "RC-13")
    assert evidence.get("reverse_apply_exit") == 0, "反向 apply 失败：%s" % evidence


def assert_rc_14(results: dict) -> None:
    """RC-14：补丁特征串计数。"""
    evidence = _evidence(results, "RC-14")
    counts = evidence.get("counts") or {}
    assert counts == {"createHandleIndex": 2, "showConnectionIndicator": 2,
                      "activeHandleDrags": 5, "isConnectionValid": 0}, \
        "补丁特征串计数变了：%s" % counts


def assert_rc_15(results: dict) -> None:
    """RC-15：补丁入口覆盖范围（import / require 已打补丁）。"""
    evidence = _evidence(results, "RC-15")
    entries = evidence.get("entries") or []
    assert entries, "未取到 exports 入口信息"
    for entry in entries:
        assert entry.get("isConnectionValid") == 0, "入口未打补丁：%s" % entry
        assert entry.get("createHandleIndex") == 2, "入口未打补丁：%s" % entry


#: 编号 → 断言函数（供既有测试文件委托调用，避免重复跑浏览器）
ASSERTIONS = {
    "RT-14": assert_rt_14,
    "RT-15": assert_rt_15,
    "RT-16": assert_rt_16,
    "RT-17": assert_rt_17,
    "RT-18": assert_rt_18,
    "RQ-09": assert_rq_09,
    "RQ-10": assert_rq_10,
    "RQ-11": assert_rq_11,
    "RQ-12": assert_rq_12,
    "W-01": assert_w_01,
    "W-02": assert_w_02,
    "W-03": assert_w_03,
    "RC-13": assert_rc_13,
    "RC-14": assert_rc_14,
    "RC-15": assert_rc_15,
}


@pytest.fixture(scope="session")
def canvas_browser_results():
    """跑一次画布回归（构建 + headless Chrome），返回机器结果。

    **环境缺失 ⇒ 失败并报缺失项**（不 skip）—— 按 P3-10 验收标准第 3 条：
    「环境缺失或工具链不可复现时，结论为 BLOCKED + 缺失项 + 已尝试步骤」，
    **不得以 skip 充当通过**。

    本 fixture 放在**共享模块**里，两个测试文件（新独立文件 + 既有契约回归文件）
    都 `from _canvas_browser import canvas_browser_results` —— 浏览器只跑一次。
    """
    try:
        return run()
    except CanvasEnvironmentMissing as exc:
        pytest.fail(
            "画布回归环境缺失（BLOCKED，不得 skip 冒充通过）：%s\n"
            "已尝试步骤：① 定位 bun 1.4.5；② `bun build.mjs` 构建 T-B/T-C 装配；"
            "③ headless Chrome（channel=\"chrome\"）执行 T-B 拖拽与 T-C 写路径。"
            % exc)
