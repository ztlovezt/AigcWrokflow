# -*- coding: utf-8 -*-
"""ComfyUI 0.45 深链机制实证探针 v2（只读画布；仅临时创建/删除一个探测目录）。

验证两件事：
1) 原生 `?workflows=<文件夹>` 深链是否真的能把该文件夹里的工作流载入画布；
2) 同源页面里 `window.app.loadGraphData(json)` 是否能把任意 workflow JSON 载入画布。

探测目录 `__r4_probe__` 在测试结束后立即删除，不改动任何既有工作流 JSON。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8188"
WF_DIR = r"D:\MiniMaxH3_ComfyUI\ComfyUI_windows_portable\ComfyUI\user\default\workflows"
PROBE_DIR = os.path.join(WF_DIR, "__r4_probe__")
SRC = os.path.join(WF_DIR, "R链复刻_G3.json")

PROBE_JS = """
() => {
  const app = window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app);
  const g = app && (app.graph || (app.canvas && app.canvas.graph));
  return {
    href: window.location.href,
    nodeCount: g && g._nodes ? g._nodes.length : -1,
    nodeTypes: g && g._nodes ? g._nodes.map(n => n.type) : [],
    hasLoadGraphData: !!(app && typeof app.loadGraphData === 'function'),
  };
}
"""


def api_userdata(path: str, method: str = "GET", body: bytes | None = None) -> tuple[int, bytes]:
    url = f"{BASE}/api/userdata/{urllib.parse.quote(path, safe='')}"
    req = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/octet-stream")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main() -> int:
    results = []
    os.makedirs(PROBE_DIR, exist_ok=True)
    shutil.copyfile(SRC, os.path.join(PROBE_DIR, "R链复刻_G3.json"))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--disable-gpu"])

            # --- 探针 1：原生 ?workflows=<文件夹> ---
            ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
            page = ctx.new_page()
            page.goto(f"{BASE}/?workflows=__r4_probe__", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function(
                "() => !!(window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app))",
                timeout=60000,
            )
            page.wait_for_timeout(6000)
            r1 = page.evaluate(PROBE_JS)
            r1["case"] = "native-folder-?workflows=__r4_probe__"
            results.append(r1)
            ctx.close()

            # --- 探针 2：同源页面里 window.app.loadGraphData(json) ---
            ctx2 = browser.new_context(viewport={"width": 1600, "height": 1000})
            page2 = ctx2.new_page()
            page2.goto(f"{BASE}/", wait_until="domcontentloaded", timeout=60000)
            page2.wait_for_function(
                "() => !!(window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app))",
                timeout=60000,
            )
            page2.wait_for_timeout(4000)
            before = page2.evaluate(PROBE_JS)
            fname = urllib.parse.quote("workflows/R链复刻_G3.json", safe="")
            after = page2.evaluate(
                """async (url) => {
                    const app = window.app;
                    const res = await fetch(url);
                    const text = await res.text();
                    let data;
                    try { data = JSON.parse(text); } catch (e) { return {error: 'parse:' + e.message, status: res.status}; }
                    try {
                      const r = await app.loadGraphData(data, true, true);
                      return {status: res.status, loadResult: String(r), keys: Object.keys(data)};
                    } catch (e) { return {error: String(e), status: res.status}; }
                }""",
                f"{BASE}/api/userdata/{fname}",
            )
            page2.wait_for_timeout(3000)
            loaded = page2.evaluate(PROBE_JS)
            results.append(
                {
                    "case": "same-origin window.app.loadGraphData",
                    "before": before,
                    "fetchAndLoad": after,
                    "after": loaded,
                }
            )
            ctx2.close()
            browser.close()
    finally:
        shutil.rmtree(PROBE_DIR, ignore_errors=True)
        results.append({"case": "cleanup", "probe_dir_removed": not os.path.exists(PROBE_DIR)})

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
