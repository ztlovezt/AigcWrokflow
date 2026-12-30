"""P3-09：原创工作台的**写**交互出口（AI 出稿 / 采用锁稿）。

== 定位 ==

`workbench_api.py` 是**只读**投影；本模块是本项目 P3-09 的**写面**：
页面从「看阶段链」走到「出稿 → 采用/锁稿 → 下一阶段」。

== 写面纪律 ==

* **采用/锁稿一律走 P2-06 的 `lock_service.lock_draft`**（唯一当前锁 + CAS），
  本模块**不另造**锁语义；生成产物由 `generation.generate_stage` 落库。
* **D10**：S07 的首图只自动候选（`SYSTEM_AUTO` / approval=`pending`）。
  「采用」动作若把候选标成 `human_confirmed`，**必须**带 `approved_by`
  （= 操作者）——**不得**把系统自动候选伪装成用户已批准。
* **fail-closed**：缺 `project_id` / 非法 stage / 未落库的产物 ⇒ 400/409，
  **不**兜底返回空数据。

== 错误形态 ==

沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`。
"""
from __future__ import annotations

import json
from pathlib import Path

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import generation, generation_jobs, lock_service, projects, revisions, routes as routes_mod, stages
from . import workbench_api


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _root() -> Path:
    """仓库根（产物与作业记录的**同一**基准 ⇒ `settings.WORKSPACE_ROOT`）。

    ⚠️ 不用 `parents[3]` 硬算 —— 产物路径以 `settings.WORKSPACE_ROOT` 为准
    （`assembly._workspace_root` 同一口径），作业记录必须**同源**，否则
    「产物在 A 处、作业记录在 B 处」会让排障与对账两头找不着。
    """
    from django.conf import settings

    return Path(settings.WORKSPACE_ROOT)


@api_view(["POST"])
def start_generation_job(request):
    """POST /api/film-bridge/workbench/generate-jobs —— **建一个可取消的出稿作业**。

    与 `POST /workbench/generate`（同步）**并存**：本端点**立即返回** `job_id`，
    出稿在**后台线程**里跑；作者可以「不再等待」，也可以**显式取消**。

    ⚠️ **真实出网、消耗真实额度**（与同步端点同一条出站通道）。
    """
    body = request.data if isinstance(request.data, dict) else {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = str(body.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    try:
        stages.load_stage(stage_id)
    except Exception:
        return _blocked("stage_unknown", "未知阶段：%s" % stage_id)

    brief = str(body.get("brief") or "").strip()
    if not brief:
        brief = _brief_from_upstream(project_id, stage_id)
        if not brief:
            return _blocked("brief_missing", "缺 brief（首阶段必填；续写阶段可用已锁上游代替）")
    else:
        # 创意随项目保存：刷新/重进后可恢复，不再只存在浏览器内存。
        workbench_api.save_project_brief(project_id, brief)

    instruction = str(body.get("instruction") or "").strip()
    if len(instruction) > generation.MAX_INSTRUCTION_CHARS:
        return _blocked(
            "instruction_too_long",
            "本阶段修改指令 %d 字，超过上限 %d 字" % (
                len(instruction), generation.MAX_INSTRUCTION_CHARS))

    route_id = str(body.get("route_id") or "").strip()
    if not route_id:
        route_id = workbench_api.current_route(project_id)
    try:
        route = routes_mod.load_route(route_id)
    except routes_mod.RouteError as exc:
        return _blocked("route_unknown", str(exc))

    # 可选模型通道（只增不改）：缺省仍走 rea_video_vlm.env；指定 workbuddyCli 时走本机回环桥。
    provider_id = str(body.get("provider_id") or "").strip()
    model_id = str(body.get("model_id") or "").strip()
    if provider_id and provider_id != "workbuddyCli":
        return _blocked("provider_unknown", "暂不支持的作品级 provider_id：%s" % provider_id)
    if provider_id == "workbuddyCli" and (not model_id or len(model_id) > 128):
        return _blocked("model_missing", "选择 WorkBuddy CLI 通道时必须指定合法 model_id")

    # **出稿模式**（批次 B）：缺省 `draft`（旧调用方逐字不变）。
    mode = str(body.get("mode") or generation.MODE_DRAFT).strip().lower()
    if mode not in generation.MODES:
        return _blocked(
            "mode_unknown",
            "未知的出稿模式 %r（合法：%s）" % (mode, " / ".join(generation.MODES)))

    try:
        record = generation_jobs.start_job(
            root=_root(), project_id=project_id, stage_id=stage_id, brief=brief,
            instruction=instruction or None,
            route_id=route_id,
            target_duration_sec=int(body.get("target_duration_sec") or route.target_duration_sec),
            aspect_ratio=str(body.get("aspect_ratio") or route.aspect_ratio),
            provider_id=provider_id,
            model_id=model_id,
            mode=mode,
        )
    except Exception as exc:  # noqa: BLE001
        return _blocked("job_start_failed", "%s: %s" % (type(exc).__name__, exc), 500)
    return Response(generation_jobs.public_view(record), status=202)


@api_view(["GET"])
def generation_job_status(request):
    """GET /api/film-bridge/workbench/generate-jobs/<job_id> —— 查作业状态。"""
    job_id = (request.query_params.get("job_id") or "").strip()
    project_id = (request.query_params.get("project_id") or "").strip()
    if not job_id:
        return _blocked("job_id_missing", "缺 job_id")
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    record = generation_jobs.get_job(_root(), project_id, job_id)
    if record is None:
        return _blocked("job_not_found", "作业不存在：%s" % job_id, 404)
    return Response(generation_jobs.public_view(record))


@api_view(["POST"])
def cancel_generation_job(request):
    """POST /api/film-bridge/workbench/generate-jobs/cancel —— **真取消**一个作业。

    * 出网**前**取消 ⇒ 一次都不出网（零成本）；
    * 出网**途中**取消 ⇒ 关闭流式连接（provider 侧停止计费）；
    * 出网**后**取消 ⇒ 结果丢弃，**不落库、不锁稿**。
    """
    body = request.data if isinstance(request.data, dict) else {}
    job_id = str(body.get("job_id") or "").strip()
    project_id = str(body.get("project_id") or "").strip()
    if not job_id:
        return _blocked("job_id_missing", "缺 job_id")
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    try:
        record = generation_jobs.cancel_job(_root(), project_id, job_id)
    except generation_jobs.JobError as exc:
        return _blocked(exc.reason_code, exc.reason_text, 404)
    return Response(generation_jobs.public_view(record))


@api_view(["POST"])
def generate_stage(request):
    """POST /api/film-bridge/workbench/generate —— **AI 出稿**（真实出网）。

    入参：`{"project_id": "...", "stage": "S05", "brief": "一句话（可选，S01 起可续写）"}`
    出参：`{"stage", "status", "artifact_id", "content_hash", "lock_id",
           "payload_hash", "manifest_hash", "llm_calls", "elapsed_ms", "excluded"}`

    ⚠️ **真实出网、消耗真实额度**：本端点调用 `generation.generate_stage`，
    走 `storyboard_llm._post_chat`（F4-8 已确认出口）。**不 mock**。
    """
    body = request.data if isinstance(request.data, dict) else {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id（原创工作台按项目投影，不提供全量兜底）")
    stage_id = str(body.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    try:
        stages.load_stage(stage_id)
    except Exception:
        return _blocked("stage_unknown", "未知阶段：%s" % stage_id)

    brief = str(body.get("brief") or "").strip()
    if not brief:
        # 续写场景：用该阶段**已锁上游**的产物作为上下文，brief 可省
        brief = _brief_from_upstream(project_id, stage_id)
        if not brief:
            return _blocked("brief_missing", "缺 brief（首阶段必填；续写阶段可用已锁上游代替）")
    else:
        workbench_api.save_project_brief(project_id, brief)

    # 本阶段修改指令（Phase 1 · 1.3）：**可选**、与 `brief` 严格分开。
    # 上限 2000 字 —— 超过即拒绝，**不**截断（截断后当完整指令用会静默丢语义）。
    instruction = str(body.get("instruction") or "").strip()
    if len(instruction) > generation.MAX_INSTRUCTION_CHARS:
        return _blocked(
            "instruction_too_long",
            "本阶段修改指令 %d 字，超过上限 %d 字" % (
                len(instruction), generation.MAX_INSTRUCTION_CHARS))

    # 作品路线（B3/B4 闭合）：**显式传 > 项目已存 > 受控词表默认**。
    # 画幅与目标时长同源：路线自带（`config/film/routes.json`），
    # 除非显式传入 —— S01/S04 的时长规则按**路线目标**判定，不做默认值兜底。
    route_id = str(body.get("route_id") or "").strip()
    if not route_id:
        route_id = workbench_api.current_route(project_id)
    try:
        route = routes_mod.load_route(route_id)
    except routes_mod.RouteError as exc:
        return _blocked("route_unknown", str(exc))
    target_duration_sec = int(body.get("target_duration_sec") or route.target_duration_sec)
    aspect_ratio = str(body.get("aspect_ratio") or route.aspect_ratio)

    try:
        outcome = generation.generate_stage_for_api(
            project_id=project_id, stage_id=stage_id, brief=brief,
            route_id=route_id, target_duration_sec=target_duration_sec,
            aspect_ratio=aspect_ratio,
            operator=str(body.get("operator") or "本人"),
            instruction=instruction,
        )
    except generation.GenerationError as exc:
        return _blocked(exc.code, exc.detail or str(exc), 400)
    except Exception as exc:  # noqa: BLE001 —— 未预期错误也要 fail-closed
        return _blocked("generation_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    return Response(outcome.as_dict())


@api_view(["POST"])
def adopt_stage(request):
    """POST /api/film-bridge/workbench/adopt —— **人工采用 / 锁稿**。

    入参：`{"project_id": "...", "stage": "S05", "artifact_id": 190,
             "operator": "本人", "approved_by": "本人"}`

    * 走 P2-06 的 `lock_draft`（唯一当前锁 + CAS + 依赖清单哈希必填）；
    * `approved_by` 缺省取 `operator`（两者都是「谁点的采用」）；
    * **S07 资产 manifest 采用**时会把 `approval` 标成 `human_confirmed`
      并写 `approved_by`（D10：不得伪装系统候选为用户已批准）。
    """
    body = request.data if isinstance(request.data, dict) else {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    stage_id = str(body.get("stage") or "").strip().upper()
    if not stage_id:
        return _blocked("stage_missing", "缺 stage")
    artifact_id = body.get("artifact_id")
    if artifact_id in (None, ""):
        return _blocked("artifact_id_missing", "缺 artifact_id（不得默认采用「当前产物」——须明确是哪一版）")
    try:
        artifact_id = int(artifact_id)
    except (TypeError, ValueError):
        return _blocked("artifact_id_invalid", "artifact_id 必须是整数：%r" % artifact_id)

    operator = str(body.get("operator") or "本人")
    approved_by = str(body.get("approved_by") or operator)

    from core.models import Artifact

    artifact = Artifact.objects.filter(pk=artifact_id).first()
    if artifact is None:
        return _blocked("artifact_not_found", "产物不存在：%d" % artifact_id, 404)
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    if str(meta.get("project_id") or "") != project_id:
        return _blocked("artifact_project_mismatch",
                        "产物不属于该项目（project_id=%r）" % meta.get("project_id"), 409)

    stage_def = stages.load_stage(stage_id)

    # D10：S07 采用资产 manifest ⇒ 候选转人工确认
    manifest_hash = str(meta.get("manifest_hash") or "")
    payload = meta.get("payload") if isinstance(meta.get("payload"), dict) else {}
    if stage_id == "S07":
        payload = _confirm_asset_manifest(payload, approved_by)
        artifact.meta = {**meta, "payload": payload}
        artifact.meta = {**artifact.meta, "adopted_by": approved_by,
                         "adopted_at": _now_iso()}
        artifact.save(update_fields=["meta"])

    try:
        current = lock_service.find_current_lock(project_id, stage_id)
        result = lock_service.lock_draft(lock_service.LockRequest(
            run=artifact.run,
            artifact=artifact,
            project_id=project_id,
            stage=stage_id,
            expected_hash=artifact.checksum,
            expected_revision=artifact.revision,
            dependency_manifest_hash=manifest_hash,
            expected_lock_revision=(current.revision if current else 0),
            operator=operator,
            reason="P3-09 页面采用",
        ))
    except lock_service.LockConflict as exc:
        # ⚠️ `LockConflict` 的字段是 `reason_code`（没有 `.code`）——
        # 写 `.code` 会让**任何**采用冲突都变成 500 AttributeError，而不是 409。
        return _blocked(exc.reason_code, exc.detail or str(exc), 409)
    except Exception as exc:  # noqa: BLE001
        return _blocked("adopt_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    # E4：采用 ⇒ **作废同阶段的跳过记录**（否则「跳过」与「采用」并存，状态语义重叠）。
    # 只在**锁成功之后**才作废 —— 采用失败时不能把用户的跳过决定一起弄没。
    # 作废只标记不删（人工闸门留痕，只增不改 N5）。
    skip_invalidated = revisions.invalidate_skipped_records(
        project_id, [stage_id], reason="该阶段已由人工采用锁稿（原跳过决定作废）")

    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "artifact_id": artifact.id,
        "lock_id": result.lock.id,
        "lock_revision": result.lock.revision,
        "created": result.created,
        "superseded_lock_id": (result.superseded.id if result.superseded else 0),
        "counts_as_lock": stage_def.counts_as_lock,
        "approved_by": approved_by,
        "skip_invalidated": bool(skip_invalidated),
    })


def _brief_from_upstream(project_id: str, stage_id: str) -> str:
    """从该阶段的**当前稿/最新草稿及上游**里取一句话上下文。

    **沿上游链回溯**（S09 → S08 → … → S01），取第一个带「主角/冲突/钩子」的产物 ——
    只看直接上游会取不到（S08 的产物里没有 protagonist）。

    ⚠️ **未采用草稿也算**：S01 只有草稿、尚未锁稿时，用户点「修改本阶段」，
    平台仍要能把这份草稿作为修改依据，不能报 `brief_missing`。

    == 优先级（2026-12-16 修正）==
    ① **S01**：优先用**项目存的一句话创意**（`meta["brief"]`）—— 那是作者真正的原始意图，
    比从产物里截一段更准确；
    ② 才退到从产物里取摘要。
    ⚠️ 修正原因：改稿时若把当前稿的 `protagonist` 当成「一句话创意」，
    等于告诉模型「创意就是当前稿的主角描述」⇒ 改稿时只会照抄当前稿。
    ⚠️ **只对 S01 生效**：S02+ 的事实来源是**上游锁稿正文**（已单独进提示词），
    那里的 brief 语义是「上游摘要」，保持既有回溯行为不变（不扩大影响面）。
    """
    from core.models import Artifact

    if stage_id.strip().upper() == "S01":
        saved = workbench_api.project_brief(project_id)
        if saved:
            return saved

    seen: set[str] = set()
    queue = [stage_id]
    while queue:
        sid = queue.pop(0)
        if sid in seen:
            continue
        seen.add(sid)
        try:
            stage = stages.load_stage(sid)
        except Exception:
            continue
        artifact = revisions.latest_stage_artifact(project_id, sid)
        if artifact is not None:
            meta = artifact.meta if isinstance(artifact.meta, dict) else {}
            payload = meta.get("payload") if isinstance(meta.get("payload"), dict) else {}
            for key in ("protagonist", "core_conflict", "hook", "ending"):
                val = payload.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
        queue.extend(stage.upstream_stages)
    return ""


def _confirm_asset_manifest(payload: dict, approved_by: str) -> dict:
    """S07 采用 ⇒ 候选资产转 `human_confirmed`（D10）。

    * `origin=SYSTEM_AUTO` 的条目：标 `human_confirmed` 并写 `approved_by`
      （**必须**有人工批准者，否则语义层会拦下）；
    * manifest 置 `locked=True`（锁定整份 manifest）。
    """
    out = dict(payload or {})
    manifest = out.get("asset_manifest")
    if not isinstance(manifest, dict):
        return out
    manifest = dict(manifest)
    entries = manifest.get("entries")
    if isinstance(entries, list):
        fixed = []
        for e in entries:
            if not isinstance(e, dict):
                fixed.append(e)
                continue
            e = dict(e)
            e["approval"] = "human_confirmed"
            e["approved_by"] = approved_by
            fixed.append(e)
        # **锁稿时按规范顺序重排**（角色卡 → 场景 → 道具 → 分镜图）——
        # 这份清单就是后面喂给视频模型的参考图顺序；身份参考不排第一，
        # 09 提示词里的 `<Picture 1>` 就会指向场景图 ⇒ 身份与画面错位。
        manifest["entries"] = _sorted_manifest_entries(fixed)
    manifest["locked"] = True
    out["asset_manifest"] = manifest
    return out


def _now_iso() -> str:
    from datetime import datetime, timezone as _tz
    return datetime.now(_tz.utc).isoformat()


#: 清单里的资产类别 → 规范喂图顺序（角色卡在前 = 身份参考 = `<Picture 1>`）。
_MANIFEST_CATEGORY_ORDER = ("character", "scene", "prop", "storyboard", "shotFrame")


def _sorted_manifest_entries(entries: list) -> list:
    """按规范顺序排清单条目（角色卡 → 场景 → 道具 → 分镜图；同类保持原先后）。"""
    def rank(entry):
        if not isinstance(entry, dict):
            return len(_MANIFEST_CATEGORY_ORDER)
        category = str(entry.get("category") or "")
        try:
            return _MANIFEST_CATEGORY_ORDER.index(category)
        except ValueError:
            return len(_MANIFEST_CATEGORY_ORDER)

    return sorted(entries, key=rank)
