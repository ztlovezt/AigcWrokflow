"""再生产轨道（R 链）端点 · P1。

**契约（Lead 已定，agent 按此实现）**：

| 端点 | 行为 |
|---|---|
| `POST /api/runs/remake/create` | 建 R 链 Run：按 `pipeline_key` 加载定义 → 建节点 → 返回 Run 序列化数据 |
| `GET /api/runs/{id}/remake/status` | R 链节点状态 + Attempt 执行态 + 当前 plan 摘要 |
| `POST /api/runs/{id}/remake/nodes/{key}/start` | 启动一个节点（过守卫链 → enqueue → 幂等） |
| `GET /api/runs/{id}/remake/plan` | 当前 ExecutionPlan（含 plan_sha256、reference_bindings、unresolved） |
| `POST /api/runs/{id}/remake/plan/freeze` | 冻结 ExecutionPlan：校验资产就绪（无 asset_id 拒绝）+ 校验未决项为空 |
| `GET /api/runs/{id}/remake/assets` | 该 Run 的资产清单 |
| `POST /api/runs/{id}/remake/assets` | 登记资产（来源 A/B 优先；C 外部生图默认拒绝） |

**硬约束**：
- 旧采集入口（T1–T4）**零改动**、零回归——本模块**不调用**
  `orchestrator.create_run`，R 链走 `pipeline_key` + `definition_snapshot` 的新路径；
- 前端不做本地判定：所有阻断由后端返回原因码；
- 无 `asset_id` 的方案**不得冻结**（v3 §7.2 铁律 5）。

**节点体（R0–R8）**：
```
R0 准备 → R1 拆解(N1) → R2 求解(N2) → R3 资产就绪 → R4 定稿(N3)
        → R5 样片(P2) → R6 质检(N4/L0) → R7 成本(N5) → R8 成片(N6)
```
R0–R4 是 P1（非付费）范围；R5–R8 是 P2/P4 范围，启动即 BLOCKED 并给出原因码。

**配方包调用**：`_tools/remake/` 下的求解器 / 内容抽象 / 工作流构建器是 P0 已验收的
资产，**本模块不改它们**，只按「配方包」的方式调用（JSON 进、JSON 出）。
平台 venv 没有 PyYAML，故这些调用统一走 **rea-video 独立 venv** 的子进程桥
（`_tools` 就是它的配方包，`rea_venv` 也是平台已登记的服务）。桥不可用 → 节点
BLOCKED 并给出原因码（fail-closed，绝不静默降级）。
"""
from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import asset_registry, pipeline_definition, remake_runner, statemachine
# R6（质检与许可硬阻断预检）在 `remake_status` 里被**惰性引用**：
# `remake_r6` 可能尚未交付或正在交付，本模块不顶层 import 它——
# 缺失时由调用点给出明确原因码，而不是让整个 R 链 ImportError。
from .models import Artifact, Asset, Decision, ExecutionAttempt, NodeTask, Run

#: R 链默认流水线（v3 §7.1 六阶段）
R_CHAIN_KEY = "remake.h3.local_to_api.v1"

#: 视觉锚点槽位 → 资产类型。**只有视觉锚点需要定妆图**：
#: 服装 / 光线 / 妆容等可变特征由提示词承担（v3 §8.3「不可变 / 可变两栏」）。
VISUAL_SLOTS = (("subject", Asset.AssetType.CHARACTER),
                ("setting", Asset.AssetType.SCENE),
                ("props", Asset.AssetType.PROP))

#: 配方包目录（相对工作区根）
TOOLS_REL = Path("_tools") / "remake"

#: 配方包版本（写进 plan 的 recipe_version）
RECIPE_VERSION = "p0-remake-tools/2026-11-21"

#: P1 范围之外的节点（P2 样片 / P4 付费）
#: R6 质检已由 P2 落地（`core.remake_r6` → `core.e4_scorer`），故不在此列。
#:
#: **P2 变更（2026-11-22）**：R5「本地样片」已实现（`core/comfyui_runner.py`
#: 负责提交/轮询/回收/对账，`core/sample_qa.py` 负责六类质检），故 R5 移出本表。
OUT_OF_SCOPE = {
    "R7": "P4 阶段实现（成本批准与预算预留）",
    "R8": "P4 阶段实现（2K 付费调用与拼回）",
}


# ------------------------------------------------------------------ 错误
class NodeBlocked(Exception):
    """节点被阻断（fail-closed）：带原因码，前端只呈现不判定。"""

    def __init__(self, code: str, detail: str = "", extra: dict | None = None):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail
        self.extra = extra or {}


class ToolError(NodeBlocked):
    """配方包调用失败（工具不可用 / 返回异常）。"""


# ------------------------------------------------------------------ 路径
def _abs(rel) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


def _rel(path) -> str:
    """转成「相对工作区根」的路径（平台约定 1）。"""
    p = Path(path).resolve()
    try:
        return p.relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def _reuse_existing_breakdown(params: dict) -> dict | None:
    """同一源视频**已有成功拆解** → 回填 `breakdown_path`（跳过重复拆解）。

    **为什么必须有**（2026-12-01 实测事故）：编排只在 `params.breakdown_path`
    非空时跳过拆解，所以**每次新建 Run 都会触发一次全量拆解**。同一个 32 分钟
    视频被反复发起 18 次 → 18 次全量拆解并发跑 → CPU 100%、内存 +10GB、
    机器持续升温。

    **认同的依据是「文件内容 sha256」**，不是路径——同一段字节拆出来的结果
    就是同一份事实（换目录、换文件名不该重拆）。

    只复用**成功**的产物（拆解产物文件存在 + JSON 可解析 + 有镜次），
    且**不修改**原 Run（产物不可变，只读引用）。
    """
    src = str((params or {}).get("source_path") or "").strip()
    if not src:
        return None
    sp = _abs(src)
    if not sp.is_file():
        return None
    try:
        sha = asset_registry.file_sha256(sp)
    except Exception:  # noqa: BLE001 —— 算不出哈希就不复用（宁可重拆）
        return None
    if not sha:
        return None
    # 找同源（内容哈希一致）且**拆解成功**的历史 Run
    cands = []
    for r in Run.objects.filter(pipeline_key=R_CHAIN_KEY).exclude(pk=None):
        rsrc = str((r.params or {}).get("source_path") or "")
        if not rsrc:
            continue
        rabs = _abs(rsrc)
        if not rabs.is_file():
            continue
        try:
            if asset_registry.file_sha256(rabs) != sha:
                continue
        except Exception:  # noqa: BLE001
            continue
        bp = str((r.params or {}).get("breakdown_path") or "")
        if not bp:
            continue
        babs = _abs(bp)
        if not babs.is_file():
            continue
        try:
            data = json.loads(babs.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not (isinstance(data, dict) and (data.get("shots") or [])):
            continue
        cands.append((r.id, bp, (r.params or {}).get("breakdown_reused_from_run")))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    run_id, bp, origin = cands[0]
    return {"breakdown_path": bp, "run_id": run_id, "origin_run_id": origin}


def _run_dir(run: Run) -> Path:
    return Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%d" % run.id)


# ------------------------------------------------------------------ 配方包桥
_TOOL_PROGRAM = (
    "import importlib,json,sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "ops = json.loads(sys.stdin.read())\n"
    "out = []\n"
    "for op in ops:\n"
    "    m = importlib.import_module(op['module'])\n"
    "    args = [out[a['$ref']] if isinstance(a, dict) and '$ref' in a else a\n"
    "            for a in op.get('args', [])]\n"
    "    out.append(getattr(m, op['func'])(*args))\n"
    "open(sys.argv[2], 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False))\n"
)


def _rea_python() -> Path | None:
    root = Path(settings.WORKSPACE_ROOT)
    for rel in (Path("rea-video") / ".venv" / "Scripts" / "python.exe",
                Path("rea-video") / ".venv" / "bin" / "python"):
        p = root / rel
        if p.is_file():
            return p
    return None


def tool_ops(ops: list) -> list:
    """调用 `_tools/remake` 下的配方包函数（JSON 进、JSON 出）。

    ops 形如 `{"module": "constraint_solver", "func": "segment_units",
    "args": [breakdown, {"$ref": 0}]}`；`$ref` 引用同批次里前一个 op 的返回值。

    **两条路径**（2026-11-22 建议④落地）：
      · **进程内直接 import**（首选）——平台 venv 已装 PyYAML，配方包可在同进程
        调函数，省掉每次 ~1–2s 的子进程启动（求解/构建在一条链上要调多次）；
      · **rea-video 独立 venv 子进程桥**（兜底）——当平台 venv 缺依赖
        （如 numpy/cv2）导致 import 失败时自动回退，行为与从前一致。
    两条路径都 fail-closed：都不可用时报 `recipe_pack_unavailable`。
    """
    tools_dir = Path(settings.WORKSPACE_ROOT) / TOOLS_REL
    if not tools_dir.is_dir():
        raise ToolError("recipe_pack_missing", "配方包目录缺失：%s" % tools_dir)

    # —— 路径 1：进程内直接 import ——
    try:
        return _tool_ops_inprocess(ops, tools_dir)
    except _InProcessUnavailable as exc:
        inproc_reason = str(exc)
    except Exception as exc:  # noqa: BLE001 —— 配方包自身报错要如实暴露
        raise ToolError("recipe_pack_failed",
                        "配方包进程内调用失败：%s: %s" % (type(exc).__name__, exc)) from exc

    # —— 路径 2：独立 venv 子进程桥（兜底）——
    py = _rea_python()
    if py is None:
        raise ToolError("recipe_pack_unavailable",
                        "配方包不可用：进程内 import 失败（%s），且未找到 rea-video 独立 venv"
                        % inproc_reason)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    out_path = Path(tempfile.gettempdir()) / ("remake_tool_%d.json" % os.getpid())
    try:
        proc = subprocess.run(
            [str(py), "-c", _TOOL_PROGRAM, str(tools_dir), str(out_path)],
            input=json.dumps(ops, ensure_ascii=False), text=True, encoding="utf-8",
            capture_output=True, cwd=str(settings.WORKSPACE_ROOT), env=env, timeout=600)
        if proc.returncode != 0:
            tail = (proc.stderr or "")[-800:]
            raise ToolError("recipe_pack_failed", "配方包调用失败：%s" % tail)
        if not out_path.is_file():
            raise ToolError("recipe_pack_no_output", "配方包未产出结果")
        return json.loads(out_path.read_text(encoding="utf-8"))
    except subprocess.TimeoutExpired as exc:
        raise ToolError("recipe_pack_timeout", "配方包调用超时：%s" % exc) from exc
    finally:
        if out_path.is_file():
            try:
                out_path.unlink()
            except OSError:
                pass


class _InProcessUnavailable(Exception):
    """进程内 import 不可用（缺依赖）→ 回退到独立 venv 桥。"""


def _tool_ops_inprocess(ops: list, tools_dir: Path) -> list:
    """进程内调用配方包：import 模块 → 逐个执行 op（支持 $ref 引用前序结果）。"""
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    results: list = []
    for op in ops:
        mod_name = op["module"]
        try:
            mod = importlib.import_module(mod_name)
        except ImportError as exc:
            raise _InProcessUnavailable(
                "import %s 失败：%s（缺依赖？）" % (mod_name, exc)) from exc
        args = []
        for a in op.get("args", []):
            if isinstance(a, dict) and "$ref" in a:
                args.append(results[a["$ref"]])
            else:
                args.append(a)
        fn = getattr(mod, op["func"], None)
        if fn is None:
            raise _InProcessUnavailable(
                "配方包函数不存在：%s.%s" % (mod_name, op["func"]))
        results.append(fn(*args))
    return results


# ------------------------------------------------------------------ 小工具
def _load_json(path) -> dict:
    p = _abs(path)
    if not p.is_file():
        raise NodeBlocked("input_missing", str(p))
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise NodeBlocked("input_invalid_json", "%s: %s" % (p, exc)) from exc


def _constraints_path() -> Path:
    return Path(settings.WORKSPACE_ROOT) / "config" / "constraints.yaml"


def _capability_probe() -> dict:
    p = Path(settings.WORKSPACE_ROOT) / "out" / "capability_probe.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def _node_ctx(run: Run) -> dict:
    defn = run.definition_snapshot or {}
    progress = {n.node_key: (n.progress or {}) for n in run.nodes.all()}
    return {"run": run, "defn": defn, "params": run.params or {}, "progress": progress}


def _decisions_for(gate: str, target_hash: str) -> list:
    if not target_hash:
        return []
    return list(Decision.objects.filter(gate=gate, target_hash=target_hash)
                .order_by("-id"))


def _approved(gate: str, target_hash: str) -> bool:
    return any(d.verdict in (Decision.Verdict.APPROVE, Decision.Verdict.PARTIAL)
               for d in _decisions_for(gate, target_hash))


def _gate_status(run: Run) -> list:
    """各闸门的批准状态（只读；事实来自 Decision 表）。"""
    out = []
    defn = run.definition_snapshot or {}
    for g in pipeline_definition.gates(defn):
        gate = g.get("gate")
        target = ""
        for node in run.nodes.all():
            prog = node.progress or {}
            if gate in (node_gates(defn, node.node_key)):
                target = prog.get("gate_target_hash") or target
        rows = _decisions_for(gate, target)
        out.append({
            "gate": gate,
            "kind": g.get("kind") or "human",
            "binds_to": g.get("binds_to") or "",
            "target_hash": target,
            "approved": any(d.verdict in (Decision.Verdict.APPROVE, Decision.Verdict.PARTIAL)
                            for d in rows),
            "decision_count": len(rows),
            "latest_verdict": rows[0].verdict if rows else "",
        })
    return out


def node_gates(defn: dict, node_key: str) -> list:
    return list((pipeline_definition.node_by_key(defn, node_key) or {}).get("gates") or [])


def _sync_gate_nodes(run: Run) -> list:
    """把「人已批准」推进到节点状态（AWAIT_HUMAN → DONE）。

    这是**派生状态**：真相源是 Decision 表，节点只是它的投影。因此本函数可被
    任何端点调用，且只在状态真的该变时才写库（幂等）。
    """
    changed = []
    defn = run.definition_snapshot or {}
    for node in run.nodes.all():
        gates = node_gates(defn, node.node_key)
        if not gates or node.status != NodeTask.Status.AWAIT_HUMAN:
            continue
        prog = node.progress or {}
        target = prog.get("gate_target_hash") or ""
        for gate in gates:
            rows = _decisions_for(gate, target)
            if not rows:
                continue
            verdict = rows[0].verdict
            if verdict in (Decision.Verdict.APPROVE, Decision.Verdict.PARTIAL):
                statemachine.transition(node, "approve" if verdict == Decision.Verdict.APPROVE
                                        else "partial")
                changed.append(node.node_key)
            elif verdict == Decision.Verdict.REJECT:
                statemachine.transition(node, "reject",
                                        reason_text=rows[0].reason or "驳回")
                changed.append(node.node_key)
            elif verdict == Decision.Verdict.REVISE:
                statemachine.transition(node, "revise",
                                        reason_text=rows[0].reason or "需修订")
                changed.append(node.node_key)
            break
    return changed


# ------------------------------------------------------------------ 节点体
def _body_R0(ctx: dict) -> dict:
    """准备：源文件存在性 + 全文件流式 SHA256 + 素材级别 / 出网策略。"""
    params = ctx["params"]
    src = params.get("source_path") or ""
    if not src:
        raise NodeBlocked("source_missing", "Run.params.source_path 为空（准备阶段需要源视频）")
    p = _abs(src)
    if not p.is_file():
        raise NodeBlocked("source_file_missing", str(p))
    sha = asset_registry.file_sha256(p)
    material_class = params.get("material_class") or "own"
    if material_class not in asset_registry.MATERIAL_CLASSES:
        raise NodeBlocked("material_class_invalid", "material_class=%s 非法" % material_class)
    return {"state": "DONE", "progress": {
        "source_path": _rel(p),
        "source_sha256": sha,
        "bytes": p.stat().st_size,
        "material_class": material_class,
        "egress": asset_registry.EGRESS_LOCAL_ONLY if material_class == "client"
        else asset_registry.EGRESS_EXTERNAL_OK,
        "hint": "源文件已登记（全文件哈希）",
    }}


def _assert_breakdown_has_vlm(rel: str) -> dict:
    """拆解产物必须带 VLM 逐镜描述，否则内容抽象全空、版式判定退化。

    **这是「假成功」的入口**：没有 VLM 描述时，槽位（身份/服装/场景）全空 →
    资产就绪闸门变成空话；版式全退化成 single → 三联画这类复合版式信号丢失 →
    版式同质硬约束形同虚设。宁可 BLOCKED，也不让它悄悄跑出一份「看着完整」的方案。
    """
    bd = _load_json(rel)
    shots = bd.get("shots") or []
    if not shots:
        raise NodeBlocked("breakdown_empty", "拆解产物没有镜次（shots 为空）")
    with_vlm = [s for s in shots if ((s.get("vlm") or {}).get("description") or "").strip()]
    if not with_vlm:
        raise NodeBlocked("breakdown_without_vlm",
                          "拆解产物缺少 VLM 逐镜描述（%d 镜全部为空）→ 内容抽象会全空、"
                          "版式判定会退化为 single；请用带 VLM 的拆解产物" % len(shots))
    return bd


def _body_R1(ctx: dict) -> dict:
    """拆解与人工复核：既有 breakdown → 复核包 → N1 闸门。"""
    params = ctx["params"]
    rel = params.get("breakdown_path") or ""
    if not rel:
        raise NodeBlocked("breakdown_not_ready",
                          "未提供 breakdown_path → 需先产出拆解（rea-video）或指到既有拆解产物")
    p = _abs(rel)
    if not p.is_file():
        raise NodeBlocked("breakdown_missing", str(p))
    bd = _load_json(p)
    sha = asset_registry.file_sha256(p)
    shots = bd.get("shots") or []
    # 拆解必须带 VLM 逐镜描述（守卫链已查过，这里是兜底）
    _assert_breakdown_has_vlm(rel)
    descs = [((s.get("vlm") or {}).get("description") or "") for s in shots]
    layouts = tool_ops([{"module": "constraint_solver", "func": "detect_layout",
                          "args": [d]} for d in descs]) if descs else []
    packet = []
    for i, s in enumerate(shots):
        desc = descs[i]
        conf = (s.get("base") or {}).get("confidence")
        packet.append({
            "index": s.get("index"),
            "start": s.get("start"), "end": s.get("end"),
            "duration": s.get("duration"),
            "label": (s.get("base") or {}).get("label") or "",
            "confidence": conf,
            "layout": layouts[i] if i < len(layouts) else "",
            "description": desc,
            "needs_review": (not desc) or (conf is not None and float(conf) < 0.8),
        })
    src = bd.get("source") or {}
    return {"state": "AWAIT_HUMAN", "gate": "N1", "gate_target_hash": sha, "progress": {
        "breakdown_path": _rel(p),
        "breakdown_sha256": sha,
        "shots": len(packet),
        "review_packet": packet,
        "media": {"width": src.get("width"), "height": src.get("height"),
                  "fps": src.get("fps"), "duration": src.get("duration")},
        "hint": "拆解已就绪，待 N1 人工复核",
    }}


def _body_R2(ctx: dict) -> dict:
    """求解：单元划分（版式同质 + 帧网格）+ content_map + 成本档 → N2 闸门。"""
    params = ctx["params"]
    progress = ctx["progress"]
    rel = params.get("breakdown_path") or ""
    if not rel:
        raise NodeBlocked("breakdown_not_ready", "未提供 breakdown_path → 无法求解")
    bd = _load_json(rel)
    exclude = [int(x) for x in (params.get("exclude_shots") or [])]
    full_shots = bd.get("shots") or []
    covered = [s for s in full_shots if int(s.get("index") or 0) not in exclude]
    if not covered:
        raise NodeBlocked("no_shots_covered", "exclude_shots 之后没有剩余镜次")
    filtered = dict(bd)
    filtered["shots"] = covered

    cpath = _constraints_path()
    if not cpath.is_file():
        raise NodeBlocked("constraints_missing", str(cpath))
    results = tool_ops([
        {"module": "constraint_solver", "func": "load_yaml", "args": [str(cpath)]},
        {"module": "content_abstraction", "func": "build", "args": [bd]},
        {"module": "constraint_solver", "func": "segment_units",
         "args": [filtered, {"$ref": 0}]},
    ])
    constraints = results[0]
    cm = results[1]
    units = results[2]

    # content_map 的结构层 / 形式层按「覆盖镜次」收窄；槽位层保留全片事实
    keep = {int(s.get("index") or 0) for s in covered}
    cm = dict(cm)
    cm["structure"] = [s for s in (cm.get("structure") or []) if int(s.get("shot") or 0) in keep]
    cm["form"] = [s for s in (cm.get("form") or []) if int(s.get("shot") or 0) in keep]
    composite = [int(s.get("shot")) for s in cm["structure"] if s.get("layout_is_composite")]
    cm["layout_audit"] = {"composite_shots": composite, "count": len(composite),
                           "rule": (cm.get("layout_audit") or {}).get("rule", "")}

    infeasible = []
    for u in units:
        if u.get("infeasible"):
            infeasible.append({"unit": u.get("id"), "reasons": u.get("infeasible_reasons") or []})

    cost = _cost_estimate(constraints, units)
    from .schema_loader import canonical_hash
    gate_hash = canonical_hash({"units": units, "cost": cost})

    return {"state": "AWAIT_HUMAN", "gate": "N2", "gate_target_hash": gate_hash, "progress": {
        "units": units,
        "content_map": cm,
        "constraints_sha256": asset_registry.file_sha256(cpath),
        "cost_estimate": cost,
        "infeasible_units": infeasible,
        "excluded_shots": exclude,
        "coverage": {"total_shots": len(full_shots), "covered_shots": len(covered)},
        "hint": ("单元划分完成，存在无解单元（最小不可满足集见 infeasible_units）"
                 if infeasible else "单元划分完成，待 N2 人工确认"),
    }}


def _cost_estimate(constraints: dict, units: list) -> dict:
    """成本估算（按 constraints 的档位价目；P1 只算不算花）。"""
    delivery = constraints.get("delivery") or {}
    final = delivery.get("final_profile") or {}
    engine = final.get("engine") or "minimax-h3"
    tier = final.get("tier") or "h3-2k"
    caps = {c.get("id"): c for c in (constraints.get("model_caps") or [])}
    price = 0.0
    for t in ((caps.get(engine) or {}).get("cost") or {}).get("tiers") or []:
        if t.get("id") == tier:
            price = float(t.get("usd_per_s") or 0.0)
    rows = []
    total = 0.0
    for u in units:
        dur = float(u.get("actual_duration_s") or u.get("source_duration_s") or 0.0)
        usd = round(dur * price, 4)
        total += usd
        rows.append({"unit": u.get("id"), "duration_s": round(dur, 3),
                     "usd_per_s": price, "usd": usd})
    return {"engine": engine, "tier": tier, "usd_per_s": price, "rows": rows,
            "total_usd": round(total, 4),
            "note": "P1 只估算不预留不扣费（付费与预算预留属 P4 / M2）"}


def _body_R3(ctx: dict) -> dict:
    """资产就绪：按 content_map 槽位绑定 asset_id；无资产即 BLOCKED。

    **2026-11-28 变更（来源 A 自动取帧 + 拒绝跨视频兜底）**：

    绑定顺序改为：
      ① **本 Run 登记的**可用资产（`asset_registry.by_run_slot`）；
      ② 本 Run 源视频的 **N6 抽帧**（`core.ref_frame_assets`）→ 自动登记为
         来源 A（`origin=ref_frames`）→ 绑定；
      ③ **同一源视频**跨 Run 的资产（共享本体，v3 §8.4）；
      ④ 都没有 → **BLOCKED**（`asset_slot_unbound` + 原因码）。

    **不再回落到「别的视频」的资产**：此前用 `asset_registry.by_slot()`，它在
    「本 Run 没有资产」时会取全局同槽位的资产；库里恰好只剩 P2 测试遗留的
    《在逃公主》资产（`out/p2/assets/zaotao_ref_*.png`），于是 Run#118 的
    subject / setting 被绑成别的视频的图——提示词写「灰发男孩 / 昏暗古老石质
    走廊」，喂进去的却是「金发女性 + 白玫瑰」，文字与图像直接矛盾。

    **2026-11-30 变更（按单元绑定 · 根治「所有单元共用同两张参考图」）**：

    Run#118 实测：全部单元的 workflow 里 LoadImage 引用**完全相同**
    （`dy-...-t70.jpg` + `dy-...-t10.jpg`）。根因是 `ref_frame_assets.pick_frame()`
    是**全 Run 级**选帧（subject 取全片人脸占比最大的一帧、setting 取全片环境
    占比最大的一帧），R3 只产出 2 条绑定 → 全 Run 共用。

    现在 R3 **额外**按单元产出绑定（`core.unit_frame_assets`）：
      · 单元 = 一段连续镜头 → 用**自己镜次范围内的画面**做参考图；
      · 每个单元的绑定登记为独立资产（`run118-G3-subject-ref` 这类带单元标识的
        id；`source.unit_id` / `source.unit_slot` 标注归属，**不占 Run 级槽位**）；
      · Run 级绑定**保留**（资产就绪闸仍按槽位判定），但**不再兜底给单元**。
    """
    from . import ref_frame_assets
    from . import unit_frame_assets

    progress = ctx["progress"]
    cm = (progress.get("R2") or {}).get("content_map") or {}
    slots = cm.get("slots") or {}
    run = ctx["run"]
    required = []
    for slot, atype in VISUAL_SLOTS:
        val = (slots.get(slot) or {}).get("value")
        if not val:
            continue
        required.append((slot, atype))
    slot_names = [s for s, _ in required]

    # ① 本 Run 登记的资产（**不做跨 Run 回落**：别的视频的图不得绑进本 Run）
    assets = asset_registry.by_run_slot(run, slot_names)

    # ② 缺的槽位 → 自动取 N6 抽帧登记（来源 A；确定性选帧，见 ref_frame_assets）
    bd = _breakdown_for_r3(ctx)
    mat = _material_class_of(ctx)
    refs = {}
    failures = {}
    for slot, atype in required:
        if slot in assets:
            continue
        try:
            res = ref_frame_assets.ensure_asset(
                run, slot=slot, asset_type=atype, breakdown=bd,
                material_class=mat,
                role="%s 参考图（来源A：参考片自带帧）"
                     % ("身份" if slot == "subject" else "场景"))
        except ref_frame_assets.RefFrameError as exc:
            failures[slot] = {"code": exc.code, "detail": exc.detail}
            continue
        assets[slot] = res["asset"]
        refs[slot] = res

    missing = [s for s, _ in required if s not in assets]
    if missing:
        raise NodeBlocked("asset_slot_unbound",
                          "槽位 %s 没有可用的定妆资产（没定妆不许开机）；"
                          "自动取 N6 抽帧也未成功：%s"
                          % ("、".join(missing),
                             "；".join("%s=%s" % (s, (failures.get(s) or {}).get("code",
                                                                             "unknown"))
                                       for s in missing)),
                          # **外层 reason_code 恒为 `asset_slot_unbound`**
                          # （语义：槽位没绑上）。每个槽位的**具体**失败原因
                          # （如 `ref_frame_aweme_unknown`）放在 `failures` 里，
                          # 供界面逐条呈现——不要用内层 code 覆盖外层：
                          # 那会让「为什么阻断」在两个粒度上打架。
                          {"missing_slots": missing,
                           "failures": failures,
                           "required_slots": [{"slot": s, "asset_type": t}
                                              for s, t in required]})
    bindings = []
    for slot, atype in required:
        asset = assets[slot]
        src = asset.source or {}
        # 红队 S4：文件名取自**资产登记的真实路径**（`asset.path` 字段，红队修复后新增），
        # 并把文件拷进 ComfyUI input/ ——工作流的 LoadImage 必须指向真实存在的字节，
        # 否则「参考图已绑定且哈希在案」只是账面事实，真正喂给模型的却是空文件。
        fname = asset_registry.publish_to_comfyui_input(asset)
        if not fname:
            raise NodeBlocked("asset_publish_failed",
                              "资产 %s 无法发布到 ComfyUI input（缺路径或文件不存在）"
                              % asset.asset_id)
        ref = (refs.get(slot) or {}).get("ref_frame") or (src.get("ref_frame") or {})
        bindings.append({
            "slot": slot,
            "asset_id": asset.asset_id,
            "content_sha256": asset_registry.file_sha256(
                asset_registry.comfyui_input_path(fname)),
            "views_used": list(asset.views or []),
            "role": src.get("role") or ("%s 身份参考图" % atype),
            "filename": fname,
            "asset_type": asset.asset_type,
            "origin": asset.origin,
            "material_class": asset.material_class,
            "egress": asset_registry.egress_of(asset),
            # —— 溯源（2026-11-28）：这帧图是哪来的、为什么选它 ——
            "asset_path": asset.path,
            "asset_run_id": asset.run_id,
            "ref_frame": ref,
            "ref_frame_auto_registered": bool((refs.get(slot) or {}).get("created")),
            "ref_frame_shared_with_run": bool((refs.get(slot) or {}).get("shared")),
        })

    # —— ③ **按单元**产出参考图绑定（2026-11-30）——
    # 每个单元用**自己镜次范围内**的画面；Run 级绑定不再兜底给单元。
    unit_bindings, unit_report = _unit_reference_bindings(ctx, run, bd, mat)

    # —— ④ 强约束：不同单元的参考图不得相同（防复发）——
    dup = unit_frame_assets.check_duplicate_unit_refs(unit_bindings)
    if dup.get("violations"):
        raise NodeBlocked(
            "unit_ref_frames_duplicated",
            "不同单元用了同一张参考图（%d 组）——全 Run 共用同一张图会让复刻失去意义"
            % len(dup["violations"]),
            {"violations": dup["violations"],
             "shared_same_shot": dup.get("shared_same_shot") or [],
             "checked_units": dup.get("checked_units") or []})

    no_frame_units = [r["unit"] for r in unit_report if not r.get("ok")]
    return {"state": "DONE", "progress": {
        "reference_bindings": bindings,
        "asset_count": len(bindings),
        "auto_registered_assets": [
            {"slot": s, "asset_id": assets[s].asset_id,
             "created_now": bool((refs.get(s) or {}).get("created")),
             "shared_with_run": bool((refs.get(s) or {}).get("shared")),
             "frame": (refs.get(s) or {}).get("ref_frame")
             or (assets[s].source or {}).get("ref_frame") or {}}
            for s in slot_names if (assets[s].source or {}).get("ref_frame")
        ],
        # —— 单元级绑定（可观测：每个单元用了哪张帧 / 什么时间点 / 依据）——
        "unit_reference_bindings": unit_bindings,
        "unit_ref_frames": unit_report,
        "unit_ref_frame_audit": dup,
        "units_without_ref_frames": no_frame_units,
        "hint": "资产就绪：%d 个槽位已绑定资产；单元级参考图 %d/%d 个单元就绪"
                % (len(bindings),
                   sum(1 for r in unit_report if r.get("ok")), len(unit_report)),
    }}


def _unit_reference_bindings(ctx: dict, run, bd: dict,
                              material_class: str) -> tuple:
    """按单元产出参考图绑定（2026-11-30 新增）。

    **为什么**：Run#118 的全部单元共用同一对参考图 → 每个单元的「身份图/场景图」
    都不是该单元画面的截图 → 复刻与实际拉片不符。本函数让**每个单元**用自己
    镜次范围内的画面（见 `core.unit_frame_assets`）。

    **失败不崩**：抽帧失败只留痕（原因码），由 R4 决定该单元是否生成 LoadImage。
    """
    from . import unit_frame_assets

    units = ((ctx.get("progress") or {}).get("R2") or {}).get("units") or []
    bindings = {}
    report = []
    for u in units:
        uid = str(u.get("id") or "")
        if not uid:
            continue
        try:
            res = unit_frame_assets.ensure_unit_assets(run, u, bd,
                                                       material_class=material_class)
        except Exception as exc:  # noqa: BLE001 —— 抽帧失败不得让 R3 崩
            report.append({"unit": uid, "ok": False, "shots": u.get("shots") or [],
                           "failures": [{"code": "unit_ref_unexpected_error",
                                         "detail": str(exc)}]})
            continue
        bindings[uid] = res["bindings"]
        report.append(res["report"])
    return bindings, report


def _breakdown_for_r3(ctx: dict) -> dict:
    """R3 用的拆解产物（选帧要把帧时间戳映射到镜次，故需要逐镜元数据）。"""
    params = ctx.get("params") or {}
    rel = str(params.get("breakdown_path") or "")
    if not rel:
        rel = str(((ctx.get("progress") or {}).get("R1") or {}).get("breakdown_path") or "")
    if not rel:
        return {}
    p = _abs(rel)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def _material_class_of(ctx: dict) -> dict:
    """资产继承 Run 的素材级别（params → R0 进度 → public）。"""
    for val in ((ctx.get("params") or {}).get("material_class"),
                ((ctx.get("progress") or {}).get("R0") or {}).get("material_class")):
        if val in asset_registry.MATERIAL_CLASSES:
            return val
    return "public"


def _original_source_sha256(ctx: dict) -> str:
    """original 链的「来源内容标识」= ShotPackage 的 `shot_set_hash`。

    remake 链的 `source_sha256` 是**源视频文件**的哈希（R0 产出）；
    original 链**没有源视频**（没有参考片），来源物是 ShotPackage ——
    它的内容标识就是 `shot_set_hash`（O2 产出的 provenance 里也带同一个值，
    可交叉核对）。

    非 original 链 ⇒ 返回空串（remake 链仍走 R0 的 `source_sha256`）。
    """
    run = ctx.get("run")
    if run is None:
        return ""
    if not ((run.params or {}).get("origin") == "original"
            or (getattr(run, "pipeline_key", "") or "").startswith("original.")):
        return ""
    progress = ctx.get("progress") or {}
    o2 = progress.get("O2") or {}
    prov = o2.get("provenance") or {}
    shot_set_hash = prov.get("shot_set_hash") or ""
    if shot_set_hash:
        return shot_set_hash
    # 兜底：从 Run.params 取（交接时固化）
    return str((run.params or {}).get("shot_set_hash") or "")


def _has_unbound_declarations(ctx: dict) -> bool:
    """本 Run 是否存在**显式未绑定声明**（「这个槽位明确不需要参考图」）。

    original 链允许「一镜都不需要参考图」——此时 O3 的产出是**声明**而不是绑定。
    判「有无绑定」时必须把两者都算上，否则会把合法的无参考图镜头误判为「忘了绑」。
    """
    progress = ctx.get("progress") or {}
    for node_key in ("O3", "R3"):
        prog = progress.get(node_key) or {}
        manifest = prog.get("binding_manifest") or prog.get("asset_checklist") or {}
        if manifest.get("unbound_slots"):
            return True
        if any(b.get("declaration") == "explicit_unbound"
               for b in (prog.get("reference_bindings") or [])):
            return True
    return False


def _normalize_unit_for_tail(unit: dict) -> dict:
    """把 O2 / R2 的单元归一成**尾部统一口径**。

    两条链的求解器产出口径不同：

    * **R2（参考片拆解）**：`id`、`source_duration_s`、`shots`（整数镜序）、
      `frames`（帧网格）；
    * **O2（原创求解）**：`unit_id`、`duration`、`shot_ids`（**字符串**镜 id）、
      **无** `frames`。

    尾部（R4 定稿 → build_workflow → E3 契约校验 → plan）统一吃：

    * `id` —— `build_workflow` 用 `unit["id"]` 拼前缀、`_verify_workflows` 用
      `u.get("id")` 取提示词与工作流；
    * `shots` —— plan schema 要求**整数**数组（镜序），O2 给的是字符串 id
      ⇒ 用 ShotPackage 的 `ordinal` 还原；
    * `frames` —— plan schema 要求整数 ≥ 1，按 ComfyUI 帧网格口径换算
      （`max(5, round(秒*fps))` 再对齐到 `17k+5`）。

    **只补不改**：已存在的键**不覆盖**（remake 链的口径原样保留），
    归一化只做「缺什么补什么」。
    """
    if not isinstance(unit, dict):
        return unit
    out = dict(unit)
    if not out.get("id"):
        out["id"] = out.get("unit_id") or ""
    if out.get("source_duration_s") is None:
        duration = out.get("duration")
        if duration is None:
            out["source_duration_s"] = 0.0
        else:
            out["source_duration_s"] = duration
    if not out.get("shot_ids") and out.get("shot_id"):
        out["shot_ids"] = [out["shot_id"]]
    # `shots`：整数镜序（plan schema 要求）；O2 给的是字符串 shot_id
    if not out.get("shots"):
        ordinals = out.get("shot_ordinals")
        if not ordinals:
            ordinals = [i + 1 for i in range(len(out.get("shot_ids") or []))]
        out["shots"] = [int(o) for o in ordinals]
    # `frames`：帧网格整数（plan schema 要求 ≥1）
    if not out.get("frames"):
        out["frames"] = _frames_for_unit(out.get("source_duration_s") or 0.0)
    return out


def _frames_for_unit(duration: float, fps: int = 24) -> int:
    """单元帧数 —— 委托 `film_bridge.mapping.frames_for_duration`（**单一实现**）。

    帧网格公式（`17k+5`）的权威实现在 O2 求解器层；本函数只做转发，
    避免「同一公式两处实现」的漂移（D2 不双写）。
    """
    from .film_bridge import mapping
    return mapping.frames_for_duration(duration, fps)


def _r4_prereq(ctx: dict) -> tuple[list, dict, list, dict, str]:
    """R4 的前置：units / content_map / bindings / 单元级绑定。

    **P4-09 · 受控替换前置语义**：
    * **remake 链**：units 来自 R2（参考片拆解求解）、bindings 来自 R3；
    * **original 链**（`shared_tail`）：units 来自 **O2**（原创求解）、
      bindings 来自 **O3**（原创绑定），并**强制校验 provenance**
      （`provenance.require_original_provenance`）——
      缺 provenance / provenance 不对 ⇒ 拒绝，**不**把原创产出当成参考片拆解产物。

    两条路径**不混写**：这里只决定「从哪个节点取」，**不改写**任何产出内容。
    """
    progress = ctx["progress"]
    run = ctx.get("run")
    is_original = bool(run is not None and (
        (run.params or {}).get("origin") == "original"
        or (getattr(run, "pipeline_key", "") or "").startswith("original.")))

    if is_original:
        o2 = progress.get("O2") or {}
        o3 = progress.get("O3") or {}
        # **provenance 守卫**（管线定义 `original_chain.downstream_guard`）
        try:
            from .film_bridge import provenance
            provenance.require_original_provenance(o2, where="R4 入口（original 链 O2 产出）")
            provenance.require_original_provenance(o3, where="R4 入口（original 链 O3 产出）")
        except Exception as exc:  # noqa: BLE001 —— ProvenanceRejected 等一律拒绝
            raise NodeBlocked("provenance_rejected", str(exc))
        units = o2.get("units") or []
        cm = o2.get("content_map") or {}
        bindings = o3.get("reference_bindings") or []
        unit_bindings = o3.get("unit_reference_bindings") or {}
        src_node = "O2/O3"
    else:
        units = (progress.get("R2") or {}).get("units") or []
        cm = (progress.get("R2") or {}).get("content_map") or {}
        bindings = (progress.get("R3") or {}).get("reference_bindings") or []
        unit_bindings = (progress.get("R3") or {}).get("unit_reference_bindings") or {}
        src_node = "R2/R3"

    return units, cm, bindings, unit_bindings, src_node


def _body_R4(ctx: dict) -> dict:
    """定稿：提示词 + 工作流 + 契约校验 → 草案 ExecutionPlan → N3 闸门。"""
    progress = ctx["progress"]
    units, cm, bindings, unit_bindings, src_node = _r4_prereq(ctx)
    # **P4-09**：声明条目（「这个槽位明确不需要参考图」）**不是绑定** ——
    # 出网守卫只对**真绑定**（有 asset_id）生效；声明条目没有资产可守。
    bindings = [b for b in bindings
                if b.get("asset_id") and not b.get("declaration")]
    # **单元归一化**：O2 的单元用 `unit_id`/`duration`，R2 的用 `id`/`source_duration_s`；
    # 下游（build_workflow / _verify_workflows / plan）统一吃 `id` 口径。
    units = [_normalize_unit_for_tail(u) for u in units]
    if not units:
        raise NodeBlocked("units_missing", "%s 未产出单元 → 无法定稿" % src_node)
    if not bindings and not _has_unbound_declarations(ctx):
        raise NodeBlocked("bindings_missing", "%s 未产出参考图绑定 → 无法定稿" % src_node)

    # 红队 M8：出网守卫点。定稿会把参考图喂给生成链路（本地 ComfyUI 属本机，
    # 但配方包可能调外部校验/模型服务）——客户素材一律先过这道闸。
    # **单元级绑定也要过**（2026-11-30）：单元的参考图同样进入生成链路。
    try:
        asset_registry.require_egress(
            [Asset.objects.filter(asset_id=b.get("asset_id")).first()
             for b in bindings if b.get("asset_id")]
            + [Asset.objects.filter(asset_id=b.get("asset_id")).first()
               for bl in (unit_bindings or {}).values()
               for b in (bl or []) if b.get("asset_id")],
            action="R4 定稿（参考图进入生成链路）")
    except asset_registry.EgressBlocked as exc:
        raise NodeBlocked("egress_blocked", str(exc))

    # —— P4 · ③：生成用槽位（brief 覆盖 content_map）——
    # brief（N7 创作侧）与 breakdown（参考片事实侧）是两条互不影响的链；
    # 此前提示词只吃 content_map 的事实槽位 → brief 的创作意图 0% 进入提示词。
    # 这里把 brief 的**创作槽位**覆盖到同名槽位上，形成「生成用槽位」。
    from . import creative_slots as _creative_slots
    params = ctx["params"]
    brief = _load_brief_for_plan(ctx["run"], params)
    brief_slots = {}
    if brief is not None:
        try:
            _bf = _creative_slots.brief_plan_fields(
                brief, brief_path=str(params.get("brief_path") or ""))
            brief_slots = ((_bf.get("brief_transform") or {}).get("slots") or {})
        except Exception:  # noqa: BLE001 —— brief 转换失败不得卡死定稿（回落事实槽位）
            brief_slots = {}
    prompt_slots, prompt_provenance = _creative_slots.merge_prompt_slots(
        cm.get("slots") or {}, brief_slots)
    cm_base = dict(cm)
    cm_base["slots"] = prompt_slots

    # —— P4 · ④：片源类型 + brief 创作意图 → 提示词上下文 ——
    bd = {}
    bp = params.get("breakdown_path") or ""
    if bp:
        try:
            bd = _load_json(bp)
        except NodeBlocked:
            bd = {}

    cpath = _constraints_path()
    probe = _capability_probe()
    disk_models = probe.get("models_on_disk") or {}
    ops = [
        {"module": "constraint_solver", "func": "load_yaml", "args": [str(cpath)]},
        {"module": "prompt_expander", "func": "build_prompt_context",
         "args": [bd, cm_base, brief_slots]},
        {"module": "prompt_expander", "func": "attach_context",
         "args": [cm_base, {"$ref": 1}]},
    ]
    for u in units:
        u2 = dict(u)
        # —— 2026-11-30：**按单元**取绑定 ——
        # 此前是 `u2["reference_bindings"] = bindings`（Run 级那两条），
        # 于是**每个单元的 LoadImage 都指向同一对图**（Run#118 实测）。
        # 现在单元只用自己的绑定；没有绑定 → **不生成 LoadImage**，
        # **绝不**回落到 Run 级（那正是要根治的缺陷）。
        u2["reference_bindings"] = list((unit_bindings or {}).get(u["id"]) or [])
        ops.append({"module": "build_workflow_from_units", "func": "build_workflow",
                    "args": [u2, {"$ref": 2}, {"$ref": 0}, disk_models]})
        ops.append({"module": "build_workflow_from_units", "func": "build_prompt_with_meta",
                    "args": [u, {"$ref": 2}, {"$ref": 0}]})
    results = tool_ops(ops)
    constraints = results[0]
    prompt_context = results[1] or {}
    rest = results[3:]
    workflows, prompts, prompt_meta_by_unit = {}, {}, {}
    for i, u in enumerate(units):
        workflows[u["id"]] = rest[i * 2]
        pmeta = rest[i * 2 + 1] or {}
        prompts[u["id"]] = pmeta.get("text") or ""
        prompt_meta_by_unit[u["id"]] = {k: v for k, v in pmeta.items() if k != "text"}
    # 汇总：全部单元都走了 LLM 才算 llm_expanded（混着走要说清楚）
    sources = [pm.get("prompt_source") for pm in prompt_meta_by_unit.values()]
    if sources and all(s == "llm_expanded" for s in sources):
        prompt_source = "llm_expanded"
    elif any(s == "llm_expanded" for s in sources):
        prompt_source = "mixed"
    else:
        prompt_source = "template_fallback"
    llm_errors = [pm.get("llm_error") for pm in prompt_meta_by_unit.values() if pm.get("llm_error")]
    prompt_summary = {
        "prompt_source": prompt_source,
        "source_type": prompt_context.get("source_type") or "unknown",
        "source_type_genre": prompt_context.get("source_type_genre"),
        "source_type_confidence": prompt_context.get("source_type_confidence"),
        "source_type_scores": prompt_context.get("source_type_scores"),
        "source_type_evidence": prompt_context.get("source_type_evidence"),
        "source_type_rules_version": prompt_context.get("source_type_rules_version"),
        "llm_error": "; ".join(sorted(set(llm_errors))) if llm_errors else None,
        "llm_attempted": any(pm.get("llm_attempted") for pm in prompt_meta_by_unit.values()),
        "llm_model": next((pm.get("llm_model") for pm in prompt_meta_by_unit.values()
                           if pm.get("llm_model")), None),
        "llm_skip_reason": prompt_context.get("llm_skip_reason") or "",
        "by_unit": prompt_meta_by_unit,
    }

    run = ctx["run"]
    run_dir = _run_dir(run)
    wf_dir = run_dir / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    workflow_sha = {}
    prompt_sha = {}
    canvas_published = {}
    for u in units:
        uid = u["id"]
        wf_path = wf_dir / ("%s.json" % uid.lower())
        wf_path.write_text(json.dumps(workflows[uid], ensure_ascii=False, indent=1),
                           encoding="utf-8")
        workflow_sha[uid] = asset_registry.file_sha256(wf_path)
        prompt_sha[uid] = _text_sha(prompts[uid])
        _register_artifact(run, ctx["run"].nodes.get(node_key="R4"), "workflow",
                           wf_path, checksum=workflow_sha[uid],
                           meta={"unit": uid, "frames": u.get("frames"),
                                 "layout": u.get("layout")})
        # **发布到 ComfyUI 画布**（2026-11-28）：让 workflow 在 ComfyUI 里
        # **可打开、可编辑**，而不只是下载一份 JSON 看。
        # 发布是**便利功能**，失败不阻断 R4（样片执行走平台自己的产物目录）。
        try:
            from . import comfyui_runner
            canvas_published[uid] = comfyui_runner.publish_workflow_to_canvas(
                uid, workflows[uid], prefix="R链复刻")
        except Exception as exc:  # noqa: BLE001
            canvas_published[uid] = {"published": False, "path": "", "filename": "",
                                      "detail": "发布失败：%s" % exc}

    checks = _verify_workflows(units, workflows, prompts, constraints, disk_models)
    failed = [c for c in checks if c.get("result") != "PASS"]
    if failed:
        raise NodeBlocked("contract_check_failed",
                          "E3 契约校验未通过：%s" % "；".join(c["check"] for c in failed),
                          {"checks": checks})
    verify_path = run_dir / "verify_report.json"
    verify_path.write_text(json.dumps({"checks": checks, "verdict": "PASS",
                                       "summary": {"total": len(checks),
                                                   "passed": len(checks)}}, ensure_ascii=False,
                                          indent=1), encoding="utf-8")
    _register_artifact(run, ctx["run"].nodes.get(node_key="R4"), "verify_report",
                       verify_path, checksum=asset_registry.file_sha256(verify_path),
                       meta={"checks": len(checks)})

    # —— 2026-11-30：plan 里的单元**各自带上自己的参考图绑定** ——
    # 此前 plan.units[i] 没有 reference_bindings，R5/冻结闸看到的是 Run 级那两条；
    # 现在「哪个单元用哪张图」是**方案的一部分**（可复算、可追责）。
    units_plan = []
    for u in units:
        u2 = dict(u)
        u2["reference_bindings"] = list((unit_bindings or {}).get(u.get("id")) or [])
        units_plan.append(u2)

    plan, plan_path = _build_plan(ctx, units_plan, bindings, prompt_sha, workflow_sha,
                                   checks, constraints,
                                   prompt_meta=prompt_summary,
                                   prompt_slots=prompt_slots,
                                   prompt_provenance=prompt_provenance)
    _register_artifact(run, ctx["run"].nodes.get(node_key="R4"), "plan", plan_path,
                       checksum=plan["plan_sha256"],
                       meta={"plan": plan, "state": "draft"}, status_=Artifact.Status.DRAFT)
    return {"state": "AWAIT_HUMAN", "gate": "N3", "gate_target_hash": plan["plan_sha256"],
            "progress": {
                "draft_plan_sha256": plan["plan_sha256"],
                "units": [u.get("id") for u in units],
                "prompt_sha256_by_unit": prompt_sha,
                "workflow_sha256_by_unit": workflow_sha,
                "verification": {"checks": len(checks), "verdict": "PASS"},
                # **画布发布结果**（可打开、可编辑的 ComfyUI 工作流）
                "canvas_published": canvas_published,
                # **P4**：提示词的来源（LLM 拓展 / 中性模板）与片源类型
                "prompt_source": prompt_summary.get("prompt_source"),
                "source_type": prompt_summary.get("source_type"),
                "source_type_evidence": prompt_summary.get("source_type_evidence"),
                "llm_error": prompt_summary.get("llm_error"),
                "prompt_slots_source": plan.get("prompt_slots_source"),
                "hint": "提示词与工作流已产出并通过契约校验，待 N3 批准后冻结方案",
            }}


def _prompt_of_workflow(wf: dict) -> str:
    """从工作流里取 H3 提示词（Ref2VA 节点的 prompt widget）。"""
    for n in (wf.get("nodes") or []):
        if n.get("type") == "MiniMaxH3ReferenceToVideo":
            wv = n.get("widgets_values") or []
            if wv and isinstance(wv[0], str):
                return wv[0]
    return ""


def _r5_selected_units(plan: dict, params: dict) -> list:
    """R5 要跑的单元（按方案顺序；`params.sample_units` 可选子集）。"""
    units = list(plan.get("units") or [])
    wanted = [str(x) for x in (params.get("sample_units") or [])]
    if not wanted:
        return units
    return [u for u in units if str(u.get("id")) in wanted]


# ------------------------------------------------------------------ 分镜（storyboard）
#: 分镜文本长度上限（**创作意图是人写的一句话**，超长说明贴错了东西）。
#: 上限的意义是「防误贴」，不是「限制表达」——真要长就该拆成多个单元。
STORYBOARD_MAX_LEN = 500

#: 分镜注入提示词末尾时的**固定措辞**（一次定死，便于复算与逐字比对）。
#: **标签**用英文：R4 的提示词契约校验要求提示词全英文（`prompt_no_cjk`），
#: 注入是运行时副本（不进 R4 产物），但标签保持同一语言以免污染生成效果。
#: **描述本身原样保留**——创作者写中文就是中文，平台不翻译、不改写、不推断。
STORYBOARD_SUFFIX = "\n\nShot brief (creator intent): %s"


def _storyboard_map(run: Run) -> dict:
    """Run 级分镜表：单元 id → 创作意图文本。

    存在 `Run.params["storyboard"]`（字典，键为单元 id）。**只认字符串、只认非空**——
    空串等价于「没填」（清空语义在写入口径处理）。
    """
    raw = (run.params or {}).get("storyboard") or {}
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key, val in raw.items():
        if isinstance(val, str) and val.strip():
            out[str(key)] = val
    return out


def _inject_storyboard_prompt(api: dict, text: str) -> bool:
    """把分镜描述追加到 API 图里提示词的末尾。

    **只改内存里的 api dict**（这是全篇最重要的一条纪律）：
      · 不动磁盘上的 workflow JSON —— 那是 R4 的产物，也是
        `prompt_workflow_match` 契约校验的比对对象；
      · 不动 Artifact 里登记的 workflow —— 产物是不可变事实；
      · 因此 R4 重跑后契约校验仍然 PASS（它比的是磁盘上那一份，没被动过）。

    返回是否真的注入（没有 Ref2VA 节点 / 没有 prompt 输入 → False）。
    """
    if not (text or "").strip():
        return False
    hit = False
    for node in (api or {}).values():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") != "MiniMaxH3ReferenceToVideo":
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue
        cur = inputs.get("prompt")
        if not isinstance(cur, str):
            continue
        inputs["prompt"] = cur + (STORYBOARD_SUFFIX % text)
        hit = True
    return hit


def _r5_requested_units(body: dict | None) -> list | None:
    """R5 端点的可选入参 `units`（本次只入队这些单元）。

    返回：
      · `None` —— **没给** → 走 `params.sample_units` 的既有过滤；
      · `list` —— 给了 → 只入队这些单元（按给定顺序去重）。

    **一次性调用不写回 Run.params**：那是 Run 级状态，
    一次点击不该污染它（否则下次「整批生成」会被这次的单点影响）。
    """
    if not isinstance(body, dict):
        return None
    if "units" not in body or body.get("units") is None:
        return None
    raw = body.get("units")
    if not isinstance(raw, (list, tuple)):
        raise NodeBlocked("units_invalid", "units 必须是数组（单元 id 列表）")
    out: list = []
    for item in raw:
        uid = str(item).strip()
        if uid and uid not in out:
            out.append(uid)
    if not out:
        raise NodeBlocked("units_empty", "units 不能是空数组（没给就整个别传）")
    return out


def _r5_unit_for_attempt(ctx: dict, attempt) -> dict | None:
    """由 Attempt 反查它该跑哪个单元。

    口径：**一个单元 = 一个 Attempt = 一次外部提交**（幂等键 / prompt_id 都挂在
    Attempt 上）。端点入队时把 `job_key → unit_id` 写进 R5 节点 progress，
    worker 领件后据此还原；写不进去时按 attempt_no 兜底。
    """
    plan = _current_plan(ctx["run"]) or {}
    units = {str(u.get("id")): u for u in (plan.get("units") or [])}
    mapping = (((ctx.get("progress") or {}).get("R5") or {}).get("queue") or {}).get(
        "units_by_job") or {}
    unit_id = mapping.get(attempt.job_key)
    if unit_id and str(unit_id) in units:
        return units[str(unit_id)]
    # 兜底：attempt_no = 方案内位置 + 1 + 100 * round → 位置 = (attempt_no - 1) % 100
    # （attempt_no 由「单元在方案里的位置」决定，故这里反查得到的也是同一个单元）
    idx = (int(attempt.attempt_no or 1) - 1) % 100
    ordered = list(plan.get("units") or [])
    if 0 <= idx < len(ordered):
        return ordered[idx]
    return None


def _body_R5(ctx: dict) -> dict:
    """样片：本地 ComfyUI 出片（P2）。

    **一个单元 = 一个 Attempt = 一次外部提交**：端点按单元入队（每个单元一个
    job_key），常驻 worker 领件后跑**那一个单元**。这样：

      · 单元串行天然成立（worker 一次只领一个作业，单 GPU 不并发）；
      · 每个单元各自带 `request_key` / `payload_hash` / `prompt_id`（可对账）；
      · HTTP 端点不执行（Lead 口径 2026-11-22：只入队 + 202）。
    """
    from . import comfyui_runner, sample_qa

    run = ctx["run"]
    node = run.nodes.get(node_key="R5")
    plan = _current_plan(run)
    if plan is None or plan.get("__state__") != "frozen":
        raise NodeBlocked("plan_not_frozen", "执行方案未冻结 → 不许开机")
    attempt = ctx.get("attempt")
    if attempt is None:
        raise NodeBlocked("attempt_missing", "R5 只能由 worker 领件执行（需 Attempt）")
    unit = _r5_unit_for_attempt(ctx, attempt)
    if unit is None:
        raise NodeBlocked("unit_not_resolvable",
                          "无法从 Attempt %s 反查单元（job_key=%s）"
                          % (attempt.id, attempt.job_key))
    units = [unit]
    uid = str(unit.get("id"))
    # **分镜表**（Run.params["storyboard"]）：单元 id → 创作意图。
    # 没填的单元**完全不注入**（行为与从前逐字一致）。
    storyboards = _storyboard_map(run)

    run_dir = _run_dir(run)
    plan_sha = plan.get("plan_sha256") or ""
    worker_id = attempt.lease_owner or ("worker:run-%d" % run.id)
    samples = []
    for u in units:
        uid = str(u.get("id"))
        wf_path = run_dir / "workflows" / ("%s.json" % uid.lower())
        if not wf_path.is_file():
            raise NodeBlocked("workflow_missing",
                              "单元 %s 的工作流不存在：%s" % (uid, wf_path))
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        try:
            api = comfyui_runner.convert_graph_to_api(wf)
        except comfyui_runner.ComfyUIError as exc:
            raise NodeBlocked(exc.code, "单元 %s 的工作流转 API 失败：%s" % (uid, exc.detail))

        # —— **分镜注入**（2026-11-29）——
        # 创作者对这一单元的创作意图，追加到提交给 ComfyUI 的提示词末尾。
        # 纪律：**只改内存里的 api**——磁盘上的 workflow JSON 与 Artifact 里登记的
        # 那份 workflow 一律不动，所以 R4 的 `prompt_workflow_match` 契约校验
        # （比的就是磁盘上那份）仍然 PASS。
        # 注入结果记进 Attempt.heal（可复算：原文 + 注入文本都能对出来）。
        sb_text = (storyboards.get(uid) or "")
        injected = _inject_storyboard_prompt(api, sb_text)
        heal_extra = {}
        if sb_text:
            heal_extra = {"prompt_injected": bool(injected), "storyboard": sb_text}
        if heal_extra:
            # 先落一次留痕：万一提交阶段就失败，也知道「这一轮带了什么意图」
            attempt.heal = {"unit": uid, "stage": "prepared", **heal_extra}
            try:
                attempt.save(update_fields=["heal", "updated_at"])
            except Exception:  # noqa: BLE001 —— 留痕失败不该带崩出片
                pass

        # 租约要覆盖**整段**（出片 + 回收 + 质检）：租约只有 120 秒，
        # 出了片再慢慢质检，最后写回时租约已过期 → 会被判「待对账」（假警报）。
        def _progress(stage, ctx):
            attempt.heal = {"unit": uid, "stage": stage,
                            "queue": ctx.get("queue") or {},
                            "prompt_id": ctx.get("prompt_id") or "",
                            "request_key": ctx.get("request_key") or "",
                            **heal_extra}
            try:
                attempt.save(update_fields=["heal", "updated_at"])
            except Exception:  # noqa: BLE001 —— 进度留痕失败不该带崩出片
                pass

        with comfyui_runner.LeaseHeartbeat(attempt):
            res = comfyui_runner.run_unit(attempt=attempt, unit=u, api=api,
                                           run_dir=run_dir, heartbeat=False,
                                           on_progress=_progress)
            if not res.get("ok"):
                raise NodeBlocked("sample_failed",
                                  "单元 %s 出片失败（%s）：%s" % (uid, res.get("error"),
                                                                res.get("detail") or ""),
                                  {"result": res})
            videos = [f for f in res.get("files") or [] if f.get("status") == "collected"]
            if not videos:
                raise NodeBlocked("sample_no_video", "单元 %s 没有回收到视频产物" % uid)
            video = videos[0]
            rel = _rel(Path(video["path"]))
            art = _register_artifact(run, node, "sample_video", Path(video["path"]),
                                      checksum=video.get("sha256") or "",
                                      meta={"unit": uid, "prompt_id": res.get("prompt_id"),
                                            "request_key": res.get("request_key"),
                                            "payload_hash": res.get("payload_hash"),
                                            "frames": u.get("frames"),
                                            "layout": u.get("layout"),
                                            "attempt_id": attempt.id})
            # 六类质检
            try:
                qa = sample_qa.run_qa(video["path"], plan=plan, unit=u, workflow=wf,
                                      out_dir=run_dir / "qa", progress=res.get("progress"),
                                      prompt_text=_prompt_of_workflow(wf))
            except sample_qa.QAError as exc:
                qa = {"verdict": "SKIPPED", "error": exc.code, "detail": exc.detail}
            qa_path = run_dir / "qa" / ("qa_%s.json" % uid.lower())
            if qa_path.is_file():
                _register_artifact(run, node, "sample_qa", qa_path,
                                   checksum=asset_registry.file_sha256(qa_path),
                                   meta={"unit": uid, "verdict": qa.get("verdict"),
                                         "attempt_id": attempt.id})
        samples.append({
            "unit": uid, "frames": u.get("frames"),
            "duration_s": u.get("actual_duration_s"), "layout": u.get("layout"),
            "prompt_id": res.get("prompt_id"), "request_key": res.get("request_key"),
            "payload_hash": res.get("payload_hash"), "attempt_id": attempt.id,
            "video_path": rel, "video_sha256": video.get("sha256"),
            "bytes": video.get("bytes"), "artifact_id": art.id,
            "qa_verdict": qa.get("verdict"), "qa_report": _rel(qa_path) if qa_path.is_file() else "",
            "qa_checks": [{"check": c.get("check"), "result": c.get("result"),
                           "detail": c.get("detail")} for c in (qa.get("checks") or [])],
        })
    verdicts = [s.get("qa_verdict") for s in samples]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    return {"state": "DONE", "progress": {
        "sample_units": samples,
        "sample_count": len(samples),
        "qa_verdict": overall,
        "samples_dir": _rel(run_dir / "samples"),
        "hint": "样片已出：%s（质检 %s）" % (uid, overall),
    }}


def _text_sha(text: str) -> str:
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _register_artifact(run: Run, node, type_: str, path: Path, *, checksum: str = "",
                        meta: dict | None = None, status_: str = Artifact.Status.OK,
                        material_class: str = "own") -> Artifact:
    rel = _rel(path)
    art = Artifact.objects.filter(run=run, type=type_, path=rel).first()
    if art is None:
        art = Artifact.objects.create(run=run, node_task=node, type=type_, path=rel,
                                      checksum=checksum, material_class=material_class,
                                      status=status_, meta=meta or {})
    else:
        art.checksum = checksum or art.checksum
        art.status = status_
        art.meta = meta or art.meta
        art.save(update_fields=["checksum", "status", "meta"])
    return art


def _verify_workflows(units, workflows, prompts, constraints, disk_models) -> list:
    """E3 契约校验（平台侧自查，不依赖外部脚本）。

    **只校验产物**（提示词 / 工作流）。单元的「版式同质 + 帧区间」属求解器口径
    （单元自带 `layout_homogeneous` / `frames_in_trained_range` 标记），由冻结闸门
    判定——两处口径分开，避免同一件事在两处用两套标准。
    """
    import re
    six = ("subject_definitions", "summary", "retention_analysis",
           "detailed_description", "overall_soundscape", "non_diegetic_music")
    time_range = re.compile(r"\d+(?:\.\d+)?\s*[-–~]\s*\d+(?:\.\d+)?\s*s\b")
    cjk = re.compile(r"[一-鿿]")
    on_disk = {f for files in (disk_models or {}).values() for f in files}
    checks = []
    for u in units:
        uid = u.get("id")
        prompt = prompts.get(uid) or ""
        wf = workflows.get(uid) or {}
        nodes = wf.get("nodes") or []
        ids = [n.get("id") for n in nodes]
        links = wf.get("links") or []
        missing_sections = [s for s in six if ("%s:" % s) not in prompt]
        checks.append({"check": "prompt_six_field:%s" % uid,
                       "result": "PASS" if not missing_sections else "FAIL",
                       "detail": "六段式齐全" if not missing_sections
                       else "缺段：%s" % "、".join(missing_sections)})
        bad_cjk = cjk.findall(prompt)
        checks.append({"check": "prompt_no_cjk:%s" % uid,
                       "result": "FAIL" if bad_cjk else "PASS",
                       "detail": "提示词含中文" if bad_cjk else "全英文"})
        bad_range = time_range.findall(prompt)
        checks.append({"check": "prompt_no_time_range:%s" % uid,
                       "result": "FAIL" if bad_range else "PASS",
                       "detail": "提示词含时间段写法：%s" % bad_range[:3] if bad_range
                       else "无时间段写法"})
        # **P4**：工作流里内嵌的提示词必须与登记的那一份**逐字相同**——
        # 生成链路吃的是工作流里的那份；两处不一致 = 产物与方案说的不是同一条提示词。
        wf_prompt = _prompt_of_workflow(wf)
        checks.append({"check": "prompt_workflow_match:%s" % uid,
                       "result": "PASS" if wf_prompt == prompt else "FAIL",
                       "detail": "工作流内嵌提示词与登记的提示词一致"
                       if wf_prompt == prompt else
                       "工作流内嵌提示词与登记的提示词不一致（%d vs %d 字符）"
                       % (len(wf_prompt), len(prompt))})
        checks.append({"check": "workflow_links:%s" % uid,
                       "result": "PASS" if (nodes and ids and len(set(ids)) == len(ids)
                                            and all(l[1] in ids and l[3] in ids
                                                    for l in links)) else "FAIL",
                       "detail": "%d 节点 / %d 连线" % (len(nodes), len(links))})
        models = []
        for n in nodes:
            for v in (n.get("widgets_values") or []):
                if isinstance(v, str) and v.endswith(".safetensors"):
                    models.append(v)
        missing_models = [m for m in models if m not in on_disk]
        checks.append({"check": "workflow_model_on_disk:%s" % uid,
                       "result": "PASS" if not missing_models else "FAIL",
                       "detail": "模型文件齐备" if not missing_models
                       else "缺模型：%s" % "、".join(missing_models)})
    return checks


def _resolve_recipe_version(params: dict) -> str:
    """本次 Run 用的**配方版本**。

    P3（D3/I3 闭环）：配方按版本引用——`Run.params.recipe_version_id` 指定的版本优先，
    否则用当前默认版本。版本里沉淀的是**真实运行验证过**的参数 / 提示词骨架 / 失败模式。
    """
    try:
        from . import recipe_versioning
        return recipe_versioning.resolve_for_params(params or {})
    except Exception:
        return RECIPE_VERSION


def _load_brief_for_plan(run: Run, params: dict) -> dict | None:
    """取本次 Run 要用的 N7 brief（若提供了 brief_path）。

    brief 是**创作侧**的输入（对标建模结果），与 breakdown（参考片事实）不同源；
    没有 brief 时返回 None —— 不得凭空造一个。
    """
    rel = params.get("brief_path") or ""
    if not rel:
        return None
    p = Path(settings.WORKSPACE_ROOT) / rel
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _invalidated_decisions(run, prev_plan_hash: str) -> list:
    """因改规格而失效的旧批准 id（PlanRevision 语义）。

    口径（v3 §8.9「旧批准」）：旧 plan 的 Decision **永久有效于旧 plan**，
    但不再驱动当前 Run。因此这里只是**列出**被本次改规格作废的记录 id，
    让「哪个批准被作废」可追溯——**不删除、不改写**任何 Decision 行。
    """
    if not prev_plan_hash:
        return []
    ids = []
    for d in Decision.objects.filter(
            gate__in=[Decision.Gate.N1, Decision.Gate.N2, Decision.Gate.N3],
            target_hash=prev_plan_hash):
        ids.append(d.id)
    return ids


def _build_plan(ctx, units, bindings, prompt_sha, workflow_sha, checks, constraints,
                prompt_meta: dict | None = None, prompt_slots: dict | None = None,
                prompt_provenance: dict | None = None) -> tuple:
    """组装 ExecutionPlan 草案（不可变执行事实；哈希排除自身）。

    **PlanRevision 语义（2026-11-22 建议③落地）**：
      · 改规格（当前是 `exclude_shots`，将来可扩展到交付规格/约束）
        **不是**在原计划上改，而是**新建一个 revision**：revision + 1，
        `supersedes_plan_sha256` 指向被取代的那一版；
      · 旧 plan 的 Decision **永久有效于旧 plan**（v3 §8.9），但**不再驱动当前 Run**；
      · 本次因改规格而失效的旧批准 id 记进 `invalidated_decision_ids`，
        让「哪个批准被作废」可追溯；
      · `revision_reason` / `changed_by` 记录**为什么改、谁改的**。

    **P4 · ③/④（2026-11-28）**：plan 里新增
      · `prompt_slots` —— **生成用槽位**（brief 覆盖 content_map 的同名槽位）；
      · `prompt_slots_source` / `prompt_slots_provenance` —— **可追溯**：
        这次提示词用的是 brief 的槽位还是原片的槽位，逐槽位说得清；
      · `prompt_source` / `source_type` / `llm_error` —— 提示词是 LLM 拓展的还是
        中性模板，片源类型是什么，依据是什么。
      `content_map` 原样保留（含 `content_map.slots`），可与 `prompt_slots` 对照。
    """
    from .schema_loader import canonical_hash, validate_schema
    run = ctx["run"]
    params = ctx["params"]
    progress = ctx["progress"]
    defn = ctx["defn"]
    src_prog = progress.get("R0") or {}
    r1 = progress.get("R1") or {}
    r2 = progress.get("R2") or {}
    unresolved = _unresolved_items(ctx, units, checks)

    # —— PlanRevision：上一版冻结方案（若存在）——
    prev_plan = _current_plan(run) or {}
    prev_hash = prev_plan.get("plan_sha256") or ""
    excluded = r2.get("excluded_shots") or []
    prev_excluded = prev_plan.get("excluded_shots") or []
    spec_changed = bool(prev_hash) and (
        list(excluded) != list(prev_excluded)
        or params.get("revision") is not None)
    revision = int(prev_plan.get("revision") or 1) + (1 if spec_changed else 0)
    invalidated = _invalidated_decisions(run, prev_hash) if spec_changed else []

    # —— **P4-09**：真绑定 vs 显式未绑定声明 ——
    # original 链的 O3 可能只产出「这个槽位明确不需要参考图」的结论
    # （`declaration == "explicit_unbound"`）。这类条目**不是绑定**：
    # 没有 asset_id、也没有 filename ⇒ 不能进 `reference_bindings`
    # （冻结闸要求每条绑定都追到可用资产），更不能进工作流（无 filename 会报错）。
    real_bindings = [b for b in (bindings or [])
                     if b.get("asset_id") and not b.get("declaration")]
    unbound_declarations = [b for b in (bindings or [])
                            if b.get("declaration") == "explicit_unbound"]

    # —— N7 brief 接入（P3：转换器 + 原创风险闸）——
    # 三个 ExecutionPlan 字段（source_brief_sha256 / brief_transformer_version /
    # brief_transform_report_sha256）此前是空的，正由这里填上；
    # 高风险 brief 未改写 → 进 unresolved → 冻结必被拒（v3 §7.2 铁律 5）。
    brief = _load_brief_for_plan(run, params)
    brief_fields = {}
    brief_unresolved = []
    if brief is not None:
        from . import creative_slots, original_risk
        brief_fields = creative_slots.brief_plan_fields(
            brief, brief_path=str(params.get("brief_path") or ""))
        brief_unresolved = original_risk.unresolved_items(brief)

    # —— P4 · ③：生成用槽位（brief 覆盖 content_map 的同名槽位）——
    # brief 槽位有可用内容 → 用 brief 的；缺失 / 占位 / 翻不出英文 → 回落
    # content_map 的事实值并标 `fallback_to_content_map`。
    # `content_map` 原样保留在 plan 里（原 `content_map.slots` 不动），
    # 便于对照「这次用的是 brief 还是原片」。
    from . import creative_slots as _creative_slots
    _cm_slots = (r2.get("content_map") or {}).get("slots") or {}
    _bf_slots = (brief_fields.get("brief_transform") or {}).get("slots") or {}
    if prompt_slots is None:
        prompt_slots, prompt_provenance = _creative_slots.merge_prompt_slots(
            _cm_slots, _bf_slots)
    elif prompt_provenance is None:
        _, prompt_provenance = _creative_slots.merge_prompt_slots(_cm_slots, _bf_slots)
    prompt_slots_source = _creative_slots.prompt_slots_source(prompt_slots)
    _pmeta = prompt_meta or {}

    plan = {
        "schema": "video/execution-plan/1",
        "pipeline": defn.get("pipeline_key") or R_CHAIN_KEY,
        "pipeline_definition_sha256": pipeline_definition.definition_sha256(defn),
        "revision": revision,
        "supersedes_plan_sha256": prev_hash if spec_changed else (
            params.get("supersedes_plan_sha256")),
        "revision_reason": (params.get("revision_reason") or
                           ("改规格：排除镜次 %s" % excluded if spec_changed else None)),
        "changed_by": params.get("changed_by") or params.get("operator") or None,
        "excluded_shots": excluded,
        "invalidated_decision_ids": invalidated,
        "recipe_version": _resolve_recipe_version(params),
        # —— **P4-09 · 来源标识的受控替换** ——
        # remake 链：`source_sha256` = **源视频文件**的 sha256（R0 产出）。
        # original 链：没有源视频 —— 来源是 **ShotPackage**，
        #   它的内容标识就是 `shot_set_hash`（64 hex）。
        # 这不是「拿别的东西冒充」：字段语义是「本次执行的来源内容标识」，
        # 两条链的来源物不同，标识自然取自各自的来源。
        "source_sha256": (src_prog.get("source_sha256")
                          or _original_source_sha256(ctx)
                          or ""),
        "breakdown_artifact_version_id": None,
        "breakdown_sha256": r1.get("breakdown_sha256"),
        "review_apply_sha256": _review_apply_hash(r1),
        "source_brief_sha256": brief_fields.get("source_brief_sha256"),
        "brief_transformer_version": brief_fields.get("brief_transformer_version"),
        "brief_transform_report_sha256": brief_fields.get("brief_transform_report_sha256"),
        # **创作语义映射本体**（N7 brief → 创作槽位）——
        # 此前只写了上面三个**哈希字段**，映射内容（槽位清单 / 缺失项 / 覆盖详情）
        # 没进 plan → 「R4 产出创作语义映射」在产物里看不到（用户实测发现）。
        "brief_transform": brief_fields.get("brief_transform"),
        # —— P4 · ③：生成用槽位（brief 覆盖 content_map）+ 可追溯出处 ——
        "prompt_slots": prompt_slots,
        "prompt_slots_source": prompt_slots_source,
        "prompt_slots_provenance": prompt_provenance,
        # —— P4 · ④：提示词来源 / 片源类型 / LLM 失败原因 ——
        "prompt_source": _pmeta.get("prompt_source") or "template_fallback",
        "source_type": _pmeta.get("source_type") or "unknown",
        "source_type_evidence": _pmeta.get("source_type_evidence") or [],
        "source_type_scores": _pmeta.get("source_type_scores") or {},
        "source_type_confidence": _pmeta.get("source_type_confidence"),
        "source_type_rules_version": _pmeta.get("source_type_rules_version"),
        "llm_error": _pmeta.get("llm_error"),
        "llm_attempted": bool(_pmeta.get("llm_attempted")),
        "llm_model": _pmeta.get("llm_model"),
        "content_map_sha256": canonical_hash(r2.get("content_map") or {}),
        "planning_response_sha256": None,
        "constraints_sha256": r2.get("constraints_sha256") or "",
        "capability_probe_sha256": _probe_sha(),
        "intent_sha256": None,
        "delivery_sha256": canonical_hash(constraints.get("delivery") or {}),
        "rights_egress_sha256": None,
        "audio_mode": "original",
        "assembly_policy_sha256": None,
        "cost_estimate_sha256": canonical_hash(r2.get("cost_estimate") or {}),
        "verification_report_sha256": canonical_hash(checks),
        "units": units,
        # —— **P4-09**：绑定与「显式未绑定声明」**分开记** ——
        # `reference_bindings` 只放**真绑定**（有 asset_id，冻结闸要逐条追到可用资产）；
        # 「这个槽位明确不需要参考图」的声明另记 `unbound_declarations`。
        # 混在一起会让冻结闸把声明当成「追不到资产的绑定」而误拒。
        "reference_bindings": real_bindings,
        "unbound_declarations": unbound_declarations,
        "prompt_sha256_by_unit": prompt_sha,
        "workflow_sha256_by_unit": workflow_sha,
        "final_payload_sha256_by_unit": {},
        "unresolved": unresolved + brief_unresolved,
        # —— 附加信息（schema 允许 additionalProperties）——
        "content_map": r2.get("content_map") or {},
        "cost_estimate": r2.get("cost_estimate") or {},
        "excluded_shots": r2.get("excluded_shots") or [],
        "assets": [{"asset_id": b.get("asset_id"), "slot": b.get("slot"),
                    "content_sha256": b.get("content_sha256"),
                    "views_used": b.get("views_used") or []} for b in real_bindings],
        # —— 单元级参考图（2026-11-30）：每个单元用了哪张帧 ——
        # 「所有单元共用同两张参考图」曾让复刻失去意义；这里让方案本身
        # 逐单元记录参考图，便于复算与追责。
        "unit_assets": [{"unit": u.get("id"), "slot": rb.get("slot"),
                         "asset_id": rb.get("asset_id"),
                         "content_sha256": rb.get("content_sha256"),
                         "filename": rb.get("filename"),
                         "asset_path": rb.get("asset_path"),
                         "timestamp_s": (rb.get("ref_frame") or {}).get("timestamp_s"),
                         "shot": (rb.get("ref_frame") or {}).get("shot")}
                        for u in units
                        for rb in (u.get("reference_bindings") or [])],
        "run_id": run.id,
    }
    plan["plan_sha256"] = canonical_hash(plan)
    validate_schema("execution_plan", plan)
    run_dir = _run_dir(run)
    run_dir.mkdir(parents=True, exist_ok=True)
    # **路径带 revision + 内容哈希**（2026-11-28 修复）：
    # 此前固定写 `execution_plan.json`，`_register_artifact` 按 (run,type,path)
    # 去重 → R4 重跑只是 **update** 旧 artifact（id 不变）；而 brief-transform
    # 的 `_p3_write_plan_revision` 写 `execution_plan_r{N}.json` 会**新建**
    # artifact（id 更大）→ `_current_plan` 按 -id 取到**旧的** brief-transform
    # 产物，R4 刚写的新 plan（含 prompt_slots）被盖住。
    # 现在：内容变 → 路径变 → 新 artifact（id 最大）→ `_current_plan` 取到最新。
    plan_path = run_dir / ("execution_plan_r%d_%s.json"
                           % (revision, plan["plan_sha256"][:8]))
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    # latest 副本（人看 / 文档引用 `execution_plan.json` 的路径不变）
    (run_dir / "execution_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    return plan, plan_path


def _probe_sha() -> str | None:
    p = Path(settings.WORKSPACE_ROOT) / "out" / "capability_probe.json"
    if not p.is_file():
        return None
    return asset_registry.file_sha256(p)


def _review_apply_hash(r1: dict) -> str | None:
    """N1 复核留痕的哈希（批准记录不写回 plan，只留哈希引用）。"""
    sha = r1.get("breakdown_sha256")
    if not sha:
        return None
    from .schema_loader import canonical_hash
    rows = _decisions_for("N1", sha)
    if not rows:
        return None
    return canonical_hash([{"gate": d.gate, "verdict": d.verdict, "target_hash": d.target_hash,
                            "evidence": d.review_evidence or {}} for d in rows])


def _unresolved_items(ctx, units, checks) -> list:
    """未决项（fail-closed）：非空即不得冻结。"""
    items = []
    progress = ctx["progress"]
    r1 = progress.get("R1") or {}
    r2 = progress.get("R2") or {}
    # ① needs_review 槽位：必须有人工复核才消解
    # **2026-11-28 修正（真实事故）**：此前用 `_approved("N1", breakdown_sha256)`
    # 判定——但 N1 批的是**拆解结果（breakdown）**，而槽位内容抽象是 **R2**
    # 产出物。N1 一批准，R2 的槽位兜底问题就被「顺带消解」了 → 无内容可查
    # 的槽位一路带进提示词，生成与任务无关的成片（实测 Run#118）。
    #
    # 修正：**按闸门绑定正确的对象**——
    #   · 槽位（内容抽象）→ 归 **N2**（单元与槽位确认，审的是 plan）；
    #   · N1 批 breakdown，只管拆解本身的复核。
    # 判定用 plan 的哈希（N2 的 target_hash）——R4 之后才有 plan，
    # 因此 N2 未发生时一律视为「未复核」。
    slots = ((r2.get("content_map") or {}).get("slots") or {})
    # **只拦「进入提示词」的槽位**（2026-11-28 修正）：
    #   · subject / wardrobe / setting / palette → 槽位内容会**逐字进入提示词**，
    #     未命中映射表时是**占位内容**（不是真实内容），必须人工确认；
    #   · text_overlay / audio_motif / props / time_of_day → **不进提示词**
    #     （字幕原样保留是设计如此；音频母题本就难从 VLM 描述可靠抽取），
    #     它们未识别不代表内容错误，拦下来只会让方案永远冻不了。
    PROMPT_SLOTS = ("subject", "wardrobe", "setting", "palette")
    need = [k for k in PROMPT_SLOTS if (slots.get(k) or {}).get("needs_review")]
    if need:
        plan_hash = (progress.get("R4") or {}).get("draft_plan_sha256") or ""
        approved = bool(plan_hash) and _approved("N2", plan_hash)
        if not approved:
            for k in need:
                items.append({"code": "needs_review_slot", "severity": "error",
                              "detail": ("槽位 %s 需人工确认（内容抽象未命中映射表，"
                                         "该槽位内容当前是**占位**而非真实内容）" % k)})
    # ② 无解单元：最小不可满足集
    for bad in (r2.get("infeasible_units") or []):
        for reason in (bad.get("reasons") or []):
            items.append({"code": reason.get("code") or "unit_infeasible",
                          "severity": "error",
                          "detail": "单元 %s：%s" % (bad.get("unit"), reason.get("detail"))})
    # ③ 契约校验失败
    for c in checks:
        if c.get("result") != "PASS":
            items.append({"code": "contract_check_failed", "severity": "error",
                          "detail": "%s：%s" % (c.get("check"), c.get("detail"))})
    return items


# ------------------------------------------------------------------ 守卫链
def _service_needs(node_key: str, ctx: dict) -> list:
    """本节点此刻真正需要的外部服务（定义给上限，输入决定实际）。"""
    defn = ctx["defn"]
    node = pipeline_definition.node_by_key(defn, node_key)
    needs = list(node.get("requires_services") or [])
    params = ctx["params"]
    if node_key == "R1":
        # 既有拆解 → 只用配方包（rea_venv）；从零拆解才需要 VLM
        rel = params.get("breakdown_path") or ""
        if rel and _abs(rel).is_file():
            needs = [s for s in needs if s != "vlm"]
    if node_key == "R0":
        needs = []
    return needs


def _check_services(needs: list) -> dict:
    from . import service_registry
    return service_registry.require(needs)


def _prepare_node(node: NodeTask) -> tuple[str, dict]:
    """把节点推进到可启动状态。返回 (状态, 附加信息)。"""
    S = NodeTask.Status
    if node.status == S.DONE:
        return "done", {"detail": "节点已完成（幂等）"}
    if node.status == S.AWAIT_HUMAN:
        return "await_human", {"detail": "节点待人工批准（批准后自动推进）"}
    if node.status == S.COOLDOWN:
        statemachine.check_thaw(node)
    if node.status == S.BLOCKED:
        statemachine.transition(node, "resolved")
    elif node.status == S.FAILED:
        statemachine.transition(node, "rerun")
    elif node.status == S.RUNNING:
        latest = ExecutionAttempt.objects.filter(node=node).order_by("-id").first()
        if latest is not None and latest.state in remake_runner.TERMINAL_STATES:
            statemachine.transition(node, "error", reason_code="rerun_requested",
                                    reason_text="重新执行")
            statemachine.transition(node, "rerun")
        else:
            return "running", {"detail": "节点正在执行中"}
    if node.status != S.PENDING:
        return "not_ready", {"detail": "当前状态 %s 不可启动" % node.status}
    return "ready", {}


# ------------------------------------------------------------------ 端点
def _run_payload(run: Run) -> dict:
    from . import run_labels
    return {
        "id": run.id,
        "stage": run.stage,
        "status": run.status,
        "current_node": run.current_node,
        "params": run.params,
        "pipeline_key": run.pipeline_key,
        "pipeline_version": run.pipeline_version,
        # 展示编号（统一口径：复刻·作品名#id）——前端不自己拼
        "display_name": run_labels.display_name(run),
        "track": run_labels.track_of(run),
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "updated_at": run.updated_at.isoformat() if run.updated_at else None,
    }


def _get_remake_run(run_id) -> Run:
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        raise NodeBlocked("not_a_remake_run", "Run#%d 不是 R 链 Run（无 pipeline_key）" % run.id)
    return run


def _definition_of(run: Run) -> dict:
    return run.definition_snapshot or {}


def _node_review_summary(node: NodeTask) -> dict:
    """该节点的「待处理事项」摘要（**后端算，前端只呈现**）。

    用途（2026-11-27）：节点卡上要能一眼看出「这个节点还有什么要我处理」，
    以及**是否值得点开**。已提交且无待办的节点 → `pending=false` → 前端**不再常驻展示**表单。

    ⚠️ **口径要点**（2026-11-27 实测澄清）：
    `review.need_review` / `slots.need_review` 是**逐项低置信标记**
    （「这一镜/这一槽位机器拿不准，**建议**人看一眼」），**不是「还没人处理」**。
    例如 Run#118 的 R1：N1 已批准、节点 DONE，但复核包里仍有 20 镜标着
    「置信度低」——那是**给复刻质量看的提示**，不是待办。

    **真正的待办**只有两类：
      ① 节点**停在自己的闸门上**（AWAIT_HUMAN）→ 等人的决策；
      ② 存在**硬阻断**（BLOCKED / FAILED，或有无解单元）→ 需人先解决。
    其余（已批准的闸门 + 已完成的节点）→ `pending=false` → **不常驻展示表单**。
    """
    prog = node.progress or {}
    packet = prog.get("review_packet") or []
    need_shots = sum(1 for s in packet if s.get("needs_review"))
    cm = prog.get("content_map") or {}
    slots = cm.get("slots") or {}
    need_slots = sum(1 for v in slots.values() if (v or {}).get("needs_review"))
    units = prog.get("units") or []
    infeasible = prog.get("infeasible_units") or []
    gates = node_gates(_definition_of(node.run), node.node_key)
    at_gate = node.status == NodeTask.Status.AWAIT_HUMAN
    blocked = node.status in (NodeTask.Status.BLOCKED, NodeTask.Status.FAILED)
    return {
        "review": {"total": len(packet), "need_review": need_shots},
        "slots": {"total": len(slots), "need_review": need_slots},
        "units": {"total": len(units), "infeasible": len(infeasible)},
        "gate": gates[0] if gates else "",
        "at_gate": at_gate,
        "blocked": blocked,
        # **还有没有要人处理的事**（前端据此决定要不要常驻/是否值得弹层）
        "pending": bool(at_gate or blocked or infeasible),
    }


def _node_view(run: Run, defn: dict, node: NodeTask) -> dict:
    node_def = pipeline_definition.node_by_key(defn, node.node_key)
    gates = node_gates(defn, node.node_key)
    prog = node.progress or {}
    return {
        "node_key": node.node_key,
        "id": node.id,
        "title": node_def.get("title") or node.node_key,
        "stage": node_def.get("stage") or "",
        "adapter": node.adapter,
        "status": node.status,
        "attended": node.attended,
        "gates": gates,
        "depends_on": list(node_def.get("depends_on") or []),
        "reason_code": node.reason_code,
        "reason_text": node.reason_text,
        "hint": prog.get("hint") or "",
        "gate_target_hash": prog.get("gate_target_hash") or "",
        "progress": {k: v for k, v in prog.items()
                     if k not in ("review_packet", "content_map", "units")},
        "review_packet": prog.get("review_packet") or [],
        "content_map": prog.get("content_map") or {},
        "units": prog.get("units") or [],
        "infeasible_units": prog.get("infeasible_units") or [],
        "reference_bindings": prog.get("reference_bindings") or [],
        "started_at": node.started_at.isoformat() if node.started_at else None,
        "finished_at": node.finished_at.isoformat() if node.finished_at else None,
        # **下一步**（2026-11-27）：后端判定「下一个该谁做、为什么」。
        # 「提交 N1 后不知道该干嘛」→ 每个节点视图都自带出口。
        "next_action": next_action_for(run, node),
        # **待处理事项摘要**（2026-11-27）：前端据此决定「要不要常驻展示 / 值不值得弹层」。
        "review_summary": _node_review_summary(node),
    }


def _nearby_brief_paths(brief_rel: str, limit: int = 5) -> list:
    """磁盘上**同名文件但目录不同**的真实路径（帮人选对）。

    场景：路径里的批次目录名打错一个字（「马尔芬」vs「马尔芙」）——
    文件名一样、目录名不同。按文件名在 `output/cards/` 下反查。
    """
    name = Path(brief_rel).name
    if not name:
        return []
    root = Path(settings.WORKSPACE_ROOT) / "output" / "cards"
    out = []
    try:
        for d in sorted(root.iterdir()):
            if not d.is_dir():
                continue
            f = d / name
            if f.is_file():
                out.append(str(f.relative_to(Path(settings.WORKSPACE_ROOT))).replace("\\", "/"))
            if len(out) >= limit:
                break
    except OSError:
        return []
    return out


def _abs(rel: str) -> Path:
    """工作区相对路径 → 绝对路径。"""
    p = Path(rel)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / rel


@api_view(["POST"])
def remake_create(request):
    """建 R 链 Run：按 pipeline 定义动态建节点（不动旧采集入口）。"""
    data = request.data or {}
    pipeline_key = data.get("pipeline_key") or R_CHAIN_KEY
    try:
        defn = pipeline_definition.load(pipeline_key)
    except pipeline_definition.PipelineDefinitionError as exc:
        return Response({"reason_code": exc.code, "detail": exc.detail or str(exc),
                         "blocked": True}, status=status.HTTP_400_BAD_REQUEST)

    params = data.get("params") or {}
    if not isinstance(params, dict):
        # 表单提交时 params 可能是字符串（JSON 文本）——能解析就解析，不能就报 400
        try:
            params = json.loads(params) if isinstance(params, str) else {}
        except (TypeError, ValueError):
            return Response({"reason_code": "params_invalid", "blocked": True,
                             "detail": "params 必须是对象（或 JSON 文本）"},
                            status=status.HTTP_400_BAD_REQUEST)
    if not isinstance(params, dict):
        return Response({"reason_code": "params_invalid", "blocked": True,
                         "detail": "params 必须是对象"},
                        status=status.HTTP_400_BAD_REQUEST)
    if not params.get("source_path"):
        return Response({"reason_code": "source_missing", "blocked": True,
                         "detail": "params.source_path 必填（R 链从既有素材起步）"},
                        status=status.HTTP_400_BAD_REQUEST)
    # **brief_path 存在性校验（2026-11-28 修复）**：
    # 此前不校验 → 手填路径打错一个字（如「马尔芬」vs「马尔芙」）也能建 Run，
    # 错误一路带到 R4 才暴露成「brief_missing」，而那时已经跑完 R0–R3。
    # 现在**建 Run 时就拒**，并给出磁盘上真实存在的候选路径（若有）。
    brief_rel = str(params.get("brief_path") or "").strip()
    if brief_rel:
        bp = _abs(brief_rel)
        if not bp.is_file():
            cands = _nearby_brief_paths(brief_rel)
            return Response({
                "reason_code": "brief_missing", "blocked": True,
                "detail": "brief 文件不存在：%s" % bp,
                "brief_path": brief_rel,
                "candidates": cands,
                "hint": ("brief 路径不存在。%s"
                         % ("磁盘上疑似的目标：%s" % "、".join(cands) if cands
                            else "请从候选下拉选择，或核对 output/cards/ 下的批次目录名")),
            }, status=status.HTTP_400_BAD_REQUEST)

    # **同源视频拆解复用（2026-12-01）**：
    # 编排只在 `params.breakdown_path` 非空时跳过拆解（见 remake_orchestration），
    # 所以**每次新建 Run 都会触发一次全量拆解**。实测事故：同一个 32 分钟视频
    # 被反复发起 18 次 → 18 次全量拆解并发跑 → CPU 100%、内存 +10GB、
    # 机器持续升温（2026-12-01 定位）。
    #
    # 这里在**建 Run 时**就查一次：同一源视频（按**文件内容 sha256** 认同，不看路径）
    # 若已有**成功**的拆解产物，直接回填 `breakdown_path` → 编排跳过拆解直进 R1。
    # 复用的是**同一份事实**（同一段字节的拆解结果），不是「拿别人的东西冒充」。
    reused = _reuse_existing_breakdown(params)
    if reused:
        params["breakdown_path"] = reused["breakdown_path"]
        params["breakdown_reused_from_run"] = reused["run_id"]

    run = Run.objects.create(
        stage="P1", status=Run.Status.RUNNING, params=params,
        pipeline_key=defn.get("pipeline_key") or pipeline_key,
        pipeline_version=int(defn.get("version") or 1),
        definition_snapshot=defn)
    for n in defn.get("nodes") or []:
        NodeTask.objects.create(run=run, node_key=n["key"], adapter=n.get("adapter") or "",
                                attended=bool(n.get("gates")),
                                status=NodeTask.Status.PENDING)
    run.current_node = (defn.get("nodes") or [{}])[0].get("key", "")
    run.save(update_fields=["current_node", "updated_at"])
    return Response({
        "run": _run_payload(run),
        "pipeline": _pipeline_view(defn),
        "nodes": [_node_view(run, defn, n) for n in run.nodes.all()],
    }, status=status.HTTP_201_CREATED)


def _pipeline_view(defn: dict) -> dict:
    return {
        "key": defn.get("pipeline_key"),
        "version": defn.get("version"),
        "title": defn.get("title"),
        "description": defn.get("description"),
        "definition_sha256": pipeline_definition.definition_sha256(defn),
        "required_services": list(defn.get("required_services") or []),
        "gates": pipeline_definition.gates(defn),
        "human_gates": [g.get("gate") for g in pipeline_definition.human_gates(defn)],
        "machine_gates": [g.get("gate") for g in pipeline_definition.machine_gates(defn)],
        "decision_budget": pipeline_definition.decision_budget(defn),
        "stages": [{"key": n.get("key"), "title": n.get("title"), "stage": n.get("stage"),
                    "adapter": n.get("adapter"), "gates": n.get("gates") or [],
                    "requires_services": n.get("requires_services") or []}
                   for n in (defn.get("nodes") or [])],
    }


@api_view(["GET"])
def remake_status(request, run_id):
    """R 链状态：节点 + Attempt + 当前 plan 摘要 + 闸门批准情况。"""
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    _sync_gate_nodes(run)
    # 方案 A：编排激活后，状态轮询做幂等续跑（worker 完成回调之外的兜底）。
    # 没有编排态的 Run 完全不受影响（零回归）。
    from . import remake_orchestration
    if (run.orchestration or {}).get("state") in remake_orchestration.ACTIVE_STATES:
        remake_orchestration.advance(run)
        run.refresh_from_db(fields=["orchestration", "params"])
    defn = _definition_of(run)
    plan = _current_plan(run)
    attempts = [remake_runner.status(a) for a in
                ExecutionAttempt.objects.filter(run=run).order_by("-id")[:50]]
    own = list(Asset.objects.filter(run=run))
    bound_ids = {rb.get("asset_id") for rb in ((plan or {}).get("reference_bindings") or [])}
    bound = [Asset.objects.filter(asset_id=aid).first() for aid in bound_ids if aid]
    seen = set()
    assets = []
    for a in own + [b for b in bound if b is not None]:
        if a is None or a.asset_id in seen:
            continue
        seen.add(a.asset_id)
        assets.append(asset_registry.view(a))
    # 完成度快照：后端算，前端只呈现（replaced_share=0.0 绝不会被显示为「已完成」）
    r5_progress = {}
    r5_node = run.nodes.filter(node_key="R5").first()
    if r5_node is not None:
        r5_progress = r5_node.progress or {}
    try:
        from . import remake_r6 as _r6
        completion = _r6.completion_snapshot(
            run, plan, _r6.collect_sample_units(r5_progress))
    except ImportError:
        completion = {"available": False,
                      "reason_code": "r6_module_unavailable",
                      "detail": "R6 实现（core/remake_r6.py）尚不可用"}
    return Response({
        "run": _run_payload(run),
        "pipeline": _pipeline_view(defn),
        "nodes": [_node_view(run, defn, n) for n in run.nodes.all()],
        "orchestration": remake_orchestration.progress(run),
        "attempts": attempts,
        "gates": _gate_status(run),
        "completion": completion,
        "plan": {"available": bool(plan),
                 "state": (plan or {}).get("__state__", "none"),
                 "plan_sha256": (plan or {}).get("plan_sha256"),
                 "revision": (plan or {}).get("revision"),
                 "reference_bindings": (plan or {}).get("reference_bindings") or [],
                 "unresolved": (plan or {}).get("unresolved") or [],
                 "units": (plan or {}).get("units") or []},
        "assets": assets,
    })


def next_action_for(run: Run, node: NodeTask) -> dict:
    """给「人刚做完一个决策」的下一步指引（**后端判定，前端只呈现**）。

    背景（2026-11-27）：用户点「提交 N1 复核」后，节点状态不变、界面也没有任何
    「接下来做什么」的提示 → **提交完不知道该干嘛**。本函数把下一步说清楚：
    下一个该启动的节点、它卡在什么闸门、以及为什么。

    口径纪律：
    - **不替人决策**：只说「下一个该谁做」，不说「该不该做」；
    - **事实来自库**：节点状态、闸门、原因码都是既有的真实状态；
    - 返回结构固定，前端只做文案渲染。

    **「下一节点」的取法**：沿 R 链定义顺序（R0→R8）找**本节点之后**的第一个节点；
    它与「本节点是否 DONE」无关——本节点还没做完时，指引说的是
    「本节点该做什么」，本节点做完后说的是「下一个是谁」。
    """
    defn = _definition_of(run)
    order = [n.get("key") for n in (defn.get("nodes") or [])]
    idx = order.index(node.node_key) if node.node_key in order else -1
    nxt_key = order[idx + 1] if 0 <= idx < len(order) - 1 else ""
    nxt = run.nodes.filter(node_key=nxt_key).first() if nxt_key else None

    def _point_to_next():
        """指向下一个节点（含它的出口说明）。"""
        if nxt is None:
            return {"next_node": "", "next_title": "", "next_gate": "",
                    "next_hint": "已是最后一个节点", "action": "done"}
        gate = (node_gates(defn, nxt_key) or [])
        nxt_def = pipeline_definition.node_by_key(defn, nxt_key) or {}
        return {
            "next_node": nxt_key,
            "next_title": nxt_def.get("title") or nxt_key,
            "next_gate": gate[0] if gate else "",
            "next_hint": _next_node_hint(run, nxt, defn),
            "action": "start_next_node",
        }

    if node.status == NodeTask.Status.DONE:
        return _point_to_next()
    if node.status == NodeTask.Status.FAILED:
        return {"next_node": node.node_key, "next_title": "", "next_gate": "",
                "next_hint": node.reason_text or "该节点被驳回，需修正后重跑",
                "action": "fix_and_rerun"}
    if node.status == NodeTask.Status.RUNNING:
        return {"next_node": node.node_key, "next_title": "", "next_gate": "",
                "next_hint": "节点正在执行中，稍后刷新查看", "action": "wait"}
    if node.status == NodeTask.Status.AWAIT_HUMAN:
        # 节点停在人工闸门上 → 明确说「等哪个闸门的决策」，而不是笼统的「等决策」
        gates = node_gates(defn, node.node_key)
        gate = gates[0] if gates else ""
        return {"next_node": node.node_key, "next_title": "", "next_gate": gate,
                "next_hint": ("待人工闸门 %s 决策（在下方复核表单给出结论）" % gate
                              if gate else "等待人工决策被记录"),
                "action": "wait"}
    if node.status == NodeTask.Status.BLOCKED:
        return {"next_node": node.node_key, "next_title": "", "next_gate": "",
                "next_hint": "已阻断：%s（%s）" % (node.reason_code or "",
                                          node.reason_text or "需先解除阻断"),
                "action": "fix_blocked"}
    # PENDING：本节点自己还没做 → 指引说「本节点要做什么」，
    # 同时**带上下一个节点**（前端可据此给出出口文案）。
    out = {"next_node": node.node_key, "next_title": "", "next_gate": "",
           "next_hint": _node_own_hint(node.node_key, defn), "action": "start_this_node"}
    if nxt is not None:
        out["after_node"] = nxt_key
        out["after_hint"] = _next_node_hint(run, nxt, defn)
    return out


def _node_own_hint(node_key: str, defn: dict) -> str:
    """本节点（PENDING）该做什么（人话）。"""
    if node_key == "R4":
        return "定稿：需先完成「N7 brief → 创作槽位」转换"\
               "（brief 缺 originality_guard 时冻结会被拒）"
    if node_key == "R3":
        return "绑定资产到槽位（无 asset_id 不许开机）"
    if node_key == "R2":
        return "求解：单元划分与成本档"
    gate = node_gates(defn, node_key)
    if gate:
        return "启动后停在 %s 人工闸门等人决策" % gate[0]
    return "启动该节点"


def _next_node_hint(run: Run, nxt: NodeTask, defn: dict) -> str:
    """下一个节点该做什么（人话）。**只说事实与出口，不替人决定**。"""
    gate = node_gates(defn, nxt.node_key)
    if nxt.status == NodeTask.Status.DONE:
        return "已完成"
    if nxt.status == NodeTask.Status.AWAIT_HUMAN:
        return "待人工闸门 %s 决策" % (gate[0] if gate else "")
    if nxt.status == NodeTask.Status.BLOCKED:
        return "已阻断：%s（%s）" % (nxt.reason_code or "", nxt.reason_text or "")
    if nxt.status == NodeTask.Status.FAILED:
        return "失败：%s（%s）" % (nxt.reason_code or "", nxt.reason_text or "")
    if nxt.status == NodeTask.Status.RUNNING:
        return "执行中"
    if nxt.node_key == "R4":
        return ("定稿：需先完成「N7 brief → 创作槽位」转换"
                "（brief 缺 originality_guard 时冻结会被拒）")
    if gate:
        return "启动后停在 %s 人工闸门等人决策" % gate[0]
    return "启动该节点"


@api_view(["POST"])
def remake_orchestrate_start(request, run_id):
    """方案 A：建 Run 后一次点击内自动串 R0 → 拆解 → R1，停 N1。

    这是**后端编排**入口；守卫链、节点体、N1 人工闸门全部复用既有实现。
    """
    from . import remake_orchestration
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    force = bool((request.data or {}).get("force"))
    return Response(remake_orchestration.start(run, force=force))


@api_view(["GET"])
def remake_orchestrate_status(request, run_id):
    """方案 A 编排态（只读事实；节点状态仍是执行真相源）。"""
    from . import remake_orchestration
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    return Response(remake_orchestration.progress(run))


def _current_plan(run: Run) -> dict | None:
    art = (Artifact.objects.filter(run=run, type="plan").order_by("-id").first())
    if art is None:
        return None
    plan = dict((art.meta or {}).get("plan") or {})
    plan["__state__"] = "frozen" if art.status == Artifact.Status.OK else "draft"
    plan["__artifact_id__"] = art.id
    plan["__download_url__"] = "/api/artifacts/%d/download" % art.id
    return plan


def _start_node_impl(run, node_key, body: dict | None = None):
    """启动 R 链节点的纯实现（守卫链 → enqueue → 执行 → 写回）。

    方案 A（2026-11-26）把这段从 HTTP view 里抽出，供后端编排幂等复用——
    **守卫链与状态机完全不变**，编排不得绕过任何一条检查。

    `body`（可选，2026-11-29）：R5 的**单单元触发**入参 `{"units": ["G1"]}`。
    **不给 = 行为与从前完全一致**；给了 = 只入队这些单元，且**不写回 Run.params**。
    """
    _sync_gate_nodes(run)
    defn = _definition_of(run)
    node = run.nodes.filter(node_key=node_key).first()
    if node is None:
        return Response({"reason_code": "unknown_node", "blocked": True,
                         "detail": "节点 %s 不在本 Run 的定义里" % node_key},
                        status=status.HTTP_404_NOT_FOUND)

    state, info = _prepare_node(node)
    # R5「重新出片」（2026-11-30）：只有显式带 units 的单点请求可越过 DONE 幂等守卫。
    # 这里只放行继续走原有守卫链，**暂不迁移状态**；plan 冻结、服务、单元合法性
    # 全部通过后，入队前才执行 DONE --rerun--> PENDING，失败请求不会弄丢原 DONE。
    r5_done_unit_rerun = (
        node_key == "R5" and node.status == NodeTask.Status.DONE
        and isinstance(body, dict) and "units" in body and body.get("units") is not None
    )
    if state == "done" and r5_done_unit_rerun:
        state, info = "ready", {}
    if state != "ready":
        return Response({"started": False, "blocked": True, **info,
                         "reason_code": "node_not_ready",
                         "node": _node_view(run, defn, node)},
                        status=status.HTTP_409_CONFLICT)

    ctx = _node_ctx(run)
    # ① 前置节点
    for dep in pipeline_definition.depends_on(defn, node_key):
        prev = run.nodes.filter(node_key=dep).first()
        if prev is None or prev.status != NodeTask.Status.DONE:
            return _blocked(node, defn, run, "prev_not_done",
                            "前置节点 %s 未完成（当前 %s）"
                            % (dep, prev.status if prev else "缺失"))
    # ② 阶段范围
    if node_key in OUT_OF_SCOPE:
        return _blocked(node, defn, run, "stage_out_of_scope",
                        "%s：%s" % (node_key, OUT_OF_SCOPE[node_key]))
    # ③ 外部服务
    needs = _service_needs(node_key, ctx)
    if needs:
        chk = _check_services(needs)
        if not chk.get("ok"):
            return _blocked(node, defn, run, "service_unavailable",
                            "节点 %s 需要 %s" % (node_key, "、".join(needs)),
                            extra={"blocked_by": chk.get("blocked_by") or []})
    # ④ 输入就绪（节点自己的前置条件）
    try:
        _precheck(node_key, ctx)
    except NodeBlocked as exc:
        return _blocked(node, defn, run, exc.code, exc.detail, extra=exc.extra)

    # ⑤ 起跑：状态机 → 入队（幂等）→ worker 取件 → 执行 → 写回
    plan_hash = _plan_hash(run, defn)
    if node_key == "R5":
        # **R5 是长任务**（本地 ComfyUI 单单元 15–25 分钟，staging 就要 3–8 分钟）。
        # Lead 口径（2026-11-22）：R5 **只经由常驻 worker 执行**——
        # HTTP 端点只负责「入队 + 返回 job_key + 立即 202」，
        # **绝不在请求里同步出片**（那会把连接挂死 20 分钟，前端也拿不到进度）。
        # 前端轮询 `GET /api/runs/{id}/remake/samples` 看排队与执行事实。
        #
        # **一个单元 = 一个 job**（一个 Attempt = 一次外部提交）：
        # 单元串行由「worker 一次只领一个作业」天然保证（单 GPU 不并发）。
        from . import comfyui_runner
        plan = _current_plan(run) or {}
        # —— **可选的 `units`**（2026-11-29）：单单元触发（画布表格里点「生成视频」）。
        #   · 给了 → 只入队这些单元；
        #   · 不给 → 走 `params.sample_units` 的既有过滤（行为与从前逐字一致）。
        # **一次性调用不写回 Run.params** —— 那是 Run 级状态，
        # 一次点击不该污染它（否则下次「整批生成」会被这次的单点影响）。
        try:
            requested = _r5_requested_units(body)
        except NodeBlocked as exc:
            return Response({"started": False, "blocked": True,
                             "reason_code": exc.code, "detail": exc.detail,
                             "reason_text": exc.detail},
                            status=status.HTTP_400_BAD_REQUEST)
        if requested is None:
            units = _r5_selected_units(plan, ctx.get("params") or {})
        else:
            known = {str(u.get("id")) for u in (plan.get("units") or [])}
            missing = [u for u in requested if u not in known]
            if missing:
                return Response({
                    "started": False, "blocked": True,
                    "reason_code": "unit_not_in_plan",
                    "detail": "方案里没有单元 %s" % "、".join(missing),
                    "reason_text": "方案里没有单元 %s" % "、".join(missing),
                    "missing_units": missing,
                }, status=status.HTTP_400_BAD_REQUEST)
            wanted_set = set(requested)
            units = [u for u in (plan.get("units") or [])
                     if str(u.get("id")) in wanted_set]
        if not units:
            return _blocked(node, defn, run, "units_missing", "没有要执行的样片单元")
        if node.status == NodeTask.Status.DONE and requested is not None:
            # 单点是「追加新一轮」，不是 R5 整批重做：状态机只改节点状态，
            # 下面的 progress 合并会保留 sample_units / 旧样片与既有 queue 映射。
            statemachine.transition(node, "rerun", reason_text="R5 单单元重新出片")
        jobs = []
        units_by_job = {}
        # **attempt_no 必须由「单元在方案里的位置」决定**（而不是「在本次选中列表里的位置」）：
        # 单单元触发时选中列表长度恒为 1 → 位置恒为 0 → 两个不同单元会拿到**同一个**
        # attempt_no → 同一个 job_key → 第二个单元的作业被幂等吞掉、永远跑不到。
        # 改成方案内位置后：(a) 每个单元的 job_key 天然不同；
        # (b) `_r5_unit_for_attempt` 的 attempt_no 兜底反查也回到正确的单元。
        plan_index = {str(u.get("id")): i
                      for i, u in enumerate(plan.get("units") or [])}
        for idx, unit in enumerate(units):
            unit_id = str(unit.get("id"))
            # 重跑轮次：该单元已跑过几次（失败后再点「开始」要用新的 attempt_no，
            # 否则 job_key 相同 → 作业不会被重新派发）
            done_rounds = ExecutionAttempt.objects.filter(
                run=run, node_key="R5").filter(heal__unit=unit_id).count()
            attempt_no = plan_index.get(unit_id, idx) + 1 + 100 * done_rounds
            enq = remake_runner.enqueue(run=run, node_key="R5", plan_hash=plan_hash,
                                        attempt_no=attempt_no, node=node)
            units_by_job[enq.job_key] = unit_id
            jobs.append({"unit": unit_id, "attempt_no": attempt_no,
                         "job_key": enq.job_key, "created": enq.created,
                         "frames": unit.get("frames"),
                         "layout": unit.get("layout")})
        presence = comfyui_runner.worker_presence()
        # **队列映射累积**（2026-11-29）：单单元触发会多次入队，
        # 若整块覆盖 `units_by_job`，先前**还没被领走**的作业就失去
        # 「作业 → 单元」的映射，worker 只能按 attempt_no 兜底反查
        # （可能反查成别的单元）。故：旧的映射**保留**，新的叠加。
        prev_queue = (node.progress or {}).get("queue") or {}
        prev_by_job = dict(prev_queue.get("units_by_job") or {})
        prev_jobs = [j for j in (prev_queue.get("jobs") or []) if isinstance(j, dict)]
        prev_keys = {j.get("job_key") for j in prev_jobs}
        merged_jobs = prev_jobs + [j for j in jobs if j.get("job_key") not in prev_keys]
        merged_units = [str(u) for u in (prev_queue.get("units") or [])]
        for unit_id in units_by_job.values():
            if unit_id not in merged_units:
                merged_units.append(unit_id)
        node.progress = {**(node.progress or {}),
                         "queue": {"units": merged_units,
                                   "units_by_job": {**prev_by_job, **units_by_job},
                                   "jobs": merged_jobs,
                                   "checked_at": presence.get("checked_at")},
                         "hint": "已入队 %d 个单元，等待常驻 worker 领件（单单元 15–25 分钟）"
                                 % len(jobs)}
        node.save(update_fields=["progress", "updated_at"])
        return Response({
            "started": False, "queued": True, "accepted": True,
            "state": "QUEUED",
            "job_key": jobs[0]["job_key"],
            "jobs": jobs,
            # 本次入队的单元（一眼可见；jobs 里也逐条带 unit）
            "units": [str(u.get("id")) for u in units],
            "reason_code": "" if presence.get("worker_present") else "worker_required",
            "detail": ("已入队 %d 个单元，等 worker 领件执行（单单元 15–25 分钟）"
                       % len(jobs)
                       if presence.get("worker_present")
                       else "已入队 %d 个单元，但**没有常驻 worker 在跑** → 作业会一直排在 "
                            "outbox 里；请启动 `manage.py remake_worker` 后再观察进度"
                            % len(jobs)),
            "worker": presence,
            "poll_url": "/api/runs/%d/remake/samples" % run.id,
            "node": _node_view(run, defn, node),
        }, status=status.HTTP_202_ACCEPTED)
    statemachine.transition(node, "start_ok")
    # **重跑轮次**（2026-11-28 实测修复）：`attempt_no` 硬编码 1 时，若节点
    # 重跑且 plan 未变（如 R3 重跑时 R4 还没跑），job_key 与**旧作业**相同 →
    # `enqueue` 幂等命中已终态的旧 outbox → `claim_job` 抢不到（非 PENDING）→
    # 返回 409，但节点已在上一行被置 RUNNING → **卡死**（无 attempt 执行）。
    # 按「该节点已执行次数 + 1」递增 attempt_no → job_key 必新 → 正常派发。
    # 幂等性不受影响：重复 start 会被 `_prepare_node` 的状态守卫挡住
    # （RUNNING/DONE 不允许 start_ok），走不到这里。
    done_rounds = ExecutionAttempt.objects.filter(run=run, node_key=node_key).count()
    enq = remake_runner.enqueue(run=run, node_key=node_key, plan_hash=plan_hash,
                                attempt_no=1 + done_rounds, node=node)
    worker_id = "inline:run-%d:%s" % (run.id, node_key)
    attempt = remake_runner.claim_job(enq.job_key, worker_id)
    if attempt is None:
        # 红队 S3：**绝不回落全局 claim_next_job**。那会领走别的 Run 的作业，
        # 再把「本节点的执行结果」写到「别人的 attempt」上——别人的作业被标成功，
        # 而它的节点从未执行。领不到就是领不到 → 409。
        # 幂等命中（created=False）说明本作业已被领过：按 job_key 找回那个 attempt
        # 续跑（同一作业的续跑），而不是去抢别人的。
        if not enq.created:
            attempt = ExecutionAttempt.objects.filter(
                job_key=enq.job_key).order_by("id").first()
            if attempt is not None and attempt.state in (
                    ExecutionAttempt.State.SUCCEEDED,
                    ExecutionAttempt.State.FAILED,
                    ExecutionAttempt.State.RECONCILE_REQUIRED):
                attempt = None  # 已终态：不能重复执行
        if attempt is None:
            return Response({"started": False, "blocked": True, "reason_code": "job_not_claimed",
                             "detail": "本作业已被领取或已终态，未取到执行权（不抢占其他 Run 的作业）",
                             "job_key": enq.job_key,
                             "node": _node_view(run, defn, node)},
                            status=status.HTTP_409_CONFLICT)

    try:
        result = _execute(node_key, ctx)
    except NodeBlocked as exc:
        statemachine.transition(node, "error", reason_code=exc.code, reason_text=exc.detail[:500])
        remake_runner.commit(attempt, state=ExecutionAttempt.State.FAILED, error=exc.detail[:500])
        return _blocked(node, defn, run, exc.code, exc.detail, extra=exc.extra)

    progress = dict(node.progress or {})
    progress.update(result.get("progress") or {})
    if result.get("gate"):
        progress["gate_target_hash"] = result.get("gate_target_hash") or ""
    node.progress = progress
    node.save(update_fields=["progress", "updated_at"])

    if result.get("state") == "AWAIT_HUMAN":
        statemachine.transition(node, "need_human")
        # v3 §8.7：等待期释放租约、停止心跳写
        remake_runner.release_lease(attempt)
    else:
        statemachine.transition(node, "success")
        remake_runner.commit(attempt, state=ExecutionAttempt.State.SUCCEEDED)

    return Response({
        "started": True,
        "job_key": enq.job_key,
        "idempotent_reuse": not enq.created,
        "attempt": remake_runner.status(attempt),
        "node": _node_view(run, defn, node),
        "gate": result.get("gate"),
        "hint": progress.get("hint") or "",
    })


@api_view(["POST"])
def remake_start_node(request, run_id, node_key):
    """启动 R 链节点：守卫链 → enqueue（幂等）→ worker 取件 → 执行 → 写回。

    **R5 的可选入参**（2026-11-29）：`{"units": ["G1"]}` → 只入队这些单元
    （画布表格里点「生成视频」）。不给则走 `params.sample_units` 的既有过滤。
    """
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    return _start_node_impl(run, node_key, body=request.data or {})


def _blocked(node, defn, run, code, detail, extra=None):
    """守卫链不过：节点落 BLOCKED（带原因码），响应给出同一条原因码。"""
    if node.status == NodeTask.Status.PENDING:
        try:
            statemachine.transition(node, "start_fail", reason_code=code,
                                    reason_text=(detail or "")[:500])
        except statemachine.InvalidTransition:  # pragma: no cover - 状态已被并发改动
            pass
    payload = {"started": False, "blocked": True, "reason_code": code, "detail": detail,
               "reason_text": detail, "node": _node_view(run, defn, node)}
    if extra:
        payload.update(extra)
    return Response(payload, status=status.HTTP_409_CONFLICT)


def _precheck(node_key: str, ctx: dict) -> None:
    """节点自身的输入前置条件（不满足 → BLOCKED，不是 FAILED）。"""
    params = ctx["params"]
    progress = ctx["progress"]
    if node_key == "R0":
        src = params.get("source_path") or ""
        if not src:
            raise NodeBlocked("source_missing", "params.source_path 为空")
        if not _abs(src).is_file():
            raise NodeBlocked("source_file_missing", str(_abs(src)))
    elif node_key == "R1":
        rel = params.get("breakdown_path") or ""
        if not rel:
            raise NodeBlocked("breakdown_not_ready",
                              "未提供 breakdown_path → 需先产出拆解或指到既有拆解产物")
        if not _abs(rel).is_file():
            raise NodeBlocked("breakdown_missing", str(_abs(rel)))
        # 拆解必须带 VLM 逐镜描述（输入就绪判定 → BLOCKED，不是 FAILED）
        _assert_breakdown_has_vlm(rel)
    elif node_key == "R2":
        if not _constraints_path().is_file():
            raise NodeBlocked("constraints_missing", str(_constraints_path()))
    elif node_key == "R3":
        cm = (progress.get("R2") or {}).get("content_map") or {}
        if not cm:
            raise NodeBlocked("content_map_missing", "R2 未产出 content_map")
    elif node_key == "R4":
        units = (progress.get("R2") or {}).get("units") or []
        bindings = (progress.get("R3") or {}).get("reference_bindings") or []
        if not units:
            raise NodeBlocked("units_missing", "R2 未产出单元")
        if not bindings:
            raise NodeBlocked("bindings_missing", "R3 未产出参考图绑定")
    elif node_key == "R5":
        # 样片必须基于**已冻结**的方案（规格比对以 ExecutionPlan 为准）
        plan = _current_plan(ctx["run"])
        if plan is None:
            raise NodeBlocked("plan_not_ready", "尚无执行方案（先跑 R4 定稿）")
        if plan.get("__state__") != "frozen":
            raise NodeBlocked("plan_not_frozen",
                              "执行方案尚未冻结（冻结 = N3 批准落定）→ 不许开机")
        if not (plan.get("units") or []):
            raise NodeBlocked("units_missing", "方案里没有单元 → 无可执行样片")


def _execute(node_key: str, ctx: dict) -> dict:
    bodies = {"R0": _body_R0, "R1": _body_R1, "R2": _body_R2, "R3": _body_R3,
              "R4": _body_R4, "R5": _body_R5}
    if node_key == "R6":
        # R6（质检与许可硬阻断预检）由**另一条线**交付（`core/remake_r6.py`）。
        # 这里**惰性引用**：本模块不 import 它 —— 那个模块缺失或不完整时，
        # `remake_views` 仍可独立运行与测试（R0–R5 全部可用）。
        try:
            from . import remake_r6
        except ImportError:
            raise NodeBlocked("r6_module_unavailable",
                              "R6 实现（core/remake_r6.py）尚不可用 → R6 保持 BLOCKED")
        return remake_r6.body_R6(ctx)
    body = bodies.get(node_key)
    if body is None:
        raise NodeBlocked("stage_out_of_scope",
                          "%s：%s" % (node_key, OUT_OF_SCOPE.get(node_key, "P1 不实现")))
    return body(ctx)


def _ctx_for(attempt) -> dict:
    """由 Attempt 复原执行上下文（供独立 worker 进程调用节点体）。

    红队 S2：worker 必须**真正执行**节点体，不能凭空写 SUCCEEDED——
    因此需要与同步闭环同源的 ctx（run / node / defn / params / progress）。
    """
    run = attempt.run
    defn = pipeline_definition.load(run.pipeline_key) if run.pipeline_key else {}
    node = attempt.node or run.nodes.filter(node_key=attempt.node_key).first()
    params = dict(run.params or {})
    progress = {}
    for n in run.nodes.all():
        progress[n.node_key] = dict(n.progress or {})
    return {"run": run, "node": node, "defn": defn, "params": params,
            "progress": progress, "attempt": attempt}


def _plan_hash(run: Run, defn: dict) -> str:
    """job_key 里的 plan_hash：已有草案用草案哈希，否则用定义哈希。"""
    art = Artifact.objects.filter(run=run, type="plan").order_by("-id").first()
    if art is not None:
        sha = ((art.meta or {}).get("plan") or {}).get("plan_sha256")
        if sha:
            return sha
    return pipeline_definition.definition_sha256(defn)


@api_view(["GET"])
def remake_plan(request, run_id):
    """当前 ExecutionPlan（含 plan_sha256、reference_bindings、unresolved）。"""
    run = get_object_or_404(Run, pk=run_id)
    plan = _current_plan(run)
    if plan is None:
        return Response({"available": False, "reason_code": "plan_not_ready",
                         "detail": "尚未产出执行方案（先跑 R4 定稿）"},
                        status=status.HTTP_404_NOT_FOUND)
    return Response({"available": True, "plan": plan,
                     "download_url": plan.get("__download_url__"),
                     "artifact_id": plan.get("__artifact_id__")})


def _recomputed_plan_hash(plan: dict) -> str:
    """按内容重算 plan_sha256（排除自指字段）。

    红队 S1：冻结时**必须**用重算值与存量 `plan_sha256` 比对——
    否则「校验对象」与「落库对象」是两个东西，会出现「批准 A、落库 B」。
    """
    from .schema_loader import canonical_hash
    body = {k: v for k, v in plan.items() if k != "plan_sha256"}
    return canonical_hash(body)


def _freeze_reasons(run: Run, plan: dict) -> list:
    """冻结前的五道闸（任一不过 → 409 + 具体原因码）。"""
    reasons = []
    # ⓿ 内容与存量哈希一致（红队 S1）：被批准的必须是将被冻结的那一份
    stored = plan.get("plan_sha256") or ""
    recomputed = _recomputed_plan_hash(plan)
    if stored and stored != recomputed:
        reasons.append({
            "code": "plan_hash_mismatch",
            "detail": "方案内容与其记录的 plan_sha256 不一致（存量 %s ≠ 重算 %s）——"
                      "方案在批准后被改动过，不得冻结"
                      % (stored[:12], recomputed[:12]),
        })
    # ① 资产就绪：每条 reference_bindings 都要追到可用资产
    try:
        asset_registry.bindings_for(plan)
    except asset_registry.AssetError as exc:
        reasons.append({"code": exc.code, "detail": exc.detail or str(exc)})
    # ①' 单元级绑定同样要追到可用资产（2026-11-30）
    # 单元的参考图也要「哈希钉到字节」——否则登记后被换图，冻结照样放行。
    try:
        asset_registry.unit_bindings_for(plan)
    except asset_registry.AssetError as exc:
        reasons.append({"code": exc.code, "detail": exc.detail or str(exc)})
    # ①'' 强约束：**不同单元的参考图不得相同**（除非确实同一镜次）
    # 这是「所有单元共用同两张参考图」的防复发闸（Run#118 实测事故）。
    try:
        from . import unit_frame_assets
        dup = unit_frame_assets.check_duplicate_unit_refs(
            {str(u.get("id")): (u.get("reference_bindings") or [])
             for u in (plan.get("units") or [])})
        if dup.get("violations"):
            reasons.append({
                "code": "unit_ref_frames_duplicated",
                "detail": "不同单元用了同一张参考图（%d 组）——"
                          "全 Run 共用同一张图会让复刻失去意义"
                          % len(dup["violations"]),
                "violations": dup["violations"],
            })
    except Exception as exc:  # noqa: BLE001 —— 校验失败不得让冻结接口崩
        reasons.append({"code": "unit_ref_frame_audit_failed",
                        "detail": "单元参考图重图校验异常：%s" % exc})
    # ② 未决项为空
    unresolved = plan.get("unresolved") or []
    if unresolved:
        reasons.append({"code": "unresolved_not_empty",
                        "detail": "存在 %d 条未决项（未决即不得冻结）" % len(unresolved),
                        "items": unresolved})
    # ③ 单元满足版式同质与帧区间
    for u in plan.get("units") or []:
        uid = u.get("id")
        if not u.get("layout_homogeneous", False):
            reasons.append({"code": "unit_layout_not_homogeneous",
                            "detail": "单元 %s 版式非同质（版式同质是硬约束）" % uid,
                            "unit": uid})
        if not u.get("frames_in_trained_range", False):
            reasons.append({"code": "unit_frames_out_of_range",
                            "detail": "单元 %s 帧数 %s 不在训练区间内" % (uid, u.get("frames")),
                            "unit": uid,
                            "reasons": u.get("infeasible_reasons") or []})
        if int(u.get("frames") or 0) < 1:
            reasons.append({"code": "unit_frames_invalid",
                            "detail": "单元 %s 帧数非法" % uid, "unit": uid})
    # ④ N3 已批准（Lead 裁决 2026-11-22）：v3 §7.1 规定「N3 批准最终提示词 + 工作流
    #    + 校验证据 + 资产清单，冻结 ExecutionPlan」——冻结就是 N3 的落定动作。
    #    若无 N3 批准就允许冻结，等于产出「没人批过的方案」，
    #    证据四元组的 D 分量（绑定批准）落空。
    #    红队 M7：**只认 APPROVE**——`partial` 在 N4.5 的语义是「部分论点被否决」，
    #    与 N1–N6 的「有保留通过」不是一回事，不能当通过。
    if not _has_n3_approval(run, plan):
        reasons.append({
            "code": "n3_not_approved",
            "detail": "尚未取得 N3 批准（提示词 + 工作流 + 校验证据 + 资产清单，"
                      "且结论为 approve），冻结动作即 N3 的落定，须先完成 N3 批准",
        })
    return reasons


def _has_n3_approval(run: Run, plan: dict) -> bool:
    """该方案是否已有绑定的 N3 批准（Decision.gate=N3 且 target_hash 命中）。

    **比对用重算哈希**（红队 S1）：批准绑定的必须是将被冻结的那一份内容。
    """
    from .models import Decision
    plan_hash = _recomputed_plan_hash(plan)
    return Decision.objects.filter(
        gate=Decision.Gate.N3,
        target_type=Decision.TargetType.PLAN,
        target_hash=plan_hash,
        verdict=Decision.Verdict.APPROVE,
    ).exists()


@api_view(["POST"])
def remake_freeze_plan(request, run_id):
    """冻结 ExecutionPlan：三道闸（资产就绪 / 未决为空 / 单元合规）。"""
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    _sync_gate_nodes(run)
    art = Artifact.objects.filter(run=run, type="plan").order_by("-id").first()
    if art is None:
        return Response({"reason_code": "plan_not_ready", "blocked": True,
                         "detail": "尚未产出执行方案（先跑 R4 定稿）"},
                        status=status.HTTP_409_CONFLICT)
    plan = dict((art.meta or {}).get("plan") or {})
    if not plan:
        return Response({"reason_code": "plan_not_ready", "blocked": True,
                         "detail": "方案草案为空"}, status=status.HTTP_409_CONFLICT)

    reasons = _freeze_reasons(run, plan)
    if reasons:
        return Response({
            "frozen": False, "blocked": True,
            "reason_code": reasons[0]["code"],
            "detail": reasons[0]["detail"],
            "reasons": reasons,
        }, status=status.HTTP_409_CONFLICT)

    from .schema_loader import validate_schema
    plan.pop("__state__", None)
    plan.pop("__artifact_id__", None)
    plan.pop("__download_url__", None)
    # 红队 S1：**不得**在这里重算并覆盖 plan_sha256——被批准的必须是落库的那一份。
    # 哈希一致性已由 _freeze_reasons 的 plan_hash_mismatch 闸校验过；
    # 这里只做 schema 校验，保持落库哈希 == 被批哈希。
    try:
        validate_schema("execution_plan", plan)
    except Exception as exc:
        return Response({"frozen": False, "blocked": True, "reason_code": "plan_schema_invalid",
                         "detail": str(exc)}, status=status.HTTP_409_CONFLICT)

    run_dir = _run_dir(run)
    run_dir.mkdir(parents=True, exist_ok=True)
    plan_path = run_dir / "execution_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    art.checksum = plan["plan_sha256"]
    art.status = Artifact.Status.OK
    art.meta = {**(art.meta or {}), "plan": plan, "state": "frozen"}
    art.save(update_fields=["checksum", "status", "meta"])

    r4 = run.nodes.filter(node_key="R4").first()
    if r4 is not None and r4.status == NodeTask.Status.AWAIT_HUMAN:
        prog = dict(r4.progress or {})
        prog["frozen_plan_sha256"] = plan["plan_sha256"]
        prog["hint"] = "方案已冻结（plan_sha256=%s）" % plan["plan_sha256"][:12]
        r4.progress = prog
        r4.save(update_fields=["progress", "updated_at"])

    return Response({
        "frozen": True,
        "plan": plan,
        "plan_sha256": plan["plan_sha256"],
        "download_url": "/api/artifacts/%d/download" % art.id,
        "artifact_id": art.id,
        "gates": _gate_status(run),
    })


@api_view(["GET", "POST"])
def remake_assets(request, run_id):
    """资产清单 / 登记资产（来源 A/B 优先；C 外部生图默认拒绝）。"""
    run = get_object_or_404(Run, pk=run_id)
    if request.method == "GET":
        return Response({
            "assets": [asset_registry.view(a) for a in Asset.objects.filter(run=run)],
            "slots": [{"slot": s, "asset_type": t} for s, t in VISUAL_SLOTS],
            "note": "来源优先级：A 参考片自带帧 → B 自有素材 → C 外部生图（默认拒绝）",
        })

    data = request.data or {}
    try:
        asset = asset_registry.register(
            asset_id=(data.get("asset_id") or "").strip(),
            asset_type=data.get("asset_type") or Asset.AssetType.CHARACTER,
            path=data.get("path") or "",
            origin=data.get("origin") or Asset.Origin.OWN,
            views=data.get("views") or [],
            rendering=data.get("rendering") or Asset.Rendering.PHOTOREAL,
            immutable=data.get("immutable") or [],
            mutable=data.get("mutable") or [],
            source=data.get("source") or {},
            material_class=data.get("material_class") or "own",
            run=run,
            moderation=data.get("moderation") or {"result": "pass"},
            slot=(data.get("slot") or "").strip(),
            role=(data.get("role") or "").strip(),
            egress=data.get("egress") or "auto",
        )
    except asset_registry.AssetError as exc:
        return Response({"reason_code": exc.code, "detail": exc.detail or str(exc),
                         "blocked": True}, status=status.HTTP_409_CONFLICT)
    return Response({"registered": True, "asset": asset_registry.view(asset)},
                    status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------ 样片（P2）
@api_view(["GET"])
def remake_samples(request, run_id):
    """样片清单：产物 + 质检结论 + 排队事实（**只读**）。"""
    from . import comfyui_runner
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    rows = []
    for art in Artifact.objects.filter(run=run, type="sample_video").order_by("id"):
        meta = art.meta or {}
        rows.append({
            "unit": meta.get("unit"), "path": art.path, "sha256": art.checksum,
            "prompt_id": meta.get("prompt_id"), "request_key": meta.get("request_key"),
            "payload_hash": meta.get("payload_hash"), "frames": meta.get("frames"),
            "layout": meta.get("layout"), "attempt_id": meta.get("attempt_id"),
            "status": art.status,
        })
    qa_rows = []
    for art in Artifact.objects.filter(run=run, type="sample_qa").order_by("id"):
        qa_rows.append({"unit": (art.meta or {}).get("unit"),
                        "verdict": (art.meta or {}).get("verdict"),
                        "path": art.path, "sha256": art.checksum})
    attempts = [comfyui_runner.attempt_view(a) for a in
                ExecutionAttempt.objects.filter(run=run, node_key="R5").order_by("-id")[:20]]
    try:
        health = comfyui_runner.health()
    except comfyui_runner.ComfyUIError as exc:
        health = {"ok": False, "code": exc.code, "detail": exc.detail}
    return Response({
        "samples": rows, "qa_reports": qa_rows, "attempts": attempts,
        "comfyui": health,
        "queue": comfyui_runner.queue_snapshot(),
        "note": "样片产物在 Run 级受管目录 out/runs/run-<id>/samples/；"
                "ComfyUI 自己的 output 目录不算受管产物",
    })


@api_view(["POST"])
def remake_sample_qa(request, run_id):
    """对已产出的样片**重跑六类质检**（不重新出片）。"""
    from . import sample_qa
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    plan = _current_plan(run)
    if plan is None:
        return Response({"reason_code": "plan_not_ready", "blocked": True,
                         "detail": "尚无执行方案"}, status=status.HTTP_409_CONFLICT)
    data = request.data or {}
    unit_id = (data.get("unit") or "").strip()
    units = {str(u.get("id")): u for u in (plan.get("units") or [])}
    if not unit_id:
        return Response({"reason_code": "unit_required", "blocked": True,
                         "detail": "需要 unit（单元 id）"}, status=status.HTTP_400_BAD_REQUEST)
    unit = units.get(unit_id)
    if unit is None:
        return Response({"reason_code": "unit_not_in_plan", "blocked": True,
                         "detail": "方案里没有单元 %s" % unit_id},
                        status=status.HTTP_409_CONFLICT)
    art = Artifact.objects.filter(run=run, type="sample_video",
                                  **{"meta__unit": unit_id}).order_by("-id").first()
    if art is None:
        return Response({"reason_code": "sample_not_found", "blocked": True,
                         "detail": "单元 %s 还没有样片产物" % unit_id},
                        status=status.HTTP_409_CONFLICT)
    video = _abs(art.path)
    wf_path = _run_dir(run) / "workflows" / ("%s.json" % unit_id.lower())
    wf = json.loads(wf_path.read_text(encoding="utf-8")) if wf_path.is_file() else None
    try:
        qa = sample_qa.run_qa(video, plan=plan, unit=unit, workflow=wf,
                              out_dir=_run_dir(run) / "qa",
                              prompt_text=_prompt_of_workflow(wf or {}))
    except sample_qa.QAError as exc:
        return Response({"reason_code": exc.code, "blocked": True,
                         "detail": exc.detail}, status=status.HTTP_409_CONFLICT)
    node = run.nodes.filter(node_key="R5").first()
    qa_path = _abs(qa.get("report_path") or "")
    if node is not None and qa_path.is_file():
        _register_artifact(run, node, "sample_qa", qa_path,
                           checksum=qa.get("report_sha256") or "",
                           meta={"unit": unit_id, "verdict": qa.get("verdict")})
    return Response({"unit": unit_id, "verdict": qa.get("verdict"),
                     "report": qa})


# ------------------------------------------------------------------ 退回重编（R5 → R4）
def _reset_node_to_pending(node: NodeTask, reason: str) -> str:
    """把节点重置为 PENDING（走状态机单一入口，不散写 .save() 改状态）。

    **事件选择**（状态机表 `core.statemachine.TRANSITIONS`）：
      · DONE / AWAIT_HUMAN / FAILED → `rerun`（2026-11-28 补的 AWAIT_HUMAN→rerun
        正是为「停在闸门上但输入变了」准备的）；
      · BLOCKED → 只有 `resolved`（BLOCKED 不允许 `rerun`），终点同样是 PENDING；
      · RUNNING / COOLDOWN / QUARANTINED → **不动**（有在途作业或正在熔断，
        强行重置等于伪造事实）。

    返回重置后的状态（前端只呈现）。
    """
    S = NodeTask.Status
    if node.status == S.PENDING:
        return S.PENDING
    if node.status == S.BLOCKED:
        statemachine.transition(node, "resolved", reason_text=reason)
    elif node.status in (S.DONE, S.AWAIT_HUMAN, S.FAILED):
        statemachine.transition(node, "rerun", reason_text=reason)
    else:
        return node.status
    return node.status


@api_view(["POST"])
def remake_rework(request, run_id):
    """POST /api/runs/{id}/remake/nodes/R5/rework —— **样片不满意 → 退回 R4 重编**。

    语义：创作者在 R4 的画布表格里改提示词 / 工作流之前，先把 R5 与 R4 的状态
    回退（R5 的样片是「按旧提示词出的」，提示词一改，旧样片就不再代表新意图）。

    行为：
      ① R4 → PENDING（重新定稿：提示词 + 工作流 + 契约校验 + 新 plan）；
      ② R5 → PENDING，并**清空它的 progress**（否则界面继续显示旧样片）；
      ③ R6 / R7 / R8 → 一并 PENDING（依赖链断了，下游不可继续）。

    **只回退状态，不删事实**：
      · 已产出的样片文件与 Artifact **保留**（产物是不可变事实；
        R5 重跑会产出新一轮，Attempt 靠 attempt_no 区分）；
      · Decision（人工批准记录）**保留**（永久有效于它批准的那份方案）；
        R4 重跑后 `plan_sha256` 会变 → 冻结闸会要求重新批准 N3——这是对的。
    """
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "detail": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_400_BAD_REQUEST)
    nodes = {n.node_key: n for n in run.nodes.all()}
    reason = "样片不满意 → 退回 R4 重编（提示词 / 工作流可改）"
    nodes_state: dict = {}
    # **倒序重置**：状态机在迁移时会把 `run.current_node` 指向刚迁移的节点，
    # 倒序能让最后一次迁移落在 R4 上 → current_node 正好回到 R4。
    for key in ("R8", "R7", "R6", "R5", "R4"):
        node = nodes.get(key)
        if node is None:
            continue
        nodes_state[key] = _reset_node_to_pending(node, reason)
    # R5 的 progress 清空：旧样片列表 / 排队事实 / hint 全部作废
    r5 = nodes.get("R5")
    if r5 is not None:
        r5.progress = {}
        r5.save(update_fields=["progress", "updated_at"])
    # current_node 明确回到 R4（人下一步就是改提示词 / 重跑 R4）
    if run.current_node != "R4":
        run.current_node = "R4"
        run.save(update_fields=["current_node", "updated_at"])
    return Response({
        "ok": True,
        "rework_to": "R4",
        "nodes": nodes_state,
        "next_action": ("已退回 R4：请在画布里改提示词 / 工作流 → 重跑 R4 → 重新批准 N3 "
                        "并冻结方案 → 再点「生成视频」"),
        "note": ("已产出的样片与 Artifact 保留（不可变事实）；人工批准记录保留——"
                 "R4 重跑后 plan_sha256 会变，冻结闸会要求重新批准 N3。"),
    })
