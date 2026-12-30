"""配额模型泛化（频次型 + 预算型）· P2。

**为什么泛化**：T1–T4 是**采集**任务，红线是「每周 ≤3 次 / 间隔 ≥24h」
（`compliance.check_frequency`）。T5 是**复刻**任务——B 站**没有周配额红线**，
拿采集频次去卡它既无依据也挡不住真正的成本（本地 ComfyUI 出片吃 GPU，
2K 成片吃钱）。所以配额模型必须从「一种」泛化成「两种」：

| 类型 | 口径 | 谁用 |
|---|---|---|
| `frequency` | 次/周 + 间隔 + 单次条数/时长上限 | T1–T4（**零变化**） |
| `budget` | 美元/月 + GPU-min/日 | T5 |

**红线**：T5 **不得**套用 `check_frequency`。本模块的 `budget_quota()` 里
**不调用** `compliance.check_frequency`——这一点由测试守住（`test_p2_quota.py`）。
"""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from . import compliance

#: 配额类型
KIND_FREQUENCY = "frequency"
KIND_BUDGET = "budget"

#: 轨道（lane）——卡片必须明示自己属于哪条轨道。
LANE_COLLECT = "C"
LANE_REMAKE = "R"

LANE_LABEL = {
    LANE_COLLECT: "采集轨道",
    LANE_REMAKE: "再生产轨道",
}

#: T5 任务卡身份（Lead 给定：platform=bili、mode=remake、stage=P2）。
T5 = {
    "key": "T5",
    "name": "视频复刻",
    "desc": "用一条既有视频（自有素材 / 参考片帧）起一条复刻链：拆解复核 → 单元划分 → "
            "资产就绪 → 提示词与工作流定稿 → 本地样片 → 质检",
    "platform": "bili",
    "mode": "remake",
    "status": "ready",
    "status_text": "P2 本地链路已通（不调用付费接口）",
    "stage": "P2",
    "lane": LANE_REMAKE,
    "lane_label": "再生产轨道 R",
    "track": "再生产轨道 R",
    "nodes": ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"],
    "params_hint": {"source_path": "工作区相对路径（已有素材）",
                    "breakdown_path": "既有拆解（可留空）"},
    # T5 的入口在「创作生产」工作区，**不在**采集任务网格里。
    "entry": "creative-production",
    "entry_label": "创作生产工作区",
    "not_in_collect_lane": True,
}

#: T5 预算上限（默认；可经 settings 覆盖）。
DEFAULT_BUDGET = {
    "usd_per_month": 50.0,
    "gpu_min_per_day": 180.0,
}


def budget_limits() -> dict:
    """T5 预算上限（settings 优先）。"""
    cfg = dict(DEFAULT_BUDGET)
    cfg.update(getattr(settings, "T5_BUDGET", None) or {})
    return cfg


# --------------------------------------------------------------------- 频次型
def frequency_quota(platform: str) -> dict:
    """频次型配额（T1–T4）——**口径与 P1 完全一致**（`check_frequency`）。"""
    freq = compliance.check_frequency(platform, 1, 1)
    return {
        "kind": KIND_FREQUENCY,
        "platform": platform,
        "weekly_used": freq["weekly_used"],
        "weekly_max": freq["weekly_max"],
        "remaining": max(0, freq["weekly_max"] - freq["weekly_used"]),
        "reset_at": _week_reset_iso(),
        "blocks": freq["blocks"],
        "warns": freq["warns"],
    }


def _week_reset_iso() -> str:
    from .views import _week_reset_iso as _impl
    return _impl()


# --------------------------------------------------------------------- 预算型
def gpu_minutes_used_today(now=None) -> float:
    """今日 GPU 分钟（本地样片执行耗时；R5 节点的 Attempt 实际时长）。"""
    from .models import ExecutionAttempt
    now = now or timezone.now()
    start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    total = 0.0
    rows = ExecutionAttempt.objects.filter(node_key="R5").exclude(
        started_at=None).exclude(finished_at=None)
    for att in rows:
        fin = timezone.localtime(att.finished_at)
        if fin < start:
            continue
        begin = timezone.localtime(att.started_at)
        if begin < start:
            begin = start
        total += max(0.0, (fin - begin).total_seconds() / 60.0)
    return round(total, 2)


def usd_spent_this_month(now=None) -> float:
    """本月美元支出（P2 阶段本地出片为 0；2K 付费在 P4 计入）。"""
    from .models import Artifact
    now = now or timezone.now()
    bucket = timezone.localtime(now).strftime("%Y-%m")
    total = 0.0
    arts = Artifact.objects.filter(type="plan")
    for art in arts:
        plan = (art.meta or {}).get("plan") or {}
        cost = plan.get("cost_estimate") or {}
        paid = float(cost.get("paid_usd") or 0.0)
        if not paid:
            continue
        stamp = art.created_at
        if stamp and timezone.localtime(stamp).strftime("%Y-%m") == bucket:
            total += paid
    return round(total, 4)


def budget_quota(platform: str = "bili", *, now=None) -> dict:
    """预算型配额（T5）。

    **绝不调用 `compliance.check_frequency`** —— B 站没有周配额红线。
    """
    limits = budget_limits()
    gpu_used = gpu_minutes_used_today(now=now)
    usd_used = usd_spent_this_month(now=now)
    gpu_limit = float(limits["gpu_min_per_day"])
    usd_limit = float(limits["usd_per_month"])
    blocks, warns = [], []
    if gpu_used >= gpu_limit:
        blocks.append({"code": "gpu_minutes_exhausted",
                       "text": "今日 GPU 用量 %.1f 分钟已达上限 %.1f 分钟"
                               % (gpu_used, gpu_limit)})
    elif gpu_used >= 0.8 * gpu_limit:
        warns.append({"code": "gpu_minutes_near_limit",
                      "text": "今日 GPU 用量 %.1f 分钟接近上限 %.1f 分钟"
                              % (gpu_used, gpu_limit)})
    if usd_used >= usd_limit:
        blocks.append({"code": "usd_budget_exhausted",
                       "text": "本月美元支出 %.2f 已达上限 %.2f" % (usd_used, usd_limit)})
    elif usd_used >= 0.8 * usd_limit:
        warns.append({"code": "usd_budget_near_limit",
                      "text": "本月美元支出 %.2f 接近上限 %.2f" % (usd_used, usd_limit)})
    return {
        "kind": KIND_BUDGET,
        "platform": platform,
        "usd_limit": usd_limit,
        "usd_used": usd_used,
        "usd_remaining": round(max(0.0, usd_limit - usd_used), 4),
        "gpu_min_limit_per_day": gpu_limit,
        "gpu_min_used": gpu_used,
        "gpu_min_remaining": round(max(0.0, gpu_limit - gpu_used), 2),
        "blocks": blocks,
        "warns": warns,
        "frequency_applied": False,
        "note": "T5 不适用采集频次红线（check_frequency 未参与）",
    }


# --------------------------------------------------------------------- 任务卡
def t5_task_card() -> dict:
    """T5 任务卡（频次型之外的**预算型**配额）。"""
    card = dict(T5)
    card["quota"] = budget_quota(T5["platform"])
    return card


def all_task_cards(collect_cards: list) -> list:
    """把 T5 并到任务卡列表末尾（T1–T4 的卡片**原样保留**，一个字段都不改）。"""
    cards = list(collect_cards)
    cards.append(t5_task_card())
    return cards
