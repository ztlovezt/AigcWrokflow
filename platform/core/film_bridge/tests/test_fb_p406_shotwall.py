"""P4-06：镜头墙与重拍的平台侧回归。

对应实现：
* `core/film_bridge/shotwall.py` —— 镜头墙投影 / 单镜重拍 / 缺镜跳过；
* `core/film_bridge/shotwall_api.py` —— HTTP 出口。

验收口径（主计划 §4.5 P4-06）：
**单镜重拍只新增版本；镜头数与顺序与 ShotPackage 一致；缺镜跳过需人工确认。**

用例编号：FB-P406-01 ~ FB-P406-10。
"""
from __future__ import annotations

import copy
import json

import pytest
from django.test import Client

from _fixtures.contracts import load_sample


# ---------------------------------------------------------------------------
# 夹具：一条 original Run（O0–O3 已跑完，R4 已冻结，R5 有一个单元的样片）
# ---------------------------------------------------------------------------
def _make_run_with_wall():
    """建一条带镜头墙的 original Run（两镜；一镜有样片、一镜缺）。"""
    from core.film_bridge import orchestration

    pkg = copy.deepcopy(load_sample("shot-package"))
    for shot in pkg.get("shots") or []:
        shot["asset_bindings"] = []
    pkg["shots"] = (pkg.get("shots") or [])[:2]
    # 时长改到训练区间内（≥5.17s）
    for shot in pkg["shots"]:
        shot["duration"] = 6.0
    import hashlib
    pkg["shot_set_hash"] = hashlib.sha256(
        json.dumps(pkg["shots"], ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()

    payload = {
        "shot_package": pkg,
        "reference_bindings": [],
        "source_ref": {"origin": "original", "project_id": "p4-06"},
        "egress_policy": {"allowed": True, "license": "本地",
                          "evidence": "docs/legal/ASSET-BOM.csv"},
        "approved": True,
    }
    started = orchestration.start_original(payload)
    from core.models import Run
    run = Run.objects.get(pk=started["run_id"])

    # 伪造 R4 冻结 plan（含两个单元）+ R5 单单元样片
    from core.models import Artifact, NodeTask
    units = (run.nodes.get(node_key="O2").progress or {}).get("units") or []
    plan = {"plan_sha256": "p" * 64, "units": [
        {"id": str(u.get("unit_id")), "shots": u.get("shot_ordinals"),
         "frames": u.get("frames")} for u in units]}
    plan_art = Artifact.objects.create(
        run=run, type="plan", path="out/test/plan.json", checksum="p" * 64,
        status=Artifact.Status.OK, meta={"plan": plan})
    r5 = run.nodes.get(node_key="R5")
    first_uid = str(units[0].get("unit_id"))
    # 首个单元的「首次出片」Attempt（重拍的 attempt_no 在此基础上 +1）
    from core.models import ExecutionAttempt
    first_attempt = ExecutionAttempt.objects.create(
        run=run, node=r5, node_key="R5", plan_hash="p" * 64,
        attempt_no=1, state=ExecutionAttempt.State.SUCCEEDED,
        job_key="test-first-%s" % run.id, request_key="test-%s" % run.id,
        payload_hash="p" * 64)
    r5.progress = {"sample_units": [{
        "unit": first_uid, "attempt_id": first_attempt.id,
        "video_path": "out/test/a.mp4", "video_sha256": "a" * 64,
        "bytes": 100, "qa_verdict": "PASS"}]}
    r5.status = NodeTask.Status.DONE
    r5.save(update_fields=["progress", "status"])
    return run, pkg, first_uid, str(units[1].get("unit_id"))


@pytest.fixture()
def client():
    return Client()


# ---------------------------------------------------------------------------
# FB-P406-01 ~ 03：镜头墙（顺序与 ShotPackage 一致）
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p406_01_wall_matches_shotpackage_order():
    """镜头数与顺序与 ShotPackage 一致（镜序严格递增、一镜一单元）。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    wall = shotwall.shot_wall(run.id)
    assert wall["shot_count"] == 2
    ordinals = [e["ordinal"] for e in wall["entries"]]
    assert ordinals == sorted(ordinals)
    assert [e["shot_id"] for e in wall["entries"]] == [
        s["shot_id"] for s in pkg["shots"]]
    assert wall["summary"] == {"generated": 1, "missing": 1, "skipped": 0}


@pytest.mark.django_db
def test_fb_p406_02_wall_rejects_remake_run():
    """非 original 链 ⇒ 拒绝（镜头墙按 ShotPackage 投影）。"""
    from core.film_bridge import shotwall
    from core.models import Run

    run = Run.objects.create(stage="P1", pipeline_key="remake.h3.local_to_api.v1",
                             params={})
    with pytest.raises(shotwall.ShotWallError) as exc:
        shotwall.shot_wall(run.id)
    assert exc.value.reason_code == "not_an_original_run"


@pytest.mark.django_db
def test_fb_p406_03_wall_fail_closed_on_inconsistent_order():
    """镜序不一致 ⇒ fail-closed（**不**静默重排）。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    o2 = run.nodes.get(node_key="O2")
    units = (o2.progress or {}).get("units") or []
    # 篡改：把两个单元的镜序改成相同（顺序证据被破坏）
    units[1]["shot_ordinals"] = list(units[0]["shot_ordinals"])
    o2.progress = {"units": units}
    o2.save(update_fields=["progress"])
    with pytest.raises(shotwall.ShotWallError) as exc:
        shotwall.shot_wall(run.id)
    assert exc.value.reason_code == "wall_order_inconsistent"


# ---------------------------------------------------------------------------
# FB-P406-04 ~ 07：单镜重拍（只新增版本）
# ---------------------------------------------------------------------------
def _fake_executor(run, attempt):
    """假执行器：不跑 GPU，直接登记一条「新样片」。"""
    from core.models import NodeTask
    node = run.nodes.get(node_key="R5")
    plan = __import__("core.remake_views", fromlist=["_current_plan"])._current_plan(run)
    units = plan.get("units") or []
    uid = str(units[0].get("id"))
    return {"state": "DONE", "progress": {"sample_units": [{
        "unit": uid, "attempt_id": attempt.id,
        "video_path": "out/test/b.mp4", "video_sha256": "b" * 64,
        "bytes": 200, "qa_verdict": "PASS"}]}}


@pytest.mark.django_db
def test_fb_p406_04_retake_creates_new_version_only():
    """重拍 ⇒ 同单元**新版本**（attempt_no+1）；旧版本保留。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    before = shotwall.shot_wall(run.id)
    v_before = len([e for e in before["entries"] if e["unit_id"] == uid1][0]["versions"])

    result = shotwall.retake_unit(run.id, uid1, operator="负责人",
                                  executor=_fake_executor)
    assert result["attempt_no"] >= 2
    assert result["versions_total"] == v_before + 1

    after = shotwall.shot_wall(run.id)
    entry = [e for e in after["entries"] if e["unit_id"] == uid1][0]
    hashes = {v["video_sha256"] for v in entry["versions"]}
    assert "a" * 64 in hashes, "旧版本必须保留"
    assert "b" * 64 in hashes, "新版本必须出现"
    # 其它单元不受影响
    other = [e for e in after["entries"] if e["unit_id"] != uid1][0]
    assert other["status"] == "missing"


@pytest.mark.django_db
def test_fb_p406_05_retake_requires_operator():
    """缺 operator ⇒ 拒绝（重拍必须可追责）。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    with pytest.raises(shotwall.ShotWallError) as exc:
        shotwall.retake_unit(run.id, uid1, operator="", executor=_fake_executor)
    assert exc.value.reason_code == "operator_missing"


@pytest.mark.django_db
def test_fb_p406_06_retake_rejects_unit_not_in_plan():
    """单元不在冻结方案里 ⇒ 拒绝。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    with pytest.raises(shotwall.ShotWallError) as exc:
        shotwall.retake_unit(run.id, "unit-ghost", operator="负责人",
                             executor=_fake_executor)
    assert exc.value.reason_code == "unit_not_in_plan"


@pytest.mark.django_db
def test_fb_p406_07_retake_records_audit_trail():
    """重拍留痕：节点 progress 里能追到谁、什么时候、哪个 Attempt。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    result = shotwall.retake_unit(run.id, uid1, operator="负责人",
                                  executor=_fake_executor)
    r5 = run.nodes.get(node_key="R5")
    retakes = (r5.progress or {}).get("retakes") or []
    assert retakes and retakes[-1]["operator"] == "负责人"
    assert retakes[-1]["attempt_id"] == result["attempt_id"]


# ---------------------------------------------------------------------------
# FB-P406-08 ~ 10：缺镜跳过（需人工确认）
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p406_08_skip_requires_approved_by():
    """缺 approved_by ⇒ 拒绝（**缺镜跳过需人工确认**）。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    missing_shot = pkg["shots"][1]["shot_id"]
    with pytest.raises(shotwall.ShotWallError) as exc:
        shotwall.skip_shot(run.id, missing_shot, approved_by="")
    assert exc.value.reason_code == "approved_by_missing"


@pytest.mark.django_db
def test_fb_p406_09_skip_records_decision_and_wall_shows_skipped():
    """跳过落 Decision（可追责）；墙显示 skipped 而非 missing。"""
    from core.film_bridge import shotwall
    from core.models import Decision

    run, pkg, uid1, uid2 = _make_run_with_wall()
    missing_shot = pkg["shots"][1]["shot_id"]
    result = shotwall.skip_shot(run.id, missing_shot,
                                approved_by="负责人", reason="本批不出这一镜")
    decision = Decision.objects.get(pk=result["decision_id"])
    assert decision.operator == "负责人"
    assert decision.verdict == Decision.Verdict.PARTIAL

    wall = shotwall.shot_wall(run.id)
    entry = [e for e in wall["entries"] if e["shot_id"] == missing_shot][0]
    assert entry["status"] == "skipped"
    assert entry["skip"]["approved_by"] == "负责人"
    assert wall["summary"]["skipped"] == 1


@pytest.mark.django_db
def test_fb_p406_10_skip_rejects_generated_shot():
    """已有成功样片的镜头 ⇒ 拒绝跳过（有片还跳 = 丢弃证据）。"""
    from core.film_bridge import shotwall

    run, pkg, uid1, uid2 = _make_run_with_wall()
    generated_shot = pkg["shots"][0]["shot_id"]
    with pytest.raises(shotwall.ShotWallError) as exc:
        shotwall.skip_shot(run.id, generated_shot, approved_by="负责人")
    assert exc.value.reason_code == "shot_already_generated"


# ---------------------------------------------------------------------------
# HTTP 出口
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_fb_p406_11_http_wall_and_fail_closed(client):
    """HTTP：墙可读；缺 run_id ⇒ 400；跳过缺 approved_by ⇒ 400。"""
    run, pkg, uid1, uid2 = _make_run_with_wall()
    resp = client.get("/api/film-bridge/shotwall", {"run_id": run.id})
    assert resp.status_code == 200
    assert resp.json()["shot_count"] == 2

    assert client.get("/api/film-bridge/shotwall").status_code == 400

    resp = client.post("/api/film-bridge/shotwall/skip",
                       data=json.dumps({"run_id": run.id,
                                        "shot_id": pkg["shots"][1]["shot_id"]}),
                       content_type="application/json")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "approved_by_missing"
