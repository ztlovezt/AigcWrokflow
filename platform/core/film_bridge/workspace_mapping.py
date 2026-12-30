"""P5-09 —— 上游媒体/资产工作区映射（平台侧权威，上游只读）。

== 验收口径 ==
* **哈希口径一致**：文件真实 sha256 与资产版本 `content_sha256` 必须一致；
* **冲突平台侧为准**：上游（Toonflow）与平台（Django）的路径/哈希/版本冲突时，
  **只采用平台侧的值**，上游值仅作审计记录；
* **上游不得反写覆盖**：本模块**只读**，不改写 `AssetRevision` / `AssetSelection` /
  `Decision`，也不覆盖上游或平台文件；上游**不能**通过映射把未确认资产带进消费集；
* **与 P5-00-A 共用同一资产事实**：`included` / `excluded` 直接复用
  `asset_context.collect_asset_context()`，不另造映射规则或第二套资产状态。

== 返回结构 ==
`build_workspace_map()` 返回：
`{schema, project_id, workspace_key, authority, root, entries, excluded, conflicts, counts, mapping_hash}`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from typing import Any

from . import asset_context, assets, projects

__all__ = [
    "WorkspaceMappingError",
    "build_workspace_map",
    "resolve_workspace_asset",
    "WORKSPACE_MAP_VERSION",
]

WORKSPACE_MAP_VERSION = "film/workspace-map/1"


class WorkspaceMappingError(Exception):
    """工作区映射失败 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _workspace_root() -> pathlib.Path:
    from django.conf import settings
    return pathlib.Path(settings.WORKSPACE_ROOT).resolve()


def _canonical_path(raw_path: str, root: pathlib.Path) -> str:
    text = (raw_path or "").strip()
    if not text:
        return ""
    path = pathlib.Path(text)
    if not path.is_absolute():
        path = root / path
    return str(path.resolve())


def _relative_path(canonical_path: str, root: pathlib.Path) -> str:
    if not canonical_path:
        return ""
    try:
        return pathlib.Path(canonical_path).resolve().relative_to(root).as_posix()
    except ValueError:
        return ""


def _canonical_hash(payload: Any) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _normalize_upstream_path(raw_path: str, root: pathlib.Path) -> str:
    """比较路径时的规范化（仅用于识别冲突，**绝不采用**上游路径）。"""
    return _canonical_path(raw_path, root).casefold()


def build_workspace_map(
    project_id: str,
    upstream_entries: list[dict] | None = None,
) -> dict:
    """构造项目的**权威工作区映射**（只读）。

    `upstream_entries` 是**可选的上游声明**（`asset_key` / `path` / `content_sha256` /
    `revision`）。它们**只参与冲突审计**，不会覆盖平台事实，也不会被写入数据库或磁盘。
    """
    pid = (project_id or "").strip()
    if not pid:
        raise WorkspaceMappingError("project_id_missing", "缺 project_id")

    root = _workspace_root()
    included, excluded = asset_context.collect_asset_context(pid)
    registration = projects.lookup_project(pid)

    # 把 P5-00-A 的 included 条目按 revision_id 关联到资产版本，取其文件路径。
    revisions = {
        rev.id: rev
        for rev in assets.AssetRevision.objects.filter(
            identity__project_id=pid,
            approval="human_confirmed",
            locked=True,
        ).select_related("identity")
    }

    upstream_by_key: dict[str, dict] = {}
    for row in upstream_entries or []:
        if not isinstance(row, dict):
            raise WorkspaceMappingError(
                "upstream_entry_invalid", "upstream_entries 含非对象条目")
        key = str(row.get("asset_key") or row.get("asset_id") or "").strip()
        if not key:
            raise WorkspaceMappingError(
                "upstream_asset_key_missing", "上游条目缺 asset_key")
        if key in upstream_by_key:
            raise WorkspaceMappingError(
                "duplicate_upstream_asset", "上游条目重复：%s" % key)
        upstream_by_key[key] = row

    entries: list[dict] = []
    conflicts: list[dict] = []
    matched_upstream: set[str] = set()

    for item in included:
        ref = item.get("source_ref") or {}
        asset_key = str(ref.get("asset_key") or "").strip()
        rev = revisions.get(ref.get("revision_id"))
        if rev is None:
            raise WorkspaceMappingError(
                "asset_revision_unresolved",
                "P5-00-A 的 included 资产版本无法解析：%s" % asset_key)

        canonical_path = _canonical_path(rev.path, root)
        file_exists = bool(canonical_path) and pathlib.Path(canonical_path).is_file()
        file_sha256 = assets.sha256_of_file(canonical_path) if file_exists else ""
        expected_sha256 = rev.content_sha256 or ""
        hash_matches = bool(expected_sha256) and expected_sha256 == file_sha256
        status = (
            "verified" if hash_matches
            else "missing" if not file_exists
            else "hash_mismatch"
        )

        upstream = upstream_by_key.get(asset_key)
        upstream_path = ""
        if upstream is not None:
            matched_upstream.add(asset_key)
            upstream_path = str(upstream.get("path") or "")
            if upstream.get("content_sha256") and upstream["content_sha256"] != expected_sha256:
                conflicts.append({
                    "asset_key": asset_key,
                    "kind": "hash",
                    "upstream_value": upstream["content_sha256"],
                    "platform_value": expected_sha256,
                    "resolution": "platform_wins",
                })
            if upstream_path and _normalize_upstream_path(upstream_path, root) != (
                    canonical_path.casefold() if canonical_path else ""):
                conflicts.append({
                    "asset_key": asset_key,
                    "kind": "path",
                    "upstream_value": upstream_path,
                    "platform_value": canonical_path,
                    "resolution": "platform_wins",
                })
            if upstream.get("revision") is not None and int(upstream["revision"]) != rev.revision:
                conflicts.append({
                    "asset_key": asset_key,
                    "kind": "revision",
                    "upstream_value": upstream["revision"],
                    "platform_value": rev.revision,
                    "resolution": "platform_wins",
                })

        entries.append({
            "asset_key": asset_key,
            "category": rev.identity.category,
            "revision": rev.revision,
            "revision_id": rev.id,
            "origin": rev.origin,
            "approval": rev.approval,
            "locked": bool(rev.locked),
            "content_sha256": expected_sha256,
            "file_sha256": file_sha256,
            "hash_matches": hash_matches,
            "status": status,
            "platform_path": canonical_path,
            "relative_path": _relative_path(canonical_path, root),
            "upstream_path": upstream_path,
            "width": rev.width,
            "height": rev.height,
        })

    # 上游独有的资产：**不得**被映射带进消费集（D10 未确认不得进下游）。
    included_keys = {e["asset_key"] for e in entries}
    for key in sorted(set(upstream_by_key) - matched_upstream):
        excluded_same = next(
            (e for e in excluded
             if str((e.get("source_ref") or {}).get("asset_key") or "") == key),
            None,
        )
        conflicts.append({
            "asset_key": key,
            "kind": "upstream_only",
            "upstream_value": upstream_by_key[key],
            "platform_value": "not_included",
            "resolution": (
                "excluded_by_platform" if excluded_same is not None else "rejected_unconfirmed"),
            "reason": (
                (excluded_same or {}).get("exclusion_reason") if excluded_same is not None
                else "not_confirmed_or_not_selected"),
        })

    entries.sort(key=lambda e: (e["category"], e["asset_key"], e["revision_id"]))
    return {
        "schema": WORKSPACE_MAP_VERSION,
        "project_id": pid,
        "workspace_key": registration.workspace_key if registration is not None else "",
        "authority": "platform",
        "root": str(root),
        "entries": entries,
        # P5-00-A 原样返回（未选用候选 / 旧版本 / 其他项目的排除原因）。
        "excluded": excluded,
        "conflicts": conflicts,
        "counts": {
            "included": len(entries),
            "excluded": len(excluded),
            "verified": sum(1 for e in entries if e["hash_matches"]),
            "conflicts": len(conflicts),
        },
        "mapping_hash": _canonical_hash({"entries": entries, "excluded": excluded}),
        "note": "平台侧持有映射与权威：冲突以平台为准；上游不得反写覆盖。",
    }


def resolve_workspace_asset(project_id: str, asset_key: str) -> dict:
    """解析**单个**可用资产的权威路径与哈希（只读）。

    * 未选用 / 未确认 ⇒ `asset_not_selected`；
    * 文件不存在 ⇒ `asset_file_missing`；
    * 文件哈希与版本不一致 ⇒ `asset_hash_mismatch`。
    """
    key = (asset_key or "").strip()
    if not key:
        raise WorkspaceMappingError("asset_key_missing", "缺 asset_key")
    mapping = build_workspace_map(project_id)
    for entry in mapping["entries"]:
        if entry["asset_key"] != key:
            continue
        if entry["status"] == "missing":
            raise WorkspaceMappingError(
                "asset_file_missing", "资产文件不存在：%s" % entry["platform_path"])
        if entry["status"] != "verified":
            raise WorkspaceMappingError(
                "asset_hash_mismatch",
                "资产文件哈希与版本不一致：%s（content=%s，file=%s）"
                % (key, entry["content_sha256"][:12], entry["file_sha256"][:12]))
        return {
            "project_id": mapping["project_id"],
            "asset_key": key,
            "path": entry["platform_path"],
            "relative_path": entry["relative_path"],
            "sha256": entry["file_sha256"],
            "content_sha256": entry["content_sha256"],
            "revision": entry["revision"],
            "revision_id": entry["revision_id"],
            "category": entry["category"],
            "authority": "platform",
        }
    raise WorkspaceMappingError(
        "asset_not_selected",
        "资产 %s 未选用或未经人工确认（不得进入工作区消费集）" % key)
