"""P2-06：依赖清单（ContextManifest）适配层。

**口径归属**：依赖清单的**定义与算法**属于 P2-03
（`docs/contract/CONTEXT-MANIFEST.md` + `docs/contract/_verify/context_manifest.py`）。

本模块**不重新实现**任何哈希算法，只做三件事：

1. **加载** P2-03 的验证器（单一真相源）；
2. **调用**其 `context_manifest_hash()` / `verify_manifest()`；
3. 把「清单缺失 / 校验不通过」转成**锁稿层面的 409**。

加载失败 → **fail-closed 拒绝**（不得降级为「跳过依赖清单校验」）。

---- 口径对齐（读 P2-03 的定稿，不臆造）----
`[P2-03]` CONTEXT-MANIFEST.md §4.7 / §7.3：

    context_manifest_hash(manifest) =
        canonical_hash({
            manifest_version, project_id, shot_set_hash,
            included_hash, excluded_hash, provider_request_hash
        })

§5 fail-closed 规则 C1–C11；§6 canary 机制。
`[P2-01]` SHOT-PACKAGE.md L47：`context_manifest_hash` 是 ShotPackage
**包级必填字段**，类型 `^[0-9a-f]{64}$`。

---- 为什么不自己算哈希 ----
若本层自己算一份 `context_manifest_hash`，就会与 P2-03 形成**第二份真相**
（违反 D2「不双写」），且 P2-03 改算法时本层静默漂移。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

#: P2-03 验证器相对于**工作区根**的路径。
#: WORKSPACE_ROOT = platform/ 的上一级（见 platform/config/settings.py）。
_CONTRACT_VERIFY_REL = Path("docs") / "contract" / "_verify" / "context_manifest.py"

_cached: ModuleType | None = None
_cached_error: str = ""

#: P2-03 的六类上下文条目类型（与 `context_manifest.py` 的 `ENTRY_TYPES` 同序同值）。
#: **唯一真相源在本模块** —— 阶段链（`generation`）与原创链来源清单
#: （`asset_context`）共用同一份，不再各写一份。
ENTRY_TYPES = ("document", "asset", "canvas", "skill", "knowledge", "tool_result")


def _workspace_root() -> Path:
    """工作区根 = `platform/` 的上一级。

    `platform/core/film_bridge/manifest.py` → 上溯 3 层 = platform/ 的父目录。
    故意**不**读 settings（避免在模块导入期拉起 Django 配置）。
    """
    return Path(__file__).resolve().parents[3]


def contract_verify_path() -> Path:
    """P2-03 验证器的绝对路径（供证据输出与排错）。"""
    return _workspace_root() / _CONTRACT_VERIFY_REL


def load_validator() -> ModuleType:
    """加载 P2-03 的 `context_manifest.py` 验证器。

    失败 → 抛 `ManifestUnavailable`（调用方 fail-closed 拒绝锁稿）。
    **不**静默返回 None —— 那等于「依赖清单校验被跳过」。
    """
    global _cached, _cached_error
    if _cached is not None:
        return _cached
    path = contract_verify_path()
    if not path.is_file():
        _cached_error = "依赖清单验证器不存在：%s" % path
        raise ManifestUnavailable(_cached_error)
    try:
        spec = importlib.util.spec_from_file_location("p2_03_context_manifest", path)
        if spec is None or spec.loader is None:
            _cached_error = "依赖清单验证器无法加载：%s" % path
            raise ManifestUnavailable(_cached_error)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    except ManifestUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 —— 任何加载异常都 fail-closed
        _cached_error = "依赖清单验证器加载失败：%s" % exc
        raise ManifestUnavailable(_cached_error) from exc
    _cached = module
    return _cached


class ManifestUnavailable(RuntimeError):
    """依赖清单验证器不可用 —— 锁稿必须 fail-closed 拒绝。"""


def compute_context_manifest_hash(manifest: dict[str, Any]) -> str:
    """按 P2-03 §4.7 计算 `context_manifest_hash`。"""
    validator = load_validator()
    return validator.context_manifest_hash(manifest)


def ensure_entry_types(entries: list[dict], *, scope: str = "film.nine_stage") -> list[dict]:
    """补齐**事实声明条目**，使 C1「六类齐备」成立（**唯一实现**）。

    == 为什么需要这个函数 ==

    P2-03 §9：`--no-strict` 是「**仅排查用，生产不得开**」⇒ 六类里
    **确实没有接入**的类型不能缺席，必须有一条**事实声明条目**
    （`status="not_used"`）。它记录的是「本次链未接入该类上下文」这个
    **事实**，**不是伪造内容**；等该类真实上下文接入后，由**真实条目**
    替换（占位条目不再产生）。

    == 边界 ==

    * **不造内容**：占位条目没有 `content_hash` 之外的任何正文信息；
    * **不覆盖**：已有真实条目的类型不会被占位条目顶掉；
    * **单点实现**：`generation.build_stage_manifest`（阶段链）与
      `asset_context.build_source_manifest`（原创链来源条目）共用本函数，
      杜绝两处各写一份而漂移。

    `scope` 标明占位声明所属的链路（阶段链 = `film.nine_stage`，
    原创链 = `film.original_chain`）。
    """
    out = [dict(e) for e in (entries or [])]
    seen = {e.get("entry_type") for e in out}
    for entry_type in ENTRY_TYPES:
        if entry_type in seen:
            continue
        out.append({
            "entry_id": "%s-none" % entry_type.replace("_", "-"),
            "entry_type": entry_type,
            "version": "none",
            "status": "not_used",
            "source_ref": {
                "scope": scope,
                "reason": "本次链未接入该类上下文（事实声明，非伪造条目）",
            },
        })
    return out


def verify_manifest(manifest: dict[str, Any], *, strict: bool = True) -> list[str]:
    """按 P2-03 §5 的 C1–C11 做 fail-closed 校验，返回问题列表（空 = 通过）。"""
    validator = load_validator()
    return validator.verify_manifest(manifest, strict=strict)


def scan_canary(payload: Any, canaries: list[dict]) -> list[dict]:
    """按 P2-03 §6 扫描 canary 泄漏（实际 provider 请求 / Agent 工具响应）。"""
    validator = load_validator()
    return validator.scan_canary(payload, canaries)


def normalize_manifest_hash(value: str) -> str:
    """规整依赖清单哈希：去空白 + 小写。

    空值 → 返回空字符串（**由调用方判定为缺失 → fail-closed**）。
    """
    raw = (value or "").strip().lower()
    if not raw:
        return ""
    if len(raw) != 64 or any(ch not in "0123456789abcdef" for ch in raw):
        # 形状不对 → 视为无效；调用方拒绝并给出 manifest_hash_invalid
        return raw
    return raw
