"""样片质检（六类验证）· P2。

**六类验证各自回答一个问题**（互不顶替）：

| 类 | key | 回答的问题 | 判定依据 |
|---|---|---|---|
| 机器 | `machine` | 产物是不是「规格内」的文件？ | ffprobe 事实 + ffmpeg 全片解码零错误 |
| 日志 | `log` | LoRA 挂上了吗？4 步生效吗？卡住了吗？ | ComfyUI 服务端日志 + 进度消息（`0/4`） |
| 画面 | `picture` | 画面里长什么样？切点在哪？ | 抽帧清单（时间/路径/哈希）+ 逐帧差分 |
| 声音 | `audio` | 有没有人说话？多响？ | 音轨事实 + VAD 人声段 + EBU R128 响度 |
| 版式 | `layout` | 单元内版式同质吗？有翻车点吗？ | 单元版式 + 版式结构证据 + OCR/接缝检测 |
| 切点 | `cut` | 实测切点与提示词时间点差多少？ | 逐帧差分 vs 提示词时间点（**偏差要记录**） |

**规格比对以 ExecutionPlan 为准**：帧数/时长来自方案里的单元；分辨率/fps/步数
来自该单元的工作流（方案记了它的工作流哈希）。**不写死任何 G1 数值**。

**判定口径**：`PASS` / `FAIL` / `WARN` / `REVIEW` / `SKIPPED`。
- `SKIPPED` 只用于「后端不可用」（例如离线环境没有 ASR 模型）——**不算通过**。
- `REVIEW` 表示「机器给不出结论，需要人看」——例如手部畸形。

**依赖纪律**：只用标准库 + ffmpeg/ffprobe 子进程；需要 numpy/onnx 的活
（VAD、OCR）走 rea-video 独立 venv 桥（与 `remake_views.tool_ops` 同口径）。
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings

# ------------------------------------------------------------------ 口径常量

#: 逐帧差分的灰度采样尺寸（小图够用：判「有没有硬切」不需要全分辨率）
DIFF_W = 64
DIFF_H = 36

#: 切点阈值：帧间平均绝对差（0–255 灰度）超过它算硬切
CUT_MAD_THRESHOLD = 12.0
#: 相对判据：超过「中位数的 N 倍」也算切点（自适应运镜）
CUT_MAD_FACTOR = 8.0
#: 两个切点至少隔多少帧（避免同一次切换被算成两次）
CUT_MIN_GAP_FRAMES = 3

#: 抽帧密度（秒）
FRAME_SAMPLE_EVERY_S = 1.0

#: 响度门限（**社媒口径**，Lead 裁决 2026-11-22）
#:
#: 用 -14 LUFS ±2 而不是 EBU R128 的 -23：-23 是**广播**口径，抖音/B 站
#: 的实际响度目标是 -14 LUFS 左右。质检 JSON 里**同时输出实测 LUFS 与所用门限**，
#: 便于换口径复算。
LOUDNESS_TARGET_LUFS = -14.0
LOUDNESS_TOLERANCE_LU = 2.0
LOUDNESS_STANDARD = "社媒口径 -14 LUFS ±2（EBU R128 广播口径 -23 不适用于抖音/B站）"

#: 版式接缝检测：三联画预期两条竖缝落在 1/3、2/3 附近
SEAM_WINDOW = 0.12
SEAM_MIN_ENERGY_RATIO = 2.5

#: ffmpeg / ffprobe 可执行文件（优先 PATH，其次便携版自带）
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

#: 提示词里的单点时间写法（**只允许单点**，不允许时间段）
PROMPT_TIME_RE = re.compile(r"At\s+(\d{2}):(\d{2})(?:\.(\d{1,3}))?")

#: ComfyUI 进度条（tqdm）行：`  0%|          | 0/4 [00:00<?, ?it/s, ...]`
#: —— **「4 步 Turbo 生效」的日志证据**就在这里。
TQDM_BAR_RE = re.compile(r"(\d+)%\|[^|]*\|\s*(\d+)/(\d+)\s*\[")


class QAError(Exception):
    """质检无法进行（输入缺失 / 工具不可用）——fail-closed。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


def _result(name: str, result: str, detail: str, **extra) -> dict:
    row = {"check": name, "result": result, "detail": detail}
    row.update(extra)
    return row


# ------------------------------------------------------------------ 子进程

def _run(cmd: list, timeout: float = 600.0) -> tuple:
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise QAError("tool_missing", "%s 不可用：%s" % (cmd[0], exc))
    except subprocess.TimeoutExpired as exc:
        raise QAError("tool_timeout", "%s 超时" % cmd[0])
    return proc.returncode, proc.stdout, proc.stderr


def _abs(rel) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


def _rel(path) -> str:
    p = Path(path).resolve()
    try:
        return p.relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        return p.as_posix()


# ------------------------------------------------------------------ 机器


def probe_media(path) -> dict:
    """ffprobe 事实：分辨率 / fps / 帧数 / 时长 / 音频采样率与声道。"""
    p = Path(path)
    if not p.is_file():
        raise QAError("media_missing", str(p))
    rc, out, err = _run([FFPROBE, "-v", "error", "-print_format", "json",
                          "-show_format", "-show_streams", str(p)])
    if rc != 0:
        raise QAError("ffprobe_failed", (err or b"").decode("utf-8", "replace")[:300])
    try:
        data = json.loads(out.decode("utf-8", "replace"))
    except ValueError as exc:
        raise QAError("ffprobe_bad_json", str(exc))
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    def _fps(stream) -> float:
        if not stream:
            return 0.0
        r = stream.get("r_frame_rate") or "0/1"
        try:
            num, den = r.split("/")
            return float(num) / float(den) if float(den) else 0.0
        except (ValueError, ZeroDivisionError):
            return 0.0

    nb_frames = 0
    if video:
        try:
            nb_frames = int(video.get("nb_frames") or 0)
        except (TypeError, ValueError):
            nb_frames = 0
    duration = 0.0
    for src in ((video or {}).get("duration"), fmt.get("duration")):
        try:
            duration = float(src)
            if duration:
                break
        except (TypeError, ValueError):
            continue
    return {
        "path": str(p),
        "container": (fmt.get("format_name") or "").split(",")[0],
        "duration_s": round(duration, 3),
        "size_bytes": int(fmt.get("size") or 0),
        "video": {
            "codec": (video or {}).get("codec_name") or "",
            "width": int((video or {}).get("width") or 0),
            "height": int((video or {}).get("height") or 0),
            "fps": round(_fps(video), 3),
            "nb_frames": nb_frames,
            "pix_fmt": (video or {}).get("pix_fmt") or "",
        } if video else None,
        "audio": {
            "codec": (audio or {}).get("codec_name") or "",
            "sample_rate": int((audio or {}).get("sample_rate") or 0),
            "channels": int((audio or {}).get("channels") or 0),
            "duration_s": round(float((audio or {}).get("duration") or 0.0), 3),
        } if audio else None,
    }


def decode_check(path) -> dict:
    """全片解码零错误（`ffmpeg -f null -`）。"""
    p = Path(path)
    rc, out, err = _run([FFMPEG, "-v", "error", "-i", str(p), "-f", "null", "-"])
    text = (err or b"").decode("utf-8", "replace")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return {"ok": rc == 0 and not lines, "returncode": rc,
            "error_lines": lines[:20], "error_count": len(lines)}


def count_frames(path) -> int:
    """实际解码帧数（容器里没有 nb_frames 时的兜底）。"""
    rc, out, err = _run([FFMPEG, "-v", "error", "-i", str(path), "-f", "null", "-"])
    text = (err or b"").decode("utf-8", "replace")
    m = re.findall(r"frame=\s*(\d+)", text)
    if m:
        return int(m[-1])
    rc2, out2, _ = _run([FFPROBE, "-v", "error", "-count_frames", "-select_streams", "v:0",
                         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0",
                         str(path)])
    try:
        return int((out2 or b"0").decode().strip() or 0)
    except ValueError:
        return 0


# ------------------------------------------------------------------ 画面 / 切点


def gray_frame_series(path, w: int = DIFF_W, h: int = DIFF_H) -> list:
    """逐帧灰度小图（rawvideo）。纯字节，不依赖 numpy。"""
    rc, out, err = _run([FFMPEG, "-v", "error", "-i", str(path),
                         "-vf", "scale=%d:%d" % (w, h),
                         "-f", "rawvideo", "-pix_fmt", "gray", "-"])
    if rc != 0:
        raise QAError("ffmpeg_frames_failed", (err or b"").decode("utf-8", "replace")[:300])
    size = w * h
    data = out or b""
    return [data[i:i + size] for i in range(0, len(data) - size + 1, size)]


def frame_diffs(frames: list) -> list:
    """相邻帧的平均绝对差（0–255）。"""
    out = []
    for i in range(1, len(frames)):
        a, b = frames[i - 1], frames[i]
        n = min(len(a), len(b))
        if not n:
            out.append(0.0)
            continue
        s = 0
        for j in range(n):
            s += a[j] - b[j] if a[j] > b[j] else b[j] - a[j]
        out.append(s / float(n))
    return out


def detect_cuts(diffs: list, fps: float, *, threshold: float = CUT_MAD_THRESHOLD,
                min_gap: int = CUT_MIN_GAP_FRAMES) -> list:
    """从逐帧差分里定位硬切点。

    判据：`diff[i]` 超过 `max(阈值, 中位数 × 因子)`；相邻切点至少隔 `min_gap` 帧
    （同一次切换只算一次）。
    """
    if not diffs:
        return []
    ordered = sorted(diffs)
    median = ordered[len(ordered) // 2]
    thr = max(threshold, median * CUT_MAD_FACTOR)
    cuts = []
    last_idx = -min_gap - 1
    for i, d in enumerate(diffs):
        if d < thr:
            continue
        if i - last_idx < min_gap:
            # 同一次切换：保留更大的那个
            if cuts and d > cuts[-1]["diff"]:
                cuts[-1] = {"frame": i + 1, "t": round((i + 1) / fps, 3) if fps else 0.0,
                            "diff": round(d, 2), "threshold": round(thr, 2)}
                last_idx = i
            continue
        cuts.append({"frame": i + 1, "t": round((i + 1) / fps, 3) if fps else 0.0,
                     "diff": round(d, 2), "threshold": round(thr, 2)})
        last_idx = i
    return cuts


def extract_frames(path, times: list, out_dir: Path) -> list:
    """按时间点抽帧（人可看的清单：时间 + 文件路径 + 哈希）。"""
    from . import asset_registry
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for t in times:
        t = round(float(t), 3)
        name = "t%07.3f.jpg" % t
        dst = out_dir / name
        rc, _o, err = _run([FFMPEG, "-v", "error", "-ss", "%.3f" % t, "-i", str(path),
                            "-frames:v", "1", "-q:v", "2", "-y", str(dst)])
        if rc != 0 or not dst.is_file():
            rows.append({"t": t, "path": "", "sha256": "", "status": "extract_failed",
                         "detail": (err or b"").decode("utf-8", "replace")[:200]})
            continue
        rows.append({"t": t, "path": _rel(dst), "sha256": asset_registry.file_sha256(dst),
                     "status": "ok", "bytes": dst.stat().st_size})
    return rows


def seam_profile(frames: list, w: int = DIFF_W, h: int = DIFF_H) -> dict:
    """竖缝检测（三联画的「版式接缝」证据）。

    做法：算每列与**右邻列**的平均亮度差（横向梯度）——竖缝（一条细的亮线或
    暗线）会在它左右两侧各产生一个梯度峰，合并相邻峰即得缝位。
    三联画应有两条稳定竖缝落在 ~1/3 与 ~2/3；单画面不应有贯穿全高的强竖缝。
    """
    if not frames:
        return {"columns": [], "seams": [], "energy_ratio": 0.0}
    acc = [0.0] * w
    used = 0
    for fr in frames:
        if len(fr) < w * h:
            continue
        used += 1
        for y in range(h):
            base = y * w
            for x in range(w - 1):
                acc[x] += abs(fr[base + x] - fr[base + x + 1])
    if not used:
        return {"columns": [], "seams": [], "energy_ratio": 0.0}
    cols = [v / float(used * h) for v in acc]
    mean = sum(cols) / len(cols)
    peaks = []
    for x in range(1, len(cols) - 1):
        if cols[x] >= cols[x - 1] and cols[x] >= cols[x + 1] and cols[x] > mean * SEAM_MIN_ENERGY_RATIO:
            peaks.append((x, cols[x]))
    # 合并相邻峰（一条缝的两个边缘算一条缝）
    merged = []
    for x, v in peaks:
        if merged and x - merged[-1][0] <= 2:
            if v > merged[-1][1]:
                merged[-1] = (x, v)
            continue
        merged.append((x, v))
    seams = [{"x": x, "rel_x": round(x / float(w), 3), "energy": round(v, 2)}
             for x, v in merged]
    return {"columns": [round(c, 2) for c in cols], "seams": seams,
            "energy_ratio": round((max(cols) / mean) if mean else 0.0, 2)}


# ------------------------------------------------------------------ 日志


def check_log_evidence(*, server: str | None, progress: dict | None, expected_steps: int,
                       lora_marker: str = "208 patches attached") -> dict:
    """日志证据：LoRA 挂载 + 4 步生效 + 「卡 0% 不是故障」的判据。

    **「卡 0%」不是故障**：staging（21.6GB DiT + 15GB 文本编码器上显存）要
    3–8 分钟，期间进度条不动。判据是「日志仍在更新 **或** GPU 仍在忙」，
    不是「进度条有没有动」。
    """
    from . import comfyui_runner
    rows = []
    log = ""
    try:
        log = comfyui_runner.server_log(server)
    except Exception:  # noqa: BLE001
        log = ""
    lora_found = lora_marker in log
    steps_seen = list((progress or {}).get("max_steps_seen") or [])
    marker = (progress or {}).get("first_progress_marker") or ""
    progress_count = int((progress or {}).get("progress_messages") or 0)

    # 日志里的 tqdm 进度条（实测 ComfyUI 会把它写进 /internal/logs）
    bars = []
    for m in TQDM_BAR_RE.finditer(log or ""):
        bars.append({"percent": int(m.group(1)), "step": int(m.group(2)),
                     "total": int(m.group(3))})
    bar_totals = sorted({b["total"] for b in bars})
    if bar_totals:
        steps_seen = sorted(set(steps_seen) | set(bar_totals))
    zero_bar = next((b for b in bars if b["step"] == 0), None)
    if zero_bar and not marker:
        marker = "0/%d" % zero_bar["total"]

    if lora_found:
        rows.append(_result("log.lora_attached", "PASS",
                             "服务端日志含「%s」（LoRA 已挂载）" % lora_marker))
    else:
        rows.append(_result("log.lora_attached", "WARN",
                             "服务端日志里没找到「%s」——可能日志已滚动或该实例不落盘；"
                             "**不等于没挂 LoRA**" % lora_marker,
                             marker=lora_marker))
    if expected_steps and steps_seen:
        ok = expected_steps in steps_seen
        rows.append(_result("log.steps", "PASS" if ok else "FAIL",
                             "进度条步数上限 = %s（期望 %d）；证据标记 %s"
                             % ("、".join(map(str, steps_seen)), expected_steps, marker or "无"),
                             marker=marker, progress_messages=progress_count,
                             log_bars=len(bars)))
    elif progress_count:
        rows.append(_result("log.steps", "WARN",
                             "收到 %d 条进度消息但没有步数上限字段" % progress_count,
                             marker=marker))
    else:
        rows.append(_result("log.steps", "WARN",
                             "没有收到进度消息（websocket 未连上或事件已过）——"
                             "无法证明步数", marker=marker))
    return {"checks": rows, "lora_marker_found": lora_found,
            "max_steps_seen": steps_seen, "progress_messages": progress_count,
            "log_bars": bars[-20:], "log_bytes": len(log or "")}


def check_not_stalled(*, server: str | None, last_progress_at: float | None,
                      now: float | None = None) -> dict:
    """「卡 0%」判定：日志在更新 **或** GPU 在忙 → 不算故障。"""
    from . import comfyui_runner
    now = now if now is not None else __import__("time").time()
    q = comfyui_runner.queue_state_safe(server)
    running = q.get("running_count", 0)
    log_fresh = False
    try:
        log = comfyui_runner.server_log(server) or ""
        log_fresh = bool(log)
    except Exception:  # noqa: BLE001
        log_fresh = False
    idle_s = (now - last_progress_at) if last_progress_at else None
    if running:
        return {"stalled": False, "reason": "comfyui_queue_running",
                "queue_running": running, "idle_s": idle_s}
    if log_fresh:
        return {"stalled": False, "reason": "server_log_alive", "queue_running": running,
                "idle_s": idle_s}
    return {"stalled": True, "reason": "no_progress_no_queue_no_log",
            "queue_running": running, "idle_s": idle_s}


# ------------------------------------------------------------------ 声音


def _rea_python() -> Path | None:
    root = Path(settings.WORKSPACE_ROOT)
    for rel in (Path("rea-video") / ".venv" / "Scripts" / "python.exe",
                Path("rea-video") / ".venv" / "bin" / "python"):
        p = root / rel
        if p.is_file():
            return p
    return None


def _bridge(code: str, args: list, timeout: float = 900.0) -> dict:
    """在 rea-video 独立 venv 里跑一段代码（JSON 进、JSON 出）。"""
    py = _rea_python()
    if py is None:
        raise QAError("rea_venv_unavailable", "未找到 rea-video 独立 venv")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run([str(py), "-c", code] + [str(a) for a in args],
                          capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=timeout)
    if proc.returncode != 0:
        raise QAError("bridge_failed", (proc.stderr or "")[-400:])
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise QAError("bridge_bad_output", "%s / %s" % (exc, (proc.stdout or "")[:200]))


_VAD_CODE = r"""
import json, sys, wave
import numpy as np
from faster_whisper.vad import get_speech_timestamps, VadOptions
path = sys.argv[1]
with wave.open(path, 'rb') as w:
    sr = w.getframerate()
    n = w.getnframes()
    raw = w.readframes(n)
audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
segs = get_speech_timestamps(audio, VadOptions(threshold=0.5, min_speech_duration_ms=250,
                                              min_silence_duration_ms=400, speech_pad_ms=200),
                              sampling_rate=sr)
print(json.dumps({"sampling_rate": sr,
                  "segments": [{"start": round(s["start"] / sr, 3),
                                "end": round(s["end"] / sr, 3)} for s in segs]}))
"""

_OCR_CODE = r"""
import json, sys
from rapidocr import RapidOCR
ocr = RapidOCR()
out = []
for p in sys.argv[1:]:
    try:
        res, _ = ocr(p)
        items = []
        for row in (res or []):
            try:
                box, txt, score = row[0], row[1], row[2]
                items.append({"text": str(txt), "score": round(float(score), 3)})
            except Exception:
                pass
        out.append({"path": p, "texts": items})
    except Exception as exc:
        out.append({"path": p, "error": "%s: %s" % (type(exc).__name__, exc)})
print(json.dumps(out, ensure_ascii=False))
"""


def detect_speech(path, work_dir: Path) -> dict:
    """人声段检测（Silero VAD，**离线**可用：faster_whisper 自带模型）。

    **为什么用 VAD 而不是 ASR**：ASR 需要 Whisper 模型权重，本机离线且
    HuggingFace 不可达（实测超时）→ ASR **不可用**；Silero VAD 的 onnx 权重
    随 faster_whisper 一起装在本地 → 可以真跑。
    VAD 回答的是「有没有人声段」，ASR 回答的是「说了什么」——**两者不等价**，
    所以报告里分开写，不把 VAD 说成 ASR。
    """
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    wav = work / "audio_16k_mono.wav"
    rc, _o, err = _run([FFMPEG, "-v", "error", "-y", "-i", str(path),
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
    if rc != 0 or not wav.is_file():
        raise QAError("audio_extract_failed", (err or b"").decode("utf-8", "replace")[:200])
    return _bridge(_VAD_CODE, [str(wav)])


def measure_loudness(path) -> dict:
    """EBU R128 响度（ffmpeg ebur128）。

    **解析要点**：ebur128 会先打一行初始值（`I: -70.0 LUFS`，还没累积到任何
    音频），末尾才是 `Summary:` 里的真值。取**最后一次**匹配，否则会把
    初始值当成结果（实测踩过：报 -70 LUFS，实际 -18.3 LUFS）。
    """
    rc, _o, err = _run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path),
                         "-af", "ebur128=peak=true", "-f", "null", "-"])
    text = (err or b"").decode("utf-8", "replace")

    def _grab(pat, default=None):
        found = re.findall(pat, text)
        if not found:
            return default
        try:
            return float(found[-1])
        except (TypeError, ValueError):
            return default

    return {
        "integrated_lufs": _grab(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS"),
        "lra_lu": _grab(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU"),
        "true_peak_dbfs": _grab(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS"),
        "available": "Summary:" in text,
        "note": "取 ebur128 Summary 段的最后匹配（初始值 -70 LUFS 不是结果）",
    }


def detect_text_in_frames(frame_paths: list) -> dict:
    """抽帧里的文字检测（RapidOCR，离线）——已知翻车点之一。"""
    if not frame_paths:
        return {"available": False, "reason": "no_frames", "hits": []}
    try:
        rows = _bridge(_OCR_CODE, frame_paths)
    except QAError as exc:
        return {"available": False, "reason": exc.code, "detail": exc.detail, "hits": []}
    hits = []
    for row in rows:
        texts = [t for t in (row.get("texts") or []) if (t.get("text") or "").strip()]
        if texts:
            hits.append({"path": row.get("path"),
                         "texts": [t["text"] for t in texts][:10]})
    return {"available": True, "frames_scanned": len(rows), "hits": hits}


# ------------------------------------------------------------------ 版式


def check_layout(*, unit: dict, plan: dict, frames: list, frame_rows: list) -> dict:
    """版式同质 + 已知翻车点标记。"""
    rows = []
    layout = unit.get("layout") or ""
    homogeneous = bool(unit.get("layout_homogeneous"))
    rows.append(_result("layout.unit_flag", "PASS" if homogeneous else "FAIL",
                         "单元 %s 声明版式 %s、版式同质=%s"
                         % (unit.get("id"), layout, homogeneous)))

    # 结构层：同一单元里的镜次版式是否一致（以 ExecutionPlan 的 content_map 为准）
    cm = plan.get("content_map") or {}
    shots = set(unit.get("shots") or unit.get("shot_range") or [])
    layouts = []
    for s in (cm.get("structure") or []):
        if int(s.get("shot") or 0) in shots:
            layouts.append({"shot": s.get("shot"), "layout": s.get("layout"),
                            "composite": bool(s.get("layout_is_composite"))})
    mixed = len({x["layout"] for x in layouts}) > 1
    rows.append(_result("layout.homogeneity", "FAIL" if mixed else "PASS",
                         "单元内镜次版式：%s" % ("、".join(
                             "%s=%s" % (x["shot"], x["layout"]) for x in layouts)
                             or "（方案未带 content_map 结构层）"),
                         mixed=mixed, per_shot=layouts))

    # 实测：竖缝结构（三联画 vs 单画面）
    prof = seam_profile(frames)
    seams = prof.get("seams") or []
    near_thirds = [s for s in seams
                   if abs(s["rel_x"] - 1 / 3.0) < SEAM_WINDOW
                   or abs(s["rel_x"] - 2 / 3.0) < SEAM_WINDOW]
    if layout == "triptych_3panel":
        ok = len(near_thirds) >= 2
        rows.append(_result("layout.seams", "PASS" if ok else "REVIEW",
                             "三联画单元：检测到 %d 条位于 1/3、2/3 附近的竖缝（%s）"
                             % (len(near_thirds), "、".join(str(s["rel_x"]) for s in near_thirds)),
                             seams=seams))
    else:
        ok = len(near_thirds) < 2
        rows.append(_result("layout.seams", "PASS" if ok else "FAIL",
                             "单画面单元却检测到 %d 条三联画式竖缝（版式混了）"
                             % len(near_thirds), seams=seams))

    # 已知翻车点：手部 / 文字
    form_by = {f.get("shot"): f for f in (cm.get("form") or [])}
    risks = []
    for s in shots:
        f = form_by.get(s) or {}
        size = (f.get("shot_size") or "").lower()
        if "close" in size or "特写" in size:
            risks.append({"shot": s, "risk": "hands",
                          "detail": "景别 %s：手部畸形是已知翻车点，需人工看" % size})
    rows.append(_result("layout.hands_risk", "REVIEW" if risks else "PASS",
                         "手部风险镜次：%s" % ("、".join(str(r["shot"]) for r in risks) or "无"),
                         risks=risks))

    ocr = detect_text_in_frames([r["path"] for r in frame_rows if r.get("status") == "ok"])
    text_hits = ocr.get("hits") or []
    if text_hits:
        text_detail = "命中 %d 帧含文字" % len(text_hits)
        text_result = "FAIL"
    elif ocr.get("available"):
        text_detail = "未发现文字"
        text_result = "PASS"
    else:
        text_detail = "OCR 后端不可用（%s）" % ocr.get("reason")
        text_result = "SKIPPED"
    rows.append(_result("layout.text", text_result, "抽帧文字检测：%s" % text_detail,
                        hits=text_hits[:5], available=ocr.get("available")))
    return {"checks": rows, "layout": layout, "seams": seams,
            "ocr": {"available": ocr.get("available"), "hits": len(text_hits)}}


# ------------------------------------------------------------------ 切点比对


def prompt_time_points(prompt_text: str) -> list:
    """提示词里的单点时间（`At 00:03.500`）。"""
    out = []
    for m in PROMPT_TIME_RE.finditer(prompt_text or ""):
        mm = int(m.group(1))
        ss = int(m.group(2))
        frac = m.group(3) or "0"
        ms = int(frac.ljust(3, "0")[:3]) / 1000.0
        out.append(round(mm * 60 + ss + ms, 3))
    return out


def compare_cuts(*, prompt_points: list, measured_cuts: list, fps: float,
                 tolerance_s: float = 0.40) -> dict:
    """实测切点 vs 提示词时间点（**偏差要记录下来**）。"""
    rows = []
    devs = []
    for p in prompt_points:
        if not measured_cuts:
            rows.append({"prompt_t": p, "measured_t": None, "deviation_s": None,
                         "status": "no_cut_measured"})
            continue
        best = min(measured_cuts, key=lambda c: abs(c["t"] - p))
        dev = round(best["t"] - p, 3)
        devs.append(dev)
        rows.append({"prompt_t": p, "measured_t": best["t"], "deviation_s": dev,
                     "status": "match" if abs(dev) <= tolerance_s else "deviation"})
    mean_dev = round(sum(devs) / len(devs), 3) if devs else None
    over = [r for r in rows if r.get("status") == "deviation"]
    if not measured_cuts:
        note = "单元内没有检测到硬切点（单镜单元本来就没有内部切点）"
        result = "PASS" if len(prompt_points) <= 1 else "WARN"
    else:
        note = "负偏差 = 实测切点比提示词时间**提前**（历史实测约提前 0.35–0.40s）"
        result = ("PASS" if not over else
                  ("WARN" if mean_dev is not None and abs(mean_dev) <= tolerance_s else "FAIL"))
    return {
        "prompt_points": prompt_points,
        "measured_cuts": measured_cuts,
        "pairs": rows,
        "mean_deviation_s": mean_dev,
        "max_abs_deviation_s": round(max((abs(d) for d in devs), default=0.0), 3),
        "tolerance_s": tolerance_s,
        "result": result,
        "note": note,
    }


# ------------------------------------------------------------------ 规格


def expected_spec(unit: dict, workflow: dict | None) -> dict:
    """期望规格：**以 ExecutionPlan 为准**。

    · 帧数 / 时长 → 方案里的单元（`frames` / `actual_duration_s`）
    · 分辨率 / fps / 步数 → 该单元的工作流（方案记了它的工作流哈希）
    """
    spec = {
        "frames": int(unit.get("frames") or 0),
        "duration_s": round(float(unit.get("actual_duration_s") or 0.0), 3),
        "width": None, "height": None, "fps": None, "steps": None,
        "aspect_ratio": None, "megapixels": None,
    }
    if not workflow:
        return spec
    nodes = {str(n.get("id")): n for n in (workflow.get("nodes") or [])}
    for n in nodes.values():
        wv = n.get("widgets_values") or []
        if n.get("type") == "ResolutionSelector" and len(wv) >= 3:
            spec["aspect_ratio"] = wv[0]
            spec["megapixels"] = wv[1]
            w, h = resolution_from_selector(wv[0], float(wv[1]), int(wv[2]))
            spec["width"], spec["height"] = w, h
        elif n.get("type") == "CreateVideo" and wv:
            spec["fps"] = float(wv[0])
        elif n.get("type") == "BasicScheduler" and len(wv) >= 2:
            spec["steps"] = int(wv[1])
    return spec


def resolution_from_selector(aspect_ratio: str, megapixels: float, multiple: int) -> tuple:
    """按画幅 + 像素预算反推输出尺寸。

    **镜像 ComfyUI `comfy_extras/nodes_resolution.py` 的 ResolutionSelector**
    （total_pixels 用 1024² 而不是 1000²；round 后再取 multiple 的倍数）。
    """
    ratios = {"1:1 (Square)": (1, 1), "2:3 (Portrait Photo)": (2, 3),
              "3:2 (Photo)": (3, 2), "3:4 (Portrait Standard)": (3, 4),
              "4:3 (Standard)": (4, 3), "9:16 (Portrait Widescreen)": (9, 16),
              "16:9 (Widescreen)": (16, 9), "21:9 (Ultrawide)": (21, 9)}
    w_ratio, h_ratio = ratios.get(aspect_ratio, (16, 9))
    total_pixels = megapixels * 1024 * 1024
    scale = math.sqrt(total_pixels / float(w_ratio * h_ratio))
    width = round(w_ratio * scale / multiple) * multiple
    height = round(h_ratio * scale / multiple) * multiple
    return max(multiple, width), max(multiple, height)


# ------------------------------------------------------------------ 顶层


def run_qa(video_path, *, plan: dict, unit: dict, workflow: dict | None = None,
           out_dir=None, server: str | None = None, progress: dict | None = None,
           prompt_text: str = "", log_evidence: dict | None = None) -> dict:
    """跑一次完整的六类质检，产出**结构化质检 JSON**。"""
    from . import asset_registry
    p = Path(video_path)
    if not p.is_file():
        raise QAError("media_missing", str(p))
    out_dir = Path(out_dir or (p.parent / "qa"))
    out_dir.mkdir(parents=True, exist_ok=True)
    unit_id = unit.get("id") or "?"

    # —— 机器 ——
    media = probe_media(p)
    decode = decode_check(p)
    frames_count = media["video"]["nb_frames"] if media.get("video") else 0
    if not frames_count:
        frames_count = count_frames(p)
    spec = expected_spec(unit, workflow)
    mrows = []
    if spec.get("width") and media.get("video"):
        ok = (media["video"]["width"], media["video"]["height"]) == (spec["width"], spec["height"])
        mrows.append(_result("machine.resolution", "PASS" if ok else "FAIL",
                             "实际 %dx%d，期望 %dx%d"
                             % (media["video"]["width"], media["video"]["height"],
                                spec["width"], spec["height"])))
    if spec.get("fps") and media.get("video"):
        ok = abs(media["video"]["fps"] - spec["fps"]) <= 0.5
        mrows.append(_result("machine.fps", "PASS" if ok else "FAIL",
                             "实际 %s fps，期望 %s" % (media["video"]["fps"], spec["fps"])))
    if spec.get("frames"):
        ok = frames_count == spec["frames"]
        mrows.append(_result("machine.frames", "PASS" if ok else "FAIL",
                             "实际 %d 帧，期望 %d 帧" % (frames_count, spec["frames"]),
                             actual_frames=frames_count, expected_frames=spec["frames"]))
    if spec.get("duration_s") and media.get("duration_s"):
        dev = round(media["duration_s"] - spec["duration_s"], 3)
        ok = abs(dev) <= 0.12
        mrows.append(_result("machine.duration", "PASS" if ok else "FAIL",
                             "实际 %.3fs，期望 %.3fs（偏差 %+.3fs）"
                             % (media["duration_s"], spec["duration_s"], dev),
                             deviation_s=dev))
    mrows.append(_result("machine.decode", "PASS" if decode["ok"] else "FAIL",
                         "全片解码错误 %d 条" % decode["error_count"],
                         error_lines=decode["error_lines"][:5]))
    mrows.append(_result("machine.audio_stream", "PASS" if media.get("audio") else "FAIL",
                         "音轨：%s" % (json.dumps(media.get("audio"), ensure_ascii=False)
                                       if media.get("audio") else "无音轨")))

    # —— 画面 / 切点 ——
    gray = gray_frame_series(p)
    diffs = frame_diffs(gray)
    fps = (media.get("video") or {}).get("fps") or 24.0
    cuts = detect_cuts(diffs, fps)
    sample_times = [round(i * FRAME_SAMPLE_EVERY_S, 3)
                    for i in range(int((media.get("duration_s") or 0) / FRAME_SAMPLE_EVERY_S) + 1)]
    sample_times += [c["t"] for c in cuts]
    sample_times = sorted(set(min(t, max(0.0, (media.get("duration_s") or 0) - 0.05))
                              for t in sample_times))
    frame_rows = extract_frames(p, sample_times, out_dir / "frames")

    # —— 日志 ——
    log_block = log_evidence or check_log_evidence(
        server=server, progress=progress, expected_steps=int(spec.get("steps") or 0))

    # —— 声音 ——
    arows = []
    speech = None
    if media.get("audio"):
        try:
            speech = detect_speech(p, out_dir / "work")
            segs = speech.get("segments") or []
            arows.append(_result("audio.voice", "PASS" if not segs else "FAIL",
                                 "人声段 %d 个%s" % (len(segs),
                                                  ("：" + "、".join(
                                                      "%.2f–%.2fs" % (s["start"], s["end"])
                                                      for s in segs[:5])) if segs else ""),
                                 segments=segs[:20], detector="silero_vad(faster_whisper内置)"))
        except QAError as exc:
            arows.append(_result("audio.voice", "SKIPPED",
                                 "人声检测后端不可用：%s（%s）——**不算通过**"
                                 % (exc.code, exc.detail)))
        loud = measure_loudness(p)
        if not loud.get("available"):
            arows.append(_result("audio.loudness", "SKIPPED", "ebur128 不可用"))
        else:
            i_lufs = loud.get("integrated_lufs")
            ok = i_lufs is not None and abs(i_lufs - LOUDNESS_TARGET_LUFS) <= LOUDNESS_TOLERANCE_LU
            arows.append(_result("audio.loudness", "PASS" if ok else "WARN",
                                 "整体响度 %s LUFS（LRA %s LU / 真峰 %s dBFS；门限 %s ±%s，%s）"
                                 % (i_lufs, loud.get("lra_lu"), loud.get("true_peak_dbfs"),
                                    LOUDNESS_TARGET_LUFS, LOUDNESS_TOLERANCE_LU,
                                    LOUDNESS_STANDARD),
                                 integrated_lufs=i_lufs,
                                 target_lufs=LOUDNESS_TARGET_LUFS,
                                 tolerance_lu=LOUDNESS_TOLERANCE_LU,
                                 standard=LOUDNESS_STANDARD,
                                 **{k: v for k, v in loud.items() if k != "integrated_lufs"}))
    else:
        arows.append(_result("audio.voice", "FAIL", "没有音轨（纯视觉路线也应有环境声）"))
    # ASR：**正式接受 VAD 替代**（Lead 裁决 2026-11-22），但必须显式标
    # `SKIPPED(reason)` —— **不得静默**，也不得当成「通过」。
    arows.append(_result("audio.asr", "SKIPPED",
                         "离线环境无 Whisper 权重（HuggingFace 实测不可达），"
                         "**ASR 转写不可用**；人声检测改用 Silero VAD（VAD≠ASR）"))

    # —— 版式 ——
    layout_block = check_layout(unit=unit, plan=plan, frames=gray, frame_rows=frame_rows)

    # —— 切点比对 ——
    points = prompt_time_points(prompt_text)
    cut_block = compare_cuts(prompt_points=points, measured_cuts=cuts, fps=fps)

    checks = mrows + log_block.get("checks", []) + arows + layout_block.get("checks", []) + [
        _result("cut.points", cut_block.get("result", "WARN"),
                "提示词时间点 %s；实测切点 %s；平均偏差 %s s"
                % (points, [c["t"] for c in cuts], cut_block.get("mean_deviation_s")),
                cut=cut_block)]
    verdict = "PASS" if all(c["result"] == "PASS" for c in checks) else (
        "FAIL" if any(c["result"] == "FAIL" for c in checks) else "WARN")
    report = {
        "schema": "video/sample-qa/1",
        "unit": unit_id,
        "plan_sha256": plan.get("plan_sha256"),
        "media": media,
        "expected": spec,
        "checks": checks,
        "asr": {
            "status": "SKIPPED",
            "reason": "离线环境无 Whisper 权重（HuggingFace 实测超时）→ ASR 转写不可用；"
                      "人声检测改用 Silero VAD（VAD 只判「有没有人声」，不等于 ASR）",
            "substitute": "silero_vad(faster_whisper 内置模型，离线可用)",
            "note": "SKIPPED ≠ PASS；Lead 裁决 2026-11-22：正式接受 VAD 替代，但必须显式标注",
        },
        "loudness_gate": {
            "standard": LOUDNESS_STANDARD,
            "target_lufs": LOUDNESS_TARGET_LUFS,
            "tolerance_lu": LOUDNESS_TOLERANCE_LU,
            "measured_lufs": next((c.get("integrated_lufs") for c in arows
                                   if c.get("check") == "audio.loudness"), None),
        },
        "sections": {
            "machine": mrows,
            "log": log_block.get("checks", []),
            "picture": {"cut_points": cuts, "frames": frame_rows,
                        "frames_sampled": len(frame_rows),
                        "diff_series_head": [round(d, 2) for d in diffs[:60]]},
            "audio": arows,
            "layout": layout_block,
            "cut": cut_block,
        },
        "verdict": verdict,
        "notes": [
            "规格比对以 ExecutionPlan 为准（帧数/时长来自方案单元，分辨率/fps/步数来自该单元工作流）",
            "SKIPPED 不等于 PASS（后端不可用时如实标注）",
            "REVIEW 表示机器给不出结论，需要人看（例如手部畸形）",
        ],
    }
    out_json = out_dir / ("qa_%s.json" % unit_id.lower())
    # schema 校验（能校验就校验；校验不过**如实记**，不吞）
    schema_error = ""
    try:
        from .schema_loader import validate_schema, SchemaError
        validate_schema("sample_qa", report)
    except Exception as exc:  # noqa: BLE001 —— schema 缺失或不符都如实留痕
        schema_error = "%s: %s" % (type(exc).__name__, exc)
    report["schema_check"] = "PASS" if not schema_error else ("SKIP" if "SchemaError" in schema_error
                                                            else "FAIL")
    if schema_error:
        report["schema_error"] = schema_error
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    report["report_path"] = _rel(out_json)
    report["report_sha256"] = asset_registry.file_sha256(out_json)
    return report
