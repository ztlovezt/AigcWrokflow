"""N6「单条深挖（下载抽帧）」——人工选片闸门 + 交付物只读出口。

背景（《T1关键词扫榜剩余待联调链路梳理.md》§5.2 / §六 G-2）：
    N6 的前置是**人工选片**——用户在 N5 候选清单里挑 1 条，
    写入 `Run.params["selected_aweme_id"]`，再由下载/抽帧产出视频 + 帧目录 + manifest。
    平台当前**未驱动** N6 执行（M1_CHAIN 不含 N6，MediaAdapter 待建），
    因此本模块只承担两件事：
      ① **选片闸门**：校验候选归属 → 把选择写入 `Run.params`（G-2 的载体口径）；
      ② **交付物只读发现**：读脚本侧已落盘的 manifest / 视频 / 帧，呈现 N6 运行情况。

硬约束：
  - **只读产物**：不注册 Artifact、不改 NodeTask 状态、不推进流程、不写任何媒体文件；
  - **候选闸门**：只接受**本 Run 的 N5 候选清单里存在**的 aweme_id，
    杜绝「随便填一个 ID 就去下载」；
  - **路径安全**：帧与视频一律按 manifest 内的**序号**索引取，
    解析后必须仍在 output/media 之下（与 N5 同款白名单判定）；
  - **不重算**：manifest 里的 duration / frames / metrics 原样透出，前端不另算。
"""
import json
from pathlib import Path

from django.conf import settings

from . import n5_derive
from .models import Artifact

# 平台名 → 媒体目录名（与 mediacrawler 的落盘口径一致：抖音是 dy）
MEDIA_DIRS = {"douyin": "dy", "dy": "dy", "xhs": "xhs", "xiaohongshu": "xhs"}
MEDIA_ROOT = Path("output") / "media"
FRAME_ROOT = MEDIA_ROOT / "frames"

# N6 交付物的中文名与说明（与 node_labels.ARTIFACT_TYPES 同一口径）
N6_ITEMS = {
    "video": ("深挖视频", "下载到本机的原始视频文件（N6 产出）。"),
    "manifest": ("抽帧清单", "帧清单：每帧的秒点、落盘路径与大小，是抽帧结果的唯一真相源。"),
    "frames": ("抽帧目录", "按时长比例抽取的帧图片目录，供 N7 拉片逐帧填写语义列。"),
}


def media_dir_name(run) -> str:
    platform = str(((run.params or {}).get("platform")) or "douyin")
    return MEDIA_DIRS.get(platform, platform)


def _media_dir(run) -> Path:
    return settings.WORKSPACE_ROOT / MEDIA_ROOT / media_dir_name(run)


def _manifest_path(run, aweme_id: str):
    """manifest 路径（存在才返回）。"""
    if not aweme_id:
        return None
    p = (_media_dir(run) / str(aweme_id) / "manifest.json")
    try:
        p.resolve().relative_to((settings.WORKSPACE_ROOT / MEDIA_ROOT).resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


def manifest_path(run, aweme_id: str):
    """公开版 manifest 路径（供 N7 等下游模块定位 N6 产物）。"""
    return _manifest_path(run, aweme_id)


def selected(run) -> dict:
    """当前选中的深挖对象。

    **稳定关联键优先、易失索引兜底**（2026-11-14）：
      ① Run.params.selected_aweme_id（易失：可能被取消选片清空）；
      ② 兜底 A：已登记产物的 asset_key（n6:manifest:<平台目录>:<aweme_id>）——稳；
      ③ 兜底 B：磁盘上 output/media/<平台目录>/*/manifest.json —— 最稳（产物本体是权威）。
    之前只有 ①，任一误操作清空它，N6/N7 的交付清单与草稿就会全线变成「未选择」
    （19:19 真实事故：selected 被清 → Run 列表 N6/N7 交付清单整条消失）。

    **归属校验**（2026-11-24 修复）：①②③ 三条路径拿到的 aweme_id 都必须
    通过 ``_owns_aweme`` 校验才算「本 Run 的深挖对象」。
    原因：磁盘 manifest 与 ``params.selected_aweme_id`` 都是**可跨 Run 复用**
    的载体——params 可能残留上一批的选片，磁盘 manifest 是共享物理目录。
    不校验就会让新 Run 凭空认领别人的深挖产物（Run #91 认领 Run #43 的
    11-14 深挖产物：n6 摘要显示「已产出 8 帧」、帧图可下载，而本 Run
    从未选片、从未深挖、Artifact 表为空）。
    """
    p = (run.params or {}).get("n6_selected") or {}
    aweme_id = str((run.params or {}).get("selected_aweme_id") or "").strip()
    source = "params"
    if aweme_id and not _owns_aweme(run, aweme_id):
        # 陈旧选片（残留的其他批次选片）→ 不认领，走兜底重查
        aweme_id = ""
    if not aweme_id:
        aweme_id, source = _recover_aweme_id(run)
    if not aweme_id:
        return {}
    out = dict(p)
    out["aweme_id"] = aweme_id
    out["selected_source"] = source
    return out


def _owns_aweme(run, aweme_id: str) -> bool:
    """该 aweme_id 是否属于**本 Run**（三条归属证据任一成立即算）。

    ① **候选清单**：本 Run 的 N5 候选清单里含该 id（选片闸门的唯一依据）；
    ② **已登记产物**：本 Run 的 Artifact 里带 n6:<kind>:<平台目录>:<aweme_id> 键；
    ③ **磁盘 manifest 来源批次**：manifest.source.derived_csv 指向本 Run 的批次目录。

    三条都不成立 → 不属于本 Run。注意：① 依赖 N5 交付物，而 N5 尚未产出时
    本 Run 根本不可能选过片——此时 ②③ 是唯一依据，故不能只看 ①。
    """
    aweme_id = str(aweme_id or "").strip()
    if not aweme_id:
        return False
    # ① 候选清单
    try:
        if aweme_id in candidate_ids(run):
            return True
    except Exception:  # noqa: BLE001 —— 判据失败不崩，退到后两条
        pass
    # ② 已登记产物（稳定业务键）
    try:
        from .models import Artifact
        if Artifact.objects.filter(run=run, asset_key__endswith=f":{aweme_id}").exists():
            return True
    except Exception:  # noqa: BLE001
        pass
    # ③ 磁盘 manifest 的来源批次
    batch = n5_derive.batch_of(run)
    if not batch:
        return False
    mp = _manifest_path(run, aweme_id)
    if not mp:
        return False
    manifest = _as_dict(_read_json(mp))
    return bool(batch) and _manifest_batch(manifest) == batch


def _recover_aweme_id(run) -> tuple:
    """从已登记产物（asset_key）或磁盘 manifest 反查深挖对象。

    返回 (aweme_id, source)：source ∈ {"asset_key", "disk"}；查不到返回 ("", "")。
    """
    # ② 兜底 A：产物登记表的稳定业务键
    try:
        from .models import Artifact
        rows = (Artifact.objects.filter(run=run, asset_key__startswith="n6:manifest:")
                .order_by("-id").values_list("asset_key", flat=True))
        for key in rows:
            parts = str(key).split(":")
            if len(parts) >= 4 and parts[-1]:
                return parts[-1], "asset_key"
    except Exception:  # noqa: BLE001 —— 兜底路径不因查询失败而崩
        pass
    # ③ 兜底 B：磁盘 manifest（产物本体是权威）
    #
    # **必须校验归属**（2026-11-24 修复）：磁盘上的 manifest 是**跨 Run 共享**的
    # 物理目录（output/media/dy/<aweme_id>/manifest.json），里面装的是「哪条内容
    # 被深挖过」，**不带 Run 归属**。旧实现按 mtime 取最新一条直接认领，于是
    # 任何新 Run 只要磁盘上存在任何历史 manifest，就会把**别人的深挖产物**
    # 当成自己的（Run #91 认领了 Run #43 的 11-14 深挖产物：n6 摘要显示
    # 「已产出 8 帧」、帧图可看，而 Run #91 自己从未选片、从未深挖）。
    #
    # 归属判据（任一成立即视为「本 Run 的产物」）：
    #   ① 本 Run 的 N5 候选清单里含该 aweme_id（选片闸门的唯一依据）；
    #   ② manifest.source.derived_csv 指向**本 Run 的批次目录**。
    # 两者都不成立 → 不是本 Run 的产物 → 不认领（宁可显示「未选择」，
    # 也不给用户一个凭空冒出的交付物）。
    d = _media_dir(run)
    if not d.is_dir():
        return "", ""
    cand_ids = candidate_ids(run)
    batch = n5_derive.batch_of(run)
    cands = sorted((p for p in d.glob("*/manifest.json") if p.is_file()),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for mp in cands:
        m = _read_json(mp)
        if not isinstance(m, dict):
            continue
        aweme_id = str(m.get("aweme_id") or "").strip()
        if not aweme_id:
            continue
        if aweme_id in cand_ids:
            return aweme_id, "disk"
        if batch and _manifest_batch(m) == batch:
            return aweme_id, "disk"
    return "", ""


def _manifest_batch(manifest: dict) -> str:
    """从 manifest.source.derived_csv 反推它属于哪个批次（取父目录名）。

    fetch_video.py 写 manifest 时把 `--derived` 的绝对路径记在
    ``source.derived_csv``，其父目录就是批次目录（如
    ``output/review/T1-20261111-马尔芙小姐``）。
    """
    src = _as_dict(manifest.get("source"))
    raw = str(src.get("derived_csv") or "")
    if not raw:
        return ""
    return Path(raw.replace("\\", "/")).parent.name


def candidate_ids(run) -> set[str]:
    """本 Run 的 N5 候选清单里的全部 aweme_id（选片闸门的唯一依据）。"""
    ids = set()
    data = n5_derive.discover(run)
    for row in data.get("candidates") or []:
        v = str(row.get("aweme_id") or "").strip()
        if v:
            ids.add(v)
    return ids


def _candidate_row(run, aweme_id: str) -> dict:
    data = n5_derive.discover(run)
    for row in data.get("candidates") or []:
        if str(row.get("aweme_id") or "").strip() == str(aweme_id).strip():
            return row
    return {}


def select(run, aweme_id: str, operator: str = "本人") -> dict:
    """写入选片结果到 Run.params（幂等）。

    闸门：aweme_id 必须在本 Run 的 N5 候选清单内，否则拒绝——
    「从候选里挑一条」是业务规则，不能绕过候选清单直接选 ID。
    """
    aweme_id = str(aweme_id or "").strip()
    if not aweme_id:
        raise n5_derive.analyzer_runner.ReportError("bad_aweme_id", "未指定内容 ID")
    ids = candidate_ids(run)
    if not ids:
        raise n5_derive.analyzer_runner.ReportError(
            "no_candidates", "本 Run 还没有 N5 候选清单，无法选片（先产出 N5 派生交付物）")
    if aweme_id not in ids:
        raise n5_derive.analyzer_runner.ReportError(
            "not_a_candidate", f"内容 {aweme_id} 不在本 Run 的 N5 候选清单里，无法作为深挖对象")
    row = _candidate_row(run, aweme_id)
    params = dict(run.params or {})
    if str(params.get("selected_aweme_id") or "") == aweme_id:
        return {"selected": True, "unchanged": True, "aweme_id": aweme_id,
                "n6_selected": params.get("n6_selected") or {}}
    from django.utils import timezone
    payload = {
        "aweme_id": aweme_id,
        "title": row.get("title", ""),
        "group": row.get("分组", ""),
        "nature": row.get("分组性质", ""),
        "basis": row.get("入选依据", ""),
        "like_count": row.get("like_count", ""),
        "hit_multiple": row.get("hit_multiple", ""),
        "selected_at": timezone.now().isoformat(timespec="seconds"),
        "operator": str(operator or "本人"),
    }
    params["selected_aweme_id"] = aweme_id
    params["n6_selected"] = payload
    run.params = params
    run.save(update_fields=["params", "updated_at"])
    return {"selected": True, "unchanged": False, "aweme_id": aweme_id, "n6_selected": payload}


def clear_selection(run) -> dict:
    """清除选片（需调用方显式确认）。

    **已产出链路时拒绝清空**（2026-11-14）：N6/N7 一旦产出交付物，
    selected_aweme_id 就是这些交付物与 Run 的**唯一**关联键（Run 列表的 N6/N7
    交付清单、草稿表单都按它索引）。清空它 = 交付物变孤儿（19:19 真实事故：
    误点一次就把整条链路的交付清单从界面抹掉）。
    若确需改选另一条内容，正确做法是**保留旧产物并新增选片**，而不是抹掉关联。
    """
    params = dict(run.params or {})
    had = bool(params.get("selected_aweme_id"))
    if had:
        done = _produced_aweme_ids(run)
        if done:
            raise n5_derive.analyzer_runner.ReportError(
                "has_deliverables",
                f"该内容已完成深挖/拉片（产物 {len(done)} 份），取消选片会让这些交付物失去关联——"
                f"请改选另一条候选，或先在 N6/N7 面板确认后再处理。")
    params.pop("selected_aweme_id", None)
    params.pop("n6_selected", None)
    run.params = params
    run.save(update_fields=["params", "updated_at"])
    return {"selected": False, "unchanged": not had}


def _produced_aweme_ids(run) -> set:
    """本 Run 已产出交付物的 aweme_id 集合（按稳定 asset_key 判定）。"""
    try:
        from .models import Artifact
        keys = (Artifact.objects.filter(run=run).exclude(asset_key="")
                .values_list("asset_key", flat=True))
        return {k.split(":")[-1] for k in keys
                if str(k).startswith(("n6:", "n7:")) and len(str(k).split(":")) >= 4}
    except Exception:  # noqa: BLE001
        return set()


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _as_dict(value):
    """**类型校验的安全取值**：非 dict 一律回落到空 dict。

    背景（2026-11-14 修复）：manifest 由多个来源产出——fetch_video.py 写的是
    dict，而 `_rebuild_manifest.py` 曾写字符串（"rebuild_from_frames+mp4"）。
    原来的 `manifest.get("source") or {}` 在字符串上**为真**，于是
    `src.get("video")` 抛 AttributeError → GET /n6/status 直接 500。
    这里统一做类型判断，字符串 / None / 列表都安全退化。
    """
    return value if isinstance(value, dict) else {}


def _as_list(value):
    """非 list 一律回落到空列表（frames 等数组字段的安全取值）。"""
    return value if isinstance(value, list) else []


def discover(run) -> dict:
    """N6 运行情况（只读）：选片状态 + 交付物 + 帧清单。"""
    sel = selected(run)
    aweme_id = sel.get("aweme_id", "")
    n5_ready = n5_derive.brief(run).get("available", False)
    mp = _manifest_path(run, aweme_id) if aweme_id else None
    raw = _read_json(mp) if mp else None
    # 类型校验：manifest 必须是 dict（JSON 数组 / 字符串 / 数字都要安全退化）
    manifest = _as_dict(raw)

    frames = []
    video = {}
    manifest_url = ""
    if manifest:
        for f in _as_list(manifest.get("frames")):
            f = _as_dict(f)
            rel = str(f.get("path") or "")
            abs_p = settings.WORKSPACE_ROOT / rel
            try:
                abs_p.resolve().relative_to((settings.WORKSPACE_ROOT / FRAME_ROOT).resolve())
                ok = abs_p.is_file()
            except ValueError:
                ok = False
            frames.append({
                "sec": f.get("sec"),
                "path": rel,
                "bytes": f.get("bytes"),
                "exists": ok,
                # 帧按**序号**回传，前端不拼路径（路径逃逸防护在后端）
                "url": (f"/api/runs/{run.id}/n6/frame?index={len(frames)}" if rel else ""),
            })
        src = _as_dict(manifest.get("source"))
        vpath = str(src.get("video") or "")
        if vpath:
            abs_v = settings.WORKSPACE_ROOT / vpath
            try:
                abs_v.resolve().relative_to((settings.WORKSPACE_ROOT / MEDIA_ROOT).resolve())
                vok = abs_v.is_file()
            except ValueError:
                vok = False
            video = {
                "path": vpath,
                "exists": vok,
                "size_bytes": abs_v.stat().st_size if vok else None,
                "url": f"/api/runs/{run.id}/n6/download?kind=video" if vok else "",
            }
        manifest_url = f"/api/runs/{run.id}/n6/download?kind=manifest" if mp else ""

    # 状态判定（口径写在服务端，前端不另算）
    if not aweme_id:
        status = "未选择深挖对象" if n5_ready else "待 N5 候选清单产出"
    elif manifest and frames:
        missing = [f for f in frames if not f["exists"]]
        status = "产物失效（帧与磁盘不一致）" if missing else "已产出"
    elif manifest:
        status = "已产出"
    else:
        status = "已选择 · 待深挖（平台未驱动 N6 执行）"

    return {
        "available": bool(manifest),
        "batch": n5_derive.batch_of(run),
        "candidates_available": n5_ready,
        "selected": sel,
        "aweme_id": aweme_id,
        "status": status,
        "duration_sec": manifest.get("duration_sec"),
        "size_mb": manifest.get("size_mb"),
        "fetched_at": manifest.get("fetched_at"),
        "metrics": _as_dict(manifest.get("metrics")),
        "frames": frames,
        "frame_count": len(frames),
        "frame_times": _as_list(manifest.get("frame_times")),
        "video": video,
        "manifest_url": manifest_url,
        "items": [
            {"key": k, "label": N6_ITEMS[k][0], "desc": N6_ITEMS[k][1]}
            for k in ("video", "frames", "manifest")
        ],
        # 磁盘上其他批次的深挖产物（本 Run 无产物时，用于解释「产物没丢」）
        "other_batch_artifacts": other_batch_artifacts(run) if not manifest else [],
        "readonly": True,
    }


def other_batch_artifacts(run) -> list:
    """磁盘上存在、但**不属于本 Run** 的深挖产物（诊断用，只读）。

    用途（2026-11-24 修复）：本 Run 没选片时，N6 面板原先只能显示「未选择」，
    用户会误以为产物丢了。实际磁盘上可能有**其他批次**的深挖产物——
    给出它们的 aweme_id 与来源批次，既解释清楚「产物没丢，是别的批次的」，
    也把「谁在认领它们」这件事说清楚（避免再发生跨 Run 认领）。
    """
    d = _media_dir(run)
    if not d.is_dir():
        return []
    out = []
    for mp in sorted((p for p in d.glob("*/manifest.json") if p.is_file()),
                     key=lambda p: p.stat().st_mtime, reverse=True):
        m = _as_dict(_read_json(mp))
        aweme_id = str(m.get("aweme_id") or "").strip()
        if not aweme_id:
            continue
        out.append({
            "aweme_id": aweme_id,
            "batch": _manifest_batch(m),
            "fetched_at": m.get("fetched_at") or "",
            "frames": len(_as_list(m.get("frames"))),
        })
    return out


def brief(run) -> dict:
    """Run 列表轮询用的轻量摘要（每 5s × N Run，只读磁盘与 params）。"""
    sel = selected(run)
    aweme_id = sel.get("aweme_id", "")
    mp = _manifest_path(run, aweme_id) if aweme_id else None
    manifest = _as_dict(_read_json(mp) if mp else None)
    frames = len(_as_list(manifest.get("frames")))
    if not aweme_id:
        status = "未选择"
    elif manifest:
        status = "已产出"
    else:
        status = "待深挖"
    return {
        "available": bool(manifest),
        "selected": bool(aweme_id),
        "aweme_id": aweme_id,
        "title": sel.get("title", ""),
        "frames": frames,
        "duration_sec": manifest.get("duration_sec"),
        "status": status,
        "readonly": True,
    }


def frame_file(run, index: int):
    """按序号取帧文件（路径由 manifest 决定，且必须仍在 output/media/frames 下）。"""
    data = discover(run)
    frames = data.get("frames") or []
    if index < 0 or index >= len(frames):
        return None
    rel = frames[index].get("path") or ""
    if not rel:
        return None
    p = settings.WORKSPACE_ROOT / rel
    try:
        p.resolve().relative_to((settings.WORKSPACE_ROOT / FRAME_ROOT).resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


def _rel_to_workspace(p: Path) -> str:
    """绝对路径 → 相对工作区根的 posix 路径（Artifact.path 的统一写法）。"""
    try:
        return p.resolve().relative_to(settings.WORKSPACE_ROOT.resolve()).as_posix()
    except ValueError:
        return ""


def register_artifacts(run, node_task=None) -> dict:
    """把 N6 的三份交付物登记进 `Artifact` 表（建议 D，2026-11-14）。

    登记三行：
      video    —— 深挖视频文件（output/media/{dy}/{aweme_id}/video.mp4）
      manifest —— 抽帧清单（output/media/{dy}/{aweme_id}/manifest.json）
      frames   —— 抽帧目录（output/media/frames，按 file_pattern 圈定本条内容的帧）

    幂等：`artifact_store.register` 的唯一键是 (run, type, path)，
    同一 Run 重复执行 N6 不会新增行（重复注册返回既有记录）。
    「抽帧目录」是多内容共用的物理目录，故在 meta 里存 file_pattern，
    下载时只打包本次深挖这一条内容的帧。

    返回 {registered: [...], skipped: [...], errors: [...]}；不抛异常——
    登记失败不应让一次已经成功的深挖被判为失败。
    """
    from . import artifact_store

    sel = selected(run)
    aweme_id = str(sel.get("aweme_id") or "").strip()
    out = {"registered": [], "skipped": [], "errors": []}
    if not aweme_id:
        out["errors"].append("未选片，无可登记的 N6 产物")
        return out

    media_dir = _media_dir(run) / aweme_id
    video_p = media_dir / "video.mp4"
    manifest_p = media_dir / "manifest.json"
    frames_dir = settings.WORKSPACE_ROOT / FRAME_ROOT
    node = node_task or run.nodes.filter(node_key="N6").first()

    # 本条内容在共享帧目录里的文件名模式（抖音：dy-{aweme_id}-t{秒}.jpg）
    platform_dir = media_dir_name(run)
    file_pattern = f"{platform_dir}-{aweme_id}-t*.jpg"
    frame_files = sorted(frames_dir.glob(file_pattern)) if frames_dir.is_dir() else []
    n_frames = len(frame_files)

    plans = [
        ("video", video_p, {"count_label": "1 个视频", "aweme_id": aweme_id},
         artifact_store.asset_key("n6", "media", platform_dir, aweme_id)),
        ("manifest", manifest_p, {"count_label": f"{n_frames} 帧", "aweme_id": aweme_id},
         artifact_store.asset_key("n6", "manifest", platform_dir, aweme_id)),
        ("frames", frames_dir, {"count_label": f"{n_frames} 帧", "aweme_id": aweme_id,
                                "file_pattern": file_pattern},
         artifact_store.asset_key("n6", "frames", platform_dir, aweme_id)),
    ]
    for type_key, p, meta, akey in plans:
        rel = _rel_to_workspace(p)
        if not rel or not p.exists():
            out["skipped"].append({"type": type_key, "reason": "文件不在磁盘"})
            continue
        try:
            art, _warns = artifact_store.register(
                run, type=type_key, path=rel, node_task=node, asset_key=akey,
                material_class=Artifact.MaterialClass.PUBLIC, meta=meta)
        except Exception as e:  # noqa: BLE001 —— 登记失败不吞掉深挖成果
            out["errors"].append(f"{type_key}: {type(e).__name__}: {e}")
            continue
        out["registered"].append({"type": type_key, "id": art.id, "path": rel})
    return out


def download_file(run, kind: str):
    """按 kind 取可下载文件（video / manifest），路径由 manifest 决定并校验。"""
    if kind == "manifest":
        mp = _manifest_path(run, selected(run).get("aweme_id", ""))
        return mp
    if kind == "video":
        data = discover(run)
        rel = (data.get("video") or {}).get("path") or ""
        if not rel:
            return None
        p = settings.WORKSPACE_ROOT / rel
        try:
            p.resolve().relative_to((settings.WORKSPACE_ROOT / MEDIA_ROOT).resolve())
        except ValueError:
            return None
        return p if p.is_file() else None
    return None
