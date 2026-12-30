"""REST 视图（§10.1 API 草案的 M1 子集 + ledger/compliance 操作端点）。"""
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import (adapters, analyzer_runner, browser_manager, card_runner, collector,
               compliance, ledger, media_runner, n5_derive, n5_runner, n6_deep,
               n7_card, node_labels, orchestrator, quota_model, service_registry)
from . import stage_progress as stage_agg
from .models import (Artifact, CircuitBreaker, Decision, LedgerEntry, NodeTask, Run)
from .serializers import (ArtifactSerializer, DecisionSerializer, LedgerEntrySerializer,
                          NodeTaskSerializer, RunSerializer)


def _409(payload: dict):
    return Response(payload, status=status.HTTP_409_CONFLICT)


# ---------------------------------------------------------------------------
# 目录类产物的行预览与打包下载（N6 的「抽帧目录」，2026-11-14）
#
# 「抽帧目录」是多个内容共用的物理目录（output/media/frames/dy-{id}-t{秒}.jpg），
# 登记时在 meta.file_pattern 里记下本次深挖这一条内容的文件名模式：
#   - 行预览只列**匹配该模式**的文件；
#   - 下载只打包这些文件（zip），不把别的内容的帧一起打进去。
# ---------------------------------------------------------------------------

def _artifact_dir_files(art, target):
    """目录产物里属于本次登记范围的文件（按 meta.file_pattern 圈定）。"""
    pattern = (art.meta or {}).get("file_pattern") or ""
    if pattern:
        files = sorted(p for p in target.glob(pattern) if p.is_file())
    else:
        files = sorted(p for p in target.rglob("*") if p.is_file())
    return files


def _artifact_dir_rows(art, target, request) -> dict:
    """目录产物的行级预览（与 JSONL 产物同款分页 / 筛选语义）。"""
    try:
        offset = max(0, int(request.GET.get("offset", 0)))
        limit = min(200, max(1, int(request.GET.get("limit", 50))))
    except (TypeError, ValueError):
        offset, limit = 0, 50
    q = (request.GET.get("q") or "").strip()
    files = _artifact_dir_files(art, target)
    rows, total, matched = [], len(files), 0
    for p in files:
        try:
            size = p.stat().st_size
        except OSError:
            size = None
        row = {"file": p.name, "bytes": size, "path": p.as_posix()}
        # 图片文件附缩略图 URL（前端表格里直接渲染 <img>，不用点进帧端点）
        if p.suffix.lower() in IMAGE_EXTS:
            row["thumb_url"] = f"/api/artifacts/{art.id}/thumb?file={p.name}"
        if q and q not in p.name:
            continue
        matched += 1
        if matched <= offset or len(rows) >= limit:
            continue
        rows.append(row)
    return {
        "artifact_id": art.id, "type": art.type,
        "type_label": node_labels.artifact_type_of(art.type)["name"],
        "filename": os.path.basename(art.path.replace("\\", "/")),
        "total": total, "matched": matched, "offset": offset, "limit": limit,
        "columns": ["file", "bytes"], "rows": rows,
        "download_url": f"/api/artifacts/{art.id}/download",
        "readonly": True,
    }


def _artifact_dir_zip(art, target):
    """目录产物打包成 zip 下载（只含本次登记范围内的文件）。"""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in _artifact_dir_files(art, target):
            zf.write(p, arcname=p.name)
    buf.seek(0)
    base = os.path.basename(art.path.replace("\\", "/")) or "frames"
    resp = HttpResponse(buf.read(), content_type="application/zip")
    resp["Content-Disposition"] = f'attachment; filename="{base}.zip"'
    return resp


@api_view(["POST"])
def create_run(request):
    """POST /api/runs —— 创建流水线（自动预填 N0 台账草稿提示）。"""
    stage = request.data.get("stage", "P0")
    params = request.data.get("params", {})
    run = orchestrator.create_run(stage, params)
    return Response(RunSerializer(run).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def run_detail(request, run_id):
    """GET /api/runs/{id} —— Run 详情 + 节点状态 + 进度。"""
    run = get_object_or_404(Run, pk=run_id)
    return Response(RunSerializer(run).data)


@api_view(["GET"])
def run_list(request):
    runs = Run.objects.order_by("-id")[:50]
    return Response(RunSerializer(runs, many=True).data)


@api_view(["POST"])
def start_node(request, run_id, node_key):
    """POST /api/runs/{id}/nodes/{key}/start —— 启动节点（过守卫链；BLOCKED 返 409 + 原因码）。"""
    run = get_object_or_404(Run, pk=run_id)
    semi = request.data.get("semi_managed", True)
    try:
        result = orchestrator.start_node(run, node_key, semi_managed=semi)
    except Exception as e:
        return _409({"blocked": True, "reason_code": "guard_error", "reason_text": str(e)})
    if result.get("blocked"):
        return _409(result)
    return Response(result)


@api_view(["GET"])
def collect_status(request, run_id):
    """GET /api/runs/{id}/collect-status —— R22 采集进度（前端轮询用）。

    返回 {running, phase, error, returncode, progress}：
      phase: starting → connecting → searching → collecting → done | failed
      progress.done = 已落盘条数；progress.current_keyword = 当前检索的关键词；
      progress.pages = 每个关键词已翻页数；progress.log_tail = 爬虫日志尾部。
    """
    return Response(collector.status(run_id))


@api_view(["POST"])
def collect_stop(request, run_id):
    """POST /api/runs/{id}/collect-stop —— 中止正在进行的采集（演示误点/用户要停）。

    只终止平台自己起的采集子进程，不影响用户的调试浏览器。
    """
    stopped = collector.stop(run_id)
    return Response({"stopped": stopped, **collector.status(run_id)})


@api_view(["POST"])
def collect_node(request, run_id, node_key):
    """POST /api/runs/{id}/nodes/{key}/collect —— 半托管收产物（N3→N4 闭环）。"""
    run = get_object_or_404(Run, pk=run_id)
    since = request.data.get("since_ts")
    result = orchestrator.collect_node(run, node_key, since_ts=since)
    if not result.get("collected"):
        return _409(result)
    return Response(result)


@api_view(["POST"])
def resume_run(request, run_id):
    """POST /api/runs/{id}/resume —— 失败复跑（reuse_partial=true/false）。"""
    run = get_object_or_404(Run, pk=run_id)
    result = orchestrator.resume_run(run, reuse_partial=request.data.get("reuse_partial", True))
    return Response(result)


@api_view(["GET"])
def inbox(request):
    """GET /api/inbox —— 四类待办聚合。"""
    return Response(orchestrator.inbox())


@api_view(["GET"])
def artifact_list(request):
    """GET /api/artifacts?type=&run_id= —— 产物列表（partial 标灰由前端按 status 渲染）。"""
    qs = Artifact.objects.order_by("-id")
    if t := request.GET.get("type"):
        qs = qs.filter(type=t)
    if r := request.GET.get("run_id"):
        qs = qs.filter(run_id=r)
    return Response(ArtifactSerializer(qs[:200], many=True).data)


@api_view(["GET"])
def run_artifacts(request, run_id):
    """GET /api/runs/{id}/artifacts —— 该 Run 的产物清单（Run 维度的附件总表）。

    与 `GET /api/runs/{id}` 内嵌的 artifacts 同源；单独开一个端点是为了让
    前端在 RUN 列表按需拉取，不必为了一次展开就重拉整棵 Run 树。
    """
    run = get_object_or_404(Run, pk=run_id)
    arts = Artifact.objects.filter(run=run).order_by("type", "id")
    return Response(ArtifactSerializer(arts, many=True).data)


@api_view(["GET"])
def collect_preview(request, run_id):
    """GET /api/runs/{id}/collect-preview —— 收产物前的**只读**预览。

    供 T1 触发流第④步在「接受产物」按钮旁展示「已落盘 N 条（作品 X · 评论 Y）」。

    严格只读：**不注册任何 Artifact、不改任何节点状态、不推进流程**——
    真正的收产物仍只由 POST /api/runs/{id}/nodes/N3/collect 触发。
    这里只从磁盘统计本次采集新增的 jsonl 行数与样本行。

    返回：
      total / n_contents / n_comments  已落盘条数（作品 + 评论合并计数）
      files[]                          每个新增文件的路径 / 行数 / 坏行数
      sample[] / columns[]             样本行与列名（供表格预览）
      keyword / pages / elapsed_sec     采集元信息
      registered                       已注册产物数（点「接受产物」后 >0）
    """
    run = get_object_or_404(Run, pk=run_id)
    task = run.nodes.get(node_key="N3")
    since = task.started_at.timestamp() if task.started_at else 0
    platform = (run.params or {}).get("platform", "douyin")
    found = adapters.scan_new_jsonl(platform, since)

    files, n_contents, n_comments, sample = [], 0, 0, []
    for kind, paths in found.items():
        for rel in paths:
            n, head, bad = adapters.peek_jsonl(rel)
            files.append({
                "kind": kind,
                "path": rel,
                "filename": os.path.basename(rel.replace("\\", "/")),
                "lines": n,
                "bad_lines": bad,
            })
            if kind == "contents":
                n_contents += n
            else:
                n_comments += n
            if not sample:
                sample = head

    progress = task.progress or {}
    live = collector.status(run.id)
    return Response({
        "total": n_contents + n_comments,
        "n_contents": n_contents,
        "n_comments": n_comments,
        "files": files,
        "sample": sample,
        "columns": list(sample[0].keys()) if sample else [],
        "keyword": progress.get("current_keyword", "") or "",
        "pages": progress.get("pages", {}) or {},
        "elapsed_sec": progress.get("elapsed_sec"),
        "phase": live.get("phase") or progress.get("phase", ""),
        "running": bool(live.get("running")),
        "registered": run.artifacts.count(),
        "readonly": True,
    })


@api_view(["GET"])
def collect_media_download(request, run_id):
    """GET /api/runs/{id}/collect-media?aweme_id=&kind=video|music —— 只读媒体代理下载。

    背景（2026-11-23）：抖音 ``video_download_url`` 是带签名的 play URL，**必须带
    ``Referer: https://www.douyin.com/``** 才返回 200；浏览器新窗口直跳不带该头，
    必然 403（Forbid_code: 020200）。音乐/封面则裸请求即可，但音乐用 ``download``
    触发下载时同样建议走代理以统一附件名。

    安全约束（严格只读）：
      ① **不接受调用方传 URL**——只按 ``aweme_id`` 从本 Run 已落盘的 contents
         jsonl 里查对应行的 URL（防 SSRF / 任意外链代理）；
      ② 域名白名单：仅 ``*.douyin.com`` / ``*.douyinstatic.com`` / ``*.douyinpic.com``；
      ③ 服务端补 Referer + UA 后流式转发，``Content-Disposition: attachment``；
      ④ 不注册产物、不改节点状态、不写库、不推进流程——与 collect-preview 同级只读。
    """
    run = get_object_or_404(Run, pk=run_id)
    aweme_id = str(request.GET.get("aweme_id", "")).strip()
    kind = request.GET.get("kind", "video")
    if not aweme_id or kind not in ("video", "music"):
        return _409({"reason_code": "bad_params",
                     "reason_text": "需要 aweme_id 与 kind=video|music"})

    # ① 从本 Run 已落盘 contents jsonl 里查该行的 URL（不信任外部 URL）
    from pathlib import Path
    task = run.nodes.get(node_key="N3")
    since = task.started_at.timestamp() if task.started_at else 0
    platform = (run.params or {}).get("platform", "douyin")
    found = adapters.scan_new_jsonl(platform, since)
    field = "video_download_url" if kind == "video" else "music_download_url"
    target_url = ""
    for rel in found.get("contents") or []:
        p = Path(rel)
        if not p.is_absolute():
            p = settings.WORKSPACE_ROOT / p
        if not p.is_file():
            continue
        with p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if aweme_id not in line:
                    continue
                try:
                    obj = json.loads(line)
                except (ValueError, TypeError):
                    continue
                if str(obj.get("aweme_id") or "") == aweme_id:
                    target_url = str(obj.get(field) or "").strip()
                    break
        if target_url:
            break
    if not target_url:
        raise Http404(f"未在本 Run 采集数据里找到该作品的{field}")

    # ② 域名白名单（防 SSRF）
    from urllib.parse import urlparse
    host = (urlparse(target_url).hostname or "").lower()
    allowed = ("douyin.com", "douyinstatic.com", "douyinpic.com")
    if not any(host == h or host.endswith("." + h) for h in allowed):
        return _409({"reason_code": "host_not_allowed",
                     "reason_text": f"媒体域名不在白名单：{host}"})

    # ③ 服务端补头 + 流式转发
    import urllib.error
    import urllib.request
    req = urllib.request.Request(target_url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36"),
        "Referer": "https://www.douyin.com/",
    })
    try:
        upstream = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as e:
        return _409({"reason_code": "upstream_error",
                     "reason_text": f"上游返回 HTTP {e.code}"})
    except Exception as e:  # noqa: BLE001
        return _409({"reason_code": "upstream_unreachable",
                     "reason_text": str(e)[:160]})

    ctype = upstream.headers.get("Content-Type") or (
        "video/mp4" if kind == "video" else "audio/mpeg")
    ext = "mp4" if kind == "video" else "mp3"
    suffix = "video" if kind == "video" else "music"

    def _chunks():
        try:
            while True:
                chunk = upstream.read(1024 * 128)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    resp = StreamingHttpResponse(_chunks(), content_type=ctype)
    resp["Content-Disposition"] = f'attachment; filename="{suffix}_{aweme_id}.{ext}"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------- 产物预览的媒体口径
# 行级预览只适用于**文本 JSONL**。三类产物需要特判（2026-11-24，Run #91 实测）：
#   ① 视频/音频/图片 —— 按文本行读会把 438MB 的 mp4 卡死，改给 Range 流式预览；
#   ② 单文件 JSON（如 N6 抽帧清单 manifest.json）—— 多行缩进 JSON 逐行解析
#      一行都不合法 → 预览空白，改整读一次转「字段/值」键值对行。
VIDEO_EXTS = {".mp4", ".webm", ".mov", ".m4v", ".mkv"}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".aac"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
MEDIA_TYPES = {
    ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
    ".m4v": "video/mp4", ".mkv": "video/x-matroska",
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav",
    ".aac": "audio/aac",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp",
}


def _media_kind(suffix: str) -> str:
    if suffix in VIDEO_EXTS:
        return "video"
    if suffix in AUDIO_EXTS:
        return "audio"
    return "image"


def _artifact_json_rows(art, target: Path, request) -> dict:
    """单文件 JSON（如 manifest.json）的行级预览：整读一次 → 「字段/值」键值对行。

    分页 / 关键字筛选与 JSONL 产物同款语义（值里也做整行匹配）。
    """
    try:
        offset = max(0, int(request.GET.get("offset", 0)))
        limit = min(200, max(1, int(request.GET.get("limit", 50))))
    except (TypeError, ValueError):
        offset, limit = 0, 50
    q = (request.GET.get("q") or "").strip()
    try:
        doc = json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raise Http404("产物不是可解析的 JSON")
    items = doc.items() if isinstance(doc, dict) else enumerate(doc)
    rows, total, matched = [], 0, 0
    for k, v in items:
        total += 1
        key = str(k)
        val = v if isinstance(v, (str, int, float, bool)) or v is None \
            else json.dumps(v, ensure_ascii=False)
        line = f"{key} {val}"
        if q and q not in line:
            continue
        matched += 1
        if matched <= offset or len(rows) >= limit:
            continue
        rows.append({"字段": key, "值": val})
    return {
        "artifact_id": art.id, "type": art.type,
        "type_label": node_labels.artifact_type_of(art.type)["name"],
        "filename": os.path.basename(art.path.replace("\\", "/")),
        "total": total, "matched": matched, "offset": offset, "limit": limit,
        "columns": ["字段", "值"], "rows": rows,
        "download_url": f"/api/artifacts/{art.id}/download",
        "readonly": True,
    }


@api_view(["GET"])
def artifact_rows(request, artifact_id):
    """GET /api/artifacts/{id}/rows —— 产物行级预览（分页 + 关键字筛选）。

    严格只读，且与 ``artifact_download`` 同款安全约束：
      ① 只认已注册的 artifact id —— 不接受调用方传任意文件路径；
      ② 解析后的绝对路径必须仍位于 WORKSPACE_ROOT 之内（防路径逃逸）；
      ③ 文件已不在磁盘时返回 404。

    按产物类型分流（2026-11-24）：
      - 目录类（N6 抽帧目录）：逐文件列成行，图片带 `thumb_url` 缩略图；
      - 媒体文件（视频/音频/图片）：返回 `kind=media` + `media_url` 流式预览，
        **不做行解析**（拿 JSONL 读法读 mp4 会卡死）；
      - 单文件 JSON（manifest.json）：整读一次转「字段/值」键值对行；
      - 其余文本 JSONL：逐行解析（既有语义不变）。
    """
    art = get_object_or_404(Artifact, pk=artifact_id)
    root = settings.WORKSPACE_ROOT.resolve()
    target = (root / art.path).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise Http404("产物路径不在工作区内")
    if target.is_dir():
        return Response(_artifact_dir_rows(art, target, request))
    if not target.is_file():
        raise Http404("产物文件不存在")

    suffix = target.suffix.lower()
    if suffix in MEDIA_TYPES:
        # 媒体产物：行解析无意义，给 Range 流式预览（前端 <video> 按需拉片）
        return Response({
            "artifact_id": art.id, "type": art.type,
            "type_label": node_labels.artifact_type_of(art.type)["name"],
            "filename": os.path.basename(art.path.replace("\\", "/")),
            "kind": "media", "media_kind": _media_kind(suffix),
            "media_url": f"/api/artifacts/{art.id}/stream",
            "size_bytes": target.stat().st_size,
            "columns": [], "rows": [], "total": 0, "matched": 0,
            "download_url": f"/api/artifacts/{art.id}/download",
            "readonly": True,
        })
    if suffix == ".json":
        return Response(_artifact_json_rows(art, target, request))

    try:
        offset = max(0, int(request.GET.get("offset", 0)))
        limit = min(200, max(1, int(request.GET.get("limit", 50))))
    except (TypeError, ValueError):
        offset, limit = 0, 50
    q = (request.GET.get("q") or "").strip()

    total = matched = 0
    rows, columns = [], []
    with target.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            total += 1
            if q and q not in line:
                continue
            matched += 1
            if matched <= offset or len(rows) >= limit:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            rows.append(obj)
            for k in obj:
                if k not in columns:
                    columns.append(k)
    return Response({
        "artifact_id": art.id,
        "type": art.type,
        "type_label": node_labels.artifact_type_of(art.type)["name"],
        "filename": os.path.basename(art.path.replace("\\", "/")),
        "total": total,
        "matched": matched,
        "offset": offset,
        "limit": limit,
        "columns": columns,
        "rows": rows,
        "download_url": f"/api/artifacts/{art.id}/download",
        "readonly": True,
    })


@api_view(["GET"])
def artifact_stream(request, artifact_id):
    """GET /api/artifacts/{id}/stream —— 媒体产物**在线预览流**（HTTP Range 分片）。

    与 ``artifact_download`` 同款安全约束（只认 artifact id、路径不出工作区），
    但**按 Range 分片**回传：浏览器 <video> 按需拉取片段——438MB 的 mp4 不会
    整文件下载，拖动进度条也不会重拉整段。

    评估结论（2026-11-24，对应「深挖视频预览是否好实现」）：好实现。
    本地文件 + Range 分片是 Django 标准做法（StreamingHttpResponse + 206），
    无需转码、无第三方依赖；预览走本端点，下载仍走 /download（整文件附件）。
    """
    art = get_object_or_404(Artifact, pk=artifact_id)
    root = settings.WORKSPACE_ROOT.resolve()
    target = (root / art.path).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise Http404("产物路径不在工作区内")
    if not target.is_file():
        raise Http404("产物文件不存在")
    ctype = MEDIA_TYPES.get(target.suffix.lower())
    if not ctype:
        raise Http404("该产物类型不支持在线预览")

    size = target.stat().st_size
    start, end = 0, size - 1
    partial = False
    rng = request.META.get("HTTP_RANGE", "") or ""
    if rng.startswith("bytes="):
        try:
            first = rng[6:].split(",")[0].strip()
            a, b = first.split("-", 1)
            if a:
                start = int(a)
            if b:
                end = int(b)
            partial = True
        except (ValueError, IndexError):
            start, end, partial = 0, size - 1, False
    start = max(0, min(start, size - 1))
    end = max(start, min(end, size - 1))
    length = end - start + 1

    def chunks():
        with target.open("rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                data = f.read(min(256 * 1024, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    resp = StreamingHttpResponse(chunks(), status=206 if partial else 200,
                                 content_type=ctype)
    resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    resp["Accept-Ranges"] = "bytes"
    resp["Content-Length"] = str(length)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@api_view(["GET"])
def artifact_thumb(request, artifact_id):
    """GET /api/artifacts/{id}/thumb?file=<name> —— 目录产物里单个图片的缩略图。

    只服务**目录产物**（如 N6 抽帧目录）中的图片文件；文件名不得含路径分隔符、
    解析后必须仍在该目录内（防路径逃逸）。与行级预览的 `thumb_url` 配套。
    """
    art = get_object_or_404(Artifact, pk=artifact_id)
    root = settings.WORKSPACE_ROOT.resolve()
    target = (root / art.path).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise Http404("产物路径不在工作区内")
    if not target.is_dir():
        raise Http404("该产物不是目录")
    name = str(request.GET.get("file", "") or "")
    if not name or "/" in name or "\\" in name or ".." in name:
        raise Http404("文件名非法")
    p = (target / name).resolve()
    try:
        p.relative_to(target)
    except ValueError:
        raise Http404("文件不在产物目录内")
    if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
        raise Http404("不是可预览的图片")
    return FileResponse(p.open("rb"), content_type=MEDIA_TYPES[p.suffix.lower()])


@api_view(["GET"])
def artifact_download(request, artifact_id):
    """GET /api/artifacts/{id}/download —— 附件下载（按 artifact id 定位，不接受裸 path）。

    安全约束：
      ① 只认已注册的 artifact id —— 不接受调用方传任意文件路径；
      ② 解析后的绝对路径必须仍位于 WORKSPACE_ROOT 之内（防路径逃逸）；
      ③ 文件已不在磁盘时返回 404，前端据此显示「附件失效」而非死链。

    注意：MediaCrawler 按日期累加写同一文件，不同 Run 可能登记同一 path；
    本端点按 id 定位，因此不会出现「A Run 的链接打开 B Run 的产物」。

    目录类产物（N6 的「抽帧目录」）：按 meta.file_pattern 只打包**本次深挖
    这一条内容**的帧，打成 zip 下载（目录本身不可下载）。
    """
    art = get_object_or_404(Artifact, pk=artifact_id)
    root = settings.WORKSPACE_ROOT.resolve()
    target = (root / art.path).resolve()
    # 路径逃逸防护：解析后的路径必须仍在工作区根内
    try:
        target.relative_to(root)
    except ValueError:
        raise Http404("产物路径不在工作区内")
    if target.is_dir():
        return _artifact_dir_zip(art, target)
    if not target.is_file():
        raise Http404("产物文件不存在")
    resp = FileResponse(target.open("rb"), as_attachment=True,
                        filename=os.path.basename(art.path.replace("\\", "/")))
    return resp



@api_view(["GET"])
def browser_state(request):
    """GET /api/browser/state —— CDP + 登录态三态探测。"""
    return Response(browser_manager.probe())


@api_view(["POST"])
def ledger_intent(request):
    """POST /api/ledger/intent —— N0 事前登记（双段之前半段）。

    R19（易用性对齐）：**task_id 以用户填写值为准**——用户在 N0 表单里写的 id
    （可按自己习惯命名，便于记忆）就是该任务的权威台账凭证，登记时回写
    Run.params["task_id"]，使守卫、收产物回填、页面回显三处同源。
    格式非法返回 400，id 被别的任务占用返回 409（并指名占用方）。
    """
    run = get_object_or_404(Run, pk=request.data.get("run_id"))
    try:
        entry = ledger.register_intent(
            run,
            task_id=request.data.get("task_id", ""),
            platform=request.data["platform"],
            mode=request.data["mode"],
            query=request.data["query"],
            purpose=request.data.get("purpose", ""),
            account=request.data.get("account", ""),
            planned_count=int(request.data.get("planned_count", 0)),
            planned_minutes=float(request.data.get("planned_minutes", 0)),
        )
    except ledger.LedgerError as e:
        # 400 = 格式非法（可自行改正）；409 = id 被占用（需换名）
        code = status.HTTP_400_BAD_REQUEST if e.code == "invalid_task_id" \
            else status.HTTP_409_CONFLICT
        return Response({"reason_code": e.code, "reason_text": e.text}, status=code)
    # N0 节点联动 DONE
    n0 = run.nodes.filter(node_key="N0").first()
    if n0 and n0.status == "PENDING":
        from .statemachine import transition
        transition(n0, "start_ok")
        transition(n0, "success")
    data = LedgerEntrySerializer(entry).data
    # 回显该 Run 的权威任务 ID（用户填的那个），前端据此更新展示
    data["run_task_id"] = (run.params or {}).get("task_id", entry.task_id)
    return Response(data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def ledger_receipt(request):
    """POST /api/ledger/receipt —— N8 事后闭环；缺 intent 标 violation（事后补录视为违规）。"""
    run = get_object_or_404(Run, pk=request.data.get("run_id"))
    entry = ledger.close_receipt(
        run,
        task_id=request.data["task_id"],
        count=int(request.data.get("count", 0)),
        minutes=float(request.data.get("minutes", 0)),
        path=request.data.get("path", ""),
        desensitize=request.data.get("desensitize", ""),
        anomaly=request.data.get("anomaly", "无"),
        note=request.data.get("note", ""),
    )
    data = LedgerEntrySerializer(entry).data
    if entry.violation:
        data["warning"] = "事后补录无 N0 intent，已标 violation（§2.1：事后补录视为流程违规）"
    # N8 节点联动 DONE（回填即闭环）。R54（2026-11-25）：此前 receipt 只写台账、
    # 不动节点 → N8 恒为 PENDING，「台账回填闭环」在节点侧从未闭合，
    # Run 列表的 N8 徽标也永远显示未完成（审计链看起来没关）。
    # 只在 PENDING/RUNNING 时推进——已 DONE 的重复回填是幂等更新，不重复迁移。
    n8 = run.nodes.filter(node_key="N8").first()
    if n8 and n8.status in ("PENDING", "RUNNING"):
        from .statemachine import transition
        if n8.status == "PENDING":
            transition(n8, "start_ok")
        transition(n8, "success")
        data["node"] = {"node_key": "N8", "status": n8.status}
    return Response(data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def ledger_void(request):
    """POST /api/ledger/void —— N8 **作废**闭环（第三段，R56）。

    用于「N0 登记了、但采集从未执行」的 Run：N3 被配额闸门拦截或人工放弃，
    台账只剩 intent，永久悬挂。此处写一条 void 行（count=0 / minutes=0 /
    anomaly=未执行原因），把登记闭合，**不伪造 receipt**（receipt 的语义是
    「执行结果」，给没跑的 task 写 receipt 等于把「没跑」记成「跑了零产出」）。

    联动：N8 节点 → DONE（闭环已完成，只是结论是「作废」），
    Run.status → VOID（与 DONE/FAILED 区分的第三种终态）。
    void 行**不计入采集频次**（compliance 只统计 receipt）。
    """
    run = get_object_or_404(Run, pk=request.data.get("run_id"))
    reason = (request.data.get("anomaly") or request.data.get("reason") or "").strip()
    if not reason:
        return Response({"detail": "必须给出未执行原因（anomaly/reason）——"
                                   "作废行是审计凭据，不能空着"},
                        status=status.HTTP_400_BAD_REQUEST)
    try:
        entry = ledger.close_void(
            run,
            task_id=request.data["task_id"],
            reason=reason,
            note=request.data.get("note", ""),
        )
    except ledger.LedgerError as exc:
        return Response({"detail": exc.text}, status=status.HTTP_400_BAD_REQUEST)

    # N8 节点联动 DONE：作废也是一种「已闭环」（闭环结论＝本次登记作废）。
    n8 = run.nodes.filter(node_key="N8").first()
    if n8 and n8.status in ("PENDING", "RUNNING"):
        from .statemachine import transition
        if n8.status == "PENDING":
            transition(n8, "start_ok")
        transition(n8, "success")
    # Run 终态：作废（没跑 ≠ 跑失败）
    if run.status not in ("DONE", "VOID"):
        run.status = Run.Status.VOID
        run.current_node = "N8"
        run.save(update_fields=["status", "current_node", "updated_at"])
    data = LedgerEntrySerializer(entry).data
    data["node"] = {"node_key": "N8", "status": n8.status if n8 else "PENDING"}
    data["run_status"] = run.status
    return Response(data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def ledger_list(request):
    qs = LedgerEntry.objects.order_by("-id")[:200]
    return Response(LedgerEntrySerializer(qs, many=True).data)


@api_view(["GET"])
def run_ledger_prefill(request, run_id):
    """GET /api/runs/{id}/ledger/prefill —— N8 回填的 14 列预填值（只读）。

    R55（2026-11-25）：文档要求「平台自动预填 12–14 列，本人只确认异常与备注」。
    此前没有这个接口 → 页面上无 N8 入口，用户只能自己敲 API。

    预填一律**从真实产物与节点时间戳推导**，不臆造：
      · 条数     ← 采集产物 JSONL 实际行数（作品 + 评论）
      · 耗时     ← 采集 elapsed_sec + N6 深挖 + N7 拉片实测（**不含人工审阅等待**）
      · 落地路径 ← 本 Run 已登记的全部 Artifact 路径
      · 日期     ← intent 的采集日（不是回填日——周频次按日期算本周）
      · 账号/用途/平台/模式/关键词 ← 继承 intent（前后记录一致）
      · 脱敏/异常/备注 ← 预填建议值，**需本人确认**（表单可改）
    """
    run = get_object_or_404(Run, pk=run_id)
    from . import ledger as _ledger

    intent = LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.INTENT).first()
    receipt = LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.RECEIPT).first()
    void = LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.VOID).first()
    node = run.nodes.filter(node_key="N8").first()

    # ---- 条数：采集产物实际行数 ----
    count = 0
    content_files = []
    for art in run.artifacts.filter(type__in=("contents", "comments")).order_by("id"):
        p = (settings.WORKSPACE_ROOT / art.path)
        if not p.is_file():
            continue
        rows = 0
        try:
            with p.open(encoding="utf-8", errors="replace") as f:
                rows = sum(1 for line in f if line.strip())
        except OSError:
            rows = 0
        count += rows
        content_files.append({"path": art.path, "rows": rows})

    # ---- 耗时：实测作业时间（不含人工审阅等待） ----
    n3 = run.nodes.filter(node_key="N3").first()
    n6 = run.nodes.filter(node_key="N6").first()
    n7 = run.nodes.filter(node_key="N7").first()
    parts = []

    def _mins(a, b):
        if not a or not b:
            return 0.0
        return round((b - a).total_seconds() / 60.0, 1)

    if n3 and (n3.progress or {}).get("elapsed_sec"):
        parts.append(("采集", round((n3.progress or {})["elapsed_sec"] / 60.0, 1)))
    if n6:
        parts.append(("深挖", _mins(n6.started_at, n6.finished_at)))
    if n7:
        # 拉片的实测执行时长取 sidecar（draft elapsed_s），不取节点墙钟
        # （节点含隔夜人工审阅，台账记的是作业时间）。
        # 注意：promote 后 Artifact 表只登记 card + brief，**draft_sidecar 不在表里**
        # （Run #91 实测），所以这里不能只查 Artifact —— 侧写按 N7 的文件族
        # 直接到批次目录找 draft sidecar。
        secs = None
        for key in ("draft_sidecar", "sidecar"):
            art = run.artifacts.filter(type=key).first()
            if art:
                sp = (settings.WORKSPACE_ROOT / art.path)
                if sp.is_file():
                    try:
                        secs = (json.loads(sp.read_text(encoding="utf-8")).get("meta") or {}).get("elapsed_s")
                    except (ValueError, OSError):
                        secs = None
                    if secs:
                        break
        if not secs:
            # 兜底：按 N7 文件族模板直接定位批次目录下的 draft sidecar
            try:
                from . import n6_deep
                from . import n7_card as _n7
                sel = n6_deep.selected(run)
                aid = sel.get("aweme_id", "")
                if aid:
                    sp = _n7._card_path(run, aid, "sidecar")
                    if sp and sp.is_file():
                        secs = (json.loads(sp.read_text(encoding="utf-8")).get("meta") or {}).get("elapsed_s")
            except Exception:  # noqa: BLE001 —— 预填不应因找不到 sidecar 而失败
                secs = None
        if secs:
            parts.append(("拉片", round(secs / 60.0, 1)))
    minutes = round(sum(v for _k, v in parts), 1)

    # ---- 落地路径：本 Run 全部已登记产物 ----
    paths = [a.path.replace("\\", "/") for a in run.artifacts.all().order_by("id")]

    task_id = (intent or receipt or void).task_id if (intent or receipt or void) else \
        (run.params or {}).get("task_id", "")

    # ---- R57：已回填时，**receipt 行才是回填值的真相源** ----
    # 此前本端点只返回平台「预填建议值」（desensitize/anomaly/note 是硬编码默认），
    # 于是「查看台账」看到的是**建议**，不是**本人实际确认并落库的内容** —— 回填闭环
    # 在最后一步「看结果」上失真。这里显式分两段：
    #   prefill  = 平台可重算的建议值（供「尚未回填」时预填表单用）
    #   receipt  = 已落库的实际回填值（供「已回填」时只读展示用）
    # 两者不混：未回填时 receipt 为 None。
    actual = None
    if receipt is not None:
        actual = {
            "id": receipt.id,
            "task_id": receipt.task_id,
            "date": str(receipt.date),
            "platform": receipt.platform,
            "mode": receipt.mode,
            "query": receipt.query,
            "count": receipt.count,
            "minutes": receipt.minutes,
            "purpose": receipt.purpose,
            "path": receipt.path,
            "account": receipt.account,
            "operator": receipt.operator,
            "desensitize": receipt.desensitize,
            "anomaly": receipt.anomaly,
            "note": receipt.note,
            "violation": bool(receipt.violation),
            "created_at": receipt.created_at.isoformat() if receipt.created_at else "",
        }

    return Response({
        "run_id": run.id,
        "task_id": task_id,
        "has_intent": intent is not None,
        "has_receipt": receipt is not None,
        # R56：作废也算「已闭环」——登记了但采集从未执行，如实闭合而非悬挂。
        "has_void": void is not None,
        "void_reason": void.anomaly if void else "",
        "node_status": node.status if node else "PENDING",
        "prefill": {
            "task_id": task_id,
            "date": str((intent or receipt or void).date) if (intent or receipt or void) else "",
            "platform": (intent.platform if intent else
                         (run.params or {}).get("platform", "")),
            "mode": (intent.mode if intent else (run.params or {}).get("mode", "")),
            "query": (intent.query if intent else
                      (run.params or {}).get("query", "")),
            "count": count,
            "minutes": minutes,
            "minutes_breakdown": [{"stage": k, "minutes": v} for k, v in parts],
            "purpose": (intent.purpose if intent else ""),
            "path": "；".join(paths),
            "account": (intent.account if intent else ""),
            "operator": (intent.operator if intent else "本人"),
            "desensitize": "评论去昵称/头像；账号名代号化（creator_hash）；仅存作品字段与互动数",
            "anomaly": "无",
            "note": "",
        },
        # 已回填时的实际落库值（真相源）；未回填为 None。
        "receipt": actual,
        "content_files": content_files,
        "readonly": True,
    })


@api_view(["GET"])
def compliance_quota(request):
    """GET /api/compliance/quota?platform= —— 频次余量。"""
    platform = request.GET.get("platform", "douyin")
    freq = compliance.check_frequency(platform, 1, 1)
    return Response({"platform": platform, **freq})


@api_view(["GET"])
def compliance_breakers(request):
    """GET /api/compliance/breakers —— 熔断状态与倒计时。"""
    rows = []
    for br in CircuitBreaker.objects.order_by("-updated_at")[:20]:
        left = 0
        if br.cool_until:
            from django.utils import timezone
            left = max(0, int((br.cool_until - timezone.now()).total_seconds()))
        rows.append({"platform": br.platform, "month_bucket": br.month_bucket,
                     "fail_count": br.fail_count, "state": br.state,
                     "cooldown_remaining_sec": left})
    return Response(rows)


@api_view(["POST"])
def compliance_thaw(request):
    """POST /api/compliance/breakers/thaw —— 月度解冻（需人工确认，confirm=true）。"""
    if not request.data.get("confirm"):
        return _409({"reason_code": "need_confirm",
                     "reason_text": "月度解冻需人工确认：confirm=true"})
    br = compliance.breaker_month_thaw(request.data.get("platform", "douyin"))
    return Response({"platform": br.platform, "state": br.state})


@api_view(["GET"])
def node_detail(request, task_id):
    task = get_object_or_404(orchestrator.NodeTask, pk=task_id)
    return Response(NodeTaskSerializer(task).data)


@api_view(["GET"])
def node_labels_view(request):
    """GET /api/node-labels —— 业务节点命名 + T1–T4 任务卡定义（用户视角）。

    前端用它把 N0/N3 这类工程编号翻译成业务步骤名（§9.4.1「节点是工程视角，
    任务是用户视角」）。一次取全量，避免逐节点请求。
    """
    return Response(node_labels.labels_bundle())


@api_view(["GET"])
def task_templates(request):
    """GET /api/task-templates —— T1–T4 四张任务卡 + 各自频次余量。

    频次余量来自 compliance.check_frequency（同一真相源），随卡返回：
      weekly_used / weekly_max / remaining / reset_at（下次重置时刻）

    R17（欠缺点 2）：pending 卡若已有业务实测回执（台账 CSV + 库合并口径），
    追加 biz_tested 证据与 status_detail 真实文案，纠正「待实测」的过期展示——
    不是「没实测」，是「实测走了 scripts 侧、平台变体未接入」。
    """
    cards = []
    for tpl in node_labels.TASK_TEMPLATES:
        freq = compliance.check_frequency(tpl["platform"], 1, 1)
        card = {
            **tpl,
            "quota": {
                # kind="frequency"：P2 配额模型泛化后新增的类型标记。
                # **其余字段与 P1 一字未改**（展示零变化）。
                "kind": quota_model.KIND_FREQUENCY,
                "platform": tpl["platform"],
                "weekly_used": freq["weekly_used"],
                "weekly_max": freq["weekly_max"],
                "remaining": max(0, freq["weekly_max"] - freq["weekly_used"]),
                "reset_at": _week_reset_iso(),
                "blocks": freq["blocks"],
                "warns": freq["warns"],
            },
        }
        hits = [r for r in stage_agg._merged_receipts()
                if r["platform"] == tpl["platform"] and r["mode"] == tpl["mode"]]
        if hits:
            card["biz_tested"] = {"runs": len(hits), "items": sum(r["count"] for r in hits)}
            if card["status"] != "ready":
                card["status_text"] = "业务已实测·接入中"  # 替换过期的「待 P1 实测」
                card["status_detail"] = (
                    f"业务已实测 {len(hits)} 次（scripts 侧，共 {sum(r['count'] for r in hits)} 条）· "
                    "平台变体随 M2/M3 适配器接入后开放")
        cards.append(card)
    # P2：T5 任务卡（再生产轨道 R · 预算型配额：美元/月 + GPU-min/日）。
    # **追加**在 T1–T4 之后——T1–T4 的卡片内容一个字段都没改（零变化）。
    # T5 用 `lane="R"` 自报轨道，前端据此把它挡在「采集任务」网格之外。
    cards.append(quota_model.t5_task_card())
    return Response({"tasks": cards})


@api_view(["GET"])
def stage_progress(request):
    """GET /api/stage-progress —— P0–P6 实况聚合（R17：欠缺点 1）。

    替代前端 STAGE_FACTS 硬编码（原 P1 恒写「待开工」的假进度）。事实来自台账
    合并口径 + 对标池 CSV + N4.5 批次报告；P1 有实跑信号即标 IN_PROGRESS。
    """
    return Response(stage_agg.aggregate())


@api_view(["GET"])
def review_reports(request):
    """GET /api/review/reports —— N4.5 批次报告只读回看（R17：欠缺点 3 的页面入口）。

    只扫描 output/review 已落盘报告（stats/findings 摘要），**不含三档决议流**——
    approve/partial/revise/reject 决议端点是 M2 的 B-2/B-3，此处仅解决「零入口」。
    """
    return Response({"reports": stage_agg._review_batches(), "readonly": True,
                     "note": "只读回看 · 三档决议流 M2（B-2/B-3）接入"})


@api_view(["POST"])
def run_analyze(request, run_id):
    """POST /api/runs/{id}/analyze —— 发起 N4.5 产物分析（R25）。

    按既有六段链路执行：两份 jsonl → 统计 → 两段式分析 → 报告 → 证据回查 → 待确认。
    缺输入（还没收产物）时返回 409 + 可读原因，而不是静默失败。

    **冻结规则（2026-11-14）**：本 Run 的 N4.5 报告已产出时，默认**拒绝重跑**
    （409 report_exists）——重跑会覆盖既有 findings/stats/review_request 并连带
    改写批次目录产物，列表页一键误触代价太大。需要重跑时传 `force: true`
    （显式入口：批次报告列表的「重跑分析」按钮，带二次确认）。
    """
    run = get_object_or_404(Run, pk=run_id)
    mode = request.data.get("mode") or "llm"
    if mode not in ("llm", "rule", "auto"):
        mode = "llm"
    if not request.data.get("force"):
        summary = analyzer_runner.report_summary(analyzer_runner.batch_name(run))
        if summary.get("available"):
            return _409({
                "reason_code": "report_exists",
                "reason_text": (f"N4.5 报告已产出（{summary.get('generated_at') or '时间未知'}｜"
                                f"{summary.get('mode') or '模式未知'}｜{summary.get('findings_count')} 条结论）"
                                f"，入口已冻结；确需重跑请在批次报告处显式执行。"),
                "report": summary,
            })
    result = analyzer_runner.start(run, mode=mode)
    if not result.get("started"):
        return _409(result)
    return Response(result, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
def run_analyze_status(request, run_id):
    """GET /api/runs/{id}/analyze-status —— 分析进度（前端轮询）。

    phase: idle（未发起）→ analyzing（执行中）→ done / failed / cancelled
    done 时带 headline / findings_count / validation / report_url。
    进行中额外带 progress_stage / progress_text——由 analyzer 自己的 stdout 标记
    解析而来（[1/2] / [2/2]），是**真实阶段信号**，不是前端臆造的进度。
    """
    get_object_or_404(Run, pk=run_id)
    return Response(analyzer_runner.status(run_id))


@api_view(["POST"])
def run_analyze_cancel(request, run_id):
    """POST /api/runs/{id}/analyze-cancel —— 取消正在进行的 N4.5 分析（阶段 2，L-5）。

    只终止平台自己起的 analyzer 子进程；不影响用户的调试浏览器或其他进程。
    取消后前端停表、清理定时器，不留下悬挂任务。
    """
    get_object_or_404(Run, pk=run_id)
    result = analyzer_runner.cancel(run_id)
    return Response(result)


@api_view(["GET"])
def review_report_download(request, batch):
    """GET /api/review/reports/{batch}/download —— 报告下载（默认 review_request.md）。

    只允许该批次目录下的三份已知产物（review_request.md / findings.json / stats.json），
    批次名与解析后的路径都做逃逸校验——不接受调用方传任意文件路径。
    """
    filename = request.GET.get("file", "review_request.md")
    p = analyzer_runner.report_path(batch, filename)
    if p is None:
        raise Http404("报告不存在")
    ctype = "application/json; charset=utf-8" if filename.endswith(".json") \
        else "text/markdown; charset=utf-8"
    resp = FileResponse(p.open("rb"), as_attachment=True, filename=f"{batch}-{filename}",
                        content_type=ctype)
    return resp


@api_view(["GET"])
def review_report_detail(request, batch):
    """GET /api/review/reports/{batch} —— N4.5 批次报告只读详情（阶段 2，方案 §3.5）。

    返回同一批次的 meta / stats / stage1 / stage2 / validation / 时效性 / 下载信息，
    前端据此渲染**结构化 HTML**——不执行 Markdown 中的 HTML，也不在前端重算数字。

    安全与口径：
      - 批次名净化 + 解析后路径必须仍在 output/review 内（与下载端点同一套判定）；
      - 只读 analyzer 已落盘的 findings.json，不重新统计、不重新回查、不重新判时效性；
      - 报告缺失 / 结构损坏 → 返回真实错误（404 / 422），不返回空报告伪装成功。
    """
    detail = analyzer_runner.report_detail(batch)
    if not detail.get("ok"):
        code = status.HTTP_404_NOT_FOUND \
            if detail.get("reason_code") == "report_missing" \
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        return Response(detail, status=code)
    return Response(detail)


@api_view(["GET"])
def analysis_exclusions(request):
    """GET /api/analysis/exclusions —— 排除词登记表（最终方案 v1.0 §一③采集源头防再进）。

    T1 触发流在「确认参数」步对关键词做命中检查：命中已登记技术测试词时警示，
    需用户显式确认才放行。只读，与 analyzer 的剔除共用同一份 JSON。
    """
    import json as _json
    from pathlib import Path as _Path
    # 登记代码相邻（scripts/06_analyzer/），用代码位置定位而非 WORKSPACE_ROOT——
    # 测试会 override WORKSPACE_ROOT，但登记表只有仓库里这一份。
    reg_p = _Path(__file__).resolve().parents[2] / "scripts" / "06_analyzer" / "exclusion_registry.json"
    try:
        reg = _json.loads(reg_p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        reg = {"version": 0, "entries": []}
    return Response({"keywords": [e.get("keyword", "") for e in reg.get("entries", [])],
                     "policy": reg.get("policy", "")})


@api_view(["POST"])
def review_groups_lock(request, batch):
    """POST /api/review/reports/{batch}/groups/lock —— 人工确认锁定分组（最终方案 v1.0 §2.4）。

    幂等：已锁同指纹返回 unchanged=True。锁定后同一输入再分析复用本分组，
    下游纯代码 → 数字逐字节可复现。这是**生产闸门**，不是 M2 三档决议流。
    """
    try:
        res = analyzer_runner.lock_groups(batch, operator=request.data.get("operator", "本人"))
    except analyzer_runner.ReportError as e:
        return _409({"reason_code": e.reason_code, "reason_text": e.text})
    return Response(res)


@api_view(["POST"])
def review_groups_relock(request, batch):
    """POST /api/review/reports/{batch}/groups/relock —— 解除锁定（需 confirm=true）。

    清锁后批次回到「待确认分组」；之后再分析走新 GROUP（新 candidate），不静默复用。
    """
    if not request.data.get("confirm"):
        return _409({"reason_code": "need_confirm",
                     "reason_text": "解除锁定需人工确认：confirm=true"})
    try:
        res = analyzer_runner.unlock_groups(batch)
    except analyzer_runner.ReportError as e:
        return _409({"reason_code": e.reason_code, "reason_text": e.text})
    return Response(res)


@api_view(["GET"])
def browser_preflight(request):
    """GET /api/browser/preflight —— 采集任务启动前的浏览器与登录态预检。

    R21：默认 `auto_launch=0/不传` 时**只探测不启动**（只读语义，供页面加载时展示）；
    传 `auto_launch=1` 才会自动拉起调试浏览器并等待就绪。
    """
    auto = request.GET.get("auto_launch", "0") in ("1", "true", "True")
    return Response(browser_manager.preflight_for_collect(auto_launch=auto))


@api_view(["POST"])
def browser_ensure(request):
    """POST /api/browser/ensure —— 显式确保调试浏览器可用（自动拉起 + 等就绪 + 登录自愈）。

    供前端「启动 N3 采集」前置调用，或用户在错误面板点「重新启动浏览器」时调用。
    返回字段见 `browser_manager.ensure_browser()`；`qr_required=True` 表示需扫码。
    """
    return Response(browser_manager.ensure_browser(auto_launch=True))


@api_view(["GET"])
def browser_login_check(request):
    """GET /api/browser/login-check —— 轻量登录态轮询（前端扫码等待用）。

    返回 {state, login_ok, persisted, detail}；`login_ok=true` 即关键 cookie 齐全，
    前端据此**自动继续**刚才被拦截的采集启动，无需用户点按钮。
    """
    return Response(browser_manager.login_check())


# ---------------------------------------------------------------------------
# N5「派生指标与候选清单」交付物（R26 阶段 1 产物的只读出口）
#
# 归属：Run 列表的 N5 节点。批次与 N4.5 报告同源（Run.params.task_id），
# 只认三份已知文件；不注册 Artifact、不改节点状态、不重算任何指标。
# ---------------------------------------------------------------------------

@api_view(["GET"])
def run_n5_derive(request, run_id):
    """GET /api/runs/{id}/n5/derive —— N5 交付物全量（弹层数据源）。

    返回三份文件的中文名 / 说明 / 行数 / 下载与行级预览链接，以及汇总 JSON
    的六个分段（口径 / 审计 / 集合级指标 / 时间窗 / 候选统计 / 校验）与
    候选清单原始行。数值一律读汇总 JSON，前后端都不另算结论。
    """
    run = get_object_or_404(Run, pk=run_id)
    return Response(n5_derive.discover(run))


@api_view(["GET"])
def run_n5_derive_download(request, run_id):
    """GET /api/runs/{id}/n5/derive-download?file=derived|candidates|summary —— 附件下载。

    与 artifact_download / review_report_download 同款安全约束：只认白名单 key，
    解析后路径必须仍位于 output/review 之内，文件不存在返回 404。
    """
    run = get_object_or_404(Run, pk=run_id)
    key = request.GET.get("file", "")
    p = n5_derive.file_path(run, key)
    if p is None:
        raise Http404("N5 交付物不存在")
    ctype = ("application/json; charset=utf-8" if key == "summary"
             else "text/csv; charset=utf-8")
    return FileResponse(p.open("rb"), as_attachment=True, filename=p.name,
                        content_type=ctype)


@api_view(["GET"])
def run_n5_derive_rows(request, run_id):
    """GET /api/runs/{id}/n5/derive-rows?file=&offset=&limit=&q= —— CSV 行级只读预览。

    与 artifact_rows 同款分页/筛选语义（后端逐行扫描，不整文件读入前端）；
    CSV 由 N5 派生脚本产出（utf-8 BOM），故单独走这里而不是 JSONL 的 artifact_rows。
    """
    run = get_object_or_404(Run, pk=run_id)
    try:
        offset = max(0, int(request.GET.get("offset", 0)))
        limit = min(200, max(1, int(request.GET.get("limit", 50))))
    except (TypeError, ValueError):
        offset, limit = 0, 50
    q = (request.GET.get("q") or "").strip()
    return Response(n5_derive.rows(run, request.GET.get("file", ""),
                                   offset=offset, limit=limit, q=q))


# ---------------------------------------------------------------------------
# N5 派生执行（R49，2026-11-24）
#
# 背景：N5 交付物原先只能由**脚本侧手动**跑派生脚本产出，平台只读回看——
# 发起页的 N5 步没有任何动作能推进，用户必须自己去终端敲脚本；
# 且 N5 没有自己的重跑通道（唯一重跑入口在「N4.5 批次报告」区，那是 N4.5 的）。
#
# 这三个端点把「谁来执行」补上（与 N4.5 的 analyze 三件套同款模式）：
#   ① POST /api/runs/{id}/n5/derive/start    发起派生（幂等）
#   ② GET  /api/runs/{id}/n5/derive/status   进度轮询
#   ③ POST /api/runs/{id}/n5/derive/cancel   取消
#
# 路径用 `/n5/derive/start` 子路径而非 `/n5/derive`：后者已是 GET 只读端点
# （同一路径不能按 method 分派两个视图），子路径也与 n6/start、n7/start 惯例一致。
#
# 口径纪律：派生脚本直接复用 analyzer 的 clean 模块，与 N4.5 报告**同源同批**；
# 平台不重算任何集合级指标——产物落盘后仍由 n5_derive 只读呈现。
# ---------------------------------------------------------------------------


@api_view(["POST"])
def run_n5_derive_start(request, run_id):
    """POST /api/runs/{id}/n5/derive —— 发起 N5 派生（生成/重跑候选清单）。

    缺输入（还没收产物）时返回 409 + 可读原因，而不是静默失败。
    **不推进节点状态**：N5 仍是占位节点，产出交付物不改 NodeTask
    （交付物就绪由 RunSerializer.n5.available 表达）。
    """
    run = get_object_or_404(Run, pk=run_id)
    result = n5_runner.start(run)
    if not result.get("started"):
        return _409(result)
    return Response(result, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
def run_n5_derive_status(request, run_id):
    """GET /api/runs/{id}/n5/derive-status —— 派生进度（前端轮询）。

    phase: idle（未发起）→ deriving（执行中）→ done / failed / cancelled
    进行中额外给 progress_stage / progress_text（由派生脚本的真实标记解析）。
    """
    get_object_or_404(Run, pk=run_id)
    return Response(n5_runner.status(run_id))


@api_view(["POST"])
def run_n5_derive_cancel(request, run_id):
    """POST /api/runs/{id}/n5/derive-cancel —— 取消正在进行的派生。

    只终止平台自己起的派生子进程；不影响用户的其他进程。
    """
    get_object_or_404(Run, pk=run_id)
    return Response(n5_runner.cancel(run_id))


# ---------------------------------------------------------------------------
# N6「单条深挖（下载抽帧）」（联调阶段 2）
#
# ① run_n6_select：人工选片闸门——把选定 aweme_id 写进 Run.params（梳理文档 §六 G-2）。
#    候选归属校验在服务端（只接受本 Run 的 N5 候选清单内的 ID）。
# ② run_n6_status：N6 运行情况与交付物（只读；产物来自脚本侧落盘的 manifest）。
# ③ run_n6_frame / run_n6_download：按**序号**回传帧与视频/清单（路径逃逸防护在后端）。
# ---------------------------------------------------------------------------

@api_view(["GET"])
def run_n6_status(request, run_id):
    """GET /api/runs/{id}/n6/status —— N6 运行情况（选片状态 + 交付物 + 帧清单）。"""
    run = get_object_or_404(Run, pk=run_id)
    return Response(n6_deep.discover(run))


@api_view(["POST"])
def run_n6_start(request, run_id):
    """POST /api/runs/{id}/n6/start —— 发起单条深挖（下载 + 抽帧）。

    MediaAdapter 驱动（2026-11-14）：深挖对象取自 `Run.params.selected_aweme_id`
    （人工选片，服务端已校验它在本 Run 的 N5 候选清单内）；执行体是
    `scripts/07_media/fetch_video.py`，由后台线程 + 子进程跑。

    返回 202 {started, aweme_id, status}；前置不满足时 409 + 真实原因码
    （no_selection / no_derived / browser_down …）。
    """
    run = get_object_or_404(Run, pk=run_id)
    result = media_runner.start(run)
    if not result.get("started"):
        return _409({"started": False,
                     "reason_code": result.get("reason_code") or "n6_not_ready",
                     "reason_text": result.get("reason") or "N6 未就绪",
                     "qr_required": bool(result.get("qr_required")),
                     "status": result.get("status")})
    return Response(result, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
def run_n6_exec_status(request, run_id):
    """GET /api/runs/{id}/n6/exec-status —— 深挖**执行态**（阶段 / 进度 / 耗时 / 错误）。

    与 `/n6/status` 分工：后者是**交付物**只读扫描（产物在不在），
    本端点是**执行进程**的状态（跑没跑、跑到第几步）。
    """
    get_object_or_404(Run, pk=run_id)
    return Response(media_runner.status(run_id))


@api_view(["POST"])
def run_n6_cancel(request, run_id):
    """POST /api/runs/{id}/n6/cancel —— 取消正在进行的深挖（真正终止子进程）。"""
    get_object_or_404(Run, pk=run_id)
    return Response(media_runner.cancel(run_id))


@api_view(["POST"])
def run_n6_select(request, run_id):
    """POST /api/runs/{id}/n6/select —— 人工选片（写入 selected_aweme_id）。

    body: {aweme_id: "...", clear: true, operator: "本人"}
    - aweme_id 必须在本 Run 的 N5 候选清单内（否则 409，给真实原因）；
    - 重复选同一条 → 幂等 unchanged=True；
    - clear=true → 清除选片（需调用方显式确认）；**但 N6/N7 已产出时拒绝**
      （409 has_deliverables）——已产出的交付物靠这个键关联 Run，抹掉即成孤儿。
    """
    run = get_object_or_404(Run, pk=run_id)
    try:
        if request.data.get("clear"):
            return Response(n6_deep.clear_selection(run))
        res = n6_deep.select(run, request.data.get("aweme_id", ""),
                             operator=request.data.get("operator", "本人"))
    except analyzer_runner.ReportError as e:
        return _409({"reason_code": e.reason_code, "reason_text": e.text})
    return Response(res)


@api_view(["GET"])
def run_n6_frame(request, run_id):
    """GET /api/runs/{id}/n6/frame?index=N —— 按序号回传某一帧图片（路径由 manifest 决定）。"""
    run = get_object_or_404(Run, pk=run_id)
    try:
        index = int(request.GET.get("index", 0))
    except (TypeError, ValueError):
        index = 0
    p = n6_deep.frame_file(run, index)
    if p is None:
        raise Http404("帧不存在")
    return FileResponse(p.open("rb"), content_type="image/jpeg")


@api_view(["GET"])
def run_n6_download(request, run_id):
    """GET /api/runs/{id}/n6/download?kind=video|manifest —— 深挖视频 / 抽帧清单下载。"""
    run = get_object_or_404(Run, pk=run_id)
    kind = request.GET.get("kind", "")
    p = n6_deep.download_file(run, kind)
    if p is None:
        raise Http404("N6 交付物不存在")
    ctype = "application/json; charset=utf-8" if kind == "manifest" else "video/mp4"
    return FileResponse(p.open("rb"), as_attachment=True, filename=p.name,
                        content_type=ctype)


# ---------------------------------------------------------------------------
# P0 · 服务四探针 + 人工批准记录
# ---------------------------------------------------------------------------

@api_view(["GET"])
def services(request):
    """GET /api/services —— 外部依赖四探针（ComfyUI / rea venv / VLM / API Key）。

    三态：ok / failed / not_configured。**秘钥只报存在性，绝不回显值。**
    缺 Key、缺配置、服务不可达都是**环境前置**，不是业务功能缺陷。
    """
    return Response(service_registry.probe_all())


@api_view(["GET"])
def service_check(request):
    """GET /api/services/check?names=comfyui,rea_venv —— 指定服务的可用性闸。

    供守卫链在启动前调用：不可用时返回 blocked_by（原因码 + 修复指引）。
    """
    names = [n for n in (request.GET.get("names") or "").split(",") if n.strip()]
    return Response(service_registry.require(names))


@api_view(["GET", "POST"])
def decisions(request):
    """GET  /api/decisions —— 人工批准记录列表（可按 gate 过滤）
    POST /api/decisions —— 记录一次批准

    `review_evidence` 为强制子结构：缺失的记录会被标记为「形式批准」
    （is_formal_only=true），不计入有效决策（v3 §12.1 A0）。

    红队 M3：**禁止用本通用端点写 N4.5 决议**——N4.5 有领域层（版本闸门、
    逐论点校验、批名校验），从通用端点写会绕过它，造成「领域层看不到、
    前端看得到」的口径分裂。N4.5 请走 `POST /api/reviews/<batch>/decision`。
    """
    if request.method == "GET":
        qs = Decision.objects.all()
        gate = request.GET.get("gate")
        if gate:
            qs = qs.filter(gate=gate)
        return Response(DecisionSerializer(qs[:200], many=True).data)

    if (request.data or {}).get("gate") == Decision.Gate.N45:
        return Response({
            "blocked": True,
            "reason_code": "n45_requires_domain_endpoint",
            "reason_text": "N4.5 批次决议必须走 POST /api/reviews/<batch>/decision"
                           "（含版本闸门与逐论点校验），不走通用端点",
        }, status=status.HTTP_409_CONFLICT)

    ser = DecisionSerializer(data=request.data)
    if not ser.is_valid():
        return Response({"detail": "Decision 校验失败", "errors": ser.errors},
                        status=status.HTTP_400_BAD_REQUEST)
    # **决策顺序闸门（2026-11-28 修复）**：
    # 批准必须绑定一个**真实存在、正在等待该闸门**的对象——
    # 否则任何一串 hash 都能落一条「批准」，越序批准（N4 先于 N3）与
    # 凭空批准（对象根本不存在）都会被记进批准链，
    # 形式批准率基线与「谁批的哪一版」就此失去意义（v3 §7.2 决策顺序铁律）。
    #
    # **口径（沿用 P1 已锁定的契约，不改其落库语义）**：
    #   · 哈希**对不上**待批对象 → **允许落库**（记录「有人提交过」），
    #     但**绝不推进节点**——`_advance_after_decision` 按哈希匹配，不会误推进；
    #     这正是 P1 既有测试锁定的「不串哈希 → 不误批准」（test_remake_n1_feedback）。
    #   · 越序闸门（**该闸门有**待批对象、但提交的是**另一个闸门**的哈希）
    #     → **409 拒收**：此刻确实存在待批对象，提交者却绑错了对象，
    #     落库会污染批准链；这是「串哈希」而非「重复提交」。
    #   · 无待批对象（重复提交 / 契约测试）→ 允许落库，仍回报状态与下一步。
    obj = ser.save()
    gate = (request.data or {}).get("gate")
    target_hash = (request.data or {}).get("target_hash") or ""
    if gate in (Decision.Gate.N1, Decision.Gate.N2, Decision.Gate.N3,
                Decision.Gate.N4, Decision.Gate.N5, Decision.Gate.N6):
        pending = _pending_gate_nodes(gate)
        # 该闸门自己的待批对象（哈希一致才算对）
        if _hash_matches(pending, target_hash):
            pass                                  # 正常路径
        else:
            # 提交的哈希若命中**别的闸门**的待批节点 → 串闸门 → 拒收
            other = _pending_gate_nodes_for_hash(target_hash)
            if other:
                obj.delete()
                return Response({
                    "blocked": True,
                    "reason_code": "gate_target_mismatch",
                    "reason_text": (
                        "提交的是**别的闸门**的待批对象。%s 闸门当前待批对象：%s；"
                        "你提交的哈希对应：%s。批准必须绑定**该闸门**的真实待批对象——"
                        "串闸门会让批准链失真（v3 §7.2 决策顺序）。" % (
                            gate,
                            "、".join("%s(%s)" % (n.node_key,
                                           (n.progress or {}).get("gate_target_hash", "")[:12])
                                     for n in pending) or "（无）",
                            "、".join("%s" % n.node_key for n in other))),
                    "gate": gate,
                }, status=status.HTTP_409_CONFLICT)
    # **提交后立即推进节点状态**（2026-11-27 修复）：
    # 此前推进只发生在 `GET /remake/status` 里的 `_sync_gate_nodes`，
    # 于是「点提交 N1 复核」后**当次节点状态不变**，用户看不到任何变化
    # （实测：Decision 落库了，但节点仍停在 AWAIT_HUMAN，直到下一次 5s 轮询才动）。
    # 采集轨 N7 promote 是**在同一个请求内**推进的（`card_runner`）——R 链应对齐。
    payload = DecisionSerializer(obj).data
    payload.update(_advance_after_decision(obj))
    return Response(payload, status=status.HTTP_201_CREATED)


def _pending_gate_nodes(gate: str) -> list:
    """正在等待该闸门的 R 链节点（状态 AWAIT_HUMAN 且持有该闸门）。

    判据：节点持有该闸门（按 pipeline 定义查，不靠前端传）+ 状态 AWAIT_HUMAN。
    """
    from .models import NodeTask

    hits = []
    for node in NodeTask.objects.filter(
            status=NodeTask.Status.AWAIT_HUMAN).select_related("run"):
        if node.run.pipeline_key != "remake.h3.local_to_api.v1":
            continue
        try:
            from . import pipeline_definition
            defn = node.run.definition_snapshot or pipeline_definition.load(
                node.run.pipeline_key)
            # `gates_for_node` 返回的是**闸门定义对象**（{"gate": "N3", ...}）
            gate_names = [g.get("gate") for g in
                          (pipeline_definition.gates_for_node(defn, node.node_key) or [])]
        except Exception:  # noqa: BLE001 —— 定义缺失时不猜
            gate_names = []
        if gate in gate_names:
            hits.append(node)
    return hits


def _hash_matches(nodes, target_hash: str) -> bool:
    """待批节点里是否有**目标哈希完全一致**的那个。"""
    for n in nodes:
        if (n.progress or {}).get("gate_target_hash") == target_hash:
            return True
    return False


def _pending_gate_nodes_for_hash(target_hash: str) -> list:
    """任何持有该 target_hash 的待批节点（不限闸门）——用于诊断「你绑错了哪个对象」。"""
    from .models import NodeTask

    hits = []
    if not target_hash:
        return hits
    for node in NodeTask.objects.filter(
            status=NodeTask.Status.AWAIT_HUMAN).select_related("run"):
        if node.run.pipeline_key != "remake.h3.local_to_api.v1":
            continue
        if (node.progress or {}).get("gate_target_hash") == target_hash:
            hits.append(node)
    return hits


def _advance_after_decision(decision) -> dict:
    """决策落库后**立即**把「人已批准」投影到节点状态，并给出下一步指引。

    **真相源仍是 Decision 表**（节点只是它的投影，`remake_views._sync_gate_nodes`）——
    这里只是把「投影」提前到提交这一刻，避免用户干等下一次轮询。

    返回给前端：`advanced`（节点是否推进）、`node_key` / `node_status`、
    `next_action`（**下一步该做什么的人话**）——「提交完不知道该干嘛」是本次要修的核心。
    """
    from . import remake_orchestration, remake_views

    gate = decision.gate
    target_hash = decision.target_hash or ""
    # 找到「承载这个闸门、且目标哈希一致」的 R 链节点
    for run in Run.objects.filter(pipeline_key__contains="remake"):
        changed = remake_views._sync_gate_nodes(run)
        for node in run.nodes.all():
            prog = node.progress or {}
            if prog.get("gate_target_hash") != target_hash:
                continue
            if node.node_key not in changed:
                # **重复提交**（节点已经推进过了）：仍要回报当前状态与下一步，
                # 否则界面只显示「已记录 approve 复核」——用户仍不知道该干嘛。
                if node.status not in (NodeTask.Status.DONE,
                                      NodeTask.Status.FAILED):
                    continue
                return {
                    "advanced": False,
                    "already_applied": True,
                    "node_key": node.node_key,
                    "node_status": node.status,
                    "next_action": remake_views.next_action_for(run, node),
                }
            # **闸门通过后，编排接手后续执行**（R2 → 停在 N2）。
            # 这**不是替人批准**——批准是「人」做的，编排只推进下一个节点。
            remake_orchestration.advance(run)
            run.refresh_from_db(fields=["orchestration", "params"])
            node.refresh_from_db()
            return {
                "advanced": True,
                "node_key": node.node_key,
                "node_status": node.status,
                "next_action": remake_views.next_action_for(run, node),
            }
    return {"advanced": False, "next_action": ""}


@api_view(["GET"])
def decision_baseline(request):
    """GET /api/decisions/baseline —— 形式批准率基线。

    复核痕迹覆盖率 = 有 review_evidence 的批准数 / 批准总数。
    分母为 0 时明确报「无结构化批准记录」，不伪造 0%。
    """
    from .decision_baseline import compute_baseline
    return Response(compute_baseline(limit=int(request.GET.get("limit") or 10)))


# ---------------------------------------------------------------------------
# N7「拉片表与生产 brief」（VVDAdapter，2026-11-14 接入）
# 分工与 N6 同款：
#   /n7/status       交付物只读扫描（骨架/草稿/正式卡/brief 在不在、待核验分布）
#   /n7/exec-status  执行进程状态（跑到哪一步）
#   /n7/draft        GET 拉片表单数据 / POST 人工修订写回（draft CSV + sidecar）
#   /n7/start        发起 init → draft（节点 → AWAIT_HUMAN 待人审）
#   /n7/promote      人工修订后提升为正式卡 + brief（节点 → DONE）
# ---------------------------------------------------------------------------

@api_view(["GET"])
def run_n7_status(request, run_id):
    """GET /api/runs/{id}/n7/status —— N7 运行情况与交付物（只读）。"""
    run = get_object_or_404(Run, pk=run_id)
    return Response(n7_card.discover(run))


@api_view(["GET"])
def run_n7_exec_status(request, run_id):
    """GET /api/runs/{id}/n7/exec-status —— 拉片执行态（阶段 / 进度 / 耗时 / 日志）。"""
    get_object_or_404(Run, pk=run_id)
    return Response(card_runner.status(run_id))


@api_view(["POST"])
def run_n7_start(request, run_id):
    """POST /api/runs/{id}/n7/start —— 发起拉片（init → draft，节点 → AWAIT_HUMAN）。

    前置：已选片 + N6 manifest 已产出；不满足时 409 + 真实原因码
    （no_selection / no_manifest / running）。
    """
    run = get_object_or_404(Run, pk=run_id)
    result = card_runner.start(run)
    if not result.get("started"):
        return _409({"started": False,
                     "reason_code": result.get("reason_code") or "n7_not_ready",
                     "reason_text": result.get("reason") or "N7 未就绪",
                     "status": result.get("status")})
    return Response(result, status=status.HTTP_202_ACCEPTED)


@api_view(["POST"])
def run_n7_cancel(request, run_id):
    """POST /api/runs/{id}/n7/cancel —— 取消正在进行的拉片（真正终止子进程）。"""
    get_object_or_404(Run, pk=run_id)
    return Response(card_runner.cancel(run_id))


@api_view(["GET", "POST"])
def run_n7_draft(request, run_id):
    """GET  /api/runs/{id}/n7/draft —— 拉片表单数据（草稿行 + 语义三列 + 帧图 URL）。
    POST /api/runs/{id}/n7/draft —— 人工修订写回（draft CSV 可改列 + sidecar 语义三列）。

    POST body: {rows: [{shot_id, 画面, 景别, ..., variable_slot, reuse_type,
                        original_risk, 待核验}, ...]}
    只按镜号对位更新；待核验值域非法 → 409。
    """
    run = get_object_or_404(Run, pk=run_id)
    if request.method == "GET":
        data = n7_card.draft_rows(run)
        if not data.get("available"):
            raise Http404("拉片草稿不存在（请先发起 N7）")
        return Response(data)
    res = n7_card.save_draft(run, request.data.get("rows") or [])
    if not res.get("saved"):
        return _409({"saved": False, "reason_code": "draft_save_failed",
                     "reason_text": res.get("reason", "保存失败")})
    return Response(res)


@api_view(["GET"])
def run_n7_card(request, run_id):
    """GET /api/runs/{id}/n7/card —— 正式卡（13 列）+ brief 摘要（只读）。

    「已产出」态的主体视图：草稿表单是过程产物，正式卡与 brief 才是交付物，
    两者都要能直接看到内容（不只是下载链接）。
    """
    run = get_object_or_404(Run, pk=run_id)
    data = n7_card.card_rows(run)
    if not data.get("available"):
        raise Http404("正式拉片表尚未产出（请先完成 N7 拉片与提升）")
    return Response(data)


@api_view(["POST"])
def run_n7_promote(request, run_id):
    """POST /api/runs/{id}/n7/promote —— 草稿提升为正式卡 + brief（节点 → DONE）。"""
    run = get_object_or_404(Run, pk=run_id)
    result = card_runner.promote(run)
    if not result.get("started"):
        return _409({"started": False,
                     "reason_code": result.get("reason_code") or "n7_not_ready",
                     "reason_text": result.get("reason") or "N7 未就绪",
                     "status": result.get("status")})
    return Response(result, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
def run_n7_download(request, run_id):
    """GET /api/runs/{id}/n7/download?file=skeleton|draft|sidecar|card|brief|skeleton_brief。"""
    run = get_object_or_404(Run, pk=run_id)
    key = request.GET.get("file", "")
    p = n7_card.download_file(run, key)
    if p is None:
        raise Http404("N7 交付物不存在")
    ctype = ("application/json; charset=utf-8" if p.suffix == ".json"
             else "text/csv; charset=utf-8-sig")
    return FileResponse(p.open("rb"), as_attachment=True, filename=p.name,
                        content_type=ctype)


def _week_reset_iso() -> str:
    """ISO 周下周一 00:00 —— 频次重置时刻（频次按周计，§5.2 规则 2-①）。"""
    from django.utils import timezone as _tz
    now = _tz.localtime()
    monday = now.date() - timedelta(days=now.weekday())
    reset = _tz.make_aware(datetime.combine(monday + timedelta(days=7),
                                             datetime.min.time()), now.tzinfo)
    return reset.isoformat()


# ---------------------------------------------------------------------------
# P2：R 链的配方能力声明 / 自愈白名单 / 自愈审计（**只读**出口）
#
# 这三个端点把「机器做不到什么」与「机器能自己修什么」摆到台面上：
#   - 配方能力声明（unsupported）→ 做方案前先读它；
#   - 自愈白名单（谁维护、允许什么、什么必须人工）→ 审计与追责；
#   - 自愈审计日志 → 每次自动返工都留痕，可导出。
# ---------------------------------------------------------------------------

@api_view(["GET"])
def remake_recipe_capability(request):
    """GET /api/remake/recipe-capability —— 配方能力声明（含三条「不支持」）。"""
    from . import recipe_capability
    key = request.GET.get("recipe_key") or "remake.h3.local_to_api.v1"
    try:
        return Response(recipe_capability.capability_view(key))
    except recipe_capability.RecipeError as exc:
        return Response({"reason_code": exc.code, "detail": exc.detail,
                         "blocked": True}, status=status.HTTP_404_NOT_FOUND)


@api_view(["GET"])
def remake_heal_whitelist(request):
    """GET /api/remake/heal-whitelist —— 自愈白名单（§7.7）+ 禁止自动的类目。"""
    from . import healing
    return Response(healing.whitelist_view())


@api_view(["GET"])
def remake_heal_log(request, run_id):
    """GET /api/runs/{id}/remake/heal-log —— 自愈审计日志（可导出）。"""
    from . import healing
    run = get_object_or_404(Run, pk=run_id)
    return Response({"run_id": run.id, **healing.export_audit(run),
                     "budget": healing.budget_report(run)})


# ---------------------------------------------------------------------------
# P3 · agent B：N7 brief → 创作槽位转换 / 原创风险闸 / 配方版本绑定
#
# 三个端点（**追加**，不改动既有端点）：
#   POST /api/runs/{id}/remake/brief-transform  转换 brief → 槽位 + 覆盖报告，
#                                                 并把三个 ExecutionPlan 字段写进方案；
#                                                 高风险未改写 → 409 + required_evidence
#                                                 （同时把未决项写进 unresolved → 冻结必被拒）；
#   GET  /api/runs/{id}/remake/recipe-version   当前方案引用了哪个配方版本（版本号 + 哈希）；
#   POST /api/runs/{id}/remake/recipe-version   给方案绑定一个已沉淀的配方版本。
#
# **口径**：brief ↔ content_map 是单向有损转换（转换结果带 losy + coverage）；
# 高原创风险 brief 未改写不能生成（v3 §7.2 铁律 5）。
# ---------------------------------------------------------------------------

def _p3_write_plan_revision(run, new_plan, *, reason, changed_by="P3-B"):
    """把新方案写成**新的 PlanRevision**（旧方案不被改写）。

    口径与 `core.remake_views._build_plan` 的 PlanRevision 语义一致：
      · revision + 1；`supersedes_plan_sha256` 指向被取代的那一版；
      · 旧 plan 的 Decision **永久有效于旧 plan**，只把被作废的 id 列进
        `invalidated_decision_ids`（不删不改任何 Decision 行）；
      · 方案内容变了 → `plan_sha256` 必须重算（否则冻结闸报 plan_hash_mismatch）。
    """
    from pathlib import Path

    from .models import Artifact, Decision
    from .schema_loader import canonical_hash, validate_schema

    art = Artifact.objects.filter(run=run, type="plan").order_by("-id").first()
    old_plan = dict(((art.meta or {}).get("plan") or {})) if art else {}
    old_hash = old_plan.get("plan_sha256") or ""

    plan = dict(new_plan)
    plan["revision"] = int(old_plan.get("revision") or 1) + (1 if old_hash else 0)
    plan["supersedes_plan_sha256"] = old_hash or None
    plan["revision_reason"] = reason
    plan["changed_by"] = changed_by
    invalidated = []
    if old_hash:
        invalidated = [d.id for d in Decision.objects.filter(
            gate__in=[Decision.Gate.N1, Decision.Gate.N2, Decision.Gate.N3],
            target_hash=old_hash)]
    plan["invalidated_decision_ids"] = invalidated
    plan.pop("__state__", None)
    plan.pop("__artifact_id__", None)
    plan.pop("__download_url__", None)
    plan["plan_sha256"] = canonical_hash(plan)
    validate_schema("execution_plan", plan)

    run_dir = Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%d" % run.id)
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / ("execution_plan_r%d.json" % plan["revision"])
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        rel = path.resolve().relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        rel = path.as_posix()
    new_art = Artifact.objects.create(run=run, node_task=None, type="plan", path=rel,
                                     checksum=plan["plan_sha256"],
                                     status=Artifact.Status.DRAFT,
                                     meta={"plan": plan, "state": "draft"})
    # **同步 R4 节点的待批对象**（2026-11-28 修正）：
    # 方案内容变了 → N3 要批准的**对象**也变了。此前只写新的 plan artifact，
    # R4 节点的 `draft_plan_sha256` / `gate_target_hash` 仍指向**旧**方案 →
    # 人按旧哈希批了 N3，冻结闸却拿新方案去比对 → 报 `n3_not_approved`，
    # 而人明明刚批过（实测 Run#118）。**批准对象必须与冻结对象是同一份。**
    try:
        from core.models import NodeTask
        n4 = NodeTask.objects.filter(run=run, node_key="R4").first()
        if n4 is not None:
            prog = dict(n4.progress or {})
            prog["draft_plan_sha256"] = plan["plan_sha256"]
            prog["gate_target_hash"] = plan["plan_sha256"]
            prog["plan_revision"] = plan.get("revision")
            n4.progress = prog
            n4.save(update_fields=["progress", "updated_at"])
    except Exception:  # noqa: BLE001 —— 同步失败不该阻断方案落库
        pass
    return new_art, plan


def _p3_current_plan(run):
    """当前方案（最新一份 plan artifact）。"""
    from .models import Artifact
    art = Artifact.objects.filter(run=run, type="plan").order_by("-id").first()
    if art is None:
        return None, None
    return art, dict((art.meta or {}).get("plan") or {})


@api_view(["POST"])
def remake_brief_transform(request, run_id):
    """POST /api/runs/{id}/remake/brief-transform —— N7 brief → 创作槽位 + 覆盖报告。

    body: `{"brief_path": "output/cards/.../xxx_confirmed_brief.json"}`
          （缺省取 `Run.params.brief_path`）

    行为：
      1. 读 brief → `core.creative_slots.transform` → 槽位 + 覆盖报告（有损可见）；
      2. `core.original_risk.assess` → 原创风险闸；
      3. 把 `source_brief_sha256` / `brief_transformer_version` /
         `brief_transform_report_sha256` 写进 ExecutionPlan（**新的 revision**）；
      4. 高风险未改写 → 未决项进 `unresolved` → **冻结必被拒**（409）。

    响应：
      · 放行 → 200 `{ok, lossy, coverage, slots, report, plan_sha256, ...}`
      · 阻断 → 409 `{blocked, reason_code: original_risk_not_rewritten,
                    required_evidence, ...}`
    """
    from pathlib import Path

    from . import creative_slots, original_risk
    from .models import Artifact

    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return _409({"blocked": True, "reason_code": "not_a_remake_run",
                     "reason_text": "Run#%d 不是 R 链 Run" % run.id})
    data = request.data or {}
    rel_path = (data.get("brief_path")
                or (run.params or {}).get("brief_path") or "").strip()
    if not rel_path:
        return _409({"blocked": True, "reason_code": "brief_path_required",
                     "reason_text": "需要 brief_path（或 Run.params.brief_path）"})
    p = Path(rel_path)
    if not p.is_absolute():
        p = Path(settings.WORKSPACE_ROOT) / rel_path
    if not p.is_file():
        return _409({"blocked": True, "reason_code": "brief_missing",
                     "reason_text": "brief 文件不存在：%s" % p})
    try:
        brief = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        return _409({"blocked": True, "reason_code": "brief_invalid_json",
                     "reason_text": "%s: %s" % (p, exc)})

    try:
        result = creative_slots.transform(brief)
    except creative_slots.BriefTransformError as exc:
        return _409({"blocked": True, "reason_code": exc.code,
                     "reason_text": exc.detail})

    risk = original_risk.assess(brief)
    report = result["report"]

    # —— 覆盖报告落盘 + 登记（可追溯）——
    run_dir = Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%d" % run.id)
    run_dir.mkdir(parents=True, exist_ok=True)
    report_path = run_dir / "brief_transform_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                            encoding="utf-8")
    try:
        report_rel = report_path.resolve().relative_to(
            Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        report_rel = report_path.as_posix()
    Artifact.objects.filter(run=run, type="brief_transform_report",
                            path=report_rel).delete()
    Artifact.objects.create(run=run, node_task=None, type="brief_transform_report",
                             path=report_rel, checksum=creative_slots.canonical_hash(report),
                             status=Artifact.Status.OK,
                             meta={"coverage": report["coverage"], "lossy": True,
                                   "transformer_version": report["transformer_version"],
                                   "missing_count": len(report["missing"])})

    payload = {
        "ok": not risk["blocking"],
        "lossy": True,
        "coverage": report["coverage"],
        "coverage_detail": report["coverage_detail"],
        "missing": report["missing"],
        "report_path": report_rel,
        "report_sha256": creative_slots.canonical_hash(report),
        "transformer_version": report["transformer_version"],
        "slots": result["slots"],
        "report": report,
        "original_risk": original_risk.gate_view(brief),
    }

    # —— 写进 ExecutionPlan（三个字段 + unresolved）——
    art, plan = _p3_current_plan(run)
    if plan is None:
        payload["plan"] = None
        payload["note"] = "尚无执行方案（先跑 R4 定稿）；转换结果已落盘，方案产出后再绑定"
        if risk["blocking"]:
            payload.update({"blocked": True,
                            "reason_code": original_risk.BLOCK_CODE,
                            "reason_text": original_risk.summarize(risk),
                            "required_evidence": risk["required_evidence"]})
            return Response(payload, status=status.HTTP_409_CONFLICT)
        return Response(payload)

    new_plan = creative_slots.attach_to_plan(
        plan, result, brief_path=rel_path,
        brief_sha256=creative_slots.file_sha256(p))
    # 未决项合并（fail-closed）：高风险未改写 → unresolved 非空 → 冻结必被拒
    items = list(new_plan.get("unresolved") or [])
    seen = {(it.get("code"), it.get("detail")) for it in items}
    for it in original_risk.unresolved_items(brief):
        key = (it.get("code"), it.get("detail"))
        if key in seen:
            continue
        seen.add(key)
        items.append(it)
    new_plan["unresolved"] = items
    _art2, final_plan = _p3_write_plan_revision(
        run, new_plan,
        reason="N7 brief 转换 + 原创风险闸（coverage=%.4f，%s）"
               % (report["coverage"], original_risk.summarize(risk)))
    payload["plan"] = final_plan
    payload["plan_sha256"] = final_plan["plan_sha256"]
    payload["unresolved_count"] = len(final_plan.get("unresolved") or [])

    if risk["blocking"]:
        payload.update({"blocked": True,
                        "reason_code": original_risk.BLOCK_CODE,
                        "reason_text": original_risk.summarize(risk),
                        "required_evidence": risk["required_evidence"],
                        "note": "未决项已写进 ExecutionPlan.unresolved → 冻结闸会拒"
                                "（unresolved_not_empty）"})
        return Response(payload, status=status.HTTP_409_CONFLICT)
    return Response(payload)


@api_view(["GET", "POST"])
def remake_recipe_version(request, run_id):
    """GET/POST /api/runs/{id}/remake/recipe-version —— 方案的配方版本绑定。

    GET  → `{binding: {recipe_version, version_id, sha256, path}, manifest: [...]}`（只读）
    POST → `{"version_id": "remake.h3.local_to_api.v2"}`
            把该版本绑进方案（**新的 revision**），记录版本号 + 内容哈希。
            旧方案不被改写；旧 Run 仍引用旧版本。
    """
    from . import recipe_versioning

    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return _409({"blocked": True, "reason_code": "not_a_remake_run",
                     "reason_text": "Run#%d 不是 R 链 Run" % run.id})
    _art, plan = _p3_current_plan(run)

    if request.method == "GET":
        return Response({
            "binding": recipe_versioning.plan_binding_view(plan or {}),
            "resolved_for_params": recipe_versioning.resolve_for_params(run.params or {}),
            "manifest": recipe_versioning.version_manifest(),
        })

    data = request.data or {}
    version_id = (data.get("version_id") or data.get("recipe_version_id")
                  or recipe_versioning.resolve_for_params(run.params or {})).strip()
    try:
        payload = recipe_versioning.load_version(version_id) if version_id != \
            "remake.h3.local_to_api.v1" else {}
    except recipe_versioning.RecipeVersionError as exc:
        return _409({"blocked": True, "reason_code": exc.code,
                     "reason_text": exc.detail})
    if plan is None:
        return _409({"blocked": True, "reason_code": "plan_not_ready",
                     "reason_text": "尚无执行方案（先跑 R4 定稿）"})
    new_plan = recipe_versioning.bind_to_plan(plan, version_id)
    _art2, final_plan = _p3_write_plan_revision(
        run, new_plan,
        reason="绑定配方版本 %s" % version_id, changed_by="P3-B")
    return Response({
        "bound": True,
        "version_id": version_id,
        "recipe_version": final_plan.get("recipe_version"),
        "sha256": (final_plan.get("recipe_binding") or {}).get("sha256"),
        "path": (final_plan.get("recipe_binding") or {}).get("path"),
        "plan_sha256": final_plan["plan_sha256"],
        "plan": final_plan,
        "note": "配方版本已绑进方案（新的 revision）；旧方案未被改写",
    })


# ---------------------------------------------------------------------------
# P3 · agent A：知识校准流水线（教程 → 技术声明 → 能力档案版本化）
#
# 五个端点（**追加**，不改动既有端点）：
#   GET  /api/calibration/claims      教程抽出的技术声明（含段索引 + 时间码 + 核验状态）
#   GET  /api/calibration/diff        可审 diff（字段级：旧值 / 新值 / 依据声明 / 仓库定位）
#   GET  /api/calibration/versions    已批准的能力档案版本（版本号 + 哈希）
#   GET  /api/calibration/overview    总览（来源、计数、批准记录、Decision 兼容性）
#   POST /api/calibration/propose     跑一次提案（只写候选，**不碰生产档案**）
#   POST /api/calibration/approve     登记人工批准（人名 + 时间 + 理由，缺一不可）
#   POST /api/calibration/apply       应用已批准的变更 → **新建版本文件**
#
# **口径**：能力档案（`rea-video/.../capabilities/models/*.yaml`）是**生产真相源**，
# 本组端点**永不**原地改写它——变更一律走「提案 → diff → 批准 → 新版本」，
# 且 apply 只写 `config/calibration/versions/`。
# ---------------------------------------------------------------------------

def _calibration_error(exc):
    """校准流水线的错误 → 409（fail-closed：被拒就是被拒，不当成功）。"""
    return _409({"blocked": True, "reason_code": exc.code,
                 "reason_text": exc.detail})


@api_view(["GET"])
def calibration_claims(request):
    """GET /api/calibration/claims —— 技术声明（含证据与核验状态，只读）。"""
    from .calibration import knowledge_source, tech_claims

    try:
        src = knowledge_source.KnowledgeSource.load()
    except Exception as exc:  # noqa: BLE001
        return _409({"blocked": True, "reason_code": "knowledge_source_unavailable",
                     "reason_text": str(exc)})
    claims = tech_claims.extract_claims(src)
    view = tech_claims.claims_view(claims, source=src)
    view["source"] = {
        "bvid": src.bvid, "asr_file": src.asr_file, "asr_sha256": src.asr_sha256,
        "segments": len(src.segments), "duration_s": src.duration,
        "ocr_file": src.ocr_file, "ocr_status": src.ocr_status,
        "ocr_items": len(src.ocr_items),
    }
    return Response(view)


@api_view(["GET"])
def calibration_diff(request):
    """GET /api/calibration/diff —— 可审 diff（字段级，只读）。

    `?pipeline_id=xxx` 指定流水线；缺省取最近一次。
    """
    from .calibration import capability_review

    try:
        pid = request.GET.get("pipeline_id") or None
        view = capability_review.calibration_view(pipeline_id=pid)
        if not view.get("latest_pipeline"):
            return Response({"changes": [], "note": "尚无提案，先 POST /api/calibration/propose"})
        body = capability_review.diff(view["latest_pipeline"])
        return Response(body)
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", "diff_unavailable")
        return _409({"blocked": True, "reason_code": code,
                     "reason_text": getattr(exc, "detail", str(exc))})


@api_view(["GET"])
def calibration_versions(request):
    """GET /api/calibration/versions —— 已批准的能力档案版本（版本号 + 哈希）。"""
    from .calibration import capability_review

    profile = request.GET.get("profile") or "video"
    version = request.GET.get("version")
    ref = capability_review.version_ref(profile, int(version) if version else None)
    return Response({"versions": capability_review.list_versions(profile),
                     "current": ref,
                     "note": "能力档案按版本引用；生产档案原件永远不被改写"})


@api_view(["GET"])
def calibration_overview(request):
    """GET /api/calibration/overview —— 总览（只读）。"""
    from .calibration import capability_review

    return Response(capability_review.calibration_view())


@api_view(["POST"])
def calibration_propose(request):
    """POST /api/calibration/propose —— 跑一次知识校准，产出**候选变更**。

    body（均可选）：`{"asr_file": ..., "ocr_file": ..., "bvid": ..., "ocr_dirs": [...]}`

    **只写候选**，生产能力档案一个字节都不变。
    """
    from .calibration import capability_review

    data = request.data or {}
    try:
        rec = capability_review.propose(
            asr_file=data.get("asr_file") or None,
            ocr_file=data.get("ocr_file") or None,
            bvid=data.get("bvid") or None,
            ocr_dirs=data.get("ocr_dirs") or None,
            pipeline_id=data.get("pipeline_id") or None)
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", "propose_failed")
        return _409({"blocked": True, "reason_code": code,
                     "reason_text": getattr(exc, "detail", str(exc))})
    body = capability_review.diff(rec["pipeline_id"])
    return Response({"pipeline_id": rec["pipeline_id"], "source": rec["source"],
                     "counts": rec["counts"], "diff": body,
                     "note": "候选已落盘；生产档案未被改写"})


@api_view(["POST"])
def calibration_approve(request):
    """POST /api/calibration/approve —— 登记**人工批准**。

    body：`{"diff_id": ..., "operator": ..., "reason": ..., "verdict": "approve",
            "approved_change_ids": [...]}`

    - `operator` / `reason` **缺一不可**（没有批准记录 → apply 一律拒绝）；
    - 批准记录落 `config/calibration/approvals/`；**写库**（Decision 表）需要
      Lead 先加 `Decision.Gate.CAL` 与 `Decision.TargetType.CAPABILITY`，
      在此之前只做文件留痕（见 `decision_compatibility`）。
    """
    from .calibration import capability_review

    data = request.data or {}
    diff_id = (data.get("diff_id") or "").strip()
    if not diff_id:
        return _409({"blocked": True, "reason_code": "diff_id_required",
                     "reason_text": "需要 diff_id"})
    try:
        rec = capability_review.approve(
            diff_id, operator=(data.get("operator") or "").strip(),
            reason=(data.get("reason") or "").strip(),
            verdict=(data.get("verdict") or "approve").strip(),
            approved_change_ids=data.get("approved_change_ids"),
            at=data.get("at") or None)
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", "approval_failed")
        return _409({"blocked": True, "reason_code": code,
                     "reason_text": getattr(exc, "detail", str(exc))})
    return Response({"approval": rec,
                     "decision_compatibility": capability_review.decision_compatibility(),
                     "note": "批准已留痕；apply 才会产生新版本文件"})


@api_view(["POST"])
def calibration_apply(request):
    """POST /api/calibration/apply —— 应用已批准的变更 → **新建版本文件**。

    body：`{"approval_id": ...}`

    fail-closed：未批准 / diff 缺失或被改 / 证据不足 / 目标越界 → 一律 409，
    **生产档案不会被改写**。
    """
    from .calibration import capability_review

    data = request.data or {}
    approval_id = (data.get("approval_id") or "").strip()
    if not approval_id:
        return _409({"blocked": True, "reason_code": "approval_id_required",
                     "reason_text": "需要 approval_id"})
    try:
        ref = capability_review.apply(approval_id,
                                      profile=(data.get("profile") or "video").strip())
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", "apply_failed")
        return _409({"blocked": True, "reason_code": code,
                     "reason_text": getattr(exc, "detail", str(exc))})
    return Response({"applied": True, "capability_version": ref,
                     "note": "已生成新版本文件；生产档案原件未被改写"})


# ---------------------------------------------------------------------------
# T5 准备入口 · L1 来源选择器（P-① + P-④）
#
# 纪律（v3 P1.5「前端不做本地判定」）：
#   候选枚举 / 可用性 / 缺口 / 阻断原因 / 下一步动作**全部**由
#   `core.remake_sources` 算好后返回；前端只呈现。
#
# 安全边界（方案 §七「来源枚举越权」对策）：
#   候选池只含**已登记**的 Artifact，**不扫描工作区任意目录**。
# ---------------------------------------------------------------------------
@api_view(["GET"])
def remake_source_candidates(request):
    """GET /api/remake/sources/candidates —— 枚举已登记的来源候选 + 齐备度。

    返回：
      · `candidates[]` —— 每条带 source / brief / breakdown 三件套齐备度、
        缺口（missing）、下一步动作（next_action）、来源批次溯源（origin）、
        brief 覆盖报告摘要与原创风险闸判定；
      · `material_classes[]` —— 素材级别三值（own / client / public）+ 出网约束说明。
    """
    from . import remake_sources

    try:
        return Response(remake_sources.candidates())
    except Exception as exc:  # noqa: BLE001 —— 枚举失败也不许 500 掉整页
        return Response({"reason_code": "candidates_unavailable",
                         "detail": "%s: %s" % (type(exc).__name__, exc),
                         "candidates": [], "count": 0}, status=status.HTTP_200_OK)


@api_view(["POST"])
def remake_source_readiness(request):
    """POST /api/remake/sources/readiness —— **建 Run 前**的三件套齐备度判定。

    纪律（v3 §11.1 / P1.5「前端不做本地判定」）：态②/态③ 的齐备度必须由后端算——
    尤其 breakdown 是否带 VLM 逐镜描述，前端判不准；前端本地组装会出现
    「填了路径就当有」的口径漂移。

    入参：`{"kind": "local_file"|"bilibili_url", "source_path", "breakdown_path",
            "brief_path", "material_class", "url_or_bvid", "quality"}`
    """
    from . import remake_sources

    try:
        view = remake_sources.readiness_view_for_payload(request.data or {})
    except Exception as exc:  # noqa: BLE001
        return Response({"reason_code": "readiness_unavailable",
                         "detail": "%s: %s" % (type(exc).__name__, exc),
                         "checked_by": "backend"},
                        status=status.HTTP_200_OK)
    return Response(view)


# ---------------------------------------------------------------------------
# T5 准备入口 · P-③：L1 态③ B 站下载
#
# 纪律：
#   · **只读复用** `core.sources.bili_source`（下载 / 幂等键 / ffprobe 双验 /
#     版权提示都在那里，本端点不复制逻辑、不改适配器）；
#   · 幂等：同 BV + 分 P + 画质命中幂等键 → **不产生第二份文件**
#     （响应带 `idempotent_hit: true`）；
#   · **版权提示随产物走**（`license_notice` → `rights_evidence`）：
#     下载 ≠ 获得授权，授权判断仍由人做。
# ---------------------------------------------------------------------------
#: 自动分镜只用于画布回显，不写回人工分镜；200 字包含末尾的省略号。
CANVAS_STORYBOARD_AUTO_MAX_LEN = 200
CANVAS_COMFYUI_URL = "http://127.0.0.1:8188"


def _canvas_breakdown_shots(run) -> dict:
    """画布自动分镜的只读输入：breakdown 镜次 index → 原始镜次记录。

    读不到 / JSON 损坏时返回空表，由逐镜回退文案如实标成「无描述」；
    不能让辅助展示拖垮整个画布端点，更不能拿别的单元描述来补。
    """
    rel = str((run.params or {}).get("breakdown_path") or "").strip()
    if not rel:
        return {}
    path = Path(rel)
    if not path.is_absolute():
        path = Path(settings.WORKSPACE_ROOT) / path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    shots = {}
    for shot in data.get("shots") or []:
        if not isinstance(shot, dict) or shot.get("index") is None:
            continue
        shots[str(shot.get("index"))] = shot
    return shots


def _canvas_storyboard_auto(unit: dict, breakdown_shots: dict) -> str:
    """按 plan 的镜次顺序拼接 VLM 中文描述；不翻译、不补写、不跨镜猜测。

    `shot_range` 仅作为旧方案缺少 `shots` 时的兼容输入。任一镜没有描述，
    只把该镜标成「镜#N（无描述）」，其余镜仍保留真实 breakdown 文本。
    """
    unit = unit if isinstance(unit, dict) else {}
    raw_ids = unit.get("shots")
    shot_ids = list(raw_ids) if isinstance(raw_ids, (list, tuple)) else []
    if not shot_ids:
        shot_range = unit.get("shot_range")
        if isinstance(shot_range, (list, tuple)) and len(shot_range) == 2:
            try:
                start, end = int(shot_range[0]), int(shot_range[1])
                if 0 <= start <= end:
                    shot_ids = list(range(start, end + 1))
            except (TypeError, ValueError):
                shot_ids = []
    # 旧 workflow Artifact 可能已不在当前 plan（例如 Run#118 的 G12/G13）。
    # 没有镜号就不能伪造「镜#N」；明确说明缺的是当前方案镜次，而不是留空冒充已填写。
    if not shot_ids:
        return "（当前方案未列镜次）"
    parts = []
    for shot_id in shot_ids:
        shot = breakdown_shots.get(str(shot_id)) or {}
        vlm = shot.get("vlm") if isinstance(shot, dict) else {}
        desc = (vlm or {}).get("description") if isinstance(vlm, dict) else ""
        desc = desc.strip() if isinstance(desc, str) else ""
        parts.append("镜#%s：%s" % (shot_id, desc) if desc
                     else "镜#%s（无描述）" % shot_id)
    text = "；".join(parts)
    if len(text) > CANVAS_STORYBOARD_AUTO_MAX_LEN:
        # 截断的是展示副本，breakdown 与人工分镜都不改；末尾明确标记未展示完。
        text = text[:CANVAS_STORYBOARD_AUTO_MAX_LEN - 1].rstrip() + "…"
    return text


def _canvas_comfyui_available() -> bool:
    """短时探测画布服务；监控失败只返回 False，绝不让 GET 画布变 500。"""
    from . import comfyui_runner

    try:
        stats = comfyui_runner._get(CANVAS_COMFYUI_URL, "/system_stats", timeout=1.0)
        return isinstance(stats, dict)
    except Exception:  # noqa: BLE001 —— 可用性监控必须 fail-open 于读取端点
        return False


def _canvas_deep_folder(unit_key: str) -> str:
    """逐单元深链用的**专属文件夹名**（ComfyUI 0.45 只支持按文件夹深链）。

    为什么是文件夹而不是文件名：实测 ComfyUI 0.45 前端只有一条工作流深链通道
    ——`?workflows=<文件夹名>`（源码 `useFolderWorkflowsUrlLoader` → 它去
    `workflows/<文件夹名>/` 下找 *.json 并载入画布）。按文件名（`?workflow=`）、
    按 uuid（`#<uuid>`）都**不生效**（实测节点数是默认图，不是目标工作流）。
    所以平台给每个单元在 ComfyUI 用户工作流目录里建一个**专属文件夹**，
    里面放一份同名工作流副本，深链即 `?workflows=<文件夹名>`。

    文件夹名用 ASCII（`R4_<单元>`）：避免中文在 URL 里再叠一层编码，
    同时在 ComfyUI 侧栏里一眼能看出是平台 R4 的单元。
    """
    safe = re.sub(r"[^0-9A-Za-z_.-]+", "_", str(unit_key or "unit"))
    return "R4_%s" % safe


def _canvas_graph_source(path) -> tuple[bytes, float] | None:
    """读一个 workflow JSON 文件，返回 `(原始字节, mtime)`；**没有节点**则返回 None。

    为什么要求「有节点」：有些 Run 的 workflow 产物是空壳（`{"nodes": [], ...}`），
    拿它当深链副本 = 打开一个空画布，用户会以为「工作流坏了」。
    """
    try:
        raw = Path(path).read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001 —— 读不到/不是 JSON 一律当作「没有可用图」
        return None
    nodes = data.get("nodes") if isinstance(data, dict) else None
    if not isinstance(nodes, list) or not nodes:
        return None
    try:
        mtime = Path(path).stat().st_mtime
    except OSError:
        mtime = 0.0
    return raw, mtime


def _canvas_deep_link(unit_key: str, fname: str, src: Path):
    """返回 `(深链 URL, 文件夹名, 是否就绪)`。

    **为什么要平台侧保证副本存在**：ComfyUI 的 `?workflows=` 深链在文件夹不存在时
    **不报错**——它会静默落回默认图（实测 10 个默认节点），用户看不出「没打开」。
    所以每次拉画布时都确保 `workflows/<文件夹>/<文件名>` 里有一份**有节点**的
    workflow；写不进去时 `就绪=False`，前端据此退回站点根并提示，不要给用户一个
    「看起来能用、实际打不开」的链接。

    **副本的来源**：优先用**本次 Run 的** workflow JSON（run 目录里那份，是这次
    执行链的真相）；它是空壳或缺失时，退回 ComfyUI 里已发布的同名文件——那也是
    「这个单元在 ComfyUI 里的工作流」，正是用户要跳过去操作的那份。

    **不覆盖用户在 ComfyUI 里的改动**：副本内容与来源一致 → 什么都不做；
    不一致且**副本更新**（用户改过）→ 保留用户版本；来源更新（R4 重跑过）→ 才重写。
    """
    from . import comfyui_runner

    folder = _canvas_deep_folder(unit_key)
    url = "%s/?workflows=%s" % (CANVAS_COMFYUI_URL, folder)
    try:
        base = comfyui_runner.comfyui_workflows_dir()
        dst = base / folder / fname
        source = _canvas_graph_source(src)
        if source is None:
            source = _canvas_graph_source(base / fname)
        if source is None:
            # 来源没有可用图：把之前留下的**空壳**副本清掉（空画布比没有更误导），
            # 然后如实报「未就绪」——前端会退回站点根并给出 Load 指引。
            try:
                if dst.is_file() and _canvas_graph_source(dst) is None:
                    dst.unlink()
                    # 文件夹空了就一起收掉：ComfyUI 侧栏里别留一堆空文件夹。
                    if not any(dst.parent.iterdir()):
                        dst.parent.rmdir()
            except OSError:
                pass
            return url, folder, False
        raw, src_mtime = source
        if dst.is_file():
            try:
                if dst.read_bytes() == raw:
                    return url, folder, True
                # 副本是**空壳**（0 节点）→ 那不是用户的改动，直接重写。
                # 副本有节点且比来源新 → 用户在 ComfyUI 里改过它，别覆盖。
                if _canvas_graph_source(dst) is not None:
                    if dst.stat().st_mtime >= src_mtime:
                        return url, folder, True
            except OSError:
                pass
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
        return url, folder, True
    except Exception:  # noqa: BLE001 —— 深链就绪与否不该让 GET 画布失败
        return url, folder, False


@api_view(["GET"])
def remake_canvas(request, run_id):
    """GET /api/runs/{id}/remake/canvas —— **画布入口**（可打开、可编辑）。

    返回该 Run 的 workflow 清单 + 每个单元的 ComfyUI 画布打开方式：
      · `canvas_url`：ComfyUI 的站点根（画布在其中打开）；
      · `workflows[]`：单元 → 已发布到 ComfyUI 用户工作流目录的文件名 +
        **逐单元深链** `canvas_deep_url`（`?workflows=<专属文件夹>`，点开就是
        这个单元的工作流页面；ComfyUI 0.45 只支持按文件夹深链，见
        `_canvas_deep_link` 的注释）+ 只读 JSON 入口 `canvas_api_url`；
      · `download_url`：平台自己目录里的受管 JSON（只读回看）。

    **口径（2026-11-30 改）**：用户点「生成视频」直接跳到 ComfyUI 里该单元的
    工作流去操作（调参 / 手动执行）；平台侧出片仍走 R5 单点端点，两条路并存。
    """
    from django.conf import settings

    from . import comfyui_runner, remake_views, storyboard_llm
    from .models import Artifact, Run

    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "reason_text": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_409_CONFLICT)

    run_dir = Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%d" % run.id)
    wf_dir = run_dir / "workflows"
    canvas_root = str(comfyui_runner.comfy_root())
    # **分镜**（2026-11-29）：人工文本仍是生成时的唯一注入来源。
    # 2026-11-30 增加的 storyboard_auto 只是无人工文本时的展示副本，绝不回写 params。
    storyboard = remake_views._storyboard_map(run)
    plan = remake_views._current_plan(run) or {}
    plan_units = {str(u.get("id")): u for u in (plan.get("units") or [])
                  if isinstance(u, dict)}
    breakdown_shots = _canvas_breakdown_shots(run)
    # 每次 GET 共用 brief / LLM 配置；逐单元按内容哈希读缓存，未命中才调模型。
    storyboard_service = storyboard_llm.StoryboardService(
        root=Path(settings.WORKSPACE_ROOT), params=run.params or {})
    # 「已生成」只看本 Run 的样片 Artifact，不看易被重置的 R5 progress。
    # 同单元多轮出片时取最新登记的一条，sample_path 与界面看到的最新产物一致。
    samples_by_unit = {}
    for sample in Artifact.objects.filter(run=run, type="sample_video").order_by("id"):
        sample_unit = str((sample.meta or {}).get("unit") or "")
        if sample_unit:
            samples_by_unit[sample_unit] = sample
    # **出片守卫事实**（2026-11-30 修「界面在骗人」）：
    # 「生成视频」按钮此前只看 generated，**不看 plan 是否冻结 / R4 是否完成**——
    # 于是 R4 被重置成 PENDING 后按钮仍显示可点，点击才报 prev_not_done。
    # 守卫与后端 `_start_node_impl` 同源：plan 冻结 + R4 为 DONE。
    r4_node = run.nodes.filter(node_key="R4").first()
    r4_done = bool(r4_node is not None and r4_node.status == "DONE")
    plan_frozen = bool(plan.get("__state__") == "frozen")
    can_generate = bool(plan_frozen and r4_done)
    generate_block_reason = ""
    if not plan_frozen:
        generate_block_reason = "plan_not_frozen"
    elif not r4_done:
        generate_block_reason = "prev_not_done"
    # 先把每个 workflow 的单元计划与回落文本备好，再**整批**交给分镜服务：
    # 未命中缓存的单元会被合并成一次 LLM 调用（原来是一个单元一次）。
    rows = []
    for art in Artifact.objects.filter(run=run, type="workflow").order_by("id"):
        unit = (art.meta or {}).get("unit") or ""
        unit_key = str(unit)
        unit_plan = plan_units.get(unit_key) or {}
        breakdown_fallback = _canvas_storyboard_auto(unit_plan, breakdown_shots)
        rows.append({
            "art": art,
            "unit": unit,
            "unit_key": unit_key,
            "unit_plan": unit_plan,
            "breakdown_fallback": breakdown_fallback,
        })
    storyboard_results = storyboard_service.for_units([
        {"unit": row["unit_plan"], "breakdown_shots": breakdown_shots,
         "fallback_text": row["breakdown_fallback"]}
        for row in rows
    ])
    items = []
    for row in rows:
        art = row["art"]
        unit_key = row["unit_key"]
        fname = "R链复刻_%s.json" % re.sub(r"[^0-9A-Za-z_.-]+", "_", unit_key)
        wf_src = run_dir / "workflows" / ("%s.json" % unit_key.lower())
        published = wf_src.is_file()
        # **逐单元深链**（2026-11-30）：ComfyUI 0.45 只认 `?workflows=<文件夹>`，
        # 所以平台保证 `workflows/<专属文件夹>/<同名工作流>` 存在，再把该文件夹
        # 的深链给前端——点「生成视频」直接落到**这个单元**的工作流上。
        deep_url, deep_folder, deep_ready = _canvas_deep_link(unit_key, fname, wf_src)
        sample = samples_by_unit.get(unit_key)
        auto_storyboard = storyboard_results.get(unit_key) or {
            "storyboard_auto": row["breakdown_fallback"],
            "storyboard_auto_source": "breakdown_fallback",
            "llm_error": "unit_shots_unavailable",
        }
        items.append({
            "unit": row["unit"],
            "frames": (art.meta or {}).get("frames"),
            "layout": (art.meta or {}).get("layout"),
            "sha256": art.checksum,
            "path": art.path,
            # ComfyUI 画布里打开（用户可编辑）
            "canvas_filename": fname,
            "canvas_open_url": "http://127.0.0.1:8180" if False else
                               "http://127.0.0.1:8188",
            # **逐单元深链**（2026-11-30）：点开就是**该单元**在 ComfyUI 里的
            # 工作流页面（`?workflows=<专属文件夹>`），不再落到站点根让人自己找。
            "canvas_deep_url": deep_url,
            "canvas_deep_folder": deep_folder,
            "canvas_deep_ready": deep_ready,
            "canvas_api_url": "/api/userdata?dir=workflows&filename=%s" % fname,
            # **该单元是否还在当前方案里**（2026-11-30）：历史遗留的 workflow
            # Artifact（例：Run#118 的 G12/G13，当前方案只有 11 个单元）仍然
            # 留在库里——**产物不可变**，但它们**已经不属于当前方案**，
            # 不该再被「生成视频」（跑它没有对应的单元与成本口径）。
            "in_current_plan": unit_key in plan_units,            "canvas_dir": str(comfyui_runner.comfyui_workflows_dir()),
            "published": published,
            # 平台侧只读回看
            "download_url": "/api/artifacts/%d/download" % art.id,
            # 人工分镜原样返回（英文也不翻译）；自动分镜另字段给前端作无人工时的回显。
            "storyboard": storyboard.get(unit_key, ""),
            # LLM 按 brief 生成；失败时仍保留上一版 breakdown 事实拼接并给出处与原因。
            "storyboard_auto": auto_storyboard["storyboard_auto"],
            "storyboard_auto_source": auto_storyboard["storyboard_auto_source"],
            "llm_error": auto_storyboard["llm_error"],
            # 出片事实与产物路径：前端据此区分「生成视频 / 重新出片」。
            "generated": sample is not None,
            "sample_path": sample.path if sample is not None else "",
            # 出片守卫事实（与后端 `_start_node_impl` 同源）：
            # plan 冻结 + R4 完成才可点「生成视频」；未满足时前端置灰并显示原因。
            "plan_frozen": plan_frozen,
            "plan_state": plan.get("__state__") or "draft",
            "r4_done": r4_done,
            "can_generate": can_generate,
            "generate_block_reason": generate_block_reason,
        })
    return Response({
        "run_id": run.id,
        "comfyui_root": canvas_root,
        "comfyui_available": _canvas_comfyui_available(),
        "workflows": items,
        "count": len(items),
        "storyboard_llm": storyboard_service.meta(),
        # 全量分镜表（一次拿全，前端不必逐项拼）
        "storyboard": storyboard,
        # 2026-11-30：原先那段「画布内容 = 平台生成的 workflow JSON；发布到…
        # 修改后的画布不自动回流…」的长说明已取消——用户要的是「点生成视频直接
        # 跳到 ComfyUI 里这个单元的工作流去操作」，这里只留一句操作指引。
        "note": ("点各行的「生成视频」→ 直接跳到该单元在 ComfyUI 里的工作流，"
                 "可在里面调参并手动执行。"),
    })


@api_view(["GET", "POST"])
def remake_canvas_storyboard(request, run_id):
    """POST /api/runs/{id}/remake/canvas/storyboard —— **每单元一条创作意图**。

    GET  → 返回全量分镜表（`Run.params["storyboard"]`）；
    POST → `{"unit": "G1", "text": "分镜描述"}` 保存 / 清除某个单元的分镜。

    纪律：
      · **原样存**——平台不美化、不推断、不替人编（写进去什么，生成时就是什么）；
      · `unit` 必须存在于**当前方案**的 units 里，否则 400 `unit_not_in_plan`
        （不许往不存在的单元上挂意图）；
      · `text` 超长（> 500 字符）→ 400 `storyboard_too_long`；
      · `text` 为**空串 = 清除该单元的分镜**（允许，便于清空，不算错误）；
      · 分镜只在**出片时**追加到提示词末尾（不改磁盘上的 workflow，
        故 R4 的 `prompt_workflow_match` 契约校验不受影响）。
    """
    from . import remake_views
    from .models import Run

    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "reason_text": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_409_CONFLICT)

    board = remake_views._storyboard_map(run)
    if request.method == "GET":
        return Response({"run_id": run.id, "storyboard": board,
                         "count": len(board),
                         "max_length": remake_views.STORYBOARD_MAX_LEN})

    data = request.data or {}
    unit_id = str(data.get("unit") or "").strip()
    if not unit_id:
        return Response({"reason_code": "unit_required", "blocked": True,
                         "reason_text": "需要 unit（单元 id）"},
                        status=status.HTTP_400_BAD_REQUEST)
    if "text" not in data:
        return Response({"reason_code": "storyboard_text_required", "blocked": True,
                         "reason_text": "需要 text（分镜文本；空串表示清除）"},
                        status=status.HTTP_400_BAD_REQUEST)
    text = data.get("text")
    if not isinstance(text, str):
        return Response({"reason_code": "storyboard_text_invalid", "blocked": True,
                         "reason_text": "text 必须是字符串"},
                        status=status.HTTP_400_BAD_REQUEST)
    if len(text) > remake_views.STORYBOARD_MAX_LEN:
        return Response({"reason_code": "storyboard_too_long", "blocked": True,
                         "reason_text": "分镜最长 %d 字符（当前 %d）"
                                        % (remake_views.STORYBOARD_MAX_LEN, len(text))},
                        status=status.HTTP_400_BAD_REQUEST)

    # 单元必须在**当前方案**里（不许往不存在的单元上挂意图）
    plan = remake_views._current_plan(run) or {}
    known = {str(u.get("id")) for u in (plan.get("units") or [])}
    if unit_id not in known:
        return Response({"reason_code": "unit_not_in_plan", "blocked": True,
                         "reason_text": "方案里没有单元 %s" % unit_id,
                         "units": sorted(known)},
                        status=status.HTTP_400_BAD_REQUEST)

    board = dict(board)
    cleared = False
    if text.strip():
        board[unit_id] = text          # **原样存**：不 strip、不改写、不美化
    else:
        board.pop(unit_id, None)      # 空串 = 清除
        cleared = True
    params = dict(run.params or {})
    params["storyboard"] = board
    run.params = params
    run.save(update_fields=["params", "updated_at"])
    return Response({"ok": True, "unit": unit_id, "storyboard": board,
                     "cleared": cleared, "count": len(board)})


@api_view(["POST"])
def remake_canvas_storyboard_invalidate(request, run_id):
    """POST /api/runs/{id}/remake/canvas/storyboard/invalidate —— **手动失效失败缓存**。

    body 可选 `{"unit": "G1"}`；不给 unit = 清该 Run 相关的**全部**失败缓存。

    **只删失败结果**（`source != "llm_brief"` 的回落类缓存）：
      · 成功结果是省调用的资产，删了等于让用户重新烧配额 → **一律保留**；
      · 失败结果只是「这次没拿到」（配额 402 / 缺 key / 超时），
        配额恢复后应该能立刻重试——这正是手动失效存在的意义。

    **不动人工分镜**：`Run.params["storyboard"]` 与本端点无关，原样保留。
    """
    from django.conf import settings

    from . import remake_views, storyboard_llm
    from .models import Artifact, Run

    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True,
                         "reason_text": "Run#%d 不是 R 链 Run" % run.id},
                        status=status.HTTP_409_CONFLICT)

    data = request.data or {}
    unit_id = str(data.get("unit") or "").strip()

    root = Path(settings.WORKSPACE_ROOT)
    service = storyboard_llm.StoryboardService(root=root, params=run.params or {})
    if service.brief is None:
        return Response({"reason_code": "brief_unavailable", "blocked": True,
                         "reason_text": "本 Run 没有可用的 brief，自动分镜缓存不存在",
                         "invalidated": 0},
                        status=status.HTTP_409_CONFLICT)

    # 本 Run 的单元集合（按当前方案 + 已登记的 workflow）→ 只碰这些单元的缓存。
    plan = remake_views._current_plan(run) or {}
    plan_units = {str(u.get("id")): u for u in (plan.get("units") or [])
                  if isinstance(u, dict)}
    breakdown_shots = _canvas_breakdown_shots(run)
    workflow_units = []
    for art in Artifact.objects.filter(run=run, type="workflow").order_by("id"):
        key = str((art.meta or {}).get("unit") or "")
        if key and key not in workflow_units:
            workflow_units.append(key)
    unit_ids = [u for u in workflow_units if u in plan_units] or list(plan_units)

    if unit_id and unit_id not in unit_ids:
        return Response({"reason_code": "unit_not_in_plan", "blocked": True,
                         "reason_text": "方案里没有单元 %s" % unit_id,
                         "units": sorted(unit_ids)},
                        status=status.HTTP_400_BAD_REQUEST)

    targets = [u for u in unit_ids if not unit_id or u == unit_id]
    # 缓存键是 sha256：必须用**完全一致**的输入材料重算 → 走模块里的共用装配函数
    # （视图与测试同一条路径，键必然一致）。
    entries = storyboard_llm.build_cache_entries(
        brief=service.brief, unit_ids=targets, plan_units=plan_units,
        breakdown_shots=breakdown_shots,
        fallback_builder=_canvas_storyboard_auto)
    invalidated = storyboard_llm.invalidate_failure_cache_for_units(
        root, brief_sha=service.brief_sha, model=service.model,
        system_prompt=service.system_prompt, entries=entries)
    return Response({"ok": True, "run_id": run.id, "unit": unit_id or "",
                     "invalidated": invalidated,
                     "units": targets})


@api_view(["GET", "POST"])
def remake_risk_evidence(request, run_id):
    """原创风险改写证据（2026-11-28）。

    GET  → 返回**候选**改写证据草稿（基于 brief 已有信息结构化，`to` 留空待人填）；
    POST → 提交（人工确认过的）改写证据 → **写回 brief** → 重跑 R4 让映射生效。

    纪律：
      · 候选草稿**不是**替他编——`swaps[].to` 留空，必须人填；
      · POST 时 `to` 为空的条目**拒绝**（空证据 = 没改写，写进去是伪造）；
      · 写回后 R4 需重跑（plan 哈希会变，N3 要重新批准）。
    """
    from . import original_risk
    from .models import Run

    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return Response({"reason_code": "not_a_remake_run", "blocked": True},
                        status=status.HTTP_409_CONFLICT)
    brief_rel = str((run.params or {}).get("brief_path") or "").strip()
    if not brief_rel:
        return Response({"reason_code": "brief_path_required", "blocked": True,
                         "reason_text": "该 Run 未绑定 brief"}, status=status.HTTP_409_CONFLICT)
    bp = Path(settings.WORKSPACE_ROOT) / brief_rel
    if not bp.is_file():
        return Response({"reason_code": "brief_missing", "blocked": True,
                         "reason_text": "brief 文件不存在：%s" % bp},
                        status=status.HTTP_409_CONFLICT)
    try:
        brief = json.loads(bp.read_text(encoding="utf-8"))
    except ValueError as exc:
        return Response({"reason_code": "brief_invalid_json", "blocked": True,
                         "reason_text": str(exc)}, status=status.HTTP_409_CONFLICT)

    if request.method == "GET":
        draft = original_risk.draft_rewrite_evidence(brief)
        gate = original_risk.gate_view(brief)
        return Response({
            "draft": draft,
            "gate": gate,
            "brief_path": brief_rel,
            "note": "这是候选草稿：`to` 字段留空待人填。填完 POST 回来即可。",
        })

    # POST：提交人工确认过的证据
    data = request.data or {}
    evidence = data.get("ai_blueprint") or data.get("evidence") or data
    try:
        new_brief = original_risk.apply_rewrite_evidence(brief, evidence)
    except original_risk.OriginalRiskBlocked as exc:
        return Response({"reason_code": exc.code, "blocked": True,
                         "reason_text": exc.detail}, status=status.HTTP_409_CONFLICT)

    # 写回 brief 文件（**这是人工确认过的内容**，不是平台代写）
    bp.write_text(json.dumps(new_brief, ensure_ascii=False, indent=1), encoding="utf-8")
    # 重跑 R4：plan 哈希会变，N3 需重新批准
    from . import remake_views
    n4 = run.nodes.filter(node_key="R4").first()
    rerun = {"rerun": False}
    if n4 is not None and n4.status == NodeTask.Status.DONE:
        from . import statemachine
        statemachine.transition(n4, "rerun")
        rerun = {"rerun": True}
    return Response({
        "applied": True,
        "brief_path": brief_rel,
        "gate": original_risk.gate_view(new_brief),
        "unresolved": original_risk.unresolved_items(new_brief),
        "r4": rerun,
        "next_action": ("证据已写回 brief。R4 已重置 → 请重新启动 R4（重跑后需重新批准 N3），"
                        "然后冻结方案。" if rerun.get("rerun")
                        else "证据已写回 brief。请重跑 R4 后冻结方案。"),
    })


@api_view(["POST"])
def remake_bili_download(request):
    """POST /api/remake/sources/bili/download —— 下载 B 站视频 → 产出 L2 SourceRef。

    入参：`url` 或 `bvid`（二者其一）、`quality`（画质档）、`page`（分 P）、
    `material_class`（默认 `public`）。

    返回：`source_path`（受管相对路径，回填 Run.params 用）+ `rights_evidence`
    + `media`（ffprobe 双验）+ `license_notice` + `source_ref`（L2 契约）。
    """
    from . import remake_download

    data = request.data or {}
    try:
        result = remake_download.download(data)
    except remake_download.DownloadError as exc:
        payload = {"downloaded": False, "blocked": True,
                   "reason_code": exc.code, "detail": exc.detail,
                   "reason_text": exc.detail}
        payload.update(exc.extra or {})
        return Response(payload, status=status.HTTP_409_CONFLICT)
    except Exception as exc:  # noqa: BLE001 —— 不许 500 掉整页
        return Response({"downloaded": False, "blocked": True,
                         "reason_code": "bili_download_failed",
                         "detail": "%s: %s" % (type(exc).__name__, exc)},
                        status=status.HTTP_409_CONFLICT)
    return Response(result, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# T5 准备入口 · P-②：L3 事实基准一键拆解
#
# 形态仿 `POST /runs/{id}/n5/derive/start`（start / status / cancel 三段式）：
#   ① POST /api/runs/{id}/remake/decompose/start    发起（幂等；只入队）
#   ② GET  /api/runs/{id}/remake/decompose/status   进度轮询
#   ③ POST /api/runs/{id}/remake/decompose/cancel   取消
#
# 纪律：
#   · **不在 HTTP 请求里同步跑几十分钟**（切镜 + ASR + OCR 整条要几分钟到
#     几十分钟）→ 端点只入队并返回 job_key，前端轮询 status；
#   · 缺依赖（venv / ASR / OCR）→ 明确原因码，**不静默降级**；
#   · VLM 未配置 → 走 `review` 人工看图路径（**不假装有 VLM**）；
#   · 回填前复用 `remake_views._assert_breakdown_has_vlm`（只读调用）→
#     不合格 → 明确阻断 `breakdown_without_vlm`；
#   · **不新增人工决策点**（M6 预算 ≤6）：看图复核落在 R1 既有的 N1 闸门内。
# ---------------------------------------------------------------------------
def _remake_run_or_400(run_id):
    """取 R 链 Run（非 R 链 Run → 400 + 原因码）。"""
    run = get_object_or_404(Run, pk=run_id)
    if not run.pipeline_key:
        return None, Response({"reason_code": "not_a_remake_run", "blocked": True,
                               "detail": "Run#%d 不是 R 链 Run（无 pipeline_key）" % run.id},
                              status=status.HTTP_400_BAD_REQUEST)
    return run, None


@api_view(["POST"])
def remake_decompose_start(request, run_id):
    """POST /api/runs/{id}/remake/decompose/start —— 发起一键拆解。

    前置不满足（缺源视频 / 缺 rea-video venv / 缺 ffprobe）→ 409 + 真实原因码；
    正常 → 202 {started, job_key, poll_url}。
    """
    from . import remake_decompose

    run, err = _remake_run_or_400(run_id)
    if err is not None:
        return err
    result = remake_decompose.start(run, request.data or {})
    if not result.get("started") and not result.get("already_running"):
        return Response({"started": False, "blocked": True,
                         "reason_code": result.get("reason_code") or "decompose_not_ready",
                         "reason_text": result.get("reason_text") or "拆解未就绪",
                         "probe": result.get("probe")},
                        status=status.HTTP_409_CONFLICT)
    if result.get("already_running"):
        return Response(result, status=status.HTTP_202_ACCEPTED)
    return Response(result, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
def remake_decompose_status(request, run_id):
    """GET /api/runs/{id}/remake/decompose/status —— 拆解执行态（前端轮询）。"""
    from . import remake_decompose, remake_orchestration

    run, err = _remake_run_or_400(run_id)
    if err is not None:
        return err
    payload = remake_decompose.status(run)
    payload["orchestration"] = remake_orchestration.view(run)
    return Response(payload)


@api_view(["POST"])
def remake_decompose_cancel(request, run_id):
    """POST /api/runs/{id}/remake/decompose/cancel —— 取消正在进行的拆解。"""
    from . import remake_decompose

    run, err = _remake_run_or_400(run_id)
    if err is not None:
        return err
    return Response(remake_decompose.cancel(run))
