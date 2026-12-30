"""A4 / U6(R8) / N6 · R8 拼回（正式 Final）。

验收口径：
* 真实 2K 转码拼回（默认 2048×1080，保持比例 + 黑边补齐）；
* 产物 = `final_video` + `assembly_receipt`（均 Final）；
* N6 发布批准必须真实存在（`approved_by` 必填）；
* 逐 Unit `release` 与整包 `aggregate_status=SUCCEEDED`；
* 缺镜 / 样片哈希不一致 / 2K 规格不符 / 未批准的跳过镜 ⇒ fail-closed，不冒充 Final。
"""
from __future__ import annotations

import subprocess

import pytest

from core.film_bridge import assembly, assets, r8_final, receipts


def _make_clip(path, color="red", seconds=0.5):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [assembly.tool_exe("ffmpeg"), "-v", "error", "-y",
         "-f", "lavfi", "-i", f"color=c={color}:s=64x64:d={seconds}:r=12",
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
         "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(path)],
        check=True, capture_output=True, timeout=120)
    return path


def _seed_run(root, *, clip_count=2, skip_second=False, wrong_hash=False):
    from core.models import ExecutionAttempt, NodeTask, Run

    run = Run.objects.create(
        stage="T5", status=Run.Status.RUNNING,
        params={"project_id": "proj-r8-test"},
        pipeline_key="original.h3.local_to_api.v1", pipeline_version=1,
        definition_snapshot={})
    units = []
    samples = []
    r5 = NodeTask.objects.create(run=run, node_key="R5", status=NodeTask.Status.DONE)
    o2 = NodeTask.objects.create(
        run=run, node_key="O2", status=NodeTask.Status.DONE,
        progress={
            "version": "original/o2/1",
            "provenance": {"shot_set_hash": "a" * 64},
            "units": units,
        })
    for idx in range(1, clip_count + 1):
        unit_id = f"unit-shot-{idx:04d}"
        shot_id = f"shot-{idx:04d}"
        units.append({
            "unit_id": unit_id,
            "shot_ids": [shot_id],
            "ordinal": idx,
        })
        if skip_second and idx == 2:
            continue
        clip = _make_clip(root / "out" / "runs" / f"run-{run.id}" / "samples" / f"{unit_id}.mp4",
                          color="red" if idx == 1 else "blue")
        actual = assets.sha256_of_file(str(clip))
        samples.append({
            "unit": unit_id,
            "video_path": str(clip.relative_to(root)),
            "video_sha256": ("0" * 64) if wrong_hash and idx == 1 else actual,
        })
        ExecutionAttempt.objects.create(
            run=run, node=r5, node_key="R5", state=ExecutionAttempt.State.SUCCEEDED,
            plan_hash="b" * 64, attempt_no=idx,
            request_key=f"run{run.id}:{unit_id}:a{idx}",
            payload_hash="c" * 64, exit_code=0)
    o2.save()
    r5.progress = {
        "sample_units": samples,
        "sample_count": len(samples),
        "qa_verdict": "PASS",
        "skipped_shots": ([{"shot_id": "shot-0002", "approved_by": "负责人"}]
                          if skip_second else []),
    }
    r5.save()
    return run


@pytest.mark.django_db
def test_fb_a4_01_real_2k_final_with_release_and_succeeded(tmp_path, settings, client):
    settings.WORKSPACE_ROOT = str(tmp_path)
    run = _seed_run(tmp_path)
    result = r8_final.assemble_final(
        run.id, operator="本人", approved_by="负责人")

    assert result["output_kind"] == receipts.KIND_FINAL
    assert result["aggregate_status"] == receipts.AGGREGATE_SUCCEEDED
    assert result["ffprobe"]["video_stream"]["width"] == 2048
    assert result["ffprobe"]["video_stream"]["height"] == 1080
    assert result["ffprobe"]["duration_sec"] > 0
    assert receipts.classify_artifact_kind(
        artifact_type="final_video", node_key="R8") == receipts.KIND_FINAL
    assert receipts.classify_artifact_kind(
        artifact_type="assembly_receipt", node_key="R8") == receipts.KIND_FINAL

    production = result["production_receipt"]
    assert production["aggregate_status"] == receipts.AGGREGATE_SUCCEEDED
    assert all(item["release"] for item in production["items"])
    assert production["output_kind"] == receipts.KIND_FINAL
    final_obj = receipts.ProductionReceipt(
        shot_set_hash="a" * 64, t5_run_id=run.id, items=[],
        aggregate_status=production["aggregate_status"], receipt_revision=1)
    receipts.require_final(final_obj)

    from core.models import Artifact, Decision, NodeTask
    assert Artifact.objects.filter(run=run, type="final_video", status="ok").exists()
    assert Artifact.objects.filter(run=run, type="assembly_receipt", status="ok").exists()
    decision = Decision.objects.get(id=result["decision_id"])
    assert decision.gate == Decision.Gate.N6
    assert decision.verdict == Decision.Verdict.APPROVE
    assert decision.target_hash == result["sha256"]
    r8_node = NodeTask.objects.get(run=run, node_key="R8")
    assert r8_node.status == NodeTask.Status.DONE

    response = client.post("/api/film-bridge/assembly/r8", {
        "run_id": run.id, "operator": "本人", "approved_by": "负责人",
    }, content_type="application/json")
    assert response.status_code == 201
    assert response.json()["aggregate_status"] == receipts.AGGREGATE_SUCCEEDED


@pytest.mark.django_db
def test_fb_a4_02_missing_approval_and_missing_shots_fail_closed(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    run = _seed_run(tmp_path)
    with pytest.raises(r8_final.R8Error) as exc:
        r8_final.assemble_final(run.id, operator="本人", approved_by="")
    assert exc.value.reason_code == "approved_by_missing"

    # 真缺镜（无样片且未人工跳过）⇒ 缺镜 fail-closed。
    r5_node = run.nodes.get(node_key="R5")
    r5_node.progress = {
        "sample_units": [s for s in (r5_node.progress or {}).get("sample_units", []) if s.get("unit") != "unit-shot-0002"],
        "skipped_shots": [],
    }
    r5_node.save(update_fields=["progress"])
    with pytest.raises(r8_final.R8Error) as exc2:
        r8_final.assemble_final(run.id, approved_by="负责人")
    assert exc2.value.reason_code == "missing_shots"


@pytest.mark.django_db
def test_fb_a4_03_clip_hash_mismatch_fail_closed(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    run = _seed_run(tmp_path, wrong_hash=True)
    with pytest.raises(r8_final.R8Error) as exc:
        r8_final.assemble_final(run.id, approved_by="负责人")
    assert exc.value.reason_code == "clip_hash_mismatch"
    from core.models import NodeTask
    r8_node = NodeTask.objects.filter(run=run, node_key="R8").first()
    assert r8_node is None or r8_node.status != NodeTask.Status.DONE


@pytest.mark.django_db
def test_fb_a4_04_skipped_shots_require_partial_decision(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    run = _seed_run(tmp_path, skip_second=True)
    with pytest.raises(r8_final.R8Error) as exc:
        r8_final.assemble_final(run.id, approved_by="负责人")
    assert exc.value.reason_code == "final_skipped_shots"
    with pytest.raises(r8_final.R8Error) as exc2:
        r8_final.assemble_final(
            run.id, approved_by="负责人", allow_partial=True)
    assert exc2.value.reason_code == "partial_decision_missing"
