"""R6 质检与许可硬阻断预检（R 链）· P2。

**它做什么**：拿 R5 的样片产物跑一遍 **E4 评分器**（`core.e4_scorer`），
产出质检报告 + 切点图（cut_map），并给 N4 人工闸门一个**可核对的批准对象**。

**它不做什么**：
- 不做发布终审（N6 才是）；
- 不替代人工必查项——机器判不了的手部 / 文字 / 三联画接缝 / 角色一致性，
  一律进 `human_required[]`，**没做完就不许判 pass**；
- 不静默跳过任何不适用项——豁免项逐条列出（`exempted[]`）。

**与 A 的样片产出对接**：R5 的产物结构由 `core.comfyui_runner` 产出
（`files[]` 里每条带 `path` / `type` / `status`）。本模块用**容错抽取**读它，
A 的结构微调时不需要同步改这里。
"""
from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings

from . import asset_registry, e4_scorer

#: 样片视频的扩展名（挑产物时按这个认）。
VIDEO_SUFFIXES = (".mp4", ".webm", ".mkv", ".mov", ".avi")

#: R5 进度里可能出现的「样片单元」容器键（容错抽取）。
_SAMPLE_KEYS = ("sample_units", "units", "results", "samples")


# --------------------------------------------------------------------- 抽取
def collect_sample_units(r5_progress: dict) -> list:
    """从 R5 进度里抽出「样片单元」列表（容错）。"""
    prog = r5_progress or {}
    for key in _SAMPLE_KEYS:
        rows = prog.get(key)
        if isinstance(rows, list) and rows:
            out = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                out.append(_normalize_unit(row))
            return out
    return []


def _normalize_unit(row: dict) -> dict:
    unit_id = str(row.get("unit_id") or row.get("unit") or row.get("id") or "").strip()
    files = row.get("files") or []
    if not isinstance(files, list):
        files = []
    video = ""
    for f in files:
        if not isinstance(f, dict):
            continue
        if f.get("status") not in (None, "", "collected"):
            continue
        path = str(f.get("path") or f.get("source_path") or "")
        ftype = str(f.get("type") or "").lower()
        if not path:
            continue
        if ftype in ("video", "output", "h264", "mp4") or \
                Path(path).suffix.lower() in VIDEO_SUFFIXES:
            video = path
            break
    if not video:
        for key in ("video_path", "sample_path", "output_path", "path"):
            val = row.get(key)
            if val:
                video = str(val)
                break
    return {
        "unit_id": unit_id,
        "video_path": video,
        "files": files,
        "cuts": row.get("cuts") or row.get("cut_points") or [],
        "duration": (row.get("duration") or row.get("duration_s")
                     or row.get("actual_duration_s")),
        "qa_report": row.get("qa_report") or "",
        "qa_verdict": row.get("qa_verdict") or "",
        "prompt_id": row.get("prompt_id") or "",
        "request_key": row.get("request_key") or "",
        "sha256": row.get("sha256") or row.get("video_sha256") or "",
        "raw": row,
    }


def _plan_units(run) -> dict:
    """冻结/草案方案里的单元（按 id 索引）——版式与帧区间标记的真相源。"""
    from .models import Artifact
    art = Artifact.objects.filter(run=run, type="plan").order_by("-id").first()
    if art is None:
        return {}
    plan = (art.meta or {}).get("plan") or {}
    out = {}
    for u in plan.get("units") or []:
        uid = u.get("id")
        if uid:
            out[str(uid)] = u
    return out


# --------------------------------------------------------------------- A 的机器层
#: A 的 `core.sample_qa` 六类检查 → E4 rubric 项的**权威映射**。
#:
#: 只有「同一件事、同一口径」的项目才映射过去（分辨率/帧率/帧数/时长/解码/音轨/版式同质）。
#: 口径不同的一律**各算各的**（例如响度：A 用 -23±3 LUFS，E4 用 -24–-14 LUFS），
#: 免得两套标准打架。切点同理：E4 自己按「已知提前偏置」判，A 的结论作为**旁证**记进证据。
QA_CHECK_MAP = {
    "machine.resolution": "resolution_min_720p",
    "machine.fps": "fps_consistent",
    "machine.frames": "frame_count_in_range",
    "machine.duration": "duration_match",
    "machine.decode": "decode_zero_errors",
    "machine.audio_stream": "audio_track_present",
    "layout.unit_flag": "unit_layout_homogeneous",
}

#: A 的检查结果 → E4 的检查状态。
_QA_RESULT_MAP = {"PASS": "pass", "FAIL": "fail",
                   "WARN": "unevaluated", "REVIEW": "unevaluated",
                   "SKIPPED": "unevaluated"}


def load_sample_qa(sample_unit: dict) -> dict | None:
    """读 A 产出的单单元质检报告（`video/sample-qa/1`）。读不到就返回 None。"""
    rel = (sample_unit or {}).get("qa_report") or ""
    if not rel:
        return None
    p = Path(settings.WORKSPACE_ROOT) / rel
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return None


def precomputed_from_qa(qa: dict | None) -> dict:
    """把 A 的检查结果转成 E4 的 `precomputed`（不重复测量）。"""
    out: dict = {}
    if not qa:
        return out
    for row in qa.get("checks") or []:
        name = row.get("check") or ""
        cid = QA_CHECK_MAP.get(name)
        if not cid:
            continue
        status = _QA_RESULT_MAP.get(str(row.get("result") or "").upper(), "unevaluated")
        measured = {k: v for k, v in row.items()
                    if k not in ("check", "result", "detail")}
        out[cid] = {"status": status, "detail": row.get("detail") or "",
                    "measured": measured}
    return out


def voice_segments_from_qa(qa: dict | None) -> int | None:
    """从 A 的报告里取人声段数（`audio.voice` 的 segments）。

    注意口径：那是 **Silero VAD**（有没有人声），不是 ASR（说了什么）——
    E4 的「无意外人声」只需要「有没有」这一层，够用。
    """
    if not qa:
        return None
    for row in qa.get("checks") or []:
        if row.get("check") != "audio.voice":
            continue
        segs = row.get("segments")
        if isinstance(segs, list):
            return len(segs)
        return None
    return None


def measured_cuts_from_qa(qa: dict | None) -> list[float] | None:
    """从 A 的报告里取实测切点（秒）。"""
    if not qa:
        return None
    picture = ((qa.get("sections") or {}).get("picture") or {})
    rows = picture.get("cut_points") or []
    out = []
    for r in rows:
        if isinstance(r, dict) and r.get("t") is not None:
            out.append(float(r["t"]))
        elif isinstance(r, (int, float)):
            out.append(float(r))
    return out or None


def planned_cuts_from_qa(qa: dict | None) -> list[float] | None:
    """从 A 的报告里取提示词时间点（= 规划切点）。"""
    if not qa:
        return None
    cut = (qa.get("sections") or {}).get("cut") or {}
    pts = cut.get("prompt_points") or []
    out = []
    for p in pts:
        try:
            out.append(float(p))
        except (TypeError, ValueError):
            continue
    return out or None


# --------------------------------------------------------------------- 上下文
def build_contexts(run, params: dict, progress: dict, plan_units: dict) -> list:
    """把样片单元 + 方案单元元数据 → E4 上下文列表。"""
    r5 = progress.get("R5") or {}
    units = collect_sample_units(r5)
    route = str((params or {}).get("route") or (params or {}).get("片线类型")
                or e4_scorer.ROUTE_VISUAL).strip()
    if route not in e4_scorer.ROUTES:
        route = e4_scorer.ROUTE_VISUAL
    spec = (params or {}).get("e4_spec") or {}
    ctxs = []
    for u in units:
        if not u["video_path"]:
            continue
        meta = dict(plan_units.get(u["unit_id"]) or {})
        unit_meta = {
            "layout_homogeneous": meta.get("layout_homogeneous"),
            "frames_in_trained_range": meta.get("frames_in_trained_range"),
            "frames": meta.get("frames"),
            "layout": meta.get("layout"),
            "shot_count": meta.get("shot_count") or meta.get("shots"),
            "has_subtitles": bool(meta.get("has_subtitles")),
            "cross_unit_layout_leak": meta.get("cross_unit_layout_leak"),
            "shot_aspects": meta.get("shot_aspects"),
            "shot_durations": meta.get("shot_durations"),
            "av_alignment": meta.get("av_alignment"),
            "duplicate_shot_count": meta.get("duplicate_shot_count"),
            "ending_card": meta.get("ending_card"),
            "speech_visual_sync": meta.get("speech_visual_sync"),
            "voice_character_match": meta.get("voice_character_match"),
        }
        cuts = u.get("cuts") or []
        if isinstance(cuts, str):
            cuts = [float(x) for x in cuts.split(",") if x.strip()]
        cuts = [float(x) for x in cuts]
        duration = u.get("duration") or u.get("duration_s") or meta.get("actual_duration_s")
        # —— 接 A 的机器层验证（core.sample_qa）：结论与测量都复用，不重复测量 ——
        qa = load_sample_qa(u)
        precomputed = precomputed_from_qa(qa)
        voice = voice_segments_from_qa(qa)
        if voice is None:
            voice = (params or {}).get("voice_segments")
        measured = measured_cuts_from_qa(qa)
        planned = planned_cuts_from_qa(qa)
        if planned:
            cuts = planned
        ctxs.append(e4_scorer.E4Context(
            video_path=u["video_path"],
            route=route,
            unit_id=u["unit_id"],
            planned_cuts=cuts,
            planned_duration=float(duration) if duration else None,
            planned_aspect=meta.get("aspect"),
            unit_meta=unit_meta,
            spec=spec,
            voice_segments=voice,
            precomputed=precomputed,
            measured_cuts=measured,
            extra={"detected": u, "sample_qa": qa},
        ))
    return ctxs


# --------------------------------------------------------------------- L0
def l0_precheck(run, params: dict, plan_units: dict) -> list:
    """L0 机器闸门：**只回答「是否存在明确硬阻断」**，不承担发布终审。

    当前口径：客户素材（material_class=client）若未放行出网 → 硬阻断。
    其余（授权细则、原创判定）属 N6 人工终审范围，机器不猜。
    """
    blocks = []
    for uid, u in plan_units.items():
        for b in u.get("reference_bindings") or []:
            asset_id = b.get("asset_id")
            if not asset_id:
                blocks.append({"code": "binding_without_asset", "unit": uid,
                               "detail": "参考图绑定缺 asset_id（没定妆不许开机）"})
                continue
            from .models import Asset
            asset = Asset.objects.filter(asset_id=asset_id).first()
            if asset is None:
                blocks.append({"code": "asset_missing", "unit": uid,
                               "detail": "参考图绑定的资产 %s 不存在" % asset_id})
            elif asset.material_class == "client" and \
                    asset_registry.egress_of(asset) != asset_registry.EGRESS_LOCAL_ONLY:
                blocks.append({"code": "client_material_egress", "unit": uid,
                               "detail": "客户素材 %s 未按 local_only 处置（公理 A4）" % asset_id})
    return blocks


# --------------------------------------------------------------------- 节点体
def body_R6(ctx: dict) -> dict:
    """R6 节点体：跑 E4 → 出质检报告 + 切点图 → N4 人工闸门。"""
    from .remake_views import NodeBlocked, _current_plan, _register_artifact, _run_dir

    run = ctx["run"]
    params = ctx["params"]
    progress = ctx["progress"]

    r5 = progress.get("R5") or {}
    if not r5:
        raise NodeBlocked("samples_not_ready", "R5 未执行 → 没有样片可质检")
    units = collect_sample_units(r5)
    if not units:
        raise NodeBlocked("samples_not_ready",
                          "R5 进度里没有样片单元（sample_units 为空）→ 无法质检")
    missing = [u["unit_id"] or "?" for u in units if not u["video_path"]]
    if missing and len(missing) == len(units):
        raise NodeBlocked("sample_file_missing",
                          "全部样片单元都没有可用的视频文件路径：%s" % "、".join(missing))

    plan_units = _plan_units(run)
    ctxs = build_contexts(run, params, progress, plan_units)
    if not ctxs:
        raise NodeBlocked("samples_not_ready",
                          "样片单元没有可质检的视频（缺 path / files）")

    report = e4_scorer.score_batch(ctxs)
    cut_map = _cut_map(report)

    blocks = l0_precheck(run, params, plan_units)
    if blocks:
        raise NodeBlocked("l0_hard_block",
                          "L0 机器闸门发现硬阻断：%s" % blocks[0]["detail"],
                          {"blocks": blocks})

    from .schema_loader import canonical_hash
    run_dir = _run_dir(run)
    run_dir.mkdir(parents=True, exist_ok=True)
    report_path = run_dir / "qa_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    cut_path = run_dir / "cut_map.json"
    cut_path.write_text(json.dumps(cut_map, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    _register_artifact(run, run.nodes.get(node_key="R6"), "qa_report", report_path,
                       checksum=asset_registry.file_sha256(report_path),
                       meta={"verdict": report.get("verdict"),
                             "avg_score": report.get("avg_score"),
                             "unit_count": report.get("unit_count")})
    _register_artifact(run, run.nodes.get(node_key="R6"), "cut_map", cut_path,
                       checksum=asset_registry.file_sha256(cut_path),
                       meta={"units": len(cut_map.get("units") or [])})

    gate_hash = canonical_hash(report)
    verdict = report.get("verdict")
    human_pending = sorted({
        item["id"]
        for r in report.get("reports") or []
        for item in (r.get("human_required") or [])
    })
    return {
        "state": "AWAIT_HUMAN",
        "gate": "N4",
        "gate_target_hash": gate_hash,
        "progress": {
            "qa_report": {
                "verdict": verdict,
                "verdict_label": e4_scorer.VERDICT_LABEL.get(verdict, verdict),
                "avg_score": report.get("avg_score"),
                "min_score": report.get("min_score"),
                "unit_count": report.get("unit_count"),
                "report_path": _rel(report_path),
                "cut_map_path": _rel(cut_path),
            },
            "cut_map": cut_map,
            "e4_checks": {
                "rubric_check_count": report.get("unit_count") and 30,
                "exempted": sorted({e["id"] for r in report.get("reports") or []
                                    for e in (r.get("exempted") or [])}),
                "unevaluated": sorted({e["id"] for r in report.get("reports") or []
                                       for e in (r.get("unevaluated") or [])}),
                "human_required": human_pending,
            },
            "engine": report.get("engine") or {},
            "hint": ("质检完成：%s（均分 %s）· 待 N4 人工复核（人工必查项 %d 项未做）"
                     % (e4_scorer.VERDICT_LABEL.get(verdict, verdict),
                        report.get("avg_score"), len(human_pending))),
        },
    }


def _cut_map(report: dict) -> dict:
    """切点图：每个单元的规划切点 / 实测切点 / 偏差。"""
    units = []
    for r in report.get("reports") or []:
        checks = {c["id"]: c for c in (r.get("checks") or [])}
        dev = checks.get("cut_point_deviation_within_tolerance") or {}
        units.append({
            "unit_id": r.get("unit_id"),
            "route": r.get("route"),
            "planned_cuts": (r.get("measured") or {}).get("planned_cuts"),
            "raw_cuts": dev.get("measured", {}).get("raw_cuts"),
            "deviations": dev.get("measured", {}).get("deviations"),
            "worst_deviation": dev.get("measured", {}).get("worst_deviation"),
            "verdict": r.get("verdict"),
        })
    return {"units": units,
            "note": "提示词时间点只是参考；实测切点比提示词时间提前约 0.375s（已扣除该偏置）"}


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path(settings.WORKSPACE_ROOT).resolve()).as_posix()
    except ValueError:
        return path.as_posix()


# --------------------------------------------------------------------- 完成度快照
def completion_snapshot(run, plan: dict | None, sample_units: list) -> dict:
    """完成度快照（**后端算，前端只呈现**）。

    `replaced_share` = 已产出样片的单元数 / 方案里的单元数。
    **0.0 不得被显示为「已完成」**——什么都没替换就不叫完成。
    """
    planned = [u.get("id") for u in ((plan or {}).get("units") or []) if u.get("id")]
    produced = []
    for u in sample_units or []:
        if not u.get("video_path"):
            continue
        produced.append(u.get("unit_id") or "?")
    total = len(planned)
    done = len(produced)
    share = round(done / total, 4) if total else 0.0
    if total == 0:
        completed = False
        code = "no_plan_units"
        label = "未完成（方案里没有单元可替换）"
    elif done == 0:
        completed = False
        code = "no_shot_replaced"
        label = "未完成（replaced_share=0.0：还没有任何单元被替换出片）"
    elif done < total:
        completed = False
        code = "partial_units_replaced"
        label = "未完成（已替换 %d/%d 单元）" % (done, total)
    else:
        completed = True
        code = "all_units_replaced"
        label = "已完成（%d/%d 单元已替换）" % (done, total)
    return {
        "completed": completed,
        "replaced_share": share,
        "planned_units": total,
        "produced_units": done,
        "label": label,
        "reason_code": code,
        "reason_text": label,
    }
