"""O3 —— 资产绑定与 manifest（fail-closed）。

**六要素之一：validator**（其余五项：input schema / gate / 产出物 / 拒绝条件 / 版本标识）。

O3 把 `content_map` 的槽位绑定到资产库中的 `asset_id`，产出 **Run 级与单元级**
`reference_bindings`（`[R]` L704 缺口的另一半）。

**允许无参考图**
----------------
`[R]` L705 原文：「哪些镜头/模型允许无参考图，**不能虚构『每镜必须有图』的规则**」。
本节点的处置：
- `content_map` 里带 `unbound_reason` 的槽位 → **不需要**绑定，正常放行；
- 但若该槽位被声明为「需要参考」（无 `unbound_reason`）而**又没有绑定** → **拒绝**
  （这才是真正该拒的情形：需要而没绑）；
- 绝不因为「缺参考图」而拒绝一个确实不需要参考的镜头。

**绑定资产的内容一致性**
------------------------
绑定资产的 `asset_sha256` 必须与 `[BOM]` 台账一致，否则拒绝 ——
资产内容变了而绑定未变 = 静默漂移，且这种漂移要到出片时才发现。

本节点**只读** `docs/legal/ASSET-BOM.csv`（那是安全/权利 owner 的写范围）。
"""
from __future__ import annotations

from typing import Any

from .rights import load_asset_bom

__all__ = [
    "BindingRejected",
    "validate_o3",
    "build_manifest",
    "O3_VERSION",
    "SCOPE_RUN",
    "SCOPE_UNIT",
]

#: O3 节点的版本标识（`[R]` L699「必须显式版本化」）
O3_VERSION = "original/o3/1"

SCOPE_RUN = "run"
SCOPE_UNIT = "unit"

#: `unbound_reason` 的受控词表 —— 出现即「本槽位不需要参考」
UNBOUND_REASONS = frozenset({
    "no_reference_required",   # 模型/镜头确实不需要参考图
    "identity_from_prompt",    # 身份由提示词表达，不需要参考图
})


class BindingRejected(Exception):
    """O3 校验失败 —— **fail-closed**。"""

    def __init__(self, failures: list[str], node: str = "O3"):
        self.failures = list(failures)
        self.node = node
        super().__init__("%s rejected: %s" % (node, "; ".join(self.failures) or "-"))


def build_manifest(units: list[dict], *, shot_set_hash: str,
                   source_project: dict | None = None) -> dict:
    """产出 binding manifest（`[R]` L704 的 Run 级 + 单元级 bindings 形态）。

    manifest 记录：
    - `run_bindings`：scope=run 的绑定（整个 Run 共用的资产，如角色定妆图）
    - `unit_bindings`：scope=unit 的绑定（单单元私有的资产）
    - `unbound_slots`：显式声明「不需要参考」的槽位（**不是**漏绑）

    **不静默省略**：需要绑定却没绑的槽位由 `validate_o3` 拒绝，
    不允许悄悄从 manifest 里消失。
    """
    run_bindings: list[dict] = []
    unit_bindings: list[dict] = []
    unbound: list[dict] = []

    for unit in units:
        unit_id = unit.get("unit_id")
        for binding in unit.get("reference_bindings") or []:
            entry = dict(binding)
            entry.setdefault("scope", SCOPE_UNIT)
            if entry["scope"] == SCOPE_RUN:
                run_bindings.append(entry)
            else:
                unit_bindings.append(entry)
        for slot, content in (unit.get("content_map") or {}).items():
            if content.get("asset_id"):
                continue
            reason = content.get("unbound_reason")
            if reason:
                unbound.append({
                    "unit_id": unit_id,
                    "slot": slot,
                    "unbound_reason": reason,
                })

    return {
        "schema": "original/binding-manifest/1",
        "version": O3_VERSION,
        "shot_set_hash": shot_set_hash,
        "source_project": source_project or {},
        "run_bindings": run_bindings,
        "unit_bindings": unit_bindings,
        "unbound_slots": unbound,
        "provenance": {
            "mode": "original",
            "origin": "generated-from-shotpackage",
            "node": "O3",
        },
    }


def validate_o3(payload: dict, *, bom: dict[str, dict] | None = None) -> dict:
    """O3 节点入口：**六要素齐全才执行**，缺一项即拒。

    payload 结构（由 `core.film_bridge.schemas.o3-input.schema.json` 约束）：

        {
          "node": "O3",
          "version": "original/o3/1",
          "shot_package": {...},
          "units": [...],                 # O2 产出
          "content_map": {...},           # O2 产出
          "reference_bindings": [...]     # 创作域带来的绑定声明
        }
    """
    for field in ("node", "version", "shot_package", "units"):
        if payload.get(field) is None:
            raise BindingRejected(["缺必填：%s" % field], node="O3")

    package = payload["shot_package"]
    units = payload["units"]
    if not isinstance(units, list) or not units:
        raise BindingRejected(["units 为空 —— 无单元可绑定"], node="O3")

    bom_rows = bom if bom is not None else load_asset_bom()
    failures: list[str] = []

    # ── 绑定声明的校验 ───────────────────────────────────────────
    declared = payload.get("reference_bindings") or []
    if not isinstance(declared, list):
        raise BindingRejected(["reference_bindings 必须是数组"], node="O3")

    by_slot: dict[str, dict] = {}
    for binding in declared:
        if not isinstance(binding, dict):
            failures.append("reference_bindings 含非对象条目")
            continue
        slot = binding.get("slot")
        asset_id = binding.get("asset_id")
        if not slot:
            failures.append("绑定缺 slot")
            continue
        if not asset_id:
            failures.append("绑定 %s 缺 asset_id" % slot)
            continue
        scope = binding.get("scope") or SCOPE_UNIT
        if scope not in (SCOPE_RUN, SCOPE_UNIT):
            failures.append("绑定 %s 的 scope=%r 非法（只能是 run / unit）" % (slot, scope))
            continue
        # 资产必须在 [BOM] 在册
        row = bom_rows.get(asset_id)
        if row is None:
            failures.append("绑定 %s 的资产 %s 不在 [BOM] 台账中 —— 无记录即无授权" % (slot, asset_id))
            continue
        # 内容哈希一致（防静默漂移）
        declared_sha = binding.get("asset_sha256")
        ledger_sha = (row.get("asset_sha256") or "").strip()
        if declared_sha and ledger_sha and declared_sha != ledger_sha:
            failures.append("绑定 %s 的 asset_sha256 与 [BOM] 不一致（资产内容已变，绑定未更新）" % slot)
        by_slot.setdefault(slot, binding)

    # ── 槽位覆盖检查：需要绑的必须绑了 ───────────────────────────
    for unit in units:
        unit_id = unit.get("unit_id")
        content_map = unit.get("content_map") or {}
        unit_bindings = {b.get("slot"): b for b in (unit.get("reference_bindings") or [])}
        for slot, content in content_map.items():
            if content.get("asset_id"):
                continue                      # 单元自带绑定
            if slot in unit_bindings or slot in by_slot:
                continue                      # 已被绑定声明覆盖
            reason = content.get("unbound_reason")
            if reason in UNBOUND_REASONS:
                continue                      # 显式声明不需要参考 —— 放行
            if reason:
                failures.append("单元 %s 槽位 %s 的 unbound_reason=%r 不在受控词表内"
                                % (unit_id, slot, reason))
                continue
            failures.append("单元 %s 的槽位 %s 需要绑定但未绑定"
                            "（不虚构『每镜必须有图』：确无需要的须显式标 unbound_reason）"
                            % (unit_id, slot))

    if failures:
        raise BindingRejected(failures, node="O3")

    # ── 组装带绑定的 units ───────────────────────────────────────
    bound_units: list[dict] = []
    for unit in units:
        new_unit = dict(unit)
        merged: list[dict] = list(unit.get("reference_bindings") or [])
        for slot, binding in by_slot.items():
            if not any(b.get("slot") == slot for b in merged):
                merged.append(dict(binding))
        new_unit["reference_bindings"] = merged
        bound_units.append(new_unit)

    manifest = build_manifest(
        bound_units,
        shot_set_hash=package.get("shot_set_hash"),
        source_project=package.get("source_project"),
    )

    return {
        "node": "O3",
        "version": O3_VERSION,
        "units": bound_units,
        "reference_bindings": [b for b in by_slot.values()],
        "asset_checklist": manifest,
        "binding_manifest": manifest,
    }
