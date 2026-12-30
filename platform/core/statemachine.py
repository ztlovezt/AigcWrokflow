"""节点状态机（方案 §2.2「状态—事件—迁移条件总表」的代码落法）。

8 态 + 15 条迁移，全部经 transition() 单一入口，禁止散写 .save() 改状态。
熔断相关迁移委托 compliance.breaker_*（fail_count/cool_until 单一真相源）。
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import NodeTask

S = NodeTask.Status

# 合法迁移表：起点 -> {事件: 终点}（判定逻辑在 transition 守卫里）
TRANSITIONS = {
    S.PENDING: {"start_ok": S.RUNNING, "start_fail": S.BLOCKED},
    S.BLOCKED: {"resolved": S.PENDING},
    S.RUNNING: {"success": S.DONE, "error": S.FAILED, "need_human": S.AWAIT_HUMAN},
    # AWAIT_HUMAN → rerun（2026-11-28 补）：节点停在人工闸门上时，**输入可能已变**
    # （例如 brief 补了改写证据、槽位映射被修正 → 需要重跑 R4 让 plan 反映新事实）。
    # 此前 AWAIT_HUMAN 只能 approve/reject/revise，想重跑只能绕过状态机散写 .save()——
    # 违反单一入口纪律，也让「重跑以纳入新事实」这条正常路径不可用。
    S.AWAIT_HUMAN: {"approve": S.DONE, "partial": S.DONE, "revise": S.RUNNING,
                    "reject": S.FAILED, "rerun": S.PENDING},
    S.FAILED: {"fuse": S.COOLDOWN, "rerun": S.PENDING},
    S.COOLDOWN: {"thaw": S.PENDING, "refail": S.QUARANTINED},
    S.QUARANTINED: {"month_thaw": S.PENDING},
    # DONE → rerun：节点做完后允许**重跑**（2026-11-14，N6 接入）。
    # N6 是「下载 + 抽帧」这类可重复执行的动作（重抽帧、换素材重跑），
    # 过去 DONE 是终态，重跑只能绕过状态机散写 .save()——违反单一入口纪律。
    S.DONE: {"rerun": S.PENDING},
}

# 熔断类异常（Q1-A §1.8）：验证码 / 登录失效 / 空数据
FUSE_REASON_CODES = {"captcha", "login_expired", "empty_data"}


class InvalidTransition(Exception):
    pass


def transition(task: NodeTask, event: str, *, reason_code="", reason_text="") -> NodeTask:
    """执行一次状态迁移。越界迁移抛 InvalidTransition。"""
    allowed = TRANSITIONS.get(task.status, {})
    if event not in allowed:
        raise InvalidTransition(f"{task.node_key}: {task.status} 不允许事件 {event}")
    new_status = allowed[event]

    # ---- 迁移守卫（§2.2 迁移条件全表）----
    if event == "revise" and not reason_text:
        raise InvalidTransition("revise 必须带修订意见")
    if event == "reject" and not reason_text:
        raise InvalidTransition("reject 必须填驳回原因")
    if event == "start_fail" and not reason_code:
        raise InvalidTransition("BLOCKED 必须带原因码")
    if event == "fuse" and reason_code and reason_code not in FUSE_REASON_CODES:
        raise InvalidTransition(f"{reason_code} 非熔断类异常，应走 rerun")

    task.status = new_status
    now = timezone.now()
    if new_status == S.RUNNING and task.started_at is None:
        task.started_at = now
    if new_status in (S.DONE, S.FAILED):
        task.finished_at = now
    if reason_code:
        task.reason_code = reason_code
    if reason_text:
        task.reason_text = reason_text
    # 成功时清掉上一次失败/待人审的留痕（否则 DONE 节点卡上还挂着旧原因，
    # 实测：N7 promote 后节点 DONE 但 reason_code 仍是 await_review）
    if event in ("success", "approve", "partial") and not reason_text:
        task.reason_text = ""
        if not reason_code:
            task.reason_code = ""
    if event in ("approve", "partial", "revise", "resolved", "rerun", "thaw", "month_thaw"):
        # 状态恢复时清掉阻塞原因（留痕在 review_decision / 日志，M2 起）
        if event != "reject":
            task.reason_code = "" if event in ("resolved", "rerun", "thaw", "month_thaw") else task.reason_code

    # ---- 熔断联动（B3 注入钩子的作用点）----
    if event == "fuse":
        from .compliance import breaker_on_fail
        br = breaker_on_fail(_platform_of(task))
        if br.state == br.State.QUARANTINED:
            task.status = S.QUARANTINED
        else:
            task.status = S.COOLDOWN
            task.cool_until = br.cool_until
    if event == "thaw":
        task.cool_until = None

    task.save()
    if task.run.current_node != task.node_key and new_status not in (S.DONE,):
        task.run.current_node = task.node_key
        task.run.save(update_fields=["current_node", "updated_at"])
    sync_run_status(task.run)
    return task


def sync_run_status(run) -> None:
    """按节点状态推进 Run 级状态。

    背景（R14 审查发现的缺口）：此前 transition() 只写 task.status，
    **全平台无任何代码推进 run.status**——Run #1 的 N0/N3/N4 全部 DONE，
    Run 级却停在 RUNNING。工作台前端化把这个缺口暴露了出来。

    规则（对齐 §2.2 Run 级状态 + §2.2 规则 5）：
      ① 任一节点 BLOCKED / FAILED → Run 保持 RUNNING（Inbox「待修复」会列出该节点）
      ② 任一节点 RUNNING → Run = RUNNING（2026-11-14：N6 接入后，
         M1 链已全 DONE 但 N6 正在深挖时，Run 不应显示为已完成）
      ③ M1 链（N0/N3/N4）全部 DONE → Run = DONE
      ④ 其余情况 → Run = RUNNING
    Run 级 GATE_REVIEW 由阶段 Gate 流程显式置位，不在此自动推断
    （M1 无 Gate 端点，避免预开发）。
    """
    from .models import Run as _Run
    chain = _m1_chain()
    nodes = {t.node_key: t for t in run.nodes.all()}
    if any(nodes.get(k) and nodes[k].status in (S.BLOCKED, S.FAILED) for k in chain):
        target = _Run.Status.RUNNING
    elif any(t.status == S.RUNNING for t in run.nodes.all()):
        target = _Run.Status.RUNNING
    elif all(nodes.get(k) and nodes[k].status == S.DONE for k in chain):
        target = _Run.Status.DONE
    else:
        target = _Run.Status.RUNNING
    if run.status != target:
        run.status = target
        run.save(update_fields=["status", "updated_at"])


def _m1_chain() -> list:
    """取 M1 节点链（避免与 orchestrator 形成循环 import，这里内联取值）。"""
    from .orchestrator import M1_CHAIN
    return M1_CHAIN


def _platform_of(task: NodeTask) -> str:
    return (task.run.params or {}).get("platform", "douyin")


def check_thaw(task: NodeTask) -> NodeTask:
    """COOLDOWN 到期自动解冻（读取路径上调用，幂等）。"""
    if task.status == S.COOLDOWN and task.cool_until and timezone.now() >= task.cool_until:
        return transition(task, "thaw")
    return task


def cooldown_remaining_sec(task: NodeTask) -> int:
    """冷却倒计时（秒），供前端倒计时徽章（§7.5-④）。"""
    if task.status != S.COOLDOWN or not task.cool_until:
        return 0
    return max(0, int((task.cool_until - timezone.now()).total_seconds()))


def breaker_cooldown_hours() -> int:
    return int(settings.COMPLIANCE["BREAKER_COOLDOWN_HOURS"])
