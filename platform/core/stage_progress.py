"""阶段进度聚合（R17：替代前端 STAGE_FACTS 硬编码）。

图 B 欠缺点 1：renderStage() 原来读前端硬编码常量，P1 仍写「待开工」，而业务
实际已跑完 A-1（creator 补采）/ A-2（xhs 首轮）/ A-5（批次报告）——拿它做阶段
验收依据会得出「P1 未开工」的错误结论。

本模块从三个真相源聚合 P0–P6 实况（存在才取、缺失降级，绝不编造数字）：
  ① 台账 CSV + ledger_entry 表（compliance 同款合并口径，约定 2）——scripts 侧
     与平台侧实跑的统一回执；
  ② 对标池 CSV（output/cache/dy/scoring_b_v2.csv）——P0 Gate 的池规模；
  ③ N4.5 批次报告（output/review/*/stats.json）——分析段的业务事实。

口径约定：
  - P0 DONE 需同时满足「对标池 ≥30」与「T1 首轮 search 实跑 ≥30 条」（§5.2.1 双 Gate）；
  - P1 IN_PROGRESS 只要存在任一 creator / xhs 实跑回执或批次报告（开工不等于完工，
    故只标 IN_PROGRESS，不标 DONE——P1 完工口径随 M2 Gate 定义）；
  - P2–P6 无信号源，恒 PENDING「—」，不臆造文案。
前端拿到 source="live" 渲染「数据驱动」；端点异常或后端不可达时前端回退静态
STAGE_FACTS 并标「展示态·文案可能过期」，与 M2 前的口径约定一致。
"""
import csv
import json
from pathlib import Path

from django.conf import settings

from .compliance import _csv_rows, _lead_num, _norm_platform
from .models import LedgerEntry

STAGE_NAMES = {"P0": "准备", "P1": "对标", "P2": "定位", "P3": "起量",
               "P4": "迭代", "P5": "转化", "P6": "收口"}

POOL_CSV = Path("output/cache/dy/scoring_b_v2.csv")  # 对标池评分卡（行数=池规模）
REVIEW_DIR = Path("output/review")                   # N4.5 批次报告目录


def _merged_receipts() -> list[dict]:
    """台账 CSV + 库内 receipt 合并，按 task_id 去重（库内优先，同任务不双计）。

    返回 [{task_id, platform, mode, count}]——scripts 侧与平台侧实跑的统一清单。

    R18 修正两处口径漏洞（原实现与注释相反，且会把草稿算成实跑）：
      ① 去重顺序改为**库内优先**：CSV 只补库里没有的任务（原实现是 CSV 先写入、
         库内 setdefault，实际「CSV 优先」，与注释「库内优先」不符）；
      ② 跳过**未回填条数的草稿行**：CSV 里只登记了 intent 的行（条数为空）不是一次
         实跑，原实现会把它算成第 N 轮、count=0，进而虚增「补采 N 轮」的轮次。
    """
    rows = {}
    for e in LedgerEntry.objects.filter(phase=LedgerEntry.Phase.RECEIPT):
        rows[e.task_id] = {"task_id": e.task_id, "platform": _norm_platform(e.platform),
                           "mode": e.mode, "count": e.count}
    for r in _csv_rows():
        tid = str(r.get("任务ID") or "").strip()
        raw_count = str(r.get("条数") or "").strip()
        if not tid or not raw_count or tid in rows:
            continue
        # R56：**作废行不是一次实跑**（采集从未执行）——不计「业务已实测 N 次」。
        # CSV 里 void 行以「【作废】」开头标记（与 compliance 频次口径同一判据）。
        if str(r.get("备注") or "").strip().startswith("【作废】"):
            continue
        rows[tid] = {"task_id": tid, "platform": _norm_platform(r.get("平台", "")),
                     "mode": r.get("采集模式", ""), "count": _lead_num(raw_count, int)}
    return list(rows.values())


def _pool_size() -> int | None:
    """对标池规模（scoring_b_v2.csv 数据行数）；文件缺失返回 None（不编造）。"""
    p = settings.WORKSPACE_ROOT / POOL_CSV
    if not p.exists():
        return None
    with p.open(encoding="utf-8-sig") as f:
        return sum(1 for _ in csv.DictReader(f))


def _sum(receipts: list[dict], **match) -> int:
    return sum(r["count"] for r in receipts
               if all(r.get(k) == v for k, v in match.items()))


def _review_batches() -> list[dict]:
    """output/review 下的批次报告清单（读 stats.json 摘要，缺失字段降级）。"""
    base = settings.WORKSPACE_ROOT / REVIEW_DIR
    if not base.exists():
        return []
    out = []
    for d in sorted(base.iterdir()):
        stats_p = d / "stats.json"
        if not d.is_dir() or not stats_p.exists():
            continue
        try:
            stats = json.loads(stats_p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        batch = {"batch": d.name, "n_contents": stats.get("n_contents"),
                 "n_comments": stats.get("n_comments"),
                 "hit_count": stats.get("hit_count"),
                 "potential_count": stats.get("potential_count")}
        meta_p = d / "findings.json"
        if meta_p.exists():
            try:
                doc = json.loads(meta_p.read_text(encoding="utf-8"))
                meta = doc.get("meta") or {}
                batch["generated_at"] = meta.get("generated_at", "")
                batch["mode"] = meta.get("mode", "")
                batch["model"] = meta.get("model", "")
                # 真实结构（analyzer 两段式）：结论在 stage2.findings，证据回查在 validation
                stage2 = doc.get("stage2") or {}
                batch["headline"] = stage2.get("headline", "")
                # 结论条数走共享函数（v1/v2 双口径）：v2.0 单次调用把正式结论写在
                # 顶层 findings，stage2.findings 为空——旧实现只读后者，v2 批次
                # 一律显示「0 条结论」（2026-11-24 Run #91 实测）。
                from .analyzer_runner import count_findings
                batch["findings_count"] = count_findings(doc)
                validation = doc.get("validation") or {}
                if validation:
                    batch["evidence_verified"] = validation.get("verified")
                # 分组锁定徽标（最终方案 v1.0 §2）：列表行显示「已锁定／待确认分组」
                batch["groups_locked"] = bool((meta.get("groups_lock") or {}).get("locked"))
                if batch["groups_locked"]:
                    lock = meta.get("groups_lock") or {}
                    batch["groups_locked_at"] = lock.get("locked_at", "")
                    batch["groups_locked_by"] = lock.get("operator", "")
            except (ValueError, OSError, TypeError):
                pass
        # M2 B-3：决议状态（列表徽标直出，前端不必再兜底查一次 decisions）
        try:
            from .models import Decision
            d = Decision.objects.filter(gate=Decision.Gate.N45,
                                        batch=d.name).first()
            if d is not None:
                from .review_decision import DECISION_STATUS
                batch["decision_status"] = DECISION_STATUS.get(d.verdict, "none")
                batch["decided_at"] = d.at.isoformat() if d.at else ""
                batch["decision_verdict"] = d.verdict
            else:
                batch["decision_status"] = "none"
                batch["decided_at"] = ""
        except Exception:  # noqa: BLE001 —— 列表不得因决议查询失败而整体不可用
            batch.setdefault("decision_status", "none")
            batch.setdefault("decided_at", "")
        out.append(batch)
    # 生成时间倒序（缺失时退回批次名倒序）——「最新」指向最近一次分析而非名字序
    return sorted(out, key=lambda b: (b.get("generated_at") or "", b["batch"]), reverse=True)


def aggregate() -> dict:
    """聚合 P0–P6 实况。返回 {source: "live", generated_at, stages: [...]}。

    每个 stage：{stage, name, status(DONE/IN_PROGRESS/PENDING), fact}。
    """
    from django.utils import timezone
    receipts = _merged_receipts()
    pool = _pool_size()
    batches = _review_batches()

    t1 = _sum(receipts, platform="douyin", mode="search")
    creator = _sum(receipts, platform="douyin", mode="creator")
    xhs = _sum(receipts, platform="xhs")
    n_creator_runs = sum(1 for r in receipts
                         if r["platform"] == "douyin" and r["mode"] == "creator")

    # P0：双 Gate（对标池 ≥30 且 T1 search 累计 ≥30 条；fact 用「累计」不用「首轮」——
    # 累计口径含冒烟与补跑，叫「首轮」会夸大）
    pool_ok = pool is not None and pool >= 30
    p0_done = pool_ok and t1 >= 30
    p0_fact = " · ".join(x for x in [
        f"对标池 {pool}/30 ✅" if pool_ok else (f"对标池 {pool}/30" if pool is not None else "对标池未落盘"),
        f"T1 search 累计 {t1} 条 ✅" if t1 >= 30 else (f"T1 search 累计 {t1} 条" if t1 else "T1 未跑"),
    ])

    # P1：任一 creator / xhs 实跑或批次报告即「已开工」（IN_PROGRESS，不提前判 DONE）
    p1_signals = []
    if creator:
        p1_signals.append(f"A-1 creator 补采 {n_creator_runs} 轮/{creator} 作品 ✅")
    if xhs:
        p1_signals.append(f"A-2 xhs 首轮 {xhs} 条 ✅")
    if batches:
        latest = batches[0]
        p1_signals.append(f"A-5 批次报告 {len(batches)} 份（最新 {latest['batch']}，"
                          f"{latest.get('n_contents') or '?'} 条）"
                          + (f"· 结论 {latest.get('findings_count')} 条" if latest.get("findings_count") else ""))
    p1_started = bool(p1_signals)

    stages = [
        {"stage": "P0", "name": STAGE_NAMES["P0"],
         "status": "DONE" if p0_done else ("IN_PROGRESS" if pool is not None or t1 else "PENDING"),
         "fact": p0_fact or "—"},
        {"stage": "P1", "name": STAGE_NAMES["P1"],
         "status": "IN_PROGRESS" if p1_started else "PENDING",
         "fact": " · ".join(p1_signals) if p1_signals else "—"},
    ]
    stages += [{"stage": s, "name": STAGE_NAMES[s], "status": "PENDING", "fact": "—"}
               for s in ("P2", "P3", "P4", "P5", "P6")]
    return {"source": "live", "generated_at": timezone.now().isoformat(), "stages": stages}
