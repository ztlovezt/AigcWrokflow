"""P3-01 —— 九阶段（Y1）阶段定义与校验器（**fail-closed**）。

阶段链
------
`S01 概念锚定 → S02 角色圣经 → S03 世界观(可跳) → S04 分场大纲 →
 S05 正式剧本 → S06 剧本压力测试(可跳·只出报告) → S07 LIRA 图像资产 →
 S08 ACTING 表演设计 → S09 CINEDANCE 镜头与提示词 → ShotPackage`

权威依据
--------
* `[R]` §9.1.1 的 S01–S09 表（阶段名、产物、可跳性、关键依赖、手册出处、实现要点）；
* `[R]` §9.1.1 表下的**阶段链硬规则**：S04 与 S08 **必做**；S03 与 S06 **可跳**，
  跳过须留合法 `SKIPPED` 记录与原因；**S06 不是剧本定稿，不参与「锁稿」计数**；
* `[R]` L714：S05 改稿时旧 S06 报告也必须 `stale`；
* `[R]` L891–893：缺必填一律拒绝；S06 前后 S05 hash 不变；已有剧本走
  `ImportAnchor`（S01/S02/S04 标 `BYPASSED_IMPORT`）且 S08 不被跳过；
* D10（负责人 2026-12-06 已确认）：S07 首图**自动候选 + AssetManifest 人工锁**，
  首张标 `SYSTEM_AUTO`，**不得伪装用户批准**；
* 总账 `docs/reference/YOKO-FEATURE-MAP.md` §1.1 Y1 / §1.2 Y11（适配差异）。

设计纪律
--------
1. **fail-closed**：缺任一 required input、缺 validator、缺 route 约束 → **拒绝**，
   **不填默认值兜底**、不静默继续。
2. **两层校验**：schema 层（draft-07，`output_schema`）＋ **语义层**
   （`semantic_failures()`）。draft-07 无法表达 `validator.passed=false`
   （P2-01 已确认的洞），故语义层是契约的**组成部分**，不是可选增强。
3. **声明与实现同源**：阶段 JSON 里的每条 `semantic_rules[].rule_id` 都必须在本模块
   有对应实现；反之亦然。由 `rule_coverage()` 自检，防止出现「文档写了但不执行」。
4. **不写库、不写文件**：本模块是**纯函数**——被拒绝的校验不得留下任何副作用。
5. **不复制参考实现**：参考侧（洋子）只提供**行为**；阶段语义、validator、
   fail-closed、锁稿与回执口径均为本项目自撰（总账 Y1「适配差异」列）。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

__all__ = [
    "StageRejected",
    "StageDefinition",
    "STAGE_VERSION",
    "STAGE_ORDER",
    "REQUIRED_STAGES",
    "SKIPPABLE_STAGES",
    "STAGES_DIR",
    "load_all",
    "load_stage",
    "check_required_inputs",
    "semantic_failures",
    "validate_stage",
    "build_skip_record",
    "downstream_stages",
    "invalidation_plan",
    "rule_coverage",
]

#: 仓库根（platform/core/film_bridge/ → 上三级）
_REPO_ROOT = Path(__file__).resolve().parents[3]
STAGES_DIR = _REPO_ROOT / "config" / "film" / "stages"

#: 阶段定义版本（[R] L699「必须显式版本化」）
STAGE_VERSION = "film/stages/1"

#: 九阶段顺序（权威：§9.1.1）
STAGE_ORDER = ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09")

#: **必做**阶段（S04 / S08 不得省略；其余必做）
REQUIRED_STAGES = ("S01", "S02", "S04", "S05", "S07", "S08", "S09")

#: **可跳**阶段（跳过须留合法 `SKIPPED` 记录与原因）
SKIPPABLE_STAGES = ("S03", "S06")


class StageRejected(Exception):
    """阶段校验失败 —— **fail-closed**。

    `layer` 指出**最早失败的那一层**：`inputs` / `schema` / `semantic`。
    后续层不再执行（省算力，且避免后续层噪声掩盖根因）。
    """

    def __init__(self, stage_id: str, layer: str, failures: list[str]) -> None:
        self.stage_id = stage_id
        self.layer = layer
        self.failures = list(failures)
        super().__init__(
            "%s rejected at layer=%s: %s"
            % (stage_id, layer, "; ".join(self.failures) or "-")
        )


@dataclass(frozen=True)
class StageDefinition:
    """一个阶段的定义（由 `config/film/stages/SXX.json` 载入）。"""

    stage_id: str
    name: str
    required: bool
    skippable: bool
    counts_as_lock: bool
    core_output: str
    upstream_stages: tuple[str, ...]
    required_inputs: tuple[dict, ...]
    output_schema: dict
    semantic_rules: tuple[dict, ...]
    skip_semantics: dict
    invalidation: dict
    evidence_sources: tuple[str, ...]
    adaptation_diff: str
    raw: dict = field(repr=False, default_factory=dict)

    @property
    def required_input_keys(self) -> tuple[str, ...]:
        return tuple(r["key"] for r in self.required_inputs if not r.get("optional"))


# ────────────────────────────────────────────────────────── 载入

_CACHE: dict[str, StageDefinition] = {}


def _validate_definition(stage_id: str, raw: dict) -> StageDefinition:
    """载入前的**结构自检**——定义文件本身坏了就 fail-closed，不放行。"""
    problems: list[str] = []
    for key in ("stage_id", "name", "required", "skippable", "core_output",
                "upstream_stages", "required_inputs", "output_schema",
                "validator", "skip_semantics", "invalidation", "evidence_sources"):
        if key not in raw:
            problems.append("阶段定义缺字段 %r" % key)
    if problems:
        raise StageRejected(stage_id, "definition", problems)
    if raw["stage_id"] != stage_id:
        problems.append("文件内 stage_id=%r 与文件名 %r 不一致"
                        % (raw["stage_id"], stage_id))
    rules = raw["validator"].get("semantic_rules") or []
    if not rules:
        problems.append("validator.semantic_rules 为空——语义层缺失，不放行")
    for r in rules:
        if not r.get("rule_id"):
            problems.append("semantic_rules 存在无 rule_id 的条目")
    if problems:
        raise StageRejected(stage_id, "definition", problems)
    return StageDefinition(
        stage_id=raw["stage_id"],
        name=raw["name"],
        required=bool(raw["required"]),
        skippable=bool(raw["skippable"]),
        # S06 只出报告，**不参与锁稿计数**（[R] §9.1.1 表下硬规则）
        counts_as_lock=bool(raw.get("counts_as_lock", True)),
        core_output=raw["core_output"],
        upstream_stages=tuple(raw["upstream_stages"]),
        required_inputs=tuple(raw["required_inputs"]),
        output_schema=raw["output_schema"],
        semantic_rules=tuple(rules),
        skip_semantics=raw["skip_semantics"],
        invalidation=raw["invalidation"],
        evidence_sources=tuple(raw["evidence_sources"]),
        adaptation_diff=raw.get("adaptation_diff", ""),
        raw=raw,
    )


def load_all(*, refresh: bool = False) -> dict[str, StageDefinition]:
    """载入全部九阶段定义。**缺任何阶段即 fail-closed**。"""
    if _CACHE and not refresh:
        return dict(_CACHE)
    if not STAGES_DIR.is_dir():
        raise StageRejected("*", "definition",
                            ["阶段定义目录缺失：%s" % STAGES_DIR])
    out: dict[str, StageDefinition] = {}
    for stage_id in STAGE_ORDER:
        p = STAGES_DIR / ("%s.json" % stage_id)
        if not p.is_file():
            raise StageRejected(stage_id, "definition",
                                ["阶段定义文件缺失：%s" % p])
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise StageRejected(stage_id, "definition",
                                ["阶段定义不可读：%s" % exc])
        out[stage_id] = _validate_definition(stage_id, raw)
    _CACHE.clear()
    _CACHE.update(out)
    return dict(out)


def load_stage(stage_id: str) -> StageDefinition:
    """载入单个阶段。未知阶段 → 拒绝（不「就近匹配」）。"""
    stages = load_all()
    if stage_id not in stages:
        raise StageRejected(stage_id, "definition",
                            ["未知阶段 %r；合法取值 %s"
                             % (stage_id, ", ".join(STAGE_ORDER))])
    return stages[stage_id]


# ────────────────────────────────────────────────────────── 第 1 层：required inputs

_TYPE_CHECKS: dict[str, Callable[[Any], bool]] = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "boolean": lambda v: isinstance(v, bool),
}


def _is_empty(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, dict)):
        return len(v) == 0
    return False


def check_required_inputs(stage_id: str, inputs: dict | None) -> list[str]:
    """检查 required inputs —— **缺一项即拒**（不填默认值兜底）。

    `inputs` 为调用方提供的上游输入集合。缺失、类型不符或为空 → 失败。
    """
    stage = load_stage(stage_id)
    provided = inputs or {}
    failures: list[str] = []
    for spec in stage.required_inputs:
        key = spec["key"]
        if spec.get("optional"):
            continue
        if key not in provided:
            failures.append("缺必填输入 %r（%s；来源 %s）"
                            % (key, spec.get("description", ""), spec.get("source", "")))
            continue
        val = provided[key]
        if _is_empty(val):
            failures.append("必填输入 %r 为空（%s）" % (key, spec.get("description", "")))
            continue
        want = spec.get("type")
        if want:
            checker = _TYPE_CHECKS.get(want)
            if checker is None:
                failures.append("必填输入 %r 的声明类型 %r 未知——定义文件有问题" % (key, want))
            elif not checker(val):
                failures.append("必填输入 %r 类型应为 %s，实际 %s"
                                % (key, want, type(val).__name__))
    return failures


# ────────────────────────────────────────────────────────── 第 3 层：语义层

#: 「空泛形容词」判定 —— 只在**描述型字段**上使用。
#:
#: 依据 `[R]` §9.1.1：S01「必须产出可画、可拍的具体设定；**禁空泛形容词**」；
#: S02「每项外观描述须具体到可画；**避免「很帅」类表述**」。
#:
#: 判定**保守**：只有当整个字段就是一个空泛表达时才判失败；字段里**包含**
#: 空泛词但整体有实质内容时**不判失败**（避免误杀合法文案）。
_VAGUE_PATTERNS = (
    re.compile(r"^(很|非常|特别|极其|相当|挺|好)[一-鿿]{0,2}$"),
    re.compile(r"^(震撼|史诗|顶级|酷炫|好看|漂亮|帅|美|棒|牛|绝了)$"),
)


def _is_vague(text: Any) -> bool:
    if not isinstance(text, str):
        return True
    t = text.strip()
    if len(t) < 2:
        return True
    return any(p.match(t) for p in _VAGUE_PATTERNS)


def _need(payload: dict, key: str) -> Any:
    return payload.get(key)


# —— S01

def _s01_concrete_setting(payload: dict, context: dict) -> list[str]:
    failures = []
    for key in ("protagonist", "core_conflict", "hook", "visual_style", "ending"):
        val = payload.get(key)
        if _is_empty(val):
            failures.append("S01 缺 %r：必须产出可画、可拍的具体设定" % key)
        elif _is_vague(val):
            failures.append("S01 %r 是空泛表述（%r）：禁空泛形容词"
                            % (key, val))
    return failures


def _s01_duration_match_route(payload: dict, context: dict) -> list[str]:
    want = context.get("route_target_duration_sec")
    if want is None:
        return ["S01 缺路线约束 route_target_duration_sec——无法判定时长与路线是否一致"
                "（fail-closed，不做默认值兜底）"]
    got = payload.get("duration_sec")
    if not isinstance(got, int) or isinstance(got, bool) or got <= 0:
        return ["S01 duration_sec 必须是正整数，实际 %r" % (got,)]
    if got != want:
        return ["S01 duration_sec=%s 与路线目标 %s 不一致" % (got, want)]
    return []


# —— S02

def _s02_concrete_appearance(payload: dict, context: dict) -> list[str]:
    failures = []
    characters = payload.get("characters")
    if not isinstance(characters, list) or not characters:
        return ["S02 缺 characters：角色档案不得为空"]
    for i, ch in enumerate(characters):
        if not isinstance(ch, dict):
            failures.append("S02 characters[%d] 不是对象" % i)
            continue
        if _is_empty(ch.get("name")):
            failures.append("S02 characters[%d] 缺 name" % i)
        for key in ("facial_features", "hairstyle", "clothing"):
            val = ch.get(key)
            if _is_empty(val):
                failures.append("S02 characters[%d] 缺 %r：外观描述须具体到可画" % (i, key))
            elif _is_vague(val):
                failures.append("S02 characters[%d].%s 是空泛表述（%r）"
                                % (i, key, val))
    return failures


# —— S03

def _s03_no_fake_locked(payload: dict, context: dict) -> list[str]:
    if not context.get("skipped"):
        return []
    # 跳过时**不得**带出「已锁正文」的伪造内容
    for key in ("space_rules", "power_levels", "era_style"):
        if not _is_empty(payload.get(key)):
            return ["S03 已跳过，却仍带出 %r —— 不得伪造已锁正文" % key]
    return []


# —— S04

def _s04_scene_budget_present(payload: dict, context: dict) -> list[str]:
    scenes = payload.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return ["S04 缺 scenes：分场表不得为空"]
    failures = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            failures.append("S04 scenes[%d] 不是对象" % i)
            continue
        budget = sc.get("duration_budget_sec")
        if not isinstance(budget, (int, float)) or isinstance(budget, bool) or budget <= 0:
            failures.append("S04 scenes[%d] 缺秒数预算 duration_budget_sec"
                            "（分场秒数不得缺失）" % i)
    return failures


def _s04_total_duration_within_route(payload: dict, context: dict) -> list[str]:
    want = context.get("route_target_duration_sec")
    if want is None:
        return ["S04 缺路线约束 route_target_duration_sec——无法判定总时长是否在路线内"
                "（fail-closed，不做默认值兜底）"]
    scenes = payload.get("scenes") or []
    total = 0
    for sc in scenes:
        if isinstance(sc, dict):
            b = sc.get("duration_budget_sec")
            if isinstance(b, (int, float)) and not isinstance(b, bool):
                total += float(b)
    if abs(total - float(want)) > 1e-6:
        return ["S04 分场秒数合计 %s 与路线目标 %s 不一致" % (total, want)]
    return []


# —— S05

def _s05_action_not_abstract(payload: dict, context: dict) -> list[str]:
    scenes = payload.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return ["S05 缺 scenes：可拍剧本不得为空"]
    failures = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            failures.append("S05 scenes[%d] 不是对象" % i)
            continue
        if _is_empty(sc.get("action")):
            failures.append("S05 scenes[%d] 缺可见动作 action"
                            "（虚词台词须转为可见动作）" % i)
    return failures


def _s05_line_duration(payload: dict, context: dict) -> list[str]:
    failures = []
    for i, sc in enumerate(payload.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        lines = sc.get("dialogue")
        if lines is None:
            continue
        if not isinstance(lines, list):
            failures.append("S05 scenes[%d].dialogue 不是数组" % i)
            continue
        seen_ids = set()
        for j, ln in enumerate(lines):
            if not isinstance(ln, dict):
                failures.append("S05 scenes[%d].dialogue[%d] 不是对象" % (i, j))
                continue
            if _is_empty(ln.get("character")):
                failures.append("S05 scenes[%d].dialogue[%d] 缺 speaker/character" % (i, j))
            if _is_empty(ln.get("line")):
                failures.append("S05 scenes[%d].dialogue[%d] 缺台词正文" % (i, j))
            # `line_id` 是**关联键**（S08 用它把表演设计对回本剧本的同一句台词）。
            # 归一化阶段会为缺失的 `line_id` 合成一个 ⇒ 这里**只校验存在且唯一**，
            # 不校验格式（格式由合成规则保证）。
            line_id = ln.get("line_id")
            if _is_empty(line_id):
                failures.append("S05 scenes[%d].dialogue[%d] 缺 line_id"
                                "（台词行关联键：S08 靠它逐字引用同一句台词）" % (i, j))
            elif line_id in seen_ids:
                failures.append("S05 scenes[%d].dialogue[%d] 的 line_id 重复：%r"
                                "（同一场次内必须唯一，否则 S08 无法对回唯一一句台词）"
                                % (i, j, line_id))
            else:
                seen_ids.add(line_id)
    return failures


# —— S06

def _s06_no_write_back(payload: dict, context: dict) -> list[str]:
    failures = []
    for key in ("script", "scenes", "rewrite", "patch"):
        if key in payload:
            failures.append("S06 产物含 %r —— S06 只出报告，绝不修改 S05" % key)
    # 证据可来自**两处**，**调用方观测优先**（context），报告自述兜底（payload）：
    #   · `context.s05_hash_before / s05_hash_after` —— 调用方在调用前后观测到的
    #     S05 hash，**独立于阶段自述**，是最强证据；
    #   · `report.s05_hash_before / s05_hash_after` —— 阶段自记，仅在调用方未提供
    #     时兜底（自证力弱，故排在后面）。
    report = payload.get("report") if isinstance(payload.get("report"), dict) else {}
    before = context.get("s05_hash_before")
    after = context.get("s05_hash_after")
    if before is None:
        before = report.get("s05_hash_before")
    if after is None:
        after = report.get("s05_hash_after")
    if before is None or after is None:
        failures.append("S06 缺 s05_hash_before / s05_hash_after——"
                        "无法证明 S06 前后 S05 hash 不变（fail-closed）")
    elif before != after:
        failures.append("S06 前后 S05 hash 变了（%s → %s）——S06 不得回写 S05"
                        % (before, after))
    return failures


# —— S07

def _s07_first_candidate_system_auto(payload: dict, context: dict) -> list[str]:
    """D10：**首图只自动候选**，标 `SYSTEM_AUTO`，**不构成采用**。"""
    manifest = payload.get("asset_manifest")
    if not isinstance(manifest, dict):
        return ["S07 缺 asset_manifest"]
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        return ["S07 asset_manifest.entries 为空"]
    failures = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            failures.append("S07 entries[%d] 不是对象" % i)
            continue
        if e.get("origin") == "SYSTEM_AUTO":
            approval = e.get("approval")
            if approval not in ("pending", "human_confirmed"):
                failures.append("S07 entries[%d] 来源为 SYSTEM_AUTO，approval 只能是 "
                                "pending / human_confirmed，实际 %r" % (i, approval))
            if approval == "human_confirmed" and _is_empty(e.get("approved_by")):
                failures.append("S07 entries[%d] 标为 human_confirmed 却无 approved_by"
                                "——不得把系统自动候选伪装成用户已批准" % i)
    return failures


def _s07_asset_block_present(payload: dict, context: dict) -> list[str]:
    """S07 必须带**机器可读的资产块**，且每条资产的信息要素齐全。

    == 为什么这是硬要求 ==
    资产信息**只写在 Markdown 正文**时，下游（S08/S09）与「采用本稿到画布」
    都拿不到可用数据 —— 那是 2026-12-17 实测的现状（artifact 461：
    正文里有类别/状态ID/来源场次/参考依据/视觉描述/提示词，结构化字段里
    只有 5 个治理字段）。洋子的 07 稿末尾带 `yoko-assets` 块，平台据此
    判定合格、据此生成画布节点。

    == 口径 ==
    * 块必须**恰好一个**、JSON 合法、每项有 string 的 `id`、
      `kind ∈ {character, scene, prop, shotFrame}`、且有 `prompt`；
    * 块里的每条资产，在 `asset_manifest.entries[]` 里必须有对应条目，
      且带齐 `label` / `state_id` / `scenes` / `prompt`。

    == 旧稿迁移（块缺失但正文能回填 ⇒ 通过）==
    2026-12-16 之前出的稿没有块，但**正文里已经有同样的信息**
    （实测 artifact 461：`### CHR-S04-01｜老陈｜…` + `- 类别：/- 状态 ID：/
    - 来源场次：/- 视觉描述：/- 提示词：`）⇒ 平台可从正文回填，
    旧稿仍可「采用本稿到画布」。**新稿一律必须带块** ——
    块是下游唯一可靠的机器入口（提示词里已强制要求）。
    """
    from . import asset_manifest as manifest_mod

    document = payload.get("document")
    if not isinstance(document, str) or not document.strip():
        return ["S07 缺 document（完整交付稿）"]
    try:
        items, _ = manifest_mod.parse_asset_block(document)
    except manifest_mod.AssetBlockError as exc:
        return ["S07 资产表不合法：%s" % exc.reason_text]
    if not items:
        # 块缺失 ⇒ 旧稿迁移路径：从正文回填。
        items = manifest_mod.parse_document_assets(document)
        if not items:
            return ["S07 完整稿末尾缺 `yoko-assets` 机器可读资产块"
                    "（每条资产的稳定 ID、状态 ID、来源场次、参考依据与完整图片提示词"
                    "必须能被下游与画布读取，不能只写在正文里）"]

    manifest = payload.get("asset_manifest")
    entries = manifest.get("entries") if isinstance(manifest, dict) else None
    if not isinstance(entries, list) or not entries:
        return ["S07 asset_manifest.entries 为空 —— 资产块里的每条资产都要进清单"]

    failures: list[str] = []
    by_slot: dict[str, dict] = {}
    # 多状态判定看**整体**（洋子口径）：同一 asset_id 出现多个状态 ⇒ 槽位带 `--stateId`。
    state_counts: dict[str, set[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        asset_id = str(entry.get("asset_id") or "").strip()
        if asset_id:
            state_counts.setdefault(asset_id, set()).add(
                str(entry.get("state_id") or "default").strip() or "default")
    for item in items:
        state_counts.setdefault(item["asset_id"], set()).add(item["state_id"])
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        asset_id = str(entry.get("asset_id") or "").strip()
        state_id = str(entry.get("state_id") or "default").strip() or "default"
        slot = ("%s--%s" % (asset_id, state_id)
                if len(state_counts.get(asset_id, set())) > 1 else asset_id)
        by_slot[slot] = entry

    for item in items:
        entry = by_slot.get(item["slot_id"])
        if entry is None:
            failures.append("S07 资产 %s 未进 asset_manifest.entries" % item["slot_id"])
            continue
        for key, label in (("label", "可读名"), ("state_id", "状态 ID"),
                           ("prompt", "完整图片提示词")):
            if _is_empty(entry.get(key)):
                failures.append("S07 资产 %s 缺 %s（%s）"
                                % (item["slot_id"], key, label))
        scenes = entry.get("scenes")
        if not isinstance(scenes, list):
            failures.append("S07 资产 %s 缺 scenes（适用场次数组）" % item["slot_id"])
    return failures


def _s07_manifest_locked(payload: dict, context: dict) -> list[str]:
    manifest = payload.get("asset_manifest")
    if not isinstance(manifest, dict):
        return ["S07 缺 asset_manifest"]
    if not manifest.get("locked"):
        # 未锁是**常规状态**（候选未锁），不是失败；但下游不得消费
        return []
    failures = []
    for i, e in enumerate(manifest.get("entries") or []):
        if not isinstance(e, dict):
            continue
        if e.get("approval") != "human_confirmed":
            failures.append("S07 manifest 已标 locked，但 entries[%d] 未人工确认"
                            "（approval=%r）——锁定必须人工确认整份 manifest" % (i, e.get("approval")))
    return failures


# —— S08

def _s08_line_duration_present(payload: dict, context: dict) -> list[str]:
    scenes = payload.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return ["S08 缺 scenes：表演指导不得为空"]
    failures = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            failures.append("S08 scenes[%d] 不是对象" % i)
            continue
        lines = sc.get("lines")
        if lines is None:
            # ⚠️ 这里曾 `continue`（放行）——**fail-open**：模型只要不输出 `lines`
            # （例如换成 `dialogue`），整条「台词时长不得缺失」的规则就被绕过。
            # 「缺台词」与「台词为空」都是不合格，必须显式失败。
            failures.append("S08 scenes[%d] 缺台词 lines"
                            "（每句台词自然时长不得缺失）" % i)
            continue
        if not isinstance(lines, list):
            failures.append("S08 scenes[%d].lines 不是数组" % i)
            continue
        if not lines:
            failures.append("S08 scenes[%d].lines 为空"
                            "（每句台词自然时长不得缺失）" % i)
            continue
        for j, ln in enumerate(lines):
            if not isinstance(ln, dict):
                failures.append("S08 scenes[%d].lines[%d] 不是对象" % (i, j))
                continue
            dur = ln.get("natural_duration_sec")
            if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
                failures.append("S08 scenes[%d].lines[%d] 缺自然时长 natural_duration_sec"
                                "（台词时长不得缺失）" % (i, j))
            err = ln.get("duration_error_sec")
            if err is None:
                failures.append("S08 scenes[%d].lines[%d] 缺时长误差区间 duration_error_sec"
                                "（时长以语速与换气推算并给误差区间）" % (i, j))
            elif not isinstance(err, (int, float)) or isinstance(err, bool) or err < 0:
                failures.append("S08 scenes[%d].lines[%d] duration_error_sec 非法：%r" % (i, j, err))
    return failures


def _s08_overlong_line_hint(payload: dict, context: dict) -> list[str]:
    limit = context.get("max_line_duration_sec")
    if limit is None:
        return ["S08 缺约束 max_line_duration_sec——无法判定超长台词"
                "（fail-closed，不做默认值兜底）"]
    failures = []
    for i, sc in enumerate(payload.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        for j, ln in enumerate(sc.get("lines") or []):
            if not isinstance(ln, dict):
                continue
            dur = ln.get("natural_duration_sec")
            if not isinstance(dur, (int, float)) or isinstance(dur, bool):
                continue
            if dur > limit and _is_empty(ln.get("split_hint")):
                failures.append("S08 scenes[%d].lines[%d] 台词自然时长 %s > 上限 %s，"
                                "却无 split_hint —— 超长台词须提示拆句或拆镜"
                                % (i, j, dur, limit))
    return failures


# —— S09

def _s09_shot_order_complete(payload: dict, context: dict) -> list[str]:
    shots = payload.get("shots")
    if not isinstance(shots, list) or not shots:
        return ["S09 缺 shots：镜头清单不得为空"]
    failures = []
    for i, sh in enumerate(shots):
        if not isinstance(sh, dict):
            failures.append("S09 shots[%d] 不是对象" % i)
            continue
        ordinal = sh.get("ordinal")
        if not isinstance(ordinal, int) or isinstance(ordinal, bool) or ordinal != i + 1:
            failures.append("S09 shots[%d].ordinal 应为 %d，实际 %r"
                            "（镜头顺序必须完整且连续）" % (i, i + 1, ordinal))
        for key in ("shot_size", "camera_move"):
            if _is_empty(sh.get(key)):
                failures.append("S09 shots[%d] 缺 %r" % (i, key))
        dur = sh.get("duration_sec")
        if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
            failures.append("S09 shots[%d] 缺有效时长 duration_sec" % i)
        # 洋子口径：`promptStatus=planning` 的规划项**没有**正式提示词；
        # 只有 `compiled`（按已选模型规则编译完成）才必须有提示词正文。
        status = str(sh.get("prompt_status") or "").strip().lower()
        if status == "compiled" and _is_empty(sh.get("video_prompt")):
            failures.append("S09 shots[%d] 标为 compiled 却没有 video_prompt"
                            "（洋子口径：compiled 必须有按模型格式编译的提示词）" % i)
    return failures


def _s09_continuity_declared(payload: dict, context: dict) -> list[str]:
    """跨镜连续性（左右轴线、姿势接力）**显式声明**（[R] S09 实现要点）。"""
    shots = payload.get("shots") or []
    failures = []
    for i, sh in enumerate(shots):
        if i == 0:
            continue
        if not isinstance(sh, dict):
            continue
        cont = sh.get("continuity")
        if not isinstance(cont, dict) or not cont:
            failures.append("S09 shots[%d] 缺 continuity —— 跨镜连续性"
                            "（左右轴线 / 姿势接力）须显式声明" % i)
            continue
        if not (cont.get("axis") or cont.get("pose_relay")):
            failures.append("S09 shots[%d].continuity 未声明 axis 或 pose_relay" % i)
    return failures


# —— S09 CINEDANCE 工业级结构（洋子口径）——

def _s09_cinedance_eight_sections(payload: dict, context: dict) -> list[str]:
    """交付稿必须**写满八节**（洋子 S09 交付结构）。

    == 为什么按章节标题判定而不是按 JSON 字段 ==
    八节是**给人读的交付稿**结构：导演方案、空间图、台账这些内容的形态因项目而异，
    硬塞进固定 JSON 字段会逼模型填空话。正确做法是「稿子里必须有这八节且有实质内容」，
    结构化数据（镜头清单 / 生成单元）另走字段校验。
    """
    doc = str(payload.get("document") or "")
    if not doc.strip():
        return ["S09 交付稿为空：八节结构无法校验"]
    from . import cinedance as cd
    failures: list[str] = []
    for key, title, hint in cd.CINEDANCE_SECTIONS:
        # 取章节标题的**关键词**（去掉序号与标点）做包含判定。
        core = title.split("、", 1)[-1].strip()
        core = core.split("（", 1)[0].strip()
        if not core:
            core = title
        if core and core not in doc:
            failures.append("S09 交付稿缺章节「%s」（%s）" % (core, hint))
    return failures


def _s09_director_plan_present(payload: dict, context: dict) -> list[str]:
    """导演方案必须存在且非空（洋子：拍法门的第一份成果）。"""
    plan = payload.get("director_plan")
    if not isinstance(plan, dict) or not plan:
        return ["S09 缺 director_plan —— 导演方案（总拍法 / 主机位 / 运镜纪律）不得为空"]
    failures: list[str] = []
    if not str(plan.get("overall_approach") or "").strip():
        failures.append("S09 director_plan 缺 overall_approach（总拍法）")
    if not str(plan.get("main_camera") or "").strip():
        failures.append("S09 director_plan 缺 main_camera（主机位）")
    if not str(plan.get("camera_discipline") or "").strip():
        failures.append("S09 director_plan 缺 camera_discipline（运镜纪律）")
    return failures


def _s09_generation_units_cover(payload: dict, context: dict) -> list[str]:
    """生成单元必须**覆盖全部镜头且不重叠不遗漏**（洋子口径）。"""
    from . import cinedance as cd
    units = payload.get("generation_units")
    if not isinstance(units, list) or not units:
        return ["S09 缺 generation_units —— 生成单元候选不得为空"]
    result = cd.check_units_coverage(payload.get("shots") or [], units)
    return list(result["problems"])


def _s09_continuity_ledger(payload: dict, context: dict) -> list[str]:
    """连续性台账必须存在且逐场列出状态（洋子第七节）。"""
    ledger = payload.get("continuity_ledger")
    if not isinstance(ledger, dict) or not ledger.get("rows"):
        return ["S09 缺 continuity_ledger —— 连续性台账（跨场状态主线）不得为空"]
    return []


def _s08_dialogue_verbatim(payload: dict, context: dict) -> list[str]:
    """S08 的台词原文必须**逐字**取自 S05 剧本 —— 不得改写 / 删改 / 翻译 / 润色 / 压缩 / 编造。

    **参考侧口径**（2026-12-13 用 craft-anything 取证，工程 `output/craft-yoko-s08/`）：
    * `film-acting/SKILL.md`（08 ACTING）：「**不得未经用户授权重写剧本和角色圣经**」
      ＋「涉及**删词**、改事件或改变已确认停顿含义时回对应阶段确认，不借『压节奏』越权」；
    * `film-cinedance/SKILL.md`（09）：「禁止：未经用户授权改写故事、角色、世界观、分场、剧本**或台词**」；
    * `film-cinedance/references/prompt-output-contract.md`：「**逐字核对对白**……不能为了打斗或凑时长**删改台词**」；
    * `film-cinedance/references/h3-prompt-format.md`：「**不得翻译、润色或压缩台词**」。

    ⇒ 我方 S08 的 `lines[].dialogue` **必须逐字等于**上游 S05 同一行的 `line`。

    **判定口径**（只罚「改写」，不罚「抄错 id」）：
    * 上游台词行来自 `context["s05_dialogue_rows"]`（`(scene_id, line_id, character, line)`）；
    * **同 `line_id`** 的上游行存在 ⇒ 本行 `dialogue` 必须**逐字等于**它（否则 = 改写/删改/翻译/润色/压缩）；
    * `line_id` 对不上但**原文完全一致** ⇒ **通过**（id 命名漂移不是改写，别误伤）；
    * 任何上游行都找不到该原文 ⇒ **失败**（编造台词）；
    * `dialogue` **留空不判失败**（A3 的有意取舍：S08 **不强制**覆盖 S05 全部台词行 ——
      强制全覆盖会频繁 fail-closed）；
    * **上游不可得**（context 里没有 `s05_dialogue_rows`）**且本产物确实带了台词**
      ⇒ **fail-closed**（与 S06 同口径：无法证明逐字，就不放行）；
      本产物**根本没带台词** ⇒ 无从判 ⇒ 不失败（不误伤无台词场景）。
    """
    def _clip(text: str, limit: int = 60) -> str:
        text = str(text)
        return text if len(text) <= limit else text[:limit] + "…"

    scenes = payload.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return []  # 「缺 scenes」由 S08-LINE-DURATION-PRESENT 负责判

    # 先收集本产物里**带了台词**的行（留空的行不参与判定）。
    said: list[tuple[int, int, dict, str]] = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        for j, ln in enumerate(sc.get("lines") or []):
            if not isinstance(ln, dict):
                continue
            if _is_empty(ln.get("dialogue")):
                continue
            said.append((i, j, ln, str(ln.get("dialogue")).strip()))
    if not said:
        return []  # 本产物没有任何台词原文 ⇒ 无可判（上游缺台词行时这是正常形态）

    if "s05_dialogue_rows" not in context:
        return ["S08 缺 S05 台词引用表（context.s05_dialogue_rows）——"
                "无法证明台词逐字取自上游剧本（fail-closed）"]

    rows = context.get("s05_dialogue_rows") or []
    upstream_texts: set[str] = set()
    upstream_by_line_id: dict[str, list[str]] = {}
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) < 4:
            continue
        text = str(row[3]).strip()
        if not text:
            continue
        upstream_texts.add(text)
        upstream_by_line_id.setdefault(str(row[1]).strip(), []).append(text)

    failures: list[str] = []
    for i, j, ln, text in said:
        if text in upstream_texts:
            continue  # 逐字一致 ✔（不论 line_id 是否对得上）
        line_id = str(ln.get("line_id") or "").strip()
        originals = upstream_by_line_id.get(line_id) or []
        if originals:
            failures.append(
                "S08 scenes[%d].lines[%d] 的台词**被改写** —— 必须逐字照抄 S05 原文"
                "（不得改写/删改/翻译/润色/压缩）：上游 line_id %s 的原文是「%s」，"
                "本行写的是「%s」" % (i, j, line_id, _clip(originals[0]), _clip(text)))
            continue
        failures.append(
            "S08 scenes[%d].lines[%d] 的台词「%s」**在 S05 剧本里没有对应原文** —— "
            "逐字核对失败（不得编造台词；S05 未给结构化台词行时本行应留空）"
            % (i, j, _clip(text)))
    return failures


#: 语义规则实现表：`rule_id` → 实现
_SEMANTIC_RULES: dict[str, Callable[[dict, dict], list[str]]] = {
    "S01-CONCRETE_SETTING": _s01_concrete_setting,
    "S01-DURATION-MATCH-ROUTE": _s01_duration_match_route,
    "S02-CONCRETE-APPEARANCE": _s02_concrete_appearance,
    "S03-NO-FAKE-LOCKED": _s03_no_fake_locked,
    "S04-SCENE-BUDGET-PRESENT": _s04_scene_budget_present,
    "S04-TOTAL-DURATION-WITHIN-ROUTE": _s04_total_duration_within_route,
    "S05-ACTION-NOT-ABSTRACT": _s05_action_not_abstract,
    "S05-LINE-DURATION": _s05_line_duration,
    "S06-NO-WRITE-BACK": _s06_no_write_back,
    "S07-FIRST-CANDIDATE-SYSTEM-AUTO": _s07_first_candidate_system_auto,
    "S07-MANIFEST-LOCKED": _s07_manifest_locked,
    "S07-ASSET-BLOCK-PRESENT": _s07_asset_block_present,
    "S08-LINE-DURATION-PRESENT": _s08_line_duration_present,
    "S08-OVERLONG-LINE-HINT": _s08_overlong_line_hint,
    "S08-DIALOGUE-VERBATIM": _s08_dialogue_verbatim,
    "S09-SHOT-ORDER-COMPLETE": _s09_shot_order_complete,
    "S09-CONTINUITY-DECLARED": _s09_continuity_declared,
    "S09-CINEDANCE-EIGHT-SECTIONS": _s09_cinedance_eight_sections,
    "S09-DIRECTOR-PLAN-PRESENT": _s09_director_plan_present,
    "S09-GENERATION-UNITS-COVER": _s09_generation_units_cover,
    "S09-CONTINUITY-LEDGER": _s09_continuity_ledger,
}


def rule_coverage() -> dict[str, list[str]]:
    """自检：**声明的规则都有实现，实现的规则都被声明**。

    返回 `{"declared_without_impl": [...], "impl_without_declared": [...]}`；
    两个列表都为空才算通过（防止「文档写了但不执行」与「执行了但没写」）。
    """
    declared: set[str] = set()
    for stage in load_all().values():
        for r in stage.semantic_rules:
            declared.add(r["rule_id"])
    implemented = set(_SEMANTIC_RULES)
    return {
        "declared_without_impl": sorted(declared - implemented),
        "impl_without_declared": sorted(implemented - declared),
    }


def semantic_failures(stage_id: str, payload: dict | None,
                       context: dict | None = None) -> list[str]:
    """阶段语义层判定 —— 返回失败列表（空 = 通过）。

    **只执行该阶段声明的规则**（不多跑，也不少跑）；未声明的规则不会被隐式执行。
    """
    stage = load_stage(stage_id)
    payload = payload or {}
    context = context or {}
    failures: list[str] = []
    for r in stage.semantic_rules:
        rule_id = r["rule_id"]
        fn = _SEMANTIC_RULES.get(rule_id)
        if fn is None:
            failures.append("语义规则 %r 无实现 —— fail-closed" % rule_id)
            continue
        failures.extend(fn(payload, context))
    return failures


# ────────────────────────────────────────────────────────── 三层串联

def validate_stage(stage_id: str, payload: dict | None,
                    context: dict | None = None,
                    inputs: dict | None = None) -> dict:
    """校验一个阶段产物。**不通过即抛 `StageRejected`**（fail-closed）。

    层序：`inputs` → `schema` → `semantic`。
    后续层不再执行（最早失败层即根因）。

    `inputs` 给了就查 required inputs；没给则**跳过该层**（由调用方决定是否查）——
    但**一旦给了且缺失，一律拒绝**。
    """
    stage = load_stage(stage_id)
    payload = payload or {}
    context = context or {}

    # ── ① required inputs ─────────────────────────────────────────
    if inputs is not None:
        failures = check_required_inputs(stage_id, inputs)
        if failures:
            raise StageRejected(stage_id, "inputs", failures)

    # ── ② schema 层（draft-07）─────────────────────────────────────
    try:
        from jsonschema import Draft7Validator
    except ImportError:
        raise StageRejected(stage_id, "schema", ["缺 jsonschema，无法执行 schema 层（fail-closed）"])
    errors = [
        "%s: %s" % ("/".join(str(p) for p in e.absolute_path) or "<root>", e.message)
        for e in Draft7Validator(stage.output_schema).iter_errors(payload)
    ]
    if errors:
        raise StageRejected(stage_id, "schema", errors)

    # ── ③ 语义层 ──────────────────────────────────────────────────
    semantic = semantic_failures(stage_id, payload, context)
    if semantic:
        raise StageRejected(stage_id, "semantic", semantic)

    return {
        "version": STAGE_VERSION,
        "stage_id": stage_id,
        "name": stage.name,
        "passed": True,
        "required": stage.required,
        "skippable": stage.skippable,
        "counts_as_lock": stage.counts_as_lock,
        "semantic_rules": [r["rule_id"] for r in stage.semantic_rules],
    }


# ────────────────────────────────────────────────────────── skip 语义

def build_skip_record(stage_id: str, reason: str, approved_by: str) -> dict:
    """构造合法 `SKIPPED` 记录。

    * **不可跳阶段** → 拒绝（`stage_not_skippable`）。
    * **可跳阶段** → 必须给出非空 `reason` 与 `approved_by`，否则拒绝。
    """
    stage = load_stage(stage_id)
    if not stage.skippable:
        raise StageRejected(stage_id, "skip", ["阶段 %s 不可跳过（reason_code=stage_not_skippable）"
                                               % stage_id])
    if _is_empty(reason):
        raise StageRejected(stage_id, "skip", ["跳过 %s 必须给出原因 reason" % stage_id])
    if _is_empty(approved_by):
        raise StageRejected(stage_id, "skip", ["跳过 %s 必须记录批准人 approved_by" % stage_id])
    return {
        "stage_id": stage_id,
        "name": stage.name,
        "status": "SKIPPED",
        "reason": reason,
        "approved_by": approved_by,
        "counts_as_lock": False,
        "semantics": stage.skip_semantics.get("on_skip", ""),
    }


# ────────────────────────────────────────────────────────── 失效传播

def downstream_stages(stage_id: str) -> list[str]:
    """某阶段的下游阶段列表（按链序）。"""
    stages = load_all()
    if stage_id not in stages:
        raise StageRejected(stage_id, "definition", ["未知阶段 %r" % stage_id])
    idx = STAGE_ORDER.index(stage_id)
    return list(STAGE_ORDER[idx + 1:])


def invalidation_plan(stage_id: str) -> dict:
    """上游改稿 → 下游标脏的执行计划。

    * 直接下游**全部**标 `stale`；
    * **S05 改稿 → 旧 S06 报告也必须 `stale`**（[R] L714）——S06 虽是「只出报告」
      的阶段，仍是 S05 的下游，故已含在内；
    * **切回**（restore）生成新头版本，**不改历史**；旧产物不覆盖。
    """
    stage = load_stage(stage_id)
    down = downstream_stages(stage_id)
    plan = stage.invalidation
    stale = list(plan.get("stale_on_change") or down)
    return {
        "stage_id": stage_id,
        "downstream": down,
        "stale": stale,
        "on_self_change": plan.get("on_self_change", ""),
        "restore": plan.get("restore", ""),
        "history_policy": "切回生成新头版本；旧 Artifact 不被覆盖；旧镜头保留来源 hash",
    }
