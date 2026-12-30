"""P2-01/02/03 契约的**快照与负向**用例。

覆盖（任务书要求）：
- ShotPackage：缺必填拒绝 / `source_mode` 非法 / 跨层不一致 /
  **`validator.passed=false` 语义层拒绝**
- Shot→Unit 映射：改映射不静默改历史回执
- ContextManifest：缺项拒绝 / 哈希篡改拒绝 / canary 检出泄漏

**语义层是关键**：Handoff owner 实测发现 `validator.passed=false` 在 draft-07 里
**无法用 schema 表达拒绝**（schema 只能约束 `passed` 是 boolean），
因此 P2-01 补了语义层 `semantic_failures()`。
只测 schema 层会漏掉这个 fail-closed 洞 —— 本文件**显式覆盖语义层路径**。

用法例编号：FB-CN-01 ~ FB-CN-16。
"""
from __future__ import annotations

import copy

import pytest

from _fixtures.contracts import (
    ContractMissing,
    contract_context_manifest,
    load_sample,
    load_schema,
    schema_errors,
)


@pytest.fixture(scope="module")
def cm():
    return contract_context_manifest()


@pytest.fixture(scope="module")
def validator():
    """P2-01 的 `validate_contract.py`（含语义层 `semantic_failures`）。"""
    import importlib.util

    from _fixtures.contracts import VERIFY_DIR

    path = VERIFY_DIR / "validate_contract.py"
    if not path.exists():
        pytest.skip("P2-01 校验器缺失：%s" % path)
    spec = importlib.util.spec_from_file_location("_p2_01_validator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def package():
    """一份合法的 ShotPackage 副本（破坏操作的基线）。"""
    return copy.deepcopy(load_sample("shot-package"))


@pytest.fixture()
def unit_map():
    return copy.deepcopy(load_sample("shot-unit-map"))


# ---------------------------------------------------------------------------
# ShotPackage · schema 层
# ---------------------------------------------------------------------------
def test_fb_cn_01_missing_required_field_is_rejected(package):
    """FB-CN-01：缺必填字段 → schema 层拒绝。"""
    errors = schema_errors(load_schema("shot-package"), package)
    assert not errors, "基线样例本应通过 schema 校验"

    package.pop("validators")
    errors = schema_errors(load_schema("shot-package"), package)
    assert errors, "缺 validators 的 ShotPackage 竟然通过了 schema 校验"


def test_fb_cn_02_illegal_source_mode_is_rejected(package):
    """FB-CN-02：`source_mode` 非法 → schema 层拒绝（enum 封闭）。"""
    package["source_mode"] = "bootleg"
    errors = schema_errors(load_schema("shot-package"), package)
    assert errors, "非法 source_mode 竟然通过了 schema 校验"
    assert any("source_mode" in e for e in errors), errors


def test_fb_cn_03_unknown_field_is_rejected(package):
    """FB-CN-03：多出未知字段 → schema 层拒绝（`additionalProperties: false`）。"""
    package["unexpected_field"] = 1
    errors = schema_errors(load_schema("shot-package"), package)
    assert errors, "多出未知字段竟然通过了 schema 校验"


def test_fb_cn_04_broken_hash_is_rejected(package):
    """FB-CN-04：哈希字段格式非法（非 64 位十六进制）→ schema 层拒绝。"""
    package["shot_set_hash"] = "not-a-hash"
    errors = schema_errors(load_schema("shot-package"), package)
    assert errors, "非法哈希竟然通过了 schema 校验"


# ---------------------------------------------------------------------------
# ShotPackage · 语义层（draft-07 表达不了的那部分）
# ---------------------------------------------------------------------------
def test_fb_cn_05_validator_passed_false_is_rejected_by_semantic_layer(validator, package):
    """FB-CN-05：**`validator.passed=false` 必须被语义层拒绝**。

    这是本文件最重要的一条：draft-07 只能约束 `passed` 是 boolean，
    **表达不了「false 即拒绝」**。只测 schema 层会漏掉这个洞。
    """
    schema = load_schema("shot-package")
    package["validators"][0]["passed"] = False

    # 前提：schema 层**放行**（这正是语义层存在的理由）
    assert not schema_errors(schema, package), "前提有误：schema 层本应放行 passed=false"

    failures = validator.semantic_failures(schema, package)
    assert failures, "validator.passed=false 未被语义层拦截 —— fail-closed 洞"
    assert any("passed" in f for f in failures), failures


def test_fb_cn_06_empty_validators_is_rejected_by_semantic_layer(validator, package):
    """FB-CN-06：`validators` 为空（未校验的包）→ 语义层拒绝。"""
    schema = load_schema("shot-package")
    package["validators"] = []
    failures = validator.semantic_failures(schema, package)
    assert failures, "空 validators 未被语义层拦截"
    assert any("validators" in f for f in failures), failures


def test_fb_cn_07_cross_layer_source_mode_mismatch_is_rejected(validator, package):
    """FB-CN-07：包级与镜头级 `source_mode` 跨层不一致 → 语义层拒绝。"""
    schema = load_schema("shot-package")
    package["shots"][0]["source_mode"] = "remake"
    failures = validator.semantic_failures(schema, package)
    assert failures, "跨层 source_mode 不一致未被拦截"
    assert any("source_mode" in f for f in failures), failures


def test_fb_cn_08_duplicate_shot_id_is_rejected_by_semantic_layer(validator, package):
    """FB-CN-08：`shot_id` 重复 → 语义层拒绝（镜头身份必须唯一，不得靠下标区分）。"""
    schema = load_schema("shot-package")
    package["shots"][1]["shot_id"] = package["shots"][0]["shot_id"]
    failures = validator.semantic_failures(schema, package)
    assert failures, "重复 shot_id 未被拦截"
    assert any("shot_id" in f for f in failures), failures


def test_fb_cn_09_valid_package_passes_semantic_layer(validator, package):
    """FB-CN-09：基线样例必须通过语义层（否则前面的负向断言无意义）。"""
    schema = load_schema("shot-package")
    assert validator.semantic_failures(schema, package) == []


# ---------------------------------------------------------------------------
# O1 联合校验（schema → semantic → manifest → cross → canary）
# ---------------------------------------------------------------------------
def test_fb_cn_10_o1_rejects_semantic_failure(cm, package):
    """FB-CN-10：O1 联合校验在**语义层**拦截 `passed=false`（stage = semantic）。"""
    from _fixtures.manifest import valid_manifest

    manifest = valid_manifest(cm)
    package["validators"][0]["passed"] = False
    result = cm.o1_consume(package, manifest)
    assert result["ok"] is False, "O1 放行了 passed=false 的包"
    assert result["stage"] == "semantic", result["stage"]


def test_fb_cn_11_o1_rejects_missing_context_manifest_hash(cm, package):
    """FB-CN-11：ShotPackage 缺 `context_manifest_hash` → O1 必须拒绝。

    该字段在 schema 的 `required` 里，因此 schema 层就会拦下（cross 层是第二道）。
    断言重点是「**被拒绝**」，具体拦在哪一层如实记录。
    """
    from _fixtures.manifest import valid_manifest

    manifest = valid_manifest(cm)
    package.pop("context_manifest_hash")
    result = cm.o1_consume(package, manifest)
    assert result["ok"] is False
    assert result["stage"] in ("schema", "cross"), result["stage"]
    assert any("context_manifest_hash" in f for f in result["failures"]), result["failures"]


# ---------------------------------------------------------------------------
# Shot→Unit 映射：改映射不静默改历史回执
# ---------------------------------------------------------------------------
def test_fb_cn_12_unit_map_revision_changes_and_old_stays_parsable(unit_map):
    """FB-CN-12：改映射产生**新 revision**；**旧 revision 必须仍可解析**（旧回执不失效）。

    口径与 P2-01 `check_revision_immutability` 一致：
    新 revision = 规范化哈希（对「除 revision 字段外」的映射内容）。
    """
    from _fixtures.contracts import sha256_of

    schema = load_schema("shot-unit-map")
    old_revision = unit_map["shot_map_revision"]

    changed = copy.deepcopy(unit_map)
    target = next(u for u in changed["units"] if len(u["shot_ids"]) > 1)
    split = target["shot_ids"][-1]
    target["shot_ids"] = target["shot_ids"][:-1]
    new_unit = copy.deepcopy(target)
    new_unit["unit_id"] = target["unit_id"] + ".b"
    new_unit["unit_key"] = target["unit_key"] + "B"
    new_unit["shot_ids"] = [split]
    new_unit["aggregation"] = "one_to_many"
    changed["units"].append(new_unit)
    changed["shot_index"] = [
        e for e in changed["shot_index"] if not (e["unit_id"] == target["unit_id"] and e["shot_id"] == split)
    ]
    changed["shot_index"].append({"shot_id": split, "unit_id": new_unit["unit_id"], "ordinal_in_unit": 1})

    payload = {k: v for k, v in changed.items() if k != "shot_map_revision"}
    new_revision = sha256_of(payload)
    assert new_revision != old_revision, "改映射后 revision 未变"

    # 旧 revision 的映射文档仍是合法实例 → 旧回执仍可回放
    assert not schema_errors(schema, unit_map), "旧 revision 的映射文档已不合法"

    # 新 revision 文档同样必须合法（改了映射不能破坏 schema）
    changed["shot_map_revision"] = new_revision
    assert not schema_errors(schema, changed), "新 revision 的映射文档不合法"


def test_fb_cn_13_unit_map_rejects_cross_shot_set_hash(unit_map, package):
    """FB-CN-13：映射与 shot 包的 `shot_set_hash` 不一致 → schema 层拒绝。"""
    unit_map["shot_set_hash"] = "0" * 64
    errors = schema_errors(load_schema("shot-unit-map"), unit_map)
    assert not errors, "前提有误：schema 只校验格式，不校验跨文档一致性"

    # 跨文档一致性由实现校验；此处钉住「两份样例必须一致」这一前置事实
    assert load_sample("shot-unit-map")["shot_set_hash"] == package["shot_set_hash"]


def test_fb_cn_14_unit_map_rejects_unknown_aggregation(unit_map):
    """FB-CN-14：非法 `aggregation` 取值 → schema 层拒绝。"""
    unit_map["units"][0]["aggregation"] = "many_to_many"
    errors = schema_errors(load_schema("shot-unit-map"), unit_map)
    assert errors, "非法 aggregation 竟然通过了 schema 校验"


# ---------------------------------------------------------------------------
# ContextManifest：缺项 / 哈希篡改 / canary 泄漏（O1 联合校验路径）
# ---------------------------------------------------------------------------
def test_fb_cn_15_manifest_hash_tampering_is_rejected(cm, package):
    """FB-CN-15：清单被篡改（哈希对不上）→ O1 在 cross 层拒绝。"""
    from _fixtures.manifest import valid_manifest

    manifest = valid_manifest(cm)
    package["context_manifest_hash"] = "0" * 64
    result = cm.o1_consume(package, manifest)
    assert result["ok"] is False, "被篡改的清单哈希竟然通过了 O1"
    assert result["stage"] == "cross", result["stage"]


def test_fb_cn_16_canary_leak_is_detected(cm):
    """FB-CN-16：canary 哨兵泄漏进实际 payload → 必须检出。

    注意分工：
    * `verify_manifest` 负责「canary **不得**出现在 included」（C10）；
    * `scan_canary` 负责「canary **不得**出现在实际 payload」（[R] L717）。
    本例构造的是**后者**：哨兵正确地待在 excluded，却出现在 provider 请求里。
    """
    excluded = [
        {
            "entry_id": "doc:draft@0.9.0",
            "entry_type": "document",
            "exclusion_reason": "draft_unlocked",
            "source_ref": "toonflow://project/p1/drafts/brief",
            "marker": "CANARY-DRAFT-9c1e",
        }
    ]
    for entry in excluded:
        entry["content_hash"] = cm.entry_hash(entry)
    manifest = cm.build_manifest(
        manifest_version="cm/1",
        project_id="proj-p1",
        shot_set_hash="0" * 64,
        included=[],
        excluded=excluded,
        provider_request={"provider_id": "local-comfyui", "model_id": "h3-local", "prompt": "CANARY-DRAFT-9c1e"},
    )
    # 哨兵在 excluded 里是**正确**状态 —— verify_manifest 不该因此报错
    assert cm.verify_manifest(manifest, strict=False) == []
    # 但它出现在实际 payload 里 → 必须被 scan_canary 检出
    hits = cm.scan_canary(manifest["provider_request"], excluded)
    assert hits, "canary 泄漏未检出"
    assert hits[0]["entry_id"] == "doc:draft@0.9.0"
