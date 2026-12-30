"""样片执行适配器 · P2（ComfyUI 提交 / 轮询 / 回收 / prompt_id 对账）。

**为什么单独一个模块**：R 链的 R5「本地样片」要把 ExecutionPlan（冻结的
不可变执行事实）翻译成 ComfyUI 的**真实**调用，并在崩溃窗口里**不重复出片**。

**四条硬纪律**（由代码保证，不靠人记）：

1. **提交前落幂等键**：调用外部**之前**先把 `request_key`（幂等键）+
   `payload_hash`（对账依据）写进 `ExecutionAttempt`（`remake_runner.begin_submit`）。
   没落库就不许发出去 —— 否则「外部已创建、本地无痕」无法收敛。
2. **prompt_id 由本方生成**：ComfyUI 0.45 的 `/prompt` **接受客户端自带
   `prompt_id`**（必须是规范 UUID 小写连字符形式；实测见
   `_tools/p2/probe_history_shape.py`）。本方生成 prompt_id 并**先落库**，
   于是「提交成功但本地没记 ID」的窗口从根上消失。
   万一还是丢了（库写失败 / 人工改库），仍可按 `request_key` 反查（见
   `reconcile_by_request_key`）：ComfyUI 的 `/history` 条目里
   `entry['prompt'][3]['client_id']` 就是提交时的 client_id，**实测可反查**。
3. **绝不自动重发**：反查不到 → `RECONCILE_REQUIRED`（终态），等人对账。
   「重发」意味着重复出片（GPU 时间）与重复计费，本平台不允许自动做。
4. **串行**：本机单 GPU（2080 Ti 11GB），单元**必须**串行执行。
   `gpu_holder()` 是唯一占用口径；排队位置与预计等待写进 `attempt.heal`，
   让人看得见「为什么还没开始」。

**产物口径**：ComfyUI 自己的 output 目录**不算受管产物**。回收时复制到
Run 级受管目录 `out/runs/run-<id>/samples/`，再登记**全文件 SHA256**
（`asset_registry.file_sha256`），产物登记的是「拷贝结果」的字节。

**依赖纪律**：只用标准库（urllib / json / hashlib / subprocess）+ Django ORM。
图像/音频重活一律走 ffmpeg/ffprobe 子进程或 rea-video 独立 venv 桥。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from django.conf import settings

# ------------------------------------------------------------------ 常量

#: ComfyUI 端点（环境变量 > settings > 默认）
SERVER_ENV = "COMFYUI_SERVER"
DEFAULT_SERVER = "http://127.0.0.1:8188"

#: 受管产物目录名（挂在 Run 目录下）
SAMPLES_DIRNAME = "samples"

#: 队列轮询间隔（秒）
POLL_INTERVAL_S = 5.0

#: 排队/等待的上限（秒）—— 超过即判超时（不是故障，是没排上）
DEFAULT_QUEUE_TIMEOUT_S = 3600.0

#: 单次 HTTP 超时
HTTP_TIMEOUT_S = 30.0
SUBMIT_TIMEOUT_S = 180.0

#: ETA 模型（**可被实测校准**）：
#: staging（21.6GB DiT + 15GB 文本编码器上显存）≈ 420s；
#: SEC_PER_FRAME_S 是「每步每帧」耗时（实测口径：4 步 Turbo、192 帧单元约 150s/步
#: → 150/192 ≈ 0.78 s/帧/步）。
ETA_STAGING_S = 420.0
ETA_SEC_PER_FRAME_S = 0.78
ETA_STEPS_DEFAULT = 4

#: 已知日志证据（历史实测口径，见 constraints.yaml 的验证清单）
LOG_EVIDENCE_LORA = "208 patches attached"
LOG_EVIDENCE_STEPS_RE = re.compile(r"\b0/(\d+)\b")

#: ComfyUI 产物在磁盘上的根目录（可用 COMFYUI_OUTPUT_DIR 覆盖）
OUTPUT_DIR_ENV = "COMFYUI_OUTPUT_DIR"

#: 常驻 worker 的心跳目录（相对工作区根）——用来判断「worker 在不在」
WORKER_DIR_REL = Path("out") / "p2" / "workers"
#: worker 心跳的「存活」上限（秒）：超过这个时间没心跳就当离线
WORKER_STALE_S = 90.0


class ComfyUIError(Exception):
    """ComfyUI 侧不可用 —— fail-closed，带原因码。"""

    def __init__(self, code: str, detail: str = "", extra: dict | None = None):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail
        self.extra = extra or {}


# ------------------------------------------------------------------ HTTP


def server_url(server: str | None = None) -> str:
    """ComfyUI 端点。优先级：显式参数 > 环境变量 > settings > 默认。"""
    if server:
        return server.rstrip("/")
    env = (os.environ.get(SERVER_ENV) or "").strip()
    if env:
        return env.rstrip("/")
    ep = getattr(settings, "COMFYUI_ENDPOINT", "") if settings.configured else ""
    return (ep or DEFAULT_SERVER).rstrip("/")


def _get(server: str, path: str, timeout: float = HTTP_TIMEOUT_S):
    url = server.rstrip("/") + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise ComfyUIError("http_%d" % exc.code, "%s → HTTP %d" % (path, exc.code))
    except Exception as exc:  # noqa: BLE001
        raise ComfyUIError("comfyui_unreachable", "%s → %s" % (path, type(exc).__name__))
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def _post(server: str, path: str, body: dict, timeout: float = HTTP_TIMEOUT_S):
    url = server.rstrip("/") + path
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            return False, json.loads(detail)
        except ValueError:
            return False, {"raw": detail[:800]}
    except Exception as exc:  # noqa: BLE001
        raise ComfyUIError("comfyui_unreachable", "%s → %s" % (path, type(exc).__name__))
    try:
        return True, json.loads(raw)
    except ValueError:
        return True, {"raw": raw[:800]}


# ------------------------------------------------------------------ 探针


def health(server: str | None = None) -> dict:
    """服务可达性 + 设备事实。不可达即抛 ComfyUIError（fail-closed）。"""
    srv = server_url(server)
    data = _get(srv, "/system_stats")
    if not isinstance(data, dict):
        raise ComfyUIError("comfyui_bad_stats", "/system_stats 返回的不是对象")
    devices = data.get("devices") or []
    dev = devices[0] if devices else {}
    return {
        "server": srv,
        "version": (data.get("system") or {}).get("comfyui_version") or "",
        "device": dev.get("name") or "",
        "vram_total": dev.get("vram_total"),
        "vram_free": dev.get("vram_free"),
        "ram_free": (data.get("system") or {}).get("ram_free"),
    }


def queue_state(server: str | None = None) -> dict:
    """ComfyUI 队列快照（running / pending 的条数与 prompt_id）。"""
    srv = server_url(server)
    data = _get(srv, "/queue")
    running = data.get("queue_running") or []
    pending = data.get("queue_pending") or []

    def _ids(rows: list) -> list:
        out = []
        for row in rows:
            if isinstance(row, (list, tuple)) and len(row) > 1:
                out.append(str(row[1]))
        return out

    return {"running": _ids(running), "pending": _ids(pending),
            "running_count": len(running), "pending_count": len(pending)}


def server_log(server: str | None = None) -> str:
    """ComfyUI 服务端日志文本。

    优先 `/internal/logs`（ComfyUI 0.45 的进程内日志出口，实测可用）；
    取不到时回落到便携版的 `logs/comfyui.err.log`。
    """
    srv = server_url(server)
    try:
        data = _get(srv, "/internal/logs")
        if isinstance(data, str):
            return data
        if isinstance(data, list):
            return "\n".join(str(x) for x in data)
    except ComfyUIError:
        pass
    for rel in (Path("logs") / "comfyui.err.log", Path("logs") / "comfyui.out.log"):
        p = comfy_root() / rel
        try:
            if p.is_file():
                return p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return ""


def object_info(server: str | None = None, cls: str | None = None) -> dict:
    """`/object_info` —— 节点输入规格的**唯一真相源**（合法值从这里取）。"""
    srv = server_url(server)
    path = "/object_info" if not cls else "/object_info/%s" % cls
    data = _get(srv, path)
    if not isinstance(data, dict):
        raise ComfyUIError("comfyui_bad_object_info", path)
    return data


def comfy_root() -> Path:
    """ComfyUI 便携版根目录（由 input 目录反推：<root>/input）。"""
    env = os.environ.get("COMFYUI_ROOT")
    if env:
        return Path(env)
    from . import asset_registry
    inp = asset_registry.comfyui_input_dir()
    return Path(inp).parent


def comfyui_output_dir() -> Path:
    """ComfyUI 的 output 目录（产物落这里，但**不算受管产物**）。"""
    env = os.environ.get(OUTPUT_DIR_ENV)
    if env:
        return Path(env)
    return comfy_root() / "output"


def comfyui_userdata_dir() -> Path:
    """ComfyUI 的 userdata 根目录（`user/`）。"""
    return comfy_root() / "user"


def comfyui_workflows_dir() -> Path:
    """ComfyUI 的**用户工作流目录**（画布里「打开」的工作流从这里读）。

    ComfyUI 的 `/api/userdata?dir=workflows` 直接映射到 `user/<profile>/workflows/`。
    把平台生成的 workflow JSON 发布到这里，用户就能在 ComfyUI 画布里
    **打开并编辑**（而不是只能下载 JSON 看）。
    """
    base = comfyui_userdata_dir()
    profile = "default"
    try:
        d = base / profile / "workflows"
        if not d.is_dir():
            # 没有 default profile 时退回第一个子目录
            subs = [p for p in base.iterdir() if p.is_dir()] if base.is_dir() else []
            if subs:
                d = subs[0] / "workflows"
    except OSError:
        d = base / profile / "workflows"
    return d


def publish_workflow_to_canvas(unit_id: str, workflow: dict,
                               prefix: str = "R链复刻") -> dict:
    """把 workflow JSON **发布到 ComfyUI 画布**（可打开、可编辑）。

    返回 `{"published": bool, "path": str, "filename": str, "detail": str}`。
    - 目录不存在则创建；
    - 失败**不抛异常**（发布是便利功能，不是执行前置）——返回 published=False + 原因；
    - 文件名带前缀与单元号，便于在 ComfyUI 的工作流列表里辨认。
    """
    try:
        d = comfyui_workflows_dir()
        d.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^0-9A-Za-z_.-]+", "_", str(unit_id or "unit"))
        fname = "%s_%s.json" % (prefix, safe)
        p = d / fname
        p.write_text(json.dumps(workflow, ensure_ascii=False, indent=1),
                     encoding="utf-8")
        return {"published": True, "path": str(p), "filename": fname,
                "detail": "已发布到 ComfyUI 工作流目录，可在画布中打开并编辑"}
    except Exception as exc:  # noqa: BLE001 —— 发布失败不阻断执行
        return {"published": False, "path": "", "filename": "",
                "detail": "发布到 ComfyUI 画布失败：%s: %s" % (type(exc).__name__, exc)}


# ------------------------------------------------------------------ 图 → API


#: 明确的 widget 类型名（其余的 socket 类型都是「连线型」输入）
WIDGET_TYPES = frozenset({"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO",
                           "COMFY_DYNAMICCOMBO_V3"})


def _is_widget_spec(spec) -> bool:
    """判断一条服务端输入规格是不是「widget（可写值）」。

    规格形态（ComfyUI 的事实）：
      · `["MODEL"]` / `["CLIP", {}]` → 连线型（socket）
      · `["INT", {...}]` / `["COMBO", {...}]` → widget
      · `[["a.png", "b.png"], {...}]` → widget（COMBO，选项在 spec[0]）
      · `[["a.png", "b.png"]]` → widget（COMBO，只有选项列表）
      · `["COMFY_AUTOGROW_V3", {...}]` → 连线型（动态组，值是 dict of links）
      · `["COMFY_DYNAMICCOMBO_V3", {...}]` → widget（动态下拉）
    """
    if not isinstance(spec, list) or not spec:
        return False
    head = spec[0]
    if isinstance(head, str):
        return head in WIDGET_TYPES
    if isinstance(head, list):
        return True          # 选项列表 → COMBO 风格 widget
    return False


def _widget_param_names(info: dict) -> list:
    """服务端规格里的「纯 widget 参数名」（排除连线型输入）。

    口径比 P0 `graph_to_api.widget_param_names` 更严：**按类型名判定**，
    不按「spec 长度」猜。原因：`lora_name` 的规格是 `[["xxx.safetensors"]]`
    （长度 1），按长度判会把它误当成连线型而丢掉 → 后续 widget 值整体错位
    （实测踩过：`strength_model` 拿到了 lora 文件名）。
    """
    req = (info.get("input") or {}).get("required") or {}
    opt = (info.get("input") or {}).get("optional") or {}
    out = []
    for k in list(req.keys()) + list(opt.keys()):
        spec = req.get(k, opt.get(k))
        if _is_widget_spec(spec):
            out.append(k)
    return out


def _combo_options(spec) -> list:
    """COMBO 的合法取值列表。

    两种形态：
      · `["COMBO", {"options": [...]}]`
      · `[["a", "b"]]`（隐式 COMBO）或 `[["a","b"], {...}]`
      · `["COMFY_DYNAMICCOMBO_V3", {"options": [{"key": "auto", ...}, ...]}]`
    """
    if not isinstance(spec, list) or not spec:
        return []
    head = spec[0]
    if isinstance(head, list):
        return list(head)
    if not isinstance(head, str):
        return []
    if head == "COMFY_DYNAMICCOMBO_V3":
        opts = (spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}).get("options") or []
        return [o.get("key") for o in opts if isinstance(o, dict) and o.get("key")]
    opts = (spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}).get("options")
    return list(opts) if isinstance(opts, list) else []


def _spec_type(spec) -> str:
    """规格的类型名（隐式 COMBO 记作 COMBO）。"""
    if not isinstance(spec, list) or not spec:
        return ""
    head = spec[0]
    if isinstance(head, str):
        return head
    if isinstance(head, list):
        return "COMBO"
    return ""


def _coerce(value, spec, *, where: str):
    """按服务端规格转型 + 校验 COMBO 合法值（不合法即抛，绝不静默错参）。"""
    itype = _spec_type(spec)
    if itype == "INT":
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ComfyUIError("bad_widget_value", "%s：%r 不是整数" % (where, value)) from exc
    if itype == "FLOAT":
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ComfyUIError("bad_widget_value", "%s：%r 不是浮点" % (where, value)) from exc
    if itype == "BOOLEAN":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("1", "true", "yes", "on")
    if itype in ("COMBO", "COMFY_DYNAMICCOMBO_V3"):
        opts = _combo_options(spec)
        if opts and value not in opts:
            raise ComfyUIError(
                "combo_value_invalid",
                "Value not in list: %s: %s（合法值：%s）" % (where, value, "、".join(map(str, opts))))
        return value
    if itype == "STRING":
        return value if isinstance(value, str) else str(value)
    return value


def convert_graph_to_api(wf: dict, *, server: str | None = None,
                          info_cache: dict | None = None) -> dict:
    """Graph（UI 工作流）→ API prompt。

    **口径**（与 P0 `_tools/remake/graph_to_api.py` 同源，并补两条硬规则）：

    ① **widget 参数名必须精确对应**：优先按 `node.inputs[].widget.name`
       （ComfyUI 自己的约定，顺序 == `widgets_values` 顺序）；
       没有 widget 标注时才退回服务端 `/object_info` 的 widget 参数顺序。
       **绝不按位置瞎猜**——猜错会静默用错值（例如 `ref_image_size` 写成
       `1344`，服务端报 `Value not in list`）。

    ② **连线优先于 widget 字面值**：UI 工作流里一个 widget 被连上别的节点后，
       连线才是生效值，`widgets_values` 里那份是**陈旧快照**。
       本项目里 H3 节点的 `width/height/length` 正是这种情况：
       `length` 的快照值来自上一版方案（192 帧），而连线算出来才是当前
       单元的帧数（124 帧）。**这条规则不能错**，否则单元帧数被静默改写。

    ③ **服务端规格校验**：每个节点类型、每个输入名、每个 COMBO 取值都对着
       `/object_info` 核一遍；不合法即抛 `ComfyUIError`（fail-closed）。

    ④ **节点 id 必须唯一**（历史踩坑：`clip` 与 `decode` 同为 147 →
       `list index out of range`）。
    """
    srv = server_url(server)
    cache = info_cache if info_cache is not None else {}
    src_of = {l[0]: (l[1], l[2]) for l in (wf.get("links") or []) if isinstance(l, list) and len(l) >= 3}
    api: dict = {}

    seen_ids: list = []
    for n in (wf.get("nodes") or []):
        if (n.get("mode") or 0) != 0:
            continue
        nid = str(n["id"])
        if nid in seen_ids:
            raise ComfyUIError("duplicate_node_id", "节点 id 冲突：%s（%s）" % (nid, n.get("type")))
        seen_ids.append(nid)
        ctype = n.get("type") or ""
        if not ctype:
            raise ComfyUIError("node_without_type", "节点 %s 没有 type" % nid)
        if ctype not in cache:
            cache[ctype] = (object_info(srv, ctype).get(ctype) or {})
        info = cache[ctype] or {}
        req = (info.get("input") or {}).get("required") or {}
        opt = (info.get("input") or {}).get("optional") or {}
        spec_by_name = dict(req)
        spec_by_name.update(opt)
        legal = set(spec_by_name.keys())

        inputs: dict = {}

        # ① 连线型输入（link 存在即生效）
        for i in (n.get("inputs") or []):
            lid = i.get("link")
            if lid is not None and lid in src_of:
                sn, ss = src_of[lid]
                inputs[i["name"]] = [str(sn), ss]

        # ② widget 型输入：widget.name 精确对应优先
        wv = list(n.get("widgets_values") or [])
        widget_names = [((i.get("widget") or {}).get("name"))
                        for i in (n.get("inputs") or []) if (i.get("widget") or {}).get("name")]
        if widget_names:
            names = widget_names
        else:
            names = _widget_param_names(info)
        for idx, pname in enumerate(names):
            if idx >= len(wv):
                break
            val = wv[idx]
            if val is None:
                continue
            if isinstance(val, list) and val and isinstance(val[0], str):
                val = val[0]
            if not isinstance(val, (str, int, float, bool)):
                continue
            # 连线优先：已有连线就不写字面值
            if pname in inputs:
                continue
            spec = spec_by_name.get(pname)
            if spec is None:
                # 服务端不认识的输入名 → 丢弃（前端专属 widget，如 control_after_generate）
                continue
            inputs[pname] = _coerce(val, spec, where="%s.%s" % (ctype, pname))

        # ③ 合法性复核
        for pname, val in list(inputs.items()):
            if pname not in legal:
                # autogrow 组（ref_images.ref_image_0）不在顶层 legal 里 → 单独放行
                if "." in pname and pname.split(".", 1)[0] in legal:
                    continue
                raise ComfyUIError("unknown_input_name",
                                   "节点 %s（%s）的输入 %s 不在服务端规格内" % (nid, ctype, pname))
            if isinstance(val, list):
                continue
            inputs[pname] = _coerce(val, spec_by_name[pname], where="%s.%s" % (ctype, pname))

        api[nid] = {"class_type": ctype, "inputs": inputs}
    return api


def payload_hash(api: dict) -> str:
    """API 图的规范化 SHA256（对账依据）。

    规范化：键排序、无多余空白、非 ASCII 原样 —— 与 `schema_loader.canonical_hash`
    同语义，但**不排除**任何字段（图本身就是全部事实）。
    """
    def _norm(obj):
        if isinstance(obj, dict):
            return {k: _norm(obj[k]) for k in sorted(obj)}
        if isinstance(obj, list):
            return [_norm(x) for x in obj]
        return obj
    raw = json.dumps(_norm(api), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ worker 在场


def worker_heartbeat_path(worker_id: str) -> Path:
    """worker 心跳文件路径（工作区相对 → 绝对）。"""
    from . import asset_registry
    root = asset_registry.repo_root()
    return root / WORKER_DIR_REL / ("%s.json" % re.sub(r"[^A-Za-z0-9_.-]", "_", worker_id))


def write_worker_heartbeat(worker_id: str, **extra) -> Path:
    """写一次 worker 心跳（常驻 worker 每轮都写）。"""
    p = worker_heartbeat_path(worker_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {"worker_id": worker_id, "at": time.time(),
               "at_iso": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "pid": os.getpid()}
    payload.update(extra)
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return p


def clear_worker_heartbeat(worker_id: str) -> None:
    try:
        worker_heartbeat_path(worker_id).unlink()
    except OSError:
        pass


def worker_presence(max_stale_s: float = WORKER_STALE_S) -> dict:
    """「worker 在不在」的**事实**（不给猜测，只给心跳证据）。

    R5 只经由常驻 worker 执行（Lead 口径 2026-11-22），所以端点必须能
    回答「我入队了，可有人会来领」——靠心跳文件，不靠猜。
    """
    from . import asset_registry
    root = asset_registry.repo_root()
    d = root / WORKER_DIR_REL
    now = time.time()
    alive = []
    stale = []
    try:
        files = list(d.glob("*.json"))
    except OSError:
        files = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        age = now - float(data.get("at") or 0)
        row = {"worker_id": data.get("worker_id") or f.stem, "age_s": round(age, 1),
               "pid": data.get("pid"), "jobs_done": data.get("jobs_done")}
        (alive if age <= max_stale_s else stale).append(row)
    return {
        "worker_present": bool(alive),
        "workers": alive,
        "stale_workers": stale,
        "max_stale_s": max_stale_s,
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "detail": ("%d 个 worker 在跑（%s）" % (len(alive),
                                             "、".join(w["worker_id"] for w in alive))
                   if alive else "没有常驻 worker 心跳（心跳目录：%s）" % WORKER_DIR_REL),
    }


# ------------------------------------------------------------------ 提交 / 轮询


def new_prompt_id() -> str:
    """本方生成 prompt_id（ComfyUI 要求规范 UUID 小写连字符形式）。"""
    return str(uuid.uuid4())


def make_request_key(*, run_id, unit_id: str, attempt_no: int, prompt_id: str) -> str:
    """幂等键：同一次执行重试时**必须**得到同一个 key（否则反查失效）。"""
    return "run%s:%s:a%d:%s" % (run_id, unit_id, attempt_no, prompt_id)


def submit(api: dict, *, server: str | None = None, client_id: str,
           prompt_id: str | None = None, timeout: float = SUBMIT_TIMEOUT_S) -> dict:
    """提交到 ComfyUI 队列。

    `prompt_id` 客户端自带（ComfyUI 0.45 支持，须为规范 UUID）——
    这样「提交成功但本地没记 ID」的窗口从根上消失。
    """
    srv = server_url(server)
    pid = prompt_id or new_prompt_id()
    body = {"prompt": api, "client_id": client_id, "prompt_id": pid}
    ok, res = _post(srv, "/prompt", body, timeout=timeout)
    if not ok:
        detail = json.dumps(res, ensure_ascii=False)[:1200]
        raise ComfyUIError("submit_rejected", detail)
    got = res.get("prompt_id")
    if got != pid:
        raise ComfyUIError("prompt_id_mismatch",
                           "服务端返回的 prompt_id 与自带的不一致：%s ≠ %s" % (got, pid))
    return {"prompt_id": pid, "number": res.get("number"),
            "node_errors": res.get("node_errors") or {}}


def history_entry(server: str | None, prompt_id: str) -> dict | None:
    """`/history/<prompt_id>` 的单条（没有就是 None）。"""
    srv = server_url(server)
    data = _get(srv, "/history/%s" % prompt_id)
    if not isinstance(data, dict):
        return None
    return data.get(prompt_id)


def entry_status(entry: dict | None) -> dict:
    """从 history 条目里抽出执行状态事实。"""
    if not entry:
        return {"present": False, "status": "", "completed": False,
                "messages": [], "error": None}
    st = entry.get("status") or {}
    msgs = st.get("messages") or []
    err = None
    events = []
    for m in msgs:
        if isinstance(m, (list, tuple)) and len(m) >= 2:
            events.append(m[0])
            if m[0] == "execution_error":
                d = m[1] or {}
                err = {"node_id": d.get("node_id"), "type": d.get("type"),
                       "message": d.get("message"), "details": d.get("details")}
    return {
        "present": True,
        "status": st.get("status_str") or "",
        "completed": bool(st.get("completed")),
        "messages": events,
        "error": err,
        "outputs": entry.get("outputs") or {},
    }


def find_by_client_id(server: str | None, client_id: str) -> str | None:
    """**按 request_key 反查 prompt_id**（实测可行）。

    ComfyUI 的 `/history` 条目结构：
        entry['prompt'] = [number, prompt_id, graph, extra_data, outputs_to_execute]
        extra_data['client_id'] = 提交时的 client_id
    （实测见 `_tools/p2/probe_history_shape.py`。）
    """
    srv = server_url(server)
    try:
        hist = _get(srv, "/history")
    except ComfyUIError:
        return None
    if not isinstance(hist, dict):
        return None
    for pid, entry in hist.items():
        pr = (entry or {}).get("prompt")
        if isinstance(pr, (list, tuple)) and len(pr) > 3 and isinstance(pr[3], dict):
            if pr[3].get("client_id") == client_id:
                return str(pid)
    return None


def find_by_payload_hash(server: str | None, want: str) -> str | None:
    """**按 payload_hash 反查 prompt_id**（第二路，独立于 client_id）。

    对 `/history` 里每条记录的图本体重算规范化 SHA256，与本地 `payload_hash` 比对。
    """
    srv = server_url(server)
    try:
        hist = _get(srv, "/history")
    except ComfyUIError:
        return None
    if not isinstance(hist, dict):
        return None
    for pid, entry in hist.items():
        pr = (entry or {}).get("prompt")
        graph = None
        if isinstance(pr, (list, tuple)) and len(pr) > 2 and isinstance(pr[2], dict):
            graph = pr[2]
        elif isinstance(pr, dict):
            graph = pr
        if not graph:
            continue
        if payload_hash(graph) == want:
            return str(pid)
    return None


# ------------------------------------------------------------------ 串行队列


def gpu_holder():
    """当前占着 GPU 的 Attempt（全局口径——本机只有一块卡）。

    只认「已经发到外部」的三态（SUBMITTING / SUBMITTED / RUNNING）：
    这三种说明 ComfyUI 侧可能正在算，别的单元不能同时提交。

    **租约必须仍在有效期内**：跑完但没写回（或租约已过期）的旧 Attempt
    会永远留在 SUBMITTED/RUNNING 态 —— 若不看租约，它会**永久占住 GPU**，
    后面的单元全部排队等不到（实测踩过：attempt 70 停在 SUBMITTED，
    租约早已过期，却把新作业挡住了）。

    **无到期时间 = 无有效租约**（2026-12-09 补）：`release_lease()` 在等待人工
    期间会清空 `lease_expires_at`（租约已释放），此时该 Attempt 若仍停在
    RUNNING/SUBMITTED 态，**不得**继续占用单卡串行队列 —— 实测踩过：attempt 212
    （run 217 的 R5）释放租约后留在 RUNNING 态，`lease_expires_at=None`，
    于是它**永久挡住**后续所有出片（外层一直等 GPU 空闲，ComfyUI 侧却空闲）。
    判定口径与 `remake_runner._lease_valid` 一致：**没有有效租约就不算占用**。
    """
    from django.utils import timezone
    from .models import ExecutionAttempt
    now = timezone.now()
    qs = ExecutionAttempt.objects.filter(
        state__in=[ExecutionAttempt.State.SUBMITTING,
                   ExecutionAttempt.State.SUBMITTED,
                   ExecutionAttempt.State.RUNNING]).order_by("id")
    for att in qs:
        if not att.lease_owner:
            continue
        if att.lease_expires_at is None:
            continue          # 租约已释放/从未持有 ⇒ 不算占用（不删记录，只是不挡队列）
        if att.lease_expires_at <= now:
            continue          # 租约已过期 → 不算占用（但要留痕，见 stale_holders）
        return att
    return None


def stale_holders() -> list:
    """占着「外部态」但**没有有效租约**的 Attempt（需要人工/恢复流程收口）。

    含两种：租约**已过期**，以及租约**已释放**（`lease_expires_at` 为空）。
    """
    from django.utils import timezone
    from .models import ExecutionAttempt
    now = timezone.now()
    out = []
    for att in ExecutionAttempt.objects.filter(
            state__in=[ExecutionAttempt.State.SUBMITTING,
                       ExecutionAttempt.State.SUBMITTED,
                       ExecutionAttempt.State.RUNNING]).order_by("id"):
        expired = bool(att.lease_expires_at and att.lease_expires_at <= now)
        released = att.lease_expires_at is None
        if expired or released:
            out.append({"attempt_id": att.id, "run_id": att.run_id,
                        "state": att.state, "job_key": att.job_key,
                        "lease_expired_at": (att.lease_expires_at.isoformat()
                                             if att.lease_expires_at else ""),
                        "lease_released": released,
                        "external_id": att.external_id})
    return out


def estimate_wait_seconds(unit: dict, *, steps: int = ETA_STEPS_DEFAULT) -> float:
    """单元预计耗时（秒）——ETA 模型，**可被实测校准**。"""
    frames = int(unit.get("frames") or 0)
    if frames <= 0:
        frames = int(round(float(unit.get("actual_duration_s") or 0.0) * 24))
    return ETA_STAGING_S + steps * frames * ETA_SEC_PER_FRAME_S


def queue_snapshot(unit_ids: list | None = None) -> dict:
    """队列快照（**排队与预计等待要可见**）。"""
    holder = gpu_holder()
    q = queue_state_safe()
    pend = [h for h in (unit_ids or [])]
    return {
        "gpu_busy": holder is not None,
        "holder_job_key": holder.job_key if holder is not None else "",
        "holder_node_key": holder.node_key if holder is not None else "",
        "holder_unit": (holder.heal or {}).get("unit") if holder is not None else "",
        "comfy_running": q.get("running"),
        "comfy_pending": q.get("pending"),
        "comfy_pending_count": q.get("pending_count", 0),
        "waiting_units": pend,
    }


def queue_state_safe(server: str | None = None) -> dict:
    try:
        return queue_state(server)
    except ComfyUIError:
        return {"running": [], "pending": [], "running_count": 0, "pending_count": 0}


# ------------------------------------------------------------------ 租约心跳


class LeaseHeartbeat:
    """长任务期间的续租（样片单单元 10–20 分钟 > 租约 120 秒）。

    与 `remake_worker` 同口径：每 `LEASE_SECONDS/3` 秒续一次；续租失败
    （被接管 / 租约过期）即停——**旧 Attempt 不许再写回**。
    """

    def __init__(self, attempt, interval: float | None = None):
        from . import remake_runner
        self.attempt = attempt
        self.interval = interval or (remake_runner.LEASE_SECONDS / 3.0)
        self._stop = threading.Event()
        self._thread = None
        self.ok = True

    def _loop(self):
        from . import remake_runner
        while not self._stop.wait(self.interval):
            try:
                if not remake_runner.heartbeat(self.attempt):
                    self.ok = False
                    return
            except Exception:  # noqa: BLE001 —— 心跳失败不应炸掉主流程
                self.ok = False
                return

    def __enter__(self):
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        return False


# ------------------------------------------------------------------ 进度监听

class _WSClient:
    """极简 WebSocket 客户端（RFC 6455 子集，**只够读文本帧**）。

    **为什么自己写**：平台 venv 与 rea-video venv 里都没有 websocket 库
    （实测：`websockets` / `websocket-client` / `aiohttp` 全部缺失），
    而「4 步 Turbo 生效」的唯一权威证据是服务端的 progress 消息
    （`{"value": 0, "max": 4}`）——console 的 tqdm 进度条**不在** `/internal/logs`
    里（那里只有 logging 记录）。
    """

    def __init__(self, url: str, timeout: float = 10.0):
        import base64
        import socket
        import struct
        from urllib.parse import urlparse
        u = urlparse(url)
        host = u.hostname or "127.0.0.1"
        port = u.port or (443 if u.scheme == "wss" else 80)
        path = u.path or "/"
        if u.query:
            path += "?" + u.query
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            "GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n" % (path, host, port, key)
        )
        self._sock.sendall(handshake.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ComfyUIError("ws_handshake_failed", "服务端在握手期间关闭连接")
            buf += chunk
        head = buf.split(b"\r\n\r\n", 1)[0].decode("latin-1")
        if "101" not in head.split("\r\n")[0]:
            raise ComfyUIError("ws_handshake_failed", head.split("\r\n")[0])
        self._buf = buf.split(b"\r\n\r\n", 1)[1]
        self._struct = struct

    def recv_text(self, timeout: float = 5.0) -> str | None:
        """读一条文本消息（None = 超时/关闭）。"""
        self._sock.settimeout(timeout)
        while True:
            frame = self._read_frame()
            if frame is None:
                return None
            opcode, payload = frame
            if opcode == 0x8:      # close
                return None
            if opcode in (0x1, 0x2):  # text / binary
                try:
                    return payload.decode("utf-8")
                except UnicodeDecodeError:
                    return ""

    def _read_frame(self):
        def _need(n):
            while len(self._buf) < n:
                chunk = self._sock.recv(65536)
                if not chunk:
                    raise ComfyUIError("ws_closed", "连接已关闭")
                self._buf += chunk

        _need(2)
        b0, b1 = self._buf[0], self._buf[1]
        opcode = b0 & 0x0F
        masked = bool(b1 & 0x80)
        length = b1 & 0x7F
        offset = 2
        if length == 126:
            _need(4)
            length = self._struct.unpack(">H", self._buf[2:4])[0]
            offset = 4
        elif length == 127:
            _need(10)
            length = self._struct.unpack(">Q", self._buf[2:10])[0]
            offset = 10
        mask = b""
        if masked:
            _need(offset + 4)
            mask = self._buf[offset:offset + 4]
            offset += 4
        _need(offset + length)
        payload = bytearray(self._buf[offset:offset + length])
        self._buf = self._buf[offset + length:]
        if masked:
            for i in range(len(payload)):
                payload[i] ^= mask[i % 4]
        return opcode, bytes(payload)

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass


class ProgressWatcher:
    """监听 ComfyUI 的执行进度（**4 步 Turbo 的权威证据**）。

    证据形如 `{"value": 0, "max": 4}` —— `max` 就是工作流里的步数。
    """

    def __init__(self, server: str | None = None, client_id: str = ""):
        self.server = server_url(server)
        self.client_id = client_id
        self.events: list = []
        self.progress: list = []
        self.error = ""
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if not self.client_id:
            return self
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def _loop(self):
        url = self.server.replace("http://", "ws://").replace("https://", "wss://")
        url = "%s/ws?clientId=%s" % (url, self.client_id)
        try:
            ws = _WSClient(url)
        except Exception as exc:  # noqa: BLE001
            self.error = "ws_connect_failed: %s" % type(exc).__name__
            return
        try:
            while not self._stop.is_set():
                msg = ws.recv_text(timeout=5.0)
                if msg is None:
                    if self._stop.is_set():
                        break
                    continue
                try:
                    data = json.loads(msg)
                except ValueError:
                    continue
                self.events.append({"type": data.get("type"),
                                    "data": data.get("data")})
                if data.get("type") == "progress":
                    d = data.get("data") or {}
                    self.progress.append({"value": d.get("value"), "max": d.get("max"),
                                          "node": d.get("node")})
                elif data.get("type") == "progress_state":
                    # ComfyUI 0.45 的进度消息是 `progress_state`：data.nodes[<id>]
                    # 里带 {value, max, state}（实测：0.45 不再发老的 `progress`）
                    nodes = (data.get("data") or {}).get("nodes") or {}
                    for nid, st in nodes.items():
                        if not isinstance(st, dict):
                            continue
                        self.progress.append({"value": st.get("value"), "max": st.get("max"),
                                              "node": nid, "state": st.get("state")})
        except Exception as exc:  # noqa: BLE001
            self.error = "ws_read_failed: %s" % type(exc).__name__
        finally:
            ws.close()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=6)

    def evidence(self) -> dict:
        """进度证据（可交给质检模块判定「4 步生效」）。"""
        maxes = sorted({p["max"] for p in self.progress if p.get("max")})
        first = None
        for p in self.progress:
            if p.get("value") == 0 and p.get("max"):
                first = "0/%s" % p["max"]
                break
        return {
            "client_id": self.client_id,
            "progress_messages": len(self.progress),
            "max_steps_seen": maxes,
            "first_progress_marker": first,
            "events": [e["type"] for e in self.events if e.get("type")],
            "event_types": sorted({e["type"] for e in self.events if e.get("type")}),
            "error": self.error,
        }


def begin_submit_with_prompt_id(attempt, *, request_key: str, payload_hash: str,
                                prompt_id: str) -> bool:
    """提交外部**之前**，把 `request_key` + `payload_hash` + `prompt_id` **一次落库**。

    `remake_runner.begin_submit` 只落前两个字段。ComfyUI 0.45 支持客户端自带
    `prompt_id`（实测，见 `_tools/p2/probe_history_shape.py`），所以**连 prompt_id
    一起落**：万一提交后本地崩溃，光凭 `prompt_id` 就能直接查回
    （`/history/<prompt_id>`），不必再走反查。

    走 `remake_runner.transition_attempt`（`begin_submit` 的底座）：一次写齐三个
    字段，**仍然经过租约 + fencing 校验**（不是散写 `.save()`）。
    """
    from . import remake_runner
    from .models import ExecutionAttempt
    return remake_runner.transition_attempt(
        attempt, ExecutionAttempt.State.SUBMITTING,
        request_key=request_key, payload_hash=payload_hash, external_id=prompt_id)


# ------------------------------------------------------------------ 产物回收


def entry_files(entry: dict | None) -> list:
    """history 条目里落盘的产物文件（{filename, subfolder, type}）。

    **实测口径（ComfyUI 0.45）**：产物描述可能出现在两种地方——
      ① 节点的 `files` 列表（SaveText 等）；
      ② **媒体类型列表本身**（SaveVideo 把视频放在 `images` 列表里，
         元素就是 `{filename, subfolder, type, metadata, id}`），
         **没有** `files` 键。
    只认 `files` 会漏掉视频（实测漏过一次：执行成功但回收 0 个文件）。
    """
    out = []
    if not entry:
        return out
    seen = set()
    for node_id, node_out in (entry.get("outputs") or {}).items():
        if not isinstance(node_out, dict):
            continue
        buckets = []
        if isinstance(node_out.get("files"), list):
            buckets.append(node_out.get("files"))
        for media, items in node_out.items():
            if media in ("files", "animated"):
                continue
            if isinstance(items, list):
                buckets.append(items)
        for bucket in buckets:
            for f in bucket:
                if not isinstance(f, dict):
                    continue
                name = f.get("filename")
                if not name:
                    continue
                key = (str(node_id), name, f.get("subfolder") or "")
                if key in seen:
                    continue
                seen.add(key)
                out.append({"node_id": str(node_id), "filename": name,
                            "subfolder": f.get("subfolder") or "",
                            "type": f.get("type") or "output",
                            "media": f.get("metadata") or {}})
    return out


def resolve_output_file(filename: str, subfolder: str = "") -> Path:
    """把 ComfyUI 的产物名解析成磁盘绝对路径。"""
    root = comfyui_output_dir()
    p = Path(filename)
    if p.is_absolute():
        return p
    if subfolder:
        return root / subfolder / p
    return root / p


def collect_outputs(entry: dict | None, dest_dir: Path) -> list:
    """把产物复制到**受管目录**并登记全文件哈希。

    ComfyUI 自己的 output 目录**不算受管产物**（它会被下一次出片覆盖、
    也会被手工清理）。复制到 Run 级受管目录后才登记。
    """
    import shutil
    from . import asset_registry
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for f in entry_files(entry):
        src = resolve_output_file(f["filename"], f.get("subfolder") or "")
        if not src.is_file():
            out.append({**f, "status": "missing_in_comfyui_output", "path": "",
                        "sha256": "", "bytes": 0})
            continue
        dst = dest_dir / Path(f["filename"]).name
        shutil.copy2(src, dst)
        out.append({
            "node_id": f["node_id"], "filename": f["filename"], "subfolder": f.get("subfolder") or "",
            "type": f.get("type") or "output", "status": "collected",
            "source_path": str(src), "path": str(dst),
            "sha256": asset_registry.file_sha256(dst), "bytes": dst.stat().st_size,
        })
    return out


# ------------------------------------------------------------------ 顶层编排


def run_unit(*, attempt, unit: dict, api: dict, run_dir: Path, server: str | None = None,
             poll_interval: float = POLL_INTERVAL_S, queue_timeout: float = DEFAULT_QUEUE_TIMEOUT_S,
             heartbeat: bool = True, on_progress=None) -> dict:
    """跑一个生成单元：落幂等键 → 提交 → 轮询 → 回收。

    返回结构化结果（不抛异常除非无法继续）；**异常路径一律留痕**，
    「外部可能已创建」的情形进 `RECONCILE_REQUIRED`，绝不自动重发。
    """
    from . import remake_runner
    from .models import ExecutionAttempt

    srv = server_url(server)
    unit_id = unit.get("id") or "?"
    prompt_id = new_prompt_id()
    request_key = make_request_key(run_id=attempt.run_id, unit_id=unit_id,
                                   attempt_no=int(attempt.attempt_no or 1), prompt_id=prompt_id)
    phash = payload_hash(api)

    # ① 提交前落幂等键 + 对账依据 + prompt_id（**没落库就不许发出去**）
    if not begin_submit_with_prompt_id(attempt, request_key=request_key,
                                       payload_hash=phash, prompt_id=prompt_id):
        return {"ok": False, "stage": "begin_submit",
                "error": "begin_submit 失败（租约/fencing 不满足）", "unit": unit_id}

    ctx = {"attempt": attempt, "unit": unit_id, "prompt_id": prompt_id,
           "request_key": request_key, "payload_hash": phash, "server": srv}

    def _progress(stage: str, **kw):
        ctx.update(kw)
        if on_progress:
            try:
                on_progress(stage, dict(ctx))
            except Exception:  # noqa: BLE001
                pass

    # ② 串行：等 GPU 空闲（单卡不允许并发占显存）
    holder = gpu_holder()
    if holder is not None and holder.pk != attempt.pk:
        deadline = time.time() + queue_timeout
        _progress("queued", waiting_for=holder.job_key,
                  eta_seconds=round(estimate_wait_seconds(unit), 1))
        while time.time() < deadline:
            holder = gpu_holder()
            if holder is None or holder.pk == attempt.pk:
                break
            time.sleep(poll_interval)
        else:
            _mark(attempt, "gpu_busy_timeout",
                  "等待 GPU 空闲超时（占用者 %s）" % holder.job_key)
            return {"ok": False, "stage": "queue", "error": "gpu_busy_timeout", "unit": unit_id}

    # ③ 提交（同时开进度监听 —— 「4 步 Turbo 生效」的权威证据）
    watcher = ProgressWatcher(server=srv, client_id=request_key).start()
    try:
        res = submit(api, server=srv, client_id=request_key, prompt_id=prompt_id)
    except ComfyUIError as exc:
        watcher.stop()
        _mark(attempt, exc.code, exc.detail)
        return {"ok": False, "stage": "submit", "error": exc.code, "detail": exc.detail,
                "unit": unit_id}
    if not remake_runner.record_external_id(attempt, prompt_id):
        watcher.stop()
        _mark(attempt, "record_external_id_failed",
              "服务端已受理（prompt_id=%s）但本地未能记下 ID → 待对账，绝不自动重发" % prompt_id)
        return {"ok": False, "stage": "record_external_id", "error": "record_external_id_failed",
                "prompt_id": prompt_id, "unit": unit_id}
    _progress("submitted", prompt_id=prompt_id)

    # ④ 轮询
    entry = None
    deadline = time.time() + queue_timeout
    hb = LeaseHeartbeat(attempt) if heartbeat else None
    if hb is not None:
        hb.__enter__()
    try:
        while time.time() < deadline:
            entry = history_entry(srv, prompt_id)
            st = entry_status(entry)
            _progress("running", status=st.get("status"), completed=st.get("completed"))
            if st.get("completed"):
                break
            if st.get("error"):
                _mark(attempt, "comfyui_execution_error", json.dumps(st.get("error"),
                                                                    ensure_ascii=False)[:400])
                return {"ok": False, "stage": "execute", "error": "comfyui_execution_error",
                        "prompt_id": prompt_id, "unit": unit_id,
                        "detail": st.get("error")}
            time.sleep(poll_interval)
        else:
            _mark(attempt, "poll_timeout", "轮询超时（%s 秒内未完成）" % queue_timeout)
            return {"ok": False, "stage": "poll", "error": "poll_timeout",
                    "prompt_id": prompt_id, "unit": unit_id}
    finally:
        if hb is not None:
            hb.__exit__(None, None, None)

    st = entry_status(entry)
    progress_evidence = watcher.evidence()
    watcher.stop()
    if st.get("status") != "success":
        _mark(attempt, "comfyui_not_success", "history status=%s" % st.get("status"))
        return {"ok": False, "stage": "execute", "error": "comfyui_not_success",
                "prompt_id": prompt_id, "unit": unit_id, "detail": st,
                "progress": progress_evidence}

    # ⑤ 回收（复制到受管目录 + 全文件哈希）
    files = collect_outputs(entry, Path(run_dir) / SAMPLES_DIRNAME)
    if not any(f.get("status") == "collected" for f in files):
        _mark(attempt, "no_output_collected", "执行成功但没有可回收的产物文件")
        return {"ok": False, "stage": "collect", "error": "no_output_collected",
                "prompt_id": prompt_id, "unit": unit_id, "files": files,
                "progress": progress_evidence}

    return {"ok": True, "stage": "done", "unit": unit_id, "prompt_id": prompt_id,
            "request_key": request_key, "payload_hash": phash, "files": files,
            "status": st, "progress": progress_evidence}


def _mark(attempt, code: str, detail: str) -> None:
    """失败留痕（**不自动重发**）。"""
    from . import remake_runner
    from .models import ExecutionAttempt
    try:
        remake_runner.mark_failed(attempt, error="%s: %s" % (code, detail)[:480])
    except Exception:  # noqa: BLE001
        try:
            attempt.error = ("%s: %s" % (code, detail))[:480]
            attempt.save(update_fields=["error", "updated_at"])
        except Exception:  # noqa: BLE001
            pass


def reconcile_by_request_key(attempt, *, server: str | None = None) -> dict:
    """**崩溃窗口对账**：本地丢了 prompt_id，按 request_key 反查。

    两路独立反查：
      ① `client_id`（= request_key）—— ComfyUI `/history` 的 `extra_data.client_id`
      ② `payload_hash` —— 对 `/history` 里的图本体重算规范化 SHA256

    查到 → 记回 `external_id`（**不重发**）；查不到 → `RECONCILE_REQUIRED`（终态）。
    """
    from . import remake_runner
    from .models import ExecutionAttempt
    srv = server_url(server)
    rkey = attempt.request_key or ""
    phash = attempt.payload_hash or ""
    found = None
    route = ""
    if rkey:
        found = find_by_client_id(srv, rkey)
        route = "client_id"
    if not found and phash:
        found = find_by_payload_hash(srv, phash)
        route = "payload_hash"
    if not found:
        remake_runner.mark_reconcile_required(
            attempt, "按 request_key（%s）反查 ComfyUI history 未命中 → 外部可能已创建、"
                     "本地未记 ID；绝不自动重发" % (rkey[:24] or "?"))
        return {"reconciled": False, "reason": "not_found", "server": srv}
    if attempt.external_id != found:
        attempt.external_id = found
        attempt.save(update_fields=["external_id", "updated_at"])
    return {"reconciled": True, "prompt_id": found, "route": route, "server": srv}


# ------------------------------------------------------------------ 视图


def attempt_view(attempt) -> dict:
    """Attempt 的样片视图（排队/等待/证据可见）。"""
    heal = attempt.heal or {}
    return {
        "attempt_id": attempt.id,
        "job_key": attempt.job_key,
        "node_key": attempt.node_key,
        "state": attempt.state,
        "unit": heal.get("unit") or "",
        "request_key": attempt.request_key,
        "payload_hash": attempt.payload_hash,
        "external_id": attempt.external_id,
        "queue": heal.get("queue") or {},
        "stage": heal.get("stage") or "",
        "error": attempt.error,
    }
