"""P3-09：原创工作台的 **只读** bridge API 出口。

**定位**：给 fork 前端 `originalWorkbench` 页面提供**桥接事实的只读投影**。
页面**只读**这里的事实来渲染阶段 / stale / 档位 / 导入锚点状态，
**绝不**在页面侧自行推算完成态、锁稿态或 stale。

**只读纪律**：
* 本模块**只**调用 film_bridge 的读侧接口（`stages.load_all` /
  `revisions.current_stage_artifact` / `revisions.stage_state` /
  `revisions.stale_overview` / `collab.collab_snapshot` /
  `import_anchor.import_entry_contract`），**不写任何模型**。
* 不写 `CreativeLock`（采用面归 P2-06）、不 bump Artifact revision、不标 stale。

**错误形态**：沿用平台惯例 `{"blocked": true, "reason_code", "reason_text"}`，
缺 `project_id` 时 400（fail-closed，不兜底返回全量）。

**范围**：这是**纵切的只读底座**——只把 P3-02/03/04/05 已实现的接口暴露给页面；
「AI 出稿 / 人工采用 / 锁稿」的**写操作**属后续交互，本模块**不含**写端点
（避免页面绕过 P2-06 的证据链）。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import collab, import_anchor, revisions, routes as routes_mod, stages


def _project_id(request) -> str:
    pid = (request.query_params.get("project_id") or "").strip()
    return pid


def _artifact_projection(artifact) -> dict:
    """把一条阶段产物投影成「元信息 + 正文」。

    * 正文唯一出处 = `Artifact.meta["payload"]`（与 `workbench_write_api.stage_versions`
      L105–109 同一口径）—— 页面据此显示稿件正文，**不自行推算**内容。
    * 正文不是 dict 时给空 dict（前端拿到的是空正文，不是 None）。

    == S07 读取时归一化（2026-12-17）==
    S07 的资产清单要么带机器可读块（`yoko-assets`），要么只能从正文回填
    （旧稿迁移路径）。**归一化只发生在出稿与修订时** ⇒ 已经存在的旧产物
    （实测 artifact 461）读出来仍是「清单只有 5 个治理字段」的旧样子，
    「采用本稿到画布」拿不到提示词。
    ⇒ 读取时**在内存里**跑一次同一套归一化（**不改库**、不改 revision、
    不建锁），让前端拿到的清单与出稿口径一致。
    """
    if artifact is None:
        return {}
    meta = artifact.meta if isinstance(artifact.meta, dict) else {}
    payload = meta.get("payload")
    content = payload if isinstance(payload, dict) else {}
    stage_id = str(meta.get("stage") or "").upper()
    if stage_id == "S07" and content.get("document"):
        from . import asset_manifest as manifest_mod
        try:
            content, _ = manifest_mod.merge_block_into_manifest(dict(content))
        except manifest_mod.AssetBlockError:
            # 块坏了就原样返回（正文仍可读；不因此让整个读取失败）
            pass
    return {
        "artifact_id": artifact.id,
        "revision": artifact.revision,
        "checksum": artifact.checksum,
        "created_at": artifact.created_at.isoformat() if artifact.created_at else "",
        "content": content,
    }


def _latest_draft(project_id: str, stage_id: str, current) -> dict:
    """最近一条**未被当前锁指向**的阶段产物（=「已出稿未采用」）。

    * 只读投影，**不改** P2-06 的「当前产物 = 当前锁」语义；
    * 找不到 ⇒ 空字典（不是 None，避免前端判空分支）。
    """
    from core.models import Artifact

    current_id = current.id if current is not None else 0
    candidates = []
    for art in Artifact.objects.filter(type="film_stage").order_by("-id"):
        meta = art.meta if isinstance(art.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            continue
        if str(meta.get("stage") or "") != stage_id:
            continue
        if art.id == current_id:
            continue
        candidates.append(art)
        if len(candidates) >= 20:
            break
    if not candidates:
        return {}
    latest = candidates[0]
    return {
        "artifact_id": latest.id,
        "revision": latest.revision,
        "checksum": latest.checksum,
        "created_at": latest.created_at.isoformat() if latest.created_at else "",
    }


def _current_collab_mode(project_id: str) -> tuple[str, str]:
    """项目**当前生效**的档位 / 工作模式。

    * 切档（P3-03）本身**不写**项目状态 —— 它是**只读判定**（不改写确认稿、
      不产生 stale）；「当前档位」记在 `ProjectRegistry.meta` 里（**零新增模型、零迁移**）；
    * 未切过 ⇒ 默认 `beginner` / `guided`（安装版实测口径：`settings.mode` 默认 beginner）。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    mode = str(meta.get("cooperation_mode") or "beginner")
    workflow = str(meta.get("workflow_mode") or "guided")
    return mode, workflow


def explicit_cooperation_mode(project_id: str) -> str:
    """项目**显式切过**的档位；**没切过返回空串**。

    与 `_current_collab_mode` 的区别（这是 P3「缺省逐字不变」的关键）：
    * `_current_collab_mode` 返回**生效值**（没切过 ⇒ 默认 `beginner`）；
    * 本函数返回**是否显式设置过**（没切过 ⇒ `""`）。

    出稿的**档位行为段**只在显式切过时注入 ⇒ 从未切过档位的项目，
    提示词与行为**逐字不变**（方案 §3.3 D1：缺省档位行为逐字不变 ⇒ 回归安全）。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    return str(meta.get("cooperation_mode") or "").strip()


def knowledge_picks(project_id: str) -> list:
    """作者**已勾选**的知识库条目 id（未勾选 ⇒ 空列表）。

    P5-03 / C6：**只有勾选过的条目才可能进入出稿提示词**。
    这里返回的是 **id**，不是文本 —— 平台在装配提示词时按 id 自行解析内容，
    因此 Agent 无法通过写入任意文本来往 prompt 里塞指令。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    knowledge = meta.get("agent_knowledge")
    if not isinstance(knowledge, dict):
        return []
    picks = knowledge.get("picks")
    if not isinstance(picks, list):
        return []
    return [item for item in picks if isinstance(item, str) and item.strip()]


def skill_selection(project_id: str) -> dict:
    """作者**已勾选**的逐阶段技能编号（`{stage: [item_id]}`；未勾选 ⇒ 空对象）。

    P5-01 / T-11：与知识库同纪律——**只有勾选过的技能才可能进入出稿提示词**；
    这里返回的是 **id**，平台装配时按 id 从 fork 正文库自行解析全文，
    Agent 无法通过写入任意文本往 prompt 里塞指令。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    selection = meta.get("agent_skill_selection")
    if not isinstance(selection, dict):
        return {}
    return {str(stage): [item for item in ids if isinstance(item, str)]
            for stage, ids in selection.items() if isinstance(ids, list)}


def set_current_collab_mode(project_id: str, mode: str, workflow: str = "") -> None:
    """记录项目当前档位（**只记档位，不触碰任何产物或锁稿**）。

    ⚠️ `workflow` **默认空串 = 沿用项目当前的工作模式**（2026-12-12 E2E 修 BUG-01
    的连带 bug）：原先默认写死 `"guided"`，于是**切一次档位就会把已切好的
    工作模式打回 guided** —— 表现为「工作模式切了不生效」。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    if reg is None:
        return
    meta = reg.meta if isinstance(reg.meta, dict) else {}
    meta["cooperation_mode"] = mode
    if workflow:
        meta["workflow_mode"] = workflow
    reg.meta = meta
    reg.save(update_fields=["meta"])


def set_current_workflow(project_id: str, workflow: str) -> None:
    """记录项目当前**工作模式**（Y5；**只记模式**，不触碰产物与锁稿）。"""
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    if reg is None:
        return
    meta = reg.meta if isinstance(reg.meta, dict) else {}
    meta["workflow_mode"] = workflow
    reg.meta = meta
    reg.save(update_fields=["meta"])


def set_current_route(project_id: str, route_id: str) -> None:
    """记录项目当前**作品路线**（Y7；**只记路线**，不触碰任何产物或锁稿）。

    与档位 `cooperation_mode` **同一套存法**（`ProjectRegistry.meta`）——
    零新增模型、零迁移。路线是**创作设定**，不是创作事实（事实仍在 Artifact / CreativeLock）。

    == `route_origin_id`：让「切路线」可逆（2026-12-12 E2E 修 BUG-05）==
    **首次**切换时记下**切换前**的路线 = **原路线**（现有产物就是在这条路线下产出的）。
    之后切**回**这条路线 ⇒ 产物与路线重新一致 ⇒ 清除 `route_changed` 造成的标脏。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    if reg is None:
        return
    meta = reg.meta if isinstance(reg.meta, dict) else {}
    # 首次切换时记下原路线（只记一次，之后不再改写）。
    #
    # ⚠️ 项目**从未显式切过路线**时 `meta["route_id"]` 为空，但产物是按
    # **词表默认路线**产出的（`current_route()` 就是这么兜底的）⇒
    # 原路线取**默认路线**，否则「切回原路线」无从判断。
    if not meta.get("route_origin_id"):
        current = str(meta.get("route_id") or "")
        if not current:
            try:
                current = routes_mod.default_route_id()
            except routes_mod.RouteError:
                current = ""
        if current and current != route_id:
            meta["route_origin_id"] = current
    meta["route_id"] = route_id
    reg.meta = meta
    reg.save(update_fields=["meta"])


def current_route(project_id: str) -> str:
    """项目**当前生效**的路线（未切过 ⇒ 词表默认项）。"""
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    stored = str(meta.get("route_id") or "").strip()
    if stored:
        return stored
    try:
        return routes_mod.default_route_id()
    except routes_mod.RouteError:
        return ""


def route_origin(project_id: str) -> str:
    """项目**原路线**（首次切路线**之前**的那条 ⇒ 现有产物就是它产出的）。

    未切过路线 ⇒ 返回空串（没有「原路线」可言）。
    2026-12-12 E2E 修 BUG-05：切回原路线 ⇒ 清除 `route_changed` 造成的标脏。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    return str(meta.get("route_origin_id") or "").strip()


def project_brief(project_id: str) -> str:
    """项目的一句话创意（**只读**；没存过 ⇒ 空串）。

    存在 `ProjectRegistry.meta["brief"]`，与路线/档位同一存法（不新增库表）。
    """
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    meta = reg.meta if reg is not None and isinstance(reg.meta, dict) else {}
    return str(meta.get("brief") or "").strip()


def save_project_brief(project_id: str, brief: str) -> None:
    """保存项目的一句话创意（只写 `meta["brief"]`，不碰产物/锁稿）。"""
    from core.models import ProjectRegistry

    reg = ProjectRegistry.objects.filter(project_id=project_id).first()
    if reg is None:
        return
    meta = dict(reg.meta if isinstance(reg.meta, dict) else {})
    meta["brief"] = (brief or "").strip()
    reg.meta = meta
    reg.save(update_fields=["meta"])


@api_view(["GET"])
def original_workbench_overview(request):
    """GET /api/film-bridge/workbench/overview?project_id=<id> —— 原创工作台只读总览。

    返回九阶段骨架 + 每阶段当前产物的 stale 状态 + 当前档位/模式 + 导入入口契约。
    页面据此渲染，**不推算**完成态。
    """
    project_id = _project_id(request)
    if not project_id:
        return Response(
            {"blocked": True, "reason_code": "project_id_missing",
             "reason_text": "缺 project_id（原创工作台按项目投影，不提供全量兜底）"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        defs = stages.load_all()
    except Exception as exc:  # 阶段定义读失败 ⇒ fail-closed，不返回半成品
        return Response(
            {"blocked": True, "reason_code": "stage_definitions_unavailable",
             "reason_text": "阶段定义不可读：%s" % exc},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    current_mode, current_workflow = _current_collab_mode(project_id)
    order = [sid for sid in stages.STAGE_ORDER if sid in defs]
    stage_rows = []
    for sid in order:
        d = defs[sid]
        artifact = revisions.current_stage_artifact(project_id, sid)
        state = revisions.stage_state(artifact) if artifact is not None else {
            "stale": False, "reason": "", "from_revision": None, "blocking": False,
        }
        draft = _latest_draft(project_id, sid, artifact)
        skip = revisions.current_skipped_record(project_id, sid)
        stage_rows.append({
            "stage": sid,
            "name": d.name,
            "required": sid in stages.REQUIRED_STAGES,
            "skippable": sid in stages.SKIPPABLE_STAGES,
            "counts_as_lock": bool(getattr(d, "counts_as_lock", True)),
            "has_current_artifact": artifact is not None,
            "current_artifact_id": artifact.id if artifact is not None else 0,
            "artifact_revision": artifact.revision if artifact is not None else None,
            "artifact_checksum": artifact.checksum if artifact is not None else "",
            "stale": bool(state["stale"]),
            "stale_reason": state["reason"],
            "stale_blocking": bool(state["blocking"]),
            # 「已出稿但**未采用**」——P2-06 的 current_stage_artifact 只认**当前锁**，
            # 所以未采用的草稿在只读投影里原本不可见。页面要能提示「可采用」，
            # 故此处**额外**投影最近一条未被当前锁指向的产物（仍只读，不改语义）。
            "latest_draft": draft,
            # 「已跳过」——跳过**不建锁**，所以 `has_current_artifact` 仍是 false；
            # 页面据此显示「已跳过（未锁稿）」而**不是**绿勾（M1）。
            "skipped": skip is not None,
            "skip_reason": str((skip or {}).get("reason") or ""),
            "skip_approved_by": str((skip or {}).get("approved_by") or ""),
        })

    return Response({
        "project_id": project_id,
        "stages": stage_rows,
        "stale_overview": revisions.stale_overview(project_id),
        # 档位 / 模式：**读取项目当前生效值**（默认 beginner / guided）。
        # ⚠️ 切档**不写**项目状态（P3-03 的切档是**只读**判定，不改写确认稿），
        # 因此这里的「当前档位」= 最近一次切档记录；未切过则为默认 beginner。
        "collab": collab.collab_snapshot(current_mode, current_workflow),
        "current_mode": current_mode,
        "current_workflow": current_workflow,
        # 作品路线（Y7）：**受控词表**（config/film/routes.json）+ 当前生效值。
        # 页面下拉**只认这份词表**（B4 闭合：不再各写一套）。
        "routes": routes_mod.route_catalog(),
        "current_route_id": current_route(project_id),
        # 原路线（首次切路线**之前**的那条）—— 前端据此显示「切回原路线」入口
        # （2026-12-12 E2E 修 BUG-05：让切路线**可逆**）。
        "route_origin_id": route_origin(project_id),
        # 项目的一句话创意（刷新/重进后可恢复，不再只存在浏览器内存）。
        "brief": project_brief(project_id),
        # 导入入口契约（P3-05）：页面只读，creates_lock=false
        "import_contract": import_anchor.import_entry_contract(),
        # ⚠️ `readonly` 指**本端点**只读（它确实不写任何模型）；
        # 写操作在**各自独立的端点**（workbench/generate · adopt · mode · constraints
        # · route · import · restore · assets/*），不在这里。
        "readonly": True,
        "write_endpoints": [
            "workbench/generate", "workbench/adopt", "workbench/restore",
            "workbench/mode", "workbench/constraints", "workbench/route",
            "workbench/import", "workbench/skip",
            "assets/generate", "assets/confirm", "assets/select", "assets/lock",
        ],
        "note": "创作事实投影（本端点只读）；写操作走各自独立的证据链端点",
    })


@api_view(["GET"])
def original_workbench_collab(request):
    """GET /api/film-bridge/workbench/collab?mode=<m>&workflow=<w> —— 档位/模式只读快照。"""
    mode = (request.query_params.get("mode") or "beginner").strip()
    workflow = (request.query_params.get("workflow") or "guided").strip()
    try:
        snapshot = collab.collab_snapshot(mode, workflow)
    except collab.CollabError as exc:
        return Response(
            {"blocked": True, "reason_code": "unknown_mode",
             "reason_text": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response({"readonly": True, "collab": snapshot})


@api_view(["GET"])
def stage_artifact(request):
    """GET /api/film-bridge/workbench/stage-artifact?project_id=&stage=

    **G-03 的数据侧根因**：页面要在「采用前看到稿件正文」（手册第七章节 M2），
    但此前正文只出现在 `workbench/versions` 的**整份版本列表**里 ——
    页面为看一稿正文要拉全部历史版本。

    返回两件：
    * `current`：**当前采用稿**（绿勾那一份）—— 走 P2-06 的唯一当前锁
      （`revisions.current_stage_artifact`）；
    * `latest_draft`：**最新草稿**（已出稿但未被当前锁指向）—— 页面据此提示「可采用」。

    **只读纪律**（与本模块一致）：
    * 只读 Artifact，**不写任何模型**：不建锁、不 bump revision、不标 stale；
    * 查询按 `type="film_stage"` + `meta.project_id` + `meta.stage` 过滤 ——
      **跨项目读取拿不到内容**（深审 §5.7 行为契约）；
    * 查不到就是查不到，**不兜底**返回别的阶段或别的项目。

    正文唯一出处 = `Artifact.meta["payload"]`，与 `stage_versions` 同一口径。
    """
    project_id = _project_id(request)
    if not project_id:
        return Response(
            {"blocked": True, "reason_code": "project_id_missing",
             "reason_text": "缺 project_id（原创工作台按项目投影，不提供全量兜底）"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    stage_id = (request.query_params.get("stage") or "").strip().upper()
    if not stage_id:
        return Response(
            {"blocked": True, "reason_code": "stage_missing",
             "reason_text": "缺 stage"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        stages.load_stage(stage_id)
    except Exception as exc:  # 未知阶段 ⇒ fail-closed，不返回空壳
        return Response(
            {"blocked": True, "reason_code": "unknown_stage",
             "reason_text": "未知阶段 %s：%s" % (stage_id, exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 可选：按 `artifact_id` 取**指定**产物正文（用于会话历史里的历史稿）。
    # ⚠️ 仍然校验 project_id + stage，**不能**凭 id 跨项目/跨阶段读取。
    artifact_id = (request.query_params.get("artifact_id") or "").strip()
    if artifact_id:
        from core.models import Artifact

        try:
            aid = int(artifact_id)
            if aid <= 0:
                raise ValueError("must be positive")
        except (TypeError, ValueError):
            return Response(
                {"blocked": True, "reason_code": "artifact_id_invalid",
                 "reason_text": "artifact_id 必须是正整数"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        artifact = Artifact.objects.filter(pk=aid, type="film_stage").first()
        if artifact is None:
            return Response(
                {"blocked": True, "reason_code": "artifact_not_found",
                 "reason_text": "产物不存在：%s" % artifact_id},
                status=status.HTTP_404_NOT_FOUND,
            )
        meta = artifact.meta if isinstance(artifact.meta, dict) else {}
        if str(meta.get("project_id") or "") != project_id:
            return Response(
                {"blocked": True, "reason_code": "artifact_project_mismatch",
                 "reason_text": "产物不属于该项目"},
                status=status.HTTP_409_CONFLICT,
            )
        if str(meta.get("stage") or "") != stage_id:
            return Response(
                {"blocked": True, "reason_code": "artifact_stage_mismatch",
                 "reason_text": "产物不属于该阶段"},
                status=status.HTTP_409_CONFLICT,
            )
        return Response({
            "project_id": project_id,
            "stage": stage_id,
            "artifact": _artifact_projection(artifact),
            "readonly": True,
        })

    current = revisions.current_stage_artifact(project_id, stage_id)
    draft = _latest_draft(project_id, stage_id, current)
    draft_artifact = None
    if draft:
        from core.models import Artifact
        draft_artifact = Artifact.objects.filter(pk=draft["artifact_id"]).first()

    return Response({
        "project_id": project_id,
        "stage": stage_id,
        "current": _artifact_projection(current),
        "latest_draft": _artifact_projection(draft_artifact),
        "readonly": True,
        "note": "当前采用稿走 P2-06 唯一当前锁；正文取自 Artifact.meta.payload",
    })
