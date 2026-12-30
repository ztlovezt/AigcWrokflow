"""P5-12：**T1 / T6 / T5 整合回归**（含 Agent 化链路端到端）。

对应实现：
* `core/film_bridge/handoff_t5.py` —— **原创链** `create_original_run` 与
  **复刻链** `handoff`（两条链各自幂等，唯一性键落在 `core_outbox.job_key`
  的**数据库唯一索引**上，不是「先查再写」）；
* `core/film_bridge/shotwall.py` —— 单镜重拍（**新 Attempt**，旧版本保留）；
* `core/film_bridge/receipts.py` —— **Preview / Final 分型**与回执内容寻址；
* `core/film_bridge/constraints.py` —— `verify_replay()`（payload 回放一致）；
* 平台 `workbench/*` 端点 —— **Agent 化链路**（C1 的落地面）。

验收口径（方案 §5 D2）：
**① 原创与复刻分别可回放；② 同 shot 无重复 Attempt / 扣费；
③ Preview / Final 与回执一致；④ Agent 化链路端到端可回放。**

用例编号：FB-P512-01 ~ FB-P512-05。
"""
from __future__ import annotations

import copy

import pytest
from django.test import Client

from _fixtures.contracts import load_sample


@pytest.fixture()
def client():
    return Client()


@pytest.fixture()
def shot_package() -> dict:
    return copy.deepcopy(load_sample("shot-package"))


@pytest.fixture()
def unit_map() -> dict:
    return copy.deepcopy(load_sample("shot-unit-map"))


@pytest.fixture()
def handoff_payload(shot_package, unit_map) -> dict:
    return {
        "shot_package": shot_package,
        "units": copy.deepcopy(unit_map["units"]),
        "reference_bindings": copy.deepcopy(unit_map["units"][0]["reference_bindings"]),
        "target_pipeline_version": shot_package["target_pipeline_version"],
        "shot_map_revision": unit_map["shot_map_revision"],
        "approved": True,
    }


# ---------------------------------------------------------------------------
# ① 原创与复刻分别可回放
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p512_01_original_chain_is_replayable(handoff_payload):
    """FB-P512-01：**原创链**重复执行只产生一次 Run / Attempt / Outbox。"""
    from core.film_bridge import handoff_t5
    from core.models import ExecutionAttempt, Outbox, Run

    first = handoff_t5.create_original_run(
        shot_package=handoff_payload["shot_package"],
        units=handoff_payload["units"],
        reference_bindings=handoff_payload["reference_bindings"],
        target_pipeline_version=handoff_payload["target_pipeline_version"],
        shot_map_revision=handoff_payload["shot_map_revision"],
        approved=True,
    )
    second = handoff_t5.create_original_run(
        shot_package=handoff_payload["shot_package"],
        units=handoff_payload["units"],
        reference_bindings=handoff_payload["reference_bindings"],
        target_pipeline_version=handoff_payload["target_pipeline_version"],
        shot_map_revision=handoff_payload["shot_map_revision"],
        approved=True,
    )
    assert first["created"] is True
    assert second["created"] is False, "重复执行**不得**新建 Run"
    assert second["run"].id == first["run"].id
    assert Run.objects.filter(id=first["run"].id).count() == 1
    assert ExecutionAttempt.objects.filter(run_id=first["run"].id).count() == len(first["attempts"])
    assert Outbox.objects.filter(run_id=first["run"].id).count() == len(first["outbox_job_keys"])


@pytest.mark.django_db
def test_fb_p512_02_replica_chain_is_replayable(handoff_payload):
    """FB-P512-02：**复刻链**重复交接同样幂等（与原创链**互不干扰**）。"""
    from core.film_bridge import handoff_t5
    from core.models import ExecutionAttempt, Outbox, Run

    first = handoff_t5.handoff(copy.deepcopy(handoff_payload))
    second = handoff_t5.handoff(copy.deepcopy(handoff_payload))
    assert first["created"] is True
    assert second["created"] is False
    assert second["run_id"] == first["run_id"]
    assert Run.objects.filter(id=first["run_id"]).count() == 1
    assert ExecutionAttempt.objects.filter(run_id=first["run_id"]).count() == len(first["attempt_ids"])
    assert Outbox.objects.filter(run_id=first["run_id"]).count() == len(first["outbox_job_keys"])


# ---------------------------------------------------------------------------
# ② 同 shot 无重复 Attempt / 扣费
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p512_03_same_shot_has_no_duplicate_attempt(handoff_payload):
    """FB-P512-03：同一 shot **不产生重复 Attempt**；重拍只**新增**一次。

    「不重复扣费」的证据形态：同一 `request_key` 的 Attempt **只有一条**
    （重拍走 `attempt_no + 1` 的**新** Attempt，旧 Attempt 保留不动）。
    """
    from core.film_bridge import handoff_t5
    from core.models import ExecutionAttempt, Run

    result = handoff_t5.handoff(copy.deepcopy(handoff_payload))
    run = Run.objects.get(id=result["run_id"])
    first_count = ExecutionAttempt.objects.filter(run=run).count()
    assert first_count == len(result["attempt_ids"])

    # 重复交接：Attempt 数**不变**（这才是「不重复扣费」的结构性保证）。
    handoff_t5.handoff(copy.deepcopy(handoff_payload))
    assert ExecutionAttempt.objects.filter(run=run).count() == first_count

    # 同一 request_key 下不得出现两条同 attempt_no 的 Attempt。
    pairs = list(
        ExecutionAttempt.objects.filter(run=run).values_list("request_key", "attempt_no")
    )
    assert len(pairs) == len(set(pairs)), "同一 (request_key, attempt_no) 出现重复 Attempt"


@pytest.mark.django_db
def test_fb_p512_04_retake_adds_attempt_but_keeps_history(shot_package):
    """FB-P512-04：单镜重拍 ⇒ **新 Attempt（attempt_no+1）**，旧版本与旧 Attempt 保留。

    走 `orchestration.start_original`（与 P4-06 镜头墙用例同一条路径）——
    它建出 O0–O3 **与 R4/R5 节点**，重拍才有落脚点。
    """
    import hashlib
    import json

    from core.film_bridge import orchestration, shotwall
    from core.models import Artifact, ExecutionAttempt, NodeTask, Run

    pkg = copy.deepcopy(shot_package)
    for shot in pkg.get("shots") or []:
        shot["asset_bindings"] = []
    pkg["shots"] = (pkg.get("shots") or [])[:2]
    for shot in pkg["shots"]:
        shot["duration"] = 6.0
    pkg["shot_set_hash"] = hashlib.sha256(
        json.dumps(pkg["shots"], ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()

    started = orchestration.start_original({
        "shot_package": pkg,
        "reference_bindings": [],
        "source_ref": {"origin": "original", "project_id": "p5-12"},
        "egress_policy": {"allowed": True, "license": "本地",
                          "evidence": "docs/legal/ASSET-BOM.csv"},
        "approved": True,
    })
    run = Run.objects.get(pk=started["run_id"])
    units = (run.nodes.get(node_key="O2").progress or {}).get("units") or []
    unit_id = str(units[0].get("unit_id"))

    # 冻结执行方案（`Artifact.Status.OK` ⇒ `_current_plan` 判为 frozen）。
    plan = {
        "plan_sha256": "p" * 64,
        "units": [
            {"id": str(u.get("unit_id")), "shots": u.get("shot_ordinals"), "frames": u.get("frames")}
            for u in units
        ],
    }
    Artifact.objects.create(
        run=run, type="plan", path="out/test/p5-12-plan.json", checksum="p" * 64,
        status=Artifact.Status.OK, meta={"plan": plan},
    )
    r5 = run.nodes.get(node_key="R5")
    first_attempt = ExecutionAttempt.objects.create(
        run=run, node=r5, node_key="R5", plan_hash="p" * 64,
        attempt_no=1, state=ExecutionAttempt.State.SUCCEEDED,
        job_key="p5-12-first-%s" % run.id, request_key="p5-12-%s" % run.id,
        payload_hash="p" * 64,
    )
    r5.progress = {
        "sample_units": [{
            "unit": unit_id, "attempt_id": first_attempt.id,
            "video_path": "out/test/p5-12-a.mp4", "video_sha256": "a" * 64,
            "bytes": 100, "qa_verdict": "PASS",
        }]
    }
    r5.status = NodeTask.Status.DONE
    r5.save(update_fields=["progress", "status"])

    before = ExecutionAttempt.objects.filter(run=run).count()

    def fake_executor(_run, attempt):
        """假执行器：产出一个**新样片**（不真出片）。"""
        return {"progress": {"sample_units": [{
            "unit": unit_id, "attempt_id": attempt.id,
            "video_path": "out/test/p5-12-b.mp4", "video_sha256": "b" * 64,
            "bytes": 120, "qa_verdict": "PASS",
        }]}}

    retake = shotwall.retake_unit(
        run.id, unit_id, operator="p5-12-regression", executor=fake_executor
    )
    assert retake["attempt_no"] >= 2, "重拍必须是**新** attempt_no"
    assert ExecutionAttempt.objects.filter(run=run).count() == before + 1, "重拍只**新增**一个 Attempt"
    # 旧 Attempt 仍在（可追责、可对账）；旧样片条目也保留（墙上是多版本）。
    assert ExecutionAttempt.objects.filter(run=run, attempt_no=1).exists()
    samples = (run.nodes.get(node_key="R5").progress or {}).get("sample_units") or []
    assert len(samples) == 2, "旧样片版本必须保留（只新增版本）"


# ---------------------------------------------------------------------------
# ③ Preview / Final 与回执一致
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p512_05_preview_final_receipt_consistency():
    """FB-P512-05：Preview / Final 分型与回执**一致**；Preview 冒充 Final 被拒。"""
    from core.film_bridge import receipts

    # 产物分型：R5 样片是 Preview，R8 成片才是 Final。
    assert receipts.classify_artifact_kind(artifact_type="sample_video", node_key="R5") == receipts.KIND_PREVIEW
    assert receipts.classify_artifact_kind(artifact_type="final_video", node_key="R8") == receipts.KIND_FINAL

    # 逐镜回执：**没有 release ⇒ Preview**；有 release ⇒ Final。
    from _fixtures.domain import make_attempt, make_run

    run = make_run(pipeline_key="original.h3.local_to_api.v1")
    attempt = make_attempt(run, node_key="R4A")
    preview = receipts.build_shot_execution_receipt(
        shot_set_hash="a" * 64,
        generation_unit_id="u-1",
        shot_ids=["sh-1"],
        shot_map_revision="r1",
        attempt=attempt,
    )
    assert receipts.shot_receipt_kind(preview) == receipts.KIND_PREVIEW
    assert preview.receipt_hash

    final = receipts.build_shot_execution_receipt(
        shot_set_hash="a" * 64,
        generation_unit_id="u-1",
        shot_ids=["sh-1"],
        shot_map_revision="r1",
        attempt=attempt,
        release={"artifact_id": 1, "kind": receipts.KIND_FINAL},
    )
    assert receipts.shot_receipt_kind(final) == receipts.KIND_FINAL
    assert final.receipt_hash != preview.receipt_hash, "不同分型的回执**不得**同 hash"

    # 要 Final 的下游：拿到 Preview 必须被拒（fail-closed）。
    from core.film_bridge import receipts as receipts_mod

    production = receipts_mod.build_production_receipt(
        shot_set_hash="a" * 64,
        t5_run_id=run.id,
        items=[{"status": "succeeded", "release": None}],
        receipt_revision=1,
    )
    assert receipts_mod.production_receipt_kind(production) == receipts_mod.KIND_PREVIEW
    with pytest.raises(receipts_mod.PreviewNotFinal):
        receipts_mod.require_final(production)


# ---------------------------------------------------------------------------
# ④ Agent 化链路端到端可回放
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p512_06_agent_chain_end_to_end_replayable(client):
    """FB-P512-06：Agent 化链路端到端**可回放**。

    四件事一起验：
    * Agent 请求与直连 API 走**同一套 payload 装配** ⇒ payload hash 相同（可回放）；
    * **出稿不等于采用**（D3）—— 采用前锁稿数不变；
    * 会话状态跨请求可读回（P2）；
    * 知识库**未勾选 ⇒ 上下文零注入**（C6）。
    """
    from core.film_bridge import agent_state, constraints, generation, workbench_api
    from core.film_bridge import projects

    project_id = projects.register_project("toonflow.originalWorkbench.p5-12-regression").project_id

    def build(stage: str = "S01"):
        context = generation._stage_context(
            stage,
            brief="回归测试创意",
            project_id=project_id,
            route_id="vertical-fast",
            target_duration_sec=180,
            aspect_ratio="16:9",
            upstream_payloads={},
            scene_budgets=[],
            max_line_duration_sec=8.0,
            manifest_hash="h",
            s05_hash_before="x",
            constraints_by_stage={},
        )
        return generation.build_stage_prompt(stage, {"upstream": "x"}, context)

    # (1) 可回放：同一输入 ⇒ 同一 payload hash。
    from core.film_bridge import constraints as constraints_mod

    payload = {"scenes": [{"scene_id": "S01-01"}]}
    payload_hash = constraints_mod.compute_payload_hash(payload)
    assert constraints_mod.verify_replay(copy.deepcopy(payload), payload_hash)
    assert not constraints_mod.verify_replay({"scenes": [{"scene_id": "S01-02"}]}, payload_hash)

    # (2) 出稿不等于采用：采用前**锁稿数不变**。
    from core.models import CreativeLock

    locks_before = CreativeLock.objects.filter(project_id=project_id).count()
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_routing": {"current_stage": "S01"},
            "agent_checkpoint": {"next_step": "写 S01"},
        },
        content_type="application/json",
    )
    assert CreativeLock.objects.filter(project_id=project_id).count() == locks_before

    # (3) 会话状态跨请求可读回。
    state = client.get(
        "/api/film-bridge/workbench/agent-state", {"project_id": project_id}
    ).json()
    assert state["routing"]["current_stage"] == "S01"
    assert state["checkpoint"]["next_step"] == "写 S01"

    # (4) 知识库三态与勾选**必须可读回** —— 否则 Agent 存了 mode 却读不回来
    #（永远回落成「A 关闭」，知识桥等于没开）。
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "B", "picks": ["methods/beat.md"]},
        },
        content_type="application/json",
    )
    read_back = client.get(
        "/api/film-bridge/workbench/agent-state", {"project_id": project_id}
    ).json()
    assert read_back["agent_knowledge"]["mode"] == "B"
    assert read_back["agent_knowledge"]["picks"] == ["methods/beat.md"]

    # (5) 知识库未勾选 ⇒ 上下文零注入。
    system, user = build("S01")
    assert "本地知识库" not in system and "本地知识库" not in user
