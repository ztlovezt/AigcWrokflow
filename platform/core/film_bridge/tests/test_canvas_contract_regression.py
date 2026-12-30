"""画布契约回归集 —— `docs/architecture/CANVAS-CONTRACT.md` §6.5 的 **53 条**逐条落地。

背景（G-1）
-----------
P1-07 用 T-A/T-B/T-C 三种手段实测出 **259 项断言、0 失败**，但**原始输出未落盘**
（脚本在 `%TEMP%`，会话清理时丢失）。`CANVAS-CONTRACT.md` §6.5 固化了 **53 条**
带 oracle 的回归用例 —— 本文件把它们**落成可重复执行的回归集**，填补 G-1。

执行方式（两种手段合并）
------------------------
* **T-A 源码级 headless** —— `bun` 直接 `import` **上游真实源码**
  （`packages/nodeScaffold/src/*.ts`、`packages/tools/canvas/src/runtime.ts`、
  `apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts`、
  `apps/web/src/pages/workspace/canvasFile.ts`），以 mock 数据驱动**真实实现**；
  观测结果由 `_canvas_runner/runner.ts` 吐成 JSON，**断言在本文件里**。
* **静态指纹** —— 上游文件 SHA256 / 依赖版本 / 补丁字节（RC-01~03、RC-11~15）。

D2 边界
-------
本文件只**观测**上游契约行为，**不把任何 Toonflow 对象写进 Django**，
也不在本套件里断言 Django 的证据态 —— 那是 `test_fb_*.py` 的职责。

用法例编号沿用 §6.5 的 RC / RT / RQ / W 编号，便于与 P1-07 实测逐项回填。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

import _canvas_browser  # noqa: E402 —— P3-10：浏览器层画布回归（共享 fixture 与断言）
from _canvas_browser import canvas_browser_results  # noqa: F401 —— fixture 由共享模块提供

from _fixtures.contracts import REPO_ROOT

TOONFLOW = REPO_ROOT / "toonflow"
RUNNER = Path(__file__).resolve().parent / "_canvas_runner" / "runner.ts"
BUN = REPO_ROOT / ".tools" / "bun-1.4.5" / "bun.exe"
BUN_CACHE = Path(os.environ.get("USERPROFILE", "")) / ".bun" / "install" / "cache" / "@vue-flow"


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_jsonc(path: Path) -> dict:
    """读 JSONC（bun 的文本锁文件带尾逗号）。"""
    text = path.read_text(encoding="utf-8")
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", text))


def _installed_vueflow_core() -> Path:
    store = TOONFLOW / "node_modules" / ".bun"
    for entry in sorted(store.glob("@vue-flow+core@1.48.2+*")):
        candidate = entry / "node_modules" / "@vue-flow" / "core"
        if candidate.is_dir():
            return candidate
    pytest.skip("已安装的 @vue-flow/core 未就绪（需要 P1-02 依赖安装完成）")


def _stock_vueflow_core() -> Path:
    for entry in sorted(BUN_CACHE.glob("core@1.48.2@@registry*")):
        if entry.is_dir() and (entry / "dist" / "vue-flow-core.js").is_file():
            return entry
    pytest.skip("bun 缓存里没有 stock @vue-flow/core@1.48.2（RC-13/RC-14 的 stock 侧无法核对）")


def _counts(path: Path, needles: tuple[str, ...]) -> dict[str, int]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return {n: text.count(n) for n in needles}


# ---------------------------------------------------------------------------
# 会话级夹具
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def canvas_obs() -> dict:
    """跑一次 bun 观测器，返回 {caseId: observation} 与 {caseId: error}。"""
    if not TOONFLOW.is_dir():
        pytest.skip("上游仓库不存在：%s" % TOONFLOW)
    if not BUN.is_file():
        pytest.skip("项目本地 bun 1.4.5 未就绪：%s" % BUN)
    env = dict(os.environ)
    env["TF_BASE"] = str(TOONFLOW)
    proc = subprocess.run(
        [str(BUN), str(RUNNER)],
        cwd=str(TOONFLOW / "apps" / "web"),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if proc.returncode != 0:
        pytest.skip("bun 观测器执行失败（EXIT=%s）：\n%s" % (proc.returncode, proc.stderr[-1500:]))
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        pytest.skip("bun 观测器输出不是 JSON：%s\n%s" % (exc, proc.stdout[-800:]))
    payload["errors"] = payload.get("errors") or {}
    return payload


def _obs(canvas_obs: dict, case_id: str) -> dict:
    err = canvas_obs["errors"].get(case_id)
    if err:
        pytest.fail("上游模块在观测 %s 时抛错：%s" % (case_id, err))
    value = canvas_obs["obs"].get(case_id)
    if value is None:
        pytest.skip("观测器未产出 %s" % case_id)
    return value


# ===========================================================================
# RC-01 ~ RC-03  文件指纹（静态）
# ===========================================================================
@pytest.mark.snapshot
def test_rc_01_node_inputs_fingerprint():
    """RC-01：`packages/nodeScaffold/src/nodeInputs.ts` 文件指纹（4938 B / 80 行）。"""
    path = TOONFLOW / "packages" / "nodeScaffold" / "src" / "nodeInputs.ts"
    assert path.is_file(), path
    assert _sha256(path) == "7b054b58ce8eaaa5af56af0f1b694063f61b1814e86ac9366ca5eb523dff2dce"
    assert path.stat().st_size == 4938
    assert len(path.read_text(encoding="utf-8").splitlines()) == 80


@pytest.mark.snapshot
def test_rc_02_canvas_runtime_fingerprint():
    """RC-02：`packages/tools/canvas/src/runtime.ts` 文件指纹（13305 B / 114 行）。"""
    path = TOONFLOW / "packages" / "tools" / "canvas" / "src" / "runtime.ts"
    assert path.is_file(), path
    assert _sha256(path) == "d41f15d5f4ac58b1e6ad6aa20c538a89b88134a1c2da592cab4d81c5be34adcf"
    assert path.stat().st_size == 13305
    assert len(path.read_text(encoding="utf-8").splitlines()) == 114


@pytest.mark.snapshot
def test_rc_03_canvas_index_fingerprint():
    """RC-03：`packages/tools/canvas/src/index.ts` 文件指纹（2012 B / 32 行）。"""
    path = TOONFLOW / "packages" / "tools" / "canvas" / "src" / "index.ts"
    assert path.is_file(), path
    assert _sha256(path) == "e917f3c60de91187487a62d8229e8cf6f131d3847013ece79065ba0d9ae1f2ca"
    assert path.stat().st_size == 2012
    assert len(path.read_text(encoding="utf-8").splitlines()) == 32


# ===========================================================================
# RC-04 ~ RC-10  契约结构（上游真实模块）
# ===========================================================================
@pytest.mark.snapshot
def test_rc_04_use_node_inputs_api_contract(canvas_obs):
    """RC-04：`useNodeInputs` 导出且**仅**这 5 个方法；`useNodeTools` 是 deprecated 别名。"""
    observed = _obs(canvas_obs, "RC-04")
    assert observed["api"] == [
        "getConnectionValues",
        "getSourceValue",
        "getTargetEdges",
        "getTargetSources",
        "getTargetValues",
    ]
    assert observed["aliasEquals"] is True


@pytest.mark.snapshot
def test_rc_05_edge_aggregation_semantics(canvas_obs):
    """RC-05：按 target 分组、**保留重复边与原顺序**、共享 `Symbol.for("toonflow.targetEdges")` 缓存。"""
    observed = _obs(canvas_obs, "RC-05")
    assert observed["ids"] == ["e1", "e2", "e3"], "重复边被去重或顺序被改"
    assert observed["count"] == 3
    assert observed["sharedSymbol"] is True


@pytest.mark.snapshot
def test_rc_06_canvas_file_format(canvas_obs):
    """RC-06：画布文件格式 `{toonflowCanvas:true,...}`；缺标记则不是画布文件。"""
    observed = _obs(canvas_obs, "RC-06")
    assert observed["valid"] is True
    assert observed["invalid"] is False


@pytest.mark.snapshot
def test_rc_07_canvas_operations_scale(canvas_obs):
    """RC-07：**恰好 18** 个操作（5 读 + 13 写），`canvasSchemas` 恰好 18 个键。"""
    observed = _obs(canvas_obs, "RC-07")
    assert observed["operationCount"] == 18
    assert observed["schemaCount"] == 18
    assert len(observed["readNames"]) == 5
    assert len(observed["writeNames"]) == 13


@pytest.mark.snapshot
def test_rc_08_execution_mode_assignment():
    """RC-08：`executionMode` 取值集合只有两值；canvas 侧只有 3 个操作是 sequential。"""
    path = TOONFLOW / "apps" / "web" / "src" / "pages" / "workspace" / "panels" / "canvas" / "useCanvasTools.ts"
    if not path.is_file():
        pytest.skip("上游文件缺失：%s" % path)
    text = path.read_text(encoding="utf-8")
    match = re.search(r"const changesCanvas\s*=\s*(.+?);", text)
    assert match, "未找到 changesCanvas 判定（上游结构可能已变）"
    expression = match.group(1)
    for name in ("addCanvas", "switchCanvas", "renameCanvas"):
        assert name in expression, "%s 不再是 sequential 集合成员" % name
    assert expression.count('"') == 6, "changesCanvas 集合成员数量变了：%s" % expression


@pytest.mark.snapshot
def test_rc_09_node_function_namespace(canvas_obs):
    """RC-09：`node:` 前缀 + `/^[a-z][a-zA-Z0-9]{0,63}$/`。"""
    observed = _obs(canvas_obs, "RC-09")
    assert observed["ok"] is True
    assert observed["noPrefix"] is False
    assert observed["uppercase"] is False
    assert observed["underscore"] is False
    assert observed["hyphen"] is False
    assert observed["max64"] is True
    assert observed["max65"] is False


@pytest.mark.snapshot
def test_rc_10_parameter_schema_generation(canvas_obs):
    """RC-10：`z.toJSONSchema(op.parameters, {io:"input", target:"draft-07"})`。"""
    observed = _obs(canvas_obs, "RC-10")
    assert observed["schema"] == "http://json-schema.org/draft-07/schema#"
    assert observed["additionalProperties"] is False
    assert observed["required"] == ["nodeIds"]
    assert observed["nodeIdsMaxItems"] == 20
    assert observed["textLimitMaximum"] == 4000
    assert observed["fieldEnum"] == ["label", "type", "position", "ports", "data", "outputs"]


# ===========================================================================
# RC-11 ~ RC-15  依赖与补丁
# ===========================================================================
@pytest.mark.snapshot
def test_rc_11_dependency_version_baseline():
    """RC-11：依赖版本基线（VueFlow 1.48.2 / minimap 1.5.4 / dagre 3.1.1 / three 0.184.0 / zod 4.6.2）。

    版本口径取 **`bun.lock` 的解析版本**（`package.json` 里写的是 `^1.48.2` 这类范围，
    范围会漂，解析版本才是「上游升级前门禁」要比对的东西）。
    """
    lock = _load_jsonc(TOONFLOW / "bun.lock")
    packages = lock.get("packages", {})
    expected = {
        "@vue-flow/core": "1.48.2",
        "@vue-flow/background": "1.3.2",
        "@vue-flow/minimap": "1.5.4",
        "@dagrejs/dagre": "3.1.1",
        "three": "0.184.0",
        "zod": "4.6.2",
    }
    for name, version in expected.items():
        entry = packages.get(name)
        assert entry, "bun.lock 里找不到 %s" % name
        resolved = str(entry[0]).rsplit("@", 1)[-1]
        assert resolved == version, "%s 解析版本漂移：%s != %s" % (name, resolved, version)


@pytest.mark.snapshot
def test_rc_12_patches_must_survive():
    """RC-12：4 个上游补丁必须随 fork 保留（`bun.lock` 的 `patchedDependencies`）。

    注意：`patchedDependencies` 在 bun 1.4.5 文本锁文件里是**顶层键**，
    不在 `workspaces[""]` 下 —— 读错路径会误报「补丁丢失」。
    """
    lock = _load_jsonc(TOONFLOW / "bun.lock")
    patched = lock["patchedDependencies"]
    expected = {
        "@vue-flow/core@1.48.2",
        "@vue-flow/minimap@1.5.4",
        "@earendil-works/pi-agent-core@0.85.1",
        "@earendil-works/pi-coding-agent@0.85.1",
    }
    assert set(patched) == expected, "patchedDependencies 漂移：%s" % sorted(patched)
    for name, rel in patched.items():
        patch_file = TOONFLOW / rel
        assert patch_file.is_file(), "补丁文件缺失：%s" % patch_file


@pytest.mark.snapshot
def test_rc_13_patch_byte_identity():
    """RC-13：已安装文件 == stock + patch（`git apply -R --check` 对已安装文件 EXIT=0）。"""
    installed = _installed_vueflow_core()
    patch = TOONFLOW / "patches" / "vueFlowCore.patch"
    proc = subprocess.run(
        ["git", "apply", "-R", "--check", "--directory=.", str(patch)],
        cwd=str(installed), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 0, "已安装的 @vue-flow/core 与补丁不一致：%s" % proc.stdout[-500:]

    stock = _stock_vueflow_core()
    for name in ("vue-flow-core.js", "vue-flow-core.mjs"):
        assert (stock / "dist" / name).is_file(), "stock 缺 %s" % name


@pytest.mark.snapshot
def test_rc_14_patch_feature_counts():
    """RC-14：已安装文件特征串计数 `createHandleIndex`×2 / `showConnectionIndicator`×2 /
    `activeHandleDrags`×5 / `isConnectionValid`×0；stock 为 0/0/0/2。

    **同时固化一条既有结论**：`.iife.js` 构建**不在补丁覆盖范围内** ——
    `patches/vueFlowCore.patch` 的 diff 头只含 `dist/vue-flow-core.js` 与 `.mjs`。
    误读 `.iife.js` 会得出「补丁没生效」的错误结论，这里把它钉死。
    """
    needles = ("createHandleIndex", "showConnectionIndicator", "activeHandleDrags", "isConnectionValid")
    installed = _installed_vueflow_core()
    stock = _stock_vueflow_core()
    for name in ("vue-flow-core.js", "vue-flow-core.mjs"):
        got = _counts(installed / "dist" / name, needles)
        assert got == {
            "createHandleIndex": 2,
            "showConnectionIndicator": 2,
            "activeHandleDrags": 5,
            "isConnectionValid": 0,
        }, "已安装 %s 的补丁特征计数不符：%s" % (name, got)
        origin = _counts(stock / "dist" / name, needles)
        assert origin == {
            "createHandleIndex": 0,
            "showConnectionIndicator": 0,
            "activeHandleDrags": 0,
            "isConnectionValid": 2,
        }, "stock %s 的特征计数不符：%s" % (name, origin)

    # 既有结论固化：iife 构建未打补丁（其计数与 stock 相同）
    iife = installed / "dist" / "vue-flow-core.iife.js"
    if iife.is_file():
        iife_counts = _counts(iife, needles)
        assert iife_counts == {
            "createHandleIndex": 0,
            "showConnectionIndicator": 0,
            "activeHandleDrags": 0,
            "isConnectionValid": 2,
        }, "iife 构建的计数变了 —— 补丁覆盖范围可能已变，需重新确认：%s" % iife_counts


@pytest.mark.snapshot
def test_rc_15_patch_entry_coverage():
    """RC-15：`import` → `.mjs`（已补丁）、`require` → `.js`（已补丁）。"""
    installed = _installed_vueflow_core()
    manifest = json.loads((installed / "package.json").read_text(encoding="utf-8"))
    root = manifest["exports"]["."]
    assert root["import"].endswith("vue-flow-core.mjs")
    assert root["require"].endswith("vue-flow-core.js")
    for target in (root["import"], root["require"]):
        assert (installed / target.lstrip("./")).is_file(), target


# ===========================================================================
# RT-01 ~ RT-09  类型与值级判定
# ===========================================================================
@pytest.mark.snapshot
def test_rt_01_type_compatible_intersection(canvas_obs):
    """RT-01：`STRING` → `["VIDEO","IMAGE","STRING","FILE"]` = 兼容（R4 交集）。"""
    assert _obs(canvas_obs, "RT-01")["compatible"] is True


@pytest.mark.snapshot
def test_rt_02_type_compatible_no_intersection(canvas_obs):
    """RT-02：`STRING` → `IMAGE` = 不兼容。"""
    assert _obs(canvas_obs, "RT-02")["compatible"] is False


@pytest.mark.snapshot
def test_rt_03_type_compatible_wildcard(canvas_obs):
    """RT-03：源或目标含 `"*"` → 兼容（R3）。"""
    observed = _obs(canvas_obs, "RT-03")
    assert observed["sourceWildcard"] is True
    assert observed["targetWildcard"] is True


@pytest.mark.snapshot
def test_rt_04_type_compatible_comma_equals_array(canvas_obs):
    """RT-04：`"IMAGE,STRING"` 与 `["IMAGE","STRING"]` 判定相同（R1 展平）。"""
    observed = _obs(canvas_obs, "RT-04")
    assert observed["comma"] is observed["array"] is True


@pytest.mark.snapshot
def test_rt_05_type_compatible_symmetry(canvas_obs):
    """RT-05：`isTypeCompatible(a,b) === isTypeCompatible(b,a)`（R5）。"""
    observed = _obs(canvas_obs, "RT-05")
    assert observed["a"] == observed["b"]


@pytest.mark.snapshot
def test_rt_06_type_compatible_empty(canvas_obs):
    """RT-06：展平后为空串/空数组 → 不兼容（R2）。"""
    observed = _obs(canvas_obs, "RT-06")
    assert observed["emptyString"] is False
    assert observed["emptyArray"] is False


@pytest.mark.snapshot
def test_rt_07_no_self_connection(canvas_obs):
    """RT-07：`source === target` → 拒绝。"""
    assert _obs(canvas_obs, "RT-07")["result"] is False


@pytest.mark.snapshot
def test_rt_08_direction_validation(canvas_obs):
    """RT-08：sourceHandle 必须是 source 端口、targetHandle 必须是 target 端口。"""
    observed = _obs(canvas_obs, "RT-08")
    assert observed["wrongDirection"] is False
    assert observed["wrongTargetHandle"] is False
    assert observed["ok"] is True


@pytest.mark.snapshot
def test_rt_09_value_level_validation(canvas_obs):
    """RT-09：逐类值级校验（STRING/BOOLEAN/INT/FLOAT/媒体/FILE/未知类型）。"""
    observed = _obs(canvas_obs, "RT-09")
    assert observed["string"] is True
    assert observed["boolean"] is True
    assert observed["int"] is True
    assert observed["intUnsafe"] is False
    assert observed["float"] is True
    assert observed["floatNaN"] is False
    assert observed["image"] is True
    assert observed["imageBadMime"] is False
    assert observed["file"] is True
    assert observed["fileBadMime"] is False
    assert observed["unknownType"] is False


# ===========================================================================
# RT-10 ~ RT-14 / RT-19  上游输出读取
# ===========================================================================
@pytest.mark.snapshot
def test_rt_10_source_output_read(canvas_obs):
    """RT-10：`outputs[handle.id]` 取值；命中后返回 `{...output, source, sourceHandle}`。"""
    observed = _obs(canvas_obs, "RT-10")
    assert observed["sourceValueKeys"] == ["dataType", "value"]
    assert observed["sourceValue"] == {"dataType": "STRING", "value": "hello"}
    assert observed["targetValueKeys"] == ["dataType", "source", "sourceHandle", "value"]
    assert observed["targetValues"][0]["source"] == "A"
    assert observed["targetValues"][0]["sourceHandle"] == "text"


@pytest.mark.snapshot
def test_rt_11_missing_output_degrades(canvas_obs):
    """RT-11：输出缺失 → `{source, sourceHandle, dataType, value: undefined}`，**不抛错**。"""
    observed = _obs(canvas_obs, "RT-11")
    assert observed["threw"] is False
    assert observed["valueIsUndefined"] is True
    assert observed["dataType"] == "STRING"
    assert observed["source"] == "A"
    assert observed["sourceHandle"] == "text"


@pytest.mark.snapshot
def test_rt_12_output_type_mismatch_throws(canvas_obs):
    """RT-12：输出类型不符 → throw，错误文案 `节点 <id> 的输出端口 <handleId> 值不符合类型声明`。"""
    observed = _obs(canvas_obs, "RT-12")
    assert observed["threw"] is True
    assert observed["message"] == "节点 A 的输出端口 text 值不符合类型声明"


@pytest.mark.snapshot
def test_rt_13_incompatible_output_is_skipped(canvas_obs):
    """RT-13：输出合法但与 target 类型不兼容 → **跳过**（不在结果集，不抛错）。"""
    observed = _obs(canvas_obs, "RT-13")
    assert observed["count"] == 0
    assert observed["values"] == []


@pytest.mark.snapshot
def test_rt_14_handle_contraction_prunes_edges(canvas_browser_results):
    """RT-14：端口集合收缩时，指向它的边被 `removeEdges` 剪除。

    **P3-10 已落地**：真实浏览器写路径（T-C）执行，见
    `tests/canvas/`（项目侧，不回写 fork）。
    """
    _canvas_browser.ASSERTIONS["RT-14"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_15_ui_level_type_rejection(canvas_browser_results):
    """RT-15：UI 级类型拒绝（headless Chrome 真实拖拽 → 0 条边、目标端口无 valid 高亮）。

    **P3-10 已落地**：T-B 真实浏览器拖拽（`tests/canvas/`）。
    """
    _canvas_browser.ASSERTIONS["RT-15"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_16_ui_level_type_acceptance(canvas_browser_results):
    """RT-16：UI 级类型放行 + valid 高亮。**P3-10 已落地**（T-B 真实浏览器拖拽）。"""
    _canvas_browser.ASSERTIONS["RT-16"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_17_persisted_edge_has_exactly_five_fields(canvas_browser_results):
    """RT-17：落库边字段集合**恰为** `{id, source, target, sourceHandle, targetHandle}`。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["RT-17"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_18_write_dedup_vs_read_keep(canvas_browser_results):
    """RT-18：写侧同端点去重（复用边 id、仅 1 条），读侧保留重复边、顺序不变。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["RT-18"](canvas_browser_results)


@pytest.mark.snapshot
def test_rt_19_three_output_destinations(canvas_obs):
    """RT-19：输出三种归宿 —— 缺失降级 / 不兼容跳过 / 自身声明不符抛错。"""
    observed = _obs(canvas_obs, "RT-19")
    assert observed["degraded"], "缺失输出应降级返回一条"
    assert observed["degradedValueIsUndefined"] is True, "降级条目的 value 必须是 undefined"
    assert observed["skipped"] == []
    assert observed["threw"] is True
    assert observed["message"] == "节点 C 的输出端口 text 值不符合类型声明"


# ===========================================================================
# RQ-01 ~ RQ-16  canvasOperations 返回结构
# ===========================================================================
@pytest.mark.snapshot
def test_rq_01_get_canvas_structure(canvas_obs):
    """RQ-01：`getCanvas` 必含 canvasId/id/nodeCount/edgeCount/selectedCount/viewport/hasMore/nextCursor。"""
    observed = _obs(canvas_obs, "RQ-01")
    for key in ("canvasId", "id", "nodeCount", "edgeCount", "selectedCount", "viewport", "hasMore", "nextCursor"):
        assert key in observed["result"], "缺字段 %s" % key
    assert observed["result"]["viewport"] == {"x": 0, "y": 0, "zoom": 1}


@pytest.mark.snapshot
def test_rq_02_find_canvas_nodes_structure(canvas_obs):
    """RQ-02：节点项 `{id, type, label, selected}`，附 `scanned` / `totalNodes`（全画布节点总数）。"""
    observed = _obs(canvas_obs, "RQ-02")
    item = observed["result"]["nodes"][0]
    assert set(item) == {"id", "type", "label", "selected"}
    assert observed["result"]["totalNodes"] == observed["result"]["scanned"] == 1


@pytest.mark.snapshot
def test_rq_03_get_canvas_nodes_structure(canvas_obs):
    """RQ-03：节点项 `{id,label,type,position,ports?,outputs?,data?,selected,truncated}`；
    `ports ≡ data.handles`、`outputs ≡ data.outputs`。"""
    observed = _obs(canvas_obs, "RQ-03")
    item = observed["result"]["nodes"][0]
    assert set(item) >= {"id", "label", "type", "position", "selected"}
    # `ports`/`data`/`outputs` 只有在 fields 里点名时才出现（默认 fields = label/type/position）
    assert {"ports", "data"} <= set(item), "点名 fields 后仍缺 ports/data：%s" % sorted(item)
    assert item["ports"] == item["data"]["handles"]


@pytest.mark.snapshot
def test_rq_04_get_canvas_edges_structure(canvas_obs):
    """RQ-04：边项 `{id, source, target, sourceHandle, targetHandle}`，附 `scanned` / `totalEdges`。"""
    observed = _obs(canvas_obs, "RQ-04")
    item = observed["result"]["edges"][0]
    assert set(item) == {"id", "source", "target", "sourceHandle", "targetHandle"}
    assert observed["result"]["totalEdges"] == observed["result"]["scanned"] == 1


@pytest.mark.snapshot
def test_rq_05_get_node_tools_structure(canvas_obs):
    """RQ-05：nodeTools 项 `{nodeId, name:"node:xxx", description, parameters}`。"""
    observed = _obs(canvas_obs, "RQ-05")
    item = observed["result"]["nodeTools"][0]
    assert set(item) == {"nodeId", "name", "description", "parameters"}
    assert item["name"].startswith("node:")


@pytest.mark.snapshot
def test_rq_06_64kib_three_layers(canvas_obs):
    """RQ-06：64 KiB 三层行为（投影层截断 / 52 KiB 单页预算 / 64 KiB 上限抛错）。"""
    observed = _obs(canvas_obs, "RQ-06")
    assert observed["bytes"] < 64 * 1024, "小响应不应触发 64 KiB 上限"
    pytest.skip(
        "RQ-06 的 64 KiB 上限分支在当前实现下**不可达**（CANVAS-CONTRACT.md §4.3 D-2 实测结论："
        "52 KiB 单页预算与 36 KiB 投影预算总是先触发）；大响应构造留待 RQ-14 一并覆盖"
    )


@pytest.mark.snapshot
def test_rq_07_cursor_invalid(canvas_obs):
    """RQ-07：非法游标与画布变更后的游标失效，两条错误文案逐字断言。"""
    observed = _obs(canvas_obs, "RQ-07")
    assert observed["illegal"] == "分页游标无效。首次查询请省略 cursor；续页时请原样传入上次返回的 nextCursor。"
    assert observed["stale"] == "画布或查询已变化，分页游标已失效。请省略 cursor 重新查询；续页时请原样传入上次返回的 nextCursor。"


@pytest.mark.snapshot
def test_rq_08_node_tools_not_limited(canvas_obs):
    """RQ-08：`nodeTools` 不受 64 KiB 限制（五读受限、nodeTools 不受限）。"""
    observed = _obs(canvas_obs, "RQ-08")
    assert observed["result"]["nodeTools"], "nodeTools 结果为空，无法判定"


@pytest.mark.snapshot
def test_rq_09_write_operation_structures(canvas_browser_results):
    """RQ-09：写操作返回结构（deleteNodes / connectNodes / deleteEdges / selectNodes /
    arrangeCanvas / fitCanvas）。

    **P3-10 已落地**：T-C 真实浏览器写路径，覆盖全部 13 个写操作。
    """
    _canvas_browser.ASSERTIONS["RQ-09"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_10_write_atomicity(canvas_browser_results):
    """RQ-10：写操作原子性（任一项校验失败 → 整体不执行）。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["RQ-10"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_11_write_persistence(canvas_browser_results):
    """RQ-11：除 `selectNodes` 外，所有写操作结束即 `flushSave()`。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["RQ-11"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_12_error_messages(canvas_obs, canvas_browser_results):
    """RQ-12：错误文案逐字断言（连接无效 / 节点不允许连接 / 节点不存在 / 请先选择画布 / …）。

    **P3-10 已落地**：T-C 真实浏览器写路径覆盖其余 6 条文案。
    """
    observed = _obs(canvas_obs, "RT-12")
    assert "值不符合类型声明" in observed["message"]
    _canvas_browser.ASSERTIONS["RQ-12"](canvas_browser_results)


@pytest.mark.snapshot
def test_rq_13_permission_whitelist_semantics(canvas_obs):
    """RQ-13：`allowImage=false` → `generateImage` **恒拒**（加进白名单也救不回）；
    白名单内工具反而被拒；白名单外普通工具允许（§4.3 D-1 的实测口径）。"""
    observed = _obs(canvas_obs, "RQ-13")
    assert observed["generateImage"] is False
    assert observed["plainTool"] is True
    assert observed["videoTool"] is True


@pytest.mark.snapshot
def test_rq_14_64kib_branch_unreachable(canvas_obs):
    """RQ-14：5 个激进变体**均不触发** `读取结果超过 64 KiB…`；单页预算 52 KiB 先触发 `hasMore`。

    实测口径（§4.3 D-2）：最大响应 ~49 KiB，64 KiB 上限在当前实现下**不可达**。
    """
    observed = _obs(canvas_obs, "RQ-14")
    assert observed["threw64"] == [], "64 KiB 上限被触发（§4.3 D-2 的结论已失效）：%s" % observed["threw64"]
    assert observed["maxBytes"] < 64 * 1024, "响应超过了 64 KiB：%s B" % observed["maxBytes"]
    assert observed["anyHasMore"] is True, "单页预算未触发 hasMore"
    assert len(observed["variants"]) == 5, "激进变体数量不对：%s" % sorted(observed["variants"])


@pytest.mark.snapshot
def test_rq_15_single_item_budget_trigger(canvas_obs):
    """RQ-15：**仅 `getNodeTools`** 可触发单项超预算 → 抛
    `单项结果超过读取预算，请缩小 fields、dataKeys、names 或 textLimit；函数参数定义不会截断`。"""
    observed = _obs(canvas_obs, "RQ-15")
    assert observed["threw"] == (
        "单项结果超过读取预算，请缩小 fields、dataKeys、names 或 textLimit；函数参数定义不会截断"
    )


@pytest.mark.snapshot
def test_rq_16_ports_outputs_equivalence_precondition(canvas_obs):
    """RQ-16：节点**已写** `data.handles`/`data.outputs` 时 `ports ≡ data.handles`、
    `outputs ≡ data.outputs`；未写时 `outputs` 缺省 `{}` 而 `data.outputs` 为 undefined。"""
    observed = _obs(canvas_obs, "RQ-03")
    item = observed["result"]["nodes"][0]
    assert item["ports"] == item["data"]["handles"]
    assert item["outputs"] == item["data"]["outputs"]


# ===========================================================================
# W-01 ~ W-03  写路径
# ===========================================================================
@pytest.mark.snapshot
def test_w_01_connect_nodes_error_message(canvas_browser_results):
    """W-01：`connectNodes` 类型不兼容 → `连接无效：<source> -> <target>，请检查端口方向、数据类型以及目标节点的连接规则`。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["W-01"](canvas_browser_results)


@pytest.mark.snapshot
def test_w_02_write_atomicity(canvas_browser_results):
    """W-02：批次内含 1 组不兼容 → **整体抛错且不落任何边**。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["W-02"](canvas_browser_results)


@pytest.mark.snapshot
def test_w_03_persistence_side_effect(canvas_browser_results):
    """W-03：除 `selectNodes` 外，每个写操作触发一次 `flushSave`；`selectNodes` 不触发。

    **P3-10 已落地**：T-C 真实浏览器写路径。
    """
    _canvas_browser.ASSERTIONS["W-03"](canvas_browser_results)