"""来源 A·单元级：按**单元的镜次范围**从源视频抽帧 → 单元级参考图资产。

**为什么需要这个模块**（2026-11-30 实测事故 · Run#118「复刻·马尔芙小姐」）：

Run#118 的**全部单元**，工作流里的 LoadImage 引用**完全相同**：

    G1  [(200,'dy-7694187934047636736-t70.jpg'), (201,'dy-7694187934047636736-t10.jpg')]
    G2  [(200,'dy-7694187934047636736-t70.jpg'), (201,'dy-7694187934047636736-t10.jpg')]
    G3  [(200,'dy-7694187934047636736-t70.jpg'), (201,'dy-7694187934047636736-t10.jpg')]
    …   G4…G7 一模一样

于是每个单元生成的视频，它的「身份参考图」和「场景参考图」**都不是该单元画面的
截图** → 与实际拉片不符，更与该单元的场景特性不符。**视频复刻因此失去价值。**

根因有三处（缺一不可），本模块治的是第一处（其余两处在 `core/remake_views.py`
的 R3 与 `_tools/remake/build_workflow_from_units.py`）：

1. `core/ref_frame_assets.py` 的 `pick_frame(slot, frames, breakdown)` 是
   **全 Run 级**选帧——subject 取「全片人脸占比最大」的那一帧、setting 取
   「全片环境占比最大」的那一帧，**完全不看单元**；
2. `build_workflow_from_units.py` 把「全 Run 的两条绑定」灌给每个单元；
3. N6 抽帧太稀（Run#118 只有 8 帧 / 22 镜）→ 多数单元的时间范围内**根本没有帧**。

**本模块的做法（把选帧口径从「全 Run」下沉到「单元」）**：

| 步骤 | 做法 | 为什么 |
|---|---|---|
| ① 时间范围 | 单元所含镜次（breakdown 的 `start`/`end`）的并集 | 单元 = 一段连续镜头，它自己的画面才是它的参考 |
| ② 抽帧 | ffmpeg 从**源视频**在该范围内取帧，输出 `out/runs/run-<id>/ref_frames/<单元>/` | N6 的 8 帧覆盖不了 11 个单元；**幂等**（已存在即复用） |
| ③ 主体/场景分选 | 沿用 `ref_frame_assets` 的**机器测量**口径（`aspects.framing.measured` 的 subject/shot_size/area + `faces`） | **不靠肉眼**；任何人重跑得到同一结果 |
| ④ 失败留痕 | 失败记**原因码**（`unit_ref_*`），不抛异常打断 R3 | 抽帧是「锦上添花」，不能把整条链卡死 |

**粒度诚实说明**：机器测量是**逐镜**的，因此选帧粒度也是逐镜——候选点取
「单元所含每个镜次的中点」。单元**只有一镜**时，主体槽与场景槽必然落到同一帧；
此时**如实标注** `same_frame=true`，**不假装有两张不同的图**。
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from django.conf import settings

from . import asset_registry
from . import ref_frame_assets
from .models import Asset

#: 单元级抽帧的受管目录名（挂在 Run 目录下）
FRAME_SUBDIR = "ref_frames"

#: 抽帧的 JPEG 质量（与 N6 的 `-q:v 3` 保持一致，便于肉眼比对）
JPEG_Q = "3"

#: 每单元最多抽多少张候选帧（防「单元含很多镜」时抽帧爆炸）
MAX_CANDIDATES = 6

#: 短镜（不足该秒数）取 起点+0.02s 而不是中点（太短时中点会贴边）
MIN_SHOT_DUR = 0.2

#: 小于该字节数的图视为「空白/低信息帧」，不参与「跨单元重图」判定
#: （纯色帧压缩后只有几 KB；拿它当身份参考图本就没意义，为此阻断是误报）
MIN_MEANINGFUL_BYTES = 4096

# ------------------------------------------------------------------ 原因码
ERR_NO_VIDEO = "unit_ref_source_video_missing"
ERR_FFMPEG = "unit_ref_ffmpeg_missing"
ERR_EXTRACT = "unit_ref_extract_failed"
ERR_NO_RANGE = "unit_ref_time_range_unknown"
ERR_NO_CANDIDATE = "unit_ref_no_candidate"
ERR_SLOT_UNAVAILABLE = "unit_ref_slot_unavailable"


class UnitFrameError(Exception):
    """单元级取帧失败 —— fail-soft（留痕，不崩 R3）。"""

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


def run_frames_dir(run) -> Path:
    """本 Run 的单元级抽帧目录（受管：`out/runs/run-<id>/ref_frames/`）。"""
    return _abs(Path("out") / "runs" / ("run-%d" % int(getattr(run, "id", 0) or 0))
                / FRAME_SUBDIR)


def source_video_of(run) -> Path | None:
    """本 Run 的源视频（抽帧的输入）。

    口径：① `run.params.source_path`；② 由 aweme_id 推 `output/media/dy/<id>/video.mp4`。
    找不到 → None（调用方留痕原因码，**不猜别的视频**）。
    """
    params = getattr(run, "params", None) or {}
    src = str(params.get("source_path") or "").strip()
    if src:
        p = Path(src)
        if not p.is_absolute():
            p = _abs(p)
        if p.is_file():
            return p
        alt = asset_registry.repo_root() / src
        if alt.is_file():
            return alt
    aweme = ref_frame_assets.aweme_id_of(run)
    if aweme:
        p = _abs(Path("output") / "media" / "dy" / aweme / "video.mp4")
        if p.is_file():
            return p
    return None


def frame_filename(run, unit_id: str, shot, sec: float) -> str:
    """抽帧文件名（**必须全局唯一**）。

    为什么文件名要带单元与镜次：ComfyUI 的 input/ 是**平铺目录**，工作流的
    LoadImage 只认文件名——两个单元若用同一个文件名，后拷进去的那张会把前一张
    **覆盖**掉，于是「每单元各用自己的图」在 ComfyUI 侧又退化回「全 Run 共用一张」。
    """
    uid = re.sub(r"[^A-Za-z0-9]+", "-", str(unit_id or "X")).strip("-").upper() or "X"
    shot_part = ("shot%d" % int(shot)) if shot is not None else "mid"
    return "run%s-%s-%s-t%.3f.jpg" % (int(getattr(run, "id", 0) or 0), uid,
                                     shot_part, float(sec))


# ------------------------------------------------------------------ 单元范围
def _shots_by_index(breakdown: dict) -> dict:
    out = {}
    for sh in ((breakdown or {}).get("shots") or []):
        try:
            idx = int(sh.get("index"))
        except (TypeError, ValueError):
            continue
        out[idx] = sh
    return out


def unit_range(unit: dict, breakdown: dict) -> dict | None:
    """单元的时间范围（秒）+ 所含镜次。

    口径：**优先**用 breakdown 里该单元所含镜次的 `start`/`end` 并集（最准——
    镜次时间码是拆解产物的事实）；breakdown 缺时间码时回落到单元自带的
    `start`/`end`（求解器给的）。两者都拿不到 → None（调用方留痕）。
    """
    shots = []
    for x in (unit.get("shots") or []):
        try:
            shots.append(int(x))
        except (TypeError, ValueError):
            continue
    bd = _shots_by_index(breakdown)
    starts, ends = [], []
    for idx in shots:
        sh = bd.get(idx)
        if not sh:
            continue
        try:
            starts.append(float(sh.get("start")))
            ends.append(float(sh.get("end")))
        except (TypeError, ValueError):
            continue
    if starts and ends:
        return {"start": min(starts), "end": max(ends), "shots": shots,
                "source": "breakdown_shots"}
    try:
        s = float(unit.get("start"))
        e = float(unit.get("end"))
    except (TypeError, ValueError):
        return None
    if e <= s:
        return None
    return {"start": s, "end": e, "shots": shots, "source": "unit_bounds"}


def candidate_points(unit: dict, breakdown: dict,
                     max_candidates: int = MAX_CANDIDATES) -> list:
    """单元内的候选抽帧时间点（确定性）。

    规则：单元所含**每个镜次的中点**（镜次边界来自 breakdown）。这既是
    「单元范围内取点」，也是「逐镜等距取点」——因为机器测量是逐镜的，只有按镜
    取点，主体/场景分选才有依据。

    · 镜次太短（< 0.2s）→ 取 起点+0.02s（仍在镜内，避免中点贴边）；
    · breakdown 里没有该镜次 → 跳过；
    · 一个镜都取不到 → 回落：取**单元范围中点**（仍在范围内）；
    · 超过 `max_candidates` → 取前 N 个并标注 `truncated`（不静默截断）。
    """
    rng = unit_range(unit, breakdown)
    if not rng:
        return []
    bd = _shots_by_index(breakdown)
    out = []
    for idx in rng["shots"]:
        sh = bd.get(idx)
        if not sh:
            continue
        try:
            s = float(sh.get("start"))
            e = float(sh.get("end"))
        except (TypeError, ValueError):
            continue
        if e <= s:
            continue
        sec = s + (e - s) / 2.0 if (e - s) >= MIN_SHOT_DUR else s + 0.02
        sec = round(sec, 3)
        if not (rng["start"] <= sec <= rng["end"]):
            continue
        out.append({"sec": sec, "shot": idx,
                    "shot_start": round(s, 3), "shot_end": round(e, 3)})
    if not out:
        sec = round((rng["start"] + rng["end"]) / 2.0, 3)
        out.append({"sec": sec, "shot": None,
                    "shot_start": round(rng["start"], 3),
                    "shot_end": round(rng["end"], 3)})
    truncated = len(out) > max_candidates
    if truncated:
        out = out[:max_candidates]
    for p in out:
        p["truncated"] = truncated
    return out


# ------------------------------------------------------------------ 抽帧
def _ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def extract_frame(video, sec: float, dst: Path) -> dict:
    """从源视频抽一帧到 `dst`（**幂等**：文件已存在且非空 → 复用，不重复抽）。

    返回 {"ok", "code", "detail", "path", "sec", "reused", "bytes"}。
    失败**不抛异常**——返回原因码，由调用方留痕。
    """
    dst = Path(dst)
    if dst.is_file() and dst.stat().st_size > 0:
        return {"ok": True, "code": "", "detail": "", "path": dst,
                "sec": sec, "reused": True, "bytes": dst.stat().st_size}
    exe = _ffmpeg()
    if not exe:
        return {"ok": False, "code": ERR_FFMPEG,
                "detail": "ffmpeg 不在 PATH（抽帧失败）", "path": dst, "sec": sec,
                "reused": False, "bytes": 0}
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return {"ok": False, "code": ERR_EXTRACT,
                "detail": "建目录失败：%s" % exc, "path": dst, "sec": sec,
                "reused": False, "bytes": 0}
    cmd = [exe, "-v", "error", "-y", "-ss", "%.3f" % max(float(sec), 0.0),
           "-i", str(video), "-frames:v", "1", "-q:v", JPEG_Q, str(dst)]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        rc, err = proc.returncode, (proc.stderr or "")
    except FileNotFoundError as exc:
        return {"ok": False, "code": ERR_FFMPEG, "detail": str(exc), "path": dst,
                "sec": sec, "reused": False, "bytes": 0}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "code": ERR_EXTRACT, "detail": str(exc), "path": dst,
                "sec": sec, "reused": False, "bytes": 0}
    if rc != 0 or not dst.is_file() or dst.stat().st_size == 0:
        # 半成品不能留：否则下一次幂等检查会把「失败的空壳」当成已抽好的帧。
        try:
            if dst.is_file():
                dst.unlink()
        except OSError:
            pass
        return {"ok": False, "code": ERR_EXTRACT,
                "detail": (err or "ffmpeg 返回码 %s" % rc)[-300:], "path": dst,
                "sec": sec, "reused": False, "bytes": 0}
    return {"ok": True, "code": "", "detail": "", "path": dst, "sec": sec,
            "reused": False, "bytes": dst.stat().st_size}


# ------------------------------------------------------------------ 选帧
def pick_unit_frames(run, unit: dict, breakdown: dict, *,
                     video=None, max_candidates: int = MAX_CANDIDATES) -> dict:
    """抽取并选出**这个单元**自己的主体帧 / 场景帧。

    返回结构：
      {"unit", "range", "candidates": [...], "frames": [...],
       "subject": {...}|None, "setting": {...}|None,
       "same_frame": bool, "failures": [...], "ok": bool}
    """
    uid = str(unit.get("id") or "")
    rng = unit_range(unit, breakdown)
    out = {
        "unit": uid, "range": rng, "candidates": [], "frames": [],
        "subject": None, "setting": None, "same_frame": False,
        "failures": [], "ok": False,
    }
    if not rng:
        out["failures"].append({
            "code": ERR_NO_RANGE,
            "detail": "单元 %s 的时间范围不可得（既无 breakdown 镜次时间码，"
                      "也无单元 start/end）" % uid,
        })
        return out
    video = Path(video) if video else source_video_of(run)
    if not video or not Path(video).is_file():
        out["failures"].append({
            "code": ERR_NO_VIDEO,
            "detail": "找不到本 Run 的源视频（%s）——不猜别的视频"
                      % (run.params.get("source_path") if getattr(run, "params", None) else ""),
        })
        return out
    base = run_frames_dir(run) / uid
    frames = []
    for cand in candidate_points(unit, breakdown, max_candidates=max_candidates):
        dst = base / frame_filename(run, uid, cand["shot"], cand["sec"])
        res = extract_frame(video, cand["sec"], dst)
        row = {
            "sec": cand["sec"],
            "shot": cand["shot"],
            "shot_start": cand["shot_start"],
            "shot_end": cand["shot_end"],
            "path": _rel(res["path"]),
            "name": res["path"].name,
            "ok": res["ok"],
            "code": res.get("code") or "",
            "detail": res.get("detail") or "",
            "reused": bool(res.get("reused")),
            "bytes": int(res.get("bytes") or 0),
            "truncated": bool(cand.get("truncated")),
        }
        out["candidates"].append(row)
        if not row["ok"]:
            out["failures"].append({"code": row["code"] or ERR_EXTRACT,
                                    "detail": "单元 %s t=%.3f 抽帧失败：%s"
                                              % (uid, row["sec"], row["detail"]),
                                    "sec": row["sec"], "shot": row["shot"]})
            continue
        frames.append(row)
    out["frames"] = frames
    if not frames:
        if not out["failures"]:
            out["failures"].append({"code": ERR_NO_CANDIDATE,
                                    "detail": "单元 %s 范围内没有可用的抽帧点" % uid})
        return out
    # —— 主体 / 场景分选：**沿用** ref_frame_assets 的机器测量口径 ——
    picks = {}
    for slot in ("subject", "setting"):
        try:
            picked = ref_frame_assets.pick_frame(slot, frames, breakdown or {})
        except ref_frame_assets.RefFrameError as exc:
            out["failures"].append({"code": ERR_SLOT_UNAVAILABLE,
                                    "detail": "单元 %s 选 %s 帧失败：%s"
                                              % (uid, slot, exc.detail or exc.code)})
            continue
        src = next((f for f in frames if f["path"] == picked["path"]), None)
        if src is None:
            continue
        picks[slot] = {
            "slot": slot,
            "path": src["path"],
            "name": src["name"],
            "timestamp_s": src["sec"],
            "shot": src["shot"],
            "rule": picked["rule"],
            "reason": picked["reason"],
            "metrics": picked["metrics"],
            "candidates": picked["candidates"],
            "bytes": src["bytes"],
            "reused": src["reused"],
        }
    out["subject"] = picks.get("subject")
    out["setting"] = picks.get("setting")
    out["same_frame"] = bool(
        out["subject"] and out["setting"]
        and out["subject"]["path"] == out["setting"]["path"])
    out["ok"] = bool(out["subject"] or out["setting"])
    return out


# ------------------------------------------------------------------ 登记
def _unit_asset_id(run, unit_id: str, slot: str) -> str:
    """单元级资产的 id（**全局唯一** → 必须带单元标识）。

    例：`run118-G3-subject-ref`。
    """
    uid = re.sub(r"[^A-Za-z0-9]+", "-", str(unit_id or "X")).strip("-").upper() or "X"
    return "run%s-%s-%s-ref" % (int(getattr(run, "id", 0) or 0), uid, slot)


def register_unit_ref(run, unit_id: str, slot: str, frame: dict, *,
                       asset_type: str, material_class: str = "public",
                       role: str = "") -> dict:
    """把一帧登记成**单元级**资产（`origin=ref_frames`）。

    **不设 `slot`**：单元级资产的 `source` 里只写 `unit_slot`。
    原因：`asset_registry.by_run_slot()` / `by_slot()` 按 `slot` 检索**本 Run 的
    槽位资产**；若单元级资产也带 `slot=subject`，Run 级检索会捡走某个单元的帧
    当作「整个 Run 的身份图」——那正是本次要根治的「全 Run 共用一张图」。
    """
    aid = _unit_asset_id(run, unit_id, slot)
    old = Asset.objects.filter(asset_id=aid).first()
    if old is not None:
        # 幂等：资产是不可变事实，**不覆盖**；直接复用已登记的那条。
        return {"asset": old, "created": False}
    meta = {
        "path": frame["path"],
        "filename": frame["name"],
        "timestamp_s": frame["timestamp_s"],
        "shot": frame["shot"],
        "rule": frame["rule"],
        "reason": frame["reason"],
        "metrics": frame["metrics"],
        "candidates": frame["candidates"],
        "frame_source": "按单元镜次范围从源视频抽帧（%s）"
                        % (Path("out") / "runs" / ("run-%d" % int(getattr(run, "id", 0) or 0))
                           / FRAME_SUBDIR).as_posix(),
    }
    try:
        asset = asset_registry.register(
            asset_id=aid,
            asset_type=asset_type,
            path=frame["path"],
            origin=Asset.Origin.REF_FRAMES,
            views=["front"],
            rendering=Asset.Rendering.PHOTOREAL,
            immutable=[],
            mutable=[],
            source={
                "origin": Asset.Origin.REF_FRAMES,
                "scope": "unit",
                "unit_id": str(unit_id),
                "unit_slot": slot,
                "unit_ref_frame": meta,
                "origin_note": "来源 A·单元级：按单元镜次范围从源视频抽帧",
            },
            material_class=material_class,
            run=run,
            moderation={"result": Asset.Moderation.PASS},
            slot="",            # ← 故意留空：不得被 Run 级槽位检索捡走
            role=role or ("%s 身份参考图（来源A·单元级：%s 自己的画面）"
                          % (slot, unit_id)),
            egress="auto",
        )
    except asset_registry.AssetError as exc:
        raise UnitFrameError(exc.code, exc.detail or str(exc))
    return {"asset": asset, "created": True}


#: 槽位 → 资产类型 / 角色文案（与 content_map 的 VISUAL_SLOTS 口径一致）
SLOT_ASSET_TYPES = {"subject": "character", "setting": "scene"}


def ensure_unit_assets(run, unit: dict, breakdown: dict, *,
                       material_class: str = "public",
                       max_candidates: int = MAX_CANDIDATES) -> dict:
    """为**一个单元**产出并登记它自己的参考图绑定。

    返回 {"unit", "bindings": [...], "picks": {...}, "report": {...}}。
    任何失败都**留痕**（原因码）而不是抛异常——R3 不能因为抽帧失败而崩。
    """
    uid = str(unit.get("id") or "")
    picks = pick_unit_frames(run, unit, breakdown, max_candidates=max_candidates)
    bindings = []
    for slot in ("subject", "setting"):
        frame = picks.get(slot)
        if not frame:
            if not any(f.get("code") == ERR_SLOT_UNAVAILABLE
                       for f in picks["failures"]):
                picks["failures"].append({
                    "code": ERR_SLOT_UNAVAILABLE,
                    "detail": "单元 %s 选不出 %s 帧（范围内没有符合口径的画面）"
                              % (uid, slot),
                })
            continue
        try:
            reg = register_unit_ref(
                run, uid, slot, frame,
                asset_type=SLOT_ASSET_TYPES.get(slot, "character"),
                material_class=material_class,
                role="%s 参考图（来源A·单元级：%s 自己的画面）"
                     % ("身份" if slot == "subject" else "场景", uid))
        except UnitFrameError as exc:
            picks["failures"].append({"code": exc.code, "detail": exc.detail})
            continue
        asset = reg["asset"]
        fname = asset_registry.publish_to_comfyui_input(asset)
        bindings.append({
            "slot": slot,
            "asset_id": asset.asset_id,
            "content_sha256": asset.content_sha256,
            "views_used": list(asset.views or []),
            "role": (asset.source or {}).get("role") or "",
            "filename": fname,
            "asset_type": asset.asset_type,
            "origin": asset.origin,
            "material_class": asset.material_class,
            "egress": asset_registry.egress_of(asset),
            "asset_path": asset.path,
            "asset_run_id": asset.run_id,
            "unit_id": uid,
            "ref_frame": (asset.source or {}).get("unit_ref_frame") or {},
            "unit_ref_frame": {
                "timestamp_s": frame["timestamp_s"],
                "shot": frame["shot"],
                "rule": frame["rule"],
                "reason": frame["reason"],
                "metrics": frame["metrics"],
                "same_frame_as_other_slot": bool(picks.get("same_frame")),
                "unit_range": picks.get("range"),
                "unit_shots": (picks.get("range") or {}).get("shots") or [],
            },
            "ref_frame_auto_registered": bool(reg.get("created")),
        })
    report = {
        "unit": uid,
        "shots": (picks.get("range") or {}).get("shots") or [],
        "range": picks.get("range"),
        "candidates": picks.get("candidates") or [],
        "same_frame": bool(picks.get("same_frame")),
        "ok": bool(bindings),
        "failures": picks.get("failures") or [],
        "subject": picks.get("subject"),
        "setting": picks.get("setting"),
    }
    return {"unit": uid, "bindings": bindings, "picks": picks, "report": report}


# ------------------------------------------------------------------ 强约束
def check_duplicate_unit_refs(unit_bindings: dict) -> dict:
    """强约束：**同一 Run 内，不同单元的参考图不得相同**（除非确实同一镜次）。

    这是 2026-11-30「所有单元共用同两张参考图」的**防复发**闸。

    判定口径：**图片内容哈希**相同 = 同一张图（文件名不同也算同一张——
    真正喂进模型的是字节）。
    豁免：
      · 两个单元**确实共用同一镜次**（镜号在两边的 shots 里都有）→ 允许共用；
      · 图太小（< %d 字节，纯色/空白帧）→ 不参与判定（拿空白帧当身份参考图
        本就没意义，为此阻断是误报）。
    """ % MIN_MEANINGFUL_BYTES
    by_sha = {}
    for uid, binds in (unit_bindings or {}).items():
        for rb in binds or []:
            sha = rb.get("content_sha256") or ""
            if not sha:
                continue
            by_sha.setdefault(sha, []).append({
                "unit": uid,
                "slot": rb.get("slot"),
                "asset_id": rb.get("asset_id"),
                "shot": ((rb.get("ref_frame") or {}).get("shot")),
                "bytes": _asset_bytes(rb),
            })
    violations, shared = [], []
    for sha, rows in sorted(by_sha.items()):
        units_involved = sorted({r["unit"] for r in rows})
        if len(units_involved) < 2:
            continue
        shots = [r["shot"] for r in rows]
        if all(s is not None for s in shots) and len(set(shots)) == 1:
            shared.append({"content_sha256": sha, "units": units_involved,
                           "shot": shots[0]})
            continue
        if all((r["bytes"] or 0) < MIN_MEANINGFUL_BYTES for r in rows):
            shared.append({"content_sha256": sha, "units": units_involved,
                           "shot": None, "note": "低信息帧（<%d 字节），不判定"
                                                  % MIN_MEANINGFUL_BYTES})
            continue
        violations.append({
            "content_sha256": sha,
            "units": units_involved,
            "shots": sorted({s for s in shots if s is not None}),
            "assets": sorted({r["asset_id"] for r in rows if r.get("asset_id")}),
        })
    return {
        "violations": violations,
        "shared_same_shot": shared,
        "checked_units": sorted((unit_bindings or {}).keys()),
    }


def _asset_bytes(rb: dict) -> int:
    """绑定对应文件的字节数（拿不到就当 0 → 视为低信息，不参与重图判定）。"""
    path = rb.get("asset_path") or ""
    if not path:
        return 0
    p = Path(path)
    if not p.is_absolute():
        p = asset_registry.repo_root() / path
    try:
        return p.stat().st_size
    except OSError:
        return 0
