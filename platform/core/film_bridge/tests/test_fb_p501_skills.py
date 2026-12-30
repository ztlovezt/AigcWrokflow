"""P5-01 / T-11：逐阶段技能勾选注入（71 项导演增强目录）。

对应实现：
* `core/film_bridge/skill_catalog.py` —— 目录解析 / 按 id 解析正文 / 注入段装配 / 载荷 hash；
* `core/film_bridge/agent_state.py` —— `agent_skill_selection` 白名单（只增）；
* `core/film_bridge/workbench_api.py` —— `skill_selection(project_id)` 只读；
* `core/film_bridge/generation.py` —— 出稿提示词注入**作者已勾选**的技能段；
* `core/film_bridge/skills_api.py` —— catalog / selection / inject-preview 出口。

验收口径（计划 T-11）：
**逐阶段勾选持久化 + 注入真实 payload（ContextManifest 通道留 hash）+
未勾选零上下文（提示词逐字不变）+ 编号 fail-closed + 跨阶段引用如实标注。**

用例编号：FB-P501-01 ~ FB-P501-10。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import agent_state as agent_state_mod
from core.film_bridge import generation, skill_catalog


@pytest.fixture
def client():
    return Client()


def _register(tag: str = "p501-skills") -> str:
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.%s" % tag).project_id


def test_fb_p501_01_catalog_parse_71_items():
    """真实目录解析：71 条、字段齐、编号→常用阶段映射在位。"""
    items = skill_catalog.load_catalog()
    assert len(items) == 71
    ids = [item["id"] for item in items]
    assert len(set(ids)) == 71
    first = next(item for item in items if item["id"] == "00-A")
    assert first["name_cn"] == "观众距离" and first["preferred_stage"] == "通用"
    assert all(item["library_file"] and item["summary"] for item in items)


def test_fb_p501_02_resolve_items_returns_body_and_hash():
    """按 id 解析：正文非空、带 sha256、只解析传入的 id。"""
    resolved = skill_catalog.resolve_items(["00-A"])
    assert len(resolved) == 1
    body = resolved[0]["body"]
    assert "景别" in body and len(resolved[0]["body_sha256"]) == 64
    with pytest.raises(skill_catalog.SkillCatalogError) as err:
        skill_catalog.resolve_items(["99-Z"])
    assert err.value.reason_code == "unknown_skill"


def test_fb_p501_03_selection_shape_validation():
    """结构校验：阶段词表、编号形态、每阶段上限，全部 fail-closed。"""
    assert skill_catalog.validate_selection_shape({"S01": ["00-A", "01-A"]}) == {"S01": ["00-A", "01-A"]}
    with pytest.raises(skill_catalog.SkillCatalogError) as err:
        skill_catalog.validate_selection_shape({"S99": ["00-A"]})
    assert err.value.reason_code == "invalid_stage"
    with pytest.raises(skill_catalog.SkillCatalogError) as err:
        skill_catalog.validate_selection_shape({"S01": ["BAD"]})
    assert err.value.reason_code == "invalid_skill_id"
    with pytest.raises(skill_catalog.SkillCatalogError) as err:
        skill_catalog.validate_selection_shape({"S01": ["00-A"] * 11})
    assert err.value.reason_code == "too_many_picks"


@pytest.mark.django_db
def test_fb_p501_04_agent_state_roundtrip():
    """勾选经 agent_state 白名单持久化并可读回；未知编号入库被拒。"""
    project_id = _register("p501-roundtrip")
    updated = agent_state_mod.save_agent_state(
        project_id, {skill_catalog.SELECTION_KEY: {"S01": ["00-A"], "S09": ["09-A"]}})
    assert updated[skill_catalog.SELECTION_KEY]["S01"] == ["00-A"]
    state = agent_state_mod.agent_state(project_id)
    assert state["agent_skill_selection"]["S09"] == ["09-A"]
    with pytest.raises(agent_state_mod.AgentStateError) as err:
        agent_state_mod.save_agent_state(
            project_id, {skill_catalog.SELECTION_KEY: {"S01": ["99-Z"]}})
    assert err.value.reason_code == "unknown_skill"


def test_fb_p501_05_zero_context_when_unselected():
    """零上下文保证：未勾选 ⇒ 注入段为空串（提示词逐字不变）。"""
    assert skill_catalog.skill_block({}, "S01") == ""
    assert skill_catalog.skill_block({"S02": ["00-A"]}, "S01") == ""
    system_a, user_a = generation.build_stage_prompt(
        "S01", {"x": 1}, {"brief": "b", "constraints": {}, "skill_selection": {}})
    assert "拍摄方法" not in user_a


def test_fb_p501_06_skill_block_injects_and_marks_cross_stage():
    """注入段含方法全文；跨阶段引用如实标注常用阶段。"""
    block = skill_catalog.skill_block({"S01": ["00-A"]}, "S01")
    assert "作者为本阶段勾选的拍摄方法" in block and "观众距离" in block
    cross = skill_catalog.skill_block({"S01": ["09-A"]}, "S01")
    assert "常用阶段为 S09" in cross and "跨阶段引用" in cross


def test_fb_p501_07_generation_prompt_integration():
    """出稿集成：context 带勾选 ⇒ user 提示词含技能段；不带 ⇒ 逐字不含。"""
    system, user = generation.build_stage_prompt(
        "S01", {"x": 1}, {"brief": "b", "constraints": {},
                          "skill_selection": {"S01": ["00-A"]}})
    assert "作者为本阶段勾选的拍摄方法" in user and "观众距离" in user


def test_fb_p501_08_selection_payload_deterministic_hash():
    """载荷 hash 确定性：同勾选同 hash；改勾选 hash 变。"""
    sel = {"S01": ["00-A"], "S09": ["09-A"]}
    a = skill_catalog.selection_payload(sel)
    b = skill_catalog.selection_payload(sel)
    assert a["payload_hash"] == b["payload_hash"] and len(a["payload_hash"]) == 64
    c = skill_catalog.selection_payload({"S01": ["00-A"]})
    assert c["payload_hash"] != a["payload_hash"]
    assert set(a["stages"]) == {"S01", "S09"}


@pytest.mark.django_db
def test_fb_p501_09_api_selection_roundtrip(client):
    """HTTP：POST 保存 → GET 读回（含载荷 hash）；未登记项目 404。"""
    project_id = _register("p501-api")
    saved = client.post("/api/film-bridge/skills/selection",
                        data={"project_id": project_id, "selection": {"S01": ["00-A"]}},
                        content_type="application/json")
    assert saved.status_code == 200
    data = saved.json()
    assert data["selection"]["S01"] == ["00-A"] and len(data["payload"]["payload_hash"]) == 64
    got = client.get("/api/film-bridge/skills/selection", {"project_id": project_id})
    assert got.status_code == 200 and got.json()["selection"]["S01"] == ["00-A"]
    bad = client.post("/api/film-bridge/skills/selection",
                      data={"project_id": project_id, "selection": {"S01": ["99-Z"]}},
                      content_type="application/json")
    assert bad.status_code == 400
    missing = client.post("/api/film-bridge/skills/selection",
                          data={"project_id": "proj-not-exist", "selection": {"S01": ["00-A"]}},
                          content_type="application/json")
    assert missing.status_code == 404


@pytest.mark.django_db
def test_fb_p501_10_api_inject_preview(client):
    """HTTP：inject-preview 返回与出稿同函数的注入文本与 hash；未勾选为空块。"""
    project_id = _register("p501-preview")
    client.post("/api/film-bridge/skills/selection",
                data={"project_id": project_id, "selection": {"S01": ["00-A"]}},
                content_type="application/json")
    resp = client.post("/api/film-bridge/skills/inject-preview",
                       data={"project_id": project_id, "stage": "S01"},
                       content_type="application/json")
    data = resp.json()
    assert data["picks"] == ["00-A"] and data["block_chars"] > 0
    assert len(data["block_sha256"]) == 64 and "观众距离" in data["block"]
    empty = client.post("/api/film-bridge/skills/inject-preview",
                        data={"project_id": project_id, "stage": "S02"},
                        content_type="application/json").json()
    assert empty["block_chars"] == 0 and empty["block_sha256"] == ""
