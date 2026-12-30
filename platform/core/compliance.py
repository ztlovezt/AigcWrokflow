"""compliance：频次引擎 + 熔断计数（方案 §5.2 规则 2 的单一真相源，§9.2.6 约定 3）。

- 频次数据来源：台账 CSV（读校验，约定 2）+ ledger_entry 表（库内登记），两边合并计数。
- 熔断：circuit_breaker 表，支持注入式伪造（B3 验收用例）。
"""
import csv
import random
import re
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import CircuitBreaker, LedgerEntry

C = settings.COMPLIANCE

# 台账平台名口径归一（R17 实测发现）：CSV 手写「xiaohongshu」，API/任务卡用「xhs」——
# 不归一则 xhs 频次永远 0/3（欠缺点 2 的同类错位：额度统计漏算已实跑的小红书任务）。
PLATFORM_ALIAS = {"xiaohongshu": "xhs"}


def _norm_platform(p: str) -> str:
    return PLATFORM_ALIAS.get(str(p or "").strip(), str(p or "").strip())


# ---------- 台账读取（CSV + 库，约定 2）----------

def _csv_rows():
    path = settings.LEDGER_CSV
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _lead_num(v, cast=int):
    """从「13（+130 条评论）」这类手写备注中提取前导数字（真实台账存在混写）。"""
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(v or ""))
    return cast(m.group(1)) if m else cast(0)


def _platform_history(platform: str):
    """合并 CSV 与库内台账，返回 [(date, task_id, count, minutes)]，仅取 intent/receipt 的实际执行记录。

    两侧平台名都先归一（xiaohongshu→xhs），台账手写名与 API 口径才能对上。
    """
    p = _norm_platform(platform)
    items = []
    for r in _csv_rows():
        if _norm_platform(r.get("平台")) != p:
            continue
        # R56：**作废行不计入采集频次**。CSV 里 void 行以「【作废】」开头标记
        # （由 scripts/09_ledger/export_ledger.py 从库导出时写入）。
        # 口径与库内一致（库里只统计 phase=receipt）——没采集就不该占周额度。
        if str(r.get("备注") or "").strip().startswith("【作废】"):
            continue
        try:
            d = datetime.strptime(r["日期"], "%Y-%m-%d").date()
        except (ValueError, KeyError):
            continue
        items.append((d, r.get("任务ID", ""), _lead_num(r.get("条数"), int),
                      _lead_num(r.get("耗时(min)"), float)))
    for e in LedgerEntry.objects.filter(platform=platform, phase=LedgerEntry.Phase.RECEIPT):
        # R56：只统计 phase=receipt —— intent（仅登记许可）与 void（登记作废、
        # 采集从未执行）**都不消耗采集频次额度**：没采集就不该占周额度，
        # 频次额度对应的是「真的向平台取过数据」的次数。
        if _norm_platform(e.platform) != p:
            continue
        items.append((e.date, e.task_id, e.count, e.minutes))
    return items


# ---------- 六组频次参数 ----------

def demo_waiver_active(params: dict | None = None) -> bool:
    """演示模式配额豁免是否生效（R20）。

    **双重条件，缺一不豁免**：
      ① 进程级开关 `settings.DEMO_MODE`（由 PIPELINE_DEMO_MODE=1 且 DEBUG=1 决定，
         默认关闭；生产 DEBUG=0 恒不生效）；
      ② 任务自身声明为演示任务 —— `params["demo"]` 为真。

    这样一个进程里可以同时跑演示任务与生产任务：演示任务放行配额，
    生产任务照常按「每周 ≤3 次 / 间隔 ≥24h」拦截。

    注意：熔断（breaker）**不走这里**——熔断是失败保护不是配额，演示中真出故障
    仍应立刻停下；豁免只针对配额类校验。
    """
    if not getattr(settings, "DEMO_WAIVE_QUOTA", False):
        return False
    return bool((params or {}).get("demo"))


def check_frequency(platform: str, planned_count: int, planned_minutes: float,
                    now=None, params: dict | None = None) -> dict:
    """启动前校验。返回 {ok, blocks[], warns[]}；blocks 非空即 BLOCKED。

    R20：演示模式豁免——当 `demo_waiver_active(params)` 为真时，**配额类**校验
    （single_count / single_minutes / weekly_max / interval_24h / time_window）
    全部降级为 warn 并留痕，不阻断；生产任务（未标 demo 或未开开关）行为完全不变。

    `params` 可选：调用方传入任务的 Run.params 时才会触发豁免；
    不传（例如只查余量的只读接口）则恒按生产规则计算。
    """
    now = now or timezone.localtime()
    today = now.date()
    blocks, warns = [], []
    demo = demo_waiver_active(params)

    if planned_count > C["SINGLE_MAX_COUNT"]:
        _add(blocks, warns, demo, "single_count",
             f"单次 {planned_count} 条 > {C['SINGLE_MAX_COUNT']} 条上限",
             "演示模式已豁免单次条数上限")
    if planned_minutes > C["SINGLE_MAX_MINUTES"]:
        _add(blocks, warns, demo, "single_minutes",
             f"单次 {planned_minutes} 分钟 > {C['SINGLE_MAX_MINUTES']} 分钟上限",
             "演示模式已豁免单次时长上限")

    hist = _platform_history(platform)
    same_week = [h for h in hist if h[0].isocalendar()[:2] == today.isocalendar()[:2]]
    if len(same_week) >= C["WEEKLY_MAX_TASKS"]:
        _add(blocks, warns, demo, "weekly_max",
             f"本周 {platform} 已 {len(same_week)}/{C['WEEKLY_MAX_TASKS']} 次，达周上限",
             "演示模式已豁免周采集上限")

    past = [h for h in hist if h[0] <= today]
    if past:
        last = max(past, key=lambda h: h[0])
        if (today - last[0]).days < 1:
            if C.get("RELAX_INTERVAL_24H"):
                # 联调期临时解除（PIPELINE_RELAX_INTERVAL_24H=1）：BLOCK 降级为 WARN，
                # 痕迹仍留在 warns 里，恢复后可从日志/响应核对期间触发了几次。
                warns.append({"code": "interval_24h_relaxed",
                              "text": f"interval_24h 已临时解除（联调期）：与上次任务（{last[1]}）同日，"
                                      f"本应按 <24h 拦截，现降级为提醒"})
            else:
                _add(blocks, warns, demo, "interval_24h",
                     f"与上次任务（{last[1]}）同日，间隔 <24h",
                     "演示模式已豁免 24h 间隔限制")

    # ⑤ 时段窗：窗口外只警告（人工判断优先，§5.2 规则 2-⑤）
    h = now.hour
    start, end = C["TIME_WINDOW"]
    in_window = h >= start or h < end
    if not in_window:
        warns.append({"code": "time_window", "text": "当前在 22:00–08:00 低峰窗口外，建议改约夜间（二次确认）"})
    if not in_window and demo:
        warns.append({"code": "time_window_demo", "text": "演示模式：低峰窗口外仅提示，不阻断"})

    waived = [b["code"] for b in blocks] if not demo else []
    result = {"ok": not blocks, "blocks": blocks, "warns": warns,
              "weekly_used": len(same_week), "weekly_max": C["WEEKLY_MAX_TASKS"],
              "interval_24h_relaxed": bool(C.get("RELAX_INTERVAL_24H"))}
    if demo:
        result["demo_mode"] = True
        result["demo_waived"] = _DEMO_WAIVED_CODES
    return result


# 演示模式下被豁免的配额项（留痕用，便于演示后审计「哪几项被放开了」）
_DEMO_WAIVED_CODES = ["single_count", "single_minutes", "weekly_max", "interval_24h"]


def _add(blocks: list, warns: list, demo: bool, code: str, text: str, waived_text: str):
    """配额项落 blocks 或（演示模式下）降级到 warns，并标注豁免痕迹。"""
    if demo:
        warns.append({"code": f"{code}_demo_waived", "text": f"{text} → {waived_text}"})
    else:
        blocks.append({"code": code, "text": text})


def split_batches(keywords: list) -> list:
    """⑥ 拆批：默认 3 词/批（P0 实测：翻页参数控不住首页量）。"""
    n = C["BATCH_WORDS"]
    return [keywords[i:i + n] for i in range(0, len(keywords), n)]


def jitter_seconds() -> float:
    lo, hi = C["MC_JITTER_RANGE"]
    return random.uniform(lo, hi)


# ---------- 熔断（B3：注入式钩子 inject_* 供验收用例）----------

def _month_bucket(dt=None) -> str:
    return (dt or timezone.localtime()).strftime("%Y-%m")


def breaker_get(platform: str) -> CircuitBreaker:
    br, _ = CircuitBreaker.objects.get_or_create(platform=platform, month_bucket=_month_bucket())
    # 冷却到期自动回 ok（读取路径幂等恢复）
    if br.state == CircuitBreaker.State.COOLDOWN and br.cool_until and timezone.now() >= br.cool_until:
        br.state = CircuitBreaker.State.OK
        br.cool_until = None
        br.save(update_fields=["state", "cool_until", "updated_at"])
    return br


def breaker_on_fail(platform: str) -> CircuitBreaker:
    """熔断类异常计数 +1；当月第 2 次 → QUARANTINED，否则 COOLDOWN 48h。"""
    br = breaker_get(platform)
    br.fail_count += 1
    if br.fail_count >= C["BREAKER_MONTH_MAX_FAILS"]:
        br.state = CircuitBreaker.State.QUARANTINED
        br.cool_until = None
    else:
        br.state = CircuitBreaker.State.COOLDOWN
        br.cool_until = timezone.now() + timedelta(hours=C["BREAKER_COOLDOWN_HOURS"])
    br.save()
    return br


def breaker_allows(platform: str) -> tuple[bool, str]:
    """采集启动前置：QUARANTINED / COOLDOWN 未到期 → 拒。"""
    br = breaker_get(platform)
    if br.state == CircuitBreaker.State.QUARANTINED:
        return False, f"{platform} 本月已 {br.fail_count} 次异常，按方案本月停采（次月 1 日解冻需人工确认）"
    if br.state == CircuitBreaker.State.COOLDOWN and br.cool_until and timezone.now() < br.cool_until:
        left = br.cool_until - timezone.now()
        return False, f"熔断冷却中，{int(left.total_seconds() // 3600)}h{int(left.total_seconds() % 3600 // 60)}m 后自动解冻"
    return True, ""


def breaker_month_thaw(platform: str) -> CircuitBreaker:
    """次月 1 日解冻（需人工确认入口在 API 层）。"""
    br = breaker_get(platform)
    if br.state == CircuitBreaker.State.QUARANTINED:
        br.state = CircuitBreaker.State.OK
        br.fail_count = 0
        br.save(update_fields=["state", "fail_count", "updated_at"])
    return br


def inject_breaker(platform: str, fail_count: int, cool_hours: float = None):
    """【B3 注入钩子】伪造 fail_count / cool_until，仅测试与验收用例使用。"""
    br = breaker_get(platform)
    br.fail_count = fail_count
    if fail_count >= C["BREAKER_MONTH_MAX_FAILS"]:
        br.state = CircuitBreaker.State.QUARANTINED
        br.cool_until = None
    elif cool_hours is not None:
        br.state = CircuitBreaker.State.COOLDOWN
        br.cool_until = timezone.now() + timedelta(hours=cool_hours)
    br.save()
    return br
