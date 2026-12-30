"""N7「拉片表与生产 brief」的平台驱动（VVDAdapter）。

形态与 N6 的 media_runner 一致：后台线程 + 子进程 + 阶段解析 + 执行态轮询 + 取消。
管线（对 Run43 这类已选片且 N6 已产出的 Run）：

    start(run)     前置校验 → 线程起：
                     [1/3] make_card.py init   → 13 列骨架 + brief 骨架
                     [2/3] fill_card.py draft  → 17 列草稿 + sidecar（逐帧多模态）
                     登记草稿产物（draft_card + draft_sidecar）
                     节点 PENDING → RUNNING → AWAIT_HUMAN（草稿待人审）
    promote(run)   草稿经人工修订后：
                     [3/3] fill_card.py promote → 正式 13 列卡 + 完整 brief
                     登记正式产物（card + brief）
                     节点 AWAIT_HUMAN → DONE
    status(run_id) 执行态（阶段 / 进度 / 耗时 / 错误 / 日志）
    cancel(run_id) 终止子进程

纪律：
  - **不重算语义**：语义列由端点 + 人工修订产出，平台只调度与登记；
  - **卡产物归属 Run**：全部落到 output/cards/<批次>/（批次 = Run.params.task_id
    净化值），不再写 P0_W1/cards（修复 G-5：产物与 Run 脱钩）；
  - **人工闸门**：draft 完成后节点停在 AWAIT_HUMAN，必须经「提升为正式卡」
    （promote）才到 DONE——与状态机 AWAIT_HUMAN 的语义一致；
  - **环境显式**：子进程继承 _child_env（UTF-8 + 无缓冲），LLM 配置由脚本
    自行从 SAD .env / 环境变量读取（load_llm_config），平台不接触密钥。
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

from . import n6_deep, n7_card, statemachine

MAKE_CARD_REL = Path("scripts") / "08_asset" / "make_card.py"
FILL_CARD_REL = Path("scripts") / "08_asset" / "fill_card.py"

_RUNNERS: dict = {}

_STAGE_TEXTS = {
    "init": "[1/3] 生成拉片骨架（13 列时间码）…",
    "draft": "[2/3] 逐帧多模态识别（端点拉片草稿）…",
    "promote": "[3/3] 装配正式卡与 brief…",
}


# ---------------------------------------------------------------- 工具

def _node(run):
    return run.nodes.filter(node_key="N7").first()


def _transition(node, event: str, **kw):
    if node is None:
        return None
    try:
        statemachine.transition(node, event, **kw)
    except statemachine.InvalidTransition:
        pass
    node.refresh_from_db()
    return node


def _reset_node_for_rerun(node):
    """DONE/FAILED/AWAIT_HUMAN 的 N7 要重跑：合法迁回 PENDING。"""
    if node is None:
        return None
    if node.status == statemachine.S.DONE:
        _transition(node, "rerun")
    elif node.status == statemachine.S.FAILED:
        _transition(node, "rerun")
    elif node.status == statemachine.S.AWAIT_HUMAN:
        # 重跑 draft = 推翻已有草稿重新识别：revise 回 RUNNING 由 _run 接管
        pass
    node.refresh_from_db()
    return node


def _kill(proc):
    try:
        if proc and proc.poll() is None:
            proc.kill()
    except Exception:  # noqa: BLE001
        pass


def _child_env() -> dict:
    """子进程环境：显式 UTF-8 + 无缓冲（与 media_runner 同一坑的同款修复）。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _log_path(run, stage: str) -> Path:
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    d = settings.WORKSPACE_ROOT / "output" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"n7-{stage}-run{run.id}-{ts}.log"


def _run_step(run, cmd: list, log_path: Path, stage: str, timeout: int = 1800) -> tuple[int, str]:
    """跑一个子进程步骤，输出全量落盘，返回 (退出码, 尾部)。"""
    lines = []
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(settings.WORKSPACE_ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="ignore",
                                env=_child_env())
        _RUNNERS[run.id]["proc"] = proc
        with log_path.open("w", encoding="utf-8") as log:
            log.write("$ " + " ".join(str(c) for c in cmd) + "\n\n")
            for line in proc.stdout:
                line = line.rstrip()
                if not line:
                    continue
                log.write(line + "\n")
                lines.append(line)
                # draft 的逐帧进度：「✓ 拉片草稿」前的 [N/total] 之类标记原样透出
                _RUNNERS[run.id]["progress_text"] = line[:120]
        proc.wait(timeout=timeout)
        return proc.returncode, "\n".join(lines[-30:])
    except subprocess.TimeoutExpired:
        _kill(proc)
        return -2, f"步骤超时（>{timeout}s）"
    except Exception as e:  # noqa: BLE001
        _kill(proc)
        return -3, f"{type(e).__name__}: {e}"


def _fail(run, node, stage: str, reason_code: str, reason_text: str):
    _RUNNERS[run.id].update(done=True, phase="failed", exit_code=1,
                            reason_code=reason_code,
                            error=reason_text, tail=reason_text,
                            elapsed_sec=int(time.time() - _RUNNERS[run.id]["started_at"]))
    _transition(node, "error", reason_code=reason_code, reason_text=reason_text[:500])
    # R53（2026-11-25）：节点**已经是 FAILED** 时，`error` 事件不再合法
    # （TRANSITIONS: FAILED 只有 fuse/rerun）→ statemachine 抛 InvalidTransition，
    # 上面的 _transition 把它静默吞掉 → **本次失败原因根本没写进节点**。
    # Run #91 实测：draft 先失败（draft_failed → 节点 FAILED），随后 promote 又失败
    # （11 个语义格为空），节点上的 reason_code 却永远停在 draft_failed，
    # promote 的真实失败原因丢失 → 界面无法据此判断「补齐后能否提升」。
    # 这里补写：状态不变（仍是 FAILED），但原因码/原因文本更新为**最新一次失败**。
    if node is not None:
        node.refresh_from_db()
        if node.status == statemachine.S.FAILED and node.reason_code != reason_code:
            node.reason_code = reason_code
            node.reason_text = reason_text[:500]
            node.save(update_fields=["reason_code", "reason_text", "updated_at"])


# ---------------------------------------------------------------- 发起（init + draft）

def start(run) -> dict:
    """发起 N7 拉片（init → draft）。幂等：同 Run 进行中不重复起。"""
    cur = _RUNNERS.get(run.id)
    if cur and not cur.get("done"):
        return {"started": False, "reason": "拉片已在进行中", "reason_code": "running",
                "status": status(run.id)}

    sel = n6_deep.selected(run)
    aweme_id = sel.get("aweme_id", "")
    if not aweme_id:
        return {"started": False, "reason": "尚未选片 → 请先在 N5 候选清单勾选深挖素材",
                "reason_code": "no_selection", "status": status(run.id)}
    manifest = n6_deep.manifest_path(run, aweme_id)
    if not manifest:
        return {"started": False,
                "reason": "N6 深挖产物未产出 → 请先在 N6 节点完成「开始深挖」",
                "reason_code": "no_manifest", "status": status(run.id)}

    node = _reset_node_for_rerun(_node(run))
    _RUNNERS[run.id] = {
        "done": False, "phase": "starting", "aweme_id": aweme_id,
        "started_at": time.time(), "progress_stage": "init",
        "progress_text": _STAGE_TEXTS["init"],
        "error": "", "exit_code": None, "cancelled": False, "proc": None,
        "artifacts": {}, "tail": "", "log_path": "",
    }
    t = threading.Thread(target=_run_draft, args=(run, node, aweme_id, manifest),
                         daemon=True)
    _RUNNERS[run.id]["thread"] = t
    t.start()
    return {"started": True, "aweme_id": aweme_id, "status": status(run.id)}


def _run_draft(run, node, aweme_id: str, manifest: Path):
    """线程体：init → draft → 登记草稿产物 → 节点 AWAIT_HUMAN。"""
    out_dir = n7_card.cards_dir(run)
    out_dir.mkdir(parents=True, exist_ok=True)
    _transition(node, "start_ok")

    # [1/3] init（幂等：骨架已存在则跳过，不覆盖人工可能已填的内容）
    skeleton = out_dir / f"对标卡-{n6_deep.media_dir_name(run)}-{aweme_id}.csv"
    if not skeleton.exists():
        _RUNNERS[run.id]["progress_stage"] = "init"
        _RUNNERS[run.id]["progress_text"] = _STAGE_TEXTS["init"]
        log1 = _log_path(run, "init")
        _RUNNERS[run.id]["log_path"] = str(log1)
        rc, tail = _run_step(run, [
            sys.executable, str(settings.WORKSPACE_ROOT / MAKE_CARD_REL),
            "init", "--manifest", str(manifest), "--out", str(out_dir)], log1, "init", timeout=300)
        if _RUNNERS[run.id].get("cancelled"):
            _cancel_finish(run, node)
            return
        if rc != 0 or not skeleton.exists():
            _fail(run, node, "init", "init_failed",
                  f"拉片骨架生成失败（退出码 {rc}）。{tail[-300:]}")
            return

    # [2/3] draft（逐帧多模态识别；产物已存在须先清理或人工确认——脚本侧幂等闸门）
    draft_csv = out_dir / f"对标卡-{n6_deep.media_dir_name(run)}-{aweme_id}_draft.csv"
    _RUNNERS[run.id]["progress_stage"] = "draft"
    _RUNNERS[run.id]["progress_text"] = _STAGE_TEXTS["draft"]
    log2 = _log_path(run, "draft")
    _RUNNERS[run.id]["log_path"] = str(log2)
    cmd = [
        sys.executable, str(settings.WORKSPACE_ROOT / FILL_CARD_REL),
        "draft", "--manifest", str(manifest), "--out", str(out_dir),
        "--verify-mode", "conversation",
        # 平台侧 start 是显式动作：重跑即重新识别（覆盖旧草稿；
        # 前端在「草稿待人审」时不给「开始拉片」，人审中的草稿不会被误覆盖）
        "--force",
    ]
    rc, tail = _run_step(run, cmd, log2, "draft", timeout=1800)
    if _RUNNERS[run.id].get("cancelled"):
        _cancel_finish(run, node)
        return
    # fill_card 的退出码：0=全部成功 2=部分成功（有帧失败/超时） 3=闸门拒绝 4=输入错
    if rc == 3:
        _fail(run, node, "draft", "config_missing",
              f"多模态端点配置缺失或合规闸门拦截（退出码 3）。{tail[-300:]}")
        return
    if rc not in (0, 2) or not draft_csv.exists():
        _fail(run, node, "draft", "draft_failed",
              f"拉片草稿生成失败（退出码 {rc}）。{tail[-300:]}")
        return

    # 登记草稿产物（G-2：draft_card + draft_sidecar）
    reg = n7_card.register_artifacts(run, node, kinds=("draft", "sidecar"))
    _RUNNERS[run.id]["artifacts"] = reg
    stats = n7_card.review_stats(n7_card._read_csv_rows(draft_csv))

    _RUNNERS[run.id].update(done=True, phase="await_human", exit_code=0,
                            tail=tail, elapsed_sec=int(time.time() - _RUNNERS[run.id]["started_at"]),
                            progress_stage="draft_done",
                            progress_text=f"草稿完成：{stats['total']} 镜｜必查 {stats['must_check']} 行，待人审")
    # 节点 → AWAIT_HUMAN：草稿待人审（必须 promote 才 DONE）
    _transition(node, "need_human", reason_code="await_review",
                reason_text=f"拉片草稿完成（{stats['total']} 镜｜必查 {stats['must_check']} 行），"
                            f"请在 N7 面板核对后「提升为正式卡」")


# ---------------------------------------------------------------- 提升（promote）

def promote(run) -> dict:
    """草稿 → 正式卡 + brief（人工修订后调用）。幂等：同 Run 进行中不重复起。"""
    cur = _RUNNERS.get(run.id)
    if cur and not cur.get("done"):
        return {"started": False, "reason": "拉片已在进行中", "reason_code": "running",
                "status": status(run.id)}

    info = n7_card.discover(run)
    # R53（2026-11-25）：状态口径已按草稿就绪度细化——
    # 「可提交正式卡」= 草稿语义格齐全、可直接提升；「拉片失败」= 草稿缺格，
    # 提升会在 fill_card 的语义格闸门被拒（退出码 2）。两者**都允许进入 promote**，
    # 由脚本侧的真实闸门裁决，平台不重复判断（避免两处口径漂移）。
    if info["status"] not in ("草稿待人审", "可提交正式卡", "拉片失败", "已产出"):
        return {"started": False,
                "reason": f"当前状态「{info['status']}」不可提升（需先有拉片草稿）",
                "reason_code": "no_draft", "status": status(run.id)}

    node = _node(run)
    aweme_id = info["aweme_id"]
    _RUNNERS[run.id] = {
        "done": False, "phase": "starting", "aweme_id": aweme_id,
        "started_at": time.time(), "progress_stage": "promote",
        "progress_text": _STAGE_TEXTS["promote"],
        "error": "", "exit_code": None, "cancelled": False, "proc": None,
        "artifacts": {}, "tail": "", "log_path": "",
    }
    t = threading.Thread(target=_run_promote, args=(run, node, aweme_id), daemon=True)
    _RUNNERS[run.id]["thread"] = t
    t.start()
    return {"started": True, "aweme_id": aweme_id, "status": status(run.id)}


def _run_promote(run, node, aweme_id: str):
    out_dir = n7_card.cards_dir(run)
    pf = n6_deep.media_dir_name(run)
    draft_csv = out_dir / f"对标卡-{pf}-{aweme_id}_draft.csv"
    confirmed = out_dir / f"对标卡-{pf}-{aweme_id}_confirmed.csv"

    _RUNNERS[run.id]["progress_stage"] = "promote"
    _RUNNERS[run.id]["progress_text"] = _STAGE_TEXTS["promote"]
    log3 = _log_path(run, "promote")
    _RUNNERS[run.id]["log_path"] = str(log3)
    rc, tail = _run_step(run, [
        sys.executable, str(settings.WORKSPACE_ROOT / FILL_CARD_REL),
        "promote", "--draft", str(draft_csv), "--confirmed", str(confirmed),
        "--force"], log3, "promote", timeout=300)
    if _RUNNERS[run.id].get("cancelled"):
        _cancel_finish(run, node)
        return
    # promote 退出码：0=成功 3=语义格空/分级拦截 4=输入错
    brief_p = out_dir / f"对标卡-{pf}-{aweme_id}_confirmed_brief.json"
    if rc != 0 or not confirmed.exists() or not brief_p.exists():
        _fail(run, node, "promote", "promote_failed",
              f"提升正式卡失败（退出码 {rc}）：草稿语义格可能未补齐。{tail[-300:]}")
        return

    # 登记正式产物（G-2 + G-4：card + brief）
    reg = n7_card.register_artifacts(run, node, kinds=("card", "brief"))
    _RUNNERS[run.id]["artifacts"] = reg

    _RUNNERS[run.id].update(done=True, phase="done", exit_code=0, tail=tail,
                            elapsed_sec=int(time.time() - _RUNNERS[run.id]["started_at"]),
                            progress_stage="done",
                            progress_text="正式卡与 brief 已产出")
    # R53（2026-11-25）：节点此前 FAILED 时，`approve`/`success` 都不合法
    # （TRANSITIONS: FAILED 只允许 fuse/rerun）→ 迁移被静默吞掉 → **promote
    # 成功了节点却仍停在 FAILED**。这里先用合法路径把节点迁回 RUNNING：
    #   FAILED --rerun--> PENDING --start_ok--> RUNNING
    # （rerun 顺带清掉失败留痕），随后走下面的 approve/success 收口到 DONE。
    if node is not None:
        node.refresh_from_db()
        if node.status == statemachine.S.FAILED:
            _transition(node, "rerun")      # FAILED → PENDING
            _transition(node, "start_ok")   # PENDING → RUNNING
    _transition(node, "approve")   # AWAIT_HUMAN --approve--> DONE（或 RUNNING→success 兜底）
    node = _node(run)
    if node is not None and node.status != statemachine.S.DONE:
        _transition(node, "success")
    elif node is not None and (node.reason_code or node.reason_text):
        # 已是 DONE（重复 promote）：不会再发生迁移，旧的「待人审」留痕要清掉，
        # 否则节点卡在 DONE 状态下还挂着 await_review
        node.reason_code = ""
        node.reason_text = ""
        node.save(update_fields=["reason_code", "reason_text", "updated_at"])


def _cancel_finish(run, node):
    _RUNNERS[run.id].update(done=True, phase="cancelled", exit_code=-1,
                            error="已取消",
                            elapsed_sec=int(time.time() - _RUNNERS[run.id]["started_at"]))
    _transition(node, "error", reason_code="cancelled", reason_text="已被用户取消")


# ---------------------------------------------------------------- 状态查询 / 取消

def status(run_id: int) -> dict:
    r = _RUNNERS.get(run_id)
    if not r:
        return {"running": False, "phase": "idle", "aweme_id": "",
                "progress_stage": "", "progress_text": "", "elapsed_sec": None,
                "error": "", "exit_code": None, "artifacts": {},
                "tail": "", "log_path": ""}
    return {
        "running": not r.get("done"),
        "phase": r.get("phase", "running"),
        "aweme_id": r.get("aweme_id", ""),
        "progress_stage": r.get("progress_stage", ""),
        "progress_text": r.get("progress_text", ""),
        "error": r.get("error", ""),
        "exit_code": r.get("exit_code"),
        "reason_code": r.get("reason_code", ""),
        "artifacts": r.get("artifacts", {}),
        "tail": r.get("tail", ""),
        "log_path": r.get("log_path", ""),
        "elapsed_sec": (int(time.time() - r["started_at"])
                        if not r.get("done") else r.get("elapsed_sec")),
    }


def cancel(run_id: int) -> dict:
    r = _RUNNERS.get(run_id)
    if not r or r.get("done"):
        return {"cancelled": False, "reason": "没有进行中的拉片"}
    r["cancelled"] = True
    _kill(r.get("proc"))
    return {"cancelled": True}
