"""人工修订后**把结构化字段重新对齐**修订稿 —— 消掉「一个产物两套数字」。

== 为什么需要这个模块 ==

`manual_revision_api.revise_stage_document` 原来的口径是「只改 `document`，
结构化字段原样复制」。那是在**没有 `document` 的年代**成立的口径：那时结构化
字段就是唯一正文，改它才有意义。

加了 `document`（完整交付稿）之后这条口径就反了：
用户读的是、审的是、改的是 `document`；而**下游只读结构化字段**
（`generation._scene_budgets` 读 `scenes[].duration_budget_sec`，
**从不读 `document`**）。于是「保存并采用」之后：

* 产物内部自相矛盾 —— `document` 写 15 秒、`scenes[]` 仍写 18 秒；
* 下游拿到的是**修订前**的旧值 ⇒ 用户的修改对下游**完全无效**；
* 右栏（读 `current` 的 `document`）显示新值，而下游产物用旧值 ⇒ 两边不同步。

== 口径 ==

1. **document 是权威**：修订后的 `document` 是用户亲手改的内容 ⇒ 结构化字段
   必须**从它重新抽取**，而不是原样抄旧稿。
2. **能抽才抽**：只抽取**契约里有对应结构化字段**的内容，且必须**逐字取自
   document**（不臆造、不改写）。抽不出来的字段保持原值。
3. **抽到 ⇒ 落进 payload**；抽出来的值与旧值不同 ⇒ 记 `revised_fields`，
   便于前端提示「结构化字段已随正文更新」。
4. **抽不出对应结构化字段的阶段**（如 S02 角色圣经）⇒ 结构化字段原样保留，
   **不猜、不覆盖**（用户改的是正文，不是角色表）。

== fail-closed ==

* document 里**解析不出**该阶段需要的结构化值（且旧稿本来有值）⇒
  **不静默保留旧值**：抛 `RevisionSyncError`，由调用方返回 409，
  明确告诉用户「正文里的场次时长无法解析，未落稿」。
  宁可让用户改对，也不要存一份自相矛盾的稿。
"""
from __future__ import annotations

import re

__all__ = ["RevisionSyncError", "sync_structured_fields"]


class RevisionSyncError(Exception):
    """修订稿与结构化字段无法对齐 —— 调用方应拒绝落稿并把原因回给用户。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


#: `| 场2 | 内景. … | 老陈、… | 15秒 | … | … |` —— 分场总表整行。
_SCENE_ROW = re.compile(
    r"^\s*\|\s*场\s*(?P<index>\d+)\s*\|(?P<rest>.*)$")
#: 单元格里的「15秒」。
_SECONDS = re.compile(r"(?P<value>\d+(?:\.\d+)?)\s*秒")


def _split_cells(row: str) -> list[str]:
    """把 markdown 表格行拆成单元格（去首尾 `|`）。"""
    cells = row.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def _scene_rows(document: str) -> dict[int, list[str]]:
    """从分场总表里取出「场次号 → 单元格列表」。

    只认**表格行**（以 `|` 开头、以 `|` 结尾）且首格是 `场N` ⇒ 不误抓
    「### 场1. …（预计10秒）」这类小节标题。
    """
    out: dict[int, list[str]] = {}
    for line in (document or "").splitlines():
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        m = _SCENE_ROW.match(stripped)
        if not m:
            continue
        out[int(m.group("index"))] = _split_cells(m.group("rest"))
    return out


def _duration_from_cells(cells: list[str]) -> float | None:
    """从分场总表的单元格里找「预计场次时长」。

    该列的位置随表格列序而变 ⇒ **按内容找**：第一个含「N秒」的单元格。
    （走位/情绪转折是长句，不会含「N秒」；时空里也不会。）
    """
    for cell in cells:
        m = _SECONDS.search(cell)
        if m:
            try:
                value = float(m.group("value"))
            except ValueError:
                continue
            if value > 0:
                return value
    return None


def _sync_s04_scenes(document: str, scenes: list) -> tuple[list, list[str]]:
    """按修订稿的分场总表回写 `scenes[].duration_budget_sec`。

    **只改时长** —— 时空/人物/走位等字段在 document 里的表述与结构化字段
    不是一一对应（走位与情绪转折在正文里被合并进一个键），不在此处臆造。
    """
    rows = _scene_rows(document)
    if not rows:
        raise RevisionSyncError(
            "s04_scenes_unparsable",
            "修订稿里找不到分场总表（`| 场N | … |` 表格行）—— 无法把场次时长"
            "对齐到结构化字段，未落稿。请保留分场总表后再保存。")

    changed: list[str] = []
    out: list = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            out.append(sc)
            continue
        index = i + 1
        cells = rows.get(index)
        if cells is None:
            raise RevisionSyncError(
                "s04_scene_missing_in_document",
                "修订稿的分场总表里没有「场%d」—— 与结构化字段的场次数量不一致，"
                "未落稿。" % index)
        seconds = _duration_from_cells(cells)
        if seconds is None:
            raise RevisionSyncError(
                "s04_scene_duration_unparsable",
                "修订稿里「场%d」的时长无法解析（找不到「N秒」）—— 未落稿。"
                % index)
        new_sc = dict(sc)
        old = sc.get("duration_budget_sec")
        new_sc["duration_budget_sec"] = seconds
        if old != seconds:
            changed.append("scenes[%d].duration_budget_sec: %s → %s"
                           % (i, old, seconds))
        out.append(new_sc)
    return out, changed


def sync_structured_fields(stage_id: str, document: str, payload: dict) -> tuple[dict, list[str]]:
    """把修订稿的 `document` 对齐到结构化字段。

    返回 `(新 payload, 变更说明列表)`；抛 `RevisionSyncError` 表示**对齐不了**，
    调用方必须拒绝落稿（fail-closed）。
    """
    new_payload = dict(payload)
    changed: list[str] = []

    if stage_id == "S04":
        scenes = new_payload.get("scenes")
        if isinstance(scenes, list) and scenes:
            new_scenes, changed = _sync_s04_scenes(document, scenes)
            new_payload["scenes"] = new_scenes

    elif stage_id == "S07":
        # 资产清单跟着改过的正文走（否则「改了稿、清单还是旧的」⇒
        # 下游与画布拿到的是旧提示词）。
        # `merge_block_into_manifest` 的口径：块在 ⇒ 块为准（正文覆盖同条）；
        # 块不在 ⇒ 从正文回填（旧稿迁移路径）。
        from . import asset_manifest as manifest_mod
        try:
            new_payload, asset_changes = manifest_mod.merge_block_into_manifest(
                dict(new_payload, document=document))
        except manifest_mod.AssetBlockError as exc:
            raise RevisionSyncError(
                "s07_asset_block_invalid",
                "改后的稿里资产表不合法：%s" % exc.reason_text)
        changed.extend(asset_changes)

    return new_payload, changed
