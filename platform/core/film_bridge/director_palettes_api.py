"""导演风格与色卡 · 本地资料包的 HTTP 出口（复刻洋子工作台 V3.2）。

* `POST /api/film-bridge/director-palettes/scan` —— 挂载资料包目录并返回索引
  （body: `{"root": "<目录绝对路径>"}`）；
* `GET  /api/film-bridge/director-palettes/card` —— 单张卡详情 + 风格锚
  （query: `root` + `path`）。

错误形态沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`。
目录只读、只解析，不执行资料包内容，也不往资料包写任何文件。
"""
from __future__ import annotations

from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import director_palettes


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


@api_view(["POST"])
def director_palettes_scan(request):
    """扫描资料包目录，返回分类与卡片索引。"""
    root = request.data.get("root")
    if not isinstance(root, str) or not root.strip():
        return _blocked("root_invalid", "资料包目录不能为空")
    try:
        index = director_palettes.scan_library_cached(root.strip())
    except director_palettes.DirectorPaletteError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({
        "root": index["root"],
        "categories": index["categories"],
        "cards": index["cards"],
        "cardCount": index["cardCount"],
        "categoryCount": index["categoryCount"],
        "readOnly": True,
        "note": "只读索引：资料包内容未被执行或修改。",
    })


@api_view(["GET"])
def director_palettes_card(request):
    """单张卡详情（含风格锚文本与参考图清单）。"""
    root = request.query_params.get("root")
    path = request.query_params.get("path")
    if not isinstance(root, str) or not root.strip():
        return _blocked("root_invalid", "资料包目录不能为空")
    if not isinstance(path, str) or not path.strip():
        return _blocked("path_invalid", "色卡相对路径不能为空")
    try:
        card = director_palettes.read_card(root.strip(), path.strip())
    except director_palettes.DirectorPaletteError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({"card": card, "readOnly": True})


@api_view(["GET"])
def director_palettes_image(request):
    """取资料包里的图片（色板图 / 影视截图）—— **只读、越界即拒**。"""
    root = request.query_params.get("root")
    path = request.query_params.get("path")
    if not isinstance(root, str) or not root.strip():
        return _blocked("root_invalid", "资料包目录不能为空")
    if not isinstance(path, str) or not path.strip():
        return _blocked("path_invalid", "图片相对路径不能为空")
    try:
        target = director_palettes.resolve_image(root.strip(), path.strip())
    except director_palettes.DirectorPaletteError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    from django.http import FileResponse
    return FileResponse(target.open("rb"), as_attachment=False,
                        content_type=director_palettes.image_content_type(target.name))
