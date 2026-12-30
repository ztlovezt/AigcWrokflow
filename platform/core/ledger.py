"""ledger：N0 事前登记 + N8 事后闭环（方案 §2.1/§6.3，§9.2.6 约定 2）。

- N0（intent）：采集许可。同一 task_id 的 intent 唯一，重复登记拒绝（对齐 append_ledger 规则 1）。
- N8（receipt）：执行结果闭环。缺 intent 的 receipt → violation=True 告警（事后补录视为违规）。
- CSV 只做读取校验，不回写（台账唯一凭证在库）。

R19（易用性对齐，2026-11-05）：**填写即权威（Write-through）原则**
--------------------------------------------------------------------------
标识类字段（task_id）允许用户按自身习惯编写——**用户提交的值就是最终权威值**，
系统生成值仅作建议占位，且必须可被改写；改写后该值在**全链路单源**：

    台账行(LedgerEntry.task_id) ≡ Run.params["task_id"] ≡ 页面回显 ≡ N8 receipt 引用

原先的守卫判据是「按 task_id 字符串精确匹配」，它把「Run.params 里系统生成的 id」
与「用户在 N0 手填的 id」当成两个不同的凭证——用户在 N0 改写 id 后，N3 守卫查不到
intent，误报「未做 N0 事前登记」（线上实测：Run#11 台账已登记
`Test-20261105-Harry`，Run.params 却是 `T1-20261105-2326`，守卫查后者 → 误拦截）。

R19 改为：

  ① **守卫按 Run 关联判定**（`has_intent_for_run`，走 LedgerEntry.run 外键）——
     Run ↔ intent 本就是 1:N 关联，FK 判定无歧义，不再受 id 写法影响；
  ② **登记即回写**（`_sync_run_task_id`）——用户在 N0 填什么，Run.params 就是什么，
     两端恒等，字符串匹配与 FK 匹配同时成立；
  ③ **唯一性约束只留跨任务占用**（台账是唯一凭证，§2.1 铁律不变）：
     同一 Run 重复登记改为**幂等更新**（不抛 duplicate 把用户堵死），
     另一 Run 占用同一 id 才拒绝，并指名占用方便于换名。
"""
from datetime import date as date_cls

from django.utils import timezone

from .compliance import check_frequency
from .models import LedgerEntry, Run


class LedgerError(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code
        self.text = text


# task_id 合法性：台账 CSV 以逗号分隔、task_id 落第一列——禁结构字符防破表
TASK_ID_MAXLEN = 32        # 与 models.LedgerEntry.task_id max_length 对齐
TASK_ID_FORBIDDEN = set(',;\n\r\t"')   # 逗号/分号/换行/制表/引号会破坏表格结构


def validate_task_id(task_id: str) -> str:
    """校验并归一用户填写的 task_id（填写即权威：只查格式合法性，不改语义）。

    允许中文 / 字母 / 数字 / `-` / `_` / `.`——用户按习惯命名即可（便于记忆）；
    禁逗号、换行等会破坏台账 CSV 列结构的字符；长度上限对齐模型字段。
    """
    tid = (task_id or "").strip()
    if not tid:
        raise LedgerError("invalid_task_id", "任务 ID 不能为空")
    if len(tid) > TASK_ID_MAXLEN:
        raise LedgerError("invalid_task_id",
                          f"任务 ID 过长（{len(tid)} 字），上限 {TASK_ID_MAXLEN} 字")
    bad = sorted({c for c in tid if c in TASK_ID_FORBIDDEN})
    if bad:
        raise LedgerError("invalid_task_id",
                          f"任务 ID 含非法字符 {' '.join(bad)}（逗号/换行会破坏台账表格结构）")
    return tid


def _sync_run_task_id(run: Run, task_id: str) -> None:
    """把用户确认的 task_id 回写 Run.params —— 全链路单源（R19）。

    守卫读 Run.params["task_id"] 去匹配台账；登记后回写，两者恒等，
    「用户填的 id」与「系统生成的 id」不再是两个凭证。
    """
    params = dict(run.params or {})
    if params.get("task_id") != task_id:
        params["task_id"] = task_id
        run.params = params
        run.save(update_fields=["params", "updated_at"])


def register_intent(run: Run, *, task_id: str, platform: str, mode: str, query: str,
                    purpose: str = "", account: str = "", operator: str = "本人",
                    note: str = "", planned_count: int = 0,
                    planned_minutes: float = 0, date=None) -> LedgerEntry:
    """N0 事前登记。写库 + 频次预检（警告随结果返回，不阻断登记本身）。

    R19：task_id 以**用户填写值为准**（填写即权威）：
      - 同 Run 重复登记 → 幂等更新原行（不再因 duplicate 把用户堵死；
        用户中途改写了 id 也能存下来）；
      - task_id 被**另一任务**占用 → 拒绝（台账唯一凭证，§2.1 铁律不变），
        并指名占用方，便于用户换一个 id；
      - 登记成功后回写 run.params["task_id"]，使 Run 侧与台账同源。
    """
    task_id = validate_task_id(task_id)

    existing = LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.INTENT).first()
    clash_qs = LedgerEntry.objects.filter(task_id=task_id, phase=LedgerEntry.Phase.INTENT)
    if existing:
        clash_qs = clash_qs.exclude(pk=existing.pk)
    clash = clash_qs.first()
    if clash:
        raise LedgerError("duplicate",
                          f"任务 ID「{task_id}」已被另一任务占用（{clash.platform}/{clash.mode}，"
                          f"登记于 {clash.date}）——台账任务 ID 全局唯一，请换一个 ID")

    freq = check_frequency(platform, planned_count or 1, planned_minutes or 1)
    if existing:
        # 同 Run 重复登记 → 幂等更新（用户中途改写了 task_id / 用途 / 账号也走这里）
        existing.task_id = task_id
        existing.platform = platform
        existing.mode = mode
        existing.query = query
        existing.purpose = purpose
        existing.account = account
        existing.operator = operator
        existing.note = note or existing.note
        existing.date = date or existing.date
        existing.save()
        entry = existing
    else:
        entry = LedgerEntry.objects.create(
            task_id=task_id, phase=LedgerEntry.Phase.INTENT,
            date=date or timezone.localdate(), platform=platform, mode=mode, query=query,
            purpose=purpose, account=account, operator=operator, note=note, run=run,
        )
    # 警告挂在 entry.note，供 N3 启动时回显
    if freq["warns"] and not note:
        entry.note = "；".join(w["text"] for w in freq["warns"])
        entry.save(update_fields=["note"])
    # R19：回写 Run.params["task_id"] —— 用户填什么，Run 侧就是什么（全链路单源）
    _sync_run_task_id(run, task_id)
    return entry


def close_receipt(run: Run, *, task_id: str, count: int, minutes: float, path: str,
                  desensitize: str = "", anomaly: str = "无", note: str = "",
                  date=None) -> LedgerEntry:
    """N8 事后闭环：补「条数/耗时/落地路径/脱敏/异常」。缺 intent → 标 violation。

    R19：intent 查找改为「先按 Run 关联、再按 task_id」——与守卫同一判据，
    避免用户自定义 id 后 receipt 反查不到 intent 而被误标 violation。

    R54（2026-11-25）：两处口径与 intent 对齐（14 列台账的前后记录一致）：
      ① **account 继承 intent**——14 列台账的「账号(小号代号)」是同一次采集的
        同一账号，intent 记 `socks-A` 而 receipt 空着会让前后记录看着像两次
        不同主体的采集。
      ② **date 默认取 intent 的采集日**——台账历史 6 行 receipt 的日期都是
        **采集日**（不是回填日）；周频次核对按日期算本周，填回填日会把
        「本周采集」算到下一周。用 intent 日期才是「这次采集什么时候发生」。
        调用方显式传 date 可覆盖。
    """
    task_id = validate_task_id(task_id)
    intent = (LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.INTENT).first()
              or LedgerEntry.objects.filter(task_id=task_id,
                                            phase=LedgerEntry.Phase.INTENT).first())
    violation = intent is None
    entry, created = LedgerEntry.objects.get_or_create(
        task_id=task_id, phase=LedgerEntry.Phase.RECEIPT,
        defaults=dict(
            date=date or (intent.date if intent else timezone.localdate()),
            platform=intent.platform if intent else (run.params or {}).get("platform", ""),
            mode=intent.mode if intent else (run.params or {}).get("mode", ""),
            query=intent.query if intent else (run.params or {}).get("query", ""),
            purpose=intent.purpose if intent else "",
            account=intent.account if intent else "",
            operator=intent.operator if intent else "本人",
            run=run, violation=violation,
        ),
    )
    # 同 Run 重复回填（幂等更新）时也要补齐继承字段 —— get_or_create 的
    # defaults 只在首次创建生效，重复回填若 intent 侧后来补了账号，这里要跟上。
    if intent is not None:
        if not entry.account and intent.account:
            entry.account = intent.account
        if not entry.operator and intent.operator:
            entry.operator = intent.operator
    entry.count = count
    entry.minutes = minutes
    entry.path = path
    entry.desensitize = desensitize
    entry.anomaly = anomaly
    if note:
        entry.note = note
    entry.save()
    return entry


def close_void(run: Run, *, task_id: str, reason: str, note: str = "", date=None) -> LedgerEntry:
    """N8 **作废**闭环（第三段，R56 2026-11-25）：登记了，但采集**从未执行**。

    适用场景：N0 intent 登记成功、N3 被配额闸门（interval_24h / weekly_max 等）
    拦截或人工放弃，台账只剩 intent —— 悬挂态。

    为什么不给它写 receipt：
      - receipt 的语义是「执行结果闭环」（条数/耗时/落地路径/脱敏）；
        给一个从未采集的任务写 receipt（count=0）＝把「没跑」记成「跑了零产出」，
        是失真，且 14 列台账会被审计者误读为「采集了 0 条」。
      - 删掉 intent 行会抹掉「曾申请过采集许可」的留痕（R-3 对策：不要删台账行）。

    void 段的语义：**这条登记作废，本次没有采集行为**。
      - count=0 / minutes=0 / path=''（如实表达「无产出」）；
      - anomaly 记**未执行原因**（如 `N3 BLOCKED：weekly_max`）；
      - **不计入采集频次**——`compliance._platform_history` 只取 phase=receipt，
        所以作废登记不会消耗周配额（没采集就不该占额度）。

    与 receipt 互斥：同一 task_id 已写 receipt 时再写 void 会被拒绝
    （同一任务只能有一种终态，避免台账出现两条互相矛盾的闭环）。
    """
    task_id = validate_task_id(task_id)
    intent = (LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.INTENT).first()
              or LedgerEntry.objects.filter(task_id=task_id,
                                            phase=LedgerEntry.Phase.INTENT).first())
    exists_receipt = LedgerEntry.objects.filter(
        run=run, phase=LedgerEntry.Phase.RECEIPT).exists() or \
        LedgerEntry.objects.filter(task_id=task_id,
                                   phase=LedgerEntry.Phase.RECEIPT).exists()
    if exists_receipt:
        raise LedgerError("already_closed",
                          f"任务「{task_id}」已有 N8 receipt（真实采集结果）——"
                          f"不能改判为作废；如需更正请改写 receipt 行本身")
    entry, _created = LedgerEntry.objects.get_or_create(
        task_id=task_id, phase=LedgerEntry.Phase.VOID,
        defaults=dict(
            date=date or (intent.date if intent else timezone.localdate()),
            platform=intent.platform if intent else (run.params or {}).get("platform", ""),
            mode=intent.mode if intent else (run.params or {}).get("mode", ""),
            query=intent.query if intent else (run.params or {}).get("query", ""),
            purpose=intent.purpose if intent else "",
            account=intent.account if intent else "",
            operator=intent.operator if intent else "本人",
            count=0, minutes=0.0, path="",
            desensitize="不适用（未执行采集）",
            anomaly=reason or "未执行",
            note=note, run=run, violation=False,
        ),
    )
    # 幂等重放：刷新可变字段（原因/备注可能被修订）
    if reason:
        entry.anomaly = reason
    if note:
        entry.note = note
    if intent is not None:
        if not entry.account and intent.account:
            entry.account = intent.account
        if not entry.operator and intent.operator:
            entry.operator = intent.operator
    entry.save()
    return entry


def has_intent(task_id: str) -> bool:
    """按 task_id 判是否已登记（保留给 scripts 侧/外部查询用）。"""
    return LedgerEntry.objects.filter(task_id=task_id, phase=LedgerEntry.Phase.INTENT).exists()


def has_intent_for_run(run: Run) -> bool:
    """按 Run 关联判是否已做 N0 事前登记 —— **守卫的权威判据**（R19）。

    为什么不用 task_id 字符串匹配：用户在 N0 可按自己习惯写 id（填写即权威），
    字符串匹配会让「Run.params 的系统默认 id」与「台账里用户写的 id」分叉，
    从而把已登记误判成未登记（线上 Run#11 即此因）。Run ↔ intent 是 1:N 关联，
    走外键判定与 id 写法无关，是唯一无歧义的判据。
    """
    return LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.INTENT).exists()


def intent_task_id_for_run(run: Run) -> str:
    """取该 Run 已登记的 task_id（无则空串）——供守卫报错时给出准确指向。"""
    e = LedgerEntry.objects.filter(run=run, phase=LedgerEntry.Phase.INTENT).first()
    return e.task_id if e else ""
