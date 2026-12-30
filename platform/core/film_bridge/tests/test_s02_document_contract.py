"""S02「完整交付稿」契约（2026-12-16）。

对应负责人反馈：我方 S02 角色圣经与洋子的差距很大（洋子是**完整 markdown
角色圣经 + 版本卡**，我方只有 4 个短字段的 JSON）。本文件锁住三处修复：

1. `output_schema` 增加 `document`（完整交付稿）字段；
2. `_schema_hint` 的**括号必须本行闭合**（跨行不闭合会让模型把字段名当模板照抄，
   JSON 直接坏掉 —— S02 实测）；
3. 带 `document` 的阶段要拿到足够的出网预算（默认 1024 写不下完整稿，实测被截断）。
"""
from __future__ import annotations

import pytest

from core.film_bridge import generation, stages


def test_s02_schema_requires_document():
    """S02 产物必须带 `document`（完整交付稿），否则等于没修。"""
    schema = stages.load_stage("S02").output_schema
    assert "document" in (schema.get("required") or [])
    assert schema["properties"]["document"]["type"] == "string"
    assert schema["properties"]["document"]["minLength"] == 1


def test_schema_hint_closes_paren_on_same_line():
    """括号**必须本行闭合** —— 否则模型把字段名当数组元素照抄（S02 实测坏 JSON）。"""
    hint = generation._schema_hint(stages.load_stage("S02").output_schema)
    lines = hint.split("\n")
    first = lines[0]
    assert first.count("(") == first.count(")"), "第一行的括号没闭合：%s" % first
    assert "每项必含：name, facial_features, hairstyle, clothing)" in first
    # 子字段列表是**独立行**，不再被塞进括号里。
    assert any(line.strip().startswith("- name (string)") for line in lines[1:])


def test_schema_hint_carries_property_description():
    """schema 的 `description` 必须进提示词（否则模型不知道 `document` 该写什么）。"""
    hint = generation._schema_hint(stages.load_stage("S02").output_schema)
    # 描述是**九阶段统一模板**：指向本阶段方法论的输出规范 + 版本卡要求。
    assert "film-characters/references/source.md" in hint
    assert "输出格式与版本交接卡" in hint
    assert "版本卡（02 角色圣经）" in hint


def test_schema_hint_carries_description_for_every_stage():
    """九个阶段的 `document` 描述都要进提示词（否则模型不知道该写什么）。"""
    for stage_id in ("S01", "S02", "S03", "S04", "S05",
                     "S06", "S07", "S08", "S09"):
        hint = generation._schema_hint(stages.load_stage(stage_id).output_schema)
        assert "输出格式与版本交接卡" in hint, "%s 的 document 描述没进提示词" % stage_id


def test_document_stage_gets_bigger_token_budget():
    """带 `document` 的阶段要更多出网预算；其它阶段维持 1024。"""
    assert generation._stage_max_tokens(stages.load_stage("S02")) == \
        generation.DOCUMENT_STAGE_MAX_TOKENS


def test_stage_without_document_keeps_default_budget():
    """没有 `document` 的阶段维持默认 1024（预算只按需放开）。"""
    class _Bare:
        output_schema = {"properties": {"x": {"type": "string"}}}
    assert generation._stage_max_tokens(_Bare()) == 1024


def test_extract_json_tolerates_trailing_text():
    """模型在 JSON 之后追加文字/围栏时，第一个完整对象仍要能取出来。"""
    payload = generation._extract_json(
        '{"characters": [], "document": "x"}\n\n```markdown\n# 角色圣经\n```')
    assert payload["document"] == "x"


def test_extract_json_still_rejects_garbage():
    """真垃圾输出仍要报错（不许因为放宽前缀解析就什么都收）。"""
    with pytest.raises(Exception):
        generation._extract_json("这不是 JSON")


@pytest.mark.django_db
def test_s02_payload_without_document_is_rejected():
    """缺 `document` 的 S02 产物**必须被 schema 层拒**（fail-closed）。"""
    stage = stages.load_stage("S02")
    with pytest.raises(stages.StageRejected):
        stages.validate_stage("S02", {
            "characters": [{
                "name": "老陈",
                "facial_features": "沟壑纵横的脸",
                "hairstyle": "花白短发",
                "clothing": "灰布工装",
            }],
        })
