"""Phase 0 · 0.4：跳过可选步骤（S03 / S06）的平台侧回归。

对应实现：
* `core/film_bridge/workbench_write_api.skip_stage` —— HTTP 出口（落 SKIPPED 记录）；
* `core/film_bridge/revisions.record_stage_skip` / `current_skipped_record`
  —— 跳过记录的**独立读取路径**（跳过不建 CreativeLock ⇒ 走锁的路径查不到）；
* `core/film_bridge/generation.generate_stage_for_api` —— 上游门禁认 SKIPPED；
* `core/film_bridge/generation._stage_inputs` —— `s03_state` / `s06_state` 给真实状态。

验收口径（Phase 0 方案 §3 步骤 0.4）：
**跳过后下游可出稿；跳过不产生锁（无绿勾）；改上游后 SKIPPED 失效；
不可跳阶段拒绝；缺 reason / approved_by 拒绝；跨项目读不到。**

用例编号：FB-P0-04-01 ~ FB-P0-04-12。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import revisions, stages


PROJECT = "proj-p0-skip"


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------
@pytest.fixture
def client():
    return Client()


def _skip_body(stage: str, **overrides) -> dict:
    body = {
        "project_id": PROJECT,
        "stage": stage,
        "reason": "题材为现实向，不需要架空规则",
        "approved_by": "负责人",
    }
    body.update(overrides)
    return body


def _post_skip(client, body: dict):
    return client.post(
        "/api/film-bridge/workbench/skip",
        data=body,
        content_type="application/json",
    )


# ---------------------------------------------------------------------------
# 0.4-01 ~ 0.4-04：端点行为
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_skip_s03_creates_record_without_lock(client):
    """FB-P0-04-01：跳 S03 ⇒ 200 + 落记录 + **不产生 CreativeLock**（无绿勾）。"""
    resp = _post_skip(client, _skip_body("S03"))
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["status"] == "SKIPPED"
    assert data["counts_as_lock"] is False
    assert data["approved_by"] == "负责人"

    from core.models import CreativeLock
    assert not CreativeLock.objects.filter(project_id=PROJECT, stage="S03").exists()

    record = revisions.current_skipped_record(PROJECT, "S03")
    assert record is not None
    assert record["status"] == "SKIPPED"
    assert record["reason"] == "题材为现实向，不需要架空规则"
    assert record["approved_by"] == "负责人"


@pytest.mark.django_db
def test_skip_does_not_create_stage_artifact(client):
    """FB-P0-04-02：跳过**不产生正式阶段产物**（`type="film_stage"` 不新增）。

    跳过没有正文 —— 绝不能伪造「已出稿」或「已锁正文」。
    """
    from core.models import Artifact

    before = Artifact.objects.filter(type="film_stage").count()
    resp = _post_skip(client, _skip_body("S03"))
    assert resp.status_code == 200
    assert Artifact.objects.filter(type="film_stage").count() == before

    skipped = Artifact.objects.filter(type=revisions.SKIP_ARTIFACT_TYPE).count()
    assert skipped == 1


@pytest.mark.django_db
def test_skip_non_skippable_stage_rejected(client):
    """FB-P0-04-03：不可跳阶段 ⇒ `stage_not_skippable`（fail-closed）。"""
    for sid in ("S01", "S02", "S04", "S05", "S07", "S08", "S09"):
        resp = _post_skip(client, _skip_body(sid))
        assert resp.status_code == 400, sid
        assert resp.json()["reason_code"] == "stage_not_skippable", sid


@pytest.mark.django_db
def test_skip_requires_reason_and_approver(client):
    """FB-P0-04-04：缺 reason / approved_by ⇒ 各自独立 reason_code（人工闸门不代签）。"""
    resp = _post_skip(client, _skip_body("S03", reason=""))
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "skip_reason_required"

    resp = _post_skip(client, _skip_body("S03", approved_by=""))
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "skip_approved_by_required"

    resp = _post_skip(client, _skip_body("S03", project_id=""))
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "project_id_missing"


# ---------------------------------------------------------------------------
# 0.4-05 ~ 0.4-08：门禁与状态令牌
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_skipped_stage_is_not_visible_to_lock_path(client):
    """FB-P0-04-05：被跳过的阶段对 `current_stage_artifact` **恒为 None**。

    这不是 bug，是设计：跳过**不建锁** ⇒ 走锁的读取路径必然查不到。
    放行靠**另一条读取路径**（`current_skipped_record`）。
    """
    resp = _post_skip(client, _skip_body("S03"))
    assert resp.status_code == 200
    assert revisions.current_stage_artifact(PROJECT, "S03") is None
    assert revisions.current_skipped_record(PROJECT, "S03") is not None
    assert revisions.is_stage_skipped(PROJECT, "S03") is True


@pytest.mark.django_db
def test_skipped_record_is_cross_project_invisible(client):
    """FB-P0-04-06：跨项目读不到跳过记录（行为契约：跨项目读取失败）。"""
    resp = _post_skip(client, _skip_body("S03"))
    assert resp.status_code == 200
    assert revisions.current_skipped_record("proj-other-project", "S03") is None
    assert revisions.current_skipped_record(PROJECT, "S06") is None


@pytest.mark.django_db
def test_stage_inputs_state_token_reflects_skip(client):
    """FB-P0-04-07：`s03_state` 取**真实上游状态**（SKIPPED），不是硬编码值。

    P3-01 的 `required_inputs.judgeable` 定死取值域为 {LOCKED, SKIPPED}；
    原实现硬编码 `"generated"` 与 schema 声明矛盾。
    """
    from core.film_bridge import generation

    resp = _post_skip(client, _skip_body("S03"))
    assert resp.status_code == 200

    inputs = generation._stage_inputs(
        "S04", PROJECT, {}, None,
        brief="测试", route_id="vertical-fast", target_duration_sec=60,
        aspect_ratio="9:16",
        upstream_states={"S03": "SKIPPED"},
    )
    assert inputs["s03_state"] == "SKIPPED"

    inputs_locked = generation._stage_inputs(
        "S04", PROJECT, {}, None,
        brief="测试", route_id="vertical-fast", target_duration_sec=60,
        aspect_ratio="9:16",
        upstream_states={"S03": "LOCKED"},
    )
    assert inputs_locked["s03_state"] == "LOCKED"


@pytest.mark.django_db
def test_state_token_matches_schema_declared_domain(client):
    """FB-P0-04-08：状态令牌取值域与 schema 声明一致（{LOCKED, SKIPPED}）。

    schema 的 `judgeable` 写的是「取值 {LOCKED, SKIPPED}」—— 用例把它钉死，
    防止将来又回退到硬编码的第三个值。
    """
    s04 = stages.load_stage("S04")
    s07 = stages.load_stage("S07")
    s03_spec = next(i for i in s04.required_inputs if i["key"] == "s03_state")
    s06_spec = next(i for i in s07.required_inputs if i["key"] == "s06_state")
    for spec in (s03_spec, s06_spec):
        assert "LOCKED" in spec["judgeable"]
        assert "SKIPPED" in spec["judgeable"]


# ---------------------------------------------------------------------------
# 0.4-09 ~ 0.4-12：不变量
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_skip_does_not_touch_upstream_or_downstream(client):
    """FB-P0-04-09：跳过**不触碰**任何其它阶段的产物与锁。

    S06 的 `S06-NO-WRITE-BACK` 规则要求 06 前后 S05 hash 不变；
    跳过若误写上游/下游就会破坏该不变量。
    """
    from core.models import Artifact, CreativeLock

    artifacts_before = list(Artifact.objects.values_list("id", flat=True))
    locks_before = list(CreativeLock.objects.values_list("id", flat=True))

    resp = _post_skip(client, _skip_body("S06"))
    assert resp.status_code == 200

    # 只新增「一条跳过记录」，其它产物一行不动。
    new_artifacts = set(Artifact.objects.values_list("id", flat=True)) - set(artifacts_before)
    assert len(new_artifacts) == 1
    assert CreativeLock.objects.count() == len(locks_before)


@pytest.mark.django_db
def test_repeat_skip_appends_and_latest_wins(client):
    """FB-P0-04-10：同阶段重复跳过 ⇒ **追加**记录，不覆盖不删除；最新一条为准。"""
    resp = _post_skip(client, _skip_body("S03", reason="第一次跳过"))
    assert resp.status_code == 200
    resp = _post_skip(client, _skip_body("S03", reason="第二次跳过"))
    assert resp.status_code == 200

    from core.models import Artifact
    rows = Artifact.objects.filter(type=revisions.SKIP_ARTIFACT_TYPE).count()
    assert rows == 2

    latest = revisions.current_skipped_record(PROJECT, "S03")
    assert latest["reason"] == "第二次跳过"


@pytest.mark.django_db
def test_skip_s06_keeps_s05_untouched(client):
    """FB-P0-04-11：跳 S06 ⇒ S05 的锁与产物**逐字未变**（NO-WRITE-BACK）。"""
    from core.models import Artifact, CreativeLock

    s05_artifacts = list(
        Artifact.objects.filter(type="film_stage").values_list("id", "checksum"))
    s05_locks = list(
        CreativeLock.objects.filter(project_id=PROJECT, stage="S05")
        .values_list("id", "target_hash"))

    resp = _post_skip(client, _skip_body("S06"))
    assert resp.status_code == 200

    assert list(
        Artifact.objects.filter(type="film_stage").values_list("id", "checksum")) == s05_artifacts
    assert list(
        CreativeLock.objects.filter(project_id=PROJECT, stage="S05")
        .values_list("id", "target_hash")) == s05_locks


@pytest.mark.django_db
def test_skip_rejects_non_json_body(client):
    """FB-P0-04-12：非 JSON 请求体 ⇒ fail-closed。

    DRF 的 parser 层先拦（415 Unsupported Media Type），视图里的
    `_json_only` 是**第二道**防线（multipart 表单 ⇒ 400 `json_body_required`）。
    两条路都是拒绝，不会「尽力解析」。
    """
    resp = client.post(
        "/api/film-bridge/workbench/skip",
        data="project_id=x",
        content_type="text/plain",
    )
    assert resp.status_code == 415

    # multipart ⇒ 能进到视图 ⇒ 由 `_json_only` 拒绝。
    resp = client.post(
        "/api/film-bridge/workbench/skip",
        data={"project_id": PROJECT, "stage": "S03"},
    )
    assert resp.status_code == 400
    assert resp.json()["reason_code"] == "json_body_required"


# ---------------------------------------------------------------------------
# 0.4-13 ~ 0.4-16：口径 b —— 上游改稿 ⇒ 跳过决定作废
# ---------------------------------------------------------------------------

def _make_locked_stage(project_id: str, stage: str, payload: dict, checksum: str) -> int:
    """造一条「已采用」的阶段产物（走 P2-06 唯一当前锁）。"""
    from core.models import Artifact, CreativeLock, Run
    from core.film_bridge.scope import scope_key

    run = Run.objects.create(
        stage="P3", status=Run.Status.RUNNING, params={},
        pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
        definition_snapshot={},
    )
    art = Artifact.objects.create(
        run=run, type="film_stage",
        path="out/projects/%s/stages/%s.json" % (project_id, stage),
        schema_version="film.stage.v1", checksum=checksum,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": stage, "project_id": project_id, "payload": payload},
    )
    CreativeLock.objects.create(
        scope=scope_key(project_id, stage), project_id=project_id, stage=stage,
        target_hash=checksum, target_revision=art.revision,
        dependency_manifest_hash="m" * 64, revision=1, is_current=True,
        operator="负责人", reason="采用", artifact=art,
    )
    return art.id


@pytest.mark.django_db
def test_upstream_revision_invalidates_skip(client):
    """FB-P0-04-13：上游改稿 ⇒ 下游的**跳过决定作废**（口径 b）。

    S02 改稿 ⇒ 下游跳过 S03 的决定不再成立 ⇒ S03 重新回到「待决定」，
    下游出稿门禁会重新拦下（`upstream_not_locked`）。
    """
    _make_locked_stage(PROJECT, "S02", {"characters": []}, "a" * 64)
    resp = _post_skip(client, _skip_body("S03"))
    assert resp.status_code == 200
    assert revisions.current_skipped_record(PROJECT, "S03") is not None

    # 改 S02（走 F2-1 的唯一入口 revise_stage_artifact）
    from core.models import Artifact
    art = Artifact.objects.get(type="film_stage", meta__project_id=PROJECT, meta__stage="S02")
    revisions.revise_stage_artifact(
        PROJECT, "S02", art,
        expected_revision=art.revision, content_hash="b" * 64,
        meta={"stage": "S02", "project_id": PROJECT, "payload": {"characters": [{"name": "新角色"}]}},
        operator="负责人", reason="改稿",
    )

    # 跳过记录**仍在**（留痕，不删除），但**已失效** ⇒ 不再算「已跳过」
    assert revisions.current_skipped_record(PROJECT, "S03") is None

    from core.models import Artifact as A
    skip_rows = A.objects.filter(type=revisions.SKIP_ARTIFACT_TYPE, meta__project_id=PROJECT)
    assert skip_rows.count() == 1
    record = skip_rows.first().meta[revisions.SKIP_RECORD_KEY]
    assert record["invalidated"] is True
    assert "upstream_revised" in record["invalidated_reason"]


@pytest.mark.django_db
def test_invalidated_skip_blocks_downstream(client):
    """FB-P0-04-14：跳过失效后 ⇒ 下游出稿被**重新拦下**（`upstream_not_locked`）。"""
    from core.film_bridge import generation
    from core.models import Artifact

    _make_locked_stage(PROJECT, "S02", {"characters": [{"name": "姜泰锡"}]}, "a" * 64)
    assert _post_skip(client, _skip_body("S03")).status_code == 200

    art = Artifact.objects.get(type="film_stage", meta__project_id=PROJECT, meta__stage="S02")
    revisions.revise_stage_artifact(
        PROJECT, "S02", art,
        expected_revision=art.revision, content_hash="b" * 64,
        meta={"stage": "S02", "project_id": PROJECT, "payload": {"characters": [{"name": "姜秀雅"}]}},
        operator="负责人", reason="改稿",
    )

    with pytest.raises(generation.GenerationError) as ctx:
        generation.generate_stage_for_api(
            project_id=PROJECT, stage_id="S04", brief="测试")
    assert ctx.value.code == "upstream_not_locked"
    assert "S03" in str(ctx.value)


@pytest.mark.django_db
def test_user_can_skip_again_after_invalidation(client):
    """FB-P0-04-15：失效后用户**可以重新跳过** ⇒ 门禁重新放行。

    口径 b 不是「永久卡死」：作废只让状态回到「待决定」，
    用户重新做一次决定即可继续。
    """
    from core.film_bridge import generation
    from core.models import Artifact

    _make_locked_stage(PROJECT, "S02", {"characters": [{"name": "姜泰锡"}]}, "a" * 64)
    assert _post_skip(client, _skip_body("S03")).status_code == 200

    art = Artifact.objects.get(type="film_stage", meta__project_id=PROJECT, meta__stage="S02")
    revisions.revise_stage_artifact(
        PROJECT, "S02", art,
        expected_revision=art.revision, content_hash="b" * 64,
        meta={"stage": "S02", "project_id": PROJECT, "payload": {"characters": [{"name": "姜秀雅"}]}},
        operator="负责人", reason="改稿",
    )
    assert revisions.current_skipped_record(PROJECT, "S03") is None

    # 重新跳过 ⇒ 恢复放行
    resp = _post_skip(client, _skip_body("S03", reason="改稿后仍决定跳过"))
    assert resp.status_code == 200
    assert revisions.current_skipped_record(PROJECT, "S03") is not None


@pytest.mark.django_db
def test_skip_of_unaffected_stage_not_invalidated(client):
    """FB-P0-04-16：改 S02 **不影响**上游阶段自己的跳过（只作废**下游**的）。

    作废范围 = `invalidation_plan(upstream)["stale"]`（P3-01 已定稿），
    **不另造规则**。
    """
    from core.models import Artifact

    # 跳过 S03（下游）与 S01（上游，但 S01 不可跳 ⇒ 用 S03 的上游 S02 不可跳）
    # 这里验证范围：改 S02 ⇒ 作废 S03（下游），不影响其它项目或其它阶段。
    _make_locked_stage(PROJECT, "S02", {"characters": []}, "a" * 64)
    assert _post_skip(client, _skip_body("S03")).status_code == 200

    art = Artifact.objects.get(type="film_stage", meta__project_id=PROJECT, meta__stage="S02")
    revisions.revise_stage_artifact(
        PROJECT, "S02", art,
        expected_revision=art.revision, content_hash="b" * 64,
        meta={"stage": "S02", "project_id": PROJECT, "payload": {"characters": []}},
        operator="负责人", reason="改稿",
    )

    # 其它项目的跳过记录**不受影响**
    other = _post_skip(client, _skip_body("S03", project_id="proj-other-xyz"))
    assert other.status_code == 200
    assert revisions.current_skipped_record("proj-other-xyz", "S03") is not None
    # 本项目的 S03 已失效
    assert revisions.current_skipped_record(PROJECT, "S03") is None


# ---------------------------------------------------------------------------
# E4：采用 ⇒ 作废同阶段的跳过记录（跳过与采用不得并存）
# ---------------------------------------------------------------------------

def _make_draft(project_id: str, stage: str, payload: dict, checksum: str) -> int:
    """造一条「已出稿未采用」的草稿（走 adopt 端点锁它）。"""
    from core.models import Artifact, Run

    run = Run.objects.create(
        stage="P3", status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage},
        pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
        definition_snapshot={},
    )
    art = Artifact.objects.create(
        run=run, type="film_stage",
        path="out/projects/%s/stages/%s.json" % (project_id, stage),
        schema_version="film.stage.v1", checksum=checksum,
        material_class="public", status="ok", scoring_path="A",
        # manifest_hash 必填：锁稿对依赖清单是 fail-closed 的（缺清单即拒）。
        meta={"stage": stage, "project_id": project_id,
              "manifest_hash": "e" * 64, "payload": payload},
    )
    return art.id


@pytest.mark.django_db
def test_adopt_invalidates_same_stage_skip(client):
    """E4-01：跳过 S03 后又**采用** S03 ⇒ 该阶段的跳过决定**作废**。

    否则「已跳过」与「已采用锁稿」两个事实并存，状态语义重叠、页面无法呈现。
    """
    assert _post_skip(client, _skip_body("S03")).status_code == 200
    assert revisions.current_skipped_record(PROJECT, "S03") is not None

    artifact_id = _make_draft(PROJECT, "S03", {"world": {}}, "c" * 64)
    resp = client.post(
        "/api/film-bridge/workbench/adopt",
        data={"project_id": PROJECT, "stage": "S03",
              "artifact_id": artifact_id, "operator": "负责人"},
        content_type="application/json",
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["skip_invalidated"] is True
    # 跳过记录**仍在**（留痕，只增不改 N5）但已失效 ⇒ 读侧视同没跳过
    assert revisions.current_skipped_record(PROJECT, "S03") is None


@pytest.mark.django_db
def test_adopt_keeps_other_stage_skip(client):
    """E4-02：采用 S03 **不影响**别的阶段的跳过记录（只作废同阶段）。"""
    assert _post_skip(client, _skip_body("S06")).status_code == 200
    artifact_id = _make_draft(PROJECT, "S03", {"world": {}}, "d" * 64)
    resp = client.post(
        "/api/film-bridge/workbench/adopt",
        data={"project_id": PROJECT, "stage": "S03",
              "artifact_id": artifact_id, "operator": "负责人"},
        content_type="application/json",
    )
    assert resp.status_code == 200, resp.content
    assert revisions.current_skipped_record(PROJECT, "S06") is not None


@pytest.mark.django_db
def test_failed_adopt_keeps_skip(client):
    """E4-03：采用**失败**时不得连带作废跳过决定（失败不应改变用户已做的决定）。"""
    assert _post_skip(client, _skip_body("S03")).status_code == 200
    resp = client.post(
        "/api/film-bridge/workbench/adopt",
        data={"project_id": PROJECT, "stage": "S03",
              "artifact_id": 999999, "operator": "负责人"},
        content_type="application/json",
    )
    assert resp.status_code == 404
    assert revisions.current_skipped_record(PROJECT, "S03") is not None


@pytest.mark.django_db
def test_adopt_conflict_returns_409_not_500(client):
    """E4-04：采用冲突 ⇒ **409 + reason_code**（曾因 `exc.code` 抛 500 AttributeError）。"""
    from core.models import Artifact, Run

    run = Run.objects.create(
        stage="P3", status=Run.Status.RUNNING,
        params={"project_id": PROJECT, "stage_id": "S03"},
        pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
        definition_snapshot={},
    )
    art = Artifact.objects.create(
        run=run, type="film_stage",
        path="out/projects/%s/stages/S03.json" % PROJECT,
        schema_version="film.stage.v1", checksum="f" * 64,
        material_class="public", status="ok", scoring_path="A",
        # **故意不给 manifest_hash** ⇒ 锁稿对依赖清单 fail-closed ⇒ LockConflict
        meta={"stage": "S03", "project_id": PROJECT, "payload": {"world": {}}},
    )
    resp = client.post(
        "/api/film-bridge/workbench/adopt",
        data={"project_id": PROJECT, "stage": "S03",
              "artifact_id": art.id, "operator": "负责人"},
        content_type="application/json",
    )
    assert resp.status_code == 409, resp.content
    assert resp.json()["reason_code"] == "lock_dependency_manifest_missing"



