# -*- coding: utf-8 -*-
"""验收：R4 画布「生成视频」逐单元深链（真实 URL → ComfyUI 画布真的载入该单元工作流）。

流程（一次跑完，贴真实输出）：
  1. 用 Django 的真实视图跑一遍 `GET /api/runs/{id}/remake/canvas`，
     拿到平台**实际下发**的 `canvas_deep_url`（并由平台把单元工作流副本写进
     ComfyUI 用户工作流目录的专属文件夹）；
  2. 用 Playwright 逐个打开这些 URL，断言画布里出现该单元工作流的节点
     （`MiniMaxH3ReferenceToVideo` / 节点标题 `H3 Ref2VA · G<n>` / 输出子目录
     `video/remake_g<n>`）。

纪律：不改 ComfyUI 的工作流 JSON 内容、不出片、不占 GPU。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PLATFORM_DIR = Path(__file__).resolve().parents[3]   # platform/
sys.path.insert(0, str(PLATFORM_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

import django  # noqa: E402

django.setup()

from django.test import Client  # noqa: E402

from core.models import Artifact, Run  # noqa: E402


def pick_run():
    """挑一个 workflow 产物**真的有节点**、且磁盘上文件齐全的 R 链 Run。

    为什么要挑「有节点」的：有些 Run 的 workflow 产物是空壳（`{"nodes": []}`），
    拿它做深链证据只会证明「打开了一个空画布」。
    """
    from django.conf import settings

    root = Path(settings.WORKSPACE_ROOT)
    best = None
    best_key = (0, 0)
    runs = Run.objects.filter(pipeline_key="remake.h3.local_to_api.v1").order_by("id")
    for run in runs:
        arts = list(Artifact.objects.filter(run=run, type="workflow").order_by("id"))
        if not arts:
            continue
        real = 0
        for art in arts:
            p = root / art.path
            if not p.is_file():
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if isinstance(data.get("nodes"), list) and data["nodes"]:
                real += 1
        # 先看「有几个单元有真图」，再看 Run 序号小的（更早、更接近原始产物）。
        key = (real, -run.id)
        if real > 0 and key > best_key:
            best, best_key = run, key
    return best


def main() -> int:
    from playwright.sync_api import sync_playwright

    run = pick_run()
    if run is None:
        print("NO_RUN_WITH_WORKFLOWS")
        return 2
    print("RUN_ID=%d" % run.id)

    client = Client(HTTP_HOST="127.0.0.1")
    response = client.get("/api/runs/%d/remake/canvas" % run.id)
    if response.status_code != 200:
        print("CANVAS_HTTP_%d" % response.status_code)
        return 3
    data = response.json()
    rows = [r for r in data.get("workflows", []) if r.get("canvas_deep_url")]
    print("CANVAS_UNITS=%d" % len(rows))
    for row in rows:
        print("  %s  deep=%s  folder=%s  ready=%s  file=%s"
              % (row["unit"], row["canvas_deep_url"], row.get("canvas_deep_folder"),
                 row.get("canvas_deep_ready"), row.get("canvas_filename")))
    if not rows:
        print("NO_DEEP_URLS")
        return 4

    # 只对**深链就绪**（ComfyUI 目录里确实有一份有节点的工作流）的单元做载入证明；
    # 未就绪的单元平台会明确说「深链未就绪」并退回站点根，不给假链接。
    ready_rows = [r for r in rows if r.get("canvas_deep_ready")]
    print("READY_UNITS=%d  NOT_READY=%s"
          % (len(ready_rows), [r["unit"] for r in rows if not r.get("canvas_deep_ready")]))
    if len(ready_rows) < 2:
        print("NOT_ENOUGH_READY_UNITS")
        return 6

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu"])
        for row in ready_rows:
            ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
            page = ctx.new_page()
            try:
                page.goto(row["canvas_deep_url"], wait_until="domcontentloaded", timeout=60000)
                page.wait_for_function(
                    "() => !!(window.app || (window.comfyAPI && window.comfyAPI.app "
                    "&& window.comfyAPI.app.app))", timeout=60000)
                # 等画布真的出现节点（ComfyUI 首屏要拉 object_info，慢一点是正常的）
                page.wait_for_function(
                    """() => {
                        const app = window.app || (window.comfyAPI && window.comfyAPI.app
                          && window.comfyAPI.app.app);
                        const g = app && (app.graph || (app.canvas && app.canvas.graph));
                        return !!(g && g._nodes && g._nodes.length);
                    }""", timeout=90000)
                state = page.evaluate(
                    """() => {
                        const app = window.app || (window.comfyAPI && window.comfyAPI.app
                          && window.comfyAPI.app.app);
                        const g = app && (app.graph || (app.canvas && app.canvas.graph));
                        const nodes = (g && g._nodes) || [];
                        return {
                          href: window.location.href,
                          nodeCount: nodes.length,
                          nodeTitles: nodes.map(n => n.title || n.type),
                          nodeTypes: nodes.map(n => n.type),
                          outputHints: nodes.map(n => JSON.stringify(n.widgets_values || []))
                            .filter(s => /remake_g\\d+/.test(s)),
                        };
                    }""")
            finally:
                ctx.close()
            state["unit"] = row["unit"]
            state["deep_url"] = row["canvas_deep_url"]
            state["canvas_filename"] = row["canvas_filename"]
            state["has_ref2va_node"] = "MiniMaxH3ReferenceToVideo" in state["nodeTypes"]
            results.append(state)
        browser.close()

    print("---- PLAYWRIGHT EVIDENCE ----")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    ok = all(r["has_ref2va_node"] for r in results) and len(results) >= 2
    print("ACCEPTANCE=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 5


if __name__ == "__main__":
    sys.exit(main())
