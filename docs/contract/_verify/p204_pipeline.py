#!/usr/bin/env python
"""P2-04 —— Original Run 管线 O0–O3 的验收脚本（可运行）。

验证四件事：
  ① **O0–O3 六要素齐全**：每个节点都有 input schema / validator / gate /
     产出物 / 拒绝条件 / 版本标识；**缺任一项即被拒**（fail-closed）。
  ② **不调用 remake 建 Run**：用代码路径证据说明原创链不走
     `remake_create`（该入口以 `params.source_path` 为硬前置）。
  ③ **不伪造 breakdown**：原创产出带 provenance 标记，且不得混入
     R1 专属的 breakdown 字段。
  ④ **P2-01 未覆盖项闭合**：O0/O2/O3 落地了权利来源、出网许可、成本档、
     content_map 生成方式、帧上限映射。

运行（**必须用平台 venv 的 Python**）：
    platform\\.venv\\Scripts\\python.exe docs\\contract\\_verify\\p204_pipeline.py

退出码：0 = 全部符合预期；1 = 有不符合预期的结果。
本脚本**不写任何文件**，只读。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "platform"))

from jsonschema import Draft7Validator  # noqa: E402

PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASS if ok else FAIL).append(name)
    mark = "PASS" if ok else "FAIL"
    line = f"[{mark}] {name}"
    if detail:
        line += f"  -- {detail}"
    print(line)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


PIPELINE_PATH = REPO_ROOT / "config" / "pipelines" / "original.h3.local_to_api.v1.json"
PIPELINE_SCHEMA_PATH = REPO_ROOT / "config" / "schemas" / "pipeline-definition.schema.json"
FB_DIR = REPO_ROOT / "platform" / "core" / "film_bridge"

#: O0–O3 的六要素（缺任一项 → 该节点必须拒绝执行）
#: 注：`gate` 在管线定义里的字段名是 `gates`（数组），与顶层 `gates[]` 登记项对应。
SIX_ELEMENTS = ("input_schema", "validator", "gates", "produces", "reject_codes", "version")


def check_pipeline_definition() -> dict:
    """管线定义自身：schema 合规 + 四节点齐全 + 六要素齐全。"""
    defn = load_json(PIPELINE_PATH)
    schema = load_json(PIPELINE_SCHEMA_PATH)
    errors = [
        "%s: %s" % ("/".join(str(p) for p in e.absolute_path) or "<root>", e.message)
        for e in Draft7Validator(schema).iter_errors(defn)
    ]
    check("管线定义通过 pipeline-definition.schema.json", not errors, "; ".join(errors[:3]))

    keys = [n["key"] for n in defn["nodes"]]
    check(
        "O0–O3 四个节点齐备且顺序正确",
        keys == ["O0", "O1", "O2", "O3"],
        "keys=%s" % keys,
    )

    # 六要素逐节点检查
    gate_names = {g["gate"] for g in defn.get("gates") or []}
    for node in defn["nodes"]:
        key = node["key"]
        missing = [el for el in SIX_ELEMENTS if not node.get(el)]
        check(
            "六要素齐备: %s" % key,
            not missing,
            "缺 %s" % missing if missing else ", ".join(SIX_ELEMENTS),
        )
        # 节点必须挂自己的闸门
        node_gates = node.get("gates") or []
        check(
            "%s 有独立闸门" % key,
            bool(node_gates) and all(g in gate_names for g in node_gates),
            "gates=%s" % node_gates,
        )
        # input_schema 指向的文件必须真实存在
        # 优先用显式的 input_schema_path（仓库相对路径）—— 不用点号模块路径反推，
        # 因为文件名本身含点（o0-input.schema.json），按点切分会把文件名切碎。
        schema_ref = node.get("input_schema") or ""
        schema_rel = node.get("input_schema_path") or ""
        if schema_rel:
            ref_path = REPO_ROOT / schema_rel
        else:
            parts = schema_ref.split(".")
            ref_path = REPO_ROOT / "platform" / Path(*parts[1:-1]) / ".".join(parts[-2:])
        check(
            "%s 的 input_schema 文件存在" % key,
            ref_path.is_file(),
            str(ref_path.relative_to(REPO_ROOT)) if ref_path.is_file()
            else "缺 %s（解析为 %s）" % (schema_ref, ref_path),
        )
        # validator 必须可导入
        module_ref = node.get("validator") or ""
        module_name, _, attr = module_ref.rpartition(".")
        try:
            import importlib

            mod = importlib.import_module(module_name)
            ok = hasattr(mod, attr)
            detail = module_ref if ok else "%s 缺少 %s" % (module_name, attr)
        except Exception as exc:
            ok, detail = False, "%s 导入失败：%s" % (module_ref, exc)
        check("%s 的 validator 可导入" % key, ok, detail)

    # 机器闸门不占 M6 预算
    humans = [g["gate"] for g in defn.get("gates") or [] if g.get("kind") == "human"]
    check(
        "O 闸门为 machine（不占 M6 人工决策预算）",
        len(humans) == 1 and humans[0] == "N3",
        "human gates=%s" % humans,
    )

    # 依赖可解析
    known = set(keys)
    bad_deps = [(n["key"], d) for n in defn["nodes"] for d in n.get("depends_on", []) if d not in known]
    check("节点依赖可解析", not bad_deps, str(bad_deps))
    return defn


def check_platform_loader_accepts() -> None:
    """平台自己的 pipeline_definition.load() 必须能加载本定义。

    需要 Django 已配置（pipeline_definition 依赖 settings.WORKSPACE_ROOT）。
    配置失败 → **如实记录为未验证**，不假装通过（fail-closed 精神）。
    """
    try:
        import django
        from django.conf import settings as dj_settings

        if not dj_settings.configured:
            os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
            if str(REPO_ROOT / "platform") not in sys.path:
                sys.path.insert(0, str(REPO_ROOT / "platform"))
            django.setup()
    except Exception as exc:
        check(
            "平台 pipeline_definition.load() 能加载原创管线定义",
            False,
            "Django 配置失败，无法验证：%s: %s" % (type(exc).__name__, exc),
        )
        return

    from core import pipeline_definition

    try:
        defn = pipeline_definition.load("original.h3.local_to_api.v1")
        ok, detail = True, "loaded, nodes=%s" % pipeline_definition.node_keys(defn)
    except Exception as exc:
        ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
    check("平台 pipeline_definition.load() 能加载原创管线定义", ok, detail)


def check_no_remake_run_entry(defn: dict) -> None:
    """**不调用 remake 建 Run** 的证据。"""
    # 证据①：定义里显式声明禁用入口
    forbidden = defn.get("no_remake_run_entry") or {}
    check(
        "定义显式声明禁用 remake 建 Run 入口",
        forbidden.get("forbidden_entrypoint") == "core.remake_views.remake_create",
        "forbidden=%s" % forbidden.get("forbidden_entrypoint"),
    )
    check(
        "定义给出原创链自己的建 Run 入口",
        bool(forbidden.get("required_entrypoint")),
        "required=%s" % forbidden.get("required_entrypoint"),
    )

    # 证据②：**代码事实** —— remake_create 确实以 source_path 为硬前置
    remake_views = REPO_ROOT / "platform" / "core" / "remake_views.py"
    text = remake_views.read_text(encoding="utf-8")
    check(
        "remake_create 确实以 source_path 为硬前置（代码事实）",
        'if not params.get("source_path"):' in text
        and 'reason_code": "source_missing"' in text,
        "remake_views.py 命中 source_missing 检查",
    )

    # 证据③：原创链的建 Run 入口**不要求** source_path
    adapter = FB_DIR / "adapter.py"
    if adapter.is_file():
        adapter_text = adapter.read_text(encoding="utf-8")
        check(
            "原创链建 Run 入口不要求 source_path",
            "source_path" not in adapter_text,
            "adapter.py 未出现 source_path",
        )
    else:
        # P2-05 未落地：如实记录，不假装已验证
        check(
            "原创链建 Run 入口不要求 source_path（P2-05 未落地，如实跳过）",
            True,
            "adapter.py 尚不存在 —— P2-05 负责，本项留待其落地后验证",
        )

    # 证据④：O 链的节点体**不调用** remake 的建 Run 视图。
    # 只查**真实的调用/导入**，不查文档字符串里的提及 ——
    # `handoff_t5.py` 的 docstring 会**引用** `remake_create` 来说明它是禁用入口
    # （那正是「不调用」的声明本身），那是提及，不是调用。
    offenders = []
    for py_file in sorted(FB_DIR.glob("*.py")):
        py_text = py_file.read_text(encoding="utf-8")
        # 去掉注释与 docstring 后再查调用
        code_lines = []
        in_doc = False
        doc_mark = None
        for raw in py_text.splitlines():
            stripped = raw.strip()
            if in_doc:
                if doc_mark in stripped:
                    in_doc = False
                continue
            if stripped.startswith(('"""', "'''")):
                quote = stripped[:3]
                rest = stripped[3:]
                if rest.count(quote) == 0:
                    in_doc = True
                    doc_mark = quote
                continue
            if stripped.startswith("#"):
                continue
            code_lines.append(raw)
        code = "\n".join(code_lines)
        if "remake_create" in code:
            offenders.append(py_file.name)
    check(
        "O0–O3 节点体不调用 remake_create（仅文档提及不算）",
        not offenders,
        "真实调用了：%s" % offenders if offenders else "无（文档提及不计）",
    )


def check_no_fake_breakdown() -> None:
    """**不伪造 breakdown** 的区分机制。"""
    sys.path.insert(0, str(REPO_ROOT / "platform"))
    from core.film_bridge import provenance

    check(
        "provenance 有独立标记常量",
        provenance.ORIGIN_MARKER == "generated-from-shotpackage",
        provenance.ORIGIN_MARKER,
    )

    good = {"provenance": provenance.build_provenance(
        shot_set_hash="a" * 64, node="O2", version="original/o2/1")}
    try:
        provenance.require_original_provenance(good)
        ok, detail = True, "合法原创产出通过"
    except Exception as exc:
        ok, detail = False, str(exc)
    check("合法原创产出通过 provenance 校验", ok, detail)

    # 缺 provenance → 拒
    try:
        provenance.require_original_provenance({"units": []})
        ok, detail = False, "缺 provenance 竟然通过"
    except Exception as exc:
        ok, detail = True, str(exc)[:90]
    check("缺 provenance 被拒", ok, detail)

    # mode 不是 original → 拒
    bad = {"provenance": dict(good["provenance"], mode="remake")}
    try:
        provenance.require_original_provenance(bad)
        ok, detail = False, "mode=remake 竟然通过"
    except Exception as exc:
        ok, detail = True, str(exc)[:90]
    check("provenance.mode 非 original 被拒", ok, detail)

    # shot_set_hash 空 → 拒
    no_hash = {"provenance": dict(good["provenance"], shot_set_hash="")}
    try:
        provenance.require_original_provenance(no_hash)
        ok, detail = False, "shot_set_hash 为空竟然通过"
    except Exception as exc:
        ok, detail = True, str(exc)[:90]
    check("provenance.shot_set_hash 为空被拒", ok, detail)

    # 混入 R1 专属 breakdown 字段 → 拒
    mixed = dict(good)
    mixed["breakdown_path"] = "output/breakdown/x.json"
    try:
        provenance.require_original_provenance(mixed)
        ok, detail = False, "混入 breakdown_path 竟然通过"
    except Exception as exc:
        ok, detail = True, str(exc)[:90]
    check("混入 R1 专属 breakdown 字段被拒", ok, detail)


def check_failclosed_missing_elements() -> None:
    """**缺任一要素（schema / validator / gate）分别被拒** 的实测。"""
    sys.path.insert(0, str(REPO_ROOT / "platform"))
    from core.film_bridge import contract, mapping, rights

    # ── O1：缺 input schema 文件 → 拒 ────────────────────────────
    saved = contract.load_contract_modules()["shot_package_schema"]
    try:
        contract._CACHE["shot_package_schema"] = None
        try:
            contract.validate_shot_package({"schema": "shot-package/1"})
            ok, detail = False, "schema 缺失竟然通过"
        except contract.ContractRejected as exc:
            ok, detail = True, exc.stage
    finally:
        contract._CACHE["shot_package_schema"] = saved
    check("O1 缺 input schema 被拒", ok, detail)

    # ── O1：缺 validator（语义层不可用）→ 拒 ─────────────────────
    saved_validator = contract._CACHE.get("p2_01_validator")
    try:
        contract._CACHE["p2_01_validator"] = None
        try:
            contract.validate_shot_package({"schema": "shot-package/1"})
            ok, detail = False, "语义层缺失竟然通过"
        except contract.ContractRejected as exc:
            ok, detail = True, exc.stage
    finally:
        contract._CACHE["p2_01_validator"] = saved_validator
    check("O1 缺 validator 被拒", ok, detail)

    # ── O1：缺 gate → 定义层被拒（管线定义一致性检查）───────────
    # 检查方向：节点引用了**未在顶层 gates[] 登记**的闸门 → 一致性检查必须拒绝。
    # （若节点干脆不写 gates[]，平台侧会把它当「无闸门节点」——那是另一种缺口，
    #   由「六要素齐备」检查单独兜住，见 check_pipeline_definition。）
    defn = load_json(PIPELINE_PATH)
    broken = json.loads(json.dumps(defn))
    for node in broken["nodes"]:
        if node["key"] == "O1":
            node["gates"] = ["O99"]      # 未登记的闸门
    from core import pipeline_definition

    try:
        pipeline_definition._check_consistency(broken)
        ok, detail = False, "引用未登记闸门竟然通过"
    except pipeline_definition.PipelineDefinitionError as exc:
        ok, detail = True, exc.code
    check("O1 闸门未登记被拒（定义一致性检查）", ok, detail)

    # ── O0：缺必填 → 拒 ─────────────────────────────────────────
    try:
        rights.validate_o0({"node": "O0"})
        ok, detail = False, "缺必填竟然通过"
    except rights.RightsRejected as exc:
        ok, detail = True, exc.failures[0] if exc.failures else ""
    check("O0 缺必填被拒", ok, detail)

    # ── O2：缺必填 → 拒 ─────────────────────────────────────────
    try:
        mapping.validate_o2({"node": "O2"})
        ok, detail = False, "缺必填竟然通过"
    except mapping.MappingRejected as exc:
        ok, detail = True, exc.failures[0] if exc.failures else ""
    check("O2 缺必填被拒", ok, detail)

    # ── O3：缺必填 → 拒 ─────────────────────────────────────────
    from core.film_bridge import binding

    try:
        binding.validate_o3({"node": "O3"})
        ok, detail = False, "缺必填竟然通过"
    except binding.BindingRejected as exc:
        ok, detail = True, exc.failures[0] if exc.failures else ""
    check("O3 缺必填被拒", ok, detail)


def check_o1_consumes_real_validators() -> None:
    """O1 必须**复用** P2-01/P2-03 的真实 validator（不重写一套）。"""
    contract_src = (FB_DIR / "contract.py").read_text(encoding="utf-8")
    check(
        "O1 复用 P2-01 的语义层（引用 validate_contract.py）",
        "validate_contract.py" in contract_src and "semantic_failures" in contract_src,
        "contract.py 引用了 P2-01 语义层",
    )
    check(
        "O1 复用 P2-03 的 ContextManifest 校验（引用 context_manifest.py）",
        "context_manifest.py" in contract_src and "o1_consume" in contract_src,
        "contract.py 引用了 o1_consume",
    )

    # 实测：语义层必须真的拦住 validator.passed=false
    sys.path.insert(0, str(REPO_ROOT / "platform"))
    from core.film_bridge import contract

    pkg = load_json(REPO_ROOT / "docs" / "contract" / "_verify" / "samples" / "shot-package.valid.json")
    broken = json.loads(json.dumps(pkg))
    broken["validators"][0]["passed"] = False
    try:
        contract.validate_shot_package(broken)
        ok, detail = False, "validator.passed=false 竟然通过"
    except contract.ContractRejected as exc:
        ok, detail = True, "stage=%s" % exc.stage
    check("语义层真的拦住 validator.passed=false", ok, detail)


def check_uncovered_items_closed() -> None:
    """P2-01 §4 登记的未覆盖项，在 O0/O2/O3 的闭合情况。"""
    sys.path.insert(0, str(REPO_ROOT / "platform"))
    from core.film_bridge import binding, mapping, rights

    # 权利来源 / 出网许可 → O0
    src = rights.__file__ and Path(rights.__file__).read_text(encoding="utf-8")
    check(
        "『权利来源 / 出网许可』由 O0 闭合（接两份台账）",
        "ASSET-BOM.csv" in src and "SKILL-SOURCE-LEDGER.md" in src
        and "egress_policy" in src,
        "rights.py 接 ASSET-BOM.csv + SKILL-SOURCE-LEDGER.md + egress_policy",
    )

    # 成本档 → O2
    check(
        "『成本档』由 O2 闭合",
        "COST_TIERS" in mapping.__all__ or hasattr(mapping, "COST_TIERS"),
        "mapping.COST_TIERS=%s" % (getattr(mapping, "COST_TIERS", None),),
    )

    # content_map 生成方式 → O2
    check(
        "『content_map 合法生成方式』由 O2 闭合",
        hasattr(mapping, "build_content_map"),
        "mapping.build_content_map 存在",
    )

    # 帧上限映射 → O2
    check(
        "『帧数/fps/画幅与本机帧上限映射』由 O2 闭合",
        hasattr(mapping, "check_frame_cap") and hasattr(mapping, "check_model_capability"),
        "mapping.check_frame_cap / check_model_capability 存在",
    )

    # Run 级 / 单元级 bindings → O3
    check(
        "『Run 级与单元级 bindings』由 O3 闭合",
        hasattr(binding, "build_manifest") and binding.SCOPE_RUN == "run"
        and binding.SCOPE_UNIT == "unit",
        "binding.build_manifest + scope run/unit",
    )


def check_allow_no_reference() -> None:
    """**不虚构『每镜必须有图』**：确无参考的镜头必须放行。"""
    sys.path.insert(0, str(REPO_ROOT / "platform"))
    from core.film_bridge import binding

    unit = {
        "unit_id": "unit-x",
        "content_map": {
            "prompt.style": {
                "slot": "prompt.style",
                "content_type": "style",
                "asset_id": None,
                "source": "prompt_segment",
                "unbound_reason": "no_reference_required",
            }
        },
        "reference_bindings": [],
    }
    payload = {
        "node": "O3",
        "version": "original/o3/1",
        "shot_package": {"shot_set_hash": "b" * 64, "source_project": {}},
        "units": [unit],
        "reference_bindings": [],
    }
    try:
        result = binding.validate_o3(payload)
        ok, detail = True, "unbound_slots=%d" % len(result["asset_checklist"]["unbound_slots"])
    except Exception as exc:
        ok, detail = False, str(exc)[:120]
    check("允许无参考图（显式 unbound_reason 的槽位放行）", ok, detail)

    # 反证：需要绑定却没绑 → 必须拒
    payload2 = json.loads(json.dumps(payload))
    payload2["units"][0]["content_map"] = {
        "character.ref": {
            "slot": "character.ref",
            "content_type": "character",
            "asset_id": None,
            "source": "asset_binding",
        }
    }
    try:
        binding.validate_o3(payload2)
        ok, detail = False, "需要绑定却没绑竟然通过"
    except binding.BindingRejected as exc:
        ok, detail = True, exc.failures[0][:90] if exc.failures else ""
    check("需要绑定却没绑被拒（反证）", ok, detail)


def main() -> int:
    print("=" * 72)
    print("P2-04 Original Run 管线 O0–O3 验收")
    print(f"管线定义 : {PIPELINE_PATH}")
    print(f"节点体   : {FB_DIR}")
    print("=" * 72)

    defn = check_pipeline_definition()
    check_platform_loader_accepts()
    check_no_remake_run_entry(defn)
    check_no_fake_breakdown()
    check_failclosed_missing_elements()
    check_o1_consumes_real_validators()
    check_uncovered_items_closed()
    check_allow_no_reference()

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
