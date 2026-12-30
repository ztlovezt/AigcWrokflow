"""适配点解析器 —— 本套件对实现方的**唯一**期望清单。

背景
----
P2-08 的依赖 P2-04~P2-07 尚未落地（`platform/core/film_bridge/` 目前只有本测试目录）。
若把用例直接绑死在一个猜测的 API 上，等实现落地时必然返工。

因此本文件采用「**期望清单 + 运行时解析**」：

* `SEAM_SPEC` 列出测试侧期望的适配点（模块 + 可调用对象 + 它服务于哪条验收）；
* 用例通过 `require("<key>")` 取用：实现未落地时 **skip 并给出精确原因**，
  落地后**自动激活**，无需改写测试。

这不是「让测试变绿」的旁门 —— 断言本身没有放松，
只是把「暂不可执行」如实标出来（`pytest.mark.pending_contract`）。
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class SeamSpec:
    """一个适配点的期望描述。"""

    key: str
    module: str
    attr: str
    purpose: str
    depends_on: str


#: 适配点清单 —— 实现方（P2-04~P2-07）需提供下列模块与可调用对象
#:
#: **路径已按主控裁定对齐到实际实现模块**（2026-12-05）：
#: 不新建 `adapter.py` 别名导出 —— 一个模块一份实现，避免两份真相。
SEAM_SPEC: dict[str, SeamSpec] = {
    "validate_shot_package": SeamSpec(
        key="validate_shot_package",
        module="core.film_bridge.contract",
        attr="validate_shot_package",
        purpose="O1：ShotPackage / 上下文校验（fail-closed，缺必填一律拒绝）",
        depends_on="P2-04 契约落地",
    ),
    "map_units": SeamSpec(
        key="map_units",
        module="core.film_bridge.mapping",
        attr="build_content_map",
        purpose="O2：Shot→GenerationUnit 映射与成本档",
        depends_on="P2-06 实现落地",
    ),
    "bind_assets": SeamSpec(
        key="bind_assets",
        module="core.film_bridge.binding",
        attr="build_manifest",
        purpose="O3：资产绑定与 manifest",
        depends_on="P2-06 实现落地",
    ),
    "handoff": SeamSpec(
        key="handoff",
        module="core.film_bridge.handoff_t5",
        attr="handoff",
        purpose="幂等交接：唯一性键 (source_project, shot_set_hash, target_pipeline_version)",
        depends_on="P2-05 实现落地",
    ),
    "current_lock": SeamSpec(
        key="current_lock",
        module="core.film_bridge.lock_service",
        attr="find_current_lock",
        purpose="读取「当前唯一锁」",
        depends_on="P2-07 实现落地",
    ),
    "lock_current_draft": SeamSpec(
        key="lock_current_draft",
        module="core.film_bridge.lock_service",
        attr="lock_draft",
        purpose="带 expected revision/hash 的锁稿（CAS，并发只允许一个当前锁）",
        depends_on="P2-07 实现落地",
    ),
}


class SeamMissing(Exception):
    """适配点尚未落地。"""


def resolve(key: str) -> Callable[..., Any] | None:
    """解析适配点；不存在返回 None（不抛异常，便于用例自行给出可读原因）。"""
    spec = SEAM_SPEC.get(key)
    if spec is None:
        raise KeyError("未登记的适配点 %r" % key)
    try:
        module = importlib.import_module(spec.module)
    except ModuleNotFoundError:
        return None
    fn = getattr(module, spec.attr, None)
    return fn if callable(fn) else None


def require(key: str) -> Callable[..., Any]:
    """解析适配点；不存在则 **skip**，并给出「缺什么、归谁、为什么」。

    skip 原因必须具体到「模块名 + 可调用名 + 依赖任务」，
    避免交接时还要再问一遍。
    """
    import pytest

    spec = SEAM_SPEC.get(key)
    if spec is None:
        raise KeyError("未登记的适配点 %r" % key)
    fn = resolve(key)
    if fn is None:
        pytest.skip(
            "适配点未落地：%s.%s（用途：%s；依赖：%s）"
            % (spec.module, spec.attr, spec.purpose, spec.depends_on)
        )
    return fn
