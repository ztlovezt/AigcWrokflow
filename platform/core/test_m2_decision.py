"""M2 B-2′/B-3 契约测试：N4.5 三档决议写回 + 逐论点决议 + 分组确认。

覆盖：
  1. `current_report_hash`：全文件流式 SHA256（不是前 1MiB）+ 报告缺失 404；
  2. `write_decision` 五条契约（版本闸门 / partial 必带逐论点 / reject 必带原因 /
     不覆盖 / verdict 非法）；
  3. `decision_of` 读回；
  4. HTTP 出口：GET 读回（无则 404 report_decision_missing）/ POST 写回 201；
  5. `per_finding_decisions` 回显 + `GET /api/decisions?gate=N4.5` 可查；
  6. 分组确认 → 徽标由「待确认分组」翻转为「已锁定」；
  7. 形式批准率基线：新决议带复核痕迹 → 有痕迹计数上升、形式批准率下降。

跑法：python manage.py test core
"""
import hashlib
import json
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from . import analyzer_runner, review_decision
from .decision_baseline import compute_baseline
from .models import Decision

TMP = Path(tempfile.mkdtemp(prefix="m2test_"))

# 一份最小但结构真实的 findings.json（有分组 → 可锁定）
FINDINGS = {
    "meta": {"generated_at": "2026-11-22T10:00:00", "mode": "rule", "model": None,
             "groups_source": "fresh",
             "contents": "input/contents.jsonl", "comments": "input/comments.jsonl"},
    "stats": {"n_contents": 12, "n_comments": 30},
    "stage2": {"headline": "测试报告", "findings": [{"title": "结论一"}, {"title": "结论二"}],
               "risks": [], "next_steps": []},
    "findings": [{"title": "结论一", "insight": "insight-1", "lens": "作品表现",
                  "plain_action": "", "works": []},
                 {"title": "结论二", "insight": "insight-2", "lens": "内容结构",
                  "plain_action": "", "works": []}],
    "groups": [{"id": "g1", "name": "组一", "members": ["111"], "count": 1}],
    "validation": {"verified": 1, "unverified": 0, "error": 0},
}

BATCH = "M2-TEST-01"


def _write_inputs(root: Path) -> None:
    """分组锁定需要两份输入产物在盘（复用锚点）——造最小可读文件。"""
    d = root / "input"
    d.mkdir(parents=True, exist_ok=True)
    (d / "contents.jsonl").write_text('{"aweme_id":"111"}\n', encoding="utf-8")
    (d / "comments.jsonl").write_text('{"comment":"好"}\n', encoding="utf-8")


def _write_batch(root: Path, batch: str = BATCH, doc: dict | None = None) -> Path:
    d = root / "output" / "review" / batch
    d.mkdir(parents=True, exist_ok=True)
    p = d / "findings.json"
    p.write_text(json.dumps(doc if doc is not None else FINDINGS, ensure_ascii=False,
                             indent=1), encoding="utf-8")
    return p


@override_settings(WORKSPACE_ROOT=TMP)
class ReviewDecisionDomainTest(TestCase):
    """领域层：哈希 / 五条契约 / 读回。"""

    def setUp(self):
        _write_inputs(TMP)
        _write_batch(TMP)
        self.hash = review_decision.current_report_hash(BATCH)

    # ---- ① 报告哈希 ----

    def test_hash_is_full_file_sha256(self):
        """全文件流式 SHA256——与一次性读取整文件算出的哈希一致。"""
        p = TMP / "output" / "review" / BATCH / "findings.json"
        expected = hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(self.hash, expected)
        self.assertEqual(len(self.hash), 64)

    def test_hash_covers_tail_beyond_first_mib(self):
        """改动文件尾部（>1MiB 之后）也必须改哈希——防止只哈希头部。"""
        p = TMP / "output" / "review" / BATCH / "findings.json"
        big = dict(FINDINGS)
        big["filler"] = "x" * (1 << 21)
        p.write_text(json.dumps(big, ensure_ascii=False), encoding="utf-8")
        h1 = review_decision.current_report_hash(BATCH)
        big["filler"] = "x" * (1 << 21) + "y"
        p.write_text(json.dumps(big, ensure_ascii=False), encoding="utf-8")
        h2 = review_decision.current_report_hash(BATCH)
        self.assertNotEqual(h1, h2)
        # 复原（后续用例依赖标准 fixture）
        _write_batch(TMP)

    def test_missing_report_raises_report_missing_404(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.current_report_hash("不存在的批次")
        self.assertEqual(ctx.exception.code, "report_missing")
        self.assertEqual(ctx.exception.status, 404)

    def test_batch_name_escape_cannot_leave_review_dir(self):
        """路径逃逸被**拒绝**（红队 M4 修订口径）。

        原实现把非法字符替换成 "-"，导致 `'a/b'` 与 `'a-b'` 归一成同一个名字
        （跨批次决议泄漏）。现在非法批次名直接 400 bad_batch，不做有损改写。
        """
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.report_path("../../etc")
        self.assertEqual(ctx.exception.code, "bad_batch")
        # 路径逃逸名绝不能落到 review 目录之外
        with self.assertRaises(review_decision.ReviewDecisionError):
            review_decision.report_path("..")
        self.assertEqual(review_decision._safe_batch("正常批次-01"), "正常批次-01")

    def test_illegal_batch_name_rejected(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.current_report_hash("..")
        self.assertEqual(ctx.exception.code, "bad_batch")

    # ---- ②~⑤ 写回契约 ----

    def test_approve_writes_one_n45_decision(self):
        d = review_decision.write_decision(BATCH, verdict="approve", reason="看过了")
        self.assertEqual(d.gate, "N4.5")
        self.assertEqual(d.target_type, "analysis")
        self.assertEqual(d.batch, BATCH)
        self.assertEqual(d.target_hash, self.hash)
        self.assertEqual(d.verdict, "approve")
        self.assertEqual(Decision.objects.filter(gate="N4.5").count(), 1)

    def test_decision_carries_review_evidence(self):
        """N4.5 决议必须带复核痕迹——否则会被基线判成形式批准。

        红队 H4 修订口径：N4.5 **没有视频帧可抽**，痕迹用
        `artifacts`（审阅了哪一版产物）+ `reviewed_findings`（逐论点覆盖）表达；
        **不得**用 findings.json 的哈希塞进 `frames_sampled` 冒充抽帧——
        那会让形式批准率基线永远显示 100% 覆盖，指标被结构性掏空。
        """
        d = review_decision.write_decision(BATCH, verdict="approve", reason="看过了")
        self.assertFalse(d.is_formal_only)
        self.assertTrue(d.review_evidence["artifacts"])
        self.assertEqual(d.review_evidence["artifacts"]["findings.json"], self.hash)
        self.assertNotIn("frames_sampled", d.review_evidence)

    def test_client_review_evidence_is_kept(self):
        """客户端自带的痕迹原样保留（不篡改、不丢字段）。"""
        ev = {"artifacts": {"findings.json": self.hash},
              "reviewed_findings": ["f1", "f2"],
              "duration_s": 90}
        d = review_decision.write_decision(BATCH, verdict="approve", reason="ok",
                                           review_evidence=ev)
        self.assertEqual(d.review_evidence["artifacts"], ev["artifacts"])
        self.assertEqual(d.review_evidence["reviewed_findings"], ev["reviewed_findings"])
        self.assertEqual(d.review_evidence["duration_s"], 90)

    def test_report_changed_when_hash_mismatch(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="approve", reason="ok",
                                           target_hash="b" * 64)
        self.assertEqual(ctx.exception.code, "report_changed")
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(Decision.objects.count(), 0)

    def test_report_changed_when_report_rewritten_after_review(self):
        """报告被重跑（内容变了）后，旧哈希提交 → report_changed。"""
        old = self.hash
        _write_batch(TMP, doc=dict(FINDINGS, stage2={"headline": "改过了"}))
        self.assertNotEqual(review_decision.current_report_hash(BATCH), old)
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="approve", reason="ok",
                                           target_hash=old)
        self.assertEqual(ctx.exception.code, "report_changed")
        _write_batch(TMP)

    def test_partial_requires_per_finding_decisions(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="partial", reason="部分")
        self.assertEqual(ctx.exception.code, "per_finding_required")
        self.assertEqual(ctx.exception.status, 400)

    def test_partial_requires_a_rejection_or_explanation(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="partial", reason="",
                                           per_finding_decisions={
                                               "f1": {"verdict": "approve"}})
        self.assertEqual(ctx.exception.code, "partial_reason_required")

    def test_reject_requires_reason(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="reject", reason="  ")
        self.assertEqual(ctx.exception.code, "reason_required")
        self.assertEqual(ctx.exception.status, 400)

    def test_invalid_verdict_rejected(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="maybe", reason="x")
        self.assertEqual(ctx.exception.code, "verdict_invalid")
        self.assertEqual(ctx.exception.status, 400)

    def test_per_finding_reject_requires_reason(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="partial", reason="部分",
                                           per_finding_decisions={
                                               "f1": {"verdict": "reject"}})
        self.assertEqual(ctx.exception.code, "per_finding_reason_required")

    def test_per_finding_verdict_must_be_approve_or_reject(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="partial", reason="部分",
                                           per_finding_decisions={
                                               "f1": {"verdict": "maybe"}})
        self.assertEqual(ctx.exception.code, "per_finding_verdict_invalid")

    def test_per_finding_accepts_array_shape(self):
        """平台方案 §3.1 写的是数组形态——两种入参都认。"""
        d = review_decision.write_decision(
            BATCH, verdict="partial", reason="一条有问题",
            per_finding_decisions=[
                {"finding_id": "f1", "verdict": "approve"},
                {"finding_id": "f2", "verdict": "reject", "reason": "数字对不上"},
            ])
        self.assertEqual(d.per_finding_decisions["f1"]["verdict"], "approve")
        self.assertEqual(d.per_finding_decisions["f2"]["reason"], "数字对不上")

    def test_per_finding_invalid_shape_rejected(self):
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="partial", reason="x",
                                           per_finding_decisions="f1")
        self.assertEqual(ctx.exception.code, "per_finding_invalid")

    def test_second_decision_not_overwritten_without_force(self):
        review_decision.write_decision(BATCH, verdict="approve", reason="第一轮")
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="approve", reason="第二轮")
        self.assertEqual(ctx.exception.code, "already_decided")
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(Decision.objects.count(), 1)

    def test_force_allows_second_decision(self):
        first = review_decision.write_decision(BATCH, verdict="approve", reason="第一轮")
        second = review_decision.write_decision(BATCH, verdict="reject", reason="改了",
                                                force=True)
        self.assertEqual(Decision.objects.count(), 2)
        self.assertEqual(second.supersedes_hash, first.target_hash)

    def test_supersedes_hash_allows_second_decision(self):
        first = review_decision.write_decision(BATCH, verdict="approve", reason="第一轮")
        review_decision.write_decision(BATCH, verdict="reject", reason="改了",
                                       supersedes_hash=first.target_hash)
        self.assertEqual(Decision.objects.count(), 2)

    def test_supersedes_hash_pointing_nowhere_is_rejected(self):
        review_decision.write_decision(BATCH, verdict="approve", reason="第一轮")
        with self.assertRaises(review_decision.ReviewDecisionError) as ctx:
            review_decision.write_decision(BATCH, verdict="reject", reason="改了",
                                           supersedes_hash="c" * 64)
        self.assertEqual(ctx.exception.code, "already_decided")

    # ---- 读回 ----

    def test_decision_of_returns_none_then_decision(self):
        self.assertIsNone(review_decision.decision_of(BATCH))
        d = review_decision.write_decision(BATCH, verdict="approve", reason="ok")
        got = review_decision.decision_of(BATCH)
        self.assertIsNotNone(got)
        self.assertEqual(got.pk, d.pk)

    def test_decision_of_returns_latest(self):
        review_decision.write_decision(BATCH, verdict="approve", reason="第一轮")
        second = review_decision.write_decision(BATCH, verdict="reject", reason="第二轮",
                                                force=True)
        self.assertEqual(review_decision.decision_of(BATCH).pk, second.pk)


@override_settings(WORKSPACE_ROOT=TMP)
class ReviewDecisionApiTest(TestCase):
    """HTTP 出口：GET 读回 / POST 写回 / 错误形态。"""

    def setUp(self):
        _write_inputs(TMP)
        _write_batch(TMP)
        Decision.objects.all().delete()
        self.client = APIClient()
        self.hash = review_decision.current_report_hash(BATCH)

    def _post(self, payload):
        return self.client.post("/api/reviews/%s/decision" % BATCH, payload,
                                content_type="application/json")

    def test_get_without_decision_is_404_with_reason_code(self):
        r = self.client.get("/api/reviews/%s/decision" % BATCH)
        self.assertEqual(r.status_code, 404)
        body = r.json()
        self.assertTrue(body["blocked"])
        self.assertEqual(body["reason_code"], "report_decision_missing")
        self.assertIn("reason_text", body)

    def test_post_approve_returns_201(self):
        r = self._post({"verdict": "approve", "reason": "看过了"})
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body["gate"], "N4.5")
        self.assertEqual(body["target_type"], "analysis")
        self.assertEqual(body["verdict"], "approve")
        self.assertEqual(body["batch"], BATCH)
        self.assertEqual(body["target_hash"], self.hash)
        self.assertEqual(body["decision_status"], "approved")
        self.assertFalse(body["is_formal_only"])

    def test_post_then_get_reads_back(self):
        self._post({"verdict": "approve", "reason": "看过了"})
        r = self.client.get("/api/reviews/%s/decision" % BATCH)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["verdict"], "approve")
        self.assertTrue(body["decided_at"])

    def test_post_partial_echoes_per_finding_decisions(self):
        per = {"f1": {"verdict": "approve", "title": "结论一"},
               "f2": {"verdict": "reject", "reason": "数字对不上", "title": "结论二"}}
        r = self._post({"verdict": "partial", "reason": "两条里一条有问题", "per_finding_decisions": per})
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body["verdict"], "partial")
        self.assertEqual(body["decision_status"], "partial")
        self.assertEqual(body["per_finding_decisions"]["f2"]["reason"], "数字对不上")
        self.assertEqual(body["per_finding_decisions"]["f1"]["verdict"], "approve")

    def test_decisions_list_endpoint_finds_n45_records(self):
        self._post({"verdict": "approve", "reason": "看过了"})
        r = self.client.get("/api/decisions?gate=N4.5")
        self.assertEqual(r.status_code, 200)
        rows = r.json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gate"], "N4.5")
        self.assertEqual(rows[0]["target_id"], BATCH)
        self.assertEqual(rows[0]["target_hash"], self.hash)
        self.assertTrue(rows[0]["at"])

    def test_stale_hash_returns_409_report_changed(self):
        r = self._post({"verdict": "approve", "reason": "看过了", "target_hash": "d" * 64})
        self.assertEqual(r.status_code, 409)
        body = r.json()
        self.assertTrue(body["blocked"])
        self.assertEqual(body["reason_code"], "report_changed")

    def test_second_post_returns_409_already_decided(self):
        self.assertEqual(self._post({"verdict": "approve", "reason": "一"}).status_code, 201)
        r = self._post({"verdict": "approve", "reason": "二"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "already_decided")

    def test_force_post_creates_second_record(self):
        self._post({"verdict": "approve", "reason": "一"})
        r = self._post({"verdict": "reject", "reason": "二", "force": True})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Decision.objects.count(), 2)

    def test_reject_without_reason_returns_400(self):
        r = self._post({"verdict": "reject"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["reason_code"], "reason_required")

    def test_partial_without_per_finding_returns_400(self):
        r = self._post({"verdict": "partial", "reason": "部分"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["reason_code"], "per_finding_required")

    def test_invalid_verdict_returns_400(self):
        r = self._post({"verdict": "maybe", "reason": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["reason_code"], "verdict_invalid")

    def test_missing_batch_returns_404(self):
        r = self.client.post("/api/reviews/不存在的批次/decision",
                             {"verdict": "approve", "reason": "x"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["reason_code"], "report_missing")

    # ---- 分组确认 ----

    def test_confirm_groups_flips_badge_to_locked(self):
        self.assertFalse(bool(analyzer_runner.groups_lock_info(BATCH).get("locked")))
        r = self.client.post("/api/reviews/%s/groups/confirm" % BATCH, {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["locked"])
        self.assertTrue(bool(analyzer_runner.groups_lock_info(BATCH).get("locked")))

    def test_confirm_groups_is_idempotent(self):
        self.client.post("/api/reviews/%s/groups/confirm" % BATCH, {},
                         content_type="application/json")
        r = self.client.post("/api/reviews/%s/groups/confirm" % BATCH, {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["unchanged"])

    def test_confirm_groups_missing_report_returns_404(self):
        r = self.client.post("/api/reviews/不存在的批次/groups/confirm", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["reason_code"], "report_missing")


@override_settings(WORKSPACE_ROOT=TMP)
class BaselineImprovementTest(TestCase):
    """B-4 验收 4：带复核痕迹的新决议让形式批准率下降。"""

    def setUp(self):
        _write_inputs(TMP)
        _write_batch(TMP)
        Decision.objects.all().delete()

    def test_baseline_improves_after_n45_decision(self):
        before = compute_baseline(limit=10)
        self.assertEqual(before["sampled"], 0)
        self.assertEqual(before["verdict"], "no_records")
        self.assertEqual(before["formal_only_rate"], 1.0)

        review_decision.write_decision(BATCH, verdict="approve", reason="逐条看过")

        after = compute_baseline(limit=10)
        self.assertEqual(after["sampled"], 1)
        self.assertEqual(after["with_review_evidence"], 1)
        self.assertEqual(after["formal_only"], 0)
        self.assertEqual(after["coverage"], 1.0)
        self.assertEqual(after["formal_only_rate"], 0.0)
        self.assertEqual(after["verdict"], "effective")
        self.assertEqual(after["by_gate"]["N4.5"]["with_review_evidence"], 1)
