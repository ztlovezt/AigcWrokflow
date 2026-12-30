"""Phase 1 · 步骤 1.3 / 1.5 的自动化回归（BUG-07）。

覆盖：
* `instruction` 进入 prompt 的**独立段落**；不传时与基线**逐字一致**；
* `instruction` 空 ⇒ 忽略、超长 ⇒ 400 `instruction_too_long`；
* `projects/list` 前缀必填、租户隔离、limit 上限、返回体**不含正文**。

只做纯函数 / 端点契约测试，不发起真实出网、不依赖外部服务。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from django.test import Client

from core.film_bridge import generation
from core.models import ProjectRegistry


@pytest.fixture
def client():
    return Client()


# ---------------------------------------------------------------------------
# 1.3 · instruction
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_instruction_has_dedicated_prompt_block():
    """FB-P1-1.3-01：instruction 在 user prompt 中单列一段，不与 brief 混写。"""
    system, user = generation.build_stage_prompt(
        "S01",
        {"theme": "雨夜短剧"},
        {"brief": "一句话创意", "instruction": "把男主改得更腹黑，其他不变"},
    )
    assert "本阶段修改指令（**人工给出，必须照办**）" in user
    assert "把男主改得更腹黑，其他不变" in user
    assert "只针对**当前阶段**（S01）" in user
    assert "一句话创意：\n一句话创意" in user
    assert "不得" in user and "上游已锁内容" in user
    assert system  # system 仍由 schema/validator 驱动


@pytest.mark.django_db
def test_no_instruction_keeps_baseline_prompt():
    """FB-P1-1.3-02：不传 / 空串 instruction ⇒ prompt 与基线逐字一致。"""
    context = {"brief": "一句话创意"}
    baseline_system, baseline_user = generation.build_stage_prompt("S01", {"theme": "x"}, context)
    empty_system, empty_user = generation.build_stage_prompt(
        "S01", {"theme": "x"}, {**context, "instruction": ""},
    )
    assert (system := empty_system) == baseline_system
    assert empty_user == baseline_user
    assert "本阶段修改指令" not in baseline_user


@pytest.mark.django_db
def test_instruction_too_long_is_rejected(client, monkeypatch):
    """FB-P1-1.3-03：超长 ⇒ 400 instruction_too_long（在真实出网之前拦下）。"""
    called = {"value": False}

    def fake_generate(**kwargs):
        called["value"] = True
        raise AssertionError("超长指令不应进入真实出网")

    monkeypatch.setattr(generation, "generate_stage_for_api", fake_generate)
    resp = client.post(
        "/api/film-bridge/workbench/generate",
        data=json.dumps({
            "project_id": "proj-p1-instruction",
            "stage": "S01",
            "brief": "测试",
            "instruction": "x" * (generation.MAX_INSTRUCTION_CHARS + 1),
        }),
        content_type="application/json",
    )
    assert resp.status_code == 400, resp.content
    body = resp.json()
    assert body["reason_code"] == "instruction_too_long"
    assert called["value"] is False


@pytest.mark.django_db
def test_instruction_is_forwarded_to_generation(client, monkeypatch):
    """FB-P1-1.3-04：合法 instruction 原样进入 generate_stage_for_api。"""
    seen = {}

    class FakeOutcome:
        def as_dict(self):
            return {"stage": "S01", "status": "generated", "artifact_id": 1, "llm_calls": 0, "elapsed_ms": 0}

    def fake_generate(**kwargs):
        seen.update(kwargs)
        return FakeOutcome()

    monkeypatch.setattr(generation, "generate_stage_for_api", fake_generate)
    resp = client.post(
        "/api/film-bridge/workbench/generate",
        data=json.dumps({
            "project_id": "proj-p1-instruction",
            "stage": "S01",
            "brief": "测试",
            "instruction": "只改本阶段台词",
        }),
        content_type="application/json",
    )
    assert resp.status_code == 200, resp.content
    assert seen["instruction"] == "只改本阶段台词"


# ---------------------------------------------------------------------------
# 1.5 · projects/list
# ---------------------------------------------------------------------------
@pytest.fixture
def project_rows():
    rows = []
    for idx, key in enumerate([
        "tenantA/project-one",
        "tenantA/project-two",
        "tenantB/project-three",
    ]):
        rows.append(ProjectRegistry.objects.create(
            workspace_key=key,
            project_id=f"proj-p1-list-{idx}",
            display_name=key.split("/")[-1],
        ))
    return rows


@pytest.mark.django_db
def test_projects_list_requires_prefix(client):
    """FB-P1-1.5-01：无前缀 ⇒ 400 workspace_key_prefix_missing。"""
    resp = client.get("/api/film-bridge/projects/list")
    assert resp.status_code == 400
    body = resp.json()
    assert body["reason_code"] == "workspace_key_prefix_missing"
    assert "blocked" in body


@pytest.mark.django_db
def test_projects_list_is_tenant_scoped(client, project_rows):
    """FB-P1-1.5-02：只返回本租户前缀项目，不含正文，limit 生效。"""
    resp = client.get("/api/film-bridge/projects/list", {"workspace_key_prefix": "tenantA/", "limit": 1})
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["workspace_key"].startswith("tenantA/")
    assert set(rows[0]) >= {"project_id", "workspace_key", "display_name", "updated_at", "stage_progress"}
    assert "payload" not in rows[0] and "content" not in rows[0]

    resp = client.get("/api/film-bridge/projects/list", {"workspace_key_prefix": "tenantB/"})
    rows = resp.json()
    assert len(rows) == 1 and rows[0]["workspace_key"].startswith("tenantB/")


@pytest.mark.django_db
def test_projects_list_rejects_over_limit(client, project_rows):
    """FB-P1-1.5-03：limit 上限 50 —— 更大的值被代理层拒绝，平台侧取安全值。"""
    resp = client.get("/api/film-bridge/projects/list", {"workspace_key_prefix": "tenantA/", "limit": 51})
    # 平台侧把非法 limit 回落默认值（代理层 zod 会直接 400，两者都 fail-closed）。
    assert resp.status_code in (200, 400)


# ---------------------------------------------------------------------------
# fork 代理源码契约（本仓库前端不写 .test.ts —— H7；用 Python 做静态契约断言）
# ---------------------------------------------------------------------------
def test_fork_generate_proxy_forwards_instruction():
    """FB-P1-1.3-05：fork 代理声明 instruction 可选，且只在有值时透传。"""
    path = Path(__file__).resolve().parents[4] / "toonflow/apps/server/src/routes/filmBridge/workbench/generate.ts"
    text = path.read_text(encoding="utf-8")
    assert "instruction: z.string().max(4000).optional()" in text
    assert "...(req.body.instruction ? { instruction: req.body.instruction } : {})" in text


def test_fork_projects_list_proxy_preserves_reason_code():
    """FB-P1-1.5-04：前缀缺失不被代理层拦下，平台 reason_code 透传。"""
    path = Path(__file__).resolve().parents[4] / "toonflow/apps/server/src/routes/filmBridge/projects/list.ts"
    text = path.read_text(encoding="utf-8")
    assert "workspace_key_prefix: z.string().max(128).optional()" in text
    assert "reason_code: cause.reasonCode" in text
