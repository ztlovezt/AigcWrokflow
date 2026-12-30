"""P3-09·②：项目登记（宿主工作区标识 → 平台登记后回传 project_id）。

覆盖：
* 规范化（分隔符 / 连续斜杠 / 尾斜杠 / 大小写）；
* 确定性派生（同一 key 恒等 id）；
* 幂等（重复登记不产生第二行，`created=false`）；
* fail-closed（缺 key / 空白 key ⇒ 400，不兜底发随机 id）；
* 端点回传的 id 可直接用于只读总览（闭环）。
"""
from __future__ import annotations

from django.test import TestCase
from rest_framework.test import APIClient

from core.film_bridge import projects
from core.models import ProjectRegistry


class NormalizeWorkspaceKeyTest(TestCase):
    def test_empty_raises(self):
        for bad in ("", "   ", None):
            with self.assertRaises(projects.ProjectKeyError):
                projects.normalize_workspace_key(bad)

    def test_separators_unified(self):
        self.assertEqual(
            projects.normalize_workspace_key(r"C:\Users\me\proj"),
            projects.normalize_workspace_key("c:/users/me/proj"),
        )

    def test_duplicate_and_trailing_separator_removed(self):
        self.assertEqual(
            projects.normalize_workspace_key("acct-1//ws///"),
            "acct-1/ws",
        )

    def test_too_long_rejected(self):
        with self.assertRaises(projects.ProjectKeyError):
            projects.normalize_workspace_key("x" * 300)


class DeriveProjectIdTest(TestCase):
    def test_deterministic(self):
        key = projects.normalize_workspace_key("acct-1/ws")
        self.assertEqual(projects.derive_project_id(key), projects.derive_project_id(key))

    def test_shape(self):
        pid = projects.derive_project_id(projects.normalize_workspace_key("acct-1/ws"))
        self.assertTrue(pid.startswith("proj-"))
        self.assertEqual(len(pid), len("proj-") + 12)
        self.assertEqual(pid, projects.validate_project_id(pid))

    def test_invalid_project_id_rejected(self):
        for bad in ("", "proj-xyz", "nope", "proj-0123456789a", "proj-0123456789abc"):
            with self.assertRaises(projects.ProjectKeyError):
                projects.validate_project_id(bad)

    def test_wellformed_hex_id_accepted(self):
        self.assertEqual(projects.validate_project_id("proj-0123456789ab"),
                         "proj-0123456789ab")


class RegisterProjectTest(TestCase):
    def test_creates_row_and_returns_id(self):
        result = projects.register_project("acct-1/ws", "我的项目")
        self.assertTrue(result.created)
        self.assertEqual(ProjectRegistry.objects.count(), 1)
        row = ProjectRegistry.objects.get(project_id=result.project_id)
        self.assertEqual(row.workspace_key, "acct-1/ws")
        self.assertEqual(row.display_name, "我的项目")

    def test_idempotent(self):
        first = projects.register_project("acct-1/ws")
        second = projects.register_project("acct-1/ws")
        self.assertTrue(first.created)
        self.assertFalse(second.created)
        self.assertEqual(first.project_id, second.project_id)
        self.assertEqual(ProjectRegistry.objects.count(), 1)

    def test_same_key_different_case_same_project(self):
        first = projects.register_project("acct-1/ws")
        second = projects.register_project("ACCT-1/WS")
        self.assertEqual(first.project_id, second.project_id)
        self.assertEqual(ProjectRegistry.objects.count(), 1)

    def test_different_key_different_project(self):
        a = projects.register_project("acct-1/ws")
        b = projects.register_project("acct-2/ws")
        self.assertNotEqual(a.project_id, b.project_id)

    def test_blank_key_raises(self):
        with self.assertRaises(projects.ProjectKeyError):
            projects.register_project("   ")


class RegisterEndpointTest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_missing_workspace_key_is_400(self):
        r = self.client.post("/api/film-bridge/projects/register", {}, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["reason_code"], "workspace_key_missing")
        self.assertEqual(ProjectRegistry.objects.count(), 0)

    def test_register_returns_project_id(self):
        r = self.client.post("/api/film-bridge/projects/register",
                             {"workspace_key": "acct-1/ws"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["project_id"].startswith("proj-"))
        self.assertTrue(body["created"])

    def test_repeat_register_is_idempotent(self):
        first = self.client.post("/api/film-bridge/projects/register",
                                 {"workspace_key": "acct-1/ws"}, content_type="application/json")
        second = self.client.post("/api/film-bridge/projects/register",
                                  {"workspace_key": "acct-1/ws"}, content_type="application/json")
        self.assertEqual(first.json()["project_id"], second.json()["project_id"])
        self.assertFalse(second.json()["created"])
        self.assertEqual(ProjectRegistry.objects.count(), 1)

    def test_lookup(self):
        pid = self.client.post("/api/film-bridge/projects/register",
                               {"workspace_key": "acct-1/ws"}, content_type="application/json").json()["project_id"]
        r = self.client.get("/api/film-bridge/projects/lookup", {"project_id": pid})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["project_id"], pid)

    def test_lookup_unknown_is_404(self):
        r = self.client.get("/api/film-bridge/projects/lookup",
                            {"project_id": "proj-0123456789ab"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["reason_code"], "project_not_registered")

    def test_lookup_invalid_id_is_400(self):
        r = self.client.get("/api/film-bridge/projects/lookup", {"project_id": "nope"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["reason_code"], "project_id_invalid")

    def test_registered_id_works_for_readonly_overview(self):
        """闭环：登记回传的 id 能直接用于只读总览（不需前端再编）。"""
        pid = self.client.post("/api/film-bridge/projects/register",
                               {"workspace_key": "acct-1/ws"}, content_type="application/json").json()["project_id"]
        r = self.client.get("/api/film-bridge/workbench/overview", {"project_id": pid})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["project_id"], pid)
        self.assertEqual(len(r.json()["stages"]), 9)
