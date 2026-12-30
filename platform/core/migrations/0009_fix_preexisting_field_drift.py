"""P2-06 补遗：收拾**既有**的模型/迁移漂移（`ledgerentry.phase` / `run.status`）。

== 这条迁移在补什么 ==

`makemigrations --check` 在 P2-06 之前就是**不干净**的：模型里的
`LedgerEntry.phase` 与 `Run.status` 字段定义（含 `choices`）与**已应用的**
迁移文件不一致 —— Django 认为还有两条 `AlterField` 没落地。

漂移的来源（回溯 `0001_initial.py` 之后的模型演进）：
  · `LedgerEntry.phase` 的 `choices` 在 R56（2026-11-25）加了第三段
    `void`（「N8 作废闭环」）；
  · `Run.status` 的 `choices` 同样加了 `VOID`（「作废」），
    并把 `GATE_REVIEW` 放进选项集。

**这些改动从未被写进迁移文件** —— 模型改了、迁移没改，于是漂移一直悬着。

== 为什么在 P2-06 单独开一条（而不是塞进 0008）==

0008（`p2_06_creative_lock`）是 P2-06 的主迁移，已被**验证过**、
也已被 R-4 的**逐行比对**覆盖过。往里塞无关变更会：
  ① 把「锁稿相关」与「漂移收拾」两条独立关注点混进一个迁移；
  ② 破坏 0008 的回退路径 —— 回退 0008 会连带把漂移一起回退掉，
     而那两处漂移**与锁稿无关**，不该随锁稿回退而回退。

故独立成 0009，**只**处理这两处漂移，**不夹带任何其他变更**。

== 这条迁移做了什么（实际影响）==

`AlterField` 改的是 **`choices`（应用层元数据）**，而 SQLite 的
`AlterField` 对 `CharField` 的 `choices` 变更会重建表（保留数据）。
**数据库层面**的实际变化：
  · `core_ledgerentry.phase` 的 DDL 不变（仍是 `varchar(8) NOT NULL`），
    变的只是 Django 记录的合法取值集合；
  · `core_run.status` 同理（Django 3.0+ 起 `choices` **不**产生
    DB 级 CHECK 约束）。

⚠️ 因此**行数据不会被改写** —— 迁移前后 `core_ledgerentry` 与 `core_run`
的行数与内容都应保持不变。

== 回退 ==

    python manage.py migrate core 0008

回退后 `makemigrations --check` 会**重新报告**这两条漂移
（即回到本次修复之前的状态）—— 这是**预期的**，因为漂移本来就在那。
"""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0008_p2_06_creative_lock"),
    ]

    operations = [
        # R56（2026-11-25）引入的第三段「作废闭环」：N0 登记过但采集从未执行
        # （N3 被配额闸门拦截 / 人工放弃）的 Run，需要与「跑了但出错」（FAILED）
        # 区分的台账留痕口径 —— void 段既保留留痕，又**不计入**采集频次。
        migrations.AlterField(
            model_name="ledgerentry",
            name="phase",
            field=models.CharField(
                choices=[
                    ("intent", "N0 事前登记"),
                    ("receipt", "N8 事后闭环"),
                    ("void", "N8 作废闭环"),
                ],
                max_length=8,
            ),
        ),
        # 同源的 Run 级 VOID 状态（与台账 void 段配套）。
        migrations.AlterField(
            model_name="run",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING", "待启动"),
                    ("RUNNING", "进行中"),
                    ("GATE_REVIEW", "阶段 Gate 待确认"),
                    ("DONE", "完成"),
                    ("FAILED", "失败"),
                    ("VOID", "作废"),
                ],
                default="PENDING",
                max_length=16,
            ),
        ),
    ]
