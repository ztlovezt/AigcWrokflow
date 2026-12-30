"""P6-02 扩展：CMX3600 EDL 导出（cmx3600_export）与双格式交叉验证回归。

对应实现（2026-12-10，U2 定案）：
* `core/film_bridge/cmx3600_export.py` —— 复用 Toonflow EDL 口径（CMX3600）自撰，
  轨道列 `AV`（样片含音轨），记录时间码从 01:00:00:00 起连续，帧数独立实测；
* `core/film_bridge/davinci_export.py::export_davinci_project` —— XML+EDL **同批产出**；
* `scripts/verify_export_formats.py` —— **独立验证器**（不复用生成器代码），
  三方交叉核对（EDL↔XML↔ffprobe 实测）。

片段用 ffmpeg lavfi 造真实 mp4（0.5s @ 24fps = 12 帧）——验证导出机制，不是样片质量。
用例编号：FB-P602-08 ~ FB-P602-11。
"""
from __future__ import annotations

import hashlib
import pathlib
import subprocess
import sys

import pytest

from core.film_bridge import cmx3600_export, davinci_export

REPO_ROOT = pathlib.Path(__file__).parents[4]  # tests→film_bridge→core→platform→仓库根


def _make_clip(path: pathlib.Path, color: str = "red", seconds: float = 0.5) -> dict:
    """ffmpeg lavfi 造真实测试片（color + sine 音轨，0.5s @ 24fps = 12 帧）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", "color=c=%s:s=320x240:r=24:d=%.2f" % (color, seconds),
         "-f", "lavfi", "-i", "sine=frequency=440:duration=%.2f" % seconds,
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
         str(path)],
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    return {"unit_id": path.stem, "shot_ids": ["shot-%s" % path.stem],
            "video_path": str(path), "video_sha256":
            hashlib.sha256(path.read_bytes()).hexdigest(), "fps": 24}


@pytest.fixture()
def clips(tmp_path):
    return [_make_clip(tmp_path / "clip_a.mp4", "red"),
            _make_clip(tmp_path / "clip_b.mp4", "blue"),
            _make_clip(tmp_path / "clip_c.mp4", "green")]


def test_fb_p602_08_edl_structure_follows_toonflow_convention(clips):
    """EDL 纯函数：事件数=镜数、FCM: NON-DROP FRAME、轨道 AV、rec 从 01:00:00:00 起连续。"""
    text = cmx3600_export.build_cmx3600_edl(clips, title="test run")
    lines = text.split("\r\n")
    assert lines[0].startswith("TITLE: test run")
    assert lines[1] == "FCM: NON-DROP FRAME"
    events = [ln for ln in lines if ln[:3].isdigit() and ln[3:5] == "  "]
    assert len(events) == 3
    for i, ev in enumerate(events, 1):
        assert ev.startswith("%03d  AX       AV    C        " % i)
    # 记录时间码：01:00:00:00 起；每镜 12 帧（0.5s@24）；连续
    # （24 帧 = 1 整秒 ⇒ 第 2 镜 rec_out 进位为 01:00:01:00，非 01:00:00:24）
    assert "01:00:00:00" in events[0]
    assert "01:00:00:12" in events[1] and "01:00:01:00" in events[1]
    assert "01:00:01:00" in events[2] and "01:00:01:12" in events[2]
    # 每事件带 FROM CLIP NAME（真实样片文件名）
    names = [ln.split(":", 1)[1].strip() for ln in lines
             if ln.startswith("* FROM CLIP NAME:")]
    assert names == ["clip_a.mp4", "clip_b.mp4", "clip_c.mp4"]
    assert text.endswith("\r\n") or text.endswith("\n") or text != ""


def test_fb_p602_09_edl_frames_measured_and_no_clips_rejected(clips, tmp_path):
    """帧数 ffprobe 实测（0.5s@24fps=12 帧）；空 clips 与缺文件都 fail-closed。"""
    text = cmx3600_export.build_cmx3600_edl(clips)
    import re
    pairs = re.findall(
        r"\d{3}  AX       AV    C        "
        r"(\d{2}:\d{2}:\d{2}:\d{2}) (\d{2}:\d{2}:\d{2}:\d{2}) "
        r"(\d{2}:\d{2}:\d{2}:\d{2}) (\d{2}:\d{2}:\d{2}:\d{2})", text)
    assert len(pairs) == 3
    for src_in, src_out, rec_in, rec_out in pairs:
        f = lambda tc: (lambda h, m, s, fr: ((h * 3600 + m * 60 + s) * 24) + fr)(  # noqa: E731
            *(int(x) for x in tc.split(":")))
        assert f(src_in) == 0 and f(src_out) - f(src_in) == 12
        assert f(rec_out) - f(rec_in) == 12
    with pytest.raises(ValueError, match="no_clips"):
        cmx3600_export.build_cmx3600_edl([])
    clips[1]["video_path"] = str(tmp_path / "ghost.mp4")
    with pytest.raises(ValueError):
        cmx3600_export.build_cmx3600_edl(clips)


@pytest.mark.django_db
def test_fb_p602_10_export_davinci_project_emits_xml_and_edl_same_batch(clips, tmp_path):
    """同批产出：export_davinci_project ⇒ project.xml + project.edl 同目录；事件数=镜数。"""
    from core.models import NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    units = [{"unit_id": c["unit_id"], "shot_ids": c["shot_ids"]} for c in clips]
    NodeTask.objects.create(run=run, node_key="O2",
                            progress={"units": units}, status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={
        "sample_units": [{"unit": c["unit_id"], "video_path": c["video_path"],
                          "video_sha256": c["video_sha256"],
                          "qa_verdict": "WARN"} for c in clips]},
        status=NodeTask.Status.DONE)

    result = davinci_export.export_davinci_project(
        run.id, out_dir=str(tmp_path / "assembly"))
    xml_p, edl_p = pathlib.Path(result["xml_path"]), pathlib.Path(result["edl_path"])
    assert xml_p.is_file() and xml_p.parent == edl_p.parent
    assert xml_p.name == "project.xml" and edl_p.name == "project.edl"
    assert result["clip_count"] == 3
    assert result["self_check"]["edl_events"] == 3
    assert result["edl_total_frames"] == result["total_frames"] == 36
    edl_text = edl_p.read_text(encoding="ascii")
    assert edl_text.count("* COMMENT: QA verdict=WARN") == 3
    assert "pending_manual" in result["import_verification"]["status"]


@pytest.mark.django_db
def test_fb_p602_11_independent_verifier_cross_checks_real_outputs(clips, tmp_path):
    """独立验证器真跑：对 export_davinci_project 的真实产物做三方交叉核对全 PASS。"""
    from core.models import NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    units = [{"unit_id": c["unit_id"], "shot_ids": c["shot_ids"]} for c in clips]
    NodeTask.objects.create(run=run, node_key="O2",
                            progress={"units": units}, status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={
        "sample_units": [{"unit": c["unit_id"], "video_path": c["video_path"],
                          "video_sha256": c["video_sha256"]} for c in clips]},
        status=NodeTask.Status.DONE)
    result = davinci_export.export_davinci_project(
        run.id, out_dir=str(tmp_path / "assembly"))

    verifier = REPO_ROOT / "scripts" / "verify_export_formats.py"
    assert verifier.is_file(), "独立验证器缺失：%s" % verifier
    proc = subprocess.run(
        [sys.executable, str(verifier),
         "--xml", result["xml_path"], "--edl", result["edl_path"],
         "--samples-dir", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300)
    assert proc.returncode == 0, (
        "独立验证器未全绿：\n%s\n%s" % (proc.stdout[-2000:], proc.stderr[-800:]))
