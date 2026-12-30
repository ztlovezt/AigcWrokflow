"""P2-06：原子锁稿与唯一当前锁（CreativeLock + Decision 作用域 + Artifact revision）。

生成于 Django 5.2.18，2026-12-05。`makemigrations` 的原始输出里含两条与本任务
无关的 `AlterField`（`ledgerentry.phase` / `run.status`）—— 那是**迁移前就存在**
的模型/迁移漂移，不属于 P2-06 范围，**已剔除**（不动它们，避免把无关变更
混进本次迁移与回退路径）。

⚠️ 剔除后 `makemigrations --check` 会仍报告这两条漂移 —— 这是**既有状态**，
不是本次引入。处置见交付说明「新增·待裁决」第 1 条。

---- 本迁移的核心：唯一当前锁约束 ----
「唯一当前锁」不能用 `unique_together(scope, is_current)` 实现 —— 那会让同一
scope **总共**只能有一行，历史行就存不下了（与「历史恢复创建新 revision」
「旧 Artifact 不被覆盖」直接冲突）。

正解是**部分唯一索引**（partial unique index）：

    CREATE UNIQUE INDEX core_creativelock_current_uniq
        ON core_creativelock (scope) WHERE is_current = 1

它表达的是「同一 scope **至多一行** is_current=1」，而历史行（is_current=0）
不受任何限制。SQLite 3.8.0+ 与 MySQL 8 均支持 partial index。

**这个约束由数据库保证，不是应用代码自觉** —— 并发下第二个写入者会被
IntegrityError 拒绝（配合 CAS 条件 UPDATE，形成两层防线）。

Django 的 `AddIndex(condition=...)` 生成的正是 partial unique index。
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_run_orchestration"),
    ]

    operations = [
        # ------------------------------------------------------------------
        # ① Decision 的对象作用域（纯增量：可空，存量 58 行一行不改、不回填）
        #
        # 缺口事实（迁移前 `models.py` L228–L230）：Decision 无 run 外键、
        # 无唯一当前锁约束 → 「按 gate+hash 匹配」会让同 hash 跨 Run 串用。
        #
        # 唯一当前锁由新表 CreativeLock 承担（Decision=生产批准，
        # CreativeLock=创作锁，分层不双写 —— D2 / [R] L444）。
        # ------------------------------------------------------------------
        migrations.AddField(
            model_name="decision",
            name="project_id",
            field=models.CharField(
                blank=True, db_index=True, default="", max_length=64
            ),
        ),
        migrations.AddField(
            model_name="decision",
            name="run",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="decisions",
                to="core.run",
            ),
        ),
        migrations.AddField(
            model_name="decision",
            name="stage",
            field=models.CharField(
                blank=True, db_index=True, default="", max_length=16
            ),
        ),
        migrations.AddField(
            model_name="decision",
            name="target_revision",
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="decision",
            index=models.Index(
                fields=["project_id", "stage", "target_hash"],
                name="core_decisi_project_c42363_idx",
            ),
        ),
        # ------------------------------------------------------------------
        # ② Artifact.revision —— 锁稿 CAS 的比对基准
        #
        # `db_default=1` 与 `Run.orchestration` 同理（见 models.py 上方注释）：
        # SQLite 的 ALTER TABLE ADD COLUMN 不带 DB 级默认值 → 新列 NOT NULL
        # 且无默认 → 未重启的旧进程 INSERT 会撞 IntegrityError。
        # 加 db_default 后，加字段**不要求**「所有进程同时重启」。
        # ------------------------------------------------------------------
        migrations.AddField(
            model_name="artifact",
            name="revision",
            field=models.IntegerField(db_default=1, default=1),
        ),
        # ------------------------------------------------------------------
        # ③ CreativeLock —— 创作锁的唯一当前头
        # ------------------------------------------------------------------
        migrations.CreateModel(
            name="CreativeLock",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("scope", models.CharField(db_index=True, max_length=256)),
                (
                    "project_id",
                    models.CharField(
                        blank=True, db_index=True, default="", max_length=64
                    ),
                ),
                (
                    "stage",
                    models.CharField(
                        blank=True, db_index=True, default="", max_length=16
                    ),
                ),
                ("target_hash", models.CharField(max_length=64)),
                ("target_revision", models.IntegerField()),
                (
                    "dependency_manifest_hash",
                    models.CharField(db_index=True, max_length=64),
                ),
                ("revision", models.IntegerField(default=1)),
                ("is_current", models.BooleanField(default=True)),
                ("operator", models.CharField(default="本人", max_length=64)),
                ("reason", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["-id"],
            },
        ),
        migrations.AddField(
            model_name="creativelock",
            name="artifact",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="creative_locks",
                to="core.artifact",
            ),
        ),
        migrations.AddField(
            model_name="creativelock",
            name="supersedes",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="superseded_by",
                to="core.creativelock",
            ),
        ),
        migrations.AddIndex(
            model_name="creativelock",
            index=models.Index(
                fields=["scope", "is_current"], name="core_creati_scope_97d792_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="creativelock",
            index=models.Index(
                fields=["project_id", "stage"], name="core_creati_project_421489_idx"
            ),
        ),
        # ------------------------------------------------------------------
        # ④ **唯一当前锁约束** —— 部分唯一索引（数据库级保证）
        #
        # 同一 scope 至多一行 is_current=1；历史行（is_current=0）不受限。
        # 这是本迁移**最关键**的一条：并发锁稿时第二个写入者由数据库拒绝。
        #
        # 注：部分唯一索引必须用 `UniqueConstraint(condition=...)` 表达
        # （`AddIndex` 的 `condition` 不带 UNIQUE 语义）。
        # ------------------------------------------------------------------
        migrations.AddConstraint(
            model_name="creativelock",
            constraint=models.UniqueConstraint(
                fields=["scope"],
                condition=models.Q(is_current=True),
                name="core_creativelock_current_uniq",
            ),
        ),
    ]
