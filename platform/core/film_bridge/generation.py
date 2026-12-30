"""P3-06：九阶段单文本通道端到端生成引擎。

== 定位 ==

从**一句话**出发，经**真实出网**（`storyboard_llm._post_chat`，F4-8 已确认的
唯一单文本通道出口）逐阶段生成 S01→S09 的阶段产物，每一步都留下**可查的证据**：

  1. **真实 payload**：由 `constraints.build_creation_payload()` 装配，
     `serialize_creation_payload()` 序列化（与真实出站同口径），
     `compute_payload_hash()` 对**最终序列化结果**留内容寻址 hash（F4-2/F4-7）；
  2. **canary 扫描**：在**真实序列化 payload** 上查 canary（F4-10）——
     不是只查「included 列表」；
  3. **契约校验**：`stages.validate_stage()` 三层（inputs → schema → 语义），
     任一层不过即 **fail-closed**，不落库；
  4. **落库 + 锁稿**：Artifact（内容寻址 checksum）+ `lock_service.lock_draft()`
     （P2-06 唯一当前锁）⇒ **每步锁稿 hash 可查**；
  5. **上下文隔离**：下游只吃**当前有效锁稿链**的产物；
     未锁草稿 / 旧版本 / 其他 Run / 其他项目 **一律不进上下文**，
     且它们的**排除原因**写入 ContextManifest 的 `excluded`（可审计）。

== 与既有口径的关系 ==

* **F4-8**：出网出口 = `core.storyboard_llm._post_chat`（`[P2-05]` 已验收出站）。
  **不自建重复适配器**，不 mock。
* **F4-4**：缺通道 ⇒ **显式失败**，不静默降级、不切付费。
* **D9**：S03/S06 可跳，S04/S08 必做；S06 `counts_as_lock=false`（只出报告，不锁稿）。
* **D10**：S07 首图**只自动候选**、标 `SYSTEM_AUTO`、approval=`pending`；
  **不得**把系统候选伪装成用户已批准 ⇒ 未人工锁定时 S08/S09 的产物
  明确标注「基于未人工确认的候选 manifest」，**不冒充完整人工确认链**。
* **D2**：创作态归 Toonflow、证据归本平台；本模块只写**平台侧证据表**。

== 不做的事 ==

* 不生成图像/视频（S07 只产**资产清单**，真实出图属 P4-03）；
* 不实现页面交互（P3-09）；
* 不做 T5 回执链（`handoff_t5.py` 已有，本模块产出 ShotPackage 供其消费）。
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import (asset_context, asset_manifest, collab, constraints,
               import_anchor as import_anchor_mod,
               knowledge as knowledge_mod,
               lock_service, manifest as manifest_mod, revisions, stages,
               workbench_api)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

#: 出站失败时的原因码映射（复用 storyboard_llm 的分类，不另造一套）。
_STAGE_ARTIFACT_TYPE = "film_stage"
_STAGE_ARTIFACT_SCHEMA_VERSION = "film/stage/1"

#: 一句话 brief 的长度上限（超过即拒绝，不截断后当完整 brief 用）。
MAX_BRIEF_CHARS = 4000

#: 单阶段生成的出网超时（秒）。九阶段全链最坏 9 次调用。
DEFAULT_STAGE_TIMEOUT_SEC = 90.0

#: 中文台词语速（字/秒）——用于推导台词自然时长（S08）。
#: 取值依据：中文播音语速约 4–5 字/秒，取中值偏保守 4.5。
#: **这是推导规则，不是模型输出**；模型给了就以模型为准，缺了才按此推。
CHINESE_SPEECH_CHARS_PER_SEC = 4.5

#: 台词自然时长的误差区间（秒）——推算值必须带误差区间（S08 语义规则）。
DEFAULT_LINE_DURATION_ERROR_SEC = 0.2

#: 单句台词的自然时长上限（秒）。超过须给 `split_hint`（S08 语义规则）。
DEFAULT_MAX_LINE_DURATION_SEC = 6.0


#: P2-03 的受控排除原因词表。
EXCLUSION_REASONS = (
    "draft_unlocked", "stale_revision", "other_project",
    "out_of_scope", "unresolved_version", "policy_blocked",
)

#: P2-03 的六类上下文条目类型 —— **唯一真相源在 `manifest.ENTRY_TYPES`**，
#: 此处保留别名仅为兼容既有引用（不写第二份字面量）。
ENTRY_TYPES = manifest_mod.ENTRY_TYPES

#: 当前 P3-06 链**实际未接入**的上下文类型 —— 用「事实声明条目」占位，
#: 使 C1「六类齐备」成立（`--no-strict` 按 P2-03 §9 明确「仅排查用，生产不得开」）。
#:
#: ⚠️ **这是占位，不是伪造**：条目的内容就是「本次链未接入该类上下文」这个事实，
#: 带 `status="not_used"`。等 P4（资产/画布）/ P5（技能/知识/工具）接入真实上下文后，
#: 由**真实条目**替换。已登记为本任务的已知限制。
#:
#: **P5-00-A 进展**：`asset` 类**已接入真实条目**（`asset_context.collect_asset_context`
#: ⇒ 已选用版本进 `included`、未选用候选进 `excluded`），
#: 本常量只用于说明**尚**未接入的四类。
NOT_USED_ENTRY_TYPES = ("canvas", "skill", "knowledge", "tool_result")


class GenerationError(Exception):
    """生成失败（fail-closed）。`code` 是稳定原因码，`detail` 是可读说明。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


class StageGenerationError(GenerationError):
    """某一阶段生成/校验失败（阶段级）。"""


# ---------------------------------------------------------------------------
# 出稿模式（批次 B：对齐轮 / 出稿轮）
# ---------------------------------------------------------------------------

#: **出稿轮**：结构化产物（沿用既有 schema + 语义校验 + 落库 + 人工采用锁稿）。
MODE_DRAFT = "draft"

#: **对齐轮**：自由文本（题材判断 / 候选 / 推荐理由 / 下一步）；
#: **不落 Artifact、不锁稿、不 bump revision**。
MODE_CLARIFY = "clarify"

MODES = (MODE_DRAFT, MODE_CLARIFY)

#: **方法论开关**（回滚用）：`0` ⇒ 退回旧装配（不含洋子方法论）。
#:
#: ⚠️ 这是**紧急回退**用的，不是常规配置：
#: 方法论缺失会让出稿退回「填表」模式（死板），因此默认开。
METHODOLOGY_ENABLED = os.environ.get("FILM_STAGE_METHOD_V1", "1") != "0"


@dataclass(frozen=True)
class ClarifyOutcome:
    """**对齐轮**的结果（自由文本；没有任何创作事实落库）。"""

    stage: str
    status: str = "awaiting_author"
    reply: str = ""
    session_id: str = ""
    positioning: str = ""
    llm_calls: int = 0
    elapsed_ms: int = 0
    excluded: list = field(default_factory=list)
    methodology_version: str = ""
    bundle_sha256: str = ""

    def as_dict(self) -> dict:
        return {
            "kind": "clarification",
            "stage": self.stage,
            "status": self.status,
            "reply": self.reply,
            "session_id": self.session_id,
            "positioning": self.positioning,
            "llm_calls": self.llm_calls,
            "elapsed_ms": self.elapsed_ms,
            "excluded": list(self.excluded),
            "methodology_version": self.methodology_version,
            "bundle_sha256": self.bundle_sha256,
        }


# ---------------------------------------------------------------------------
# 结果结构
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StageOutcome:
    """一个阶段的生成结果（**证据**：hash / 锁稿 id / 调用次数 / canary 命中）。"""

    stage: str
    status: str                       # generated | skipped | bypassed_import | failed
    artifact_id: int = 0
    artifact_revision: int = 0
    content_hash: str = ""
    lock_id: int = 0
    lock_revision: int = 0
    payload_hash: str = ""
    manifest_hash: str = ""
    llm_calls: int = 0
    canary_hits: list = field(default_factory=list)
    excluded_entries: list = field(default_factory=list)
    failures: list = field(default_factory=list)
    elapsed_ms: int = 0
    #: **P5-00-B**：`BYPASSED_IMPORT` 的可查记录（状态 + 理由 + 批准 + 锚点）。
    #: 非空 ⇒ 该阶段**因导入而未生成**（不锁稿、不算锁）。
    bypass_record: dict | None = None

    def as_dict(self) -> dict:
        return {
            "stage": self.stage,
            "status": self.status,
            "artifact_id": self.artifact_id,
            "artifact_revision": self.artifact_revision,
            "content_hash": self.content_hash,
            "lock_id": self.lock_id,
            "lock_revision": self.lock_revision,
            "payload_hash": self.payload_hash,
            "manifest_hash": self.manifest_hash,
            "llm_calls": self.llm_calls,
            "canary_hits": self.canary_hits,
            "excluded_entries": self.excluded_entries,
            "failures": self.failures,
            "elapsed_ms": self.elapsed_ms,
            "bypass_record": self.bypass_record,
        }


@dataclass(frozen=True)
class ChainOutcome:
    """九阶段全链结果。"""

    project_id: str
    run_id: int
    brief: str
    stages: list = field(default_factory=list)
    shot_package: dict | None = None
    shot_package_hash: str = ""
    total_llm_calls: int = 0
    total_canary_hits: list = field(default_factory=list)
    #: **P5-00-B**：`BYPASSED_IMPORT` 记录（导入起步材料时才有）。
    bypass_records: list = field(default_factory=list)
    #: **P5-00-B**：导入锚点（`import_anchor.as_dict()`）；一句话入口没有锚点。
    import_anchor: dict | None = None

    @property
    def passed(self) -> bool:
        return bool(self.stages) and all(s.status != "failed" for s in self.stages)

    def as_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "run_id": self.run_id,
            "brief": self.brief,
            "passed": self.passed,
            "total_llm_calls": self.total_llm_calls,
            "total_canary_hits": self.total_canary_hits,
            "stages": [s.as_dict() for s in self.stages],
            "shot_package_hash": self.shot_package_hash,
            "shot_package_present": self.shot_package is not None,
            # **P5-00-B**：导入起步材料的可查记录（无导入时为空列表）
            "bypass_records": list(self.bypass_records),
            "import_anchor": self.import_anchor,
        }


# ---------------------------------------------------------------------------
# 上下文隔离 —— 「谁可以进上下文」
# ---------------------------------------------------------------------------

def collect_locked_context(project_id: str, *, upstream: list[str] | None = None,
                           run_id: int | None = None,
                           stage_id: str = "") -> tuple[dict, list]:
    """收集**当前有效锁稿链**的阶段产物作为下游上下文。

    返回 ``(included, excluded)``：
    * `included`：**只有**被 `CreativeLock` 锁定且 `is_current=1` 的阶段产物；
    * `excluded`：**同项目里存在、但按纪律不得进上下文**的东西，
      逐条带 `exclusion_reason`（可审计）。

    **P5-00-A**：`stage_id` 属于消费资产的阶段（S08/S09）时，
    **已选用资产**也进 `included`（真实 asset 条目），
    未选用候选 / 旧版本 / 其他项目资产进 `excluded`。

    **排除项的来源**（P3-07 的四类隔离源）：
    ① 未锁草稿（Artifact 存在但无对应当前锁）；
    ② 旧版本（Artifact.revision < 当前有效锁的 target_revision）；
    ③ 其他 Run（同 project_id 但不在本链上的 Run）；
    ④ 其他项目（不同 project_id 的产物）。

    ⚠️ `excluded` 里**只带元数据**（entry_id / 类型 / 排除原因 / 来源），
    **不带正文** ⇒ canary 正文不会经由 manifest 泄漏。
    """
    from core.models import Artifact, CreativeLock

    included: list[dict] = []
    excluded: list[dict] = []

    stage_ids = list(upstream or [])

    # ① 当前有效锁（唯一可进上下文的来源）
    current_by_stage: dict[str, CreativeLock] = {}
    for sid in stage_ids:
        lock = lock_service.find_current_lock(project_id, sid)
        if lock is None:
            continue
        current_by_stage[sid] = lock
        art = Artifact.objects.filter(pk=lock.artifact_id).first()
        if art is None:
            excluded.append({
                "entry_id": "lock:%d" % lock.id,
                "entry_type": "document",
                "exclusion_reason": "unresolved_version",
                "source_ref": {"project_id": project_id, "stage": sid},
            })
            continue
        # ⚠️ **不填 content_hash** —— P2-03 的 C8 要求 `content_hash == entry_hash(entry)`
        # （对除 content_hash 外的全部字段做规范化哈希）。正文的内容寻址哈希放在
        # `body_hash`（不参与排除自指键），保证「条目哈希」与「正文哈希」两个口径都在。
        included.append({
            "entry_id": "stage:%s" % sid,
            "entry_type": "document",
            "version": str(art.revision),
            "body_hash": art.checksum,
            "source_ref": {"project_id": project_id, "stage": sid, "artifact_id": art.id},
        })

    # ② 未锁草稿：同项目、同阶段类型、没有当前锁，**且属于本 Run**
    #    ⚠️ **必须同时校验 project_id 与 run_id** ——
    #    · 只校验 project_id ⇒ **其他项目**的同阶段产物会被误归类；
    #    · 不校验 run_id ⇒ **同项目其他 Run**的产物会被误当成本 Run 的草稿；
    #    两者都会让排除项**归因错误**（且可能与其他来源撞 entry_id）。
    for art in Artifact.objects.filter(type=_STAGE_ARTIFACT_TYPE):
        meta = art.meta if isinstance(art.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            continue
        if run_id is not None and art.run_id != run_id:
            continue
        sid = str(meta.get("stage") or "")
        if sid not in stage_ids:
            continue
        if sid in current_by_stage and current_by_stage[sid].artifact_id == art.id:
            continue
        excluded.append({
            "entry_id": "artifact:%d" % art.id,
            "entry_type": "document",
            "exclusion_reason": "draft_unlocked",
            "source_ref": {"project_id": project_id, "stage": sid, "artifact_id": art.id},
        })

    # ③ 旧版本：同阶段但不是当前锁指向的那一条（同样限定本项目）
    for sid, lock in current_by_stage.items():
        for art in Artifact.objects.filter(type=_STAGE_ARTIFACT_TYPE):
            meta = art.meta if isinstance(art.meta, dict) else {}
            if str(meta.get("project_id") or "") != project_id:
                continue
            if str(meta.get("stage") or "") != sid:
                continue
            if art.id == lock.artifact_id:
                continue
            if (art.revision or 0) >= (lock.target_revision or 0):
                continue
            excluded.append({
                "entry_id": "artifact:%d" % art.id,
                "entry_type": "document",
                "exclusion_reason": "stale_revision",
                "source_ref": {"project_id": project_id, "stage": sid, "artifact_id": art.id},
            })

    # ⑤ **资产库条目（P5-00-A）** —— 只在**消费资产**的阶段接入。
    #    已选用版本 ⇒ included；未选用候选 / 旧版本 / 其他项目资产 ⇒ excluded。
    if stage_id in asset_context.ASSET_CONSUMING_STAGES:
        asset_inc, asset_exc = asset_context.collect_asset_context(project_id)
        included.extend(asset_inc)
        excluded.extend(asset_exc)

    return included, excluded


def collect_foreign_exclusions(project_id: str, *, run_id: int | None,
                               exclude_ids: set | None = None) -> list:
    """列出**其他 Run / 其他项目**的同类型产物（作为排除项登记，不进上下文）。

    这些是 P3-07 的隔离源③④：**别的项目**与**别的 Run** 的数据
    **绝不进本项目本 Run 的上下文**。

    ⚠️ 判定是「**不是本项目本 Run 的产物**」—— 同项目但**其他 Run** 的产物
    同样必须排除（只按 project_id 判会漏掉这一类）。

    ⚠️ `exclude_ids`：**已被当前锁引用**的产物（上游已锁稿）必须跳过 ——
    否则同一件产物会同时出现在 `included` 与 `excluded`，
    违反 P2-03 的 **C5**（两者的 entry_id 不得有交集）。
    """
    from core.models import Artifact

    skip = {int(i) for i in (exclude_ids or set())}
    excluded: list[dict] = []
    for art in Artifact.objects.filter(type=_STAGE_ARTIFACT_TYPE):
        if art.id in skip:
            continue
        meta = art.meta if isinstance(art.meta, dict) else {}
        pid = str(meta.get("project_id") or "")
        same_project = (pid == project_id)
        same_run = (run_id is not None and art.run_id == run_id)
        if same_project and same_run:
            continue
        # 同项目但其他 Run ⇒ 本次请求不需要它（out_of_scope）；
        # 不同项目 ⇒ other_project。
        reason = "out_of_scope" if same_project else "other_project"
        excluded.append({
            "entry_id": "artifact:%d" % art.id,
            "entry_type": "document",
            "exclusion_reason": reason,
            "source_ref": {"project_id": pid, "artifact_id": art.id},
        })
    return excluded


def merge_excluded(*groups: list) -> list:
    """合并多组排除项并**按 entry_id 去重**（P2-03 的 C6：内部不得重复）。

    同一件产物可能被多个来源看到（如「未锁草稿」与「其他 Run」都命中）；
    排除原因**取第一个非空的**，entry 其余字段保留首个。
    """
    out: dict[str, dict] = {}
    for group in groups:
        for entry in group or []:
            eid = str(entry.get("entry_id") or "")
            if not eid:
                continue
            if eid in out:
                if not out[eid].get("exclusion_reason") and entry.get("exclusion_reason"):
                    out[eid]["exclusion_reason"] = entry["exclusion_reason"]
                continue
            out[eid] = dict(entry)
    return list(out.values())


# ---------------------------------------------------------------------------
# Prompt 装配
# ---------------------------------------------------------------------------

def _schema_hint(schema: dict, depth: int = 0) -> str:
    """把 output_schema 压成人类可读的字段要求（供 system prompt 使用）。

    **递归展开嵌套结构**（最多 3 层）—— 顶层字段名不够：
    `S02.characters[]` 的每一项还需 `name/facial_features/hairstyle/clothing`，
    不写出来模型就会漏（漏了会被契约校验拦下）。

    **字段 `description` 也进提示词**（2026-12-16）：schema 里的自描述是
    「这一栏该写什么」的唯一载体 —— 例如 S02 的 `document`（完整 markdown
    角色圣经）光有字段名模型无从判断。只写名字 ⇒ 模型按自己的理解乱填。
    ⚠️ 现有各阶段 schema **都没有** `description` ⇒ 对既有阶段**逐字不变**。
    """
    if depth > 3:
        return ""
    lines = []
    props = schema.get("properties") or {}
    for key in schema.get("required") or []:
        p = props.get(key) or {}
        t = p.get("type") or "any"
        extra = ""
        sub_lines = ""
        if t == "array":
            items = p.get("items") or {}
            it_type = items.get("type")
            if it_type == "string":
                extra = "，**每一项必须是字符串**（不要写成对象）"
            else:
                req = items.get("required") or []
                if req:
                    extra = "，每项必含：%s" % (", ".join(req))
                    sub_lines = _schema_hint(items, depth + 1)
                else:
                    extra = "，每项为 %s 对象" % (it_type or "object")
        elif t == "object":
            req = p.get("required") or []
            if req:
                extra = "，必含：%s" % (", ".join(req))
            sub_lines = _schema_hint(p, depth + 1)
        desc = str(p.get("description") or "").strip()
        if desc:
            extra += " —— %s" % desc
        # ⚠️ **括号必须在本行闭合**（2026-12-16 修正）：
        # 旧写法把子字段列表塞进括号里、再在最后补 `)` ⇒ 括号跨行不闭合，
        # 模型把「每项必含：name, facial_features, …」当成**要照抄的模板**，
        # 于是把字段名当数组元素输出，JSON 直接坏掉（S02 实测）。
        lines.append("  - %s (%s%s)" % (key, t, extra))
        if sub_lines:
            lines.append(sub_lines)
    return "\n".join(lines)


_STAGE_ROLE = {
    "S01": "你是短剧立项编剧，负责把一句话创意落成可拍的故事立项书。",
    "S02": "你是角色设定师，负责把主角与配角落成可画的角色档案。",
    "S03": "你是世界观设定师，负责给出空间规则、战力等级与时代风貌。",
    "S04": "你是分场大纲作者，负责把故事拆成带秒数预算的分场表。",
    "S05": "你是剧本作者，负责写出可见动作 + 自然台词的可拍剧本。",
    "S06": "你是剧本体检医生，**只出诊断报告**，绝不改写剧本本身。",
    "S07": "你是美术资产规划师，负责产出角色卡/场景/道具/分镜图的资产清单。",
    "S08": "你是表演指导，负责给出微表情、受力反应、配音语气与每句台词自然时长。",
    "S09": "你是摄影指导，负责产出景别、运镜、时长与视频提示词的镜头清单。",
}


#: 出网预算（`max_tokens`）—— **带 `document` 交付稿的阶段**要得更多。
#:
#: == 为什么需要 ==
#: 默认 1024 token **写不下**一份完整角色圣经 —— 实测出网输出被截断在半句
#: （"#### 心理动机\n-" 戛然而止）。洋子的 02 交付稿是数千字，必须给足预算。
#: ⚠️ 没有 `document` 字段的阶段**保持 1024**（逐字不变）。
DOCUMENT_STAGE_MAX_TOKENS = 8192

#: S07 的出网预算 —— 资产清单的体量是其它交付稿的数倍。
#:
#: == 为什么单独给 ==
#: S07 的产出 = 完整资产清单（角色/场景/道具/分镜，每条带**完整独立**的
#: 图片提示词）+ 正文里同样内容的 `yoko-assets` 块。洋子的实测稿 24 条提示词
#: ≈ 2 万字；按 8192 预算会把响应**截在半句** ⇒ 外层 JSON 解析失败 ⇒ 整稿报废。
S07_MAX_TOKENS = 32768

#: S09 的出网预算 —— **洋子八节交付稿 + 逐镜结构化镜头清单**。
#:
#: == 为什么必须单独给 ==
#: S09 的产出体量是所有阶段里最大的：交付稿要写满**八节**（时长复核 / 导演方案 /
#: 场景空间图 / 镜头清单 / 生成单元候选 / 素材方式 / 连续性台账 / 一致性核对），
#: 每节都有实质表格；`shots[]` 还要逐镜带景别、机位、焦段、光线、运动理由、
#: 对白、首尾帧、长时长理由。
#: 实测：8192 token ⇒ 响应在约 1.2 万中文字符处**被截断** ⇒ JSON 解析失败 ⇒ 整稿报废。
#: 洋子实测稿（S01–S10 全片）正文 ≈ 3 万字 ⇒ 这里给到 49152 才够写完。
S09_MAX_TOKENS = 49152


def _stage_max_tokens(stage) -> int:
    """该阶段的出网预算：带 `document` 交付稿 ⇒ 给足，否则维持默认 1024。"""
    schema = getattr(stage, "output_schema", None) or {}
    props = schema.get("properties") or {}
    if "document" in props:
        # S07 的交付稿 = 完整资产清单（角色/场景/道具/分镜四组，每条带
        # **完整独立**的图片提示词）+ 同样内容的 yoko-assets 块 ⇒
        # 体量是其它阶段交付稿的数倍（洋子实测 24 条提示词 ≈ 2 万字）。
        # 8192 会把响应截在半句 ⇒ JSON 解析失败 ⇒ 整稿报废。
        if getattr(stage, "stage_id", "") == "S07":
            return S07_MAX_TOKENS
        if getattr(stage, "stage_id", "") == "S09":
            return S09_MAX_TOKENS
        return DOCUMENT_STAGE_MAX_TOKENS
    return 1024

#: 每阶段的**条数上限**（防止响应被截断 —— 截断的 JSON 必然解析失败）。
#:
#: 2026-12-08 实测：S07 不限条数时模型列出 12 条资产候选，
#: 响应在第 57 行被**截断** ⇒ JSON 解析失败（两次重试同样截断）。
#: ���此按阶段的合理产出量设上限，并在 prompt 里显式告知模型。
_STAGE_ITEM_LIMITS = {
    # 洋子的实测稿是 24 条提示词（角色 6 条含状态 + 场景 4 + 道具 9 条含状态
    # + 分镜 5）。原先卡 6 条是因为**响应被截断**；现在预算给到 32768
    # （S07_MAX_TOKENS）⇒ 可以放开到与洋子同量级。
    "S07": ("entries", 24),
}

#: 每阶段的**补充要求**（写进 system prompt，紧跟字段清单之后）。
#:
#: == 为什么需要它 ==
#: `_schema_hint` **只展开 `required` 字段** ⇒ **可选**字段从不进提示词。
#: S05 的 `scenes[].dialogue`（结构化台词行）就是可选字段 ⇒ 模型从不知道它存在
#: ⇒ 产物里永远没有台词行 ⇒ 下游 S08 的表演设计**逐字引用不到台词**
#: （E9 的根因）。
#:
#: == 为什么用提示而不是把字段塞进 `required` ==
#: `required` 里的数组字段一旦缺失就判不合格 ⇒ **纯动作场次**（没有一句台词）
#: 会被卡死。提示的语气是「有台词就给台词行；没有就给空数组」⇒ 两种都合法。
_STAGE_EXTRA_RULES = {
    "S05": (
        "\n每个 scene 都要给 `dialogue` 数组：**逐句**列出这一场的台词，"
        "每项含 `line_id`（同一场次内唯一，如 `SH02-03`）、`character`（说话人）、"
        "`line`（台词原文）、`action`（这句台词伴随的可拍动作）。"
        "台词必须与 `action` 里写到的对白一致；纯动作场次就给空数组 `[]`。"
    ),
    "S08": (
        "\n**台词与场次必须逐字绑定 S05 剧本**（上游锁稿产物里的 `S05`）：\n"
        "① `scenes[]` 与 S05 剧本的 `scenes[]` **一一对应**（数量相同、顺序相同）；"
        "每条的 `scene_id` **逐字抄写** S05 同一场的 `scene_id`"
        "（**不要**用资产编号 `SC-…`/`PR-…`/`SB-…` 之类）。\n"
        "② 每一场的 `lines[]` 与 S05 同一场的 `dialogue[]` **一一对应**"
        "（行数相同、顺序相同）；每条的 `line_id` **逐字抄写** S05 的 `dialogue[].line_id`，"
        "`dialogue` **逐字抄写** S05 的 `dialogue[].line`。\n"
        "③ `natural_duration_sec` 按这句台词的字数估（不超过 6 秒）；"
        "超长台词才给 `split_hint`。\n"
        "④ S05 某场**没有** `dialogue` 时，该场 `lines` 给一行占位："
        "`line_id` 写 `NO-DIALOGUE-01`、`dialogue` 留空串、`natural_duration_sec` 给 1"
        "（`line_id` 不能为空串），**不得**编造台词。"
    ),
    "S07": (
        "\n**必须附一个机器可读资产块**，格式如下（放在 `document` 正文末尾）：\n"
        "```yoko-assets\n"
        "[{\"id\":\"char_amo\",\"label\":\"阿默·静默司机\",\"kind\":\"character\","
        "\"stateId\":\"default\",\"scenes\":[\"S1\",\"S2\"],"
        "\"descriptor\":\"该资产完整不变的身份/外貌描述\","
        "\"prompt\":\"该资产完整独立的图片生成提示词\"}]\n"
        "```\n"
        "① `kind` 只能是 `character`（角色）/ `scene`（场景）/ `prop`（道具）/ "
        "`shotFrame`（分镜图）；\n"
        "② 同一资产的不同状态**共用同一个 `id`**，用不同的 `stateId` 区分"
        "（如 `default` / `ring-lit` / `full` / `zeroed`）；\n"
        "③ `scenes` 是适用场次数组（如 `[\"S1\",\"S2\"]`），没有就写 `[]`；\n"
        "④ `prompt` 必须是**完整独立**的图片生成提示词（不是节选、不是文件路径），"
        "且与 `asset_manifest.entries[]` 里同一条资产的 `prompt` **逐字一致**；\n"
        "⑤ 块**只能有一个**。`asset_manifest.entries[]` 与这个块**逐条对应**"
        "（条数、顺序、`asset_id` 一致），`asset_manifest` 里另需给每条 "
        "`label`/`state_id`/`scenes`/`prompt`；\n"
        "⑥ 全部资产都是**提示词**：未生图、未采用、未锁定；\n"
        "⑦ **分镜图（起始帧 / 构图依据）必须写 `shotFrame`，不能写 `prop`** —— "
        "分镜图与道具是两类资产，写错会让清单把分镜图当道具，"
        "画布同步后镜头表与逐镜关联都认不出它；\n"
        "⑧ **清单顺序必须按「角色卡 → 场景图 → 道具 → 分镜图」排**（同一类别内保持你自己的先后）—— "
        "这张清单就是后面喂给视频模型的**参考图顺序**：09 提示词里的 `<Picture 1>` 指的就是清单里的**第一个角色卡**"
        "（身份参考），顺序错位会让模型把场景图当成人脸身份参考，成片人物与角色卡判若两人。"
    ),
    # —— S09 CINEDANCE（洋子工业级口径）——
    #
    # == 为什么要写这么长 ==
    # 我方 S09 此前只产出「镜头清单 + 正式视频提示词」，没有导演方案、场景空间图、
    # 生成单元、素材方式、连续性台账与时长复核，也没有三轮人工复核的提示。
    # 洋子的工业级 S09 交付稿是**八节结构** + **三轮复核**（镜头规划 → 生成单元 →
    # 模型专用提示词）。这段规则把八节结构、镜头清单的必填字段、对白安全预算与
    # 镜头语言纪律**写进提示词**——模型无从得知的东西，提示词不写就一定没有。
    "S09": (
        "\n**你写的是 S09 CINEDANCE 的完整交付稿，必须写满下面八节，一节都不能少**：\n"
        "① `一、时长复核`（04 预算 → 05 初估 → 09 逐镜终估）：逐场次三列对照 + 说明 + 合计 + 结论；\n"
        "② `二、导演方案`：总拍法、主机位、反应切镜、景别曲线、**固定镜头必须写明理由**、运镜纪律；\n"
        "③ `三、场景空间图`：空间锚点、座位分配、主轴线、世界光源、外部场景地标；\n"
        "④ `四、镜头清单`：逐镜表格（镜头 / 时长 / 景别·机位·运动 / 内容 / 首→尾状态）；\n"
        "⑤ `五、生成单元候选`：逐单元表格（单元 / 所含镜头 / 总时长 / 对白容量核对 / 组合理由）；\n"
        "⑥ `六、素材方式与参考图`：素材方式（人物剧情图 / 严格首帧 / 文字生成）+ 实际素材唯一职责；\n"
        "⑦ `七、连续性台账`：跨场状态主线表（道具 / 人物 / 天光），逐场对齐；\n"
        "⑧ `八、一致性核对与声明`：台词逐字核对、道具状态线、镜头语言变化检查、长时长理由、"
        "空间轴线、素材方式声明。\n"
        "每节都要有**实质内容**，不得只写标题、不得写「同上」「保持原样」。\n"
        "\n**镜头清单（`shots[]`）的必填字段**（洋子口径，缺项即不合格）：\n"
        "- `shot_id` / `ordinal` / `scene_id`（来源场次）/ `duration_sec`；\n"
        "- `shot_size`（景别）/ `camera_move`（运镜）/ `angle`（机位角度）/ `lens`（焦段）/ "
        "`lighting`（光线任务）/ `movement_reason`（**摄影机为什么动或为什么不动**）；\n"
        "- `purpose`（镜头目的与剪切原因）；\n"
        "- `world_position`（人物世界位置与视线）/ `action`（动作、表演节拍、道具状态）；\n"
        "- `dialogue`（本镜完整对白，逐字照录 S05 锁定台词；含 `speaker`/`line`/`chars`/"
        "`speech_sec`/`action_sec`/`reaction_sec`）；\n"
        "- `first_frame`（首帧硬描述）/ `last_frame`（尾帧硬描述）/ `continuity_risk`；\n"
        "- `long_shot_reason`（**10 秒以上的镜头必须写明长时长理由**）；\n"
        "- `continuity`（`axis` + `pose_relay`，跨镜连续性显式声明）；\n"
        "- `continuity_group`（连续表演组：同组且同场景的相邻镜头才可并进同一生成单元）。\n"
        "\n**中文对白安全预算**（洋子口径，必须遵守）：自然剧情语速按每秒 2.5–3.2 个有效汉字估算，"
        "且可用说话时间**必须先扣除**开场动作、必要停顿、听者反应与收尾动作。"
        "参考上限：5 秒约 10–14 字、8 秒约 18–24 字、10 秒约 24–30 字、15 秒约 36–42 字、"
        "30 秒约 72–84 字。**40 字对白分配到 10 秒以内默认判定失败**；容量不足时按语义拆段，"
        "**禁止加快语速硬塞**。\n"
        "\n**时长复核纪律**：场次内容需要更长而预算更短时，在第一节**报告冲突并说明**；"
        "**禁止自动加快语速**。内容只够更短时，**禁止凭空补空镜或新增动作**。\n"
        "\n**镜头语言纪律**：① 每次切镜必须提供新的叙事信息、表演信息、空间信息或剪辑功能，"
        "不得机械「一句台词一个镜头」；② **连续 3 镜同时出现相同景别、相同角度和固定机位时，"
        "必须在第二节或第八节报告重复风险**；③ 运镜必须写清起点、终点、跟随目标和停止原因，"
        "只写「推拉摇移、电影感运镜」判为不可执行；④ 固定镜头用于压迫、尴尬、等待、观察或"
        "表演完整性时可以保留，但**必须写明静态理由**；⑤ 一场戏应形成可读的镜头变化曲线。\n"
        "\n**生成单元编组**（第五节呈现）：逐镜生成保持**一镜一单元为底线**；"
        "连续段落仅在**同场景 + 连续时间 + 连续表演**（同 `scene_id` 且同 `continuity_group`）"
        "时合并；**30 秒是单次任务上限，不是必须用满的目标**；"
        "单元总和必须覆盖场次，不重叠不遗漏；每单元必须写**组合理由**与**对白容量核对**。\n"
        "\n**素材方式**（第六节）：没有已采用图片时，只能用「文字生成」，并明确标注"
        "「**视觉未验证**」；**不得虚构已上传图像、已读图验轴线或人脸已锁定**。"
        "有图时每张素材只承担**一个**明确职责（身份 / 服装 / 场景 / 构图 / 动作 / 声音 / 风格）。\n"
        "\n**台词纪律**：所有台词、VO、OS、字幕层逐字照录 S05 锁定稿，"
        "**一个字都不许改写、压缩、补充或翻译**；音效不记作对白。\n"
        "\n**除了 `document` 与 `shots[]`，还要给出下面这些顶层 JSON 字段**"
        "（**可选字段从不出现在字段清单里**，所以这里逐个点名；没有内容的给空对象 `{}`）：\n"
        "- `target_model_id`：`\"seedance-2.5\"` / `\"seedance-2.0\"` / `\"minimax-h3\"` 三选一；\n"
        "- `timing_audit`：`{\"rows\":[{\"scene_id\",\"budget_sec\",\"initial_sec\",\"final_sec\",\"note\"}],"
        "\"total_budget_sec\",\"total_initial_sec\",\"total_final_sec\"}`"
        "（上游没有的列给 `null`，**不要编造**）；\n"
        "- `director_plan`：`{\"overall_approach\",\"main_camera\",\"reaction_coverage\","
        "\"shot_size_curve\",\"fixed_shot_reasons\":[],\"camera_discipline\"}`；\n"
        "- `scene_space_map`：`{\"anchors\":[],\"seating\":[],\"axis\",\"light_sources\":[],\"exteriors\":[]}`；\n"
        "- `reference_map`：`{\"mode\",\"assets\":[{\"asset_id\",\"type\",\"sole_duty\",\"must_keep\","
        "\"must_not_affect\"}],\"visual_verified\",\"note\"}`；\n"
        "- `continuity_ledger`：`{\"rows\":[{\"scene_id\",\"states\":{},\"note\"}]}`；\n"
        "- `consistency_check`：`{\"dialogue_verbatim\",\"prop_state_aligned\",\"shot_language_check\","
        "\"long_shot_reasons\":[],\"axis_check\",\"material_mode_declared\",\"statement\"}`。\n"
        "这些字段是交付稿对应章节的**结构化摘要**（供页面逐节复核），"
        "与 `document` 的章节内容**一致**，不要写两套不同的东西。\n"
        "\n**三轮复核**：本稿覆盖**第 1 轮「镜头规划」+ 第 2 轮「生成单元」候选**。\n"
        "**本轮不要写正式视频提示词** —— `shots[].video_prompt` 留空串 `""`，"
        "正式提示词是**第 3 轮「模型专用提示词」**按所选模型格式编译的结果；"
        "本轮把该镜的**内容**写进 `shots[]` 的结构化字段"
        "（`shot_size`/`camera_move`/`angle`/`lens`/`lighting`/`movement_reason`/"
        "`purpose`/`world_position`/`action`/`dialogue`/`first_frame`/`last_frame`）"
        "与交付稿第四节即可。\n"
        "目标模型 `target_model_id` 取 `seedance-2.5` / `seedance-2.0` / `minimax-h3` 之一"
        "（洋子口径：存稳定模型 ID，不存字母）；生成单元按该模型的上限编组。\n"
        "\n**体量纪律**：交付稿正文用表格写「镜头清单」与「生成单元候选」，"
        "**不要**把逐镜的全部字段在 `document` 里再抄一遍（会重复且撑爆响应）；"
        "`shots[]` 是逐镜明细的唯一出处。"
    ),
}


def build_stage_prompt(stage_id: str, payload_in: dict, context: dict) -> tuple[str, str]:
    """装配某阶段的 (system, user) 提示词。

    **system** 里写死「输出严格 JSON + 字段清单 + 条数上限」；
    **user** 里给：上游锁稿产物摘要 + 阶段约束 + 一句话 brief。
    """
    stage = stages.load_stage(stage_id)
    limit_note = ""
    if stage_id in _STAGE_ITEM_LIMITS:
        key, max_items = _STAGE_ITEM_LIMITS[stage_id]
        limit_note = ("\n`%s` 最多 %d 项（超出部分**不要**输出）——"
                      "列表过长会导致响应被截断、结构不合法。" % (key, max_items))
    # S09 的**时长复核依据**（洋子口径：04 预算 → 05 初估 → 09 逐镜终估）。
    #
    # == 为什么必须把原始数据给模型 ==
    # 复核表的前两列是**算术**（04 的分场预算、05 的台词自然时长合计）。
    # 模型看不到这些数就只会写 null（「上游未提供」）⇒ 第一节变成空表，
    # 而这恰恰是「产出太机械」的来源之一。
    if stage_id == "S09":
        basis = context.get("scene_timing_basis") or []
        if basis:
            table = ["", "S09 时长复核依据（**逐场次对应，务必填进第一节的三列表格**）："]
            for row in basis:
                budget = row.get("budget_sec")
                initial = row.get("initial_sec")
                table.append(
                    "- 场次 %s ｜ 04 分场预算 %s ｜ 05 台词自然时长合计 %s"
                    % (row.get("scene_id") or "",
                       ("%.1f 秒" % budget) if isinstance(budget, (int, float)) else "未提供",
                       ("%.1f 秒" % initial) if isinstance(initial, (int, float)) else "未提供"))
            table.append(
                "第一节「时长复核」的三列按这张依据填；"
                "**09 逐镜终估**由你按本稿镜头逐镜累加得出；"
                "差异要在「说明」列写清楚，**不要**擅自改上游时长。")
            limit_note += "\n".join(table)

    # S09 的**已采用图像资产与逐镜分镜图**（洋子口径：镜头清单写「使用的 07 Lira
    # 资产与版本」「素材方式及真实职责；使用图片时写实际 ID」）。
    # == 为什么必须给模型这些事实 ==
    # 此前提示词只说「没有已采用图片时用文字生成」，却**没告诉模型实际有哪些图**，
    # 模型只能写「本轮没有实际采用图片」⇒ 交付稿第六节与真实资产矛盾。
    if stage_id == "S09":
        adopted = context.get("adopted_assets") or []
        if adopted:
            table = ["", "已采用的图像资产（**真实事实**，第六节与逐镜都必须按这张表写）："]
            for asset in adopted:
                if not isinstance(asset, dict):
                    continue
                scenes = "、".join(str(s) for s in (asset.get("scenes") or [])) or "全剧"
                table.append(
                    "- 资产 ID `%s` ｜ 类别 %s ｜ 名称 %s ｜ 适用场次 %s ｜ 唯一职责 %s ｜ 图片%s"
                    % (asset.get("asset_id") or "",
                       asset.get("category") or "",
                       asset.get("label") or "",
                       scenes,
                       asset.get("role") or "参考素材",
                       "已存在" if asset.get("has_image") else "缺失（不可喂图）"))
            table.append(
                "第六节「素材方式与参考图」必须**如实写这些资产**："
 "有已采用的**角色参考图**时素材方式是「人物／剧情图参考」；"
 "**分镜图**（资产 ID 以 `SB-` 开头、类别 storyboard/shotFrame）只承担"
 "「分镜构图依据」这一个职责，**不得**写成严格首帧、也不得说本轮没有图片；"
 "逐镜要在 `shots[]` 的 `references` 里写清本镜用到的资产 ID 与职责"
 "（平台会按场次替你回填，但正文第四节也要写明每镜的分镜图）。")
            limit_note += "\n".join(table)

    # S08 的**单句台词时长上限**：校验层按 `max_line_duration_sec` 判定超长台词
    # 必须给 `split_hint`，但这个上限此前**从没进过提示词** ⇒ 模型无从得知，
    # 只能被判不合格后重试。把它写进 system，让模型一次做对。
    if stage_id == "S08":
        max_line = context.get("max_line_duration_sec")
        if isinstance(max_line, (int, float)) and not isinstance(max_line, bool):
            limit_note += (
                "\n单句台词的自然时长**不得超过 %s 秒**；超过时该行必须给 "
                "`split_hint`（写明怎么拆句或拆镜），否则判不合格。" % max_line)
        # 台词引用表（2.3）：把 S05 的台词行摊平，**一行一个待引用元素**。
        rows = context.get("s05_dialogue_rows") or []
        if rows:
            table = ["", "S05 剧本台词引用表（**逐行照抄**，不要改写、不要合并、不要新增）："]
            for scene_id, line_id, character, line in rows:
                table.append(
                    "- scene_id `%s` ｜ line_id `%s` ｜ 说话人 %s ｜ 台词原文「%s」"
                    % (scene_id, line_id, character, line))
            table.append(
                "S08 的 `scenes[]` 与 `lines[]` **必须**与上表一一对应："
                "`scenes[].scene_id` **只抄**反引号里的 scene_id 值（如 `S05-01`，"
                "**不要**带上「scene_id」这几个字），"
                "`lines[].line_id` **只抄**反引号里的 line_id 值，"
                "`lines[].dialogue` **一字不改**照抄「台词原文」列。")
            limit_note += "\n".join(table)
    system = (
        "%s\n\n"
        "严格输出一个 JSON 对象，**不要**任何解释、前后缀、Markdown 标题或代码围栏。\n"
        "JSON 必须包含下列字段（缺失即判不合格）：\n%s%s%s\n"
        "所有描述性字段必须**具体可拍/可画**：写「深灰立领风衣、右手虎口有旧疤」而不是「很帅」；"
        "写「走廊尽头的应急灯忽明忽暗」而不是「氛围紧张」。\n"
        "不得编造输入中没有的事实；输入未提供的信息就留空字符串或空数组，不要臆造。"
        % (
            _STAGE_ROLE.get(stage_id, "你是中文短剧创作助手。"),
            _schema_hint(stage.output_schema),
            limit_note,
            _STAGE_EXTRA_RULES.get(stage_id, ""),
        )
    )
    # **P3：协作档位行为段**（让档位真正随动）。
    # ⚠️ **只在项目显式切过档位时注入** —— 没切过时 `cooperation_mode` 为空串，
    # 提示词**逐字不变**（D1：缺省档位行为逐字不变 ⇒ 既有产物与回归不受影响）。
    cooperation_mode = str(context.get("cooperation_mode") or "").strip()
    if cooperation_mode:
        system += "\n\n" + collab.behavior_block(cooperation_mode)
    # P5-03 / C6：**作者已勾选**的参考方法才进入上下文，并**披露来源**。
    # 未勾选 ⇒ 平台侧没有任何读取路径 ⇒ 零上下文（不是「靠约定不读」，是**读不到**）。
    knowledge_block = _knowledge_block(context.get("knowledge_picks"), stage_id)
    # P5-01 / T-11：**逐阶段勾选**的技能方法进入本阶段上下文（未勾选 ⇒ 空串 ⇒ 提示词逐字不变）。
    from . import skill_catalog
    skill_block = skill_catalog.skill_block(context.get("skill_selection"), stage_id)
    imported_block = _imported_material_block(context.get("imported_materials"))
    # **批次 B**：作者在**对齐轮**里拍板的关键决定 ⇒ 出稿轮必须遵守。
    # ⚠️ 没拍板 ⇒ 空串 ⇒ 提示词逐字不变（既有产物与回归不受影响）。
    decision_block = _decision_block(context.get("session"))
    # **本次修改的当前稿**：只有带修改指令时才进提示词（不影响「重新出稿」的旧行为）。
    # S01 只有草稿、尚未锁稿时也能改 —— 不能再报 `brief_missing`。
    current_draft_block = _current_draft_block(
        context.get("current_draft")) if str(context.get("instruction") or "").strip() else ""
    user = (
        "以下是本阶段的**唯一事实来源**。请据此产出 %s（%s）的 JSON 产物。\n"
        "上游锁稿产物（content_hash 为证据锚点，正文才是可用信息）：\n"
        "%s\n"
        "%s"
        "%s"
        "本阶段约束（已保存才生效）：\n%s\n"
        "%s"
        "%s"
        "%s"
        "%s"
        "一句话创意：\n%s\n"
        % (
            stage_id,
            stage.core_output,
            json.dumps(payload_in, ensure_ascii=False, indent=2),
            imported_block,
            current_draft_block,
            json.dumps(context.get("constraints") or {}, ensure_ascii=False, indent=2),
            _instruction_block(context.get("instruction"), stage_id),
            knowledge_block,
            skill_block,
            decision_block,
            context.get("brief") or "",
        )
    )
    return system, user


def _current_draft_block(draft: dict | None) -> str:
    """把**当前稿（含未锁草稿）**拼成一段：让模型知道「在这份稿上改什么」。

    == 措辞为什么这样写（2026-12-16 实测）==
    旧措辞是「除修改指令明确要求的内容外，其余字段与设定必须保持不变」。
    配上作者常用的「请只修改 S01，其他内容保持不变」，模型会**逐字回抄当前稿**
    （真实出网 A/B 实测：旧措辞输出与当前稿 6/6 字段逐字相同）。
    原因：那句把「保持不变」的范围从**未点名的字段**扩大到了**全部字段**。

    现在的写法对齐洋子 `ai-film-router/references/revision-impact.md`：
    * 「**改一句，查哪些地方**」—— 只保留作者**点名**要保留的部分；
    * 未点名具体改动点时 ⇒ 交**完整新版**（不是只给一句补丁），且**不得原样回抄**；
    * 旧稿保留（我们用 Artifact 版本链，不覆盖原件）。
    """
    if not isinstance(draft, dict):
        return ""
    payload = draft.get("payload")
    if not isinstance(payload, dict) or not payload:
        return ""
    return (
        "本阶段当前稿（**改稿的版本基线**；含未锁草稿；旧稿保留、不覆盖）：\n"
        "artifact_id=%s · revision=%s · content_hash=%s\n"
        "%s\n"
        "以上是当前稿。请按本阶段方法论产出**完整新版**（不是只给一句补丁，"
        "也不要只输出差异）：\n"
        "- 作者若**点名**了要改的点或要保留的部分 ⇒ 按点修改，点名保留的部分逐字不动；\n"
        "- 作者若**只说「修改本阶段」而未点名具体改动点** ⇒ 按方法论**重新打磨**本阶段"
        "（该改的改、该补的补），**不得原样回抄当前稿**；\n"
        "- 未点名的设定默认沿用当前稿，但**不得**因此把整篇照抄回来；\n"
        "- 只输出完整 JSON。\n\n"
        % (draft.get("artifact_id"), draft.get("revision"), draft.get("content_hash"),
           json.dumps(payload, ensure_ascii=False, indent=2))
    )


def _decision_block(session: dict | None) -> str:
    """把作者已拍板的**关键决定**拼成一段（对齐轮 → 出稿轮的交接）。

    ⚠️ 没有拍板记录 ⇒ 返回空串（提示词逐字不变）。
    """
    if not isinstance(session, dict):
        return ""
    decision = str(session.get("decision_summary") or "").strip()
    if not decision:
        return ""
    return ("作者已拍板的关键决定（**必须遵守**；如与你的默认写法冲突，以作者的决定为准）：\n%s\n\n"
            % decision)


def _methodology_block(stage_id: str, context: dict) -> tuple[str, str, str]:
    """装配并渲染本阶段的方法论（洋子 SKILL.md 资源）。

    返回 `(渲染块, 版本, bundle_sha256)`；方法论开关关闭时返回空串。

    ⚠️ **装配失败即失败**（fail-closed）：方法论被改动、资源缺失、超限 ——
    都不能「悄悄退回填表模式」（那正是本次要修的「死板」）。
    """
    if not METHODOLOGY_ENABLED:
        return "", "", ""
    from . import methodology as method_mod

    positioning = str(context.get("positioning") or "").strip().upper()
    try:
        bundle = method_mod.assemble(stage_id, positioning=positioning)
    except method_mod.MethodologyError as exc:
        raise StageGenerationError(
            "methodology_unavailable",
            "阶段 %s 方法论装配失败（%s）：%s"
            % (stage_id, exc.reason_code, exc.reason_text)) from exc

    heading = "【本阶段专业方法论】\n"
    if positioning:
        labels = method_mod.positioning_labels()
        heading += ("作品定位：%s（%s）——本阶段的写法按此定位执行。\n"
                    % (positioning, labels.get(positioning, "")))
    heading += ("以下方法论来自项目内置的《AI STUDIO 洋子》九阶段技能包（授权移植，"
                "版本 %s），是本阶段的**专业执行标准**：\n" % bundle.version)
    return heading + bundle.text, bundle.version, bundle.bundle_sha256


def build_stage_prompt_with_method(stage_id: str, payload_in: dict,
                                   context: dict) -> tuple[str, str, str, str]:
    """在既有 `build_stage_prompt` 之上**前置**方法论。

    返回 `(system, user, methodology_version, bundle_sha256)`。

    == 为什么方法论进 system 而不是 user ==
    方法论是**角色与工作方式**（怎么想、怎么写、什么不能做），
    放 system 段才是「角色设定」；user 段只应放**事实**（上游产物、约束、创意）。
    """
    system, user = build_stage_prompt(stage_id, payload_in, context)
    block, version, digest = _methodology_block(stage_id, context)
    if block:
        system = system + "\n\n" + block
    return system, user, version, digest


def build_clarify_prompt(stage_id: str, payload_in: dict, context: dict) -> tuple[str, str, str, str]:
    """装配**对齐轮**提示词（自由文本；不是 JSON）。

    == 与出稿轮的根本区别 ==
    * 出稿轮：system 里写死「严格输出一个 JSON 对象，不要任何解释」⇒ 模型只能填表；
    * 对齐轮：**不要求 JSON**，明确要求「像编剧那样先讲判断，再给候选，再讲下一步」，
      并明确「**主角的外在目标归作者**」⇒ 模型会列候选 + 给推荐理由。

    这正是洋子 `film-synopsis/references/source.md` 里
    「第一步：定位未明确时发送主菜单并停止」与
    「不许替用户定主角的外在目标——那是作者的，你只能列可能让他选」的落地。

    返回 `(system, user, methodology_version, bundle_sha256)`。
    """
    from . import methodology as method_mod

    stage = stages.load_stage(stage_id)
    positioning = str(context.get("positioning") or "").strip().upper()
    labels = method_mod.positioning_labels()

    system_parts = [
        "你是一位资深中文影视编剧，正在与作者就**%s %s**这一步做创作对齐。"
        % (stage_id, stage.name),
        "",
        "## 合作方式",
        "本轮是**对齐**，不是出稿：你要先讲清你的判断，再给作者可选项，最后说明下一步。",
        "写作要求：",
        "1. **先给判断**：这个题材/上游材料最值得抓住的是什么，一两段话讲透，不要空泛夸奖。",
        "2. **给候选**：给出 2–3 个**彼此不同**的方案（例如不同主角目标、不同讲法、不同结构取向），"
        "每个都要写清「是什么 + 为什么成立」，不要只写标题。",
        "3. **给推荐**：明确说出你推荐哪一个、**为什么**（用具体理由，不要说「更保险」这类空话），"
        "并说明推荐它的代价或风险。",
        "4. **说明下一步**：作者拍板后你会做什么，需要作者提供什么。",
        "",
        "## 硬约束",
        "- **主角的外在目标归作者**：不得替作者强行设定主角的外部目标；"
        "如果材料里主角目标不明确，**先列候选供作者选择**，不要自己拍板。",
        "- 不要输出 JSON、不要输出代码围栏、不要写「以下是 JSON」这类前言。",
        "- 不要替作者拍板「作品定位」「是否跳过阶段」这类流程决定。",
        "- 不要编造材料里没有的事实；不确定的如实标「暂定」或直接问作者。",
        "- 本轮**不要**输出完整成品稿；等作者选定方向后再出正式稿。",
    ]
    if positioning:
        system_parts.insert(2, "作品定位：%s（%s）。" % (positioning, labels.get(positioning, "")))
    system = "\n".join(system_parts)

    user_parts = [
        "以下是本阶段的**唯一事实来源**：",
        "上游锁稿产物（content_hash 为证据锚点，正文才是可用信息）：",
        json.dumps(payload_in, ensure_ascii=False, indent=2),
        "",
        "本阶段目标产出：%s" % stage.core_output,
    ]
    session = context.get("session") or {}
    if session:
        decision = str(session.get("decision_summary") or "").strip()
        history = session.get("history") or []
        if decision:
            user_parts += ["", "作者已拍板的关键决定（**必须遵守**）：", decision]
        if history:
            user_parts += ["", "此前与作者的讨论（供你延续，不要重复已解决的问题）："]
            for item in history[-6:]:
                who = "作者" if item.get("role") == "user" else "你"
                user_parts.append("- %s：%s" % (who, str(item.get("text") or "")))
    if context.get("constraints"):
        user_parts += ["", "本阶段约束（已保存才生效）：",
                       json.dumps(context.get("constraints") or {}, ensure_ascii=False, indent=2)]
    instruction = str(context.get("instruction") or "").strip()
    if instruction:
        user_parts += ["", "作者本轮的补充说明：", instruction]
    user_parts += ["", "一句话创意：", str(context.get("brief") or "")]

    block, version, digest = _methodology_block(stage_id, context)
    if block:
        system = system + "\n\n" + block
    return system, "\n".join(user_parts), version, digest


#: 导入正文在提示词里的**单条上限**（超过则**如实标注截断**，不静默丢内容）。
IMPORTED_TEXT_MAX_CHARS = 20000


def _imported_material_block(materials: dict | None) -> str:
    """把「作者导入的原始材料」拼成一段（A1 / A10）。

    ⚠️ 为什么单列一段而不混进「上游锁稿产物」：导入材料**没有锁**
    （F5-12：导入 ≠ 采用），锁稿链那一段的内容只来自**当前有效锁**；
    把它混进去等于给导入材料伪造绿勾 ⇒ 纪律上不允许。

    **按导入批次呈现**（同一份原文只出现一次）；每批标注它代替了哪些阶段。
    """
    if not materials:
        return ""
    parts = [
        "",
        "作者导入的原始材料（**作者提供的既有内容**，不是 AI 生成的产物）：",
    ]
    for batch_id in sorted(materials):
        item = materials[batch_id] or {}
        text = str(item.get("text") or "")
        shown = text[:IMPORTED_TEXT_MAX_CHARS]
        stages = "、".join(item.get("stages") or []) or "（未标注）"
        parts.append("")
        parts.append("── 导入批次 %s（状态：导入代替 BYPASSED_IMPORT；代替阶段：%s；来源：%s，sha256=%s）──"
                     % (batch_id, stages,
                        item.get("source_path") or "（未标注路径）",
                        (item.get("content_hash") or "")[:12]))
        if len(text) > IMPORTED_TEXT_MAX_CHARS:
            parts.append("（原文共 %d 字，此处只展示前 %d 字 ⇒ **尾部被截断**，"
                         "需要尾部内容时请要求作者补齐）"
                         % (len(text), IMPORTED_TEXT_MAX_CHARS))
        parts.append(shown)
    parts.append("")
    parts.append("以上导入原文是**作者提供的既有内容**：本阶段须以其为事实来源，"
                 "**不得改写、不得删改、不得润色**；若原文本身有需要修订的地方，"
                 "在产物里如实标注待确认，不要擅自改写。")
    return "\n".join(parts) + "\n"

def _knowledge_block(picks: list, stage_id: str) -> str:
    """把作者已勾选的参考方法拼成一段（**含出网/来源披露**）。

    只按 **id** 解析内容 —— 项目里存的是 id 而不是自由文本 ⇒
    Agent 无法通过写入任意文本来往 prompt 里塞指令。
    """
    ids = [item for item in (picks or []) if isinstance(item, str) and item.strip()]
    if not ids:
        return ""
    resolved = knowledge_mod.resolve_picks(ids, stage_id)
    if not resolved:
        return ""
    lines = [
        "作者已确认的参考方法（**只借方法，不作事实依据**；来源已披露）：",
    ]
    for item in resolved:
        lines.append("- 【%s｜%s】\n%s" % (item["title"], item["source"], item["text"]))
    lines.append(
        "以上仅为方法参考；本阶段的产物仍必须以上游锁稿产物与本步需求为准。\n"
    )
    return "\n".join(lines) + "\n"


#: 本阶段修改指令的长度上限（超过即拒绝，**不**截断后当完整指令用）。
MAX_INSTRUCTION_CHARS = 2000


def _instruction_block(instruction: str | None, stage_id: str) -> str:
    """把**本阶段修改指令**单独成段（与「一句话创意」严格分开）。

    == 为什么必须分开 ==
    `brief` 在提示词里**恒以「一句话创意」出现**，且只进 S01 的 `required_inputs`；
    S02+ 的事实来源是**上游锁稿正文**。把改稿指令塞进 `brief` ⇒ 模型会当成
    新创意 ⇒ **改稿回路不生效**（Phase 1 方案 §1 C1）。

    == 措辞上的三条硬约束 ==
    ① 只针对本阶段；② 必须照办；③ 不得改动上游已锁内容
    （改上游会触发 `propagate_stale`，把下游全部标脏）。
    """
    text = (instruction or "").strip()
    if not text:
        return ""
    return (
        "本阶段修改指令（**人工给出，必须照办**）：\n"
        "%s\n"
        "※ 只针对**当前阶段**（%s）；**不得**重述、覆盖或推翻上游已锁内容。\n\n"
        % (text, stage_id)
    )


# ---------------------------------------------------------------------------
# LLM 调用与解析
# ---------------------------------------------------------------------------

def _dump_raw(stage_id: str, attempt: int, text: str) -> None:
    """把出网原始文本落盘（**仅诊断用**；不含任何密钥 —— 请求体不在这里）。

    落盘路径：`output/tmp/p3_06_raw_<stage>_<attempt>.txt`（仓库根的 output/tmp）。
    """
    try:
        root = Path(__file__).resolve().parents[3]
        out_dir = root / "output" / "tmp"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / ("p3_06_raw_%s_%d.txt" % (stage_id, attempt))).write_text(
            text or "", encoding="utf-8")
    except Exception:  # noqa: BLE001 —— 诊断落盘失败不得影响主流程
        pass


def _repair_json_text(raw: str) -> str:
    """修常见的 LLM JSON 小毛病（**只修格式，不改内容**）。

    ① 尾随逗号（`{"a":1,}` → `{"a":1}`）；
    ② 输出被截断 ⇒ **补齐未闭合的括号/引号**（截断时模型已给出前半段，
       补齐后可解析；若补齐后仍缺必填字段，仍会被契约校验拦下）。

    ⚠️ **不做**「中文引号 → 英文引号」的替换：**JSON 字符串内容里的中文引号
    （“”“）是完全合法的**，替换成英文双引号反而会破坏结构
    （2026-12-08 实测踩过：S06 报告正文含中文引号，替换后必炸）。
    只有当模型把中文引号当作 **JSON 定界符**时才另行处理。
    """
    text = raw
    # 尾随逗号（对象/数组末尾）
    text = re.sub(r",\s*([}\]])", r"\1", text)
    # 截断补齐
    stack: list[str] = []
    in_string = False
    escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack:
            stack.pop()
    if in_string:
        # 字符串在截断处中断：闭合它，并去掉可能悬空的半个键名
        text = text.rstrip()
        if text.endswith(":"):
            text = text[:-1]
        text += '"'
    for closer in reversed(stack):
        text += closer
    # 截断可能落在「键: 值」之后 ⇒ 补逗号，避免 "Expecting ',' delimiter"
    text = re.sub(r'"\s*[,]?\s*$', lambda m: m.group(0) if m.group(0).endswith(",") else m.group(0) + ",", text)
    return text


def _replace_cn_delimiters(raw: str) -> str:
    """**仅当**模型把中文引号当作 JSON **定界符**时，才替换它们。

    判据：剥掉围栏后，文本**不是**以 `{` 或 `[` 开头（说明定界符被换成了中文引号）。
    字符串**内容里**的中文引号不动 —— 那是合法的 Unicode 内容。
    """
    stripped = raw.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return raw
    return (raw.replace("“", '"').replace("”", '"')
               .replace("‘", "'").replace("’", "'"))


def _extract_json(text: str) -> dict:
    """从模型输出里取出 JSON 对象（容忍 ```json 围栏、前后缀与常见小毛病）。"""
    if not isinstance(text, str) or not text.strip():
        raise GenerationError("llm_empty_output", "模型返回空内容")
    raw = text.strip()
    # ⚠️ 围栏选取（2026-12-17 修正）：**要能覆盖「JSON 里含 markdown 围栏」**
    #    的情况 —— S07 的 `document` 内嵌 ```yoko-assets ``` 块（里面也是 JSON
    #    数组），旧写法抓**第一个**围栏 ⇒ 抓到资产块 ⇒ 外层 JSON 被丢掉
    #    （实测报 `llm_json_parse_error: line 1 column 2`）。
    #
    #    口径：**只采用「整体能解析成 JSON 对象」的围栏**；
    #    数组（yoko-assets 块）不算 —— 它不是本层要的那个对象。
    #    都不合格时保留原文，走下面的「首个 `{` … 末个 `}`」路径。
    for fence in re.finditer(r"```(?:json)?\s*(.+?)\s*```", raw, re.S):
        content = fence.group(1).strip()
        if "{" not in content:
            continue
        try:
            parsed = json.loads(content)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0:
        raise GenerationError("llm_not_json", "模型输出里找不到 JSON 对象")
    candidate = raw[start:end + 1] if end > start else raw[start:]
    attempts = [
        candidate,                    # ① 原样
        _repair_json_text(candidate),  # ② 尾随逗号 + 截断补齐
        _repair_json_text(_replace_cn_delimiters(candidate)),  # ③ 中文引号当定界符
    ]
    last = ValueError("json 解析失败")
    for attempt_text in attempts:
        try:
            parsed = json.loads(attempt_text)
        except ValueError as exc:
            last = exc
            continue
        if not isinstance(parsed, dict):
            raise GenerationError("llm_not_json_object", "模型输出的 JSON 顶层不是对象")
        return parsed
    # ④ **前缀解析**（2026-12-16）：只取**第一个完整** JSON 对象，忽略其后缀。
    #    模型常在 JSON 之后追加说明文字或 ```markdown 围栏 ⇒ 整体 `json.loads` 会失败
    #    （"Extra data"），但第一个对象本身是好的。
    try:
        parsed, _ = json.JSONDecoder().raw_decode(candidate)
    except ValueError as exc:
        last = exc
        parsed = None
    if isinstance(parsed, dict):
        return parsed
    raise GenerationError("llm_json_parse_error", str(last))


# ---------------------------------------------------------------------------
# 归一化（**确定性推导**，不是臆造）
# ---------------------------------------------------------------------------

def _object_to_text(obj: dict) -> str:
    """把对象压成一句可读文本（**只重排内容，不新增事实**）。

    取值优先级：description → text → name → rule_id → level_id；
    其余子字段（visible_details / evidence / limitations 等）按 `键: 值` 追加。
    """
    if not isinstance(obj, dict):
        return str(obj)
    parts: list[str] = []
    for key in ("description", "text", "name", "rule_id", "level_id", "title"):
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
            break
    if not parts:
        parts.append(str(obj.get("id") or ""))
    for key in ("visible_details", "visible_signs", "evidence", "limitations", "notes"):
        val = obj.get(key)
        if isinstance(val, list) and val:
            parts.append("；".join(str(v).strip() for v in val if str(v).strip()))
        elif isinstance(val, str) and val.strip():
            parts.append(val.strip())
    return "；".join(p for p in parts if p).strip()


def _as_string_list(value) -> list:
    """把「字符串数组 / 对象数组」统一成字符串数组（内容不丢）。"""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, str):
            if item.strip():
                out.append(item.strip())
        elif isinstance(item, dict):
            text = _object_to_text(item)
            if text:
                out.append(text)
        elif item is not None:
            out.append(str(item))
    return out


#: S07 的三个受控枚举 —— 模型给错时按**别名表**归一（不是臆造新值）。
_S07_CATEGORY_ALIASES = {
    "character": "character", "role": "character", "主角": "character",
    "角色": "character", "人物": "character",
    "scene": "scene", "setting": "scene", "场景": "scene", "环境": "scene",
    "prop": "prop", "道具": "prop",
    "storyboard": "storyboard", "shot": "storyboard", "分镜": "storyboard",
}
_S07_ORIGIN_ALIASES = {
    "system_auto": "SYSTEM_AUTO", "auto": "SYSTEM_AUTO", "系统自动": "SYSTEM_AUTO",
    "user_import": "user_import", "import": "user_import", "导入": "user_import",
    "generated": "generated", "生成": "generated",
}
_S07_CATEGORIES = ("character", "scene", "prop", "storyboard")


def _normalize(stage_id: str, payload: dict, context: dict) -> dict:
    """把模型产物归一到契约要求的形态。

    **只做三类事**（都不是臆造）：
    ① **纯结构转换**：对象数组 → 字符串数组、字符串 → 单元素数组、
       缺失的必填容器 → 空结构；
    ② **契约明确的推导**：秒数预算、台词自然时长、镜头序号 —— 这些数字
       由**输入事实**（路线目标时长、分场预算、台词字数）算出，
       模型给了就以模型为准；
    ③ **受控枚举的别名归一**：模型给的中文/别名 → 契约词表里的值。

    **不猜字段名**：模型用了契约里没有的键 ⇒ 校验失败（fail-closed），
    不"贴标签"绕过。
    """
    out = dict(payload or {})

    if stage_id == "S01":
        want = context.get("route_target_duration_sec")
        if isinstance(want, int) and want > 0:
            out["duration_sec"] = want

    elif stage_id == "S02":
        chars = out.get("characters")
        if isinstance(chars, dict):
            out["characters"] = [chars]
        elif isinstance(chars, str) and chars.strip():
            out["characters"] = [{"name": chars.strip()}]

    elif stage_id == "S03":
        # schema：space_rules / power_levels 是 **string 数组**；era_style 是 string
        for key in ("space_rules", "power_levels"):
            if key in out:
                out[key] = _as_string_list(out[key])
        era = out.get("era_style")
        if isinstance(era, dict):
            out["era_style"] = _object_to_text(era)
        elif isinstance(era, list):
            out["era_style"] = "；".join(_as_string_list(era))

    elif stage_id == "S04":
        scenes = out.get("scenes")
        if isinstance(scenes, list) and scenes:
            want = context.get("route_target_duration_sec")
            total = 0.0
            for sc in scenes:
                if isinstance(sc, dict):
                    b = sc.get("duration_budget_sec")
                    if isinstance(b, (int, float)) and not isinstance(b, bool):
                        total += float(b)
            if isinstance(want, (int, float)) and want > 0 and abs(total - float(want)) > 1e-6:
                # 按各场原比例缩放到路线目标总时长（确定性；最后一场吃掉舍入差）
                if total > 0:
                    scaled = [round(float(want) * (float(sc.get("duration_budget_sec") or 0) / total), 3)
                              for sc in scenes if isinstance(sc, dict)]
                else:
                    each = round(float(want) / len(scenes), 3)
                    scaled = [each] * len(scenes)
                drift = round(float(want) - sum(scaled), 3)
                if scaled:
                    scaled[-1] = round(scaled[-1] + drift, 3)
                idx = 0
                for sc in scenes:
                    if not isinstance(sc, dict):
                        continue
                    sc["duration_budget_sec"] = scaled[idx]
                    idx += 1
            for sc in scenes:
                if isinstance(sc, dict) and "characters" in sc:
                    sc["characters"] = _as_string_list(sc["characters"])

    elif stage_id == "S05":
        scenes = out.get("scenes")
        if isinstance(scenes, list):
            for si, sc in enumerate(scenes):
                if not isinstance(sc, dict):
                    continue
                lines = sc.get("dialogue")
                if isinstance(lines, str):
                    sc["dialogue"] = [{"character": sc.get("character") or "角色", "line": lines}]
                elif isinstance(lines, list):
                    fixed = []
                    for j, ln in enumerate(lines):
                        if isinstance(ln, str):
                            ln = {"character": sc.get("character") or "角色", "line": ln}
                        if isinstance(ln, dict):
                            if not str(ln.get("line") or "").strip():
                                for alt in ("text", "content", "dialogue"):
                                    if isinstance(ln.get(alt), str) and ln[alt].strip():
                                        ln["line"] = ln[alt]
                                        break
                            if not str(ln.get("character") or "").strip():
                                for alt in ("speaker", "role", "who", "character_name"):
                                    if ln.get(alt):
                                        ln["character"] = ln[alt]
                                        break
                            # 台词行关联键（S08 用它把表演设计对回本剧本的同一句台词）。
                            # 模型没给就**确定性合成**（场次号-行号）⇒ S08 永远有键可对，
                            # 且合成规则稳定 ⇒ 同一场次两次出稿的键不会漂。
                            if not str(ln.get("line_id") or "").strip():
                                scene_no = str(sc.get("scene_id") or ("SH%02d" % (si + 1))).strip()
                                ln["line_id"] = "%s-%02d" % (scene_no, j + 1)
                        fixed.append(ln)
                    sc["dialogue"] = fixed

    elif stage_id == "S06":
        report = out.get("report")
        if isinstance(report, dict):
            if "suggestions" in report:
                report["suggestions"] = _as_string_list(report["suggestions"])
            else:
                # schema 要求 `suggestions` **存在**（array<string>，无 minItems）。
                # 模型两次都没给 ⇒ 记为空数组（**不编造建议内容**）。
                # 「模型未产出建议」这一事实由产物本身可见，不静默掩盖。
                report["suggestions"] = []

    elif stage_id == "S07":
        manifest = out.get("asset_manifest")
        if not isinstance(manifest, dict):
            # 模型把 manifest **平铺**在顶层（entries/locked 直接在根）⇒ 包回去。
            # 这是结构适配，内容不丢。
            flat_entries = out.get("entries")
            if isinstance(flat_entries, list):
                manifest = {"entries": flat_entries, "locked": out.get("locked") is True}
                out.pop("entries", None)
                out.pop("locked", None)
                out["asset_manifest"] = manifest
        # ★ 机器可读资产块 → 与模型直给的 entries 合并。
        #   `document` 是作者实际看到、实际改过的那份 ⇒ 块里的
        #   `prompt`/`label`/`scenes`/`descriptor`/`state_id` 更权威。
        #   块缺失 ⇒ 不动（出稿路径另有语义规则 fail-closed）。
        try:
            out, _ = asset_manifest.merge_block_into_manifest(out)
        except asset_manifest.AssetBlockError:
            # 块存在但坏了 ⇒ 交给语义层报错（不静默丢弃作者写的资产表）
            pass
        manifest = out.get("asset_manifest")
        if isinstance(manifest, dict):
            entries = manifest.get("entries")
            if isinstance(entries, list):
                for e in entries:
                    if not isinstance(e, dict):
                        continue
                    # 字段名适配（模型用 id/name/type 时映射到契约字段）
                    if not str(e.get("asset_id") or "").strip():
                        for alt in ("id", "name", "asset_name"):
                            if str(e.get(alt) or "").strip():
                                e["asset_id"] = e[alt]
                                break
                    cat = str(e.get("category") or "").strip().lower()
                    e["category"] = _S07_CATEGORY_ALIASES.get(
                        cat, cat if cat in _S07_CATEGORIES else "prop")
                    org = str(e.get("origin") or "").strip()
                    if org.lower() in _S07_ORIGIN_ALIASES:
                        e["origin"] = _S07_ORIGIN_ALIASES[org.lower()]
                    elif org not in ("SYSTEM_AUTO", "user_import", "generated"):
                        # 模型把 `origin` 写成了描述文本（如把一句话创意塞进去）。
                        # 这些候选**确实是系统自动产出**的（D10：首图自动候选）⇒
                        # 归一为 SYSTEM_AUTO，而不是臆造一个 user_import。
                        e["origin"] = "SYSTEM_AUTO"
                    # D10：首图只自动候选 ⇒ approval 只能是 pending / human_confirmed
                    if e.get("approval") not in ("pending", "human_confirmed"):
                        e["approval"] = "pending"
                    if e.get("origin") == "SYSTEM_AUTO" and not e.get("approved_by"):
                        e["approved_by"] = ""
            if manifest.get("locked") is not True:
                manifest["locked"] = False
            else:
                # **D10 + 语义层硬约束**：`locked=true` 要求**每一条**都
                # `approval=human_confirmed`。模型标的自动候选仍是 pending
                # ⇒ 锁不成立 ⇒ 降级为 False（**不伪装成已锁定**）。
                entries = manifest.get("entries") or []
                if any(isinstance(e, dict) and e.get("approval") != "human_confirmed"
                       for e in entries):
                    manifest["locked"] = False

    elif stage_id == "S08":
        scenes = out.get("scenes")
        if isinstance(scenes, list):
            for sc in scenes:
                if not isinstance(sc, dict):
                    continue
                lines = sc.get("lines")
                if isinstance(lines, list):
                    for li, ln in enumerate(lines):
                        if not isinstance(ln, dict):
                            continue
                        if not str(ln.get("line_id") or "").strip():
                            ln["line_id"] = "L-%02d" % (li + 1)
                        text = ""
                        for alt in ("line", "text", "content", "dialogue"):
                            if isinstance(ln.get(alt), str) and ln[alt].strip():
                                text = ln[alt]
                                break
                        dur = ln.get("natural_duration_sec")
                        if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
                            chars = len(re.sub(r"\s", "", text))
                            ln["natural_duration_sec"] = round(
                                max(chars, 1) / CHINESE_SPEECH_CHARS_PER_SEC, 2)
                        err = ln.get("duration_error_sec")
                        if err is None or not isinstance(err, (int, float)) or isinstance(err, bool) or err < 0:
                            ln["duration_error_sec"] = DEFAULT_LINE_DURATION_ERROR_SEC

    elif stage_id == "S09":
        shots = out.get("shots")
        if isinstance(shots, list):
            budgets = context.get("scene_budgets") or []
            for i, sh in enumerate(shots):
                if not isinstance(sh, dict):
                    continue
                if not str(sh.get("shot_id") or "").strip():
                    sh["shot_id"] = "shot-%04d" % (i + 1)
                sh["ordinal"] = i + 1
                dur = sh.get("duration_sec")
                if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
                    if i < len(budgets):
                        sh["duration_sec"] = budgets[i]
                    else:
                        sh["duration_sec"] = 3.0
                if i > 0 and not isinstance(sh.get("continuity"), dict):
                    sh["continuity"] = {"axis": "neutral"}
                # 洋子口径：规划项 planning；按已选模型规则编译完成的才 compiled。
                # 本轮（第 1、2 轮）产出的镜次若带了提示词 ⇒ 视为已编译，
                # 否则标 planning（正式提示词是第 3 轮的编译结果）。
                has_prompt = bool(str(sh.get("video_prompt") or "").strip())
                status = str(sh.get("prompt_status") or "").strip().lower()
                if status not in ("planning", "compiled"):
                    sh["prompt_status"] = "compiled" if has_prompt else "planning"
                elif status == "compiled" and not has_prompt:
                    sh["prompt_status"] = "planning"
            # —— S09 CINEDANCE：补齐洋子工业级交付结构里**可由代码派生**的部分 ——
            #
            # == 为什么要派生而不是全靠模型 ==
            # ① 生成单元的**编组与对白容量核对**是算术（洋子口径：同场景+连续时间+
            #    连续表演才合并，30 秒是上限不是目标）⇒ 让模型算必然出错；
            # ② 时长复核的**三列合计**同样是算术；
            # ③ 连续性台账的**逐场覆盖**可以由镜头清单聚合。
            # 模型仍负责「内容」（导演方案、景别、运镜理由、空间图、参考图职责），
            # 代码负责「算术与结构」—— 这条分工让产出既深又稳。
            from . import cinedance as cd
            from . import cinedance_assets as ca
            model_id = str(out.get("target_model_id") or "").strip()
            if model_id not in cd.VIDEO_MODEL_RULES:
                model_id = "seedance-2.5"
            out["target_model_id"] = model_id
            out["target_model_label"] = cd.video_model_rules(model_id)["prompt_format"]
            # 生成单元（模型未确认时也生成，但标 `planning` —— 洋子口径：
            # 「模型未确定时仅能保存候选单元，不能确认或编译」）。
            units = cd.group_generation_units(shots, model_id)
            for unit in units:
                unit["prompt_status"] = "planning"
                unit["confirmed"] = False
                unit["target_model_id"] = model_id
            out["generation_units"] = units
            # 对白超载**不拦下整稿**（洋子口径：模型限制导致方案不可执行时
            # 「先写冲突报告…用户确认前不得静默改镜头」）⇒ 记成告警，
            # 在三轮复核的第 2 轮由人裁决（延长场次 / 拆段 / 删改台词）。
            overloaded = [
                {"unit_id": u.get("unit_id"), "note": u.get("dialogue_note"),
                 "chars": u.get("dialogue_chars"), "available_sec": u.get("dialogue_available_sec")}
                for u in units if not u.get("dialogue_ok", True)
            ]
            out["dialogue_warnings"] = overloaded
            # 时长复核链。
            out["timing_audit"] = cd.build_timing_audit(
                shots,
                budgets,
                context.get("scene_initial_estimates") or {},
                context.get("scene_timing_basis") or [],
            )
            # 连续性台账：模型给了就用模型的；没给则按镜头聚合场次骨架（不编造状态值）。
            ledger = out.get("continuity_ledger")
            if not isinstance(ledger, dict) or not ledger.get("rows"):
                rows: list[dict[str, Any]] = []
                seen: list[str] = []
                for sh in shots:
                    if not isinstance(sh, dict):
                        continue
                    sid = str(sh.get("scene_id") or sh.get("scene") or "")
                    if not sid:
                        continue
                    if sid not in seen:
                        seen.append(sid)
                for sid in seen:
                    rows.append({"scene_id": sid, "states": {}, "note": ""})
                out["continuity_ledger"] = {"rows": rows}
            # 素材方式：没有已采用图片 ⇒ 只能是文字生成 + 视觉未验证（洋子口径，
            # **不得虚构已上传图像或已读图**）。
            ref = out.get("reference_map")
            adopted = context.get("adopted_assets") or []
            if adopted:
                # == 事实优先 ==
                # 已采用的资产是**可查的事实**（DB 的选版记录 + S07 锁稿清单），
                # 模型写的 reference_map 与主稿正文可能与事实矛盾（实测：「本轮没有实际采用图片」
                # 而实际有已采用资产，含分镜图）⇒ 用统一入口按事实重建逐镜参考图与正文。
                out = ca.apply_reference_facts(out, adopted)
            elif not isinstance(ref, dict) or not ref:
                out["reference_map"] = {
                    "mode": "text_generation",
                    "assets": [],
                    "visual_verified": False,
                    "note": ("当前无已采用图片 ⇒ 本场素材方式为文字生成；"
                             "角色与场景依据已确认文字资产，视觉未验证。"),
                }
            else:
                ref.setdefault("visual_verified", False)
                if not ref.get("mode"):
                    ref["mode"] = "text_generation"

    return out

# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------

def build_stage_manifest(*, project_id: str, stage_id: str, payload_hash: str,
                         included: list, excluded: list,
                         provider_request: dict) -> tuple[dict, str]:
    """装配 ContextManifest 并返回 (manifest, context_manifest_hash)。

    哈希由 **P2-03 的验证器**算（`manifest.load_validator()`）——
    本模块**不自己实现**哈希算法（D2 不双写）。

    **C1「六类齐备」**：本链当前只真实用到 `document`（阶段产物）与
    `asset`（P5-00-A 起：已选用资产），其余四类（`canvas`/`skill`/`knowledge`/
    `tool_result`）**本次确实没有**。
    按 P2-03 §9，`--no-strict` 是「**仅排查用，生产不得开**」⇒ 不能用降级开关绕过。
    故对**确实未接入**的类型补一条**事实声明条目**（`status="not_used"`）——
    它记录的是「本次链未接入该类上下文」这个事实，**不是伪造内容**；
    等 P5 接入真实上下文后由真实条目替换（已登记为已知限制）。

    占位逻辑的**唯一实现**在 `manifest.ensure_entry_types` ——
    本函数与原创链的 `asset_context.build_source_manifest` 共用，不写第二份。
    """
    from . import manifest as manifest_mod

    validator = manifest_mod.load_validator()

    entries = manifest_mod.ensure_entry_types(included, scope="film.nine_stage")

    manifest = validator.build_manifest(
        manifest_version="1",
        project_id=project_id,
        # 阶段链里还没有 ShotPackage ⇒ shot_set_hash 用阶段产物 hash 占位
        # （P2-01 允许字符串；真正交接时由 ShotPackage 覆盖）
        shot_set_hash=payload_hash,
        included=entries,
        excluded=list(excluded or []),
        provider_request=dict(provider_request or {}),
    )
    problems = validator.verify_manifest(manifest, strict=True)
    if problems:
        raise GenerationError("manifest_invalid", "；".join(problems))
    return manifest, validator.context_manifest_hash(manifest)


# ---------------------------------------------------------------------------
# 单阶段生成
# ---------------------------------------------------------------------------

def generate_stage(*, project_id: str, stage_id: str, brief: str, context: dict,
                   run, artifact_path: str, cfg: dict,
                   constraints_obj=None, canaries: list | None = None,
                   operator: str = "本人", reason: str = "",
                   auto_lock: bool = True, should_stop=None) -> StageOutcome:
    """生成**一个**阶段：装配 → 出网 → 校验 → 落库 → 锁稿。

    失败一律抛 `StageGenerationError`（fail-closed），**不落库**。

    == `should_stop`（U16 可取消作业）==
    不传 ⇒ **行为逐字不变**。传了 ⇒ 在三个检查点检查：
    ① **出网前**（取消 ⇒ 一次都不出网，零成本）；
    ② **出网途中**（`_post_chat` 的流式循环逐 chunk 检查 ⇒ 真中断）；
    ③ **落库前**（取消 ⇒ 结果丢弃，**不落库、不锁稿**）。
    """
    from core.models import Artifact

    started = time.time()
    stage = stages.load_stage(stage_id)

    # ⚠️ 出网预算按阶段给足（带 `document` 交付稿的阶段要得多）。
    #    `dict(cfg)` 是**拷贝** —— 全链共用一个 cfg，不能让某个阶段的预算串到别的阶段。
    cfg = dict(cfg or {})
    cfg["max_tokens"] = _stage_max_tokens(stage)

    # ① 上下文隔离：只吃当前有效锁稿链
    upstream = [s for s in stage.upstream_stages]
    included, excluded = collect_locked_context(project_id, upstream=upstream,
                                                run_id=getattr(run, "id", None),
                                                stage_id=stage_id)
    # 已被当前锁引用的产物（上游已锁稿）**不得**再进 excluded（P2-03 的 C5）
    locked_ids = {int((e.get("source_ref") or {}).get("artifact_id") or 0)
                  for e in included}
    excluded = merge_excluded(
        excluded, collect_foreign_exclusions(
            project_id, run_id=getattr(run, "id", None),
            exclude_ids={i for i in locked_ids if i}))

    # ② 上游产物正文（仅取自 included 对应的锁稿产物）
    #    ⚠️ 正文哈希在 `body_hash`（P2-03 的 C8 要求 `content_hash == entry_hash(entry)`，
    #    所以清单里不能直接放正文的 checksum —— 两个口径不同，各归各位）。
    upstream_payloads = {}
    for entry in included:
        sid = str((entry.get("source_ref") or {}).get("stage") or "")
        if not sid:
            continue
        body_hash = str(entry.get("body_hash") or "")
        if not body_hash:
            continue
        art = Artifact.objects.filter(checksum=body_hash).first()
        if art is None:
            continue
        meta = art.meta if isinstance(art.meta, dict) else {}
        body = meta.get("payload")
        if body is not None:
            upstream_payloads[sid] = body

    # ③ 真实 payload 装配与序列化（F4-1/F4-2/F4-7）
    payload = constraints.build_creation_payload(
        stage_id, constraints_obj, context={"project_id": project_id, **context})
    serialized = constraints.serialize_creation_payload(payload)
    payload_hash = constraints.compute_payload_hash(payload)

    # ④ canary 扫描：在**真实序列化**的 payload 上查（F4-10）
    canary_list = list(canaries or [])
    hits = constraints.scan_payload_canary(payload, canary_list) if canary_list else []
    if hits:
        raise StageGenerationError(
            "canary_leaked",
            "阶段 %s 的真实序列化 payload 命中 canary：%s" % (stage_id, hits))

    # ⑤ ContextManifest（依赖清单哈希随锁稿一起留）
    manifest, manifest_hash = build_stage_manifest(
        project_id=project_id, stage_id=stage_id, payload_hash=payload_hash,
        included=included, excluded=excluded, provider_request=payload)

    # ⑥ 出网（真实 HTTP；失败 ⇒ 显式失败，不静默降级）
    # ⚠️ **方法论前置在 system 段**（角色与工作方式）；user 段只放事实。
    #    方法论版本与装配哈希随产物落进 `Artifact.meta["methodology"]`（可审计）。
    system, user, methodology_version, methodology_hash = build_stage_prompt_with_method(
        stage_id, upstream_payloads, {"brief": brief, **context})
    raw = None
    normalized = None
    last_failures: list[str] = []
    llm_calls = 0
    # 最多两次出网：第一次不合格时，**把校验失败原因回喂**给模型再试一次。
    # ⚠️ fail-closed 不变：两次都不合格 ⇒ 拒绝，不落库、不锁稿。
    from core import storyboard_llm
    for attempt in range(2):
        try:
            # ① 出网**前**的取消检查点（取消 ⇒ 一次都不出网 ⇒ 零成本）。
            if should_stop is not None and should_stop():
                raise storyboard_llm.LLMCancelled("出网前已取消")
            llm_calls += 1
            text = storyboard_llm._post_chat(system, user, cfg, should_stop=should_stop)
        except storyboard_llm.LLMCancelled:
            # 取消**不是失败**：不落库、不锁稿，原样上抛（作业层转成 cancelled）。
            raise
        except Exception as exc:  # noqa: BLE001 —— 出网故障必须显式失败
            raise StageGenerationError(
                "llm_call_failed",
                "阶段 %s 出网失败（%s）：%s" % (stage_id, type(exc).__name__, exc)) from exc

        # ⑦ 解析 + 归一化
        try:
            raw = _extract_json(text)
        except GenerationError as exc:
            _dump_raw(stage_id, attempt, text)
            last_failures = ["JSON 解析失败：%s（%s）" % (exc.code, exc.detail)]
            if attempt == 0:
                user = user + (
                    "\n\n【上一次输出的 JSON 无法解析，请重新输出**完整且语法正确**的 JSON】\n"
                    "要求：只输出一个 JSON 对象，不要任何解释、前后缀或代码围栏；"
                    "字符串里的引号用英文双引号，末尾不要多余逗号。")
                continue
            raise StageGenerationError(
                "llm_json_parse_error",
                "阶段 %s 两次出网的 JSON 都无法解析：%s" % (stage_id, exc.detail)) from exc
        normalized = _normalize(stage_id, raw, context)

        # ⑧ 契约校验（三层 fail-closed）
        inputs = context.get("inputs") or {}
        try:
            stages.validate_stage(stage_id, normalized, context=context, inputs=inputs or None)
            last_failures = []
            break
        except stages.StageRejected as exc:
            _dump_raw(stage_id, attempt, text)
            last_failures = ["%s 层：%s" % (exc.layer, "；".join(exc.failures))]
            if attempt == 0:
                # 把失败原因回喂：让模型按契约修一次
                user = user + (
                    "\n\n【上一次输出未通过契约校验，请按下列问题修正后重新输出完整 JSON】\n"
                    + "\n".join("- " + f for f in last_failures[0].split("；"))
                    + "\n要求：所有字符串字段必须非空；数组的每一项都要填全必填字段；不要输出任何解释。"
                )
                continue
            raise StageGenerationError(
                "stage_rejected",
                "阶段 %s 校验未通过（重试后仍不合格）：%s" % (stage_id, "；".join(last_failures))) from exc

    # ⑨ 落库（内容寻址）
    # ③ **落库前**的取消检查点：取消 ⇒ 结果**丢弃**，**不落库、不锁稿**。
    #    （出网可能已经发生、额度可能已经花掉 —— 这点如实记在作业的 error 里。）
    if should_stop is not None and should_stop():
        raise storyboard_llm.LLMCancelled("落库前已取消（结果丢弃，未落库、未锁稿）")
    body = json.dumps(normalized, ensure_ascii=False, sort_keys=True, indent=2)
    content_hash = revisions.content_hash_of(body)
    artifact = Artifact.objects.create(
        run=run,
        type=_STAGE_ARTIFACT_TYPE,
        path=artifact_path,
        schema_version=_STAGE_ARTIFACT_SCHEMA_VERSION,
        checksum=content_hash,
        material_class="public",
        status="ok",
        scoring_path="A",
        meta={
            "stage": stage_id,
            "project_id": project_id,
            "payload": normalized,
            "payload_hash": payload_hash,
            "manifest_hash": manifest_hash,
            "excluded": excluded,
            "llm_source": "storyboard_llm._post_chat",
            "model": cfg.get("model") or "",
            # **方法论审计信息**（只增字段；不进 payload ⇒ 不触发 schema 变化）。
            "methodology": {
                "mode": MODE_DRAFT,
                "version": methodology_version,
                "bundle_sha256": methodology_hash,
                "positioning": str(context.get("positioning") or ""),
            },
        },
    )

    # ⑩ 锁稿（S06 counts_as_lock=false ⇒ 只落产物，不锁稿）
    #    ⚠️ `auto_lock=False`（**写面 / 页面交互**路径）：出稿只产出**候选草稿**，
    #    **不自动锁稿** —— 锁稿必须由人工「采用」触发（Y2「绿勾锁稿」的行为口径）。
    #    自动锁稿只保留给**全链管线**（`generate_chain`），那是无人值守的自动流程。
    lock_id = 0
    lock_revision = 0
    if stage.counts_as_lock and auto_lock:
        current = lock_service.find_current_lock(project_id, stage_id)
        result = lock_service.lock_draft(lock_service.LockRequest(
            run=run,
            artifact=artifact,
            project_id=project_id,
            stage=stage_id,
            expected_hash=artifact.checksum,
            expected_revision=artifact.revision,
            dependency_manifest_hash=manifest_hash,
            expected_lock_revision=(current.revision if current else 0),
            operator=operator,
            reason=reason or ("P3-06 自动生成 %s" % stage_id),
        ))
        lock_id = result.lock.id
        lock_revision = result.lock.revision

    # **批次 B**：出稿成功 ⇒ 该阶段会话标为「已出稿」，并记录本次 artifact。
    # ⚠️ 这是**会话状态**，不是创作事实：失败会**静默忽略**（不让状态写失败拖垮出稿）。
    _mark_session_drafted(project_id, stage_id, artifact.id, context)

    return StageOutcome(
        stage=stage_id,
        status="generated",
        artifact_id=artifact.id,
        artifact_revision=artifact.revision,
        content_hash=content_hash,
        lock_id=lock_id,
        lock_revision=lock_revision,
        payload_hash=payload_hash,
        manifest_hash=manifest_hash,
        llm_calls=llm_calls,
        canary_hits=[],
        excluded_entries=excluded,
        failures=[],
        elapsed_ms=int((time.time() - started) * 1000),
    )


# ---------------------------------------------------------------------------
# ShotPackage（S09 产物 → 交接契约）
# ---------------------------------------------------------------------------

def build_shot_package(*, project_id: str, toonflow_project_id: str, shots: list,
                       context_manifest_hash: str, target_pipeline_version: str,
                       fps: int = 24, aspect: str = "9:16",
                       workflow_id: str = "wf.image2video.base",
                       validators: list | None = None) -> tuple[dict, str]:
    """把 S09 的镜头清单装配成 **ShotPackage**（`docs/contract/SHOT-PACKAGE.md`）。

    包级 7 必填 + 镜头级 9 必填（§1.1/§1.2），**缺一即被 schema 拒绝**。
    `shot_set_hash` 按 §3.1 口径 = `shots[]` 的规范化序列化 SHA-256。
    """
    normalized_shots = []
    for i, sh in enumerate(shots or []):
        if not isinstance(sh, dict):
            continue
        shot_id = str(sh.get("shot_id") or "shot-%04d" % (i + 1))
        ordinal = i + 1
        duration = sh.get("duration_sec")
        video_prompt = str(sh.get("video_prompt") or "")
        # 提示词六段式：从 video_prompt 派生（**创作域意图**，最终 prompt 由 T5 生成）
        segments = [
            {"role": "subject", "text": str(sh.get("subject") or video_prompt or "")},
            {"role": "camera", "text": "%s / %s" % (sh.get("shot_size") or "", sh.get("camera_move") or "")},
            {"role": "environment", "text": str(sh.get("environment") or video_prompt or "")},
        ]
        segments = [s for s in segments if s["text"].strip()]
        continuity = sh.get("continuity") if isinstance(sh.get("continuity"), dict) else {}
        normalized_shots.append({
            "shot_id": shot_id,
            "ordinal": ordinal,
            "duration": round(float(duration), 3) if isinstance(duration, (int, float)) else 3.0,
            "fps": int(fps),
            "aspect": str(aspect),
            "prompt_ir": {"segments": segments},
            "seed": int(sh.get("seed") or (20261208 + ordinal)),
            "workflow_template": {
                "workflow_id": str(workflow_id),
                "version": "1",
                "params": {},
            },
            "dialogue": sh.get("dialogue") if isinstance(sh.get("dialogue"), dict) else None,
            "asset_bindings": [],
            "continuity": continuity or {"axis": "neutral"},
            "source_mode": "original",
            "revision": {
                "revision": int(sh.get("revision") or 1),
                "payload_hash": str(sh.get("payload_hash") or ("0" * 64)),
                "plan_hash": str(sh.get("plan_hash") or ("0" * 64)),
            },
        })

    if not normalized_shots:
        raise GenerationError("shot_package_empty", "S09 产物里没有可用镜头")

    shot_set_hash = hashlib.sha256(
        json.dumps(normalized_shots, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()

    package = {
        "schema": "shot-package/1",
        "shot_set_hash": shot_set_hash,
        "source_mode": "original",
        "source_project": {
            "toonflow_project_id": toonflow_project_id,
            "film_project_id": project_id,
        },
        "target_pipeline_version": target_pipeline_version,
        "shots": normalized_shots,
        "validators": list(validators or [{
            "validator_id": "shotpackage.shape.v1",
            "version": "1",
            "passed": True,
            "detail": "P3-06 九阶段端到端产出",
        }]),
        "context_manifest_hash": context_manifest_hash,
    }
    return package, shot_set_hash


def validate_shot_package(package: dict) -> list[str]:
    """按 P2-01 的 schema 校验 ShotPackage（返回问题列表，空 = 通过）。"""
    import json as _json
    schema_path = Path(__file__).resolve().parents[3] / "docs" / "contract" / "schemas" / "shot-package.schema.json"
    if not schema_path.is_file():
        raise GenerationError("shotpackage_schema_missing", str(schema_path))
    schema = _json.loads(schema_path.read_text(encoding="utf-8"))
    try:
        from jsonschema import Draft7Validator
    except ImportError:
        raise GenerationError("jsonschema_missing", "缺 jsonschema，无法校验 ShotPackage")
    return [
        "%s: %s" % ("/".join(str(p) for p in e.absolute_path) or "<root>", e.message)
        for e in Draft7Validator(schema).iter_errors(package)
    ]


def _require_asset_manifest_locked(project_id: str) -> None:
    """**Q2 决策的守门**：S08/S09 出稿前，资产 manifest 必须已**人工锁定**。

    * 判定依据 = **资产库**（`assets.manifest_for_stage`），不是 S07 产物里的
      `asset_manifest.locked` —— 后者由模型产出，**不能**作为「人工已锁」的证据；
    * 未锁 ⇒ 抛 `GenerationError("asset_manifest_not_locked")`，**fail-closed**。
    """
    from . import assets

    manifest = assets.manifest_for_stage(project_id)
    if manifest.get("locked"):
        return
    pending = [e["asset_id"] for e in (manifest.get("entries") or [])
               if e.get("approval") != "human_confirmed"]
    raise GenerationError(
        "asset_manifest_not_locked",
        "资产清单尚未人工锁定（D10 / Q2 决策）：S08/S09 不得出稿。"
        + ("待确认资产：%s" % "、".join(pending) if pending else
           "（资产库为空或未选用任何已确认版本）"))


def generate_stage_for_api(*, project_id: str, stage_id: str, brief: str,
                           route_id: str = "", target_duration_sec: int = 0,
                           aspect_ratio: str = "", operator: str = "本人",
                           constraints_by_stage: dict | None = None,
                           instruction: str = "",
                           canaries: list | None = None,
                           provider_id: str = "",
                           model_id: str = "",
                           root=None,
                           should_stop=None) -> StageOutcome:
    """**单阶段**出网（页面「AI 出稿」按钮用）。

    与 `generate_chain` **共用同一条装配与校验路径**（同一份上下文隔离、
    同一份真实 payload 序列化、同一份契约校验）—— 不另造旁路。

    * 上游产物从**当前有效锁稿链**取；
    * 该阶段没有已锁上游时，`required_inputs` 会缺 ⇒ 契约校验 fail-closed
      （页面据此提示「先完成上一阶段」）。

    **路线参数（B4 闭合）**：`route_id` / `target_duration_sec` / `aspect_ratio`
    留空 ⇒ 由**受控词表**（`config/film/routes.json`）补齐 ——
    核心层**不再硬编码** `short-drama` / `60` / `9:16`（那套词表与页面不一致）。

    **U16 可取消作业**：`should_stop` 传进来 ⇒ 在出网前 / 出网途中 / 落库前三个
    检查点生效；不传 ⇒ **行为逐字不变**。
    """
    if not route_id or not target_duration_sec or not aspect_ratio:
        from . import routes as routes_mod
        try:
            route = routes_mod.load_route(route_id) if route_id else None
        except routes_mod.RouteError:
            route = None
        if route is None:
            from . import workbench_api
            route = routes_mod.load_route(workbench_api.current_route(project_id))
        route_id = route.id
        target_duration_sec = target_duration_sec or route.target_duration_sec
        aspect_ratio = aspect_ratio or route.aspect_ratio
    from core.models import Run
    from core import storyboard_llm

    stage = stages.load_stage(stage_id)
    root = Path(root) if root else Path(__file__).resolve().parents[3]
    if provider_id == "workbuddyCli":
        # WorkBuddy CLI 会员订阅通道：经本机 fork 的回环 OpenAI 兼容桥调用（不读取任何真实密钥）。
        # 未登录 / 限流 / 超时会由 fork 返回非 200 ⇒ 这里按既有出网失败路径显式失败，不降级。
        if not model_id or len(model_id) > 128:
            raise GenerationError("model_missing", "选择 WorkBuddy CLI 通道时必须指定合法 model_id")
        cfg = {
            "base_url": "http://127.0.0.1:%s/api/providers/workbuddy/v1" % os.environ.get("TOONFLOW_SERVER_PORT", "3000"),
            "api_key": "workbuddy-local-subscription",
            "model": model_id,
            "timeout": float(os.environ.get("WORKBUDDY_LLM_TIMEOUT") or 240.0),
        }
    else:
        cfg = storyboard_llm.vlm_config(root)
        if cfg is None:
            raise GenerationError(
                "vlm_not_configured",
                "缺少 REA_VLM_* 配置（%s/rea_video_vlm.env）⇒ 显式失败，不静默降级" % root)

    run = Run.objects.create(
        stage="P3",
        status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage_id, "api": True},
        pipeline_key="film.original.nine_stage.v1",
        pipeline_version=1,
        definition_snapshot={},
    )

    # 上游产物（当前有效锁稿链）
    #
    # **三条路径**（G-04）：
    # ① 上游有当前锁 ⇒ 注入其 payload（正常链路）；
    # ② 上游无锁但有 **SKIPPED** 记录 ⇒ 视上游**已满足**，但**不注入 payload**
    #    （跳过没有正文 —— 绝不伪造「已锁正文」）；
    # ③ 两者皆无 ⇒ `upstream_not_locked`（fail-closed）。
    #
    # ⚠️ 跳过**不建 CreativeLock**，所以 `current_stage_artifact` 对被跳过的阶段
    # **恒返回 None** —— 这是设计，不是 bug。放行靠**另一条读取路径**
    # （`revisions.current_skipped_record`），**不改** `current_stage_artifact` 语义。
    upstream_payloads: dict[str, Any] = {}
    upstream_states: dict[str, str] = {}
    missing_upstream: list[str] = []
    bypass_without_text: list[str] = []
    for sid in stage.upstream_stages:
        artifact = revisions.current_stage_artifact(project_id, sid)
        if artifact is None:
            skipped = revisions.current_skipped_record(project_id, sid)
            if skipped is not None:
                upstream_states[sid] = "SKIPPED"
                continue
            # **A1（2026-12-13）**：第三条路径 —— 上游由**导入材料代替**。
            # 「因导入而跳过」既没有锁稿、也不是用户主动跳过 ⇒ 前两条路径查不到，
            # 导入后 S05 出稿因此被 `upstream_not_locked` 拦住（导入入口的最后一公里）。
            # ⚠️ 只**多认一种上游满足态**，**不改动** LOCKED / SKIPPED 的任何语义。
            bypass = revisions.current_bypass_record(project_id, sid)
            if bypass is not None:
                imported_text = str(bypass.get("imported_text") or "")
                if not imported_text.strip():
                    # 有记录但**没有作者原文** ⇒ 无事实来源 ⇒ 仍 fail-closed
                    # （绝不拿「有记录」当「有内容」放行 —— 那会让 S05 无米下锅）。
                    bypass_without_text.append(sid)
                    continue
                upstream_states[sid] = "BYPASSED_IMPORT"
                upstream_payloads[sid] = {
                    "content_hash": str(bypass.get("content_hash") or ""),
                    "payload": {
                        "stage": sid,
                        "status": "BYPASSED_IMPORT",
                        "note": ("本阶段由作者导入的原始材料代替（**未由 AI 生成**）；"
                                 "下游必须以下面 `imported_text` 的作者原文为事实来源，"
                                 "**不得改写原文**，需要修订请走正常阶段链产生新 revision。"),
                        "source_path": str(bypass.get("source_path") or ""),
                        "content_hash": str(bypass.get("content_hash") or ""),
                        "imported_text": imported_text,
                    },
                }
                continue
            missing_upstream.append(sid)
            continue
        upstream_states[sid] = "LOCKED"
        meta = artifact.meta if isinstance(artifact.meta, dict) else {}
        body = meta.get("payload")
        if isinstance(body, dict):
            upstream_payloads[sid] = {"content_hash": artifact.checksum, "payload": body}

    # S08 的**台词来源是 S05 剧本**（`required_inputs.s05_lock_hash` 的说明就是
    # 「台词来源」），但 S08 的 `upstream_stages` 只有 S07 ⇒ 模型拿不到台词原文，
    # 只能给时长、给不出台词（`dialogue` 恒空）。
    # 这里**只把 S05 正文补进 prompt**：不改 `upstream_stages` ⇒ 不动门禁语义、
    # 不动标脏/失效范围（那两处都读阶段定义，不是读这里）。
    if stage_id == "S08" and "S05" not in upstream_payloads:
        s05 = revisions.current_stage_artifact(project_id, "S05")
        if s05 is not None:
            s05_meta = s05.meta if isinstance(s05.meta, dict) else {}
            s05_body = s05_meta.get("payload")
            if isinstance(s05_body, dict):
                upstream_payloads["S05"] = {
                    "content_hash": s05.checksum, "payload": s05_body}

    # **A10（2026-12-13）**：S07 的必填输入取 **S02 的角色清单** 与 **S04 的分场大纲**
    # （见 `_stage_inputs` 的 S07 分支：`_body("S02").get("characters")` / `_body("S04")`），
    # 而 S07 的 `upstream_stages` **只有 S06** ⇒ **单阶段出稿时这两个上游从不在载荷里**
    # ⇒ `character_list` 与 `scene_outline` 恒空 ⇒ S07 单阶段出稿**一直就不可能**
    # （先前就存在的缺陷，与导入无关）。
    # ⚠️ 处置与 S08+S05 **同一范式**：**只把已锁稿的上游正文补进载荷**，
    # **不改** `upstream_stages` ⇒ 不动门禁语义、不动标脏/失效范围。
    if stage_id == "S07":
        for sid in ("S02", "S04"):
            if sid in upstream_payloads:
                continue
            art = revisions.current_stage_artifact(project_id, sid)
            if art is None:
                continue
            art_meta = art.meta if isinstance(art.meta, dict) else {}
            art_body = art_meta.get("payload")
            if isinstance(art_body, dict):
                upstream_payloads[sid] = {
                    "content_hash": art.checksum, "payload": art_body}

    # **S09 的时长复核链需要 S04 的分场预算**（洋子口径：04 预算 → 05 初估 → 09 逐镜终估）。
    # S09 的 `upstream_stages` 只有 S08 ⇒ **单阶段出稿时 S04 从不在载荷里**
    # ⇒ `scene_budgets` 恒空 ⇒ 时长复核第一列只能写 null（模型如实记录「未提供」）。
    # 处置与 S07 / S08 **同一范式**：**只把已锁稿的上游正文补进载荷**，
    # **不改** `upstream_stages` ⇒ 不动门禁语义、不动标脏/失效范围。
    if stage_id == "S09" and "S04" not in upstream_payloads:
        art = revisions.current_stage_artifact(project_id, "S04")
        if art is not None:
            art_meta = art.meta if isinstance(art.meta, dict) else {}
            art_body = art_meta.get("payload")
            if isinstance(art_body, dict):
                upstream_payloads["S04"] = {
                    "content_hash": art.checksum, "payload": art_body}

    # S08 的**台词引用表**（2.3）：把 S05 的台词行**摊平**成一张表放进 prompt。
    #
    # == 为什么不能只靠嵌套 JSON ==
    # 实测（2026-12-12）：把 S05 整份 payload 以 JSON 塞进 prompt 时，
    # 模型会用**资产编号**（`SC-S07-01`）当 `scene_id`/`line_id`，并把 `dialogue` 留空
    # —— 它没把「S05 的 dialogue 行」与「S08 的 lines 行」对上。
    # 摊平后每个待引用的元素是**一行独立文本**，对应关系一眼可见。
    #
    # ⚠️ 摊平逻辑已抽成 `_s05_dialogue_rows()`，**由 `_stage_context` 统一放进 context**
    # （2026-12-13 · A2）：提示词与语义层守卫 `S08-DIALOGUE-VERBATIM` **必须同源** ——
    # 这里若另算一份，就出现「提示词里有表、守卫没表」的错位（守卫形同虚设）。

    if bypass_without_text:
        # A1：导入记录在，但**作者原文没落库** ⇒ 无事实来源 ⇒ fail-closed，
        # 且给出**可执行**的提示（重新导入），不与「没锁稿」混为一谈。
        raise GenerationError(
            "imported_material_missing",
            "上游阶段 %s 由导入材料代替，但**导入正文缺失**（记录不完整）——"
            "请重新执行「导入起步材料」（须带原文）" % "、".join(bypass_without_text))

    if missing_upstream:
        # fail-closed 且**可读**：上游还没「采用锁稿」⇒ 不能出下一阶段的稿。
        raise GenerationError(
            "upstream_not_locked",
            "上游阶段尚未采用锁稿：%s（先在上一步点「采用并锁稿」）" % "、".join(missing_upstream))

    # Q2 决策（负责人 2026-12-08 确认）：**S07 manifest 未人工锁定 ⇒
    # S08/S09 禁止出稿**（D10：未人工确认的资产清单不得被下游消费）。
    if stage_id in ("S08", "S09"):
        _require_asset_manifest_locked(project_id)

    scene_budgets: list[float] = []
    s04 = upstream_payloads.get("S04")
    if s04:
        scene_budgets = _scene_budgets(s04.get("payload") or {})
    scene_initial_estimates: dict[str, float] = {}
    scene_timing_basis: list[dict] = []
    if stage_id == "S09":
        s08 = upstream_payloads.get("S08")
        s04_payload = (upstream_payloads.get("S04") or {}).get("payload") or {}
        scene_initial_estimates = _scene_initial_estimates(s08.get("payload") or {}) if s08 else {}
        scene_timing_basis = _scene_timing_basis(s04_payload, s08.get("payload") or {} if s08 else {})

    inputs = _stage_inputs(stage_id, project_id, upstream_payloads, run,
                           brief=brief, route_id=route_id,
                           target_duration_sec=target_duration_sec,
                           aspect_ratio=aspect_ratio,
                           constraints_by_stage=constraints_by_stage,
                           upstream_states=upstream_states)

    # **A10（2026-12-13）**：S07 缺角色清单 ⇒ **出网前** fail-fast（省一次额度）。
    #
    # ⚠️ 文案必须**说真话**：S07 的 `character_list` 取自 **S02 的 `characters[]`**，
    # 而 S02 的 `upstream_stages` 不含 S02 ⇒ 单阶段出稿时 S02 正文**不在载荷里**
    # （上面已按 S08+S05 的范式把**已锁稿**的 S02/S04 补进来）。
    # ⇒ 真正的原因是「**S02 还没有可用的角色圣经**」，**不是**「导入不提供角色清单」
    # （作者就算为 S02 出稿并锁了稿，也一样要走到这里才能过）。
    if stage_id == "S07" and not inputs.get("character_list"):
        has_s02_lock = revisions.current_stage_artifact(project_id, "S02") is not None
        if has_s02_lock:
            raise GenerationError(
                "s02_character_list_empty",
                "S02 已锁稿，但产物里**没有角色清单**（characters[] 为空）——"
                "请为 S02 重新出稿，或在产物里补上角色后再采用锁稿")
        raise GenerationError(
            "s02_character_bible_missing",
            "S07 需要 **S02 的角色圣经**（角色清单），但 S02 还没有「采用锁稿」的产物 ——"
            "请先为 **S02（角色圣经）** 出稿并「采用锁稿」，再回来出 S07")

    context = _stage_context(
        stage_id, brief=brief, project_id=project_id, route_id=route_id,
        target_duration_sec=target_duration_sec, aspect_ratio=aspect_ratio,
        upstream_payloads=upstream_payloads, scene_budgets=scene_budgets,
        max_line_duration_sec=DEFAULT_MAX_LINE_DURATION_SEC, manifest_hash="",
        s05_hash_before=upstream_payloads.get("S05", {}).get("content_hash"),
        constraints_by_stage=constraints_by_stage, instruction=instruction)
    # **S09 的时长复核三列**（洋子口径：04 预算 → 05 初估 → 09 逐镜终估）。
    # 04 预算来自 S04 的 `duration_budget_sec`；05 初估来自 S08 的逐句台词自然时长。
    if stage_id == "S09":
        context["scene_initial_estimates"] = dict(scene_initial_estimates)
        context["scene_timing_basis"] = list(scene_timing_basis)
    # ⚠️ `s05_dialogue_rows` 由 `_stage_context` 统一放入（S08）—— 此处**不再**另设
    # （否则提示词与守卫可能拿到不同的两份表 ⇒ 守卫形同虚设）。

    cons = None
    raw_cons = (constraints_by_stage or {}).get(stage_id)
    if raw_cons:
        cons = constraints.StageConstraints(
            stage=stage_id, items=dict(raw_cons), saved=True,
            source="manual", route_id=route_id)

    return generate_stage(
        project_id=project_id, stage_id=stage_id, brief=brief, context=context,
        run=run,
        artifact_path="out/projects/%s/stages/%s.json" % (project_id, stage_id),
        cfg=cfg, constraints_obj=cons, canaries=canaries,
        operator=operator, reason="P3-09 页面出稿",
        # ⚠️ **页面出稿不自动锁稿** —— 锁稿由人工「采用」触发（Y2 行为口径）。
        auto_lock=False,
        # U16 可取消作业：取消检查点透传（不传 ⇒ 行为逐字不变）。
        should_stop=should_stop)


# ---------------------------------------------------------------------------
# 对齐轮（批次 B）
# ---------------------------------------------------------------------------

def generate_clarification_for_api(*, project_id: str, stage_id: str, brief: str,
                                   route_id: str = "", target_duration_sec: int = 0,
                                   aspect_ratio: str = "", operator: str = "本人",
                                   constraints_by_stage: dict | None = None,
                                   instruction: str = "",
                                   provider_id: str = "",
                                   model_id: str = "",
                                   root=None,
                                   should_stop=None) -> ClarifyOutcome:
    """跑一次**对齐轮**：自由文本输出，**零创作事实落库**。

    == 与 `generate_stage_for_api` 的区别 ==

    ============  ==================================  ==========================
    维度           对齐轮（clarify）                    出稿轮（draft）
    ============  ==================================  ==========================
    输出           自由文本                            JSON（既有 schema）
    落 Artifact    **不落**                            落
    锁稿           **不锁**                            不锁（人工采用才锁）
    产物校验       **不做**（文本无契约）              三层 fail-closed
    会话记录       写 `stage_sessions`（讨论记录）      标 `drafted`
    ============  ==================================  ==========================

    ⚠️ **上游未锁稿时对齐轮照样可跑**：对齐是「讨论」，不是「产出」，
    不该被上游闸门挡住（否则 S01 之前永远无法讨论）。
    """
    from core import storyboard_llm
    from core.models import Run

    started = time.time()
    stage = stages.load_stage(stage_id)

    if provider_id == "workbuddyCli":
        if not model_id or len(model_id) > 128:
            raise GenerationError("model_missing", "选择 WorkBuddy CLI 通道时必须指定合法 model_id")
        cfg = {
            "base_url": "http://127.0.0.1:%s/api/providers/workbuddy/v1" % os.environ.get(
                "TOONFLOW_SERVER_PORT", "3000"),
            "api_key": "workbuddy-local-subscription",
            "model": model_id,
            "timeout": float(os.environ.get("WORKBUDDY_LLM_TIMEOUT") or 240.0),
        }
    else:
        root_path = Path(root) if root else Path(__file__).resolve().parents[3]
        cfg = storyboard_llm.vlm_config(root_path)
        if cfg is None:
            raise GenerationError(
                "vlm_not_configured",
                "缺少 REA_VLM_* 配置（%s/rea_video_vlm.env）⇒ 显式失败，不静默降级" % root_path)

    # 上游锁稿产物（对齐轮只看**事实**，不看是否齐备）。
    upstream_payloads = _locked_upstream_payloads(project_id, stage)

    run = Run.objects.create(
        stage="P3",
        status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage_id, "api": True, "mode": MODE_CLARIFY},
        pipeline_key="film.original.nine_stage.v1",
        pipeline_version=1,
        definition_snapshot={},
    )

    from . import stage_sessions as sessions_mod

    session = sessions_mod.read_session(project_id, stage_id)
    positioning = str(session.get("positioning") or "")
    if not positioning:
        positioning = _project_positioning(project_id)

    context = {
        "brief": brief,
        "instruction": instruction,
        "positioning": positioning,
        "session": session,
        "constraints": dict((constraints_by_stage or {}).get(stage_id) or {}),
        "cooperation_mode": workbench_api.explicit_cooperation_mode(project_id),
    }
    system, user, methodology_version, methodology_hash = build_clarify_prompt(
        stage_id, upstream_payloads, context)

    llm_calls = 0
    try:
        if should_stop is not None and should_stop():
            raise storyboard_llm.LLMCancelled("出网前已取消")
        llm_calls += 1
        text = storyboard_llm._post_chat(system, user, cfg, should_stop=should_stop)
    except storyboard_llm.LLMCancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        raise StageGenerationError(
            "llm_call_failed",
            "阶段 %s 对齐出网失败（%s）：%s" % (stage_id, type(exc).__name__, exc)) from exc

    if should_stop is not None and should_stop():
        raise storyboard_llm.LLMCancelled("落库前已取消（对齐结果丢弃，未写入会话）")

    reply = (text or "").strip()
    if not reply:
        raise StageGenerationError("llm_empty_reply", "阶段 %s 对齐轮返回空内容" % stage_id)

    # 写会话（**不是**创作事实）：讨论记录 + 等待作者拍板。
    try:
        updated = sessions_mod.append_messages(
            project_id, stage_id,
            ([{"role": "user", "text": (instruction or brief).strip()}] if (instruction or brief).strip() else [])
            + [{"role": "ai", "text": reply}],
            status=sessions_mod.STATUS_AWAITING,
            positioning=positioning or None)
    except sessions_mod.StageSessionError as exc:
        raise StageGenerationError(
            "session_write_failed",
            "阶段 %s 对齐会话写入失败（%s）：%s" % (stage_id, exc.reason_code, exc.reason_text)) from exc

    return ClarifyOutcome(
        stage=stage_id,
        status=sessions_mod.STATUS_AWAITING,
        reply=reply,
        session_id=str(updated.get("session_id") or ""),
        positioning=positioning,
        llm_calls=llm_calls,
        elapsed_ms=int((time.time() - started) * 1000),
        excluded=[],
        methodology_version=methodology_version,
        bundle_sha256=methodology_hash,
    )


def _locked_upstream_payloads(project_id: str, stage) -> dict:
    """取某阶段**上游锁稿产物**的正文（对齐轮用；不做闸门判定）。"""
    payloads: dict = {}
    for sid in (stage.upstream_stages or ()):
        artifact = revisions.current_stage_artifact(project_id, sid)
        if artifact is None:
            continue
        body = _read_payload_from_artifact(artifact)
        if body is None:
            continue
        payloads[sid] = {"content_hash": artifact.checksum, "payload": body}
    return payloads


def _read_payload_from_artifact(artifact) -> dict | None:
    """从 Artifact 里取 `meta["payload"]`（找不到 ⇒ None）。"""
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    payload = meta.get("payload")
    return payload if isinstance(payload, dict) else None


# ---------------------------------------------------------------------------
# 全链
# ---------------------------------------------------------------------------

def generate_chain(*, project_id: str, brief: str, route_id: str = "short-drama",
                   target_duration_sec: int = 60, aspect_ratio: str = "9:16",
                   fps: int = 24, toonflow_project_id: str = "",
                   skip: tuple = (), canaries: list | None = None,
                   constraints_by_stage: dict | None = None,
                   max_line_duration_sec: float = DEFAULT_MAX_LINE_DURATION_SEC,
                   operator: str = "本人", progress=None,
                   import_anchor=None, bypass_records: list | None = None,
                   imported_payloads: dict | None = None) -> ChainOutcome:
    """跑 S01→S09 全链。

    * `skip`：要跳过的阶段（仅 S03/S06 合法，且 S06 只出报告不锁稿）；
    * `canaries`：隔离 canary 列表（用于「上下文 canary 不泄漏」验证）；
    * **`import_anchor` / `bypass_records`（P5-00-B 四入口）**：
      `bypass_records` 里的阶段按 **BYPASSED_IMPORT** 处理 ——
      **不出网、不落产物、不锁稿**，但**留可查记录**（状态 + 理由 + 批准 + 锚点），
      且其上游内容取自 `imported_payloads`（导入材料的真实正文）；
      **S05/S08 永远不得**出现在 bypass 记录里（fail-closed）；
    * 任一阶段失败 ⇒ **抛 `StageGenerationError`**（已生成的阶段保留证据，
      不回滚已落库的产物 —— 事实不抹掉）。

    ⚠️ D10：S07 的首图只自动候选（`SYSTEM_AUTO` / approval=`pending`），
    **未人工锁定**；因此 S08/S09 是在「候选未锁」状态下生成的，
    `ChainOutcome` 会带 `asset_manifest_locked=false` 标志，**不冒充完整人工确认链**。
    """
    from core.models import Run
    from core import storyboard_llm

    brief = (brief or "").strip()
    if not brief:
        raise GenerationError("brief_missing", "一句话创意不能为空")
    if len(brief) > MAX_BRIEF_CHARS:
        raise GenerationError("brief_too_long", "一句话创意超过 %d 字上限" % MAX_BRIEF_CHARS)

    root = Path(__file__).resolve().parents[3]
    cfg = storyboard_llm.vlm_config(root)
    if cfg is None:
        raise GenerationError(
            "vlm_not_configured",
            "缺少 REA_VLM_* 配置（%s/rea_video_vlm.env）⇒ 显式失败，不静默降级" % root)

    run = Run.objects.create(
        stage="P3",
        status=Run.Status.RUNNING,
        params={"project_id": project_id, "route_id": route_id,
                "target_duration_sec": target_duration_sec, "aspect_ratio": aspect_ratio},
        pipeline_key="film.original.nine_stage.v1",
        pipeline_version=1,
        definition_snapshot={},
    )

    outcomes: list[StageOutcome] = []
    upstream_payloads: dict[str, Any] = {}
    upstream_states: dict[str, str] = {}
    scene_budgets: list[float] = []
    manifest_hash = ""

    # **P5-00-B**：`BYPASSED_IMPORT` 的阶段集合（fail-closed 校验在下面）。
    bypass_by_stage: dict[str, dict] = {}
    for record in (bypass_records or []):
        stage_id = str((record or {}).get("stage") or "")
        if not stage_id:
            raise GenerationError(
                "bypass_record_invalid", "BYPASSED_IMPORT 记录缺 stage")
        if stage_id in import_anchor_mod.NEVER_BYPASSED_STAGES:
            raise GenerationError(
                "stage_never_bypassed",
                "阶段 %s 永远不得因导入而跳过（F5-9/F5-10）" % stage_id)
        if stage_id not in stages.STAGE_ORDER:
            raise GenerationError(
                "bypass_record_invalid", "BYPASSED_IMPORT 记录含未知阶段：%r" % stage_id)
        if stage_id in bypass_by_stage:
            raise GenerationError(
                "bypass_record_duplicated", "阶段 %s 有多条 BYPASSED_IMPORT 记录" % stage_id)
        bypass_by_stage[stage_id] = dict(record)

    for stage_id in stages.STAGE_ORDER:
        stage = stages.load_stage(stage_id)
        started = time.time()
        if progress:
            progress(stage_id, "start")

        if stage_id in bypass_by_stage:
            # **BYPASSED_IMPORT**：不出网、不落产物、**不锁稿**，
            # 但留可查记录（F5-14）；上游内容取自导入材料（真实正文）。
            record = dict(bypass_by_stage[stage_id])
            record.setdefault("status", "BYPASSED_IMPORT")
            record.setdefault("counts_as_lock", False)
            imported = (imported_payloads or {}).get(stage_id)
            if imported is None:
                raise GenerationError(
                    "imported_payload_missing",
                    "阶段 %s 标记 BYPASSED_IMPORT，但没有对应���导入正文" % stage_id)
            upstream_payloads[stage_id] = {
                "content_hash": str(record.get("content_hash") or ""),
                "payload": imported,
            }
            upstream_states[stage_id] = "SKIPPED"
            outcomes.append(StageOutcome(
                stage=stage_id, status="bypassed_import", failures=[],
                content_hash=str(record.get("content_hash") or ""),
                elapsed_ms=int((time.time() - started) * 1000),
                bypass_record=record))
            if progress:
                progress(stage_id, "bypassed_import")
            continue

        if stage_id in skip:
            if not stage.skippable:
                raise StageGenerationError(
                    "stage_not_skippable", "阶段 %s 不可跳过" % stage_id)
            record = stages.build_skip_record(stage_id, reason="P3-06 端到端链按配置跳过",
                                             approved_by=operator)
            outcomes.append(StageOutcome(
                stage=stage_id, status="skipped", failures=[], elapsed_ms=int((time.time() - started) * 1000)))
            upstream_payloads[stage_id] = record
            upstream_states[stage_id] = "SKIPPED"
            if progress:
                progress(stage_id, "skipped")
            continue

        inputs = _stage_inputs(stage_id, project_id, upstream_payloads, run,
                               brief=brief, route_id=route_id,
                               target_duration_sec=target_duration_sec,
                               aspect_ratio=aspect_ratio,
                               constraints_by_stage=constraints_by_stage,
                               upstream_states=upstream_states)
        context = _stage_context(
            stage_id, brief=brief, project_id=project_id, route_id=route_id,
            target_duration_sec=target_duration_sec, aspect_ratio=aspect_ratio,
            upstream_payloads=upstream_payloads, scene_budgets=scene_budgets,
            max_line_duration_sec=max_line_duration_sec, manifest_hash=manifest_hash,
            s05_hash_before=upstream_payloads.get("S05", {}).get("content_hash"),
            constraints_by_stage=constraints_by_stage)

        cons = None
        raw_cons = (constraints_by_stage or {}).get(stage_id)
        if raw_cons:
            cons = constraints.StageConstraints(
                stage=stage_id, items=dict(raw_cons), saved=True,
                source="manual", route_id=route_id)

        outcome = generate_stage(
            project_id=project_id, stage_id=stage_id, brief=brief, context=context,
            run=run,
            artifact_path="out/projects/%s/stages/%s.json" % (project_id, stage_id),
            cfg=cfg, constraints_obj=cons, canaries=canaries,
            operator=operator)
        outcomes.append(outcome)
        manifest_hash = outcome.manifest_hash

        upstream_payloads[stage_id] = {
            "content_hash": outcome.content_hash,
            "payload": _read_payload(run, outcome.artifact_id),
        }
        upstream_states[stage_id] = "LOCKED"
        if stage_id == "S04":
            scene_budgets = _scene_budgets(upstream_payloads[stage_id]["payload"])

        if progress:
            progress(stage_id, "generated")

    # ShotPackage（S09 产物）
    s09 = upstream_payloads.get("S09") or {}
    s09_payload = s09.get("payload") or {}
    package, shot_hash = build_shot_package(
        project_id=project_id,
        toonflow_project_id=toonflow_project_id or project_id,
        shots=(s09_payload.get("shots") or []),
        context_manifest_hash=manifest_hash,
        target_pipeline_version="film.original.nine_stage.v1",
        fps=int(fps),
        aspect=str(aspect_ratio),
        validators=[{
            "validator_id": "shotpackage.shape.v1", "version": "1", "passed": True,
            "detail": "P3-06 九阶段端到端产出",
        }, {
            "validator_id": "shotpackage.source_mode.v1", "version": "1", "passed": True,
            "detail": "包级与镜头级 source_mode 一致（original）",
        }])
    problems = validate_shot_package(package)
    if problems:
        raise StageGenerationError("shot_package_invalid", "；".join(problems))

    return ChainOutcome(
        project_id=project_id,
        run_id=run.id,
        brief=brief,
        stages=outcomes,
        shot_package=package,
        shot_package_hash=shot_hash,
        total_llm_calls=sum(s.llm_calls for s in outcomes),
        total_canary_hits=[h for s in outcomes for h in s.canary_hits],
        bypass_records=[s.bypass_record for s in outcomes if s.bypass_record],
        import_anchor=(import_anchor.as_dict() if import_anchor is not None else None),
    )


def _read_payload(run, artifact_id: int) -> dict:
    from core.models import Artifact
    art = Artifact.objects.filter(pk=artifact_id).first()
    if art is None:
        return {}
    meta = art.meta if isinstance(art.meta, dict) else {}
    payload = meta.get("payload")
    return payload if isinstance(payload, dict) else {}


def _scene_budgets(s04_payload: dict) -> list[float]:
    out = []
    for sc in (s04_payload or {}).get("scenes") or []:
        if isinstance(sc, dict):
            b = sc.get("duration_budget_sec")
            if isinstance(b, (int, float)) and not isinstance(b, bool):
                out.append(float(b))
    return out


def _scene_initial_estimates(s08_payload: dict) -> dict[str, float]:
    """「05 初估」—— 成稿后按**准确对白**复核出来的每场时长（**按 scene_id 索引**）。

    == 数据来源与口径 ==
    洋子口径：「05 成稿后按准确对白和动作复核」。我方 S05 的剧本本身**不带**每场时长，
    但 **S08 ACTING 的逐句 `natural_duration_sec`** 就是按锁定台词算出的自然时长
    ⇒ 把 S08 的每场台词自然时长求和，就是「按准确对白复核」的时长。
    动作时间未在 S08 逐句给出 ⇒ 这里**只算台词时间**，不臆造动作时间。

    ⚠️ **必须按 scene_id 索引**：S08 只覆盖「需要表演的场次」（此项目 3 场），
    而 S04 有全部场次（4 场）⇒ **按下标对应会错位**（此项目已实测）。
    """
    out: dict[str, float] = {}
    scenes = (s08_payload or {}).get("scenes")
    if not isinstance(scenes, list):
        perf = (s08_payload or {}).get("performance_design")
        scenes = perf.get("scenes") if isinstance(perf, dict) else []
    for sc in scenes or []:
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("scene_id") or "")
        if not sid:
            continue
        total = 0.0
        lines = sc.get("lines")
        if isinstance(lines, list):
            for ln in lines:
                if not isinstance(ln, dict):
                    continue
                dur = ln.get("natural_duration_sec")
                if isinstance(dur, (int, float)) and not isinstance(dur, bool):
                    total += float(dur)
        out[sid] = round(total, 2)
    return out


def _scene_timing_basis(s04_payload: dict, s08_payload: dict) -> list[dict]:
    """时长复核链的**依据表**（按 scene_id 配对 S04 预算与 S08 台词自然时长）。

    == 为什么必须按 scene_id 配对 ==
    S04 有**全部**场次，S08 只覆盖**需要表演设计的**场次 ⇒ 两者场次数可以不同
    （此项目：S04 四场、S08 三场）⇒ 任何「按下标对齐」的做法都会错位。
    """
    budgets: dict[str, float] = {}
    for sc in (s04_payload or {}).get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("scene_id") or "")
        value = sc.get("duration_budget_sec")
        if sid and isinstance(value, (int, float)) and not isinstance(value, bool):
            budgets[sid] = float(value)
    initials = _scene_initial_estimates(s08_payload)
    rows: list[dict] = []
    for sid in sorted(set(budgets) | set(initials)):
        rows.append({
            "scene_id": sid,
            "budget_sec": budgets.get(sid),
            "initial_sec": initials.get(sid),
        })
    return rows


def _stage_inputs(stage_id: str, project_id: str, upstream: dict, run,
                  *, brief: str, route_id: str, target_duration_sec: int,
                  aspect_ratio: str, constraints_by_stage: dict | None = None,
                  upstream_states: dict | None = None) -> dict:
    """组装该阶段的 `required_inputs`（缺一即拒绝 —— fail-closed）。

    ⚠️ `check_required_inputs` 把**空数组**也判为「为空」⇒ 拒绝。所以
    「本次没有知识库选片 / 没有阶段约束」必须表达成**一条明确的事实条目**
    （内容就是「未挂载 / 无约束」这个事实本身），**不是**编造的内容。

    `upstream_states` = 上游各阶段当前状态（`LOCKED` / `SKIPPED`）——
    `s03_state` / `s06_state` 的取值域由 P3-01 的 `required_inputs.judgeable`
    定死为 **{LOCKED, SKIPPED}**（S04 / S07 的 schema），这里给**真实状态**，
    不再硬编码 `"generated"`（那与 schema 声明的取值域矛盾）。
    """
    states = upstream_states or {}

    def _upstream_state(sid: str) -> str:
        """上游状态令牌：有锁 ⇒ LOCKED；被跳过 ⇒ SKIPPED。"""
        return str(states.get(sid) or "LOCKED")

    def _hash(sid: str) -> str:
        return str((upstream.get(sid) or {}).get("content_hash") or "")

    def _body(sid: str) -> dict:
        return (upstream.get(sid) or {}).get("payload") or {}

    if stage_id == "S01":
        return {
            "theme": brief,
            "route": route_id,
            "aspect_ratio": aspect_ratio,
            "target_duration_sec": int(target_duration_sec),
        }

    if stage_id == "S02":
        s01 = _body("S01")
        return {"s01_lock_hash": _hash("S01"),
                "protagonist_ref": str(s01.get("protagonist") or "")}

    if stage_id == "S03":
        return {"s02_lock_hash": _hash("S02"), "needs_fictional_rules": False}

    if stage_id == "S04":
        s02 = _body("S02")
        chars = s02.get("characters") or []
        return {"s03_state": _upstream_state("S03"),
                "character_list": chars,
                "route": route_id,
                "target_duration_sec": int(target_duration_sec)}

    if stage_id == "S05":
        cons = (constraints_by_stage or {}).get("S05") or {}
        return {
            "s04_lock_hash": _hash("S04"),
            "scene_outline": _body("S04"),
            # 「本次未挂载知识库」是事实，用一条事实条目表达（空数组会被 fail-closed 拒绝）
            "knowledge_selection": [{
                "entry_id": "knowledge-selection-none",
                "entry_type": "knowledge_selection",
                "selection": "none",
                "note": "本次链未挂载知识库（知识库功能属 P5-03）",
            }],
            "style_constraints": ([{
                "entry_id": "stage-constraints-S05",
                "entry_type": "stage_constraints",
                "items": dict(cons),
            }] if cons else [{
                "entry_id": "stage-constraints-none",
                "entry_type": "stage_constraints",
                "items": {},
                "note": "本次链未设置本步需求（约束功能属 P3-04 页面侧）",
            }]),
        }

    if stage_id == "S06":
        return {"s05_lock_hash": _hash("S05"), "script_ref": _hash("S05")}

    if stage_id == "S07":
        s04 = _body("S04")
        return {"s06_state": _upstream_state("S06"),
                "character_list": (_body("S02").get("characters") or []),
                "scene_outline": s04}

    if stage_id == "S08":
        s07 = _body("S07")
        manifest = s07.get("asset_manifest") if isinstance(s07.get("asset_manifest"), dict) else {}
        return {"s05_lock_hash": _hash("S05"),
                "asset_manifest_locked": manifest or {"locked": False, "entries": []}}

    if stage_id == "S09":
        s07 = _body("S07")
        manifest = s07.get("asset_manifest") if isinstance(s07.get("asset_manifest"), dict) else {}
        return {"s08_lock_hash": _hash("S08"),
                "asset_manifest_locked": manifest or {"locked": False, "entries": []},
                "performance_design": _body("S08")}

    return {}


def _imported_materials(upstream_payloads: dict) -> dict[str, dict]:
    """从上游载荷里挑出「**由导入材料代替**」的阶段及其作者原文。

    （A1 · 2026-12-13）上游载荷里 `status == "BYPASSED_IMPORT"` 的那些，
    其 `payload` 是「导入材料信封」（见 `generate_stage_for_api` 的上游读取路径）。

    返回 `{batch_id: {"text", "source_path", "content_hash", "stages"}}` —— 空字典 = 没有导入材料。
    """
    out: dict[str, dict] = {}
    for sid, entry in (upstream_payloads or {}).items():
        body = (entry or {}).get("payload")
        if not isinstance(body, dict):
            continue
        if str(body.get("status") or "") != "BYPASSED_IMPORT":
            continue
        text = str(body.get("imported_text") or "")
        if not text.strip():
            continue
        batch = str(body.get("anchor_id") or "") or ("import-%s" % (body.get("content_hash") or "")[:12])
        item = out.setdefault(batch, {
            "text": text,
            "source_path": str(body.get("source_path") or ""),
            "content_hash": str(body.get("content_hash") or ""),
            "stages": [],
        })
        if str(sid) not in item["stages"]:
            item["stages"].append(str(sid))
    return out


def _merge_imported_materials(*groups: dict | None) -> dict[str, dict]:
    """合并多份「导入材料」视图（同一批次按 `content_hash` 去重）。"""
    out: dict[str, dict] = {}
    for group in groups:
        for batch_id, item in (group or {}).items():
            key = batch_id or ("import-%s" % (item.get("content_hash") or "")[:12])
            target = out.setdefault(key, {
                "text": item.get("text") or "",
                "source_path": item.get("source_path") or "",
                "content_hash": item.get("content_hash") or "",
                "approved_by": item.get("approved_by") or "",
                "stages": [],
            })
            for stage_id in (item.get("stages") or []):
                if stage_id not in target["stages"]:
                    target["stages"].append(stage_id)
    return out


def _s05_dialogue_rows(upstream_payloads: dict) -> list[tuple[str, str, str, str]]:
    """上游 S05 的台词行摊平：`(scene_id, line_id, character, line)`。

    模型会用**资产编号**（`SC-S07-01`）当 `scene_id`/`line_id`，并把 `dialogue` 留空
    —— 它没把「S05 的 dialogue 行」与「S08 的 lines 行」对上。
    摊平后每个待引用的元素是**一行独立文本**，对应关系一眼可见。
    """
    rows: list[tuple[str, str, str, str]] = []
    s05_payload = (upstream_payloads.get("S05") or {}).get("payload") or {}
    for scene in s05_payload.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("scene_id") or "")
        for line in scene.get("dialogue") or []:
            if not isinstance(line, dict):
                continue
            rows.append((
                scene_id,
                str(line.get("line_id") or ""),
                str(line.get("character") or ""),
                str(line.get("line") or ""),
            ))
    return rows


def _mark_session_drafted(project_id: str, stage_id: str, artifact_id: int,
                          context: dict) -> None:
    """出稿成功后把该阶段会话标为「已出稿」（**失败静默忽略**）。

    ⚠️ 会话状态**不是创作事实**：写不进去不能拖垮出稿（产物已落库、事实已成立）。
    """
    try:
        from . import stage_sessions as sessions_mod

        sessions_mod.record_draft(
            project_id, stage_id,
            artifact_id=artifact_id,
            instruction=str(context.get("instruction") or context.get("brief") or ""),
            positioning=str(context.get("positioning") or "") or None)
    except Exception:  # noqa: BLE001 —— 状态写失败不影响创作事实
        logger.warning("stage session mark_drafted failed: %s/%s", project_id, stage_id)


def _project_positioning(project_id: str) -> str:
    """项目级**作品定位**（A–E；没设过 ⇒ 空串）。

    取值来自 `agent_routing.positioning`（既有 meta key，批次 B 不新增）。
    """
    try:
        from . import agent_state as agent_state_mod

        state = agent_state_mod.agent_state(project_id)
    except Exception:  # noqa: BLE001 —— 读不到就当没设过（不阻断出稿）
        return ""
    routing = state.get("routing") or {}
    value = str(routing.get("positioning") or "").strip().upper()
    return value if value in ("A", "B", "C", "D", "E") else ""


def _stage_draft_for_revision(project_id: str, stage_id: str) -> dict | None:
    """取当前阶段**最新可用稿**（锁稿优先，未锁草稿也可）供「在这份稿上修改」。"""
    artifact = revisions.latest_stage_artifact(project_id, stage_id)
    if artifact is None:
        return None
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    payload = meta.get("payload")
    if not isinstance(payload, dict) or not payload:
        return None
    return {
        "artifact_id": artifact.id,
        "revision": artifact.revision,
        "content_hash": artifact.checksum,
        "payload": payload,
    }


def _stage_session(project_id: str, stage_id: str) -> dict:
    """某阶段的**对齐会话**（作者已拍板的决定 + 讨论历史；没有 ⇒ 空结构）。"""
    try:
        from . import stage_sessions as sessions_mod

        return sessions_mod.read_session(project_id, stage_id)
    except Exception:  # noqa: BLE001 —— 读不到就当没有（不阻断出稿）
        return {}


def _stage_context(stage_id: str, *, brief: str, project_id: str, route_id: str,
                   target_duration_sec: int, aspect_ratio: str, upstream_payloads: dict,
                   scene_budgets: list, max_line_duration_sec: float,
                   manifest_hash: str, s05_hash_before: str,
                   constraints_by_stage: dict | None = None,
                   instruction: str = "") -> dict:
    """组装语义层需要的 `context`（路由约束等 —— **不做默认值兜底**）。"""
    ctx = {
        "brief": brief,
        "instruction": instruction,
        "project_id": project_id,
        "route_id": route_id,
        "route_target_duration_sec": int(target_duration_sec),
        "aspect_ratio": aspect_ratio,
        "max_line_duration_sec": float(max_line_duration_sec),
        "scene_budgets": list(scene_budgets or []),
        "constraints": dict((constraints_by_stage or {}).get(stage_id) or {}),
        # **P3**：项目**显式切过**的协作档位（空串 = 没切过 ⇒ 提示词逐字不变）。
        "cooperation_mode": workbench_api.explicit_cooperation_mode(project_id),
        # **P5-03 / C6**：作者已勾选的参考方法 **id**（未勾选 ⇒ 空列表 ⇒ 提示词逐字不变）。
        "knowledge_picks": workbench_api.knowledge_picks(project_id),
        # **P5-01 / T-11**：作者**逐阶段**勾选的技能编号（未勾选 ⇒ 空对象 ⇒ 提示词逐字不变）。
        "skill_selection": workbench_api.skill_selection(project_id),
        # **批次 B**：作品定位（A–E）与该阶段的**对齐会话**（作者已拍板的决定）。
        # ⚠️ 两者都是**只读注入**：没设过 ⇒ 空串/空结构 ⇒ 行为不变。
        "positioning": _project_positioning(project_id),
        "session": _stage_session(project_id, stage_id),
        # **修改当前稿**：有修改指令时，把当前稿（含未锁草稿）放进提示词。
        "current_draft": (_stage_draft_for_revision(project_id, stage_id)
                          if str(instruction or "").strip() else None),
    }
    if stage_id == "S03":
        ctx["skipped"] = False
    if stage_id == "S06":
        ctx["s05_hash_before"] = s05_hash_before
        ctx["s05_hash_after"] = s05_hash_before
    if stage_id == "S07":
        ctx["asset_manifest_locked"] = False
    # **S08 台词逐字守卫**（A2 · 参考侧口径已取证）：
    # 上游 S05 的台词行摊平成**一行一个待引用元素**，供
    #   ① 提示词的「S05 剧本台词引用表」，
    #   ② 语义层的 `S08-DIALOGUE-VERBATIM`（逐字核对，改写即拒）
    # 两条路径（单阶段出稿 / 全链）**共用**这一个来源 ⇒ 不出现「提示词有表、守卫没表」的错位。
    if stage_id == "S08":
        ctx["s05_dialogue_rows"] = _s05_dialogue_rows(upstream_payloads)
    # **A1（2026-12-13）**：上游若被**导入材料代替**（`BYPASSED_IMPORT`），
    # 把**作者原文**单列一份给提示词。
    # ⚠️ 为什么不能靠「上游锁稿产物」那一段带进去：那一段的内容来自
    # `collect_locked_context` 的**当前有效锁**（`CreativeLock`）——
    # 导入材料**没有锁**（F5-12：导入 ≠ 采用，不伪造绿勾）⇒
    # 硬塞进锁稿链就是伪造绿勾 ⇒ **只能单列一个区块**。
    # **A10（2026-12-13）**：导入的原文是**项目级的事实来源** —— 不只是
    # 「那个被 bypass 的阶段的上游」⇒ **每个**阶段都该看到它
    # （否则 S02/S04 拿不到作者原文，产出的角色圣经/分场大纲就不是作者那本戏的）。
    ctx["imported_materials"] = _merge_imported_materials(
        _imported_materials(upstream_payloads),
        revisions.project_import_materials(project_id),
    )
    # **P5-00-A**：消费资产的阶段把**已选用资产**写进真实 payload ——
    # 清单负责可审计，payload 负责生效（两者同源：同一份 AssetSelection）。
    # 只含 identity/revision/hash 元数据，**不含 prompt 正文与图片字节**。
    if stage_id in asset_context.ASSET_CONSUMING_STAGES:
        ctx["asset_bindings"] = asset_context.asset_bindings_for_payload(project_id)
    # **S09 的已采用图像资产**（洋子口径：镜头清单要写「使用的 07 Lira 资产与版本」
    # 与「素材方式及真实职责；使用图片时写实际 ID」）。
    # == 为什么必须注入 ==
    # 此前提示词**没有给模型看真实资产**，模型只能写「没有实际采用图片」⇒
    # 交付稿第六节与实际已采用的资产（含分镜图）**相互矛盾**，
    # 逐镜也写不出「本镜用哪张分镜图、什么职责」。
    if stage_id == "S09":
        ctx["adopted_assets"] = _adopted_assets_for_stage(project_id)
    return ctx


def _adopted_assets_for_stage(project_id: str) -> list[dict]:
    """项目**已采用**的图像资产（含场次归属与图片路径）。

    == 两个来源各管一半 ==
    * ``AssetIdentity`` / ``AssetSelection``（DB）⇒ **已采用**与**图片在哪**；
    * S07 锁稿的 ``asset_manifest.entries[]`` ⇒ **场次归属**
      （DB 的 ``identity.meta`` 里没有场次，实测 liantiao01 全部为空）。

    场次归属决定「这张图属于哪一镜」—— 没有它，分镜图就挂不到镜头上。
    清单的分类已按正文修正（分镜图不会再被当成道具）。
    """
    from . import cinedance_assets as ca

    return ca.adopted_assets_with_manifest(project_id)


def _build_reference_map(adopted: list[dict]) -> dict:
    """兼容入口：构造 `reference_map`（实现已移到 `cinedance_assets`）。"""
    from . import cinedance_assets as ca

    return ca.build_reference_map_from_assets(adopted)
