"""方案 A（2026-11-26）· R0 → 拆解 → R1 自动编排验收测试。

覆盖 V1/V3/V6/V8 的关键事实：
- 建 Run 端点契约不变（9 节点全 PENDING，未启动编排）；
- 已有 breakdown → 跳过拆解直进 R1，但无 VLM 仍被阻断；
- 缺 breakdown → 入队拆解（不真跑子进程），回填后自动进 R1；
- 编排终点停在 AWAIT_N1，**没有任何 Decision 被自动写入**；
- 拆解失败 → HALTED + 后端原因码；
- status 暴露阶段名 + 已用时（前端只呈现）。
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from core import pipeline_definition, remake_orchestration
from core.models import Decision, ExecutionAttempt, NodeTask, Run

from .test_p3_decompose import make_breakdown


def _worker_command():
    """造一个 remake_worker 命令实例（不跑 handle，只用它的执行方法）。"""
    from core.management.commands.remake_worker import Command
    return Command()


def _fake_commit(attempt, state=None, error="", **kwargs):
    """无租约场景下的 commit 替身：直接落状态（只用于单测）。"""
    attempt.state = state
    attempt.error = error
    attempt.save(update_fields=["state", "error", "updated_at"])
    return True


class OrchestrationTestBase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "video.mp4").write_bytes(b"fake-mp4")
        # 管线定义从真实工作区复制进临时根（create 端点要按 WORKSPACE_ROOT 找定义）
        real_pipelines = Path(settings.WORKSPACE_ROOT) / "config" / "pipelines"
        if real_pipelines.is_dir():
            shutil.copytree(real_pipelines, self.root / "config" / "pipelines")
        self.src = "video.mp4"
        self.defn = pipeline_definition.load("remake.h3.local_to_api.v1")
        self.override = override_settings(WORKSPACE_ROOT=str(self.root))
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tmp.cleanup)

    def _create(self, params=None):
        resp = self.client.post("/api/runs/remake/create", {
            "pipeline_key": "remake.h3.local_to_api.v1",
            "params": params or {"source_path": self.src, "material_class": "own"},
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data

    def _breakdown(self, *, with_vlm=True, rel="breakdown.json"):
        p = self.root / rel
        p.write_text(json.dumps(make_breakdown(with_vlm=with_vlm), ensure_ascii=False),
                     encoding="utf-8")
        return rel

    def _stub_r1_tools(self):
        """R1 的布局探测是配方包调用；单测只关心守卫链与状态，故打桩。"""
        return patch.multiple(
            "core.remake_views",
            _check_services=lambda needs: {"ok": True, "blocked_by": []},
            tool_ops=lambda ops: ["single" for _ in ops],
        )

    def _node(self, run_id, key):
        d = self.client.get("/api/runs/%d/remake/status" % run_id).data
        return next(n for n in d["nodes"] if n["node_key"] == key)


class CreateContractTest(OrchestrationTestBase):
    def test_create_keeps_contract_and_does_not_start_orchestration(self):
        d = self._create()
        self.assertEqual(len(d["nodes"]), 9)
        self.assertTrue(all(n["status"] == "PENDING" for n in d["nodes"]))
        run = Run.objects.get(pk=d["run"]["id"])
        self.assertEqual(run.orchestration, {})


class SkipDecomposeTest(OrchestrationTestBase):
    def test_existing_breakdown_skips_decompose_and_stops_at_n1(self):
        bd = self._breakdown()
        d = self._create({"source_path": self.src, "breakdown_path": bd,
                          "material_class": "own"})
        run_id = d["run"]["id"]
        with self._stub_r1_tools(), patch("core.remake_decompose.start") as dec:
            resp = self.client.post(
                "/api/runs/%d/remake/orchestrate/start" % run_id, {}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        dec.assert_not_called()  # 已有 breakdown → 不跑拆解
        self.assertEqual(self._node(run_id, "R0")["status"], "DONE")
        r1 = self._node(run_id, "R1")
        self.assertEqual(r1["status"], "AWAIT_HUMAN")
        self.assertTrue(r1["gate_target_hash"])
        ov = resp.data
        self.assertEqual(ov["state"], "AWAIT_N1")
        self.assertEqual(Decision.objects.filter(gate="N1").count(), 0)  # 绝不自动批准

    def test_breakdown_without_vlm_halts_and_never_generates_target(self):
        bd = self._breakdown(with_vlm=False, rel="bad.json")
        d = self._create({"source_path": self.src, "breakdown_path": bd,
                          "material_class": "own"})
        run_id = d["run"]["id"]
        with self._stub_r1_tools():
            resp = self.client.post(
                "/api/runs/%d/remake/orchestrate/start" % run_id, {}, format="json")
        self.assertEqual(resp.data["state"], "HALTED")
        self.assertEqual(resp.data["reason_code"], "breakdown_without_vlm")
        r1 = self._node(run_id, "R1")
        self.assertEqual(r1["status"], "BLOCKED")
        self.assertFalse(r1["gate_target_hash"])
        self.assertEqual(Decision.objects.count(), 0)


class DecomposeChainTest(OrchestrationTestBase):
    def test_missing_breakdown_enqueues_decompose_then_advances_after_backfill(self):
        d = self._create()
        run_id = d["run"]["id"]
        with patch("core.remake_decompose.start", return_value={
                "started": True, "queued": True, "job_key": "jk-1"}) as dec:
            resp = self.client.post(
                "/api/runs/%d/remake/orchestrate/start" % run_id, {}, format="json")
        self.assertEqual(resp.data["state"], "DECOMPOSE_RUNNING")
        dec.assert_called_once()
        self.assertEqual(self._node(run_id, "R0")["status"], "DONE")
        self.assertEqual(self._node(run_id, "R1")["status"], "PENDING")

        # 模拟拆解完成并回填（真实回填由 remake_decompose.run_decompose 完成）
        run = Run.objects.get(pk=run_id)
        params = dict(run.params)
        params["breakdown_path"] = self._breakdown()
        run.params = params
        run.save(update_fields=["params"])
        with patch("core.remake_decompose.status",
                   return_value={"state": "SUCCEEDED"}), self._stub_r1_tools():
            ov = remake_orchestration.advance(run)
        self.assertEqual(ov["state"], "AWAIT_N1")
        self.assertEqual(self._node(run_id, "R1")["status"], "AWAIT_HUMAN")
        self.assertEqual(Decision.objects.count(), 0)

    def test_decompose_failure_halts_with_reason(self):
        d = self._create()
        run_id = d["run"]["id"]
        with patch("core.remake_decompose.start", return_value={
                "started": True, "queued": True, "job_key": "jk-2"}):
            self.client.post("/api/runs/%d/remake/orchestrate/start" % run_id,
                             {}, format="json")
        run = Run.objects.get(pk=run_id)
        with patch("core.remake_decompose.status", return_value={
                "state": "FAILED", "reason_code": "decompose_failed",
                "reason_text": "切镜失败"}):
            ov = remake_orchestration.advance(run)
        self.assertEqual(ov["state"], "HALTED")
        self.assertEqual(ov["reason_code"], "decompose_failed")
        self.assertEqual(self._node(run_id, "R1")["status"], "PENDING")

    def test_orchestrate_is_idempotent(self):
        d = self._create()
        run_id = d["run"]["id"]
        with patch("core.remake_decompose.start", return_value={
                "started": True, "queued": True, "job_key": "jk-3"}) as dec:
            self.client.post("/api/runs/%d/remake/orchestrate/start" % run_id,
                             {}, format="json")
            again = self.client.post(
                "/api/runs/%d/remake/orchestrate/start" % run_id, {}, format="json")
        self.assertEqual(again.data["state"], "DECOMPOSE_RUNNING")
        self.assertEqual(dec.call_count, 1)


class WorkerHealParityTest(OrchestrationTestBase):
    """worker 路径与自带线程路径必须写**同一份** heal 段。

    2026-11-27 实测：worker 路径此前只 commit 状态、不写 heal →
    `decompose/status` 的 `breakdown_path / shots / vlm_descriptions` 全为 None
    → 界面拿不到产物事实（自带线程路径一直有写）。**同一件事两种呈现**是缺陷。
    """

    def _attempt(self, run_id):
        run = Run.objects.get(pk=run_id)
        return ExecutionAttempt.objects.create(
            run=run, node_key="DECOMPOSE", plan_hash="x" * 64,
            state=ExecutionAttempt.State.QUEUED, attempt_no=1,
            heal={"use_vlm": True, "apply_review": True})

    def test_worker_writes_product_facts_into_heal(self):
        d = self._create()
        run_id = d["run"]["id"]
        att = self._attempt(run_id)
        bd = self._breakdown()
        result = {"breakdown_path": bd, "breakdown_sha256": "a" * 64,
                   "review_tasks_path": "", "shots": 3, "vlm_descriptions": 3,
                   "vlm_mode": "on", "verdict": "ok", "apply_review": "skipped",
                   "log": []}
        cmd = _worker_command()
        # commit 需要有效租约；本用例只验「产物事实是否写进 heal」，故打桩 commit
        with patch("core.remake_decompose.run_decompose", return_value=result), \
                patch("core.remake_runner.commit",
                      side_effect=lambda a, **kw: _fake_commit(a, **kw)):
            cmd._execute_decompose(att)
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.SUCCEEDED)
        heal = att.heal or {}
        self.assertEqual(heal.get("breakdown_path"), bd)
        self.assertEqual(heal.get("shots"), 3)
        self.assertEqual(heal.get("vlm_descriptions"), 3)
        self.assertEqual(heal.get("vlm_mode"), "on")
        # 界面能读到产物事实
        raw = self.client.get("/api/runs/%d/remake/decompose/status" % run_id).data
        self.assertEqual(raw["breakdown_path"], bd)
        self.assertEqual(raw["shots"], 3)
        self.assertEqual(raw["vlm_descriptions"], 3)

    def test_worker_writes_reason_code_on_failure(self):
        d = self._create()
        run_id = d["run"]["id"]
        att = self._attempt(run_id)
        cmd = _worker_command()
        with patch("core.remake_decompose.run_decompose",
                   side_effect=RuntimeError("boom")), \
                patch("core.remake_runner.commit",
                      side_effect=lambda a, **kw: _fake_commit(a, **kw)):
            cmd._execute_decompose(att)
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.FAILED)
        self.assertEqual((att.heal or {}).get("reason_code"), "decompose_failed")
        raw = self.client.get("/api/runs/%d/remake/decompose/status" % run_id).data
        self.assertEqual(raw["reason_code"], "decompose_failed")


class ProgressViewTest(OrchestrationTestBase):
    def test_decompose_status_exposes_stage_and_elapsed(self):
        d = self._create()
        run_id = d["run"]["id"]
        run = Run.objects.get(pk=run_id)
        ExecutionAttempt.objects.create(
            run=run, node_key="DECOMPOSE", plan_hash="x" * 64,
            state=ExecutionAttempt.State.RUNNING, attempt_no=1)
        raw = self.client.get("/api/runs/%d/remake/decompose/status" % run_id).data
        self.assertIn("切镜", raw["stage"])
        self.assertIsInstance(raw["elapsed_sec"], int)
        self.assertIn("orchestration", raw)
        st = self.client.get("/api/runs/%d/remake/status" % run_id).data
        self.assertIn("orchestration", st)
        self.assertFalse(st["orchestration"]["active"])

    def test_no_auto_decision_when_polling_status(self):
        bd = self._breakdown()
        d = self._create({"source_path": self.src, "breakdown_path": bd,
                          "material_class": "own"})
        run_id = d["run"]["id"]
        with self._stub_r1_tools():
            self.client.post("/api/runs/%d/remake/orchestrate/start" % run_id,
                             {}, format="json")
            for _ in range(3):
                self.client.get("/api/runs/%d/remake/status" % run_id)
        self.assertEqual(Decision.objects.count(), 0)
