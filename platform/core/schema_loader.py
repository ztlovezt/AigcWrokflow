"""schema 加载器（Django 侧）。

与工具侧 `_tools/remake/schema_registry.py` **同源**：都只读
`config/schemas/index.json` 与其登记的 schema 文件——schema 内容不在代码里重复定义。

用途：平台侧校验 `PipelineDefinition` / `ExecutionPlan` / `Decision` /
`ExecutionAttempt` / `Outbox` / `CostReservation` / `Artifact manifest`。
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings


class SchemaError(Exception):
    """schema 校验失败 —— fail-closed。"""


def schema_dir() -> Path:
    """schema 目录。

    **优先用仓库的真实位置**（`platform/` 的上一级 / `config/schemas`）——
    测试用临时工作区时 WORKSPACE_ROOT 指向临时目录，那里没有 config/schemas，
    会让「写库前校验」在测试里变成假失败。WORKSPACE_ROOT 只作兜底。
    """
    repo = Path(__file__).resolve().parents[2]      # platform/core/ → 仓库根
    cand = repo / "config" / "schemas"
    if cand.is_dir():
        return cand
    return Path(settings.WORKSPACE_ROOT) / "config" / "schemas"


@lru_cache(maxsize=1)
def _index() -> dict:
    p = schema_dir() / "index.json"
    if not p.is_file():
        raise SchemaError("schema_index_missing: %s" % p)
    return json.loads(p.read_text(encoding="utf-8"))


@lru_cache(maxsize=32)
def load_schema(name: str) -> dict:
    entry = (_index().get("schemas") or {}).get(name)
    if not entry:
        raise SchemaError("schema_unknown: %s" % name)
    path = schema_dir() / entry["file"]
    if not path.is_file():
        raise SchemaError("schema_file_missing: %s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def validate_schema(name: str, obj: dict) -> dict:
    """按 schema 校验对象；失败抛 SchemaError。"""
    schema = load_schema(name)
    try:
        import jsonschema
    except ImportError:
        for key in schema.get("required", []):
            if key not in obj:
                raise SchemaError("%s: 缺必填字段 %s" % (name, key))
        return obj
    try:
        jsonschema.validate(obj, schema)
    except Exception as exc:
        raise SchemaError("%s: %s" % (name, exc)) from exc
    return obj


def schema_names() -> list:
    return sorted((_index().get("schemas") or {}).keys())


# ------------------------------------------------------------------ 规范化哈希
#
# 与工具侧 `_tools/remake/schema_registry.py` 的 `canonical_hash` **同语义**：
# 键排序、无多余空白、非 ASCII 原样保留；自指字段（plan_sha256 等）必须排除，
# 否则哈希自相矛盾。平台侧与工具侧算出的哈希必须能互相对上——这是「同一份事实
# 在两边是同一份」的底线。
#
# 本节只做**补充**（P1）：加载与校验逻辑一行未改。

SELF_REF_KEYS = frozenset({
    "plan_sha256", "decision_id_hash", "index_hash",
})
#: 只在**顶层**排除的自指键（红队 M1）。
#:
#: 此前 `content_sha256` / `sha256` 也在排除集合里，而排除是**逐层递归**的——
#: 于是 `reference_bindings[].content_sha256`（资产的字节哈希）根本不在
#: plan_sha256 的覆盖范围内：改掉绑定图的内容哈希，plan 哈希纹丝不动，
#: N3 批准对该变化完全不敏感。哈希必须覆盖**内容**，故把内容哈希排除
#: 限制在顶层（只排 plan 自身的自指字段）。
TOP_LEVEL_SELF_REF = frozenset({"plan_sha256", "content_sha256", "sha256"})


def canonical_json(obj) -> str:
    """规范化 JSON：键排序、无多余空白、非 ASCII 原样保留。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_hash(obj, exclude: frozenset = SELF_REF_KEYS, _top: bool = True) -> str:
    """对对象计算稳定哈希。

    红队 M1：自指字段的排除**只在顶层**生效——嵌套层（如绑定图里的
    `content_sha256`）必须参与哈希，否则「换掉资产字节哈希但 plan 哈希不变」
    这类篡改将无法被 N3 批准发现。
    """
    import hashlib
    if isinstance(obj, dict):
        drop = exclude if _top else frozenset()
        payload = {k: canonical_hash(v, exclude, _top=False) for k, v in sorted(obj.items())
                   if k not in drop}
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    if isinstance(obj, list):
        return hashlib.sha256(
            canonical_json([canonical_hash(v, exclude, _top=False) for v in obj]).encode("utf-8")
        ).hexdigest()
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()
