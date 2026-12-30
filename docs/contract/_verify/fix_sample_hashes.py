#!/usr/bin/env python
"""把样例中的占位哈希替换为确定性的合法 64 位十六进制。

样例里的哈希必须是**真实格式**的 sha256，否则 JSON Schema 的 `^[0-9a-f]{64}$`
会把正例判为非法 —— 那会让「正例通过」这条验收失去意义。
本脚本用 `sha256("toonflow-p2-sample/<tag>")` 生成可复现的占位值。

运行：
    platform\\.venv\\Scripts\\python.exe docs\\contract\\_verify\\fix_sample_hashes.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "samples"


def h(tag: str) -> str:
    return hashlib.sha256(f"toonflow-p2-sample/{tag}".encode("utf-8")).hexdigest()


def fix_package() -> None:
    path = SAMPLES / "shot-package.valid.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["context_manifest_hash"] = h("context_manifest")
    for shot in doc["shots"]:
        shot["revision"]["payload_hash"] = h(f"payload/{shot['shot_id']}")
        shot["revision"]["plan_hash"] = h(f"plan/{shot['shot_id']}")
        for binding in shot.get("asset_bindings", []):
            binding["asset_sha256"] = h(f"asset/{binding['asset_id']}")
    for i, validator in enumerate(doc["validators"], start=1):
        validator["input_hash"] = h(f"validator-input/{i}")
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"fixed {path.name}")


def fix_map() -> None:
    path = SAMPLES / "shot-unit-map.valid.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["shot_map_revision"] = h("shot_map_revision/v1")
    for unit in doc["units"]:
        for binding in unit.get("reference_bindings", []):
            binding["asset_sha256"] = h(f"asset/{binding['asset_id']}")
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"fixed {path.name}")


def verify() -> int:
    """复验：所有哈希字段都必须是 64 位十六进制。"""
    import re

    hex64 = re.compile(r"^[0-9a-f]{64}$")
    bad = 0
    for name in ("shot-package.valid.json", "shot-unit-map.valid.json"):
        doc = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
        for field in ("shot_set_hash", "context_manifest_hash", "shot_map_revision"):
            if field in doc:
                ok = bool(hex64.match(doc[field]))
                print(f"  {name}.{field}: len={len(doc[field])} {'OK' if ok else 'BAD'}")
                bad += 0 if ok else 1
        for shot in doc.get("shots", []):
            for key in ("payload_hash", "plan_hash"):
                value = shot.get("revision", {}).get(key)
                if value is not None:
                    ok = bool(hex64.match(value))
                    print(f"  {name}.{shot['shot_id']}.{key}: len={len(value)} {'OK' if ok else 'BAD'}")
                    bad += 0 if ok else 1
            for binding in shot.get("asset_bindings", []):
                value = binding.get("asset_sha256")
                if value is not None:
                    ok = bool(hex64.match(value))
                    print(f"  {name}.{shot['shot_id']}.asset_sha256: len={len(value)} {'OK' if ok else 'BAD'}")
                    bad += 0 if ok else 1
        for unit in doc.get("units", []):
            for binding in unit.get("reference_bindings", []):
                value = binding.get("asset_sha256")
                if value is not None:
                    ok = bool(hex64.match(value))
                    print(f"  {name}.{unit['unit_id']}.asset_sha256: len={len(value)} {'OK' if ok else 'BAD'}")
                    bad += 0 if ok else 1
    return bad


if __name__ == "__main__":
    fix_package()
    fix_map()
    print("--- verify ---")
    bad = verify()
    print("BAD =", bad)
    raise SystemExit(1 if bad else 0)
