/**
 * R33 修复①：「产物分析」入口在 N4.5 报告已产出时冻结（阶段 4 冻结规则）。
 *
 * 判据来自后端 `RunSerializer.n45.available`（报告产物已落盘）——
 * 前端不自行读盘、不臆造。冻结时：按钮 disabled + 文案「已冻结」+ title 说明原因。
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

const RUN = {
  id: 43, status: 'DONE', stage: 'P0', params: { task_id: 'T1-X' },
  artifacts: [{ id: 1, type: 'contents', type_label: '视频内容表', path: 'a.jsonl' }], nodes: [],
  n5: { available: false }, n6: {}, n7: {},
  n45: { available: true, generated_at: '2026-11-14T19:00:00', mode: 'llm',
         findings_count: 6, files: ['findings.json', 'stats.json'] },
}

vi.mock('../src/stores/workbench', () => ({
  useWorkbenchStore: () => ({
    runs: [RUN], labels: { nodes: {} },
    isRunClosed: () => false, isOffline: false, mockMode: false,
    highlighter: null,
  }),
}))
vi.mock('../src/stores/analysis', () => ({
  useAnalysisStore: () => ({
    analyzingRunIds: [], analysisByRun: {}, latestBatchByRun: {},
    isAnalyzing: () => false, error: '',
  }),
}))

import RunList from '../src/components/RunList.vue'

describe('R33 修复① 「产物分析」冻结', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('报告已产出时按钮禁用 + 标注已冻结 + title 说明原因', async () => {
    const wrapper = mount(RunList, {
      global: { stubs: { 'el-table': true, 'el-table-column': true } },
    })
    await flushPromises()
    const btn = wrapper.find('[data-analyze="43"]')
    expect(btn.exists()).toBe(true)
    // Vue 把 :disabled="true" 渲染成 disabled="" → 用 element.disabled 判布尔
    expect(btn.element.disabled).toBe(true)
    expect(btn.attributes('data-analyze-frozen')).toBe('43')
    expect(btn.text()).toContain('已冻结')
    expect(btn.attributes('title')).toContain('报告已产出')
    expect(btn.attributes('title')).toContain('重跑请到节点详情里显式执行')
  })
})
