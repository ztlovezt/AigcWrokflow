"""T5（2026-11-30）· 分镜 LLM 的两个遗留修复：**失败缓存 TTL + 手动失效**、**批量调用**。

覆盖清单（Lead 指定）：

① 失败 TTL
   - 失败结果（回落类）在 TTL 内 → 命中，不重复调 LLM；
   - 把 `created_at` 改老（超 TTL）→ 视为未命中，**重新尝试 LLM**；
   - `created_at` 解析失败 → 按「已过期」处理（宁可多调一次，不永久卡在回落）；
   - 成功结果（`source == "llm_brief"`）→ **永久命中**，不受 TTL 影响。

② 批量调用
   - mock LLM 返回批量格式 → **1 次 HTTP 调用**覆盖多单元；
   - 逐单元校验：一个单元不合格 → **只该单元回落**，其他单元照常成功；
   - 缓存**按单元写入**（键含 unit_id + 该单元输入）；
   - 部分命中 → 批量请求里**只带未命中的单元**；
   - 批量整体失败（超时 / 402 / 解析不出）→ **自动回落到逐单元调用**；
   - 单元数超上限 → **分批调用**而不是硬塞。

③ 手动失效端点
   - 只删失败结果，成功结果保留；
   - 不删其他 Run / 其他单元的缓存；
   - 人工分镜（`Run.params["storyboard"]`）不受影响。

纪律：所有 LLM 请求均 mock；临时工作区里的 key 是假值。测试不访问真实端点、不出片。
"""
from __future__ import annotations

import json
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from core import storyboard_llm
from core.test_t5_canvas_generated import CanvasGeneratedBase

VALID = "雪原营地中，银发女战士以长枪拦住旅人，冷峻对峙建立冲突，情绪正式而紧绷。"
VALID2 = "古堡走廊里，金发女法师举杖指向少年，石柱拱廊投下冷光，气氛克制。"
VALID3 = "灯塔门口，守夜人拦下旅人，海风扑面，冲突一触即发。"

UNITS = [
    {"id": "G1", "shots": [1], "start": 0.0, "end": 2.0, "frames": 124, "layout": "single"},
    {"id": "G2", "shots": [2], "start": 2.0, "end": 4.0, "frames": 158, "layout": "single"},
    {"id": "G3", "shots": [3], "start": 4.0, "end": 6.0, "frames": 141, "layout": "single"},
]


def make_brief():
    return {
        "shots": [
            {"shot_id": "S01", "timecode": "00:00-00:02", "visual": "金发女法师在走廊持杖对峙",
             "action": "持杖指向旅人", "narrative_function": "钩子（持杖对峙建场）",
             "emotional_function": "正式", "variable_slot": "对峙人物 + 指向动作 + 场景",
             "reuse_type": "必须改写", "original_risk": "高"},
            {"shot_id": "S02", "timecode": "00:02-00:04", "visual": "另一单元画面",
             "narrative_function": "立论", "emotional_function": "沉重",
             "variable_slot": "另一单元变量", "reuse_type": "必须改写", "original_risk": "高"},
            {"shot_id": "S03", "timecode": "00:04-00:06", "visual": "第三单元画面",
             "narrative_function": "推进", "emotional_function": "紧张",
             "variable_slot": "第三单元变量", "reuse_type": "必须改写", "original_risk": "高"},
        ],
        "ai_blueprint": {
            "originality_guard": "保留叙事功能，替换人物造型、场景与道具。",
            "swaps": [{"shot_id": "S01", "to": "银发女战士在雪原营地以长枪拦住旅人"}],
        },
    }


class StoryboardCacheBatchBase(CanvasGeneratedBase):
    """公共脚手架：临时工作区 + 假 key + brief + 三个单元的 R 链 Run。"""

    def _make(self, *, units=None, configure=True):
        (self.root / "brief.json").write_text(
            json.dumps(make_brief(), ensure_ascii=False), encoding="utf-8")
        if configure:
            (self.root / "rea_video_vlm.env").write_text(
                "REA_VLM_BASE_URL=https://unit-test.invalid/v1\n"
                "REA_VLM_API_KEY=test-only-secret-never-real\n"
                "REA_VLM_MODEL=MiniMax-M3.1-Flash\n"
                "REA_VLM_REASONING_EFFORT=low\n", encoding="utf-8")
        breakdown_rel = self._write_breakdown({
            1: "金发女巫在古堡走廊举杖指向青年。",
            2: "少年在长廊尽头回头。",
            3: "灯塔守夜人站在门口。",
        })
        return self._make_run(params={
            "brief_path": "brief.json", "breakdown_path": breakdown_rel,
        }, units=units or UNITS)

    # ------------------------------------------------------------ 缓存小工具
    def _cache_dir(self) -> Path:
        return self.root / "out" / "_storyboard_cache"

    def _cache_rows(self) -> list[dict]:
        rows = []
        for path in sorted(self._cache_dir().glob("*.json")):
            rows.append(json.loads(path.read_text(encoding="utf-8")))
        return rows

    def _age_one_cache(self, seconds: float) -> None:
        """把所有缓存行的 `created_at` 往前推 `seconds` 秒（模拟时间流逝）。"""
        stamp = (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()
        for path in sorted(self._cache_dir().glob("*.json")):
            row = json.loads(path.read_text(encoding="utf-8"))
            row["created_at"] = stamp
            path.write_text(json.dumps(row, ensure_ascii=False, indent=2),
                            encoding="utf-8")

    def _break_one_cache(self) -> None:
        """把某个缓存行的 `created_at` 写成坏值（模拟行损坏 / 老版本格式）。"""
        for path in sorted(self._cache_dir().glob("*.json")):
            row = json.loads(path.read_text(encoding="utf-8"))
            row["created_at"] = "not-a-timestamp"
            path.write_text(json.dumps(row, ensure_ascii=False, indent=2),
                            encoding="utf-8")
            return

    # ------------------------------------------------- 缓存条目（与视图同一条路）
    def _entries(self, run, unit_ids):
        """用**视图同一条**装配路径算缓存条目 → 键必然一致。"""
        from core import remake_views, views
        service = storyboard_llm.StoryboardService(root=self.root,
                                                   params=run.params or {})
        plan = remake_views._current_plan(run) or {}
        plan_units = {str(u.get("id")): u for u in (plan.get("units") or [])
                      if isinstance(u, dict)}
        breakdown = views._canvas_breakdown_shots(run)
        return storyboard_llm.build_cache_entries(
            brief=service.brief, unit_ids=unit_ids, plan_units=plan_units,
            breakdown_shots=breakdown,
            fallback_builder=views._canvas_storyboard_auto)

    def _write_failure_cache(self, run, unit_id, text="回落"):
        """手工写一条失败结果缓存（模拟「配额 402 后回落」）。"""
        entries = self._entries(run, [unit_id])
        entry = entries[0]
        service = storyboard_llm.StoryboardService(root=self.root,
                                                   params=run.params or {})
        key = service._key_for(payload=entry["payload"], unit_id=unit_id,
                               shot_ids=entry["shot_ids"],
                               fallback_text=entry["fallback_text"])
        path = self._cache_dir() / (key + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "text": text, "source": "breakdown_fallback", "llm_error": "http_402",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False), encoding="utf-8")
        return path


# ================================================================== ① 失败 TTL
class FailureCacheTTLTest(StoryboardCacheBatchBase):
    """失败结果（回落类）短 TTL；成功结果永久有效。"""

    def test_failure_is_cached_and_hits_within_ttl(self):
        run = self._make(units=UNITS[:1])
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            first = self._canvas(run)
            second = self._canvas(run)
        self.assertEqual(first["workflows"][0]["llm_error"], "http_402")
        self.assertEqual(first["storyboard_llm"]["llm_calls"], 1)
        # TTL 内再读 → 命中，不再调用 LLM（省调用）
        self.assertEqual(second["storyboard_llm"]["llm_calls"], 0)
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 1)
        self.assertEqual(second["workflows"][0]["llm_error"], "http_402")
        self.assertTrue(second["workflows"][0]["storyboard_auto"])

    def test_expired_failure_is_treated_as_miss_and_llm_retried(self):
        """把 `created_at` 改老（超 TTL）→ 视为未命中 → 重新尝试 LLM。"""
        run = self._make(units=UNITS[:1])
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            self._canvas(run)
            self.assertEqual(llm.call_count, 1)
            # 时间推到 TTL 之外
            self._age_one_cache(storyboard_llm.STORYBOARD_FAILURE_CACHE_TTL_SECONDS + 60)
            self._canvas(run)
            self.assertEqual(llm.call_count, 2)   # 过期 → 重新尝试

    def test_unparsable_created_at_is_treated_as_expired(self):
        """`created_at` 坏掉 → 按「已过期」处理（宁可多调一次也不永久卡在回落）。"""
        run = self._make(units=UNITS[:1])
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            self._canvas(run)
            self.assertEqual(llm.call_count, 1)
            self._break_one_cache()
            self._canvas(run)
            self.assertEqual(llm.call_count, 2)

    def test_expired_failure_in_batch_flow_is_retried(self):
        """批量路径下：失败缓存过期 → 该单元重新尝试（并重新落缓存）。"""
        run = self._make()
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            self._canvas(run)
            # 3 单元：1 批量失败 + 3 逐单元 = 4 次
            self.assertEqual(llm.call_count, 4)
            self._age_one_cache(storyboard_llm.STORYBOARD_FAILURE_CACHE_TTL_SECONDS + 60)
            second = self._canvas(run)
            # 过期 → 全部重新尝试：1 批量 + 3 逐单元 = 再 4 次
            self.assertEqual(llm.call_count, 8)
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 0)
        for row in second["workflows"]:
            self.assertEqual(row["llm_error"], "http_402")

    def test_success_cache_is_not_expired_by_age(self):
        """成功结果**永久命中**（内容不变没必要重算；键变了自然失效）。"""
        run = self._make(units=UNITS[:1])
        with patch("core.storyboard_llm._post_chat", return_value=VALID) as llm:
            self._canvas(run)
            self._age_one_cache(86400 * 30)   # 改老 30 天
            second = self._canvas(run)
        self.assertEqual(llm.call_count, 1)
        self.assertEqual(second["storyboard_llm"]["llm_calls"], 0)
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 1)
        self.assertEqual(second["workflows"][0]["storyboard_auto_source"], "llm_brief")

    def test_ttl_constant_is_ten_minutes_by_default(self):
        self.assertEqual(storyboard_llm.STORYBOARD_FAILURE_CACHE_TTL_SECONDS, 600)


# ================================================================== ② 批量调用
class BatchCallTest(StoryboardCacheBatchBase):
    """一次批量 LLM 调用覆盖多单元。"""

    def _batch_text(self, *pairs) -> str:
        return "\n\n".join("【%s】%s" % (uid, text) for uid, text in pairs)

    def test_one_http_call_covers_multiple_units(self):
        """3 个单元 → **1 次** HTTP 调用（不是 3 次）。"""
        run = self._make()
        reply = self._batch_text(("G1", VALID), ("G2", VALID2), ("G3", VALID3))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            data = self._canvas(run)
        self.assertEqual(llm.call_count, 1)
        stats = data["storyboard_llm"]
        self.assertEqual(stats["llm_calls"], 1)
        self.assertEqual(stats["cache_hits"], 0)
        self.assertEqual(stats["llm_units_generated"], 3)
        rows = {r["unit"]: r for r in data["workflows"]}
        self.assertEqual(rows["G1"]["storyboard_auto"], VALID)
        self.assertEqual(rows["G2"]["storyboard_auto"], VALID2)
        self.assertEqual(rows["G3"]["storyboard_auto"], VALID3)
        for row in rows.values():
            self.assertEqual(row["storyboard_auto_source"], "llm_brief")
            self.assertEqual(row["llm_error"], "")

    def test_batch_system_prompt_demands_segment_format(self):
        """批量提示词必须写清分段格式（解析器只认这一种）。"""
        run = self._make()
        reply = self._batch_text(("G1", VALID), ("G2", VALID2), ("G3", VALID3))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            self._canvas(run)
        system, user = llm.call_args.args[:2]
        self.assertIn("【单元ID】", system)
        self.assertIn("必须", system)
        # 用户提示词也要写清「不得漏段」（模型可能漏写某个单元）。
        self.assertIn("不得漏段", user)
        self.assertIn("G1", user)
        self.assertIn("G3", user)

    def test_one_invalid_unit_only_falls_back_for_itself(self):
        """某个单元不合格 → **只该单元回落**，其他单元照常成功。"""
        run = self._make()
        # G2 的正文没有中文 → 校验不合格（no_cjk）；G1/G3 正常。
        reply = self._batch_text(("G1", VALID), ("G2", "Scene: no chinese here"),
                                 ("G3", VALID3))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            data = self._canvas(run)
        # 批量已给出 G2 但它不合格 → 只它回落，**不再单独调用**（模型已表过态）
        self.assertEqual(llm.call_count, 1)
        rows = {r["unit"]: r for r in data["workflows"]}
        self.assertEqual(rows["G1"]["storyboard_auto_source"], "llm_brief")
        self.assertEqual(rows["G3"]["storyboard_auto_source"], "llm_brief")
        self.assertEqual(rows["G2"]["storyboard_auto_source"], "breakdown_fallback")
        self.assertEqual(rows["G2"]["llm_error"], "invalid_output")
        self.assertTrue(rows["G2"]["storyboard_auto"])   # 回落永不为空
        self.assertEqual(data["storyboard_llm"]["llm_units_generated"], 2)

    def test_cache_is_written_per_unit(self):
        """批量结果**按单元分别写缓存**（键含 unit_id + 该单元输入）。"""
        run = self._make()
        reply = self._batch_text(("G1", VALID), ("G2", VALID2), ("G3", VALID3))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            self._canvas(run)
            files = list(self._cache_dir().glob("*.json"))
            self.assertEqual(len(files), 3)          # 每个单元一条
            rows = self._cache_rows()
            self.assertEqual({r["source"] for r in rows}, {"llm_brief"})
            self.assertEqual({r["text"] for r in rows}, {VALID, VALID2, VALID3})
            # 第二次：全部命中，零调用
            second = self._canvas(run)
        self.assertEqual(llm.call_count, 1)
        self.assertEqual(second["storyboard_llm"]["llm_calls"], 0)
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 3)

    def test_partial_hit_only_batches_the_missing_units(self):
        """部分命中 → 批量请求里**只带未命中的单元**。"""
        run = self._make()
        reply = self._batch_text(("G1", VALID), ("G2", VALID2), ("G3", VALID3))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            self._canvas(run)
            self.assertEqual(llm.call_count, 1)
            # 让 G2 的缓存过期（失败结果）→ 只有 G2 需要重算
            # 先把 G2 变成失败结果：直接改 G2 的缓存行。
            for path in sorted(self._cache_dir().glob("*.json")):
                row = json.loads(path.read_text(encoding="utf-8"))
                if row["text"] == VALID2:
                    row["source"] = "breakdown_fallback"
                    row["llm_error"] = "http_402"
                    path.write_text(json.dumps(row, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
            self._age_one_cache(storyboard_llm.STORYBOARD_FAILURE_CACHE_TTL_SECONDS + 60)
            second = self._canvas(run)
        # 第二次：G1/G3 命中缓存，只有 G2 重算 → 1 次调用
        self.assertEqual(llm.call_count, 2)
        self.assertEqual(second["storyboard_llm"]["cache_hits"], 2)
        self.assertEqual(second["storyboard_llm"]["llm_units_generated"], 1)

    def test_batch_request_contains_only_missing_unit_ids(self):
        """混合命中场景：批量请求体里只出现未命中的单元 id。"""
        run = self._make()
        reply = self._batch_text(("G1", VALID), ("G2", VALID2), ("G3", VALID3))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            self._canvas(run)
            # 把 G1 变成「过期的失败结果」→ 只有 G1 需要重算
            for path in sorted(self._cache_dir().glob("*.json")):
                row = json.loads(path.read_text(encoding="utf-8"))
                if row["text"] == VALID:
                    row["source"] = "breakdown_fallback"
                    row["llm_error"] = "http_402"
                    path.write_text(json.dumps(row, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
            self._age_one_cache(storyboard_llm.STORYBOARD_FAILURE_CACHE_TTL_SECONDS + 60)
            llm.reset_mock()
            self._canvas(run)
            user = llm.call_args.args[1]
        self.assertIn('"G1"', user)
        self.assertNotIn('"G2"', user)
        self.assertNotIn('"G3"', user)

    def test_batch_failure_falls_back_to_per_unit_calls(self):
        """批量整体失败（402）→ **自动回落到逐单元调用**。"""
        run = self._make()
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            data = self._canvas(run)
        # 1 次批量 + 3 次逐单元 = 4 次真实 HTTP 调用
        self.assertEqual(llm.call_count, 4)
        self.assertEqual(data["storyboard_llm"]["llm_calls"], 4)
        for row in data["workflows"]:
            self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
            self.assertEqual(row["llm_error"], "http_402")
            self.assertTrue(row["storyboard_auto"])

    def test_batch_unparsable_output_falls_back_to_per_unit_calls(self):
        """批量输出解析不出分段 → 回落到逐单元。"""
        run = self._make()
        calls = []

        def fake_post(system, user, cfg):
            calls.append(system)
            if len(calls) == 1:
                return "这不是分段格式，就是一整段没有标记的文字。"
            return VALID

        with patch("core.storyboard_llm._post_chat", side_effect=fake_post) as llm:
            data = self._canvas(run)
        self.assertEqual(llm.call_count, 4)   # 1 批量 + 3 逐单元
        self.assertEqual(data["storyboard_llm"]["llm_units_generated"], 3)
        for row in data["workflows"]:
            self.assertEqual(row["storyboard_auto_source"], "llm_brief")

    def test_too_many_units_are_split_into_batches(self):
        """单元数超上限 → **分批调用**，不硬塞一个超大请求体。"""
        units = [{"id": "G%d" % (i + 1), "shots": [1], "frames": 124, "layout": "single"}
                 for i in range(storyboard_llm.BATCH_MAX_UNITS * 2 + 1)]
        run = self._make(units=units)
        reply = "\n\n".join("【G%d】%s" % (i + 1, VALID) for i in range(len(units)))
        with patch("core.storyboard_llm._post_chat", return_value=reply) as llm:
            data = self._canvas(run)
        # 17 个单元、上限 8 → 3 批
        self.assertEqual(llm.call_count, 3)
        self.assertEqual(data["storyboard_llm"]["llm_units_generated"], len(units))
        for row in data["workflows"]:
            self.assertEqual(row["storyboard_auto_source"], "llm_brief")

    def test_batch_split_respects_unit_and_char_limits(self):
        entries = [{"payload": {"unit": {"id": "G%d" % i}}} for i in range(20)]
        batches = storyboard_llm.split_batch_entries(entries)
        self.assertTrue(batches)
        for batch in batches:
            self.assertLessEqual(len(batch), storyboard_llm.BATCH_MAX_UNITS)
        self.assertEqual(sum(len(b) for b in batches), 20)

    def test_segment_parser_splits_by_unit_marker(self):
        parsed = storyboard_llm.parse_batch_segments("【G1】甲。\n\n【G2】乙。\n")
        self.assertEqual(parsed, {"G1": "甲。", "G2": "乙。"})

    def test_segment_parser_returns_empty_on_garbage(self):
        self.assertEqual(storyboard_llm.parse_batch_segments("没有标记的一段话"), {})
        self.assertEqual(storyboard_llm.parse_batch_segments(""), {})

    def test_missing_key_never_calls_llm_in_batch_path(self):
        """没配 key → 一次请求都不发（批量与逐单元都不发）。"""
        run = self._make(configure=False)
        with patch("core.storyboard_llm._post_chat") as llm:
            data = self._canvas(run)
        llm.assert_not_called()
        self.assertEqual(data["storyboard_llm"]["llm_calls"], 0)
        for row in data["workflows"]:
            self.assertEqual(row["storyboard_auto_source"], "breakdown_fallback")
            self.assertEqual(row["llm_error"], "vlm_not_configured")
            self.assertTrue(row["storyboard_auto"])

    def test_missing_brief_uses_distinct_fallback_source(self):
        run = self._make(configure=False)
        run.params = dict(run.params or {}, brief_path="not-found.json")
        run.save(update_fields=["params", "updated_at"])
        with patch("core.storyboard_llm._post_chat") as llm:
            data = self._canvas(run)
        llm.assert_not_called()
        for row in data["workflows"]:
            self.assertEqual(row["storyboard_auto_source"], "brief_unavailable_fallback")
            self.assertEqual(row["llm_error"], "brief_unavailable")
            self.assertTrue(row["storyboard_auto"])


# ============================================================== ③ 手动失效端点
class InvalidateEndpointTest(StoryboardCacheBatchBase):
    """`POST /api/runs/{id}/remake/canvas/storyboard/invalidate`。"""

    def _invalidate(self, run, body=None):
        return self.client.post(
            "/api/runs/%d/remake/canvas/storyboard/invalidate" % run.id,
            body or {}, format="json")

    def test_invalidate_clears_failure_and_keeps_success(self):
        """只删失败结果，成功结果保留（省调用）。"""
        run = self._make(units=UNITS[:2])
        # G1 造一条失败缓存；G2 走 LLM 成功 → 两条缓存并存
        self._write_failure_cache(run, "G1")
        with patch("core.storyboard_llm._post_chat", return_value=VALID) as llm:
            self._canvas(run)
        rows = self._cache_rows()
        self.assertEqual({r["source"] for r in rows}, {"breakdown_fallback", "llm_brief"})

        response = self._invalidate(run)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["invalidated"], 1)
        rows = self._cache_rows()
        # 失败的那条被删了，成功的那条还在（省调用）
        self.assertEqual({r["source"] for r in rows}, {"llm_brief"})

    def test_invalidate_by_unit_only_touches_that_unit(self):
        run = self._make(units=UNITS[:2])
        g1 = self._write_failure_cache(run, "G1")
        g2 = self._write_failure_cache(run, "G2")
        response = self._invalidate(run, {"unit": "G1"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["invalidated"], 1)
        self.assertFalse(g1.exists())
        self.assertTrue(g2.exists())

    def test_invalidate_rejects_unknown_unit(self):
        run = self._make(units=UNITS[:1])
        response = self._invalidate(run, {"unit": "G99"})
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data["reason_code"], "unit_not_in_plan")

    def test_invalidate_does_not_touch_manual_storyboard(self):
        """人工分镜存在 `Run.params["storyboard"]`，与自动缓存无关 → 原样保留。"""
        run = self._make(units=UNITS[:1])
        self._set_storyboard(run, {"G1": "人工原文保持不变"})
        response = self._invalidate(run)
        self.assertEqual(response.status_code, 200, response.data)
        run.refresh_from_db()
        self.assertEqual((run.params or {})["storyboard"], {"G1": "人工原文保持不变"})

    def test_invalidate_then_canvas_retries_llm(self):
        """失效后再 GET → 会重新尝试 LLM（而不是继续吃回落缓存）。"""
        run = self._make(units=UNITS[:1])
        error = urllib.error.HTTPError(
            "https://unit-test.invalid/v1/chat/completions", 402, "Payment Required", None, None)
        with patch("core.storyboard_llm._post_chat", side_effect=error) as llm:
            self._canvas(run)
            self.assertEqual(llm.call_count, 1)
            response = self._invalidate(run)
            self.assertEqual(response.data["invalidated"], 1)
            self._canvas(run)
            self.assertEqual(llm.call_count, 2)

    def test_invalidate_keeps_other_run_cache(self):
        """不删其他 Run 的缓存（键含 brief_sha + unit_id → 天然隔离）。"""
        run_a = self._make(units=UNITS[:1])
        path_a = self._write_failure_cache(run_a, "G1")
        # 造一个**内容不同**的 brief（→ 别的 brief_sha → 别的键）的失败缓存
        other_brief = make_brief()
        other_brief["shots"][0]["visual"] = "完全不同的画面内容：海边的灯塔"
        (self.root / "brief2.json").write_text(
            json.dumps(other_brief, ensure_ascii=False), encoding="utf-8")
        run_b = self._make(units=UNITS[:1])
        run_b.params = dict(run_b.params or {}, brief_path="brief2.json")
        run_b.save(update_fields=["params", "updated_at"])
        path_b = self._write_failure_cache(run_b, "G1")
        self.assertNotEqual(path_a, path_b)

        response = self._invalidate(run_a)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["invalidated"], 1)
        self.assertFalse(path_a.exists())
        self.assertTrue(path_b.exists())      # 别的 Run 的失败缓存不动

    def test_invalidate_requires_remake_run(self):
        from core.models import Run
        run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={})
        response = self._invalidate(run)
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data["reason_code"], "not_a_remake_run")
