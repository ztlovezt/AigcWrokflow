"""原创风险闸（P3 · agent B）。

**口径（v3 §7.2 铁律 5 / §8.5）**：**高原创风险 brief 未改写不能生成**。

这不是「提示一下」，是**闸门**：没有改写证据 → `blocking=true` →
进 ExecutionPlan 的 `unresolved` → **冻结必被拒**（unresolved 非空即不得冻结）。

**改写证据长什么样**（三件，缺一不可）：
1. `ai_blueprint.originality_guard` 非空（必须改写项清单）；
2. `rewritten_shot_ids` 覆盖该镜（该镜确实被列入改写范围）；
3. 该镜有**具体 swaps**（换成了什么——`from` → `to`），不是一句「已改写」。

证据可以放在 `ai_blueprint.rewritten_shot_ids` / `ai_blueprint.swaps`，
也可以放在 `ai_blueprint.variables` 的同名键下（brief schema 里 `variables` 是
「键为变量名」的自由字典）。两种位置都认，避免同一份事实在两处漂移。

**纯 Python**（不依赖 Django）：可直接被 CLI / 测试 / 节点体调用。
"""
from __future__ import annotations

import json
from typing import Any

#: 闸门版本（进报告，便于追溯口径变更）。
GATE_VERSION = "p3-original-risk/1"

#: 报告 schema。
SCHEMA = "video/original-risk/1"

#: 「必须改写」的两种判定口径（任一命中即需要改写证据）。
RISK_HIGH = "高"
REUSE_MUST_REWRITE = "必须改写"

#: 闸门未通过时的原因码（写进 unresolved / 响应体）。
BLOCK_CODE = "original_risk_not_rewritten"


class OriginalRiskBlocked(Exception):
    """高风险未改写 → 拒绝生成（fail-closed）。"""

    def __init__(self, code: str, detail: str, extra: dict | None = None):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail
        self.extra = extra or {}


# --------------------------------------------------------------------- 小工具
def _text(value: Any) -> str:
    return (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value))


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, str):
        return [v.strip() for v in value.replace("，", ",").split(",") if v.strip()]
    return [value]


def _blueprint(brief: dict) -> dict:
    bp = brief.get("ai_blueprint")
    return bp if isinstance(bp, dict) else {}


def _variables(brief: dict) -> dict:
    v = _blueprint(brief).get("variables")
    return v if isinstance(v, dict) else {}


def _pick(brief: dict, key: str) -> Any:
    """在 `ai_blueprint` 与 `ai_blueprint.variables` 两处取同名键（后者优先）。

    两处都认的理由：brief schema 里 `ai_blueprint.variables` 是「键为变量名」的
    自由字典，而 `originality_guard` 是 `ai_blueprint` 的直属字段——同一批事实
    放在哪儿由填表人决定，闸门不能因为位置不同就失灵。
    """
    for holder in (_blueprint(brief), _variables(brief)):
        if key in holder and holder[key] not in (None, "", [], {}):
            return holder[key]
    return None


# ------------------------------------------------------------- 改写证据抽取
def extract_evidence(brief: dict) -> dict:
    """抽取 brief 里的改写证据。返回结构化结果（不判断通过与否）。"""
    guard = _text(_blueprint(brief).get("originality_guard"))
    rewritten_ids = [str(x) for x in _as_list(_pick(brief, "rewritten_shot_ids"))]

    swaps_raw = _pick(brief, "swaps")
    if swaps_raw is None:
        swaps_raw = _pick(brief, "rewritten_shots")
    swaps_by_shot: dict[str, list] = {}
    for item in _as_list(swaps_raw):
        if isinstance(item, dict):
            sid = _text(item.get("shot_id") or item.get("id"))
            if not sid:
                continue
            swaps_by_shot.setdefault(sid, []).append(item)
        elif isinstance(item, str):
            # "S01: 金发女法师 → 银发女法师" 这类写法
            if ":" in item or "：" in item:
                head, _sep, tail = item.replace("：", ":").partition(":")
                sid = head.strip()
                swaps_by_shot.setdefault(sid, []).append(
                    {"shot_id": sid, "to": tail.strip(), "raw": item})
    return {
        "originality_guard": guard,
        "has_guard": bool(guard),
        "rewritten_shot_ids": rewritten_ids,
        "swaps_by_shot": swaps_by_shot,
    }


def _swap_is_concrete(swap: dict) -> bool:
    """一条 swap 是否「具体」——说了换成什么，而不是只说「改过了」。"""
    to = _text(swap.get("to") or swap.get("replacement") or swap.get("after"))
    if not to:
        return False
    # 「同上」「见上」「已改写」「TBD」这类不算具体
    if to in ("同上", "见上", "已改写", "TBD", "待定", "无", "-"):
        return False
    return True


# --------------------------------------------------------------------- 闸门
def assess(brief: dict) -> dict:
    """评估 brief 的原创风险。返回 `assess(brief) -> {...}`。

    返回结构：
    ```
    {
      "schema": "video/original-risk/1",
      "gate_version": "p3-original-risk/1",
      "level": "高",
      "blocking": true,
      "reasons": [...],
      "required_evidence": [...],
      "shot_stats": {...},
      "evidence": {...},
      "per_shot": [...],
    }
    ```
    """
    if not isinstance(brief, dict):
        raise OriginalRiskBlocked("brief_invalid", "brief 必须是对象")
    shots = brief.get("shots")
    if not isinstance(shots, list) or not shots:
        raise OriginalRiskBlocked("brief_no_shots", "brief.shots 为空或不是数组")

    evidence = extract_evidence(brief)
    guard = evidence["originality_guard"]
    rewritten = set(evidence["rewritten_shot_ids"])

    per_shot = []
    needing = []
    for shot in shots:
        sid = _text(shot.get("shot_id")) or "?"
        risk = _text(shot.get("original_risk"))
        reuse = _text(shot.get("reuse_type"))
        needs = (risk == RISK_HIGH) or (reuse == REUSE_MUST_REWRITE)
        swaps = evidence["swaps_by_shot"].get(sid) or []
        concrete = [s for s in swaps if _swap_is_concrete(s)]
        gaps = []
        if needs:
            if not guard:
                gaps.append("缺 ai_blueprint.originality_guard（必须改写项清单）")
            if sid not in rewritten:
                gaps.append("该镜未列入 rewritten_shot_ids")
            if not concrete:
                gaps.append("该镜没有具体 swaps（说明换成了什么）")
        per_shot.append({
            "shot_id": sid,
            "original_risk": risk,
            "reuse_type": reuse,
            "requires_rewrite": needs,
            "in_rewritten_ids": sid in rewritten,
            "swap_count": len(swaps),
            "concrete_swap_count": len(concrete),
            "swaps": swaps,
            "gaps": gaps,
            "ok": (not needs) or (not gaps),
        })
        if needs:
            needing.append(per_shot[-1])

    levels = [_text(s.get("original_risk")) for s in shots if _text(s.get("original_risk"))]
    level = "高" if "高" in levels else ("中" if "中" in levels else ("低" if levels else ""))

    blocking = any(not row["ok"] for row in needing)
    reasons = []
    required_evidence = []
    for row in needing:
        if row["ok"]:
            continue
        reasons.append({
            "shot_id": row["shot_id"],
            "original_risk": row["original_risk"],
            "reuse_type": row["reuse_type"],
            "detail": "；".join(row["gaps"]),
            "code": BLOCK_CODE,
        })
        required_evidence.append({
            "shot_id": row["shot_id"],
            "needed": row["gaps"],
            "expected_shape": {
                "ai_blueprint.originality_guard": "必须改写项清单（文本）",
                "ai_blueprint.rewritten_shot_ids": ["%s" % row["shot_id"]],
                "ai_blueprint.swaps": [{"shot_id": row["shot_id"],
                                        "from": "原片里的具体元素",
                                        "to": "换成什么（具体到可执行）"}],
            },
        })

    if blocking:
        reasons.insert(0, {
            "shot_id": "",
            "detail": "%d/%d 个镜次需改写但缺改写证据 → 高原创风险 brief 未改写，"
                      "不得生成（v3 §7.2 铁律 5）"
                      % (len(required_evidence), len(needing)),
            "code": BLOCK_CODE,
        })

    return {
        "schema": SCHEMA,
        "gate_version": GATE_VERSION,
        "level": level,
        "blocking": blocking,
        "reasons": reasons,
        "required_evidence": required_evidence,
        "shot_stats": {
            "shot_count": len(shots),
            "high_risk_count": sum(1 for s in shots
                                   if _text(s.get("original_risk")) == RISK_HIGH),
            "must_rewrite_count": sum(1 for s in shots
                                      if _text(s.get("reuse_type")) == REUSE_MUST_REWRITE),
            "shots_requiring_rewrite": len(needing),
            "shots_with_ok_evidence": sum(1 for r in needing if r["ok"]),
        },
        "evidence": {
            "has_originality_guard": evidence["has_guard"],
            "originality_guard": guard,
            "rewritten_shot_ids": evidence["rewritten_shot_ids"],
            "swaps_shot_ids": sorted(evidence["swaps_by_shot"].keys()),
        },
        "per_shot": per_shot,
        "policy": "没有改写证据就不能生成（不是提示一下）；"
                  "本闸门 fail-closed，依赖缺失或证据不全一律 BLOCKED。",
    }


# ---------------------------------------------------------- ExecutionPlan 对接
def draft_rewrite_evidence(brief: dict) -> dict:
    """**候选**改写证据草稿（2026-11-28）——供人工审核修改，**不是**替他编。

    背景：brief 的 `ai_blueprint`（core_formula / variables / prompt /
    originality_guard）在 N7 `fill_card.build_brief()` 里是**硬编码空串**
    （v3 R-8 记录的断点），于是高风险 brief 永远凑不齐改写证据、冻结必被拒。
    人要从零写 8 条 swaps 成本很高；本函数把 brief 里**已有的信息**（每镜的
    `visual` / `variable_slot` / `reuse_type`）结构化成一版**候选**，人只需要
    **审核、修改、确认**——而不是替人做决定。

    返回结构（可直接喂给 `apply_rewrite_evidence`）：
      · `originality_guard`：改写原则草稿（基于每镜 variable_slot 归纳）；
      · `rewritten_shot_ids`：所有需改写镜次的 id；
      · `swaps`：每镜一条 `{shot_id, from, to, note}`——`from` 取原片的
        `visual`/`variable_slot`，`to` **留空待人填**（这是关键：**换人填的
        部分我们不编**）；
      · `requires_human_review: true`：明示这是草稿，必须人工确认。
    """
    if not isinstance(brief, dict):
        raise OriginalRiskBlocked("brief_invalid", "brief 必须是对象")
    shots = brief.get("shots") or []
    needing = [s for s in shots
               if _text(s.get("original_risk")) == RISK_HIGH
               or _text(s.get("reuse_type")) == REUSE_MUST_REWRITE]

    swaps = []
    guard_lines = []
    for s in needing:
        sid = _text(s.get("shot_id")) or "?"
        frm = _text(s.get("variable_slot")) or _text(s.get("visual")) or "（原片元素）"
        swaps.append({
            "shot_id": sid,
            "from": frm,
            "to": "",                      # **留空待人填**——不替他编
            "note": "原片：%s" % (_text(s.get("visual"))[:60] or "（无描述）"),
            "requires_human_review": True,
        })
        guard_lines.append("· %s：%s" % (sid, frm))

    guard = ("必须改写项清单（候选草稿，需人工审核确认）：\n"
             + "\n".join(guard_lines)
             + "\n\n改写原则（候选）：保留叙事功能与情绪节奏，替换具体视觉元素"
               "（人物造型 / 场景 / 道具 / 景别），不得复用原片的可识别独创表达。")

    return {
        "schema": "video/original-risk-evidence-draft/1",
        "requires_human_review": True,
        "note": "这是**候选草稿**：`to` 字段留空待人填；确认后才会被闸门接受。",
        "ai_blueprint": {
            "originality_guard": guard,
            "rewritten_shot_ids": [_text(s.get("shot_id")) or "?" for s in needing],
            "swaps": swaps,
        },
        "shot_count": len(needing),
    }


def apply_rewrite_evidence(brief: dict, evidence: dict) -> dict:
    """把（人工确认过的）改写证据**写回** brief 的 `ai_blueprint`。

    纪律：
      · `swaps[].to` 为空的条目**拒绝写入**（空证据 = 没改写，写进去是伪造）；
      · 写入后返回更新后的 brief（**新 dict**，不改原对象）。
    """
    if not isinstance(brief, dict):
        raise OriginalRiskBlocked("brief_invalid", "brief 必须是对象")
    ab_in = evidence.get("ai_blueprint") or evidence or {}
    swaps = _as_list(ab_in.get("swaps"))
    empty = [s for s in swaps
             if isinstance(s, dict) and not _text(s.get("to"))]
    if empty:
        raise OriginalRiskBlocked(
            "evidence_incomplete",
            "有 %d 条 swap 的 `to`（换成什么）为空——请先填完再提交"
            % len(empty))
    out = dict(brief)
    ab = dict(out.get("ai_blueprint") or {})
    ab["originality_guard"] = _text(ab_in.get("originality_guard"))
    ab["rewritten_shot_ids"] = [str(x) for x in _as_list(ab_in.get("rewritten_shot_ids"))]
    ab["swaps"] = swaps
    out["ai_blueprint"] = ab
    return out


# ---------------------------------------------------------- ExecutionPlan 对接
def unresolved_items(brief: dict) -> list:
    """把闸门结论翻译成 ExecutionPlan 的 `unresolved` 条目（fail-closed）。

    `unresolved` 非空 → 冻结闸 `unresolved_not_empty` → 409（已存在的链）。
    """
    result = assess(brief)
    if not result["blocking"]:
        return []
    items = []
    for req in result["required_evidence"]:
        items.append({
            "code": BLOCK_CODE,
            "severity": "error",
            "detail": "镜次 %s（original_risk=%s / reuse_type=%s）缺改写证据：%s"
                      % (req["shot_id"],
                         next((r.get("original_risk", "") for r in result["reasons"]
                               if r.get("shot_id") == req["shot_id"]), ""),
                         next((r.get("reuse_type", "") for r in result["reasons"]
                               if r.get("shot_id") == req["shot_id"]), ""),
                         "；".join(req["needed"])),
        })
    if not items:
        items.append({"code": BLOCK_CODE, "severity": "error",
                      "detail": "高原创风险 brief 缺改写证据（v3 §7.2 铁律 5）"})
    return items


def assert_generatable(brief: dict) -> dict:
    """高风险未改写 → 抛 `OriginalRiskBlocked`（生成前的最后一道）。"""
    result = assess(brief)
    if result["blocking"]:
        raise OriginalRiskBlocked(
            BLOCK_CODE,
            "高原创风险 brief 未改写，不得生成：%s"
            % "；".join(r.get("detail", "") for r in result["reasons"]),
            {"required_evidence": result["required_evidence"],
             "level": result["level"],
             "shot_stats": result["shot_stats"]})
    return result


def gate_view(brief: dict) -> dict:
    """对外视图（给前端 / 报告用；不写库）。"""
    result = assess(brief)
    return {
        "schema": result["schema"],
        "gate_version": result["gate_version"],
        "level": result["level"],
        "blocking": result["blocking"],
        "reasons": result["reasons"],
        "required_evidence": result["required_evidence"],
        "shot_stats": result["shot_stats"],
        "evidence": result["evidence"],
        "policy": result["policy"],
    }


def summarize(result: dict) -> str:
    """一行摘要（写进 plan / 节点 progress 的 hint）。"""
    stats = result.get("shot_stats") or {}
    if not result.get("blocking"):
        return ("原创风险闸：通过（等级 %s；%d 镜需改写，%d 镜证据齐备）"
                % (result.get("level", ""), stats.get("shots_requiring_rewrite", 0),
                   stats.get("shots_with_ok_evidence", 0)))
    return ("原创风险闸：**BLOCKED**（等级 %s；%d 镜需改写，%d 镜缺证据）——"
            "高原创风险 brief 未改写不得生成"
            % (result.get("level", ""), stats.get("shots_requiring_rewrite", 0),
               stats.get("shots_requiring_rewrite", 0)
               - stats.get("shots_with_ok_evidence", 0)))


def dumps(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, sort_keys=True)
