"""GPU 占用判定回归（2026-12-09 P6-01 实测踩坑）。

== 踩坑事实 ==

attempt#212（run 217 的 R5）在 `release_lease()` 释放租约后仍停在 **RUNNING** 态，
`lease_expires_at` 为 **None**。旧 `gpu_holder()` 只跳过「租约已过期」的行，
于是它被当成 GPU 占用者 ⇒ 后续所有出片单元在外层**永远等 GPU 空闲**
（而 ComfyUI 侧其实是空闲的）⇒ 队列被单个僵尸 Attempt 永久挡住。

== 修复口径 ==

**没有有效租约就不算占用**（与 `remake_runner._lease_valid` 一致）：
无 owner、到期时间为空、已过期 ⇒ 都不算占用；记录**不删**，只登记进
`stale_holders()` 供人工收口。

用例编号：FB-GPU-01 ~ FB-GPU-03。
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from core.models import ExecutionAttempt, Run


@pytest.fixture()
def run(db):
    return Run.objects.create(stage="P5", status=Run.Status.RUNNING,
                              pipeline_key="original.h3.local_to_api.v1",
                              pipeline_version=1, definition_snapshot={})


def _external_attempt(run, *, state, owner="worker:x", lease_in=None):
    attempt = ExecutionAttempt.objects.create(
        run=run, node_key="R5", plan_hash="h", attempt_no=1, state=state,
        job_key="k-%s-%s" % (state, owner), lease_owner=owner)
    if lease_in is not None:
        attempt.lease_expires_at = timezone.now() + timedelta(seconds=lease_in)
        attempt.save(update_fields=["lease_expires_at"])
    return attempt


def test_fb_gpu_01_lease_released_holder_does_not_block(run):
    """租约已释放（到期时间为空）+ 外部态 ⇒ **不算占用**（这是本次修的 bug）。"""
    from core import comfyui_runner

    _external_attempt(run, state=ExecutionAttempt.State.RUNNING, owner="worker:p4-05")
    assert comfyui_runner.gpu_holder() is None


def test_fb_gpu_02_valid_lease_still_holds(run):
    """有效租约 + 外部态 ⇒ 仍然占卡（不能因为修复而放开并发）。"""
    from core import comfyui_runner

    holder = _external_attempt(run, state=ExecutionAttempt.State.RUNNING,
                               owner="worker:live", lease_in=600)
    assert comfyui_runner.gpu_holder().pk == holder.pk


def test_fb_gpu_03_stale_holders_lists_released_and_expired(run):
    """无有效租约的外部态 Attempt ⇒ 进 `stale_holders()`（人工收口清单）。"""
    from core import comfyui_runner

    released = _external_attempt(run, state=ExecutionAttempt.State.RUNNING,
                                 owner="worker:p4-05")
    expired = _external_attempt(run, state=ExecutionAttempt.State.SUBMITTED,
                                owner="worker:old", lease_in=-60)
    stale = {item["attempt_id"]: item for item in comfyui_runner.stale_holders()}
    assert released.pk in stale and stale[released.pk]["lease_released"] is True
    assert expired.pk in stale and stale[expired.pk]["lease_released"] is False
