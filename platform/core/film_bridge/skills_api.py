"""P5-01 / T-11 · 逐阶段技能勾选的 HTTP 出口（返回形态与 `palettes_api` 一致）。

* `GET  /api/film-bridge/skills/catalog` —— 71 项目录（按常用阶段分组）。
* `GET  /api/film-bridge/skills/selection?project_id=` —— 当前勾选 + 注入载荷 hash。
* `POST /api/film-bridge/skills/selection` —— 保存勾选（fail-closed 校验编号形态与存在性）。
* `POST /api/film-bridge/skills/inject-preview` —— 预演本阶段注入文本与 hash
  （与出稿 `build_stage_prompt` 同一 `skill_block` 装配函数）。
"""
from __future__ import annotations

import hashlib
import json

from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import agent_state, skill_catalog
from .agent_state import AgentStateError
from .skill_catalog import SkillCatalogError


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


def _json_body(request) -> dict:
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return {}


@api_view(["GET"])
def skills_catalog(request):
    """71 项目录（含编号→常用阶段映射与每阶段上限）。"""
    try:
        items = skill_catalog.load_catalog()
    except SkillCatalogError as exc:
        return _blocked(exc.reason_code, exc.reason_text, 500)
    return Response({
        "catalog_version": skill_catalog.CATALOG_VERSION,
        "count": len(items),
        "items": items,
        "prefix_stage": skill_catalog.PREFIX_STAGE,
        "max_picks_per_stage": skill_catalog.MAX_PICKS_PER_STAGE,
    })


@api_view(["GET", "POST"])
def skills_selection(request):
    """GET 读当前勾选（含注入载荷 hash）；POST 保存勾选（白名单通道）。"""
    if request.method == "GET":
        project_id = request.GET.get("project_id", "")
        state = agent_state.agent_state(project_id)
        selection = state.get("agent_skill_selection") or {}
        payload = skill_catalog.selection_payload(selection) if any(selection.values()) else {
            "catalog_version": skill_catalog.CATALOG_VERSION, "stages": {}, "payload_hash": ""}
        return Response({"project_id": project_id, "selection": selection, "payload": payload})

    body = _json_body(request)
    project_id = str(body.get("project_id") or "")
    try:
        cleaned = skill_catalog.validate_selection_shape(body.get("selection"))
        updated = agent_state.save_agent_state(
            project_id, {skill_catalog.SELECTION_KEY: cleaned})
    except SkillCatalogError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    except AgentStateError as exc:
        return _blocked(exc.reason_code, exc.reason_text,
                        404 if exc.reason_code == "project_not_registered" else 400)
    selection = updated.get(skill_catalog.SELECTION_KEY, {})
    payload = skill_catalog.selection_payload(selection) if any(selection.values()) else {
        "catalog_version": skill_catalog.CATALOG_VERSION, "stages": {}, "payload_hash": ""}
    return Response({"project_id": project_id, "selection": selection, "payload": payload})


@api_view(["POST"])
def skills_inject_preview(request):
    """预演某阶段的注入文本与 hash（与出稿同一装配函数，真实可核对）。"""
    body = _json_body(request)
    stage_id = str(body.get("stage") or "").strip().upper()
    project_id = str(body.get("project_id") or "")
    state = agent_state.agent_state(project_id)
    selection = state.get("agent_skill_selection") or {}
    try:
        block = skill_catalog.skill_block(selection, stage_id)
    except SkillCatalogError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "picks": selection.get(stage_id) or [],
        "block_chars": len(block),
        "block_sha256": hashlib.sha256(block.encode("utf-8")).hexdigest() if block else "",
        "block": block,
        "note": "空块 = 本阶段未勾选 ⇒ 出稿提示词逐字不变（零上下文保证）",
    })
