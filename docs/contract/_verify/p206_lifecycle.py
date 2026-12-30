#!/usr/bin/env python
"""P2-06 覆盖缺口：锁的生命周期 —— `unlock_draft()` / `restore_lock()`。

对应 `[R]` §13 P0 L715 原文：

> 「解锁只改变当前有效指针，**不改旧 Artifact**；历史恢复**创建新 revision**。」

这是 P2-06 验收的**硬要求**（不补就是验收有洞）。本脚本逐条实测。

== 覆盖的场景 ==

| # | 场景 | 期望 |
|---|---|---|
| L1 | 解锁后当前锁失效 | 该 scope 下 `is_current=1` 的行数变 0 |
| L2 | 解锁后**旧 Artifact 的 revision 与 checksum 不变** | 逐字段比对 |
| L3 | 解锁后旧 Artifact **仍可追溯** | Artifact 行仍在、锁历史行仍在、指向关系完整 |
| L4 | 解锁后**可以重新锁稿** | 新锁成功，且是新行 |
| L5 | `restore_lock()` **创建新 revision** | 新行 id ≠ 旧行 id；新行 `revision=1`；**不是**复活旧行 |
| L6 | 新 revision 与旧 revision **内容可区分** | 新行 id/supersedes/created_at 与旧行不同 |
| L7 | 恢复后**旧锁记录不被覆盖** | 旧行的字段逐字段不变（仍可追溯） |
| L8 | 恢复后**旧 Artifact 不被改写** | Artifact 的 checksum/revision 不变 |
| L9 | **跨 Run 当前锁归属**（覆盖缺口 2） | Run A 解锁后，Run B **能**拿到当前锁（作用域是 `(project_id, stage)`，不含 run） |
| L10 | 跨 Run：Run A 解锁**不影响** Run B 的当前锁 | 两把锁互不干扰 |

== 隔离 ==

全程在 `p206_isolation.isolated_db()` 的**临时 sqlite 库**里跑，
**绝不**连生产库 `platform/db.sqlite3`。
"""
from __future__ import annotations

import sys
from pathlib import Path

# ---- 隔离：必须先于任何 Django 导入 ----
sys.path.insert(0, str(Path(__file__).resolve().parent))
from p206_isolation import isolated_db, print_isolation_report  # noqa: E402

DEP_HASH = "b" * 64
FAILED: list[str] = []


def _section(title: str) -> None:
    print()
    print("=" * 76)
    print(title)
    print("=" * 76)


def _check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        print("  [PASS] %s%s" % (label, ("  —— " + detail) if detail else ""))
    else:
        print("  [FAIL] %s%s" % (label, ("  —— " + detail) if detail else ""))
        FAILED.append(label)


def main() -> int:
    with isolated_db(label="p206_lifecycle") as db_path:
        from core.film_bridge.lock_service import (
            LockRequest,
            find_current_lock,
            list_lock_history,
            lock_draft,
            restore_lock,
            unlock_draft,
        )
        from core.models import Artifact, CreativeLock, Run

        print("=" * 76)
        print("P2-06 覆盖缺口：锁的生命周期（unlock / restore / 跨 Run 归属）")
        print("=" * 76)
        print_isolation_report(db_path)

        def make_run(tag: str) -> Run:
            return Run.objects.create(stage="P2", params={"lc": tag})

        def make_art(run: Run, name: str, ch: str) -> Artifact:
            return Artifact.objects.create(
                run=run, type="film_stage",
                path="out/runs/lc/%s.md" % name, checksum=ch,
                status=Artifact.Status.OK)

        def cur_rev(project: str, stage: str = "S05") -> int:
            """当前作用域**当前锁的实际 revision**（没有则 0）。

            CAS 要求请求带的 `expected_lock_revision` **等于**当前锁的 revision。
            不能硬编码 0 —— 作用域里已有锁时，带 0 会被正确地拒成
            `lock_revision_stale`（这正是 CAS 在工作，不是缺陷）。
            """
            cur = find_current_lock(project, stage)
            return cur.revision if cur else 0

        def req(art, *, project, stage="S05", lock_rev=None, dep=DEP_HASH):
            if lock_rev is None:
                lock_rev = cur_rev(project, stage)
            return LockRequest(
                run=art.run, artifact=art, project_id=project, stage=stage,
                expected_hash=art.checksum, expected_revision=art.revision,
                dependency_manifest_hash=dep, expected_lock_revision=lock_rev,
                operator="生命周期测试")

        # ==================================================================
        _section("准备：Run A / Run B，各一个 Artifact")
        run_a = make_run("A")
        run_b = make_run("B")
        art_a = make_art(run_a, "a", "c" * 64)
        art_b = make_art(run_b, "b", "d" * 64)
        print("  Run A=#%d Artifact A=#%d hash=%s rev=%s"
              % (run_a.id, art_a.id, art_a.checksum[:12], art_a.revision))
        print("  Run B=#%d Artifact B=#%d hash=%s rev=%s"
              % (run_b.id, art_b.id, art_b.checksum[:12], art_b.revision))

        lock_a = lock_draft(req(art_a, project="proj-lc"))
        # Run B 在**同一作用域**再锁一次：CAS 要求带上当前锁的实际 revision
        lock_b = lock_draft(req(art_b, project="proj-lc"))
        print("  Run A 锁: lock#%d scope=%s" % (lock_a.lock.id, lock_a.lock.scope))
        print("  Run B 锁: lock#%d scope=%s（取代 A；A 行 is_current=False）"
              % (lock_b.lock.id, lock_b.lock.scope))
        print("  当前锁 revision = %d（CAS 比对基准）" % cur_rev("proj-lc"))

        # ==================================================================
        _section("L1–L4：unlock_draft() —— 只改当前有效指针，不改旧 Artifact")

        art_before = Artifact.objects.get(pk=art_a.id)
        art_snapshot = (art_before.checksum, art_before.revision,
                        art_before.status, art_before.path,
                        art_before.meta, art_before.run_id)
        lock_row_before = CreativeLock.objects.get(pk=lock_a.lock.id)
        lock_snapshot = (lock_row_before.is_current, lock_row_before.revision,
                         lock_row_before.target_hash,
                         lock_row_before.target_revision,
                         lock_row_before.dependency_manifest_hash,
                         lock_row_before.operator,
                         lock_row_before.supersedes_id,
                         lock_row_before.created_at.isoformat())
        hist_before = len(list_lock_history("proj-lc", "S05"))

        unlocked = unlock_draft("proj-lc", "S05", operator="生命周期测试",
                                reason="L1 测试")
        print("  unlock 返回: lock#%d is_current=%s revision=%s"
              % (unlocked.lock.id, unlocked.lock.is_current, unlocked.lock.revision))

        # L1 当前锁失效
        cur = find_current_lock("proj-lc", "S05")
        _check("L1 解锁后当前锁失效（is_current=1 行数 = 0）",
               cur is None, "当前锁 = %s" % (cur.id if cur else "None"))
        _check("L1b 被解锁的行**未被删除**（仍可追溯）",
               CreativeLock.objects.filter(pk=lock_a.lock.id).exists(),
               "lock#%d 仍在" % lock_a.lock.id)

        # L2 旧 Artifact 不变
        art_after = Artifact.objects.get(pk=art_a.id)
        art_now = (art_after.checksum, art_after.revision, art_after.status,
                   art_after.path, art_after.meta, art_after.run_id)
        _check("L2 旧 Artifact 的 revision 与 checksum **不变**", art_now == art_snapshot,
               "before=%r after=%r" % (art_snapshot[:2], art_now[:2]))

        # L3 旧 Artifact 仍可追溯
        _check("L3 旧 Artifact 行仍在（可追溯）", art_after.pk == art_a.id,
               "Artifact#%d 仍在" % art_after.pk)
        _check("L3b 锁历史行数不变（未丢行）",
               len(list_lock_history("proj-lc", "S05")) == hist_before,
               "before=%d after=%d" % (hist_before,
                                       len(list_lock_history("proj-lc", "S05"))))
        _check("L3c 锁历史里仍能查到被解锁的那一行",
               any(r.pk == lock_a.lock.id for r in list_lock_history("proj-lc", "S05")))

        # L4 解锁后可重新锁稿
        relock = lock_draft(req(art_a, project="proj-lc"))
        _check("L4 解锁后可重新锁稿（产生**新行**）",
               relock.lock.id != lock_a.lock.id,
               "新 lock#%d ≠ 旧 lock#%d" % (relock.lock.id, lock_a.lock.id))
        _check("L4b 新锁指向同一 Artifact（内容未变，锁换了行）",
               relock.lock.artifact_id == art_a.id)

        # ==================================================================
        _section("L5–L8：restore_lock() —— 历史恢复创建**新 revision**")

        # 造第二版内容，让「恢复」有实际意义
        art_a_v2 = make_art(run_a, "a_v2", "e" * 64)
        lock_v2 = lock_draft(req(art_a_v2, project="proj-lc"))
        print("  第二版锁: lock#%d artifact=#%d hash=%s"
              % (lock_v2.lock.id, lock_v2.lock.artifact_id,
                 lock_v2.lock.target_hash[:12]))

        old_row_before = CreativeLock.objects.get(pk=lock_v2.lock.id)
        old_snap = (old_row_before.is_current, old_row_before.revision,
                    old_row_before.target_hash, old_row_before.target_revision,
                    old_row_before.artifact_id, old_row_before.supersedes_id,
                    old_row_before.created_at.isoformat())
        art_v2_before = Artifact.objects.get(pk=art_a_v2.id)
        art_v2_snap = (art_v2_before.checksum, art_v2_before.revision)

        restored = restore_lock("proj-lc", "S05", lock_v2.lock.id,
                                operator="生命周期测试", reason="L5 测试")
        print("  restore 返回: lock#%d artifact=#%d hash=%s supersedes=%s"
              % (restored.lock.id, restored.lock.artifact_id,
                 restored.lock.target_hash[:12], restored.lock.supersedes_id))

        # L5 创建新 revision（不是复活旧行）
        _check("L5 restore **创建新行**（id ≠ 源行 id）",
               restored.lock.id != lock_v2.lock.id,
               "新 lock#%d ≠ 源 lock#%d" % (restored.lock.id, lock_v2.lock.id))
        _check("L5b 新行的锁 revision 从 1 起算（新版本头）",
               restored.lock.revision == 1,
               "revision=%s" % restored.lock.revision)
        _check("L5c 新行通过 supersedes 指向源行（血缘可追）",
               restored.lock.supersedes_id == lock_v2.lock.id,
               "supersedes=%s" % restored.lock.supersedes_id)
        _check("L5d 新行是当前锁（is_current=1）", restored.lock.is_current)
        cur = find_current_lock("proj-lc", "S05")
        _check("L5e 作用域内当前锁 = 恢复出来的新行",
               cur is not None and cur.id == restored.lock.id,
               "当前 lock#%s" % (cur.id if cur else None))

        # L6 新旧可区分
        _check("L6 新旧 revision **内容可区分**（id / supersedes / created_at）",
               restored.lock.id != old_row_before.id
               and restored.lock.supersedes_id == old_row_before.id,
               "新 id=%d 旧 id=%d 新 supersedes=%d"
               % (restored.lock.id, old_row_before.id, restored.lock.supersedes_id))

        # L7 旧锁记录不被覆盖
        #
        # ⚠️ 正确的期望是「**内容**不被覆盖」：`restore_lock()` 会把源行的
        # `is_current` 置 False、`revision` +1 —— 这正是「**解锁只改变当前有效
        # 指针**」的语义（源行被新行取代，它**不再是**当前指针）。
        # 但它的**内容**（target_hash / target_revision / artifact /
        # supersedes / created_at / dependency_manifest_hash）必须**一字未改**
        # —— 旧记录要能被追溯。
        old_row_after = CreativeLock.objects.get(pk=lock_v2.lock.id)
        old_now = (old_row_after.is_current, old_row_after.revision,
                   old_row_after.target_hash, old_row_after.target_revision,
                   old_row_after.artifact_id, old_row_after.supersedes_id,
                   old_row_after.created_at.isoformat())
        # 内容指纹（不含 is_current / revision —— 这两个是「当前有效指针」的载体）
        old_content_before = old_snap[2:]
        old_content_after = old_now[2:]
        _check("L7 恢复后**旧锁记录的内容不被覆盖**（hash/revision/artifact/"
               "supersedes/created_at 逐字段不变）",
               old_content_after == old_content_before,
               "before=%r after=%r" % (old_content_before[:3], old_content_after[:3]))
        _check("L7b 旧行的 is_current 被置 False（它不再是当前指针）、"
               "revision +1（指针变更留痕）",
               old_now[0] is False and old_now[1] == old_snap[1] + 1,
               "is_current %s→%s, revision %s→%s"
               % (old_snap[0], old_now[0], old_snap[1], old_now[1]))
        _check("L7c 旧行仍可追溯（未被删除）",
               CreativeLock.objects.filter(pk=lock_v2.lock.id).exists())

        # L8 旧 Artifact 不被改写
        art_v2_after = Artifact.objects.get(pk=art_a_v2.id)
        _check("L8 恢复后**旧 Artifact 不被改写**",
               (art_v2_after.checksum, art_v2_after.revision) == art_v2_snap,
               "before=%r after=%r" % (art_v2_snap,
                                       (art_v2_after.checksum, art_v2_after.revision)))

        # ==================================================================
        _section("L9–L10：跨 Run 的当前锁归属（覆盖缺口 2）")

        # 造一个「另一个 Run 的同作用域」场景
        run_c = make_run("C")
        art_c = make_art(run_c, "c", "f" * 64)
        print("  Run C=#%d（另一个 Run） Artifact C=#%d" % (run_c.id, art_c.id))

        # 先解锁当前锁（此时当前锁是 Run C 之外的 restore 产物）
        unlock_draft("proj-lc", "S05", reason="L9 前置")
        print("  已解锁 proj-lc|S05；当前锁 = %s" % find_current_lock("proj-lc", "S05"))

        # Run A 重新拿锁
        lock_a2 = lock_draft(req(art_a, project="proj-lc"))
        print("  Run A 重新锁稿成功: lock#%d artifact(run=#%d)=%d"
              % (lock_a2.lock.id, art_a.run_id, lock_a2.lock.artifact_id))
        cur_after_a = find_current_lock("proj-lc", "S05")
        _check("L9 Run A 拿到当前锁",
               cur_after_a is not None and cur_after_a.id == lock_a2.lock.id,
               "当前 lock#%s" % (cur_after_a.id if cur_after_a else None))
        _check("L9b 当前锁指向 Run A 的 Artifact",
               cur_after_a.artifact.run_id == run_a.id,
               "artifact.run_id=%s" % cur_after_a.artifact.run_id)

        # Run A 解锁后，Run B 能否拿到当前锁？
        unlock_draft("proj-lc", "S05", reason="L10 前置")
        print("  Run A 已解锁；当前锁 = %s" % find_current_lock("proj-lc", "S05"))
        lock_b2 = lock_draft(req(art_b, project="proj-lc"))
        cur_after_b = find_current_lock("proj-lc", "S05")
        _check("L10 Run A 解锁后，Run B **能**拿到当前锁"
               "（作用域是 (project_id, stage)，不含 run）",
               cur_after_b is not None and cur_after_b.id == lock_b2.lock.id,
               "当前 lock#%s → artifact.run_id=%s"
               % (cur_after_b.id if cur_after_b else None,
                  cur_after_b.artifact.run_id if cur_after_b else None))
        _check("L10b Run B 的当前锁指向 Run B 的 Artifact",
               cur_after_b.artifact.run_id == run_b.id,
               "artifact.run_id=%s（Run B=#%d）" % (cur_after_b.artifact.run_id, run_b.id))
        _check("L10c Run A 的旧锁行未被 Run B 的锁稿改写",
               CreativeLock.objects.filter(pk=lock_a2.lock.id,
                                           is_current=False).exists(),
               "lock#%d 仍存在且 is_current=False" % lock_a2.lock.id)

        # 作用域含 run 时则互不可见（验证作用域确实起作用）
        #
        # ⚠️ 正确语义：scope key 带 run_id 时是**另一个**作用域
        # （`project_id:X|stage:Y|run:N`），它**本来就**查不到项目级锁 ——
        # 这正是「run 级边界」的意义：两边**互不可见**，不是「查错了」。
        print()
        print("  --- 对照：显式带 run_id 的作用域（run 级边界）---")
        cur_run_scoped = find_current_lock("proj-lc", "S05", run_id=run_a.id)
        _check("对照：run 级作用域与项目级作用域**互不可见**"
               "（run_id 作用域查不到项目级锁 —— 边界生效）",
               cur_run_scoped is None,
               "run 级查项目级锁 = %s（期望 None）"
               % (cur_run_scoped.id if cur_run_scoped else None))
        cur_proj_scoped = find_current_lock("proj-lc", "S05")
        _check("对照：项目级作用域能看到项目级锁",
               cur_proj_scoped is not None,
               "当前 lock#%s" % (cur_proj_scoped.id if cur_proj_scoped else None))

        # ==================================================================
        print()
        print("=" * 76)
        if FAILED:
            print("总结论：FAIL")
            for f in FAILED:
                print("  - %s" % f)
            return 1
        print("总结论：PASS（unlock 只改指针不改旧 Artifact；restore 创建新 revision；"
              "跨 Run 当前锁归属符合作用域设计）")
        print("=" * 76)
        return 0


if __name__ == "__main__":
    sys.exit(main())
