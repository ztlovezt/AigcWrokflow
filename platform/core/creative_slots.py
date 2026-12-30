"""N7 brief → 创作槽位转换器 + 覆盖报告（P3 · agent B）。

**为什么有损**：brief（`video_generation_brief.schema.json`）只描述「每镜是什么」，
不描述「真实片子怎么拍的」。它没有运镜、没有真实切点、没有声音分轨、没有交付规格。
把 brief 当成可执行方案直接用 = 把没写的东西当成写过。

**口径（v3 §7.2 铁律 5 / §8.5）**：
  · brief ↔ content_map 是**单向有损**转换，不是等价；
  · 转换结果必须**有损可见**：`lossy: true` + `coverage` 数值 + `missing` 清单；
  · **禁止臆造**：brief 里没有的信息一律进 `missing`，不填占位值。

**模块是纯 Python**（不依赖 Django），因此可以被 `_tools` / CLI / 测试直接调用。
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

#: 转换器版本（写进 ExecutionPlan 的 `brief_transformer_version`）。
#: 改动槽位抽取规则或覆盖目录 → 必须升版本（否则旧 plan 里的版本号会撒谎）。
TRANSFORMER_VERSION = "p3-brief-transform/1"

#: 报告 schema（ExecutionPlan 的 `brief_transform_report_sha256` 指向它的哈希）。
REPORT_SCHEMA = "video/brief-transform-report/1"

#: 槽位层与 `content_map` 槽位层**同构**的键（`out/content_map.yaml` /
#: `_tools/remake/content_abstraction.py`）。本模块产出的 `slots` 用同一套键，
#: 下游（提示词 / 资产绑定）不必再翻译一次。
CONTENT_MAP_SLOT_KEYS = ("subject", "wardrobe", "props", "setting", "palette",
                         "time_of_day", "text_overlay", "audio_motif")

#: brief 额外带来的槽位（content_map 没有、但复刻必需）。
BRIEF_ONLY_SLOT_KEYS = ("narrative_beats", "cta_or_end_frame", "original_risk",
                        "action", "dialogue", "shot_size")

#: 本 brief schema 里 `shots[]` 允许出现的字段（用于「不可从 brief 得到」的判定）。
BRIEF_SHOT_FIELDS = ("shot_id", "timecode", "visual", "action", "narrative_function",
                     "emotional_function", "variable_slot", "reuse_type", "original_risk")

# ---------------------------------------------------------------------------
# 变量槽分组 → 槽位的分类规则（**按顺序**匹配，先命中先算）
#
# 每条规则都带 id，报告里逐条留痕（可审计：为什么这条变量进了这个槽位）。
# 未命中任何规则的分组 → `unclassified_groups` → 计入 `dropped`（**有损可见**，
# 不许悄悄塞进某个槽位）。
# ---------------------------------------------------------------------------
CLASSIFY_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("text_overlay", "字幕/文字叠加",
     ("字幕", "文字", "文案", "水印")),
    ("subject", "主体（人物/角色/关系）",
     ("人物", "角色", "对象", "受话者", "学姐", "后辈", "搭档", "新人", "法师")),
    ("setting", "场景与背景",
     ("场景", "地点", "背景", "材质", "走廊", "室内", "室外", "教室", "城堡",
      "大厅", "庭院", "书房", "拱门", "窗框", "花墙")),
    ("wardrobe", "服装与外观",
     ("服装", "造型", "校服", "披风", "礼服", "裙", "发色", "眼镜", "发型")),
    ("shot_size", "景别",
     ("景别", "构图")),
    ("dialogue", "台词",
     ("台词", "旁白", "回应", "挑衅", "告白")),
    ("action", "动作",
     ("动作", "站位", "指向", "伸手", "凝望", "俯身", "搭肩", "表情", "反应", "设计")),
    ("props", "道具",
     ("魔杖", "道具", "礼物", "花束")),
)

#: 景别关键词（从 `visual` 前缀抽，如「中近景：」「特写：」）。
SHOT_SIZE_WORDS = ("大特写", "特写", "近景", "中近景", "中景", "全景", "远景")


class BriefTransformError(Exception):
    """brief 结构不合法（转换器 fail-closed，不做静默降级）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 小工具
def canonical_hash(obj: Any) -> str:
    """规范化哈希（键排序、无多余空白、非 ASCII 原样保留）。

    与 `core.schema_loader.canonical_hash` 同语义，但**不排除任何字段**
    ——这里没有自指字段（哈希是 brief 自身的哈希，不是对象的哈希）。
    """
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_sha256(path) -> str:
    """文件全量 SHA256（用于 brief 原文的 `source_brief_sha256`）。"""
    import pathlib
    p = pathlib.Path(path)
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _text(value: Any) -> str:
    return (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value))


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, dict, set)):
        return len(value) == 0
    return False


# ----------------------------------------------------------------- 变量槽解析
def split_variable_groups(text: str) -> list[str]:
    """把 `variable_slot` 拆成分组。

    brief 的写法是 `标签（候选1/候选2） + 标签 + …`。分隔符固定为 ` + `
    （真实样本 8 镜全部如此；解析不出候选就整组保留，不臆造）。
    """
    raw = _text(text)
    if not raw:
        return []
    parts = [p.strip() for p in re.split(r"\s*\+\s*", raw) if p.strip()]
    return parts


def parse_group(group: str) -> dict:
    """拆出「标签 + 候选列表」。"""
    g = _text(group)
    m = re.match(r"^(?P<label>[^（(]+)[（(](?P<cands>[^）)]*)[）)]\s*$", g)
    if not m:
        return {"label": g, "candidates": [], "raw": g}
    label = m.group("label").strip()
    cands = [c.strip() for c in re.split(r"[/／、,，]", m.group("cands")) if c.strip()]
    return {"label": label, "candidates": cands, "raw": g}


def classify_group(label: str) -> tuple[str, str]:
    """按规则把分组归到槽位。返回 (slot, rule_id)；未命中返回 ("", "")。"""
    for slot, rule_id, keywords in CLASSIFY_RULES:
        for kw in keywords:
            if kw in label:
                return slot, rule_id
    return "", ""


def _extract_shot_size(shot: dict) -> str:
    """景别：先看 `visual` 前缀（中近景：/特写：），再看变量槽里的「景别（…）」。"""
    visual = _text(shot.get("visual"))
    for word in SHOT_SIZE_WORDS:
        if visual.startswith(word):
            return word
    for group in split_variable_groups(_text(shot.get("variable_slot"))):
        parsed = parse_group(group)
        if "景别" in parsed["label"] or "构图" in parsed["label"]:
            if parsed["candidates"]:
                return parsed["candidates"][0]
            return parsed["label"]
    return ""


# --------------------------------------------------------------------- 槽位构造
def _slot(value: Any, evidence: list, *, needs_review: bool = False,
          replaceable: bool = True, value_original: Any = None) -> dict:
    """与 content_map 槽位层同构的一条槽位记录。"""
    return {
        "value": value,
        "value_original": value if value_original is None else value_original,
        "evidence": list(evidence),
        "replaceable": replaceable,
        "needs_review": needs_review,
    }


def build_slots(brief: dict) -> tuple[dict, list]:
    """把 brief 翻译成创作槽位。返回 (slots, unclassified_groups)。

    **只取自 brief**：没有的就不给值（空串 / 空 list），并在覆盖报告里记 missing。
    """
    shots = brief.get("shots") or []
    grouped: dict[str, list] = {rule[0]: [] for rule in CLASSIFY_RULES}
    unclassified: list = []

    for shot in shots:
        sid = _text(shot.get("shot_id")) or "?"
        for group in split_variable_groups(_text(shot.get("variable_slot"))):
            parsed = parse_group(group)
            slot, rule_id = classify_group(parsed["label"])
            if not slot:
                unclassified.append({
                    "shot_id": sid, "raw": parsed["raw"], "label": parsed["label"],
                    "candidates": parsed["candidates"],
                    "why": "该变量分组未命中任何槽位分类规则（不臆造归属）",
                })
                continue
            grouped[slot].append({
                "shot_id": sid,
                "label": parsed["label"],
                "candidates": parsed["candidates"],
                "rule": rule_id,
                "raw": parsed["raw"],
            })

    def _collect(slot: str) -> tuple[list, list]:
        rows = grouped.get(slot) or []
        value = [{"label": r["label"], "candidates": r["candidates"], "shot_id": r["shot_id"]}
                 for r in rows]
        evidence = ["%s：%s" % (r["shot_id"], r["raw"]) for r in rows]
        return value, evidence

    slots: dict = {}

    # —— 与 content_map 同名的 8 个槽位 ——
    subj_v, subj_e = _collect("subject")
    slots["subject"] = _slot(subj_v, subj_e, needs_review=bool(subj_v))
    w_v, w_e = _collect("wardrobe")
    slots["wardrobe"] = _slot(w_v, w_e, needs_review=bool(w_v))
    p_v, p_e = _collect("props")
    slots["props"] = _slot(p_v, p_e)
    st_v, st_e = _collect("setting")
    slots["setting"] = _slot(st_v, st_e, needs_review=bool(st_v))
    # 色彩 / 时间 / 音频：brief 没有这些字段 → 空值 + needs_review（不臆造）
    slots["palette"] = _slot("", [], needs_review=True)
    slots["time_of_day"] = _slot("", [], needs_review=True)
    slots["audio_motif"] = _slot("", [], needs_review=True)
    to_v, to_e = _collect("text_overlay")
    slots["text_overlay"] = _slot(to_v, to_e, needs_review=bool(to_v))

    # —— brief 专属槽位 ——
    beats = [{
        "shot_id": _text(s.get("shot_id")),
        "timecode": _text(s.get("timecode")),
        "narrative_function": _text(s.get("narrative_function")),
        "emotional_function": _text(s.get("emotional_function")),
        "visual": _text(s.get("visual")),
        "action": _text(s.get("action")),
        "shot_size": _extract_shot_size(s),
    } for s in shots]
    slots["narrative_beats"] = _slot(
        beats, ["%s %s %s" % (b["shot_id"], b["timecode"], b["narrative_function"])
                for b in beats])

    last = shots[-1] if shots else {}
    last_groups = [parse_group(g) for g in split_variable_groups(_text(last.get("variable_slot")))]
    cta = {
        "shot_id": _text(last.get("shot_id")),
        "timecode": _text(last.get("timecode")),
        "narrative_function": _text(last.get("narrative_function")),
        "visual": _text(last.get("visual")),
        "action": _text(last.get("action")),
        "emotional_function": _text(last.get("emotional_function")),
        "variable_groups": [g["raw"] for g in last_groups],
        "end_frame_answer_given": False,
        "hold_duration_given": False,
    }
    cta_evidence = ["%s %s：%s" % (cta["shot_id"], cta["timecode"], cta["visual"])]
    slots["cta_or_end_frame"] = _slot(cta, cta_evidence, needs_review=True)

    act_v, act_e = _collect("action")
    slots["action"] = _slot(act_v, act_e)
    dlg_v, dlg_e = _collect("dialogue")
    slots["dialogue"] = _slot(dlg_v, dlg_e, needs_review=bool(dlg_v))

    sizes = [{"shot_id": _text(s.get("shot_id")), "shot_size": _extract_shot_size(s)}
             for s in shots]
    slots["shot_size"] = _slot(
        [x for x in sizes if x["shot_size"]],
        ["%s：%s" % (x["shot_id"], x["shot_size"]) for x in sizes if x["shot_size"]])

    risk = risk_summary(brief)
    slots["original_risk"] = _slot(
        risk, ["%d/%d 镜 original_risk=高；%d 镜 reuse_type=必须改写"
               % (risk["high_risk_shot_count"], risk["shot_count"],
                  risk["must_rewrite_shot_count"])])

    return slots, unclassified


def risk_summary(brief: dict) -> dict:
    """高风险 / 必须改写镜次统计（与 `core.original_risk.assess` 同口径）。"""
    shots = brief.get("shots") or []
    high = [s for s in shots if _text(s.get("original_risk")) == "高"]
    must = [s for s in shots if _text(s.get("reuse_type")) == "必须改写"]
    levels = [_text(s.get("original_risk")) for s in shots if _text(s.get("original_risk"))]
    level = "高" if "高" in levels else ("中" if "中" in levels else ("低" if levels else ""))
    return {
        "level": level,
        "shot_count": len(shots),
        "high_risk_shot_count": len(high),
        "must_rewrite_shot_count": len(must),
        "high_risk_shot_ids": [_text(s.get("shot_id")) for s in high],
        "must_rewrite_shot_ids": [_text(s.get("shot_id")) for s in must],
        "per_shot": [{"shot_id": _text(s.get("shot_id")),
                      "original_risk": _text(s.get("original_risk")),
                      "reuse_type": _text(s.get("reuse_type"))} for s in shots],
    }


# ----------------------------------------------------------------- 覆盖目录
#: 覆盖目录：**复刻一条片子真正需要的东西**，逐项对照 brief。
#: 每项一个 derive 函数 → ("adopted"|"partial"|"dropped"|"not_derivable", detail, evidence)
#:   adopted       —— brief 里明确有，且被转换器采用
#:   partial       —— brief 里有一部分（如只给候选不给台本），转换器只取到这部分
#:   dropped       —— brief **有这个字段但内容是空的**（信息在 brief 阶段就丢了）
#:   not_derivable —— brief schema **根本没有这个字段**（不可从 brief 得到）
TARGET_CATALOG: tuple[tuple[str, str, Callable[[dict, dict], tuple[str, str, list]]], ...] = (
    ("source_identity", "来源身份（report_id / 标题 / 源链接）",
     lambda b, s: ("adopted", "取自 brief.source",
                   [b.get("source", {}).get("report_id", "")] if b.get("source") else [])),
    ("source_metrics", "平台指标（时长 / 点赞 / 收藏 / 评论）",
     lambda b, s: ("dropped", "brief.source 里这些字段全是空串", [])
     if all(_is_blank((b.get("source") or {}).get(k))
            for k in ("duration", "likes", "favorites", "comments"))
     else ("adopted", "brief.source 已填", [])),
    ("shot_count", "镜次数",
     lambda b, s: ("adopted", "%d 镜" % len(b.get("shots") or []), [])),
    ("shot_timecode", "镜次时间码",
     lambda b, s: ("adopted" if all(_text(x.get("timecode")) for x in b.get("shots") or [])
                   else "partial", "每镜一个 timecode 区间（秒级）", [])),
    ("shot_visual", "镜次画面描述",
     lambda b, s: ("adopted" if all(_text(x.get("visual")) for x in b.get("shots") or [])
                   else "partial", "visual 字段逐镜有值", [])),
    ("shot_action", "镜次动作",
     lambda b, s: ("adopted" if all(_text(x.get("action")) for x in b.get("shots") or [])
                   else "partial", "action 字段逐镜有值", [])),
    ("shot_narrative_function", "叙事功能",
     lambda b, s: ("adopted", "narrative_function 逐镜有值", [])),
    ("shot_emotional_function", "情绪功能",
     lambda b, s: ("adopted" if all(_text(x.get("emotional_function"))
                                   for x in b.get("shots") or [])
                   else "partial", "emotional_function 逐镜有值", [])),
    ("variable_slot_candidates", "可替换变量候选",
     lambda b, s: ("adopted" if any(_text(x.get("variable_slot"))
                                   for x in b.get("shots") or [])
                   else "partial", "variable_slot 逐镜有值（候选集，非定稿）", [])),
    ("reuse_type", "复用判定（可复用结构 / 必须改写）",
     lambda b, s: ("adopted", "reuse_type 逐镜有值", [])),
    ("original_risk", "原创风险等级",
     lambda b, s: ("adopted", "original_risk 逐镜有值", [])),
    ("slot_subject", "主体槽位",
     lambda b, s: ("adopted" if s["subject"]["value"] else "partial",
                   "由 variable_slot 的主体类分组抽取（候选集）",
                   s["subject"]["evidence"])),
    ("slot_wardrobe", "服装槽位",
     lambda b, s: ("adopted" if s["wardrobe"]["value"] else "partial",
                   "由 variable_slot 的服装类分组抽取（候选集）",
                   s["wardrobe"]["evidence"])),
    ("slot_setting", "场景槽位",
     lambda b, s: ("adopted" if s["setting"]["value"] else "partial",
                   "由 variable_slot 的场景类分组抽取（候选集）",
                   s["setting"]["evidence"])),
    ("slot_props", "道具槽位",
     lambda b, s: ("adopted" if s["props"]["value"] else "partial",
                   "由 variable_slot 的道具类分组抽取（候选集）",
                   s["props"]["evidence"])),
    ("slot_action", "动作槽位",
     lambda b, s: ("adopted" if s["action"]["value"] else "partial",
                   "由 variable_slot 的动作类分组抽取（候选集）",
                   s["action"]["evidence"])),
    ("slot_shot_size", "景别槽位",
     lambda b, s: ("adopted" if s["shot_size"]["value"] else "partial",
                   "由 visual 前缀 + variable_slot 的景别分组抽取", [])),
    ("slot_dialogue", "台词槽位",
     lambda b, s: ("partial", "只有**候选台词**（如「那就别再问了/换种表达」），"
                   "没有逐句台本、说话人标注与时间轴", s["dialogue"]["evidence"])
     if s["dialogue"]["value"] else ("not_derivable", "brief 无台词字段", [])),
    ("slot_text_overlay", "字幕 / 文字叠加槽位",
     lambda b, s: ("partial", "只有字幕语言/样式候选（中英双语/单语），"
                   "没有字幕文案与时间轴", s["text_overlay"]["evidence"])
     if s["text_overlay"]["value"] else ("not_derivable", "brief 无字幕字段", [])),
    ("narrative_beats", "叙事节拍（逐镜）",
     lambda b, s: ("adopted", "由 shots[] 逐镜组装", [])),
    ("cta_or_end_frame", "收尾画面 / CTA",
     lambda b, s: ("partial", "收尾镜有画面与动作描述，但"
                   "「定格答案」的具体答案与停留时长未给出（brief 里是待定变量）", [])
     if b.get("shots") else ("not_derivable", "brief 无镜次", [])),
    ("summary", "全片概述",
     lambda b, s: ("dropped", "brief.summary 是空串", [])
     if _is_blank(b.get("summary")) else ("adopted", "brief.summary 有值", [])),
    ("ai_blueprint_core_formula", "AI 蓝图 · 核心公式",
     lambda b, s: ("dropped", "ai_blueprint.core_formula 是空串", [])
     if _is_blank((b.get("ai_blueprint") or {}).get("core_formula"))
     else ("adopted", "ai_blueprint.core_formula 有值", [])),
    ("ai_blueprint_prompt", "AI 蓝图 · 六段式提示词",
     lambda b, s: ("dropped", "ai_blueprint.prompt 是空串", [])
     if _is_blank((b.get("ai_blueprint") or {}).get("prompt"))
     else ("adopted", "ai_blueprint.prompt 有值", [])),
    ("ai_blueprint_originality_guard", "AI 蓝图 · 原创性护栏（改写证据）",
     lambda b, s: ("dropped", "ai_blueprint.originality_guard 是空串 → 无改写证据", [])
     if _is_blank((b.get("ai_blueprint") or {}).get("originality_guard"))
     else ("adopted", "ai_blueprint.originality_guard 有值", [])),
    ("production_shots", "生产单元划分",
     lambda b, s: ("dropped", "production_shots 是空数组", [])
     if _is_blank(b.get("production_shots")) else ("adopted", "production_shots 有值", [])),
    ("slot_audio_motif", "音频母题（BGM / 音效）",
     lambda b, s: ("not_derivable",
                   "brief schema 没有音频字段（shots[] 只定义 %s）" % "、".join(BRIEF_SHOT_FIELDS), [])),
    ("slot_palette", "色彩",
     lambda b, s: ("not_derivable", "brief schema 没有色彩字段", [])),
    ("slot_time_of_day", "时间 / 光线条件",
     lambda b, s: ("not_derivable", "brief schema 没有时间与光线字段", [])),
    ("form_camera_move", "形式层 · 真实运镜",
     lambda b, s: ("not_derivable",
                   "brief 只有静态画面描述，没有运镜（推/拉/摇/移/跟/环绕）", [])),
    ("per_shot_camera", "逐镜机位与构图",
     lambda b, s: ("not_derivable", "brief 没有机位字段（只有景别）", [])),
    ("form_light", "形式层 · 光线",
     lambda b, s: ("not_derivable", "brief 没有光线描述", [])),
    ("cut_points_exact", "真实切点",
     lambda b, s: ("not_derivable",
                   "brief 的 timecode 是**区间**（如 00:00-00:02），不是实测切点；"
                   "真实切点须由拆解产物（rea-video / VLM）给出", [])),
    ("shot_boundaries_exact", "精确镜次边界",
     lambda b, s: ("partial", "timecode 给出秒级区间，边界粒度不足以直接当切点用", [])),
    ("audio_tracks", "声音分轨（人声 / 环境 / 音乐）",
     lambda b, s: ("not_derivable", "brief schema 没有声音字段", [])),
    ("subtitle_timeline", "字幕时间轴",
     lambda b, s: ("not_derivable", "brief 没有字幕文案与时间轴", [])),
    ("music_cue", "音乐卡点",
     lambda b, s: ("not_derivable", "brief 没有 BPM / 卡点信息", [])),
    ("delivery_spec", "交付规格（分辨率 / fps / 画幅）",
     lambda b, s: ("not_derivable", "brief 没有交付规格（属 constraints.yaml / Run.params）", [])),
    ("reference_images", "定妆参考图",
     lambda b, s: ("not_derivable", "brief 没有参考图（属资产登记 Asset）", [])),
)

#: 覆盖权重：adopted=1.0，partial=0.5，dropped / not_derivable = 0.0
STATUS_WEIGHT = {"adopted": 1.0, "partial": 0.5, "dropped": 0.0, "not_derivable": 0.0}

#: 各类缺失项的「怎么补」说明（有出处就说出处）。
HOW_TO_GET = {
    "slot_audio_motif": "从拆解产物取：rea-video 的 `sound_sources`（music / ambience / sfx）",
    "slot_palette": "从拆解产物的 VLM 描述 + content_map 槽位层取",
    "slot_time_of_day": "从拆解产物的 form 层（light / style）取",
    "form_camera_move": "从拆解产物的 form 层 `camera_move` 取（`_tools/remake/content_abstraction.py`）",
    "per_shot_camera": "从拆解产物的 form 层取",
    "form_light": "从拆解产物的 form 层 `light` 取",
    "cut_points_exact": "从拆解产物（rea-video 逐镜 start/end）或质检实测切点取",
    "shot_boundaries_exact": "从拆解产物逐镜 start/end 取",
    "audio_tracks": "从拆解产物的 `sound_sources` 取，或用音频分离（demucs）后人工分轨",
    "subtitle_timeline": "从拆解产物的 `packaging.text_cues` 取",
    "music_cue": "从音频分析（BPM / onset）取",
    "delivery_spec": "从 `config/constraints.yaml` 的 delivery 段 + Run.params 取",
    "reference_images": "从资产登记（Asset）取，需人工审图后绑定 asset_id",
    "slot_dialogue": "补逐句台本（说话人 + 台词 + 时间点）到 brief 或拆解产物",
    "slot_text_overlay": "补字幕文案与时间轴到 brief 或拆解产物",
    "cta_or_end_frame": "补「定格答案」的具体内容与停留时长",
    "source_metrics": "从采集端（MediaCrawler / 平台 API）补来源指标",
    "summary": "人工补写全片概述（或由 LLM 生成后人工确认）",
    "ai_blueprint_core_formula": "人工写核心公式（内容母题 + 钩子 + 变体轴）",
    "ai_blueprint_prompt": "由 content_map + 槽位生成六段式提示词",
    "ai_blueprint_originality_guard": "人工写必须改写项清单 + 逐镜 swaps（见 core.original_risk）",
    "production_shots": "由约束求解器产出（`_tools/remake/constraint_solver.py`）",
}

#: 各类缺失项的「不补会怎样」。
IMPACT = {
    "slot_audio_motif": "提示词的整体声景与非叙事音乐两段无法按原片写（只能给通用占位）",
    "slot_palette": "画面色彩基调不可控，可能与原片风格脱节",
    "slot_time_of_day": "光线条件不可控",
    "form_camera_move": "运镜不可控（本地链路本就无首帧继承，运镜更不能指望）",
    "per_shot_camera": "构图不可控",
    "form_light": "明暗关系不可控",
    "cut_points_exact": "不能按提示词时间对齐剪辑；须按实测切点重对轴（提前 0.35–0.40s）",
    "shot_boundaries_exact": "镜次边界只能取整秒，拼接时可能错位",
    "audio_tracks": "无法做「原声 / 生成 / 替换 / 混音」四态选择（plan.audio_mode 只能瞎填）",
    "subtitle_timeline": "字幕轨缺失",
    "music_cue": "无法卡点",
    "delivery_spec": "分辨率 / fps / 画幅只能另取来源，两处可能打架",
    "reference_images": "没有定妆图 → 资产就绪闸门（槽位绑 asset_id）必然空转",
    "slot_dialogue": "台词只能给候选，不能排成台本",
    "slot_text_overlay": "字幕只能给语言/样式，文字内容缺失",
    "cta_or_end_frame": "收尾「答案」不可控（留存设计的关键动作缺失）",
    "source_metrics": "无法判断原片是否值得复刻",
    "summary": "全片概述缺失，人工复核时没有上下文",
    "ai_blueprint_core_formula": "没有内容母题 → 换内容重演变成逐镜硬编",
    "ai_blueprint_prompt": "没有提示词 → R4 无法定稿",
    "ai_blueprint_originality_guard": "**没有改写证据 → 原创风险闸直接 BLOCKED（不能生成）**",
    "production_shots": "单元划分未在 brief 层定稿（由求解器在 R2 产出）",
}


# --------------------------------------------------------------------- 转换器
def transform(brief: dict) -> dict:
    """brief → `{"slots": ..., "report": ...}`。

    **有损可见**：report 里一定带 `lossy: true` 与 `coverage` 数值。
    """
    if not isinstance(brief, dict):
        raise BriefTransformError("brief_not_object", "brief 必须是对象")
    shots = brief.get("shots")
    if not isinstance(shots, list) or not shots:
        raise BriefTransformError("brief_no_shots", "brief.shots 为空或不是数组")

    slots, unclassified = build_slots(brief)
    fields = []
    weights = 0.0
    counts = {"adopted": 0, "partial": 0, "dropped": 0, "not_derivable": 0}
    for fid, title, derive in TARGET_CATALOG:
        status, detail, evidence = derive(brief, slots)
        counts[status] = counts.get(status, 0) + 1
        weights += STATUS_WEIGHT[status]
        fields.append({"field": fid, "title": title, "status": status,
                       "detail": detail, "evidence": list(evidence)[:6]})

    total = len(TARGET_CATALOG)
    coverage = round(weights / total, 4) if total else 0.0

    missing = [{
        "field": f["field"], "title": f["title"], "status": f["status"],
        "why": f["detail"],
        "impact": IMPACT.get(f["field"], ""),
        "how_to_get": HOW_TO_GET.get(f["field"], ""),
    } for f in fields if f["status"] != "adopted"]

    dropped = [{
        "field": f["field"], "title": f["title"], "status": f["status"],
        "why": f["detail"],
    } for f in fields if f["status"] in ("dropped", "not_derivable")]

    report = {
        "schema": REPORT_SCHEMA,
        "transformer_version": TRANSFORMER_VERSION,
        "source_brief_sha256": canonical_hash(brief),
        "lossy": True,
        "direction": "brief -> content_map（单向有损）",
        "coverage": coverage,
        "coverage_detail": {
            "total_fields": total,
            "adopted": counts["adopted"],
            "partial": counts["partial"],
            "dropped": counts["dropped"],
            "not_derivable": counts["not_derivable"],
            "weighting": "adopted=1.0 / partial=0.5 / dropped=0 / not_derivable=0",
            "ratios": {
                "adopted": round(counts["adopted"] / total, 4),
                "partial": round(counts["partial"] / total, 4),
                "dropped": round(counts["dropped"] / total, 4),
                "not_derivable": round(counts["not_derivable"] / total, 4),
            },
        },
        "fields": fields,
        "missing": missing,
        "dropped": dropped,
        "unclassified_variable_groups": unclassified,
        "shot_count": len(shots),
        "warnings": _warnings(brief, slots, unclassified, counts),
        "note": "brief ↔ content_map 是**单向有损**转换；本报告的 missing 清单里"
                "每一项都不可从 brief 得到，不得用占位值填充。",
    }
    return {"slots": slots, "report": report}


def _warnings(brief: dict, slots: dict, unclassified: list, counts: dict) -> list:
    out = []
    if counts["not_derivable"] or counts["dropped"]:
        out.append("有损转换：%d 项不可从 brief 得到、%d 项在 brief 里就是空的"
                   % (counts["not_derivable"], counts["dropped"]))
    if unclassified:
        out.append("%d 个变量分组未命中槽位规则，已计入 dropped（不臆造归属）"
                   % len(unclassified))
    risk = slots["original_risk"]["value"]
    if risk.get("high_risk_shot_count"):
        out.append("%d 镜 original_risk=高、%d 镜 reuse_type=必须改写 → "
                   "必须走原创风险闸（core.original_risk）"
                   % (risk["high_risk_shot_count"], risk["must_rewrite_shot_count"]))
    if not (brief.get("ai_blueprint") or {}).get("originality_guard"):
        out.append("ai_blueprint.originality_guard 为空 → 无改写证据 → 高风险 brief 必须 BLOCKED")
    return out


# ------------------------------------------------- ExecutionPlan 三个字段的写入
def attach_to_plan(plan: dict, result: dict, *, brief_path: str = "",
                   brief_sha256: str = "") -> dict:
    """把转换结果写进 ExecutionPlan 的三个字段。

    - `source_brief_sha256`：brief 原文的哈希（**文件哈希**优先，其次内容哈希）；
    - `brief_transformer_version`：转换器版本；
    - `brief_transform_report_sha256`：覆盖报告的规范化哈希。

    返回**新 dict**（不改原对象）；`plan_sha256` 需由调用方重算
    （改了内容就必须重算，否则冻结闸会报 plan_hash_mismatch）。
    """
    report = result.get("report") or {}
    out = dict(plan)
    out["source_brief_sha256"] = (brief_sha256
                                  or report.get("source_brief_sha256")
                                  or None)
    out["brief_transformer_version"] = report.get("transformer_version") or TRANSFORMER_VERSION
    out["brief_transform_report_sha256"] = canonical_hash(report)
    # 有损可见：报告本体也挂进 plan（schema 允许 additionalProperties）
    out["brief_transform"] = {
        "lossy": True,
        "coverage": report.get("coverage"),
        "missing_count": len(report.get("missing") or []),
        "report_sha256": out["brief_transform_report_sha256"],
        "brief_path": brief_path,
        "transformer_version": out["brief_transformer_version"],
        # **创作语义映射本体**（N7 brief → 创作槽位）：
        # 此前 plan 只挂汇总数字，映射内容没进去 → 「R4 产出创作语义映射」这件事
        # 在产物里看不到（用户实测发现）。这里把**槽位清单**与**缺失项清单**一并写入，
        # 让 plan 自带「brief 映射成了什么、缺了什么」这一事实。
        "slots": {
            k: {
                "value": (v or {}).get("value"),
                "evidence": (v or {}).get("evidence"),
                "needs_review": bool((v or {}).get("needs_review")),
                "source": "n7_brief",
            } for k, v in (result.get("slots") or {}).items()
        },
        "missing": report.get("missing") or [],
        "coverage_detail": report.get("coverage_detail") or {},
        "dropped": report.get("dropped") or [],
        "warnings": report.get("warnings") or [],
    }
    return out


def brief_plan_fields(brief: dict, *, brief_path: str = "",
                       brief_sha256: str = "") -> dict:
    """**R2 / R4 一行接入用**：只返回要写进 ExecutionPlan 的那几个字段。

    ```
    from . import creative_slots, original_risk
    fields = creative_slots.brief_plan_fields(brief, brief_path=rel,
                                               brief_sha256=sha)
    plan.update(fields)
    unresolved.extend(original_risk.unresolved_items(brief))
    ```

    返回的键：`source_brief_sha256` / `brief_transformer_version` /
    `brief_transform_report_sha256` / `brief_transform`（有损可见）。
    """
    result = transform(brief)
    full = attach_to_plan({}, result, brief_path=brief_path,
                          brief_sha256=brief_sha256)
    return {k: full[k] for k in ("source_brief_sha256", "brief_transformer_version",
                                 "brief_transform_report_sha256", "brief_transform")}


# ===========================================================================
# P4 · 通用提示词改造（**追加**：不改既有转换规则、不改既有字段语义）
#
# 目标（落实清单 ③）：
#   brief 的槽位值是**结构化对象**（{"label": "对峙人物", "candidates": [...]}），
#   而 H3 提示词必须**全英文**。这里补上「结构化 brief 槽位 → 英文提示词短语」
#   的归一能力，并给出「生成用槽位（prompt_slots）」的合并规则：
#
#   · brief 槽位**有可用内容** → 用 brief 的（source=brief_transform）；
#   · brief 槽位**缺失 / 是占位 / 翻不出英文** → 回落 content_map 的事实值
#     （source=content_map, fallback=True）；
#   · **绝不**因为 brief 缺失就产出占位内容。
#
# 合并结果与出处都写进 plan（`prompt_slots` / `prompt_slots_source` /
# `prompt_slots_provenance`），使「这次提示词用的是 brief 的槽位还是原片的槽位」
# **可追溯**。
# ===========================================================================

#: 进入提示词的槽位（与 `remake_views.PROMPT_SLOTS` 同口径）。
PROMPT_SLOT_KEYS = ("subject", "wardrobe", "setting", "palette")

#: 占位值：brief 槽位里出现这些值时视为「没有内容」→ 回落 content_map。
PLACEHOLDER_VALUES = frozenset({
    "", "-", "--", "—", "?", "？", "n/a", "na", "none", "null", "nil", "tbd", "todo",
    "待定", "待确认", "待补", "未知", "无", "（空）", "(空)", "占位", "x", "xx",
})

#: brief 中文词 → 英文短语。**整词命中优先**（下面的表）。
BRIEF_PHRASE_EN_EXACT: dict = {
    # —— 人物类 ——
    "对峙人物": "two characters in confrontation",
    "持杖人物": "the wand-holder",
    "受话者": "the listener",
    "说话者": "the speaker",
    "人物关系": "the relationship between the two characters",
    "人物外观": "the character appearance",
    "告白对象外观": "the appearance of the love interest",
    "主角": "the protagonist",
    "配角": "the supporting character",
    "群体": "the group",
    "路人": "the passer-by",
    "学生": "the student",
    "老师": "the teacher",
    "主播": "the presenter",
    "顾客": "the customer",
    # —— 服装类 ——
    "校服造型": "a school-uniform look",
    "黑袍与金发造型": "a black robe with blonde styling",
    "女巫造型": "a witch look",
    "服装组合": "the outfit combination",
    "校服与披风": "a school uniform with a cloak",
    "礼服外套": "a formal coat",
    "魔杖样式": "the wand style",
    # —— 场景类 ——
    "古堡走廊场景": "an old castle corridor",
    "石质室内场景": "a stone interior",
    "魔法教室场景": "a magic classroom",
    "对峙地点": "the confrontation location",
    "场景材质": "the scene materials",
    "背景拱门造型": "the background archway",
    "城堡大厅": "a castle hall",
    "石质大厅": "a stone hall",
    "欧式书房": "a European-style study",
    "石质拱门": "a stone archway",
    "窗框": "a window frame",
    "花墙": "a flower wall",
    "庭院": "a courtyard",
    # —— 候选值（brief 的 candidate 列表）——
    "金发女法师": "a blonde sorceress",
    "银发女法师": "a silver-haired sorceress",
    "戴眼镜黑发男子": "a black-haired man with glasses",
    "学姐与后辈": "a senior and a junior",
    "搭档与新人": "a partner and a newcomer",
    "发色": "hair colour",
    "发型": "hairstyle",
    "眼镜": "glasses",
    "服装": "the clothing",
    "身份": "identity",
    "魔杖": "a wand",
    "花束": "a bouquet",
    "礼物": "a gift",
}

#: brief 中文词 → 英文短语（**分词兜底**：整词没命中时按最长匹配切分）。
BRIEF_PHRASE_EN_TOKENS: dict = {
    # 人物
    "对峙": "in confrontation", "人物": "characters", "持杖": "wand-holding",
    "受话": "listening", "说话": "speaking", "关系": "relationship",
    "外观": "appearance", "造型": "look", "主角": "the protagonist",
    "配角": "the supporting character", "学生": "the student",
    "老师": "the teacher", "主播": "the presenter", "顾客": "the customer",
    "男子": "man", "女子": "woman", "男性": "man", "女性": "woman",
    "女孩": "girl", "男孩": "boy", "少年": "teenager", "少女": "teenage girl",
    "学姐": "senior", "后辈": "junior", "搭档": "partner", "新人": "newcomer",
    "法师": "mage", "女巫": "witch", "顾客": "the customer",
    # 外观
    "金发": "blonde hair", "银发": "silver hair", "黑发": "black hair",
    "白发": "white hair", "灰发": "grey hair", "棕发": "brown hair",
    "红发": "red hair", "长发": "long hair", "短发": "short hair",
    "发色": "hair colour", "发型": "hairstyle", "眼镜": "glasses",
    "戴": "wearing", "身份": "identity", "年龄": "age",
    # 服装
    "校服": "school uniform", "黑袍": "black robe", "白袍": "white robe",
    "长袍": "long robe", "披风": "cloak", "斗篷": "cloak", "礼服": "formal gown",
    "婚纱": "wedding dress", "制服": "uniform", "西装": "suit",
    "衬衫": "shirt", "连衣裙": "a dress", "长裙": "a long dress",
    "短裙": "a short skirt", "外套": "a coat", "风衣": "a trench coat",
    "服装": "clothing", "组合": "combination", "造型": "look",
    "魔杖": "a wand", "花束": "a bouquet", "礼物": "a gift",
    # 场景
    "古堡": "old castle", "城堡": "castle", "走廊": "corridor",
    "石质": "stone", "大理石": "marble", "木质": "wooden", "室内": "interior",
    "室外": "outdoors", "魔法": "magic", "教室": "classroom", "大厅": "hall",
    "庭院": "courtyard", "书房": "study", "卧室": "bedroom", "厨房": "kitchen",
    "街道": "street", "广场": "plaza", "拱门": "archway", "窗框": "window frame",
    "花墙": "flower wall", "背景": "background", "场景": "scene",
    "地点": "location", "材质": "materials", "环境": "environment",
    # 时间 / 氛围
    "清晨": "early morning", "白天": "daytime", "黄昏": "dusk",
    "夜晚": "night", "雨天": "rainy", "雪天": "snowy",
    "昏暗": "dim", "明亮": "bright", "冷调": "cool-toned", "暖调": "warm-toned",
}

#: 分词兜底表按**长度降序**（最长匹配优先）。
_BRIEF_TOKENS_SORTED = tuple(sorted(BRIEF_PHRASE_EN_TOKENS.items(),
                                    key=lambda kv: (-len(kv[0]), kv[0])))

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def zh_phrase_to_en(text: str) -> str | None:
    """中文短语 → 英文短语。**翻不出就返回 None**（绝不半吊子拼英文）。

    - 整词命中 `BRIEF_PHRASE_EN_EXACT` → 直接返回；
    - 否则按 `BRIEF_PHRASE_EN_TOKENS` 最长匹配切分拼接；
    - 任何一个字翻不出来 → 返回 None（调用方据此回落 content_map）。
    """
    t = (text or "").strip()
    if not t:
        return ""
    if not _CJK_RE.search(t):
        return t
    if t in BRIEF_PHRASE_EN_EXACT:
        return BRIEF_PHRASE_EN_EXACT[t]
    out: list[str] = []
    i = 0
    while i < len(t):
        for zh, en in _BRIEF_TOKENS_SORTED:
            if t.startswith(zh, i):
                out.append(en)
                i += len(zh)
                break
        else:
            return None
    return " ".join(out)


def _brief_entry_phrase(entry: dict) -> str:
    """一条 brief 槽位记录 → 英文短语（label + 候选）。"""
    label = entry.get("label") or ""
    base = zh_phrase_to_en(label) or ""
    cands = []
    for c in (entry.get("candidates") or []):
        if not isinstance(c, str):
            continue
        if c.strip().lower() in PLACEHOLDER_VALUES:
            continue
        en = zh_phrase_to_en(c)
        if en:
            cands.append(en)
    if base and cands:
        return "%s (%s)" % (base, " or ".join(cands))
    return base or ("; ".join(cands))


def brief_slot_to_english(value: Any) -> str:
    """brief 槽位值（结构化对象）→ **英文提示词可用的一段话**。

    返回空串 = 这个槽位翻不出可用英文（调用方应回落到 content_map）。
    """
    if value is None:
        return ""
    if isinstance(value, str):
        if value.strip().lower() in PLACEHOLDER_VALUES:
            return ""
        return zh_phrase_to_en(value) or ""
    if isinstance(value, dict):
        return _brief_entry_phrase(value)
    if isinstance(value, (list, tuple)):
        parts = []
        for item in value:
            if isinstance(item, dict):
                p = _brief_entry_phrase(item)
            elif isinstance(item, str):
                p = (zh_phrase_to_en(item) or "") if item.strip().lower() \
                    not in PLACEHOLDER_VALUES else ""
            else:
                p = ""
            if p:
                parts.append(p)
        return "; ".join(parts)
    return ""


def brief_slot_usable(value: Any) -> bool:
    """brief 槽位**有没有可用内容**（有值且不是占位，且翻得出英文）。"""
    if value is None:
        return False
    if isinstance(value, str):
        if value.strip().lower() in PLACEHOLDER_VALUES:
            return False
        return bool(zh_phrase_to_en(value))
    if isinstance(value, (list, tuple, dict)):
        return bool(brief_slot_to_english(value))
    return False


def merge_prompt_slots(content_map_slots: dict | None,
                       brief_slots: dict | None) -> tuple:
    """合并「生成用槽位」：brief 覆盖 content_map 的同名槽位。

    返回 `(prompt_slots, provenance)`：

    - `prompt_slots`：与 `content_map.slots` **同构**的槽位字典（`value` 是英文），
      每条额外带 `source`（`brief_transform` / `content_map`）与 `fallback`；
    - `provenance`：逐槽位的出处对照（brief 原文 / content_map 原值 / 是否回落）。

    **覆盖规则**（落实清单 ③ 第 3 条）：
      · brief 槽位有可用内容 → 用 brief 的；
      · brief 槽位缺失 / 占位 / 翻不出英文 → 回落 content_map 的事实值，
        并标 `fallback_to_content_map`；
      · **绝不**因为 brief 缺失就产出占位内容（回落的也是 content_map 的真值）。
    """
    cm_slots = content_map_slots or {}
    bf_slots = brief_slots or {}
    prompt_slots: dict = {}
    provenance: dict = {}
    for key in PROMPT_SLOT_KEYS:
        cm_entry = dict(cm_slots.get(key) or {})
        cm_val = cm_entry.get("value")
        bf_entry = dict(bf_slots.get(key) or {})
        bf_val = bf_entry.get("value")
        bf_en = brief_slot_to_english(bf_val) if brief_slot_usable(bf_val) else ""

        if bf_en:
            value, source, fallback, reason = bf_en, "brief_transform", False, ""
        else:
            value, source, fallback = cm_val, "content_map", True
            if not bf_slots:
                reason = "brief_absent"
            elif not bf_val:
                reason = "brief_slot_empty"
            elif bf_val in (None, "", []) or (isinstance(bf_val, str)
                                             and bf_val.strip().lower() in PLACEHOLDER_VALUES):
                reason = "brief_slot_placeholder"
            else:
                reason = "brief_slot_untranslatable"

        entry = {
            "value": value,
            "value_original": bf_val if bf_en else cm_entry.get("value_original", cm_val),
            "evidence": list(bf_entry.get("evidence") or cm_entry.get("evidence") or []),
            "replaceable": True,
            "needs_review": bool(bf_entry.get("needs_review")) if bf_en
            else bool(cm_entry.get("needs_review")),
            "source": source,
            "fallback": fallback,
        }
        if fallback:
            entry["fallback_to_content_map"] = True
            entry["fallback_reason"] = reason
        prompt_slots[key] = entry
        provenance[key] = {
            "source": source,
            "fallback": fallback,
            "fallback_reason": reason if fallback else "",
            "brief_value_present": bool(bf_val),
            "brief_value_en": bf_en,
            "brief_needs_review": bool(bf_entry.get("needs_review")),
            "content_map_value": cm_val,
        }
    return prompt_slots, provenance


def prompt_slots_source(prompt_slots: dict | None,
                        keys: tuple = ("subject", "wardrobe", "setting")) -> str:
    """生成用槽位的总体出处（`brief_transform` / `content_map` / `mixed`）。

    **默认只看「创作槽位」**（subject / wardrobe / setting）——这三个决定「拍什么」，
    是「按 brief 创作」与「照搬原片」的分水岭。
    `palette`（色彩）brief 本来就提供不了（schema 里没有这个字段），
    它回落 content_map 属于**必然**，不算「这次没按 brief 创作」；
    它的逐槽位出处仍然写在 `prompt_slots_provenance` 里，可查。
    """
    srcs = {((prompt_slots or {}).get(k) or {}).get("source") for k in keys}
    srcs.discard(None)
    if not srcs:
        return "content_map"
    if srcs == {"brief_transform"}:
        return "brief_transform"
    if srcs == {"content_map"}:
        return "content_map"
    return "mixed"
