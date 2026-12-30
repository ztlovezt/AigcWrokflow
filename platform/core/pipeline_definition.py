"""PipelineDefinition · P1。

流水线定义：节点、依赖、可选分支、所需闸门、版本。Run 按定义动态建节点。

**契约（Lead 已定，agent 按此实现）**：
- 定义文件放 `config/pipelines/<pipeline_key>.json`，schema 为
  `config/schemas/pipeline-definition.schema.json`（唯一真相源）；
- `load(pipeline_key)` 返回校验通过的 dict，非法定义**抛异常**（fail-closed）；
- `node_keys(defn)` / `gates(defn)` / `human_gates(defn)` 供编排层使用；
- `human_gates` 只返回 `kind == "human"` 的闸门（M6 决策预算 ≤6 按它计数）；
- 旧采集入口（T1–T4）**不依赖本模块**，保持兼容。

**实现纪律**：
- schema 校验之外，还做**定义自身一致性**校验（节点键唯一、依赖可解析、
  闸门种类合法、人工闸门不超 M6 上限）——定义坏了必须**响亮地坏**，
  而不是建出一堆半截节点；
- 定义内容**不可变**：改定义 = 新版本（v3 §8.9）。`definition_sha256` 参与
  ExecutionPlan 的哈希，因此「用哪版定义跑的」永远可追。
"""
from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings

SCHEMA_NAME = "pipeline_definition"
PIPELINE_DIR = Path("config") / "pipelines"

#: M6 决策预算：单 Run 人工决策点上限（v3 §7.5）
MAX_HUMAN_GATES = 6

#: 闸门 kind 取值（与 pipeline-definition.schema.json 一致）
HUMAN = "human"
MACHINE = "machine"


class PipelineDefinitionError(Exception):
    """定义非法或缺失 —— fail-closed。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


def pipeline_dir() -> Path:
    return Path(settings.WORKSPACE_ROOT) / PIPELINE_DIR


def available() -> list:
    """已登记的 pipeline_key（目录扫描；不校验内容）。"""
    d = pipeline_dir()
    if not d.is_dir():
        return []
    return sorted(p.stem for p in d.glob("*.json"))


def load(pipeline_key: str) -> dict:
    """加载并校验流水线定义。非法 → 抛 PipelineDefinitionError。"""
    if not pipeline_key:
        raise PipelineDefinitionError("definition_missing", "pipeline_key 为空")
    path = pipeline_dir() / ("%s.json" % pipeline_key)
    if not path.is_file():
        raise PipelineDefinitionError("definition_missing", str(path))
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise PipelineDefinitionError("definition_invalid_json", str(exc)) from exc

    try:
        from .schema_loader import validate_schema
        validate_schema(SCHEMA_NAME, doc)
    except ImportError:  # pragma: no cover - 加载器不可用时退化为必填字段检查
        for key in ("schema", "pipeline_key", "version", "nodes"):
            if key not in doc:
                raise PipelineDefinitionError("definition_schema_invalid", "缺必填字段 %s" % key)
    except Exception as exc:
        raise PipelineDefinitionError("definition_schema_invalid", str(exc)) from exc

    if doc.get("pipeline_key") != pipeline_key:
        raise PipelineDefinitionError(
            "definition_key_mismatch",
            "文件名 %s 与 pipeline_key %s 不一致" % (pipeline_key, doc.get("pipeline_key")))

    _check_consistency(doc)
    return doc


def _check_consistency(defn: dict) -> None:
    """定义自身一致性（schema 管不到的：唯一性 / 依赖 / 闸门预算）。"""
    keys = node_keys(defn)
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise PipelineDefinitionError("definition_duplicate_node", ", ".join(dup))
    if not keys:
        raise PipelineDefinitionError("definition_no_nodes", "nodes 为空")

    known = set(keys)
    for node in defn.get("nodes") or []:
        for dep in node.get("depends_on") or []:
            if dep not in known:
                raise PipelineDefinitionError(
                    "definition_unknown_dependency",
                    "%s 依赖不存在的节点 %s" % (node.get("key"), dep))

    gate_names = {g.get("gate") for g in gates(defn)}
    for node in defn.get("nodes") or []:
        for g in node.get("gates") or []:
            if g not in gate_names:
                raise PipelineDefinitionError(
                    "definition_unknown_gate", "%s 引用了未登记的闸门 %s" % (node.get("key"), g))

    humans = human_gates(defn)
    if len(humans) > MAX_HUMAN_GATES:
        raise PipelineDefinitionError(
            "definition_gate_budget_exceeded",
            "人工闸门 %d 个 > M6 上限 %d" % (len(humans), MAX_HUMAN_GATES))


def node_keys(defn: dict) -> list:
    return [n["key"] for n in (defn.get("nodes") or [])]


def gates(defn: dict) -> list:
    return list(defn.get("gates") or [])


def human_gates(defn: dict) -> list:
    """人工闸门（M6 决策预算按它计数；机器闸门如 L0 不计入）。"""
    return [g for g in gates(defn) if (g.get("kind") or HUMAN) == HUMAN]


def machine_gates(defn: dict) -> list:
    """机器闸门（如 L0 许可硬阻断预检）——不占 M6 决策预算。"""
    return [g for g in gates(defn) if (g.get("kind") or HUMAN) == MACHINE]


def node_by_key(defn: dict, key: str) -> dict:
    """按 key 取节点定义；不存在返回 {}（调用方自行决定是否 fail-closed）。"""
    for n in defn.get("nodes") or []:
        if n.get("key") == key:
            return n
    return {}


def gates_for_node(defn: dict, key: str) -> list:
    """某节点上的闸门定义（按 gates 数组声明顺序）。"""
    node = node_by_key(defn, key)
    wanted = list(node.get("gates") or [])
    return [g for g in gates(defn) if g.get("gate") in wanted]


def depends_on(defn: dict, key: str) -> list:
    return list((node_by_key(defn, key) or {}).get("depends_on") or [])


def definition_sha256(defn: dict) -> str:
    """定义内容哈希（规范化；参与 ExecutionPlan 哈希）。"""
    from .schema_loader import canonical_hash
    return canonical_hash(defn)


def decision_budget(defn: dict) -> dict:
    """M6 决策预算口径（v3 §7.5）：人工闸门计数 + 是否触顶。"""
    humans = human_gates(defn)
    return {
        "human_gates": [g.get("gate") for g in humans],
        "count": len(humans),
        "max": MAX_HUMAN_GATES,
        "exceeded": len(humans) > MAX_HUMAN_GATES,
        "machine_gates": [g.get("gate") for g in machine_gates(defn)],
    }
