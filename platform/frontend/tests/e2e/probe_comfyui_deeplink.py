# -*- coding: utf-8 -*-
"""ComfyUI 0.45 深链机制实证探针（只读，不出片）。

用途：验证 ComfyUI 到底支持哪种「打开指定工作流」的 URL，
并给出可复核的画布加载证据（litegraph canvas，取 window.app.graph._nodes）。

用法：
    platform\\.venv\\Scripts\\python.exe platform\\frontend\\tests\\e2e\\probe_comfyui_deeplink.py
"""
from __future__ import annotations

import json
import sys
from urllib.parse import quote

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8188"

# 候选深链：逐个验证「是否真的把该工作流载入画布」
CANDIDATES = [
    ("baseline", f"{BASE}/"),
    ("query-workflow-filename", f"{BASE}/?workflow={quote('R链复刻_G3.json')}"),
    ("hash-uuid", f"{BASE}/#4b2242ab-0f35-42b9-aa26-c4dba5a9d428"),
    ("query-workflows-folder", f"{BASE}/?workflows={quote('R链复刻_G3')}"),
    ("query-workflows-folder-en", f"{BASE}/?workflows={quote('R链复刻_G1')}"),
    ("query-template", f"{BASE}/?template={quote('R链复刻_G3.json')}"),
]

# 画布状态探针：在页面上下文里执行，返回可 JSON 序列化的证据
PROBE = """
() => {
  const app = window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app);
  const nodes = [];
  try {
    const g = app && (app.graph || (app.canvas && app.canvas.graph));
    if (g && g._nodes) {
      for (const n of g._nodes) nodes.push(n.type || n.title || '?');
    }
  } catch (e) { /* ignore */ }
  let titles = [];
  try {
    const g = app && (app.graph || (app.canvas && app.canvas.graph));
    if (g && g._nodes) {
      titles = g._nodes.map(n => (n.title || n.type)).filter(Boolean);
    }
  } catch (e) { /* ignore */ }
  return {
    href: window.location.href,
    hasApp: !!app,
    appKeys: app ? Object.keys(app).slice(0, 60) : [],
    hasLoadGraphData: !!(app && typeof app.loadGraphData === 'function'),
    hasCanvas: !!(app && app.canvas),
    graphNodeCount: nodes.length,
    nodeTypes: nodes,
    nodeTitles: titles,
    comfyApiKeys: window.comfyAPI ? Object.keys(window.comfyAPI) : [],
    localStorageKeys: (() => { try { return Object.keys(localStorage); } catch (e) { return []; } })(),
    sessionStorageKeys: (() => { try { return Object.keys(sessionStorage); } catch (e) { return []; } })(),
  };
}
"""


def run() -> int:
    out = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu"])
        for name, url in CANDIDATES:
            ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                # 等前端把画布挂起来（ComfyUI 首屏要拉 object_info）
                page.wait_for_function(
                    "() => !!(window.app || (window.comfyAPI && window.comfyAPI.app && window.comfyAPI.app.app))",
                    timeout=60000,
                )
                page.wait_for_timeout(4000)
                state = page.evaluate(PROBE)
            except Exception as exc:  # noqa: BLE001
                state = {"error": repr(exc)}
            state["candidate"] = name
            state["url"] = url
            state["pageErrors"] = errors[:5]
            out.append(state)
            ctx.close()
        browser.close()

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(run())
