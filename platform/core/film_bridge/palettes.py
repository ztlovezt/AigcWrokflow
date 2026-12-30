"""P5-02 · 导演风格与色卡（Y10）。

== 口径（U1-R6 / 计划 T-05）==

* **中性自撰**：不使用真实导演姓名/肖像（规避肖像权与姓名权）；
* **不承诺数量**：不写「200 套」；无公开来源的项标 `open`，不空壳凑数；
* 许可逐项登记（`license_ref` + `source_category`，SOURCE-LICENSE-MAP 同步）；
* **fail-closed**：清单非法 / 多选冲突 / 自定义导入异常 ⇒ 拒绝，不猜不补默认值；
* 注入走 **ContextManifest 同一通道**（`context_manifest_hash` 重算），
  payload 用 `constraints.compute_payload_hash` 留内容寻址 hash。

== 多选冲突规则（显式、可测）==

* `noirContrast`（黑白，saturation=零）与任何**彩色**卡互斥；
* `documentaryNatural`（自然还原、无风格化）与任何**风格化**卡互斥；
* `coolUrban`（冷）与 `warmRetro`（暖）互斥（色温直接对撞）。
"""
from __future__ import annotations

import json
import pathlib
import re

from .constraints import compute_payload_hash
from .manifest import compute_context_manifest_hash

__all__ = [
    "PaletteError",
    "load_catalog",
    "detect_conflicts",
    "attach_palettes_to_manifest",
    "build_palette_payload",
    "import_palette",
]

_CATALOG_PATH = (pathlib.Path(__file__).resolve().parents[2]
                 / "config" / "film" / "palettes" / "palettes.json")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_ID = re.compile(r"^[a-z][a-zA-Z0-9]*$")


class PaletteError(Exception):
    """色卡相关失败 —— **fail-closed**。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _check_card(card: dict, seen: set[str]) -> None:
    if not isinstance(card, dict):
        raise PaletteError("card_invalid", "色卡条目必须是对象")
    for field in ("id", "name", "version", "source_category", "license_ref", "params"):
        if field not in card:
            raise PaletteError("card_invalid", "色卡缺必填字段：%s" % field)
    cid = card["id"]
    if not _ID.match(str(cid)):
        raise PaletteError("card_invalid", "色卡 id 必须为小驼峰：%s" % cid)
    if cid in seen:
        raise PaletteError("card_duplicate", "色卡 id 重复：%s" % cid)
    seen.add(cid)
    if not _SEMVER.match(str(card["version"])):
        raise PaletteError("card_invalid", "色卡 version 必须为 SemVer：%s" % card["version"])
    if not isinstance(card["params"], dict) or not card["params"]:
        raise PaletteError("card_invalid", "色卡 params 必须为非空对象")


def load_catalog(path: str | pathlib.Path | None = None) -> dict:
    """读取并校验色卡清单（schema 关键约束：id 唯一 / SemVer / 必填字段）。"""
    p = pathlib.Path(path) if path else _CATALOG_PATH
    if not p.is_file():
        raise PaletteError("catalog_missing", "色卡清单不存在：%s" % p)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise PaletteError("catalog_invalid", "色卡清单不是合法 JSON：%s" % exc) from exc
    if doc.get("schema") != "film/palette-catalog/1":
        raise PaletteError("catalog_invalid", "清单 schema 不是 film/palette-catalog/1")
    cards = doc.get("palettes")
    if not isinstance(cards, list) or not cards:
        raise PaletteError("catalog_invalid", "清单 palettes 必须为非空数组")
    seen: set[str] = set()
    for card in cards:
        _check_card(card, seen)
    return doc


def _by_id(doc: dict) -> dict[str, dict]:
    return {c["id"]: c for c in doc["palettes"]}


def detect_conflicts(ids: list[str], *, catalog: dict | None = None) -> list[tuple[str, str, str]]:
    """返回冲突对 `[(id_a, id_b, reason)]`；空列表 = 无冲突。未登记 id ⇒ fail-closed。"""
    doc = catalog or load_catalog()
    cards = _by_id(doc)
    for cid in ids:
        if cid not in cards:
            raise PaletteError("palette_unknown", "未登记的色卡 id：%s" % cid)
    conflicts: list[tuple[str, str, str]] = []
    picked = list(dict.fromkeys(ids))
    for i, a in enumerate(picked):
        for b in picked[i + 1:]:
            pa, pb = cards[a]["params"], cards[b]["params"]
            if (pa.get("saturation") == "零（黑白）") != (pb.get("saturation") == "零（黑白）"):
                conflicts.append((a, b, "黑白与彩色互斥"))
            if a == "documentaryNatural" or b == "documentaryNatural":
                conflicts.append((a, b, "自然还原与风格化互斥"))
            if {a, b} == {"coolUrban", "warmRetro"}:
                conflicts.append((a, b, "冷暖色温直接对撞"))
    return conflicts


def attach_palettes_to_manifest(manifest: dict, palette_ids: list[str], *,
                                catalog: dict | None = None) -> dict:
    """把所选色卡（含版本/许可）写进 manifest 并重算 `context_manifest_hash`。

    多选冲突 ⇒ `palette_conflict`（fail-closed）；返回**新** manifest（原对象不改）。
    """
    doc = catalog or load_catalog()
    cards = _by_id(doc)
    conflicts = detect_conflicts(palette_ids, catalog=doc)
    if conflicts:
        raise PaletteError(
            "palette_conflict",
            "色卡多选冲突：" + "；".join("%s×%s（%s）" % (a, b, r) for a, b, r in conflicts))
    picked = [cards[cid] for cid in dict.fromkeys(palette_ids)]
    new_manifest = dict(manifest)
    new_manifest["palettes"] = {
        "catalog_version": doc.get("catalog_version"),
        "selected": [
            {"id": c["id"], "name": c["name"], "version": c["version"],
             "source_category": c["source_category"], "license_ref": c["license_ref"],
             "params": c["params"]}
            for c in picked
        ],
    }
    new_manifest["context_manifest_hash"] = compute_context_manifest_hash(new_manifest)
    return new_manifest


def build_palette_payload(palette_ids: list[str], *, catalog: dict | None = None) -> dict:
    """装配创作侧色卡 payload 片段（含版本），并附 `payload_hash`（内容寻址）。"""
    doc = catalog or load_catalog()
    cards = _by_id(doc)
    conflicts = detect_conflicts(palette_ids, catalog=doc)
    if conflicts:
        raise PaletteError(
            "palette_conflict",
            "色卡多选冲突：" + "；".join("%s×%s（%s）" % (a, b, r) for a, b, r in conflicts))
    picked = [cards[cid] for cid in dict.fromkeys(palette_ids)]
    payload = {
        "palettes": [{"id": c["id"], "version": c["version"], "params": c["params"]}
                     for c in picked],
        "catalog_version": doc.get("catalog_version"),
    }
    payload["payload_hash"] = compute_payload_hash(payload)
    return payload


def import_palette(text: str, *, catalog: dict | None = None) -> dict:
    """自定义色卡导入 —— **只解析不执行**。

    仅做 JSON 解析 + schema 校验（id 小驼峰 / SemVer / 必填字段）；
    不执行任何代码、不联网、不写盘。异常 ⇒ PaletteError（隔离）。
    与内置同 id 时要求显式 `override: true`（防静默覆盖内置卡）。
    """
    try:
        card = json.loads(text)
    except Exception as exc:
        raise PaletteError("import_invalid", "自定义色卡不是合法 JSON：%s" % exc) from exc
    if not isinstance(card, dict):
        raise PaletteError("import_invalid", "自定义色卡必须是单个对象")
    if not card.get("name"):
        raise PaletteError("import_invalid", "自定义色卡缺 name")
    if not card.get("id"):
        raise PaletteError("import_invalid", "自定义色卡缺 id")
    card.setdefault("version", "1.0.0")
    card.setdefault("source_category", "自撰")
    card.setdefault("license_ref", "L-SELF")
    doc = catalog or load_catalog()
    builtin_ids = set(_by_id(doc))
    if card["id"] in builtin_ids and card.get("override") is not True:
        raise PaletteError(
            "import_conflict",
            "自定义色卡 id 与内置冲突：%s（如需覆盖请显式 override=true）" % card["id"])
    _check_card(card, set())
    return card
