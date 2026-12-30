"""P5-02 导演色卡（palettes）回归：schema / 冲突 / 注入 hash / 自定义导入。

用例编号：FB-P502-01 ~ FB-P502-10。
"""
from __future__ import annotations

import json

import pytest

from core.film_bridge import palettes


def test_fb_p502_01_catalog_loads_with_valid_cards():
    doc = palettes.load_catalog()
    assert doc["schema"] == "film/palette-catalog/1"
    ids = [c["id"] for c in doc["palettes"]]
    assert len(ids) == len(set(ids)), "色卡 id 必须唯一"
    for c in doc["palettes"]:
        assert c["license_ref"] == "L-SELF"
        assert c["source_category"] == "自撰"
        assert c["params"]["tone"]


def test_fb_p502_02_detect_conflicts_blackwhite_vs_color():
    conflicts = palettes.detect_conflicts(["noirContrast", "tealOrange"])
    assert conflicts, "黑白与彩色应互斥"
    assert any("黑白" in reason for _, _, reason in conflicts)


def test_fb_p502_03_detect_conflicts_natural_vs_styled():
    conflicts = palettes.detect_conflicts(["documentaryNatural", "nightBlue"])
    assert any("自然还原" in reason for _, _, reason in conflicts)


def test_fb_p502_04_detect_conflicts_cool_vs_warm():
    conflicts = palettes.detect_conflicts(["coolUrban", "warmRetro"])
    assert any("冷暖" in reason for _, _, reason in conflicts)


def test_fb_p502_05_no_conflict_for_compatible_cards():
    assert palettes.detect_conflicts(["tealOrange", "nightBlue"]) == []


def test_fb_p502_06_unknown_palette_id_fails_closed():
    with pytest.raises(palettes.PaletteError) as exc:
        palettes.detect_conflicts(["nonexistentCard"])
    assert exc.value.reason_code == "palette_unknown"


def test_fb_p502_07_attach_manifest_writes_version_and_recompute_hash():
    manifest = {"stage_constraints": {}}
    new = palettes.attach_palettes_to_manifest(manifest, ["tealOrange"])
    assert new["palettes"]["selected"][0]["id"] == "tealOrange"
    assert new["palettes"]["selected"][0]["version"] == "1.0.0"
    assert new["palettes"]["selected"][0]["license_ref"] == "L-SELF"
    assert new["context_manifest_hash"] != manifest.get("context_manifest_hash")
    # 原对象不被改写（只增不改语义）
    assert "palettes" not in manifest


def test_fb_p502_08_attach_manifest_conflict_fails_closed():
    with pytest.raises(palettes.PaletteError) as exc:
        palettes.attach_palettes_to_manifest({}, ["noirContrast", "tealOrange"])
    assert exc.value.reason_code == "palette_conflict"


def test_fb_p502_09_payload_contains_version_and_hash_deterministic():
    p1 = palettes.build_palette_payload(["tealOrange"])
    p2 = palettes.build_palette_payload(["tealOrange"])
    assert p1["palettes"][0]["version"] == "1.0.0"
    assert p1["payload_hash"] == p2["payload_hash"], "同输入必得同 hash（重放一致）"
    p3 = palettes.build_palette_payload(["nightBlue"])
    assert p3["payload_hash"] != p1["payload_hash"]


def test_fb_p502_10_import_palette_parse_only_and_isolation():
    # 合法自定义卡：只解析不执行
    card = palettes.import_palette(json.dumps({
        "id": "myCustom", "name": "自定义卡",
        "params": {"tone": "t", "contrast": "c", "temperature": "tp",
                   "saturation": "s", "grain": "g", "mood": "m"}}))
    assert card["id"] == "myCustom" and card["version"] == "1.0.0"
    # 非法 JSON ⇒ 隔离（不执行）
    with pytest.raises(palettes.PaletteError) as exc:
        palettes.import_palette("{not json")
    assert exc.value.reason_code == "import_invalid"
    # 与内置同 id 未显式 override ⇒ 拒绝
    with pytest.raises(palettes.PaletteError) as exc:
        palettes.import_palette(json.dumps({
            "id": "tealOrange", "name": "x",
            "params": {"tone": "t", "contrast": "c", "temperature": "tp",
                       "saturation": "s", "grain": "g", "mood": "m"}}))
    assert exc.value.reason_code == "import_conflict"
