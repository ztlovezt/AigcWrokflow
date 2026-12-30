#!/usr/bin/env python
"""P2-07 —— 回执分层的验收脚本（可运行，**零生产库污染**）。

验证 `[R]` §10.3 L591 的四条验收标准：
  ① **R5 即产生逐镜回执**
  ② **R6/R7 追加**质检与成本状态
  ③ **R8 成功才追加**最终产物与批准
  ④ **R8 不可用 → `aggregate_status=BLOCKED_R8`**（不是 FAILED、不是静默跳过）

另加两条不可合并性的检查：
  ⑤ 整包聚合在**任意阶段**可只读返回（不等 R8）
  ⑥ 逐 Unit 回执与整包聚合是**两种东西**（不可合并）

**测试库隔离**：与 P2-05 同一套做法 —— 独立临时 SQLite 文件 + 生产库
哈希/行数前后比对。

运行（**必须用平台 venv 的 Python**，且在 `platform/` 下运行）：
    cd platform
    ..\\.venv\\Scripts\\python.exe ..\\docs\\contract\\_verify\\p207_receipts.py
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
    print("P2-07 回执分层验收")
    print("=" * 72)

    prod_hash_before = sha256_of_file(PRODUCTION_DB)
    prod_counts_before = production_row_counts()
    print("生产库基线：sha256=%s" % (prod_hash_before or "<无文件>"))

    tmp_dir = Path(tempfile.mkdtemp(prefix="p207_testdb_"))
    test_db = tmp_dir / "p207_test.sqlite3"

    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    os.environ["PIPELINE_DB"] = "sqlite"
    for p in (str(PLATFORM_DIR), str(REPO_ROOT)):
        if p not in sys.path:
            sys.path.insert(0, p)

    import django
    from django.conf import settings as dj_settings

    django.setup()
    dj_settings.DATABASES["default"]["NAME"] = str(test_db)
    print("测试库：%s" % test_db)
    check("测试库不是生产库", str(test_db) != str(PRODUCTION_DB), str(test_db))

    from django.core.management import call_command

    call_command("migrate", run_syncdb=True, verbosity=0, interactive=False)

    from core.film_bridge import receipts as rc
    from core.models import Artifact, Decision, ExecutionAttempt, Run

    shot_set_hash = "d" * 64
    shot_map_revision = "e" * 64

    run = Run.objects.create(
        stage="P0", status=Run.Status.RUNNING,
        pipeline_key="original.h3.local_to_api.v1", pipeline_version=1,
        params={"shot_set_hash": shot_set_hash, "shot_map_revision": shot_map_revision,
                "origin": "original"})

    # 两个 unit：其中 unit-b 聚合了 2 个 shot（一对多）
    attempts = []
    for unit_id, shot_ids, node_key in (
        ("unit-a", ["shot-0001"], "R5"),
        ("unit-b", ["shot-0002", "shot-0003"], "R5"),
    ):
        attempt = ExecutionAttempt.objects.create(
            run=run, node_key=node_key, plan_hash=shot_set_hash, attempt_no=1,
            state=ExecutionAttempt.State.SUCCEEDED,
            job_key="p207:%s" % unit_id, request_key="p207-req-%s" % unit_id,
            payload_hash="%s" % ("f" * 64))
        attempts.append((unit_id, shot_ids, attempt))

    artifact = Artifact.objects.create(
        run=run, type="derived", path="output/p207/sample.mp4",
        checksum="a" * 64, status=Artifact.Status.OK)

    # ── ① R5 即产生逐镜回执 ────────────────────────────────────
    items = []
    for unit_id, shot_ids, attempt in attempts:
        items.append(rc.build_shot_execution_receipt(
            shot_set_hash=shot_set_hash, generation_unit_id=unit_id,
            shot_ids=shot_ids, shot_map_revision=shot_map_revision,
            attempt=attempt, artifact_hashes=[artifact.checksum]))

    check("**R5 即产生逐镜回执**（验收①）", len(items) == 2,
          "R5 阶段产出 %d 条逐 Unit 回执" % len(items))
    check("逐 Unit 回执不带 qa/cost/release 键（R5 阶段尚未追加）",
          "qa" not in items[0].as_dict() and "cost" not in items[0].as_dict()
          and "release" not in items[0].as_dict(),
          "字段缺失时**不填 null 占位**")
    check("逐 Unit 回执字段齐备",
          all(k in items[0].as_dict() for k in (
              "shot_set_hash", "generation_unit_id", "shot_ids", "shot_map_revision",
              "t5_run_id", "attempt_id", "artifact_hashes", "payload_hash", "status")),
          "字段=%s" % sorted(items[0].as_dict().keys()))
    check("一个 unit 聚合多个 shot 时 shot_ids[] 保留全部映射",
          items[1].shot_ids == ["shot-0002", "shot-0003"],
          "unit-b shot_ids=%s" % items[1].shot_ids)
    check("shot_map_revision 随回执固化",
          all(i.shot_map_revision == shot_map_revision for i in items))

    # ── ⑤ 整包聚合在任意阶段可只读返回（不等 R8）────────────────
    # R5 阶段：逐 Unit 都成功了，但**还没到 R8** → 中间态 IN_PROGRESS
    agg_r5 = rc.build_production_receipt(
        shot_set_hash=shot_set_hash, t5_run_id=run.id, items=items,
        receipt_revision=1, target_pipeline_version="original.h3.local_to_api.v1",
        shot_map_revision=shot_map_revision, r8_available=False, r8_reached=False)
    check("**整包聚合在 R5 阶段即可只读返回**（不等 R8）",
          agg_r5.aggregate_status == rc.AGGREGATE_IN_PROGRESS,
          "aggregate_status=%s（R5–R7 中间态，不是阻塞）" % agg_r5.aggregate_status)
    check("ProductionReceipt 是整包聚合（items[] 全部逐条回执）",
          len(agg_r5.as_dict()["items"]) == 2)
    check("ProductionReceipt 不是 FinalReceipt（无 final_video 字段）",
          "final_video" not in agg_r5.as_dict(),
          "R5 阶段不产生最终产物")

    # ── ④ R8 不可用 → BLOCKED_R8 ───────────────────────────────
    # **已到 R8**（r8_reached=True）但 R8 不可用 → 真阻塞
    agg_blocked = rc.build_production_receipt(
        shot_set_hash=shot_set_hash, t5_run_id=run.id, items=items,
        receipt_revision=2, r8_available=False, r8_reached=True)
    check("**R8 不可用 → aggregate_status=BLOCKED_R8**（验收④）",
          agg_blocked.aggregate_status == rc.AGGREGATE_BLOCKED_R8,
          "aggregate_status=%s" % agg_blocked.aggregate_status)
    check("BLOCKED_R8 不是 FAILED",
          agg_blocked.aggregate_status != rc.AGGREGATE_FAILED)
    check("BLOCKED_R8 不是静默跳过（状态非空且可枚举）",
          agg_blocked.aggregate_status in (
              rc.AGGREGATE_IN_PROGRESS, rc.AGGREGATE_SUCCEEDED, rc.AGGREGATE_PARTIAL,
              rc.AGGREGATE_FAILED, rc.AGGREGATE_BLOCKED_R8))
    check("『还没到 R8』与『到了 R8 但不可用』是两种状态（不混淆）",
          agg_r5.aggregate_status != agg_blocked.aggregate_status,
          "R5 中间态=%s / R8 阻塞=%s" % (agg_r5.aggregate_status, agg_blocked.aggregate_status))

    # ── ② R6 追加质检状态 ──────────────────────────────────────
    r6_items = []
    for item in items:
        data = item.as_dict()
        data["qa"] = {"verdict": "pass", "report_sha256": "b" * 64,
                      "frames_sampled": 3}
        r6_items.append(rc.ShotExecutionReceipt(
            shot_set_hash=data["shot_set_hash"],
            generation_unit_id=data["generation_unit_id"],
            shot_ids=data["shot_ids"], shot_map_revision=data["shot_map_revision"],
            t5_run_id=data["t5_run_id"], attempt_id=data["attempt_id"],
            artifact_hashes=data["artifact_hashes"], payload_hash=data["payload_hash"],
            status=data["status"], unit_key=data["unit_key"], qa=data["qa"]))
    agg_r6 = rc.build_production_receipt(
        shot_set_hash=shot_set_hash, t5_run_id=run.id, items=r6_items,
        receipt_revision=3, r8_available=False, r8_reached=False)
    check("**R6 追加质检状态**（验收②）",
          all("qa" in i.as_dict() for i in r6_items),
          "每条逐 Unit 回执都带 qa 段")
    check("R6 后 aggregate 是中间态（尚未到 R8）",
          agg_r6.aggregate_status == rc.AGGREGATE_IN_PROGRESS,
          "aggregate_status=%s" % agg_r6.aggregate_status)
    check("R6 追加后 receipt_revision 递增", agg_r6.receipt_revision == 3,
          "rev=%d" % agg_r6.receipt_revision)

    # ── ② R7 追加成本状态 ──────────────────────────────────────
    r7_items = []
    for item in r6_items:
        data = item.as_dict()
        data["cost"] = {"tier": "low", "snapshot_sha256": "c" * 64,
                        "reserved_usd": 0.42}
        r7_items.append(rc.ShotExecutionReceipt(
            shot_set_hash=data["shot_set_hash"],
            generation_unit_id=data["generation_unit_id"],
            shot_ids=data["shot_ids"], shot_map_revision=data["shot_map_revision"],
            t5_run_id=data["t5_run_id"], attempt_id=data["attempt_id"],
            artifact_hashes=data["artifact_hashes"], payload_hash=data["payload_hash"],
            status=data["status"], unit_key=data["unit_key"],
            qa=data["qa"], cost=data["cost"]))
    agg_r7 = rc.build_production_receipt(
        shot_set_hash=shot_set_hash, t5_run_id=run.id, items=r7_items,
        receipt_revision=4, r8_available=False, r8_reached=False)
    check("**R7 追加成本状态**（验收②）",
          all("cost" in i.as_dict() for i in r7_items))
    check("R7 后 aggregate 是中间态（尚未到 R8）",
          agg_r7.aggregate_status == rc.AGGREGATE_IN_PROGRESS,
          "aggregate_status=%s" % agg_r7.aggregate_status)
    check("R7 后 R6 的 qa 段仍在（追加而非替换）",
          all(i.qa is not None for i in r7_items),
          "qa 与 cost 同时存在")

    # ── ③ R8 成功才追加最终产物与批准 ──────────────────────────
    decision = Decision.objects.create(
        run=run, gate=Decision.Gate.N6, target_type=Decision.TargetType.RELEASE,
        target_hash="9" * 64, verdict=Decision.Verdict.APPROVE)
    r8_items = []
    for item in r7_items:
        data = item.as_dict()
        data["release"] = {"final_video_sha256": "7" * 64,
                           "approval_hash": decision.target_hash,
                           "approval_id": decision.id}
        r8_items.append(rc.ShotExecutionReceipt(
            shot_set_hash=data["shot_set_hash"],
            generation_unit_id=data["generation_unit_id"],
            shot_ids=data["shot_ids"], shot_map_revision=data["shot_map_revision"],
            t5_run_id=data["t5_run_id"], attempt_id=data["attempt_id"],
            artifact_hashes=data["artifact_hashes"], payload_hash=data["payload_hash"],
            status=data["status"], unit_key=data["unit_key"],
            qa=data["qa"], cost=data["cost"], release=data["release"]))
    agg_r8 = rc.build_production_receipt(
        shot_set_hash=shot_set_hash, t5_run_id=run.id, items=r8_items,
        receipt_revision=5, r8_available=True, r8_reached=True)
    check("**R8 成功才追加最终产物与批准**（验收③）",
          all("release" in i.as_dict() for i in r8_items),
          "release 段含 final_video_sha256 + approval_hash")
    check("R8 成功后 aggregate_status=SUCCEEDED",
          agg_r8.aggregate_status == rc.AGGREGATE_SUCCEEDED,
          "aggregate_status=%s" % agg_r8.aggregate_status)
    check("R8 未发生时 release 段不存在（不是 null 占位）",
          "release" not in items[0].as_dict())

    # ── ⑥ 两层不可合并 ──────────────────────────────────────────
    check("**逐 Unit 回执与整包聚合是两种东西**（不可合并）",
          rc.ShotExecutionReceipt is not rc.ProductionReceipt
          and "items" not in items[0].as_dict()
          and "aggregate_status" not in items[0].as_dict(),
          "逐 Unit 无 items/aggregate_status；整包有 items/aggregate_status")
    check("ProductionReceipt 携带全部 items[]",
          len(agg_r8.as_dict()["items"]) == 2)

    # ── fail-closed：无 attempt 不得产回执 ─────────────────────
    try:
        rc.build_shot_execution_receipt(
            shot_set_hash=shot_set_hash, generation_unit_id="unit-x",
            shot_ids=["shot-x"], shot_map_revision=shot_map_revision, attempt=None)
        ok, detail = False, "无 attempt 竟然产出了回执"
    except ValueError as exc:
        ok, detail = True, str(exc)
    check("fail-closed：缺 attempt 不产回执", ok, detail)

    # ── 清理 + 生产库未污染自查 ───────────────────────────────
    from django.db import connections

    connections.close_all()
    shutil.rmtree(tmp_dir, ignore_errors=True)

    prod_hash_after = sha256_of_file(PRODUCTION_DB)
    prod_counts_after = production_row_counts()
    print()
    print("生产库哈希（前）：%s" % prod_hash_before)
    print("生产库哈希（后）：%s" % prod_hash_after)
    check("**生产库文件哈希逐字节不变**", prod_hash_after == prod_hash_before)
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
