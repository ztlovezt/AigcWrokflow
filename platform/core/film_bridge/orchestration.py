"""P4-09 · T1/T5 **双入口**的编排层（original 侧）。

== 契约来源（不新造口径）==

`config/pipelines/original.h3.local_to_api.v1.json`：

* `no_remake_run_entry.required_entrypoint` = `core.film_bridge.adapter.create_original_run`
  —— O 链建 Run 必须走**独立入口**，不得经过 `remake_create` 的 `source_path` 必填检查；
* `no_remake_run_entry.forbidden_entrypoint` = `core.remake_views.remake_create`
  —— 原创链**不得**调用它；
* `no_remake_run_entry.orchestration_entrypoint` = `core.film_bridge.orchestration.start_original`
  —— **本模块**；
* `shared_tail` = O0–O3 之后进入**共享的 R4 尾部**（与 remake 链同一批节点定义，
  由 original 链的 Run 承载）；O 链产出被尾部消费的字段是
  `units` / `content_map` / `reference_bindings`；
* `original_chain.downstream_guard` = R4 入口必须校验 provenance。

== 本模块做什么 ==

1. **建 Run**：调 `adapter.create_original_run`（P2-05 的实现体，本模块**不重写**）；
2. **挂共享尾部**：把 remake 管线的 R4/R5/R6 节点定义**取过来**（**不复制第二份**，
   运行时从 `config/pipelines/remake.*.json` 读取），并把 R4 的 `depends_on`
   从 `["R3"]` 改成 `["O3"]` —— 这是「受控替换原创场景下的前置语义」；
3. **跑 O 链**：按 O0→O1→O2→O3 顺序执行（`original_chain.run_o_chain`），
   产出写进 `NodeTask.progress`；
4. **幂等**：同一 `shot_set_hash` + 同一管线版本 ⇒ 同一条 Run（不建第二条）。

== 两条路径的隔离（验收：不混写 source_mode，不伪造 breakdown）==

| 路径 | 建 Run 入口 | source_mode | 前置语义 |
|---|---|---|---|
| **original**（T6 原创） | `adapter.create_original_run` | `original` | ShotPackage → O0–O3（**不**伪造 breakdown） |
| **remake**（T5 复刻） | `remake_views.remake_create` | `remake` | 源视频 → R0–R3 拆解 |
"""
from __future__ import annotations

import copy
from typing import Any

from . import adapter, asset_context, original_chain
from .handoff_t5 import ORIGINAL_PIPELINE_KEY, HandoffRejected

__all__ = [
    "OriginalOrchestrationError",
    "start_original",
    "combined_definition",
    "SHARED_TAIL_NODES",
]

#: 共享尾部的节点（从 remake 管线取，**运行时读取，不复制**）。
SHARED_TAIL_NODES = ("R4", "R5", "R6")

#: remake 管线的 key（共享尾部的来源）。
_REMAKE_PIPELINE_KEY = "remake.h3.local_to_api.v1"


class OriginalOrchestrationError(Exception):
    """original 编排失败 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


# ---------------------------------------------------------------------------
# 组合定义：O0–O3 + 共享 R4 尾部
# ---------------------------------------------------------------------------

def combined_definition(original_defn: dict, remake_defn: dict) -> dict:
    """把 original 的 O 链与 remake 的共享尾部**组合**成一条 Run 的定义。

    * O 链节点：取自 original 管线（`O0`–`O3`）；
    * 尾部节点：取自 remake 管线的 `R4`/`R5`/`R6`（**运行时读取**，
      不在本文件复制第二份 —— 两处各写一份必然漂移）；
    * **R4 的 `depends_on` 由 `["R3"]` 改为 `["O3"]`** —— original 链的
      前置语义是 O 链产出，不是参考片拆解产出；
    * 组合结果的 `pipeline_key` 仍是 original 的（`source_mode` 不被改写）。

    ⚠️ 共享尾部的**节点体**仍是 remake 链的那一套（`remake_views._body_R4/R5/R6`）——
    这正是 `shared_tail` 要求的「同一批节点定义，由 original 链的 Run 承载」。
    """
    if not isinstance(original_defn, dict) or not original_defn.get("nodes"):
        raise OriginalOrchestrationError(
            "original_pipeline_definition_missing", "original 管线定义缺失或为空")
    if not isinstance(remake_defn, dict) or not remake_defn.get("nodes"):
        raise OriginalOrchestrationError(
            "remake_pipeline_definition_missing", "remake 管线定义缺失或为空")

    remake_nodes = {n.get("key"): n for n in remake_defn.get("nodes") or []}
    tail = []
    for key in SHARED_TAIL_NODES:
        node = remake_nodes.get(key)
        if node is None:
            raise OriginalOrchestrationError(
                "shared_tail_node_missing", "remake 管线缺节点 %s（共享尾部无法组装）" % key)
        tail.append(copy.deepcopy(node))

    # R4 的前置由 R3 换成 O3 —— 受控替换前置语义
    for node in tail:
        if node.get("key") == "R4":
            node["depends_on"] = ["O3"]
            node["notes"] = (
                "%s ｜ **P4-09**：本节点由 original 链的 Run 承载，"
                "前置语义由 R3（参考片拆解产出）替换为 O3（原创链产出），"
                "并对 O2/O3 产出强制校验 provenance（不伪造 breakdown）。"
                % (node.get("notes") or "")
            )

    combined = copy.deepcopy(original_defn)
    combined["nodes"] = list(combined.get("nodes") or []) + tail
    combined["shared_tail_runtime_source"] = _REMAKE_PIPELINE_KEY
    combined["shared_tail_note"] = (
        "尾部节点定义运行时取自 %s（本文件不复制第二份）；"
        "R4 的前置已由 R3 换成 O3。" % _REMAKE_PIPELINE_KEY
    )
    # 闸门清单：original 的 O0–O3 + N3，加上尾部的 N4/L0
    gates = list(combined.get("gates") or [])
    existing = {g.get("gate") for g in gates}
    for gate in remake_defn.get("gates") or []:
        if gate.get("gate") not in existing:
            gates.append(copy.deepcopy(gate))
    combined["gates"] = gates
    return combined


# ---------------------------------------------------------------------------
# 起跑：建 Run + 挂尾部 + 跑 O 链
# ---------------------------------------------------------------------------

def _load_definitions() -> tuple[dict, dict]:
    from core import pipeline_definition

    try:
        original_defn = pipeline_definition.load(ORIGINAL_PIPELINE_KEY)
        remake_defn = pipeline_definition.load(_REMAKE_PIPELINE_KEY)
    except Exception as exc:  # noqa: BLE001
        raise OriginalOrchestrationError(
            "pipeline_definition_unavailable",
            "管线定义不可用：%s: %s" % (type(exc).__name__, exc)) from exc
    return original_defn, remake_defn


def _write_node_progress(run, node_key: str, result: dict) -> None:
    """把节点产出写进 `NodeTask.progress`（并置 DONE）。"""
    from django.utils import timezone

    from core.models import NodeTask

    node = run.nodes.filter(node_key=node_key).first()
    if node is None:
        raise OriginalOrchestrationError(
            "node_missing", "Run #%s 缺节点 %s" % (run.id, node_key))
    node.progress = result.get("progress") or {}
    node.status = NodeTask.Status.DONE
    node.finished_at = timezone.now()
    node.save(update_fields=["progress", "status", "finished_at", "updated_at"])


def start_original(payload: dict) -> dict:
    """**original 链的编排入口**（管线定义点名的那一个）。

    `payload` 结构::

        {
          "shot_package": {...},          # ShotPackage（O1 校验）
          "context_manifest": {...}|None,  # ContextManifest（给了就交叉比对）
          "reference_bindings": [...],     # O3 的绑定声明（可空数组）
          "source_ref": {...},             # O0 来源声明（origin=original）
          "egress_policy": {...},         # O0 出网许可
          "assets": [...], "skills": [...],# O0 台账核对
          "provider_payload": {...}|None, # O1 canary 扫描用
        }

    返回：``{"run_id", "created", "handoff_key", "nodes": {...}, "state"}``。
    """
    from core.models import NodeTask

    if not isinstance(payload, dict):
        raise OriginalOrchestrationError("payload_invalid", "入参必须是对象")

    shot_package = payload.get("shot_package")
    if not isinstance(shot_package, dict):
        raise OriginalOrchestrationError("shot_package_missing", "缺 shot_package")
    if shot_package.get("source_mode") != "original":
        raise OriginalOrchestrationError(
            "source_mode_invalid",
            "source_mode=%r 不是 original —— 双入口不得混写" % (shot_package.get("source_mode"),))

    original_defn, remake_defn = _load_definitions()
    defn = combined_definition(original_defn, remake_defn)

    # ① **先跑 O 链**（纯计算，不碰数据库）——
    #    交接契约要求 units / reference_bindings 已就位（`handoff_t5.create_original_run`
    #    的 fail-closed 前置），而 units 是 **O2** 产出的、bindings 是 **O3** 产出的
    #    ⇒ 顺序必须是「O 链 → 交接」，不是「交接 → O 链」。
    inputs = _build_o_inputs(payload, shot_package)
    try:
        results = original_chain.run_o_chain(inputs)
    except original_chain.OriginalChainError as exc:
        raise OriginalOrchestrationError(exc.reason_code, exc.reason_text) from exc

    units = (results["O2"]["progress"] or {}).get("units") or []
    bindings = (results["O3"]["progress"] or {}).get("reference_bindings") or []
    if not bindings:
        # **O3 产出了绑定决定，但结论是「这些槽位不需参考」** ——
        # P2-05 的交接守卫要求 `reference_bindings` 非空（区分「不需绑定」与「忘了绑」）。
        # 这里把 O3 的**显式未绑定声明**（`binding_manifest.unbound_slots`）带过去：
        # 不是伪造绑定（`asset_id` 为 None、无 filename），而是把 O3 的结论如实交接。
        bindings = _explicit_unbound_declarations(results["O3"]["progress"] or {})

    # ② 建 Run（P2-05 的实现体，本模块不重写）
    try:
        created = adapter.create_original_run(
            shot_package=shot_package,
            units=units,
            reference_bindings=bindings,
            target_pipeline_version=ORIGINAL_PIPELINE_KEY,
            shot_map_revision=str(payload.get("shot_map_revision") or ""),
            approved=bool(payload.get("approved")),
        )
    except HandoffRejected as exc:
        raise OriginalOrchestrationError(
            getattr(exc, "code", None) or "handoff_rejected", str(exc)) from exc

    run = created["run"]

    # ③ 挂共享尾部节点（幂等：已存在则跳过）
    existing_keys = set(run.nodes.values_list("node_key", flat=True))
    tail_defs = {n.get("key"): n for n in defn.get("nodes") or []}
    for key in SHARED_TAIL_NODES:
        if key in existing_keys:
            continue
        node_def = tail_defs.get(key) or {}
        NodeTask.objects.create(
            run=run, node_key=key, adapter=node_def.get("adapter") or "",
            attended=bool(node_def.get("gates")),
            status=NodeTask.Status.PENDING)

    # ④ 记录组合定义（供 `_definition_of` / `_ctx_for` 读取）
    run.definition_snapshot = defn
    run.save(update_fields=["definition_snapshot", "updated_at"])

    # ⑤ 把 O 链产出写进节点行
    for node_key, result in results.items():
        _write_node_progress(run, node_key, result)

    # ⑥ **ContextManifest 来源条目（P5-00-A）** ——
    #    本次生产**实际消费**的来源（来源文档 + 已选用资产 + O3 的 BOM 绑定）
    #    以**真实条目**落成一份完整的 ContextManifest（带可重放哈希）。
    #
    #    ⚠️ 与 O1 的**交叉校验**清单是**两个作用域**，不可混用：
    #    · O1 校验的是「ShotPackage 声明的那份清单」（创作侧产物）；
    #    · 本清单是「本次生产消费集」的清单（生产侧）。
    #    因此**不**用本清单去覆盖 ShotPackage 的 `context_manifest_hash`。
    source_manifest = _build_source_manifest(
        shot_package=shot_package, bindings=bindings,
        provider_payload=payload.get("provider_payload"))
    _attach_source_manifest(run, source_manifest)

    run.current_node = "R4"
    run.save(update_fields=["current_node", "updated_at"])

    return {
        "run_id": run.id,
        "created": created["created"],
        "handoff_key": created["handoff_key"],
        "pipeline_key": ORIGINAL_PIPELINE_KEY,
        "source_mode": "original",
        "state": "AWAIT_TAIL",
        "nodes": {
            key: {"state": res["state"], "version": res["version"]}
            for key, res in results.items()
        },
        "next_node": "R4",
        "next_node_note": "共享尾部（与 remake 链同一批节点定义）",
        "context_manifest_hash": source_manifest.get("context_manifest_hash", ""),
    }


def _build_source_manifest(*, shot_package: dict, bindings: list[dict],
                           provider_payload: dict | None) -> dict:
    """构造本次生产的 **ContextManifest（来源条目）**。

    * `project_id` = `source_project.film_project_id`（桥接层的电影侧项目）；
    * `shot_set_hash` = ShotPackage 的包哈希（**内容寻址**）；
    * 来源文档 = ShotPackage 本身（它就是本次生产的来源稿）；
    * 资产条目 = O3 的 BOM 绑定 + 资产库里**已选用**的版本。

    失败 ⇒ 抛 `OriginalOrchestrationError`（fail-closed，不静默降级）。
    """
    source_project = shot_package.get("source_project") or {}
    project_id = str(source_project.get("film_project_id") or "").strip()
    if not project_id:
        raise OriginalOrchestrationError(
            "film_project_id_missing",
            "ShotPackage 的 source_project 缺 film_project_id —— 无法确定清单归属项目")
    shot_set_hash = str(shot_package.get("shot_set_hash") or "").strip()
    if not shot_set_hash:
        raise OriginalOrchestrationError(
            "shot_set_hash_missing", "ShotPackage 缺 shot_set_hash —— 来源条目无锚点")
    try:
        return asset_context.build_source_manifest(
            project_id=project_id,
            shot_set_hash=shot_set_hash,
            source_document={
                "sha256": shot_set_hash,
                "version": str(shot_package.get("settings_revision") or "1"),
                "source_ref": {
                    "scope": "film.original_chain",
                    "toonflow_project_id": source_project.get("toonflow_project_id"),
                    "film_project_id": project_id,
                    "source_mode": shot_package.get("source_mode"),
                    "shot_set_hash": shot_set_hash,
                },
            },
            bindings=bindings,
            provider_request=provider_payload,
        )
    except asset_context.AssetContextError as exc:
        raise OriginalOrchestrationError(exc.reason_code, exc.reason_text) from exc


def _attach_source_manifest(run, source_manifest: dict) -> None:
    """把来源清单写进 **O1 节点**的 progress（O1 是清单语义的所有者）。"""
    node = run.nodes.filter(node_key="O1").first()
    if node is None:
        raise OriginalOrchestrationError("node_missing", "Run #%s 缺节点 O1" % run.id)
    progress = dict(node.progress or {})
    progress["source_manifest"] = source_manifest
    node.progress = progress
    node.save(update_fields=["progress", "updated_at"])


def _explicit_unbound_declarations(o3_progress: dict) -> list[dict]:
    """把 O3 的**显式未绑定声明**转成交接可携带的条目。

    O3 的 `binding_manifest.unbound_slots` 记录「这个槽位**明确不需要**参考图」
    （`unbound_reason ∈ {no_reference_required, identity_from_prompt}`）。
    这与「忘了绑」是**两件事** —— P2-05 的交接守卫正是要区分这两者。

    转成的条目：
      * `asset_id` = None（**不是**伪造的资产）；
      * `filename` 缺失（R4 的 `build_workflow` 只给**真**绑定生成 LoadImage 节点，
        没有 filename 会直接报错 ⇒ 声明条目不会混进工作流）；
      * `declaration` = `"explicit_unbound"`（下游可识别这是声明而非绑定）。
    """
    manifest = (o3_progress or {}).get("binding_manifest") or {}
    out: list[dict] = []
    for row in manifest.get("unbound_slots") or []:
        out.append({
            "slot": row.get("slot"),
            "unit_id": row.get("unit_id"),
            "asset_id": None,
            "role": row.get("unbound_reason") or "no_reference_required",
            "unbound_reason": row.get("unbound_reason") or "no_reference_required",
            "declaration": "explicit_unbound",
        })
    return out


def _build_o_inputs(payload: dict, shot_package: dict) -> dict[str, Any]:
    """按各节点 schema 组装 O 链入参。"""
    o0 = {
        "node": "O0",
        "version": original_chain.O_NODE_VERSIONS["O0"],
        "source_ref": payload.get("source_ref") or {},
        "egress_policy": payload.get("egress_policy") or {},
    }
    if payload.get("assets") is not None:
        o0["assets"] = payload["assets"]
    if payload.get("skills") is not None:
        o0["skills"] = payload["skills"]

    o1 = {
        "node": "O1",
        "version": original_chain.O_NODE_VERSIONS["O1"],
        "shot_package": shot_package,
    }
    if payload.get("context_manifest") is not None:
        o1["context_manifest"] = payload["context_manifest"]
    if payload.get("provider_payload") is not None:
        o1["provider_payload"] = payload["provider_payload"]

    o2 = {
        "node": "O2",
        "version": original_chain.O_NODE_VERSIONS["O2"],
        "shot_package": shot_package,
    }
    if payload.get("shot_unit_map") is not None:
        o2["shot_unit_map"] = payload["shot_unit_map"]
    if payload.get("model_capabilities") is not None:
        o2["model_capabilities"] = payload["model_capabilities"]
    if payload.get("frame_caps") is not None:
        o2["frame_caps"] = payload["frame_caps"]

    # O3 的 units / content_map 由 O2 产出 —— 这里先占位，run_o_chain 内部补
    o3 = {
        "node": "O3",
        "version": original_chain.O_NODE_VERSIONS["O3"],
        "shot_package": shot_package,
        "reference_bindings": payload.get("reference_bindings") or [],
    }
    return {"O0": o0, "O1": o1, "O2": o2, "O3": o3}
