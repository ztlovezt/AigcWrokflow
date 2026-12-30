"""人工修订阶段「完整交付稿」（document）—— 编辑修订的**受控写面**。

== 为什么单独成模块 ==

`workbench_write_api.py` 的纪律明确「采用/锁稿不走本模块」。人工修订既要
**创建新产物**、又要**采用锁稿**，因此放到这里，与出稿（`generation_api`）
和采用（`generation_api.adopt_stage`）平级，不污染既有模块的职责边界。

== 口径（与用户确认过的三项决策一致） ==

1. **新建草稿 + 采用**：不覆盖源 Artifact。复制其 payload，只替换 `document`，
   落一条新 Artifact（`human_revised`），再走 P2-06 `lock_draft` 锁稿
   ⇒ 原稿自动留在 `workbench/versions` 里，可「切回此版」。
2. **document 是权威，结构化字段随它对齐**：完整交付稿才是本次要改的对象；
   结构化字段**从修订后的 document 重新抽取**（`revision_sync`），
   因为下游只读结构化字段 —— 不同步的话用户的修改对下游无效，
   且产物内部会出现「一套数字两个说法」。
3. **不做「另存草稿」**：本端点只有「保存并采用」一个出口，取消在前端完成。

== fail-closed ==

* `project_id` / `stage` / `artifact_id` / `document` 缺一 ⇒ 400；
* `document` 必须是非空字符串 ⇒ 400（不接受空稿覆盖）；
* 源产物不存在 / 不属于该项目 / 不是该阶段 ⇒ 404 / 409；
* 源产物没有 `document` 字段（旧稿）⇒ 409，不凭空造一份；
* 内容未变 ⇒ 409 `document_unchanged`（不做无意义的版本噪音）；
* 正文与结构化字段**对齐不了**（如分场总表解析不出场次时长）⇒ 409，
   不落一份自相矛盾的稿；
* 锁稿冲突 ⇒ 409（透传 `LockConflict.reason_code`）。
"""
from __future__ import annotations

import json

from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import (constraints, lock_service, revision_sync, revisions, stages,
               workbench_api)

_STAGE_ARTIFACT_TYPE = "film_stage"


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _semantic_notes(project_id: str, stage_id: str, payload: dict) -> list[str]:
    """跑一遍该阶段的语义规则，把失败项作为**提醒**回给用户（不拦落稿）。

    复用 `stages.semantic_failures`（不另写一套判定）；路线目标时长从项目
    当前路线取（与出稿同源）。取不到路线 ⇒ 返回空列表（提醒缺席，
    不是拒绝依据）。
    """
    from . import routes as routes_mod

    try:
        route = routes_mod.load_route(workbench_api.current_route(project_id))
    except Exception:  # noqa: BLE001 —— 取不到路线就只是没有提醒
        return []
    try:
        failures = stages.semantic_failures(stage_id, payload, {
            "route_target_duration_sec": route.target_duration_sec,
        })
    except Exception:  # noqa: BLE001 —— 规则跑不起来不当成失败
        return []
    return list(failures)


def _append_revision_message(project_id: str, stage_id: str, artifact_id: int,
                             revised_fields: list[str],
                             semantic_notes: list[str]) -> str:
    """把「人工修订并采用」写进该阶段的对话历史。

    写不进去**不阻断落稿**（稿已经落库并锁了）—— 对话留痕是展示层的事，
    但要**如实回报**原因，不能悄悄吞掉（否则用户看不到自己改的那一版）。
    """
    try:
        from . import stage_sessions as sessions_mod

        text = "已按人工修订保存并采用（artifact %d）" % artifact_id
        if revised_fields:
            text += "；结构化字段已随正文更新：" + "；".join(revised_fields)
        if semantic_notes:
            text += "；注意：" + "；".join(semantic_notes)
        sessions_mod.append_messages(
            project_id, stage_id,
            [{"role": "ai", "text": text, "artifact_id": artifact_id}],
            status="drafted")
        return ""
    except Exception as exc:  # noqa: BLE001 —— 留痕失败不阻断落稿
        return "%s: %s" % (type(exc).__name__, exc)


@api_view(["POST"])
def revise_stage_document(request):
    """POST /api/film-bridge/workbench/revise —— 人工修订完整交付稿并采用。

    入参：::

        {"project_id": "proj-…", "stage": "S03", "artifact_id": 451,
         "document": "# 世界观\\n…（完整 Markdown）",
         "operator": "本人", "approved_by": "本人"}

    返回与 `workbench/adopt` 同形的锁稿结果，另加 `new_artifact_id` /
    `source_artifact_id` / `revision` 便于页面展示「编辑后已另存新稿」。
    """
    body = request.data if isinstance(request.data, dict) else {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = str(body.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    raw_artifact_id = body.get("artifact_id")
    if raw_artifact_id in (None, ""):
        return _blocked("artifact_id_missing", "缺 artifact_id（必须明确修订的是哪一版）")
    try:
        artifact_id = int(raw_artifact_id)
    except (TypeError, ValueError):
        return _blocked("artifact_id_invalid", "artifact_id 必须是整数：%r" % raw_artifact_id)

    document = body.get("document")
    if not isinstance(document, str) or not document.strip():
        return _blocked("document_missing", "缺 document（完整交付稿正文，必须非空）")
    document = document.strip()

    operator = str(body.get("operator") or "本人")
    approved_by = str(body.get("approved_by") or operator)

    from core.models import Artifact

    source = Artifact.objects.filter(pk=artifact_id).first()
    if source is None:
        return _blocked("artifact_not_found", "产物不存在：%d" % artifact_id, 404)
    if source.type != _STAGE_ARTIFACT_TYPE:
        return _blocked("artifact_type_mismatch",
                        "产物类型不是阶段稿：%s" % source.type, 409)
    meta = source.meta if isinstance(source.meta, dict) else {}
    if str(meta.get("project_id") or "") != project_id:
        return _blocked("artifact_project_mismatch",
                        "产物不属于该项目（project_id=%r）" % meta.get("project_id"), 409)
    if str(meta.get("stage") or "") != stage_id:
        return _blocked("artifact_stage_mismatch",
                        "产物不属于该阶段（stage=%r）" % meta.get("stage"), 409)

    payload = meta.get("payload")
    if not isinstance(payload, dict):
        return _blocked("payload_missing", "源产物没有 payload，无法安然复制", 409)
    if "document" not in payload:
        return _blocked("document_field_missing",
                        "源产物没有 document 字段（旧稿不支持人工修订）", 409)
    # 两边都 strip 后比较：原稿常带尾换行，用户原样提交不应判成「改了」。
    if str(payload.get("document") or "").strip() == document:
        return _blocked("document_unchanged", "正文未变化，未创建新版本", 409)

    stage_def = stages.load_stage(stage_id)

    # ① document 是权威：结构化字段从修订稿重新抽取（下游只读结构化字段，
    #    不同步 ⇒ 用户的修改对下游无效，且产物内部两套数字）。
    try:
        new_payload, revised_fields = revision_sync.sync_structured_fields(
            stage_id, document, payload)
    except revision_sync.RevisionSyncError as exc:
        return _blocked(exc.reason_code, exc.reason_text, 409)
    new_payload["document"] = document
    serialized = json.dumps(new_payload, ensure_ascii=False, sort_keys=True, indent=2)
    content_hash = revisions.content_hash_of(serialized)
    payload_hash = constraints.compute_payload_hash(new_payload)

    from django.utils import timezone

    new_meta = dict(meta)
    new_meta.update({
        "payload": new_payload,
        "payload_hash": payload_hash,
        "revision_source": "human_revised",
        "revised_from_artifact": source.id,
        "revised_by": approved_by,
        "revised_at": timezone.now().isoformat(),
        "llm_source": "human_edit",  # 明确：这一版**不是**模型出的
    })

    run = source.run
    # Artifact 有 unique(run, type, path) —— 新稿必须换一个 path，
    # 否则与源稿撞唯一约束（实测 6 例失败的根因）。
    # 路径带新稿标记与源 artifact id：一眼可辨来源，且不碰源稿路径。
    # 同一源稿可修订多次 ⇒ 加序号，撞到就往后找（不覆盖任何既有稿）。
    base_path = "%s.revised-%d" % (source.path, source.id)
    artifact_path = base_path
    suffix = 2
    while Artifact.objects.filter(run=run, type=_STAGE_ARTIFACT_TYPE, path=artifact_path).exists():
        artifact_path = "%s-%d" % (base_path, suffix)
        suffix += 1
    new_artifact = Artifact.objects.create(
        run=run,
        type=_STAGE_ARTIFACT_TYPE,
        path=artifact_path,
        schema_version=source.schema_version,
        checksum=content_hash,
        material_class=source.material_class,
        status="ok",
        scoring_path=source.scoring_path,
        meta=new_meta,
    )

    # ② 与 adopt 同一套锁稿语义（P2-06 唯一当前锁 + CAS + 依赖清单哈希）。
    manifest_hash = str(meta.get("manifest_hash") or "")
    current = lock_service.find_current_lock(project_id, stage_id)
    try:
        result = lock_service.lock_draft(lock_service.LockRequest(
            run=new_artifact.run,
            artifact=new_artifact,
            project_id=project_id,
            stage=stage_id,
            expected_hash=new_artifact.checksum,
            expected_revision=new_artifact.revision,
            dependency_manifest_hash=manifest_hash,
            expected_lock_revision=(current.revision if current else 0),
            operator=operator,
            reason="P3-09 页面人工修订后采用",
        ))
    except lock_service.LockConflict as exc:
        return _blocked(exc.reason_code, exc.detail or str(exc), 409)
    except Exception as exc:  # noqa: BLE001
        return _blocked("revise_adopt_failed",
                        "%s: %s" % (type(exc).__name__, exc), 500)

    # ③ 与 adopt 同口径：作废同阶段的跳过决定（锁成功之后）。
    revisions.invalidate_skipped_records(
        project_id, [stage_id], reason="该阶段已由人工修订采用锁稿（原跳过决定作废）")

    # ④ 修订采用 ⇒ 下游标脏（与改稿同口径：上游正文变了，下游须重做）。
    stale_marks = revisions.propagate_stale(
        project_id, stage_id, reason="upstream_revised",
        from_revision=new_artifact.revision)

    # ⑤ 语义层提醒：修订稿可能与阶段契约冲突（如 S04 分场秒数合计不等于
    #    路线目标时长）。**不拦落稿**（用户明确要改的内容），但必须回话 ——
    #    否则用户改完才发现下游会拒绝，且平台没给出任何解释。
    semantic_notes = _semantic_notes(project_id, stage_id, new_payload)

    # ⑥ 修订要在**对话历史里留痕**：否则这一版只进「历史版本」，
 #    用户在对话栏看到的仍是修订前的稿 ⇒ 以为「保存了但内容没变」。
    session_note = _append_revision_message(
        project_id, stage_id, new_artifact.id, revised_fields, semantic_notes)

    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "source_artifact_id": source.id,
        "new_artifact_id": new_artifact.id,
        "revision": new_artifact.revision,
        "lock_id": result.lock.id,
        "lock_revision": result.lock.revision,
        "created": result.created,
        "counts_as_lock": stage_def.counts_as_lock,
        "approved_by": approved_by,
        "stale_downstream": [m.stage for m in stale_marks],
        "revised_fields": revised_fields,
        "semantic_notes": semantic_notes,
        "session_note": session_note,
    })
