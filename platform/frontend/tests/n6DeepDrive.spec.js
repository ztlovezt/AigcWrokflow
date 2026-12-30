/**
 * N6「单条深挖」接入平台后的前端行为（建议 A + 建议 5）。
 *
 * 锁住四条：
 *   ① N6Panel 在「已选片·未产出」时给出「开始深挖」按钮，发起 POST /runs/{id}/n6/start；
 *   ② 发起被拒（409）时把**服务端原因**显示出来，不静默失败；
 *   ③ N5 候选清单的绿色横幅（「已选为深挖素材」）有「下载素材」按钮，同样走
 *      POST /runs/{id}/n6/start —— 动作由前端承接；
 *   ④ 已产出时横幅给的是「下载深挖视频」直链，而不是再发一次深挖。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import N6Panel from '../src/components/N6Panel.vue'
import N5DeriveDialog from '../src/components/N5DeriveDialog.vue'

const client = await import('../src/api/client')

const N6_WAITING = {
  available: false, batch: 'T1-X', candidates_available: true,
  selected: { aweme_id: '7694187934047636736', title: '傲娇马尔芙', group: '核心AI短剧',
              basis: '点赞超过爆款线' },
  aweme_id: '7694187934047636736', status: '已选择 · 待深挖（平台未驱动 N6 执行）',
  duration_sec: null, size_mb: null, fetched_at: null, metrics: {}, frames: [],
  frame_count: 0, frame_times: [], video: {}, manifest_url: '',
  items: [], readonly: true,
}

const N6_DONE = {
  ...N6_WAITING,
  available: true,
  status: '已产出',
  duration_sec: 120.5,
  frame_count: 9,
  frames: [{ sec: 0, path: 'output/media/frames/dy-1-t0.jpg', bytes: 10, exists: true,
             url: '/api/runs/1/n6/frame?index=0' }],
  video: { path: 'output/media/dy/1/video.mp4', exists: true, size_bytes: 1024,
           url: '/api/runs/1/n6/download?kind=video' },
  manifest_url: '/api/runs/1/n6/download?kind=manifest',
}

const N5_CANDIDATES = {
  available: true, batch: 'T1-X', files: [],
  summary: {}, scope: {}, audit: {}, metrics: {}, time_window: {},
  candidate_stats: { '候选条数': 1, '按状态分布': { '待深挖·爆款': 1 } },
  checks: {},
  candidates: [{ '状态标记': '待深挖·爆款', '入选依据': '点赞超过爆款线',
                 aweme_id: '7694187934047636736', title: '傲娇马尔芙', '分组': '核心AI短剧' }],
  candidate_columns: [],
}

const STUBS = {
  'el-table': true,
  'el-table-column': true,
  'el-pagination': true,
  'el-checkbox': { template: '<div class="cb" />' },
}

function mountPanel(n6Payload, execPayload) {
  client.get.mockImplementation(async (path) => {
    if (path.includes('/n6/exec-status')) return execPayload || { running: false, phase: 'idle' }
    if (path.includes('/n6/status')) return n6Payload
    return null
  })
  return mount(N6Panel, {
    props: { runId: 43 },
    global: { stubs: STUBS, directives: { loading: {} } },
  })
}

describe('N6 深挖接入平台（前端）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('① 已选片未产出时给出「开始深挖」按钮并发起 POST /n6/start', async () => {
    client.post.mockResolvedValue({ started: true, aweme_id: '7694187934047636736' })
    const wrapper = mountPanel(N6_WAITING)
    await flushPromises()

    const btn = wrapper.find('[data-n6-start="43"]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toContain('开始深挖')
    await btn.trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/n6/start', {})
  })

  it('② 发起被拒时显示服务端原因，不静默失败', async () => {
    client.post.mockResolvedValue({ blocked: true, reason_code: 'browser_down',
                                    reason_text: '9222 无监听' })
    const wrapper = mountPanel(N6_WAITING)
    await flushPromises()

    await wrapper.find('[data-n6-start="43"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('9222 无监听')
  })

  it('③ N5 绿色横幅的「下载素材」由前端承接：POST /n6/start', async () => {
    client.post.mockResolvedValue({ started: true })
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n5/derive')) return N5_CANDIDATES
      if (path.includes('/n6/status')) return N6_WAITING
      if (path.includes('/n6/exec-status')) return { running: false, phase: 'idle' }
      return null
    })
    const wrapper = mount(N5DeriveDialog, {
      props: { visible: true, runId: 43 },
      global: { stubs: STUBS, directives: { loading: {} } },
    })
    await flushPromises()

    const banner = wrapper.find('.n5-picked')
    expect(banner.exists()).toBe(true)
    expect(banner.text()).toContain('已选为深挖素材')
    const btn = wrapper.find('[data-download-material]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toContain('下载素材')

    await btn.trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/n6/start', {})
    expect(wrapper.text()).toContain('已开始下载素材')
  })

  it('④ 已产出时横幅给的是「下载深挖视频」直链，不再发起深挖', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n5/derive')) return N5_CANDIDATES
      if (path.includes('/n6/status')) return N6_DONE
      if (path.includes('/n6/exec-status')) return { running: false, phase: 'done' }
      return null
    })
    const wrapper = mount(N5DeriveDialog, {
      props: { visible: true, runId: 43 },
      global: { stubs: STUBS, directives: { loading: {} } },
    })
    await flushPromises()

    expect(wrapper.find('[data-download-material]').exists()).toBe(false)
    const link = wrapper.find('.np-dl')
    expect(link.exists()).toBe(true)
    expect(link.text()).toContain('下载深挖视频')
    expect(link.attributes('href')).toBe('/api/runs/1/n6/download?kind=video')
  })
})
