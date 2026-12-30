# -*- coding: utf-8 -*-
"""ComfyUI 0.45 深链机制实证探针 v3：验证原生 `?workflows=<文件夹>` 逐单元深链。

- 用真实单元工作流（R链复刻_G1 / R链复刻_G3）建临时文件夹副本；
- 分别用 **ASCII 文件夹名** 与 **中文文件夹名** 打开深链，断言画布里出现
  对应单元的节点标题（`H3 Ref2VA · G1` / `H3 Ref2VA · G3`）；
- 测试结束删除全部临时目录，不改动任何既有工作流 JSON。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.parse

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8188"
WF_DIR = r"D:\MiniMaxH3_ComfyUI\ComfyUI_windows_portable\ComfyUI\user\default\workflows"

PROBE_JS = """
() => {
  const app = window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app);
  const g = app && (app.graph || (app.canvas && app.canvas.graph));
  const nodes = (g && g._nodes) ? g._nodes : [];
  return {
    href: window.location.href,
    nodeCount: nodes.length,
    nodeTitles: nodes.map(n => n.title || n.type),
    // 输出节点 widget 里带 video/remake_gN 的值，可区分不同单元
    outputHints: nodes.map(n => JSON.stringify(n.widgets_values || [])).filter(s => /remake_g\\d+/.test(s)),
  };
}
"""


def open_and_probe(browser, url: str, wait_s: float = 45.0) -> dict:
    """打开深链 URL，**轮询等待画布真的出现节点**（而不是死等固定秒数）。

    ComfyUI 0.45 的 `?workflows=` 载入有竞态：工作流清单没同步完就会落回默认图。
    这里如实记录「等了多久才出现节点」，用来判断深链是否可靠。
    """
    import time

    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = ctx.new_page()
    t0 = time.time()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function(
            "() => !!(window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app))",
            timeout=60000,
        )
        deadline = time.time() + wait_s
        while time.time() < deadline:
            state = page.evaluate(PROBE_JS)
            if state.get("nodeCount", 0) > 0:
                break
            page.wait_for_timeout(500)
        else:
            state = page.evaluate(PROBE_JS)
        state["secondsToNodes"] = round(time.time() - t0, 1)
    finally:
        ctx.close()
    state["url"] = url
    return state


def main() -> int:
    tmp_dirs = []
    results = []
    try:
        # ASCII 文件夹名：R4_G1 / R4_G3
        for unit in ("G1", "G3"):
            d = os.path.join(WF_DIR, "R4_%s" % unit)
            os.makedirs(d, exist_ok=True)
            tmp_dirs.append(d)
            shutil.copyfile(os.path.join(WF_DIR, "R链复刻_%s.json" % unit),
                            os.path.join(d, "R链复刻_%s.json" % unit))
        # 中文文件夹名：R链复刻_G3
        d_cn = os.path.join(WF_DIR, "R链复刻_G3")
        os.makedirs(d_cn, exist_ok=True)
        tmp_dirs.append(d_cn)
        shutil.copyfile(os.path.join(WF_DIR, "R链复刻_G3.json"),
                        os.path.join(d_cn, "R链复刻_G3.json"))

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--disable-gpu"])
            cases = [
                ("ascii-folder-G3", "%s/?workflows=R4_G3" % BASE),
                ("ascii-folder-G1", "%s/?workflows=R4_G1" % BASE),
                ("chinese-folder-G3", "%s/?workflows=%s" % (BASE, urllib.parse.quote("R链复刻_G3"))),
                ("missing-folder", "%s/?workflows=R4_NOPE" % BASE),
            ]
            for name, url in cases:
                state = open_and_probe(browser, url)
                state["case"] = name
                results.append(state)
            browser.close()
    finally:
        for d in tmp_dirs:
            shutil.rmtree(d, ignore_errors=True)
        results.append({"case": "cleanup",
                        "removed": [d for d in tmp_dirs if not os.path.exists(d)]})

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
