"""P5-02 · 导演风格与色卡的 HTTP 出口（Y10）。

* `GET  /api/film-bridge/palettes` —— 色卡清单（只读；含 catalog_version 与许可字段）；
* `POST /api/film-bridge/palettes/select` —— 多选冲突检测 + 注入 manifest/payload
  （body: `{"palette_ids": [...], "manifest": {...}(可选)}`）；
* `POST /api/film-bridge/palettes/import` —— 自定义导入（**只解析不执行**；
  body: `{"text": "<json>"}`）。

错误形态沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`。
"""
from __future__ import annotations

from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import palettes


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


@api_view(["GET"])
def palettes_list(request):
    """色卡清单（含中性参数、版本、许可）。"""
    try:
        doc = palettes.load_catalog()
    except palettes.PaletteError as exc:
        return _blocked(exc.reason_code, exc.reason_text, 500)
    return Response({
        "schema": doc.get("schema"),
        "catalog_version": doc.get("catalog_version"),
        "notes": doc.get("notes"),
        "palettes": doc["palettes"],
    })


@api_view(["POST"])
def palettes_select(request):
    """多选冲突检测 + 注入 manifest/payload（留 hash）。"""
    ids = request.data.get("palette_ids")
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return _blocked("palette_ids_invalid", "palette_ids 必须为字符串数组")
    manifest = request.data.get("manifest")
    try:
        payload = palettes.build_palette_payload(ids)
        result = {"payload": payload, "conflicts": []}
        if isinstance(manifest, dict):
            result["manifest"] = palettes.attach_palettes_to_manifest(manifest, ids)
        return Response(result)
    except palettes.PaletteError as exc:
        return _blocked(exc.reason_code, exc.reason_text)


@api_view(["POST"])
def palettes_import(request):
    """自定义色卡导入（只解析不执行）。"""
    text = request.data.get("text")
    if not isinstance(text, str) or not text.strip():
        return _blocked("import_empty", "自定义色卡内容为空")
    try:
        card = palettes.import_palette(text)
    except palettes.PaletteError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({"imported": True, "palette": card, "executed": False,
                     "note": "只解析不执行：已做 JSON 解析与 schema 校验，未执行任何代码"})
