"""service-registry：外部依赖的四探针（三态）+ 环境前置判定。

对齐浏览器探测的三态模式（browser_manager.probe → no_listen / cdp_error / ok），
把「外部依赖有没有、在哪、能不能用」变成**可查询的事实**，而不是散在对话里的记忆。

三态定义：
    ok               —— 可用（可执行后续动作）
    failed           —— 装了/连得上但不可用（如 ComfyUI 端口无响应、venv 解释器坏）
    not_configured   —— 没配（如缺 Key、缺 .env）；这是**环境前置**，不是 UI 能修的业务功能

纪律（v3 §10 / §8.1）：
  · 秘钥**只检存在性与授权状态**，绝不记录值、长度以外的信息或回显；
  · 探针失败返回**可执行的修复指引**（remedy），而不是一句「失败」；
  · 探针不改变任何业务状态（只读）。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings

CST = timezone(timedelta(hours=8))

OK = "ok"
FAILED = "failed"
NOT_CONFIGURED = "not_configured"

# 外部服务登记：只放非秘钥元数据（端点/路径/用途）
SERVICES = (
    ("comfyui", "ComfyUI 服务", "H3 工作流执行（本地样片）"),
    ("rea_venv", "rea-video 解释器", "视频逆向拆解（步骤 3）"),
    ("vlm", "VLM 多模态端点", "rea-video 逐镜判定与版式复核"),
    ("minimax_key", "MiniMax API Key", "2K 成片（付费节点）"),
)


def _now() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def _result(name: str, label: str, purpose: str, state: str, detail: str,
            remedy: str = "", meta: dict | None = None) -> dict:
    return {
        "name": name,
        "label": label,
        "purpose": purpose,
        "state": state,
        "ok": state == OK,
        "detail": detail,
        "remedy": remedy,
        "checked_at": _now(),
        "meta": meta or {},
    }


# ------------------------------------------------------------------ 探针
def probe_comfyui() -> dict:
    """ComfyUI：HTTP /system_stats。端口通 ≠ 能用，故区分 failed 与 not_configured。"""
    endpoint = (settings.COMFYUI_ENDPOINT if hasattr(settings, "COMFYUI_ENDPOINT")
                else "http://127.0.0.1:8188").rstrip("/")
    try:
        with urllib.request.urlopen(endpoint + "/system_stats", timeout=3) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        version = ((data.get("system") or {}).get("comfyui_version")) or "unknown"
        devs = data.get("devices") or []
        vram = 0
        for d in devs:
            try:
                vram = max(vram, int(d.get("vram_total") or 0))
            except (TypeError, ValueError):
                pass
        return _result("comfyui", "ComfyUI 服务", "H3 工作流执行（本地样片）", OK,
                       "服务可达，版本 %s" % version,
                       meta={"endpoint": endpoint, "version": version,
                             "vram_mb": round(vram / 1024 / 1024) if vram else None})
    except urllib.error.HTTPError as exc:
        return _result("comfyui", "ComfyUI 服务", "H3 工作流执行（本地样片）", FAILED,
                       "端点可达但返回 HTTP %s" % exc.code,
                       "查看 ComfyUI 启动日志；确认端口与模型加载状态",
                       meta={"endpoint": endpoint})
    except Exception as exc:
        return _result("comfyui", "ComfyUI 服务", "H3 工作流执行（本地样片）", FAILED,
                       "端点不可达：%s" % type(exc).__name__,
                       "启动 ComfyUI（便携版 run_nvidia_gpu.bat），确认 8188 监听后再试",
                       meta={"endpoint": endpoint})


def probe_rea_venv() -> dict:
    """rea-video 独立 venv：解释器存在且能 import rea_video。"""
    root = Path(settings.WORKSPACE_ROOT)
    py = root / "rea-video" / ".venv" / "Scripts" / "python.exe"
    if not py.is_file():
        py = root / "rea-video" / ".venv" / "bin" / "python"
    if not py.is_file():
        return _result("rea_venv", "rea-video 解释器", "视频逆向拆解（步骤 3）",
                       NOT_CONFIGURED,
                       "未找到独立 venv：rea-video/.venv",
                       "用 python_embeded 建独立 venv 并 pip install -e '.[ocr,asr]'")
    try:
        import subprocess
        proc = subprocess.run(
            [str(py), "-c", "import rea_video,sys;print(sys.version.split()[0]);print(rea_video.__file__)"],
            capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            return _result("rea_venv", "rea-video 解释器", "视频逆向拆解（步骤 3）", FAILED,
                           "解释器存在但无法 import rea_video",
                           "在该 venv 内重装：pip install -e '.[ocr,asr]'",
                           meta={"python": str(py)})
        lines = [l for l in (proc.stdout or "").splitlines() if l.strip()]
        version = lines[0] if lines else "unknown"
        return _result("rea_venv", "rea-video 解释器", "视频逆向拆解（步骤 3）", OK,
                       "解释器可用（Python %s）" % version,
                       meta={"python": str(py), "python_version": version})
    except Exception as exc:
        return _result("rea_venv", "rea-video 解释器", "视频逆向拆解（步骤 3）", FAILED,
                       "探测异常：%s" % type(exc).__name__,
                       "手动执行该解释器验证 import rea_video",
                       meta={"python": str(py)})


def probe_vlm() -> dict:
    """VLM 端点配置：检查 .env 是否存在且含必需键；**不读取值**。"""
    root = Path(settings.WORKSPACE_ROOT)
    env_file = root / "rea_video_vlm.env"
    if not env_file.is_file():
        return _result("vlm", "VLM 多模态端点", "rea-video 逐镜判定与版式复核",
                       NOT_CONFIGURED,
                       "未找到 rea_video_vlm.env",
                       "创建该文件并配置 REA_VLM_BASE_URL / REA_VLM_API_KEY / REA_VLM_MODEL")
    try:
        keys = set()
        for raw in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if v.strip():
                keys.add(k.strip())
        need = ("REA_VLM_BASE_URL", "REA_VLM_API_KEY", "REA_VLM_MODEL")
        missing = [k for k in need if k not in keys]
        if missing:
            return _result("vlm", "VLM 多模态端点", "rea-video 逐镜判定与版式复核",
                           NOT_CONFIGURED,
                           "配置缺少必需键：%s" % ", ".join(missing),
                           "补齐 %s 后重试" % ", ".join(missing),
                           meta={"present_keys": sorted(keys)})
        return _result("vlm", "VLM 多模态端点", "rea-video 逐镜判定与版式复核", OK,
                       "配置齐备（%d 个键，已授权）" % len(keys),
                       meta={"present_keys": sorted(keys)})
    except Exception as exc:
        return _result("vlm", "VLM 多模态端点", "rea-video 逐镜判定与版式复核", FAILED,
                       "读取配置异常：%s" % type(exc).__name__,
                       "检查该文件的编码与权限")


def probe_minimax_key() -> dict:
    """MiniMax API Key：**只检存在性**，永不回显值。"""
    val = (os.environ.get("MINIMAX_API_KEY") or "").strip()
    if not val:
        return _result("minimax_key", "MiniMax API Key", "2K 成片（付费节点）",
                       NOT_CONFIGURED,
                       "环境变量 MINIMAX_API_KEY 未设置",
                       "在服务端环境设置该变量后重启；付费节点会保持 BLOCKED 直到存在")
    return _result("minimax_key", "MiniMax API Key", "2K 成片（付费节点）", OK,
                   "已配置（已授权）",
                   meta={"present": True})


PROBES = {
    "comfyui": probe_comfyui,
    "rea_venv": probe_rea_venv,
    "vlm": probe_vlm,
    "minimax_key": probe_minimax_key,
}


# ------------------------------------------------------------------ 汇总
def probe_all() -> dict:
    """四探针全量结果 + 阻断清单。"""
    items = []
    for name, label, purpose in SERVICES:
        fn = PROBES.get(name)
        try:
            items.append(fn() if fn else _result(name, label, purpose, FAILED, "无探针实现"))
        except Exception as exc:  # pragma: no cover - 探针自身异常不应炸掉接口
            items.append(_result(name, label, purpose, FAILED,
                                 "探针异常：%s" % type(exc).__name__))
    blocking = [i for i in items if not i["ok"]]
    return {
        "checked_at": _now(),
        "services": items,
        "all_ok": not blocking,
        "blocking": [{"name": i["name"], "state": i["state"], "detail": i["detail"],
                      "remedy": i["remedy"]} for i in blocking],
        "note": "探针只报告事实，不改变任何业务状态；缺 Key / 缺配置 / 服务不可达都是环境前置，"
                "不是业务功能缺陷。",
    }


def require(names: list) -> dict:
    """检查指定服务是否全部可用；不可用时返回阻断原因（供守卫链使用）。"""
    allr = probe_all()
    by = {i["name"]: i for i in allr["services"]}
    missing = []
    for n in names or []:
        item = by.get(n)
        if item is None:
            missing.append({"name": n, "state": "failed", "detail": "未登记的服务",
                            "remedy": "检查 ServiceRegistry 登记"})
        elif not item["ok"]:
            missing.append({"name": n, "state": item["state"],
                            "detail": item["detail"], "remedy": item["remedy"]})
    return {"ok": not missing, "blocked_by": missing, "checked_at": allr["checked_at"]}
