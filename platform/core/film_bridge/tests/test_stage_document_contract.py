"""为**全部九个阶段**补上「完整交付稿」契约（2026-12-16）。

== 为什么需要这个文件 ==
昨天（批次 A/B/C）做的是「**方法论装配**」—— 把洋子技能包进 system 段。
但**交付契约层**没动：各阶段的 `output_schema` 仍是填表 JSON，
洋子要的「完整 markdown 文档 + 版本卡」被 schema 的 fail-closed 守卫压过去了
⇒ 方法论装配了却看不出效果。

本文件把 `document`（完整交付稿）接到 S01–S09，
并锁住三条：
1. 九个阶段都要求 `document`；
2. `description` 指向**该阶段自己的**洋子输出规范（不许各阶段各写一套）；
3. 出网预算按阶段分级（带 `document` 的才给大预算）。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from core.film_bridge import generation, stages

#: 仓库根（platform/core/film_bridge/tests/ → 上三级）
REPO_ROOT = Path(__file__).resolve().parents[4]

STAGE_IDS = ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09")

#: 各阶段方法论包（来自 `config/film/stage-methodology.json`）——
#: `document` 的描述必须指向**本阶段**的输出规范，不许串包。
EXPECTED_PACKAGE = {
    "S01": "film-synopsis",
    "S02": "film-characters",
    "S03": "film-worldbuilding",
    "S04": "film-treatment",
    "S05": "film-screenplay",
    "S06": "film-stress-test",
    "S07": "film-lira-assets",
    "S08": "film-acting",
    "S09": "film-cinedance",
}


@pytest.mark.parametrize("stage_id", STAGE_IDS)
def test_every_stage_requires_document(stage_id):
    """九个阶段都要 `document`（完整交付稿）—— 少一个就有阶段仍是填表 JSON。"""
    schema = stages.load_stage(stage_id).output_schema
    assert "document" in (schema.get("required") or []), "%s 缺 document" % stage_id
    prop = schema["properties"]["document"]
    assert prop["type"] == "string" and prop["minLength"] == 1


@pytest.mark.parametrize("stage_id", STAGE_IDS)
def test_document_description_points_to_own_methodology(stage_id):
    """描述必须指向**本阶段**的洋子技能包（不许串包、不许各写一套）。

    ⚠️ 2026-12-17 修正：原断言只查「描述里出现了 `<包>/references/source.md`」
    ⇒ **悬空引用查不出来**（2026-12-16 的九阶段描述全都指向
    `source.md` 的「输出格式与版本交接卡」，而洋子 9 个包里**只有 3 个**
    真有那一节 ⇒ 描述指向不存在的内容）。
    现在改为：**描述指向的文件必须真实存在，且文件里必须有输出契约小节**。
    """
    desc = stages.load_stage(stage_id).output_schema["properties"]["document"]["description"]
    package = EXPECTED_PACKAGE[stage_id]
    # 描述里引用的技能包路径（形如 `film-synopsis/references/source.md`）
    assert package in desc
    for other_id, other_pkg in EXPECTED_PACKAGE.items():
        if other_id != stage_id:
            assert other_pkg not in desc, "%s 的描述串到了 %s" % (stage_id, other_pkg)
    # 描述指向的输出契约文件必须**真实存在**且含输出契约小节。
    match = re.search(r"（([a-z-]+/references/[a-zA-Z-]+\.md)）", desc)
    assert match, "%s 的描述没有指向具体的输出契约文件" % stage_id
    relative = match.group(1)
    assert relative.startswith(package + "/"), \
        "%s 的描述指向了别的包的输出契约：%s" % (stage_id, relative)
    target = REPO_ROOT / "config" / "film" / "yoko-skills" / relative
    assert target.is_file(), "输出契约文件不存在：%s（描述是悬空引用）" % target
    assert "输出格式与版本交接卡" in target.read_text(encoding="utf-8"), \
        "输出契约文件里没有「输出格式与版本交接卡」小节：%s" % target
    assert "版本卡" in desc


@pytest.mark.parametrize("stage_id", STAGE_IDS)
def test_document_stage_gets_big_budget(stage_id):
    """带 `document` 的阶段都要大出网预算（1024 写不下完整稿，实测会被截断）。

    S07 的交付稿体量更大（完整资产清单 + 同样的 `yoko-assets` 块）⇒ 单独更高。
    """
    budget = generation._stage_max_tokens(stages.load_stage(stage_id))
    if stage_id == "S07":
        assert budget == generation.S07_MAX_TOKENS
    else:
        assert budget == generation.DOCUMENT_STAGE_MAX_TOKENS


def test_schema_hint_keeps_paren_balanced_for_every_stage():
    """九阶段的字段提示**括号都要本行闭合**（跨行不闭合 ⇒ 模型照抄字段名 ⇒ JSON 坏）。"""
    for stage_id in STAGE_IDS:
        hint = generation._schema_hint(stages.load_stage(stage_id).output_schema)
        for line in hint.split("\n"):
            assert line.count("(") == line.count(")"), "%s 的提示行括号不闭合：%s" % (stage_id, line)
