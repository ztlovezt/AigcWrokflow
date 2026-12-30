"""P8-01c：总导演双模式热切、`directorActions` 白名单、付费剥离与确定性解析。

验收口径（方案 v2 §9.2 P8-01c）：
① `classic→director_master→classic` 热切返回 `handoffNote`，且锁稿哈希/稿件不变、不触发 stale；
② 总导演产出只进新 revision/沙箱草稿，未「确认采用」不更新锁稿（D10）；
③ 白名单含 7+ 扩展视图，未实现视图返回 `deferred_unimplemented` 不丢整条指令，
   白名单外 type 进 `rejectedActions` 不阻断合法项；
④ 模型把 `generate_video` 误写进 `directorActions` 时被服务端强制移入 `pendingPaidActions`；
⑤ 12 条中文确定性指令解析 12/12 且不调用 LLM。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import director_actions as actions_mod
from core.film_bridge import director_master as master_mod

#: 12 条中文指令 → 期望 `directorActions` 里出现的类型（或动作类别）。
DETERMINISTIC_COMMANDS = [
    ("切到故事板", "director_actions", "switch_view"),
    ("切到画布", "director_actions", "switch_view"),
    ("切到剪辑台", "director_actions", "open_timeline"),
    ("切到3D导演台", "director_actions", "switch_view"),
    ("切到资产库", "director_actions", "switch_view"),
    ("把第2镜的提示词改为 雨夜逆光", "director_actions", "update_prompt"),
    ("把男主和客厅连到第3镜", "director_actions", "connect_nodes"),
    ("整理画布排版", "director_actions", "auto_layout"),
    ("整理成网格", "director_actions", "auto_layout"),
    ("同步到画布", "director_actions", "sync_to_canvas"),
    ("全部送去剪辑台", "director_actions", "open_timeline"),
    ("把第1镜生成视频", "paid", None),
]


@pytest.fixture
def client():
    return Client()


def _register(key: str) -> str:
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench." + key).project_id


@pytest.mark.parametrize("text,expected_action,expected_type", DETERMINISTIC_COMMANDS)
def test_deterministic_commands_12(text, expected_action, expected_type):
    """⑤ 12 条指令 12/12 命中，不调 LLM。"""
    match = master_mod.parse_command(text)
    assert match.action == expected_action, "%s 实得 action=%s" % (text, match.action)
    if expected_type:
        types = [action["type"] for action in match.director_actions]
        assert expected_type in types, "%s directorActions=%s" % (text, types)
        assert not match.pending_paid_actions


def test_unmatched_command_returns_none_without_guessing():
    assert master_mod.parse_command("今天天气怎么样").action == "none"
    assert master_mod.parse_command("").action == "none"


def test_prompt_and_connect_fields():
    p = master_mod.parse_command("把第2镜的提示词改为 雨夜逆光").director_actions[0]
    assert p["shotIndex"] == 2 and p["targetType"] == "shot" and p["prompt"] == "雨夜逆光"
    c = master_mod.parse_command("把男主和客厅连到第3镜").director_actions[0]
    assert c["sourceLabels"] == ["男主", "客厅"] and c["shotIndex"] == 3


def test_paid_intent_never_enters_director_actions():
    match = master_mod.parse_command("帮我生成第1镜视频")
    assert match.action == "paid"
    assert list(match.director_actions) == []
    assert len(match.pending_paid_actions) == 1
    assert match.pending_paid_actions[0]["selected"] is False
    assert match.pending_paid_actions[0]["requiresConfirmation"] is True


def test_whitelist_unknown_view_and_partial_success():
    result = actions_mod.normalize_director_actions([
        {"type": "switch_view", "target": "director3d"},
        {"type": "switch_view", "target": "batchReview"},
        {"type": "switch_view", "target": "not-a-view"},
        {"type": "delete_everything"},
        {"type": "switch_view", "target": "canvas"},
    ])
    assert [a["status"] for a in result["directorActions"][:2]] == ["deferred_unimplemented", "deferred_unimplemented"]
    assert "P8-04" in result["directorActions"][0]["message"]
    assert result["directorActions"][2]["target"] == "canvas"
    reasons = sorted(item["reason_code"] for item in result["rejectedActions"])
    assert reasons == ["action_not_allowed", "unknown_view"]


def test_view_registry_has_extended_views():
    for view_id in ("storyboard", "canvas", "timeline", "assets", "chat", "stage"):
        assert actions_mod.VIEW_REGISTRY[view_id].implemented is True
    for view_id in ("director3d", "shortFilm", "batchReview", "localVoice", "settings", "knowledge"):
        assert view_id in actions_mod.VIEW_REGISTRY


def test_paid_action_written_into_director_actions_is_moved_to_pending():
    result = actions_mod.normalize_director_actions([
        {"type": "generate_video", "targetLabel": "第 1 镜", "prompt": "x"},
        {"type": "switch_view", "target": "canvas", "paid": True},
        {"type": "switch_view", "target": "canvas"},
    ])
    assert [a["type"] for a in result["directorActions"]] == ["switch_view"]
    assert len(result["movedPaidActions"]) == 2
    assert all(item["requiresConfirmation"] and not item["selected"] for item in result["movedPaidActions"])
    assert not result["rejectedActions"]


def test_ratio_inherited_not_forced():
    result = actions_mod.normalize_director_actions([
        {"type": "add_asset_node", "kind": "character", "label": "男主", "prompt": "黑风衣"},
    ], project_ratio="16:9")
    assert result["directorActions"][0]["ratio"] == "16:9"
    assert result["directorActions"][0]["canvasOperation"] == "addNode"


def test_json_fallback():
    parsed = actions_mod.extract_json_block('说明\n```json\n{"reply": "hi", "directorActions": []}\n```')
    assert parsed and parsed["reply"] == "hi"
    assert actions_mod.extract_json_block("没有 JSON") is None


@pytest.mark.django_db
def test_hot_switch_preserves_artifact_lock_and_stale(client):
    """① 热切返回 `handoffNote` 且 Artifact / CreativeLock / stale 不变。"""
    from core.models import Artifact, CreativeLock

    project_id = _register("p8-hot-switch")
    before_hash = sorted((a.pk, a.content_hash) for a in Artifact.objects.all())
    before_locks = CreativeLock.objects.count()

    r1 = client.post("/api/film-bridge/master/mode", data={"project_id": project_id, "mode": "director_master"}, content_type="application/json")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["mode"] == "director_master" and body1["previousMode"] == "classic"
    assert "handoffNote" in body1 and "已接管当前工程" in body1["handoffNote"]
    assert "共享同一份底层稿件" in body1["handoffNote"] and "零数据丢失" in body1["handoffNote"]
    assert body1["stale"] is False and body1["sharedState"] is True

    r2 = client.post("/api/film-bridge/master/mode", data={"project_id": project_id, "mode": "classic"}, content_type="application/json")
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["mode"] == "classic" and "已切回经典分步流程" in body2["handoffNote"]

    assert sorted((a.pk, a.content_hash) for a in Artifact.objects.all()) == before_hash
    assert CreativeLock.objects.count() == before_locks


@pytest.mark.django_db
def test_sandbox_tools_do_not_touch_lock_and_patch_preserves_groups(client):
    """② 总导演写工具只进沙箱草稿，未确认采用不更新锁稿。"""
    from core.models import Artifact, CreativeLock, ProjectRegistry

    project_id = _register("p8-sandbox")
    before_artifacts = Artifact.objects.count()
    before_locks = CreativeLock.objects.count()

    r_doc = client.post("/api/film-bridge/master/tool", data={
        "project_id": project_id, "tool": "save_stage_document",
        "args": {"stage": "S05", "document": "# 第五集\n男主推门而入。"},
    }, content_type="application/json")
    assert r_doc.status_code == 200 and r_doc.json()["draft"] is True

    r_assets = client.post("/api/film-bridge/master/tool", data={
        "project_id": project_id, "tool": "upsert_project_assets",
        "args": {"entries": [{"label": "男主", "kind": "character", "prompt": "黑风衣"}]},
    }, content_type="application/json")
    assert r_assets.status_code == 200

    r_full = client.post("/api/film-bridge/master/tool", data={
        "project_id": project_id, "tool": "compile_and_save_shortfilm_plan",
        "args": {"mode": "full", "plan": {"groups": [{"g": 1, "text": "甲"}, {"g": 2, "text": "乙"}]}},
    }, content_type="application/json")
    assert r_full.status_code == 200

    # patch 只替换第 2 组，第 1 组保持逐字不变。
    r_patch = client.post("/api/film-bridge/master/tool", data={
        "project_id": project_id, "tool": "compile_and_save_shortfilm_plan",
        "args": {"mode": "patch", "targetGroups": [2], "plan": {"groups": [{"g": 2, "text": "改后的乙"}]}},
    }, content_type="application/json")
    assert r_patch.status_code == 200
    groups = r_patch.json() and ProjectRegistry.objects.filter(project_id=project_id).first().meta["director_sandbox"]["productionPlan"]["groups"]
    assert groups == [{"g": 1, "text": "甲"}, {"g": 2, "text": "改后的乙"}]

    # 预写 @图3 被拒。
    r_bad = client.post("/api/film-bridge/master/tool", data={
        "project_id": project_id, "tool": "compile_and_save_shortfilm_plan",
        "args": {"mode": "full", "plan": {"groups": [{"text": "看 @图3"}]}},
    }, content_type="application/json")
    assert r_bad.status_code == 400 and r_bad.json()["reason_code"] == "prewritten_image_ref"

    assert Artifact.objects.count() == before_artifacts
    assert CreativeLock.objects.count() == before_locks


@pytest.mark.django_db
def test_master_turn_and_command_endpoints(client):
    project_id = _register("p8-turn-api")
    response = client.post("/api/film-bridge/master/turn", data={
        "project_id": project_id,
        "output": '```json\n{"reply": "已安排", "directorActions": [{"type":"switch_view","target":"director3d"},{"type":"generate_video","prompt":"x"},{"type":"bad"}], "pendingPaidActions": []}\n```',
    }, content_type="application/json")
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "已安排"
    assert body["directorActions"][0]["status"] == "deferred_unimplemented"
    # generate_video 被强制移入 pendingPaidActions，不在 directorActions。
    assert body["pendingPaidActions"][0]["action"] == "generate_video"
    assert body["pendingPaidActions"][0]["requiresConfirmation"] is True
    assert len(body["rejectedActions"]) == 1

    cmd = client.post("/api/film-bridge/master/command", data={"project_id": project_id, "text": "全部送去剪辑台"}, content_type="application/json")
    assert cmd.status_code == 200 and cmd.json()["matched"] is True


@pytest.mark.django_db
def test_non_loopback_rejected():
    client = Client(REMOTE_ADDR="192.168.1.50")
    response = client.post("/api/film-bridge/master/mode", data={"project_id": "p", "mode": "classic"}, content_type="application/json")
    assert response.status_code == 403


def test_tools_and_section_metadata():
    assert master_mod.DIRECTOR_WRITE_TOOLS == (
        "upsert_project_assets",
        "compile_and_save_shortfilm_plan",
        "save_stage_document",
        "run_isolated_skill_step",
    )
    section = master_mod.systemPromptSection()
    assert section["order"] == 100 and section["name"]
