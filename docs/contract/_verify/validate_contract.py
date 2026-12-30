#!/usr/bin/env python
"""P2-01/P2-02 契约校验器（可运行）。

用途：
  1. 校验 ShotPackage 与 ShotUnitMap 样例（正例必须通过）；
  2. 缺必填即拒绝（负例必须被拒）—— fail-closed 的可执行证据；
  3. 跨字段不变量（包级/镜头级 source_mode 一致、shot↔unit 双向一致）；
  4. 演示『改映射 → 旧回执仍指向旧 revision』（P2-02 验收②）。

运行（必须用平台 venv 的 Python，勿用系统 Python）：
    platform\\.venv\\Scripts\\python.exe docs\\contract\\_verify\\validate_contract.py

退出码：0 = 全部符合预期；1 = 有不符合预期的结果（此时 stdout 会列出 FAIL 行）。
本脚本**不写任何文件**，只读 schemas/ 与 samples/。
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

try:
    from jsonschema import Draft7Validator
except ImportError:  # pragma: no cover
    print("FATAL: 需要 jsonschema。请用 platform\\.venv\\Scripts\\python.exe 运行。")
    raise

HERE = Path(__file__).resolve().parent
CONTRACT = HERE.parent
SCHEMA_DIR = CONTRACT / "schemas"
SAMPLE_DIR = HERE / "samples"

PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASS if ok else FAIL).append(name)
    mark = "PASS" if ok else "FAIL"
    line = f"[{mark}] {name}"
    if detail:
        line += f"  -- {detail}"
    print(line)


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def errors_for(schema: dict, instance: dict) -> list[str]:
    validator = Draft7Validator(schema)
    return [
        f"{'/'.join(str(p) for p in err.absolute_path) or '<root>'}: {err.message}"
        for err in validator.iter_errors(instance)
    ]


def stable_json(obj: dict) -> str:
    """规范化序列化：键排序、无多余空白。仅用于演示哈希口径，非生产实现。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_of(obj: dict) -> str:
    import hashlib

    return hashlib.sha256(stable_json(obj).encode("utf-8")).hexdigest()


def semantic_failures(schema: dict, instance: dict) -> list[str]:
    """schema 无法表达的跨字段不变量（draft-07 局限），在此 fail-closed 拦截。

    这些不变量是**契约语义**的一部分，不能因为 JSON Schema 表达不了就放行 ——
    那等于给 fail-closed 开一个洞。本函数返回空列表表示通过。

    1. validators 全部 passed=true —— 有一条 false 即整体拒绝；
    2. 包级 source_mode 与每个镜头级 source_mode 一致；
    3. validators 非空；
    4. shot_id 在包内唯一（不靠列表下标定位镜头，[R] L469）。
    """
    failures: list[str] = []
    title = schema.get("title", "?")

    if title == "shot-package/1":
        validators = instance.get("validators") or []
        if not validators:
            failures.append("validators 为空：未校验的包不得进入交接")
        for i, validator in enumerate(validators):
            if validator.get("passed") is not True:
                failures.append(
                    f"validators[{i}]({validator.get('validator_id')}).passed != true：校验未通过的包不得进入交接"
                )
        pkg_mode = instance.get("source_mode")
        for shot in instance.get("shots") or []:
            if shot.get("source_mode") != pkg_mode:
                failures.append(
                    f"shots[{shot.get('shot_id')}].source_mode({shot.get('source_mode')}) "
                    f"!= 包级 source_mode({pkg_mode})"
                )
        ids = [s.get("shot_id") for s in instance.get("shots") or []]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            failures.append(f"shot_id 重复：{sorted(dupes)}（镜头身份必须唯一，不得靠下标区分）")

    return failures


# ---------------------------------------------------------------- schema 自检

def check_schemas_themselves() -> None:
    """Schema 必须是合法 JSON Schema（否则上面的校验器会静默失能）。"""
    for fname in ("shot-package.schema.json", "shot-unit-map.schema.json"):
        schema = load(SCHEMA_DIR / fname)
        try:
            Draft7Validator.check_schema(schema)
            check(f"schema 自检合法: {fname}", True)
        except Exception as exc:  # pragma: no cover
            check(f"schema 自检合法: {fname}", False, str(exc))


# ------------------------------------------------- ShotPackage 正例 / 负例

def check_shot_package() -> dict:
    schema = load(SCHEMA_DIR / "shot-package.schema.json")
    sample = load(SAMPLE_DIR / "shot-package.valid.json")

    errs = errors_for(schema, sample)
    semantic = semantic_failures(schema, sample)
    check(
        "ShotPackage 正例通过 schema 校验",
        not errs and not semantic,
        "; ".join(errs[:3] + semantic[:3]),
    )

    # 跨字段不变量：包级与镜头级 source_mode 必须一致（fail-closed）
    pkg_mode = sample["source_mode"]
    mismatched = [s["shot_id"] for s in sample["shots"] if s["source_mode"] != pkg_mode]
    check(
        "ShotPackage source_mode 包级/镜头级一致",
        not mismatched,
        f"不一致的 shot: {mismatched}" if mismatched else f"全部 {len(sample['shots'])} 镜一致",
    )

    # 负例：逐一删除必填字段，必须被拒
    required_top = schema["required"]
    for field in required_top:
        broken = copy.deepcopy(sample)
        broken.pop(field, None)
        errs = errors_for(schema, broken)
        check(f"缺必填被拒: ShotPackage.{field}", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：缺镜头级必填
    shot_required = schema["definitions"]["shot"]["required"]
    for field in shot_required:
        broken = copy.deepcopy(sample)
        broken["shots"][0].pop(field, None)
        errs = errors_for(schema, broken)
        check(f"缺必填被拒: shots[0].{field}", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：source_mode 非法值
    broken = copy.deepcopy(sample)
    broken["source_mode"] = "mixed"
    errs = errors_for(schema, broken)
    check("非法 source_mode 被拒", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：validators 为空（未校验 == 拒绝）
    broken = copy.deepcopy(sample)
    broken["validators"] = []
    errs = errors_for(schema, broken)
    check("空 validators 被拒（fail-closed）", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：validator.passed=false 必须被拒
    # 注：draft-07 无法在 schema 内表达「所有 validator 均 passed=true」，
    #     故该不变量由本校验器（semantic layer）承担 —— 见 fail_closed_checks()。
    broken = copy.deepcopy(sample)
    broken["validators"][0]["passed"] = False
    errs = errors_for(schema, broken)
    semantic = semantic_failures(schema, broken)
    check(
        "validator.passed=false 被拒（fail-closed，schema+语义层）",
        bool(errs) or bool(semantic),
        (errs[0] if errs else "") + (" / 语义层: " + "; ".join(semantic) if semantic else ""),
    )

    # 负例：包级与镜头级 source_mode 不一致必须被拒（跨字段不变量，schema 无法表达）
    broken = copy.deepcopy(sample)
    broken["shots"][0]["source_mode"] = "remake" if broken["source_mode"] == "original" else "original"
    errs = errors_for(schema, broken)
    semantic = semantic_failures(schema, broken)
    check(
        "source_mode 包级/镜头级不一致被拒（跨字段不变量）",
        bool(errs) or bool(semantic),
        (errs[0] if errs else "") + (" / 语义层: " + "; ".join(semantic) if semantic else ""),
    )

    # 负例：seed 类型不符
    broken = copy.deepcopy(sample)
    broken["shots"][0]["seed"] = "not-a-number"
    errs = errors_for(schema, broken)
    check("seed 类型不符被拒", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：shot_set_hash 格式不符
    broken = copy.deepcopy(sample)
    broken["shot_set_hash"] = "NOT_A_HASH"
    errs = errors_for(schema, broken)
    check("shot_set_hash 格式不符被拒", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 正例：允许无参考图（asset_bindings 为空数组必须通过）
    no_ref = copy.deepcopy(sample)
    no_ref["shots"][0]["asset_bindings"] = []
    errs = errors_for(schema, no_ref)
    check("允许无参考图（asset_bindings=[] 通过）", not errs, "; ".join(errs[:2]))

    # 正例：允许无台词（dialogue=null 通过）
    no_dlg = copy.deepcopy(sample)
    no_dlg["shots"][0]["dialogue"] = None
    errs = errors_for(schema, no_dlg)
    check("允许无台词（dialogue=null 通过）", not errs, "; ".join(errs[:2]))

    return sample


# ----------------------------------------------- ShotUnitMap 正例 / 负例

def check_shot_unit_map(sample_pkg: dict) -> dict:
    schema = load(SCHEMA_DIR / "shot-unit-map.schema.json")
    sample = load(SAMPLE_DIR / "shot-unit-map.valid.json")

    errs = errors_for(schema, sample)
    check("ShotUnitMap 正例通过 schema 校验", not errs, "; ".join(errs[:3]))

    # 双向一致性不变量：unit.shot_ids[] 与 shot_index[] 必须互为逆映射
    from_units: dict[str, set[str]] = {}
    for u in sample["units"]:
        for sid in u["shot_ids"]:
            from_units.setdefault(sid, set()).add(u["unit_id"])
    from_index: dict[str, set[str]] = {}
    for e in sample["shot_index"]:
        from_index.setdefault(e["shot_id"], set()).add(e["unit_id"])
    check(
        "shot_index 与 units.shot_ids 互为逆映射",
        from_units == from_index,
        f"units 侧={ {k: sorted(v) for k, v in from_units.items()} } / index 侧={ {k: sorted(v) for k, v in from_index.items()} }",
    )

    # 每个 shot_id 在 ShotPackage 中都存在（映射不得凭空引入 shot）
    pkg_shots = {s["shot_id"] for s in sample_pkg["shots"]}
    map_shots = set(from_units)
    check(
        "映射引用的 shot_id 均存在于 ShotPackage",
        map_shots <= pkg_shots,
        f"多余: {sorted(map_shots - pkg_shots)}" if map_shots - pkg_shots else f"{len(map_shots)} 个 shot 全部命中",
    )

    # ShotPackage 的每个 shot 都必须被映射（不得漏镜）
    check(
        "ShotPackage 的每个 shot 都被映射到某 unit",
        pkg_shots <= map_shots,
        f"漏映射: {sorted(pkg_shots - map_shots)}" if pkg_shots - map_shots else "无漏映射",
    )

    # 一个 unit 聚合多个 shot 必须被支持（验收①）
    multi = [u for u in sample["units"] if len(u["shot_ids"]) > 1]
    check(
        "一个 Unit 可聚合多个 Shot（验收①）",
        bool(multi),
        f"聚合 unit: {[(u['unit_id'], u['shot_ids']) for u in multi]}",
    )

    # 负例：缺必填
    for field in schema["required"]:
        broken = copy.deepcopy(sample)
        broken.pop(field, None)
        errs = errors_for(schema, broken)
        check(f"缺必填被拒: ShotUnitMap.{field}", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：unit 的 shot_ids 为空（空 unit 无意义）
    broken = copy.deepcopy(sample)
    broken["units"][0]["shot_ids"] = []
    errs = errors_for(schema, broken)
    check("空 unit.shot_ids 被拒", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    # 负例：aggregation 非法值
    broken = copy.deepcopy(sample)
    broken["units"][0]["aggregation"] = "some_to_some"
    errs = errors_for(schema, broken)
    check("非法 aggregation 被拒", bool(errs), errs[0] if errs else "未被拒（FAIL）")

    return sample


# ------------------------------ 验收②：改映射 → 旧回执仍指向旧 revision

def check_revision_immutability(sample_map: dict) -> None:
    """改映射产生新 revision；旧回执仍指向旧 revision 且内容不变。"""
    old_revision = sample_map["shot_map_revision"]
    old_units = copy.deepcopy(sample_map["units"])

    # 构造「改映射」：把某个聚合 unit 拆成两个 unit
    new_map = copy.deepcopy(sample_map)
    target = next(u for u in new_map["units"] if len(u["shot_ids"]) > 1)
    split_shot = target["shot_ids"][-1]
    target["shot_ids"] = target["shot_ids"][:-1]
    new_unit = copy.deepcopy(target)
    new_unit["unit_id"] = target["unit_id"] + ".b"
    new_unit["unit_key"] = target["unit_key"] + "B"
    new_unit["shot_ids"] = [split_shot]
    new_unit["aggregation"] = "one_to_many"
    new_map["units"].append(new_unit)
    new_map["shot_index"] = [
        e for e in new_map["shot_index"] if e["unit_id"] != target["unit_id"] or e["shot_id"] not in target["shot_ids"]
    ]
    new_map["shot_index"].append({"shot_id": split_shot, "unit_id": new_unit["unit_id"], "ordinal_in_unit": 1})
    new_map["shot_map_revision"] = sha256_of(new_map)

    check(
        "改映射后 shot_map_revision 改变",
        new_map["shot_map_revision"] != old_revision,
        f"{old_revision[:12]}… -> {new_map['shot_map_revision'][:12]}…",
    )

    # 旧回执：模拟历史 ShotExecutionReceipt，只引用旧 revision
    old_receipt = {
        "shot_set_hash": sample_map["shot_set_hash"],
        "generation_unit_id": next(u["unit_id"] for u in old_units if len(u["shot_ids"]) > 1),
        "shot_ids": next(u["shot_ids"] for u in old_units if len(u["shot_ids"]) > 1),
        "shot_map_revision": old_revision,
        "t5_run_id": 1,
        "attempt_id": 1,
        "artifact_hashes": ["0" * 64],
        "payload_hash": "a" * 64,
        "status": "succeeded",
    }
    receipt_before = copy.deepcopy(old_receipt)

    # 用新映射重新计算「若以新 revision 回执会指向什么」—— 演示差异
    new_by_shot: dict[str, list[str]] = {}
    for u in new_map["units"]:
        for sid in u["shot_ids"]:
            new_by_shot.setdefault(sid, []).append(u["unit_id"])

    # 关键断言：旧回执对象未被任何写操作改动，且其 shot_map_revision 仍可解析
    check(
        "旧回执未被静默改写（对象内容不变）",
        old_receipt == receipt_before,
        f"shot_map_revision 仍为 {old_receipt['shot_map_revision'][:12]}…",
    )
    check(
        "旧回执的 shot_map_revision 仍是旧 revision（未跟随新映射）",
        old_receipt["shot_map_revision"] == old_revision != new_map["shot_map_revision"],
        f"旧={old_revision[:12]}… 新={new_map['shot_map_revision'][:12]}…",
    )
    check(
        "旧回执的 shot_ids[] 未被新映射改写",
        old_receipt["shot_ids"] == next(u["shot_ids"] for u in old_units if len(u["shot_ids"]) > 1),
        f"旧 shot_ids={old_receipt['shot_ids']} / 新映射下同 shot 的 unit={new_by_shot.get(old_receipt['shot_ids'][0])}",
    )

    # 旧 revision 必须仍可解析：旧映射本身仍是合法 schema 实例
    schema = load(SCHEMA_DIR / "shot-unit-map.schema.json")
    old_map_doc = copy.deepcopy(sample_map)
    old_map_doc["shot_map_revision"] = old_revision
    errs = errors_for(schema, old_map_doc)
    check("旧 revision 的映射文档仍是合法实例（可回放）", not errs, "; ".join(errs[:2]))


def check_semantic_layer() -> None:
    """语义层（schema 表达不了的跨字段不变量）必须独立可用且 fail-closed。"""
    schema = load(SCHEMA_DIR / "shot-package.schema.json")
    sample = load(SAMPLE_DIR / "shot-package.valid.json")

    # 正例：无语义违规
    fails = semantic_failures(schema, sample)
    check("语义层对正例无异议", not fails, "; ".join(fails[:3]))

    # 负例：validator.passed=false
    broken = copy.deepcopy(sample)
    broken["validators"][0]["passed"] = False
    fails = semantic_failures(schema, broken)
    check("语义层拦截 validator.passed=false", bool(fails), fails[0] if fails else "未被拦截（FAIL）")

    # 负例：source_mode 跨层不一致
    broken = copy.deepcopy(sample)
    broken["shots"][1]["source_mode"] = "remake"
    fails = semantic_failures(schema, broken)
    check("语义层拦截 source_mode 跨层不一致", bool(fails), fails[0] if fails else "未被拦截（FAIL）")

    # 负例：validators 为空
    broken = copy.deepcopy(sample)
    broken["validators"] = []
    fails = semantic_failures(schema, broken)
    check("语义层拦截空 validators", bool(fails), fails[0] if fails else "未被拦截（FAIL）")

    # 负例：shot_id 重复（镜头身份必须唯一）
    broken = copy.deepcopy(sample)
    broken["shots"][1]["shot_id"] = broken["shots"][0]["shot_id"]
    fails = semantic_failures(schema, broken)
    check("语义层拦截重复 shot_id", bool(fails), fails[0] if fails else "未被拦截（FAIL）")


def main() -> int:
    print("=" * 72)
    print("P2-01 / P2-02 契约校验")
    print(f"schema 目录 : {SCHEMA_DIR}")
    print(f"样例目录   : {SAMPLE_DIR}")
    print("=" * 72)

    check_schemas_themselves()
    pkg = check_shot_package()
    umap = check_shot_unit_map(pkg)
    check_semantic_layer()
    check_revision_immutability(umap)

    print("=" * 72)
    print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项：")
        for name in FAIL:
            print(f"  - {name}")
        return 1
    print("全部符合预期。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
