"""持久执行面 · P1。

**不复用 daemon `_RUNNERS`**（那是采集链的进程内实现，重启即丢句柄、
且无外部 ID 对账）。本模块提供**持久 worker**：

- 事务性 outbox：Attempt 与派发意图同事务写入；
- 唯一 `job_key = (node_key, plan_hash, attempt_no)`，幂等入队；
- lease + fencing token：worker 取得租约后才可 STARTING；旧 Attempt
  （fencing token 落后）**禁止提交/收集/写回**；
- 外部提交状态机：QUEUED → STARTING → SUBMITTING → SUBMITTED → RUNNING
  → SUCCEEDED / FAILED / RECONCILE_REQUIRED；
- 「外部已创建、本地未记 ID」的崩溃窗口 → RECONCILE_REQUIRED，**绝不自动重发**。

**契约（Lead 已定，agent 按此实现）**：
- `dispatch(attempt)`：把 Outbox 行入队（幂等），返回 job_key；
- `claim_next_job(worker_id)`：原子取一条 PENDING outbox 并建 Attempt，
  拿 lease + fencing token；
- `heartbeat(attempt)`：续租；
- `commit(attempt, **kw)`：**必须**校验 fencing token 是当前最大值，否则拒绝；
- `release_lease(attempt)`：AWAIT_HUMAN 期间释放租约、停止心跳写（v3 §8.7）。

**落地口径说明**：
- `enqueue` 写 **1 条 Attempt（QUEUED）+ 1 条 Outbox（PENDING）**；
  `claim_*` 把**同一条 Attempt** 推进到 STARTING 并授予租约与 fencing token
  （一个 job 一条 Attempt，避免同一 job 出现两条历史）；
- fencing token 按 `node_key` 维度**递增**：新 token = 该节点已有最大 token + 1。
  token 落后的 Attempt 一律拒绝写回（这是「旧 Attempt 后来成功也不许进下游」
  的机械保证）；
- SQLite 不支持 `SELECT ... FOR UPDATE`，因此「抢同一个 job」用**条件更新
  （CAS）**实现：`UPDATE ... WHERE id=? AND state='PENDING'`，受影响行数为 0
  即说明被别人抢走。
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import timedelta
from typing import NamedTuple

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import testmode
from .models import ExecutionAttempt, NodeTask, Outbox, Run

logger = logging.getLogger(__name__)


def under_test_runner() -> bool:
    """是否运行在 Django 测试运行器下（**单一真源：`core.testmode`**）。

    背景与判定理由见 `core/testmode.py`（R 链心跳、T1 采集进度共用同一判据）。
    """
    return testmode.underTestRunner()

LEASE_SECONDS = 120

#: **按 node_key 覆盖租约时长**（2026-11-27 落地 · v3 §8.7 建议项）。
#:
#: 背景：`LEASE_SECONDS = 120` 是为「快任务」设的；分钟级任务（拆解 220 秒起、
#: 长视频可达数小时）必须靠心跳续租才能写回。心跳已经补上，但**心跳是补救**，
#: 租约本身仍只有 120 秒 —— 一旦心跳线程被饿死/进程被挂起，
#: `commit` 就会判「lease lost：拒绝写回」，于是**产物明明产出了，Attempt 却卡住**。
#:
#: 这里给出「按任务性质声明应有多长」的机制：长任务声明更长的租约，
#: 心跳间隔随之变长（仍是租约的 1/3），减少无谓的写库。
#:
#: **口径**：键是 `node_key`；未声明的任务沿用 120s（**不改既有行为**）。
LEASE_SECONDS_BY_NODE: dict = {
    # 拆解：本地 CPU 活，短视频 220–246 秒，长视频可达数小时
    "DECOMPOSE": 900,
    # R5 样片：ComfyUI 单单元 15–25 分钟
    "R5": 900,
}


def lease_seconds_for(node_key: str) -> int:
    """该 node_key 的租约时长（秒）。**未声明的沿用默认 120s**。"""
    return int(LEASE_SECONDS_BY_NODE.get(node_key, LEASE_SECONDS))

#: 外部提交状态机（v3 §8.7）。RECONCILE_REQUIRED 是**终态**：不自动重发。
ATTEMPT_TRANSITIONS = {
    ExecutionAttempt.State.QUEUED: {
        ExecutionAttempt.State.STARTING, ExecutionAttempt.State.CANCELLED,
        ExecutionAttempt.State.FAILED,
    },
    ExecutionAttempt.State.STARTING: {
        ExecutionAttempt.State.SUBMITTING, ExecutionAttempt.State.RUNNING,
        ExecutionAttempt.State.SUCCEEDED, ExecutionAttempt.State.FAILED,
        ExecutionAttempt.State.RECONCILE_REQUIRED, ExecutionAttempt.State.CANCELLED,
    },
    ExecutionAttempt.State.SUBMITTING: {
        ExecutionAttempt.State.SUBMITTED, ExecutionAttempt.State.FAILED,
        ExecutionAttempt.State.RECONCILE_REQUIRED, ExecutionAttempt.State.CANCELLED,
    },
    ExecutionAttempt.State.SUBMITTED: {
        ExecutionAttempt.State.RUNNING, ExecutionAttempt.State.SUCCEEDED,
        ExecutionAttempt.State.FAILED, ExecutionAttempt.State.RECONCILE_REQUIRED,
        ExecutionAttempt.State.CANCELLED,
    },
    ExecutionAttempt.State.RUNNING: {
        ExecutionAttempt.State.HEALING, ExecutionAttempt.State.SUCCEEDED,
        ExecutionAttempt.State.FAILED, ExecutionAttempt.State.RECONCILE_REQUIRED,
        ExecutionAttempt.State.CANCELLED,
    },
    ExecutionAttempt.State.HEALING: {
        ExecutionAttempt.State.RUNNING, ExecutionAttempt.State.SUCCEEDED,
        ExecutionAttempt.State.FAILED, ExecutionAttempt.State.RECONCILE_REQUIRED,
        ExecutionAttempt.State.CANCELLED,
    },
    ExecutionAttempt.State.SUCCEEDED: set(),
    ExecutionAttempt.State.FAILED: set(),
    ExecutionAttempt.State.RECONCILE_REQUIRED: set(),
    ExecutionAttempt.State.CANCELLED: set(),
}

#: 终态（不再变更）
TERMINAL_STATES = (
    ExecutionAttempt.State.SUCCEEDED,
    ExecutionAttempt.State.FAILED,
    ExecutionAttempt.State.RECONCILE_REQUIRED,
    ExecutionAttempt.State.CANCELLED,
)

#: 已把请求发到外部、但结果未知的状态——租约过期时**不得自动重发**
_EXTERNAL_POSSIBLE = (
    ExecutionAttempt.State.SUBMITTING,
    ExecutionAttempt.State.SUBMITTED,
    ExecutionAttempt.State.RUNNING,
)


class Enqueued(NamedTuple):
    """入队结果：Outbox（派发意图）+ Attempt（执行尝试）。"""

    job_key: str
    outbox: Outbox
    attempt: ExecutionAttempt
    created: bool  # False = 幂等命中（已存在）


def _node_ident(node, run=None, node_key: str = "") -> str:
    """作业标识：**节点实例**（跨 Run 唯一）。

    为什么不是 node_key：node_key 在不同 Run 里会重复（「R0」到处都有），
    而 `job_key` 在 Outbox 上是**全局唯一**——用 node_key 会让第二个 Run 的
    同名节点撞上第一个 Run 的作业（幂等误命中 → 作业永远派不出去）。
    schema（`outbox.schema.json`）写的也是「唯一键：node_id|plan_hash|attempt_no」。

    没有 NodeTask 可指时（直接按 node_key 入队），退化为
    `run<id>:<node_key>`——仍然跨 Run 唯一。
    """
    if node is None:
        run_id = getattr(run, "id", None)
        return "run%s:%s" % (run_id if run_id is not None else "?", node_key)
    if isinstance(node, NodeTask):
        return str(node.id)
    return str(node)


def job_key(node, plan_hash: str, attempt_no: int, run=None, node_key: str = "") -> str:
    """唯一作业键：node_id|plan_hash|attempt_no（schema 口径）。"""
    return "%s|%s|%d" % (_node_ident(node, run, node_key), plan_hash, attempt_no)


def _max_token(node_id, node_key: str, run=None) -> int:
    """该节点实例已用掉的最大 fencing token（按节点实例递增，不跨 Run）。

    红队 M5：没有 NodeTask 外键时的兜底口径**必须带上 run**——否则同一 node_key
    在不同 Run 之间共享 token 作用域，别个 Run 的作业会把本 Run 的 token 顶高，
    导致本 Run 的合法 commit 被误判为 stale 拒绝。
    """
    qs = ExecutionAttempt.objects.all()
    if node_id:
        qs = qs.filter(node_id=node_id)
    else:
        qs = qs.filter(node_key=node_key)
        if run is not None:
            qs = qs.filter(run=run)
    val = qs.order_by("-fencing_token").values_list("fencing_token", flat=True).first()
    return int(val or 0)


# ------------------------------------------------------------------ 入队
@transaction.atomic
def enqueue(*, run: Run, node_key: str, plan_hash: str, attempt_no: int = 1,
            node: NodeTask | None = None) -> Enqueued:
    """事务内写 Attempt + Outbox（幂等：同 job_key 已存在则直接返回）。"""
    key = job_key(node, plan_hash, attempt_no, run=run, node_key=node_key)
    existing = Outbox.objects.filter(job_key=key).first()
    if existing is not None:
        att = ExecutionAttempt.objects.filter(job_key=key).order_by("id").first()
        return Enqueued(key, existing, att, False)
    attempt = ExecutionAttempt.objects.create(
        run=run, node_key=node_key, node=node, plan_hash=plan_hash,
        attempt_no=attempt_no, state=ExecutionAttempt.State.QUEUED, job_key=key)
    row = Outbox.objects.create(
        job_key=key, node_key=node_key, node=node, run=run,
        plan_hash=plan_hash, attempt_no=attempt_no, state=Outbox.State.PENDING)
    return Enqueued(key, row, attempt, True)


#: 兼容别名（契约里的 `dispatch`）
dispatch = enqueue


# ------------------------------------------------------------------ 取件
def _take_outbox(row: Outbox, worker_id: str) -> ExecutionAttempt | None:
    """CAS 抢一条 outbox；抢不到返回 None（已被别的 worker 拿走）。"""
    now = timezone.now()
    updated = Outbox.objects.filter(pk=row.pk, state=Outbox.State.PENDING).update(
        state=Outbox.State.DISPATCHED, dispatched_at=now, attempts=F("attempts") + 1)
    if not updated:
        return None

    token = _max_token(row.node_id, row.node_key, run=row.run) + 1
    attempt = ExecutionAttempt.objects.filter(job_key=row.job_key).order_by("id").first()
    if attempt is None:
        attempt = ExecutionAttempt.objects.create(
            run=row.run, node_key=row.node_key, node=row.node, plan_hash=row.plan_hash,
            attempt_no=row.attempt_no, state=ExecutionAttempt.State.QUEUED, job_key=row.job_key)
    attempt.state = ExecutionAttempt.State.STARTING
    attempt.lease_owner = worker_id
    attempt.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    attempt.fencing_token = token
    if attempt.started_at is None:
        attempt.started_at = now
    attempt.save(update_fields=["state", "lease_owner", "lease_expires_at",
                                 "fencing_token", "started_at", "updated_at"])
    return attempt


@transaction.atomic
def claim_next_job(worker_id: str):
    """取一条待派发 outbox，建 Attempt，拿 lease + fencing token。

    没有待派发任务时返回 None。竞争同一 job 的两个 worker **只有一个拿到**
    （CAS：受影响行数为 0 即判负）。
    """
    for _ in range(8):
        row = (Outbox.objects.filter(state=Outbox.State.PENDING)
               .order_by("id").first())
        if row is None:
            return None
        attempt = _take_outbox(row, worker_id)
        if attempt is not None:
            return attempt
    return None


@transaction.atomic
def claim_job(key: str, worker_id: str):
    """按 job_key 精确取件（内联派发用；抢不到返回 None）。"""
    row = Outbox.objects.filter(job_key=key).first()
    if row is None or row.state != Outbox.State.PENDING:
        return None
    return _take_outbox(row, worker_id)


# ------------------------------------------------------------------ 租约
def _lease_valid(attempt: ExecutionAttempt, now) -> bool:
    if not attempt.lease_owner:
        return False
    if attempt.lease_expires_at is None:
        return False
    return attempt.lease_expires_at > now


def holds_token(attempt: ExecutionAttempt) -> bool:
    """该 Attempt 是否仍持有该节点实例的最新 fencing token。"""
    return (_max_token(attempt.node_id, attempt.node_key, run=attempt.run)
            == int(attempt.fencing_token or 0))


def heartbeat(attempt: ExecutionAttempt) -> bool:
    """续租。已失去租约（过期 / 被接管 / 已释放）返回 False。

    「释放租约后不再有心跳写」是 v3 §8.7 的等待期释租要求：AWAIT_HUMAN 期间
    Attempt 不再写库，SQLite 不被心跳写锁住。
    """
    now = timezone.now()
    fresh = ExecutionAttempt.objects.filter(pk=attempt.pk).first()
    if fresh is None:
        return False
    if fresh.state in TERMINAL_STATES:
        return False
    # 比对用**调用方持有**的令牌：令牌是调用方的凭证，不能被库里的旧值掩盖
    if not holds_token(attempt):
        return False
    if not _lease_valid(fresh, now):
        return False
    fresh.lease_expires_at = now + timedelta(seconds=lease_seconds_for(attempt.node_key))
    fresh.save(update_fields=["lease_expires_at", "updated_at"])
    attempt.lease_expires_at = fresh.lease_expires_at
    return True


def release_lease(attempt: ExecutionAttempt) -> bool:
    """AWAIT_HUMAN 期间释放租约、停止心跳写（v3 §8.7）。"""
    fresh = ExecutionAttempt.objects.filter(pk=attempt.pk).first()
    if fresh is None:
        return False
    fresh.lease_owner = ""
    fresh.lease_expires_at = None
    fresh.save(update_fields=["lease_owner", "lease_expires_at", "updated_at"])
    attempt.lease_owner = ""
    attempt.lease_expires_at = None
    return True


# ------------------------------------------------------------------ 状态机
def transition_attempt(attempt: ExecutionAttempt, state: str, **fields) -> bool:
    """推进 Attempt 状态机（非法迁移返回 False，不抛异常）。

    四条硬约束：
      ① 进 SUBMITTING 前必须已持久化 `request_key` + `payload_hash`
        （崩溃后据此对账，v3 §8.7）；
      ② 进 SUBMITTED 必须带 `external_id`（外部句柄）；
      ③ **fencing 校验下沉到本函数**（红队 H2）——此前只有 `commit()` 校验令牌，
         `mark_succeeded` / `mark_failed` / `record_external_id` 等走本函数却
         **既不校验令牌也不校验租约**，失去租约的旧 worker 仍能写 SUCCEEDED。
         现在所有状态写入都经过同一道令牌 + 租约校验；
      ④ 令牌被顶高（被接管）时，**拒绝**写入并标记为待对账，而不是静默改写。
    """
    allowed = ATTEMPT_TRANSITIONS.get(attempt.state, set())
    if state not in allowed:
        return False
    # ③ fencing + 租约：唯一的 Attempt 状态写入口
    if not _guard_write(attempt):
        return False
    if state == ExecutionAttempt.State.SUBMITTING:
        key = fields.get("request_key", attempt.request_key)
        payload = fields.get("payload_hash", attempt.payload_hash)
        if not key or not payload:
            return False
    if state == ExecutionAttempt.State.SUBMITTED and not fields.get("external_id"):
        return False
    for k, v in fields.items():
        setattr(attempt, k, v)
    attempt.state = state
    if state in TERMINAL_STATES:
        attempt.finished_at = timezone.now()
        attempt.lease_owner = ""
        attempt.lease_expires_at = None
    attempt.save()
    return True


def _guard_write(attempt: ExecutionAttempt) -> bool:
    """状态写入门禁：令牌必须是该节点实例最新，且租约仍在有效期内。

    例外：`RECONCILE_REQUIRED` 与 `CANCELLED` 允许在失去租约后写入——
    它们是**收口态**（不再产生副作用），写入反而有助于对账。
    """
    if attempt.state in (ExecutionAttempt.State.RECONCILE_REQUIRED,
                         ExecutionAttempt.State.CANCELLED):
        return True
    fresh = ExecutionAttempt.objects.filter(pk=attempt.pk).first()
    if fresh is None:
        return False
    if not holds_token(fresh):
        # 令牌已被顶高（被接管）→ 拒绝写回，并留痕
        fresh.error = (fresh.error or "") + \
            "；fencing token 已被顶高（当前 %s ≠ 持有 %s），拒绝写回" % (
                _max_token(fresh.node_id, fresh.node_key, run=fresh.run),
                fresh.fencing_token)
        fresh.state = ExecutionAttempt.State.RECONCILE_REQUIRED
        fresh.finished_at = timezone.now()
        fresh.save(update_fields=["error", "state", "finished_at", "updated_at"])
        return False
    if not _lease_valid(fresh, timezone.now()):
        fresh.error = (fresh.error or "") + "；租约已失效，拒绝写回"
        fresh.state = ExecutionAttempt.State.RECONCILE_REQUIRED
        fresh.finished_at = timezone.now()
        fresh.save(update_fields=["error", "state", "finished_at", "updated_at"])
        return False
    return True


def begin_submit(attempt: ExecutionAttempt, request_key: str, payload_hash: str) -> bool:
    """调用外部**之前**持久化 request_key + payload_hash（幂等键 + 对账依据）。"""
    return transition_attempt(attempt, ExecutionAttempt.State.SUBMITTING,
                              request_key=request_key, payload_hash=payload_hash)


def record_external_id(attempt: ExecutionAttempt, external_id: str) -> bool:
    """外部已受理，记下外部句柄 → SUBMITTED。"""
    return transition_attempt(attempt, ExecutionAttempt.State.SUBMITTED,
                              external_id=external_id)


def mark_reconcile_required(attempt: ExecutionAttempt, detail: str = "") -> bool:
    """进入待对账：外部可能已创建、本地未记 ID。

    **绝不自动重发**——本状态是终态，`claim_next_job` / `requeue_expired`
    都不会再把它派出去，只能由人对账后手工收口。
    """
    attempt.state = ExecutionAttempt.State.RECONCILE_REQUIRED
    attempt.error = (attempt.error or "") + ("；" if attempt.error else "") + (
        detail or "外部已创建、本地未记 ID，需人工对账")
    attempt.finished_at = timezone.now()
    attempt.lease_owner = ""
    attempt.lease_expires_at = None
    attempt.save(update_fields=["state", "error", "finished_at", "lease_owner",
                                "lease_expires_at", "updated_at"])
    return True


def mark_succeeded(attempt: ExecutionAttempt, **fields) -> bool:
    return transition_attempt(attempt, ExecutionAttempt.State.SUCCEEDED, **fields)


def mark_failed(attempt: ExecutionAttempt, error: str = "", **fields) -> bool:
    fields["error"] = error
    return transition_attempt(attempt, ExecutionAttempt.State.FAILED, **fields)


def healing(attempt: ExecutionAttempt, *, trigger: str, action: str,
            scope: dict | None = None, detail: str = "") -> bool:
    """Attempt 进入 **HEALING**（自愈返工中）并记录自愈痕迹。

    落库的痕迹就是 v3 §7.7 要的四元组：`{trigger, action, scope, attempt}`，
    外加时间戳与规则 id（由 `core.healing` 补齐）。

    **状态机**：`RUNNING ↔ HEALING`（`ATTEMPT_TRANSITIONS` 已含这两条边）。
    写入仍走 `transition_attempt` —— 同样受 **fencing token + 租约** 门禁约束：
    失去租约的旧 worker 不能把别人的作业推进自愈态。

    **注意**：本函数只管「进入自愈态 + 留痕」，**不决定能不能自愈**——
    白名单判定在 `core.healing.classify`，补丁越界校验也在那里。
    """
    if attempt.state == ExecutionAttempt.State.HEALING:
        # 幂等：已在自愈态则合并痕迹即可（不重复写库）
        heal = dict(attempt.heal or {})
        heal.update({"trigger": trigger, "action": action,
                     "scope": scope or {}, "attempt": attempt.attempt_no})
        attempt.heal = heal
        attempt.save(update_fields=["heal", "updated_at"])
        return True
    ok = transition_attempt(attempt, ExecutionAttempt.State.HEALING)
    if not ok:
        return False
    heal = dict(attempt.heal or {})
    heal.update({
        "trigger": trigger,
        "action": action,
        "scope": scope or {},
        "attempt": attempt.attempt_no,
        "attempt_id": attempt.id,
        "detail": detail,
    })
    attempt.heal = heal
    attempt.save(update_fields=["heal", "updated_at"])
    return True


def resume_from_healing(attempt: ExecutionAttempt) -> bool:
    """自愈完成，回到 RUNNING 继续执行。"""
    return transition_attempt(attempt, ExecutionAttempt.State.RUNNING)


def cancel(attempt: ExecutionAttempt, reason: str = "") -> bool:
    return transition_attempt(attempt, ExecutionAttempt.State.CANCELLED,
                              error=reason or attempt.error)


# ------------------------------------------------------------------ 写回
def commit(attempt: ExecutionAttempt, **fields) -> bool:
    """提交执行结果。**旧 Attempt（fencing token 落后）一律拒绝写回。"""
    fresh = ExecutionAttempt.objects.filter(pk=attempt.pk).first()
    if fresh is None:
        return False
    # 比对用**调用方持有**的令牌：fencing token 是调用方的凭证，
    # 必须拿「它递上来的那个」与当前最大值比——若改用库里的值，
    # 调用方把令牌改旧再提交就会被悄悄洗成「最新」，失去防护意义。
    if not holds_token(attempt):
        # token 落后 → 已被更新的 Attempt 接管；本次结果**只留痕，不进下游**
        fresh.state = ExecutionAttempt.State.RECONCILE_REQUIRED
        fresh.error = (fresh.error or "") + \
            "；stale attempt：fencing token 落后，拒绝写回（需对账）"
        fresh.finished_at = timezone.now()
        fresh.lease_owner = ""
        fresh.lease_expires_at = None
        fresh.save(update_fields=["state", "error", "finished_at", "lease_owner",
                                  "lease_expires_at", "updated_at"])
        attempt.state = fresh.state
        attempt.error = fresh.error
        return False
    if not _lease_valid(fresh, timezone.now()):
        # 租约已失效（过期或被释放）：不写回业务字段，只记一笔
        fresh.error = (fresh.error or "") + "；lease lost：租约已失效，拒绝写回"
        fresh.save(update_fields=["error", "updated_at"])
        attempt.error = fresh.error
        return False
    for k, v in fields.items():
        setattr(fresh, k, v)
    fresh.finished_at = timezone.now()
    fresh.lease_owner = ""
    fresh.lease_expires_at = None
    fresh.save()
    for k, v in fields.items():
        setattr(attempt, k, v)
    attempt.finished_at = fresh.finished_at
    attempt.state = fresh.state
    attempt.lease_owner = ""
    attempt.lease_expires_at = None
    return True


# ------------------------------------------------------------------ 恢复
def requeue_expired(worker_id: str = "recovery") -> list:
    """租约过期的 Attempt 重新排队（**仅限尚未提交外部的**）。

    规则（v3 §8.7）：
      - STARTING 且租约过期 → 外部还没被调用过 → 可安全重排（attempt_no+1，
        新的 job_key 与更高的 fencing token）；
      - SUBMITTING / SUBMITTED / RUNNING 且租约过期 → 外部**可能已创建**
        → 一律 RECONCILE_REQUIRED，**绝不自动重发**。
    """
    now = timezone.now()
    requeued = []
    stale = ExecutionAttempt.objects.filter(
        state__in=[ExecutionAttempt.State.STARTING] + list(_EXTERNAL_POSSIBLE),
        lease_expires_at__lt=now,
    )
    for att in list(stale):
        if att.state in _EXTERNAL_POSSIBLE:
            mark_reconcile_required(
                att, "租约过期且外部可能已创建、本地未记 ID（崩溃窗口）→ 待对账，绝不自动重发")
            continue
        if att.state == ExecutionAttempt.State.STARTING:
            new_no = int(att.attempt_no or 1) + 1
            enqueue(run=att.run, node_key=att.node_key, plan_hash=att.plan_hash,
                    attempt_no=new_no, node=att.node)
            att.state = ExecutionAttempt.State.CANCELLED
            att.error = (att.error or "") + "；租约过期，未提交外部，已重排为 attempt_no=%d" % new_no
            att.lease_owner = ""
            att.lease_expires_at = None
            att.save(update_fields=["state", "error", "lease_owner", "lease_expires_at",
                                    "updated_at"])
            requeued.append(att.job_key)
    return requeued


def pending_jobs() -> list:
    """待派发 job（只读）。"""
    return list(Outbox.objects.filter(state=Outbox.State.PENDING).order_by("id"))


def status(attempt: ExecutionAttempt) -> dict:
    """Attempt 的对外视图（只呈现事实）。"""
    return {
        "id": attempt.id,
        "job_key": attempt.job_key,
        "node_key": attempt.node_key,
        "attempt_no": attempt.attempt_no,
        "state": attempt.state,
        "plan_hash": attempt.plan_hash,
        "fencing_token": attempt.fencing_token,
        "lease_owner": attempt.lease_owner,
        "lease_expires_at": attempt.lease_expires_at.isoformat()
        if attempt.lease_expires_at else None,
        "external_id": attempt.external_id,
        "request_key": attempt.request_key,
        "payload_hash": attempt.payload_hash,
        "heal": attempt.heal or {},
        "error": attempt.error,
        "started_at": attempt.started_at.isoformat() if attempt.started_at else None,
        "finished_at": attempt.finished_at.isoformat() if attempt.finished_at else None,
        "run_id": attempt.run_id,
    }
