"""P1 · 持久执行面可靠性（v3 §8.7）。

验收（Lead 指定的 5 条）：
1. 同一 job_key 重复 enqueue **幂等**；
2. 两个 worker 竞争同一 job **只有一个拿到**；
3. **旧 fencing token 的 commit 被拒绝**；
4. `RECONCILE_REQUIRED` **不会被自动重发**；
5. `release_lease` 后**不再有心跳写**。

外加：外部提交状态机的两条硬约束（调用前必须持久化 request_key + payload_hash；
进 SUBMITTED 必须带 external_id）。
"""
from __future__ import annotations

import threading
import time

from django.test import TransactionTestCase

from core import remake_runner
from core.models import ExecutionAttempt, NodeTask, Outbox, Run

PLAN_HASH = "a" * 64


class P1RunnerTest(TransactionTestCase):
    """持久执行面。"""

    def setUp(self):
        self.run = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={})
        self.node = NodeTask.objects.create(run=self.run, node_key="R0", adapter="x")

    # ---------------------------------------------------------------- ① 幂等
    def test_enqueue_same_job_key_is_idempotent(self):
        a = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                  attempt_no=1, node=self.node)
        b = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                  attempt_no=1, node=self.node)
        self.assertEqual(a.job_key, b.job_key)
        self.assertTrue(a.created)
        self.assertFalse(b.created)
        self.assertEqual(Outbox.objects.filter(job_key=a.job_key).count(), 1)
        self.assertEqual(
            ExecutionAttempt.objects.filter(job_key=a.job_key).count(), 1)
        # 幂等入队后仍可被取件（不会因为「已存在」而丢作业）
        got = remake_runner.claim_job(a.job_key, "w1")
        self.assertIsNotNone(got)
        self.assertEqual(got.state, ExecutionAttempt.State.STARTING)

    def test_different_runs_do_not_collide(self):
        """job_key 必须跨 Run 唯一（node_id 而非 node_key）。"""
        run2 = Run.objects.create(stage="P1", status=Run.Status.RUNNING, params={})
        node2 = NodeTask.objects.create(run=run2, node_key="R0", adapter="x")
        a = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                  attempt_no=1, node=self.node)
        b = remake_runner.enqueue(run=run2, node_key="R0", plan_hash=PLAN_HASH,
                                  attempt_no=1, node=node2)
        self.assertNotEqual(a.job_key, b.job_key)
        self.assertEqual(Outbox.objects.count(), 2)
        self.assertIsNotNone(remake_runner.claim_job(a.job_key, "w1"))
        self.assertIsNotNone(remake_runner.claim_job(b.job_key, "w2"))

    # ---------------------------------------------------------------- ② 竞争
    def test_two_workers_race_only_one_wins(self):
        remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                              attempt_no=1, node=self.node)
        results = []
        lock = threading.Lock()

        def grab(worker_id):
            att = None
            err = None
            # SQLite 是库级写锁：并发写会撞锁。撞锁不等于「没抢到」，
            # 所以重试几次（生产里的 worker 同样要能重试），但**只可能有一个**
            # 最终拿到作业——CAS 保证。
            for _ in range(20):
                try:
                    att = remake_runner.claim_next_job(worker_id)
                    break
                except Exception as exc:  # pragma: no cover - 仅在撞锁时触发
                    err = exc
                    time.sleep(0.05)
            with lock:
                results.append(("ok", worker_id, att, err))

        threads = [threading.Thread(target=grab, args=("w%d" % i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        claimed = [r for r in results if r[0] == "ok" and r[2] is not None]
        self.assertEqual(len(claimed), 1, "两个 worker 只有一个拿到作业：%r" % (results,))
        self.assertEqual(Outbox.objects.get().state, Outbox.State.DISPATCHED)

    # ---------------------------------------------------------------- ③ fencing
    def test_stale_fencing_token_commit_is_rejected(self):
        remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                              attempt_no=1, node=self.node)
        old = remake_runner.claim_job(remake_runner.job_key(self.node, PLAN_HASH, 1), "w1")
        self.assertIsNotNone(old)
        # 模拟 worker 失联后被接管：新的 Attempt 拿到更大的 fencing token
        remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                              attempt_no=2, node=self.node)
        new = remake_runner.claim_job(remake_runner.job_key(self.node, PLAN_HASH, 2), "w2")
        self.assertIsNotNone(new)
        self.assertGreater(new.fencing_token, old.fencing_token)

        ok = remake_runner.commit(old, state=ExecutionAttempt.State.SUCCEEDED,
                                  external_id="ext-late")
        self.assertFalse(ok, "旧 fencing token 的写回必须被拒绝")
        old.refresh_from_db()
        self.assertEqual(old.state, ExecutionAttempt.State.RECONCILE_REQUIRED)
        self.assertNotEqual(old.external_id, "ext-late")
        # 新 Attempt 的写回不受影响
        self.assertTrue(remake_runner.commit(
            new, state=ExecutionAttempt.State.SUCCEEDED, external_id="ext-new"))

    # ---------------------------------------------------------------- ④ 对账
    def test_reconcile_required_is_never_auto_resent(self):
        enq = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        # 调用外部前必须先持久化 request_key + payload_hash
        self.assertTrue(remake_runner.begin_submit(att, "req-1", "b" * 64))
        # 崩溃窗口：外部已创建、本地未记 ID
        remake_runner.mark_reconcile_required(att, "外部已创建、本地未记 ID")
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.RECONCILE_REQUIRED)

        # ① 不会自动重发：既没有待派发作业，也重排不出来
        self.assertIsNone(remake_runner.claim_next_job("w2"))
        self.assertEqual(remake_runner.requeue_expired("recovery"), [])
        self.assertEqual(ExecutionAttempt.objects.filter(
            state=ExecutionAttempt.State.RECONCILE_REQUIRED).count(), 1)
        # ② 同 job_key 再次入队是幂等的（不会造出第二个「重发」）
        again = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                      attempt_no=1, node=self.node)
        self.assertFalse(again.created)
        self.assertEqual(ExecutionAttempt.objects.filter(job_key=enq.job_key).count(), 1)

    def test_submit_requires_request_key_and_external_id(self):
        enq = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        # 没持久化 request_key/payload_hash 就不许进 SUBMITTING
        self.assertFalse(remake_runner.transition_attempt(
            att, ExecutionAttempt.State.SUBMITTING))
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.STARTING)
        self.assertTrue(remake_runner.begin_submit(att, "req-2", "c" * 64))
        # 没有 external_id 就不许进 SUBMITTED
        self.assertFalse(remake_runner.transition_attempt(
            att, ExecutionAttempt.State.SUBMITTED))
        self.assertTrue(remake_runner.record_external_id(att, "ext-1"))
        att.refresh_from_db()
        self.assertEqual(att.state, ExecutionAttempt.State.SUBMITTED)
        self.assertEqual(att.external_id, "ext-1")

    # ---------------------------------------------------------------- ⑤ 释租
    def test_release_lease_stops_heartbeat_writes(self):
        enq = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        self.assertTrue(remake_runner.heartbeat(att))
        att.refresh_from_db()
        expires_before = att.lease_expires_at
        self.assertIsNotNone(expires_before)

        self.assertTrue(remake_runner.release_lease(att))
        att.refresh_from_db()
        self.assertEqual(att.lease_owner, "")
        self.assertIsNone(att.lease_expires_at)

        # 释租之后心跳一律失败，且**不再写库**
        for _ in range(3):
            self.assertFalse(remake_runner.heartbeat(att))
        att.refresh_from_db()
        self.assertIsNone(att.lease_expires_at)
        self.assertEqual(att.lease_owner, "")

    def test_commit_with_tampered_token_is_rejected(self):
        """调用方递上来的令牌必须与当前最大值一致。

        不能改用库里的值去比——否则「把令牌改旧再提交」会被悄悄洗成「最新」。
        """
        enq = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        tampered = ExecutionAttempt.objects.get(id=att.id)
        tampered.fencing_token = att.fencing_token - 1
        self.assertFalse(remake_runner.commit(tampered,
                                              state=ExecutionAttempt.State.SUCCEEDED))
        tampered.refresh_from_db()
        self.assertNotEqual(tampered.state, ExecutionAttempt.State.SUCCEEDED)

    def test_heartbeat_fails_after_fencing_takeover(self):
        enq = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        old = remake_runner.claim_job(enq.job_key, "w1")
        remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                              attempt_no=2, node=self.node)
        remake_runner.claim_job(remake_runner.job_key(self.node, PLAN_HASH, 2), "w2")
        self.assertFalse(remake_runner.heartbeat(old))

    def test_commit_after_release_lease_is_rejected(self):
        enq = remake_runner.enqueue(run=self.run, node_key="R0", plan_hash=PLAN_HASH,
                                    attempt_no=1, node=self.node)
        att = remake_runner.claim_job(enq.job_key, "w1")
        remake_runner.release_lease(att)
        self.assertFalse(remake_runner.commit(att, state=ExecutionAttempt.State.SUCCEEDED))
        att.refresh_from_db()
        self.assertNotEqual(att.state, ExecutionAttempt.State.SUCCEEDED)
