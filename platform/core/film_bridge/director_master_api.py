"""总导演模式的 bridge 出口（P8-01c）。

端点（全部**仅限本机回环请求**，非本机 403）：

* ``GET  /api/film-bridge/master/state?project_id=`` —— 读模式、视图可用性与沙箱草稿；
* ``POST /api/film-bridge/master/mode`` —— 切换模式（``classic`` ⇄ ``director_master``），返回 ``handoffNote``；
* ``POST /api/film-bridge/master/turn`` —— 交回总导演编排结果（``reply`` / ``directorActions`` /
  ``pendingPaidActions``）或模型原始输出 ``output``：平台做 JSON 兜底解析、白名单校验、
  付费动作**结构级移入** ``pendingPaidActions``、未落地视图降级、部分成功（``rejectedActions``）；
* ``POST /api/film-bridge/master/command`` —— 确定性中文指令解析（**不调用 LLM**）；
* ``POST /api/film-bridge/master/tool`` —— 4 大内部写工具入口。

**错误形态**：沿用平台惯例 ``{"blocked": true, "reason_code", "reason_text"}``。
"""
from __future__ import annotations

import json

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import director_actions as actions_mod
from . import director_master as master_mod


def _is_loopback(request) -> bool:
    return str(request.META.get("REMOTE_ADDR") or "").strip() in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _guard_host(request):
    if not _is_loopback(request):
        return _blocked("host_workstation_only", "总导演总控模式仅限主机工作台使用", status.HTTP_403_FORBIDDEN)
    return None


def _blocked(reason_code: str, reason_text: str, http_status: int = status.HTTP_400_BAD_REQUEST):
    return Response({"blocked": True, "reason_code": reason_code, "reason_text": reason_text}, status=http_status)


def _json_only(request):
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


def _project_ratio(project_id: str) -> str | None:
    try:
        from . import workbench_api, routes as routes_mod

        route = routes_mod.load_route(workbench_api.current_route(project_id))
        return route.aspect_ratio
    except Exception:
        return None


@api_view(["GET"])
def master_state(request):
    host_guard = _guard_host(request)
    if host_guard is not None:
        return host_guard
    project_id = (request.query_params.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    return Response(master_mod.mode_state(project_id))


@api_view(["POST"])
def master_mode(request):
    host_guard = _guard_host(request)
    if host_guard is not None:
        return host_guard
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    target = str(data.get("mode") or "").strip()
    try:
        result = master_mod.switch_mode(project_id, target)
    except master_mod.DirectorMasterError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    return Response(result)


@api_view(["POST"])
def master_turn(request):
    host_guard = _guard_host(request)
    if host_guard is not None:
        return host_guard
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    reply = data.get("reply")
    raw_actions = data.get("directorActions")
    raw_pending = data.get("pendingPaidActions")

    # 模型原始文本输出 ⇒ 先用 `ajs` 等价兜底解析 JSON；解析不到再走确定性中文指令解析器（不调 LLM）。
    if isinstance(data.get("output"), str):
        extracted = actions_mod.extract_json_block(data["output"])
        if extracted is not None:
            reply = extracted.get("reply") if isinstance(extracted.get("reply"), str) else reply
            raw_actions = extracted.get("directorActions", raw_actions)
            raw_pending = extracted.get("pendingPaidActions", raw_pending)
        else:
            command = master_mod.parse_command(data["output"])
            if command.action == "none":
                return _blocked("director_output_unparsed", "模型输出未包含有效 JSON 指令，确定性解析也未命中")
            if command.action == "switch_mode" and command.mode:
                try:
                    switch_result = master_mod.switch_mode(project_id, command.mode)
                except master_mod.DirectorMasterError as exc:
                    return _blocked(exc.reason_code, exc.reason_text)
                return Response({"mode": switch_result["mode"], "reply": command.reply, "handoffNote": switch_result["handoffNote"], "directorActions": [], "pendingPaidActions": [], "rejectedActions": []})
            return Response({
                "project_id": project_id,
                "mode": master_mod.read_mode(project_id),
                "reply": command.reply,
                "directorActions": list(command.director_actions),
                "pendingPaidActions": list(command.pending_paid_actions),
                "rejectedActions": [],
                "usedDeterministicParser": True,
            })

    if reply is not None and not isinstance(reply, str):
        return _blocked("invalid_reply", "reply 必须是字符串")
    ratio = _project_ratio(project_id)
    try:
        normalized = actions_mod.normalize_director_actions(raw_actions, ratio)
        pending_explicit = actions_mod.strip_paid_actions(raw_pending)
    except actions_mod.DirectorActionError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    # 从 `directorActions` 剥离出的付费项排在前面，`pendingPaidActions` 统一带未确认标记。
    pending_all = [
        {**item, "selected": False, "requiresConfirmation": True}
        for item in [*normalized["movedPaidActions"], *pending_explicit]
    ]
    return Response({
        "project_id": project_id,
        "mode": master_mod.read_mode(project_id),
        "reply": reply or "",
        "directorActions": normalized["directorActions"],
        "pendingPaidActions": pending_all,
        "rejectedActions": normalized["rejectedActions"],
        "paidActionsExcluded": True,
    })


@api_view(["POST"])
def master_command(request):
    host_guard = _guard_host(request)
    if host_guard is not None:
        return host_guard
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    text = data.get("text")
    if not isinstance(text, str):
        return _blocked("invalid_text", "text 必须是字符串")
    match = master_mod.parse_command(text)
    if match.action == "none":
        return Response({"matched": False, "action": "none"})
    if match.action == "switch_mode" and match.mode:
        try:
            result = master_mod.switch_mode(project_id, match.mode)
        except master_mod.DirectorMasterError as exc:
            return _blocked(exc.reason_code, exc.reason_text)
        return Response({"matched": True, "action": match.action, "matchedText": match.matched, **result})
    return Response({
        "matched": True,
        "action": match.action,
        "matchedText": match.matched,
        "reply": match.reply,
        "directorActions": list(match.director_actions),
        "pendingPaidActions": list(match.pending_paid_actions),
        "rejectedActions": [],
    })


@api_view(["POST"])
def master_tool(request):
    host_guard = _guard_host(request)
    if host_guard is not None:
        return host_guard
    guard = _json_only(request)
    if guard is not None:
        return guard
    data = _body(request)
    project_id = str(data.get("project_id") or "").strip()
    name = str(data.get("tool") or data.get("name") or "").strip()
    if not project_id:
        return _blocked("project_id_missing", "缺 project_id")
    if not name:
        return _blocked("tool_missing", "缺 tool（工具名）")
    try:
        result = master_mod.execute_write_tool(project_id, name, data.get("args") or {})
    except master_mod.DirectorMasterError as exc:
        return _blocked(exc.reason_code, exc.reason_text)
    except Exception as exc:
        return _blocked("director_tool_failed", "%s: %s" % (type(exc).__name__, exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
    return Response(result)
