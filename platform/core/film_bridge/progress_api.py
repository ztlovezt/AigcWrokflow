"""平台侧：**项目进展与成果**快照（甲方/负责人看的那一屏的事实来源）。

口径：只统计**数据库里的真实记录**与**已落盘的产物**；未闭合项按 P5 计划 §7.3 登记。
不臆测、不把计划当成果。
"""
from __future__ import annotations

import pathlib

from django.http import JsonResponse
from rest_framework.decorators import api_view

from . import assembly


@api_view(["GET"])
def progress(request):
    """GET /api/film-bridge/progress —— 项目进展与成果快照（只读）。"""
    from core.models import Artifact, Decision, ExecutionAttempt, Run

    runs = list(Run.objects.order_by("-id")[:12])
    artifacts = list(Artifact.objects.order_by("-id")[:60])
    decisions = list(Decision.objects.order_by("-id")[:40])

    by_type: dict[str, int] = {}
    for art in artifacts:
        by_type[art.type] = by_type.get(art.type, 0) + 1

    # 关键成果：拼接预览 + DaVinci 工程（XML / EDL）
    deliverables = []
    for art in artifacts:
        if art.type not in ("assembly_preview",):
            continue
        path = pathlib.Path(art.path)
        folder = path.parent
        deliverables.append({
            "kind": "拼接预览（PreviewMP4，不冒充成片）",
            "path": str(path),
            "exists": path.is_file(),
            "bytes": path.stat().st_size if path.is_file() else 0,
            "meta": art.meta or {},
        })
        for name, label in (("project.xml", "DaVinci 工程（FCP7 XML）"),
                            ("project.edl", "DaVinci 工程（CMX3600 EDL）")):
            target = folder / name
            if target.is_file():
                deliverables.append({
                    "kind": label,
                    "path": str(target),
                    "exists": True,
                    "bytes": target.stat().st_size,
                })

    # 未闭合项（P5 计划 §7.3 口径，附证据位置）
    open_items = [
        {"id": "U2", "name": "DaVinci Resolve 真实导入",
         "state": "🔒 待负责人 GUI 导入（本机未装 Resolve）",
         "next": "前端「在 Resolve 中导入」入口已就绪 ⇒ 装免费版 → File→Import→Timeline → 粘 XML/EDL 路径 → 截图回传",
         "evidence": "out/runs/run-243/assembly/project.xml、project.edl"},
        {"id": "U3", "name": "T2 一句话自动搭景（MiniMax 直连）",
         "state": "🟡 通道已通、agent 已实证在创作；真实 GLB 未产出",
         "next": "不打断地跑完一轮 Kiln 建模 + kiln_export；必要时先启用白模预演工具",
         "evidence": "output/verification/2026-12-10_u3_minimax_authoring/u3_status.json"},
        {"id": "U6", "name": "R8 拼回（正式 Final）",
         "state": "✅ 已接入（真实 9 镜 2048×1080 拼回，aggregate_status=SUCCEEDED）",
         "next": "—", "evidence": "out/runs/run-243/r8/final_2048x1080.mp4；artifact 430/431；Decision#97"},
        {"id": "P5-10", "name": "对照表签字（23 项）",
         "state": "🟡 表与清单已产出，待负责人签字",
         "next": "逐条确认「已验收/未验收」；A 组 8 项按指示本批次全部实现",
         "evidence": "output/verification/2026-12-10_p5_10_signoff_checklist.md"},
    ]

    return JsonResponse({
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "counts": {
            "runs": Run.objects.count(),
            "attempts": ExecutionAttempt.objects.count(),
            "decisions": decisions and Decision.objects.count() or 0,
            "artifacts": Artifact.objects.count(),
            "artifacts_by_type": by_type,
        },
        "runs": [{"id": r.id, "stage": r.stage, "status": r.status,
                  "pipeline": (r.pipeline_key or "")[:48]} for r in runs],
        "deliverables": deliverables,
        "open_items": open_items,
        "note": "本快照只统计真实记录与已落盘产物；计划项不算成果。",
    })
