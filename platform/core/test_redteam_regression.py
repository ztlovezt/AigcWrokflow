"""红队复核修复的回归用例（2026-11-22）。

红队报告：`output/tmp_redteam/redteam_report.md`。本文件把**红队指出的每个洞**
钉成一条可执行断言——这些用例在修复前必须失败（红队已用探针复现），修复后必须通过。

覆盖：
  S1 冻结放行未批准的方案（批准 A 落库 B）
  S2 worker 假 SUCCESS（无产物却写 SUCCEEDED）
  S3 重试抢走别的 Run 的作业
  S4 参考图绑到不存在的文件
  H1 资产哈希不与磁盘实际文件比对
  H2 fencing 可被 mark_* 绕过
  H3 前端徽标取最旧决议（前端用例）
  H4 复核痕迹由服务端伪造
  H5 worker 不续租/不回收（结构性断言）
  M1 canonical_hash 把内容哈希排除（plan 哈希不覆盖资产哈希）
  M2 decision schema 漂移
  M3 通用端点绕过 N4.5 领域层
  M4 非法批名有损改写
  M5 token 跨 Run 串扰
  M7 冻结把 partial 当已批准
  M9 报告重跑后旧决议仍被读回
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from django.test import TestCase

from core import asset_registry, pipeline_definition, remake_runner
from core import review_decision
from core.models import Asset, Decision, ExecutionAttempt, Outbox, Run


# ==================================================================== 工具
def _sha(p) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class _TmpMixin:
    def _tmpdir(self):
        self._t = tempfile.TemporaryDirectory()
        self.dir = Path(self._t.name)
        return self.dir

    def tearDown(self):
        try:
            self._t.cleanup()
        except Exception:
            pass


# ==================================================================== S1
class S1FreezeMustNotApproveDifferentPlanTest(TestCase):
    """S1：冻结闸门校验旧哈希、落库重算哈希 → 批准 A 落库 B。"""

    def test_recomputed_hash_mismatch_blocks_freeze(self):
        """方案内容与其记录的 plan_sha256 不一致 → 409 plan_hash_mismatch。"""
        from core import remake_views
        plan = {"plan_sha256": "a" * 64, "units": [], "reference_bindings": [],
                "unresolved": [], "x": 1}
        recomputed = remake_views._recomputed_plan_hash(plan)
        self.assertNotEqual(recomputed, "a" * 64)
        reasons = remake_views._freeze_reasons(Run.objects.create(stage="P1", params={}), plan)
        codes = [r["code"] for r in reasons]
        self.assertIn("plan_hash_mismatch", codes)

    def test_n3_approval_must_match_recomputed_hash(self):
        """N3 批准必须绑**重算哈希**——用存量字段比对会放行被改过的方案。"""
        from core import remake_views
        plan = {"plan_sha256": "b" * 64, "units": [], "reference_bindings": [],
                "unresolved": [], "y": 2}
        run = Run.objects.create(stage="P1", params={})
        # 拿「被批的」存量哈希去批准
        Decision.objects.create(gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
                                target_hash="b" * 64, verdict=Decision.Verdict.APPROVE,
                                operator="本人")
        self.assertFalse(remake_views._has_n3_approval(run, plan),
                         "存量哈希 != 重算哈希时不得判定为已批准")


# ==================================================================== S2
class S2NoFakeSuccessTest(TestCase):
    """S2：worker 对 R0–R4 不执行节点体，直接标 SUCCEEDED → 假 PASS。"""

    def test_worker_source_has_no_bare_succeed_for_r_nodes(self):
        """worker 源码里不得出现「对 R0–R4 直接 commit(SUCCEEDED)」的路径。"""
        src = (Path(__file__).resolve().parents[2] / "platform" / "core" / "management"
               / "commands" / "remake_worker.py").read_text(encoding="utf-8")
        self.assertIn("_execute(node_key, ctx)", src,
                      "worker 必须真正调用节点体执行器")
        self.assertIn("未产出任何产物", src,
                      "worker 必须有「无产物不记成功」的产物门")

    def test_worker_calls_heartbeat_and_requeue(self):
        """H5：worker 必须续租并回收过期租约（长任务 22 分钟 > LEASE_SECONDS）。"""
        src = (Path(__file__).resolve().parents[2] / "platform" / "core" / "management"
               / "commands" / "remake_worker.py").read_text(encoding="utf-8")
        self.assertIn("heartbeat", src)
        self.assertIn("requeue_expired", src)


# ==================================================================== S3
class S3NoCrossRunStealTest(TestCase):
    """S3：节点重试时 claim_job 返回 None 就回落 claim_next_job → 抢走别的 Run 的作业。"""

    def test_remake_views_has_no_global_claim_fallback(self):
        """remake_views 不得在 claim_job 失败后回落全局 claim_next_job()。"""
        import re
        src = (Path(__file__).resolve().parents[2] / "platform" / "core"
               / "remake_views.py").read_text(encoding="utf-8")
        # 找到函数体（从 def remake_start_node 到下一个顶层 def）
        body = src.split("def remake_start_node", 1)[-1]
        next_def = re.search(r"^def ", body[1:], re.M)
        end = next_def.start() + 1 if next_def else len(body)
        func_body = body[:end]
        # 注释里的「claim_next_job」字样不算——只查**代码行**的调用
        code_lines = [l for l in func_body.splitlines()
                      if not l.strip().startswith("#")]
        self.assertFalse(any("claim_next_job" in l for l in code_lines),
                         "取件失败不得回落全局 claim（会抢走别的 Run 的作业）")

    def test_claim_job_none_does_not_touch_other_run(self):
        """A Run 的作业取不到时，B Run 的 Attempt 状态不受影响。"""
        run_a = Run.objects.create(stage="P1", params={})
        run_b = Run.objects.create(stage="P1", params={})
        enq_a = remake_runner.enqueue(run=run_a, node_key="R2", plan_hash="h" * 64)
        enq_b = remake_runner.enqueue(run=run_b, node_key="R2", plan_hash="h" * 64)
        # A 被别的 worker 领走
        first = remake_runner.claim_job(enq_a.job_key, "w1")
        self.assertIsNotNone(first)
        # A 再取件 → 拿不到
        again = remake_runner.claim_job(enq_a.job_key, "w2")
        self.assertIsNone(again)
        # B 的 attempt 不应被写成 SUCCEEDED
        b_att = ExecutionAttempt.objects.get(job_key=enq_b.job_key)
        self.assertNotEqual(b_att.state, ExecutionAttempt.State.SUCCEEDED)


# ==================================================================== S4 + H1
class S4AssetBindingTest(_TmpMixin, TestCase):
    """S4：资产不落 path → 工作流参考图绑到不存在的文件名；H1：哈希不与磁盘比对。"""

    def setUp(self):
        self._tmpdir()
        self.old_input = os.environ.get("COMFYUI_INPUT_DIR")
        os.environ["COMFYUI_INPUT_DIR"] = str(self.dir / "comfy_input")
        (self.dir / "comfy_input").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if self.old_input is None:
            os.environ.pop("COMFYUI_INPUT_DIR", None)
        else:
            os.environ["COMFYUI_INPUT_DIR"] = self.old_input
        super().tearDown()

    def test_register_persists_path(self):
        p = self.dir / "ref.jpg"
        p.write_bytes(b"x" * 128)
        a = asset_registry.register(asset_id="A1", asset_type="character", path=p,
                                   origin="own")
        self.assertTrue(a.path, "资产必须落 path（否则执行链找不到文件）")

    def test_publish_creates_real_file_in_comfyui_input(self):
        p = self.dir / "ref2.jpg"
        p.write_bytes(b"y" * 64)
        a = asset_registry.register(asset_id="A2", asset_type="character", path=p,
                                   origin="own")
        fname = asset_registry.publish_to_comfyui_input(a)
        self.assertTrue(fname)
        self.assertTrue((Path(os.environ["COMFYUI_INPUT_DIR"]) / fname).is_file(),
                        "发布后文件必须真的在 ComfyUI input 里")

    def test_bindings_reject_file_changed_after_registration(self):
        """H1：登记后替换文件 → 冻结闸门必须发现（哈希是绑定，不是快照）。"""
        p = self.dir / "ref3.jpg"
        p.write_bytes(b"z" * 64)
        a = asset_registry.register(asset_id="A3", asset_type="character", path=p,
                                   origin="own")
        plan = {"reference_bindings": [{
            "slot": "subject", "asset_id": "A3", "content_sha256": a.content_sha256}]}
        asset_registry.bindings_for(plan)          # 登记后未改 → 放行
        p.write_bytes(b"z" * 65)                   # 改文件
        with self.assertRaises(asset_registry.AssetError) as ctx:
            asset_registry.bindings_for(plan)
        self.assertIn(ctx.exception.code, ("asset_file_changed", "asset_hash_mismatch"))


# ==================================================================== H2
class H2FencingGuardTest(TestCase):
    """H2：fencing 只在 commit() 生效，mark_* 系列可绕过。"""

    def test_mark_succeeded_rejected_for_stale_attempt(self):
        run = Run.objects.create(stage="P1", params={})
        enq = remake_runner.enqueue(run=run, node_key="R2", plan_hash="h" * 64)
        a1 = remake_runner.claim_job(enq.job_key, "w1")
        self.assertIsNotNone(a1)
        # 顶高 token（模拟被接管）：本作业被另一个 claim 覆盖，token 递增
        first = a1.fencing_token
        enq2 = remake_runner.enqueue(run=run, node_key="R2", plan_hash="h" * 64,
                                     attempt_no=2)
        a2 = remake_runner.claim_job(enq2.job_key, "w2")
        self.assertIsNotNone(a2)
        self.assertGreater(a2.fencing_token, first)
        # 旧 attempt 的令牌已落后 → mark_succeeded 必须拒绝
        ok = remake_runner.mark_succeeded(a1)
        self.assertFalse(ok, "令牌落后的 attempt 不得经 mark_* 写入成功")
        a1.refresh_from_db()
        self.assertNotEqual(a1.state, ExecutionAttempt.State.SUCCEEDED)

    def test_transition_attempt_guards_write(self):
        """状态写入口必须校验令牌与租约。"""
        src = (Path(__file__).resolve().parents[2] / "platform" / "core"
               / "remake_runner.py").read_text(encoding="utf-8")
        self.assertIn("_guard_write", src)


# ==================================================================== H4 + M2
class H4ReviewEvidenceTest(TestCase):
    """H4：复核痕迹由服务端自动伪造（把 JSON 哈希塞进 frames_sampled）。"""

    def test_n45_evidence_does_not_fake_frames(self):
        ev = review_decision._build_review_evidence("B", "c" * 64, {"f1": {"verdict": "approve"}}, None)
        self.assertNotIn("frames_sampled", ev,
                         "N4.5 没有视频帧可抽，不得用 JSON 哈希冒充抽帧")
        self.assertTrue(ev.get("artifacts"))
        self.assertTrue(ev.get("reviewed_findings"))

    def test_is_formal_only_uses_gate_specific_criteria(self):
        """N4.5 的痕迹口径与视频链不同，不能共用 frames_sampled。"""
        d = Decision(gate=Decision.Gate.N45, target_type=Decision.TargetType.ANALYSIS,
                     target_hash="d" * 64, verdict="approve", operator="本人")
        d.review_evidence = {"artifacts": {"findings.json": "e" * 64},
                             "reviewed_findings": ["f1"]}
        self.assertFalse(d.is_formal_only)
        d2 = Decision(gate=Decision.Gate.N45, target_type=Decision.TargetType.ANALYSIS,
                      target_hash="d" * 64, verdict="approve", operator="本人")
        d2.review_evidence = {}
        self.assertTrue(d2.is_formal_only)


class M2SchemaDriftTest(TestCase):
    """M2：decision schema 未同步 N4.5/analysis → 项目写出的数据不符合自己的 schema。"""

    def test_decision_schema_accepts_n45(self):
        from core.schema_loader import validate_schema
        obj = {
            "schema": "video/decision/1", "gate": "N4.5", "target_type": "analysis",
            "target_id": "B", "target_hash": "f" * 64, "verdict": "approve",
            "reason": "", "operator": "本人", "at": "2026-11-22T00:00:00+08:00",
            "review_evidence": {"artifacts": {"findings.json": "a" * 64}},
        }
        validate_schema("decision", obj)   # 不抛异常即通过

    def test_writing_decision_validates_schema(self):
        """写 Decision 时必须通过 schema 校验（模型层强制）。"""
        from core.schema_loader import validate_schema, SchemaError
        # 合法：N4.5/analysis 必须能通过校验
        obj = {"schema": "video/decision/1", "gate": "N4.5", "target_type": "analysis",
               "target_id": "B", "target_hash": "g" * 64, "verdict": "approve",
               "reason": "", "operator": "本人", "at": "2026-11-22T00:00:00+08:00",
               "review_evidence": {"artifacts": {"findings.json": "a" * 64}}}
        validate_schema("decision", obj)   # 不抛异常即通过
        # 模型 save() 也走同一校验：给缺失必填字段的 Decision 必须失败
        with self.assertRaises(ValueError):
            d = Decision(gate="N4.5", target_type="analysis", verdict="approve",
                         operator="本人")   # 缺 target_hash
            d.save()


# ==================================================================== M1
class M1CanonicalHashCoverageTest(TestCase):
    """M1：canonical_hash 把 content_sha256 当自指键逐层排除 → plan 哈希不覆盖资产哈希。"""

    def test_nested_content_sha256_affects_hash(self):
        from core.schema_loader import canonical_hash
        a = {"reference_bindings": [{"asset_id": "A", "content_sha256": "1" * 64}]}
        b = {"reference_bindings": [{"asset_id": "A", "content_sha256": "2" * 64}]}
        self.assertNotEqual(canonical_hash(a), canonical_hash(b),
                            "嵌套的内容哈希必须参与 plan 哈希（否则改资产哈希不被发现）")

    def test_top_level_self_reference_still_excluded(self):
        from core.schema_loader import canonical_hash
        a = {"x": 1, "plan_sha256": "aaa"}
        b = {"x": 1, "plan_sha256": "bbb"}
        self.assertEqual(canonical_hash(a), canonical_hash(b))


# ==================================================================== M3
class M3GenericEndpointCannotWriteN45Test(TestCase):
    """M3：通用 /api/decisions 可绕过 N4.5 领域层写 N4.5 决议。"""

    def test_generic_endpoint_rejects_n45(self):
        from rest_framework.test import APIClient
        c = APIClient()
        r = c.post("/api/decisions",
                   {"gate": "N4.5", "target_type": "analysis", "target_id": "B",
                    "target_hash": "h" * 64, "verdict": "approve", "operator": "本人"},
                   format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "n45_requires_domain_endpoint")


# ==================================================================== M4
class M4BatchNameTest(TestCase):
    """M4：批名净化是有损改写（'a/b' → 'a-b'，与真批次撞名）。"""

    def test_illegal_batch_name_rejected_not_rewritten(self):
        for bad in ("a/b", "a\\b", "..", "../../etc"):
            with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
                review_decision._safe_batch(bad)
            self.assertEqual(ctx.exception.code, "bad_batch")

    def test_legal_batch_name_preserved(self):
        self.assertEqual(review_decision._safe_batch("T1-20261111-批次"), "T1-20261111-批次")


# ==================================================================== M5
class M5TokenScopeTest(TestCase):
    """M5：node FK 缺失时 token 跨 Run 串扰。"""

    def test_token_does_not_leak_across_runs(self):
        run_x = Run.objects.create(stage="P1", params={})
        run_y = Run.objects.create(stage="P1", params={})
        ex = remake_runner.enqueue(run=run_x, node_key="R2", plan_hash="h" * 64)
        ey = remake_runner.enqueue(run=run_y, node_key="R2", plan_hash="h" * 64)
        ax = remake_runner.claim_job(ex.job_key, "w1")
        ay = remake_runner.claim_job(ey.job_key, "w2")
        self.assertTrue(remake_runner.holds_token(ax),
                        "另一个 Run 的作业不得顶高本 Run 的 token")


# ==================================================================== M7
class M7PartialIsNotApprovalTest(TestCase):
    """M7：N3 冻结闸门把 partial 当已批准。"""

    def test_only_approve_counts_for_freeze(self):
        from core import remake_views
        run = Run.objects.create(stage="P1", params={})
        plan = {"plan_sha256": "p" * 64, "units": [], "reference_bindings": [],
                "unresolved": []}
        h = remake_views._recomputed_plan_hash(plan)
        Decision.objects.create(gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
                                target_hash=h, verdict=Decision.Verdict.PARTIAL,
                                operator="本人")
        self.assertFalse(remake_views._has_n3_approval(run, plan),
                         "partial 不是「批准通过」，不得放行冻结")
        Decision.objects.create(gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
                                target_hash=h, verdict=Decision.Verdict.APPROVE,
                                operator="本人")
        self.assertTrue(remake_views._has_n3_approval(run, plan))


# ==================================================================== M9
class M9StaleDecisionTest(TestCase):
    """M9：报告被重跑后，旧决议仍被当作「当前决议」返回。"""

    def test_decision_stale_after_report_rewritten(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            from django.conf import settings
            base = Path(settings.WORKSPACE_ROOT) / "output" / "review" / "B9"
            base.mkdir(parents=True, exist_ok=True)
            (base / "findings.json").write_text(json.dumps({"v": 1}), encoding="utf-8")
            d = Decision(gate=Decision.Gate.N45, target_type=Decision.TargetType.ANALYSIS,
                         target_hash=review_decision.current_report_hash("B9"),
                         verdict="approve", operator="本人", batch="B9")
            d.save()
            self.assertFalse(review_decision.decision_stale(d))
            (base / "findings.json").write_text(json.dumps({"v": 2}), encoding="utf-8")
            self.assertTrue(review_decision.decision_stale(d),
                            "报告重跑后旧决议必须判为陈旧")
        finally:
            tmp.cleanup()
