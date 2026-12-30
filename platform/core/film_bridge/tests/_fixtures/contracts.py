"""契约装载器：读 `docs/contract/**` 的 schema、样例与校验模块。

**只读**：本模块从不写入 `docs/contract/`（那是契约 owner 的写范围）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parents[1]
PLATFORM_DIR = TESTS_DIR.parents[2]
REPO_ROOT = PLATFORM_DIR.parent
CONTRACT_DIR = REPO_ROOT / "docs" / "contract"
SCHEMA_DIR = CONTRACT_DIR / "schemas"
SAMPLES_DIR = CONTRACT_DIR / "_verify" / "samples"
VERIFY_DIR = CONTRACT_DIR / "_verify"

#: 契约名 → schema 文件名
SCHEMA_FILES = {
    "shot-package": "shot-package.schema.json",
    "shot-unit-map": "shot-unit-map.schema.json",
}

#: 契约名 → 样例文件名
SAMPLE_FILES = {
    "shot-package": "shot-package.valid.json",
    "shot-unit-map": "shot-unit-map.valid.json",
}


class ContractMissing(Exception):
    """契约文件尚未落地（骨架期正常状态）。"""


def load_json(path: Path) -> Any:
    if not path.exists():
        raise ContractMissing("契约文件缺失：%s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def load_schema(name: str) -> dict:
    """载入契约 JSON Schema。"""
    if name not in SCHEMA_FILES:
        raise KeyError("未知契约名 %r；已登记：%s" % (name, ", ".join(sorted(SCHEMA_FILES))))
    return load_json(SCHEMA_DIR / SCHEMA_FILES[name])


def load_sample(name: str) -> dict:
    """载入契约样例（`_verify/samples/*.valid.json`）。"""
    if name not in SAMPLE_FILES:
        raise KeyError("未知契约名 %r；已登记：%s" % (name, ", ".join(sorted(SAMPLE_FILES))))
    return load_json(SAMPLES_DIR / SAMPLE_FILES[name])


def schema_errors(schema: dict, instance: Any) -> list[str]:
    """用 Draft-07 校验实例，返回错误列表（空 = 通过）。

    fail-closed 语义：error 列表非空即「被拒绝」。
    """
    from jsonschema import Draft7Validator

    validator = Draft7Validator(schema)
    return [
        "%s: %s" % ("/".join(str(p) for p in err.absolute_path) or "<root>", err.message)
        for err in sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    ]


def stable_json(obj: Any) -> str:
    """规范化 JSON（键排序、无多余空白、非 ASCII 原样保留）。

    与 `platform/core/schema_loader.py#canonical_json` 同语义，
    与 `docs/contract/_verify/context_manifest.py#canonical_json` 同语义。
    """
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256_of(obj: Any) -> str:
    """规范化 JSON 的 SHA256（与契约层 `sha256_of` 口径一致）。"""
    import hashlib

    return hashlib.sha256(stable_json(obj).encode("utf-8")).hexdigest()


def contract_context_manifest():
    """导入 `docs/contract/_verify/context_manifest.py`。

    契约 owner 的模块；本套件只**调用**其公开函数，不修改它。
    """
    import importlib.util

    path = VERIFY_DIR / "context_manifest.py"
    if not path.exists():
        raise ContractMissing("ContextManifest 模块缺失：%s" % path)
    spec = importlib.util.spec_from_file_location("_contract_context_manifest", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
