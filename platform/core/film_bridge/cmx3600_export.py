"""P6-02 · **CMX3600 EDL 导出**（DaVinci Resolve / Premiere 可导入的剪辑表）。

== 口径来源（复用 Toonflow EDL 口径，代码自撰 L-SELF）==

格式约定复刻 fork 侧 `packages/nodes/trumanMap/src/shotList.ts::createEdl`：

* `TITLE: <标题(截 70 字)>` + `FCM: NON-DROP FRAME` + 空行；
* 每镜一条事件：`NNN  AX       <轨>    C        src_in src_out rec_in rec_out`
  （事件号 3 位、reel=AX、转场=C、4 个 `HH:MM:SS:FF` 时间码）；
* 记录时间码从 **01:00:00:00** 起（Toonflow 口径 hours=1），逐镜连续累加；
* 注释行：`* FROM CLIP NAME: <样片文件名>`（剪辑软件按名关联）、
  `* LOC: <rec_in> YELLOW <镜号>`（镜头标记）、`* COMMENT: QA verdict=…`；
* 行尾 `\r\n`（CMX3600 惯例）；fps=24。

与 Toonflow 预演口径的**一处差异**（本项目样片含音轨）：轨道列 `V` → `AV`
（CMX3600 规范内的多轨标记，DaVinci/Premiere 接受；事件数仍 = 镜数）。

== 纪律 ==

* 只引用已有样片、缺镜拒绝（与拼接/导出同一 fail-closed 纪律）；
* 帧数用 ffprobe **本文件独立实测**（不 import davinci_export 的测量函数，
  与 XML 生成器、独立验证器三方互不共享测量代码 ⇒ 交叉核对才有意义）；
* 本文件不声称「DaVinci 已验证导入」——GUI 导入仍标 pending_manual。
"""
from __future__ import annotations

import json
import subprocess

__all__ = [
    "build_cmx3600_edl",
    "write_cmx3600_edl",
    "measured_frames",
]

_EDL_FPS = 24
_REC_START_FRAMES = 1 * 3600 * _EDL_FPS  # 01:00:00:00（Toonflow 口径）


def measured_frames(video_path: str) -> int:
    """ffprobe 独立量帧（`-count_frames`）—— 本文件自己的测量实现。"""
    from .assembly import tool_exe

    proc = subprocess.run(
        [tool_exe("ffprobe"), "-v", "error", "-count_frames",
         "-select_streams", "v:0", "-show_entries",
         "stream=nb_read_frames", "-print_format", "json",
         video_path],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=180)
    try:
        stream = (json.loads(proc.stdout or "{}").get("streams") or [{}])[0]
        frames = int(stream.get("nb_read_frames") or 0)
        if frames > 0:
            return frames
    except Exception:
        pass
    raise ValueError("frame_count_unavailable: %s" % video_path)


def _tc(frames: int) -> str:
    """帧数 → `HH:MM:SS:FF`（非 drop frame，fps=24）。"""
    fps = _EDL_FPS
    pad = lambda v: "%02d" % v  # noqa: E731
    return "%s:%s:%s:%s" % (
        pad(frames // (3600 * fps)),
        pad((frames // (60 * fps)) % 60),
        pad((frames // fps) % 60),
        pad(frames % fps))


def _one_line(value: str) -> str:
    return " ".join((value or "").split())


def build_cmx3600_edl(clips: list[dict], *, title: str = "film_bridge_assembly",
                      frames_by_path: dict[str, int] | None = None) -> str:
    """由 clips（按镜序）生成 **CMX3600 EDL** 文本（纯函数，可测）。

    `clips`: `[{"unit_id", "shot_ids", "video_path", "qa_verdict"(可选)}]`
    帧数逐镜 ffprobe 实测（`frames_by_path` 可传已实测表，同批导出时统一量一次）；
    记录侧从 01:00:00:00 起连续累加。
    """
    if not clips:
        raise ValueError("no_clips: 没有可导出的片段")

    def _frames(path: str) -> int:
        if frames_by_path is not None and path in frames_by_path:
            return frames_by_path[path]
        return measured_frames(path)

    lines = ["TITLE: %s" % _one_line(title)[:70],
             "FCM: NON-DROP FRAME", ""]
    rec = _REC_START_FRAMES
    for index, clip in enumerate(clips, 1):
        path = clip["video_path"]
        frames = _frames(path)
        if frames <= 0:
            raise ValueError("empty_clip: %s" % path)
        src_in, src_out = 0, frames
        rec_in, rec_out = rec, rec + frames
        shot = _one_line(" ".join(clip.get("shot_ids") or [clip.get("unit_id") or "shot"]))
        lines.append(
            "%03d  AX       AV    C        %s %s %s %s" % (
                index, _tc(src_in), _tc(src_out), _tc(rec_in), _tc(rec_out)))
        lines.append("* FROM CLIP NAME: %s"
                     % path.replace("\\", "/").split("/")[-1])
        lines.append("* LOC: %s YELLOW  %s" % (_tc(rec_in), shot))
        verdict = _one_line(str(clip.get("qa_verdict") or ""))
        if verdict:
            lines.append("* COMMENT: QA verdict=%s" % verdict)
        lines.append("")
        rec = rec_out
    return "\r\n".join(lines)


def write_cmx3600_edl(clips: list[dict], out_path: str, *,
                      title: str = "film_bridge_assembly",
                      frames_by_path: dict[str, int] | None = None) -> dict:
    """生成并落盘 EDL；返回 `{events, total_frames, path}` 供同批导出回填。"""
    import pathlib

    text = build_cmx3600_edl(clips, title=title, frames_by_path=frames_by_path)
    out = pathlib.Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.encode("ascii", errors="strict"))
    events = sum(1 for ln in text.split("\r\n")
                 if ln[:3].isdigit() and ln[3:5] == "  ")
    if frames_by_path is not None:
        total = sum(frames_by_path[c["video_path"]] for c in clips)
    else:
        total = 0
        for clip in clips:
            total += measured_frames(clip["video_path"])
    return {"path": str(out), "events": events, "total_frames": total}
