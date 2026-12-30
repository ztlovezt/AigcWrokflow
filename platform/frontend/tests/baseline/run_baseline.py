"""阶段 0 基线测试 / 阶段 1 等价性回归：Playwright 无头浏览器 + DOM 断言。

用途：对工作台执行 B-01~B-25 基线用例，产出可重复、可比对的机器可读结果。
同一套用例跑两个目标（阶段 4 审计 A6 订正路径口径）：
  --variant legacy  单 HTML 工作台**备份**
                  （platform/core/static/workbench-legacy/index.html；
                    阶段 4 生产切换后，正式入口 platform/core/static/workbench/ 已是 SPA，
                    legacy 对照改用该备份；备份清理后该步在 E2E 中跳过）
  --variant spa     **正式入口**的 Vue 3 SPA（platform/core/static/workbench/，
                    URL: /static/workbench/index.html）

约束（方案 §8.2）：
  - 只读断言，不改任何业务 API，不写数据库；
  - 幂等：连续两次执行结果一致（时间戳不参与比对）；
  - 失败即退出码非 0，便于 CI 化。

用法：
    python run_baseline.py --variant legacy --base http://127.0.0.1:8000/static/workbench-legacy/index.html
    python run_baseline.py --variant spa    --base http://127.0.0.1:8000/static/workbench/index.html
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
    print("ERROR: 需要 playwright（pip install playwright && playwright install chromium）")
    raise SystemExit(2)


# ---------------------------------------------------------------- 断言工具


class Baseline:
    """收集断言结果的收集器。"""

    def __init__(self) -> None:
        self.cases: list[dict] = []

    def check(self, cid: str, name: str, ok: bool, detail: str = "") -> bool:
        self.cases.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    def equal(self, cid: str, name: str, actual, expected) -> bool:
        ok = actual == expected
        return self.check(cid, name, ok, "" if ok else f"实际={actual!r} 期望={expected!r}")

    def contains(self, cid: str, name: str, haystack, needle) -> bool:
        text = "" if haystack is None else str(haystack)
        ok = str(needle) in text
        return self.check(cid, name, ok, "" if ok else f"未找到 {needle!r}（实际前 200 字：{text[:200]!r}）")

    @property
    def passed(self) -> int:
        return sum(1 for c in self.cases if c["ok"])

    @property
    def failed(self) -> int:
        return sum(1 for c in self.cases if not c["ok"])


# ---------------------------------------------------------------- 页面探针


def text_of(page, selector: str) -> str:
    el = page.query_selector(selector)
    return (el.inner_text().strip() if el else "")


def text_of_all(page, selector: str) -> list[str]:
    return [e.inner_text().strip() for e in page.query_selector_all(selector)]


def click_retry(page, selector: str, tries: int = 6) -> bool:
    """点一个会被 5 秒轮询重绘替换的元素。

    工作台每 5s 整块重绘 DOM，元素句柄会在查询与点击之间被 detach——
    这里每次都重新查询并重试，避免把「轮询重绘」误判成「功能缺失」。
    """
    for _ in range(tries):
        el = page.query_selector(selector)
        if el is None:
            page.wait_for_timeout(400)
            continue
        try:
            el.click(timeout=3000)
            return True
        except Exception:
            page.wait_for_timeout(500)
    return False


def run_baseline(base_url: str, mock: bool, b: Baseline, page, variant: str = "legacy") -> None:
    """在给定页面上执行全部基线断言。

    variant:
      legacy —— 现有单 HTML 工作台
      spa    —— 阶段 1 的 Vue 3 等价迁移版
    差异点（mock 产物中文名）按 variant 分别断言，见 B-08 / B-10。
    """

    # ---------- B-20 / B-18 页面可达与模式标识 ----------
    page.goto(base_url + ("?mock=1" if mock else ""), wait_until="networkidle")
    page.wait_for_timeout(1200)

    if mock:
        b.contains("B-18", "mock 模式标识", text_of(page, "#mode-tag"), "mock 模式")
        b.check("B-18b", "mock 模式不显示离线横幅",
                not page.query_selector("#offline-bar.show"),
                "mock 下离线横幅应隐藏")
    else:
        b.contains("B-18c", "真实模式标识", text_of(page, "#mode-tag"), "轮询")

    # ---------- B-01 三 / 四张任务卡 ----------
    cards = page.query_selector_all("#tasks .tcard")
    b.equal("B-01", "任务卡数量=4", len(cards), 4)
    keys = [text_of(c, ".tkey") for c in cards]
    b.equal("B-01b", "任务卡 key 顺序 T1→T4", keys, ["T1", "T2", "T3", "T4"])

    # ---------- B-02 频次余量 ----------
    if cards:
        quota = text_of(cards[0], ".quota")
        b.check("B-02", "任务卡显示本周用量与余量",
                "本周" in quota and "剩" in quota, quota.replace("\n", " | "))
        b.contains("B-02b", "任务卡显示重置日期", text_of(cards[0], ".qreset"), "重置")

    # ---------- B-03 状态文案 ----------
    if cards:
        b.check("B-03", "任务卡状态标签存在", bool(text_of(cards[0], ".pill")),
                text_of(cards[0], ".pill"))
    pending = [c for c in cards if c.query_selector(".tbtn.disabled")]
    if pending:
        b.check("B-03b", "pending 卡按钮禁用", bool(pending[0].query_selector(".tbtn.disabled")))
        pending_text = pending[0].inner_text()
        b.check("B-03c", "pending 卡透出 status_detail",
                "业务已实测" in pending_text or "⚠️" in pending_text,
                pending_text.replace("\n", " | ")[:200])

    # ---------- B-04 P0–P6 阶段条 ----------
    stage_rows = page.query_selector_all("#stage-bar > div")
    stage_labels = []
    for row in stage_rows:
        st = row.query_selector(".st")
        stage_labels.append(st.inner_text().strip() if st else "")
    stage_names = [re.match(r"(P\d)\s*(\S+)", s).group(1)
                   for s in stage_labels if re.match(r"(P\d)\s*(\S+)", s)]
    b.equal("B-04", "阶段条覆盖 P0–P6", stage_names, ["P0", "P1", "P2", "P3", "P4", "P5", "P6"])
    b.check("B-04b", "阶段条含数据驱动来源标注",
            "数据驱动" in text_of(page, "#stage-bar") or "展示态" in text_of(page, "#stage-bar"),
            text_of(page, "#stage-bar").splitlines()[-1][:120])

    # ---------- B-05 回退标记（仅真实模式不可达时验证，这里做结构兜底） ----------
    stage_text = text_of(page, "#stage-bar")
    b.check("B-05", "阶段条非空", bool(stage_text), stage_text[:80])

    # ---------- B-16 批次报告只读区块 ----------
    review_head = ""
    card = page.query_selector("#review-card")
    if card:
        review_head = card.inner_text()
    b.contains("B-16", "批次报告区块标注只读", review_head, "只读")
    b.check("B-16b", "批次报告区块无决议按钮",
            not page.query_selector("#review-reports button[data-decision]"))

    # ---------- B-17 浏览器通道 ----------
    b.check("B-17", "浏览器通道显示三态信息",
            "CDP" in text_of(page, "#browser-line") and "登录态" in text_of(page, "#browser-line"),
            text_of(page, "#browser-line").replace("\n", " | ")[:200])

    # ---------- B-06 / B-07 Run 时间线 ----------
    nodes = page.query_selector_all("#runs .node")
    if nodes:
        n0 = nodes[0]
        b.check("B-06", "节点显示业务名（非纯工程编号）",
                bool(text_of(n0, ".bizname")) and text_of(n0, ".bizname") != "N0",
                text_of(n0, ".bizname"))
        b.check("B-06b", "节点保留技术编号于次要位",
                bool(text_of(n0, ".tech")), text_of(n0, ".tech"))
        b.check("B-06c", "节点显示阶段标签", bool(text_of(n0, ".stage")), text_of(n0, ".stage"))
        b.check("B-07", "节点显示状态标签",
                bool(text_of(n0, ".st")) and "st-" in (n0.query_selector(".st").get_attribute("class") or ""),
                f"{text_of(n0, '.st')!r} / class={n0.query_selector('.st').get_attribute('class')!r}")

    # ---------- B-08 / B-09 / B-10 / B-11 产物附件 ----------
    art_lines = page.query_selector_all("#runs .art")
    if art_lines:
        label = text_of(art_lines[0], ".atype")
        if mock and variant == "legacy":
            # 基线差异（legacy 专有）：mock 数据的 artifact 未带 type_label/type_desc，
            # 故 mock 模式回落显示工程名 contents/comments。真实链路必须显示中文名。
            # 阶段 1 的 SPA 已在 mock 数据层补齐这两个字段，mock 与真实链路口径一致。
            b.check("B-08m", "mock 附件类型标签存在（legacy mock 数据缺 type_label，见基线差异）",
                    bool(label), f"atype={label!r}")
        else:
            b.check("B-08", "附件显示中文名", label not in ("contents", "comments", "file"),
                    f"atype={label!r}")
        b.check("B-08b", "附件保留工程名为次要位",
                bool(text_of(art_lines[0], ".ameta")))
        b.check("B-09", "附件失效时给文本提示而非死链",
                all(not a.get_attribute("download") or a.get_attribute("href")
                    for a in page.query_selector_all("#runs .art a")))
    b.check("B-11", "产物分析入口存在",
            bool(page.query_selector("#runs [data-analyze]")),
            "Run 卡片附件区标题行右侧应存在「产物分析」按钮")

    # ---------- B-10 附件「?」说明 ----------
    # 基线差异（legacy 专有）：mock 的 MOCK_DATA.artifacts 不含 type_desc，
    # 故 mock 模式无「?」说明入口；真实链路由后端 type_desc 提供，说明正常。
    # 阶段 1 的 SPA 已在 mock 数据层补齐 type_desc，mock 与真实链路一致。
    help_el = page.query_selector("#runs .arthead .help")
    if mock and variant == "legacy":
        b.check("B-10m", "mock 无「?」说明入口（legacy mock 数据缺 type_desc，见基线差异）",
                help_el is None,
                "legacy mock 数据无 type_desc，预期不渲染说明入口")
    else:
        b.check("B-10", "附件标题行存在「?」说明入口", help_el is not None)
        if help_el:
            # 阶段 4：说明层已由 Element Plus Tooltip 接管——
            # 内容在真实触发（hover/focus）后渲染，不再以 display:none 常驻 DOM。
            try:
                help_el.hover()
            except Exception:
                try:
                    help_el.focus()
                except Exception:
                    pass
            page.wait_for_timeout(350)
            # Element Plus Tooltip 的 popper 由组件统一挂到容器（即使 teleported=false 也不是触发器子节点）。
            tip_el = help_el.query_selector(".tip") or page.query_selector(".tip")
            tip = tip_el.inner_text().strip() if tip_el else ""
            # 2026-11-24 修正脆弱断言：原用例硬编码「内容表 / 评论」，
            # 而 tooltip 取的是 **Run 列表里第一个带产物的 Run** 的说明。
            # 该 Run 会随数据变化（11-22 起 remake 轨道产出 Run #81~84 的
            # plan/workflow 类产物，排序更靠前 → tooltip 变成「执行方案」），
            # 与被测逻辑无关。改为断言「tooltip 内容确实是后端给的类型说明」：
            # 非空、且不含前端自造的固定文案，且能对上页面上的类型标签。
            labels_in_page = set()
            for a in art_lines:
                lb = text_of(a, ".atype").strip()
                if lb:
                    labels_in_page.add(lb)
            tip_head = tip.split("\n")[0].strip() if tip else ""
            b.check("B-10b", "说明内容来自后端 type_desc",
                    bool(tip)
                    and "这两份文件是什么" not in tip
                    and (not labels_in_page
                         or any(lb in tip for lb in labels_in_page)),
                    tip.replace("\n", " | ")[:160])

    # ---------- B-21 触发流五步（mock 模式可无副作用走通） ----------
    # 联调修复（T1-21）：执行链走到 N4 之后会出现第 6 步「N5 派生指标与候选清单」，
    # 故「采集五步」按 .fstep:not(.n5-step) 计数，N5 步另立断言（B-21d）。
    if mock:
        if click_retry(page, "#tasks [data-trigger]"):
            page.wait_for_timeout(500)
            steps_all = page.query_selector_all("#modal .fstep")
            # DOM 顺序（句柄不可按身份比较，用 evaluate 取真实次序）
            order = page.eval_on_selector_all(
                "#modal .fstep",
                "els => els.map(e => { const c = e.className || '';"
                " return c.includes('n5-step') ? 'n5' : c.includes('n6-step') ? 'n6'"
                " : c.includes('n7-step') ? 'n7' : 'collection'; })")
            steps = [s for s in steps_all
                      if not any(k in (s.get_attribute("class") or "")
                                 for k in ("n5-step", "n6-step", "n7-step"))]
            b.equal("B-21", "触发流采集五步", len(steps), 5)
            titles = [text_of(s, ".ftitle") for s in steps]
            b.check("B-21b", "触发流步骤标题完整",
                    titles == ["确认参数", "N0 台账登记", "N3 启动采集", "终端执行 + 收产物", "N4 产物登记"],
                    str(titles))
            b.check("B-21c", "有当前步高亮", bool(page.query_selector("#modal .fstep.cur")))
            b.check("B-21d", "采集五步排在最前，后续步在其后",
                    order[:5] == ["collection"] * 5, str(order))
            b.check("B-21e", "N5 步出现在采集五步之后",
                    "n5" in order and order.index("n5") >= 5, str(order))
            b.check("B-21f", "N6 步出现在 N5 步之后",
                    ("n6" not in order) or order.index("n6") > order.index("n5"), str(order))
            done_before = page.eval_on_selector_all(
                "#modal .fstep:not(.n5-step):not(.n6-step):not(.n7-step)",
                "els => els.every(e => (e.className || '').includes('done'))")
            b.check("B-21g", "采集五步全部标记完成（当前步在后续节点上）", done_before, str(order))
            b.check("B-21h", "N7 步若出现则在 N6 步之后",
                    ("n7" not in order) or (("n6" in order) and order.index("n7") > order.index("n6")),
                    str(order))
            # B-22 表单校验（弹层可能开在 N5 步：先「新建任务」回到参数步再测必填）
            if page.query_selector("#btn-new-run"):
                click_retry(page, "#btn-new-run")
                page.wait_for_timeout(400)
            if click_retry(page, "#btn-confirm"):
                page.wait_for_timeout(400)
                err = text_of(page, "#ferr")
                b.contains("B-22", "必填项校验报错", err, "请填写")
            if page.query_selector("#modal-close"):
                click_retry(page, "#modal-close")
                page.wait_for_timeout(300)

    # ---------- B-12 / B-13 / B-14 N4.5 完成弹窗（mock 模式可验证） ----------
    if mock:
        if click_retry(page, "#runs [data-analyze]"):
            page.wait_for_timeout(2800)   # mock analyze-status 1.5s 轮询
            title = text_of(page, "#m-title")
            body = text_of(page, "#m-body")
            b.equal("B-12", "分析完成弹窗标题", title, "产物分析完成")
            b.contains("B-12b", "弹窗含一句话结论", body, "一句话结论")
            b.contains("B-12c", "弹窗含结论条数", body, "结论条数")
            # v2.0：「证据回查」改为用户视角的「数据核对」
            b.contains("B-12d", "弹窗含数据核对", body, "数据核对")
            b.contains("B-12e", "弹窗含三个下载入口",
                      body, "下载分析报告")
            b.contains("B-12f", "弹窗含结构化结果入口", body, "结构化结果")
            b.contains("B-12g", "弹窗含统计明细入口", body, "统计明细")
            # 模式文案真实性（T1-20a）：模式与模型渲染在弹层副标题（#m-sub）
            sub = text_of(page, "#m-sub")
            b.check("B-14", "模式文案真实反映 mode/model",
                    ("AI 分析" in sub or "规则生成" in sub),
                    sub[:160])
            b.check("B-14b", "副标题含批次标识与用时",
                    "批次" in sub and "用时" in sub, sub[:160])
            # 降级原因可见（T1-20a）：mock 的 analyzeStatus 不带 fallback_reason，
            # 故此处校验「不误报降级」，真实带值时的渲染由源码级断言覆盖。
            b.check("B-13", "无 fallback_reason 时不误报降级原因",
                    "降级原因" not in body,
                    "mock analyzeStatus 无 fallback_reason，弹窗不应出现降级原因块")
            if page.query_selector("#modal-close"):
                click_retry(page, "#modal-close")
                page.wait_for_timeout(300)

    # ---------- B-15 批次报告自动回看 ----------
    b.check("B-15", "批次报告区块有内容",
            "暂无批次报告" not in text_of(page, "#review-reports"),
            text_of(page, "#review-reports").splitlines()[:2])

    # ---------- B-24 信息架构顺序 ----------
    order = page.eval_on_selector_all(
        ".container > .card > h2",
        "els => els.map(e => e.innerText.trim().split('\\n')[0])")
    expected_order = ["采集任务", "阶段进度", "N4.5 批次报告", "浏览器调试通道", "Run 列表"]
    b.equal("B-24", "区块顺序与信息架构", order, expected_order)
    b.equal("B-24b", "任务卡仍为四张（无第五张）", len(page.query_selector_all("#tasks .tcard")), 4)

    # ---------- B-19 离线兜底（真实模式）----------
    if not mock:
        # 阻断 /api 请求 → 触发离线兜底：横幅出现，且页面保留最后一份数据
        page.route("**/api/**", lambda route: route.abort())
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        b.check("B-19", "后端不可达时显示离线兜底横幅",
                bool(page.query_selector("#offline-bar.show")),
                "离线横幅未出现")
        b.check("B-19b", "离线态页面不白屏（保留结构）",
                bool(page.query_selector("#tasks")) and bool(page.query_selector("#runs")),
                "离线时任务卡/Run 列表容器应仍在")
        page.unroute("**/api/**")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1200)

    # ---------- B-23 轮询间隔（源码级断言，防止迁移后悄悄改频率） ----------
    # legacy：单 HTML 内联 setInterval；spa：frontend/src 下的 store 模块常量
    if variant == "legacy":
        src = Path(base_url_to_local(base_url)).read_text(encoding="utf-8") \
            if base_url_to_local(base_url) else ""
        if src:
            b.check("B-23", "主轮询 5000ms",
                    "setInterval(tickFast, 5000)" in src or "tickFast, 5000" in src)
            b.check("B-23b", "浏览器轮询 60000ms", "renderBrowser, 60000" in src)
            b.check("B-23c", "分析轮询 1500ms", "1500" in src)
            b.check("B-23d", "登录轮询 2000ms", "2000" in src)
        else:
            b.check("B-23", "轮询间隔（源码不可读时跳过）", True, "非本地文件路径，跳过源码断言")
    else:
        fe = Path(__file__).resolve().parents[2] / "src"
        wb = (fe / "stores" / "workbench.js").read_text(encoding="utf-8")
        an = (fe / "stores" / "analysis.js").read_text(encoding="utf-8")
        b.check("B-23", "主轮询 5000ms", "POLL_FAST_MS = 5000" in wb)
        b.check("B-23b", "浏览器轮询 60000ms", "POLL_BROWSER_MS = 60000" in wb)
        b.check("B-23c", "分析轮询 1500ms", "POLL_ANALYZE_MS = 1500" in an)
        tf = (fe / "components" / "TriggerFlowDialog.vue").read_text(encoding="utf-8")
        b.check("B-23d", "登录轮询 2000ms", "}, 2000)" in tf)
        b.check("B-23e", "采集轮询 1500ms", "setInterval(tick, 1500)" in tf)


def base_url_to_local(base_url: str) -> Path | None:
    """把被测 URL 映射回磁盘文件（源码级断言用）。

    阶段 4 审计（A6 连带修复）：原先只认 /static/workbench 与 /static/workbench-vue，
    阶段 4 切换后 legacy 对照改用 /static/workbench-legacy/index.html，
    若不识别就会让 legacy 的 B-23 源码级断言**静默跳过**（实测断言数 78→72）。
    """
    m = re.search(r"/static/(workbench(?:-legacy|-vue)?)/(index\.html)$", base_url)
    if not m:
        return None
    root = Path(__file__).resolve().parents[4]
    cand = root / "platform" / "core" / "static" / m.group(1) / "index.html"
    return cand if cand.is_file() else None


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 0 基线测试 / 阶段 1 等价性回归")
    ap.add_argument("--variant", choices=["legacy", "spa"], default="legacy",
                    help="被测目标：legacy=单 HTML 工作台；spa=Vue 3 等价迁移版")
    ap.add_argument("--base", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--mock-only", action="store_true")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    base = args.base or (
        # 阶段 5（P4-L1 清理）：legacy 对照实现已移出服务目录（归档在
        # platform/frontend/_archive/legacy-workbench-20261107/），故默认无 legacy 端点；
        # 需要跑 legacy 对照时用 --base 显式指定一个自建静态服务地址。
        "http://127.0.0.1:8000/static/workbench/index.html"
        if args.variant == "legacy"
        else "http://127.0.0.1:8000/static/workbench/index.html"
    )

    b = Baseline()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()
        try:
            run_baseline(base, mock=True, b=b, page=page, variant=args.variant)
            if not args.mock_only:
                run_baseline(base, mock=False, b=b, page=page, variant=args.variant)
        finally:
            ctx.close()
            browser.close()

    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "variant": args.variant,
        "base_url": base,
        "total": len(b.cases),
        "passed": b.passed,
        "failed": b.failed,
        "cases": b.cases,
    }
    print(f"\n基线用例：{result['total']}　通过：{result['passed']}　失败：{result['failed']}")
    for c in b.cases:
        if not c["ok"]:
            print(f"  FAIL {c['id']:<8} {c['name']}　{c['detail']}")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"结果已落盘：{out}")

    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
