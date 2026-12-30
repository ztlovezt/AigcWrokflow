/**
 * R55（2026-11-25）· N8 台账回填入口 + 任务完成后不回落为「新建任务」页。
 *
 * 三个缺口：
 *   ① 页面上**没有 N8 回填入口**——只有 `/api/ledger/receipt` 这个 API，
 *      用户得自己敲接口，Run 列表也看不到台账状态；
 *   ② 台账 CSV（`P0_W1/templates/采集台账.csv`）与库内台账**两套凭证未合一**；
 *   ③ Run #91 完成后重开发起页，`isTaskUnfinished` 返回 false →
 *      `tryResumeRun` 不恢复 → 弹层开成**「新建任务」页**，
 *      Run #91 的节点展示与状态全部消失。
 *
 * 锁住的不变量：
 *   ① N8 面板：预填 → 提交 → 成功提示 → 冒泡 done；
 *   ② 预填与已回填数据一致（条数/耗时/采集日/账号）；
 *   ③ 已完成的任务仍可恢复（isTaskRecoverable），且落在 N8 步；
 *   ④ 「新建任务」仍是显式出口（用户点了才切走）。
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

import N8LedgerPanel from '../src/components/N8LedgerPanel.vue'
import TriggerFlowDialog from '../src/components/TriggerFlowDialog.vue'
import { useWorkbenchStore } from '../src/stores/workbench'

const client = await import('../src/api/client')

const PREFILL = {
  run_id: 91, task_id: 'T1-20261123-持械入宋',
  has_intent: true, has_receipt: false, node_status: 'PENDING',
  prefill: {
    task_id: 'T1-20261123-持械入宋', date: '2026-11-23', platform: 'douyin',
    mode: 'search', query: '持械入宋', count: 297, minutes: 7.4,
    minutes_breakdown: [
      { stage: '采集', minutes: 2.9 }, { stage: '深挖', minutes: 3.8 },
      { stage: '拉片', minutes: 0.7 },
    ],
    purpose: '关键词扫榜｜页面触发',
    path: 'output/cards/T1-20261123-持械入宋/x_confirmed_brief.json',
    account: 'socks-A', operator: '本人',
    desensitize: '评论去昵称/头像；账号名代号化', anomaly: '无', note: '',
  },
  content_files: [], readonly: true,
}

/** Run #91 完成态：N7 已产出、N8 已回填 */
const RUN_91_DONE = {
  id: 91, stage: 'P0', status: 'DONE', current_node: 'N8',
  params: {
    task_id: 'T1-20261123-持械入宋', platform: 'douyin', mode: 'search',
    keywords: ['持械入宋'], selected_aweme_id: '7696912553154235682',
  },
  nodes: [
    { id: 1, node_key: 'N0', status: 'DONE' },
    { id: 2, node_key: 'N3', status: 'DONE' },
    { id: 3, node_key: 'N4', status: 'DONE' },
    { id: 4, node_key: 'N5', status: 'PENDING' },
    { id: 5, node_key: 'N6', status: 'DONE' },
    { id: 6, node_key: 'N7', status: 'DONE' },
    { id: 7, node_key: 'N8', status: 'DONE' },
  ],
  n5: { available: true, batch: 'T1-20261123-持械入宋', files: 3 },
  n6: { available: true, selected: true, aweme_id: '7696912553154235682', status: '已产出' },
  n7: { available: true, selected: true, aweme_id: '7696912553154235682',
        status: '已产出', must_check: 0 },
  n8: { has_intent: true, has_receipt: true, pending: false,
        task_id: 'T1-20261123-持械入宋', violation: false, node_status: 'DONE',
        count: 297, minutes: 7.4, date: '2026-11-23', account: 'socks-A',
        operator: '本人', purpose: '关键词扫榜｜页面触发', path: 'x', desensitize: 'y',
        anomaly: '无', note: 'z' },
}

function seedStore(runs) {
  const store = useWorkbenchStore()
  store.tasks = [
    { key: 'T1', name: '关键词扫榜', platform: 'douyin', mode: 'search',
      status: 'ready', stage: 'P0', quota: { remaining: 2 } },
  ]
  store.runs = runs
  return store
}

describe('R55 N8 台账回填入口', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    client.get.mockImplementation(async (path) => {
      if (path.includes('/ledger/prefill')) return PREFILL
      return null
    })
  })

  it('① 预填渲染：条数/耗时/采集日/账号来自后端', async () => {
    const w = mount(N8LedgerPanel, { props: { runId: 91 } })
    await flushPromises()
    expect(w.find('[data-n8-state]').text()).toBe('待回填')
    const txt = w.text()
    expect(txt).toContain('297')
    expect(txt).toContain('7.4')
    expect(txt).toContain('2026-11-23')
    expect(txt).toContain('socks-A')
    // 耗时构成可见（采集/深挖/拉片）
    expect(txt).toContain('拉片')
  })

  it('② 提交回填：POST /ledger/receipt 带预填值 + 人工确认三列', async () => {
    client.post.mockResolvedValue({ id: 33, node: { node_key: 'N8', status: 'DONE' } })
    const w = mount(N8LedgerPanel, { props: { runId: 91 } })
    await flushPromises()
    await w.find('[data-n8-anomaly]').setValue('发现一次频次告警')
    await w.find('[data-n8-submit]').trigger('click')
    await flushPromises()
    expect(client.post).toHaveBeenCalledWith('/ledger/receipt',
      expect.objectContaining({
        run_id: 91, task_id: 'T1-20261123-持械入宋',
        count: 297, minutes: 7.4, anomaly: '发现一次频次告警',
      }))
    expect(w.find('[data-n8-ok]').exists()).toBe(true)
  })

  it('③ 缺 intent 时提示 violation 并禁用提交', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/ledger/prefill')) {
        return { ...PREFILL, has_intent: false, prefill: { ...PREFILL.prefill } }
      }
      return null
    })
    const w = mount(N8LedgerPanel, { props: { runId: 91 } })
    await flushPromises()
    expect(w.find('[data-n8-state]').text()).toBe('缺 N0 登记')
    expect(w.find('[data-n8-submit]').attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('violation')
  })
})

describe('R55 任务完成后不回落为新建任务页', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    document.body.innerHTML = ''
    vi.clearAllMocks()
    client.get.mockImplementation(async (path) => {
      if (path.includes('/ledger/prefill')) return PREFILL
      return null
    })
  })

  it('④ 已完成的 Run 仍恢复，且落在 N8 步（不是新建任务页）', async () => {
    seedStore([RUN_91_DONE])
    const w = mount(TriggerFlowDialog, {
      props: { visible: true, taskKey: 'T1' },
      global: { stubs: { ArtifactRowsPreview: { template: '<div />' } } },
      attachTo: document.body,
    })
    await flushPromises()
    // 恢复态：副标题明示续跑 Run #91
    expect(w.find('#m-sub').text()).toContain('续跑 Run #91')
    // N8 步出现且为当前步
    expect(w.find('.fstep.n8-step').exists()).toBe(true)
    expect(w.find('.fstep.n8-step.cur').exists()).toBe(true)
    // 不是新建任务页：参数步不是当前步
    expect(w.find('.fstep.cur .ftitle').text()).not.toContain('确认参数')
    w.unmount()
  })

  it('⑤ 「新建任务」仍是显式出口（点了才切走）', async () => {
    seedStore([RUN_91_DONE])
    const w = mount(TriggerFlowDialog, {
      props: { visible: true, taskKey: 'T1' },
      global: { stubs: { ArtifactRowsPreview: { template: '<div />' } } },
      attachTo: document.body,
    })
    await flushPromises()
    const btn = w.find('#btn-new-run')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    await flushPromises()
    // 点了才切到新建态
    expect(w.find('.fstep.cur .ftitle').text()).toContain('确认参数')
    w.unmount()
  })
})
