"""T5（2026-11-30）· brief 创作意图 LLM 分镜、校验、回落与内容缓存。

所有 LLM 请求均 mock；临时工作区里的 key 是假值。测试不访问真实端点、不出片。
"""
from __future__ import annotations

import json
import urllib.error
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from core import storyboard_llm
from core.test_t5_canvas_generated import CanvasGeneratedBase

VALID_TEXT = "雪原营地中，银发女战士以长枪拦住旅人，冷峻对峙建立冲突，情绪正式而紧绷。"
UNIT = [{"id": "G1", "shots": [1], "start": 0.0, "end": 2.0,
         "frames": 124, "layout": "single"}]


def make_brief(visual="中近景：金发女法师在古堡走廊持杖对峙"):
    return {
        "shots": [
            {
                "shot_id": "S01", "timecode": "00:00-00:02", "visual": visual,
                "action": "持杖指向旅人", "narrative_function": "钩子（持杖对峙建场）",
                "emotional_function": "正式",
                "variable_slot": "对峙人物 + 指向动作 + 场景 + 景别",
                "reuse_type": "必须改写", "original_risk": "高",
            },
            {
                "shot_id": "S02", "timecode": "00:02-00:05", "visual": "另一单元画面",
                "narrative_function": "立论", "emotional_function": "沉重",
                "variable_slot": "另一单元变量", "reuse_type": "必须改写",
                "original_risk": "高",
            },
        ],
        "ai_blueprint": {
            "originality_guard": "保留叙事功能，替换人物造型、场景与道具。",
            "swaps": [{"shot_id": "S01", "to": "银发女战士在雪原营地以长枪拦住旅人"}],
        },
    }


class StoryboardValidationTest(SimpleTestCase):
    """本地校验是回落闸门，不能靠模型自律。"""

    def test_valid_chinese_plain_text_passes(self):
        self.assertEqual(storyboard_llm.validate_storyboard_text(VALID_TEXT), [])

    def test_empty_is_rejected(self):
        self.assertIn("empty", storyboard_llm.validate_storyboard_text("  \n"))
        self.assertIn("empty", storyboard_llm.validate_storyboard_text(None))

    def test_text_without_chinese_is_rejected(self):
        self.assertIn("no_cjk", storyboard_llm.validate_storyboard_text(
            "A silver warrior confronts a traveler in a snowy camp."))

    def test_text_over_200_chars_is_rejected_not_truncated(self):
        self.assertIn("too_long", storyboard_llm.validate_storyboard_text("长" * 201))
        self.assertEqual(storyboard_llm.validate_storyboard_text("长" * 200), [])

    def test_json_and_json_fence_wrappers_are_rejected(self):
        self.assertIn("json_wrapper", storyboard_llm.validate_storyboard_text(
            '{"storyboard": "雪原营地中对峙"}'))
        self.assertIn("json_wrapper", storyboard_llm.validate_storyboard_text(
            '```json\n{"storyboard": "雪原营地中对峙"}\n```'))

    def test_ai_cliche_and_placeholder_are_rejected(self):
        self.assertIn("placeholder_or_cliche", storyboard_llm.validate_storyboard_text(
            "作为AI，我生成了这段雪原营地分镜。"))
        self.assertIn("placeholder_or_cliche", storyboard_llm.validate_storyboard_text(
            "待填写：雪原营地分镜"))

    def test_english_section_heading_is_rejected(self):
        self.assertIn("english_heading", storyboard_llm.validate_storyboard_text(
            "Scene: 雪原营地里，银发女战士拦住旅人。"))


class StoryboardLLMCanvasTest(CanvasGeneratedBase):
    """经真实 GET canvas 接线验证；_post_chat 全部为测试桩。"""

    def _brief_run(self, *, configure=True, brief_path="brief.json", brief=None):
        (self.root / "brief.json").write_text(
            json.dumps(brief if brief is not None else make_brief(), ensure_ascii=False),
            encoding="utf-8")
        if configure:
            (self.root / "rea_video_vlm.env").write_text(
                "REA_VLM_BASE_URL=https://unit-test.invalid/v1\n"
                "REA_VLM_API_KEY=test-only-secret-never-real\n"
                "REA_VLM_MODEL=MiniMax-M3.1-Flash\n"
                "REA_VLM_REASONING_EFFORT=low\n", encoding="utf-8")
        breakdown_rel = self._write_breakdown({1: "金发女巫在古堡走廊举杖指向青年。"})
        return self._make_run(params={
            "brief_path": brief_path, "breakdown_path": breakdown_rel,
        }, units=UNIT)

    def test_llm_success_returns_chinese_intent_and_source(self):
        run = self._brief_run()
        with patch("core.storyboard_llm._post_chat", return_value=VALID_TEXT) as llm:
            data = self._canvas(run)
        row = data["workflows"][0]
        self.assertEqual(row["storyboard_auto"], VALID_TEXT)
        self.assertEqual(row["storyboard_auto_source"], "llm_brief")
        self.assertEqual(row["llm_error"], "")
        # 2026-11-30：批量调用改造后统计新增 `llm_units_generated`
        # （本次生成了多少个单元）——**字段增补**，行为不变（llm_calls 仍为 1）。
        self.assertEqual(data["storyboard_llm"], {
            "model": "MiniMax-M3.1-Flash", "cache_hits": 0, "llm_calls": 1,
            "llm_units_generated": 1,
        })
        self.assertEqual(llm.call_count, 1)

    def test_prompt_contains_no_fabrication_constraint_and_brief_rewrite(self):
        run = self._brief_run()
        with patch("core.storyboard_llm._post_chat", return_value=VALID_TEXT) as llm:
            self._canvas(run)
        system, user = llm.call_args.args[:2]
        self.assertIn("不得编造未提供的", system)
        self.assertIn("不超过150字", system)
        self.assertIn("必须改写", system)
        self.assertIn("钩子（持杖对峙建场）", user)
        self.assertIn("银发女战士在雪原营地以长枪拦住旅人", user)
        self.assertIn("金发女巫在古堡走廊举杖指向青年", user)
        self.assertNotIn("test-only-secret-never-real", system + user)
        # 时间区间只命中 S01，不把 S02 的另一单元变量塞给当前单元。
        self.assertNotIn("另一单元变量", user)

    def test_missing_key_falls_back_without_calling_llm(self):
        run = self._brief_run(configure=False)
        with patch("core.storyboard_llm._post_chat") as llm:
            row = self._canvas(run)["workflows"][0]
        self.assertEqual(row["storyboard_auto"], "镜#1：金发女巫在古堡走廊举杖指向青年。")
        self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
        self.assertEqual(row["llm_error"], "vlm_not_configured")
        llm.assert_not_called()

    def test_timeout_falls_back_and_preserves_manual_storyboard(self):
        run = self._brief_run()
        self._set_storyboard(run, {"G1": "人工原文保持不变"})
        with patch("core.storyboard_llm._post_chat", side_effect=TimeoutError("slow")):
            row = self._canvas(run)["workflows"][0]
        self.assertEqual(row["storyboard"], "人工原文保持不变")
        self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
        self.assertEqual(row["llm_error"], "timeout")
        self.assertTrue(row["storyboard_auto"])

    def test_http_402_falls_back_with_stable_reason_code(self):
        run = self._brief_run()
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error):
            row = self._canvas(run)["workflows"][0]
        self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
        self.assertEqual(row["llm_error"], "http_402")
        self.assertTrue(row["storyboard_auto"])

    def test_invalid_llm_output_falls_back(self):
        run = self._brief_run()
        with patch("core.storyboard_llm._post_chat",
                   return_value='{"storyboard": "雪原营地对峙"}'):
            row = self._canvas(run)["workflows"][0]
        self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
        self.assertEqual(row["llm_error"], "invalid_output")
        self.assertEqual(row["storyboard_auto"], "镜#1：金发女巫在古堡走廊举杖指向青年。")

    def test_second_get_hits_disk_cache_and_never_calls_llm_again(self):
        run = self._brief_run()
        with patch("core.storyboard_llm._post_chat", return_value=VALID_TEXT) as llm:
            first = self._canvas(run)
            second = self._canvas(run)
        self.assertEqual(llm.call_count, 1)
        self.assertEqual(first["storyboard_llm"]["llm_calls"], 1)
        self.assertEqual(first["storyboard_llm"]["cache_hits"], 0)
        self.assertEqual(second["storyboard_llm"]["llm_calls"], 0)
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 1)
        self.assertEqual(second["workflows"][0]["storyboard_auto"], VALID_TEXT)
        cache_files = list((self.root / "out" / "_storyboard_cache").glob("*.json"))
        self.assertEqual(len(cache_files), 1)
        cached = json.loads(cache_files[0].read_text(encoding="utf-8"))
        self.assertEqual(cached["source"], "llm_brief")
        self.assertTrue(cached["created_at"])
        self.assertNotIn("test-only-secret-never-real",
                         cache_files[0].read_text(encoding="utf-8"))

    def test_failure_is_also_cached_and_does_not_retry_every_get(self):
        run = self._brief_run()
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            first = self._canvas(run)
            second = self._canvas(run)
        self.assertEqual(llm.call_count, 1)
        self.assertEqual(first["workflows"][0]["llm_error"], "http_402")
        self.assertEqual(second["workflows"][0]["llm_error"], "http_402")
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 1)
        self.assertEqual(second["storyboard_llm"]["llm_calls"], 0)

    def test_brief_content_change_invalidates_cache(self):
        run = self._brief_run()
        revised = make_brief(visual="近景：银发守夜人在灯塔门口拦住旅人")
        with patch("core.storyboard_llm._post_chat",
                   side_effect=[VALID_TEXT, "灯塔门口，守夜人拦住旅人，正式而克制地建立冲突。"]) as llm:
            first = self._canvas(run)
            (self.root / "brief.json").write_text(
                json.dumps(revised, ensure_ascii=False), encoding="utf-8")
            second = self._canvas(run)
        self.assertEqual(llm.call_count, 2)
        self.assertEqual(first["workflows"][0]["storyboard_auto"], VALID_TEXT)
        self.assertEqual(second["workflows"][0]["storyboard_auto"],
                         "灯塔门口，守夜人拦住旅人，正式而克制地建立冲突。")
        self.assertEqual(second["storyboard_llm"]["llm_calls"], 1)

    def test_breakdown_fact_change_invalidates_cross_run_cache(self):
        run = self._brief_run()
        with patch("core.storyboard_llm._post_chat", return_value=VALID_TEXT) as llm:
            self._canvas(run)
            breakdown_rel = self._write_breakdown({1: "另一段真实画面：灯塔守夜人抬头。"})
            run.params = dict(run.params or {}, breakdown_path=breakdown_rel)
            run.save(update_fields=["params", "updated_at"])
            self._canvas(run)
        self.assertEqual(llm.call_count, 2)

    def test_missing_brief_uses_distinct_fallback_source(self):
        run = self._brief_run(brief_path="not-found.json", configure=False)
        with patch("core.storyboard_llm._post_chat") as llm:
            data = self._canvas(run)
        row = data["workflows"][0]
        self.assertEqual(row["storyboard_auto_source"], "brief_unavailable_fallback")
        self.assertEqual(row["llm_error"], "brief_unavailable")
        self.assertEqual(row["storyboard_auto"], "镜#1：金发女巫在古堡走廊举杖指向青年。")
        self.assertEqual(data["storyboard_llm"]["llm_calls"], 0)
        llm.assert_not_called()

    def test_legacy_unit_without_shots_never_calls_llm(self):
        run = self._brief_run()
        # 直接验证旧 workflow 不在当前 plan 时的服务行为：给明确占位，不伪造镜次。
        service = storyboard_llm.StoryboardService(root=self.root, params=run.params)
        with patch("core.storyboard_llm._post_chat") as llm:
            row = service.for_unit({}, {}, "（当前方案未列镜次）")
        self.assertEqual(row["storyboard_auto"], "（当前方案未列镜次）")
        self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
        self.assertEqual(row["llm_error"], "unit_shots_unavailable")
        llm.assert_not_called()

    def test_request_parameters_use_required_model_temperature_and_effort(self):
        run = self._brief_run()
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"content": VALID_TEXT}}]}).encode()

        def fake_urlopen(request, timeout):
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            captured["authorization"] = request.headers.get("Authorization")
            return FakeResponse()

        with patch("core.storyboard_llm.urllib.request.urlopen", side_effect=fake_urlopen):
            self._canvas(run)
        self.assertEqual(captured["body"]["model"], "MiniMax-M3.1-Flash")
        self.assertEqual(captured["body"]["temperature"], 0.2)
        self.assertEqual(captured["body"]["reasoning_effort"], "low")
        self.assertLessEqual(captured["timeout"], 60)
        self.assertEqual(captured["authorization"], "Bearer test-only-secret-never-real")
