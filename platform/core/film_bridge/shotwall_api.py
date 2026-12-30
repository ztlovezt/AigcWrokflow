"""P4-06：镜头墙与重拍的 HTTP 出口。

* `GET  /api/film-bridge/shotwall?run_id=` —— 镜头墙投影（只读）；
* `POST /api/film-bridge/shotwall/retake` —— 单镜重拍（只新增版本）；
* `POST /api/film-bridge/shotwall/skip` —— 缺镜跳过（需人工确认）。

错误形态沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import shotwall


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


@api_view(["GET"])
def shotwall_overview(request):
    """GET /api/film-bridge/shotwall?run_id= —— 镜头墙（只读投影）。"""
    run_id = _run_id_from(request.query_params)
    if not run_id:
        return _blocked("run_id_missing", "缺 run_id")
    try:
        return Response(shotwall.shot_wall(run_id))
    except shotwall.ShotWallError as exc:
        code = status.HTTP_404_NOT_FOUND if exc.reason_code == "run_not_found" \
            else status.HTTP_400_BAD_REQUEST
        return _blocked(exc.reason_code, exc.reason_text, code)


@api_view(["POST"])
def shotwall_retake(request):
    """POST /api/film-bridge/shotwall/retake —— 单镜重拍（只新增版本）。

    入参：`{"run_id", "unit_id", "operator"}`。
    ⚠️ **真实出片**（本地 ComfyUI，单 GPU 串行，分钟级）。
    """
    if not isinstance(request.data, dict):
        return _blocked("json_body_required", "请求体必须是 JSON 对象")
    body = request.data
    run_id = _run_id_from(body)
    if not run_id:
        return _blocked("run_id_missing", "缺 run_id")
    unit_id = str(body.get("unit_id") or "").strip()
    if not unit_id:
        return _blocked("unit_id_missing", "缺 unit_id")
    operator = str(body.get("operator") or "").strip()
    try:
        result = shotwall.retake_unit(run_id, unit_id, operator=operator)
    except shotwall.ShotWallError as exc:
        code = status.HTTP_409_CONFLICT if exc.reason_code in (
            "plan_not_frozen", "claim_failed") else status.HTTP_400_BAD_REQUEST
        return _blocked(exc.reason_code, exc.reason_text, code)
    except Exception as exc:  # noqa: BLE001 —— 出片失败 fail-closed
        return _blocked("retake_failed", "%s: %s" % (type(exc).__name__, exc), 500)
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def shotwall_skip(request):
    """POST /api/film-bridge/shotwall/skip —— 缺镜跳过（**需人工确认**）。

    入参：`{"run_id", "shot_id", "approved_by", "reason"?}`。
    """
    if not isinstance(request.data, dict):
        return _blocked("json_body_required", "请求体必须是 JSON 对象")
    body = request.data
    run_id = _run_id_from(body)
    if not run_id:
        return _blocked("run_id_missing", "缺 run_id")
    shot_id = str(body.get("shot_id") or "").strip()
    if not shot_id:
        return _blocked("shot_id_missing", "缺 shot_id")
    approved_by = str(body.get("approved_by") or "").strip()
    reason = str(body.get("reason") or "").strip()
    try:
        result = shotwall.skip_shot(run_id, shot_id,
                                    approved_by=approved_by, reason=reason)
    except shotwall.ShotWallError as exc:
        code = status.HTTP_409_CONFLICT if exc.reason_code == "shot_already_generated" \
            else status.HTTP_400_BAD_REQUEST
        return _blocked(exc.reason_code, exc.reason_text, code)
    return Response(result, status=status.HTTP_201_CREATED)
