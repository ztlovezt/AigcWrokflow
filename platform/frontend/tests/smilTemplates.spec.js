/**
 * 阶段 5 单测：导读模板库（方案 §13.5 第 3 项）。
 *
 * 必测（对应模板库的硬约束）：
 *   ① 每个模板只读**同一份** detail，不读接口、不重算统计；
 *   ② 模板不新增伪阶段：阶段名只能来自既有业务定义
 *      （T1 五步 = 共享常量 FLOW_STEPS；闭环四段 = 采集/分析/确认/复用）；
 *   ③ detail 缺字段 → warnings 而非编造数字；
 *   ④ 各模板 ID 前缀互不相同（同页多图不串 ID），且带唯一前缀；
 *   ⑤ 未知模板 id 报错不静默兜底。
 */
import { describe, expect, it } from 'vitest'
import { TEMPLATES, templateById, renderTemplates } from '../src/utils/smilTemplates'
import { FLOW_STEPS } from '../src/constants/flowSteps'

function makeDetail(over = {}) {
  const stats = {
    n_contents: 290,
    n_comments: 2810,
    date_from: '2021-01-07',
    date_to: '2026-11-05',
    year_dist: { 2021: 4, 2025: 33, 2026: 186 },
    n_recent_90d: 128,
    n_older_90d: 120,
    older_ratio: 0.4839,
    stale_mix: true,
    ...(over.stats || {}),
  }
  return {
    batch: 'P1-batch-1104',
    ok: true,
    meta: { generated_at: '2026-11-08T00:00:00', mode: 'llm', model: 'M' },
    stats,
    stage1: { contents: {}, comments: {} },
    stage2: {
      headline: '值得继续做',
      findings: [{ title: '热度上升' }, { title: '头部拉高' }],
      risks: [],
      next_steps: ['先拆头部', '补齐数据'],
      ...(over.stage2 || {}),
    },
    validation: { verified: 4, unverified: 0, error: 0, ...(over.validation || {}) },
    freshness: {
      date_from: stats.date_from,
      date_to: stats.date_to,
      years: Object.entries(stats.year_dist).sort().map(([year, count]) => ({
        year,
        count,
        ratio: count / Math.max(1, Object.values(stats.year_dist).reduce((a, b) => a + b, 0)),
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

describe('smilTemplates · 模板库', () => {
  it('模板清单稳定：三类图各一，且 id 唯一', () => {
    expect(TEMPLATES.map((t) => t.id)).toEqual(['batch-overview', 't1-chain', 'analysis-loop'])
    expect(TEMPLATES.map((t) => t.kind)).toEqual(['data', 'flow', 'loop'])
    expect(new Set(TEMPLATES.map((t) => t.id)).size).toBe(TEMPLATES.length)
  })

  it('T1 链路模板的五步来自共享常量（不另写一套）', () => {
    expect(FLOW_STEPS).toHaveLength(5)
    const svg = templateById('t1-chain').build(makeDetail()).svg
    for (const s of FLOW_STEPS) expect(svg).toContain(s.short)
    expect(svg).toContain('台账登记')
    expect(svg).toContain('产物登记')
  })

  it('闭环模板的阶段名只在既有业务定义内（不造伪阶段）', () => {
    const allowed = ['采集', '分析', '确认', '复用']
    const svg = templateById('analysis-loop').build(makeDetail()).svg
    for (const a of allowed) expect(svg).toContain(a)
    // 不出现平台阶段编号或未定义阶段名
    expect(svg).not.toMatch(/\bN[0-9](\.\d)?\b/)
  })

  it('数值全部来自 detail（不另算）', () => {
    const svg = templateById('analysis-loop').build(makeDetail()).svg
    expect(svg).toContain('290')       // stats.n_contents
    expect(svg).toContain('2 条结论')   // stage2.findings.length
    expect(svg).toContain('4/4')       // validation
    expect(svg).toContain('2 条下一步')  // stage2.next_steps.length
  })

  it('detail 缺字段时给 warnings 而不是编造数字', () => {
    const r = renderTemplates({ batch: 'B-EMPTY', stats: {}, stage2: {}, validation: {} }, ['batch-overview'])
    expect(r.items).toHaveLength(1)
    expect(r.items[0].warnings.length).toBeGreaterThan(0)
  })

  it('renderTemplates 一次渲染全部模板且 ID 前缀互不相同', () => {
    const r = renderTemplates(makeDetail())
    expect(r.items).toHaveLength(TEMPLATES.length)
    const prefixes = r.items.map((i) => i.idPrefix)
    expect(new Set(prefixes).size).toBe(prefixes.length)
    for (const it of r.items) {
      expect(it.svg).toContain(`width="750"`)
      expect(it.svg).toContain('role="img"')
      expect(it.svg).not.toMatch(/<script|foreignObject|<image/i)
    }
  })

  it('未知模板 id 报错不静默兜底', () => {
    expect(templateById('no-such-template')).toBeNull()
    const r = renderTemplates(makeDetail(), ['no-such-template'])
    expect(r.items).toHaveLength(0)
    expect(r.warnings.join()).toContain('未知模板')
  })

  it('按 chartType 也能取到模板（命令行友好）', () => {
    expect(templateById('overview').id).toBe('batch-overview')
    expect(templateById('flow').id).toBe('t1-chain')
    expect(templateById('loop').id).toBe('analysis-loop')
  })
})
