"""P5-08 / P6-02 的 HTTP 出口：拼接与 DaVinci 工程导出。"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import assembly, davinci_export


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _json_only(request) -> Response | None:
    if request.content_type and "application/json" not in request.content_type:
        return _blocked("json_body_required", "请求体必须是 JSON")
    return None


def _run_id(data) -> tuple[int | None, Response | None]:
    raw = data.get("run_id")
    try:
        return int(raw), None
    except (TypeError, ValueError):
        return None, _blocked("run_id_invalid", "run_id 必须是整数")


@api_view(["POST"])
def assemble(request):
    """POST /api/film-bridge/assembly/assemble —— **一键拼接**（只排已有视频）。"""
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = request.data if isinstance(request.data, dict) else {}
    run_id, err = _run_id(data)
    if err is not None:
        return err
    try:
        result = assembly.assemble_run(run_id, operator=str(data.get("operator") or "本人"))
    except assembly.AssemblyError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def export_davinci(request):
    """POST /api/film-bridge/assembly/export-davinci —— 导出 DaVinci 工程（FCP7 XML）。"""
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = request.data if isinstance(request.data, dict) else {}
    run_id, err = _run_id(data)
    if err is not None:
        return err
    try:
        result = davinci_export.export_davinci_project(run_id)
    except davinci_export.ExportError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def davinci_project_files(request):
    """GET /api/film-bridge/assembly/davinci-files?run_id=<id>

    **负责人在 GUI 里导入 DaVinci 时的「工程文件清单」**（只读，不产生新产物）：

    返回两份工程文件的**绝对路径** + 帧数 + 镜数 + 导入指引要点，
    供前端渲染「在 DaVinci Resolve 中导入」对话框（负责人照着点即可）。

    **诚实边界**：本机未装 Resolve ⇒ `import_verification.status` 恒为
    `pending_manual`，**不声称已验证导入**。
    """
    run_id, err = _run_id(request.query_params)
    if err is not None:
        return err
    try:
        result = davinci_export.export_davinci_project(run_id)
    except davinci_export.ExportError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({
        "run_id": run_id,
        "xml_path": result["xml_path"],
        "edl_path": result.get("edl_path"),
        "clip_count": result["clip_count"],
        "total_frames": result["total_frames"],
        "self_check": result.get("self_check"),
        "import_verification": result.get("import_verification"),
        "import_guide": [
            "1. 安装 DaVinci Resolve（免费版即可）：https://www.blackmagicdesign.com/products/davinciresolve",
            "2. 打开 Resolve → File → Import → Timeline → 选 XML 或 EDL",
            "3. 把下方「工程文件路径」粘进文件对话框的路径栏（Windows：Ctrl+V）",
            "4. 核对时间线：片段数应等于镜数、时长应等于总帧数 ÷ 24 fps、音轨存在",
            "5. 截图回传；Agent 收到截图后把 import_verification 从 pending_manual 改为已验证",
        ],
    }, status=status.HTTP_200_OK)


@api_view(["POST"])
def open_davinci_folder(request):
    """POST /api/film-bridge/assembly/open-folder —— **打开工程文件所在文件夹**。

    只做「在操作系统文件管理器里定位目录」这一件事：
    * **不删除、不移动、不改写**任何文件；
    * Windows 用 `explorer.exe`，macOS 用 `open`，Linux 用 `xdg-open`；
    * 目录不存在 ⇒ fail-closed（400），不静默。
    """
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = request.data if isinstance(request.data, dict) else {}
    run_id, err = _run_id(data)
    if err is not None:
        return err
    try:
        result = davinci_export.export_davinci_project(run_id)
    except davinci_export.ExportError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    folder = pathlib.Path(result["xml_path"]).parent
    if not folder.is_dir():
        return _blocked("project_folder_missing", "工程文件目录不存在：%s" % folder)
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(folder))  # noqa: S606 —— 打开文件夹，不做文件操作
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except OSError as exc:
        return _blocked("open_folder_failed", "打开文件夹失败：%s" % exc)
    return Response({"opened": str(folder), "xml_path": result["xml_path"],
                     "edl_path": result.get("edl_path")}, status=status.HTTP_200_OK)
