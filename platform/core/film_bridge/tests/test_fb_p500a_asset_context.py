"""P5-00-A：ContextManifest 的**资产来源接线**（关闭 R-2 / P4-09「来源条目」缺口）。

对应实现：
* `core/film_bridge/asset_context.py` —— 资产条目收集 / 来源清单组装；
* `core/film_bridge/manifest.py` —— `ensure_entry_types`（六类占位的**唯一实现**）；
* `core/film_bridge/generation.py` —— 阶段链（S08/S09）接入资产条目与真实 payload；
* `core/film_bridge/orchestration.py` —— 原创链的来源清单（P4-09 来源条目）。

**完成判据**（P5 计划 §2 P5-00-A）：
1. 已选用资产以真实 identity/revision/hash 进入 manifest；
2. 未选用 pending 候选不进入消费集；
3. 可重放且 canary 不泄漏；
4. P4-09 的来源条目验收补齐。

用例编号：FB-P500A-01 ~ FB-P500A-12。
"""
from __future__ import annotations

import copy

import pytest

from core.film_bridge import asset_context, assets, generation, manifest as manifest_mod


PROJECT = "proj-p500a"
OTHER_PROJECT = "proj-p500a-other"


@pytest.fixture()
def db_setup(db):
    """造一个资产库：1 个已选用版本 + 1 个未选用 pending 候选 + 1 个被替代旧版。"""
    # CHAR-a：rev1（已确认 + 已选用）→ rev2（未确认的 pending 候选）
    rev1 = assets.add_candidate(project_id=PROJECT, asset_key="CHAR-a",
                                category="character", origin="SYSTEM_AUTO",
                                content_sha256="a" * 64)
    assets.confirm_candidate(revision_id=rev1.revision_id, approved_by="本人")
    assets.select_revision(revision_id=rev1.revision_id, selected_by="本人")
    assets.add_candidate(project_id=PROJECT, asset_key="CHAR-a", category="character",
                         origin="generated", content_sha256="b" * 64)

    # CHAR-b：rev1（已确认 + 已选用）→ rev2（已确认但**被替代**的旧版）
    brev1 = assets.add_candidate(project_id=PROJECT, asset_key="CHAR-b",
                                 category="character", origin="SYSTEM_AUTO",
                                 content_sha256="c" * 64)
    assets.confirm_candidate(revision_id=brev1.revision_id, approved_by="本人")
    assets.select_revision(revision_id=brev1.revision_id, selected_by="本人")
    brev2 = assets.add_candidate(project_id=PROJECT, asset_key="CHAR-b",
                                 category="character", origin="generated",
                                 content_sha256="d" * 64)
    assets.confirm_candidate(revision_id=brev2.revision_id, approved_by="本人")
    assets.select_revision(revision_id=brev2.revision_id, selected_by="本人")

    # 另一个项目的一条资产（隔离源）
    other = assets.add_candidate(project_id=OTHER_PROJECT, asset_key="CHAR-x",
                                 category="character", origin="SYSTEM_AUTO",
                                 content_sha256="e" * 64)
    assets.confirm_candidate(revision_id=other.revision_id, approved_by="本人")
    assets.select_revision(revision_id=other.revision_id, selected_by="本人")
    return {"rev1": rev1, "brev1": brev1, "brev2": brev2}


# ---------------------------------------------------------------------------
# ① 已选用资产进入 manifest
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p500a_01_selected_asset_enters_included(db_setup):
    """**已选用**资产进 `included`，带真实 identity / revision / hash。"""
    included, excluded = asset_context.collect_asset_context(PROJECT)
    ids = {e["entry_id"] for e in included}
    assert "asset:CHAR-a@rev1" in ids
    assert "asset:CHAR-b@rev2" in ids

    entry = next(e for e in included if e["entry_id"] == "asset:CHAR-a@rev1")
    assert entry["entry_type"] == "asset"
    assert entry["version"] == "1"
    assert entry["body_hash"] == "a" * 64          # 真实内容哈希
    ref = entry["source_ref"]
    assert ref["asset_key"] == "CHAR-a"
    assert ref["category"] == "character"
    assert ref["content_sha256"] == "a" * 64
    assert ref["approval"] == "human_confirmed"
    assert ref["locked"] is True


@pytest.mark.django_db
def test_fb_p500a_02_pending_candidate_not_in_consumption_set(db_setup):
    """**未选用的 pending 候选不进消费集**（D10）：只在 `excluded`。"""
    included, excluded = asset_context.collect_asset_context(PROJECT)
    inc_ids = {e["entry_id"] for e in included}
    exc_ids = {e["entry_id"] for e in excluded}
    assert "asset:CHAR-a@rev2" not in inc_ids      # pending 候选不在 included
    # pending 版本以 asset-rev:<id> 形式登记为排除项
    pending = next(e for e in excluded
                   if e["source_ref"]["asset_key"] == "CHAR-a"
                   and e["source_ref"]["approval"] == "pending")
    assert pending["exclusion_reason"] == "draft_unlocked"
    assert pending["entry_id"] in exc_ids


@pytest.mark.django_db
def test_fb_p500a_03_superseded_revision_is_stale(db_setup):
    """被替代的旧版本 ⇒ `stale_revision`（可审计）。"""
    included, excluded = asset_context.collect_asset_context(PROJECT)
    # CHAR-b 的 rev1 曾被选用，rev2 替换它 ⇒ rev1 是旧版本
    stale = next(e for e in excluded
                 if e["source_ref"]["asset_key"] == "CHAR-b"
                 and e["source_ref"]["revision_id"] == db_setup["brev1"].revision_id)
    assert stale["exclusion_reason"] == "stale_revision"


@pytest.mark.django_db
def test_fb_p500a_04_other_project_is_excluded(db_setup):
    """其他项目的资产 ⇒ `other_project`（隔离源，可审计）。"""
    included, excluded = asset_context.collect_asset_context(PROJECT)
    other = next(e for e in excluded
                 if e["source_ref"]["project_id"] == OTHER_PROJECT)
    assert other["exclusion_reason"] == "other_project"
    assert "asset:CHAR-x@rev1" not in {e["entry_id"] for e in included}


@pytest.mark.django_db
def test_fb_p500a_05_entries_carry_no_body_text(db_setup):
    """条目**不带正文**（无 prompt 全文、无图片字节）⇒ 不会经 manifest 泄漏。"""
    included, excluded = asset_context.collect_asset_context(PROJECT)
    for entry in included + excluded:
        text = repr(entry)
        assert "prompt" not in text
        assert "base64" not in text


# ---------------------------------------------------------------------------
# ② 清单本身：六类齐备 / 可重放 / 契约通过
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p500a_06_source_manifest_passes_contract(db_setup):
    """来源清单**通过 P2-03 的全部 C1–C11 校验**（fail-closed 不降级）。"""
    manifest = asset_context.build_source_manifest(
        project_id=PROJECT, shot_set_hash="f" * 64,
        source_document={"sha256": "e" * 64, "version": "1"})
    assert manifest_mod.verify_manifest(manifest, strict=True) == []
    types = {e["entry_type"] for e in manifest["included"]}
    assert {"document", "asset"} <= types
    # 其余四类是**事实声明条目**（status=not_used），不是伪造内容
    not_used = {e["entry_type"] for e in manifest["included"]
                if e.get("status") == "not_used"}
    assert not_used == {"canvas", "skill", "knowledge", "tool_result"}


@pytest.mark.django_db
def test_fb_p500a_07_manifest_is_replayable(db_setup):
    """**可重放**：同一状态两次构建 ⇒ 同一 `context_manifest_hash`。"""
    first = asset_context.build_source_manifest(
        project_id=PROJECT, shot_set_hash="f" * 64,
        source_document={"sha256": "e" * 64})
    second = asset_context.build_source_manifest(
        project_id=PROJECT, shot_set_hash="f" * 64,
        source_document={"sha256": "e" * 64})
    assert first["context_manifest_hash"] == second["context_manifest_hash"]
    assert first["included_hash"] == second["included_hash"]
    assert first["excluded_hash"] == second["excluded_hash"]


@pytest.mark.django_db
def test_fb_p500a_08_canary_not_leaked(db_setup):
    """**canary 不泄漏**：排除项的哨兵/哈希不得出现在真实 payload 里。"""
    manifest = asset_context.build_source_manifest(
        project_id=PROJECT, shot_set_hash="f" * 64,
        source_document={"sha256": "e" * 64})
    payload = {"stage": "S09", "context": {
        "asset_bindings": asset_context.asset_bindings_for_payload(PROJECT)}}
    hits = manifest_mod.scan_canary(payload, manifest["excluded"])
    assert hits == []


@pytest.mark.django_db
def test_fb_p500a_09_source_manifest_rejects_missing_hash(db_setup):
    """来源文档缺 sha256 ⇒ fail-closed（无锚点不进清单）。"""
    with pytest.raises(asset_context.AssetContextError) as exc:
        asset_context.build_source_manifest(
            project_id=PROJECT, shot_set_hash="f" * 64,
            source_document={"version": "1"})
    assert exc.value.reason_code == "source_document_hash_missing"


# ---------------------------------------------------------------------------
# ③ 真实 payload 接线
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p500a_10_payload_carries_selected_assets_only(db_setup):
    """真实 payload 只带**已选用**资产（未选用的候选不进）。"""
    bindings = asset_context.asset_bindings_for_payload(PROJECT)
    keys = {(b["asset_key"], b["revision"]) for b in bindings}
    assert ("CHAR-a", 1) in keys
    assert ("CHAR-b", 2) in keys
    assert ("CHAR-a", 2) not in keys      # pending 候选不在
    for b in bindings:
        assert "prompt" not in b
        assert b["content_sha256"]


# ---------------------------------------------------------------------------
# ④ 阶段链接线
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p500a_11_stage_chain_includes_asset_entries(db_setup):
    """阶段链在 S08/S09 把资产接进 `included`（其它阶段不接）。"""
    inc89, _ = generation.collect_locked_context(PROJECT, upstream=["S07"],
                                                  stage_id="S09")
    assert any(e["entry_type"] == "asset" for e in inc89)
    inc05, _ = generation.collect_locked_context(PROJECT, upstream=["S04"],
                                                  stage_id="S05")
    assert not any(e["entry_type"] == "asset" for e in inc05)


@pytest.mark.django_db
def test_fb_p500a_12_stage_manifest_asset_type_not_placeholder(db_setup):
    """阶段清单里 `asset` 类是**真实条目**，不再是 `not_used` 占位。"""
    included, excluded = generation.collect_locked_context(
        PROJECT, upstream=["S07"], stage_id="S09")
    manifest, manifest_hash = generation.build_stage_manifest(
        project_id=PROJECT, stage_id="S09", payload_hash="1" * 64,
        included=included, excluded=excluded, provider_request={"stage": "S09"})
    asset_entries = [e for e in manifest["included"] if e["entry_type"] == "asset"]
    assert asset_entries
    assert all(e.get("status") != "not_used" for e in asset_entries)
    assert not any(e["entry_id"] == "asset-none" for e in manifest["included"])
    assert manifest_mod.verify_manifest(manifest, strict=True) == []
    assert manifest_hash == manifest["context_manifest_hash"]
