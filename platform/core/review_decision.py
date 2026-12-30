"""N4.5 三档决议写回 · M2 B-2′/B-3。

**不新建 `review_decision` 表**——复用 P0 已建的通用 `core_decision`：
`gate="N4.5"` + `target_type="analysis"` + `batch` + `per_finding_decisions`。

**契约（Lead 已定，agent 按此实现）**：
- `current_report_hash(batch)`：读 `output/review/<batch>/findings.json` 并算
  **全文件流式 SHA256**；报告不存在 → `report_missing`；
- `write_decision(batch, *, verdict, reason, operator, review_evidence,
  per_finding_decisions, force)`：
  ① `target_hash` 必须等于当前报告哈希，否则 `report_changed`（409）；
  ② `partial` 必须给 `per_finding_decisions`；
  ③ `reject` 必须给 `reason`；
  ④ 同批次已有决议时，不覆盖：需 `force` 或带 `supersedes_hash`；
  ⑤ 写回后返回落库的 Decision 序列化数据；
- `decision_of(batch)`：读该批次已写回的决议（无则 None）；
- 状态与原因码分离（平台既有惯例）：错误一律返回
  `(reason_code, message)`，由视图层转 409/400/404。

**实现说明（本 agent 补充，不改变上面 5 条契约）**：
- `target_hash` 由**客户端回传**（= 用户实际审阅的那一版报告哈希），与当前报告
  哈希不一致即 `report_changed`（409）——这是「旧版本不可批准」的真正闸门；
  客户端不回传时，服务端以写回瞬间的报告哈希绑定（仍然绑定到具体版本）。
- `write_decision` 额外接受 `supersedes_hash`（契约 ④ 提到但未列进签名），
  指向旧记录（其 `target_hash` / 记录 id / `decision:<id>` 均可）。
- 逐论点决议 `per_finding_decisions` 结构：`{finding_id: {verdict, reason}}`，
  `verdict ∈ {approve, reject}`；`reject` 必须带原因。
- `review_evidence`（复核痕迹）：客户端自带则以其为准；未自带时由本层按
  **实际审阅的报告产物**补齐（`frames_sampled` = 本次绑定的 findings.json
  哈希 + 逐论点覆盖范围）——N4.5 没有视频帧可抽，留痕以「审阅了哪一版产物、
  逐论点判了什么」为准，否则任何 N4.5 决议都会被基线判为「形式批准」。
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings

from .models import Decision

REVIEW_DIR = Path("output") / "review"

# 批次名安全字符：中文/字母/数字/-/_/. —— 其余（路径分隔符等）替换为 -
_BAD_BATCH_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff._-]+")

# 逐论点可取的裁决（partial 时被否的论点标 rejected）
PER_FINDING_VERDICTS = ("approve", "reject")

# 决议 → 列表徽标状态（前端只呈现，不自判）
DECISION_STATUS = {
    Decision.Verdict.APPROVE: "approved",
    Decision.Verdict.PARTIAL: "partial",
    Decision.Verdict.REVISE: "revised",
    Decision.Verdict.REJECT: "rejected",
}

CST = timezone(timedelta(hours=8))


class ReviewDecisionError(Exception):
    """决议写回失败（带原因码）。"""

    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _safe_batch(batch: str) -> str:
    """批次名校验：**非法直接拒绝**，不做有损改写。

    红队 M4：原实现把非法字符替换成 "-" 再 strip——`'a/b'` 与 `'a-b'` 归一成
    同一个名字（跨批次决议泄漏），`'../../etc'` 归一成 `'etc'`。
    批次名是**标识**，不是可以随意改写的字符串。
    """
    raw = str(batch or "")
    if not raw or raw in (".", ".."):
        raise ReviewDecisionError("bad_batch", "批次名非法：%r" % (batch or ""), status=400)
    if "/" in raw or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise ReviewDecisionError("bad_batch",
                                  "批次名含非法字符（不得含路径分隔符）: %r" % raw, status=400)
    return raw


def report_path(batch: str) -> Path:
    return Path(settings.WORKSPACE_ROOT) / REVIEW_DIR / _safe_batch(batch) / "findings.json"


def current_report_hash(batch: str) -> str:
    """当前批次报告的内容哈希（全文件流式 SHA256）。"""
    p = report_path(batch)
    if not p.is_file():
        raise ReviewDecisionError("report_missing",
                                  "批次报告不存在或已失效：%s" % batch, status=404)
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def decision_of(batch: str) -> Decision | None:
    """该批次**最新一条**已写回的 N4.5 决议（无则 None）。"""
    safe = _safe_batch(batch)
    return Decision.objects.filter(gate=Decision.Gate.N45, batch=safe).first()


def decision_stale(d: Decision | None) -> bool:
    """红队 M9：报告被重跑后，旧决议的 target_hash 与当前报告已不一致 → 判定为**陈旧**。

    写回路径有 `report_changed` 闸门，但**读回路径没有**——不判陈旧的话，
    列表徽标与详情弹层会继续显示「已通过」，而人看到的其实是新报告。
    """
    if d is None:
        return False
    try:
        current = current_report_hash(d.batch)
    except ReviewDecisionError:
        return True
    return current != d.target_hash


def _normalize_per_finding(raw) -> dict:
    """逐论点决议归一化：{finding_id: {verdict, reason}}（去掉空字段）。

    两种入参都认（平台方案 §2.1 用字典、§3.1 写的是数组）：
      - 字典：`{"f1": {"verdict": "reject", "reason": "..."}}`
      - 数组：`[{"finding_id": "f1", "verdict": "reject", "reason": "..."}]`
    """
    if raw in (None, "", [], {}):
        return {}
    if isinstance(raw, list):
        items = {}
        for i, it in enumerate(raw):
            if not isinstance(it, dict):
                raise ReviewDecisionError("per_finding_invalid",
                                          "逐论点决议格式非法：第 %d 项" % (i + 1), status=400)
            fid = it.get("finding_id") or it.get("id") or ("f%d" % (i + 1))
            items[str(fid)] = it
        raw = items
    if not isinstance(raw, dict):
        raise ReviewDecisionError("per_finding_invalid",
                                  "逐论点决议必须是 {finding_id: {verdict, reason}}", status=400)
    out: dict = {}
    for fid, item in raw.items():
        if not isinstance(item, dict):
            raise ReviewDecisionError("per_finding_invalid",
                                      "逐论点决议格式非法：%s" % fid, status=400)
        v = str(item.get("verdict") or "").strip()
        if v not in PER_FINDING_VERDICTS:
            raise ReviewDecisionError("per_finding_verdict_invalid",
                                      "逐论点裁决只能是 approve/reject：%s" % fid,
                                      status=400)
        reason = str(item.get("reason") or "").strip()
        if v == "reject" and not reason:
            raise ReviewDecisionError("per_finding_reason_required",
                                      "否决论点必须填写原因：%s" % fid, status=400)
        entry = {"verdict": v}
        if reason:
            entry["reason"] = reason
        title = str(item.get("title") or "").strip()
        if title:
            entry["title"] = title
        out[str(fid)] = entry
    return out


def _build_review_evidence(batch: str, report_hash: str,
                            per_finding: dict, provided: dict | None) -> dict:
    """复核痕迹：客户端自带优先，缺项由本层按**实际审阅的产物**补齐。

    红队 H4：**不得把 findings.json 的哈希塞进 `frames_sampled` 冒充「抽帧」**——
    N4.5 没有视频帧可抽，而本项目的形式批准率基线正是靠 `frames_sampled` 识别
    「真看过 vs 只点了按钮」。伪造 frames_sampled 会让基线永久显示覆盖率 100%，
    指标被结构性掏空。

    现在 N4.5 的痕迹用**它真实有的东西**表达：
      · `artifacts`：审阅了哪些产物（findings.json 的哈希）；
      · `reviewed_findings`：逐论点覆盖了哪些结论；
    `frames_sampled` 保持为空——它只属于视频链（N1–N6）那类真能抽帧的闸门。
    """
    ev = dict(provided or {})
    ev.pop("frames_sampled", None)   # N4.5 无视频帧，不冒充
    ev.setdefault("artifacts", {"findings.json": report_hash})
    ev.setdefault("reviewed_findings", sorted(per_finding.keys()))
    ev.setdefault("source", "n45_batch_decision")
    ev.setdefault("reviewed_at", datetime.now(CST).isoformat(timespec="seconds"))
    return ev


def _supersedes_ok(prev: Decision, supersedes_hash: str) -> bool:
    """`supersedes_hash` 是否确实指向旧记录。"""
    s = (supersedes_hash or "").strip()
    if not s:
        return False
    return s in (prev.target_hash, str(prev.pk), "decision:%d" % prev.pk)


def write_decision(batch: str, *, verdict: str, reason: str = "",
                   operator: str = "本人", review_evidence: dict | None = None,
                   per_finding_decisions: dict | None = None,
                   force: bool = False, target_hash: str = "",
                   supersedes_hash: str = "") -> Decision:
    """写回三档决议。规则见模块 docstring。

    **Lead 裁决（2026-11-22）**：
    - `target_hash` **不强制必填**，但**回传值必须等于当前报告哈希**，否则
      `report_changed`（409）——「旧版本不可批准」的闸门由这条检查完整覆盖；
      客户端（前端）读回报告时即拿到 `current_report_hash` 并在提交时回传；
    - 额外两条规则**保留**：`per_finding_reason_required`（逐论点否决必填原因，
      见《M2 执行计划》§3.1）与 `partial_reason_required`（partial 需至少否决一条
      或写说明）——两者都符合「阻断与判定由后端给、前端只呈现」的纪律。
    """
    safe = _safe_batch(batch)
    verdict = str(verdict or "").strip()
    if verdict not in (Decision.Verdict.APPROVE, Decision.Verdict.PARTIAL,
                       Decision.Verdict.REVISE, Decision.Verdict.REJECT):
        raise ReviewDecisionError("verdict_invalid",
                                  "verdict 必须是 approve/partial/revise/reject",
                                  status=400)
    reason = str(reason or "").strip()

    # ① 报告版本闸门：客户端回传的哈希必须等于当前报告哈希
    #    Lead 裁决（2026-11-22，复核后修订）：**不强制必填**——强制必填并不增加防护：
    #    省略即绑定当前版本，而能绕过的客户端同样可以直接传当前哈希；真正的闸门是
    #    「回传值 ≠ 当前值 → 409」，这条已由本检查完整覆盖。客户端（前端）确实回传，
    #    故陈旧版本必被拦下。
    current_hash = current_report_hash(safe)
    expected = str(target_hash or "").strip()
    if expected and expected != current_hash:
        raise ReviewDecisionError("report_changed",
                                  "报告已变更（当前哈希 %s ≠ 审阅版本 %s），请重新审阅后再裁决"
                                  % (current_hash[:12], expected[:12]), status=409)

    per_finding = _normalize_per_finding(per_finding_decisions)

    # ② partial 必须给逐论点决议
    if verdict == Decision.Verdict.PARTIAL and not per_finding:
        raise ReviewDecisionError("per_finding_required",
                                  "部分通过必须给出逐论点决议", status=400)
    # ③ reject 必须给原因
    if verdict == Decision.Verdict.REJECT and not reason:
        raise ReviewDecisionError("reason_required", "驳回必须填写原因", status=400)
    # 部分通过：要么至少否掉一条论点，要么写清说明
    if verdict == Decision.Verdict.PARTIAL and not reason:
        rejected = any(v.get("verdict") == "reject" for v in per_finding.values())
        if not rejected:
            raise ReviewDecisionError("partial_reason_required",
                                      "部分通过需至少否决一条论点，或填写说明", status=400)

    # ④ 同批次已有决议时不覆盖：需 force 或 supersedes 指向旧记录
    prev = decision_of(safe)
    if prev is not None and not force and not _supersedes_ok(prev, supersedes_hash):
        raise ReviewDecisionError("already_decided",
                                  "该批次已有决议（#%s）；需显式 force 或用 supersedes 指向旧记录"
                                  % prev.pk, status=409)

    evidence = _build_review_evidence(safe, current_hash, per_finding, review_evidence)

    return Decision.objects.create(
        gate=Decision.Gate.N45,
        target_type=Decision.TargetType.ANALYSIS,
        target_id=safe,
        target_hash=current_hash,
        verdict=verdict,
        reason=reason,
        operator=str(operator or "本人"),
        batch=safe,
        review_evidence=evidence,
        per_finding_decisions=per_finding,
        supersedes_hash=(prev.target_hash if prev else ""),
    )


def decision_payload(d: Decision) -> dict:
    """决议的对外形态（含 batch / 逐论点决议 / 徽标状态）。

    `core.serializers.DecisionSerializer` 是 P0 的通用批准序列化器（不含 N4.5
    专有的 batch / per_finding_decisions），本层在其之上补两个字段，
    **不改** P0 的序列化器（避免影响 N1–N6 链路的既有行为）。
    """
    from .serializers import DecisionSerializer
    data = dict(DecisionSerializer(d).data)
    data.update({
        "batch": d.batch,
        "per_finding_decisions": d.per_finding_decisions or {},
        "decision_status": DECISION_STATUS.get(d.verdict, "none"),
        "decided_at": d.at.isoformat() if d.at else "",
    })
    return data
