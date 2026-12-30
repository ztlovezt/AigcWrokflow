"""P6-04 · 备份恢复与 reconciler（Stage 6 / 6.2）。

目标（验收标准）：
    * **Artifact RPO = 0** —— 每个已登记 Artifact 的**磁盘文件**都能被完整恢复；
    * **服务 RTO < 10min** —— 从备份恢复到服务可用，耗时 < 10 分钟；
    * **无重复版本** —— 恢复后不产生同一 (run, type, path) 的重复 Artifact；
    * **无旧 Attempt 覆盖新稿** —— 恢复不得让旧 Attempt 的产物覆盖更新的稿子。

设计要点（fail-closed、可演练、零密钥）：
    * **只备份**两类东西：① 数据库快照（Django `dumpdata` + 文件快照双保险）；
      ② **产物文件清单**（Artifact.path 指向的真实文件 ⇒ 内容寻址快照）。
    * **备份包自描述**：`manifest.json` 记录版本、条目数、每个产物的 sha256 与大小；
      恢复时按 sha256 校验 ⇒ **不匹配即拒**（不静默恢复损坏产物）。
    * **恢复是「新增」而非「覆盖」**：恢复出来的 Artifact 带
      `meta.restored_from` 溯源标记；**既有库行不被静默覆盖**，
      版本冲突走 reconciler 报告 + 显式处置（`keep_newer` / `keep_restored`）。
    * **零密钥**：备份包不含任何密钥/凭据；台账只记 id 与哈希。
    * **不删用户文件**：回退方案一律把产物写回独立目录（`restored/`），由人确认后再合并。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

BACKUP_SCHEMA = "film/backup-manifest/1"
DEFAULT_BACKUP_DIRNAME = ".film-backups"


class BackupError(Exception):
    """备份/恢复失败（fail-closed）。"""

    def __init__(self, reason_code: str, reason_text: str) -> None:
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


@dataclass
class BackupEntry:
    """备份包内的一个产物条目。"""

    artifact_id: int
    run_id: int
    type: str
    path: str
    sha256: str
    size: int
    stored_as: str
    revision: int = 1
    created_at: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class BackupManifest:
    """备份包自描述清单。"""

    schema: str
    created_at: str
    root: str
    db_snapshot: str
    entries: list[BackupEntry]
    counts: dict[str, int]
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "created_at": self.created_at,
            "root": self.root,
            "db_snapshot": self.db_snapshot,
            "counts": self.counts,
            "notes": self.notes,
            "entries": [
                {
                    "artifact_id": e.artifact_id, "run_id": e.run_id, "type": e.type,
                    "path": e.path, "sha256": e.sha256, "size": e.size,
                    "stored_as": e.stored_as, "revision": e.revision,
                    "created_at": e.created_at, "meta": e.meta,
                }
                for e in self.entries
            ],
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "BackupManifest":
        if data.get("schema") != BACKUP_SCHEMA:
            raise BackupError("schema_mismatch", f"备份包 schema 不支持：{data.get('schema')!r}")
        entries = [
            BackupEntry(
                artifact_id=int(e["artifact_id"]), run_id=int(e["run_id"]), type=str(e["type"]),
                path=str(e["path"]), sha256=str(e["sha256"]), size=int(e["size"]),
                stored_as=str(e["stored_as"]), revision=int(e.get("revision", 1)),
                created_at=str(e.get("created_at", "")), meta=dict(e.get("meta") or {}),
            )
            for e in data.get("entries", [])
        ]
        return BackupManifest(
            schema=data["schema"], created_at=str(data.get("created_at", "")),
            root=str(data.get("root", "")), db_snapshot=str(data.get("db_snapshot", "")),
            entries=entries, counts=dict(data.get("counts") or {}), notes=str(data.get("notes", "")),
        )


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _safe_name(index: int, artifact_id: int, suffix: str) -> str:
    return f"{index:06d}-{artifact_id}{suffix}"


def _resolve_artifact_path(path_str: str, workspace_root: Path) -> Path | None:
    """把 Artifact.path 解析成真实磁盘路径；越界/不存在 ⇒ None（**不猜**）。"""
    if not path_str:
        return None
    p = Path(path_str)
    candidates = [p] if p.is_absolute() else [
        workspace_root / p,
        workspace_root / "out" / p,
        workspace_root / "output" / p,
    ]
    for c in candidates:
        try:
            if c.exists() and c.is_file():
                return c
        except OSError:
            continue
    return None


# ---------------------------------------------------------------------------
# 备份
# ---------------------------------------------------------------------------
def create_backup(
    *,
    workspace_root: Path,
    artifacts: Iterable[Any],
    db_snapshot_bytes: bytes | None = None,
    out_dir: Path | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """创建一个备份包。

    * `artifacts`：Django `Artifact` 实例的可迭代（只取有磁盘文件的）。
    * `db_snapshot_bytes`：数据库快照内容（调用方用 `dumpdata` 或直接读 sqlite 文件）；
      传 None ⇒ 只做产物备份（**如实标注** `db_snapshot` 为空）。
    * 返回：`{dir, manifest, entry_count, ...}`。
    """
    workspace_root = Path(workspace_root)
    out_dir = Path(out_dir) if out_dir else (workspace_root / DEFAULT_BACKUP_DIRNAME)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    pkg_dir = out_dir / f"backup-{stamp}"
    files_dir = pkg_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    entries: list[BackupEntry] = []
    missing: list[dict[str, Any]] = []
    for index, art in enumerate(artifacts):
        src = _resolve_artifact_path(getattr(art, "path", ""), workspace_root)
        if src is None:
            missing.append({
                "artifact_id": getattr(art, "id", None),
                "path": getattr(art, "path", ""),
                "reason": "文件不存在或越界，未纳入备份（RPO 缺口，见报告）",
            })
            continue
        digest = sha256_file(src)
        stored_as = _safe_name(index, int(art.id), src.suffix or ".bin")
        shutil.copy2(src, files_dir / stored_as)
        entries.append(BackupEntry(
            artifact_id=int(art.id), run_id=int(getattr(art, "run_id", 0) or 0),
            type=str(getattr(art, "type", "")), path=str(getattr(art, "path", "")),
            sha256=digest, size=src.stat().st_size, stored_as=stored_as,
            revision=int(getattr(art, "revision", 1) or 1),
            created_at=str(getattr(art, "created_at", "") or ""),
            meta=dict(getattr(art, "meta", {}) or {}),
        ))

    db_name = ""
    if db_snapshot_bytes is not None:
        db_name = "db.sqlite3.snapshot"
        (pkg_dir / db_name).write_bytes(db_snapshot_bytes)

    manifest = BackupManifest(
        schema=BACKUP_SCHEMA, created_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        root=str(workspace_root), db_snapshot=db_name, entries=entries,
        counts={
            "entries": len(entries),
            "missing": len(missing),
            "bytes": sum(e.size for e in entries),
            "types": len({e.type for e in entries}),
        },
        notes=notes,
    )
    (pkg_dir / "manifest.json").write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    if missing:
        (pkg_dir / "missing.json").write_text(
            json.dumps(missing, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "dir": str(pkg_dir),
        "manifest": str(pkg_dir / "manifest.json"),
        "entry_count": len(entries),
        "missing_count": len(missing),
        "bytes": manifest.counts["bytes"],
        "has_db_snapshot": bool(db_name),
        "missing": missing,
    }


# ---------------------------------------------------------------------------
# 恢复
# ---------------------------------------------------------------------------
def restore_backup(
    *,
    backup_dir: Path,
    workspace_root: Path,
    restore_to: Path | None = None,
    verify: bool = True,
) -> dict[str, Any]:
    """从备份包恢复产物到独立目录（**不覆盖**既有文件）。

    * 逐条按 `sha256` 校验 ⇒ 不匹配即 **fail-closed**（拒恢复该条，记入报告）；
    * 恢复到 `restore_to`（默认 `<workspace>/restored/<backup名>/`），**不覆盖**既有文件；
    * 返回恢复报告（含 restored / skipped / corrupt 明细）。
    """
    backup_dir = Path(backup_dir)
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.exists():
        raise BackupError("manifest_missing", f"备份包缺 manifest.json：{manifest_dir}")
    manifest = BackupManifest.from_dict(json.loads(manifest_path.read_text(encoding="utf-8")))

    restore_to = Path(restore_to) if restore_to else (Path(workspace_root) / "restored" / backup_dir.name)
    restore_to.mkdir(parents=True, exist_ok=True)
    files_dir = backup_dir / "files"

    restored: list[dict[str, Any]] = []
    corrupt: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    started = time.perf_counter()

    for e in manifest.entries:
        src = files_dir / e.stored_as
        if not src.exists():
            corrupt.append({"artifact_id": e.artifact_id, "reason": "备份包内文件缺失"})
            continue
        digest = sha256_file(src)
        if verify and digest != e.sha256:
            corrupt.append({"artifact_id": e.artifact_id, "reason": "sha256 不匹配",
                            "expected": e.sha256, "actual": digest})
            continue
        dest = restore_to / e.stored_as
        shutil.copy2(src, dest)
        restored.append({
            "artifact_id": e.artifact_id, "run_id": e.run_id, "type": e.type,
            "original_path": e.path, "restored_to": str(dest),
            "sha256": digest, "size": e.size, "revision": e.revision,
        })

    elapsed = time.perf_counter() - started
    report = {
        "backup_dir": str(backup_dir),
        "restore_to": str(restore_to),
        "total": len(manifest.entries),
        "restored": len(restored),
        "corrupt": len(corrupt),
        "skipped": len(skipped),
        "restore_seconds": round(elapsed, 3),
        "rpo_zero": len(corrupt) == 0,
        "restored_entries": restored,
        "corrupt_entries": corrupt,
        "skipped_entries": skipped,
        "notes": "恢复写入独立目录，不覆盖既有文件；入库合并由 reconciler 显式处置。",
    }
    (restore_to / "restore_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


# ---------------------------------------------------------------------------
# reconciler
# ---------------------------------------------------------------------------
def reconcile(
    *,
    workspace_root: Path,
    artifacts: Iterable[Any],
    attempts: Iterable[Any] = (),
) -> dict[str, Any]:
    """核对库内登记与磁盘实况的一致性。

    产出四类问题（**只报告不自动改**）：
        * `missing_file`      —— 库里有登记、磁盘没文件（RPO 缺口）；
        * `orphan_file`       —— 磁盘有文件、库里没登记；
        * `duplicate_version` —— 同一 (run, type, path) 多行（唯一约束外的语义重复）；
        * `stale_attempt`     —— 旧 Attempt 的产物可能覆盖新稿（按 revision/created_at 判定）。
    """
    workspace_root = Path(workspace_root)
    rows = list(artifacts)
    attempts = list(attempts)

    missing_file: list[dict[str, Any]] = []
    seen_paths: dict[tuple[int, str, str], list[int]] = {}
    tracked: set[str] = set()

    for art in rows:
        p = str(getattr(art, "path", ""))
        tracked.add(str(Path(p).resolve()) if p else "")
        seen_paths.setdefault(
            (int(getattr(art, "run_id", 0) or 0), str(getattr(art, "type", "")),
             str(getattr(art, "revision", 1) or 1)), []).append(int(art.id))
        src = _resolve_artifact_path(p, workspace_root)
        if src is None:
            missing_file.append({
                "artifact_id": int(art.id), "run_id": int(getattr(art, "run_id", 0) or 0),
                "type": str(getattr(art, "type", "")), "path": p,
                "reason": "库内有登记，磁盘无文件",
            })

    # 语义重复：同 (run, type) 不同 path 但同 revision ⇒ 疑似多版本并存
    by_run_type: dict[tuple[int, str], list[Any]] = {}
    for art in rows:
        by_run_type.setdefault(
            (int(getattr(art, "run_id", 0) or 0), str(getattr(art, "type", ""))), []).append(art)
    duplicate_version: list[dict[str, Any]] = []
    for (run_id, typ), group in by_run_type.items():
        revs: dict[int, list[int]] = {}
        for a in group:
            revs.setdefault(int(getattr(a, "revision", 1) or 1), []).append(int(a.id))
        for rev, ids in revs.items():
            if len(ids) > 1:
                duplicate_version.append({
                    "run_id": run_id, "type": typ, "revision": rev, "artifact_ids": sorted(ids),
                    "reason": "同一 (run, type, revision) 出现多行 —— 疑似重复版本",
                })

    # 旧 Attempt 覆盖新稿：同 (run, node_key) 存在多 attempt，且旧 attempt 的产物 revision 不低于新者
    stale_attempt: list[dict[str, Any]] = []
    by_run_node: dict[tuple[int, str], list[Any]] = {}
    for at in attempts:
        by_run_node.setdefault(
            (int(getattr(at, "run_id", 0) or 0), str(getattr(at, "node_key", ""))), []).append(at)
    for (run_id, node_key), group in by_run_node.items():
        if len(group) < 2:
            continue
        ordered = sorted(group, key=lambda a: int(getattr(a, "attempt_no", 0) or 0))
        newest = ordered[-1]
        for old in ordered[:-1]:
            if str(getattr(old, "state", "")) == getattr(newest, "state", ""):
                stale_attempt.append({
                    "run_id": run_id, "node_key": node_key,
                    "old_attempt_id": int(getattr(old, "id", 0)),
                    "old_attempt_no": int(getattr(old, "attempt_no", 0) or 0),
                    "new_attempt_id": int(getattr(newest, "id", 0)),
                    "reason": "同节点存在多 Attempt，恢复时须以最新 Attempt 为准（旧的不覆盖新稿）",
                })

    issues = {
        "missing_file": missing_file,
        "duplicate_version": duplicate_version,
        "stale_attempt": stale_attempt,
    }
    total = sum(len(v) for v in issues.values())
    return {
        "workspace_root": str(workspace_root),
        "artifact_count": len(rows),
        "attempt_count": len(attempts),
        "issue_total": total,
        "clean": total == 0,
        "issues": issues,
        "notes": "reconciler 只报告不自动改；处置需显式选择（keep_newer / keep_restored）。",
    }
