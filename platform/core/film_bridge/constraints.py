"""P3-04：本步需求（阶段约束）与作品路线。

== 冻结口径 ==

`docs/contract/P3-FREEZE.md` §3（F4-1 … F4-10）。

== 两条线的划分 ==

* **A 线（约束 → ContextManifest → 真实 payload / hash）**：本模块的
  `attach_constraints_to_manifest` / `build_creation_payload` /
  `serialize_creation_payload` / `compute_payload_hash` / `verify_replay`。
* **B 线（切路线 → 新 revision + 标脏）**：本模块的 `switch_route`，
  **复用 P3-02 的公共接口**（`revisions.propagate_stale`），
  **不新建**路线专用的版本或失效逻辑（F4-6）。

== 「真实 payload」的判定（F4-7 / F4-9）==

**自造 JSON 字符串不算真实 payload**。本模块的口径：

* payload 由 `build_creation_payload()` **装配**（不是手写 JSON 字面量）；
* **序列化**走 `serialize_creation_payload()` —— `json.dumps(..., sort_keys=True,
  ensure_ascii=False)`，与平台既有真实出站 `storyboard_llm.build_user_prompt()`
  **同口径**（确定性排序 ⇒ 可重放）；
* **hash 对最终序列化结果计算**（F4-2：不是对约束片段单独留 hash）。

== 出网边界（F4-8 / F4-10）==

创作链的**真实 provider 通道**在 Toonflow fork 侧（`packages/providers`），
平台侧**尚无已注册的 provider 适配器**。因此本轮做到
「**真实序列化 + 内容寻址 hash + 重放一致 + canary**」这一层，
**出网调用**登记为 Provider owner 对齐项 —— **不用 mock 通道冒充「已验证」**。
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any

from .manifest import compute_context_manifest_hash, verify_manifest
from .revisions import StaleMark, clear_route_stale, propagate_stale

logger = logging.getLogger(__name__)


class ConstraintError(Exception):
    """约束装配错误（fail-closed）。"""


@dataclass(frozen=True)
class StageConstraints:
    """「本步需求」—— 阶段约束。

    `saved` 是**硬门禁**：安装版口径「**仅仅填了一个文本框，但还没有保存，
    不能算已经交给模型**」（`E-Y4-05` 同源）。`saved=False` ⇒ **不进入 payload**。
    """

    stage: str
    #: 约束条目（作品形式、时长、必须保留的内容…）。
    items: dict[str, Any] = field(default_factory=dict)
    #: 是否**已保存**。未保存 ⇒ 不生效（F4-1 的前置）。
    saved: bool = False
    #: 约束来源（`manual` / `imported` / `route`）。
    source: str = "manual"
    #: 作品路线标识（若由路线带入）。
    route_id: str = ""


def effective_constraints(constraints: StageConstraints | None) -> dict[str, Any]:
    """**未保存不生效** —— 未保存的约束返回空字典（不放行、不半生效）。"""
    if constraints is None:
        return {}
    if not constraints.saved:
        return {}
    return dict(constraints.items or {})


def build_creation_payload(stage: str, constraints: StageConstraints | None, *,
                           context: dict[str, Any] | None = None) -> dict[str, Any]:
    """装配**创作侧** payload（创作态归 T6；不是 T5 的分镜 payload）。

    * 约束**只在已保存时**进入（F4-1）；
    * payload 由本函数**装配**，**不是**手写 JSON（F4-7）。
    """
    items = effective_constraints(constraints)
    payload: dict[str, Any] = {
        "stage": stage,
        "constraints": items,
        "context": dict(context or {}),
    }
    if constraints is not None and constraints.source:
        payload["constraint_source"] = constraints.source
    if constraints is not None and constraints.route_id:
        payload["route_id"] = constraints.route_id
    return payload


def serialize_creation_payload(payload: dict[str, Any]) -> str:
    """**真实序列化** —— 与 `storyboard_llm.build_user_prompt` 同口径。

    `sort_keys=True` ⇒ 键序确定 ⇒ **同输入必得同字符串**（重放一致的前提）。
    """
    if not isinstance(payload, dict):
        raise ConstraintError("payload 必须是 dict")
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def compute_payload_hash(payload: dict[str, Any] | str) -> str:
    """对**最终 payload**（序列化后）计算内容寻址 hash（F4-2）。"""
    text = payload if isinstance(payload, str) else serialize_creation_payload(payload)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def attach_constraints_to_manifest(manifest: dict[str, Any], *,
                                    stage: str,
                                    constraints: StageConstraints | None,
                                    context: dict[str, Any] | None = None) -> dict[str, Any]:
    """把阶段约束装配进 **ContextManifest**（F4-1 的唯一入口）。

    返回**新** manifest（原对象不改）；`context` 里的阶段约束进入
    `manifest["stage_constraints"][stage]`。
    """
    if not isinstance(manifest, dict):
        raise ConstraintError("manifest 必须是 dict")
    items = effective_constraints(constraints)
    new_manifest = dict(manifest)
    stage_constraints = dict(new_manifest.get("stage_constraints") or {})
    if items:
        stage_constraints[stage] = {
            "items": items,
            "source": constraints.source if constraints else "manual",
            "saved": True,
            "route_id": constraints.route_id if constraints else "",
        }
    new_manifest["stage_constraints"] = stage_constraints
    new_manifest["context_manifest_hash"] = compute_context_manifest_hash(new_manifest)
    return new_manifest


def verify_replay(payload: dict[str, Any], expected_hash: str) -> bool:
    """重放一致性（F4-3）：同一 Manifest + 同一 revision ⇒ 同一 payload hash。

    hash 变了 ⇒ 装配不确定 ⇒ **阻断**（返回 False，由调用方拒绝继续）。
    """
    return compute_payload_hash(payload) == expected_hash


def scan_payload_canary(payload: dict[str, Any], canaries: list[dict]) -> list[dict]:
    """canary 检查 —— 在**真实序列化后的 payload** 上查（F4-10）。

    这里查的是**最终 payload**，不是 `included` 哈希列表
    （P2-03 场景 5 的反证：只查 included 列表会漏）。
    """
    from .manifest import scan_canary as _scan

    text = serialize_creation_payload(payload)
    return _scan(text, canaries)


# ────────────────────────────────────────────────────────────── B 线：作品路线

@dataclass(frozen=True)
class RouteSwitch:
    """切路线结果（**复用 P3-02 的传播接口**）。"""

    project_id: str
    route_id: str
    previous_route_id: str
    #: 下游被标脏的阶段（F4-6：走 P3-02 的 `propagate_stale`）。
    stale_marks: list[StaleMark] = field(default_factory=list)
    #: **切回原路线**时清掉的标脏阶段（2026-12-12 E2E 修 BUG-05：让切路线可逆）。
    cleared_stale: list[str] = field(default_factory=list)
    #: 本次是否为「切回原路线」（⇒ 不标脏，只清标脏）。
    reverted: bool = False

    @property
    def stale_stage_ids(self) -> list[str]:
        return [m.stage for m in self.stale_marks]


def switch_route(project_id: str, route_id: str, *,
                 previous_route_id: str = "",
                 upstream_stage: str = "S01",
                 from_revision: int = 0,
                 revert_to_origin: bool = False) -> RouteSwitch:
    """**切路线** ⇒ 下游标脏（F4-6）。

    * **复用** P3-02 的 `propagate_stale`，`stale_reason = "route_changed"`；
    * **不新建**路线专用的版本或失效逻辑；
    * 路由切换**不改写**任何已采用产物（那是 P2-06 的 restore 面）。

    `upstream_stage` 是「路线变更」被登记到的阶段（默认 S01：故事方向）。

    == `revert_to_origin`（2026-12-12 E2E 修 BUG-05：让切路线可逆）==
    **切回原路线**时，产物与原路线**重新一致** ⇒ 标脏的理由不再成立 ⇒
    **清除** `route_changed` 造成的标脏，**不**重新标脏。
    ⇒ 一次误切不再需要重跑 7 个阶段。
    """
    if not (project_id or "").strip():
        raise ConstraintError("project_id 不能为空")
    if not (route_id or "").strip():
        raise ConstraintError("route_id 不能为空")
    if revert_to_origin:
        cleared = clear_route_stale(project_id, reason="route_changed")
        logger.info("切回原路线：project=%s route→%s，清除标脏 %d 个阶段",
                    project_id, route_id, len(cleared))
        return RouteSwitch(
            project_id=project_id,
            route_id=route_id,
            previous_route_id=previous_route_id,
            stale_marks=[],
            cleared_stale=list(cleared),
            reverted=True,
        )
    marks = propagate_stale(
        project_id, upstream_stage,
        reason="route_changed", from_revision=from_revision,
    )
    logger.info("切路线：project=%s route %s→%s，标脏 %d 个下游阶段",
                project_id, previous_route_id or "-", route_id, len(marks))
    return RouteSwitch(
        project_id=project_id,
        route_id=route_id,
        previous_route_id=previous_route_id,
        stale_marks=list(marks),
    )


def manifest_with_constraints(manifest: dict[str, Any], *,
                               stage: str,
                               constraints: StageConstraints | None,
                               context: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    """装配 Manifest 并返回（manifest, manifest_hash）。"""
    new_manifest = attach_constraints_to_manifest(
        manifest, stage=stage, constraints=constraints, context=context,
    )
    problems = verify_manifest(new_manifest, strict=False)
    if problems:
        # fail-closed：装配后 Manifest 不合法 ⇒ 不放行
        raise ConstraintError("装配后的 ContextManifest 校验失败：%s" % "; ".join(problems))
    return new_manifest, new_manifest["context_manifest_hash"]
