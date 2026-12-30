"""P4 · 落实清单 ③ 与 ④：brief 接入提示词 + 通用系统提示词模板（LLM 拓展）。

**验收口径**：
1. **③ 生成用槽位**：brief 的创作槽位覆盖 content_map 的同名槽位；
   `content_map.slots` 原值保留可对照；缺 brief / 占位 → 回落并标
   `fallback_to_content_map`；**绝不**产出占位内容；
2. **④ 片源类型识别**：可解释（带依据）、可复算；
3. **④ LLM 拓展**：不可用 → 回落中性模板（`template_fallback` + `llm_error`），
   且**六段齐全**；可用 → `llm_expanded` 且与模板**不同**（网络测试默认跳过）；
4. **本地校验器**：能拒绝「缺段 / 含中文 / 段落顺序错 / 参考图顺序错 /
   时间段写法 / 自造保留程度词」的 LLM 输出；
5. **中性模板**：六段齐全、无中文、无时间段写法、无某一部片的专属意象。
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from django.test import SimpleTestCase, TestCase

from core import creative_slots

#: 仓库根（platform/core/ → 仓库根）
ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "_tools" / "remake"

#: **真实** Run#118 brief（N7 confirmed brief，8 镜全高风险）。
REAL_BRIEF_REL = ("output/cards/T1-20261111-马尔芙小姐/"
                  "对标卡-dy-7694187934047636736_confirmed_brief.json")
#: Run#118 的真实拆解产物（含 VLM 逐镜描述）。
REAL_BREAKDOWN_REL = "out/runs/run-118/decompose/breakdown.json"


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _load_modules():
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    import build_workflow_from_units
    import content_abstraction
    import prompt_expander
    return build_workflow_from_units, content_abstraction, prompt_expander


class _RealDataMixin:
    @classmethod
    def setUpClass(cls):
        cls.bw, cls.ca, cls.pe = _load_modules()
        cls.brief = _load(REAL_BRIEF_REL)
        cls.bd = _load(REAL_BREAKDOWN_REL)
        cls.cm = cls.ca.build(cls.bd)
        cls.transform = creative_slots.transform(cls.brief)

    def prompt_slots(self):
        return creative_slots.merge_prompt_slots(self.cm["slots"], self.transform["slots"])


# ============================================================== ③ 生成用槽位
class PromptSlotsMergeTest(_RealDataMixin, SimpleTestCase):
    """③ brief 的创作槽位覆盖 content_map 的同名槽位。"""

    def test_creative_slots_come_from_brief(self):
        ps, prov = self.prompt_slots()
        for key in ("subject", "wardrobe", "setting"):
            self.assertEqual(prov[key]["source"], "brief_transform",
                             "%s should come from the brief" % key)
            self.assertFalse(prov[key]["fallback"], "%s must not fall back" % key)
            self.assertTrue(prov[key]["brief_value_en"], "%s needs an English phrase" % key)

    def test_prompt_slots_are_not_the_original_film(self):
        """Run#118 的原片事实是「灰发男孩 / 深色学院风外套 / 石质走廊」——
        生成用槽位**不得**还是这一套。"""
        ps, _ = self.prompt_slots()
        for key in ("subject", "wardrobe", "setting"):
            value = str(ps[key]["value"]).lower()
            self.assertNotIn("grey-haired boy", value)
            self.assertNotIn("academy-style coat", value)
            self.assertNotIn("stone corridor", value)

    def test_brief_content_is_present(self):
        ps, _ = self.prompt_slots()
        self.assertIn("sorceress", str(ps["subject"]["value"]).lower())
        self.assertIn("school-uniform", str(ps["wardrobe"]["value"]).lower())
        self.assertIn("castle corridor", str(ps["setting"]["value"]).lower())

    def test_content_map_slots_are_preserved_for_comparison(self):
        """原 content_map.slots 必须原样保留（可对照）。"""
        ps, prov = self.prompt_slots()
        for key in ("subject", "wardrobe", "setting"):
            self.assertEqual(prov[key]["content_map_value"],
                             self.cm["slots"][key]["value"])
            self.assertEqual(self.cm["slots"][key]["value"], "a grey-haired boy"
                             if key == "subject" else self.cm["slots"][key]["value"])

    def test_prompt_slots_source_is_brief_transform(self):
        ps, _ = self.prompt_slots()
        self.assertEqual(creative_slots.prompt_slots_source(ps), "brief_transform")

    def test_prompt_slots_are_english_only(self):
        ps, _ = self.prompt_slots()
        for key, entry in ps.items():
            value = entry.get("value")
            if isinstance(value, list):
                value = " ".join(str(v) for v in value)
            self.assertIsNone(re.search(r"[一-鿿]", str(value)),
                              "%s must be English: %r" % (key, value))


class PromptSlotsFallbackTest(SimpleTestCase):
    """③ 回落规则：brief 缺失 / 占位 / 翻不出英文 → 回落到 content_map 事实值。"""

    def setUp(self):
        self.cm_slots = {
            "subject": {"value": "a grey-haired boy", "evidence": ["x"],
                        "replaceable": True, "needs_review": True},
            "wardrobe": {"value": "a dark academy-style coat", "evidence": ["x"],
                         "replaceable": True, "needs_review": True},
            "setting": {"value": "a dim ancient stone corridor", "evidence": ["x"],
                        "replaceable": True, "needs_review": True},
            "palette": {"value": [], "evidence": [], "replaceable": True,
                        "needs_review": False},
        }

    def test_no_brief_falls_back_to_content_map(self):
        ps, prov = creative_slots.merge_prompt_slots(self.cm_slots, {})
        for key in ("subject", "wardrobe", "setting"):
            self.assertEqual(ps[key]["source"], "content_map")
            self.assertTrue(ps[key]["fallback"])
            self.assertTrue(ps[key]["fallback_to_content_map"])
            self.assertEqual(ps[key]["value"], self.cm_slots[key]["value"])
        self.assertEqual(prov["subject"]["fallback_reason"], "brief_absent")

    def test_placeholder_brief_value_falls_back(self):
        brief_slots = {"subject": {"value": "待定", "needs_review": True},
                       "wardrobe": {"value": "", "needs_review": True},
                       "setting": {"value": "TBD", "needs_review": True}}
        ps, prov = creative_slots.merge_prompt_slots(self.cm_slots, brief_slots)
        for key in ("subject", "wardrobe", "setting"):
            self.assertEqual(ps[key]["source"], "content_map", key)
            self.assertTrue(ps[key]["fallback_to_content_map"], key)
            self.assertEqual(ps[key]["value"], self.cm_slots[key]["value"], key)
        self.assertEqual(prov["subject"]["fallback_reason"], "brief_slot_placeholder")

    def test_untranslatable_brief_value_falls_back(self):
        brief_slots = {"subject": {"value": [{"label": "某个完全没见过的角色描述",
                                              "candidates": []}],
                                   "needs_review": True}}
        ps, prov = creative_slots.merge_prompt_slots(self.cm_slots, brief_slots)
        self.assertEqual(ps["subject"]["source"], "content_map")
        self.assertEqual(prov["subject"]["fallback_reason"], "brief_slot_untranslatable")
        self.assertEqual(ps["subject"]["value"], "a grey-haired boy")

    def test_fallback_never_produces_placeholder_content(self):
        """brief 缺失时**绝不**产出占位内容——回落的是 content_map 的真值。"""
        ps, _ = creative_slots.merge_prompt_slots(self.cm_slots, {})
        for key, entry in ps.items():
            self.assertNotIn("待定", str(entry["value"]))
            self.assertNotIn("TBD", str(entry["value"]))
            self.assertNotEqual(entry["value"], "")

    def test_palette_from_brief_is_empty_and_falls_back(self):
        ps, prov = creative_slots.merge_prompt_slots(
            self.cm_slots, {"palette": {"value": "", "needs_review": True}})
        self.assertTrue(ps["palette"]["fallback"])
        self.assertEqual(prov["palette"]["fallback_reason"], "brief_slot_empty")


# ============================================================ ④ 片源类型识别
class SourceTypeClassificationTest(_RealDataMixin, SimpleTestCase):
    """④ 片源类型识别：可解释（带依据）、可复算。"""

    def test_real_breakdown_is_short_drama(self):
        st = self.pe.classify_source_type(self.bd)
        self.assertEqual(st["source_type"], "short_drama")
        self.assertEqual(st["genre"], "short-drama")
        self.assertGreater(st["confidence"], 0.5)
        self.assertGreater(st["margin"], 0)

    def test_evidence_is_explainable_and_recomputable(self):
        st = self.pe.classify_source_type(self.bd)
        rules = {e["rule"] for e in st["evidence"] if e["type"] == "short_drama"}
        self.assertIn("whole_video_format", rules)
        self.assertIn("narrative_arc", rules)
        for e in st["evidence"]:
            self.assertTrue(e["observed"], "每条依据都要写清观察到什么")
            self.assertIn(e["type"], st["scores"])
        # 分数 = 命中规则的权重之和（可复算）
        recomputed = sum(e["weight"] for e in st["evidence"] if e["type"] == "short_drama")
        self.assertEqual(st["scores"]["short_drama"], recomputed)

    def test_classification_is_deterministic(self):
        a = self.pe.classify_source_type(self.bd)
        b = self.pe.classify_source_type(self.bd)
        self.assertEqual(a, b)

    def test_tutorial_breakdown_is_tutorial(self):
        bd = {"whole_video_vlm": {"format": "知识讲解"},
              "narrative": [{"role": "info", "beat": "第一步：打开设置"}]}
        st = self.pe.classify_source_type(bd)
        self.assertEqual(st["source_type"], "tutorial")
        self.assertTrue(any(e["rule"] == "whole_video_format"
                            for e in st["evidence"] if e["type"] == "tutorial"))

    def test_vlog_breakdown_is_vlog(self):
        bd = {"whole_video_vlm": {"format": "口播", "narration": {"type": "human"}},
              "aspects": {"format": {"result": {"format": "talking_head"}}}}
        st = self.pe.classify_source_type(bd)
        self.assertEqual(st["source_type"], "vlog")

    def test_anime_breakdown_is_anime(self):
        bd = {"summary": {"production_mix": [{"label": "anim_2d", "ratio": 0.8}]},
              "shots": [{"base": {"label": "anim_2d"}}]}
        st = self.pe.classify_source_type(bd)
        self.assertEqual(st["source_type"], "anime")

    def test_unknown_when_nothing_matches(self):
        st = self.pe.classify_source_type({})
        self.assertEqual(st["source_type"], "unknown")
        self.assertEqual(st["scores"]["short_drama"], 0.0)


# ============================================================== 本地校验器
GOOD_PROMPT = """subject_definitions:
<Picture 1> is the identity authority for the face: a blonde sorceress.
<Picture 2> is the authority for the wardrobe and the location: a school uniform in a stone hall.
summary:
A short-drama sequence of 5.4s in 2 hard-cut shots.
retention_analysis:
Subject identity: attribute_transfer - the same face in every shot. Setting: attribute_transfer.
detailed_description:
[Shot 1] a close-up of the sorceress, a slow push in.
[Shot 2] At 00:04.633, hard cut to a tight close-up of the listener.
overall_soundscape:
No voices and no dialogue. A restrained ambient bed.
non_diegetic_music:
An unobtrusive instrumental bed."""


class PromptValidatorTest(SimpleTestCase):
    """④ LLM 输出必须再过一道本地校验。"""

    @classmethod
    def setUpClass(cls):
        cls.bw, cls.ca, cls.pe = _load_modules()

    def test_good_prompt_passes(self):
        self.assertEqual(self.pe.validate_prompt_text(GOOD_PROMPT), [])

    def test_rejects_missing_section(self):
        broken = GOOD_PROMPT.replace("non_diegetic_music:\nAn unobtrusive instrumental bed.", "")
        errors = self.pe.validate_prompt_text(broken)
        self.assertTrue(any(e.startswith("missing_section:non_diegetic_music")
                            for e in errors), errors)

    def test_rejects_cjk(self):
        broken = GOOD_PROMPT.replace("a blonde sorceress", "一个金发女法师")
        errors = self.pe.validate_prompt_text(broken)
        self.assertIn("cjk_content", errors)

    def test_rejects_wrong_section_order(self):
        broken = GOOD_PROMPT.replace(
            "summary:\nA short-drama", "summary:\nA short-drama", 1)
        lines = broken.split("\n")
        # 把 summary 段挪到最后
        head, tail = lines[:3], lines[3:]
        broken2 = "\n".join(head + tail[4:] + tail[:4])
        errors = self.pe.validate_prompt_text(broken2)
        self.assertTrue(any(e.startswith("section_order") for e in errors), errors)

    def test_rejects_wrong_picture_order(self):
        broken = GOOD_PROMPT.replace(
            "<Picture 1> is the identity authority for the face: a blonde sorceress.\n"
            "<Picture 2> is the authority for the wardrobe and the location: a school uniform in a stone hall.",
            "<Picture 2> is the authority for the wardrobe and the location: a school uniform in a stone hall.\n"
            "<Picture 1> is the identity authority for the face: a blonde sorceress.")
        errors = self.pe.validate_prompt_text(broken)
        self.assertIn("picture_order", errors)

    def test_rejects_picture_index_beyond_available(self):
        broken = GOOD_PROMPT.replace("<Picture 2>", "<Picture 3>")
        errors = self.pe.validate_prompt_text(broken)
        self.assertIn("picture_index", errors)

    def test_rejects_time_range(self):
        broken = GOOD_PROMPT.replace("At 00:04.633", "from 00:04.633 to 00:09.000")
        errors = self.pe.validate_prompt_text(broken)
        self.assertIn("time_range", errors)

    def test_rejects_brief_style_timecode_range(self):
        broken = GOOD_PROMPT.replace("At 00:04.633", "00:00-00:02")
        errors = self.pe.validate_prompt_text(broken)
        self.assertIn("time_range", errors)

    def test_rejects_invented_retention_vocabulary(self):
        broken = GOOD_PROMPT.replace(
            "Subject identity: attribute_transfer",
            "Subject identity: identity_transfer")
        errors = self.pe.validate_prompt_text(broken)
        self.assertTrue(any(e.startswith("retention_vocab") for e in errors), errors)

    def test_rejects_too_long(self):
        broken = GOOD_PROMPT + ("\n" + "x" * (self.pe.MAX_PROMPT_CHARS + 10))
        errors = self.pe.validate_prompt_text(broken)
        self.assertIn("too_long", errors)

    def test_rejects_shot_count_mismatch(self):
        errors = self.pe.validate_prompt_text(GOOD_PROMPT, expected_shots=3)
        self.assertIn("shot_count", errors)

    def test_normalisation_repairs_bare_picture_tag(self):
        fixed = self.pe.normalize_prompt_text("Picture 1 is the face. Picture 2 is the body.")
        self.assertIn("<Picture 1>", fixed)
        self.assertIn("<Picture 2>", fixed)

    def test_normalisation_repairs_space_form_of_official_vocab(self):
        fixed = self.pe.normalize_retention_vocab(
            "retention_analysis:\nidentity: attribute transfer - same face.")
        self.assertIn("attribute_transfer", fixed)


# ================================================================ 中性模板
class NeutralTemplateTest(_RealDataMixin, SimpleTestCase):
    """④ 中性模板：LLM 不可用时的落点，必须六段齐全、无中文、无时间段。"""

    def _template(self):
        ps, _ = self.prompt_slots()
        cm = dict(self.cm)
        cm["slots"] = ps
        cm["prompt_context"] = {"source_type": "short_drama",
                                 "source_type_genre": "short-drama"}
        unit = {"id": "G7", "shots": [21, 22], "source_duration_s": 5.434,
                "actual_duration_s": 5.875}
        return self.bw.build_prompt(unit, cm, {}, expand=False)

    def test_six_sections_present(self):
        text = self._template()
        for s in self.pe.SIX_SECTIONS:
            self.assertIn("%s:" % s, text)

    def test_no_cjk_and_no_time_range(self):
        text = self._template()
        self.assertIsNone(re.search(r"[一-鿿]", text))
        self.assertEqual(self.pe.validate_prompt_text(text, expected_shots=2), [])

    def test_no_film_specific_wording(self):
        """中性模板不得带某一部片的专属调性。"""
        text = self._template().lower()
        for phrase in ("beauty vignette", "distant birdsong", "rustling leaves",
                       "string pad", "piano motif", "the same woman", "petals"):
            self.assertNotIn(phrase, text, phrase)

    def test_first_shot_has_no_timestamp(self):
        """H3 多镜头写法：第一镜不带时间，后续镜带单个时间点。"""
        text = self._template()
        first = [ln for ln in text.split("\n") if ln.startswith("[Shot 1]")][0]
        self.assertNotIn("At 00:", first)
        second = [ln for ln in text.split("\n") if ln.startswith("[Shot 2]")][0]
        self.assertIn("At 00:", second)

    def test_layout_is_explicit(self):
        text = self._template()
        self.assertIn("single full-frame view", text)

    def test_template_uses_brief_slots_not_original_film(self):
        text = self._template()
        self.assertNotIn("grey-haired boy", text.lower())
        self.assertIn("sorceress", text.lower())


# ========================================================== LLM 拓展与回落
class PromptExpansionFallbackTest(_RealDataMixin, SimpleTestCase):
    """④ LLM 不可用 → 回落中性模板，**产出仍然完整**。"""

    def test_fallback_when_vlm_not_configured(self):
        from unittest import mock
        ps, _ = self.prompt_slots()
        cm = dict(self.cm)
        cm["slots"] = ps
        cm["prompt_context"] = self.pe.build_prompt_context(
            self.bd, cm, self.transform["slots"])
        unit = {"id": "G7", "shots": [21, 22], "source_duration_s": 5.434,
                "actual_duration_s": 5.875}
        with mock.patch.object(self.pe, "vlm_config", lambda root=None: None):
            meta = self.bw.build_prompt_with_meta(unit, cm, {})
        self.assertEqual(meta["prompt_source"], "template_fallback")
        self.assertEqual(meta["llm_error"], "vlm_not_configured")
        for s in self.pe.SIX_SECTIONS:
            self.assertIn("%s:" % s, meta["text"])
        self.assertEqual(self.pe.validate_prompt_text(meta["text"], expected_shots=2), [])

    def test_fallback_when_llm_output_is_invalid(self):
        """LLM 返回不合格内容（缺段 / 含中文）→ 回落，不采信。"""
        from unittest import mock
        ps, _ = self.prompt_slots()
        cm = dict(self.cm)
        cm["slots"] = ps
        cm["prompt_context"] = self.pe.build_prompt_context(
            self.bd, cm, self.transform["slots"])
        # **换一个单元 id**：请求内容变了 → 缓存键变了 → 不会命中上一次的成功缓存
        unit = {"id": "G7-invalid-probe", "shots": [21, 22],
                "source_duration_s": 5.434, "actual_duration_s": 5.875}
        bad = "subject_definitions:\n<Picture 1> 是一个金发女法师。\nsummary:\n中文"
        with mock.patch.object(self.pe, "_post_chat", lambda *a, **k: bad):
            self.pe._MEMO.clear()
            meta = self.bw.build_prompt_with_meta(unit, cm, {})
        self.pe._MEMO.clear()
        self.assertEqual(meta["prompt_source"], "template_fallback")
        self.assertTrue(str(meta["llm_error"]).startswith("invalid_llm_output"),
                        meta["llm_error"])
        self.assertNotIn("金发女法师", meta["text"])
        # 回落版仍然六段齐全
        for s in self.pe.SIX_SECTIONS:
            self.assertIn("%s:" % s, meta["text"])

    def test_secret_never_leaks_into_artifacts(self):
        """秘钥只读不回显：配置读得到，但产物 / 元信息里不得出现 key。"""
        cfg = self.pe.vlm_config()
        if not cfg:
            self.skipTest("rea_video_vlm.env 未配置")
        self.assertTrue(cfg["api_key"])
        self.assertNotIn(cfg["api_key"], json.dumps(
            {k: v for k, v in cfg.items() if k != "api_key"}))
        # 配置字典本身不会被写进任何产物
        self.assertNotIn("api_key", self.pe.build_prompt_context(
            self.bd, self.cm, self.transform["slots"]))


class PromptExpansionLiveTest(_RealDataMixin, SimpleTestCase):
    """④ LLM 可用 → `llm_expanded`，且与模板**不同**。

    默认**跳过**（要联网 + 会花钱）；本地跑：
        set P4_PROMPT_LLM_TEST=1
    """

    def test_llm_expansion_differs_from_template(self):
        if os.environ.get("P4_PROMPT_LLM_TEST") != "1":
            self.skipTest("联网测试默认跳过（设 P4_PROMPT_LLM_TEST=1 开启）")
        cfg = self.pe.vlm_config()
        if not cfg:
            self.skipTest("rea_video_vlm.env 未配置")
        ps, _ = self.prompt_slots()
        cm = dict(self.cm)
        cm["slots"] = ps
        cm["prompt_context"] = self.pe.build_prompt_context(
            self.bd, cm, self.transform["slots"])
        unit = {"id": "G7", "shots": [21, 22], "source_duration_s": 5.434,
                "actual_duration_s": 5.875}
        self.pe._MEMO.clear()
        meta = self.bw.build_prompt_with_meta(unit, cm, {})
        self.assertEqual(meta["prompt_source"], "llm_expanded", meta.get("llm_error"))
        template = self.bw.build_prompt(unit, cm, {}, expand=False)
        self.assertNotEqual(meta["text"], template,
                            "LLM 拓展版必须与中性模板不同")
        self.assertEqual(self.pe.validate_prompt_text(meta["text"], expected_shots=2), [])


# ================================================================= 接线
class WiringTest(SimpleTestCase):
    """接线：R4 / _build_plan 必须真的用上新链路。"""

    @classmethod
    def setUpClass(cls):
        cls.src = (ROOT / "platform" / "core" / "remake_views.py").read_text(encoding="utf-8")

    def test_r4_uses_merged_prompt_slots(self):
        self.assertIn("merge_prompt_slots", self.src)
        self.assertIn("prompt_slots", self.src)

    def test_plan_records_prompt_fields(self):
        for key in ('"prompt_slots"', '"prompt_slots_source"',
                    '"prompt_slots_provenance"', '"prompt_source"',
                    '"source_type"', '"llm_error"'):
            self.assertIn(key, self.src, "plan 必须记录 %s" % key)

    def test_r4_calls_the_expander(self):
        self.assertIn("build_prompt_context", self.src)
        self.assertIn("build_prompt_with_meta", self.src)

    def test_system_template_exists(self):
        p = ROOT / "config" / "prompts" / "prompt_system_template.md"
        self.assertTrue(p.is_file(), "通用系统提示词模板必须存在")
        text = p.read_text(encoding="utf-8")
        for must in ("subject_definitions", "overall_soundscape", "non_diegetic_music",
                     "attribute_transfer", "fully_preserved"):
            self.assertIn(must, text)
