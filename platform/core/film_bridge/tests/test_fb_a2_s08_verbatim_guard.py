"""A2 · S08 台词**逐字**守卫（`S08-DIALOGUE-VERBATIM`）。

**为什么有这条规则**：2026-12-13 用 craft-anything 取证参考侧（洋子安装包），
确认参考侧对台词有**明确的禁止口径**（证据工程 `output/craft-yoko-s08/`）：
* `film-acting/SKILL.md`（08 ACTING）：「不得未经用户授权重写剧本和角色圣经」
  ＋「涉及**删词**、改事件或改变已确认停顿含义时回对应阶段确认」；
* `film-cinedance/SKILL.md`（09）：「禁止：未经用户授权改写故事、角色、世界观、分场、剧本**或台词**」；
* `film-cinedance/references/prompt-output-contract.md`：「**逐字核对对白**……不能为了打斗或凑时长**删改台词**」；
* `film-cinedance/references/h3-prompt-format.md`：「**不得翻译、润色或压缩台词**」。

⇒ 我方 S08 的 `lines[].dialogue` **必须逐字等于**上游 S05 同一行的 `line`。

**验收口径**：
① 逐字照抄 ⇒ 通过；
② 改写 / 删改 / 翻译 / 润色 / 压缩 ⇒ **拒绝**（并把上游原文喂回去，好让模型一次改对）；
③ 编造台词（上游没有该原文）⇒ **拒绝**；
④ `line_id` 命名漂移但**原文一致** ⇒ **通过**（只罚改写，不罚 id 抄错）；
⑤ `dialogue` 留空 ⇒ **不判失败**（A3 的有意取舍：不强制覆盖 S05 全部台词行）；
⑥ 上游台词表不可得 **且** 产物带了台词 ⇒ **fail-closed**；
⑦ 声明与实现一致（`rule_coverage()` 自检）。

用例编号：FB-A2-01 ~ FB-A2-09。
"""
from __future__ import annotations

import pytest

from core.film_bridge import stages


#: 上游 S05 的台词行（`(scene_id, line_id, character, line)`）
UPSTREAM = [
    ("S05-01", "SH01-01", "老陈", "窑口的火还没熄。"),
    ("S05-01", "SH01-02", "小夏", "你走吧，别回头。"),
]


def _payload(lines, scene_id="S05-01"):
    return {"scenes": [{"scene_id": scene_id, "lines": lines}]}


def _line(line_id, dialogue=None, dur=3.0):
    ln = {"line_id": line_id, "natural_duration_sec": dur, "duration_error_sec": 0.4}
    if dialogue is not None:
        ln["dialogue"] = dialogue
    return ln


def _ctx(rows=UPSTREAM):
    return {"route_target_duration_sec": 120, "max_line_duration_sec": 6.0,
            "s05_dialogue_rows": list(rows)}


# ---------------------------------------------------------------------------
# ① 逐字照抄 ⇒ 通过
# ---------------------------------------------------------------------------
def test_fb_a2_01_verbatim_passes():
    """FB-A2-01：逐字照抄 ⇒ 通过。"""
    payload = _payload([
        _line("SH01-01", "窑口的火还没熄。"),
        _line("SH01-02", "你走吧，别回头。"),
    ])
    assert stages.semantic_failures("S08", payload, _ctx()) == []


# ---------------------------------------------------------------------------
# ② 改写 / 删改 / 翻译 / 润色 / 压缩 ⇒ 拒绝
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mutated", [
    "窑口的火还没熄",        # 删词（少了句号）
    "窑口的火还没有熄",      # 改写
    "The kiln fire is still burning.",  # 翻译
    "窑口的火尚未熄灭。",    # 润色
    "窑口的火还没熄。快走。",  # 压缩/合并
])
def test_fb_a2_02_rewritten_line_rejected(mutated):
    """FB-A2-02：改写/删改/翻译/润色/压缩 ⇒ **拒绝**。"""
    payload = _payload([_line("SH01-01", mutated)])
    failures = stages.semantic_failures("S08", payload, _ctx())
    assert failures, "被改写的台词必须被拒"
    assert any("被改写" in f for f in failures)
    # 失败原因要**可执行**：带出上游原文，模型才能一次改对。
    assert any("窑口的火还没熄。" in f for f in failures)


# ---------------------------------------------------------------------------
# ③ 编造台词 ⇒ 拒绝
# ---------------------------------------------------------------------------
def test_fb_a2_03_fabricated_line_rejected():
    """FB-A2-03：上游没有的台词 ⇒ **拒绝**（不得编造）。"""
    payload = _payload([_line("SH99-99", "这是一句上游没有的台词。")])
    failures = stages.semantic_failures("S08", payload, _ctx())
    assert failures
    assert any("没有对应原文" in f for f in failures)


# ---------------------------------------------------------------------------
# ④ line_id 漂移但原文一致 ⇒ 通过（只罚改写，不罚抄错 id）
# ---------------------------------------------------------------------------
def test_fb_a2_04_line_id_drift_but_text_equal_passes():
    """FB-A2-04：`line_id` 抄错但**原文逐字一致** ⇒ 通过。"""
    payload = _payload([_line("S01-L01", "窑口的火还没熄。")])
    assert stages.semantic_failures("S08", payload, _ctx()) == []


# ---------------------------------------------------------------------------
# ⑤ dialogue 留空 ⇒ 不判失败（A3 的有意取舍）
# ---------------------------------------------------------------------------
def test_fb_a2_05_empty_dialogue_not_failed():
    """FB-A2-05：`dialogue` 留空 ⇒ **不判失败**（不强制覆盖 S05 全部台词行）。"""
    payload = _payload([_line("SH01-01"), _line("SH01-02")])
    assert stages.semantic_failures("S08", payload, _ctx()) == []


# ---------------------------------------------------------------------------
# ⑥ 上游不可得 ⇒ fail-closed（带台词时）；无台词 ⇒ 不误伤
# ---------------------------------------------------------------------------
def test_fb_a2_06_missing_upstream_is_fail_closed():
    """FB-A2-06：上游台词表**不可得**且产物带台词 ⇒ fail-closed。"""
    payload = _payload([_line("SH01-01", "窑口的火还没熄。")])
    failures = stages.semantic_failures("S08", payload, {"max_line_duration_sec": 6.0})
    assert failures
    assert any("fail-closed" in f for f in failures)


def test_fb_a2_07_missing_upstream_without_dialogue_not_failed():
    """FB-A2-07：上游不可得 **且产物没有台词** ⇒ 无从判 ⇒ 不失败（不误伤）。"""
    payload = _payload([_line("SH01-01")])
    failures = stages.semantic_failures("S08", payload, {"max_line_duration_sec": 6.0})
    assert not any("fail-closed" in f for f in failures)


# ---------------------------------------------------------------------------
# ⑧ 上游有台词行、但产物凭空加了台词 ⇒ 拒绝
# ---------------------------------------------------------------------------
def test_fb_a2_08_empty_upstream_rows_rejects_dialogue():
    """FB-A2-08：上游台词表**为空**（S05 未给结构化台词行）⇒ 产物不得带台词。"""
    payload = _payload([_line("SH01-01", "你走吧，别回头。")])
    failures = stages.semantic_failures("S08", payload, _ctx(rows=[]))
    assert failures
    assert any("没有对应原文" in f for f in failures)


# ---------------------------------------------------------------------------
# ⑨ 声明与实现一致（自检）+ 规则确实在跑（不是空壳）
# ---------------------------------------------------------------------------
def test_fb_a2_09_rule_declared_and_registered():
    """FB-A2-09：规则**已声明且已实现**（`rule_coverage()` 自检），且真在执行。"""
    coverage = stages.rule_coverage()
    assert coverage["declared_without_impl"] == []
    assert coverage["impl_without_declared"] == []
    assert "S08-DIALOGUE-VERBATIM" in stages._SEMANTIC_RULES
    # 真在执行：把上游原文改一个字 ⇒ 必须判失败（证明不是空壳实现）
    payload = _payload([_line("SH01-01", "窑口的火还没熄！")])
    assert stages.semantic_failures("S08", payload, _ctx())
