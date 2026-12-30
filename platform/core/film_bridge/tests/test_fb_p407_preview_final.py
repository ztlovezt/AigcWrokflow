"""P4-07：Preview/Final 分型（D11）的平台侧回归。

对应实现：`core/film_bridge/receipts.py`
* `classify_artifact_kind` —— 产物分型（证据驱动，fail-closed）；
* `shot_receipt_kind` / `production_receipt_kind` —— 回执分型（派生自既有证据）；
* `require_final` —— **Preview 不冒充 Final** 的执行点；
* `aggregate_status` —— R8 不可用 ⇒ `BLOCKED_R8`（P2-07 已落地，此处补分型联动）。

验收口径（主计划 §4.5 P4-07）：**Preview 不冒充 Final；R8 不可用时
`aggregate_status=BLOCKED_R8`**。

用例编号：FB-P407-01 ~ FB-P407-08。
"""
from __future__ import annotations

import pytest

from core.film_bridge import receipts


# ---------------------------------------------------------------------------
# FB-P407-01 ~ 03：产物分型（证据驱动，fail-closed）
# ---------------------------------------------------------------------------
def test_fb_p407_01_r5_sample_is_preview():
    """R5 的样片是 **Preview**（本地 768p，不是交付物）。"""
    assert receipts.classify_artifact_kind(
        artifact_type="sample_video", node_key="R5") == receipts.KIND_PREVIEW
    assert receipts.classify_artifact_kind(
        artifact_type="sample_qa", node_key="R5") == receipts.KIND_PREVIEW


def test_fb_p407_02_r8_final_artifacts_are_final():
    """R8 的成片 / 拼回回执是 **Final**（2K 拼回成功才产生）。"""
    assert receipts.classify_artifact_kind(
        artifact_type="final_video", node_key="R8") == receipts.KIND_FINAL
    assert receipts.classify_artifact_kind(
        artifact_type="assembly_receipt", node_key="R8") == receipts.KIND_FINAL


def test_fb_p407_03_unknown_artifact_is_rejected():
    """未登记的 (node, type) ⇒ **拒绝** —— 不得默认归类（fail-closed）。"""
    with pytest.raises(receipts.PreviewNotFinal):
        receipts.classify_artifact_kind(artifact_type="mystery", node_key="R9")
    with pytest.raises(receipts.PreviewNotFinal):
        receipts.classify_artifact_kind(artifact_type="sample_video", node_key="R8")


# ---------------------------------------------------------------------------
# FB-P407-04 ~ 05：回执分型（派生自既有证据，不新增事实）
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p407_04_shot_receipt_kind_follows_release():
    """逐 Unit 回执：**有 `release` ⇒ Final，否则 ⇒ Preview**。

    `release` 只有 R8 成功才追加（P2-07 既有语义）——分型是它的直接推论。
    """
    from _fixtures.domain import make_attempt, make_run

    run = make_run(pipeline_key="original.h3.local_to_api.v1")
    attempt = make_attempt(run, node_key="R5")
    base = dict(shot_set_hash="3f" * 32, generation_unit_id="unit-a",
                shot_ids=["shot-0001"], shot_map_revision="rev-1",
                attempt=attempt, artifact_hashes=["e" * 64])

    preview = receipts.build_shot_execution_receipt(**base)
    assert receipts.shot_receipt_kind(preview) == receipts.KIND_PREVIEW
    assert preview.as_dict()["output_kind"] == receipts.KIND_PREVIEW

    final = receipts.build_shot_execution_receipt(
        **base, release={"artifact_hash": "f" * 64, "approval": "n6"})
    assert receipts.shot_receipt_kind(final) == receipts.KIND_FINAL
    assert final.as_dict()["output_kind"] == receipts.KIND_FINAL


def test_fb_p407_05_production_receipt_kind_follows_aggregate():
    """整包回执：**`SUCCEEDED` ⇒ Final；其余一切状态 ⇒ Preview**。

    含 `BLOCKED_R8` —— R8 不可用时**是 Preview + BLOCKED_R8**，
    既不是 Final，也不是 FAILED。
    """
    def _receipt(status):
        return receipts.ProductionReceipt(
            shot_set_hash="3f" * 32, t5_run_id=1,
            items=[{"status": "succeeded"}],
            aggregate_status=status, receipt_revision=1)

    assert receipts.production_receipt_kind(
        _receipt("SUCCEEDED")) == receipts.KIND_FINAL
    for status in ("IN_PROGRESS", "PARTIAL", "FAILED", "BLOCKED_R8"):
        assert receipts.production_receipt_kind(
            _receipt(status)) == receipts.KIND_PREVIEW, status
    # 序列化形态里也能读到分型
    assert _receipt("BLOCKED_R8").as_dict()["output_kind"] == receipts.KIND_PREVIEW


# ---------------------------------------------------------------------------
# FB-P407-06 ~ 08：Preview 不冒充 Final（执行点）
# ---------------------------------------------------------------------------
def test_fb_p407_06_require_final_rejects_preview():
    """要 Final 但拿到 Preview ⇒ 抛 `PreviewNotFinal`（带当前聚合状态）。"""
    preview = receipts.ProductionReceipt(
        shot_set_hash="3f" * 32, t5_run_id=1,
        items=[{"status": "succeeded"}],
        aggregate_status="IN_PROGRESS", receipt_revision=1)
    with pytest.raises(receipts.PreviewNotFinal) as exc:
        receipts.require_final(preview)
    assert "IN_PROGRESS" in str(exc.value)


def test_fb_p407_07_require_final_rejects_blocked_r8():
    """`BLOCKED_R8` 也是 Preview —— 同样不得当 Final 交付。"""
    blocked = receipts.ProductionReceipt(
        shot_set_hash="3f" * 32, t5_run_id=1,
        items=[{"status": "succeeded"}],
        aggregate_status="BLOCKED_R8", receipt_revision=1)
    with pytest.raises(receipts.PreviewNotFinal) as exc:
        receipts.require_final(blocked)
    assert "BLOCKED_R8" in str(exc.value)


def test_fb_p407_08_require_final_passes_succeeded():
    """`SUCCEEDED`（全单元成功 + R8 已到且可用）⇒ 放行。"""
    final = receipts.ProductionReceipt(
        shot_set_hash="3f" * 32, t5_run_id=1,
        items=[{"status": "succeeded"}],
        aggregate_status="SUCCEEDED", receipt_revision=1)
    assert receipts.require_final(final) is final
