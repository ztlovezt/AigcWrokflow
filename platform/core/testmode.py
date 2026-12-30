"""测试运行器判定（**单一真源**）。

**为什么需要它**
--------------
平台里有若干**后台线程**会在**独立 DB 连接**上写库（心跳续租、采集进度）：
`remake_runner.heartbeat()`（R 链租约）、`collector._publish()`（T1 采集进度）。
Django 测试期主连接被测试事务占着，两条连接争同一张表 → `database table is locked`，
而线程里的失败会打到 stderr，与**真实失败**混在一起，干扰判读。

2026-12-06（P3-11）实测：全量套件 `Ran 833 tests` 里，这类噪声有数十处；
主控与集成 owner 各误读过一次。

**判定（保守：宁可漏判，也绝不误判生产）**
----------------------------------------
· `manage.py test` → `sys.argv` 含独立参数 `"test"`；
· pytest + pytest-django → 环境变量 `PYTEST_CURRENT_TEST` 存在。

**生产不受影响**
----------------
生产 worker 的启动命令是 `python manage.py remake_worker`（`argv` 不含 `"test"`），
Web 服务是 `manage.py runserver`，两者都**不**命中判据 —— 心跳与进度照常写库。

**边界**：本模块只回答「当前是不是测试运行器」，**不**决定任何业务行为；
调用方各自决定「测试期跳过什么」，且必须把跳过的东西在日志里说明。
"""
from __future__ import annotations

import os
import sys

__all__ = ["underTestRunner"]


def underTestRunner() -> bool:
    """当前进程是否运行在 Django 测试运行器下。"""
    if "test" in sys.argv:
        return True
    return bool(os.environ.get("PYTEST_CURRENT_TEST"))
