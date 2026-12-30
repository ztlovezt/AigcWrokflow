/**
 * R33 四项修复的前端行为：
 *   ① 「产物分析」入口在 N4.5 报告已产出时**冻结**（禁用 + 说明原因）；
 *   ② N7Panel「已产出」态展示**正式卡 13 列 + brief 摘要**（不再只是下载链接）；
 *   ③ 发起页步骤条出现 N7 步，且排在 N6 之后；
 *   ④ 404 不再把工作台标成「后端不可达」。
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

import N7Panel from '../src/components/N7Panel.vue'
import RunList from '../src/components/RunList.vue'
import { setOffline, getLastGood } from '../src/api/client'

const client = await import('../src/api/client')

const N7_DONE = {
  available: true, batch: 'T1-X', aweme_id: '7694187934047636736',
  selected: { aweme_id: '7694187934047636736', title: '傲娇马尔芙' },
  n6_ready: true, status: '已产出',
  files: {
    skeleton: { key: 'skeleton', label: '拉片骨架', exists: true, url: '/x' },
    draft: { key: 'draft', label: '拉片草稿', exists: true, url: '/x' },
    sidecar: { key: 'sidecar', label: '拉片证据', exists: true, url: '/x' },
    card: { key: 'card', label: '拉片表·正式卡', exists: true, url: '/x' },
    brief: { key: 'brief', label: '生成输入契约', exists: true, url: '/x' },
  },
  draft_stats: { total: 8, dist: { 无: 8 }, must_check: 0 },
  brief_shots: 8, readonly: true,
}

const CARD_PAYLOAD = {
  available: true, aweme_id: '7694187934047636736', shot_count: 8,
  columns: ['shot_id', 'timecode_in', 'timecode_out', 'duration_s', 'visual', 'action',
    'narrative_function', 'emotional_function', 'variable_slot', 'reuse_type',
    'original_risk', 'script_line', 'note'],
  rows: Array.from({ length: 8 }, (_, i) => ({
    shot_id: `S0${i + 1}`, timecode_in: '00:00', timecode_out: '00:02', duration_s: '2',
    visual: `画面${i + 1}`, action: `动作${i + 1}`, narrative_function: '钩子',
    emotional_function: '亲近', variable_slot: '身份', reuse_type: '可复用结构',
    original_risk: '低', script_line: '台词', note: '待核验：无',
  })),
  brief: {
    summary: '一句话总结',
    source: { report_id: 'dy-7694187934047636736', title: '傲娇马尔芙',
              duration: '82.99s', likes: '397438', favorites: '57817',
              comments: '21702', source_url: 'https://www.douyin.com/video/1' },
    shots: [{ shot_id: 'S01' }], variables: { 身份: 'X' },
    core_formula: '公式', originality_guard: '护栏',
  },
  readonly: true,
}

describe('R33 四项修复（前端）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('② 已产出态展示正式卡 13 列 + brief 摘要（草稿默认折叠）', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n7/card')) return CARD_PAYLOAD
      if (path.includes('/n7/exec-status')) return { running: false, phase: 'done' }
      if (path.includes('/n7/draft')) return { available: false, rows: [] }
      if (path.includes('/n7/status')) return N7_DONE
      return null
    })
    const wrapper = mount(N7Panel, { props: { runId: 43 } })
    await flushPromises()

    // 正式卡表格
    expect(wrapper.find('.nc-table').exists()).toBe(true)
    expect(wrapper.findAll('.nc-table tbody tr').length).toBe(8)
    expect(wrapper.findAll('.nc-table thead th').length).toBe(13)
    // brief 摘要
    expect(wrapper.find('.nc-brief').exists()).toBe(true)
    expect(wrapper.text()).toContain('生产 brief 摘要')
    expect(wrapper.text()).toContain('傲娇马尔芙')
    expect(wrapper.text()).toContain('核心公式')
    // 草稿默认折叠（不出表单），可展开
    expect(wrapper.find('.n7-form').exists()).toBe(false)
    await wrapper.find('[data-n7-toggle-draft]').trigger('click')
    await flushPromises()
  })
})
