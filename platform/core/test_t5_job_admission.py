"""作业准入：并发上限 + 同源互斥/复用（2026-12-01）。

**背景（真实事故）**：worker 单实例串行，但**多实例** + **重复 Run** 会让同一
条 32 分钟视频被并发拆解多遍 → CPU 100%、内存 +10GB、机器持续升温。

本文件锁住：
  ① **并发上限**：CPU 密集作业（DECOMPOSE）本机同时最多 N 条；
     第 N+1 个拿不到名额 → 作业**退回等待**（不失败、不丢弃）；
  ② **同源互斥**：同一源视频（内容 sha256 认同）同时只允许一条在拆；
  ③ **同源复用**：同源**已有成功拆解** → 直接复用产物，不拆第二遍；
  ④ **陈旧锁回收**：持有者进程已死（或心跳过旧）→ 锁可被回收，不永久占位；
  ⑤ **非 CPU 密集作业**不受 slot 限流（R5 样片是 GPU 作业，串行在 GPU 侧保证）。
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from django.test import TestCase

from core import job_admission
from core.models import ExecutionAttempt, Outbox, Run


class AdmissionLockTest(TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="t5_adm_"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_slot_limit_blocks_second_worker(self):
        """① 并发上限：第一个占住，第二个拿不到名额。"""
        a1 = job_admission.Admission(self.root, node_key="DECOMPOSE",
                                     worker_id="w1", source_sha="abc")
        a2 = job_admission.Admission(self.root, node_key="DECOMPOSE",
                                     worker_id="w2", source_sha="def")
        self.assertTrue(a1.acquire_slot(limit=1))
        self.assertFalse(a2.acquire_slot(limit=1),
                         "上限 1 时第二个 worker 不应拿到名额")
        a1.release()
        self.assertTrue(a2.acquire_slot(limit=1),
                        "释放后第二个 worker 应能拿到名额")
        a2.release()

    def test_non_cpu_intensive_not_limited(self):
        """⑤ 非 CPU 密集作业不受 slot 限流。"""
        a = job_admission.Admission(self.root, node_key="R5", worker_id="w1")
        self.assertTrue(a.acquire_slot(limit=1))

    def test_source_lock_is_exclusive(self):
        """② 同源互斥：同 sha 第二个拿不到。"""
        a1 = job_admission.Admission(self.root, node_key="DECOMPOSE",
                                     worker_id="w1", source_sha="samesha")
        a2 = job_admission.Admission(self.root, node_key="DECOMPOSE",
                                     worker_id="w2", source_sha="samesha")
        b = job_admission.Admission(self.root, node_key="DECOMPOSE",
                                    worker_id="w3", source_sha="othersha")
        self.assertTrue(a1.acquire_source_lock())
        self.assertFalse(a2.acquire_source_lock(), "同源不得并发")
        self.assertTrue(b.acquire_source_lock(), "不同源应互不影响")
        a1.release()
        self.assertTrue(a2.acquire_source_lock(), "释放后可再获取")
        a2.release()
        b.release()

    def test_stale_lock_is_reaped(self):
        """④ 陈旧锁（持有者进程已死）可被回收。"""
        d = job_admission._lock_dir(self.root)
        path = d / ("source_%s.lock" % ("deadbeef" * 2))
        path.write_text(json.dumps({
            "pid": 999999, "host": os.environ.get("COMPUTERNAME") or "x",
            "heartbeat": time.time() - 99999, "created_at": time.time() - 99999,
        }), encoding="utf-8")
        a = job_admission.Admission(self.root, node_key="DECOMPOSE",
                                    worker_id="w1", source_sha="deadbeef" * 2)
        self.assertTrue(a.acquire_source_lock(),
                        "陈旧锁应被回收后重新取得")
        a.release()

    def test_source_sha_is_content_based(self):
        """认同依据是内容 sha256（路径不同、同内容 → 同 sha）。"""
        p1 = self.root / "a.mp4"
        p2 = self.root / "b.mp4"
        p1.write_bytes(b"same-bytes")
        p2.write_bytes(b"same-bytes")
        s1 = job_admission.source_sha(self.root, str(p1))
        s2 = job_admission.source_sha(self.root, str(p2))
        self.assertEqual(s1, s2)
        self.assertTrue(s1)


class WorkerAdmissionTest(TestCase):
    """worker 侧的准入行为（退回等待 / 复用产物）。

    **注意**：worker 的准入用的是**工作区根**（`settings.WORKSPACE_ROOT`），
    所以测试的源文件与占位锁也必须放在工作区根下——否则测的是另一把锁。
    """

    def setUp(self):
        from django.conf import settings
        self.root = Path(settings.WORKSPACE_ROOT)
        self.tmp = Path(tempfile.mkdtemp(prefix="t5_admw_", dir=str(self.root / "out")))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "video.mp4"
        self.src.write_bytes(b"video-bytes")

    def _run(self, **params):
        p = {"source_path": str(self.src), "material_class": "public"}
        p.update(params)
        return Run.objects.create(stage="P1", status=Run.Status.RUNNING, params=p,
                                 pipeline_key="remake.h3.local_to_api.v1",
                                 pipeline_version=1, definition_snapshot={})

    def _attempt(self, run, node_key="DECOMPOSE"):
        """**按真实流程领件**（claim_job）——领件才有租约与 fencing token，
        而 `commit` 要求租约有效；直接 enqueue 的 Attempt 没有租约，写不回去。"""
        from core import remake_runner
        enq = remake_runner.enqueue(run=run, node_key=node_key,
                                    plan_hash="h" * 64, attempt_no=1)
        att = remake_runner.claim_job(enq.job_key, "test-worker")
        self.assertIsNotNone(att, "领件失败")
        return att

    def test_reuse_existing_breakdown_marks_job_done(self):
        """③ 同源已有成功拆解 → 复用产物、作业成功、不再拆。"""
        from core.management.commands.remake_worker import Command

        # 先造一条「已成功拆解」的历史 Run（同源）
        bd = self.tmp / "bd.json"
        bd.write_text(json.dumps({"shots": [{"index": 1, "start": 0, "end": 1}]}),
                      encoding="utf-8")
        self._run(breakdown_path=str(bd))

        run = self._run()
        att = self._attempt(run)
        cmd = Command()
        admitted = cmd._admit(att)
        att.refresh_from_db()
        self.assertFalse(admitted, "复用时不应再执行（已直接完成）")
        self.assertEqual(att.state, ExecutionAttempt.State.SUCCEEDED)
        run.refresh_from_db()
        self.assertEqual(run.params.get("breakdown_path"), str(bd))

    def test_job_returned_to_queue_when_slot_busy(self):
        """① 拿不到名额 → 作业**退回等待**（不失败、不丢弃）。"""
        from django.conf import settings
        from core.management.commands.remake_worker import Command

        # 先占住名额（**同一把锁**：工作区根下）
        holder = job_admission.Admission(Path(settings.WORKSPACE_ROOT),
                                         node_key="DECOMPOSE",
                                         worker_id="holder", source_sha="x")
        self.assertTrue(holder.acquire_slot(limit=1))
        self.addCleanup(holder.release)

        run = self._run()
        att = self._attempt(run)
        cmd = Command()
        admitted = cmd._admit(att)
        att.refresh_from_db()
        self.assertFalse(admitted)
        self.assertEqual(att.state, ExecutionAttempt.State.QUEUED,
                         "拿不到名额应退回等待，而不是失败")
        row = Outbox.objects.filter(job_key=att.job_key).first()
        self.assertIsNotNone(row)
        self.assertEqual(row.state, Outbox.State.PENDING,
                         "退回后 outbox 应回到待派发")
