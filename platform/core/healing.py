"""自愈白名单（v3 §7.7）· P2。

**为什么要有白名单**：自愈是「机器自己改自己的活」。改错了比不改更贵——
所以自愈的边界必须**逐条写死**，而不是「模型觉得哪里不对就重做哪里」。

**白名单（v3 §7.7 原文口径）**：

| 触发 | 允许的自动动作 | 作用域上限 |
|---|---|---|
| 资产审核失败 | 换资产**渲染形态**（同一资产换一种表现方式） | 单资产 |
| 跨镜漂移 | 提参考图权重 / 重建基准图 | 单资产或单镜头 |
| 音画不齐 | 按**音频时长反约束**镜头长度 | 单镜头 |

**禁止自动（必须人工）**：涉**原创 / 许可 / 预算 / 超上限**——这四类一旦自动改，
等于让机器替人做授权与花钱的决定，人再也没机会否决。

**三条不可越界的红线**：
1. **白名单内的自动返工不占用 M6 人工决策预算**（`decision_count` 不增）——
   机器自己修自己的错，不该消耗「人能做多少次决定」这个额度；
2. **白名单外必须升级为人工 Decision**（走既有 /api/decisions 闸门，不自动落批准）；
3. **自愈不得改写 Brief / 分镜 / 交付规格**——只能替换**资产的中间表示**
   （`apply_heal` 的补丁键白名单会硬拒越界键）。

**可审计**：每次自愈写两条痕迹——`ExecutionAttempt.heal`（库内，JSONField）
与 `out/runs/run-N/heal_log.jsonl`（文件，可导出）。白名单表本身带 owner。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.conf import settings

from .models import ExecutionAttempt

# --------------------------------------------------------------------- 常量
MODE_AUTO = "auto"
MODE_HUMAN = "human"

#: 白名单维护者（谁改这张表，改动要能追到人）。
WHITELIST_OWNER = "P2-B 自愈白名单（platform/core/healing.py）"

#: 禁止自动自愈的触发类目——必须人工。
FORBIDDEN_CATEGORIES = {
    "originality": "涉原创（是否构成实质性相似 / 是否有新创）",
    "licensing": "涉许可（授权范围、署名、二次利用）",
    "budget": "涉预算（花钱与额度）",
    "over_limit": "超上限（次数 / 额度 / 时长 / 作用域越界）",
}

#: 自愈**允许**改的键——只允许替换「资产的中间表示」与镜头级参数。
ALLOWED_PATCH_KEYS = {
    "asset_id", "asset_rendering", "asset_views", "asset_intermediate",
    "reference_weight", "base_frame", "shot_index", "shot_duration_s",
    "shot_length_constraint",
}

#: 自愈**禁止**改的键——Brief / 分镜 / 交付规格一律不得由自愈触碰。
FORBIDDEN_PATCH_KEYS = {
    "brief", "brief_sha256", "storyboard", "storyboard_sha256", "shots",
    "delivery", "delivery_spec", "prompt", "prompt_sha256_by_unit",
    "workflow", "workflow_sha256_by_unit", "units", "plan", "plan_sha256",
    "spec", "content_map", "cost_estimate",
}


# --------------------------------------------------------------------- 规则表
@dataclass(frozen=True)
class HealRule:
    """一条自愈规则。

    - `trigger`：触发码（与质检项 / 节点 reason_code 对齐）；
    - `action`：允许的自动动作；
    - `max_units` / `max_assets` / `max_shots`：作用域上限（None = 不限该项，
      但**至少有一项**必须有上限）；
    - `patch_scope`：本规则允许触碰的补丁键（必须在 ALLOWED_PATCH_KEYS 内）。
    """

    id: str
    trigger: str
    title: str
    action: str
    action_label: str
    max_units: int | None
    max_assets: int | None
    max_shots: int | None
    patch_scope: tuple[str, ...]
    note: str = ""
    owner: str = WHITELIST_OWNER

    def to_dict(self) -> dict:
        return {
            "id": self.id, "trigger": self.trigger, "title": self.title,
            "action": self.action, "action_label": self.action_label,
            "scope": {"units": self.max_units, "assets": self.max_assets,
                      "shots": self.max_shots},
            "patch_scope": list(self.patch_scope),
            "note": self.note, "owner": self.owner,
        }


#: §7.7 白名单（只有三条）。
WHITELIST: tuple[HealRule, ...] = (
    HealRule(
        id="asset_review_failed",
        trigger="asset_review_failed",
        title="资产审核失败",
        action="swap_asset_rendering",
        action_label="换资产渲染形态（单资产）",
        max_units=1, max_assets=1, max_shots=None,
        patch_scope=("asset_id", "asset_rendering", "asset_views",
                     "asset_intermediate"),
        note="同一资产换一种表现方式（写实 ↔ 风格化技术板）；不换资产本身。",
    ),
    HealRule(
        id="cross_shot_drift",
        trigger="cross_shot_drift",
        title="跨镜漂移",
        action="raise_reference_weight_or_rebuild_base",
        action_label="提参考图权重 / 重建基准图（单资产或单镜头）",
        max_units=1, max_assets=1, max_shots=1,
        patch_scope=("asset_id", "reference_weight", "base_frame",
                     "asset_intermediate", "shot_index"),
        note="优先提参考图权重；权重到顶仍漂移才重建基准图（单镜头）。",
    ),
    HealRule(
        id="audio_video_mismatch",
        trigger="audio_video_mismatch",
        title="音画不齐",
        action="constrain_shot_length_by_audio",
        action_label="按音频时长反约束镜头长度（单镜头）",
        max_units=None, max_assets=None, max_shots=1,
        patch_scope=("shot_index", "shot_duration_s", "shot_length_constraint"),
        note="以音频时长为准反推镜头长度；只动一个镜头，不改分镜。",
    ),
)

WHITELIST_BY_TRIGGER = {r.trigger: r for r in WHITELIST}


# --------------------------------------------------------------------- 判定
@dataclass
class HealDecision:
    """自愈判定结果。"""

    allowed: bool
    mode: str  # auto | human
    rule_id: str
    trigger: str
    action: str
    action_label: str
    scope: dict = field(default_factory=dict)
    reason: str = ""
    reason_code: str = ""
    #: 白名单内自动返工 = 0；升级人工 = 1（M6 决策预算按「人工决策」计）。
    decision_budget_delta: int = 0
    patch_scope: tuple[str, ...] = ()
    rule: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed, "mode": self.mode, "rule_id": self.rule_id,
            "trigger": self.trigger, "action": self.action,
            "action_label": self.action_label, "scope": self.scope,
            "reason": self.reason, "reason_code": self.reason_code,
            "decision_budget_delta": self.decision_budget_delta,
            "patch_scope": list(self.patch_scope), "rule": self.rule,
        }


def _scope_of(rule: HealRule | None, *, units: int, assets: int, shots: int) -> dict:
    return {"units": units, "assets": assets, "shots": shots}


def classify(trigger: str, *, units: int = 1, assets: int = 0, shots: int = 0,
             extra: dict | None = None) -> HealDecision:
    """判定一个触发**能不能自动自愈**。

    返回 `mode="auto"` 时才允许机器动手；`mode="human"` 表示必须升级为人工决策
    （**不得**自动改）。
    """
    trigger = str(trigger or "").strip()
    extra = extra or {}

    # ① 禁止自动的四类：涉原创 / 许可 / 预算 / 超上限
    category = str(extra.get("category") or "").strip()
    if category in FORBIDDEN_CATEGORIES:
        return HealDecision(
            allowed=False, mode=MODE_HUMAN,
            rule_id="forbidden_%s" % category, trigger=trigger,
            action="escalate_to_human", action_label="升级人工决策",
            scope=_scope_of(None, units=units, assets=assets, shots=shots),
            reason="禁止自动自愈：%s → 必须人工 Decision" % FORBIDDEN_CATEGORIES[category],
            reason_code="heal_forbidden_%s" % category,
            decision_budget_delta=1,
        )
    if trigger in FORBIDDEN_CATEGORIES:
        return HealDecision(
            allowed=False, mode=MODE_HUMAN,
            rule_id="forbidden_%s" % trigger, trigger=trigger,
            action="escalate_to_human", action_label="升级人工决策",
            scope=_scope_of(None, units=units, assets=assets, shots=shots),
            reason="禁止自动自愈：%s → 必须人工 Decision" % FORBIDDEN_CATEGORIES[trigger],
            reason_code="heal_forbidden_%s" % trigger,
            decision_budget_delta=1,
        )

    rule = WHITELIST_BY_TRIGGER.get(trigger)
    if rule is None:
        return HealDecision(
            allowed=False, mode=MODE_HUMAN, rule_id="not_in_whitelist",
            trigger=trigger, action="escalate_to_human",
            action_label="升级人工决策",
            scope=_scope_of(None, units=units, assets=assets, shots=shots),
            reason="触发 %r 不在 §7.7 白名单内 → 必须升级为人工 Decision" % trigger,
            reason_code="heal_not_in_whitelist", decision_budget_delta=1,
        )

    scope = _scope_of(rule, units=units, assets=assets, shots=shots)
    over = _over_limit(rule, units, assets, shots)
    if over:
        return HealDecision(
            allowed=False, mode=MODE_HUMAN, rule_id=rule.id, trigger=trigger,
            action="escalate_to_human", action_label="升级人工决策", scope=scope,
            reason="作用域超出白名单上限（%s）→ 必须人工 Decision" % over,
            reason_code="heal_scope_exceeded", decision_budget_delta=1,
            patch_scope=rule.patch_scope, rule=rule.to_dict(),
        )
    return HealDecision(
        allowed=True, mode=MODE_AUTO, rule_id=rule.id, trigger=trigger,
        action=rule.action, action_label=rule.action_label, scope=scope,
        reason="命中 §7.7 白名单「%s」→ 允许自动返工（不占用人工决策预算）" % rule.title,
        reason_code="heal_whitelisted", decision_budget_delta=0,
        patch_scope=rule.patch_scope, rule=rule.to_dict(),
    )


def _over_limit(rule: HealRule, units: int, assets: int, shots: int) -> str:
    for label, value, limit in (("单元", units, rule.max_units),
                                ("资产", assets, rule.max_assets),
                                ("镜头", shots, rule.max_shots)):
        if limit is not None and value > limit:
            return "%s %d > 上限 %d" % (label, value, limit)
    return ""


# --------------------------------------------------------------------- 补丁校验
def validate_patch(patch: dict, rule: HealRule | None = None) -> tuple[bool, str]:
    """补丁是否越界（只许改资产的中间表示，不得改 Brief / 分镜 / 交付规格）。"""
    if not isinstance(patch, dict):
        return False, "补丁必须是对象"
    for k in patch:
        if k in FORBIDDEN_PATCH_KEYS:
            return False, "自愈不得改写 %s（Brief / 分镜 / 交付规格不可由自愈触碰）" % k
    allowed = set(rule.patch_scope) if rule else ALLOWED_PATCH_KEYS
    bad = [k for k in patch if k not in allowed]
    if bad:
        return False, "补丁键越界：%s（本规则只许 %s）" % (
            "、".join(sorted(bad)), "、".join(sorted(allowed)) or "（无）")
    return True, ""


# --------------------------------------------------------------------- 审计日志
def _log_path(run) -> Path:
    root = Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%s" % getattr(run, "id", "?"))
    return root / "heal_log.jsonl"


def append_audit(run, record: dict) -> Path:
    """追加一条自愈审计记录（JSONL，可导出）。"""
    path = _log_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def read_audit(run) -> list:
    """读回自愈审计记录（只读）。"""
    path = _log_path(run)
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def export_audit(run) -> dict:
    """导出自愈审计（供人工复核 / 交付留档）。"""
    rows = read_audit(run)
    path = _log_path(run)
    return {
        "run_id": getattr(run, "id", None),
        "path": str(path),
        "exists": path.is_file(),
        "count": len(rows),
        "auto_heals": sum(1 for r in rows if r.get("mode") == MODE_AUTO),
        "escalations": sum(1 for r in rows if r.get("mode") == MODE_HUMAN),
        "decision_budget_delta": sum(int(r.get("decision_budget_delta") or 0) for r in rows),
        "records": rows,
    }


def budget_report(run) -> dict:
    """M6 人工决策预算影响（自愈视角）。

    **白名单内的自动返工 `decision_budget_delta` 恒为 0**——它不新增 Decision，
    因此平台闸门口径的 `decision_count` 不会因自动返工而增加。
    """
    rows = read_audit(run)
    return {
        "run_id": getattr(run, "id", None),
        "auto_heal_count": sum(1 for r in rows if r.get("mode") == MODE_AUTO),
        "escalation_count": sum(1 for r in rows if r.get("mode") == MODE_HUMAN),
        "decision_budget_delta": sum(int(r.get("decision_budget_delta") or 0) for r in rows),
        "note": "白名单内自动返工不占用 M6 人工决策预算；白名单外一律升级人工（+1）",
    }


# --------------------------------------------------------------------- 执行
def plan(attempt: ExecutionAttempt, trigger: str, *, units: int = 1, assets: int = 0,
         shots: int = 0, extra: dict | None = None) -> HealDecision:
    """按 Attempt 规划一次自愈（不落库）。"""
    return classify(trigger, units=units, assets=assets, shots=shots, extra=extra)


def _stamp() -> str:
    from django.utils import timezone
    return timezone.now().isoformat()


def apply_auto_heal(attempt: ExecutionAttempt, decision: HealDecision,
                    patch: dict, *, operator: str = "auto:healing") -> dict:
    """执行白名单内的自动返工。

    - 落 `attempt.heal = {trigger, action, scope, attempt, ...}`；
    - 写审计日志；
    - **不新增 Decision** → M6 人工决策预算不增（`decision_budget_delta = 0`）。
    """
    if decision.mode != MODE_AUTO or not decision.allowed:
        raise HealError("not_auto_allowed",
                        "该判定不是「白名单内自动返工」，不得自动执行：%s" % decision.reason)
    rule = WHITELIST_BY_TRIGGER.get(decision.trigger)
    ok, why = validate_patch(patch, rule)
    if not ok:
        raise HealError("patch_out_of_scope", why)
    if attempt.state != ExecutionAttempt.State.HEALING:
        raise HealError("attempt_not_healing",
                        "Attempt 当前状态 %s，需先进入 HEALING" % attempt.state)
    heal = dict(attempt.heal or {})
    heal.update({
        "trigger": decision.trigger,
        "action": decision.action,
        "scope": decision.scope,
        "attempt": attempt.attempt_no,
        "attempt_id": attempt.id,
        "rule_id": decision.rule_id,
        "patch": patch,
        "operator": operator,
        "mode": MODE_AUTO,
        "decision_budget_delta": 0,
        "at": _stamp(),
    })
    attempt.heal = heal
    attempt.save(update_fields=["heal", "updated_at"])
    record = dict(heal)
    record["run_id"] = attempt.run_id
    record["node_key"] = attempt.node_key
    append_audit(attempt.run, record)
    return heal


def escalate(attempt: ExecutionAttempt, decision: HealDecision, *,
             note: str = "", operator: str = "auto:healing") -> dict:
    """升级为人工决策。

    - 落 `attempt.heal`（mode=human）；
    - 写审计日志（`decision_budget_delta = 1`）；
    - **不自动创建 Decision**——真正的 Decision 必须由人经既有闸门产生，
      否则就成了「机器替人批准」。
    """
    if decision.mode != MODE_HUMAN:
        raise HealError("not_human_path", "该判定不是「需人工」，无需升级")
    heal = dict(attempt.heal or {})
    heal.update({
        "trigger": decision.trigger,
        "action": decision.action,
        "scope": decision.scope,
        "attempt": attempt.attempt_no,
        "attempt_id": attempt.id,
        "rule_id": decision.rule_id,
        "reason": decision.reason,
        "note": note,
        "operator": operator,
        "mode": MODE_HUMAN,
        "decision_budget_delta": decision.decision_budget_delta,
        "requires_human_decision": True,
        "at": _stamp(),
    })
    attempt.heal = heal
    attempt.save(update_fields=["heal", "updated_at"])
    record = dict(heal)
    record["run_id"] = attempt.run_id
    record["node_key"] = attempt.node_key
    append_audit(attempt.run, record)
    return heal


class HealError(Exception):
    """自愈执行失败（fail-closed）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 白名单视图
def whitelist_view() -> dict:
    """白名单表（对外可读视图：谁维护、允许什么、禁止什么）。"""
    return {
        "owner": WHITELIST_OWNER,
        "version": "p2-heal-whitelist/1",
        "rules": [r.to_dict() for r in WHITELIST],
        "forbidden": [{"category": k, "label": v, "mode": MODE_HUMAN,
                       "decision_budget_delta": 1}
                      for k, v in sorted(FORBIDDEN_CATEGORIES.items())],
        "invariants": [
            "白名单内自动返工不占用 M6 人工决策预算（不新增 Decision）",
            "白名单外必须升级为人工 Decision",
            "自愈不得改写 Brief / 分镜 / 交付规格，只能替换资产的中间表示",
            "每次自愈留审计日志（attempt.heal + heal_log.jsonl，可导出）",
        ],
        "allowed_patch_keys": sorted(ALLOWED_PATCH_KEYS),
        "forbidden_patch_keys": sorted(FORBIDDEN_PATCH_KEYS),
    }
