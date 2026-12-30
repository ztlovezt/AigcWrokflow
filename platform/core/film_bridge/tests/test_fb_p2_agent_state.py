"""P2-08：Agent **会话状态**（routing + checkpoint）。

对应实现：
* `core/film_bridge/agent_state.py` —— 状态读写与白名单；
* `core/film_bridge/agent_state_api.py` —— `GET/POST /api/film-bridge/workbench/agent-state`；
* `core/film_bridge/workbench_api.set_current_collab_mode` 等既有 meta 写法（**只增不改**）。

验收口径（方案 §5 C2）：
**状态可写可读；只写白名单内的两个 key；非法取值 fail-closed；
只增不改（既有 meta key 不丢）；不新增库表（`meta` 存法，零迁移）。**

用例编号：FB-P2-08-01 ~ FB-P2-08-08。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import agent_state as agent_state_mod


@pytest.fixture
def client():
    return Client()


def _register() -> str:
    """登记项目并返回**平台派生的** `project_id`（不能自己编）。"""
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.p2-agent-state").project_id


def _post(client, body: dict):
    return client.post(
        "/api/film-bridge/workbench/agent-state",
        data=body,
        content_type="application/json",
    )


def _get(client, project_id: str):
    return client.get("/api/film-bridge/workbench/agent-state", {"project_id": project_id})


# ---------------------------------------------------------------------------
# 读侧
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_read_missing_project_id_fails_closed(client):
    """FB-P2-08-01：缺 `project_id` ⇒ 400（不兜底返回全量）。"""
    response = client.get("/api/film-bridge/workbench/agent-state")
    assert response.status_code == 400
    assert response.json()["reason_code"] == "project_id_missing"


@pytest.mark.django_db
def test_read_unregistered_project_returns_empty_state(client):
    """FB-P2-08-02：项目没登记 ⇒ 返回**空结构**（不是 404 —— 「还没记过」是正常状态）。"""
    response = _get(client, "proj-not-registered")
    assert response.status_code == 200
    body = response.json()
    assert body["routing"] == {}
    assert body["checkpoint"] == {}


# ---------------------------------------------------------------------------
# 写侧：白名单与 fail-closed
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_write_rejects_key_outside_whitelist(client):
    """FB-P2-08-03：白名单外的 key ⇒ 400 `unknown_state_key`（不给 Agent 改别的项目设定的口子）。"""
    project_id = _register()
    response = _post(client, {"project_id": project_id, "cooperation_mode": "expert"})
    assert response.status_code == 400
    assert response.json()["reason_code"] == "unknown_state_key"


@pytest.mark.django_db
def test_write_rejects_invalid_values(client):
    """FB-P2-08-04：非法取值 ⇒ 400 `invalid_state_value`（不静默丢弃、不兜底）。"""
    project_id = _register()
    bad_stage = _post(client, {"project_id": project_id, "agent_routing": {"current_stage": "S99"}})
    assert bad_stage.status_code == 400
    assert bad_stage.json()["reason_code"] == "invalid_state_value"

    bad_type = _post(client, {"project_id": project_id, "agent_checkpoint": {"unconfirmed_ideas": "不是列表"}})
    assert bad_type.status_code == 400
    assert bad_type.json()["reason_code"] == "invalid_state_value"


# ---------------------------------------------------------------------------
# 只增不改
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_write_is_additive_and_keeps_existing_meta_keys(client):
    """FB-P2-08-05：写会话状态**不丢**既有 `meta` key（档位 / 工作模式 / 路线）。"""
    from core.film_bridge import workbench_api
    from core.models import ProjectRegistry

    project_id = _register()
    workbench_api.set_current_collab_mode(project_id, "expert")
    workbench_api.set_current_workflow(project_id, "free")
    workbench_api.set_current_route(project_id, "feature-film")

    response = _post(client, {
        "project_id": project_id,
        "agent_checkpoint": {"next_step": "先出 S02"},
    })
    assert response.status_code == 200

    meta = ProjectRegistry.objects.filter(project_id=project_id).first().meta
    assert meta["cooperation_mode"] == "expert"
    assert meta["workflow_mode"] == "free"
    assert meta["route_id"] == "feature-film"
    assert meta["agent_checkpoint"]["next_step"] == "先出 S02"


@pytest.mark.django_db
def test_second_write_keeps_previous_checkpoint_entries(client):
    """FB-P2-08-06：再次写 checkpoint ⇒ **只增不改**（未提到的条目仍在）。"""
    project_id = _register()
    _post(client, {
        "project_id": project_id,
        "agent_checkpoint": {
            "unconfirmed_ideas": ["主角是否留过洋子"],
            "pending_decisions": ["结局留在东京还是回村"],
            "next_step": "先出 S02 角色圣经首版",
        },
    })
    _post(client, {"project_id": project_id, "agent_checkpoint": {"next_step": "改到 S03"}})

    body = _get(client, project_id).json()
    checkpoint = body["checkpoint"]
    assert checkpoint["unconfirmed_ideas"] == ["主角是否留过洋子"]
    assert checkpoint["pending_decisions"] == ["结局留在东京还是回村"]
    assert checkpoint["next_step"] == "改到 S03"


@pytest.mark.django_db
def test_write_rejects_unregistered_project(client):
    """FB-P2-08-07：项目没登记 ⇒ 400 `project_not_registered`（不凭空建项目）。"""
    response = _post(client, {"project_id": "proj-not-registered", "agent_checkpoint": {"next_step": "x"}})
    assert response.status_code == 400
    assert response.json()["reason_code"] == "project_not_registered"


def test_agent_state_adds_no_model():
    """FB-P2-08-08：会话状态**只存 `ProjectRegistry.meta`** ⇒ 零新增库表、零迁移。"""
    import inspect

    source = inspect.getsource(agent_state_mod)
    assert "models." not in source.replace("core.models", "")
    assert "ProjectRegistry" in source
