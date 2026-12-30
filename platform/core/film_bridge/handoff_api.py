"""P4-09：T1/T5 **双入口**的 HTTP 出口。

== 入口映射（验收口径）==

| 入口 | 目标 | 建 Run 入口 | source_mode | 前置语义 |
|---|---|---|---|---|
| **T1 brief → T6 原创** | original 链 | `film_bridge.adapter.create_original_run` | `original` | ShotPackage → O0–O3（**不**伪造 breakdown） |
| **T1 brief / 已有拆解 → T5 remake** | remake 链 | `remake_views.remake_create` | `remake` | 源视频 → R0–R3 拆解 |
| **ShotPackage → T5 original** | original 链 | 同上（同一入口，`source_mode` 由入参决定） | `original` | 同上 |

== 本模块做什么 ==

* `POST /api/film-bridge/handoff/original` —— **original 链起跑**：
  调 `film_bridge.orchestration.start_original`（管线定义点名的编排入口）。
* `GET /api/film-bridge/handoff/entries` —— **入口映射表**（页面可读）：
  两条路径的入口 / source_mode / 前置语义 / 当前状态。

== 纪律 ==

* **fail-closed**：缺 `shot_package` / `source_mode` 不是 `original` ⇒ 400，
  **不**兜底、不自动改写成 remake；
* **不混写** `source_mode`：本端点只服务 original 链；remake 链走
  `remake_views.remake_create`（另一入口，另一套前置语义）；
* 本端点**不**替代 P2-05 的幂等语义（`handoff_key` 由
  `create_original_run` 内部计算，重复调用只返回既有 Run）。
"""
from __future__ import annotations

import json

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import orchestration


def _blocked(reason_code: str, reason_text: str, code: int = 400) -> Response:
    return Response(
        {"blocked": True, "reason_code": reason_code, "reason_text": reason_text},
        status=code,
    )


@api_view(["GET"])
def handoff_entries(request):
    """GET /api/film-bridge/handoff/entries —— **双入口映射表**（只读）。

    返回两条路径的入口、source_mode、前置语义与各自的状态；
    **不含**任何创意事实（它是路由契约，不是创作事实投影）。
    """
    return Response({
        "entries": [
            {
                "id": "t1_to_t6_original",
                "from": "T1 brief",
                "to": "T6 原创",
                "pipeline_key": orchestration.ORIGINAL_PIPELINE_KEY,
                "source_mode": "original",
                "run_entrypoint": "core.film_bridge.adapter.create_original_run",
                "orchestration_entrypoint": "core.film_bridge.orchestration.start_original",
                "prerequisite_semantics": "ShotPackage → O0–O3（来源权利 → 契约 → 求解 → 绑定）",
                "forbidden": ["core.remake_views.remake_create"],
                "breaks_down_reference": False,
                "note": "原创链**不**经过 source_path 必填检查（那是 remake 链的入口）。",
            },
            {
                "id": "t1_to_t5_remake",
                "from": "T1 brief / 已有拆解",
                "to": "T5 复刻生产",
                "pipeline_key": "remake.h3.local_to_api.v1",
                "source_mode": "remake",
                "run_entrypoint": "core.remake_views.remake_create",
                "prerequisite_semantics": "源视频 → R0 准备 → R1 拆解 → R2 求解 → R3 绑定",
                "forbidden": [],
                "breaks_down_reference": True,
                "note": "remake 链**必须**有 source_path（从既有素材起步）。",
            },
        ],
        "shared_tail": {
            "nodes": list(orchestration.SHARED_TAIL_NODES),
            "source_pipeline": "remake.h3.local_to_api.v1",
            "note": "尾部节点定义**运行时**取自 remake 管线；R4 的前置由 R3 换成 O3（受控替换前置语义）。",
        },
        "no_remake_run_entry": {
            "forbidden_entrypoint": "core.remake_views.remake_create",
            "reason": "remake_create 以 params.source_path 为硬前置；原创链没有参考片，"
                      "因此不能也不应复用该入口。",
        },
        "readonly": True,
    })


@api_view(["POST"])
def handoff_original(request):
    """POST /api/film-bridge/handoff/original —— **original 链起跑**（O0→O3）。

    入参::

        {
          "shot_package": {...},         # 必填；source_mode 必须是 original
          "context_manifest": {...},     # 可选；给了就交叉比对
          "reference_bindings": [...],   # 可选；O3 的绑定声明
          "source_ref": {...},           # O0 来源声明（origin=original）
          "egress_policy": {...},       # O0 出网许可
          "assets": [...], "skills": [...],
          "approved": true               # N3 批准（交接前置）
        }

    出参：`{"run_id", "created", "handoff_key", "source_mode", "nodes", "next_node"}`
    """
    if not isinstance(request.data, dict):
        return _blocked("json_body_required", "请求体必须是 JSON 对象")
    body = request.data

    shot_package = body.get("shot_package")
    if not isinstance(shot_package, dict) or not shot_package:
        return _blocked("shot_package_missing", "缺 shot_package（original 链的输入）")
    source_mode = str(shot_package.get("source_mode") or "").strip()
    if source_mode != "original":
        return _blocked(
            "source_mode_invalid",
            "source_mode=%r 不是 original —— 双入口不得混写；"
            "复刻入口请走 remake 链" % (source_mode,))

    try:
        result = orchestration.start_original(body)
    except orchestration.OriginalOrchestrationError as exc:
        code = status.HTTP_409_CONFLICT if exc.reason_code in (
            "handoff_approval_missing",) else status.HTTP_400_BAD_REQUEST
        return _blocked(exc.reason_code, exc.reason_text, code)
    except Exception as exc:  # noqa: BLE001 —— 未预期异常同样 fail-closed
        return _blocked(
            "original_handoff_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    return Response(result, status=status.HTTP_201_CREATED)
