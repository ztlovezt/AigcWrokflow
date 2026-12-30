"""P2-06：锁稿 fail-closed 的错误类型与 **409 响应结构**。

设计原则
--------

1. **fail-closed**：任何校验不通过都**拒绝**，不降级、不放行、不「尽力而为」。
2. **可区分**：三类拒绝（错 hash / 错 revision / 缺依赖清单）必须有
   **各自不同的 `reason_code`**，调用方据此能给出不同的处置提示。
3. **不覆盖先提交者**：冲突时只返回冲突信息，**不修改**任何已存在的锁或 Artifact。
4. **不新增状态映射层**：本模块只定义**错误**，不定义节点状态。

409 响应结构（字段级）
---------------------
所有 409 响应都是同一个信封，**字段集合固定**，只有 `reason_code` / `detail`
/ `conflict` 的内容随具体冲突而变。这样调用方可以写一次解析代码。

```json
{
  "locked": false,
  "blocked": true,
  "reason_code": "lock_revision_conflict",
  "detail": "期望 revision=1，实际当前 revision=2；未修改任何既有锁",
  "conflict": {
    "scope": "project_id:proj-p1|stage:S05",
    "expected_revision": 1,
    "actual_revision": 2,
    "expected_hash": "…64hex…",
    "actual_hash": "…64hex…",
    "current_lock_id": 42,
    "current_lock_revision": 2,
    "current_target_hash": "…64hex…",
    "current_target_revision": 1,
    "current_dependency_manifest_hash": "…64hex…",
    "current_operator": "本人",
    "current_created_at": "2026-12-05T14:50:00+08:00"
  }
}
```

`conflict` 在**没有既有当前锁**（首次锁稿）的冲突场景下为 `null`，
其余字段仍然齐全 —— 形状固定，不让调用方做 `in` 判断。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class LockConflict(Exception):
    """锁稿冲突（HTTP 409）。

    **所有**锁稿拒绝都归到这一类，但用 `reason_code` 区分子类，
    保证「错 hash / 错 revision / 缺依赖清单」三者可区分。
    """

    #: 错的内容哈希 —— 请求带的 hash 与 Artifact 的实际 checksum 不符。
    HASH_MISMATCH = "lock_hash_mismatch"
    #: 错的 revision —— expected_revision 与 Artifact.revision 不符。
    REVISION_CONFLICT = "lock_revision_conflict"
    #: 缺依赖清单 —— dependency_manifest_hash 为空，或清单校验不通过。
    DEPENDENCY_MANIFEST_MISSING = "lock_dependency_manifest_missing"
    #: 依赖清单哈希与实际重算不符。
    DEPENDENCY_MANIFEST_MISMATCH = "lock_dependency_manifest_mismatch"
    #: 并发竞争失败 —— CAS 的 expected lock revision 已过期（有人先提交了）。
    LOCK_REVISION_STALE = "lock_revision_stale"
    #: 当前锁已存在，且请求的 expected_revision 与之不符（首次锁稿时的冲突）。
    LOCK_ALREADY_HELD = "lock_already_held"
    #: 唯一当前锁约束被触发（数据库拒绝第二个 is_current=1）。
    UNIQUE_CURRENT_VIOLATION = "lock_unique_current_violation"
    #: 作用域缺失或不合法。
    SCOPE_INVALID = "lock_scope_invalid"
    #: Artifact 不存在或不属于该 run。
    ARTIFACT_NOT_FOUND = "lock_artifact_not_found"
    #: 锁稿被禁用（如依赖清单缺失时的总闸）。
    LOCK_DISABLED = "lock_disabled"

    def __init__(self, reason_code: str, detail: str,
                 conflict: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.reason_code = reason_code
        self.detail = detail
        self.conflict = conflict or {}

    def to_response(self) -> dict[str, Any]:
        """转成固定的 409 响应信封。"""
        return {
            "locked": False,
            "blocked": True,
            "reason_code": self.reason_code,
            "detail": self.detail,
            "conflict": self.conflict or None,
        }


@dataclass
class LockConflictInfo:
    """冲突现场快照 —— 供 409 响应的 `conflict` 字段。"""

    scope: str
    expected_revision: int | None = None
    actual_revision: int | None = None
    expected_hash: str = ""
    actual_hash: str = ""
    current_lock_id: int | None = None
    current_lock_revision: int | None = None
    current_target_hash: str = ""
    current_target_revision: int | None = None
    current_dependency_manifest_hash: str = ""
    current_operator: str = ""
    current_created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        """固定字段顺序输出（便于快照比对与审计）。"""
        return {
            "scope": self.scope,
            "expected_revision": self.expected_revision,
            "actual_revision": self.actual_revision,
            "expected_hash": self.expected_hash,
            "actual_hash": self.actual_hash,
            "current_lock_id": self.current_lock_id,
            "current_lock_revision": self.current_lock_revision,
            "current_target_hash": self.current_target_hash,
            "current_target_revision": self.current_target_revision,
            "current_dependency_manifest_hash": self.current_dependency_manifest_hash,
            "current_operator": self.current_operator,
            "current_created_at": self.current_created_at,
        }
