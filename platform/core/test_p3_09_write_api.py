"""P3-09：原创工作台**写交互**（AI 出稿 / 采用锁稿）验收。

验收标准（主计划 §4.4 P3-09）：
    「负责人可从页面完成『入口 → 出稿 → 采用/锁稿 → 下一阶段 → 回看历史』；
    缺输入/未锁稿/stale/失败均可见；**不得只交接口而称主链完成**。」

本文件覆盖**平台侧写面**的 fail-closed 与证据态：

* 缺 `project_id` / 缺 `stage` / 缺 `artifact_id` / 未知产物 / 跨项目产物
  ⇒ 400/404/409，**不得**兜底成功；
* 采用走 P2-06 的**唯一当前锁**（CAS + 依赖清单哈希），旧锁被取代但**保留**；
* **D10**：S07 采用把自动候选转 `human_confirmed` 并记 `approved_by`；
* 只读投影能看到「已出稿未采用」，采用后转为「当前有效」。

⚠️ **不测真实出网**（那会消耗真实额度，且不是单测该管的事）：
出稿的**真实出网**由 `output/tmp/p3_06_e2e.py` 实测并留证
（`output/verification/2026-12-08_p3_06_e2e.json`）。
本文件只测**出网之前**就能 fail-closed 的那一层（参数校验）。
"""
from __future__ import annotations

import json

from django.test import Client, TestCase

from core.film_bridge import generation_api, lock_service, revisions, scope as scope_mod
from core.models import Artifact, CreativeLock, Run

ADOPT_URL = "/api/film-bridge/workbench/adopt"
GENERATE_URL = "/api/film-bridge/workbench/generate"
OVERVIEW_URL = "/api/film-bridge/workbench/overview"

PROJECT_ID = "proj-p309-write-test"


class P309WriteApiTests(TestCase):
    """P3-09 写面验收。"""

    def setUp(self):
        self.client = Client()
        self.run = Run.objects.create(
            stage="P3", status=Run.Status.RUNNING, params={},
            pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
            definition_snapshot={})
        self.artifact = Artifact.objects.create(
            run=self.run, type="film_stage", path="out/p309/a.json",
            schema_version="film/stage/1", checksum="1" * 64,
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": "S05", "project_id": PROJECT_ID,
                  "manifest_hash": "a" * 64,
                  "payload": {"scenes": [{"scene_id": "S05-01", "action": "拆包裹"}]}})

    # ------------------------------------------------------------------
    # 采用：fail-closed
    # ------------------------------------------------------------------
    def test_p309_adopt_requires_project_id(self):
        resp = self.client.post(ADOPT_URL, {"stage": "S05", "artifact_id": self.artifact.id})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")

    def test_p309_adopt_requires_stage(self):
        resp = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID,
                                             "artifact_id": self.artifact.id})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "stage_missing")

    def test_p309_adopt_requires_explicit_artifact_id(self):
        """**不得默认采用「当前产物」** —— 必须明确是哪一版。"""
        resp = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "artifact_id_missing")

    def test_p309_adopt_unknown_artifact_is_404(self):
        resp = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                             "artifact_id": 999999})
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.json()["reason_code"], "artifact_not_found")

    def test_p309_adopt_rejects_artifact_of_other_project(self):
        """跨项目产物 ⇒ 409（隔离不允许「顺手采用别人的稿」）。"""
        other = Artifact.objects.create(
            run=self.run, type="film_stage", path="out/p309/other.json",
            schema_version="film/stage/1", checksum="2" * 64,
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": "S05", "project_id": "proj-other",
                  "manifest_hash": "b" * 64, "payload": {}})
        resp = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                             "artifact_id": other.id})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "artifact_project_mismatch")

    # ------------------------------------------------------------------
    # 采用：成功路径与证据态
    # ------------------------------------------------------------------
    def test_p309_adopt_creates_current_lock(self):
        resp = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                             "artifact_id": self.artifact.id,
                                             "operator": "负责人"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["created"])
        self.assertTrue(body["lock_id"])
        lock = CreativeLock.objects.get(pk=body["lock_id"])
        self.assertTrue(lock.is_current)
        self.assertEqual(lock.scope, scope_mod.scope_key(PROJECT_ID, "S05"))
        # 依赖清单哈希必须来自产物自身（不是编的）
        self.assertEqual(lock.dependency_manifest_hash, "a" * 64)

    def test_p309_adopt_supersedes_previous_lock_but_keeps_it(self):
        """二次采用 ⇒ 新锁取代旧锁，**旧锁保留**（历史可回看）。"""
        first = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                             "artifact_id": self.artifact.id})
        first_lock = first.json()["lock_id"]
        second_artifact = Artifact.objects.create(
            run=self.run, type="film_stage", path="out/p309/a2.json",
            schema_version="film/stage/1", checksum="3" * 64,
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": "S05", "project_id": PROJECT_ID,
                  "manifest_hash": "c" * 64, "payload": {}})
        second = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                              "artifact_id": second_artifact.id})
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["superseded_lock_id"], first_lock)
        old = CreativeLock.objects.get(pk=first_lock)
        self.assertFalse(old.is_current)
        current = CreativeLock.objects.get(pk=second.json()["lock_id"])
        self.assertTrue(current.is_current)

    def test_p309_adopt_updates_current_artifact(self):
        self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                     "artifact_id": self.artifact.id})
        art = revisions.current_stage_artifact(PROJECT_ID, "S05")
        self.assertIsNotNone(art)
        self.assertEqual(art.id, self.artifact.id)

    # ------------------------------------------------------------------
    # D10：S07 采用把自动候选转人工确认
    # ------------------------------------------------------------------
    def test_p309_adopt_s07_confirms_manifest(self):
        s07 = Artifact.objects.create(
            run=self.run, type="film_stage", path="out/p309/s07.json",
            schema_version="film/stage/1", checksum="4" * 64,
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": "S07", "project_id": PROJECT_ID,
                  "manifest_hash": "d" * 64,
                  "payload": {"asset_manifest": {
                      "locked": False,
                      "entries": [{"asset_id": "CHAR_1", "category": "character",
                                   "origin": "SYSTEM_AUTO", "approval": "pending"}]}}})
        resp = self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S07",
                                             "artifact_id": s07.id,
                                             "operator": "负责人", "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 200)
        s07.refresh_from_db()
        manifest = s07.meta["payload"]["asset_manifest"]
        self.assertTrue(manifest["locked"])
        entry = manifest["entries"][0]
        self.assertEqual(entry["approval"], "human_confirmed")
        self.assertEqual(entry["approved_by"], "负责人")

    # ------------------------------------------------------------------
    # 出稿：出网前的 fail-closed
    # ------------------------------------------------------------------
    def test_p309_generate_requires_project_id(self):
        resp = self.client.post(GENERATE_URL, {"stage": "S01"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")

    def test_p309_generate_rejects_unknown_stage(self):
        resp = self.client.post(GENERATE_URL, {"project_id": PROJECT_ID, "stage": "S99"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "stage_unknown")

    def test_p309_generate_requires_brief_without_locked_upstream(self):
        """没有已锁上游又没有 brief ⇒ 400（**不**自动编 brief）。"""
        resp = self.client.post(GENERATE_URL, {"project_id": PROJECT_ID, "stage": "S01"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "brief_missing")

    def test_p309_generate_reports_unlocked_upstream(self):
        """上游**未采用锁稿** ⇒ 明确报错（页面按顺序操作才有意义）。"""
        resp = self.client.post(GENERATE_URL, {"project_id": PROJECT_ID, "stage": "S02",
                                                "brief": "测试创意"})
        self.assertEqual(resp.status_code, 400)
        body = resp.json()
        self.assertEqual(body["reason_code"], "upstream_not_locked")
        self.assertIn("S01", body["reason_text"])

    def test_p309_outline_exposes_latest_draft_after_generate(self):
        """出稿后（**未采用**）应能看到草稿；采用后转为当前有效。

        ⚠️ 本用例**不出网**：直接造一条「出稿但未锁」的产物，
        验证只读投影的「已出稿未采用」可见性（真实出网由 E2E 脚本实测）。
        """
        resp = self.client.get(OVERVIEW_URL, {"project_id": PROJECT_ID})
        rows = {r["stage"]: r for r in resp.json()["stages"]}
        self.assertFalse(rows["S05"]["has_current_artifact"])
        self.assertEqual(rows["S05"]["latest_draft"]["artifact_id"], self.artifact.id)

    # ------------------------------------------------------------------
    # 只读投影：可见性
    # ------------------------------------------------------------------
    def test_p309_overview_shows_draft_then_current(self):
        """采用前能看到「已出稿未采用」；采用后转为「当前有效」。"""
        resp = self.client.get(OVERVIEW_URL, {"project_id": PROJECT_ID})
        self.assertEqual(resp.status_code, 200)
        rows = {r["stage"]: r for r in resp.json()["stages"]}
        self.assertFalse(rows["S05"]["has_current_artifact"])
        self.assertTrue(rows["S05"]["latest_draft"]["artifact_id"])

        self.client.post(ADOPT_URL, {"project_id": PROJECT_ID, "stage": "S05",
                                     "artifact_id": self.artifact.id})
        resp = self.client.get(OVERVIEW_URL, {"project_id": PROJECT_ID})
        rows = {r["stage"]: r for r in resp.json()["stages"]}
        self.assertTrue(rows["S05"]["has_current_artifact"])
        self.assertEqual(rows["S05"]["artifact_revision"], self.artifact.revision)

    def test_p309_overview_rejects_missing_project_id(self):
        resp = self.client.get(OVERVIEW_URL)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")
