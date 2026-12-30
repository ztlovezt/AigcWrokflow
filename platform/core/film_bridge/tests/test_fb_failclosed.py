"""fail-closed —— 缺必填、哈希不符、canary 泄漏，必须**被拒绝**。

这一类是当前**唯一已经能真跑**的负向类别：ContextManifest 契约层已落地
（`docs/contract/_verify/context_manifest.py`），校验函数 `verify_manifest(strict=True)`
本身就是 fail-closed 实现（返回问题列表 = 非空即拒绝）。

平台侧的负向（缺 unit / 缺 binding / 缺批准、重复提交、并发锁稿）在
`test_fb_negative_matrix.py` 里，等 P2-04~P2-07 落地后自动激活。

判定口径（任务书硬约束）：
**「返回了错误码」不算拒绝** —— 必须是「校验不通过」这一事实本身。
本文件因此直接断言 `verify_manifest()` 返回**非空问题列表**，
并逐条断言问题落到了预期的检查项编号（C2/C4/C5/C6/C7/C9/C10）。

用法例编号：FB-FAIL-01 ~ FB-FAIL-12。
"""
from __future__ import annotations

import pytest

from _fixtures.contracts import contract_context_manifest
from _fixtures.manifest import valid_excluded, valid_included, valid_manifest, valid_request


@pytest.fixture(scope="module")
def cm():
    """契约层模块（只读调用）。"""
    return contract_context_manifest()


@pytest.fixture()
def good(cm):
    """一份通过全部校验的清单（作为破坏的基线）。"""
    manifest = valid_manifest(cm)
    assert cm.verify_manifest(manifest, strict=True) == [], "基线清单本应通过校验"
    return manifest


# ---------------------------------------------------------------------------
# 正向基线
# ---------------------------------------------------------------------------
def test_fb_fail_00_baseline_manifest_passes(cm, good):
    """FB-FAIL-00：基线清单必须全绿 —— 否则下面的负向断言没有意义。"""
    assert cm.verify_manifest(good, strict=True) == []


# ---------------------------------------------------------------------------
# 缺必填
# ---------------------------------------------------------------------------
def test_fb_fail_01_missing_included_field_is_rejected(cm, good):
    """FB-FAIL-01：included 缺必填字段 → C2 拒绝（不得默认值兜底）。"""
    good["included"][0].pop("version")
    problems = cm.verify_manifest(good, strict=True)
    assert problems, "缺 version 的 included 条目竟然通过了校验"
    assert any(p.startswith("C2") for p in problems), problems


def test_fb_fail_02_missing_excluded_field_is_rejected(cm, good):
    """FB-FAIL-02：excluded 缺必填字段 → C3 拒绝。"""
    good["excluded"][0].pop("source_ref")
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C3") for p in problems), problems


def test_fb_fail_03_missing_entry_type_coverage_is_rejected(cm, good):
    """FB-FAIL-03：六类条目未覆盖齐 → C1 拒绝（strict 模式）。"""
    good["included"] = [e for e in good["included"] if e["entry_type"] != "knowledge"]
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C1") for p in problems), problems


# ---------------------------------------------------------------------------
# 错 hash
# ---------------------------------------------------------------------------
def test_fb_fail_04_included_hash_mismatch_is_rejected(cm, good):
    """FB-FAIL-04：included_hash 与重算不一致 → C7 拒绝。"""
    good["included_hash"] = "0" * 64
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C7") for p in problems), problems


def test_fb_fail_05_provider_request_hash_mismatch_is_rejected(cm, good):
    """FB-FAIL-05：provider 请求被改写但哈希没改 → C7 拒绝。

    这条对应「included 没变但请求体被改了」的漂移。
    """
    good["provider_request"]["prompt"] = "被偷偷改掉的提示词"
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C7") for p in problems), problems


def test_fb_fail_06_entry_content_hash_mismatch_is_rejected(cm, good):
    """FB-FAIL-06：单条 included 的 content_hash 与重算不一致 → C8 拒绝。"""
    good["included"][0]["content_hash"] = "1" * 64
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C8") for p in problems), problems


def test_fb_fail_07_cache_key_mismatch_is_rejected(cm, good):
    """FB-FAIL-07：cache_key 与重算不一致 → C7 拒绝（防止命中脏缓存）。"""
    good["cache_key"] = "2" * 64
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C7") for p in problems), problems


# ---------------------------------------------------------------------------
# 受控词表 / 重复 / 交集
# ---------------------------------------------------------------------------
def test_fb_fail_08_illegal_exclusion_reason_is_rejected(cm, good):
    """FB-FAIL-08：exclusion_reason 落在受控词表之外 → C4 拒绝。"""
    good["excluded"][0]["exclusion_reason"] = "随便写的理由"
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C4") for p in problems), problems


def test_fb_fail_09_duplicate_entry_id_is_rejected(cm, good):
    """FB-FAIL-09：included 内部 entry_id 重复 → C6 拒绝。"""
    good["included"].append(dict(good["included"][0]))
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C6") for p in problems), problems


def test_fb_fail_10_entry_in_both_included_and_excluded_is_rejected(cm, good):
    """FB-FAIL-10：同一 entry_id 既含又排除 → C5 拒绝。"""
    leaked = dict(good["included"][0])
    leaked["exclusion_reason"] = "out_of_scope"
    leaked["source_ref"] = "toonflow://project/proj-p1/canvas"
    good["excluded"].append(leaked)
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C5") for p in problems), problems


# ---------------------------------------------------------------------------
# 版本不可解析 / canary 泄漏
# ---------------------------------------------------------------------------
def test_fb_fail_11_placeholder_version_is_rejected(cm, good):
    """FB-FAIL-11：版本是占位符（`待填`/`TBD`/`—`）→ C9 拒绝。"""
    good["included"][0]["version"] = "待填"
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C9") for p in problems), problems


def test_fb_fail_12_canary_leak_into_included_is_rejected(cm, good):
    """FB-FAIL-12：canary 哨兵同时出现在 included → C10 拒绝。"""
    canary = next(e for e in good["excluded"] if e["exclusion_reason"] == "draft_unlocked")
    good["included"].append(dict(canary))
    problems = cm.verify_manifest(good, strict=True)
    assert problems and any(p.startswith("C10") for p in problems), problems


# ---------------------------------------------------------------------------
# canary 扫描（实际 payload）
# ---------------------------------------------------------------------------
def test_fb_fail_13_canary_scanner_detects_leak_in_payload(cm, good):
    """FB-FAIL-13：canary 哨兵出现在实际 payload → 扫描必须命中。

    对应 [R] L717：「实际 provider 请求和 Agent 工具响应也要纳入隔离验收」。
    """
    payload = dict(good["provider_request"])
    assert cm.scan_canary(payload, good["excluded"]) == [], "干净 payload 不该命中"
    payload["prompt"] = payload["prompt"] + " CANARY-DRAFT-9c1e"
    hits = cm.scan_canary(payload, good["excluded"])
    assert hits, "canary 泄漏未被发现"
    assert hits[0]["entry_id"] == "doc:brief-draft@0.9.0"


def test_fb_fail_14_canary_scanner_detects_hash_only_leak(cm, good):
    """FB-FAIL-14：哨兵文本被换掉但内容哈希还在 → 仍必须命中（两个都要搜）。"""
    payload = {"some_field": next(e for e in good["excluded"] if "marker" in e)["content_hash"]}
    hits = cm.scan_canary(payload, good["excluded"])
    assert hits, "只留哈希的泄漏未被发现"
