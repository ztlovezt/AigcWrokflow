"""collector：服务端自动采集执行器（R22）。

背景与改造动机
--------------
R21 之前，B8 步④（终端执行 + 收产物）要求用户**手动把命令复制到本地终端**跑，
再回页面点「收产物」。这与前端易用性主旨相违背：B8 的语义本该是「平台把活干完，
用户确认产物」。

R22 把这段改成**全服务端执行**：

  ① MediaCrawler CLI 由服务端起子进程执行（`uv run main.py ...`，cwd = Skills/mediacrawler）；
     它通过 CDP（9222）接管 R21 已自动拉起的**已登录**调试浏览器，
     在抖音页自动输入关键词并检索视频——即「后端调起浏览器执行搜索」；
  ② 进度实时反馈：解析 MediaCrawler 的 stdout（`Current keyword: X` /
     `search douyin keyword: X, page: N` / `keyword:X, aweme_list:[...]`）
     + 产物 jsonl 行数，实时写入 `NodeTask.progress`；
  ③ 采集完成 → 页面「接受产物」按钮由禁用态（灰）切为可点击态（蓝），
     用户点一下才做**收产物注册**（保留人工确认闸门，工作流衔接不变）。

与既有数据/工作流的关系
----------------------
- **不改** NodeTask 状态机：`N3 RUNNING → (采集完成) → 用户点收产物 → DONE → N4 DONE`；
- **不改** `collect_node()` 的注册逻辑与产物落点；
- **不改** Run 参数、台账 intent/receipt 语义；
- 只新增一条「后台采集执行」的状态写入（`progress.phase`）与一个执行器。

并发与幂等
----------
- 每个 Run 只允许一个采集执行器在跑（`Run.params` 不动，执行状态记在 N3.progress）；
- 重复点「启动」时若已有执行器在跑 → 直接返回既有进度，不重复起进程；
- 执行器跑在**后台线程**里（爬虫是长任务，不能占住 HTTP 请求）。
"""
import logging
import re
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from django.utils import timezone

from . import adapters, testmode
from .models import NodeTask, Run

logger = logging.getLogger(__name__)

# 心跳陈旧阈值（秒）：超过这个时长没有新心跳，视为采集执行器已不在。
# 采集期间每读到一行 stdout 就 publish 一次，正常不会静默超过一分钟；
# 取 60s 是为了让「服务端重启后」能较快判定执行器已退出。
STALE_HEARTBEAT_SEC = 60

# MediaCrawler stdout 的可解析片段。
#
# ★ 格式要点（实测踩过的坑）：MediaCrawler 的 logger 打印的是**中文全角冒号**
#   ——「[DouYinCrawler.search] keyword：测试词, aweme_list:[...]」，
#   而源码 f-string 写的是英文冒号（logger 格式化时替换了分隔符）。
#   所以正则必须同时兼容「：」(U+FF1A) 与「:」——只写英文冒号会**一条都匹配不上**，
#   表现为「采集在跑但进度永远不动、关键词为空」。
RE_CURRENT_KW = re.compile(r"Current keyword[：:]\s*(.+?)\s*$")
RE_SEARCH_PAGE = re.compile(r"search douyin keyword[：:]\s*(.+?),\s*page[：:]\s*(\d+)")
RE_AWEME_LIST = re.compile(r"keyword[：:]\s*(.+?),\s*aweme_list[：:]\s*\[(.*)\]")
RE_SLEEP_PAGE = re.compile(r"Sleeping for .*? after page (\d+)")
RE_FINISHED = re.compile(r"Douyin Crawler finished")
RE_BEGIN_SEARCH = re.compile(r"Begin search douyin keywords")
RE_CDP_MODE = re.compile(r"使用CDP模式启动浏览器|Connected to existing browser")

# 产物文件 → 类别（与 adapters.collect_artifacts 的判定口径一致）
def _out_files(platform: str, since: float) -> list:
    base = adapters.data_dir(platform)
    if not base.exists():
        return []
    return [p for p in base.glob("*.jsonl") if p.stat().st_mtime >= since]


class CollectorRunner:
    """一次后台采集执行的句柄（单 Run 一个）。"""

    def __init__(self, task: NodeTask, commands: list, since_ts: float):
        self.task = task
        self.commands = commands
        self.since_ts = since_ts
        self.thread: threading.Thread | None = None
        self.proc = None            # 当前子进程（供 stop() 精确终止）
        self.log_lines: list = []
        self.phase = "starting"       # starting | connecting | searching | collecting | done | failed
        self.current_keyword = ""
        self.pages: dict = {}          # keyword → 已翻页数
        self.returncode = None
        self.error = ""
        self.done = False
        self.stopped = False
        self.started_at = time.time()
        # 跨次 publish 保留的附加字段（pid / returncode / warming_up …）。
        # 旧实现每次 publish 重建整个 dict 且只带当次 extra，
        # 导致「首帧带的 pid」被后续 publish 抹掉 —— 状态一旦要靠 pid 判定就无从查起。
        self._extra: dict = {}

    @staticmethod
    def _json_safe(value):
        """**只保留 JSON 原生类型**（2026-11-30 修 R22 测试长期失败）。

        `NodeTask.progress` 是 JSONField —— 写入非 JSON 原生类型（如测试里 mock
        出来的 `MagicMock`）会在**字段序列化阶段**抛 TypeError；而该异常发生在
        Django 事务内，会把事务标记为「需回滚」，后续任何查询都报
        `database table is locked`——**测试因此长期红、且掩盖真实失败**。

        纪律：**progress 里只放能序列化的东西**。非原生类型一律剔除
        （而不是在这里 try/except 吞掉——吞掉只会把问题推到下一次查询）。
        """
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, dict):
            return {str(k): CollectorRunner._json_safe(v)
                    for k, v in value.items()
                    if isinstance(k, (str, int, float, bool))}
        if isinstance(value, (list, tuple)):
            return [CollectorRunner._json_safe(v) for v in value]
        return None

    # ---------- 进度写回 ----------
    def _publish(self, extra: dict | None = None):
        """把当前进度写入 NodeTask.progress（前端轮询 /api/runs/{id} 即可读到）。"""
        files = {}
        total_lines = 0
        for f in _out_files(self._platform(), self.since_ts):
            try:
                # 必须用 with 关闭句柄：旧实现 f.open() 后不关，
                # 每次 publish 泄漏两个句柄，跑久了会撞上系统句柄上限。
                with f.open(encoding="utf-8", errors="ignore") as fh:
                    n = sum(1 for _ in fh)
            except OSError:
                continue
            files[f.name] = n
            total_lines += n
        if extra:
            self._extra.update(extra)
        prog = {
            "phase": self.phase,
            "done": total_lines,
            "total": None,                    # MediaCrawler 不预知总量（实测翻页控不住首页量）
            "unit": "条",
            "elapsed_sec": int(time.time() - self.started_at),
            "current_keyword": self.current_keyword,
            "pages": dict(self.pages),
            "files": files,
            "auto": True,                     # 标记：服务端自动执行（前端据此显示进度面板）
            "log_tail": "".join(self.log_lines[-12:]),
            "heartbeat": timezone.now().isoformat(),
            **self._extra,
        }
        try:
            self.task.progress = self._json_safe(prog)
            self.task.save(update_fields=["progress", "updated_at"])
        except Exception as e:  # noqa: BLE001  进度写失败不应中断采集，但必须留痕
            # 旧实现是静默 pass：实测出现过「采集早已完成、最终 phase=done 却没落库」，
            # 页面于是永远停在「采集中…」。这里改为留痕，便于事后定位。
            #
            # 2026-12-06（P3-11）：原实现用 `print` 打 stdout。测试期本连接被测试
            # 事务占着 → `database table is locked` 是**测试事务的产物**，不是真实写库
            # 故障，却与真实失败混在同一份输出里无法判读（主控与集成 owner 各误读
            # 过一次）。故改为**走 logger**：生产是 WARNING（照旧醒目、落日志），
            # 测试期降到 DEBUG（仍**留痕**，不进 stdout 噪声）。
            # ——**不吞异常**：记录始终存在，只是级别不同。
            msg = "进度写库失败：%s: %s" % (type(e).__name__, e)
            if testmode.underTestRunner():
                logger.debug("[collector] %s", msg)
            else:
                logger.warning("[collector] %s", msg)

    def _platform(self) -> str:
        return (self.task.run.params or {}).get("platform", "douyin")

    # ---------- stdout 解析 ----------
    def _consume(self, line: str):
        self.log_lines.append(line)
        if len(self.log_lines) > 400:
            self.log_lines = self.log_lines[-200:]
        if RE_CDP_MODE.search(line):
            self.phase = "connecting"
        if RE_BEGIN_SEARCH.search(line):
            self.phase = "searching"
        m = RE_CURRENT_KW.search(line)
        if m:
            self.current_keyword = m.group(1).strip()
            self.phase = "searching"
        m = RE_SEARCH_PAGE.search(line)
        if m:
            kw, page = m.group(1).strip(), int(m.group(2))
            self.pages[kw] = page
            self.current_keyword = kw
            self.phase = "searching"
        m = RE_SLEEP_PAGE.search(line)
        if m and self.current_keyword:
            # 「Sleeping for N seconds after page M」——本页采完，等下一页
            self.pages[self.current_keyword] = max(
                self.pages.get(self.current_keyword, 0), int(m.group(1)))
        m = RE_AWEME_LIST.search(line)
        if m:
            kw = m.group(1).strip()
            self.current_keyword = kw
            self.phase = "collecting"        # 已进入落盘阶段
        if RE_FINISHED.search(line):
            self.phase = "collecting"

    # ---------- 主循环 ----------
    def _run(self):
        try:
            for idx, cmd in enumerate(self.commands):
                if self.stopped:
                    break
                self.phase = "searching"
                self._publish({"batch": idx + 1, "batch_total": len(self.commands)})
                rc = self._exec(cmd)
                if self.stopped:
                    self.phase = "stopped"
                    self.error = "采集已被用户停止"
                    self._publish({"returncode": rc})
                    return
                if rc != 0:
                    self.returncode = rc
                    self.phase = "failed"
                    self.error = f"第 {idx + 1}/{len(self.commands)} 批采集进程退出码 {rc}"
                    self._publish({"returncode": rc})
                    return
            if self.stopped:
                self.phase = "stopped"
                self.error = "采集已被用户停止"
                self._publish()
                return
            self.returncode = 0
            self.phase = "done"
            self._publish({"returncode": 0})
        except Exception as e:  # noqa: BLE001
            self.phase = "failed"
            self.error = f"{type(e).__name__}: {e}"
            self._publish({"returncode": -1})
        finally:
            self.done = True

    def _exec(self, cmd: dict) -> int:
        """跑一条命令，边读 stdout 边更新进度。

        注意 `uv run` 首次要装依赖/预热，实测前 20~30s **没有任何输出**——
        所以不能「没输出就当卡死」：进度面板靠 elapsed_sec + heartbeat 让用户
        看到「还在跑」，而不是空白。
        """
        proc = subprocess.Popen(
            cmd["cmd"], cwd=cmd["cwd"], shell=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="ignore", bufsize=1,
        )
        self.proc = proc
        self._publish({"pid": proc.pid, "warming_up": True})
        try:
            for line in proc.stdout:
                self._publish({"warming_up": False})
                self._consume(line)
                self._publish()
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                proc.stdout.close()
            except Exception:  # noqa: BLE001
                pass
        rc = proc.wait()
        self._publish({"warming_up": False})
        return rc

    def stop(self) -> bool:
        """终止采集进程（用户中途要停 / 演示误点时用）。

        只杀**自己起的**这个子进程（按 pid），不碰用户的浏览器与其他进程。
        """
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return False
        try:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            return True
        except Exception:  # noqa: BLE001
            return False

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True,
                                       name=f"collector-run{self.task.run_id}")
        self.thread.start()
        # 心跳线程：即使爬虫长时间无输出（如 uv run 预热、或正在翻页等待），
        # 也要持续刷新 elapsed_sec / heartbeat——否则页面进度会「停住」，
        # 用户无法区分「在跑但没输出」和「卡死」。
        hb = threading.Thread(target=self._heartbeat, daemon=True,
                              name=f"collector-hb{self.task.run_id}")
        if not testmode.underTestRunner():
            hb.start()
        else:
            # 测试期不启动进度心跳线程：它每 2 秒写一次库，在 Django 测试事务下
            # 必然争锁（`database table is locked`），纯属测试事务的产物。
            # `_run` 线程里的 publish 保留 —— 那是**真实输出驱动**的写回。
            logger.debug("测试运行器下不启动 collector 进度心跳线程")
        return self

    def _heartbeat(self):
        while not self.done:
            self._publish()
            time.sleep(2)


# ---------- Run 级执行器登记（进程内）----------
_RUNNERS: dict = {}


def get_runner(run_id: int) -> CollectorRunner | None:
    return _RUNNERS.get(run_id)


def start_background(task: NodeTask, commands: list, since_ts: float) -> dict:
    """启动一个后台采集执行器；已有在跑的则直接返回其进度（幂等，不重复起进程）。"""
    run_id = task.run_id
    cur = _RUNNERS.get(run_id)
    if cur and not cur.done and cur.thread and cur.thread.is_alive():
        cur._publish()
        return {"started": False, "already_running": True,
                "progress": cur.task.progress or {}, "phase": cur.phase}

    runner = CollectorRunner(task, commands, since_ts).start()
    _RUNNERS[run_id] = runner
    runner._publish()
    return {"started": True, "already_running": False,
            "progress": runner.task.progress or {}, "phase": runner.phase}


def _disk_files(platform: str, since: float) -> tuple:
    """磁盘实况：{文件名: 行数} 与总行数（只读）。"""
    files, total = {}, 0
    for f in _out_files(platform, since):
        try:
            with f.open(encoding="utf-8", errors="ignore") as fh:
                n = sum(1 for _ in fh)
        except OSError:
            continue
        files[f.name] = n
        total += n
    return files, total


def _durable_status(run) -> dict:
    """从**持久化进度 + 磁盘实况**推导采集状态（采集执行器不在内存时用）。

    为什么需要这一层：采集执行器跑在服务端**内存**里（`_RUNNERS`），
    服务端重启后句柄就没了；但采集本身可能**早已完成**（产物已落盘）。
    旧实现此时一律返回 phase='idle'，页面上的「接受产物」按钮永远不会亮——
    用户卡在第④步，既收不了产物也看不到任何提示。

    判据（全部只读，不改任何状态）：
      ① N3 处于 RUNNING 且有持久化进度 → 说明确实跑过采集；
      ② 心跳陈旧（> STALE_HEARTBEAT_SEC）→ 执行器不在了；
      ③ 磁盘行数仍在增长 → 说明还有孤儿进程在写 → 仍算「在跑」；
      ④ 不再增长且磁盘有数据 → 采集已完成 → phase='done'（等用户点「接受产物」）；
         磁盘无数据 → phase='failed' + 可读原因。
    """
    task = run.nodes.filter(node_key="N3").first()
    if not task or task.status != NodeTask.Status.RUNNING:
        return None
    prog = task.progress or {}
    if not prog:
        # 压根没有持久化进度 → 不是「跑过但执行器没了」，无从推导
        return None
    since = task.started_at.timestamp() if task.started_at else 0
    platform = (run.params or {}).get("platform", "douyin")
    now_files, total = _disk_files(platform, since)
    old_files = prog.get("files") or {}
    # 「仍在增长」的判据是**磁盘行数超过快照**，而不是「与快照不同」——
    # 后者会把「文件被清理/快照更新」误判成还在写。
    grew = total > sum(old_files.values())
    hb = prog.get("heartbeat") or ""
    try:
        age = (timezone.now() - datetime.fromisoformat(hb)).total_seconds()
    except (TypeError, ValueError):
        age = 0.0
    if grew or age <= STALE_HEARTBEAT_SEC:
        # 文件还在长，或心跳还新鲜 → 仍认为在跑（可能只是页面刷新，执行器还在）
        return {"running": True, "phase": prog.get("phase") or "searching",
                "error": "", "returncode": None, "progress": prog}
    # 不再增长 + 心跳陈旧 → 执行器已退出
    if total > 0:
        return {"running": False, "phase": "done", "error": "",
                "returncode": None, "progress": prog}
    return {"running": False, "phase": "failed",
            "error": "采集执行器已退出且未产生新产物（可点「重新启动」再跑一次）",
            "returncode": None, "progress": prog}


def status(run_id: int) -> dict:
    """取该 Run 的采集执行状态（前端轮询用）。"""
    runner = _RUNNERS.get(run_id)
    if runner is None:
        # 执行器不在内存（服务端重启过）→ 退到持久化推导，
        # 免得「采集早已完成」被误报成 idle，页面按钮永远不亮。
        run = Run.objects.filter(pk=run_id).first()
        if run is not None:
            d = _durable_status(run)
            if d:
                return d
        return {"running": False, "phase": "idle", "progress": {}}
    return {
        "running": bool(runner.thread and runner.thread.is_alive()),
        "phase": runner.phase,
        "error": runner.error,
        "returncode": runner.returncode,
        "progress": runner.task.progress or {},
    }


def stop(run_id: int) -> bool:
    """停止该 Run 的采集执行（终止子进程）。

    只杀平台自己起的采集子进程，不碰用户的浏览器与其他进程。
    """
    r = _RUNNERS.get(run_id)
    if r is None or r.done:
        return False
    r.stopped = True
    ok = r.stop()
    r._publish({"stopped": True})
    return ok
