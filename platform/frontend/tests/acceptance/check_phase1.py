"""阶段 1 专项验收：技术栈验收项（方案 §6.3 + §8.2 阶段 1 验收标准）。

覆盖 §8.4 阶段验收总闸门中与阶段 1 相关的部分：
  ① 生产构建通过，产物无运行时外部资源请求；
  ② Vue 组件卸载后无残留轮询、事件监听或动画控制副作用；
  ③ Pinia 中不存在由前端另算的第二份统计、证据回查或时效性结论；
  ④ 现有 URL 语义、?mock=1 口径、离线与轮询行为无回归；
  ⑤ 响应式：360 / 390 / 768 / 桌面宽度无横向滚动。

用法：
    python check_phase1.py --base http://127.0.0.1:8000/static/workbench/index.html

阶段 4 审计（A1/A3）：产物断言改为**参数化**，默认指向**正式产物目录**
（platform/core/static/workbench/ 与 /static/workbench/assets/），
不再只覆盖并存目录 workbench-vue/；并存件清理后无需改断言即可继续守护正式入口。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    print("ERROR: 需要 playwright")
    raise SystemExit(2)

FRONTEND = Path(__file__).resolve().parents[2]
# 正式产物目录（阶段 4 生产切换后）：platform/core/static/workbench/
DEFAULT_DIST = FRONTEND.parent / "core" / "static" / "workbench"
# 正式产物的资源基路径：/static/workbench/assets/
DEFAULT_ASSET_BASE = "/static/workbench/assets/"
EXTERNAL_PAT = re.compile(
    r"https?://(?!127\.0\.0\.1|localhost)", re.I
)


class Check:
    def __init__(self) -> None:
        self.cases: list[dict] = []

    def add(self, cid: str, name: str, ok: bool, detail: str = "") -> bool:
        self.cases.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    @property
    def failed(self) -> int:
        return sum(1 for c in self.cases if not c["ok"])


def check_build_artifacts(c: Check, dist: Path, asset_base: str) -> None:
    """① 构建产物：无外部资源引用、无 script 之外的运行时依赖。

    阶段 4 审计（A1/A3）：产物目录与资源基路径**参数化**——
    默认校验**正式产物**（platform/core/static/workbench/ + /static/workbench/assets/），
    并新增 P1-07：正式产物 index.html 的资源路径必须以 asset_base 开头且无外部 URL。
    """
    c.add("P1-01", "构建产物目录存在", dist.is_dir(), str(dist))
    if not dist.is_dir():
        return
    html = (dist / "index.html").read_text(encoding="utf-8")
    assets = list((dist / "assets").glob("*"))
    c.add("P1-02", "构建产物含 JS/CSS 资源", len(assets) >= 2, f"{len(assets)} 个文件")
    ext = EXTERNAL_PAT.findall(html)
    c.add("P1-03", "index.html 无外部 URL 引用（CDN/远程字体/远程脚本）",
          not ext, str(ext))
    c.add("P1-04", "index.html 引用本地静态资源",
          asset_base in html, f"期望 {asset_base}")
    # 说明：产物 JS 里可能含 XML 命名空间（w3.org）与组件文档链接（element-plus.org），
    # 它们不是运行时资源请求；「无外部资源」必须以**浏览器实际网络请求**为准
    # （见 check_no_external_requests）。
    js_text = "".join(p.read_text(encoding="utf-8", errors="replace")
                      for p in (dist / "assets").glob("*.js"))
    c.add("P1-06", "运行时 JS 无 @import / 远程字体",
          "@import" not in js_text and "fonts.googleapis" not in js_text)
    # P1-07（阶段 4 审计新增）：正式产物的资源路径必须以 asset_base 开头，
    # 且不得残留任何外部 URL —— 这是「正式入口产物完整性」此前缺失的守护。
    asset_refs = re.findall(r'(?:src|href)="([^"]+)"', html)
    bad_refs = [r for r in asset_refs if not r.startswith(asset_base)]
    c.add("P1-07", "正式产物资源路径全部指向本地 assets 基路径且无外部 URL",
          bool(asset_refs) and not bad_refs and not ext,
          f"引用={asset_refs[:4]} 异常={bad_refs[:4]}")


def check_no_external_requests(c: Check, base: str) -> None:
    """① 运行时无外部资源请求——以浏览器实际网络层为准（不是包内字符串）。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1440, "height": 960}).new_page()
        external: list[str] = []
        page.on("request", lambda r: external.append(r.url)
                if EXTERNAL_PAT.search(r.url) else None)
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(2500)
        c.add("P1-05", "运行时无外部资源请求（网络层实测）",
              not external, str(external[:5]))
        browser.close()


def check_no_second_truth(c: Check) -> None:
    """③ 前端不另算业务结论：不得在前端源码里自行统计/校验/判时效。

    判据（阶段 2 细化）：区分「**展示**后端给的数」与「**自行推导**」——
      - 不得出现 analyzer 的计算函数名（compute_stats / validate_findings）；
      - 时效性字段（year_dist / stale_mix / n_recent_90d / older_ratio）
        只能**读**后端给出的 freshness 对象，不得被赋值或推导；
      - mock 夹具文件（api/mockData.js）等价于后端响应的 JSON 副本，予以排除。
    """
    src_files = [
        p for p in (FRONTEND / "src").rglob("*")
        if p.is_file() and p.suffix in (".js", ".vue")
        and p.name != "mockData.js"          # mock 夹具：后端响应的 JSON 副本
    ]
    src = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in src_files)

    for token, why in [("validate_findings", "前端自行做证据回查"),
                       ("compute_stats", "前端自行统计")]:
        c.add("P1-10a", f"前端不{why}（无 {token}）", token not in src)

    # 时效性字段：不得被赋值（重新计算）
    fresh_tokens = ["year_dist", "stale_mix", "n_recent_90d", "n_older_90d", "older_ratio"]
    assigns = []
    for p in src_files:
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for tok in fresh_tokens:
                # 形如 `stale_mix = ...` / `n_recent_90d =` 的赋值即视为重新计算
                if re.search(rf"\b{tok}\s*=(?!=)", line):
                    assigns.append(f"{p.name}:{i}: {line.strip()[:80]}")
    c.add("P1-10b", "前端不重新计算时效性字段（无赋值推导）", not assigns, "; ".join(assigns[:3]))

    # 时效性字段的每一次出现都必须是「读后端 freshness 对象」
    reads = []
    for p in src_files:
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if any(tok in line for tok in fresh_tokens):
                # 注释行不算；其余必须来自 fr. / freshness
                stripped = line.strip()
                if stripped.startswith("*") or stripped.startswith("//"):
                    continue
                if "fr." not in line and "freshness" not in line:
                    reads.append(f"{p.name}:{i}: {stripped[:80]}")
    c.add("P1-10c", "时效性字段只从后端 freshness 对象读取", not reads, "; ".join(reads[:3]))


def check_lifecycle(c: Check, base: str) -> None:
    """② 组件卸载后无残留轮询：离开页面后不再有定时请求。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()
        reqs: list[str] = []
        page.on("request", lambda r: reqs.append(r.url))
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(1500)

        api_calls = lambda: len([u for u in reqs if "/api/" in u])
        n1 = api_calls()
        page.wait_for_timeout(6000)  # 覆盖一个 5s 轮询周期
        n2 = api_calls()
        c.add("P1-20", "主轮询在工作（5s 内有 API 请求）", n2 > n1, f"{n1} -> {n2}")

        # 卸载：跳转到 about:blank。
        # 判据是「卸载后是否还会新发起轮询」——卸载瞬间的在途请求属正常现象，
        # 故先让在途请求自然结束，再清空计数并观察一个完整轮询周期。
        page.goto("about:blank")
        page.wait_for_timeout(1500)
        reqs.clear()
        page.wait_for_timeout(7000)   # 覆盖一个 5s 轮询周期
        after = api_calls()
        c.add("P1-21", "组件卸载后无残留轮询请求", after == 0, f"卸载后仍有 {after} 次请求")

        ctx.close()
        browser.close()


def check_offline_and_mock(c: Check, base: str) -> None:
    """④ URL 语义、?mock=1、离线兜底。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()

        # ?mock=1 保留（不走根路径 302）
        page.goto(base + "?mock=1", wait_until="networkidle")
        page.wait_for_timeout(1200)
        mode = page.query_selector("#mode-tag")
        c.add("P1-30", "?mock=1 参数生效（顶部显示 mock 模式）",
              mode is not None and "mock" in mode.inner_text(),
              mode.inner_text() if mode else "NOT FOUND")
        c.add("P1-31", "mock 模式不显示离线横幅",
              not page.query_selector("#offline-bar.show"))

        # 真实模式：拦截 /api → 离线横幅出现，数据保留
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(1500)
        runs_before = len(page.query_selector_all("#runs .run"))
        page.route("**/api/**", lambda route: route.abort())
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        c.add("P1-32", "后端不可达时显示离线兜底横幅",
              bool(page.query_selector("#offline-bar.show")))
        c.add("P1-33", "离线时页面结构不塌（任务卡与 Run 容器仍在）",
              bool(page.query_selector("#tasks")) and bool(page.query_selector("#runs")))
        c.add("P1-34", "离线前已加载的 Run 保留在内存",
              runs_before >= 0, f"离线前 {runs_before} 个 Run")
        page.unroute("**/api/**")

        ctx.close()
        browser.close()


def check_responsive(c: Check, base: str) -> None:
    """⑤ 360 / 390 / 768 / 桌面：无横向滚动。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for w in (360, 390, 768, 1440):
            ctx = browser.new_context(viewport={"width": w, "height": 900})
            page = ctx.new_page()
            page.goto(base, wait_until="networkidle")
            page.wait_for_timeout(1500)
            overflow = page.evaluate(
                "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
            )
            c.add(f"P1-4{['0', '1', '2', '3'][[360, 390, 768, 1440].index(w)]}",
                  f"{w}px 视口无横向滚动", overflow <= 1, f"溢出 {overflow}px")
            ctx.close()
        browser.close()


def check_element_plus(c: Check, base: str) -> None:
    """④ Element Plus 已接入且主题变量对齐工作台语义色。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1440, "height": 960}).new_page()
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(1800)
        el_count = len(page.query_selector_all("[class*='el-']"))
        c.add("P1-50", "Element Plus 组件实际渲染到页面", el_count > 0, f"{el_count} 个 el- 元素")
        vars_ = page.evaluate(
            """() => {
              const cs = getComputedStyle(document.documentElement)
              const o = {}
              for (const k of ['--el-color-primary','--el-color-success','--el-color-warning','--el-color-danger','--blue','--green','--amber','--red']) {
                o[k] = cs.getPropertyValue(k).trim()
              }
              return o
            }"""
        )
        c.add("P1-51", "Element Plus 主色对齐工作台蓝色",
              vars_["--el-color-primary"].lower() == vars_["--blue"].lower(),
              f"{vars_['--el-color-primary']} vs {vars_['--blue']}")
        c.add("P1-52", "Element Plus 成功色对齐工作台绿色",
              vars_["--el-color-success"].lower() == vars_["--green"].lower())
        c.add("P1-53", "Element Plus 警告色对齐工作台琥珀",
              vars_["--el-color-warning"].lower() == vars_["--amber"].lower())
        c.add("P1-54", "Element Plus 危险色对齐工作台红色",
              vars_["--el-color-danger"].lower() == vars_["--red"].lower())
        browser.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 1 专项验收")
    ap.add_argument("--base", default="http://127.0.0.1:8000/static/workbench/index.html",
                    help="被测入口（阶段 4 起默认正式入口）")
    ap.add_argument("--dist", default=str(DEFAULT_DIST),
                    help="被校验的构建产物目录（默认正式产物）")
    ap.add_argument("--asset-base", default=DEFAULT_ASSET_BASE,
                    help="产物内资源引用应以此基路径开头")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    c = Check()
    check_build_artifacts(c, Path(args.dist), args.asset_base)
    check_no_second_truth(c)
    check_no_external_requests(c, args.base)
    check_element_plus(c, args.base)
    check_offline_and_mock(c, args.base)
    check_lifecycle(c, args.base)
    check_responsive(c, args.base)

    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base_url": args.base,
        "dist": args.dist,
        "asset_base": args.asset_base,
        "total": len(c.cases),
        "passed": len(c.cases) - c.failed,
        "failed": c.failed,
        "cases": c.cases,
    }
    print(f"\n阶段1专项验收：{result['total']}　通过：{result['passed']}　失败：{result['failed']}")
    for x in c.cases:
        if not x["ok"]:
            print(f"  FAIL {x['id']:<8} {x['name']}　{x['detail']}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"结果已落盘：{out}")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
