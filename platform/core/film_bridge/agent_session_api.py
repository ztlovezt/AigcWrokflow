"""免项目会话（自由模式）的平台代理出口（P8-01b）。

== 为什么放在平台层 ==

项目前端统一与 Django 平台通信；真正的会话与模型执行在 fork（Toonflow server）进程。
本模块是**薄代理**：不复制会话逻辑、不落第二份会话历史，只做：

1. **主机工作台闸门** —— 仅接受本机回环请求（非本机一律 403，fail-closed）；
2. **入参转发** —— `gTi` 字段原样转发给 fork `/api/agent/session/*`；
3. **SSE 透传** —— `turn` 端点用 `StreamingHttpResponse` 逐行转发 fork 的 SSE 事件流，
   客户端断开时关闭上游连接（fork 侧 `res.on("close")` 随即中止本轮生成）。

上游地址：`http://127.0.0.1:${TOONFLOW_SERVER_PORT || 3000}/api/agent/session/`。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

__all__ = [
    "session_create",
    "session_turn",
    "session_cancel",
    "session_fork",
    "session_delete",
]


def _fork_base() -> str:
    port = os.environ.get("TOONFLOW_SERVER_PORT") or "3000"
    return "http://127.0.0.1:%s/api/agent/session" % port


def _is_loopback(request) -> bool:
    addr = str(request.META.get("REMOTE_ADDR") or "").strip()
    return addr in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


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


def _forward(method: str, endpoint: str, payload: dict, timeout: float = 30.0):
    query = urllib.parse.urlencode(payload) if method == "DELETE" else ""
    url = "%s/%s%s" % (_fork_base(), endpoint, ("?" + query) if query else "")
    data = None if method == "DELETE" else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Accept": "application/json", **({} if data is None else {"Content-Type": "application/json"})},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as upstream:
            raw = upstream.read().decode("utf-8")
            body = json.loads(raw) if raw.strip() else {}
            return Response(body, status=upstream.status)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"blocked": True, "reason_code": "upstream_error", "reason_text": raw[:500]}
        return Response(body, status=exc.code)
    except (urllib.error.URLError, TimeoutError) as exc:
        return _blocked("fork_unavailable", "宿主服务不可达：%s" % exc, status.HTTP_502_BAD_GATEWAY)


@api_view(["POST"])
def session_create(request):
    """代理 `POST /api/agent/session/createSession`。"""
    if not _is_loopback(request):
        return _blocked("host_workstation_only", "免项目会话仅限主机工作台使用", status.HTTP_403_FORBIDDEN)
    guard = _json_only(request)
    if guard is not None:
        return guard
    return _forward("POST", "createSession", _body(request))


@api_view(["POST"])
def session_turn(request):
    """代理 `POST /api/agent/session/runTurn`（**SSE 流式透传**）。"""
    if not _is_loopback(request):
        return _blocked("host_workstation_only", "免项目会话仅限主机工作台使用", status.HTTP_403_FORBIDDEN)
    guard = _json_only(request)
    if guard is not None:
        return guard
    payload = _body(request)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        _fork_base() + "/runTurn",
        data=data,
        method="POST",
        headers={"Accept": "text/event-stream", "Content-Type": "application/json"},
    )
    try:
        upstream = urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"blocked": True, "reason_code": "upstream_error", "reason_text": raw[:500]}
        return Response(body, status=exc.code)
    except (urllib.error.URLError, TimeoutError) as exc:
        return _blocked("fork_unavailable", "宿主服务不可达：%s" % exc, status.HTTP_502_BAD_GATEWAY)

    def _stream():
        try:
            for chunk in upstream:
                yield chunk
        finally:
            upstream.close()

    response = StreamingHttpResponse(_stream(), content_type="text/event-stream; charset=utf-8", status=200)
    response["Cache-Control"] = "no-cache, no-transform"
    response["X-Accel-Buffering"] = "no"
    return response


@api_view(["POST"])
def session_cancel(request):
    """代理 `POST /api/agent/session/cancelTurn`。"""
    if not _is_loopback(request):
        return _blocked("host_workstation_only", "免项目会话仅限主机工作台使用", status.HTTP_403_FORBIDDEN)
    guard = _json_only(request)
    if guard is not None:
        return guard
    return _forward("POST", "cancelTurn", _body(request))


@api_view(["POST"])
def session_fork(request):
    """代理 `POST /api/agent/session/forkSession`。"""
    if not _is_loopback(request):
        return _blocked("host_workstation_only", "免项目会话仅限主机工作台使用", status.HTTP_403_FORBIDDEN)
    guard = _json_only(request)
    if guard is not None:
        return guard
    return _forward("POST", "forkSession", _body(request))


@api_view(["POST", "DELETE"])
def session_delete(request):
    """代理 `DELETE /api/agent/session/deleteSession`（同时接受 POST 便于无 body 客户端调用）。"""
    if not _is_loopback(request):
        return _blocked("host_workstation_only", "免项目会话仅限主机工作台使用", status.HTTP_403_FORBIDDEN)
    payload = _body(request) if request.method == "POST" else {}
    for key in ("sessionFile", "directory", "sessionKind"):
        value = request.query_params.get(key)
        if value is not None:
            payload[key] = value
    return _forward("DELETE", "deleteSession", payload)
