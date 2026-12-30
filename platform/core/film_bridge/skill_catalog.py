"""P5-01 / T-11 · **逐阶段技能勾选注入**（71 项导演增强目录）。

== 口径（与 C5 / C6 同一纪律）==

* **唯一事实源**：fork 侧 `toonflow/data/skills/film-expert-catalog/`
  （71 条 catalog + 13 份分类正文）；本模块**只解析**，不复制正文到平台仓。
* **零上下文保证**：平台侧**只**读取 `agent_skill_selection` 里**作者已勾选**的
  条目 id；未勾选的条目**根本不被读入**（不是「靠约定不读」，是**读不到**）。
* **按 id 解析**：出稿时平台按 id 自行从正文库提取方法全文 ——
  Agent 无法通过写入任意文本往提示词里塞指令。
* **逐阶段持久化**：勾选按 `{stage: [item_id]}` 存 `ProjectRegistry.meta`
  （`agent_skill_selection`，白名单只增 key，与 `agent_knowledge` 同通道）。
* **编号即阶段**：`00-`=通用；`01-`…`09-` 对应 S01…S09（`06-` 故意留空）；
  勾选允许跨阶段引用，但**解析时如实标注**该项的常用阶段（不静默改归属）。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from django.conf import settings

CATALOG_VERSION = "1.0.0"
SELECTION_KEY = "agent_skill_selection"
MAX_PICKS_PER_STAGE = 10

_ITEM_ID = re.compile(r"^\d{2}-[A-Z]$")
_ROW = re.compile(r"^\| *(\d{2}-[A-Z]) *\| *([^|]+?) *\| *([^|]+?) *\| *([^|]+?) *\| *$")
_SECTION = re.compile(r"^## +(.+?)（(\d+) 项）\s*$")
_LIB_SECTION = re.compile(r"^## +(\d{2}-[A-Z]) +(.+?)\s*$")

#: 目录小节（中文名）→ 正文库文件名。
CATEGORY_FILES = {
    "摄影与镜头": "photographyAndCamera.md",
    "光色与导演风格": "lightingAndStyle.md",
    "创作节奏与分析": "rhythmAndAnalysis.md",
    "人物身份与造型": "characterIdentity.md",
    "场景与空间": "settingAndSpace.md",
    "世界与能力规则": "worldAndPowers.md",
    "对白与声音": "dialogueAndSound.md",
    "表演与动作": "performanceAndAction.md",
    "连续性与一致性": "continuity.md",
    "白模与分镜预演": "whiteboxAndStoryboard.md",
    "真人与画面质感": "liveActionAndTexture.md",
    "打斗与特效": "combatAndEffects.md",
    "视频生成与返修": "generationAndRepair.md",
}

#: 编号前缀 → 常用阶段（`00-` 通用；`06-` 故意留空）。
PREFIX_STAGE = {
    "00": "通用", "01": "S01", "02": "S02", "03": "S03", "04": "S04",
    "05": "S05", "07": "S07", "08": "S08", "09": "S09",
}


class SkillCatalogError(Exception):
    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def catalog_root() -> Path:
    return Path(settings.WORKSPACE_ROOT) / "toonflow" / "data" / "skills" / "film-expert-catalog" / "references"


def load_catalog(expected_count: int | None = 71) -> list[dict]:
    """解析 `catalog.md` 的目录条目（编号/中文名/英文名/一句用途/分类/常用阶段）。

    `expected_count`：结构完整性硬校验（默认 71；测试用小目录时传入对应条数）。
    """
    root = catalog_root()
    catalog_md = root / "catalog.md"
    if not catalog_md.exists():
        raise SkillCatalogError("catalog_missing", "技能目录不存在：%s" % catalog_md)
    text = catalog_md.read_text(encoding="utf-8-sig")
    items: list[dict] = []
    category = ""
    for line in text.splitlines():
        section = _SECTION.match(line)
        if section:
            # 小节标题带「一、」序数前缀，映射正文库前剥离。
            category = re.sub(r"^[一二三四五六七八九十]+、", "", section.group(1).strip())
            continue
        row = _ROW.match(line)
        if row:
            item_id, name_cn, name_en, summary = (part.strip() for part in row.groups())
            prefix = item_id[:2]
            items.append({
                "id": item_id,
                "name_cn": name_cn,
                "name_en": name_en,
                "summary": summary,
                "category": category,
                "library_file": CATEGORY_FILES.get(category, ""),
                "preferred_stage": PREFIX_STAGE.get(prefix, "通用"),
            })
    if expected_count is not None and len(items) != expected_count:
        raise SkillCatalogError("catalog_count_mismatch",
                                "技能目录解析出 %d 条 ≠ %d（结构已变化，需复核解析器）"
                                % (len(items), expected_count))
    return items


def _library_sections(file_path: Path) -> dict[str, str]:
    """把一份正文库文件切成 `{item_id: 正文}`（按 `## 编号 标题` 分节）。"""
    text = file_path.read_text(encoding="utf-8-sig")
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        heading = _LIB_SECTION.match(line)
        if heading:
            current = heading.group(1)
            sections[current] = [line]
        elif current is not None:
            sections[current].append(line)
    return {key: "\n".join(lines).strip() for key, lines in sections.items()}


def resolve_items(item_ids: list[str]) -> list[dict]:
    """按 id 从正文库解析方法全文（**只**解析传入的 id —— 零上下文保证的实现）。"""
    catalog = {item["id"]: item for item in load_catalog()}
    resolved: list[dict] = []
    for item_id in item_ids:
        meta = catalog.get(item_id)
        if meta is None:
            raise SkillCatalogError("unknown_skill", "未知的技能编号：%s" % item_id)
        if not meta["library_file"]:
            raise SkillCatalogError("library_mapping_missing", "技能 %s 的分类未映射正文库" % item_id)
        file_path = catalog_root() / "library" / meta["library_file"]
        if not file_path.exists():
            raise SkillCatalogError("library_missing", "正文库文件不存在：%s" % meta["library_file"])
        text = _library_sections(file_path).get(item_id, "")
        if not text:
            raise SkillCatalogError("skill_body_missing", "技能 %s 在 %s 中无正文" % (item_id, meta["library_file"]))
        resolved.append({**meta, "body": text, "body_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()})
    return resolved


def skill_block(selection: list[str] | dict, stage_id: str) -> str:
    """装配某阶段的技能注入段（出稿提示词 user 段的一部分）。

    `selection`：本项目 `agent_skill_selection`（`{stage: [item_id]}`）。
    本阶段勾选为空 ⇒ 返回空串（**提示词逐字不变**，与 knowledge_block 同纪律）。
    """
    if not isinstance(selection, dict):
        return ""
    picks = selection.get(stage_id) or selection.get(stage_id.upper()) or []
    if not picks:
        return ""
    resolved = resolve_items([str(item) for item in picks])
    lines = [
        "",
        "作者为本阶段勾选的拍摄方法（方法不是结论；与已确认事实冲突时，服从事实）：",
    ]
    for item in resolved:
        note = "" if item["preferred_stage"] in (stage_id, "通用") else (
            "（**常用阶段为 %s**，此处为作者主动跨阶段引用）" % item["preferred_stage"])
        lines.append("### %s %s（%s）%s\n%s" % (
            item["id"], item["name_cn"], item["name_en"], note, item["body"]))
    return "\n\n".join(lines)


def validate_selection_shape(value) -> dict[str, list[str]]:
    """校验 `{stage: [item_id]}` 结构（id 形态在此校验；id 存在性由 resolve 校验）。"""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise SkillCatalogError("invalid_selection", "技能勾选必须是 {阶段: [编号]} 对象")
    out: dict[str, list[str]] = {}
    for stage, ids in value.items():
        stage_key = str(stage).strip().upper()
        if not re.match(r"^S0[1-9]$", stage_key):
            raise SkillCatalogError("invalid_stage", "技能勾选的阶段必须是 S01–S09：%s" % stage)
        if not isinstance(ids, list) or len(ids) > MAX_PICKS_PER_STAGE:
            raise SkillCatalogError("too_many_picks", "每阶段最多勾选 %d 项" % MAX_PICKS_PER_STAGE)
        cleaned = []
        for item in ids:
            item_id = str(item).strip().upper()
            if not _ITEM_ID.match(item_id):
                raise SkillCatalogError("invalid_skill_id", "技能编号形态无效：%s" % item)
            if item_id not in cleaned:
                cleaned.append(item_id)
        out[stage_key] = cleaned
    return out


def selection_payload(selection: dict[str, list[str]]) -> dict:
    """把勾选解析成**注入载荷**（供 hash 与审计）：逐阶段正文清单 + 总 hash。"""
    stages_payload: dict[str, dict] = {}
    for stage in sorted(selection):
        ids = selection[stage]
        if not ids:
            continue
        resolved = resolve_items(ids)
        stages_payload[stage] = {
            "item_ids": ids,
            "items": [{"id": item["id"], "name_cn": item["name_cn"],
                       "body_sha256": item["body_sha256"]} for item in resolved],
            "block_sha256": hashlib.sha256(
                "\n".join(item["body"] for item in resolved).encode("utf-8")).hexdigest(),
        }
    canonical = json.dumps(stages_payload, ensure_ascii=False, sort_keys=True)
    return {
        "catalog_version": CATALOG_VERSION,
        "stages": stages_payload,
        "payload_hash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    }
