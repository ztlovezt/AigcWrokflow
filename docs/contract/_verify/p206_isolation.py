#!/usr/bin/env python
"""P2-06 隔离自检 —— 证明验收脚本**不碰**生产库 `platform/db.sqlite3`。

.. rubric:: 另一处隔离实现（**不要合并**）

   本文件是 **独立验收脚本**（`docs/contract/_verify/` 下的 `_verify` 脚本
   **不走 pytest**）用的隔离实现。

   **pytest 套件**用的是另一份：
   `platform/core/film_bridge/tests/_fixtures/dbstate.py`
   （函数 `independent_sqlite_db()` / 类 `IsolatedTestDb`）。

   两份**思路一致、用途不同**（一个给脚本、一个给 pytest），
   **不要合并，也不要因为「看着重复」删掉其中一份**。
   —— Lead 裁决 3（2026-12-05）。

== 为什么有这个模块 ==

P2-06 第一轮返工的教训：验收脚本直接连了生产库 `platform/db.sqlite3`，
把测试数据写进了真实库（Decision +4 行、Artifact +9 行、Run +9 行、
CreativeLock +4 行）。

**根因**：脚本用 `django.setup()` + `DJANGO_SETTINGS_MODULE=config.settings`
启动后，就直接用了 settings 里的默认库。

**本模块提供**：`isolated_db()` 上下文管理器 —— 建**临时 sqlite 文件库**、
把 Django 的连接指向它、跑迁移、**断言**当前库路径不是生产库、
退出时清理临时文件。

== 三道防线 ==

  ① **事前断言**：进入时若发现目标库路径指向 `db.sqlite3` → **直接抛错退出**，
     绝不开始写。
  ② **路径改写**：在 `django.setup()` **之前**改 `DATABASES['default']['NAME']`，
     让 Django 从一开始就只认临时库。
  ③ **退出清理**：`finally` 里关闭所有连接、删除临时文件（含 -wal/-shm）。

== 给测试 owner 的可复用接口约定（R-2）==

Lead 要求：把「独立测试库」做成**可被测试 owner 复用**的形式，
但 `platform/core/film_bridge/tests/**` 是测试 owner 的写范围，
所以**本模块不碰那个目录**，只在此**声明接口约定**：

    # platform/core/film_bridge/tests/_fixtures/dbstate.py  ← 测试 owner 落地
    from core.film_bridge.tests._fixtures.dbstate import isolated_db

    with isolated_db() as db_path:
        # 此时 Django 的 default 连接已指向 db_path（临时 sqlite 文件）
        # 迁移已应用；退出后连接关闭、文件删除
        ...

**接口约定（请测试 owner 按此落地）**：

| 项 | 约定 |
|---|---|
| 函数名 | `isolated_db()` |
| 签名 | `isolated_db(*, alias: str = "default", migrate: bool = True) -> Iterator[Path]` |
| 职责 | ① 建临时 sqlite 文件库；② 改 `DATABASES[alias]['NAME']` 指向它；③ `django.setup()`；④ 迁移到最新；⑤ **断言**不是生产库；⑥ 退出时关连接 + 删文件（含 -wal/-shm） |
| 失败语义 | 若目标库路径解析后等于生产库 `platform/db.sqlite3` → **抛 `IsolationError`**，不执行任何写 |
| 返回值 | 临时库的绝对路径 `Path` |
| 线程安全 | 每个上下文一个独立文件；不共享连接 |

本模块（`docs/contract/_verify/p206_isolation.py`）是**同一套逻辑的可执行实现**，
P2-06 的两个验收脚本直接用它。测试 owner 可以照抄到 `_fixtures/dbstate.py`，
或反过来把 `_fixtures/dbstate.py` 做成权威实现、本模块改为薄封装。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

#: 工作区根 = `platform/` 的上一级。
#: 本文件位于 `<root>/docs/contract/_verify/p206_isolation.py`，
#: 故 `parents[3]` 才是工作区根（parents[0]=_verify, [1]=contract, [2]=docs, [3]=root）。
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
#: 平台目录。
PLATFORM = WORKSPACE_ROOT / "platform"
#: **生产库**——绝不能被测试写入。
PRODUCTION_DB = PLATFORM / "db.sqlite3"


class IsolationError(RuntimeError):
    """隔离失败 —— 目标库指向生产库，或临时库不可用。**一律中止，不降级。**"""


def _resolve_db_name(settings_dict: dict) -> str:
    """从 DATABASES 配置里取出库路径（字符串形式）。"""
    name = settings_dict.get("NAME")
    if name is None:
        return ""
    return str(name)


def assert_not_production(db_path: str | os.PathLike) -> Path:
    """断言给定的库路径**不是**生产库。

    比对用 `resolve()` 后的绝对路径（Windows 上大小写不敏感）。
    """
    target = Path(db_path).resolve()
    prod = PRODUCTION_DB.resolve()
    if target == prod:
        raise IsolationError(
            "拒绝在生产库上运行测试：%s" % prod)
    # 同名不同目录的相对路径陷阱：再比一次文件名 + 父目录
    if target.name == prod.name and target.parent == prod.parent:
        raise IsolationError("拒绝在生产库上运行测试：%s" % target)
    return target


@contextmanager
def isolated_db(*, alias: str = "default", migrate: bool = True,
                label: str = "p206") -> Iterator[Path]:
    """把 Django 的数据库连接指向一个**临时 sqlite 文件库**。

    用法::

        with isolated_db() as db_path:
            ...  # 此时 ORM 写的是临时库

    退出时：关闭所有连接、删除临时文件（含 `-wal` / `-shm` 旁挂文件）。
    """
    # ---- ① 先算好临时库路径（不碰任何连接）----
    tmp_dir = Path(tempfile.mkdtemp(prefix="p206_isolated_"))
    db_path = tmp_dir / ("%s.sqlite3" % label)
    try:
        assert_not_production(db_path)

        # ---- ② 改 DATABASES 配置（必须在 django.setup() 之前）----
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        if str(PLATFORM) not in sys.path:
            sys.path.insert(0, str(PLATFORM))

        # 显式加载平台的 settings 模块（**不要**用 settings.configure() ——
        # 那会造一个空的 DATABASES，把平台的库配置整个丢掉）。
        import importlib
        importlib.import_module("config.settings")

        from django.conf import settings
        if alias not in settings.DATABASES:
            raise IsolationError(
                "DATABASES 里没有 alias=%r（可用：%s）"
                % (alias, ", ".join(sorted(settings.DATABASES))))
        settings.DATABASES[alias]["NAME"] = str(db_path)

        import django
        django.setup()

        # ---- ③ 二次防线：确认 Django 认的库确实不是生产库 ----
        from django.db import connections
        actual = _resolve_db_name(connections[alias].settings_dict)
        assert_not_production(actual)

        # ---- ④ 迁移到最新（让被测表结构存在）----
        if migrate:
            from django.core.management import call_command
            call_command("migrate", verbosity=0, interactive=False,
                         run_syncdb=False)

        # ---- ⑤ 迁移后再确认一次（迁移可能改连接设置）----
        actual = _resolve_db_name(connections[alias].settings_dict)
        assert_not_production(actual)

        yield db_path

    finally:
        # ---- ⑥ 清理 ----
        try:
            from django.db import connections
            connections.close_all()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmp_dir, ignore_errors=True)


def print_isolation_report(db_path: Path) -> None:
    """打印隔离自证（供验收输出留档）。"""
    print("-" * 70)
    print("隔离自证：")
    print("  实际使用的库路径 : %s" % db_path)
    print("  生产库路径       : %s" % PRODUCTION_DB)
    print("  是否生产库       : %s" % ("是 —— 异常！" if Path(db_path).resolve()
                                       == PRODUCTION_DB.resolve() else "否"))
    try:
        from django.db import connections
        actual = _resolve_db_name(connections["default"].settings_dict)
        print("  Django 认的库    : %s" % actual)
    except Exception as exc:  # noqa: BLE001
        print("  Django 认的库    : <读取失败> %s" % exc)
    print("-" * 70)


if __name__ == "__main__":
    # 自检模式：建一个隔离库，证明它不是生产库，并写一行数据后确认生产库未变。
    import sqlite3

    print("=" * 70)
    print("P2-06 隔离自检")
    print("=" * 70)
    prod_before = PRODUCTION_DB.stat().st_size if PRODUCTION_DB.exists() else -1

    with isolated_db(label="selftest") as db_path:
        print_isolation_report(db_path)
        # 注意：Run 是 **core** 应用里的模型，不是 django.core 里的。
        from core.models import Run
        Run.objects.create(stage="P2", params={"isolation": "selftest"})
        n = Run.objects.count()
        print("在隔离库中写入 Run：当前隔离库 Run 行数 = %d" % n)
        # 直接用 sqlite3 确认写的是隔离文件
        conn = sqlite3.connect(str(db_path))
        print("隔离库文件内 Run 行数 = %d"
              % conn.execute("select count(*) from core_run").fetchone()[0])
        conn.close()

    prod_after = PRODUCTION_DB.stat().st_size if PRODUCTION_DB.exists() else -1
    print()
    print("生产库大小 前=%s 后=%s （未变 = 未被写入）" % (prod_before, prod_after))
    ok = prod_before == prod_after
    print("结论：%s" % ("PASS —— 隔离生效，生产库未被触碰"
                        if ok else "FAIL —— 生产库被改动了"))
    sys.exit(0 if ok else 1)
