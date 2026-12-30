"""导演风格与色卡 · 本地资料包目录的索引与风格锚生成（复刻洋子工作台 V3.2）。

== 为什么单独一个模块 ==

平台原有的 `palettes.py` 是**中性自撰色卡**（不使用真实导演姓名，规避姓名权/肖像权）。
本模块处理的是**用户本机挂载的资料包目录**（如 `directorStyleLibrary`）：
里面有作者整理的真实导演色卡，由用户自己选择挂载、自己承担使用边界。
两者不混：自撰卡走 `palettes` 通道，资料包卡走本模块。

== 资料包目录契约（洋子原版资料包自带《先看这里.md》的口径）==

    directorStyleLibrary/
      先看这里.md
      01_黑色悬疑与冷调惊悚/            ← 分类目录（名字以数字开头）
        001_AlfredHitchcock_希区柯克/   ← 单张导演色卡
          色卡主文档.md                 ← 八节主文档
          assets/color_palettes/palette.json     ← 结构化色板（机器可读）
          assets/color_palettes/影调色卡.png      ← 横版色条图
          assets/color_palettes/palette_main.png
          assets/references/reference_color_prompt.md  ← 可复制的风格锚文本
          assets/references/reference_director_manifest.json
          prompts/{conversational,midjourney,stable_diffusion,video}_prompts.md

== 硬纪律 ==

* **只读**：本模块只读目录、只解析、不执行资料包里的任何内容；
* **不写盘**：不往资料包里写任何文件，也不删改用户资料；
* **不发送整库**：只按需返回单张卡的摘要与风格锚，不把整库塞给模型；
* **fail-closed**：目录不存在 / 结构不对 / JSON 非法 ⇒ 报错码，不猜不补默认值；
* **数据出处如实标注**：色值标注为「资料包整理值」，不冒充实测取样。
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any

__all__ = [
    "DirectorPaletteError",
    "scan_library",
    "scan_library_cached",
    "read_card",
    "build_style_anchor",
    "build_node_prompt",
    "build_video_style_block",
    "resolve_image",
    "image_content_type",
    "list_categories",
]

# 分类目录名：`01_黑色悬疑与冷调惊悚` ⇒ 序号 01、名字「黑色悬疑与冷调惊悚」。
_CATEGORY_RE = re.compile(r"^(\d{2})_(.+)$")
# 单卡目录名：`001_AlfredHitchcock_希区柯克` ⇒ 编号 001、英文名、中文名。
# 英文名允许重音字母与空格（`023_GasparNoé_加斯帕·诺埃`、`055_Tsui Hark_徐克`），
# 所以这里不按字符集卡死，只要求「编号_英文名_中文名」三段。
_CARD_RE = re.compile(r"^(\d{3})_(.+)$")

# 允许取图的扩展名（只出图片，不出资料包里的其它文件）。
# film_stills 目录里混着 `_film_stills_source.md` 这类来源说明，**必须按扩展名过滤**，
# 否则缩略图会指向 .md（取图被拒 ⇒ 参考图空白）。
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

# 主文档里「核心风格一句话」在二级标题「一、核心风格一句话」之后。
_CORE_LINE_RE = re.compile(r"^##\s*一、核心风格一句话\s*$")
_SUMMARY_QUOTE_RE = re.compile(r"^>\s*(.+?)\s*$")

# 卡片摘要所需的主文档小节标题。
_DOC_SECTIONS = (
    ("summary", "一、核心风格一句话"),
    ("palette", "二、色板构成"),
    ("keywords", "三、视觉风格关键词（按权重排序）"),
    ("camera", "四、运镜特征"),
    ("scenes", "五、经典场景色彩参考"),
    ("templates", "六、AI 生成提示词模板"),
    ("films", "七、代表作索引"),
    ("validation", "八、蒸馏验证"),
)


class DirectorPaletteError(Exception):
    """资料包相关失败 —— fail-closed。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _load_json(path: pathlib.Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DirectorPaletteError("palette_json_missing", "色卡缺少 palette.json：%s" % path.name) from exc
    except Exception as exc:
        raise DirectorPaletteError("palette_json_invalid", "palette.json 不是合法 JSON：%s" % exc) from exc


def _card_dir_name(directory: pathlib.Path) -> tuple[str, str, str] | None:
    """`001_AlfredHitchcock_希区柯克` ⇒ `("001", "AlfredHitchcock", "希区柯克")`。

    末段是中文名（可含 `·`）；中段是英文名（可含空格与重音字母）。
    目录名里没有下划线时（例如 `001_AlfredHitchcock`），中文名留空。
    """
    match = _CARD_RE.match(directory.name)
    if not match:
        return None
    number, rest = match.group(1), match.group(2)
    if "_" in rest:
        name_en, name_zh = rest.rsplit("_", 1)
    else:
        name_en, name_zh = rest, ""
    return number, name_en, name_zh


def _extract_summary(document: str) -> str:
    """取「核心风格一句话」——主文档里唯一的一段引言。"""
    lines = document.splitlines()
    for index, line in enumerate(lines):
        if not _CORE_LINE_RE.match(line.strip()):
            continue
        for follow in lines[index + 1:]:
            stripped = follow.strip()
            if not stripped or stripped.startswith("---"):
                continue
            quote = _SUMMARY_QUOTE_RE.match(stripped)
            if quote:
                return quote.group(1).strip()
            break
    return ""


def _extract_sections(document: str) -> dict[str, str]:
    """按二级标题切主文档，返回 `{小节键: 原文}`。

    小节键由标题里的序号决定（「二、色板构成」⇒ `palette`），不依赖标题全文。
    """
    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in document.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            if current:
                sections[current] = "\n".join(buffer).strip()
            current = _section_key(heading.group(1))
            buffer = []
            continue
        if current:
            buffer.append(line)
    if current:
        sections[current] = "\n".join(buffer).strip()
    return sections


def _section_key(title: str) -> str | None:
    """「二、色板构成」⇒ `palette`；认不出的标题返回 None（不硬塞进某个小节）。"""
    match = re.match(r"^([一二三四五六七八九十]+)、", title.strip())
    if not match:
        return None
    for key, marker in _DOC_SECTIONS:
        if marker.startswith(match.group(1)):
            return key
    return None


def _palette_swatches(palette_doc: dict) -> list[dict[str, Any]]:
    """主色板 + 情绪色板 → 统一的色条列表（保持资料包原顺序）。"""
    swatches: list[dict[str, Any]] = []
    palette = palette_doc.get("palette")
    if not isinstance(palette, dict):
        return swatches
    for group in ("primary", "emotional"):
        items = palette.get(group)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or not item.get("hex"):
                continue
            swatches.append({
                "code": str(item.get("code") or ""),
                "hex": str(item.get("hex")),
                "name": str(item.get("name_zh") or item.get("name_en") or ""),
                "nameEn": str(item.get("name_en") or ""),
                "ratio": item.get("ratio"),
                "group": group,
                "emotion": str(item.get("emotion") or ""),
            })
    return swatches


def _style_anchor_from_palette(palette_doc: dict, summary: str) -> str:
    """按洋子的「风格锚」格式合成一段自然语言提示词。

    结构（与资料包 `video_prompts.md` §一 风格锚一致）：
    核心风格一句话 + 配色 + 光线 + 运镜与构图 + 色彩与光影 + 氛围与情绪。
    """
    director = palette_doc.get("director") or {}
    lighting = palette_doc.get("lighting") or {}
    palette = palette_doc.get("palette") or {}
    primary = [c for c in (palette.get("primary") or []) if isinstance(c, dict)]
    emotional = [c for c in (palette.get("emotional") or []) if isinstance(c, dict)]

    def _percent(value: Any) -> str:
        try:
            return "%d%%" % round(float(value) * 100)
        except (TypeError, ValueError):
            return ""

    main = primary[0] if primary else None
    support = primary[1:4]
    accent = primary[4:]
    parts: list[str] = []
    if summary:
        parts.append(summary.strip())

    color_bits: list[str] = []
    if main:
        ratio = _percent(main.get("ratio"))
        color_bits.append("主色 %s `%s`%s" % (main.get("name_zh") or main.get("name_en") or "", main.get("hex"), (" 占 %s" % ratio) if ratio else ""))
    if support:
        color_bits.append("辅色 " + "、".join(
            "%s `%s`%s" % (c.get("name_zh") or c.get("name_en") or "", c.get("hex"), (" 占 %s" % _percent(c.get("ratio"))) if _percent(c.get("ratio")) else "")
            for c in support))
    if accent:
        color_bits.append("点缀 " + "、".join(
            "%s `%s`%s" % (c.get("name_zh") or c.get("name_en") or "", c.get("hex"), (" 占 %s" % _percent(c.get("ratio"))) if _percent(c.get("ratio")) else "")
            for c in accent))
    if emotional:
        color_bits.append("情绪色只少量加入：" + "、".join(
            "%s `%s`（%s）" % (c.get("name_zh") or c.get("name_en") or "", c.get("hex"), c.get("emotion") or "")
            for c in emotional))
    if color_bits:
        parts.append("配色：" + "，".join(color_bits) + "。让主色占主导，其余颜色按上面的比例依次递减。")

    light_bits: list[str] = []
    if lighting.get("key_light"):
        light_bits.append("主光：%s" % lighting["key_light"])
    if lighting.get("highlight_tint"):
        light_bits.append("高光偏%s" % lighting["highlight_tint"])
    if lighting.get("shadow_tint"):
        light_bits.append("阴影偏%s" % lighting["shadow_tint"])
    if lighting.get("contrast_ratio"):
        light_bits.append("对比度：%s" % lighting["contrast_ratio"])
    if lighting.get("overall_tone"):
        light_bits.append("整体：%s" % lighting["overall_tone"])
    if light_bits:
        parts.append("光线：" + "；".join(light_bits) + "。")

    composition = palette_doc.get("composition_keywords")
    if isinstance(composition, list) and composition:
        parts.append("运镜与构图：" + "、".join(str(k) for k in composition) + "。")
    colors = palette_doc.get("color_keywords")
    if isinstance(colors, list) and colors:
        parts.append("色彩与光影：" + "、".join(str(k) for k in colors) + "。")
    moods = palette_doc.get("mood_keywords")
    if isinstance(moods, list) and moods:
        parts.append("氛围与情绪：" + "、".join(str(k) for k in moods) + "。")

    name_zh = director.get("name_zh")
    name_en = director.get("name_en")
    if name_zh and name_en:
        parts.insert(0, "参考 %s %s 的视觉风格。" % (name_zh, name_en))
    return " ".join(p for p in parts if p).strip()


def _category_name(directory_name: str) -> str:
    """`01_黑色悬疑与冷调惊悚` ⇒ `黑色悬疑与冷调惊悚`（去掉编号前缀，只留人读的分类名）。"""
    match = _CATEGORY_RE.match(directory_name)
    return match.group(2) if match else directory_name


def scan_library(root: str | pathlib.Path) -> dict[str, Any]:
    """扫描资料包根目录，返回分类与卡片索引（**只读**）。

    返回结构::

        {
          "root": "<绝对路径>",
          "categories": [{"id": "01", "name": "黑色悬疑与冷调惊悚", "count": 20}],
          "cards": [{
            "id": "002",
            "categoryId": "01",
            "category": "01_黑色悬疑与冷调惊悚",
            "nameZh": "大卫·芬奇",
            "nameEn": "David Fincher",
            "summary": "…",
            "swatches": [{code,hex,name,ratio,group,emotion}],
            "hasDocument": true,
            "hasStylePrompt": false,
            "relativePath": "01_…/002_…",
          }],
          "cardCount": 200,
          "categoryCount": 10,
        }
    """
    base = pathlib.Path(root).expanduser()
    try:
        base = base.resolve()
    except OSError as exc:
        raise DirectorPaletteError("library_unreadable", "资料包目录不可读：%s" % exc) from exc
    if not base.is_dir():
        raise DirectorPaletteError("library_missing", "资料包目录不存在：%s" % base)

    categories: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    for category_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        match = _CATEGORY_RE.match(category_dir.name)
        category_id = match.group(1) if match else ""
        category_name = _category_name(category_dir.name)
        category_cards = 0
        for card_dir in sorted(p for p in category_dir.iterdir() if p.is_dir()):
            parsed = _card_dir_name(card_dir)
            if not parsed:
                continue
            number, name_en, name_zh = parsed
            document_path = card_dir / "色卡主文档.md"
            summary = ""
            if document_path.is_file():
                summary = _extract_summary(_read_text(document_path))
            # palette.json 是机器可读的事实源：名字（含空格）与色板都从它取，
            # 目录名只作兜底（目录名里英文名可能缺空格）。
            palette_doc: dict[str, Any] = {}
            palette_path = card_dir / "assets" / "color_palettes" / "palette.json"
            if palette_path.is_file():
                try:
                    loaded = _load_json(palette_path)
                except DirectorPaletteError:
                    loaded = None
                if isinstance(loaded, dict):
                    palette_doc = loaded
            director = palette_doc.get("director") or {}
            thumbnail = ""
            stills_dir = card_dir / "assets" / "film_stills"
            if stills_dir.is_dir():
                # 只取图片：目录里混着 `_film_stills_source.md` 这类来源说明。
                for still in sorted(p for p in stills_dir.iterdir()
                                    if p.is_file() and p.suffix.lower() in _IMAGE_SUFFIXES):
                    thumbnail = str(still.relative_to(base)).replace("\\", "/")
                    break
            cards.append({
                "id": number,
                "categoryId": category_id,
                "category": category_dir.name,
                "categoryName": category_name,
                "nameZh": str(director.get("name_zh") or name_zh),
                "nameEn": str(director.get("name_en") or name_en),
                "summary": summary,
                "swatches": _palette_swatches(palette_doc),
                "thumbnail": thumbnail,
                "hasDocument": document_path.is_file(),
                "hasPaletteJson": palette_path.is_file(),
                "hasStylePrompt": (card_dir / "assets" / "references" / "reference_color_prompt.md").is_file(),
                "hasPaletteImage": (card_dir / "assets" / "color_palettes" / "影调色卡.png").is_file(),
                "relativePath": str(card_dir.relative_to(base)).replace("\\", "/"),
            })
            category_cards += 1
        if category_cards:
            categories.append({
                "id": category_id,
                "name": category_name,
                "directory": category_dir.name,
                "count": category_cards,
            })
    return {
        "root": str(base),
        "categories": categories,
        "cards": cards,
        "cardCount": len(cards),
        "categoryCount": len(categories),
    }


def list_categories(index: dict[str, Any]) -> list[dict[str, Any]]:
    """从索引里取分类列表。"""
    return list(index.get("categories") or [])


# 允许取图的扩展名（只出图片，不出资料包里的其它文件）。
# 扩展名 → Content-Type（浏览器要按真实类型渲染，不能一律 octet-stream）。
_IMAGE_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def image_content_type(name: str) -> str:
    """按扩展名给图片 Content-Type；未知扩展名一律 octet-stream。"""
    return _IMAGE_CONTENT_TYPES.get(pathlib.Path(name).suffix.lower(), "application/octet-stream")


def resolve_image(root: str | pathlib.Path, relative_path: str) -> pathlib.Path:
    """解析资料包内的图片路径（**越界即拒**，只放图片扩展名）。

    返回本地绝对路径，交给调用方流式返回。
    """
    base = pathlib.Path(root).expanduser().resolve()
    target = (base / relative_path).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise DirectorPaletteError("image_path_escape", "图片路径越出资料包目录") from exc
    if target.suffix.lower() not in _IMAGE_SUFFIXES:
        raise DirectorPaletteError("image_type_unsupported", "只允许读取图片文件")
    if not target.is_file():
        raise DirectorPaletteError("image_missing", "图片不存在：%s" % relative_path)
    return target


# 资料包索引缓存：目录扫描要读 200 份 palette.json（约 3.7s），
# 弹窗里切换分类/搜索会重复要索引，所以按「目录 + 各卡 mtime」缓存一份。
_INDEX_CACHE: dict[str, tuple[tuple[float, int], ...], dict[str, Any]] = {}


def _library_signature(base: pathlib.Path) -> tuple[tuple[float, int], ...]:
    """目录内容指纹（各卡目录的 mtime+文件数）——变了就重新扫。

    只看「分类 → 卡片」两级目录，不递归进 assets（那里有 5000 多个文件，
    逐个 stat 会把每次签名算到秒级）。
    """
    signature: list[tuple[float, int]] = []
    try:
        for category_dir in sorted(p for p in base.iterdir() if p.is_dir()):
            try:
                stat = category_dir.stat()
                signature.append((stat.st_mtime, 0))
            except OSError:
                continue
            for card_dir in sorted(p for p in category_dir.iterdir() if p.is_dir()):
                try:
                    card_stat = card_dir.stat()
                except OSError:
                    continue
                signature.append((card_stat.st_mtime, len(list(card_dir.iterdir()))))
    except OSError:
        return ()
    return tuple(signature)


def scan_library_cached(root: str | pathlib.Path) -> dict[str, Any]:
    """带缓存的目录扫描（弹窗交互用；目录改动会自动失效缓存）。"""
    base = pathlib.Path(root).expanduser()
    try:
        base = base.resolve()
    except OSError as exc:
        raise DirectorPaletteError("library_unreadable", "资料包目录不可读：%s" % exc) from exc
    key = str(base)
    signature = _library_signature(base)
    cached = _INDEX_CACHE.get(key)
    if cached is not None and cached[0] == signature:
        return cached[1]
    index = scan_library(base)
    _INDEX_CACHE[key] = (signature, index)
    return index


def read_card(root: str | pathlib.Path, relative_path: str) -> dict[str, Any]:
    """读取单张卡的完整内容（含色板、风格锚、参考图清单）。

    `relative_path` 是资料包内的相对目录（来自 `scan_library` 的 `relativePath`）。
    只允许读资料包内部的路径（越界 ⇒ fail-closed）。
    """
    base = pathlib.Path(root).expanduser().resolve()
    card_dir = (base / relative_path).resolve()
    try:
        card_dir.relative_to(base)
    except ValueError as exc:
        raise DirectorPaletteError("card_path_escape", "色卡路径越出资料包目录") from exc
    if not card_dir.is_dir():
        raise DirectorPaletteError("card_missing", "色卡目录不存在：%s" % relative_path)

    palette_doc: dict[str, Any] = {}
    palette_path = card_dir / "assets" / "color_palettes" / "palette.json"
    if palette_path.is_file():
        loaded = _load_json(palette_path)
        if not isinstance(loaded, dict):
            raise DirectorPaletteError("palette_json_invalid", "palette.json 顶层不是对象")
        palette_doc = loaded

    document = ""
    document_path = card_dir / "色卡主文档.md"
    if document_path.is_file():
        document = _read_text(document_path)
    sections = _extract_sections(document)
    summary = _extract_summary(document) or str(
        (palette_doc.get("director") or {}).get("name_zh") or "")

    style_prompt = ""
    style_prompt_path = card_dir / "assets" / "references" / "reference_color_prompt.md"
    if style_prompt_path.is_file():
        style_prompt = _read_text(style_prompt_path)

    avoid: list[str] = []
    manifest_path = card_dir / "assets" / "references" / "reference_director_manifest.json"
    if manifest_path.is_file():
        manifest = _load_json(manifest_path)
        profile = manifest.get("style_profile") if isinstance(manifest, dict) else None
        if isinstance(profile, dict) and isinstance(profile.get("avoid"), list):
            avoid = [str(x) for x in profile["avoid"]]

    anchor = build_style_anchor(palette_doc, summary)

    stills: list[str] = []
    stills_dir = card_dir / "assets" / "film_stills"
    if stills_dir.is_dir():
        # 只列图片：来源说明（.md）不是参考图，取图端点也会拒它。
        stills = sorted(p.name for p in stills_dir.iterdir()
                        if p.is_file() and p.suffix.lower() in _IMAGE_SUFFIXES)

    # 提示词文件（图片提示词页用）——列文件名并带上正文，供前端按页签展示。
    prompt_files: list[dict[str, str]] = []
    prompts_dir = card_dir / "prompts"
    if prompts_dir.is_dir():
        for name, label in (("conversational_prompts.md", "通用描述段（对话式生图）"),
                            ("midjourney_prompts.md", "Midjourney"),
                            ("stable_diffusion_prompts.md", "Stable Diffusion"),
                            ("video_prompts.md", "视频")):
            candidate = prompts_dir / name
            if candidate.is_file():
                prompt_files.append({"name": name, "label": label, "content": _read_text(candidate)})

    # 图片相对路径（相对资料包根目录）——供宿主按需取图，不把整库塞给前端。
    def _rel(path: pathlib.Path) -> str:
        return str(path.relative_to(base)).replace("\\", "/")

    palette_images = []
    for name in ("影调色卡.png", "palette_main.png", "palette_vertical.png"):
        candidate = card_dir / "assets" / "color_palettes" / name
        if candidate.is_file():
            palette_images.append({"name": name, "path": _rel(candidate)})

    return {
        "id": _card_dir_name(card_dir)[0] if _card_dir_name(card_dir) else "",
        "nameZh": str((palette_doc.get("director") or {}).get("name_zh") or ""),
        "nameEn": str((palette_doc.get("director") or {}).get("name_en") or ""),
        "category": _category_name(str((palette_doc.get("director") or {}).get("category") or card_dir.parent.name)),
        "nationality": str((palette_doc.get("director") or {}).get("nationality") or ""),
        "activeYears": str((palette_doc.get("director") or {}).get("active_years") or ""),
        "summary": summary,
        "swatches": _palette_swatches(palette_doc),
        "lighting": palette_doc.get("lighting") or {},
        "compositionKeywords": palette_doc.get("composition_keywords") or [],
        "colorKeywords": palette_doc.get("color_keywords") or [],
        "moodKeywords": palette_doc.get("mood_keywords") or [],
        "styleAnchor": anchor,
        "nodePrompt": build_node_prompt(palette_doc, summary),
        "videoStyleBlock": build_video_style_block(palette_doc, summary),
        "stylePromptDocument": style_prompt,
        "avoid": avoid,
        "sections": sections,
        "filmStills": stills,
        "promptFiles": prompt_files,
        "paletteImages": palette_images,
        "relativePath": str(card_dir.relative_to(base)).replace("\\", "/"),
        "hasPaletteImage": (card_dir / "assets" / "color_palettes" / "影调色卡.png").is_file(),
        "note": "色值与说明来自用户挂载的资料包整理稿，未做二次实测；最终画面仍需按镜头微调。",
    }


def build_style_anchor(palette_doc: dict, summary: str) -> str:
    """由 palette.json 合成风格锚提示词（公开入口，便于复用）。"""
    return _style_anchor_from_palette(palette_doc, summary)


# 应用到资产卡片时的固定约束句（洋子口径：只借光色与参数，不改角色/场景/动作/时间）。
_NODE_GUARDRAIL = "仅借鉴光色与所选技术参数；不改变角色身份、服装、场景布局、动作和时间；白底角色卡仍为白底。"


def build_node_prompt(palette_doc: dict, summary: str) -> str:
    """生成**资产卡片风格提示词增强**文本（三行，与洋子原版口径一致）。

    * 第一行：视觉风格 —— 导演中文名 + 核心风格一句话；
    * 第二行：色板 —— 主色板按色号顺序列出「色彩名称 HEX」；
    * 第三行：固定约束句（不改变角色身份/服装/场景布局/动作/时间）。
    """
    director = palette_doc.get("director") or {}
    palette = palette_doc.get("palette") or {}
    primary = [c for c in (palette.get("primary") or []) if isinstance(c, dict)]
    name_zh = str(director.get("name_zh") or "")
    name_en = str(director.get("name_en") or "")
    title = name_zh + (f" {name_en}" if name_en else "")
    lines = [f"视觉风格：{title}。{summary}".strip()]
    if primary:
        lines.append("色板：" + "、".join(
            f"{c.get('name_zh') or c.get('name_en') or ''} {c.get('hex')}".strip()
            for c in primary))
    lines.append(_NODE_GUARDRAIL)
    return "\n".join(lines)


def build_video_style_block(palette_doc: dict, summary: str) -> str:
    """生成**视频镜头**的影调风格段（对应资料包 `video_prompts.md` §一「风格锚」）。

    资料包 §一 明确写「四套都要先贴这段」，所以这段与模型族无关，放到视频提示词的
    画面描述位置即可；模型族差异（H3 六段 / 三段、Seedance 结构）由前端决定插入位置。
    另附上 `style_profile.grading`（调色口径）作为一句补充。
    """
    anchor = _style_anchor_from_palette(palette_doc, summary)
    profile = palette_doc.get("style_profile") or {}
    grading = str(profile.get("grading") or "").strip()
    if grading:
        anchor = (anchor + " 调色：" + grading.rstrip("。") + "。").strip()
    return anchor
