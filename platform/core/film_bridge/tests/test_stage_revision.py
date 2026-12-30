"""「在现有稿上修改」的回归（未锁草稿 + brief 持久化 + 会话回填）。

对应问题（2026-12-16，liantiao01）：
S01 有未锁草稿但无锁稿，用户发「请只修改 S01…」⇒ 前端有草稿、平台只认锁稿，
且 brief 为空 ⇒ `brief_missing`；对话历史也只在浏览器内存。

本文件验证修复：
1. `latest_stage_artifact` 在未锁时返回最新草稿；
2. `_brief_from_upstream` 在 S01 无锁但有草稿时可用，不再报 `brief_missing`；
3. 带修改指令的提示词**包含当前稿全文**并要求「未涉及修改的内容保持不变」；
4. 项目 brief 可保存并在 overview 读回；
5. 出稿会话带 `artifact_id`，可按 id 取回正文且跨项目拒绝。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import generation, generation_api, projects, revisions, stage_sessions, workbench_api


@pytest.fixture()
def client():
    return Client()


@pytest.fixture()
def project_id():
    return projects.register_project("toonflow.originalWorkbench.stage-revision").project_id


def _draft(project_id: str, stage: str = "S01", text: str = "老陈，52岁，夜班出租车司机") -> int:
    from core.models import Artifact, Run

    run = Run.objects.create(
        stage="P3", status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage},
        pipeline_key="film.original.nine_stage.v1", pipeline_version=1, definition_snapshot={},
    )
    art = Artifact.objects.create(
        run=run, type="film_stage",
        path="out/projects/%s/stages/%s.json" % (project_id, stage),
        schema_version="film.stage.v1", checksum="hash-%d" % id(text),
        material_class="public", status="ok", scoring_path="A",
        meta={
            "stage": stage, "project_id": project_id,
            "payload": {"protagonist": text, "core_conflict": "送医院还是追问"},
        },
    )
    return art.id


@pytest.mark.django_db
def test_latest_stage_artifact_uses_unlocked_draft(project_id):
    """未锁草稿 ⇒ `latest_stage_artifact` 返回它（不伪造锁稿）。"""
    art_id = _draft(project_id)
    assert revisions.current_stage_artifact(project_id, "S01") is None
    latest = revisions.latest_stage_artifact(project_id, "S01")
    assert latest is not None and latest.id == art_id


@pytest.mark.django_db
def test_brief_fallback_uses_unlocked_draft(project_id):
    """S01 无锁但有草稿 ⇒ 修改指令不再报 `brief_missing`。"""
    _draft(project_id, text="老陈，52岁")
    assert generation_api._brief_from_upstream(project_id, "S01") == "老陈，52岁"


@pytest.mark.django_db
def test_job_accepts_edit_without_resending_brief(client, project_id, monkeypatch):
    """作业入口：不带 brief 但带修改指令 ⇒ 用草稿上下文，不再 400 `brief_missing`。"""
    _draft(project_id, text="老陈，52岁")
    seen = {}

    def fake_start_job(**kwargs):
        seen.update(kwargs)
        return {"job_id": "job-x", "project_id": project_id, "stage_id": "S01",
                "status": "running", "cancel_requested": False, "llm_calls": 0,
                "created_at": "", "updated_at": "", "result": None, "error": None}

    monkeypatch.setattr(generation_api.generation_jobs, "start_job", fake_start_job)
    response = client.post(
        "/api/film-bridge/workbench/generate-jobs",
        {"project_id": project_id, "stage": "S01",
         "instruction": "请只修改 S01 故事方向（概念锚定），其他内容保持不变"},
        content_type="application/json")
    assert response.status_code == 202
    assert seen["brief"] == "老陈，52岁"
    assert seen["instruction"].startswith("请只修改 S01")


@pytest.mark.django_db
def test_prompt_contains_current_draft_for_revision(project_id):
    """提示词：带修改指令 ⇒ 含当前稿全文与「其余保持不变」约束。"""
    _draft(project_id, text="老陈，52岁")
    ctx = generation._stage_context(
        "S01", brief="夜班司机", project_id=project_id, route_id="vertical-fast",
        target_duration_sec=60, aspect_ratio="9:16",
        upstream_payloads={}, scene_budgets=[], max_line_duration_sec=4.0,
        manifest_hash="", s05_hash_before=None, constraints_by_stage=None,
        instruction="请只修改 S01 故事方向，其他内容保持不变")
    assert ctx["current_draft"]["payload"]["protagonist"] == "老陈，52岁"
    _system, user = generation.build_stage_prompt(
        "S01", {}, {**ctx, "cooperation_mode": ""})
    assert "本阶段当前稿" in user
    assert "老陈，52岁" in user
    # ⚠️ 2026-12-16 修正：**不得**再用「其余字段与设定必须保持不变」这句 ——
    # 它会把「保持不变」的范围扩大到**全部字段**，模型于是逐字回抄当前稿
    # （真实出网 A/B 实测：旧措辞输出与当前稿 6/6 字段逐字相同）。
    assert "其余字段与设定必须保持不变" not in user
    assert "不得原样回抄当前稿" in user
    assert "版本基线" in user


@pytest.mark.django_db
def test_revision_prompt_never_locks_all_fields(project_id):
    """回归守卫：改稿提示词不得出现「整篇保持不变」式措辞。"""
    _draft(project_id, text="老陈，52岁")
    ctx = generation._stage_context(
        "S01", brief="", project_id=project_id, route_id="vertical-fast",
        target_duration_sec=60, aspect_ratio="9:16",
        upstream_payloads={}, scene_budgets=[], max_line_duration_sec=4.0,
        manifest_hash="", s05_hash_before=None, constraints_by_stage=None,
        instruction="请只修改 S01 故事方向（概念锚定），其他内容保持不变")
    _system, user = generation.build_stage_prompt("S01", {}, {**ctx, "cooperation_mode": ""})
    for banned in ("其余字段与设定必须保持不变", "不要从头另起炉灶"):
        assert banned not in user, "改稿提示词出现会锁死改动的措辞：%s" % banned


@pytest.mark.django_db
def test_s01_brief_prefers_saved_project_brief(project_id):
    """S01 的一句话创意优先取项目存的 brief（改稿时别把当前稿当创意）。"""
    _draft(project_id, text="老陈，52岁")
    workbench_api.save_project_brief(project_id, "一个夜班出租车司机接了一单深夜就医的乘客")
    assert generation_api._brief_from_upstream(project_id, "S01") == \
        "一个夜班出租车司机接了一单深夜就医的乘客"


@pytest.mark.django_db
def test_s02_brief_keeps_upstream_semantics(project_id):
    """S02+ 的 brief 仍来自上游产物（不受 S01 新优先级影响）。"""
    _draft(project_id, stage="S01", text="老陈，52岁")
    workbench_api.save_project_brief(project_id, "项目原始创意")
    assert generation_api._brief_from_upstream(project_id, "S02") == "老陈，52岁"


@pytest.mark.django_db
def test_brief_saved_and_restored_via_overview(client, project_id):
    """brief 写入 `ProjectRegistry.meta` 后可经 overview 读回。"""
    workbench_api.save_project_brief(project_id, "便利店夜班店员")
    response = client.get("/api/film-bridge/workbench/overview", {"project_id": project_id})
    assert response.status_code == 200
    assert response.json()["brief"] == "便利店夜班店员"


@pytest.mark.django_db
def test_draft_session_keeps_artifact_id_and_restores_content(client, project_id):
    """出稿会话记录 user + ai(artifact_id)；可按 id 取正文，跨项目拒绝。"""
    art_id = _draft(project_id)
    stage_sessions.record_draft(
        project_id, "S01", artifact_id=art_id, instruction="请只修改 S01")
    session = stage_sessions.read_session(project_id, "S01")
    roles = [m["role"] for m in session["history"]]
    assert roles == ["user", "ai"]
    assert session["history"][-1]["artifact_id"] == art_id

    response = client.get("/api/film-bridge/workbench/stage-artifact", {
        "project_id": project_id, "stage": "S01", "artifact_id": art_id})
    assert response.status_code == 200
    assert response.json()["artifact"]["content"]["protagonist"] == "老陈，52岁，夜班出租车司机"

    other = projects.register_project("toonflow.originalWorkbench.stage-revision-other").project_id
    denied = client.get("/api/film-bridge/workbench/stage-artifact", {
        "project_id": other, "stage": "S01", "artifact_id": art_id})
    assert denied.status_code == 409
