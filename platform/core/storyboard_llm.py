"""R4 画布自动分镜：按 brief 创作意图调用 LLM，失败可靠回落。

本模块只负责自动展示文本，不写回人工分镜、不修改 workflow。密钥只从
``rea_video_vlm.env`` 读取并放进 Authorization 请求头，绝不进入日志、缓存或响应。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "MiniMax-M3.1-Flash"
DEFAULT_TIMEOUT = 45.0
MAX_LLM_TIMEOUT = 60.0
MAX_OUTPUT_CHARS = 200
REQUESTED_OUTPUT_CHARS = 150
SYSTEM_PROMPT_VERSION = "t5-storyboard-brief/1"
VLM_ENV_REL = Path("rea_video_vlm.env")
CACHE_REL = Path("out") / "_storyboard_cache"

# ---------------------------------------------------------------------------
# 2026-11-30 遗留修复 ①：失败结果短 TTL
# ---------------------------------------------------------------------------
#: **失败结果**（回落类缓存）的存活秒数。默认 10 分钟。
#:
#: 为什么要有 TTL：LLM 配额（402）、缺 key、网络抖动都会让单元回落到 breakdown 事实。
#: 回落文本若无期限地缓存，配额恢复后用户仍会一直看到回落文本、且**永不重试**——
#: 这等于把一次瞬时故障固化成永久事实。失败结果的 TTL 让系统「自愈」：
#: 窗口内重复 GET 不重复计费（省调用），窗口一过自动重试。
#:
#: **成功结果（source == "llm_brief"）不设 TTL**：内容不变就没有重算的理由；
#: brief / 模板 / 输入变化都会改缓存键，天然失效。
STORYBOARD_FAILURE_CACHE_TTL_SECONDS = 600

# ---------------------------------------------------------------------------
# 2026-11-30 遗留修复 ②：一次批量 LLM 调用覆盖多个单元
# ---------------------------------------------------------------------------
#: 批量请求里最多带多少个单元（超过就分批调用，不硬塞）。
BATCH_MAX_UNITS = 8
#: 单个单元在批量输入里最多占多少字（截断只影响**输入**，不影响该单元的事实来源）。
#:
#: **实测取值说明**（Run#118 真实 brief）：把 `variable_slot` / `visual` / `action` /
#: `breakdown description` 这些**可丢**字段全丢光之后，每个单元仍要 ~240–390 字，
#: 因为 `rewrite_to`（改写事实）与 `narrative_function`（叙事功能）是**不可丢**的
#: ——它们就是创作意图本身。所以这里取 400：能装下不可丢的事实，
#: 同时 8 个单元 ≈ 3200 字，仍在 `BATCH_MAX_TOTAL_CHARS` 之内。
BATCH_MAX_UNIT_CHARS = 400
#: 一次批量请求的输入体总字数上限（超过就分批）。
BATCH_MAX_TOTAL_CHARS = 4000
#: 批量系统提示词的版本号。
#:
#: **注意**：它**不进**单元缓存键——单元缓存键记的是「这个单元的输入与结果」，
#: 而批量提示词只决定「怎么一次性拿到多个单元」。批量格式变了但单元输入没变时，
#: 缓存里已成功的单元**仍应复用**（没必要为提示词格式变化重烧配额）。
BATCH_SYSTEM_PROMPT_VERSION = "t5-storyboard-batch/1"

#: 批量输出的分段标记：每段以 `【<unit_id>】` 开头。
#:
#: 为什么选分段标记而不是 JSON 数组：单单元系统提示词本就要求「不要输出 JSON」，
#: 模型对 JSON 的中文转义与围栏 ```json 包装并不稳定；分段标记既与既有约束一致，
#: 又能被无歧义地按单元切开——**解析器只认这一种格式**。
BATCH_SEGMENT_RE = re.compile(r"^\s*【\s*([A-Za-z0-9_\-]+)\s*】\s*", re.MULTILINE)

#: 批量调用的系统提示词：与单单元同口径，只是要求「按单元分段输出」。
BATCH_SYSTEM_PROMPT = """你是中文短视频分镜创作助手。请依据用户提供的 brief 创作意图，为**多个生成单元**各写一段可直接展示的中文分镜。

要求：
1. 对每个单元分别描述其主题内容、人物、场景与情绪，以叙事功能、情绪功能和可替换变量组织表达，不要按镜次复述原片事实。
2. 只能使用输入中明确提供的信息，不得编造未提供的人物、场景、动作、对白、镜头或背景事实。breakdown_facts 只用于对齐该单元对应的画面段，不得盖过 brief 的创作意图。
3. 若 brief_shots 中有明确改写方案，优先采用该方案；reuse_type 为「必须改写」时，不得把原片的可识别表达当作新创作直接复述。没有明确改写方案时，不得自行发明替换事实。
4. **输出格式（必须严格遵守）**：每个单元一段，段首写 `【单元ID】`，然后紧跟该单元的中文分镜正文。例如：
【G1】雪原营地中，银发女战士以长枪拦住旅人，冷峻对峙建立冲突。
【G2】古堡走廊里，金发女法师举杖指向少年，石柱拱廊投下冷光。
   - 必须**为输入里的每一个单元都写一段**，段首的单元 id 必须与输入里的 id 一字不差；
   - 单元之间空一行；不要输出任何解释、前后缀、Markdown 标题或代码围栏。
5. 每段正文不超过150字；不写「作为AI」「抱歉」「无法生成」「待填写」等套话或占位语。信息不足时，仅概述已提供的创作意图，不要补全未知事实。"""

SYSTEM_PROMPT = """你是中文短视频分镜创作助手。请依据用户提供的 brief 创作意图，为当前生成单元写一段可直接展示的中文分镜。

要求：
1. 描述本单元的主题内容、人物、场景与情绪，以叙事功能、情绪功能和可替换变量组织表达，不要按镜次复述原片事实。
2. 只能使用输入中明确提供的信息，不得编造未提供的人物、场景、动作、对白、镜头或背景事实。breakdown_facts 只用于对齐本单元对应的画面段，不得盖过 brief 的创作意图。
3. 若 brief_shots 中有明确改写方案，优先采用该方案；reuse_type 为「必须改写」时，不得把原片的可识别表达当作新创作直接复述。没有明确改写方案时，不得自行发明替换事实。
4. 只输出一段中文分镜正文，不超过150字；不要输出 JSON、Markdown、英文段名、镜次清单、解释或前后缀。
5. 不写「作为AI」「抱歉」「无法生成」「待填写」等套话或占位语。信息不足时，仅概述已提供的创作意图，不要补全未知事实。"""

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_ENGLISH_HEADING_RE = re.compile(
    r"(?im)^\s*(?:subject|scene|setting|character|characters|emotion|"
    r"narrative|storyboard|summary|visual|action)\s*[:：]")
_PLACEHOLDER_RES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"作为\s*(?:一个\s*)?(?:AI|人工智能|语言模型)",
    r"抱歉|无法生成|无法提供|请提供(?:更多|详细)?信息",
    r"待填写|待补充|占位(?:符|文本)?|\bTODO\b|\bTBD\b|lorem ipsum",
))
_BRIEF_SHOT_FIELDS = (
    "shot_id", "timecode", "visual", "action", "narrative_function",
    "emotional_function", "variable_slot", "reuse_type", "original_risk",
)
_CACHE_SOURCES = {"llm_brief", "breakdown_fallback"}
#: **成功**的缓存来源：命中即永久有效（内容不变就没必要重算）。
_CACHE_SOURCE_SUCCESS = "llm_brief"


def _read_env_file(path: Path) -> dict:
    """读取 key=value；调用方不得打印返回的 api_key。"""
    out = {}
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and value:
            out[key] = value
    return out


def vlm_config(root: Path) -> dict | None:
    """读取 OpenAI 兼容端点；返回 dict 仅限模块内部使用，不能序列化到响应。"""
    env = _read_env_file(Path(root) / VLM_ENV_REL)
    base = (env.get("REA_VLM_BASE_URL") or "").rstrip("/")
    api_key = env.get("REA_VLM_API_KEY") or ""
    if not (base and api_key):
        return None
    timeout = DEFAULT_TIMEOUT
    try:
        timeout = float(os.environ.get("STORYBOARD_LLM_TIMEOUT") or DEFAULT_TIMEOUT)
    except (TypeError, ValueError):
        pass
    timeout = min(MAX_LLM_TIMEOUT, max(1.0, timeout))
    return {
        "base_url": base,
        "api_key": api_key,
        "model": (env.get("REA_VLM_MODEL") or DEFAULT_MODEL).split(",")[0].strip(),
        "reasoning_effort": (env.get("REA_VLM_REASONING_EFFORT") or "").strip(),
        "timeout": timeout,
    }


def load_brief(params: dict, root: Path) -> tuple[dict | None, str]:
    """读取本 Run brief，返回（对象, 文件内容 sha256）；任何读取失败都不虚构 brief。"""
    rel = str((params or {}).get("brief_path") or "").strip()
    if not rel:
        return None, ""
    path = Path(rel)
    if not path.is_absolute():
        path = Path(root) / path
    try:
        raw = path.read_bytes()
        brief = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, ValueError, TypeError):
        return None, ""
    if not isinstance(brief, dict):
        return None, ""
    return brief, hashlib.sha256(raw).hexdigest()


class LLMCancelled(Exception):
    """**出网被取消**（U16）：作业侧显式取消 ⇒ 立刻中断，不再等结果。"""


def _post_chat(system: str, user: str, cfg: dict, should_stop=None) -> str:
    """POST {base}/chat/completions；异常交给调用方映射为稳定原因码。

    == `should_stop`（U16 可取消作业）==
    * **不传** ⇒ 走**非流式**一次性读取，**行为与逐字不变**（既有调用方零影响）。
    * **传了** ⇒ 走**流式**（SSE），**逐 chunk** 检查 `should_stop()`；
      命中 ⇒ **关闭连接并抛 `LLMCancelled`** ⇒ 服务端真的停，不再烧额度。
      provider 不支持流式时**自动回落**到非流式（仍会在**读取前**检查一次 `should_stop`）。
    """
    body = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        # ⚠️ **可按调用方覆盖**（2026-12-16）：默认 1024 写不下「完整交付稿」
        # （实测 S02 的角色圣经输出被截断在半句）。调用方在 `cfg["max_tokens"]`
        # 里给足预算即可；**没给就用原来的 1024**（既有调用方逐字不变）。
        "max_tokens": int(cfg.get("max_tokens") or 1024),
        "temperature": 0.2,
    }
    if cfg.get("reasoning_effort"):
        body["reasoning_effort"] = cfg["reasoning_effort"]

    def _build_request(payload: dict) -> urllib.request.Request:
        return urllib.request.Request(
            cfg["base_url"] + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer %s" % cfg["api_key"],
                "User-Agent": "r4-storyboard-brief/1",
            },
        )

    if should_stop is None:
        request = _build_request(body)
        with urllib.request.urlopen(request, timeout=cfg.get("timeout") or DEFAULT_TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8"))
        content = payload["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(
                str(part.get("text") or "") for part in content if isinstance(part, dict))
        if not isinstance(content, str):
            raise ValueError("LLM content is not text")
        return content.strip()

    # ── 流式（可中断）───────────────────────────────────────────────────
    if should_stop():
        raise LLMCancelled("出网前已取消")
    stream_body = dict(body)
    stream_body["stream"] = True
    request = _build_request(stream_body)
    with urllib.request.urlopen(request, timeout=cfg.get("timeout") or DEFAULT_TIMEOUT) as response:
        content_type = (response.headers.get("Content-Type") or "").lower()
        if "text/event-stream" not in content_type:
            # provider 不支持流式 ⇒ 回落非流式（**读取前**再检查一次取消）。
            if should_stop():
                raise LLMCancelled("出网前已取消")
            payload = json.loads(response.read().decode("utf-8"))
            content = payload["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text") or "") for part in content if isinstance(part, dict))
            if not isinstance(content, str):
                raise ValueError("LLM content is not text")
            return content.strip()

        pieces: list[str] = []
        for raw in response:
            line = raw.decode("utf-8", "replace").strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                event = json.loads(data)
            except json.JSONDecodeError:
                continue
            for choice in event.get("choices") or []:
                delta = choice.get("delta") or {}
                text = delta.get("content")
                if isinstance(text, str):
                    pieces.append(text)
                elif isinstance(text, list):
                    pieces.append("".join(
                        str(part.get("text") or "") for part in text if isinstance(part, dict)))
            # **逐 chunk 检查取消** ⇒ 真中断（连接随即关闭，provider 侧停止计费）。
            if should_stop():
                raise LLMCancelled("出网途中已取消")
    content = "".join(pieces)
    if not content.strip():
        raise ValueError("LLM content is not text")
    return content.strip()


def validate_storyboard_text(text: Any) -> list[str]:
    """本地校验；空列表表示可展示，任何错误都必须走 breakdown 回落。"""
    if not isinstance(text, str) or not text.strip():
        return ["empty"]
    value = text.strip()
    errors = []
    if not _CJK_RE.search(value):
        errors.append("no_cjk")
    if len(value) > MAX_OUTPUT_CHARS:
        errors.append("too_long")
    stripped = value.lstrip()
    if (stripped.startswith(("{", "[")) or
            re.match(r"^```\s*(?:json)?\s*[\[{]", stripped, re.IGNORECASE)):
        errors.append("json_wrapper")
    if _ENGLISH_HEADING_RE.search(value):
        errors.append("english_heading")
    if any(pattern.search(value) for pattern in _PLACEHOLDER_RES):
        errors.append("placeholder_or_cliche")
    return errors


def unit_shot_ids(unit: dict) -> list:
    """与旧回落同一口径：优先 plan.shots，兼容旧 shot_range。"""
    unit = unit if isinstance(unit, dict) else {}
    raw = unit.get("shots")
    ids = list(raw) if isinstance(raw, (list, tuple)) else []
    if ids:
        return ids
    shot_range = unit.get("shot_range")
    if isinstance(shot_range, (list, tuple)) and len(shot_range) == 2:
        try:
            start, end = int(shot_range[0]), int(shot_range[1])
            if 0 <= start <= end:
                return list(range(start, end + 1))
        except (TypeError, ValueError):
            pass
    return []


def _seconds(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _timecode_range(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, str):
        return None
    match = re.match(
        r"^\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*[-–~]\s*"
        r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*$", value)
    if not match:
        return None
    nums = [int(part or 0) for part in match.groups()]
    # 本 brief 使用 mm:ss；也兼容 hh:mm:ss。
    if match.group(3) is None:
        start = nums[0] * 60 + nums[1]
    else:
        start = nums[0] * 3600 + nums[1] * 60 + nums[2]
    if match.group(6) is None:
        end = nums[3] * 60 + nums[4]
    else:
        end = nums[3] * 3600 + nums[4] * 60 + nums[5]
    return (float(start), float(end)) if end >= start else None


def _brief_rows_for_unit(unit: dict, shot_ids: list, brief: dict) -> list[dict]:
    rows = [row for row in (brief.get("shots") or []) if isinstance(row, dict)]
    start, end = _seconds(unit.get("start")), _seconds(unit.get("end"))
    if start is not None and end is not None and end >= start:
        overlapped = []
        for row in rows:
            span = _timecode_range(row.get("timecode"))
            if span and span[0] < end and span[1] > start:
                overlapped.append(row)
        if overlapped:
            return overlapped

    by_id = {str(row.get("shot_id") or ""): row for row in rows}
    selected = []
    for shot_id in shot_ids:
        candidates = [str(shot_id)]
        try:
            candidates.append("S%02d" % int(shot_id))
        except (TypeError, ValueError):
            pass
        row = next((by_id[key] for key in candidates if key in by_id), None)
        if row is not None and row not in selected:
            selected.append(row)
    if selected:
        return selected
    # 老方案缺时间且镜号体系不同：给完整 brief，让模型只按事实对齐，不能编映射。
    return rows


def build_user_payload(unit: dict, breakdown_shots: dict, brief: dict) -> dict:
    """装配唯一事实来源：单元镜次 + brief 创作侧 + 简短 breakdown 对齐事实。"""
    unit = unit if isinstance(unit, dict) else {}
    shot_ids = unit_shot_ids(unit)
    facts = []
    for shot_id in shot_ids:
        shot = breakdown_shots.get(str(shot_id)) or {}
        fact = {"shot": shot_id}
        for key in ("start", "end"):
            if isinstance(shot, dict) and shot.get(key) is not None:
                fact[key] = shot.get(key)
        vlm = shot.get("vlm") if isinstance(shot, dict) else {}
        description = vlm.get("description") if isinstance(vlm, dict) else ""
        if isinstance(description, str) and description.strip():
            # 只用于定位画面段，避免把数百字原片描述重新灌回分镜。
            fact["description"] = description.strip()[:180]
        facts.append(fact)

    blueprint = brief.get("ai_blueprint") or {}
    if not isinstance(blueprint, dict):
        blueprint = {}
    swaps = {
        str(row.get("shot_id") or ""): row
        for row in (blueprint.get("swaps") or []) if isinstance(row, dict)
    }
    creative_rows = []
    for source in _brief_rows_for_unit(unit, shot_ids, brief):
        row = {key: source.get(key) for key in _BRIEF_SHOT_FIELDS
               if source.get(key) not in (None, "")}
        swap = swaps.get(str(source.get("shot_id") or "")) or {}
        # swap.to 是 brief 已提供的改写事实；没有时不让模型自行创作替代设定。
        if swap.get("to"):
            row["rewrite_to"] = swap.get("to")
        creative_rows.append(row)

    unit_fact = {"id": str(unit.get("id") or ""), "shots": shot_ids}
    for key in ("start", "end"):
        if unit.get(key) is not None:
            unit_fact[key] = unit.get(key)
    return {
        "unit": unit_fact,
        "brief_shots": creative_rows,
        "originality_guard": str(blueprint.get("originality_guard") or "")[:4000],
        "breakdown_facts": facts,
    }


def build_user_prompt(payload: dict) -> str:
    return (
        "以下 JSON 是本次分镜的唯一事实来源。只写当前 unit 的一段中文创作意图分镜；"
        "brief_shots 可能因时间区间相交而包含多行，请结合 breakdown_facts 判断本单元重点，"
        "不要逐镜拼接，不要把未知内容补成事实。\n"
        + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )


# ---------------------------------------------------------------------------
# 批量（一次调用覆盖多个单元）
# ---------------------------------------------------------------------------
def build_batch_payload(entries: list[dict]) -> list[dict]:
    """把若干单元的输入压成**批量**单元列表（每个单元一条紧凑事实）。

    每个单元只保留：id、镜号、brief 创作侧的紧凑摘要、简短 breakdown 事实。
    事实来源与单单元路径**完全一致**（都来自 `build_user_payload`），
    只是做长度截断以守住批量请求体上限。

    **每个单元的整条输入压到 ≤ `BATCH_MAX_UNIT_CHARS` 字**：
    批量请求的输入体必须小——11 个单元各自带几百字描述，
    一旦请求体过大，模型超时概率与「串单元」的概率都会明显上升
    （实测：请求体 4400 字时模型能写对，但单元数一多就容易漏段）。
    截断只动**输入**，不动事实来源的种类；被截掉的是描述性细节，
    创作意图的关键字段（rewrite_to / narrative_function）**优先保留**。
    """
    out = []
    for entry in entries:
        payload = entry.get("payload") or {}
        unit = payload.get("unit") or {}
        brief_shots = []
        for row in (payload.get("brief_shots") or []):
            if not isinstance(row, dict):
                continue
            compact = {}
            for key in ("shot_id", "visual", "action", "narrative_function",
                        "emotional_function", "variable_slot", "rewrite_to"):
                value = row.get(key)
                if value not in (None, ""):
                    compact[key] = value
            if compact:
                brief_shots.append(compact)
        facts = []
        for fact in (payload.get("breakdown_facts") or []):
            if not isinstance(fact, dict):
                continue
            compact = {"shot": fact.get("shot")}
            for key in ("start", "end"):
                if fact.get(key) is not None:
                    compact[key] = fact.get(key)
            description = fact.get("description")
            if isinstance(description, str) and description.strip():
                compact["description"] = description.strip()[:80]
            facts.append(compact)
        item = {
            "unit": str(unit.get("id") or ""),
            "shots": unit.get("shots") or [],
            "brief_shots": brief_shots,
            "breakdown_facts": facts,
        }
        out.append(_cap_batch_unit(item))
    return out


def _cap_batch_unit(item: dict) -> dict:
    """把一个单元的批量载荷压到 ≤ `BATCH_MAX_UNIT_CHARS` 字。

    截断顺序（**从可丢到不可丢**）：
      1. `breakdown_facts[].description`（画面定位参考，可丢）；
      2. `brief_shots[].variable_slot`（可变槽提示，可丢）；
      3. `brief_shots[].visual`（画面描述，可丢）；
      4. `brief_shots[].action`（动作，可丢）；
      5. **不丢**：`rewrite_to` / `narrative_function` / `emotional_function`
         / `shot_id` / `unit` / `shots` —— 这些是创作意图的事实来源。
    """
    budget = BATCH_MAX_UNIT_CHARS

    def size() -> int:
        return len(json.dumps(item, ensure_ascii=False))

    def drop_description() -> bool:
        for fact in item.get("breakdown_facts") or []:
            if fact.pop("description", None) is not None:
                return True
        return False

    def drop_field(field: str) -> bool:
        for row in item.get("brief_shots") or []:
            if row.pop(field, None) is not None:
                return True
        return False

    # 逐级丢弃可丢字段，直到进预算。
    for dropper in (drop_description,
                    lambda: drop_field("variable_slot"),
                    lambda: drop_field("visual"),
                    lambda: drop_field("action")):
        while size() > budget and dropper():
            pass
    # 仍超预算（极端情况）：把剩下的 brief_shots 逐行丢掉，
    # 但**至少保留一行**（否则该单元就没有创作意图可依据了）。
    while size() > budget and len(item.get("brief_shots") or []) > 1:
        item["brief_shots"].pop()
    return item


def build_batch_user_prompt(entries: list[dict]) -> str:
    """批量请求的用户提示词：每个单元一段事实，输出按 `【单元ID】` 分段。"""
    payload = build_batch_payload(entries)
    return (
        "以下 JSON 是本次**多个单元**分镜的唯一事实来源。为每个单元各写一段中文创作意图分镜，"
        "严格按 `【单元ID】` 分段输出，单元 id 必须与输入里的 id 一字不差，不得漏段、不得合并。"
        "brief_shots 可能因时间区间相交而包含多行，请结合 breakdown_facts 判断本单元重点，"
        "不要逐镜拼接，不要把未知内容补成事实。\n"
        + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )


def parse_batch_segments(text: str) -> dict:
    """解析批量输出 → {unit_id: 该单元正文}。

    只认 `【<unit_id>】` 分段这一种格式（与批量系统提示词一致）。
    解析不出来（没有标记 / 标记畸形）→ 返回空字典，调用方据此回落到逐单元调用。
    """
    if not isinstance(text, str) or not text.strip():
        return {}
    matches = list(BATCH_SEGMENT_RE.finditer(text))
    if not matches:
        return {}
    out: dict[str, str] = {}
    for index, match in enumerate(matches):
        unit_id = match.group(1).strip()
        if not unit_id:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        # 去掉段落之间可能的空行与 Markdown 分隔线（模型偶尔会加）。
        body = re.sub(r"\n\s*[-=*]{3,}\s*\n", "\n", body).strip()
        if unit_id not in out and body:
            out[unit_id] = body
    return out


def split_batch_entries(entries: list[dict]) -> list[list[dict]]:
    """把待生成的单元切成若干**批**：单元数 ≤ BATCH_MAX_UNITS 且总字数 ≤ 上限。

    超限就分批调用，而不是硬塞一个超大请求体——超长输入会显著抬高超时概率。

    **字数按「压缩后的批量载荷」算**（`build_batch_payload` 的产物），
    也就是**真正进请求体的内容**。用原始 payload 量会严重高估
    （原始 payload 带完整 breakdown 描述与 originality_guard，
    压缩后才去掉冗余）——按原始量算会把 11 个单元切成 6 批，
    批量就白做了。
    """
    batches: list[list[dict]] = []
    current: list[dict] = []
    current_chars = 0
    for entry in entries:
        entry_chars = len(json.dumps(build_batch_payload([entry])[0],
                                     ensure_ascii=False))
        too_many = len(current) >= BATCH_MAX_UNITS
        too_long = current and (current_chars + entry_chars) > BATCH_MAX_TOTAL_CHARS
        if too_many or too_long:
            batches.append(current)
            current = []
            current_chars = 0
        current.append(entry)
        current_chars += entry_chars
    if current:
        batches.append(current)
    return batches or [[]]


def _cache_key(payload: dict, *, brief_sha: str, unit_id: str, shot_ids: list,
               model: str, system_prompt: str, fallback_text: str) -> str:
    # 指定五项之外再纳入实际提示词事实与回落版本，避免跨 Run 同镜号误复用。
    material = {
        "brief_sha": brief_sha,
        "unit_id": unit_id,
        "shots": shot_ids,
        "model": model,
        "system_prompt_version": SYSTEM_PROMPT_VERSION,
        "system_prompt_sha": hashlib.sha256(system_prompt.encode("utf-8")).hexdigest(),
        "input_payload": payload,
        "fallback_text": fallback_text,
    }
    raw = json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_age_seconds(row: dict, now: datetime | None = None) -> float | None:
    """缓存行的年龄（秒）；`created_at` 解析不了就返回 None（= 视为已过期）。

    缓存行里存的是 **UTC ISO 格式**（`datetime.now(timezone.utc).isoformat()`）。
    这里显式按 UTC 解析，避免机器本地时区不同导致年龄算错。
    """
    raw = row.get("created_at")
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        created = datetime.fromisoformat(raw.strip())
    except (ValueError, TypeError):
        return None
    if created.tzinfo is None:
        # 老行没有时区信息：按 UTC 理解（与写入口径一致），否则按本地时间会算错。
        created = created.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - created).total_seconds()


def _is_expired_failure(row: dict, *, now: datetime | None = None,
                        ttl_seconds: float | None = None) -> bool:
    """失败结果（回落类）是否已过期。

    **容错取向**：年龄算不出来（`created_at` 缺失 / 坏格式）→ 判为**已过期**。
    宁可多调一次 LLM，也不要让用户永久卡在回落文本上——回落只是"这次没拿到"，
    不是"永远拿不到"。
    """
    ttl = STORYBOARD_FAILURE_CACHE_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    try:
        ttl = float(ttl)
    except (TypeError, ValueError):
        ttl = STORYBOARD_FAILURE_CACHE_TTL_SECONDS
    age = _cache_age_seconds(row, now=now)
    if age is None:
        return True
    # 未来时间戳（机器时钟回拨）也算异常 → 视为过期，重新尝试。
    if age < 0:
        return True
    return age >= ttl


def _read_cache(path: Path, *, now: datetime | None = None,
                ttl_seconds: float | None = None) -> dict | None:
    """读缓存；**失败结果过期即视为未命中**（→ 会重新尝试 LLM）。

    成功结果（`source == "llm_brief"`）永远命中：内容不变就没有重算的理由，
    brief / 模板 / 输入变化会改缓存键，天然失效。
    """
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(row, dict):
        return None
    if not isinstance(row.get("text"), str) or row.get("source") not in _CACHE_SOURCES:
        return None
    if row.get("llm_error") is not None and not isinstance(row.get("llm_error"), str):
        return None
    if row.get("source") != _CACHE_SOURCE_SUCCESS:
        # 回落类 = 失败结果：TTL 到了就必须重新尝试，否则配额恢复后永远看不到新分镜。
        if _is_expired_failure(row, now=now, ttl_seconds=ttl_seconds):
            return None
    return row


def _write_cache(path: Path, row: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # 同一内容键并发写的结果等价；临时文件避免读者看到半截 JSON。
        tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        # 缓存只是省调用，写失败绝不能让只读画布端点失败或丢掉分镜。
        try:
            if "tmp" in locals() and tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _error_code(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return "http_%s" % exc.code
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(exc, urllib.error.URLError):
        if isinstance(getattr(exc, "reason", None), (socket.timeout, TimeoutError)):
            return "timeout"
        return "network_error"
    if isinstance(exc, (ValueError, KeyError, IndexError, TypeError, UnicodeError)):
        return "parse_error"
    if isinstance(exc, OSError):
        return "network_error"
    return "llm_error"


class StoryboardService:
    """一次 canvas GET 共用 brief/config，并汇总真实缓存与 LLM 调用次数。

    **2026-11-30**：新增两件事——
      1. 失败结果（回落类）缓存带 **TTL**，过期后自动重试；
      2. 未命中缓存的单元**合并成一次批量 LLM 调用**（原来是逐单元各调一次）。

    缓存层语义不变：**仍然按单元存**（键含 unit_id + 该单元输入），
    所以「一次批量调用」与「逐单元调用」在缓存上完全等价。
    """

    def __init__(self, *, root: Path, params: dict):
        self.root = Path(root)
        self.brief, self.brief_sha = load_brief(params or {}, self.root)
        self.config = vlm_config(self.root)
        self.model = (self.config or {}).get("model") or DEFAULT_MODEL
        self.system_prompt = SYSTEM_PROMPT
        self.batch_system_prompt = BATCH_SYSTEM_PROMPT
        self.cache_hits = 0
        self.llm_calls = 0
        #: 本次实际**生成出**（LLM 成功落库）的单元数——与 cache_hits 相加 = 总单元数。
        self.llm_units_generated = 0
        #: 批量失败后回落到逐单元的原因码（用于把失败原因透出到 llm_error）。
        self.batch_error = ""

    def meta(self) -> dict:
        return {
            "model": self.model,
            "cache_hits": self.cache_hits,
            # llm_calls = **真实 HTTP 调用次数**（1 次批量 = 1 次）。
            "llm_calls": self.llm_calls,
            # llm_units_generated = 本次生成了多少单元（批量 1 次可覆盖多个单元）。
            "llm_units_generated": self.llm_units_generated,
        }

    # ------------------------------------------------------------------ 内部
    def _cache_path(self, key: str) -> Path:
        return self.root / CACHE_REL / (key + ".json")

    def _key_for(self, *, payload: dict, unit_id: str, shot_ids: list,
                 fallback_text: str) -> str:
        return _cache_key(
            payload, brief_sha=self.brief_sha, unit_id=unit_id, shot_ids=shot_ids,
            model=self.model, system_prompt=self.system_prompt,
            fallback_text=fallback_text)

    def _store(self, cache_path: Path, row: dict) -> None:
        cache_row = {
            "text": row["storyboard_auto"],
            "source": row["storyboard_auto_source"],
            "llm_error": row["llm_error"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        _write_cache(cache_path, cache_row)

    # -------------------------------------------------------------- 对外主入口
    def for_unit(self, unit: dict, breakdown_shots: dict, fallback_text: str) -> dict:
        """返回最终文本与出处；所有失败路径都必须保留非空 fallback_text。

        **单单元入口**：保持从前的逐字语义（供单测与单点调用使用），
        走的是「缓存 → 逐单元 LLM → 写缓存」这条路。
        """
        fallback = {
            "storyboard_auto": fallback_text,
            "storyboard_auto_source": "breakdown_fallback",
            "llm_error": "invalid_output",
        }
        if self.brief is None:
            fallback.update(storyboard_auto_source="brief_unavailable_fallback",
                            llm_error="brief_unavailable")
            return fallback

        unit = unit if isinstance(unit, dict) else {}
        unit_id = str(unit.get("id") or "")
        shot_ids = unit_shot_ids(unit)
        if not shot_ids:
            fallback["llm_error"] = "unit_shots_unavailable"
            return fallback

        payload = build_user_payload(unit, breakdown_shots, self.brief)
        key = self._key_for(payload=payload, unit_id=unit_id, shot_ids=shot_ids,
                            fallback_text=fallback_text)
        cache_path = self._cache_path(key)
        cached = _read_cache(cache_path)
        if cached is not None:
            self.cache_hits += 1
            return {
                "storyboard_auto": cached["text"],
                "storyboard_auto_source": cached["source"],
                "llm_error": cached.get("llm_error") or "",
            }
        return self._generate_one(unit_id=unit_id, payload=payload,
                                  fallback=fallback, cache_path=cache_path)

    def _generate_one(self, *, unit_id: str, payload: dict, fallback: dict,
                      cache_path: Path) -> dict:
        """逐单元调用 LLM（批量不可用时的兜底路径，也是单单元入口的实现）。"""
        row = None
        if self.config is None:
            row = dict(fallback, llm_error="vlm_not_configured")
        else:
            try:
                self.llm_calls += 1
                text = _post_chat(self.system_prompt, build_user_prompt(payload),
                                  self.config)
                if validate_storyboard_text(text):
                    row = dict(fallback, llm_error="invalid_output")
                else:
                    row = {
                        "storyboard_auto": text.strip(),
                        "storyboard_auto_source": "llm_brief",
                        "llm_error": "",
                    }
            except Exception as exc:  # noqa: BLE001 —— 任何 LLM 故障都必须回落
                row = dict(fallback, llm_error=_error_code(exc))
        self._store(cache_path, row)
        if row["storyboard_auto_source"] == _CACHE_SOURCE_SUCCESS:
            self.llm_units_generated += 1
        return row

    # ------------------------------------------------------------------ 批量
    def for_units(self, requests: list[dict]) -> dict:
        """一次 GET 里的**整批**处理：返回 {unit_id: 结果字典}。

        `requests` 每项：``{"unit": unit_dict, "breakdown_shots": {...},
        "fallback_text": "..."}``。

        流程：
          1. 逐单元查缓存 → 命中的直接返回（**不重复生成**）；
          2. 未命中的单元**合并成一次批量 LLM 调用**（有上限，超限分批）；
          3. 批量解析出来**逐单元校验**：某个单元不合格 → 只该单元回落；
          4. 批量整体失败（超时 / 402 / 解析不出）→ **自动回落到逐单元调用**。
        """
        results: dict[str, dict] = {}
        pending: list[dict] = []
        for request in requests or []:
            unit = request.get("unit") if isinstance(request, dict) else {}
            unit = unit if isinstance(unit, dict) else {}
            breakdown_shots = request.get("breakdown_shots") or {}
            fallback_text = request.get("fallback_text") or ""
            fallback = {
                "storyboard_auto": fallback_text,
                "storyboard_auto_source": "breakdown_fallback",
                "llm_error": "invalid_output",
            }
            unit_id = str(unit.get("id") or "")
            if self.brief is None:
                fallback.update(storyboard_auto_source="brief_unavailable_fallback",
                                llm_error="brief_unavailable")
                results[unit_id] = fallback
                continue
            shot_ids = unit_shot_ids(unit)
            if not shot_ids:
                fallback["llm_error"] = "unit_shots_unavailable"
                results[unit_id] = fallback
                continue
            payload = build_user_payload(unit, breakdown_shots, self.brief)
            key = self._key_for(payload=payload, unit_id=unit_id, shot_ids=shot_ids,
                                fallback_text=fallback_text)
            cache_path = self._cache_path(key)
            cached = _read_cache(cache_path)
            if cached is not None:
                self.cache_hits += 1
                results[unit_id] = {
                    "storyboard_auto": cached["text"],
                    "storyboard_auto_source": cached["source"],
                    "llm_error": cached.get("llm_error") or "",
                }
                continue
            pending.append({
                "unit_id": unit_id, "payload": payload, "fallback": fallback,
                "cache_path": cache_path,
            })

        if not pending:
            return results

        # 只有**一个**单元待生成时不必走批量：批量失败还要再回落到逐单元，
        # 等于白白多花一次调用（配额紧张时更要命）。单单元直接逐单元调用。
        if len(pending) == 1:
            entry = pending[0]
            results[entry["unit_id"]] = self._generate_one(
                unit_id=entry["unit_id"], payload=entry["payload"],
                fallback=entry["fallback"], cache_path=entry["cache_path"])
            return results

        generated, rejected = self._generate_batch(pending)
        # 批量整体失败（超时 / 402 / 解析不出）→ **自动回落到逐单元调用**，
        # 保证「至少能出分镜」；批量里已给出但**不合格**的单元 → 只它回落，
        # 不再单独调用（模型已经表过态了，再问一次只是重复花钱）。
        for entry in pending:
            unit_id = entry["unit_id"]
            if unit_id in generated:
                results[unit_id] = generated[unit_id]
                continue
            if unit_id in rejected:
                results[unit_id] = dict(entry["fallback"], llm_error="invalid_output")
                self._store(entry["cache_path"], results[unit_id])
                continue
            # 批量整体失败 → 回落到逐单元。**逐单元自己的错误码优先**
            # （它更具体：这一单元到底为什么失败）；
            # 只有逐单元也拿不到明确原因时，才用批量失败原因兜底。
            results[unit_id] = self._generate_one(
                unit_id=unit_id, payload=entry["payload"], fallback=entry["fallback"],
                cache_path=entry["cache_path"])
            if self.batch_error and results[unit_id]["llm_error"] == "invalid_output":
                # 逐单元也没给出更具体的原因 → 把批量失败原因带上（便于定位）。
                results[unit_id] = dict(results[unit_id],
                                        llm_error="batch_%s" % self.batch_error)
                self._store(entry["cache_path"], results[unit_id])
        return results

    def _generate_batch(self, pending: list[dict]) -> tuple[dict, set]:
        """批量调用 LLM。

        返回 ``(generated, rejected)``：
          · `generated`：{unit_id: 结果字典}——批量给出且**校验合格**的单元；
          · `rejected`：批量给出但**校验不合格**的 unit_id 集合（只它们回落）。

        批量整体失败时返回 ``({}, set())`` → 调用方逐单元回落。
        """
        if self.config is None:
            # 没配 key：不发请求（省一次注定失败的调用），交给逐单元路径统一回落。
            return {}, set()
        generated: dict[str, dict] = {}
        rejected: set = set()
        for batch in split_batch_entries(pending):
            if not batch:
                continue
            user_prompt = build_batch_user_prompt(batch)
            try:
                self.llm_calls += 1
                raw = _post_chat(self.batch_system_prompt, user_prompt, self.config)
            except Exception as exc:  # noqa: BLE001 —— 批量失败必须回落，不能抛
                self.batch_error = _error_code(exc)
                continue
            segments = parse_batch_segments(raw)
            if not segments:
                # 解析不出分段 → 整批视为失败（原因码透出给逐单元回落的 llm_error）。
                self.batch_error = "batch_parse_error"
                continue
            for entry in batch:
                unit_id = entry["unit_id"]
                text = segments.get(unit_id)
                if not text:
                    # 该单元没被写出来 → 只该单元回落（不影响同批其他单元）。
                    continue
                if validate_storyboard_text(text):
                    # 逐单元校验不合格 → 只该单元回落；不影响同批其他单元。
                    rejected.add(unit_id)
                    continue
                row = {
                    "storyboard_auto": text.strip(),
                    "storyboard_auto_source": _CACHE_SOURCE_SUCCESS,
                    "llm_error": "",
                }
                self._store(entry["cache_path"], row)
                self.llm_units_generated += 1
                generated[unit_id] = row
        return generated, rejected


# ---------------------------------------------------------------------------
# 手动失效（2026-11-30 遗留修复 ①）
# ---------------------------------------------------------------------------
def invalidate_failure_cache_for_units(root: Path, *, brief_sha: str, model: str,
                                       system_prompt: str,
                                       entries: list[dict]) -> int:
    """**按单元粒度**清掉失败缓存：只删本 Run 本单元的失败结果。

    `entries` 每项：``{"unit_id", "payload", "shot_ids", "fallback_text"}``。
    成功结果（`source == "llm_brief"`）**一律保留**（省调用）。
    返回被清理的条数。
    """
    root = Path(root)
    cache_dir = root / CACHE_REL
    if not cache_dir.is_dir():
        return 0
    removed = 0
    for entry in entries or []:
        unit_id = str(entry.get("unit_id") or "")
        if not unit_id:
            continue
        key = _cache_key(entry.get("payload") or {}, brief_sha=brief_sha,
                         unit_id=unit_id, shot_ids=entry.get("shot_ids") or [],
                         model=model, system_prompt=system_prompt,
                         fallback_text=entry.get("fallback_text") or "")
        path = cache_dir / (key + ".json")
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if not isinstance(row, dict) or row.get("source") == _CACHE_SOURCE_SUCCESS:
            continue      # 成功结果：保留（省调用）
        try:
            path.unlink()
            removed += 1
        except OSError:
            continue
    return removed


def build_cache_entries(*, brief: dict, unit_ids: list, plan_units: dict,
                        breakdown_shots: dict, fallback_builder) -> list[dict]:
    """装配「本 Run 各单元的缓存条目」（供失效端点与测试共用同一条路径）。

    **为什么要有这个函数**：缓存键是 sha256，单元粒度的失效必须用**完全一致**的
    输入材料重算键。视图与测试若各算各的，材料差一点就会算不出同一个键。
    这里把「单元 → payload / shot_ids / fallback_text」收在一处，
    视图和测试都走它 → 键必然一致。

    `fallback_builder(unit_plan, breakdown_shots)` → 回落文本（视图里的
    `_canvas_storyboard_auto`）。
    """
    entries = []
    for uid in unit_ids or []:
        unit_plan = plan_units.get(uid) or {}
        entries.append({
            "unit_id": str(uid),
            "payload": build_user_payload(unit_plan, breakdown_shots, brief),
            "shot_ids": unit_shot_ids(unit_plan),
            "fallback_text": fallback_builder(unit_plan, breakdown_shots),
        })
    return entries
