"""领域对象构造器 —— 只造**平台侧证据态**对象（D2：不造 Toonflow 内部对象）。

构造器只负责把 `platform/core/models.py` 的既有模型填成**合法**形态，
不复制业务规则，也不新增字段。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def _hash_of(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def make_run(**overrides: Any):
    """建一个 Run。"""
    from core.models import Run

    params = {
        "stage": Run.Stage.P0,
        "status": Run.Status.PENDING,
        "pipeline_key": "original.h3.local_to_api.v1",
        "params": {"source": "film_bridge.tests"},
    }
    params.update(overrides.pop("params", {}) or {})
    fields = {"stage": params["stage"], "status": params["status"],
              "pipeline_key": params["pipeline_key"], "params": params}
    fields.update(overrides)
    return Run.objects.create(**fields)


def make_node_task(run, node_key: str = "N3", **overrides: Any):
    """建一个 NodeTask。"""
    from core.models import NodeTask

    fields = {"run": run, "node_key": node_key, "status": NodeTask.Status.PENDING}
    fields.update(overrides)
    return NodeTask.objects.create(**fields)


def make_decision(*, run=None, gate: str = "N3", target_type: str = "plan",
                  target_hash: str = "", verdict: str = "approve",
                  reviewed_objects: list[dict] | None = None, **overrides: Any):
    """建一条 Decision（人工批准记录）。

    `Decision.save()` 会用 `config/schemas/decision.schema.json` 做 fail-closed 校验，
    所以这里的 `review_evidence` 必须是**合规**形态：
    N2/N3/N5/N6 这类「方案类」闸门要求 `reviewed_objects` 非空
    （`models.py` L291–293：硬塞 `frames_sampled` 是伪造）。
    """
    from core.models import Decision

    if not target_hash:
        target_hash = _hash_of({"gate": gate, "target_type": target_type, "reviewed": reviewed_objects or []})
    if reviewed_objects is None:
        reviewed_objects = [{"kind": "unit", "id": "unit-0001"}]
    evidence = {
        "reviewed_objects": reviewed_objects,
        "diff_notes": "P2-08 测试夹具：已复核方案对象",
    }
    fields = {
        "gate": gate,
        "target_type": target_type,
        "target_id": "",
        "target_hash": target_hash,
        "verdict": verdict,
        "reason": "P2-08 测试夹具",
        "operator": "tests",
        "review_evidence": evidence,
    }
    fields.update(overrides)
    return Decision.objects.create(**fields)


def make_artifact(run, *, type: str = "derived", path: str = "out/derived/x.json",
                  asset_key: str = "", checksum: str = "", **overrides: Any):
    """建一个 Artifact。"""
    from core.models import Artifact

    fields = {
        "run": run,
        "type": type,
        "path": path,
        "asset_key": asset_key,
        "checksum": checksum or _hash_of({"path": path}),
        "material_class": Artifact.MaterialClass.OWN,
        "status": Artifact.Status.OK,
    }
    fields.update(overrides)
    return Artifact.objects.create(**fields)


def make_attempt(run, *, node_key: str = "N3", plan_hash: str = "",
                 attempt_no: int = 1, **overrides: Any):
    """建一个 ExecutionAttempt。"""
    from core.models import ExecutionAttempt

    fields = {
        "run": run,
        "node_key": node_key,
        "plan_hash": plan_hash or _hash_of({"node": node_key, "no": attempt_no}),
        "attempt_no": attempt_no,
        "state": ExecutionAttempt.State.QUEUED,
    }
    fields.update(overrides)
    return ExecutionAttempt.objects.create(**fields)


def make_asset(*, asset_id: str = "asset-test-001", run=None, path: str = "assets/a.png",
               content_sha256: str = "", **overrides: Any):
    """建一个 Asset。"""
    from core.models import Asset

    fields = {
        "asset_id": asset_id,
        "asset_type": Asset.AssetType.CHARACTER,
        "path": path,
        "content_sha256": content_sha256 or _hash_of({"asset_id": asset_id}),
        "material_class": "own",
        "moderation": {"result": "pass"},
        "run": run,
    }
    fields.update(overrides)
    return Asset.objects.create(**fields)


def make_outbox(run, *, job_key: str = "", node_key: str = "N3", **overrides: Any):
    """建一条 Outbox（事务性派发意图）。"""
    from core.models import Outbox

    fields = {
        "run": run,
        "job_key": job_key or _hash_of({"run": run.pk, "node": node_key})[:32],
        "node_key": node_key,
        "plan_hash": _hash_of({"job": node_key}),
        "attempt_no": 1,
        "state": Outbox.State.PENDING,
    }
    fields.update(overrides)
    return Outbox.objects.create(**fields)
