"""P3：协作档位**真正随动**（方案 §3.3）。

对应实现：
* `core/film_bridge/collab.py` —— `ALWAYS_BOUNDARIES` + `behavior_block()`；
* `core/film_bridge/workbench_api.explicit_cooperation_mode` —— 区分「没切过」与「切过」；
* `core/film_bridge/generation.py` —— `build_stage_prompt` 按档位注入行为段。

验收口径（方案 §5 C3 + 裁决 D1）：
**三档出稿的 prompt 含各自的行为段与 5 条共同边界；
`cooperation_mode` 缺省时 prompt 逐字不变（golden 断言）；未知档位 fail-closed。**

用例编号：FB-P3-08-01 ~ FB-P3-08-07。
"""
from __future__ import annotations

import json

import pytest
from django.test import Client

from core.film_bridge import collab, generation, workbench_api


@pytest.fixture
def client():
    return Client()


def _register() -> str:
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.p3-cooperation").project_id


def _prompt(stage_id: str = "S01", context: dict | None = None):
    ctx = {"brief": "一句话创意"}
    ctx.update(context or {})
    return generation.build_stage_prompt(stage_id, {"theme": "雨夜短剧"}, ctx)


# ---------------------------------------------------------------------------
# D1：缺省逐字不变（**最重要的一条**）
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_default_mode_keeps_prompt_byte_identical():
    """FB-P3-08-01：没切过档位 ⇒ system prompt **逐字不变**（无行为段）。"""
    baseline, _ = _prompt()
    empty_mode, _ = _prompt(context={"cooperation_mode": ""})
    assert empty_mode == baseline
    assert "协作档位" not in baseline
    assert "始终保留的边界" not in baseline


@pytest.mark.django_db
def test_missing_cooperation_mode_key_is_absent_not_default():
    """FB-P3-08-02：项目**没切过**档位 ⇒ `explicit_cooperation_mode` 返回空串（不是默认 `beginner`）。"""
    project_id = _register()
    assert workbench_api.explicit_cooperation_mode(project_id) == ""
    # 切过之后才有值 —— 切回新手也算「显式设置过」。
    workbench_api.set_current_collab_mode(project_id, "beginner")
    assert workbench_api.explicit_cooperation_mode(project_id) == "beginner"


# ---------------------------------------------------------------------------
# 三档行为段
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("mode", ["beginner", "advanced", "expert"])
def test_each_mode_injects_its_own_behavior_block(mode):
    """FB-P3-08-03：三档各自的 prompt 含**本档**行为段 + 5 条共同边界。"""
    system, _ = _prompt(context={"cooperation_mode": mode})
    assert "【协作档位：%s】" % collab.get_profile(mode).label in system
    assert collab.get_profile(mode).guidance in system
    assert "【始终保留的边界】" in system
    for boundary in collab.ALWAYS_BOUNDARIES:
        assert boundary in system


@pytest.mark.django_db
def test_modes_produce_different_behavior_blocks():
    """FB-P3-08-04：三档行为段**互不相同**（档位真的在起作用，不是同一段换标签）。"""
    blocks = {mode: collab.behavior_block(mode) for mode in collab.COOPERATION_MODES}
    assert len(set(blocks.values())) == len(blocks)
    # 进阶的权威口径：**不默认给一串选择再停下来等答复**（E-CONFLICT-01 已结案）。
    assert "不默认先列选项再停下来等选择" in blocks["advanced"]


@pytest.mark.django_db
def test_behavior_block_only_appends_and_keeps_json_contract():
    """FB-P3-08-05：行为段只**追加**在 system 末尾，JSON 契约段**原样保留**。"""
    baseline, baseline_user = _prompt()
    system, user = _prompt(context={"cooperation_mode": "expert"})
    assert system.startswith(baseline)
    assert len(system) > len(baseline)
    assert user == baseline_user          # user 段**不受**档位影响
    assert "严格输出一个 JSON 对象" in system


def test_unknown_mode_fails_closed():
    """FB-P3-08-06：未知档位 ⇒ 拒绝（`CollabError`），**不回退**默认档。"""
    with pytest.raises(collab.CollabError):
        collab.behavior_block("master")


# ---------------------------------------------------------------------------
# 出稿链路的端到端接线
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_stage_context_carries_explicit_mode():
    """FB-P3-08-07：`_stage_context` 带上**显式**档位 ⇒ 出稿链路能拿到档位。"""
    project_id = _register()
    ctx = generation._stage_context(
        "S01", brief="创意", project_id=project_id, route_id="vertical-fast",
        target_duration_sec=600, aspect_ratio="16:9", upstream_payloads={},
        scene_budgets=[], max_line_duration_sec=6.0, manifest_hash="",
        s05_hash_before="",
    )
    assert ctx["cooperation_mode"] == ""

    workbench_api.set_current_collab_mode(project_id, "expert")
    ctx2 = generation._stage_context(
        "S01", brief="创意", project_id=project_id, route_id="vertical-fast",
        target_duration_sec=600, aspect_ratio="16:9", upstream_payloads={},
        scene_budgets=[], max_line_duration_sec=6.0, manifest_hash="",
        s05_hash_before="",
    )
    assert ctx2["cooperation_mode"] == "expert"
