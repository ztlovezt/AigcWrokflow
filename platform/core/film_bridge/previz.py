"""P4-04 · 白模预演与 ShotPackage 关联（平台侧）。

== 验收口径（主计划 §4.5 P4-04 + Q5）==

1. **至少两个机位关键帧可导出** —— 每镜 ≥2 个机位的关键帧规格（可落盘、可复算）；
2. **产物带 hash 并关联 ShotPackage** —— 关键帧内容 sha256 + 清单挂
   `shot_set_hash` / `shot_id`；
3. **素材许可完整** —— 清单携带许可块（与 fork trumanMap 的许可登记同源）；
4. **预演不冒充成片** —— 清单与关键帧显式标 `output_kind=preview`，
   并经 P4-07 的分型规则（`classify_artifact_kind`）归为 Preview；
5. **GPU 降级路径明确（Q5 允许降级）** —— 渲染（出图）依赖 fork 的
   trumanMap 引擎（浏览器 three.js）；平台侧**只产出关键帧规格**。
   请求「渲染」但没有可用渲染器 ⇒ 显式标 `render_status=degraded_specs_only`
   （**不**伪造渲染产物）。

== 边界 ==

* 本模块**不做** 3D 渲染（那是 fork trumanMap 的职责：浏览器内 three.js，
  场景存工作区 `assets/<节点ID>/scene.json`）；
* 本模块产出的是**预演的结构化事实**：哪些镜、每镜哪几个机位、
  每个机位什么参数、内容哈希是什么 —— 供 fork 渲染与证据链核对。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time

__all__ = [
    "PrevizError",
    "PREVIZ_VERSION",
    "PREVIZ_LICENSE",
    "build_previz_manifest",
    "export_previz_keyframes",
]


class PrevizError(Exception):
    """预演构建失败 —— **fail-closed**（带 reason_code）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


PREVIZ_VERSION = "original/previz/1"

#: 素材许可块（与 fork `packages/nodes/trumanMap/readme.md` 的许可登记同源；
#: 详见 `docs/reference/SOURCE-LICENSE-MAP.md`）
PREVIZ_LICENSE = {
    "scene_engine": {
        "name": "Holodeck（trumanMap 建模工具派生）",
        "license": "MIT",
        "evidence": "toonflow/packages/nodes/trumanMap/readme.md §许可",
    },
    "character_animation": {
        "name": "Quaternius Universal Animation Library",
        "license": "CC0 1.0 Universal",
        "evidence": "https://quaternius.com/packs/universalanimationlibrary.html",
    },
    "geometry": {
        "name": "本地素材为原创程序化几何",
        "license": "L-SELF（本项目自撰）",
        "evidence": "toonflow/packages/nodes/trumanMap/readme.md §许可",
    },
}

#: 每个机位的默认参数模板（白模预演的**规格**，不是渲染参数）
_CAMERA_PRESETS = (
    {"position_id": "A", "role": "establishing",
     "camera": {"shot_size": "wide", "angle": "eye-level", "movement": "static",
                "focal_mm": 35}},
    {"position_id": "B", "role": "closeup",
     "camera": {"shot_size": "close", "angle": "eye-level", "movement": "slow-push",
                "focal_mm": 50}},
)


def _canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(obj) -> str:
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


def _camera_segment(shot: dict) -> str:
    """从 shot 的 prompt_ir 取镜头语言段（机位推导的创作依据）。"""
    for seg in (shot.get("prompt_ir") or {}).get("segments") or []:
        if seg.get("role") == "camera":
            return str(seg.get("text") or "")
    return ""


def _keyframes_for_shot(shot: dict, index: int) -> list[dict]:
    """为一镜生成 **≥2 个机位**的关键帧规格。

    * 默认 A（建立镜头）+ B（近景）两个机位 —— 满足「至少两个机位」；
    * 镜头语言段（camera segment）作为**创作依据**附在规格里（不篡改原文）；
    * 每个关键帧的内容哈希**按规格实算**（不伪造）。
    """
    camera_text = _camera_segment(shot)
    frames = []
    for preset in _CAMERA_PRESETS:
        spec = {
            "shot_id": shot.get("shot_id"),
            "ordinal": shot.get("ordinal") or (index + 1),
            "position_id": preset["position_id"],
            "role": preset["role"],
            "camera": dict(preset["camera"]),
            "camera_intent": camera_text,
            "duration": shot.get("duration"),
            "fps": shot.get("fps") or 24,
            "derived_from": "camera_presets_v1" + ("+prompt_ir.camera" if camera_text else ""),
        }
        spec["keyframe_sha256"] = _sha256(spec)
        frames.append(spec)
    return frames


def build_previz_manifest(shot_package: dict, *, render: bool = False) -> dict:
    """由 ShotPackage 构建**白模预演清单**（每镜 ≥2 机位关键帧）。

    * 清单挂 `shot_set_hash` 与全部 `shot_id`（**关联 ShotPackage**）；
    * `output_kind=preview`（**预演不冒充成片**，与 P4-07 分型一致）；
    * `render=True` 请求渲染：平台侧**没有**渲染器（渲染在 fork trumanMap）
      ⇒ `render_status=degraded_specs_only`（Q5 降级，**显式**不伪造）。
    """
    if not isinstance(shot_package, dict):
        raise PrevizError("shot_package_invalid", "shot_package 必须是对象")
    shots = shot_package.get("shots") or []
    if not shots:
        raise PrevizError("shot_package_empty", "ShotPackage 无镜头 —— 无预演对象")
    shot_set_hash = str(shot_package.get("shot_set_hash") or "")
    if not shot_set_hash:
        raise PrevizError("shot_set_hash_missing",
                          "ShotPackage 缺 shot_set_hash —— 预演无法关联来源")

    keyframes = []
    for index, shot in enumerate(shots):
        if not shot.get("shot_id"):
            raise PrevizError("shot_id_missing", "第 %d 镜缺 shot_id" % (index + 1))
        keyframes.extend(_keyframes_for_shot(shot, index))

    positions_per_shot: dict[str, int] = {}
    for frame in keyframes:
        positions_per_shot[frame["shot_id"]] = positions_per_shot.get(frame["shot_id"], 0) + 1
    insufficient = [sid for sid, count in positions_per_shot.items() if count < 2]
    if insufficient:
        raise PrevizError(
            "keyframe_positions_insufficient",
            "镜头 %s 的机位不足两个（预演硬要求）" % "、".join(insufficient))

    manifest = {
        "schema": "original/previz-manifest/1",
        "version": PREVIZ_VERSION,
        "shot_set_hash": shot_set_hash,
        "shot_ids": [s.get("shot_id") for s in shots],
        "shot_count": len(shots),
        "keyframes": keyframes,
        "keyframe_count": len(keyframes),
        "positions_per_shot": positions_per_shot,
        "output_kind": "preview",
        "not_final_note": "白模预演是拍摄前的走位/运镜参考 —— **不是成片**，"
                          "不得作为 Final 交付（D11 分型 = preview）",
        "license": PREVIZ_LICENSE,
        "render_status": ("degraded_specs_only" if render else "specs_only"),
        "render_note": ("请求了渲染，但平台侧无渲染器（渲染在 fork trumanMap，"
                        "浏览器 three.js）—— 按 Q5 降级为**仅关键帧规格**，"
                        "不伪造渲染产物" if render else
                        "仅关键帧规格；渲染走 fork trumanMap"),
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    manifest["manifest_sha256"] = _sha256(
        {k: v for k, v in manifest.items() if k != "manifest_sha256"})
    return manifest


def export_previz_keyframes(manifest: dict, out_dir: str | pathlib.Path) -> dict:
    """把关键帧规格**导出落盘**（每帧一个 JSON，带 sha256 清单）。

    返回导出回执：目录、文件清单（路径 + sha256 + bytes）、manifest 哈希。
    """
    if not isinstance(manifest, dict) or not manifest.get("keyframes"):
        raise PrevizError("manifest_invalid", "预演清单无效或没有关键帧")
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    files = []
    for frame in manifest["keyframes"]:
        name = "previz_%s_%s.json" % (frame["shot_id"], frame["position_id"])
        path = out / name
        payload = _canonical(frame)
        path.write_text(payload, encoding="utf-8")
        files.append({
            "path": str(path),
            "shot_id": frame["shot_id"],
            "position_id": frame["position_id"],
            "sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
            "bytes": len(payload.encode("utf-8")),
        })

    index = {
        "manifest_sha256": manifest.get("manifest_sha256"),
        "shot_set_hash": manifest.get("shot_set_hash"),
        "files": files,
        "output_kind": "preview",
    }
    (out / "previz_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return index
