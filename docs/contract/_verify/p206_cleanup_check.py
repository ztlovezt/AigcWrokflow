#!/usr/bin/env python
"""P2-06 R-3 辅助：在**副本**上试跑清理 SQL 并核对期望行数。

用法::

    python docs/contract/_verify/p206_cleanup_check.py [--copy <路径>]

默认把 `platform/db.sqlite3` 复制到 `output/backups/db.sqlite3.p206_cleanuptest.sqlite3`
再在副本上跑 —— **绝不碰生产库**。

跑完打印：
  · 清理后各表行数（与基线库期望值对照）
  · 残留检查（各项都应为 0）
  · 保留下来的真实台账行（确认没误删）
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
PROD_DB = WORKSPACE / "platform" / "db.sqlite3"
BACKUP_DIR = WORKSPACE / "output" / "backups"
SQL_FILE = Path(__file__).resolve().parent / "p206_cleanup.sql"

#: 清理后期望行数（来自基线库 db.sqlite3.bak_20261205_144631）。
EXPECT = {
    "core_decision": 58, "core_artifact": 69, "core_run": 70,
    "core_nodetask": 414, "core_asset": 32, "core_ledgerentry": 18,
    "core_executionattempt": 137, "core_outbox": 137,
    "core_circuitbreaker": 1, "core_creativelock": 0,
}

RESIDUAL_CHECKS = [
    ("artifact 测试 path 残留",
     "select count(*) from core_artifact where path like 'out/runs/p206/%' "
     "or path like 'out/runs/rej/%' or path like 'out/runs/diag/%'"),
    ("decision 带作用域残留",
     "select count(*) from core_decision where run_id is not null "
     "or project_id<>'' or stage<>''"),
    ("run 测试 params 残留",
     "select count(*) from core_run where params like '%\"p206\"%' "
     "or params like '%\"diag\"%' or params like '%\"rej\"%'"),
    ("ledger 测试 task_id 残留",
     "select count(*) from core_ledgerentry where task_id like 'w%_read-then-write' "
     "or task_id like 'w%_pure-write' or task_id like 'i%BEGIN-IMMEDIATE'"),
    ("creativelock 残留", "select count(*) from core_creativelock"),
    ("artifact.revision <> 1", "select count(*) from core_artifact where revision<>1"),
    ("artifact.revision IS NULL", "select count(*) from core_artifact where revision is null"),
    ("decision.run_id NOT NULL",
     "select count(*) from core_decision where run_id is not null"),
    ("decision.project_id 非空",
     "select count(*) from core_decision where project_id<>''"),
    ("decision.stage 非空",
     "select count(*) from core_decision where stage<>''"),
    ("decision.target_revision NOT NULL",
     "select count(*) from core_decision where target_revision is not null"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", default=str(BACKUP_DIR / "db.sqlite3.p206_cleanuptest.sqlite3"))
    args = ap.parse_args()

    copy_path = Path(args.copy)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PROD_DB, copy_path)
    print("副本：%s" % copy_path)
    print("（生产库 %s **未被改动**）" % PROD_DB)
    print()

    conn = sqlite3.connect(str(copy_path))
    print("--- 清理前 ---")
    for t in EXPECT:
        print("  %-24s %d" % (t, conn.execute("select count(*) from %s" % t).fetchone()[0]))
    print()

    conn.executescript(SQL_FILE.read_text(encoding="utf-8"))
    conn.commit()

    print("--- 清理后（期望值来自基线库）---")
    bad = []
    for t, want in EXPECT.items():
        got = conn.execute("select count(*) from %s" % t).fetchone()[0]
        flag = "OK " if got == want else "!! "
        if got != want:
            bad.append("%s: 期望 %d，实际 %d" % (t, want, got))
        print("  %s%-24s %d（期望 %d）" % (flag, t, got, want))
    print()

    print("--- 残留检查（全部应为 0）---")
    for label, sql in RESIDUAL_CHECKS:
        n = conn.execute(sql).fetchone()[0]
        flag = "OK " if n == 0 else "!! "
        if n != 0:
            bad.append("%s: 残留 %d 行" % (label, n))
        print("  %s%-30s %d" % (flag, label, n))
    print()

    print("--- 保留下来的真实台账行（确认未误删）---")
    for r in conn.execute("select id,task_id,date,operator from core_ledgerentry order by id"):
        print("   ", r)
    conn.close()

    print()
    if bad:
        print("结论：FAIL")
        for b in bad:
            print("  - %s" % b)
        return 1
    print("结论：PASS（清理 SQL 在副本上完全正确；生产库未被触碰）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
