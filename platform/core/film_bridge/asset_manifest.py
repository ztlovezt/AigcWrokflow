"""S07 图像资产的**机器可读清单** —— 从完整交付稿里抽出资产条目。

== 为什么需要这个 ==

洋子的 07 阶段在完整交付稿末尾带一个 ```` ```yoko-assets ```` 块
（JSON 数组），每项 `{id, label, kind, stateId, scenes, descriptor, prompt}`。
平台据此**判定这份稿是不是合格的 07 稿**（`gD`：恰好一个块、每项有
string 的 `id`、`kind ∈ {character, scene, prop, shotFrame}`），也据此把
资产写进画布生成节点。

我方原先只有「Markdown 正文 + 塞几条没有信息量的 `asset_manifest.entries`」：
信息**只存在于正文**，结构化字段里没有 `prompt`/`label`/`scenes` ⇒
下游（S08/S09）与画布都拿不到可用信息。本模块把正文里的机器可读块
解析出来，**并与模型直接给的 `asset_manifest.entries` 合并**（模型给的
优先，块里补齐缺的）。

== 口径 ==

1. **块是可选输入，但一旦存在就是权威**：模型既给了 `asset_manifest.entries`
   又给了 ```` ```yoko-assets ```` 块时，**块里的 `prompt`/`label`/`scenes`
   覆盖同 `asset_id` 的对应字段**（正文是作者实际看到、实际改过的那份）。
2. **块的字段名按洋子口径映射**：`id→asset_id`、`kind→category`、
   `stateId→state_id`、`scenes→scenes`、`descriptor→descriptor`、`prompt→prompt`。
3. **同 id 不同状态**：洋子把 id 改成 `${id}--${stateId}`（`zq`）。
   我方照此处理 ⇒ 同一角色的「默认态/亮环态」是两条资产、**共用 asset_id**
   但 `state_id` 不同，且不与别的资产撞号。
4. **解析不出来不是失败**：块缺失/坏 JSON ⇒ 返回空清单与原因，
   由调用方按阶段纪律决定是否 fail-closed（出稿路径 fail-closed，
   人工修订路径只提示）。**不臆造**资产。
"""
from __future__ import annotations

import json
import re

__all__ = [
    "AssetBlockError",
    "parse_asset_block",
    "parse_document_assets",
    "document_asset_categories",
    "merge_block_into_manifest",
    "KIND_TO_CATEGORY",
    "CATEGORIES",
]

#: 洋子的 ```` ```yoko-assets ```` 块
_BLOCK = re.compile(r"```yoko-assets\s*\n([\s\S]*?)```")

#: 洋子的四类资产 → 我方 `category`
KIND_TO_CATEGORY = {
    "character": "character",
    "scene": "scene",
    "prop": "prop",
    "shotFrame": "shotFrame",
}

#: 我方 `asset_manifest.entries[].category` 的合法取值
CATEGORIES = ("character", "scene", "prop", "storyboard", "shotFrame")


class AssetBlockError(Exception):
    """块存在但**不合法**（结构坏 / 字段缺 / 分类非法 / id 重复）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _slot_id(asset_id: str, state_id: str, *, multi_state: bool) -> str:
    """资产状态的合成 ID（洋子 `zq` 口径）。

    * 一个资产**只有一种状态** ⇒ 槽位就是 `asset_id`；
    * 一个资产有**多种状态** ⇒ 全部用 `${asset_id}--${state_id}`（含 `default` 态），
      否则同一资产的不同状态会撞成同一个槽位。

    ⚠️ 洋子的判据是「**这个 id 出现了几次**」，不是「这一条是不是 default」——
    实测：同一角色的 `default` 与 `ring-lit` 两条，default 那条也会变成
    `char_amo--default`。前端 `stageAssets.assetSlotId` 用的是同一口径。
    """
    if not multi_state:
        return asset_id
    return "%s--%s" % (asset_id, state_id or "default")


def parse_document_assets(document: str) -> list[dict]:
    """从**正文**回填资产条目（`yoko-assets` 块的旧稿迁移路径）。

    == 为什么需要 ==

    2026-12-16 之前出的 07 稿**没有**机器可读块，但正文里已经有规整的
    中文资产小节（实测 artifact 461）：

    ```
    ### CHR-S04-01｜老陈｜出租车司机

    - 类别：角色资产
    - 状态 ID：CHR-S04-01-STATUS-01
    - 来源场次：S04-S01—S04-S04
    - 参考依据：S06 压力测试报告 v001
    - 视觉描述：52 岁男性，夜班出租车司机……
    - 提示词：
      一张电影角色设定图，三张同一个人的影棚级摄影照片并排排列……
    ```

    这份稿在旧口径下**信息是齐的**（只是没进结构化字段）⇒ 不能因为
    缺块就让它无法「采用本稿到画布」。本函数把正文回填成清单条目。

    == 口径 ==

    * 标题：`### <稳定ID>｜<可读名>｜<别名>`（分隔符全角竖线；也接受半角 `|`），
      标题里带 `（stateId: xxx｜来源：…）` 的形式也认；
    * 字段行：`- 类别：` / `- 状态 ID：` / `- 来源场次：` / `- 提示词：`
      （描述字段三选一：`- 视觉描述：` / `- 空间描述：` / `- 道具描述：`）；
    * `- 提示词：` 的值**可跨多行**（下一行不以 `- ` 开头就并入提示词）；
    * 类别映射：`角色资产→character`、`场景资产→scene`、`道具资产→prop`、
      `分镜图／分镜资产→storyboard`。

    == 边界 ==

    * 只回填**有提示词**的条目 —— 没有提示词的资产对画布无用；
    * 解析不到就是解析不到，**不臆造**：返回空列表；
    * 这条路径是**迁移兼容**，不是常态入口：新稿一律以 `yoko-assets` 块为准。
    """
    text = document or ""
    if not text:
        return []

    # ⚠️ 先把**围栏块**（含 ```yoko-assets ```）剔除 —— 否则块里的 JSON 行
    #    会被当成正文提示词的续行吃掉（实测：`提示词` 会一路吞到块末尾）。
    text = re.sub(r"```[\s\S]*?```", "\n", text)

    entries: list[dict] = []
    #: 正则：一条资产小节从 `### ` 标题开始，到下一个 `### ` 或 `## ` 结束
    sections = re.split(r"^###\s+", text, flags=re.M)[1:]
    for section in sections:
        lines = section.splitlines()
        if not lines:
            continue
        title = lines[0].strip()
        # 去掉标题里的括号补充（stateId / 来源）
        title = re.sub(r"（[^）]*）", "", title).strip()
        parts = [part.strip() for part in re.split(r"[｜|]", title) if part.strip()]
        if not parts:
            continue
        asset_id = parts[0]
        label = parts[1] if len(parts) > 1 else parts[0]

        category = ""
        state_id = ""
        scenes: list[str] = []
        descriptor = ""
        prompt = ""
        reading_prompt = False
        for line in lines[1:]:
            if reading_prompt:
                # 提示词可跨多行；下一条 `- 字段：` 行或围栏开始就结束
                if re.match(r"^\s*-\s*[^\s：:]{1,12}[：:]", line) or line.strip().startswith("```"):
                    reading_prompt = False
                else:
                    prompt += ("\n" if prompt else "") + line.strip()
                    continue
            match = re.match(r"^\s*[-*]\s*([^：:]{1,12})[：:]\s*(.*)$", line)
            if not match:
                continue
            key, value = match.group(1).strip(), match.group(2).strip()
            if key in ("类别", "类型"):
                category = _category_from_cn(value)
            elif key in ("状态 ID", "状态ID", "状态"):
                state_id = value
            elif key in ("来源场次", "适用场次", "场次"):
                scenes = _scenes_from_cn(value)
            elif key in ("视觉描述", "空间描述", "道具描述", "描述", "描述符"):
                descriptor = value
            elif key in ("提示词", "生成提示词"):
                prompt = value
                reading_prompt = True
        if not prompt.strip():
            continue
        if not category:
            continue
        entries.append({
            "asset_id": asset_id,
            "label": label,
            "category": category,
            "state_id": state_id or "default",
            "scenes": scenes,
            "descriptor": descriptor,
            "prompt": prompt.strip(),
        })

    # 同一 asset_id 出现多次 ⇒ 多状态资产 ⇒ 槽位一律带 `--stateId`。
    id_counts: dict[str, int] = {}
    for entry in entries:
        id_counts[entry["asset_id"]] = id_counts.get(entry["asset_id"], 0) + 1
    for entry in entries:
        entry["slot_id"] = _slot_id(entry["asset_id"], entry["state_id"],
                                    multi_state=id_counts[entry["asset_id"]] > 1)
    return entries


def _category_from_cn(value: str) -> str:
    """中文类别 → 我方 `category`。"""
    text = (value or "").strip()
    if "角色" in text:
        return "character"
    if "场景" in text or "环境" in text:
        return "scene"
    if "道具" in text:
        return "prop"
    if "分镜" in text:
        return "storyboard"
    return ""


def document_asset_categories(document: str) -> dict[str, str]:
    """从**正文资产小节**取每条资产的类别（`asset_id` → `category`）。

    == 为什么需要它 ==
    ``yoko-assets`` 块里的 ``kind`` 由模型填写，**可能把分镜图写成 ``prop``**
    （实测 artifact 465：正文写着「## 四、分镜图 / Storyboard Frames」+
    「- 类别：分镜图」，块里却是 ``"kind":"prop"``）⇒ 清单里分镜图变成道具，
    画布同步后标签、镜头表与逐镜关联全按道具处理。
    正文小节是**作者可见的权威表述** ⇒ 分类以正文为准。

    与 ``parse_document_assets`` 的区别：这里**不要求有提示词** ——
    分镜图小节给的是「- 类别：」「- 来源场次：」「- 用途：」，提示词在块里。
    """
    text = document or ""
    if not text:
        return {}
    # 剔除围栏块，避免块里的 JSON 行被当成正文小节。
    text = re.sub(r"```[\s\S]*?```", "\n", text)
    out: dict[str, str] = {}
    for section in re.split(r"^###\s+", text, flags=re.M)[1:]:
        lines = section.splitlines()
        if not lines:
            continue
        title = re.sub(r"（[^）]*）", "", lines[0].strip())
        parts = [part.strip() for part in re.split(r"[｜|]", title) if part.strip()]
        if not parts:
            continue
        asset_id = parts[0]
        for line in lines[1:]:
            match = re.match(r"^\s*[-*]\s*([^：:]{1,12})[：:]\s*(.*)$", line)
            if not match:
                continue
            key, value = match.group(1).strip(), match.group(2).strip()
            if key not in ("类别", "类型"):
                continue
            category = _category_from_cn(value)
            if category:
                out[asset_id] = category
            break
    return out


def _scenes_from_cn(value: str) -> list[str]:
    """「S04-S01—S04-S04」/「S1、S2」⇒ 场次数组。

    ⚠️ 场次编号本身**可以带连字符**（`S04-S01` 是一个场次，不是范围）。
    只有「场次—场次」（中间是破折号）才是区间 ⇒ 取两端。
    """
    text = (value or "").strip()
    if not text:
        return []
    parts = [part.strip() for part in re.split(r"[、,，\s/]+", text) if part.strip()]
    scene = r"[A-Za-z]+\d+(?:-[A-Za-z]+\d+)?"
    out: list[str] = []
    for part in parts:
        match = re.match(r"^(%s)\s*[—–~]\s*(%s)$" % (scene, scene), part)
        if match:
            out.extend([match.group(1), match.group(2)])
        else:
            out.append(part)
    return out


def parse_asset_block(document: str) -> tuple[list[dict], list[str]]:
    """解析交付稿里的 ```` ```yoko-assets ```` 块。

    返回 `(资产条目列表, 问题列表)`：
    * 块**不存在** ⇒ `([], [])`（不是错误，由调用方决定是否拦）；
    * 块**存在但坏了** ⇒ 抛 `AssetBlockError`（fail-closed，不放行半截数据）。
    """
    text = document or ""
    blocks = _BLOCK.findall(text)
    if not blocks:
        return [], []
    if len(blocks) > 1:
        raise AssetBlockError(
            "asset_block_duplicated",
            "完整稿中有多份 yoko-assets 资产表，请明确最终版本后再确认。")

    try:
        raw = json.loads(blocks[0])
    except ValueError as exc:
        raise AssetBlockError("asset_block_invalid_json",
                              "yoko-assets 块不是合法 JSON：%s" % exc)
    if not isinstance(raw, list) or not raw:
        raise AssetBlockError("asset_block_not_array",
                              "yoko-assets 块必须是非空数组。")

    out: list[dict] = []
    seen: set[str] = set()
    # 同一个 id 出现多次 ⇒ 多状态资产 ⇒ 槽位一律带 `--stateId`（洋子口径）。
    id_counts: dict[str, int] = {}
    for item in raw:
        if isinstance(item, dict):
            asset_id = str(item.get("id") or "").strip()
            if asset_id:
                id_counts[asset_id] = id_counts.get(asset_id, 0) + 1
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise AssetBlockError("asset_item_not_object",
                                  "yoko-assets 第 %d 项不是对象。" % (index + 1))
        asset_id = str(item.get("id") or "").strip()
        if not asset_id:
            raise AssetBlockError("asset_item_missing_id",
                                  "yoko-assets 第 %d 项缺 id。" % (index + 1))
        kind = str(item.get("kind") or "").strip()
        category = KIND_TO_CATEGORY.get(kind)
        if category is None:
            raise AssetBlockError(
                "asset_item_bad_kind",
                "yoko-assets 第 %d 项的 kind=%r 非法（只能是 character / scene / prop / shotFrame）。"
                % (index + 1, kind))
        state_id = str(item.get("stateId") or "default").strip() or "default"
        scenes = item.get("scenes")
        scenes = [str(s).strip() for s in scenes if str(s).strip()] if isinstance(scenes, list) else []
        prompt = str(item.get("prompt") or "").strip()
        if not prompt:
            raise AssetBlockError(
                "asset_item_missing_prompt",
                "yoko-assets 第 %d 项（%s）缺 prompt —— 每条资产都要有完整的独立图片生成提示词。"
                % (index + 1, asset_id))
        label = str(item.get("label") or "").strip() or asset_id
        descriptor = str(item.get("descriptor") or "").strip()

        slot_id = _slot_id(asset_id, state_id,
                           multi_state=id_counts.get(asset_id, 0) > 1)
        if slot_id in seen:
            raise AssetBlockError(
                "asset_item_duplicated",
                "资产编号重复：%s（同 id 同状态出现两次），未确认。" % slot_id)
        seen.add(slot_id)

        out.append({
            "asset_id": asset_id,
            "label": label,
            "category": category,
            "state_id": state_id,
            "scenes": scenes,
            "descriptor": descriptor,
            "prompt": prompt,
            # 与模型直给的 entries 合并时用：块里的合成 ID
            "slot_id": slot_id,
        })
    return out, []


def merge_block_into_manifest(payload: dict) -> tuple[dict, list[str]]:
    """把块里的资产合并进 `payload["asset_manifest"]["entries"]`。

    * 模型直给的条目**保留**（它们带 `origin` / `approval` 等治理字段）；
    * 块里**补齐**模型没给的字段（`label`/`state_id`/`scenes`/`descriptor`/`prompt`）；
    * 块里**覆盖**模型的 `prompt`/`label`/`scenes`/`descriptor`/`state_id`
      （正文是作者看到的、可能改过的那份 ⇒ 更权威）；
    * 块里有、模型没给 ⇒ **新增**条目（治理字段按「系统自动候选」填）。

    返回 `(新 payload, 变更说明)`；块缺失 ⇒ 原样返回。
    """
    new_payload = dict(payload)
    manifest = new_payload.get("asset_manifest")
    if not isinstance(manifest, dict):
        manifest = {"entries": [], "locked": False}
    entries = manifest.get("entries")
    entries = [dict(e) for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []

    items, _ = parse_asset_block(new_payload.get("document") or "")
    if not items:
        # 块缺失 ⇒ **旧稿迁移路径**：从正文的中文资产小节回填。
        # 旧稿（2026-12-16 前）没有块，但正文的资产信息是齐的
        # （实测 artifact 461）⇒ 不该因为缺块就让它无法上画布。
        items = parse_document_assets(new_payload.get("document") or "")
        if not items:
            return new_payload, []
    else:
        # 块在 ⇒ **正文也要回填**，因为作者改的是正文（正文才是权威）。
        # 合并时块覆盖正文（块是正文回填后的机器副本，应一致）。
        from_doc = parse_document_assets(new_payload.get("document") or "")
        if from_doc:
            by_key = {(item["asset_id"], item["state_id"]): item for item in from_doc}
            for item in items:
                src = by_key.get((item["asset_id"], item["state_id"]))
                if not src:
                    continue
                for key in ("label", "prompt", "descriptor", "scenes"):
                    if src.get(key):
                        item[key] = src[key]
        # 分类以**正文小节**为准（块里的 kind 由模型写，可能把分镜图写成 prop）。
        # 正文回填路径拿不到分镜图（其小节没有「- 提示词：」行）⇒ 单独取类别。
        doc_categories = document_asset_categories(new_payload.get("document") or "")
        for item in items:
            category = doc_categories.get(item["asset_id"])
            if category:
                item["category"] = category

    by_slot: dict[str, dict] = {}
    by_asset: dict[str, dict] = {}
    # 多状态判定要看**整体**（块里 + 已有清单里）⇒ 先统计每个 asset_id 的状态数。
    state_counts: dict[str, set[str]] = {}
    for entry in entries:
        asset_id = str(entry.get("asset_id") or "").strip()
        if asset_id:
            state_counts.setdefault(asset_id, set()).add(
                str(entry.get("state_id") or "default").strip() or "default")
    for item in items:
        state_counts.setdefault(item["asset_id"], set()).add(item["state_id"])
    for entry in entries:
        asset_id = str(entry.get("asset_id") or "").strip()
        state_id = str(entry.get("state_id") or "default").strip() or "default"
        slot = _slot_id(asset_id, state_id,
                        multi_state=len(state_counts.get(asset_id, set())) > 1)
        by_slot[slot] = entry
        # 兜底索引：按 asset_id 找 —— 旧稿的条目没有 state_id，
        # 槽位算出来可能与正文回填的条目对不上（实测 artifact 461）。
        by_asset.setdefault(asset_id, entry)

    changed: list[str] = []
    for item in items:
        slot = item["slot_id"]
        existing = by_slot.get(slot)
        if existing is None:
            # 槽位对不上 ⇒ 按 asset_id 兜底（旧稿条目缺 state_id 的情形）
            existing = by_asset.get(item["asset_id"])
        if existing is None:
            entries.append({
                "asset_id": item["asset_id"],
                "label": item["label"],
                "category": item["category"],
                "state_id": item["state_id"],
                "scenes": item["scenes"],
                "descriptor": item["descriptor"],
                "prompt": item["prompt"],
                "origin": "SYSTEM_AUTO",
                "approval": "pending",
                "approved_by": "",
            })
            changed.append("新增资产 %s（%s）" % (slot, item["label"]))
            continue
        for key in ("label", "state_id", "scenes", "descriptor", "prompt", "category"):
            value = item[key]
            if existing.get(key) != value:
                changed.append("%s.%s 已按 yoko-assets 块更新" % (slot, key))
                existing[key] = value

    new_manifest = dict(manifest)
    new_manifest["entries"] = entries
    new_payload["asset_manifest"] = new_manifest
    return new_payload, changed
