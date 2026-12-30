"""B 站 source adapter · P2 独立小增量。

下载 B 站视频 → ffprobe 校验 → 授权/版权提示 → 幂等键。
只用官方可访问接口（yt-dlp），不做绕过平台风控的事。

来源优先级与资产一致：公开视频（public）→ 自有素材（own）→ 客户素材（client，默认不出网）。
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from django.conf import settings


class BiliSourceError(Exception):
    """B 站下载失败（带原因码）。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# B 站 BV 号正则
_BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")


def extract_bv(url: str) -> str:
    """从 URL 提取 BV 号。"""
    m = _BV_RE.search(url or "")
    if not m:
        raise BiliSourceError("invalid_bili_url", "无法从 URL 提取 BV 号：%s" % (url or ""))
    return m.group(0)


def _safe_name(name: str) -> str:
    """文件名安全化（防路径逃逸）。"""
    return re.sub(r"[^0-9A-Za-z._-]+", "_", str(name or "")).strip("_") or "bili_video"


def _run(cmd: list, timeout: int = 300) -> tuple:
    env = dict(__import__("os").environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    p = subprocess.run(
        [str(c) for c in cmd], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout, env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def download(*, url: str, out_dir, material_class: str = "public",
             run=None) -> dict:
    """下载 B 站视频并校验。返回 {path, bv, duration_s, width, height, fps, size_bytes, sha256}。

    幂等键 = bv 号：同一 BV 号重复下载直接返回既有产物（不覆盖）。
    client 素材默认不出网（本机处理），public/own 走 yt-dlp。
    """
    bv = extract_bv(url)
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    dest = out_root / ("%s.mp4" % bv)

    if dest.is_file():
        # 幂等：已存在则直接校验并返回
        return _probe_and_hash(dest, bv, material_class)

    if material_class == "client":
        raise BiliSourceError(
            "client_requires_local",
            "客户素材默认仅本地处理，不得经 B 站下载（请使用本地文件路径）")

    # yt-dlp 下载（最佳画质 mp4）
    ytdlp = Path(settings.WORKSPACE_ROOT) / "rea-video" / ".venv" / "Scripts" / "yt-dlp.exe"
    if not ytdlp.is_file():
        ytdlp = "yt-dlp"  # 兜底：走 PATH

    rc, out = _run([
        str(ytdlp), "-f", "bv*+ba/b", "--merge-output-format", "mp4",
        "-o", str(dest), "--no-playlist", "--quiet", "--no-warnings",
        url,
    ])
    if rc != 0 or not dest.is_file():
        raise BiliSourceError(
            "download_failed",
            "yt-dlp 下载失败（rc=%s）：%s" % (rc, out[-400:]))

    return _probe_and_hash(dest, bv, material_class)


def _probe_and_hash(dest: Path, bv: str, material_class: str) -> dict:
    """ffprobe 校验 + 全文件 SHA256。"""
    rc, out = _run(["ffprobe", "-v", "error", "-print_format", "json",
                    "-show_format", "-show_streams", str(dest)], timeout=60)
    if rc != 0:
        raise BiliSourceError("probe_failed", "ffprobe 失败：%s" % out[-300:])

    info = json.loads(out)
    fmt = info.get("format") or {}
    streams = info.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), {})

    h = hashlib.sha256()
    with dest.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)

    return {
        "bv": bv,
        "path": str(dest),
        "material_class": material_class,
        "duration_s": float(fmt.get("duration") or 0),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "fps": eval_fps(vstream.get("avg_frame_rate") or "0/1"),
        "size_bytes": dest.stat().st_size,
        "sha256": h.hexdigest(),
        "rights_note": ("公开视频，仅限内部研究/复刻学习，不得侵权搬运"
                        if material_class == "public" else "自有素材"),
    }


def eval_fps(rate: str) -> float:
    """'24/1' → 24.0；'30000/1001' → 29.97。"""
    try:
        n, d = rate.split("/")
        return round(float(n) / float(d), 3) if float(d) else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0
