"""配方能力声明（`config/recipes/*.json`）的读写与跨单元身份一致性比对。

**为什么单独一个模块**：配方能力声明是**配置**，但「比对 → 判定 → 把结论写回
unsupported 清单」是**行为**，两者必须分开：配置可以被别的 agent 读，行为要有
确定的边界与留痕。

**三条硬纪律**：
1. **依赖装不上 → 结论不成立**。mediapipe / face_landmarker.task 拿不到时，
   身份一致性结论只能是 `not_established`（如实记录），**不得**据此改配方；
2. **偏差超阈值 → 写进 unsupported 清单**，不再继续调提示词；
3. 写入清单 = 配方能力边界变更 → 必须同时更新 `recipe_version` 与 `updated_at`。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from django.conf import settings

RECIPE_DIR = Path(settings.WORKSPACE_ROOT) / "config" / "recipes"

#: 身份一致性结论写入清单时使用的条目 id。
IDENTITY_UNSUPPORTED_ID = "cross_unit_identity_drift"


# --------------------------------------------------------------------- 路径
def recipe_path(recipe_key: str = "remake.h3.local_to_api.v1") -> Path:
    return RECIPE_DIR / ("%s.json" % recipe_key)


def load(recipe_key: str = "remake.h3.local_to_api.v1") -> dict:
    p = recipe_path(recipe_key)
    if not p.is_file():
        raise RecipeError("recipe_missing", str(p))
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise RecipeError("recipe_invalid_json", "%s: %s" % (p, exc))


def save(data: dict, recipe_key: str = "remake.h3.local_to_api.v1") -> Path:
    p = recipe_path(recipe_key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


class RecipeError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 质检工具链探测
def _candidate_pythons() -> list[Path]:
    root = Path(settings.WORKSPACE_ROOT)
    out = [
        root / "platform" / ".venv_qa" / "Scripts" / "python.exe",
        root / "platform" / ".venv" / "Scripts" / "python.exe",
        root / "rea-video" / ".venv" / "Scripts" / "python.exe",
    ]
    return [p for p in out if p.is_file()]


def qa_python() -> Path | None:
    """找一个**装了 mediapipe** 的 python（优先隔离的 .venv_qa）。"""
    for p in _candidate_pythons():
        try:
            proc = subprocess.run([str(p), "-c", "import mediapipe"], capture_output=True,
                                  text=True, timeout=60)
            if proc.returncode == 0:
                return p
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def face_landmarker_task() -> Path | None:
    """找 `face_landmarker.task` 模型文件（平台已登记的位置优先）。"""
    root = Path(settings.WORKSPACE_ROOT)
    for rel in (Path("platform") / "models" / "face_landmarker.task",
                Path("models") / "face_landmarker.task",
                Path("_models") / "face_landmarker.task"):
        p = root / rel
        if p.is_file():
            return p
    return None


def probe_tooling() -> dict:
    """实测质检依赖是否齐备（**实测，不是假设**）。"""
    py = qa_python()
    task = face_landmarker_task()
    return {
        "mediapipe_available": py is not None,
        "mediapipe_python": str(py) if py else "",
        "face_landmarker_task_available": task is not None,
        "face_landmarker_task_path": str(task) if task else "",
        "reason": ("" if (py and task) else
                   "mediapipe 未安装" if py is None else
                   "face_landmarker.task 缺失"),
    }


# --------------------------------------------------------------------- 身份一致性
_IDENTITY_SCRIPT = r'''
import json, sys
import cv2
import mediapipe as mp

spec = json.loads(sys.stdin.read())
img = cv2.imread(spec["image"])
if img is None:
    print(json.dumps({"ok": False, "error": "image_unreadable"}))
    raise SystemExit(0)
h, w = img.shape[:2]
out = {"ok": True, "width": w, "height": h, "faces": [], "pose": None}

lm_path = spec.get("task_path")
if lm_path:
    base = mp.tasks.BaseOptions(model_asset_path=lm_path)
    opts = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=base, output_face_blendshapes=False,
        output_facial_transformation_matrixes=False, num_faces=3)
    with mp.tasks.vision.FaceLandmarker.create_from_options(opts) as lm:
        res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
        if res.face_landmarks:
            for faceset in res.face_landmarks:
                xs = [p.x for p in faceset]
                ys = [p.y for p in faceset]
                out["faces"].append({
                    "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
                    "width_ratio": (max(xs) - min(xs)),
                    "height_ratio": (max(ys) - min(ys)),
                    "center_x": sum(xs) / len(xs),
                })

pose_path = spec.get("pose_task_path")
if pose_path:
    try:
        base = mp.tasks.BaseOptions(model_asset_path=pose_path)
        opts = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=base, output_segmentation_masks=False, num_poses=1)
        with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as pl:
            res = pl.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
            if res.pose_landmarks:
                lm = res.pose_landmarks[0]
                def pt(i):
                    return (lm[i].x, lm[i].y) if i < len(lm) and lm[i] else (None, None)
                nose = pt(0); ls = pt(11); rs = pt(12); lh = pt(23); rh = pt(24)
                if nose[0] is not None and ls[0] is not None and rs[0] is not None and lh[0] is not None:
                    shoulder = ((ls[0] + rs[0]) / 2.0, (ls[1] + rs[1]) / 2.0)
                    hip = ((lh[0] + rh[0]) / 2.0, (lh[1] + rh[1]) / 2.0)
                    head = nose[1] - (ls[1] + rs[1]) / 2.0
                    body = abs(hip[1] - shoulder[1])
                    if body > 1e-6:
                        out["pose"] = {"head_body_ratio": round(abs(head) / body, 5),
                                       "shoulder_y": shoulder[1], "hip_y": hip[1]}
    except Exception as exc:  # noqa: BLE001 - 姿态模型缺失不应让整次比对崩掉
        out["pose_error"] = str(exc)

print(json.dumps(out))
'''


def _first_frame(video: Path, out_dir: Path) -> Path | None:
    """抽视频首帧（无 ffprobe 时也可用 ffmpeg 抽）。"""
    import shutil
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / ("%s_first.jpg" % video.stem)
    proc = subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(video),
                           "-frames:v", "1", "-q:v", "2", str(dst)],
                          capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not dst.is_file():
        return None
    return dst


def analyze_unit_image(image: Path, task_path: Path, pose_task_path: Path | None) -> dict:
    """在**装了 mediapipe 的解释器**里跑一次人脸/姿态测量。"""
    py = qa_python()
    if py is None:
        raise RecipeError("mediapipe_unavailable", "未找到装了 mediapipe 的 python")
    spec = {"image": str(image), "task_path": str(task_path),
            "pose_task_path": str(pose_task_path) if pose_task_path else ""}
    proc = subprocess.run([str(py), "-c", _IDENTITY_SCRIPT], input=json.dumps(spec),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600)
    if proc.returncode != 0:
        raise RecipeError("mediapipe_failed", (proc.stderr or "")[-400:])
    line = (proc.stdout or "").strip().splitlines()
    if not line:
        raise RecipeError("mediapipe_no_output", (proc.stderr or "")[-400:])
    try:
        return json.loads(line[-1])
    except ValueError as exc:
        raise RecipeError("mediapipe_bad_output", str(exc))


def compare_identity(unit_frames: dict, *, thresholds: dict | None = None,
                     work_dir: str | None = None) -> dict:
    """跨单元身份一致性比对。

    `unit_frames` = `{"G1": "path/to/frame.jpg", ...}`（图片；给视频也行，会自动抽首帧）。
    **依赖不齐 → 直接 `not_established`**，不返回任何结论。
    """
    tooling = probe_tooling()
    if not tooling["mediapipe_available"] or not tooling["face_landmarker_task_available"]:
        return {
            "status": "not_established",
            "reason": tooling["reason"] or "质检依赖不齐",
            "tooling": tooling,
            "conclusion_holds": False,
            "note": "依赖装不上 → 该结论**不成立**，如实记录，不得据此改配方",
        }
    task = Path(tooling["face_landmarker_task_path"])
    pose_task = None
    pose_candidates = list((Path(settings.WORKSPACE_ROOT) / "platform" / "models").glob(
        "pose_landmarker*.task"))
    if pose_candidates:
        pose_task = pose_candidates[0]

    wdir = Path(settings.WORKSPACE_ROOT) / (work_dir or "out/identity_check")
    wdir.mkdir(parents=True, exist_ok=True)
    measurements = {}
    for unit, raw in unit_frames.items():
        src = Path(raw)
        if not src.is_absolute():
            src = Path(settings.WORKSPACE_ROOT) / src
        if not src.is_file():
            measurements[unit] = {"ok": False, "error": "file_missing", "path": str(src)}
            continue
        img = src
        if src.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm", ".avi"):
            img = _first_frame(src, wdir)
            if img is None:
                measurements[unit] = {"ok": False, "error": "first_frame_failed"}
                continue
        try:
            measurements[unit] = analyze_unit_image(img, task, pose_task)
        except RecipeError as exc:
            measurements[unit] = {"ok": False, "error": exc.code, "detail": exc.detail}

    ok_units = {k: v for k, v in measurements.items() if v.get("ok") and v.get("faces")}
    if len(ok_units) < 2:
        return {
            "status": "not_established",
            "reason": "可用单元不足 2 个（无法做跨单元比对）",
            "tooling": tooling, "measurements": measurements,
            "conclusion_holds": False,
        }

    th = dict({"head_body_ratio_abs_delta": 0.08, "face_width_ratio_max": 1.35})
    th.update(thresholds or {})

    pairs = []
    units = sorted(ok_units)
    for i in range(len(units)):
        for j in range(i + 1, len(units)):
            a, b = ok_units[units[i]], ok_units[units[j]]
            fa = max(a["faces"], key=lambda f: f["width_ratio"])
            fb = max(b["faces"], key=lambda f: f["width_ratio"])
            ratio = (fb["width_ratio"] / fa["width_ratio"]) if fa["width_ratio"] else None
            rec = {"a": units[i], "b": units[j],
                   "face_width_a": round(fa["width_ratio"], 5),
                   "face_width_b": round(fb["width_ratio"], 5),
                   "face_width_ratio": round(ratio, 5) if ratio else None,
                   "exceeded": False, "reasons": []}
            if ratio is not None:
                if ratio > th["face_width_ratio_max"] or ratio < 1.0 / th["face_width_ratio_max"]:
                    rec["exceeded"] = True
                    rec["reasons"].append(
                        "人脸宽度比 %.4f 超出 [%.4f, %.4f]"
                        % (ratio, 1.0 / th["face_width_ratio_max"], th["face_width_ratio_max"]))
            ha = (a.get("pose") or {}).get("head_body_ratio")
            hb = (b.get("pose") or {}).get("head_body_ratio")
            if ha is not None and hb is not None:
                delta = abs(ha - hb)
                rec["head_body_a"] = ha
                rec["head_body_b"] = hb
                rec["head_body_delta"] = round(delta, 5)
                if delta > th["head_body_ratio_abs_delta"]:
                    rec["exceeded"] = True
                    rec["reasons"].append("头身比偏差 %.4f > %.4f"
                                           % (delta, th["head_body_ratio_abs_delta"]))
            pairs.append(rec)

    exceeded = [p for p in pairs if p["exceeded"]]
    return {
        "status": "exceeded" if exceeded else "within_threshold",
        "conclusion_holds": True,
        "tooling": tooling,
        "thresholds": th,
        "measurements": measurements,
        "pairs": pairs,
        "exceeded_pairs": exceeded,
        "units_compared": units,
    }


# --------------------------------------------------------------------- 写回清单
def record_identity_finding(result: dict, *,
                             recipe_key: str = "remake.h3.local_to_api.v1",
                             note: str = "") -> dict:
    """把身份一致性结论写进配方声明。

    - 超阈值 → **新增/更新 unsupported 里的「跨单元身份不一致」条目**
      （不再继续调提示词）；
    - 未超阈值 → 记 `status: within_threshold`；
    - 依赖不齐 → 记 `status: not_established`（**结论不成立**）。
    """
    data = load(recipe_key)
    from django.utils import timezone
    now = timezone.now().isoformat()
    ic = data.setdefault("identity_consistency", {})
    ic["updated_at"] = now
    ic["result"] = {
        "status": result.get("status"),
        "conclusion_holds": bool(result.get("conclusion_holds")),
        "units_compared": result.get("units_compared") or [],
        "exceeded_pairs": result.get("exceeded_pairs") or [],
        "thresholds": result.get("thresholds") or {},
        "reason": result.get("reason") or "",
        "tooling": result.get("tooling") or {},
    }
    if result.get("status") == "exceeded":
        ic["status"] = "exceeded"
        ic["status_reason"] = ("跨单元身份偏差超阈值 → 已写入 unsupported 清单，"
                               "不再继续调提示词")
        entry = {
            "id": IDENTITY_UNSUPPORTED_ID,
            "title": "跨单元身份不一致",
            "statement": "本配方不支持「跨单元身份严格一致」。",
            "reason": ("G1/G2/G3 全出片后实测：人脸宽度比 / 头身比偏差超阈值"
                       "（%s）→ 同一角色在不同生成单元之间会漂移。"
                       % ("；".join("；".join(p.get("reasons") or [])
                                    for p in (result.get("exceeded_pairs") or [])))),
            "impact": ("跨单元的「同一个人」只能靠人工挑选与剪辑规避，"
                       "不能靠配方保证；下游凡依赖跨单元身份一致的设计都不成立。"),
            "workaround": ("在分镜阶段把身份锚定到**单元内**；跨单元差异用剪辑遮蔽；"
                           "需要严格一致时改走付费 2K 链路（P4）。"),
            "evidence": {"kind": "measurement",
                         "detail": result.get("exceeded_pairs") or [],
                         "thresholds": result.get("thresholds") or {}},
            "status": "established",
            "owner": "P2-B",
            "established_at": now,
        }
        items = data.setdefault("unsupported", [])
        idx = next((i for i, e in enumerate(items)
                    if e.get("id") == IDENTITY_UNSUPPORTED_ID), None)
        if idx is None:
            items.append(entry)
        else:
            entry["established_at"] = items[idx].get("established_at", now)
            items[idx] = entry
        data["recipe_version"] = "p2-recipe-capability/2"
        data["updated_at"] = now
        if note:
            data.setdefault("notes", []).append({"at": now, "text": note})
        save(data, recipe_key)
    elif result.get("status") == "not_established":
        ic["status"] = "not_established"
        ic["status_reason"] = ("质检依赖不齐（%s）→ **结论不成立**，"
                               "如实记录，未据此改配方" % (result.get("reason") or ""))
        data["updated_at"] = now
        save(data, recipe_key)
    else:
        ic["status"] = "within_threshold"
        ic["status_reason"] = "跨单元身份偏差在阈值内（本次不新增不支持条目）"
        data["updated_at"] = now
        save(data, recipe_key)
    return data


def capability_view(recipe_key: str = "remake.h3.local_to_api.v1") -> dict:
    """对外视图：配方能力声明（含 unsupported 清单）。"""
    data = load(recipe_key)
    return {
        "recipe_key": data.get("recipe_key"),
        "recipe_version": data.get("recipe_version"),
        "owner": data.get("owner"),
        "updated_at": data.get("updated_at"),
        "unsupported": data.get("unsupported") or [],
        "unsupported_ids": [e.get("id") for e in (data.get("unsupported") or [])],
        "identity_consistency": data.get("identity_consistency") or {},
        "invariants": data.get("invariants") or [],
    }
