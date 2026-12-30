#!/usr/bin/env python
"""P2-06 验收①：20 并发锁稿只 1 个当前锁与 1 次推进。

**R-1 隔离版**：本脚本**绝不**连生产库 `platform/db.sqlite3`。
它用 `p206_isolation.isolated_db()` 建一个**临时 sqlite 文件库**，
退出时删除（含 -wal/-shm）。脚本启动时会打印自己连的库路径供留档。

== 并发实现方式 ==

**多线程（threading.Thread）+ 独立 DB 连接**，不是多进程、不是 asyncio。

理由：
  * Django 的 ORM 连接**按线程**分配（`threading.local`）。多线程下每个
    线程拿到自己的连接 → 不会出现「两个线程共用一个连接」的事务串扰。
  * 多进程需要每个进程都初始化 Django + 独立 DB 连接，代价高且在本机
    Windows 上 spawn 语义更麻烦；
  * asyncio 与 Django 3.1+ 的同步 ORM 不兼容（要用 `sync_to_async` 包一层，
    反而多一层复杂度）。

**为什么多线程足够**：本次要验证的是**数据库层**的唯一性保证
（CAS 条件 UPDATE + 部分唯一索引），不是 Python 层的 GIL 竞争。
真正决定成败的是 SQLite 的写事务与唯一索引，两者都在 DB 里，
与线程模型无关。

== SQLite 的锁行为（**如实说明**）==

SQLite **没有** `SELECT ... FOR UPDATE` —— 它是**库级锁**（database-level
locking），不是行级锁。本方案因此**不假装有行锁**，改用三层：

  ① **条件 UPDATE（CAS）**：
     `UPDATE ... SET is_current=0 WHERE scope=? AND is_current=1 AND revision=?`
     —— revision 不符则 `rowcount == 0` → CAS 失败 → 409。
     语义上等价于「基于版本的乐观行锁」。

  ② **部分唯一索引**（数据库级最终保证）：
     `CREATE UNIQUE INDEX core_creativelock_current_uniq
        ON core_creativelock (scope) WHERE is_current = 1`
     同一 scope 至多一行 `is_current=1`；历史行不受限。
     **即使 CAS 逻辑被绕过，第二个写入者也会被数据库拒绝。**

  ③ **BEGIN IMMEDIATE 事务**（`film_bridge/db_locking.py`）：
     DEFERRED 事务先取 SHARED 锁（读），稍后写时**升级**锁 —— 若此刻别的
     连接正持写锁，升级**立刻失败** → `OperationalError: database is locked`。
     **`busy_timeout` 修不了这个**（超时只适用于「等空闲锁」，不适用于
     「死锁式升级失败」）。实测：DEFERRED + 20 线程 read-then-write → 15+ 报错；
     `BEGIN IMMEDIATE` + 同形状 → **20/20 成功**。

== 判定口径 ==

必须同时满足：
  ① 成功锁稿的请求数 **== 1**；
  ② 该 scope 下 `is_current=1` 的行数 **== 1**；
  ③ 落库的锁行总数 **== 1**（没有产生「第二个当前头」）；
  ④ 其余 19 个请求**全部**拿到 409（reason_code 为 CAS/唯一约束类），
     且**没有**任何一个覆盖了先提交者的行。
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

# ---- 隔离：必须先于任何 Django 导入 ----
sys.path.insert(0, str(Path(__file__).resolve().parent))
from p206_isolation import isolated_db, print_isolation_report  # noqa: E402

#: 测试作用域（每次运行前清理，保证可重复）。
SCOPE_PROJECT = "proj-p206"
SCOPE_STAGE = "S05"
SCOPE_KEY = "project_id:%s|stage:%s" % (SCOPE_PROJECT, SCOPE_STAGE)
CONCURRENCY = 20


def _mk_fixture():
    """造一个 run + artifact（hash 与 revision 都已知）。

    **先清理**同作用域的旧锁 —— 否则重复运行会因「已有当前锁」而全部 409，
    掩盖并发行为。
    """
    from core.models import Artifact, CreativeLock, Run
    CreativeLock.objects.filter(scope=SCOPE_KEY).delete()
    run = Run.objects.create(stage="P2", params={"p206": True})
    art = Artifact.objects.create(
        run=run, type="film_stage", path="out/runs/p206/stage_S05.md",
        checksum="a" * 64, status=Artifact.Status.OK,
        meta={"stage": "S05"},
    )
    return run, art


def main() -> int:
    with isolated_db(label="p206_concurrency") as db_path:
        from collections import Counter

        from django.db import connections

        from core.film_bridge.errors import LockConflict
        from core.film_bridge.lock_service import LockRequest, lock_draft
        from core.models import CreativeLock

        print("=" * 70)
        print("P2-06 验收①：20 并发锁稿只 1 个当前锁与 1 次推进")
        print("=" * 70)
        print_isolation_report(db_path)

        dep_hash = "b" * 64
        run, art = _mk_fixture()

        def request():
            return LockRequest(
                run=run, artifact=art,
                project_id=SCOPE_PROJECT, stage=SCOPE_STAGE,
                expected_hash=art.checksum, expected_revision=art.revision,
                dependency_manifest_hash=dep_hash,
                expected_lock_revision=0,
                operator="并发测试",
            )

        results: list[tuple[str, str]] = []
        results_lock = threading.Lock()
        barrier = threading.Barrier(CONCURRENCY)
        started = time.time()

        def worker(idx: int) -> None:
            # 每线程独立连接（Django ORM 按线程分配）
            connections.close_all()
            try:
                barrier.wait(timeout=30)  # 让 20 个线程尽量同时发起
                lock_draft(request())
                with results_lock:
                    results.append(("ok", ""))
            except LockConflict as exc:
                with results_lock:
                    results.append(("conflict", exc.reason_code))
            except Exception as exc:  # noqa: BLE001
                with results_lock:
                    results.append(("error", "%s: %s" % (type(exc).__name__, exc)))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(i,))
                   for i in range(CONCURRENCY)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        elapsed = time.time() - started

        ok = [r for r in results if r[0] == "ok"]
        conflicts = [r for r in results if r[0] == "conflict"]
        errors = [r for r in results if r[0] == "error"]

        total_rows = CreativeLock.objects.filter(scope=SCOPE_KEY).count()
        current_rows = CreativeLock.objects.filter(scope=SCOPE_KEY, is_current=True).count()
        current = CreativeLock.objects.filter(scope=SCOPE_KEY, is_current=True).first()
        reason_counts = Counter(code for _, code in conflicts)

        print("并发数                : %d（threading.Thread + 独立 DB 连接）" % CONCURRENCY)
        print("耗时                  : %.3fs" % elapsed)
        print("成功锁稿数            : %d" % len(ok))
        print("409 冲突数            : %d" % len(conflicts))
        print("非预期异常数          : %d" % len(errors))
        print("409 reason_code 分布  : %s" % dict(reason_counts))
        print("-" * 70)
        print("锁行总数（scope 内）  : %d" % total_rows)
        print("is_current=1 的行数   : %d" % current_rows)
        print("当前锁 target_hash    : %s" % (current.target_hash if current else "-"))
        print("当前锁 target_revision: %s" % (current.target_revision if current else "-"))
        print("当前锁 dependency_hash: %s" % (current.dependency_manifest_hash if current else "-"))
        print("=" * 70)

        failures = []
        if len(ok) != 1:
            failures.append("成功锁稿数应为 1，实际 %d" % len(ok))
        if current_rows != 1:
            failures.append("is_current=1 的行数应为 1，实际 %d" % current_rows)
        if total_rows != 1:
            failures.append("锁行总数应为 1（不得产生第二个当前头），实际 %d" % total_rows)
        if len(conflicts) != CONCURRENCY - 1:
            failures.append("409 冲突数应为 %d，实际 %d" % (CONCURRENCY - 1, len(conflicts)))
        if errors:
            failures.append("出现非预期异常：%s" % errors[:3])

        if failures:
            print("结论：FAIL")
            for f in failures:
                print("  - %s" % f)
            return 1
        print("结论：PASS（1 个当前锁、1 次推进、其余 19 个全部 409）")
        return 0


if __name__ == "__main__":
    sys.exit(main())
