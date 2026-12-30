import os
import re

from rest_framework import serializers

from . import node_labels
from .models import Artifact, Decision, LedgerEntry, NodeTask, Run

# 产物行数：从 artifact_store.register 写入的 meta.warns 里解析（形如「共 248 行」）
_RE_LINE_COUNT = re.compile(r"共\s*(\d+)\s*行")


class NodeTaskSerializer(serializers.ModelSerializer):
    cooldown_remaining_sec = serializers.SerializerMethodField()
    biz = serializers.SerializerMethodField()
    artifacts = serializers.SerializerMethodField()

    class Meta:
        model = NodeTask
        fields = ["id", "node_key", "status", "adapter", "attended", "progress",
                  "reason_code", "reason_text", "cooldown_remaining_sec",
                  "started_at", "finished_at", "updated_at", "biz", "artifacts"]

    def get_cooldown_remaining_sec(self, obj):
        from .statemachine import cooldown_remaining_sec
        return cooldown_remaining_sec(obj)

    def get_artifacts(self, obj):
        """本节点产出的附件（可点击下载）。

        归属口径：优先按 Artifact.node_task 外键（真实产出节点 = N3）；
        再回退到 NodeTask.output_artifacts（登记时冗余写入的 id 列表，
        N4 与 N3 共享同一批产物）。两者取并集后按 id 去重。
        """
        arts = list(obj.artifacts.all())
        known = {a.id for a in arts}
        for aid in (obj.output_artifacts or []):
            if aid in known:
                continue
            a = Artifact.objects.filter(pk=aid).first()
            if a:
                arts.append(a)
                known.add(a.id)
        arts.sort(key=lambda a: (a.type, a.id))
        return ArtifactSerializer(arts, many=True).data

    def get_biz(self, obj):
        """业务视角标签（用户看到的步骤名 + 阶段归属 + 处理内容摘要 + 适配器职责）。"""
        lab = node_labels.label_of(obj.node_key)
        lab["summary"] = self._summary(obj)
        lab["detail_url"] = f"/api/tasks/{obj.id}"
        # 适配器：取节点上的绑定值（create_run 时写入），缺省回落到映射表
        adapter_name = obj.adapter or node_labels.adapter_of(obj.node_key)
        lab["adapter"] = node_labels.adapter_role(adapter_name)
        return lab

    @staticmethod
    def _summary(obj):
        """节点「处理内容」摘要：优先取 progress 里的计划/产出，其次取原因码。

        **RUNNING 必须说清楚「正在干什么」**（2026-11-24 修复）：
        旧实现对非 DONE 节点一律返回「待执行」——可节点状态明明是 RUNNING、
        采集进度 phase=done、已落盘 297 条，节点卡上却写着「待执行」。
        这让「节点状态」与「任务实际执行」在界面上自相矛盾，
        也是本次 Run #91 排查中最容易被误读为「任务没跑」的地方。

        口径（后端给值，前端只呈现）：
          ① progress.hint 优先（采集类节点已有专门文案）；
          ② 采集类（有 progress.phase）→ 按 phase 给真实进度；
          ③ progress.plan → 采集命令计划；
          ④ reason_code → 原因码；
          ⑤ DONE → 已完成；RUNNING → 执行中；其余 → 待执行。
        """
        p = obj.progress or {}
        if p.get("hint"):
            return p["hint"]
        phase = str(p.get("phase") or "")
        if phase:
            # 采集类节点：phase 是服务端判定的执行态，直接映射成人话
            done = p.get("done")
            unit = p.get("unit") or "条"
            done_txt = f"已落盘 {done} {unit}" if done not in (None, "") else ""
            label = {
                "starting": "启动中",
                "connecting": "连接浏览器",
                "searching": "检索中",
                "collecting": "落盘中",
                "done": "采集完成，待接受产物",
                "failed": "采集失败",
                "stopped": "已停止",
                "idle": "未启动",
            }.get(phase, phase)
            return " · ".join(x for x in (label, done_txt) if x)
        if p.get("plan"):
            n = len(p["plan"])
            pre = len(p.get("preflight") or [])
            return f"已生成 {n} 条采集命令" + (f"（另有 {pre} 步前置）" if pre else "")
        if obj.reason_code:
            return f"{obj.reason_code}：{obj.reason_text}"[:80]
        if obj.status == "DONE":
            return "已完成"
        if obj.status == "RUNNING":
            return "执行中"
        return "待执行"


class RunSerializer(serializers.ModelSerializer):
    nodes = NodeTaskSerializer(many=True, read_only=True)
    artifacts = serializers.SerializerMethodField()
    # R26：N5 交付物是否就绪（轻量摘要，供 Run 列表的 N5 节点卡与入口按钮判定）
    n5 = serializers.SerializerMethodField()
    # 阶段 2：N6 深挖状态（选片 + 交付物就绪），供 Run 列表 N6 入口与发起页 N6 步骤
    n6 = serializers.SerializerMethodField()
    # 阶段 3：N7 拉片状态（骨架/草稿/正式卡阶段 + 待核验量），供 Run 列表 N7 入口
    n7 = serializers.SerializerMethodField()
    # N4.5 报告摘要——「产物分析」入口的冻结判据（报告已产出则冻结该入口）
    n45 = serializers.SerializerMethodField()
    # R55（2026-11-25）：N8 台账摘要（intent/receipt 双段 + 回填预填 + 缺口），
    # 供 Run 列表与发起页的「台账回填」入口判定与展示。
    n8 = serializers.SerializerMethodField()
    # 展示编号（2026-11-26）：两条轨道统一口径——复刻·作品名#id / 扫榜·作品名#id。
    # **后端算，前端不拼**（否则两条轨道各拼各的，很快漂移）。
    display_name = serializers.SerializerMethodField()
    # 轨道标记：remake（R / T5）/ collect（T1–T4），供前端按轨过滤。
    track = serializers.SerializerMethodField()

    class Meta:
        model = Run
        fields = ["id", "stage", "status", "current_node", "params",
                  "pipeline_key", "pipeline_version",
                  "display_name", "track",
                  "created_at", "updated_at", "nodes", "artifacts",
                  "n5", "n6", "n7", "n45", "n8"]

    def get_display_name(self, obj):
        from . import run_labels
        return run_labels.display_name(obj)

    def get_track(self, obj):
        from . import run_labels
        return run_labels.track_of(obj)

    def get_n8(self, obj):
        """N8 台账摘要：intent（事前登记）/ receipt（事后回填）双段 + 回填缺口。

        R55（2026-11-25）：新增——此前前端拿不到台账状态，只能靠用户手打
        `/api/ledger/receipt`，N8 回填在页面上**没有入口**。
        """
        from . import ledger
        entries = list(obj.ledger_entries.all().order_by("id"))
        intent = next((e for e in entries if e.phase == "intent"), None)
        receipt = next((e for e in entries if e.phase == "receipt"), None)
        void = next((e for e in entries if e.phase == "void"), None)
        node = obj.nodes.filter(node_key="N8").first()
        # 回填缺口：intent 在、receipt 缺、void 也缺 → 待回填（这是 N8 的真实待办）
        # R56：void（作废）也是一种闭环 —— 登记了但采集从未执行，如实闭合，
        # 不能让这类 Run 永远挂在「待回填」上。
        pending = bool(intent) and receipt is None and void is None
        closed = receipt or void
        return {
            "has_intent": intent is not None,
            "has_receipt": receipt is not None,
            "has_void": void is not None,
            "void_reason": void.anomaly if void else "",
            "pending": pending,
            "task_id": (intent or closed).task_id if (intent or closed) else
                       (obj.params or {}).get("task_id", ""),
            "violation": bool(receipt.violation) if receipt else False,
            "node_status": node.status if node else "PENDING",
            "count": receipt.count if receipt else 0,
            "minutes": receipt.minutes if receipt else 0.0,
            "date": str(closed.date) if closed else "",
            "account": (closed.account if closed else "") or
                       (intent.account if intent else ""),
            "operator": (closed.operator if closed else "") or
                        (intent.operator if intent else "本人"),
            "purpose": (closed.purpose if closed else "") or
                       (intent.purpose if intent else ""),
            "path": receipt.path if receipt else "",
            "desensitize": (closed.desensitize if closed else ""),
            "anomaly": (closed.anomaly if closed else ""),
            "note": (closed.note if closed else ""),
            "readonly": True,
        }

    def get_n5(self, obj):
        """只读摘要：不注册产物、不改节点状态；缺文件时不给假链接。"""
        from . import n5_derive
        return n5_derive.brief(obj)

    def get_n6(self, obj):
        """N6 摘要：选片状态 + 帧数 + 时长（只读扫描交付物，不驱动执行）。

        2026-11-14 起附带 `exec`：深挖**执行进程**的当前状态（跑没跑、到第几步），
        让 Run 列表的 N6 节点卡能在不点开弹层的情况下显示「正在下载…」。
        """
        from . import media_runner, n6_deep
        brief = n6_deep.brief(obj)
        brief["exec"] = media_runner.status(obj.id)
        return brief

    def get_n7(self, obj):
        """N7 摘要：拉片阶段 + 待核验量（只读扫描卡产物，不驱动执行）。"""
        from . import card_runner, n7_card
        brief = n7_card.brief(obj)
        brief["exec"] = card_runner.status(obj.id)
        return brief

    def get_n45(self, obj):
        """N4.5 报告摘要（只读）——「产物分析」按钮的冻结判据。

        报告已产出时 available=True，前端据此禁用「产物分析」入口
        （重跑会覆盖既有报告，须走节点详情里的显式入口）。
        """
        from . import analyzer_runner
        return analyzer_runner.report_summary(
            analyzer_runner.batch_name(obj))

    def get_artifacts(self, obj):
        """Run 维度的全部附件（跨节点去重后的清单）。

        同一路径可能对应多个 Artifact（MediaCrawler 按日期累加写同一文件），
        因此这里按 id 保留全部条目——前端按 artifact.id 定位下载，
        不会因路径相同而串到别的 Run 的产物上。
        """
        arts = sorted(obj.artifacts.all(), key=lambda a: (a.type, a.id))
        return ArtifactSerializer(arts, many=True).data


class ArtifactSerializer(serializers.ModelSerializer):
    """产物附件序列化。

    R24：补齐「附件链接」所需的展示字段——
      filename      文件名（path 的末段）
      size_bytes    磁盘实测字节数（文件缺失时为 null）
      line_count    登记时的行数（从 meta.warns 解析；解析不出为 null）
      download_url  可点击的下载链接（按 **artifact id** 定位，不暴露裸 path）
      exists        文件当前是否仍在磁盘（缺失时前端给出失效提示而非死链）
    """
    filename = serializers.SerializerMethodField()
    size_bytes = serializers.SerializerMethodField()
    line_count = serializers.SerializerMethodField()
    count_label = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()
    exists = serializers.SerializerMethodField()
    type_label = serializers.SerializerMethodField()
    type_desc = serializers.SerializerMethodField()

    class Meta:
        model = Artifact
        fields = ["id", "run", "node_task", "type", "type_label", "type_desc",
                  "path", "filename",
                  "size_bytes", "line_count", "count_label", "download_url", "exists",
                  "schema_version", "checksum", "material_class", "status",
                  "scoring_path", "meta", "created_at"]

    def get_type_label(self, obj):
        """产物类型的中文名（contents → 视频内容表 / comments → 评论数据表）。"""
        return node_labels.artifact_type_of(obj.type)["name"]

    def get_type_desc(self, obj):
        """这份文件是干什么的——前端 ? 图标的悬停说明。"""
        return node_labels.artifact_type_of(obj.type)["desc"]


    def get_filename(self, obj):
        return os.path.basename(obj.path.replace("\\", "/"))

    def get_size_bytes(self, obj):
        p = self._abs(obj)
        try:
            if not p.exists():
                return None
            if p.is_dir():
                # 目录产物（N6 的抽帧目录）：体积取目录内文件字节数之和
                return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            return p.stat().st_size
        except OSError:
            return None

    def get_line_count(self, obj):
        """登记时的行数：来自 artifact_store 写入的 meta.warns（如「共 248 行」）。"""
        for w in (obj.meta or {}).get("warns", []) or []:
            m = _RE_LINE_COUNT.search(str(w))
            if m:
                return int(m.group(1))
        return None

    def get_count_label(self, obj):
        """产物计数的**业务口径**标签（如「9 帧」「1 个视频」）。

        非文件类产物（抽帧目录、抽帧清单、深挖视频）用「行数」表达不准确，
        登记时在 meta.count_label 里写明口径，前端优先显示它。
        """
        return (obj.meta or {}).get("count_label") or ""

    def get_download_url(self, obj):
        """按 artifact id 生成下载链接——同路径多 Run 共享时也不会串号。"""
        return f"/api/artifacts/{obj.id}/download"

    def get_exists(self, obj):
        return self._abs(obj).exists()

    @staticmethod
    def _abs(obj):
        from django.conf import settings
        return settings.WORKSPACE_ROOT / obj.path



class DecisionSerializer(serializers.ModelSerializer):
    """人工批准记录（P0）。`is_formal_only` 暴露「形式批准」状态，供前端与基线脚本使用。"""

    is_formal_only = serializers.SerializerMethodField()
    review_evidence = serializers.JSONField(required=False)

    class Meta:
        model = Decision
        fields = ["id", "gate", "target_type", "target_id", "target_hash", "verdict",
                  "reason", "operator", "at", "supersedes_hash",
                  "decision_budget_index", "legacy", "review_evidence", "is_formal_only",
                  # M2 B-2′：批次与逐论点决议（使 /api/decisions 直接可查，不再靠上层补字段）
                  "batch", "per_finding_decisions"]
        read_only_fields = ["id", "at", "is_formal_only"]

    def get_is_formal_only(self, obj):
        return obj.is_formal_only

    def validate_review_evidence(self, value):
        """复核痕迹结构校验：frames_sampled 必须带 sha256（否则等于没看）。

        **空清单必须在这里挡住**（2026-11-27 修复）：
        `decision.schema.json` 的 `frames_sampled` 是 `minItems: 1`，
        留空会一路走到 `Decision.save()` 的 schema 校验 → 抛 `ValueError`
        → **HTTP 500**（用户看到的是「后端崩了」，而不是「你少填了抽帧清单」）。
        故这里提前给出**可读**的 400。
        """
        if not value:
            return value
        frames = value.get("frames_sampled")
        if frames is not None:
            if not isinstance(frames, list):
                raise serializers.ValidationError("frames_sampled 必须是数组")
            if len(frames) == 0:
                raise serializers.ValidationError(
                    "frames_sampled 不能为空：视频链（N1–N6）的批准必须带真抽帧"
                    "（每行 t=秒 sha256=…）——留空等于没看过原片")
            for f in frames:
                if not (isinstance(f, dict) and f.get("sha256")):
                    raise serializers.ValidationError("frames_sampled 每项必须带 sha256")
        return value


class LedgerEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = LedgerEntry
        fields = ["id", "task_id", "phase", "date", "platform", "mode", "query",
                  "count", "minutes", "purpose", "path", "account", "desensitize",
                  "anomaly", "operator", "note", "violation", "created_at"]
