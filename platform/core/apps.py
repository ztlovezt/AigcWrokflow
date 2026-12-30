from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "流水线核心"

    # ---------------------------------------------------------------------
    # P2-06（2026-12-05）：这里**曾**有一个 `ready()` 钩子，给新建的 DB 连接
    # 装 SQLite 的 IMMEDIATE 事务模式。**现已移除，且不会恢复。**
    #
    # 【为什么移除】
    #   全局 IMMEDIATE 的**唯一真源**是作用域机制
    #   （`core/film_bridge/db_locking.py` 的 `immediate_atomic()`），
    #   **不是**这里的全局钩子。
    #
    #   更重要的是：把 `transaction_mode` 挪进
    #   `DATABASES['default']['OPTIONS']` 让 Django 原生机制生效之后，
    #   主控实测**平台回归**：
    #       含全局 IMMEDIATE：Ran 833 tests → FAILED (failures=1, errors=1)
    #                          "database table is locked" 错误行数 = 63
    #       整行去掉：        "database table is locked" 错误行数 = 0
    #   根因：全局 `BEGIN IMMEDIATE` 让**读事务也拿写锁**，在 SQLite 单写者
    #   模型下与 Django 测试框架的 collector/flush 产生大面积锁竞争。
    #
    #   留一个全局钩子 + 一个 settings 开关 = 两套机制并存 = 第二份真相
    #   （一处对所有连接生效、一处只对新连接生效，边界不同、出问题无法
    #   判断该查哪边）。
    #
    # 【现在谁负责 IMMEDIATE】
    #   · **全局**：**不启用**。`config/settings.py` 里 `DATABASES` 层那个
    #     `"transaction_mode": "IMMEDIATE"` 保持原样（Django 只从 `OPTIONS`
    #     读它，故**不生效**）—— 见该文件同处的详细注释。
    #   · **作用域**：`core/film_bridge/db_locking.py` 的 `immediate_atomic()`
    #     —— 显式 per-operation API，只在确需立刻拿写锁的临界区使用。
    #
    # 【回退方式】
    #   还原本文件为带 `ready()` 的版本 + 还原 `config/settings.py`。
    # ---------------------------------------------------------------------
