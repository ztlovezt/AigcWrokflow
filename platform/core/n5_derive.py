"""N5「派生指标与候选清单」——脚本侧交付物的**只读**出口。

背景（R26 / 阶段 1）：`scripts/05_reporting/_derive_t1_v2.py` 已在
`output/review/<batch>/` 下产出三份交付物（派生表 / 候选表 / 汇总 JSON），
但平台侧既没有 DeriveAdapter，也没有任何可读端点。本模块只负责把它们
**按 Run 维度只读地呈现出来**，不替代阶段 1 的联调动作。

硬约束：
  - **只读**：不注册 Artifact、不改 NodeTask 状态、不推进流程、不写任何文件；
  - **不重算**：集合级指标 / 候选状态分布 / 审计 / 校验一律读汇总 JSON，
    前端与后端都不另算结论（沿用 N4.5「后端给值 → 前端呈现」纪律）；
  - **同源**：批次目录名与 N4.5 报告共用 `analyzer_runner.batch_name(run)`，
    即 `Run.params.task_id` 净化后的值，保证「分析 ↔ 派生」不会串批次；
  - **白名单**：只认三份已知文件名，任意路径 / 批次名逃逸一律拒绝。
"""
import csv
import json
from pathlib import Path

from django.conf import settings

from . import analyzer_runner

REVIEW_DIR = Path("output") / "review"

# key -> (文件名模板, 中文名, 说明, 产物类型)
# 与 node_labels.ARTIFACT_TYPES 的中文名一致，避免出现第二套口径。
N5_FILES = {
    "derived": (
        "{batch}_n5_derived.csv", "派生指标表",
        "逐条作品的 21 列派生指标：爆款倍数、互动构成比、状态标记、分组归属等（N5 产出）。",
        "derived",
    ),
    "candidates": (
        "{batch}_n5_candidates.csv", "候选清单",
        "按派生指标排序的可深挖条目，每条带状态标记、入选依据与分组归属（N5 产出，供 N6 人工选片）。",
        "candidates",
    ),
    "summary": (
        "{batch}_n5_derived_summary.json", "派生汇总口径",
        "口径说明、审计三段式、集合级指标、时间窗、候选状态分布与校验（N5 产出的唯一数值真相源）。",
        "derived_summary",
    ),
}
FILE_ORDER = ("derived", "candidates", "summary")


def batch_of(run) -> str:
    """批次名与 N4.5 报告同源；非法批次名回落空串（不抛异常给列表轮询）。"""
    try:
        return analyzer_runner.batch_name(run)
    except analyzer_runner.ReportError:
        return ""


def _review_root():
    return (settings.WORKSPACE_ROOT / REVIEW_DIR).resolve()


def _batch_dir(run):
    batch = batch_of(run)
    if not batch:
        return None
    root = _review_root()
    d = (root / batch).resolve()
    try:
        d.relative_to(root)
    except ValueError:
        return None
    return d


def file_path(run, key: str):
    """白名单 + 路径逃逸校验：只返回三份已知文件中真实存在的那一份。"""
    spec = N5_FILES.get(key)
    d = _batch_dir(run)
    if spec is None or d is None:
        return None
    root = _review_root()
    p = (d / spec[0].format(batch=batch_of(run))).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        return None
    return p if p.is_file() else None


def derived_path(run):
    """本 Run 的 N5 派生表路径（<批次>_n5_derived.csv）。

    N6 执行时把它作为 `fetch_video.py --derived` 的入参：
    那是深挖的**闸门**（id 必须在本批派生表里）与**指标来源**
    （manifest.metrics 的字段来自这张表）。
    """
    return file_path(run, "derived")


def _read_summary(run) -> dict:
    p = file_path(run, "summary")
    if not p:
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return {}


def _csv_rows(path):
    """CSV → (行对象数组, 列名)。BOM 用 utf-8-sig；不解析数字、不换算口径。"""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = [dict(r) for r in reader]
        return rows, list(reader.fieldnames or [])


def brief(run) -> dict:
    """Run 列表轮询用的轻量摘要（每 5s × 50 Run，只读汇总 JSON + 文件存在性）。

    available 要求三份产物齐全且汇总可解析——缺一份就不给「已产出」假象。
    """
    found = [k for k in FILE_ORDER if file_path(run, k)]
    summary = _read_summary(run) if len(found) == len(FILE_ORDER) else {}
    metrics = summary.get("集合级指标") or {}
    cand = summary.get("候选清单") or {}
    return {
        "available": bool(summary) and len(found) == len(FILE_ORDER),
        "batch": batch_of(run),
        "files": len(found),
        "sample_count": metrics.get("样本数"),
        "candidate_count": cand.get("候选条数"),
        "hit_count": metrics.get("爆款条数"),
        "readonly": True,
    }


def discover(run) -> dict:
    """N5 交付物全量（弹层数据源）：三份文件 + 汇总各段 + 候选清单原始行。"""
    batch = batch_of(run)
    found = [k for k in FILE_ORDER if file_path(run, k)]
    summary = _read_summary(run)
    files = []
    for k in FILE_ORDER:
        spec = N5_FILES[k]
        p = file_path(run, k)
        item = {
            "key": k,
            "label": spec[1],
            "desc": spec[2],
            "type": spec[3],
            "filename": spec[0].format(batch=batch),
            "exists": bool(p),
            "size_bytes": p.stat().st_size if p else None,
            "rows": None,
            "columns": [],
            "download_url": f"/api/runs/{run.id}/n5/derive-download?file={k}" if p else "",
            "rows_url": f"/api/runs/{run.id}/n5/derive-rows?file={k}" if p and k != "summary" else "",
        }
        if p and k != "summary":
            try:
                rows, columns = _csv_rows(p)
                item["rows"] = len(rows)
                item["columns"] = columns
            except (OSError, UnicodeError, csv.Error):
                item["rows"] = None
        files.append(item)

    candidates, candidate_columns = [], []
    p = file_path(run, "candidates")
    if p:
        try:
            candidates, candidate_columns = _csv_rows(p)
        except (OSError, UnicodeError, csv.Error):
            candidates, candidate_columns = [], []

    ready = bool(summary) and len(found) == len(FILE_ORDER)
    return {
        "available": ready,
        "batch": batch,
        "reason_code": "" if ready else "n5_missing",
        "reason_text": "" if ready else "未找到完整的 N5 派生交付物（需先完成 N4.5 分析并运行派生脚本）",
        "readonly": True,
        "files": files,
        "summary": summary,
        # 结构化分段：前端直接渲染，不自行从 summary 里挑字段、更不重算
        "scope": summary.get("口径说明") or {},
        "audit": summary.get("审计") or {},
        "metrics": summary.get("集合级指标") or {},
        "time_window": summary.get("时间窗") or {},
        "candidate_stats": summary.get("候选清单") or {},
        "checks": summary.get("校验") or {},
        "candidates": candidates,
        "candidate_columns": candidate_columns,
        "download_url_prefix": f"/api/runs/{run.id}/n5/derive-download?file=",
    }


def rows(run, key: str, offset: int = 0, limit: int = 50, q: str = "") -> dict:
    """CSV 行级只读预览（分页 + 关键字筛选），与 artifact_rows 同款语义。

    关键字匹配整行文本（CSV 各列拼接），只在后端做；前端不下载整文件。
    """
    empty = {
        "run_id": run.id, "file": key, "total": 0, "matched": 0,
        "offset": offset, "limit": limit, "columns": [], "rows": [],
        "readonly": True, "reason_code": "bad_file",
    }
    if key not in ("derived", "candidates"):
        return empty
    p = file_path(run, key)
    if not p:
        empty["reason_code"] = "n5_missing"
        return empty
    try:
        all_rows, columns = _csv_rows(p)
    except (OSError, UnicodeError, csv.Error):
        empty["reason_code"] = "bad_csv"
        return empty
    total = len(all_rows)
    matched, out = 0, []
    for row in all_rows:
        line = " ".join(str(v) for v in row.values() if v is not None)
        if q and q not in line:
            continue
        matched += 1
        if matched <= offset or len(out) >= limit:
            continue
        out.append(row)
    return {
        "run_id": run.id, "file": key, "total": total, "matched": matched,
        "offset": offset, "limit": limit, "columns": columns, "rows": out,
        "readonly": True, "reason_code": "",
    }
