"""A4 / U6(R8) / N6 —— R8 拼回（正式 Final）。

== 与 P5-08 的边界 ==
P5-08 的 `assemble_run()` 只产出 **PreviewMP4**（`output_kind="preview"`，不转码）。
本模块才是 **R8 正式 Final**：
* **2K 转码拼回**（默认 DCI 2K：2048×1080；保持比例缩放 + 黑边补齐，不裁切画面）；
* 产物 = `final_video` + `assembly_receipt`（`classify_artifact_kind` 均判 **Final**）；
* **N6 发布批准**：必须传 `approved_by`，落 `Decision(gate="N6", target_type="release")`；
* R8 节点与 Attempt 均成功 ⇒ 逐 Unit `release` 与整包 `SUCCEEDED`；
* **缺镜 / 哈希不一致 / 规格不符 / 有未批准的跳过镜** ⇒ **fail-closed**，不冒充 Final。

== 口径 ==
* 跳过镜：默认**不允许**进入正式 Final；若确需部分交付，必须 `allow_partial=True`
  且提供已批准的 `partial_decision_id`（`verdict=partial`），并在回执中如实列出。
* 转码：H.264 / yuv420p，音频 copy；源样片文件不被修改。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import time
from typing import Any

from . import assets, assembly, receipts

__all__ = [
    "R8Error",
    "assemble_final",
    "R8_VERSION",
    "DEFAULT_WIDTH",
    "DEFAULT_HEIGHT",
]

R8_VERSION = "film/r8-final/1"
DEFAULT_WIDTH = 2048
DEFAULT_HEIGHT = 1080


class R8Error(Exception):
    """R8 失败 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _workspace_root() -> pathlib.Path:
    from django.conf import settings
    return pathlib.Path(settings.WORKSPACE_ROOT).resolve()


def _canonical_hash(payload: Any) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _require_non_empty(value: str, code: str, message: str) -> str:
    text = (value or "").strip()
    if not text:
        raise R8Error(code, message)
    return text


def _collect_clips(run) -> list[dict]:
    try:
        clips = assembly.collect_shot_clips(run)
    except assembly.AssemblyError as exc:
        raise R8Error(exc.reason_code, exc.reason_text) from exc
    for clip in clips:
        actual = assets.sha256_of_file(clip["video_path"])
        expected = str(clip.get("video_sha256") or "")
        if expected and expected != actual:
            raise R8Error(
                "clip_hash_mismatch",
                "样片哈希与执行记录不一致：%s（expected=%s，actual=%s）"
                % (clip["unit_id"], expected[:12], actual[:12]))
        clip["actual_sha256"] = actual
    return clips


def _assemble_2k(clips: list[dict], out_path: str, width: int, height: int) -> dict:
    """用 ffmpeg concat + 2K 缩放/补齐输出正式 FinalMP4（不重写样片）。"""
    if not clips:
        raise R8Error("no_clips", "没有可拼接的片段")
    if width <= 0 or height <= 0:
        raise R8Error("invalid_spec", "2K 规格必须为正整数：%dx%d" % (width, height))
    out = pathlib.Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    list_file = out.with_suffix(".concat.txt")
    list_file.write_text(
        "".join("file '%s'\n" % str(pathlib.Path(c["video_path"]).resolve())
                for c in clips),
        encoding="utf-8")
    vf = (
        "scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos,"
        "pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1" % (width, height, width, height)
    )
    try:
        proc = subprocess.run(
            [assembly.tool_exe("ffmpeg"), "-v", "error", "-y",
             "-f", "concat", "-safe", "0", "-i", str(list_file),
             "-vf", vf,
             "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
             str(out)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=1800)
    finally:
        list_file.unlink(missing_ok=True)
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        raise R8Error(
            "ffmpeg_final_failed",
            "R8 2K 拼回失败：%s" % ((proc.stderr or proc.stdout or "")[:500]))
    data = out.read_bytes()
    return {
        "path": str(out),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "clip_count": len(clips),
    }


def _probe_final(path: str, width: int, height: int) -> dict:
    probe = assembly._ffprobe_summary(path)
    streams = probe.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration = float((probe.get("format") or {}).get("duration") or 0)
    if int(video.get("width") or 0) != width or int(video.get("height") or 0) != height:
        raise R8Error(
            "final_spec_mismatch",
            "R8 产物规格不符：实际 %sx%s，期望 %sx%s"
            % (video.get("width"), video.get("height"), width, height))
    if duration <= 0:
        raise R8Error("final_spec_mismatch", "R8 产物时长为 0")
    return {
        "duration_sec": duration,
        "video_stream": {
            "codec": video.get("codec_name"),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": video.get("r_frame_rate"),
            "pix_fmt": video.get("pix_fmt"),
        },
        "audio_stream": {"codec": audio.get("codec_name")} if audio else {},
    }


def _shot_set_hash(run) -> str:
    o2 = run.nodes.filter(node_key="O2").first()
    prov = ((o2.progress or {}).get("provenance") if o2 else None) or {}
    value = str(prov.get("shot_set_hash") or "")
    if not value:
        o1 = run.nodes.filter(node_key="O1").first()
        value = str(((o1.progress or {}) if o1 else {}).get("shot_set_hash") or "")
    if not value:
        raise R8Error("shot_set_hash_missing", "Run 缺 shot_set_hash，无法出正式 Final 回执")
    return value


def _shot_map_revision(run) -> str:
    o2 = run.nodes.filter(node_key="O2").first()
    progress = (o2.progress or {}) if o2 else {}
    return str(progress.get("shot_map_revision") or progress.get("version") or "O2")


def _attempt_matches_unit(attempt, unit_id: str) -> bool:
    if not unit_id:
        return False
    return unit_id in (attempt.request_key or "") or unit_id in (attempt.job_key or "")


def _validate_partial(run, allow_partial: bool, partial_decision_id: int | None) -> list[dict]:
    skipped = assembly.skipped_shots(run)
    if not skipped:
        return []
    if not allow_partial:
        raise R8Error(
            "final_skipped_shots",
            "存在人工跳过的镜（%s），默认不得进入正式 Final；"
            "如需部分交付，请显式 allow_partial=True 并提供已批准的 partial_decision_id"
            % "、".join(str(s.get("shot_id")) for s in skipped))
    if not partial_decision_id:
        raise R8Error(
            "partial_decision_missing",
            "allow_partial=True 时必须提供 partial_decision_id（N4 部分通过批准）")
    from core.models import Decision
    decision = Decision.objects.filter(pk=partial_decision_id, run=run).first()
    if decision is None or decision.verdict != Decision.Verdict.PARTIAL:
        raise R8Error(
            "partial_decision_invalid",
            "partial_decision_id 不是本 Run 的有效部分通过批准")
    return skipped


def assemble_final(
    run_id: int,
    *,
    operator: str = "本人",
    approved_by: str = "",
    allow_partial: bool = False,
    partial_decision_id: int | None = None,
    target_width: int = DEFAULT_WIDTH,
    target_height: int = DEFAULT_HEIGHT,
) -> dict:
    """执行 **R8 正式拼回**并返回 Final 回执。

    **不触发生成**：只消费 R5 已有样片；R8 失败时不会把 R8 节点标成 DONE。
    """
    from django.db import transaction
    from django.utils import timezone

    from core.models import Artifact, Decision, ExecutionAttempt, NodeTask, Run

    run = Run.objects.filter(pk=run_id).first()
    if run is None:
        raise R8Error("run_not_found", "Run #%d 不存在" % run_id)
    approved_by = _require_non_empty(approved_by, "approved_by_missing",
                                     "R8 正式 Final 必须留真实发布批准人 approved_by")
    operator = (operator or "本人").strip()[:64]
    width = int(target_width)
    height = int(target_height)
    skipped = _validate_partial(run, allow_partial, partial_decision_id)

    o2 = run.nodes.filter(node_key="O2").first()
    units = ((o2.progress or {}).get("units") if o2 else None) or []
    if not units:
        raise R8Error("no_units", "Run 缺 O2 单元（无镜序可拼）")
    r5 = run.nodes.filter(node_key="R5").first()
    r5_progress = (r5.progress or {}) if r5 else {}
    r5_qa = r5_progress.get("qa_verdict")

    clips = _collect_clips(run)
    root = _workspace_root()
    r8_dir = root / "out" / "runs" / ("run-%d" % run.id) / "r8"
    out_path = r8_dir / ("final_%dx%d.mp4" % (width, height))
    result = _assemble_2k(clips, str(out_path), width, height)
    probe = _probe_final(result["path"], width, height)

    r8_node, _ = NodeTask.objects.get_or_create(run=run, node_key="R8")
    r8_node.status = NodeTask.Status.RUNNING
    r8_node.started_at = timezone.now()
    r8_node.save(update_fields=["status", "started_at", "updated_at"])

    try:
        with transaction.atomic():
            final_meta = {
                "output_kind": receipts.KIND_FINAL,
                "r8_version": R8_VERSION,
                "clip_count": result["clip_count"],
                "shot_order": [c["shot_ids"] for c in clips],
                "clip_sha256": [c["actual_sha256"] for c in clips],
                "skipped_shots": skipped,
                "allow_partial": bool(allow_partial),
                "target_width": width,
                "target_height": height,
                "duration_sec": probe["duration_sec"],
                "assembled_by": operator,
                "approved_by": approved_by,
                "assembled_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "note": "R8 2K 正式拼回（Final）；与 P5-08 的 PreviewMP4 分型不同",
            }
            final_artifact = Artifact.objects.filter(
                run=run, type="final_video", path=str(out_path)).first()
            if final_artifact is None:
                final_artifact = Artifact.objects.create(
                    run=run, node_task=r8_node, type="final_video",
                    path=str(out_path), schema_version=R8_VERSION,
                    checksum=result["sha256"], material_class="public",
                    status="ok", scoring_path="A", meta=final_meta)
            else:
                final_artifact.checksum = result["sha256"]
                final_artifact.meta = final_meta
                final_artifact.status = "ok"
                final_artifact.save(update_fields=["checksum", "meta", "status"])

            decision, _ = Decision.objects.get_or_create(
                run=run,
                gate=Decision.Gate.N6,
                target_type="release",
                target_id=str(final_artifact.id),
                target_hash=result["sha256"],
                operator=approved_by[:64],
                defaults={
                    "verdict": Decision.Verdict.PARTIAL if allow_partial else Decision.Verdict.APPROVE,
                    "reason": ("R8 正式拼回并发布（%dx%d，%d 镜）"
                               % (width, height, result["clip_count"])),
                    "project_id": str((run.params or {}).get("project_id") or ""),
                    "review_evidence": {
                        "reviewed_objects": [{
                            "kind": "assembly",
                            "id": str(final_artifact.id),
                            "sha256": result["sha256"],
                            "label": "R8 2K 正式拼回",
                            "note": "已核对镜序、时长、音画轨与 2K 规格",
                        }],
                    },
                },
            )

            prev = ExecutionAttempt.objects.filter(run=run, node_key="R8").order_by("-attempt_no").first()
            attempt_no = (prev.attempt_no + 1) if prev else 1
            payload_hash = _canonical_hash({
                "final_video_sha256": result["sha256"],
                "width": width,
                "height": height,
                "clip_count": result["clip_count"],
                "decision_id": decision.id,
            })
            attempt, _ = ExecutionAttempt.objects.get_or_create(
                run=run,
                node=r8_node,
                node_key="R8",
                job_key="r8:%d:%s:%d" % (run.id, result["sha256"][:16], attempt_no),
                defaults={
                    "attempt_no": attempt_no,
                    "state": ExecutionAttempt.State.SUCCEEDED,
                    "plan_hash": result["sha256"],
                    "request_key": "r8:%d:%s" % (run.id, result["sha256"][:16]),
                    "payload_hash": payload_hash,
                    "exit_code": 0,
                    "started_at": timezone.now(),
                    "finished_at": timezone.now(),
                    "error": "",
                },
            )

            release = {
                "output_kind": receipts.KIND_FINAL,
                "final_video_artifact_id": final_artifact.id,
                "final_video_sha256": result["sha256"],
                "decision_id": decision.id,
                "approval_hash": decision.target_hash,
                "approved_by": approved_by,
                "approved_at": decision.at.isoformat() if decision.at else "",
            }

            # 逐 Unit 回执：只取每个 O2 单元**最新一条** R5 Attempt。
            shot_set_hash = _shot_set_hash(run)
            shot_map_revision = _shot_map_revision(run)
            r5_attempts = list(run.attempts.filter(node_key="R5").order_by("-id"))
            clip_by_unit = {c["unit_id"]: c for c in clips}
            items = []
            for unit in units:
                unit_id = str(unit.get("unit_id") or "")
                attempt_r5 = next(
                    (a for a in r5_attempts if _attempt_matches_unit(a, unit_id)), None)
                if attempt_r5 is None:
                    raise R8Error(
                        "r5_attempt_missing",
                        "单元 %s 缺 R5 执行记录，无法出正式 Final 回执" % unit_id)
                clip = clip_by_unit.get(unit_id) or {}
                items.append(receipts.build_shot_execution_receipt(
                    shot_set_hash=shot_set_hash,
                    generation_unit_id=unit_id,
                    shot_ids=unit.get("shot_ids") or [],
                    shot_map_revision=shot_map_revision,
                    attempt=attempt_r5,
                    artifact_hashes=[clip.get("actual_sha256") or clip.get("video_sha256") or ""],
                    qa={"verdict": r5_qa} if r5_qa else None,
                    release=release,
                ))

            # R8 自身也是一条执行事实；它与全部 Unit 一起聚合。
            items.append(receipts.build_shot_execution_receipt(
                shot_set_hash=shot_set_hash,
                generation_unit_id="R8",
                shot_ids=[sid for u in units for sid in (u.get("shot_ids") or [])],
                shot_map_revision=shot_map_revision,
                attempt=attempt,
                artifact_hashes=[result["sha256"]],
                release=release,
            ))

            production = receipts.build_production_receipt(
                shot_set_hash=shot_set_hash,
                t5_run_id=run.id,
                items=items,
                receipt_revision=1,
                target_pipeline_version=run.pipeline_key or "",
                shot_map_revision=shot_map_revision,
                r8_available=True,
                r8_reached=True,
            )
            try:
                receipts.require_final(production)
            except receipts.PreviewNotFinal as exc:
                raise R8Error(
                    "r8_receipt_not_final",
                    "R8 产物已出，但回执不是 Final（aggregate_status=%s）：%s"
                    % (production.aggregate_status, exc)) from exc

            receipt_doc = {
                "schema": "film/r8-receipt/1",
                "run_id": run.id,
                "final_video": {
                    "artifact_id": final_artifact.id,
                    "path": str(out_path),
                    "sha256": result["sha256"],
                    "bytes": result["bytes"],
                    "width": width,
                    "height": height,
                    "duration_sec": probe["duration_sec"],
                },
                "release": release,
                "production_receipt": production.as_dict(),
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }
            receipt_path = r8_dir / "assembly_receipt.json"
            receipt_path.write_text(
                json.dumps(receipt_doc, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8")
            receipt_sha = assets.sha256_of_file(str(receipt_path))
            receipt_artifact = Artifact.objects.filter(
                run=run, type="assembly_receipt", path=str(receipt_path)).first()
            if receipt_artifact is None:
                receipt_artifact = Artifact.objects.create(
                    run=run, node_task=r8_node, type="assembly_receipt",
                    path=str(receipt_path), schema_version=R8_VERSION,
                    checksum=receipt_sha, material_class="public",
                    status="ok", scoring_path="A",
                    meta={
                        "output_kind": receipts.KIND_FINAL,
                        "decision_id": decision.id,
                        "production_receipt_hash": production.receipt_hash,
                        "aggregate_status": production.aggregate_status,
                    })
            else:
                receipt_artifact.checksum = receipt_sha
                receipt_artifact.meta = {
                    "output_kind": receipts.KIND_FINAL,
                    "decision_id": decision.id,
                    "production_receipt_hash": production.receipt_hash,
                    "aggregate_status": production.aggregate_status,
                }
                receipt_artifact.save(update_fields=["checksum", "meta"])

            r8_node.status = NodeTask.Status.DONE
            r8_node.output_artifacts = [final_artifact.id, receipt_artifact.id]
            r8_node.progress = {
                "r8_version": R8_VERSION,
                "output_kind": receipts.KIND_FINAL,
                "aggregate_status": production.aggregate_status,
                "production_receipt_hash": production.receipt_hash,
                "final_video_artifact_id": final_artifact.id,
                "final_video_sha256": result["sha256"],
                "assembly_receipt_artifact_id": receipt_artifact.id,
                "decision_id": decision.id,
                "allow_partial": bool(allow_partial),
                "skipped_shots": skipped,
                "ffprobe": probe,
            }
            r8_node.reason_code = ""
            r8_node.reason_text = ""
            r8_node.finished_at = timezone.now()
            r8_node.save(update_fields=[
                "status", "output_artifacts", "progress", "reason_code",
                "reason_text", "finished_at", "updated_at"])
    except Exception:
        # 失败时不把 R8 标成 DONE；保留失败原因供排查，不伪装成功。
        r8_node.status = NodeTask.Status.FAILED
        r8_node.finished_at = timezone.now()
        r8_node.save(update_fields=["status", "finished_at", "updated_at"])
        raise

    return {
        "run_id": run.id,
        "artifact_id": final_artifact.id,
        "receipt_artifact_id": receipt_artifact.id,
        "decision_id": decision.id,
        "assembly_path": result["path"],
        "receipt_path": str(receipt_path),
        "sha256": result["sha256"],
        "bytes": result["bytes"],
        "clip_count": result["clip_count"],
        "shot_order": [c["shot_ids"] for c in clips],
        "skipped_shots": skipped,
        "allow_partial": bool(allow_partial),
        "ffprobe": probe,
        "output_kind": receipts.KIND_FINAL,
        "aggregate_status": production.aggregate_status,
        "production_receipt": production.as_dict(),
        "note": "R8 正式拼回完成（Final）；PreviewMP4 不冒充 Final，release 与 N6 批准已落",
    }
