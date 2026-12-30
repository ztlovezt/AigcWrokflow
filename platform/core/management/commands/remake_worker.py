"""常驻 worker 进程：R 链持久执行面（P1 交付 · 2026-11-22）。

**为什么需要独立进程入口（P1 agent 的问题 ⑥）**：P1 把「入队 → 领取 → 执行 → 写回」
做成了同步闭环，足以验证持久语义；但真实的长任务（ComfyUI 样片 22 分钟/单元、
MiniMax 2K 轮询）**不能占住 HTTP 请求**，必须由独立 worker 进程领走。

语义（与 `core/remake_runner.py` 完全同源，不另写一套）：
  · 领件：`claim_next_job(worker_id)` —— CAS 抢件 + 递增 fencing token + 租约；
  · 续租：心跳；租约过期则该 Attempt 作废（fencing 保证旧进程写不回）；
  · 写回：`commit(attempt, ...)` —— 必须校验 fencing token 为当前最大；
  · 外部副作用窗口：「已提交外部但本地未记 ID」一律进 RECONCILE_REQUIRED，
    **绝不自动重发**。

用法:
    python manage.py remake_worker                 # 前台常驻
    python manage.py remake_worker --once          # 领一件就退出（调试）
    python manage.py remake_worker --worker-id w2  # 指定 worker 身份
"""
from __future__ import annotations

import os
import signal
import time
from pathlib import Path

from django.core.management.base import BaseCommand

from core import remake_runner
from core.models import ExecutionAttempt, Outbox

DEFAULT_POLL_SEC = 2.0
DEFAULT_LEASE_SEC = 120
# 红队 H5：长任务需要续租；这里给出的是**心跳间隔**，租约时长在 remake_runner 里。
HEARTBEAT_DIVISOR = 3.0


class Command(BaseCommand):
    help = "R 链持久执行面 worker：领件 → 续租 → 执行 → 写回"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true",
                            help="只领一件执行完就退出（调试用）")
        parser.add_argument("--worker-id", default="",
                            help="worker 身份（默认用主机名+pid）")
        parser.add_argument("--poll-sec", type=float, default=DEFAULT_POLL_SEC)
        parser.add_argument("--max-seconds", type=float, default=0.0,
                            help="最长运行秒数（0 = 不限）")

    def handle(self, *args, **opts):
        import socket

        worker_id = opts.get("worker_id") or "%s-%d" % (socket.gethostname(), os.getpid())
        self.stdout.write("remake_worker 启动：worker_id=%s" % worker_id)

        stop = {"flag": False}

        def _sig(_signum, _frame):
            stop["flag"] = True
            self.stdout.write("收到停止信号，准备退出…")

        try:
            signal.signal(signal.SIGINT, _sig)
            signal.signal(signal.SIGTERM, _sig)
        except Exception:  # pragma: no cover —— Windows 上部分信号不可注册
            pass

        started = time.time()
        # worker 在场证明（R5 只经由 worker 执行，端点要能回答「有没有人来领」）
        try:
            from core import comfyui_runner
            comfyui_runner.write_worker_heartbeat(worker_id, jobs_done=0)
        except Exception as exc:  # noqa: BLE001
            self.stderr.write("写心跳失败：%s" % exc)
        jobs_done = 0
        while not stop["flag"]:
            attempt = None
            try:
                # 红队 H5：**回收过期租约**——否则 STARTING 态的 Attempt 永远卡住，
                # 没有自愈。（只重排「未提交外部」的；已可能创建的进 RECONCILE_REQUIRED。）
                try:
                    requeued = remake_runner.requeue_expired(worker_id)
                    if requeued:
                        self.stdout.write("回收过期租约 %d 条" % len(requeued))
                except Exception as exc:  # noqa: BLE001
                    self.stderr.write("回收过期租约失败：%s" % exc)
                attempt = remake_runner.claim_next_job(worker_id)
            except Exception as exc:  # noqa: BLE001 —— 单次失败不应打死 worker
                self.stderr.write("领件失败：%s: %s" % (type(exc).__name__, exc))
                time.sleep(opts["poll_sec"])
                continue

            if attempt is None:
                if opts.get("once"):
                    self.stdout.write("没有待领的作业，退出。")
                    return
                try:
                    comfyui_runner.write_worker_heartbeat(worker_id, jobs_done=jobs_done)
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(opts["poll_sec"])
                continue

            self.stdout.write("领到作业 %s（node=%s attempt=%d）"
                              % (attempt.job_key, attempt.node_key, attempt.attempt_no))
            # —— 作业准入（2026-12-01）——
            # 多 worker 实例 + 重复 Run 会让**同一条长拆解并发跑多遍**
            # （实测：同一 32 分钟视频被并发拆解 → CPU 100% / 内存 +10GB /
            #  机器持续升温）。执行前做两道准入：
            #   ① 并发上限：CPU 密集作业（DECOMPOSE）本机同时最多 N 条；
            #   ② 同源互斥 + 复用：同源已在拆 → 本作业**退回等待**；
            #      同源**已有成功拆解** → 直接复用产物，不拆第二遍。
            # 拿不到许可时**不失败、不丢弃**：放回队列，下一轮再试。
            if not self._admit(attempt):
                continue
            self._execute(attempt)
            jobs_done += 1
            try:
                comfyui_runner.write_worker_heartbeat(worker_id, jobs_done=jobs_done)
            except Exception:  # noqa: BLE001
                pass

            if opts.get("once"):
                return

            max_s = opts.get("max_seconds") or 0
            if max_s and (time.time() - started) > max_s:
                self.stdout.write("达到 --max-seconds，退出。")
                return

        self.stdout.write("worker 已停止。")
        try:
            comfyui_runner.clear_worker_heartbeat(worker_id)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------
    def _admit(self, attempt: ExecutionAttempt) -> bool:
        """**作业准入**（2026-12-01）：能不能现在开工。

        返回 True = 许可执行；False = 本轮**不做**（作业已被放回队列，下轮再试）。

        两道准入：
          ① **并发上限**：CPU 密集作业（DECOMPOSE）本机同时最多 N 条
             （默认 1）——多 worker 实例也不会把 CPU 打满。
          ② **同源互斥 + 复用**：同一源视频同时只允许一条拆解；且若同源
             **已有成功拆解**，直接复用那份产物（不拆第二遍）。
        """
        from django.conf import settings

        from core import job_admission

        root = Path(settings.WORKSPACE_ROOT)
        node_key = attempt.node_key
        run = attempt.run
        params = (run.params or {}) if run is not None else {}
        src_rel = str(params.get("source_path") or "")
        sha = job_admission.source_sha(root, src_rel) if src_rel else ""

        # ②-a 同源**已有成功拆解** → 复用产物（秒级完成，不占 CPU）
        if node_key == "DECOMPOSE" and sha:
            reuse = job_admission.find_reusable_breakdown(root, sha)
            if reuse:
                self.stdout.write(
                    "同源已有成功拆解（run#%s）→ 复用，不重拆：%s"
                    % (reuse["run_id"], reuse["breakdown_path"]))
                try:
                    p = dict(run.params or {})
                    p["breakdown_path"] = reuse["breakdown_path"]
                    p["breakdown_reused_from_run"] = reuse["run_id"]
                    run.params = p
                    run.save(update_fields=["params", "updated_at"])
                    # 作业直接成功：产物已存在，R1 会用它
                    remake_runner.commit(attempt, state=ExecutionAttempt.State.SUCCEEDED,
                                        error="")
                    self.stdout.write("作业以「复用同源拆解」完成")
                    return False
                except Exception as exc:  # noqa: BLE001 —— 复用失败就照常拆
                    self.stderr.write("复用同源拆解失败，改照常拆解：%s" % exc)

        adm = job_admission.Admission(root, node_key=node_key,
                                      worker_id=str(attempt.lease_owner or ""),
                                      source_sha=sha)
        limit = int(os.environ.get("REMAKE_MAX_CONCURRENT_DECOMPOSE",
                                    job_admission.DEFAULT_MAX_CONCURRENT_DECOMPOSE))
        if not adm.acquire_slot(limit):
            self.stdout.write("并发上限已满（本机同时最多 %d 条 %s）→ 本作业退回等待"
                              % (limit, node_key))
            self._return_to_queue(attempt, "admission_slot_busy")
            return False
        if node_key == "DECOMPOSE" and sha and not adm.acquire_source_lock():
            adm.release()
            self.stdout.write("同源视频已在拆解 → 本作业退回等待（不并发拆同一视频）")
            self._return_to_queue(attempt, "admission_source_busy")
            return False
        # 许可随 attempt 走，执行完释放
        setattr(attempt, "_admission", adm)
        return True

    def _return_to_queue(self, attempt: ExecutionAttempt, reason: str) -> None:
        """把作业**放回队列**等待下一轮（不是失败，也不是丢弃）。

        「拿不到许可就失败」会把作业永久作废；「拿不到就丢弃」会丢件；
        放回队列才是正确语义：下一轮、或别的 worker、或用户重启后再来。
        """
        try:
            attempt.state = ExecutionAttempt.State.QUEUED
            attempt.lease_owner = ""          # NOT NULL 列：置空串而非 None
            attempt.lease_expires_at = None
            attempt.error = "等待准入：%s" % reason
            attempt.save(update_fields=["state", "lease_owner", "lease_expires_at",
                                       "error", "updated_at"])
            row = Outbox.objects.filter(job_key=attempt.job_key).first()
            if row is not None:
                row.state = Outbox.State.PENDING
                row.save(update_fields=["state"])
        except Exception as exc:  # noqa: BLE001 —— 放回失败也别打死 worker
            self.stderr.write("作业退回队列失败：%s" % exc)

    # ------------------------------------------------------------------
    def _execute(self, attempt: ExecutionAttempt):
        """执行一个 Attempt 的节点体。

        红队 S2：**必须真正执行**——此前对 R0–R4 直接 `commit(SUCCEEDED)`，
        造成「Attempt 成功但产物 0 个、节点仍 PENDING」的假 PASS。

        现在：
          · R0–R4：调用 `remake_views` 的节点体执行器（与同步闭环同一条路径），
            执行完再按**实际产物**判定成败——没有产物不许写 SUCCEEDED；
          · R5+（样片 / 付费）：属 P2/P4，**一律不执行**，标 RECONCILE_REQUIRED。
            「服务不可用」必须显式失败，不能被当成「已完成」。
        """
        from core import remake_views

        node_key = attempt.node_key
        # 准入许可在**执行结束（含异常）后释放**——否则一次崩溃会让
        # 本机的并发名额/同源锁永久占着（进程死了锁还在）。
        try:
            self._execute_body(attempt, node_key)
        finally:
            adm = getattr(attempt, "_admission", None)
            if adm is not None:
                try:
                    adm.release()
                except Exception:  # noqa: BLE001
                    pass
                setattr(attempt, "_admission", None)

    def _execute_body(self, attempt: ExecutionAttempt, node_key: str):
        """执行节点体本体（准入锁的释放由 `_execute` 负责）。"""
        from core import remake_views

        if node_key == "DECOMPOSE":
            # P-②：事实基准一键拆解 —— 由常驻 worker 执行（不自带线程）
            self._execute_decompose(attempt)
            return
        if node_key in ("R0", "R1", "R2", "R3", "R4", "R5"):
            # 红队 H5：**长任务期间续租**——LEASE_SECONDS 默认 120s，
            # 而 P2 的 ComfyUI 单单元约 22 分钟，不续租必然写不回。
            stop_beat = {"flag": False}

            def _beat():
                while not stop_beat["flag"]:
                    if not remake_runner.heartbeat(attempt):
                        break
                    time.sleep(remake_runner.lease_seconds_for(node_key) / HEARTBEAT_DIVISOR)

            import threading
            t = threading.Thread(target=_beat, daemon=True)
            t.start()
            if node_key == "R5":
                # 节点状态：端点只入队（PENDING）→ worker 领件时转 RUNNING
                self._node_transition(attempt, "start_ok")
            try:
                ctx = remake_views._ctx_for(attempt)
                result = remake_views._execute(node_key, ctx)
            except Exception as exc:  # noqa: BLE001 —— 执行异常必须留痕
                stop_beat["flag"] = True
                remake_runner.commit(attempt, state=ExecutionAttempt.State.FAILED,
                                     error="%s: %s" % (type(exc).__name__, exc))
                self.stderr.write("执行失败 %s：%s" % (node_key, exc))
                return
            finally:
                stop_beat["flag"] = True
            # **节点 progress 写回**（2026-11-28 修正）：
            # 同步路径（`_start_node_impl`）会把节点体的 result.progress 写回节点；
            # **worker 路径不走那里** → 节点体算出来的东西（样片清单、质检结论、
            # 草稿哈希、gate_target_hash）**全部丢失**。
            # 实测：R5 出片成功、Attempt SUCCEEDED，但节点 progress 里
            # `sample_units` 为空、受管目录无产物登记 → 「跑完了但什么都没留下」。
            # 这里补上与同步路径**同源**的写回。
            node = attempt.node or attempt.run.nodes.filter(node_key=node_key).first()
            if node is not None:
                try:
                    prog = dict(node.progress or {})
                    prog.update(result.get("progress") or {})
                    if result.get("gate"):
                        prog["gate_target_hash"] = result.get("gate_target_hash") or ""
                    node.progress = prog
                    node.save(update_fields=["progress", "updated_at"])
                except Exception as exc:  # noqa: BLE001
                    self.stderr.write("节点 progress 写回失败 %s：%s" % (node_key, exc))
            # **产物门**：没有产出就不算成功（假 PASS 的根因）
            produced = bool(result.get("artifacts")) or bool(
                (result.get("progress") or {}).get("reference_bindings"))
            if node_key == "R5":
                # 样片的产物门 = **产物真的登记进 Artifact 表**（不只是「跑完了」）
                produced = self._r5_artifacts_registered(attempt)
            if not produced:
                remake_runner.commit(
                    attempt, state=ExecutionAttempt.State.FAILED,
                    error="节点 %s 未产出任何产物，不予记成功" % node_key)
                self.stderr.write("无产物 → 记失败：%s" % node_key)
                self._node_transition(attempt, "error", "no_artifact",
                                      "未产出任何产物，不予记成功")
                return
            remake_runner.commit(attempt, state=ExecutionAttempt.State.SUCCEEDED, error="")
            if node_key == "R5":
                # 节点 DONE 的前提：**本次 R5 的所有单元作业都跑完了**
                self._r5_finish_node_if_all_done(attempt)
            else:
                self._node_transition(attempt, "success")
            return

        reason = ("节点 %s 的执行体属 P4（付费调用），当前版本未实现；"
                  "且所需外部服务（API Key）尚未就绪" % node_key)
        attempt.error = reason
        attempt.state = ExecutionAttempt.State.RECONCILE_REQUIRED
        attempt.save(update_fields=["error", "state", "updated_at"])
        self.stderr.write("不执行：%s" % reason)

    def _execute_decompose(self, attempt) -> None:
        """DECOMPOSE 节点（事实基准一键拆解，P-②）——**由常驻 worker 执行**。

        **为什么必须走 worker 而不是自带线程**（Lead 裁决 2026-11-26）：
        自带后台线程的执行器在**进程重启后丢内存态**——outbox 里的 PENDING 作业
        还在，但没人知道它跑到哪一步；`requeue_expired` 虽能重排，却丢掉了
        「已跑了一半」的进度信息，且**子进程可能还在跑**（孤儿进程占 GPU/CPU）。
        走常驻 worker 后：作业状态在库里、租约与心跳由 worker 统一管、
        重启后 `requeue_expired` 能安全重排。

        记账与租约口径**完全复用** `remake_runner`（outbox / Attempt /
        lease / fencing），与 R0–R5 同一套。
        """
        from core import remake_decompose

        node_key = attempt.node_key
        # 租约续期：拆解是分钟级（切镜 + ASR + OCR + VLM 逐镜判定），
        # 而 LEASE_SECONDS 只有 120s——不续租，最后的 commit 会被判
        # 「lease lost：拒绝写回」，于是**产物明明产出了，Attempt 却停在 STARTING**
        # （实测踩过）。心跳口径与 R5 一致。
        stop_beat = {"flag": False}

        def _beat():
            while not stop_beat["flag"]:
                try:
                    if not remake_runner.heartbeat(attempt):
                        break
                except Exception as exc:  # noqa: BLE001 —— 心跳失败**记录**并停续租
                    # 2026-12-06（P3-11）：此前不捕获异常 → 线程直接死掉并往 stderr
                    # 打未捕获异常栈，与真实失败混在一起干扰判读。未捕获异常本来就会
                    # 终止该线程，故「记录 + 退出循环」与原行为**等价**（心跳停止续租
                    # → 租约到期 → commit 被 fencing 拒绝）；区别只是真实写库错误
                    # **进日志可见**，不再淹没在 stderr 噪声里。
                    remake_runner.logger.warning(
                        "remake-worker 心跳续租失败，停止心跳：%s: %s",
                        type(exc).__name__, exc)
                    break
                time.sleep(remake_runner.lease_seconds_for(node_key) / HEARTBEAT_DIVISOR)

        import threading
        beat = None
        if not remake_runner.under_test_runner():
            beat = threading.Thread(target=_beat, daemon=True)
            beat.start()
        else:
            # 测试期不启动心跳：租约在测试中无意义，而独立连接会与测试事务争锁。
            remake_runner.logger.debug(
                "测试运行器下不启动 remake-worker 心跳（避免 database table is locked 噪声）")
        try:
            result = remake_decompose.run_decompose(
                attempt.run,
                use_vlm=bool((attempt.heal or {}).get("use_vlm", True)),
                apply_review=bool((attempt.heal or {}).get("apply_review", True)))
        except Exception as exc:  # noqa: BLE001 —— 执行异常必须留痕
            stop_beat["flag"] = True
            self._write_heal(attempt, reason_code="decompose_failed",
                             reason_text="%s: %s" % (type(exc).__name__, exc))
            remake_runner.commit(attempt, state=ExecutionAttempt.State.FAILED,
                                 error="%s: %s" % (type(exc).__name__, exc))
            self.stderr.write("拆解失败 %s：%s" % (node_key, exc))
            self._advance_after_decompose(attempt)
            return
        finally:
            stop_beat["flag"] = True

        breakdown_rel = (result or {}).get("breakdown_path") or ""
        if not breakdown_rel:
            self._write_heal(attempt, reason_code="decompose_no_output",
                             reason_text="拆解未产出 breakdown.json")
            remake_runner.commit(attempt, state=ExecutionAttempt.State.FAILED,
                                 error="拆解未产出 breakdown.json")
            self.stderr.write("拆解无产物 → 记失败")
            self._advance_after_decompose(attempt)
            return
        # **产物信息必须写进 heal 段**（2026-11-27 实测修复）：
        # worker 路径此前只 commit 状态，不写 heal → `decompose/status` 的
        # `breakdown_path / breakdown_sha256 / shots / vlm_descriptions` 全为 None，
        # 界面拿不到产物事实（自带线程路径 `_Executor._run` 一直有写）。
        # 两条执行路径必须写同一份 heal 段，否则「同一件事两种呈现」。
        heal = dict(attempt.heal or {})
        heal.update({
            "breakdown_path": (result or {}).get("breakdown_path"),
            "breakdown_sha256": (result or {}).get("breakdown_sha256"),
            "review_tasks_path": (result or {}).get("review_tasks_path"),
            "shots": (result or {}).get("shots"),
            "vlm_descriptions": (result or {}).get("vlm_descriptions"),
            "vlm_mode": (result or {}).get("vlm_mode"),
            "verdict": (result or {}).get("verdict"),
            "apply_review": (result or {}).get("apply_review"),
            "log": (result or {}).get("log") or [],
        })
        attempt.heal = heal
        attempt.save(update_fields=["heal", "updated_at"])
        remake_runner.commit(attempt, state=ExecutionAttempt.State.SUCCEEDED, error="")
        self.stdout.write("拆解完成：%s" % breakdown_rel)
        self._advance_after_decompose(attempt)

    def _write_heal(self, attempt, **fields) -> None:
        """把原因码/产物信息写进 Attempt 的 heal 段（拆解状态的事实来源）。

        `ExecutionAttempt` **没有** reason_code / reason_text 字段（那两个在 NodeTask 上），
        拆解的原因码与产物事实都放在 heal 段——**自带线程路径与 worker 路径必须一致**，
        否则同一个失败在两处呈现不同。
        """
        heal = dict(attempt.heal or {})
        heal.update({k: v for k, v in fields.items() if v is not None})
        attempt.heal = heal
        attempt.save(update_fields=["heal", "updated_at"])

    def _advance_after_decompose(self, attempt) -> None:
        """方案 A：拆解终态后由后端推进下一步（成功→R1，失败→HALTED）。"""
        from core import remake_orchestration

        run = attempt.run
        if not getattr(run, "orchestration", None):
            return  # 没有编排态的 Run：零影响
        run.refresh_from_db(fields=["orchestration", "params"])
        remake_orchestration.advance(run)

    # ------------------------------------------------------------------
    def _r5_finish_node_if_all_done(self, attempt) -> None:
        """R5 节点：所有单元作业都跑完 → 节点 DONE（否则保持 RUNNING）。

        口径：看 **outbox 行**（端点一次把 N 个单元都入队了），再按 job_key
        找到对应 Attempt —— DISPATCHED 的行不代表跑完了（outbox 没有「已完成」
        态），得看 Attempt 是否已终态。
        """
        from core.models import ExecutionAttempt, Outbox
        pending = 0
        for row in Outbox.objects.filter(run=attempt.run, node_key="R5"):
            if row.state == Outbox.State.PENDING:
                pending += 1
                continue
            att = ExecutionAttempt.objects.filter(job_key=row.job_key).order_by("-id").first()
            if att is None or att.state not in remake_runner.TERMINAL_STATES:
                pending += 1
        if pending:
            self.stdout.write("R5 还有 %d 个单元作业未完成 → 节点保持 RUNNING" % pending)
            return
        self._node_transition(attempt, "success")

    def _r5_artifacts_registered(self, attempt) -> bool:
        """R5 的产物门：样片视频**真的登记进 Artifact 表**（且属于本次 attempt）。

        Lead 口径（2026-11-22）：attempt 的终态必须**与样片产物登记绑定**——
        「跑完了」不等于「产物在案」。
        """
        from core.models import Artifact
        for art in Artifact.objects.filter(run=attempt.run, type="sample_video"):
            if int((art.meta or {}).get("attempt_id") or 0) == int(attempt.id):
                return True
        return False

    def _node_transition(self, attempt, event: str, reason_code: str = "",
                         reason_text: str = "") -> None:
        """R5 的**节点**状态迁移（worker 路径独有）。

        端点只入队、不执行 → 节点不在端点里迁移；于是 worker 负责
        PENDING → RUNNING → DONE/FAILED。**只对 R5 做**（R0–R4 的节点状态
        由端点内联路径负责，动它会改变 P1 既有行为）。
        """
        if attempt.node_key != "R5":
            return
        from core import statemachine
        node = attempt.node
        if node is None:
            return
        try:
            statemachine.transition(node, event, reason_code=reason_code,
                                    reason_text=reason_text)
        except Exception as exc:  # noqa: BLE001 —— 节点迁移失败不能带崩 worker
            self.stderr.write("节点状态迁移失败 %s：%s" % (event, exc))
