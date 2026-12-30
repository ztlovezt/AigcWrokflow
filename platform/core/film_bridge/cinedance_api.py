"""**S09 第 3 轮**：按模型规则编译正式视频提示词（洋子口径的独立动作）。

== 端点 ==
``POST /api/film-bridge/workbench/compile-s09-prompts``

入参：``{"project_id", "model_id", "artifact_id"?}``
出参：``{"compiled": true, "artifact_id", "revision", "model_id",
"prompt_format", "unit_count", "shot_count"}``

== 门禁（洋子的四个内部门禁在这里落地）==
* **镜头清单必须存在**（第 1 轮产物）—— 没有就拒绝，不「用上游凑」；
* **生成单元必须已确认**（第 2 轮产物）—— 未确认的单元不允许编译；
* **目标模型必须选定**（洋子：不能等单元锁定后才问模型）；
* 编译后做**交付前检查**（覆盖单元、禁指代词、非空）。

⚠️ **真实出网、消耗真实额度**：与出稿同一条出站通道（`storyboard_llm._post_chat`）。
"""
from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import cinedance as cd
from . import cinedance_compile as compile_mod
from . import revisions
from . import stages


def _blocked(reason_code: str, reason_text: str, status: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=status,
    )


@api_view(["POST"])
def compile_s09_prompts(request):
    """POST /api/film-bridge/workbench/compile-s09-prompts —— 编译 S09 正式提示词。"""
    body = request.data if isinstance(request.data, dict) else {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    model_id = str(body.get("model_id") or "").strip().lower()
    if model_id not in cd.VIDEO_MODEL_RULES:
        return _blocked(
            "model_unknown",
            "目标模型必须是 %s 之一（洋子口径：存稳定模型 ID）"
            % " / ".join(cd.VIDEO_MODEL_ORDER),
        )

    artifact = revisions.latest_stage_artifact(project_id, "S09")
    if artifact is None:
        return _blocked(
            "s09_missing",
            "S09 还没有产物：先完成第 1 轮「镜头规划」与第 2 轮「生成单元」。",
        )
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    payload = meta.get("payload") if isinstance(meta.get("payload"), dict) else {}

    shots = payload.get("shots")
    if not isinstance(shots, list) or not shots:
        return _blocked("shot_plan_missing", "S09 产物里没有镜头清单：先完成第 1 轮「镜头规划」。")

    units = payload.get("generation_units")
    if not isinstance(units, list) or not units:
        return _blocked(
            "generation_units_missing",
            "S09 产物里没有生成单元：先完成第 2 轮「生成单元」。",
        )
    unconfirmed = [
        str(u.get("unit_id") or "")
        for u in units if isinstance(u, dict) and not u.get("confirmed")
    ]
    if unconfirmed:
        return _blocked(
            "generation_units_unconfirmed",
            "生成单元尚未人工确认：%s" % "、".join(unconfirmed[:8]),
        )

    cover = cd.check_units_coverage(shots, units)
    if cover["problems"]:
        return _blocked("generation_units_invalid", "；".join(cover["problems"]))

    rules = cd.video_model_rules(model_id)

    # —— **关联 07 图像资产**（洋子口径：正式提示词必须与图像资产挂钩）——
    asset_map = _build_asset_map(project_id, shots, units)
    # 素材方式与逐镜分镜图：**用事实重建**，不沿用旧稿里可能写错的「text_generation / 无图片」。
    from . import cinedance_assets as ca
    adopted = ca.adopted_assets_with_manifest(project_id)
    ref_map = ca.build_reference_map_from_assets(adopted)
    # 逐镜参考图（含**分镜图**）—— 写回稿子，让镜头清单能说清「本镜用哪张分镜图」。
    shot_assets = _build_shot_assets(project_id, shots)
    system, user = compile_mod.build_compile_prompt(
        model_id=model_id,
        shots=shots,
        units=units,
        reference_map=ref_map,
        asset_map=asset_map,
        aspect_ratio=str(body.get("aspect_ratio") or "9:16"),
        resolution=str(body.get("resolution") or "1080x1920"),
    )

    # —— 出网（与出稿同一条通道）——
    from core import storyboard_llm
    from . import routes as routes_mod  # noqa: F401 —— 触发路由注册（保持与出稿一致）
    from . import workbench_api

    route_id = workbench_api.current_route(project_id)
    try:
        route = routes_mod.load_route(route_id)
    except Exception as exc:  # noqa: BLE001
        return _blocked("route_unknown", str(exc))
    cfg = storyboard_llm.vlm_config(Path(settings.WORKSPACE_ROOT))
    if cfg is None:
        return _blocked(
            "vlm_not_configured",
            "缺少 REA_VLM_* 配置 ⇒ 显式失败，不静默降级。",
        )
    cfg = dict(cfg)
    # 编译稿比出稿小（只编译提示词），但仍要给足 token（多个单元的完整格式提示词）。
    cfg["max_tokens"] = 32768
    # **自检闭环**：模型第一次未必能一次压住字数 / 不写元话语 ⇒ 把自检失败原因
    # **回喂给模型自动重写**（最多 3 次），而不是直接把 422 甩给用户手工重跑。
    unit_shots = {
        str(u.get("unit_id") or ""): [str(s) for s in (u.get("shot_ids") or [])]
        for u in units if isinstance(u, dict)
    }
    prompts: list = []
    failures: list[str] = []
    text = ""
    current_user = user
    for attempt in range(1, 4):
        try:
            text = storyboard_llm._post_chat(system, current_user, cfg)
        except Exception as exc:  # noqa: BLE001
            return _blocked("llm_call_failed", "编译出网失败（%s）：%s" % (type(exc).__name__, exc), 502)
        parsed = compile_mod.parse_compiled_prompts(text, model_id)
        if parsed:
            for prompt in parsed:
                if not prompt.get("shot_ids"):
                    prompt["shot_ids"] = unit_shots.get(str(prompt.get("unit_id") or ""), [])
            failures = compile_mod.check_compiled_prompts(parsed, units, asset_map)
            if not failures:
                prompts = parsed
                break
        else:
            failures = ["编译稿无法解析：必须只输出一个 yoko-shots JSON 数组，不要任何解释或围栏。"]
        if attempt < 3:
            current_user = (
                user
                + "\n\n## 上一稿未通过平台自检（必须逐条修正后重新输出完整 JSON 数组，只改写法不改镜头事实）\n"
                + "\n".join("- %s" % item for item in failures[:20])
            )
    if not prompts:
        _dump_raw(text)
        code = "compile_parse_failed" if not failures or "无法解析" in failures[0] else "compile_check_failed"
        status = 502 if code == "compile_parse_failed" else 422
        return _blocked(code, "；".join(failures[:12]), status)

    # —— 写回（另存 09 完整新稿 + 逐镜落地；**不自动采用、不提交视频生成**）——
    merged = compile_mod.apply_compiled_prompts(payload, prompts, model_id, asset_map, shot_assets)
    # 把真实素材事实（含逐镜分镜图）写进稿子与**主正文第六节**。
    merged = ca.apply_reference_facts(merged, adopted)
    merged["target_model_id"] = model_id
    merged["target_model_label"] = rules["prompt_format"]
    content_hash = _content_hash(merged)
    try:
        result = revisions.revise_stage_artifact(
            project_id, "S09", artifact,
            expected_revision=int(artifact.revision),
            content_hash=content_hash,
            meta=_rehashed_meta(project_id, meta, merged, run_id=getattr(artifact.run, "id", None)),
            operator="本人",
            reason="按 %s 规则编译正式视频提示词" % rules["prompt_format"],
        )
    except Exception as exc:  # noqa: BLE001
        return _blocked("revise_failed", "编译稿写回失败：%s" % exc, 500)

    version = (merged.get("prompt_versions") or [{}])[-1]
    return Response({
        "compiled": True,
        "artifact_id": artifact.pk,
        "revision": result.new_revision,
        "model_id": model_id,
        "prompt_format": rules["prompt_format"],
        "prompt_status": "compiled",
        "version_id": version.get("version_id"),
        "unit_count": len(prompts),
        "shot_count": len(shots),
        "reference_unit_count": version.get("reference_unit_count"),
        "text_unit_count": version.get("text_unit_count"),
        "asset_count": len({
            aid for a in asset_map for aid in (a.get("asset_ids") or [])}),
        "guidance": compile_mod.compile_guidance(model_id),
        "yoko_shots": version.get("yoko_shots") or [],
        "document": version.get("document") or "",
        "adopted": False,
        "video_generation_submitted": False,
    })


def _build_asset_map(
    project_id: str,
    shots: list,
    units: list,
) -> list[dict]:
    """读 07 已采用图像资产，按单元关联（洋子口径：正式提示词必须与图像资产挂钩）。"""
    from . import cinedance_assets as assets_mod

    merged = assets_mod.adopted_assets_with_manifest(project_id)
    return assets_mod.map_unit_assets(units, shots, merged)


def _build_shot_assets(project_id: str, shots: list) -> list[dict]:
    """逐镜的参考图与**分镜图**（洋子口径：镜头清单写「使用的 07 Lira 资产与版本」）。"""
    from . import cinedance_assets as assets_mod

    merged = assets_mod.adopted_assets_with_manifest(project_id)
    return assets_mod.map_shot_assets(shots, merged)


def _content_hash(payload: dict) -> str:
    import hashlib
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _merged_meta(meta: dict | None, **updates) -> dict:
    """写回前的 meta：**合并**而不是整体替换。

    == 为什么必须合并 ==
    `update_artifact_cas`（P2-06）的 `meta` 参数是**整体替换**
    （`artifact.meta = meta`）⇒ 若只传 `{"project_id","stage","payload"}`，
    就会把 `manifest_hash` / `payload_hash` / `llm_source` / `methodology` /
    `model` / `excluded` **全部冲掉**。
    而 `manifest_hash` 正是**锁稿依赖清单哈希**的来源
    （`adopt_stage` 取 `meta["manifest_hash"]` 传给 `lock_draft`）⇒
    冲掉它 ⇒ 采用时必报 `lock_dependency_manifest_missing`（**依赖清单缺失不得锁稿**）。

    ⇒ 任何写回都必须**保留原 meta 的其余键**。
    """
    merged = dict(meta or {})
    merged.update(updates)
    return merged


def _rehashed_meta(project_id: str, meta: dict | None, payload: dict,
                    run_id: int | None = None) -> dict:
    """写回前**重算** `payload_hash` 与 `manifest_hash`（依赖清单哈希）。

    == 为什么必须重算 ==
    `manifest_hash` = `build_stage_manifest(...)` 的第二个返回值，它把
    `payload_hash` 当作 `shot_set_hash` 写进依赖清单 ⇒ **payload 一变，
    依赖清单哈希就必须跟着变**。沿用旧值 ⇒ 锁稿记录的依赖清单与实际产物不符。

    重算口径与出稿**完全一致**（同一函数、同一数据源）：
    `collect_locked_context` 从**当前有效锁稿链**重算 included/excluded，
    `build_stage_manifest` 重建清单并取哈希。
    """
    from . import constraints as constraints_mod
    from . import generation as generation_mod

    merged = _merged_meta(meta)
    payload_hash = constraints_mod.compute_payload_hash(payload)
    merged["payload_hash"] = payload_hash
    try:
        stage = stages.load_stage("S09")
        included, excluded = generation_mod.collect_locked_context(
            project_id,
            upstream=list(stage.upstream_stages),
            run_id=run_id,
            stage_id="S09",
        )
        locked_ids = {int((e.get("source_ref") or {}).get("artifact_id") or 0)
                      for e in included}
        excluded = generation_mod.merge_excluded(
            excluded, generation_mod.collect_foreign_exclusions(
                project_id, run_id=run_id,
                exclude_ids={i for i in locked_ids if i}))
        _, manifest_hash = generation_mod.build_stage_manifest(
            project_id=project_id, stage_id="S09", payload_hash=payload_hash,
            included=included, excluded=excluded, provider_request=payload)
        merged["manifest_hash"] = manifest_hash
    except Exception:  # noqa: BLE001 —— 重算失败**不阻断**写回（锁稿时会再校验）
        merged.setdefault("manifest_hash", str((meta or {}).get("manifest_hash") or ""))
    merged["payload"] = payload
    return merged


@api_view(["POST"])
def confirm_s09_units(request):
    """POST /api/film-bridge/workbench/confirm-s09-units —— **人工确认生成单元**。

    == 为什么需要这个入口 ==
    洋子的门禁：生成单元是**候选**，**确认之后**才允许编译正式提示词。
    「确认」是**人的动作**，不是模型能替代的 ⇒ 必须有一个显式写入口，
    否则编译端点永远过不了门禁。

    入参：``{"project_id", "unit_ids": [...]（缺省 = 全部）, "confirmed": true|false}``
    """
    body = request.data if isinstance(request.data, dict) else {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    confirmed = bool(body.get("confirmed", True))
    wanted = body.get("unit_ids")
    wanted_set = {str(u) for u in wanted} if isinstance(wanted, list) and wanted else None

    artifact = revisions.latest_stage_artifact(project_id, "S09")
    if artifact is None:
        return _blocked("s09_missing", "S09 还没有产物。")
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    payload = meta.get("payload") if isinstance(meta.get("payload"), dict) else {}
    units = payload.get("generation_units")
    if not isinstance(units, list) or not units:
        return _blocked("generation_units_missing", "S09 产物里没有生成单元。")
    model_id = str(payload.get("target_model_id") or "").strip().lower()
    if model_id not in cd.VIDEO_MODEL_RULES:
        model_id = "seedance-2.5"

    touched: list[str] = []
    # 派生字段（生成单元 / 对白容量）在写回前**重新算一遍** ——
    # 派生值不该在库里留陈旧副本（口径改了、占位文本识别改了都要跟着变）。
    fresh_units = cd.group_generation_units(payload.get("shots") or [], model_id)
    confirmed_by_id = {
        str(u.get("unit_id") or ""): bool(u.get("confirmed"))
        for u in (payload.get("generation_units") or []) if isinstance(u, dict)
    }
    for unit in fresh_units:
        uid = str(unit.get("unit_id") or "")
        if wanted_set is None or uid in wanted_set:
            unit["confirmed"] = confirmed
            if confirmed:
                touched.append(uid)
        else:
            # 未被本次点名的单元**保留原确认状态**，但其余字段用新算法。
            unit["confirmed"] = confirmed_by_id.get(uid, False)
        unit["prompt_status"] = "planning"
    payload["generation_units"] = fresh_units
    payload["dialogue_warnings"] = [
        {"unit_id": u.get("unit_id"), "note": u.get("dialogue_note"),
         "chars": u.get("dialogue_chars"), "available_sec": u.get("dialogue_available_sec")}
        for u in fresh_units if not u.get("dialogue_ok", True)
    ]
    if wanted_set is not None and not touched:
        return _blocked("unit_ids_unknown", "没有匹配的生成单元：%s" % "、".join(sorted(wanted_set or []))[:200])

    payload["units_confirmed_at"] = _now_iso()
    content_hash = _content_hash(payload)
    try:
        result = revisions.revise_stage_artifact(
            project_id, "S09", artifact,
            expected_revision=int(artifact.revision),
            content_hash=content_hash,
            meta=_rehashed_meta(project_id, meta, payload, run_id=getattr(artifact.run, "id", None)),
            operator="本人",
            reason="确认/取消确认生成单元（%s）" % ("确认" if confirmed else "取消确认"),
        )
    except Exception as exc:  # noqa: BLE001
        return _blocked("revise_failed", "写回失败：%s" % exc, 500)

    return Response({
        "confirmed": confirmed,
        "unit_ids": touched,
        "artifact_id": artifact.pk,
        "revision": result.new_revision,
    })


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _dump_raw(text: str) -> None:
    """把编译原始响应落盘（解析失败时便于定位 —— 与出稿的 `_dump_raw` 同思路）。"""
    try:
        out_dir = Path(settings.WORKSPACE_ROOT) / "output" / "tmp"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "p3_06_raw_S09_compile.txt").write_text(text, encoding="utf-8")
    except OSError:
        pass
