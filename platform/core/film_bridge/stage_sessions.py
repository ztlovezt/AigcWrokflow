"""九阶段的**对齐会话**（阶段讨论的可恢复记录）。

== 为什么需要这一层 ==

洋子的做法是「多轮 agent 对话 + 停下等作者拍板」（`film-synopsis/SKILL.md`：
「第一条创作回复只显示定位菜单，然后停止等待」）。我方此前只有**一次出网**，
对话区消息是前端内存态 —— 刷新即丢，且没有「等作者拍板」的状态位。

本模块提供那个**状态位**：把每个阶段的对齐讨论记到
`ProjectRegistry.meta["stage_sessions"]`，使「对齐 → 拍板 → 出稿」成为一个
可观察、可恢复的流程。

== 纪律 ==

* **不是创作事实**：只写 `ProjectRegistry.meta`，**不写** `Artifact` /
  `CreativeLock`，不 bump revision，不标 stale。
* **不新增库表**（H1）：与 `agent_routing` / `agent_checkpoint` 同一存法，零迁移。
* **按项目隔离**：会话挂在 `project_id` 名下，跨项目读不到。
* **有上限、不静默丢**：历史超限时**保留最近消息**并标 `history_truncated=true`；
  关键决定另存 `decision_summary`（不被截断），避免「决定丢了」这种静默失败。
* **对外不开放写入**：会话由平台在出稿路径上写入，不接受前端任意写入
  （避免把 Agent 变成可写任意文本的口子）。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

#: 会话在 `ProjectRegistry.meta` 里的键。
SESSIONS_KEY = "stage_sessions"

#: 每个阶段的历史条数上限。
MAX_HISTORY_ITEMS = 24

#: 每条消息的字符上限。
MAX_MESSAGE_CHARS = 4000

#: 单阶段历史的总字符上限。
MAX_HISTORY_CHARS = 24000

#: 决定摘要的字符上限。
MAX_DECISION_CHARS = 2000

#: 合法的会话状态。
STATUS_AWAITING = "awaiting_author"
STATUS_DRAFTED = "drafted"
STATUSES = (STATUS_AWAITING, STATUS_DRAFTED)

#: 合法角色。
ROLES = ("user", "ai", "system")


class StageSessionError(Exception):
    """会话写入被拒（fail-closed，带原因码）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _registry(project_id: str):
    from core.models import ProjectRegistry

    return ProjectRegistry.objects.filter(project_id=project_id).first()


def _sessions_of(reg) -> dict:
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    sessions = meta.get(SESSIONS_KEY)
    return dict(sessions) if isinstance(sessions, dict) else {}


def _clean_message(role: str, text: str, at: str | None = None,
                   artifact_id: int | None = None) -> dict:
    if role not in ROLES:
        raise StageSessionError("invalid_message_role", "消息角色只能是 %s" % " / ".join(ROLES))
    body = (text or "").strip()
    if not body:
        raise StageSessionError("empty_message", "消息正文为空")
    if len(body) > MAX_MESSAGE_CHARS:
        raise StageSessionError(
            "message_too_long",
            "消息 %d 字，超过上限 %d" % (len(body), MAX_MESSAGE_CHARS))
    out = {
        "role": role,
        "text": body,
        "at": at or _now(),
    }
    if artifact_id:
        out["artifact_id"] = int(artifact_id)
    return out


def _trim(history: list[dict]) -> tuple[list[dict], bool]:
    """按条数与总字符裁剪历史；返回 `(历史, 是否发生截断)`。

    ⚠️ 裁剪只发生在**追加之后**，且永远保留**最近**的消息 ——
    被裁掉的是最旧的内容，最新的决定不会丢。
    """
    trimmed = list(history)
    truncated = False
    if len(trimmed) > MAX_HISTORY_ITEMS:
        trimmed = trimmed[-MAX_HISTORY_ITEMS:]
        truncated = True
    total = sum(len(item.get("text") or "") for item in trimmed)
    while total > MAX_HISTORY_CHARS and len(trimmed) > 1:
        dropped = trimmed.pop(0)
        total -= len(dropped.get("text") or "")
        truncated = True
    return trimmed, truncated


def _artifact_history(project_id: str) -> dict[str, list[dict]]:
    """把既有 Artifact 转成只读出稿记录（供老项目**回填**会话，不写库）。

    老项目在引入会话之前只有 Artifact、没有 `stage_sessions`。这里按时间顺序
    把出稿记录补成 AI 消息；正文仍存于 Artifact，前端按 `artifact_id` 取回。
    """
    from core.models import Artifact

    grouped: dict[str, list[dict]] = {}
    for art in Artifact.objects.filter(type="film_stage").order_by("id"):
        meta = art.meta if isinstance(art.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            continue
        sid = str(meta.get("stage") or "").strip().upper()
        if not sid:
            continue
        grouped.setdefault(sid, []).append({
            "role": "ai",
            "text": "已出稿（artifact %d）" % art.id,
            "artifact_id": art.id,
            "at": art.created_at.isoformat() if art.created_at else _now(),
        })
    return grouped


def read_sessions(project_id: str, *, backfill: bool = False) -> dict:
    """读某项目的全部阶段会话（**只读**）。

    `backfill=True` 时，若某阶段**没有会话历史但有 Artifact**，返回由 Artifact
    推导出的只读出稿记录（**不写库**）；已有会话历史则原样返回。
    """
    reg = _registry(project_id)
    sessions = _sessions_of(reg)
    if not backfill:
        return sessions
    drafts = _artifact_history(project_id)
    out = dict(sessions)
    for sid, rows in drafts.items():
        current = out.get(sid)
        if isinstance(current, dict) and current.get("history"):
            continue
        base = current if isinstance(current, dict) else {}
        out[sid] = {
            "session_id": str(base.get("session_id") or ("backfill-%s" % sid)),
            "status": str(base.get("status") or STATUS_DRAFTED),
            "positioning": str(base.get("positioning") or ""),
            "history": rows,
            "history_truncated": False,
            "decision_summary": str(base.get("decision_summary") or ""),
            "methodology_version": str(base.get("methodology_version") or ""),
            "updated_at": str(base.get("updated_at") or ""),
        }
    return out


def read_session(project_id: str, stage_id: str) -> dict:
    """读某阶段的会话（缺省空结构）。"""
    sessions = read_sessions(project_id)
    row = sessions.get((stage_id or "").strip().upper())
    return dict(row) if isinstance(row, dict) else {}


def append_messages(project_id: str, stage_id: str, messages: list[dict], *,
                    status: str | None = None,
                    decision_summary: str | None = None,
                    positioning: str | None = None) -> dict:
    """向某阶段会话追加消息，返回更新后的该阶段会话。

    * `messages`：`[{"role": "user"|"ai", "text": "..."}]`
    * `status`：`awaiting_author`（等作者拍板）/ `drafted`（已出稿）
    * `decision_summary`：作者拍板后的关键决定（**不被历史裁剪影响**）
    * `positioning`：作品定位 A–E（随会话保存，出稿时作为上下文）
    """
    sid = (stage_id or "").strip().upper()
    if not sid:
        raise StageSessionError("stage_missing", "缺阶段")
    if not messages:
        raise StageSessionError("messages_missing", "缺消息")
    if status is not None and status not in STATUSES:
        raise StageSessionError(
            "invalid_status", "status 只能是 %s" % " / ".join(STATUSES))
    if positioning is not None:
        positioning = positioning.strip().upper()
        if positioning and positioning not in ("A", "B", "C", "D", "E"):
            raise StageSessionError(
                "invalid_positioning", "positioning 只能是 A / B / C / D / E")

    reg = _registry(project_id)
    if reg is None:
        raise StageSessionError("project_not_registered", "项目未登记，无法写入会话")

    cleaned = [_clean_message(str(m.get("role") or ""), str(m.get("text") or ""),
                              m.get("at"), m.get("artifact_id")) for m in messages]

    sessions = _sessions_of(reg)
    current = sessions.get(sid) if isinstance(sessions.get(sid), dict) else {}
    history = list(current.get("history") or [])
    history.extend(cleaned)
    history, truncated = _trim(history)

    session = {
        "session_id": str(current.get("session_id") or ("sess-%s" % uuid.uuid4().hex[:16])),
        "status": status or str(current.get("status") or STATUS_AWAITING),
        "positioning": positioning if positioning is not None else str(current.get("positioning") or ""),
        "history": history,
        "history_truncated": truncated,
        "decision_summary": str(current.get("decision_summary") or ""),
        "methodology_version": str(current.get("methodology_version") or ""),
        "updated_at": _now(),
    }
    if decision_summary is not None:
        summary = decision_summary.strip()
        if len(summary) > MAX_DECISION_CHARS:
            raise StageSessionError(
                "decision_too_long",
                "决定摘要 %d 字，超过上限 %d" % (len(summary), MAX_DECISION_CHARS))
        session["decision_summary"] = summary

    sessions[sid] = session
    meta = dict(reg.meta if isinstance(reg.meta, dict) else {})
    meta[SESSIONS_KEY] = sessions
    reg.meta = meta
    reg.save(update_fields=["meta"])
    return dict(session)


def mark_drafted(project_id: str, stage_id: str, *, decision_summary: str | None = None,
                  positioning: str | None = None) -> dict:
    """把某阶段会话标记为「已出稿」（不改历史）。"""
    return append_messages(
        project_id, stage_id,
        [{"role": "system", "text": "已按当前对齐结论出稿。"}],
        status=STATUS_DRAFTED,
        decision_summary=decision_summary,
        positioning=positioning,
    )


def record_draft(project_id: str, stage_id: str, *, artifact_id: int,
                 instruction: str = "", positioning: str | None = None) -> dict:
    """出稿成功 ⇒ 记录一条完整的「用户要求 → AI 出稿」会话（含 artifact_id）。

    * 有修改指令 ⇒ 记一条 user 消息；
    * 出稿结果 ⇒ 记一条带 `artifact_id` 的 ai 消息（正文由前端按 id 取回）。
    """
    messages: list[dict] = []
    user_text = (instruction or "").strip()
    if user_text:
        messages.append({"role": "user", "text": user_text})
    messages.append({
        "role": "ai",
        "text": "已出稿（artifact %d）" % int(artifact_id),
        "artifact_id": int(artifact_id),
    })
    return append_messages(
        project_id, stage_id, messages,
        status=STATUS_DRAFTED,
        positioning=positioning,
    )


def set_positioning(project_id: str, stage_id: str, positioning: str) -> dict:
    """记录某阶段的品定位（不改历史）。"""
    value = (positioning or "").strip().upper()
    if value not in ("A", "B", "C", "D", "E"):
        raise StageSessionError("invalid_positioning", "positioning 只能是 A / B / C / D / E")
    reg = _registry(project_id)
    if reg is None:
        raise StageSessionError("project_not_registered", "项目未登记，无法写入会话")
    sessions = _sessions_of(reg)
    current = sessions.get(stage_id) if isinstance(sessions.get(stage_id), dict) else {}
    session = {
        "session_id": str(current.get("session_id") or ("sess-%s" % uuid.uuid4().hex[:16])),
        "status": str(current.get("status") or STATUS_AWAITING),
        "positioning": value,
        "history": list(current.get("history") or []),
        "history_truncated": bool(current.get("history_truncated")),
        "decision_summary": str(current.get("decision_summary") or ""),
        "methodology_version": str(current.get("methodology_version") or ""),
        "updated_at": _now(),
    }
    sessions[stage_id] = session
    meta = dict(reg.meta if isinstance(reg.meta, dict) else {})
    meta[SESSIONS_KEY] = sessions
    reg.meta = meta
    reg.save(update_fields=["meta"])
    return dict(session)
