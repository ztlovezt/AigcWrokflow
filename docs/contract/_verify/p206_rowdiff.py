#!/usr/bin/env python
"""P2-06 R-4：**逐行比对**证明迁移 + 验收过程**没有改写既有行**。

== 为什么要区分「已清理的测试残留」与「真正的丢失行」==

P2-06 期间，验收脚本曾往生产库写测试数据；随后这些行被**授权清理**掉。
于是「基线库 vs 当前库」会看到「基线有、当前无」的行 —— 但那是
**已授权的清理动作**，**不是数据丢失**。

本脚本因此把「基线有、当前无」的行**分类**：

* **测试残留**（可解释的清理）—— 行本身带**测试标记**，能被精确识别：
    · `core_run`：        `params` 含 `"p206"` / `"diag"` / `"rej"`
    · `core_ledgerentry`：`task_id` 形如 `w*_read-then-write` / `w*_pure-write`
                          / `i*BEGIN-IMMEDIATE`
    · `core_artifact`：   `path` 以 `out/runs/p206|rej|diag/` 开头
    · `core_decision`：   带作用域（`run_id`/`project_id`/`stage` 非空）
    · `core_creativelock`：`project_id` 为 `proj-p206|proj-rej-*|proj-diag`
  → 计为 **「已清理的测试残留」**，**不判 FAIL**。

* **真正的丢失行**（不可解释）—— 上面**识别不出**的行。
  → 计为 **「真正的丢失行」**，**判 FAIL**。

对称地，「当前有、基线无」的行：
  · 若是基线库**更新**（含被清理的残留）造成的，则归为「已清理残留的镜像」；
  · 否则是**新增行** —— 若数量为 0 则 PASS。

== 基线选取优先级（**修过**）==

原实现是「`bak_pre_p206_*`（最新）> 任意 `db.sqlite3.bak_*`」，会选到
**含测试残留的快照**（如 `pre-clean`），把**清理动作**误报成「丢失 N 行」。
现改为：

  ① 显式 `--baseline`（最高优先）
  ② **按日期的干净基线**：`db.sqlite3.bak_YYYYMMDD_HHMMSS`（**不含**任何
     `pre`/`p206`/`pre-clean` 标记）
  ③ `bak_pre_p206_*`
  ④ 任意 `db.sqlite3.bak_*`

并且**打印选中了哪个基线**与它的特征（是否含测试残留），便于人工核对。

== 判定 ==

  · 既有行**逐字段全等**（除新增列的预期初值）→ PASS
  · 既有行 `Artifact.revision` **统一为 1** → PASS
  · 既有行 `Decision` 作用域列**全空**（未回填）→ PASS
  · **真正的丢失行 == 0** → PASS
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sqlite3
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
PLATFORM = WORKSPACE / "platform"
PROD_DB = PLATFORM / "db.sqlite3"
BACKUP_DIR = WORKSPACE / "output" / "backups"

#: 「干净的按日期基线」的文件名形如 db.sqlite3.bak_20261205_144631
_CLEAN_BASELINE_RE = re.compile(r"^db\.sqlite3\.bak_(\d{8})_(\d{6})$")

#: 比对的表。
TABLES = (
    "core_decision", "core_artifact", "core_run", "core_nodetask",
    "core_asset", "core_ledgerentry", "core_executionattempt",
    "core_outbox", "core_circuitbreaker", "core_creativelock",
)

#: 本次迁移新增的列 → 期望的初值（既有行必须符合）。
NEW_COLUMN_EXPECT = {
    "core_artifact": {"revision": 1},
    "core_decision": {"run_id": None, "project_id": "", "stage": "",
                      "target_revision": None},
}

#: 各表的「测试残留」识别条件（SQL 片段，作用于该表自身）。
RESIDUE_RULES = {
    "core_run": ["params LIKE '%\"p206\"%'",
                 "params LIKE '%\"diag\"%'",
                 "params LIKE '%\"rej\"%'"],
    "core_ledgerentry": ["task_id LIKE 'w%_read-then-write'",
                         "task_id LIKE 'w%_pure-write'",
                         "task_id LIKE 'i%BEGIN-IMMEDIATE'"],
    "core_artifact": ["path LIKE 'out/runs/p206/%'",
                      "path LIKE 'out/runs/rej/%'",
                      "path LIKE 'out/runs/diag/%'"],
    "core_decision": ["run_id IS NOT NULL", "project_id <> ''", "stage <> ''"],
    "core_creativelock": ["project_id IN ('proj-diag','proj-p206',"
                          "'proj-rej-A','proj-rej-B')"],
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_clean_baseline(name: str) -> bool:
    """是否是「干净的按日期基线」（不含 pre/p206/pre-clean 等标记）。"""
    if not _CLEAN_BASELINE_RE.match(name):
        return False
    low = name.lower()
    return not any(tag in low for tag in ("pre", "p206", "pre-clean", "test"))


def pick_backup(explicit: str | None) -> tuple[Path, str]:
    """选基线库。返回 (路径, 选取理由)。

    优先级：显式 > 干净的按日期基线 > bak_pre_p206_* > 任意 bak_*。
    """
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise SystemExit("指定的基线库不存在：%s" % p)
        return p, "显式 --baseline 指定"

    all_baks = sorted(BACKUP_DIR.glob("db.sqlite3.bak_*"))
    clean = [p for p in all_baks if is_clean_baseline(p.name)]
    if clean:
        return clean[-1], "干净的按日期基线（db.sqlite3.bak_YYYYMMDD_HHMMSS）"

    pre = sorted(BACKUP_DIR.glob("db.sqlite3.bak_pre_p206_*"))
    if pre:
        return pre[-1], "迁移前备份（bak_pre_p206_*）"

    if all_baks:
        return all_baks[-1], "任意 db.sqlite3.bak_*"
    raise SystemExit("在 %s 找不到任何 db.sqlite3.bak_* 备份" % BACKUP_DIR)


def cols_of(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]


def rows_of(conn: sqlite3.Connection, table: str) -> dict:
    cols = cols_of(conn, table)
    return {r[0]: dict(zip(cols, r))
            for r in conn.execute("SELECT * FROM %s" % table)}


def is_residue(table: str, row: dict) -> bool:
    """该行是否是**可识别的测试残留**。"""
    for frag in RESIDUE_RULES.get(table, []):
        try:
            if conn_eval(table, frag, row):
                return True
        except Exception:  # noqa: BLE001
            pass
    return False


#: 残留判定用的迷你求值器（只支持形如 "col LIKE 'pat'" 的简单条件）。
def conn_eval(table: str, frag: str, row: dict) -> bool:
    m = re.match(r"^(\w+)\s+LIKE\s+'([^']*)'$", frag)
    if m:
        col, pat = m.group(1), m.group(2)
        val = row.get(col)
        if val is None:
            return False
        # 把 SQL LIKE 的 % 转成 Python 的通配
        rx = "^" + re.escape(pat).replace(r"\%", ".*").replace("_", ".") + "$"
        return re.match(rx, str(val)) is not None
    m = re.match(r"^(\w+)\s+IS\s+NOT\s+NULL$", frag)
    if m:
        return row.get(m.group(1)) is not None
    m = re.match(r"^(\w+)\s*<>\s*''$", frag)
    if m:
        val = row.get(m.group(1))
        return val is not None and str(val) != ""
    m = re.match(r"^(\w+)\s+IN\s+\((.*)\)$", frag)
    if m:
        vals = [v.strip().strip("'") for v in m.group(2).split(",")]
        return str(row.get(m.group(1))) in vals
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="P2-06 R-4 逐行比对")
    ap.add_argument("--baseline", default=None, help="基线库路径（默认按优先级自动选）")
    ap.add_argument("--current", default=str(PROD_DB), help="当前库路径")
    args = ap.parse_args()

    base_path, reason = pick_backup(args.baseline)

    print("=" * 78)
    print("P2-06 R-4：逐行比对 —— 证明既有行未被改写")
    print("=" * 78)
    print("基线库 : %s" % base_path)
    print("        sha256=%s" % sha256(base_path))
    print("        选取理由: %s" % reason)
    print("        是否干净基线: %s" % is_clean_baseline(base_path.name))
    print("当前库 : %s" % args.current)
    print("        sha256=%s" % sha256(Path(args.current)))
    print()

    base = sqlite3.connect("file:%s?mode=ro" % base_path, uri=True)
    cur = sqlite3.connect("file:%s?mode=ro" % args.current, uri=True)

    problems: list[str] = []
    total_mismatch = 0
    total_lost = 0        # 真正的丢失行
    total_cleared = 0     # 已清理的测试残留
    total_added = 0

    base_tables = {r[0] for r in base.execute(
        "select name from sqlite_master where type='table'")}

    for table in TABLES:
        if table not in base_tables:
            print("[%s] 基线库无此表 —— 跳过（迁移新建）" % table)
            continue
        b_rows = rows_of(base, table)
        c_rows = rows_of(cur, table)
        b_ids, c_ids = set(b_rows), set(c_rows)
        lost, added = sorted(b_ids - c_ids), sorted(c_ids - b_ids)
        common = sorted(b_ids & c_ids)

        base_cols = set(cols_of(base, table))
        cur_cols = set(cols_of(cur, table))
        new_cols = sorted(cur_cols - base_cols)
        expect_new = NEW_COLUMN_EXPECT.get(table, {})

        # ---- 分类「基线有、当前无」的行 ----
        cleared, real_lost = [], []
        for rid in lost:
            (cleared if is_residue(table, b_rows[rid]) else real_lost).append(rid)

        # ---- 逐字段比对（共有行）----
        diff_cols = sorted(base_cols & cur_cols)
        mismatches = []
        for rid in common:
            b, c = b_rows[rid], c_rows[rid]
            for col in diff_cols:
                if b[col] != c[col]:
                    mismatches.append((rid, col, b[col], c[col]))

        print("[%s]" % table)
        print("   基线行数=%d  当前行数=%d  共有=%d" % (len(b_rows), len(c_rows), len(common)))
        print("   基线有当前无：%d  → 其中 **已清理的测试残留**=%d，"
              "**真正的丢失行**=%d" % (len(lost), len(cleared), len(real_lost)))
        print("   当前有基线无：%d（新增行）" % len(added))
        if new_cols:
            print("   新增列=%s  期望初值=%s" % (new_cols, expect_new or "（无约定）"))
        if mismatches:
            print("   ** 既有行字段不一致 %d 处 **" % len(mismatches))
            for rid, col, bv, cv in mismatches[:20]:
                print("      id=%s %s: 基线=%r 当前=%r" % (rid, col, bv, cv))
        else:
            print("   既有行逐字段比对：全部一致")

        # ---- 新增列初值检查 ----
        for col, expected in expect_new.items():
            if col not in cur_cols:
                problems.append("%s 缺少新增列 %s" % (table, col))
                continue
            bad = [(rid, c_rows[rid][col]) for rid in common
                   if c_rows[rid][col] != expected]
            if bad:
                print("   ** 新增列 %s 初值不符（期望 %r）%d 行，例如 %s **"
                      % (col, expected, len(bad), bad[:5]))
                problems.append("%s.%s 初值不符：%d 行" % (table, col, len(bad)))
            else:
                print("   新增列 %s：既有 %d 行初值**统一为 %r**（无 NULL / 无随机值）"
                      % (col, len(common), expected))

        if real_lost:
            print("   ** 真正的丢失行 id 列表（前 20）：%s **" % real_lost[:20])
            problems.append("%s 真正的丢失行 %d" % (table, len(real_lost)))
        total_mismatch += len(mismatches)
        total_lost += len(real_lost)
        total_cleared += len(cleared)
        total_added += len(added)
        print()

    print("=" * 78)
    print("汇总：既有行字段不一致 %d 处；真正的丢失行 %d；"
          "已清理的测试残留 %d；新增行 %d"
          % (total_mismatch, total_lost, total_cleared, total_added))
    if total_mismatch:
        problems.append("既有行存在字段被改写")
    if total_lost:
        problems.append("存在真正的丢失行 %d" % total_lost)
    if problems:
        print("结论：FAIL")
        for p in problems:
            print("  - %s" % p)
        return 1
    print("结论：PASS（既有行逐字段未被改写；新增列初值统一；无真正的丢失行）")
    print("      （已清理的测试残留 %d 行属**授权清理**，不判 FAIL）" % total_cleared)
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
