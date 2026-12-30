"""P4-08：资产库完整页面的平台侧回归。

对应实现：
* `core/film_bridge/assets.py` —— `import_image_asset`（四分类导入）/
  `asset_provenance_summary`（D10 来源摘要）；
* `core/film_bridge/assets_api.py` —— `assets/import` / `assets/batch-generate`；
* `core/film_bridge/receipts.py` —— 回执携带 `asset_provenance`（D10 回执可辨识）。

验收口径（主计划 §4.5 P4-08）：页面可见四分类与候选版本；首图只自动成为候选；
采用须人工；**D10 差异在 UI 与回执中均可辨识**。

用例编号：FB-P408-01 ~ FB-P408-09。
"""
from __future__ import annotations

import base64
import json

import pytest
from django.test import Client

from core.film_bridge import assets


PROJECT = "proj-p408-test"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"fake-image-bytes-for-p408"


@pytest.fixture()
def client():
    return Client()


# ---------------------------------------------------------------------------
# FB-P408-01 ~ 03：四分类导入
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p408_01_import_creates_user_import_candidate():
    """导入 ⇒ `origin=user_import` / `approval=pending`（导入 ≠ 采用）。"""
    candidate = assets.import_image_asset(
        project_id=PROJECT, asset_key="CHAR-import-1", category="character",
        filename="hero.png", content=PNG_BYTES)
    assert candidate.origin == "user_import"
    assert candidate.approval == "pending"
    assert candidate.locked is False
    assert len(candidate.content_sha256) == 64


@pytest.mark.django_db
def test_fb_p408_02_import_rejects_empty_content():
    """空内容 ⇒ 拒绝（不得登记无字节的资产）。"""
    with pytest.raises(assets.AssetError):
        assets.import_image_asset(
            project_id=PROJECT, asset_key="CHAR-empty", category="character",
            filename="x.png", content=b"")


@pytest.mark.django_db
def test_fb_p408_03_import_rejects_bad_category():
    """非法类别 ⇒ 拒绝（四分类受控词表）。"""
    with pytest.raises(assets.AssetError):
        assets.import_image_asset(
            project_id=PROJECT, asset_key="X-1", category="alien",
            filename="x.png", content=PNG_BYTES)


# ---------------------------------------------------------------------------
# FB-P408-04 ~ 05：D10 来源摘要
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p408_04_provenance_summary_counts():
    """来源摘要：按 origin / approval 计数；`system_auto_pending` 是 D10 直接证据。"""
    assets.add_candidate(project_id=PROJECT, asset_key="CHAR-a", category="character",
                         origin="SYSTEM_AUTO")
    assets.import_image_asset(project_id=PROJECT, asset_key="SCENE-b", category="scene",
                              filename="s.png", content=PNG_BYTES)
    summary = assets.asset_provenance_summary(PROJECT)
    assert summary["by_origin"]["SYSTEM_AUTO"] == 1
    assert summary["by_origin"]["user_import"] == 1
    assert summary["by_approval"]["pending"] == 2
    assert summary["system_auto_pending"] == 1
    assert summary["manifest_locked"] is False


@pytest.mark.django_db
def test_fb_p408_05_provenance_in_overview_api(client):
    """overview 携带 provenance（UI 可辨识）。"""
    assets.add_candidate(project_id=PROJECT, asset_key="CHAR-a", category="character",
                         origin="SYSTEM_AUTO")
    resp = client.get("/api/film-bridge/assets/overview", {"project_id": PROJECT})
    assert resp.status_code == 200
    body = resp.json()
    assert body["provenance"]["by_origin"]["SYSTEM_AUTO"] == 1
    assert body["provenance"]["system_auto_pending"] == 1


# ---------------------------------------------------------------------------
# FB-P408-06 ~ 07：回执可辨识（D10 差异进回执）
# ---------------------------------------------------------------------------
def test_fb_p408_06_receipt_carries_asset_provenance_when_given():
    """给了 `asset_provenance` ⇒ 回执携带；**不给不出现**（追加纪律）。"""
    from core.film_bridge import receipts

    base = dict(shot_set_hash="3f" * 32, t5_run_id=1,
                items=[{"status": "succeeded"}], receipt_revision=1)
    plain = receipts.build_production_receipt(**base)
    assert "asset_provenance" not in plain.as_dict()

    provenance = {"by_origin": {"SYSTEM_AUTO": 2}, "system_auto_pending": 1,
                  "manifest_locked": False}
    with_prov = receipts.build_production_receipt(**base, asset_provenance=provenance)
    body = with_prov.as_dict()
    assert body["asset_provenance"]["system_auto_pending"] == 1
    assert body["asset_provenance"]["by_origin"]["SYSTEM_AUTO"] == 2


def test_fb_p408_07_receipt_provenance_does_not_change_kind_rules():
    """携带 provenance 不影响 D11 分型（Preview/Final 判定不变）。"""
    from core.film_bridge import receipts

    receipt = receipts.build_production_receipt(
        shot_set_hash="3f" * 32, t5_run_id=1,
        items=[{"status": "succeeded"}], receipt_revision=1,
        asset_provenance={"system_auto_pending": 3})
    assert receipts.production_receipt_kind(receipt) == receipts.KIND_PREVIEW


# ---------------------------------------------------------------------------
# FB-P408-08 ~ 09：HTTP（导入 + 批量逐张独立）
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p408_08_http_import(client):
    """HTTP 导入：base64 ⇒ 201 + user_import 候选；坏 base64 ⇒ 400。"""
    resp = client.post("/api/film-bridge/assets/import",
                       data=json.dumps({
                           "project_id": PROJECT, "asset_key": "PROP-c",
                           "category": "prop", "filename": "cup.png",
                           "content_base64": base64.b64encode(PNG_BYTES).decode(),
                       }), content_type="application/json")
    assert resp.status_code == 201
    assert resp.json()["candidate"]["origin"] == "user_import"

    resp = client.post("/api/film-bridge/assets/import",
                       data=json.dumps({
                           "project_id": PROJECT, "asset_key": "PROP-d",
                           "category": "prop", "filename": "x.png",
                           "content_base64": "!!not-base64!!",
                       }), content_type="application/json")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "content_base64_invalid"


@pytest.mark.django_db
def test_fb_p408_09_http_batch_generate_fails_fast(client, monkeypatch):
    """批量：**失败立刻停**（负责人 2026-12-09 决策⑤，对齐参考侧
    「失败停止，不自动重试」）—— 失败张显式报错并中止本批，
    未跑项标 `not_run`；已成功候选**保留**（「已有成果保留」）。"""
    from core.film_bridge import assets_api, image_provider

    def fake_generate(*, prompt, output_dir, **kwargs):
        if "fail" in prompt:
            raise image_provider.ImageProviderError("模拟：ComfyUI 队列满")
        return {"sha256": "c" * 64, "path": str(output_dir) + "/x.png",
                "width": 768, "height": 768, "provider": "comfyui.local",
                "model_id": "qwen_image_2.1_turbo", "seed": 1, "elapsed_sec": 8.0}

    monkeypatch.setattr(image_provider, "generate_image", fake_generate)
    resp = client.post("/api/film-bridge/assets/batch-generate",
                       data=json.dumps({
                           "project_id": PROJECT,
                           "items": [
                               {"asset_key": "CHAR-ok", "category": "character",
                                "prompt": "一位邮差"},
                               {"asset_key": "CHAR-bad", "category": "character",
                                "prompt": "fail 这张会失败"},
                               {"asset_key": "CHAR-after", "category": "character",
                                "prompt": "这张不应再跑"},
                           ],
                       }), content_type="application/json")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] == 1 and body["failed"] == 1 and body["aborted"] is True
    by_key = {r.get("asset_key"): r for r in body["results"]}
    assert by_key["CHAR-ok"]["ok"] is True
    assert by_key["CHAR-bad"]["ok"] is False
    assert by_key["CHAR-bad"]["reason_code"] == "image_generate_failed"
    assert "队列满" in by_key["CHAR-bad"]["reason_text"]
    # **失败立刻停**：失败张之后的项不再执行
    assert by_key["CHAR-after"]["reason_code"] == "not_run"
    # 已成功张已登记为候选（D10：SYSTEM_AUTO / pending）且**保留**
    assert by_key["CHAR-ok"]["candidate"]["origin"] == "SYSTEM_AUTO"
    assert by_key["CHAR-ok"]["candidate"]["approval"] == "pending"


# ---------------------------------------------------------------------------
# FB-P408-10：换回 CAS（负责人 2026-12-09 决策④）
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p408_10_restore_cas_rejects_stale_base():
    """换回 CAS：expected_revision 与库里 active 选用不一致 ⇒ 拒绝（409），
    不得静默覆盖（对齐参考侧 `expectedBindingVersion` 语义）。"""
    rev1 = assets.add_candidate(project_id=PROJECT, asset_key="CHAR-cas",
                                category="character", origin="SYSTEM_AUTO")
    assets.confirm_candidate(revision_id=rev1.revision_id, approved_by="本人")
    assets.select_revision(revision_id=rev1.revision_id, selected_by="本人")
    rev2 = assets.add_candidate(project_id=PROJECT, asset_key="CHAR-cas",
                                category="character", origin="generated")
    assets.confirm_candidate(revision_id=rev2.revision_id, approved_by="本人")
    assets.select_revision(revision_id=rev2.revision_id, selected_by="本人")

    # 客户端拿着**旧基准 rev1** 去换回 ⇒ 库里已是 rev2 ⇒ 冲突
    with pytest.raises(assets.AssetError) as exc:
        assets.select_revision(revision_id=rev1.revision_id, selected_by="本人",
                               expected_revision=1)
    assert "selection_conflict" in str(exc.value)

    # 基准一致（rev2）⇒ 正常换回
    sel = assets.select_revision(revision_id=rev1.revision_id, selected_by="本人",
                                 expected_revision=2)
    assert sel.is_active and sel.revision_id == rev1.revision_id
