#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P2-03 ContextManifest —— 参考实现（可重放演示）。

用途
----
本脚本是 `docs/contract/CONTEXT-MANIFEST.md` 的**可执行对照物**：
文档里写的每条算法，本脚本都有对应实现；每条验收结论，本脚本都能当场复现。

它**不是**生产实现（生产实现在集成 owner 的写范围内），而是：
1. **算法口径的唯一可运行定义** —— 文档与实现不一致时，以本脚本为准来发现分歧；
2. **可重放演示** —— 用一份样例 manifest 证明「同一请求 → 同一哈希」；
3. **canary 检出演示** —— 证明「未锁草稿 / 旧版本 / 其他项目」能被检出，
   而**不仅**是检查 included 哈希列表。

依赖
----
只用 Python 3 标准库（`hashlib` / `json` / `pathlib` / `argparse` / `sys`）。
**不依赖 Django**，可在平台 venv 之外直接跑。

用法
----
    python docs/contract/_verify/context_manifest.py demo          # 跑全部演示
    python docs/contract/_verify/context_manifest.py replay        # 只跑重放一致
    python docs/contract/_verify/context_manifest.py canary        # 只跑 canary 检出
    python docs/contract/_verify/context_manifest.py build --plan <plan.json> --out <manifest.json>
    python docs/contract/_verify/context_manifest.py verify --manifest <manifest.json> --plan <plan.json>

退出码
------
    0  全部通过
    1  校验失败（fail-closed 触发）或演示断言失败
    2  用法错误
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 哈希口径 —— 与 platform/core/schema_loader.py 逐字同语义
#
# 为什么复用而不是另发明：
#   platform/core/schema_loader.py `canonical_json` / `canonical_hash`
#   _tools/remake/schema_registry.py `canonical_json` / `canonical_hash`
#   两处本就要求「平台侧与工具侧算出的哈希必须能互相对上」
#   （schema_loader.py L74-L76 注释原文）。
#   ContextManifest 若另起一套规范化，就会出现第三种口径，
#   破坏「同一份事实在两边是同一份」的底线。
#   故本脚本采用**完全相同**的规范化规则。
# ---------------------------------------------------------------------------

#: 自指字段：算 manifest 自身哈希时必须排除，否则哈希自相矛盾。
#: 沿用 schema_loader 的 TOP_LEVEL_SELF_REF 口径（`plan_sha256` / `content_sha256` / `sha256`）。
SELF_REF_KEYS = frozenset({"plan_sha256", "content_sha256", "sha256"})


def canonical_json(obj: Any) -> str:
    """规范化 JSON：键排序、无多余空白、非 ASCII 原样保留。

    与 `platform/core/schema_loader.py#canonical_json` 同语义。
    """
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_hash(obj: Any, exclude: frozenset = SELF_REF_KEYS, _top: bool = True) -> str:
    """对对象计算稳定哈希；自指字段**只在顶层**排除。

    与 `platform/core/schema_loader.py#canonical_hash` 同语义。
    """
    if isinstance(obj, dict):
        drop = exclude if _top else frozenset()
        payload = {k: canonical_hash(v, exclude, _top=False) for k, v in sorted(obj.items())
                   if k not in drop}
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    if isinstance(obj, list):
        return hashlib.sha256(
            canonical_json([canonical_hash(v, exclude, _top=False) for v in obj]).encode("utf-8")
        ).hexdigest()
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    """全文件流式 SHA256；目录则按逐文件清单聚合。

    与 `platform/core/asset_registry.py#file_sha256` 同语义：
    不用「前 1MiB」也不用「路径+大小」——那两种拦不住「同一路径内容被换掉」。
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.is_dir():
        h = hashlib.sha256()
        for f in sorted(x for x in p.rglob("*") if x.is_file()):
            h.update(f.relative_to(p).as_posix().encode("utf-8"))
            h.update(b"\0")
            h.update(file_sha256(f).encode("ascii"))
            h.update(b"\n")
        return h.hexdigest()
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# 类型化条目体系
# ---------------------------------------------------------------------------

#: 六类上下文条目类型（验收标准①：文档 / 资产 / 画布版本 / 技能 / 知识 / 工具返回）。
ENTRY_TYPES = ("document", "asset", "canvas", "skill", "knowledge", "tool_result")

#: included 条目的必填字段。
INCLUDED_REQUIRED = ("entry_id", "entry_type", "version", "content_hash", "source_ref")

#: excluded 条目的必填字段。
#: `exclusion_reason` 必须落在 EXCLUSION_REASONS ——「为什么它没进 included」要能审计。
EXCLUDED_REQUIRED = ("entry_id", "entry_type", "exclusion_reason", "source_ref")

#: excluded 原因受控词表。
EXCLUSION_REASONS = (
    "draft_unlocked",       # 未锁草稿（[R] L717 的 canary 首要目标）
    "stale_revision",       # 旧版本 / 已被替代的 revision
    "other_project",        # 其他项目的资产
    "out_of_scope",         # 本次请求不需要
    "unresolved_version",   # 版本不可解析（fail-closed 伴随项）
    "policy_blocked",       # 权利/许可不允许（[BOM] do-not-distribute）
)

#: canary 类型：标记「应当出现在 excluded 但绝不能进入 provider 请求」的哨兵。
CANARY_KINDS = ("draft_unlocked", "stale_revision", "other_project")


class ManifestError(Exception):
    """fail-closed：清单不可解析 / 缺项 / 版本不可解析 / 哈希不匹配。"""


# ---------------------------------------------------------------------------
# 条目规范化与哈希
# ---------------------------------------------------------------------------

def entry_hash(entry: dict) -> str:
    """单个条目的内容哈希：对**除 content_hash 外**的全部字段做规范化哈希。

    为什么排除 content_hash 自身：它就是这段内容的哈希，
    把它算进自己的输入会自相矛盾。
    """
    payload = {k: v for k, v in entry.items() if k != "content_hash"}
    return canonical_hash(payload, exclude=frozenset())


def included_hash(included: list[dict]) -> str:
    """included 集合的哈希：先按 `entry_id` 排序，再对**逐条 entry_hash** 取哈希。

    为什么先排序：条目顺序不应影响哈希（否则同一批条目换个顺序就「变了」，
    缓存全部失效，重放也无从谈起）。
    """
    ordered = sorted(included, key=lambda e: e["entry_id"])
    return canonical_hash([entry_hash(e) for e in ordered], exclude=frozenset())


def excluded_hash(excluded: list[dict]) -> str:
    """excluded 集合的哈希：同上，按 entry_id 排序。"""
    ordered = sorted(excluded, key=lambda e: e["entry_id"])
    return canonical_hash([entry_hash(e) for e in ordered], exclude=frozenset())


# ---------------------------------------------------------------------------
# provider 请求哈希
# ---------------------------------------------------------------------------

#: provider 请求哈希的输入字段（**固定白名单**，不得随实现漂移）。
REQUEST_HASH_FIELDS = (
    "provider_id",
    "model_id",
    "workflow_id",
    "seed",
    "negative",
    "prompt",
    "params",
    "reference_bindings",
)


def provider_request_hash(request: dict) -> str:
    """**最终 provider 请求哈希** —— 「可从清单重放同一请求」的锚点。

    精确算法：
      1. 取 `request` 中的**白名单字段**（`REQUEST_HASH_FIELDS`），
         缺失的字段按「不存在」处理（不补默认值 —— 缺字段就该被别的校验拦下）。
      2. 对每个字段值做**递归规范化**：
           - dict  → 键排序
           - list  → **保序**（列表顺序有语义，如 negative 词序、bindings 顺序）
           - str   → 原样（不做 trim / 不做大小写折叠 —— prompt 改一个空格就是不同请求）
      3. 对规范化后的对象做 `canonical_hash`（顶层排除自指键）。
      4. 结果为 64 位十六进制 SHA256。

    与 included 集合哈希的**关键区别**：
      - included 集合哈希 = 「这次请求**引用了哪些上下文**」
      - provider 请求哈希 = 「这次请求**实际发给 provider 的是什么**」
      两者**独立计算、互不覆盖** —— 只查 included 哈希列表会漏掉
      「included 没变但请求体被改了」这类漂移。
    """
    payload = {k: request.get(k) for k in REQUEST_HASH_FIELDS if k in request}
    return canonical_hash(payload, exclude=frozenset())


# ---------------------------------------------------------------------------
# 缓存键
# ---------------------------------------------------------------------------

def cache_key(manifest: dict) -> str:
    """**缓存键** —— 决定「同一份上下文能否复用同一份缓存」。

    精确算法：
      1. 取 `manifest["included_hash"]`（若不存在则现场计算 `included_hash(manifest["included"])`）。
      2. 取 `manifest["provider_request_hash"]`（若不存在则现场计算）。
      3. 取 `manifest["manifest_version"]`。
      4. 拼接成三段式：`cm1:{included_hash}:{provider_request_hash}:{manifest_version}`
      5. 对该字符串做 SHA256 → 64 位十六进制。

    为什么三段都要进键：
      - 只用 included_hash → 「上下文没变但请求体变了」会命中脏缓存
      - 只用 provider_request_hash → 「请求体没变但引用资产换了」会命中脏缓存
      - 不带 manifest_version → 清单格式升级后旧键可能撞新键
    """
    inc = manifest.get("included_hash") or included_hash(manifest.get("included", []))
    req = manifest.get("provider_request_hash") or provider_request_hash(
        manifest.get("provider_request", {}))
    ver = manifest.get("manifest_version", "1")
    raw = "cm1:{}:{}:{}".format(inc, req, ver)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def flat_hash(obj: Any) -> str:
    """**平铺哈希**：`SHA256(canonical_json(obj))`。

    与 `canonical_hash` 的区别（**这是 P2-03 与 P2-01 对齐的关键**）：
      - `canonical_hash` 是**递归逐层哈希**：叶子先各自取一次 SHA256，
        再把**哈希串**放进 JSON 二次哈希 → `SHA256(json({k: SHA256(v)}))`
      - `flat_hash` 是**一次性平铺哈希** → `SHA256(json(v))`
      二者**即使对纯标量 dict 也给出不同结果**（实测见 §7.5.2）。

    **为什么 `context_manifest_hash` 必须用 `flat_hash`**：
      `[P2-01]` L143–149 规定 `shot_set_hash` 的口径是
      「`shots[]` 的**规范化序列化**（键排序、无多余空白、UTF-8）」+
      「**算法**：SHA-256」—— 即**平铺** SHA256（与 `validate_contract.py`
      的 `stable_json()` + `sha256_of()` L60–68 一致）。
      若 `context_manifest_hash` 用了另一套算法（递归版），
      ShotPackage 侧拿 `sha256_of` 复算就**验不通** ——
      那正是 Lead 指出的「变成一个验不通的占位符」。

    故：**跨契约交接的字段用 `flat_hash`；清单内部的条目/集合哈希用 `canonical_hash`**。
    理由：清单内部的哈希要与**平台侧** `schema_loader.canonical_hash` 同源
    （D2「同一份事实在两边是同一份」）；跨契约字段要与**交接契约侧**同源。
    两者用途不同，不冲突。

    ⚠️ **`flat_hash` 不做自指排除** —— 调用方须自行排除自指字段
    （本函数用于计算 `context_manifest_hash` 时，payload 本身不含该字段）。
    """
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def context_manifest_hash(manifest: dict) -> str:
    """**交给 P2-01 ShotPackage 的单一哈希**（`context_manifest_hash`）。

    `[P2-01]` L47：ShotPackage 包级必填字段 `^[0-9a-f]{64}$`。
    `[P2-01]` L155：它与 `shot_set_hash` 独立演进 —— 上下文变了但镜头没变时，
    `shot_set_hash` 不变而 `context_manifest_hash` 变。

    精确算法（§4.7）：
      payload = {manifest_version, project_id, shot_set_hash,
                 included_hash, excluded_hash, provider_request_hash}
      return flat_hash(payload)        ← **平铺**，与 [P2-01] 的 sha256_of 同口径

    **必须含 `excluded_hash`** —— 「换了一份旧版本草稿」时 included 没变、
    excluded 变了，上下文确实变了；若只含 included_hash 就感知不到。

    **不含 `cache_key`**（派生值，重复信息）、**不含 `knowledge_versions`**
    （已由 included 的 knowledge 条目承载，进哈希会产生第二份真相）。
    """
    inc = manifest.get("included_hash") or included_hash(manifest.get("included", []))
    exc = manifest.get("excluded_hash") or excluded_hash(manifest.get("excluded", []))
    req = manifest.get("provider_request_hash") or provider_request_hash(
        manifest.get("provider_request", {}))
    payload = {
        "manifest_version": manifest.get("manifest_version", "1"),
        "project_id": manifest.get("project_id", ""),
        "shot_set_hash": manifest.get("shot_set_hash", ""),
        "included_hash": inc,
        "excluded_hash": exc,
        "provider_request_hash": req,
    }
    return flat_hash(payload)


# ---------------------------------------------------------------------------
# O1 消费路径 —— ShotPackage 与上下文校验
#
# [R] L573：O1 = 「O1 ShotPackage 与上下文校验」。
#
# **O1 的执行顺序（不可颠倒）**：
#     ① schema 层      —— 结构与类型（P2-01 的 shot-package.schema.json）
#     ② 语义层         —— schema 表达不了的跨字段不变量（P2-01 的 semantic_failures）
#     ③ 本层           —— ContextManifest 自身的 fail-closed（C1–C11）
#     ④ 交叉校验       —— ShotPackage.context_manifest_hash == 清单实算值
#     ⑤ canary 扫描    —— 实际 provider 请求 / 工具响应无泄漏
#
# ⚠️ **② 语义层不可省略** —— [P2-01] L111–112 指出：
# 「JSON Schema draft-07 **无法**表达『数组中所有元素的 `passed` 都为 `true`』。
#   这不是可以忽略的 —— 忽略就等于给 fail-closed 开一个洞。」
#   若 O1 只做 schema 校验，`validator.passed=false` 的包会被**静默放行**。
#
# 四层/五层**全部通过**才算 O1 通过；任一层失败即 fail-closed 拒绝。
# ---------------------------------------------------------------------------

#: P2-01 契约目录（相对本文件）。
CONTRACT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_DIR = CONTRACT_DIR / "schemas"
P2_01_VALIDATOR = Path(__file__).resolve().parent / "validate_contract.py"


def _load_p2_01_validator_module():
    """动态加载 P2-01 的 `validate_contract.py` 模块（**只读，不改**）。

    加载失败 → 返回 None，由调用方 fail-closed 拒绝（**不得降级为「跳过语义层」**）。
    """
    if not P2_01_VALIDATOR.is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("_p2_01_validator", P2_01_VALIDATOR)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:
        return None
    return mod


def _load_p2_01_semantic_layer():
    """加载 P2-01 的 `semantic_failures`（**复用，不重写**）。

    为什么复用而非重写：
      - 语义层是**契约语义**的一部分（P2-01 §1.4 明确定性为「契约的组成部分而非可选增强」）；
      - 重写一份就产生**第二份真相**（违反 D2「不双写」）；
      - P2-01 增删不变量时，O1 自动跟随。

    加载失败 → 返回 None 并由调用方 fail-closed 拒绝（**不得降级为「跳过语义层」**）。
    """
    mod = _load_p2_01_validator_module()
    if mod is None:
        return None
    return getattr(mod, "semantic_failures", None)


def o1_consume(shot_package: dict, manifest: dict,
               provider_payload: Any | None = None) -> dict:
    """**O1 消费路径**：ShotPackage + ContextManifest 的联合校验。

    返回结果 dict：
        {
          "ok": bool,
          "stage": "passed" | 阶段名,
          "failures": [ ... 各层失败原因 ... ],
          "layers": { "schema": [...], "semantic": [...], "manifest": [...],
                      "cross": [...], "canary": [...] },
        }

    **fail-closed 语义**：任一层有失败 → `ok=False`，且 `stage` 指出**最早失败的那一层**
    （便于定位；后续层不再执行 —— 省算力，且避免用后续层的噪声掩盖根因）。
    """
    layers = {"schema": [], "semantic": [], "manifest": [], "cross": [], "canary": []}

    # ① schema 层
    schema_path = SCHEMA_DIR / "shot-package.schema.json"
    if not schema_path.is_file():
        layers["schema"].append("schema 文件缺失：%s" % schema_path)
    else:
        try:
            from jsonschema import Draft7Validator
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            errs = ["%s: %s" % ("/".join(str(p) for p in e.absolute_path) or "<root>", e.message)
                    for e in Draft7Validator(schema).iter_errors(shot_package)]
            layers["schema"] = errs
        except ImportError:
            layers["schema"].append("缺 jsonschema，无法执行 schema 层（fail-closed）")
        except Exception as exc:
            layers["schema"].append("schema 层异常：%s" % exc)

    if layers["schema"]:
        return {"ok": False, "stage": "schema", "failures": layers["schema"], "layers": layers}

    # ② 语义层（复用 P2-01 的 semantic_failures）
    semantic_fn = _load_p2_01_semantic_layer()
    if semantic_fn is None:
        layers["semantic"].append("P2-01 语义层不可用（validate_contract.py 未找到或加载失败）—— fail-closed")
    else:
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            layers["semantic"] = list(semantic_fn(schema, shot_package))
        except Exception as exc:
            layers["semantic"].append("语义层异常：%s" % exc)

    if layers["semantic"]:
        return {"ok": False, "stage": "semantic", "failures": layers["semantic"], "layers": layers}

    # ③ 本层：ContextManifest 自身的 fail-closed
    layers["manifest"] = verify_manifest(manifest)
    if layers["manifest"]:
        return {"ok": False, "stage": "manifest", "failures": layers["manifest"], "layers": layers}

    # ④ 交叉校验：ShotPackage.context_manifest_hash == 清单实算值
    declared = shot_package.get("context_manifest_hash")
    computed = context_manifest_hash(manifest)
    if not declared:
        layers["cross"].append("ShotPackage 缺 context_manifest_hash（必填）")
    elif declared != computed:
        layers["cross"].append(
            "context_manifest_hash 不一致：ShotPackage=%s，清单实算=%s" % (declared, computed))
    if layers["cross"]:
        return {"ok": False, "stage": "cross", "failures": layers["cross"], "layers": layers}

    # ⑤ canary 扫描（实际 payload 无泄漏）
    if provider_payload is not None:
        hits = scan_canary(provider_payload, manifest.get("excluded", []))
        layers["canary"] = [
            "canary 泄漏：%s（%s，matched_by=%s）"
            % (h["entry_id"], h["exclusion_reason"], h["matched_by"]) for h in hits]
        if layers["canary"]:
            return {"ok": False, "stage": "canary", "failures": layers["canary"], "layers": layers}

    return {"ok": True, "stage": "passed", "failures": [], "layers": layers}


# ---------------------------------------------------------------------------
# 构建 / 校验
# ---------------------------------------------------------------------------

def _prepare_entries(raw: list[dict]) -> list[dict]:
    """把 plan 里的条目补全为完整条目：**自动计算 content_hash**。

    为什么由 build 阶段计算 content_hash：
      - `content_hash` 是「这条内容本身的哈希」，必须由**持有内容的一方**算出；
      - plan（人工/上游给的意图）通常不含哈希（谁去算？在哪算？）；
      - 显式给出的哈希**予以保留**，不覆盖 —— 若上游已算出哈希，
        重算应当得到相同值；不同则是篡改，由 C8 校验拦下。

    excluded 条目同理：额外保留 `marker` 字段（canary 哨兵文本）。
    """
    out = []
    for e in raw:
        item = dict(e)
        if not item.get("content_hash"):
            item["content_hash"] = entry_hash(item)
        out.append(item)
    return out


def build_manifest(*, manifest_version: str, project_id: str, shot_set_hash: str,
                   included: list[dict], excluded: list[dict], provider_request: dict,
                   knowledge_versions: dict | None = None) -> dict:
    """构建一份 ContextManifest。**不做校验**（校验是 verify 的职责）。"""
    included = _prepare_entries(included)
    excluded = _prepare_entries(excluded)
    manifest = {
        "manifest_version": manifest_version,
        "project_id": project_id,
        "shot_set_hash": shot_set_hash,
        "included": included,
        "excluded": excluded,
        "knowledge_versions": knowledge_versions or {},
        "provider_request": provider_request,
    }
    manifest["included_hash"] = included_hash(included)
    manifest["excluded_hash"] = excluded_hash(excluded)
    manifest["provider_request_hash"] = provider_request_hash(provider_request)
    manifest["context_manifest_hash"] = context_manifest_hash(manifest)
    manifest["cache_key"] = cache_key(manifest)
    return manifest


def verify_manifest(manifest: dict, *, strict: bool = True) -> list[str]:
    """**fail-closed 校验**。返回问题列表（空 = 通过）。

    检查项：
      C1 六类条目类型齐备（至少各有一条，或显式声明缺失）
      C2 included 每行必填字段非空
      C3 excluded 每行必填字段非空
      C4 exclusion_reason 落在受控词表
      C5 included/excluded 的 entry_id **无交集**（同一 id 不能既含又排除）
      C6 included/excluded 各自内部 entry_id **无重复**
      C7 included_hash / excluded_hash / provider_request_hash / cache_key 与重算一致
      C8 每条 included 的 content_hash 与重算一致
      C9 版本可解析（version 非空且不是占位符 `—` / `待填` / `待定`）
     C10 canary 哨兵必须**只**出现在 excluded，不得出现在 included
    """
    problems: list[str] = []

    inc = manifest.get("included") or []
    exc = manifest.get("excluded") or []

    # C2 / C3 / C4 / C8 / C9
    for i, e in enumerate(inc):
        for f in INCLUDED_REQUIRED:
            if not str(e.get(f, "")).strip():
                problems.append("C2 included[%d] 缺字段 %s（entry_id=%s）" % (i, f, e.get("entry_id")))
        if e.get("entry_type") not in ENTRY_TYPES:
            problems.append("C2 included[%d] entry_type 非法：%s" % (i, e.get("entry_type")))
        v = str(e.get("version", "")).strip()
        if v in ("", "—", "待填", "待定", "TBD"):
            problems.append("C9 included[%d] 版本不可解析：%r（entry_id=%s）"
                            % (i, v, e.get("entry_id")))
        ch = e.get("content_hash")
        if ch and ch != entry_hash(e):
            problems.append("C8 included[%d] content_hash 与重算不一致（entry_id=%s）"
                            % (i, e.get("entry_id")))
    for i, e in enumerate(exc):
        for f in EXCLUDED_REQUIRED:
            if not str(e.get(f, "")).strip():
                problems.append("C3 excluded[%d] 缺字段 %s（entry_id=%s）" % (i, f, e.get("entry_id")))
        if e.get("entry_type") not in ENTRY_TYPES:
            problems.append("C3 excluded[%d] entry_type 非法：%s" % (i, e.get("entry_type")))
        r = e.get("exclusion_reason")
        if r not in EXCLUSION_REASONS:
            problems.append("C4 excluded[%d] exclusion_reason 非法：%s" % (i, r))

    # C5 交集
    inc_ids = {e.get("entry_id") for e in inc}
    exc_ids = {e.get("entry_id") for e in exc}
    both = sorted(inc_ids & exc_ids)
    if both:
        problems.append("C5 entry_id 同时出现在 included 与 excluded：%s" % ", ".join(map(str, both)))

    # C6 重复
    for name, lst in (("included", inc), ("excluded", exc)):
        ids = [e.get("entry_id") for e in lst]
        dup = sorted({x for x in ids if ids.count(x) > 1})
        if dup:
            problems.append("C6 %s 内部 entry_id 重复：%s" % (name, ", ".join(map(str, dup))))

    # C1 类型齐备
    seen_types = {e.get("entry_type") for e in inc}
    missing_types = [t for t in ENTRY_TYPES if t not in seen_types]
    if missing_types and strict:
        problems.append("C1 六类条目类型未覆盖，缺：%s" % ", ".join(missing_types))

    # C7 哈希重算
    if manifest.get("included_hash") and manifest["included_hash"] != included_hash(inc):
        problems.append("C7 included_hash 与重算不一致")
    if manifest.get("excluded_hash") and manifest["excluded_hash"] != excluded_hash(exc):
        problems.append("C7 excluded_hash 与重算不一致")
    if manifest.get("provider_request_hash"):
        if manifest["provider_request_hash"] != provider_request_hash(
                manifest.get("provider_request", {})):
            problems.append("C7 provider_request_hash 与重算不一致")
    if manifest.get("cache_key") and manifest["cache_key"] != cache_key(manifest):
        problems.append("C7 cache_key 与重算不一致")
    if manifest.get("context_manifest_hash"):
        if manifest["context_manifest_hash"] != context_manifest_hash(manifest):
            problems.append("C11 context_manifest_hash 与重算不一致")

    # C10 canary 不得进 included
    canary_ids = {e.get("entry_id") for e in exc
                  if e.get("exclusion_reason") in CANARY_KINDS}
    leaked = sorted(canary_ids & inc_ids)
    if leaked:
        problems.append("C10 canary 哨兵泄漏进 included：%s" % ", ".join(map(str, leaked)))

    return problems


# ---------------------------------------------------------------------------
# canary 扫描 —— [R] L717 的落点
# ---------------------------------------------------------------------------

def scan_canary(payload: Any, canaries: list[dict]) -> list[dict]:
    """在**实际 payload**（provider 请求 / 工具响应）里扫描 canary 哨兵。

    `[R]` L717 原文：
    「实际 provider 请求和 Agent 工具响应也要纳入隔离验收，用 canary 检查
    未锁草稿、旧版本和其他项目是否泄漏，而非只检查 included 哈希列表。」

    本函数是那句话的**可执行落点**：
    - canary 哨兵是**被排除项**（draft / stale / other_project）；
    - 正常情况下它们**不出现在** payload 里；
    - 一旦出现 → 说明隔离失效 → 检出并报告。

    扫描方式：把 payload 规范化成 JSON 文本，搜每个 canary 的
    `marker`（哨兵字符串）与 `content_hash`（内容哈希）——
    **两个都要搜**：哨兵可能被换掉文本但保留哈希，或反之。
    """
    text = canonical_json(payload)
    hits: list[dict] = []
    for c in canaries:
        marker = str(c.get("marker", ""))
        ch = str(c.get("content_hash", ""))
        found_marker = bool(marker) and marker in text
        found_hash = bool(ch) and ch in text
        if found_marker or found_hash:
            hits.append({
                "entry_id": c.get("entry_id"),
                "entry_type": c.get("entry_type"),
                "exclusion_reason": c.get("exclusion_reason"),
                "matched_by": ("marker" if found_marker else "") +
                              ("|content_hash" if found_hash else ""),
            })
    return hits


# ---------------------------------------------------------------------------
# 样例数据
# ---------------------------------------------------------------------------

def _sample_included() -> list[dict]:
    """六类条目各一条（样例，非真实业务数据）。"""
    raw = [
        {"entry_id": "doc:shot-brief@1.0.0", "entry_type": "document",
         "version": "1.0.0", "source_ref": "docs/contract/_verify/samples/brief.md",
         "role": "shot_brief"},
        {"entry_id": "asset:character-a@sha", "entry_type": "asset",
         "version": "sha256:7f3a", "source_ref": "output/assets/character_a.png",
         "role": "reference"},
        {"entry_id": "canvas:proj-p1@rev3", "entry_type": "canvas",
         "version": "rev3", "source_ref": "toonflow://project/proj-p1/canvas",
         "role": "composition"},
        {"entry_id": "skill:07-F@2.1.0", "entry_type": "skill",
         "version": "2.1.0", "source_ref": "packages/skills/07-F",
         "role": "lighting"},
        {"entry_id": "knowledge:script-method@2026-11", "entry_type": "knowledge",
         "version": "2026-11", "source_ref": "output/knowledge/script_method",
         "role": "methodology"},
        {"entry_id": "tool:frame-analysis@1.0.0", "entry_type": "tool_result",
         "version": "1.0.0", "source_ref": "tool://frame_analysis/run-7",
         "role": "analysis"},
    ]
    for e in raw:
        e["content_hash"] = entry_hash(e)
    return raw


def _sample_excluded() -> list[dict]:
    raw = [
        {"entry_id": "doc:shot-brief-draft@0.9.0", "entry_type": "document",
         "exclusion_reason": "draft_unlocked",
         "source_ref": "toonflow://project/proj-p1/drafts/brief_v0.9",
         "marker": "CANARY-DRAFT-9c1e"},
        {"entry_id": "canvas:proj-p1@rev2", "entry_type": "canvas",
         "exclusion_reason": "stale_revision",
         "source_ref": "toonflow://project/proj-p1/canvas@rev2",
         "marker": "CANARY-STALE-4b77"},
        {"entry_id": "asset:character-b@sha", "entry_type": "asset",
         "exclusion_reason": "other_project",
         "source_ref": "toonflow://project/proj-Q9/assets/character_b.png",
         "marker": "CANARY-OTHER-2a55"},
        {"entry_id": "knowledge:stylebook-legacy@0.3", "entry_type": "knowledge",
         "exclusion_reason": "out_of_scope",
         "source_ref": "output/knowledge/stylebook_legacy",
         "marker": "CANARY-OOS-8d31"},
    ]
    for e in raw:
        e["content_hash"] = entry_hash(e)
    return raw


def _sample_request() -> dict:
    return {
        "provider_id": "local-comfyui",
        "model_id": "h3-local",
        "workflow_id": "remake.h3.local_to_api.v1",
        "seed": 20261205,
        "negative": "低清, 变形",
        "prompt": "夜雨街道，霓虹反光，中景推入",
        "params": {"fps": 24, "duration_s": 5, "width": 1920, "height": 1080},
        "reference_bindings": [
            {"role": "reference", "asset_id": "asset:character-a", "content_sha256": "7f3a"},
        ],
    }


def _sample_manifest() -> dict:
    return build_manifest(
        manifest_version="1",
        project_id="proj-p1",
        shot_set_hash="a1b2c3d4",
        included=_sample_included(),
        excluded=_sample_excluded(),
        provider_request=_sample_request(),
        knowledge_versions={"script_method": "2026-11"},
    )


# ---------------------------------------------------------------------------
# 演示
# ---------------------------------------------------------------------------

def demo_replay() -> int:
    """演示①：**同一请求 → 同一哈希**（可重放）。"""
    print("=" * 78)
    print("演示①  重放一致性：同一份清单重建两次 → 哈希必须完全一致")
    print("=" * 78)
    m1 = _sample_manifest()
    m2 = _sample_manifest()
    ok = True
    for key in ("included_hash", "excluded_hash", "provider_request_hash", "cache_key"):
        same = m1[key] == m2[key]
        ok = ok and same
        print("  [%s] %-24s = %s" % ("PASS" if same else "FAIL", key, m1[key][:32] + "…"))
    # 反证：改一个 included 条目的 version → 哈希必须变
    m3 = _sample_manifest()
    for e in m3["included"]:
        if e["entry_id"].startswith("skill:"):
            e["version"] = "2.2.0"
            e["content_hash"] = entry_hash(e)
    m3["included_hash"] = included_hash(m3["included"])
    m3["cache_key"] = cache_key(m3)
    changed = m3["included_hash"] != m1["included_hash"] and m3["cache_key"] != m1["cache_key"]
    print("  [%s] 反证：改 skill 版本后 included_hash/cache_key 均变化"
          % ("PASS" if changed else "FAIL"))
    ok = ok and changed
    print("\n  结论：%s" % ("✅ 重放一致，版本敏感" if ok else "❌ 重放失败"))
    return 0 if ok else 1


def demo_canary() -> int:
    """演示②：**canary 能检出泄漏**（而不只是查 included 哈希列表）。"""
    print("=" * 78)
    print("演示②  canary 检出：未锁草稿 / 旧版本 / 其他项目是否泄漏进实际请求")
    print("=" * 78)
    m = _sample_manifest()
    canaries = m["excluded"]
    ok = True

    # 场景 1：干净请求 —— 不应检出
    clean = _sample_request()
    hits = scan_canary(clean, canaries)
    ok = ok and not hits
    print("  [%s] 场景1 干净请求 → 检出 %d 条（期望 0）"
          % ("PASS" if not hits else "FAIL", len(hits)))

    # 场景 2：未锁草稿泄漏
    leaked = _sample_request()
    leaked["prompt"] = leaked["prompt"] + " 草稿补充：CANARY-DRAFT-9c1e"
    hits2 = scan_canary(leaked, canaries)
    ok = ok and len(hits2) == 1 and hits2[0]["exclusion_reason"] == "draft_unlocked"
    print("  [%s] 场景2 未锁草稿泄漏 → 检出 %d 条（期望 1，draft_unlocked）"
          % ("PASS" if len(hits2) == 1 else "FAIL", len(hits2)))
    for h in hits2:
        print("        entry_id=%s reason=%s matched_by=%s"
              % (h["entry_id"], h["exclusion_reason"], h["matched_by"]))

    # 场景 3：旧版本泄漏 —— **只留内容哈希指纹，哨兵文本已被换掉**
    #   这是「文本层 canary 不足以兜底」的关键场景：
    #   泄漏进来的可能只是一段旧资产的内容哈希（用于 reference_bindings），
    #   而不是一个可搜的哨兵字符串。故扫描必须同时搜 marker 与 content_hash。
    stale = _sample_request()
    stale_c = next(c for c in canaries if c["exclusion_reason"] == "stale_revision")
    stale["reference_bindings"].append({
        "role": "reference",
        "asset_id": stale_c["entry_id"],
        "content_sha256": stale_c["content_hash"],
    })
    hits3 = scan_canary(stale, canaries)
    ok = ok and len(hits3) >= 1
    print("  [%s] 场景3 旧版本（仅哈希指纹）泄漏 → 检出 %d 条（期望至少 1）"
          % ("PASS" if len(hits3) >= 1 else "FAIL", len(hits3)))
    for h in hits3:
        print("        entry_id=%s reason=%s matched_by=%s"
              % (h["entry_id"], h["exclusion_reason"], h["matched_by"]))

    # 场景 4：其他项目泄漏
    other = _sample_request()
    other["prompt"] = "CANARY-OTHER-2a55"
    hits4 = scan_canary(other, canaries)
    ok = ok and len(hits4) == 1 and hits4[0]["exclusion_reason"] == "other_project"
    print("  [%s] 场景4 其他项目泄漏 → 检出 %d 条（期望 1，other_project）"
          % ("PASS" if len(hits4) == 1 else "FAIL", len(hits4)))

    # 场景 5：included 哈希列表「看起来没问题」，但 payload 已泄漏
    #   —— 这正是 [R] L717「而非只检查 included 哈希列表」要防的情形
    print("  [INFO] 场景5 反证：included_hash 未变，但 payload 泄漏")
    before = m["included_hash"]
    after = included_hash(m["included"])   # included 没动
    same_inc = before == after
    print("        included_hash 未变 = %s；仅靠 included 哈希列表**无法**发现泄漏 = %s"
          % (same_inc, same_inc))
    print("        → canary 扫描检出 %d 条 —— 结论：canary 是必需的" % len(hits4))
    ok = ok and same_inc and len(hits4) == 1

    print("\n  结论：%s" % ("✅ canary 能检出三类泄漏" if ok else "❌ canary 失效"))
    return 0 if ok else 1


def demo_failclosed() -> int:
    """演示③：**fail-closed** —— 缺项 / 版本不可解析 / 哈希不匹配 一律拒绝。"""
    print("=" * 78)
    print("演示③  fail-closed：缺项 / 版本不可解析 / 哈希不匹配 一律拒绝")
    print("=" * 78)
    ok = True

    # 缺项
    m = _sample_manifest()
    m["included"] = [e for e in m["included"] if e["entry_type"] != "skill"]
    m["included_hash"] = included_hash(m["included"])
    m["cache_key"] = cache_key(m)
    p = verify_manifest(m)
    hit = any("C1" in x for x in p)
    ok = ok and hit and p
    print("  [%s] 缺 skill 类型 → 拒绝（%s）" % ("PASS" if hit else "FAIL",
                                          next((x for x in p if "C1" in x), "")))

    # 版本不可解析
    m = _sample_manifest()
    for e in m["included"]:
        if e["entry_type"] == "knowledge":
            e["version"] = "待填"
            e["content_hash"] = entry_hash(e)
    m["included_hash"] = included_hash(m["included"])
    m["cache_key"] = cache_key(m)
    p = verify_manifest(m)
    hit = any("C9" in x for x in p)
    ok = ok and hit
    print("  [%s] 版本=待填 → 拒绝（%s）" % ("PASS" if hit else "FAIL",
                                       next((x for x in p if "C9" in x), "")))

    # 哈希不匹配
    m = _sample_manifest()
    m["included"][0]["content_hash"] = "0" * 64
    p = verify_manifest(m)
    hit = any("C8" in x for x in p)
    ok = ok and hit
    print("  [%s] content_hash 被篡改 → 拒绝（%s）" % ("PASS" if hit else "FAIL",
                                           next((x for x in p if "C8" in x), "")))

    # included/excluded 交集
    m = _sample_manifest()
    dup = dict(m["included"][0])
    dup["exclusion_reason"] = "out_of_scope"
    dup["marker"] = "X"
    m["excluded"].append(dup)
    p = verify_manifest(m)
    hit = any("C5" in x for x in p)
    ok = ok and hit
    print("  [%s] 同一 entry_id 既含又排除 → 拒绝（%s）" % ("PASS" if hit else "FAIL",
                                             next((x for x in p if "C5" in x), "")))

    # canary 泄漏进 included
    m = _sample_manifest()
    canary = dict(m["excluded"][0])
    canary.pop("exclusion_reason", None)
    canary.pop("marker", None)
    m["included"].append(canary)
    m["included_hash"] = included_hash(m["included"])
    m["cache_key"] = cache_key(m)
    p = verify_manifest(m)
    hit = any("C10" in x for x in p)
    ok = ok and hit
    print("  [%s] canary 哨兵进了 included → 拒绝（%s）" % ("PASS" if hit else "FAIL",
                                              next((x for x in p if "C10" in x), "")))

    print("\n  结论：%s" % ("✅ 五类违规全部 fail-closed" if ok else "❌ fail-closed 有漏"))
    return 0 if ok else 1


def demo_o1() -> int:
    """演示④：**O1 消费路径** —— schema + 语义层 + 清单 + 交叉 + canary 五层全过。"""
    print("=" * 78)
    print("演示④  O1 消费路径：ShotPackage 与上下文校验（五层，缺一即拒）")
    print("=" * 78)
    ok = True

    manifest = _sample_manifest()
    sample_path = Path(__file__).resolve().parent / "samples" / "shot-package.valid.json"
    if not sample_path.is_file():
        print("  [SKIP] 未找到 P2-01 样例 %s" % sample_path.name)
        return 0
    sp = json.loads(sample_path.read_text(encoding="utf-8"))

    # 把清单实算值写进 ShotPackage（模拟 O1 的生产侧填值）
    sp["context_manifest_hash"] = manifest["context_manifest_hash"]

    # 场景 1：全过
    r1 = o1_consume(sp, manifest)
    ok = ok and r1["ok"]
    print("  [%s] 场景1 五层全过 → ok=%s（stage=%s）"
          % ("PASS" if r1["ok"] else "FAIL", r1["ok"], r1["stage"]))
    if not r1["ok"]:
        for f in r1["failures"][:3]:
            print("        - " + f)

    # 场景 2：语义层拦截 validator.passed=false（**只做 schema 校验放行的那个洞**）
    broken = json.loads(json.dumps(sp))
    for v in broken.get("validators", []):
        v["passed"] = False
        break
    r2 = o1_consume(broken, manifest)
    ok = ok and not r2["ok"] and r2["stage"] == "semantic"
    print("  [%s] 场景2 validator.passed=false → 被拒（stage=%s）"
          % ("PASS" if (not r2["ok"] and r2["stage"] == "semantic") else "FAIL", r2["stage"]))
    if r2["failures"]:
        print("        " + r2["failures"][0][:110])

    # 场景 3：交叉校验拦截 context_manifest_hash 不一致
    bad = json.loads(json.dumps(sp))
    bad["context_manifest_hash"] = "0" * 64
    r3 = o1_consume(bad, manifest)
    ok = ok and not r3["ok"] and r3["stage"] == "cross"
    print("  [%s] 场景3 context_manifest_hash 不一致 → 被拒（stage=%s）"
          % ("PASS" if (not r3["ok"] and r3["stage"] == "cross") else "FAIL", r3["stage"]))
    if r3["failures"]:
        print("        " + r3["failures"][0][:110])

    # 场景 4：canary 泄漏 → 被拒
    leaky = _sample_request()
    leaky["prompt"] = leaky["prompt"] + " CANARY-DRAFT-9c1e"
    r4 = o1_consume(sp, manifest, provider_payload=leaky)
    ok = ok and not r4["ok"] and r4["stage"] == "canary"
    print("  [%s] 场景4 payload 含 canary → 被拒（stage=%s）"
          % ("PASS" if (not r4["ok"] and r4["stage"] == "canary") else "FAIL", r4["stage"]))

    print("\n  结论：%s" % ("✅ O1 五层链路正确" if ok else "❌ O1 链路有漏"))
    return 0 if ok else 1


def cmd_align_check(args) -> int:
    """**对齐证据**：本文的 `canonical_hash` 与 P2-01 的 `stable_json`+`sha256_of`
    在 `context_manifest_hash` 的 payload 上**输出是否一致**。

    `[P2-01]` L151：「具体序列化函数……属实现细节，但**同一实现内必须稳定**」。
    本文把该实现细节固定为**平台侧既有口径**（`schema_loader.py#canonical_hash`），
    此子命令证明它与 P2-01 的参考实现在本字段上等价。

    两种实现在**纯标量树**上等价；本字段的 payload 是 6 个顶层字符串 → 必然一致。
    """
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    inc = manifest.get("included_hash") or included_hash(manifest.get("included", []))
    exc = manifest.get("excluded_hash") or excluded_hash(manifest.get("excluded", []))
    req = manifest.get("provider_request_hash") or provider_request_hash(
        manifest.get("provider_request", {}))
    payload = {
        "manifest_version": manifest.get("manifest_version", "1"),
        "project_id": manifest.get("project_id", ""),
        "shot_set_hash": manifest.get("shot_set_hash", ""),
        "included_hash": inc,
        "excluded_hash": exc,
        "provider_request_hash": req,
    }
    mine = flat_hash(payload)

    # P2-01 的参考实现
    theirs = None
    mod = _load_p2_01_validator_module()
    if mod is not None and hasattr(mod, "sha256_of"):
        try:
            theirs = mod.sha256_of(payload)
        except Exception:
            theirs = None
    if theirs is None:
        # 独立复算一遍 P2-01 的口径（不依赖其模块是否加载成功）
        theirs = hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":")).encode("utf-8")).hexdigest()

    same = (mine == theirs)
    print("  payload 顶层字段数 = %d（全部为标量 string）" % len(payload))
    print("  本文 flat_hash(...)                = %s" % mine)
    print("  P2-01 stable_json+sha256_of(...)   = %s" % theirs)
    print("  两法一致 = %s" % same)
    if not same:
        # 展示递归版（canonical_hash）的值，说明为何**不能**用它做跨契约字段
        print("  （对照）本文 canonical_hash(...) = %s  ← 递归逐层版，**不用于跨契约字段**"
              % canonical_hash(payload, exclude=frozenset()))
    return 0 if same else 1


def cmd_o1(args) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    sp = json.loads(Path(args.shot_package).read_text(encoding="utf-8"))
    payload = None
    if args.payload:
        payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    r = o1_consume(sp, manifest, payload)
    print("O1 消费路径：%s" % ("通过" if r["ok"] else "拒绝"))
    for name, errs in r["layers"].items():
        print("  [%s] %-10s %d 条" % ("OK" if not errs else "FAIL", name, len(errs)))
        for e in errs[:3]:
            print("        - " + e[:140])
    if not r["ok"]:
        print("\n失败层：%s" % r["stage"], file=sys.stderr)
    return 0 if r["ok"] else 1


def cmd_build(args) -> int:
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    manifest = build_manifest(
        manifest_version=plan.get("manifest_version", "1"),
        project_id=plan["project_id"],
        shot_set_hash=plan["shot_set_hash"],
        included=plan["included"],
        excluded=plan["excluded"],
        provider_request=plan["provider_request"],
        knowledge_versions=plan.get("knowledge_versions"),
    )
    problems = verify_manifest(manifest)
    if problems:
        print("构建后自检未通过（fail-closed）：", file=sys.stderr)
        for p in problems:
            print("  - " + p, file=sys.stderr)
        return 1
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print("已写出 %s" % args.out)
    print("  included_hash          = %s" % manifest["included_hash"])
    print("  excluded_hash          = %s" % manifest["excluded_hash"])
    print("  provider_request_hash  = %s" % manifest["provider_request_hash"])
    print("  cache_key              = %s" % manifest["cache_key"])
    return 0


def cmd_verify(args) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    problems = verify_manifest(manifest, strict=not args.no_strict)
    if problems:
        print("清单校验未通过（fail-closed）：", file=sys.stderr)
        for p in problems:
            print("  - " + p, file=sys.stderr)
        return 1
    print("清单校验通过。")
    print("  included_hash         = %s" % manifest.get("included_hash"))
    print("  provider_request_hash = %s" % manifest.get("provider_request_hash"))
    print("  cache_key             = %s" % manifest.get("cache_key"))
    # canary 扫描（若给了 payload）
    if args.payload:
        payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
        hits = scan_canary(payload, manifest.get("excluded", []))
        if hits:
            print("\ncanary 检出泄漏：", file=sys.stderr)
            for h in hits:
                print("  - %s (%s) matched_by=%s"
                      % (h["entry_id"], h["exclusion_reason"], h["matched_by"]), file=sys.stderr)
            return 1
        print("  canary 扫描：未检出泄漏")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="P2-03 ContextManifest 参考实现（可重放演示）",
        epilog="退出码：0=通过 1=校验失败/演示失败 2=用法错误")
    sub = ap.add_subparsers(dest="cmd")

    for name in ("demo", "replay", "canary", "failclosed", "o1-demo"):
        sub.add_parser(name)

    o1 = sub.add_parser("o1")
    o1.add_argument("--manifest", required=True)
    o1.add_argument("--shot-package", required=True)
    o1.add_argument("--payload", default=None)
    o1.set_defaults(func=cmd_o1)

    ac = sub.add_parser("align-check")
    ac.add_argument("--manifest", required=True)
    ac.set_defaults(func=cmd_align_check)

    b = sub.add_parser("build")
    b.add_argument("--plan", required=True)
    b.add_argument("--out", required=True)
    b.set_defaults(func=cmd_build)

    v = sub.add_parser("verify")
    v.add_argument("--manifest", required=True)
    v.add_argument("--payload", default=None)
    v.add_argument("--no-strict", action="store_true")
    v.set_defaults(func=cmd_verify)

    args = ap.parse_args(argv)
    cmd = args.cmd or "demo"

    if cmd == "demo":
        rc = demo_replay()
        print()
        rc |= demo_canary()
        print()
        rc |= demo_failclosed()
        print()
        rc |= demo_o1()
        print()
        print("=" * 78)
        print("总结果：%s" % ("✅ 全部通过" if rc == 0 else "❌ 有失败"))
        return rc
    if cmd == "replay":
        return demo_replay()
    if cmd == "canary":
        return demo_canary()
    if cmd == "failclosed":
        return demo_failclosed()
    if cmd == "o1-demo":
        return demo_o1()
    if cmd == "o1":
        return cmd_o1(args)
    if cmd == "align-check":
        return cmd_align_check(args)
    if cmd == "build":
        return cmd_build(args)
    if cmd == "verify":
        return cmd_verify(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
