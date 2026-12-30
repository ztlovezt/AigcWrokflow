"""N4.5 决议的 HTTP 出口 · M2 B-3。

把 `review_decision`（领域逻辑）与 HTTP 层分离：错误一律转成
`(reason_code, message)`，由本层映射到状态码（平台既有惯例：
状态与原因码分离，400/404/409 各自明确）。

**契约（Lead 已定，agent 按此实现）**：
- `dispatch(request, batch)`：GET → 读回该批次决议（无则 404 `report_decision_missing`）；
  POST → 写回三档决议；
- `confirm_groups(request, batch)`：确认分组 → 复用既有 `groups/lock` 能力，
  成功后徽标由「待确认分组」翻转为「已锁定」。

**错误形态**（平台既有惯例）：`{"blocked": true, "reason_code": ..., "reason_text": ...}`
+ 正确状态码（状态与原因码分离——同一个 `report_missing` 在不同端点语义不同）。

**实现说明（本 agent 补充）**：`core/urls.py` 里的 `review_decision_view` /
`review_groups_confirm` 是**普通 Django 视图**（没挂 `@api_view`），
因此：
  - 入参是 Django 的 `HttpRequest`（没有 `.data`）→ 本层自行用 DRF 解析器取体；
  - 出参用 DRF `Response`，但**必须自己补上 renderer**（否则渲染时断言失败）。
两条都在本文件内解决，不动 Lead 冻结的 `urls.py`。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response

from . import analyzer_runner, review_decision


def _json(data, http_status: int = 200) -> Response:
    """DRF Response + 显式 renderer（普通 Django 路由里渲染不会炸）。"""
    resp = Response(data, status=http_status)
    resp.accepted_renderer = JSONRenderer()
    resp.accepted_media_type = "application/json"
    resp.renderer_context = {}
    return resp


def _body(request) -> dict:
    """取请求体（路由未挂 @api_view → Django HttpRequest 没有 `.data`）。"""
    if hasattr(request, "data"):
        return request.data or {}
    drf = Request(request, parsers=[JSONParser(), FormParser(), MultiPartParser()])
    return drf.data or {}


def _err(code: str, message: str, http_status: int, **extra) -> Response:
    body = {"blocked": True, "reason_code": code, "reason_text": message}
    body.update(extra)
    return _json(body, http_status)


def _current_hash_or_empty(batch: str) -> str:
    """当前报告哈希（报告不在则返回空串——读回端点不因报告缺失而整体失败）。"""
    try:
        return review_decision.current_report_hash(batch)
    except review_decision.ReviewDecisionError:
        return ""


def _payload(d, batch: str) -> dict:
    """决议对外形态 + 当前报告哈希（前端提交时回传做版本闸门）。"""
    data = review_decision.decision_payload(d)
    data["current_report_hash"] = _current_hash_or_empty(batch) or d.target_hash
    return data


def dispatch(request, batch):
    """GET / POST /api/reviews/<batch>/decision

    - GET：读回该批次已写回的决议；无则 404 `report_decision_missing`
      （响应里附带 `current_report_hash`，供前端提交时回传做版本闸门）；
    - POST：写回三档决议，成功 201 返回决议序列化数据。
    """
    if request.method == "GET":
        try:
            d = review_decision.decision_of(batch)
        except review_decision.ReviewDecisionError as exc:
            return _err(exc.code, exc.message, exc.status)
        if d is None:
            return _err("report_decision_missing",
                        "该批次尚无决议记录（批次 %s）" % batch,
                        status.HTTP_404_NOT_FOUND,
                        current_report_hash=_current_hash_or_empty(batch))
        return _json(_payload(d, batch))

    if request.method != "POST":
        return _err("method_not_allowed",
                    "该端点只支持 GET（读回）与 POST（写回）",
                    status.HTTP_405_METHOD_NOT_ALLOWED)

    data = _body(request)
    try:
        d = review_decision.write_decision(
            batch,
            verdict=data.get("verdict") or "",
            reason=data.get("reason") or "",
            operator=data.get("operator") or "本人",
            review_evidence=data.get("review_evidence") or {},
            per_finding_decisions=data.get("per_finding_decisions") or {},
            force=bool(data.get("force")),
            target_hash=data.get("target_hash") or "",
            supersedes_hash=data.get("supersedes_hash") or "")
    except review_decision.ReviewDecisionError as exc:
        return _err(exc.code, exc.message, exc.status)

    return _json(_payload(d, batch), status.HTTP_201_CREATED)


def confirm_groups(request, batch):
    """POST /api/reviews/<batch>/groups/confirm

    复用 `analyzer_runner.lock_groups`（幂等）：确认后该批次 meta.groups_lock
    落盘 → 列表徽标由「待确认分组」翻转为「已锁定」。
    """
    if request.method != "POST":
        return _err("method_not_allowed",
                    "确认分组只支持 POST",
                    status.HTTP_405_METHOD_NOT_ALLOWED)
    data = _body(request)
    operator = data.get("operator") or "本人"
    try:
        res = analyzer_runner.lock_groups(batch, operator=operator)
    except analyzer_runner.ReportError as exc:
        http = (status.HTTP_404_NOT_FOUND if exc.reason_code == "report_missing"
                else status.HTTP_409_CONFLICT)
        return _err(exc.reason_code, exc.text, http)
    except review_decision.ReviewDecisionError as exc:
        return _err(exc.code, exc.message, exc.status)
    return _json(res)
