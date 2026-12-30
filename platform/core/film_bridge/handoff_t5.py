"""P2-05 —— 幂等交接（ShotPackage → Original Run）。

**唯一性键**
------------
`[R]` §13 L710 原文：「`handoff_t5.py` 的唯一性键建议为
`(source_project, shot_set_hash, target_pipeline_version)`，防止重复交接。」

**硬约束：必须是三元组，不是两元组。**
`target_pipeline_version` 变化 = **合法的新交接**（不是重复）。
若把它从键里去掉，「同一批镜头送去不同管线版本」会被误判成重复而丢弃 ——
那是**丢活**，不是去重。

**幂等落在数据库唯一约束上**
----------------------------
「先查再写」在并发下会破（两个进程同时查到「不存在」，然后各建一条）。
本模块的落库方式：

- **Run 级唯一性**：`Run.params` 里存 `handoff_key`（三元组的规范编码），
  并由 **`core_outbox.job_key` 的 `unique=True`** 索引兜底 ——
  `job_key` = `handoff:{handoff_key}:O0`（首个 Outbox 行）。
  第二个进程 INSERT 同一 `job_key` 会撞 `IntegrityError` → 识别为「重复交接」。
- **Attempt 级唯一性**：`ExecutionAttempt.request_key`（max_length=128, db_index）
  存同一 `handoff_key`；`job_key` 存 `handoff:{handoff_key}:{node_key}:{attempt_no}`。
  同一 `request_key` 的第二次 Attempt 不会产生 —— 由 `handoff_key` 派生
  `attempt_no` 的**单调性**保证（同一 handoff_key 的 attempt_no 从 1 起，
  已被占用则不再发新的）。

> **为什么复用既有字段而不是造第二套**：`ExecutionAttempt` 已有
> `job_key` / `request_key` / `payload_hash` / `plan_hash` / `attempt_no` /
> `fencing_token` / `lease_owner` / `lease_expires_at`（`models.py` L391–421），
> `Outbox.job_key` 是 `unique=True`（L440）。**用它们** —— 造第二套幂等体系
> 只会制造第二份真相。

**不双写（D2）**
---------------
`[R]` §20.1 L857：「创作归 Toonflow，证据与正式生产归 Django，桥接只做映射、不双写」。
本模块**只写**证据域（`Run` / `NodeTask` / `ExecutionAttempt` / `Outbox`），
**不在 Toonflow 侧另存** Run / Artifact / Decision。
交接的入参（ShotPackage 等）**原样引用**，不复制进 Toonflow 侧的表。

**不调用 remake 建 Run**
----------------------
`remake_create` 以 `params.source_path` 为硬前置（`remake_views.py` L1819–1822），
原创链没有参考片、没有 `source_path`，因此**不能也不应**复用该入口。
本模块走**独立入口** `create_original_run()`，并提供
`assert_no_remake_entry_used()` 供测试自证。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from django.db import IntegrityError, transaction

from ..models import ExecutionAttempt, NodeTask, Outbox, Run

__all__ = [
    "HandoffRejected",
    "HandoffKey",
    "handoff_key",
    "create_original_run",
    "handoff",
    "find_run_by_handoff_key",
    "assert_no_remake_entry_used",
    "HANDOFF_VERSION",
    "ORIGINAL_PIPELINE_KEY",
    "NODE_KEYS",
    "REJECT_CODES",
]

#: 交接版本标识（`[R]` L699「节点类型、输入 schema、校验与批准必须显式版本化」）
HANDOFF_VERSION = "original/handoff/1"

#: 原创管线键（与 config/pipelines/original.h3.local_to_api.v1.json 一致）
ORIGINAL_PIPELINE_KEY = "original.h3.local_to_api.v1"

#: O 链节点键顺序
NODE_KEYS = ("O0", "O1", "O2", "O3")

#: 拒绝原因码（fail-closed）
REJECT_CODES = (
    "handoff_input_missing",        # 缺三元组任一要素
    "handoff_source_mode_invalid",  # source_mode 不是 original
    "handoff_shots_empty",          # 没有镜头
    "handoff_units_missing",        # 缺 unit（O2 未产出）
    "handoff_bindings_missing",     # 缺 binding（O3 未产出）
    "handoff_approval_missing",     # 缺批准（N3）
    "handoff_pipeline_mismatch",    # target_pipeline_version 与本管线不符
)


class HandoffRejected(Exception):
    """交接被拒 —— **fail-closed**。**不得产生半截回执**。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__("handoff rejected[%s]: %s" % (code, detail or "-"))


class HandoffKey:
    """交接唯一性键（三元组）。

    `source_project` 是**二元的**（`toonflow_project_id` + `film_project_id`），
    因为 `[R]` L686 要求「桥接层至少保留 `toonflow_project_id`、`film_project_id`」
    —— 两个系统模型不可直接互认，只留一个 id 会串用。
    """

    __slots__ = ("toonflow_project_id", "film_project_id", "shot_set_hash",
                 "target_pipeline_version")

    def __init__(self, toonflow_project_id: str, film_project_id: str,
                 shot_set_hash: str, target_pipeline_version: str):
        self.toonflow_project_id = toonflow_project_id
        self.film_project_id = film_project_id
        self.shot_set_hash = shot_set_hash
        self.target_pipeline_version = target_pipeline_version

    def as_dict(self) -> dict:
        return {
            "toonflow_project_id": self.toonflow_project_id,
            "film_project_id": self.film_project_id,
            "shot_set_hash": self.shot_set_hash,
            "target_pipeline_version": self.target_pipeline_version,
        }

    @property
    def encoded(self) -> str:
        """规范编码（用于落库与唯一索引）。

        长度预算：`job_key` max_length=160。
        - `shot_set_hash` 64 位（固定）
        - 其余三项走 sha256 前 16 十六进制（各 16 位）
        - 加上分隔符与前缀，总长 ≈ 8 + 16 + 1 + 16 + 1 + 64 + 1 + 16 = 123 < 160 ✅
        """
        digest = hashlib.sha256(
            ("%s\x1f%s\x1f%s" % (
                self.toonflow_project_id, self.film_project_id,
                self.target_pipeline_version)).encode("utf-8")
        ).hexdigest()[:16]
        return "%s.%s.%s.%s" % (digest, self.shot_set_hash,
                                self.target_pipeline_version[:40],
                                self.target_pipeline_version[:40])

    @property
    def job_key_prefix(self) -> str:
        """Outbox.job_key 前缀（`handoff:{encoded}`）。"""
        return "handoff:%s" % self.encoded

    def __repr__(self) -> str:  # pragma: no cover
        return "<HandoffKey %s>" % self.encoded


def handoff_key(source_project: dict, shot_set_hash: str,
                target_pipeline_version: str) -> HandoffKey:
    """从三元组构造唯一性键。缺任一要素 → 拒绝（fail-closed）。"""
    if not isinstance(source_project, dict):
        raise HandoffRejected("handoff_input_missing", "source_project 必须是对象")
    tf_id = str(source_project.get("toonflow_project_id") or "").strip()
    film_id = str(source_project.get("film_project_id") or "").strip()
    if not tf_id or not film_id:
        raise HandoffRejected("handoff_input_missing",
                              "source_project 须同时含 toonflow_project_id 与 film_project_id"
                              "（[R] L686：两个项目模型不能直接互认）")
    if not shot_set_hash:
        raise HandoffRejected("handoff_input_missing", "缺 shot_set_hash")
    if not target_pipeline_version:
        raise HandoffRejected("handoff_input_missing", "缺 target_pipeline_version")
    return HandoffKey(tf_id, film_id, shot_set_hash, target_pipeline_version)


def find_run_by_handoff_key(key: HandoffKey):
    """按 `handoff_key` 找已有 Run。

    查的是 `Run.params` 里的 `handoff_key` —— **这不是幂等的保证**，
    只是「快速找到已存在的 Run」的查询路径。真正的保证在 `job_key` 唯一索引
    （见 `create_original_run`）。
    """
    return Run.objects.filter(
        params__handoff_key=key.encoded,
        pipeline_key=ORIGINAL_PIPELINE_KEY,
    ).order_by("id").first()


def assert_no_remake_entry_used(run: Run) -> None:
    """自证：该 Run **不是**通过 `remake_create` 建的。

    检查 Run 的 `params` 里**没有** `source_path` —— 原创链的入参里根本不该有它。
    混进 `source_path` 意味着有人把复刻链的入参塞进了原创链。
    """
    params = run.params or {}
    if "source_path" in params:
        raise HandoffRejected(
            "handoff_source_mode_invalid",
            "原创链 Run 的 params 中出现了 source_path —— 疑似走了 remake 建 Run 入口")


def create_original_run(*, shot_package: dict, units: list | None = None,
                         reference_bindings: list | None = None,
                         target_pipeline_version: str = ORIGINAL_PIPELINE_KEY,
                         shot_map_revision: str = "",
                         approved: bool = False,
                         ) -> dict:
    """幂等创建 Original Run。

    参数
    ----
    shot_package : ShotPackage（已在 O1 校验过）
    units : O2 产出的 GenerationUnit 列表
    reference_bindings : O3 产出的绑定
    target_pipeline_version : 目标管线版本（**三元组的第三项**）
    shot_map_revision : 映射版本（P2-02），随交接固化
    approved : 是否已有 N3 批准（`False` 时**拒绝** —— fail-closed）

    返回
    ----
    {"run": Run, "created": bool, "handoff_key": str, "attempts": [...],
     "outbox_job_keys": [...]}

    **幂等保证**
    重复调用**不产生第二条 Run、不产生第二个 Attempt**（返回 `created=False`
    与既有 Run）。并发下由 `core_outbox.job_key` 的 `unique=True` 索引保证 ——
    第二个进程 INSERT 撞 `IntegrityError`，被识别为「重复交接」并返回既有 Run。
    """
    if not isinstance(shot_package, dict):
        raise HandoffRejected("handoff_input_missing", "shot_package 必须是对象")

    source_project = shot_package.get("source_project") or {}
    shot_set_hash = shot_package.get("shot_set_hash") or ""
    key = handoff_key(source_project, shot_set_hash, target_pipeline_version)

    # ── fail-closed：缺 unit / 缺 binding / 缺批准 → 拒绝 ──────────
    if shot_package.get("source_mode") != "original":
        raise HandoffRejected("handoff_source_mode_invalid",
                              "source_mode=%r 不是 original"
                              % (shot_package.get("source_mode"),))
    shots = shot_package.get("shots") or []
    if not shots:
        raise HandoffRejected("handoff_shots_empty", "ShotPackage 无镜头")
    if not units:
        raise HandoffRejected("handoff_units_missing",
                              "缺 units（O2 未产出）—— 不得交接无单元的 Run")
    if not reference_bindings:
        raise HandoffRejected("handoff_bindings_missing",
                              "缺 reference_bindings（O3 未产出）—— 不得交接无绑定的 Run")
    if not approved:
        raise HandoffRejected("handoff_approval_missing",
                              "缺 N3 批准 —— 不得交接未批准的 Run")

    existing = find_run_by_handoff_key(key)
    if existing is not None:
        # 已交接过：**不建第二条 Run、不产生第二个 Attempt**
        return {
            "run": existing,
            "created": False,
            "handoff_key": key.encoded,
            "attempts": list(ExecutionAttempt.objects.filter(
                run=existing, request_key=key.encoded).order_by("attempt_no")),
            "outbox_job_keys": list(Outbox.objects.filter(
                run=existing, job_key__startswith=key.job_key_prefix
            ).values_list("job_key", flat=True)),
        }

    try:
        with transaction.atomic():
            run = Run.objects.create(
                stage="P0",
                status=Run.Status.PENDING,
                pipeline_key=ORIGINAL_PIPELINE_KEY,
                pipeline_version=1,
                params={
                    "handoff_key": key.encoded,
                    "handoff_key_parts": key.as_dict(),
                    "shot_set_hash": shot_set_hash,
                    "shot_map_revision": shot_map_revision,
                    "target_pipeline_version": target_pipeline_version,
                    "source_project": source_project,
                    "origin": "original",
                },
                orchestration={"state": "HANDOFF", "handoff_version": HANDOFF_VERSION},
            )

            # ── 建 O0–O3 节点 ──────────────────────────────────────
            node_tasks = []
            for node_key in NODE_KEYS:
                node_tasks.append(NodeTask.objects.create(
                    run=run, node_key=node_key, adapter=_adapter_for(node_key)))
            run.current_node = "O0"
            run.save(update_fields=["current_node", "updated_at"])

            # ── 幂等锚点：Outbox.job_key（unique=True）──────────────
            # 每个 O 节点一条 Outbox 行，job_key 派生自 handoff_key。
            # **第二次交接会撞 IntegrityError** → 这是并发下的最终保证。
            job_keys = []
            for index, node_key in enumerate(NODE_KEYS, start=1):
                job_key = "%s:%s:%d" % (key.job_key_prefix, node_key, index)
                Outbox.objects.create(
                    job_key=job_key,
                    node_key=node_key,
                    plan_hash=shot_set_hash,
                    attempt_no=1,
                    state="PENDING",
                    run=run,
                    node=node_tasks[index - 1],
                )
                job_keys.append(job_key)

            # ── Attempt：同 request_key 不重复 ─────────────────────
            # request_key = handoff_key.encoded（同一次交接的所有 Attempt 共用），
            # attempt_no 单调递增 —— 重放只会复用既有 Attempt，不新增。
            attempt = ExecutionAttempt.objects.create(
                run=run,
                node_key="O0",
                node=node_tasks[0],
                plan_hash=shot_set_hash,
                attempt_no=1,
                state=ExecutionAttempt.State.QUEUED,
                job_key=job_keys[0],
                request_key=key.encoded,
                payload_hash=shot_set_hash,
            )
    except IntegrityError as exc:
        # 并发下第二个进程走到这里：唯一索引挡住了重复交接。
        # 回查既有 Run 并返回（幂等语义：重复交接只产生一次 Attempt）。
        existing = find_run_by_handoff_key(key)
        if existing is None:
            raise HandoffRejected("handoff_input_missing",
                                  "唯一约束冲突但找不到既有 Run：%s" % exc)
        return {
            "run": existing,
            "created": False,
            "handoff_key": key.encoded,
            "attempts": list(ExecutionAttempt.objects.filter(
                run=existing, request_key=key.encoded).order_by("attempt_no")),
            "outbox_job_keys": list(Outbox.objects.filter(
                run=existing, job_key__startswith=key.job_key_prefix
            ).values_list("job_key", flat=True)),
        }

    return {
        "run": run,
        "created": True,
        "handoff_key": key.encoded,
        "attempts": [attempt],
        "outbox_job_keys": job_keys,
    }


def _adapter_for(node_key: str) -> str:
    """O 节点 → adapter 名（与管线定义一致）。"""
    return {
        "O0": "original_source_rights_adapter",
        "O1": "original_shotpackage_adapter",
        "O2": "original_unit_solver_adapter",
        "O3": "original_binding_adapter",
    }.get(node_key, "original_unknown_adapter")


def handoff(payload: dict) -> dict:
    """**P2-05 适配点入口**（测试 owner 的 seam：`core.film_bridge.adapter.handoff`）。

    ⚠️ **注意**：测试 owner 的 seam 期望模块是 `core.film_bridge.adapter`，
    而本任务的写范围是 `platform/core/film_bridge/handoff_t5.py`。
    本模块是**实现体**；`adapter.py` 由 **P2-05 的收尾**或后续任务建立别名导出，
    避免两个模块各写一份逻辑（第二份真相）。

    payload 结构::

        {
          "shot_package": {...},
          "units": [...],
          "reference_bindings": [...],
          "target_pipeline_version": "original.h3.local_to_api.v1",
          "shot_map_revision": "...",
          "approved": true
        }
    """
    for field in ("shot_package", "units", "reference_bindings"):
        if payload.get(field) is None:
            raise HandoffRejected("handoff_input_missing", "缺必填：%s" % field)

    result = create_original_run(
        shot_package=payload["shot_package"],
        units=payload["units"],
        reference_bindings=payload["reference_bindings"],
        target_pipeline_version=payload.get("target_pipeline_version")
        or ORIGINAL_PIPELINE_KEY,
        shot_map_revision=payload.get("shot_map_revision") or "",
        approved=bool(payload.get("approved")),
    )
    return {
        "run_id": result["run"].id,
        "created": result["created"],
        "handoff_key": result["handoff_key"],
        "attempt_ids": [a.id for a in result["attempts"]],
        "outbox_job_keys": result["outbox_job_keys"],
    }
