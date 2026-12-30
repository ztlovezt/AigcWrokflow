#!/usr/bin/env python
"""P2-06 验收②③：跨 Run 不串用 + 三类拒绝（错 hash / 错 revision / 缺依赖清单）。

**R-1 隔离版**：本脚本**绝不**连生产库 `platform/db.sqlite3`。
它用 `p206_isolation.isolated_db()` 建一个**临时 sqlite 文件库**，
退出时删除（含 -wal/-shm）。脚本启动时会打印自己连的库路径供留档。

覆盖 `[R]` §18 L786 / §14 第 4 条 / 落地解决方案 §10 的验收口径：

| # | 场景 | 期望 |
|---|---|---|
| A1 | 同 hash 跨 Run 锁稿 | Run B 的锁**不能**复用 Run A 的锁；作用域过滤生效 |
| A2 | 同 hash 跨 Run 的 Decision 作用域过滤 | 带作用域的 Decision 不被另一 Run 匹配 |
| B1 | 错 hash | 409 `lock_hash_mismatch` |
| B2 | 错 revision | 409 `lock_revision_conflict` |
| B3 | 缺依赖清单 | 409 `lock_dependency_manifest_missing` |
| B4 | 依赖清单哈希格式非法 | 409 `lock_dependency_manifest_missing` |
| B5 | 依赖清单原文与哈希不符 | 409 `lock_dependency_manifest_mismatch` |
| B6 | CAS 过期（expected_lock_revision 落后） | 409 `lock_revision_stale` |
| C1 | 拒绝后**不覆盖先提交者** | 先提交者的锁行内容一字未改 |
| C2 | 拒绝后**旧 Artifact 不被改写** | Artifact 的 checksum/revision 不变 |

**每条拒绝都打印完整的 409 响应结构**（字段级），供证据留档。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# ---- 隔离：必须先于任何 Django 导入 ----
sys.path.insert(0, str(Path(__file__).resolve().parent))
from p206_isolation import isolated_db, print_isolation_report  # noqa: E402

DEP_HASH = "b" * 64
FAILED: list[str] = []


def _section(title: str) -> None:
    print()
    print("=" * 74)
    print(title)
    print("=" * 74)


def _show_conflict(label: str, exc) -> None:
    print("[%s] 409 响应结构：" % label)
    print(json.dumps(exc.to_response(), ensure_ascii=False, indent=2))


def _expect_conflict(label: str, fn, expect_code: str):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        from core.film_bridge.errors import LockConflict
        if not isinstance(exc, LockConflict):
            print("[%s] 期望 LockConflict，实际 %s: %s"
                  % (label, type(exc).__name__, exc))
            FAILED.append("%s：抛出了非 LockConflict 异常 %s"
                          % (label, type(exc).__name__))
            return None
        _show_conflict(label, exc)
        if exc.reason_code != expect_code:
            FAILED.append("%s：期望 reason_code=%s，实际 %s"
                          % (label, expect_code, exc.reason_code))
        else:
            print(">>> 判定：PASS（reason_code=%s 与预期一致）" % exc.reason_code)
        return exc
    print("[%s] 期望被拒，但实际成功 —— FAIL" % label)
    FAILED.append("%s：未被拒绝" % label)
    return None


def main() -> int:
    with isolated_db(label="p206_rejections") as db_path:
        from core.film_bridge.errors import LockConflict
        from core.film_bridge.lock_service import (
            LockRequest,
            decision_scope_matches,
            find_current_lock,
            lock_draft,
        )
        from core.models import Artifact, CreativeLock, Decision, Run

        print("=" * 74)
        print("P2-06 验收②③：跨 Run 不串用 + 三类拒绝")
        print("=" * 74)
        print_isolation_report(db_path)

        # ------------------------------------------------------------------
        _section("准备：两个 Run + 两个同 hash 的 Artifact")
        CreativeLock.objects.filter(scope__startswith="project_id:proj-rej").delete()
        run_a = Run.objects.create(stage="P2", params={"rej": "A"})
        run_b = Run.objects.create(stage="P2", params={"rej": "B"})
        art_a = Artifact.objects.create(
            run=run_a, type="film_stage", path="out/runs/rej/a.md", checksum="c" * 64)
        art_b = Artifact.objects.create(
            run=run_b, type="film_stage", path="out/runs/rej/b.md", checksum="c" * 64)
        print("Run A=#%d  Artifact A=#%d  hash=%s" % (run_a.id, art_a.id, art_a.checksum[:12]))
        print("Run B=#%d  Artifact B=#%d  hash=%s  （**同 hash**）"
              % (run_b.id, art_b.id, art_b.checksum[:12]))

        def req(art, *, hash_=None, rev=None, dep=DEP_HASH, lock_rev=0, project=None,
                stage="S05"):
            return LockRequest(
                run=art.run, artifact=art,
                project_id=project or "proj-rej", stage=stage,
                expected_hash=art.checksum if hash_ is None else hash_,
                expected_revision=art.revision if rev is None else rev,
                dependency_manifest_hash=dep,
                expected_lock_revision=lock_rev,
            )

        # ------------------------------------------------------------------
        _section("验收②：同 hash 跨 Run 不串用")

        lock_a = lock_draft(req(art_a, project="proj-rej-A"))
        print("Run A 锁稿成功：lock#%d scope=%s target_hash=%s"
              % (lock_a.lock.id, lock_a.lock.scope, lock_a.lock.target_hash[:12]))

        lock_b = lock_draft(req(art_b, project="proj-rej-B"))
        print("Run B 锁稿成功：lock#%d scope=%s target_hash=%s"
              % (lock_b.lock.id, lock_b.lock.scope, lock_b.lock.target_hash[:12]))
        print("两把锁 target_hash 相同？ %s （同 hash，但**分属不同作用域**）"
              % (lock_a.lock.target_hash == lock_b.lock.target_hash))

        current_a = find_current_lock("proj-rej-A", "S05")
        current_b = find_current_lock("proj-rej-B", "S05")
        print("proj-rej-A 的当前锁 id=%s artifact_id=%s run=%s"
              % (current_a.id if current_a else None,
                 current_a.artifact_id if current_a else None,
                 current_a.artifact.run_id if current_a else None))
        print("proj-rej-B 的当前锁 id=%s artifact_id=%s run=%s"
              % (current_b.id if current_b else None,
                 current_b.artifact_id if current_b else None,
                 current_b.artifact.run_id if current_b else None))
        if current_a and current_b and current_a.id == current_b.id:
            FAILED.append("同 hash 跨 Run 串用：两个作用域拿到了同一把锁")
        else:
            print(">>> 判定：PASS（不同作用域 → 不同锁，互不串用）")

        # Decision 侧：带作用域的 Decision 不得跨 Run 匹配
        d_a = Decision.objects.create(
            gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
            target_hash=art_a.checksum, verdict=Decision.Verdict.APPROVE,
            operator="本人", run=run_a, project_id="proj-rej-A", stage="S05")
        d_legacy = Decision.objects.create(
            gate=Decision.Gate.N3, target_type=Decision.TargetType.PLAN,
            target_hash=art_a.checksum, verdict=Decision.Verdict.APPROVE,
            operator="本人")
        print("带作用域 Decision id=%s run=#%s project=%s stage=%s"
              % (d_a.id, d_a.run_id, d_a.project_id, d_a.stage))
        print("存量 Decision   id=%s run=%s project=%r stage=%r（迁移未回填）"
              % (d_legacy.id, d_legacy.run_id, d_legacy.project_id, d_legacy.stage))
        m_a = decision_scope_matches(d_a, run=run_a, project_id="proj-rej-A", stage="S05")
        m_b = decision_scope_matches(d_a, run=run_b, project_id="proj-rej-B", stage="S05")
        m_legacy = decision_scope_matches(d_legacy, run=run_b, project_id="proj-rej-B", stage="S05")
        print("Decision#%s 匹配 RunA/proj-rej-A/S05 → %s" % (d_a.id, m_a))
        print("Decision#%s 匹配 RunB/proj-rej-B/S05 → %s （应为 False）" % (d_a.id, m_b))
        print("存量 Decision#%s 匹配任意作用域 → %s （应为 True：不改变既有行为）"
              % (d_legacy.id, m_legacy))
        if not m_a:
            FAILED.append("Decision 作用域：本作用域应匹配")
        if m_b:
            FAILED.append("Decision 作用域：跨 Run 仍匹配 → 串用")
        if not m_legacy:
            FAILED.append("Decision 作用域：存量行被误拦 → 改变了既有行为")
        if not (m_a and not m_b and m_legacy):
            print(">>> 判定：FAIL")
        else:
            print(">>> 判定：PASS（同 hash 跨 Run 不串用；存量行不受影响）")

        # ------------------------------------------------------------------
        _section("验收③：三类拒绝（错 hash / 错 revision / 缺依赖清单）")

        _expect_conflict(
            "B1 错 hash",
            lambda: lock_draft(req(art_a, hash_="d" * 64, project="proj-rej-A",
                                    lock_rev=lock_a.lock.revision)),
            LockConflict.HASH_MISMATCH)

        _expect_conflict(
            "B2 错 revision",
            lambda: lock_draft(req(art_a, rev=art_a.revision + 7, project="proj-rej-A",
                                    lock_rev=lock_a.lock.revision)),
            LockConflict.REVISION_CONFLICT)

        _expect_conflict(
            "B3 缺依赖清单（空）",
            lambda: lock_draft(req(art_a, dep="", project="proj-rej-A",
                                    lock_rev=lock_a.lock.revision)),
            LockConflict.DEPENDENCY_MANIFEST_MISSING)

        _expect_conflict(
            "B4 依赖清单哈希格式非法",
            lambda: lock_draft(req(art_a, dep="not-a-hash", project="proj-rej-A",
                                    lock_rev=lock_a.lock.revision)),
            LockConflict.DEPENDENCY_MANIFEST_MISSING)

        # B5：给了清单原文但哈希对不上（用 P2-03 的样例清单）
        sample = Path(__file__).resolve().parent / "samples" / "manifest.json"
        manifest = json.loads(sample.read_text(encoding="utf-8"))
        _expect_conflict(
            "B5 依赖清单原文与哈希不符",
            lambda: lock_draft(LockRequest(
                run=art_a.run, artifact=art_a, project_id="proj-rej-A", stage="S05",
                expected_hash=art_a.checksum, expected_revision=art_a.revision,
                dependency_manifest_hash="e" * 64,
                expected_lock_revision=lock_a.lock.revision,
                manifest=manifest)),
            LockConflict.DEPENDENCY_MANIFEST_MISMATCH)

        _expect_conflict(
            "B6 CAS 过期（expected_lock_revision 落后）",
            lambda: lock_draft(req(art_a, project="proj-rej-A", lock_rev=0)),
            LockConflict.LOCK_REVISION_STALE)

        # ------------------------------------------------------------------
        _section("C1 拒绝后不覆盖先提交者")
        before = CreativeLock.objects.get(pk=lock_a.lock.id)
        snapshot = (before.is_current, before.revision, before.target_hash,
                    before.dependency_manifest_hash, before.operator)
        print("先提交者 lock#%d 拒绝前：is_current=%s revision=%s hash=%s dep=%s op=%s"
              % (before.id, snapshot[0], snapshot[1], snapshot[2][:12],
                 snapshot[3][:12], snapshot[4]))
        try:
            lock_draft(req(art_a, hash_="f" * 64, project="proj-rej-A",
                            lock_rev=lock_a.lock.revision))
        except LockConflict:
            pass
        after = CreativeLock.objects.get(pk=lock_a.lock.id)
        snapshot2 = (after.is_current, after.revision, after.target_hash,
                     after.dependency_manifest_hash, after.operator)
        print("先提交者 lock#%d 拒绝后：is_current=%s revision=%s hash=%s dep=%s op=%s"
              % (after.id, snapshot2[0], snapshot2[1], snapshot2[2][:12],
                 snapshot2[3][:12], snapshot2[4]))
        if snapshot != snapshot2:
            FAILED.append("拒绝后先提交者的锁行被改动了")
        else:
            print(">>> 判定：PASS（拒绝未覆盖先提交者）")

        _section("C2 拒绝后旧 Artifact 不被改写")
        art_after = Artifact.objects.get(pk=art_a.id)
        print("Artifact#%d checksum=%s revision=%s（应与拒绝前一致）"
              % (art_after.id, art_after.checksum[:12], art_after.revision))
        if art_after.checksum != art_a.checksum or art_after.revision != art_a.revision:
            FAILED.append("拒绝后 Artifact 被改写")
        else:
            print(">>> 判定：PASS（旧 Artifact 未被改写）")

        print()
        print("=" * 74)
        if FAILED:
            print("总结论：FAIL")
            for f in FAILED:
                print("  - %s" % f)
            return 1
        print("总结论：PASS（跨 Run 不串用；三类拒绝各自可区分；拒绝不覆盖先提交者）")
        print("=" * 74)
        return 0


if __name__ == "__main__":
    sys.exit(main())
