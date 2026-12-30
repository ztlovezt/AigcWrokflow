"""analyzer-runner：N4.5「人工确认 + LLM 分析」的服务端执行器（R25）。

既有能力：`scripts/06_analyzer/analyzer.py` 已是完整六段链路
    两份 jsonl → 统计 → 两段式分析 → 报告 → 证据回查 → 待确认（三按钮）
但平台此前**只读不跑**——`stage_progress._review_batches()` 只扫已落盘报告，
页面上没有任何「发起分析」的入口。本模块补上「谁来执行」这一环：

    点击「产物分析」
      → POST /api/runs/{id}/analyze
        → 取该 Run 的 contents / comments 两个附件
        → 后台线程跑 analyzer.py（--mode llm，失败按既有 auto 语义降级规则版）
        → 产物落 output/review/<批次>/{review_request.md, findings.json, stats.json}
      → 前端轮询 /api/runs/{id}/analyze-status
      → 完成后弹窗提示 + 报告下载链接

与既有逻辑的关系：
- **不改分析逻辑**：完全复用 analyzer.py 的六段链路，平台只负责「取文件 + 起进程 + 报进度」；
- **不改产物格式**：仍是 review_request.md + findings.json + stats.json，
  `_review_batches()` 无需改动即可在新批次上工作（页面下方「N4.5 批次报告」自动收录）。
"""
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from django.conf import settings

from .models import Artifact, Run

REVIEW_DIR = Path("output") / "review"
ANALYZER_REL = Path("scripts") / "06_analyzer" / "analyzer.py"

# 批次名安全字符：中文/字母/数字/-/_/. —— 其余（路径分隔符等）替换为 -
_BAD_BATCH_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff._-]+")


class ReportError(Exception):
    """批次产物不可锁定/不可解锁时的真实原因（视图层转 409）。"""

    def __init__(self, reason_code: str, text: str):
        super().__init__(text)
        self.reason_code = reason_code
        self.text = text


def _safe_batch(batch: str) -> str:
    b = _BAD_BATCH_CHARS.sub("-", str(batch or "")).strip("-._")
    if not b or b in (".", "..") or "/" in b or "\\" in b:
        raise ReportError("bad_batch", "批次名非法")
    return b

# 内存中的执行态（单进程 runserver 足够；重启后前端读落盘结果即可）
_RUNNERS: dict = {}


def batch_name(run: Run) -> str:
    """批次目录名：优先用用户自己写的 task_id，回落 Run#<id>。

    与既有批次命名保持一致（T1-W1-00 / P1-batch-1104 都是任务号），
    这样「N4.5 批次报告」列表里一眼能对上到底跑的是哪次采集。
    """
    tid = str((run.params or {}).get("task_id") or "").strip()
    if not tid:
        return f"Run{run.id}"
    safe = _BAD_BATCH_CHARS.sub("-", tid).strip("-._")
    return safe[:60] or f"Run{run.id}"


def pick_inputs(run: Run) -> tuple:
    """取本次 Run 的两份输入 jsonl（contents / comments）。

    按 Artifact.type 精确匹配——analyzer 的两段式分析正是吃这两份：
      contents → 视频内容表（标题/点赞/收藏/评论数/发布时间）
      comments → 评论数据表（评论原文/点赞/所属视频）
    优先取文件仍在磁盘上的最新一条（同路径多 Run 共享时也能落到真实文件）。
    """
    found = {}
    for a in Artifact.objects.filter(run=run).order_by("-id"):
        if a.type in ("contents", "comments") and a.type not in found:
            p = settings.WORKSPACE_ROOT / a.path
            if p.is_file():
                found[a.type] = a
    return found.get("contents"), found.get("comments")


def status(run_id: int) -> dict:
    """分析进度（前端轮询）。未发起过时返回 running=False + phase=idle。"""
    r = _RUNNERS.get(run_id)
    if not r:
        return {"running": False, "phase": "idle", "batch": "",
                "report_url": "", "findings_count": None, "validation": None,
                "error": "", "mode": "", "progress_stage": "", "progress_text": ""}
    if r.get("done"):
        return r["result"]
    return {"running": True, "phase": r.get("phase", "running"),
            "batch": r.get("batch", ""), "report_url": "", "findings_count": None,
            "validation": None, "error": "", "mode": r.get("mode", ""),
            "progress_stage": r.get("progress_stage", ""),
            "progress_text": r.get("progress_text", ""),
            "elapsed_sec": int(time.time() - r.get("started_at", time.time()))}


def count_findings(doc: dict) -> int:
    """取一份 findings.json 的**正式结论条数**（v1/v2 双口径兼容）。

    **这是「结论条数」的唯一真相源**（2026-11-24 修，Run #91 排查）：
      - v1 两段式：结论在 ``stage2.findings``；
      - v2.0 单次长上下文调用：正式结论写在**顶层** ``findings``，
        ``stage2.findings`` 为空（那是 v1 的遗留位）。

    旧代码在两个地方各写一次 ``len(stage2["findings"])``，于是 v2 批次
    一律显示「0 条结论」——分析明明产出了 6 条，列表与弹窗都报 0，
    用户以为分析失败。改为两处共用本函数，杜绝第三处漏改。
    """
    if not isinstance(doc, dict):
        return 0
    top = doc.get("findings") or []
    stage2 = doc.get("stage2") or {}
    stage = stage2.get("findings") or [] if isinstance(stage2, dict) else []
    return len(top or stage)


def _read_result(batch: str, mode: str, elapsed: int, rc: int) -> dict:
    """从落盘产物读出「弹窗要展示的摘要」——结论条数 / 证据回查 / 报告链接。"""
    out = settings.WORKSPACE_ROOT / REVIEW_DIR / batch
    findings_p = out / "findings.json"
    res = {"running": False, "phase": "done" if rc == 0 else "failed",
           "batch": batch, "mode": mode, "elapsed_sec": elapsed,
           "report_url": f"/api/review/reports/{batch}/download",
           "findings_count": None, "validation": None, "headline": "",
           "error": "" if rc == 0 else f"分析进程退出码 {rc}"}
    if findings_p.is_file():
        try:
            doc = json.loads(findings_p.read_text(encoding="utf-8"))
            meta = doc.get("meta") or {}
            stage2 = doc.get("stage2") or {}
            res["mode"] = meta.get("mode") or mode
            res["model"] = meta.get("model") or ""
            res["fallback_reason"] = meta.get("fallback_reason") or ""
            res["headline"] = stage2.get("headline") or ""
            # 结论条数走共享函数（v1/v2 双口径），不再只读 stage2.findings
            res["findings_count"] = count_findings(doc)
            res["validation"] = doc.get("validation") or None
            res["groups_locked"] = bool((meta.get("groups_lock") or {}).get("locked"))
            res["groups_source"] = meta.get("groups_source") or ""
            if rc == 0:
                res["phase"] = "done"
        except (ValueError, OSError):
            if rc == 0:
                res["error"] = "产物 findings.json 解析失败"
                res["phase"] = "failed"
    elif rc == 0:
        res["error"] = "未生成 findings.json"
        res["phase"] = "failed"
    return res


# ---------------------------------------------------------------- 分组锁定（最终方案 v1.0 §2）


def _input_hash(contents: Artifact, comments: Artifact) -> str:
    """输入快照哈希：两份附件文件**字节**的 sha256（锁定复用的匹配键）。

    只哈希字节、不含路径字符串——路径表示（相对/绝对）在不同批次间可能不同，
    字节才是输入身份（find_locked_groups 与 lock_groups 必须同口径）。
    """
    h = hashlib.sha256()
    for a in (contents, comments):
        h.update((settings.WORKSPACE_ROOT / a.path).read_bytes())
    return h.hexdigest()


def _groups_fingerprint(groups: list) -> str:
    """分组指纹：排序后的 aweme_id→组 映射的 sha256（锁定身份的数学表达）。"""
    items = sorted((str(m), str(g.get("id") or g.get("name")))
                   for g in groups for m in (g.get("members") or []))
    return hashlib.sha256(json.dumps(items, ensure_ascii=False).encode("utf-8")).hexdigest()


def _read_findings(batch: str) -> dict:
    p = settings.WORKSPACE_ROOT / REVIEW_DIR / _safe_batch(batch) / "findings.json"
    if not p.is_file():
        raise ReportError("report_missing", "报告不存在或已失效")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raise ReportError("report_corrupt", "findings.json 结构损坏")


def report_summary(batch: str) -> dict:
    """N4.5 报告摘要（只读）——「产物分析」入口的**冻结判据**。

    判定「这个 Run 的 N4.5 分析已经完成、报告已产出」：
      ① findings.json 存在且可解析（有 meta.generated_at）；
      ② 三份报告产物（review_request.md / findings.json / stats.json）齐全。
    依据它，前端把「产物分析」按钮在报告已产出时冻结（禁用 + 给出原因），
    重跑需走节点详情里的显式入口，避免误触发覆盖既有报告（§任务一）。
    """
    out = {"available": False, "batch": batch or "", "generated_at": "",
           "mode": "", "findings_count": 0, "files": [],
           "reason": "尚未产出 N4.5 报告"}
    if not batch:
        return out
    d = settings.WORKSPACE_ROOT / REVIEW_DIR / _safe_batch(batch)
    fp = d / "findings.json"
    if not fp.is_file():
        return out
    try:
        doc = json.loads(fp.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        out["reason"] = "findings.json 已损坏（需重跑分析）"
        return out
    meta = doc.get("meta") or {}
    out.update({
        "available": True,
        "generated_at": meta.get("generated_at") or "",
        "mode": meta.get("mode") or "",
        # 结论条数走共享函数（v1/v2 双口径）——v1 批次的结论在 stage2.findings
        "findings_count": count_findings(doc),
        "files": [f for f in ("review_request.md", "findings.json", "stats.json")
                  if (d / f).is_file()],
        "reason": "报告已产出",
    })
    return out


def _write_findings(batch: str, doc: dict) -> None:
    p = settings.WORKSPACE_ROOT / REVIEW_DIR / _safe_batch(batch) / "findings.json"
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def find_locked_groups(contents: Artifact, comments: Artifact) -> tuple | None:
    """按输入哈希在既有批次中找已锁定分组 → (findings.json 路径, lock)。

    只认 locked=True 且 input_hash 精确匹配的批次；找不到返回 None（正常走新 GROUP）。
    """
    try:
        want = _input_hash(contents, comments)
    except OSError:
        return None
    base = settings.WORKSPACE_ROOT / REVIEW_DIR
    if not base.is_dir():
        return None
    for d in sorted(base.iterdir(), reverse=True):
        fp = d / "findings.json"
        if not fp.is_file():
            continue
        try:
            doc = json.loads(fp.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        lock = (doc.get("meta") or {}).get("groups_lock") or {}
        if lock.get("locked") and lock.get("input_hash") == want:
            return fp, lock
    return None


def lock_groups(batch: str, operator: str = "本人") -> dict:
    """锁定批次分组（幂等）：写 meta.groups_lock。

    锁定后该批次成为可引用定稿；同一输入再分析时复用本分组，数字逐字节可复现。
    """
    doc = _read_findings(batch)
    groups = doc.get("groups") or []
    if not groups:
        raise ReportError("no_groups", "该批次没有分组产物，无可锁定")
    meta = doc.setdefault("meta", {})
    # 输入哈希：meta 里记录的输入文件仍在磁盘才能锁（否则复用匹配会失锚）。
    # 口径与 _input_hash 一致——只哈希文件字节，不含路径字符串。
    contents_p = Path(str(meta.get("contents") or ""))
    comments_p = Path(str(meta.get("comments") or ""))
    h = hashlib.sha256()
    for p in (contents_p, comments_p):
        ap = p if p.is_absolute() else settings.WORKSPACE_ROOT / p
        if not ap.is_file():
            raise ReportError("inputs_gone", "输入文件已不在磁盘，无法建立复用锚点")
        h.update(ap.read_bytes())
    fingerprint = _groups_fingerprint(groups)
    already = meta.get("groups_lock") or {}
    if already.get("locked") and already.get("fingerprint") == fingerprint:
        return {"locked": True, "batch": batch, "unchanged": True,
                "fingerprint": fingerprint[:12], "operator": already.get("operator", operator)}
    meta["groups_lock"] = {
        "locked": True,
        "locked_at": datetime.now().isoformat(timespec="seconds"),
        "operator": str(operator or "本人"),
        "fingerprint": fingerprint,
        "input_hash": h.hexdigest(),
    }
    _write_findings(batch, doc)
    return {"locked": True, "batch": batch, "unchanged": False,
            "fingerprint": fingerprint[:12], "groups_count": len(groups),
            "operator": meta["groups_lock"]["operator"],
            "locked_at": meta["groups_lock"]["locked_at"]}


def unlock_groups(batch: str) -> dict:
    """解除锁定（relock 前置）：清 meta.groups_lock，批次回到「待确认分组」。"""
    doc = _read_findings(batch)
    meta = doc.setdefault("meta", {})
    if not (meta.get("groups_lock") or {}).get("locked"):
        return {"locked": False, "batch": batch, "unchanged": True}
    meta["groups_lock"] = {"locked": False,
                           "unlocked_at": datetime.now().isoformat(timespec="seconds")}
    _write_findings(batch, doc)
    return {"locked": False, "batch": batch, "unchanged": False}


def groups_lock_info(batch: str) -> dict:
    """读批次锁定状态（详情/列表徽标用）；缺失批次返回空态。"""
    try:
        doc = _read_findings(batch)
    except ReportError:
        return {}
    return (doc.get("meta") or {}).get("groups_lock") or {}


def _run(run: Run, contents: Artifact, comments: Artifact, batch: str, mode: str):
    started = time.time()
    out = settings.WORKSPACE_ROOT / REVIEW_DIR / batch
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(settings.WORKSPACE_ROOT / ANALYZER_REL),
           "--contents", str(settings.WORKSPACE_ROOT / contents.path),
           "--comments", str(settings.WORKSPACE_ROOT / comments.path),
           "--out", str(out), "--mode", mode]
    # 分组锁定复用：同一输入已有锁定批次 → 传 --locked-groups，跳过 GROUP LLM，
    # 下游纯代码 → 数字逐字节可复现（最终方案 v1.0 §2.2）。
    hit = find_locked_groups(contents, comments)
    if hit:
        cmd += ["--locked-groups", str(hit[0])]
    rc = -1
    proc = None
    try:
        # 用 Popen + 流式读 stdout：analyzer 的 [1/2]/[2/2] 标记是**真实阶段信号**，
        # 据此给前端可区分的进度文案（L-5），而不是让用户盯一个「分析中…」。
        # 同时保留进程句柄，使取消（cancel）能真正终止这次分析。
        proc = subprocess.Popen(cmd, cwd=str(settings.WORKSPACE_ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="ignore")
        _RUNNERS[run.id] = {**_RUNNERS.get(run.id, {}), "proc": proc, "done": False}
        out_lines: list[str] = []
        for line in proc.stdout:            # 实时逐行读
            line = line.rstrip()
            if not line:
                continue
            out_lines.append(line)
            stage, text = _parse_stage(line)
            if stage:
                _RUNNERS[run.id]["progress_stage"] = stage
                _RUNNERS[run.id]["progress_text"] = text
        proc.wait(timeout=600)
        rc = proc.returncode
        tail = "\n".join(out_lines[-20:])
        if rc == 0 and not _RUNNERS[run.id].get("progress_stage"):
            _RUNNERS[run.id]["progress_stage"] = "validating"
            _RUNNERS[run.id]["progress_text"] = "证据回查与报告渲染…"
    except subprocess.TimeoutExpired:
        rc = -2
        _kill(proc)
    except Exception:  # noqa: BLE001
        rc = -3
        _kill(proc)
    elapsed = int(time.time() - started)
    result = _read_result(batch, mode, elapsed, rc)
    if rc == -2:
        result["error"] = "分析超时（>10 分钟）"
        result["phase"] = "failed"
    elif rc == -3:
        result["error"] = "分析进程启动失败"
        result["phase"] = "failed"
    elif _RUNNERS.get(run.id, {}).get("cancelled"):
        result["error"] = "分析已取消"
        result["phase"] = "cancelled"
    result["progress_stage"] = _RUNNERS.get(run.id, {}).get("progress_stage", "")
    result["progress_text"] = _RUNNERS.get(run.id, {}).get("progress_text", "")
    _RUNNERS[run.id] = {**_RUNNERS.get(run.id, {}), "done": True, "result": result}


def _parse_stage(line: str) -> tuple[str, str]:
    """把 analyzer 的 stdout 行解析成 (阶段码, 展示文案)。

    只认 analyzer 自己打印的**真实标记**，不臆造阶段：
      [1/2] 阶段一 …  → stage1
      [2/2] 阶段二 …  → stage2
      [!] LLM 失败 …  → failed
      [i] 降级到规则模式 → fallback
      完成｜…          → done

    阶段 4 审计（A5 / P2-L5 / P3-L4）：规则模式也会打印同一套标记，
    但文案必须说真话——规则模式下是「规则生成中」，不是「调用模型中」。
    """
    s = line.strip()
    # v2.0 单次长上下文调用：analyzer 打印 "[R] 单次调用：…" 与 "[R] 第 N 次…"。
    # 旧实现不识别这些标记 → 整个 LLM 调用期间前端一直停在 "preparing"，
    # 用户以为卡死（2026-11-24 Run #91 实测：进程 ETIMEDOUT 到 MiniMax 5 分钟，
    # 页面却一动不动）。这是真实阶段信号，必须转给前端。
    if s.startswith("[R]"):
        if "异常" in s or "失败" in s:
            return "llm_retry", "模型调用异常，正在重试…"
        return "llm", "调用 MiniMax-M3.1-Flash（单次长上下文：全量原文 + 规范）…"
    if s.startswith("[1/2]"):
        if "规则模式" in s:
            return "stage1", "阶段一：两张表各自有什么（规则生成中）"
        return "stage1", "阶段一：两张表各自有什么（调用模型中）"
    if s.startswith("[2/2]"):
        if "规则模式" in s:
            return "stage2", "阶段二：值什么、怎么办（规则生成中）"
        return "stage2", "阶段二：值什么、怎么办（调用模型中）"
    if s.startswith("[Filter]"):
        return "filtering", s.replace("[Filter] ", "")
    if s.startswith("[B/C] 锁定分组复用"):
        return "grouping", "分组复用已锁定结果（跳过模型判定）"
    if s.startswith("[!]"):
        return "failed", "模型调用失败，正在降级处理…"
    if s.startswith("[i]"):
        return "fallback", "已降级到规则模式"
    if s.startswith("完成"):
        return "done", "完成，正在写回结论"
    return "", ""


def _kill(proc) -> None:
    """结束分析子进程（超时 / 异常 / 取消时调用）。"""
    if proc is None:
        return
    try:
        proc.kill()
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def cancel(run_id: int) -> dict:
    """取消正在进行的分析（L-5）。

    只终止平台自己起的 analyzer 子进程，不影响用户的其他进程。
    """
    r = _RUNNERS.get(run_id)
    if not r or r.get("done"):
        return {"cancelled": False, "reason": "没有正在进行的分析"}
    proc = r.get("proc")
    if proc is None:
        return {"cancelled": False, "reason": "分析进程尚未就绪"}
    r["cancelled"] = True
    _kill(proc)
    return {"cancelled": True, "batch": r.get("batch", "")}


def start(run: Run, mode: str = "llm") -> dict:
    """发起 N4.5 分析（幂等：同 Run 正在跑则直接返回进行中）。

    返回 {started, batch, status}；缺输入文件时 started=False + reason。
    """
    cur = _RUNNERS.get(run.id)
    if cur and not cur.get("done"):
        return {"started": False, "reason": "正在分析中", "status": status(run.id)}

    contents, comments = pick_inputs(run)
    if not contents or not comments:
        missing = [n for n, a in (("视频内容表", contents), ("评论数据表", comments)) if not a]
        return {"started": False,
                "reason": "缺少可作为分析输入的产物：" + "、".join(missing)
                          + "（先在 B8「收产物」把两份 jsonl 登记入库）",
                "status": status(run.id)}

    batch = batch_name(run)
    _RUNNERS[run.id] = {"done": False, "phase": "analyzing", "batch": batch,
                        "mode": mode, "started_at": time.time(),
                        "progress_stage": "preparing",
                        "progress_text": "准备中：读取两份 jsonl 并统计…",
                        "cancelled": False, "proc": None}
    t = threading.Thread(target=_run, args=(run, contents, comments, batch, mode),
                         daemon=True, name=f"analyzer-run{run.id}")
    t.start()
    return {"started": True, "batch": batch, "mode": mode,
            "inputs": {"contents": contents.id, "comments": comments.id},
            "status": status(run.id)}


def report_path(batch: str, filename: str = "review_request.md") -> Path | None:
    """报告文件路径（只允许报告目录下的三份已知产物，防任意文件读取）。"""
    if filename not in ("review_request.md", "findings.json", "stats.json"):
        return None
    if not batch or "/" in batch or "\\" in batch or batch in (".", ".."):
        return None
    p = settings.WORKSPACE_ROOT / REVIEW_DIR / batch / filename
    try:
        p.resolve().relative_to((settings.WORKSPACE_ROOT / REVIEW_DIR).resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


# ---------------------------------------------------------------- 报告详情（只读）
#
# 阶段 2 的 N4.5 页内预览数据源（方案 §3.5）：
#   「P0 增加只读报告详情出口 GET /api/review/reports/{batch}，返回同一批次的
#     meta、stats、stage1、stage2、validation、时效性和下载信息；前端据此渲染
#     结构化 HTML，不直接执行 Markdown 中的 HTML。」
#
# 三条硬约束：
#   ① **不改 analyzer 语义**——本模块只读 analyzer 已落盘的 findings.json，
#      不重新计算统计、不重新做证据回查、不重新判时效性（口径唯一真相源在 analyzer）；
#   ② **不生成第二份数字**——页面摘要、SVG 导读与详情视图共用这一份数据；
#   ③ **路径安全与白名单**——批次名净化 + 解析后路径必须仍在 REVIEW_DIR 内，
#      与 report_path() 用同一套判定，不给「任意文件读取」留口子。


def _read_json(path: Path):
    """读 JSON；结构损坏时返回 None（调用方给真实错误，不伪造成功）。"""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def report_detail(batch: str) -> dict:
    """批次报告详情（只读）。

    返回：
      {
        "batch": "...",
        "meta":   {generated_at, mode, model, fallback_reason},
        "stats":  {...},                    # analyzer 的原始统计（含时效性字段）
        "stage1": {contents: {...}, comments: {...}},
        "stage2": {headline, findings[], risks[], next_steps[]},
        "validation": {verified, unverified, error},
        "freshness": {...},                # 从 stats 派生，仅做呈现分组，不重算
        "downloads": [{key, label, filename, url, available}],
        "readonly": true,
      }

    失败情形一律带 ok=False 与 reason，不抛栈给前端空报告。
    """
    base = {"batch": batch, "ok": False, "readonly": True,
            "meta": {}, "stats": {}, "stage1": {}, "stage2": {},
            "validation": {}, "freshness": {}, "downloads": [],
            "report": None, "summary": None}

    if not batch or "/" in batch or "\\" in batch or batch in (".", ".."):
        return {**base, "reason": "批次名非法",
                "reason_code": "bad_batch"}

    findings_p = report_path(batch, "findings.json")
    if findings_p is None:
        return {**base, "reason": "报告不存在或已失效",
                "reason_code": "report_missing"}

    doc = _read_json(findings_p)
    if doc is None:
        return {**base, "reason": "报告结构损坏（findings.json 解析失败）",
                "reason_code": "report_corrupted"}
    if not isinstance(doc, dict):
        return {**base, "reason": "报告结构损坏（findings.json 不是对象）",
                "reason_code": "report_corrupted"}

    meta = doc.get("meta") or {}
    stats = doc.get("stats") or {}
    stage1 = doc.get("stage1") or {}
    stage2 = doc.get("stage2") or {}
    validation = doc.get("validation") or {}
    # Phase A 新增的可选段：audit（清洗与质量审计）、groups/themes（后续阶段）。
    # Phase D 新增：compare（互动与对照，per-group 指标 + 组间对照表 + 口径说明）。
    # Phase E 新增：findings（结论—证据—解释—边界四段）、actions（依据—动作—用途—风险）。
    # 缺这些字段时走降级渲染，不伪造空结构。
    audit = doc.get("audit") or None
    groups = doc.get("groups") or None
    themes = doc.get("themes") or None
    actions = doc.get("actions") or None
    compare = doc.get("compare") or None
    e_findings = doc.get("findings") or None
    # v2.0（2026-11-12）新增：报告导读元信息 + 执行摘要（点名具体作品）。
    # 导读主题标题 / 精华 / 价值判断来自单次调用的 report_title 等字段；
    # summary 是「每条点名具体作品」的结论清单 —— 前端执行摘要章直接渲染它。
    report_meta = doc.get("report") or None
    summary = doc.get("summary") or None

    # 时效性：只做**呈现分组**，数值全部取自 analyzer 的 stats，不在此重算
    year_dist = stats.get("year_dist") or {}
    total_by_year = sum(year_dist.values()) if year_dist else 0
    years = []
    for y in sorted(year_dist.keys()):
        n = year_dist[y]
        years.append({
            "year": y,
            "count": n,
            "ratio": round(n / total_by_year, 4) if total_by_year else 0,
        })
    n_recent = stats.get("n_recent_90d", 0)
    n_older = stats.get("n_older_90d", 0)
    older_ratio = stats.get("older_ratio", 0)
    year_span = stats.get("date_year_span", 0)
    freshness = {
        "date_from": stats.get("date_from", ""),
        "date_to": stats.get("date_to", ""),
        "date_missing": stats.get("date_missing", 0),
        "date_span_days": stats.get("date_span_days", 0),
        "date_year_span": year_span,
        "years": years,
        "n_recent_90d": n_recent,
        "n_older_90d": n_older,
        "older_ratio": older_ratio,
        "stale_mix": bool(stats.get("stale_mix")),
        # 警示文案：与 analyzer render_md 的口径同源（同一批 stats 推出的同一句话）
        "warning": _freshness_warning(stats),
        "note": _freshness_note(stats),
    }

    # 下载出口：三份已知产物，逐个探测是否仍在磁盘（失效的不给可用标记）
    downloads = []
    for key, filename, label in (
        ("report", "review_request.md", "分析报告（.md）"),
        ("findings", "findings.json", "结构化结果"),
        ("stats", "stats.json", "统计明细"),
    ):
        p = report_path(batch, filename)
        downloads.append({
            "key": key,
            "label": label,
            "filename": filename,
            "url": f"/api/review/reports/{batch}/download?file={filename}",
            "available": p is not None,
        })

    return {
        "batch": batch,
        "ok": True,
        "readonly": True,
        "meta": {
            "generated_at": meta.get("generated_at", ""),
            "mode": meta.get("mode", ""),
            "model": meta.get("model", ""),
            "fallback_reason": meta.get("fallback_reason") or "",
            "pipeline": meta.get("pipeline", ""),
            "dedup": meta.get("dedup") or None,
            "groups_lock": meta.get("groups_lock") or {"locked": False},
            "groups_source": meta.get("groups_source") or "",
        },
        "stats": stats,
        "audit": audit,
        "report": report_meta,
        "summary": summary,
        "groups": groups,
        "themes": themes,
        "actions": actions,
        "compare": compare,
        "findings": e_findings,
        "stage1": stage1,
        "stage2": stage2,
        "validation": validation,
        "freshness": freshness,
        "downloads": downloads,
    }


def _freshness_warning(stats: dict) -> str:
    """时效性警示文案（数值全部来自 analyzer 的 stats，此处只组装句子）。"""
    if not stats.get("stale_mix"):
        return ""
    yd = stats.get("year_dist") or {}
    if not yd:
        return ""
    span = stats.get("date_year_span", 0)
    n_recent = stats.get("n_recent_90d", 0)
    n_older = stats.get("n_older_90d", 0)
    ratio = stats.get("older_ratio", 0)
    return (f"跨了 {span} 个年、近 90 天只有 {n_recent} 条，其余 {n_older} 条是更早的内容"
            f"（占 {ratio:.0%}）。关键词搜索会带出老爆款，这批数据不能直接当「当下热度」用"
            f"——判题材是否还在涨，得只看近 90 天那部分。")


def _freshness_note(stats: dict) -> str:
    """时效性正向说明（分布集中时不误报）。"""
    if stats.get("stale_mix"):
        return ""
    n_recent = stats.get("n_recent_90d", 0)
    if not n_recent:
        return ""
    return f"时间分布集中（近 90 天 {n_recent} 条），可代表当下热度。"
