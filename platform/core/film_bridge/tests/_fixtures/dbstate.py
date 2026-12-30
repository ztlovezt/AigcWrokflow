"""副作用快照机制 —— 「负向用例必须断言无副作用」的落地件。

为什么不能只数行数
------------------
只比行数只能证明「没多出东西」，证明不了「没改掉东西」——
而负向用例最关心的恰恰是后者：**当前锁没被覆盖**、**已有 Attempt 没被改写**。

因此本模块对每张表同时记录两个量：

* ``counts``  —— 行数；
* ``digests`` —— 全部行规范化后的 SHA256（任何字段被改动都会改变摘要）。

``assert_no_side_effects(before)`` 同时断言两者不变：
既没有新建 Run/Attempt/Artifact，也没有覆盖任何既有行。

D2 边界：这里只读**平台侧证据态**表（Run/NodeTask/Artifact/ExecutionAttempt/
Decision/Asset/Outbox/LedgerEntry），不涉及任何 Toonflow 内部对象。
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

#: 参与副作用比对的模型（按「证据态」重要性排序）
TRACKED_MODELS = (
    "Run",
    "NodeTask",
    "Artifact",
    "ExecutionAttempt",
    "Decision",
    "Asset",
    "Outbox",
    "LedgerEntry",
)


def _row_to_json(row: Any) -> Any:
    """把一行模型转成可规范化的 JSON 形态。"""
    out: dict[str, Any] = {}
    for key, value in sorted(vars(row).items()):
        if key.startswith("_"):
            continue
        if isinstance(value, (str, int, float, bool, type(None))):
            out[key] = value
        elif isinstance(value, (list, dict)):
            out[key] = value
        else:
            out[key] = str(value)
    return out


@dataclass(frozen=True)
class DbState:
    """某一时刻的证据态快照。"""

    counts: Mapping[str, int]
    digests: Mapping[str, str]

    def diff(self, other: "DbState") -> dict[str, dict[str, Any]]:
        """返回两快照之间的差异（空 = 完全一致）。"""
        diff: dict[str, dict[str, Any]] = {}
        for model in TRACKED_MODELS:
            c0 = self.counts.get(model, 0)
            c1 = other.counts.get(model, 0)
            d0 = self.digests.get(model, "")
            d1 = other.digests.get(model, "")
            if c0 != c1 or d0 != d1:
                diff[model] = {
                    "count_before": c0,
                    "count_after": c1,
                    "digest_before": d0,
                    "digest_after": d1,
                }
        return diff

    def is_unchanged_from(self, other: "DbState") -> bool:
        return not self.diff(other)


def snapshot_state() -> DbState:
    """抓取当前证据态快照。

    需要 Django 已配置好数据库连接；调用方应带 ``pytest.mark.django_db``。
    """
    from django.apps import apps

    counts: dict[str, int] = {}
    digests: dict[str, str] = {}
    for name in TRACKED_MODELS:
        model = apps.get_model("core", name)
        rows = list(model.objects.all().order_by("pk"))
        counts[name] = len(rows)
        payload = json.dumps(
            [_row_to_json(r) for r in rows], sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        digests[name] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return DbState(counts=counts, digests=digests)


def assert_no_side_effects(before: DbState, *, after: DbState | None = None) -> None:
    """断言「什么都没变」。

    既断言行数不变，也断言内容摘要不变 —— 后者覆盖「当前锁没被覆盖」
    这类「改写而非新增」的副作用。
    """
    after = after if after is not None else snapshot_state()
    diff = before.diff(after)
    assert not diff, "检测到副作用：%s" % json.dumps(diff, ensure_ascii=False, indent=2)


def assert_only_new_rows(before: DbState, *, expected_new: Mapping[str, int]) -> None:
    """断言「只允许新增指定数量的行，且既有行一字未改」。

    用于幂等/交接类**正向**用例：预期新建 1 个 Run、0 个 Attempt，
    但已有 Decision 的 target_hash 不能被改。
    """
    after = snapshot_state()
    diff = before.diff(after)
    unexpected = {}
    for model, item in diff.items():
        grew = item["count_after"] - item["count_before"]
        want = expected_new.get(model, 0)
        # 摘要变化 + 行数不变 => 既有行被改写（绝不允许）
        if grew == 0 and item["digest_before"] != item["digest_after"]:
            unexpected[model] = {"kind": "mutated_existing_rows", **item}
        elif grew != want:
            unexpected[model] = {"kind": "unexpected_row_delta", "expected_delta": want, **item}
    assert not unexpected, "副作用不符合预期：%s" % json.dumps(unexpected, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# 独立测试库夹具（集成 owner 提供的接口约定，本套件落地）
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class IsolatedTestDb:
    """一次「独立测试库」的句柄。

    接口约定
    --------
    * ``name``            —— 当前生效的数据库名（必须是**测试库**）；
    * ``production_path`` —— 生产库文件路径（只读参照）；
    * ``production_sha256_before`` —— 进入测试库时的生产库哈希；
    * ``assert_isolated()``        —— 断言生效库**不是**生产库；
    * ``assert_production_untouched()`` —— 断言生产库**逐字节未变**。

    为什么要有这层封装
    ------------------
    平台侧历史上出现过「验证脚本直接往生产库写残留」的坑
    （集成 owner 的 `_verify/p206_*.py` 写进 `platform/db.sqlite3`）。
    本套件把「隔离」做成**可调用的断言**，而不是口头纪律：
    任何一条用例都能用同一套接口自证没污染生产库。

    .. rubric:: 另一处隔离实现（**不要合并**）
       本文件是 **pytest 套件**用的隔离实现。
       **独立验收脚本**（``docs/contract/_verify/`` 下的 ``_verify`` 脚本，**不走 pytest**）
       用的是另一份：``docs/contract/_verify/p206_isolation.py``
       （上下文管理器 ``isolated_db()``）。
       两份**思路一致、用途不同**（一个给 pytest、一个给独立脚本），
       **不要合并，也不要因为「看着重复」删掉其中一份**。
       —— Lead 裁决 3（2026-12-05）。
    """

    name: str
    production_path: Path
    production_sha256_before: str | None

    @property
    def is_production(self) -> bool:
        return str(self.name) == str(self.production_path)

    def assert_isolated(self) -> None:
        assert not self.is_production, "生效的数据库就是生产库，拒绝运行"
        # 本套件把测试库显式指向临时 SQLite 文件（见 conftest.explicit_file_test_database）
        assert "memory" not in str(self.name).lower(), (
            "生效的测试库不是显式临时文件库（%s），隔离不可自证" % self.name
        )
        assert Path(str(self.name)).exists(), "生效的测试库文件不存在：%s" % self.name

    def assert_production_untouched(self) -> None:
        after = file_sha256(self.production_path)
        assert after == self.production_sha256_before, (
            "生产库 %s 在测试期间被修改（sha256 %s -> %s）——隔离失效"
            % (self.production_path, self.production_sha256_before, after)
        )


def file_sha256(path: Path) -> str | None:
    """整文件 SHA256；文件不存在返回 None。"""
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# 显式独立测试库（临时 SQLite 文件 → migrate → 用 → 删）
# ---------------------------------------------------------------------------
@contextmanager
def independent_sqlite_db(label: str = "p208"):
    """**显式**的独立测试库：把 ``DATABASES['default']['NAME']`` 改写到临时 SQLite 文件。

    做法（与集成 owner 的做法一致）
    ------------------------------
    1. 在系统临时目录造一个 ``<label>-<pid>-<rand>.sqlite3``；
    2. 改写 ``settings.DATABASES['default']['NAME']`` 指向它；
    3. ``migrate`` 建表；
    4. 关闭旧连接、让 Django 重新按新 NAME 建连接；
    5. 退出时**恢复原 NAME**、关连接、**删文件**。

    为什么不用 ``django.test.TestCase`` 的默认库
    --------------------------------------------
    默认测试库是**内存库**（进程退出即消失），隔离其实没问题；
    但它**不留痕**，事后无法自证「跑到哪儿去了」。
    显式临时文件库有两个好处：**可自证**（文件在、用完即删）、
    **可复现**（需要复盘时保留文件即可）。

    ⚠️ 本上下文管理器**必须在事务之外**使用：它会重建连接，
    会话中途调用会让 pytest-django 的事务回滚失效。

    产出
    ----
    ``{"path": Path, "name": str}`` —— 临时库路径与生效库名。
    """
    import os
    import tempfile

    from django.conf import settings
    from django.core.management import call_command
    from django.db import connections

    original_name = settings.DATABASES["default"]["NAME"]
    handle, raw_path = tempfile.mkstemp(prefix="%s-%d-" % (label, os.getpid()), suffix=".sqlite3")
    os.close(handle)
    path = Path(raw_path)
    try:
        settings.DATABASES["default"]["NAME"] = str(path)
        connections.close_all()
        call_command("migrate", run_syncdb=True, verbosity=0, interactive=False)
        yield {"path": path, "name": str(path)}
    finally:
        settings.DATABASES["default"]["NAME"] = original_name
        connections.close_all()
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(path) + suffix)
            if candidate.exists():
                try:
                    candidate.unlink()
                except OSError:
                    pass
