"""C6（P5-03）：本地知识库三态 A/B/C + **零上下文保证**。

对应实现：
* `core/film_bridge/knowledge.py` —— 索引 / 检索 / 按 id 解析可借内容；
* `core/film_bridge/agent_state.py` —— `agent_knowledge` 白名单（**只增**）；
* `core/film_bridge/agent_state_api.py` —— `GET /api/film-bridge/workbench/knowledge-search`；
* `core/film_bridge/generation.py` —— 出稿提示词只注入**作者已勾选**的条目（含出网披露）。

验收口径（方案 §5 C6）：
**三态 + 推荐→勾选→联合写；「只查方法书」过滤剧本文本；
未勾选零上下文、不调用时上下文为零、canary 通过；出网披露。**

用例编号：FB-C6-08-01 ~ FB-C6-08-08。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import agent_state as agent_state_mod
from core.film_bridge import knowledge as knowledge_mod


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def library(tmp_path, settings):
    """建一个**临时知识库**（方法书 + 参考作品），并让平台指向它。"""
    root = tmp_path / "knowledge"
    (root / "methods").mkdir(parents=True)
    (root / "references").mkdir(parents=True)
    (root / "methods" / "beat.md").write_text(
        "---\ntitle: 节拍分配\nkind: method\nstages: [S04, S05]\n---\n\n"
        "## 节拍怎么排\n\n冲突密度按建置、推进、收束三段分配，不要均匀铺开。\n",
        encoding="utf-8",
    )
    (root / "references" / "sample.md").write_text(
        "---\ntitle: 某作品拆解\nkind: reference\nstages: [S04]\n---\n\n"
        "## 可借\n\n景别的情绪梯度：远景建立处境，近景建立情绪。\n\n"
        "## 不可借\n\n原作第三幕的对白原文与人物关系，禁止进入上下文。\n",
        encoding="utf-8",
    )
    settings.KNOWLEDGE_DIR = root
    return root


def _register() -> str:
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.c6-knowledge").project_id


def _search(client, project_id: str, **params):
    query = {"project_id": project_id, **params}
    return client.get("/api/film-bridge/workbench/knowledge-search", query)


def _build_prompt(project_id: str, stage: str = "S05"):
    """装配出稿提示词（**不调 LLM**，只测提示词装配）。"""
    from core.film_bridge import generation

    context = generation._stage_context(
        stage,
        brief="一个测试创意",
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


@pytest.mark.django_db
def test_c6_08_01_three_modes(client, library):
    """FB-C6-08-01：A 不检索；B 含参考作品；C 只含方法书。"""
    project_id = _register()
    assert _search(client, project_id, query="节拍", mode="A").json()["candidates"] == []

    both = _search(client, project_id, query="景别 节拍 冲突", stage="S04", mode="B").json()["candidates"]
    kinds = {item["kind"] for item in both}
    assert "method" in kinds and "reference" in kinds

    only_method = _search(client, project_id, query="景别 节拍 冲突", stage="S04", mode="C").json()["candidates"]
    assert only_method, "C 态应仍能查到方法书"
    assert {item["kind"] for item in only_method} == {"method"}


@pytest.mark.django_db
def test_c6_08_02_reference_borrows_only_marked_sections(client, library):
    """FB-C6-08-02：参考作品的**不可借段落**被过滤（剧本文本不进上下文）。"""
    project_id = _register()
    candidates = _search(client, project_id, query="景别", stage="S04", mode="B").json()["candidates"]
    reference = next(item for item in candidates if item["kind"] == "reference")
    assert "景别的情绪梯度" in reference["snippet"]
    assert "原作第三幕的对白原文" not in reference["snippet"]
    assert "禁止进入上下文" not in reference["snippet"]
    assert reference["filtered_sections"] >= 1


@pytest.mark.django_db
def test_c6_08_03_unpicked_prompt_has_no_knowledge(client, library):
    """FB-C6-08-03（canary）：**未勾选 ⇒ 提示词零上下文**。"""
    project_id = _register()
    system, user = _build_prompt(project_id)
    for canary in ("节拍怎么排", "景别的情绪梯度", "本地知识库"):
        assert canary not in system and canary not in user


@pytest.mark.django_db
def test_c6_08_04_picked_enters_prompt_with_disclosure(client, library):
    """FB-C6-08-04：勾选后进入提示词，且**披露来源**。"""
    project_id = _register()
    response = client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "B", "picks": ["methods/beat.md"]},
        },
        content_type="application/json",
    )
    assert response.status_code == 200
    system, user = _build_prompt(project_id)
    assert "节拍怎么排" in user
    assert "本地知识库" in user, "注入必须披露来源"
    assert "只借方法" in user, "注入必须声明不是事实依据"


@pytest.mark.django_db
def test_c6_08_05_clearing_picks_restores_byte_identical_prompt(client, library):
    """FB-C6-08-05：清空勾选 ⇒ **逐字**回到未勾选的提示词。"""
    project_id = _register()
    baseline = _build_prompt(project_id)
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "B", "picks": ["methods/beat.md"]},
        },
        content_type="application/json",
    )
    assert _build_prompt(project_id) != baseline
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "A", "picks": []},
        },
        content_type="application/json",
    )
    assert _build_prompt(project_id) == baseline


@pytest.mark.django_db
def test_c6_08_06_stage_filter_blocks_irrelevant_picks(client, library):
    """FB-C6-08-06：阶段不适用 ⇒ **不注入**（避免拿错阶段的方法）。"""
    project_id = _register()
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "B", "picks": ["references/sample.md"]},
        },
        content_type="application/json",
    )
    _, user_s05 = _build_prompt(project_id, stage="S05")
    assert "景别的情绪梯度" not in user_s05
    _, user_s04 = _build_prompt(project_id, stage="S04")
    assert "景别的情绪梯度" in user_s04


@pytest.mark.django_db
def test_c6_08_07_invalid_mode_fails_closed(client, library):
    """FB-C6-08-07：非法三态 ⇒ fail-closed（拒绝，不静默当成 A）。"""
    project_id = _register()
    response = client.post(
        "/api/film-bridge/workbench/agent-state",
        data={"project_id": project_id, "agent_knowledge": {"mode": "X"}},
        content_type="application/json",
    )
    assert response.status_code == 400
    assert response.json()["reason_code"] == "invalid_state_value"


@pytest.mark.django_db
def test_c6_08_08_picks_store_ids_not_text(client, library):
    """FB-C6-08-08：项目里存的是 **id**，不是自由文本（封住往 prompt 塞文本的口子）。"""
    project_id = _register()
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "B", "picks": ["methods/beat.md"]},
        },
        content_type="application/json",
    )
    from core.film_bridge import workbench_api

    picks = workbench_api.knowledge_picks(project_id)
    assert picks == ["methods/beat.md"]
    assert all(isinstance(item, str) for item in picks)
    # 不在库里的 id ⇒ 解析不出内容 ⇒ 不会进提示词。
    client.post(
        "/api/film-bridge/workbench/agent-state",
        data={
            "project_id": project_id,
            "agent_knowledge": {"mode": "B", "picks": ["../../etc/passwd", "methods/beat.md"]},
        },
        content_type="application/json",
    )
    resolved = knowledge_mod.resolve_picks(["../../etc/passwd"], "S05")
    assert resolved == []
