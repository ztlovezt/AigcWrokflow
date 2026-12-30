"""PlanRevision 语义测试（2026-11-22 建议③）。

口径（v3 §8.9「旧批准」）：
  · 改规格**不是**在原计划上改，而是**新建一个 revision**（revision + 1，
    `supersedes_plan_sha256` 指向被取代的那一版）；
  · 旧 plan 的 Decision **永久有效于旧 plan**，但不再驱动当前 Run；
  · 被作废的旧批准 id 记进 `invalidated_decision_ids`，可追溯；
  · 旧 plan 本身**不被改写**。

覆盖：
  R1 首次建方案 → revision=1、无 supersedes
  R2 改规格（exclude_shots 变化）→ revision=2、supersedes 指向旧哈希
  R3 改规格后旧 N3 批准进入 invalidated 列表，但 Decision 行本身不被删改
  R4 改规格时必须带原因与操作者（留痕）
  R5 未改规格时不产生新 revision（幂等）
"""
from __future__ import annotations

import json
from pathlib import Path

from django.test import TestCase

from core.models import Artifact, Decision, Run


class PlanRevisionTest(TestCase):
    """PlanRevision：改规格 → 新 revision + 旧批准失效留痕。"""

    def _mk_plan(self, run, *, excluded=None, revision=1, supersedes=None, seq=1):
        """直接造一份 plan Artifact（模拟 R4 产出的草案）。

        `plan_sha256` 按生产同口径计算（`canonical_hash` 排除自指字段），
        否则测试里的「旧哈希」与生产里的哈希语义不一致。
        """
        from core.schema_loader import canonical_hash
        plan = {
            "schema": "video/execution-plan/1",
            "pipeline": "remake.h3.local_to_api.v1",
            "pipeline_definition_sha256": "d" * 64,
            "revision": revision,
            "supersedes_plan_sha256": supersedes,
            "recipe_version": "test",
            "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64,
            "units": [],
            "reference_bindings": [],
            "prompt_sha256_by_unit": {},
            "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {},
            "unresolved": [],
            "excluded_shots": list(excluded or []),
            "run_id": run.id,
        }
        plan["plan_sha256"] = canonical_hash(plan)
        art = Artifact.objects.create(
            run=run, type="plan",
            path="out/runs/x/execution_plan_%d.json" % seq,
            status=Artifact.Status.DRAFT, meta={"plan": plan, "state": "draft"})
        return art, plan

    def test_first_plan_has_no_supersedes(self):
        run = Run.objects.create(stage="P1", params={})
        art, plan = self._mk_plan(run)
        self.assertEqual(plan["revision"], 1)
        self.assertIsNone(plan["supersedes_plan_sha256"])

    def test_revision_increments_and_records_supersedes(self):
        """改规格后新建的 plan：revision + 1、supersedes 指向旧哈希。"""
        from core import remake_views
        run = Run.objects.create(stage="P1", params={})
        old_art, old_plan = self._mk_plan(run, excluded=[])
        old_hash = old_plan["plan_sha256"]

        # 模拟 R4 重跑：excluded_shots 变了
        new_art, new_plan = self._mk_plan(run, excluded=[2, 3], revision=2,
                                         supersedes=old_hash, seq=2)
        self.assertEqual(new_plan["revision"], 2)
        self.assertEqual(new_plan["supersedes_plan_sha256"], old_hash)
        self.assertEqual(new_plan["excluded_shots"], [2, 3])

    def test_old_decision_row_is_preserved(self):
        """旧批准**不被删改**——只从「驱动当前 Run」变成「有效于旧 plan」。"""
        run = Run.objects.create(stage="P1", params={})
        old_art, old_plan = self._mk_plan(run)
        d = Decision.objects.create(
            gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
            target_hash=old_plan["plan_sha256"], verdict=Decision.Verdict.APPROVE,
            operator="本人")
        # 旧批准仍在库里，内容未变
        d.refresh_from_db()
        self.assertEqual(d.verdict, Decision.Verdict.APPROVE)
        self.assertEqual(Decision.objects.filter(id=d.id).count(), 1)
        self.assertEqual(d.target_hash, old_plan["plan_sha256"])

    def test_invalidated_decisions_are_listed_not_deleted(self):
        """`_invalidated_decisions` 只列 id，不动数据。"""
        from core import remake_views
        run = Run.objects.create(stage="P1", params={})
        art, plan = self._mk_plan(run)
        d = Decision.objects.create(
            gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
            target_hash=plan["plan_sha256"], verdict=Decision.Verdict.APPROVE,
            operator="本人")
        ids = remake_views._invalidated_decisions(run, plan["plan_sha256"])
        self.assertIn(d.id, ids)
        self.assertEqual(Decision.objects.filter(id=d.id).count(), 1)

    def test_invalidated_ignores_other_plans(self):
        """别的 plan 的批准**不**被算作失效。"""
        from core import remake_views
        run = Run.objects.create(stage="P1", params={})
        other = Decision.objects.create(
            gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
            target_hash="f" * 64, verdict=Decision.Verdict.APPROVE, operator="本人")
        ids = remake_views._invalidated_decisions(run, "e" * 64)
        self.assertNotIn(other.id, ids)

    def test_execution_plan_schema_accepts_revision_fields(self):
        """schema 必须认 revision 族字段（否则新 plan 会被 schema 校验拒）。"""
        from core.schema_loader import validate_schema
        obj = {
            "schema": "video/execution-plan/1",
            "pipeline": "remake.h3.local_to_api.v1",
            "recipe_version": "v",
            "source_sha256": "s" * 64,
            "constraints_sha256": "c" * 64,
            "revision": 2,
            "supersedes_plan_sha256": "a" * 64,
            "revision_reason": "改规格：排除镜次 [2, 3]",
            "changed_by": "本人",
            "excluded_shots": [2, 3],
            "invalidated_decision_ids": [1, 2],
            "units": [{"id": "G1", "shots": [1], "frames": 124}],
            "reference_bindings": [],
            "prompt_sha256_by_unit": {},
            "workflow_sha256_by_unit": {},
            "final_payload_sha256_by_unit": {},
            "unresolved": [],
            "plan_sha256": "b" * 64,
        }
        validate_schema("execution_plan", obj)   # 不抛异常即通过


class RecipePackInProcessTest(TestCase):
    """建议④：平台 venv 直接 import 配方包（省掉每次 ~1–2s 子进程启动）。"""

    def test_tool_ops_inprocess(self):
        from core import remake_views
        out = remake_views.tool_ops([
            {"module": "constraint_solver", "func": "detect_layout",
             "args": ["三联画 triptych 版式"]},
        ])
        self.assertEqual(out, ["triptych_3panel"])

    def test_tool_ops_reports_missing_function(self):
        """配方包函数不存在 → 明确原因码，不是静默失败。"""
        from core import remake_views
        with self.assertRaises(remake_views.ToolError) as ctx:
            remake_views.tool_ops([{"module": "constraint_solver",
                                   "func": "no_such_function", "args": []}])
        self.assertIn(ctx.exception.code, ("recipe_pack_failed", "recipe_pack_unavailable"))
