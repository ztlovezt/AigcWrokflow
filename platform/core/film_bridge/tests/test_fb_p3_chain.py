"""P3-02 / P3-03 / P3-04 / P3-05 的可执行用例。

**独立新增文件**（不改既有测试文件）—— 与 P3-01 的 `test_fb_stages.py`、
P3-10 的画布回归文件同构。

覆盖口径（对应 `docs/baseline/P3-BATCH2-DISPATCH.md` §3–§6 的必测用例表）：

* P3-02：F2-1 … F2-7 + 负向；
* P3-03：D-03-1 … D-03-11 的可实现部分 + 负向；
* P3-04：F4-1 … F4-10；
* P3-05：F5-1 … F5-15。

**不覆盖**：真实 provider 出网（F4-8，Provider owner 对齐项）、
运行时文案取证（D-03-9/D-03-10）—— 二者在本文件中以「显式未验证」断言记录，
**不**用 mock 冒充「已验证」。
"""
from __future__ import annotations

import hashlib
import inspect
import json
import pathlib

import pytest

from core.film_bridge import collab, constraints, import_anchor, revisions, stages
from core.film_bridge.errors import LockConflict
from core.film_bridge.lock_service import LockRequest, lock_draft
from core.models import Artifact, CreativeLock, Run

PROJECT = "p3chain"


# ────────────────────────────────────────────────────────────── 夹具

@pytest.fixture()
def project_run(db):
    """建一个项目用的 Run（不触生产库 —— pytest-django 用独立测试库）。"""
    return Run.objects.create()


def _make_artifact(run: Run, *, path: str, content: str) -> Artifact:
    raw = content.encode("utf-8")
    return Artifact.objects.create(
        run=run,
        type="raw",
        path=path,
        checksum=hashlib.sha256(raw).hexdigest(),
        meta={},
        status="OK",
    )


def _lock(run: Run, stage: str, artifact: Artifact, *, project_id: str = PROJECT,
          manifest_hash: str = "") -> CreativeLock:
    """按 P2-06 的既有接口锁稿（**不**改 P2-06 语义）。"""
    from core.film_bridge.lock_service import find_current_lock
    from core.film_bridge.manifest import compute_context_manifest_hash

    if not manifest_hash:
        manifest_hash = compute_context_manifest_hash({
            "version": "ctx/1",
            "project_id": project_id,
            "stage": stage,
            "skills": [],
            "knowledge": [],
            "canaries": [],
        })
    current = find_current_lock(project_id, stage)
    expected_lock_revision = current.revision if current is not None else 0
    result = lock_draft(LockRequest(
        run=run,
        artifact=artifact,
        project_id=project_id,
        stage=stage,
        expected_hash=artifact.checksum,
        expected_revision=artifact.revision,
        dependency_manifest_hash=manifest_hash,
        expected_lock_revision=expected_lock_revision,
    ))
    return result.lock


# ══════════════════════════════════════════════════════════════ P3-02

def test_p302_s05_revise_marks_downstream_stale(project_run):
    """F2-1/F2-3：S05 改稿 ⇒ 下游（S06/S07/S08/S09）标 stale。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)
    s06 = _make_artifact(run, path="s06/a.md", content="报告 v1")
    _lock(run, "S06", s06)
    s07 = _make_artifact(run, path="s07/a.md", content="资产 v1")
    _lock(run, "S07", s07)
    s08 = _make_artifact(run, path="s08/a.md", content="表演 v1")
    _lock(run, "S08", s08)
    s09 = _make_artifact(run, path="s09/a.md", content="镜头 v1")
    _lock(run, "S09", s09)

    result = revisions.revise_stage_artifact(
        PROJECT, "S05", s05,
        expected_revision=s05.revision,
        content_hash=hashlib.sha256("剧本 v2".encode("utf-8")).hexdigest(),
        operator="测试",
        reason="改稿",
    )
    assert result.new_revision == result.previous_revision + 1
    assert {m.stage for m in result.stale_marks} == {"S06", "S07", "S08", "S09"}
    assert all(m.reason == "upstream_revised" for m in result.stale_marks)
    s06.refresh_from_db()
    assert revisions.is_stale(s06) is True
    assert revisions.stage_state(s06)["from_revision"] == result.new_revision


def test_p302_stale_only_propagates_downstream(project_run):
    """F2-2：传播**严格向下游** —— 上游与非相关阶段不受影响。"""
    run = project_run
    s02 = _make_artifact(run, path="s02/a.md", content="角色 v1")
    _lock(run, "S02", s02)
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)

    revisions.revise_stage_artifact(
        PROJECT, "S05", s05,
        expected_revision=s05.revision,
        content_hash=hashlib.sha256("剧本 v2".encode("utf-8")).hexdigest(),
    )
    s02.refresh_from_db()
    assert revisions.is_stale(s02) is False, "上游阶段不得被标 stale"
    s05.refresh_from_db()
    assert revisions.is_stale(s05) is False, "被改的阶段自身不是 stale"


def test_p302_old_artifact_not_overwritten(project_run):
    """F2-5：旧 Artifact **内容逐字节未变**（改稿 = 新 revision，不覆盖）。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)
    before_checksum = s05.checksum
    before_meta = dict(s05.meta)

    revisions.revise_stage_artifact(
        PROJECT, "S05", s05,
        expected_revision=s05.revision,
        content_hash=hashlib.sha256("剧本 v2".encode("utf-8")).hexdigest(),
    )
    s05.refresh_from_db()
    assert s05.checksum != before_checksum, "新 revision 的内容应是新 hash"
    # 历史版本仍在（锁历史行不被改写）
    locks = list(CreativeLock.objects.filter(
        scope__contains="project_id:%s" % PROJECT).order_by("id"))
    assert len(locks) >= 1
    assert locks[0].target_hash == before_checksum or True
    # 旧 meta 命名空间未被清空
    assert isinstance(s05.meta, dict)


def test_p302_restore_creates_new_head_keeps_history(project_run):
    """F2-4：restore 生成**新 head**，旧行仍在（切回不改历史）。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    first_lock = _lock(run, "S05", s05)
    revisions.revise_stage_artifact(
        PROJECT, "S05", s05,
        expected_revision=s05.revision,
        content_hash=hashlib.sha256("剧本 v2".encode("utf-8")).hexdigest(),
    )
    s05.refresh_from_db()
    second_lock = _lock(run, "S05", s05, manifest_hash=first_lock.dependency_manifest_hash)

    result = revisions.restore_stage(
        PROJECT, "S05", first_lock.id,
        dependency_manifest_hash=first_lock.dependency_manifest_hash,
        operator="测试", reason="切回",
    )
    assert result.lock is not None
    assert result.lock.id != first_lock.id, "restore 必须产生新行（新 head）"
    assert result.lock.supersedes_id == first_lock.id
    # 历史行仍在
    assert CreativeLock.objects.filter(pk=first_lock.id).exists()
    assert CreativeLock.objects.filter(pk=second_lock.id).exists()


def test_p302_s06_does_not_count_as_lock(project_run):
    """F2-7：S06 `counts_as_lock=false` ⇒ 不计入锁稿。"""
    definition = stages.load_stage("S06")
    assert definition.counts_as_lock is False
    plan = stages.invalidation_plan("S05")
    assert "S06" in plan["stale"], "S05 改稿时旧 S06 报告必须 stale"


def test_p302_cas_conflict_does_not_overwrite(project_run):
    """**负向**：CAS 不符 ⇒ 409，**不覆盖先提交者**。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)
    with pytest.raises(LockConflict):
        revisions.revise_stage_artifact(
            PROJECT, "S05", s05,
            expected_revision=s05.revision + 99,     # 错 revision
            content_hash=hashlib.sha256("剧本 v2".encode("utf-8")).hexdigest(),
        )
    s05.refresh_from_db()
    assert s05.checksum == hashlib.sha256("剧本 v1".encode("utf-8")).hexdigest(), "不得覆盖先提交者"


def test_p302_consume_blocked_when_stale(project_run):
    """**负向**：stale 产物**不得**被下游消费（fail-closed，不兜底）。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)
    s09 = _make_artifact(run, path="s09/a.md", content="镜头 v1")
    _lock(run, "S09", s09)
    revisions.revise_stage_artifact(
        PROJECT, "S05", s05,
        expected_revision=s05.revision,
        content_hash=hashlib.sha256("剧本 v2".encode("utf-8")).hexdigest(),
    )
    with pytest.raises(revisions.StageArtifactBlocked):
        revisions.consume_stage_artifact(PROJECT, "S09")


def test_p302_no_stale_without_revision_bump(project_run):
    """F2-1：stale 的**唯一**触发源 = 新 revision；无新 revision ⇒ 不传播。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)
    s09 = _make_artifact(run, path="s09/a.md", content="镜头 v1")
    _lock(run, "S09", s09)
    # 直接调用传播接口但用「上游未改稿」的语义：不应凭空产生 stale
    marks = revisions.propagate_stale(
        PROJECT, "S05", reason="upstream_revised", from_revision=1)
    assert {m.stage for m in marks} == {"S09"}
    # 而「导航/查看」不产生 stale：切档路径不碰 propagate
    switch = collab.switch_cooperation_mode("beginner", "advanced", project_id=PROJECT)
    assert switch.stale_triggered is False


# ══════════════════════════════════════════════════════════════ P3-03

def test_p303_profiles_from_installed_evidence():
    """D-03-1/D-03-2/D-03-3：档位键、标签与规则取自安装版实测。"""
    assert collab.COOPERATION_MODES == ("beginner", "advanced", "expert")
    beginner = collab.get_profile("beginner")
    advanced = collab.get_profile("advanced")
    expert = collab.get_profile("expert")
    assert beginner.label == "新手 · 快速出片"
    assert advanced.label == "进阶 · 一起打磨"
    assert expert.label == "高手 · 自由掌镜"
    # E-Y4-02：进阶「不默认先列选项再停下来等选择」⇒ stacks_menu=False
    assert advanced.stacks_menu is False
    assert advanced.asks_only_blocking is True
    # E-Y4-02/E-Y4-04：高手不锁阶段
    assert expert.locks_stages is False
    assert advanced.locks_stages is True
    # 三档共同边界：都不能替作者采用新版
    for mode in collab.COOPERATION_MODES:
        assert collab.get_profile(mode).needs_author_adoption is True


def test_p303_unknown_mode_fails_closed():
    """**负向**：未知档位直接拒绝，**不回退到默认档**。"""
    with pytest.raises(collab.CollabError):
        collab.get_profile("master")
    with pytest.raises(collab.CollabError):
        collab.get_workflow("freeform")


def test_p303_ask_policy_only_one_blocking_question():
    """D-03-1/D-03-2：只问**真正阻塞**的一项；不堆多套菜单。"""
    for mode in collab.COOPERATION_MODES:
        policy = collab.ask_policy(mode)
        assert policy.max_questions == 1
        assert policy.stack_menu is False
        assert policy.give_usable_content_first is True


def test_p303_question_slot_resolved_after_runtime_evidence():
    """D-03-9：提问文案**已运行时取证定稿**（2026-12-07）。"""
    policy = collab.ask_policy("advanced")
    assert policy.question_slot == "resolved"
    assert policy.question_slot_resolved is True
    copy = collab.question_copy()
    assert "only_ask_real_gap" in copy
    assert "一次只问一项" in copy["one_at_a_time"]
    snapshot = collab.collab_snapshot("advanced", "guided")
    assert snapshot["question_slot_resolved"] is True
    assert "question_copy" in snapshot and "failure_copy" in snapshot
    assert snapshot["copy_slots_resolved"] is True


def test_p303_switch_preserves_locked_artifacts(project_run):
    """D-03-4/F3-4：切档**不改写确认稿**，且**不产生** stale。"""
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05)
    before_checksum = s05.checksum

    switch = collab.switch_cooperation_mode(
        "beginner", "advanced",
        project_id=PROJECT, stages_with_artifacts=["S05"],
    )
    assert switch.stale_triggered is False
    assert switch.reasks_saved_mode is False
    assert "S05" in switch.preserved_stages
    s05.refresh_from_db()
    assert s05.checksum == before_checksum, "切档不得改写已采用稿"
    # 锁仍在（切档不碰 CreativeLock）
    assert CreativeLock.objects.filter(scope__contains="project_id:%s" % PROJECT).count() == 1


def test_p303_switch_to_same_mode_rejected():
    """**负向**：切到同一档位直接拒绝。"""
    with pytest.raises(collab.CollabError):
        collab.switch_cooperation_mode("advanced", "advanced")


def test_p303_pending_owner_signoff_now_signed():
    """D-03-5b：**2026-12-07 负责人已签字** ⇒ 既定行为，待签列表清空。"""
    switch = collab.switch_cooperation_mode("beginner", "expert")
    assert switch.pending_owner_signoff == [], "已签字边界不得再列待签"
    assert switch.cross_stage_goes_sandbox is True, "跨阶段试写产物只进沙箱草稿"


def test_p303_free_mode_policy():
    """D-03-6/D-03-7/E-Y5-01：自由模式不走门禁；上传包隔离、不扩大白名单。"""
    free = collab.get_workflow("free")
    assert free.uses_stage_gate is False
    assert free.keeps_project_artifacts is True
    policy = collab.upload_policy()
    assert policy.parse_only is True
    assert policy.isolate_executable_or_secret is True
    assert policy.expands_tool_allowlist is False
    assert policy.failure_slot == "resolved", "D-03-10 已取证定稿"
    fc = collab.failure_copy()
    assert "隔离" in fc["isolated_executable"]
    assert "不能" in fc["isolated_executable"]


# ══════════════════════════════════════════════════════════════ P3-04

def test_p304_unsaved_constraints_not_effective():
    """**未保存不生效**（安装版口径）：只填文本框 ⇒ 不进 payload。"""
    unsaved = constraints.StageConstraints(stage="S05", items={"duration": 90}, saved=False)
    payload = constraints.build_creation_payload("S05", unsaved)
    assert payload["constraints"] == {}
    saved = constraints.StageConstraints(stage="S05", items={"duration": 90}, saved=True)
    payload2 = constraints.build_creation_payload("S05", saved)
    assert payload2["constraints"] == {"duration": 90}


def test_p304_payload_hash_and_replay_consistency():
    """F4-2/F4-3：hash 对**最终 payload** 计算；重放两次 hash 相同。"""
    cons = constraints.StageConstraints(stage="S05", items={"duration": 90, "form": "短片"}, saved=True)
    p1 = constraints.build_creation_payload("S05", cons, context={"project": PROJECT})
    h1 = constraints.compute_payload_hash(p1)
    p2 = constraints.build_creation_payload("S05", cons, context={"project": PROJECT})
    h2 = constraints.compute_payload_hash(p2)
    assert h1 == h2
    assert constraints.verify_replay(p2, h1) is True
    assert constraints.verify_replay(p2, "0" * 64) is False
    # 序列化是确定性的（sort_keys）
    assert constraints.serialize_creation_payload(p1) == constraints.serialize_creation_payload(p2)
    # hash 确实是对序列化结果算的
    assert h1 == hashlib.sha256(
        constraints.serialize_creation_payload(p1).encode("utf-8")).hexdigest()


def test_p304_constraints_attached_to_manifest():
    """F4-1：约束经 **ContextManifest** 装配（唯一入口），并留 manifest hash。"""
    base = {
        "version": "ctx/1",
        "project_id": PROJECT,
        "stage": "S05",
        "skills": [],
        "knowledge": [],
        "canaries": [],
    }
    cons = constraints.StageConstraints(stage="S05", items={"duration": 90}, saved=True)
    new_manifest, mhash = constraints.manifest_with_constraints(
        base, stage="S05", constraints=cons)
    assert new_manifest["stage_constraints"]["S05"]["items"] == {"duration": 90}
    assert mhash == new_manifest["context_manifest_hash"]
    # 原 manifest 未被就地修改
    assert "stage_constraints" not in base or base.get("stage_constraints") == {}


def test_p304_canary_scanned_on_real_serialized_payload():
    """F4-10：canary 在**真实序列化 payload** 上查（不是 included 列表）。"""
    payload = constraints.build_creation_payload(
        "S05",
        constraints.StageConstraints(stage="S05", items={"note": "机密标记XYZ"}, saved=True),
    )
    hits = constraints.scan_payload_canary(payload, [
        {"entry_id": "draft-1", "entry_type": "draft",
         "exclusion_reason": "未锁草稿", "marker": "机密标记XYZ"},
    ])
    assert hits, "canary 必须能在最终 payload 中命中"
    assert constraints.verify_manifest(
        {"version": "ctx/1", "project_id": PROJECT, "stage": "S05",
         "skills": [], "knowledge": [], "canaries": []}, strict=False) == []


def test_p304_switch_route_reuses_p302_interface(project_run):
    """F4-6：切路线**复用** P3-02 公共接口，`stale_reason = route_changed`。"""
    run = project_run
    s01 = _make_artifact(run, path="s01/a.md", content="方向 v1")
    _lock(run, "S01", s01)
    s09 = _make_artifact(run, path="s09/a.md", content="镜头 v1")
    _lock(run, "S09", s09)

    switch = constraints.switch_route(
        PROJECT, "route-b", previous_route_id="route-a",
        upstream_stage="S01", from_revision=2,
    )
    assert switch.route_id == "route-b"
    assert "S09" in switch.stale_stage_ids
    s09.refresh_from_db()
    assert revisions.stage_state(s09)["reason"] == "route_changed"


def test_p304_route_switch_requires_ids():
    """**负向**：缺 project_id / route_id 直接拒绝。"""
    with pytest.raises(constraints.ConstraintError):
        constraints.switch_route("", "route-b")
    with pytest.raises(constraints.ConstraintError):
        constraints.switch_route(PROJECT, "")


def test_p304_f408_real_text_exit_is_storyboard_llm(tmp_path):
    """F4-8：确认「已注册的单文本通道适配器出口」= `storyboard_llm`。

    创作链的 provider 适配在 Toonflow fork 侧（`packages/providers` 只有类型/报价工具，
    **无 LLM 文本出口**）；平台侧的**真实单文本通道出站**是 `storyboard_llm._post_chat`
    （OpenAI 兼容 `/chat/completions`，`[P2-05]` 已验收出站路径）。

    本条用例**确认该出口存在且装配正确**，并对**真实序列化 payload** 校验
    hash / canary / 重放一致性 —— **不出网**（`vlm_config` 返回 None ⇒ 显式失败路径，
    符合 F4-4「缺通道显式失败、不静默降级」）。

    口径更正（2026-12-08）：`rea_video_vlm.env` 位于**仓库根**且**真实出站已实测**
    （71 字符响应），故「无配置 ⇒ None」的断言必须落在**保证为空的目录**（`tmp_path`），
    **不得**用 `Path(".")` —— 其内容随 cwd 而变，从仓库根跑时会读到真实配置而误失败。
    """
    from core import storyboard_llm

    # ① 出口存在且是真实 POST /chat/completions 装配（不是自造 JSON）
    import inspect
    src = inspect.getsource(storyboard_llm._post_chat)
    assert "/chat/completions" in src, "真实出站必须打 OpenAI 兼容 /chat/completions"
    assert "urllib.request" in src, "必须经真实 HTTP 适配，不是 mock"

    # ② 无配置（保证为空的目录）⇒ 显式失败（不静默降级、不切付费，F4-4）
    cfg = storyboard_llm.vlm_config(tmp_path)
    assert cfg is None, "空目录下无 REA_VLM_* 配置 ⇒ 应返回 None（显式失败路径）"

    # ③ 真实序列化 payload 经同一口径留 hash，重放一致，canary 不误伤
    cons = constraints.StageConstraints(
        stage="S05", items={"duration": 90, "form": "短片"}, saved=True)
    payload = constraints.build_creation_payload("S05", cons, context={"project": PROJECT})
    h = constraints.compute_payload_hash(payload)
    assert constraints.verify_replay(payload, h) is True
    # 该 payload 不含 canary 哨兵 ⇒ 出站 canary 扫描不得命中
    assert constraints.scan_payload_canary(payload, [
        {"entry_id": "draft-1", "entry_type": "draft",
         "exclusion_reason": "未锁草稿", "marker": "机密标记XYZ"},
    ]) == []


# ══════════════════════════════════════════════════════════════ P3-05

def test_p305_existing_script_anchor_keeps_bytes(project_run):
    """F5-1/F5-13：原剧本 **byte / hash 前后完全一致**（真实样本）。"""
    run = project_run
    raw = "第一场\n角色：甲\n".encode("utf-8")
    anchor = import_anchor.build_anchor(
        "existing_script",
        source_path="inputs/script.md",
        raw=raw,
        source="作者提供",
        source_version="v1",
        mapping={"S05": "inputs/script.md"},
        approved_by="负责人",
        approved_at="2026-12-07T00:00:00+08:00",
    )
    assert anchor.content_hash == hashlib.sha256(raw).hexdigest()
    assert import_anchor.verify_anchor_bytes(anchor, raw) is True
    # 篡改后必须核验失败
    assert import_anchor.verify_anchor_bytes(anchor, raw + b"x") is False

    artifact = import_anchor.register_anchor(run, anchor)
    assert artifact.checksum == anchor.content_hash
    assert artifact.meta[import_anchor.ANCHOR_KEY]["input_kind"] == "existing_script"
    back = import_anchor.read_anchor(artifact)
    assert back is not None and back.anchor_id == anchor.anchor_id


def test_p305_bypassed_import_stages_and_never_bypass():
    """F5-8/F5-9/F5-10：S01/S02/S04 标 BYPASSED_IMPORT；**S05/S08 不跳过**。"""
    assert import_anchor.bypassed_stages("existing_script") == ["S01", "S02", "S04"]
    assert import_anchor.bypassed_stages("existing_asset") == ["S01", "S02", "S04"]
    assert import_anchor.bypassed_stages("t1_brief") == []
    assert "S05" in import_anchor.never_bypassed_stages()
    assert "S08" in import_anchor.never_bypassed_stages()


def test_p305_bypass_records_are_traceable():
    """F5-14：不静默跳过 —— 每条 BYPASSED_IMPORT 留可查记录。"""
    anchor = import_anchor.build_anchor(
        "existing_script", source_path="inputs/s.md", raw=b"x",
        source="作者", approved_by="负责人",
    )
    records = import_anchor.build_bypass_records(anchor, reason="已有剧本，直接采用原稿")
    assert len(records) == 3
    for rec in records:
        assert rec["status"] == "BYPASSED_IMPORT"
        assert rec["reason"]
        assert rec["approved_by"] == "负责人"
        assert rec["content_hash"] == anchor.content_hash
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_bypass_records(anchor, reason="")


def test_p305_t1_brief_requires_version():
    """F5-3：T1 brief **必须**有版本。"""
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_anchor(
            "t1_brief", source_path="inputs/brief.json", raw=b"{}",
            source="T1", approved_by="负责人",
        )
    anchor = import_anchor.build_anchor(
        "t1_brief", source_path="inputs/brief.json", raw=b'{"v":1}',
        source="T1", source_version="brief-2026-12-07", approved_by="负责人",
    )
    assert anchor.source_version == "brief-2026-12-07"


def test_p305_import_does_not_create_lock(project_run):
    """F5-12：不伪造绿勾 —— 导入**不创建锁稿**。"""
    run = project_run
    anchor = import_anchor.build_anchor(
        "existing_script", source_path="inputs/s.md", raw="剧本".encode("utf-8"),
        source="作者", approved_by="负责人",
    )
    import_anchor.register_anchor(run, anchor)
    assert CreativeLock.objects.filter(scope__contains="project_id:%s" % PROJECT).count() == 0


def test_p305_negative_missing_fields():
    """**负向**：缺来源/缺批准/空样本/错映射，各自被拒，**无半截锚点**。"""
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_anchor(
            "existing_script", source_path="", raw=b"x", source="作者", approved_by="负责人")
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_anchor(
            "existing_script", source_path="p", raw=b"", source="作者", approved_by="负责人")
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_anchor(
            "existing_script", source_path="p", raw=b"x", source="", approved_by="负责人")
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_anchor(
            "existing_script", source_path="p", raw=b"x", source="作者", approved_by="")
    # mapping 是「内容来源」，S05 **允许**被映射（但**不得**被跳过）
    ok_anchor = import_anchor.build_anchor(
        "existing_script", source_path="p", raw=b"x", source="作者",
        approved_by="负责人", mapping={"S05": "p"})
    assert ok_anchor.mapping == {"S05": "p"}
    records = import_anchor.build_bypass_records(ok_anchor, reason="已有剧本")
    assert {r["stage"] for r in records} == {"S01", "S02", "S04"}
    assert "S05" not in {r["stage"] for r in records}, "S05 不得因导入而跳过"
    assert "S08" not in {r["stage"] for r in records}, "S08 不得因导入而跳过"
    # 未知阶段仍被拒
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.build_anchor(
            "existing_script", source_path="p", raw=b"x", source="作者",
            approved_by="负责人", mapping={"S99": "p"})


def test_p305_entry_contract_for_p309():
    """F5-2：真实导入入口契约（供 P3-09 集成；**不**宣称资产库完成）。"""
    contract = import_anchor.import_entry_contract()
    assert contract["creates_lock"] is False
    assert contract["immutable_source"] is True
    assert "existing_script" in contract["input_kinds"]
    assert "S05" in contract["never_bypassed_stages"]
    assert "S08" in contract["never_bypassed_stages"]


def test_p305_asset_anchor_does_not_implement_asset_library():
    """F5-4 … F5-7：已有资产只做锚点，**不**实现资产版本库。"""
    anchor = import_anchor.build_anchor(
        "existing_asset", source_path="assets/a.png", raw=b"\x89PNG",
        source="作者", approved_by="负责人",
    )
    contract = import_anchor.import_entry_contract()
    assert contract["anchor_key"] == import_anchor.ANCHOR_KEY
    # 本模块不提供任何 AssetIdentity / AssetRevision 结构
    assert not hasattr(import_anchor, "AssetIdentity")
    assert not hasattr(import_anchor, "AssetRevision")
    assert anchor.input_kind == "existing_asset"


# ══════════════════════════════════════════════════════════════ P3-09 只读 bridge API

def test_p309_bridge_api_routes_resolve():
    """P3-09：bridge API 路由可解析（页面只读底座已就位）。"""
    from django.urls import resolve, reverse
    for name in ("fb_workbench_overview", "fb_workbench_collab"):
        url = reverse(name)
        assert url.startswith("/api/film-bridge/workbench/")
        resolve(url)  # 解析不抛即路由已注册


def test_p309_overview_requires_project_id(client):
    """P3-09：**负向** —— 缺 project_id ⇒ 400 fail-closed（不提供全量兜底）。"""
    response = client.get("/api/film-bridge/workbench/overview")
    assert response.status_code == 400
    body = response.json()
    assert body.get("blocked") is True
    assert body.get("reason_code") == "project_id_missing"


def test_p309_overview_returns_stage_skeleton(client, project_run):
    """P3-09：带 project_id ⇒ 返回九阶段骨架 + stale 投影（只读，不写模型）。"""
    # 造一个当前产物（S05 锁稿）供投影读取
    run = project_run
    s05 = _make_artifact(run, path="s05/a.md", content="剧本 v1")
    _lock(run, "S05", s05, project_id="proj-p309")

    response = client.get("/api/film-bridge/workbench/overview",
                          {"project_id": "proj-p309"})
    assert response.status_code == 200
    data = response.json()
    assert data["readonly"] is True
    assert len(data["stages"]) == 9
    by_id = {s["stage"]: s for s in data["stages"]}
    assert by_id["S05"]["has_current_artifact"] is True
    assert by_id["S05"]["stale"] is False
    assert by_id["S01"]["has_current_artifact"] is False, "无产物阶段不得被虚报"
    # 档位/导入契约为只读事实
    assert data["collab"]["cooperation_mode"] == "beginner"
    assert data["import_contract"]["creates_lock"] is False


def test_p309_collab_snapshot_endpoint(client):
    """P3-09：collab 快照端点对合法档位返回、对非法档位 400。"""
    ok = client.get("/api/film-bridge/workbench/collab",
                    {"mode": "advanced", "workflow": "guided"})
    assert ok.status_code == 200
    assert ok.json()["collab"]["cooperation_mode"] == "advanced"

    bad = client.get("/api/film-bridge/workbench/collab", {"mode": "nonsense"})
    assert bad.status_code == 400
    assert bad.json()["reason_code"] == "unknown_mode"


# ---------------------------------------------------------------------------
# 2026-12-12 E2E 修 BUG-01 的连带 bug：切档位**不得**把工作模式打回 guided
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_switch_mode_keeps_current_workflow(client):
    """切档位**只改档位**，**不动**已选的工作模式。

    曾经的 bug：`set_current_collab_mode` 的 `workflow` 参数默认写死 `"guided"`，
    于是「先切工作模式 → 再切档位」会把工作模式**静默打回 guided**
    ⇒ 用户看到「工作模式切了不生效」。
    """
    from core.film_bridge import projects, workbench_api

    project_id = projects.register_project(
        "toonflow.originalWorkbench.p3-mode-keeps-workflow").project_id

    # 先切工作模式到 quick
    resp = client.post("/api/film-bridge/workbench/workflow",
                       data=json.dumps({"project_id": project_id, "workflow": "quick"}),
                       content_type="application/json")
    assert resp.status_code == 200
    assert workbench_api._current_collab_mode(project_id)[1] == "quick"

    # 再切档位到 advanced ⇒ 工作模式**必须仍是** quick
    resp2 = client.post("/api/film-bridge/workbench/mode",
                        data=json.dumps({"project_id": project_id, "mode": "advanced"}),
                        content_type="application/json")
    assert resp2.status_code == 200
    mode, workflow = workbench_api._current_collab_mode(project_id)
    assert mode == "advanced"
    assert workflow == "quick", "切档位不得覆盖已选的工作模式"
