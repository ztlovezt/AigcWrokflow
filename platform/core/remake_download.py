"""P-③ · L1 态③「B 站链接」的下载端点后端（T5 准备入口）。

对应方案《T5 准备入口最优方案 v1.0》§2.2（态③）/ §2.3（L2 SourceRef 契约）/
§六（P-③）/ §八（A6 下载不重复）。

## 边界（**只读复用，不改适配器**）

`core/sources/bili_source.py` 已完整实现（下载 / 幂等键 / ffprobe 双验 /
版权提示 / 能力视图），**本模块不复制它的逻辑，也不改它**——
只做「端点编排」：参数归一 → 调适配器 → 产出 L2 SourceRef → 回填字段。

## 四条硬纪律

1. **幂等不重下**（A6）：同 BV + 分 P + 画质 → 适配器算出同一个幂等键
   （`sha256(bili|bvid|cid|quality)`），命中既有文件时**不产生第二份文件**，
   响应带 `idempotent_hit: true`。
2. **ffprobe 双验**：适配器已做（可解码 / 有视频流 / 时长对得上），
   本模块把 `probe` 原样带出，并据此决定 `ok` / 阻断原因码。
3. **版权提示随产物走**：`license_notice` 进 SourceRef 的 `rights_evidence`，
   **下载 ≠ 获得授权**——授权判断仍由人做。
4. **不静默降级**：适配器抛 `BiliError` → 本模块转成明确原因码
   （`bili_network_error` / `bili_api_error` / `bvid_invalid` / …），
   **不假装成功**。

## 为什么下载走「同步端点」而拆解走「持久执行面」

下载是**秒级**动作（幂等命中时是毫秒级），端点内同步完成并立即回填
`source_path` / `rights_evidence`，前端不用等；
拆解是**分钟到几十分钟**的任务，必须走既有持久执行面
（`core.remake_runner` 的 outbox / Attempt / lease / fencing），
见 `core.remake_decompose`。
"""
from __future__ import annotations

from pathlib import Path

from django.conf import settings

from . import source_ref
from .sources import bili_source

#: 下载产物目录（相对工作区根）——适配器的默认落点。
DEFAULT_OUT_DIR = "downloads/bili"

#: 默认画质档（未登录时平台会自行降档）。
DEFAULT_QUALITY = bili_source.DEFAULT_QUALITY


class DownloadError(Exception):
    """下载失败（fail-closed）：带原因码，前端只呈现不判定。"""

    def __init__(self, code: str, detail: str = "", extra: dict | None = None):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail
        self.extra = extra or {}


# --------------------------------------------------------------------- 入参
def _int_or(value, default: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return n if n > 0 else default


def _material_class(value) -> str:
    """素材级别（**B 站下载默认 `public`**——第三方公开内容）。"""
    mc = str(value or "public").strip().lower()
    if mc not in source_ref.MATERIAL_CLASSES:
        raise DownloadError("material_class_invalid",
                            "material_class=%r 非法（合法值：%s）"
                            % (value, "、".join(source_ref.MATERIAL_CLASSES)))
    return mc


def normalize_input(data: dict) -> dict:
    """归一入参：`url` 或 `bvid` + `quality` + `page` + `material_class`。

    两种传法都支持（前端一般给 URL，脚本侧给裸 BV 号）。

    **`out_dir` 必须落在工作区内**（默认 `downloads/bili`）——受管路径才谈得上
    「回填用」（`params.source_path` 走的是工作区相对路径口径）。
    工作区外的路径 → 明确拒绝（`out_dir_outside_workspace`）。
    """
    data = data or {}
    raw = str(data.get("url") or data.get("bvid") or data.get("url_or_bvid") or "").strip()
    if not raw:
        raise DownloadError("url_required", "需要 url 或 bvid（B 站链接或裸 BV 号）")
    try:
        bvid = bili_source.parse_bvid(raw)
    except bili_source.BiliError as exc:
        raise DownloadError(exc.code, exc.detail) from exc
    quality = _int_or(data.get("quality"), DEFAULT_QUALITY)
    if quality not in bili_source.QUALITY_LABELS:
        # 不静默降档：请求了平台不认识的档位就说清楚
        raise DownloadError("quality_invalid",
                            "quality=%s 不是合法画质档（合法值：%s）"
                            % (quality, "、".join(str(q) for q in
                                                 sorted(bili_source.QUALITY_LABELS))))
    page = _int_or(data.get("page"), 1)
    out_dir = str(data.get("out_dir") or DEFAULT_OUT_DIR)
    _require_in_workspace(out_dir)
    return {
        "raw": raw,
        "bvid": bvid,
        "quality": quality,
        "page": page,
        "material_class": _material_class(data.get("material_class")),
        "out_dir": out_dir,
        "cookie": str(data.get("cookie") or ""),
    }


def _require_in_workspace(out_dir: str) -> None:
    """`out_dir` 必须在工作区内（受管路径的唯一口径）。"""
    root = Path(settings.WORKSPACE_ROOT).resolve()
    p = Path(out_dir)
    target = (p if p.is_absolute() else (root / p)).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise DownloadError("out_dir_outside_workspace",
                            "out_dir=%s 不在工作区内（%s）→ 拒绝写入"
                            % (out_dir, root))


# --------------------------------------------------------------------- 下载
def _file_count(out_dir: Path) -> int:
    """目录内的文件数（**幂等验收用**：重复下载后这个数不得变）。"""
    if not out_dir.is_dir():
        return 0
    return sum(1 for p in out_dir.iterdir() if p.is_file())


def download(data: dict) -> dict:
    """执行一次 B 站下载 → 产出 L2 SourceRef。

    返回：
    ```
    {
      "downloaded": True,
      "idempotent_hit": False,      # 命中幂等键（没产生第二份文件）
      "bvid": "BV1...",
      "cid": 123, "page": 1,
      "quality": 64, "quality_label": "720P",
      "idempotency_key": "sha256...",
      "source_path": "downloads/bili/BV1..._64_....mp4",   # 受管相对路径（回填用）
      "content_sha256": "...",
      "bytes": 12345,
      "media": {...},                # ffprobe 双验结果
      "probe": {...},
      "license_notice": {...},       # 版权提示（随产物走）
      "rights_evidence": "...",
      "source_ref": {...},           # L2 统一契约
      "files_in_out_dir": 3,         # 幂等验收口径
    }
    ```
    """
    args = normalize_input(data)
    out_dir = Path(settings.WORKSPACE_ROOT) / args["out_dir"]
    before = _file_count(out_dir)

    try:
        result = bili_source.download(
            args["raw"],
            out_dir=args["out_dir"],
            quality=args["quality"],
            page=args["page"],
            cookie=args["cookie"],
        )
    except bili_source.BiliError as exc:
        # 适配器失败 → 明确原因码，**不假装成功**、不静默降级
        raise DownloadError("bili_%s" % exc.code, exc.detail) from exc
    except Exception as exc:  # noqa: BLE001 —— 任何异常都要留痕
        raise DownloadError("bili_download_failed",
                            "%s: %s" % (type(exc).__name__, exc)) from exc

    probe = result.get("probe") or {}
    if not probe.get("ok"):
        raise DownloadError("bili_probe_failed",
                            "ffprobe 双验未通过：%s（%s）"
                            % (probe.get("code") or "probe_failed",
                               probe.get("detail") or ""),
                            {"probe": probe})

    abs_path = Path(result.get("path") or "")
    relative = result.get("relative_path") or source_ref.rel_path(abs_path)
    sha = source_ref.file_sha256(abs_path) if abs_path.is_file() else ""
    media = source_ref.media_from_probe(probe)

    notice = result.get("license_notice") or {}
    rights_evidence = _rights_evidence(notice, result)

    ref = source_ref.bilibili_source_ref(
        relative_path=relative,
        content_sha256=sha,
        material_class=args["material_class"],
        rights_evidence=rights_evidence,
        media=media,
        origin=source_ref.build_origin(),
        validate=True,
    )

    after = _file_count(out_dir)
    return {
        "downloaded": True,
        # 幂等命中：适配器复用了既有文件（`reused_existing`）且**目录文件数没变**
        "idempotent_hit": bool(result.get("reused_existing")) and after == before,
        "bvid": result.get("bvid"),
        "cid": result.get("cid"),
        "page": result.get("page"),
        "title": result.get("title"),
        "owner": result.get("owner"),
        "quality": result.get("quality"),
        "quality_label": result.get("quality_label"),
        "idempotency_key": result.get("idempotency_key"),
        "source_path": relative,
        "absolute_path": str(abs_path),
        "content_sha256": sha,
        "bytes": result.get("bytes"),
        "media": media,
        "probe": probe,
        "license_notice": notice,
        "rights_evidence": rights_evidence,
        "material_class": args["material_class"],
        "source_ref": ref,
        "files_in_out_dir": after,
        "files_before": before,
        "out_dir": args["out_dir"],
        "capability": bili_source.capability_view(),
    }


def _rights_evidence(notice: dict, result: dict) -> str:
    """授权证据（一句话，随产物走）。

    **下载 ≠ 获得授权**：证据只说明「素材从哪来、著作权归谁」，
    「能不能用」仍由人按用途决定（`license_decided_by: human`）。
    """
    owner = notice.get("owner") or result.get("owner") or "未知"
    title = result.get("title") or ""
    kind = notice.get("copyright_kind") or ""
    return ("B 站公开页面取得：《%s》（UP：%s，%s）｜著作权归原作者/权利人所有，"
            "下载不等于获得授权；本产物仅用于自有内容的复刻研究与内部评估，"
            "公开发布前须人工确认授权范围（license_decided_by=human）"
            % (title, owner, kind))


def capability_view() -> dict:
    """端点能力声明（对外只读视图）——直接复用适配器的口径。"""
    view = dict(bili_source.capability_view())
    view.update({
        "endpoint": "POST /api/remake/sources/bili/download",
        "out_dir": DEFAULT_OUT_DIR,
        "default_quality": DEFAULT_QUALITY,
        "idempotency": "sha256(bili|bvid|cid|quality)——同 BV + 分 P + 画质只下一次",
        "returns": ["source_path", "rights_evidence", "media", "license_notice",
                    "source_ref"],
    })
    return view
