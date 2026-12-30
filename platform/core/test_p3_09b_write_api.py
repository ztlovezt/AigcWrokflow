"""B0（P3-09b）：原创工作台**写面补完**验收（Y3 / Y4 / Y5 / Y6 / Y7 / Y18）。

验收口径（下一阶段计划 §4 B0）：
* 每个写面都有**可执行**的端点用例，且**负向**用例附「无副作用」断言；
* 缺 `project_id` / 非法枚举 / 缺必填 ⇒ 400 fail-closed，**不兜底**；
* 切档**不改写确认稿、不产生 stale**；切路线**标脏下游**但**不改写已采用稿**；
* 导入**不创建锁稿**、S05/S08 **永不跳过**、原剧本字节不变。

⚠️ 本文件**不出网**（出稿的真实出网由 P3-06 的 E2E 脚本实测并留证）。
"""
from __future__ import annotations

import json

from django.test import Client, TestCase

from core.film_bridge import revisions, scope as scope_mod
from core.models import Artifact, CreativeLock, Run

VERSIONS_URL = "/api/film-bridge/workbench/versions"
RESTORE_URL = "/api/film-bridge/workbench/restore"
MODE_URL = "/api/film-bridge/workbench/mode"
WORKFLOW_URL = "/api/film-bridge/workbench/workflow"
CONSTRAINTS_URL = "/api/film-bridge/workbench/constraints"
ROUTE_URL = "/api/film-bridge/workbench/route"
IMPORT_URL = "/api/film-bridge/workbench/import"
OVERVIEW_URL = "/api/film-bridge/workbench/overview"

PROJECT_ID = "proj-b0-write-test"


class B0WorkbenchWriteTests(TestCase):
    """B0 写面验收。"""

    def setUp(self):
        self.client = Client()
        from core.models import ProjectRegistry
        ProjectRegistry.objects.get_or_create(
            project_id=PROJECT_ID,
            defaults={"workspace_key": "test/b0-write", "display_name": "B0 写面测试"})
        self.run_row = Run.objects.create(
            stage="P3", status=Run.Status.RUNNING, params={},
            pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
            definition_snapshot={})
        self.art = Artifact.objects.create(
            run=self.run_row, type="film_stage", path="out/b0/s05.json",
            schema_version="film/stage/1", checksum="1" * 64,
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": "S05", "project_id": PROJECT_ID,
                  "manifest_hash": "a" * 64,
                  "payload": {"scenes": [{"scene_id": "S05-01", "action": "拆包裹"}]}})
        self.lock = CreativeLock.objects.create(
            scope=scope_mod.scope_key(PROJECT_ID, "S05"), stage="S05",
            project_id=PROJECT_ID, artifact=self.art,
            target_hash=self.art.checksum, target_revision=self.art.revision,
            dependency_manifest_hash="a" * 64, revision=1, is_current=True,
            operator="负责人")

    def post_json(self, url, payload):
        """按**真实链路**提交（fork 代理用 application/json）。"""
        return self.client.post(url, data=json.dumps(payload),
                                content_type="application/json")

    # ------------------------------------------------------------------
    # Y3 · 历史版本与切回
    # ------------------------------------------------------------------
    def test_b0_versions_requires_project_id(self):
        resp = self.client.get(VERSIONS_URL)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")

    def test_b0_versions_requires_stage(self):
        resp = self.client.get(VERSIONS_URL, {"project_id": PROJECT_ID})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "stage_missing")

    def test_b0_versions_lists_current_lock_as_current(self):
        resp = self.client.get(VERSIONS_URL, {"project_id": PROJECT_ID, "stage": "S05"})
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()["versions"]
        self.assertTrue(rows)
        current = [r for r in rows if r["is_current"]]
        self.assertEqual(len(current), 1, "当前锁必须唯一")
        self.assertEqual(current[0]["lock_id"], self.lock.id)

    def test_b0_restore_requires_explicit_source_lock(self):
        """**不得默认切回「当前版」** —— 必须明确切回哪一版。"""
        resp = self.post_json(RESTORE_URL, {"project_id": PROJECT_ID, "stage": "S05"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "source_lock_id_missing")

    def test_b0_restore_rejects_lock_of_other_project(self):
        other = Artifact.objects.create(
            run=self.run_row, type="film_stage", path="out/b0/other.json",
            schema_version="film/stage/1", checksum="2" * 64,
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": "S09", "project_id": "proj-other", "payload": {}})
        other_lock = CreativeLock.objects.create(
            scope=scope_mod.scope_key("proj-other", "S09"), stage="S09",
            project_id="proj-other", artifact=other,
            target_hash=other.checksum, target_revision=other.revision,
            dependency_manifest_hash="b" * 64, revision=1, is_current=True,
            operator="他人")
        resp = self.post_json(RESTORE_URL, {
            "project_id": PROJECT_ID, "stage": "S05", "source_lock_id": other_lock.id})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "lock_scope_mismatch")

    def test_b0_restore_creates_new_head_and_keeps_history(self):
        """切回 ⇒ **新 head**；旧 Artifact **不覆盖**；旧锁**保留**。"""
        resp = self.post_json(RESTORE_URL, {
            "project_id": PROJECT_ID, "stage": "S05",
            "source_lock_id": self.lock.id, "operator": "负责人"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotEqual(body["new_lock_id"], self.lock.id)
        # 旧锁仍在（历史可回看），但不再是当前
        old = CreativeLock.objects.get(pk=self.lock.id)
        self.assertFalse(old.is_current)
        # 新锁是当前
        new = CreativeLock.objects.get(pk=body["new_lock_id"])
        self.assertTrue(new.is_current)
        # 旧 Artifact 仍存在
        self.assertTrue(Artifact.objects.filter(pk=self.art.id).exists())

    # ------------------------------------------------------------------
    # Y4 / Y5 · 档位
    # ------------------------------------------------------------------
    def test_b0_mode_requires_project_id(self):
        resp = self.post_json(MODE_URL, {"mode": "advanced"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")

    def test_b0_mode_rejects_unknown_tier(self):
        resp = self.post_json(MODE_URL, {
            "project_id": PROJECT_ID, "mode": "wizard", "current_mode": "beginner"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "unknown_mode")

    def test_b0_mode_switch_preserves_confirmed_and_triggers_no_stale(self):
        """切档**不改写确认稿**、**不产生 stale**、**不重问**。"""
        resp = self.post_json(MODE_URL, {
            "project_id": PROJECT_ID, "mode": "advanced", "current_mode": "beginner"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["to_mode"], "advanced")
        self.assertFalse(body["stale_triggered"])
        self.assertFalse(body["reasks_saved_mode"])
        self.assertIn("S05", body["preserved_stages"])
        # 锁稿未被切档改动
        self.assertTrue(CreativeLock.objects.get(pk=self.lock.id).is_current)
        # 产物未被标脏
        self.assertFalse(revisions.is_stale(
            revisions.current_stage_artifact(PROJECT_ID, "S05")))

    # ------------------------------------------------------------------
    # Y5 · 工作模式（guided / quick / free）
    # ------------------------------------------------------------------
    def test_b0_workflow_requires_project_id(self):
        resp = self.post_json(WORKFLOW_URL, {"workflow": "free"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")

    def test_b0_workflow_rejects_unknown_mode(self):
        resp = self.post_json(WORKFLOW_URL, {
            "project_id": PROJECT_ID, "workflow": "turbo"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "unknown_workflow")

    def test_b0_workflow_switch_to_free_disables_stage_gate(self):
        """切到自由模式 ⇒ `uses_stage_gate=False`（E-Y5-01：不走九阶段门禁）。"""
        resp = self.post_json(WORKFLOW_URL, {
            "project_id": PROJECT_ID, "workflow": "free"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["workflow"], "free")
        self.assertFalse(body["uses_stage_gate"])
        self.assertTrue(body["keeps_project_artifacts"])
        # 当前模式已记录
        from core.models import ProjectRegistry
        reg = ProjectRegistry.objects.get(project_id=PROJECT_ID)
        self.assertEqual(reg.meta.get("workflow_mode"), "free")

    def test_b0_workflow_switch_does_not_touch_locks_or_artifacts(self):
        """切模式**不改写确认稿、不产生 stale、不解除锁稿**（与切档同口径）。"""
        before_locks = CreativeLock.objects.filter(project_id=PROJECT_ID).count()
        resp = self.post_json(WORKFLOW_URL, {
            "project_id": PROJECT_ID, "workflow": "quick"})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["uses_stage_gate"])
        # 锁稿数不变、当前锁仍是同一把
        self.assertEqual(
            CreativeLock.objects.filter(project_id=PROJECT_ID).count(), before_locks)
        self.assertTrue(CreativeLock.objects.get(pk=self.lock.id).is_current)
        # 产物未被标脏
        self.assertFalse(revisions.is_stale(
            revisions.current_stage_artifact(PROJECT_ID, "S05")))

    def test_b0_overview_returns_current_workflow_after_switch(self):
        self.post_json(WORKFLOW_URL, {"project_id": PROJECT_ID, "workflow": "free"})
        resp = self.client.get(OVERVIEW_URL, {"project_id": PROJECT_ID})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["current_workflow"], "free")

    # ------------------------------------------------------------------
    # Y6 · 本步需求
    # ------------------------------------------------------------------
    def test_b0_constraints_require_items(self):
        resp = self.post_json(CONSTRAINTS_URL, {
            "project_id": PROJECT_ID, "stage": "S05"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "items_missing")

    def test_b0_constraints_require_current_artifact(self):
        """没有已采用产物 ⇒ 约束无处落库 ⇒ 409（**不**静默丢）。"""
        resp = self.post_json(CONSTRAINTS_URL, {
            "project_id": PROJECT_ID, "stage": "S08", "items": {"duration": 60}})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "stage_artifact_missing")

    def test_b0_constraints_saved_and_enters_payload(self):
        """约束保存后**进真实 payload** 并留 hash（P3-04 口径）。"""
        resp = self.post_json(CONSTRAINTS_URL, {
            "project_id": PROJECT_ID, "stage": "S05",
            "items": {"tone": "冷峻", "max_seconds": 60}})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["saved"])
        self.assertEqual(len(body["payload_hash"]), 64)
        self.assertIn("冷峻", body["payload_preview"])
        # 落库在产物 meta 里
        self.art.refresh_from_db()
        saved = self.art.meta["stage_constraints"]
        self.assertTrue(saved["saved"])
        self.assertEqual(saved["items"]["tone"], "冷峻")

    # ------------------------------------------------------------------
    # Y7 · 路线
    # ------------------------------------------------------------------
    def test_b0_route_requires_route_id(self):
        resp = self.post_json(ROUTE_URL, {"project_id": PROJECT_ID})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "route_id_missing")

    def test_b0_route_marks_downstream_stale_without_rewriting(self):
        """切路线 ⇒ 下游**标脏**；已采用稿**不被改写**。"""
        before_hash = self.art.checksum
        resp = self.post_json(ROUTE_URL, {
            "project_id": PROJECT_ID, "route_id": "vertical-fast",
            "upstream_stage": "S01"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["route_id"], "vertical-fast")
        self.assertTrue(body["marked_stale"], "下游未标脏")
        # 产物内容未被改写
        self.art.refresh_from_db()
        self.assertEqual(self.art.checksum, before_hash)

    # ------------------------------------------------------------------
    # Y18 · 导入
    # ------------------------------------------------------------------
    def test_b0_import_requires_approved_by(self):
        """导入必须留**真实批准**（F5-12）⇒ 缺批准人即拒绝。"""
        resp = self.post_json(IMPORT_URL, {
            "project_id": PROJECT_ID, "input_kind": "existing_script",
            "content": "第一场：雨夜街口"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "approved_by_missing")

    def test_b0_import_t1_brief_requires_source_version(self):
        """T1 brief 必须有版本（F5-3）。"""
        resp = self.post_json(IMPORT_URL, {
            "project_id": PROJECT_ID, "input_kind": "t1_brief",
            "content": "一句话创意", "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "source_version_missing")

    def test_b0_import_rejects_empty_content(self):
        resp = self.post_json(IMPORT_URL, {
            "project_id": PROJECT_ID, "input_kind": "existing_script",
            "content": "   ", "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "content_missing")

    def test_b0_import_creates_anchor_without_lock(self):
        """导入 ⇒ 锚点落库、**不创建锁稿**、S05/S08 **永不跳过**。"""
        resp = self.post_json(IMPORT_URL, {
            "project_id": PROJECT_ID, "input_kind": "existing_script",
            "content": "第一场：雨夜街口，快递员拆开包裹。",
            "source_path": "incoming/script.txt",
            "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertFalse(body["creates_lock"])
        self.assertEqual(len(body["anchor_sha256"]), 64)
        self.assertNotIn("S05", body["bypassed_stages"])
        self.assertNotIn("S08", body["bypassed_stages"])
        # 锁稿数未变
        self.assertEqual(
            CreativeLock.objects.filter(project_id=PROJECT_ID).count(),
            1, "导入不应创建锁稿")
        # 锚点记录了原文 hash（字节不变）
        from core.film_bridge import import_anchor
        art = Artifact.objects.get(pk=body["artifact_id"])
        anchor = import_anchor.read_anchor(art)
        self.assertIsNotNone(anchor)
        self.assertEqual(
            anchor.content_hash,
            import_anchor.sha256_of_bytes(
                "第一场：雨夜街口，快递员拆开包裹。".encode("utf-8")))

    def test_b0_import_unknown_kind_rejected(self):
        resp = self.post_json(IMPORT_URL, {
            "project_id": PROJECT_ID, "input_kind": "mystery",
            "content": "x", "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "input_kind_invalid")
