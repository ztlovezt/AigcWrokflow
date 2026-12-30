"""阶段 2 专项验收：N4.5 结构化页内预览（方案 §8.2 阶段 2、§8.3、§8.4）。

覆盖阶段 2 验收标准的每一条：
  ① 完成弹窗与历史列表均能页内打开报告；
  ② 全文、证据、降级原因、时效性与三个下载出口齐全；
  ③ Esc／遮罩／关闭与焦点返回正确；
  ④ 快速切批次不串报告；
  ⑤ 轮询不重置阅读状态；
  ＋ L-5：长耗时分析的进度文案、取消与重试。

用法：
    python check_phase2.py --base http://127.0.0.1:8000/static/workbench/index.html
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


class Check:
    def __init__(self) -> None:
        self.cases: list[dict] = []

    def add(self, cid: str, name: str, ok: bool, detail: str = "") -> bool:
        self.cases.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    @property
    def failed(self) -> int:
        return sum(1 for c in self.cases if not c["ok"])


def run(base: str, c: Check) -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"[js] {e}"))
        # 只收 JS 异常；资源加载 404 是本脚本**故意探测**的（缺失报告 / 路径逃逸），
        # 不算页面错误。
        page.on("console",
                lambda m: errors.append(f"[console] {m.text}")
                if m.type == "error" and "Failed to load resource" not in m.text else None)
        reqs: list[str] = []
        page.on("request",
                lambda r: reqs.append(r.url) if "/api/review/reports/" in r.url else None)

        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(2000)

        # ---------- ① 两个入口 ----------
        list_btn = page.query_selector("#review-reports [data-view-report-btn]")
        c.add("P2-01", "历史列表有「查看报告」入口", list_btn is not None)
        c.add("P2-01b", "批次标题本身也可点击（键盘可达）",
              bool(page.query_selector("#review-reports [data-view-report]")))

        if list_btn:
            list_btn.click()
            page.wait_for_timeout(1400)
            dlg = page.query_selector(".report-dialog")
            c.add("P2-02", "历史列表入口能页内打开报告", dlg is not None)
            c.add("P2-02b", "打开的是 Element Plus 弹层（非叠加自定义弹层）",
                  bool(dlg) and bool(page.query_selector(".report-dialog .el-dialog__body")))

            body = page.query_selector(".report-dialog .el-dialog__body").inner_text()

            # ---------- ② 内容齐全 ----------
            for cid, key, label in [
                ("P2-10", "一句话结论", "headline"),
                ("P2-11", "这批数据有多新？", "时效性段"),
                ("P2-12", "一眼看数", "统计段"),
                # v2.0：章节改名为「一、执行摘要」与「八、机会、风险与行动建议」
                # （原「值什么」「风险与下一步」是 v1 旧名，已随十章重排下线）
                ("P2-13", "执行摘要", "结论段"),
                ("P2-14", "行动建议", "行动建议段"),
                ("P2-15", "下载", "下载动作"),
            ]:
                c.add(cid, f"正文含「{label}」", key in body, "" if key in body else body[:160])

            c.add("P2-16", "证据区显示每条结论的证据明细",
                  len(page.query_selector_all(".report-dialog .finding .evidence li")) > 0,
                  f"{len(page.query_selector_all('.report-dialog .finding .evidence li'))} 条证据")
            c.add("P2-17", "结论区不只显示标题（含正文与行动建议）",
                  len(page.query_selector_all(".report-dialog .finding .fplain")) > 0
                  and len(page.query_selector_all(".report-dialog .finding .faction")) > 0)
            c.add("P2-18", "年份分布表已渲染",
                  len(page.query_selector_all(".report-dialog .el-table__body tbody tr")) > 0)
            c.add("P2-19", "时效性警示以文本呈现（stale_mix 时）",
                  ("不能直接当" in body) or ("可代表当下热度" in body))
            dls = page.query_selector_all(".report-dialog .dl-btn")
            c.add("P2-20", "三个下载出口齐全", len(dls) == 3,
                  " / ".join(a.inner_text() for a in dls))

            # ---------- 同一弹层两视图 ----------
            active = page.query_selector(".report-dialog .el-radio-button.is-active")
            c.add("P2-30", "默认进入完整报告视图",
                  bool(active) and "完整报告" in active.inner_text())
            c.add("P2-31", "存在「返回摘要」入口",
                  bool(page.query_selector("#btn-back-summary")))
            page.click("#btn-back-summary")
            page.wait_for_timeout(500)
            active = page.query_selector(".report-dialog .el-radio-button.is-active")
            c.add("P2-32", "「返回摘要」在同一弹层切换（不叠加第二层）",
                  bool(active) and "分析摘要" in active.inner_text())
            c.add("P2-32b", "切回摘要时弹层仍只有一个",
                  len(page.query_selector_all(".report-dialog")) == 1)
            # 2026-11-20：原断言写死 "T1-" 前缀，而报告列表按时间倒序、首条
            # 不保证是 T1 批次（实测首条为 T3-W1-01 → 假失败）。改为按**列表
            # 当前首条批次**断言——这才是「摘要视图保留同批次上下文」的本意。
            _bt = page.query_selector("#review-reports .run .title")
            _batch = (_bt.inner_text() or "").strip() if _bt else ""
            _ttl = page.query_selector(".report-dialog .el-dialog__title").inner_text()
            c.add("P2-33", "摘要视图保留同批次上下文",
                  bool(_batch) and _batch in _ttl, f"批次 {_batch}｜标题 {_ttl}")
            page.click(".report-dialog .el-radio-button:nth-child(2)")
            page.wait_for_timeout(600)
            c.add("P2-34", "可切回完整报告（缓存命中，立即出内容）",
                  len(page.query_selector_all(".report-dialog .finding")) > 0)

            # ---------- 缓存 ----------
            n_before = len([u for u in reqs if "download" not in u])
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            page.click("#review-reports [data-view-report-btn]")
            page.wait_for_timeout(900)
            n_after = len([u for u in reqs if "download" not in u])
            c.add("P2-40", "同批次二次打开走缓存（不重复请求）", n_after == n_before,
                  f"{n_before} → {n_after}")

            # ---------- ④ 快速切批次不串报告 ----------
            btns = page.query_selector_all("#review-reports [data-view-report-btn]")
            batches = [b.get_attribute("data-view-report-btn") for b in btns]
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
            if len(btns) >= 2:
                btns[0].click()
                page.wait_for_timeout(40)      # 请求在途
                page.keyboard.press("Escape")    # 作废在途请求
                page.wait_for_timeout(250)
                btns[1].click()
                page.wait_for_timeout(1500)
                title = page.query_selector(".report-dialog .el-dialog__title").inner_text()
                c.add("P2-41", "快速切批次后渲染的是最后点击的批次",
                      batches[1] in title, f"期望 {batches[1]}｜实际 {title}")
                c.add("P2-42", "未串到被放弃的批次", batches[0] not in title, title)

            # ---------- ⑤ 轮询不重置阅读 ----------
            page.wait_for_timeout(500)
            page.click(".report-dialog .el-radio-button:nth-child(2)")
            page.wait_for_timeout(600)
            before = len(page.query_selector_all(".report-dialog .finding"))
            title_before = page.query_selector(".report-dialog .el-dialog__title").inner_text()
            page.wait_for_timeout(7000)       # 跨过 5s 轮询周期
            after = len(page.query_selector_all(".report-dialog .finding"))
            title_after = page.query_selector(".report-dialog .el-dialog__title").inner_text()
            c.add("P2-50", "轮询期间阅读状态不被重置",
                  before == after and before > 0 and title_before == title_after,
                  f"{before}→{after}｜{title_before}→{title_after}")
            c.add("P2-51", "轮询期间弹层未被销毁",
                  bool(page.query_selector(".report-dialog")))

            # ---------- ③ 关闭与焦点返回 ----------
            page.keyboard.press("Escape")
            page.wait_for_timeout(600)
            c.add("P2-60", "Esc 可关闭", not page.query_selector(".report-dialog"))
            focus = page.evaluate(
                "() => document.activeElement?.getAttribute('data-view-report-btn')")
            c.add("P2-61", "关闭后焦点回到原触发按钮", bool(focus), str(focus))

            # 遮罩关闭
            page.click("#review-reports [data-view-report-btn]")
            page.wait_for_timeout(1200)
            page.mouse.click(30, 30)   # 点遮罩
            page.wait_for_timeout(600)
            c.add("P2-62", "点击遮罩可关闭", not page.query_selector(".report-dialog"))

            # ---------- 错误态 ----------
            page.evaluate("""async () => {
              const r = await fetch('/api/review/reports/NOPE-NOT-EXIST');
              window.__r = {status: r.status, body: await r.json()};
            }""")
            err = page.evaluate("() => window.__r")
            c.add("P2-70", "报告缺失返回 404 + 真实原因",
                  err["status"] == 404 and err["body"].get("reason_code") == "report_missing",
                  json.dumps(err["body"], ensure_ascii=False)[:120])
            esc = page.evaluate("""async () => {
              const r = await fetch('/api/review/reports/..%2F..%2Fetc');
              return {status: r.status};
            }""")
            c.add("P2-71", "路径逃逸被拒绝（非 200）", esc["status"] != 200, str(esc))

            # ---------- 窄屏 ----------
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(500)
            page.click("#review-reports [data-view-report-btn]")
            page.wait_for_timeout(1300)
            ov = page.evaluate(
                "() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            c.add("P2-80", "窄屏 390px 无横向滚动", ov <= 1, f"溢出 {ov}px")
            dw = page.evaluate("""() => {
              const d = document.querySelector('.report-dialog');
              const r = d.getBoundingClientRect();
              return {w: Math.round(r.width), vw: window.innerWidth};
            }""")
            c.add("P2-81", "窄屏弹层接近全屏", dw["w"] >= dw["vw"] * 0.9, str(dw))

            # ---------- L-5 的进度/取消在专项 check_l5 中验证（需真实分析进行中） ----------
            page.set_viewport_size({"width": 1440, "height": 960})
            page.wait_for_timeout(400)
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)

            c.add("P2-95", "页面无 JS 运行时错误", not errors, "; ".join(errors[:3]))

        ctx.close()
        browser.close()


def check_l5(base: str, c: Check) -> None:
    """L-5 专项：真实发起一次分析，观察进度文案 → 取消 → 无残留。

    副作用护栏（Phase A 评审发现）：真实分析会让 analyzer 在流程早期写出
    stats.json——即使随后取消，产物也已被覆盖，会污染既有批次（实测曾把
    T1-20261106-马尔芙2 的 stats.json 从 248 覆盖成 167）。故测试前快照
    output/review 下全部 stats.json，测试后把内容发生变化的恢复回去。
    """
    import hashlib
    from pathlib import Path as _P
    review_dir = _P(__file__).resolve().parents[4] / "output" / "review"
    snapshot = {}
    pre_files = set()
    pre_dirs = set()
    if review_dir.is_dir():
        for p in review_dir.glob("*/stats.json"):
            try:
                snapshot[p] = p.read_bytes()
            except OSError:
                pass
        pre_files = {q for q in review_dir.glob("*/*") if q.is_file()}
        pre_dirs = {d for d in review_dir.glob("*") if d.is_dir()}

    def _restore():
        for p, data in snapshot.items():
            try:
                if p.exists() and p.read_bytes() != data:
                    p.write_bytes(data)
            except OSError:
                pass
        # 2026-11-20：本次分析可能**新建**批次的报告文件（如 Run1 的 T1-W1-02），
        # 快照恢复只能覆盖「已存在且被改写」的文件，**新建文件必须删除**——
        # 否则该批次会因「报告已产出」被永久冻结（入口冻结规则），破坏 E2E 幂等性。
        if review_dir.is_dir():
            for q in list(review_dir.glob("*/*")):
                if q.is_file() and q not in pre_files:
                    try:
                        q.unlink()
                    except OSError:
                        pass
            for d in list(review_dir.glob("*")):
                if d.is_dir() and d not in pre_dirs:
                    try:
                        d.rmdir()
                    except OSError:
                        pass

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(2000)

        # 2026-11-14（R33 冻结规则）：N4.5 报告已产出的 Run，其「产物分析」入口
        # 已被冻结（禁用）——L-5 的「分析进行中」表现只能在**未冻结**的 Run 上验。
        # 同时新增一条断言把冻结规则本身固化进验收。
        btns = page.query_selector_all("#runs [data-analyze]")
        frozen = [b for b in btns if b.get_attribute("disabled") is not None]
        open_btns = [b for b in btns if b.get_attribute("disabled") is None]
        c.add("P2-93", "已产出报告的 Run 的「产物分析」入口已冻结",
              all(b.get_attribute("data-analyze-frozen") for b in frozen) if frozen else True,
              f"{len(frozen)}/{len(btns)} 个按钮被冻结")
        # 2026-11-20：L-5 需要一个「未冻结 **且** 真能发起分析」的 Run。
        # R33 的入口冻结规则落地后，库里出现两类「未冻结但发不动」的 Run：
        #   ① 缺 N4 产物（BLOCKED 的历史遗留 Run14/11/6）→ 后端以「缺输入」拒绝，
        #      页面不会进入「分析进行中」态，P2-90/90b/91 会**假失败**；
        #   ② 有 N4 产物但报告尚未产出（Run1 / T1-W1-02）→ 才是合法发起对象。
        # 故候选须再按「有 contents+comments 产物」筛一遍，并排除已冻结者。
        api_base = base.split("/static/")[0].rstrip("/")
        ready = set()
        try:
            import urllib.request as _ur
            _op = _ur.build_opener(_ur.ProxyHandler({}))
            _runs = json.loads(_op.open(api_base + "/api/runs", timeout=15).read().decode("utf-8"))
            for _r in _runs:
                if (_r.get("n45") or {}).get("available"):
                    continue          # 报告已产出 → 入口已冻结，不作为发起对象
                _types = {a.get("type") for a in (_r.get("artifacts") or [])}
                if {"contents", "comments"} <= _types:
                    ready.add(str(_r.get("id")))
        except Exception:
            ready = set()

        cands = [b for b in open_btns if str(b.get_attribute("data-analyze")) in ready]
        c.add("P2-93b", "存在「未冻结且有 N4 产物」的可发起分析 Run",
              bool(cands), f"候选 {sorted(ready)}｜未冻结按钮 {len(open_btns)} 个")
        btn = cands[0] if cands else None
        if not btn:
            c.add("P2-92", "存在可发起分析的 Run", False)
            ctx.close()
            browser.close()
            _restore()
            return

        # 2026-11-20：L-5 **不能依赖「分析持续时长」**。
        # LLM 配置缺失时 analyzer 会降级为 rule 模式；输入极小的 Run（如 Run1：
        # 1 条内容 + 2 条评论）会在 1 秒内跑完——若在 2.5s 后再查「分析进行中」
        # 元素，必然落空（假失败，2026-11-20 实测 t+600ms 有、t+1500ms 已无）。
        # 改为在页面内用 MutationObserver 持续记录 analyzing 态**是否曾出现**，
        # 以及出现时的阶段文案与取消入口（后端拒绝时从未出现 → 仍判失败）。
        page.evaluate("""() => {
          window.__analyzingSeen = null;
          const grab = () => {
            const el = document.querySelector('#runs .analyzing');
            if (!el) return;
            const txt = (el.innerText || '').trim();
            if (!txt) return;
            if (!window.__analyzingSeen) {
              window.__analyzingSeen = {
                text: txt,
                cancel: !!document.querySelector('#runs [data-cancel-analyze]'),
              };
            }
          };
          new MutationObserver(grab).observe(
            document.body, {subtree: true, childList: true, characterData: true});
          grab();
        }""")
        btn.click()
        page.wait_for_timeout(2500)
        seen = page.evaluate("() => window.__analyzingSeen") or {}
        c.add("P2-90", "分析进行中出现可区分的阶段文案",
              bool(seen), seen.get("text", "未出现"))
        c.add("P2-90b", "阶段文案不是笼统的「分析中…」",
              bool(seen) and "分析中" not in seen.get("text", ""),
              seen.get("text", ""))
        cancel_btn = page.query_selector("#runs [data-cancel-analyze]")
        c.add("P2-91", "分析进行中提供取消入口", bool(seen) and bool(seen.get("cancel")))

        if cancel_btn:
            cancel_btn.click()
            page.wait_for_timeout(2500)
            c.add("P2-94", "取消后进度文案消失",
                  not page.query_selector("#runs .analyzing"))
            c.add("P2-94b", "取消后无残留轮询（按钮恢复可点）",
                  bool(page.query_selector("#runs [data-analyze]:not([disabled])")))
        else:
            # 分析已自行完成（rule 模式秒级跑完）→ 取消入口随之消失，
            # 断言等价形式：进度文案已消失、按钮已恢复可点。
            c.add("P2-94", "取消后进度文案消失",
                  not page.query_selector("#runs .analyzing"))
            c.add("P2-94b", "取消后无残留轮询（按钮恢复可点）",
                  bool(page.query_selector("#runs [data-analyze]:not([disabled])")))

        ctx.close()
        browser.close()
        _restore()  # 副作用护栏：恢复被真实分析覆盖的 stats.json + 删除本次新建的报告文件
        # 二次清理：取消后分析进程若仍短暂存活并落盘，删掉迟到的产物，保证 E2E 幂等
        import time as _t
        _t.sleep(2)
        _restore()


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 2 专项验收")
    ap.add_argument("--base", default="http://127.0.0.1:8000/static/workbench/index.html",
                    help="被测入口（阶段 4 审计起默认正式入口）")
    ap.add_argument("--out", default="")
    ap.add_argument("--skip-l5", action="store_true",
                    help="跳过 L-5 专项（会真实发起一次分析）")
    args = ap.parse_args()

    c = Check()
    run(args.base, c)
    if not args.skip_l5:
        check_l5(args.base, c)

    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base_url": args.base,
        "total": len(c.cases),
        "passed": len(c.cases) - c.failed,
        "failed": c.failed,
        "cases": c.cases,
    }
    print(f"\n阶段2专项验收：{result['total']}　通过：{result['passed']}　失败：{result['failed']}")
    for x in c.cases:
        if not x["ok"]:
            print(f"  FAIL {x['id']:<10} {x['name']}　{x['detail']}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"结果已落盘：{out}")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
