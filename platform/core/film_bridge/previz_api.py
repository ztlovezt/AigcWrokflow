"""P4-04：白模预演的 HTTP 出口。

* `POST /api/film-bridge/previz/build` —— 由 ShotPackage 构建预演清单
  （每镜 ≥2 机位关键帧，带 hash，挂 ShotPackage）；
* `POST /api/film-bridge/previz/export` —— 导出关键帧规格落盘（带回执）。

错误形态沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import previz


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _json_body(request) -> dict | None:
    data = request.data
    return data if isinstance(data, dict) and not hasattr(data, "getlist") else None


@api_view(["POST"])
def previz_build(request):
    """POST /api/film-bridge/previz/build —— 构建预演清单。

    入参：`{"shot_package": {...}, "render": false}`
    出参：预演清单（每镜 ≥2 机位关键帧 + hash + 许可块 + output_kind=preview）。
    """
    body = _json_body(request)
    if body is None:
        return _blocked("json_body_required", "请求体必须是 JSON 对象")
    shot_package = body.get("shot_package")
    if not isinstance(shot_package, dict) or not shot_package:
        return _blocked("shot_package_missing", "缺 shot_package")
    try:
        manifest = previz.build_previz_manifest(
            shot_package, render=bool(body.get("render")))
    except previz.PrevizError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(manifest, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def previz_export(request):
    """POST /api/film-bridge/previz/export —— 导出关键帧规格落盘。

    入参：`{"shot_package": {...}, "out_dir"?}`（默认 `platform/out/previz/<shot_set_hash 前 12 位>`）
    出参：导出回执（文件清单 + sha256 + manifest 哈希）。
    """
    body = _json_body(request)
    if body is None:
        return _blocked("json_body_required", "请求体必须是 JSON 对象")
    shot_package = body.get("shot_package")
    if not isinstance(shot_package, dict) or not shot_package:
        return _blocked("shot_package_missing", "缺 shot_package")
    try:
        manifest = previz.build_previz_manifest(
            shot_package, render=bool(body.get("render")))
    except previz.PrevizError as exc:
        return _blocked(exc.reason_code, exc.reason_text)

    out_dir = str(body.get("out_dir") or "").strip()
    if not out_dir:
        from pathlib import Path
        repo_root = Path(__file__).resolve().parents[3]
        out_dir = str(repo_root / "platform" / "out" / "previz"
                      / (manifest["shot_set_hash"][:12]))
    try:
        index = previz.export_previz_keyframes(manifest, out_dir)
    except previz.PrevizError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(index, status=status.HTTP_201_CREATED)
