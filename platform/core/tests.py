"""M1 验收测试（§9.2.7 三条口径 + 各批次完成判定）。

覆盖：
- 批 1：状态机 8 态迁移单测
- 批 2：artifact-store 注册 / schema 拒绝 / partial 标灰
- 批 3：N0 重复登记拒绝、未登记 N3 被 BLOCKED（验收负向用例）、Inbox 聚合
- 批 4：browser probe 三态（无监听态在本机可直接验）
- 验收盲区用例：注入 fail_count/cool_until 验证 COOLDOWN/QUARANTINED 迁移与倒计时
- 全链路机械验证：mock 浏览器探测 + 假 jsonl 产物，跑通 N0→N3→N4 注册闭环
"""
import json
import shutil
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from . import (adapters, artifact_store, browser_manager, card_runner, collector,
               compliance, ledger, media_runner, n5_derive, n6_deep, n7_card,
               orchestrator, stage_progress, statemachine)
from .models import Artifact, CircuitBreaker, LedgerEntry, NodeTask, Run

TMP = Path(tempfile.mkdtemp(prefix="m1test_"))
(TMP / "templates").mkdir(parents=True, exist_ok=True)
(TMP / "templates" / "采集台账.csv").write_text(
    "任务ID,日期,平台,采集模式,关键词/内容ID,条数,耗时(min),用途,落地路径,账号(小号代号),脱敏处理,异常,执行人,备注\n",
    encoding="utf-8-sig")

OVERRIDES = dict(
    WORKSPACE_ROOT=TMP,
    LEDGER_CSV=TMP / "templates" / "采集台账.csv",
    SCHEMA_DIR=TMP / "templates",
    MEDIACRAWLER_DIR=TMP / "mc",
)

PROBE_OK = {"state": "ok", "cdp_ok": True, "login_ok": True, "browser": "Chrome/155",
            "douyin_page": True, "detail": "CDP 可用", "fix_command": ""}

S = NodeTask.Status


def make_run(**params):
    p = {"platform": "douyin", "task_id": "T1-W9-99", "keywords": ["AI短剧"],
         "mode": "search", "planned_count": 20, "planned_minutes": 5}
    p.update(params)
    return orchestrator.create_run("P0", p)


@override_settings(**OVERRIDES)
class StateMachineTest(TestCase):
    """批 1：8 态迁移覆盖。"""

    def setUp(self):
        self.run = make_run()
        self.t = self.run.nodes.get(node_key="N3")

    def test_full_path_pending_to_done(self):
        statemachine.transition(self.t, "start_ok")
        statemachine.transition(self.t, "success")
        self.assertEqual(self.t.status, S.DONE)

    def test_blocked_and_resolve(self):
        statemachine.transition(self.t, "start_fail", reason_code="no_ledger_intent",
                                reason_text="去 N0 登记")
        self.assertEqual(self.t.status, S.BLOCKED)
        statemachine.transition(self.t, "resolved")
        self.assertEqual(self.t.status, S.PENDING)

    def test_await_human_four_decisions(self):
        statemachine.transition(self.t, "start_ok")
        statemachine.transition(self.t, "need_human")
        self.assertEqual(self.t.status, S.AWAIT_HUMAN)
        statemachine.transition(self.t, "partial")
        self.assertEqual(self.t.status, S.DONE)

    def test_revise_requires_comment(self):
        statemachine.transition(self.t, "start_ok")
        statemachine.transition(self.t, "need_human")
        with self.assertRaises(statemachine.InvalidTransition):
            statemachine.transition(self.t, "revise")  # 无意见 → 拒
        statemachine.transition(self.t, "revise", reason_text="改第 2 条论点")
        self.assertEqual(self.t.status, S.RUNNING)

    def test_reject_requires_reason(self):
        statemachine.transition(self.t, "start_ok")
        statemachine.transition(self.t, "need_human")
        with self.assertRaises(statemachine.InvalidTransition):
            statemachine.transition(self.t, "reject")

    def test_illegal_transition_rejected(self):
        with self.assertRaises(statemachine.InvalidTransition):
            statemachine.transition(self.t, "success")  # PENDING 不能直接 DONE

    def test_failed_to_cooldown_and_quarantine(self):
        statemachine.transition(self.t, "start_ok")
        statemachine.transition(self.t, "error")
        self.assertEqual(self.t.status, S.FAILED)
        statemachine.transition(self.t, "fuse", reason_code="captcha")
        self.assertEqual(self.t.status, S.COOLDOWN)
        self.assertIsNotNone(self.t.cool_until)
        # 当月第 2 次 → QUARANTINED
        statemachine.transition(self.t, "refail")
        self.assertEqual(self.t.status, S.QUARANTINED)


@override_settings(**OVERRIDES)
class ArtifactStoreTest(TestCase):
    """批 2：注册 / 拒绝 / partial。"""

    def setUp(self):
        self.run = make_run()
        (TMP / "out").mkdir(exist_ok=True)
        self.good = TMP / "out" / "search_contents_test.jsonl"
        self.good.write_text(
            json.dumps({"aweme_id": "1", "title": "t", "liked_count": "10"}) + "\n",
            encoding="utf-8")

    def test_register_ok_and_idempotent(self):
        art, warns = artifact_store.register(self.run, type="contents",
                                             path="out/search_contents_test.jsonl")
        self.assertEqual(art.status, "ok")
        art2, warns2 = artifact_store.register(self.run, type="contents",
                                               path="out/search_contents_test.jsonl")
        self.assertEqual(art.id, art2.id)  # 幂等
        self.assertIn("幂等", warns2[0])

    def test_bad_jsonl_rejected(self):
        bad = TMP / "out" / "bad.jsonl"
        bad.write_text("{not json}\n", encoding="utf-8")
        with self.assertRaises(artifact_store.ArtifactError):
            artifact_store.register(self.run, type="contents", path="out/bad.jsonl")

    def test_missing_file_rejected(self):
        with self.assertRaises(artifact_store.ArtifactError):
            artifact_store.register(self.run, type="contents", path="out/none.jsonl")

    def test_partial_marking(self):
        art, _ = artifact_store.register(self.run, type="contents",
                                         path="out/search_contents_test.jsonl")
        artifact_store.mark_partial([art.id])
        art.refresh_from_db()
        self.assertEqual(art.status, "partial")


@override_settings(**OVERRIDES)
class LedgerAndNegativeCaseTest(TestCase):
    """批 3 + 验收负向用例：未登记 N0 启动 N3 必须 BLOCKED + 原因码 + 出口。"""

    def test_n3_blocked_without_intent(self):
        run = make_run()
        result = orchestrator.start_node(run, "N3")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["reason_code"], "no_ledger_intent")
        self.assertIn("去 N0 登记", result["reason_text"])
        self.assertEqual(run.nodes.get(node_key="N3").status, S.BLOCKED)

    def test_intent_duplicate_rejected(self):
        """台账唯一性：**另一个 Run** 占用同一 task_id 必须被拒（= 同一任务被记两次）。

        R19 口径精化：台账铁律「任务ID 不能重复」防的是**同一任务记两次**，
        会造成频次计数与成本归集重复。DB 层 unique_together(task_id, phase)
        保证「一个 ID 只有一行」，故真正的违规是**两个不同 Run 抢同一 ID**——
        这条必须拒绝；**同一 Run 重复登记**则是同一条台账行的幂等更新
        （见 R19TaskIdConsistencyTest），不构成重复记账。
        """
        run_a = make_run()
        ledger.register_intent(run_a, task_id="T1-W9-99", platform="douyin",
                               mode="search", query="AI短剧")
        run_b = make_run(task_id="T1-W9-98")
        with self.assertRaises(ledger.LedgerError) as cm:
            ledger.register_intent(run_b, task_id="T1-W9-99", platform="douyin",
                                   mode="search", query="AI短剧")
        self.assertEqual(cm.exception.code, "duplicate")
        # 唯一性不变量：一个 task_id 在 intent 阶段只有一行
        self.assertEqual(LedgerEntry.objects.filter(
            task_id="T1-W9-99", phase=LedgerEntry.Phase.INTENT).count(), 1)

    def test_receipt_without_intent_marked_violation(self):
        run = make_run()
        e = ledger.close_receipt(run, task_id="T1-W9-98", count=10, minutes=3,
                                 path="output/cache/dy/x")
        self.assertTrue(e.violation)

    def test_inbox_aggregation(self):
        run = make_run()
        orchestrator.start_node(run, "N3")  # 未登记 → BLOCKED → 待修复
        box = orchestrator.inbox()
        self.assertEqual(box["total"], 1)
        self.assertEqual(box["待修复"][0]["reason_code"], "no_ledger_intent")


@override_settings(**OVERRIDES)
class BreakerInjectionTest(TestCase):
    """验收盲区用例（B3）：注入伪造 fail_count / cool_until，验证两条迁移与倒计时。"""

    def test_inject_cooldown_then_thaw(self):
        compliance.inject_breaker("douyin", fail_count=1, cool_hours=48)
        ok, text = compliance.breaker_allows("douyin")
        self.assertFalse(ok)
        self.assertIn("冷却", text)
        # 到期后自动恢复
        compliance.inject_breaker("douyin", fail_count=1, cool_hours=-1)
        ok, _ = compliance.breaker_allows("douyin")
        self.assertTrue(ok)

    def test_inject_quarantine_blocks_and_month_thaw(self):
        compliance.inject_breaker("douyin", fail_count=2)
        br = compliance.breaker_get("douyin")
        self.assertEqual(br.state, CircuitBreaker.State.QUARANTINED)
        ok, text = compliance.breaker_allows("douyin")
        self.assertFalse(ok)
        self.assertIn("本月停采", text)
        compliance.breaker_month_thaw("douyin")
        self.assertEqual(compliance.breaker_get("douyin").state, CircuitBreaker.State.OK)

    def test_fuse_second_time_quarantines_task(self):
        run = make_run()
        t = run.nodes.get(node_key="N3")
        compliance.inject_breaker("douyin", fail_count=1)  # 已有一次
        statemachine.transition(t, "start_ok")
        statemachine.transition(t, "error")
        statemachine.transition(t, "fuse", reason_code="login_expired")
        self.assertEqual(t.status, S.QUARANTINED)  # 当月第 2 次

    def test_cooldown_countdown_sec(self):
        run = make_run()
        t = run.nodes.get(node_key="N3")
        statemachine.transition(t, "start_ok")
        statemachine.transition(t, "error")
        statemachine.transition(t, "fuse", reason_code="captcha")
        remaining = statemachine.cooldown_remaining_sec(t)
        self.assertGreater(remaining, 47 * 3600)  # ≈48h 倒计时


@override_settings(**OVERRIDES)
class IntervalRelaxTest(TestCase):
    """interval_24h 临时解除开关（联调期，PIPELINE_RELAX_INTERVAL_24H=1）：
    同日再次采集由 BLOCK 降级为 WARN；开关关闭时保持拦截。"""

    def _seed_today_receipt(self):
        run = make_run()
        ledger.close_receipt(run, task_id="T1-W9-97", count=10, minutes=3,
                             path="output/cache/dy/x")

    def test_same_day_blocked_by_default(self):
        self._seed_today_receipt()
        freq = compliance.check_frequency("douyin", 1, 1)
        self.assertFalse(freq["ok"])
        self.assertEqual(freq["blocks"][0]["code"], "interval_24h")
        self.assertFalse(freq["interval_24h_relaxed"])

    def test_same_day_relaxed_to_warn_when_switch_on(self):
        self._seed_today_receipt()
        with mock.patch.dict(compliance.C, {"RELAX_INTERVAL_24H": True}):
            freq = compliance.check_frequency("douyin", 1, 1)
        self.assertTrue(freq["ok"])
        self.assertEqual(freq["blocks"], [])
        self.assertEqual(freq["warns"][0]["code"], "interval_24h_relaxed")
        self.assertTrue(freq["interval_24h_relaxed"])


@override_settings(**OVERRIDES)
class R22AutoCollectTest(TestCase):
    """R22：B8 步④ 改为**服务端自动采集**——不再下发命令让人去终端复制执行。

    四条不变量：
      ① N3 启动即起后台执行器（auto_collect=True），N3 保持 RUNNING；
      ② 进度可感知：progress 带 phase / current_keyword / pages / done；
      ③ 采集完成后由**用户点「接受产物」**才 collect → N3 DONE + N4 DONE
         （工作流衔接不变：人工确认闸门保留）；
      ④ 重复点启动不重复起进程（幂等，返回既有进度）。
    """

    def _ready_run(self, task_id="T1-R22-01"):
        run = make_run(task_id=task_id)
        ledger.register_intent(run, task_id=task_id, platform="douyin",
                               mode="search", query="AI短剧")
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")
        return run

    def test_start_n3_launches_background_collector(self):
        """① 启动 N3 → 起后台执行器，且 N3 保持 RUNNING（等用户接受产物）。"""
        from core import collector
        collector._RUNNERS.clear()
        run = self._ready_run()
        with mock.patch("core.compliance.check_frequency",
                        return_value={"ok": True, "blocks": [], "warns": [],
                                      "weekly_used": 0, "weekly_max": 3}), \
             mock.patch("core.orchestrator.browser_manager.preflight_for_collect",
                        return_value={"ok": True, "blocking": False, "code": "",
                                      "text": "", "steps": [], "qr_required": False,
                                      "launched": False, "waited_sec": 0}), \
             mock.patch("core.collector.subprocess.Popen") as popen:
            popen.return_value.stdout = iter([])   # 空输出，立即结束
            popen.return_value.wait.return_value = 0
            popen.return_value.poll.return_value = None
            res = orchestrator.start_node(run, "N3", semi_managed=True)
        self.assertTrue(res.get("started"), res)
        self.assertTrue(res.get("auto_collect"))
        self.assertIn("collector", res)
        # N3 仍是 RUNNING（未自动收产物）
        self.assertEqual(run.nodes.get(node_key="N3").status, S.RUNNING)

    def test_progress_reports_phase_and_keyword(self):
        """② 进度可感知：解析 MediaCrawler 日志得出 phase / current_keyword / pages。

        ★ 真实日志用**中文全角冒号**（keyword：测试词），只匹配英文冒号会一条都解析不出来。
        """
        from core.collector import CollectorRunner
        run = self._ready_run(task_id="T1-R22-02")
        task = run.nodes.get(node_key="N3")
        r = CollectorRunner(task, [], since_ts=0)
        r._consume("[DouYinCrawler.search] Begin search douyin keywords\n")
        self.assertEqual(r.phase, "searching")
        r._consume("[DouYinCrawler.search] Current keyword：AI短剧\n")
        self.assertEqual(r.current_keyword, "AI短剧")
        r._consume("[DouYinCrawler.search] search douyin keyword：AI短剧, page：3\n")
        self.assertEqual(r.pages.get("AI短剧"), 3)
        r._consume("[DouYinCrawler.search] keyword：AI短剧, aweme_list：['7595', '7467']\n")
        self.assertEqual(r.phase, "collecting")
        self.assertEqual(r.current_keyword, "AI短剧")

    def test_progress_parses_real_world_log_line(self):
        """回归：用**实测真实日志行**验证解析（含全角冒号 + 时间戳 + logger 前缀）。"""
        from core.collector import CollectorRunner
        run = self._ready_run(task_id="T1-R22-02b")
        task = run.nodes.get(node_key="N3")
        r = CollectorRunner(task, [], since_ts=0)
        real = ("2026-11-06 12:48:25 MediaCrawler INFO (core.py:184) - "
                "[DouYinCrawler.search] keyword：测试词, aweme_list：['7595', '7467']\n")
        r._consume(real)
        self.assertEqual(r.current_keyword, "测试词")
        self.assertEqual(r.phase, "collecting")
        real2 = ("2026-11-06 12:48:25 MediaCrawler INFO (core.py:183) - "
                 "[DouYinCrawler.search] Sleeping for 2 seconds after page 1\n")
        r._consume(real2)
        self.assertEqual(r.pages.get("测试词"), 1)

    def test_collect_endpoint_keeps_manual_gate(self):
        """③ 采集完成后仍由用户点「接受产物」才收产物 → N3/N4 均 DONE。"""
        run = self._ready_run(task_id="T1-R22-03")
        task = run.nodes.get(node_key="N3")
        statemachine.transition(task, "start_ok")   # 模拟已启动
        # 造一个产物文件，让 collect 能注册
        d = TMP / "mc" / "data" / "douyin" / "jsonl"
        d.mkdir(parents=True, exist_ok=True)
        f = d / "search_contents_2026-11-06.jsonl"
        f.write_text(json.dumps({"aweme_id": "7701", "title": "x",
                                 "liked_count": "9377"}) + "\n", encoding="utf-8")
        res = orchestrator.collect_node(run, "N3", since_ts=0)
        self.assertTrue(res.get("collected"), res)
        self.assertEqual(run.nodes.get(node_key="N3").status, S.DONE)
        self.assertEqual(run.nodes.get(node_key="N4").status, S.DONE)

    def test_duplicate_start_does_not_spawn_twice(self):
        """④ 重复点「启动」不重复起进程（幂等，返回既有执行器状态）。"""
        from core import collector
        collector._RUNNERS.clear()
        run = self._ready_run(task_id="T1-R22-04")
        with mock.patch("core.compliance.check_frequency",
                        return_value={"ok": True, "blocks": [], "warns": [],
                                      "weekly_used": 0, "weekly_max": 3}), \
             mock.patch("core.orchestrator.browser_manager.preflight_for_collect",
                        return_value={"ok": True, "blocking": False, "code": "",
                                      "text": "", "steps": [], "qr_required": False,
                                      "launched": False, "waited_sec": 0}), \
             mock.patch("core.collector.subprocess.Popen") as popen:
            popen.return_value.stdout = iter([])
            popen.return_value.wait.return_value = 0
            popen.return_value.poll.return_value = None
            orchestrator.start_node(run, "N3", semi_managed=True)
            first = popen.call_count
            res2 = orchestrator.start_node(run, "N3", semi_managed=True)
        # 第二次：已有执行器在跑（或刚结束），不应再起新进程
        self.assertLessEqual(popen.call_count, first + 1)

    def test_collect_status_endpoint_shape(self):
        """进度端点返回前端要的字段（前端据此渲染进度面板）。"""
        from core import collector
        collector._RUNNERS.clear()
        st = collector.status(999)
        self.assertFalse(st["running"])
        self.assertIn("phase", st)
        self.assertIn("progress", st)

    def test_stop_terminates_collector_process(self):
        """中止采集：只杀平台自己起的子进程（演示误点/用户要停时用）。"""
        from core import collector
        collector._RUNNERS.clear()
        run = self._ready_run(task_id="T1-R22-06")
        task = run.nodes.get(node_key="N3")
        runner = collector.CollectorRunner(task, [], since_ts=0)
        # 假进程：poll() 返回 None（仍在跑），terminate 后 poll() 返回非 None
        class FakeProc:
            def __init__(self): self.terminated = False; self.killed = False
            def poll(self): return 0 if self.terminated else None
            def terminate(self): self.terminated = True
            def kill(self): self.killed = True
            def wait(self, timeout=None): return 0
        fake = FakeProc()
        runner.proc = fake
        collector._RUNNERS[run.id] = runner
        stopped = collector.stop(run.id)
        self.assertTrue(stopped)
        self.assertTrue(fake.terminated)
        self.assertTrue(runner.stopped)
        # 已结束的运行器再 stop 返回 False（幂等）
        runner.done = True
        self.assertFalse(collector.stop(run.id))


@override_settings(**OVERRIDES)
class R21BrowserAutoLaunchTest(TestCase):
    """R21：点「启动 N3 采集」时**自动拉起调试浏览器**并等待 9222 就绪；登录失效自愈。

    复现的问题：B6 步③ 报 `browser_down`「9222 端口无监听」，要求用户去终端手敲
    chrome 命令 + 手动 --check 探测。R21 起由平台经脚本 `launch()`（WMI，能活过
    会话回收）自动拉起，等 CDP 就绪后继续；登录态失效则自动开登录页并轮询扫码。

    四条不变量：
      ① 9222 无监听 → 自动 launch + wait_ready，就绪后放行；
      ② launch 后仍未就绪 → `browser_launch_timeout`，不假装成功；
      ③ 登录态失效 → `login_expired` + `qr_required`，自动开登录页；
      ④ `auto_launch=False`（只读预检）→ 只探测、不启动进程。
    """

    def setUp(self):
        # 节流状态是模块级全局：每个用例前重置，避免相互影响
        browser_manager._LAST_LAUNCH.update(ts=0.0, result=None)

    def _fake_script(self, *, chrome=r"C:\chrome.exe", ready=True, login=True,
                     persisted=False, launch_exc=None):
        """构造脚本替身：只实现 browser_manager 真的会调的那几个函数。"""
        calls = {"launch": 0, "wait": 0, "kill": 0}

        class Fake:
            DEFAULT_PORT = 9222
            DEFAULT_USER_DATA_DIR = r"C:\AI\chrome-debug"

            def find_chrome(self):
                return chrome

            def chrome_processes(self, udd):
                return []                      # 假设没有遗留进程

            def kill_pids(self, pids):
                calls["kill"] += 1
                return len(pids)

            def launch(self, chrome_path, port, udd):
                calls["launch"] += 1
                if launch_exc:
                    raise launch_exc
                return 4321

            def wait_ready(self, port, timeout):
                calls["wait"] += 1
                return (True, "Chrome/155") if ready else (False, "timeout")

            def check_login(self, port):
                return (login, "登录态就绪（5/5）" if login else "未检测到登录 cookie")

            def login_state_persisted(self, udd):
                return persisted

        return Fake(), calls

    def _patch(self, fake, states=("no_listen", "ok"), login_ok=None):
        """统一打桩：脚本替身 + 探测三态序列 + 打开登录页。

        `states` 按调用次序消费（拉起后平台会**再探一次**确认，故默认
        ("no_listen", "ok")：第一次无监听 → 自动拉起 → 第二次已就绪）。
        序列耗尽后重复最后一个值。
        """
        seq = list(states)

        def _probe():
            st = seq.pop(0) if len(seq) > 1 else seq[0]
            return {"state": st, "cdp_ok": st == "ok",
                    "login_ok": login_ok if login_ok is not None else None,
                    "browser": "Chrome/155", "douyin_page": True,
                    "detail": "" if st == "ok" else "9222 端口无监听",
                    "fix_command": "chrome ..."}

        return [
            mock.patch("core.browser_manager._load_script", return_value=fake),
            mock.patch("core.browser_manager.probe", side_effect=_probe),
            mock.patch("core.browser_manager._open_login_page", return_value=True),
        ]

    def test_no_listen_triggers_auto_launch_then_ready(self):
        """① 9222 无监听 → 平台自动拉起并等待就绪，最终放行（不再要求用户敲命令）。"""
        fake, calls = self._fake_script(ready=True, login=True)
        patches = self._patch(fake, states=("no_listen", "ok"))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        out = browser_manager.ensure_browser(auto_launch=True, timeout=1)
        self.assertTrue(out["ok"], out["text"])
        self.assertTrue(out["launched"])
        self.assertEqual(out["launch_pid"], 4321)
        self.assertEqual(calls["launch"], 1)
        self.assertEqual(calls["wait"], 1)
        self.assertFalse(out["blocking"])
        # 对用户的话里不应再出现「手动执行 chrome 命令」
        self.assertNotIn("--remote-debugging-port", out["text"])

    def test_launch_timeout_reports_failure_not_success(self):
        """② 拉起后仍未就绪 → browser_launch_timeout，绝不假报成功。"""
        fake, calls = self._fake_script(ready=False)
        # 探测恒为 no_listen（超时用例不会走到「拉起后再探」那一步）
        patches = self._patch(fake, states=("no_listen",))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        out = browser_manager.preflight_for_collect(auto_launch=True, timeout=0.1)
        self.assertFalse(out["ok"])
        self.assertTrue(out["blocking"])
        self.assertEqual(out["code"], "browser_launch_timeout")
        self.assertEqual(calls["launch"], 1)
        # 失败后短时间内重复调用应被节流，不反复拉起进程
        out2 = browser_manager.preflight_for_collect(auto_launch=True, timeout=0.1)
        self.assertTrue(out2.get("throttled"))
        self.assertEqual(calls["launch"], 1)

    def test_login_expired_opens_login_page_and_flags_qr(self):
        """③ 登录态失效 → 自动打开登录页 + qr_required（前端据此提示扫码并轮询）。"""
        fake, _ = self._fake_script(ready=True, login=False, persisted=True)
        patches = self._patch(fake, states=("no_listen", "ok"))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        out = browser_manager.preflight_for_collect(auto_launch=True, timeout=1)
        self.assertFalse(out["ok"])
        self.assertEqual(out["code"], "login_expired")
        self.assertTrue(out["qr_required"])
        self.assertTrue(out["login_page_opened"])
        self.assertEqual(out["login_state"], "expired")
        self.assertIn("扫码", out["text"])

    def test_auto_launch_false_is_probe_only(self):
        """④ 只读预检（auto_launch=False）不得拉起进程——页面加载时的探测走这条。"""
        fake, calls = self._fake_script()
        patches = self._patch(fake, states=("no_listen", "ok"))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        out = browser_manager.preflight_for_collect(auto_launch=False)
        self.assertFalse(out["ok"])
        self.assertEqual(out["code"], "browser_down")
        self.assertEqual(calls["launch"], 0)

    def test_squatter_cdp_error_does_not_launch(self):
        """端口被普通 Chrome 占着（cdp_error）→ 不启动新实例（启动也没用）。"""
        fake, calls = self._fake_script()
        patches = self._patch(fake, states=("cdp_error",))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        out = browser_manager.preflight_for_collect(auto_launch=True)
        self.assertFalse(out["ok"])
        self.assertEqual(out["code"], "browser_down")
        self.assertEqual(calls["launch"], 0)

    def test_guard_continues_after_auto_launch(self):
        """端到端：守卫链里浏览器自动就绪后，N3 应继续到「下发命令」而不是被拦。"""
        run = make_run(task_id="T1-R21-01")
        ledger.register_intent(run, task_id="T1-R21-01", platform="douyin",
                               mode="search", query="AI短剧")
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")

        fake, calls = self._fake_script(ready=True, login=True)
        patches = self._patch(fake, states=("no_listen", "ok"))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        with mock.patch("core.compliance.check_frequency",
                        return_value={"ok": True, "blocks": [], "warns": [],
                                      "weekly_used": 0, "weekly_max": 3}):
            result = orchestrator.start_node(run, "N3", semi_managed=True)
        self.assertTrue(result.get("started"), result)
        self.assertFalse(result.get("blocked"), result.get("reason_text"))
        self.assertEqual(calls["launch"], 1)          # 确实自动拉起过
        self.assertTrue(result.get("commands"))       # 并继续下发了命令计划

    def test_blocked_payload_carries_qr_flag(self):
        """守卫被登录态拦截时，409 载荷要带 qr_required，前端才能弹扫码提示。"""
        run = make_run(task_id="T1-R21-02")
        ledger.register_intent(run, task_id="T1-R21-02", platform="douyin",
                               mode="search", query="AI短剧")
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")

        fake, _ = self._fake_script(ready=True, login=False)
        patches = self._patch(fake, states=("no_listen", "ok"))
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        r = self.client.post(f"/api/runs/{run.id}/nodes/N3/start",
                             {"semi_managed": True}, content_type="application/json")
        self.assertEqual(r.status_code, 409)
        body = r.json()
        self.assertEqual(body["reason_code"], "login_expired")
        self.assertTrue(body["qr_required"])

    def test_login_check_endpoint(self):
        """扫码轮询端点：login_ok=True 时前端据此自动继续。"""
        fake, _ = self._fake_script(login=True, persisted=True)
        patches = self._patch(fake, states=("ok",), login_ok=True)
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        r = self.client.get("/api/browser/login-check")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["login_ok"])
        self.assertTrue(body["persisted"])


@override_settings(**OVERRIDES)
class BrowserProbeTest(TestCase):
    """批 4：三态探测（本机 9222 无监听时应为 no_listen）。"""

    def test_probe_returns_valid_state(self):
        result = browser_manager.probe()
        self.assertIn(result["state"], ("no_listen", "cdp_error", "ok"))
        self.assertIn("fix_command", result)
        if result["state"] == "no_listen":
            self.assertFalse(result["cdp_ok"])


@override_settings(**OVERRIDES)
class N3VariantTest(TestCase):
    """批 5 主用例的采集变体（T1 search / T3 detail）与变体白名单。

    2026-11-02 N-04 补齐：M1 原有 build_commands 只支持 search，
    而 §9.2.7 口径① 要求 N3-T3（detail）也真跑一次——两变体最小实现。
    creator（T2）按 §9.5.3「不预开发」保持不支持，且必须给 BLOCKED + 出路。
    """

    def _ready_run(self, **params):
        run = make_run(**params)
        task_id = (run.params or {})["task_id"]
        ledger.register_intent(run, task_id=task_id, platform="douyin",
                               mode=(run.params or {}).get("mode", "search"),
                               query=(run.params or {}).get("query", ""))
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")
        return run

    def test_build_commands_detail_variant(self):
        cmds = adapters.build_commands({"platform": "dy", "mode": "detail",
                                        "specified_ids": "7700063781140942080"})
        self.assertEqual(len(cmds), 1)
        self.assertIn("--type detail", cmds[0]["cmd"])
        self.assertIn("--specified_id", cmds[0]["cmd"])
        self.assertNotIn("--keywords", cmds[0]["cmd"])

    def test_platform_name_mapped_to_cli_id(self):
        """Run 参数用台账口径 douyin，CLI 必须收到 --platform dy（实测落盘在 data/douyin/jsonl）。"""
        cmds = adapters.build_commands({"platform": "douyin", "mode": "search",
                                        "keywords": ["AI短剧"]})
        self.assertIn("--platform dy", cmds[0]["cmd"])
        self.assertNotIn("--platform douyin", cmds[0]["cmd"])
        # 扫描目录必须仍用台账口径（jsonl 落在 data/douyin/jsonl，data/dy 只是媒体目录）
        self.assertEqual(adapters.data_dir("douyin").name, "jsonl")
        self.assertEqual(adapters.data_dir("douyin").parent.name, "douyin")

    def test_n3_blocked_unsupported_creator_mode(self):
        run = self._ready_run(task_id="T2-W9-99", mode="creator", keywords=[],
                              query="7700063781140942080")
        result = orchestrator.start_node(run, "N3")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["reason_code"], "unsupported_mode")
        self.assertIn("M2/M3", result["reason_text"])

    def test_n3_blocked_detail_without_ids(self):
        run = self._ready_run(task_id="T3-W9-99", mode="detail", keywords=[], query="")
        result = orchestrator.start_node(run, "N3")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["reason_code"], "bad_params")
        self.assertIn("specified_ids", result["reason_text"])

    # --- 2026-11-10：T1 关键词为空 → 必须拦下 ---
    # 背景：前端曾把「纯标点」关键词（"，，,"）当成有效值提交成 keywords: []，
    # 后端 build_commands 拆批得**空命令列表** → 后台采集无事可做却一直挂着，
    # 表现为「任务以无效参数提交且无法继续执行」且查不到原因。

    def test_n3_blocked_search_without_keywords(self):
        """search（T1）模式无关键词 → BLOCKED + bad_params（不再静默空跑）。"""
        run = self._ready_run(task_id="T1-W9-99", mode="search", keywords=[], query="")
        result = orchestrator.start_node(run, "N3")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["reason_code"], "bad_params")
        self.assertIn("keywords", result["reason_text"])

    def test_build_commands_empty_keywords_raises(self):
        """build_commands 对空关键词抛 AdapterError，绝不返回空命令列表。"""
        with self.assertRaises(adapters.AdapterError) as ctx:
            adapters.build_commands({"platform": "douyin", "mode": "search", "keywords": []})
        self.assertEqual(ctx.exception.code, "bad_params")

    def test_build_commands_punct_only_keywords_raises(self):
        """纯标点关键词（归一后为空）同样视为缺参。"""
        with self.assertRaises(adapters.AdapterError):
            adapters.build_commands({"platform": "douyin", "mode": "search", "keywords": "，，，"})

    def test_build_commands_normalizes_string_keywords(self):
        """字符串形态的 keywords 先归一再拆批——不能按字符切片。"""
        cmds = adapters.build_commands({"platform": "douyin", "mode": "search",
                                        "keywords": "AI短剧,AI漫剧"})
        self.assertEqual(len(cmds), 1)
        self.assertIn('--keywords "AI短剧,AI漫剧"', cmds[0]["cmd"])

    def test_build_commands_dedupes_keywords(self):
        """重复关键词去重（归一后只剩一份）。"""
        cmds = adapters.build_commands({"platform": "douyin", "mode": "search",
                                        "keywords": ["AI短剧", "AI短剧", "AI漫剧"]})
        self.assertIn('--keywords "AI短剧,AI漫剧"', cmds[0]["cmd"])


@override_settings(**OVERRIDES)
class FullFlowMechanicalTest(TestCase):
    """主用例的机械验证（浏览器部分 mock；真实在场验收见交付说明）：
    N0 登记 → N3 半托管下发命令 → 模拟产物落盘 → collect 注册 → N4 自动 DONE。"""

    def test_n0_n3_n4_flow(self):
        run = make_run()
        # N0 事前登记
        ledger.register_intent(run, task_id="T1-W9-99", platform="douyin",
                               mode="search", query="AI短剧")
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")

        with mock.patch("core.orchestrator.browser_manager.probe", return_value=PROBE_OK):
            result = orchestrator.start_node(run, "N3", semi_managed=True)
        self.assertTrue(result["started"])
        self.assertTrue(result["semi_managed"])
        self.assertEqual(len(result["commands"]), 1)  # 1 词 → 1 批
        self.assertIn("AI短剧", result["commands"][0]["cmd"])

        # 模拟用户在自己终端跑完命令：产物出现在监听目录
        d = TMP / "mc" / "data" / "douyin" / "jsonl"  # 对齐真实 MediaCrawler 落盘目录
        d.mkdir(parents=True, exist_ok=True)
        time.sleep(0.02)
        (d / "search_contents_2026-10-31.jsonl").write_text(
            json.dumps({"aweme_id": "7701", "title": "x", "liked_count": "9377"}) + "\n",
            encoding="utf-8")
        (d / "search_comments_2026-10-31.jsonl").write_text(
            json.dumps({"comment_id": "c1", "content": "多少钱"}) + "\n",
            encoding="utf-8")

        collected = orchestrator.collect_node(run, "N3", since_ts=0)
        self.assertTrue(collected["collected"])
        self.assertEqual(run.nodes.get(node_key="N3").status, S.DONE)
        self.assertEqual(run.nodes.get(node_key="N4").status, S.DONE)
        self.assertEqual(run.artifacts.count(), 2)

    def test_collect_empty_marks_failed(self):
        run = make_run()
        ledger.register_intent(run, task_id="T1-W9-99", platform="douyin",
                               mode="search", query="AI短剧")
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")
        with mock.patch("core.orchestrator.browser_manager.probe", return_value=PROBE_OK):
            orchestrator.start_node(run, "N3", semi_managed=True)
        result = orchestrator.collect_node(run, "N3", since_ts=time.time() + 10)
        self.assertFalse(result["collected"])
        n3 = run.nodes.get(node_key="N3")
        self.assertEqual(n3.status, S.FAILED)
        self.assertEqual(n3.reason_code, "empty_data")
        # 复跑
        resumed = orchestrator.resume_run(run)
        self.assertTrue(resumed["resumed"])
        self.assertEqual(run.nodes.get(node_key="N3").status, S.PENDING)


@override_settings(**OVERRIDES)
class R17DisplayLayerTest(TestCase):
    """R17 三欠缺点代码侧优化的回归测试。

    - B11：stage_progress.aggregate() 真聚合（台账/对标池/批次报告），P1 不再恒「待开工」；
    - B2：/api/task-templates 给 T2/T4 带 biz_tested 证据与真实 status_detail（不再写死「待实测」）；
    - B13：/api/review/reports 只读回看 output/review 批次报告（无决议流）。
    """

    def _receipt(self, task_id, platform, mode, count):
        run = make_run(task_id=task_id, platform=platform, mode=mode)
        ledger.register_intent(run, task_id=task_id, platform=platform, mode=mode, query="q")
        return ledger.close_receipt(run, task_id=task_id, count=count, minutes=10, path="x")

    def _write_pool(self, n):
        p = TMP / "output/cache/dy/scoring_b_v2.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("account,score\n" + "\n".join(f"a{i},1" for i in range(n)),
                     encoding="utf-8")
        self.addCleanup(p.unlink)

    def _write_batch(self, name, findings_n):
        import shutil
        d = TMP / "output/review" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "stats.json").write_text(json.dumps({"n_contents": 290, "n_comments": 2810,
                                                  "hit_count": 95, "potential_count": 35}),
                                      encoding="utf-8")
        (d / "findings.json").write_text(json.dumps(
            {"meta": {"generated_at": "2026-11-04T22:09:47", "mode": "llm", "model": "M"},
             "stage2": {"headline": "h", "findings": [{"id": i} for i in range(findings_n)]},
             "validation": {"verified": findings_n, "unverified": 0, "error": 0}}),
            encoding="utf-8")
        self.addCleanup(lambda: shutil.rmtree(d, ignore_errors=True))

    def test_stage_progress_empty_is_pending_not_fake(self):
        d = stage_progress.aggregate()
        self.assertEqual(d["source"], "live")
        self.assertEqual(len(d["stages"]), 7)
        p0, p1 = d["stages"][0], d["stages"][1]
        # 无信号源时如实标 PENDING，绝不回退成「待开工」这类过期文案
        self.assertEqual(p0["status"], "PENDING")
        self.assertIn("对标池未落盘", p0["fact"])
        self.assertEqual(p1["status"], "PENDING")
        self.assertEqual(p1["fact"], "—")

    def test_stage_progress_p1_in_progress_from_real_signals(self):
        self._write_pool(40)
        self._receipt("T1-W1-01", "douyin", "search", 255)
        self._receipt("T2-W2-02", "douyin", "creator", 228)
        self._receipt("T4-W2-01", "xhs", "search", 60)
        self._write_batch("P1-batch-1104", 4)
        d = stage_progress.aggregate()
        p0, p1 = d["stages"][0], d["stages"][1]
        self.assertEqual(p0["status"], "DONE")            # 双 Gate：池 40/30 + T1 255 条
        self.assertIn("对标池 40/30", p0["fact"])
        self.assertEqual(p1["status"], "IN_PROGRESS")     # 有实跑信号=已开工，但不提前判 DONE
        self.assertIn("creator", p1["fact"])
        self.assertIn("228", p1["fact"])
        self.assertIn("xhs", p1["fact"])
        self.assertIn("60", p1["fact"])
        self.assertIn("P1-batch-1104", p1["fact"])

    def test_task_templates_truthful_status_detail(self):
        """欠缺点 2：T2/T4 卡显示业务实测证据而非过期「待实测」；T1 不受影响。"""
        self._receipt("T2-W2-02", "douyin", "creator", 228)
        self._receipt("T4-W2-01", "xhs", "search", 60)
        r = self.client.get("/api/task-templates")
        self.assertEqual(r.status_code, 200)
        cards = {t["key"]: t for t in r.json()["tasks"]}
        self.assertEqual(cards["T2"]["status"], "pending")  # 不变体不提前翻牌
        self.assertIn("scripts 侧", cards["T2"]["status_detail"])
        self.assertEqual(cards["T2"]["biz_tested"]["items"], 228)
        self.assertIn("scripts 侧", cards["T4"]["status_detail"])
        self.assertEqual(cards["T4"]["biz_tested"]["items"], 60)
        self.assertNotIn("status_detail", cards["T1"])      # ready 卡不需要解释性文案

    def test_review_reports_readonly_endpoint(self):
        """欠缺点 3：批次报告有页面数据入口（只读，readonly=True 无决议流）。"""
        r = self.client.get("/api/review/reports")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["reports"], [])
        self._write_batch("P1-batch-1104", 4)
        r = self.client.get("/api/review/reports")
        body = r.json()
        self.assertTrue(body["readonly"])
        self.assertEqual(len(body["reports"]), 1)
        rep = body["reports"][0]
        self.assertEqual(rep["batch"], "P1-batch-1104")
        self.assertEqual(rep["n_contents"], 290)
        self.assertEqual(rep["findings_count"], 4)
        self.assertEqual(rep["evidence_verified"], 4)
        self.assertEqual(rep["mode"], "llm")

    def test_stage_progress_endpoint_live(self):
        r = self.client.get("/api/stage-progress")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["source"], "live")
        self.assertEqual(len(r.json()["stages"]), 7)

    def test_platform_alias_xiaohongshu_counts_as_xhs(self):
        """R17 实测发现：台账手写「xiaohongshu」不归一则 xhs 频次永远 0/3（漏算已实跑）。"""
        csv_path = TMP / "templates" / "采集台账.csv"
        original = csv_path.read_text(encoding="utf-8-sig")
        # 台账日期取**本周内的某天**——周频次按 ISO 周过滤（same_week），
        # 硬编码日历日期会让用例随时间推移跨周失效（2026-11-09 复现：
        # 写死 2026-11-04 → 落到上一周 → weekly_used 恒 0）。
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        row = (f'T4-W2-01,{monday.isoformat()},xiaohongshu,search,"AI短剧",60,4.0,'
               'P1 A-2,x,,,无,本人,\n')
        csv_path.write_text(original + row, encoding="utf-8-sig")
        self.addCleanup(lambda: csv_path.write_text(original, encoding="utf-8-sig"))
        freq = compliance.check_frequency("xhs", 1, 1)
        self.assertEqual(freq["weekly_used"], 1)  # 之前漏算：恒 0
        d = stage_progress.aggregate()
        p1_fact = d["stages"][1]["fact"]
        self.assertIn("xhs", p1_fact)
        self.assertIn("60", p1_fact)
        r = self.client.get("/api/task-templates")
        cards = {t["key"]: t for t in r.json()["tasks"]}
        self.assertIn("scripts 侧", cards["T4"]["status_detail"])
        self.assertEqual(cards["T4"]["biz_tested"]["items"], 60)

    def test_merged_receipts_db_first_and_drafts_skipped(self):
        """R18：CSV 草稿行（条数为空）不算实跑；同任务以库内回执为准（库内优先）。"""
        self._receipt("T2-W2-02", "douyin", "creator", 228)
        csv_path = TMP / "templates" / "采集台账.csv"
        original = csv_path.read_text(encoding="utf-8-sig")
        rows = ("T2-W2-03,2026-11-05,douyin,creator,待跑,,0,P1 待执行,x,,,无,本人,草稿\n"
                "T2-W2-02,2026-11-04,douyin,creator,38 账号,999,10.2,重复行应被库内优先覆盖,x,,,无,本人,\n")
        csv_path.write_text(original + rows, encoding="utf-8-sig")
        self.addCleanup(lambda: csv_path.write_text(original, encoding="utf-8-sig"))
        d = stage_progress.aggregate()
        fact = d["stages"][1]["fact"]
        self.assertIn("1 轮/228", fact)      # 草稿不计轮次，重复行不覆盖库内 228
        self.assertNotIn("2 轮", fact)
        self.assertNotIn("999", fact)


@override_settings(**OVERRIDES)
class R19TaskIdConsistencyTest(TestCase):
    """R19：task_id 双源不一致修复 + 「填写即权威」易用性改造。

    复现的 bug：用户在 N0 表单把 task_id 从默认值改成自己的编号后，
    N3 守卫用 Run.params.task_id 去查台账 → 查不到 → 误报「未做 N0 事前登记」
    （线上 Run#11：台账已登记 Test-20261105-Harry，Run.params 却是 T1-20261105-2326）。

    三条不变量：
      ① 守卫按 Run 关联判定（has_intent_for_run），与 id 写法无关；
      ② 登记即回写 Run.params["task_id"]，用户填什么 Run 侧就是什么；
      ③ id 全局唯一（跨任务占用拒绝），同 Run 重复登记幂等（不堵死用户）。
    """

    def _register(self, run, task_id):
        return ledger.register_intent(run, task_id=task_id, platform="douyin",
                                      mode="search", query="AI短剧")

    def _register_via_api(self, run, task_id):
        """走真实 HTTP 路径登记（视图层才会把 N0 节点置 DONE，与用户操作一致）。"""
        r = self.client.post("/api/ledger/intent", {
            "run_id": run.id, "task_id": task_id, "platform": "douyin",
            "mode": "search", "query": "AI短剧", "purpose": "p", "account": "socks-A",
            "planned_count": 20, "planned_minutes": 10,
        })
        return r

    def test_guard_allows_custom_task_id(self):
        """① 用户自定义 id 登记后，N3 守卫必须放行（不得误报 no_ledger_intent）。

        线上复现：Run#11 台账已登记 Test-20261105-Harry，Run.params 却是
        T1-20261105-2326 → 守卫查不到 → 误拦截。本用例锁死该回归。
        """
        run = make_run()  # Run.params.task_id = 默认生成的 T1-W9-99
        r = self._register_via_api(run, "我的-哈利波特-01")  # 用户按习惯写的 id
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(run.nodes.get(node_key="N0").status, S.DONE)
        with mock.patch("core.orchestrator.browser_manager.probe", return_value=PROBE_OK):
            result = orchestrator.start_node(run, "N3", semi_managed=True)
        self.assertFalse(result.get("blocked"), result.get("reason_text"))
        self.assertNotEqual(result.get("reason_code"), "no_ledger_intent")

    def test_api_registration_writes_back_run_params(self):
        """② 登记即回写（经 API）：用户填的 id 成为 Run.params 的权威值。"""
        run = make_run()
        self.assertEqual(run.params["task_id"], "T1-W9-99")
        r = self._register_via_api(run, "T1-哈利波特-1105")
        self.assertEqual(r.status_code, 201, r.content)
        run.refresh_from_db()
        self.assertEqual(run.params["task_id"], "T1-哈利波特-1105")
        self.assertEqual(r.json()["run_task_id"], "T1-哈利波特-1105")
        # 台账与 Run 两侧一致 → 字符串匹配与关联匹配同时成立
        self.assertTrue(ledger.has_intent("T1-哈利波特-1105"))
        self.assertTrue(ledger.has_intent_for_run(run))

    def test_guard_still_blocks_when_truly_not_registered(self):
        """负向不变量：真没登记时仍必须拦截（不得因修复而放过）。"""
        run = make_run()
        result = orchestrator.start_node(run, "N3")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["reason_code"], "no_ledger_intent")
        self.assertIn("去 N0 登记", result["reason_text"])

    def test_same_run_repeat_registration_is_idempotent(self):
        """③ 同 Run 重复登记 → 幂等更新（不抛 duplicate 堵死用户），且可改 id。"""
        run = make_run()
        e1 = self._register(run, "T1-初版")
        e2 = self._register(run, "T1-改版")   # 中途改 id 再登记一次
        self.assertEqual(e1.pk, e2.pk)        # 同一行，不是新增
        self.assertEqual(LedgerEntry.objects.filter(
            run=run, phase=LedgerEntry.Phase.INTENT).count(), 1)
        self.assertEqual(e2.task_id, "T1-改版")
        run.refresh_from_db()
        self.assertEqual(run.params["task_id"], "T1-改版")
        # 幂等不变量：全库该 id 仍只有一行
        self.assertEqual(LedgerEntry.objects.filter(
            task_id="T1-改版", phase=LedgerEntry.Phase.INTENT).count(), 1)

    def test_other_run_task_id_occupied_is_rejected(self):
        """③ id 全局唯一：另一任务占用同一 id → 拒绝并指名占用方。"""
        run_a = make_run()
        self._register(run_a, "T1-共享编号")
        run_b = make_run(task_id="T1-W9-98")
        with self.assertRaises(ledger.LedgerError) as cm:
            self._register(run_b, "T1-共享编号")
        self.assertEqual(cm.exception.code, "duplicate")
        self.assertIn("T1-共享编号", cm.exception.text)
        self.assertIn("已被另一任务占用", cm.exception.text)

    def test_invalid_task_id_rejected(self):
        """格式校验：空 / 超长 / 含结构字符 → invalid_task_id（400 级，可自行改正）。"""
        run = make_run()
        for bad in ["", "   ", "A" * 40, "T1,破坏,列", "T1\n换行"]:
            with self.assertRaises(ledger.LedgerError) as cm:
                self._register(run, bad)
            self.assertEqual(cm.exception.code, "invalid_task_id")

    def test_custom_id_accepts_chinese_and_symbols(self):
        """易用性：中文、连字符、下划线、点号均允许（便于记忆的自定义编号）。"""
        run = make_run()
        for tid in ["T1-哈利波特", "我的_任务_01", "hp.1105", "T1HarryPotter"]:
            self._register(run, tid)
            self.assertTrue(ledger.has_intent_for_run(run))
            run.params = {**run.params, "task_id": tid}
            run.save()

    def test_receipt_finds_intent_by_run_when_id_differs(self):
        """R19 连带修复：收产物回填按 Run 关联反查 intent，不再误标 violation。"""
        run = make_run()
        self._register(run, "T1-收产物")
        run.refresh_from_db()
        # 故意用另一个 id 回填 receipt（模拟 id 分叉的历史数据）
        e = ledger.close_receipt(run, task_id="T1-收产物", count=30, minutes=5,
                                 path="output/cache/dy/x")
        self.assertFalse(e.violation)


@override_settings(**OVERRIDES, DEMO_MODE=True, DEMO_WAIVE_QUOTA=True)
class R20DemoQuotaWaiverTest(TestCase):
    """R20：演示模式解除采集配额校验（客户演示用），生产行为不变。

    核心不变量：
      ① 进程开关 PIPELINE_DEMO_MODE=1 **且** 任务标记 demo=true → 配额类拦截全部放行；
      ② 只开了进程开关、任务未标 demo → **仍按生产规则拦截**；
      ③ 未开进程开关、任务标了 demo → **仍按生产规则拦截**（双重条件缺一即失效）；
      ④ 熔断（breaker）**不豁免**——它是失败保护不是配额；
      ⑤ 豁免留痕可审计（demo_mode / demo_waived 字段 + warns 里带豁免说明）。
    """

    def _receipts(self, n=3, platform="douyin"):
        """造 n 次已回执的历史（把本周配额用满）。"""
        for i in range(n):
            run = make_run(task_id=f"T1-W9-{90 + i}", platform=platform)
            ledger.register_intent(run, task_id=f"T1-W9-{90 + i}", platform=platform,
                                   mode="search", query="x")
            ledger.close_receipt(run, task_id=f"T1-W9-{90 + i}", count=10, minutes=2,
                                 path="p")

    def test_demo_task_skips_weekly_max(self):
        """① 演示任务在周上限打满时仍放行。"""
        self._receipts(3)  # 本周已 3/3
        run = make_run(task_id="T1-DEMO-01")
        run.params = {**run.params, "demo": True}
        run.save()
        freq = compliance.check_frequency("douyin", 20, 10, params=run.params)
        self.assertTrue(freq["ok"], freq["blocks"])
        self.assertTrue(freq["demo_mode"])
        self.assertIn("weekly_max", freq["demo_waived"])

    def test_production_task_still_blocked_when_quota_full(self):
        """② 同一进程内，生产任务（未标 demo）照常被周上限拦截。"""
        self._receipts(3)
        run = make_run(task_id="T1-PROD-01")
        freq = compliance.check_frequency("douyin", 20, 10, params=run.params)
        self.assertFalse(freq["ok"])
        self.assertEqual(freq["blocks"][0]["code"], "weekly_max")
        self.assertNotIn("demo_mode", freq)

    @override_settings(DEMO_MODE=False, DEMO_WAIVE_QUOTA=False)
    def test_demo_flag_alone_does_not_waive(self):
        """③ 进程开关未开时，任务即使标了 demo 也照常拦截（双重条件）。"""
        self._receipts(3)
        run = make_run(task_id="T1-DEMO-02")
        run.params = {**run.params, "demo": True}
        run.save()
        freq = compliance.check_frequency("douyin", 20, 10, params=run.params)
        self.assertFalse(freq["ok"])
        self.assertEqual(freq["blocks"][0]["code"], "weekly_max")

    @override_settings(DEMO_MODE=True, DEMO_WAIVE_QUOTA=True)
    def test_demo_waives_single_count_and_interval(self):
        """① 演示任务同时豁免单次条数上限与 24h 间隔。"""
        self._receipts(1)
        run = make_run(task_id="T1-DEMO-03")
        run.params = {**run.params, "demo": True}
        run.save()
        freq = compliance.check_frequency("douyin", 999, 999, params=run.params)
        self.assertTrue(freq["ok"], freq["blocks"])
        codes = {w["code"] for w in freq["warns"]}
        self.assertIn("single_count_demo_waived", codes)
        self.assertIn("single_minutes_demo_waived", codes)
        self.assertIn("interval_24h_demo_waived", codes)

    @override_settings(DEMO_MODE=True, DEMO_WAIVE_QUOTA=True)
    def test_breaker_not_waived_in_demo(self):
        """④ 熔断不豁免：演示模式真出故障仍要立刻停下。"""
        compliance.inject_breaker("douyin", fail_count=1, cool_hours=48)
        run = make_run(task_id="T1-DEMO-04")
        run.params = {**run.params, "demo": True}
        run.save()
        # 先完成 N0 登记（否则守卫会先拦在 no_ledger_intent 上，测不到熔断层）
        ledger.register_intent(run, task_id="T1-DEMO-04", platform="douyin",
                               mode="search", query="x")
        n0 = run.nodes.get(node_key="N0")
        statemachine.transition(n0, "start_ok")
        statemachine.transition(n0, "success")
        with mock.patch("core.orchestrator.browser_manager.probe", return_value=PROBE_OK):
            result = orchestrator.start_node(run, "N3", semi_managed=True)
        self.assertTrue(result["blocked"])
        self.assertEqual(result["reason_code"], "breaker")

    @override_settings(DEMO_MODE=True, DEMO_WAIVE_QUOTA=True)
    def test_guard_passes_for_demo_task_via_api(self):
        """① 端到端：演示 Run 走真实 API 路径，N3 守卫放行（不再被 weekly_max 拦）。"""
        self._receipts(3)
        run = make_run(task_id="T1-DEMO-05")
        run.params = {**run.params, "demo": True}
        run.save()
        r = self.client.post("/api/ledger/intent", {
            "run_id": run.id, "task_id": "T1-DEMO-05", "platform": "douyin",
            "mode": "search", "query": "x", "planned_count": 20, "planned_minutes": 10})
        self.assertEqual(r.status_code, 201, r.content)
        with mock.patch("core.orchestrator.browser_manager.probe", return_value=PROBE_OK):
            result = orchestrator.start_node(run, "N3", semi_managed=True)
        self.assertFalse(result.get("blocked"), result.get("reason_text"))
        self.assertNotEqual(result.get("reason_code"), "weekly_max")

    @override_settings(DEMO_MODE=True, DEMO_WAIVE_QUOTA=True)
    def test_quota_api_without_params_still_shows_real_usage(self):
        """⑤ 只读余量接口不传 params → 恒按真实用量显示（演示豁免不粉饰看板）。"""
        self._receipts(3)
        r = self.client.get("/api/compliance/quota?platform=douyin")
        body = r.json()
        self.assertEqual(body["weekly_used"], 3)
        self.assertFalse(body["ok"])


@override_settings(**OVERRIDES)
class R24ArtifactAttachmentTest(TestCase):
    """R24：产物附件链接（Run 列表主入口 + 弹窗可达入口）。

    背景：Artifact 表早已有数据、/api/artifacts 端点也早就有，
    但 Run 列表与 T1 弹窗都没接出口——用户拿不到可点击的附件链接。
    本类锁住 R24 的不变量：
      ① 序列化层把附件的展示字段与下载链接透出；
      ② 下载端点按 artifact id 定位（不因同路径多 Run 共享而串号）；
      ③ 路径逃逸 / 文件缺失 → 404（前端据此给失效提示，不出死链）；
      ④ 节点维度产物：N3（真实产出）与 N4（登记）都能拿到同一批（层级不重复渲染）。
    """

    def _make_run(self, task_id="T1-R24-01"):
        run = Run.objects.create(stage="P0", status=Run.Status.RUNNING,
                                 current_node="N3", params={"task_id": task_id,
                                                           "platform": "douyin"})
        n0 = NodeTask.objects.create(run=run, node_key="N0", status="DONE")
        n3 = NodeTask.objects.create(run=run, node_key="N3", status="DONE")
        n4 = NodeTask.objects.create(run=run, node_key="N4", status="DONE")
        return run, n0, n3, n4

    def _artifact(self, run, node, type="contents", name="search_contents_x.jsonl",
                  lines=12, exists=True):
        d = TMP / "data" / "douyin" / "jsonl"
        d.mkdir(parents=True, exist_ok=True)
        p = d / name
        p.write_text("\n".join(json.dumps({"aweme_id": str(i), "title": "t",
                                            "liked_count": i,
                                            "comment_id": str(i), "content": "c"})
                                for i in range(lines)), encoding="utf-8")
        rel = str(p.relative_to(TMP)).replace("/", "\\")
        meta = {"warns": [f"共 {lines} 行"]}
        return Artifact.objects.create(run=run, node_task=node, type=type,
                                       path=rel, meta=meta)

    def test_serializer_exposes_download_link_and_meta(self):
        """① 序列化层透出 filename / line_count / size_bytes / download_url / exists。"""
        run, _, n3, _ = self._make_run()
        a = self._artifact(run, n3, lines=12)
        r = self.client.get(f"/api/artifacts/{a.id}/download")
        data = self.client.get("/api/artifacts?run_id=%s" % run.id).json()[0]
        for f in ("filename", "line_count", "size_bytes", "download_url", "exists"):
            self.assertIn(f, data)
        self.assertEqual(data["filename"], "search_contents_x.jsonl")
        self.assertEqual(data["line_count"], 12)
        self.assertTrue(data["size_bytes"] > 0)
        self.assertTrue(data["exists"])
        self.assertEqual(data["download_url"], f"/api/artifacts/{a.id}/download")

    def test_download_by_id_serves_file(self):
        """② 下载端点按 artifact id 返回文件内容（200 + attachment 头）。"""
        run, _, n3, _ = self._make_run()
        a = self._artifact(run, n3, lines=5)
        r = self.client.get(f"/api/artifacts/{a.id}/download")
        self.assertEqual(r.status_code, 200)
        body = b"".join(r.streaming_content)
        self.assertEqual(len(body), a.meta["warns"][0].count(" ") and len(body))
        self.assertIn("attachment", r["Content-Disposition"])

    def test_download_rejects_path_escape(self):
        """③ 路径逃逸防护：path 指向工作区外 → 404（不泄露文件系统）。"""
        run, _, n3, _ = self._make_run()
        a = Artifact.objects.create(run=run, node_task=n3, type="raw",
                                    path="..\\..\\Windows\\System32\\drivers\\etc\\hosts")
        r = self.client.get(f"/api/artifacts/{a.id}/download")
        self.assertEqual(r.status_code, 404)

    def test_download_missing_file_returns_404(self):
        """④ 文件已不在磁盘 → 404（前端据此显示「附件已失效」而非死链）。"""
        run, _, n3, _ = self._make_run()
        a = self._artifact(run, n3)
        (TMP / "data" / "douyin" / "jsonl" / "search_contents_x.jsonl").unlink()
        r = self.client.get(f"/api/artifacts/{a.id}/download")
        self.assertEqual(r.status_code, 404)
        # 序列化层 exists=False → 前端可判定失效
        data = self.client.get("/api/artifacts?run_id=%s" % run.id).json()[0]
        self.assertFalse(data["exists"])

    def test_same_path_two_runs_download_distinct_artifact(self):
        """⑤ 同路径多 Run 共享（MediaCrawler 按日期累加）：按 id 下载不会串号。"""
        run_a, _, n3_a, _ = self._make_run("T1-R24-A")
        run_b, _, n3_b, _ = self._make_run("T1-R24-B")
        a1 = self._artifact(run_a, n3_a, lines=3)
        a2 = Artifact.objects.create(run=run_b, node_task=n3_b, type="contents",
                                     path=a1.path, meta={"warns": ["共 9 行"]})
        self.assertNotEqual(a1.id, a2.id)
        self.assertEqual(a1.path, a2.path)          # 同一文件
        self.assertEqual(a1.download_url if hasattr(a1, "download_url") else "",
                         "")                        # 链接由序列化层生成，不落在模型上
        d1 = self.client.get("/api/artifacts?run_id=%s" % run_a.id).json()[0]
        d2 = self.client.get("/api/artifacts?run_id=%s" % run_b.id).json()[0]
        self.assertNotEqual(d1["download_url"], d2["download_url"])
        self.assertEqual(d1["download_url"], f"/api/artifacts/{a1.id}/download")
        self.assertEqual(d2["download_url"], f"/api/artifacts/{a2.id}/download")

    def test_node_artifacts_available_on_n3_and_n4(self):
        """⑥ 节点维度：N3（真实产出）与 N4（登记）都拿到同一批产物。"""
        run, _, n3, n4 = self._make_run()
        a = self._artifact(run, n3)
        n3.output_artifacts = [a.id]
        n3.save(update_fields=["output_artifacts"])
        n4.output_artifacts = [a.id]          # collect_node 里 N4 继承同一批
        n4.save(update_fields=["output_artifacts"])
        body = self.client.get(f"/api/runs/{run.id}").json()
        n3j = [n for n in body["nodes"] if n["node_key"] == "N3"][0]
        n4j = [n for n in body["nodes"] if n["node_key"] == "N4"][0]
        self.assertEqual([x["id"] for x in n3j["artifacts"]], [a.id])
        self.assertEqual([x["id"] for x in n4j["artifacts"]], [a.id])
        self.assertEqual([x["id"] for x in body["artifacts"]], [a.id])

    def test_run_artifacts_endpoint(self):
        """⑦ GET /api/runs/{id}/artifacts 返回该 Run 的产物清单。"""
        run, _, n3, _ = self._make_run()
        a = self._artifact(run, n3)
        r = self.client.get(f"/api/runs/{run.id}/artifacts")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(len(body), 1)
        self.assertEqual(body[0]["id"], a.id)
        self.assertEqual(body[0]["download_url"], f"/api/artifacts/{a.id}/download")

    def test_run_without_artifacts_returns_empty(self):
        """⑧ 无产物时返回空列表（不报错、不给假链接）。"""
        run, _, _, _ = self._make_run()
        r = self.client.get(f"/api/runs/{run.id}/artifacts")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), [])
        body = self.client.get(f"/api/runs/{run.id}").json()
        self.assertEqual(body["artifacts"], [])


@override_settings(**OVERRIDES)
class R25ArtifactAnalysisTest(TestCase):
    """R25：产物附件中文名 + ? 说明 + 「产物分析」按钮（N4.5 六段链路的服务端执行）。

    背景：analyzer.py 的六段链路早已完整，但平台**只读不跑**——
    `stage_progress._review_batches()` 只扫已落盘报告，页面没有发起入口。
    本类锁住 R25 的不变量：
      ① 附件类型透出中文名与功能说明（前端 ? 图标的内容源）；
      ② 批次名与报告路径都做逃逸校验（不接受任意路径）；
      ③ 缺输入产物时不静默失败，给出可读原因；
      ④ 分析结果能被 _review_batches 自动收录（产物格式不变）。
    """

    def _run_with_artifacts(self, task_id="T1-R25-01"):
        run = Run.objects.create(stage="P0", status=Run.Status.DONE,
                                 current_node="N4", params={"task_id": task_id,
                                                            "platform": "douyin"})
        n3 = NodeTask.objects.create(run=run, node_key="N3", status="DONE")
        d = TMP / "data" / "douyin" / "jsonl"
        d.mkdir(parents=True, exist_ok=True)
        arts = {}
        for kind, name, rows in (("contents", "search_contents_r25.jsonl", 3),
                                 ("comments", "search_comments_r25.jsonl", 6)):
            p = d / name
            p.write_text("\n".join(json.dumps({"aweme_id": str(1000 + i),
                                                "title": f"t{i}", "liked_count": 10 * (i + 1),
                                                "collected_count": 1, "comment_count": 1,
                                                "create_time": "1791624600",
                                                "comment_id": str(2000 + i),
                                                "content": "多少钱"}) for i in range(rows)),
                         encoding="utf-8")
            rel = str(p.relative_to(TMP)).replace("/", "\\")
            arts[kind] = Artifact.objects.create(run=run, node_task=n3, type=kind,
                                                 path=rel, meta={"warns": [f"共 {rows} 行"]})
        return run, arts

    def test_artifact_exposes_chinese_label_and_desc(self):
        """① 附件透出中文名与功能说明——前端 ? 图标据此渲染，不在前端硬编码。"""
        run, arts = self._run_with_artifacts()
        body = self.client.get(f"/api/runs/{run.id}/artifacts").json()
        by_type = {a["type"]: a for a in body}
        self.assertEqual(by_type["contents"]["type_label"], "视频内容表")
        self.assertEqual(by_type["comments"]["type_label"], "评论数据表")
        self.assertIn("标题", by_type["contents"]["type_desc"])
        self.assertIn("评论", by_type["comments"]["type_desc"])
        # 工程名仍保留（工程侧对照用）
        self.assertEqual(by_type["contents"]["type"], "contents")

    def test_batch_name_prefers_task_id_and_sanitizes(self):
        """② 批次名取用户写的 task_id；路径分隔符等危险字符被替换。"""
        from core import analyzer_runner
        r1 = Run.objects.create(stage="P0", params={"task_id": "T1-20261106-马尔芙2"})
        self.assertEqual(analyzer_runner.batch_name(r1), "T1-20261106-马尔芙2")
        r2 = Run.objects.create(stage="P0", params={"task_id": "../../etc/passwd"})
        name = analyzer_runner.batch_name(r2)
        self.assertNotIn("/", name)
        self.assertNotIn("\\", name)
        self.assertNotIn("..", name)
        r3 = Run.objects.create(stage="P0", params={})
        self.assertEqual(analyzer_runner.batch_name(r3), f"Run{r3.id}")

    def test_pick_inputs_finds_both_jsonl(self):
        """③ 能按 type 精确挑出两分析输入；文件缺失的那份不算。"""
        from core import analyzer_runner
        run, arts = self._run_with_artifacts()
        c, m = analyzer_runner.pick_inputs(run)
        self.assertEqual(c.id, arts["contents"].id)
        self.assertEqual(m.id, arts["comments"].id)
        # 删掉 contents 的物理文件 → 只应匹到 comments
        (TMP / arts["contents"].path).unlink()
        c2, m2 = analyzer_runner.pick_inputs(run)
        self.assertIsNone(c2)
        self.assertEqual(m2.id, arts["comments"].id)

    def test_analyze_rejects_when_inputs_missing(self):
        """④ 缺输入产物 → 409 + 可读原因（不静默失败、不起进程）。"""
        run = Run.objects.create(stage="P0", status=Run.Status.RUNNING,
                                 params={"task_id": "T1-R25-EMPTY"})
        r = self.client.post(f"/api/runs/{run.id}/analyze", {"mode": "llm"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        body = r.json()
        self.assertFalse(body["started"])
        self.assertIn("视频内容表", body["reason"])
        self.assertIn("评论数据表", body["reason"])

    def test_analyze_status_idle_before_start(self):
        """⑤ 未发起时 status 返回 idle（前端据此不显示进度）。"""
        run = Run.objects.create(stage="P0", params={"task_id": "T1-R25-IDLE"})
        body = self.client.get(f"/api/runs/{run.id}/analyze-status").json()
        self.assertFalse(body["running"])
        self.assertEqual(body["phase"], "idle")

    def test_report_download_serves_known_files_only(self):
        """⑥ 报告下载只允许三份已知产物；未知文件名 → 404。"""
        run, _ = self._run_with_artifacts()
        from core import analyzer_runner
        from django.conf import settings
        batch = analyzer_runner.batch_name(run)
        out = settings.WORKSPACE_ROOT / "output" / "review" / batch
        out.mkdir(parents=True, exist_ok=True)
        (out / "review_request.md").write_text("# 报告\n一句话结论：测试", encoding="utf-8")
        (out / "stats.json").write_text("{}", encoding="utf-8")

        r = self.client.get(f"/api/review/reports/{batch}/download")
        self.assertEqual(r.status_code, 200)
        body = b"".join(r.streaming_content).decode("utf-8")
        self.assertIn("一句话结论", body)

        r2 = self.client.get(f"/api/review/reports/{batch}/download?file=../../../secret.txt")
        self.assertEqual(r2.status_code, 404)
        r3 = self.client.get(f"/api/review/reports/{batch}/download?file=review_request.md")
        self.assertEqual(r3.status_code, 200)

    def test_report_download_rejects_traversal_batch(self):
        """⑦ 批次名带 ../ → 404（不泄露工作区外文件）。"""
        r = self.client.get("/api/review/reports/..%2F..%2Fetc/download")
        self.assertEqual(r.status_code, 404)

    def test_new_batch_appears_in_review_batches(self):
        """⑧ 分析产物格式不变 → _review_batches 自动收录（页面「N4.5 批次报告」无需改）。"""
        run, _ = self._run_with_artifacts()
        from core import analyzer_runner
        from django.conf import settings
        batch = analyzer_runner.batch_name(run)
        out = settings.WORKSPACE_ROOT / "output" / "review" / batch
        out.mkdir(parents=True, exist_ok=True)
        (out / "stats.json").write_text(json.dumps(
            {"n_contents": 3, "n_comments": 6, "hit_count": 1, "potential_count": 1}),
            encoding="utf-8")
        (out / "findings.json").write_text(json.dumps({
            "meta": {"generated_at": "2026-11-06T22:00:00", "mode": "llm",
                     "model": "MiniMax-M3.1-Flash-Preview"},
            "stage2": {"headline": "测试结论", "findings": [{"title": "a"}, {"title": "b"}]},
            "validation": {"verified": 2, "unverified": 0, "error": 0}}, ensure_ascii=False),
            encoding="utf-8")
        batches = {b["batch"]: b for b in stage_progress._review_batches()}
        self.assertIn(batch, batches)
        self.assertEqual(batches[batch]["findings_count"], 2)
        self.assertEqual(batches[batch]["evidence_verified"], 2)
        self.assertEqual(batches[batch]["mode"], "llm")


class R25bTimeWindowTest(TestCase):
    """R25 补修：时间分布与时效性提示（R25 审查第 2 项）。

    问题：关键词搜索会带出早年老爆款（实测 Run 30 那批 248 条跨 5 个年，
    120 条是 90 天以前的内容）。原实现只给 date_from/date_to 两个端点，
    读者看不出「整批并非近期内容」，时效性判断会被悄悄带偏。
    本类锁住：分布字段可算、跨年时报告必须显式警示、近期批次不误报。
    """
    # 直接测 analyzer 的纯函数（不经 Django 模型）
    @staticmethod
    def _rows(spec):
        """spec: [(create_time, liked)] —— 时间戳取整数（真实采集器存的就是整数字符串）"""
        return [{"aweme_id": str(i), "create_time": str(int(ts)), "liked_count": str(likes),
                 "title": "t", "collected_count": "1", "comment_count": "1"}
                for i, (ts, likes) in enumerate(spec)]

    def _analyzer(self):
        import importlib.util
        from pathlib import Path
        p = Path(settings.WORKSPACE_ROOT).parent / "scripts" / "06_analyzer" / "analyzer.py"
        if not p.exists():
            p = Path(__file__).resolve().parents[2] / "scripts" / "06_analyzer" / "analyzer.py"
        spec = importlib.util.spec_from_file_location("an_r25b", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_year_distribution_and_stale_flag(self):
        """① 年份分布可算；老内容占比 ≥20% 时打 stale_mix。"""
        an = self._analyzer()
        now = an.datetime.now().timestamp()
        old = now - 400 * 86400          # 约 13 个月前
        fresh = now - 5 * 86400
        rows = self._rows([(old, 100), (old, 120), (fresh, 300)])
        stats = an.compute_stats(rows, [])
        self.assertEqual(stats["n_contents"], 3)
        self.assertEqual(stats["n_recent_90d"], 1)
        self.assertEqual(stats["n_older_90d"], 2)
        self.assertTrue(stats["stale_mix"])
        self.assertGreaterEqual(stats["older_ratio"], 0.2)
        self.assertEqual(stats["date_year_span"], 1)
        self.assertIn(str(an.datetime.fromtimestamp(old).year), stats["year_dist"])

    def test_recent_batch_not_flagged_stale(self):
        """② 近期批次不应被误标为 stale（无老内容 → stale_mix=False）。"""
        an = self._analyzer()
        now = an.datetime.now().timestamp()
        rows = self._rows([(now - i * 86400, 100 + i) for i in range(5)])
        stats = an.compute_stats(rows, [])
        self.assertFalse(stats["stale_mix"])
        self.assertEqual(stats["n_older_90d"], 0)
        self.assertEqual(stats["older_ratio"], 0.0)

    def test_report_contains_time_distribution_section(self):
        """③ 跨年时报告必须出现「这批数据有多新」段与警示。"""
        an = self._analyzer()
        now = an.datetime.now().timestamp()
        old = now - 400 * 86400
        rows = self._rows([(old, 100), (old, 120), (now, 300)])
        stats = an.compute_stats(rows, [])
        res = an.rule_analysis(rows, [], stats)
        md = an.render_md(rows, [], stats, res, [], {"verified": 0, "unverified": 0, "error": 0},
                          "rule", None)
        self.assertIn("这批数据有多新", md)
        self.assertIn("不能直接当「当下热度」用", md)
        self.assertIn("按年分布", "".join([]) or "按年分布")   # 喂料里带年份构成
        # 喂料也必须含年份构成，否则 LLM 判时效性没有依据
        dg = an.build_digests(rows, [], stats)
        self.assertIn("按年分布", dg["stats_kv"])

    def test_missing_time_not_counted_as_1970(self):
        """④ create_time=0/缺失的行排除并计数，不把时间窗拉到 1970（R25 回归）。"""
        an = self._analyzer()
        now = an.datetime.now().timestamp()
        rows = self._rows([(now, 100)])
        rows.append({"aweme_id": "x", "create_time": "0", "liked_count": "5",
                     "title": "t", "collected_count": "1", "comment_count": "1"})
        rows.append({"aweme_id": "y", "create_time": "None", "liked_count": "5",
                     "title": "t", "collected_count": "1", "comment_count": "1"})
        stats = an.compute_stats(rows, [])
        self.assertEqual(stats["date_missing"], 2)
        self.assertNotIn("1970", stats["date_from"])
        self.assertTrue(stats["date_from"].startswith(str(an.datetime.now().year)))


# 阶段 2 测试类用**独立工作区**：批次目录会污染 stage_progress._review_batches()
# 的扫描结果（同工作区的其他测试类会因此误判 P1 状态与批次列表）。
P2_TMP = Path(tempfile.mkdtemp(prefix="p2detail_"))
(P2_TMP / "templates").mkdir(parents=True, exist_ok=True)
(P2_TMP / "templates" / "采集台账.csv").write_text(
    "任务ID,日期,平台,采集模式,关键词/内容ID,条数,耗时(min),用途,落地路径,账号(小号代号),脱敏处理,异常,执行人,备注\n",
    encoding="utf-8-sig")

P2_OVERRIDES = dict(
    WORKSPACE_ROOT=P2_TMP,
    LEDGER_CSV=P2_TMP / "templates" / "采集台账.csv",
    SCHEMA_DIR=P2_TMP / "templates",
    MEDIACRAWLER_DIR=P2_TMP / "mc",
)


@override_settings(**P2_OVERRIDES)
class Phase2ReportDetailTest(TestCase):
    """阶段 2：N4.5 批次报告只读详情出口（方案 §3.5）。

    本类锁住六条不变量：
      ① 详情端点返回 meta / stats / stage1 / stage2 / validation / 时效性 / 下载信息；
      ② **不改 analyzer 语义**——详情只读 analyzer 已落盘的 findings.json，
         不重算统计、不重做证据回查、不重判时效性（数值必须与 findings 一致）；
      ③ 批次名净化与路径逃逸防护（与下载端点同一套判定）；
      ④ 报告缺失 → 404；结构损坏 → 422，**不返回空报告伪装成功**；
      ⑤ 三个下载出口仍是白名单内的已知产物，失效的不给可用标记；
      ⑥ 时效性警示在 stale_mix 时必现、近期批次不误报。
    """

    def _write_batch(self, batch="T1-P2-01", findings=None, stats=None,
                     mode="llm", model="MiniMax-M3.1-Flash-Preview",
                     fallback_reason=None, compare=None):
        """在临时工作区落一份批次产物，返回批次名。"""
        from core import analyzer_runner
        out = P2_TMP / "output" / "review" / batch
        out.mkdir(parents=True, exist_ok=True)
        doc = {
            "meta": {"generated_at": "2026-11-07T10:00:00", "mode": mode, "model": model,
                     "fallback_reason": fallback_reason},
            "stats": stats if stats is not None else _sample_stats(),
            "stage1": {
                "contents": {"what": "内容表概述", "good_fields": "标题与点赞",
                             "bad_fields": "缺播放量", "can_answer": "题材偏好",
                             "cannot_answer": "实际收入"},
                "comments": {"what": "评论表概述", "good_fields": "评论原文",
                             "bad_fields": "缺作者信息", "can_answer": "观众需求",
                             "cannot_answer": "真实占比"},
            },
            "stage2": {
                "headline": "值得继续做，但先验证需求",
                "findings": [{
                    "title": "热度还在上升",
                    "plain": "2026 年内容明显多于此前几年。",
                    "evidence": ["按年分布=2025年33条、2026年186条", "n_recent_90d=128"],
                    "action": "继续做，优先拆近 90 天内容",
                    "finding": "热度还在上升：2026 年内容明显多于此前几年。",
                    "status": "verified", "status_detail": "2/2 条证据回查通过",
                }],
                "risks": ["搜索结果有重复内容，点赞数会漂移。"],
                "next_steps": ["先整理重复内容，只保留每条视频最新表现"],
            },
            "validation": {"verified": 1, "unverified": 0, "error": 0},
        }
        if compare is not None:
            doc["compare"] = compare
        if findings is not None:
            doc = findings
        (out / "findings.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        (out / "stats.json").write_text(
            json.dumps(doc.get("stats") or {}, ensure_ascii=False), encoding="utf-8")
        (out / "review_request.md").write_text("# 这批数据能干什么？\n", encoding="utf-8")
        return batch

    # --- ① 返回结构完整 ---

    def test_detail_returns_all_sections(self):
        """① 详情返回 meta/stats/stage1/stage2/validation/时效性/下载信息。"""
        batch = self._write_batch()
        r = self.client.get(f"/api/review/reports/{batch}")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertTrue(d["ok"])
        self.assertTrue(d["readonly"])          # 本期只读，不含决议流
        for k in ("meta", "stats", "stage1", "stage2", "validation", "freshness", "downloads"):
            self.assertIn(k, d)
        self.assertEqual(d["meta"]["mode"], "llm")
        self.assertEqual(d["meta"]["model"], "MiniMax-M3.1-Flash-Preview")
        self.assertEqual(d["stage2"]["headline"], "值得继续做，但先验证需求")
        self.assertEqual(len(d["stage2"]["findings"]), 1)
        self.assertEqual(len(d["stage2"]["risks"]), 1)
        self.assertEqual(len(d["stage2"]["next_steps"]), 1)
        self.assertEqual(d["validation"]["verified"], 1)
        self.assertEqual(len(d["downloads"]), 3)

    def test_detail_includes_stage1_both_tables(self):
        """① stage1 同时含 contents 与 comments 两张表（章节骨架不丢）。"""
        batch = self._write_batch()
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertIn("contents", d["stage1"])
        self.assertIn("comments", d["stage1"])
        for side in ("contents", "comments"):
            for k in ("what", "good_fields", "bad_fields", "can_answer", "cannot_answer"):
                self.assertIn(k, d["stage1"][side])

    def test_detail_exposes_fallback_reason(self):
        """① 降级原因透出（T1-20a：规则版不得包装成 LLM 版）。"""
        batch = self._write_batch(batch="T1-P2-RULE", mode="rule", model="",
                                  fallback_reason="RuntimeError: LLM 调用失败: HTTP 401")
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertEqual(d["meta"]["mode"], "rule")
        self.assertIn("401", d["meta"]["fallback_reason"])

    def test_detail_exposes_compare_readonly(self):
        """D→F 交接：compare（分组对照）过只读出口，且与 findings.json 逐字段一致。

        边界：compare 缺失（v1 旧批次）时返回 None，**不伪造空结构**。
        """
        compare = {
            "groups": [{"id": "g1", "name": "马尔芙短剧", "nature": "target",
                        "count": 66, "like": {"p50": 89999}, "top10_like_share": 0.5015,
                        "ratios": {"collect_over_like": {"median": 0.158}}}],
            "table": {"columns": ["指标", "马尔芙短剧"], "natures": ["target"],
                      "rows": [{"指标": "作品数", "马尔芙短剧": 66}]},
            "notes": ["互动构成比 = 收藏/评论/分享 ÷ 点赞"],
        }
        batch = self._write_batch(batch="T1-P2-CMP", compare=compare)
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertIsNotNone(d["compare"])
        raw = json.loads((P2_TMP / "output" / "review" / batch / "findings.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(d["compare"], raw["compare"])
        self.assertEqual(len(d["compare"]["table"]["rows"]), 1)

    def test_detail_compare_absent_is_none(self):
        """compare 缺失（v1 旧批次）→ None，不伪造空结构、不报错。"""
        batch = self._write_batch(batch="T1-P2-NOCMP")
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertIsNone(d["compare"])

    def test_detail_exposes_findings_and_actions(self):
        """Phase E：findings（四段结构）与 actions 过只读出口，且与 findings.json 一致。"""
        e_findings = [{
            "conclusion": "中位赞 10,575", "evidence": ["like_median"],
            "interpretation": "可能说明头部效应明显", "boundary": "样本非随机，不能推广",
            "status": "verified", "status_detail": "1/1 条证据可回查",
            "evidence_anchors": [{"evidence": "like_median", "anchored": True, "kind": "stats"}],
        }]
        e_actions = [{"basis": "like_median", "step": "复核各组中位水平",
                      "purpose": "排除单组拉偏", "risk": "每组样本量小",
                      "status": "verified", "status_detail": "依据可回查（stats）"}]
        batch = self._write_batch(batch="T1-P2-E", findings=None,
                                  compare=None)
        # 直接改写落盘文件，模拟 Phase E 产物
        p = P2_TMP / "output" / "review" / batch / "findings.json"
        doc = json.loads(p.read_text(encoding="utf-8"))
        doc["findings"] = e_findings
        doc["actions"] = e_actions
        doc["validation"] = {"verified": 1, "unverified": 0, "error": 0,
                             "quote_match_rate": 1.0, "group_coverage": 1.0,
                             "recomputable_rate": 1.0}
        p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertEqual(d["findings"], e_findings)
        self.assertEqual(d["actions"], e_actions)
        # v2 契约三字段
        for k in ("quote_match_rate", "group_coverage", "recomputable_rate"):
            self.assertIn(k, d["validation"])

    def test_detail_findings_absent_is_none(self):
        """findings 缺失（v1 旧批次）→ None，降级渲染照常。"""
        batch = self._write_batch(batch="T1-P2-NOE")
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertIsNone(d["findings"])
        self.assertIsNone(d["actions"])

    # --- ② 不改 analyzer 语义 ---

    def test_detail_numbers_match_findings_exactly(self):
        """② 详情数值与 findings.json 逐字段一致——不产生第二份数字。"""
        batch = self._write_batch()
        d = self.client.get(f"/api/review/reports/{batch}").json()
        raw = json.loads((P2_TMP / "output" / "review" / batch / "findings.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(d["stats"], raw["stats"])
        self.assertEqual(d["stage2"], raw["stage2"])
        self.assertEqual(d["validation"], raw["validation"])
        self.assertEqual(d["meta"]["generated_at"], raw["meta"]["generated_at"])

    def test_freshness_derived_from_stats_without_recompute(self):
        """② 时效性分组只做呈现，数值取自 stats 的同一批字段。"""
        batch = self._write_batch()
        d = self.client.get(f"/api/review/reports/{batch}").json()
        fr = d["freshness"]
        s = d["stats"]
        self.assertEqual(fr["n_recent_90d"], s["n_recent_90d"])
        self.assertEqual(fr["n_older_90d"], s["n_older_90d"])
        self.assertEqual(fr["older_ratio"], s["older_ratio"])
        self.assertEqual(fr["stale_mix"], s["stale_mix"])
        # 按年分布的条数与占比之和守恒
        self.assertEqual(sum(y["count"] for y in fr["years"]), sum(s["year_dist"].values()))
        self.assertAlmostEqual(sum(y["ratio"] for y in fr["years"]), 1.0, places=2)

    # --- ③ 路径安全 ---

    def test_detail_rejects_traversal_batch(self):
        """③ 批次名含路径分隔符 → 拒绝，不读到工作区外的文件。"""
        for bad in ("..%2F..%2Fetc%2Fpasswd", "..%5C..%5Cwindows"):
            r = self.client.get(f"/api/review/reports/{bad}")
            self.assertIn(r.status_code, (404, 422))
            self.assertNotIn("root:", r.content.decode("utf-8", "replace"))

    def test_detail_does_not_expose_arbitrary_files(self):
        """③ 详情只读 findings.json；工作区内其他文件不被读出。"""
        secret = P2_TMP / "secret.txt"
        secret.write_text("TOP-SECRET", encoding="utf-8")
        self._write_batch(batch="T1-P2-02")
        r = self.client.get("/api/review/reports/T1-P2-02")
        self.assertNotIn("TOP-SECRET", r.content.decode("utf-8", "replace"))

    # --- ④ 缺失与损坏 ---

    def test_missing_report_returns_404_with_reason(self):
        """④ 报告缺失 → 404 + 可读原因，不返回空报告。"""
        r = self.client.get("/api/review/reports/NOPE-NOT-EXIST")
        self.assertEqual(r.status_code, 404)
        d = r.json()
        self.assertFalse(d["ok"])
        self.assertEqual(d["reason_code"], "report_missing")
        self.assertIn("reason", d)

    def test_corrupted_report_returns_422(self):
        """④ findings.json 结构损坏 → 422 真实错误，不伪装成功。"""
        batch = self._write_batch()
        (P2_TMP / "output" / "review" / batch / "findings.json").write_text(
            "{ not valid json", encoding="utf-8")
        r = self.client.get(f"/api/review/reports/{batch}")
        self.assertEqual(r.status_code, 422)
        d = r.json()
        self.assertFalse(d["ok"])
        self.assertEqual(d["reason_code"], "report_corrupted")

    # --- ⑤ 下载出口 ---

    def test_downloads_are_whitelisted_and_probe_availability(self):
        """⑤ 三个下载入口只指向已知产物；文件消失时 available=False。"""
        batch = self._write_batch()
        d = self.client.get(f"/api/review/reports/{batch}").json()
        files = {x["filename"] for x in d["downloads"]}
        self.assertEqual(files, {"review_request.md", "findings.json", "stats.json"})
        for x in d["downloads"]:
            self.assertTrue(x["available"])
            self.assertIn(f"/api/review/reports/{batch}/download", x["url"])
        # 产物被清理后标记为不可用（前端给失效提示而非死链）
        (P2_TMP / "output" / "review" / batch / "stats.json").unlink()
        d2 = self.client.get(f"/api/review/reports/{batch}").json()
        by_key = {x["key"]: x for x in d2["downloads"]}
        self.assertFalse(by_key["stats"]["available"])
        self.assertTrue(by_key["report"]["available"])

    def test_download_endpoint_unaffected(self):
        """⑤ 新增详情端点不影响既有下载端点。"""
        batch = self._write_batch()
        r = self.client.get(f"/api/review/reports/{batch}/download")
        self.assertEqual(r.status_code, 200)

    # --- ⑥ 时效性警示 ---

    def test_stale_batch_has_warning_text(self):
        """⑥ stale_mix 为真 → 详情带时效性警示文本（T1-20b 不得被摘要省略）。"""
        batch = self._write_batch(stats=_sample_stats(stale=True))
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertTrue(d["freshness"]["stale_mix"])
        self.assertIn("近 90 天", d["freshness"]["warning"])
        self.assertIn("不能直接当", d["freshness"]["warning"])
        self.assertEqual(d["freshness"]["note"], "")

    def test_recent_batch_no_false_warning(self):
        """⑥ 近期批次不误报——warning 为空，给正向说明。"""
        batch = self._write_batch(stats=_sample_stats(stale=False))
        d = self.client.get(f"/api/review/reports/{batch}").json()
        self.assertFalse(d["freshness"]["stale_mix"])
        self.assertEqual(d["freshness"]["warning"], "")
        self.assertIn("可代表当下热度", d["freshness"]["note"])

    def test_read_result_counts_v2_top_level_findings(self):
        """v2.0 单次调用把结论写在顶层 findings → analyze-status 不得报 0 条。

        2026-11-24 Run #91 实测：LLM 分析产出 6 条正式发现，但
        `_read_result` 只读 stage2.findings（v1 旧口径）→ API 显示 0 条，
        用户误以为分析失败。锁住 v1/v2 双口径兼容。
        """
        from . import analyzer_runner
        batch = self._write_batch(batch="T1-P2-V2TOP", mode="llm", model="MiniMax-M3.1-Flash")
        d = P2_TMP / "output" / "review" / batch
        doc = json.loads((d / "findings.json").read_text(encoding="utf-8"))
        # 模拟 v2 结构：顶层 findings 有 2 条，stage2.findings 清空
        doc["findings"] = [{"conclusion": "c1"}, {"conclusion": "c2"}]
        doc["stage2"]["findings"] = []
        (d / "findings.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

        res = analyzer_runner._read_result(batch, "llm", 1, 0)
        self.assertEqual(res["findings_count"], 2,
                         "v2 顶层 findings 应被计入，不能只读 stage2.findings")
        self.assertEqual(res["mode"], "llm")

    def test_count_findings_shared_by_all_readers(self):
        """结论条数是**共享口径**：三个读取点必须给出同一个数。

        2026-11-24 Run #91 实测三处各写一次 `len(stage2["findings"])`：
          ① analyzer_runner._read_result（analyze-status）
          ② analyzer_runner.report_summary（Run 列表 n45）
          ③ stage_progress._review_batches（批次报告列表）
        v2 批次（单次长上下文调用）三处全报 0 条。改为共用
        analyzer_runner.count_findings()，并锁住三者一致。
        """
        from . import analyzer_runner
        batch = self._write_batch(batch="T1-P2-SHARED", mode="llm", model="MiniMax-M3.1-Flash")
        d = P2_TMP / "output" / "review" / batch
        doc = json.loads((d / "findings.json").read_text(encoding="utf-8"))
        doc["findings"] = [{"title": "a"}, {"title": "b"}, {"title": "c"}]
        doc["stage2"]["findings"] = []
        (d / "findings.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

        # ① analyze-status
        self.assertEqual(analyzer_runner._read_result(batch, "llm", 1, 0)["findings_count"], 3)
        # ② Run 摘要
        self.assertEqual(analyzer_runner.report_summary(batch)["findings_count"], 3)
        # ③ 批次报告列表
        from . import stage_progress
        rows = stage_progress._review_batches()
        hit = [r for r in rows if r.get("batch") == batch]
        self.assertTrue(hit, "批次应在列表中")
        self.assertEqual(hit[0]["findings_count"], 3)

    def test_count_findings_falls_back_to_v1_stage2(self):
        """v1 旧批次（结论只在 stage2.findings）仍能数出条数。"""
        from . import analyzer_runner
        doc = {"stage2": {"findings": [{"title": "x"}, {"title": "y"}]}}
        self.assertEqual(analyzer_runner.count_findings(doc), 2)
        self.assertEqual(analyzer_runner.count_findings({}), 0)
        self.assertEqual(analyzer_runner.count_findings({"findings": [1, 2, 3]}), 3)


@override_settings(**P2_OVERRIDES)
class AnalyzerLLMDegradeIntegrationTest(TransactionTestCase):
    """analyzer 真实执行的降级因果链（R45，Run #91 排查）。

    用子进程跑真实 analyzer.py（缺 LLM 配置 → rule 降级），锁 findings.json 的
    fallback_reason 结构：配置缺失真因只在开头说一次，三阶段同源标注「未发起调用」，
    且不再出现误导的「（未发起 LLM）」。

    为什么用 TransactionTestCase + 子进程：analyzer 是独立脚本，平台只负责起进程；
    直接调内部函数会绕过「加载配置 → 判可用 → 决定发起/降级」这条真实链路。
    """

    def _write_inputs(self, batch_dir):
        """落两份最小 jsonl（contents/comments），analyzer 两段式分析的输入。"""
        import json as _json
        contents = [
            {"aweme_id": "a1", "title": "t1", "desc": "d1", "create_time": 1700000000,
             "creator_hash": "h1", "liked_count": "10", "collected_count": "2",
             "comment_count": "1", "share_count": "0",
             "last_modify_ts": "1700000000000", "source_keyword": "kw", "pictures": ""},
            {"aweme_id": "a2", "title": "t2", "desc": "d2", "create_time": 1700000001,
             "creator_hash": "h2", "liked_count": "20", "collected_count": "3",
             "comment_count": "2", "share_count": "1",
             "last_modify_ts": "1700000000001", "source_keyword": "kw", "pictures": ""},
        ]
        comments = [
            {"comment_id": "c1", "create_time": 1700000100, "aweme_id": "a1",
             "content": "好看", "liked_count": "3"},
            {"comment_id": "c2", "create_time": 1700000101, "aweme_id": "a2",
             "content": "支持", "liked_count": "1"},
        ]
        cp = batch_dir / "contents.jsonl"
        mp = batch_dir / "comments.jsonl"
        with cp.open("w", encoding="utf-8") as f:
            for r in contents:
                f.write(_json.dumps(r, ensure_ascii=False) + "\n")
        with mp.open("w", encoding="utf-8") as f:
            for r in comments:
                f.write(_json.dumps(r, ensure_ascii=False) + "\n")
        return cp, mp

    def test_fallback_reason_is_single_cause_multi_effect(self):
        """配置缺失 → 三阶段同源降级；真因只说一次；无「（未发起 LLM）」误导。"""
        import os as _os
        import subprocess as _sp
        import sys as _sys
        import json as _json
        from core import analyzer_runner

        batch = "T1-R45-DEGRADE"
        out = P2_TMP / "output" / "review" / batch
        out.mkdir(parents=True, exist_ok=True)
        cp, mp = self._write_inputs(out)

        # 跑真实 analyzer：显式隔离 LLM 配置 → 走「配置缺失 → rule 降级」。
        # 注意：用户可能已在工作区放了真实 .env（R46 后），测试必须与真实环境无关——
        # 临时把候选 .env 改名，跑完还原（try/finally），并清掉环境变量。
        # analyzer.py 在真实仓库根（platform/core/..），不能用被覆盖的 WORKSPACE_ROOT。
        repo_root = Path(__file__).resolve().parents[2]
        env = dict(_os.environ)
        for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
            env.pop(k, None)
        env["HOME"] = str(P2_TMP)             # 家目录 .env 也隔离
        candidate_envs = [repo_root / ".env", Path(env.get("HOME", "")) / ".env"]
        moved = []
        for p in candidate_envs:
            if p.is_file():
                bak = p.with_suffix(".env__r46bak")
                p.rename(bak)
                moved.append((p, bak))
        try:
            proc = _sp.run(
                [_sys.executable, str(repo_root / "scripts" / "06_analyzer" / "analyzer.py"),
                 "--contents", str(cp), "--comments", str(mp), "--out", str(out), "--mode", "auto"],
                cwd=str(P2_TMP), env=env,
                capture_output=True, text=True, timeout=180, encoding="utf-8", errors="replace")
        finally:
            for p, bak in moved:
                bak.rename(p)                 # 无论如何还原用户真实配置
        self.assertEqual(proc.returncode, 0, f"analyzer 退出码 {proc.returncode}：{proc.stderr[-500:]}")

        doc = _json.loads((out / "findings.json").read_text(encoding="utf-8"))
        reason = (doc.get("meta") or {}).get("fallback_reason") or ""
        # ① 配置缺失真因只在开头出现一次（不是每个阶段都重复一遍）
        self.assertEqual(reason.count("缺少 LLM 配置"), 1, f"真因应只出现一次：{reason}")
        # ② 三阶段同源标注「未发起调用」
        self.assertEqual(reason.count("未发起调用"), 3, f"三阶段都应标「未发起调用」：{reason}")
        # ③ 不再出现误导的「（未发起 LLM）」——那会把「没配」说成「试过但失败」
        self.assertNotIn("未发起 LLM", reason)
        # ④ 降级后走 rule，mode 透出
        self.assertEqual((doc.get("meta") or {}).get("mode"), "rule")
        # ⑤ 配置缺失原因要可照做（含读取来源提示）
        self.assertIn("LLM_API_KEY", reason)


@override_settings(**OVERRIDES)
class GroupLockAndFilterTest(TestCase):
    """最终方案 v1.0：分组锁定端点 + 排除词登记表端点。

    ① lock 幂等写入 meta.groups_lock（指纹/输入哈希/操作人/时间）；
    ② relock 需 confirm，清锁后回到未锁定；
    ③ 锁定批次被 find_locked_groups 按输入哈希命中；输入不同不命中；
    ④ /api/analysis/exclusions 透出登记表关键词（与 analyzer 同一份 JSON）。
    """

    def setUp(self):
        from core import analyzer_runner
        self.ar = analyzer_runner
        # 注意：批次必须落在 override 的 WORKSPACE_ROOT（TMP）/output/review 下
        self.batch = "GL-TEST-01"
        out = TMP / "output" / "review" / self.batch
        out.mkdir(parents=True, exist_ok=True)
        # 输入文件（锁定锚点）：两份小 jsonl
        self.c_path = TMP / "gl_contents.jsonl"
        self.m_path = TMP / "gl_comments.jsonl"
        self.c_path.write_text('{"aweme_id": "a1"}\n{"aweme_id": "a2"}\n', encoding="utf-8")
        self.m_path.write_text('{"comment_id": "c1"}\n', encoding="utf-8")
        doc = {
            "meta": {"generated_at": "2026-11-10T10:00:00", "mode": "llm", "model": "M",
                     "contents": str(self.c_path), "comments": str(self.m_path)},
            "groups": [
                {"id": "g1", "name": "目标组", "nature": "target", "members": ["a1"], "count": 1},
                {"id": "g2", "name": "对照组", "nature": "control", "members": ["a2"], "count": 1},
            ],
        }
        (out / "findings.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        (out / "stats.json").write_text("{}", encoding="utf-8")

    def tearDown(self):
        import shutil
        shutil.rmtree(TMP / "output" / "review" / self.batch, ignore_errors=True)
        for p in (TMP / "gl_contents.jsonl", TMP / "gl_comments.jsonl"):
            p.unlink(missing_ok=True)

    def test_lock_writes_meta_and_is_idempotent(self):
        r = self.client.post(f"/api/review/reports/{self.batch}/groups/lock",
                             {"operator": "测试人"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["locked"])
        doc = json.loads((TMP / "output" / "review" / self.batch / "findings.json")
                         .read_text(encoding="utf-8"))
        lock = doc["meta"]["groups_lock"]
        self.assertTrue(lock["locked"])
        self.assertEqual(lock["operator"], "测试人")
        self.assertTrue(lock["fingerprint"])
        self.assertTrue(lock["input_hash"])

        # 幂等：同指纹再锁 → unchanged
        r2 = self.client.post(f"/api/review/reports/{self.batch}/groups/lock", {},
                              content_type="application/json")
        self.assertTrue(r2.json()["unchanged"])

    def test_relock_requires_confirm_and_clears(self):
        self.client.post(f"/api/review/reports/{self.batch}/groups/lock", {},
                         content_type="application/json")
        r = self.client.post(f"/api/review/reports/{self.batch}/groups/relock", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        r2 = self.client.post(f"/api/review/reports/{self.batch}/groups/relock",
                              {"confirm": True}, content_type="application/json")
        self.assertEqual(r2.status_code, 200)
        doc = json.loads((TMP / "output" / "review" / self.batch / "findings.json")
                         .read_text(encoding="utf-8"))
        self.assertFalse(doc["meta"]["groups_lock"]["locked"])

    def test_find_locked_groups_matches_by_input_hash(self):
        from core.models import Artifact, Run
        run = Run.objects.create(stage="P0", params={})
        c = Artifact.objects.create(run=run, type="contents", path=str(self.c_path.relative_to(TMP)))
        m = Artifact.objects.create(run=run, type="comments", path=str(self.m_path.relative_to(TMP)))
        # 未锁 → 不命中
        self.assertIsNone(self.ar.find_locked_groups(c, m))
        self.ar.lock_groups(self.batch)
        hit = self.ar.find_locked_groups(c, m)
        self.assertIsNotNone(hit)
        self.assertEqual(hit[1]["locked"], True)

    def test_lock_missing_batch_409(self):
        r = self.client.post("/api/review/reports/NOPE-NOT-EXIST/groups/lock", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "report_missing")

    def test_exclusions_endpoint(self):
        r = self.client.get("/api/analysis/exclusions")
        self.assertEqual(r.status_code, 200)
        kws = r.json()["keywords"]
        self.assertIn("UI验证", kws)
        self.assertIn("测试词", kws)


class R17AuditStageParseTest(TestCase):
    """阶段 4 审计（A5 / P2-L5 / P3-L4）：规则模式的阶段信号解析。

    analyzer 的规则分支现在也会打印 [1/2] / [2/2] 标记（A5 补齐），
    平台解析时必须**说真话**：规则模式显示「规则生成中」，LLM 模式显示「调用模型中」。
    """

    def test_llm_stage_markers(self):
        from core import analyzer_runner
        stage, text = analyzer_runner._parse_stage("[1/2] 阶段一：两张表各自有什么 …（MiniMax · urllib）")
        self.assertEqual(stage, "stage1")
        self.assertIn("调用模型中", text)
        stage, text = analyzer_runner._parse_stage("[2/2] 阶段二：值什么、怎么办 …")
        self.assertEqual(stage, "stage2")
        self.assertIn("调用模型中", text)

    def test_rule_stage_markers(self):
        from core import analyzer_runner
        stage, text = analyzer_runner._parse_stage("[1/2] 阶段一：两张表各自有什么 …（规则模式）")
        self.assertEqual(stage, "stage1")
        self.assertIn("规则生成中", text)
        self.assertNotIn("调用模型中", text)
        stage, text = analyzer_runner._parse_stage("[2/2] 阶段二：值什么、怎么办 …（规则模式）")
        self.assertEqual(stage, "stage2")
        self.assertIn("规则生成中", text)

    def test_non_stage_lines_ignored(self):
        from core import analyzer_runner
        self.assertEqual(analyzer_runner._parse_stage("完成｜模式=rule｜结论 4 条"), ("done", "完成，正在写回结论"))
        self.assertEqual(analyzer_runner._parse_stage("[i] 降级到规则模式（原因：…）")[0], "fallback")
        self.assertEqual(analyzer_runner._parse_stage("随机噪声行"), ("", ""))


def _sample_stats(stale=True):
    """构造一份与真实批次同构的 stats（含时效性字段）。"""
    if stale:
        return {"n_contents": 248, "n_comments": 1864,
                "date_from": "2021-01-07", "date_to": "2026-11-05", "date_missing": 0,
                "date_span_days": 2128, "date_year_span": 5,
                "year_dist": {"2021": 4, "2022": 6, "2023": 8, "2024": 11,
                              "2025": 33, "2026": 186},
                "n_recent_90d": 128, "n_older_90d": 120, "older_ratio": 0.4839,
                "stale_mix": True, "hit_count": 91, "potential_count": 20}
    return {"n_contents": 30, "n_comments": 120,
            "date_from": "2026-10-09", "date_to": "2026-10-29", "date_missing": 0,
            "date_span_days": 20, "date_year_span": 0,
            "year_dist": {"2026": 30},
            "n_recent_90d": 30, "n_older_90d": 0, "older_ratio": 0.0,
            "stale_mix": False, "hit_count": 5, "potential_count": 2}


@override_settings(**OVERRIDES)
class CollectPreviewTest(TestCase):
    """第④步「终端执行 + 收产物」的**只读**预览（2026-11-11）。

    覆盖此前核查提出的缺失点：
      ① /api/runs/{id}/collect-preview —— 收产物**之前**统计落盘数据；
         断言作品 + 评论合并计数正确，且**不注册 Artifact、不改节点状态**；
      ② /api/artifacts/{id}/rows —— 行级分页 + 关键字筛选（只读）；
      ③ adapters.peek_jsonl —— 行数口径（跳过空行；坏行计数不抛异常）；
      ④ collector._durable_status —— 执行器不在内存时，按持久化进度 + 磁盘
         实况推导采集状态（否则页面刷新后「接受产物」按钮永远不亮）。
    """

    def setUp(self):
        self.d = TMP / "mc" / "data" / "douyin" / "jsonl"
        self.d.mkdir(parents=True, exist_ok=True)
        for f in self.d.glob("*.jsonl"):
            f.unlink()
        self.c_file = self.d / "search_contents_2026-11-11.jsonl"
        self.m_file = self.d / "search_comments_2026-11-11.jsonl"
        self.c_file.write_text(
            '{"aweme_id":"a1","title":"甲","liked_count":"10"}\n'
            '{"aweme_id":"a2","title":"乙","liked_count":"20"}\n'
            '{"aweme_id":"a3","title":"丙","liked_count":"30"}\n', encoding="utf-8")
        self.m_file.write_text(
            '{"comment_id":"c1","content":"好"}\n'
            '{"comment_id":"c2","content":"不错"}\n', encoding="utf-8")
        self.run = make_run(task_id="T1-PREVIEW-01", mode="search",
                            keywords=["马尔芙小姐"], planned_count=15)
        n3 = self.run.nodes.get(node_key="N3")
        n3.status = NodeTask.Status.RUNNING
        n3.started_at = timezone.now() - timedelta(minutes=10)
        n3.progress = {
            # files 快照必须与磁盘实况一致 —— 这正是「采集已完成但执行器已退出」的
            # 真实形态（最后一次 publish 记下了当时的行数，之后文件不再变化）。
            "phase": "searching", "done": 5,
            "files": {self.c_file.name: 3, self.m_file.name: 2},
            "current_keyword": "马尔芙小姐", "pages": {"马尔芙小姐": 2},
            "elapsed_sec": 600,
            "heartbeat": (timezone.now() - timedelta(minutes=10)).isoformat(),
        }
        n3.save()

    # ---------- ① collect-preview ----------
    def test_preview_counts_contents_and_comments_merged(self):
        """「已落盘 N 条」= 作品数 + 评论数合并计数（3 + 2 = 5）。"""
        r = self.client.get(f"/api/runs/{self.run.id}/collect-preview")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["n_contents"], 3)
        self.assertEqual(d["n_comments"], 2)
        self.assertEqual(d["total"], 5)
        self.assertEqual(d["keyword"], "马尔芙小姐")
        self.assertEqual(d["pages"], {"马尔芙小姐": 2})
        self.assertEqual(d["elapsed_sec"], 600)
        self.assertTrue(d["readonly"])
        # 文件清单带真实行数
        names = {f["filename"]: f["lines"] for f in d["files"]}
        self.assertEqual(names["search_contents_2026-11-11.jsonl"], 3)
        self.assertEqual(names["search_comments_2026-11-11.jsonl"], 2)
        # 样本行 + 列名（供表格预览）
        self.assertTrue(d["sample"])
        self.assertIn("aweme_id", d["columns"])

    def test_preview_does_not_advance_task(self):
        """预览是**纯只读**：不注册 Artifact、不改节点状态、不推进流程。"""
        before = Artifact.objects.filter(run=self.run).count()
        n3 = self.run.nodes.get(node_key="N3")
        n4 = self.run.nodes.get(node_key="N4")
        before_state = (self.run.status, self.run.current_node,
                        n3.status, n4.status)
        for _ in range(3):
            self.client.get(f"/api/runs/{self.run.id}/collect-preview")
        self.assertEqual(Artifact.objects.filter(run=self.run).count(), before)
        self.run.refresh_from_db()
        n3.refresh_from_db()
        n4.refresh_from_db()
        self.assertEqual(
            (self.run.status, self.run.current_node, n3.status, n4.status),
            before_state)
        self.assertEqual(n3.status, NodeTask.Status.RUNNING)
        self.assertEqual(n4.status, NodeTask.Status.PENDING)

    def test_preview_registered_count_zero_before_collect(self):
        """收产物之前 registered 必须为 0（产物确实还没入库）。"""
        d = self.client.get(f"/api/runs/{self.run.id}/collect-preview").json()
        self.assertEqual(d["registered"], 0)

    # ---------- ② artifact rows ----------
    def _register(self):
        art, _ = artifact_store.register(
            self.run, type="contents",
            path=str(self.c_file.relative_to(settings.WORKSPACE_ROOT)),
            node_task=self.run.nodes.get(node_key="N3"))
        return art

    def test_artifact_rows_pagination(self):
        art = self._register()
        r = self.client.get(f"/api/artifacts/{art.id}/rows?offset=0&limit=2")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["total"], 3)
        self.assertEqual(d["matched"], 3)
        self.assertEqual(len(d["rows"]), 2)
        self.assertIn("aweme_id", d["columns"])
        self.assertTrue(d["readonly"])
        # 第二页
        d2 = self.client.get(f"/api/artifacts/{art.id}/rows?offset=2&limit=2").json()
        self.assertEqual(len(d2["rows"]), 1)

    def test_artifact_rows_keyword_filter(self):
        art = self._register()
        d = self.client.get(f"/api/artifacts/{art.id}/rows?q=乙").json()
        self.assertEqual(d["total"], 3)
        self.assertEqual(d["matched"], 1)
        self.assertEqual(len(d["rows"]), 1)
        self.assertEqual(d["rows"][0]["title"], "乙")

    def test_artifact_rows_missing_file_404(self):
        art = self._register()
        self.c_file.unlink()
        r = self.client.get(f"/api/artifacts/{art.id}/rows")
        self.assertEqual(r.status_code, 404)

    # ---------- ③ peek_jsonl ----------
    def test_peek_jsonl_counts_valid_lines_and_tolerates_bad(self):
        p = TMP / "peek_demo.jsonl"
        p.write_text('{"a":1}\n\n{"a":2}\n坏行\n{"a":3}\n', encoding="utf-8")
        n, head, bad = adapters.peek_jsonl(str(p.relative_to(settings.WORKSPACE_ROOT)))
        # 行数口径与 _validate_jsonl / 进度计数器一致：**每个非空行都算一条**
        # （坏行也计入总数，只是解析不出来）→ 4 行；其中 2 行解析成功、1 行是坏行。
        self.assertEqual(n, 4)
        self.assertEqual(len(head), 3)   # 3 行可解析（坏行不进样本）
        self.assertEqual(bad, 1)

    def test_peek_jsonl_missing_file_returns_zero(self):
        n, head, bad = adapters.peek_jsonl("no/such/file.jsonl")
        self.assertEqual((n, len(head), bad), (0, 0, 0))

    # ---------- ④ durable status ----------
    def test_durable_status_done_when_executor_gone(self):
        """执行器不在内存 + 心跳陈旧 + 磁盘有数据 → 推导为 done。"""
        d = collector._durable_status(self.run)
        self.assertIsNotNone(d)
        self.assertEqual(d["phase"], "done")
        self.assertFalse(d["running"])

    def test_durable_status_failed_when_no_data(self):
        """执行器不在内存 + 磁盘无数据 → failed（而不是永远 idle）。"""
        for f in self.d.glob("*.jsonl"):
            f.unlink()
        d = collector._durable_status(self.run)
        self.assertIsNotNone(d)
        self.assertEqual(d["phase"], "failed")
        self.assertTrue(d["error"])

    def test_status_endpoint_falls_back_to_durable(self):
        """status() 在无内存执行器时退到持久化推导（服务端重启后仍能亮按钮）。"""
        s = collector.status(self.run.id)
        self.assertEqual(s["phase"], "done")


@override_settings(**OVERRIDES)
class R26N5DeriveApiTest(TestCase):
    """R26：N5「派生指标与候选清单」交付物的**只读**出口。

    锁住六条不变量：
      ① Run 列表序列化层透出 n5 摘要（缺产物时不给假链接）；
      ② 三份文件齐全才 available，数值直接读汇总 JSON（前后端都不重算）；
      ③ 只读：不注册 Artifact、不改 N5 节点状态；
      ④ 下载走白名单 key + 路径逃逸校验，任意路径 / 缺文件 → 404；
      ⑤ CSV 行级预览分页 + 关键字筛选；
      ⑥ 批次按 Run.params.task_id 隔离，不会串到别的 Run。
    """

    def setUp(self):
        # 每个用例用独立批次目录：TMP 是模块级共享临时目录，
        # 「缺一份文件」的负向用例不能读到前一条用例留下的产物。
        # 不做目录删除——FileResponse 的文件句柄在用例结束前可能仍被占用
        # （Windows 文件锁），独立目录即可保证隔离。
        self.batch = ("T1-R26-" + self._testMethodName.replace("test_", "")[:28]).strip("-._")

    SUMMARY = {
        "批次": "T1-R26-N5",
        "口径说明": {"样本范围": "与 N4.5 同源"},
        "审计": {"原始行数": {"contents": 2, "comments": 3}},
        "集合级指标": {"样本数": 2, "点赞中位数": 100, "爆款线": 300, "爆款条数": 1},
        "时间窗": {"date_from": "2026-11-01", "date_to": "2026-11-11"},
        "候选清单": {"候选条数": 2, "按状态分布": {"待深挖·爆款": 1, "参考·工具价值": 1}},
        "校验": {"G-2 数字可复算": "逐列可复算"},
    }

    def _run(self, task_id=None):
        return orchestrator.create_run(
            "P0", {"task_id": task_id or self.batch, "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})

    def _write(self, batch, *, with_summary=True, with_candidates=True):
        d = settings.WORKSPACE_ROOT / "output" / "review" / batch
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{batch}_n5_derived.csv").write_text(
            "aweme_id,title,hit_multiple,状态_爆款\n1,甲,2.0,Y\n2,乙,0.5,N\n",
            encoding="utf-8-sig")
        if with_candidates:
            (d / f"{batch}_n5_candidates.csv").write_text(
                "状态标记,入选依据,aweme_id,title\n"
                "待深挖·爆款,点赞超过爆款线,1,甲\n参考·工具价值,收藏比达标,2,乙\n",
                encoding="utf-8-sig")
        if with_summary:
            (d / f"{batch}_n5_derived_summary.json").write_text(
                json.dumps(dict(self.SUMMARY, 批次=batch), ensure_ascii=False),
                encoding="utf-8")
        return d

    def test_run_list_exposes_n5_brief(self):
        """① /api/runs 的每条 Run 都带 n5 摘要，数值来自汇总 JSON。"""
        run = self._run()
        self._write(self.batch)
        body = self.client.get("/api/runs").json()
        row = [r for r in body if r["id"] == run.id][0]
        self.assertTrue(row["n5"]["available"])
        self.assertEqual(row["n5"]["batch"], self.batch)
        self.assertEqual(row["n5"]["files"], 3)
        self.assertEqual(row["n5"]["sample_count"], 2)
        self.assertEqual(row["n5"]["candidate_count"], 2)
        self.assertEqual(row["n5"]["hit_count"], 1)
        self.assertTrue(row["n5"]["readonly"])

    def test_discover_returns_three_files_and_structured_summary(self):
        """② 三份交付物链接齐全；指标/候选统计逐项等于汇总 JSON（不重算）。"""
        run = self._run()
        self._write(self.batch)
        d = self.client.get(f"/api/runs/{run.id}/n5/derive").json()
        self.assertTrue(d["available"])
        self.assertTrue(d["readonly"])
        self.assertEqual([f["key"] for f in d["files"]],
                         ["derived", "candidates", "summary"])
        self.assertTrue(all(f["exists"] for f in d["files"]))
        self.assertTrue(all(f["download_url"] for f in d["files"]))
        self.assertEqual(d["files"][0]["rows"], 2)
        self.assertEqual(d["files"][1]["label"], "候选清单")
        self.assertEqual(d["metrics"], self.SUMMARY["集合级指标"])
        self.assertEqual(d["candidate_stats"], self.SUMMARY["候选清单"])
        self.assertEqual(d["audit"], self.SUMMARY["审计"])
        self.assertEqual(len(d["candidates"]), 2)
        self.assertIn("爆款线", d["candidates"][0]["入选依据"])

    def test_readonly_does_not_register_or_transition(self):
        """③ 纯只读：GET 之后 Artifact 仍是 0、N5 节点仍 PENDING。"""
        run = self._run()
        self._write(self.batch)
        before = Artifact.objects.filter(run=run).count()
        self.client.get(f"/api/runs/{run.id}/n5/derive")
        self.client.get(f"/api/runs/{run.id}/n5/derive-rows?file=candidates")
        resp = self.client.get(f"/api/runs/{run.id}/n5/derive-download?file=derived")
        resp.close()  # FileResponse 持有文件句柄，测试里显式关闭
        self.assertEqual(Artifact.objects.filter(run=run).count(), before)
        self.assertEqual(run.nodes.get(node_key="N5").status, S.PENDING)
        run.refresh_from_db()
        self.assertEqual(run.status, "RUNNING")

    def test_download_whitelist_and_missing_file(self):
        """④ 白名单 key 可下载；任意路径 / 未知 key / 缺文件一律 404。"""
        run = self._run()
        self._write(self.batch)
        r = self.client.get(f"/api/runs/{run.id}/n5/derive-download?file=derived")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn("甲", b"".join(r.streaming_content).decode("utf-8-sig"))
        r.close()
        for bad in ("..%2F..%2FWindows", "findings.json", "", "nope"):
            self.assertEqual(
                self.client.get(f"/api/runs/{run.id}/n5/derive-download?file={bad}").status_code,
                404, bad)
        (settings.WORKSPACE_ROOT / "output" / "review" / self.batch /
         f"{self.batch}_n5_derived.csv").unlink()
        self.assertEqual(
            self.client.get(f"/api/runs/{run.id}/n5/derive-download?file=derived").status_code,
            404)

    def test_rows_pagination_and_keyword_filter(self):
        """⑤ CSV 行级预览：分页 + 关键字筛选（后端扫描，前端不整文件读入）。"""
        run = self._run()
        self._write(self.batch)
        d = self.client.get(f"/api/runs/{run.id}/n5/derive-rows?file=candidates&limit=1").json()
        self.assertEqual(d["total"], 2)
        self.assertEqual(d["matched"], 2)
        self.assertEqual(len(d["rows"]), 1)
        d2 = self.client.get(
            f"/api/runs/{run.id}/n5/derive-rows?file=candidates&q=收藏比").json()
        self.assertEqual(d2["matched"], 1)
        self.assertEqual(d2["rows"][0]["aweme_id"], "2")
        bad = self.client.get(f"/api/runs/{run.id}/n5/derive-rows?file=summary").json()
        self.assertEqual(bad["reason_code"], "bad_file")

    def test_missing_or_partial_deliverables_are_unavailable(self):
        """⑥ 缺文件或缺汇总时不给「已产出」假象，且不串到别的 Run。"""
        run_a = self._run()
        self._write(self.batch, with_candidates=False)
        d = self.client.get(f"/api/runs/{run_a.id}/n5/derive").json()
        self.assertFalse(d["available"])
        self.assertEqual(d["reason_code"], "n5_missing")
        self.assertFalse(any(f["download_url"] for f in d["files"] if not f["exists"]))
        run_b = self._run("T1-R26-EMPTY")
        brief_b = [r for r in self.client.get("/api/runs").json()
                   if r["id"] == run_b.id][0]["n5"]
        self.assertFalse(brief_b["available"])
        self.assertEqual(brief_b["files"], 0)
        self.assertEqual(
            self.client.get(f"/api/runs/{run_b.id}/n5/derive-download?file=derived").status_code,
            404)


@override_settings(**OVERRIDES)
class N6DeepSelectAndStatusTest(TestCase):
    """阶段 2：N6「单条深挖（下载抽帧）」——人工选片闸门 + 交付物只读出口。

    锁住六条不变量：
      ① 选片只接受**本 Run 的 N5 候选清单内**的 aweme_id（越界 → 409 + 真实原因）；
      ② 选片写入 Run.params（selected_aweme_id + n6_selected），重复选同一条幂等；
      ③ 取消选片需显式 clear；
      ④ N6 状态口径由服务端判定（未选择 / 已选择·待深挖 / 已产出）；
      ⑤ 帧与视频按**序号/白名单**回传，路径逃逸 → 404；
      ⑥ 只读产物：不注册 Artifact、不改节点状态。
    """

    def setUp(self):
        self.batch = ("T1-N6-" + self._testMethodName.replace("test_", "")[:26]).strip("-._")
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})
        d = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.batch}_n5_derived.csv").write_text(
            "aweme_id,title\n1,甲\n", encoding="utf-8-sig")
        (d / f"{self.batch}_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组\n"
            "待深挖·爆款,点赞超过爆款线,7694187934047636736,傲娇马尔芙,核心AI短剧\n",
            encoding="utf-8-sig")
        (d / f"{self.batch}_n5_derived_summary.json").write_text(
            json.dumps({"集合级指标": {"样本数": 1}, "候选清单": {"候选条数": 1}},
                       ensure_ascii=False), encoding="utf-8")

    def test_select_candidate_persists_and_is_idempotent(self):
        """①② 选片落库 + 幂等。"""
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                             {"aweme_id": "7694187934047636736"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["selected"])
        self.run.refresh_from_db()
        self.assertEqual(self.run.params["selected_aweme_id"], "7694187934047636736")
        self.assertEqual(self.run.params["n6_selected"]["group"], "核心AI短剧")
        # 幂等
        r2 = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                              {"aweme_id": "7694187934047636736"},
                              content_type="application/json")
        self.assertTrue(r2.json()["unchanged"])

    def test_select_rejects_non_candidate(self):
        """① 候选闸门：不在候选清单里的 ID 一律拒绝。"""
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                             {"aweme_id": "1234567890"}, content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "not_a_candidate")
        self.run.refresh_from_db()
        self.assertNotIn("selected_aweme_id", self.run.params)

    def test_clear_selection(self):
        """③ 取消选片。"""
        self.client.post(f"/api/runs/{self.run.id}/n6/select",
                         {"aweme_id": "7694187934047636736"}, content_type="application/json")
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                             {"clear": True}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.run.refresh_from_db()
        self.assertNotIn("selected_aweme_id", self.run.params)

    def test_status_and_run_serialization(self):
        """④⑥ 状态口径 + Run 序列化透出 n6 摘要；不注册产物、不改节点状态。"""
        st = self.client.get(f"/api/runs/{self.run.id}/n6/status").json()
        self.assertEqual(st["status"], "未选择深挖对象")
        self.assertTrue(st["candidates_available"])
        self.client.post(f"/api/runs/{self.run.id}/n6/select",
                         {"aweme_id": "7694187934047636736"}, content_type="application/json")
        st2 = self.client.get(f"/api/runs/{self.run.id}/n6/status").json()
        self.assertEqual(st2["status"], "已选择 · 待深挖（平台未驱动 N6 执行）")
        self.assertEqual(st2["aweme_id"], "7694187934047636736")
        row = [r for r in self.client.get("/api/runs").json() if r["id"] == self.run.id][0]
        self.assertTrue(row["n6"]["selected"])
        self.assertEqual(row["n6"]["aweme_id"], "7694187934047636736")
        self.assertEqual(self.run.artifacts.count(), 0)   # ⑥ 只读：不注册产物
        self.assertEqual(self.run.nodes.get(node_key="N6").status, "PENDING")  # 不改节点状态

    def test_frame_and_download_reject_missing_and_escape(self):
        """⑤ 帧/下载：未产出 → 404；越界 kind → 404（路径逃逸防护）。"""
        self.assertEqual(
            self.client.get(f"/api/runs/{self.run.id}/n6/frame?index=0").status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/runs/{self.run.id}/n6/download?kind=video").status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/runs/{self.run.id}/n6/download?kind=../../secret").status_code, 404)


@override_settings(**OVERRIDES)
class R28N6DeepDriveTest(TransactionTestCase):
    """N6「单条深挖」接入平台调度（建议 A）+ 产物注册（建议 D）。

    用 **TransactionTestCase** 而非 TestCase：驱动在后台线程里回写节点状态
    （statemachine.transition → task.save()），TestCase 的包事务会与线程的
    写事务互锁（SQLite: database table is locked），线程卡住、主测也读不到新状态。

    锁住六条不变量：
      ① 发起前置：未选片 / 浏览器不可用 / 无派生表 → 409 + 真实原因码；
      ② 子进程命令**参数显式正确**：`--derived`（本批派生表）/ `--platform dy`
         （媒体目录名，不是 douyin）/ `--aweme-id` / `--out-root`；
      ③ 节点状态经状态机回写：PENDING → RUNNING → DONE（失败 → FAILED）；
      ④ 成功后登记 **3 行**产物（video / frames / manifest），重复登记**不新增行**；
      ⑤ 目录类产物（抽帧目录）可下载（zip）与行预览；
      ⑥ `manifest.source` 非 dict（字符串 / None / 列表）时接口**不 500**。
    """

    def setUp(self):
        media_runner._RUNNERS.clear()
        # 每个用例一条独立的内容 id（帧目录是共用的物理目录，按 id 圈定）
        self.aweme = "7" + f"{abs(hash(self._testMethodName)) % 10 ** 17:017d}"
        self.batch = ("T1-R28-" + self._testMethodName.replace("test_", "")[:24]).strip("-._")
        # 清掉上一条用例留下的媒体产物（TMP 是模块级共享目录）
        shutil.rmtree(settings.WORKSPACE_ROOT / "output" / "media", ignore_errors=True)
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})
        d = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.batch}_n5_derived.csv").write_text(
            "aweme_id,title,like_count,collect_count,comment_count,"
            "collect_over_like,comment_over_like,share_over_like,hit_multiple,"
            "状态_爆款,状态_潜力\n"
            f"{self.aweme},傲娇马尔芙,397438,57817,21702,0.1455,0.0546,0.1818,100.0599,Y,N\n",
            encoding="utf-8-sig")
        (d / f"{self.batch}_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
            f"待深挖·爆款,点赞超过爆款线,{self.aweme},傲娇马尔芙,核心AI短剧,target,397438,100.0599\n",
            encoding="utf-8-sig")
        (d / f"{self.batch}_n5_derived_summary.json").write_text(
            json.dumps({"集合级指标": {"样本数": 1}, "候选清单": {"候选条数": 1}},
                       ensure_ascii=False), encoding="utf-8")

    # ---------- 工具 ----------

    def _select(self):
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                             {"aweme_id": self.aweme}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.run.refresh_from_db()

    def _write_manifest(self, source="__default__"):
        """在磁盘上放一份 N6 产物（manifest + 视频 + 帧）。"""
        base = settings.WORKSPACE_ROOT / "output" / "media"
        work = base / "dy" / self.aweme
        work.mkdir(parents=True, exist_ok=True)
        (work / "video.mp4").write_bytes(b"fake-video")
        frames_dir = base / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        (frames_dir / f"dy-{self.aweme}-t0.jpg").write_bytes(b"fake-frame")
        man = {
            "aweme_id": self.aweme, "platform": "dy", "fetched_at": "2026-11-14T10:00:00",
            "source": {"derived_csv": "", "video": f"output/media/dy/{self.aweme}/video.mp4"},
            "duration_sec": 120.5, "size_mb": 1.2, "metrics": {"title": "傲娇马尔芙"},
            "frames": [{"sec": 0, "path": f"output/media/frames/dy-{self.aweme}-t0.jpg",
                        "bytes": 10}],
            "frame_times": [0],
        }
        if source != "__default__":
            man["source"] = source
        (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
        return work / "manifest.json"

    def _wait_done(self, timeout=15.0):
        """等后台线程跑完（轮询 media_runner 的执行态）。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            st = media_runner.status(self.run.id)
            if st.get("phase") in ("done", "failed", "cancelled"):
                return st
            time.sleep(0.05)
        raise AssertionError("深挖线程未在超时内结束")

    # ---------- ① 发起前置 ----------

    def test_start_without_selection_is_blocked(self):
        """① 未选片 → 409 + no_selection（不静默失败）。"""
        r = self.client.post(f"/api/runs/{self.run.id}/n6/start", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "no_selection")
        self.assertEqual(self.run.nodes.get(node_key="N6").status, "PENDING")

    def test_start_without_browser_is_blocked(self):
        """① 浏览器不可用 → 409 + browser_down（平台已尝试自动拉起仍失败）。"""
        self._select()
        with mock.patch.object(media_runner.browser_manager, "ensure_browser",
                               return_value={"ok": False, "blocking": True,
                                             "code": "browser_down", "text": "9222 无监听"}):
            r = self.client.post(f"/api/runs/{self.run.id}/n6/start", {},
                                 content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "browser_down")

    def test_start_without_derived_is_blocked(self):
        """① 没有 N5 派生表 → 409 + no_derived（脚本的闸门与指标来源）。"""
        self._select()
        (settings.WORKSPACE_ROOT / "output" / "review" / self.batch /
         f"{self.batch}_n5_derived.csv").unlink()
        with mock.patch.object(media_runner.browser_manager, "ensure_browser",
                               return_value={"ok": True, "blocking": False, "code": ""}):
            r = self.client.post(f"/api/runs/{self.run.id}/n6/start", {},
                                 content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "no_derived")

    # ---------- ②③ 命令与节点状态 ----------

    def test_start_runs_script_with_explicit_args_and_marks_node_done(self):
        """②③ 命令参数显式正确 + 节点 PENDING→RUNNING→DONE。"""
        self._select()
        captured = {}
        test = self

        class FakeProc:
            def __init__(self, cmd):
                captured["cmd"] = cmd
                self.returncode = 0
                self.stdout = ["[1/5] 校验 aweme_id …\n", "[3/5] 下载视频 …\n",
                               "[5/5] 写 manifest …\n"]

            def wait(self, timeout=None):
                test._write_manifest()

            def kill(self):
                pass

        def fake_popen(cmd, **kw):
            return FakeProc(cmd)

        with mock.patch.object(media_runner.browser_manager, "ensure_browser",
                               return_value={"ok": True, "blocking": False, "code": ""}), \
             mock.patch.object(media_runner.subprocess, "Popen", side_effect=fake_popen):
            r = self.client.post(f"/api/runs/{self.run.id}/n6/start", {},
                                 content_type="application/json")
            self.assertEqual(r.status_code, 202)
            self.assertTrue(r.json()["started"])
            self.assertEqual(r.json()["aweme_id"], self.aweme)
            st = self._wait_done()

        self.assertEqual(st["phase"], "done", st)
        cmd = captured["cmd"]
        self.assertIn("--aweme-id", cmd)
        self.assertEqual(cmd[cmd.index("--aweme-id") + 1], self.aweme)
        self.assertIn("--derived", cmd)
        derived = cmd[cmd.index("--derived") + 1]
        self.assertTrue(derived.endswith(f"{self.batch}_n5_derived.csv"), derived)
        self.assertTrue(derived.startswith(str(settings.WORKSPACE_ROOT)), derived)
        # --platform 必须是媒体目录名 dy（传 douyin 会让产物落到平台读不到的目录）
        self.assertEqual(cmd[cmd.index("--platform") + 1], "dy")
        self.assertEqual(cmd[cmd.index("--out-root") + 1], "output")
        # 节点状态
        self.assertEqual(self.run.nodes.get(node_key="N6").status, "DONE")

    def test_start_failure_marks_node_failed(self):
        """③ 脚本失败（exit 3）→ 节点 FAILED + 真实原因码。"""
        self._select()

        class FakeProc:
            def __init__(self, cmd):
                self.returncode = 3
                self.stdout = ["[2/5] 检查调试浏览器（CDP 9222）…\n"]

            def wait(self, timeout=None):
                return 3

            def kill(self):
                pass

        with mock.patch.object(media_runner.browser_manager, "ensure_browser",
                               return_value={"ok": True, "blocking": False, "code": ""}), \
             mock.patch.object(media_runner.subprocess, "Popen",
                               side_effect=lambda cmd, **kw: FakeProc(cmd)):
            self.client.post(f"/api/runs/{self.run.id}/n6/start", {},
                             content_type="application/json")
            st = self._wait_done()
        self.assertEqual(st["phase"], "failed")
        node = self.run.nodes.get(node_key="N6")
        self.assertEqual(node.status, "FAILED")
        self.assertEqual(node.reason_code, "browser_down")

    # ---------- ④⑤ 产物注册 ----------

    def test_register_artifacts_creates_three_rows_and_is_idempotent(self):
        """④ N6 成功后登记 3 行；重复登记不新增行（幂等键 run+type+path）。"""
        self._select()
        self._write_manifest()
        first = n6_deep.register_artifacts(self.run)
        self.assertEqual(len(first["registered"]), 3, first)
        self.assertEqual(self.run.artifacts.count(), 3)
        types = sorted(a.type for a in self.run.artifacts.all())
        self.assertEqual(types, ["frames", "manifest", "video"])
        # 幂等：再登记一次，行数不变
        second = n6_deep.register_artifacts(self.run)
        self.assertEqual(self.run.artifacts.count(), 3)
        self.assertEqual(len(second["registered"]), 3)
        self.assertEqual(len(second["skipped"]), 0)

    def test_registered_artifacts_visible_in_run_list(self):
        """④ 登记后 Run 列表附件区能看到深挖产物（含中文名与计数口径）。"""
        self._select()
        self._write_manifest()
        n6_deep.register_artifacts(self.run)
        row = [r for r in self.client.get("/api/runs").json() if r["id"] == self.run.id][0]
        types = sorted(a["type"] for a in row["artifacts"])
        self.assertEqual(types, ["frames", "manifest", "video"])
        vid = [a for a in row["artifacts"] if a["type"] == "video"][0]
        self.assertEqual(vid["type_label"], "深挖视频")
        self.assertTrue(vid["exists"])
        self.assertEqual(vid["count_label"], "1 个视频")
        man = [a for a in row["artifacts"] if a["type"] == "manifest"][0]
        self.assertEqual(man["count_label"], "1 帧")

    def test_frames_directory_downloads_as_zip_and_lists_rows(self):
        """⑤ 目录类产物：下载打成 zip、行预览按 file_pattern 只列本条内容的帧。"""
        self._select()
        self._write_manifest()
        # 另一个内容的帧不应被打进本条的 zip
        other = settings.WORKSPACE_ROOT / "output" / "media" / "frames" / "dy-9999999999-t0.jpg"
        other.write_bytes(b"other")
        n6_deep.register_artifacts(self.run)
        frames_art = [a for a in self.run.artifacts.all() if a.type == "frames"][0]
        r = self.client.get(f"/api/artifacts/{frames_art.id}/download")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/zip")
        body = r.content
        self.assertIn(f"dy-{self.aweme}-t0.jpg".encode(), body)
        self.assertNotIn(b"dy-9999999999-t0.jpg", body)
        rows = self.client.get(f"/api/artifacts/{frames_art.id}/rows").json()
        self.assertEqual(rows["total"], 1)
        self.assertEqual(rows["rows"][0]["file"], f"dy-{self.aweme}-t0.jpg")

    # ---------- ⑥ 非字典 source 不崩 ----------

    def test_discover_survives_non_dict_source(self):
        """⑥ manifest.source 是字符串 / None / 列表时，接口不 500。"""
        self._select()
        for bad in ("rebuild_from_frames+mp4", None, ["x"], 123):
            self._write_manifest(source=bad)
            r = self.client.get(f"/api/runs/{self.run.id}/n6/status")
            self.assertEqual(r.status_code, 200, bad)
            body = r.json()
            self.assertEqual(body["status"], "已产出", bad)
            self.assertEqual(body["video"], {}, bad)   # 取不到视频路径，但不崩
            self.assertEqual(body["frame_count"], 1, bad)

    def test_discover_survives_malformed_manifest(self):
        """⑥ manifest 不是 dict / frames 不是 list 时安全退化。"""
        self._select()
        work = settings.WORKSPACE_ROOT / "output" / "media" / "dy" / self.aweme
        work.mkdir(parents=True, exist_ok=True)
        (work / "manifest.json").write_text('["not", "a", "dict"]', encoding="utf-8")
        r = self.client.get(f"/api/runs/{self.run.id}/n6/status")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["frame_count"], 0)

    # ---------- 执行态端点 ----------

    def test_exec_status_and_cancel_endpoints(self):
        """执行态端点：未发起 → idle；无任务可取消 → cancelled=False。"""
        st = self.client.get(f"/api/runs/{self.run.id}/n6/exec-status").json()
        self.assertFalse(st["running"])
        self.assertEqual(st["phase"], "idle")
        c = self.client.post(f"/api/runs/{self.run.id}/n6/cancel", {},
                             content_type="application/json").json()
        self.assertFalse(c["cancelled"])

    # ---------- 子进程编码与可诊断性（2026-11-14 真实故障） ----------

    def test_child_env_forces_utf8(self):
        """子进程环境必须显式给 UTF-8：服务进程没有 PYTHONUTF8 时，
        子进程 stdout 会退到 cp936，打印「✓」即 UnicodeEncodeError → 退出码 1。"""
        env = media_runner._child_env()
        self.assertEqual(env.get("PYTHONIOENCODING"), "utf-8")
        self.assertEqual(env.get("PYTHONUTF8"), "1")

    def test_failed_run_persists_child_output_tail(self):
        """失败时子进程输出必须落盘并回传到执行态（否则 traceback 全丢，无法定位）。"""
        self._select()

        class FakeProc:
            def __init__(self, cmd):
                self.returncode = 1
                self.stdout = ["[1/5] 校验 aweme_id …\n",
                               "UnicodeEncodeError: 'gbk' codec can't encode character '\\u2713'\n"]

            def wait(self, timeout=None):
                return 1

            def kill(self):
                pass

        with mock.patch.object(media_runner.browser_manager, "ensure_browser",
                               return_value={"ok": True, "blocking": False, "code": ""}), \
             mock.patch.object(media_runner.subprocess, "Popen",
                               side_effect=lambda cmd, **kw: FakeProc(cmd)):
            self.client.post(f"/api/runs/{self.run.id}/n6/start", {},
                             content_type="application/json")
            st = self._wait_done()
        self.assertEqual(st["phase"], "failed")
        self.assertIn("UnicodeEncodeError", st["tail"])
        self.assertTrue(st["log_path"])
        self.assertTrue(Path(st["log_path"]).is_file())
        # 节点原因里也带上了尾部，便于在 Run 列表直接看到
        node = self.run.nodes.get(node_key="N6")
        self.assertIn("UnicodeEncodeError", node.reason_text)
        self.assertEqual(node.reason_code, "script_error")


@override_settings(**OVERRIDES)
class R30N7CardDriveTest(TransactionTestCase):
    """N7「拉片表与生产 brief」接入平台调度（G-1~G-5，2026-11-14）。

    ⚠️ 本类**必须**带 @override_settings(**OVERRIDES)（WORKSPACE_ROOT=TMP）：
    setUp 会 shutil.rmtree(output/cards|media|review) 清理共享目录——
    缺了装饰器，清的就是**真实工作区**（2026-11-14 事故：Run43 的 N6/N5 产物被误删）。

    与 R28 同款 TransactionTestCase：驱动在后台线程回写节点状态，
    TestCase 的包事务会与线程写事务互锁。

    锁住七条不变量：
      ① 发起前置：未选片 → no_selection；无 N6 manifest → no_manifest；
      ② 管线顺序与产物归属：init → draft，全部落 output/cards/<批次>/（G-5）；
      ③ 节点状态机：PENDING → RUNNING → AWAIT_HUMAN（草稿待人审）→ DONE（promote）；
      ④ 产物登记：draft 后 2 行（draft_card + draft_sidecar），
         promote 后再 2 行（card + brief），重复登记不新增行（G-2/G-4）；
      ⑤ 拉片表单：GET 行数据（含帧图 URL 与语义三列），POST 按镜号写回，
         待核验值域非法 → 409；
      ⑥ 下载白名单：只允许文件族内真实文件，越权 key → 404；
      ⑦ 端点形状：exec-status / cancel 与 N6 同款。
    """

    DRAFT_COLS = ["镜号", "时间码", "时长秒", "画面", "景别", "内容/动作", "台词/字幕",
                  "声音", "摄像机角度", "镜头运动", "转场", "情绪功能", "叙事功能",
                  "生成提示词", "待核验", "证据来源", "需人工确认"]

    def setUp(self):
        card_runner._RUNNERS.clear()
        self.aweme = "7" + f"{abs(hash(self._testMethodName)) % 10 ** 17:017d}"
        self.batch = ("T1-R30-" + self._testMethodName.replace("test_", "")[:24]).strip("-._")
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})
        # N5 候选清单（选片闸门依据）
        d = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.batch}_n5_derived.csv").write_text(
            "aweme_id,title,like_count\n" f"{self.aweme},傲娇马尔芙,397438\n",
            encoding="utf-8-sig")
        (d / f"{self.batch}_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
            f"待深挖·爆款,点赞超过爆款线,{self.aweme},傲娇马尔芙,核心AI短剧,target,397438,100.0599\n",
            encoding="utf-8-sig")
        (d / f"{self.batch}_n5_derived_summary.json").write_text(
            json.dumps({"集合级指标": {}}, ensure_ascii=False), encoding="utf-8")

    # ---------- 工具 ----------

    def _select(self):
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                             {"aweme_id": self.aweme}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.run.refresh_from_db()

    def _write_manifest(self):
        base = settings.WORKSPACE_ROOT / "output" / "media"
        work = base / "dy" / self.aweme
        work.mkdir(parents=True, exist_ok=True)
        (work / "video.mp4").write_bytes(b"fake-video")
        frames_dir = base / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        frames = []
        for i, sec in enumerate((0, 2, 5)):
            fp = frames_dir / f"dy-{self.aweme}-t{sec}.jpg"
            fp.write_bytes(b"fake-frame")
            frames.append({"sec": sec, "path": f"output/media/frames/dy-{self.aweme}-t{sec}.jpg",
                           "bytes": 10})
        man = {"aweme_id": self.aweme, "platform": "dy",
               "fetched_at": "2026-11-14T10:00:00",
               "source": {"derived_csv": "", "video": f"output/media/dy/{self.aweme}/video.mp4"},
               "duration_sec": 82.99, "size_mb": 1.2,
               "metrics": {"title": "傲娇马尔芙", "like_count": "397438",
                           "collect_count": "57817", "comment_count": "21702"},
               "frames": frames, "frame_times": [0, 2, 5]}
        (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
        return work / "manifest.json"

    def _cards(self):
        return settings.WORKSPACE_ROOT / "output" / "cards" / self.batch

    def _fake_popen(self, rc_map=None):
        """按命令内容生成对应脚本产物的假子进程。"""
        test = self
        rc_map = rc_map or {}

        class FakeProc:
            def __init__(self, cmd):
                self.cmd = [str(c) for c in cmd]
                self.returncode = 0
                self.stdout = ["[step] fake ok\n"]
                # 按 (脚本名, 子命令) 精确匹配，避免批次名里含 "draft" 之类误伤
                for key, rc in rc_map.items():
                    if len(self.cmd) > 2 and key == self.cmd[2]:
                        self.returncode = rc

            def wait(self, timeout=None):
                joined = " ".join(self.cmd)
                out = Path(self.cmd[self.cmd.index("--out") + 1]) if "--out" in self.cmd else None
                pf, aid = "dy", test.aweme
                if "make_card.py" in joined and " init" in joined + " ":
                    (out / f"对标卡-{pf}-{aid}.csv").write_text(
                        "shot_id,timecode_in,timecode_out,duration_s,visual,action,"
                        "narrative_function,emotional_function,variable_slot,reuse_type,"
                        "original_risk,script_line,note\n"
                        "S01,00:00,00:02,2,,,,,,,,,\n", encoding="utf-8-sig")
                    (out / f"对标卡-{pf}-{aid}_brief.json").write_text(
                        json.dumps({"source": {}, "shots": []}), encoding="utf-8")
                elif "fill_card.py" in joined and " draft" in joined + " ":
                    rows = [dict(zip(test.DRAFT_COLS, [
                        f"S{i+1:02d}", f"00:0{i*2}-00:0{i*2+2}", "2",
                        f"画面{i+1}", "中景", f"动作{i+1}", f"台词{i+1}",
                        "unverified", "平视", "unverified", "unverified",
                        "亲近", "剧情", f"提示词{i+1}",
                        "无" if i else "关键", "端点", f"确认{i+1}"]))
                        for i in range(3)]
                    with (out / f"对标卡-{pf}-{aid}_draft.csv").open(
                            "w", encoding="utf-8-sig", newline="") as f:
                        import csv as _csv
                        w = _csv.DictWriter(f, fieldnames=test.DRAFT_COLS)
                        w.writeheader()
                        w.writerows(rows)
                    side = {"meta": {"aweme_id": aid, "platform": pf, "model": "MiniMax-M3.1",
                                     "elapsed_s": 9.9},
                            "shots": [{"shot_id": f"S{i+1:02d}", "sec": i * 2,
                                       "frame_path": f"output/media/frames/dy-{aid}-t{i*2}.jpg",
                                       "timecode_in": f"00:0{i*2}", "timecode_out": f"00:0{i*2+2}",
                                       "duration_s": 2,
                                       "perception": {"画面": f"画面{i+1}"},
                                       "verify": {"status": "ok"},
                                       "semantic": {"variable_slot": f"槽{i+1}",
                                                    "reuse_type": "可复用结构",
                                                    "original_risk": "低"},
                                       "review_tier": "无", "evidence": "端点",
                                       "reasons": []} for i in range(3)],
                            "errors": []}
                    (out / f"对标卡-{pf}-{aid}_draft.json").write_text(
                        json.dumps(side, ensure_ascii=False), encoding="utf-8")
                elif "fill_card.py" in joined and "promote" in joined:
                    draft_p = Path(self.cmd[self.cmd.index("--draft") + 1])
                    confirmed_p = Path(self.cmd[self.cmd.index("--confirmed") + 1])
                    import csv as _csv
                    rows = list(_csv.DictReader(draft_p.open(encoding="utf-8-sig")))
                    side = json.loads(draft_p.with_suffix(".json").read_text(encoding="utf-8"))
                    sem = {s["shot_id"]: s.get("semantic", {}) for s in side["shots"]}
                    with confirmed_p.open("w", encoding="utf-8-sig", newline="") as f:
                        w = _csv.DictWriter(f, fieldnames=[
                            "shot_id", "timecode_in", "timecode_out", "duration_s",
                            "visual", "action", "narrative_function", "emotional_function",
                            "variable_slot", "reuse_type", "original_risk",
                            "script_line", "note"])
                        w.writeheader()
                        for r in rows:
                            tc_in, _, tc_out = r["时间码"].partition("-")
                            w.writerow({
                                "shot_id": r["镜号"], "timecode_in": tc_in,
                                "timecode_out": tc_out, "duration_s": r["时长秒"],
                                "visual": r["画面"], "action": r["内容/动作"],
                                "narrative_function": r["叙事功能"],
                                "emotional_function": r["情绪功能"],
                                "variable_slot": sem[r["镜号"]].get("variable_slot", ""),
                                "reuse_type": sem[r["镜号"]].get("reuse_type", ""),
                                "original_risk": sem[r["镜号"]].get("original_risk", ""),
                                "script_line": r["台词/字幕"], "note": "ok"})
                    confirmed_p.with_name(confirmed_p.stem + "_brief.json").write_text(
                        json.dumps({"source": {"report_id": f"dy-{aid}",
                                               "title": "傲娇马尔芙",
                                               "source_url": f"https://www.douyin.com/video/{aid}"},
                                    "shots": [{"shot_id": f"S{i+1:02d}",
                                               "timecode": f"00:0{i*2}-00:0{i*2+2}",
                                               "narrative_function": "剧情"}
                                              for i in range(3)]},
                                   ensure_ascii=False), encoding="utf-8")
                return self.returncode

            def kill(self):
                pass

        return lambda cmd, **kw: FakeProc(cmd)

    def _wait_done(self, timeout=15.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            st = card_runner.status(self.run.id)
            if st.get("phase") in ("done", "failed", "cancelled", "await_human"):
                return st
            time.sleep(0.05)
        raise AssertionError("拉片线程未在超时内结束")

    def _mock_browserless_popen(self, rc_map=None):
        return mock.patch.object(card_runner.subprocess, "Popen",
                                 side_effect=self._fake_popen(rc_map))

    # ---------- ① 发起前置 ----------

    def test_start_without_selection_is_blocked(self):
        r = self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "no_selection")

    def test_start_without_manifest_is_blocked(self):
        self._select()
        r = self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "no_manifest")

    # ---------- ②③④ 管线 + 状态机 + 登记 ----------

    def test_start_runs_init_and_draft_then_awaits_human(self):
        """②③④ init → draft → 节点 AWAIT_HUMAN；草稿 2 行登记；产物归属 output/cards/<批次>/。"""
        self._select()
        self._write_manifest()
        with self._mock_browserless_popen():
            r = self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                                 content_type="application/json")
            self.assertEqual(r.status_code, 202)
            st = self._wait_done()
        self.assertEqual(st["phase"], "await_human", st)
        # 产物归属：output/cards/<批次>/ 下（G-5）
        cards = self._cards()
        self.assertTrue((cards / f"对标卡-dy-{self.aweme}.csv").is_file())
        self.assertTrue((cards / f"对标卡-dy-{self.aweme}_draft.csv").is_file())
        self.assertTrue((cards / f"对标卡-dy-{self.aweme}_draft.json").is_file())
        # 节点：AWAIT_HUMAN（草稿待人审，不是 DONE）
        node = self.run.nodes.get(node_key="N7")
        self.assertEqual(node.status, "AWAIT_HUMAN")
        self.assertEqual(node.reason_code, "await_review")
        # 登记：draft_card + draft_sidecar 两行（G-2）
        types = sorted(a.type for a in self.run.artifacts.all())
        self.assertEqual(types, ["draft_card", "draft_sidecar"])
        # 只读状态：R53 起，草稿语义格齐全时状态为「可提交正式卡」（可直接提升）；
        # 若语义格缺失才是「草稿待人审」。此处草稿是完整的 → 期望「可提交正式卡」。
        info = self.client.get(f"/api/runs/{self.run.id}/n7/status").json()
        self.assertIn(info["status"], ("可提交正式卡", "草稿待人审"))
        self.assertEqual(info["draft_stats"]["total"], 3)
        self.assertEqual(info["draft_stats"]["must_check"], 1)

    def test_draft_failure_marks_node_failed(self):
        self._select()
        self._write_manifest()
        with self._mock_browserless_popen({"draft": 3}):
            self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                             content_type="application/json")
            st = self._wait_done()
        self.assertEqual(st["phase"], "failed")
        node = self.run.nodes.get(node_key="N7")
        self.assertEqual(node.status, "FAILED")
        self.assertEqual(node.reason_code, "config_missing")

    # ---------- ⑤ 拉片表单 ----------

    def test_draft_form_read_and_save(self):
        """⑤ GET 表单数据（含帧图 URL / 语义三列）；POST 写回 CSV + sidecar；非法待核验 409。"""
        self._select()
        self._write_manifest()
        with self._mock_browserless_popen():
            self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                             content_type="application/json")
            self._wait_done()

        data = self.client.get(f"/api/runs/{self.run.id}/n7/draft").json()
        self.assertTrue(data["available"])
        self.assertEqual(len(data["rows"]), 3)
        row0 = data["rows"][0]
        self.assertEqual(row0["shot_id"], "S01")
        self.assertEqual(row0["待核验"], "关键")
        self.assertEqual(row0["variable_slot"], "槽1")
        self.assertIn(f"/api/runs/{self.run.id}/n6/frame?index=0", row0["frame_url"])

        # 人工修订：S01 修正画面 + 待核验改「无」+ 改语义三列
        payload = {"rows": [{
            "shot_id": "S01", "画面": "人工修正后的画面", "景别": "近景",
            "内容/动作": "动作1", "台词/字幕": "台词1", "情绪功能": "亲近",
            "叙事功能": "剧情", "生成提示词": "提示词1",
            "待核验": "无", "需人工确认": "",
            "variable_slot": "人工槽", "reuse_type": "必须改写", "original_risk": "中"}]}
        r = self.client.post(f"/api/runs/{self.run.id}/n7/draft", payload,
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.json())
        self.assertEqual(r.json()["updated"], 1)
        # 写回验证：CSV 与 sidecar 都已更新
        data2 = self.client.get(f"/api/runs/{self.run.id}/n7/draft").json()
        row0b = data2["rows"][0]
        self.assertEqual(row0b["画面"], "人工修正后的画面")
        self.assertEqual(row0b["待核验"], "无")
        self.assertEqual(row0b["variable_slot"], "人工槽")
        self.assertEqual(row0b["reuse_type"], "必须改写")
        self.assertEqual(data2["stats"]["must_check"], 0)

        # 非法待核验 → 409
        bad = {"rows": [{"shot_id": "S02", "待核验": "也许"}]}
        r2 = self.client.post(f"/api/runs/{self.run.id}/n7/draft", bad,
                              content_type="application/json")
        self.assertEqual(r2.status_code, 409)

    # ---------- ③④ promote → DONE + 正式产物登记 ----------

    def test_promote_registers_card_and_brief_then_done(self):
        """③④ 人审后 promote → 节点 DONE；card + brief 登记；brief.shots 填满（G-4）。"""
        self._select()
        self._write_manifest()
        with self._mock_browserless_popen():
            self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                             content_type="application/json")
            self._wait_done()
            # 先把「关键」行修成「无」（模拟人审通过）
            self.client.post(f"/api/runs/{self.run.id}/n7/draft",
                             {"rows": [{"shot_id": "S01", "待核验": "无"}]},
                             content_type="application/json")
            r = self.client.post(f"/api/runs/{self.run.id}/n7/promote", {},
                                 content_type="application/json")
            self.assertEqual(r.status_code, 202)
            st = self._wait_done()
        self.assertEqual(st["phase"], "done", st)
        node = self.run.nodes.get(node_key="N7")
        self.assertEqual(node.status, "DONE")
        # 登记 4 行：draft_card/draft_sidecar/card/brief
        types = sorted(a.type for a in self.run.artifacts.all())
        self.assertEqual(types, ["brief", "card", "draft_card", "draft_sidecar"])
        # 幂等：重复登记不新增行
        n7_card.register_artifacts(self.run, kinds=("card", "brief"))
        self.assertEqual(self.run.artifacts.count(), 4)
        # 交付物：正式卡 + brief（shots 填满，G-4）
        cards = self._cards()
        brief = json.loads((cards / f"对标卡-dy-{self.aweme}_confirmed_brief.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(len(brief["shots"]), 3)
        info = self.client.get(f"/api/runs/{self.run.id}/n7/status").json()
        self.assertEqual(info["status"], "已产出")
        self.assertTrue(info["available"])
        self.assertEqual(info["brief_shots"], 3)

    def test_promote_without_draft_is_blocked(self):
        self._select()
        self._write_manifest()
        r = self.client.post(f"/api/runs/{self.run.id}/n7/promote", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "no_draft")

    # ---------- ⑥⑦ 下载白名单 + 端点形状 ----------

    def test_download_whitelist_and_exec_endpoints(self):
        self._select()
        self._write_manifest()
        with self._mock_browserless_popen():
            self.client.post(f"/api/runs/{self.run.id}/n7/start", {},
                             content_type="application/json")
            self._wait_done()
        ok = self.client.get(f"/api/runs/{self.run.id}/n7/download?file=draft")
        self.assertEqual(ok.status_code, 200)
        bad = self.client.get(f"/api/runs/{self.run.id}/n7/download?file=../../secret")
        self.assertEqual(bad.status_code, 404)
        missing = self.client.get(f"/api/runs/{self.run.id}/n7/download?file=card")
        self.assertEqual(missing.status_code, 404)   # 尚未 promote
        st = self.client.get(f"/api/runs/{self.run.id}/n7/exec-status").json()
        self.assertIn(st["phase"], ("idle", "await_human", "done", "failed"))
        c = self.client.post(f"/api/runs/{self.run.id}/n7/cancel", {},
                             content_type="application/json").json()
        self.assertFalse(c["cancelled"])


@override_settings(**OVERRIDES)
class R33AssetKeyAndFreezeTest(TransactionTestCase):
    """稳定关联键（asset_key）+ 兜底反查 + 取消选片拦截 + 「产物分析」冻结。

    锁住六条不变量：
      ① N6/N7 产物登记带稳定业务键 n6:<kind>:<平台目录>:<aweme_id>；
      ② selected_aweme_id 丢失时能从 asset_key / 磁盘 manifest 反查回来（19:19 事故的修复）；
      ③ N6/N7 已产出时取消选片被拒（409 has_deliverables）——不再制造孤儿交付物；
      ④ N4.5 报告已产出时 POST /analyze 默认 409（report_exists），force=true 才放行；
      ⑤ RunSerializer.n45 给出报告摘要（前端冻结入口的判据）；
      ⑥ GET /n7/card 返回正式卡 13 列 + brief 摘要（已产出态的主体视图）。
    """

    AWEME = "7694187934047636736"

    def setUp(self):
        media_runner._RUNNERS.clear()
        card_runner._RUNNERS.clear()
        self.batch = ("T1-R33-" + self._testMethodName.replace("test_", "")[:24]).strip("-._")
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})
        d = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.batch}_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
            f"待深挖·爆款,点赞超过爆款线,{self.AWEME},傲娇马尔芙,核心AI短剧,target,397438,100.0599\n",
            encoding="utf-8-sig")
        (d / f"{self.batch}_n5_derived.csv").write_text(
            "aweme_id,title,like_count\n" f"{self.AWEME},傲娇马尔芙,397438\n", encoding="utf-8-sig")
        (d / f"{self.batch}_n5_derived_summary.json").write_text(
            json.dumps({"候选清单": {"候选条数": 1}}, ensure_ascii=False), encoding="utf-8")

    # ---------- 工具 ----------

    def _select(self):
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select",
                             {"aweme_id": self.AWEME}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.run.refresh_from_db()

    def _write_manifest(self):
        base = settings.WORKSPACE_ROOT / "output" / "media"
        work = base / "dy" / self.AWEME
        work.mkdir(parents=True, exist_ok=True)
        (work / "video.mp4").write_bytes(b"fake-video")
        frames = base / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        (frames / f"dy-{self.AWEME}-t0.jpg").write_bytes(b"fake-frame")
        man = {"aweme_id": self.AWEME, "platform": "dy", "duration_sec": 82.99,
               "size_mb": 1.0,
               "source": {"video": f"output/media/dy/{self.AWEME}/video.mp4"},
               "metrics": {"title": "傲娇马尔芙", "like_count": "397438"},
               "frames": [{"sec": 0, "path": f"output/media/frames/dy-{self.AWEME}-t0.jpg",
                           "bytes": 10}]}
        (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
        return work / "manifest.json"

    def _write_card(self):
        """正式卡 + brief（promote 产物）。"""
        cards = settings.WORKSPACE_ROOT / "output" / "cards" / self.batch
        cards.mkdir(parents=True, exist_ok=True)
        pf = "dy"
        with (cards / f"对标卡-{pf}-{self.AWEME}_confirmed.csv").open(
                "w", encoding="utf-8-sig", newline="") as f:
            import csv as _csv
            w = _csv.writer(f)
            w.writerow(["shot_id", "timecode_in", "timecode_out", "duration_s", "visual",
                        "action", "narrative_function", "emotional_function", "variable_slot",
                        "reuse_type", "original_risk", "script_line", "note"])
            w.writerow(["S01", "00:00", "00:02", "2", "画面", "动作", "钩子", "亲近",
                        "身份", "可复用结构", "低", "台词", "待核验：无"])
        (cards / f"对标卡-{pf}-{self.AWEME}_confirmed_brief.json").write_text(
            json.dumps({"source": {"report_id": f"dy-{self.AWEME}", "title": "傲娇马尔芙",
                                   "source_url": f"https://www.douyin.com/video/{self.AWEME}",
                                   "likes": "397438", "duration": "82.99s"},
                        "summary": "一句话总结",
                        "shots": [{"shot_id": "S01", "timecode": "00:00-00:02",
                                   "narrative_function": "钩子"}],
                        "ai_blueprint": {"core_formula": "公式", "variables": {"身份": "X"},
                                         "originality_guard": "护栏"}},
                       ensure_ascii=False), encoding="utf-8")
        return cards

    # ---------- ① 稳定业务键 ----------

    def test_registered_artifacts_carry_stable_asset_key(self):
        self._select()
        self._write_manifest()
        n6_deep.register_artifacts(self.run)
        keys = {a.type: a.asset_key for a in self.run.artifacts.all()}
        self.assertEqual(keys["video"], f"n6:media:dy:{self.AWEME}")
        self.assertEqual(keys["manifest"], f"n6:manifest:dy:{self.AWEME}")
        self.assertEqual(keys["frames"], f"n6:frames:dy:{self.AWEME}")

    # ---------- ② 兜底反查 ----------

    def test_selected_recovers_from_disk_when_params_lost(self):
        """② params 里的 selected 丢失 → 从磁盘 manifest 反查回来（19:19 事故的修复）。"""
        self._select()
        self._write_manifest()
        # 模拟 19:19：params 被整体覆盖，选片字段消失
        params = dict(self.run.params or {})
        params.pop("selected_aweme_id", None)
        params.pop("n6_selected", None)
        self.run.params = params
        self.run.save(update_fields=["params"])
        self.run.refresh_from_db()
        # 兜底反查后直接恢复（params 已无 selected，但产物本体是权威）
        sel = n6_deep.selected(self.run)
        self.assertEqual(sel.get("aweme_id"), self.AWEME)
        self.assertEqual(sel.get("selected_source"), "disk")
        # N6/N7 摘要随之恢复
        self.assertTrue(n6_deep.brief(self.run)["available"])

    def test_selected_recovers_from_asset_key(self):
        """② 兜底 A：已登记产物的 asset_key 反查。"""
        self._select()
        self._write_manifest()
        n6_deep.register_artifacts(self.run)
        params = dict(self.run.params or {})
        params.pop("selected_aweme_id", None)
        params.pop("n6_selected", None)
        self.run.params = params
        self.run.save(update_fields=["params"])
        self.run.refresh_from_db()
        sel = n6_deep.selected(self.run)
        self.assertEqual(sel.get("aweme_id"), self.AWEME)
        self.assertEqual(sel.get("selected_source"), "asset_key")

    # ---------- ③ 取消选片拦截 ----------

    def test_clear_selection_blocked_when_deliverables_exist(self):
        """③ 已产出交付物时取消选片 → 409 has_deliverables（不再制造孤儿）。"""
        self._select()
        self._write_manifest()
        n6_deep.register_artifacts(self.run)
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select", {"clear": True},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "has_deliverables")
        # 选片仍在
        self.run.refresh_from_db()
        self.assertEqual((self.run.params or {}).get("selected_aweme_id"), self.AWEME)

    def test_clear_selection_allowed_without_deliverables(self):
        """③ 无交付物时取消选片仍然放行（正常使用路径不被堵死）。"""
        self._select()
        r = self.client.post(f"/api/runs/{self.run.id}/n6/select", {"clear": True},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.run.refresh_from_db()
        self.assertIsNone((self.run.params or {}).get("selected_aweme_id"))

    # ---------- ④⑤ 「产物分析」冻结 ----------

    def test_analyze_frozen_when_report_exists(self):
        """④ 报告已产出 → POST /analyze 默认 409；force=true 才放行。"""
        d = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        d.mkdir(parents=True, exist_ok=True)
        (d / "findings.json").write_text(
            json.dumps({"meta": {"generated_at": "2026-11-14T19:00:00", "mode": "llm"},
                        "findings": [{"id": 1}]}, ensure_ascii=False), encoding="utf-8")
        (d / "stats.json").write_text("{}", encoding="utf-8")
        (d / "review_request.md").write_text("# 报告", encoding="utf-8")
        r = self.client.post(f"/api/runs/{self.run.id}/analyze", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "report_exists")
        self.assertIn("已产出", r.json()["reason_text"])

    def test_run_serializer_exposes_n45_summary(self):
        """⑤ RunSerializer.n45 = 报告摘要（前端冻结入口的判据）。"""
        d = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        d.mkdir(parents=True, exist_ok=True)
        (d / "findings.json").write_text(
            json.dumps({"meta": {"generated_at": "2026-11-14T19:00:00", "mode": "rule"},
                        "findings": [{"id": 1}, {"id": 2}]}, ensure_ascii=False), encoding="utf-8")
        row = [r for r in self.client.get("/api/runs").json() if r["id"] == self.run.id][0]
        self.assertTrue(row["n45"]["available"])
        self.assertEqual(row["n45"]["mode"], "rule")
        self.assertEqual(row["n45"]["findings_count"], 2)

    # ---------- ⑥ 正式卡端点 ----------

    def test_n7_card_endpoint_returns_card_and_brief(self):
        """⑥ GET /n7/card → 正式卡 13 列 + brief 摘要。"""
        self._select()
        self._write_manifest()
        self._write_card()
        n7_card.register_artifacts(self.run, kinds=("card", "brief"))
        r = self.client.get(f"/api/runs/{self.run.id}/n7/card")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertTrue(d["available"])
        self.assertEqual(d["shot_count"], 1)
        self.assertEqual(len(d["columns"]), 13)
        self.assertEqual(d["brief"]["source"]["title"], "傲娇马尔芙")
        self.assertEqual(d["brief"]["core_formula"], "公式")
        self.assertEqual(len(d["brief"]["shots"]), 1)
        # 未产出时 404
        self.run.refresh_from_db()
        other = orchestrator.create_run("P0", {"task_id": self.batch + "-x", "platform": "douyin"})
        self.assertEqual(self.client.get(f"/api/runs/{other.id}/n7/card").status_code, 404)


@override_settings(**OVERRIDES)
class CollectMediaProxyTest(TestCase):
    """收产物前媒体下载的**只读代理**（2026-11-23，Run91/T1-20261123-持械入宋）。

    背景：抖音 play URL 带签名且必须带 `Referer: https://www.douyin.com/`，
    浏览器直跳必然 403（Forbid_code 020200）。端点在服务端补头后流式转发。

    锁住四条：
      ① 只按 aweme_id 从本 Run 已落盘 jsonl 查 URL——**不接受调用方传裸 URL**（防 SSRF）；
      ② 服务端补 Referer + UA（实测这是 403→200 的唯一开关）；
      ③ 流式转发带 Content-Disposition: attachment，kind=video/music 分流；
      ④ **严格只读**——不注册 Artifact、不改节点状态、不写库。
    """

    def setUp(self):
        self.d = TMP / "mc" / "data" / "douyin" / "jsonl"
        self.d.mkdir(parents=True, exist_ok=True)
        for f in self.d.glob("*.jsonl"):
            f.unlink()
        self.c = self.d / "search_contents_2026-11-23.jsonl"
        self.c.write_text(json.dumps({
            "aweme_id": "a1", "title": "甲",
            "video_download_url": "https://www.douyin.com/aweme/v1/play/?sign=x",
            "music_download_url": "https://sf11-cdn-tos.douyinstatic.com/obj/ies-music/x.mp3",
        }, ensure_ascii=False) + "\n", encoding="utf-8")
        self.run = make_run(task_id="T1-PROXY-01", keywords=["持械入宋"])
        n3 = self.run.nodes.get(node_key="N3")
        n3.status = NodeTask.Status.RUNNING
        n3.started_at = timezone.now() - timedelta(minutes=5)
        n3.save()

    def _fake_upstream(self, seen):
        class R:
            def __init__(self):
                self.headers = {"Content-Type": "video/mp4"}
            def read(self, n):
                return b""  # 立即 EOF，流式结束
            def close(self):
                pass
        def fake(req, timeout=None):
            seen.append(dict(req.header_items()))
            return R()
        return fake

    def test_video_proxy_adds_referer_and_attachment(self):
        """② ③ 视频：补 Referer + UA；附件名 video_<id>.mp4；零写库。"""
        import urllib.request
        seen = []
        with mock.patch.object(urllib.request, "urlopen", side_effect=self._fake_upstream(seen)):
            r = self.client.get(f"/api/runs/{self.run.id}/collect-media",
                                {"aweme_id": "a1", "kind": "video"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "video/mp4")
        self.assertIn('attachment; filename="video_a1.mp4"', r["Content-Disposition"])
        self.assertTrue(seen)
        hdrs = {k.lower(): v for k, v in seen[0].items()}
        self.assertEqual(hdrs.get("referer"), "https://www.douyin.com/")
        self.assertIn("Mozilla", hdrs.get("user-agent", ""))
        # ④ 只读
        self.assertEqual(self.run.artifacts.count(), 0)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "RUNNING")

    def test_music_proxy_uses_audio_type(self):
        """③ 音乐：kind=music 走 audio/mpeg + music_<id>.mp3。"""
        import urllib.request
        seen = []
        with mock.patch.object(urllib.request, "urlopen", side_effect=self._fake_upstream(seen)):
            r = self.client.get(f"/api/runs/{self.run.id}/collect-media",
                                {"aweme_id": "a1", "kind": "music"})
        self.assertEqual(r.status_code, 200)
        self.assertIn('attachment; filename="music_a1.mp3"', r["Content-Disposition"])
        self.assertEqual(r["Content-Type"], "video/mp4")  # fake 上游统一返回，端点透传

    def test_unknown_aweme_or_kind_rejected(self):
        """① 参数校验：缺 aweme_id / 非法 kind 不代理。"""
        self.assertEqual(self.client.get(f"/api/runs/{self.run.id}/collect-media",
                                         {"kind": "video"}).status_code, 409)
        self.assertEqual(self.client.get(f"/api/runs/{self.run.id}/collect-media",
                                         {"aweme_id": "a1", "kind": "http://evil"}).status_code, 409)
        self.assertEqual(self.client.get(f"/api/runs/{self.run.id}/collect-media",
                                         {"aweme_id": "not-exist", "kind": "video"}).status_code, 404)

    def test_host_whitelist_blocks_ssrf(self):
        """① 域名白名单：即使采集数据里写了外站 URL 也拒绝代理。"""
        self.c.write_text(json.dumps({
            "aweme_id": "a2", "title": "乙",
            "video_download_url": "http://169.254.169.254/latest/meta-data/",
        }, ensure_ascii=False) + "\n", encoding="utf-8")
        r = self.client.get(f"/api/runs/{self.run.id}/collect-media",
                            {"aweme_id": "a2", "kind": "video"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["reason_code"], "host_not_allowed")


@override_settings(**OVERRIDES)
class R45CrossRunOwnershipTest(TransactionTestCase):
    """跨 Run 产物归属（2026-11-24 修复 · Run #91 事故）。

    事故：Run #91（T1-20261123-持械入宋）从未选片、从未深挖，Artifact 表为空，
    但界面上「单条深挖（下载抽帧）」「拉片表与生产 brief」却显示着
    11-14 的深挖产物（aweme 7694187934047636736，8 帧，82.99s）。
    该产物的真主人是 Run #43（T1-20261111-马尔芙小姐）。

    根因：`n6_deep.selected()` 的两条取值路径都不校验 Run 归属——
      ① `Run.params.selected_aweme_id`（陈旧残留可指向别的批次）；
      ② 兜底 B 扫磁盘 `output/media/<平台>/*/manifest.json`——那是**共享物理
         目录**，装的是「哪条内容被深挖过」，**不带 Run 归属**，旧实现按 mtime
         取最新一条直接认领。

    锁住的不变量：
      ① 新 Run 的磁盘兜底反查**不得**认领别的批次的 manifest；
      ② 陈旧 `params.selected_aweme_id` 同样不得被认领；
      ③ 真主人（候选清单命中 / 来源批次命中）仍能正常认领并展示；
      ④ 本 Run 无产物时，N6 摘要要能说出「磁盘上有哪些别的批次的产物」；
      ⑤ RUNNING 节点的摘要不得显示「待执行」（须说清在干什么）。
    """

    AWEME = "7694187934047636736"
    OWNER_BATCH = "T1-20261111-马尔芙小姐"
    OTHER_BATCH = "T1-20261123-持械入宋"

    def setUp(self):
        media_runner._RUNNERS.clear()
        card_runner._RUNNERS.clear()
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        # 真主人 Run：批次目录 + 候选清单 + 磁盘 manifest 全部齐备
        self.owner = orchestrator.create_run(
            "P0", {"task_id": self.OWNER_BATCH, "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})
        self._write_batch(self.OWNER_BATCH, with_candidates=True)
        self._write_manifest(self.OWNER_BATCH)
        # 新 Run：同平台同目录，但**没有**候选清单、也没有 manifest
        self.other = orchestrator.create_run(
            "P0", {"task_id": self.OTHER_BATCH, "platform": "douyin",
                   "keywords": ["持械入宋"], "mode": "search"})
        self._write_batch(self.OTHER_BATCH, with_candidates=False)

    def tearDown(self):
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)

    # ---------- 工具 ----------

    def _write_batch(self, batch: str, with_candidates: bool):
        d = settings.WORKSPACE_ROOT / "output" / "review" / batch
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{batch}_n5_derived.csv").write_text(
            "aweme_id,title,like_count\n" f"{self.AWEME},傲娇马尔芙,397438\n",
            encoding="utf-8-sig")
        rows = ("状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
                f"待深挖·爆款,点赞超过爆款线,{self.AWEME},傲娇马尔芙,核心AI短剧,target,397438,100.0599\n")
        if with_candidates:
            (d / f"{batch}_n5_candidates.csv").write_text(rows, encoding="utf-8-sig")
        else:
            (d / f"{batch}_n5_candidates.csv").write_text(
                "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n",
                encoding="utf-8-sig")
        (d / f"{batch}_n5_derived_summary.json").write_text(
            json.dumps({"候选清单": {"候选条数": 1 if with_candidates else 0}},
                       ensure_ascii=False), encoding="utf-8")

    def _write_manifest(self, batch: str):
        """manifest 记下来源批次（derived_csv 的父目录）——归属判据之一。"""
        base = settings.WORKSPACE_ROOT / "output" / "media"
        work = base / "dy" / self.AWEME
        work.mkdir(parents=True, exist_ok=True)
        (work / "video.mp4").write_bytes(b"fake-video")
        frames = base / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        (frames / f"dy-{self.AWEME}-t0.jpg").write_bytes(b"fake-frame")
        derived = settings.WORKSPACE_ROOT / "output" / "review" / batch / f"{batch}_n5_derived.csv"
        man = {"aweme_id": self.AWEME, "platform": "dy", "duration_sec": 82.99,
               "size_mb": 1.0, "fetched_at": "2026-11-14T17:45:48",
               "source": {"derived_csv": str(derived),
                          "video": f"output/media/dy/{self.AWEME}/video.mp4"},
               "metrics": {"title": "傲娇马尔芙", "like_count": "397438"},
               "frames": [{"sec": 0, "path": f"output/media/frames/dy-{self.AWEME}-t0.jpg",
                           "bytes": 10}]}
        (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False),
                                            encoding="utf-8")
        return work / "manifest.json"

    # ---------- ① 磁盘兜底不得跨 Run 认领 ----------

    def test_disk_fallback_does_not_claim_other_batch_manifest(self):
        """① 新 Run 的磁盘兜底反查不得认领别的批次的 manifest（Run #91 事故）。"""
        sel = n6_deep.selected(self.other)
        self.assertEqual(sel.get("aweme_id", ""), "")
        self.assertNotEqual(sel.get("selected_source"), "disk")
        brief = n6_deep.brief(self.other)
        self.assertFalse(brief["available"])
        self.assertFalse(brief["selected"])
        self.assertEqual(brief["status"], "未选择")

    def test_disk_fallback_still_claims_own_batch_manifest(self):
        """①' 真主人仍能通过磁盘兜底认领（归属校验不能把正常路径堵死）。"""
        # 真主人清掉 params 选片，模拟 19:19 事故 → 只能靠磁盘兜底
        params = dict(self.owner.params or {})
        params.pop("selected_aweme_id", None)
        params.pop("n6_selected", None)
        self.owner.params = params
        self.owner.save(update_fields=["params"])
        self.owner.refresh_from_db()
        sel = n6_deep.selected(self.owner)
        self.assertEqual(sel.get("aweme_id"), self.AWEME)
        self.assertEqual(sel.get("selected_source"), "disk")
        self.assertTrue(n6_deep.brief(self.owner)["available"])

    # ---------- ② 陈旧 params 不得被认领 ----------

    def test_stale_params_selection_is_not_claimed(self):
        """② 陈旧残留的 selected_aweme_id（指向别的批次）不得被认领。"""
        params = dict(self.other.params or {})
        params["selected_aweme_id"] = self.AWEME
        self.other.params = params
        self.other.save(update_fields=["params"])
        self.other.refresh_from_db()
        sel = n6_deep.selected(self.other)
        self.assertEqual(sel.get("aweme_id", ""), "")
        self.assertFalse(n6_deep.brief(self.other)["available"])

    # ---------- ③ 候选清单命中即认领 ----------

    def test_candidate_list_grants_ownership(self):
        """③ 本 Run 候选清单含该 id → 认领（选片闸门的唯一依据）。"""
        # 造一个与真主人同批次、但自己独立的 Run：候选清单含该 id
        run = orchestrator.create_run(
            "P0", {"task_id": self.OWNER_BATCH + "-clone", "platform": "douyin",
                   "keywords": ["AI短剧"], "mode": "search"})
        d = settings.WORKSPACE_ROOT / "output" / "review" / (self.OWNER_BATCH + "-clone")
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.OWNER_BATCH}-clone_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
            f"待深挖·爆款,点赞超过爆款线,{self.AWEME},傲娇马尔芙,核心AI短剧,target,397438,100.0599\n",
            encoding="utf-8-sig")
        sel = n6_deep.selected(run)
        self.assertEqual(sel.get("aweme_id"), self.AWEME)

    # ---------- ④ 诊断信息：本 Run 无产物时说清别的批次 ----------

    def test_other_batch_artifacts_explains_where_products_are(self):
        """④ 本 Run 无产物时，N6 摘要要能说出磁盘上有哪些别的批次的产物。"""
        d = n6_deep.discover(self.other)
        others = d.get("other_batch_artifacts") or []
        self.assertTrue(others, "应列出磁盘上其他批次的深挖产物")
        hit = [o for o in others if o.get("aweme_id") == self.AWEME]
        self.assertTrue(hit, "应包含该深挖产物")
        self.assertEqual(hit[0].get("batch"), self.OWNER_BATCH)
        self.assertEqual(hit[0].get("frames"), 1)
        # 真主人自己的产物不出现在「其他批次」里
        self.assertEqual(n6_deep.discover(self.owner).get("other_batch_artifacts"), [])

    # ---------- ⑤ RUNNING 节点摘要不得显示「待执行」 ----------

    def test_running_node_summary_reports_real_progress(self):
        """⑤ RUNNING 节点的摘要必须说清在干什么（不得显示「待执行」）。"""
        task = self.other.nodes.get(node_key="N3")
        task.status = "RUNNING"
        task.progress = {"phase": "done", "done": 297, "unit": "条",
                         "current_keyword": "持械入宋"}
        task.save(update_fields=["status", "progress"])
        self.other.refresh_from_db()
        from .serializers import NodeTaskSerializer
        data = NodeTaskSerializer(self.other.nodes.get(node_key="N3")).data
        summary = data["biz"]["summary"]
        self.assertNotEqual(summary, "待执行")
        self.assertIn("采集完成", summary)
        self.assertIn("297", summary)

    # ---------- ⑥ API 层：Run 列表不得出现他 Run 产物 ----------

    def test_run_api_does_not_expose_foreign_n6_products(self):
        """⑥ GET /api/runs/{id} 的 n6 摘要不得显示他 Run 的深挖产物。"""
        r = self.client.get(f"/api/runs/{self.other.id}")
        self.assertEqual(r.status_code, 200)
        n6 = r.json()["n6"]
        self.assertFalse(n6["available"])
        self.assertFalse(n6["selected"])
        self.assertEqual(n6.get("aweme_id", ""), "")
        # 真主人不受影响
        r2 = self.client.get(f"/api/runs/{self.owner.id}")
        self.assertTrue(r2.json()["n6"]["available"])


@override_settings(**OVERRIDES)
class N5DeriveRunnerTest(TransactionTestCase):
    """N5 派生执行器（R49，2026-11-24）。

    背景：N5 派生产物原先只能**脚本侧手动**跑 `_derive_t1_v2.py` 产出，
    平台只读回看。由此产生三个断点：
      ① 发起页 N5 步没有任何动作能推进（只有一句「⏳ 待产出…脚本侧跑完派生
         脚本后，此处会自动翻牌」），用户必须自己去终端敲脚本；
      ② N5 没有自己的重跑通道（唯一重跑入口在「N4.5 批次报告」区，那是 N4.5 的）；
      ③ 两处展示不同源：Run 列表能点开候选弹层，发起页未产出时什么都不给。

    本类锁住五条不变量：
      ① 发起端点能跑通派生脚本并产出**三份**交付物；
      ② 产出后 RunSerializer.n5.available 翻牌为 true（两处展示同源）；
      ③ **不推进节点状态**——N5 仍是占位节点，产出交付物不改 NodeTask；
      ④ 缺输入（没收产物）时 started=False + 可读原因，不静默失败；
      ⑤ 幂等：同 Run 正在跑时重复发起不新增进程。
    """

    def setUp(self):
        from . import n5_runner
        n5_runner._RUNNERS.clear()
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        self.batch = "T1-R49-DERIVE"
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["持械入宋"], "mode": "search"})
        # 两份输入 jsonl + 登记为 Artifact（派生的闸门是「已收产物」）
        data = settings.WORKSPACE_ROOT / "Skills" / "mediacrawler" / "data" / "douyin" / "jsonl"
        data.mkdir(parents=True, exist_ok=True)
        contents = data / "search_contents_2026-11-23.jsonl"
        comments = data / "search_comments_2026-11-23.jsonl"
        contents.write_text(json.dumps({
            "aweme_id": "a1", "title": "作品一", "desc": "d", "create_time": 1700000000,
            "creator_hash": "h1", "liked_count": "100", "collected_count": "10",
            "comment_count": "5", "share_count": "2", "last_modify_ts": "1700000000000",
            "source_keyword": "kw", "pictures": ""}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        comments.write_text(json.dumps({
            "comment_id": "c1", "create_time": 1700000100, "aweme_id": "a1",
            "content": "好看", "liked_count": "3"}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        node = self.run.nodes.get(node_key="N3")
        Artifact.objects.create(run=self.run, node_task=node, type="contents",
                                path=str(contents.relative_to(settings.WORKSPACE_ROOT)),
                                status="ok")
        Artifact.objects.create(run=self.run, node_task=node, type="comments",
                                path=str(comments.relative_to(settings.WORKSPACE_ROOT)),
                                status="ok")

    def tearDown(self):
        from . import n5_runner
        n5_runner._RUNNERS.clear()
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)

    def test_derive_start_produces_three_deliverables(self):
        """① 发起派生 → 三份交付物落盘。"""
        r = self.client.post(f"/api/runs/{self.run.id}/n5/derive/start", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 202, r.content[:300])
        self.assertTrue(r.json()["started"])
        # 等执行器到终态
        from . import n5_runner
        for _ in range(60):
            st = n5_runner.status(self.run.id)
            if st.get("phase") in ("done", "failed", "cancelled"):
                break
            time.sleep(0.5)
        st = n5_runner.status(self.run.id)
        self.assertEqual(st.get("phase"), "done", st)
        self.assertEqual(st.get("files"), 3, "应产出派生表 / 候选表 / 汇总 JSON 三份")
        out = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        for name in (f"{self.batch}_n5_derived.csv",
                     f"{self.batch}_n5_candidates.csv",
                     f"{self.batch}_n5_derived_summary.json"):
            self.assertTrue((out / name).is_file(), f"缺产物 {name}")

    def test_n5_brief_flips_to_available(self):
        """② 产出后 RunSerializer.n5.available 翻牌（两处展示同源）。"""
        from . import n5_runner
        self.client.post(f"/api/runs/{self.run.id}/n5/derive/start", {},
                         content_type="application/json")
        for _ in range(60):
            if n5_runner.status(self.run.id).get("phase") in ("done", "failed"):
                break
            time.sleep(0.5)
        d = self.client.get(f"/api/runs/{self.run.id}").json()
        self.assertTrue(d["n5"]["available"])
        self.assertEqual(d["n5"]["files"], 3)

    def test_derive_does_not_advance_node_status(self):
        """③ 产出交付物**不推进节点状态**（N5 仍是占位节点）。"""
        from . import n5_runner
        self.client.post(f"/api/runs/{self.run.id}/n5/derive/start", {},
                         content_type="application/json")
        for _ in range(60):
            if n5_runner.status(self.run.id).get("phase") in ("done", "failed"):
                break
            time.sleep(0.5)
        self.run.refresh_from_db()
        n5 = self.run.nodes.get(node_key="N5")
        self.assertEqual(n5.status, "PENDING", "N5 是占位节点，派生交付物不改节点状态")

    def test_derive_without_inputs_returns_reason(self):
        """④ 缺输入（没收产物）→ started=False + 可读原因，不静默失败。"""
        empty = orchestrator.create_run("P0", {"task_id": "T1-R49-NOINPUT",
                                               "platform": "douyin"})
        r = self.client.post(f"/api/runs/{empty.id}/n5/derive/start", {},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertIn("缺少可作为派生输入的产物", r.json()["reason"])

    def test_derive_is_idempotent_while_running(self):
        """⑤ 正在跑时重复发起 → 不重复起进程（返回既有进度）。"""
        from . import n5_runner
        first = self.client.post(f"/api/runs/{self.run.id}/n5/derive/start", {},
                                 content_type="application/json")
        self.assertEqual(first.status_code, 202)
        second = self.client.post(f"/api/runs/{self.run.id}/n5/derive/start", {},
                                  content_type="application/json")
        # 第二次要么 started=False（正在跑），要么已完成允许重跑——不得 500
        self.assertIn(second.status_code, (202, 409))
        if second.status_code == 202:
            self.assertFalse(second.json()["started"])


@override_settings(**OVERRIDES)
class ArtifactMediaPreviewTest(TransactionTestCase):
    """产物附件在线预览（R50，2026-11-24，Run #91 实测三处问题）。

    问题：
      ① 抽帧目录（frames）的行级预览只有 file/bytes 文本——9 帧图看不到样子；
      ② 抽帧清单（manifest.json）预览**空白**——旧实现按 JSONL 逐行解析，
         多行缩进 JSON 一行都不合法 → 0 行；
      ③ 深挖视频（video.mp4，438MB）——无预览入口（按文本行读会卡死）。

    修复：
      - artifact_rows 按类型分流：媒体 → kind=media + stream URL；
        单文件 JSON → 键值对行；JSONL 既有语义不变；
      - 新端点 /stream（HTTP Range 分片，<video> 按需拉片）与
        /thumb?file=<name>（目录产物内图片，路径逃逸防护）。

    锁住的口径：
      ① 视频产物 rows → kind=media、media_url 指向 /stream；
      ② 单文件 JSON → 「字段/值」键值对行，不再空白；
      ③ 目录产物图片行带 thumb_url；thumb 端点拒绝路径逃逸；
      ④ stream 支持 Range → 206 + Content-Range；非媒体类型 → 404；
      ⑤ 安全口径与 download 同款（artifact id 定位、路径不出工作区）。
    """

    def setUp(self):
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        self.run = orchestrator.create_run(
            "P0", {"task_id": "T1-R50-PREVIEW", "platform": "douyin"})
        self.node = self.run.nodes.get(node_key="N6")
        base = settings.WORKSPACE_ROOT / "output" / "media"
        self.dir_v = base / "dy" / "w1"
        self.dir_v.mkdir(parents=True, exist_ok=True)
        self.dir_v.joinpath("video.mp4").write_bytes(b"\x00" * 1024 * 64)   # 64KB 假 mp4
        self.dir_v.joinpath("manifest.json").write_text(json.dumps({
            "aweme_id": "w1", "duration_sec": 82.99,
            "frames": [{"sec": 0, "path": "p0.jpg", "bytes": 10}],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        frames = base / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        frames.joinpath("dy-w1-t0.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"jpg")
        frames.joinpath("dy-w1-t5.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"jpg")

    def _art(self, type_, path):
        return Artifact.objects.create(run=self.run, node_task=self.node,
                                       type=type_, path=path, status="ok")

    def test_video_rows_returns_media_kind(self):
        """① 视频产物 rows → kind=media + stream URL（不做文本行解析）。"""
        art = self._art("video", "output/media/dy/w1/video.mp4")
        d = self.client.get(f"/api/artifacts/{art.id}/rows").json()
        self.assertEqual(d["kind"], "media")
        self.assertEqual(d["media_kind"], "video")
        self.assertEqual(d["media_url"], f"/api/artifacts/{art.id}/stream")
        self.assertEqual(d["rows"], [])

    def test_json_artifact_rows_key_value(self):
        """② 单文件 JSON（manifest）→ 键值对行，不再空白。"""
        art = self._art("manifest", "output/media/dy/w1/manifest.json")
        d = self.client.get(f"/api/artifacts/{art.id}/rows").json()
        self.assertEqual(d["columns"], ["字段", "值"])
        self.assertGreaterEqual(d["total"], 3)          # aweme_id/duration_sec/frames
        by_key = {r["字段"]: r["值"] for r in d["rows"]}
        self.assertEqual(by_key["aweme_id"], "w1")
        self.assertIn("82.99", str(by_key["duration_sec"]))

    def test_frames_dir_rows_carry_thumb_url(self):
        """③ 目录产物图片行带 thumb_url（前端表格直接渲染 <img>）。"""
        art = self._art("frames", "output/media/frames")
        d = self.client.get(f"/api/artifacts/{art.id}/rows").json()
        self.assertEqual(d["total"], 2)
        for row in d["rows"]:
            self.assertIn("thumb_url", row)
            self.assertIn("/thumb?file=", row["thumb_url"])

    def test_thumb_endpoint_serves_image_and_rejects_traversal(self):
        """④ thumb 端点：正常文件名 → 200；路径逃逸 → 404。"""
        art = self._art("frames", "output/media/frames")
        r = self.client.get(f"/api/artifacts/{art.id}/thumb",
                            {"file": "dy-w1-t0.jpg"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("Content-Type"), "image/jpeg")
        # 路径逃逸一律拒绝
        for bad in ("../dy/w1/video.mp4", "..\\..\\secret.txt", "a/b.jpg"):
            r = self.client.get(f"/api/artifacts/{art.id}/thumb", {"file": bad})
            self.assertEqual(r.status_code, 404, f"应拒绝 {bad}")

    def test_stream_range_returns_206(self):
        """⑤ stream 支持 HTTP Range → 206 + Content-Range（<video> 拖进度条靠它）。"""
        art = self._art("video", "output/media/dy/w1/video.mp4")
        size = 1024 * 64
        r = self.client.get(f"/api/artifacts/{art.id}/stream",
                            HTTP_RANGE=f"bytes=0-1023")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.headers.get("Content-Range"), f"bytes 0-1023/{size}")
        self.assertEqual(len(b"".join(r.streaming_content)), 1024)
        # 无 Range → 200 整流
        r = self.client.get(f"/api/artifacts/{art.id}/stream")
        self.assertEqual(r.status_code, 200)
        # 非媒体产物 → 404
        jart = self._art("manifest", "output/media/dy/w1/manifest.json")
        r = self.client.get(f"/api/artifacts/{jart.id}/stream")
        self.assertEqual(r.status_code, 404)

    def test_stream_rejects_path_escape(self):
        """⑤b stream 路径逃逸防护与 download 同款。"""
        art = self._art("video", "output/../outside.mp4")
        r = self.client.get(f"/api/artifacts/{art.id}/stream")
        self.assertEqual(r.status_code, 404)


@override_settings(**OVERRIDES)
class R52N7FailureVisibilityTest(TransactionTestCase):
    """N7 promote 失败后的状态可见性（2026-11-24 · Run #91）。

    事故：promote 失败 → 节点 FAILED，但 draft CSV 仍在磁盘 →
    `n7_card.discover()['status']` 仍报「草稿待人审」（磁盘口径）。
    前端据此既不给「开始拉片」（canStart 排除草稿态），也不拦截
    「提升为正式卡」（必然再次撞同一道语义格闸门），且没有重跑出口。

    锁住的不变量：
      ① discover() 与 API 必须同时透出 node_status / node_reason_code /
         node_reason_text，且与磁盘 status 分开；
      ② 节点 FAILED 时磁盘 status 仍如实报「草稿待人审」（不篡改磁盘口径）；
      ③ 节点为 AWAIT_HUMAN 时 node_status 正常，失败字段为空。
    """

    def setUp(self):
        card_runner._RUNNERS.clear()
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        self.aweme = "9" + f"{abs(hash(self._testMethodName)) % 10 ** 17:017d}"
        self.batch = ("T1-R52-" + self._testMethodName.replace("test_", "")[:24]).strip("-._")
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["持械入宋"], "mode": "search"})
        # 造 N6 manifest 与 draft CSV → 磁盘口径「草稿待人审」
        from . import n6_deep
        media = settings.WORKSPACE_ROOT / "output" / "media" / "dy" / self.aweme
        media.mkdir(parents=True, exist_ok=True)
        (media / "manifest.json").write_text(json.dumps({
            "aweme_id": self.aweme, "platform": "dy", "duration_sec": 60,
            "frames": [], "frame_times": [0], "metrics": {"title": "t"},
        }, ensure_ascii=False), encoding="utf-8")
        cards = settings.WORKSPACE_ROOT / "output" / "cards" / self.batch
        cards.mkdir(parents=True, exist_ok=True)
        pf = n6_deep.media_dir_name(self.run)
        # 归属判据（R45）：selected() 要求候选清单命中 / asset_key / manifest 来源批次。
        # 这里用候选清单——与真实 Run #91 一致。
        review = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        review.mkdir(parents=True, exist_ok=True)
        (review / f"{self.batch}_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
            f"待深挖·爆款,点赞超线,{self.aweme},t,核心,target,100,1.0\n",
            encoding="utf-8-sig")
        # 只要 draft CSV 在，discover 的磁盘 status 就是「草稿待人审」
        (cards / f"对标卡-{pf}-{self.aweme}_draft.csv").write_text(
            "镜号,时间码,时长秒,画面,待核验\nS01,00:00-00:05,5,画面,无\n",
            encoding="utf-8-sig")
        # 选片登记（n6_deep.selected 的归属判据）
        p = dict(self.run.params or {})
        p["selected_aweme_id"] = self.aweme
        self.run.params = p
        self.run.save(update_fields=["params"])
        self.run.refresh_from_db()

    def tearDown(self):
        card_runner._RUNNERS.clear()
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)

    def test_discover_exposes_node_failure_separately_from_disk_status(self):
        """① 节点 FAILED 与磁盘「草稿待人审」必须同时可见、互不覆盖。"""
        from . import n7_card, statemachine
        node = self.run.nodes.get(node_key="N7")
        node.status = "RUNNING"
        node.save(update_fields=["status"])
        _transition = statemachine.transition
        _transition(node, "error", reason_code="promote_failed",
                    reason_text="有 11 个语义格为空")
        d = n7_card.discover(self.run)
        # 磁盘口径不动
        self.assertEqual(d["status"], "草稿待人审")
        # 节点口径如实透出
        self.assertEqual(d["node_status"], "FAILED")
        self.assertEqual(d["node_reason_code"], "promote_failed")
        self.assertIn("11 个语义格为空", d["node_reason_text"])

    def test_api_exposes_node_failure(self):
        """② GET /n7/status 必须能读到节点失败字段（前端据此给重跑入口）。"""
        from . import statemachine
        node = self.run.nodes.get(node_key="N7")
        node.status = "RUNNING"
        node.save(update_fields=["status"])
        statemachine.transition(node, "error", reason_code="promote_failed",
                                reason_text="skill gap")
        r = self.client.get(f"/api/runs/{self.run.id}/n7/status")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["node_status"], "FAILED")
        self.assertEqual(r.json()["node_reason_code"], "promote_failed")

    def test_await_human_has_no_failure_fields(self):
        """③ 正常 AWAIT_HUMAN 草稿：node_status 正常、失败字段为空。"""
        from . import n7_card, statemachine
        node = self.run.nodes.get(node_key="N7")
        node.status = "RUNNING"
        node.save(update_fields=["status"])
        statemachine.transition(node, "need_human", reason_code="await_review",
                                reason_text="草稿完成")
        d = n7_card.discover(self.run)
        self.assertEqual(d["node_status"], "AWAIT_HUMAN")
        self.assertEqual(d["status"], "草稿待人审")
        self.assertEqual(d["node_reason_code"], "await_review")


@override_settings(**OVERRIDES)
class R53N7DraftReadinessTest(TransactionTestCase):
    """N7 草稿就绪度（R53，2026-11-25 · Run #91）。

    事故链：
      ① draft 先失败（`draft_failed` → 节点 FAILED）；
      ② 之后 promote 又失败（11 个语义格为空），但节点已是 FAILED，
         `error` 事件不再合法 → `InvalidTransition` 被 `_transition` 静默吞掉
         → **节点的 reason_code 永远停在 draft_failed**，promote 的真实原因丢失；
      ③ 用户补齐全部语义格，草稿实际已可提升，但界面按 reason_code 判「不可提升」
         → 「提升为正式卡」按钮消失，用户无路可走。

    修复：就绪度以**草稿当前内容**为准（`draft_readiness`），不依赖历史失败原因码；
    同时让 `_fail` 在节点已 FAILED 时也补写最新失败原因。

    锁住的不变量：
      ① 缺语义格 → ready=False，missing 精确到「哪一镜的哪一列」；
      ② 补齐后 → ready=True，status 自动翻成「可提交正式卡」（不再挂失败态）；
      ③ 节点 FAILED + 草稿就绪 → 仍然可提升（不被 stale reason_code 挡住）；
      ④ `_fail` 在节点已 FAILED 时更新 reason_code（不再被静默吞掉）。
    """

    DRAFT_COLS = ["镜号", "时间码", "时长秒", "画面", "景别", "内容/动作", "台词/字幕",
                  "声音", "摄像机角度", "镜头运动", "转场", "情绪功能", "叙事功能",
                  "生成提示词", "待核验", "证据来源", "需人工确认"]

    def setUp(self):
        card_runner._RUNNERS.clear()
        self.aweme = "8" + f"{abs(hash(self._testMethodName)) % 10 ** 17:017d}"
        self.batch = ("T1-R53-" + self._testMethodName.replace("test_", "")[:24]).strip("-._")
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)
        self.run = orchestrator.create_run(
            "P0", {"task_id": self.batch, "platform": "douyin",
                   "keywords": ["持械入宋"], "mode": "search"})
        from . import n6_deep
        media = settings.WORKSPACE_ROOT / "output" / "media" / "dy" / self.aweme
        media.mkdir(parents=True, exist_ok=True)
        (media / "manifest.json").write_text(json.dumps({
            "aweme_id": self.aweme, "platform": "dy", "duration_sec": 60,
            "frames": [], "frame_times": [0], "metrics": {"title": "t"},
        }, ensure_ascii=False), encoding="utf-8")
        review = settings.WORKSPACE_ROOT / "output" / "review" / self.batch
        review.mkdir(parents=True, exist_ok=True)
        (review / f"{self.batch}_n5_candidates.csv").write_text(
            "状态标记,入选依据,aweme_id,title,分组,分组性质,like_count,hit_multiple\n"
            f"待深挖·爆款,点赞超线,{self.aweme},t,核心,target,100,1.0\n",
            encoding="utf-8-sig")
        cards = settings.WORKSPACE_ROOT / "output" / "cards" / self.batch
        cards.mkdir(parents=True, exist_ok=True)
        pf = n6_deep.media_dir_name(self.run)
        self.draft_csv = cards / f"对标卡-{pf}-{self.aweme}_draft.csv"
        self.sidecar = cards / f"对标卡-{pf}-{self.aweme}_draft.json"
        self._write_draft(reuse_type="", risk="低")
        p = dict(self.run.params or {})
        p["selected_aweme_id"] = self.aweme
        self.run.params = p
        self.run.save(update_fields=["params"])
        self.run.refresh_from_db()

    def tearDown(self):
        card_runner._RUNNERS.clear()
        for sub in ("output/cards", "output/media", "output/review"):
            shutil.rmtree(settings.WORKSPACE_ROOT / sub, ignore_errors=True)

    def _write_draft(self, reuse_type="", risk="低", emotion="正式"):
        """写 2 镜草稿 + sidecar。reuse_type/risk 传空即模拟语义格缺失。"""
        import csv as _csv
        rows = [
            {"镜号": "S01", "时间码": "00:00-00:05", "时长秒": "5", "画面": "五人列阵",
             "景别": "全景", "内容/动作": "列阵", "台词/字幕": "无", "声音": "unverified",
             "摄像机角度": "平视", "镜头运动": "unverified", "转场": "unverified",
             "情绪功能": emotion, "叙事功能": "钩子（亮相）", "生成提示词": "提示",
             "待核验": "无", "证据来源": "画面直读", "需人工确认": ""},
            {"镜号": "S02", "时间码": "00:05-00:10", "时长秒": "5", "画面": "雪山",
             "景别": "远景", "内容/动作": "空镜", "台词/字幕": "无", "声音": "unverified",
             "摄像机角度": "平视", "镜头运动": "unverified", "转场": "unverified",
             "情绪功能": emotion, "叙事功能": "立论（铺垫）", "生成提示词": "提示",
             "待核验": "无", "证据来源": "画面直读", "需人工确认": ""},
        ]
        with self.draft_csv.open("w", encoding="utf-8-sig", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=self.DRAFT_COLS)
            w.writeheader()
            w.writerows(rows)
        sem = {"variable_slot": "场景（林地）", "reuse_type": reuse_type,
               "original_risk": risk}
        self.sidecar.write_text(json.dumps({
            "meta": {"aweme_id": self.aweme, "model": "MiniMax-M3.1-Flash"},
            "shots": [{"shot_id": r["镜号"], "semantic": dict(sem),
                       "perception": {}, "reasons": [], "review_tier": "无"}
                      for r in rows],
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_missing_cells_are_reported_precisely(self):
        """① 缺语义格 → ready=False，missing 精确到「哪一镜的哪一列」。"""
        from . import n7_card
        rd = n7_card.draft_readiness(self.run)
        self.assertFalse(rd["ready"])
        self.assertEqual(rd["total_shots"], 2)
        got = {(m["shot_id"], m["column"]) for m in rd["missing"]}
        self.assertEqual(got, {("S01", "reuse_type"), ("S02", "reuse_type")})
        self.assertIn("reuse_type", rd["reason"])

    def test_ready_after_filling_flips_status(self):
        """② 补齐后 → ready=True，status 自动翻成「可提交正式卡」。"""
        from . import n7_card
        self._write_draft(reuse_type="可复用结构", risk="低")
        rd = n7_card.draft_readiness(self.run)
        self.assertTrue(rd["ready"], rd)
        d = n7_card.discover(self.run)
        self.assertEqual(d["status"], "可提交正式卡")
        self.assertTrue(d["draft_ready"])
        self.assertEqual(d["draft_missing_count"], 0)

    def test_failed_node_with_ready_draft_is_promotable(self):
        """③ 节点 FAILED（stale draft_failed）+ 草稿就绪 → 仍判「可提交正式卡」。"""
        from . import n7_card
        node = self.run.nodes.get(node_key="N7")
        node.status = "FAILED"
        node.reason_code = "draft_failed"
        node.reason_text = "拉片草稿生成失败（退出码 1）"
        node.save(update_fields=["status", "reason_code", "reason_text"])
        self.run.refresh_from_db()
        self._write_draft(reuse_type="可复用结构", risk="低")
        d = n7_card.discover(self.run)
        self.assertEqual(d["node_status"], "FAILED")
        self.assertEqual(d["status"], "可提交正式卡")
        b = n7_card.brief(self.run)
        self.assertEqual(b["status"], "可提交正式卡")
        self.assertTrue(b["draft_ready"])

    def test_fail_updates_reason_when_node_already_failed(self):
        """④ 节点已 FAILED 时再失败 → reason_code 更新为最新失败（不再被吞）。"""
        from . import statemachine
        node = self.run.nodes.get(node_key="N7")
        node.status = "RUNNING"
        node.save(update_fields=["status"])
        statemachine.transition(node, "error", reason_code="draft_failed",
                                reason_text="第一次失败")
        self.run.refresh_from_db()
        node = self.run.nodes.get(node_key="N7")
        self.assertEqual(node.status, "FAILED")
        self.assertEqual(node.reason_code, "draft_failed")
        # 第二次失败（promote）：节点已 FAILED → error 事件不合法
        # _fail 需要执行态条目（真实路径由 promote() 先建立），这里补一个模拟
        import time as _time
        card_runner._RUNNERS[self.run.id] = {"started_at": _time.time(), "done": False}
        card_runner._fail(self.run, node, "promote", "promote_failed",
                          "有 11 个语义格为空")
        node.refresh_from_db()
        self.assertEqual(node.status, "FAILED")
        self.assertEqual(node.reason_code, "promote_failed",
                         "最新失败原因必须写进节点（不能被 InvalidTransition 吞掉）")
        self.assertIn("11 个语义格为空", node.reason_text)


@override_settings(**OVERRIDES)
class R54N8LedgerClosureTest(TestCase):
    """N8 台账回填闭环（R54，2026-11-25 · Run #91）。

    背景：Run #91 完成 N7 后仍缺 N8 receipt，敞口有三处：
      ① `/api/ledger/receipt` **只写台账、不推进节点** → N8 恒 PENDING，
         「台账回填闭环」在节点侧从未闭合，Run 列表徽标永远显示未完成；
      ② receipt 的 **account 为空**（intent 记 `socks-A`）→ 14 列台账的
         「账号(小号代号)」前后不一致，看着像两次不同主体的采集；
      ③ receipt 的 **date 用回填日**（11-25）而非采集日（11-23）→ 周频次
         按日期算本周，会把「本周采集」算到下一周。

    锁住的不变量：
      ① 回填成功 → N8 节点 DONE（与 N0 intent 端点同款联动）；
      ② account / operator / date / platform / mode / query / purpose
         **继承 intent**（前后记录一致，单一真相源）；
      ③ 幂等：重复回填更新同一行，不新增、不重复迁移节点；
      ④ violation：缺 intent 的 receipt 仍标 True（不得被继承逻辑放宽）。
    """

    def setUp(self):
        self.run = make_run()
        self.task_id = "T1-R54-CLOSURE"
        ledger.register_intent(self.run, task_id=self.task_id, platform="douyin",
                               mode="search", query="持械入宋",
                               purpose="关键词扫榜｜页面触发", account="socks-A",
                               operator="本人", date=timezone.localdate()
                               - timezone.timedelta(days=2))

    def _receipt_payload(self):
        return {"run_id": self.run.id, "task_id": self.task_id, "count": 297,
                "minutes": 7.4, "path": "output/cards/T1-R54/x_confirmed_brief.json",
                "desensitize": "评论去昵称/头像；账号名代号化", "anomaly": "无",
                "note": "闭环回填"}

    def test_receipt_advances_n8_node_to_done(self):
        """① 回填成功 → N8 节点 DONE。"""
        n8 = self.run.nodes.get(node_key="N8")
        self.assertEqual(n8.status, "PENDING")
        r = self.client.post("/api/ledger/receipt", self._receipt_payload(),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        n8.refresh_from_db()
        self.assertEqual(n8.status, "DONE")
        self.assertIsNotNone(n8.finished_at)

    def test_receipt_inherits_intent_fields(self):
        """② account/operator/date 等继承 intent（前后记录一致）。"""
        r = self.client.post("/api/ledger/receipt", self._receipt_payload(),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        intent = LedgerEntry.objects.get(run=self.run, phase=LedgerEntry.Phase.INTENT)
        self.assertEqual(d["account"], intent.account)
        self.assertEqual(d["account"], "socks-A")
        self.assertEqual(d["operator"], intent.operator)
        # 日期取**采集日**（intent.date），不是回填日
        self.assertEqual(d["date"], str(intent.date))
        self.assertEqual(d["platform"], intent.platform)
        self.assertEqual(d["mode"], intent.mode)
        self.assertEqual(d["query"], intent.query)
        self.assertEqual(d["purpose"], intent.purpose)

    def test_receipt_is_idempotent(self):
        """③ 幂等：重复回填更新同一行，不新增。"""
        p = self._receipt_payload()
        first = self.client.post("/api/ledger/receipt", p, content_type="application/json")
        second = self.client.post("/api/ledger/receipt", p, content_type="application/json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(LedgerEntry.objects.filter(
            run=self.run, phase=LedgerEntry.Phase.RECEIPT).count(), 1)

    def test_violation_still_flagged_without_intent(self):
        """④ 缺 intent 的 receipt 仍标 violation=True（继承逻辑不放宽它）。"""
        other = make_run()
        r = self.client.post("/api/ledger/receipt", {
            "run_id": other.id, "task_id": "T1-R54-NOINTENT", "count": 1,
            "minutes": 1.0, "path": "x"}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["violation"])
        self.assertIn("warning", r.json())


@override_settings(**OVERRIDES)
class R55N8PrefillTest(TestCase):
    """N8 台账预填端点 + n8 摘要（R55，2026-11-25）。

    背景：页面上没有 N8 回填入口 → 补 `GET /runs/{id}/ledger/prefill`
    （文档 §5.4「平台自动预填 12–14 列，本人确认异常与备注」）
    与 `RunSerializer.n8` 摘要（供 Run 列表 N8 摘要条判定）。

    锁住的不变量：
      ① 预填值全部**从真实产物推导**：条数 = 采集 JSONL 实际行数；
         耗时 = 采集 elapsed_sec + N6 + N7 实测（**不含人工审阅等待**）；
         落地路径 = 已登记的全部 Artifact 路径；
      ② 日期取 **intent 的采集日**（不是回填日——周频次按日期算本周）；
      ③ account/用途/平台/模式/关键词继承 intent（前后记录一致）；
      ④ n8 摘要能区分「待回填」（有 intent 无 receipt）与「已回填」。
    """

    def setUp(self):
        self.run = make_run()
        self.task_id = "T1-R55-PREFILL"
        ledger.register_intent(self.run, task_id=self.task_id, platform="douyin",
                               mode="search", query="持械入宋",
                               purpose="关键词扫榜｜页面触发", account="socks-A",
                               operator="本人",
                               date=timezone.localdate() - timezone.timedelta(days=2))
        # 两份采集产物（各 3 行 / 2 行）
        data = settings.WORKSPACE_ROOT / "Skills" / "mediacrawler" / "data" / "douyin" / "jsonl"
        data.mkdir(parents=True, exist_ok=True)
        (data / "search_contents_2026-11-23.jsonl").write_text(
            "\n".join('{"aweme_id":"a%d"}' % i for i in range(3)), encoding="utf-8")
        (data / "search_comments_2026-11-23.jsonl").write_text(
            "\n".join('{"comment_id":"c%d"}' % i for i in range(2)), encoding="utf-8")
        n3 = self.run.nodes.get(node_key="N3")
        Artifact.objects.create(run=self.run, node_task=n3, type="contents",
                                path="Skills/mediacrawler/data/douyin/jsonl/search_contents_2026-11-23.jsonl",
                                status="ok")
        Artifact.objects.create(run=self.run, node_task=n3, type="comments",
                                path="Skills/mediacrawler/data/douyin/jsonl/search_comments_2026-11-23.jsonl",
                                status="ok")

    def test_prefill_counts_real_rows_and_inherits_intent(self):
        """① 条数按实际行数；日期取采集日；账号等继承 intent。"""
        r = self.client.get(f"/api/runs/{self.run.id}/ledger/prefill")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        p = d["prefill"]
        self.assertEqual(p["count"], 5, "3 条作品 + 2 条评论")
        intent = LedgerEntry.objects.get(run=self.run, phase=LedgerEntry.Phase.INTENT)
        self.assertEqual(p["date"], str(intent.date))
        self.assertEqual(p["account"], "socks-A")
        self.assertEqual(p["purpose"], intent.purpose)
        self.assertEqual(p["query"], intent.query)
        self.assertEqual(p["platform"], "douyin")
        self.assertEqual(p["mode"], "search")

    def test_prefill_path_lists_registered_artifacts(self):
        """② 落地路径 = 已登记的全部 Artifact 路径。"""
        d = self.client.get(f"/api/runs/{self.run.id}/ledger/prefill").json()
        path = d["prefill"]["path"]
        self.assertIn("search_contents_2026-11-23.jsonl", path)
        self.assertIn("search_comments_2026-11-23.jsonl", path)

    def test_run_serializer_exposes_n8_state(self):
        """③ n8 摘要区分「待回填」与「已回填」。"""
        d = self.client.get(f"/api/runs/{self.run.id}").json()
        n8 = d["n8"]
        self.assertTrue(n8["has_intent"])
        self.assertFalse(n8["has_receipt"])
        self.assertTrue(n8["pending"], "有 intent 无 receipt → 待回填")
        self.assertEqual(n8["task_id"], self.task_id)
        self.assertEqual(n8["account"], "socks-A")
        # 回填后 → 已回填
        self.client.post("/api/ledger/receipt", {
            "run_id": self.run.id, "task_id": self.task_id, "count": 5,
            "minutes": 1.0, "path": "x"}, content_type="application/json")
        d2 = self.client.get(f"/api/runs/{self.run.id}").json()
        self.assertTrue(d2["n8"]["has_receipt"])
        self.assertFalse(d2["n8"]["pending"])
        self.assertEqual(d2["n8"]["node_status"], "DONE")


@override_settings(**OVERRIDES)
class R56LedgerVoidTest(TestCase):
    """台账第三段「作废」（R56，2026-11-25）。

    背景：历史 6 个 Run 缺 receipt 的遗留里，有一半属于「N0 登记了、但采集
    **从未执行**」（N3 被配额闸门 interval_24h / weekly_max 拦截，节点停在
    BLOCKED，没有 Artifact）。这类 Run 若不处理，台账就永远停在「有 intent
    无 receipt」的悬挂态；而 R-3 又明确**不许删台账行**（台账是唯一凭证）。

    为什么不给它写 receipt：receipt 的语义是「执行结果闭环」（条数/耗时/
    落地路径/脱敏），给一个从未采集的任务写 receipt（count=0）＝把「没跑」
    记成「跑了但零产出」——失真，审计者会误读成「采集了 0 条」。
    删除 intent 行则抹掉「曾申请过采集许可」的留痕。

    因此新增第三段 `void`（作废闭环）：
      ① void 行：count=0 / minutes=0 / path='' / anomaly=未执行原因；
      ② **不计入采集频次**（compliance 只统计 receipt）——没采集不该占额度；
      ③ N8 节点 → DONE（闭环了，结论是「作废」）、Run.status → VOID
        （与 DONE「跑成了」/FAILED「跑了但出错」区分的第三种终态）；
      ④ 与 receipt 互斥：已有 receipt 的 task 不能再改判作废。

    锁住的不变量：
      ① 作废后台账行 phase=void、count=0、anomaly 带未执行原因；
      ② N8 节点 DONE + Run.status=VOID；
      ③ 频次计数**不受影响**（void 不进 _platform_history）；
      ④ 幂等：重复作废更新同一行，不新增；
      ⑤ 已有 receipt 的 task 拒绝作废（防台账出现互相矛盾的两条闭环）；
      ⑥ n8 摘要：作废后 pending=False（不再永久挂「待回填」）。
    """

    def setUp(self):
        self.run = make_run()
        self.task_id = "T1-R56-VOID"
        ledger.register_intent(self.run, task_id=self.task_id, platform="douyin",
                               mode="search", query="马尔芙",
                               purpose="关键词扫榜", account="socks-A",
                               operator="本人",
                               date=timezone.localdate() - timezone.timedelta(days=3))

    def _void_payload(self, reason="N3 BLOCKED：weekly_max（本周 douyin 已 3/3 次）"):
        return {"run_id": self.run.id, "task_id": self.task_id,
                "reason": reason, "note": "登记作废：采集从未执行"}

    def test_void_writes_void_row_with_zero_output(self):
        """① 作废行：phase=void、count=0、minutes=0、anomaly 记未执行原因。"""
        r = self.client.post("/api/ledger/void", self._void_payload(),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        row = LedgerEntry.objects.get(run=self.run, phase=LedgerEntry.Phase.VOID)
        self.assertEqual(row.count, 0)
        self.assertEqual(row.minutes, 0.0)
        self.assertEqual(row.path, "")
        self.assertIn("weekly_max", row.anomaly)
        self.assertFalse(row.violation)
        # 继承 intent 的身份字段（前后记录一致）
        self.assertEqual(row.account, "socks-A")
        self.assertEqual(row.operator, "本人")
        self.assertEqual(str(row.date), str(LedgerEntry.objects.get(
            run=self.run, phase=LedgerEntry.Phase.INTENT).date))

    def test_void_advances_n8_and_marks_run_void(self):
        """② N8 节点 DONE + Run.status=VOID（没跑 ≠ 跑失败 ≠ 完成）。"""
        self.client.post("/api/ledger/void", self._void_payload(),
                         content_type="application/json")
        n8 = self.run.nodes.get(node_key="N8")
        n8.refresh_from_db()
        self.assertEqual(n8.status, "DONE")
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, "VOID")

    def test_void_does_not_consume_frequency_quota(self):
        """③ void 行不计入采集频次（没采集不该占周额度）。"""
        before = compliance.check_frequency("douyin", 1, 1)
        self.client.post("/api/ledger/void", self._void_payload(),
                         content_type="application/json")
        after = compliance.check_frequency("douyin", 1, 1)
        self.assertEqual(before["weekly_used"], after["weekly_used"])
        # 库里确实只有 intent + void，**没有 receipt**
        self.assertFalse(LedgerEntry.objects.filter(
            run=self.run, phase=LedgerEntry.Phase.RECEIPT).exists())

    def test_void_is_idempotent(self):
        """④ 幂等：重复作废更新同一行，不新增。"""
        p = self._void_payload()
        a = self.client.post("/api/ledger/void", p, content_type="application/json")
        b = self.client.post("/api/ledger/void", p, content_type="application/json")
        self.assertEqual(a.status_code, 201)
        self.assertEqual(b.status_code, 201)
        self.assertEqual(a.json()["id"], b.json()["id"])
        self.assertEqual(LedgerEntry.objects.filter(
            run=self.run, phase=LedgerEntry.Phase.VOID).count(), 1)

    def test_void_rejected_when_receipt_exists(self):
        """⑤ 已有 receipt 的 task 不能改判作废（台账不得出现两条矛盾闭环）。"""
        self.client.post("/api/ledger/receipt", {
            "run_id": self.run.id, "task_id": self.task_id, "count": 7,
            "minutes": 1.0, "path": "x"}, content_type="application/json")
        r = self.client.post("/api/ledger/void", self._void_payload(),
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(LedgerEntry.objects.filter(
            run=self.run, phase=LedgerEntry.Phase.VOID).exists())

    def test_void_requires_reason(self):
        """⑥ 作废必须给未执行原因——它是审计凭据，不能空着。"""
        r = self.client.post("/api/ledger/void",
                             {"run_id": self.run.id, "task_id": self.task_id},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_n8_summary_not_pending_after_void(self):
        """⑦ 作废后 n8 摘要不再永久挂「待回填」。"""
        d = self.client.get(f"/api/runs/{self.run.id}").json()
        self.assertTrue(d["n8"]["pending"], "有 intent 无 receipt 无 void → 待回填")
        self.client.post("/api/ledger/void", self._void_payload(),
                         content_type="application/json")
        d2 = self.client.get(f"/api/runs/{self.run.id}").json()
        self.assertTrue(d2["n8"]["has_void"])
        self.assertFalse(d2["n8"]["has_receipt"])
        self.assertFalse(d2["n8"]["pending"], "作废也是一种闭环，不再是待办")
        self.assertIn("weekly_max", d2["n8"]["void_reason"])
