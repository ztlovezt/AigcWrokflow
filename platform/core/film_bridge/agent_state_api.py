"""P2-08：Agent 会话状态的 **bridge 出口**（读 + 写）。

端点：
* `GET  /api/film-bridge/workbench/agent-state?project_id=` —— 读 routing + checkpoint；
* `POST /api/film-bridge/workbench/agent-state` —— 写 checkpoint（**只白名单内的两个 key**）。

**错误形态**：沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`，
缺 `project_id` 时 400（fail-closed，不兜底返回全量）。

**只增不改**：不碰既有端点、既有 meta key 与任何创作事实（Artifact / CreativeLock /
revision / stale 都不动）。
"""
from __future__ import annotations

import json

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import agent_state as agent_state_mod
from . import knowledge as knowledge_mod


def _blocked(reason_code: str, reason_text: str, http_status: int = status.HTTP_400_BAD_REQUEST):
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=http_status,
    )


def _json_only(request):
    """只收 JSON；表单/其它 content-type 一律拒绝（避免静默丢字段）。"""
    content_type = (request.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type != "application/json":
        return _blocked("json_required", "只接受 application/json")
    return None


def _body(request) -> dict:
    raw = request.body or b"{}"
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


@api_view(["GET"])
def agent_state(request):
    """读 Agent 会话状态（**只读**，不写任何模型）。"""
    project_id = (request.query_params.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id（按项目投影，不提供全量兜底）")
    return Response(agent_state_mod.agent_state(project_id))


@api_view(["POST"])
def save_agent_state(request):
    """写 Agent 会话状态（**只白名单内的 key**，不碰创作事实）。"""
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    payload = {key: value for key, value in data.items() if key != "project_id"}
    try:
        updated = agent_state_mod.save_agent_state(project_id, payload)
    except agent_state_mod.AgentStateError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({"saved": True, "updated": updated})


@api_view(["GET"])
def knowledge_search(request):
    """检索本地知识库（P5-03 / C6）—— **只返回候选，不写任何状态**。

    查询参数：`project_id`（必填）、`query`、`stage`、`mode`、`limit`。
    三态：A 关闭（不检索）、B 智能匹配、C 只查方法书。
    """
    project_id = (request.query_params.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    state = agent_state_mod.agent_state(project_id)
    saved = state.get("agent_knowledge") or {}
    mode = (request.query_params.get("mode") or saved.get("mode") or "A").strip().upper()
    query = (request.query_params.get("query") or "").strip()
    stage = (request.query_params.get("stage") or "").strip().upper() or None
    try:
        limit = int(request.query_params.get("limit") or 0)
    except (TypeError, ValueError):
        limit = 0
    if mode == "A":
        return Response({"mode": mode, "candidates": [], "note": "知识库处于关闭状态（A），未做任何检索。"})
    try:
        candidates = knowledge_mod.search(mode, query, stage, limit or None)
    except knowledge_mod.KnowledgeError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response({
        "mode": mode,
        "candidates": candidates,
        "picked": list(saved.get("picks") or []),
        "hint": "候选不会自动进入出稿依据；需作者勾选后由平台按 id 解析进 prompt。",
    })
