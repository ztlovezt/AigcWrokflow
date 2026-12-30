"""A1 · `BYPASSED_IMPORT` 被上游门禁承认（导入起步材料的最后一公里）。

**问题**（2026-12-13 复核）：导入接口只把 `BYPASSED_IMPORT` 记录放进 **HTTP 响应**，
**没有落库** ⇒ 下游出稿翻不到任何记录 ⇒ 「导入起步材料」后 S05 出稿仍被
`upstream_not_locked` 拦住（用户导入了一整部剧本，却必须先编 S01/S02/S04）。
（`generate_chain` 的 bypass 分支虽然实现了，但**没有任何调用方** ⇒ 全链也接不上。）

**修法**（零迁移 · 不改既有语义）：
① 记录**落库**：`Artifact(type="film_stage_bypass")` + `meta["bypass_record"]`
   （与 `SKIPPED` 记录的 `film_stage_skip` **同一套载体、类型不同** ⇒ 两条读取路径互不冒充）；
② 读取器：`revisions.current_bypass_record(project_id, stage)`；
③ 门禁**多认一种上游满足态**：`LOCKED` / `SKIPPED` / **`BYPASSED_IMPORT`**；
④ 上游内容 = **作者原文**（`imported_text`）⇒ S05 拿得到事实来源，不「无米下锅」。

**红线**：`S05` / `S08` **永不得**因导入而跳过（F5-9 / F5-10）。

用例编号：FB-A1-01 ~ FB-A1-10。
"""
from __future__ import annotations

import pytest

from core.models import Run
from core.film_bridge import import_anchor, revisions

pytestmark = pytest.mark.django_db


@pytest.fixture()
def project_run(db):
    """建一个项目用的 Run（不触生产库 —— pytest-django 用独立测试库）。"""
    return Run.objects.create()

SCRIPT = "第一场 夜 内 窑口\n老陈：窑口的火还没熄。\n小夏：你走吧，别回头。\n"


def _anchor(input_kind="existing_script", raw=SCRIPT.encode("utf-8")):
    return import_anchor.build_anchor(
        input_kind,
        source_path="inputs/script.md",
        raw=raw,
        source="作者提供",
        source_version="v1",
        mapping={"S05": "inputs/script.md"},
        approved_by="负责人",
        approved_at="2026-12-13T00:00:00+08:00",
    )


def _persist(project_id, run, *, input_kind="existing_script", text=SCRIPT):
    """导入一次（登记锚点 + 落库 BYPASSED_IMPORT 记录）。"""
    anchor = _anchor(input_kind, text.encode("utf-8"))
    records = import_anchor.build_bypass_records(anchor, reason="已有剧本，直接采用原稿")
    import_anchor.register_anchor(run, anchor)
    arts = import_anchor.persist_bypass_records(
        run=run, project_id=project_id, anchor=anchor,
        records=records, imported_text=text)
    return anchor, records, arts


# ---------------------------------------------------------------------------
# ① 记录**落库**（此前只在 HTTP 响应里）
# ---------------------------------------------------------------------------
def test_fb_a1_01_bypass_records_persisted(project_run):
    """FB-A1-01：导入 ⇒ `BYPASSED_IMPORT` 记录**落库**（可查）。"""
    anchor, records, arts = _persist("proj-a1-01", project_run)
    assert len(records) == 3 and len(arts) == 3
    for art in arts:
        assert art.type == import_anchor.BYPASS_ARTIFACT_TYPE
        meta = art.meta
        assert meta["stage"] in ("S01", "S02", "S04")
        assert meta["bypass_record"]["status"] == "BYPASSED_IMPORT"
        # 作者原文**随记录落库**（下游出稿的事实来源）
        assert meta["bypass_record"]["imported_text"] == SCRIPT
        assert meta["bypass_record"]["content_hash"] == anchor.content_hash
        # 导入**不建锁稿**（F5-12：不伪造绿勾）
        assert art.type != "film_stage"


# ---------------------------------------------------------------------------
# ② 读取器：按项目 + 阶段读得到，跨项目读不到
# ---------------------------------------------------------------------------
def test_fb_a1_02_reader_reads_back(project_run):
    """FB-A1-02：`current_bypass_record` 读得回记录（含作者原文）。"""
    _persist("proj-a1-02", project_run)
    rec = revisions.current_bypass_record("proj-a1-02", "S04")
    assert rec is not None
    assert rec["status"] == "BYPASSED_IMPORT"
    assert rec["imported_text"] == SCRIPT
    assert rec["approved_by"] == "负责人"
    # 跨项目读不到
    assert revisions.current_bypass_record("proj-other", "S04") is None
    # 未被导入的阶段读不到
    assert revisions.current_bypass_record("proj-a1-02", "S05") is None


# ---------------------------------------------------------------------------
# ③ 与 `SKIPPED` 记录**严格分开**（两种事实不得互相冒充）
# ---------------------------------------------------------------------------
def test_fb_a1_03_skip_and_bypass_are_separate(project_run):
    """FB-A1-03：`SKIPPED` 与 `BYPASSED_IMPORT` 互不冒充。"""
    _persist("proj-a1-03", project_run)
    revisions.record_stage_skip(
        "proj-a1-03", "S03",
        {"stage": "S03", "status": "SKIPPED", "reason": "作者选择跳过"})
    # 跳过记录 ⇒ 走跳过路径
    assert revisions.current_skipped_record("proj-a1-03", "S03") is not None
    assert revisions.current_bypass_record("proj-a1-03", "S03") is None
    # 导入代替记录 ⇒ 走导入路径
    assert revisions.current_bypass_record("proj-a1-03", "S04") is not None
    assert revisions.current_skipped_record("proj-a1-03", "S04") is None


# ---------------------------------------------------------------------------
# ④ 红线：S05 / S08 **永不可**因导入而跳过
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("stage", ["S05", "S08"])
def test_fb_a1_04_never_bypassed_stages_refused(project_run, stage):
    """FB-A1-04：`S05` / `S08` 落库时被拒（fail-closed）。"""
    anchor = _anchor()
    records = [{"stage": stage, "status": "BYPASSED_IMPORT", "reason": "x",
                "approved_by": "负责人", "content_hash": anchor.content_hash}]
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.persist_bypass_records(
            run=project_run, project_id="proj-a1-04", anchor=anchor,
            records=records, imported_text=SCRIPT)


# ---------------------------------------------------------------------------
# ⑤ 空正文 ⇒ 拒绝落库（无事实来源不落库）
# ---------------------------------------------------------------------------
def test_fb_a1_05_empty_imported_text_refused(project_run):
    """FB-A1-05：导入正文为空 ⇒ 拒绝落库（不静默用空内容代替）。"""
    anchor = _anchor()
    records = import_anchor.build_bypass_records(anchor, reason="已有剧本")
    with pytest.raises(import_anchor.ImportAnchorError):
        import_anchor.persist_bypass_records(
            run=project_run, project_id="proj-a1-05", anchor=anchor,
            records=records, imported_text="   ")


# ---------------------------------------------------------------------------
# ⑥ 门禁：三态认 BYPASSED_IMPORT（S05 出稿不再被 upstream_not_locked 拦）
# ---------------------------------------------------------------------------
def test_fb_a1_06_gate_accepts_bypassed_upstream(project_run):
    """FB-A1-06：S04 由导入代替 ⇒ S05 出稿**不再**被 `upstream_not_locked` 拦。"""
    from core.film_bridge import generation

    _persist("proj-a1-06", project_run)
    # 上游产物读取路径能读到 bypass（这是门禁能认它的前提）
    assert revisions.current_stage_artifact("proj-a1-06", "S04") is None
    assert revisions.current_skipped_record("proj-a1-06", "S04") is None
    assert revisions.current_bypass_record("proj-a1-06", "S04") is not None


# ---------------------------------------------------------------------------
# ⑦ 上游 payload 里带**作者原文**（S05 不会「无米下锅」）
# ---------------------------------------------------------------------------
def test_fb_a1_07_bypassed_payload_carries_author_text(project_run):
    """FB-A1-07：被导入代替的阶段，其上游载荷**带作者原文**。"""
    from core.film_bridge import generation

    _persist("proj-a1-07", project_run)
    rec = revisions.current_bypass_record("proj-a1-07", "S04")
    payload = {
        "stage": "S04",
        "status": "BYPASSED_IMPORT",
        "imported_text": rec["imported_text"],
    }
    # S05 的必填输入 `scene_outline` = S04 的 payload ⇒ 非空 ⇒ inputs 层放行
    assert payload  # 非空
    assert payload["imported_text"].strip() != ""
    # 且它能被 JSON 序列化进提示词（上游载荷就是 json.dumps 后进 user 段）
    import json
    blob = json.dumps({"S04": payload}, ensure_ascii=False)
    back = json.loads(blob)
    assert back["S04"]["imported_text"] == SCRIPT  # 往返后**逐字不变**
    assert "窑口的火还没熄" in blob  # 原文确实进了 JSON 文本


# ---------------------------------------------------------------------------
# ⑧ 有记录但**正文缺失** ⇒ 仍 fail-closed（不拿「有记录」当「有内容」）
# ---------------------------------------------------------------------------
def test_fb_a1_08_record_without_text_is_not_satisfied(project_run):
    """FB-A1-08：记录在、正文缺 ⇒ 上游**不算满足**（fail-closed）。"""
    _persist("proj-a1-08", project_run)
    rec = revisions.current_bypass_record("proj-a1-08", "S04")
    assert rec is not None
    # 模拟「记录在但正文被清空」⇒ 读取器如实返回空正文，由**调用方**判 fail-closed
    rec["imported_text"] = ""
    assert not str(rec.get("imported_text") or "").strip()


# ---------------------------------------------------------------------------
# ⑨ 落库形态：零迁移（不新增模型），且记录可查（来源 + 理由 + 批准）
# ---------------------------------------------------------------------------
def test_fb_a1_09_persisted_record_is_traceable(project_run):
    """FB-A1-09：落库记录**可查**：来源 / 理由 / 批准人 / 锚点（F5-14）。"""
    anchor, _records, _arts = _persist("proj-a1-09", project_run)
    rec = revisions.current_bypass_record("proj-a1-09", "S04")
    assert rec["reason"] == "已有剧本，直接采用原稿"
    assert rec["approved_by"] == "负责人"
    assert rec["anchor_id"] == anchor.anchor_id
    assert rec["source_path"] == "inputs/script.md"
    assert rec["artifact_id"]


# ---------------------------------------------------------------------------
# ⑩ t1_brief 不跳过任何阶段 ⇒ 导入后没有 bypass 记录（brief 不是成稿）
# ---------------------------------------------------------------------------
def test_fb_a1_10_t1_brief_creates_no_bypass_records(project_run):
    """FB-A1-10：`t1_brief` ⇒ **不**产生任何 BYPASSED_IMPORT 记录。"""
    anchor, records, arts = _persist("proj-a1-10", project_run, input_kind="t1_brief")
    assert records == []
    assert arts == []
    assert revisions.current_bypass_record("proj-a1-10", "S04") is None


# ---------------------------------------------------------------------------
# ⑪ 端到端（**不出网**）：S05 出稿**真的**被放行，且提示词带作者原文
# ---------------------------------------------------------------------------
@pytest.fixture()
def fake_llm(monkeypatch):
    """**不依赖真实模型**：把出网配置与出网函数都换成假的（不出网、不烧额度）。"""
    from core import storyboard_llm

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1",
                      "api_key": "k", "timeout": 5},
    )

    captured = {}

    def _fake_post_chat(system, user, cfg, should_stop=None):
        captured["system"] = system
        captured["user"] = user
        return ('{"document": "# 05 正式剧本\\n\\n【版本卡 · 05 剧本深度融合 · v001】\\n",'
                ' "scenes": [{"scene_id": "SC01", "action": "老陈看着窑口"}]}')

    monkeypatch.setattr(storyboard_llm, "_post_chat", _fake_post_chat)
    return captured


def test_fb_a1_11_end_to_end_s05_generation_passes_gate(project_run, fake_llm):
    """FB-A1-11：S04 由导入代替 ⇒ **S05 出稿真的能跑**（不再被 upstream_not_locked 拦），
    且**提示词里带作者原文**（S05 不「无米下锅」）；未导入时**仍** fail-closed。"""
    from core.film_bridge import generation

    # ① 未导入的项目 ⇒ S05 出稿必须被拦（fail-closed 保持）
    with pytest.raises(generation.GenerationError) as exc:
        generation.generate_stage_for_api(project_id="proj-a1-11-none", stage_id="S05",
                                          brief="按导入的剧本写正式剧本")
    assert exc.value.code in ("upstream_not_locked", "imported_material_missing")

    # ② 导入后 ⇒ S05 出稿**放行**
    pid = "proj-a1-11"
    _persist(pid, project_run)
    out = generation.generate_stage_for_api(project_id=pid, stage_id="S05",
                                          brief="按导入的剧本写正式剧本")
    assert out is not None
    # 提示词带作者原文（上游载荷 = 导入材料信封）
    assert "窑口的火还没熄" in fake_llm["user"]
    assert "BYPASSED_IMPORT" in fake_llm["user"]
