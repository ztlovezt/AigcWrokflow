"""Phase 0 · 0.6：作品路线贯通 + **单一受控词表**。

对应实现：
* `config/film/routes.json` —— **唯一**词表来源（平台与前端共用）；
* `core/film_bridge/routes.py` —— 词表加载器（fail-closed）；
* `core/film_bridge/workbench_api.set_current_route` / `current_route`
  —— 路线落库与读取（`ProjectRegistry.meta`，与档位同一套存法）；
* `core/film_bridge/workbench_write_api.switch_route` —— 切路线 ⇒ 落库 + 词表校验；
* `core/film_bridge/generation_api.generate_stage` —— 显式传 > 项目已存 > 词表默认。

验收口径（Phase 0 方案 §3 步骤 0.6）：
**路线落库；出稿读项目已存路线；页面与后端同一份词表；旧项目兜底默认值；
未知路线 fail-closed；切路线仍只标脏不改稿。**

用例编号：FB-P0-06-01 ~ FB-P0-06-10。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import routes as routes_mod
from core.film_bridge import workbench_api


PROJECT = "proj-p0-route"


@pytest.fixture
def client():
    return Client()


def _register() -> str:
    """登记项目并返回**平台派生的** `project_id`。

    ⚠️ `project_id` 由 `workspace_key` **确定性派生**（sha256 前 12 位），
    不是调用方自己给的 —— 所以测试必须用派生值，不能自己编。
    """
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.p0-route").project_id


def _post_route(client, body: dict):
    return client.post(
        "/api/film-bridge/workbench/route",
        data=body,
        content_type="application/json",
    )


# ---------------------------------------------------------------------------
# 0.6-01 ~ 0.6-04：词表
# ---------------------------------------------------------------------------

def test_routes_file_is_single_source():
    """FB-P0-06-01：受控词表可读，且 id 唯一、字段齐全。"""
    routes = routes_mod.load_all()
    assert set(routes.keys()) == {"vertical-fast", "feature-film", "anime-drama"}
    for route in routes.values():
        assert route.label
        assert route.aspect_ratio
        assert route.target_duration_sec > 0


def test_default_route_matches_catalog():
    """FB-P0-06-02：默认项在词表内（`default_route_id` 与 `routes` 一致）。"""
    default = routes_mod.default_route_id()
    assert default in routes_mod.route_ids()
    catalog = routes_mod.route_catalog()
    assert catalog["default_route_id"] == default
    assert len(catalog["routes"]) == len(routes_mod.route_ids())


def test_unknown_route_fails_closed():
    """FB-P0-06-03：未知路线 ⇒ `RouteError`（**不兜底**返回默认项）。"""
    with pytest.raises(routes_mod.RouteError):
        routes_mod.load_route("short-drama")
    with pytest.raises(routes_mod.RouteError):
        routes_mod.load_route("")


@pytest.mark.django_db
def test_route_catalog_is_projected_to_overview():
    """FB-P0-06-04：overview 投影词表与当前路线（页面下拉只认这一份）。"""
    project_id = _register()
    resp = Client().get(
        "/api/film-bridge/workbench/overview",
        {"project_id": project_id},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["routes"]["default_route_id"] == routes_mod.default_route_id()
    assert len(data["routes"]["routes"]) == 3
    assert data["current_route_id"] == routes_mod.default_route_id()


# ---------------------------------------------------------------------------
# 0.6-05 ~ 0.6-08：落库与读取
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_switch_route_persists_to_registry_meta(client):
    """FB-P0-06-05：切路线 ⇒ `ProjectRegistry.meta["route_id"]` 更新（零迁移）。"""
    project_id = _register()
    resp = _post_route(client, {"project_id": project_id, "route_id": "feature-film"})
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["route_id"] == "feature-film"
    assert data["route_label"] == "长篇电影"
    assert data["aspect_ratio"] == "16:9"
    assert data["target_duration_sec"] == 5400

    from core.models import ProjectRegistry
    reg = ProjectRegistry.objects.get(project_id=project_id)
    assert reg.meta["route_id"] == "feature-film"


@pytest.mark.django_db
def test_current_route_reads_meta(client):
    """FB-P0-06-06：读侧读项目已存路线（与档位同一套存法）。"""
    project_id = _register()
    assert workbench_api.current_route(project_id) == routes_mod.default_route_id()
    workbench_api.set_current_route(project_id, "anime-drama")
    assert workbench_api.current_route(project_id) == "anime-drama"


@pytest.mark.django_db
def test_switch_route_rejects_unknown_route(client):
    """FB-P0-06-07：未知路线 ⇒ 400 `route_unknown`（fail-closed）。"""
    project_id = _register()
    resp = _post_route(client, {"project_id": project_id, "route_id": "short-drama"})
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "route_unknown"

    resp = _post_route(client, {"project_id": project_id, "route_id": ""})
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "route_id_missing"


@pytest.mark.django_db
def test_switch_route_still_only_marks_stale(client):
    """FB-P0-06-08：切路线**仍只标脏、不改写已采用稿**（U7 口径不变）。

    切路线登记在 `upstream_stage`（默认 S01）⇒ **S01 的下游**（S02…）标脏；
    S01 自己的正文**不被改写**。
    """
    from core.models import Artifact, CreativeLock, Run
    from core.film_bridge.scope import scope_key

    project_id = _register()
    run = Run.objects.create(stage="P3", status=Run.Status.RUNNING, params={},
                             pipeline_key="film.original.nine_stage.v1",
                             pipeline_version=1, definition_snapshot={})
    for stage, payload in (("S01", {"protagonist": "甲"}), ("S02", {"characters": []})):
        art = Artifact.objects.create(
            run=run, type="film_stage", path="stages/%s.json" % stage,
            schema_version="film.stage.v1",
            checksum=(("a" if stage == "S01" else "b") * 64),
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": stage, "project_id": project_id, "payload": payload},
        )
        CreativeLock.objects.create(
            scope=scope_key(project_id, stage), project_id=project_id, stage=stage,
            target_hash=art.checksum, target_revision=1,
            dependency_manifest_hash="m" * 64,
            revision=1, is_current=True, operator="负责人", reason="采用", artifact=art,
        )

    resp = _post_route(client, {"project_id": project_id, "route_id": "vertical-fast"})
    assert resp.status_code == 200
    marked = [m["stage"] for m in resp.json()["marked_stale"]]
    assert "S02" in marked          # 下游标脏
    assert "S01" not in marked      # 登记点自身不标脏

    s01 = Artifact.objects.get(type="film_stage", meta__project_id=project_id, meta__stage="S01")
    s02 = Artifact.objects.get(type="film_stage", meta__project_id=project_id, meta__stage="S02")
    assert s01.meta["payload"] == {"protagonist": "甲"}   # 正文**未改写**
    assert s02.meta.get("stage_state", {}).get("stale") is True  # 只标脏


# ---------------------------------------------------------------------------
# 2026-12-12 E2E 修 BUG-05：切路线**可逆**，且**不连带作废人工跳过**
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_switch_route_does_not_invalidate_skip_records(client):
    """BUG-05：切路线**不是改稿** ⇒ 下游的**跳过决定不失效**。

    跳过理由是**内容性的**（如「现实向题材，无需架空规则」）；
    切路线只改画幅 / 目标时长，用户**没有改内容** ⇒ 理由仍然成立。
    ⇒ 人工闸门的留痕（`film_stage_skip`）**必须保留**。
    """
    from core.film_bridge import revisions, stages

    project_id = _register()
    # S03 是可跳阶段（skippable）⇒ 先给它落一条跳过记录。
    record = stages.build_skip_record("S03", reason="现实向题材，无需架空规则", approved_by="本人")
    revisions.record_stage_skip(project_id, "S03", record)
    assert revisions.current_skipped_record(project_id, "S03") is not None

    resp = _post_route(client, {"project_id": project_id, "route_id": "feature-film"})
    assert resp.status_code == 200
    # 跳过决定**仍然有效**（未被作废）。
    assert revisions.current_skipped_record(project_id, "S03") is not None


@pytest.mark.django_db
def test_switch_route_back_to_origin_clears_route_stale(client):
    """BUG-05：切回原路线 ⇒ 清除 `route_changed` 造成的标脏（**可逆**）。

    一次误切路线原本要重跑 7 个阶段；切回原路线后，产物与路线**重新一致**
    ⇒ 标脏的理由不再成立 ⇒ 应当被清除。
    """
    from core.models import Artifact, CreativeLock, Run
    from core.film_bridge import revisions
    from core.film_bridge.scope import scope_key

    project_id = _register()
    run = Run.objects.create(stage="P3", status=Run.Status.RUNNING, params={},
                             pipeline_key="film.original.nine_stage.v1",
                             pipeline_version=1, definition_snapshot={})
    for stage, payload in (("S01", {"protagonist": "甲"}), ("S02", {"characters": []})):
        art = Artifact.objects.create(
            run=run, type="film_stage", path="stages/%s.json" % stage,
            schema_version="film.stage.v1",
            checksum=(("a" if stage == "S01" else "b") * 64),
            material_class="public", status="ok", scoring_path="A",
            meta={"stage": stage, "project_id": project_id, "payload": payload},
        )
        CreativeLock.objects.create(
            scope=scope_key(project_id, stage), project_id=project_id, stage=stage,
            target_hash=art.checksum, target_revision=1,
            dependency_manifest_hash="m" * 64,
            revision=1, is_current=True, operator="负责人", reason="采用", artifact=art,
        )

    # 第一次切：切到别的路线 ⇒ S02 标脏，并记下**原路线**。
    resp = _post_route(client, {"project_id": project_id, "route_id": "feature-film"})
    assert resp.status_code == 200
    assert "S02" in [m["stage"] for m in resp.json()["marked_stale"]]
    assert workbench_api.route_origin(project_id) == "vertical-fast"

    # 切回原路线 ⇒ 标脏被**清除**，且**不**重新标脏。
    resp2 = _post_route(client, {"project_id": project_id, "route_id": "vertical-fast"})
    assert resp2.status_code == 200
    body = resp2.json()
    assert body["reverted"] is True
    assert "S02" in body["cleared_stale"]
    assert body["marked_stale"] == []
    s02 = Artifact.objects.get(type="film_stage", meta__project_id=project_id, meta__stage="S02")
    assert s02.meta.get("stage_state", {}).get("stale") is False


@pytest.mark.django_db
def test_clear_route_stale_only_touches_route_reason(client):
    """BUG-05：`upstream_revised` 的标脏**不得**被「切回原路线」清掉。

    内容真的改过 ⇒ 产物确实过期 ⇒ 清掉标脏是不安全的。
    """
    from core.models import Artifact, CreativeLock, Run
    from core.film_bridge import revisions
    from core.film_bridge.scope import scope_key

    project_id = _register()
    run = Run.objects.create(stage="P3", status=Run.Status.RUNNING, params={},
                             pipeline_key="film.original.nine_stage.v1",
                             pipeline_version=1, definition_snapshot={})
    art = Artifact.objects.create(
        run=run, type="film_stage", path="stages/S02.json",
        schema_version="film.stage.v1", checksum="b" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": "S02", "project_id": project_id, "payload": {"characters": []}},
    )
    CreativeLock.objects.create(
        scope=scope_key(project_id, "S02"), project_id=project_id, stage="S02",
        target_hash=art.checksum, target_revision=1,
        dependency_manifest_hash="m" * 64,
        revision=1, is_current=True, operator="负责人", reason="采用", artifact=art,
    )
    revisions.mark_stale(art, reason="upstream_revised", from_revision=2)
    assert revisions.is_stale(art) is True

    # 先切一次路线（记下原路线），再切回 ⇒ 只清 route_changed，不动 upstream_revised。
    _post_route(client, {"project_id": project_id, "route_id": "feature-film"})
    resp = _post_route(client, {"project_id": project_id, "route_id": "vertical-fast"})
    assert resp.status_code == 200
    assert revisions.is_stale(art) is True   # **仍然**标脏（内容确实变了）


# ---------------------------------------------------------------------------
# 0.6-09 ~ 0.6-10：出稿侧的路线解析
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_generate_resolves_route_from_project():
    """FB-P0-06-09：出稿未显式传路线 ⇒ 读**项目已存**的路线（B3 闭合）。"""
    from core.film_bridge import generation_api

    project_id = _register()
    workbench_api.set_current_route(project_id, "feature-film")

    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        raise generation_api.generation.GenerationError("stop_after_resolve", "测试用")

    original = generation_api.generation.generate_stage_for_api
    generation_api.generation.generate_stage_for_api = fake_generate
    try:
        resp = Client().post(
            "/api/film-bridge/workbench/generate",
            data={"project_id": project_id, "stage": "S01", "brief": "测试"},
            content_type="application/json",
        )
    finally:
        generation_api.generation.generate_stage_for_api = original

    assert resp.status_code == 400
    assert captured["route_id"] == "feature-film"
    assert captured["aspect_ratio"] == "16:9"
    assert captured["target_duration_sec"] == 5400


@pytest.mark.django_db
def test_generate_explicit_route_overrides_project():
    """FB-P0-06-10：显式传路线 ⇒ **优先**于项目已存路线。"""
    from core.film_bridge import generation_api

    project_id = _register()
    workbench_api.set_current_route(project_id, "feature-film")

    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        raise generation_api.generation.GenerationError("stop_after_resolve", "测试用")

    original = generation_api.generation.generate_stage_for_api
    generation_api.generation.generate_stage_for_api = fake_generate
    try:
        resp = Client().post(
            "/api/film-bridge/workbench/generate",
            data={"project_id": project_id, "stage": "S01", "brief": "测试",
                  "route_id": "anime-drama"},
            content_type="application/json",
        )
    finally:
        generation_api.generation.generate_stage_for_api = original

    assert resp.status_code == 400
    assert captured["route_id"] == "anime-drama"
    assert captured["aspect_ratio"] == "9:16"
    assert captured["target_duration_sec"] == 600
