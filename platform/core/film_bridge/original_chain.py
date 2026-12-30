"""P4-09 · O 链（原创前置）执行体：O0 → O1 → O2 → O3。

== 为什么有这一层 ==

`config/pipelines/original.h3.local_to_api.v1.json` 定义了 O 链四个节点
（O0 来源与权利校验 / O1 ShotPackage 与上下文校验 / O2 GenerationUnit 与成本档 /
O3 资产绑定与 manifest），但**执行体未落地** —— 只有 `handoff_t5.py` 里
`create_original_run` 建出的 `NodeTask` 行与 adapter 名。

四个节点的**语义层全部已实现**（不在本模块重写）：

| 节点 | 语义层实现 | 异常类型 |
|---|---|---|
| O0 | `rights.validate_o0` | `RightsRejected` |
| O1 | `contract.validate_o1` / `validate_shot_package` | `ContractRejected` |
| O2 | `mapping.validate_o2` | `MappingRejected` |
| O3 | `binding.validate_o3` / `build_manifest` | `BindingRejected` |

**D2 不双写**：本模块**只做编排**（取输入 → 调语义层 → 归一化产出 →
写 NodeTask.progress），**不复制**任何校验逻辑、不复制任何字段口径。

== provenance（`不伪造 breakdown`）==

* O2 产出**自带** provenance（`mapping.validate_o2` 内部已挂）——
  `mode=original` / `origin=generated-from-shotpackage` / `shot_set_hash` 非空；
* O3 产出由本模块**补挂**同一口径的 provenance；
* 两者都**不得**出现 `breakdown_path` / `breakdown_sha256` / `breakdown_review_packet`
  —— 那是 R1（参考片拆解）的专属产物，混入即拒
  （`platform/core/film_bridge/provenance.py`）。

== 节点状态 ==

每个 O 节点返回统一形状::

    {"node": "O0", "version": "...", "state": "DONE", "progress": {...}}

**fail-closed**：任何一步失败 ⇒ 抛 `OriginalChainError`（带 reason_code），
**不**降级放行、**不**留半成品产物。
"""
from __future__ import annotations

from typing import Any

from . import binding, contract, mapping, provenance, rights

__all__ = [
    "OriginalChainError",
    "run_o0",
    "run_o1",
    "run_o2",
    "run_o3",
    "run_o_chain",
    "O_CHAIN",
    "O_NODE_VERSIONS",
]


class OriginalChainError(Exception):
    """O 链执行失败 —— **fail-closed**（带 reason_code + reason_text）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


#: O 链各节点的实现版本（写进 `provenance.version` 与节点产出）。
O_NODE_VERSIONS = {
    "O0": "original/o0/1",
    "O1": "original/o1/1",
    "O2": "original/o2/1",
    "O3": "original/o3/1",
}

#: O 链节点顺序（与 `config/pipelines/original.h3.local_to_api.v1.json` 一致）。
O_CHAIN = ("O0", "O1", "O2", "O3")

#: **上游节点产出 → 下游节点入参**的转发表。
#:
#: O3 的入参需要 O2 产出的 `units` 与 `content_map`（节点定义
#: `O3.consumes = ["units", "content_map", "shot_package", "rights_ledger"]`）。
#: 转发在这里**显式声明**，不靠「调用方自己记得传」——
#: 漏传 ⇒ 节点报 `o3_input_missing`，而不是静默地绑定错。
_CHAIN_FORWARD = {
    ("O2", "O3"): ("units", "content_map"),
}


def _guard(fn, *args, **kwargs):
    """调语义层，把它的 fail-closed 异常统一转成 `OriginalChainError`。

    **不吞异常、不放行**：语义层的拒绝判定就是本层的判定。
    """
    try:
        return fn(*args, **kwargs)
    except rights.RightsRejected as exc:
        raise OriginalChainError("o0_rights_rejected", _fail_text(exc)) from exc
    except contract.ContractRejected as exc:
        raise OriginalChainError("o1_contract_rejected", _fail_text(exc)) from exc
    except mapping.MappingRejected as exc:
        raise OriginalChainError("o2_mapping_rejected", _fail_text(exc)) from exc
    except binding.BindingRejected as exc:
        raise OriginalChainError("o3_binding_rejected", _fail_text(exc)) from exc
    except provenance.ProvenanceRejected as exc:
        raise OriginalChainError("provenance_rejected", str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 —— 语义层的其它异常同样拒绝
        raise OriginalChainError(
            "original_chain_rejected", "%s: %s" % (type(exc).__name__, exc)) from exc


def _fail_text(exc) -> str:
    """把语义层的 failures 列表拼成一行可读文本。"""
    failures = getattr(exc, "failures", None)
    if isinstance(failures, list) and failures:
        return "；".join(str(f) for f in failures)
    return str(exc)


def _strip_breakdown(progress: dict) -> dict:
    """移除 R1 专属字段 —— **不伪造 breakdown**。"""
    out = dict(progress)
    for key in provenance.FORBIDDEN_BREAKDOWN_KEYS:
        out.pop(key, None)
    return out


# ---------------------------------------------------------------------------
# O0 · 来源与权利校验
# ---------------------------------------------------------------------------

def run_o0(payload: dict) -> dict:
    """O0：核对 [BOM] 与 [SKILL] 两份台账 + 出网许可。

    台账缺失 ⇒ 拒绝（**无台账即无权利依据**）。
    """
    if not isinstance(payload, dict):
        raise OriginalChainError("o0_input_invalid", "O0 入参必须是对象")
    result = _guard(rights.validate_o0, payload)
    return {
        "node": "O0",
        "version": O_NODE_VERSIONS["O0"],
        "state": "DONE",
        "progress": result,
    }


# ---------------------------------------------------------------------------
# O1 · ShotPackage 与上下文校验
# ---------------------------------------------------------------------------

def run_o1(payload: dict) -> dict:
    """O1：校验 ShotPackage（含 ContextManifest 交叉比对 + canary）。"""
    if not isinstance(payload, dict):
        raise OriginalChainError("o1_input_invalid", "O1 入参必须是对象")
    result = _guard(contract.validate_o1, payload)
    return {
        "node": "O1",
        "version": O_NODE_VERSIONS["O1"],
        "state": "DONE",
        "progress": result,
    }


# ---------------------------------------------------------------------------
# O2 · GenerationUnit 与成本档
# ---------------------------------------------------------------------------

def run_o2(payload: dict) -> dict:
    """O2：单元划分 + content_map + 成本档（**产出自带 provenance**）。"""
    if not isinstance(payload, dict):
        raise OriginalChainError("o2_input_invalid", "O2 入参必须是对象")
    result = _guard(mapping.validate_o2, payload)

    package = payload.get("shot_package") or {}
    shot_set_hash = package.get("shot_set_hash") or ""
    if not shot_set_hash:
        raise OriginalChainError("o2_shot_set_hash_missing",
                                 "ShotPackage 缺 shot_set_hash —— 无法标记 provenance")

    progress = _strip_breakdown(result)
    # O2 的 provenance 由语义层挂在 units 上（不在顶层）；
    # 顶层再挂一份，便于 R4 入口直接读。
    progress["provenance"] = provenance.build_provenance(
        shot_set_hash=shot_set_hash, node="O2", version=O_NODE_VERSIONS["O2"])

    return {
        "node": "O2",
        "version": O_NODE_VERSIONS["O2"],
        "state": "DONE",
        "progress": progress,
    }


# ---------------------------------------------------------------------------
# O3 · 资产绑定与 manifest
# ---------------------------------------------------------------------------

def run_o3(payload: dict) -> dict:
    """O3：绑定校验 + manifest 构建（**补挂 provenance**）。"""
    if not isinstance(payload, dict):
        raise OriginalChainError("o3_input_invalid", "O3 入参必须是对象")
    result = _guard(binding.validate_o3, payload)

    package = payload.get("shot_package") or {}
    shot_set_hash = package.get("shot_set_hash") or ""
    if not shot_set_hash:
        raise OriginalChainError("o3_shot_set_hash_missing",
                                 "ShotPackage 缺 shot_set_hash —— 无法标记 provenance")

    progress = _strip_breakdown(result)
    progress["provenance"] = provenance.build_provenance(
        shot_set_hash=shot_set_hash, node="O3", version=O_NODE_VERSIONS["O3"])

    return {
        "node": "O3",
        "version": O_NODE_VERSIONS["O3"],
        "state": "DONE",
        "progress": progress,
    }


# ---------------------------------------------------------------------------
# 编排：一次跑完 O0 → O3
# ---------------------------------------------------------------------------

_RUNNERS = {
    "O0": run_o0,
    "O1": run_o1,
    "O2": run_o2,
    "O3": run_o3,
}


def run_o_chain(inputs: dict[str, Any]) -> dict:
    """按 O0 → O1 → O2 → O3 顺序执行，返回各节点产出。

    `inputs` 形如 `{"O0": {...}, "O1": {...}, "O2": {...}, "O3": {...}}`。

    **上游产出自动转发**：`_CHAIN_FORWARD` 声明的字段（如 O2 的 `units` /
    `content_map` → O3）由本函数注入；**调用方显式给出的值优先**（不覆盖）。

    **逐节点 fail-closed**：任一节点失败 ⇒ 立即抛出，**不**继续后面的节点
    （O2 没产出就不能做 O3 —— 这正是依赖纪律）。
    """
    results: dict[str, dict] = {}
    for node_key in O_CHAIN:
        payload = dict((inputs or {}).get(node_key) or {})
        if not payload:
            raise OriginalChainError(
                "%s_input_missing" % node_key.lower(),
                "缺 %s 的输入 —— 不得跳过 O 链节点" % node_key)
        # 上游产出转发（显式声明，不覆盖调用方给的）
        for (upstream, downstream), fields in _CHAIN_FORWARD.items():
            if downstream != node_key:
                continue
            up = results.get(upstream)
            if not up:
                continue
            up_progress = up.get("progress") or {}
            for field in fields:
                if field not in payload and field in up_progress:
                    payload[field] = up_progress[field]
        results[node_key] = _RUNNERS[node_key](payload)
    return results
