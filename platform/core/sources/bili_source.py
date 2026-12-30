"""B 站 source adapter（T5 复刻链的素材入口）。

**边界（不可越线）**：
- **只用官方可访问接口**：`api.bilibili.com` 的 `x/web-interface/view`（元数据）
  与 `x/player/playurl`（播放地址）。**不做任何绕过平台风控的事**——
  不模拟登录、不注入他人 Cookie、不并发轰炸、不改 User-Agent 伪装成客户端去
  打私有接口；要更高画质就由用户自己提供**本人的** Cookie（可选传入）。
- **版权提示必须随产物一起走**：下载下来的片子只允许用于**自有内容复刻研究**，
  原作者著作权不随下载消失。

**幂等键**：`sha256(bvid | cid | quality | quality_label)`——同一个视频同一档
画质只下一次；重复调用直接命中既有文件（不重复占用带宽与磁盘）。
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from django.conf import settings

#: 官方接口（只用这两个）。
API_VIEW = "https://api.bilibili.com/x/web-interface/view"
API_PLAYURL = "https://api.bilibili.com/x/player/playurl"

#: 浏览器 UA（正常 UA，不是伪装客户端）。
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

#: 画质档（qn）。未登录时平台会按自己的策略降档，这里只是**请求**。
QUALITY_LABELS = {
    16: "360P", 32: "480P", 64: "720P", 80: "1080P", 112: "1080P+",
    116: "1080P60", 120: "4K", 125: "HDR", 126: "杜比",
}

#: 默认请求档（未登录通常只能拿到 360P/480P；平台会自行降档）。
DEFAULT_QUALITY = 64

_BVID_RE = re.compile(r"(BV[0-9A-Za-z]{10})")


class BiliError(Exception):
    """B 站适配器失败（fail-closed：不得当成功）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 工具
def parse_bvid(url_or_bvid: str) -> str:
    """从 URL 或裸 BV 号里取出 BV 号。"""
    raw = str(url_or_bvid or "").strip()
    m = _BVID_RE.search(raw)
    if not m:
        raise BiliError("bvid_invalid", "不是有效的 BV 号或视频链接：%r" % raw)
    return m.group(1)


def _http_json(url: str, *, referer: str = "https://www.bilibili.com/",
               cookie: str = "", timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": referer,
        "Accept": "application/json, text/plain, */*",
        **({"Cookie": cookie} if cookie else {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise BiliError("http_error", "%s：HTTP %s" % (url, exc.code)) from exc
    except (urllib.error.URLError, OSError) as exc:
        raise BiliError("network_error", "%s：%s" % (url, exc)) from exc
    try:
        data = json.loads(body)
    except ValueError as exc:
        raise BiliError("invalid_json", "%s：%s" % (url, exc)) from exc
    if int(data.get("code") or 0) != 0:
        raise BiliError("api_error", "B 站接口返回 code=%s message=%s"
                        % (data.get("code"), data.get("message")))
    return data.get("data") or {}


def _abs(path) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


# --------------------------------------------------------------------- 元数据
def fetch_metadata(url_or_bvid: str, *, cookie: str = "") -> dict:
    """官方 view 接口：标题 / 时长 / 分 P / 作者 / 简介。"""
    bvid = parse_bvid(url_or_bvid)
    data = _http_json("%s?%s" % (API_VIEW, urllib.parse.urlencode({"bvid": bvid})),
                      cookie=cookie)
    pages = data.get("pages") or []
    return {
        "bvid": bvid,
        "aid": data.get("aid"),
        "title": data.get("title") or "",
        "duration": float(data.get("duration") or 0),
        "owner": ((data.get("owner") or {}).get("name") or ""),
        "mid": (data.get("owner") or {}).get("mid"),
        "desc": data.get("desc") or "",
        "pages": [{"cid": p.get("cid"), "page": p.get("page"), "part": p.get("part"),
                   "duration": float(p.get("duration") or 0)} for p in pages],
        "copyright": int(data.get("copyright") or 1),  # 1 = 原创, 2 = 转载
        "license_notice": license_notice(data),
    }


# --------------------------------------------------------------------- 播放地址
def resolve_stream(bvid: str, cid: int, *, quality: int = DEFAULT_QUALITY,
                   cookie: str = "") -> dict:
    """官方 playurl 接口：取单文件（durl）播放地址。

    用 `fnval=1` 拿**渐进式 mp4**（音视频合一），省去 DASH 分片合并——
    DASH 需要额外合并与二次校验，对「只要一个可播的样片源」来说是多余复杂度。
    """
    params = {"bvid": bvid, "cid": cid, "qn": quality, "fnval": 1,
              "fourk": 1, "platform": "html5", "high_quality": 1}
    data = _http_json("%s?%s" % (API_PLAYURL, urllib.parse.urlencode(params)),
                       cookie=cookie)
    durl = data.get("durl") or []
    if not durl:
        raise BiliError("no_stream", "未取到播放地址（可能需要登录 Cookie 或该视频不可访问）")
    url = durl[0].get("url") or ""
    if not url:
        raise BiliError("no_stream_url", "播放地址为空")
    return {
        "url": url,
        "backup_url": durl[0].get("backup_url") or [],
        "size": int(durl[0].get("size") or 0),
        "quality": int(data.get("quality") or 0),
        "quality_label": QUALITY_LABELS.get(int(data.get("quality") or 0),
                                            str(data.get("quality") or "")),
        "timelength_ms": int(data.get("timelength") or 0),
        "format": data.get("format") or "",
    }


# --------------------------------------------------------------------- 幂等
def idempotency_key(bvid: str, cid: int, quality: int) -> str:
    """幂等键：同视频 + 同分 P + 同画质 → 同键（只下一次）。"""
    raw = "|".join(["bili", bvid, str(cid), str(quality)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def target_path(bvid: str, cid: int, quality: int, out_dir: str = "downloads/bili") -> Path:
    key = idempotency_key(bvid, cid, quality)[:16]
    return _abs(out_dir) / ("%s_%s_%s_%s.mp4" % (bvid, cid, quality, key))


# --------------------------------------------------------------------- 下载
def download(url_or_bvid: str, *, out_dir: str = "downloads/bili",
             quality: int = DEFAULT_QUALITY, page: int = 1, cookie: str = "",
             overwrite: bool = False, max_retries: int = 3) -> dict:
    """下载 B 站视频（官方接口 + 幂等 + ffprobe 校验）。"""
    meta = fetch_metadata(url_or_bvid, cookie=cookie)
    bvid = meta["bvid"]
    pages = meta["pages"] or []
    if not pages:
        raise BiliError("no_page", "视频没有分 P 信息")
    page_row = next((p for p in pages if int(p.get("page") or 1) == int(page)), None)
    if page_row is None:
        raise BiliError("page_not_found", "分 P %s 不存在" % page)
    cid = int(page_row["cid"])
    stream = resolve_stream(bvid, cid, quality=quality, cookie=cookie)
    dest = target_path(bvid, cid, quality, out_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)

    reused = False
    if dest.is_file() and not overwrite:
        reused = True
    else:
        _download_file(stream["url"], dest, referer="https://www.bilibili.com/",
                       cookie=cookie, max_retries=max_retries)

    probe = ffprobe_validate(dest, expected_duration=meta["duration"])
    return {
        "bvid": bvid,
        "cid": cid,
        "page": page,
        "title": meta["title"],
        "owner": meta["owner"],
        "path": str(dest),
        "relative_path": _rel(dest),
        "bytes": dest.stat().st_size,
        "quality": stream["quality"],
        "quality_label": stream["quality_label"],
        "idempotency_key": idempotency_key(bvid, cid, quality),
        "reused_existing": reused,
        "probe": probe,
        "license_notice": meta["license_notice"],
        "source": "bilibili_official_api",
    }


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _download_file(url: str, dest: Path, *, referer: str = "", cookie: str = "",
                   max_retries: int = 3) -> None:
    headers = {"User-Agent": UA, "Referer": referer}
    if cookie:
        headers["Cookie"] = cookie
    last = ""
    for attempt in range(1, max_retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=120) as resp, \
                    dest.open("wb") as fh:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
            if dest.stat().st_size > 0:
                return
            last = "下载结果为空"
        except (urllib.error.URLError, OSError) as exc:
            last = str(exc)
        time.sleep(min(2 ** attempt, 8))
    raise BiliError("download_failed", "下载失败（重试 %d 次）：%s" % (max_retries, last))


# --------------------------------------------------------------------- 校验
def ffprobe_validate(path, *, expected_duration: float | None = None) -> dict:
    """ffprobe 校验：能否解码、有没有视频流、时长对不对。"""
    p = _abs(path)
    exe = shutil.which("ffprobe")
    if not exe:
        return {"ok": False, "code": "ffprobe_missing", "detail": "ffprobe 不在 PATH"}
    if not p.is_file():
        return {"ok": False, "code": "file_missing", "detail": str(p)}
    proc = subprocess.run(
        [exe, "-v", "error", "-print_format", "json", "-show_streams",
         "-show_format", str(p)], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180)
    if proc.returncode != 0:
        return {"ok": False, "code": "probe_failed", "detail": (proc.stderr or "")[-300:]}
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        return {"ok": False, "code": "probe_invalid_json", "detail": str(exc)}
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}
    try:
        duration = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    result = {
        "ok": bool(v) and duration > 0,
        "has_video": v is not None,
        "has_audio": a is not None,
        "duration": duration,
        "width": int((v or {}).get("width") or 0),
        "height": int((v or {}).get("height") or 0),
        "codec": (v or {}).get("codec_name") or "",
        "size_bytes": int(fmt.get("size") or 0),
    }
    if expected_duration:
        diff = abs(duration - float(expected_duration))
        result["duration_diff"] = round(diff, 3)
        result["duration_matches"] = diff <= max(2.0, 0.03 * float(expected_duration))
        if not result["duration_matches"]:
            result["ok"] = False
            result["code"] = "duration_mismatch"
    return result


# --------------------------------------------------------------------- 版权
def license_notice(meta: dict | None = None) -> dict:
    """授权 / 版权提示（**必须随产物一起走**）。

    下载 ≠ 获得授权。B 站视频著作权归作者/权利人；本适配器只做「取素材」，
    不做任何授权判断——是否可用由人按用途决定。
    """
    meta = meta or {}
    owner_raw = meta.get("owner") or ""
    # owner 可能是「名字字符串」也可能是「官方 view 接口的 {name, mid} 对象」
    owner = owner_raw.get("name") or "" if isinstance(owner_raw, dict) else str(owner_raw)
    title = meta.get("title") or ""
    is_original = int(meta.get("copyright") or 1) == 1
    return {
        "level": "notice",
        "text": ("《%s》（UP：%s）由 B 站公开页面取得。**著作权归原作者/权利人所有**，"
                 "下载不等于获得授权。本产物仅用于自有内容的复刻研究与内部评估；"
                 "公开发布前须自行确认使用范围（二次创作、转载、商用口径不同）。"
                 % (title, owner or "未知")),
        "owner": owner,
        "source_platform": "bilibili",
        "copyright_kind": "原创" if is_original else "转载",
        "usage_constraint": "内部研究 / 自有内容复刻；公开发布前须人工确认授权范围",
        "license_decided_by": "human",
    }


# --------------------------------------------------------------------- 能力声明
def capability_view() -> dict:
    """适配器能力（对外只读视图）。"""
    return {
        "name": "bilibili_source_adapter",
        "platform": "bili",
        "mode": "remake",
        "endpoints": [API_VIEW, API_PLAYURL],
        "official_api_only": True,
        "no_risk_bypass": True,
        "features": ["metadata", "download", "ffprobe_validate", "idempotency_key",
                     "license_notice"],
        "limits": [
            "未登录时画质由平台降档（通常 ≤480P）；要更高画质须由用户提供**本人** Cookie",
            "不模拟登录、不注入他人 Cookie、不并发轰炸",
            "下载不等于获得授权（版权提示随产物走）",
        ],
    }
