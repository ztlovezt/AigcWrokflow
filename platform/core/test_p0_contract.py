"""P0 契约测试（2026-11-21）。

覆盖 P0 新增的四件事：
  1. 服务四探针：三态语义 + 秘钥只报存在性 + 不改变业务状态；
  2. Decision：review_evidence 强制子结构 + legacy 标记 + 形式批准判定；
  3. 形式批准率基线：分母为 0 时不伪造百分比；
  4. schema 注册表：加载 + 校验 + 规范化哈希排除自指字段。

跑法：python manage.py test core
"""
import json
from pathlib import Path

from django.test import TestCase
from rest_framework.test import APIClient

from . import service_registry
from .decision_baseline import compute_baseline
from .models import Decision

WORKSPACE = Path(__file__).resolve().parents[2]


class ServiceRegistryTest(TestCase):
    """四探针：三态 + 秘钥不外泄。"""

    def test_probe_all_returns_four_services(self):
        res = service_registry.probe_all()
        names = [s["name"] for s in res["services"]]
        self.assertEqual(sorted(names),
                         ["comfyui", "minimax_key", "rea_venv", "vlm"])
        self.assertIn("blocking", res)
        self.assertIn("checked_at", res)

    def test_states_are_from_three_value_set(self):
        res = service_registry.probe_all()
        for s in res["services"]:
            self.assertIn(s["state"], ("ok", "failed", "not_configured"))
            self.assertIn("detail", s)
            self.assertIn("remedy", s)

    def test_minimax_key_never_leaks_value(self):
        """秘钥只报存在性——返回值里不得出现 Key 本身。"""
        import os
        os.environ["MINIMAX_API_KEY"] = "sk-SECRET-VALUE-123"
        try:
            res = service_registry.probe_minimax_key()
            blob = json.dumps(res, ensure_ascii=False)
            self.assertNotIn("sk-SECRET-VALUE-123", blob)
            self.assertEqual(res["state"], "ok")
            self.assertNotIn("api_key", res.get("meta", {}))
        finally:
            os.environ.pop("MINIMAX_API_KEY", None)

    def test_missing_key_is_not_configured(self):
        import os
        os.environ.pop("MINIMAX_API_KEY", None)
        res = service_registry.probe_minimax_key()
        self.assertEqual(res["state"], "not_configured")
        self.assertFalse(res["ok"])
        self.assertTrue(res["remedy"])

    def test_require_reports_blocking(self):
        res = service_registry.require(["minimax_key"])
        self.assertIn("ok", res)
        self.assertIn("blocked_by", res)

    def test_services_endpoint(self):
        c = APIClient()
        r = c.get("/api/services")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(len(data["services"]), 4)
        self.assertIn("all_ok", data)


class DecisionContractTest(TestCase):
    """Decision：复核痕迹强制 + legacy + 形式批准判定。"""

    def _mk(self, **kw):
        base = dict(gate="N3", target_type="plan", target_hash="a" * 64,
                    verdict="approve", operator="本人", reason="ok")
        base.update(kw)
        return Decision.objects.create(**base)

    def test_is_formal_only_when_no_evidence(self):
        d = self._mk()
        self.assertTrue(d.is_formal_only)

    def test_with_evidence_is_effective(self):
        """有痕迹即有效。

        **痕迹形态按闸门而变**（2026-11-28 修复）：N1 审原片单帧 → `frames_sampled`；
        N2/N3/N5/N6 审**方案本身** → `reviewed_objects`（把方案对象塞进
        `frames_sampled` 是伪造痕迹，红队 H4 同类）。
        """
        d = self._mk(gate="N1", review_evidence={
            "frames_sampled": [{"t": 4.75, "sha256": "b" * 64}],
            "shots_viewed": [1, 2, 3], "duration_s": 180, "diff_notes": "ok"})
        self.assertFalse(d.is_formal_only)
        # 方案类闸门：用它自己的口径
        d2 = self._mk(gate="N3", review_evidence={
            "reviewed_objects": [{"kind": "workflow", "id": "G1"}],
            "shots_viewed": [1], "duration_s": 180, "diff_notes": "ok"})
        self.assertFalse(d2.is_formal_only)

    def test_legacy_always_formal(self):
        d = self._mk(legacy=True, review_evidence={
            "frames_sampled": [{"t": 1.0, "sha256": "c" * 64}],
            "shots_viewed": [1], "duration_s": 5})
        self.assertTrue(d.is_formal_only)

    def test_create_endpoint_requires_evidence_shape(self):
        c = APIClient()
        payload = {"gate": "N3", "target_type": "plan", "target_hash": "d" * 64,
                   "verdict": "approve", "operator": "本人",
                   "review_evidence": {"frames_sampled": [{"t": 1.0}]}}
        r = c.post("/api/decisions", payload, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("review_evidence", r.json()["errors"])

    def test_create_endpoint_accepts_valid_evidence(self):
        c = APIClient()
        # N3 是方案类闸门 → 痕迹形态是 reviewed_objects（2026-11-28 口径）
        payload = {"gate": "N3", "target_type": "plan", "target_hash": "e" * 64,
                   "verdict": "approve", "operator": "本人",
                   "review_evidence": {"reviewed_objects": [{"kind": "workflow", "id": "G1"}],
                                       "shots_viewed": [1], "duration_s": 30}}
        r = c.post("/api/decisions", payload, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertFalse(r.json()["is_formal_only"])

    def test_baseline_endpoint(self):
        c = APIClient()
        r = c.get("/api/decisions/baseline")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("verdict", data)
        self.assertIn("coverage", data)


class ApprovalBaselineTest(TestCase):
    """形式批准率基线：分母为 0 时不伪造百分比。"""

    def test_empty_baseline_reports_no_records(self):
        res = compute_baseline(limit=10)
        self.assertEqual(res["verdict"], "no_records")
        self.assertEqual(res["sampled"], 0)
        self.assertIsNone(res["coverage"])
        self.assertEqual(res["formal_only_rate"], 1.0)
        self.assertTrue(Path(res["written"]["json"]).is_file())

    def test_baseline_counts_formal_only(self):
        """基线按**各闸门自己的痕迹口径**判形式批准（2026-11-28）。

        N1（拆解复核）无痕迹 → 形式批准；N2（单元划分）用 `reviewed_objects` →
        有效。**N2 塞 `frames_sampled` 不算有效**（口径按闸门，不看字段名）。
        """
        Decision.objects.create(gate="N1", target_type="breakdown",
                                target_hash="a" * 64, verdict="approve",
                                operator="本人")
        Decision.objects.create(gate="N2", target_type="plan", target_hash="b" * 64,
                                verdict="approve", operator="本人",
                                review_evidence={
                                    "reviewed_objects": [{"kind": "unit", "id": "G1"}],
                                    "shots_viewed": [1], "duration_s": 60})
        res = compute_baseline(limit=10)
        self.assertEqual(res["sampled"], 2)
        self.assertEqual(res["with_review_evidence"], 1)
        self.assertEqual(res["formal_only"], 1)
        self.assertAlmostEqual(res["coverage"], 0.5)

    def test_baseline_treats_plan_gate_frames_as_formal(self):
        """N2 用抽帧冒充 → 仍是形式批准，基线不得被虚高。"""
        Decision.objects.create(gate="N2", target_type="plan", target_hash="d" * 64,
                                verdict="approve", operator="本人",
                                review_evidence={
                                    "frames_sampled": [{"t": 1.0, "sha256": "e" * 64}]})
        res = compute_baseline(limit=10)
        self.assertEqual(res["sampled"], 1)
        self.assertEqual(res["formal_only"], 1)
        self.assertAlmostEqual(res["coverage"], 0.0)


class SchemaRegistryTest(TestCase):
    """schema 注册表：加载 + 校验 + 哈希排除自指字段。"""

    def test_all_seven_schemas_load(self):
        sys_path = str(WORKSPACE / "_tools" / "remake")
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        import schema_registry
        names = schema_registry.schema_names()
        for expect in ("pipeline_definition", "execution_plan", "decision",
                       "execution_attempt", "outbox", "cost_reservation",
                       "artifact_manifest"):
            self.assertIn(expect, names)
            schema_registry.load_schema(expect)

    def test_canonical_hash_excludes_self_reference(self):
        sys_path = str(WORKSPACE / "_tools" / "remake")
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        import schema_registry
        a = {"x": 1, "plan_sha256": "aaa"}
        b = {"x": 1, "plan_sha256": "bbb"}
        self.assertEqual(schema_registry.canonical_hash(a),
                         schema_registry.canonical_hash(b))

    def test_invalid_document_fails_closed(self):
        sys_path = str(WORKSPACE / "_tools" / "remake")
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        import schema_registry
        with self.assertRaises(schema_registry.SchemaError):
            schema_registry.validate("execution_plan", {"schema": "wrong"})
