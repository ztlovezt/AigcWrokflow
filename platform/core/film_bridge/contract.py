"""O1 —— ShotPackage 与上下文校验（fail-closed）。

**六要素之一：validator**（其余五项：input schema / gate / 产出物 / 拒绝条件 / 版本标识）。

设计纪律
--------
1. **复用 P2-01/P2-03 的真实 validator，不重写一套**。重写即产生第二份真相（违反 D2）。
   - schema 层：`docs/contract/schemas/shot-package.schema.json`
   - 语义层：`docs/contract/_verify/validate_contract.py#semantic_failures`
   - ContextManifest 层 + 交叉校验 + canary：`docs/contract/_verify/context_manifest.py#o1_consume`
2. **fail-closed**：任何一层失败 → 抛 `ContractRejected`，**不得降级为「跳过校验」**。
   契约层文件缺失 → 同样拒绝（不是「没有约束就放行」）。
3. 本模块**只读** `docs/contract/**`，从不写入（那是契约 owner 的写范围）。

`[R]` L699 依据：「节点类型、输入 schema、校验与批准必须显式版本化」。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

__all__ = [
    "ContractRejected",
    "validate_shot_package",
    "validate_o1",
    "load_contract_modules",
    "CONTRACT_DIR",
    "SCHEMA_DIR",
    "O1_VERSION",
]

#: O1 节点的版本标识（[R] L699「必须显式版本化」）
O1_VERSION = "original/o1/1"

#: 仓库根（platform/core/film_bridge/ → 上三级）
_REPO_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_DIR = _REPO_ROOT / "docs" / "contract"
SCHEMA_DIR = CONTRACT_DIR / "schemas"
_VERIFY_DIR = CONTRACT_DIR / "_verify"


class ContractRejected(Exception):
    """契约校验失败 —— **fail-closed**。

    `stage` 指出**最早失败的那一层**（便于定位；后续层不再执行 ——
    省算力，且避免用后续层的噪声掩盖根因）。
    """

    def __init__(self, stage: str, failures: list[str], node: str = "O1"):
        self.stage = stage
        self.failures = list(failures)
        self.node = node
        super().__init__(
            "%s rejected at stage=%s: %s" % (node, stage, "; ".join(self.failures) or "-")
        )


def _load_module(path: Path, name: str):
    """按文件路径导入模块（契约层不是安装包，只能按路径加载）。"""
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_CACHE: dict[str, Any] = {}


def load_contract_modules() -> dict[str, Any]:
    """装载 P2-01 / P2-03 的契约模块。

    **fail-closed**：任一模块不可用 → 返回 dict 中该项为 None，
    由调用方**拒绝**（不得「没有语义层就只做 schema」）。
    """
    if _CACHE:
        return _CACHE

    _CACHE["p2_01_validator"] = _load_module(
        _VERIFY_DIR / "validate_contract.py", "_fb_p2_01_validator")
    _CACHE["p2_03_context_manifest"] = _load_module(
        _VERIFY_DIR / "context_manifest.py", "_fb_p2_03_context_manifest")
    _CACHE["shot_package_schema"] = None
    schema_path = SCHEMA_DIR / "shot-package.schema.json"
    if schema_path.is_file():
        _CACHE["shot_package_schema"] = json.loads(schema_path.read_text(encoding="utf-8"))
    return _CACHE


def _semantic_failures(schema: dict, package: dict) -> list[str]:
    """调用 P2-01 的语义层（**复用，不重写**）。

    语义层是契约的**组成部分**（P2-01 §1.4：不是可选增强）——
    典型作用是拦 `validator.passed=false`（draft-07 无法表达的那类不变量）。
    """
    validator = load_contract_modules()["p2_01_validator"]
    if validator is None:
        return ["P2-01 语义层不可用（validate_contract.py 缺失或加载失败）—— fail-closed"]
    semantic_fn = getattr(validator, "semantic_failures", None)
    if semantic_fn is None:
        return ["P2-01 语义层缺少 semantic_failures —— fail-closed"]
    return list(semantic_fn(schema, package))


def validate_shot_package(package: dict, *, manifest: dict | None = None,
                          provider_payload: Any | None = None,
                          require_original: bool = True) -> dict:
    """校验一个 ShotPackage。**不通过即抛异常**（fail-closed）。

    参数
    ----
    package : ShotPackage dict（`docs/contract/schemas/shot-package.schema.json`）
    manifest : ContextManifest dict；给了就一并校验并做交叉比对
    provider_payload : 实际 provider 请求；给了就做 canary 扫描
    require_original : 是否要求 `source_mode == "original"`（原创链默认 True）

    返回
    ----
    {"version": ..., "shot_set_hash": ..., "context_manifest_hash": ..., "shot_count": N}

    失败
    ----
    抛 `ContractRejected`。**被拒绝的校验不得留下任何副作用**
    （本函数是纯函数：不写文件、不碰数据库）。
    """
    modules = load_contract_modules()

    # ── ① schema 层 ────────────────────────────────────────────────
    schema = modules["shot_package_schema"]
    if schema is None:
        raise ContractRejected("schema", [
            "shot-package schema 缺失或不可读：%s" % (SCHEMA_DIR / "shot-package.schema.json")])
    try:
        from jsonschema import Draft7Validator
    except ImportError:
        raise ContractRejected("schema", ["缺 jsonschema，无法执行 schema 层（fail-closed）"])
    errors = [
        "%s: %s" % ("/".join(str(p) for p in e.absolute_path) or "<root>", e.message)
        for e in Draft7Validator(schema).iter_errors(package)
    ]
    if errors:
        raise ContractRejected("schema", errors)

    # ── ② 语义层（复用 P2-01）─────────────────────────────────────
    semantic = _semantic_failures(schema, package)
    if semantic:
        raise ContractRejected("semantic", semantic)

    # ── ③ source_mode 门禁 ────────────────────────────────────────
    if require_original and package.get("source_mode") != "original":
        raise ContractRejected("source_mode", [
            "原创链只接受 source_mode == 'original'，收到 %r" % (package.get("source_mode"),)])

    # ── ④ ContextManifest 层 + 交叉校验 + canary（复用 P2-03）──────
    context_manifest_hash = package.get("context_manifest_hash")
    if manifest is not None:
        cm = modules["p2_03_context_manifest"]
        if cm is None:
            raise ContractRejected("manifest", [
                "ContextManifest 模块不可用（context_manifest.py 缺失或加载失败）—— fail-closed"])
        o1_consume = getattr(cm, "o1_consume", None)
        if o1_consume is None:
            raise ContractRejected("manifest", [
                "ContextManifest 模块缺少 o1_consume —— fail-closed"])
        result = o1_consume(package, manifest, provider_payload)
        if not result.get("ok"):
            raise ContractRejected(result.get("stage") or "manifest",
                                  result.get("failures") or ["ContextManifest 联合校验未通过"])
    elif context_manifest_hash is None:
        raise ContractRejected("manifest", [
            "缺 context_manifest_hash（ShotPackage 必填），且未提供 ContextManifest 供校验"])

    return {
        "version": O1_VERSION,
        "shot_set_hash": package.get("shot_set_hash"),
        "context_manifest_hash": context_manifest_hash,
        "shot_count": len(package.get("shots") or []),
        "source_mode": package.get("source_mode"),
    }


def validate_o1(payload: dict) -> dict:
    """O1 节点入口：**六要素齐全才执行**，缺一项即拒。

    payload 结构（由 `core.film_bridge.schemas.o1-input.schema.json` 约束）：

        {
          "node": "O1",
          "version": "original/o1/1",
          "shot_package": {...},
          "context_manifest": {...} | None,
          "provider_payload": {...} | None
        }

    六要素缺任一项 → 拒绝（这是**节点定义层**的 fail-closed，
    与**数据层**的校验失败是两回事，都拒绝）。
    """
    for field in ("node", "version", "shot_package"):
        if not payload.get(field):
            raise ContractRejected("input", ["缺必填：%s" % field], node="O1")

    package = payload["shot_package"]
    if not isinstance(package, dict):
        raise ContractRejected("input", ["shot_package 必须是对象"], node="O1")

    result = validate_shot_package(
        package,
        manifest=payload.get("context_manifest"),
        provider_payload=payload.get("provider_payload"),
    )
    result["node"] = "O1"
    result["declared_version"] = payload["version"]
    return result
