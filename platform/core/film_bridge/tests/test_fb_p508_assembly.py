"""P5-08 / P6-02：拼接（assembly）与 DaVinci 工程导出（davinci_export）回归。

对应实现：
* `core/film_bridge/assembly.py` —— 只排已有视频（不重编码），缺镜 fail-closed，
  产物标 `output_kind="preview"`（**PreviewMP4 不冒充 FinalMP4**）；
* `core/film_bridge/davinci_export.py` —— FCP7 XML（DaVinci 可导入格式），
  帧数从真实文件量出，结构与时长双自检，缺镜拒绝。

片段用 **ffmpeg lavfi 造**（color + sine 音轨，0.5 s，24fps）——
是**真实 mp4**（真实编码/真实帧），只是内容是无意义的测试色块；
这验证的是「拼接/导出机制」，不是「样片质量」。

用例编号：FB-P508-01 ~ FB-P508-07。
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

import pytest

from core.film_bridge import assembly, davinci_export


def _make_clip(path: pathlib.Path, color: str = "red", seconds: float = 0.5) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", "color=c=%s:s=320x240:r=24:d=%.2f" % (color, seconds),
         "-f", "lavfi", "-i", "sine=frequency=440:duration=%.2f" % seconds,
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
         str(path)],
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    import hashlib
    return {"unit_id": path.stem, "shot_ids": ["shot-%s" % path.stem],
            "video_path": str(path), "video_sha256":
            hashlib.sha256(path.read_bytes()).hexdigest(), "fps": 24}


@pytest.fixture()
def clips(tmp_path):
    return [_make_clip(tmp_path / "clip_a.mp4", "red"),
            _make_clip(tmp_path / "clip_b.mp4", "blue"),
            _make_clip(tmp_path / "clip_c.mp4", "green")]


# ---------------------------------------------------------------------------
# ① 拼接纯函数：顺序、时长、可解析
# ---------------------------------------------------------------------------
def test_fb_p508_01_assemble_clips_concat_in_order(clips, tmp_path):
    """拼接：3 段真实测试片 ⇒ 1 个 mp4；时长 ≈ 各段之和；含视频与音轨。"""
    out = str(tmp_path / "assembly.mp4")
    result = assembly.assemble_clips(clips, out)
    assert result["clip_count"] == 3 and result["bytes"] > 0
    assert result["path"] == out

    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", out],
        capture_output=True, text=True, timeout=120).stdout)
    fmt = probe.get("format") or {}
    duration = float(fmt.get("duration") or 0)
    assert 1.4 < duration < 1.7          # 3 × 0.5s（aac 末帧容差）
    kinds = {s.get("codec_type") for s in probe.get("streams") or []}
    assert "video" in kinds and "audio" in kinds


def test_fb_p508_02_assemble_clips_missing_file_fails(clips, tmp_path):
    """片段文件不存在 ⇒ fail-closed（不产出假文件）。"""
    clips[1]["video_path"] = str(tmp_path / "ghost.mp4")
    with pytest.raises(assembly.AssemblyError) as exc:
        assembly.assemble_clips(clips, str(tmp_path / "x.mp4"))
    assert exc.value.reason_code == "clip_missing"
    assert not (tmp_path / "x.mp4").exists()


# ---------------------------------------------------------------------------
# ② 编排：collect_shot_clips 缺镜拒绝 + assemble_run 落 Artifact + preview 分型
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p508_03_collect_shot_clips_missing_shot(clips):
    """任一单元没有样片 ⇒ missing_shots（列出缺镜，提示补拍/跳过）。"""
    from core.models import NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    units = [{"unit_id": "u-a", "shot_ids": ["shot-0001"]},
             {"unit_id": "u-b", "shot_ids": ["shot-0002"]}]
    NodeTask.objects.create(run=run, node_key="O2",
                            progress={"units": units}, status=NodeTask.Status.DONE)
    # R5 只有 u-a 的样片 ⇒ u-b 缺镜
    NodeTask.objects.create(run=run, node_key="R5", progress={"sample_units": [{
        "unit": "u-a", "video_path": clips[0]["video_path"],
        "video_sha256": clips[0]["video_sha256"]}]}, status=NodeTask.Status.DONE)

    with pytest.raises(assembly.AssemblyError) as exc:
        assembly.collect_shot_clips(run)
    assert exc.value.reason_code == "missing_shots"
    assert "u-b" in exc.value.reason_text
    assert "补拍" in exc.value.reason_text


@pytest.mark.django_db
def test_fb_p508_04_assemble_run_produces_preview_artifact(clips):
    """assemble_run：拼接 + 落 Artifact + **output_kind=preview**（不冒充 Final）。"""
    from core.models import Artifact, NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    units = [{"unit_id": "u-a", "shot_ids": ["shot-0001"]},
             {"unit_id": "u-b", "shot_ids": ["shot-0002"]}]
    NodeTask.objects.create(run=run, node_key="O2",
                            progress={"units": units}, status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={"sample_units": [
        {"unit": "u-a", "video_path": clips[0]["video_path"],
         "video_sha256": clips[0]["video_sha256"]},
        {"unit": "u-b", "video_path": clips[1]["video_path"],
         "video_sha256": clips[1]["video_sha256"]},
    ]}, status=NodeTask.Status.DONE)

    result = assembly.assemble_run(run.id, operator="测试")
    assert result["clip_count"] == 2
    assert result["output_kind"] == "preview"
    assert "不冒充" in result["note"] or "PreviewMP4" in result["note"]
    assert result["shot_order"] == [["shot-0001"], ["shot-0002"]]
    assert result["ffprobe"]["video_stream"].get("codec")

    art = Artifact.objects.filter(pk=result["artifact_id"]).first()
    assert art is not None and art.type == "assembly_preview"
    assert art.meta.get("output_kind") == "preview"
    assert art.checksum == result["sha256"]
    # 清理落盘产物（保留 Artifact 行）
    shutil.rmtree(pathlib.Path(result["assembly_path"]).parent, ignore_errors=True)


# ---------------------------------------------------------------------------
# ③ DaVinci 导出：XML 结构 / 帧数 / 缺镜拒绝 / 如实标注导入验证
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p508_05a_skipped_shot_is_not_missing(clips):
    """**人工确认跳过**的镜不算缺镜 ⇒ 拼接只收已出片的镜；
    回执里如实列出被跳过的镜（Decision 可追责）。"""
    from core.film_bridge import assembly
    from core.models import NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    units = [{"unit_id": "u-a", "shot_ids": ["shot-0001"]},
             {"unit_id": "u-b", "shot_ids": ["shot-0002"]},
             {"unit_id": "u-c", "shot_ids": ["shot-0003"]}]
    NodeTask.objects.create(run=run, node_key="O2",
                            progress={"units": units}, status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={
        "sample_units": [{
            "unit": "u-a", "video_path": clips[0]["video_path"],
            "video_sha256": clips[0]["video_sha256"]}],
        "skipped_shots": [{"shot_id": "shot-0003", "approved_by": "本人",
                            "reason": "GPU 紧张，人工确认跳过"}],
    }, status=NodeTask.Status.DONE)

    # u-b 既没出片也没跳过 ⇒ 仍然 fail-closed；
    # u-c 被人工跳过 ⇒ **不在缺镜清单里**（否则「跳过」就白跳了）
    with pytest.raises(assembly.AssemblyError) as exc:
        assembly.collect_shot_clips(run)
    assert exc.value.reason_code == "missing_shots"
    assert "u-b" in exc.value.reason_text
    assert "u-c" not in exc.value.reason_text

    # 把 u-b 也人工跳过 ⇒ 只剩 u-a 可拼
    skipped = assembly.skipped_shots(run)
    assert skipped and skipped[0]["shot_id"] == "shot-0003"
    r5 = run.nodes.get(node_key="R5")
    progress = dict(r5.progress or {})
    progress["skipped_shots"] = list(progress.get("skipped_shots") or []) + [
        {"shot_id": "shot-0002", "approved_by": "本人", "reason": "人工确认跳过"}]
    r5.progress = progress
    r5.save(update_fields=["progress"])
    collected = assembly.collect_shot_clips(run)
    assert [c["unit_id"] for c in collected] == ["u-a"]


@pytest.mark.django_db
def test_fb_p508_05b_assemble_run_records_skipped_shots(clips):
    """拼接回执必须**如实列出**被跳过的镜（不冒充全片）。"""
    from core.film_bridge import assembly
    from core.models import Artifact, NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    NodeTask.objects.create(run=run, node_key="O2", progress={"units": [
        {"unit_id": "u-a", "shot_ids": ["shot-0001"]},
        {"unit_id": "u-b", "shot_ids": ["shot-0002"]}]}, status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={
        "sample_units": [{"unit": "u-a", "video_path": clips[0]["video_path"],
                          "video_sha256": clips[0]["video_sha256"]}],
        "skipped_shots": [{"shot_id": "shot-0002", "approved_by": "本人",
                            "reason": "人工确认跳过"}],
    }, status=NodeTask.Status.DONE)

    result = assembly.assemble_run(run.id, operator="测试")
    assert result["clip_count"] == 1
    assert result["skipped_shots"][0]["shot_id"] == "shot-0002"
    art = Artifact.objects.filter(pk=result["artifact_id"]).first()
    assert art.meta["skipped_shots"][0]["shot_id"] == "shot-0002"
    assert art.meta["output_kind"] == "preview"
    shutil.rmtree(pathlib.Path(result["assembly_path"]).parent, ignore_errors=True)


def test_fb_p508_05_davinci_xml_structure_and_frames(clips, tmp_path):
    """FCP7 XML：clipitem 数 = 镜数；start/end 连续；总长 = 各镜帧数和。"""
    import xml.etree.ElementTree as ET
    xml_text = davinci_export.build_davinci_xml(clips)
    root = ET.fromstring(xml_text)
    items = root.findall("./sequence/media/video/track/clipitem")
    assert len(items) == 3
    durations = [int(i.findtext("duration")) for i in items]
    starts = [int(i.findtext("start")) for i in items]
    ends = [int(i.findtext("end")) for i in items]
    assert starts == [0, durations[0], durations[0] + durations[1]]
    assert ends == [durations[0], durations[0] + durations[1], sum(durations)]
    assert int(root.findtext("./sequence/duration")) == sum(durations)
    # 每镜引用真实文件路径（pathurl）
    urls = [f.findtext("pathurl") for f in root.findall(".//file")]
    assert all(u and u.startswith("file://localhost/") for u in urls)


@pytest.mark.django_db
def test_fb_p508_06_export_missing_shot_rejected(clips):
    """导出 fail-closed：缺镜 ⇒ 拒绝（与拼接同一 collect 纪律）。"""
    from core.models import NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    NodeTask.objects.create(run=run, node_key="O2", progress={"units": [
        {"unit_id": "u-a", "shot_ids": ["shot-0001"]},
        {"unit_id": "u-x", "shot_ids": ["shot-0002"]}]},
        status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={"sample_units": [
        {"unit": "u-a", "video_path": clips[0]["video_path"],
         "video_sha256": clips[0]["video_sha256"]}]},
        status=NodeTask.Status.DONE)

    with pytest.raises(davinci_export.ExportError) as exc:
        davinci_export.export_davinci_project(run.id)
    assert exc.value.reason_code == "missing_shots"


@pytest.mark.django_db
def test_fb_p508_07_export_self_check_and_honest_verification(clips, tmp_path):
    """导出：XML 自检通过 + `import_verification` 如实标 pending_manual。"""
    from core.models import NodeTask, Run

    run = Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                             pipeline_key="original.h3.local_to_api.v1",
                             pipeline_version=1, definition_snapshot={})
    NodeTask.objects.create(run=run, node_key="O2", progress={"units": [
        {"unit_id": "u-a", "shot_ids": ["shot-0001"]},
        {"unit_id": "u-b", "shot_ids": ["shot-0002"]}]},
        status=NodeTask.Status.DONE)
    NodeTask.objects.create(run=run, node_key="R5", progress={"sample_units": [
        {"unit": "u-a", "video_path": clips[0]["video_path"],
         "video_sha256": clips[0]["video_sha256"]},
        {"unit": "u-b", "video_path": clips[1]["video_path"],
         "video_sha256": clips[1]["video_sha256"]},
    ]}, status=NodeTask.Status.DONE)

    result = davinci_export.export_davinci_project(run.id, out_dir=str(tmp_path))
    assert result["clip_count"] == 2
    assert result["self_check"]["parseable"] is True
    assert result["import_verification"]["status"] == "pending_manual"
    assert "不声称已验证导入" in result["import_verification"]["note"]
    assert pathlib.Path(result["xml_path"]).is_file()
