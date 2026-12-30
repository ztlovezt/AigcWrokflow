"""方案 A · T5 发起后自动串起 R0 → 拆解 → R1，停在 N1 人工闸门。

**职责边界（2026-11-26 Step 0 裁定）**：
- 本模块只做**编排**——决定「谁推进下一步」；不改节点体、不改守卫链、
  不改拆解流水线、不新增人工决策点（M6 ≤6）。
- 节点状态仍是执行事实真相源（`NodeTask.status` + `ExecutionAttempt.state`）；
  `Run.orchestration` 只记录编排进度与 HALTED 原因。
- N1 是**编排终点**：本模块绝不调用 `/decisions`、绝不自动批准。
- 取消按钮不暴露（Step 0 裁定）；已有 breakdown 则跳过拆解直进 R1，
  但仍由 R1 的 `_assert_breakdown_has_vlm` 做硬校验。
"""
from __future__ import annotations

from datetime import datetime, timezone

from .models import ExecutionAttempt, NodeTask, Run

# 编排态（落在 Run.orchestration["state"]）
AWAIT_R0 = "AWAIT_R0"
AWAIT_DECOMPOSE = "AWAIT_DECOMPOSE"
DECOMPOSE_RUNNING = "DECOMPOSE_RUNNING"
R1_RUNNING = "R1_RUNNING"
AWAIT_N1 = "AWAIT_N1"
HALTED = "HALTED"

#: 「编排可继续推进」的态。
#:
#: **含 AWAIT_N1**（2026-11-27）：N1 批准后编排要能接手后续执行
#: （R1 DONE → 启动 R2 → 停在 N2）。
#: 注意：进入 AWAIT_N1 **不需要**人工动作；**离开**它才需要（R1 已 DONE）。
ACTIVE_STATES = (AWAIT_R0, AWAIT_DECOMPOSE, DECOMPOSE_RUNNING, R1_RUNNING, AWAIT_N1)

# 阶段展示文案（后端事实的映射，前端只呈现，不做本地判定）
STAGE_LABELS = {
    AWAIT_R0: "准备中：登记源与全文件哈希",
    AWAIT_DECOMPOSE: "准备拆解：切镜 + ASR + OCR + VLM",
    DECOMPOSE_RUNNING: "拆解中：切镜 + ASR + OCR + VLM",
    R1_RUNNING: "拆解完成：生成 N1 复核包",
    AWAIT_N1: "待 N1 人工复核",
    HALTED: "自动编排已停止",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def view(run: Run) -> dict:
    o = run.orchestration or {}
    return {
        "active": bool(o.get("state")),
        "state": o.get("state") or "",
        "stage": o.get("stage") or STAGE_LABELS.get(o.get("state") or "", ""),
        "reason_code": o.get("reason_code") or "",
        "reason_text": o.get("reason_text") or "",
        "started_at": o.get("started_at") or "",
        "updated_at": o.get("updated_at") or "",
    }


def _write(run: Run, state: str, *, reason_code: str = "", reason_text: str = "",
           stage: str = "") -> None:
    o = dict(run.orchestration or {})
    o.update({"state": state, "reason_code": reason_code,
              "reason_text": (reason_text or "")[:500],
              "stage": stage or STAGE_LABELS.get(state, ""),
              "updated_at": _now()})
    if state != HALTED and not o.get("started_at"):
        o["started_at"] = _now()
    run.orchestration = o
    run.save(update_fields=["orchestration", "updated_at"])


def _halt(run: Run, code: str, detail: str) -> None:
    """失败收口：停编排并写原因码；**不猜、不静默降级**。"""
    _write(run, HALTED, reason_code=code, reason_text=detail)


def start(run: Run, *, force: bool = False) -> dict:
    """启动/续跑方案 A 编排（幂等）。"""
    from . import remake_views  # 延迟导入，避免模块环

    o = run.orchestration or {}
    state = o.get("state") or ""
    if state == HALTED and not force:
        return view(run)
    if state in ACTIVE_STATES or state == AWAIT_N1:
        return advance(run)
    # 只对 R 链 Run 生效
    if not run.pipeline_key:
        return {"active": False, "state": "", "reason_code": "not_a_remake_run",
                "reason_text": "Run#%d 不是 R 链 Run" % run.id,
                "stage": "", "started_at": "", "updated_at": ""}
    if not run.nodes.filter(node_key="R0").exists():
        return {"active": False, "state": "", "reason_code": "r_chain_nodes_missing",
                "reason_text": "Run#%d 没有 R0 节点" % run.id,
                "stage": "", "started_at": "", "updated_at": ""}
    # 建 Run 不改：编排从这里开始（R0 不下载、不拆解）
    _write(run, AWAIT_R0)
    return advance(run)


def advance(run: Run) -> dict:
    """幂等推进；一次最多跨 3 个状态，避免长时间占住请求。"""
    from . import remake_decompose, remake_views

    for _ in range(3):
        state = (run.orchestration or {}).get("state") or ""
        if state not in ACTIVE_STATES:
            break

        if state == AWAIT_R0:
            r0 = run.nodes.filter(node_key="R0").first()
            if r0 is None:
                _halt(run, "r_chain_nodes_missing", "R0 节点不存在")
                break
            if r0.status == NodeTask.Status.DONE:
                _write(run, AWAIT_DECOMPOSE)
                continue
            if r0.status == NodeTask.Status.RUNNING:
                break
            if r0.status in (NodeTask.Status.BLOCKED, NodeTask.Status.FAILED):
                _halt(run, r0.reason_code or "r0_not_ready",
                      r0.reason_text or "R0 未就绪（%s）" % r0.status)
                break
            resp = remake_views._start_node_impl(run, "R0")
            data = resp.data
            if data.get("started"):
                _write(run, AWAIT_DECOMPOSE)
                continue
            _halt(run, data.get("reason_code") or "r0_start_failed",
                  data.get("detail") or data.get("reason_text") or "R0 启动失败")
            break

        if state == AWAIT_DECOMPOSE:
            # Step 0 裁定：已有 breakdown → 跳过拆解直进 R1（VLM 校验仍在 R1）
            if (run.params or {}).get("breakdown_path"):
                _write(run, R1_RUNNING)
                continue
            result = remake_decompose.start(run)
            if result.get("started") or result.get("already_running"):
                _write(run, DECOMPOSE_RUNNING)
                break
            _halt(run, result.get("reason_code") or "decompose_start_failed",
                  result.get("reason_text") or "拆解入队失败")
            break

        if state == DECOMPOSE_RUNNING:
            ds = remake_decompose.status(run)
            if ds.get("state") == ExecutionAttempt.State.SUCCEEDED:
                if not (run.params or {}).get("breakdown_path"):
                    _halt(run, "breakdown_not_backfilled",
                          "拆解成功但 breakdown_path 未回填 → 不进 R1")
                    break
                _write(run, R1_RUNNING)
                continue
            if ds.get("state") in (ExecutionAttempt.State.FAILED,
                                   ExecutionAttempt.State.CANCELLED,
                                   ExecutionAttempt.State.RECONCILE_REQUIRED):
                _halt(run, ds.get("reason_code") or "decompose_failed",
                      ds.get("reason_text") or ds.get("error") or "拆解未成功")
                break
            # 仍在跑：阶段/已用时由 decompose/status 透出，编排不动
            break

        if state == AWAIT_N1:
            # **停在人工闸门上**：等「人」批准。**绝不自动批准**。
            # 若 R1 已 DONE（人已批准）→ 继续推进下一个节点（R2）。
            r1 = run.nodes.filter(node_key="R1").first()
            if r1 is None:
                _halt(run, "r_chain_nodes_missing", "R1 节点不存在")
                break
            if r1.status == NodeTask.Status.DONE:
                if not _advance_past_gate(run, "R1"):
                    break
                continue
            if r1.status in (NodeTask.Status.BLOCKED, NodeTask.Status.FAILED):
                _halt(run, r1.reason_code or "r1_not_ready",
                      r1.reason_text or "R1 未就绪（%s）" % r1.status)
                break
            # AWAIT_HUMAN / RUNNING → 继续等（这是编排的正常停留点）
            break

        if state == R1_RUNNING:
            r1 = run.nodes.filter(node_key="R1").first()
            if r1 is None:
                _halt(run, "r_chain_nodes_missing", "R1 节点不存在")
                break
            if r1.status == NodeTask.Status.AWAIT_HUMAN:
                # 编排终点：**只停在这里**，N1 绝不自动批准
                _write(run, AWAIT_N1)
                break
            if r1.status == NodeTask.Status.DONE:
                # **N1 已被人工批准**（2026-11-27）→ 编排继续往下走。
                # 注意：**推进的是 R2（下一个节点），不是替人批准**——
                # 批准动作是「人」做的（Decision 已落库），编排只是接手后续执行。
                _write(run, AWAIT_N1)
                continue
            if r1.status == NodeTask.Status.RUNNING:
                break
            if r1.status in (NodeTask.Status.BLOCKED, NodeTask.Status.FAILED):
                _halt(run, r1.reason_code or "r1_not_ready",
                      r1.reason_text or "R1 未就绪（%s）" % r1.status)
                break
            resp = remake_views._start_node_impl(run, "R1")
            data = resp.data
            if data.get("started"):
                _write(run, AWAIT_N1)
                break
            _halt(run, data.get("reason_code") or "r1_start_failed",
                  data.get("detail") or data.get("reason_text") or "R1 启动失败")
            break
    return view(run)


def _advance_past_gate(run: Run, done_node_key: str) -> bool:
    """人工闸门通过后**继续推进下一个节点**（2026-11-27）。

    **边界**：这里**不做任何人工决策**——闸门批准是「人」做的（Decision 已落库），
    编排只接手后续的**执行**（R2 求解 → N2 闸门停下）。
    若下一个节点启动失败 → 编排 HALTED 并给出后端原因码（不静默）。
    """
    from . import remake_views

    defn = remake_views._definition_of(run)
    order = [n.get("key") for n in (defn.get("nodes") or [])]
    if done_node_key not in order:
        return True
    idx = order.index(done_node_key)
    if idx >= len(order) - 1:
        _write(run, AWAIT_N1)   # 已是最后一个节点
        return True
    nxt_key = order[idx + 1]
    nxt = run.nodes.filter(node_key=nxt_key).first()
    if nxt is None:
        _write(run, AWAIT_N1)
        return True
    if nxt.status in (NodeTask.Status.DONE, NodeTask.Status.AWAIT_HUMAN):
        _write(run, AWAIT_N1)
        return True
    resp = remake_views._start_node_impl(run, nxt_key)
    data = resp.data
    if data.get("started"):
        _write(run, AWAIT_N1)   # 下一个节点若自带闸门，会停在它上面
        return True
    _halt(run, data.get("reason_code") or "next_node_start_failed",
          data.get("detail") or data.get("reason_text") or "%s 启动失败" % nxt_key)
    return False


def progress(run: Run) -> dict:
    """方案 A 进度（后端事实）；供 `remake/status` 与 `decompose/status` 复用。"""
    from . import remake_decompose

    ov = view(run)
    ds = remake_decompose.status(run)
    if ov["state"] in (DECOMPOSE_RUNNING, AWAIT_DECOMPOSE) and ds.get("state"):
        ov["stage"] = ds.get("stage") or ov["stage"]
        ov["elapsed_sec"] = ds.get("elapsed_sec")
    return ov
