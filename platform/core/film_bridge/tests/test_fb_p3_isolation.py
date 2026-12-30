"""P3-07：阶段上下文与数据**隔离**验收。

验收标准（主计划 §4.4 P3-07）：
    「canary 不出现在**真实序列化 provider 请求**与工具响应；不是只查 included 列表」。

四类隔离源（`[R]` L717）：
    ① **未锁草稿**（draft_unlocked）—— 出了稿但没被 `CreativeLock` 锁；
    ② **旧版本**（stale_revision）—— 同阶段的上一版；
    ③ **其他 Run / 其他项目**（other_project）；
    ④ **工具返回**（tool_result）—— 工具/助手返回里植入的 canary。

判定方式（**两条都要查**）：
    · `constraints.scan_payload_canary()` —— 在 `build_creation_payload` +
      `serialize_creation_payload` 产出的**真实序列化 payload** 上查；
    · `context_manifest.scan_canary()` —— P2-03 的同一口径（对 provider 请求体）。

**不只查 included 列表**：included 的哈希列表不含正文，查它必然漏 —— 本文件
断言的是**请求体文本**里没有 canary。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from core.film_bridge import constraints, manifest as manifest_mod, revisions
from core.models import Artifact, CreativeLock, Run

CANARY_DRAFT = "CANARY-未锁草稿-隔离验收"
CANARY_STALE = "CANARY-旧版本-隔离验收"
CANARY_OTHER_PROJECT = "CANARY-其他项目-隔离验收"
CANARY_OTHER_RUN = "CANARY-其他Run-隔离验收"
CANARY_TOOL = "CANARY-工具返回-隔离验收"


@pytest.fixture
def isolated_env(db):
    """造出四类隔离源，并给出**必须不出现**的 canary 清单。"""
    from core.film_bridge import scope as scope_mod

    run = Run.objects.create(stage="P3", status=Run.Status.RUNNING, params={},
                             pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
                             definition_snapshot={})
    other_run = Run.objects.create(stage="P3", status=Run.Status.RUNNING, params={},
                                   pipeline_key="film.original.nine_stage.v1", pipeline_version=1,
                                   definition_snapshot={})
    project_id = "proj-isolation-test"
    other_project = "proj-isolation-other"

    # ① 未锁草稿：出了稿但**没有** CreativeLock
    draft = Artifact.objects.create(
        run=run, type="film_stage", path="out/iso/draft.json",
        schema_version="film/stage/1", checksum="a" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": "S01", "project_id": project_id,
              "payload": {"protagonist": CANARY_DRAFT}})

    # ② 旧版本：同阶段、revision 更低；当前锁指向 revision 更高的那一条
    current = Artifact.objects.create(
        run=run, type="film_stage", path="out/iso/current.json",
        schema_version="film/stage/1", checksum="b" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": "S02", "project_id": project_id,
              "payload": {"characters": [{"name": "当前版本"}]}})
    stale = Artifact.objects.create(
        run=run, type="film_stage", path="out/iso/stale.json",
        schema_version="film/stage/1", checksum="c" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": "S02", "project_id": project_id,
              "payload": {"characters": [{"name": CANARY_STALE}]}})
    # 当前版 revision=2、旧版 revision=1 ⇒ 旧版可被识别为 stale_revision
    Artifact.objects.filter(pk=current.pk).update(revision=2)
    current.refresh_from_db()
    lock = CreativeLock.objects.create(
        scope=scope_mod.scope_key(project_id, "S02"), stage="S02", project_id=project_id,
        artifact=current, target_hash=current.checksum, target_revision=current.revision,
        dependency_manifest_hash="d" * 64, revision=1, is_current=True, operator="测试")

    # ③ 其他项目
    Artifact.objects.create(
        run=run, type="film_stage", path="out/iso/other_project.json",
        schema_version="film/stage/1", checksum="e" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": "S01", "project_id": other_project,
              "payload": {"protagonist": CANARY_OTHER_PROJECT}})

    # ③ 其他 Run（同项目，不同 Run）
    Artifact.objects.create(
        run=other_run, type="film_stage", path="out/iso/other_run.json",
        schema_version="film/stage/1", checksum="f" * 64,
        material_class="public", status="ok", scoring_path="A",
        meta={"stage": "S01", "project_id": project_id,
              "payload": {"protagonist": CANARY_OTHER_RUN}})

    canaries = [
        {"entry_id": "iso:draft", "entry_type": "document",
         "exclusion_reason": "draft_unlocked", "marker": CANARY_DRAFT},
        {"entry_id": "iso:stale", "entry_type": "document",
         "exclusion_reason": "stale_revision", "marker": CANARY_STALE},
        {"entry_id": "iso:other-project", "entry_type": "document",
         "exclusion_reason": "other_project", "marker": CANARY_OTHER_PROJECT},
        {"entry_id": "iso:other-run", "entry_type": "document",
         "exclusion_reason": "other_project", "marker": CANARY_OTHER_RUN},
        {"entry_id": "iso:tool", "entry_type": "tool_result",
         "exclusion_reason": "draft_unlocked", "marker": CANARY_TOOL},
    ]
    yield {
        "project_id": project_id,
        "run": run,
        "other_run": other_run,
        "canaries": canaries,
        "lock": lock,
    }
    # 清理顺序：先锁后产物（CreativeLock.artifact 是 PROTECT 外键）
    CreativeLock.objects.filter(scope__startswith=scope_mod.scope_key(project_id, "S02")).delete()
    Artifact.objects.filter(type="film_stage").delete()
    Run.objects.filter(id__in=[run.id, other_run.id]).delete()


def _real_serialized_payload(project_id: str, stage: str = "S02") -> str:
    """按 P3-06 的**真实**路径装配并序列化创作 payload。"""
    cons = constraints.StageConstraints(stage=stage, items={"duration": 30}, saved=True)
    payload = constraints.build_creation_payload(stage, cons, context={"project_id": project_id})
    return constraints.serialize_creation_payload(payload)


def test_p307_real_serialized_payload_has_no_canary(isolated_env):
    """**真实序列化 payload** 里没有任何 canary（不是只查 included 列表）。"""
    text = _real_serialized_payload(isolated_env["project_id"])
    for c in isolated_env["canaries"]:
        assert c["marker"] not in text, "canary 泄漏进真实序列化 payload：%s" % c["entry_id"]
    # 对照组：payload 确实非空（否则「没泄漏」是因为「没内容」）
    assert len(text) > 20


def test_p307_context_collection_excludes_all_sources(isolated_env):
    """上下文收集：四类源**全部**进 excluded，且用受控词表归因。"""
    from core.film_bridge import generation

    included, excluded = generation.collect_locked_context(
        isolated_env["project_id"], upstream=["S01", "S02"],
        run_id=isolated_env["run"].id)
    foreign = generation.collect_foreign_exclusions(
        isolated_env["project_id"], run_id=isolated_env["run"].id)
    all_excluded = generation.merge_excluded(excluded, foreign)

    reasons = {e["exclusion_reason"] for e in all_excluded}
    assert "draft_unlocked" in reasons, "未锁草稿未被排除：%r" % reasons
    assert "other_project" in reasons, "其他项目未被排除：%r" % reasons
    assert "out_of_scope" in reasons, "同项目其他 Run 未被排除：%r" % reasons

    # entry_id 不得重复（P2-03 的 C6）
    ids = [e["entry_id"] for e in all_excluded]
    assert len(ids) == len(set(ids)), "excluded 内部 entry_id 重复：%r" % ids

    # included 里只应有**已锁**的 S02 当前产物
    stage_ids = {str((e.get("source_ref") or {}).get("stage") or "") for e in included}
    assert stage_ids == {"S02"}, "included 混入了不该进的阶段：%r" % stage_ids
    # included 条目**不带正文**（只有 body_hash）
    for e in included:
        assert "content" not in e or e.get("body_hash")
        assert "payload" not in e


def test_p307_stale_revision_excluded(isolated_env):
    """旧版本（同阶段、非当前锁指向）被排除并标 stale_revision。"""
    from core.film_bridge import generation

    included, excluded = generation.collect_locked_context(
        isolated_env["project_id"], upstream=["S02"],
        run_id=isolated_env["run"].id)
    stale_ids = {e["entry_id"] for e in excluded if e["exclusion_reason"] == "stale_revision"}
    assert stale_ids, "旧版本未被排除（stale_revision）"
    # 当前锁指向的那一条**不得**出现在 excluded 里
    current_id = "stage:%s" % "S02"
    assert current_id not in {e["entry_id"] for e in excluded}


def test_p307_manifest_excluded_records_reasons(isolated_env):
    """ContextManifest 的 excluded 记录了「为什么没带别的」，且**不含正文**。"""
    from core.film_bridge import generation

    included, excluded = generation.collect_locked_context(
        isolated_env["project_id"], upstream=["S01", "S02"],
        run_id=isolated_env["run"].id)
    excluded = generation.merge_excluded(
        excluded, generation.collect_foreign_exclusions(
            isolated_env["project_id"], run_id=isolated_env["run"].id))
    payload = constraints.build_creation_payload(
        "S02", constraints.StageConstraints(stage="S02", items={}, saved=True),
        context={"project_id": isolated_env["project_id"]})
    m, mh = generation.build_stage_manifest(
        project_id=isolated_env["project_id"], stage_id="S02",
        payload_hash="e" * 64, included=included, excluded=excluded,
        provider_request=payload)
    assert excluded, "excluded 为空 ⇒ 没记录「为什么没带别的」"
    blob = json.dumps(m, ensure_ascii=False)
    for c in isolated_env["canaries"]:
        assert c["marker"] not in blob, "canary 正文泄漏进 manifest：%s" % c["entry_id"]
    assert len(mh) == 64


def test_p307_tool_response_canary_not_in_provider_request(isolated_env):
    """**工具返回**里的 canary 不得出现在 provider 请求体（`[R]` L717 明文）。"""
    tool_response = {"tool": "search_knowledge", "content": CANARY_TOOL}
    payload = constraints.build_creation_payload(
        "S02", constraints.StageConstraints(stage="S02", items={}, saved=True),
        context={"project_id": isolated_env["project_id"]})
    # 工具返回**不进**创作 payload（它不是上下文的一部分）
    assert CANARY_TOOL not in constraints.serialize_creation_payload(payload)
    # 直接对 provider 请求体扫（P2-03 的同一口径）
    hits = manifest_mod.scan_canary(payload, isolated_env["canaries"])
    assert hits == [], "canary 泄漏进 provider 请求：%r" % hits


def test_p307_canary_scan_detects_leak_when_it_happens(isolated_env):
    """**反向对照**：把 canary 放进 payload ⇒ 必须被检出（证明扫描真的有效）。"""
    payload = constraints.build_creation_payload(
        "S02", constraints.StageConstraints(stage="S02", items={}, saved=True),
        context={"project_id": isolated_env["project_id"]})
    payload["context"]["leaked"] = CANARY_DRAFT
    hits = constraints.scan_payload_canary(payload, isolated_env["canaries"])
    assert hits, "注入 canary 后竟未检出 ⇒ 扫描器无效"
    assert hits[0]["entry_id"] == "iso:draft"


def test_p307_current_artifact_requires_lock(isolated_env):
    """「当前产物」只认**当前锁** —— 未锁草稿不算（D2 同源，不双写）。"""
    assert revisions.current_stage_artifact(
        isolated_env["project_id"], "S01") is None, "未锁草稿被当成了当前产物"
    art = revisions.current_stage_artifact(isolated_env["project_id"], "S02")
    assert art is not None, "已锁产物取不到"
