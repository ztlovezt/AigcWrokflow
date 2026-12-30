"""P5-09 · 上游媒体/资产工作区映射（平台侧权威，上游只读）。

验收口径：
* 与 P5-00-A 共用同一资产事实（`collect_asset_context` 的 included/excluded 原样一致）；
* 哈希口径一致（文件真实 sha256 == `content_sha256`）；
* 冲突平台侧为准（路径/哈希/版本冲突时只采用平台值，仅记录冲突）；
* 上游不得反写覆盖（上游条目不改库、不改文件、不把未确认资产带进消费集）。
"""
from __future__ import annotations

import hashlib

import pytest

from core.film_bridge import asset_context, assets, workspace_mapping


def _seed_asset(root, project_id="proj-000000000001", name="asset_a", content=b"alpha"):
    file_path = root / "media" / (name + ".bin")
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(content)
    identity = assets.get_or_create_identity(
        project_id=project_id, asset_key=name, category="character")
    candidate = assets.add_candidate(
        project_id=project_id,
        asset_key=name,
        category="character",
        origin="user_import",
        content_sha256=hashlib.sha256(content).hexdigest(),
        path=str(file_path),
        width=64,
        height=64,
    )
    assets.confirm_candidate(revision_id=candidate.revision_id, approved_by="负责人")
    assets.select_revision(revision_id=candidate.revision_id, selected_by="负责人")
    return file_path, identity, candidate


@pytest.mark.django_db
def test_fb_p509_01_shares_p500a_facts(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    pid = "proj-000000000001"
    _seed_asset(tmp_path, pid)

    mapping = workspace_mapping.build_workspace_map(pid)
    included, excluded = asset_context.collect_asset_context(pid)
    assert len(mapping["entries"]) == len(included) == 1
    assert mapping["excluded"] == excluded
    assert mapping["authority"] == "platform"


@pytest.mark.django_db
def test_fb_p509_02_hash_matches_and_verified(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    pid = "proj-000000000001"
    file_path, _, candidate = _seed_asset(tmp_path, pid)

    entry = workspace_mapping.build_workspace_map(pid)["entries"][0]
    assert entry["status"] == "verified"
    assert entry["hash_matches"] is True
    assert entry["file_sha256"] == candidate.content_sha256
    assert entry["content_sha256"] == candidate.content_sha256
    assert entry["relative_path"] == "media/asset_a.bin"
    resolved = workspace_mapping.resolve_workspace_asset(pid, "asset_a")
    assert resolved["path"] == str(file_path.resolve())
    assert resolved["sha256"] == candidate.content_sha256


@pytest.mark.django_db
def test_fb_p509_03_conflicts_platform_wins_no_writeback(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    pid = "proj-000000000001"
    file_path, _, candidate = _seed_asset(tmp_path, pid)
    before_bytes = file_path.read_bytes()
    before_revisions = assets.AssetRevision.objects.count()
    before_selections = assets.AssetSelection.objects.count()

    upstream = [{
        "asset_key": "asset_a",
        "path": "C:/upstream/fake.png",
        "content_sha256": "0" * 64,
        "revision": 99,
    }]
    mapping = workspace_mapping.build_workspace_map(pid, upstream_entries=upstream)
    entry = mapping["entries"][0]
    assert entry["platform_path"] == str(file_path.resolve())
    assert entry["content_sha256"] == candidate.content_sha256
    assert entry["revision"] == candidate.revision
    kinds = {c["kind"] for c in mapping["conflicts"]}
    assert {"hash", "path", "revision"} <= kinds
    assert all(c["resolution"] == "platform_wins" for c in mapping["conflicts"])

    # 上游不得反写覆盖：库与文件均未变。
    assert assets.AssetRevision.objects.count() == before_revisions
    assert assets.AssetSelection.objects.count() == before_selections
    assert file_path.read_bytes() == before_bytes
    rev = assets.AssetRevision.objects.get(id=candidate.revision_id)
    assert rev.path == str(file_path)
    assert rev.content_sha256 == candidate.content_sha256


@pytest.mark.django_db
def test_fb_p509_04_upstream_only_asset_not_included(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    pid = "proj-000000000001"
    _seed_asset(tmp_path, pid)
    upstream = [{"asset_key": "upstream_only", "path": "C:/upstream/x.png"}]
    mapping = workspace_mapping.build_workspace_map(pid, upstream_entries=upstream)
    assert all(e["asset_key"] != "upstream_only" for e in mapping["entries"])
    conflict = next(c for c in mapping["conflicts"] if c["asset_key"] == "upstream_only")
    assert conflict["resolution"] == "rejected_unconfirmed"


@pytest.mark.django_db
def test_fb_p509_05_missing_and_hash_mismatch_fail_closed(tmp_path, settings):
    settings.WORKSPACE_ROOT = str(tmp_path)
    pid = "proj-000000000001"
    file_path, _, candidate = _seed_asset(tmp_path, pid)

    file_path.write_bytes(b"tampered")
    with pytest.raises(workspace_mapping.WorkspaceMappingError) as exc:
        workspace_mapping.resolve_workspace_asset(pid, "asset_a")
    assert exc.value.reason_code == "asset_hash_mismatch"

    file_path.unlink()
    with pytest.raises(workspace_mapping.WorkspaceMappingError) as exc2:
        workspace_mapping.resolve_workspace_asset(pid, "asset_a")
    assert exc2.value.reason_code == "asset_file_missing"

    with pytest.raises(workspace_mapping.WorkspaceMappingError) as exc3:
        workspace_mapping.resolve_workspace_asset(pid, "not_selected")
    assert exc3.value.reason_code == "asset_not_selected"


@pytest.mark.django_db
def test_fb_p509_06_api_readonly_and_conflict_errors(tmp_path, settings, client):
    settings.WORKSPACE_ROOT = str(tmp_path)
    pid = "proj-000000000001"
    _seed_asset(tmp_path, pid)
    response = client.get("/api/film-bridge/workspace/map", {"project_id": pid})
    assert response.status_code == 200
    body = response.json()
    assert body["authority"] == "platform"
    assert body["counts"]["verified"] == 1

    ok = client.get("/api/film-bridge/workspace/resolve", {
        "project_id": pid, "asset_key": "asset_a"})
    assert ok.status_code == 200
    assert ok.json()["authority"] == "platform"

    missing = client.get("/api/film-bridge/workspace/resolve", {
        "project_id": pid, "asset_key": "nope"})
    assert missing.status_code == 404
    assert missing.json()["reason_code"] == "asset_not_selected"
