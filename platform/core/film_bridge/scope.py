"""P2-06：锁作用域（scope key）的构造与解析。

**为什么作用域必须显式**（[R] §9.1.2 L446 / L895）：

> 「现有 Decision 没有 Run 外键与『唯一当前锁』约束，部分批准查询/推进按
> gate+hash 匹配，存在**相同内容哈希跨 Run 串用**的风险。」

scope 就是「谁能互相串用」的边界。本层提供：

* `scope_key(project_id, stage)` —— 构造唯一当前锁的分组键；
* `ScopeRef` —— 解析后的结构化作用域（project_id / stage / run_id）；
* `run_scoped_key(...)` —— 需要把 run 纳入边界的场景。

**口径选择**：默认 scope = `project_id + stage`（**不含 run**）。

理由：T6 的九阶段链是**项目级**的创作产物，S01→S09 属于同一个项目，
换 Run（重跑/返工）**不应**把锁作废；而「同 hash 跨 Run 不得串用」这条
验收标准针对的是**批准（Decision）**，不是创作锁 —— 它由 `Decision.run`
外键 + `Decision` 的作用域过滤来保证（见 `lock_service.find_current_lock`
与 `decision_scope_matches`）。

两者是**不同层**（创作锁 vs 生产批准），分开约束才不会互相打架。
若某条链确实需要 run 级边界，用 `scope_key(..., run_id=...)` 显式带上。
"""
from __future__ import annotations

from dataclasses import dataclass

#: scope key 的字段分隔符。用 `|` + 字段名，避免值里的 `:` 造成歧义。
_SEP = "|"

#: project_id / stage 的合法字符：字母、数字、下划线、连字符、点。
#: **不允许** `|`（分隔符）与空白 —— 否则 scope key 可被伪造出歧义。
_ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-.")


class ScopeError(ValueError):
    """作用域不合法。"""


def _check_component(name: str, value: str, *, max_len: int) -> str:
    value = (value or "").strip()
    if not value:
        raise ScopeError("%s 不能为空" % name)
    if len(value) > max_len:
        raise ScopeError("%s 超长（>%d）" % (name, max_len))
    bad = sorted({ch for ch in value if ch not in _ALLOWED})
    if bad:
        raise ScopeError("%s 含非法字符：%r" % (name, bad))
    return value


@dataclass(frozen=True)
class ScopeRef:
    """解析后的作用域。"""

    project_id: str
    stage: str
    run_id: int | None = None

    @property
    def key(self) -> str:
        return scope_key(self.project_id, self.stage, run_id=self.run_id)


def scope_key(project_id: str, stage: str, *, run_id: int | None = None) -> str:
    """构造 scope key。

    格式::

        project_id:{pid}|stage:{stage}                # 项目级（默认）
        project_id:{pid}|stage:{stage}|run:{run_id}   # run 级（显式请求时）

    组件经 `_check_component` 校验 —— 空值、超长、含分隔符或空白一律拒绝
    （**fail-closed**：scope 歧义会导致两把锁互相看不见）。
    """
    pid = _check_component("project_id", project_id, max_len=64)
    stg = _check_component("stage", stage, max_len=16)
    parts = ["project_id:%s" % pid, "stage:%s" % stg]
    if run_id is not None:
        try:
            rid = int(run_id)
        except (TypeError, ValueError):
            raise ScopeError("run_id 必须是整数")
        if rid <= 0:
            raise ScopeError("run_id 必须为正整数")
        parts.append("run:%d" % rid)
    return _SEP.join(parts)


def parse_scope(key: str) -> ScopeRef:
    """解析 scope key 回到结构化作用域。

    解析失败 → `ScopeError`（调用方 fail-closed 拒绝，不放行）。
    """
    raw = (key or "").strip()
    if not raw:
        raise ScopeError("scope 不能为空")
    got: dict[str, str] = {}
    for part in raw.split(_SEP):
        if ":" not in part:
            raise ScopeError("scope 片段缺少字段名：%r" % part)
        name, _, value = part.partition(":")
        if not name or not value:
            raise ScopeError("scope 片段字段为空：%r" % part)
        if name in got:
            raise ScopeError("scope 字段重复：%r" % name)
        got[name] = value
    if "project_id" not in got or "stage" not in got:
        raise ScopeError("scope 缺少 project_id 或 stage")
    unknown = sorted(set(got) - {"project_id", "stage", "run"})
    if unknown:
        raise ScopeError("scope 含未知字段：%s" % ", ".join(unknown))
    run_id = None
    if "run" in got:
        try:
            run_id = int(got["run"])
        except ValueError:
            raise ScopeError("scope 的 run 字段不是整数")
    return ScopeRef(project_id=got["project_id"], stage=got["stage"], run_id=run_id)
