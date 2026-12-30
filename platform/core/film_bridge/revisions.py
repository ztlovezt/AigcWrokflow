"""P3-02：锁稿、版本与失效传播 —— revision / stale / restore **公共接口**。

== 冻结口径 ==

`docs/contract/P3-FREEZE.md` §1（F2-1 … F2-7 + 可观测字段表）。本模块是该冻结契约的
**唯一实现点**；P3-03 / P3-04 / P3-05 / P3-09 一律**调用**这里的接口，
**不得**各自推算完成态、不得另建一套版本或失效逻辑。

== 不改 P2-06 已验收语义 ==

本模块**只调用** `lock_service` 的公开接口（`update_artifact_cas` / `restore_lock` /
`find_current_lock`），**不修改** `lock_service.py` / `db_locking.py` / `scope.py` /
`models.py` 的任何既有行为，也不新增数据库迁移 —— P2-06 的 CAS、唯一当前锁、
restore 链语义**逐字保留**。

== 状态存放在哪里（为什么不动模型）==

`stale` 是**状态**，不是**内容修订**：

* 内容修订 → `Artifact.revision + 1`（内容寻址的版本号）；
* 状态变更 → **不得** bump `revision`（否则会让下游持有的 `expected_revision` 全部失效）。

所以 `stale` 写在 `Artifact.meta["stage_state"]` 这个**专属命名空间**里，
用**条件 UPDATE**（`filter(pk=..., revision=...)`）落盘：既不改内容、也不改版本号、
更不会覆盖先提交者。

「某阶段的当前产物」**不另建表** —— 它就是该阶段 **当前锁**（`is_current=1`）指向的
Artifact，与 P2-06 的「唯一当前锁」**同源**，**不构成双写**。

== 关键口径 ==

* **F2-1** stale 的**唯一**触发源：上游阶段产物被**新 revision 取代**
  → 触发入口只有 `revise_stage_artifact()`；导航、查看、切档**都不会**产生 stale。
* **F2-2** 传播**严格向下游**，范围取 **P3-01 已定稿**的
  `stages.invalidation_plan(stage)["stale"]` —— **不另造规则**。
* **F2-3** 粒度：`(project_id, stage, artifact_revision)`。
* **F2-4** restore 生成**新 head**，旧 Artifact **不覆盖、不删除**，切回**不改历史**。
* **F2-5** 旧产物不覆盖：改稿 = 新 revision + 条件写。
* **F2-6** 批准与哈希**分离**：本模块不写 `CreativeLock`（那是 P2-06 的采用面），
  只写产物状态。
* **F2-7** S06 `counts_as_lock=false` ⇒ **不计入锁稿**、其产物不被下游**消费**；
  但 S05 改稿时 S07/S08/S09 仍按 **P3-01 的 `stale_on_change` 全标**
  （**以 P3-01 定稿为准** —— 见 `P3-FREEZE.md` §6 的口径更正记录）。
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Any

from core.models import Artifact, CreativeLock

from . import import_anchor, stages
from .lock_service import (
    LockConflict,
    LockResult,
    find_current_lock,
    restore_lock,
    update_artifact_cas,
)
from .scope import scope_key

logger = logging.getLogger(__name__)

#: `Artifact.meta` 里承载阶段状态的**专属命名空间**。
STAGE_STATE_KEY = "stage_state"

#: stale 原因的合法取值（P3-FREEZE §1 可观测字段）。
STALE_REASONS = ("upstream_revised", "route_changed", "import_replaced")


class StageArtifactBlocked(Exception):
    """下游消费被 stale 阻断（fail-closed）。

    **不放行、不兜底**：调用方必须先让上游重出稿或显式恢复。
    """

    def __init__(self, stage: str, reason: str, from_revision: int | None = None):
        self.stage = stage
        self.reason = reason
        self.from_revision = from_revision
        super().__init__(
            "阶段 %s 的当前产物已失效（reason=%s, from_revision=%s），拒绝消费"
            % (stage, reason, from_revision)
        )


@dataclass(frozen=True)
class StaleMark:
    """一次 stale 标记的结果（**可观测字段**，P3-FREEZE §1.3）。"""

    stage: str
    artifact_id: int
    artifact_revision: int
    reason: str
    from_revision: int
    blocking: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "artifact_id": self.artifact_id,
            "artifact_revision": self.artifact_revision,
            "reason": self.reason,
            "from_revision": self.from_revision,
            "blocking": self.blocking,
        }


@dataclass(frozen=True)
class ReviseResult:
    """改稿（产生新 revision）的结果。"""

    artifact: Artifact
    previous_revision: int
    new_revision: int
    stale_marks: list[StaleMark]


# ────────────────────────────────────────────────────────────── 读侧

def stage_state(artifact: Artifact | None) -> dict[str, Any]:
    """读某产物的阶段状态（无则返回空状态）。"""
    if artifact is None:
        return {"stale": False, "reason": "", "from_revision": None, "blocking": False}
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    state = meta.get(STAGE_STATE_KEY)
    if not isinstance(state, dict):
        return {"stale": False, "reason": "", "from_revision": None, "blocking": False}
    return {
        "stale": bool(state.get("stale")),
        "reason": str(state.get("reason") or ""),
        "from_revision": state.get("from_revision"),
        "blocking": bool(state.get("blocking", True)),
    }


def is_stale(artifact: Artifact | None) -> bool:
    return bool(stage_state(artifact)["stale"])


def is_blocking(artifact: Artifact | None) -> bool:
    """是否阻断下游消费。"""
    state = stage_state(artifact)
    return bool(state["stale"]) and bool(state["blocking"])


def current_stage_artifact(project_id: str, stage: str) -> Artifact | None:
    """取某阶段**当前**产物（经 P2-06 的「唯一当前锁」）。

    没有锁 ⇒ 返回 None（**不兜底、不回退到历史版本**）。

    ⚠️ **不认 SKIPPED**：跳过**不产生锁稿**（见 `stages.build_skip_record`），
    所以被跳过的阶段在这里**恒为 None** —— 这是**设计**，不是 bug。
    要读跳过记录请用 `current_skipped_record`（**另一条读取路径**）。
    """
    lock = find_current_lock(project_id, stage)
    if lock is None:
        return None
    return lock.artifact


def latest_stage_artifact(project_id: str, stage: str) -> Artifact | None:
    """取某阶段**最新可用产物**（当前锁优先，未锁则取最新草稿）。

    与 `current_stage_artifact` 的区别：
    * `current_stage_artifact` 只认**当前锁**（用于完成态 / 锁稿链）；
    * 本函数额外允许**未采用草稿**，用于「在现有稿基础上继续修改」的上下文。
    **不改变**锁稿、跳过、采用或完成态语义。
    """
    current = current_stage_artifact(project_id, stage)
    if current is not None:
        return current
    for art in Artifact.objects.filter(type="film_stage").order_by("-id"):
        meta = art.meta if isinstance(art.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            continue
        if str(meta.get("stage") or "") != stage:
            continue
        return art
    return None


# ─────────────────────────────────────────────── 跳过记录（SKIPPED）

#: 跳过记录在 `Artifact.type` 上的类型名 —— 与 `film_stage`（正式产物）**分开**，
#: 免得「跳过」被当成「已出稿的产物」被下游消费。
SKIP_ARTIFACT_TYPE = "film_stage_skip"

#: 跳过记录在 `Artifact.meta` 里的**专属命名空间**。
SKIP_RECORD_KEY = "skip_record"


def record_stage_skip(project_id: str, stage: str, record: dict[str, Any]) -> Artifact:
    """落一条 `SKIPPED` 阶段记录（**不建 CreativeLock**）。

    * 落库形态 = `Artifact(type="film_stage_skip")` + `meta["skip_record"]`；
    * **不写 `payload`**（跳过没有正文 —— 绝不伪造「已锁正文」）；
    * **不写 `CreativeLock`** —— 跳过不是采用，不产生绿勾（M1）；
    * 同一阶段重复跳过 ⇒ 追加新记录，**不覆盖、不删除**旧记录（只增不改）。
    """
    from core.models import Run

    meta = {
        SKIP_RECORD_KEY: dict(record),
        "stage": stage,
        "project_id": project_id,
    }
    # Artifact.run 是必填 FK ⇒ 跳过也必须挂一条 Run（只记录事实，不参与链路）。
    run = Run.objects.create(
        stage="P3",
        status=Run.Status.RUNNING,
        params={"project_id": project_id, "stage_id": stage, "skip": True},
        pipeline_key="film.original.nine_stage.v1",
        pipeline_version=1,
        definition_snapshot={},
    )
    return Artifact.objects.create(
        run=run,
        type=SKIP_ARTIFACT_TYPE,
        path="out/projects/%s/stages/%s.skip.json" % (project_id, stage),
        schema_version="film.stage.skip.v1",
        checksum="",
        material_class="public",
        status="ok",
        scoring_path="A",
        meta=meta,
    )


def current_skipped_record(project_id: str, stage: str) -> dict[str, Any] | None:
    """取该阶段**最新一条**`SKIPPED` 记录（没有 / 已失效 ⇒ None）。

    * 这是与 `current_stage_artifact` **并列**的第二条读取路径：
      跳过没有锁 ⇒ 走锁的路径永远查不到；
    * 按 `type="film_stage_skip"` + `meta.project_id` + `meta.stage` 过滤 ——
      **跨项目读不到**；
    * 取**最新一条**（同阶段重复跳过以最后一次为准）；
    * **已失效的记录不算**（`invalidated=True`）—— 见 `invalidate_skipped_records`。
    """
    latest = None
    for art in Artifact.objects.filter(type=SKIP_ARTIFACT_TYPE).order_by("-id"):
        meta = art.meta if isinstance(art.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            continue
        if str(meta.get("stage") or "") != stage:
            continue
        latest = art
        break
    if latest is None:
        return None
    meta = latest.meta if isinstance(latest.meta, dict) else {}
    record = meta.get(SKIP_RECORD_KEY)
    if not isinstance(record, dict):
        return None
    if record.get("invalidated"):
        # 失效记录**不再是有效跳过** ⇒ 视同没跳过。
        return None
    out = dict(record)
    out.setdefault("stage", meta.get("stage") or "")
    out.setdefault("project_id", meta.get("project_id") or "")
    out["artifact_id"] = latest.id
    out["skipped_at"] = latest.created_at.isoformat() if latest.created_at else ""
    return out


def current_bypass_record(project_id: str, stage: str) -> dict[str, Any] | None:
    """取该阶段**最新一条**`BYPASSED_IMPORT` 记录（没有 / 已失效 ⇒ None）。

    * 这是**第三条**读取路径（与 `current_stage_artifact` / `current_skipped_record` 并列）：
      「因导入而跳过」既没有锁稿、也不是被用户跳过 ⇒ 前两条路径永远查不到；
    * 按 `type="film_stage_bypass"` + `meta.project_id` + `meta.stage` 过滤 ——
      **跨项目读不到**（与跳过记录同口径）；
    * **与 `SKIPPED` 记录严格分开**：跳过记录不会被读成导入代替，反之亦然 ——
      两种事实的语义不同，混用会让「用户主动跳过」被误当成「作者已有材料」；
    * 记录里带 `imported_text`（作者原文）—— 下游出稿的**事实来源**；
      正文缺失时**由调用方判 fail-closed**（不在这里兜底）。
    """
    latest = None
    for art in Artifact.objects.filter(type=import_anchor.BYPASS_ARTIFACT_TYPE).order_by("-id"):
        meta = art.meta if isinstance(art.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            continue
        if str(meta.get("stage") or "") != stage:
            continue
        latest = art
        break
    if latest is None:
        return None
    meta = latest.meta if isinstance(latest.meta, dict) else {}
    record = meta.get(import_anchor.BYPASS_RECORD_KEY)
    if not isinstance(record, dict):
        return None
    if record.get("invalidated"):
        return None
    out = dict(record)
    out.setdefault("stage", meta.get("stage") or "")
    out.setdefault("project_id", meta.get("project_id") or "")
    out["artifact_id"] = latest.id
    out["bypassed_at"] = latest.created_at.isoformat() if latest.created_at else ""
    return out


def project_import_materials(project_id: str) -> dict[str, dict]:
    """项目级「**作者导入的原文**」—— 按**导入批次**（anchor）归并。

    * **A10（2026-12-13）**：导入的原文是**项目级的事实来源**，不只是
      「那个被 bypass 的阶段的上游」⇒ 提示词里**每个**阶段都该看到它
      （否则 S02/S04 拿不到作者原文，产出的角色圣经/分场大纲就不是作者那本戏的）；
    * 同一批导入的多个阶段（S01/S02/S04 共用同一份原文）⇒ 按 `anchor_id` 归并，
      **同一份原文只呈现一次**；
    * 重新导入 ⇒ 新的一批 ⇒ 旧的一批仍在（**只增不改**）⇒ 但每个阶段只取
      **最新一条**记录 ⇒ 阶段维度不重复；批次维度保留历史（可审计）。
    """
    out: dict[str, dict] = {}
    for stage in stages.STAGE_ORDER:
        rec = current_bypass_record(project_id, stage)
        if not rec:
            continue
        text = str(rec.get(import_anchor.IMPORTED_TEXT_KEY) or "")
        if not text.strip():
            continue
        anchor_id = str(rec.get("anchor_id") or "") or ("import-%s" % (rec.get("content_hash") or "")[:12])
        item = out.setdefault(anchor_id, {
            "text": text,
            "source_path": str(rec.get("source_path") or ""),
            "content_hash": str(rec.get("content_hash") or ""),
            "approved_by": str(rec.get("approved_by") or ""),
            "stages": [],
        })
        if stage not in item["stages"]:
            item["stages"].append(stage)
    return out


def invalidate_skipped_records(project_id: str, stages_to_invalidate: list[str], *,
                               reason: str) -> list[str]:
    """把指定阶段的**跳过记录标记为失效**（口径 b：上游改稿 ⇒ 跳过决定作废）。

    * 只**标记**（`invalidated=True` + 原因 + 时间），**不删记录、不改产物** ——
      人工闸门的留痕必须保留（只增不改，N5）；
    * 失效后 `current_skipped_record` 返回 None ⇒ 下游出稿门禁重新拦下
      （`upstream_not_locked`），用户须重新决定「跳过」还是「出稿」；
    * 同一阶段多次失效 ⇒ 只更新最新一条的有效记录。

    返回被失效的阶段列表。
    """
    touched: list[str] = []
    for stage in stages_to_invalidate:
        art = None
        for candidate in Artifact.objects.filter(type=SKIP_ARTIFACT_TYPE).order_by("-id"):
            meta = candidate.meta if isinstance(candidate.meta, dict) else {}
            if str(meta.get("project_id") or "") != project_id:
                continue
            if str(meta.get("stage") or "") != stage:
                continue
            art = candidate
            break
        if art is None:
            continue
        meta = art.meta if isinstance(art.meta, dict) else {}
        record = meta.get(SKIP_RECORD_KEY)
        if not isinstance(record, dict) or record.get("invalidated"):
            continue
        record = dict(record)
        record["invalidated"] = True
        record["invalidated_reason"] = reason
        new_meta = dict(meta)
        new_meta[SKIP_RECORD_KEY] = record
        Artifact.objects.filter(pk=art.pk, revision=art.revision).update(meta=new_meta)
        touched.append(stage)
    return touched


def is_stage_skipped(project_id: str, stage: str) -> bool:
    """该阶段是否被跳过（当前有效跳过记录存在）。"""
    return current_skipped_record(project_id, stage) is not None


# ────────────────────────────────────────────────────────────── 写侧（状态）

def _write_stage_state(artifact: Artifact, state: dict[str, Any]) -> bool:
    """写阶段状态 —— **条件 UPDATE**，不改内容、不 bump revision。

    条件含 `revision`：若期间内容被改过（版本已变），本次状态写**放弃**
    （fail-closed，不把旧版本的状态写到新内容上）。
    """
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    new_meta = dict(meta)
    new_meta[STAGE_STATE_KEY] = state
    updated = Artifact.objects.filter(
        pk=artifact.pk, revision=artifact.revision,
    ).update(meta=new_meta)
    if updated != 1:
        logger.warning("阶段状态写入放弃：Artifact#%s revision 已变", artifact.pk)
        return False
    artifact.meta = new_meta
    return True


def mark_stale(artifact: Artifact, *, reason: str, from_revision: int,
               blocking: bool = True) -> dict[str, Any]:
    """标记单个产物 stale。"""
    if reason not in STALE_REASONS:
        raise ValueError("stale_reason 非法：%r（合法：%s）" % (reason, ", ".join(STALE_REASONS)))
    state = {
        "stale": True,
        "reason": reason,
        "from_revision": from_revision,
        "blocking": bool(blocking),
    }
    if not _write_stage_state(artifact, state):
        raise LockConflict(
            LockConflict.REVISION_CONFLICT,
            "阶段状态写入冲突：Artifact#%s 的 revision 已变，未标记 stale" % artifact.pk,
        )
    return state


def clear_stale(artifact: Artifact) -> dict[str, Any]:
    """清除 stale 标记（恢复 / 重新采用后）。"""
    state = {"stale": False, "reason": "", "from_revision": None, "blocking": False}
    if not _write_stage_state(artifact, state):
        raise LockConflict(
            LockConflict.REVISION_CONFLICT,
            "阶段状态写入冲突：Artifact#%s 的 revision 已变，未清除 stale" % artifact.pk,
        )
    return state


# ────────────────────────────────────────────────────────────── 传播

def propagate_stale(project_id: str, upstream_stage: str, *,
                    reason: str, from_revision: int) -> list[StaleMark]:
    """上游改稿 ⇒ **向下游**传播 stale（F2-2 / F2-3）。

    范围取 **P3-01 已定稿**的 `invalidation_plan(upstream_stage)["stale"]`
    （S05 改稿 ⇒ S06/S07/S08/S09）。**不另造规则**。

    **同时（口径 b）**：下游若处于「已跳过」状态，其**跳过决定作废** ——
    上游变了，当初「跳过」的理由不再成立 ⇒ 该阶段重新回到「待决定」，
    下游出稿门禁会重新拦下（`upstream_not_locked`），用户须重新决定。
    跳过记录**只标记失效、不删除**（人工闸门留痕，只增不改，N5）。
    """
    if reason not in STALE_REASONS:
        raise ValueError("stale_reason 非法：%r" % reason)
    plan = stages.invalidation_plan(upstream_stage)
    marks: list[StaleMark] = []
    for stage in plan["stale"]:
        artifact = current_stage_artifact(project_id, stage)
        if artifact is None:
            # 没有产物 ⇒ 无可标（**不兜底造产物**）
            continue
        mark_stale(artifact, reason=reason, from_revision=from_revision)
        marks.append(StaleMark(
            stage=stage,
            artifact_id=artifact.pk,
            artifact_revision=artifact.revision,
            reason=reason,
            from_revision=from_revision,
            blocking=True,
        ))
    # 口径 b：下游「已跳过」的阶段，其跳过决定随上游改稿一并作废。
    #
    # ⚠️ **但「切路线」不是改稿**（2026-12-12 E2E 修 BUG-05）：
    # 跳过理由是**内容性的**（如「现实向题材，无需架空规则」）。
    # 切路线只改**画幅 / 目标时长**（`config/film/routes.json`），
    # 用户**没有改内容** ⇒ 当初跳过的理由**仍然成立** ⇒ 跳过决定**不**作废。
    # （否则一次试切路线就会把人工闸门的留痕全部推翻，用户必须逐个重新决定。）
    if reason == "route_changed":
        logger.info("切路线：不作废下游跳过决定（切路线不是改稿，内容性理由仍成立）")
        return marks
    invalidated = invalidate_skipped_records(
        project_id, list(plan["stale"]),
        reason="%s（上游 %s 改稿至 revision %s）" % (reason, upstream_stage, from_revision),
    )
    if invalidated:
        logger.info("上游改稿：stage=%s revision=%s，跳过决定作废：%s",
                    upstream_stage, from_revision, "、".join(invalidated))
    return marks


def clear_route_stale(project_id: str, *, reason: str = "route_changed") -> list[str]:
    """清除**因路线变更**造成的标脏（2026-12-12 E2E 修 BUG-05）。

    == 为什么需要 ==
    切路线会把下游标脏（`stale_reason=route_changed`）。若用户**切回原路线**，
    那些产物与原路线**重新一致** ⇒ 标脏的理由**不再成立** ⇒ 应当清除，
    否则一次误操作就要重跑 7 个阶段（不可逆）。

    == 只清这一个 reason ==
    **只**清 `reason == "route_changed"` 的标脏；`upstream_revised` /
    `import_replaced` 的标脏**一律不动**（那些是内容真的变了，清了不安全）。

    返回被清除的阶段列表。
    """
    cleared: list[str] = []
    for stage in stages.STAGE_ORDER:
        artifact = current_stage_artifact(project_id, stage)
        if artifact is None:
            continue
        state = stage_state(artifact)
        if not state["stale"] or state["reason"] != reason:
            continue
        clear_stale(artifact)
        cleared.append(stage)
    if cleared:
        logger.info("切回原路线：清除 %s 造成的标脏 %d 个阶段：%s",
                    reason, len(cleared), "、".join(cleared))
    return cleared


def revise_stage_artifact(project_id: str, stage: str, artifact: Artifact, *,
                          expected_revision: int, content_hash: str,
                          meta: dict[str, Any] | None = None,
                          operator: str = "本人", reason: str = "") -> ReviseResult:
    """**改稿** —— F2-1 的**唯一**触发入口。

    1. 调 P2-06 的 `update_artifact_cas`：内容变 → `revision + 1`，
       CAS 不符 ⇒ 409，**不覆盖先提交者**（F2-5）。
    2. 向下游传播 stale（F2-2）。

    注意：本函数**不**动锁。锁稿/解锁/恢复仍走 P2-06 的 `lock_draft` /
    `unlock_draft` / `restore_lock`（**不双写**，D2）。
    """
    previous = artifact.revision
    updated = update_artifact_cas(
        artifact,
        expected_revision=expected_revision,
        content_hash=content_hash,
        meta=meta,
    )
    if updated.revision == previous:
        raise LockConflict(
            LockConflict.REVISION_CONFLICT,
            "改稿未产生新 revision（Artifact#%s），不触发 stale 传播" % artifact.pk,
        )
    marks = propagate_stale(
        project_id, stage, reason="upstream_revised", from_revision=updated.revision,
    )
    logger.info("改稿：stage=%s artifact=%s revision %s→%s，下游标脏 %d 个",
                stage, artifact.pk, previous, updated.revision, len(marks))
    return ReviseResult(
        artifact=updated,
        previous_revision=previous,
        new_revision=updated.revision,
        stale_marks=marks,
    )


def restore_stage(project_id: str, stage: str, source_lock_id: int, *,
                  dependency_manifest_hash: str = "",
                  operator: str = "本人", reason: str = "") -> LockResult:
    """**切回历史版本**（F2-4）—— 委托 P2-06 的 `restore_lock`。

    * P2-06 负责：创建**新 head**、旧 Artifact **不覆盖、不删除**、`supersedes` 指向源行；
    * 本模块负责：恢复后**清除**该阶段当前产物的 stale 标记
      （恢复即回到一个有效版本；**不**顺带清除**其它**阶段的 stale）。
    """
    result = restore_lock(
        project_id, stage, source_lock_id,
        dependency_manifest_hash=dependency_manifest_hash,
        operator=operator,
        reason=reason,
    )
    artifact = result.lock.artifact
    if artifact is not None and is_stale(artifact):
        clear_stale(artifact)
    return result


def consume_stage_artifact(project_id: str, stage: str) -> Artifact:
    """取下游可消费的阶段产物 —— **fail-closed**。

    当前产物 stale 且 blocking ⇒ 抛 `StageArtifactBlocked`，
    **不返回历史版本、不返回空、不兜底**。
    """
    artifact = current_stage_artifact(project_id, stage)
    if artifact is None:
        raise StageArtifactBlocked(stage, "no_current_artifact")
    state = stage_state(artifact)
    if state["stale"] and state["blocking"]:
        raise StageArtifactBlocked(stage, state["reason"], state["from_revision"])
    return artifact


def stale_overview(project_id: str) -> list[dict[str, Any]]:
    """项目内全部 stale 产物的可观测投影（供 P3-09 **只读**渲染）。

    只读当前锁指向的产物；**不改任何状态**。
    """
    out: list[dict[str, Any]] = []
    for lock in CreativeLock.objects.filter(scope__startswith=scope_key(project_id, "S")):
        stage = lock.scope.split("|stage:")[-1] if "|stage:" in lock.scope else ""
        if not lock.is_current or not stage:
            continue
        artifact = lock.artifact
        state = stage_state(artifact)
        if not state["stale"]:
            continue
        out.append({
            "stage": stage,
            "artifact_id": artifact.pk,
            "artifact_revision": artifact.revision,
            "stale": True,
            "stale_reason": state["reason"],
            "stale_from_revision": state["from_revision"],
            "blocking": state["blocking"],
        })
    return out


def content_hash_of(payload: str | bytes) -> str:
    """内容寻址 hash（sha256），供 P3-05 / P3-04 复用同一口径。"""
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    return hashlib.sha256(raw).hexdigest()
