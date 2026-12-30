"""P2 · 自愈白名单与 HEALING 状态（`core.healing` + `core.remake_runner`）。

**验收口径**（v3 §7.7）：
1. 白名单**恰好三条**（资产审核失败 / 跨镜漂移 / 音画不齐），各有作用域上限；
2. **白名单内的自动返工不占用 M6 人工决策预算** —— 不新增 Decision，
   闸门口的 `decision_count` 不增；
3. **白名单外必须升级为人工 Decision**（涉原创 / 许可 / 预算 / 超上限，
   以及未知触发、作用域越界）；
4. **自愈不得改写 Brief / 分镜 / 交付规格** —— 越界补丁一律拒绝；
5. Attempt 状态机支持 `RUNNING ↔ HEALING`，痕迹是 `{trigger, action, scope, attempt}`；
6. 每次自愈留审计日志（可导出），白名单表带 owner。
"""
from __future__ import annotations

import json

from django.test import TransactionTestCase

from core import healing, remake_runner
from core.models import Decision, ExecutionAttempt, NodeTask, Run

PLAN_HASH = "b" * 64


class HealingWhitelistTest(TransactionTestCase):
    """白名单判定（纯逻辑）。"""

    def test_whitelist_has_exactly_three_rules(self):
        self.assertEqual(len(healing.WHITELIST), 3)
        triggers = {r.trigger for r in healing.WHITELIST}
        self.assertEqual(triggers, {"asset_review_failed", "cross_shot_drift",
                                    "audio_video_mismatch"})

    def test_rule_scopes_match_v3_7_7(self):
        by = {r.trigger: r for r in healing.WHITELIST}
        # 资产审核失败 → 换资产渲染形态（单资产）
        self.assertEqual(by["asset_review_failed"].action, "swap_asset_rendering")
        self.assertEqual(by["asset_review_failed"].max_assets, 1)
        # 跨镜漂移 → 提参考图权重 / 重建基准图（单资产或单镜头）
        self.assertEqual(by["cross_shot_drift"].action,
                         "raise_reference_weight_or_rebuild_base")
        self.assertEqual(by["cross_shot_drift"].max_assets, 1)
        self.assertEqual(by["cross_shot_drift"].max_shots, 1)
        # 音画不齐 → 按音频时长反约束镜头长度（单镜头）
        self.assertEqual(by["audio_video_mismatch"].action,
                         "constrain_shot_length_by_audio")
        self.assertEqual(by["audio_video_mismatch"].max_shots, 1)

    def test_whitelist_has_owner(self):
        for rule in healing.WHITELIST:
            self.assertTrue(rule.owner)
        self.assertEqual(healing.WHITELIST_OWNER, healing.WHITELIST[0].owner)

    def test_three_triggers_are_auto(self):
        for trigger in ("asset_review_failed", "cross_shot_drift",
                        "audio_video_mismatch"):
            d = healing.classify(trigger)
            self.assertTrue(d.allowed)
            self.assertEqual(d.mode, healing.MODE_AUTO)
            # 白名单内自动返工**不占人工决策预算**
            self.assertEqual(d.decision_budget_delta, 0)

    def test_forbidden_categories_must_be_human(self):
        for category in ("originality", "licensing", "budget", "over_limit"):
            d = healing.classify("asset_review_failed", extra={"category": category})
            self.assertFalse(d.allowed)
            self.assertEqual(d.mode, healing.MODE_HUMAN)
            self.assertEqual(d.decision_budget_delta, 1)
            self.assertIn("禁止自动自愈", d.reason)

    def test_unknown_trigger_escalates_to_human(self):
        d = healing.classify("something_else")
        self.assertFalse(d.allowed)
        self.assertEqual(d.mode, healing.MODE_HUMAN)
        self.assertEqual(d.decision_budget_delta, 1)
        self.assertEqual(d.reason_code, "heal_not_in_whitelist")

    def test_scope_over_limit_escalates_to_human(self):
        d = healing.classify("asset_review_failed", units=1, assets=2, shots=0)
        self.assertFalse(d.allowed)
        self.assertEqual(d.mode, healing.MODE_HUMAN)
        self.assertEqual(d.reason_code, "heal_scope_exceeded")

    def test_patch_cannot_touch_brief_storyboard_or_delivery(self):
        for key in ("brief", "storyboard", "delivery_spec", "prompt", "units"):
            ok, why = healing.validate_patch({key: "x"})
            self.assertFalse(ok, "补丁键 %s 必须被拒" % key)
            self.assertIn("不得", why)

    def test_patch_out_of_rule_scope_is_rejected(self):
        rule = healing.WHITELIST_BY_TRIGGER["asset_review_failed"]
        ok, why = healing.validate_patch({"shot_duration_s": 3.0}, rule)
        self.assertFalse(ok)
        self.assertIn("越界", why)
        ok, _ = healing.validate_patch({"asset_rendering": "stylized_technical_board"}, rule)
        self.assertTrue(ok)

    def test_whitelist_view_exposes_owner_and_invariants(self):
        view = healing.whitelist_view()
        self.assertTrue(view["owner"])
        self.assertEqual(len(view["rules"]), 3)
        self.assertEqual(len(view["forbidden"]), 4)
        self.assertTrue(any("不占用" in i for i in view["invariants"]))


class HealingExecutionTest(TransactionTestCase):
    """执行 + 审计 + 决策预算。"""

    def setUp(self):
        self.run = Run.objects.create(stage="P2", status=Run.Status.RUNNING, params={})
        # 自愈审计日志是**文件**（不进事务），测试库回滚不会清它 → 先清干净，
        # 否则上一轮跑过的记录会让「审计条数」断言飘。
        from django.conf import settings
        from pathlib import Path
        log = Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%d" % self.run.id) / "heal_log.jsonl"
        if log.is_file():
            log.unlink()
        self.node = NodeTask.objects.create(run=self.run, node_key="R5", adapter="x")
        enq = remake_runner.enqueue(run=self.run, node_key="R5", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        self.attempt = remake_runner.claim_job(enq.job_key, "w1")
        # 推到 RUNNING（模拟外部已受理）
        self.assertTrue(remake_runner.transition_attempt(
            self.attempt, ExecutionAttempt.State.RUNNING))

    def test_healing_transition_and_trace(self):
        ok = remake_runner.healing(self.attempt, trigger="cross_shot_drift",
                                   action="raise_reference_weight_or_rebuild_base",
                                   scope={"units": 1, "assets": 1, "shots": 1},
                                   detail="跨镜漂移")
        self.assertTrue(ok)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.state, ExecutionAttempt.State.HEALING)
        heal = self.attempt.heal or {}
        # 四元组：{trigger, action, scope, attempt}
        for key in ("trigger", "action", "scope", "attempt"):
            self.assertIn(key, heal)
        self.assertEqual(heal["trigger"], "cross_shot_drift")
        self.assertEqual(heal["attempt"], self.attempt.attempt_no)

        # HEALING → RUNNING
        self.assertTrue(remake_runner.resume_from_healing(self.attempt))
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.state, ExecutionAttempt.State.RUNNING)

    def test_auto_heal_does_not_consume_decision_budget(self):
        before = Decision.objects.filter(gate=Decision.Gate.N4).count()
        self.assertTrue(remake_runner.healing(
            self.attempt, trigger="asset_review_failed",
            action="swap_asset_rendering", scope={"units": 1, "assets": 1, "shots": 0}))
        decision = healing.classify("asset_review_failed", assets=1)
        heal = healing.apply_auto_heal(self.attempt, decision,
                                       {"asset_rendering": "stylized_technical_board"})
        self.assertEqual(heal["mode"], healing.MODE_AUTO)
        self.assertEqual(heal["decision_budget_delta"], 0)
        # **没有**新增 Decision → M6 人工决策预算不增
        after = Decision.objects.filter(gate=Decision.Gate.N4).count()
        self.assertEqual(after, before)

    def test_auto_heal_writes_audit_log(self):
        remake_runner.healing(self.attempt, trigger="audio_video_mismatch",
                              action="constrain_shot_length_by_audio",
                              scope={"shots": 1})
        decision = healing.classify("audio_video_mismatch", shots=1)
        healing.apply_auto_heal(self.attempt, decision,
                                {"shot_index": 2, "shot_duration_s": 3.04})
        export = healing.export_audit(self.run)
        self.assertEqual(export["count"], 1)
        self.assertEqual(export["auto_heals"], 1)
        self.assertEqual(export["decision_budget_delta"], 0)
        self.assertTrue(export["exists"])
        # 审计文件可读且是 JSONL
        with open(export["path"], encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        self.assertEqual(rows[0]["trigger"], "audio_video_mismatch")

    def test_escalation_requires_human_decision_and_costs_budget(self):
        before = Decision.objects.filter(gate=Decision.Gate.N4).count()
        remake_runner.healing(self.attempt, trigger="budget_overrun",
                              action="escalate_to_human", scope={"units": 1})
        decision = healing.classify("budget_overrun")
        self.assertEqual(decision.mode, healing.MODE_HUMAN)
        heal = healing.escalate(self.attempt, decision, note="超出预算")
        self.assertTrue(heal["requires_human_decision"])
        self.assertEqual(heal["decision_budget_delta"], 1)
        # 升级本身**不代人生成 Decision**（人的决定必须由人做）
        self.assertEqual(Decision.objects.filter(gate=Decision.Gate.N4).count(), before)
        budget = healing.budget_report(self.run)
        self.assertEqual(budget["escalation_count"], 1)
        self.assertEqual(budget["decision_budget_delta"], 1)

    def test_auto_heal_rejects_out_of_scope_patch(self):
        remake_runner.healing(self.attempt, trigger="asset_review_failed",
                              action="swap_asset_rendering", scope={})
        decision = healing.classify("asset_review_failed")
        with self.assertRaises(healing.HealError) as ctx:
            healing.apply_auto_heal(self.attempt, decision, {"brief": "改写 brief"})
        self.assertEqual(ctx.exception.code, "patch_out_of_scope")

    def test_auto_heal_requires_healing_state(self):
        decision = healing.classify("asset_review_failed")
        with self.assertRaises(healing.HealError) as ctx:
            healing.apply_auto_heal(self.attempt, decision, {"asset_rendering": "x"})
        self.assertEqual(ctx.exception.code, "attempt_not_healing")
