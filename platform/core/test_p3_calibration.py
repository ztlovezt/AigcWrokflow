"""P3 · 知识校准流水线（B 站教程 → 技术声明 → 能力档案版本化）。

**验收口径**：
1. 教程更新能产出**可审 diff**：≥3 条技术声明候选，各带 ASR 段索引 + 时间码 +
   来源 BV 号；≥1 条能自动核的给出**仓库可复算核验（文件:行号）** + 字段级 diff；
2. **未批准不得应用**：无批准记录 → apply 被拒（给原因码）；
3. **旧 Run 不被静默改变**：跑一遍后生产档案**哈希不变**，且生成了新版本文件；
4. **能力档案版本引用**：产出物里能查到「本次用了哪版档案 + 哈希」；
5. **fail-closed**：证据缺失 / 与仓库矛盾 / 目标越界 → 一律拒绝应用。

**测试不污染生产目录**：流水线输出目录被 `override_settings(CALIBRATION_DIR)`
指向临时目录；生产能力档案全程**只读**（测试会断言哈希不变）。
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from core.calibration import capability_candidate, capability_review
from core.calibration import knowledge_source, tech_claims
from core.calibration.base import CalibrationError, sha256_file, workspace_root

PROFILE_REL = "rea-video/rea_video/capabilities/models/video.yaml"
PROFILE_PATH = workspace_root() / PROFILE_REL
TUTORIAL_BVID = "BV1gjsA6xECY"


class CalibrationBase(SimpleTestCase):
    """公共脚手架：流水线输出落到临时目录。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p3_calib_"))
        self._override = override_settings(CALIBRATION_DIR=str(self.tmp))
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.profile_before = sha256_file(PROFILE_PATH)

    def assertProfileUntouched(self):
        self.assertEqual(sha256_file(PROFILE_PATH), self.profile_before,
                         "生产能力档案被改写了——流水线只允许新建版本文件")

    def pipeline(self):
        return capability_review.propose()


# --------------------------------------------------------------------- 1 声明
class TechClaimTest(CalibrationBase):
    """技术声明抽取：证据齐、核验状态分层。"""

    def test_transcript_yields_at_least_three_claims(self):
        src = knowledge_source.KnowledgeSource.load()
        claims = tech_claims.extract_claims(src)
        self.assertGreaterEqual(len(claims), 3)

    def test_every_claim_carries_asr_index_and_timecode(self):
        src = knowledge_source.KnowledgeSource.load()
        claims = tech_claims.extract_claims(src)
        asr_claims = [c for c in claims if c.source_type == "asr"]
        self.assertGreaterEqual(len(asr_claims), 3)
        for c in asr_claims:
            self.assertTrue(c.segment_indexes, c.claim_id)
            ev = c.evidence
            self.assertTrue(ev["asr"], c.claim_id)
            for seg in ev["asr"]:
                self.assertIn("index", seg)
                self.assertIn("timecode", seg)
                self.assertRegex(seg["timecode"], r"^\d\d:\d\d\.\d")
            self.assertEqual(ev["source_bvid"], TUTORIAL_BVID)

    def test_ocr_evidence_is_linked_when_available(self):
        src = knowledge_source.KnowledgeSource.load()
        self.assertEqual(src.ocr_status, "present")
        self.assertTrue(src.ocr_items)
        claims = tech_claims.extract_claims(src)
        with_ocr = [c for c in claims if (c.evidence.get("ocr") or [])]
        self.assertTrue(with_ocr, "ASR 段附近应当能关联到 OCR 文字")

    def test_missing_ocr_is_flagged_not_faked(self):
        """没有 OCR 产物 → 明确标 `ocr_missing`，**不伪造**。"""
        src = knowledge_source.KnowledgeSource.load(ocr_dirs=[])
        self.assertEqual(src.ocr_status, "ocr_missing")
        self.assertEqual(src.ocr_items, [])
        claims = tech_claims.extract_claims(src)
        for c in claims:
            self.assertEqual(c.evidence["ocr_status"], "ocr_missing")
            self.assertEqual(c.evidence["ocr"], [])

    def test_at_least_one_claim_is_repo_verifiable_with_line_number(self):
        """≥1 条能自动核的，且核查给出**文件:行号**。"""
        src = knowledge_source.KnowledgeSource.load()
        claims = tech_claims.extract_claims(src)
        confirmed = [c for c in claims if c.verification == tech_claims.REPO_CONFIRMED]
        self.assertTrue(confirmed, "至少应有一条声明能被仓库事实佐证")
        for c in confirmed:
            locators = [k.locator for k in c.repo_checks
                        if k.result == "corroborates" and k.locator]
            self.assertTrue(locators, c.claim_id)
            for loc in locators:
                self.assertRegex(loc, r"^[^:]+:\d+$")

    def test_verification_states_are_from_the_fixed_set(self):
        src = knowledge_source.KnowledgeSource.load()
        claims = tech_claims.extract_claims(src)
        for c in claims:
            self.assertIn(c.verification, tech_claims.VERIFICATION_STATES)

    def test_contradicted_claims_are_marked_contradicted(self):
        """与仓库事实冲突的声明必须记 `contradicted`（不得被洗白）。"""
        src = knowledge_source.KnowledgeSource.load()
        claims = {c.claim_id: c for c in tech_claims.extract_claims(src)}
        self.assertEqual(claims["CLAIM-03"].verification, tech_claims.CONTRADICTED)
        self.assertEqual(claims["CLAIM-04"].verification, tech_claims.CONTRADICTED)
        self.assertEqual(claims["CLAIM-06"].verification, tech_claims.CONTRADICTED)

    def test_asr_misrecognition_is_corrected_with_basis(self):
        """ASR 错词 → 仓库事实纠正，且**留痕**（原词 → 纠正词 → 依据）。"""
        text, used = tech_claims.apply_corrections("我下载的是康福UI的便携包")
        self.assertIn("ComfyUI", text)
        self.assertNotIn("康福UI", text)
        self.assertTrue(used)
        for c in used:
            self.assertIn("raw", c)
            self.assertIn("corrected", c)
            self.assertIn("basis_ref", c)
            self.assertIn(c["basis_kind"], ("repo_fact", "ocr_evidence"))

    def test_unresolved_terms_are_not_silently_corrected(self):
        """仓库里没有依据的疑似错词：只标注，**不纠正**。"""
        text, used = tech_claims.apply_corrections("我建议用训雷下载")
        self.assertIn("训雷", text)
        self.assertEqual(used, [])
        self.assertTrue(tech_claims.UNRESOLVED_TERMS)

    def test_whole_transcript_corrections_are_scanned(self):
        """全量扫描：错词出现在哪一段、怎么纠正、依据是什么，一处不漏。"""
        src = knowledge_source.KnowledgeSource.load()
        hits = tech_claims.scan_transcript_corrections(src)
        self.assertTrue(hits)
        for h in hits:
            self.assertIn(h["raw"], h["quote"])
            self.assertTrue(h["basis_ref"])
            self.assertIn(h["basis_kind"], ("repo_fact", "ocr_evidence"))
            self.assertRegex(h["timecode"], r"^\d\d:\d\d\.\d")
        raws = {h["raw"] for h in hits}
        # 教程里真实出现过的错词
        self.assertIn("康福UI", raws)      # ComfyUI
        self.assertIn("工作榴", raws)      # 工作流
        self.assertIn("TEE", raws)         # text_encoders
        self.assertIn("outpartman", raws)  # output


# --------------------------------------------------------------------- 2 提案/diff
class CandidateDiffTest(CalibrationBase):
    """候选变更与字段级 diff。"""

    def test_candidates_are_field_level_with_old_and_new(self):
        rec = self.pipeline()
        by_id = {c["change_id"]: c for c in rec["candidates"]}
        self.assertIn("CHG-01", by_id)
        c = by_id["CHG-01"]
        self.assertEqual(c["field_path"], "limits.duration_s.default")
        self.assertEqual(c["display_path"],
                         "models[id=minimax-h3].limits.duration_s.default")
        self.assertIsNone(c["old_value"])          # 生产档案里这个字段还不存在
        self.assertEqual(c["new_value"], 5)
        self.assertEqual(c["op"], "add")
        self.assertTrue(c["basis_claims"])

    def test_blocked_candidates_carry_reason(self):
        rec = self.pipeline()
        by_id = {c["change_id"]: c for c in rec["candidates"]}
        # 证据不足（教程说了、仓库没依据）
        self.assertEqual(by_id["CHG-02"]["gate"], capability_candidate.GATE_UNVERIFIED)
        # 与仓库事实矛盾
        self.assertEqual(by_id["CHG-06"]["gate"], capability_candidate.GATE_CONTRADICTED)
        # 目标是生产约束（只读）→ 不许改；同时它也与仓库矛盾，两个理由都记
        self.assertEqual(by_id["CHG-04"]["gate"], capability_candidate.GATE_READ_ONLY)
        self.assertIn(capability_candidate.GATE_CONTRADICTED,
                      by_id["CHG-04"]["blocked_reasons"])

    def test_diff_is_reviewable_and_carries_evidence(self):
        rec = self.pipeline()
        body = capability_review.diff(rec["pipeline_id"])
        self.assertGreaterEqual(body["counts"]["total"], 3)
        self.assertTrue(body["diff_hash"])
        for row in body["changes"]:
            self.assertIn("field_path", row)
            self.assertIn("old_value", row)
            self.assertIn("new_value", row)
            self.assertIn("op", row)
            self.assertTrue(row["basis"], row["change_id"])
        # Markdown 也落盘（人要看的东西）
        md = self.tmp / "diffs" / ("%s.md" % body["diff_id"])
        self.assertTrue(md.is_file())
        text = md.read_text(encoding="utf-8")
        self.assertIn("旧值", text)
        self.assertIn("新值", text)

    def test_repo_verifiable_claim_yields_file_line_in_diff(self):
        """验收 1 的硬要求：可复算核验（文件:行号）出现在 diff 里。"""
        rec = self.pipeline()
        body = capability_review.diff(rec["pipeline_id"])
        row = next(r for r in body["changes"] if r["change_id"] == "CHG-01")
        locators = []
        for b in row["basis"]:
            locators += b.get("repo_locators") or []
        self.assertTrue(locators)
        for loc in locators:
            path, _, line = loc.rpartition(":")
            self.assertTrue((workspace_root() / path).is_file(), loc)
            self.assertGreater(int(line), 0)

    def test_propose_does_not_touch_production_profile(self):
        self.pipeline()
        self.assertProfileUntouched()


# --------------------------------------------------------------------- 3 批准闸门
class ApprovalGateTest(CalibrationBase):
    """人工批准是硬闸门。"""

    def setUp(self):
        super().setUp()
        self.rec = self.pipeline()
        self.body = capability_review.diff(self.rec["pipeline_id"])

    def test_apply_without_approval_is_rejected(self):
        """验收 2：没有批准记录 → 一律拒绝（给原因码）。"""
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.apply("apr-does-not-exist")
        self.assertEqual(ctx.exception.code, "approval_missing")

    def test_apply_requires_operator_and_reason(self):
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.approve(self.body["diff_id"], operator="", reason="x")
        self.assertEqual(ctx.exception.code, "approval_operator_missing")
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.approve(self.body["diff_id"], operator="张三", reason="  ")
        self.assertEqual(ctx.exception.code, "approval_reason_missing")

    def test_approve_requires_existing_diff(self):
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.approve("diff-nope", operator="张三", reason="理由")
        self.assertEqual(ctx.exception.code, "diff_missing")

    def test_approve_rejects_unknown_change_ids(self):
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.approve(self.body["diff_id"], operator="张三",
                                     reason="理由", approved_change_ids=["CHG-999"])
        self.assertEqual(ctx.exception.code, "approval_unknown_change")

    def test_apply_rejects_blocked_change(self):
        """证据不足 / 与仓库矛盾的变更 → 拒绝应用。"""
        blocked = [c["change_id"] for c in self.rec["candidates"]
                   if c["gate"] != capability_candidate.GATE_OPEN]
        self.assertTrue(blocked)
        ap = capability_review.approve(self.body["diff_id"], operator="张三",
                                        reason="试着批一条被挡的",
                                        approved_change_ids=blocked[:1])
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.apply(ap["approval_id"])
        self.assertEqual(ctx.exception.code, "change_blocked")
        self.assertProfileUntouched()

    def test_apply_rejects_tampered_diff(self):
        """diff 被改动 → 批准失效。"""
        ap = capability_review.approve(self.body["diff_id"], operator="张三", reason="过")
        dpath = self.tmp / "diffs" / ("%s.json" % self.body["diff_id"])
        body = capability_review._read_json(dpath)
        body["changes"][0]["new_value"] = 999
        capability_review._write_json(dpath, body)
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.apply(ap["approval_id"])
        self.assertEqual(ctx.exception.code, "diff_hash_mismatch")

    def test_reject_verdict_cannot_be_applied(self):
        ap = capability_review.approve(self.body["diff_id"], operator="张三",
                                        reason="驳回", verdict="reject")
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.apply(ap["approval_id"])
        self.assertEqual(ctx.exception.code, "approval_not_approve")


# --------------------------------------------------------------------- 4 应用/版本
class VersionedApplyTest(CalibrationBase):
    """应用 → 新版本文件；生产档案原地不动。"""

    def setUp(self):
        super().setUp()
        self.rec = self.pipeline()
        self.body = capability_review.diff(self.rec["pipeline_id"])
        self.open_ids = [c["change_id"] for c in self.rec["candidates"]
                         if c["gate"] == capability_candidate.GATE_OPEN]
        self.ap = capability_review.approve(self.body["diff_id"], operator="P3 校准执行",
                                            reason="仓库可复算 + 字段级核对通过",
                                            approved_change_ids=self.open_ids)

    def test_apply_creates_new_version_and_leaves_production_untouched(self):
        """验收 3：生产档案哈希前后一致 + 新版本文件已生成。"""
        ref = capability_review.apply(self.ap["approval_id"])
        self.assertProfileUntouched()
        vpath = workspace_root() / ref["path"]
        self.assertTrue(vpath.is_file())
        self.assertIn("versions", ref["path"])
        self.assertNotIn("rea-video", ref["path"])

    def test_new_version_contains_applied_changes(self):
        ref = capability_review.apply(self.ap["approval_id"])
        import yaml
        data = yaml.safe_load((workspace_root() / ref["path"]).read_text(encoding="utf-8"))
        model = next(m for m in data["models"] if m["id"] == "minimax-h3")
        self.assertEqual(model["limits"]["duration_s"]["default"], 5)
        self.assertEqual(model["local"]["quantization"], "int8_convrot")
        self.assertEqual(model["local"]["turbo_steps"], 4)
        # 其余条目不丢
        self.assertEqual(len(data["models"]), 38)

    def test_version_ref_records_version_and_hash(self):
        """验收 4：产出物能查到「用了哪版档案 + 哈希」。"""
        ref = capability_review.apply(self.ap["approval_id"])
        vr = capability_review.version_ref("video")
        self.assertTrue(vr["found"])
        self.assertEqual(vr["version"], ref["version"])
        self.assertEqual(vr["sha256"], ref["sha256"])
        self.assertEqual(len(vr["sha256"]), 64)
        self.assertEqual(vr["source_sha256"], self.profile_before)

    def test_artifact_meta_carries_version_ref(self):
        capability_review.apply(self.ap["approval_id"])
        meta = capability_review.attach_version_ref({"kind": "sample"}, "video")
        ref = meta["capability_versions"]["video"]
        self.assertTrue(ref["found"])
        self.assertIn("version", ref)
        self.assertIn("sha256", ref)

    def test_old_run_is_not_silently_changed(self):
        """旧 Run 记的版本引用，在新版本产生后**不变**。"""
        ref1 = capability_review.apply(self.ap["approval_id"])
        run = capability_review.record_run_capability_version("run-legacy-001")
        recorded = run["capability_versions"]["video"]["sha256"]
        self.assertEqual(recorded, ref1["sha256"])

        # 再批一次（只批一条），产生**新版本**
        open_ids = [c["change_id"] for c in self.rec["candidates"]
                    if c["gate"] == capability_candidate.GATE_OPEN][:1]
        ap2 = capability_review.approve(self.body["diff_id"], operator="P3 校准执行",
                                        reason="第二次小改", approved_change_ids=open_ids)
        ref2 = capability_review.apply(ap2["approval_id"])
        self.assertEqual(ref2["version"], ref1["version"] + 1)
        self.assertNotEqual(ref2["sha256"], ref1["sha256"])

        again = capability_review.get_run_capability_version("run-legacy-001")
        self.assertTrue(again["found"])
        self.assertEqual(again["ref"]["version"], ref1["version"])
        self.assertEqual(again["ref"]["sha256"], recorded)
        self.assertProfileUntouched()

    def test_apply_refuses_targets_outside_version_dir(self):
        """目标是生产约束（只读）→ 拒绝。"""
        ro = [c["change_id"] for c in self.rec["candidates"]
              if c["gate"] == capability_candidate.GATE_READ_ONLY]
        if not ro:
            self.skipTest("本次没有只读目标的候选")
        ap = capability_review.approve(self.body["diff_id"], operator="P3",
                                        reason="试试改生产约束", approved_change_ids=ro[:1])
        with self.assertRaises(CalibrationError) as ctx:
            capability_review.apply(ap["approval_id"])
        self.assertIn(ctx.exception.code, ("change_blocked", "production_profile_read_only"))
        self.assertProfileUntouched()


# --------------------------------------------------------------------- 5 Decision
class DecisionCompatibilityTest(CalibrationBase):
    """批准记录要能被 Decision 表容纳（gate=CAL）。"""

    def test_compatibility_report_states_what_is_missing(self):
        rep = capability_review.decision_compatibility()
        self.assertEqual(rep["gate"], "CAL")
        self.assertIn("gate_supported", rep)
        self.assertIn("decision_ready", rep)
        self.assertIn("models.py", rep["model_ref"])
        if not rep["decision_ready"]:
            self.assertTrue(rep["notes"], "缺枚举时必须写明要 Lead 做什么")

    def test_decision_payload_is_shape_compatible(self):
        rec = self.pipeline()
        body = capability_review.diff(rec["pipeline_id"])
        ap = capability_review.approve(body["diff_id"], operator="P3", reason="过")
        payload = capability_review.decision_payload(ap, body)
        self.assertEqual(payload["gate"], "CAL")
        self.assertEqual(payload["target_type"], "capability")
        self.assertGreaterEqual(len(payload["target_hash"]), 8)
        self.assertTrue(payload["operator"])
        self.assertTrue(payload["at"])
        self.assertTrue(payload["review_evidence"]["reviewed_findings"])
        self.assertTrue(payload["review_evidence"]["artifacts"])


# --------------------------------------------------------------------- 6 只读视图
class CalibrationViewTest(CalibrationBase):
    def test_overview_reports_source_and_versions(self):
        self.pipeline()
        view = capability_review.calibration_view()
        self.assertTrue(view["pipelines"])
        self.assertEqual(view["source"]["bvid"], TUTORIAL_BVID)
        self.assertIn("decision_compatibility", view)

    def test_claims_view_counts(self):
        src = knowledge_source.KnowledgeSource.load()
        view = tech_claims.claims_view(tech_claims.extract_claims(src))
        self.assertEqual(view["counts"]["total"], len(view["claims"]))
        self.assertIn("by_verification", view["counts"])


# --------------------------------------------------------------------- 7 API
class CalibrationApiTest(CalibrationBase):
    """HTTP 出口（追加端点，不改动既有端点）。"""

    def test_claims_endpoint_returns_evidence(self):
        resp = self.client.get("/api/calibration/claims")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertGreaterEqual(data["counts"]["total"], 3)
        self.assertEqual(data["source"]["bvid"], TUTORIAL_BVID)
        self.assertTrue(data["claims"][0]["evidence"]["asr"])

    def test_propose_then_diff_endpoint(self):
        resp = self.client.post("/api/calibration/propose", data={},
                                content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["pipeline_id"])
        self.assertTrue(body["diff"]["changes"])
        resp2 = self.client.get("/api/calibration/diff")
        self.assertEqual(resp2.status_code, 200)
        self.assertTrue(resp2.json()["diff_hash"])

    def test_apply_without_approval_is_409(self):
        resp = self.client.post("/api/calibration/apply",
                                data={"approval_id": "apr-nope"},
                                content_type="application/json")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "approval_missing")

    def test_approve_endpoint_requires_operator(self):
        rec = self.pipeline()
        body = capability_review.diff(rec["pipeline_id"])
        resp = self.client.post(
            "/api/calibration/approve",
            data={"diff_id": body["diff_id"], "operator": "", "reason": "x"},
            content_type="application/json")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "approval_operator_missing")

    def test_versions_endpoint_reports_hash(self):
        rec = self.pipeline()
        body = capability_review.diff(rec["pipeline_id"])
        open_ids = [c["change_id"] for c in rec["candidates"]
                    if c["gate"] == capability_candidate.GATE_OPEN]
        ap = capability_review.approve(body["diff_id"], operator="P3", reason="过",
                                        approved_change_ids=open_ids)
        resp = self.client.post("/api/calibration/apply",
                                data={"approval_id": ap["approval_id"]},
                                content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        ref = resp.json()["capability_version"]
        self.assertTrue(ref["sha256"])
        resp2 = self.client.get("/api/calibration/versions")
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json()["current"]["sha256"], ref["sha256"])
        self.assertProfileUntouched()
