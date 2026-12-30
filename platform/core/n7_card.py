"""N7「拉片表与 brief」（VVDAdapter）的只读发现与产物登记。

职责边界（与 n6_deep 同款纪律）：
  - 只读扫描 output/cards/<批次>/ 下的卡产物，平台不重算任何语义列；
  - 产物登记复用 artifact_store.register 的幂等键（run+type+path）；
  - 人工修订草稿（draft CSV + sidecar semantic）经 save_draft 单一入口写回，
    写回后 promote 才允许执行（与 fill_card 的 17 列草稿契约一致）。

卡产物文件族（同一 aweme_id 最多 6 份，按流水线阶段递进）：
  对标卡-<pf>-<id>.csv                init 骨架（13 列，语义列留空）
  对标卡-<pf>-<id>_brief.json         init brief 骨架（shots 待补）
  对标卡-<pf>-<id>_draft.csv          draft 17 列草稿（人工修订对象）
  对标卡-<pf>-<id>_draft.json         draft sidecar（证据 + semantic 三列）
  对标卡-<pf>-<id>_confirmed.csv      promote 正式 13 列卡
  对标卡-<pf>-<id>_confirmed_brief.json  promote 完整 brief（N7 最终交付物）
"""
import csv
import json
from pathlib import Path

from django.conf import settings

from . import artifact_store, n6_deep

CARD_ROOT = Path("output") / "cards"

# 文件族白名单：key → (文件名模板, 中文名, 说明)
CARD_FILES = {
    "skeleton": ("对标卡-{pf}-{id}.csv", "拉片骨架", "init 产出的 13 列空骨架"),
    "skeleton_brief": ("对标卡-{pf}-{id}_brief.json", "brief 骨架", "init 产出的 brief 骨架（shots 待补）"),
    "draft": ("对标卡-{pf}-{id}_draft.csv", "拉片草稿", "draft 17 列草稿（人工修订对象）"),
    "sidecar": ("对标卡-{pf}-{id}_draft.json", "拉片证据", "draft sidecar：端点原始输出、校验与语义三列"),
    "card": ("对标卡-{pf}-{id}_confirmed.csv", "拉片表·正式卡", "promote 正式 13 列卡（N7 交付物）"),
    "brief": ("对标卡-{pf}-{id}_confirmed_brief.json", "生成输入契约", "promote 完整 brief（N7 最终交付物）"),
}

# 草稿里人工可改的列（draft CSV 内）——其余列（时间码/时长/证据）由脚本维护
DRAFT_EDITABLE_CSV_COLS = ["画面", "景别", "内容/动作", "台词/字幕",
                           "情绪功能", "叙事功能", "生成提示词", "待核验", "需人工确认"]
# 人工可改的语义三列（在 sidecar 的 shots[].semantic 里，promote 从这里取）
DRAFT_EDITABLE_SEM_COLS = ["variable_slot", "reuse_type", "original_risk"]

REVIEW_TIERS = ("无", "轻微", "关键", "失败")


def _batch(run) -> str:
    from . import analyzer_runner
    return analyzer_runner.batch_name(run)


def cards_dir(run) -> Path:
    return settings.WORKSPACE_ROOT / CARD_ROOT / _batch(run)


def _card_path(run, aweme_id: str, key: str):
    """白名单 + 路径逃逸校验：只返回文件族中真实存在的那一份。"""
    spec = CARD_FILES.get(key)
    if spec is None or not aweme_id:
        return None
    pf = n6_deep.media_dir_name(run)
    root = (settings.WORKSPACE_ROOT / CARD_ROOT).resolve()
    p = (cards_dir(run) / spec[0].format(pf=pf, id=aweme_id)).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        return None
    return p if p.is_file() else None


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _read_csv_rows(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def review_stats(rows: list[dict]) -> dict:
    """草稿的待核验分布（人工核对量的直接读数）。"""
    dist = {t: 0 for t in REVIEW_TIERS}
    for r in rows:
        t = (r.get("待核验") or "无").strip() or "无"
        dist[t] = dist.get(t, 0) + 1
    must = dist.get("关键", 0) + dist.get("失败", 0)
    return {"total": len(rows), "dist": dist, "must_check": must}


def discover(run) -> dict:
    """N7 运行情况（只读）：选片/N6 前置 + 卡产物阶段 + 待核验分布 + 交付物清单。"""
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    manifest = n6_deep.manifest_path(run, aweme_id) if aweme_id else None

    files = {}
    for key, (_tpl, label, desc) in CARD_FILES.items():
        p = _card_path(run, aweme_id, key) if aweme_id else None
        files[key] = {
            "key": key, "label": label, "desc": desc,
            "exists": bool(p),
            "url": f"/api/runs/{run.id}/n7/download?file={key}" if p else "",
        }

    draft_rows = []
    stats = {"total": 0, "dist": {}, "must_check": 0}
    if files["draft"]["exists"]:
        draft_rows = _read_csv_rows(_card_path(run, aweme_id, "draft"))
        stats = review_stats(draft_rows)

    # brief 内容摘要（promote 后的最终交付物）
    brief_shots = None
    bp = _card_path(run, aweme_id, "brief") if aweme_id else None
    if bp:
        b = _read_json(bp) or {}
        brief_shots = len(b.get("shots") or [])

    # 状态判定（平台只读，不推进）
    if not aweme_id:
        status = "未选择"
    elif not manifest:
        status = "N6 未产出"
    elif files["card"]["exists"] and files["brief"]["exists"]:
        status = "已产出"
    elif files["draft"]["exists"]:
        status = "草稿待人审"
    elif files["skeleton"]["exists"]:
        status = "骨架已生成"
    else:
        status = "未生成"

    # 节点真实状态（2026-11-24 R52）：磁盘状态（status）只看产物文件是否存在，
    # 与 NodeTask.status 不同源。Run #91 实测：promote 失败 → 节点 FAILED，
    # 但 draft CSV 还在 → 磁盘状态仍是「草稿待人审」→ 前端误以为可继续人审，
    # 且 `isTaskUnfinished` 也据此判「未完成」。这里把节点状态与失败原因一并
    # 透出，让前端能显示「拉片失败 + 重跑 draft」入口。
    node = _n7_node(run)
    node_status = node.status if node else ""
    node_reason = ""
    node_text = ""
    if node:
        node_reason = node.reason_code or ""
        node_text = node.reason_text or ""

    # R53：草稿就绪度（唯一判据）。就绪时把状态从「拉片失败」翻成
    # 「可提交正式卡」——用户补齐草稿后状态必须自动跟上，不能还挂着失败态。
    ready = draft_readiness(run)
    draft_ready = bool(ready.get("ready"))
    if draft_ready and status == "草稿待人审":
        status = "可提交正式卡"

    return {
        "available": files["card"]["exists"] and files["brief"]["exists"],
        "batch": _batch(run),
        "aweme_id": aweme_id,
        "selected": sel,
        "n6_ready": bool(manifest),
        "status": status,
        # 节点实况（与磁盘 status 分开，避免把 FAILED 误读成「草稿待人审」）
        "node_status": node_status,
        "node_reason_code": node_reason,
        "node_reason_text": node_text,
        # 草稿就绪度：界面据此决定「提升为正式卡」按钮是否可用
        "draft_ready": draft_ready,
        "draft_missing": ready.get("missing") or [],
        "draft_missing_count": ready.get("missing_count", 0),
        "draft_ready_reason": ready.get("reason") or "",
        "files": files,
        "draft_stats": stats,
        "brief_shots": brief_shots,
        "readonly": True,
    }


def brief(run) -> dict:
    """Run 列表轮询用的轻量摘要（只读磁盘与 params）。"""
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    card = _card_path(run, aweme_id, "card") if aweme_id else None
    draft = _card_path(run, aweme_id, "draft") if aweme_id else None
    must = 0
    if draft:
        must = review_stats(_read_csv_rows(draft))["must_check"]
    if not aweme_id:
        status = "未选择"
    elif card:
        status = "已产出"
    elif draft:
        status = "草稿待人审"
    else:
        status = "未生成"
    # R52/R53：节点 FAILED 也要能在 Run 列表轮询摘要里看到（不只在 /n7/status）；
    # 否则列表徽标仍显示「草稿待人审」，与 N7 面板的「拉片失败」不一致。
    # R53 进一步：草稿补齐后状态**自动**翻成「可提交正式卡」（不再挂失败态）。
    node = _n7_node(run)
    node_status = node.status if node else ""
    ready = draft_readiness(run)
    draft_ready = bool(ready.get("ready"))
    if status == "草稿待人审":
        status = "可提交正式卡" if draft_ready else (
            "拉片失败" if node_status == "FAILED" else "草稿待人审")
    return {
        "available": bool(card),
        "selected": bool(aweme_id),
        "aweme_id": aweme_id,
        "title": sel.get("title", ""),
        "status": status,
        "node_status": node_status,
        "draft_ready": draft_ready,
        "must_check": must,
        "readonly": True,
    }


def draft_rows(run) -> dict:
    """拉片表单的数据源：draft CSV 行 + sidecar 语义三列 + 帧图 URL（按 N6 序号）。"""
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    dp = _card_path(run, aweme_id, "draft")
    sp = _card_path(run, aweme_id, "sidecar")
    if not dp or not sp:
        return {"available": False, "rows": [], "columns": []}
    rows = _read_csv_rows(dp)
    side = _read_json(sp) or {}
    side_shots = {s.get("shot_id"): s for s in side.get("shots", [])}
    out = []
    for i, r in enumerate(rows):
        sid = r.get("镜号", "")
        ss = side_shots.get(sid, {})
        sem = ss.get("semantic") or {}
        out.append({
            "index": i,
            "shot_id": sid,
            "timecode": r.get("时间码", ""),
            "duration_s": r.get("时长秒", ""),
            "frame_url": f"/api/runs/{run.id}/n6/frame?index={i}",
            # draft CSV 内的人工可改列
            "画面": r.get("画面", ""), "景别": r.get("景别", ""),
            "内容/动作": r.get("内容/动作", ""), "台词/字幕": r.get("台词/字幕", ""),
            "情绪功能": r.get("情绪功能", ""), "叙事功能": r.get("叙事功能", ""),
            "生成提示词": r.get("生成提示词", ""),
            "待核验": (r.get("待核验") or "无").strip() or "无",
            "需人工确认": r.get("需人工确认", ""),
            "证据来源": r.get("证据来源", ""),
            # sidecar 语义三列（promote 从这里取）
            "variable_slot": sem.get("variable_slot", ""),
            "reuse_type": sem.get("reuse_type", ""),
            "original_risk": sem.get("original_risk", ""),
        })
    return {
        "available": True,
        "aweme_id": aweme_id,
        "rows": out,
        "columns": DRAFT_EDITABLE_CSV_COLS + DRAFT_EDITABLE_SEM_COLS,
        "stats": review_stats(rows),
        "endpoint_model": ((side.get("meta") or {}).get("model") or ""),
        "elapsed_s": ((side.get("meta") or {}).get("elapsed_s")),
    }


def save_draft(run, rows: list[dict]) -> dict:
    """人工修订写回：draft CSV 的可改列 + sidecar 的语义三列（其余列原样保留）。

    纪律（与 fill_card 契约对齐）：
      - 只按「镜号」对位更新，不增删行、不动时间码/时长/证据列；
      - 待核验值域收敛到 4 档（无/轻微/关键/失败），非法值拒绝整批；
      - 写回后由 promote 重新装配正式卡（平台不直接改正式卡）。
    """
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    dp = _card_path(run, aweme_id, "draft")
    sp = _card_path(run, aweme_id, "sidecar")
    if not dp or not sp:
        return {"saved": False, "reason": "草稿或 sidecar 不存在（先跑 N7 draft）"}

    cur = _read_csv_rows(dp)
    side = _read_json(sp) or {}
    side_shots = {s.get("shot_id"): s for s in side.get("shots", [])}
    by_id = {str(r.get("shot_id")): r for r in (rows or [])}

    bad_tier = [str(r.get("shot_id")) for r in (rows or [])
                if (str(r.get("待核验") or "无").strip() or "无") not in REVIEW_TIERS]
    if bad_tier:
        return {"saved": False, "reason": f"待核验值非法（只允许 {'/'.join(REVIEW_TIERS)}）：{bad_tier[:5]}"}

    updated = 0
    for row in cur:
        sid = row.get("镜号", "")
        inc = by_id.get(sid)
        if not inc:
            continue
        for c in DRAFT_EDITABLE_CSV_COLS:
            if c in inc:
                row[c] = str(inc[c] or "")
        ss = side_shots.get(sid)
        if ss is not None:
            sem = ss.setdefault("semantic", {})
            for c in DRAFT_EDITABLE_SEM_COLS:
                if c in inc:
                    sem[c] = str(inc[c] or "")
        updated += 1
    if updated == 0:
        return {"saved": False, "reason": "没有可对位的镜号（草稿未变更）"}

    cols = list(cur[0].keys())
    with dp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(cur)
    sp.write_text(json.dumps(side, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"saved": True, "updated": updated, "stats": review_stats(cur)}


def _n7_node(run):
    from .models import NodeTask
    return NodeTask.objects.filter(run=run, node_key="N7").first()


# 正式卡要求非空的 7 个语义列（make_card.SEMANTIC）——promote 的硬闸门。
# 本模块不 import 脚本侧（脚本按 __file__ 定位仓库根，平台侧 import 反而脆），
# 口径与 make_card.SEMANTIC 逐字一致，改动需同步。
REQUIRED_SEMANTIC = ["visual", "action", "narrative_function", "emotional_function",
                      "variable_slot", "reuse_type", "original_risk"]
# 草稿 CSV 提供前 4 列（事实层），sidecar 提供后 3 列（语义层）
_CSV_SEMANTIC = {"visual": "画面", "action": "内容/动作",
                 "narrative_function": "叙事功能", "emotional_function": "情绪功能"}
_SIDE_SEMANTIC = {"variable_slot": "variable_slot", "reuse_type": "reuse_type",
                  "original_risk": "original_risk"}


def draft_readiness(run) -> dict:
    """**草稿是否已满足 promote 的语义格要求**（唯一真相源）。

    R53（2026-11-25）：此前「能不能提升正式卡」靠 `NodeTask.reason_code` 判断，
    而 reason_code 会被**历史失败**污染——Run #91 实测：draft 先失败（draft_failed，
    节点→FAILED），之后 promote 又失败（语义格空），但节点已是 FAILED，
    `_transition(node,"error")` 抛 InvalidTransition 被静默吞掉 → reason_code
    **永远停在 draft_failed**。用户随后补齐了全部语义格，草稿实际已可提升，
    而按 reason_code 判断却给出「不可提升」→ 「提升为正式卡」按钮消失。

    正确判据是**草稿当前内容**：把 promote 的装配逻辑（build_confirmed_row）
    在这里复刻一遍，逐镜逐列检查是否为空。本函数是**纯只读**：
      - 不改节点状态、不写盘、不重算语义；
      - 缺格时给出精确清单（供界面提示补哪一格）；
      - 齐了时 ready=True，界面据此显示「提升为正式卡」。
    """
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    dp = _card_path(run, aweme_id, "draft")
    sp = _card_path(run, aweme_id, "sidecar")
    if not dp or not sp:
        return {"ready": False, "missing": [], "total_shots": 0,
                "reason": "草稿或 sidecar 不存在（先跑 N7 draft）"}

    rows = _read_csv_rows(dp)
    side = _read_json(sp) or {}
    side_shots = {s.get("shot_id"): s for s in (side.get("shots") or [])}

    missing = []
    for r in rows:
        sid = r.get("镜号", "")
        sem = (side_shots.get(sid) or {}).get("semantic") or {}
        # visual = 景别：画面（与 build_confirmed_row 同款装配）
        visual = r.get("画面", "")
        shot_size = r.get("景别", "")
        if shot_size and visual:
            visual = f"{shot_size}：{visual}"
        values = {
            "visual": visual,
            "action": r.get("内容/动作", ""),
            "narrative_function": r.get("叙事功能", ""),
            "emotional_function": r.get("情绪功能", ""),
            "variable_slot": sem.get("variable_slot", ""),
            "reuse_type": sem.get("reuse_type", ""),
            "original_risk": sem.get("original_risk", ""),
        }
        for col in REQUIRED_SEMANTIC:
            if not str(values.get(col, "") or "").strip():
                missing.append({"shot_id": sid, "column": col,
                                "source": "sidecar" if col in _SIDE_SEMANTIC else "csv"})
    return {
        "ready": not missing,
        "missing": missing,
        "missing_count": len(missing),
        "total_shots": len(rows),
        "reason": "" if not missing else
                   ("%d 个语义格为空（%s）" % (
                       len(missing),
                       "、".join("%s.%s" % (m["shot_id"], m["column"])
                                  for m in missing[:8]))),
    }


def card_rows(run) -> dict:
    """正式卡（promote 后的 13 列）内容 —— 「已产出」态的主体视图。

    读 confirmed CSV（与 make_card.COLS 同序）+ confirmed_brief.json；
    只读，不重算、不改写。草稿（draft CSV）另由 draft_rows() 提供。
    """
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    cp = _card_path(run, aweme_id, "card")
    bp = _card_path(run, aweme_id, "brief")
    if not cp or not bp:
        return {"available": False, "rows": [], "columns": [], "brief": None}
    rows = _read_csv_rows(cp)
    brief = _read_json(bp) or {}
    src = brief.get("source") or {}
    blueprint = brief.get("ai_blueprint") or {}
    return {
        "available": True,
        "aweme_id": aweme_id,
        "rows": rows,
        "columns": list(rows[0].keys()) if rows else [],
        "shot_count": len(rows),
        "brief": {
            "summary": brief.get("summary") or "",
            "source": src,
            "shots": brief.get("shots") or [],
            "production_shots": brief.get("production_shots") or [],
            "ai_blueprint": blueprint,
            "variables": blueprint.get("variables") or {},
            "core_formula": blueprint.get("core_formula") or "",
            "originality_guard": blueprint.get("originality_guard") or "",
        },
        "readonly": True,
    }


def register_artifacts(run, node_task=None, kinds=("draft", "sidecar")) -> dict:
    """把 N7 卡产物登记进 Artifact 表（幂等：run+type+path；重复执行不新增行）。

    kinds: draft 阶段登记 ("draft","sidecar")；promote 阶段登记 ("card","brief")。
    type 映射：draft→draft_card、sidecar→draft_sidecar、card→card、brief→brief。
    返回 {registered, skipped, errors}；不抛异常——登记失败不应拖垮已完成的拉片。
    """
    from .models import Artifact

    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    out = {"registered": [], "skipped": [], "errors": []}
    if not aweme_id:
        out["errors"].append("未选片，无可登记的 N7 产物")
        return out
    node_task = node_task or _n7_node(run)
    type_map = {"draft": "draft_card", "sidecar": "draft_sidecar",
                "card": "card", "brief": "brief"}
    kind_map = {"draft": "card_draft", "sidecar": "card_sidecar",
                "card": "card", "brief": "brief"}
    count_label = {"draft": "拉片草稿", "sidecar": "拉片证据",
                   "card": "拉片表", "brief": "生成输入契约"}
    pf = n6_deep.media_dir_name(run)
    for key in kinds:
        p = _card_path(run, aweme_id, key)
        if not p:
            out["skipped"].append({"type": type_map[key], "reason": "文件不在磁盘"})
            continue
        rel = p.relative_to(settings.WORKSPACE_ROOT).as_posix()
        meta = {"aweme_id": aweme_id, "batch": _batch(run), "stage": key,
                "count_label": f"1 份{count_label[key]}"}
        try:
            art, _warns = artifact_store.register(
                run, type=type_map[key], path=rel, node_task=node_task,
                asset_key=artifact_store.asset_key("n7", kind_map[key], pf, aweme_id),
                material_class=Artifact.MaterialClass.PUBLIC, meta=meta)
        except Exception as e:  # noqa: BLE001 —— 登记失败不吞掉拉片成果
            out["errors"].append(f"{type_map[key]}: {type(e).__name__}: {e}")
            continue
        out["registered"].append({"type": type_map[key], "id": art.id, "path": rel})
    return out


def download_file(run, key: str):
    """下载白名单：只允许文件族里的真实文件（路径逃逸防护）。"""
    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    if key not in CARD_FILES:
        return None
    return _card_path(run, aweme_id, key)
