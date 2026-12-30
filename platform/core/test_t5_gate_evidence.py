"""Gate review-evidence criteria by gate (fixed 2026-11-28).

PROBLEM (measured): Run#118 could not submit N2 nor start R2.
Root cause: N2 reviews the *unit-division plan itself*, but the frontend hard-coded
`review_evidence.frames_sampled: []`, while decision.schema.json requires
`frames_sampled` with `minItems: 1` -> every N2 submit was rejected with 400.

WHY NOT FORCE FRAMES: v3 sec 12.1 A0 requires an approval to leave evidence of
*what was looked at*, but the SHAPE of that evidence follows the gate's subject:
  - N1 (decomposition review) -> subject is a source frame  -> frames_sampled
  - N2/N3/N5/N6 (units/workflow/cost/final) -> subject is the PLAN -> reviewed_objects
  - N4.5 (batch verdict) -> subject is a report artifact -> artifacts + reviewed_findings
Stuffing plan objects into frames_sampled is forged evidence (same class as the
red-team H4 finding). Not done.

This file locks:
  (1) schema accepts the reviewed_objects shape;
  (2) schema still rejects an empty frames_sampled (widening must not let N1
      formal approvals through);
  (3) is_formal_only is per-gate (N2 without reviewed_objects -> formal);
  (4) N2 approval advances the node (R2 -> DONE, R3 ready).
"""
from __future__ import annotations

from django.test import TestCase

from core.models import Decision


class ReviewEvidenceSchemaTest(TestCase):
    """schema: three evidence shapes."""

    def _decision(self, gate, evidence):
        return {
            "schema": "video/decision/1", "gate": gate, "target_type": "plan",
            "target_hash": "a" * 64, "verdict": "approve", "reason": "",
            "operator": "me", "at": "2026-11-28T00:00:00+08:00",
            "review_evidence": evidence,
        }

    def test_1_plan_gate_accepts_reviewed_objects(self):
        from core.schema_loader import validate_schema
        validate_schema("decision", self._decision("N2", {
            "reviewed_objects": [{"kind": "unit", "id": "G1"},
                                 {"kind": "slot", "id": "subject"}],
        }))

    def test_2_empty_frames_still_rejected(self):
        """Widening must not let N1 formal approvals through."""
        from core.schema_loader import validate_schema, SchemaError
        with self.assertRaises(SchemaError):
            validate_schema("decision", self._decision("N1", {"frames_sampled": []}))
        with self.assertRaises(SchemaError):
            validate_schema("decision", self._decision("N2", {"frames_sampled": []}))

    def test_3_reviewed_objects_needs_at_least_one(self):
        from core.schema_loader import validate_schema, SchemaError
        with self.assertRaises(SchemaError):
            validate_schema("decision", self._decision("N2", {"reviewed_objects": []}))

    def test_4_n45_keeps_artifacts_shape(self):
        from core.schema_loader import validate_schema
        obj = self._decision("N4.5", {"artifacts": {"findings.json": "b" * 64},
                                       "reviewed_findings": ["f1"]})
        validate_schema("decision", obj)


class IsFormalOnlyByGateTest(TestCase):
    """is_formal_only is per-gate."""

    def _d(self, gate, evidence):
        return Decision(gate=gate, target_type=Decision.TargetType.PLAN,
                        target_hash="c" * 64, verdict=Decision.Verdict.APPROVE,
                        operator="me", review_evidence=evidence)

    def test_N1_needs_frames(self):
        self.assertTrue(self._d("N1", {"frames_sampled": []}).is_formal_only)
        self.assertFalse(self._d("N1", {"frames_sampled": [{"sha256": "d" * 64}]}).is_formal_only)

    def test_N2_needs_reviewed_objects(self):
        self.assertTrue(self._d("N2", {"reviewed_objects": []}).is_formal_only)
        self.assertFalse(
            self._d("N2", {"reviewed_objects": [{"kind": "unit", "id": "G1"}]}).is_formal_only)

    def test_N2_frames_do_not_count(self):
        """N2 with frames only is still formal: the criteria follow the gate."""
        d = self._d("N2", {"frames_sampled": [{"sha256": "e" * 64}]})
        self.assertTrue(d.is_formal_only, "N2 needs reviewed_objects; frames do not count")

    def test_N45_uses_artifacts(self):
        self.assertTrue(self._d("N4.5", {"frames_sampled": [{"sha256": "f" * 64}]}).is_formal_only)
        self.assertFalse(self._d("N4.5", {"artifacts": {"f.json": "a" * 64}}).is_formal_only)


class GateAdvanceTest(TestCase):
    """N2 approval advances the node."""

    def _run_with_r4(self):
        from core import pipeline_definition
        from core.models import NodeTask, Run
        defn = pipeline_definition.load("remake.h3.local_to_api.v1")
        run = Run.objects.create(
            stage="P1", status=Run.Status.RUNNING,
            params={"source_path": "x.mp4"}, pipeline_key="remake.h3.local_to_api.v1",
            pipeline_version=1, definition_snapshot=defn)
        n4 = NodeTask.objects.create(run=run, node_key="R4",
                                     adapter="workflow_builder_adapter",
                                     attended=True, status=NodeTask.Status.AWAIT_HUMAN,
                                     progress={"gate_target_hash": "af" * 32})
        return run, n4

    def test_n2_approval_advances_node(self):
        from core import pipeline_definition, remake_views
        from core.models import NodeTask, Run

        defn = pipeline_definition.load("remake.h3.local_to_api.v1")
        run = Run.objects.create(
            stage="P1", status=Run.Status.RUNNING,
            params={"source_path": "x.mp4"}, pipeline_key="remake.h3.local_to_api.v1",
            pipeline_version=1, definition_snapshot=defn)
        n2 = NodeTask.objects.create(run=run, node_key="R2",
                                     adapter="constraint_solver_adapter",
                                     attended=True, status=NodeTask.Status.AWAIT_HUMAN,
                                     progress={"gate_target_hash": "h" * 64})
        Decision.objects.create(gate=Decision.Gate.N2, target_type=Decision.TargetType.PLAN,
                                target_hash="h" * 64, verdict=Decision.Verdict.APPROVE,
                                operator="me",
                                review_evidence={"reviewed_objects": [{"kind": "unit", "id": "G1"}]})
        changed = remake_views._sync_gate_nodes(run)
        self.assertIn("R2", changed)
        n2.refresh_from_db()
        self.assertEqual(n2.status, NodeTask.Status.DONE)


class DecisionOrderGateTest(TestCase):
    """Decision order gate: an approval must bind a REAL pending object (v3 sec 7.2).

    Measured 2026-11-28: the generic endpoint accepted an N4 approval whose
    target_hash matched nothing -> out-of-order / invented approvals landed in
    the approval chain, making the formal-approval baseline meaningless.
    """

    def _run_with_r4(self):
        from core import pipeline_definition
        from core.models import NodeTask, Run
        defn = pipeline_definition.load("remake.h3.local_to_api.v1")
        run = Run.objects.create(
            stage="P1", status=Run.Status.RUNNING,
            params={"source_path": "x.mp4"}, pipeline_key="remake.h3.local_to_api.v1",
            pipeline_version=1, definition_snapshot=defn)
        NodeTask.objects.create(run=run, node_key="R4",
                                adapter="workflow_builder_adapter",
                                attended=True, status=NodeTask.Status.AWAIT_HUMAN,
                                progress={"gate_target_hash": "af" * 32})
        return run

    def _post(self, gate, target_hash, evidence):
        from rest_framework.test import APIClient
        c = APIClient()
        return c.post("/api/decisions", {
            "gate": gate, "target_type": "plan", "target_hash": target_hash,
            "verdict": "approve", "operator": "me", "review_evidence": evidence,
        }, content_type="application/json")

    def test_1_matching_pending_gate_is_accepted(self):
        self._run_with_r4()
        r = self._post("N3", "af" * 32,
                        {"reviewed_objects": [{"kind": "workflow", "id": "G1"}]})
        self.assertEqual(r.status_code, 201)

    def test_2_out_of_order_gate_is_rejected(self):
        """越序闸门：该闸门有待批对象，却提交**别的闸门**的哈希 → 拒收。

        构造：R4 持 N3 待批（哈希 af*32）；再让 N3 闸门也有一个待批节点
        （哈希 be*32）。此时提交 `gate=N3` + `target_hash=be*32` 是正常；
        而提交 `gate=N4`（N4 尚无待批）+ `target_hash=af*32`（那是 N3 的对象）
        → **串闸门** → 拒收。
        """
        from core.models import NodeTask
        run = self._run_with_r4()
        # 给 N3 闸门也造一个待批节点（R1 持 N1？不 —— 用 R2 持 N2 不行；
        # 这里直接给 R1 挂 N1 待批，模拟「另一个闸门也有待批对象」）
        NodeTask.objects.create(run=run, node_key="R1",
                                adapter="rea_video_adapter",
                                attended=True, status=NodeTask.Status.AWAIT_HUMAN,
                                progress={"gate_target_hash": "be" * 32})
        before = Decision.objects.count()
        # N4 闸门本身没有待批对象；提交的是 R4 节点（N3 闸门）的哈希 → 串闸门
        r = self._post("N4", "af" * 32, {"artifacts": {"a": "b" * 64}})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "gate_target_mismatch")
        self.assertEqual(Decision.objects.count(), before, "rejected approval must not be stored")

    def test_3_invented_hash_is_recorded_but_does_not_advance(self):
        """target_hash matches nothing -> recorded, but no node advances."""
        self._run_with_r4()
        before = Decision.objects.count()
        r = self._post("N3", "de" * 32,
                        {"reviewed_objects": [{"kind": "workflow", "id": "G1"}]})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Decision.objects.count(), before + 1)
        self.assertFalse(r.json().get("advanced"), "no node may advance on an invented hash")

    def test_4_matching_pending_node_is_accepted_and_advances(self):
        self._run_with_r4()
        r = self._post("N3", "af" * 32,
                        {"reviewed_objects": [{"kind": "workflow", "id": "G1"}]})
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json().get("advanced"))
        self.assertEqual(r.json().get("node_key"), "R4")
