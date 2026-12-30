"""N6「单条深挖（下载抽帧）」的平台驱动（MediaAdapter）。

背景（2026-11-14 修复）：N6 此前**只有只读发现**（`n6_deep.discover`），
平台没有任何代码调用 `scripts/07_media/fetch_video.py` —— 人工选片之后，
既没人下载、也没人抽帧、也没人写 manifest，状态永远停在
「已选择 · 待深挖（平台未驱动 N6 执行）」。

本模块把 N6 接入平台调度，形态与 N4.5 的 `analyzer_runner` 一致：

    start(run)       幂等发起（后台线程 + 子进程）
    status(run_id)   执行态（阶段 / 进度文案 / 耗时 / 错误 / 退出码）
    cancel(run_id)   真正终止子进程（不留悬挂进程）

节点状态经 `statemachine.transition` 单一入口回写：
    PENDING --start_ok--> RUNNING --success--> DONE
                                --error-----> FAILED

纪律：
  - **不重算指标**：深挖产物由脚本产出，平台只负责**调度 + 登记**，
    数字口径仍以 N5 派生表 / manifest 为准；
  - **浏览器由平台拉起**：`fetch_video.py` 只探测 CDP 9222（不可用即 exit 3），
    平台起跑前先 `ensure_browser(auto_launch=True)`（R21 已具备自动拉起 + 扫码自愈）；
  - **参数显式传**：`--derived`（闸门 + 指标来源）与 `--platform`（媒体目录名 `dy`）
    都不用脚本默认值（默认值曾指向 2026-10-30 的旧批次 CSV，且 `--platform`
    传 `douyin` 会让产物落到平台读不到的目录）；
  - **只认本 Run 的选片**：深挖对象来自 `Run.params.selected_aweme_id`，
    由 `n6_deep.select()` 校验过必须在本 Run 的 N5 候选清单内。
"""
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from django.conf import settings

from . import browser_manager, n5_derive, n6_deep
from .models import NodeTask

MEDIA_SCRIPT_REL = Path("scripts") / "07_media" / "fetch_video.py"

# 内存中的执行态（单进程 runserver 足够；重启后前端读落盘产物即可）
_RUNNERS: dict = {}

# fetch_video.py 的真实阶段标记：[1/5] … [5/5]
_STAGE_RE = re.compile(r"^\[(\d)/5\]\s*(.*)$")

# 阶段码 → 前端展示文案（只认脚本自己打印的真实标记，不臆造）
STAGE_TEXT = {
    "1": "校验内容是否在本批候选清单内…",
    "2": "检查调试浏览器与登录态…",
    "3": "下载原视频…",
    "4": "按时长比例抽帧…",
    "5": "写抽帧清单…",
}

# fetch_video.py 的退出码 → 平台的失败原因码
EXIT_REASONS = {
    1: ("script_error", "深挖脚本报错退出（详见输出日志）"),
    2: ("not_in_candidates", "该内容不在本批 N5 派生表里，已拒绝下载"),
    3: ("browser_down", "调试浏览器不可用（9222 无监听）——平台已尝试自动拉起仍失败"),
    4: ("download_failed", "视频下载失败（MediaCrawler detail 未取到媒体）"),
}


def _node(run):
    return run.nodes.filter(node_key="N6").first()


def _transition(node, event: str, reason_code: str = "", reason_text: str = ""):
    """经状态机单一入口回写节点状态；非法迁移不炸（只记原因）。"""
    from .statemachine import InvalidTransition, transition
    if node is None:
        return None
    try:
        return transition(node, event, reason_code=reason_code, reason_text=reason_text)
    except InvalidTransition:
        return node


def _reset_node_for_rerun(node):
    """重跑：把已 DONE 的 N6 节点退回 PENDING（状态机新增 DONE→rerun）。"""
    from .statemachine import InvalidTransition, transition
    if node is None:
        return None
    if node.status == NodeTask.Status.DONE:
        try:
            transition(node, "rerun")
        except InvalidTransition:
            return node
    elif node.status in (NodeTask.Status.FAILED, NodeTask.Status.COOLDOWN):
        try:
            transition(node, "rerun")
        except InvalidTransition:
            return node
    return node


def _parse_stage(line: str):
    """把脚本 stdout 的一行解析成 (阶段码, 展示文案)；不是标记行返回 (None, None)。"""
    m = _STAGE_RE.match(line.strip())
    if not m:
        return None, None
    code, text = m.group(1), m.group(2).strip()
    return code, STAGE_TEXT.get(code, text or "执行中…")


def start(run) -> dict:
    """发起 N6 深挖（幂等：同 Run 正在跑则直接返回进行中）。

    返回 {started, aweme_id, status}；前置不满足时 started=False + 真实原因。
    """
    cur = _RUNNERS.get(run.id)
    if cur and not cur.get("done"):
        return {"started": False, "reason": "深挖已在进行中", "status": status(run.id)}

    # ① 前置：人工选片（G-2 的载体）——没有选片就没有深挖对象
    sel = n6_deep.selected(run)
    aweme_id = str(sel.get("aweme_id") or "").strip()
    if not aweme_id:
        return {"started": False, "reason_code": "no_selection",
                "reason": "尚未选片——先在 N5 候选清单里勾选一条作为深挖素材",
                "status": status(run.id)}

    # ② 前置：本批 N5 派生表（脚本的闸门 + 指标来源）
    derived = n5_derive.derived_path(run)
    if not derived:
        return {"started": False, "reason_code": "no_derived",
                "reason": "本 Run 没有 N5 派生表——脚本需要它做「id 是否在本批」的校验与取指标",
                "status": status(run.id)}

    # ③ 前置：调试浏览器（脚本只探测 9222，平台负责自动拉起 + 登录自愈）
    pre = browser_manager.ensure_browser(auto_launch=True)
    if not pre.get("ok"):
        return {"started": False, "reason_code": pre.get("code") or "browser_down",
                "reason": pre.get("text") or "调试浏览器不可用",
                "qr_required": bool(pre.get("qr_required")),
                "status": status(run.id)}

    node = _reset_node_for_rerun(_node(run))
    _RUNNERS[run.id] = {
        "done": False, "phase": "starting", "aweme_id": aweme_id,
        "started_at": time.time(), "progress_stage": "preparing",
        "progress_text": "准备中：校验选片与派生表…",
        "error": "", "exit_code": None, "cancelled": False, "proc": None,
        "artifacts": {}, "tail": "", "log_path": "", "reason_code": "",
    }
    t = threading.Thread(target=_run, args=(run, node, aweme_id, derived),
                         daemon=True, name=f"media-run{run.id}")
    t.start()
    return {"started": True, "aweme_id": aweme_id, "status": status(run.id)}


def _child_env() -> dict:
    """子进程环境：**显式**指定 UTF-8 输出编码 + 关闭输出缓冲。

    ① 编码（2026-11-14 的真实故障）：桌面快捷方式启动的服务进程里没有
       PYTHONUTF8 / PYTHONIOENCODING，子进程 stdout 编码退到系统 ANSI 代码页
       （zh-CN 上是 cp936/GBK），fetch_video.py 打印「✓」时抛 UnicodeEncodeError
       → 退出码 1 → 节点 FAILED「深挖脚本退出码 1」。
       这里由平台**显式**给子进程设 UTF-8，使结果与服务怎么启动无关。
    ② 缓冲：子进程 stdout 是管道 → Python 默认块缓冲（4–8 KB），
       阶段标记要等缓冲区满或进程结束才吐出来 → 前端全程停在「准备中」。
       设 PYTHONUNBUFFERED=1 让 [N/5] 标记**实时**到前端。
    """
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _log_path(run_id: int) -> Path:
    """深挖子进程输出的落盘路径（失败时可回溯 traceback）。"""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    d = settings.WORKSPACE_ROOT / "output" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"n6-run{run_id}-{ts}.log"


def _run(run, node, aweme_id: str, derived: Path):
    """后台线程体：起子进程跑 fetch_video.py，实时解析阶段，回写节点与产物。"""
    script = settings.WORKSPACE_ROOT / MEDIA_SCRIPT_REL
    cmd = [
        sys.executable, str(script),
        "--aweme-id", aweme_id,
        "--derived", str(derived),
        "--out-root", "output",
        "--platform", n6_deep.media_dir_name(run),   # 媒体目录名（douyin → dy）
        "--times", "auto",
    ]
    _RUNNERS[run.id]["cmd"] = cmd
    log_path = _log_path(run.id)
    _RUNNERS[run.id]["log_path"] = str(log_path)
    out_lines: list[str] = []
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(settings.WORKSPACE_ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace",
                                env=_child_env())
        _RUNNERS[run.id]["proc"] = proc
        _transition(node, "start_ok")
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            out_lines.append(line)
            code, text = _parse_stage(line)
            if code:
                _RUNNERS[run.id]["progress_stage"] = f"{code}/5"
                _RUNNERS[run.id]["progress_text"] = text
        proc.wait(timeout=900)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        rc = -2
        _kill(proc)
    except Exception as e:  # noqa: BLE001
        rc = -3
        _RUNNERS[run.id]["error"] = f"深挖进程启动失败：{type(e).__name__}: {e}"
        _kill(proc)

    # 子进程输出**落盘**并保留尾部——失败时能直接看到 traceback（此前全丢）
    try:
        log_path.write_text("\n".join(out_lines), encoding="utf-8")
    except OSError:
        pass
    tail = "\n".join(out_lines[-40:])[-4000:]
    _RUNNERS[run.id]["tail"] = tail

    elapsed = int(time.time() - _RUNNERS[run.id]["started_at"])
    cancelled = bool(_RUNNERS[run.id].get("cancelled"))
    if cancelled:
        phase, err = "cancelled", "深挖已取消"
    elif rc == 0:
        phase, err = "done", ""
    else:
        phase = "failed"
        code, text = EXIT_REASONS.get(rc, (f"exit_{rc}", f"深挖脚本退出码 {rc}"))
        err = text
        _RUNNERS[run.id]["reason_code"] = code

    # 成功即登记产物（建议 D）：幂等键 (run, type, path)，重复跑不新增行
    if phase == "done":
        try:
            reg = n6_deep.register_artifacts(run, node)
            _RUNNERS[run.id]["artifacts"] = reg
        except Exception as e:  # noqa: BLE001 —— 登记失败不吞掉深挖成果
            _RUNNERS[run.id]["artifacts"] = {"errors": [f"{type(e).__name__}: {e}"]}

    if phase == "done":
        _transition(node, "success")
    elif phase == "cancelled":
        _transition(node, "error", reason_code="cancelled", reason_text=err)
    else:
        # 失败原因带上子进程输出尾部——前端节点卡/日志能直接看到 traceback
        reason = err
        if tail:
            reason = f"{err}｜子进程输出尾部：{tail[-800:]}"
        _transition(node, "error",
                    reason_code=_RUNNERS[run.id].get("reason_code") or "deep_failed",
                    reason_text=reason)

    _RUNNERS[run.id].update({
        "done": True, "phase": phase, "exit_code": rc, "error": err,
        "elapsed_sec": elapsed, "proc": None,
        "progress_stage": "" if phase == "done" else _RUNNERS[run.id].get("progress_stage"),
        "progress_text": "" if phase == "done" else _RUNNERS[run.id].get("progress_text"),
    })


def _kill(proc) -> None:
    if proc is None:
        return
    try:
        proc.kill()
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def status(run_id: int) -> dict:
    """执行态（前端轮询）。未发起过时返回 running=False + phase=idle。"""
    r = _RUNNERS.get(run_id)
    if not r:
        return {"running": False, "phase": "idle", "aweme_id": "", "progress_stage": "",
                "progress_text": "", "elapsed_sec": None, "error": "", "exit_code": None,
                "artifacts": {}, "log_path": "", "tail": "", "reason_code": ""}
    out = {
        "running": not r.get("done"),
        "phase": r.get("phase", "running"),
        "aweme_id": r.get("aweme_id", ""),
        "progress_stage": r.get("progress_stage", ""),
        "progress_text": r.get("progress_text", ""),
        "error": r.get("error", ""),
        "exit_code": r.get("exit_code"),
        "reason_code": r.get("reason_code", ""),
        "artifacts": r.get("artifacts", {}),
        "log_path": r.get("log_path", ""),
        "tail": r.get("tail", ""),
        "elapsed_sec": (int(time.time() - r["started_at"])
                        if not r.get("done") else r.get("elapsed_sec")),
    }
    return out


def cancel(run_id: int) -> dict:
    """取消正在进行的深挖（真正终止子进程，不留悬挂任务）。"""
    r = _RUNNERS.get(run_id)
    if not r or r.get("done"):
        return {"cancelled": False, "reason": "没有正在进行的深挖", "status": status(run_id)}
    r["cancelled"] = True
    _kill(r.get("proc"))
    return {"cancelled": True, "status": status(run_id)}
