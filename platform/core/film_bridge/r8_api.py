"""A4 / U6(R8) / N6 的 HTTP 出口：R8 正式拼回。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import r8_final


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _json_only(request) -> Response | None:
    if request.content_type and "application/json" not in request.content_type:
        return _blocked("json_body_required", "请求体必须是 JSON")
    return None


@api_view(["POST"])
def assemble_r8(request):
    """POST /api/film-bridge/assembly/r8 —— **R8 正式拼回**（2K + release + Final 回执）。"""
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = request.data if isinstance(request.data, dict) else {}
    try:
        run_id = int(data.get("run_id"))
    except (TypeError, ValueError):
        return _blocked("run_id_invalid", "run_id 必须是整数")
    if run_id <= 0:
        return _blocked("run_id_invalid", "run_id 必须是正整数")
    try:
        result = r8_final.assemble_final(
            run_id,
            operator=str(data.get("operator") or "本人"),
            approved_by=str(data.get("approved_by") or ""),
            allow_partial=bool(data.get("allow_partial") or False),
            partial_decision_id=(
                int(data["partial_decision_id"])
                if data.get("partial_decision_id") not in (None, "") else None),
            target_width=int(data.get("target_width") or r8_final.DEFAULT_WIDTH),
            target_height=int(data.get("target_height") or r8_final.DEFAULT_HEIGHT),
        )
    except (TypeError, ValueError) as exc:
        return _blocked("invalid_parameter", str(exc))
    except r8_final.R8Error as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(result, status=status.HTTP_201_CREATED)
