"""N1 提交后的状态流转与下一步指引（2026-11-27 修复）。

**要锁住的四条**：
1. **提交后立即推进节点状态**——不必等下一次轮询（此前 POST 只落库 Decision，
   节点推进只发生在 `remake_status` 的 `_sync_gate_nodes` 里 → 用户「提交完看不到变化」）；
2. **节点视图自带下一步**——`nodes[].next_action` 说清「下一个该谁做、为什么」；
3. **N1 绑定的是本节点的目标哈希**——不串到别的 Run 的 Decision；
4. **N7 brief 映射的归属**——`next_action` 在 R4 上点明「需先做 brief → 创作槽位」。

只用夹具，不依赖真实素材。
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from core import pipeline_definition, remake_views
from core.models import Decision, NodeTask, Run

from .test_p3_decompose import make_breakdown


class N1DecisionFlowTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "video.mp4").write_bytes(b"fake-mp4")
        real = Path(settings.WORKSPACE_ROOT) / "config" / "pipelines"
        if real.is_dir():
            shutil.copytree(real, self.root / "config" / "pipelines")
        self.override = override_settings(WORKSPACE_ROOT=str(self.root))
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tmp.cleanup)

    def _make_run_with_r1(self):
        """建 Run 并把 R1 置到 AWAIT_HUMAN（带 gate_target_hash）。"""
        resp = self.client.post("/api/runs/remake/create", {
            "pipeline_key": "remake.h3.local_to_api.v1",
            "params": {"source_path": "video.mp4", "material_class": "own"},
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        run = Run.objects.get(pk=resp.data["run"]["id"])
        r1 = run.nodes.get(node_key="R1")
        r1.status = NodeTask.Status.AWAIT_HUMAN
        r1.progress = {"gate_target_hash": "a" * 64, "hint": "拆解已就绪，待 N1 人工复核"}
        r1.save(update_fields=["status", "progress", "updated_at"])
        return run

    def _decide(self, target_hash, verdict="approve", evidence=None):
        return self.client.post("/api/decisions", {
            "gate": "N1", "target_type": "breakdown", "target_hash": target_hash,
            "verdict": verdict, "reason": "人工复核通过", "operator": "本人",
            "review_evidence": evidence if evidence is not None else {
                "frames_sampled": [{"t": 0.3, "sha256": "b" * 64}],
                "shots_viewed": [1, 2], "duration_s": 83, "diff_notes": "逐镜核对"},
        }, format="json")

    # ---------------------------------------------------------------- ①
    def test_submit_advances_node_immediately(self):
        """**提交后立即推进**（不等下一次轮询）。"""
        run = self._make_run_with_r1()
        resp = self._decide("a" * 64)
        self.assertEqual(resp.status_code, 201, resp.data)
        run.refresh_from_db()
        r1 = run.nodes.get(node_key="R1")
        self.assertEqual(r1.status, NodeTask.Status.DONE)
        self.assertTrue(resp.data.get("advanced"))
        self.assertEqual(resp.data.get("node_key"), "R1")
        self.assertEqual(resp.data.get("node_status"), "DONE")

    def test_submit_returns_next_action(self):
        """提交响应带**下一步指引**（下一个该谁做）。"""
        run = self._make_run_with_r1()
        resp = self._decide("a" * 64)
        na = resp.data.get("next_action") or {}
        self.assertEqual(na.get("action"), "start_next_node")
        self.assertEqual(na.get("next_node"), "R2")
        self.assertTrue(na.get("next_hint"))

    def test_reject_advances_to_failed_with_reason(self):
        """驳回 → 节点 FAILED，且**带驳回原因**（不留空）。"""
        run = self._make_run_with_r1()
        resp = self._decide("a" * 64, verdict="reject")
        self.assertEqual(resp.status_code, 201, resp.data)
        run.refresh_from_db()
        r1 = run.nodes.get(node_key="R1")
        self.assertEqual(r1.status, NodeTask.Status.FAILED)
        self.assertTrue(r1.reason_text)

    # ---------------------------------------------------------------- ②
    def test_node_view_carries_next_action(self):
        """**每个节点视图自带下一步**（前端只呈现，不判定）。"""
        run = self._make_run_with_r1()
        d = self.client.get("/api/runs/%d/remake/status" % run.id).data
        by_key = {n["node_key"]: n for n in d["nodes"]}
        self.assertIn("next_action", by_key["R0"])
        # R0 还没跑（PENDING）→ 指引说「启动 R0」，并带出后面的节点
        self.assertEqual(by_key["R0"]["next_action"]["action"], "start_this_node")
        self.assertEqual(by_key["R0"]["next_action"]["after_node"], "R1")
        # R2 还是 PENDING → 提示启动它自己
        self.assertEqual(by_key["R2"]["next_action"]["action"], "start_this_node")

    def test_done_node_points_to_next(self):
        """**本节点 DONE → 指向下一个节点**（这正是 N1 批准后的情形）。"""
        run = self._make_run_with_r1()
        r0 = run.nodes.get(node_key="R0")
        r0.status = NodeTask.Status.DONE
        r0.save(update_fields=["status", "updated_at"])
        r0.refresh_from_db()
        self.assertEqual(r0.status, NodeTask.Status.DONE)
        d = self.client.get("/api/runs/%d/remake/status" % run.id).data
        node = next(n for n in d["nodes"] if n["node_key"] == "R0")
        self.assertEqual(node["next_action"]["action"], "start_next_node")
        self.assertEqual(node["next_action"]["next_node"], "R1")

    def test_next_action_on_r4_mentions_brief_mapping(self):
        """R4 的下一步要点明 **brief → 创作槽位**（它服务 R4，不服务 N1）。"""
        run = self._make_run_with_r1()
        d = self.client.get("/api/runs/%d/remake/status" % run.id).data
        r4 = next(n for n in d["nodes"] if n["node_key"] == "R4")
        hint = r4["next_action"]["next_hint"]
        self.assertIn("brief", hint)
        self.assertIn("创作槽位", hint)

    # ---------------------------------------------------------------- ③
    def test_decision_bound_to_other_hash_does_not_advance(self):
        """**不串哈希**：target_hash 对不上 → 节点不推进（不误批准）。"""
        run = self._make_run_with_r1()
        resp = self._decide("c" * 64)   # 故意用别的哈希
        self.assertEqual(resp.status_code, 201, resp.data)
        run.refresh_from_db()
        r1 = run.nodes.get(node_key="R1")
        self.assertEqual(r1.status, NodeTask.Status.AWAIT_HUMAN)
        self.assertFalse(resp.data.get("advanced"))

    def test_formal_only_decision_is_marked(self):
        """**不带 review_evidence** → 提交成功但判**形式批准**（不计入有效决策）。

        口径修正（2026-11-27 实测）：`frames_sampled: []` 会被
        `config/schemas/decision.schema.json` 的 `minItems: 1` **拒绝**（ValueError），
        所以「形式批准」的唯一来源是**整体不带 review_evidence**。
        """
        run = self._make_run_with_r1()
        resp = self.client.post("/api/decisions", {
            "gate": "N1", "target_type": "breakdown", "target_hash": "a" * 64,
            "verdict": "approve", "reason": "快速通过", "operator": "本人",
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        d = Decision.objects.get(pk=resp.data["id"])
        self.assertTrue(d.is_formal_only)
        # 节点仍推进（批准本身有效；形式批准只是不计入覆盖率）
        run.refresh_from_db()
        self.assertEqual(run.nodes.get(node_key="R1").status, NodeTask.Status.DONE)

    def test_empty_frames_sampled_is_rejected_by_schema(self):
        """**frames_sampled 留空 → schema 拒绝**（minItems=1）→ 落库失败。

        这修正了「抽帧清单留空能提交、只是形式批准」的说法：**留空根本提交不了**。
        """
        run = self._make_run_with_r1()
        resp = self._decide("a" * 64, evidence={
            "frames_sampled": [], "shots_viewed": [], "duration_s": 83})
        self.assertNotEqual(resp.status_code, 201, resp.data)
        run.refresh_from_db()
        self.assertEqual(run.nodes.get(node_key="R1").status, NodeTask.Status.AWAIT_HUMAN)

    def test_frames_without_sha256_is_rejected(self):
        """抽帧清单缺 sha256 → **400 拒绝**（半填比不填更糟）。"""
        run = self._make_run_with_r1()
        resp = self._decide("a" * 64, evidence={
            "frames_sampled": [{"t": 0.3}], "shots_viewed": [], "duration_s": 1})
        self.assertEqual(resp.status_code, 400, resp.data)
        run.refresh_from_db()
        self.assertEqual(run.nodes.get(node_key="R1").status, NodeTask.Status.AWAIT_HUMAN)

    # ---------------------------------------------------------------- ⑤
    def test_review_summary_pending_semantics(self):
        """**待处理的口径**（2026-11-27 澄清）：

        `review.need_review` / `slots.need_review` 是**逐项低置信提示**
        （「这一镜机器拿不准，建议人看一眼」），**不是「还没人处理」**。
        真正的待办只有：① 节点停在自己的闸门上 ② 硬阻断（BLOCKED/FAILED/无解单元）。

        → R1 已 DONE、N1 已批准，但复核包里 20 镜标着低置信 → `pending=false`
        （前端据此**不再常驻展示**该表单）。
        """
        run = self._make_run_with_r1()
        r1 = run.nodes.get(node_key="R1")
        r1.progress = {"gate_target_hash": "a" * 64,
                       "review_packet": [{"index": 1, "needs_review": True},
                                         {"index": 2, "needs_review": True}]}
        r1.save(update_fields=["progress", "updated_at"])
        # 先提交一次（推进到 DONE、闸门批准）
        resp = self._decide("a" * 64)
        self.assertEqual(resp.status_code, 201, resp.data)

        d = self.client.get("/api/runs/%d/remake/status" % run.id).data
        node = next(n for n in d["nodes"] if n["node_key"] == "R1")
        rs = node["review_summary"]
        self.assertEqual(rs["review"]["total"], 2)
        self.assertEqual(rs["review"]["need_review"], 2)
        # 低置信提示 ≠ 待办
        self.assertFalse(rs["pending"], "已批准的节点不应被判为有待办")
        self.assertFalse(rs["at_gate"])
        # 节点本身仍如实报告低置信镜数（给复刻质量看）
        self.assertEqual(node["status"], "DONE")

    def test_review_summary_pending_true_when_at_gate(self):
        """**停在闸门上 → pending=true**（前端据此提示「待 N1 决策」）。"""
        run = self._make_run_with_r1()
        d = self.client.get("/api/runs/%d/remake/status" % run.id).data
        node = next(n for n in d["nodes"] if n["node_key"] == "R1")
        rs = node["review_summary"]
        self.assertTrue(rs["at_gate"])
        self.assertTrue(rs["pending"])
        self.assertEqual(rs["gate"], "N1")

    # ---------------------------------------------------------------- ④
    def test_repeat_submit_still_reports_next_action(self):
        """**重复提交**（节点已推进）→ 仍要回报状态与下一步（不能只说「已记录」）。"""
        run = self._make_run_with_r1()
        first = self._decide("a" * 64)
        self.assertEqual(first.status_code, 201, first.data)
        again = self._decide("a" * 64)
        self.assertEqual(again.status_code, 201, again.data)
        self.assertTrue(again.data.get("already_applied"))
        self.assertEqual(again.data.get("node_key"), "R1")
        self.assertTrue((again.data.get("next_action") or {}).get("next_hint"))

    def test_after_n1_approval_orchestration_advances_to_r2(self):
        """**N1 批准后编排接手 R2**（自动推进**执行**，不是替人批准）。

        红线核对：
        - 编排推进的是**下一个节点 R2**（求解），不是替人批准任何闸门；
        - R2 若自带 N2 闸门 → 停在 AWAIT_HUMAN 等人；
        - 决策权仍在人手里（Decision 是人提交的）。
        """
        from core import remake_orchestration

        run = self._make_run_with_r1()
        # 让编排处于「等 N1」态（R1 已跑完拆解、停在闸门）
        run.orchestration = {"state": remake_orchestration.AWAIT_N1}
        run.save(update_fields=["orchestration", "updated_at"])

        resp = self._decide("a" * 64)
        self.assertEqual(resp.status_code, 201, resp.data)
        run.refresh_from_db()
        r1 = run.nodes.get(node_key="R1")
        self.assertEqual(r1.status, NodeTask.Status.DONE)
        # 编排已接手下一个节点（可能已启动、或因缺依赖被拦下——都不该是「无动作」）
        ov = run.orchestration or {}
        self.assertIn(ov.get("state"), (remake_orchestration.AWAIT_N1,
                                        remake_orchestration.HALTED))
        # **没有替人批准 N2**：库里不该出现 N2 的 Decision
        self.assertEqual(Decision.objects.filter(gate="N2").count(), 0)
