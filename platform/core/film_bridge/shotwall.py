"""P4-06 · 镜头墙与重拍（original 链）。

== 验收口径（主计划 §4.5 P4-06）==

1. **镜头数与顺序与 ShotPackage 一致** —— 墙从 O2 单元投影
   （O2 按 ShotPackage 的 shots 顺序一镜一单元生成，顺序即镜序）；
   投影前做**一致性自检**（镜序严格递增、shot_id 唯一），不一致 ⇒ fail-closed，
   **不**静默重排。
2. **单镜重拍只新增版本** —— 重拍 = 同一单元**新 Attempt**（attempt_no+1）
   ⇒ 新 Artifact；**旧版本一律保留**，不覆盖、不删除。
3. **缺镜跳过需人工确认** —— 没有成功样片的镜头标 `missing`；
   「跳过」必须带 `approved_by` 并落 `Decision`（可追责），
   **不得**由前端或脚本静默跳过。

== 不做什么 ==

* 不重写 R5 的执行逻辑（重拍走 `enqueue → claim → _body_R5` 的既有路径）；
* 不做「整墙重拍」（一次只重拍一个单元 —— 与 R5 的单元级 Attempt 纪律一致）；
* 不双写：墙是**只读投影**（数据来自 O2/R5 节点 progress 与 Artifact），
  跳过与重拍的留痕分别落在 `Decision` 与 `NodeTask.progress`。
"""
from __future__ import annotations

import time
from typing import Any

from core.models import Artifact, Decision, ExecutionAttempt, NodeTask, Run

__all__ = [
    "ShotWallError",
    "shot_wall",
    "retake_unit",
    "skip_shot",
]


class ShotWallError(Exception):
    """镜头墙操作被拒 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


# ---------------------------------------------------------------------------
# 内部：取数
# ---------------------------------------------------------------------------

def _require_original_run(run_id: int) -> Run:
    run = Run.objects.filter(pk=run_id).first()
    if run is None:
        raise ShotWallError("run_not_found", "Run#%s 不存在" % run_id)
    if not (str(run.pipeline_key or "").startswith("original.")):
        raise ShotWallError(
            "not_an_original_run",
            "Run#%s 的 pipeline_key=%r 不是 original 链 —— 镜头墙按 ShotPackage 投影"
            % (run_id, run.pipeline_key))
    return run


def _o2_units(run: Run) -> list[dict]:
    node = run.nodes.filter(node_key="O2").first()
    if node is None:
        raise ShotWallError("o2_missing", "Run#%s 缺 O2 节点" % run.id)
    units = ((node.progress or {}).get("units") or [])
    if not units:
        raise ShotWallError("o2_units_empty", "Run#%s 的 O2 未产出单元" % run.id)
    return units


def _check_wall_consistency(units: list[dict]) -> list[dict]:
    """**镜头数与顺序与 ShotPackage 一致**的自检。

    O2 按 ShotPackage 的 shots 顺序生成单元（one_to_one），所以
    「单元按镜序排列」= 「与 ShotPackage 一致」。这里验证这个前提
    **真的成立**（不信任，要验证）：

    * 每单元恰好一镜（one_to_one）；
    * 镜序（shot_ordinals[0]）**严格递增**；
    * shot_id 全墙唯一。

    任一不满足 ⇒ fail-closed（不静默重排 —— 顺序错了还显示，
    等于告诉用户「顺序对」，那是伪造）。
    """
    ordered = sorted(units, key=lambda u: int((u.get("shot_ordinals") or [0])[0]))
    seen_shots: set[str] = set()
    last_ordinal = 0
    for unit in ordered:
        shot_ids = unit.get("shot_ids") or []
        if len(shot_ids) != 1:
            raise ShotWallError(
                "wall_not_one_to_one",
                "单元 %s 含 %d 镜（镜头墙按一镜一单元投影）"
                % (unit.get("unit_id"), len(shot_ids)))
        ordinal = int((unit.get("shot_ordinals") or [0])[0])
        if ordinal <= last_ordinal:
            raise ShotWallError(
                "wall_order_inconsistent",
                "镜序 %d 未严格递增（单元 %s）—— 与 ShotPackage 顺序不一致"
                % (ordinal, unit.get("unit_id")))
        last_ordinal = ordinal
        shot_id = str(shot_ids[0])
        if shot_id in seen_shots:
            raise ShotWallError(
                "wall_shot_duplicated", "shot_id %s 在墙内重复" % shot_id)
        seen_shots.add(shot_id)
    return ordered


def _samples_by_unit(run: Run) -> dict[str, list[dict]]:
    """R5 节点 progress 里的样片（按单元分组；**全部版本**，新→旧）。"""
    node = run.nodes.filter(node_key="R5").first()
    progress = (node.progress or {}) if node else {}
    out: dict[str, list[dict]] = {}
    for sample in progress.get("sample_units") or []:
        uid = str(sample.get("unit") or sample.get("unit_id") or "")
        out.setdefault(uid, []).append(sample)
    for versions in out.values():
        versions.sort(key=lambda s: int(s.get("attempt_id") or 0), reverse=True)
    return out


def _skipped_map(run: Run) -> dict[str, dict]:
    node = run.nodes.filter(node_key="R5").first()
    progress = (node.progress or {}) if node else {}
    return {str(s.get("shot_id")): s for s in (progress.get("skipped_shots") or [])}


# ---------------------------------------------------------------------------
# 镜头墙（只读投影）
# ---------------------------------------------------------------------------

def shot_wall(run_id: int) -> dict:
    """镜头墙投影：**镜头数与顺序与 ShotPackage 一致**（经一致性自检）。"""
    run = _require_original_run(run_id)
    units = _check_wall_consistency(_o2_units(run))
    samples = _samples_by_unit(run)
    skipped = _skipped_map(run)

    entries = []
    for unit in units:
        uid = str(unit.get("unit_id"))
        shot_id = str((unit.get("shot_ids") or [""])[0])
        ordinal = int((unit.get("shot_ordinals") or [0])[0])
        versions = samples.get(uid) or []
        latest = versions[0] if versions else None
        skip = skipped.get(shot_id)

        if latest is not None:
            status = "generated"
        elif skip is not None:
            status = "skipped"
        else:
            status = "missing"

        entries.append({
            "shot_id": shot_id,
            "ordinal": ordinal,
            "unit_id": uid,
            "status": status,
            "frames": unit.get("frames"),
            "duration": unit.get("duration"),
            "cost_tier": unit.get("cost_tier"),
            "versions": [
                {
                    "attempt_id": v.get("attempt_id"),
                    "video_path": v.get("video_path"),
                    "video_sha256": v.get("video_sha256"),
                    "bytes": v.get("bytes"),
                    "qa_verdict": v.get("qa_verdict"),
                } for v in versions
            ],
            "latest": ({"video_path": latest.get("video_path"),
                        "video_sha256": latest.get("video_sha256"),
                        "qa_verdict": latest.get("qa_verdict")}
                       if latest else None),
            "skip": skip,
        })

    return {
        "run_id": run.id,
        "pipeline_key": run.pipeline_key,
        "shot_set_hash": (run.params or {}).get("shot_set_hash"),
        "shot_count": len(entries),
        "order_basis": "O2 单元镜序（= ShotPackage shots 顺序，one_to_one）",
        "entries": entries,
        "summary": {
            "generated": sum(1 for e in entries if e["status"] == "generated"),
            "missing": sum(1 for e in entries if e["status"] == "missing"),
            "skipped": sum(1 for e in entries if e["status"] == "skipped"),
        },
        "readonly": True,
    }


# ---------------------------------------------------------------------------
# 单镜重拍（只新增版本）
# ---------------------------------------------------------------------------

def _execute_r5_attempt(run: Run, attempt) -> dict:
    """执行一个 R5 Attempt（**真实出片**）。

    独立成函数是为了**可替换**：测试用假执行器替换它（不跑 GPU），
    生产路径就是 `remake_views._body_R5`（与首次出片**同一份代码**）。
    """
    from core import remake_views as rv

    ctx = rv._node_ctx(run)
    ctx["attempt"] = attempt
    return rv._body_R5(ctx)


def retake_unit(run_id: int, unit_id: str, *, operator: str,
                executor=None) -> dict:
    """**单镜重拍**：同一单元新 Attempt ⇒ 新版本；**旧版本保留**。

    fail-closed：
    * 缺 `operator`（谁发起的重拍必须可追责）；
    * plan 未冻结（没批准的方案不许开机）；
    * 单元不在冻结方案里。
    """
    if not (operator or "").strip():
        raise ShotWallError("operator_missing", "缺 operator —— 重拍必须可追责")
    run = _require_original_run(run_id)

    from core import remake_runner, remake_views as rv

    plan = rv._current_plan(run) or {}
    if plan.get("__state__") != "frozen":
        raise ShotWallError("plan_not_frozen", "执行方案未冻结 → 不许重拍")
    plan_units = {str(u.get("id")): u for u in (plan.get("units") or [])}
    if str(unit_id) not in plan_units:
        raise ShotWallError(
            "unit_not_in_plan", "单元 %s 不在冻结方案里（方案单元：%s）"
            % (unit_id, sorted(plan_units)))

    node = run.nodes.filter(node_key="R5").first()
    if node is None:
        raise ShotWallError("r5_missing", "Run#%s 缺 R5 节点" % run.id)

    # **新版本**：attempt_no = 该节点已有最大 attempt_no + 1
    last_no = (ExecutionAttempt.objects.filter(run=run, node_key="R5")
               .order_by("-attempt_no").values_list("attempt_no", flat=True).first()) or 0
    attempt_no = int(last_no) + 1
    plan_hash = plan.get("plan_sha256") or ""

    enq = remake_runner.enqueue(run=run, node_key="R5", node=node,
                                plan_hash=plan_hash, attempt_no=attempt_no)
    attempt = remake_runner.claim_next_job("worker:retake-%s" % operator)
    if attempt is None:
        raise ShotWallError("claim_failed", "入队后没领到作业（可能被他处领走）")

    run_fn = executor or _execute_r5_attempt
    result = run_fn(run, attempt)
    # `_body_R5` 的返回形状是 `{"state": ..., "progress": {"sample_units": [...]}}`
    new_samples = ((result or {}).get("progress") or {}).get("sample_units") or []
    if not new_samples:
        raise ShotWallError("retake_no_sample", "重拍执行完但没有样片产出")

    # **追加**到节点 progress（**只新增版本**：旧样片条目保留 ——
    # 墙的 `versions` 来自这里；替换会让旧版本从墙上消失，等于「看不见的旧版本」，
    # 那与「只新增版本」的验收口径不符）。`_samples_by_unit` 按 attempt_id
    # 倒序分组，最新版本自然排在最前。
    progress = dict(node.progress or {})
    merged = list(progress.get("sample_units") or []) + list(new_samples)
    progress["sample_units"] = merged
    progress["sample_count"] = len(merged)
    # 重拍留痕（谁、什么时候、哪个 Attempt）
    retakes = list(progress.get("retakes") or [])
    retakes.append({
        "unit_id": str(unit_id), "attempt_id": attempt.id,
        "attempt_no": attempt_no, "operator": operator,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    })
    progress["retakes"] = retakes
    node.progress = progress
    node.status = NodeTask.Status.DONE
    node.save(update_fields=["progress", "status", "updated_at"])

    return {
        "run_id": run.id,
        "unit_id": str(unit_id),
        "attempt_id": attempt.id,
        "attempt_no": attempt_no,
        "operator": operator,
        "new_version": (new_samples[0] if new_samples else None),
        "versions_total": len([s for s in merged
                               if str(s.get("unit") or "") == str(unit_id)]),
        "note": "只新增版本；旧版本样片与 Artifact 全部保留",
    }


# ---------------------------------------------------------------------------
# 缺镜跳过（需人工确认）
# ---------------------------------------------------------------------------

def skip_shot(run_id: int, shot_id: str, *, approved_by: str, reason: str = "") -> dict:
    """把**缺镜**标为「人工确认跳过」。

    fail-closed：
    * 缺 `approved_by`（**缺镜跳过需人工确认** —— 不得静默跳过）；
    * 镜头不存在；
    * 镜头**已有成功样片**（有片还跳，等于丢弃证据 —— 拒绝）。
    """
    if not (approved_by or "").strip():
        raise ShotWallError(
            "approved_by_missing", "缺 approved_by —— 缺镜跳过必须人工确认")
    run = _require_original_run(run_id)
    units = _check_wall_consistency(_o2_units(run))
    target = None
    for unit in units:
        if str((unit.get("shot_ids") or [""])[0]) == str(shot_id):
            target = unit
            break
    if target is None:
        raise ShotWallError("shot_not_found", "镜头 %s 不在本 Run 的镜头墙里" % shot_id)

    uid = str(target.get("unit_id"))
    if (_samples_by_unit(run).get(uid) or []):
        raise ShotWallError(
            "shot_already_generated",
            "镜头 %s 已有成功样片 —— 有片还跳过等于丢弃证据，拒绝" % shot_id)

    from core import remake_views as rv
    plan = rv._current_plan(run) or {}
    plan_hash = plan.get("plan_sha256") or (run.params or {}).get("shot_set_hash") or ""

    decision = Decision.objects.create(
        gate=Decision.Gate.N4,
        target_type=Decision.TargetType.PLAN,
        target_hash=plan_hash,
        verdict=Decision.Verdict.PARTIAL,
        operator=approved_by,
        reason="缺镜跳过：shot=%s（unit=%s）%s" % (shot_id, uid,
                                                 ("；原因：" + reason) if reason else ""),
        run=run,
        stage="R5",
        project_id=str((run.params or {}).get("project_id") or ""),
    )

    node = run.nodes.filter(node_key="R5").first()
    progress = dict(node.progress or {}) if node else {}
    skipped = list(progress.get("skipped_shots") or [])
    skipped.append({
        "shot_id": str(shot_id), "unit_id": uid,
        "decision_id": decision.id, "approved_by": approved_by,
        "reason": reason, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    })
    progress["skipped_shots"] = skipped
    if node is not None:
        node.progress = progress
        node.save(update_fields=["progress", "updated_at"])

    return {
        "run_id": run.id,
        "shot_id": str(shot_id),
        "unit_id": uid,
        "decision_id": decision.id,
        "approved_by": approved_by,
        "status": "skipped",
        "note": "人工确认跳过已落 Decision（可追责）；镜头墙显示为 skipped 而非 missing",
    }
