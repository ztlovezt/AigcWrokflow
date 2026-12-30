"""平台侧负向用例矩阵 —— 五类验收（**已激活**：P2-04~P2-07 实现已落地）。

适配点路径按主控裁定对齐到**实际实现模块**（不建别名导出，一个模块一份实现）：

| seam | 实际模块 |
|---|---|
| `handoff` | `core.film_bridge.handoff_t5.handoff` |
| `current_lock` | `core.film_bridge.lock_service.find_current_lock` |
| `lock_current_draft` | `core.film_bridge.lock_service.lock_draft` |
| `validate_shot_package` | `core.film_bridge.contract.validate_shot_package` |

五类验收与用例编号：

| 类别 | 编号 | 用例 |
|---|---|---|
| 契约快照 | FB-SNAPB-01 | 交接产出的证据态与契约一致 |
| 越权 | FB-UNAUTH-01 | 缺 unit → 拒绝 |
| 越权 | FB-UNAUTH-02 | 缺 binding → 拒绝 |
| 越权 | FB-UNAUTH-03 | 缺批准 → 拒绝 |
| 并发 | FB-CONC-01 | 并发锁稿只有一个当前锁（CAS） |
| 幂等 | FB-IDEM-01 | 重复交接只产生一次 Run/Attempt |
| 幂等 | FB-IDEM-02 | 错 hash → 拒绝 |
| fail-closed | FB-FAILB-01 | 缺必填的 ShotPackage → 拒绝 |

**真负向**：每条都断言「抛的是实现约定的异常类型 + 失败码」，
**且**断言「无副作用」（逐表行数与内容摘要都不变）。

D2 边界：断言对象是**平台侧证据态**，不是 Toonflow 内部对象。
"""
from __future__ import annotations

import copy

import pytest

from _fixtures.contracts import load_sample
from _fixtures.dbstate import snapshot_state
from _fixtures.domain import make_artifact, make_run
from _fixtures.seam import require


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
def units(unit_map) -> list:
    return copy.deepcopy(unit_map["units"])


@pytest.fixture()
def reference_bindings(unit_map) -> list:
    return copy.deepcopy(unit_map["units"][0]["reference_bindings"])


def _handoff_payload(shot_package, units, reference_bindings, **overrides) -> dict:
    payload = {
        "shot_package": shot_package,
        "units": units,
        "reference_bindings": reference_bindings,
        "target_pipeline_version": shot_package["target_pipeline_version"],
        "shot_map_revision": "45566df69e81407923d62437637ef72372dc15cce1a62bba64d50c3fa4f073d8",
        "approved": True,
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# 契约快照
# ---------------------------------------------------------------------------
@pytest.mark.snapshot
@pytest.mark.django_db
def test_fb_snapb_01_handoff_evidence_matches_contract(shot_package, units, reference_bindings):
    """FB-SNAPB-01：交接产出的平台侧证据态必须与契约一致。

    断言：Run 的 `pipeline_version` 对得上目标管线；`params` 里固化了
    `handoff_key` / `shot_set_hash` / `shot_map_revision`；
    **交接阶段不产生 ExecutionAttempt 的执行结果**（只建 Attempt 行）。
    """
    from core.models import ExecutionAttempt, Run

    handoff = require("handoff")
    before = snapshot_state()
    result = handoff(_handoff_payload(shot_package, units, reference_bindings))
    after = snapshot_state()

    run = Run.objects.get(pk=result["run_id"])
    assert run.pipeline_key == "original.h3.local_to_api.v1"
    assert run.params["shot_set_hash"] == shot_package["shot_set_hash"]
    assert run.params["shot_map_revision"] == _handoff_payload(shot_package, units, reference_bindings)["shot_map_revision"]
    assert run.params["handoff_key"] == result["handoff_key"]
    # 幂等键三元组完整：source_project 摘要 + shot_set_hash + target_pipeline_version
    assert shot_package["shot_set_hash"] in result["handoff_key"], result["handoff_key"]
    assert shot_package["target_pipeline_version"] in result["handoff_key"], result["handoff_key"]
    delta = before.diff(after)
    assert delta["Run"]["count_after"] == delta["Run"]["count_before"] + 1, delta
    assert ExecutionAttempt.objects.filter(run=run).count() == len(result["attempt_ids"])


# ---------------------------------------------------------------------------
# 越权
# ---------------------------------------------------------------------------
@pytest.mark.unauthorized
@pytest.mark.django_db
def test_fb_unauth_01_missing_unit_is_rejected(shot_package, units, reference_bindings):
    """FB-UNAUTH-01：缺 unit（O2 未产出）→ 拒绝，且无副作用。"""
    from core.film_bridge.handoff_t5 import HandoffRejected

    handoff = require("handoff")
    before = snapshot_state()
    with pytest.raises(HandoffRejected) as excinfo:
        handoff(_handoff_payload(shot_package, [], reference_bindings))
    assert excinfo.value.code == "handoff_units_missing", excinfo.value.code
    assert before.diff(snapshot_state()) == {}, "被拒绝的交接不得留下任何痕迹"


@pytest.mark.unauthorized
@pytest.mark.django_db
def test_fb_unauth_02_missing_binding_is_rejected(shot_package, units, reference_bindings):
    """FB-UNAUTH-02：缺 binding（O3 未产出）→ 拒绝，且无副作用。"""
    from core.film_bridge.handoff_t5 import HandoffRejected

    handoff = require("handoff")
    before = snapshot_state()
    with pytest.raises(HandoffRejected) as excinfo:
        handoff(_handoff_payload(shot_package, units, []))
    assert excinfo.value.code == "handoff_bindings_missing", excinfo.value.code
    assert before.diff(snapshot_state()) == {}, "被拒绝的交接不得留下任何痕迹"


@pytest.mark.unauthorized
@pytest.mark.django_db
def test_fb_unauth_03_missing_approval_is_rejected(shot_package, units, reference_bindings):
    """FB-UNAUTH-03：缺 N3 批准 → 拒绝，且无副作用。"""
    from core.film_bridge.handoff_t5 import HandoffRejected

    handoff = require("handoff")
    before = snapshot_state()
    with pytest.raises(HandoffRejected) as excinfo:
        handoff(_handoff_payload(shot_package, units, reference_bindings, approved=False))
    assert excinfo.value.code == "handoff_approval_missing", excinfo.value.code
    assert before.diff(snapshot_state()) == {}, "被拒绝的交接不得留下任何痕迹"


# ---------------------------------------------------------------------------
# 并发
# ---------------------------------------------------------------------------
@pytest.mark.concurrency
@pytest.mark.django_db
def test_fb_conc_01_only_one_current_lock():
    """FB-CONC-01：并发锁稿只能有一个当前锁；过期 CAS 必须被拒且**不覆盖先提交者**。

    断言三件事：
    1. 第一次锁稿成功 → 产生当前锁；
    2. 第二次带**过期** `expected_lock_revision` 的锁稿被拒（LOCK_REVISION_STALE）；
    3. **当前锁没被覆盖** —— 锁指向的 Artifact / revision / 哈希与加锁前一致。
    """
    from core.film_bridge.lock_service import LockRequest, lock_draft
    from core.film_bridge.errors import LockConflict

    run = make_run(pipeline_key="original.h3.local_to_api.v1")
    artifact = make_artifact(run, path="out/original/shot-package.json")
    artifact.checksum = "a" * 64
    artifact.revision = 1
    artifact.save(update_fields=["checksum", "revision"])

    request = LockRequest(
        run=run,
        artifact=artifact,
        project_id="proj-p1",
        stage="S05",
        expected_hash=artifact.checksum,
        expected_revision=artifact.revision,
        dependency_manifest_hash="b" * 64,
        expected_lock_revision=0,
        operator="tests",
    )
    first = lock_draft(request)
    assert first.created is True

    before_lock = first.lock
    stale = LockRequest(
        run=run,
        artifact=artifact,
        project_id="proj-p1",
        stage="S05",
        expected_hash=artifact.checksum,
        expected_revision=artifact.revision,
        dependency_manifest_hash="b" * 64,
        expected_lock_revision=0,          # 过期：实际当前锁 revision=1
        operator="tests",
    )
    with pytest.raises(LockConflict) as excinfo:
        lock_draft(stale)
    assert excinfo.value.reason_code == LockConflict.LOCK_REVISION_STALE, excinfo.value.reason_code

    from core.film_bridge.lock_service import find_current_lock

    current = find_current_lock("proj-p1", "S05")
    assert current is not None
    assert current.pk == before_lock.pk, "当前锁被覆盖了"
    assert current.target_hash == before_lock.target_hash
    assert current.target_revision == before_lock.target_revision
    assert current.revision == before_lock.revision


# ---------------------------------------------------------------------------
# 幂等
# ---------------------------------------------------------------------------
@pytest.mark.idempotent
@pytest.mark.django_db
def test_fb_idem_01_duplicate_handoff_is_idempotent(shot_package, units, reference_bindings):
    """FB-IDEM-01：同一唯一性键重复提交 → **幂等**，不重复建 Run / Attempt。

    幂等落在 `core_outbox.job_key` 的**数据库唯一索引**上（非「先查再写」）。
    """
    from core.models import ExecutionAttempt, Run

    handoff = require("handoff")
    before = snapshot_state()
    first = handoff(_handoff_payload(shot_package, units, reference_bindings))
    after_first = snapshot_state()
    second = handoff(_handoff_payload(shot_package, units, reference_bindings))
    after_second = snapshot_state()

    assert first["created"] is True
    assert second["created"] is False, "重复提交竟又建了一条"
    assert first["run_id"] == second["run_id"], "重复提交建出了第二个 Run"
    assert first["handoff_key"] == second["handoff_key"]
    assert after_first.diff(after_second) == {}, "重复提交产生了额外副作用：%s" % after_first.diff(after_second)
    assert Run.objects.filter(pk=first["run_id"]).count() == 1
    assert ExecutionAttempt.objects.filter(run_id=first["run_id"]).count() == len(first["attempt_ids"])


@pytest.mark.idempotent
@pytest.mark.django_db
def test_fb_idem_02_wrong_hash_is_rejected():
    """FB-IDEM-02：错 hash（`expected_hash` 与 Artifact.checksum 不符）→ 拒绝，且不覆盖任何既有锁。"""
    from core.film_bridge.errors import LockConflict
    from core.film_bridge.lock_service import LockRequest, lock_draft

    run = make_run(pipeline_key="original.h3.local_to_api.v1")
    artifact = make_artifact(run, path="out/original/shot-package.json")
    artifact.checksum = "a" * 64
    artifact.revision = 1
    artifact.save(update_fields=["checksum", "revision"])

    before = snapshot_state()
    request = LockRequest(
        run=run,
        artifact=artifact,
        project_id="proj-p1",
        stage="S05",
        expected_hash="c" * 64,           # 与 artifact.checksum 不符
        expected_revision=artifact.revision,
        dependency_manifest_hash="b" * 64,
        expected_lock_revision=0,
        operator="tests",
    )
    with pytest.raises(LockConflict) as excinfo:
        lock_draft(request)
    assert excinfo.value.reason_code == LockConflict.HASH_MISMATCH, excinfo.value.reason_code
    assert before.diff(snapshot_state()) == {}, "被拒绝的锁稿不得留下任何痕迹"


# ---------------------------------------------------------------------------
# fail-closed
# ---------------------------------------------------------------------------
@pytest.mark.failclosed
@pytest.mark.django_db
def test_fb_failb_01_missing_required_field_is_rejected(shot_package):
    """FB-FAILB-01：缺必填字段的 ShotPackage → 拒绝，且无副作用（不得默认值兜底）。"""
    from core.film_bridge.contract import ContractRejected

    validate_shot_package = require("validate_shot_package")
    broken = copy.deepcopy(shot_package)
    broken.pop("validators")
    before = snapshot_state()
    with pytest.raises(ContractRejected) as excinfo:
        validate_shot_package(broken)
    assert excinfo.value.stage == "schema", excinfo.value.stage
    assert before.diff(snapshot_state()) == {}, "被拒绝的校验不得留下任何痕迹"
