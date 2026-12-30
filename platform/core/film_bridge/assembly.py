"""P5-08 · 镜头墙**简单拼接**（平台侧）。

== 验收口径（主计划 §4.6 P5-08）==

* 一键拼接**只排已有视频、不触发生成**；
* MP4 时长/帧率/音画轨/顺序与 ShotPackage 一致；
* **PreviewMP4 不冒充 FinalMP4** —— 拼接产物显式标 `output_kind="preview"`：
  它只是「样片按顺序排好的预览」，**不是** R8 的 2K 拼回成片；
* FFprobe + 结构双验（缺镜 ⇒ **拒绝**，提示先补拍或人工跳过）。

== 实现 ==

* `collect_shot_clips(run)`：按 **O2 units 顺序**收集每个单元的样片视频
  （真实文件存在性校验 —— 缺镜 fail-closed）；
* `assemble_clips(clips, out_path)`：**纯函数**（ffmpeg concat demuxer，
  不重编码、不转码 —— 只排版，与「不触发生成」一致）；
* `assemble_run(run_id, *, operator)`：编排 + 落 Artifact + ffprobe 复核。

⚠️ 拼接**不动**任何样片文件；产物写 `out/runs/run-<id>/assembly/`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import time

__all__ = [
    "AssemblyError",
    "collect_shot_clips",
    "assemble_clips",
    "assemble_run",
]


class AssemblyError(Exception):
    """拼接失败 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _workspace_root() -> pathlib.Path:
    """运行工作区根（`settings.WORKSPACE_ROOT`）—— 产物路径以它为基准。"""
    from django.conf import settings
    return pathlib.Path(settings.WORKSPACE_ROOT)


def collect_shot_clips(run) -> list[dict]:
    """按 **O2 units 镜序**收集样片视频。

    * `R5.progress.sample_units[].video_path` 是**相对工作区根**的路径 ⇒
      必须按工作区根解析（否则会读出 0 B 假事实）；
    * **人工跳过的镜不算缺镜**：镜头墙的 `skip_shot` 已带 `approved_by` 并落
      `Decision`（可追责）⇒ 跳过镜**不进拼接**，但**在回执里如实列出**
      （拼接产物因此是「部分镜」的预览，绝不冒充全片）；
    * 真正**没出片又没跳过**的镜 ⇒ fail-closed（`missing_shots`）。

    返回 `[{"unit_id", "shot_ids", "video_path", "video_sha256"}]`。
    """
    from core.models import NodeTask

    o2 = run.nodes.filter(node_key="O2").first()
    units = ((o2.progress or {}).get("units") if o2 else None) or []
    if not units:
        raise AssemblyError("no_units", "Run 缺 O2 单元（无镜序可拼）")

    r5 = run.nodes.filter(node_key="R5").first()
    progress = (r5.progress or {}) if r5 else {}
    samples = progress.get("sample_units") or []
    skipped = {str(s.get("shot_id")): s for s in (progress.get("skipped_shots") or [])}
    by_unit: dict[str, dict] = {}
    for su in samples:
        by_unit[str(su.get("unit") or su.get("unit_id") or "")] = su

    import pathlib
    root = _workspace_root()
    clips: list[dict] = []
    missing: list[str] = []
    for unit in units:
        unit_id = str(unit.get("unit_id") or "")
        shot_ids = [str(s) for s in (unit.get("shot_ids") or [])]
        su = by_unit.get(unit_id)
        rel = str((su or {}).get("video_path") or "")
        path = (root / rel) if rel and not pathlib.Path(rel).is_absolute() else pathlib.Path(rel)
        if not rel or not path.is_file():
            # 人工跳过 ⇒ 不算缺镜（Decision 可追责）；否则真缺镜 ⇒ 拒绝。
            if any(shot_id in skipped for shot_id in shot_ids):
                continue
            missing.append(unit_id or "?")
            continue
        clips.append({
            "unit_id": unit_id,
            "shot_ids": shot_ids,
            "video_path": str(path),
            "video_sha256": str((su or {}).get("video_sha256") or ""),
        })
    if missing:
        raise AssemblyError(
            "missing_shots",
            "缺镜无法拼接：%s —— 请先在镜头墙补拍或人工跳过（缺镜跳过须 approved_by）"
            % "、".join(missing))
    return clips


def skipped_shots(run) -> list[dict]:
    """本 Run 被**人工确认跳过**的镜（镜头墙口径；每条都有 Decision 背书）。"""
    node = run.nodes.filter(node_key="R5").first()
    progress = (node.progress or {}) if node else {}
    return list(progress.get("skipped_shots") or [])


def assemble_clips(clips: list[dict], out_path: str) -> dict:
    """**纯函数**：把 clips 按顺序拼成一个 mp4（ffmpeg concat，不重编码）。

    * 输入片段必须**同参数**（帧率/分辨率/编码一致 —— 同一 plan 的样片
      由同一工作流产出，天然一致；不一致时 ffmpeg concat 会如实报错，
      属**显式失败**，不静默）；
    * 返回 `{"path", "sha256", "bytes", "clip_count"}`；
    * 产物是 **PreviewMP4**（调用方负责标注，见 `assemble_run`）。
    """
    import pathlib

    if not clips:
        raise AssemblyError("no_clips", "没有可拼接的片段")
    for clip in clips:
        if not pathlib.Path(clip["video_path"]).is_file():
            raise AssemblyError("clip_missing", "片段文件不存在：%s"
                                % clip["video_path"])

    out = pathlib.Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    list_file = out.with_suffix(".concat.txt")
    list_file.write_text(
        "".join("file '%s'\n" % str(pathlib.Path(c["video_path"]).resolve())
                for c in clips),
        encoding="utf-8")
    try:
        proc = subprocess.run(
            [tool_exe("ffmpeg"), "-v", "error", "-y", "-f", "concat", "-safe", "0",
             "-i", str(list_file), "-c", "copy", str(out)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=600)
    finally:
        list_file.unlink(missing_ok=True)
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        raise AssemblyError(
            "ffmpeg_concat_failed",
            "拼接失败（不重编码路径）：%s" % ((proc.stderr or proc.stdout or "")[:400]))

    data = out.read_bytes()
    return {"path": str(out), "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "clip_count": len(clips)}


def tool_exe(name: str) -> str:
    """找到**真正可用**的 ffmpeg / ffprobe 可执行文件。

    == 为什么不能直接用 `shutil.which` ==

    Windows 的 PATH 里可能存在 **WindowsApps 的空壳**（应用执行别名）：
    执行**退出码 0 但没有任何输出** ⇒ `ffprobe` 解析得到 `None`、
    `ffmpeg` 拼出 **0 字节**的假文件（2026-12-09 实测：平台服务进程
    命中空壳，拼接接口报 `TypeError: json object must be str… not NoneType`）。
    因此这里**逐个候选实跑校验**（`-version` 必须有输出）⇒ **只认真身**。

    候选顺序：PATH 里的同名可执行文件（逐个目录找，不只信 `which` 的首个命中）
    → 常见安装位置（Chocolatey / ffmpeg 官方目录 / `imageio-ffmpeg` 自带）。
    """
    import os
    import shutil

    candidates: list[str] = []
    which = shutil.which(name)
    if which:
        candidates.append(which)
    for entry in (os.environ.get("PATH") or "").split(os.pathsep):
        if not entry:
            continue
        for suffix in (".exe", ".bat", ""):
            candidate = os.path.join(entry, name + suffix)
            if os.path.isfile(candidate):
                candidates.append(candidate)
    candidates += [
        str(pathlib.Path(r"C:\ProgramData\chocolatey\bin") / (name + ".exe")),
        str(pathlib.Path(r"C:\Program Files\ffmpeg\bin") / (name + ".exe")),
    ]
    seen: set[str] = set()
    for exe in candidates:
        key = exe.lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            proc = subprocess.run([exe, "-version"], capture_output=True,
                                  text=True, timeout=30)
        except Exception:  # noqa: BLE001 —— 不可执行就换下一个
            continue
        if proc.returncode == 0 and (proc.stdout or "").strip():
            return exe
    raise AssemblyError("tool_missing",
                        "%s 不可用（PATH 里只有空壳或未安装）：请安装 ffmpeg 并确保 %s "
                        "能输出 -version" % (name, name))


def _ffprobe_summary(path: str) -> dict:
    proc = subprocess.run(
        [tool_exe("ffprobe"), "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", path],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120)
    if proc.returncode != 0:
        raise AssemblyError("ffprobe_failed", "ffprobe 失败：%s" % (proc.stderr or "")[:200])
    if not (proc.stdout or "").strip():
        raise AssemblyError("ffprobe_empty", "ffprobe 无输出（疑似空壳程序）")
    return json.loads(proc.stdout)


def assemble_run(run_id: int, *, operator: str = "本人") -> dict:
    """**一键拼接**（只排已有视频，不触发生成）。

    返回拼接回执（含 `output_kind="preview"` —— **不冒充 FinalMP4**）：
    `{"run_id", "assembly_path", "sha256", "bytes", "clip_count",
      "shot_order", "ffprobe", "output_kind", "note"}`。
    """
    from core.models import Artifact, Run

    run = Run.objects.filter(pk=run_id).first()
    if run is None:
        raise AssemblyError("run_not_found", "Run #%d 不存在" % run_id)

    clips = collect_shot_clips(run)
    root = _workspace_root()
    out_path = root / "out" / "runs" / ("run-%d" % run.id) / "assembly" / "assembly.mp4"
    result = assemble_clips(clips, str(out_path))

    probe = _ffprobe_summary(result["path"])
    fmt = probe.get("format") or {}
    streams = probe.get("streams") or []

    meta = {
        "clip_count": result["clip_count"],
        "shot_order": [c["shot_ids"] for c in clips],
        "clip_sha256": [c["video_sha256"] for c in clips],
        "output_kind": "preview",
        "skipped_shots": skipped_shots(run),
        "assembled_by": operator,
        "assembled_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "duration_sec": float(fmt.get("duration") or 0),
        "note": "PreviewMP4：样片按 ShotPackage 镜序排列的预览，"
                "**不是** R8 拼回成片（不冒充 Final）；"
                "人工确认跳过的镜不进拼接（Decision 可追责）",
    }
    # **幂等登记**：`Artifact` 对 (run, type, path) 唯一 ⇒ 重跑拼接走更新，
    # 不新建第二条（与平台 `_register_artifact` 同口径）。
    artifact = Artifact.objects.filter(run=run, type="assembly_preview",
                                       path=str(result["path"])).first()
    if artifact is None:
        artifact = Artifact.objects.create(
            run=run, type="assembly_preview", path=str(result["path"]),
            schema_version="film/assembly/1", checksum=result["sha256"],
            material_class="public", status="ok", scoring_path="A", meta=meta)
    else:
        artifact.checksum = result["sha256"]
        artifact.status = "ok"
        artifact.meta = meta
        artifact.save(update_fields=["checksum", "status", "meta"])

    return {
        "run_id": run.id,
        "artifact_id": artifact.id,
        "assembly_path": result["path"],
        "sha256": result["sha256"],
        "bytes": result["bytes"],
        "clip_count": result["clip_count"],
        "shot_order": [c["shot_ids"] for c in clips],
        "skipped_shots": skipped_shots(run),
        "ffprobe": {
            "duration_sec": float(fmt.get("duration") or 0),
            "video_stream": next(
                ({"codec": s.get("codec_name"), "width": s.get("width"),
                  "height": s.get("height"), "fps": s.get("r_frame_rate")}
                 for s in streams if s.get("codec_type") == "video"), {}),
            "audio_stream": next(
                ({"codec": s.get("codec_name")} for s in streams
                 if s.get("codec_type") == "audio"), {}),
        },
        "output_kind": "preview",
        "note": "只排已有视频、不触发生成；PreviewMP4 不冒充 FinalMP4",
    }
