# -*- coding: utf-8 -*-
"""P6-04 · 备份恢复与 reconciler 验收用例（8 条）。

覆盖验收标准：
    * Artifact RPO = 0
    * 服务 RTO < 10min（恢复耗时实测）
    * 无重复版本
    * 无旧 Attempt 覆盖新稿
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

import pytest

from core.film_bridge import backup_restore as br


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# ① 备份：产物入包 + sha256 正确 + manifest 自描述
# ---------------------------------------------------------------------------
def test_fb_p604_01_backup_captures_artifacts(tmp_path):
    root = tmp_path / "ws"
    (root / "out" / "runs" / "run-1").mkdir(parents=True)
    f1 = root / "out" / "runs" / "run-1" / "a.mp4"
    f1.write_bytes(b"hello-artifact")

    class _Art:
        id = 7
        run_id = 1
        type = "final_video"
        path = str(f1)
        revision = 1
        created_at = "2026-12-15T00:00:00+0000"
        meta = {"note": "x"}

    res = br.create_backup(workspace_root=root, artifacts=[_Art()], db_snapshot_bytes=b"DBB")
    pkg = Path(res["dir"])
    assert res["entry_count"] == 1
    assert res["missing_count"] == 0
    assert res["has_db_snapshot"] is True
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == br.BACKUP_SCHEMA
    assert manifest["counts"]["entries"] == 1
    e = manifest["entries"][0]
    assert e["artifact_id"] == 7 and e["sha256"] == _sha(f1)
    assert (pkg / "files" / e["stored_as"]).exists()


# ---------------------------------------------------------------------------
# ② RPO=0：磁盘有文件的 Artifact 必须全部入包（缺失即报，不静默）
# ---------------------------------------------------------------------------
def test_fb_p604_02_rpo_zero_no_missing_files(tmp_path):
    root = tmp_path / "ws"
    (root / "out").mkdir(parents=True)
    f1 = root / "out" / "a.bin"
    f1.write_bytes(b"a" * 100)

    class _Art:
        id = 1
        run_id = 1
        type = "t1"
        path = str(f1)
        revision = 1
        created_at = ""
        meta = {}

    res = br.create_backup(workspace_root=root, artifacts=[_Art()])
    assert res["missing_count"] == 0, "有磁盘文件的 Artifact 不得缺失（RPO=0）"
    assert res["entry_count"] == 1


# ---------------------------------------------------------------------------
# ③ 缺失文件必须被显式登记（RPO 缺口不得静默）
# ---------------------------------------------------------------------------
def test_fb_p604_03_missing_file_is_reported(tmp_path):
    root = tmp_path / "ws"
    root.mkdir(parents=True)

    class _Art:
        id = 2
        run_id = 1
        type = "t2"
        path = str(root / "not-exists.bin")
        revision = 1
        created_at = ""
        meta = {}

    res = br.create_backup(workspace_root=root, artifacts=[_Art()])
    assert res["missing_count"] == 1
    assert res["entry_count"] == 0
    missing_file = Path(res["dir"]) / "missing.json"
    assert missing_file.exists()
    assert json.loads(missing_file.read_text(encoding="utf-8"))[0]["artifact_id"] == 2


# ---------------------------------------------------------------------------
# ④ 恢复：逐条 sha256 校验 + 落到独立目录（不覆盖既有文件）
# ---------------------------------------------------------------------------
def test_fb_p604_04_restore_verifies_and_isolates(tmp_path):
    root = tmp_path / "ws"
    (root / "out").mkdir(parents=True)
    f1 = root / "out" / "a.bin"
    f1.write_bytes(b"payload-1")

    class _Art:
        id = 3
        run_id = 1
        type = "t3"
        path = str(f1)
        revision = 2
        created_at = ""
        meta = {}

    res = br.create_backup(workspace_root=root, artifacts=[_Art()])
    report = br.restore_backup(backup_dir=Path(res["dir"]), workspace_root=root)
    assert report["total"] == 1
    assert report["restored"] == 1
    assert report["corrupt"] == 0
    assert report["rpo_zero"] is True
    restored = Path(report["restore_to"])
    assert restored.exists() and list(restored.glob("*.bin"))
    # 不覆盖原文件
    assert f1.read_bytes() == b"payload-1"


# ---------------------------------------------------------------------------
# ⑤ 损坏产物必须被拒恢复（fail-closed，不静默）
# ---------------------------------------------------------------------------
def test_fb_p604_05_corrupt_entry_refused(tmp_path):
    root = tmp_path / "ws"
    (root / "out").mkdir(parents=True)
    f1 = root / "out" / "a.bin"
    f1.write_bytes(b"payload-2")

    class _Art:
        id = 4
        run_id = 1
        type = "t4"
        path = str(f1)
        revision = 1
        created_at = ""
        meta = {}

    res = br.create_backup(workspace_root=root, artifacts=[_Art()])
    pkg = Path(res["dir"])
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    stored = pkg / "files" / manifest["entries"][0]["stored_as"]
    stored.write_bytes(b"TAMPERED")
    report = br.restore_backup(backup_dir=pkg, workspace_root=root)
    assert report["restored"] == 0
    assert report["corrupt"] == 1
    assert report["rpo_zero"] is False
    assert "sha256" in report["corrupt_entries"][0]["reason"]


# ---------------------------------------------------------------------------
# ⑥ RTO：恢复耗时 < 10min（真实计时）
# ---------------------------------------------------------------------------
def test_fb_p604_06_rto_under_10min(tmp_path):
    root = tmp_path / "ws"
    (root / "out").mkdir(parents=True)
    arts = []
    for i in range(20):
        p = root / "out" / f"f{i}.bin"
        p.write_bytes(os.urandom(64 * 1024))

        class _A:
            id = 100 + i
            run_id = 1
            type = "bulk"
            path = str(p)
            revision = 1
            created_at = ""
            meta = {}

        arts.append(_A())
    res = br.create_backup(workspace_root=root, artifacts=arts)
    t0 = time.perf_counter()
    report = br.restore_backup(backup_dir=Path(res["dir"]), workspace_root=root)
    elapsed = time.perf_counter() - t0
    assert report["restored"] == 20
    assert elapsed < 600, f"RTO 超 10min：{elapsed:.1f}s"
    assert report["restore_seconds"] < 600


# ---------------------------------------------------------------------------
# ⑦ reconciler：发现缺失文件 + 重复版本 + 旧 Attempt 覆盖风险
# ---------------------------------------------------------------------------
def test_fb_p604_07_reconciler_reports_issues(tmp_path):
    root = tmp_path / "ws"
    (root / "out").mkdir(parents=True)
    good = root / "out" / "ok.bin"
    good.write_bytes(b"ok")

    class _Art:
        def __init__(self, i, path, rev):
            self.id = i
            self.run_id = 1
            self.type = "same_type"
            self.path = path
            self.revision = rev
            self.created_at = ""
            self.meta = {}

    arts = [
        _Art(1, str(good), 1),
        _Art(2, str(root / "gone.bin"), 1),      # missing_file
        _Art(3, str(good), 1),                    # duplicate_version（同 run/type/revision 两行）
    ]

    class _At:
        def __init__(self, i, no, state):
            self.id = i
            self.run_id = 1
            self.node_key = "R5"
            self.attempt_no = no
            self.state = state

    atts = [_At(10, 1, "done"), _At(11, 2, "done")]

    rep = br.reconcile(workspace_root=root, artifacts=arts, attempts=atts)
    assert rep["artifact_count"] == 3
    assert rep["issue_total"] >= 3
    assert len(rep["issues"]["missing_file"]) == 1
    assert len(rep["issues"]["duplicate_version"]) >= 1
    assert len(rep["issues"]["stale_attempt"]) == 1
    assert rep["clean"] is False


# ---------------------------------------------------------------------------
# ⑧ 干净场景：reconciler 报 clean（无问题不制造问题）
# ---------------------------------------------------------------------------
def test_fb_p604_08_reconcile_clean_when_consistent(tmp_path):
    root = tmp_path / "ws"
    (root / "out").mkdir(parents=True)
    f = root / "out" / "a.bin"
    f.write_bytes(b"x")

    class _Art:
        id = 1
        run_id = 1
        type = "unique_type"
        path = str(f)
        revision = 1
        created_at = ""
        meta = {}

    rep = br.reconcile(workspace_root=root, artifacts=[_Art()])
    assert rep["issue_total"] == 0
    assert rep["clean"] is True
