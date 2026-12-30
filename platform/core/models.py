"""四张表 + 熔断计数表（方案 §2.3，M1 范围）。

M1 只建 run / node_task / artifact / ledger_entry 四张主表 + circuit_breaker
（盲区用例 B3 的迁移验证需要它）。review_* 表随 M2 的 N4.5 一起落。
"""
from __future__ import annotations

from django.db import models
from django.utils import timezone


class Run(models.Model):
    """Run"""

    class Stage(models.TextChoices):
        P0 = 'P0', '准备'
        P1 = 'P1', '对标'
        P2 = 'P2', '定位'
        P3 = 'P3', '起量'
        P4 = 'P4', '迭代'
        P5 = 'P5', '转化'
        P6 = 'P6', '收口'

    class Status(models.TextChoices):
        DONE = 'DONE', '完成'
        GATE_REVIEW = 'GATE_REVIEW', '阶段 Gate 待确认'
        PENDING = 'PENDING', '待启动'
        RUNNING = 'RUNNING', '进行中'
        VOID = 'VOID', '作废'
        FAILED = 'FAILED', '失败'

    stage = models.CharField(choices=[('P0', '准备'), ('P1', '对标'), ('P2', '定位'), ('P3', '起量'), ('P4', '迭代'), ('P5', '转化'), ('P6', '收口')], default='P0', max_length=2)

    status = models.CharField(choices=[('PENDING', '待启动'), ('RUNNING', '进行中'), ('GATE_REVIEW', '阶段 Gate 待确认'), ('DONE', '完成'), ('FAILED', '失败'), ('VOID', '作废')], default='PENDING', max_length=16)

    current_node = models.CharField(blank=True, default='', max_length=8)

    params = models.JSONField(blank=True, default=dict)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    definition_snapshot = models.JSONField(blank=True, default=dict)

    pipeline_key = models.CharField(blank=True, default='', max_length=64)

    pipeline_version = models.IntegerField(blank=True, null=True)

    orchestration = models.JSONField(blank=True, db_default={}, default=dict)



class NodeTask(models.Model):
    """NodeTask"""

    class Status(models.TextChoices):
        AWAIT_HUMAN = 'AWAIT_HUMAN', '待人工'
        BLOCKED = 'BLOCKED', '阻塞'
        COOLDOWN = 'COOLDOWN', '熔断冷却'
        DONE = 'DONE', '完成'
        FAILED = 'FAILED', '失败'
        PENDING = 'PENDING', '待调度'
        RUNNING = 'RUNNING', '执行中'
        QUARANTINED = 'QUARANTINED', '月度停采'

    node_key = models.CharField(max_length=8)

    status = models.CharField(choices=[('PENDING', '待调度'), ('RUNNING', '执行中'), ('BLOCKED', '阻塞'), ('AWAIT_HUMAN', '待人工'), ('COOLDOWN', '熔断冷却'), ('QUARANTINED', '月度停采'), ('FAILED', '失败'), ('DONE', '完成')], default='PENDING', max_length=16)

    adapter = models.CharField(blank=True, default='', max_length=64)

    attended = models.BooleanField(default=False)

    input_artifacts = models.JSONField(blank=True, default=list)

    output_artifacts = models.JSONField(blank=True, default=list)

    progress = models.JSONField(blank=True, default=dict)

    reason_code = models.CharField(blank=True, default='', max_length=64)

    reason_text = models.TextField(blank=True, default='')

    started_at = models.DateTimeField(blank=True, null=True)

    finished_at = models.DateTimeField(blank=True, null=True)

    cool_until = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='nodes')

    class Meta:
        unique_together = [('run', 'node_key')]


class Artifact(models.Model):
    """Artifact"""

    class MaterialClass(models.TextChoices):
        CLIENT = 'client', '客户素材'
        OWN = 'own', '自有素材'
        PUBLIC = 'public', '公开采集'

    class Status(models.TextChoices):
        DRAFT = 'draft', '草稿（N5 内核试算等）'
        OK = 'ok', '正式'
        PARTIAL = 'partial', '失败现场保留'

    type = models.CharField(max_length=32)

    path = models.CharField(max_length=512)

    schema_version = models.CharField(blank=True, default='', max_length=32)

    checksum = models.CharField(blank=True, default='', max_length=64)

    material_class = models.CharField(choices=[('public', '公开采集'), ('own', '自有素材'), ('client', '客户素材')], default='public', max_length=8)

    status = models.CharField(choices=[('draft', '草稿（N5 内核试算等）'), ('ok', '正式'), ('partial', '失败现场保留')], default='ok', max_length=8)

    scoring_path = models.CharField(blank=True, default='', max_length=1)

    meta = models.JSONField(blank=True, default=dict)

    created_at = models.DateTimeField(auto_now_add=True)

    node_task = models.ForeignKey(NodeTask, on_delete=models.SET_NULL, related_name='artifacts', null=True, blank=True)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='artifacts')

    asset_key = models.CharField(blank=True, db_index=True, default='', max_length=160)

    revision = models.IntegerField(db_default=1, default=1)

    class Meta:
        unique_together = [('run', 'type', 'path')]


class LedgerEntry(models.Model):
    """LedgerEntry"""

    class Phase(models.TextChoices):
        INTENT = 'intent', 'N0 事前登记'
        RECEIPT = 'receipt', 'N8 事后闭环'
        VOID = 'void', 'N8 作废闭环'

    task_id = models.CharField(max_length=32)

    phase = models.CharField(choices=[('intent', 'N0 事前登记'), ('receipt', 'N8 事后闭环'), ('void', 'N8 作废闭环')], max_length=8)

    date = models.DateField()

    platform = models.CharField(max_length=16)

    mode = models.CharField(max_length=16)

    query = models.CharField(max_length=256)

    count = models.IntegerField(default=0)

    minutes = models.FloatField(default=0)

    purpose = models.CharField(blank=True, default='', max_length=256)

    path = models.CharField(blank=True, default='', max_length=512)

    account = models.CharField(blank=True, default='', max_length=32)

    desensitize = models.CharField(blank=True, default='', max_length=256)

    anomaly = models.CharField(blank=True, default='', max_length=256)

    operator = models.CharField(blank=True, default='本人', max_length=32)

    note = models.TextField(blank=True, default='')

    violation = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    run = models.ForeignKey(Run, on_delete=models.SET_NULL, related_name='ledger_entries', null=True, blank=True)

    class Meta:
        unique_together = [('task_id', 'phase')]


class Decision(models.Model):
    class Gate(models.TextChoices):
        CAL = 'CAL', 'CAL 能力档案校准'
        N1 = 'N1', 'N1 分析后'
        N2 = 'N2', 'N2 单元划分'
        N3 = 'N3', 'N3 提示词定稿'
        N4 = 'N4', 'N4 样片放行'
        N45 = 'N4.5', 'N4.5 批次决议'
        N5 = 'N5', 'N5 成本确认'
        N6 = 'N6', 'N6 许可终审'
        L0 = 'L0', 'L0 许可硬阻断预检'

    class TargetType(models.TextChoices):
        ANALYSIS = 'analysis', '批次分析报告'
        CAPABILITY = 'capability', '能力档案'
        PLAN = 'plan', '执行计划'
        BREAKDOWN = 'breakdown', '拆解结果'
        QA = 'qa', '质检报告'
        ASSEMBLY = 'assembly', '拼回结果'
        RELEASE = 'release', '发布'

    class Verdict(models.TextChoices):
        APPROVE = 'approve', '通过'
        PARTIAL = 'partial', '部分通过'
        REJECT = 'reject', '驳回'
        REVISE = 'revise', '修改后通过'

    gate = models.CharField(choices=[('N1', 'N1 分析后'), ('N2', 'N2 单元划分'), ('N3', 'N3 提示词定稿'), ('N4', 'N4 样片放行'), ('N5', 'N5 成本确认'), ('N6', 'N6 许可终审'), ('L0', 'L0 许可硬阻断预检'), ('CAL', 'CAL 能力档案校准'), ('N4.5', 'N4.5 批次决议')], max_length=4)

    target_type = models.CharField(choices=[('breakdown', '拆解结果'), ('plan', '执行计划'), ('qa', '质检报告'), ('assembly', '拼回结果'), ('release', '发布'), ('analysis', '批次分析报告'), ('capability', '能力档案')], max_length=16)

    target_id = models.CharField(blank=True, default='', max_length=64)

    target_hash = models.CharField(max_length=64)

    verdict = models.CharField(choices=[('approve', '通过'), ('partial', '部分通过'), ('revise', '修改后通过'), ('reject', '驳回')], max_length=16)

    reason = models.TextField(blank=True, default='')

    operator = models.CharField(default='本人', max_length=64)

    at = models.DateTimeField(auto_now_add=True)

    supersedes_hash = models.CharField(blank=True, default='', max_length=64)

    decision_budget_index = models.IntegerField(blank=True, null=True)

    legacy = models.BooleanField(default=False)

    review_evidence = models.JSONField(blank=True, default=dict)

    batch = models.CharField(blank=True, db_index=True, default='', max_length=64)

    per_finding_decisions = models.JSONField(blank=True, default=dict)

    project_id = models.CharField(blank=True, db_index=True, default='', max_length=64)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='decisions', null=True, blank=True)

    stage = models.CharField(blank=True, db_index=True, default='', max_length=16)

    target_revision = models.IntegerField(blank=True, null=True)


    def save(self, *args, **kwargs):
        """写库前按 `config/schemas/decision.schema.json` 校验（模型层强制，fail-closed）。

        与 `core.schema_loader.validate_schema` 同一条校验路径；
        失败抛 `ValueError`（调用方拿得到可读原因，而不是 500 的裸栈）。
        """
        from core.schema_loader import SchemaError, validate_schema
        if self.at is None:
            self.at = timezone.now()
        payload = {
            "schema": "video/decision/1",
            "gate": self.gate,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "target_hash": self.target_hash,
            "verdict": self.verdict,
            "reason": self.reason,
            "operator": self.operator,
            "at": self.at.isoformat() if self.at else "",
            "legacy": bool(self.legacy),
        }
        if self.review_evidence:
            payload["review_evidence"] = self.review_evidence
        try:
            validate_schema("decision", payload)
        except SchemaError as exc:
            raise ValueError(str(exc)) from exc
        return super().save(*args, **kwargs)

    @property
    def is_formal_only(self) -> bool:
        """是否为「形式批准」（缺复核痕迹 ⇒ 不计入有效决策）。

        口径来自 `config/schemas/decision.schema.json` 的 review_evidence 三种形态，
        且**随闸门所审对象而变**（把方案对象塞进 frames_sampled 是伪造痕迹，红队 H4）：

        ① N1（拆解复核，对象是原片单帧）→ `frames_sampled`；
        ② N2/N3/N5/N6（审方案本身）→ `reviewed_objects`；
        ③ N4/N4.5（审产物，无视频帧可抽）→ `artifacts`。

        legacy=true 是存量记录：不要求补录痕迹，恒为形式批准。
        """
        if self.legacy:
            return True
        ev = self.review_evidence or {}
        if self.gate == self.Gate.N1:
            return not bool(ev.get("frames_sampled"))
        if self.gate in (self.Gate.N4, self.Gate.N45):
            return not bool(ev.get("artifacts"))
        return not bool(ev.get("reviewed_objects"))
    class Meta:
        ordering = ['-id']
        indexes = [
            models.Index(fields=['gate', 'target_hash'], name='core_decisi_gate_594c8a_idx'),
            models.Index(fields=['project_id', 'stage', 'target_hash'], name='core_decisi_project_c42363_idx'),
        ]


class CreativeLock(models.Model):
    scope = models.CharField(db_index=True, max_length=256)

    project_id = models.CharField(blank=True, db_index=True, default='', max_length=64)

    stage = models.CharField(blank=True, db_index=True, default='', max_length=16)

    target_hash = models.CharField(max_length=64)

    target_revision = models.IntegerField()

    dependency_manifest_hash = models.CharField(db_index=True, max_length=64)

    revision = models.IntegerField(default=1)

    is_current = models.BooleanField(default=True)

    operator = models.CharField(default='本人', max_length=64)

    reason = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    artifact = models.ForeignKey(Artifact, on_delete=models.PROTECT, related_name='creative_locks')

    supersedes = models.ForeignKey('CreativeLock', on_delete=models.SET_NULL, related_name='superseded_by', null=True, blank=True)

    class Meta:
        ordering = ['-id']
        indexes = [
            models.Index(fields=['scope', 'is_current'], name='core_creati_scope_97d792_idx'),
            models.Index(fields=['project_id', 'stage'], name='core_creati_project_421489_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['scope'], name='core_creativelock_current_uniq', condition=models.Q(is_current=True)),
        ]


class Asset(models.Model):
    class AssetType(models.TextChoices):
        CHARACTER = 'character', '角色'
        PROP = 'prop', '道具'
        SCENE = 'scene', '场景'
        PRODUCT = 'product', '产品'

    class Moderation(models.TextChoices):
        PASS = 'pass', 'PASS'

    class Origin(models.TextChoices):
        EXTERNAL_GEN = 'external_gen', 'EXTERNAL_GEN'
        OWN = 'own', 'OWN'
        REF_FRAMES = 'ref_frames', 'REF_FRAMES'

    class Rendering(models.TextChoices):
        PHOTOREAL = 'photoreal', '写实'
        STYLIZED_TECHNICAL_BOARD = 'stylized_technical_board', '风格化技术板'

    asset_id = models.CharField(max_length=64, unique=True)

    asset_type = models.CharField(choices=[('product', '产品'), ('character', '角色'), ('scene', '场景'), ('prop', '道具')], default='character', max_length=16)

    views = models.JSONField(blank=True, default=list)

    rendering = models.CharField(choices=[('photoreal', '写实'), ('stylized_technical_board', '风格化技术板')], default='photoreal', max_length=32)

    immutable = models.JSONField(blank=True, default=list)

    mutable = models.JSONField(blank=True, default=list)

    source = models.JSONField(blank=True, default=dict)

    moderation = models.JSONField(blank=True, default=dict)

    content_sha256 = models.CharField(blank=True, default='', max_length=64)

    material_class = models.CharField(default='public', max_length=8)

    created_at = models.DateTimeField(auto_now_add=True)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='assets', null=True, blank=True)

    path = models.CharField(blank=True, default='', max_length=512)


    @property
    def origin(self) -> str:
        """资产的来源（登记时写进 source["origin"]）。"""
        return (self.source or {}).get("origin") or ""

    @property
    def is_usable(self) -> bool:
        """资产是否可用：已审通过 **且** 有内容哈希。

        口径（asset_registry.by_slot）：只认『已审通过 + 有内容哈希』的资产，
        外部生图未放行的一律不算。
        """
        result = (self.moderation or {}).get("result") or ""
        return bool(self.content_sha256) and result == self.Moderation.PASS
    class Meta:
        ordering = ['asset_id']


class ExecutionAttempt(models.Model):
    class State(models.TextChoices):
        CANCELLED = 'CANCELLED', '已取消'
        FAILED = 'FAILED', '失败'
        HEALING = 'HEALING', '自愈返工中'
        QUEUED = 'QUEUED', '已入队'
        RECONCILE_REQUIRED = 'RECONCILE_REQUIRED', '待对账'
        RUNNING = 'RUNNING', '执行中'
        STARTING = 'STARTING', '启动中'
        SUBMITTED = 'SUBMITTED', '已提交外部'
        SUBMITTING = 'SUBMITTING', '提交外部中'
        SUCCEEDED = 'SUCCEEDED', '成功'

    node_key = models.CharField(max_length=16)

    plan_hash = models.CharField(max_length=64)

    attempt_no = models.IntegerField(default=1)

    state = models.CharField(choices=[('QUEUED', '已入队'), ('STARTING', '启动中'), ('SUBMITTING', '提交外部中'), ('SUBMITTED', '已提交外部'), ('RUNNING', '执行中'), ('HEALING', '自愈返工中'), ('SUCCEEDED', '成功'), ('FAILED', '失败'), ('RECONCILE_REQUIRED', '待对账'), ('CANCELLED', '已取消')], default='QUEUED', max_length=24)

    job_key = models.CharField(blank=True, db_index=True, default='', max_length=160)

    interpreter = models.CharField(blank=True, default='', max_length=64)

    code_hash = models.CharField(blank=True, default='', max_length=64)

    config_hash = models.CharField(blank=True, default='', max_length=64)

    request_key = models.CharField(blank=True, db_index=True, default='', max_length=128)

    payload_hash = models.CharField(blank=True, default='', max_length=64)

    external_id = models.CharField(blank=True, default='', max_length=128)

    lease_owner = models.CharField(blank=True, default='', max_length=64)

    lease_expires_at = models.DateTimeField(blank=True, null=True)

    fencing_token = models.IntegerField(default=0)

    pid = models.IntegerField(blank=True, null=True)

    log_path = models.CharField(blank=True, default='', max_length=512)

    exit_code = models.IntegerField(blank=True, null=True)

    error = models.TextField(blank=True, default='')

    heal = models.JSONField(blank=True, default=dict)

    started_at = models.DateTimeField(blank=True, null=True)

    finished_at = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    node = models.ForeignKey(NodeTask, on_delete=models.CASCADE, related_name='attempts', null=True, blank=True)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='attempts')

    class Meta:
        ordering = ['-id']
        indexes = [
            models.Index(fields=['run', 'node_key', 'attempt_no'], name='core_execut_run_id_4ce3d6_idx'),
            models.Index(fields=['job_key'], name='core_execut_job_key_c95428_idx'),
        ]


class Outbox(models.Model):
    class State(models.TextChoices):
        DISPATCHED = 'DISPATCHED', '已派发'
        PENDING = 'PENDING', '待派发'
        SKIPPED = 'SKIPPED', '跳过'
        FAILED = 'FAILED', '派发失败'

    job_key = models.CharField(max_length=160, unique=True)

    node_key = models.CharField(max_length=16)

    plan_hash = models.CharField(max_length=64)

    attempt_no = models.IntegerField(default=1)

    state = models.CharField(choices=[('PENDING', '待派发'), ('DISPATCHED', '已派发'), ('SKIPPED', '跳过'), ('FAILED', '派发失败')], default='PENDING', max_length=16)

    dispatched_at = models.DateTimeField(blank=True, null=True)

    attempts = models.IntegerField(default=0)

    last_error = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)

    node = models.ForeignKey(NodeTask, on_delete=models.CASCADE, related_name='outbox_rows', null=True, blank=True)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name='outbox_rows')

    class Meta:
        ordering = ['id']


class CircuitBreaker(models.Model):
    """CircuitBreaker"""

    class State(models.TextChoices):
        COOLDOWN = 'cooldown', '冷却中'
        OK = 'ok', '正常'
        QUARANTINED = 'quarantined', '本月停采'

    platform = models.CharField(max_length=16)

    month_bucket = models.CharField(max_length=7)

    fail_count = models.IntegerField(default=0)

    state = models.CharField(choices=[('ok', '正常'), ('cooldown', '冷却中'), ('quarantined', '本月停采')], default='ok', max_length=12)

    cool_until = models.DateTimeField(blank=True, null=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('platform', 'month_bucket')]


class ProjectRegistry(models.Model):
    """项目登记册：把**宿主侧的工作区标识**登记成平台侧的 `project_id`。

    **为什么需要它**：原创工作台按 `project_id` 投影阶段事实，但 `project_id`
    不该由前端自己编——它必须由**平台侧登记后回传**，否则同一个工作区在不同
    入口会拿到不同的 id，阶段链与锁稿就对不上。

    **口径**：
    * `workspace_key` 由调用方给出，**必须**已含账号/容器前缀（隔离在 key 里，
      平台不再自行拼接，也不做第二套租户模型）；
    * `project_id` 由 `workspace_key` **确定性派生**（见 `film_bridge.projects`），
      同一 key 永远得到同一 id ⇒ 重复登记是幂等的；
    * 本表**只登记映射**，不承载创作事实（事实仍在 Artifact / CreativeLock）。
    """

    workspace_key = models.CharField(max_length=256, unique=True)

    project_id = models.CharField(max_length=64, unique=True, db_index=True)

    display_name = models.CharField(blank=True, default='', max_length=160)

    meta = models.JSONField(blank=True, default=dict)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-id']


# ---------------------------------------------------------------------------
# P4-01（本剧资产库 · Y11）：创作态资产的「身份 — 版本 — 选用」三件套。
#
# 【为什么模型定义在 film_bridge/assets.py 而不是这里】
#   本文件承载 T5 生产链的核心模型（Run/Artifact/Decision/CreativeLock/Asset…），
#   历史上曾被误覆盖过一次并经三条独立证据恢复。为避免再次把**创作态**模型
#   混进**生产态**模型文件，定义放在 film_bridge/assets.py，这里**只做导入**，
#   让 Django 的 app registry 发现它们（否则不会生成迁移）。
#
# 【与既有 core.Asset 的关系】
#   `core.Asset` 是 **T5 生产侧**资产（已批准的生产产物，走 Decision/回执链）；
#   这里是 **创作态**资产（角色卡/场景/道具/分镜图）的身份-版本-选用。
#   **不是同一件事**，故新建而不复用、不改动既有表。
# ---------------------------------------------------------------------------
from .film_bridge.assets import (  # noqa: E402,F401  (Django 需要模型被导入)
    AssetIdentity,
    AssetRevision,
    AssetSelection,
)

