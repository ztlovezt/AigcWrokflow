"""本地知识库：**索引 / 检索 / 取可借内容**（P5-03 / C6）。

**为什么在平台侧**：出稿提示词由平台装配（`generation.build_stage_prompt`），
只有平台能安全地把「作者已勾选」的方法送进 prompt —— 若由别处传入**自由文本**，
就等于给 prompt 开了注入的口子。⇒ 平台**只按 id 解析内容**，项目里存的是 id，不是文本。

**三态**（对齐洋子 `film-knowledge-bridge` 的 A/B/C）：

* **A 关闭** —— 不检索，知识库完全不出现；
* **B 智能匹配** —— 方法书 + 参考作品（**只取可借部分**），返回 3–5 条候选；
* **C 只查方法书** —— 只返回 `kind: method` 的条目，**参考作品整条排除**。

**知识库文件格式**::

    ---
    title: 标题
    kind: method | reference
    stages: [S01, S04]     # 适用阶段（缺省 = 全阶段）
    ---

    ## 可借
    ……方法正文……

    ## 不可借
    ……剧情与台词……

`kind: reference` 的文件里，只有「可借」段落会被检索命中并进入上下文；
剧本文本、剧情与对白一律被过滤（**只查方法书**这条要求在这里落地）。

**零上下文保证**：平台侧**只**读取 `ProjectRegistry.meta["agent_knowledge"]["picks"]`
里的 id；未勾选 ⇒ 没有任何读取路径 ⇒ 结构上不可能泄漏进 prompt。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from django.conf import settings

#: 知识库根目录（可用环境变量 `FILM_KNOWLEDGE_DIR` 或 settings 覆盖）。
#: ⚠️ **每次调用现取** —— 导入时绑定的常量在 settings 被改后就是陈旧的
#: （测试用临时库、或运行期改配置时都会读到旧路径）。
def knowledge_dir() -> Path:
    configured = getattr(settings, "KNOWLEDGE_DIR", "") or os.environ.get("FILM_KNOWLEDGE_DIR", "")
    if configured:
        return Path(configured).resolve()
    return Path(getattr(settings, "WORKSPACE_ROOT", ".")) / "toonflow" / "data" / "knowledge"


KNOWLEDGE_DIR = knowledge_dir()

#: 三态。
KNOWLEDGE_MODES = ("A", "B", "C")
DEFAULT_KNOWLEDGE_MODE = "A"

#: 单条可借内容的最大长度（注入 prompt 的上限，防止把整本书塞进去）。
MAX_BORROWABLE_CHARS = 1200

_FRONTMATTER_KEY = re.compile(r"^([A-Za-z][\w-]*):\s*(.*)$")
#: 标题里出现这些词 ⇒ 该段落**不可借**（剧本文本/剧情/台词）。
_NOT_BORROWABLE_TITLE = re.compile(r"不可借|仅供判断|剧情|台词|正文原文|剧本全文")


class KnowledgeError(Exception):
    """知识库读取失败（fail-closed）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _parse_frontmatter(content: str) -> tuple[dict, str]:
    if not content.startswith("---"):
        return {}, content
    end = content.find("\n---", 3)
    if end < 0:
        return {}, content
    meta: dict = {}
    for line in content[3:end].split("\n"):
        match = _FRONTMATTER_KEY.match(line.strip())
        if match:
            meta[match.group(1)] = match.group(2).strip()
    body_start = content.find("\n", end + 1)
    return meta, (content[body_start + 1:] if body_start >= 0 else "")


def _split_sections(body: str) -> list[tuple[str, str, bool]]:
    """把正文按二级标题切段 → `[(标题, 正文, 是否可借)]`。"""
    sections: list[tuple[str, str, bool]] = []
    title = ""
    buffer: list[str] = []
    borrowable = True
    started = False

    def flush() -> None:
        if started:
            sections.append((title, "\n".join(buffer).strip(), borrowable))

    for line in body.split("\n"):
        heading = re.match(r"^##\s+(.*)$", line)
        if heading:
            flush()
            title = heading.group(1).strip()
            borrowable = not _NOT_BORROWABLE_TITLE.search(title)
            buffer = []
            started = True
            continue
        if started:
            buffer.append(line)
    flush()
    return sections


def parse_knowledge_file(entry_id: str, content: str) -> dict:
    """解析一个知识库文件 → 条目（**不可借段落在此被过滤掉**）。"""
    meta, body = _parse_frontmatter(content)
    kind = "reference" if meta.get("kind") == "reference" else "method"
    # `stages: [S01, S04]` / `stages: S01 S04` / `stages: "S01,S04"` 都要认。
    stages = [
        item.strip("[]\"'").upper()
        for item in re.split(r"[,\s]+", meta.get("stages", ""))
        if item.strip("[]\"'")
    ]
    sections = _split_sections(body)
    borrowable_sections = [section for section in sections if section[2]]
    filtered_sections = [section for section in sections if not section[2]]
    if kind == "method":
        borrowable = body.strip()
    else:
        borrowable = "\n\n".join(
            "## %s\n%s" % (section[0], section[1]) for section in borrowable_sections
        ).strip()
    return {
        "id": entry_id,
        "title": meta.get("title") or entry_id,
        "kind": kind,
        "stages": stages,
        "borrowable": borrowable,
        "borrowable_sections": len(borrowable_sections),
        "filtered_sections": len(filtered_sections),
    }


def _markdown_files(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    files: list[str] = []
    for path in sorted(root.rglob("*.md")):
        files.append(path.relative_to(root).as_posix())
    return files


def build_index(root: Path | None = None) -> list[dict]:
    """建索引（读全库）。库不存在 ⇒ 返回空列表（**不是错误**：知识库是可选的）。"""
    base = Path(root) if root else knowledge_dir()
    entries: list[dict] = []
    for relative in _markdown_files(base):
        try:
            # `utf-8-sig`：兼容 Windows 编辑器写入的 UTF-8 BOM —— 带 BOM 时
            # 首行不是 `---`，frontmatter 会被整段漏读（title/kind/stages 全丢）。
            content = (base / relative).read_text(encoding="utf-8-sig")
        except OSError:
            continue
        entries.append(parse_knowledge_file(relative, content))
    return entries


def _score(entry: dict, query: str, stage: str | None) -> int:
    terms = [term for term in re.split(r"\s+", (query or "").lower()) if term]
    if not terms:
        return 0
    title = entry["title"].lower()
    body = entry["borrowable"].lower()
    score = 0
    for term in terms:
        if term in title:
            score += 4
        score += min(body.count(term), 5)
    if stage:
        if entry["stages"] and stage.upper() in entry["stages"]:
            score += 6
        elif entry["stages"]:
            score -= 2
    return score


def _pick_snippet(body: str, query: str) -> tuple[str, str]:
    """从可借正文里挑一段最相关的片段。"""
    terms = [term for term in re.split(r"\s+", (query or "").lower()) if term]
    best_text = ""
    best_section = ""
    best_score = -1
    for raw in re.split(r"\n(?=##\s)", body):
        heading = re.match(r"^##\s+(.*)$", raw)
        section = heading.group(1).strip() if heading else ""
        text = raw[raw.find("\n") + 1:] if heading else raw
        lower = raw.lower()
        score = 0
        for term in terms:
            if term in section.lower():
                score += 4
            score += min(lower.count(term), 5)
        if score > best_score:
            best_score = score
            best_section = section
            best_text = text.strip()[:600]
    return best_text, best_section


def search(mode: str, query: str, stage: str | None = None, limit: int | None = None) -> list[dict]:
    """检索候选。

    * **A** ⇒ 直接返回空（**不读任何文件**）；
    * **C** ⇒ 只返回 `kind: method`（参考作品整条排除）；
    * **B** ⇒ 方法书 + 参考作品（只取可借段落）。
    """
    key = (mode or "A").strip().upper()
    if key not in KNOWLEDGE_MODES:
        raise KnowledgeError("invalid_knowledge_mode", "知识库三态只能是 %s" % " / ".join(KNOWLEDGE_MODES))
    if key == "A":
        return []
    entries = build_index()
    cap = limit if limit and limit > 0 else (5 if key == "B" else 8)
    results: list[dict] = []
    for entry in entries:
        if key == "C" and entry["kind"] != "method":
            continue
        if stage and entry["stages"] and stage.upper() not in entry["stages"]:
            continue
        score = _score(entry, query, stage)
        if score <= 0:
            continue
        snippet, section = _pick_snippet(entry["borrowable"], query)
        results.append({
            "id": entry["id"],
            "title": entry["title"],
            "kind": entry["kind"],
            "stages": entry["stages"],
            "section": section,
            "snippet": snippet,
            "score": score,
            "filtered_sections": entry["filtered_sections"],
        })
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:cap]


def resolve_picks(picks: list[str], stage: str | None = None) -> list[dict]:
    """把**作者已勾选的 id** 解析成可注入的内容（**只解析，不执行**）。

    * id 不在库里 ⇒ 跳过（不报错：库可能被作者改过）；
    * 阶段不适用 ⇒ 跳过；
    * 每条最多 `MAX_BORROWABLE_CHARS` 字。
    """
    wanted = [item for item in (picks or []) if isinstance(item, str) and item.strip()]
    if not wanted:
        return []
    entries = {entry["id"]: entry for entry in build_index()}
    resolved: list[dict] = []
    for entry_id in wanted:
        entry = entries.get(entry_id.strip())
        if entry is None:
            continue
        if stage and entry["stages"] and stage.upper() not in entry["stages"]:
            continue
        text = entry["borrowable"].strip()[:MAX_BORROWABLE_CHARS]
        if not text:
            continue
        resolved.append({
            "id": entry["id"],
            "title": entry["title"],
            "kind": entry["kind"],
            "source": "本地知识库 · %s" % entry["id"],
            "text": text,
        })
    return resolved
