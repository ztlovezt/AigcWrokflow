"""ContextManifest 夹具构造器 —— 造**合法**清单，供 fail-closed 用例在其上做破坏。

只依赖 `docs/contract/_verify/context_manifest.py` 的公开 API
（`build_manifest` / `entry_hash` / `verify_manifest` / `scan_canary`），
不改契约模块本身。
"""
from __future__ import annotations

from typing import Any

#: 六类上下文条目类型（契约层 `ENTRY_TYPES`）
ALL_ENTRY_TYPES = ("document", "asset", "canvas", "skill", "knowledge", "tool_result")


def valid_request() -> dict[str, Any]:
    """一份合法的 provider 请求。"""
    return {
        "provider_id": "local-comfyui",
        "model_id": "h3-local",
        "workflow_id": "wf.image2video.base",
        "seed": 20261204,
        "negative": ["模糊", "变形手指"],
        "prompt": "一名穿深色风衣的女性转身",
        "params": {"cfg": 6.5},
        "reference_bindings": [],
    }


def valid_included(cm) -> list[dict[str, Any]]:
    """六类条目各一条（每条带正确的内容哈希）。"""
    raw = [
        {"entry_id": "doc:brief@1.0.0", "entry_type": "document", "version": "1.0.0",
         "source_ref": "docs/brief.md", "role": "shot_brief"},
        {"entry_id": "asset:char-a@sha", "entry_type": "asset", "version": "sha256:7f3a",
         "source_ref": "output/assets/char_a.png", "role": "reference"},
        {"entry_id": "canvas:proj-p1@rev3", "entry_type": "canvas", "version": "rev3",
         "source_ref": "toonflow://project/proj-p1/canvas", "role": "composition"},
        {"entry_id": "skill:07-F@2.1.0", "entry_type": "skill", "version": "2.1.0",
         "source_ref": "packages/skills/07-F", "role": "lighting"},
        {"entry_id": "knowledge:method@2026-11", "entry_type": "knowledge", "version": "2026-11",
         "source_ref": "output/knowledge/method", "role": "methodology"},
        {"entry_id": "tool:frame-analysis@1.0.0", "entry_type": "tool_result", "version": "1.0.0",
         "source_ref": "tool://frame_analysis/run-7", "role": "analysis"},
    ]
    for entry in raw:
        entry["content_hash"] = cm.entry_hash(entry)
    return raw


def valid_excluded(cm) -> list[dict[str, Any]]:
    """四条排除项（其中三条是 canary 哨兵）。"""
    raw = [
        {"entry_id": "doc:brief-draft@0.9.0", "entry_type": "document",
         "exclusion_reason": "draft_unlocked",
         "source_ref": "toonflow://project/proj-p1/drafts/brief_v0.9",
         "marker": "CANARY-DRAFT-9c1e"},
        {"entry_id": "canvas:proj-p1@rev2", "entry_type": "canvas",
         "exclusion_reason": "stale_revision",
         "source_ref": "toonflow://project/proj-p1/canvas@rev2",
         "marker": "CANARY-STALE-4b77"},
        {"entry_id": "asset:char-b@sha", "entry_type": "asset",
         "exclusion_reason": "other_project",
         "source_ref": "toonflow://project/proj-Q9/assets/char_b.png",
         "marker": "CANARY-OTHER-2a55"},
        {"entry_id": "knowledge:legacy@0.3", "entry_type": "knowledge",
         "exclusion_reason": "out_of_scope",
         "source_ref": "output/knowledge/legacy",
         "marker": "CANARY-OOS-8d31"},
    ]
    for entry in raw:
        entry["content_hash"] = cm.entry_hash(entry)
    return raw


def valid_manifest(cm) -> dict[str, Any]:
    """一份**通过** `verify_manifest(strict=True)` 的清单。"""
    return cm.build_manifest(
        manifest_version="cm/1",
        project_id="proj-p1",
        shot_set_hash="3f1c9a7e5b2d8046ae1c37f9b6d2508c4e7a1f3b95d6c2084ef7a1b3c5d9e602",
        included=valid_included(cm),
        excluded=valid_excluded(cm),
        provider_request=valid_request(),
    )
