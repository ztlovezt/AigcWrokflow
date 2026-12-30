"""n5-runner：N5「派生指标与候选清单」的**平台侧执行器**（R49，2026-11-24）。

背景与问题
----------
R26 交付时，N5 派生产物由**脚本侧手动**跑 `scripts/05_reporting/_derive_t1_v2.py`
产出，平台只做只读回看。由此产生三个断点：

1. **发起页没有产出入口**：「发起 T1 关键词扫榜」页的 N5 步只渲染只读条
   （`N5Strip`），未产出时显示「⏳ 待产出…脚本侧跑完派生脚本后，此处会自动翻牌」——
   用户在页面上**没有任何动作**能推进，只能自己去终端敲脚本；
2. **重跑通道缺失**：重跑入口只存在于「N4.5 批次报告」区（那是 N4.5 的重跑，
   不是 N5 的），N5 没有自己的重跑通道；
3. **两处展示不同源**：发起页的 N5 步与 Run 列表的 N5 条虽共用 `N5Strip` 组件，
   但**动作**不共用——Run 列表能点开候选弹层，发起页在未产出时什么都不给。

本模块补上「谁来执行」这一环（与 `analyzer_runner` 同款模式）：
    点击「生成派生指标与候选清单」
      → POST /api/runs/{id}/n5/derive
        → 取该 Run 的 contents / comments 两个附件
        → 后台线程跑 _derive_t1_v2.py（口径与 N4.5 同源：复用 clean 模块）
        → 三份产物落 output/review/<批次>/
      → 前端轮询 GET /api/runs/{id}/n5/derive-status
      → 完成后两处入口同时翻牌为「已产出」

硬约束（沿用 N5 既有纪律）：
  - **口径同源**：派生脚本直接复用 analyzer 的 `clean` 模块，与 N4.5 报告同批口径；
  - **不重算**：产物落盘后仍由 `n5_derive` 只读呈现，平台不另算集合级指标；
  - **同批次**：批次目录名沿用 `analyzer_runner.batch_name(run)`，不串批次；
  - **幂等**：同一 Run 正在跑时直接返回既有进度，不重复起进程；
  - **不推进节点状态**：N5 仍是占位节点，产出交付物**不**改 NodeTask 状态
    （与既有口径一致——交付物就绪由 `n5.available` 表达，不靠节点状态）。
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from django.conf import settings

from . import analyzer_runner, n5_derive

# 派生脚本（脚本侧实现，口径与 N4.5 同源）
DERIVE_REL = Path("scripts") / "05_reporting" / "_derive_t1_v2.py"

# 内存中的执行态（单进程 runserver 足够；重启后前端读落盘结果即可）
_RUNNERS: dict = {}


def _script_path() -> Path:
    """派生脚本的绝对路径。

    **不能用 settings.WORKSPACE_ROOT 拼**（2026-11-24 修）：WORKSPACE_ROOT 在
    测试里被 override 成临时目录，脚本会「不存在」→ argparse 退出码 2。
    脚本自身用 __file__ 定位 REPO（真实仓库根）并据此找 N4.5 报告，
    故这里也按**本模块真实位置**定位，保持两侧口径一致。
    """
    return Path(__file__).resolve().parents[2] / DERIVE_REL


def _out_dir(run) -> Path:
    """本 Run 的批次产物目录（与 analyzer_runner 同批次口径）。"""
    return settings.WORKSPACE_ROOT / n5_derive.REVIEW_DIR / analyzer_runner.batch_name(run)


def status(run_id: int) -> dict:
    """派生进度（前端轮询）。未发起过时返回 running=False + phase=idle。"""
    r = _RUNNERS.get(run_id)
    if not r:
        return {"running": False, "phase": "idle", "batch": "", "files": 0,
                "error": "", "progress_stage": "", "progress_text": ""}
    if r.get("done"):
        return r["result"]
    return {"running": True, "phase": r.get("phase", "running"),
            "batch": r.get("batch", ""), "files": 0, "error": "",
            "progress_stage": r.get("progress_stage", ""),
            "progress_text": r.get("progress_text", ""),
            "elapsed_sec": int(time.time() - r.get("started_at", time.time()))}


def _read_result(batch: str, elapsed: int, rc: int) -> dict:
    """从落盘产物读出摘要：三份交付物是否齐全 + 集合级指标。"""
    out = settings.WORKSPACE_ROOT / n5_derive.REVIEW_DIR / batch
    res = {"running": False, "phase": "done" if rc == 0 else "failed",
           "batch": batch, "files": 0, "elapsed_sec": elapsed,
           "candidate_count": None, "sample_count": None, "hit_count": None,
           "error": "" if rc == 0 else f"派生进程退出码 {rc}"}
    files = [k for k in n5_derive.FILE_ORDER
             if (out / n5_derive.N5_FILES[k][0].format(batch=batch)).is_file()]
    res["files"] = len(files)
    if rc == 0:
        if len(files) != len(n5_derive.FILE_ORDER):
            res["phase"] = "failed"
            res["error"] = f"派生产物不齐（{len(files)}/{len(n5_derive.FILE_ORDER)} 份）"
        else:
            # 数值一律读汇总 JSON（不重算）
            try:
                summary = json.loads(
                    (out / n5_derive.N5_FILES["summary"][0].format(batch=batch))
                    .read_text(encoding="utf-8"))
                metrics = summary.get("集合级指标") or {}
                cand = summary.get("候选清单") or {}
                res["sample_count"] = metrics.get("样本数")
                res["hit_count"] = metrics.get("爆款条数")
                res["candidate_count"] = cand.get("候选条数")
            except (ValueError, OSError):
                res["phase"] = "failed"
                res["error"] = "派生汇总 JSON 解析失败"
    return res


def _parse_stage(line: str) -> tuple[str, str]:
    """把派生脚本 stdout 解析成 (阶段码, 展示文案)。

    **只认脚本真实打印的标记**，不臆造阶段。
    派生脚本当前只打印三行落盘提示（`派生 ->` / `候选 ->` / `汇总 ->`）
    与一条 `[!]` 警告；2026-11-24 已给它补 `[1/5]`–`[4/5]` 标准阶段标记，
    这里同时兼容新旧两种输出（老产物目录重跑也不丢进度）。
    """
    s = line.strip()
    if s.startswith("[1/4]"):
        return "clean", "阶段一：清洗与去重…"
    if s.startswith("[2/4]"):
        return "derive", "阶段二：逐条派生指标…"
    if s.startswith("[3/4]"):
        return "candidates", "阶段三：排出候选清单…"
    if s.startswith("[4/4]"):
        return "summary", "阶段四：写盘三份交付物…"
    if s.startswith("[!]"):
        return "warning", s.replace("[!]", "").strip()
    # 兼容旧输出：三行落盘提示
    if s.startswith("派生"):
        return "derive", "阶段二：逐条派生指标…"
    if s.startswith("候选"):
        return "candidates", "阶段三：排出候选清单…"
    if s.startswith("汇总"):
        return "summary", "阶段四：汇总口径与校验…"
    return "", ""


def _run(run, contents, comments, batch: str):
    """后台线程体：起子进程跑派生脚本，实时回写进度。"""
    out = _out_dir(run)
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(_script_path()),
           "--contents", str(settings.WORKSPACE_ROOT / contents.path),
           "--comments", str(settings.WORKSPACE_ROOT / comments.path),
           "--batch", batch, "--out-dir", str(out),
           # R53（2026-11-25）：把工作区根显式传给脚本，让它找 N4.5 报告时
           # 与产物同源。此前脚本写死仓库根 → 测试里产物在临时目录、报告却来自
           # 真实工作区 → 结果随真实工作区状态漂移（E2E 并发时偶发失败）。
           "--repo-root", str(settings.WORKSPACE_ROOT)]
    rc = -1
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(settings.WORKSPACE_ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        _RUNNERS[run.id] = {**_RUNNERS.get(run.id, {}), "proc": proc, "done": False}
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            stage, text = _parse_stage(line)
            if stage:
                # 防御性写入：条目可能已被并发清理/覆盖（2026-11-24 修 KeyError）
                cur = _RUNNERS.get(run.id)
                if cur is not None:
                    cur["progress_stage"] = stage
                    cur["progress_text"] = text
        proc.wait(timeout=300)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        rc = -2
        _kill(proc)
    except Exception:  # noqa: BLE001
        rc = -3
        _kill(proc)
    # 取执行态要防御性合并：线程可能在 start() 的 _RUNNERS 赋值前后被调度，
    # 也可能被 cancel/重跑覆盖 —— 用局部快照避免 KeyError（2026-11-24 修）。
    snap = dict(_RUNNERS.get(run.id) or {})
    elapsed = int(time.time() - snap.get("started_at", time.time()))
    result = _read_result(batch, elapsed, rc)
    if rc == -2:
        result["error"] = "派生超时（>5 分钟）"
        result["phase"] = "failed"
    elif rc == -3:
        result["error"] = "派生进程启动失败"
        result["phase"] = "failed"
    result["progress_stage"] = snap.get("progress_stage", "")
    result["progress_text"] = snap.get("progress_text", "")
    _RUNNERS[run.id] = {**(snap), "done": True, "result": result}


def _kill(proc) -> None:
    """结束派生子进程（超时 / 异常 / 取消时调用）。"""
    if proc is None:
        return
    try:
        proc.kill()
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def cancel(run_id: int) -> dict:
    """取消正在进行的派生（只终止平台自己起的子进程）。"""
    r = _RUNNERS.get(run_id)
    if not r or r.get("done"):
        return {"cancelled": False, "reason": "没有正在进行的派生"}
    proc = r.get("proc")
    if proc is None:
        return {"cancelled": False, "reason": "派生进程尚未就绪"}
    r["cancelled"] = True
    _kill(proc)
    return {"cancelled": True, "batch": r.get("batch", "")}


def start(run) -> dict:
    """发起 N5 派生（幂等：同 Run 正在跑则直接返回进行中）。

    返回 {started, batch, status}；缺输入文件时 started=False + reason。
    """
    cur = _RUNNERS.get(run.id)
    if cur and not cur.get("done"):
        return {"started": False, "reason": "正在派生中", "status": status(run.id)}

    contents, comments = analyzer_runner.pick_inputs(run)
    if not contents or not comments:
        missing = [n for n, a in (("视频内容表", contents), ("评论数据表", comments)) if not a]
        return {"started": False,
                "reason": "缺少可作为派生输入的产物：" + "、".join(missing)
                          + "（先在 B8「收产物」把两份 jsonl 登记入库）",
                "status": status(run.id)}

    batch = analyzer_runner.batch_name(run)
    _RUNNERS[run.id] = {"done": False, "phase": "deriving", "batch": batch,
                        "started_at": time.time(),
                        "progress_stage": "preparing",
                        "progress_text": "准备中：读取两份 jsonl…",
                        "cancelled": False, "proc": None}
    t = threading.Thread(target=_run, args=(run, contents, comments, batch),
                         daemon=True, name=f"n5-derive-run{run.id}")
    t.start()
    return {"started": True, "batch": batch,
            "inputs": {"contents": contents.id, "comments": comments.id},
            "status": status(run.id)}
