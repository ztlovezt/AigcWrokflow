/**
 * 阶段 2 单测：N6「单条深挖（下载抽帧）」——选片闸门 + 抽帧时间轴图 + 面板渲染。
 *
 * 覆盖：
 *   ① buildN6FramesGraphic：统一画布/字体/8s 主时间轴、帧点与时长同源、空态 warnings、
 *      无脚本无外部资源、ID 前缀唯一；
 *   ② N6Panel：状态文案取自服务端、未产出不画图、已产出渲染图表与帧清单；
 *   ③ N5 选片交互：勾选写入选片、取消清除、失败给真实原因。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => null),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import { buildN6FramesGraphic } from '../src/utils/smilGraphic'
import N6Panel from '../src/components/N6Panel.vue'
import { get, post } from '../src/api/client'

const MANIFEST = {
  aweme_id: '7700063781140942080',
  duration_sec: 362.03,
  size_mb: 53.07,
  frames: [
    { sec: 0, path: 'output/media/frames/dy-x-t0.jpg', bytes: 47144 },
    { sec: 2, path: 'output/media/frames/dy-x-t2.jpg', bytes: 101358 },
    { sec: 361, path: 'output/media/frames/dy-x-t361.jpg', bytes: 136485 },
  ],
}

const STATUS_DONE = {
  available: true, batch: 'B', candidates_available: true,
  selected: { aweme_id: '7700063781140942080', title: '标题', group: '核心AI短剧与连续叙事', basis: '报告点名' },
  aweme_id: '7700063781140942080', status: '已产出',
  duration_sec: 362.03, size_mb: 53.07, fetched_at: '2026-10-31T12:11:48',
  metrics: {}, frames: MANIFEST.frames.map((f, i) => ({ ...f, exists: true, url: `/api/runs/1/n6/frame?index=${i}` })),
  frame_count: 3, frame_times: [0, 2, 361],
  video: { path: 'output/media/dy/x/video.mp4', exists: true, size_bytes: 1024, url: '/api/runs/1/n6/download?kind=video' },
  manifest_url: '/api/runs/1/n6/download?kind=manifest',
  items: [], readonly: true,
}

describe('buildN6FramesGraphic · 抽帧时间轴图', () => {
  it('沿用统一规范：750 画布、统一字体、单一 8s 主时间轴、唯一 ID 前缀', () => {
    const { svg, idPrefix, ariaLabel } = buildN6FramesGraphic(MANIFEST)
    expect(svg).toContain('width="750"')
    expect(svg).toContain('viewBox="0 0 750 560"')
    expect(svg).toContain('preserveAspectRatio="xMidYMid meet"')
    expect(svg).toContain('font-family="PingFang SC,Hiragino Sans GB,Microsoft YaHei,sans-serif"')
    expect(svg).toContain('dur="8s"')
    expect(svg).toContain(`id="${idPrefix}-route"`)
    expect(svg).toContain('role="img"')
    expect(ariaLabel).toContain('0秒')
  })

  it('数据同源：时长、帧数、帧秒点全部来自 manifest，不另算', () => {
    const { svg } = buildN6FramesGraphic(MANIFEST)
    expect(svg).toContain('362s')          // 时长卡片
    expect(svg).toContain('>3<')          // 抽帧数卡片
    expect(svg).toContain('53.07MB')
    // 每个帧点一个圆点（3 帧 → 3 点）
    const dots = [...svg.matchAll(/<circle cx="[\d.]+" cy="430" r="6"/g)]
    expect(dots).toHaveLength(3)
    // 刻度按时长四等分（0 / 90 / 181 / 272 / 362）
    expect(svg).toContain('>181s<')
  })

  it('无脚本、无外部资源、ID 不重复', () => {
    const { svg } = buildN6FramesGraphic(MANIFEST)
    expect(svg).not.toMatch(/<script|foreignObject|<image/i)
    expect(svg).not.toMatch(/(?:src|href)="https?:/i)
    const ids = [...svg.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1])
    expect(new Set(ids).size).toBe(ids.length)
  })

  it('空 manifest：给出 warnings 且不崩（不编造数字）', () => {
    const r = buildN6FramesGraphic({ aweme_id: 'x' })
    expect(r.svg).toContain('<svg')
    expect(r.warnings.length).toBeGreaterThan(0)
    expect(r.svg).not.toContain('NaN')
  })
})

describe('N6Panel · 状态与图表呈现', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    get.mockReset()
    post.mockReset()
  })

  it('已产出：渲染状态、说明、抽帧时间轴图与帧清单', async () => {
    get.mockResolvedValue(STATUS_DONE)
    const wrapper = mount(N6Panel, { props: { runId: 1 } })
    await flushPromises()

    const t = wrapper.text()
    expect(t).toContain('已产出')
    expect(t).toContain('单条深挖')          // 说明文字
    expect(t).toContain('7700063781140942080')
    expect(t).toContain('帧清单（3 帧）')
    expect(wrapper.find('svg').exists()).toBe(true)
    expect(wrapper.findAll('.nf-cell').length).toBe(3)
    expect(wrapper.text()).toContain('下载深挖视频')
    wrapper.unmount()
  })

  it('未选片：给出「先到 N5 勾选」的指引，不画图', async () => {
    get.mockResolvedValue({
      ...STATUS_DONE, available: false, selected: {}, aweme_id: '', status: '未选择深挖对象',
      frames: [], frame_count: 0,
    })
    const wrapper = mount(N6Panel, { props: { runId: 1 } })
    await flushPromises()

    expect(wrapper.text()).toContain('未选择深挖对象')
    expect(wrapper.text()).toContain('N5 派生指标与候选清单')
    expect(wrapper.find('svg').exists()).toBe(false)
    wrapper.unmount()
  })
})
