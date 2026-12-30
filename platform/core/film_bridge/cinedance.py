"""**S09 CINEDANCE 镜头与视频提示词**（洋子工业级口径）。

== 为什么单独成模块 ==
洋子的 S09 不是「一个阶段写一稿」，而是**一个阶段内的四个内部门禁**
（见洋子 ``film-cinedance/SKILL.md``）：

1. **档位与增强门** —— 合作档位 + 打戏/大招专项（用户决定，不默认全开）；
2. **拍法/镜头/生成单元确认门** —— 产出六份草稿（导演方案 / 镜头清单 / 生成单元 /
   场景空间图 / 连续性台账 / 场次时长），**模型未确认时单元只能是候选**；
3. **素材职责与质检门** —— reference-map：无图做文字空间核对并标「视觉未验证」，
   严格首帧才校验开头时刻；
4. **模型提示词** —— 按场次按模型**分别**保存与确认。

我方把这套落到**同一个 S09 阶段**里，用**三轮复核**承载：

* 第 1 轮「镜头规划」→ 第 2 轮「生成单元」→ 第 3 轮「模型专用提示词」。

== 本模块的职责（纯函数，无 IO）==
* **八节交付结构**（洋子 S09 稿的固定骨架）；
* **三层数据结构**（`shots` / `generation_units` / `compiled_prompts`）；
* **中文对白安全预算**（洋子 ``shot-planning.md`` 的表，逐字照搬）；
* **生成单元编组**（同场景 + 连续时间 + 连续表演 + 不超模型上限）；
* **模型规则表**（Seedance 2.5 / Seedance 2.0 / MiniMax H3）；
* **时长复核链**（04 预算 → 05 初估 → 09 逐镜终估）。
"""
from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# 模型族与规则
# ---------------------------------------------------------------------------

#: 洋子的模型族判定口径（``ON1``）：MiniMax H3 / Seedance 2.5 / Seedance 2.0。
#:
#: == 为什么要自己实现一遍 ==
#: 洋子那套是前端 JS；我方是 Python ⇒ 判定口径必须**逐字等价**，
#: 否则「用户选了 H3，编译出来却按 Seedance 排版」这种错配无法排查。
VIDEO_MODEL_IDS = ("seedance-2.5", "seedance-2.0", "minimax-h3")

#: 各模型的**能力边界**（洋子 ``seedance-25-prompt-format.md`` / ``h3-prompt-format.md``）。
#:
#: - ``max_unit_sec``：单次生成任务的上限（**不是目标**）；
#: - ``max_images`` / ``max_videos`` / ``max_audio``：多模态素材上限；
#: - ``prompt_format``：编译产物的格式名（洋子 ``promptFormat``）。
VIDEO_MODEL_RULES: dict[str, dict[str, Any]] = {
    "seedance-2.5": {
        "label": "Seedance 2.5",
        "prompt_format": "Seedance 2.5",
        "max_unit_sec": 30.0,
        "max_images": 30,
        "max_videos": 10,
        "max_audio": 10,
        "max_total_assets": 50,
        #: H3 官方写作技能以 4–15 秒为参考。
        "typical_unit_sec": (10.0, 30.0),
    },
    "seedance-2.0": {
        "label": "Seedance 2.0",
        "prompt_format": "Seedance 2.0",
        "max_unit_sec": 30.0,
        "max_images": 30,
        "max_videos": 10,
        "max_audio": 10,
        "max_total_assets": 50,
        "typical_unit_sec": (5.0, 15.0),
    },
    "minimax-h3": {
        "label": "MiniMax H3",
        "prompt_format": "MiniMax H3",
        #: 洋子 ``h3-prompt-format.md``：官方写作技能以 4–15 秒为参考；
        #: 实际以用户已核对的入口能力为准。
        "max_unit_sec": 15.0,
        "max_images": 1,
        "max_videos": 1,
        "max_audio": 1,
        "max_total_assets": 3,
        "typical_unit_sec": (4.0, 15.0),
    },
}

#: 模型显示顺序（前端下拉与文档一致）。
VIDEO_MODEL_ORDER = ("seedance-2.5", "seedance-2.0", "minimax-h3")


def detect_video_model_family(model_id: str | None) -> str:
    """按洋子 ``ON1`` 口径判定模型族。

    == 口径（逐字等价于洋子）==
    * ``MiniMax[-_ .]*H3`` 或**独立**的 ``H3``（前后不是字母数字）⇒ ``MiniMax H3``；
    * ``Seedance[-_ .]*2.5``（点号也可能是全角 ``．``）⇒ ``Seedance 2.5``；
    * ``Seedance[-_ .]*2.0`` ⇒ ``Seedance 2.0``；
    * 其它 ⇒ 空串（**不猜**）。

    ⚠️ ``H3`` 必须要求独立 —— 否则 ``H30``、``abcH3def`` 会被误判。
    """
    key = str(model_id or "")
    if not key:
        return ""
    if re.search(r"MiniMax[-_ .]*H3", key, re.I) or re.search(
            r"(?:^|[^a-z0-9])H3(?:[^a-z0-9]|$)", key, re.I
    ):
        return "MiniMax H3"
    if re.search(r"Seedance[-_ .]*2[.．_-]5", key, re.I):
        return "Seedance 2.5"
    if re.search(r"Seedance[-_ .]*2[.．_-]0", key, re.I):
        return "Seedance 2.0"
    return ""


def video_model_rules(model_id: str | None) -> dict[str, Any]:
    """取模型规则；未知模型按 Seedance 2.0 的保守上限处理（不冒充支持）。"""
    key = str(model_id or "").strip().lower()
    if key in VIDEO_MODEL_RULES:
        return dict(VIDEO_MODEL_RULES[key])
    family = detect_video_model_family(key)
    for mid, rules in VIDEO_MODEL_RULES.items():
        if rules["prompt_format"] == family:
            return dict(rules)
    return dict(VIDEO_MODEL_RULES["seedance-2.0"])


# ---------------------------------------------------------------------------
# 中文对白安全预算（洋子 shot-planning.md 的表，逐字照搬）
# ---------------------------------------------------------------------------

#: 可用说话时间 → 自然剧情对白建议字数（**参考上限，不是模型极限**）。
DIALOGUE_BUDGET_TABLE: tuple[tuple[float, int, int], ...] = (
    (5.0, 10, 14),
    (8.0, 18, 24),
    (10.0, 24, 30),
    (15.0, 36, 42),
    (30.0, 72, 84),
)

#: 默认自然剧情语速（有效汉字/秒）。
CHINESE_SPEECH_CHARS_PER_SEC = 2.5

#: 语速上限（洋子口径 2.5–3.2）。
CHINESE_SPEECH_CHARS_PER_SEC_MAX = 3.2


#: 台词占位文本 —— 模型有时把「无对白」直接写进 `dialogue.line`。
#: 这些**不是台词**，字数必须按 0 计（否则「无对白」会被算成 3 个字，
#: 把本来合格的单元误判成对白超载）。
_DIALOGUE_PLACEHOLDERS = (
    "无对白", "无台词", "无", "不需要台词", "无对白内容", "未提供", "未给出",
    "不详", "待定", "（无）", "空",
    "n/a", "na", "none", "-", "—", "/",
)


def dialogue_text_of(dialogue: dict | None) -> str:
    """取该镜的台词正文（**排除占位文本**）。"""
    if not isinstance(dialogue, dict):
        return ""
    text = ""
    for key in ("line", "text", "dialogue"):
        value = dialogue.get(key)
        if isinstance(value, str) and value.strip():
            text = value.strip()
            break
    if not text:
        return ""
    if text.strip().strip("（）()【】[]").lower() in _DIALOGUE_PLACEHOLDERS:
        return ""
    return text


def count_dialogue_chars(text: str | None) -> int:
    """有效汉字数（去空白）。"""
    return len(re.sub(r"\s", "", str(text or "")))


def dialogue_budget_for(seconds: float) -> tuple[int, int]:
    """给定可用说话时间，返回建议字数区间（取最接近的一档）。

    不足 5 秒按 5 秒档的**下限**折算；超过 30 秒按 30 秒档**线性外推**
    （30 秒是洋子表的最高档，再往上洋子也没有给参考值 ⇒ 不外推，
    返回 30 秒档的上限并由调用方提示「超出参考区间」）。
    """
    sec = max(0.0, float(seconds or 0.0))
    best = DIALOGUE_BUDGET_TABLE[0]
    for row in DIALOGUE_BUDGET_TABLE:
        if sec <= row[0] + 1e-9:
            best = row
            break
        best = row
    if sec < DIALOGUE_BUDGET_TABLE[0][0]:
        # 不足 5 秒：按下限比例折算，至少 1 字。
        low = int(round(best[1] * sec / best[0]))
        return (max(1, low), max(1, low))
    if sec > DIALOGUE_BUDGET_TABLE[-1][0]:
        return (DIALOGUE_BUDGET_TABLE[-1][1], DIALOGUE_BUDGET_TABLE[-1][2])
    return (best[1], best[2])


def check_dialogue_capacity(
    dialogue: str | None,
    available_sec: float,
) -> dict[str, Any]:
    """对白容量核对（洋子口径）。

    == 口径 ==
    * 可用说话时间**必须**扣除开场动作、必要停顿、听者反应与收尾动作；
    * 自然剧情语速 2.5–3.2 有效汉字/秒；
    * 40 字对白分配到 10 秒以内**默认判定失败**（洋子明文）。

    返回 ``{"chars", "available_sec", "budget_low", "budget_high", "ok", "reason"}``。
    """
    chars = count_dialogue_chars(dialogue)
    sec = max(0.0, float(available_sec or 0.0))
    low, high = dialogue_budget_for(sec)
    if chars == 0:
        return {
            "chars": 0, "available_sec": round(sec, 2),
            "budget_low": low, "budget_high": high, "ok": True,
            "reason": "",
        }
    # 洋子明文：40 字对白分配到 10 秒以内默认判定失败。
    if chars >= 40 and sec <= 10.0:
        return {
            "chars": chars, "available_sec": round(sec, 2),
            "budget_low": low, "budget_high": high, "ok": False,
            "reason": "%d 字对白只有 %.1f 秒可用（洋子口径：40 字对白在 10 秒内默认判定失败）"
                      % (chars, sec),
        }
    if chars > high:
        return {
            "chars": chars, "available_sec": round(sec, 2),
            "budget_low": low, "budget_high": high, "ok": False,
            "reason": "%d 字超出 %.1f 秒的建议上限 %d 字（禁止加快语速硬塞）"
                      % (chars, sec, high),
        }
    if chars < low:
        # 低于下限不是失败（短句可以留白），但要提示「时间富余」。
        return {
            "chars": chars, "available_sec": round(sec, 2),
            "budget_low": low, "budget_high": high, "ok": True,
            "reason": "仅 %d 字、可用 %.1f 秒（建议 %d–%d 字，时间富余）"
                      % (chars, sec, low, high),
        }
    return {
        "chars": chars, "available_sec": round(sec, 2),
        "budget_low": low, "budget_high": high, "ok": True, "reason": "",
    }


# ---------------------------------------------------------------------------
# 八节交付结构（洋子 S09 稿的固定骨架）
# ---------------------------------------------------------------------------

#: S09 交付稿的八节（标题即洋子的章节名，顺序不可变）。
CINEDANCE_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("timing_audit", "一、时长复核（04 预算 → 05 初估 → 09 逐镜终估）",
     "逐场次列出 04 预算 / 05 初估 / 09 复核三列与说明，并给合计与结论。"),
    ("director_plan", "二、导演方案",
     "总拍法、主机位、反应切镜、景别曲线、固定镜头理由、运镜纪律。"),
    ("scene_space_map", "三、场景空间图",
     "空间锚点、座位分配、主轴线、世界光源、外部场景地标。"),
    ("shot_plan", "四、镜头清单",
     "逐镜表格：镜头 / 时长 / 景别·机位·运动 / 内容 / 首→尾状态。"),
    ("generation_units", "五、生成单元候选",
     "逐单元表格：单元 / 所含镜头 / 总时长 / 对白容量核对 / 组合理由。"),
    ("reference_map", "六、素材方式与参考图",
     "素材方式（人物剧情图 / 严格首帧 / 文字生成）、实际素材与职责、未出图标注。"),
    ("continuity_ledger", "七、连续性台账",
     "跨场状态主线表（道具 / 人物 / 天光等），逐场对齐。"),
    ("consistency_check", "八、一致性核对与声明",
     "台词逐字核对、道具状态线、镜头语言变化检查、长时长理由、空间轴线、素材方式声明。"),
)

#: 八节的键（与上表一一对应）。
CINEDANCE_SECTION_KEYS = tuple(key for key, _, _ in CINEDANCE_SECTIONS)


def cinedance_document_skeleton() -> str:
    """生成八节骨架（给提示词用：明确「必须写满这八节」）。"""
    lines = ["# S09 CINEDANCE 镜头与视频提示词", ""]
    for key, title, hint in CINEDANCE_SECTIONS:
        lines.append("## %s" % title)
        lines.append("<!-- %s：%s -->" % (key, hint))
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 三轮复核的状态机
# ---------------------------------------------------------------------------

#: 复核轮次（洋子「镜头规划 → 生成单元 → 模型专用提示词」）。
REVIEW_ROUNDS: tuple[tuple[str, str, str], ...] = (
    ("planning", "① 镜头规划 · 待整理",
     "导演方案 / 场景空间图 / 镜头清单 / 时长复核 / 连续性台账；不含生成单元与正式提示词。"),
    ("units", "② 生成单元 · 待核对",
     "按目标模型编组的生成单元候选 + 对白容量核对 + 素材方式与参考图职责。"),
    ("prompts", "③ 正式提示词 · 待编译",
     "按所选模型格式编译的正式视频提示词（可用作视频生成的输入）。"),
)

#: 复核轮次顺序（用于判断「能否进入下一轮」）。
REVIEW_ROUND_ORDER = tuple(key for key, _, _ in REVIEW_ROUNDS)

#: 各轮的 `promptStatus`（洋子语义：规划项 planning，编译完成才 compiled）。
REVIEW_ROUND_STATUS = {
    "planning": "planning",
    "units": "planning",
    "prompts": "compiled",
}


def review_round_index(round_key: str | None) -> int:
    """轮次序号（未知 ⇒ -1）。"""
    try:
        return REVIEW_ROUND_ORDER.index(str(round_key or ""))
    except ValueError:
        return -1


def can_advance_review(round_key: str | None, payload: dict | None) -> tuple[bool, list[str]]:
    """能否进入下一轮复核（洋子的门禁语义）。

    == 门禁口径（来自洋子 SKILL.md 的四个内部门禁）==
    * 第 1 轮 → 第 2 轮：**镜头清单必须存在且非空**，且**总时长复核**已给出；
    * 第 2 轮 → 第 3 轮：**生成单元必须已确认**（``confirmed``），且**目标模型已选定**，
      且单元总时长**覆盖**镜头总时长（不重叠不遗漏）。

    返回 ``(ok, reasons)``。
    """
    reasons: list[str] = []
    data = payload or {}
    shots = data.get("shots")
    if not isinstance(shots, list) or not shots:
        reasons.append("镜头清单为空：先完成第 1 轮「镜头规划」")
    units = data.get("generation_units")
    if round_key == "planning":
        if not isinstance(units, list) or not units:
            reasons.append("生成单元未生成：第 2 轮「生成单元」尚未完成")
        return (not reasons, reasons)
    if round_key == "units":
        if not str(data.get("target_model_id") or "").strip():
            reasons.append("尚未选定目标视频模型：生成单元与提示词都依赖它")
        if not isinstance(units, list) or not units:
            reasons.append("生成单元为空")
        else:
            for unit in units:
                if not isinstance(unit, dict):
                    reasons.append("生成单元存在非对象条目")
                    break
                if not unit.get("confirmed"):
                    reasons.append("生成单元 %r 尚未人工确认" % str(unit.get("unit_id") or ""))
                    break
        if not reasons:
            cover = check_units_coverage(shots, units)
            reasons.extend(cover["problems"])
        return (not reasons, reasons)
    return (True, reasons)


def check_units_coverage(shots: list | None, units: list | None) -> dict[str, Any]:
    """生成单元对镜头清单的覆盖核对（洋子：覆盖场次，不重叠、不遗漏）。"""
    problems: list[str] = []
    shot_ids: list[str] = []
    for i, sh in enumerate(shots or []):
        if not isinstance(sh, dict):
            continue
        sid = str(sh.get("shot_id") or "shot-%04d" % (i + 1))
        shot_ids.append(sid)
    covered: set[str] = set()
    unit_total = 0.0
    for unit in units or []:
        if not isinstance(unit, dict):
            continue
        for sid in unit.get("shot_ids") or []:
            covered.add(str(sid))
        dur = unit.get("total_duration_sec")
        if isinstance(dur, (int, float)) and not isinstance(dur, bool):
            unit_total += float(dur)
    missing = [sid for sid in shot_ids if sid not in covered]
    if missing:
        problems.append("生成单元未覆盖镜头：%s" % "、".join(missing[:8]))
    unknown = [sid for sid in sorted(covered) if sid not in shot_ids]
    if unknown:
        problems.append("生成单元引用了不存在的镜头：%s" % "、".join(unknown[:8]))
    shot_total = 0.0
    for i, sh in enumerate(shots or []):
        if not isinstance(sh, dict):
            continue
        dur = sh.get("duration_sec")
        if isinstance(dur, (int, float)) and not isinstance(dur, bool):
            shot_total += float(dur)
    if abs(unit_total - shot_total) > 0.5 and not problems:
        problems.append(
            "生成单元总时长 %.1fs 与镜头总时长 %.1fs 不一致（洋子口径：不重叠不遗漏）"
            % (unit_total, shot_total)
        )
    return {
        "problems": problems,
        "shot_total_sec": round(shot_total, 2),
        "unit_total_sec": round(unit_total, 2),
        "covered": len(covered),
    }


# ---------------------------------------------------------------------------
# 生成单元编组
# ---------------------------------------------------------------------------

def group_generation_units(
    shots: list | None,
    model_id: str | None,
) -> list[dict[str, Any]]:
    """把镜头清单编成生成单元（洋子口径）。

    == 编组规则（``shot-planning.md`` / ``SKILL.md``）==
    * **逐镜生成保持一镜一单元为底线**；连续段落仅在
      **同场景 + 连续时间 + 连续表演**时合并；
    * **30 秒是单次任务上限，不是必须用满的目标**；
    * 单元记录：所含镜头 ID、镜内起止时间、准确对白、实际素材职责或无图标记、
      总时长与**组合理由**；
    * 时长总和必须覆盖场次，不重叠不遗漏。

    实现：先按「同场景 + 连续时间 + 连续表演」把连续镜头聚成候选段，
    再按模型上限切段；每段若超上限则**按上限切开**（并标记「为适配上限切分」）。
    """
    rules = video_model_rules(model_id)
    max_sec = float(rules["max_unit_sec"])
    items: list[dict[str, Any]] = []
    for i, sh in enumerate(shots or []):
        if not isinstance(sh, dict):
            continue
        dur = sh.get("duration_sec")
        dur = float(dur) if isinstance(dur, (int, float)) and not isinstance(dur, bool) else 0.0
        items.append({
            "shot_id": str(sh.get("shot_id") or "shot-%04d" % (i + 1)),
            "ordinal": i + 1,
            "duration_sec": dur,
            "scene_id": str(sh.get("scene_id") or sh.get("scene") or ""),
            "continuity_group": str(sh.get("continuity_group") or ""),
            "dialogue": sh.get("dialogue") if isinstance(sh.get("dialogue"), dict) else {},
            "shot_size": str(sh.get("shot_size") or ""),
            "camera_move": str(sh.get("camera_move") or ""),
        })
    if not items:
        return []

    # ① 聚成候选段：同场景 + 连续时间（相邻序号）+ 连续表演组。
    segments: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for item in items:
        if current:
            prev = current[-1]
            same_scene = (prev["scene_id"] == item["scene_id"]) or not prev["scene_id"] or not item["scene_id"]
            adjacent = item["ordinal"] == prev["ordinal"] + 1
            same_group = (prev["continuity_group"] == item["continuity_group"]) or not prev["continuity_group"] or not item["continuity_group"]
            if not (same_scene and adjacent and same_group):
                segments.append(current)
                current = []
        current.append(item)
    if current:
        segments.append(current)

    # ② 按模型上限切段。
    units: list[dict[str, Any]] = []
    counter = 0
    for segment in segments:
        running = 0.0
        chunk: list[dict[str, Any]] = []
        for item in segment:
            if chunk and running + item["duration_sec"] > max_sec + 1e-9:
                units.append(_make_unit(chunk, counter, rules, "连续段落适配模型上限切分"))
                counter += 1
                chunk = []
                running = 0.0
            chunk.append(item)
            running += item["duration_sec"]
        if chunk:
            reason = "同场景连续时间连续表演" if len(chunk) > 1 else "逐镜生成（一镜一单元）"
            units.append(_make_unit(chunk, counter, rules, reason))
            counter += 1
    return units


def _make_unit(chunk: list[dict[str, Any]], index: int, rules: dict[str, Any], reason: str) -> dict[str, Any]:
    """构造一个生成单元（含对白容量核对）。

    == 可用说话时间怎么取 ==
    洋子口径：**可用说话时间必须扣除**开场动作、必要停顿、听者反应与收尾动作。
    优先用镜头自己声明的 `speech_sec`（模型已按表演停顿算过）；
    没有才用「镜头时长 − 动作 − 反应」估算。

    ⚠️ **不对 `speech_sec` 做物理上限封顶**：模型的 `action_sec`/`reaction_sec`
    与 `speech_sec` 之和**经常超过镜头时长**（三者自相矛盾，实测常见），
    一旦封顶就会把可用时长压成 0 ⇒ **所有单元都报超载** ⇒ 告警变成噪音、失去意义。
    「台词装不下镜头」这件事本身由**字数 ÷ 可用时长**判定（超了就报），
    不需要额外封顶。
    """
    total = round(sum(item["duration_sec"] for item in chunk), 3)
    dialogue_text = ""
    overhead = 0.0
    available_total = 0.0
    for item in chunk:
        dia = item.get("dialogue") or {}
        line = dialogue_text_of(dia)
        if line:
            dialogue_text += line
        action = reaction = 0.0
        for key, target in (("action_sec", "action"), ("reaction_sec", "reaction")):
            val = dia.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                if target == "action":
                    action = float(val)
                else:
                    reaction = float(val)
        overhead += action + reaction
        speech = dia.get("speech_sec")
        if isinstance(speech, (int, float)) and not isinstance(speech, bool) and speech > 0:
            available_total += float(speech)
        else:
            available_total += max(0.0, item["duration_sec"] - action - reaction)
    available = available_total
    capacity = check_dialogue_capacity(dialogue_text, available)
    return {
        "unit_id": "GU-%03d" % (index + 1),
        "shot_ids": [item["shot_id"] for item in chunk],
        "total_duration_sec": total,
        "dialogue_chars": capacity["chars"],
        "dialogue_available_sec": capacity["available_sec"],
        "dialogue_budget": [capacity["budget_low"], capacity["budget_high"]],
        "dialogue_ok": capacity["ok"],
        "dialogue_note": capacity["reason"],
        "group_reason": reason,
        "target_model_id": rules.get("prompt_format"),
        "prompt_status": "planning",
        "confirmed": False,
    }


# ---------------------------------------------------------------------------
# 时长复核链（04 预算 → 05 初估 → 09 逐镜终估）
# ---------------------------------------------------------------------------

def build_timing_audit(
    shots: list | None,
    scene_budgets: list | None = None,
    scene_initial_estimates: list | None = None,
    timing_basis: list | None = None,
) -> dict[str, Any]:
    """时长复核表（洋子八节的第一节）。

    == 三列口径 ==
    * **04 预算**：写作预算（我方 S04 分场表的秒数）；
    * **05 初估**：成稿后按准确对白与动作的复核值；
    * **09 复核**：结合 S08 表演（停顿/反应/走位）后的逐镜终估。

    == 参数口径 ==
    `timing_basis` 是**按 scene_id 配对**的 `[{"scene_id","budget_sec","initial_sec"}]`
    （S04 有全部场次、S08 只覆盖需要表演的场次 ⇒ **按下标对齐会错位**），
    优先用它；缺省时退回按顺序的 `scene_budgets` / `scene_initial_estimates`。

    缺上游列时**留空**（不编造），并标注来源缺失。
    """
    basis: dict[str, dict] = {}
    for row in timing_basis or []:
        if isinstance(row, dict):
            sid = str(row.get("scene_id") or "")
            if sid:
                basis[sid] = row
    budget_list = list(scene_budgets or [])
    initial_list = list(scene_initial_estimates or [])
    rows: list[dict[str, Any]] = []
    scene_acc: dict[str, float] = {}
    for i, sh in enumerate(shots or []):
        if not isinstance(sh, dict):
            continue
        dur = sh.get("duration_sec")
        dur = float(dur) if isinstance(dur, (int, float)) and not isinstance(dur, bool) else 0.0
        scene_id = str(sh.get("scene_id") or sh.get("scene") or "")
        scene_acc[scene_id] = round(scene_acc.get(scene_id, 0.0) + dur, 2)
    ordered_ids = sorted(scene_acc) or [str(i) for i in range(len(basis))]
    for idx, scene_id in enumerate(ordered_ids):
        final_sec = scene_acc.get(scene_id, 0.0)
        row = basis.get(scene_id)
        if row is not None:
            budget = row.get("budget_sec")
            initial = row.get("initial_sec")
        else:
            budget = budget_list[idx] if idx < len(budget_list) else None
            initial = initial_list[idx] if idx < len(initial_list) else None
        rows.append({
            "scene_id": scene_id,
            "budget_sec": budget,
            "initial_sec": initial,
            "final_sec": round(final_sec, 2),
            "note": "",
            "missing_source": ([] if isinstance(budget, (int, float)) else ["04 预算"])
            + ([] if isinstance(initial, (int, float)) else ["05 初估"]),
        })
    total_budget = sum(
        float(r["budget_sec"]) for r in rows
        if isinstance(r.get("budget_sec"), (int, float)) and not isinstance(r.get("budget_sec"), bool)
    )
    total_initial = sum(
        float(r["initial_sec"]) for r in rows
        if isinstance(r.get("initial_sec"), (int, float)) and not isinstance(r.get("initial_sec"), bool)
    )
    total_final = round(sum(scene_acc.values()), 2)
    return {
        "rows": rows,
        "total_budget_sec": round(total_budget, 2),
        "total_initial_sec": round(total_initial, 2),
        "total_final_sec": total_final,
        "has_full_chain": bool(rows) and all(
            not row["missing_source"] for row in rows
        ),
    }
