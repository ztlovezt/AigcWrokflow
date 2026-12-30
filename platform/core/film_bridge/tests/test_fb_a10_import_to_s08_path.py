"""A10 · 导入路径走到 **S08/S09**（产品口径：作者已有完整剧本，只想做表演/镜头）。

**A1 落地后查出的真缺口**（实测）：导入把 **S02** 标成 `BYPASSED_IMPORT` ⇒
S02 没有 `characters[]` ⇒ **S07** 的必填输入 `character_list` 为空 ⇒ **S07 被拦**
⇒ 导入路径只能到 **S05**，到不了 S08/S09。

**根因**：提示词里的上游正文只来自 **ContextManifest 的锁稿链**
（`collect_locked_context` 只收 `CreativeLock`）⇒ 导入材料（**没有锁**，F5-12
不伪造绿勾）拿不到原文 ⇒ **S02/S04 无法从作者原文产出**。

**修法**（不改契约 F5-8「S01/S02/S04 必须是真实跳过」）：
① 导入原文升为**项目级事实来源** ⇒ **每个**阶段的提示词都能看到它
   （`revisions.project_import_materials` ＋ `_stage_context` 合并）；
② **S02 按需出稿** ⇒ 作者点「出稿」即正常阶段生成（**不是**「出稿后覆盖」，
   不违反 F5-8）⇒ 产出真正的角色圣经 ⇒ `character_list` 非空；
③ **出网前 fail-fast**：导入路径下 `character_list` 为空 ⇒ 立刻提示
   「先为 S02 出稿并采用锁稿」⇒ **不白烧一次额度**。

用例编号：FB-A10-01 ~ FB-A10-08。
"""
from __future__ import annotations

import json

import pytest

from core.models import Run
from core.film_bridge import import_anchor, revisions

pytestmark = pytest.mark.django_db


SCRIPT = (
    "第一场 夜 内 窑口\n\n"
    "老陈蹲在窑口边，用铁钎拨了拨灰。\n"
    "老陈：（低声）窑口的火还没熄。\n\n"
    "小夏站在门口，没有回头。\n"
    "小夏：你走吧，别回头。\n\n"
    "第二场 夜 外 土路\n\n"
    "小夏快步走在土路��，老陈从后面追出来。\n"
    "老陈：小夏。\n"
    "小夏停下，没有转身。\n"
)


@pytest.fixture()
def project_run(db):
    return Run.objects.create()


def _import(project_id, run, text=SCRIPT):
    anchor = import_anchor.build_anchor(
        "existing_script",
        source_path="inputs/a10-script.md",
        raw=text.encode("utf-8"),
        source="作者提供",
        source_version="v1",
        mapping={"S05": "inputs/a10-script.md"},
        approved_by="负责人",
        approved_at="2026-12-13T23:00:00+08:00",
    )
    records = import_anchor.build_bypass_records(anchor, reason="已有剧本，直接采用原稿")
    import_anchor.register_anchor(run, anchor)
    import_anchor.persist_bypass_records(
        run=run, project_id=project_id, anchor=anchor,
        records=records, imported_text=text)
    return anchor


# ---------------------------------------------------------------------------
# ① 项目级导入材料：按**批次**归并，同一份原文只出现一次
# ---------------------------------------------------------------------------
def test_fb_a10_01_project_materials_grouped_by_batch(project_run):
    """FB-A10-01：项目级导入材料按 `anchor_id` 归并（一份原文 = 一批）。"""
    pid = "proj-a10-01"
    _import(pid, project_run)
    mats = revisions.project_import_materials(pid)
    assert len(mats) == 1, "S01/S02/S04 共用同一份原文 ⇒ 只应有一个批次"
    batch = list(mats.values())[0]
    assert batch["text"] == SCRIPT
    assert set(batch["stages"]) == {"S01", "S02", "S04"}
    assert batch["source_path"] == "inputs/a10-script.md"


def test_fb_a10_02_no_import_no_materials(project_run):
    """FB-A10-02：没有导入 ⇒ 没有项目级材料（提示词不变 ⇒ 逐字不变）。"""
    assert revisions.project_import_materials("proj-a10-02") == {}


# ---------------------------------------------------------------------------
# ③ **每个**阶段都能拿到导入原文（不只被 bypass 的那个阶段）
# ---------------------------------------------------------------------------
def test_fb_a10_03_every_stage_sees_imported_material(project_run):
    """FB-A10-03：导入原文对**每个**阶段可见（S02/S04 靠它产出）。"""
    from core.film_bridge import generation

    pid = "proj-a10-03"
    _import(pid, project_run)
    for stage_id in ("S01", "S02", "S04", "S05", "S07", "S08"):
        ctx = generation._stage_context(
            stage_id, brief="b", project_id=pid, route_id="vertical-fast",
            target_duration_sec=180, aspect_ratio="16:9",
            upstream_payloads={}, scene_budgets=[], max_line_duration_sec=8.0,
            manifest_hash="h", s05_hash_before="x")
        mats = ctx.get("imported_materials") or {}
        assert mats, "阶段 %s 拿不到导入材料 ⇒ S02/S04 无法从作者原文产出" % stage_id
        text = list(mats.values())[0]["text"]
        assert "窑口的火还没熄" in text
        # 且提示词里真的出现了
        block = generation._imported_material_block(mats)
        assert "窑口的火还没熄" in block
        assert "作者导入的原始材料" in block


# ---------------------------------------------------------------------------
# ④ S02 能**从导入原文**生成角色圣经（不再只能空壳 bypass）
# ---------------------------------------------------------------------------
def test_fb_a10_04_s02_can_generate_from_import(project_run, monkeypatch):
    """FB-A10-04：S02 的上游（S01）被导入代替时，**S02 自己仍能出稿**，
    且提示词带作者原文 ⇒ 产出的角色圣经是**作者那本戏**的。"""
    from core import storyboard_llm
    from core.film_bridge import generation

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1",
                      "api_key": "k", "timeout": 5})
    captured = {}

    def _fake_post_chat(system, user, cfg, should_stop=None):
        captured["user"] = user
        return ('{"document": "# 02 角色圣经\\n\\n## 一、人物名册（总览）\\n\\n'
                '| 姓名 | 身份 |\\n|---|---|\\n| 老陈 | 夜班司机 |\\n",'
                ' "characters": [{"name": "老陈", "facial_features": "沟壑纵横的脸",'
                ' "hairstyle": "花白短发", "clothing": "灰布工装"}]}')

    monkeypatch.setattr(storyboard_llm, "_post_chat", _fake_post_chat)

    pid = "proj-a10-04"
    _import(pid, project_run)
    out = generation.generate_stage_for_api(
        project_id=pid, stage_id="S02", brief="按导入的剧本写角色圣经")
    assert out is not None
    assert "窑口的火还没熄" in captured["user"]   # 作者原文进了 S02 的提示词
    assert "作者导入的原始材料" in captured["user"]


# ---------------------------------------------------------------------------
# ⑤ S02 产出后 ⇒ `character_list` 非空 ⇒ S07 的 inputs 层放行
# ---------------------------------------------------------------------------
def test_fb_a10_05_character_list_becomes_non_empty(project_run, monkeypatch):
    """FB-A10-05：S02 产出角色圣经 ⇒ S07 的 `character_list` 不再为空。"""
    from core import storyboard_llm
    from core.film_bridge import generation, stages

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1",
                      "api_key": "k", "timeout": 5})

    def _fake_post_chat(system, user, cfg, should_stop=None):
        return ('{"document": "# 02 角色圣经\\n\\n## 一、人物名册（总览）\\n\\n'
                '| 姓名 | 身份 |\\n|---|---|\\n| 老陈 | 夜班司机 |\\n",'
                ' "characters": [{"name": "老陈", "facial_features": "沟壑纵横的脸",'
                ' "hairstyle": "花白短发", "clothing": "灰布工装"}]}')

    monkeypatch.setattr(storyboard_llm, "_post_chat", _fake_post_chat)

    pid = "proj-a10-05"
    _import(pid, project_run)
    generation.generate_stage_for_api(
        project_id=pid, stage_id="S02", brief="按导入的剧本写角色圣经")

    # S02 产出后：上游载荷里能取到 characters[]（模拟 S07 的取法）
    from core.models import Artifact
    art = Artifact.objects.filter(type="film_stage", status="ok").order_by("-id").first()
    payload = (art.meta or {}).get("payload") or {}
    chars = payload.get("characters") or []
    assert chars and chars[0].get("name") == "老陈"
    # S07 的必填输入判定 ⇒ 通过
    assert stages.check_required_inputs("S07", {
        "s06_state": "SKIPPED",
        "character_list": chars,
        "scene_outline": {"stage": "S04", "status": "BYPASSED_IMPORT"},
    }) == []


# ---------------------------------------------------------------------------
# ⑥ 出网前 fail-fast：导入路径下 S07 缺角色清单 ⇒ **不烧额度**
# ---------------------------------------------------------------------------
def test_fb_a10_06_s07_fails_fast_before_llm(project_run, monkeypatch):
    """FB-A10-06：导入路径下 S07 缺 `character_list` ⇒ **出网前**就失败，
    并给出**可执行**提示（先出 S02）⇒ 不白烧一次额度。"""
    from core import storyboard_llm
    from core.film_bridge import generation

    calls = {"n": 0}

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1",
                      "api_key": "k", "timeout": 5})

    def _fake_post_chat(system, user, cfg, should_stop=None):
        calls["n"] += 1
        return "{}"

    monkeypatch.setattr(storyboard_llm, "_post_chat", _fake_post_chat)

    pid = "proj-a10-06"
    _import(pid, project_run)

    # ① S06 未处理 ⇒ 先被**上游门禁**拦下（S06 是 S07 的上游，可跳过）
    with pytest.raises(generation.GenerationError) as exc0:
        generation.generate_stage_for_api(
            project_id=pid, stage_id="S07", brief="出图像资产")
    assert exc0.value.code == "upstream_not_locked"
    assert calls["n"] == 0

    # ② 跳过 S06（可跳过阶段）⇒ 再出 S07 ⇒ 缺角色清单 ⇒ **出网前** fail-fast
    revisions.record_stage_skip(
        pid, "S06",
        {"stage": "S06", "status": "SKIPPED", "reason": "作者不需要压力测试"})
    with pytest.raises(generation.GenerationError) as exc:
        generation.generate_stage_for_api(
            project_id=pid, stage_id="S07", brief="出图像资产")
    assert exc.value.code == "s02_character_bible_missing"
    assert "S02" in exc.value.detail
    assert calls["n"] == 0, "失败必须发生在**出网前**（不烧额度）"


# ---------------------------------------------------------------------------
# ⑦ 非导入路径**不受影响**（无导入 ⇒ 没有这个 fail-fast）
# ---------------------------------------------------------------------------
def test_fb_a10_07_non_import_path_unaffected(project_run, monkeypatch):
    """FB-A10-07：没有导入的项目 ⇒ S07 的行为**逐字不变**（不做这个 fail-fast）。"""
    from core import storyboard_llm
    from core.film_bridge import generation

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1",
                      "api_key": "k", "timeout": 5})
    calls = {"n": 0}

    def _fake_post_chat(system, user, cfg, should_stop=None):
        calls["n"] += 1
        return ('{"document": "# 07 图像资产\\n\\n【版本卡 · 07 图像资产 · v001】\\n",'
                ' "asset_manifest": {"entries": []}}')

    monkeypatch.setattr(storyboard_llm, "_post_chat", _fake_post_chat)

    with pytest.raises(generation.GenerationError) as exc:
        generation.generate_stage_for_api(
            project_id="proj-a10-07-none", stage_id="S07", brief="出图像资产")
    # 失败原因**不是**导入那个 ⇒ 走原来的门禁
    assert exc.value.code not in ("s02_character_bible_missing", "s02_character_list_empty")


# ---------------------------------------------------------------------------
# ⑧ 契约不变：S01/S02/S04 仍是「真实跳过」（F5-8）
# ---------------------------------------------------------------------------
def test_fb_a10_08_contract_f5_8_unchanged():
    """FB-A10-08：**契约 F5-8 未被改动**（S01/S02/S04 仍是真实跳过；
    A10 是让 S02「按需出稿」，不是把跳过改成生成）。"""
    assert import_anchor.bypassed_stages("existing_script") == ["S01", "S02", "S04"]
    assert import_anchor.bypassed_stages("existing_asset") == ["S01", "S02", "S04"]
    assert import_anchor.bypassed_stages("t1_brief") == []
    assert "S05" in import_anchor.never_bypassed_stages()
    assert "S08" in import_anchor.never_bypassed_stages()


# ---------------------------------------------------------------------------
# ⑨ S02/S04 锁稿后 ⇒ S07 **单阶段**真的能出稿（A10 的目标）
# ---------------------------------------------------------------------------
def test_fb_a10_09_s07_single_stage_works_after_s02_s04_locked(project_run, monkeypatch):
    """FB-A10-09：S02（角色圣经）与 S04（分场大纲）**采用锁稿**后，
    S07 **单阶段**出稿真的能跑通。

    ⚠️ 根因（A10 执行中查实）：S07 的必填输入取 `_body("S02")`（角色清单）与
    `_body("S04")`（分场大纲），而 S07 的 `upstream_stages` **只有 S06**
    ⇒ 单阶段出稿时这两个上游**从不在载荷里** ⇒ `character_list` 恒空
    ⇒ **S07 单阶段出稿一直就不可能**（先前就存在的缺陷，与导入无关）。
    ⇒ 修法与 S08+S05 同一范式：**只把已锁稿的上游正文补进载荷**，不改 `upstream_stages`。
    """
    from core import storyboard_llm
    from core.film_bridge import generation, revisions
    from core.models import Artifact, CreativeLock
    from core.models import Run as RunModel

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1",
                      "api_key": "k", "timeout": 5})
    calls = {"n": 0}

    def _fake_post_chat(system, user, cfg, should_stop=None):
        calls["n"] += 1
        # 2026-12-17：S07 必须带**机器可读资产块**（`yoko-assets`），
        # 且 entries 要带齐 label/state_id/scenes/prompt —— 见 S07-ASSET-BLOCK-PRESENT。
        # 用 json.dumps 构造（手写转义容易把引号/换行搞错）。
        block = json.dumps(
            [{"id": "A1", "label": "主体甲", "kind": "character",
              "stateId": "default", "scenes": ["S01"],
              "descriptor": "主体甲固定外貌",
              "prompt": "主体甲完整独立图片生成提示词"}],
            ensure_ascii=False)
        document = ("# 07 图像资产\n\n【版本卡 · 07 图像资产 · v001】\n\n"
                    "```yoko-assets\n%s\n```\n" % block)
        return json.dumps({
            "document": document,
            "asset_manifest": {"entries": [{
                "asset_id": "A1", "label": "主体甲", "category": "character",
                "state_id": "default", "scenes": ["S01"],
                "descriptor": "主体甲固定外貌",
                "prompt": "主体甲完整独立图片生成提示词"}]},
        }, ensure_ascii=False)

    monkeypatch.setattr(storyboard_llm, "_post_chat", _fake_post_chat)

    pid = "proj-a10-09"

    def _lock_stage(stage_id, payload):
        run = RunModel.objects.create(stage="P3", status=RunModel.Status.RUNNING,
                                      params={"project_id": pid, "stage_id": stage_id},
                                      pipeline_key="film.original.nine_stage.v1",
                                      pipeline_version=1, definition_snapshot={})
        art = Artifact.objects.create(
            run=run, type="film_stage", path="out/projects/%s/stages/%s.json" % (pid, stage_id),
            schema_version="film.stage.v1", checksum="h-%s" % stage_id,
            material_class="public", status="ok", scoring_path="A",
            meta={"project_id": pid, "stage": stage_id, "payload": payload})
        CreativeLock.objects.create(
            project_id=pid, stage=stage_id,
            scope="project_id:%s|stage:%s" % (pid, stage_id),
            artifact_id=art.id, target_revision=1, target_hash="h-%s" % stage_id,
            is_current=True)

    _lock_stage("S02", {"document": "# 02 角色圣经\n\n## 一、人物名册（总览）\n\n"
                                "| 姓名 | 身份 |\n|---|---|\n| 老陈 | 夜班司机 |\n",
                         "characters": [{"name": "老陈", "facial_features": "沟壑纵横的脸",
                                         "hairstyle": "花白短发", "clothing": "灰布工装"}]})
    _lock_stage("S04", {"scenes": [{"scene_id": "SC01", "summary": "窑口诀别"}]})
    # S06 可跳过阶段 ⇒ 记一条跳过记录（S07 的上游门禁要它）
    revisions.record_stage_skip(pid, "S06",
                                {"stage": "S06", "status": "SKIPPED", "reason": "不需要"})

    out = generation.generate_stage_for_api(
        project_id=pid, stage_id="S07", brief="出图像资产")
    assert out is not None
    assert calls["n"] >= 1, "S07 必须真的出网（此前恒被拦）"
    assert out.artifact_id
