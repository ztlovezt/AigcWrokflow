"""MediaCrawlerAdapter（§5.1）+ 编排分发。

半托管模式（§9.2.4-B1）：平台下发命令计划 + 探测 + 收产物，不代跑 GUI；
managed 模式仅在 CDP 探测 ok 时以子进程直跑（爬虫是 CLI，GUI 约束只针对 Chrome）。
进度：子进程 stdout 尾随 + 产物 jsonl 行数轮询（§8「进度采集」行，零侵入）。
"""
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import artifact_store, compliance
from .models import NodeTask

PROGRESS_RE = re.compile(r"(\d+)")

# Run 参数用台账口径的平台名（douyin），MediaCrawler CLI 用短标识（dy）。
# 口径不一致会两头出错：CLI 认不得 "douyin"，而产物落盘目录与台账平台名一致
# （实测：jsonl 落在 data/douyin/jsonl/；data/dy/ 只是媒体下载目录）。
MC_PLATFORM_ID = {
    "douyin": "dy", "xhs": "xhs", "xiaohongshu": "xhs", "kuaishou": "ks",
    "bilibili": "bili", "weibo": "wb", "tieba": "tieba", "zhihu": "zhihu",
}


class AdapterError(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code
        self.text = text


def _mc_python() -> str | None:
    """MediaCrawler 自带 venv 的 python（若存在）。

    R22 服务端自动采集用它而不是 `uv run`：`uv run` 首次要解析/预热依赖，
    实测前 20~30s 无任何输出（页面进度会长时间空白），且离线环境可能失败。
    mediacrawler/.venv 已装好全部依赖，直接调用更快更稳。
    找不到就回落到 `uv run`（保持与既有命令计划一致）。
    """
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python"):
        p = Path(settings.MEDIACRAWLER_DIR) / rel
        if p.exists():
            return str(p)
    return None


def _normalize_keywords(raw) -> list:
    """关键词归一：列表或字符串都收成「非空、去重、保序」的列表。

    为什么需要这一层：``params["keywords"]`` 历史上出现过三种形态——
      - 前端传列表 ``["AI短剧", "AI漫剧"]``（当前口径）；
      - 旧脚本传字符串 ``"AI短剧,AI漫剧"``；
      - 有人传空格分隔的字符串 ``"AI短剧 AI漫剧"``。
    直接把字符串喂给 ``split_batches`` 会按**字符**切片，生成
    ``--keywords "AI短,剧,A"`` 这种垃圾命令。故在此统一归一。

    纯标点（``"，，，"``）归一后为空 → 视为缺参，由调用方抛 bad_params，
    绝不静默产出空命令列表（那会让后台采集进程无事可做却一直挂着）。
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = re.split(r"[,，;；\s]+", raw)
    else:
        parts = []
        for item in raw:
            parts.extend(re.split(r"[,，;；\s]+", str(item)))
    out, seen = [], set()
    for p in parts:
        v = (p or "").strip()
        if not v or v in seen:
            continue
        seen.add(v)
        out.append(v)
    return out


def build_commands(params: dict) -> list:
    """按 ⑥ 拆批规则生成 MediaCrawler CLI 命令计划（R22：服务端自动执行）。

    M1 批 5 主用例只兑现两个变体（§9.2.7 口径①：N3-T1 + N3-T3）：
    - search（T1）：按 ⑥ 拆批，3 词/批 → ``--keywords``
    - detail（T3）：按内容 ID 列表 → ``--specified_id``（MediaCrawler 的 detail 变体
      参数不是 ``--keywords``；P0 的 T2-W1-01 单条深挖即走此参数）
    creator（T2）不在 M1 范围（§9.5.3「N3 四变体不预写」：等 P1 实测后随 T2 一起进 M2/M3）。

    R22：命令不再下发到用户终端，而是由服务端执行；解释器优先用 mediacrawler
    自带 venv（见 `_mc_python`），找不到才回落 `uv run`。
    """
    platform = MC_PLATFORM_ID.get(params.get("platform", "douyin"),
                                  params.get("platform", "dy"))
    keywords = _normalize_keywords(params.get("keywords"))
    mode = params.get("mode", "search")
    mc_dir = settings.MEDIACRAWLER_DIR
    py = _mc_python()
    runner = f'"{py}"' if py else "uv run"
    cmds = []
    if mode == "detail":
        raw = params.get("specified_ids") or params.get("query") or ""
        ids = [s.strip() for s in str(raw).split(",") if s.strip()]
        if not ids:
            raise AdapterError("bad_params",
                               "detail（T3）模式缺少内容 ID → Run 参数填 specified_ids"
                               "（如 7700063781140942080）")
        cmds.append(
            f'{runner} main.py --platform {platform} --lt qrcode --type detail '
            f'--specified_id "{",".join(ids)}" --get_comment yes --save_data_option jsonl'
        )
    else:
        if not keywords:
            raise AdapterError("bad_params",
                               "search（T1）模式缺少关键词 → Run 参数填 keywords"
                               "（如 AI短剧,AI漫剧）")
        for batch in compliance.split_batches(keywords):
            kw = ",".join(batch)
            cmds.append(
                f'{runner} main.py --platform {platform} --lt qrcode --type {mode} '
                f'--keywords "{kw}" --crawler_max_notes_count 20 '
                f'--get_comment yes --save_data_option jsonl'
            )
    return [{"cwd": str(mc_dir), "cmd": c, "jitter_after_sec": compliance.jitter_seconds()}
            for c in cmds]


def build_preflight_steps(params: dict) -> list:
    """采集任务的前置脚本步骤（N-05a 任务 2：把 start_debug_browser 带进启动流程）。

    返回的命令计划**第一条是浏览器调试脚本**，让人在跑采集命令前还能自行复核一次。

    R21 起浏览器已由平台在「启动 N3 采集」时**自动拉起并等待就绪**（WMI 启动，
    能活过会话回收），登录态失效也会自动开登录页并轮询扫码。故这里那条 `--check`
    从「必做前置」降级为**可选复核**——正常流程不需要用户执行任何命令。
    """
    script = settings.WORKSPACE_ROOT / "scripts" / "lib" / "start_debug_browser.py"
    rel = script.relative_to(settings.WORKSPACE_ROOT) if script.exists() else script
    steps = [{
        "kind": "preflight",
        "title": "（可选）复核调试浏览器与登录态",
        "cwd": str(settings.WORKSPACE_ROOT),
        "cmd": f'python "{rel}" --check',
        "hint": ("可选：平台已在启动时自动拉起调试浏览器并校验登录态，"
                 "此命令仅用于你想自己再看一眼时。采集命令可直接执行。"),
        "jitter_after_sec": 0,
    }]
    return steps


def data_dir(platform: str) -> Path:
    return settings.MEDIACRAWLER_DIR / "data" / platform / "jsonl"


def scan_new_jsonl(platform: str, since: float) -> dict:
    """扫描 data/{platform}/jsonl 下 mtime >= since 的 contents/comments 文件。"""
    d = data_dir(platform)
    found = {"contents": [], "comments": []}
    if not d.exists():
        return found
    for f in sorted(d.glob("*.jsonl")):
        if f.stat().st_mtime < since:
            continue
        name = f.name.lower()
        rel = str(f.relative_to(settings.WORKSPACE_ROOT))
        if "comment" in name:
            found["comments"].append(rel)
        elif "content" in name or "search" in name or "creator" in name or "detail" in name:
            found["contents"].append(rel)
    return found


def peek_jsonl(rel_path: str, sample: int = 5) -> tuple:
    """只读窥视 jsonl：返回 (有效行数, 前 sample 行解析结果, 坏行数)。

    **严格只读**：只打开文件读，不注册、不落库、不改任何状态。
    坏行跳过并计数而不抛异常——预览不该因为一行脏数据就整体失败
    （真正的硬校验在 ``artifact_store.register`` 收产物时才做）。

    行数口径与 ``_tail_progress`` 的进度计数器一致：**有效行**（跳过空行），
    这样页面上的「已落盘 N 条」与采集期的进度数字能对上。
    """
    p = Path(rel_path)
    if not p.is_absolute():
        p = settings.WORKSPACE_ROOT / p
    n = bad = 0
    head = []
    if not p.is_file():
        return 0, [], 0
    with p.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n += 1
            if len(head) < sample:
                try:
                    obj = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if isinstance(obj, dict):
                    head.append(obj)
    return n, head, bad


def _tail_progress(task: NodeTask, proc, out_files: list):
    """后台线程：尾随 stdout 最后一行 + 产物行数，写 progress（进度三要素）。"""
    started = time.time()
    while proc.poll() is None:
        counts = {}
        total_lines = 0
        for f in out_files:
            p = Path(f)
            if p.exists():
                n = sum(1 for _ in p.open(encoding="utf-8", errors="ignore"))
                counts[p.name] = n
                total_lines += n
        task.progress = {
            "done": total_lines,
            "total": None,  # MediaCrawler 不预知总量（P0 实测：翻页参数控不住首页量）
            "elapsed_sec": int(time.time() - started),
            "files": counts,
            "heartbeat": timezone.now().isoformat(),
        }
        task.save(update_fields=["progress", "updated_at"])
        time.sleep(5)


def run_managed(task: NodeTask, command: dict) -> dict:
    """managed 直跑（CDP 可用时的子进程执行）。同步阻塞，M1 内可接受（Q2 进 Q2 队列）。"""
    proc = subprocess.Popen(
        command["cmd"], cwd=command["cwd"], shell=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="ignore",
    )
    out_files = []
    t = threading.Thread(target=_tail_progress, args=(task, proc, out_files), daemon=True)
    t.start()
    lines = []
    for line in proc.stdout:
        lines.append(line)
        if len(lines) > 5000:
            lines = lines[-2500:]
    rc = proc.wait()
    log_tail = "".join(lines[-50:])
    return {"returncode": rc, "log_tail": log_tail}


def collect_artifacts(task: NodeTask, since_ts: float) -> dict:
    """N4 落盘注册：扫描新产物 → schema 校验 → 注册（material_class=public）。"""
    run = task.run
    platform = (run.params or {}).get("platform", "dy")
    found = scan_new_jsonl(platform, since_ts)
    registered, warns = [], []
    for kind, paths in found.items():
        for rel in paths:
            try:
                art, w = artifact_store.register(run, type=kind, path=rel, node_task=task)
                registered.append(str(art))
                warns += w
            except artifact_store.ArtifactError as e:
                warns.append(f"{rel}: {e.text}")
    return {"found": found, "registered": registered, "warns": warns}
