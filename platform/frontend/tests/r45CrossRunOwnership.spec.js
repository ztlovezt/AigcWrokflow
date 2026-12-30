/**
 * R45 跨 Run 产物归属（2026-11-24 修复 · Run #91 事故）：
 *   ① N6 面板在本 Run 无产物时，显示「其他批次的深挖产物」诊断块；
 *   ② 该诊断块明确标注「不属于本 Run」；
 *   ③ 本 Run 有产物时，不显示该诊断块（不制造噪音）。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import N6Panel from '../src/components/N6Panel.vue'
const client = await import('../src/api/client')

const OTHER = [
  {
    aweme_id: '7694187934047636736',
    batch: 'T1-20261111-马尔芙小姐',
    fetched_at: '2026-11-14T17:45:48',
    frames: 8,
  },
]

const N6_EMPTY_OWN = {
  available: false, batch: 'T1-20261123-持械入宋', aweme_id: '',
  selected: {}, status: '待 N5 候选清单产出',
  candidates_available: false, frames: [], frame_count: 0, frame_times: [],
  metrics: {}, video: {}, manifest_url: '', items: [],
  other_batch_artifacts: OTHER, readonly: true,
}

const N6_OWN_OK = {
  available: true, batch: 'T1-20261111-马尔芙小姐',
  aweme_id: '7694187934047636736',
  selected: { aweme_id: '7694187934047636736', title: '傲娇马尔芙' },
  status: '已产出', candidates_available: true,
  frames: [{ sec: 0, path: 'output/media/frames/dy-7694187934047636736-t0.jpg',
             bytes: 10, exists: true, url: '/api/runs/43/n6/frame?index=0' }],
  frame_count: 1, frame_times: [0], duration_sec: 82.99, size_mb: 12.84,
  metrics: { title: '傲娇马尔芙' },
  video: { path: 'output/media/dy/7694187934047636736/video.mp4', exists: true,
           size_bytes: 13463288, url: '/api/runs/43/n6/download?kind=video' },
  manifest_url: '/api/runs/43/n6/download?kind=manifest', items: [],
  other_batch_artifacts: [], readonly: true,
}

describe('R45 跨 Run 产物归属（前端）', () => {
  beforeEach(() => {
    // N6Panel → SmilGraphicFrame 用 Pinia store；无 active pinia 会抛错并中断渲染
    setActivePinia(createPinia())
    vi.clearAllMocks()
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n6/status')) return N6_EMPTY_OWN
      if (path.includes('/n6/exec-status')) return { running: false, phase: 'idle' }
      return null
    })
  })

  it('① 本 Run 无产物时显示「其他批次的深挖产物」诊断块', async () => {
    const wrapper = mount(N6Panel, { props: { runId: 91 } })
    await flushPromises()
    expect(wrapper.find('.n6-other').exists()).toBe(true)
    const txt = wrapper.find('.n6-other').text()
    expect(txt).toContain('其他批次的深挖产物')
    expect(txt).toContain('不属于本 Run')
    expect(txt).toContain('7694187934047636736')
    expect(txt).toContain('T1-20261111-马尔芙小姐')
    expect(txt).toContain('8 帧')
  })

  it('② 诊断块不冒充本 Run 产物：状态条仍为「未选择/待候选清单」', async () => {
    const wrapper = mount(N6Panel, { props: { runId: 91 } })
    await flushPromises()
    // 本 Run 未选片 → 不出现「深挖素材」块，也不出现帧清单
    expect(wrapper.find('.n6-picked').exists()).toBe(false)
    expect(wrapper.find('.n6-frames').exists()).toBe(false)
    expect(wrapper.find('.n6-chart').exists()).toBe(false)
  })

  it('③ 本 Run 有产物时不显示诊断块', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n6/status')) return N6_OWN_OK
      if (path.includes('/n6/exec-status')) return { running: false, phase: 'done' }
      return null
    })
    const wrapper = mount(N6Panel, { props: { runId: 43 } })
    await flushPromises()
    await flushPromises()
    expect(wrapper.find('.n6-other').exists()).toBe(false)
    expect(wrapper.find('.n6-frames').exists()).toBe(true)
  })
})
