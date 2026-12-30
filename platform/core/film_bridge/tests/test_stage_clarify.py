"""九阶段**双模式出稿**（对齐轮 / 出稿轮）+ **对齐会话**（批次 B）。

对应实现：
* `core/film_bridge/generation.py` —— `build_clarify_prompt()`、
  `build_stage_prompt_with_method()`、`generate_clarification_for_api()`；
* `core/film_bridge/generation_jobs.py` —— 作业 `mode` 透传；
* `core/film_bridge/generation_api.py` —— `mode` 校验与作业创建；
* `core/film_bridge/stage_sessions.py` —— 对齐会话读写（`ProjectRegistry.meta`）；
* `core/film_bridge/agent_state.py` —— 只读投影 `stage_sessions`。

验收口径（优化计划 §6 批次 B）：
**① 对齐轮输出自由文本、零 Artifact、不锁稿；② 出稿轮仍过原 schema 与语义校验、
人工采用才锁稿；③ 取消语义不变（U16）；④ 会话可恢复、跨项目隔离、有上限；
⑤ 旧调用方（不带 mode / 旧同步端点）行为不变；⑥ 方法论进入提示词且不含密钥。**

用例编号：FB-STAGE-CLARIFY-01 ~ FB-STAGE-CLARIFY-14。

> ⚠️ 本文件**不调用真实模型**：出网函数被替换为假的，验证**装配与副作用**，
> 真实出网效果由批次 D 的 S01→S09 实测覆盖。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import generation, generation_jobs, stage_sessions


@pytest.fixture()
def client():
    return Client()


@pytest.fixture()
def project_id():
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.stage-clarify").project_id


@pytest.fixture()
def fake_llm(monkeypatch):
    """把出网配置与出网函数都换成假的（**不依赖真实模型**）。"""
    from core import storyboard_llm

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1", "api_key": "k", "timeout": 5},
    )
    return storyboard_llm


def _fake_reply(text: str):
    def fake_post_chat(system, user, cfg, should_stop=None):
        return text
    return fake_post_chat


# ---------------------------------------------------------------------------
# ① 对齐轮：提示词与副作用
# ---------------------------------------------------------------------------

def test_clarify_prompt_has_no_json_demand_and_asks_for_candidates():
    """FB-STAGE-CLARIFY-01：对齐轮**不要求 JSON**，且明确要「候选 + 推荐理由」。"""
    system, user, version, digest = generation.build_clarify_prompt(
        "S01", {}, {"brief": "一个故事", "cooperation_mode": ""})
    assert "不要输出 JSON" in system
    assert "主角的外在目标归作者" in system
    assert "给候选" in system
    assert "给推荐" in system
    # 出稿轮才有「严格输出一个 JSON 对象」。
    assert "严格输出一个 JSON 对象" not in system
    assert version and digest


def test_draft_prompt_still_requires_json():
    """FB-STAGE-CLARIFY-02：出稿轮**仍**要求严格 JSON（既有契约不变）。"""
    system, user, version, digest = generation.build_stage_prompt_with_method(
        "S01", {}, {"brief": "一个故事", "cooperation_mode": ""})
    assert "严格输出一个 JSON 对象" in system
    # 方法论已前置进 system。
    assert "本阶段专业方法论" in system
    assert version and digest


def test_methodology_is_absent_when_disabled(monkeypatch):
    """FB-STAGE-CLARIFY-03：方法论开关关闭 ⇒ 提示词**逐字回到旧装配**。"""
    monkeypatch.setattr(generation, "METHODOLOGY_ENABLED", False)
    system, user, version, digest = generation.build_stage_prompt_with_method(
        "S01", {}, {"brief": "一个故事", "cooperation_mode": ""})
    assert "本阶段专业方法论" not in system
    assert version == "" and digest == ""


def test_methodology_failure_is_fail_closed(monkeypatch):
    """FB-STAGE-CLARIFY-04：方法论装配失败 ⇒ **显式失败**，不悄悄退回填表模式。"""
    from core.film_bridge import methodology as method_mod

    def boom(*args, **kwargs):
        raise method_mod.MethodologyError("methodology_integrity_mismatch", "被改动")

    monkeypatch.setattr(method_mod, "assemble", boom)
    with pytest.raises(generation.StageGenerationError) as exc:
        generation.build_stage_prompt_with_method(
            "S01", {}, {"brief": "x", "cooperation_mode": ""})
    assert exc.value.code == "methodology_unavailable"


# ---------------------------------------------------------------------------
# ② 对齐轮副作用：零 Artifact、不锁稿
# ---------------------------------------------------------------------------

@pytest.mark.django_db(transaction=True)
def test_clarify_creates_no_artifact_and_no_lock(project_id, fake_llm, monkeypatch):
    """FB-STAGE-CLARIFY-05：对齐轮**零 Artifact、不锁稿**。"""
    from core.models import Artifact, CreativeLock
    from core.film_bridge import revisions

    monkeypatch.setattr("core.storyboard_llm._post_chat",
                        _fake_reply("这个题材适合单场景科幻喜剧。先搭一个喜剧设定……\n\n"
                                    "主角目标备选：A / B / C，推荐 A。"))
    before_artifacts = Artifact.objects.filter(
        type="film_stage").count()
    before_locks = CreativeLock.objects.count()

    outcome = generation.generate_clarification_for_api(
        project_id=project_id, stage_id="S01", brief="一个故事")

    assert outcome.reply
    assert outcome.status == "awaiting_author"
    assert outcome.as_dict()["kind"] == "clarification"
    assert Artifact.objects.filter(type="film_stage").count() == before_artifacts
    assert CreativeLock.objects.count() == before_locks
    assert revisions.current_stage_artifact(project_id, "S01") is None


@pytest.mark.django_db(transaction=True)
def test_clarify_writes_session(project_id, fake_llm, monkeypatch):
    """FB-STAGE-CLARIFY-06：对齐轮**写会话**（讨论记录 + 等作者拍板）。"""
    monkeypatch.setattr("core.storyboard_llm._post_chat",
                        _fake_reply("先讲判断，再给候选。"))
    generation.generate_clarification_for_api(
        project_id=project_id, stage_id="S01", brief="一个故事")

    session = stage_sessions.read_session(project_id, "S01")
    assert session
    assert session["status"] == "awaiting_author"
    assert session["history"]
    assert session["history"][-1]["role"] == "ai"
    assert "先讲判断" in session["history"][-1]["text"]


@pytest.mark.django_db(transaction=True)
def test_clarify_cancel_writes_nothing(project_id, fake_llm, monkeypatch):
    """FB-STAGE-CLARIFY-07：对齐轮**取消** ⇒ 不写会话、不落库。"""
    from core.models import Artifact

    def cancelled(system, user, cfg, should_stop=None):
        from core import storyboard_llm
        raise storyboard_llm.LLMCancelled("出网前已取消")

    monkeypatch.setattr("core.storyboard_llm._post_chat", cancelled)
    before = Artifact.objects.filter(type="film_stage").count()

    with pytest.raises(fake_llm.LLMCancelled):
        generation.generate_clarification_for_api(
            project_id=project_id, stage_id="S01", brief="一个故事")

    assert Artifact.objects.filter(type="film_stage").count() == before
    assert stage_sessions.read_session(project_id, "S01") == {}


# ---------------------------------------------------------------------------
# ③ 会话：恢复、隔离、上限
# ---------------------------------------------------------------------------

@pytest.mark.django_db(transaction=True)
def test_session_is_readable_via_agent_state(client, project_id):
    """FB-STAGE-CLARIFY-08：会话可经 `agent-state` **只读**取回（刷新可恢复）。"""
    stage_sessions.append_messages(
        project_id, "S01", [{"role": "user", "text": "选 A"}],
        status=stage_sessions.STATUS_AWAITING)
    response = client.get("/api/film-bridge/workbench/agent-state",
                          {"project_id": project_id})
    assert response.status_code == 200
    data = response.json()
    assert "stage_sessions" in data
    assert "S01" in data["stage_sessions"]
    assert data["stage_sessions"]["S01"]["history"][0]["text"] == "选 A"


@pytest.mark.django_db(transaction=True)
def test_sessions_are_isolated_between_projects():
    """FB-STAGE-CLARIFY-09：会话**跨项目隔离**（读不到别的项目的讨论）。"""
    from core.film_bridge import projects

    p1 = projects.register_project("toonflow.originalWorkbench.iso-1").project_id
    p2 = projects.register_project("toonflow.originalWorkbench.iso-2").project_id
    stage_sessions.append_messages(p1, "S01", [{"role": "user", "text": "只属于 p1"}])
    assert stage_sessions.read_sessions(p2) == {}
    assert stage_sessions.read_session(p2, "S01") == {}


@pytest.mark.django_db(transaction=True)
def test_session_history_is_bounded_but_decision_survives(project_id):
    """FB-STAGE-CLARIFY-10：历史有上限，**决定摘要不被裁剪**。"""
    for i in range(stage_sessions.MAX_HISTORY_ITEMS + 8):
        stage_sessions.append_messages(
            project_id, "S01", [{"role": "user", "text": "消息 %d" % i}])
    session = stage_sessions.append_messages(
        project_id, "S01", [{"role": "user", "text": "最后一轮"}],
        decision_summary="作者已选 A")
    assert len(session["history"]) <= stage_sessions.MAX_HISTORY_ITEMS
    assert session["decision_summary"] == "作者已选 A"
    assert session["history_truncated"] is True


@pytest.mark.django_db(transaction=True)
def test_session_rejects_invalid_input(project_id):
    """FB-STAGE-CLARIFY-11：非法角色 / 空消息 / 非法状态 ⇒ fail-closed。"""
    with pytest.raises(stage_sessions.StageSessionError):
        stage_sessions.append_messages(project_id, "S01", [{"role": "x", "text": "a"}])
    with pytest.raises(stage_sessions.StageSessionError):
        stage_sessions.append_messages(project_id, "S01", [{"role": "user", "text": "  "}])
    with pytest.raises(stage_sessions.StageSessionError):
        stage_sessions.append_messages(
            project_id, "S01", [{"role": "user", "text": "a"}], status="weird")


# ---------------------------------------------------------------------------
# ④ 作业与端点：mode 透传与向后兼容
# ---------------------------------------------------------------------------

@pytest.mark.django_db(transaction=True)
def test_job_endpoint_rejects_unknown_mode(client, project_id):
    """FB-STAGE-CLARIFY-12：未知 `mode` ⇒ 400（不静默按 draft 处理）。"""
    response = client.post(
        "/api/film-bridge/workbench/generate-jobs",
        {"project_id": project_id, "stage": "S01", "brief": "x", "mode": "weird"},
        content_type="application/json")
    assert response.status_code == 400
    assert response.json()["reason_code"] == "mode_unknown"


@pytest.mark.django_db(transaction=True)
def test_job_defaults_to_draft_mode(client, project_id, fake_llm, monkeypatch):
    """FB-STAGE-CLARIFY-13：不带 `mode` ⇒ 作业按 **draft**（旧调用方逐字不变）。"""
    from core.film_bridge import generation_jobs as jobs_mod

    seen = {}

    def fake_start_job(**kwargs):
        seen.update(kwargs)
        return {"job_id": "job-x", "project_id": project_id, "stage_id": "S01",
                "status": "running", "cancel_requested": False, "llm_calls": 0,
                "created_at": "", "updated_at": "", "result": None, "error": None}

    monkeypatch.setattr(jobs_mod, "start_job", fake_start_job)
    response = client.post(
        "/api/film-bridge/workbench/generate-jobs",
        {"project_id": project_id, "stage": "S01", "brief": "x"},
        content_type="application/json")
    assert response.status_code == 202
    assert seen["mode"] == generation.MODE_DRAFT


def test_public_view_exposes_mode():
    """FB-STAGE-CLARIFY-14：作业投影带 `mode`（旧记录按 draft 解释）。"""
    view = generation_jobs.public_view({"job_id": "j", "project_id": "p", "stage_id": "S01"})
    assert view["mode"] == generation.MODE_DRAFT
    view = generation_jobs.public_view({"mode": "clarify"})
    assert view["mode"] == "clarify"
