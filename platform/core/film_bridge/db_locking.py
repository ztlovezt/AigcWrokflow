"""P2-06：SQLite 写并发的事务模式 —— **只提供显式 per-operation API**。

⚠️ **全局 IMMEDIATE 已由 `platform/config/settings.py` 提供**
（`DATABASES['default']['OPTIONS']['transaction_mode'] = "IMMEDIATE"`）。
本模块**只**提供 `immediate_atomic()` 这个**显式 API**，
**不是**影子实现、不再安装全局钩子。

== 为什么需要 IMMEDIATE ==

SQLite **没有** `SELECT ... FOR UPDATE` —— 它是**库级锁**（database-level
locking），不是行级锁。并发写要正确，必须用 `BEGIN IMMEDIATE`（写事务
一开始就拿写锁），否则会撞**锁升级死锁**：

  1. DEFERRED 事务的第一条读语句 → SQLite 取 **SHARED** 锁；
  2. 稍后要写 → 试图把 SHARED **升级**为 RESERVED/EXCLUSIVE；
  3. 若此刻**别的连接**正持写锁，升级**立刻失败** → `OperationalError:
     database is locked`。

**关键**：`busy_timeout` 对这个场景**不生效** —— 超时只适用于「等一个空闲的
锁」，不适用于「死锁式升级失败」。所以只调 `busy_timeout` 是**修不好的**。

实测（本机，同一脚本）：
  · DEFERRED + 20 线程 read-then-write → 15+ 个 `database is locked`
  · `BEGIN IMMEDIATE` + 20 线程同形状 → **20/20 成功**（耗时 2.30s，串行化）

== 与 settings.py 的关系（**单一真相**）==

| 层 | 位置 | 作用范围 | 状态 |
|---|---|---|---|
| **全局** | `config/settings.py` → `DATABASES['default']['OPTIONS']['transaction_mode']` | **所有**连接、**所有**事务 | ✅ 由 Django 原生机制生效（实测 `connection.transaction_mode == 'IMMEDIATE'`） |
| **显式** | 本模块 `immediate_atomic()` | 单个临界区，跨后端安全 | ✅ 保留 |

**历史**（2026-12-05）：本模块曾有一个 `enable_immediate_transactions()`
全局钩子（`core/apps.py` 的 `ready()` 里安装 `connection_created` 信号接收器），
用来绕开「`transaction_mode` 被写在 DATABASES 层、被 Django **静默忽略**」
的配置错位。那个错位**已从根上修好**（挪进 `OPTIONS`），原生机制已生效，
故**全局钩子已移除** —— 留着会变成两套机制并存 = 第二份真相
（一处靠 settings 对所有连接生效、一处靠信号只对新连接生效，边界不同、
出问题无法判断该查哪边）。

源码证据（Django 5.2）：
  · `django/db/backends/sqlite3/base.py` L182
      `transaction_mode = kwargs.pop("transaction_mode", None)`
  · `django/db/backends/sqlite3/base.py` L191-193（异常信息原文）
      `f"settings.DATABASES[{self.alias!r}]['OPTIONS']['transaction_mode'] ..."`
  · `django/db/backends/sqlite3/base.py` L329-332
      `if self.transaction_mode is None: execute("BEGIN")`
      `else: execute(f"BEGIN {self.transaction_mode}")`

== 与「行锁」的关系 ==

本模块**不**制造行锁。SQLite 没有行锁（`connection.features.
has_select_for_update == False`）。
「行锁」的语义由 `lock_service.py` 的 **CAS 条件 UPDATE** 提供
（基于 revision 的乐观锁），再由**部分唯一索引**做数据库级兜底。
详见 `lock_service.py` 顶部说明。
"""
from __future__ import annotations

import logging
from contextlib import contextmanager

from django.db import connections

logger = logging.getLogger(__name__)


@contextmanager
def immediate_atomic(alias: str = "default"):
    """显式 `BEGIN IMMEDIATE` 的临界区。

    与 `transaction.atomic()` 的区别：走 `BEGIN IMMEDIATE` 而非 `BEGIN`，
    所以**写锁在事务开始时就拿到**，不会撞「SHARED → 写锁」升级死锁。

    **跨后端安全**：非 SQLite 后端（MySQL）退化为普通 `atomic`
    （MySQL 的 InnoDB 本来就按行加锁，且 Django 的 MySQL backend 默认
    `READ COMMITTED` + 行锁）。

    **何时用它**：settings 已把全局事务模式设为 IMMEDIATE，所以
    **大多数情况不需要显式调用**。本 API 存在的意义是给「必须立刻拿写锁、
    不接受 DEFERRED 升级风险」的**个别临界区**一个显式入口
    （例如锁稿：要在一次事务里读当前锁 + CAS 推进 + 落新行）。

    用法::

        with immediate_atomic():
            ...  # 临界区
    """
    from django.db import transaction

    conn = connections[alias]
    if conn.vendor != "sqlite":
        with transaction.atomic(using=alias):
            yield
        return

    # SQLite：先确保 autocommit，再显式 BEGIN IMMEDIATE
    if conn.get_autocommit():
        conn.set_autocommit(False)
        try:
            with conn.cursor() as cursor:
                cursor.execute("BEGIN IMMEDIATE")
            yield
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            conn.set_autocommit(True)
    else:
        # 已在事务中（外层有 atomic）—— 退化为普通 atomic
        with transaction.atomic(using=alias):
            yield
