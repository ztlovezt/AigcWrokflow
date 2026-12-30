"""P2-08：Agent 的**会话状态**（借鉴洋子 `00-项目管理/` 的状态文件协议）。

**定位**：让九阶段工作流的对话区 Agent **有记忆** —— 不是靠模型自己记住，
而是把「当前走到哪、还有什么没定」落成**可重载的显式状态**。

**借鉴映射**（洋子 `yokoSkills/ai-film-router/references/project-rules/`）：

============================  ==================================  ==========
洋子状态文件                   我们的落点                            动作
============================  ==================================  ==========
`project-status.md`           `GET /workbench/overview`             已有，不动
`artifact-registry.md`        `Artifact` + `CreativeLock`           已有，不动
`artifact-state.json`         `Artifact.meta.stale` + 当前锁        已有，不动
`routing.md`                  `meta["agent_routing"]`               本模块补
`session-checkpoint.md`       `meta["agent_checkpoint"]`            本模块补
`reference-memory.md`         ——                                   P5，本期不做
`expert-memory.md`            ——                                   P5，本期不做
============================  ==================================  ==========

**为什么存 `ProjectRegistry.meta` 而不是新表**：H1「不新增库表」是硬约束；
且这两份状态与已有的 `cooperation_mode` / `route_id` **同性质**（项目级工作记忆，
不是创作事实）⇒ 同套存法，**零迁移**。

**只增不改（N5）**：既有端点、既有 `meta` key、既有创作事实**一律不动**；
本模块只**新增**两个 meta key 与两个端点。

**白名单**：只允许写 `agent_routing` / `agent_checkpoint` 两个 key，
且每个字段都有取值范围与长度上限 —— **不给 Agent 任意改 meta 的口子**
（洋子边界 5「授权不膨胀」）。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from . import stages

# 允许写入的顶层 key（白名单）。
ROUTING_KEY = "agent_routing"
CHECKPOINT_KEY = "agent_checkpoint"
KNOWLEDGE_KEY = "agent_knowledge"
SKILL_SELECTION_KEY = "agent_skill_selection"
ALLOWED_KEYS = (ROUTING_KEY, CHECKPOINT_KEY, KNOWLEDGE_KEY, SKILL_SELECTION_KEY)

# `routing.md`：入口 / 定位 / 当前阶段。
# 入口对齐洋子 `stage-entry-and-paths.md` 的 A/B/C/D；
# 定位对齐洋子 `film-synopsis` 的 A/B/C/D/E 定位菜单。
ENTRY_MODES = ("A", "B", "C", "D")
POSITIONS = ("A", "B", "C", "D", "E")

# `session-checkpoint.md`：未确认想法 / 待作者决定 / 下一步。
MAX_IDEA_ITEMS = 20
MAX_ITEM_CHARS = 400
MAX_NEXT_STEP_CHARS = 1000

#: 知识库三态（对齐洋子 `film-knowledge-bridge` 的 A/B/C）。
#: A=关闭（不检索）、B=智能匹配（方法书+参考作品）、C=只查方法书。
KNOWLEDGE_MODES = ("A", "B", "C")

_STAGE_PATTERN = re.compile(r"^S\d{2}$")


class AgentStateError(Exception):
    """会话状态写入被拒（fail-closed，带原因码）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _registry(project_id: str):
    from core.models import ProjectRegistry

    return ProjectRegistry.objects.filter(project_id=project_id).first()


def _meta_of(reg) -> dict:
    return reg.meta if reg is not None and isinstance(reg.meta, dict) else {}


def _valid_stages() -> set[str]:
    try:
        return {str(item["id"]).upper() for item in stages.load_all()}
    except Exception:  # 阶段词表读不出来时不该让状态接口崩，退回已知集合
        return {f"S0{index}" for index in range(1, 10)}


def _string_list(value, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise AgentStateError("invalid_state_value", "%s 必须是字符串列表" % field)
    if len(value) > MAX_IDEA_ITEMS:
        raise AgentStateError("state_too_many_items", "%s 最多 %d 条" % (field, MAX_IDEA_ITEMS))
    items = []
    for entry in value:
        if not isinstance(entry, str):
            raise AgentStateError("invalid_state_value", "%s 的每一项必须是字符串" % field)
        text = entry.strip()
        if len(text) > MAX_ITEM_CHARS:
            raise AgentStateError("state_item_too_long", "%s 的单项最长 %d 字" % (field, MAX_ITEM_CHARS))
        if text:
            items.append(text)
    return items


def agent_state(project_id: str) -> dict:
    """读取项目的 Agent 会话状态（**只读**，不写任何模型）。

    返回两个段：`agent_routing`（当前走到哪）与 `agent_checkpoint`（还有什么没定）。
    缺省返回**空结构**而不是 404 —— 「还没记过」是正常状态，不是错误。
    """
    reg = _registry(project_id)
    meta = _meta_of(reg)
    routing = meta.get(ROUTING_KEY)
    checkpoint = meta.get(CHECKPOINT_KEY)
    knowledge = meta.get(KNOWLEDGE_KEY)
    # 九阶段的**对齐会话**（批次 B）：只读投影，供前端刷新后恢复讨论。
    # ⚠️ 会话由平台在出稿路径上写入，**不接受**前端任意写入（与写白名单同纪律）。
    from . import stage_sessions as stage_sessions_mod

    sessions = stage_sessions_mod.read_sessions(project_id, backfill=True)
    return {
        "project_id": project_id,
        "routing": routing if isinstance(routing, dict) else {},
        "checkpoint": checkpoint if isinstance(checkpoint, dict) else {},
        # P5-03 / C6：知识库三态与已勾选条目**必须可读回** ——
        # 否则 Agent 保存了 mode/picks 却读不回来（永远回落成「A 关闭」）。
        "agent_knowledge": knowledge if isinstance(knowledge, dict) else {},
        # P5-01 / T-11：逐阶段技能勾选**必须可读回**（与知识库同通道纪律）。
        "agent_skill_selection": meta.get(SKILL_SELECTION_KEY)
        if isinstance(meta.get(SKILL_SELECTION_KEY), dict) else {},
        # 九阶段对齐会话（只读）。
        "stage_sessions": sessions,
        "updated_at": (checkpoint or {}).get("updated_at") if isinstance(checkpoint, dict) else None,
    }


def save_agent_state(project_id: str, payload: dict) -> dict:
    """写入 Agent 会话状态（**只写白名单内的两个 key**）。

    入参：`{"project_id": "...", "agent_routing": {...}, "agent_checkpoint": {...}}`

    * **只增不改**：既有 `meta` 的其他 key（`cooperation_mode` / `route_id` /
      `route_origin_id` …）**原样保留**；本函数只合并自己负责的两个 key。
    * **白名单**：出现未知 key ⇒ 拒绝（400），不给 Agent 改别的项目设定的口子。
    * **不碰创作事实**：不写 Artifact / CreativeLock，不 bump revision，不标 stale。
    """
    reg = _registry(project_id)
    if reg is None:
        raise AgentStateError("project_not_registered", "项目未登记，无法写入会话状态")
    for key in payload:
        if key not in ALLOWED_KEYS:
            raise AgentStateError("unknown_state_key", "只能写入 %s" % " / ".join(ALLOWED_KEYS))

    meta = dict(_meta_of(reg))
    updated: dict = {}

    if ROUTING_KEY in payload:
        raw = payload[ROUTING_KEY] or {}
        if not isinstance(raw, dict):
            raise AgentStateError("invalid_state_value", "agent_routing 必须是对象")
        valid_stages = _valid_stages()
        routing = dict(meta.get(ROUTING_KEY) or {}) if isinstance(meta.get(ROUTING_KEY), dict) else {}
        entry_mode = str(raw.get("entry_mode") or "").strip().upper()
        if entry_mode:
            if entry_mode not in ENTRY_MODES:
                raise AgentStateError("invalid_state_value", "entry_mode 只能是 %s" % " / ".join(ENTRY_MODES))
            routing["entry_mode"] = entry_mode
        positioning = str(raw.get("positioning") or "").strip().upper()
        if positioning:
            if positioning not in POSITIONS:
                raise AgentStateError("invalid_state_value", "positioning 只能是 %s" % " / ".join(POSITIONS))
            routing["positioning"] = positioning
        current_stage = str(raw.get("current_stage") or "").strip().upper()
        if current_stage:
            if not _STAGE_PATTERN.match(current_stage) or current_stage not in valid_stages:
                raise AgentStateError("invalid_state_value", "current_stage 不是已知阶段")
            routing["current_stage"] = current_stage
        routing["updated_at"] = _now()
        meta[ROUTING_KEY] = routing
        updated[ROUTING_KEY] = routing

    if CHECKPOINT_KEY in payload:
        raw = payload[CHECKPOINT_KEY] or {}
        if not isinstance(raw, dict):
            raise AgentStateError("invalid_state_value", "agent_checkpoint 必须是对象")
        checkpoint = dict(meta.get(CHECKPOINT_KEY) or {}) if isinstance(meta.get(CHECKPOINT_KEY), dict) else {}
        if "unconfirmed_ideas" in raw:
            checkpoint["unconfirmed_ideas"] = _string_list(raw["unconfirmed_ideas"], "unconfirmed_ideas")
        if "pending_decisions" in raw:
            checkpoint["pending_decisions"] = _string_list(raw["pending_decisions"], "pending_decisions")
        if "next_step" in raw:
            next_step = raw["next_step"]
            if next_step is None:
                next_step = ""
            if not isinstance(next_step, str):
                raise AgentStateError("invalid_state_value", "next_step 必须是字符串")
            if len(next_step) > MAX_NEXT_STEP_CHARS:
                raise AgentStateError("state_item_too_long", "next_step 最长 %d 字" % MAX_NEXT_STEP_CHARS)
            checkpoint["next_step"] = next_step.strip()
        checkpoint["updated_at"] = _now()
        meta[CHECKPOINT_KEY] = checkpoint
        updated[CHECKPOINT_KEY] = checkpoint

    if KNOWLEDGE_KEY in payload:
        raw = payload[KNOWLEDGE_KEY] or {}
        if not isinstance(raw, dict):
            raise AgentStateError("invalid_state_value", "agent_knowledge 必须是对象")
        knowledge = dict(meta.get(KNOWLEDGE_KEY) or {}) if isinstance(meta.get(KNOWLEDGE_KEY), dict) else {}
        if "mode" in raw:
            mode = str(raw["mode"] or "").strip().upper()
            if mode not in KNOWLEDGE_MODES:
                raise AgentStateError("invalid_state_value", "mode 只能是 %s" % " / ".join(KNOWLEDGE_MODES))
            knowledge["mode"] = mode
        if "picks" in raw:
            knowledge["picks"] = _string_list(raw["picks"], "picks")
        knowledge["updated_at"] = _now()
        meta[KNOWLEDGE_KEY] = knowledge
        updated[KNOWLEDGE_KEY] = knowledge

    if SKILL_SELECTION_KEY in payload:
        from . import skill_catalog

        raw = payload[SKILL_SELECTION_KEY]
        try:
            cleaned = skill_catalog.validate_selection_shape(raw)
            # id 存在性在此一并校验（fail-closed，不给未知编号入库的口子）
            if any(cleaned.values()):
                skill_catalog.resolve_items([item for ids in cleaned.values() for item in ids])
        except skill_catalog.SkillCatalogError as exc:
            raise AgentStateError(exc.reason_code, exc.reason_text) from exc
        meta[SKILL_SELECTION_KEY] = cleaned
        updated[SKILL_SELECTION_KEY] = cleaned

    reg.meta = meta
    reg.save(update_fields=["meta"])
    return updated
