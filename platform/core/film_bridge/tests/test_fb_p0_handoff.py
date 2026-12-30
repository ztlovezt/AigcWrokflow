"""Phase 0 · E3：`POST workbench/handoff-original` 的平台侧回归。

对应实现：
* `core/film_bridge/workbench_write_api.handoff_original` —— HTTP 出口；
* `core/film_bridge/generation.build_shot_package` / `validate_shot_package`
  —— ShotPackage 装配与校验（**不**另写一份装配逻辑）；
* `core/film_bridge/orchestration.start_original` —— O0–O3 编排（**不**另起一条链）。

背景（E2E 实测发现）：演示脚本第 12 步「切到镜头墙」在页面上**无入口** ——
镜头墙是 **O2 GenerationUnit** 的投影，要求 `pipeline_key` 以 `original.` 开头；
而九阶段链只产 S09 的镜头清单，ShotPackage 只由整链 `generate_chain` 装配，
单阶段工作台不产 ⇒ 必须由工作台补上这条前置。

验收口径：
**缺前置 fail-closed；出网许可必须由人声明（平台不代填）；成功时给出 run_id。**

用例编号：FB-P0-E3-01 ~ FB-P0-E3-07。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import revisions


PROJECT = "proj-p0-handoff"


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------
@pytest.fixture
def client():
    return Client()


def _locked_s09(project_id: str = PROJECT) -> int:
    """造一条**已采用锁稿**的 S09（镜头墙/交接的前置）。"""
    from core.models import Artifact, CreativeLock, Run
    from core.film_bridge.scope import scope_key

    run = Run.objects.create(
        stage="P3", status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": "S09"},
        pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
        definition_snapshot={},
    )
    art = Artifact.objects.create(
        run=run, type="film_stage",
        path="out/projects/%s/stages/S09.json" % project_id,
        schema_version="film.stage.v1", checksum="9" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={
            "stage": "S09", "project_id": project_id,
            "manifest_hash": "8" * 64,
            "payload": {"shots": [
                {
                    "shot_id": "S09-001", "ordinal": 1,
                    "shot_size": "中景", "camera_move": "固定机位",
                    "duration_sec": 4.0,
                    "video_prompt": "调度员站在调度台前，核对末班车编组信息。",
                },
                {
                    "shot_id": "S09-002", "ordinal": 2,
                    "shot_size": "特写", "camera_move": "缓慢推近",
                    "duration_sec": 3.0,
                    "video_prompt": "手指停在多出一节车厢的记录上。",
                },
            ]},
        },
    )
    CreativeLock.objects.create(
        scope=scope_key(project_id, "S09"), project_id=project_id, stage="S09",
        target_hash=art.checksum, target_revision=art.revision,
        dependency_manifest_hash="8" * 64,
        revision=1, is_current=True, operator="负责人", reason="采用", artifact=art,
    )
    return art.id


def _body(project_id: str = PROJECT, **overrides) -> dict:
    body = {
        "project_id": project_id,
        "source_ref": {"origin": "original"},
        "egress_policy": {
            "allowed": True,
            "license": "本地算力，无对外分发",
            "evidence": "docs/legal/ASSET-BOM.csv",
        },
        "approved_by": "负责人",
    }
    body.update(overrides)
    return body


def _post(client, body: dict):
    return client.post(
        "/api/film-bridge/workbench/handoff-original",
        data=body,
        content_type="application/json",
    )


# ---------------------------------------------------------------------------
# FB-P0-E3-01 ~ 06：fail-closed
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_handoff_requires_locked_s09(client):
    """E3-01：S09 **未采用锁稿** ⇒ 400 `s09_not_locked`（镜头清单必须是已采用的那一版）。"""
    resp = _post(client, _body())
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "s09_not_locked"


@pytest.mark.django_db
def test_handoff_requires_source_ref(client):
    """E3-02：缺 `source_ref` ⇒ 400（权利来源声明必须由人给出，平台不代填）。"""
    _locked_s09()
    body = _body()
    body.pop("source_ref")
    resp = _post(client, body)
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "source_ref_missing"


@pytest.mark.django_db
def test_handoff_rejects_non_original_origin(client):
    """E3-03：`source_ref.origin` 非 `original` ⇒ 400（原创链不接受参考片来源）。"""
    _locked_s09()
    resp = _post(client, _body(source_ref={"origin": "remake"}))
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "source_ref_origin_invalid"


@pytest.mark.django_db
def test_handoff_requires_full_egress_policy(client):
    """E3-04：出网许可三件套缺一 ⇒ 400（O0「只核对，不创造许可」）。"""
    _locked_s09()
    resp = _post(client, _body(egress_policy={"allowed": True}))
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "egress_policy_incomplete"

    resp = _post(client, _body(egress_policy=None))
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "egress_policy_missing"


@pytest.mark.django_db
def test_handoff_requires_approved_by(client):
    """E3-05：缺 `approved_by` ⇒ 400（交接是人工闸门，不代签）。"""
    _locked_s09()
    body = _body()
    body.pop("approved_by")
    resp = _post(client, body)
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "approved_by_required"


@pytest.mark.django_db
def test_handoff_requires_json_body(client):
    """E3-06：非 JSON 请求体 ⇒ 拒绝（嵌套字段不可用 multipart 表达）。"""
    _locked_s09()
    resp = client.post(
        "/api/film-bridge/workbench/handoff-original",
        data="not-json",
        content_type="text/plain",
    )
    assert resp.status_code in (400, 415)
    body = resp.json()
    # DRF 解析器先拒（415，detail 形态）⇒ 视图内的 json_body_required 走不到；
    # multipart 则由视图的 `_json_only` 拒（400，reason_code 形态）。
    if resp.status_code == 415:
        assert "detail" in body
    else:
        assert body["reason_code"] == "json_body_required"


# ---------------------------------------------------------------------------
# FB-P0-E3-07：正常路径
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_handoff_builds_shot_package_and_starts_original_chain(client):
    """E3-07：S09 已锁 + 三件套齐全 ⇒ 200，产出 original 链 run（可直接喂镜头墙）。"""
    _locked_s09()
    resp = _post(client, _body())
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["run_id"] > 0
    assert data["pipeline_key"].startswith("original.")
    assert data["shot_count"] == 2
    assert len(data["shot_set_hash"]) == 64
    assert data["approved_by"] == "负责人"
    # O0–O3 都跑完了（纯计算，不碰 GPU）
    assert set(data["nodes"]) == {"O0", "O1", "O2", "O3"}
    assert all(node["state"] == "DONE" for node in data["nodes"].values())

    # 产出的 Run 必须是 **original 链** —— 镜头墙据此接受
    from core.models import Run

    run = Run.objects.get(pk=data["run_id"])
    assert run.pipeline_key.startswith("original.")

    # 镜头墙能按镜序投影这份 Run
    # （平台侧 shotwall 直接返回顶层载荷；`success()` 包装是 fork 代理那一层）
    wall = client.get("/api/film-bridge/shotwall", {"run_id": data["run_id"]})
    assert wall.status_code == 200, wall.content
    wall_data = wall.json()
    assert wall_data["shot_count"] == 2
    assert [e["ordinal"] for e in wall_data["entries"]] == [1, 2]
