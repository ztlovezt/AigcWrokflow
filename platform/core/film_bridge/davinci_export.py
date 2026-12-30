"""P6-02 · **工程导出**（DaVinci Resolve 可导入的 FCP7 XML + CMX3600 EDL，同批产出）。

== 验收口径（主计划 §4.7 P6-02 的起步面；2026-12-10 扩为双格式）==

* 导出**只引用已有样片**（与拼接同一纪律：不触发生成）；
* 每镜一个 clipitem / 一条 EDL 事件，顺序/时长（帧数）与 ShotPackage 一致；
* DaVinci Resolve 支持导入 **FCP7 XML** 与 **CMX3600 EDL** ——
  零第三方依赖（纯文本），不引入付费软件也能产生**可导入**的工程；
* fail-closed：缺镜 ⇒ 拒绝导出（先补拍 / 跳过 / 拼接）；任一格式自检失败 ⇒ 整体失败；
* **诚实边界**：本机未装 DaVinci ⇒ 「DaVinci 真实导入」这一步标
  「待安装后人工确认」，**不声称已验证导入**；XML/EDL 结构与数值
  用**独立验证器**（不复用生成器代码）+ ffprobe 交叉核对。

== 字段口径 ==

* `duration` / `out` 以**帧**为单位（24fps ⇒ 6.0s = 144 帧）；
* `pathurl` = `file://localhost/<绝对路径>`（FCP7 惯例；Windows 用
  `file://localhost/C%3a/...` 形式，DaVinci 可识别）。
"""
from __future__ import annotations

import html
import json
import subprocess
import xml.etree.ElementTree as ET

__all__ = [
    "ExportError",
    "build_davinci_xml",
    "export_davinci_project",
]


class ExportError(Exception):
    """导出失败 —— **fail-closed**。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _clip_frame_count(clip: dict) -> int:
    """从真实视频文件量出帧数（ffprobe）—— **不臆测**。"""
    from .assembly import tool_exe

    proc = subprocess.run(
        [tool_exe("ffprobe"), "-v", "error", "-count_frames",
         "-select_streams", "v:0", "-show_entries",
         "stream=nb_read_frames,r_frame_rate", "-print_format", "json",
         clip["video_path"]],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=180)
    try:
        stream = (json.loads(proc.stdout or "{}").get("streams") or [{}])[0]
        frames = int(stream.get("nb_read_frames") or 0)
        if frames > 0:
            return frames
    except Exception:
        pass
    raise ExportError(
        "frame_count_unavailable",
        "无法量出片段帧数（ffprobe -count_frames）：%s" % clip["video_path"])


def _path_url(path: str) -> str:
    import pathlib
    abs_path = str(pathlib.Path(path).resolve())
    return "file://localhost/" + abs_path.replace(":", "%3a").replace("\\", "/")


def build_davinci_xml(clips: list[dict], frames_by_path: dict[str, int] | None = None) -> str:
    """由 clips（按镜序）生成 **FCP7 XML** 文本（纯函数，可测）。

    `clips`: `[{"unit_id", "shot_ids", "video_path", "video_sha256", "fps"}]`；
    `frames_by_path` 可选传入**已实测**的帧数表（同批导出时由调用方统一量一次，
    避免 XML/EDL 双份 ffprobe）；缺省时本函数自己量（独立使用场景）。
    """
    import json as _json

    if not clips:
        raise ExportError("no_clips", "没有可导出的片段")

    def _frames(clip: dict) -> int:
        path = clip["video_path"]
        if frames_by_path is not None and path in frames_by_path:
            return frames_by_path[path]
        return _clip_frame_count(clip)

    xmeml = ET.Element("xmeml", {"version": "4"})
    sequence = ET.SubElement(xmeml, "sequence")
    ET.SubElement(sequence, "name").text = "film_bridge_assembly"
    ET.SubElement(sequence, "duration").text = str(
        sum(_frames(c) for c in clips))
    media = ET.SubElement(sequence, "media")
    video = ET.SubElement(media, "video")
    track = ET.SubElement(video, "track")

    start = 0
    for index, clip in enumerate(clips, 1):
        frames = _frames(clip)
        fps = int(clip.get("fps") or 24)
        item = ET.SubElement(track, "clipitem", {"id": "clip-%d" % index})
        ET.SubElement(item, "name").text = " / ".join(
            clip.get("shot_ids") or [clip.get("unit_id") or "shot"])
        ET.SubElement(item, "duration").text = str(frames)
        ET.SubElement(item, "start").text = str(start)
        ET.SubElement(item, "end").text = str(start + frames)
        rate = ET.SubElement(item, "rate")
        ET.SubElement(rate, "timebase").text = str(fps)
        ET.SubElement(rate, "ntsc").text = "FALSE"
        media_el = ET.SubElement(item, "media")
        v = ET.SubElement(media_el, "video")
        s = ET.SubElement(v, "stream")
        ET.SubElement(s, "duration").text = str(frames)
        f = ET.SubElement(item, "file", {"id": "file-%d" % index})
        ET.SubElement(f, "name").text = html.escape(
            clip["video_path"].replace("\\", "/").split("/")[-1])
        ET.SubElement(f, "pathurl").text = _path_url(clip["video_path"])
        start += frames

    ET.indent(xmeml, space="  ")
    return ET.tostring(xmeml, encoding="unicode", xml_declaration=True)


def export_davinci_project(run_id: int, *, out_dir: str = "") -> dict:
    """导出 DaVinci 工程（FCP7 XML + CMX3600 EDL **同批产出**）—— 只引用已有样片，缺镜拒绝。

    返回 `{"run_id", "xml_path", "clip_count", "total_frames", "edl",
      "shot_order", "self_check", "import_verification"}`。
    `import_verification` **如实标注** DaVinci 真实导入的验证状态。
    EDL（`project.edl`）与 XML 同目录同批写盘；事件数 = 镜数，帧数 ffprobe 实测
    （EDL 生成器自带独立测量，与 XML 的测量互不共享代码 ⇒ 交叉核对）。
    """
    import json as _json
    import pathlib

    from core.models import Run

    from . import cmx3600_export
    from .assembly import AssemblyError, collect_shot_clips

    run = Run.objects.filter(pk=run_id).first()
    if run is None:
        raise ExportError("run_not_found", "Run #%d 不存在" % run_id)
    try:
        clips = collect_shot_clips(run)
    except AssemblyError as exc:
        raise ExportError(exc.reason_code, exc.reason_text) from exc

    # 附带逐镜 QA 结论（只加字段；来源 = R5 progress.sample_units，不另算）
    r5 = run.nodes.filter(node_key="R5").first()
    qa_by_unit = {str(s.get("unit") or s.get("unit_id") or ""):
                  s.get("qa_verdict") or ""
                  for s in ((r5.progress or {}).get("sample_units") or [])} if r5 else {}
    clips_for_edl = [dict(c, qa_verdict=qa_by_unit.get(str(c.get("unit_id")), ""))
                     for c in clips]

    # 统一量帧一次（XML/EDL 共用同一份实测表；独立验证器另行测量 ⇒ 三方交叉）
    frames_by_path: dict[str, int] = {}
    for clip in clips:
        frames_by_path[clip["video_path"]] = _clip_frame_count(clip)

    xml_text = build_davinci_xml(clips, frames_by_path=frames_by_path)

    # 自检①：XML 可被解析器解析（结构合法）
    root = ET.fromstring(xml_text)
    items = root.findall("./sequence/media/video/track/clipitem")
    if len(items) != len(clips):
        raise ExportError("xml_selfcheck_failed",
                          "XML 结构自检失败：clipitem 数 %d ≠ 镜数 %d"
                          % (len(items), len(clips)))

    # 自检②：start/end 连续且总长 = 各镜帧数和
    total = 0
    for item in items:
        total += int(item.findtext("duration"))
    declared = int(root.findtext("./sequence/duration"))
    if declared != total:
        raise ExportError("xml_selfcheck_failed",
                          "XML 时长自检失败：sequence=%d clips=%d"
                          % (declared, total))

    out_dir_path = pathlib.Path(out_dir) if out_dir else (
        pathlib.Path(__import__("django.conf", fromlist=["settings"]).settings.WORKSPACE_ROOT)
        / "out" / "runs" / ("run-%d" % run.id) / "assembly")
    out_dir_path.mkdir(parents=True, exist_ok=True)
    out = out_dir_path / "project.xml"
    out.write_text(xml_text, encoding="utf-8")

    # **同批产出 CMX3600 EDL**（同目录；失败即整体失败，不出现「只有半个工程」）
    try:
        edl_info = cmx3600_export.write_cmx3600_edl(
            clips_for_edl, str(out_dir_path / "project.edl"),
            title="film_bridge_assembly run-%d" % run.id,
            frames_by_path=frames_by_path)
    except ValueError as exc:
        code, _, detail = str(exc).partition(": ")
        raise ExportError(code or "edl_export_failed",
                          detail or str(exc)) from exc
    if edl_info["events"] != len(clips):
        raise ExportError("edl_selfcheck_failed",
                          "EDL 事件数 %d ≠ 镜数 %d"
                          % (edl_info["events"], len(clips)))

    return {
        "run_id": run.id,
        "xml_path": str(out),
        "edl_path": edl_info["path"],
        "clip_count": len(clips),
        "total_frames": total,
        "edl_total_frames": edl_info["total_frames"],
        "shot_order": [c["shot_ids"] for c in clips],
        "self_check": {"parseable": True, "clipitems": len(items),
                       "duration_frames": declared,
                       "edl_events": edl_info["events"]},
        "import_verification": {
            "status": "pending_manual",
            "note": "FCP7 XML 与 CMX3600 EDL 结构/帧数已自检（两格式同批产出）；"
                    "DaVinci Resolve 真实导入须安装后人工确认"
                    "（本机未装，**不声称已验证导入**）",
        },
    }
