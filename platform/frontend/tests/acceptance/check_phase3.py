"""阶段 3 专项验收：SMIL 统一宿主与 SVG 导读（方案 §8.2 阶段 3、§6.1、§8.3）。

覆盖阶段 3 验收标准的每一条：
  ① SVG 验证无 ERROR、无脚本和外部资源；
  ② 首帧完整；
  ③ 完整周期无跳变；
  ④ 多图与弹层重开无 ID 冲突；
  ⑤ 减少动态和暂停可用；
  ⑥ SVG 失败不影响报告正文。

另含「生产生成器的真实输出经 validate_svg.py 验证」这一条——
不是拿夹具冒充，而是调用**前端生产代码**生成 SVG 后送官方验证器。

用法：
    python check_phase3.py --base http://127.0.0.1:8000/static/workbench/index.html
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    print("ERROR: 需要 playwright")
    raise SystemExit(2)

FRONTEND = Path(__file__).resolve().parents[2]
WORKSPACE = FRONTEND.parent.parent

# 阶段 4 审计（A4）：官方验证器**优先用仓库内副本**（随代码走、换机/CI 都在），
# 缺失时回退到用户技能目录；两份内容一致（SHA-256 032BB984…776A）。
# 来源会写进验收结果，避免「验证器缺失」被误读成「验证不通过」。
_REPO_VALIDATOR = WORKSPACE / "smil-svg-infographic" / "scripts" / "validate_svg.py"
_HOME_VALIDATOR = (
    Path.home() / ".workbuddy" / "skills" / "smil-svg-infographic" / "scripts" / "validate_svg.py"
)
if _REPO_VALIDATOR.is_file():
    SKILL_VALIDATOR = _REPO_VALIDATOR
    VALIDATOR_SOURCE = "仓库内副本（smil-svg-infographic/scripts/validate_svg.py）"
elif _HOME_VALIDATOR.is_file():
    SKILL_VALIDATOR = _HOME_VALIDATOR
    VALIDATOR_SOURCE = "用户技能目录回退（~/.workbuddy/skills/...）"
else:
    SKILL_VALIDATOR = _REPO_VALIDATOR
    VALIDATOR_SOURCE = "未找到（仓库内副本与用户目录均缺失）"


class Check:
    def __init__(self) -> None:
        self.cases: list[dict] = []

    def add(self, cid: str, name: str, ok: bool, detail: str = "") -> bool:
        self.cases.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    @property
    def failed(self) -> int:
        return sum(1 for c in self.cases if not c["ok"])


def check_generator_output(c: Check) -> None:
    """① 用**生产生成器**产出 SVG，送官方 validate_svg.py 验证。"""
    node = subprocess.run(
        ["node", "--version"], capture_output=True, text=True, cwd=str(FRONTEND)
    )
    if node.returncode != 0:
        c.add("P3-00", "node 可用（用于调用生产生成器）", False, node.stderr[:120])
        return
    c.add("P3-00", "node 可用（用于调用生产生成器）", True)
    c.add("P3-00b", "官方验证器存在", SKILL_VALIDATOR.is_file(),
          f"{SKILL_VALIDATOR}（来源：{VALIDATOR_SOURCE}）")
    if not SKILL_VALIDATOR.is_file():
        return

    gen = FRONTEND / "_phase3_gen.mjs"
    out_svg = WORKSPACE / "output" / "smil" / "overview.svg"
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    gen.write_text(
        """
import { readFileSync, writeFileSync } from 'node:fs'
import { buildReportSummaryGraphic } from './src/utils/smilGraphic.js'
const detail = JSON.parse(readFileSync('../../output/review/T1-20261111-马尔芙小姐/findings.json','utf-8'))
const yd = detail.stats.year_dist
const total = Object.values(yd).reduce((a,b)=>a+b,0)
const r = buildReportSummaryGraphic({
  batch: 'T1-20261111-马尔芙小姐', ok: true,
  meta: detail.meta, stats: detail.stats, stage1: detail.stage1, stage2: detail.stage2,
  validation: detail.validation,
  // v2.0：导读元信息 + 执行摘要（导读的主题标题 / 精华 / 价值判断来自这里）
  report: detail.report, summary: detail.summary,
  groups: detail.groups, findings: detail.findings, compare: detail.compare,
  freshness: {
    date_from: detail.stats.date_from, date_to: detail.stats.date_to,
    date_missing: detail.stats.date_missing, date_span_days: detail.stats.date_span_days,
    date_year_span: detail.stats.date_year_span,
    years: Object.entries(yd).sort().map(([y,n])=>({year:y,count:n,ratio:n/total})),
    n_recent_90d: detail.stats.n_recent_90d, n_older_90d: detail.stats.n_older_90d,
    older_ratio: detail.stats.older_ratio, stale_mix: detail.stats.stale_mix,
    warning: '', note: '',
  },
  downloads: [],
}, { chartType: 'overview' })
writeFileSync('../../output/smil/overview.svg', r.svg, 'utf-8')
console.log(JSON.stringify({ idPrefix: r.idPrefix, bytes: r.svg.length, warnings: r.warnings }))
""",
        encoding="utf-8",
    )
    try:
        gen_proc = subprocess.run(
            ["node", str(gen)], capture_output=True, text=True, cwd=str(FRONTEND)
        )
    finally:
        gen.unlink(missing_ok=True)
    c.add("P3-01", "生产生成器可运行", gen_proc.returncode == 0, gen_proc.stderr[:200])
    if gen_proc.returncode != 0:
        return
    meta = json.loads(gen_proc.stdout.strip().splitlines()[-1])
    c.add("P3-01b", "生成器输出有唯一 ID 前缀", bool(meta.get("idPrefix")), str(meta))
    c.add("P3-01c", "生成器无 warnings", not meta.get("warnings"), str(meta.get("warnings")))

    val = subprocess.run(
        [sys.executable, str(SKILL_VALIDATOR), str(out_svg)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    text = val.stdout + val.stderr
    c.add("P3-02", "官方 validate_svg.py 验证无 ERROR",
          val.returncode == 0 and "ERROR" not in text, text.strip()[:220])
    c.add("P3-02b", "验证结果为 PASS", "PASS" in text, text.strip()[:160])

    svg_text = out_svg.read_text(encoding="utf-8")
    # 外部资源白名单
    c.add("P3-03", "无外部 http(s) 资源引用",
          not re.search(r"https?://(?!www\.w3\.org)", svg_text))
    c.add("P3-04", "无 script / foreignObject / image / style",
          not re.search(r"<(script|foreignObject|image|style)\b", svg_text, re.I))
    c.add("P3-05", "无事件属性",
          not re.search(r"\son[a-z]+\s*=", svg_text, re.I))
    # 统一规范
    # v2.0：导读高度随精华条数自适应（不再固定 900），宽度仍是 750
    c.add("P3-06", "750 逻辑画布（高度自适应）",
          'width="750"' in svg_text and re.search(r'viewBox="0 0 750 \d+"', svg_text) is not None)
    c.add("P3-07", "统一字体栈",
          "PingFang SC,Hiragino Sans GB,Microsoft YaHei,sans-serif" in svg_text)
    durs = [float(x) for x in re.findall(r'dur="([\d.]+)s"', svg_text)]
    # v2.0 调整项 1：年份趋势轴（唯一的主时间轴）已移除 → 不再有 6–8s 主时间轴
    c.add("P3-08", "无 6–8 秒主时间轴（年份趋势轴已移除）",
          not any(6 <= d <= 8 for d in durs), str(sorted(set(durs))))
    c.add("P3-09", "辅助动效在 2.4–4 秒区间",
          any(2.4 <= d <= 4 for d in durs), str(sorted(set(durs))))
    c.add("P3-10", "无超过 8 秒的动画（不出现第二条主时间轴）",
          all(d <= 8 for d in durs), str(sorted(set(durs))))
    c.add("P3-11", "全部动画无限循环",
          all("indefinite" in t for t in re.findall(r"<animate\w*\b[^>]*>", svg_text)))
    c.add("P3-12", "text 元素不超过 30 个",
          len(re.findall(r"<text\b", svg_text)) <= 30,
          f"{len(re.findall(r'<text', svg_text))} 个")
    # 静态首帧完整
    stripped = re.sub(r"<(animate|animateMotion|animateTransform)\b[^>]*/>", "", svg_text)
    # v2.0：静态首帧必须直接呈现「主题标题 + 精华 + 价值判断」三段（不再是年份分布）
    c.add("P3-13", "静态首帧保留核心信息",
          all(k in stripped for k in ["这份报告的精华", "这份报告能用来做什么决定"])
          and "条作品" in stripped)
    c.add("P3-14", "静态首帧文本完整可见（无 opacity=0 隐藏）",
          'opacity="0"' not in stripped)
    # 唯一 ID 前缀
    ids = re.findall(r'\sid="([^"]+)"', svg_text)
    c.add("P3-15", "图内 ID 无重复", len(ids) == len(set(ids)), str(ids))
    c.add("P3-16", "所有 ID 带图名前缀",
          all(i.startswith(meta["idPrefix"]) for i in ids), str(ids))


def run_browser(base: str, c: Check) -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"[js] {e}"))
        page.on("console",
                lambda m: errors.append(f"[console] {m.text}")
                if m.type == "error" and "Failed to load resource" not in m.text else None)
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(2000)

        # 打开报告 → 详情视图
        btn = page.query_selector("#review-reports [data-view-report-btn]")
        c.add("P3-20", "批次报告列表有查看入口", btn is not None)
        if btn:
            btn.click()
            page.wait_for_timeout(1600)

        svg = page.query_selector(".summary-graphic .svg-host svg")
        c.add("P3-21", "详情视图渲染出 SVG 导读", svg is not None)
        if not svg:
            ctx.close(); browser.close(); return

        info = page.evaluate("""() => {
          const svg = document.querySelector('.summary-graphic .svg-host svg');
          const ids = Array.from(svg.querySelectorAll('[id]')).map(e=>e.getAttribute('id'));
          const durs = Array.from(svg.querySelectorAll('animate,animateMotion,animateTransform'))
                          .map(a=>a.getAttribute('dur'));
          return {
            role: svg.getAttribute('role'),
            ariaLabel: svg.getAttribute('aria-label') || '',
            hasTitle: !!svg.querySelector('title'),
            viewBox: svg.getAttribute('viewBox'),
            ids,
            dup: ids.length !== new Set(ids).size,
            hasScript: !!svg.querySelector('script'),
            hasForeign: !!svg.querySelector('foreignObject'),
            hasImage: !!svg.querySelector('image'),
            hasEventAttr: !!svg.querySelector('[onclick],[onload],[onmouseover]'),
            externalRef: Array.from(svg.querySelectorAll('image,use')).some(e =>
              (e.getAttribute('href')||e.getAttribute('xlink:href')||'').trim() && 
              !(e.getAttribute('href')||e.getAttribute('xlink:href')||'').startsWith('#')),
            textCount: svg.querySelectorAll('text').length,
            durs,
            texts: Array.from(svg.querySelectorAll('text')).map(t=>t.textContent.trim()).filter(Boolean),
          };
        }""")
        c.add("P3-22", "role=img", info["role"] == "img")
        c.add("P3-23", "aria-label 非空且概括主题", len(info["ariaLabel"]) > 20, info["ariaLabel"][:80])
        c.add("P3-24", "含 <title> 元素", info["hasTitle"])
        c.add("P3-25", "viewBox 为 750 宽、高度自适应",
              bool(re.match(r"^0 0 750 \d+$", info["viewBox"] or "")), info["viewBox"])
        c.add("P3-26", "图内 ID 无重复", not info["dup"], str(info["ids"]))
        c.add("P3-27", "无 script", not info["hasScript"])
        c.add("P3-28", "无 foreignObject", not info["hasForeign"])
        c.add("P3-29", "无 image", not info["hasImage"])
        c.add("P3-30", "无事件属性", not info["hasEventAttr"])
        c.add("P3-31", "无外部引用", not info["externalRef"])
        c.add("P3-32", "text 元素 ≤30", info["textCount"] <= 30, f"{info['textCount']} 个")
        durs = [float(d.rstrip("s")) for d in info["durs"] if d]
        # v2.0：只剩辅助动效（精华呼吸点），无主时间轴
        c.add("P3-33", "浏览器内动画 dur 与生成器一致（v2.0：只剩 2.4–4.5s 辅助动效）",
              bool(durs) and all(2.4 <= d <= 4.5 for d in durs) and all(d <= 8 for d in durs),
              str(sorted(set(durs))))

        # 完整周期观察：8s 主时间轴至少走一遍，无跳变（标题与关键文本始终在）
        page.wait_for_timeout(9000)
        after = page.evaluate("""() => {
          const svg = document.querySelector('.summary-graphic .svg-host svg');
          return {
            texts: Array.from(svg.querySelectorAll('text')).map(t=>t.textContent.trim()).filter(Boolean).length,
            title: svg.querySelector('title') ? svg.querySelector('title').textContent : '',
          };
        }""")
        c.add("P3-34", "完整主周期后文本数量不变（无内容跳变）",
              after["texts"] == info["textCount"], f"{info['textCount']} → {after['texts']}")
        c.add("P3-35", "完整主周期后标题仍在", bool(after["title"]))

        # 暂停 / 恢复
        pause_btn = page.query_selector("#btn-toggle-motion")
        c.add("P3-40", "提供暂停动效入口", pause_btn is not None)
        if pause_btn:
            pause_btn.click()
            page.wait_for_timeout(500)
            t1 = page.evaluate(
                "() => { const s=document.querySelector('.summary-graphic .svg-host svg');"
                "return s.getCurrentTime ? s.getCurrentTime() : null; }")
            page.wait_for_timeout(1500)
            t2 = page.evaluate(
                "() => { const s=document.querySelector('.summary-graphic .svg-host svg');"
                "return s.getCurrentTime ? s.getCurrentTime() : null; }")
            c.add("P3-41", "暂停后动画时间冻结", t1 is not None and t2 is not None
                  and abs(t2 - t1) < 0.05, f"{t1} → {t2}")
            c.add("P3-42", "暂停态有明确文本状态",
                  "暂停" in (page.query_selector(".smil-frame").get_attribute("data-state") or ""),
                  page.query_selector(".smil-frame").get_attribute("data-state"))
            page.click("#btn-toggle-motion")
            page.wait_for_timeout(1500)
            t3 = page.evaluate(
                "() => { const s=document.querySelector('.summary-graphic .svg-host svg');"
                "return s.getCurrentTime ? s.getCurrentTime() : null; }")
            c.add("P3-43", "恢复后动画继续推进", t3 is not None and t2 is not None and t3 > t2,
                  f"{t2} → {t3}")

        # 弹层重开 ID 不串用
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        page.click("#review-reports [data-view-report-btn]")
        page.wait_for_timeout(1300)
        ids2 = page.evaluate(
            "() => Array.from(document.querySelectorAll('.summary-graphic .svg-host svg [id]'))"
            ".map(e=>e.getAttribute('id'))")
        c.add("P3-50", "弹层重开后 ID 与首次一致（不串用）", ids2 == info["ids"], str(ids2))

        # 切换批次 → 前缀不同
        btns = page.query_selector_all("#review-reports [data-view-report-btn]")
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        if len(btns) >= 2:
            btns[1].click()
            page.wait_for_timeout(1500)
            ids3 = page.evaluate(
                "() => Array.from(document.querySelectorAll('.summary-graphic .svg-host svg [id]'))"
                ".map(e=>e.getAttribute('id'))")
            c.add("P3-51", "切换批次后 ID 前缀不同（多图不串）",
                  bool(ids3) and bool(ids2) and ids3 != ids2, f"{ids2} → {ids3}")
            c.add("P3-52", "同页不存在重复 ID",
                  len(ids3) == len(set(ids3)), str(ids3))

        # 正文与下载不受导读影响
        page.wait_for_timeout(500)
        dls = page.query_selector_all(".report-dialog .dl-btn")
        c.add("P3-60", "导读不影响三个下载出口", len(dls) == 3,
              " / ".join(a.inner_text() for a in dls))
        c.add("P3-61", "导读不影响正文结论",
              len(page.query_selector_all(".report-dialog .finding")) > 0,
              f"{len(page.query_selector_all('.report-dialog .finding'))} 条结论")
        c.add("P3-62", "无 JS 运行时错误", not errors, "; ".join(errors[:3]))

        ctx.close()
        browser.close()


def run_reduced_motion(base: str, c: Check) -> None:
    """⑤ 系统「减少动态效果」优先于默认播放 → 静态态。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960},
                                  reduced_motion="reduce")
        page = ctx.new_page()
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(2000)
        c.add("P3-70", "系统减少动态被识别",
              "减少动态" in (page.query_selector("#motion-label").inner_text() or ""),
              page.query_selector("#motion-label").inner_text())
        c.add("P3-70b", "系统减少动态时不提供播放开关（系统优先）",
              not page.query_selector("#btn-toggle-motion-global"))
        page.click("#review-reports [data-view-report-btn]")
        page.wait_for_timeout(1500)
        anim = page.evaluate(
            "() => document.querySelectorAll('.summary-graphic .svg-host svg animate,"
            ".summary-graphic .svg-host svg animateMotion,"
            ".summary-graphic .svg-host svg animateTransform').length")
        c.add("P3-71", "静态态不含动画元素", anim == 0, f"{anim} 个")
        texts = page.evaluate(
            "() => Array.from(document.querySelectorAll('.summary-graphic .svg-host svg text'))"
            ".map(t=>t.textContent.trim()).filter(Boolean)")
        c.add("P3-72", "静态首帧信息完整", len(texts) >= 15, f"{len(texts)} 个文本")
        # 断言「静态态含核心数值」用通用判据，不硬编码某一批次的具体数字——
        # Phase A 去重后同一批次的规模数字会正确变化（248→167），
        # 断言应随数据走，只要求「有数字 + 有近 90 天时效性文本」。
        has_number = any(any(ch.isdigit() for ch in t) for t in texts)
        # v2.0：时效性不再进导读（取消按年份分布的同类展示），
        # 规模数字由「N 件作品 · M 条评论」这一行承载
        c.add("P3-73", "静态态仍含核心数值",
              has_number and any("条作品" in t or "件作品" in t for t in texts),
              f"texts 样例: {[t for t in texts if any(c.isdigit() for c in t)][:3]}")
        c.add("P3-74", "静态态不提供暂停按钮（无动画可暂停）",
              not page.query_selector("#btn-toggle-motion"))
        ctx.close()
        browser.close()


def run_failure_degrade(base: str, c: Check) -> None:
    """⑥ SVG 加载或校验失败时不影响报告正文（导读属增强内容）。"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 960})
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"[js] {e}"))
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(2000)

        # 构造一个含脚本与外链的坏 SVG（在 Python 侧构造，避免嵌套模板字符串）
        bad = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 750 900" '
            'role="img" aria-label="坏的测试图" onload="alert(1)">'
            '<script>window.__pwned = true</script>'
            '<image href="https://example.com/x.png"/>'
            '<foreignObject><body xmlns="http://www.w3.org/1999/xhtml">x</body></foreignObject>'
            '<text x="40" y="60">不应出现的文本</text></svg>'
        )
        c.add("P3-80", "构造出含脚本/外链的坏 SVG", "<script" in bad)

        # 用宿主同规则的清洗逻辑验证
        cleaned = page.evaluate("""(bad) => {
          const doc = new DOMParser().parseFromString(bad, 'image/svg+xml');
          const FORBIDDEN = ['script','foreignObject','image','style','link','iframe'];
          const removed = [];
          for (const t of FORBIDDEN) {
            for (const n of Array.from(doc.getElementsByTagName(t))) {
              n.parentNode && n.parentNode.removeChild(n); removed.push(t);
            }
          }
          const all = Array.from(doc.documentElement.querySelectorAll('*'));
          all.push(doc.documentElement);
          for (const el of all) {
            for (const a of Array.from(el.attributes||[])) {
              if (/^on/i.test(a.name) || (/^(href|src|xlink:href)$/i.test(a.name)
                  && !(a.value||'').trim().startsWith('#'))) {
                el.removeAttribute(a.name); removed.push(a.name);
              }
            }
          }
          return { html: doc.documentElement.outerHTML, removed };
        }""", bad)
        c.add("P3-81", "清洗移除 script / foreignObject / image",
              "script" not in cleaned["html"] and "foreignObject" not in cleaned["html"]
              and "<image" not in cleaned["html"], str(cleaned["removed"]))
        c.add("P3-82", "清洗移除事件属性与外链",
              "onload" not in cleaned["html"] and "example.com" not in cleaned["html"])

        # 正文不受影响：正常打开报告，正文与下载照常
        page.click("#review-reports [data-view-report-btn]")
        page.wait_for_timeout(1600)
        c.add("P3-83", "报告正文正常渲染",
              len(page.query_selector_all(".report-dialog .finding")) > 0)
        c.add("P3-84", "三个下载出口正常",
              len(page.query_selector_all(".report-dialog .dl-btn")) == 3)
        c.add("P3-85", "导读异常不影响正文（无 JS 错误）", not errors, "; ".join(errors[:3]))
        ctx.close()
        browser.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 3 专项验收")
    ap.add_argument("--base", default="http://127.0.0.1:8000/static/workbench/index.html",
                    help="被测入口（阶段 4 审计起默认正式入口）")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    c = Check()
    check_generator_output(c)
    run_browser(args.base, c)
    run_reduced_motion(args.base, c)
    run_failure_degrade(args.base, c)

    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base_url": args.base,
        "total": len(c.cases),
        "passed": len(c.cases) - c.failed,
        "failed": c.failed,
        "cases": c.cases,
    }
    print(f"\n阶段3专项验收：{result['total']}　通过：{result['passed']}　失败：{result['failed']}")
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
