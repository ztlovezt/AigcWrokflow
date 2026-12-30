"""P2 · 配额模型泛化（频次型 + 预算型）与 T5 任务卡。

**验收口径**：
1. 任务卡目录里有 T5（platform=bili · mode=remake · stage=P2 · lane=R）；
2. **T5 不得套用 `check_frequency`** —— B 站没有周配额红线；
   （用「把 check_frequency 打成一炸就响」的桩守住这条）
3. T1–T4 仍是频次型（次/周），且**卡片内容一个字段都没变**（零变化）；
4. T5 是预算型（美元/月 + GPU-min/日），**没有** weekly 字段；
5. T5 不进「采集任务」网格的判据由后端给（lane=R），前端据此过滤。
"""
from __future__ import annotations

from unittest import mock

from django.test import TestCase

from core import compliance, node_labels, quota_model


class QuotaModelTest(TestCase):
    """配额模型。"""

    def test_t5_card_identity(self):
        card = quota_model.t5_task_card()
        self.assertEqual(card["key"], "T5")
        self.assertEqual(card["platform"], "bili")
        self.assertEqual(card["mode"], "remake")
        self.assertEqual(card["stage"], "P2")
        self.assertEqual(card["lane"], quota_model.LANE_REMAKE)
        self.assertEqual(card["track"], "再生产轨道 R")

    def test_t5_quota_is_budget_type(self):
        q = quota_model.t5_task_card()["quota"]
        self.assertEqual(q["kind"], quota_model.KIND_BUDGET)
        self.assertIn("usd_limit", q)
        self.assertIn("usd_used", q)
        self.assertIn("gpu_min_limit_per_day", q)
        self.assertIn("gpu_min_used", q)
        # 预算型**没有**频次字段
        self.assertNotIn("weekly_max", q)
        self.assertNotIn("weekly_used", q)
        self.assertNotIn("remaining", q)
        self.assertFalse(q["frequency_applied"])

    def test_t5_quota_never_calls_check_frequency(self):
        """红线：B 站无周配额红线 —— T5 的配额**不得**经过 check_frequency。"""
        with mock.patch.object(compliance, "check_frequency",
                               side_effect=AssertionError("T5 不该走 check_frequency")):
            q = quota_model.budget_quota("bili")
        self.assertEqual(q["kind"], quota_model.KIND_BUDGET)
        self.assertFalse(q["frequency_applied"])

    def test_frequency_quota_keeps_p1_shape(self):
        """T1–T4 的频次型口径与 P1 完全一致。"""
        q = quota_model.frequency_quota("douyin")
        self.assertEqual(q["kind"], quota_model.KIND_FREQUENCY)
        for key in ("weekly_used", "weekly_max", "remaining", "reset_at"):
            self.assertIn(key, q)

    def test_all_task_cards_appends_t5_and_keeps_others(self):
        base = [{"key": t["key"], "name": t["name"]} for t in node_labels.TASK_TEMPLATES]
        cards = quota_model.all_task_cards(base)
        self.assertEqual(len(cards), len(base) + 1)
        # T1–T4 的卡片**原样保留**（零变化）
        self.assertEqual(cards[:-1], base)
        self.assertEqual(cards[-1]["key"], "T5")


class TaskTemplatesEndpointTest(TestCase):
    """GET /api/task-templates —— 目录里有 T5，T1–T4 不变。"""

    def test_endpoint_contains_t5_and_keeps_t1_t4(self):
        from django.test import Client
        c = Client()
        resp = c.get("/api/task-templates")
        self.assertEqual(resp.status_code, 200)
        tasks = resp.json()["tasks"]
        keys = [t["key"] for t in tasks]
        self.assertIn("T5", keys)
        for k in ("T1", "T2", "T3", "T4"):
            self.assertIn(k, keys)
        # T1–T4 的既有字段一字不改
        t1 = next(t for t in tasks if t["key"] == "T1")
        self.assertEqual(t1["platform"], "douyin")
        self.assertEqual(t1["mode"], "search")
        self.assertEqual(t1["quota"]["kind"], quota_model.KIND_FREQUENCY)
        self.assertIn("weekly_max", t1["quota"])
        # T5 是预算型
        t5 = next(t for t in tasks if t["key"] == "T5")
        self.assertEqual(t5["quota"]["kind"], quota_model.KIND_BUDGET)
        self.assertEqual(t5["lane"], "R")
        self.assertNotIn("weekly_max", t5["quota"])

    def test_endpoint_task_count_is_five(self):
        from django.test import Client
        resp = Client().get("/api/task-templates")
        self.assertEqual(len(resp.json()["tasks"]), 5)
