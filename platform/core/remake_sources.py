"""R 链「准备（R0）」的**来源选择器**后端（P-① + P-④ · T5 准备入口）。

对应方案《T5 准备入口最优方案 v1.0》§2.2（L1 三态来源选择器）与 §2.3（L2 SourceRef 契约）。

## 纪律（本模块的硬约束）

1. **前端不做本地判定**（v3 P1.5）：候选枚举、可用性、缺口、阻断原因、下一步动作
   **全部**由本模块算好后返回；前端只呈现。界面上看到的每一个「✓ / ✗ / 下一步」
   都能在这里找到它的计算处。
2. **只返回已登记的 Artifact**（方案 §七「来源枚举越权」对策）：
   候选池 = `Artifact.objects.filter(type="video")`。
   **绝不扫描工作区任意目录**——那会把「已登记产物」变成「任意文件浏览器」。
3. **brief 路径是单一真相源**：走 `n7_card._card_path`（N7 白名单 + 路径逃逸校验），
   本模块**不自己拼路径**。Artifact 表里的 brief 路径与磁盘不一致时，以
   `n7_card._card_path` 为准（那是 N7 契约的定义处）。
4. **只读**：本模块不写库、不写盘、不建 Run。建 Run 由既有的
   `POST /api/runs/remake/create` 负责（`remake_views.remake_create`）。
5. **护栏不丢**（A7）：候选的 brief 一进来源选择器就带 `original_risk` 判定
   （只读复用 P3 的 `core.original_risk.assess`），**在计划期（建 Run 前）即可判定**，
   不必等到冻结期才被拒。

## 口径命名

- **三件套（readiness）**：`source` / `brief` / `breakdown`。
  源 = 视频本体；brief = 创作侧（N7 对标卡 brief）；breakdown = 事实侧（拆解产物）。
- **缺失（missing）**：三件套里缺哪几件。
- **下一步（next_action）**：人话，说清「现在该点什么」。
"""
from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings

from . import creative_slots, n7_card, original_risk

#: 候选池：已登记的视频产物类型（N6 深挖产出）。
SOURCE_ARTIFACT_TYPE = "video"

#: N7 brief 的产物类型。
BRIEF_ARTIFACT_TYPE = "brief"

#: 三件套的名字（**前端按这个顺序呈现**，顺序即「事实侧→创作侧」之外的展示序）。
READINESS_KEYS = ("source", "brief", "breakdown")

#: 三件套的中文标签（后端给文案，前端不自己编）。
READINESS_LABELS = {
    "source": "源视频",
    "brief": "brief（创作侧）",
    "breakdown": "breakdown（事实侧）",
}

#: 素材级别三值（与 `asset_registry.MATERIAL_CLASSES` 同口径）。
MATERIAL_CLASSES = ("own", "client", "public")

#: 素材级别的中文标签 + 说明（**后端判定口径**，前端只呈现）。
MATERIAL_CLASS_INFO = {
    "own": {
        "label": "自有素材",
        "egress": "external_ok",
        "note": "我方自有素材，可按需出网（外部接口可用）。",
    },
    "client": {
        "label": "客户素材",
        "egress": "local_only",
        "note": "客户素材：**默认不出网**（EGRESS_LOCAL_ONLY）——"
                "外部接口调用被拒，涉及客户的画面不得上传第三方服务。",
    },
    "public": {
        "label": "公开采集",
        "egress": "external_ok",
        "note": "自采的公开内容（第三方作品），按「公开采集」记录授权证据；"
                "著作权归原作者。",
    },
}

#: 出网策略常量（与 `asset_registry` 同一套取值，不另造）。
EGRESS_LOCAL_ONLY = "local_only"
EGRESS_EXTERNAL_OK = "external_ok"


# --------------------------------------------------------------------- 小工具
def _rel_path(abs_path: Path) -> str:
    """绝对路径 → 工作区相对路径（正斜杠）。不在工作区内则返回空串。"""
    try:
        return abs_path.resolve().relative_to(settings.WORKSPACE_ROOT.resolve()).as_posix()
    except (ValueError, OSError):
        return ""


def _abs_path(rel: str) -> Path | None:
    """工作区相对路径 → 绝对路径（**必须落在工作区内**，逃逸即 None）。"""
    if not rel:
        return None
    root = settings.WORKSPACE_ROOT.resolve()
    try:
        p = (root / rel).resolve()
        p.relative_to(root)
    except (ValueError, OSError):
        return None
    return p


def _read_json(path: Path | None):
    if path is None:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _run_params(run) -> dict:
    return (run.params or {}) if run is not None else {}


def _aweme_id_of(artifact, run) -> str:
    """候选视频的 aweme_id。

    优先取 Artifact.meta.aweme_id（N6 登记时写入的事实）；
    回落 Run.params.selected_aweme_id（易失索引，只作兜底）。
    """
    meta = artifact.meta or {}
    aweme = str(meta.get("aweme_id") or "").strip()
    if aweme:
        return aweme
    return str(_run_params(run).get("selected_aweme_id") or "").strip()


# ----------------------------------------------------------------- brief 定位
def brief_path_for(run, aweme_id: str) -> str:
    """该 Run 该 aweme_id 的 N7 brief **工作区相对路径**（单一真相源）。

    走 `n7_card._card_path`（N7 白名单 + 路径逃逸校验）。
    **不在磁盘上则返回空串**——不臆造路径。
    """
    if not run or not aweme_id:
        return ""
    p = n7_card._card_path(run, aweme_id, "brief")
    if p is None:
        return ""
    return _rel_path(p)


def brief_artifact_for(run, aweme_id: str):
    """该 Run 该 aweme_id 的 N7 brief **Artifact 行**（可能为 None）。

    优先按 meta.aweme_id 精确匹配；回落按同 run 的 `type=brief` 产物（只有一份时）。
    """
    from .models import Artifact

    if run is None:
        return None
    rows = list(Artifact.objects.filter(run=run, type=BRIEF_ARTIFACT_TYPE).order_by("id"))
    if aweme_id:
        for a in rows:
            if str((a.meta or {}).get("aweme_id") or "") == aweme_id:
                return a
    if len(rows) == 1:
        return rows[0]
    return None


# ------------------------------------------------------------- brief 附加信息
def brief_view(brief: dict | None, brief_rel: str) -> dict:
    """brief 的附加视图：覆盖报告（摘要）+ 原创风险闸判定。

    - **覆盖报告**只给摘要（coverage / lossy / missing 计数与前若干项），
      全文由 `creative_slots.transform` 产出，本模块**只读复用**，不重算语义。
    - **原创风险**用 `original_risk.assess`（fail-closed 口径）。
    """
    if not brief:
        return {
            "available": False,
            "brief_path": brief_rel,
            "coverage": None,
            "lossy": None,
            "missing": [],
            "missing_count": 0,
            "original_risk": None,
            "reason_code": "brief_unavailable",
            "reason_text": "brief 不在磁盘上（或读不出来）",
        }

    # —— 覆盖报告（有损可见）——
    coverage, lossy, missing_rows = None, None, []
    coverage_detail = {}
    transform_error = ""
    try:
        result = creative_slots.transform(brief)
        report = result.get("report") or {}
        coverage = report.get("coverage")
        lossy = bool(report.get("lossy"))
        coverage_detail = report.get("coverage_detail") or {}
        missing_rows = [
            {"field": m.get("field"), "title": m.get("title"), "status": m.get("status"),
             "why": m.get("why"), "impact": m.get("impact"), "how_to_get": m.get("how_to_get")}
            for m in (report.get("missing") or [])
        ]
    except creative_slots.BriefTransformError as exc:
        transform_error = "%s: %s" % (exc.code, exc.detail)

    # —— 原创风险闸（A7：护栏不丢，计划期即可判定）——
    risk_view = None
    risk_error = ""
    try:
        risk_view = original_risk.gate_view(brief)
    except original_risk.OriginalRiskBlocked as exc:
        risk_error = "%s: %s" % (exc.code, exc.detail)

    return {
        "available": True,
        "brief_path": brief_rel,
        "shot_count": len(brief.get("shots") or []),
        "summary": brief.get("summary") or "",
        "coverage": coverage,
        "lossy": lossy,
        "coverage_detail": coverage_detail,
        "missing": missing_rows,
        "missing_count": len(missing_rows),
        "transform_error": transform_error,
        "original_risk": risk_view,
        "risk_error": risk_error,
        "reason_code": "",
        "reason_text": "",
    }


# ----------------------------------------------------------------- 齐备度计算
def _breakdown_ready(run) -> bool:
    """该 Run 是否已带**可用的** breakdown（事实侧）。

    口径：R0/R1 的既有判据是「`params.breakdown_path` 指向的文件存在且带 VLM
    逐镜描述」（`remake_views._body_R1` + `_assert_breakdown_has_vlm`）。
    本模块**只读复用同一判据**，不复述、不弱化：文件不存在 → 缺；
    文件存在但无 VLM 描述 → 也算缺（并明确说明原因码）。
    """
    rel = str(_run_params(run).get("breakdown_path") or "").strip()
    if not rel:
        return False
    p = _abs_path(rel)
    if p is None or not p.is_file():
        return False
    data = _read_json(p) or {}
    shots = data.get("shots") or []
    if not shots:
        return False
    return any(((s.get("vlm") or {}).get("description") or "").strip() for s in shots)


def _breakdown_reason(run) -> tuple[str, str]:
    """breakdown 的缺口原因码 + 文案（后端判定，前端只呈现）。"""
    rel = str(_run_params(run).get("breakdown_path") or "").strip()
    if not rel:
        return ("breakdown_not_ready",
                "未带 breakdown（事实侧）→ R1 会以 breakdown_not_ready 阻断")
    p = _abs_path(rel)
    if p is None or not p.is_file():
        return ("breakdown_missing", "breakdown 路径指向的文件不存在：%s" % rel)
    data = _read_json(p) or {}
    shots = data.get("shots") or []
    if not shots:
        return ("breakdown_empty", "breakdown 产物没有镜次（shots 为空）")
    return ("breakdown_without_vlm",
            "breakdown 产物缺少 VLM 逐镜描述（%d 镜全部为空）" % len(shots))


def _next_action(readiness: dict, missing: list, *, has_brief: bool,
                 risk_blocking: bool, breakdown_code: str) -> str:
    """下一步动作（人话）。**唯一口径处**——前端不许自己编。"""
    if risk_blocking:
        return ("brief 的原创风险闸未通过（高风险镜次缺改写证据）→ "
                "先补 ai_blueprint 的 originality_guard / rewritten_shot_ids / swaps，"
                "否则方案冻结会被拒")
    if "source" in missing:
        return ("源视频缺失 → 选一个已登记的采集产物，或改用「本地视频」填路径")
    if "brief" in missing:
        return ("未带 brief（创作侧）→ 创作侧输入全缺；可从 N7 产物选配一份 brief")
    if "breakdown" in missing:
        if breakdown_code == "breakdown_without_vlm":
            return ("breakdown 缺 VLM 逐镜描述 → 重新产出带 VLM 描述的拆解产物")
        return ("缺 breakdown（事实侧）→ 点「一键拆解」产出 breakdown.json，"
                "回填后 R1 才推得动")
    return "三件套齐备（源 / brief / breakdown）→ 可直接发起复刻 Run"


def readiness_view(*, source: bool, brief: bool, breakdown: bool,
                   breakdown_code: str = "", risk_blocking: bool = False) -> dict:
    """三件套齐备度（**统一口径**：缺口 + 下一步动作）。"""
    state = {"source": bool(source), "brief": bool(brief), "breakdown": bool(breakdown)}
    missing = [k for k in READINESS_KEYS if not state[k]]
    return {
        "source": state["source"],
        "brief": state["brief"],
        "breakdown": state["breakdown"],
        "ready": not missing,
        "missing": missing,
        "missing_labels": [READINESS_LABELS[k] for k in missing],
        "next_action": _next_action(state, missing, has_brief=brief,
                                    risk_blocking=risk_blocking,
                                    breakdown_code=breakdown_code),
        "breakdown_reason_code": breakdown_code if "breakdown" in missing else "",
    }


# --------------------------------------------------------------------- 候选枚举
def _origin_of(run, artifact, brief_art, aweme_id: str, brief_rel: str) -> dict:
    """来源批次溯源（A5）：这条复刻是从哪条 T1 采集的哪一镜长出来的。"""
    params = _run_params(run)
    task_id = str(params.get("task_id") or "").strip()
    return {
        "t1_run_id": run.id if run is not None else None,
        "t1_task_id": task_id,
        "n7_artifact_id": brief_art.id if brief_art is not None else None,
        "aweme_id": aweme_id,
        "brief_path": brief_rel,
        "video_artifact_id": artifact.id,
        "batch": str((brief_art.meta or {}).get("batch") or task_id) if brief_art is not None else task_id,
        "title": str((params.get("n6_selected") or {}).get("title") or ""),
        "like_count": str((params.get("n6_selected") or {}).get("like_count") or ""),
        "basis": str((params.get("n6_selected") or {}).get("basis") or ""),
    }


def _work_title_of(run, artifact, brief_rel: str) -> str:
    """候选的**作品名**（下拉框显示用）。

    用户口径（2026-11-26）：下拉项不显示 `Run#91` 这种工程编号，要显示**作品名**。
    取法优先级：N6 选片标题 → 批次目录名（`T1-20261123-持械入宋` → 持械入宋）
    → `run_labels` 的统一口径。**都取不到就退回空串**（前端据此回落到 Run#）。
    """
    from . import run_labels

    title = str((_run_params(run).get("n6_selected") or {}).get("title") or "").strip()
    if title:
        # 标题常带副标题（「《持械入宋：第一季》100集完整版」）→ 取简称
        return run_labels._clean_title(title)
    if brief_rel:
        parts = [p for p in Path(brief_rel).parts if p]
        for p in reversed(parts[:-1]):
            cleaned = run_labels._clean_title(p)
            if cleaned:
                return cleaned
    return run_labels.work_title(run) if run is not None else ""


def _candidate_of(artifact, run) -> dict:
    """一条候选的完整视图（源 + brief + 齐备度 + 溯源）。"""
    aweme_id = _aweme_id_of(artifact, run)
    brief_rel = brief_path_for(run, aweme_id)
    brief_art = brief_artifact_for(run, aweme_id)
    brief_abs = _abs_path(brief_rel) if brief_rel else None
    brief_data = _read_json(brief_abs)
    brief = brief_view(brief_data, brief_rel)

    risk = brief.get("original_risk") or {}
    risk_blocking = bool(risk.get("blocking"))

    source_exists = False
    src_abs = _abs_path(artifact.path)
    if src_abs is not None:
        source_exists = src_abs.is_file()
    breakdown_ok = _breakdown_ready(run)
    breakdown_code = "" if breakdown_ok else _breakdown_reason(run)[0]

    ready = readiness_view(source=source_exists, brief=bool(brief_data),
                           breakdown=breakdown_ok, breakdown_code=breakdown_code,
                           risk_blocking=risk_blocking)

    return {
        "artifact_id": artifact.id,
        "run_id": artifact.run_id,
        "uri": artifact.path,
        "material_class": artifact.material_class,
        "content_sha256": artifact.checksum or "",
        "status": artifact.status,
        "source_exists": source_exists,
        "aweme_id": aweme_id,
        # **作品名**（下拉框显示用——用户口径：不显示 Run#91，要显示作品名）
        "work_title": _work_title_of(run, artifact, brief_rel),
        "brief_artifact_id": brief_art.id if brief_art is not None else None,
        "brief_path": brief_rel,
        "brief": brief,
        "origin": _origin_of(run, artifact, brief_art, aweme_id, brief_rel),
        "readiness": ready,
    }


def candidates(*, include_runs: bool = True) -> dict:
    """枚举**当前 Run 体系内已登记**的候选来源。

    只取 `Artifact.type == "video"`（N6 深挖产出的视频），
    配套 brief 走 `n7_card._card_path` 定位（单一真相源）。
    **不扫描工作区任意目录**（安全边界）。
    """
    from .models import Artifact

    arts = list(Artifact.objects.filter(type=SOURCE_ARTIFACT_TYPE).order_by("-id"))
    rows = []
    seen = set()
    for a in arts:
        run = a.run
        # 同一物理文件只出现一次（不同 Run 可能重复登记同一路径）
        key = (run.id if run else 0, a.path)
        if key in seen:
            continue
        seen.add(key)
        rows.append(_candidate_of(a, run))

    ready_count = sum(1 for r in rows if r["readiness"]["ready"])
    return {
        "schema": "video/remake-sources/1",
        "count": len(rows),
        "ready_count": ready_count,
        "candidates": rows,
        "material_classes": [
            {"value": mc, "label": MATERIAL_CLASS_INFO[mc]["label"],
             "note": MATERIAL_CLASS_INFO[mc]["note"],
             "egress": MATERIAL_CLASS_INFO[mc]["egress"]}
            for mc in MATERIAL_CLASSES
        ],
        "readiness_keys": list(READINESS_KEYS),
        "readiness_labels": dict(READINESS_LABELS),
        "note": ("候选池只含**已登记**的 Artifact；"
                 "可用性 / 缺口 / 下一步动作全部由后端判定，前端只呈现。"),
    }


# ----------------------------------------------------------------- 单态（态②/③）
def local_source_view(source_path: str, material_class: str = "own",
                      breakdown_path: str = "") -> dict:
    """态②「本地视频」的齐备度视图（**不校验文件是否存在**——R0 会校验）。

    本函数只回答「带没带 / 缺什么 / 下一步做什么」。
    """
    mc = material_class if material_class in MATERIAL_CLASSES else "own"
    rel = (source_path or "").strip()
    bd_rel = (breakdown_path or "").strip()
    breakdown_ok = False
    bd_code = ""
    if bd_rel:
        p = _abs_path(bd_rel)
        data = _read_json(p) if (p and p.is_file()) else None
        shots = (data or {}).get("shots") or []
        breakdown_ok = bool(shots) and any(
            ((s.get("vlm") or {}).get("description") or "").strip() for s in shots)
        if not breakdown_ok:
            bd_code = "breakdown_not_ready" if not bd_rel else "breakdown_without_vlm"
    ready = readiness_view(source=bool(rel), brief=False, breakdown=breakdown_ok,
                           breakdown_code=bd_code)
    ready["next_action"] = (
        "本地视频态不带 brief（创作侧）→ 可从 N7 产物选配；缺 breakdown（事实侧）"
        "→ 点「一键拆解」" if ready["missing"] else "已带齐本地视频与 breakdown")
    return {
        "kind": "local_file",
        "source_path": rel,
        "breakdown_path": bd_rel,
        "material_class": mc,
        "material_class_label": MATERIAL_CLASS_INFO[mc]["label"],
        "egress": MATERIAL_CLASS_INFO[mc]["egress"],
        "egress_note": MATERIAL_CLASS_INFO[mc]["note"],
        "readiness": ready,
    }


def bili_source_view(url_or_bvid: str = "", quality: int = 64) -> dict:
    """态③「B 站链接」的**骨架**视图（下载端点由 P-③ 另接）。

    这里只给：画质档、适配器能力声明、版权提示口径、以及「下载中 / 未下载」
    的呈现位。**不下载、不解析、不出网**。
    """
    from .sources import bili_source

    quality = int(quality or bili_source.DEFAULT_QUALITY)
    qualities = [{"value": qn, "label": bili_source.QUALITY_LABELS.get(qn, str(qn))}
                 for qn in sorted(bili_source.QUALITY_LABELS)]
    raw = (url_or_bvid or "").strip()
    bvid = ""
    parse_error = ""
    if raw:
        try:
            bvid = bili_source.parse_bvid(raw)
        except bili_source.BiliError as exc:
            parse_error = "%s: %s" % (exc.code, exc.detail)
    ready = readiness_view(source=bool(bvid), brief=False, breakdown=False)
    ready["next_action"] = ("未下载 → 填 B 站链接后点「下载」（P-③ 端点接入后可用）；"
                            "下载完成后会自动带出源路径与版权提示")
    return {
        "kind": "bilibili_url",
        "url_or_bvid": raw,
        "bvid": bvid,
        "quality": quality,
        "qualities": qualities,
        "parse_error": parse_error,
        "capability": bili_source.capability_view(),
        "license_notice_template": bili_source.license_notice(),
        "download_state": "not_downloaded",   # 前端呈现位：not_downloaded / downloading / ready / failed
        "download_progress": 0,
        "source_path": "",
        "readiness": ready,
    }


def readiness_view_for_payload(payload: dict) -> dict:
    """**建 Run 前**的齐备度判定（态② / 态③ 走后端判，不再前端本地算）。

    纪律原因（v3 §11.1 / P1.5「前端不做本地判定」）：三件套齐备度必须由
    **后端**判定——尤其 breakdown 是否带 VLM 逐镜描述，前端无法可靠判断，
    本地组装会出现「填了路径就当有」的口径漂移。

    入参（POST body）：
      · `kind`：`local_file` / `bilibili_url`
      · `source_path` / `breakdown_path` / `brief_path` / `material_class`
      · `url_or_bvid` / `quality`
    """
    kind = (payload.get("kind") or "local_file").strip()
    if kind == "bilibili_url":
        view = bili_source_view(url_or_bvid=payload.get("url_or_bvid") or "",
                                quality=payload.get("quality") or 64)
    else:
        view = local_source_view(
            source_path=payload.get("source_path") or "",
            material_class=payload.get("material_class") or "own",
            breakdown_path=payload.get("breakdown_path") or "")
    # brief 路径若给了，后端核一次它**真的存在且能读**（前端只呈现）
    brief_rel = (payload.get("brief_path") or "").strip()
    if brief_rel:
        p = _abs_path(brief_rel)
        data = _read_json(p) if (p and p.is_file()) else None
        has_brief = bool(data and (data.get("shots") or []))
        ready = view.get("readiness") or {}
        missing = list(ready.get("missing") or [])
        if has_brief and "brief" not in missing:
            missing.remove("brief")
        if not has_brief and "brief" not in missing:
            missing.append("brief")
        view["readiness"] = readiness_view(
            source=bool(ready.get("source")),
            brief=has_brief,
            breakdown=bool(ready.get("breakdown")),
            breakdown_code=ready.get("breakdown_reason_code") or "")
        view["readiness"]["missing"] = missing
        view["readiness"]["missing_labels"] = [
            {"source": "源（视频）", "brief": "brief（创作侧）",
             "breakdown": "breakdown（事实侧）"}.get(m, m) for m in missing]
        view["readiness"]["ready"] = not missing
        view["readiness"]["next_action"] = _next_action(
            view["readiness"], missing,
            has_brief=has_brief,
            risk_blocking=False,
            breakdown_code=view["readiness"].get("breakdown_reason_code") or "")
    view["kind"] = kind
    view["checked_by"] = "backend"     # 明确标记：判定来自后端
    return view


# ------------------------------------------------------------------- SourceRef
def source_ref(candidate: dict) -> dict:
    """由候选生成 L2 SourceRef（方案 §2.3，含 origin 溯源）。

    **委托给 `core.source_ref`**（L2 契约的**单一实现**，带 schema 校验）——
    本模块不另造一份组装逻辑，避免两处口径漂移。

    **只读组装**，不写库。建 Run 时由前端把 source_path / brief_path 落进
    `Run.params`；本函数给出契约形状，供平台与后续节点共用。
    """
    from . import source_ref as source_ref_mod

    origin = candidate.get("origin") or {}
    extra = {k: v for k, v in origin.items()
             if k not in ("t1_run_id", "t1_task_id", "n7_artifact_id",
                          "aweme_id", "brief_path")}
    return source_ref_mod.artifact_source_ref(
        artifact_id=candidate.get("artifact_id"),
        relative_path=candidate.get("uri") or "",
        material_class=candidate.get("material_class") or "public",
        rights_evidence="T1 采集链产出（自采公开内容）",
        content_sha256=candidate.get("content_sha256") or "",
        origin=source_ref_mod.build_origin(
            t1_run_id=origin.get("t1_run_id"),
            t1_task_id=origin.get("t1_task_id") or "",
            n7_artifact_id=origin.get("n7_artifact_id"),
            aweme_id=origin.get("aweme_id") or "",
            brief_path=origin.get("brief_path") or "",
            extra=extra,
        ),
    )
