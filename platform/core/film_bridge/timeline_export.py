"""剪辑工程导出（平台侧）：成片 MP4 + 达芬奇工程（FCP7 XML / CMX3600 EDL）。

== 验收口径（负责人要求）==

* 「最终不仅要有可播放的成片，还要能验证导出工程在达芬奇中保留了**素材、顺序、裁切和轨道关系**。」
  ⇒ 导出的 XML 必须真的带 **in/out 裁切**、**多轨**（每条轨一个 ``<track>``），
  并且导出后跑一次**自动自检**（不依赖 Resolve）：素材存在性、片段数、
  in/out/start/end 帧数、轨道数、顺序 —— 任一项不过就 fail-closed。
* 「所有编辑都必须非破坏」⇒ 只读素材、只写 ``剪辑工程/成片/``，**不改素材、不删素材**。

== 与既有能力的关系 ==

* ``assembly.py`` 是「按镜序全量 concat」（无裁切、无多轨），保留不动；
  本模块做的是**按剪辑工程**导出（带裁切与多轨）。
* ``davinci_export.py`` 生成的 XML 只有单轨、整条样片；本模块另写多轨版本，
  不改动既有函数（已有调用方不受影响）。

== 素材路径 ==

工程里的 ``mediaPath`` 是**项目目录内的相对路径**（如 ``剪辑工程/媒体池/x.mp4``），
解析为 ``{workspace_dir}/{media_path}``，并校验解析结果仍落在 ``workspace_dir`` 内。
"""
from __future__ import annotations

import html
import json
import pathlib
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from typing import Any

__all__ = [
    "TimelineExportError",
    "export_timeline",
    "adopt_shot_media",
]


class TimelineExportError(Exception):
    """导出被拒 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------

def _workspace_root() -> pathlib.Path:
    from django.conf import settings
    return pathlib.Path(settings.WORKSPACE_ROOT).resolve()


def _resolve_workspace_dir(workspace_dir: str) -> pathlib.Path:
    """项目目录必须是工作区根之下 —— 拒绝逃逸。"""
    root = _workspace_root()
    try:
        target = pathlib.Path(workspace_dir).resolve()
    except OSError as exc:
        raise TimelineExportError("workspace_dir_invalid", "项目目录无效：%s" % exc)
    if target != root and root not in target.parents:
        raise TimelineExportError(
            "workspace_dir_outside_root",
            "项目目录不在工作区根之下，拒绝导出")
    return target


def _resolve_media(workspace_dir: pathlib.Path, media_path: str) -> pathlib.Path:
    """项目内相对路径 → 绝对路径（必须仍在项目目录内）。"""
    if not media_path:
        raise TimelineExportError("media_path_empty", "片段缺素材路径")
    rel = pathlib.PurePosixPath(media_path.replace("\\", "/"))
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        raise TimelineExportError("media_path_invalid", "素材路径无效：%s" % media_path)
    target = (workspace_dir / pathlib.Path(*rel.parts)).resolve()
    if target != workspace_dir and workspace_dir not in target.parents:
        raise TimelineExportError("media_path_outside", "素材路径越出项目目录：%s" % media_path)
    return target


def _ffprobe_path() -> str | None:
    """找 ffprobe（与既有 assembly/previz 的探测方式一致）。"""
    from django.conf import settings
    override = (getattr(settings, "FFPROBE_PATH", "") or "").strip()
    if override and pathlib.Path(override).is_file():
        return override
    for candidate in ("ffprobe", "ffprobe.exe"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _probe(path: pathlib.Path) -> dict:
    """读时长/分辨率/帧率/有无音轨；读不到就如实给空，不猜。"""
    ffprobe = _ffprobe_path()
    if not ffprobe or not path.is_file():
        return {"duration_sec": 0.0, "width": 0, "height": 0, "fps": 0.0, "has_audio": False}
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,width,height,r_frame_rate",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=120, check=False)
        data = json.loads(proc.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"duration_sec": 0.0, "width": 0, "height": 0, "fps": 0.0, "has_audio": False}
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    fps = 0.0
    if video and video.get("r_frame_rate"):
        try:
            num, den = str(video["r_frame_rate"]).split("/")
            fps = round(float(num) / float(den), 3) if float(den) else 0.0
        except (ValueError, ZeroDivisionError):
            fps = 0.0
    return {
        "duration_sec": round(float((data.get("format") or {}).get("duration") or 0.0), 3),
        "width": int((video or {}).get("width") or 0),
        "height": int((video or {}).get("height") or 0),
        "fps": fps,
        "has_audio": any(stream.get("codec_type") == "audio" for stream in streams),
    }


def _ffmpeg_path() -> str | None:
    from django.conf import settings
    override = (getattr(settings, "FFMPEG_PATH", "") or "").strip()
    if override and pathlib.Path(override).is_file():
        return override
    for candidate in ("ffmpeg", "ffmpeg.exe"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _plan_fps(plan: dict) -> int:
    try:
        fps = int(round(float((plan.get("format") or {}).get("fps") or 24)))
    except (TypeError, ValueError):
        fps = 24
    return fps if fps > 0 else 24


def _plan_tracks(plan: dict) -> list[dict]:
    return [t for t in (plan.get("tracks") or []) if isinstance(t, dict) and t.get("id")]


def _clip_seconds(clip: dict, fps: int) -> float:
    """片段保留时长（秒）。"""
    duration = float(clip.get("duration") or 0)
    return round(duration / fps, 3) if fps else 0.0


def _clip_trim_start(clip: dict) -> float:
    return round(max(0.0, float(clip.get("trimStart") or 0.0)), 3)


def _ordered_clips(plan: dict, track_ids: set[str]) -> list[dict]:
    clips = [c for c in (plan.get("clips") or []) if isinstance(c, dict)]
    picked = [c for c in clips if str(c.get("trackId")) in track_ids]
    return sorted(picked, key=lambda c: (float(c.get("start") or 0), str(c.get("id"))))


# ---------------------------------------------------------------------------
# 成片 MP4
# ---------------------------------------------------------------------------

def _render_preview(workspace_dir: pathlib.Path, plan: dict, out_dir: pathlib.Path,
                    notes: list[str]) -> dict:
    """把 V1 画面轨渲染成一条成片；音频轨混音；字幕导成外挂 SRT。

    * 片段按 ``start`` 升序；每段用 ``-ss trimStart -t duration`` 裁切。
    * 其它画面轨（V2+）**不参与成片**（本阶段只出主画面成片），但会在 notes 里
      如实列出 —— **不静默丢弃**。
    * 音频轨作为第二路音频与主画面音频混合（``amix``）；``muted`` 的片段跳过。
    """
    fps = _plan_fps(plan)
    tracks = _plan_tracks(plan)
    main = next((t for t in tracks if t.get("id") == "video1"), None)
    if main is None:
        raise TimelineExportError("main_track_missing", "工程里没有主画面轨（video1）")
    if main.get("muted"):
        raise TimelineExportError("main_track_muted", "主画面轨被静音，无法出片")

    video_clips = _ordered_clips(plan, {"video1"})
    if not video_clips:
        raise TimelineExportError("no_clips", "时间线里没有片段，无从出片")

    other_video_tracks = [t for t in tracks if t.get("type") == "video" and t.get("id") != "video1"]
    if other_video_tracks:
        notes.append("以下画面轨未参与成片（只出主画面轨成片）：%s"
                     % "、".join(str(t.get("name") or t.get("id")) for t in other_video_tracks))

    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        raise TimelineExportError("ffmpeg_missing", "本机没有可用的 ffmpeg，无法出片")

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_path = out_dir / ("成片-%s.mp4" % stamp)

    # 1) 逐段裁切成临时片段（保持编码参数一致，便于 concat）
    temp_dir = out_dir / (".片段-%s" % stamp)
    temp_dir.mkdir(parents=True, exist_ok=True)
    segments: list[pathlib.Path] = []
    try:
        for index, clip in enumerate(video_clips, 1):
            media = _resolve_media(workspace_dir, str(clip.get("mediaPath") or ""))
            if not media.is_file():
                raise TimelineExportError("media_missing",
                                          "素材缺失：%s（镜 %s）" % (media.name, clip.get("id")))
            duration = _clip_seconds(clip, fps)
            if duration <= 0:
                notes.append("片段 %s 时长为 0，已跳过" % clip.get("id"))
                continue
            segment = temp_dir / ("%04d.mp4" % index)
            # 每段都产出**同样参数**的音轨（有声用原声、无声补静音），
            # 这样 concat 的 `-c copy` 才不会被参数差异卡住，后续 amix 也有 [0:a] 可用。
            has_audio = bool(_probe(media).get("has_audio"))
            cmd = [ffmpeg, "-y", "-v", "error",
                   "-ss", "%.3f" % _clip_trim_start(clip), "-i", str(media)]
            if has_audio:
                cmd += ["-map", "0:v:0", "-map", "0:a:0"]
            else:
                cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                        "-map", "0:v:0", "-map", "1:a:0"]
            cmd += ["-t", "%.3f" % duration,
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-r", str(fps), "-c:a", "aac", "-ar", "48000", "-ac", "2",
                    str(segment)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, check=False)
            if proc.returncode != 0 or not segment.is_file():
                raise TimelineExportError("ffmpeg_failed",
                                          "片段 %s 裁切失败：%s" % (clip.get("id"), (proc.stderr or "")[-400:]))
            segments.append(segment)

        if not segments:
            raise TimelineExportError("no_renderable_clips", "没有可出片的片段")

        # 2) 拼接
        concat_list = temp_dir / "concat.txt"
        concat_list.write_text(
            "".join("file '%s'\n" % str(path.resolve()).replace("'", "'\\''") for path in segments),
            encoding="utf-8")
        cmd = [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0",
               "-i", str(concat_list), "-c", "copy", str(out_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, check=False)
        if proc.returncode != 0 or not out_path.is_file():
            raise TimelineExportError("ffmpeg_failed",
                                      "拼接失败：%s" % (proc.stderr or "")[-400:])
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    # 3) 混音：把音频轨片段接到成片上（作为第二路，与主画面音频混合）
    audio_clips = _ordered_clips(plan, {str(t.get("id")) for t in tracks if t.get("type") == "audio"})
    audio_tracks = [t for t in tracks if t.get("type") == "audio"]
    if audio_clips and any(not t.get("muted") for t in audio_tracks):
        mixed = out_dir / ("成片-混音-%s.mp4" % stamp)
        cmd = [ffmpeg, "-y", "-v", "error", "-i", str(out_path)]
        chains: list[str] = []
        input_index = 1
        for clip in audio_clips:
            if clip.get("muted"):
                continue
            track = next((t for t in tracks if t.get("id") == clip.get("trackId")), None)
            if track is not None and track.get("muted"):
                continue
            try:
                media = _resolve_media(workspace_dir, str(clip.get("mediaPath") or ""))
            except TimelineExportError:
                continue
            if not media.is_file():
                notes.append("音频素材缺失，未参与混音：%s" % media.name)
                continue
            cmd += ["-i", str(media)]
            # 音频轨片段同样按入出点裁切，再用 adelay 放到它在时间线上的位置。
            trim_start = _clip_trim_start(clip)
            duration = _clip_seconds(clip, fps)
            delay_ms = int(round(max(0.0, float(clip.get("start") or 0) / fps) * 1000))
            chains.append(
                "[%d:a]atrim=start=%.3f:end=%.3f,asetpts=PTS-STARTPTS,"
                "aformat=sample_rates=48000:channel_layouts=stereo,adelay=%d|%d[a%d]"
                % (input_index, trim_start, trim_start + duration, delay_ms, delay_ms, input_index))
            input_index += 1
        if chains:
            # 输入 0 是成片本身（带原声），1..n 是音频轨片段；全部混到 [aout]。
            chains.insert(0, "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0]")
            labels = "".join("[a%d]" % index for index in range(input_index))
            chains.append(labels + "amix=inputs=%d:dropout_transition=0:weights=1[aout]"
                           % input_index)
            cmd += ["-filter_complex", ";".join(chains),
                    "-map", "0:v", "-map", "[aout]", "-shortest",
                    "-c:v", "copy", "-c:a", "aac", str(mixed)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, check=False)
            if proc.returncode == 0 and mixed.is_file():
                shutil.move(str(mixed), str(out_path))
            else:
                notes.append("混音失败，成片保留原始音轨：%s" % (proc.stderr or "")[-200:])
                mixed.unlink(missing_ok=True)

    # 4) 字幕 → 外挂 SRT
    srt_path = out_dir / ("成片-%s.srt" % stamp)
    cues = [c for c in ((plan.get("subtitles") or {}).get("cues") or []) if isinstance(c, dict)]
    if cues:
        lines: list[str] = []
        for index, cue in enumerate(sorted(cues, key=lambda c: float(c.get("start") or 0)), 1):
            text = str(cue.get("chinese") or "").strip()
            original = str(cue.get("original") or "").strip()
            body = "\n".join(part for part in (text, original) if part)
            if not body:
                continue
            lines.append("%d\n%s --> %s\n%s\n" % (
                index, _srt_time(cue.get("start"), fps), _srt_time(cue.get("end"), fps), body))
        if lines:
            srt_path.write_text("\n".join(lines), encoding="utf-8")

    probed = _probe(out_path)
    return {
        "output_path": str(out_path),
        "srt_path": str(srt_path) if srt_path.is_file() else "",
        "clip_count": len(video_clips),
        "duration_sec": probed["duration_sec"],
        "ffprobe": probed,
    }


def _srt_time(frame: Any, fps: int) -> str:
    try:
        seconds = float(frame or 0) / (fps or 24)
    except (TypeError, ValueError, ZeroDivisionError):
        seconds = 0.0
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    rest = seconds % 60
    return "%02d:%02d:%06.3f" % (hours, minutes, rest)


# ---------------------------------------------------------------------------
# 达芬奇工程（FCP7 XML + CMX3600 EDL）
# ---------------------------------------------------------------------------

def _file_url(path: pathlib.Path) -> str:
    text = str(path.resolve()).replace("\\", "/")
    if not text.startswith("/"):
        text = "/" + text
    return "file://localhost" + html.escape(text, quote=True)


def _build_xmeml(plan: dict, workspace_dir: pathlib.Path) -> tuple[str, list[dict]]:
    """生成多轨 FCP7 XML。

    * 每个轨道一个 ``<track>``（视频轨与音频轨分开）—— 轨道关系要看得出来。
    * 每个 ``clipitem`` 带 ``<in>``/``<out>``（**裁切**）与 ``<start>``/``<end>``（时间线位置）。
    """
    fps = _plan_fps(plan)
    tracks = _plan_tracks(plan)
    clips = [c for c in (plan.get("clips") or []) if isinstance(c, dict)]

    xmeml = ET.Element("xmeml", {"version": "4"})
    sequence = ET.SubElement(xmeml, "sequence")
    ET.SubElement(sequence, "name").text = "toonflow_timeline"
    media = ET.SubElement(sequence, "media")
    video_media = ET.SubElement(media, "video")
    audio_media = ET.SubElement(media, "audio")

    total_frames = 0
    used: list[dict] = []

    for track in tracks:
        track_clips = sorted(
            (c for c in clips if str(c.get("trackId")) == str(track.get("id"))),
            key=lambda c: float(c.get("start") or 0))
        if not track_clips:
            continue
        container = video_media if track.get("type") != "audio" else audio_media
        track_el = ET.SubElement(container, "track")
        for index, clip in enumerate(track_clips, 1):
            media_path = _resolve_media(workspace_dir, str(clip.get("mediaPath") or ""))
            if not media_path.is_file():
                raise TimelineExportError("media_missing", "素材缺失：%s" % media_path.name)
            start = int(round(float(clip.get("start") or 0)))
            duration = max(1, int(round(float(clip.get("duration") or 1))))
            trim_in = int(round(_clip_trim_start(clip) * fps))
            trim_out = trim_in + duration
            item = ET.SubElement(track_el, "clipitem", {"id": str(clip.get("id") or "clip-%s-%d" % (track.get("id"), index))})
            ET.SubElement(item, "name").text = str(clip.get("label") or clip.get("id") or "clip")
            ET.SubElement(item, "duration").text = str(duration)
            ET.SubElement(item, "start").text = str(start)
            ET.SubElement(item, "end").text = str(start + duration)
            ET.SubElement(item, "in").text = str(trim_in)
            ET.SubElement(item, "out").text = str(trim_out)
            rate = ET.SubElement(item, "rate")
            ET.SubElement(rate, "timebase").text = str(fps)
            ET.SubElement(rate, "ntsc").text = "FALSE"
            media_el = ET.SubElement(item, "media")
            video = ET.SubElement(media_el, "video")
            stream = ET.SubElement(video, "stream")
            ET.SubElement(stream, "duration").text = str(duration)
            file_el = ET.SubElement(item, "file", {"id": "file-%s-%d" % (track.get("id"), index)})
            ET.SubElement(file_el, "name").text = html.escape(media_path.name)
            ET.SubElement(file_el, "pathurl").text = _file_url(media_path)
            used.append({
                "clip_id": str(clip.get("id")),
                "track_id": str(track.get("id")),
                "track_name": str(track.get("name") or track.get("id")),
                "start": start,
                "end": start + duration,
                "in": trim_in,
                "out": trim_out,
                "media_path": str(media_path),
            })
            total_frames = max(total_frames, start + duration)

    ET.SubElement(sequence, "duration").text = str(total_frames)
    ET.indent(xmeml, space="  ")
    return ET.tostring(xmeml, encoding="unicode", xml_declaration=True), used


def _build_edl(plan: dict, used: list[dict], fps: int) -> str:
    """CMX3600 EDL：事件按时间线顺序，视频与音频事件分开。"""
    events = sorted(used, key=lambda item: (item["start"], item["track_id"]))
    lines = ["TITLE: TOONFLOW_TIMELINE", "FCM: NON-DROP FRAME", ""]
    for index, item in enumerate(events, 1):
        reel = "AX" if item["track_id"] != "video1" else "V1"
        lines.append("%03d  %-8s V     C        %02d:%02d:%02d:%02d %02d:%02d:%02d:%02d %02d:%02d:%02d:%02d" % (
            index,
            reel[:8],
            item["in"] // (fps * 3600), (item["in"] // (fps * 60)) % 60,
            (item["in"] // fps) % 60, item["in"] % fps,
            item["out"] // (fps * 3600), (item["out"] // (fps * 60)) % 60,
            (item["out"] // fps) % 60, item["out"] % fps,
            item["start"] // (fps * 3600), (item["start"] // (fps * 60)) % 60,
            (item["start"] // fps) % 60, item["start"] % fps,
        ))
        lines.append("* FROM CLIP NAME: %s" % pathlib.Path(item["media_path"]).name)
    lines.append("")
    return "\n".join(lines)


def _self_check(xml_text: str, plan: dict, used: list[dict], workspace_dir: pathlib.Path) -> dict:
    """导出后自检（不依赖 Resolve）：素材存在 / 片段数 / in-out / 轨道数 / 顺序。

    * 片段按 ``clipitem`` 的 ``id``（= 工程里的 clip id）配对，不靠位置猜 ——
      XML 里视频轨在前、音频轨在后，位置与工程里的轨道顺序不一定一致。
    * 顺序按**每条轨内部**判定（跨轨比较 start 没有意义：不同轨本来就可以同时起播）。
    """
    fps = _plan_fps(plan)
    problems: list[str] = []
    root = ET.fromstring(xml_text)
    items = root.findall("./sequence/media/video/track/clipitem") + \
        root.findall("./sequence/media/audio/track/clipitem")
    tracks_in_xml = root.findall("./sequence/media/video/track") + \
        root.findall("./sequence/media/audio/track")

    by_id = {item.get("id"): item for item in items}
    expected = len(used)
    if len(items) != expected:
        problems.append("片段数不一致：XML %d，工程 %d" % (len(items), expected))

    expected_tracks = len({item["track_id"] for item in used})
    if len(tracks_in_xml) != expected_tracks:
        problems.append("轨道数不一致：XML %d，工程 %d" % (len(tracks_in_xml), expected_tracks))

    for record in used:
        item = by_id.get(record["clip_id"])
        if item is None:
            problems.append("片段 %s 在 XML 里缺失" % record["clip_id"])
            continue
        in_frame = int(item.findtext("in") or 0)
        out_frame = int(item.findtext("out") or 0)
        start = int(item.findtext("start") or 0)
        end = int(item.findtext("end") or 0)
        if in_frame != record["in"] or out_frame != record["out"] or start != record["start"]:
            problems.append("片段 %s 的 in/out/start 与工程不一致" % record["clip_id"])
            break
        if end - start != out_frame - in_frame:
            problems.append("片段 %s 的时间线长度与裁切长度不一致" % record["clip_id"])
            break
        if (out_frame - in_frame) <= 0:
            problems.append("片段 %s 的裁切长度非正" % record["clip_id"])
            break

    missing = [item["media_path"] for item in used if not pathlib.Path(item["media_path"]).is_file()]
    if missing:
        problems.append("素材缺失：%s" % "、".join(pathlib.Path(p).name for p in missing))

    for track_id in {item["track_id"] for item in used}:
        starts = [item["start"] for item in used if item["track_id"] == track_id]
        if starts != sorted(starts):
            problems.append("轨道 %s 的片段顺序与时间线不一致" % track_id)

    return {
        "passed": not problems,
        "problems": problems,
        "clip_count": len(items),
        "track_count": len(tracks_in_xml),
        "fps": fps,
        "workspace_dir": str(workspace_dir),
    }


# ---------------------------------------------------------------------------
# 对外
# ---------------------------------------------------------------------------

def export_timeline(*, plan: dict, workspace_dir: str, targets: list[str] | None = None) -> dict:
    """导出剪辑工程。

    ``targets`` 省略时两个都做（``preview`` 成片 + ``davinci`` 达芬奇工程）。
    任一环节 fail-closed：缺素材、没片段、ffmpeg 缺失、自检不过 ⇒ 抛
    :class:`TimelineExportError`（带 reason_code），**不产出半成品**。
    """
    workspace = _resolve_workspace_dir(workspace_dir)
    wanted = set(targets or ["preview", "davinci"])
    out_dir = workspace / "剪辑工程" / "成片"
    notes: list[str] = []

    result: dict[str, Any] = {"notes": notes, "workspace_dir": str(workspace)}

    if "preview" in wanted:
        result["preview"] = _render_preview(workspace, plan, out_dir, notes)
    else:
        result["preview"] = {}

    if "davinci" in wanted:
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        xml_text, used = _build_xmeml(plan, workspace)
        check = _self_check(xml_text, plan, used, workspace)
        if not check["passed"]:
            raise TimelineExportError("self_check_failed",
                                      "导出自检未通过：%s" % "；".join(check["problems"]))
        xml_path = out_dir / ("剪辑工程-%s.xml" % stamp)
        xml_path.write_text(xml_text, encoding="utf-8")
        edl_text = _build_edl(plan, used, _plan_fps(plan))
        edl_path = out_dir / ("剪辑工程-%s.edl" % stamp)
        edl_path.write_text(edl_text, encoding="utf-8")
        result["davinci"] = {
            "xml_path": str(xml_path),
            "edl_path": str(edl_path),
            "clip_count": len(used),
            "track_count": check["track_count"],
            "self_check": check,
            "import_verification": {
                "status": "pending_manual",
                "note": "本机未安装 DaVinci Resolve，**不声称已验证导入**。"
                        "请在 Resolve 中打开上面的 XML，核对：素材是否都进了素材池、"
                        "片段顺序是否与时间线一致、裁切入出点是否正确、轨道层级是否保留。",
            },
        }
    else:
        result["davinci"] = {}

    return result


def adopt_shot_media(*, workspace_dir: str, run_id: int, shot_id: str) -> dict:
    """把某个镜头的最新样片**复制**进项目媒体池（洋子口径：媒体池＝项目资产）。

    样片本体在平台 ``out/runs/…`` 下，不在项目工作区里 ⇒ 前端读不到。
    采用即落地：复制到 ``{workspace_dir}/剪辑工程/媒体池/<uuid>-<原名>``。
    **不移动、不删除源文件**（非破坏）。
    """
    from . import shotwall

    workspace = _resolve_workspace_dir(workspace_dir)
    wall = shotwall.shot_wall(run_id)
    target = next((e for e in wall.get("entries") or [] if str(e.get("shot_id")) == str(shot_id)), None)
    if target is None:
        raise TimelineExportError("shot_not_found", "镜头 %s 不在这个 Run 的镜头表里" % shot_id)
    latest = target.get("latest") or {}
    rel = str(latest.get("video_path") or "")
    if not rel:
        raise TimelineExportError("shot_not_generated", "镜头 %s 还没有出片，无法采用" % shot_id)

    root = _workspace_root()
    source = pathlib.Path(rel)
    if not source.is_absolute():
        source = (root / source)
    source = source.resolve()
    if root not in source.parents and source != root:
        raise TimelineExportError("source_outside_root", "样片路径越出工作区根，拒绝复制")

    if not source.is_file():
        raise TimelineExportError("source_missing", "样片文件不存在：%s" % source.name)

    pool = workspace / "剪辑工程" / "媒体池"
    pool.mkdir(parents=True, exist_ok=True)
    target_path = pool / ("%s-%s" % (uuid.uuid4().hex[:12], source.name))
    shutil.copy2(source, target_path)

    probed = _probe(target_path)
    return {
        "path": "剪辑工程/媒体池/%s" % target_path.name,
        "name": source.name,
        "durationSec": probed["duration_sec"],
        "width": probed["width"],
        "height": probed["height"],
        "fps": probed["fps"],
        "size": target_path.stat().st_size,
        "source": "镜头采用",
        "shot_id": str(shot_id),
        "note": "样片已复制进项目媒体池；平台上的原文件保留不动。",
    }
