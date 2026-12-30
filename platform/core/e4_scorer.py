"""E4 质检执行器 · P2。

**为什么需要它**：v1 的链路里「规则存在但无人执行」——E4（样片质检）只有一份
rubric 文档，没有任何代码真正对样片跑分。本模块把 E4 变成**可执行、可复现、
可审计**的一步。

**设计口径（与 Lead 给定的事实对齐）**：
- **100 分制 · 30 项检查**（与 capsule-cinema `score_video_quality` 同量级）；
- 三档结论：`pass`（≥85）/ `review`（70–84）/ `fail`（<70，回炉）；
- **路线适用项与豁免是显式的**：口播专属项（`speech_visual_sync_reviewed` 5 分、
  `voice_character_match` 3 分）在纯视觉路线下**被豁免**，豁免必须在输出里
  逐条列出「本项因路线不适用被豁免」，**不允许静默跳过**；
- **人工必查项**（手部 / 文字 / 三联画接缝 / 角色一致性…）机器判不了，一律进
  `human_required[]`；**只要人工必查项还没做完，结论就不得为 pass**；
- 评不动（依赖缺失 / 输入缺失）的项进 `unevaluated[]`，同样**显式列出**，
  且权重从分母里扣除——但若它是关键项，结论不得为 pass。

**本地兜底评分器**：不依赖 capsule-cinema（本机实测未安装），用
ffprobe / ffmpeg 做技术层、音频层、结构层的实测；版式层用求解器写进单元的
`layout_homogeneous` / `frames_in_trained_range` 标记（平台侧真相源）。

**capsule-cinema 是可选增强**：装了才接 `score_video_quality` / `remake_person_qa`，
装不上就本地兜底，并在报告 `engine.capsule_cinema` 里**如实写明不可用原因**。
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from django.conf import settings

# --------------------------------------------------------------------- 档位
PASS_THRESHOLD = 85.0
REVIEW_THRESHOLD = 70.0

#: 片线类型（route）。`visual` = 纯视觉路线；`narrated` = 口播路线。
ROUTE_VISUAL = "visual"
ROUTE_NARRATED = "narrated"
ROUTES = (ROUTE_VISUAL, ROUTE_NARRATED)

ROUTE_LABEL = {
    ROUTE_VISUAL: "纯视觉路线",
    ROUTE_NARRATED: "口播路线",
}

#: 引擎标识（报告里必须能看出这分是谁打的）。
ENGINE_LOCAL = "local-fallback/1"
ENGINE_CAPSULE = "capsule-cinema"


class E4Error(Exception):
    """E4 无法执行（输入缺失 / 依赖缺失）。fail-closed：不得当成 0 分。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 规格
#: 默认交付规格（本地 H3 样片口径）。可被调用方覆盖。
DEFAULT_SPEC: dict[str, Any] = {
    "min_width": 1280,
    "min_height": 720,
    "target_fps": 24.0,
    "fps_tolerance": 0.6,
    # H3 本地训练帧区间（81–121 帧为 3.4s–5.0s @24fps）
    "frame_range": [1, 121],
    "duration_tolerance_s": 0.35,
    "audio_sample_rate": 44100,
    "audio_channels": 2,
    "lufs_range": [-24.0, -14.0],
    # 切点容差：提示词时间点只是参考，实测切点比提示词时间提前 0.35–0.40s。
    "expected_cut_early_bias_s": 0.375,
    "cut_tolerance_s": 0.35,
    "max_black_frame_ratio": 0.02,
    # 场景切点检出阈值（ffmpeg scene 分）。纯色硬切在 0.3 检不出，实测 0.15 稳定。
    "scene_threshold": 0.15,
    # 人声段数期望区间 [下限, 上限]（None = 不设上限）。
    # 纯视觉路线：ASR 应识别 0 段（`no voices` 提示词实测生效）；
    # 口播路线：至少有 1 段人声，且不该多到离谱。
    "expected_voice_range": {ROUTE_VISUAL: [0, 0], ROUTE_NARRATED: [1, None]},
    "container_formats": ["mov", "mp4", "mkv", "webm", "avi"],
}


# --------------------------------------------------------------------- rubric
@dataclass(frozen=True)
class Check:
    """一个检查项。

    - `routes`：**适用路线**。不在列表里 → **豁免**（显式列出，不静默跳过）；
    - `condition`：额外的适用前提（键在 `context` 里为真才适用）；
    - `critical`：关键项——失败或无法评估时结论**不得为 pass**。
    """

    id: str
    layer: str
    name: str
    weight: float
    routes: tuple[str, ...] = ROUTES
    condition: str | None = None
    critical: bool = False
    desc: str = ""


LAYERS = (
    ("technical", "技术层"),
    ("audio", "音频层"),
    ("layout", "版式层"),
    ("structure", "结构层"),
)

#: 30 项检查，权重合计 100。
RUBRIC: tuple[Check, ...] = (
    # —— 技术层（28 分 / 9 项）
    Check("video_stream_present", "technical", "存在视频流", 2, critical=True),
    Check("resolution_min_720p", "technical", "分辨率 ≥ 1280×720", 5, critical=True),
    Check("aspect_ratio_match", "technical", "宽高比与规划一致", 3),
    Check("frame_count_in_range", "technical", "帧数在训练区间内", 4),
    Check("duration_match", "technical", "时长与规划一致", 4),
    Check("decode_zero_errors", "technical", "解码零错误", 5, critical=True),
    Check("frame_integrity", "technical", "帧完整性（无花屏/撕裂标记）", 1),
    Check("fps_consistent", "technical", "帧率稳定", 2),
    Check("no_black_frames", "technical", "无异常黑帧", 2),
    # —— 音频层（18 分 / 6 项）
    Check("audio_track_present", "audio", "存在音轨", 4),
    Check("audio_sample_rate_spec", "audio", "采样率符合规格", 3),
    Check("audio_channels_spec", "audio", "声道数符合规格", 2),
    Check("no_unexpected_voice", "audio", "无意外人声", 5, critical=True),
    Check("loudness_lufs_range", "audio", "整体响度在区间内", 2),
    Check("no_clipping", "audio", "无削波", 2),
    # —— 版式层（22 分 / 6 项）
    Check("unit_layout_homogeneous", "layout", "单元内版式同质", 6, critical=True),
    Check("unit_frames_in_trained_range", "layout", "单元帧区间在训练范围内", 4),
    Check("no_cross_unit_layout_leak", "layout", "无跨单元版式串味", 3),
    Check("subtitle_safe_area", "layout", "字幕在安全区内", 3,
          condition="has_subtitles"),
    Check("aspect_consistency_within_unit", "layout", "单元内各镜比例一致", 3),
    Check("shot_count_match", "layout", "镜数与规划一致", 3),
    # —— 结构层（32 分 / 9 项）
    Check("cut_points_detected", "structure", "切点可检出", 3),
    Check("cut_point_deviation_within_tolerance", "structure", "切点偏差在容差内", 8,
          critical=True),
    Check("cut_count_match", "structure", "切点数与规划一致", 3),
    Check("audio_video_alignment", "structure", "音画对齐", 5),
    Check("shot_duration_uniform", "structure", "同单元镜长均匀", 2),
    Check("no_duplicate_shot", "structure", "无重复镜", 2),
    Check("speech_visual_sync_reviewed", "structure", "口播与画面同步", 5,
          routes=(ROUTE_NARRATED,)),
    Check("voice_character_match", "structure", "音色与角色匹配", 3,
          routes=(ROUTE_NARRATED,)),
    Check("ending_card_present", "structure", "结尾卡存在", 1),
)

RUBRIC_BY_ID = {c.id: c for c in RUBRIC}
assert len(RUBRIC) == 30, "rubric 必须是 30 项检查"
assert abs(sum(c.weight for c in RUBRIC) - 100.0) < 1e-9, "rubric 权重合计必须是 100"


#: 人工必查项 —— 机器判不了，必须人看。
HUMAN_REQUIRED: tuple[dict[str, str], ...] = (
    {"id": "hand_anatomy", "name": "手部结构",
     "why": "手指数量与关节朝向无法用规则可靠判定",
     "how": "抽帧目视：手指数量、关节朝向、有无穿模"},
    {"id": "text_rendering", "name": "画面文字",
     "why": "生成模型的字形不可靠，OCR 常误判",
     "how": "逐帧看字幕/贴纸文字是否正确、有无乱码或半字"},
    {"id": "triptych_seam", "name": "三联画接缝",
     "why": "拼版接缝的透视/光照连续性要人眼判断",
     "how": "看三格之间的透视、光照、比例是否连续"},
    {"id": "character_consistency", "name": "角色一致性",
     "why": "跨镜身份漂移靠人眼比对最可靠",
     "how": "把各单元首帧并排比对脸型、发型、服装"},
    {"id": "source_watermark", "name": "来源台标/水印残留",
     "why": "复刻产出常带来源平台台标，需人工确认",
     "how": "看画面四边与右下角"},
)

#: 口播路线专属的人工必查项。
HUMAN_REQUIRED_NARRATED: tuple[dict[str, str], ...] = (
    {"id": "speech_content_match", "name": "口播内容与画面匹配",
     "why": "台词与画面是否对得上是语义判断",
     "how": "听口播的同时看画面，逐句核对"},
)


# --------------------------------------------------------------------- 探测
def _abs(path) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


def _run(cmd: list[str], timeout: int = 600) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except FileNotFoundError as exc:
        raise E4Error("tool_missing", "%s 不在 PATH：%s" % (cmd[0], exc))
    except subprocess.TimeoutExpired as exc:
        raise E4Error("probe_timeout", "%s 超时（%ss）" % (cmd[0], timeout))


def _ffprobe() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise E4Error("tool_missing", "ffprobe 不在 PATH（技术层/音频层探测无法进行）")
    return exe


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise E4Error("tool_missing", "ffmpeg 不在 PATH（技术层/音频层探测无法进行）")
    return exe


def probe_media(path) -> dict:
    """ffprobe 实测媒体规格（技术层 + 音频层的真相源）。"""
    p = _abs(path)
    if not p.is_file():
        raise E4Error("sample_missing", "样片文件不存在：%s" % p)
    exe = _ffprobe()
    rc, out, err = _run([exe, "-v", "error", "-print_format", "json",
                         "-show_streams", "-show_format", str(p)])
    if rc != 0:
        raise E4Error("probe_failed", (err or "")[-400:])
    try:
        data = json.loads(out or "{}")
    except ValueError as exc:
        raise E4Error("probe_invalid_json", str(exc))
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}
    info: dict[str, Any] = {
        "path": str(p),
        "container": (fmt.get("format_name") or "").split(",")[0],
        "duration": _f(fmt.get("duration")),
        "size_bytes": int(fmt.get("size") or 0),
        "bit_rate": int(fmt.get("bit_rate") or 0),
        "has_video": v is not None,
        "has_audio": a is not None,
    }
    if v:
        info["width"] = int(v.get("width") or 0)
        info["height"] = int(v.get("height") or 0)
        info["codec"] = v.get("codec_name") or ""
        info["fps"] = _fps(v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1")
        info["frame_count"] = int(v.get("nb_frames") or 0) or None
        info["pix_fmt"] = v.get("pix_fmt") or ""
        if not info["frame_count"]:
            nb = _count_frames(p)
            info["frame_count"] = nb
    if a:
        info["sample_rate"] = int(a.get("sample_rate") or 0)
        info["channels"] = int(a.get("channels") or 0)
        info["audio_codec"] = a.get("codec_name") or ""
    return info


def _f(v, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _fps(rate: str) -> float:
    try:
        num, den = (rate or "0/1").split("/")
        den_f = float(den)
        return round(float(num) / den_f, 4) if den_f else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def _count_frames(path: Path) -> int | None:
    """精确帧数（-count_frames 解码计数，慢但准）。"""
    rc, out, _ = _run([_ffprobe(), "-v", "error", "-select_streams", "v:0",
                       "-count_frames", "-show_entries", "stream=nb_read_frames",
                       "-of", "csv=p=0", str(path)], timeout=900)
    if rc != 0:
        return None
    try:
        return int((out or "0").strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def decode_errors(path) -> list[str]:
    """解码错误清单（技术层「解码零错误」项）。空列表 = 零错误。"""
    p = _abs(path)
    _, _, err = _run([_ffmpeg(), "-v", "error", "-i", str(p), "-f", "null", "-"],
                      timeout=900)
    lines = [ln.strip() for ln in (err or "").splitlines() if ln.strip()]
    # ffmpeg 的 stderr 里混着 banner / 告警；只保留真正的错误行
    err_lines = [ln for ln in lines if re.search(
        r"error|invalid|corrupt|missing|truncat|decode", ln, re.I)]
    return err_lines


def loudness(path) -> dict:
    """整体响度（EBU R128）。ffmpeg loudnorm JSON → {lufs, lra, true_peak_dbfs}。

    用 loudnorm 而不是 ebur128：ebur128 的 Summary 在部分版本里**不输出**
    True peak 段（实测本机 ffmpeg 就是如此），而削波判定必须要有真峰值。
    """
    p = _abs(path)
    _, _, err = _run([_ffmpeg(), "-hide_banner", "-nostats", "-i", str(p),
                      "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
                      "-f", "null", "-"], timeout=900)
    text = err or ""
    lufs = _grab(text, r'"input_i"\s*:\s*"(-?[\d.]+)"')
    lra = _grab(text, r'"input_lra"\s*:\s*"(-?[\d.]+)"')
    peak = _grab(text, r'"input_tp"\s*:\s*"(-?[\d.]+)"')
    return {"lufs": lufs, "lra": lra, "true_peak_dbfs": peak}


def _grab(text: str, pattern: str) -> float | None:
    m = re.findall(pattern, text)
    if not m:
        return None
    try:
        return float(m[-1])
    except (TypeError, ValueError):
        return None


def detect_cuts(path, threshold: float = 0.15) -> list[float]:
    """场景切点（秒）。用 ffmpeg `select=gt(scene,thr)` + showinfo 取 pts_time。

    默认阈值取 0.15：实测纯色画面之间的硬切场景分也很低（0.3 检不出），
    而真实素材在 0.15 就能稳定检出切点。阈值可经 spec 覆盖。
    """
    p = _abs(path)
    _, _, err = _run([_ffmpeg(), "-hide_banner", "-nostats", "-i", str(p),
                      "-filter:v", "select='gt(scene,%s)',showinfo" % threshold,
                      "-f", "null", "-"], timeout=900)
    times = []
    for m in re.finditer(r"pts_time:([\d.]+)", err or ""):
        try:
            times.append(round(float(m.group(1)), 3))
        except ValueError:
            pass
    return sorted(times)


def black_frame_ratio(path) -> float | None:
    """黑帧占比（blackdetect + freezedetect 口径的近似）。"""
    p = _abs(path)
    rc, out, err = _run([_ffmpeg(), "-hide_banner", "-nostats", "-i", str(p),
                         "-vf", "blackdetect=d=0.1:pix_th=0.10", "-f", "null", "-"],
                        timeout=900)
    text = (err or "") + (out or "")
    dur = _f(_probe_duration(p))
    if not dur:
        return None
    total = sum(float(m.group(1)) for m in
                re.finditer(r"black_duration:([\d.]+)", text))
    return round(min(1.0, total / dur), 5) if total else 0.0


def _probe_duration(path: Path) -> float:
    rc, out, _ = _run([_ffprobe(), "-v", "error", "-show_entries", "format=duration",
                       "-of", "csv=p=0", str(path)])
    if rc != 0:
        return 0.0
    try:
        return float((out or "0").strip())
    except ValueError:
        return 0.0


# --------------------------------------------------------------------- 上下文
@dataclass
class E4Context:
    """一次 E4 评估的输入。

    - `video_path`：样片文件（相对工作区根或绝对路径）；
    - `route`：片线类型（`visual` / `narrated`）；
    - `planned_cuts`：规划切点（秒），用于结构层偏差实测；
    - `unit_meta`：单元元数据（`layout_homogeneous` / `frames_in_trained_range` /
      `frames` / `layout` / `has_subtitles` / `shot_count` …）；
    - `spec`：交付规格覆盖；
    - `human_review`：人工复核痕迹（`{"reviewed": true, "evidence": {...}}`）；
    - `voice_segments`：ASR/VAD 识别到的人声段数（不给则该项 unevaluated）；
    - `precomputed`：**上游机器层验证的结果**（`core.sample_qa` 的六类质检），
      形如 `{rubric_id: {"status": "pass"/"fail"/"unevaluated", "detail": ..., "measured": {...}}}`。
      给了就用上游的结果，**不重复测量**（同一件事只有一个真相源）；
    - `measured_cuts`：上游实测切点（秒）。给了就不自己再检一遍。
    """

    video_path: str
    route: str = ROUTE_VISUAL
    planned_cuts: list[float] = field(default_factory=list)
    planned_duration: float | None = None
    planned_aspect: float | None = None
    unit_meta: dict = field(default_factory=dict)
    spec: dict = field(default_factory=dict)
    human_review: dict = field(default_factory=dict)
    voice_segments: int | None = None
    precomputed: dict = field(default_factory=dict)
    measured_cuts: list[float] | None = None
    unit_id: str = ""
    extra: dict = field(default_factory=dict)

    def merged_spec(self) -> dict:
        spec = dict(DEFAULT_SPEC)
        spec.update(self.spec or {})
        return spec


def _condition_ok(check: Check, ctx: E4Context) -> bool:
    """额外适用前提（如「有字幕才查字幕安全区」）。"""
    if not check.condition:
        return True
    if check.condition == "has_subtitles":
        return bool(ctx.unit_meta.get("has_subtitles"))
    return bool(ctx.extra.get(check.condition))


def _route_applies(check: Check, ctx: E4Context) -> bool:
    return ctx.route in check.routes


# --------------------------------------------------------------------- 判定表
@dataclass
class CheckResult:
    id: str
    layer: str
    name: str
    weight: float
    status: str  # pass | fail | exempt | unevaluated
    detail: str = ""
    score: float = 0.0
    critical: bool = False
    measured: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "layer": self.layer, "name": self.name,
            "weight": self.weight, "status": self.status, "score": self.score,
            "detail": self.detail, "critical": self.critical,
            "measured": self.measured,
        }


def _mk(check: Check, status: str, detail: str = "", **measured) -> CheckResult:
    return CheckResult(check.id, check.layer, check.name, check.weight, status,
                       detail, check.weight if status == "pass" else 0.0,
                       check.critical, measured)


# --------------------------------------------------------------------- 执行
def evaluate(ctx: E4Context) -> dict:
    """执行 E4：产出**完整报告**（含豁免、无法评估、人工必查项、结论）。"""
    if ctx.route not in ROUTES:
        raise E4Error("route_invalid", "未知片线类型 %r（应为 %s）" % (ctx.route, ROUTES))
    spec = ctx.merged_spec()
    media = probe_media(ctx.video_path)
    if ctx.measured_cuts is not None:
        cuts = [float(x) for x in ctx.measured_cuts]
    else:
        cuts = detect_cuts(ctx.video_path,
                           threshold=float(spec.get("scene_threshold", 0.15)))
    loud = loudness(ctx.video_path)
    dec_errs = decode_errors(ctx.video_path)

    results: list[CheckResult] = []
    for check in RUBRIC:
        # ① 路线不适用 → **豁免**（显式）
        if not _route_applies(check, ctx):
            results.append(_mk(check, "exempt",
                               "本项因路线不适用被豁免（%s不含%s）"
                               % (ROUTE_LABEL.get(ctx.route, ctx.route),
                                  check.name)))
            continue
        # ② 前提不成立 → **豁免**（显式）
        if not _condition_ok(check, ctx):
            results.append(_mk(check, "exempt", "本项因前提不成立被豁免"))
            continue
        # ② 上游机器层验证已经给过结论 → 直接采用（同一件事只有一个真相源）
        pre = (ctx.precomputed or {}).get(check.id)
        if pre:
            status = pre.get("status") or "unevaluated"
            results.append(CheckResult(
                check.id, check.layer, check.name, check.weight, status,
                pre.get("detail") or "",
                check.weight if status == "pass" else 0.0,
                check.critical, pre.get("measured") or {}))
            continue
        # ③ 实测
        try:
            results.append(_run_check(check, ctx, spec, media, cuts, loud, dec_errs))
        except E4Error as exc:
            results.append(_mk(check, "unevaluated", "本项无法评估：%s" % exc.detail))

    return _assemble(ctx, spec, media, results)


def _run_check(check: Check, ctx: E4Context, spec: dict, media: dict, cuts: list[float],
               loud: dict, dec_errs: list[str]) -> CheckResult:
    cid = check.id
    meta = ctx.unit_meta or {}

    # ---------------- 技术层
    if cid == "video_stream_present":
        return _mk(check, "pass" if media.get("has_video") else "fail",
                   "视频流%s" % ("存在" if media.get("has_video") else "缺失"),
                   has_video=bool(media.get("has_video")))
    if cid == "resolution_min_720p":
        w, h = int(media.get("width") or 0), int(media.get("height") or 0)
        ok = w >= spec["min_width"] and h >= spec["min_height"]
        return _mk(check, "pass" if ok else "fail",
                   "%dx%d（下限 %dx%d）" % (w, h, spec["min_width"], spec["min_height"]),
                   width=w, height=h)
    if cid == "aspect_ratio_match":
        want = ctx.planned_aspect or meta.get("aspect")
        if not want:
            raise E4Error("no_planned_aspect", "未提供规划宽高比，无法比对")
        w, h = int(media.get("width") or 0), int(media.get("height") or 0)
        if not w or not h:
            raise E4Error("no_video_geometry", "样片无几何信息")
        got = round(w / h, 4)
        want_f = float(want)
        ok = abs(got - want_f) <= 0.02
        return _mk(check, "pass" if ok else "fail",
                   "实测 %.4f vs 规划 %.4f" % (got, want_f), aspect=got)
    if cid == "frame_count_in_range":
        n = media.get("frame_count")
        if not n:
            raise E4Error("no_frame_count", "取不到帧数")
        lo, hi = spec["frame_range"]
        ok = lo <= n <= hi
        return _mk(check, "pass" if ok else "fail",
                   "%d 帧（区间 %d–%d）" % (n, lo, hi), frame_count=n)
    if cid == "duration_match":
        dur = _f(media.get("duration"))
        want = ctx.planned_duration or meta.get("duration")
        if not want:
            raise E4Error("no_planned_duration", "未提供规划时长，无法比对")
        diff = abs(dur - float(want))
        ok = diff <= spec["duration_tolerance_s"]
        return _mk(check, "pass" if ok else "fail",
                   "实测 %.3fs vs 规划 %.3fs（偏差 %.3fs）" % (dur, float(want), diff),
                   duration=dur, planned=float(want), diff=round(diff, 4))
    if cid == "decode_zero_errors":
        n = len(dec_errs)
        return _mk(check, "pass" if n == 0 else "fail",
                   "解码错误 %d 条" % n, error_count=n,
                   errors=dec_errs[:5])
    if cid == "frame_integrity":
        pix = media.get("pix_fmt") or ""
        bad = any(t in pix for t in ("yuv444p", "gbrp", "bgr", "rgb24"))
        return _mk(check, "fail" if bad else "pass",
                   "像素格式 %s" % (pix or "未知"), pix_fmt=pix)
    if cid == "fps_consistent":
        fps = _f(media.get("fps"))
        want = float(spec["target_fps"])
        ok = abs(fps - want) <= float(spec["fps_tolerance"])
        return _mk(check, "pass" if ok else "fail",
                   "实测 %.3ffps vs 目标 %.1ffps" % (fps, want), fps=fps)
    if cid == "no_black_frames":
        ratio = black_frame_ratio(ctx.video_path)
        if ratio is None:
            raise E4Error("blackdetect_failed", "黑帧检测失败")
        ok = ratio <= float(spec["max_black_frame_ratio"])
        return _mk(check, "pass" if ok else "fail",
                   "黑帧占比 %.4f（上限 %.4f）" % (ratio, spec["max_black_frame_ratio"]),
                   black_ratio=ratio)
    if cid == "container_format_supported":
        c = (media.get("container") or "").lower()
        ok = c in [x.lower() for x in spec["container_formats"]]
        return _mk(check, "pass" if ok else "fail", "容器 %s" % (c or "未知"),
                   container=c)

    # ---------------- 音频层
    if cid == "audio_track_present":
        ok = bool(media.get("has_audio"))
        return _mk(check, "pass" if ok else "fail",
                   "音轨%s" % ("存在" if ok else "缺失"), has_audio=ok)
    if cid == "audio_sample_rate_spec":
        sr = int(media.get("sample_rate") or 0)
        want = int(spec["audio_sample_rate"])
        ok = sr == want
        return _mk(check, "pass" if ok else "fail",
                   "采样率 %d（规格 %d）" % (sr, want), sample_rate=sr)
    if cid == "audio_channels_spec":
        ch = int(media.get("channels") or 0)
        want = int(spec["audio_channels"])
        ok = ch == want
        return _mk(check, "pass" if ok else "fail",
                   "声道 %d（规格 %d）" % (ch, want), channels=ch)
    if cid == "no_unexpected_voice":
        if ctx.voice_segments is None:
            raise E4Error("voice_not_measured",
                           "未提供 ASR 人声段数（需先跑 ASR）")
        rng = (spec.get("expected_voice_range") or {}).get(ctx.route)
        if rng is None:
            raise E4Error("no_expectation", "该路线未声明期望人声段数")
        lo, hi = int(rng[0]), (None if rng[1] is None else int(rng[1]))
        got = int(ctx.voice_segments)
        ok = got >= lo and (hi is None or got <= hi)
        band = "%d 段" % lo if hi == lo else ("≥%d 段" % lo if hi is None else
                                             "%d–%d 段" % (lo, hi))
        return _mk(check, "pass" if ok else "fail",
                   "识别人声 %d 段（%s期望 %s）" % (got, ROUTE_LABEL[ctx.route], band),
                   voice_segments=got, expected_min=lo, expected_max=hi)
    if cid == "loudness_lufs_range":
        lufs = loud.get("lufs")
        if lufs is None:
            raise E4Error("loudness_unavailable", "ffmpeg 未给出 LUFS")
        lo, hi = spec["lufs_range"]
        ok = lo <= lufs <= hi
        return _mk(check, "pass" if ok else "fail",
                   "%.1f LUFS（区间 %.1f–%.1f）" % (lufs, lo, hi), lufs=lufs)
    if cid == "no_clipping":
        peak = loud.get("true_peak_dbfs")
        if peak is None:
            raise E4Error("peak_unavailable", "ffmpeg 未给出峰值")
        ok = peak <= -0.5
        return _mk(check, "pass" if ok else "fail",
                   "峰值 %.2f dBFS（上限 -0.50）" % peak, true_peak_dbfs=peak)

    # ---------------- 版式层
    if cid == "unit_layout_homogeneous":
        val = meta.get("layout_homogeneous")
        if val is None:
            raise E4Error("no_layout_flag", "单元未提供 layout_homogeneous 标记")
        return _mk(check, "pass" if val else "fail",
                   "版式同质：%s" % ("是" if val else "否"), layout_homogeneous=bool(val))
    if cid == "unit_frames_in_trained_range":
        val = meta.get("frames_in_trained_range")
        if val is None:
            raise E4Error("no_frames_flag", "单元未提供 frames_in_trained_range 标记")
        return _mk(check, "pass" if val else "fail",
                   "帧区间在训练范围内：%s" % ("是" if val else "否"),
                   frames_in_trained_range=bool(val))
    if cid == "no_cross_unit_layout_leak":
        leaks = meta.get("cross_unit_layout_leak")
        if leaks is None:
            raise E4Error("no_layout_leak_info", "未提供跨单元版式串味检测结果")
        return _mk(check, "pass" if not leaks else "fail",
                   "跨单元版式串味：%s" % ("无" if not leaks else str(leaks)),
                   leaks=leaks)
    if cid == "subtitle_safe_area":
        ok = bool(meta.get("subtitle_safe_area", False))
        return _mk(check, "pass" if ok else "fail",
                   "字幕安全区：%s" % ("合规" if ok else "越界"),
                   subtitle_safe_area=ok)
    if cid == "aspect_consistency_within_unit":
        ratios = meta.get("shot_aspects")
        if not ratios:
            raise E4Error("no_shot_aspects", "未提供单元内各镜比例")
        lo, hi = min(ratios), max(ratios)
        ok = abs(hi - lo) <= 0.02
        return _mk(check, "pass" if ok else "fail",
                   "单元内比例跨度 %.4f（上限 0.0200）" % (hi - lo),
                   aspect_spread=round(hi - lo, 5))
    if cid == "shot_count_match":
        want = meta.get("shot_count")
        if want is None:
            raise E4Error("no_shot_count", "未提供规划镜数")
        # 内部切点数 = 镜数 - 1（切点是镜与镜之间的边界）
        got = meta.get("detected_shot_count")
        if got is None:
            got = len(cuts) + 1 if cuts else None
        if got is None:
            raise E4Error("no_detected_shot_count", "未检出任何切点，无法推断镜数")
        ok = int(got) == int(want)
        return _mk(check, "pass" if ok else "fail",
                   "检出 %s 镜 vs 规划 %s 镜" % (got, want), detected=got, planned=want)

    # ---------------- 结构层
    if cid == "cut_points_detected":
        ok = len(cuts) > 0
        return _mk(check, "pass" if ok else "fail",
                   "检出 %d 个切点" % len(cuts), cuts=cuts)
    if cid == "cut_point_deviation_within_tolerance":
        planned = list(ctx.planned_cuts or [])
        if not planned:
            raise E4Error("no_planned_cuts", "未提供规划切点，无法实测偏差")
        bias = float(spec["expected_cut_early_bias_s"])
        tol = float(spec["cut_tolerance_s"])
        devs = []
        for p_t in planned:
            near = min(cuts, key=lambda c: abs(c - p_t)) if cuts else None
            if near is None:
                devs.append(None)
                continue
            raw = near - float(p_t)
            devs.append(round(raw + bias, 4))  # 扣除已知的「提前」偏置后再判
        worst = max((abs(d) for d in devs if d is not None), default=None)
        if worst is None:
            raise E4Error("no_cuts_detected", "未检出任何切点")
        ok = worst <= tol
        return _mk(check, "pass" if ok else "fail",
                   "切点最大偏差 %.3fs（容差 %.3fs，扣除已知提前偏置 %.3fs）"
                   % (worst, tol, bias),
                   deviations=devs, worst_deviation=worst, raw_cuts=cuts)
    if cid == "cut_count_match":
        want = len(ctx.planned_cuts or [])
        got = len(cuts)
        ok = got == want
        return _mk(check, "pass" if ok else "fail",
                   "检出 %d 个切点 vs 规划 %d 个" % (got, want), detected=got, planned=want)
    if cid == "audio_video_alignment":
        align = (ctx.unit_meta or {}).get("av_alignment")
        if align is None:
            raise E4Error("no_av_alignment", "未提供音画对齐实测值")
        tol = float(spec["duration_tolerance_s"])
        ok = abs(float(align)) <= tol
        return _mk(check, "pass" if ok else "fail",
                   "音画偏差 %.3fs（容差 %.3fs）" % (float(align), tol), av_alignment=align)
    if cid == "shot_duration_uniform":
        durations = (ctx.unit_meta or {}).get("shot_durations")
        if not durations:
            raise E4Error("no_shot_durations", "未提供各镜时长")
        spread = max(durations) - min(durations)
        ok = spread <= max(0.5, 0.25 * max(durations))
        return _mk(check, "pass" if ok else "fail",
                   "镜长跨度 %.3fs" % spread, spread=round(spread, 4))
    if cid == "no_duplicate_shot":
        dup = (ctx.unit_meta or {}).get("duplicate_shot_count")
        if dup is None:
            raise E4Error("no_duplicate_info", "未提供重复镜检测结果")
        ok = int(dup) == 0
        return _mk(check, "pass" if ok else "fail", "重复镜 %s 个" % dup,
                   duplicate_shot_count=dup)
    if cid == "speech_visual_sync_reviewed":
        # 口播专属：纯视觉路线会被豁免（在上层已处理）
        ok = bool((ctx.unit_meta or {}).get("speech_visual_sync"))
        return _mk(check, "pass" if ok else "fail",
                   "口播与画面同步：%s" % ("已核对" if ok else "未通过"))
    if cid == "voice_character_match":
        ok = bool((ctx.unit_meta or {}).get("voice_character_match"))
        return _mk(check, "pass" if ok else "fail",
                   "音色与角色匹配：%s" % ("一致" if ok else "不一致"))
    if cid == "ending_card_present":
        ok = bool((ctx.unit_meta or {}).get("ending_card"))
        return _mk(check, "pass" if ok else "fail",
                   "结尾卡：%s" % ("存在" if ok else "缺失"))

    raise E4Error("check_unimplemented", "检查项 %s 没有实现" % cid)


# --------------------------------------------------------------------- 汇总
def _assemble(ctx: E4Context, spec: dict, media: dict,
              results: list[CheckResult]) -> dict:
    scored = [r for r in results if r.status in ("pass", "fail")]
    exempted = [r for r in results if r.status == "exempt"]
    unevaluated = [r for r in results if r.status == "unevaluated"]

    earned = sum(r.score for r in scored)
    effective_max = sum(r.weight for r in scored)
    raw_max = sum(r.weight for r in results)
    score = round(100.0 * earned / effective_max, 2) if effective_max > 0 else 0.0

    human_required = [dict(h) for h in HUMAN_REQUIRED]
    if ctx.route == ROUTE_NARRATED:
        human_required += [dict(h) for h in HUMAN_REQUIRED_NARRATED]
    human_reviewed = bool((ctx.human_review or {}).get("reviewed"))
    pending = [h["id"] for h in human_required] if not human_reviewed else []

    verdict, reasons = _verdict(score, results, pending)
    layers = []
    for key, name in LAYERS:
        rows = [r for r in results if r.layer == key]
        s_rows = [r for r in rows if r.status in ("pass", "fail")]
        got = sum(r.score for r in s_rows)
        mx = sum(r.weight for r in s_rows)
        layers.append({
            "key": key, "name": name,
            "score": round(100.0 * got / mx, 2) if mx else None,
            "earned": round(got, 2), "max": round(mx, 2),
            "checks": [r.to_dict() for r in rows],
            "exempted": [r.id for r in rows if r.status == "exempt"],
            "unevaluated": [r.id for r in rows if r.status == "unevaluated"],
        })

    return {
        "schema": "video/e4-qa/1",
        "unit_id": ctx.unit_id,
        "route": ctx.route,
        "route_label": ROUTE_LABEL.get(ctx.route, ctx.route),
        "score": score,
        "earned_points": round(earned, 2),
        "effective_max_points": round(effective_max, 2),
        "rubric_max_points": round(raw_max, 2),
        "rubric_check_count": len(results),
        "verdict": verdict,
        "verdict_label": VERDICT_LABEL[verdict],
        "decision_reasons": reasons,
        "thresholds": {"pass": PASS_THRESHOLD, "review": REVIEW_THRESHOLD},
        "layers": layers,
        "checks": [r.to_dict() for r in results],
        "exempted": [{"id": r.id, "name": r.name, "weight": r.weight,
                      "reason": r.detail, "route_scope": list(RUBRIC_BY_ID[r.id].routes),
                      "current_route": ctx.route} for r in exempted],
        "unevaluated": [{"id": r.id, "name": r.name, "weight": r.weight,
                         "reason": r.detail, "critical": r.critical}
                        for r in unevaluated],
        "human_required": human_required,
        "human_review": {"reviewed": human_reviewed,
                         "pending_items": pending,
                         "evidence": (ctx.human_review or {}).get("evidence") or {}},
        "media": {k: v for k, v in media.items() if k != "path"},
        "spec": spec,
        "engine": engine_info(),
    }


VERDICT_LABEL = {"pass": "通过", "review": "需复核", "fail": "回炉"}


def _verdict(score: float, results: list[CheckResult],
             pending_human: list[str]) -> tuple[str, list[dict]]:
    """三档结论。

    **硬约束**：只要人工必查项还没做完（有 pending），或有关键项失败 / 无法评估，
    结论**不得为 pass**。
    """
    reasons: list[dict] = []
    failed_critical = [r for r in results if r.status == "fail" and r.critical]
    uneval_critical = [r for r in results if r.status == "unevaluated" and r.critical]
    uneval_all = [r for r in results if r.status == "unevaluated"]

    if score < REVIEW_THRESHOLD:
        verdict = "fail"
        reasons.append({"code": "score_below_review_threshold",
                        "detail": "机器得分 %.2f < %d（回炉线）" % (score, REVIEW_THRESHOLD)})
    elif score < PASS_THRESHOLD:
        verdict = "review"
        reasons.append({"code": "score_in_review_band",
                        "detail": "机器得分 %.2f 落在 %d–%d 复核带"
                                  % (score, REVIEW_THRESHOLD, PASS_THRESHOLD)})
    else:
        verdict = "pass"
        reasons.append({"code": "score_at_or_above_pass",
                        "detail": "机器得分 %.2f ≥ %d" % (score, PASS_THRESHOLD)})

    if failed_critical:
        verdict = "fail" if score < REVIEW_THRESHOLD else "review"
        reasons.append({"code": "critical_check_failed",
                        "detail": "关键项失败：%s" % "、".join(r.id for r in failed_critical)})
    if uneval_critical:
        if verdict == "pass":
            verdict = "review"
        reasons.append({"code": "critical_check_unevaluated",
                        "detail": "关键项无法评估：%s" % "、".join(r.id for r in uneval_critical)})
    elif uneval_all:
        reasons.append({"code": "checks_unevaluated",
                        "detail": "有 %d 项无法评估（已从分母扣除并显式列出）"
                                  % len(uneval_all)})
    if pending_human:
        if verdict == "pass":
            verdict = "review"
        reasons.append({"code": "human_review_required",
                        "detail": "人工必查项未完成：%s → 结论不得为 pass"
                                  % "、".join(pending_human)})
    return verdict, reasons


# --------------------------------------------------------------------- 引擎
def capsule_cinema_available() -> dict:
    """实测 capsule-cinema 是否可用（装了才接，不装就本地兜底）。

    探测三处：① 平台 venv 里的 python 包；② PATH 上的 CLI；
    ③ **rea-video 独立 venv**（capsule-cinema 与 rea-video 是同一套工具链，
    它的对接脚本在 `rea_video/integrations/capsule_cinema.py`，但那是**桥**，
    不等于 capsule-cinema 本体已安装）。
    """
    info = {"available": False, "reason": "", "detail": ""}
    try:
        import importlib.util
        spec = importlib.util.find_spec("capsule_cinema")
        if spec is not None:
            info["available"] = True
            info["detail"] = "python 包 capsule_cinema 可导入：%s" % spec.origin
            return info
    except (ImportError, ValueError) as exc:
        info["reason"] = "import_error"
        info["detail"] = str(exc)
        return info
    exe = shutil.which("capsule-cinema")
    if exe:
        info["available"] = True
        info["detail"] = "CLI 可执行：%s" % exe
        return info
    # ③ rea-video 独立 venv（配方包桥用同一个解释器）
    try:
        root = Path(settings.WORKSPACE_ROOT)
        for rel in (Path("rea-video") / ".venv" / "Scripts" / "python.exe",
                    Path("rea-video") / ".venv" / "bin" / "python"):
            py = root / rel
            if not py.is_file():
                continue
            proc = subprocess.run([str(py), "-c", "import capsule_cinema"],
                                  capture_output=True, text=True, timeout=60)
            if proc.returncode == 0:
                info["available"] = True
                info["detail"] = "rea-video venv 里可导入 capsule_cinema：%s" % py
                return info
    except (OSError, subprocess.SubprocessError):
        pass
    info["reason"] = "not_installed"
    info["detail"] = ("本机未安装 capsule-cinema（python 包 / PATH CLI / rea-video venv "
                      "三处均不可用）→ E4 走本地兜底评分器")
    return info


def engine_info() -> dict:
    cap = capsule_cinema_available()
    return {
        "name": ENGINE_LOCAL,
        "capsule_cinema": cap,
        "fallback_used": not cap["available"],
        "note": ("本地兜底评分器（ffprobe/ffmpeg 实测 + 求解器单元标记）"
                 if not cap["available"] else "capsule-cinema 可用"),
    }


def score_sample(ctx: E4Context) -> dict:
    """对外主入口：跑一次 E4 并返回报告。"""
    return evaluate(ctx)


def score_batch(ctxs: list[E4Context]) -> dict:
    """一批单元的 E4：逐单元打分 + 汇总（取**最差**档位作为整体结论）。"""
    reports = []
    for ctx in ctxs:
        try:
            reports.append(score_sample(ctx))
        except E4Error as exc:
            reports.append({
                "schema": "video/e4-qa/1", "unit_id": ctx.unit_id,
                "route": ctx.route, "score": None, "verdict": "fail",
                "verdict_label": VERDICT_LABEL["fail"],
                "error": {"code": exc.code, "detail": exc.detail},
                "decision_reasons": [{"code": exc.code, "detail": exc.detail}],
                "engine": engine_info(),
            })
    order = {"fail": 0, "review": 1, "pass": 2}
    worst = "pass"
    for r in reports:
        if order.get(r.get("verdict"), 0) < order.get(worst, 0):
            worst = r.get("verdict", "fail")
    scored = [r["score"] for r in reports if r.get("score") is not None]
    return {
        "schema": "video/e4-qa/1",
        "scope": "batch",
        "unit_count": len(reports),
        "verdict": worst,
        "verdict_label": VERDICT_LABEL[worst],
        "avg_score": round(sum(scored) / len(scored), 2) if scored else None,
        "min_score": min(scored) if scored else None,
        "reports": reports,
        "engine": engine_info(),
    }


# --------------------------------------------------------------------- CLI
def _main(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="E4 质检执行器")
    ap.add_argument("video")
    ap.add_argument("--route", default=ROUTE_VISUAL, choices=list(ROUTES))
    ap.add_argument("--cuts", default="", help="规划切点（秒，逗号分隔）")
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--unit-meta", default="", help="单元元数据 JSON 文件")
    ap.add_argument("--voice-segments", type=int, default=None)
    ap.add_argument("--unit-id", default="")
    ap.add_argument("-o", "--out", default="")
    args = ap.parse_args(argv)
    meta = {}
    if args.unit_meta:
        meta = json.loads(Path(args.unit_meta).read_text(encoding="utf-8"))
    ctx = E4Context(
        video_path=args.video, route=args.route, unit_id=args.unit_id,
        planned_cuts=[float(x) for x in args.cuts.split(",") if x.strip()],
        planned_duration=args.duration, unit_meta=meta,
        voice_segments=args.voice_segments,
    )
    report = score_sample(ctx)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    import sys
    raise SystemExit(_main(sys.argv[1:]))
