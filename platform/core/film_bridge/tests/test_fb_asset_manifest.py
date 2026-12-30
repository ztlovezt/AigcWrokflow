"""S07 资产清单的机器可读块（`yoko-assets`）—— 平台侧回归。

== 为什么需要这个文件 ==

2026-12-17 实测：我方 S07 产物（artifact 461）的**信息只存在于 Markdown 正文**
（类别/状态ID/来源场次/参考依据/视觉描述/提示词都有），结构化
`asset_manifest.entries[]` 里却只有 5 个治理字段
（`asset_id/category/origin/approval/approved_by`）⇒
下游与「采用本稿到画布」**拿不到任何可用信息**。

洋子的 07 稿末尾带一个 ```` ```yoko-assets ```` 块（JSON 数组），平台据此
判定合格、据此生成画布节点。本文件锁住这套契约。

验收口径：
1. 块**合法**时：解析出条目，并**补齐/覆盖** `asset_manifest.entries`；
2. 块**非法**时：fail-closed（坏 JSON / 非数组 / 缺 id / kind 非法 /
   缺 prompt / 同 id 同状态重复）；
3. 块**缺失**时：不动 manifest（由语义规则决定是否拦）；
4. **JSON 内嵌 markdown 围栏**时：外层 JSON 仍要能解析出来
   （2026-12-17 修的真 bug —— 旧 `_extract_json` 抓第一个围栏会抓到资产块）。
"""
from __future__ import annotations

import json

import pytest

from core.film_bridge import asset_manifest, generation


def _block(items) -> str:
    return "```yoko-assets\n%s\n```" % json.dumps(items, ensure_ascii=False)


ITEM = {
    "id": "char_amo", "label": "阿默·静默司机", "kind": "character",
    "stateId": "default", "scenes": ["S1", "S2"],
    "descriptor": "回声族青年男性司机，约二十多岁",
    "prompt": "画幅9:16竖屏。纯白背景……",
}


# —— 1. 合法块：解析 + 合并 ──────────────────────────────────────────────

def test_parse_asset_block_returns_slots():
    items, problems = asset_manifest.parse_asset_block(
        "# 07 图像资产\n\n" + _block([ITEM]))
    assert problems == []
    assert len(items) == 1
    entry = items[0]
    assert entry["asset_id"] == "char_amo"
    assert entry["label"] == "阿默·静默司机"
    assert entry["category"] == "character"
    assert entry["state_id"] == "default"
    assert entry["scenes"] == ["S1", "S2"]
    assert entry["descriptor"] == "回声族青年男性司机，约二十多岁"
    assert entry["prompt"].startswith("画幅9:16")


def test_same_asset_different_states_share_asset_id():
    """同一角色的不同状态**共用 asset_id**，用 state_id 区分（洋子口径）。

    ⚠️ 洋子的槽位判据是「**这个 id 出现几次**」，不是「这一条是不是 default」：
    多状态资产里 `default` 那条的槽位也是 `char_amo--default`
    （前端 `stageAssets.assetSlotId` 同一口径 ⇒ 两边能对上）。
    """
    items, _ = asset_manifest.parse_asset_block(_block([
        ITEM,
        dict(ITEM, label="阿默·开口亮环态", stateId="ring-lit", scenes=["S9"]),
    ]))
    assert [i["asset_id"] for i in items] == ["char_amo", "char_amo"]
    assert [i["state_id"] for i in items] == ["default", "ring-lit"]
    # 多状态资产 ⇒ 槽位一律带 `--stateId`（含 default 态）
    assert [i["slot_id"] for i in items] == ["char_amo--default", "char_amo--ring-lit"]


def test_single_state_asset_slot_is_plain_asset_id():
    """单状态资产 ⇒ 槽位就是 asset_id（不带后缀）。"""
    items, _ = asset_manifest.parse_asset_block(_block([ITEM]))
    assert items[0]["slot_id"] == "char_amo"


def test_merge_block_fills_missing_entry_fields():
    """模型只给了 5 个治理字段 ⇒ 块把信息要素补齐。"""
    payload = {
        "document": _block([ITEM]),
        "asset_manifest": {
            "locked": False,
            "entries": [{"asset_id": "char_amo", "category": "character",
                         "origin": "SYSTEM_AUTO", "approval": "pending",
                         "approved_by": ""}],
        },
    }
    merged, changed = asset_manifest.merge_block_into_manifest(payload)
    entry = merged["asset_manifest"]["entries"][0]
    assert entry["label"] == "阿默·静默司机"
    assert entry["state_id"] == "default"
    assert entry["scenes"] == ["S1", "S2"]
    assert entry["prompt"].startswith("画幅9:16")
    assert entry["origin"] == "SYSTEM_AUTO"  # 治理字段保留
    assert changed


def test_merge_block_overrides_entry_prompt():
    """正文是作者实际改过的那份 ⇒ 块里的 prompt 更权威。"""
    payload = {
        "document": _block([dict(ITEM, prompt="作者改过的提示词")]),
        "asset_manifest": {
            "locked": False,
            "entries": [{"asset_id": "char_amo", "label": "旧名",
                         "category": "character", "state_id": "default",
                         "scenes": [], "prompt": "旧提示词",
                         "origin": "SYSTEM_AUTO", "approval": "pending"}],
        },
    }
    merged, _ = asset_manifest.merge_block_into_manifest(payload)
    entry = merged["asset_manifest"]["entries"][0]
    assert entry["prompt"] == "作者改过的提示词"
    assert entry["label"] == "阿默·静默司机"


def test_merge_block_adds_entry_missing_from_manifest():
    """块里有、模型没给 ⇒ 新增条目（治理字段按系统自动候选填）。"""
    payload = {"document": _block([ITEM]),
               "asset_manifest": {"locked": False, "entries": []}}
    merged, _ = asset_manifest.merge_block_into_manifest(payload)
    entries = merged["asset_manifest"]["entries"]
    assert len(entries) == 1
    assert entries[0]["origin"] == "SYSTEM_AUTO"
    assert entries[0]["approval"] == "pending"


def test_merge_block_absent_leaves_manifest_untouched():
    payload = {"document": "# 07 图像资产（无资产块）",
               "asset_manifest": {"locked": False, "entries": []}}
    merged, changed = asset_manifest.merge_block_into_manifest(payload)
    assert changed == []
    assert merged["asset_manifest"]["entries"] == []


# —— 2. 非法块：fail-closed ──────────────────────────────────────────────

@pytest.mark.parametrize("document, reason_code", [
    ("```yoko-assets\n{不是数组}\n```", "asset_block_invalid_json"),
    ("```yoko-assets\n{}\n```", "asset_block_not_array"),
    ("```yoko-assets\n[{\"label\":\"无 id\"}]\n```", "asset_item_missing_id"),
    ("```yoko-assets\n[{\"id\":\"x\",\"kind\":\"bogus\",\"prompt\":\"p\"}]\n```",
     "asset_item_bad_kind"),
    ("```yoko-assets\n[{\"id\":\"x\",\"kind\":\"prop\"}]\n```",
     "asset_item_missing_prompt"),
    ("```yoko-assets\n[{\"id\":\"x\",\"kind\":\"prop\",\"prompt\":\"p\"},"
     "{\"id\":\"x\",\"kind\":\"prop\",\"prompt\":\"q\"}]\n```",
     "asset_item_duplicated"),
])
def test_invalid_block_fails_closed(document, reason_code):
    with pytest.raises(asset_manifest.AssetBlockError) as info:
        asset_manifest.parse_asset_block(document)
    assert info.value.reason_code == reason_code


def test_duplicated_blocks_fail_closed():
    document = _block([ITEM]) + "\n\n" + _block([ITEM])
    with pytest.raises(asset_manifest.AssetBlockError) as info:
        asset_manifest.parse_asset_block(document)
    assert info.value.reason_code == "asset_block_duplicated"


# —— 3. 旧稿迁移：从正文回填（2026-12-16 之前的稿没有块）──────────

LEGACY_DOC = """待人工确认
# S07 图像资产

## 一、角色 / Characters

### CHR-S04-01｜老陈｜出租车司机

- 类别：角色资产
- 状态 ID：CHR-S04-01-STATUS-01
- 来源场次：S04-S01—S04-S04
- 参考依据：S06 压力测试报告 v001
- 视觉描述：52 岁男性，夜班出租车司机；穿洗得发白的深蓝夹克。
- 角色卡：
  - 年龄：52 岁。
- 提示词：
  一张电影角色设定图，三张同一个人的影棚级摄影照片并排排列在中性浅灰背景上。
- 生成状态：文字清单，未生成图片。
- 锁定状态：待人工确认。

## 二、场景 / Locations

### LOC-S04-01｜漆黑星港道路

- 类别：场景资产
- 状态 ID：LOC-S04-01-STATUS-01
- 来源场次：S04-S01—S04-S04
- 空间描述：夜间星港道路；路面与远处环境保持漆黑。
- 提示词：
  电影级静态剧照，漆黑星港道路的夜间外景，银灰色老式四座出租车沿道路行驶。
- 生成状态：文字清单，未生成图片。

## 三、道具 / Props

### PRP-S04-01｜银灰色老式四座出租车

- 类别：道具资产
- 状态 ID：PRP-S04-01-STATUS-01
- 来源场次：S04-S01—S04-S04
- 道具描述：银灰色老式四座出租车，车头贴着褪色的跨星系营运许可编号。
- 提示词：
  一张照片级写实主义的四分之三前侧产品摄影图，拍摄一辆银灰色老式四座出租车。
- 生成状态：文字清单，未生成图片。

## 四、分镜图 / Storyboard Frames

### SB-S04-01｜开场·车驶入星港

- 类别：分镜图
- 状态 ID：default
- 来源场次：S04-S01
- 提示词：
  电影级静态剧照，低机位跟拍出租车驶入漆黑星港道路。
- 生成状态：文字清单，未生成图片。
"""


def test_parse_document_assets_backfills_legacy_doc():
    """旧稿（无块）从正文回填出 4 条资产。"""
    items = asset_manifest.parse_document_assets(LEGACY_DOC)
    assert len(items) == 4
    by_id = {item["asset_id"]: item for item in items}
    assert set(by_id) == {"CHR-S04-01", "LOC-S04-01", "PRP-S04-01", "SB-S04-01"}
    char = by_id["CHR-S04-01"]
    assert char["category"] == "character"
    assert char["label"] == "老陈"
    assert char["state_id"] == "CHR-S04-01-STATUS-01"
    assert char["descriptor"].startswith("52 岁男性")
    assert char["prompt"].startswith("一张电影角色设定图")
    assert by_id["LOC-S04-01"]["category"] == "scene"
    assert by_id["PRP-S04-01"]["category"] == "prop"
    assert by_id["SB-S04-01"]["category"] == "storyboard"


def test_parse_document_assets_scene_range_is_not_split():
    """场次编号本身带连字符（`S04-S01`）；只有「场次—场次」才是区间。"""
    items = asset_manifest.parse_document_assets(LEGACY_DOC)
    by_id = {item["asset_id"]: item for item in items}
    assert by_id["CHR-S04-01"]["scenes"] == ["S04-S01", "S04-S04"]
    assert by_id["SB-S04-01"]["scenes"] == ["S04-S01"]


def test_merge_block_falls_back_to_document_when_block_absent():
    """块缺失 ⇒ 从正文回填进清单（旧稿也能上画布）。"""
    payload = {"document": LEGACY_DOC,
               "asset_manifest": {"locked": False, "entries": []}}
    merged, changed = asset_manifest.merge_block_into_manifest(payload)
    entries = merged["asset_manifest"]["entries"]
    assert len(entries) == 4
    assert all(entry.get("prompt") for entry in entries)
    assert changed


def test_merge_backfill_fills_legacy_entries_in_place_without_duplicates():
    """旧稿的清单条目（只有治理字段）被**就地补齐**，不追加重复条目。

    实测 artifact 461：旧稿已有 6 条 `asset_id` 同名但缺 label/prompt 的条目
    ⇒ 若不就地补齐，清单会变成 16 条（6 空壳 + 10 实体），画布上也会多出
    空节点。
    """
    legacy_entries = [
        {"asset_id": "CHR-S04-01", "category": "character", "origin": "SYSTEM_AUTO",
         "approval": "pending", "approved_by": ""},
        {"asset_id": "LOC-S04-01", "category": "scene", "origin": "SYSTEM_AUTO",
         "approval": "pending", "approved_by": ""},
    ]
    payload = {"document": LEGACY_DOC,
               "asset_manifest": {"locked": False, "entries": legacy_entries}}
    merged, _ = asset_manifest.merge_block_into_manifest(payload)
    entries = merged["asset_manifest"]["entries"]
    assert len(entries) == 4, "同 asset_id 的旧条目应被就地补齐，而不是追加"
    by_id = {entry["asset_id"]: entry for entry in entries}
    assert by_id["CHR-S04-01"]["label"] == "老陈"
    assert by_id["CHR-S04-01"]["prompt"]
    assert by_id["CHR-S04-01"]["origin"] == "SYSTEM_AUTO"  # 治理字段保留
    assert by_id["LOC-S04-01"]["prompt"]


def test_merge_block_prefers_block_but_document_wins_on_prompt():
    """块与正文都在且**同 id 同状态** ⇒ 正文（作者改过的那份）的提示词为准。"""
    document = ("### char_amo｜阿默·静默司机\n\n"
                "- 类别：角色资产\n"
                "- 状态 ID：default\n"
                "- 来源场次：S1\n"
                "- 视觉描述：作者改过的描述\n"
                "- 提示词：\n  作者改过的提示词\n") + "\n\n" + _block([
        dict(ITEM, prompt="块里的旧提示词", descriptor="块里的旧描述")])
    payload = {"document": document,
               "asset_manifest": {"locked": False, "entries": []}}
    merged, _ = asset_manifest.merge_block_into_manifest(payload)
    entries = merged["asset_manifest"]["entries"]
    assert len(entries) == 1
    assert entries[0]["prompt"] == "作者改过的提示词"
    assert entries[0]["descriptor"] == "作者改过的描述"


# —— 4. JSON 内嵌 markdown 围栏（2026-12-17 修的真 bug）────────────────

def test_extract_json_handles_nested_markdown_fence():
    """外层 JSON 的 `document` 里含 ```yoko-assets ``` 围栏 ⇒ 外层仍要能解析。

    旧实现抓**第一个**围栏 ⇒ 抓到资产块（JSON 数组）⇒ 外层对象丢失 ⇒
    报 `llm_json_parse_error: line 1 column 2`。
    """
    payload = {
        "document": "# 07 图像资产\n\n" + _block([ITEM]) + "\n",
        "asset_manifest": {"entries": [{"asset_id": "char_amo"}]},
    }
    text = json.dumps(payload, ensure_ascii=False)
    parsed = generation._extract_json(text)
    assert set(parsed.keys()) == {"document", "asset_manifest"}
    assert "yoko-assets" in parsed["document"]


def test_extract_json_still_accepts_plain_json_fence():
    """普通 ```json 围栏仍然可用（不能被上面的修正带坏）。"""
    text = '```json\n{"document": "# 稿"}\n```'
    parsed = generation._extract_json(text)
    assert parsed["document"] == "# 稿"


def test_extract_json_still_tolerates_trailing_prose():
    """JSON 之后追加说明文字/围栏 ⇒ 仍取到第一个完整对象（2026-12-16 口径）。"""
    text = '{"document": "# 稿"}\n\n补充说明。\n'
    parsed = generation._extract_json(text)
    assert parsed["document"] == "# 稿"


# —— 5. 人工修订 S07：清单跟着改过的正文走 ────────────────────────────

def test_revision_sync_s07_updates_manifest_from_edited_document():
    """改了 S07 正文里的提示词 ⇒ 清单里的 prompt 也要跟着变。"""
    from core.film_bridge import revision_sync

    original = ("### char_amo｜阿默·静默司机\n\n"
                "- 类别：角色资产\n"
                "- 状态 ID：default\n"
                "- 来源场次：S1\n"
                "- 提示词：\n  旧提示词\n")
    edited = original.replace("旧提示词", "作者改过的提示词")
    payload = {"document": original,
               "asset_manifest": {"locked": False, "entries": [{
                   "asset_id": "char_amo", "label": "阿默·静默司机",
                   "category": "character", "state_id": "default",
                   "scenes": ["S1"], "prompt": "旧提示词",
                   "origin": "SYSTEM_AUTO", "approval": "pending"}]}}
    new_payload, changed = revision_sync.sync_structured_fields(
        "S07", edited, payload)
    entries = new_payload["asset_manifest"]["entries"]
    assert len(entries) == 1
    assert entries[0]["prompt"] == "作者改过的提示词"
    assert changed
