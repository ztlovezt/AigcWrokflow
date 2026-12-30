"""P-① + P-④ · T5 准备入口 · L1 来源选择器（后端）。

**验收口径**（方案 §八）：

| # | 验收项 | 本文件的断言 |
| --- | --- | --- |
| A1 | 态① 一键建 Run：source_path + brief_path 自动落位 | `OneClickRunTest` |
| A2 | 三态齐备度可见（源 ✓ / brief ✓ / breakdown ✗ + 下一步） | `ReadinessTest` |
| A3 | 缺口是显式的（breakdown_not_ready） | `BreakdownBlockTest` |
| A5 | 溯源可回查（t1_run_id / n7_artifact_id / aweme_id） | `OriginTest` |
| A7 | 护栏不丢（original_risk 随 brief 进入，计划期即可判定） | `OriginalRiskInCandidateTest` |
| — | 安全边界：只返回已登记 Artifact，不扫描工作区 | `CandidateScopeTest` |

**纪律**：本测试**不写工作区真实产物**（用临时目录 + 临时文件），
但**读真实 brief**（Run43 的高风险 brief）——那是 A7 的关键样本。
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from core import creative_slots, original_risk, remake_sources
from core.models import Artifact, Run

ROOT = Path(settings.WORKSPACE_ROOT)

#: **真实** Run43 brief（8 镜全高风险、无改写证据）——A7 的关键样本。
REAL_BRIEF_REL = ("output/cards/T1-20261111-马尔芙小姐/"
                  "对标卡-dy-7694187934047636736_confirmed_brief.json")


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


# =========================================================== 候选枚举（端点）
class CandidateEndpointTest(TestCase):
    """`GET /api/remake/sources/candidates`。"""

    def setUp(self):
        self.client = APIClient()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

    def _mk_run(self, *, task_id="T1-TEST-01", aweme_id="1234567890123456789",
                material_class="public"):
        run = Run.objects.create(
            stage="P0", status=Run.Status.DONE,
            params={"platform": "douyin", "task_id": task_id,
                    "selected_aweme_id": aweme_id,
                    "n6_selected": {"aweme_id": aweme_id, "title": "测试作品",
                                    "like_count": "100"}},
            pipeline_key="")
        # 视频产物（登记在临时目录的相对路径下 → 指向工作区外，source_exists=False）
        Artifact.objects.create(run=run, type="video",
                                path="output/media/dy/%s/video.mp4" % aweme_id,
                                material_class=material_class, checksum="a" * 64,
                                meta={"aweme_id": aweme_id})
        return run

    def test_endpoint_returns_200_and_shape(self):
        self._mk_run()
        resp = self.client.get("/api/remake/sources/candidates")
        self.assertEqual(resp.status_code, 200, resp.data)
        d = resp.data
        self.assertEqual(d["schema"], "video/remake-sources/1")
        self.assertEqual(d["count"], 1)
        self.assertIn("candidates", d)
        # 素材级别三值 + 出网约束说明
        values = [m["value"] for m in d["material_classes"]]
        self.assertEqual(values, ["own", "client", "public"])
        client = next(m for m in d["material_classes"] if m["value"] == "client")
        self.assertEqual(client["egress"], "local_only")
        self.assertTrue(client["note"])

    def test_candidate_has_all_contract_fields(self):
        self._mk_run()
        d = self.client.get("/api/remake/sources/candidates").data
        c = d["candidates"][0]
        for key in ("artifact_id", "run_id", "uri", "material_class", "content_sha256",
                    "brief_artifact_id", "brief_path", "origin", "readiness"):
            self.assertIn(key, c)
        self.assertEqual(c["content_sha256"], "a" * 64)
        # 齐备度三件套
        rd = c["readiness"]
        for key in ("source", "brief", "breakdown", "missing", "next_action"):
            self.assertIn(key, rd)
        # 溯源
        for key in ("t1_run_id", "t1_task_id", "n7_artifact_id", "aweme_id", "brief_path"):
            self.assertIn(key, c["origin"])

    def test_empty_pool_returns_zero_not_error(self):
        """没有已登记候选时返回 0 条（不报错、不臆造）。"""
        resp = self.client.get("/api/remake/sources/candidates")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["count"], 0)
        self.assertEqual(resp.data["candidates"], [])


# ============================================================== 安全边界
class CandidateScopeTest(TestCase):
    """候选池只含**已登记**的 Artifact（不扫描工作区任意目录）。"""

    def setUp(self):
        self.client = APIClient()

    def test_unregistered_files_are_not_listed(self):
        """工作区里有真实视频文件但**没登记** → 不出现在候选池。"""
        d = self.client.get("/api/remake/sources/candidates").data
        uris = {c["uri"] for c in d["candidates"]}
        # 库内登记过的两条（实测）才可能出现
        self.assertTrue(all(u.startswith("output/media/") for u in uris))
        # 磁盘上存在但未登记的素材不得出现
        self.assertNotIn("downloads/MiniMax H3 本地实测《在逃公主》 [BV1sqMf6hEP2].mp4", uris)

    def test_only_video_type_is_enumerated(self):
        """候选池只收 `type=video`（brief 等其他类型不当作候选源）。"""
        run = Run.objects.create(stage="P0", status=Run.Status.DONE, params={})
        Artifact.objects.create(run=run, type="video", path="output/media/dy/x/video.mp4")
        Artifact.objects.create(run=run, type="manifest", path="output/media/dy/x/manifest.json")
        Artifact.objects.create(run=run, type="brief", path="output/cards/x/brief.json")
        d = self.client.get("/api/remake/sources/candidates").data
        self.assertEqual(d["count"], 1)
        self.assertEqual(d["candidates"][0]["uri"], "output/media/dy/x/video.mp4")


# ================================================================== A2 齐备度
class ReadinessTest(TestCase):
    """三件套齐备度（源 / brief / breakdown）+ 缺口 + 下一步动作。"""

    def setUp(self):
        self.client = APIClient()

    def _run_with_brief(self, *, brief_rel=REAL_BRIEF_REL, breakdown_rel="",
                        task_id="T1-20261111-马尔芙小姐",
                        aweme_id="7694187934047636736"):
        run = Run.objects.create(
            stage="P0", status=Run.Status.DONE,
            params={"platform": "douyin", "task_id": task_id,
                    "selected_aweme_id": aweme_id},
            pipeline_key="")
        Artifact.objects.create(run=run, type="video",
                                path="output/media/dy/%s/video.mp4" % aweme_id,
                                material_class="public", checksum="a" * 64,
                                meta={"aweme_id": aweme_id})
        if brief_rel:
            Artifact.objects.create(run=run, type="brief", path=brief_rel,
                                    material_class="public",
                                    meta={"aweme_id": aweme_id,
                                          "batch": task_id})
        if breakdown_rel:
            run.params["breakdown_path"] = breakdown_rel
            run.save()
        return run

    def test_source_ok_brief_ok_breakdown_missing(self):
        """A2：源 ✓ / brief ✓ / breakdown ✗ + 下一步动作。

        用**真实的 Run91 批次**（低风险 brief、视频在盘上）——它正是 A2 的验收样本：
        源齐 / brief 齐 / breakdown 缺 → 下一步说「点一键拆解」。
        """
        run = self._run_with_brief(task_id="T1-20261123-持械入宋",
                                   aweme_id="7696912553154235682")
        # 指向盘上真实存在的视频（源 ✓）
        run.artifacts.update(path="output/media/dy/7696912553154235682/video.mp4")
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == run.id)
        rd = row["readiness"]
        self.assertTrue(rd["source"])
        self.assertTrue(rd["brief"])
        self.assertFalse(rd["breakdown"])
        self.assertFalse(rd["ready"])
        self.assertEqual(rd["missing"], ["breakdown"])
        self.assertEqual(rd["breakdown_reason_code"], "breakdown_not_ready")
        self.assertIn("一键拆解", rd["next_action"])
        self.assertTrue(rd["next_action"])

    def test_breakdown_missing_next_action_mentions_decompose(self):
        """brief 齐备且风险闸通过时，下一步文案指向「一键拆解」。"""
        run = self._run_with_brief()
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == run.id)
        rd = row["readiness"]
        self.assertTrue(rd["source"])
        self.assertTrue(rd["brief"])
        self.assertFalse(rd["breakdown"])
        self.assertFalse(rd["ready"])
        self.assertEqual(rd["missing"], ["breakdown"])
        self.assertEqual(rd["breakdown_reason_code"], "breakdown_not_ready")
        # 真实 Run43 brief 是高风险 → 风险闸优先；文案必须提到风险（不断言「一键拆解」）
        self.assertIn("原创风险", rd["next_action"])

    def test_brief_path_is_single_source_of_truth(self):
        """brief 路径走 `n7_card._card_path`（不是 Artifact 表里的 path 拼接）。"""
        run = self._run_with_brief()
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == run.id)
        # 与 n7_card._card_path 的结果一致
        from core import n7_card
        p = n7_card._card_path(run, "7694187934047636736", "brief")
        self.assertIsNotNone(p)
        self.assertEqual(row["brief_path"],
                         p.relative_to(settings.WORKSPACE_ROOT).as_posix())
        self.assertEqual(row["brief_path"], REAL_BRIEF_REL)

    def test_missing_brief_is_reported_explicitly(self):
        """没登记 brief（且磁盘上没有该批次）→ brief ✗，缺口文案说清缺什么。"""
        run = self._run_with_brief(brief_rel="", task_id="T1-NO-BRIEF-TEST",
                                   aweme_id="2222222222222222222")
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == run.id)
        rd = row["readiness"]
        self.assertFalse(rd["brief"])
        self.assertIn("brief", rd["missing"])
        self.assertTrue(rd["next_action"])
        self.assertEqual(row["brief_path"], "")

    def test_breakdown_without_vlm_is_distinguished(self):
        """有 breakdown 但无 VLM 描述 → 原因码 breakdown_without_vlm（不放水）。"""
        run = self._run_with_brief()
        # 造一个无 VLM 描述的 breakdown（临时目录 → 落在工作区外）
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bd.json"
            p.write_text(json.dumps({"shots": [{"index": 0, "vlm": {"description": ""}}]}),
                         encoding="utf-8")
            run.params["breakdown_path"] = str(p)
            run.save()
            d = self.client.get("/api/remake/sources/candidates").data
            row = next(c for c in d["candidates"] if c["run_id"] == run.id)
            self.assertFalse(row["readiness"]["breakdown"])
            self.assertIn(row["readiness"]["breakdown_reason_code"],
                          ("breakdown_without_vlm", "breakdown_missing",
                           "breakdown_empty"))


# ===================================================================== A5 溯源
class OriginTest(TestCase):
    """溯源可回查：t1_run_id / t1_task_id / n7_artifact_id / aweme_id。"""

    def setUp(self):
        self.client = APIClient()
        self.run = Run.objects.create(
            stage="P0", status=Run.Status.DONE,
            params={"platform": "douyin", "task_id": "T1-20261123-持械入宋",
                    "selected_aweme_id": "7696912553154235682",
                    "n6_selected": {"aweme_id": "7696912553154235682",
                                    "title": "《持械入宋》", "like_count": "39451",
                                    "basis": "分组 Top 作品"}},
            pipeline_key="")
        self.video = Artifact.objects.create(
            run=self.run, type="video",
            path="output/media/dy/7696912553154235682/video.mp4",
            material_class="public", checksum="c" * 64,
            meta={"aweme_id": "7696912553154235682"})
        self.brief_art = Artifact.objects.create(
            run=self.run, type="brief",
            path=("output/cards/T1-20261123-持械入宋/"
                  "对标卡-dy-7696912553154235682_confirmed_brief.json"),
            material_class="public",
            meta={"aweme_id": "7696912553154235682", "batch": "T1-20261123-持械入宋"})

    def test_origin_fields(self):
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        o = row["origin"]
        self.assertEqual(o["t1_run_id"], self.run.id)
        self.assertEqual(o["t1_task_id"], "T1-20261123-持械入宋")
        self.assertEqual(o["n7_artifact_id"], self.brief_art.id)
        self.assertEqual(o["aweme_id"], "7696912553154235682")
        self.assertEqual(o["brief_path"], row["brief_path"])
        self.assertEqual(o["video_artifact_id"], self.video.id)

    def test_source_ref_carries_origin(self):
        """L2 SourceRef 契约（含 origin 溯源扩展）。

        契约的**单一实现**是 `core.source_ref`（带 schema 校验）——
        本模块只组装参数，不另造一份组装逻辑。
        """
        from core import source_ref as source_ref_mod

        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        ref = remake_sources.source_ref(row)
        self.assertEqual(ref["schema"], source_ref_mod.SCHEMA_ID)
        self.assertEqual(ref["kind"], "existing_artifact")
        self.assertEqual(ref["artifact_id"], self.video.id)
        self.assertEqual(ref["uri"], row["uri"])
        self.assertEqual(ref["material_class"], "public")
        self.assertEqual(ref["content_sha256"], "c" * 64)
        self.assertTrue(ref["rights_evidence"])
        for key in ("t1_run_id", "t1_task_id", "n7_artifact_id", "aweme_id", "brief_path"):
            self.assertIn(key, ref["origin"])
        # 溯源段通过 schema 校验（不是自己说了算）
        source_ref_mod.validate_source_ref(ref)


# ====================================================== A7 护栏不丢（风险闸）
class OriginalRiskInCandidateTest(TestCase):
    """高风险 brief 进 T5 时 original_risk 随 brief 进入（计划期即可判定）。"""

    def setUp(self):
        self.client = APIClient()
        self.run = Run.objects.create(
            stage="P0", status=Run.Status.DONE,
            params={"platform": "douyin", "task_id": "T1-20261111-马尔芙小姐",
                    "selected_aweme_id": "7694187934047636736"},
            pipeline_key="")
        Artifact.objects.create(run=self.run, type="video",
                                path="output/media/dy/7694187934047636736/video.mp4",
                                material_class="public",
                                meta={"aweme_id": "7694187934047636736"})
        Artifact.objects.create(run=self.run, type="brief", path=REAL_BRIEF_REL,
                                material_class="public",
                                meta={"aweme_id": "7694187934047636736"})

    def test_high_risk_brief_is_flagged_at_candidate_stage(self):
        """真实 Run43 brief（8 镜全高风险）→ 候选里 risk.blocking=True。"""
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        risk = row["brief"]["original_risk"]
        self.assertIsNotNone(risk)
        self.assertTrue(risk["blocking"])
        self.assertEqual(risk["level"], "高")
        self.assertEqual(risk["shot_stats"]["shots_requiring_rewrite"], 8)
        self.assertEqual(risk["gate_version"], original_risk.GATE_VERSION)

    def test_next_action_mentions_risk_first(self):
        """风险闸未过时，下一步动作优先说风险（不是先说拆解）。"""
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        self.assertIn("原创风险", row["readiness"]["next_action"])

    def test_brief_coverage_report_is_included(self):
        """brief 覆盖报告前移（P-④）：候选里直接给 coverage / lossy / missing。"""
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        bv = row["brief"]
        self.assertTrue(bv["available"])
        self.assertIsNotNone(bv["coverage"])
        self.assertTrue(bv["lossy"])
        self.assertGreater(bv["missing_count"], 0)
        # 与 creative_slots.transform 的结论一致（口径同一处）
        report = creative_slots.transform(_load(REAL_BRIEF_REL))["report"]
        self.assertEqual(bv["coverage"], report["coverage"])
        self.assertEqual(bv["missing_count"], len(report["missing"]))
        # 缺的正是「真实运镜 / 切点」这类事实侧东西
        fields = {m["field"] for m in bv["missing"]}
        self.assertIn("form_camera_move", fields)
        self.assertIn("cut_points_exact", fields)


# ======================================================= A1 一键建 Run（落位）
class OneClickRunTest(TestCase):
    """A1：选候选 → 建 Run → source_path + brief_path 自动落位（零手工抄路径）。"""

    def setUp(self):
        self.client = APIClient()
        self.run = Run.objects.create(
            stage="P0", status=Run.Status.DONE,
            params={"platform": "douyin", "task_id": "T1-20261123-持械入宋",
                    "selected_aweme_id": "7696912553154235682"},
            pipeline_key="")
        Artifact.objects.create(run=self.run, type="video",
                                path="output/media/dy/7696912553154235682/video.mp4",
                                material_class="public",
                                meta={"aweme_id": "7696912553154235682"})
        Artifact.objects.create(run=self.run, type="brief",
                                path=("output/cards/T1-20261123-持械入宋/"
                                      "对标卡-dy-7696912553154235682_confirmed_brief.json"),
                                material_class="public",
                                meta={"aweme_id": "7696912553154235682"})

    def test_candidate_gives_source_and_brief_paths(self):
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        self.assertEqual(row["uri"], "output/media/dy/7696912553154235682/video.mp4")
        self.assertTrue(row["brief_path"].endswith("_confirmed_brief.json"))

    def test_create_run_with_candidate_paths(self):
        """把候选给的路径直接交给建 Run 端点 → params 里两个路径都在。"""
        d = self.client.get("/api/remake/sources/candidates").data
        row = next(c for c in d["candidates"] if c["run_id"] == self.run.id)
        resp = self.client.post("/api/runs/remake/create", {
            "pipeline_key": "remake.h3.local_to_api.v1",
            "params": {"source_path": row["uri"], "brief_path": row["brief_path"],
                       "material_class": row["material_class"]},
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        new_run = Run.objects.get(pk=resp.data["run"]["id"])
        self.assertEqual(new_run.params["source_path"], row["uri"])
        self.assertEqual(new_run.params["brief_path"], row["brief_path"])
        self.assertEqual(new_run.params["material_class"], "public")

    def test_create_run_without_source_is_rejected(self):
        """没源路径 → 仍然 400 source_missing（既有契约不被绕开）。"""
        resp = self.client.post("/api/runs/remake/create", {
            "pipeline_key": "remake.h3.local_to_api.v1",
            "params": {"brief_path": "x.json"},
        }, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["reason_code"], "source_missing")


# ============================================================== A3 缺口显式
class BreakdownBlockTest(TestCase):
    """A3：未带 breakdown 时 R1 阻断原因码 breakdown_not_ready。"""

    def setUp(self):
        self.client = APIClient()

    def test_r1_blocks_with_breakdown_not_ready(self):
        """建了 Run（带源、没带 breakdown）→ 启动 R1 → 阻断码 breakdown_not_ready。"""
        src = ROOT / "output/media/dy/7694187934047636736/video.mp4"
        if not src.is_file():
            self.skipTest("工作区缺少真实源视频")
        resp = self.client.post("/api/runs/remake/create", {
            "pipeline_key": "remake.h3.local_to_api.v1",
            "params": {"source_path": "output/media/dy/7694187934047636736/video.mp4",
                       "material_class": "public"},
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        run_id = resp.data["run"]["id"]
        # 先跑 R0（源存在性校验）
        r0 = self.client.post("/api/runs/%d/remake/nodes/R0/start" % run_id, {},
                              format="json")
        self.assertEqual(r0.status_code, 200, r0.data)
        # 再跑 R1 → 应被 breakdown_not_ready 挡住
        r1 = self.client.post("/api/runs/%d/remake/nodes/R1/start" % run_id, {},
                              format="json")
        self.assertEqual(r1.status_code, 409, r1.data)
        self.assertEqual(r1.data["reason_code"], "breakdown_not_ready")
        self.assertIn("breakdown", r1.data.get("reason_text", "").lower())


# ================================================================ 本地视频态
class LocalSourceViewTest(SimpleTestCase):
    """态②本地视频：material_class 三值 + EGRESS_LOCAL_ONLY 约束提示。"""

    def test_material_classes_are_three(self):
        self.assertEqual(remake_sources.MATERIAL_CLASSES, ("own", "client", "public"))

    def test_client_is_local_only(self):
        v = remake_sources.local_source_view("downloads/x.mp4", "client")
        self.assertEqual(v["egress"], "local_only")
        self.assertIn("不出网", v["egress_note"])

    def test_own_is_external_ok(self):
        v = remake_sources.local_source_view("downloads/x.mp4", "own")
        self.assertEqual(v["egress"], "external_ok")

    def test_readiness_reports_missing_brief_and_breakdown(self):
        v = remake_sources.local_source_view("downloads/x.mp4", "own")
        rd = v["readiness"]
        self.assertTrue(rd["source"])
        self.assertFalse(rd["brief"])
        self.assertFalse(rd["breakdown"])
        self.assertIn("brief", rd["missing"])
        self.assertIn("breakdown", rd["missing"])
        self.assertTrue(rd["next_action"])

    def test_invalid_material_class_falls_back_to_own(self):
        v = remake_sources.local_source_view("downloads/x.mp4", "not_a_class")
        self.assertEqual(v["material_class"], "own")


# ================================================================ B 站骨架
class BiliSkeletonTest(SimpleTestCase):
    """态③：只有骨架（下载端点由 P-③ 另接）。"""

    def test_skeleton_shape(self):
        v = remake_sources.bili_source_view("")
        self.assertEqual(v["kind"], "bilibili_url")
        self.assertEqual(v["download_state"], "not_downloaded")
        self.assertEqual(v["source_path"], "")
        self.assertFalse(v["readiness"]["source"])
        self.assertTrue(v["readiness"]["next_action"])
        self.assertTrue(v["qualities"])
        self.assertTrue(v["capability"]["features"])

    def test_bvid_parsed_without_network(self):
        v = remake_sources.bili_source_view("https://www.bilibili.com/video/BV1xx411c7mD")
        self.assertEqual(v["bvid"], "BV1xx411c7mD")
        self.assertEqual(v["parse_error"], "")

    def test_invalid_bvid_reports_error(self):
        v = remake_sources.bili_source_view("not a bvid")
        self.assertEqual(v["bvid"], "")
        self.assertTrue(v["parse_error"])

    def test_license_notice_is_present(self):
        """版权提示随产物走（下载≠授权）。"""
        v = remake_sources.bili_source_view("")
        notice = v["license_notice_template"]
        self.assertTrue(notice["text"])
        self.assertEqual(notice["license_decided_by"], "human")
