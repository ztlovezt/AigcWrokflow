"""P5-09 的只读 HTTP 出口：工作区映射与单资产解析。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import workspace_mapping


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _project_id(request) -> tuple[str, Response | None]:
    pid = str(request.query_params.get("project_id") or "").strip()
    if not pid:
        return "", _blocked("project_id_missing", "缺 project_id")
    return pid, None


@api_view(["GET"])
def workspace_map(request):
    """GET /api/film-bridge/workspace/map?project_id=<id> —— **只读**工作区映射。"""
    pid, err = _project_id(request)
    if err is not None:
        return err
    try:
        result = workspace_mapping.build_workspace_map(pid)
    except workspace_mapping.WorkspaceMappingError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(result, status=status.HTTP_200_OK)


@api_view(["GET"])
def workspace_resolve(request):
    """GET /api/film-bridge/workspace/resolve?project_id=<id>&asset_key=<key> —— 单资产解析。"""
    pid, err = _project_id(request)
    if err is not None:
        return err
    key = str(request.query_params.get("asset_key") or "").strip()
    if not key:
        return _blocked("asset_key_missing", "缺 asset_key")
    try:
        result = workspace_mapping.resolve_workspace_asset(pid, key)
    except workspace_mapping.WorkspaceMappingError as exc:
        code = 404 if exc.reason_code in ("asset_not_selected", "asset_file_missing") else 400
        return _blocked(exc.reason_code, exc.reason_text, code)
    return Response(result, status=status.HTTP_200_OK)
