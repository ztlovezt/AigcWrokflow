"""形式批准率基线（v3 §12.7 / R0 修订包）。

回答一个问题：**历史上的「批准」到底留下了多少「人看过」的痕迹？**

- 复核痕迹覆盖率 = 有 `review_evidence.frames_sampled` 的批准数 / 批准总数；
- 分母为 0（尚无结构化批准记录）时，结论是「**全部历史人工确认均为形式批准**」，
  而不是伪造一个 0% 或 100% 的数字；
- 结果写入 `output/review/approval_baseline_<ts>.json` + `.md`，作为后续所有
  N1–N6 批准的参照系。

用法（Django 内）：
    from .decision_baseline import compute_baseline
    compute_baseline(limit=10)
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings

from .models import Decision

CST = timezone(timedelta(hours=8))


def compute_baseline(limit: int = 10, out_dir: str = "output/review") -> dict:
    """计算并落盘形式批准率基线。"""
    total_all = Decision.objects.count()
    qs = list(Decision.objects.all()[:max(1, limit)])
    total = len(qs)
    with_evidence = sum(1 for d in qs if not d.is_formal_only)
    legacy = sum(1 for d in qs if d.legacy)
    coverage = (with_evidence / total) if total else None

    by_gate = {}
    for d in Decision.objects.all():
        b = by_gate.setdefault(d.gate, {"total": 0, "with_review_evidence": 0})
        b["total"] += 1
        if not d.is_formal_only:
            b["with_review_evidence"] += 1

    if total == 0:
        verdict = "no_records"
        headline = ("无结构化批准记录：当前所有历史人工确认都**没有**留下复核痕迹，"
                    "即全部为形式批准。")
    elif coverage == 0:
        verdict = "all_formal"
        headline = ("抽样的 %d 条批准**全部**没有复核痕迹 → 形式批准率 100%%。"
                    "批准记录目前只能证明「有人点了按钮」，不能证明「有人看过」。" % total)
    elif coverage < 1:
        verdict = "mostly_formal"
        headline = ("抽样的 %d 条批准中 %d 条有复核痕迹，形式批准率 %.0f%%。"
                    % (total, total - with_evidence, (1 - coverage) * 100))
    else:
        verdict = "effective"
        headline = "抽样的 %d 条批准全部带复核痕迹。" % total

    result = {
        "schema": "video/approval-baseline/1",
        "measured_at": datetime.now(CST).isoformat(timespec="seconds"),
        "sampled": total,
        "total_records": total_all,
        "with_review_evidence": with_evidence,
        "formal_only": total - with_evidence,
        "legacy_records": legacy,
        "coverage": coverage,
        "formal_only_rate": (1 - coverage) if coverage is not None else 1.0,
        "by_gate": by_gate,
        "verdict": verdict,
        "headline": headline,
        "note": "复核痕迹覆盖率低 = 批准是形式化的；这是后续所有 N1–N6 批准的参照系。",
    }

    out = Path(settings.WORKSPACE_ROOT) / out_dir
    out.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(CST).strftime("%Y%m%d-%H%M%S")
    jf = out / ("approval_baseline_%s.json" % ts)
    mf = out / ("approval_baseline_%s.md" % ts)
    jf.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    mf.write_text(_render_md(result), encoding="utf-8")
    result["written"] = {"json": str(jf), "md": str(mf)}
    return result


def _render_md(r: dict) -> str:
    lines = [
        "# 形式批准率基线",
        "",
        "> 测量时间：%s（v3 §12.7 / R0 修订包）" % r["measured_at"],
        "",
        "## 结论",
        "",
        "**%s**" % r["headline"],
        "",
        "| 指标 | 值 |",
        "|---|---|",
        "| 抽样批准数 | %d（全库 %d） |" % (r["sampled"], r["total_records"]),
        "| 有复核痕迹 | %d |" % r["with_review_evidence"],
        "| 仅形式批准 | %d |" % r["formal_only"],
        "| 存量标记 legacy | %d |" % r["legacy_records"],
        "| 复核痕迹覆盖率 | %s |" % ("%.0f%%" % (r["coverage"] * 100)
                                     if r["coverage"] is not None else "—（无记录）"),
        "| 形式批准率 | %.0f%% |" % (r["formal_only_rate"] * 100),
        "",
        "## 分闸门",
        "",
        "| 闸门 | 批准数 | 有复核痕迹 |",
        "|---|---|---|",
    ]
    for gate, b in sorted(r["by_gate"].items()):
        lines.append("| %s | %d | %d |" % (gate, b["total"], b["with_review_evidence"]))
    if not r["by_gate"]:
        lines.append("| — | 0 | 0 |")
    lines += [
        "",
        "## 口径",
        "",
        "- 「形式批准」= 缺少 `review_evidence.frames_sampled` 的批准记录；"
        "`legacy=true` 的存量记录同样计入形式批准（不补录、不回填历史）。",
        "- 本基线不修改任何历史数据，只做测量。",
        "",
    ]
    return "\n".join(lines)
