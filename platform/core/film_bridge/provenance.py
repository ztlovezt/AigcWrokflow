"""原创产物的 provenance —— **不伪造 breakdown** 的区分机制。

`[R]` L699 原文：「它不是跳过 R0–R3，也不是**伪造 breakdown**，而是受控替换原创场景下的前置语义」。

本模块把这句话落成**可执行的结构性约束**：

1. O 链产出（units / content_map / reference_bindings）**必须**带 `provenance`，
   且 `provenance.mode == "original"`、`provenance.origin == "generated-from-shotpackage"`、
   `provenance.shot_set_hash` 非空。
2. 产出中**不得出现** `breakdown_path` 等 R1 专属字段 —— 出现即拒
   （那意味着有人把别的东西塞了进来冒充原创产出）。
3. 下游（R4 入口）消费前必须调 `require_original_provenance()`，
   缺 provenance / provenance 不对 → **拒绝**。

**为什么要结构化标记而不是靠命名约定**
----------------------------------------
「不伪造 breakdown」如果只靠「我们不这么干」的约定，就无法验证。
标记 + 强制校验让「下游误以为做了参考片拆解」这件事**变成可检出的错误**，
而不是靠人记得住。
"""
from __future__ import annotations

from typing import Any

__all__ = [
    "ProvenanceRejected",
    "ORIGIN_MARKER",
    "PROVENANCE_MODE_ORIGINAL",
    "FORBIDDEN_BREAKDOWN_KEYS",
    "require_original_provenance",
    "build_provenance",
]

#: 原创产物的来源标记
ORIGIN_MARKER = "generated-from-shotpackage"

#: 原创链的 provenance.mode
PROVENANCE_MODE_ORIGINAL = "original"

#: 原创产出中**不得出现**的键 —— 它们是 R1（参考片拆解）的专属产物
FORBIDDEN_BREAKDOWN_KEYS = (
    "breakdown_path",
    "breakdown_sha256",
    "breakdown_review_packet",
)


class ProvenanceRejected(Exception):
    """provenance 校验失败 —— **fail-closed**。"""


def build_provenance(*, shot_set_hash: str, node: str, version: str) -> dict:
    """构造 provenance 标记（O2/O3 产出共用）。

    返回的是**内层**标记（`{mode, origin, shot_set_hash, node, version}`），
    调用方需以 `{"provenance": build_provenance(...)}` 的形式挂到产出上。
    """
    return {
        "mode": PROVENANCE_MODE_ORIGINAL,
        "origin": ORIGIN_MARKER,
        "shot_set_hash": shot_set_hash,
        "node": node,
        "version": version,
    }


def require_original_provenance(payload: Any, *, where: str = "R4 入口") -> None:
    """下游消费原创产出前的**强制校验**。

    三条硬检查：
    1. `provenance` 存在；
    2. `provenance.mode == "original"` 且 `origin == ORIGIN_MARKER`；
    3. `provenance.shot_set_hash` 非空。

    另外：**若 payload 中出现 R1 专属的 breakdown 字段 → 拒绝**
    （那是「把别的东西冒充原创产出」）。

    任一不满足 → 抛 `ProvenanceRejected`。
    """
    if not isinstance(payload, dict):
        raise ProvenanceRejected("%s：期望对象，收到 %r" % (where, type(payload).__name__))

    prov = payload.get("provenance")
    if not isinstance(prov, dict) or not prov:
        raise ProvenanceRejected(
            "%s：缺 provenance —— 原创产出必须显式标记来源（%s / mode=original）"
            % (where, ORIGIN_MARKER))

    mode = prov.get("mode")
    if mode != PROVENANCE_MODE_ORIGINAL:
        raise ProvenanceRejected(
            "%s：provenance.mode=%r 不是 'original' —— 不得把非原创产出当作原创消费"
            % (where, mode))

    origin = prov.get("origin")
    if origin != ORIGIN_MARKER:
        raise ProvenanceRejected(
            "%s：provenance.origin=%r 不是 %r" % (where, origin, ORIGIN_MARKER))

    shot_set_hash = prov.get("shot_set_hash")
    if not shot_set_hash:
        raise ProvenanceRejected(
            "%s：provenance.shot_set_hash 为空 —— 无法回指是哪一份 ShotPackage" % where)

    for key in FORBIDDEN_BREAKDOWN_KEYS:
        if key in payload:
            raise ProvenanceRejected(
                "%s：原创产出中出现了 R1 专属字段 %r —— 不得混入参考片拆解产物"
                % (where, key))
