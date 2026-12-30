"""项目登记的 **bridge API 出口**（写侧唯一入口）。

**定位**：宿主（fork）把**工作区标识**交上来，平台登记后**回传 `project_id`**。
前端此后一律用回传的 id 去读阶段事实，**不再自行编 id**。

**这是本轮唯一新增的写端点**，写的是 `ProjectRegistry`（映射表），
**不碰** Artifact / CreativeLock / Decision 等创作事实（D2 不双写）。

**fail-closed**：缺 `workspace_key` ⇒ 400 `workspace_key_missing`；
规范化后为空 / 超长 ⇒ 400 `workspace_key_invalid`。**不**兜底生成随机 id。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import projects


@api_view(["POST"])
def register_project(request):
    """POST /api/film-bridge/projects/register —— 登记项目并回传 `project_id`。

    入参：`{"workspace_key": "<账号/容器前缀 + 工作区>", "display_name": "可选"}`
    出参：`{"project_id", "workspace_key", "display_name", "created", "created_at"}`

    **幂等**：同一 `workspace_key` 重复登记返回同一个 `project_id`，
    `created=false`，不产生第二行。
    """
    body = request.data if isinstance(request.data, dict) else {}
    raw_key = body.get("workspace_key")
    if not isinstance(raw_key, str) or not raw_key.strip():
        return Response(
            {"blocked": True, "reason_code": "workspace_key_missing",
             "reason_text": "缺 workspace_key（项目 id 由平台登记后回传，不接受前端自编）"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    display_name = body.get("display_name")
    meta = body.get("meta")
    try:
        result = projects.register_project(
            raw_key,
            display_name if isinstance(display_name, str) else "",
            meta if isinstance(meta, dict) else None,
        )
    except projects.ProjectKeyError as exc:
        return Response(
            {"blocked": True, "reason_code": "workspace_key_invalid",
             "reason_text": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(result.as_dict())


@api_view(["GET"])
def lookup_project(request):
    """GET /api/film-bridge/projects/lookup?project_id=<id> —— 查登记信息（只读）。

    查不到 ⇒ 404 `project_not_registered`（**不**兜底返回空壳）。
    """
    project_id = (request.query_params.get("project_id") or "").strip()
    try:
        project_id = projects.validate_project_id(project_id)
    except projects.ProjectKeyError as exc:
        return Response(
            {"blocked": True, "reason_code": "project_id_invalid",
             "reason_text": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    row = projects.lookup_project(project_id)
    if row is None:
        return Response(
            {"blocked": True, "reason_code": "project_not_registered",
             "reason_text": "project_id 未登记：%s" % project_id},
            status=status.HTTP_404_NOT_FOUND,
        )
    return Response({
        "project_id": row.project_id,
        "workspace_key": row.workspace_key,
        "display_name": row.display_name,
        "created_at": row.created_at.isoformat() if row.created_at else "",
    })


@api_view(["GET"])
def list_projects(request):
    """GET /api/film-bridge/projects/list —— 列出**同租户前缀**下的登记项目（只读）。

    入参：`{"workspace_key_prefix": "账号/容器前缀", "limit": 20}`

    * **前缀必填**：缺 ⇒ 400 `workspace_key_prefix_missing`。`workspace_key`
      按既有口径必须已含账号/容器前缀，无条件返回全量 ⇒ **跨账号泄漏**。
    * **只投影登记信息与聚合计数**，**不含任何稿件正文**（正文走 stage-artifact）。
    * 进度摘要**实时聚合**锁稿与跳过记录，**不**在登记表上冗余存一份（D2 不双写）。
    """
    prefix = (request.query_params.get("workspace_key_prefix") or "").strip()
    if not prefix:
        return Response(
            {"blocked": True, "reason_code": "workspace_key_prefix_missing",
             "reason_text": "缺 workspace_key_prefix（项目列表按租户前缀过滤，不提供全量）"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        raw_limit = int(request.query_params.get("limit") or projects.PROJECT_LIST_DEFAULT_LIMIT)
    except (TypeError, ValueError):
        raw_limit = projects.PROJECT_LIST_DEFAULT_LIMIT

    try:
        rows = projects.list_projects(prefix, raw_limit)
    except projects.ProjectKeyError as exc:
        return Response(
            {"blocked": True, "reason_code": "workspace_key_prefix_invalid",
             "reason_text": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    from . import revisions, stages

    defs = stages.load_all()
    total = len(defs)
    payload = []
    for row in rows:
        locked = 0
        skipped = 0
        for stage_id in defs:
            if revisions.current_stage_artifact(row.project_id, stage_id) is not None:
                locked += 1
            elif revisions.current_skipped_record(row.project_id, stage_id) is not None:
                skipped += 1
        payload.append({
            "project_id": row.project_id,
            "workspace_key": row.workspace_key,
            "display_name": row.display_name,
            "created_at": row.created_at.isoformat() if row.created_at else "",
            "updated_at": row.updated_at.isoformat() if row.updated_at else "",
            "stage_progress": {"locked": locked, "skipped": skipped, "total": total},
        })
    return Response(payload)
