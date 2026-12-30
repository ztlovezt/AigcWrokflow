"""AI 短视频流水线平台 · M1 配置。

同构口径（方案 §8）：Django 5 + DRF；MySQL 8.4 + Redis 7.4 为目标部署，
本机 M1 阶段默认 SQLite + 库表计数器（MySQL/Redis 未安装，见 M1 交付说明偏差项）。
切换 MySQL：设置环境变量 PIPELINE_DB=mysql 并填 PIPELINE_DB_* 系列变量。
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# 工作区根（platform/ 的上一级）：产物路径以轨道 A 现有目录为准（§9.2.6 约定 1）
WORKSPACE_ROOT = Path(os.environ.get("PIPELINE_WORKSPACE", BASE_DIR.parent)).resolve()

SECRET_KEY = os.environ.get("PIPELINE_SECRET", "m1-dev-only-not-for-prod")
DEBUG = os.environ.get("PIPELINE_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("PIPELINE_HOSTS", "127.0.0.1,localhost").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
]

MIDDLEWARE = [
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "Asia/Shanghai"
STATIC_URL = "static/"

if os.environ.get("PIPELINE_DB", "sqlite") == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("PIPELINE_DB_NAME", "pipeline"),
            "USER": os.environ.get("PIPELINE_DB_USER", "pipeline"),
            "PASSWORD": os.environ.get("PIPELINE_DB_PASSWORD", ""),
            "HOST": os.environ.get("PIPELINE_DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("PIPELINE_DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            # 红队 M6：新增常驻 worker 进程后，Web 与 worker 同写一个 db.sqlite3，
            # 默认 DEFERRED 事务下的读-改-写会撞 SQLITE_BUSY（实测 2×150 次并发
            # 报 28 次 database is locked）。开 WAL + busy_timeout 后写冲突
            # 变成「等待」而不是「立刻失败」。
            "OPTIONS": {
                "timeout": 20,
                "init_command": (
                    "PRAGMA journal_mode=WAL;"
                    "PRAGMA busy_timeout=20000;"
                    "PRAGMA synchronous=NORMAL;"
                ),
            },
            # ⚠️ 这个键写在 **DATABASES 层**，Django 会**静默忽略**它 ——
            #   不是 bug，是 Django 的读法决定的：sqlite3 backend **只从 OPTIONS 读**
            #   `transaction_mode`（源码：django/db/backends/sqlite3/base.py L182
            #   `transaction_mode = kwargs.pop("transaction_mode", None)`；
            #   同文件 L191-193 的异常信息原文也明写
            #   `settings.DATABASES[alias]['OPTIONS']['transaction_mode']`）。
            #   所以本键**当前不生效**。**保留原样**是为了不改动上游既有状态。
            #
            # 【P2-06 实测结论】**全局不启用 IMMEDIATE**。
            #   2026-12-05 曾把它挪进 OPTIONS（原生机制确实生效，
            #   实测 `connections['default'].transaction_mode == 'IMMEDIATE'`），
            #   但主控实测平台回归：
            #       含全局 IMMEDIATE：Ran 833 tests → FAILED (failures=1, errors=1)
            #                          "database table is locked" 错误行数 = 63
            #       整行去掉：        "database table is locked" 错误行数 = 0
            #   根因：全局 `BEGIN IMMEDIATE` 让**读事务也拿写锁**，在 SQLite 的
            #   单写者模型下与 Django 测试框架的 collector/flush 产生大面积锁竞争。
            #   故**全局一律不启用**，恢复本键的原样位置（= 不生效）。
            #
            # 【作用域 IMMEDIATE 的唯一真源】
            #   `platform/core/film_bridge/db_locking.py` 的 `immediate_atomic()` ——
            #   显式 per-operation API，只在**确需立刻拿写锁**的临界区使用
            #   （如锁稿：一次事务里读当前锁 + CAS 推进 + 落新行）。
            #   那里有完整的机制说明与实测数据。
            "transaction_mode": "IMMEDIATE",
        }
    }

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "UNAUTHENTICATED_USER": None,  # M1 单人本机：不做鉴权（Q2 再议）
}

# 资产图片经 base64 进 JSON（宿主侧单图上限 20 MB）⇒ Django 默认的 2.5 MB 请求体上限
# 会把 2 MB 以上的 PNG 挡在门外（返回 HTML 错误页，调用方只看到「非 JSON 内容」）。
# 这里放到 32 MB，与宿主侧 20 MB 上限（含 base64 膨胀约 4/3）匹配。
DATA_UPLOAD_MAX_MEMORY_SIZE = 32 * 1024 * 1024

# ---- 平台业务参数（方案 §5.2 规则 2 的六组频次参数，单一真相源）----
COMPLIANCE = {
    "WEEKLY_MAX_TASKS": 3,          # ① 每平台每周 ≤3 次
    "SINGLE_MAX_COUNT": 300,        # ② 单次 ≤300 条
    "MIN_INTERVAL_HOURS": 24,       # ③ 两次任务间隔 ≥24h
    # ③【临时解除开关】开发/联调期置 PIPELINE_RELAX_INTERVAL_24H=1 后，interval_24h
    #   由 BLOCK 降级为 WARN（其余五组频次参数不受影响）。恢复：删除/置 0 并重启服务。
    #   依据：《P1 业务 × M2 平台 双轨并行执行方案》§十；P0-04「interval_24h 临时解除说明」。
    "RELAX_INTERVAL_24H": os.environ.get("PIPELINE_RELAX_INTERVAL_24H", "0") == "1",
    "MC_COOLDOWN_MIN": 30,          # ④a mc 四件套：30min 冷却
    "MC_BACKOFF_MIN": 10,           # ④b 10min 退避
    "MC_JITTER_RANGE": (3, 6),      # ④c 3–6s 随机抖动（Adapter 侧执行）
    "TIME_WINDOW": (22, 8),         # ⑤ 时段窗 22:00–次日 08:00（窗口外二次确认）
    "SINGLE_MAX_MINUTES": 40,       # ⑤ 单次时长 ≤40 分钟
    "BATCH_WORDS": 3,               # ⑥ 拆批：3 词/批
    "BATCH_ACCOUNTS": 2,            # ⑥ ≤2 账号/批
    "BREAKER_COOLDOWN_HOURS": 48,   # 熔断冷却 48h
    "BREAKER_MONTH_MAX_FAILS": 2,   # 当月第 2 次异常 → QUARANTINED
}

# ---- 演示模式（R20，2026-11-06）：客户演示期间解除采集配额校验 ----
#
# 用途：客户演示需要连续跑 T1，而生产频次参数（每平台每周 ≤3 次、间隔 ≥24h、
#       单次条数/时长上限）会把演示任务挡在门外。
#
# 生效条件（全部满足才豁免，缺一即按生产规则拦截）：
#   ① PIPELINE_DEMO_MODE=1 —— 服务进程级开关，**默认关闭**；
#   ② 任务自身被标记为演示任务 —— Run.params["demo"] = true（或任务卡 demo 标记）。
#      也就是说：开关只是「允许演示」，具体哪些任务豁免由**每个 Run 自己**声明，
#      生产任务在同一个进程里照常受限——避免「为了演示把整个服务变成不限量」。
#
# 解除范围：仅**配额类**校验（weekly_max / interval_24h / single_count /
#           single_minutes / time_window）；**熔断（breaker）不解除**——
#           那是失败保护不是配额，演示中真出故障仍应立刻停下。
#
# 安全阀：DEBUG=1 时才允许开启（生产 DEBUG=0 恒不豁免）；豁免动作全部留痕在
#         response 的 demo_waived 字段与 reason_text 里，事后可审计。
#
# 恢复：删掉 PIPELINE_DEMO_MODE=1 重启服务即可（无需改代码、无需清理数据）。
DEMO_MODE = os.environ.get("PIPELINE_DEMO_MODE", "0") == "1" and DEBUG
DEMO_WAIVE_QUOTA = DEMO_MODE  # 配额豁免总闸（演示模式下放开配额类校验）

# 台账 CSV（§9.2.6 约定 2：读 CSV 校验 + 写库登记，不做双写）
LEDGER_CSV = WORKSPACE_ROOT / "P0_W1" / "templates" / "采集台账.csv"
# schema 目录（约定 1：直接引用 P0_W1 现有目录）
SCHEMA_DIR = WORKSPACE_ROOT / "P0_W1" / "templates"
# 采集产物监听目录
OUTPUT_DIR = WORKSPACE_ROOT / "output"

#: 本地知识库根目录（P5-03 / C6）。可用环境变量 `FILM_KNOWLEDGE_DIR` 覆盖。
#: 默认落在 fork 的运行时数据目录里（与 `toonflow/data/skills` 同一层）。
KNOWLEDGE_DIR = Path(
    os.environ.get("FILM_KNOWLEDGE_DIR")
    or (WORKSPACE_ROOT / "toonflow" / "data" / "knowledge")
).resolve()
# MediaCrawler 工程
MEDIACRAWLER_DIR = WORKSPACE_ROOT / "Skills" / "mediacrawler"
# CDP 端点
CDP_URL = os.environ.get("PIPELINE_CDP", "http://127.0.0.1:9222")
