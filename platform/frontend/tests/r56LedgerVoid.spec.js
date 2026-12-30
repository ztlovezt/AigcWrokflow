/**
 * R56（2026-11-25）· 台账第三段「作废（void）」—— 登记了但采集从未执行的闭环。
 *
 * 背景：历史 6 个 Run 缺 receipt 的遗留里，有一半是「N0 登记成功、N3 被配额
 * 闸门（interval_24h / weekly_max）拦截 → 采集从未执行」的 Run。这类 Run 若
 * 不处理，台账永远停在「有 intent 无 receipt」的悬挂态；而 R-3 又明确不许删
 * 台账行。给它们写 receipt（count=0）＝把「没跑」记成「跑了零产出」——失真。
 *
 * 因此新增第三段 void：
 *   ① 前端 N8 面板提供「作废本次登记」入口（必填未执行原因）；
 *   ② 作废后状态徽标显示「已作废」，不再显示「待回填」；
 *   ③ Run 列表 N8 摘要条同步显示「已作废 · 采集未执行」。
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
import RunList from '../src/components/RunList.vue'

const client = await import('../src/api/client')

/** 采集从未执行：只有 intent，无 receipt、无 void */
const PREFILL_VOIDABLE = {
  run_id: 11, task_id: 'T1-马尔芙-1105',
  has_intent: true, has_receipt: false, has_void: false, void_reason: '',
  node_status: 'PENDING',
  prefill: {
    task_id: 'T1-马尔芙-1105', date: '2026-11-05', platform: 'douyin',
    mode: 'search', query: '马尔芙', count: 0, minutes: 0, minutes_breakdown: [],
    purpose: '我的-马尔芙首轮', path: '', account: 'socks-A', operator: '本人',
    desensitize: '', anomaly: '无', note: '',
  },
  content_files: [], readonly: true,
}

/** 已作废：void 段已写 */
const PREFILL_VOIDED = {
  ...PREFILL_VOIDABLE,
  has_void: true,
  void_reason: 'N3 BLOCKED：weekly_max（本周 douyin 已 3/3 次）',
  node_status: 'DONE',
}

describe('R56 · 台账作废（void）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.get.mockReset()
    client.post.mockReset()
  })

  it('① 面板出现「作废本次登记」入口，未填原因时拒绝提交', async () => {
    client.get.mockResolvedValue(PREFILL_VOIDABLE)
    const w = mount(N8LedgerPanel, { props: { runId: 11 } })
    await flushPromises()

    const btn = w.find('[data-n8-void]')
    expect(btn.exists()).toBe(true)

    // 未填原因 → 前端拦截，不发请求
    await btn.trigger('click')
    await flushPromises()
    expect(client.post).not.toHaveBeenCalled()
    expect(w.text()).toContain('作废必须写明未执行原因')

    // 填原因 → 发 POST /ledger/void
    await w.find('[data-n8-void-reason]').setValue('N3 BLOCKED：weekly_max')
    await btn.trigger('click')
    await flushPromises()
    expect(client.post).toHaveBeenCalledTimes(1)
    const [url, payload] = client.post.mock.calls[0]
    expect(url).toBe('/ledger/void')
    expect(payload.run_id).toBe(11)
    expect(payload.task_id).toBe('T1-马尔芙-1105')
    expect(payload.reason).toContain('weekly_max')
  })

  it('② 作废后状态徽标为「已作废」，不再是「待回填」', async () => {
    client.get.mockResolvedValue(PREFILL_VOIDED)
    const w = mount(N8LedgerPanel, { props: { runId: 11 } })
    await flushPromises()
    expect(w.find('[data-n8-state]').text()).toBe('已作废')
  })

  it('③ Run 列表 N8 摘要条显示「已作废 · 采集未执行」', async () => {
    // RunList 从 workbench store 取 runs —— 先灌 store 再挂载
    const { useWorkbenchStore } = await import('../src/stores/workbench')
    const store = useWorkbenchStore()
    store.runs = [{
      id: 11, stage: 'P0', status: 'VOID', current_node: 'N8',
      params: { task_id: 'T1-马尔芙-1105' },
      nodes: [], artifacts: [],
      n8: {
        has_intent: true, has_receipt: false, has_void: true,
        void_reason: 'N3 BLOCKED：weekly_max',
        pending: false, task_id: 'T1-马尔芙-1105', node_status: 'DONE',
        count: 0, minutes: 0, date: '2026-11-05',
      },
    }]
    const w = mount(RunList)
    await flushPromises()
    const strip = w.find('[data-n8-strip="11"]')
    expect(strip.exists()).toBe(true)
    expect(strip.text()).toContain('已作废')
    expect(strip.text()).toContain('采集未执行')
  })
})
