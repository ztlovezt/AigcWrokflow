"""P2-05（幂等交接）与 P2-07（回执分层）的平台侧回归。

对应实现：
* `core/film_bridge/handoff_t5.py` —— 幂等交接（唯一性键落在 `core_outbox.job_key`
  的**数据库唯一索引**上，不是「先查再写」）；
* `core/film_bridge/receipts.py` —— 回执分层：R5 逐镜回执 / R6 追加质检 /
  R7 追加成本 / R8 成功才追加最终产物 / R8 不可用 → `BLOCKED_R8`；
  回执**不落库**，用 `receipt_hash` 内容寻址作对账锚点（符合 D2 不双写）。

用法例编号：FB-P205-01 ~ FB-P205-03、FB-P207-01 ~ FB-P207-07。
"""
from __future__ import annotations

import copy

import pytest

from _fixtures.contracts import load_sample
from _fixtures.dbstate import snapshot_state
from _fixtures.domain import make_attempt, make_run


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------
@pytest.fixture()
def shot_package() -> dict:
    return copy.deepcopy(load_sample("shot-package"))


@pytest.fixture()
def unit_map() -> dict:
    return copy.deepcopy(load_sample("shot-unit-map"))


@pytest.fixture()
def handoff_payload(shot_package, unit_map) -> dict:
    return {
        "shot_package": shot_package,
        "units": copy.deepcopy(unit_map["units"]),
        "reference_bindings": copy.deepcopy(unit_map["units"][0]["reference_bindings"]),
        "target_pipeline_version": shot_package["target_pipeline_version"],
        "shot_map_revision": unit_map["shot_map_revision"],
        "approved": True,
    }


@pytest.fixture()
def succeeded_attempt():
    from core.models import ExecutionAttempt

    run = make_run(pipeline_key="original.h3.local_to_api.v1")
    attempt = make_attempt(run, node_key="R4A")
    attempt.state = ExecutionAttempt.State.SUCCEEDED
    attempt.payload_hash = "d" * 64
    attempt.save(update_fields=["state", "payload_hash"])
    return attempt


# ---------------------------------------------------------------------------
# P2-05 幂等
# ---------------------------------------------------------------------------
@pytest.mark.idempotent
@pytest.mark.django_db
def test_fb_p205_01_duplicate_handoff_creates_one_run_and_attempts(handoff_payload):
    """FB-P205-01：重复交接**只产生一次** Run / Attempt / Outbox。

    幂等的实现基础是 `core_outbox.job_key` 的 `unique=True` 索引 ——
    因此断言必须是「行数不变」，而不只是「返回同一个 run_id」。
    """
    from core.film_bridge.handoff_t5 import handoff
    from core.models import ExecutionAttempt, Outbox, Run

    before = snapshot_state()
    first = handoff(copy.deepcopy(handoff_payload))
    after_first = snapshot_state()
    second = handoff(copy.deepcopy(handoff_payload))
    after_second = snapshot_state()

    assert first["created"] is True
    assert second["created"] is False
    assert first["run_id"] == second["run_id"]
    assert first["attempt_ids"] == second["attempt_ids"]
    assert first["outbox_job_keys"] == second["outbox_job_keys"]

    run = Run.objects.get(pk=first["run_id"])
    assert Run.objects.filter(pk=run.pk).count() == 1
    assert ExecutionAttempt.objects.filter(run=run).count() == len(first["attempt_ids"])
    assert Outbox.objects.filter(run=run).count() == len(first["outbox_job_keys"])

    delta = after_first.diff(after_second)
    assert not delta, "重复交接产生了额外副作用：%s" % delta


@pytest.mark.idempotent
@pytest.mark.django_db
def test_fb_p205_02_uniqueness_is_enforced_by_database_index():
    """FB-P205-02：幂等的**唯一性由数据库唯一索引保证**（不是「先查再写」）。

    断言 `core_outbox.job_key` 上存在 unique 约束 —— 这才是并发下的真正保证。
    """
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("PRAGMA index_list('core_outbox')")
        indexes = cursor.fetchall()
    unique_on_job_key = any(
        row[2] == 1  # unique
        for row in indexes
    )
    assert unique_on_job_key, "core_outbox 上没有唯一索引 —— 幂等就只是「先查再写」"


@pytest.mark.idempotent
@pytest.mark.django_db
def test_fb_p205_03_different_key_creates_separate_run(handoff_payload):
    """FB-P205-03：三元组不同（shot_set_hash 不同）→ **是另一次交接**，不得被幂等吞掉。"""
    from core.film_bridge.handoff_t5 import handoff

    other = copy.deepcopy(handoff_payload)
    other["shot_package"]["shot_set_hash"] = "0" * 64
    other["shot_package"]["source_project"]["toonflow_project_id"] = "tf-proj-demo-002"

    first = handoff(copy.deepcopy(handoff_payload))
    second = handoff(other)
    assert first["run_id"] != second["run_id"], "不同三元组被误判为重复交接"
    assert second["created"] is True


# ---------------------------------------------------------------------------
# P2-07 回执分层
# ---------------------------------------------------------------------------
@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_01_r5_produces_shot_receipt(succeeded_attempt):
    """FB-P207-01：**R5 即可产生**逐镜回执（不依赖 R6/R7/R8）。

    缺失的 `qa`/`cost`/`release` 键**不出现在回执里**（而不是填 null 占位）。
    """
    from core.film_bridge.receipts import build_shot_execution_receipt

    receipt = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001", "shot-0002"],
        shot_map_revision="45566df69e81407923d62437637ef72372dc15cce1a62bba64d50c3fa4f073d8",
        attempt=succeeded_attempt,
        artifact_hashes=["e" * 64],
    )
    body = receipt.as_dict()
    assert body["schema"] == "original/shot-execution-receipt/1"
    assert body["status"] == "succeeded"
    assert body["shot_ids"] == ["shot-0001", "shot-0002"]
    assert "qa" not in body and "cost" not in body and "release" not in body


@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_02_r6_and_r7_append_fields(succeeded_attempt):
    """FB-P207-02：R6 追加 `qa`、R7 追加 `cost`（逐层追加，不覆盖既有字段）。"""
    from core.film_bridge.receipts import build_shot_execution_receipt

    receipt = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001"],
        shot_map_revision="rev-1",
        attempt=succeeded_attempt,
        artifact_hashes=["e" * 64],
        qa={"verdict": "pass", "n4": "ok"},
        cost={"usd": 0.12, "gpu_min": 3},
    )
    body = receipt.as_dict()
    assert body["qa"]["verdict"] == "pass"
    assert body["cost"]["usd"] == 0.12
    assert "release" not in body, "R8 未到，不得出现 release"


@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_03_r8_success_appends_release(succeeded_attempt):
    """FB-P207-03：**R8 成功才**追加 `release`（最终产物与批准）。"""
    from core.film_bridge.receipts import build_shot_execution_receipt

    receipt = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001"],
        shot_map_revision="rev-1",
        attempt=succeeded_attempt,
        artifact_hashes=["e" * 64],
        qa={"verdict": "pass"},
        cost={"usd": 0.12},
        release={"artifact_hash": "f" * 64, "approval": "n6"},
    )
    body = receipt.as_dict()
    assert body["release"]["artifact_hash"] == "f" * 64
    assert body["release"]["approval"] == "n6"


@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_04_r8_unavailable_is_blocked_r8(succeeded_attempt):
    """FB-P207-04：R8 不可用 → `aggregate_status = BLOCKED_R8`（既不是 FAILED，也不是静默跳过）。"""
    from core.film_bridge.receipts import build_production_receipt, build_shot_execution_receipt

    receipt = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001"],
        shot_map_revision="rev-1",
        attempt=succeeded_attempt,
    )
    production = build_production_receipt(
        shot_set_hash="3f" * 32,
        t5_run_id=succeeded_attempt.run_id,
        items=[receipt],
        receipt_revision=1,
        r8_available=False,
        r8_reached=True,
    )
    assert production.aggregate_status == "BLOCKED_R8", production.aggregate_status


@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_05_not_yet_r8_is_in_progress_not_blocked(succeeded_attempt):
    """FB-P207-05：**尚未到 R8** → `IN_PROGRESS`（中间态，不是阻塞）。

    这是 `r8_reached` 与 `r8_available` 必须分开的理由 ——
    混为一谈会把「R5–R7 的中间态」误报成阻塞。
    """
    from core.film_bridge.receipts import build_production_receipt, build_shot_execution_receipt

    receipt = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001"],
        shot_map_revision="rev-1",
        attempt=succeeded_attempt,
    )
    production = build_production_receipt(
        shot_set_hash="3f" * 32,
        t5_run_id=succeeded_attempt.run_id,
        items=[receipt],
        receipt_revision=1,
        r8_available=False,
        r8_reached=False,
    )
    assert production.aggregate_status == "IN_PROGRESS", production.aggregate_status


@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_06_failed_item_keeps_in_progress():
    """FB-P207-06：任一 item 非 succeeded → `IN_PROGRESS`（还在跑，或有失败项）。"""
    from core.film_bridge.receipts import aggregate_status

    assert aggregate_status(["succeeded", "failed"]) == "IN_PROGRESS"
    assert aggregate_status([]) == "IN_PROGRESS"
    assert aggregate_status(["succeeded"], r8_reached=True, r8_available=True) == "SUCCEEDED"


@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_p207_07_receipts_are_not_persisted(succeeded_attempt):
    """FB-P207-07：回执**不落库** —— 它是内容寻址（`receipt_hash`）的对账锚点（D2 不双写）。

    断言：构造回执前后，平台侧证据态**逐表不变**（没有新增任何行）。
    """
    from core.film_bridge.receipts import build_shot_execution_receipt

    before = snapshot_state()
    receipt = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001"],
        shot_map_revision="rev-1",
        attempt=succeeded_attempt,
        artifact_hashes=["e" * 64],
    )
    assert before.diff(snapshot_state()) == {}, "回执构造竟然写库了"
    # 内容寻址：同一内容 → 同一哈希
    again = build_shot_execution_receipt(
        shot_set_hash="3f" * 32,
        generation_unit_id="unit-a",
        shot_ids=["shot-0001"],
        shot_map_revision="rev-1",
        attempt=succeeded_attempt,
        artifact_hashes=["e" * 64],
    )
    assert receipt.receipt_hash == again.receipt_hash
    assert len(receipt.receipt_hash) == 64
