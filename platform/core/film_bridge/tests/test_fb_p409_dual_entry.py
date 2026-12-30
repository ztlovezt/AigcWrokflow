"""P4-09：T1/T5 **双入口**与证据接线的平台侧回归。

对应实现：
* `core/film_bridge/adapter.py` —— P2-05 约定的 seam 入口（别名导出，不写第二份逻辑）；
* `core/film_bridge/original_chain.py` —— O0–O3 执行体（**只编排**，语义层复用）；
* `core/film_bridge/orchestration.py` —— `start_original`（管线定义点名的编排入口）；
* `core/film_bridge/handoff_api.py` —— HTTP 出口；
* `core/remake_views.py` —— R4 的**受控替换前置语义** + provenance 守卫；
* `config/pipelines/original.h3.local_to_api.v1.json` —— 入口契约（冻结口径）。

用例编号：FB-P409-01 ~ FB-P409-14。
"""
from __future__ import annotations

import copy

import pytest
from django.test import Client

from _fixtures.contracts import load_sample


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------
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
def unbound_shot_package(shot_package) -> dict:
    """去掉 `asset_bindings` 的 ShotPackage 副本。

    fixture 的 `asset-char-001` **不在 [BOM] 台账里** ⇒ O3 会正确地拒绝
    （无记录即无授权）。测「O 链能跑通」时用这份副本：所有槽位都是
    prompt 派生的（`unbound_reason=no_reference_required`），不需绑定。
    """
    pkg = copy.deepcopy(shot_package)
    for shot in pkg.get("shots") or []:
        shot["asset_bindings"] = []
    return pkg


@pytest.fixture()
def original_payload(shot_package, unit_map) -> dict:
    """original 链起跑入参（O0–O3 的输入）。"""
    return {
        "shot_package": shot_package,
        "context_manifest": None,
        "reference_bindings": copy.deepcopy(unit_map["units"][0]["reference_bindings"]),
        "source_ref": {
            "origin": "original",
            "project_id": shot_package["source_project"]["toonflow_project_id"],
        },
        "egress_policy": {
            "allowed": True,
            "license": "本地算力，无对外分发",
            "evidence": "docs/legal/ASSET-BOM.csv",
        },
        "assets": [],
        "skills": [],
        "shot_map_revision": unit_map["shot_map_revision"],
        "approved": True,
    }


# ---------------------------------------------------------------------------
# FB-P409-01 ~ 03：入口契约（管线定义是唯一真相源）
# ---------------------------------------------------------------------------
def test_fb_p409_01_original_pipeline_forbids_remake_entry():
    """original 管线**禁止**调用 remake 建 Run 入口。"""
    import json
    import pathlib

    p = pathlib.Path(r"C:\AI\Ai_Agent\AI自媒体赛道\config\pipelines\original.h3.local_to_api.v1.json")
    defn = json.loads(p.read_text(encoding="utf-8"))
    entry = defn["no_remake_run_entry"]
    assert entry["forbidden_entrypoint"] == "core.remake_views.remake_create"
    assert entry["required_entrypoint"] == "core.film_bridge.adapter.create_original_run"
    assert entry["orchestration_entrypoint"] == "core.film_bridge.orchestration.start_original"


def test_fb_p409_02_adapter_exports_required_entrypoints():
    """`adapter` 必须导出管线点名的入口（别名导出，实现体不重复）。"""
    from core.film_bridge import adapter, handoff_t5

    assert adapter.create_original_run is handoff_t5.create_original_run
    assert adapter.handoff is handoff_t5.handoff
    assert callable(adapter.create_original_run)


def test_fb_p409_03_shared_tail_is_read_at_runtime_not_copied():
    """共享尾部**运行时**取自 remake 管线（不在编排层复制第二份）。"""
    from core.film_bridge import orchestration

    original_defn = {"nodes": [{"key": "O0"}, {"key": "O1"},
                                {"key": "O2"}, {"key": "O3"}], "gates": []}
    remake_defn = {"nodes": [{"key": "R0"}, {"key": "R3"},
                              {"key": "R4", "depends_on": ["R3"]},
                              {"key": "R5", "depends_on": ["R4"]},
                              {"key": "R6", "depends_on": ["R5"]}], "gates": []}
    combined = orchestration.combined_definition(original_defn, remake_defn)
    keys = [n["key"] for n in combined["nodes"]]
    assert keys == ["O0", "O1", "O2", "O3", "R4", "R5", "R6"]
    # R4 的前置由 R3 换成 O3（受控替换前置语义）
    r4 = [n for n in combined["nodes"] if n["key"] == "R4"][0]
    assert r4["depends_on"] == ["O3"]
    # R3 **不**被带进来（original 链没有拆解）
    assert "R3" not in keys


# ---------------------------------------------------------------------------
# FB-P409-04 ~ 07：O 链执行体
# ---------------------------------------------------------------------------
def test_fb_p409_04_o2_output_carries_provenance(shot_package):
    """O2 产出**自带** provenance（mode=original / origin 标记 / shot_set_hash）。"""
    from core.film_bridge import original_chain

    payload = {"node": "O2", "version": "original/o2/1", "shot_package": shot_package}
    result = original_chain.run_o2(payload)
    prov = result["progress"]["provenance"]
    assert prov["mode"] == "original"
    assert prov["origin"] == "generated-from-shotpackage"
    assert prov["shot_set_hash"] == shot_package["shot_set_hash"]


def test_fb_p409_05_o_chain_forwards_o2_units_into_o3(unbound_shot_package):
    """O2 的 units / content_map **自动转发**给 O3（不靠调用方记得传）。"""
    from core.film_bridge import original_chain

    inputs = {
        "O0": {"node": "O0", "version": "original/o0/1",
               "source_ref": {"origin": "original", "project_id": "p1"},
               "egress_policy": {"allowed": True, "license": "本地", "evidence": "BOM"}},
        "O1": {"node": "O1", "version": "original/o1/1",
               "shot_package": unbound_shot_package},
        "O2": {"node": "O2", "version": "original/o2/1",
               "shot_package": unbound_shot_package},
        "O3": {"node": "O3", "version": "original/o3/1",
               "shot_package": unbound_shot_package,
               "reference_bindings": []},
    }
    results = original_chain.run_o_chain(inputs)
    assert results["O2"]["progress"]["units"]
    assert results["O3"]["progress"]["units"] == results["O2"]["progress"]["units"]
    assert results["O3"]["progress"]["provenance"]["mode"] == "original"


def test_fb_p409_05b_o3_rejects_asset_absent_from_bom(shot_package, unit_map):
    """绑定的资产**不在 [BOM] 台账** ⇒ O3 拒绝（无记录即无授权）。"""
    from core.film_bridge import original_chain

    with pytest.raises(original_chain.OriginalChainError) as exc:
        original_chain.run_o3({
            "node": "O3", "version": "original/o3/1",
            "shot_package": shot_package,
            "units": [{"unit_id": "unit-1", "content_map": {},
                       "reference_bindings": []}],
            "content_map": {},
            "reference_bindings": copy.deepcopy(unit_map["units"][0]["reference_bindings"]),
        })
    assert exc.value.reason_code == "o3_binding_rejected"
    assert "BOM" in exc.value.reason_text or "台账" in exc.value.reason_text


def test_fb_p409_06_o_chain_stops_at_first_failure(shot_package):
    """逐节点 fail-closed：O2 失败 ⇒ **不**继续 O3。"""
    from core.film_bridge import original_chain

    broken = copy.deepcopy(shot_package)
    broken["shots"] = []            # 无镜头 ⇒ O2 拒绝
    inputs = {
        "O0": {"node": "O0", "version": "original/o0/1",
               "source_ref": {"origin": "original", "project_id": "p1"},
               "egress_policy": {"allowed": True, "license": "本地", "evidence": "BOM"}},
        "O1": {"node": "O1", "version": "original/o1/1", "shot_package": shot_package},
        "O2": {"node": "O2", "version": "original/o2/1", "shot_package": broken},
        "O3": {"node": "O3", "version": "original/o3/1", "shot_package": shot_package},
    }
    with pytest.raises(original_chain.OriginalChainError) as exc:
        original_chain.run_o_chain(inputs)
    assert exc.value.reason_code == "o2_mapping_rejected"


def test_fb_p409_07_o3_output_has_no_breakdown_fields(unbound_shot_package):
    """O 链产出**不得**出现 R1 专属字段（不伪造 breakdown）。"""
    from core.film_bridge import original_chain

    result = original_chain.run_o3({
        "node": "O3", "version": "original/o3/1",
        "shot_package": unbound_shot_package,
        "units": [{"unit_id": "unit-1", "content_map": {}, "reference_bindings": []}],
        "content_map": {},
        "reference_bindings": [],
    })
    for key in ("breakdown_path", "breakdown_sha256", "breakdown_review_packet"):
        assert key not in result["progress"]


# ---------------------------------------------------------------------------
# FB-P409-08 ~ 10：R4 入口的受控替换 + provenance 守卫
# ---------------------------------------------------------------------------
def test_fb_p409_08_r4_rejects_original_units_without_provenance(shot_package):
    """original 链的 R4 入口：O2 产出**缺 provenance** ⇒ 拒绝。"""
    from core import remake_views
    from core.film_bridge import provenance

    o2_progress = {
        "units": [{"unit_id": "unit-1", "duration": 2.0, "content_map": {}}],
        "content_map": {},
    }
    ctx = {
        "run": type("R", (), {"params": {"origin": "original"},
                              "pipeline_key": "original.h3.local_to_api.v1"})(),
        "progress": {"O2": o2_progress, "O3": {}},
        "defn": {}, "params": {},
    }
    with pytest.raises(remake_views.NodeBlocked) as exc:
        remake_views._r4_prereq(ctx)
    assert exc.value.args[0].startswith("provenance_rejected")


def test_fb_p409_09_r4_reads_original_units_from_o2_o3(shot_package):
    """original 链的 R4：units 取自 **O2**、bindings 取自 **O3**。"""
    from core import remake_views
    from core.film_bridge import provenance

    prov = provenance.build_provenance(
        shot_set_hash=shot_package["shot_set_hash"], node="O2", version="original/o2/1")
    o2_progress = {
        "units": [{"unit_id": "unit-1", "duration": 2.0, "content_map": {}}],
        "content_map": {"slots": {}},
        "provenance": prov,
    }
    o3_progress = {
        "reference_bindings": [{"slot": "subject", "asset_id": "a1"}],
        "provenance": prov,
    }
    ctx = {
        "run": type("R", (), {"params": {"origin": "original"},
                              "pipeline_key": "original.h3.local_to_api.v1"})(),
        "progress": {"O2": o2_progress, "O3": o3_progress},
        "defn": {}, "params": {},
    }
    units, cm, bindings, unit_bindings, src = remake_views._r4_prereq(ctx)
    assert src == "O2/O3"
    assert units and units[0]["unit_id"] == "unit-1"
    assert bindings == [{"slot": "subject", "asset_id": "a1"}]


def test_fb_p409_10_r4_remake_chain_still_reads_r2_r3(shot_package):
    """remake 链不受影响：仍从 R2/R3 取（两条路径不混写）。"""
    from core import remake_views

    ctx = {
        "run": type("R", (), {"params": {}, "pipeline_key": "remake.h3.local_to_api.v1"})(),
        "progress": {
            "R2": {"units": [{"id": "G1"}], "content_map": {"slots": {}}},
            "R3": {"reference_bindings": [{"slot": "subject", "asset_id": "a1"}]},
        },
        "defn": {}, "params": {},
    }
    units, cm, bindings, unit_bindings, src = remake_views._r4_prereq(ctx)
    assert src == "R2/R3"
    assert units[0]["id"] == "G1"


# ---------------------------------------------------------------------------
# FB-P409-11 ~ 14：HTTP 出口
# ---------------------------------------------------------------------------
def test_fb_p409_11_entries_endpoint_lists_both_paths(client):
    """入口映射表列出两条路径及其 source_mode。"""
    resp = client.get("/api/film-bridge/handoff/entries")
    assert resp.status_code == 200
    data = resp.json()
    modes = {e["source_mode"] for e in data["entries"]}
    assert modes == {"original", "remake"}
    original = [e for e in data["entries"] if e["source_mode"] == "original"][0]
    assert "core.remake_views.remake_create" in original["forbidden"]
    assert original["breaks_down_reference"] is False


def test_fb_p409_12_original_endpoint_rejects_remake_source_mode(client, shot_package):
    """source_mode=remake 走 original 入口 ⇒ 400（不得混写）。"""
    shot_package["source_mode"] = "remake"
    resp = client.post(
        "/api/film-bridge/handoff/original",
        data=__import__("json").dumps({"shot_package": shot_package}),
        content_type="application/json")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "source_mode_invalid"


def test_fb_p409_13_original_endpoint_requires_shot_package(client):
    """缺 shot_package ⇒ 400。"""
    resp = client.post(
        "/api/film-bridge/handoff/original",
        data=__import__("json").dumps({}),
        content_type="application/json")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "shot_package_missing"


def test_fb_p409_14_start_original_is_fail_closed_on_missing_approval(
        unbound_shot_package):
    """缺 N3 批准 ⇒ 拒绝建 Run（交接前置）。

    用 `unbound_shot_package`（去掉 asset_bindings），让 O 链本身能过 ——
    这样被拒的**只可能是批准缺失**，不会被更前面的节点挡住。
    """
    from core.film_bridge import orchestration

    payload = {
        "shot_package": unbound_shot_package,
        "reference_bindings": [],
        "source_ref": {"origin": "original", "project_id": "p1"},
        "egress_policy": {"allowed": True, "license": "本地", "evidence": "BOM"},
        "approved": False,
    }
    with pytest.raises(orchestration.OriginalOrchestrationError) as exc:
        orchestration.start_original(payload)
    assert exc.value.reason_code == "handoff_approval_missing"


@pytest.mark.django_db
def test_fb_p409_15_start_original_builds_run_with_shared_tail(unbound_shot_package):
    """起跑成功 ⇒ Run 建好、O 链 DONE、共享尾部（R4/R5/R6）已挂、R4 前置是 O3。"""
    from core.film_bridge import orchestration

    payload = {
        "shot_package": unbound_shot_package,
        "reference_bindings": [],
        "source_ref": {"origin": "original", "project_id": "p1"},
        "egress_policy": {"allowed": True, "license": "本地", "evidence": "BOM"},
        "approved": True,
    }
    result = orchestration.start_original(payload)
    assert result["source_mode"] == "original"
    assert result["next_node"] == "R4"
    assert result["handoff_key"]

    from core.models import NodeTask, Run

    run = Run.objects.get(pk=result["run_id"])
    keys = set(run.nodes.values_list("node_key", flat=True))
    assert {"O0", "O1", "O2", "O3", "R4", "R5", "R6"} <= keys
    # R3 **不在** original 链里（没有参考片拆解）
    assert "R3" not in keys
    for key in ("O0", "O1", "O2", "O3"):
        assert run.nodes.get(node_key=key).status == NodeTask.Status.DONE
    defn = run.definition_snapshot
    r4 = [n for n in defn["nodes"] if n["key"] == "R4"][0]
    assert r4["depends_on"] == ["O3"]
    # 幂等：同 shot_set_hash 再起跑 ⇒ 同一条 Run
    again = orchestration.start_original(payload)
    assert again["run_id"] == result["run_id"]
    assert again["created"] is False
