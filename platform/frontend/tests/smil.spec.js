/**
 * 阶段 3 单测：SMIL 导读生成器与宿主（方案 §8.3「组件单测」层）。
 *
 * 覆盖：
 *   - 生成器：唯一 ID 前缀、750 画布、字体栈、单一主时间轴、静态首帧完整、
 *     数据同源（不另算数字）、空数据降级；
 *   - 宿主清洗：去脚本 / 事件属性 / 外链 / foreignObject、尺寸校验、
 *     无障碍补全、ID 重复检测、失败时给出真实错误而非空图。
 */
import { describe, expect, it } from 'vitest'
import {
  buildReportSummaryGraphic,
  buildSequentialFlowGraphic,
  buildContinuousLoopGraphic,
  collectSvgIds,
  svgIdPrefix,
  CANVAS_WIDTH,
  MAIN_Timeline_MS,
  AMBIENT_MS,
  FONT_STACK,
} from '../src/utils/smilGraphic'

/** 与真实批次同构的详情夹具。 */
function makeDetail(over = {}) {
  const stats = {
    n_contents: 248,
    n_comments: 1864,
    date_from: '2021-01-07',
    date_to: '2026-11-05',
    date_year_span: 5,
    year_dist: { 2021: 4, 2022: 6, 2023: 8, 2024: 11, 2025: 33, 2026: 186 },
    n_recent_90d: 128,
    n_older_90d: 120,
    older_ratio: 0.4839,
    stale_mix: true,
    ...(over.stats || {}),
  }
  return {
    batch: 'T1-20261106-马尔芙2',
    ok: true,
    meta: { generated_at: '2026-11-07T10:00:00', mode: 'llm', model: 'M', fallback_reason: '' },
    stats,
    stage1: { contents: {}, comments: {} },
    stage2: {
      headline: '需求仍在增长，值得继续做',
      findings: [{ title: '热度还在上升' }, { title: '头部拉高整体' }],
      risks: [],
      next_steps: [],
      ...(over.stage2 || {}),
    },
    validation: { verified: 2, unverified: 0, error: 0, ...(over.validation || {}) },
    // v2.0：导读元信息（主题标题 / 精华 / 价值判断）
    report: {
      report_title: '需求仍在增长，值得继续做',
      report_highlights: ['精华一：头部十条拿走四成赞', '精华二：评论里只有 5% 在提需求'],
      report_value: '能用来判断要不要继续投这个题材；不能用来判断全平台市场规模。',
      report_scale: '248 条作品 · 1,864 条评论',
      ...(over.report || {}),
    },
    summary: over.summary || [],
    freshness: {
      date_from: stats.date_from,
      date_to: stats.date_to,
      date_year_span: stats.date_year_span,
      // 后端已分组的年份分布（前端只取 count 画点，不重算占比）
      years: Object.entries(stats.year_dist || {}).sort().map(([year, count]) => ({
        year,
        count,
        ratio: count / Math.max(1, Object.values(stats.year_dist || {}).reduce((a, b) => a + b, 0)),
      })),
      n_recent_90d: stats.n_recent_90d,
      n_older_90d: stats.n_older_90d,
      older_ratio: stats.older_ratio,
      stale_mix: stats.stale_mix,
      warning: '',
      note: '',
      ...(over.freshness || {}),
    },
    downloads: [],
  }
}

describe('阶段 4 · 其余展示型信息图模板（顺序 / 闭环）', () => {
  it('顺序流程图沿用统一画布、字体、8s 主时间轴与唯一 ID', () => {
    const r = buildSequentialFlowGraphic({
      batch: 'T1-flow',
      title: 'T1 五步链路',
      subtitle: '按业务步骤阅读',
      nodes: [
        { title: '确认参数', desc: '建 Run 前置' },
        { title: '台账登记', desc: 'N0 先登记' },
        { title: '启动采集', desc: 'N3 下发计划' },
        { title: '接受产物', desc: 'N4 注册闭环' },
      ],
      conclusion: '先登记、再采集、最后接受产物。',
    })
    expect(r.svg).toMatch(/viewBox="0 0 750 \d+"/)
    expect(r.svg).toContain(`font-family="${FONT_STACK}"`)
    expect(r.svg).toContain(`dur="${MAIN_Timeline_MS / 1000}s"`)
    expect(r.svg).not.toMatch(/<script|foreignObject|<image/i)
    expect(r.svg).toContain('确认参数')
    expect(r.svg).toContain('先登记、再采集、最后接受产物。')
    const { duplicates } = collectSvgIds(r.svg)
    expect(duplicates).toEqual([])
    expect(r.idPrefix).toContain('flow')
  })

  it('顺序流程图 ≥4 节点转竖排，节点文字不溢出卡片（阶段 5 版式修正）', () => {
    const r = buildSequentialFlowGraphic({
      batch: 'T1-flow-v',
      nodes: [
        { title: '确认参数', desc: '填关键词与条数' },
        { title: '台账登记', desc: '先登记再跑' },
        { title: '启动采集', desc: '浏览器与登录态预检' },
        { title: '执行与收产物', desc: '跑命令后收产物' },
        { title: '产物登记', desc: '平台自动登记' },
      ],
    })
    const rects = [...r.svg.matchAll(/<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"/g)]
      .map((m) => ({ x: +m[1], y: +m[2], w: +m[3], h: +m[4] }))
    const card = rects.find((c) => c.w > 600 && c.h === 72)
    expect(card).toBeTruthy()
    const titles = [...r.svg.matchAll(/<text x="(\d+)" y="(\d+)"[^>]*font-size="22"[^>]*>([^<]*)</g)]
      .map((m) => ({ x: +m[1], y: +m[2], text: m[3] }))
      // 标题 = 起点落在卡片内部的 22 号字（副标题在卡片外、x 更左）
      .filter((t) => t.text && !/^\d+$/.test(t.text) && t.x > card.x)
    expect(titles.length).toBeGreaterThanOrEqual(5)
    for (const t of titles) {
      expect(t.x).toBeGreaterThan(card.x)
      expect(t.x + t.text.length * 22).toBeLessThan(card.x + card.w)
    }
  })

  it('顺序流程图静态首帧完整（去动画后节点和结论仍在）', () => {
    const r = buildSequentialFlowGraphic({
      batch: 'T1-flow',
      nodes: [
        { title: '确认参数', desc: '建 Run 前置' },
        { title: '台账登记', desc: 'N0 先登记' },
        { title: '启动采集', desc: 'N3 下发计划' },
      ],
      conclusion: '四步即可闭环。',
    })
    const stripped = r.svg.replace(/<(animate|animateMotion|animateTransform)\b[^>]*\/>/g, '')
    expect(stripped).toContain('确认参数')
    expect(stripped).toContain('台账登记')
    expect(stripped).toContain('启动采集')
    expect(stripped).toContain('四步即可闭环。')
  })

  it('持续闭环图为闭合路径、3–4 阶段、唯一 ID 且主周期不跳变', () => {
    const r = buildContinuousLoopGraphic({
      batch: 'N45-loop',
      title: '分析闭环',
      subtitle: '反馈进入下一轮',
      center: '报告结论',
      stages: [
        { title: '采集', desc: '产物入库' },
        { title: '分析', desc: '两段式报告' },
        { title: '决策', desc: '人工确认' },
        { title: '复跑', desc: '回到采集' },
      ],
      feedback: '结论反馈到下一轮关键词与选片。',
    })
    expect(r.svg).toContain(' Z"')
    expect(r.svg).toContain('分析')
    expect(r.svg).toContain('决策')
    expect(r.svg).toContain('结论反馈到下一轮关键词与选片。')
    expect(r.svg).toContain(`dur="${MAIN_Timeline_MS / 1000}s"`)
    expect(r.svg).not.toMatch(/<script|foreignObject|<image/i)
    const { duplicates } = collectSvgIds(r.svg)
    expect(duplicates).toEqual([])
    expect(r.idPrefix).toContain('loop')
  })

  it('超出推荐节点数时如实 warning，不静默截断', () => {
    const flow = buildSequentialFlowGraphic({
      batch: 'overflow',
      nodes: Array.from({ length: 6 }, (_, i) => ({ title: `步骤${i + 1}`, desc: '' })),
    })
    expect(flow.warnings.some((w) => w.includes('超过 5 个'))).toBe(true)
    const loop = buildContinuousLoopGraphic({
      batch: 'overflow',
      stages: Array.from({ length: 5 }, (_, i) => ({ title: `阶段${i + 1}`, desc: '' })),
    })
    expect(loop.warnings.some((w) => w.includes('超过 4 个'))).toBe(true)
  })
})

describe('smilGraphic · 生成器', () => {
  it('ID 前缀含批次标识与图类型，且不同批次不撞', () => {
    const a = svgIdPrefix('T1-20261106-马尔芙2', 'overview')
    const b = svgIdPrefix('T1-20261107-另一个', 'overview')
    const c = svgIdPrefix('T1-20261106-马尔芙2', 'flow')
    expect(a).not.toBe(b)
    expect(a).not.toBe(c)
    expect(a).toContain('overview')
    // 中文等非法 ID 字符被安全化
    expect(a).toMatch(/^[A-Za-z0-9_-]+$/)
  })

  it('同一批次同图类型前缀稳定（可重复生成）', () => {
    expect(svgIdPrefix('B1', 'overview')).toBe(svgIdPrefix('B1', 'overview'))
  })

  it('画布为 750 逻辑宽度并带 viewBox（v2.0：高度随精华条数变化）', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    expect(svg).toContain(`width="${CANVAS_WIDTH}"`)
    expect(svg).toMatch(/viewBox="0 0 750 \d+"/)
    expect(svg).toContain('preserveAspectRatio="xMidYMid meet"')
  })

  it('使用统一字体栈', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    expect(svg).toContain(`font-family="${FONT_STACK}"`)
  })

  it('v2.0：导读只剩环境呼吸动画（年份趋势轴已移除）', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    const durs = [...svg.matchAll(/dur="([^"]+)"/g)].map((m) => m[1])
    expect(durs.length).toBeGreaterThan(0)
    const main = durs.filter((d) => d === `${MAIN_Timeline_MS / 1000}s`)
    const ambient = durs.filter((d) => {
      const sec = parseFloat(d)
      return sec >= 2.4 && sec <= 4
    })
    // v2.0：年份趋势轴（唯一的主时间轴）已移除 → 只剩环境呼吸，
    // 且环境呼吸必须是 2.4–4 秒；不得出现 >8s 的动画（那会变成第二条主时间轴）
    expect(main.length).toBe(0)
    expect(ambient.length).toBeGreaterThan(0)
    expect(durs.every((d) => parseFloat(d) <= 8)).toBe(true)
  })

  it('所有动画 repeatCount=indefinite（无限循环）', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    const tags = [...svg.matchAll(/<(animate|animateMotion|animateTransform)\b[^>]*>/g)].map((m) => m[0])
    expect(tags.length).toBeGreaterThan(0)
    for (const t of tags) expect(t).toContain('repeatCount="indefinite"')
  })

  it('不使用事件触发与脚本', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    expect(svg).not.toMatch(/begin="(click|mouse|touch)/)
    expect(svg).not.toMatch(/<script/i)
    expect(svg).not.toMatch(/foreignObject/i)
    expect(svg).not.toMatch(/<image/i)
  })

  it('静态首帧完整——去动画后关键信息仍在', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    // 去掉全部动画元素后，标题、三个指标、趋势线仍在
    const stripped = svg.replace(/<(animate|animateMotion|animateTransform)\b[^>]*\/>/g, '')
    expect(stripped).toContain('248')
    expect(stripped).toContain('1,864')
    // v2.0：导读呈现「主题标题 + 精华 + 价值判断」，**不再按年份分布**
    expect(stripped).toContain('这份报告的精华')
    expect(stripped).toContain('这份报告能用来做什么决定')
    expect(stripped).not.toContain('按年分布')
  })

  it('数据同源——图内数字与 stats 一致，不另算', () => {
    const d = makeDetail()
    const { svg } = buildReportSummaryGraphic(d)
    expect(svg).toContain('248')       // n_contents
    expect(svg).toContain('1,864')     // n_comments
    // v2.0：导读不再呈现年份分布与时效性数字（128 / 120 / 48%）
    expect(svg).not.toContain('128')
    expect(svg).not.toContain('120')
    expect(svg).not.toContain('48%')
  })

  it('无障碍：role=img + 非空 aria-label + title', () => {
    const { svg, ariaLabel } = buildReportSummaryGraphic(makeDetail())
    expect(svg).toContain('role="img"')
    expect(svg).toContain('<title>')
    expect(ariaLabel.length).toBeGreaterThan(10)
    expect(svg).toContain('aria-label=')
  })

  it('ID 唯一且带前缀（图内不重复）', () => {
    const { svg } = buildReportSummaryGraphic(makeDetail())
    const { ids, duplicates } = collectSvgIds(svg)
    expect(duplicates).toEqual([])
    expect(ids.length).toBeGreaterThan(0)
    const p = svgIdPrefix('T1-20261106-马尔芙2', 'overview')
    for (const id of ids) expect(id.startsWith(p)).toBe(true)
  })

  it('v2.0：导读**取消按年份分布**（两种时效性情形都不再出现在导读里）', () => {
    const stale = buildReportSummaryGraphic(makeDetail())
    expect(stale.svg).not.toContain('按年分布')
    expect(stale.svg).not.toContain('判当下热度只看近 90 天')
    expect(stale.svg).not.toContain('可代表当下热度')
    const fresh = buildReportSummaryGraphic(
      makeDetail({
        stats: {
          year_dist: { 2026: 30 },
          n_recent_90d: 30,
          n_older_90d: 0,
          older_ratio: 0,
          stale_mix: false,
        },
        freshness: { stale_mix: false, n_recent_90d: 30, n_older_90d: 0, older_ratio: 0 },
      }),
    )
    expect(fresh.svg).not.toContain('按年分布')
    expect(fresh.svg).not.toContain('近 90 天')
  })

  it('空数据降级——不崩溃且给出 warnings', () => {
    const r = buildReportSummaryGraphic({
      batch: 'B-EMPTY',
      stats: {},
      stage2: { findings: [] },
      validation: {},
      freshness: {},
    })
    expect(r.svg).toContain('<svg')
    expect(r.warnings.length).toBeGreaterThan(0)
  })

  it('v2.0：没有年份数据时导读照常出图，不再出现年份空态', () => {
    const r = buildReportSummaryGraphic({
      batch: 'B-NO-TIME',
      stats: { n_contents: 290, n_comments: 2810 },
      stage2: { findings: [{ title: 'x' }] },
      validation: { verified: 4, unverified: 0, error: 0 },
      freshness: {},   // 老批次：无时间分布字段
    })
    expect(r.svg).toContain('<svg')
    expect(r.svg).not.toContain('本批次无年份分布数据')
    expect(r.svg).not.toContain('按年分布')
    expect(r.svg).not.toContain('可代表当下热度')
  })

  it('null 详情不崩溃', () => {
    const r = buildReportSummaryGraphic(null)
    expect(typeof r.svg).toBe('string')
  })
})
