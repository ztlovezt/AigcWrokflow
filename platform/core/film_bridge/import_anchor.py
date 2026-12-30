"""P3-05：ImportAnchor 与 T1 输入登记。

== 冻结口径 ==

`docs/contract/P3-FREEZE.md` §4（F5-1 … F5-15）。

== 边界（**不越界抢做 P4**）==

| 不覆盖 | 归属 |
|---|---|
| 资产身份/版本/选用模型（AssetIdentity / AssetRevision / AssetSelection） | **P4-01** |
| 首图自动候选 + AssetManifest 人工锁（D10）与资产库页面 | **P4-02 / P4-08** |
| T1 brief → T6、T1/已有拆解 → T5 remake 的双入口接线 | **P4-09** |
| 资产实际入库与批次生成 | **P4** |

本模块只做**锚点、映射、批准与登记**。

== 锚点存在哪里（零迁移）==

锚点是**登记物**，不是产物。它落在 `Artifact.meta["import_anchor"]`
（`Artifact.type = "raw"`），与既有登记物同一套载体 —— **不新增模型、不新增迁移**，
**生产库结构零变更**。`Artifact.checksum` 存**原文**的 sha256（F5-1 / F5-13），
`Artifact.path` 存**相对**路径。

== 三条硬纪律 ==

* **F5-12 不伪造绿勾**：导入**不等于**用户采用。锚点登记**不**创建锁稿，
  采用仍走 P2-06 的 `lock_draft`（由真实用户确认触发）。
* **F5-13 不改原文字节**：原文**只读**；任何修订走正常阶段链产生新 revision。
* **F5-14 不静默跳过**：`BYPASSED_IMPORT` 必须**留记录**（来源 + 理由 + 批准）。

== `BYPASSED_IMPORT` 的适用范围（F5-8 … F5-11）==

| 阶段 | 处置 |
|---|---|
| **S01 / S02 / S04** | 标 `BYPASSED_IMPORT`（跳过 AI 出稿，直接进入已有内容） |
| **S05** | **不跳过** —— 正式剧本仍走阶段校验与锁稿 |
| **S06 / S09** | 不在 `BYPASSED_IMPORT` 范围 |
| **S08** | **不跳过** —— 表演设计必须真实产出 |
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Any

from core.models import Artifact, Run

from . import stages

logger = logging.getLogger(__name__)

#: `Artifact.meta` 里承载锚点的命名空间。
ANCHOR_KEY = "import_anchor"

#: 承载 `BYPASSED_IMPORT` 阶段记录的 `Artifact.type`（**与跳过记录分开** ——
#: 「因导入而跳过」与「被用户跳过」是两种不同事实，读取路径不得互相冒充）。
BYPASS_ARTIFACT_TYPE = "film_stage_bypass"

#: `Artifact.meta` 里承载 `BYPASSED_IMPORT` 记录的键。
BYPASS_RECORD_KEY = "bypass_record"

#: 导入正文在记录里的键（下游出稿的**事实来源**）。
IMPORTED_TEXT_KEY = "imported_text"

#: 输入种类。
INPUT_KINDS = ("existing_script", "existing_asset", "t1_brief")

#: 允许标 `BYPASSED_IMPORT` 的阶段（F5-8）。
BYPASSED_STAGES = ("S01", "S02", "S04")

#: **不得**因导入而跳过的阶段（F5-9 / F5-10）。
NEVER_BYPASSED_STAGES = ("S05", "S08")


class ImportAnchorError(Exception):
    """锚点登记错误（fail-closed）。"""


@dataclass(frozen=True)
class ImportAnchor:
    """一条输入登记锚点。"""

    anchor_id: str
    #: `existing_script` / `existing_asset` / `t1_brief`。
    input_kind: str
    #: 原文的**相对**路径（相对工作区根；跨机可复现）。
    source_path: str
    #: 原文的 sha256（F5-1 / F5-13）。
    content_hash: str
    #: 来源标识（谁提供的）。
    source: str
    #: 来源版本（T1 brief **必须**有版本，F5-3）。
    source_version: str = ""
    #: 阶段映射（如 `{"S05": "script.md"}`）。
    mapping: dict[str, str] | None = None
    #: 批准人 + 批准时间（**真实批准**，不伪造，F5-12）。
    approved_by: str = ""
    approved_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "input_kind": self.input_kind,
            "source_path": self.source_path,
            "content_hash": self.content_hash,
            "source": self.source,
            "source_version": self.source_version,
            "mapping": dict(self.mapping or {}),
            "approved_by": self.approved_by,
            "approved_at": self.approved_at,
        }


def sha256_of_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def bypassed_stages(input_kind: str) -> list[str]:
    """该输入种类允许标 `BYPASSED_IMPORT` 的阶段。

    * 已有剧本 / 已有资产 ⇒ **S01 / S02 / S04**（F5-8）；
    * T1 brief ⇒ **不**跳过任何阶段（brief 是**需求**，不是成稿）。
    """
    if input_kind not in INPUT_KINDS:
        raise ImportAnchorError("未知输入种类：%r（合法：%s）" % (input_kind, ", ".join(INPUT_KINDS)))
    if input_kind == "t1_brief":
        return []
    return list(BYPASSED_STAGES)


def never_bypassed_stages() -> list[str]:
    """**永远不得**因导入而跳过的阶段（F5-9 / F5-10）。"""
    return list(NEVER_BYPASSED_STAGES)


def build_anchor(input_kind: str, *, source_path: str, raw: bytes,
                 source: str, source_version: str = "",
                 mapping: dict[str, str] | None = None,
                 approved_by: str = "", approved_at: str = "",
                 anchor_id: str = "") -> ImportAnchor:
    """构造锚点 —— **fail-closed**：缺关键项即拒绝。

    * `raw` 必须是**真实样本的字节**（F5-1：hash 由真实字节算出，
      **不是**检查字段存在）；
    * `approved_by` **必填**（F5-12：批准必须真实，不伪造）；
    * `t1_brief` **必须**有 `source_version`（F5-3）。
    """
    if input_kind not in INPUT_KINDS:
        raise ImportAnchorError("未知输入种类：%r" % input_kind)
    if not (source_path or "").strip():
        raise ImportAnchorError("source_path 不能为空")
    if not raw:
        raise ImportAnchorError("原文字节不能为空（不接受空样本）")
    if not (source or "").strip():
        raise ImportAnchorError("source 不能为空")
    if not (approved_by or "").strip():
        raise ImportAnchorError("approved_by 不能为空 —— 导入必须留真实批准，不伪造绿勾")
    if input_kind == "t1_brief" and not (source_version or "").strip():
        raise ImportAnchorError("T1 brief 必须有 source_version（F5-3）")
    if mapping:
        for stage in mapping:
            if stage not in stages.STAGE_ORDER:
                raise ImportAnchorError("映射含未知阶段：%r" % stage)
            # 注：mapping 表示「哪个阶段的**输入内容**来自这份锚点」，
            # **不是**「跳过哪个阶段」。因此 S05/S08 **允许**被映射
            # （内容来自导入，但仍走阶段校验与锁稿），
            # 「不得跳过」只作用于 `bypassed_stages()` / `build_bypass_records()`。
    return ImportAnchor(
        anchor_id=anchor_id or ("anchor-%s-%s" % (input_kind, sha256_of_bytes(raw)[:12])),
        input_kind=input_kind,
        source_path=source_path,
        content_hash=sha256_of_bytes(raw),
        source=source,
        source_version=source_version,
        mapping=dict(mapping or {}),
        approved_by=approved_by,
        approved_at=approved_at,
    )


def register_anchor(run: Run, anchor: ImportAnchor) -> Artifact:
    """把锚点登记成一条 `Artifact`（type=raw）。

    **不创建锁稿**（F5-12）：采用仍走 P2-06 的 `lock_draft`，由真实用户确认触发。
    """
    meta = {ANCHOR_KEY: anchor.as_dict()}
    return Artifact.objects.create(
        run=run,
        type="raw",
        path=anchor.source_path,
        checksum=anchor.content_hash,
        meta=meta,
        status="OK",
    )


def read_anchor(artifact: Artifact) -> ImportAnchor | None:
    """从登记物读回锚点。"""
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    raw = meta.get(ANCHOR_KEY)
    if not isinstance(raw, dict):
        return None
    return ImportAnchor(
        anchor_id=str(raw.get("anchor_id") or ""),
        input_kind=str(raw.get("input_kind") or ""),
        source_path=str(raw.get("source_path") or ""),
        content_hash=str(raw.get("content_hash") or ""),
        source=str(raw.get("source") or ""),
        source_version=str(raw.get("source_version") or ""),
        mapping=dict(raw.get("mapping") or {}),
        approved_by=str(raw.get("approved_by") or ""),
        approved_at=str(raw.get("approved_at") or ""),
    )


def verify_anchor_bytes(anchor: ImportAnchor, raw: bytes) -> bool:
    """**真实样本**核验：重新读到的字节与登记时的 hash 必须一致（F5-13）。

    这是「**用真实样本核验 byte/hash**」而不是「检查字段存在」的关键一步。
    """
    return anchor.content_hash == sha256_of_bytes(raw)


def build_bypass_records(anchor: ImportAnchor, *, reason: str) -> list[dict[str, Any]]:
    """构造 `BYPASSED_IMPORT` 的**可查记录**（F5-14：不静默跳过）。

    与 S03/S06 的 `SKIPPED` 记录**同构**：状态 + 理由 + 批准人。
    """
    if not (reason or "").strip():
        raise ImportAnchorError("BYPASSED_IMPORT 必须留理由（F5-14）")
    records = []
    for stage in bypassed_stages(anchor.input_kind):
        if stage in NEVER_BYPASSED_STAGES:
            # 防御性断言：S05/S08 **永远不得**出现在 BYPASSED_IMPORT 记录里
            raise ImportAnchorError(
                "阶段 %s 不得因导入而跳过（F5-9/F5-10）" % stage)
        records.append({
            "stage": stage,
            "status": "BYPASSED_IMPORT",
            "reason": reason,
            "approved_by": anchor.approved_by,
            "approved_at": anchor.approved_at,
            "anchor_id": anchor.anchor_id,
            "source_path": anchor.source_path,
            "content_hash": anchor.content_hash,
            "counts_as_lock": False,
        })
    return records


def persist_bypass_records(*, run: Run, project_id: str, anchor: ImportAnchor,
                           records: list[dict[str, Any]], imported_text: str) -> list[Artifact]:
    """把 `BYPASSED_IMPORT` 记录**落库**（A1 · 2026-12-13）。

    == 为什么必须落库 ==
    导入接口此前**只把记录放进 HTTP 响应**（`bypass_records`）⇒ 下游出稿流程
    翻不到任何记录 ⇒ 「导入起步材料」后 S05 出稿仍被 `upstream_not_locked` 拦住。
    （`generate_chain` 的 bypass 分支虽然实现了，但**没有任何调用方** ⇒ 全链也接不上。）

    == 落库形态（**零迁移**）==
    `Artifact(type="film_stage_bypass")` + `meta["bypass_record"]` ——
    与 `SKIPPED` 记录（`film_stage_skip`）**同一套载体**，只是**类型不同** ⇒
    两条读取路径互不冒充。**不新增模型、不新增迁移**（H1 保持）。

    == 导入正文 ==
    锚点只存 sha256 与相对路径（**不复制原文**），而默认路径 `incoming/<kind>.txt`
    往往是**占位路径**（文件并不在磁盘上）⇒ 正文必须**随记录一起落库**，
    否则下游拿不到「作者原文」这一事实来源 ⇒ S05 会「无米下锅」。
    记录里带 `imported_text`（**逐字原文，不改一个字节**）。

    == 硬约束 ==
    * `S05` / `S08` **永不得**出现在 `BYPASSED_IMPORT` 记录里（F5-9 / F5-10）——
      落库前再断言一次（fail-closed），不依赖上游已检过；
    * **不建锁稿**：导入 ≠ 采用（F5-12）。
    """
    from core.models import Artifact

    text = imported_text if isinstance(imported_text, str) else ""
    if not text.strip():
        raise ImportAnchorError(
            "导入正文为空 —— BYPASSED_IMPORT 必须带作者原文（否则下游无事实来源）")

    out: list[Artifact] = []
    for record in records or []:
        stage_id = str((record or {}).get("stage") or "")
        if not stage_id:
            raise ImportAnchorError("BYPASSED_IMPORT 记录缺 stage")
        if stage_id in NEVER_BYPASSED_STAGES:
            raise ImportAnchorError(
                "阶段 %s 不得因导入而跳过（F5-9/F5-10）" % stage_id)
        if stage_id not in stages.STAGE_ORDER:
            raise ImportAnchorError("BYPASSED_IMPORT 记录含未知阶段：%r" % stage_id)
        payload = dict(record)
        payload[IMPORTED_TEXT_KEY] = text
        payload.setdefault("content_hash", anchor.content_hash)
        payload.setdefault("source_path", anchor.source_path)
        meta = {
            BYPASS_RECORD_KEY: payload,
            "stage": stage_id,
            "project_id": project_id,
            "anchor_id": anchor.anchor_id,
        }
        out.append(Artifact.objects.create(
            run=run,
            type=BYPASS_ARTIFACT_TYPE,
            path="out/projects/%s/stages/%s.bypass.json" % (project_id, stage_id),
            schema_version="film.stage.bypass.v1",
            checksum=anchor.content_hash,
            material_class="public",
            status="ok",
            scoring_path="A",
            meta=meta,
        ))
    return out


def import_entry_contract() -> dict[str, Any]:
    """**真实导入入口契约**（供 P3-09 集成；F5-2 的映射口径）。

    页面**只读**这些事实，**不**自行判定「已完成 / 已锁稿」。
    """
    return {
        "anchor_key": ANCHOR_KEY,
        "input_kinds": list(INPUT_KINDS),
        "bypassed_stages": list(BYPASSED_STAGES),
        "never_bypassed_stages": list(NEVER_BYPASSED_STAGES),
        "fields": [
            "anchor_id", "input_kind", "source_path", "content_hash",
            "source", "source_version", "mapping", "approved_by", "approved_at",
        ],
        "immutable_source": True,
        "creates_lock": False,
        "note": "导入不创建锁稿；采用走 P2-06 lock_draft（真实用户确认）。",
    }
