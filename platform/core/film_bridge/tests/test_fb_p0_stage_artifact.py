"""Phase 0 · 0.3：`GET workbench/stage-artifact` 的平台侧回归。

对应实现：
* `core/film_bridge/workbench_api.stage_artifact` —— 只读出口；
* `core/film_bridge/workbench_api._artifact_projection` —— 元信息 + 正文投影。

验收口径（Phase 0 方案 §3 步骤 0.3）：
**返回当前采用稿与最新草稿的正文/hash/时间；正文非空；跨项目读取失败；
缺参数 fail-closed；本端点只读不写。**

用例编号：FB-P0-03-01 ~ FB-P0-03-08。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import revisions


PROJECT = "proj-p0-artifact"


# ---------------------------------------------------------------------------
# 夹具：造一条「已采用」阶段 + 一条「已出稿未采用」草稿
# ---------------------------------------------------------------------------
@pytest.fixture
def client():
    return Client()


def _make_run(project_id: str, stage: str):
    """Artifact.run 是必填 FK ⇒ 造一条 Run 挂着。"""
    from core.models import Run

    return Run.objects.create(
        stage="P3",
        status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage},
        pipeline_key="film.original.nine_stage.v1",
        pipeline_version=1,
        definition_snapshot={},
    )


def _make_artifact(project_id: str, stage: str, payload: dict, *, checksum: str) -> int:
    from core.models import Artifact

    art = Artifact.objects.create(
        run=_make_run(project_id, stage),
        type="film_stage",
        path="out/projects/%s/stages/%s.json" % (project_id, stage),
        schema_version="film.stage.v1",
        checksum=checksum,
        material_class="public",
        status="ok",
        scoring_path="A",
        meta={"stage": stage, "project_id": project_id, "payload": payload},
    )
    return art.id


def _lock(project_id: str, stage: str, artifact_id: int, checksum: str) -> int:
    """走 P2-06 的唯一当前锁（同 `lock_service.lock_draft` 的口径）。"""
    from core.models import Artifact, CreativeLock
    from core.film_bridge.scope import scope_key

    art = Artifact.objects.get(pk=artifact_id)
    return CreativeLock.objects.create(
        scope=scope_key(project_id, stage),
        project_id=project_id,
        stage=stage,
        target_hash=checksum,
        target_revision=art.revision,
        dependency_manifest_hash="m" * 64,
        revision=1,
        is_current=True,
        operator="负责人",
        reason="采用",
        artifact=art,
    )


def _get(client, project_id: str, stage: str):
    return client.get(
        "/api/film-bridge/workbench/stage-artifact",
        {"project_id": project_id, "stage": stage},
    )


# ---------------------------------------------------------------------------
# 0.3-01 ~ 0.3-04：正文与元信息
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_returns_current_artifact_with_content(client):
    """FB-P0-03-01：返回当前采用稿的**正文 + hash + 时间**。"""
    payload = {"protagonist": "姜泰锡", "core_conflict": "守住汉江大桥"}
    art_id = _make_artifact(PROJECT, "S01", payload, checksum="c" * 64)
    _lock(PROJECT, "S01", art_id, "c" * 64)

    resp = _get(client, PROJECT, "S01")
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["project_id"] == PROJECT
    assert data["stage"] == "S01"
    assert data["readonly"] is True
    current = data["current"]
    assert current["artifact_id"] == art_id
    assert current["checksum"] == "c" * 64
    assert current["content"] == payload
    assert current["created_at"]


@pytest.mark.django_db
def test_returns_latest_draft_with_content(client):
    """FB-P0-03-02：返回**最新草稿**的正文（已出稿但未被当前锁指向）。"""
    _make_artifact(PROJECT, "S02", {"characters": []}, checksum="d" * 64)
    resp = _get(client, PROJECT, "S02")
    assert resp.status_code == 200
    data = resp.json()
    assert data["current"] == {}
    assert data["latest_draft"]["content"] == {"characters": []}
    assert data["latest_draft"]["checksum"] == "d" * 64


@pytest.mark.django_db
def test_current_and_draft_are_separate(client):
    """FB-P0-03-03：当前采用稿与最新草稿**分别投影**，不互相覆盖。"""
    locked_id = _make_artifact(PROJECT, "S01", {"v": "locked"}, checksum="c" * 64)
    _lock(PROJECT, "S01", locked_id, "c" * 64)
    _make_artifact(PROJECT, "S01", {"v": "draft"}, checksum="e" * 64)

    data = _get(client, PROJECT, "S01").json()
    assert data["current"]["content"] == {"v": "locked"}
    assert data["latest_draft"]["content"] == {"v": "draft"}
    assert data["current"]["artifact_id"] != data["latest_draft"]["artifact_id"]


@pytest.mark.django_db
def test_empty_stage_returns_empty_shapes(client):
    """FB-P0-03-04：没有任何产物的阶段 ⇒ 两个空对象，**不是 None、不报错**。"""
    resp = _get(client, PROJECT, "S05")
    assert resp.status_code == 200
    data = resp.json()
    assert data["current"] == {}
    assert data["latest_draft"] == {}


# ---------------------------------------------------------------------------
# 0.3-05 ~ 0.3-08：fail-closed 与只读
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_cross_project_read_returns_empty(client):
    """FB-P0-03-05：跨项目读取**拿不到内容**（行为契约：跨项目读取失败）。"""
    _make_artifact(PROJECT, "S01", {"secret": True}, checksum="c" * 64)
    resp = _get(client, "proj-other", "S01")
    assert resp.status_code == 200
    data = resp.json()
    assert data["current"] == {}
    assert data["latest_draft"] == {}
    assert "secret" not in resp.content.decode("utf-8")


@pytest.mark.django_db
def test_missing_params_fail_closed(client):
    """FB-P0-03-06：缺 project_id / stage ⇒ 400 + reason_code（不兜底）。"""
    resp = client.get("/api/film-bridge/workbench/stage-artifact", {"stage": "S01"})
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "project_id_missing"

    resp = client.get("/api/film-bridge/workbench/stage-artifact", {"project_id": PROJECT})
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "stage_missing"


@pytest.mark.django_db
def test_unknown_stage_fail_closed(client):
    """FB-P0-03-07：未知阶段 ⇒ 400 `unknown_stage`（不返回空壳）。"""
    resp = _get(client, PROJECT, "S99")
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "unknown_stage"


@pytest.mark.django_db
def test_endpoint_is_read_only(client):
    """FB-P0-03-08：本端点**只读** —— 调用前后锁与产物行数不变。

    只读纪律：不给页面顺手改锁的机会（否则会绕过 P2-06 证据链）。
    """
    from core.models import Artifact, CreativeLock

    art_id = _make_artifact(PROJECT, "S01", {"x": 1}, checksum="c" * 64)
    _lock(PROJECT, "S01", art_id, "c" * 64)
    artifacts_before = Artifact.objects.count()
    locks_before = CreativeLock.objects.count()

    assert _get(client, PROJECT, "S01").status_code == 200

    assert Artifact.objects.count() == artifacts_before
    assert CreativeLock.objects.count() == locks_before


@pytest.mark.django_db
def test_content_matches_stage_versions_source(client):
    """FB-P0-03-09：正文与 `workbench/versions` 的 `content` **同源**。

    两处都取 `Artifact.meta["payload"]` —— 用例把「同一口径」钉死，
    防止将来某一处改了取法而两处正文不一致。
    """
    payload = {"scenes": [{"scene_id": "S1"}]}
    art_id = _make_artifact(PROJECT, "S05", payload, checksum="f" * 64)
    _lock(PROJECT, "S05", art_id, "f" * 64)

    artifact_resp = _get(client, PROJECT, "S05").json()
    versions_resp = client.get(
        "/api/film-bridge/workbench/versions",
        {"project_id": PROJECT, "stage": "S05"},
    ).json()
    current_version = next(v for v in versions_resp["versions"] if v["is_current"])
    assert artifact_resp["current"]["content"] == current_version["content"]
