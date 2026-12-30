"""browser-manager：CDP 三态探测 + **调试浏览器自动拉起** + 登录态自愈（R21）。

三态：no_listen（端口无监听）/ cdp_error（有监听但 CDP 异常）/ ok（CDP 可用）。
登录态：/playwright 可用时查 5 cookie + 登录按钮（复用 P0_W1/_check_douyin_login.py 口径），
不可用时 login_ok=None 并注明「仅 HTTP 探测」。

**CDP 探测与启动的唯一真源都是 `scripts/lib/start_debug_browser.py`**（N-03 / R21）：
本模块不自带探测或启动实现，而是加载脚本模块并委托它的 `probe()` / `launch()` /
`wait_ready()`——避免两份实现漂移。

R21 变更（为什么现在可以由平台代启动）
--------------------------------------
原文口径是「平台不代劳启动 GUI」（§1.3），其**真实理由**是：用 `subprocess.Popen`
拉起的 GUI 进程属于当前会话的进程树，会话被清理时会一起被收走，最后只剩占了
profile 锁的僵尸子进程，下次连调试端口都开不出来。

`start_debug_browser.py` 的 `launch()` 走的是 **WMI `Win32_Process.Create`**——由
WmiPrvSE（独立于本会话的进程）拉起 Chrome，父进程不在本会话进程树里，因此能活过
会话清理。既然这个障碍已被脚本层解决，「点按钮还得让人先去终端敲 chrome 命令」
就只剩操作成本、没有技术必要性。故 R21 起：

  - 点「启动 N3 采集」→ 平台先探测；9222 无监听则**自动拉起**（WMI）并
    **等待 CDP 就绪**（默认 25s，轮询 /json/version），就绪后再走后续采集；
  - 登录态失效 → 平台**自动在调试浏览器里打开抖音页**并返回 `qr_required`，
    前端提示「请扫码」并轮询登录态，**扫完自动继续**，无需用户敲任何命令；
  - 采集命令（MediaCrawler 那一步）仍按半托管下发到用户终端执行——那是长耗时
    任务，需要人看进度与产物，与本节的启动自动化不是一回事。
"""
import importlib.util
import json
import sys
import time
import urllib.request
from pathlib import Path

from django.conf import settings

LOGIN_COOKIE_KEYS = {"sessionid", "sessionid_ss", "sid_tt", "uid_tt", "passport_csrf_token"}

# 脚本模块的加载路径：仓库根 / scripts/lib/start_debug_browser.py
# 用 WORKSPACE_ROOT 而不是 __file__ 推算——平台可能被以别的工作目录启动，
# 且 PIPELINE_WORKSPACE 环境变量是现有的唯一工作区入口（settings.py:12）。
_SCRIPT_PATH = Path(settings.WORKSPACE_ROOT) / "scripts" / "lib" / "start_debug_browser.py"

# 自动启动参数（R21）
LAUNCH_WAIT_SEC = 25.0      # 等待 CDP 就绪的上限（与脚本 --timeout 默认一致）
LAUNCH_MIN_GAP_SEC = 12.0   # 失败后的冷却：短时间重复点按钮不反复拉起进程
_LAST_LAUNCH = {"ts": 0.0, "result": None}   # 进程内节流状态（防御连点/重试风暴）

# 抖音首页（调试浏览器启动时默认打开；登录态失效时也用它唤出登录入口）
DOUYIN_HOME = "https://www.douyin.com/"


def _load_script():
    """加载脚本模块（按路径 importlib 加载，因为 scripts/ 不是 Python 包）。"""
    if not _SCRIPT_PATH.exists():
        raise FileNotFoundError(f"找不到浏览器脚本：{_SCRIPT_PATH}")
    name = "_sdb_start_debug_browser"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载浏览器脚本：{_SCRIPT_PATH}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _http_json(path: str, timeout=5):
    url = settings.CDP_URL + path
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def probe() -> dict:
    """返回 {state, cdp_ok, login_ok, browser, douyin_page, detail, fix_command}。

    三态判定委托 `scripts/lib/start_debug_browser.py::probe()`（唯一真源）；
    登录态校验是平台层职责，叠在委托结果之上。
    """
    result = {
        "state": "no_listen", "cdp_ok": False, "login_ok": None,
        "browser": None, "douyin_page": None, "detail": "",
        "fix_command": r'chrome --remote-debugging-port=9222 --user-data-dir="C:\AI\chrome-debug"',
    }

    # ① 三态探测（委托脚本层，唯一真源）
    try:
        script = _load_script()
        base = script.probe(script.DEFAULT_PORT)
    except Exception as e:
        # 脚本加载失败属于环境问题：不能因此说「浏览器可用」，也不能说端口不通。
        # 归入 cdp_error 并说明原因——比假报 ok 安全。
        result["state"] = "cdp_error"
        result["detail"] = f"无法加载浏览器脚本（{type(e).__name__}: {e}），探测未完成"
        return result

    result["state"] = base["state"]
    result["cdp_ok"] = base.get("cdp_ok", False)
    result["browser"] = base.get("browser")
    result["douyin_page"] = base.get("douyin_page")
    result["detail"] = base.get("detail", "")

    if result["state"] != "ok":
        return result

    # ② 登录态（平台层职责；playwright 是可选依赖）
    try:
        from playwright.sync_api import sync_playwright  # 可选依赖
        with sync_playwright() as p:
            b = p.chromium.connect_over_cdp(settings.CDP_URL)
            ctx = b.contexts[0]
            names = {c["name"] for c in ctx.cookies("https://www.douyin.com")}
            result["login_ok"] = bool(LOGIN_COOKIE_KEYS & names)
            result["detail"] = "CDP 可用，登录态已校验"
            b.close()
    except ImportError:
        result["login_ok"] = None
        result["detail"] = "CDP 可用（playwright 未装，登录态未校验）"
    except Exception as e:
        result["login_ok"] = None
        result["detail"] = f"CDP 可用，登录态校验失败：{e}"

    return result


# ---- R21：调试浏览器自动拉起 + 登录态自愈 ----

def _open_login_page(port: int) -> bool:
    """在调试浏览器里唤出抖音页，供用户扫码（CDP HTTP API）。

    **已有抖音标签页就复用**（返回 True，不新开）——扫码要在一个固定窗口完成，
    反复重试时不断新开标签页只会让用户找不到该扫哪一个。
    没有时才新开一个。

    Chrome 111+ 的 `/json/new` 只接受 PUT，GET 会返回 405；两者都试一遍以兼容旧版。
    """
    # ① 先看是否已经有抖音页在调试浏览器里
    try:
        pages = _http_json("/json/list", timeout=3)
        for t in pages:
            if t.get("type") == "page" and str(t.get("url", "")).startswith("https://www.douyin.com"):
                return True
    except Exception:  # noqa: BLE001
        pass

    # ② 没有则新开（精选页是采集入口页，也是登录入口）
    url = f"{settings.CDP_URL}/json/new?{DOUYIN_HOME}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for method in ("PUT", "GET"):
        try:
            req = urllib.request.Request(url, method=method)
            with opener.open(req, timeout=5) as r:
                return 200 <= getattr(r, "status", 200) < 300
        except Exception:  # noqa: BLE001
            continue
    return False


def login_check() -> dict:
    """轻量登录态检查（供前端轮询「扫完了吗」，不做完整三态探测的额外动作）。

    返回 {state, login_ok, persisted, detail}。login_ok=True 表示关键 cookie 齐全。
    """
    out = {"state": "unknown", "login_ok": None, "persisted": False, "detail": ""}
    try:
        script = _load_script()
    except Exception as e:  # noqa: BLE001
        out["detail"] = f"浏览器脚本不可用（{type(e).__name__}: {e}）"
        return out
    try:
        out["persisted"] = bool(script.login_state_persisted(str(script.DEFAULT_USER_DATA_DIR)))
    except Exception:  # noqa: BLE001
        pass
    p = probe()
    out["state"] = p["state"]
    out["login_ok"] = p["login_ok"]
    out["detail"] = p["detail"]
    return out


def _finish_login(out: dict, script, *, open_login: bool, note: str = "") -> dict:
    """就绪后校验登录态：OK → 放行；失效 → 自动开登录页并要求扫码（qr_required）。"""
    port = int(getattr(script, "DEFAULT_PORT", 9222))
    try:
        logged, why = script.check_login(port)
    except Exception as e:  # noqa: BLE001
        logged, why = None, f"登录态校验失败（{type(e).__name__}: {e}）"

    out["login_state"] = ("logged_in" if logged is True
                          else "expired" if logged is False else "unknown")
    prefix = f"调试浏览器{note}" if note else "调试浏览器"

    if logged is True:
        out.update(ok=True, blocking=False, code="", text=f"{prefix}；{why}")
        return out
    if logged is None:
        # 查不了不等于没登录：放行但告警（原口径保留，空数据由 N3 熔断兜底）
        out.update(ok=True, blocking=False, code="login_unverified",
                   text=f"{prefix}，但登录态无法校验：{why}")
        return out

    # 登录态失效：自动打开抖音页，返回 qr_required 让前端提示扫码并轮询
    opened = False
    if open_login:
        try:
            opened = _open_login_page(port)
        except Exception:  # noqa: BLE001
            opened = False
    out.update(ok=False, blocking=True, code="login_expired",
               qr_required=True, login_page_opened=opened,
               text=(f"{prefix}，但登录态已失效。平台已自动打开抖音页——"
                     "请在调试浏览器窗口用**小号**扫码登录，扫完平台会自动继续"
                     "（登录态会持久化，下次免扫）。"))
    return out


def _launch_and_wait(out: dict, script, timeout: float, open_login: bool) -> dict:
    """自动拉起调试浏览器并等待 CDP 就绪（R21 核心）。"""
    # 节流：刚失败过就别反复拉起（连点按钮 / 前端自动重试都会打到同一个入口）
    now = time.time()
    if now - _LAST_LAUNCH["ts"] < LAUNCH_MIN_GAP_SEC and _LAST_LAUNCH["result"]:
        cached = dict(_LAST_LAUNCH["result"])
        cached["throttled"] = True
        cached["text"] = (cached.get("text", "") +
                          f"（{int(LAUNCH_MIN_GAP_SEC - (now - _LAST_LAUNCH['ts']))}s 内不重复拉起）")
        return cached

    def remember(result: dict) -> dict:
        _LAST_LAUNCH.update(ts=time.time(), result=dict(result))
        return result

    try:
        chrome = script.find_chrome()
    except Exception as e:  # noqa: BLE001
        chrome = None
        out["text"] = f"查找 chrome.exe 失败：{e}"
    if not chrome:
        out.update(code="browser_no_chrome",
                   text="找不到 chrome.exe（已查 PATH 与常见安装位置）——"
                        "装好 Chrome 后重试即可，无需手动执行命令")
        return remember(out)

    udd = str(script.DEFAULT_USER_DATA_DIR)
    port = int(getattr(script, "DEFAULT_PORT", 9222))

    # 回收上次会话遗留：主进程还在但 CDP 探不到，说明它已失效且占着 profile 锁，
    # 不清理的话新实例只会在旧实例里开标签页、调试端口开不出来。
    # 只针对本平台专用的调试 profile（DEFAULT_USER_DATA_DIR），不碰用户日常浏览器。
    try:
        stale = [p["pid"] for p in script.chrome_processes(udd)]
        if stale:
            out["recycled_stale"] = script.kill_pids(stale)
            time.sleep(1.0)
    except Exception:  # noqa: BLE001
        pass

    try:
        pid = script.launch(chrome, port, udd)
    except Exception as e:  # noqa: BLE001
        out.update(code="browser_launch_failed",
                   text=f"自动启动调试浏览器失败：{e}（可重试；无需手动执行命令）")
        return remember(out)

    out["launch_pid"] = pid
    out["launched"] = True

    t0 = time.time()
    try:
        ready, info = script.wait_ready(port, timeout)
    except Exception as e:  # noqa: BLE001
        ready, info = False, f"{type(e).__name__}: {e}"
    out["waited_sec"] = round(time.time() - t0, 1)

    if not ready:
        out.update(code="browser_launch_timeout",
                   text=(f"已自动启动调试浏览器（pid={pid}），但 {timeout:.0f}s 内 CDP 未就绪："
                         f"{info}。平台会在稍后重试时复用同一进程，无需手动执行命令"))
        return remember(out)

    p2 = probe()
    out["state"] = p2["state"]
    if p2["state"] != "ok":
        out.update(code="browser_down",
                   text=f"调试浏览器进程已起，但 CDP 仍异常：{p2['detail']}")
        return remember(out)

    # 成功：清掉节流记录
    _LAST_LAUNCH.update(ts=0.0, result=None)
    return _finish_login(out, script, open_login=open_login,
                         note=f"已自动启动（{out['waited_sec']}s 内 CDP 就绪）")


def ensure_browser(*, auto_launch: bool = True, timeout: float = LAUNCH_WAIT_SEC,
                   open_login: bool = True) -> dict:
    """确保调试浏览器可用：探测 → 必要时**自动拉起** → 等 CDP 就绪 → 校验登录态。

    返回 {ok, blocking, code, text, launched, launch_pid, waited_sec,
          recycled_stale, state, login_state, persisted, qr_required,
          login_page_opened, steps}

    `auto_launch=False` 时退化为「只探测、不启动」（保留给显式只读场景与单测）。
    """
    out = {
        "ok": False, "blocking": True, "code": "", "text": "",
        "launched": False, "launch_pid": None, "waited_sec": 0.0, "recycled_stale": 0,
        "state": "unknown", "login_state": "unknown", "persisted": False,
        "qr_required": False, "login_page_opened": False,
        "script_cmd": "", "steps": [],
    }
    try:
        script = _load_script()
        out["script_cmd"] = _script_cmd_line()
    except Exception as e:  # noqa: BLE001
        out.update(code="script_missing",
                   text=f"浏览器脚本不可用（{type(e).__name__}: {e}）→ 无法自动启动，已阻断")
        return out

    try:
        out["persisted"] = bool(script.login_state_persisted(str(script.DEFAULT_USER_DATA_DIR)))
    except Exception:  # noqa: BLE001
        pass

    p = probe()
    out["state"] = p["state"]
    out["login_state"] = ("logged_in" if p["login_ok"] is True
                          else "expired" if p["login_ok"] is False else "unknown")

    if p["state"] == "ok":
        return _finish_login(out, script, open_login=open_login, note="已在运行")

    if p["state"] == "cdp_error":
        # 端口被普通 Chrome 占着（没开调试端口）——再启动一个也没用。
        # 结束用户正在用的浏览器属破坏性操作，平台不自动做。
        out.update(code="browser_down",
                   text=("9222 端口被普通 Chrome 占用（该进程未开调试端口），"
                         "自动重启无效——需先关掉那个 Chrome 窗口后重试"))
        return out

    # no_listen
    if not auto_launch:
        out.update(code="browser_down", text=p["detail"] or "调试浏览器不可用（未开启自动启动）")
        return out

    return _launch_and_wait(out, script, timeout, open_login)


def preflight_for_collect(auto_launch: bool = True,
                          timeout: float = LAUNCH_WAIT_SEC) -> dict:
    """采集类任务启动前的预检（R21：**自动拉起 + 自动等就绪 + 登录自愈**）。

    返回 {ok, blocking, code, text, steps[], script_cmd, login_state, persisted,
          launched, launch_pid, waited_sec, qr_required, login_page_opened}

    - `ok=True`  → 浏览器与登录态就绪，可继续采集
    - `ok=False` → 阻断；`code` 指明原因（browser_down / browser_launch_timeout /
      browser_no_chrome / browser_launch_failed / login_expired / script_missing）
    - `qr_required=True` → 登录态失效且已自动打开登录页，前端应提示扫码并轮询
      `/api/browser/login-check`，扫完自动继续

    与旧版的区别：**不再让用户去终端执行 chrome 命令或 --check 探测**。启动由
    `ensure_browser()` 通过脚本的 WMI `launch()` 完成（能活过会话清理），
    `steps` 只保留「需要人做的那一件事」（扫码 / 关掉占端口的普通 Chrome）。
    """
    out = ensure_browser(auto_launch=auto_launch, timeout=timeout, open_login=True)

    if out["ok"]:
        return out

    code = out["code"]
    if code == "login_expired":
        out["steps"] = [
            {"n": 1, "title": "在调试浏览器窗口扫码登录",
             "cmd": "",
             "hint": ("用**小号**扫窗口上的二维码（别的 Chrome 窗口登录不算）；"
                      "扫完登录态会持久化到 user-data-dir，以后免扫")},
            {"n": 2, "title": "扫完无需任何操作",
             "cmd": "",
             "hint": "平台每 2 秒自动检测登录态，检测到就自动继续，不用点按钮、不用敲命令"},
        ]
    elif code == "browser_down" and "普通 Chrome" in out["text"]:
        out["steps"] = [
            {"n": 1, "title": "关掉占用 9222 的普通 Chrome 窗口",
             "cmd": "",
             "hint": "该窗口不是调试实例，平台不会替你结束它（会丢未保存内容）；关掉后重试点按钮即可"},
        ]
    elif code in ("browser_launch_timeout", "browser_launch_failed"):
        out["steps"] = [
            {"n": 1, "title": "稍等后重试",
             "cmd": "",
             "hint": "平台已拉起浏览器进程，可能只是启动慢；再次点「启动 N3 采集」会复用该进程"},
        ]
    elif code == "browser_no_chrome":
        out["steps"] = [
            {"n": 1, "title": "安装 Chrome",
             "cmd": "",
             "hint": "调试浏览器需要本机安装 Chrome；装好后重试即可"},
        ]
    return out


def _script_cmd_line() -> str:
    """排查用的探测命令（仅供日志/排障，正常流程不需要用户执行）。"""
    return "python scripts/lib/start_debug_browser.py --check"
