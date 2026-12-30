"""B0（P3-09b）：原创工作台**写面**补完 —— Y3 / Y4 / Y5 / Y6 / Y7 / Y18 的页面写交互。

== 为什么有本模块 ==

P3-09 只交付了「出稿 / 采用锁稿」两个写端点。P3-02/03/04/05 的平台侧接口
（切回、档位、约束、路线、导入锚点）**早已实现并有用例**，但**页面侧没有入口** ——
即「只交接口没交页面」。本模块把这些**已实现**的平台能力接到页面上，
**不新增业务语义**，只做 HTTP 出口。

== 纪律 ==

* **一律委托**给既有平台接口（`revisions.*` / `collab.*` / `constraints.*` /
  `import_anchor.*`），**不另造**版本、失效、档位或导入语义；
* 采用/锁稿**不走本模块**（归 `generation_api.adopt_stage` → P2-06 唯一当前锁）；
* **fail-closed**：缺 `project_id` / 非法枚举 / 非法阶段 ⇒ 400，**不兜底**；
* 导入**不创建锁稿**（P3-05 口径），**不伪造绿勾**。

== Y3 切回的额外说明 ==

切回（P3-02 `restore_stage`）会创建**新 head**、旧 Artifact **不覆盖**、
并清除该阶段的 stale —— 这是**既有实现的口径**，本模块只暴露它。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import collab, constraints, import_anchor, lock_service, revisions, routes as routes_mod, stages
from . import workbench_api


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _body(request) -> dict:
    """取 JSON 请求体。

    **必须走 JSON**：本模块的入参含**嵌套字典**（`items` / `mapping`），
    multipart/form-data 会把它们拍平成字符串（不可靠）⇒ 显式要求
    `Content-Type: application/json`，否则 fail-closed。
    """
    data = request.data
    if isinstance(data, dict) and not hasattr(data, "getlist"):
        return data
    # QueryDict（multipart）⇒ 拒绝，不做「尽力解析」
    return {}


def _json_only(request) -> Response | None:
    """非 JSON 请求体 ⇒ 400（fail-closed，**不**猜测字段）。"""
    data = request.data
    if isinstance(data, dict) and not hasattr(data, "getlist"):
        return None
    return _blocked("json_body_required",
                    "请求体必须是 application/json（嵌套字段不可用 multipart 表达）")


def _require_project(data: dict) -> str:
    return str(data.get("project_id") or "").strip()


def _stale_mark_to_dict(mark) -> dict:
    """`StaleMark` dataclass → dict（**不臆造字段**，只转已有成员）。"""
    if isinstance(mark, dict):
        return dict(mark)
    if hasattr(mark, "__dataclass_fields__"):
        return {f: getattr(mark, f) for f in mark.__dataclass_fields__}
    return {"value": str(mark)}


# ---------------------------------------------------------------------------
# Y3 · 历史版本与切回
# ---------------------------------------------------------------------------

@api_view(["GET"])
def stage_versions(request):
    """GET /api/film-bridge/workbench/versions?project_id=&stage=

    **Y3**：列出该阶段的全部历史版本（每次改稿自动留版）。

    * 数据来源 = 该阶段的**全部锁稿行**（P2-06 的唯一当前锁 + 历史锁）；
    * 每条含：`lock_id` / `artifact_id` / `revision` / `content_hash` / `is_current`
      / `created_at` / `operator` / `superseded_by`；
    * **当前锁**（`is_current=True`）即「正式采用版」（绿勾）；
    * **P5-00-C**：每条另带 `content`（该版本的阶段产物正文，**只读投影**）——
      页面据此做**版本对比视图**，前端**不自行推算**内容差异。
    """
    project_id = (request.query_params.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = (request.query_params.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")

    from core.models import Artifact, CreativeLock

    scope_prefix = "project_id:%s|stage:%s" % (project_id, stage_id)
    rows = []
    for lock in CreativeLock.objects.filter(scope__startswith=scope_prefix).order_by("id"):
        art = Artifact.objects.filter(pk=lock.artifact_id).first()
        content = {}
        if art is not None:
            meta = art.meta if isinstance(art.meta, dict) else {}
            payload = meta.get("payload")
            content = payload if isinstance(payload, dict) else {}
        rows.append({
            "lock_id": lock.id,
            "artifact_id": lock.artifact_id,
            "revision": lock.target_revision,
            "content_hash": lock.target_hash,
            "is_current": bool(lock.is_current),
            "created_at": lock.created_at.isoformat() if lock.created_at else "",
            "operator": lock.operator,
            "reason": lock.reason,
            "supersedes_lock_id": lock.supersedes_id or 0,
            "content": content,
        })
    return Response({"project_id": project_id, "stage": stage_id, "versions": rows})


@api_view(["POST"])
def restore_version(request):
    """POST /api/film-bridge/workbench/restore —— **切回历史版本**（Y3）。

    入参：`{"project_id", "stage", "source_lock_id", "operator"}`

    委托 `revisions.restore_stage`（P3-02）：
    创建**新 head**、旧 Artifact **不覆盖**、清除该阶段 stale。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = str(data.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    try:
        source_lock_id = int(data.get("source_lock_id") or 0)
    except (TypeError, ValueError):
        return _blocked("source_lock_id_invalid", "source_lock_id 必须是整数")
    if source_lock_id <= 0:
        return _blocked("source_lock_id_missing", "缺 source_lock_id（须明确切回哪一版）")

    from core.models import CreativeLock

    source = CreativeLock.objects.filter(pk=source_lock_id).first()
    if source is None:
        return _blocked("lock_not_found", "锁稿行不存在：%d" % source_lock_id, 404)
    if source.project_id != project_id or source.stage != stage_id:
        return _blocked("lock_scope_mismatch",
                        "该锁稿不属于本项目本阶段（project=%r stage=%r）"
                        % (source.project_id, source.stage), 409)

    try:
        result = revisions.restore_stage(
            project_id, stage_id, source_lock_id,
            dependency_manifest_hash=str(source.dependency_manifest_hash or ""),
            operator=str(data.get("operator") or "本人"),
            reason=str(data.get("reason") or "页面切回历史版本"),
        )
    except lock_service.LockConflict as exc:
        return _blocked(exc.code, exc.detail or str(exc), 409)
    except Exception as exc:  # noqa: BLE001
        return _blocked("restore_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "restored_from_lock_id": source_lock_id,
        "new_lock_id": result.lock.id,
        "new_revision": result.lock.revision,
        "artifact_id": result.lock.artifact_id,
        "content_hash": result.lock.target_hash,
    })


# ---------------------------------------------------------------------------
# Y4 / Y5 · 档位与工作模式
# ---------------------------------------------------------------------------

@api_view(["POST"])
def switch_mode(request):
    """POST /api/film-bridge/workbench/mode —— **切档位 / 切工作模式**（Y4 / Y5）。

    入参：`{"project_id", "mode"?, "workflow"?}`

    委托 `collab.switch_cooperation_mode`（P3-03）：
    * **只读** P3-02 锁稿状态，**不改写确认稿**、**不产生 stale**、**不重问**；
    * 非法档位 ⇒ 400 `unknown_mode`（fail-closed）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    target = str(data.get("mode") or "").strip().lower()
    if not target:
        return _blocked("mode_missing", "缺 mode（beginner/advanced/expert）")
    current = str(data.get("current_mode") or "beginner").strip().lower()

    # 已锁稿阶段清单（切档**不得**改写确认稿 ⇒ 由 P3-03 读侧判定）
    stages_with_artifacts = []
    for sid in stages.STAGE_ORDER:
        if revisions.current_stage_artifact(project_id, sid) is not None:
            stages_with_artifacts.append(sid)

    try:
        switched = collab.switch_cooperation_mode(
            current, target,
            project_id=project_id,
            stages_with_artifacts=stages_with_artifacts,
        )
    except collab.CollabError as exc:
        return _blocked("unknown_mode", str(exc))
    except Exception as exc:  # noqa: BLE001
        return _blocked("mode_switch_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    # 记录「当前档位」（**只记档位**，不触碰产物与锁稿 —— P3-03 的切档是只读判定）
    from . import workbench_api as wb_api
    wb_api.set_current_collab_mode(project_id, switched.to_mode, wb_api._current_collab_mode(project_id)[1])

    return Response({
        "project_id": project_id,
        "from_mode": switched.from_mode,
        "to_mode": switched.to_mode,
        "preserved_stages": list(switched.preserved_stages),
        "stale_triggered": switched.stale_triggered,
        "reasks_saved_mode": switched.reasks_saved_mode,
        "cross_stage_goes_sandbox": switched.cross_stage_goes_sandbox,
        "collab": collab.collab_snapshot(switched.to_mode, "guided"),
    })


# ---------------------------------------------------------------------------
# Y5 · 工作模式（guided / quick / free）
# ---------------------------------------------------------------------------

@api_view(["POST"])
def switch_workflow(request):
    """POST /api/film-bridge/workbench/workflow —— **切工作模式**（Y5）。

    入参：`{"project_id", "workflow"}`（`guided` / `quick` / `free`）

    * 委托 `collab.get_workflow`（**fail-closed** 枚举校验，非法模式 ⇒ 400）；
    * 「当前模式」记 `ProjectRegistry.meta.workflow_mode`（**零新增模型、零迁移**）；
    * 切模式**不改写确认稿、不产生 stale、不解除锁稿**（与切档同口径，
      `E-Y5-01`：原项目文件和确认稿保留）；
    * `free` 模式**不走九阶段门禁**（`uses_stage_gate=False`）—— 该事实随响应返回，
      页面据此提示；**不**因此放开任何写面门禁。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    workflow = str(data.get("workflow") or "").strip().lower()
    if not workflow:
        return _blocked("workflow_missing", "缺 workflow（guided/quick/free）")

    try:
        profile = collab.get_workflow(workflow)
    except collab.CollabError as exc:
        return _blocked("unknown_workflow", str(exc))

    from . import workbench_api as wb_api
    wb_api.set_current_workflow(project_id, profile.mode)

    return Response({
        "project_id": project_id,
        "workflow": profile.mode,
        "label": profile.label,
        "uses_stage_gate": profile.uses_stage_gate,
        "keeps_project_artifacts": profile.keeps_project_artifacts,
        "allows_branch_mount": profile.allows_branch_mount,
        "note": ("自由模式不走九阶段门禁与自动推进；原项目文件与确认稿保留"
                 if not profile.uses_stage_gate else
                 "九阶段门禁与自动推进生效；原项目文件与确认稿保留"),
    })


# ---------------------------------------------------------------------------
# Y6 · 本步需求（阶段约束）
# ---------------------------------------------------------------------------

@api_view(["POST"])
def save_constraints(request):
    """POST /api/film-bridge/workbench/constraints —— **保存本步需求**（Y6）。

    入参：`{"project_id", "stage", "items": {...}, "route_id"?}`

    * `saved=True` 的约束才**生效**（P3-04 的硬门禁：未保存不生效）；
    * 落库位置 = 该阶段**当前产物**的 `meta["stage_constraints"]`
      （**零新增模型、零迁移** —— 与 P3-02/03/04/05 同口径）。
    * 约束随出稿进入**真实 payload** 并留 hash（`constraints.attach_constraints_to_manifest`）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = str(data.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    items = data.get("items")
    if items is None:
        return _blocked("items_missing", "缺 items（约束字典；空字典会被拒——请写成明确约束）")
    if not isinstance(items, dict):
        return _blocked("items_invalid", "items 必须是字典")
    if not items:
        # `check_required_inputs` 把**空字典**也判为空 ⇒ 空约束等价于「没有约束」，
        # 而「没有约束」必须表达成**一条明确的事实**（不是 {}）。此处显式拒绝空字典。
        return _blocked("items_empty",
                        "items 为空 —— 「本步无额外要求」请写成一条明确约束"
                        "（如 {\"note\": \"本阶段无额外要求\"}）")

    artifact = revisions.current_stage_artifact(project_id, stage_id)
    if artifact is None:
        return _blocked("stage_artifact_missing",
                        "该阶段还没有已采用的产物，约束无处落库（先出稿并采用）", 409)

    cons = constraints.StageConstraints(
        stage=stage_id, items=items, saved=True,
        source=str(data.get("source") or "manual"),
        route_id=str(data.get("route_id") or ""))

    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    artifact.meta = {**meta, "stage_constraints": {
        "stage": stage_id,
        "items": dict(items),
        "saved": True,
        "source": cons.source,
        "route_id": cons.route_id,
    }}
    artifact.save(update_fields=["meta"])

    # 真实 payload 预览 + hash（让页面能看到「这条约束真的会进 provider 请求」）
    payload = constraints.build_creation_payload(
        stage_id, cons, context={"project_id": project_id})
    serialized = constraints.serialize_creation_payload(payload)
    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "saved": True,
        "items": dict(items),
        "payload_hash": constraints.compute_payload_hash(payload),
        "payload_preview": serialized[:2000],
    })


# ---------------------------------------------------------------------------
# Y7 · 作品路线
# ---------------------------------------------------------------------------

@api_view(["POST"])
def switch_route(request):
    """POST /api/film-bridge/workbench/route —— **切换作品路线**（Y7）。

    入参：`{"project_id", "route_id", "previous_route_id"?}`

    委托 `constraints.switch_route`（P3-04）：
    **复用 P3-02 的 `revisions.propagate_stale`**，不新建路线专用失效逻辑；
    切路线 ⇒ 受影响下游**标脏**（`stale_reason=route_changed`），
    但**不改写**已采用稿（U7 已闭合口径）。

    **路线落库**（B3 闭合）：`route_id` 写入 `ProjectRegistry.meta["route_id"]` ——
    与档位 `cooperation_mode` **同一套存法**（只记设定，不碰产物与锁）。
    出稿时未显式传路线 ⇒ 读这里存的（见 `generation_api.generate_stage`）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    route_id = str(data.get("route_id") or "").strip()
    if not route_id:
        return _blocked("route_id_missing", "缺 route_id")

    # 受控词表校验（B4 闭合）：未知路线 ⇒ fail-closed，不接受任意字符串。
    try:
        route = routes_mod.load_route(route_id)
    except routes_mod.RouteError as exc:
        return _blocked("route_unknown", str(exc))

    upstream = str(data.get("upstream_stage") or "S01").strip().upper()
    from_revision = int(data.get("from_revision") or 0)
    previous = str(data.get("previous_route_id") or "")

    # == 切回原路线 ⇒ 清除 route_changed 造成的标脏（2026-12-12 E2E 修 BUG-05）==
    # 产物与原路线重新一致 ⇒ 标脏的理由不再成立 ⇒ **不**重新标脏。
    # ⇒ 一次误切不再需要重跑 7 个阶段（原来是**不可逆**的）。
    origin = workbench_api.route_origin(project_id)
    revert_to_origin = bool(origin) and route_id == origin

    try:
        switched = constraints.switch_route(
            project_id, route_id,
            previous_route_id=previous,
            upstream_stage=upstream,
            from_revision=from_revision,
            revert_to_origin=revert_to_origin,
        )
    except Exception as exc:  # noqa: BLE001
        return _blocked("route_switch_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    # 落库：只写 meta，不碰产物与锁（与 `cooperation_mode` 同一套存法）。
    try:
        workbench_api.set_current_route(project_id, route_id)
    except Exception as exc:  # noqa: BLE001
        return _blocked("route_persist_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    return Response({
        "project_id": project_id,
        "route_id": switched.route_id,
        "route_label": route.label,
        "aspect_ratio": route.aspect_ratio,
        "target_duration_sec": route.target_duration_sec,
        "previous_route_id": switched.previous_route_id,
        "marked_stale": [_stale_mark_to_dict(m) for m in (switched.stale_marks or [])],
        "reverted": bool(switched.reverted),
        "cleared_stale": list(switched.cleared_stale or []),
        "route_origin_id": workbench_api.route_origin(project_id),
        "note": ("切回原路线：已清除路线变更造成的标脏，产物与路线重新一致"
                 if switched.reverted else
                 "切路线不改写已采用稿；受影响下游标脏（stale_reason=route_changed）"),
    })


# ---------------------------------------------------------------------------
# G-04 · 跳过可选步骤（S03 / S06）
# ---------------------------------------------------------------------------

@api_view(["POST"])
def skip_stage(request):
    """POST /api/film-bridge/workbench/skip —— **跳过本可选步骤**（G-04）。

    入参：`{"project_id", "stage", "reason", "approved_by"}`

    * 只允许跳**可跳阶段**（`stages.SKIPPABLE_STAGES` = S03 / S06）——
      不可跳阶段 ⇒ `stage_not_skippable`（与 `stages.build_skip_record` 同一口径）；
    * `reason` 与 `approved_by` **都必填**（人工闸门不代签，N3）；
    * 落一条 `status=SKIPPED` 的阶段记录（`revisions.record_stage_skip`）：
      - **不建 CreativeLock** ⇒ 不产生绿勾（M1）；
      - **不写 payload** ⇒ 不伪造「已锁正文」；
    * **不触碰**上游或下游的产物与锁 ⇒ S05 的 hash 不变（S06-NO-WRITE-BACK）；
    * 跳过**不改变**已采用稿，也不产生 stale（不是内容修订）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = str(data.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    reason = str(data.get("reason") or "").strip()
    approved_by = str(data.get("approved_by") or "").strip()

    try:
        # 复用 P3-01 定稿的构造器：不可跳阶段 / 缺 reason / 缺 approved_by 都在这里拒绝。
        record = stages.build_skip_record(stage_id, reason=reason, approved_by=approved_by)
    except stages.StageRejected as exc:
        detail = exc.failures[0] if exc.failures else str(exc)
        if "stage_not_skippable" in detail:
            code = "stage_not_skippable"
        elif "原因" in detail:
            code = "skip_reason_required"
        else:
            code = "skip_approved_by_required"
        return _blocked(code, detail)
    except Exception as exc:  # noqa: BLE001
        return _blocked("skip_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    try:
        artifact = revisions.record_stage_skip(project_id, stage_id, record)
    except Exception as exc:  # noqa: BLE001
        return _blocked("skip_record_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "status": "SKIPPED",
        "reason": reason,
        "approved_by": approved_by,
        "counts_as_lock": False,
        "record_artifact_id": artifact.id,
        "created_at": artifact.created_at.isoformat() if artifact.created_at else "",
        "note": "跳过不创建锁稿、不产生绿勾；下游出稿门禁把 SKIPPED 视为已满足",
    })


# ---------------------------------------------------------------------------
# 镜头墙入口 · S09 镜头清单 → ShotPackage → original 链（O0–O3）
# ---------------------------------------------------------------------------

@api_view(["POST"])
def handoff_original(request):
    """POST /api/film-bridge/workbench/handoff-original —— **交接给 original 链**。

    演示脚本第 12 步「切到镜头墙」的**前置**：镜头墙是 **O2 GenerationUnit** 的投影，
    要求 `pipeline_key` 以 `original.` 开头；而九阶段链只产 **S09 的镜头清单** ——
    ShotPackage 只由整链 `generate_chain` 装配，单阶段工作台不产 ⇒ 页面此前**无入口**。

    本端点把这条前置补上（**不新增业务语义**，只做 HTTP 出口）：

    1. 读项目**已锁**的 S09 产物（`revisions.current_stage_artifact`）——没有则拒绝；
    2. 用 `generation.build_shot_package` 装配 ShotPackage，并按 P2-01 校验；
    3. `orchestration.start_original` 起跑 O0–O3（**纯计算**，不碰 GPU）；
    4. 返回 `run_id` —— 页面把它填进镜头墙即可「按镜序展示」。

    ⚠️ **出网许可由人声明，平台不代填**（O0「只核对，不创造许可」）：
    `egress_policy`（`allowed` / `license` / `evidence`）与 `source_ref` 必须由
    调用方显式给出，缺一即拒（fail-closed）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")

    source_ref = data.get("source_ref")
    if not isinstance(source_ref, dict) or not source_ref:
        return _blocked("source_ref_missing",
                        "缺 source_ref（权利来源声明必须由人给出，平台不代填）")
    if str(source_ref.get("origin") or "") != "original":
        return _blocked("source_ref_origin_invalid",
                        "source_ref.origin 只能是 'original'（原创链不接受参考片来源）")
    egress_policy = data.get("egress_policy")
    if not isinstance(egress_policy, dict) or not egress_policy:
        return _blocked("egress_policy_missing",
                        "缺 egress_policy（出网许可必须由人给出，平台不代填）")
    for field in ("allowed", "license", "evidence"):
        if field not in egress_policy:
            return _blocked("egress_policy_incomplete",
                            "egress_policy 缺 %s（出网许可三件套：allowed/license/evidence）" % field)
    approved_by = str(data.get("approved_by") or "").strip()
    if not approved_by:
        return _blocked("approved_by_required", "缺 approved_by（交接是人工闸门，不代签）")

    from . import generation, orchestration

    artifact = revisions.current_stage_artifact(project_id, "S09")
    if artifact is None:
        return _blocked("s09_not_locked",
                        "S09 尚未采用锁稿 —— 镜头清单必须是**已采用**的那一版")
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    payload = meta.get("payload") if isinstance(meta.get("payload"), dict) else {}
    shots = payload.get("shots") or []

    manifest_hash = str(meta.get("manifest_hash") or artifact.checksum)
    try:
        package, shot_set_hash = generation.build_shot_package(
            project_id=project_id,
            toonflow_project_id=project_id,
            shots=shots,
            context_manifest_hash=manifest_hash,
            target_pipeline_version="film.original.nine_stage.v1",
            fps=24,
            aspect=str((routes_mod.load_route(workbench_api.current_route(project_id)).aspect_ratio)
                       if workbench_api.current_route(project_id) else "9:16"),
        )
    except Exception as exc:  # noqa: BLE001
        return _blocked("shot_package_build_failed", "%s: %s" % (type(exc).__name__, exc), 400)

    problems = generation.validate_shot_package(package)
    if problems:
        return _blocked("shot_package_invalid", "；".join(problems))

    # 来源声明补齐两处**事实**（不是许可）：归属哪个项目、包哈希是谁 ——
    # 这两条由本项目自己产生，补上不是「代填权利声明」。
    source_ref = {**source_ref, "project_id": project_id, "shot_set_hash": shot_set_hash}

    try:
        result = orchestration.start_original({
            "shot_package": package,
            "context_manifest": None,
            "reference_bindings": [],
            "source_ref": source_ref,
            "egress_policy": egress_policy,
            "approved": True,
            "approved_by": approved_by,
        })
    except orchestration.OriginalOrchestrationError as exc:
        code = 409 if exc.reason_code == "handoff_approval_missing" else 400
        return _blocked(exc.reason_code, exc.reason_text, code)
    except Exception as exc:  # noqa: BLE001
        return _blocked("original_handoff_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    return Response({
        "project_id": project_id,
        "run_id": result.get("run_id"),
        "pipeline_key": result.get("pipeline_key"),
        "shot_count": len(package.get("shots") or []),
        "shot_set_hash": shot_set_hash,
        "state": result.get("state"),
        "nodes": result.get("nodes"),
        "next_node": result.get("next_node"),
        "approved_by": approved_by,
        "note": "交接成功 —— 把 run_id 填进镜头墙即可「按镜序展示」；"
                "镜头数与顺序由 O2 单元镜序保证与 ShotPackage 一致",
    })


# ---------------------------------------------------------------------------
# Y18 · 已有剧本 / 已有资产 / T1 brief 起步
# ---------------------------------------------------------------------------

@api_view(["POST"])
def import_input(request):
    """POST /api/film-bridge/workbench/import —— **导入起步材料**（Y18）。

    入参：`{"project_id", "input_kind", "content" 或 "source_path",
             "source_version"?, "mapping"?}`

    * `input_kind`：`existing_script` / `existing_asset` / `t1_brief`（P3-05 三类）；
    * **原剧本字节不变**（落 `ImportAnchor` 的 sha256 + 相对路径，不复制正文）；
    * `BYPASSED_IMPORT` 只覆盖 **S01/S02/S04**；**S05/S08 永不跳过**；
    * **导入不创建锁稿**（不伪造绿勾）。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = _require_project(data)
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    input_kind = str(data.get("input_kind") or "").strip().lower()
    if not input_kind:
        return _blocked("input_kind_missing", "缺 input_kind")
    if input_kind not in ("existing_script", "existing_asset", "t1_brief"):
        return _blocked("input_kind_invalid",
                        "input_kind 只能是 existing_script / existing_asset / t1_brief")

    raw_text = data.get("content")
    source_path = str(data.get("source_path") or "").strip()
    if not isinstance(raw_text, str) or not raw_text.strip():
        return _blocked("content_missing", "缺 content（导入正文；不静默用空内容代替）")
    raw = raw_text.encode("utf-8")
    approved_by = str(data.get("approved_by") or data.get("operator") or "").strip()
    if not approved_by:
        # F5-12：导入必须留**真实批准**，不伪造绿勾 ⇒ 缺批准人即拒绝。
        return _blocked("approved_by_missing", "缺 approved_by（导入必须留真实批准，不伪造绿勾）")
    source_version = str(data.get("source_version") or "").strip()
    if input_kind == "t1_brief" and not source_version:
        # F5-3：T1 brief 必须有版本。
        return _blocked("source_version_missing", "T1 brief 必须有 source_version（F5-3）")

    from core.models import Run

    run = Run.objects.create(
        stage="P3", status=Run.Status.RUNNING,
        params={"project_id": project_id, "input_kind": input_kind},
        pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
        definition_snapshot={},
    )

    try:
        anchor = import_anchor.build_anchor(
            input_kind,
            source_path=source_path or ("incoming/%s.txt" % input_kind),
            raw=raw,
            source=str(data.get("source") or "user_import"),
            source_version=source_version,
            mapping=data.get("mapping") if isinstance(data.get("mapping"), dict) else None,
            approved_by=approved_by,
        )
        artifact = import_anchor.register_anchor(run, anchor)
        bypassed = import_anchor.build_bypass_records(
            anchor, reason=str(data.get("reason") or "导入起步材料"))
        # **A1（2026-12-13）**：把 `BYPASSED_IMPORT` 记录**落库** ——
        # 此前只放进 HTTP 响应，下游出稿翻不到 ⇒ 导入后 S05 出稿仍被
        # `upstream_not_locked` 拦住（导入入口的最后一公里）。零迁移（沿用 Artifact 载体）。
        bypass_artifacts = import_anchor.persist_bypass_records(
            run=run, project_id=project_id, anchor=anchor,
            records=bypassed, imported_text=raw_text)
    except import_anchor.ImportAnchorError as exc:
        return _blocked("import_rejected", str(exc))
    except Exception as exc:  # noqa: BLE001
        return _blocked("import_failed", "%s: %s" % (type(exc).__name__, exc), 400)

    return Response({
        "project_id": project_id,
        "input_kind": input_kind,
        "artifact_id": artifact.id,
        "anchor_sha256": anchor.content_hash,
        "source_path": anchor.source_path,
        "approved_by": anchor.approved_by,
        "bypassed_stages": import_anchor.bypassed_stages(input_kind),
        "never_bypassed_stages": import_anchor.never_bypassed_stages(),
        "bypass_records": bypassed,
        "bypass_artifact_ids": [a.id for a in bypass_artifacts],
        "bypass_persisted": True,
        "creates_lock": False,
        "note": "导入不创建锁稿；S05/S08 永不跳过；BYPASSED_IMPORT 记录已落库，下游出稿据此认定上游已满足",
    })
