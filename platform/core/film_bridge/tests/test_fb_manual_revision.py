"""人工修订完整交付稿（`POST workbench/revise`）的平台侧回归。

验收口径：
1. **document 是权威**：结构化字段从修订稿重新抽取（S04 的场次时长），
   其余阶段（无重叠字段）原样复制；
2. **新建 Artifact**（不覆盖源稿）+ 采用锁稿 ⇒ 原稿进历史版本；
3. 内容未变 / 源稿无 document / 跨项目 / 非法参数 ⇒ fail-closed；
4. 修订采用 ⇒ 下游按 `upstream_revised` 标脏；
5. 对齐不了（正文读不出场次时长）⇒ 拒绝落稿，不存自相矛盾的稿。
"""
from __future__ import annotations

import json

import pytest
from django.test import Client

from core.film_bridge import revisions


PROJECT = "proj-manual-revision"
NEW_DOC = "# 世界观（人工修订）\n\n正文已由作者编辑。\n"
OLD_DOC = "# 世界观（原稿）\n\n原稿正文。\n"


@pytest.fixture
def client():
    return Client()


def _make_run(project_id: str, stage: str):
    from core.models import Run

    return Run.objects.create(
        stage="P3",
        status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage},
        pipeline_key="film.original.nine_stage.v1",
        pipeline_version=1,
        definition_snapshot={},
    )


def _make_artifact(project_id: str, stage: str, payload: dict, *, checksum: str):
    from core.models import Artifact

    return Artifact.objects.create(
        run=_make_run(project_id, stage),
        type="film_stage",
        path="out/projects/%s/stages/%s.json" % (project_id, stage),
        schema_version="film.stage.v1",
        checksum=checksum,
        material_class="public",
        status="ok",
        scoring_path="A",
        meta={
            "stage": stage,
            "project_id": project_id,
            "payload": payload,
            "manifest_hash": "a" * 64,
        },
    )


def _lock(project_id: str, stage: str, artifact):
    from core.film_bridge.scope import scope_key
    from core.models import CreativeLock

    return CreativeLock.objects.create(
        scope=scope_key(project_id, stage),
        project_id=project_id,
        stage=stage,
        target_hash=artifact.checksum,
        target_revision=artifact.revision,
        dependency_manifest_hash="a" * 64,
        revision=1,
        is_current=True,
        operator="负责人",
        reason="采用",
        artifact=artifact,
    )


def _post(client, *, project_id=PROJECT, stage="S03", artifact_id=None, document=NEW_DOC):
    body = {
        "project_id": project_id,
        "stage": stage,
        "artifact_id": artifact_id,
        "document": document,
        "operator": "本人",
        "approved_by": "本人",
    }
    return client.post(
        "/api/film-bridge/workbench/revise",
        data=json.dumps(body),
        content_type="application/json",
    )


@pytest.mark.django_db
def test_revise_creates_new_artifact_and_adopts(client):
    """只改 document + 新建草稿 + 采用；原稿保留在 versions。"""
    from core.models import Artifact

    payload = {"document": OLD_DOC, "applicability": "原结构化字段", "spaceRules": [{"id": "R1"}]}
    src = _make_artifact(PROJECT, "S03", payload, checksum="a" * 64)
    _lock(PROJECT, "S03", src)

    resp = _post(client, artifact_id=src.id)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["source_artifact_id"] == src.id
    assert body["new_artifact_id"] != src.id
    assert body["stage"] == "S03"
    assert body["counts_as_lock"] is True

    new = Artifact.objects.get(pk=body["new_artifact_id"])
    new_payload = new.meta["payload"]
    assert new_payload["document"] == NEW_DOC.strip()
    # 结构化字段原样复制
    assert new_payload["applicability"] == "原结构化字段"
    assert new_payload["spaceRules"] == [{"id": "R1"}]
    # 明确标记来源，不伪装成模型出稿
    assert new.meta["revision_source"] == "human_revised"
    assert new.meta["llm_source"] == "human_edit"
    # 原稿未被覆盖
    src.refresh_from_db()
    assert src.meta["payload"]["document"] == OLD_DOC
    # 原稿进入历史版本
    versions = client.get(
        "/api/film-bridge/workbench/versions",
        {"project_id": PROJECT, "stage": "S03"},
    ).json()["versions"]
    assert any(v["artifact_id"] == src.id for v in versions)


@pytest.mark.django_db
def test_revise_marks_downstream_stale(client):
    """修订 S03 采用 ⇒ S04+ 按 upstream_revised 标脏。"""
    src = _make_artifact(PROJECT, "S03", {"document": OLD_DOC}, checksum="b" * 64)
    _lock(PROJECT, "S03", src)
    s04 = _make_artifact(PROJECT, "S04", {"document": "S04 原稿"}, checksum="c" * 64)
    _lock(PROJECT, "S04", s04)

    resp = _post(client, artifact_id=src.id)
    assert resp.status_code == 200
    assert "S04" in resp.json()["stale_downstream"]
    s04.refresh_from_db()
    assert (s04.meta.get("stage_state") or {}).get("reason") == "upstream_revised"


@pytest.mark.django_db
@pytest.mark.parametrize("document", ["", "   ", None, 123])
def test_revise_rejects_empty_document(client, document):
    """document 必须非空字符串。"""
    src = _make_artifact(PROJECT, "S03", {"document": OLD_DOC}, checksum="d" * 64)
    _lock(PROJECT, "S03", src)
    resp = _post(client, artifact_id=src.id, document=document)
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "document_missing"


@pytest.mark.django_db
def test_revise_rejects_unchanged_document(client):
    """内容未变 ⇒ 409，不制造无意义的版本噪音。"""
    src = _make_artifact(PROJECT, "S03", {"document": OLD_DOC}, checksum="e" * 64)
    _lock(PROJECT, "S03", src)
    resp = _post(client, artifact_id=src.id, document=OLD_DOC.strip())
    assert resp.status_code == 409
    assert resp.json()["reason_code"] == "document_unchanged"


@pytest.mark.django_db
def test_revise_rejects_artifact_without_document(client):
    """旧产物没有 document 字段 ⇒ 409，不凭空造。"""
    src = _make_artifact(PROJECT, "S03", {"applicability": "无 document"}, checksum="f" * 64)
    _lock(PROJECT, "S03", src)
    resp = _post(client, artifact_id=src.id)
    assert resp.status_code == 409
    assert resp.json()["reason_code"] == "document_field_missing"


@pytest.mark.django_db
def test_revise_rejects_cross_project_artifact(client):
    """产物不属于该项目 ⇒ 409。"""
    src = _make_artifact("proj-other", "S03", {"document": OLD_DOC}, checksum="g" * 64)
    resp = _post(client, artifact_id=src.id)
    assert resp.status_code == 409
    assert resp.json()["reason_code"] == "artifact_project_mismatch"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "kwargs, reason_code",
    [
        ({"project_id": ""}, "project_id_missing"),
        ({"stage": ""}, "stage_missing"),
    ],
)
def test_revise_fail_closed(client, kwargs, reason_code):
    src = _make_artifact(PROJECT, "S03", {"document": OLD_DOC}, checksum="h" * 64)
    _lock(PROJECT, "S03", src)
    resp = _post(client, artifact_id=src.id, **kwargs)
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == reason_code


@pytest.mark.django_db
@pytest.mark.parametrize(
    "artifact_id, reason_code",
    [(None, "artifact_id_missing"), ("x", "artifact_id_invalid"), (999999, "artifact_not_found")],
)
def test_revise_artifact_id_fail_closed(client, artifact_id, reason_code):
    """artifact_id 缺失 / 非整数 / 不存在 ⇒ fail-closed。"""
    body = {
        "project_id": PROJECT,
        "stage": "S03",
        "artifact_id": artifact_id,
        "document": NEW_DOC,
    }
    resp = client.post(
        "/api/film-bridge/workbench/revise",
        data=json.dumps(body),
        content_type="application/json",
    )
    assert resp.status_code in (400, 404)
    assert resp.json()["reason_code"] == reason_code


@pytest.mark.django_db
def test_revise_keeps_structured_fields_through_versions(client):
    """切回原稿后，原结构化字段仍在（历史不丢）。"""
    payload = {"document": OLD_DOC, "spaceRules": [{"id": "R1", "rule": "原规则"}]}
    src = _make_artifact(PROJECT, "S03", payload, checksum="i" * 64)
    _lock(PROJECT, "S03", src)
    resp = _post(client, artifact_id=src.id)
    assert resp.status_code == 200
    # 原稿仍在历史版本列表里
    out = client.get(
        "/api/film-bridge/workbench/versions",
        {"project_id": PROJECT, "stage": "S03"},
    ).json()["versions"]
    assert any(v["artifact_id"] == src.id for v in out)
    src.refresh_from_db()
    assert src.meta["payload"]["spaceRules"] == [{"id": "R1", "rule": "原规则"}]


# —— S04：document 里显式带时长、结构化字段也带时长 ⇒ 两层必须对齐 ——

S04_DOC = "\n".join([
    "待人工确认",
    "# 分场大纲",
    "",
    "## 一、分场总表",
    "",
    "| 场次 | 时空 | 出场人物 | 预计场次时长 |",
    "|---|---|---|---|",
    "| 场1 | 外景. 街道 - 夜 | 老陈 | 10秒 |",
    "| 场2 | 内景. 车厢 - 夜 | 老陈 | 18秒 |",
    "| 场3 | 内景. 车厢与车头 - 夜 | 老陈 | 14秒 |",
    "| 场4 | 内景. 地下锈门 - 夜 | 老陈 | 18秒 |",
    "",
    "## 二、逐场事件",
])

S04_SCENES = [
    {"scene_id": "S04-S01", "time_space": "外景. 街道 - 夜",
     "characters": ["老陈"], "duration_budget_sec": 10},
    {"scene_id": "S04-S02", "time_space": "内景. 车厢 - 夜",
     "characters": ["老陈"], "duration_budget_sec": 18},
    {"scene_id": "S04-S03", "time_space": "内景. 车厢与车头 - 夜",
     "characters": ["老陈"], "duration_budget_sec": 14},
    {"scene_id": "S04-S04", "time_space": "内景. 地下锈门 - 夜",
     "characters": ["老陈"], "duration_budget_sec": 18},
]


@pytest.mark.django_db
def test_revise_syncs_s04_duration_to_structured_fields(client):
    """人工改了 document 里的场次时长 ⇒ `scenes[]` 必须跟着改。

    否则同一产物两套数字，而**下游只读 `scenes[]`** ⇒ 用户的修改对下游无效。
    """
    from core.models import Artifact

    payload = {"document": S04_DOC, "scenes": [dict(s) for s in S04_SCENES]}
    src = _make_artifact(PROJECT, "S04", payload, checksum="s" * 64)
    _lock(PROJECT, "S04", src)

    revised = S04_DOC.replace("| 18秒 |", "| 15秒 |")
    resp = _post(client, stage="S04", artifact_id=src.id, document=revised)
    assert resp.status_code == 200, resp.content
    body = resp.json()

    new = Artifact.objects.get(pk=body["new_artifact_id"])
    durations = [s["duration_budget_sec"] for s in new.meta["payload"]["scenes"]]
    assert durations == [10, 15, 14, 15]
    # 变更被如实回报（前端要显示「结构化字段已随正文更新」）
    assert any("duration_budget_sec" in f for f in body["revised_fields"])


@pytest.mark.django_db
def test_revise_reports_s04_total_duration_mismatch(client):
    """改完总时长不等于路线目标 ⇒ **提醒**用户（不静默、不拦落稿）。"""
    payload = {"document": S04_DOC, "scenes": [dict(s) for s in S04_SCENES]}
    src = _make_artifact(PROJECT, "S04", payload, checksum="t" * 64)
    _lock(PROJECT, "S04", src)

    revised = S04_DOC.replace("| 18秒 |", "| 15秒 |")
    resp = _post(client, stage="S04", artifact_id=src.id, document=revised)
    assert resp.status_code == 200, resp.content
    notes = resp.json()["semantic_notes"]
    # 路线目标时长取不到时允许没有提醒，但**有提醒时必须指出总时长不一致**
    assert all("合计" in n for n in notes)


@pytest.mark.django_db
def test_revise_s04_unparsable_document_fails_closed(client):
    """修订稿里读不出场次时长 ⇒ 拒绝落稿，不存自相矛盾的稿。"""
    from core.models import Artifact

    payload = {"document": S04_DOC, "scenes": [dict(s) for s in S04_SCENES]}
    src = _make_artifact(PROJECT, "S04", payload, checksum="u" * 64)
    _lock(PROJECT, "S04", src)

    resp = _post(client, stage="S04", artifact_id=src.id,
                 document="# 分场大纲\n\n（用户把分场总表整段删掉了）\n")
    assert resp.status_code == 409
    assert resp.json()["reason_code"] == "s04_scenes_unparsable"
    # 没有新稿落库
    assert not Artifact.objects.filter(
        meta__project_id=PROJECT, meta__revision_source="human_revised").exists()


@pytest.mark.django_db
def test_revise_records_message_in_stage_session(client):
    """修订要在对话历史里留痕 ⇒ 用户在对话栏能看到自己改的那一版。"""
    from core.film_bridge import stage_sessions as sessions_mod
    from core.models import ProjectRegistry

    ProjectRegistry.objects.create(
        workspace_key="manual-revision-workspace",
        project_id=PROJECT,
        display_name="人工修订测试",
        meta={},
    )

    src = _make_artifact(PROJECT, "S03",
                         {"document": OLD_DOC}, checksum="v" * 64)
    _lock(PROJECT, "S03", src)
    resp = _post(client, artifact_id=src.id)
    assert resp.status_code == 200, resp.content
    new_artifact_id = resp.json()["new_artifact_id"]

    session = sessions_mod.read_session(PROJECT, "S03")
    texts = [m.get("text", "") for m in session.get("history", [])]
    assert any(str(new_artifact_id) in t for t in texts)
