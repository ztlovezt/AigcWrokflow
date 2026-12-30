"""Run 展示编号（两条轨道统一口径，2026-11-26）。

**为什么要单独一个模块**：展示编号是**业务语言**（「复刻·持械入宋#113」），
而 `Run.id` 是**工程主键**。把「怎么拼这句话」放在一处，前端就不会各拼各的——
两条轨道一旦各拼各的，很快就会漂移成「扫榜 Run#91」和「复刻 Run#113」
这种分不清彼此的编号（用户反馈的原始问题）。

**规则（用户口径，2026-11-26）**：
  · 复刻任务：`复刻 + 作品名简称 + 编号`
  · 扫榜任务：`扫榜 + 作品名简称 + 编号`

**作品名简称的取法**（统一在 `work_title` 里，前端不自己猜）：
  1. 复刻轨：`params.brief_path` 所在目录名（批次目录 `T1-20261123-持械入宋`
     → 去掉 `T1-` 与日期段 → `持械入宋`）；没有 brief 时退回 `params.source_path`
     的文件名（去扩展名）。
  2. 扫榜轨：`params.task_id`（同上处理）；取不到时从 N7 产物 / 采集卡里找；
     再取不到就用 `params.platform` 或 `stage` 兜底。
  3. **去副标题**：作品名里的冒号及之后（「持械入宋：第一季」→「持械入宋」）——
     简称要能在列表里一眼扫出，不能半行被截断。
  4. 长度上限 `MAX_TITLE_CHARS`（默认 12 个汉字），超出截断并加省略号。
"""
from __future__ import annotations

import re
from pathlib import Path

#: 展示编号的最大长度（汉字数）。
MAX_TITLE_CHARS = 12

#: 批次目录名 / task_id 的形如 `T1-20261123-持械入宋`。
_BATCH_RE = re.compile(r"^[A-Z]\d+-\d{8}-(?P<title>.+)$")
#: 日期前缀（独立出现时剥掉）。
_DATE_PREFIX_RE = re.compile(r"^\d{8}[-_]?")
#: 作品名里的副标题分隔符（冒号及之后不算简称）。
_SUBTITLE_RE = re.compile(r"[：:｜|].*$")
#: 书名号 / 引号（作品名外围的装饰，去掉）。
_QUOTE_RE = re.compile(r"[《》〈〉「」『』\"'“”‘’]")


def _clean_title(raw: str) -> str:
    """把原始串清洗成「作品名简称」。"""
    s = (raw or "").strip()
    if not s:
        return ""
    # 批次目录 / task_id：`T1-20261123-持械入宋`
    m = _BATCH_RE.match(s)
    if m:
        s = m.group("title")
    else:
        s = _DATE_PREFIX_RE.sub("", s)
    # 去掉副标题（「持械入宋：第一季」→「持械入宋」）
    # **顺序要紧**：先把书名号去掉，冒号才暴露在串首侧；否则
    # 「《持械入宋：第一季》」里的冒号被书名号包着，正则会从书名号内部截断。
    s = _QUOTE_RE.sub("", s).strip()
    s = _SUBTITLE_RE.sub("", s).strip()
    # 去掉常见括号后缀
    s = re.sub(r"[（(].*?[)）]", "", s).strip()
    s = s.strip(" ·-—_")
    # 抖音式标题后缀（#话题 #标签）——简称里不要
    s = re.split(r"\s*#", s)[0].strip()
    if len(s) > MAX_TITLE_CHARS:
        s = s[:MAX_TITLE_CHARS].rstrip() + "…"
    return s


def _from_brief_path(run) -> str:
    """复刻轨：作品名来自 brief 所在批次目录名。"""
    rel = str((run.params or {}).get("brief_path") or "")
    if not rel:
        return ""
    # `output/cards/T1-20261123-持械入宋/对标卡-dy-xxx_confirmed_brief.json`
    #        → 目录名 `T1-20261123-持械入宋`
    parts = [p for p in Path(rel).parts if p]
    for p in reversed(parts[:-1]):
        cleaned = _clean_title(p)
        if cleaned:
            return cleaned
    return ""


def _from_source_path(run) -> str:
    """复刻轨兜底：源视频文件名。"""
    rel = str((run.params or {}).get("source_path") or "")
    if not rel:
        return ""
    stem = Path(rel).stem
    return _clean_title(stem)


def work_title(run) -> str:
    """该 Run 的**作品名简称**（两轨统一口径）。取不到时返回空串。"""
    params = run.params or {}

    # 复刻轨（R / T5）：brief 路径 → 源文件名
    if getattr(run, "pipeline_key", ""):
        return _from_brief_path(run) or _from_source_path(run)

    # 扫榜轨（T1–T4）：task_id → 批次目录 → platform/stage 兜底
    for raw in (params.get("task_id"), params.get("batch")):
        cleaned = _clean_title(str(raw or ""))
        if cleaned:
            return cleaned
    title = _clean_title(str(params.get("title") or params.get("work_title") or ""))
    if title:
        return title
    # 兜底：platform / stage——但不要把 `P0` 这种阶段代号当作品名（读起来像
    # 「扫榜P0#112」，既不像作品名也不像阶段）。宁可退回「未命名」。
    for raw in (params.get("platform"),):
        cleaned = _clean_title(str(raw or ""))
        if cleaned and not re.match(r"^P\d+$", cleaned):
            return cleaned
    return ""


def track_of(run) -> str:
    """该 Run 属于哪条轨道：`remake`（R / T5）或 `collect`（T1–T4）。"""
    return "remake" if getattr(run, "pipeline_key", "") else "collect"


def display_name(run) -> str:
    """Run 的展示编号：`复刻·持械入宋#113` / `扫榜·持械入宋#91`。

    规则来自用户口径（2026-11-26）：
      · 复刻任务统一为「复刻 + 作品名简称 + 编号」；
      · 扫榜任务统一为「扫榜 + 作品名简称 + 编号」。
    编号用 **Run 自己的 id**——保证唯一与可回查。
    """
    prefix = "复刻" if track_of(run) == "remake" else "扫榜"
    title = work_title(run)
    if title:
        return "%s·%s#%s" % (prefix, title, run.id)
    # 没有作品名（还没绑定作品）：用「前缀 + 未命名 + 编号」，别拿阶段代号冒充作品名
    return "%s·未命名#%s" % (prefix, run.id)
