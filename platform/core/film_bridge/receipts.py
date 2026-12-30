"""P2-07 —— 回执分层：`ShotExecutionReceipt` + `ProductionReceipt`。

`[R]` §10.3 L591 原文（**逐字**，本模块的规范依据）：

> 「**回执分层**：`ShotExecutionReceipt` 是逐 GenerationUnit/Attempt 的执行事实，
> 使用 `shot_ids[] + shot_map_revision` 保留一对多镜头映射，**R5 即可产生**；
> R6/R7 追加质检与成本状态；R8 只有成功时才追加最终发布产物与批准。
> `ProductionReceipt` 是整包聚合，包含 `items[]` 与 `aggregate_status`，
> **可在任意阶段只读返回**。它**不是只在 R8 才存在的 FinalReceipt**，
> 也不要求 R8 可用才能同步中间状态。」

三条不可违反的语义
------------------
1. **逐 Unit 回执在 R5 就产生**（不是等 R8）。
2. **整包聚合在任意阶段可只读返回**（R5/R6/R7 都能返回中间态）。
3. **R8 不可用 → `aggregate_status = BLOCKED_R8`** ——
   **不是** FAILED（那会谎称「跑了但出错」），**不是**静默跳过。

**不双写（D2）**
---------------
回执是**证据域**的产物（`[R]` §20.1 L857：证据与正式生产归 Django）。
本模块**只读** `Run` / `ExecutionAttempt` / `Artifact` / `Decision`，
把既有执行事实**映射**成回执；**不新建第二套执行事实**，**不回写 Toonflow**。

**不合并两层**
-------------
`ShotExecutionReceipt` 与 `ProductionReceipt` 是**两种东西**，不可合并：
前者是「一次执行发生了什么」，后者是「整包现在什么状态」。
合并会丢掉「同一批镜头里哪几个单元跑成了」这个事实。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

__all__ = [
    "RECEIPTS_VERSION",
    "ShotExecutionReceipt",
    "ProductionReceipt",
    "build_shot_execution_receipt",
    "build_production_receipt",
    "aggregate_status",
    "STATUS_SUCCEEDED",
    "STATUS_FAILED",
    "STATUS_RUNNING",
    "STATUS_PENDING",
    "STATUS_BLOCKED_R8",
    "AGGREGATE_SUCCEEDED",
    "AGGREGATE_FAILED",
    "AGGREGATE_PARTIAL",
    "AGGREGATE_IN_PROGRESS",
    "AGGREGATE_BLOCKED_R8",
    "KIND_PREVIEW",
    "KIND_FINAL",
    "PreviewNotFinal",
    "classify_artifact_kind",
    "shot_receipt_kind",
    "production_receipt_kind",
    "require_final",
]

#: 回执契约版本标识
RECEIPTS_VERSION = "original/receipts/1"

# ── 逐 Unit 状态 ───────────────────────────────────────────────
STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"

# ── 整包聚合状态 ───────────────────────────────────────────────
AGGREGATE_IN_PROGRESS = "IN_PROGRESS"
AGGREGATE_SUCCEEDED = "SUCCEEDED"
AGGREGATE_PARTIAL = "PARTIAL"
AGGREGATE_FAILED = "FAILED"
#: **R8 不可用**时的聚合状态（既不是 FAILED，也不是静默跳过）
AGGREGATE_BLOCKED_R8 = "BLOCKED_R8"

# ── Preview / Final 分型（D11）─────────────────────────────────
#: 样片 / 中间产物 —— **不是**正式交付物
KIND_PREVIEW = "preview"
#: 正式产物 —— 只有 R8 成功才允许出现
KIND_FINAL = "final"

#: 产物类型 → 分型（**证据驱动**：产物是哪个节点、哪类产物决定的，不靠命名约定）
_ARTIFACT_KIND_RULES = {
    # R5 样片：本地 768p 预览 —— 是 Preview，**不得**标成 Final
    ("R5", "sample_video"): KIND_PREVIEW,
    ("R5", "sample_qa"): KIND_PREVIEW,
    # P4-04 白模预演：拍摄前的走位/运镜参考 —— 是 Preview，**不得**标成 Final
    ("previz", "previz_keyframe"): KIND_PREVIEW,
    ("previz", "previz_manifest"): KIND_PREVIEW,
    # R8 成片：2K 拼回成功才产生 —— 这才是 Final
    ("R8", "final_video"): KIND_FINAL,
    ("R8", "assembly_receipt"): KIND_FINAL,
}


class PreviewNotFinal(Exception):
    """**Preview 冒充 Final** —— fail-closed。

    D11：Preview 与 Final **并存但分型**。下游（交付 / 发布 / 导出）要 Final 时，
    拿到 Preview 必须被拒 —— 否则「样片当正片交付」就成为可能。
    """

#: ExecutionAttempt.State → 逐 Unit 状态
_ATTEMPT_STATE_MAP = {
    "QUEUED": STATUS_PENDING,
    "STARTING": STATUS_RUNNING,
    "SUBMITTING": STATUS_RUNNING,
    "SUBMITTED": STATUS_RUNNING,
    "RUNNING": STATUS_RUNNING,
    "HEALING": STATUS_RUNNING,
    "SUCCEEDED": STATUS_SUCCEEDED,
    "FAILED": STATUS_FAILED,
    "RECONCILE_REQUIRED": STATUS_FAILED,
    "CANCELLED": STATUS_FAILED,
}


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha256(obj: Any) -> str:
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


class ShotExecutionReceipt:
    """**逐 GenerationUnit / Attempt** 的执行事实。

    字段（对应 `[R]` L634 的回执形态）：

    | 字段 | 依据 | 说明 |
    |---|---|---|
    | `shot_set_hash` | `[R]` L634 | 所属 ShotPackage 的哈希 |
    | `generation_unit_id` | `[R]` L634 | 单元稳定身份 |
    | `shot_ids[]` | `[R]` L634 | **一个 unit 聚合多个 shot 时保留全部映射，不强制一对一** |
    | `shot_map_revision` | `[R]` L472/L634 | 映射版本；必须与生成时的映射一致，否则回执无法证明「这一镜由哪次执行产出」 |
    | `t5_run_id` | `[R]` L634 | 证据域 Run |
    | `attempt_id` | `[R]` L634 | 执行尝试 |
    | `artifact_hashes[]` | `[R]` L634 | 产物哈希 |
    | `payload_hash` | `[R]` L634 | 实际提交负载哈希 |
    | `status` | `[R]` L634 | 逐 Unit 状态 |

    **附加（本文新增，不改 `[R]` 的形态）**：`unit_key`（Run 内寻址）、
    `qa`（R6 追加）、`cost`（R7 追加）、`release`（R8 成功才追加）。
    """

    __slots__ = ("shot_set_hash", "generation_unit_id", "shot_ids", "shot_map_revision",
                 "t5_run_id", "attempt_id", "artifact_hashes", "payload_hash", "status",
                 "unit_key", "qa", "cost", "release", "created_at")

    def __init__(self, *, shot_set_hash: str, generation_unit_id: str,
                 shot_ids: list, shot_map_revision: str, t5_run_id: int,
                 attempt_id: int, artifact_hashes: list, payload_hash: str,
                 status: str, unit_key: str = "", qa: dict | None = None,
                 cost: dict | None = None, release: dict | None = None,
                 created_at: str = ""):
        self.shot_set_hash = shot_set_hash
        self.generation_unit_id = generation_unit_id
        self.shot_ids = list(shot_ids)
        self.shot_map_revision = shot_map_revision
        self.t5_run_id = t5_run_id
        self.attempt_id = attempt_id
        self.artifact_hashes = list(artifact_hashes)
        self.payload_hash = payload_hash
        self.status = status
        self.unit_key = unit_key
        self.qa = qa
        self.cost = cost
        self.release = release
        self.created_at = created_at

    def as_dict(self) -> dict:
        out = {
            "schema": "original/shot-execution-receipt/1",
            "version": RECEIPTS_VERSION,
            "shot_set_hash": self.shot_set_hash,
            "generation_unit_id": self.generation_unit_id,
            "shot_ids": list(self.shot_ids),
            "shot_map_revision": self.shot_map_revision,
            "t5_run_id": self.t5_run_id,
            "attempt_id": self.attempt_id,
            "artifact_hashes": list(self.artifact_hashes),
            "payload_hash": self.payload_hash,
            "status": self.status,
            "unit_key": self.unit_key,
            # D11 分型（P4-07）：派生自证据（`release` 只有 R8 成功才追加），
            # 不新增事实，只把「这一单元有没有 Final 产物」显式标出。
            "output_kind": shot_receipt_kind(self),
        }
        if self.qa is not None:
            out["qa"] = self.qa
        if self.cost is not None:
            out["cost"] = self.cost
        if self.release is not None:
            out["release"] = self.release
        if self.created_at:
            out["created_at"] = self.created_at
        return out

    @property
    def receipt_hash(self) -> str:
        """回执自身的哈希（内容寻址，便于对账）。"""
        payload = self.as_dict()
        payload.pop("schema", None)
        payload.pop("version", None)
        return _sha256(payload)

    def __repr__(self) -> str:  # pragma: no cover
        return "<ShotExecutionReceipt %s %s %s>" % (
            self.generation_unit_id, self.status, self.shot_ids)


class ProductionReceipt:
    """**整包聚合**回执。

    字段：

    | 字段 | 依据 | 说明 |
    |---|---|---|
    | `shot_set_hash` | `[R]` L636 | 整包所属 ShotPackage |
    | `t5_run_id` | `[R]` L636 | 证据域 Run |
    | `items[]` | `[R]` L636 | 逐条 `ShotExecutionReceipt` |
    | `aggregate_status` | `[R]` L636 | 聚合状态 |
    | `receipt_revision` | `[R]` L636 | 聚合版本号；内容变化即递增 |

    **可在任意阶段只读返回** —— R5/R6/R7 都能返回中间态。
    """

    __slots__ = ("shot_set_hash", "t5_run_id", "items", "aggregate_status",
                 "receipt_revision", "target_pipeline_version", "shot_map_revision",
                 "asset_provenance")

    def __init__(self, *, shot_set_hash: str, t5_run_id: int,
                 items: list, aggregate_status: str, receipt_revision: int,
                 target_pipeline_version: str = "", shot_map_revision: str = "",
                 asset_provenance: dict | None = None):
        self.shot_set_hash = shot_set_hash
        self.t5_run_id = t5_run_id
        self.items = list(items)
        self.aggregate_status = aggregate_status
        self.receipt_revision = receipt_revision
        self.target_pipeline_version = target_pipeline_version
        self.shot_map_revision = shot_map_revision
        #: P4-08 · D10 可辨识：项目资产来源摘要（给了才携带，与 qa/cost/release 同纪律）
        self.asset_provenance = asset_provenance

    def as_dict(self) -> dict:
        out = {
            "schema": "original/production-receipt/1",
            "version": RECEIPTS_VERSION,
            "shot_set_hash": self.shot_set_hash,
            "t5_run_id": self.t5_run_id,
            "target_pipeline_version": self.target_pipeline_version,
            "shot_map_revision": self.shot_map_revision,
            "items": [item.as_dict() if isinstance(item, ShotExecutionReceipt) else item
                      for item in self.items],
            "aggregate_status": self.aggregate_status,
            # D11 分型（P4-07）：`SUCCEEDED` ⇒ final；其余一切中间态 ⇒ preview。
            "output_kind": production_receipt_kind(self),
            "receipt_revision": self.receipt_revision,
        }
        if self.asset_provenance is not None:
            out["asset_provenance"] = self.asset_provenance
        return out

    @property
    def receipt_hash(self) -> str:
        payload = self.as_dict()
        payload.pop("schema", None)
        payload.pop("version", None)
        return _sha256(payload)

    def __repr__(self) -> str:  # pragma: no cover
        return "<ProductionReceipt %s %s items=%d rev=%d>" % (
            self.shot_set_hash[:12], self.aggregate_status,
            len(self.items), self.receipt_revision)


def aggregate_status(item_statuses: list, *, r8_available: bool = True,
                    r8_reached: bool = False) -> str:
    """由逐 Unit 状态聚合出整包状态。

    **R8 不可用 → `BLOCKED_R8`**（不是 FAILED，不是静默跳过）。

    聚合规则：

    | 条件 | 结果 | 理由 |
    |---|---|---|
    | 无 item | `IN_PROGRESS` | 还没有执行事实 |
    | 任一 item 非 succeeded | `IN_PROGRESS` | 还在跑，或有失败项 |
    | 全部 succeeded 且 **已到 R8** 且 R8 不可用 | **`BLOCKED_R8`** | R8 该跑却跑不了 —— 真阻塞 |
    | 全部 succeeded 且 已到 R8 且 R8 可用 | `SUCCEEDED` | 全链路走完 |
    | 全部 succeeded 但**尚未到 R8** | `IN_PROGRESS` | R5–R7 已完成，中间态照样可返回 |

    > **`r8_reached` 与 `r8_available` 必须分开**。
    > 「还没到 R8」（中间态，`IN_PROGRESS`）与「到了 R8 但 R8 不可用」（真阻塞，
    > `BLOCKED_R8`）是两件不同的事 —— 混为一谈会让「R5–R7 的中间态」被误报成阻塞，
    > 也就违背了 `[R]` L591「可在任意阶段只读返回」的要求。
    """
    if not item_statuses:
        return AGGREGATE_IN_PROGRESS
    if any(status != STATUS_SUCCEEDED for status in item_statuses):
        return AGGREGATE_IN_PROGRESS
    if not r8_reached:
        # R5–R7 已完成，但尚未到 R8 —— **中间态**，不是阻塞。
        return AGGREGATE_IN_PROGRESS
    if not r8_available:
        return AGGREGATE_BLOCKED_R8
    return AGGREGATE_SUCCEEDED


# ---------------------------------------------------------------------------
# Preview / Final 分型（D11 · P4-07）
# ---------------------------------------------------------------------------

def classify_artifact_kind(*, artifact_type: str, node_key: str = "") -> str:
    """产物的**分型**（Preview / Final）—— 证据驱动，fail-closed。

    规则（`_ARTIFACT_KIND_RULES`）：
    * R5 的 `sample_video` / `sample_qa` ⇒ **Preview**（本地样片，不是交付物）；
    * R8 的 `final_video` / `assembly_receipt` ⇒ **Final**（2K 拼回成功才产生）；
    * **未登记的 (node, type) 组合 ⇒ 拒绝** —— 不知道是什么就不能分型，
      **不得**默认成 Preview（那会让「未知产物」混进样片区），
      更不得默认成 Final。
    """
    key = (node_key or "", artifact_type or "")
    kind = _ARTIFACT_KIND_RULES.get(key)
    if kind is None:
        raise PreviewNotFinal(
            "未登记的产物分型：node=%r type=%r —— 不得默认归类（fail-closed）"
            % (node_key, artifact_type))
    return kind


def shot_receipt_kind(receipt: "ShotExecutionReceipt") -> str:
    """逐 Unit 回执的分型：**`release` 存在 ⇒ Final，否则 ⇒ Preview**。

    依据 P2-07 的既有语义：`release`（最终产物与批准）**只有 R8 成功才追加**。
    所以「有没有 release」就是「这一单元有没有 Final 产物」的**证据**，
    不需要新增任何字段。
    """
    return KIND_FINAL if getattr(receipt, "release", None) else KIND_PREVIEW


def production_receipt_kind(receipt: "ProductionReceipt") -> str:
    """整包回执的分型：**`aggregate_status == SUCCEEDED` ⇒ Final，否则 ⇒ Preview**。

    `SUCCEEDED` 的定义（见 `aggregate_status`）已经包含
    「全部单元成功 + 已到 R8 + R8 可用」—— 即**正式闭环走完**。
    其它一切中间态（含 `BLOCKED_R8`）都是 Preview：
    这与 D11「R8 未接前正式闭环标未验证」逐字对应。
    """
    return (KIND_FINAL if receipt.aggregate_status == AGGREGATE_SUCCEEDED
            else KIND_PREVIEW)


def require_final(receipt: "ProductionReceipt") -> "ProductionReceipt":
    """**Preview 不冒充 Final** 的执行点：要 Final 的下游必须过这道闸。

    * 回执分型是 Final ⇒ 原样返回；
    * 否则 ⇒ 抛 `PreviewNotFinal`，并带上当前聚合状态
      （`IN_PROGRESS` = 还在跑；`BLOCKED_R8` = R8 不可用 —— 两种「不是 Final」
      的原因不同，调用方据此给不同的处置提示）。
    """
    kind = production_receipt_kind(receipt)
    if kind != KIND_FINAL:
        raise PreviewNotFinal(
            "要 Final 但当前是 Preview（aggregate_status=%s）——"
            "Preview 不得冒充 Final 交付" % receipt.aggregate_status)
    return receipt


def build_shot_execution_receipt(*, shot_set_hash: str, generation_unit_id: str,
                                 shot_ids: list, shot_map_revision: str,
                                 attempt, artifact_hashes: list | None = None,
                                 qa: dict | None = None, cost: dict | None = None,
                                 release: dict | None = None) -> ShotExecutionReceipt:
    """由一个 `ExecutionAttempt` 构造逐 Unit 回执。

    **R5 即可产生** —— 不依赖 R6/R7/R8。`qa` / `cost` / `release` 是**后续追加**的字段，
    缺失时该键**不出现在**回执里（而不是填 null 占位）。
    """
    if attempt is None:
        raise ValueError("缺 attempt —— 不得产出无执行事实的回执")
    state = getattr(attempt, "state", "") or ""
    status = _ATTEMPT_STATE_MAP.get(state, STATUS_PENDING)
    return ShotExecutionReceipt(
        shot_set_hash=shot_set_hash,
        generation_unit_id=generation_unit_id,
        shot_ids=shot_ids,
        shot_map_revision=shot_map_revision,
        t5_run_id=attempt.run_id,
        attempt_id=attempt.id,
        artifact_hashes=list(artifact_hashes or []),
        payload_hash=getattr(attempt, "payload_hash", "") or "",
        status=status,
        unit_key=getattr(attempt, "node_key", "") or "",
        qa=qa,
        cost=cost,
        release=release,
    )


def build_production_receipt(*, shot_set_hash: str, t5_run_id: int,
                             items: list, receipt_revision: int,
                             target_pipeline_version: str = "",
                             shot_map_revision: str = "",
                             r8_available: bool = True,
                             r8_reached: bool = False,
                             asset_provenance: dict | None = None) -> ProductionReceipt:
    """由逐 Unit 回执聚合出整包回执。

    **可在任意阶段只读返回** —— 调用方不需要等 R8。

    `r8_reached` 与 `r8_available` 的区别见 `aggregate_status()` 的说明：
    - `r8_reached=False`（还没到 R8）→ 中间态 `IN_PROGRESS`；
    - `r8_reached=True` 且 `r8_available=False` → `BLOCKED_R8`（真阻塞）。
    """
    statuses = [item.status if isinstance(item, ShotExecutionReceipt)
                else item.get("status", STATUS_PENDING) for item in items]
    return ProductionReceipt(
        shot_set_hash=shot_set_hash,
        t5_run_id=t5_run_id,
        items=list(items),
        aggregate_status=aggregate_status(
            statuses, r8_available=r8_available, r8_reached=r8_reached),
        receipt_revision=receipt_revision,
        target_pipeline_version=target_pipeline_version,
        shot_map_revision=shot_map_revision,
        asset_provenance=asset_provenance,
    )
