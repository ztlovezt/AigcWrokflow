"""九阶段**方法论装配**（洋子 SKILL.md 资源 → 出稿提示词）。

== 为什么有这一层 ==

我方出稿提示词（`generation.build_stage_prompt`）此前只有「一句话角色 + 字段清单」，
模型只能填表 —— 这就是「出稿死板」的机械根因之一（见
`docs/planning/2026-12-15_九阶段方法论移植与两段式出稿_优化执行计划_v1.0.md` §2）。

洋子的做法是：每个阶段一个 `SKILL.md`（契约 + 指针）+ `references/` 里的方法论正文，
由 agent **按需读取**。本模块把同一份资源接进我方**单次出网**的提示词：

* **方法论来源**：`config/film/yoko-skills/`（12 个技能包的文档资料，授权移植，
  溯源与哈希见同目录 `PROVENANCE.md` 与 `manifest.json`）。
* **阶段映射**：`config/film/stage-methodology.json`（受控词表，平台与前端共用）。

== 纪律 ==

* **只读受控路径**：只允许读 `config/film/yoko-skills/` 内的相对路径；
  拒绝绝对路径、`..`、符号链接与任何逃逸（`methodology_path_escape`）。
* **完整性可审计**：装配前按 `manifest.json` 校验参与装配的文件哈希；
  不一致即失败（`methodology_integrity_mismatch`）—— 方法论被改动 ⇒ 出稿不可信。
* **确定性**：同一阶段 + 同一资源集 ⇒ 同一 `bundle_sha256`（按文件顺序逐字拼接后哈希）。
* **不截断**：装配结果超过 `limits.max_chars` 即失败（`methodology_too_large`），
  **不静默丢内容**（丢一半方法论比失败更糟）。
* **可选参考按需**：只有被显式点名的 optional 文件才进装配（默认不进），
  与洋子「未选择不读正文」同纪律。
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

#: 仓库根（platform/core/film_bridge/ → 上三级）——与 `stages.py` / `routes.py` 同一口径。
_REPO_ROOT = Path(__file__).resolve().parents[3]
FILM_CONFIG_DIR = _REPO_ROOT / "config" / "film"
MAPPING_FILE = FILM_CONFIG_DIR / "stage-methodology.json"
SKILLS_DIR = FILM_CONFIG_DIR / "yoko-skills"
MANIFEST_FILE = SKILLS_DIR / "manifest.json"

#: 资源版本（与 manifest 一致；不一致时 fail-closed）。
METHODOLOGY_VERSION = "yoko-0.1.48"

#: 允许进入装配的扩展名（文档资料；脚本与可执行文件**不在**移植口径内）。
ALLOWED_SUFFIXES = (".md", ".txt", ".json", ".yaml")

#: 相对路径**每段**的合法性：首字符必须是「字母/数字/汉字/下划线」，
#: 其余可含 `.` `_` `-`。
#:
#: ⚠️ 用 `\w`（re.UNICODE）而不是 `[A-Za-z0-9]` —— 洋子资源里**有中文目录名**
#: （如 `film-expert-bridge/references/catalog/00-镜头术语/选项.md`），
#: 只放行 ASCII 会把合法资源误判成逃逸。
#:
#: 该正则同时挡住了 `.` / `..` 段（首字符不是 `\w`）与 `-` 开头项。
_SAFE_SEGMENT = re.compile(r"^\w[\w.\-]*$", re.UNICODE)

#: 共享参考的键 → 语义标签（用于装配块的标题）。
SHARED_LABELS = {
    "entry": "阶段入口与保存位置",
    "cooperation": "合作方式与试写边界",
    "revision": "改稿联动与原件交接",
    "quality": "编剧质量接力",
    "fast": "快速出片（E 路线）",
}


class MethodologyError(Exception):
    """方法论装配失败 —— **fail-closed**。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


@dataclass(frozen=True)
class MethodologyBundle:
    """一次方法论装配的结果。"""

    stage_id: str
    package: str
    version: str
    #: 装配进去的相对路径（顺序即装配顺序）。
    files: tuple[str, ...]
    #: 拼好的正文。
    text: str
    #: 内容哈希（确定性）。
    bundle_sha256: str
    #: 参与装配的文件哈希（逐文件）。
    file_hashes: tuple[tuple[str, str], ...] = ()
    #: 装配用掉的字符数。
    chars: int = 0
    #: 装配时点记录的定位（作品定位 A–E；可为空）。
    positioning: str = ""

    def as_meta(self) -> dict:
        """产物审计元信息（写进 `Artifact.meta["methodology"]`）。"""
        return {
            "version": self.version,
            "package": self.package,
            "bundle_sha256": self.bundle_sha256,
            "files": list(self.files),
            "chars": self.chars,
            "positioning": self.positioning,
        }


@dataclass
class StageMapping:
    """一个阶段的方法论映射。"""

    stage_id: str
    package: str
    label: str
    required: tuple[str, ...]
    optional: tuple[str, ...]
    shared: tuple[str, ...] = field(default_factory=tuple)


_CACHE: dict[str, object] = {}


def _read_json(path: Path, reason_code: str) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise MethodologyError(reason_code, "文件不存在：%s" % path) from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise MethodologyError(reason_code, "文件不可读：%s（%s）" % (path, exc)) from exc
    if not isinstance(raw, dict):
        raise MethodologyError(reason_code, "文件结构非法（不是对象）：%s" % path)
    return raw


def load_mapping(*, refresh: bool = False) -> dict:
    """载入 `stage-methodology.json`（缓存；结构非法即失败）。"""
    if _CACHE.get("mapping") is not None and not refresh:
        return _CACHE["mapping"]  # type: ignore[return-value]
    raw = _read_json(MAPPING_FILE, "methodology_mapping_unreadable")
    stages = raw.get("stages")
    if not isinstance(stages, dict) or not stages:
        raise MethodologyError(
            "methodology_mapping_invalid", "阶段映射缺 stages 或为空：%s" % MAPPING_FILE)
    shared = raw.get("shared")
    if not isinstance(shared, dict) or not shared:
        raise MethodologyError(
            "methodology_mapping_invalid", "阶段映射缺 shared 段：%s" % MAPPING_FILE)
    limits = raw.get("limits") or {}
    if not isinstance(limits, dict):
        raise MethodologyError("methodology_mapping_invalid", "limits 必须是对象")
    _CACHE["mapping"] = raw
    return raw


def load_limits() -> tuple[int, int]:
    """返回 `(max_chars, max_files)`。"""
    raw = load_mapping()
    limits = raw.get("limits") or {}
    max_chars = int(limits.get("max_chars") or 120000)
    max_files = int(limits.get("max_files") or 24)
    return max_chars, max_files


def stage_mapping(stage_id: str) -> StageMapping:
    """取某阶段的方法论映射。未知阶段 ⇒ 失败（不「就近匹配」）。"""
    sid = (stage_id or "").strip().upper()
    raw = load_mapping()
    stages = raw.get("stages") or {}
    row = stages.get(sid)
    if not isinstance(row, dict):
        raise MethodologyError(
            "methodology_stage_unknown",
            "阶段 %s 没有方法论映射（合法：%s）" % (sid, "、".join(sorted(stages))))
    return StageMapping(
        stage_id=sid,
        package=str(row.get("package") or ""),
        label=str(row.get("label") or sid),
        required=tuple(str(x) for x in (row.get("required") or [])),
        optional=tuple(str(x) for x in (row.get("optional") or [])),
        shared=tuple(str(x) for x in (row.get("shared") or [])),
    )


def _manifest_index() -> dict[str, str]:
    """`manifest.json` 的 `path → sha256` 索引。"""
    if _CACHE.get("manifest") is not None:
        return _CACHE["manifest"]  # type: ignore[return-value]
    raw = _read_json(MANIFEST_FILE, "methodology_manifest_unreadable")
    entries = raw.get("files")
    if not isinstance(entries, list) or not entries:
        raise MethodologyError(
            "methodology_manifest_invalid", "资源清单缺 files：%s" % MANIFEST_FILE)
    index: dict[str, str] = {}
    for item in entries:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        digest = str(item.get("sha256") or "")
        if not path or not digest:
            continue
        index[path] = digest
    if not index:
        raise MethodologyError(
            "methodology_manifest_invalid", "资源清单没有可用条目：%s" % MANIFEST_FILE)
    _CACHE["manifest"] = index
    return index


def manifest_version() -> str:
    """资源版本（`yoko-0.1.48`）。"""
    raw = _read_json(MANIFEST_FILE, "methodology_manifest_unreadable")
    version = str(raw.get("version") or "").strip()
    return ("yoko-%s" % version) if version else METHODOLOGY_VERSION


def safe_path(rel: str) -> Path:
    """把受控相对路径解析成绝对路径 —— **拒绝一切逃逸**。

    ⚠️ **反斜杠一律拒绝**（不静默归一化）：清单里的路径一律用 `/`；
    归一化会让 `a\\..\\..\\b` 这类输入混过检查。
    """
    text = (rel or "").strip()
    if not text:
        raise MethodologyError("methodology_path_invalid", "空路径")
    if "\\" in text:
        raise MethodologyError(
            "methodology_path_escape", "路径含反斜杠（清单口径只用 /）：%r" % rel)
    if text.startswith("/"):
        raise MethodologyError(
            "methodology_path_escape", "不接受绝对路径：%r" % rel)
    if ":" in text:
        raise MethodologyError(
            "methodology_path_escape", "不接受盘符（:）：%r" % rel)
    segments = text.split("/")
    for segment in segments:
        if not segment:
            raise MethodologyError(
                "methodology_path_escape", "路径含空段：%r" % rel)
        if segment in (".", ".."):
            raise MethodologyError(
                "methodology_path_escape", "路径含相对段（. / ..）：%r" % rel)
        if not _SAFE_SEGMENT.match(segment):
            raise MethodologyError(
                "methodology_path_escape", "路径段不合法：%r" % rel)
    root = SKILLS_DIR.resolve()
    target = (root / text).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise MethodologyError(
            "methodology_path_escape", "路径逃逸出资源目录：%r" % rel) from exc
    if target.is_symlink():
        raise MethodologyError("methodology_path_escape", "不接受符号链接：%r" % rel)
    if not target.is_file():
        raise MethodologyError("methodology_file_missing", "资源文件不存在：%r" % rel)
    return target


def read_verified(rel: str) -> tuple[str, str]:
    """读一个受控资源文件，并按 `manifest.json` 校验哈希。

    返回 `(文本, sha256)`；不在清单内 ⇒ 失败（防止绕过清单塞入任意文件）。
    """
    target = safe_path(rel)
    data = target.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    index = _manifest_index()
    expected = index.get(rel.replace("\\", "/"))
    if expected is None:
        raise MethodologyError(
            "methodology_not_in_manifest", "资源不在清单内，拒绝读取：%r" % rel)
    if digest != expected:
        raise MethodologyError(
            "methodology_integrity_mismatch",
            "资源哈希与清单不一致（被改动）：%r" % rel)
    try:
        return data.decode("utf-8-sig"), digest
    except UnicodeDecodeError as exc:
        raise MethodologyError(
            "methodology_file_unreadable", "资源不是 UTF-8 文本：%r" % rel) from exc


def _shared_paths(mapping: StageMapping) -> list[tuple[str, str]]:
    """共享参考的 `(相对路径, 语义标签)` 列表（按映射文件里的声明顺序）。"""
    raw = load_mapping()
    shared = raw.get("shared") or {}
    out: list[tuple[str, str]] = []
    for key in mapping.shared:
        rel = shared.get(key)
        if not isinstance(rel, str) or not rel:
            raise MethodologyError(
                "methodology_mapping_invalid",
                "阶段 %s 引用了不存在的共享参考 %r" % (mapping.stage_id, key))
        out.append((rel, SHARED_LABELS.get(key, key)))
    return out


def assemble(stage_id: str, *, include_optional: tuple[str, ...] = (),
             positioning: str = "") -> MethodologyBundle:
    """装配某阶段的方法论正文。

    * `include_optional`：显式点名的可选参考（相对路径）；未点名的不进装配。
    * `positioning`：作品定位 A–E（仅记录进元信息；其正文由调用方另行注入）。
    """
    mapping = stage_mapping(stage_id)
    max_chars, max_files = load_limits()

    plan: list[tuple[str, str]] = []
    for rel in mapping.required:
        plan.append((rel, "阶段方法论"))
    for rel in mapping.optional:
        if rel in include_optional:
            plan.append((rel, "阶段补充参考"))
    for rel, label in _shared_paths(mapping):
        plan.append((rel, "共享约定 · %s" % label))

    if not plan:
        raise MethodologyError(
            "methodology_mapping_invalid", "阶段 %s 没有可装配的方法论" % mapping.stage_id)
    if len(plan) > max_files:
        raise MethodologyError(
            "methodology_too_many_files",
            "阶段 %s 需装配 %d 个文件，超过上限 %d" % (mapping.stage_id, len(plan), max_files))

    blocks: list[str] = []
    hashes: list[tuple[str, str]] = []
    used: set[str] = set()
    for rel, label in plan:
        if rel in used:
            continue
        used.add(rel)
        text, digest = read_verified(rel)
        hashes.append((rel, digest))
        blocks.append("── 方法论来源：%s（%s）──\n%s" % (rel, label, text.strip()))

    body = "\n\n".join(blocks)
    if len(body) > max_chars:
        raise MethodologyError(
            "methodology_too_large",
            "阶段 %s 方法论装配后 %d 字符，超过上限 %d"
            % (mapping.stage_id, len(body), max_chars))

    bundle_sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return MethodologyBundle(
        stage_id=mapping.stage_id,
        package=mapping.package,
        version=manifest_version(),
        files=tuple(rel for rel, _ in hashes),
        text=body,
        bundle_sha256=bundle_sha,
        file_hashes=tuple(hashes),
        chars=len(body),
        positioning=(positioning or "").strip().upper(),
    )


def positioning_labels() -> dict[str, str]:
    """作品定位 A–E 的中文标签（供前端渲染同一份口径）。"""
    raw = load_mapping()
    block = raw.get("positioning") or {}
    labels = block.get("labels") if isinstance(block, dict) else None
    return {str(k): str(v) for k, v in (labels or {}).items()}


def positioning_values() -> tuple[str, ...]:
    """作品定位的合法取值。"""
    raw = load_mapping()
    block = raw.get("positioning") or {}
    values = block.get("values") if isinstance(block, dict) else None
    return tuple(str(v) for v in (values or ()))


def available_stages() -> tuple[str, ...]:
    """有方法论映射的阶段（按映射文件里的顺序）。"""
    raw = load_mapping()
    return tuple((raw.get("stages") or {}).keys())
