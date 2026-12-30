"""**S09 第 3 轮：与 07 图像资产的关联**（洋子口径）。

== 为什么必须有这一步 ==
洋子的 S09 正式提示词**不是凭空写的**：每个生成单元都要**关联 07 已采用的图像资产**，
再按「这个单元实际有几张可用参考图」决定**用哪种模型格式**：

* **六段·多参考格式**（Ref2VA）：单元里有**已采用的角色参考图** ⇒ 用
  `<Picture 1>` 作**身份参考**，写 ``subject_definitions`` /
  ``summary`` / ``retention_analysis`` / ``detailed_description`` /
  ``overall_soundscape`` / ``non_diegetic_music``；
* **三段·文生格式**（T2VA 等）：单元里没有可喂的角色参考图 ⇒ 写
  ``integrated_multimodal_description`` / ``overall_soundscape`` /
  ``non_diegetic_music``，并标「视觉未验证」。

== 喂图纪律（洋子 ``reference-materials.md`` 逐字口径）==
* **不强制每镜首帧**；
* **人物图不代表本镜构图** ⇒ 角色参考图只负责**身份**，不负责**本镜画面**；
* **不得同时把同一张图片既当身份参考又含糊地当作首帧**；
* **未采用的资产只登记为「计划」**，不能标「已生图」，也**不能**喂图；
* 分镜图 / 场景图 / 道具图**只登记在资产清单里**（``assetIds``），
  **不**冒充首帧喂图 —— 除非作者明确要求严格首帧。

== 资产数据来源 ==
``core_assetidentity``（项目级身份）→ ``core_assetrevision``（版本，含图片 ``path``）
→ ``core_assetselection``（选版，``is_active=1`` 才是**已采用**）。
"""
from __future__ import annotations

import re
from typing import Any

#: 资产类别 → **唯一职责**（洋子口径：每张素材只承担一个职责）。
ASSET_ROLES: dict[str, str] = {
    "character": "身份参考",
    "scene": "场景锚点",
    "prop": "道具状态",
    "storyboard": "分镜构图依据",
}

#: 只有**角色参考图**可以喂给模型当身份参考（``<Picture N>``）。
#:
#: == 为什么分镜图不喂 ==
#: 洋子口径：人物图不代表本镜构图；同一张图片不得既当身份参考又当首帧。
#: 分镜图与「本镜第 0 秒」是否一致**未经验证** ⇒ 只能登记为构图依据，不能喂。
FEEDABLE_CATEGORIES = ("character",)

#: 洋子的**素材方式**取值。
MODE_REFERENCE = "reference_generation"   # 有已采用角色参考图 ⇒ 六段·多参考
MODE_TEXT = "text_generation"             # 无可用参考图 ⇒ 三段·文生

#: 洋子的**格式名**（交付稿里单元标题用这个）。
FORMAT_REFERENCE = "六段·多参考格式"
FORMAT_TEXT = "三段·文生格式"

#: **分镜图**的资产类别（洋子口径：资产槽 ``kind == "shotFrame"``；我方清单里
#: 用 ``storyboard``，两者都指「分镜图」）。
STORYBOARD_CATEGORIES = ("storyboard", "shotFrame")

#: 参考图喂给模型的**规范顺序**（同类别内保持 07 清单的先后）。
#:
#: == 为什么必须固定这条顺序 ==
#: 提示词里的 ``<Picture N>`` 指的就是**喂图顺序**里的第 N 张
#: （MiniMax H3：``ref_image_0 → <Picture 1> → ref_image_1 → <Picture 2> …``）。
#: 平台提示词口径固定「``<Picture 1>`` = 身份参考」⇒ **角色卡必须排第一**；
#: 否则模型把第 1 张图当身份参考，实际喂进去的却是场景图 ⇒ **身份与画面错位**
#: （实测：按 07 清单原序喂图，成片人物与角色卡差别很大）。
FEED_ORDER_CATEGORIES = ("character", "scene", "prop", "storyboard")


def ordered_feed_assets(assets: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """按**规范顺序**排列参考图（顺序即 ``<Picture N>`` 编号）。

    * **身份参考（角色卡）排第一** —— 平台提示词固定用 ``<Picture 1>`` 作身份参考；
    * 其余按 ``角色 → 场景 → 道具 → 分镜图`` 固定类别序；
    * 同类别内保持 07 清单的先后（``sorted`` 稳定 ⇒ 同样输入必得同样顺序）。
    """
    items = [asset for asset in (assets or []) if isinstance(asset, dict)]

    def rank(asset: dict[str, Any]) -> int:
        category = str(asset.get("category") or "")
        if asset.get("identity_ref") or category in FEEDABLE_CATEGORIES:
            return 0
        try:
            return 1 + FEED_ORDER_CATEGORIES.index(category)
        except ValueError:
            return 1 + len(FEED_ORDER_CATEGORIES)

    return sorted(items, key=rank)


def feedable_assets(assets: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """**真正能喂给模型**的参考图（图片文件真实存在）—— 按规范顺序。

    只有这些图会占用 ``ref_image_N`` 槽位 ⇒ ``<Picture N>`` 的编号只按它们数。
    """
    return [asset for asset in ordered_feed_assets(assets) if asset.get("has_image")]


def load_project_assets(project_id: str) -> list[dict[str, Any]]:
    """读本项目**已采用**的图像资产（S07 图像资产的真实产物）。

    返回每项：
    ``{"asset_id", "category", "label", "scenes", "state_id", "adopted",
    "image_path", "role", "identity_ref"}``

    * ``adopted`` = 有 ``is_active=1`` 的选版（**人工采用**）；
    * ``image_path`` = 该选版对应的图片文件（没有就为空 ⇒ 不能喂图）；
    * ``identity_ref`` = 能否作身份参考喂图（角色类 + 已采用 + 有图片）。
    """
    from core.models import (
        AssetIdentity,
        AssetRevision,
        AssetSelection,
    )

    out: list[dict[str, Any]] = []
    identities = AssetIdentity.objects.filter(project_id=project_id).order_by("id")
    for ident in identities:
        revisions = {
            r.id: r for r in AssetRevision.objects.filter(identity_id=ident.id)
        }
        selection = (
            AssetSelection.objects.filter(identity_id=ident.id, is_active=True)
            .order_by("-id")
            .first()
        )
        revision = revisions.get(selection.revision_id) if selection else None
        image_path = str(getattr(revision, "path", "") or "")
        category = str(ident.category or "")
        adopted = bool(selection and revision and image_path)
        out.append({
            "asset_id": str(ident.asset_key or ""),
            "category": category,
            "label": str(ident.display_name or ""),
            "scenes": _identity_scenes(ident),
            "state_id": "",
            "adopted": adopted,
            "image_path": image_path if adopted else "",
            # **图片是否真实存在**（路径对应的文件在不在磁盘上）。
            # == 为什么需要 ==
            # 洋子口径：只写**实际存在的**素材。资产表里「已采用」不等于
            # 「图片文件真的在」⇒ 模型若拿到的是「已采用但没文件」的资产，
            # 会写「实际图像尚未提供」这种话 ⇒ 与事实不符。
            "has_image": adopted and _image_file_exists(image_path),
            "role": ASSET_ROLES.get(category, "参考素材"),
            "identity_ref": adopted and category in FEEDABLE_CATEGORIES,
        })
    return out


def adopted_assets_with_manifest(project_id: str) -> list[dict]:
    """项目**已采用**的图像资产 + S07 锁稿清单的场次归属（分类已按正文修正）。

    == 为什么先修清单 ==
    S07 锁稿的 ``yoko-assets`` 块里，模型可能把分镜图的 ``kind`` 写成 ``prop``
    （实测 artifact 465）⇒ 清单里分镜图变道具。``merge_block_into_manifest``
    会用**正文小节**的分类校正它 ⇒ 这里必须先过一遍再读清单。
    """
    from . import asset_manifest as manifest_mod

    project_assets = load_project_assets(project_id)
    entries: list[dict] = []
    from . import revisions
    artifact = revisions.current_stage_artifact(project_id, "S07")
    body = None
    if artifact is not None:
        meta = artifact.meta if isinstance(artifact.meta, dict) else {}
        body = meta.get("payload") if isinstance(meta.get("payload"), dict) else None
    if isinstance(body, dict):
        fixed, _ = manifest_mod.merge_block_into_manifest(dict(body))
        manifest = fixed.get("asset_manifest")
        if isinstance(manifest, dict) and isinstance(manifest.get("entries"), list):
            entries = manifest["entries"]
    return merge_manifest_assets(entries, project_assets)


def build_reference_map_from_assets(adopted: list[dict]) -> dict[str, Any]:
    """用**真实的已采用资产**构造 `reference_map`（洋子口径的素材方式登记）。

    * `mode`：有已采用的**角色参考图** ⇒ ``reference_generation``；否则 ``text_generation``。
    * 每项写 **唯一职责**（洋子：一张素材只承担一个职责）。
    * `visual_verified`：本轮**未读图核对** ⇒ 一律 False（不得声称已验轴线）。
    """
    assets: list[dict] = []
    has_identity = False
    # **规范顺序**（身份参考排第一）—— 与逐镜 references、提示词 <Picture N> 同源。
    for asset in ordered_feed_assets(adopted):
        if not isinstance(asset, dict):
            continue
        aid = str(asset.get("asset_id") or "")
        if not aid:
            continue
        category = str(asset.get("category") or "")
        role = str(asset.get("role") or "参考素材")
        if category in FEEDABLE_CATEGORIES:
            has_identity = True
        assets.append({
            "asset_id": aid,
            "type": category,
            "sole_duty": role,
            "must_keep": str(asset.get("descriptor") or "") or str(asset.get("label") or ""),
            "must_not_affect": "不得影响镜头顺序、景别、机位、运镜与时长",
        })
    storyboards = [item["asset_id"] for item in assets
                   if item["type"] in STORYBOARD_CATEGORIES]
    note = ("本场已采用 %d 项图像资产；分镜图 %s 只承担「分镜构图依据」，"
            "**不冒充首帧**；本轮未对图片内容做人工核验 ⇒ 视觉未验证。"
            % (len(assets), "、".join(storyboards) if storyboards else "无"))
    return {
        "mode": MODE_REFERENCE if has_identity else MODE_TEXT,
        "assets": assets,
        "visual_verified": False,
        "note": note,
    }


def apply_reference_facts(payload: dict[str, Any], adopted: list[dict]) -> dict[str, Any]:
    """把**真实已采用资产**落到 payload（逐镜 references / storyboard_asset_ids /
    reference_map / 主正文第六节）—— 第 1 轮归一化与第 3 轮编译写回共用同一份逻辑。
    """
    out = dict(payload)
    shots = out.get("shots") if isinstance(out.get("shots"), list) else []
    shot_assets = map_shot_assets(shots, adopted)
    by_shot = {item["shot_id"]: item for item in shot_assets}
    for shot in shots:
        if not isinstance(shot, dict):
            continue
        mapped = by_shot.get(str(shot.get("shot_id") or ""))
        if not mapped:
            continue
        shot["references"] = mapped["references"]
        shot["asset_ids"] = mapped["asset_ids"]
        shot["storyboard_asset_ids"] = mapped["storyboard_asset_ids"]
        # **真正喂给模型的图**（顺序即 <Picture N>）—— 画布按它连参考图。
        shot["feed_asset_ids"] = mapped["feed_asset_ids"]
    out["reference_map"] = build_reference_map_from_assets(adopted)
    out["document"] = sync_reference_section(
        str(out.get("document") or ""), out["reference_map"], shots)
    cc = out.get("consistency_check")
    if isinstance(cc, dict):
        cc["material_mode_declared"] = (
            "素材方式为 %s；已按真实已采用资产登记唯一职责，分镜图只作分镜构图依据、不冒充首帧；视觉未验证。"
            % out["reference_map"]["mode"])
        if any(str(s.get("prompt_status")) == "compiled" for s in shots if isinstance(s, dict)):
            cc["statement"] = (
                "已完成第 3 轮模型专用提示词编译：各镜头提示词与参考图职责按所选模型格式写入，"
                "分镜图关联已逐镜登记；分镜图只作分镜构图依据、不冒充首帧，视觉未验证。"
            )
    out["document"] = _sync_declarations_and_card(out["document"], shots, out["reference_map"])
    return out


def _sync_declarations_and_card(
    document: str,
    shots: list,
    ref: dict[str, Any],
) -> str:
    """同步正文第八节的素材/正式提示词声明与末尾版本卡（消除旧规划稿的过时声明）。"""
    text = document or ""
    compiled = [s for s in shots if isinstance(s, dict) and s.get("prompt_status") == "compiled"]
    compiled_n = len(compiled)
    prompt_decl = (
        "8. **正式提示词声明**：本稿已完成 %d / %d 镜的正式视频提示词编译（promptStatus＝compiled）；"
        "提示词按所选目标模型格式书写并关联上述参考资产，仍须人工确认后才作为生成输入，不自动提交生成。"
        % (compiled_n, len(shots))
        if compiled else
        "8. **正式提示词声明**：本轮为镜头规划与生成单元候选，shots[].video_prompt 尚未编译；"
        "须完成第 3 轮按目标模型格式的编译并经人工确认后，方可作为生成输入。"
    )
    text = re.sub(r"8\.\s*\*\*正式提示词声明\*\*[^\n]*", prompt_decl, text, count=1)
    boards = sorted({str(b) for s in shots if isinstance(s, dict)
                     for b in (s.get("storyboard_asset_ids") or [])})
    card = "\n".join([
        "【版本卡 · 09 镜头与视频提示词】",
        "状态：%s" % ("正式提示词已编译，待人工确认" if compiled else "镜头规划草稿待人工确认"),
        "素材方式：%s（%s）" % (ref.get("mode") or MODE_TEXT, "视觉未验证"),
        "镜头数：%d ｜ 已编译镜头：%d" % (len(shots), compiled_n),
        "分镜图关联：%s（按场次绑定到镜头，只作分镜构图依据）"
        % ("、".join(boards) if boards else "无"),
    ])
    if "【版本卡" in text:
        text = re.sub(r"【版本卡[\s\S]*$", card + "\n", text)
    else:
        text = text.rstrip() + "\n\n" + card + "\n"
    return text


def render_reference_section(
    reference_map: dict[str, Any] | None,
    shots: list[dict[str, Any]] | None,
) -> str:
    """渲染第六节「素材方式与参考图」正文（**与结构化数据一致**，不再写「没有图片」）。"""
    ref = reference_map if isinstance(reference_map, dict) else {}
    mode = str(ref.get("mode") or MODE_TEXT)
    mode_cn = {
        MODE_REFERENCE: "人物／剧情图参考（reference_generation）",
        MODE_TEXT: "文字生成（text_generation）",
        "strict_first_frame": "严格首帧（strict_first_frame）",
    }.get(mode, mode)
    lines: list[str] = [
        "## 六、素材方式与参考图",
        "",
        "素材方式：**%s**" % mode_cn,
        "",
        "| 资产 ID | 类别 | 唯一职责 | 必须保持 |",
        "|---|---|---|---|",
    ]
    role_cn = {"character": "角色卡", "scene": "场景图", "prop": "道具",
               "storyboard": "分镜图", "shotFrame": "分镜图"}
    label_by_id: dict[str, str] = {}
    for asset in ref.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        aid = str(asset.get("asset_id") or "")
        label_by_id[aid] = aid
        lines.append("| %s | %s | %s | %s |" % (
            aid,
            role_cn.get(str(asset.get("type") or ""), str(asset.get("type") or "—")),
            asset.get("sole_duty") or "参考素材",
            str(asset.get("must_keep") or "—").replace("|", "/")[:120],
        ))
    # 名称映射（给逐镜分镜图对照写「SB-xxx（名称）」）。
    for shot in shots or []:
        for r in (shot.get("references") or []) if isinstance(shot, dict) else []:
            if isinstance(r, dict) and r.get("asset_id"):
                label_by_id.setdefault(str(r["asset_id"]), str(r.get("label") or ""))
                if r.get("label"):
                    label_by_id[str(r["asset_id"])] = str(r["label"])
    lines.append("")
    lines.append("逐镜分镜图对照（分镜图只承担「分镜构图依据」，**不冒充首帧**；本轮未读图核对 ⇒ **视觉未验证**）：")
    lines.append("")
    lines.append("| 镜头 | 本镜分镜图 | 本镜关联的参考资产 |")
    lines.append("|---|---|---|")
    for shot in shots or []:
        if not isinstance(shot, dict):
            continue
        boards = [str(b) for b in (shot.get("storyboard_asset_ids") or [])]
        board_text = "、".join("%s（%s）" % (b, label_by_id.get(b) or "分镜图") for b in boards) or "无（文字构图）"
        others = [str(a) for a in (shot.get("asset_ids") or []) if str(a) not in boards]
        lines.append("| %s | %s | %s |" % (
            shot.get("shot_id") or "—",
            board_text,
            "、".join(others) if others else "—",
        ))
    note = str(ref.get("note") or "")
    if note:
        lines.extend(["", note])
    return "\n".join(lines)


def sync_reference_section(
    document: str,
    reference_map: dict[str, Any] | None,
    shots: list[dict[str, Any]] | None,
) -> str:
    """把主稿正文里的第六节替换为**真实素材**（找不到该标题则追加到文末）。

    == 为什么必须有这一步 ==
    此前 `shots[]` / `reference_map` 已按真实资产回填，但主 `document` 正文里
    第六节仍是模型写的「本轮没有实际采用图片」⇒ **正文与数据自相矛盾**。
    """
    text = document or ""
    section = render_reference_section(reference_map, shots)
    pattern = re.compile(
        r"^##\s*六、素材方式与参考图[^\n]*\n.*?(?=^##\s|\Z)",
        re.M | re.S,
    )
    if pattern.search(text):
        return pattern.sub(section + "\n\n", text, count=1)
    return text.rstrip() + "\n\n" + section + "\n"


def _image_file_exists(image_path: str) -> bool:
    """图片文件是否真实存在（平台根目录相对路径或绝对路径都试）。"""
    if not image_path:
        return False
    import os
    from django.conf import settings

    candidates = [image_path]
    root = str(getattr(settings, "WORKSPACE_ROOT", "") or "")
    if root and not os.path.isabs(image_path):
        candidates.append(os.path.join(root, image_path))
    for path in candidates:
        try:
            if os.path.isfile(path):
                return True
        except OSError:
            continue
    return False


def _identity_scenes(ident) -> list[str]:
    """身份覆盖的场次（从 identity 的 meta 里取；没有就返回空 = 全局资产）。"""
    meta = getattr(ident, "meta", None)
    if not isinstance(meta, dict):
        return []
    scenes = meta.get("scenes")
    if isinstance(scenes, list):
        return [str(s) for s in scenes if s]
    return []


def merge_manifest_assets(
    manifest_entries: list | None,
    project_assets: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """把 S07 ``asset_manifest.entries`` 的**场次归属**并进资产清单。

    == 为什么需要这一步 ==
    ``core_assetidentity`` 里有**图片**（能不能喂图），
    而 S07 的 ``asset_manifest.entries`` 里有**场次归属**（这个资产出现在哪几场）。
    两者按 ``asset_id`` 对齐后，才知道「某个生成单元该关联哪些资产」。

    ⚠️ 以**图片**为准判定是否采用（manifest 可能没有图片路径）；
    manifest 里没有的资产**保留**在清单里但标「计划」。
    """
    by_id = {a["asset_id"]: dict(a) for a in project_assets or []}
    for entry in manifest_entries or []:
        if not isinstance(entry, dict):
            continue
        aid = str(entry.get("asset_id") or "")
        if not aid:
            continue
        item = by_id.get(aid)
        if item is None:
            by_id[aid] = {
                "asset_id": aid,
                "category": str(entry.get("category") or ""),
                "label": str(entry.get("label") or ""),
                "scenes": [str(s) for s in (entry.get("scenes") or []) if s],
                "state_id": str(entry.get("state_id") or ""),
                "adopted": False,
                "image_path": "",
                "has_image": False,
                "role": ASSET_ROLES.get(str(entry.get("category") or ""), "参考素材"),
                "identity_ref": False,
            }
            continue
        # manifest 的场次归属更具体 ⇒ 补进去（图片信息以 identity 表为准）。
        scenes = [str(s) for s in (entry.get("scenes") or []) if s]
        if scenes:
            item["scenes"] = sorted(set(item.get("scenes") or []) | set(scenes))
        if not item.get("label"):
            item["label"] = str(entry.get("label") or "")
        if not item.get("state_id"):
            item["state_id"] = str(entry.get("state_id") or "")
    # **规范顺序**（身份参考排第一）—— 07 清单、09 逐镜 references、提示词 <Picture N> 三处同源。
    return ordered_feed_assets(list(by_id.values()))


def map_unit_assets(
    units: list | None,
    shots: list | None,
    assets: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """按生成单元关联 07 图像资产，并判定该单元的**素材方式与格式**。

    返回每项：
    ``{"unit_id", "scene_ids", "asset_ids", "identity_refs", "material_mode",
    "prompt_format_kind", "note"}``

    == 关联规则 ==
    单元的场次 = 该单元内各镜头的 ``scene_id``（去重）；
    资产的场次 = 资产 ``scenes``；**资产覆盖单元任一场次** ⇒ 该单元关联此资产
    （资产 ``scenes`` 为空 = 全局资产 ⇒ 所有单元都关联）。

    == 喂图判定 ==
    ``identity_refs`` = 该单元关联到的**已采用角色参考图**（可作 ``<Picture 1>``）。
    有 ⇒ 六段·多参考；无 ⇒ 三段·文生（并标「视觉未验证」）。
    """
    shot_scene: dict[str, str] = {}
    for shot in shots or []:
        if not isinstance(shot, dict):
            continue
        sid = str(shot.get("shot_id") or "")
        if sid:
            shot_scene[sid] = str(shot.get("scene_id") or shot.get("scene") or "")
    shot_scene_by_id = shot_scene

    out: list[dict[str, Any]] = []
    for unit in units or []:
        if not isinstance(unit, dict):
            continue
        uid = str(unit.get("unit_id") or "")
        shot_ids = [str(s) for s in (unit.get("shot_ids") or [])]
        scene_ids: list[str] = []
        for sid in shot_ids:
            scene = shot_scene.get(sid, "")
            if scene and scene not in scene_ids:
                scene_ids.append(scene)

        asset_ids: list[str] = []
        identity_refs: list[dict[str, Any]] = []
        planned: list[str] = []
        no_image: list[str] = []
        matched: list[dict[str, Any]] = []
        for asset in assets or []:
            if not isinstance(asset, dict):
                continue
            aid = str(asset.get("asset_id") or "")
            if not aid:
                continue
            scenes = [str(s) for s in (asset.get("scenes") or [])]
            if scenes and not any(s in scenes for s in scene_ids):
                continue
            matched.append(asset)
        # 规范顺序（身份参考排第一）—— 与逐镜、与提示词的 <Picture N> 同源。
        for asset in ordered_feed_assets(matched):
            aid = str(asset.get("asset_id") or "")
            asset_ids.append(aid)
            has_image = bool(asset.get("has_image"))
            if has_image and asset.get("identity_ref"):
                identity_refs.append({
                    "asset_id": aid,
                    "label": str(asset.get("label") or ""),
                    "role": str(asset.get("role") or ""),
                    "image_path": str(asset.get("image_path") or ""),
                })
            elif not asset.get("adopted"):
                planned.append(aid)
            elif not has_image:
                # 已采用但**图片文件不在** ⇒ 不能喂图，要如实告诉模型。
                no_image.append(aid)
        # 真正喂给模型的图（图片文件真实存在）—— 顺序即 <Picture N>。
        feed_asset_ids = [str(asset.get("asset_id") or "") for asset in feedable_assets(matched)]
        # **逐镜**的喂图清单（每镜的编号独立）—— 编译提示词照此列出 <Picture N>。
        shot_feeds: list[dict[str, Any]] = []
        for sid in shot_ids:
            scene_of_shot = shot_scene_by_id.get(sid, "")
            shot_matched = [
                asset for asset in matched
                if not [str(s) for s in (asset.get("scenes") or [])]
                or not scene_of_shot or scene_of_shot in [str(s) for s in (asset.get("scenes") or [])]
            ]
            feeds = []
            for number, asset in enumerate(feedable_assets(shot_matched), 1):
                feeds.append({
                    "picture_no": number,
                    "asset_id": str(asset.get("asset_id") or ""),
                    "category": str(asset.get("category") or ""),
                    "label": str(asset.get("label") or ""),
                    "role": str(asset.get("role") or "参考素材"),
                })
            if feeds:
                shot_feeds.append({"shot_id": sid, "feeds": feeds})

        material_mode = MODE_REFERENCE if identity_refs else MODE_TEXT
        kind = FORMAT_REFERENCE if identity_refs else FORMAT_TEXT
        note = ""
        if identity_refs:
            note = "本单元关联 %d 张已采用角色参考图（作身份参考）" % len(identity_refs)
        else:
            note = "本单元无已采用角色参考图 ⇒ 文字生成，视觉未验证"
        if planned:
            note += "；下列资产仅登记未采用（计划中，不喂图）：%s" % "、".join(planned)
        if no_image:
            note += "；下列资产已采用但图片文件缺失（不可喂图）：%s" % "、".join(no_image)
        out.append({
            "unit_id": uid,
            "scene_ids": scene_ids,
            "asset_ids": asset_ids,
            "feed_asset_ids": feed_asset_ids,
            "identity_refs": identity_refs,
            "material_mode": material_mode,
            "prompt_format_kind": kind,
            "note": note,
            "shot_feeds": shot_feeds,
        })
    return out


def map_shot_assets(
    shots: list | None,
    assets: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """按**镜头**关联 07 图像资产，产出逐镜的参考图清单（含分镜图）。

    == 为什么要有这一步 ==
    洋子口径：镜头清单要写「使用的 07 Lira 资产与版本」「素材方式及真实职责；
    使用图片时写实际 ID」（``shot-planning.md`` 镜头清单字段）。
    而单元级 ``map_unit_assets`` 只到**生成单元**——一个单元含多镜时，
    读者无法知道**哪张图属于哪一镜**，分镜图尤其说不清。

    == 关联规则 ==
    * 镜头的 ``scene_id`` 与资产的 ``scenes`` **有交集** ⇒ 该资产属于这一镜；
    * 资产 ``scenes`` 为空 = **全局资产** ⇒ 每一镜都关联（与单元级同一口径）；
    * **分镜图**（``storyboard`` / ``shotFrame``）单独记进 ``storyboard_asset_ids``，
      职责固定为「分镜构图依据」——**不冒充首帧**（洋子 ``reference-materials.md``：
      严格首帧只在作者要求时使用）。

    返回每项：
    ``{"shot_id", "scene_id", "asset_ids", "storyboard_asset_ids",
    "feed_asset_ids", "references"}``
    其中 ``references`` 每项：
    ``{"asset_id", "category", "label", "role", "path", "adopted", "has_image",
    "picture_no"}`` —— ``picture_no`` 是该图占用的 ``<Picture N>`` 编号
    （只有**图片真实存在**能喂的图才占编号；没有文件的图为 ``None``）。

    == 顺序 ==
    ``asset_ids`` / ``references`` 一律按 :func:`ordered_feed_assets` 的**规范顺序**
    （身份参考排第一）⇒ 与提示词里的 ``<Picture N>`` 编号、与画布上卡片的参考图排位
    **三处同源**，不会互相错位。
    """
    out: list[dict[str, Any]] = []
    for shot in shots or []:
        if not isinstance(shot, dict):
            continue
        shot_id = str(shot.get("shot_id") or "")
        if not shot_id:
            continue
        scene_id = str(shot.get("scene_id") or shot.get("scene") or "")
        matched: list[dict[str, Any]] = []
        for asset in assets or []:
            if not isinstance(asset, dict):
                continue
            aid = str(asset.get("asset_id") or "")
            if not aid:
                continue
            scenes = [str(s) for s in (asset.get("scenes") or [])]
            if scenes and scene_id and scene_id not in scenes:
                continue
            matched.append(asset)
        ordered = ordered_feed_assets(matched)
        # 只有**图片真实存在**的图会喂给模型 ⇒ 它们才占 <Picture N> 编号。
        picture_no: dict[str, int] = {}
        for number, asset in enumerate(feedable_assets(matched), 1):
            picture_no[str(asset.get("asset_id") or "")] = number
        asset_ids: list[str] = []
        storyboard_asset_ids: list[str] = []
        feed_asset_ids: list[str] = []
        references: list[dict[str, Any]] = []
        for asset in ordered:
            aid = str(asset.get("asset_id") or "")
            category = str(asset.get("category") or "")
            asset_ids.append(aid)
            if category in STORYBOARD_CATEGORIES:
                storyboard_asset_ids.append(aid)
            has_image = bool(asset.get("has_image"))
            if has_image:
                feed_asset_ids.append(aid)
            references.append({
                "asset_id": aid,
                "category": category,
                "label": str(asset.get("label") or ""),
                "role": str(asset.get("role") or "参考素材"),
                "path": str(asset.get("image_path") or ""),
                "adopted": bool(asset.get("adopted")),
                "has_image": has_image,
                "picture_no": picture_no.get(aid),
            })
        out.append({
            "shot_id": shot_id,
            "scene_id": scene_id,
            "asset_ids": asset_ids,
            "storyboard_asset_ids": storyboard_asset_ids,
            "feed_asset_ids": feed_asset_ids,
            "references": references,
        })
    return out
