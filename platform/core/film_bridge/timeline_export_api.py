"""剪辑工程的 HTTP 出口（平台侧）。

* ``POST /api/film-bridge/timeline/export`` —— 导出成片 + 达芬奇工程；
* ``POST /api/film-bridge/timeline/adopt`` —— 采用一镜（把样片复制进项目媒体池）。

错误形态沿用平台惯例 ``{"blocked": true, "reason_code", "reason_text"}``。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import timeline_export


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _run_id_from(data) -> int:
    try:
        return int(str(data.get("run_id") or "").strip())
    except (TypeError, ValueError):
        return 0


@api_view(["POST"])
def timeline_export_view(request):
    """POST /api/film-bridge/timeline/export —— 导出剪辑工程。

    入参：``{"project_id", "workspace_dir", "plan", "targets"}``。
    ``targets`` 省略时两个产物都出（成片 + 达芬奇工程）。
    """
    data = request.data or {}
    workspace_dir = str(data.get("workspace_dir") or "").strip()
    plan = data.get("plan") or {}
    if not workspace_dir:
        return _blocked("workspace_dir_missing", "缺 workspace_dir")
    if not isinstance(plan, dict) or not plan:
        return _blocked("plan_missing", "缺剪辑工程内容")
    targets = data.get("targets")
    if targets is not None and not isinstance(targets, list):
        return _blocked("targets_invalid", "targets 必须是数组")
    try:
        result = timeline_export.export_timeline(
            plan=plan, workspace_dir=workspace_dir, targets=targets)
    except timeline_export.TimelineExportError as exc:
        code = status.HTTP_404_NOT_FOUND if exc.reason_code in ("media_missing", "source_missing") \
            else status.HTTP_400_BAD_REQUEST
        return _blocked(exc.reason_code, exc.reason_text, code)
    return Response(result)


@api_view(["POST"])
def timeline_adopt_view(request):
    """POST /api/film-bridge/timeline/adopt —— 采用一镜（复制进项目媒体池）。

    入参：``{"project_id", "workspace_dir", "run_id", "shot_id"}``。
    """
    data = request.data or {}
    workspace_dir = str(data.get("workspace_dir") or "").strip()
    shot_id = str(data.get("shot_id") or "").strip()
    run_id = _run_id_from(data)
    if not workspace_dir:
        return _blocked("workspace_dir_missing", "缺 workspace_dir")
    if not run_id:
        return _blocked("run_id_missing", "缺 run_id")
    if not shot_id:
        return _blocked("shot_id_missing", "缺 shot_id")
    try:
        result = timeline_export.adopt_shot_media(
            workspace_dir=workspace_dir, run_id=run_id, shot_id=shot_id)
    except timeline_export.TimelineExportError as exc:
        code = status.HTTP_404_NOT_FOUND if exc.reason_code in ("shot_not_found", "source_missing") \
            else status.HTTP_400_BAD_REQUEST
        return _blocked(exc.reason_code, exc.reason_text, code)
    return Response(result)
