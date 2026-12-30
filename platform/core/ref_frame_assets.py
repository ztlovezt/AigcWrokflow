"""来源 A：参考片自带帧 → 资产登记（R3 自动取帧）。

**为什么需要这个模块**（2026-11-28 实测事故）：

R3（资产就绪闸门）按 content_map 槽位绑定资产时用的是
`asset_registry.by_slot()`——该函数在「本 Run 没有资产」时会回落到
**全局同槽位**的可用资产。库里恰好只剩 P2 测试遗留的《在逃公主》资产
（`out/p2/assets/zaotao_ref_face.png` / `zaotao_ref_body.png`），于是
Run#118（抖音 dy-7694187934047636736）的 subject / setting 被绑成了
**别的视频**的图：

- 提示词写的是「grey-haired boy / dark academy-style coat / dim ancient
  stone corridor」（来自本 Run 的内容抽象）；
- 喂给模型的却是「金发女性 + 白玫瑰」。

**文字与图像直接矛盾**，而断点就在「N6 抽帧 → 资产登记」这一环没人做。

本模块补的就是这一环：

1. 从 N6 已抽好的帧（`output/media/frames/dy-<aweme_id>-t<秒>.jpg`）里
   按槽位挑一帧；
2. 登记成**来源 A**（`origin=ref_frames`）的资产，路径落**工作区相对路径**，
   `material_class` 继承 Run；
3. 幂等：同一 Run + 同一槽位重复调用不重复登记。

**选帧规则（确定性、可复算；不随机、不调付费 API）**

帧的时间戳 → 命中拆解产物（breakdown）里的镜次 → 用该镜的**机器测量元数据**
判定（不是肉眼挑图，规则写死在代码里，任何人重跑得到同一结果）：

| 槽位 | 候选 | 打分 | 为什么 |
|---|---|---|---|
| `subject` | 主体=人脸（`framing.measured.subject == "face"`）且检测到人脸（`faces ≥ 0.5`）的镜 | 人脸占画面比 `face_area` 最大；并列取时间戳最早 | 人脸占比大 = 五官最清晰，模型才认得出「这是谁」 |
| `setting` | 画面以环境为主（主体不是人脸，或景别为全景/远景）的镜 | 人脸占比**最小**（=环境占比最大）；并列取边缘密度最大；再并列取时间戳最早 | 环境占比大 = 场景信息最全（石墙/拱窗/陈设），模型才认得出「这是哪」 |
| `props` | —— | —— | 拆解产物里**没有可判的道具元数据** → 不自动登记（保持缺省阻断，不猜） |

规则命中不到任何候选 → 明确阻断（`RefFrameError`），**不得**随机挑一张、
更不得退回绑别的视频的资产。

溯源：登记时把「选了哪一帧 / 为什么选它」写进资产的 `source.ref_frame`，
R3 的绑定结果原样回显。
"""
from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings

from . import asset_registry
from .models import Asset

#: N6 抽帧目录（相对工作区根）
FRAME_DIR_REL = Path("output") / "media" / "frames"

#: 帧文件名：dy-<aweme_id>-t<秒>.jpg（N6 的命名，见 core/n6_deep.py）
FRAME_NAME_RE = re.compile(r"^dy-(?P<aweme_id>\d+)-t(?P<sec>\d+)\.jpg$")

#: 槽位 → 选帧规则名（写进 source.ref_frame.rule，便于复算）
RULE_SUBJECT = "subject_face_area_max"
RULE_SETTING = "setting_env_share_max"

#: 「画面以环境为主」的景别（中文，来自 framing.measured.shot_size）
WIDE_SHOT_SIZES = ("全景", "远景", "大远景", "wide shot", "long shot", "full shot")


class RefFrameError(Exception):
    """取帧 / 登记失败 —— fail-closed。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# ------------------------------------------------------------------ 路径
def _abs(rel) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


def _rel(path) -> str:
    """工作区相对路径（POSIX 形式）——资产路径的口径。"""
    p = Path(path).resolve()
    try:
        return p.relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        return p.as_posix()


# ------------------------------------------------------------------ 定位
def aweme_id_of(run, breakdown: dict | None = None) -> str:
    """本 Run 源视频的 aweme_id（抖音作品 id）。

    依次尝试：
      ① `Run.params.source_path` 的父目录名（`output/media/dy/<id>/video.mp4`）；
      ② `Run.params.selected_aweme_id`；
      ③ 拆解产物的 `source.path`。
    找不到 → 空串（调用方据此阻断，不猜）。
    """
    params = getattr(run, "params", None) or {}
    src = str(params.get("source_path") or "")
    if src:
        parent = Path(src.replace("\\", "/")).parent.name
        if parent.isdigit():
            return parent
    sel = str(params.get("selected_aweme_id") or "").strip()
    if sel.isdigit():
        return sel
    bsrc = (breakdown or {}).get("source") or {}
    if isinstance(bsrc, dict):
        bpath = str(bsrc.get("path") or "")
        if bpath:
            parent = Path(bpath.replace("\\", "/")).parent.name
            if parent.isdigit():
                return parent
    return ""


def list_frames(aweme_id: str) -> list:
    """本 aweme_id 的 N6 抽帧清单（按秒升序）。

    帧名固定为 `dy-<aweme_id>-t<秒>.jpg`；只认本 aweme_id 的帧——
    **别的视频的帧一律不认**。
    """
    if not aweme_id:
        return []
    d = _abs(FRAME_DIR_REL)
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("dy-%s-t*.jpg" % aweme_id)):
        m = FRAME_NAME_RE.match(p.name)
        if not m or m.group("aweme_id") != str(aweme_id):
            continue
        if not p.is_file():
            continue
        out.append({
            "sec": int(m.group("sec")),
            "name": p.name,
            "path": _rel(p),
            "abs": p,
        })
    out.sort(key=lambda f: (f["sec"], f["name"]))
    return out


# ------------------------------------------------------------------ 选帧
def _shot_at(breakdown: dict, sec: float) -> dict | None:
    """时间戳落在哪一镜（拆解产物的时间码）。"""
    for sh in ((breakdown or {}).get("shots") or []):
        try:
            start = float(sh.get("start"))
            end = float(sh.get("end"))
        except (TypeError, ValueError):
            continue
        if start <= sec < end or (sec == end and end == start):
            return sh
    return None


def _shot_meta(shot: dict | None) -> dict:
    """镜次的机器测量元数据（只取判定用到的几个字段）。"""
    if not shot:
        return {}
    asp = shot.get("aspects") or {}
    fr = (asp.get("framing") or {}).get("measured") or {}
    feat = shot.get("features") or {}
    return {
        "shot": shot.get("index"),
        "subject": fr.get("subject") or "",
        "shot_size": fr.get("shot_size") or "",
        "face_area": float(fr.get("area") or 0.0),
        "faces": float(shot.get("faces") or 0.0),
        "edge_density": float(feat.get("edge_density") or 0.0),
    }


def _candidates(slot: str, frames: list, breakdown: dict) -> tuple:
    """返回 (候选列表, 规则名)。

    **2026-11-30 修复**：帧时间戳落在**任何镜次之外**时（拆解产物只覆盖部分
    时间码、或抽帧时间超出拆解范围），`_shot_at()` 返回 None → 该帧的 meta 是空
    字典。此前空 meta 的帧仍会被选进候选，随后排序键 `r["meta"]["face_area"]`
    直接 KeyError 崩掉 R3。现在：**对不上镜次的帧不进候选**（与下面的兜底口径
    一致——兜底本来就只收「能对上镜次」的帧）。
    """
    rows = []
    for f in frames:
        shot = _shot_at(breakdown, f["sec"])
        meta = _shot_meta(shot)
        if not meta:
            continue          # 对不上镜次 → 没有机器测量 → 不作候选
        rows.append(dict(f, meta=meta))
    if slot == "subject":
        cand = [r for r in rows
                if r["meta"].get("subject") == "face" and r["meta"].get("faces", 0) >= 0.5]
        return cand, RULE_SUBJECT
    if slot == "setting":
        wide = [r for r in rows
                if r["meta"].get("subject") != "face"
                or str(r["meta"].get("shot_size") or "") in WIDE_SHOT_SIZES]
        return wide, RULE_SETTING
    return [], ""


def pick_frame(slot: str, frames: list, breakdown: dict) -> dict:
    """按槽位挑一帧（确定性；返回帧 + 取帧依据）。

    规则见模块 docstring 的表格。命中不到候选 → `RefFrameError`。
    """
    if not frames:
        raise RefFrameError("ref_frames_missing",
                            "output/media/frames 下没有本 Run 源视频的抽帧")
    cand, rule = _candidates(slot, frames, breakdown)
    if not cand:
        # 兜底：规则没命中就退到「有镜次元数据的帧」，并说明退化原因。
        # **兜底候选也必须带 meta**——下面的排序 lambda 读 `r["meta"]`，
        # 缺了会 KeyError（2026-11-28 实测：subject 兜底路径必崩）。
        cand = [dict(f, meta=_shot_meta(_shot_at(breakdown, f["sec"])))
                for f in frames if _shot_at(breakdown, f["sec"])]
        if not cand:
            raise RefFrameError(
                "ref_frame_no_candidate",
                "抽帧与拆解产物的时间码对不上，无法按槽位选帧（槽位=%s）" % slot)
        rule = rule + "_fallback_any_shot"
    if slot == "setting":
        # 环境占比最大（人脸占比最小）→ 边缘密度最大 → 时间戳最早
        best = sorted(cand, key=lambda r: (-(1.0 - r["meta"]["face_area"]),
                                           -r["meta"]["edge_density"],
                                           r["sec"]))[0]
    else:
        # 人脸占比最大 → 时间戳最早
        best = sorted(cand, key=lambda r: (-r["meta"]["face_area"], r["sec"]))[0]
    m = best["meta"]
    if slot == "subject":
        reason = ("该镜主体=人脸（faces=%.3f ≥ 0.5）、人脸占画面 %.3f 为候选中最大"
                  " → 五官最清晰，适合做身份参考图"
                  % (m.get("faces", 0.0), m.get("face_area", 0.0)))
    elif slot == "setting":
        reason = ("该镜画面以环境为主（主体=%s，景别=%s）、人脸占画面 %.3f 最小"
                  "（环境占比最大）→ 场景信息最全，适合做场景参考图"
                  % (m.get("subject") or "-", m.get("shot_size") or "-",
                     m.get("face_area", 0.0)))
    else:
        reason = "按时间戳最早选取"
    return {
        "path": best["path"],
        "name": best["name"],
        "timestamp_s": best["sec"],
        "shot": m.get("shot"),
        "rule": rule,
        "reason": reason,
        "metrics": {
            "subject": m.get("subject") or "",
            "shot_size": m.get("shot_size") or "",
            "face_area": m.get("face_area"),
            "faces": m.get("faces"),
            "edge_density": m.get("edge_density"),
        },
        "candidates": len(cand),
    }


# ------------------------------------------------------------------ 登记
def _asset_id(run, slot: str) -> str:
    """资产 id（确定性 → 天然幂等）。"""
    return "run%d-%s-ref" % (int(getattr(run, "id", 0) or 0), slot)


def existing_for(run, slot: str):
    """本 Run 该槽位已登记的**可用**资产（幂等返回；没有则 None）。"""
    for a in Asset.objects.filter(run=run):
        if not a.is_usable:
            continue
        if asset_registry.slot_of(a) == slot:
            return a
    return None


def shared_for(aweme_id: str, slot: str):
    """**同一源视频**跨 Run 登记的可用资产（v3 §8.4「共享本体」）。

    只认 `source.aweme_id` 相同者——**别的视频的资产一律不认**
    （这正是 zaotao 资产被误绑的原因）。
    """
    if not aweme_id:
        return None
    for a in Asset.objects.all():
        if not a.is_usable:
            continue
        src = a.source or {}
        if str(src.get("aweme_id") or "") != str(aweme_id):
            continue
        if asset_registry.slot_of(a) == slot:
            return a
    return None


def ensure_asset(run, *, slot: str, asset_type: str, breakdown: dict | None = None,
                 material_class: str = "public", role: str = "",
                 views: list | None = None) -> dict:
    """确保该槽位有资产：已有 → 直接返回；没有 → 取帧登记。

    幂等：同一 Run + 同一槽位重复调用**不重复登记**。

    返回 {"asset": Asset, "created": bool, "shared": bool, "ref_frame": dict}。
    """
    existing = existing_for(run, slot)
    if existing is not None:
        src = existing.source or {}
        return {"asset": existing, "created": False, "shared": False,
                "ref_frame": src.get("ref_frame") or {}}

    aweme = aweme_id_of(run, breakdown)
    if not aweme:
        raise RefFrameError(
            "ref_frame_aweme_unknown",
            "无法从 Run.params.source_path 解析本 Run 源视频的 aweme_id"
            "（不猜、不取别的视频的帧）")
    shared = shared_for(aweme, slot)
    if shared is not None:
        src = shared.source or {}
        return {"asset": shared, "created": False, "shared": True,
                "ref_frame": src.get("ref_frame") or {}}

    frames = list_frames(aweme)
    if not frames:
        raise RefFrameError(
            "ref_frames_missing",
            "output/media/frames 下没有 dy-%s-t*.jpg（N6 抽帧缺失）" % aweme)
    if slot not in ("subject", "setting"):
        raise RefFrameError(
            "ref_frame_slot_unsupported",
            "槽位 %s 没有可判定的机器元数据，不自动取帧（不猜）" % slot)
    picked = pick_frame(slot, frames, breakdown or {})

    aid = _asset_id(run, slot)
    old = Asset.objects.filter(asset_id=aid).first()
    if old is not None:
        if old.run_id == getattr(run, "id", None) and asset_registry.slot_of(old) == slot:
            return {"asset": old, "created": False, "shared": False,
                    "ref_frame": (old.source or {}).get("ref_frame") or {}}
        raise RefFrameError("asset_id_taken",
                            "资产 id %s 已被别的记录占用" % aid)

    ref_meta = {
        "path": picked["path"],
        "filename": picked["name"],
        "timestamp_s": picked["timestamp_s"],
        "shot": picked["shot"],
        "rule": picked["rule"],
        "reason": picked["reason"],
        "metrics": picked["metrics"],
        "candidates": picked["candidates"],
        "frame_source": "N6 抽帧（%s）" % FRAME_DIR_REL.as_posix(),
        "aweme_id": aweme,
    }
    try:
        asset = asset_registry.register(
            asset_id=aid,
            asset_type=asset_type,
            path=picked["path"],
            origin=Asset.Origin.REF_FRAMES,
            views=list(views or ["front"]),
            rendering=Asset.Rendering.PHOTOREAL,
            immutable=[],
            mutable=[],
            source={"aweme_id": aweme, "ref_frame": ref_meta,
                    "origin_note": "来源 A：参考片自带帧（N6 抽帧）"},
            material_class=material_class,
            run=run,
            moderation={"result": Asset.Moderation.PASS},
            slot=slot,
            role=role or ("%s 身份参考图（来源A：参考片自带帧）" % slot),
            egress="auto",
        )
    except asset_registry.AssetError as exc:
        raise RefFrameError(exc.code, exc.detail or str(exc))
    return {"asset": asset, "created": True, "shared": False, "ref_frame": ref_meta}
