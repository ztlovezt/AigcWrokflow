"""orchestrator：节点启动守卫链 + 分发（§2.2 迁移条件 + §4.3 适配器协议）。

启动守卫链（PENDING → RUNNING 的五条判定，任一不过即 BLOCKED）：
  ① 前置节点 DONE　② 采集类须 N0 intent 已登记　③ compliance 六参数
  ④ 素材路由（client → 外部通道拒绝，公理 A4）　⑤ attended 提示

R22：N3 改为**服务端自动采集**——`semi_managed=True` 不再是「下发命令让人去终端跑」，
而是起后台执行器（`collector`）跑 MediaCrawler，浏览器由 R21 自动拉起并保持登录态。
状态机与工作流衔接**不变**：N3 RUNNING → 用户点「接受产物」→ collect → N3 DONE → N4 DONE。
"""
import time

from django.utils import timezone

from . import adapters, browser_manager, collector, compliance, ledger, statemachine
from .models import Artifact, NodeTask, Run

S = NodeTask.Status

# M1 节点链路（N4.5/N6/N7/N9 按约定 4 不预开发，仅占位）
M1_CHAIN = ["N0", "N3", "N4"]
PLACEHOLDER_NODES = ["N1", "N2", "N5", "N6", "N7", "N8"]

COLLECT_NODES = {"N3", "N6"}  # 采集类节点（走频次 + 熔断 + 浏览器守卫）


def create_run(stage: str, params: dict) -> Run:
    run = Run.objects.create(stage=stage, status=Run.Status.RUNNING, params=params)
    from .node_labels import adapter_of
    for key in M1_CHAIN + PLACEHOLDER_NODES:
        NodeTask.objects.create(run=run, node_key=key,
                                attended=key in ("N7",),
                                adapter=adapter_of(key))
    return run


def _block(task: NodeTask, code: str, text: str, **extra) -> dict:
    statemachine.transition(task, "start_fail", reason_code=code, reason_text=text)
    out = {"started": False, "blocked": True, "reason_code": code, "reason_text": text,
           "node": _node_dict(task)}
    out.update(extra)
    return out


def _node_dict(t: NodeTask) -> dict:
    return {
        "id": t.id, "node_key": t.node_key, "status": t.status,
        "reason_code": t.reason_code, "reason_text": t.reason_text,
        "progress": t.progress, "attended": t.attended,
        "cooldown_remaining_sec": statemachine.cooldown_remaining_sec(t),
        "started_at": t.started_at, "finished_at": t.finished_at,
    }


def _guard_chain(task: NodeTask) -> dict | None:
    """返回 None=放行；否则返回 BLOCKED 结果。"""
    run = task.run
    params = run.params or {}

    # ② N0 事前登记（采集类优先判定，§2.1：未登记则 BLOCKED + 出口文案）
    # 先于前置节点检查——N0 节点 DONE 与台账 intent 是同一动作的两侧，
    # 未登记时给用户的原因必须是「去 N0 登记」而非「前置未完成」（验收负向用例）
    #
    # R19（易用性对齐）：判据从「按 task_id 字符串精确匹配」改为「按 Run 关联」——
    # 用户在 N0 可按自己习惯写 task_id（填写即权威），字符串匹配会让系统默认 id
    # 与用户实际登记的 id 分叉，把「已登记」误判成「未登记」（线上 Run#11 即此因）。
    # 现在走 has_intent_for_run（LedgerEntry.run 外键），与 id 写法无关。
    if task.node_key in COLLECT_NODES:
        if not ledger.has_intent_for_run(run):
            task_id = params.get("task_id", "")
            return _block(task, "no_ledger_intent",
                          f"任务 {task_id} 未做 N0 事前登记 → 去 N0 登记（30 秒）："
                          f"POST /api/ledger/intent，台账草稿已按 Run 参数预填")

    # ① 前置节点（M1 链内）
    if task.node_key in M1_CHAIN:
        idx = M1_CHAIN.index(task.node_key)
        for prev_key in M1_CHAIN[:idx]:
            prev = run.nodes.get(node_key=prev_key)
            if prev.status != S.DONE:
                return _block(task, "prev_not_done",
                              f"前置节点 {prev_key} 未完成（当前 {prev.status}）")

    if task.node_key in COLLECT_NODES:
        # ③ 六参数频次 + 熔断
        # R20（演示模式）：熔断**不豁免**（失败保护 ≠ 配额，真出故障仍要立刻停）；
        # 配额类校验豁免由 compliance.check_frequency 内部按
        # 「进程开关 + 任务 demo 标记」双重条件决定（见 settings.DEMO_MODE）。
        ok, text = compliance.breaker_allows(params.get("platform", "douyin"))
        if not ok:
            return _block(task, "breaker", text)
        if task.node_key == "N6":
            # N6 是**单条深挖**：条数/时长口径按 1 条 / 1 分钟计，
            # 不复用 search 任务留下的 planned_count/planned_minutes（那是关键词扫榜的口径）。
            freq = compliance.check_frequency(
                params.get("platform", "douyin"), 1, 1, params=params)
        else:
            freq = compliance.check_frequency(
                params.get("platform", "douyin"),
                params.get("planned_count", 20), params.get("planned_minutes", 10),
                params=params)   # 传入 Run.params —— 演示豁免据此判定
        if not freq["ok"]:
            b = freq["blocks"][0]
            return _block(task, b["code"], b["text"] +
                          f"（本周已用 {freq['weekly_used']}/{freq['weekly_max']} 次）")
        # ②b/②c 采集变体白名单：M1 只兑现批 5 主用例的 T1/T3（§9.2.7 口径①）；
        #     T2 creator / T4 图文等 P1 实测后再进 M2/M3（§9.5.3「不预开发」）
        # N6 是单条深挖（detail 语义），不吃 search 的关键词/模式校验。
        mode = params.get("mode", "search")
        if task.node_key != "N6":
            if mode == "creator":
                return _block(task, "unsupported_mode",
                              "creator（T2）变体不在 M1 范围（§9.5.3 不预开发）→ "
                              "等 P1 实测后随 T2 一起进 M2/M3")
            if mode == "detail" and not (params.get("specified_ids") or params.get("query")):
                return _block(task, "bad_params",
                              "detail（T3）模式缺少内容 ID → Run 参数填 specified_ids"
                              "（如 7700063781140942080）")
            # ②c search（T1）模式缺少关键词 → 必须拦下。
            # 没有这条守卫时，build_commands 会拆出**空命令列表**，
            # 后台采集进程无事可做却一直挂着，表现为「任务无法继续执行」且查不到原因。
            # 判据与 build_commands 保持一致（只看 keywords），不拿 query 兜底。
            if mode == "search" and not (params.get("keywords") or []):
                return _block(task, "bad_params",
                              "search（T1）模式缺少关键词 → Run 参数填 keywords"
                              "（如 AI短剧,AI漫剧）")
        # ④ 浏览器探测 + **自动拉起** + 登录态自愈（R21）
        #    R21 起不再要求用户去终端敲 chrome 命令：9222 无监听时由平台经
        #    start_debug_browser.launch()（WMI，能活过会话回收）自动拉起并等待就绪；
        #    登录态失效则自动打开抖音页，返回 qr_required 让前端提示扫码后自动继续。
        pre = browser_manager.preflight_for_collect(auto_launch=True)
        if pre["blocking"]:
            return _block(task, pre["code"] or "browser_down", pre["text"],
                          qr_required=pre.get("qr_required", False),
                          login_page_opened=pre.get("login_page_opened", False),
                          auto_launched=pre.get("launched", False),
                          waited_sec=pre.get("waited_sec", 0),
                          steps=pre.get("steps", []))
        # ⑤ 素材路由（公理 A4）：本 Run 若声明 client 素材而节点走外部通道 → 拒
        if params.get("material_class") == Artifact.MaterialClass.CLIENT:
            return _block(task, "client_material",
                          "该 Run 标记为 client 素材，采集类外部通道禁用；仅允许 B6 本地推理")
    return None


def start_node(run: Run, node_key: str, *, semi_managed: bool = True) -> dict:
    """启动节点。semi_managed=True 返回命令计划（不代跑）；False 且 CDP ok 时子进程直跑。"""
    task = run.nodes.get(node_key=node_key)
    if task.status == S.DONE:
        return {"started": False, "blocked": False, "detail": "节点已完成（幂等）",
                "node": _node_dict(task)}
    if task.status == S.COOLDOWN:
        statemachine.check_thaw(task)
    if task.status not in (S.PENDING, S.BLOCKED):
        return {"started": False, "blocked": False,
                "detail": f"当前状态 {task.status} 不可启动", "node": _node_dict(task)}
    if task.status == S.BLOCKED:
        statemachine.transition(task, "resolved")  # 重走守卫链再判

    blocked = _guard_chain(task)
    if blocked:
        return blocked

    statemachine.transition(task, "start_ok")

    if node_key == "N0":
        # N0 经 /api/ledger/intent 完成；直接 start 视为人工已确认登记
        statemachine.transition(task, "success")
        return {"started": True, "node": _node_dict(task)}

    if node_key == "N3":
        params = run.params or {}
        commands = adapters.build_commands(params)
        preflight = adapters.build_preflight_steps(params)
        if semi_managed:
            # R22：**服务端自动执行**——不再下发命令让人去终端跑。
            # 浏览器已在 R21 由平台自动拉起并校验登录态；这里直接起后台采集进程
            # （MediaCrawler 经 CDP 接管该浏览器，在抖音页自动检索关键词），
            # 进度实时写入 task.progress，前端轮询即可见。
            # 状态机不变：N3 保持 RUNNING，等用户点「接受产物」才 collect → DONE。
            since = time.time()
            task.progress = {"phase": "starting", "auto": True, "done": 0, "total": None,
                             "batch": 0, "batch_total": len(commands),
                             "heartbeat": timezone.now().isoformat()}
            task.save(update_fields=["progress"])
            started = collector.start_background(task, commands, since)
            return {"started": True, "auto_collect": True, "semi_managed": True,
                    "commands": commands, "preflight": preflight,
                    "collector": collector.status(run.id),
                    "node": _node_dict(task)}
        result = adapters.run_managed(task, commands[0])
        if result["returncode"] != 0:
            statemachine.transition(task, "error", reason_code="crawl_error",
                                    reason_text=result["log_tail"][-500:])
            return {"started": True, "failed": True, "node": _node_dict(task),
                    "log_tail": result["log_tail"]}
        return collect_node(run, node_key)

    if node_key == "N4":
        # 无独立执行体：N4 的注册动作由 collect_node 完成
        return {"started": True, "detail": "N4 由 N3 collect 自动完成",
                "node": _node_dict(task)}

    if node_key == "N6":
        # N6「单条深挖」——由 MediaAdapter 驱动（2026-11-14 接入）。
        # 深挖对象取自 Run.params.selected_aweme_id（人工选片，G-2 的载体）；
        # 执行体是 scripts/07_media/fetch_video.py（后台线程 + 子进程）。
        from . import media_runner
        result = media_runner.start(run)
        if not result.get("started"):
            return _block(task, result.get("reason_code") or "n6_not_ready",
                          result.get("reason") or "N6 未就绪（先在 N5 候选清单里选片）",
                          qr_required=result.get("qr_required", False))
        return {"started": True, "auto_deep": True, "aweme_id": result.get("aweme_id"),
                "node": _node_dict(task), "n6": result.get("status")}

    if node_key == "N7":
        # N7「拉片表与生产 brief」——由 VVDAdapter 驱动（2026-11-14 接入）。
        # 输入是 N6 的 manifest（已选片 + 已产出）；管线 init → draft，
        # 草稿完成后节点停 AWAIT_HUMAN，经 /n7/promote 提升为正式卡 + brief。
        from . import card_runner
        result = card_runner.start(run)
        if not result.get("started"):
            return _block(task, result.get("reason_code") or "n7_not_ready",
                          result.get("reason") or "N7 未就绪（先完成 N6 深挖）")
        return {"started": True, "auto_card": True, "aweme_id": result.get("aweme_id"),
                "node": _node_dict(task), "n7": result.get("status")}

    return {"started": True, "detail": "占位节点（M1 不预开发，§9.2.6 约定 4）",
            "node": _node_dict(task)}


def collect_node(run: Run, node_key: str, since_ts: float = None) -> dict:
    """收产物（半托管闭环）：N3 扫描注册 → DONE → N4 校验注册 → DONE。"""
    task = run.nodes.get(node_key=node_key)
    if task.status != S.RUNNING:
        return {"collected": False, "detail": f"N3 当前 {task.status}，非执行中"}
    since_ts = since_ts or (task.started_at.timestamp() if task.started_at else 0)
    result = adapters.collect_artifacts(task, since_ts)
    if not result["registered"]:
        statemachine.transition(task, "error", reason_code="empty_data",
                                reason_text="未收到新产物（空数据）；可检查命令是否在正确终端执行")
        return {"collected": False, "node": _node_dict(task), **result}
    task.output_artifacts = [a.id for a in run.artifacts.filter(node_task=task)]
    task.save(update_fields=["output_artifacts"])
    statemachine.transition(task, "success")

    n4 = run.nodes.get(node_key="N4")
    if n4.status in (S.PENDING,):
        statemachine.transition(n4, "start_ok")
        n4.output_artifacts = task.output_artifacts
        n4.save(update_fields=["output_artifacts"])
        statemachine.transition(n4, "success")
    run.current_node = "N4"
    run.save(update_fields=["current_node", "updated_at"])
    return {"collected": True, "node": _node_dict(task), **result}


def resume_run(run: Run, reuse_partial: bool = True) -> dict:
    """失败复跑（§7.4）：从最近 FAILED 节点回到 PENDING；可选复用 partial 产物。"""
    failed = run.nodes.filter(status=S.FAILED).order_by("-updated_at").first()
    if not failed:
        return {"resumed": False, "detail": "无 FAILED 节点"}
    if not reuse_partial:
        run.artifacts.filter(node_task=failed, status=Artifact.Status.PARTIAL).delete()
    statemachine.transition(failed, "rerun")
    return {"resumed": True, "node": _node_dict(failed)}


def inbox() -> dict:
    """Inbox 四类待办聚合（§7.1）：待审核 / 待修复 / 可复跑 / Gate。"""
    def pack(t: NodeTask, kind: str):
        return {"kind": kind, "run_id": t.run_id, "node_key": t.node_key,
                "reason_code": t.reason_code, "reason_text": t.reason_text,
                "cooldown_remaining_sec": statemachine.cooldown_remaining_sec(t),
                "updated_at": t.updated_at}

    review = [pack(t, "待审核") for t in NodeTask.objects.filter(status=S.AWAIT_HUMAN)]
    fix = [pack(t, "待修复") for t in NodeTask.objects.filter(status=S.BLOCKED)]
    rerun = [pack(t, "可复跑") for t in NodeTask.objects.filter(status=S.FAILED)]
    rerun += [pack(t, "可复跑") for t in NodeTask.objects.filter(status=S.COOLDOWN)
              if statemachine.cooldown_remaining_sec(t) == 0]
    gate = [{"kind": "阶段Gate", "run_id": r.id, "stage": r.stage}
            for r in Run.objects.filter(status=Run.Status.GATE_REVIEW)]
    return {"待审核": review, "待修复": fix, "可复跑": rerun, "阶段Gate": gate,
            "total": len(review) + len(fix) + len(rerun) + len(gate)}
