"""P4-04：白模预演与 ShotPackage 关联的平台侧回归。

对应实现：
* `core/film_bridge/previz.py` —— 预演清单构建 / 关键帧导出；
* `core/film_bridge/previz_api.py` —— HTTP 出口；
* `core/film_bridge/receipts.py` —— 预演分型规则（**预演不冒充成片**）。

验收口径（主计划 §4.5 P4-04 + Q5）：**至少两个机位关键帧可导出；产物带 hash
并关联 ShotPackage；素材许可完整；预演不冒充成片；GPU 降级路径明确（允许降级）**。

用例编号：FB-P404-01 ~ FB-P404-08。
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib

import pytest
from django.test import Client

from _fixtures.contracts import load_sample
from core.film_bridge import previz, receipts


@pytest.fixture()
def client():
    return Client()


@pytest.fixture()
def shot_package() -> dict:
    return copy.deepcopy(load_sample("shot-package"))


# ---------------------------------------------------------------------------
# FB-P404-01 ~ 03：清单构建（≥2 机位 / hash / 关联 ShotPackage）
# ---------------------------------------------------------------------------
def test_fb_p404_01_every_shot_has_at_least_two_positions(shot_package):
    """每镜 ≥2 个机位关键帧（预演硬要求）。"""
    manifest = previz.build_previz_manifest(shot_package)
    for shot in shot_package["shots"]:
        assert manifest["positions_per_shot"][shot["shot_id"]] >= 2
    assert manifest["keyframe_count"] >= 2 * len(shot_package["shots"])


def test_fb_p404_02_keyframes_carry_content_hash(shot_package):
    """每个关键帧带**按规格实算**的内容哈希（可复算，不伪造）。"""
    manifest = previz.build_previz_manifest(shot_package)
    for frame in manifest["keyframes"]:
        body = {k: v for k, v in frame.items() if k != "keyframe_sha256"}
        expect = hashlib.sha256(
            json.dumps(body, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest()
        assert frame["keyframe_sha256"] == expect
    # 清单自身哈希同样可复算
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    expect = hashlib.sha256(
        json.dumps(body, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()
    assert manifest["manifest_sha256"] == expect


def test_fb_p404_03_manifest_links_shotpackage(shot_package):
    """清单挂 `shot_set_hash` 与全部 `shot_id`（**关联 ShotPackage**）。"""
    manifest = previz.build_previz_manifest(shot_package)
    assert manifest["shot_set_hash"] == shot_package["shot_set_hash"]
    assert manifest["shot_ids"] == [s["shot_id"] for s in shot_package["shots"]]
    assert manifest["shot_count"] == len(shot_package["shots"])


# ---------------------------------------------------------------------------
# FB-P404-04 ~ 05：导出（可落盘、可核对）
# ---------------------------------------------------------------------------
def test_fb_p404_04_export_writes_keyframes_with_hash(shot_package, tmp_path):
    """导出：每帧一个 JSON，回执的 sha256 与文件内容一致。"""
    manifest = previz.build_previz_manifest(shot_package)
    index = previz.export_previz_keyframes(manifest, tmp_path)
    assert len(index["files"]) == manifest["keyframe_count"]
    for entry in index["files"]:
        path = pathlib.Path(entry["path"])
        assert path.is_file()
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        assert actual == entry["sha256"]
    assert (tmp_path / "previz_index.json").is_file()


def test_fb_p404_05_camera_intent_comes_from_prompt_ir(shot_package):
    """机位的「镜头语言」取自 shot 的 prompt_ir.camera 段（不篡改原文）。"""
    manifest = previz.build_previz_manifest(shot_package)
    camera_text = next(
        seg["text"] for seg in shot_package["shots"][0]["prompt_ir"]["segments"]
        if seg["role"] == "camera")
    for frame in manifest["keyframes"]:
        if frame["shot_id"] == shot_package["shots"][0]["shot_id"]:
            assert frame["camera_intent"] == camera_text


# ---------------------------------------------------------------------------
# FB-P404-06 ~ 07：不冒充成片 + 许可完整
# ---------------------------------------------------------------------------
def test_fb_p404_06_previz_is_preview_never_final(shot_package):
    """预演产物经 P4-07 分型 = **Preview**（不得冒充成片）。"""
    manifest = previz.build_previz_manifest(shot_package)
    assert manifest["output_kind"] == "preview"
    assert receipts.classify_artifact_kind(
        artifact_type="previz_keyframe", node_key="previz") == receipts.KIND_PREVIEW
    assert receipts.classify_artifact_kind(
        artifact_type="previz_manifest", node_key="previz") == receipts.KIND_PREVIEW


def test_fb_p404_07_license_block_complete(shot_package):
    """素材许可块完整（引擎 MIT / 人形动画 CC0 / 几何 L-SELF，均带证据）。"""
    manifest = previz.build_previz_manifest(shot_package)
    license_block = manifest["license"]
    assert license_block["scene_engine"]["license"] == "MIT"
    assert "CC0" in license_block["character_animation"]["license"]
    assert license_block["geometry"]["license"].startswith("L-SELF")
    for entry in license_block.values():
        assert entry.get("evidence"), "许可条目必须带证据出处"


# ---------------------------------------------------------------------------
# FB-P404-08：GPU 降级路径（Q5 允许降级，显式不伪造）
# ---------------------------------------------------------------------------
def test_fb_p404_08_render_request_degrades_explicitly(shot_package):
    """请求渲染但平台无渲染器 ⇒ `degraded_specs_only`（**不伪造渲染产物**）。"""
    manifest = previz.build_previz_manifest(shot_package, render=True)
    assert manifest["render_status"] == "degraded_specs_only"
    assert "不伪造渲染产物" in manifest["render_note"]
    # 降级不等于缺内容：关键帧规格仍然完整
    assert manifest["keyframe_count"] >= 2 * manifest["shot_count"]


# ---------------------------------------------------------------------------
# HTTP 出口 + fail-closed
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p404_09_http_build_and_fail_closed(client, shot_package):
    """HTTP：构建 201；缺 shot_package ⇒ 400；空 shots ⇒ 400。"""
    resp = client.post("/api/film-bridge/previz/build",
                       data=json.dumps({"shot_package": shot_package}),
                       content_type="application/json")
    assert resp.status_code == 201
    assert resp.json()["output_kind"] == "preview"

    resp = client.post("/api/film-bridge/previz/build",
                       data=json.dumps({}), content_type="application/json")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "shot_package_missing"

    broken = copy.deepcopy(shot_package)
    broken["shots"] = []
    resp = client.post("/api/film-bridge/previz/build",
                       data=json.dumps({"shot_package": broken}),
                       content_type="application/json")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "shot_package_empty"
