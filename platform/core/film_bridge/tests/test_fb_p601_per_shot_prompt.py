"""P6-01 · **逐镜提示词必须不同**（2026-12-09 修复的回归锁）。

== 缺陷事实 ==

original 链的 O2 `content_map` 此前**只有槽位声明**（`prompt.<role>`），
而 R4 的提示词生成只吃 `structure` / `form` / `slots` 三层 ⇒ 三层缺失 ⇒
**每个单元拿到同一条中性提示词** ⇒ 9 镜渲染出**同一个镜头**
（实测：8 个样片的**视频流 MD5 完全相同** `ec1f4046…`，只有容器时间戳不同）。

== 修复 ==

* `film_bridge/mapping.py`：O2 按 shot 逐条产出 `structure`（版式/时长）与
  `form`（景别/运镜/**逐镜创作意图** `shot_content`）；
* `_tools/remake/build_workflow_from_units.py`：`build_prompt` 支持逐镜内容
  （remake 链无该字段 ⇒ 行为逐字不变）。

用例编号：FB-P601-01 ~ FB-P601-04。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from core.film_bridge import mapping

REPO = pathlib.Path(__file__).resolve().parents[4]
PACKAGE = (REPO / "output/verification/2026-12-09_p6_01_shot_package_9shot_v2_en.json")


def _package() -> dict:
    if not PACKAGE.is_file():
        pytest.skip("9 镜契约包未就位（output/verification/…_v2_en.json）")
    return json.loads(PACKAGE.read_text(encoding="utf-8"))["shot_package"]


def _o2() -> dict:
    return mapping.validate_o2({
        "node": "O2", "version": "original/o2/1", "shot_package": _package()})


def test_fb_p601_01_o2_emits_per_shot_layers():
    """O2 必须逐镜产出 `structure` 与 `form` 两层（数量 = 镜数）。"""
    out = _o2()
    cm = out["content_map"]
    shots = len(out["units"])
    assert len(cm.get("structure") or []) == shots
    assert len(cm.get("form") or []) == shots
    assert {e["shot"] for e in cm["form"]} == {1, 2, 3, 4, 5, 6, 7, 8, 9}


def test_fb_p601_02_shot_content_is_distinct_per_shot():
    """逐镜创作意图（`shot_content`）必须**逐镜不同**。"""
    cm = _o2()["content_map"]
    contents = [e.get("shot_content") or "" for e in cm["form"]]
    assert all(contents), "有镜缺少逐镜创作意图"
    assert len(set(contents)) == len(contents), "逐镜创作意图出现重复"


def test_fb_p601_03_prompt_builds_are_distinct():
    """R4 的提示词生成：9 个单元 ⇒ **9 条不同**的提示词（本次缺陷的核心判据）。"""
    import sys

    tools_dir = REPO / "_tools" / "remake"
    if not tools_dir.is_dir():
        pytest.skip("配方包目录缺失")
    sys.path.insert(0, str(tools_dir))
    from build_workflow_from_units import build_prompt_with_meta

    out = _o2()
    cm = out["content_map"]
    texts = []
    for unit in out["units"]:
        u = dict(unit)
        u["id"] = u["unit_id"]
        u["shots"] = list(u.get("shot_ordinals") or [])
        u["actual_duration_s"] = u.get("duration")
        u["source_duration_s"] = u.get("duration")
        meta = build_prompt_with_meta(u, cm, {"model_caps": {}}, {})
        texts.append(meta.get("text") or "")
    assert all(texts), "有单元没有产出提示词"
    hashes = {hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts}
    assert len(hashes) == len(texts), (
        "多镜共用同一条提示词 ⇒ 会渲染出同一个镜头（实测视频流 MD5 相同）")


def test_fb_p601_04_remake_path_unchanged_without_shot_content():
    """remake 链没有 `shot_content` ⇒ 提示词**不含**逐镜内容（行为逐字不变）。"""
    import sys

    tools_dir = REPO / "_tools" / "remake"
    if not tools_dir.is_dir():
        pytest.skip("配方包目录缺失")
    sys.path.insert(0, str(tools_dir))
    from build_workflow_from_units import build_prompt_with_meta

    cm = {"structure": [{"shot": 1, "layout": "single", "duration_s": 5.0}],
          "form": [{"shot": 1, "shot_size": "medium shot", "camera_move": "locked off"}],
          "slots": {}}
    unit = {"id": "G1", "shots": [1], "actual_duration_s": 5.0, "source_duration_s": 5.0}
    text = build_prompt_with_meta(unit, cm, {"model_caps": {}}, {}).get("text") or ""
    assert "detailed_description" in text
    assert "locked off" in text
