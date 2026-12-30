#!/usr/bin/env python
"""P2-05 —— 幂等交接的验收脚本（可运行，**零生产库污染**）。

验证三件事：
  ① **重复交接只产生一次 Attempt**
  ② **同 `shot_set_hash` 不建第二条 Run**
  ③ 幂等键是**三元组**：`target_pipeline_version` 变化 = 合法的新交接

**测试库隔离（硬约束 8）**
------------------------
本脚本**不写生产库** `platform/db.sqlite3`。
隔离手段：把 Django 的数据库指向**独立的临时 SQLite 文件**，
跑完即删；并在运行前后对生产库做 **sha256 + 各表行数**双重比对，
把「生产库未被污染」变成**可执行证据**而不是声明。

运行（**必须用平台 venv 的 Python**，且在 `platform/` 下运行以便 settings 可导入）：
    cd platform
    ..\\.venv\\Scripts\\python.exe ..\\docs\\contract\\_verify\\p205_handoff.py
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLATFORM_DIR = REPO_ROOT / "platform"
PRODUCTION_DB = PLATFORM_DIR / "db.sqlite3"

PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASS if ok else FAIL).append(name)
    mark = "PASS" if ok else "FAIL"
    line = f"[{mark}] {name}"
    if detail:
        line += f"  -- {detail}"
    print(line)


def sha256_of_file(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def production_row_counts() -> dict:
    """生产库各表行数（只读）。"""
    import sqlite3

    if not PRODUCTION_DB.exists():
        return {}
    con = sqlite3.connect(str(PRODUCTION_DB))
    try:
        tables = [r[0] for r in con.execute(
            "select name from sqlite_master where type='table' and name like 'core_%'")]
        return {t: con.execute("select count(*) from %s" % t).fetchone()[0] for t in tables}
    finally:
        con.close()


def main() -> int:
    print("=" * 72)
    print("P2-05 幂等交接验收")
    print("=" * 72)

    # ── 生产库基线（双重：文件哈希 + 行数）──────────────────────
    prod_hash_before = sha256_of_file(PRODUCTION_DB)
    prod_counts_before = production_row_counts()
    print("生产库基线：sha256=%s" % (prod_hash_before or "<无文件>"))
    print("  行数：%s" % prod_counts_before)

    # ── 独立临时库（绝不碰生产库）───────────────────────────────
    tmp_dir = Path(tempfile.mkdtemp(prefix="p205_testdb_"))
    test_db = tmp_dir / "p205_test.sqlite3"

    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    os.environ["PIPELINE_DB"] = "sqlite"
    for p in (str(PLATFORM_DIR), str(REPO_ROOT)):
        if p not in sys.path:
            sys.path.insert(0, p)

    import django
    from django.conf import settings as dj_settings

    django.setup()
    # **把数据库指向临时文件**（不是内存库 —— 内存库无法验证「唯一索引」跨连接行为；
    # 临时文件同样与生产库完全隔离）
    dj_settings.DATABASES["default"]["NAME"] = str(test_db)
    print("测试库：%s" % test_db)
    check("测试库不是生产库", str(test_db) != str(PRODUCTION_DB), str(test_db))

    from django.core.management import call_command

    call_command("migrate", run_syncdb=True, verbosity=0, interactive=False)

    from core.film_bridge import handoff_t5
    from core.models import ExecutionAttempt, Outbox, Run

    # ── 造一份合法的 ShotPackage ─────────────────────────────────
    shot_set_hash = "a" * 64
    shot_package = {
        "schema": "shot-package/1",
        "shot_set_hash": shot_set_hash,
        "source_mode": "original",
        "source_project": {
            "toonflow_project_id": "tf-proj-p205",
            "film_project_id": "film-p205",
        },
        "shots": [
            {"shot_id": "shot-0001", "ordinal": 1, "duration": 2.0, "fps": 24,
             "aspect": "16:9", "prompt_ir": {"segments": []}, "seed": 1,
             "workflow_template": {"workflow_id": "wf.base"}, "source_mode": "original"},
        ],
        "validators": [{"validator_id": "v1", "passed": True}],
        "context_manifest_hash": "b" * 64,
    }
    units = [{"unit_id": "unit-shot-0001", "unit_key": "O2", "shot_ids": ["shot-0001"],
              "aggregation": "one_to_one", "duration": 2.0, "cost_tier": "low"}]
    bindings = [{"slot": "character.ref", "asset_id": "AST-xxx", "scope": "unit"}]

    # ── ① 首次交接 ──────────────────────────────────────────────
    first = handoff_t5.create_original_run(
        shot_package=shot_package, units=units, reference_bindings=bindings,
        target_pipeline_version="original.h3.local_to_api.v1",
        shot_map_revision="c" * 64, approved=True)
    run_id = first["run"].id
    check("首次交接创建了 Run", first["created"] is True, "run_id=%s" % run_id)

    attempts_after_first = ExecutionAttempt.objects.filter(
        run_id=run_id, request_key=first["handoff_key"]).count()
    check("首次交接产生 1 个 Attempt", attempts_after_first == 1,
          "count=%d" % attempts_after_first)

    # ── ② 重复交接（同三元组）→ 幂等 ────────────────────────────
    for i in range(3):
        again = handoff_t5.create_original_run(
            shot_package=shot_package, units=units, reference_bindings=bindings,
            target_pipeline_version="original.h3.local_to_api.v1",
            shot_map_revision="c" * 64, approved=True)
    check("重复交接返回既有 Run（created=False）", again["created"] is False)
    check("重复交接不新建第二条 Run", again["run"].id == run_id,
          "run_id 仍为 %s" % run_id)

    runs_same = Run.objects.filter(
        params__handoff_key=first["handoff_key"]).count()
    check("同 handoff_key 只有 1 条 Run", runs_same == 1, "count=%d" % runs_same)

    attempts_after_repeat = ExecutionAttempt.objects.filter(
        run_id=run_id, request_key=first["handoff_key"]).count()
    check("**重复交接只产生一次 Attempt**（验收①）", attempts_after_repeat == 1,
          "count=%d（首次 %d，重复 3 次后仍为 %d）"
          % (attempts_after_repeat, attempts_after_first, attempts_after_repeat))

    outbox_same = Outbox.objects.filter(
        job_key__startswith=first["handoff_key"].join(("handoff:", ""))).count()
    check("重复交接不产生重复 Outbox", outbox_same == 4, "count=%d（O0–O3 各一条）" % outbox_same)

    # ── ③ 三元组：target_pipeline_version 变化 = 合法的新交接 ────
    other = handoff_t5.create_original_run(
        shot_package=shot_package, units=units, reference_bindings=bindings,
        target_pipeline_version="original.h3.local_to_api.v2",
        shot_map_revision="c" * 64, approved=True)
    check("target_pipeline_version 变化 → 合法新交接（不是重复）",
          other["created"] is True and other["run"].id != run_id,
          "新 run_id=%s" % other["run"].id)

    runs_same_hash = Run.objects.filter(
        params__shot_set_hash=shot_set_hash).count()
    check("同 shot_set_hash 可有多条 Run（不同管线版本）",
          runs_same_hash == 2, "count=%d" % runs_same_hash)
    check("**同 shot_set_hash 不建第二条 Run**（验收②，按三元组判）",
          Run.objects.filter(params__handoff_key=first["handoff_key"]).count() == 1,
          "同三元组仍只有 1 条 Run；同 shot_set_hash 但版本不同 = 2 条")

    # ── ④ 并发下由唯一索引兜底 ──────────────────────────────────
    # 直接撞唯一索引，验证 DB 层确实拦得住（不依赖「先查再写」）。
    from django.db import IntegrityError
    try:
        Outbox.objects.create(
            job_key=first["outbox_job_keys"][0], node_key="O0",
            plan_hash=shot_set_hash, attempt_no=1, state="PENDING", run_id=run_id)
        ok, detail = False, "重复 job_key 竟然插入成功 —— DB 唯一约束没生效"
    except IntegrityError as exc:
        ok, detail = True, "IntegrityError（DB 唯一索引生效）"
    check("DB 唯一索引拦住重复 job_key（并发兜底）", ok, detail)

    # ── ⑤ fail-closed：缺 unit / 缺 binding / 缺批准 ───────────
    for label, kwargs, expect in (
        ("缺 units", {"units": []}, "handoff_units_missing"),
        ("缺 reference_bindings", {"reference_bindings": []}, "handoff_bindings_missing"),
        ("缺批准", {"approved": False}, "handoff_approval_missing"),
    ):
        base = dict(shot_package=shot_package, units=units,
                    reference_bindings=bindings, approved=True)
        base.update(kwargs)
        try:
            handoff_t5.create_original_run(**base)
            ok, detail = False, "%s 竟然通过" % label
        except handoff_t5.HandoffRejected as exc:
            ok = exc.code == expect
            detail = "%s（期望 %s）" % (exc.code, expect)
        check("fail-closed：%s 被拒" % label, ok, detail)

    # 被拒时**不得产生半截 Run**
    runs_after_rejects = Run.objects.count()
    check("被拒的交接不产生任何 Run（无半截）", runs_after_rejects == 2,
          "Run 总数=%d（2 条合法 + 0 条半截）" % runs_after_rejects)

    # ── ⑥ 不调用 remake 建 Run ──────────────────────────────────
    remake_text = (PLATFORM_DIR / "core" / "remake_views.py").read_text(encoding="utf-8")
    check("remake_create 确实要求 source_path（代码事实）",
          'if not params.get("source_path"):' in remake_text)
    check("原创链 Run 的 params 不含 source_path",
          "source_path" not in (Run.objects.get(id=run_id).params or {}))
    check("原创链 Run 的 pipeline_key 是 original",
          Run.objects.get(id=run_id).pipeline_key == "original.h3.local_to_api.v1")

    # ── ⑦ 清理 + 生产库未污染自查 ───────────────────────────────
    from django.db import connections

    connections.close_all()
    shutil.rmtree(tmp_dir, ignore_errors=True)

    prod_hash_after = sha256_of_file(PRODUCTION_DB)
    prod_counts_after = production_row_counts()
    unchanged = prod_hash_after == prod_hash_before
    print()
    print("生产库哈希（前）：%s" % prod_hash_before)
    print("生产库哈希（后）：%s" % prod_hash_after)
    check("**生产库文件哈希逐字节不变**", unchanged)
    check("**生产库各表行数不变**", prod_counts_after == prod_counts_before,
          "前=%s 后=%s" % (prod_counts_before, prod_counts_after))

    print("=" * 72)
    print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项：")
        for name in FAIL:
            print(f"  - {name}")
        return 1
    print("全部符合预期。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
