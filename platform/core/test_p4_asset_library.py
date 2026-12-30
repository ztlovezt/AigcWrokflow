"""B1（P4-01 / P4-02 / P4-03）平台侧验收：资产库 + D10 + Q2 门禁。

验收口径（下一阶段计划 §4 B1）：
* **P4-01**：四类资产可版本化；**下游读 Selection 而非最新图**；
* **P4-02**：首张自动候选并标 `SYSTEM_AUTO`；人工确认才锁整份 manifest；
  未确认时 **S08/S09 不出稿**（Q2）；锁后再生图只增候选；
* **P4-03**：通道登记齐备（能力/价格/secret_ref）；**不可用时显式失败**，
  **不自动切付费**。

⚠️ **不测真实出网**（出网慢且耗算力）：真实出图由
`output/tmp/p4_03_comfy_probe.py` 实测并留证
（`output/verification/2026-12-08_p4_03_comfy_probe.json`，**已真机出图成功**）。
本文件用**依赖替身**验证「出图失败 ⇒ 显式失败、**不**降级、**不**切付费」。
"""
from __future__ import annotations

import json

from django.test import Client, TestCase

from core.film_bridge import assets, image_provider
from core.models import AssetIdentity, AssetRevision, AssetSelection

PROJECT_ID = "proj-b1-asset-test"

ASSETS_OVERVIEW_URL = "/api/film-bridge/assets/overview"
GENERATE_URL = "/api/film-bridge/assets/generate"
CONFIRM_URL = "/api/film-bridge/assets/confirm"
SELECT_URL = "/api/film-bridge/assets/select"
LOCK_URL = "/api/film-bridge/assets/lock"


class B1AssetLibraryTests(TestCase):
    """资产库 + D10 + Q2。"""

    def setUp(self):
        self.client = Client()

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload),
                                content_type="application/json")

    def _candidate(self, key="CHAR-courier", category="character", origin="SYSTEM_AUTO"):
        return assets.add_candidate(
            project_id=PROJECT_ID, asset_key=key, category=category,
            origin=origin, content_sha256="a" * 64,
            path="out/projects/%s/assets/x.png" % PROJECT_ID,
            width=768, height=768, provider="comfyui.local",
            model_id=image_provider.DEFAULT_UNET, prompt="测试提示词")

    # ------------------------------------------------------------------
    # P4-01 · 身份 / 版本 / 选用
    # ------------------------------------------------------------------
    def test_p401_four_categories_supported(self):
        for key, cat in [("CHAR-a", "character"), ("SCENE-b", "scene"),
                         ("PROP-c", "prop"), ("SB-d", "storyboard")]:
            identity = assets.get_or_create_identity(
                project_id=PROJECT_ID, asset_key=key, category=cat)
            self.assertEqual(identity.category, cat)

    def test_p401_rejects_unknown_category(self):
        with self.assertRaises(assets.AssetError):
            assets.get_or_create_identity(project_id=PROJECT_ID,
                                          asset_key="X", category="poster")

    def test_p401_identity_is_idempotent(self):
        a = assets.get_or_create_identity(project_id=PROJECT_ID,
                                          asset_key="CHAR-a", category="character")
        b = assets.get_or_create_identity(project_id=PROJECT_ID,
                                          asset_key="CHAR-a", category="character")
        self.assertEqual(a.id, b.id)

    def test_p401_revisions_increment_and_keep_history(self):
        c1 = self._candidate()
        c2 = self._candidate()
        self.assertEqual(c2.revision, c1.revision + 1)
        self.assertEqual(
            AssetRevision.objects.filter(identity__project_id=PROJECT_ID).count(), 2)

    def test_p401_downstream_reads_selection_not_latest(self):
        """下游读 **Selection**，不是「最新版本」。"""
        c1 = self._candidate()
        c2 = self._candidate()
        assets.confirm_candidate(revision_id=c1.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c1.revision_id, selected_by="负责人")
        # 生成了更新的候选，但它**未确认**，因此不是下游读到的东西
        self._candidate()
        active = assets.active_selection(PROJECT_ID)
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["revision"], c1.revision)

    # ------------------------------------------------------------------
    # P4-02 / D10 · 首图自动候选 + 人工锁
    # ------------------------------------------------------------------
    def test_p402_first_image_is_system_auto_pending_not_locked(self):
        """首图只**自动候选**：`SYSTEM_AUTO` / `pending` / `locked=False`。"""
        c = self._candidate()
        self.assertEqual(c.origin, "SYSTEM_AUTO")
        self.assertEqual(c.approval, "pending")
        self.assertFalse(c.locked)

    def test_p402_unconfirmed_candidate_cannot_be_selected(self):
        """未人工确认 ⇒ **不得选用**（D10）。"""
        c = self._candidate()
        with self.assertRaises(assets.AssetError):
            assets.select_revision(revision_id=c.revision_id, selected_by="负责人")

    def test_p402_confirm_requires_real_approver(self):
        c = self._candidate()
        with self.assertRaises(assets.AssetError):
            assets.confirm_candidate(revision_id=c.revision_id, approved_by="")

    def test_p402_confirm_marks_human_confirmed(self):
        c = self._candidate()
        rev = assets.confirm_candidate(revision_id=c.revision_id, approved_by="负责人")
        self.assertEqual(rev.approval, "human_confirmed")
        self.assertTrue(rev.locked)
        self.assertEqual(rev.approved_by, "负责人")

    def test_p402_manifest_lock_defense_in_depth(self):
        """**纵深防御**：已选用条目若被绕过 API 改成未确认 ⇒ 锁不上。

        正常路径下「未确认不得选用」已挡住（见 `test_p402_unconfirmed_candidate_cannot_be_selected`）；
        此处直接改库制造不一致，验证锁定环节本身也会拦。
        """
        c1 = self._candidate(key="CHAR-a")
        assets.confirm_candidate(revision_id=c1.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c1.revision_id, selected_by="负责人")
        # 绕过 API 直接把已选用版本改回 pending
        AssetRevision.objects.filter(pk=c1.revision_id).update(approval="pending")
        with self.assertRaises(assets.AssetError) as ctx:
            assets.lock_manifest(project_id=PROJECT_ID, approved_by="负责人")
        self.assertIn("CHAR-a", str(ctx.exception))

    def test_p402_pending_unselected_candidate_does_not_block_lock(self):
        """**未选用**的 pending 候选**不阻断**锁定（P4-02「锁后再生图只增候选」）。

        2026-12-08 实测踩过：若把未选用候选也算进 manifest，新出一张图会
        **立刻把已锁清单变成未锁** —— 与验收口径直接矛盾。
        """
        c1 = self._candidate(key="CHAR-a")
        assets.confirm_candidate(revision_id=c1.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c1.revision_id, selected_by="负责人")
        assets.lock_manifest(project_id=PROJECT_ID, approved_by="负责人")
        # 再生图（同一身份的新候选，pending）⇒ 清单**仍应是已锁**
        self._candidate(key="CHAR-a")
        manifest = assets.manifest_for_stage(PROJECT_ID)
        self.assertTrue(manifest["locked"], "新候选不应把已锁清单变成未锁")
        # 该身份已有选用版本 ⇒ 仍在下游消费集里，且用的**仍是旧的已确认版本**
        self.assertEqual(len(manifest["entries"]), 1)
        self.assertEqual(manifest["entries"][0]["approval"], "human_confirmed")

    def test_p402_pending_unselected_identity_visible_but_not_blocking(self):
        """**全新身份**的 pending 候选：可见于 pending 列表，**不阻断**锁定。"""
        c = self._candidate(key="CHAR-a")
        assets.confirm_candidate(revision_id=c.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c.revision_id, selected_by="负责人")
        assets.lock_manifest(project_id=PROJECT_ID, approved_by="负责人")
        self._candidate(key="SCENE-new", category="scene")
        manifest = assets.manifest_for_stage(PROJECT_ID)
        self.assertTrue(manifest["locked"], "未选用的新身份不应阻断已锁清单")
        names = [p["asset_id"] for p in manifest["pending_candidates"]]
        self.assertIn("SCENE-new", names, str(names))

    def test_p402_manifest_locks_when_all_confirmed(self):
        c1 = self._candidate(key="CHAR-a")
        c2 = self._candidate(key="SCENE-b", category="scene")
        for c in (c1, c2):
            assets.confirm_candidate(revision_id=c.revision_id, approved_by="负责人")
            assets.select_revision(revision_id=c.revision_id, selected_by="负责人")
        manifest = assets.lock_manifest(project_id=PROJECT_ID, approved_by="负责人")
        self.assertTrue(manifest["locked"])
        self.assertEqual(len(manifest["entries"]), 2)

    def test_p402_new_candidate_after_lock_only_adds_candidate(self):
        """锁后再出图 ⇒ **只增候选**，不覆盖已锁版本。"""
        c1 = self._candidate(key="CHAR-a")
        assets.confirm_candidate(revision_id=c1.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c1.revision_id, selected_by="负责人")
        assets.lock_manifest(project_id=PROJECT_ID, approved_by="负责人")
        before = AssetRevision.objects.filter(identity__project_id=PROJECT_ID).count()
        self._candidate(key="CHAR-a")
        after = AssetRevision.objects.filter(identity__project_id=PROJECT_ID).count()
        self.assertEqual(after, before + 1)
        # 当前选用仍是旧版本
        self.assertEqual(assets.active_selection(PROJECT_ID)[0]["revision"], c1.revision)

    # ------------------------------------------------------------------
    # Q2 决策 · S08/S09 门禁
    # ------------------------------------------------------------------
    def test_q2_s08_s09_blocked_when_manifest_not_locked(self):
        """**S07 manifest 未人工锁 ⇒ S08/S09 禁止出稿**。"""
        from core.film_bridge import generation
        with self.assertRaises(generation.GenerationError) as ctx:
            generation._require_asset_manifest_locked(PROJECT_ID)
        self.assertEqual(ctx.exception.code, "asset_manifest_not_locked")

    def test_q2_s08_s09_allowed_after_manifest_locked(self):
        from core.film_bridge import generation
        c = self._candidate(key="CHAR-a")
        assets.confirm_candidate(revision_id=c.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c.revision_id, selected_by="负责人")
        assets.lock_manifest(project_id=PROJECT_ID, approved_by="负责人")
        generation._require_asset_manifest_locked(PROJECT_ID)  # 不抛异常即通过

    def test_q2_pending_candidate_still_blocks(self):
        """有候选但未确认 ⇒ 仍然拦。"""
        from core.film_bridge import generation
        self._candidate(key="CHAR-a")
        with self.assertRaises(generation.GenerationError):
            generation._require_asset_manifest_locked(PROJECT_ID)

    # ------------------------------------------------------------------
    # HTTP 端点
    # ------------------------------------------------------------------
    def test_http_overview_requires_project_id(self):
        resp = self.client.get(ASSETS_OVERVIEW_URL)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "project_id_missing")

    def test_http_generate_missing_prompt(self):
        resp = self.post_json(GENERATE_URL, {
            "project_id": PROJECT_ID, "asset_key": "CHAR-a",
            "category": "character", "prompt": ""})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "prompt_missing")

    def test_http_generate_fails_closed_when_channel_unavailable(self):
        """通道不可用 ⇒ **显式失败**，不返回占位图、不降级。"""
        import core.film_bridge.assets_api as api
        original = api.image_provider.generate_image

        def boom(**kwargs):
            raise api.image_provider.ImageProviderError(
                "本地 ComfyUI 不可用 —— 显式失败，**不自动切付费**")

        api.image_provider.generate_image = boom
        try:
            resp = self.post_json(GENERATE_URL, {
                "project_id": PROJECT_ID, "asset_key": "CHAR-a",
                "category": "character", "prompt": "雨夜街口的快递员"})
        finally:
            api.image_provider.generate_image = original
        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.json()["reason_code"], "image_generate_failed")
        self.assertIn("不自动切付费", resp.json()["reason_text"])

    def test_http_confirm_requires_approver(self):
        c = self._candidate()
        resp = self.post_json(CONFIRM_URL, {
            "project_id": PROJECT_ID, "revision_id": c.revision_id})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["reason_code"], "approved_by_missing")

    def test_http_select_rejects_unconfirmed(self):
        c = self._candidate()
        resp = self.post_json(SELECT_URL, {
            "project_id": PROJECT_ID, "revision_id": c.revision_id})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "select_rejected")

    def test_http_lock_rejects_when_selected_entry_unconfirmed(self):
        """已选用条目被改成未确认 ⇒ 锁定被拒（409）。"""
        c = self._candidate()
        assets.confirm_candidate(revision_id=c.revision_id, approved_by="负责人")
        assets.select_revision(revision_id=c.revision_id, selected_by="负责人")
        AssetRevision.objects.filter(pk=c.revision_id).update(approval="pending")
        resp = self.post_json(LOCK_URL, {
            "project_id": PROJECT_ID, "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "manifest_lock_rejected")

    def test_http_lock_rejects_when_empty(self):
        """没有已选用资产 ⇒ 锁定被拒（409）。"""
        resp = self.post_json(LOCK_URL, {
            "project_id": PROJECT_ID, "approved_by": "负责人"})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["reason_code"], "manifest_lock_rejected")

    # ------------------------------------------------------------------
    # P4-03 · 通道登记
    # ------------------------------------------------------------------
    def test_p403_endpoint_registration_complete(self):
        """通道登记含**能力 / 价格 / secret_ref**。"""
        ep = image_provider.comfy_endpoint()
        d = ep.as_dict()
        self.assertTrue(d["capabilities"])
        self.assertTrue(d["price_note"])
        self.assertIn("secret_ref", d)
        self.assertTrue(d["verified"])
        # 本地通道**不需要密钥**
        self.assertEqual(d["secret_ref"], "")

    def test_p403_graph_shape_matches_probed_workflow(self):
        """工作流形状必须是**实测通过**的那张图（不靠记忆）。"""
        graph = image_provider.build_graph("测试")
        self.assertEqual(graph["1"]["class_type"], "UNETLoader")
        self.assertEqual(graph["2"]["inputs"]["type"], "qwen_image")
        self.assertEqual(graph["7"]["class_type"], "KSampler")
        self.assertEqual(graph["8"]["class_type"], "VAEDecode")
        self.assertEqual(graph["9"]["class_type"], "SaveImage")
