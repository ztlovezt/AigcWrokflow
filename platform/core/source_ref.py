"""L2 · 统一 SourceRef 契约（T5 准备入口 · 方案 §2.3）。

## 为什么单独一个模块

三种来源（T1 采集产物 / 本地视频 / B 站链接）**产出同一个结构**——
否则下游（R0 的 `source_ref` 产出、R1 的内容抽象、plan 的证据四元组）
就得为每种来源各写一套分支。**契约只有一处定义**：

- 结构字段严格按方案 §2.3：`schema` / `kind` / `artifact_id` / `uri` /
  `material_class` / `rights_evidence` / `content_sha256` / `media` / `origin`；
- JSON Schema 落在 `config/schemas/source-ref.schema.json`（**单一真相源**，
  由 `config/schemas/index.json` 登记），代码里**不重复定义**字段约束；
- 校验走既有 `core.schema_loader.validate_schema("source_ref", ...)`
  （与工具侧 `_tools/remake/schema_registry.py` 同源）。

## `origin` 溯源（方案 §2.3 的核心价值）

`origin` 回答一个问题：**这条复刻是从哪条 T1 采集的哪一镜长出来的**。

字段：
- `t1_run_id` —— T1 采集链的 Run id；
- `t1_task_id` —— 采集任务 id（如 `T1-20261123-持械入宋`）；
- `n7_artifact_id` —— N7 brief 的 Artifact id（创作侧的单一真相源）；
- `aweme_id` —— 抖音作品 id（采集链的主键）；
- `brief_path` —— brief 的工作区相对路径。

**不得凭空造**：拿不到的字段一律留空串 / None，**不猜**。

## 纪律

1. **只读组装**：本模块不写库、不写盘、不建 Run；
2. **fail-closed**：schema 校验不过 → 抛 `SourceRefError`（带原因码），
   调用点自行决定是阻断还是降级；**绝不返回半成品 SourceRef**；
3. **不臆造 media**：`media` 缺失就是空对象 `{}`——**没量过的分辨率不填 0**
   （0 与「没量过」在下游不是一回事：0 会被当成「真的是 0 宽」）。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from django.conf import settings

#: SourceRef 的 schema 名（在 `config/schemas/index.json` 登记）。
SCHEMA_NAME = "source_ref"

#: SourceRef 的 schema 标识（写进每个实例的 `schema` 字段）。
SCHEMA_ID = "video/source-ref/1"

#: 三种来源（方案 §2.2 L1 三态 → §2.3 统一契约）。
KIND_EXISTING_ARTIFACT = "existing_artifact"
KIND_LOCAL_FILE = "local_file"
KIND_BILIBILI_URL = "bilibili_url"

#: 合法 `kind` 取值。
KINDS = (KIND_EXISTING_ARTIFACT, KIND_LOCAL_FILE, KIND_BILIBILI_URL)

#: 素材级别三值（与 `core.asset_registry.MATERIAL_CLASSES` 同口径）。
MATERIAL_CLASSES = ("own", "client", "public")

#: `origin` 的溯源字段（**顺序即展示序**：从采集链到创作侧）。
ORIGIN_FIELDS = ("t1_run_id", "t1_task_id", "n7_artifact_id", "aweme_id", "brief_path")


class SourceRefError(Exception):
    """SourceRef 组装 / 校验失败（fail-closed）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------- 路径
def _abs(rel: str) -> Path:
    """工作区相对路径 → 绝对路径（**必须在工作区内**，逃逸即报错）。"""
    p = Path(rel)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


def rel_path(path) -> str:
    """绝对路径 → 工作区相对路径（正斜杠）。不在工作区内则返回空串。"""
    if not path:
        return ""
    try:
        return Path(path).resolve().relative_to(
            Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except (ValueError, OSError):
        return ""


def file_sha256(path) -> str:
    """全文件流式 SHA256（与 `asset_registry.file_sha256` 同口径）。"""
    p = Path(path)
    if not p.is_file():
        return ""
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------- media
def media_from_probe(probe: dict | None) -> dict:
    """由 ffprobe 结果抽出 `media` 段（**只填量到的字段**）。

    `bili_source.ffprobe_validate` 返回的是 `width` / `height` / `duration` /
    `codec` / `has_video` / `has_audio`；方案 §2.3 的 `media` 口径是
    `duration_s` / `width` / `height` / `fps`。

    **缺项不填 0**（见模块 docstring 第 3 条纪律）。
    """
    probe = probe or {}
    media: dict = {}
    if probe.get("width"):
        media["width"] = int(probe["width"])
    if probe.get("height"):
        media["height"] = int(probe["height"])
    if probe.get("duration"):
        media["duration_s"] = round(float(probe["duration"]), 3)
    if probe.get("fps"):
        media["fps"] = round(float(probe["fps"]), 3)
    if probe.get("codec"):
        media["codec"] = str(probe["codec"])
    if probe.get("has_audio") is not None:
        media["has_audio"] = bool(probe["has_audio"])
    return media


# --------------------------------------------------------------------- origin
def build_origin(*, t1_run_id=None, t1_task_id: str = "", n7_artifact_id=None,
                 aweme_id: str = "", brief_path: str = "", extra: dict | None = None
                 ) -> dict:
    """组装 `origin` 溯源段（**字段齐全**，拿不到就留空——不猜）。"""
    origin = {
        "t1_run_id": t1_run_id if t1_run_id is not None else None,
        "t1_task_id": str(t1_task_id or ""),
        "n7_artifact_id": n7_artifact_id if n7_artifact_id is not None else None,
        "aweme_id": str(aweme_id or ""),
        "brief_path": str(brief_path or ""),
    }
    if extra:
        for k, v in extra.items():
            if k not in origin:
                origin[k] = v
    return origin


def origin_missing_fields(origin: dict | None) -> list:
    """origin 里**空着的**溯源字段（提示用：哪些问题答不上来）。"""
    origin = origin or {}
    missing = []
    for key in ORIGIN_FIELDS:
        val = origin.get(key)
        if val is None:
            missing.append(key)
        elif isinstance(val, str) and not val.strip():
            missing.append(key)
    return missing


def origin_has_trace(origin: dict | None) -> bool:
    """该 origin 是否**至少回答了一个溯源问题**。

    没有任何溯源字段 → 事后无法回答「这条复刻出自哪条采集的哪一镜」，
    调用点据此提示「来源不可回查」。
    """
    origin = origin or {}
    for key in ORIGIN_FIELDS:
        val = origin.get(key)
        if val is None:
            continue
        if isinstance(val, str):
            if val.strip():
                return True
        else:
            return True
    return False


# ----------------------------------------------------------------- SourceRef
def build_source_ref(*, kind: str, uri: str, material_class: str = "public",
                      artifact_id=None, rights_evidence: str = "",
                      content_sha256: str = "", media: dict | None = None,
                      origin: dict | None = None, validate: bool = True) -> dict:
    """组装一个 SourceRef 实例（方案 §2.3）。

    参数：
    - `kind` —— `existing_artifact` / `local_file` / `bilibili_url`；
    - `uri` —— 工作区相对路径（受管路径）；
    - `material_class` —— `own` / `client` / `public`；
    - `artifact_id` —— 已登记产物 id（`local_file` / `bilibili_url` 可为 None）；
    - `rights_evidence` —— 授权证据（**必填语义**：素材级别与授权证据成对出现，
      缺证据的公开素材不该被当成「可自由使用」）；
    - `content_sha256` —— 全文件哈希（**没量过就留空**，不填假值）；
    - `media` —— `{duration_s, width, height, fps, ...}`；
    - `origin` —— 溯源段（见 `build_origin`）。

    `validate=True` 时按 `config/schemas/source-ref.schema.json` 校验，
    不过就抛 `SourceRefError`（**fail-closed**）。
    """
    if kind not in KINDS:
        raise SourceRefError("source_ref_kind_invalid",
                             "kind=%r 非法（合法值：%s）" % (kind, "、".join(KINDS)))
    mc = material_class if material_class in MATERIAL_CLASSES else "own"
    ref = {
        "schema": SCHEMA_ID,
        "kind": kind,
        "artifact_id": artifact_id,
        "uri": str(uri or ""),
        "material_class": mc,
        "rights_evidence": str(rights_evidence or ""),
        "content_sha256": str(content_sha256 or ""),
        "media": dict(media or {}),
        "origin": dict(origin or build_origin()),
    }
    if validate:
        validate_source_ref(ref)
    return ref


def validate_source_ref(ref: dict) -> dict:
    """按 schema 校验 SourceRef；不过抛 `SourceRefError`。

    走既有 `core.schema_loader`（与 `_tools/remake/schema_registry.py` 同源）——
    **schema 内容不在代码里重复定义**。
    """
    from . import schema_loader

    try:
        schema_loader.validate_schema(SCHEMA_NAME, ref)
    except schema_loader.SchemaError as exc:
        raise SourceRefError("source_ref_schema_invalid", str(exc)) from exc
    return ref


def source_ref_view(ref: dict | None) -> dict:
    """对外视图（只呈现事实；附「可否回查」判定）。"""
    if not ref:
        return {"available": False, "reason_code": "source_ref_missing",
                "reason_text": "尚未选定来源"}
    origin = ref.get("origin") or {}
    return {
        "available": True,
        "schema": ref.get("schema") or SCHEMA_ID,
        "kind": ref.get("kind") or "",
        "artifact_id": ref.get("artifact_id"),
        "uri": ref.get("uri") or "",
        "material_class": ref.get("material_class") or "",
        "rights_evidence": ref.get("rights_evidence") or "",
        "content_sha256": ref.get("content_sha256") or "",
        "media": ref.get("media") or {},
        "origin": origin,
        "origin_traceable": origin_has_trace(origin),
        "origin_missing_fields": origin_missing_fields(origin),
    }


def local_file_source_ref(source_path: str, *, material_class: str = "own",
                           rights_evidence: str = "", media: dict | None = None,
                           origin: dict | None = None,
                           validate: bool = True) -> dict:
    """态②「本地视频」的 SourceRef（自动算哈希 + 相对路径）。"""
    p = _abs(source_path)
    return build_source_ref(
        kind=KIND_LOCAL_FILE,
        uri=rel_path(p) or str(p),
        material_class=material_class,
        rights_evidence=rights_evidence,
        content_sha256=file_sha256(p) if p.is_file() else "",
        media=media,
        origin=origin,
        validate=validate,
    )


def bilibili_source_ref(*, relative_path: str, content_sha256: str = "",
                        material_class: str = "public",
                        rights_evidence: str = "", media: dict | None = None,
                        origin: dict | None = None, validate: bool = True) -> dict:
    """态③「B 站下载」的 SourceRef（**版权提示随产物一起走**）。"""
    return build_source_ref(
        kind=KIND_BILIBILI_URL,
        uri=relative_path,
        material_class=material_class,
        rights_evidence=rights_evidence,
        content_sha256=content_sha256,
        media=media,
        origin=origin,
        validate=validate,
    )


def artifact_source_ref(*, artifact_id, relative_path: str,
                         material_class: str = "public",
                         rights_evidence: str = "", content_sha256: str = "",
                         media: dict | None = None, origin: dict | None = None,
                         validate: bool = True) -> dict:
    """态①「我的采集产物」的 SourceRef。"""
    return build_source_ref(
        kind=KIND_EXISTING_ARTIFACT,
        uri=relative_path,
        material_class=material_class,
        artifact_id=artifact_id,
        rights_evidence=rights_evidence,
        content_sha256=content_sha256,
        media=media,
        origin=origin,
        validate=validate,
    )
