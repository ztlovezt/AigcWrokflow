/**
 * 阶段 4 组件级单测（P3-L5）：Vue Test Utils 覆盖 SMIL 宿主与报告导读组件。
 *
 * 覆盖（方案 §12.5 第 5 项）：
 *   - SmilGraphicFrame：数据清洗、无障碍属性、静态态、暂停态、失败降级、卸载清理；
 *   - ReportSummaryGraphic：同源数据映射、caption、图类型 ID、生成异常降级。
 *
 * Element Plus 只以本地 stub 隔离（本文件不测 EP 自身），被测重点是项目组件逻辑。
 */
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { mount, shallowMount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

import SmilGraphicFrame from '../src/components/SmilGraphicFrame.vue'
import ReportSummaryGraphic from '../src/components/ReportSummaryGraphic.vue'
import { usePreferencesStore } from '../src/stores/preferences'

/** 可切换的生成器异常开关——用 vi.mock 拦截生产纯函数，测试父组件降级路径。 */
const generatorMock = vi.hoisted(() => ({ throwError: false }))
vi.mock('../src/utils/smilGraphic', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    buildReportSummaryGraphic: (detail, opts) => {
      if (generatorMock.throwError) throw new Error('boom')
      return actual.buildReportSummaryGraphic(detail, opts)
    },
  }
})

const EP_STUBS = {
  'el-alert': {
    props: ['type', 'title', 'closable', 'showIcon'],
    template: '<div class="el-alert-stub" :data-type="type"><span>{{ title }}</span><slot /></div>',
  },
  'el-button': {
    props: ['size', 'text', 'type', 'id', 'ariaPressed'],
    template: '<button class="el-button-stub" :id="id" :aria-pressed="ariaPressed"><slot /></button>',
  },
}

const GOOD_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50" width="100" height="50" aria-label="测试信息图">
  <title>测试信息图</title>
  <rect id="r1" width="20" height="10" fill="#185FA5">
    <animate attributeName="opacity" values="0.4;1;0.4" dur="6s" repeatCount="indefinite" />
  </rect>
</svg>`

const BAD_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">
  <script>alert(1)</script>
  <foreignObject><div xmlns="http://www.w3.org/1999/xhtml">x</div></foreignObject>
  <image href="https://example.com/x.png" />
  <a href="javascript:alert(1)"><text onclick="alert(2)">坏内容</text></a>
  <text>保留内容</text>
</svg>`

const BROKEN_SVG = '<svg viewBox="0 0 100 50"><text>未闭合'

/** 与真实报告详情同构的最小夹具。 */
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
    freshness: {
      date_from: stats.date_from,
      date_to: stats.date_to,
      date_year_span: stats.date_year_span,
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
    ...over,
  }
}

const nextFrame = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('SmilGraphicFrame（Vue Test Utils）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('清洗 script / foreignObject / image / 事件属性 / 外链，只渲染安全内容', async () => {
    const wrapper = mount(SmilGraphicFrame, {
      props: { svg: BAD_SVG, ariaLabel: '附件说明图' },
      global: { stubs: EP_STUBS },
    })
    await nextFrame()
    const html = wrapper.find('.svg-host').html()

    expect(html).not.toContain('<script')
    expect(html).not.toContain('foreignObject')
    expect(html).not.toContain('<image')
    expect(html).not.toContain('javascript:')
    expect(html).not.toContain('onclick')
    expect(html).not.toContain('example.com')
    expect(html).toContain('保留内容')
    expect(wrapper.find('svg').attributes('role')).toBe('img')
    expect(wrapper.find('svg').attributes('aria-label')).toBe('附件说明图')
    expect(wrapper.find('title').exists()).toBe(true)
    expect(wrapper.emitted('ready')).toBeTruthy()
  })

  it('SVG 为空 / 结构损坏 / ID 重复时显示真实错误并拒绝渲染', async () => {
    const empty = mount(SmilGraphicFrame, { props: { svg: '' }, global: { stubs: EP_STUBS } })
    await nextFrame()
    expect(empty.text()).toContain('导读图不可用：SVG 内容为空')
    expect(empty.find('svg').exists()).toBe(false)
    expect(empty.emitted('error')?.[0]?.[0]).toContain('SVG 内容为空')

    const broken = mount(SmilGraphicFrame, { props: { svg: BROKEN_SVG }, global: { stubs: EP_STUBS } })
    await nextFrame()
    expect(broken.text()).toContain('SVG 结构损坏')
    expect(broken.find('svg').exists()).toBe(false)

    const dup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" aria-label="重复ID">
      <title>重复ID</title><rect id="a" width="1" height="1"/><circle id="a" r="1"/>
    </svg>`
    const duplicated = mount(SmilGraphicFrame, { props: { svg: dup }, global: { stubs: EP_STUBS } })
    await nextFrame()
    expect(duplicated.text()).toContain('SVG 内 ID 重复')
    expect(duplicated.find('svg').exists()).toBe(false)
  })

  it('系统减少动态进入静态态：动画移除、信息保留、播放按钮不出现', async () => {
    const prefs = usePreferencesStore()
    prefs.systemReducedMotion = true
    const wrapper = mount(SmilGraphicFrame, {
      props: { svg: GOOD_SVG, caption: '静态首帧验收' },
      global: { stubs: EP_STUBS },
    })
    await nextFrame()

    expect(wrapper.attributes('data-state')).toContain('静态态')
    expect(wrapper.find('.svg-host').html()).not.toContain('<animate')
    expect(wrapper.find('.svg-host').html()).toContain('测试信息图')
    expect(wrapper.find('.frame-caption').text()).toContain('静态首帧验收')
    expect(wrapper.find('#btn-toggle-motion').exists()).toBe(false)
  })

  it('用户暂停调用 pauseAnimations，恢复调用 unpauseAnimations', async () => {
    const pauseSpy = vi.fn()
    const unpauseSpy = vi.fn()
    Object.defineProperty(SVGElement.prototype, 'pauseAnimations', {
      configurable: true,
      value: pauseSpy,
    })
    Object.defineProperty(SVGElement.prototype, 'unpauseAnimations', {
      configurable: true,
      value: unpauseSpy,
    })

    const prefs = usePreferencesStore()
    prefs.userPaused = true
    const wrapper = mount(SmilGraphicFrame, {
      props: { svg: GOOD_SVG },
      global: { stubs: EP_STUBS },
    })
    await nextFrame()
    expect(pauseSpy).toHaveBeenCalled()
    expect(wrapper.attributes('data-state')).toBe('已暂停')

    prefs.userPaused = false
    // watch 先经 Vue 微任务刷新，再排队 setTimeout；需要跨过一个额外宏任务。
    await nextFrame()
    await nextFrame()
    expect(unpauseSpy).toHaveBeenCalled()
    expect(wrapper.attributes('data-state')).toBe('动效播放中')
  })

  it('组件卸载时冻结动画，避免残留后台动效', async () => {
    const pauseSpy = vi.fn()
    Object.defineProperty(SVGElement.prototype, 'pauseAnimations', {
      configurable: true,
      value: pauseSpy,
    })
    const wrapper = mount(SmilGraphicFrame, {
      props: { svg: GOOD_SVG },
      global: { stubs: EP_STUBS },
    })
    await nextFrame()
    wrapper.unmount()
    expect(pauseSpy).toHaveBeenCalled()
  })
})

describe('ReportSummaryGraphic（Vue Test Utils）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('用同一 detail 生成导读，caption 透出批次／数据核对／时间范围', async () => {
    const wrapper = mount(ReportSummaryGraphic, {
      props: { detail: makeDetail(), chartType: 'overview' },
      global: { stubs: EP_STUBS },
    })
    await nextFrame()

    expect(wrapper.find('svg').exists()).toBe(true)
    // v2.0：导读 aria-label = 主题标题 + 规模 + 精华 + 价值判断（不再有年份/时效性判语）
    expect(wrapper.find('svg').attributes('aria-label')).toContain('条作品')
    expect(wrapper.find('svg').attributes('aria-label')).toContain('条评论')
    expect(wrapper.find('svg').attributes('aria-label')).not.toContain('判热度')
    expect(wrapper.text()).toContain('批次 T1-20261106-马尔芙2')
    // v2.0：caption 不再出现「证据回查 N/N」这类工程指标表述
    expect(wrapper.text()).toContain('数据已核对')
    expect(wrapper.text()).not.toContain('证据回查')
    expect(wrapper.text()).toContain('2021-01-07 ~ 2026-11-05')
    expect(wrapper.attributes('data-id-prefix')).toContain('overview')
  })

  it('chartType 参与 ID 前缀，不同图类型不串 ID', async () => {
    const wrapper = shallowMount(ReportSummaryGraphic, {
      props: { detail: makeDetail(), chartType: 'flow' },
      global: {
        stubs: {
          SmilGraphicFrame: {
            props: ['svg', 'ariaLabel', 'caption'],
            template: '<div class="frame-stub" />',
          },
        },
      },
    })
    const prefix = wrapper.attributes('data-id-prefix')
    expect(prefix).toContain('flow')
    expect(prefix).not.toContain('overview')
  })

  it('生成异常时给出真实降级，不把错误吞成空白图', async () => {
    generatorMock.throwError = true
    try {
      const wrapper = mount(ReportSummaryGraphic, {
        props: { detail: makeDetail() },
        global: { stubs: EP_STUBS },
      })
      await nextFrame()

      expect(wrapper.text()).toContain('导读图不可用')
      expect(wrapper.text()).toContain('boom')
      expect(wrapper.find('svg').exists()).toBe(false)
      expect(wrapper.emitted('error')).toBeTruthy()
    } finally {
      generatorMock.throwError = false
    }
  })

  it('detail 为空时不伪造导读', async () => {
    const wrapper = mount(ReportSummaryGraphic, {
      props: { detail: null },
      global: { stubs: EP_STUBS },
    })
    await nextFrame()
    expect(wrapper.find('svg').exists()).toBe(false)
    expect(wrapper.text()).toContain('导读图不可用')
  })
})
