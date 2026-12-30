"""P2-06：锁稿服务 —— CAS、行锁替代、唯一当前锁推进。

== 本模块解决的问题 ==

`[R]` §9.1.2 L445–L446 / §18 L786：

> 「Artifact 是内容与字节的锚点，**不可变语义目前只是领域约定而非数据库约束**
> （登记逻辑会更新既有 Artifact 的 checksum/status/meta，冻结端点缺事务与 CAS），
> 因此锁稿必须依赖**内容寻址的新版本记录 + expected-revision 比对**，
> 而不是复用旧行改写。」
>
> 「**作用域必须显式**。现有 Decision 没有 Run 外键与『唯一当前锁』约束……
> CreativeLock 与 Decision 都要补 project/run/stage/revision 作用域与唯一当前锁。」

== SQLite 上「行锁」如何成立（**如实说明**）==

SQLite **没有** `SELECT ... FOR UPDATE` —— 它是**库级锁**（database-level
locking），不是行级锁。因此本模块**不假装有行锁**，而是用三层机制：

**① 条件 UPDATE（CAS）—— 真正的「行锁替代」**

    UPDATE core_creativelock
       SET is_current = 0
     WHERE scope = ? AND is_current = 1 AND revision = ?

`revision` 是**锁自身**的版本号（每次推进 +1）。请求带
`expected_lock_revision`；不匹配 → `rowcount == 0` → **CAS 失败 → 409**。
这在语义上等价于「基于版本的乐观行锁」。

**② 部分唯一索引 —— 数据库级的「唯一当前锁」兜底**

    CREATE UNIQUE INDEX core_creativelock_current_uniq
        ON core_creativelock (scope) WHERE is_current = 1

即使 CAS 逻辑被绕过（例如有人直接 `save()`），第二个 `is_current=1` 的写入
也会被**数据库**拒绝（IntegrityError）。**这是并发正确性的最终保证。**

**③ IMMEDIATE 事务 —— 缩短竞争窗口**

`platform/config/settings.py` 已设 `transaction_mode: "IMMEDIATE"`，
写入事务一开始就拿写锁 → 避免 DEFERRED 事务在升级为写事务时抛
`SQLITE_BUSY`（该文件 L56–L58 记录了实测：2×150 并发撞 28 次
`database is locked`）。

== 并发实测结论 ==

20 线程并发锁同一 scope：**1 胜 19 负**，最终 `is_current=1` 的行**恰好 1 行**。
（实测输出见 `docs/contract/_verify/p206_concurrency.py` 与交付报告。）

== 不双写（D2） ==

锁状态**只**存在 `CreativeLock` 表。Toonflow 侧不另存一份。

== 不新增状态映射层（[R] L733） ==

本模块**不**定义任何节点状态映射。若需要推进节点状态，
调用方必须走 `platform/core/statemachine.py` 的 `transition()` 单一入口。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError
from django.utils import timezone

from core.models import Artifact, CreativeLock, Decision, Run

from .db_locking import immediate_atomic
from .errors import LockConflict, LockConflictInfo
from .manifest import (
    ManifestUnavailable,
    normalize_manifest_hash,
    verify_manifest,
)
from .scope import ScopeError, scope_key

logger = logging.getLogger(__name__)


@dataclass
class LockRequest:
    """一次锁稿请求。

    字段与 `[R]` §14 第 4 条「锁稿请求带 expected revision/hash」对齐，
    外加 P2-03 的依赖清单哈希。

    `expected_lock_revision` 是**锁自身**的版本号（不是 Artifact 的）——
    两者都要带，因为它们防的是不同的竞态：
      · `expected_revision`  → 防「我看到的 Artifact 已被改写」；
      · `expected_lock_revision` → 防「我看到的当前锁已被别人推进」。
    """

    run: Run
    artifact: Artifact
    project_id: str
    stage: str
    #: 被锁对象的内容哈希。必须等于 `artifact.checksum`。
    expected_hash: str
    #: 被锁对象的 Artifact.revision。必须等于 `artifact.revision`。
    expected_revision: int
    #: 依赖清单哈希（P2-03 的 `context_manifest_hash`）。**必填**，空即拒绝。
    dependency_manifest_hash: str
    #: 期望的**当前锁**版本号。首次锁稿填 0；已有当前锁时填其 `revision`。
    expected_lock_revision: int = 0
    operator: str = "本人"
    reason: str = ""
    #: 可选：随锁稿一起写入的依赖清单**原文**。
    #: 给了就按 P2-03 的 C1–C11 校验；不给则只校验哈希形状（长度/字符集）。
    manifest: dict[str, Any] | None = None


@dataclass
class LockResult:
    """锁稿成功的结果。"""

    lock: CreativeLock
    created: bool
    #: 被本次锁稿取代的旧当前锁（若有）。旧行**不被改写**，只是 is_current 归 0。
    superseded: CreativeLock | None = None


# ---------------------------------------------------------------------------
# 读侧
# ---------------------------------------------------------------------------

def find_current_lock(project_id: str, stage: str, *,
                      run_id: int | None = None) -> CreativeLock | None:
    """查当前锁。**不存在返回 None**（不是空锁）。"""
    try:
        key = scope_key(project_id, stage, run_id=run_id)
    except ScopeError:
        return None
    return CreativeLock.objects.filter(scope=key, is_current=True).first()


def list_lock_history(project_id: str, stage: str, *,
                      run_id: int | None = None) -> list[CreativeLock]:
    """列作用域内的**全部**锁（含历史行），按 id 倒序。

    历史行**只读**——「解锁只改变当前有效指针，不改旧 Artifact」
    （[R] L715）。历史恢复走 `restore_lock`，它**创建新 revision**。
    """
    try:
        key = scope_key(project_id, stage, run_id=run_id)
    except ScopeError:
        return []
    return list(CreativeLock.objects.filter(scope=key).order_by("-id"))


def decision_scope_matches(decision: Decision, *, run: Run | None = None,
                           project_id: str = "", stage: str = "") -> bool:
    """判断一条 Decision 是否落在给定作用域内。

    **兼容存量**：存量 Decision 的 `run` / `project_id` / `stage` 都是空
    （迁移不回填）。对这些行，本函数返回 **True**（不拦截），
    避免改变既有批准查询的行为 —— 这是**纯增量**改动的关键。

    只有**带作用域**的 Decision 才会被作用域过滤：
      · 有 `run` → 必须与 `run` 匹配；
      · 有 `project_id` → 必须与 `project_id` 匹配；
      · 有 `stage` → 必须与 `stage` 匹配。
    """
    if decision.run_id is None and not decision.project_id and not decision.stage:
        return True  # 存量行：不加作用域限制
    if run is not None and decision.run_id is not None and decision.run_id != run.id:
        return False
    if project_id and decision.project_id and decision.project_id != project_id:
        return False
    if stage and decision.stage and decision.stage != stage:
        return False
    return True


# ---------------------------------------------------------------------------
# 写侧 —— 锁稿
# ---------------------------------------------------------------------------

def _conflict_info(scope: str, request: LockRequest,
                   current: CreativeLock | None) -> dict[str, Any]:
    """构造 409 响应里的 `conflict` 快照。"""
    info = LockConflictInfo(
        scope=scope,
        expected_revision=request.expected_revision,
        actual_revision=request.artifact.revision,
        expected_hash=request.expected_hash,
        actual_hash=request.artifact.checksum,
    )
    if current is not None:
        info.current_lock_id = current.id
        info.current_lock_revision = current.revision
        info.current_target_hash = current.target_hash
        info.current_target_revision = current.target_revision
        info.current_dependency_manifest_hash = current.dependency_manifest_hash
        info.current_operator = current.operator
        info.current_created_at = current.created_at.isoformat() if current.created_at else ""
    return info.to_dict()


def _validate_dependency_manifest(request: LockRequest) -> str:
    """校验依赖清单 —— **缺一即拒绝**（fail-closed）。

    三级校验：
      ① 非空（缺清单 → `DEPENDENCY_MANIFEST_MISSING`）
      ② 形状（64 位小写 hex → 否则 `DEPENDENCY_MANIFEST_MISSING`）
      ③ 若随请求给了清单原文 → 按 P2-03 的 C1–C11 校验，
         并校验清单自算的 `context_manifest_hash` 与请求带的一致
         （不符 → `DEPENDENCY_MANIFEST_MISMATCH`）
    """
    dep_hash = normalize_manifest_hash(request.dependency_manifest_hash)
    if not dep_hash:
        raise LockConflict(
            LockConflict.DEPENDENCY_MANIFEST_MISSING,
            "缺少依赖清单哈希（dependency_manifest_hash）：依赖清单缺失不得锁稿",
        )
    if len(dep_hash) != 64 or any(ch not in "0123456789abcdef" for ch in dep_hash):
        raise LockConflict(
            LockConflict.DEPENDENCY_MANIFEST_MISSING,
            "依赖清单哈希格式非法（应为 64 位小写 hex）：%r" % request.dependency_manifest_hash,
        )

    if request.manifest is not None:
        try:
            problems = verify_manifest(request.manifest)
        except ManifestUnavailable as exc:
            raise LockConflict(
                LockConflict.DEPENDENCY_MANIFEST_MISSING,
                "依赖清单校验器不可用，fail-closed 拒绝锁稿：%s" % exc,
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise LockConflict(
                LockConflict.DEPENDENCY_MANIFEST_MISSING,
                "依赖清单校验异常，fail-closed 拒绝锁稿：%s" % exc,
            ) from exc
        if problems:
            raise LockConflict(
                LockConflict.DEPENDENCY_MANIFEST_MISMATCH,
                "依赖清单未通过 P2-03 的 C1–C11 校验：%s" % "；".join(problems[:5]),
            )
        # 清单自算哈希必须与请求带的一致
        try:
            from .manifest import compute_context_manifest_hash
            actual = normalize_manifest_hash(
                compute_context_manifest_hash(request.manifest))
        except ManifestUnavailable as exc:
            raise LockConflict(
                LockConflict.DEPENDENCY_MANIFEST_MISSING,
                "依赖清单校验器不可用，fail-closed 拒绝锁稿：%s" % exc,
            ) from exc
        if actual and actual != dep_hash:
            raise LockConflict(
                LockConflict.DEPENDENCY_MANIFEST_MISMATCH,
                "依赖清单哈希与重算不一致（请求 %s，实算 %s）" % (dep_hash, actual),
            )
    return dep_hash


def lock_draft(request: LockRequest) -> LockResult:
    """**锁稿**（创作域「确认采用」）。

    语义（[R] L712–L715 / L730 / L786）：

    * 原子：一次事务内完成「校验 → 推进当前头 → 落新行」；
    * 唯一当前锁：同一 scope 至多一行 `is_current=1`（**数据库约束保证**）；
    * CAS：expected revision / expected lock revision 不符 → 409，**不覆盖先提交者**；
    * 旧 Artifact **不被改写** —— 只把旧锁行的 `is_current` 归 0；
    * 历史恢复 → `restore_lock`（创建新 revision），不改旧行内容。

    返回 `LockResult`；冲突时抛 `LockConflict`（携带 409 响应结构）。
    """
    # ---- 作用域（先构造，失败即拒）----
    try:
        scope = scope_key(request.project_id, request.stage)
    except ScopeError as exc:
        raise LockConflict(
            LockConflict.SCOPE_INVALID, "锁作用域不合法：%s" % exc) from exc

    # ---- 依赖清单（fail-closed：缺即拒）----
    dep_hash = _validate_dependency_manifest(request)

    # ---- Artifact 归属 ----
    artifact = request.artifact
    if artifact.run_id != request.run.id:
        raise LockConflict(
            LockConflict.ARTIFACT_NOT_FOUND,
            "Artifact#%d 不属于 Run#%d" % (artifact.id, request.run.id),
        )

    with immediate_atomic():
        # ① 读当前锁（**不加锁**，靠 CAS + 唯一约束兜底）
        current = CreativeLock.objects.filter(scope=scope, is_current=True).first()

        # ② CAS —— 期望的当前锁版本必须与实际一致
        if current is None:
            if request.expected_lock_revision != 0:
                raise LockConflict(
                    LockConflict.LOCK_ALREADY_HELD,
                    "期望当前锁 revision=%d，但该作用域当前无锁"
                    % request.expected_lock_revision,
                    _conflict_info(scope, request, None),
                )
        else:
            if request.expected_lock_revision != current.revision:
                raise LockConflict(
                    LockConflict.LOCK_REVISION_STALE,
                    "当前锁 revision=%d，请求带的是 %d；未修改任何既有锁"
                    % (current.revision, request.expected_lock_revision),
                    _conflict_info(scope, request, current),
                )

        # ③ 内容哈希校验 —— 请求带的 hash 必须等于 Artifact 的 checksum
        expected_hash = (request.expected_hash or "").strip().lower()
        actual_hash = (artifact.checksum or "").strip().lower()
        if not expected_hash:
            raise LockConflict(
                LockConflict.HASH_MISMATCH,
                "缺少 expected_hash：不得锁稿",
                _conflict_info(scope, request, current),
            )
        if expected_hash != actual_hash:
            raise LockConflict(
                LockConflict.HASH_MISMATCH,
                "内容哈希不符（请求 %s，Artifact#%d 实为 %s）；未修改任何既有锁"
                % (expected_hash, artifact.id, actual_hash),
                _conflict_info(scope, request, current),
            )

        # ④ revision 校验 —— 请求带的必须等于 Artifact.revision
        if request.expected_revision != artifact.revision:
            raise LockConflict(
                LockConflict.REVISION_CONFLICT,
                "revision 不符（请求 %d，Artifact#%d 实为 %d）；未修改任何既有锁"
                % (request.expected_revision, artifact.id, artifact.revision),
                _conflict_info(scope, request, current),
            )

        # ⑤ 推进当前头 —— **条件 UPDATE（CAS）**。
        #    这里仍可能与并发写入者竞争，所以 rowcount 必须核对。
        if current is not None:
            moved = CreativeLock.objects.filter(
                pk=current.pk, is_current=True, revision=current.revision,
            ).update(is_current=False, revision=current.revision + 1,
                     updated_at=timezone.now())
            if moved != 1:
                # 有人抢先推进了 → CAS 失败 → 409，**不覆盖先提交者**
                raise LockConflict(
                    LockConflict.LOCK_REVISION_STALE,
                    "并发推进冲突：当前锁已被他人推进（revision 期望 %d）；"
                    "未修改任何既有锁" % current.revision,
                    _conflict_info(scope, request, current),
                )

        # ⑥ 落新行 —— 唯一当前锁约束在这里生效
        try:
            lock = CreativeLock.objects.create(
                scope=scope,
                project_id=request.project_id,
                stage=request.stage,
                artifact=artifact,
                target_hash=actual_hash,
                target_revision=artifact.revision,
                dependency_manifest_hash=dep_hash,
                revision=1,
                is_current=True,
                operator=request.operator,
                reason=request.reason,
                supersedes=current,
            )
        except IntegrityError as exc:
            # 数据库拒绝了第二个 is_current=1 —— 唯一当前锁约束生效
            logger.warning("唯一当前锁约束触发：scope=%s %s", scope, exc)
            raise LockConflict(
                LockConflict.UNIQUE_CURRENT_VIOLATION,
                "唯一当前锁约束被触发（该作用域已有当前锁）；未覆盖先提交者",
                _conflict_info(scope, request, current),
            ) from exc

    return LockResult(lock=lock, created=True, superseded=current)


def unlock_draft(project_id: str, stage: str, *, run_id: int | None = None,
                 operator: str = "本人", reason: str = "") -> LockResult:
    """**解锁** —— 只改「当前有效指针」，**不改旧 Artifact**。

    `[R]` L715 原文：「解锁只改变当前有效指针，不改旧 Artifact；
    历史恢复创建新 revision。」

    本函数把当前锁的 `is_current` 置 False（并把该行的 `revision` +1），
    **不删除**该行，**不触碰** Artifact 的任何字段。
    """
    try:
        scope = scope_key(project_id, stage, run_id=run_id)
    except ScopeError as exc:
        raise LockConflict(
            LockConflict.SCOPE_INVALID, "锁作用域不合法：%s" % exc) from exc

    with immediate_atomic():
        current = CreativeLock.objects.filter(scope=scope, is_current=True).first()
        if current is None:
            raise LockConflict(
                LockConflict.LOCK_ALREADY_HELD,
                "该作用域当前没有锁，无需解锁",
            )
        moved = CreativeLock.objects.filter(
            pk=current.pk, is_current=True, revision=current.revision,
        ).update(is_current=False, revision=current.revision + 1,
                 updated_at=timezone.now())
        if moved != 1:
            raise LockConflict(
                LockConflict.LOCK_REVISION_STALE,
                "并发解锁冲突：当前锁已被他人处理；未修改任何既有锁",
            )
        current.refresh_from_db()
    return LockResult(lock=current, created=False, superseded=None)


def restore_lock(project_id: str, stage: str, source_lock_id: int, *,
                 dependency_manifest_hash: str = "", run_id: int | None = None,
                 operator: str = "本人", reason: str = "") -> LockResult:
    """**历史恢复** —— 创建**新 revision**，不改写历史行。

    `[R]` L715：「历史恢复创建新 revision。」
    `[R]` L530：「历史恢复应创建新头部版本，而非改写不可变 Artifact。」

    做法：从 `source_lock_id` 那行复制出内容，落成**新行**
    （`is_current=True`、新的锁 `revision=1`、指向被恢复行）。

    注意：**被恢复的历史行本身不被改写**；它的 `is_current` 仍是 False
    （除非要先解锁当前锁 —— 那由调用方决定）。
    """
    try:
        scope = scope_key(project_id, stage, run_id=run_id)
    except ScopeError as exc:
        raise LockConflict(
            LockConflict.SCOPE_INVALID, "锁作用域不合法：%s" % exc) from exc

    source = CreativeLock.objects.filter(pk=source_lock_id, scope=scope).first()
    if source is None:
        raise LockConflict(
            LockConflict.LOCK_ALREADY_HELD,
            "历史锁 #%d 不在作用域 %s 内" % (source_lock_id, scope),
        )

    dep_hash = normalize_manifest_hash(
        dependency_manifest_hash or source.dependency_manifest_hash)
    if not dep_hash:
        raise LockConflict(
            LockConflict.DEPENDENCY_MANIFEST_MISSING,
            "缺少依赖清单哈希：依赖清单缺失不得恢复锁",
        )

    with immediate_atomic():
        current = CreativeLock.objects.filter(scope=scope, is_current=True).first()
        if current is not None:
            moved = CreativeLock.objects.filter(
                pk=current.pk, is_current=True, revision=current.revision,
            ).update(is_current=False, revision=current.revision + 1,
                     updated_at=timezone.now())
            if moved != 1:
                raise LockConflict(
                    LockConflict.LOCK_REVISION_STALE,
                    "并发恢复冲突：当前锁已被他人推进；未覆盖先提交者",
                )
        try:
            lock = CreativeLock.objects.create(
                scope=scope,
                project_id=source.project_id,
                stage=source.stage,
                artifact=source.artifact,
                target_hash=source.target_hash,
                target_revision=source.target_revision,
                dependency_manifest_hash=dep_hash,
                revision=1,
                is_current=True,
                operator=operator,
                reason=reason or ("历史恢复自 lock#%d" % source_lock_id),
                supersedes=source,
            )
        except IntegrityError as exc:
            raise LockConflict(
                LockConflict.UNIQUE_CURRENT_VIOLATION,
                "唯一当前锁约束被触发；未覆盖先提交者",
            ) from exc

    return LockResult(lock=lock, created=True, superseded=current)


# ---------------------------------------------------------------------------
# Artifact 的 CAS 更新（补「Artifact 可被更新」的缺口）
# ---------------------------------------------------------------------------

def update_artifact_cas(artifact: Artifact, *, expected_revision: int,
                        content_hash: str = "",
                        meta: dict[str, Any] | None = None,
                        status: str | None = None) -> Artifact:
    """按 expected_revision 更新 Artifact（**CAS**）。

    不符 → 409 `lock_revision_conflict`，**不覆盖先提交者**。

    为什么要它：既有 `remake_views._register_artifact` /
    `remake_freeze_plan` 会**直接改写**既有 Artifact 的 checksum/status/meta
    （[R] L445 / L689）。本函数给桥接层提供一条**带 CAS 的受控更新路径**；
    它**不**替换既有业务代码的调用点（那属于别的 owner 的写范围），
    只在桥接层内部使用。

    内容变更 → `revision` +1（内容寻址的版本号）。
    """
    if expected_revision != artifact.revision:
        raise LockConflict(
            LockConflict.REVISION_CONFLICT,
            "Artifact#%d revision 不符（请求 %d，实为 %d）；未修改任何既有产物"
            % (artifact.id, expected_revision, artifact.revision),
            {
                "scope": "artifact:%d" % artifact.id,
                "expected_revision": expected_revision,
                "actual_revision": artifact.revision,
                "expected_hash": content_hash,
                "actual_hash": artifact.checksum,
            },
        )
    changed = False
    fields: list[str] = []
    if content_hash:
        artifact.checksum = content_hash
        fields.append("checksum")
        changed = True
    if meta is not None:
        artifact.meta = meta
        fields.append("meta")
        changed = True
    if status is not None:
        artifact.status = status
        fields.append("status")
        changed = True
    if changed:
        artifact.revision = artifact.revision + 1
        fields.append("revision")
        updated = Artifact.objects.filter(
            pk=artifact.pk, revision=expected_revision,
        ).update(**{f: getattr(artifact, f) for f in fields})
        if updated != 1:
            raise LockConflict(
                LockConflict.REVISION_CONFLICT,
                "Artifact#%d CAS 更新失败（revision 期望 %d）；未修改任何既有产物"
                % (artifact.id, expected_revision),
            )
        artifact.refresh_from_db()
    return artifact
