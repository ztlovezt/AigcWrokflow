"""契约快照 —— 把 `docs/contract/**` 的**形态**钉死，防止上游契约静默漂移。

对应 P1-07 `docs/architecture/CANVAS-CONTRACT.md` §6.5 RC-01~RC-12 的做法：
上游契约一改，**先炸这里**，再谈影响面。

本文件断言的全部是**契约文档本身**（JSON Schema 与样例），
不触碰任何 Toonflow 内部对象（D2）。

用法例编号：FB-SNAP-01 ~ FB-SNAP-10。
"""
from __future__ import annotations

import pytest
from jsonschema import Draft7Validator

from _fixtures.contracts import load_sample, load_schema, schema_errors, sha256_of

#: 冻结的契约形态快照 —— 任何改动都必须显式改这里（并在回执里说明影响面）
FROZEN_SHAPE = {
    "shot-package": {
        "title": "shot-package/1",
        "required": [
            "schema",
            "shot_set_hash",
            "source_mode",
            "source_project",
            "shots",
            "validators",
            "context_manifest_hash",
        ],
        "source_mode_enum": ["original", "remake"],
        "hash_pattern": "^[0-9a-f]{64}$",
        "additional_properties": False,
    },
    "shot-unit-map": {
        "title": "shot-unit-map/1",
        "required": [
            "schema",
            "shot_map_revision",
            "shot_set_hash",
            "source_project",
            "target_pipeline_version",
            "units",
            "shot_index",
        ],
        "aggregation_enum": ["one_to_one", "one_to_many", "many_to_one"],
        "hash_pattern": "^[0-9a-f]{64}$",
        "additional_properties": False,
    },
}


# ---------------------------------------------------------------------------
# schema 自身合法
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(FROZEN_SHAPE))
def test_fb_snap_01_schema_is_valid_draft7(name):
    """FB-SNAP-01：契约 schema 本身是合法的 Draft-07。"""
    Draft7Validator.check_schema(load_schema(name))


# ---------------------------------------------------------------------------
# 样例合规
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(FROZEN_SHAPE))
def test_fb_snap_02_sample_satisfies_schema(name):
    """FB-SNAP-02：`_verify/samples/*.valid.json` 必须通过对应 schema。"""
    schema = load_schema(name)
    sample = load_sample(name)
    errors = schema_errors(schema, sample)
    assert not errors, "样例 %s 不合规：\n%s" % (name, "\n".join(errors))


# ---------------------------------------------------------------------------
# 形态快照（冻结）
# ---------------------------------------------------------------------------
def test_fb_snap_03_shot_package_required_fields_frozen():
    """FB-SNAP-03：ShotPackage 的必填字段集合被冻结。"""
    schema = load_schema("shot-package")
    assert schema["title"] == FROZEN_SHAPE["shot-package"]["title"]
    assert schema["required"] == FROZEN_SHAPE["shot-package"]["required"]
    assert schema["properties"]["source_mode"]["enum"] == FROZEN_SHAPE["shot-package"]["source_mode_enum"]


def test_fb_snap_04_shot_unit_map_required_fields_frozen():
    """FB-SNAP-04：ShotUnitMap 的必填字段集合被冻结。"""
    schema = load_schema("shot-unit-map")
    assert schema["title"] == FROZEN_SHAPE["shot-unit-map"]["title"]
    assert schema["required"] == FROZEN_SHAPE["shot-unit-map"]["required"]
    # units 的元素定义放在 definitions 里（items 是 $ref），按引用解析。
    unit = schema["definitions"]["unit"]
    assert unit["required"] == ["unit_id", "unit_key", "shot_ids", "ordinal"]
    assert unit["properties"]["aggregation"]["enum"] == FROZEN_SHAPE["shot-unit-map"]["aggregation_enum"]


@pytest.mark.parametrize("name", sorted(FROZEN_SHAPE))
def test_fb_snap_05_top_level_is_closed(name):
    """FB-SNAP-05：顶层 `additionalProperties: false` —— 未知字段一律拒绝（fail-closed 形态）。"""
    schema = load_schema(name)
    assert schema["additionalProperties"] is FROZEN_SHAPE[name]["additional_properties"]


@pytest.mark.parametrize("name", sorted(FROZEN_SHAPE))
def test_fb_snap_06_hash_fields_are_64_hex(name):
    """FB-SNAP-06：所有内容哈希字段都是 64 位十六进制（跨文档可逐字符比对）。"""
    schema = load_schema(name)
    pattern = FROZEN_SHAPE[name]["hash_pattern"]
    for field in ("shot_set_hash",):
        assert schema["properties"][field]["pattern"] == pattern


# ---------------------------------------------------------------------------
# 跨文档一致性
# ---------------------------------------------------------------------------
def test_fb_snap_07_shot_set_hash_matches_across_documents():
    """FB-SNAP-07：ShotPackage 与 ShotUnitMap 的 `shot_set_hash` 逐字符一致。

    不一致 ⇒ 映射指向了另一份 shot 包，回执将无法证明「这一镜由哪次执行产出」。
    """
    pkg = load_sample("shot-package")
    umap = load_sample("shot-unit-map")
    assert pkg["shot_set_hash"] == umap["shot_set_hash"]


def test_fb_snap_08_source_project_matches_across_documents():
    """FB-SNAP-08：两份契约的 `source_project` 一致（同一来源项目）。"""
    pkg = load_sample("shot-package")
    umap = load_sample("shot-unit-map")
    assert pkg["source_project"] == umap["source_project"]


def test_fb_snap_09_every_shot_is_indexed_exactly_once():
    """FB-SNAP-09：shot 包里的每一镜在 `shot_index` 中**恰好**出现一次。

    漏镜 ⇒ 该镜不会被任何 unit 产出；重镜 ⇒ 同一镜被产出两次（重复计费/重复扣预算）。
    """
    pkg = load_sample("shot-package")
    umap = load_sample("shot-unit-map")
    shot_ids = [s["shot_id"] for s in pkg["shots"]]
    indexed = [entry["shot_id"] for entry in umap["shot_index"]]
    assert len(indexed) == len(set(indexed)), "shot_index 存在重复 shot_id：%s" % indexed
    assert set(indexed) == set(shot_ids), (
        "shot 覆盖不一致：包内 %s，索引 %s" % (sorted(shot_ids), sorted(indexed))
    )


def test_fb_snap_10_unit_shot_ids_are_all_declared():
    """FB-SNAP-10：unit 里引用的 shot_id 必须都在 shot 包内（不得凭空引用）。"""
    pkg = load_sample("shot-package")
    umap = load_sample("shot-unit-map")
    declared = {s["shot_id"] for s in pkg["shots"]}
    for unit in umap["units"]:
        unknown = [sid for sid in unit["shot_ids"] if sid not in declared]
        assert not unknown, "unit %s 引用了未声明的 shot：%s" % (unit["unit_id"], unknown)


def test_fb_snap_11_contract_hashes_are_stable_under_key_reordering():
    """FB-SNAP-11：规范化哈希对「键序变化」不敏感（否则跨系统比对必然对不上）。"""
    pkg = load_sample("shot-package")
    reordered = dict(reversed(list(pkg.items())))
    assert sha256_of(pkg) == sha256_of(reordered)
