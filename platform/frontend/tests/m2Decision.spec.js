/**
 * M2 B-2′/B-3 前端契约测试：N4.5 三档决议（列表徽标 / 裁决入口 / 三按钮 + 逐论点）。
 *
 * 锁住的判据：
 *   ① Store：读回决议（无决议是正常态 404 report_decision_missing，不算错误）；
 *   ② Store：写回决议成功 → 缓存后端落库的决议；被拒 → **只呈现后端原因码**；
 *   ③ 列表：每行有决议状态徽标（未裁决 / 已通过 …）+「裁决」入口；
 *   ④ 列表：**既有「查看报告」「重跑分析」行为完全不变**（M2 不得退化既有链路）；
 *   ⑤ 弹层：三按钮 + 逐论点勾选（否决必填原因）；「通过 + 否决一条」→ 部分通过；
 *   ⑥ 弹层：提交被拒时显示**后端原因码**，前端不自行判定。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, status: 404, data: null, reason: '', reasonCode: '' })),
  onOfflineChange: vi.fn(),
}))

import { useReportStore } from '../src/stores/report'
import ReportHistoryPanel from '../src/components/ReportHistoryPanel.vue'
import ReportPreviewDialog from '../src/components/ReportPreviewDialog.vue'

const client = await import('../src/api/client')

const DETAIL = {
  batch: 'B1',
  ok: true,
  meta: { generated_at: '2026-11-22T10:00:00', mode: 'rule', groups_lock: { locked: false } },
  stats: { n_contents: 3, n_comments: 9 },
  stage1: {},
  stage2: { headline: '一句话结论', findings: [{ title: '旧结论一' }] },
  findings: [
    { title: '结论一：爆款线很高', insight: 'insight-1', works: [] },
    { title: '结论二：结构偏稳', insight: 'insight-2', works: [] },
  ],
  validation: { verified: 2, unverified: 0, error: 0 },
  freshness: {},
  downloads: [],
}

const REPORTS = [
  { batch: 'B1', mode: 'rule', n_contents: 3, n_comments: 9, findings_count: 2,
    headline: '一句话结论', generated_at: '2026-11-22T10:00:00', groups_locked: false },
]

/** 列表面板用的 workbench / analysis store 桩。 */
vi.mock('../src/stores/workbench', () => ({
  useWorkbenchStore: () => ({
    runs: [{ id: 43, params: { task_id: 'B1' } }],
    reports: REPORTS,
    renderReports: vi.fn(async () => {}),
    isRunClosed: () => false,
    isOffline: false,
    mockMode: false,
    highlighter: null,
  }),
}))
vi.mock('../src/stores/analysis', () => ({
  useAnalysisStore: () => ({
    analyzingRunIds: [], analysisByRun: {}, latestBatchByRun: {},
    isAnalyzing: () => false, error: '', rerun: vi.fn(async () => ({ ok: true })),
  }),
}))

describe('M2 N4.5 决议 · reportStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('① 读回决议：无决议是正常态（404 report_decision_missing），不算错误', async () => {
    client.getWithMeta.mockResolvedValue({
      ok: false, status: 404, data: { blocked: true, reason_code: 'report_decision_missing',
                                    reason_text: '该批次尚无决议记录', current_report_hash: 'a'.repeat(64) },
      reason: '', reasonCode: 'report_decision_missing',
    })
    const store = useReportStore()
    const res = await store.loadDecision('B1')
    expect(res.ok).toBe(true)
    expect(res.data).toBeNull()
    expect(res.reasonCode).toBe('report_decision_missing')
    expect(res.currentHash).toBe('a'.repeat(64))
    expect(store.decisionByBatch.B1).toBeNull()
    expect(store.activeDecisionStatus).toBe('none')
  })

  it('② 读回已有决议：状态用后端给的 decision_status，前端不自判', async () => {
    client.getWithMeta.mockResolvedValue({
      ok: true, status: 200,
      data: { id: 1, gate: 'N4.5', verdict: 'partial', decision_status: 'partial',
              batch: 'B1', target_hash: 'b'.repeat(64), reason: '一条有问题',
              per_finding_decisions: { f2: { verdict: 'reject', reason: '数字对不上' } } },
      reason: '', reasonCode: '',
    })
    const store = useReportStore()
    store.activeBatch = 'B1'
    const res = await store.loadDecision('B1')
    expect(res.ok).toBe(true)
    expect(store.activeDecision.verdict).toBe('partial')
    expect(store.activeDecisionStatus).toBe('partial')
  })

  it('③ 写回成功：落库结果进缓存（含逐论点决议）', async () => {
    client.post.mockResolvedValue({
      id: 7, gate: 'N4.5', verdict: 'approve', decision_status: 'approved',
      batch: 'B1', target_hash: 'c'.repeat(64), reason: '看过了',
      per_finding_decisions: {}, decided_at: '2026-11-22T10:00:00',
    })
    const store = useReportStore()
    store.activeBatch = 'B1'
    const res = await store.submitDecision('B1', { verdict: 'approve', reason: '看过了' })
    expect(res.ok).toBe(true)
    expect(client.post).toHaveBeenCalledWith('/reviews/B1/decision',
      expect.objectContaining({ verdict: 'approve' }))
    expect(store.decisionByBatch.B1.verdict).toBe('approve')
    expect(store.activeDecisionStatus).toBe('approved')
  })

  it('④ 写回被拒：只呈现后端原因码（already_decided），不自行判定', async () => {
    client.post.mockResolvedValue({
      blocked: true, reason_code: 'already_decided',
      reason_text: '该批次已有决议（#3）；需显式 force 或用 supersedes 指向旧记录',
    })
    const store = useReportStore()
    store.activeBatch = 'B1'
    const res = await store.submitDecision('B1', { verdict: 'approve' })
    expect(res.ok).toBe(false)
    expect(res.reasonCode).toBe('already_decided')
    expect(store.decisionErrorCode).toBe('already_decided')
    expect(store.decisionErrorText).toContain('已有决议')
  })

  it('⑤ 列表决议索引：按 target_id 归位到批次', async () => {
    client.get.mockResolvedValue([
      { id: 7, gate: 'N4.5', target_id: 'B1', target_hash: 'd'.repeat(64),
        verdict: 'reject', at: '2026-11-22T10:00:00' },
    ])
    const store = useReportStore()
    await store.loadDecisionIndex()
    expect(store.decisionByBatch.B1.verdict).toBe('reject')
    expect(client.get).toHaveBeenCalledWith('/decisions?gate=N4.5', 'decisionsN45')
  })
})

describe('M2 N4.5 决议 · 批次列表', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    client.get.mockResolvedValue([])
    client.getWithMeta.mockResolvedValue({
      ok: false, status: 404, data: { blocked: true, reason_code: 'report_decision_missing',
                                     reason_text: '该批次尚无决议记录' },
      reason: '', reasonCode: 'report_decision_missing',
    })
  })

  it('⑥ 每行有决议状态徽标 +「裁决」入口', async () => {
    const wrapper = mount(ReportHistoryPanel)
    await flushPromises()
    const badge = wrapper.find('[data-decision-status="B1"]')
    expect(badge.exists()).toBe(true)
    expect(badge.text()).toBe('未裁决')
    expect(wrapper.find('[data-decide-report="B1"]').exists()).toBe(true)
  })

  it('⑦ 已有决议时徽标显示后端给的状态（已通过）', async () => {
    client.get.mockResolvedValue([
      { id: 7, gate: 'N4.5', target_id: 'B1', target_hash: 'e'.repeat(64),
        verdict: 'approve', at: '2026-11-22T10:00:00' },
    ])
    const wrapper = mount(ReportHistoryPanel)
    await flushPromises()
    const badge = wrapper.find('[data-decision-status="B1"]')
    expect(badge.text()).toBe('已通过')
    expect(badge.attributes('data-decision-state')).toBe('approved')
  })

  it('⑧ 既有入口零退化：「查看报告」仍发 view-report、「重跑分析」仍在', async () => {
    const wrapper = mount(ReportHistoryPanel)
    await flushPromises()
    expect(wrapper.find('[data-view-report-btn="B1"]').exists()).toBe(true)
    expect(wrapper.find('[data-rerun-report="B1"]').exists()).toBe(true)
    await wrapper.find('[data-view-report-btn="B1"]').trigger('click')
    expect(wrapper.emitted('view-report')[0]).toEqual(['B1'])
  })

  it('⑨ 「裁决」按钮打开裁决界面（不触发重新分析）', async () => {
    const store = useReportStore()
    const spy = vi.spyOn(store, 'openDecision')
    const wrapper = mount(ReportHistoryPanel)
    await flushPromises()
    await wrapper.find('[data-decide-report="B1"]').trigger('click')
    await flushPromises()
    expect(spy).toHaveBeenCalledWith('B1')
    expect(store.viewMode).toBe('detail')
  })
})

describe('M2 N4.5 决议 · 裁决弹层', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    client.get.mockResolvedValue([])
    client.getWithMeta.mockResolvedValue({
      ok: false, status: 404, data: { blocked: true, reason_code: 'report_decision_missing',
                                     reason_text: '该批次尚无决议记录',
                                     current_report_hash: 'f'.repeat(64) },
      reason: '', reasonCode: 'report_decision_missing',
    })
    client.post.mockResolvedValue({ ok: true })
  })

  async function mountDialog() {
    const store = useReportStore()
    store.reportDetailsByBatch = { B1: DETAIL }
    const wrapper = mount(ReportPreviewDialog)
    await flushPromises()
    store.activeBatch = 'B1'
    store.viewMode = 'detail'
    await flushPromises()
    return { wrapper, store }
  }

  it('⑩ 三按钮 + 逐论点清单齐备', async () => {
    const { wrapper } = await mountDialog()
    expect(wrapper.find('[data-verdict="approve"]').exists()).toBe(true)
    expect(wrapper.find('[data-verdict="revise"]').exists()).toBe(true)
    expect(wrapper.find('[data-verdict="reject"]').exists()).toBe(true)
    expect(wrapper.find('[data-finding-reject="f1"]').exists()).toBe(true)
    expect(wrapper.find('[data-finding-reject="f2"]').exists()).toBe(true)
  })

  it('⑪ 否决一条论点 → 提交 verdict 变成 partial，逐论点带否决原因', async () => {
    const { wrapper } = await mountDialog()
    await wrapper.find('[data-finding-reject="f2"]').trigger('click')
    await flushPromises()
    const input = wrapper.find('[data-finding-reason="f2"]')
    expect(input.exists()).toBe(true)
    await input.setValue('数字对不上')
    await wrapper.find('[data-decision-reason]').setValue('两条里一条有问题')
    await wrapper.find('[data-submit-decision]').trigger('click')
    await flushPromises()

    const payload = client.post.mock.calls[0][1]
    expect(payload.verdict).toBe('partial')
    expect(payload.reason).toBe('两条里一条有问题')
    expect(payload.per_finding_decisions.f2.verdict).toBe('reject')
    expect(payload.per_finding_decisions.f2.reason).toBe('数字对不上')
    expect(payload.per_finding_decisions.f1.verdict).toBe('approve')
    // 版本闸门：把当前报告哈希回传给后端
    expect(payload.target_hash).toBe('f'.repeat(64))
  })

  it('⑫ 全通过时提交 approve（不因存在逐论点清单就变 partial）', async () => {
    const { wrapper } = await mountDialog()
    await wrapper.find('[data-submit-decision]').trigger('click')
    await flushPromises()
    expect(client.post.mock.calls[0][1].verdict).toBe('approve')
  })

  it('⑬ 驳回按钮把 verdict 送成 reject', async () => {
    const { wrapper } = await mountDialog()
    await wrapper.find('[data-verdict="reject"]').trigger('click')
    await wrapper.find('[data-decision-reason]').setValue('结论不成立')
    await wrapper.find('[data-submit-decision]').trigger('click')
    await flushPromises()
    expect(client.post.mock.calls[0][1].verdict).toBe('reject')
    expect(client.post.mock.calls[0][1].reason).toBe('结论不成立')
  })

  it('⑭ 提交被拒 → 显示后端原因码与原因文本（前端不自行判定）', async () => {
    client.post.mockResolvedValue({
      blocked: true, reason_code: 'report_changed',
      reason_text: '报告已变更（当前哈希 aaaaaaaa ≠ 审阅版本 bbbbbbbb），请重新审阅后再裁决',
    })
    const { wrapper } = await mountDialog()
    await wrapper.find('[data-submit-decision]').trigger('click')
    await flushPromises()
    const err = wrapper.find('[data-decision-error]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('report_changed')
    expect(err.text()).toContain('请重新审阅')
  })

  it('⑮ 已裁决 → 回显后端落库的状态、时间与被否决论点', async () => {
    client.getWithMeta.mockResolvedValue({
      ok: true, status: 200,
      data: { id: 3, gate: 'N4.5', verdict: 'partial', decision_status: 'partial',
              batch: 'B1', target_hash: 'a'.repeat(64), reason: '一条有问题',
              operator: '本人', decided_at: '2026-11-22T10:00:00',
              per_finding_decisions: { f2: { verdict: 'reject', reason: '数字对不上', title: '结论二：结构偏稳' } } },
      reason: '', reasonCode: '',
    })
    const { wrapper } = await mountDialog()
    const badge = wrapper.find('[data-decision-result]')
    expect(badge.text()).toBe('部分通过')
    expect(wrapper.find('[data-decided-at]').text()).toContain('2026-11-22')
    expect(wrapper.find('[data-decided-view]').text()).toContain('数字对不上')
  })
})
