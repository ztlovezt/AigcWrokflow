/**
 * N1 提交后的状态流转与下一步指引 + N7 brief 映射归属（2026-11-27 修复）。
 *
 *   ① 提交 N1 后**节点状态立即更新**（后端已同步推进），界面要显示出来；
 *   ② 提交后必须有**明确的下一步指引**（前端只呈现后端 next_action）；
 *   ③ 「N7 brief → 创作槽位」**不再出现在 N1 面板**（它服务 R4）；
 *   ④ R4 节点上出现该映射入口。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import CreativeProductionPage from '../src/views/CreativeProductionPage.vue'
import RemakePanel from '../src/components/RemakePanel.vue'

const client = await import('../src/api/client')

const node = (key, title, status, extra = {}) => ({
  node_key: key, id: key, title, stage: 'P1', adapter: '', status,
  gates: [], depends_on: [], reason_code: '', reason_text: '', hint: '',
  gate_target_hash: '', progress: {}, review_packet: [], content_map: {},
  units: [], infeasible_units: [], reference_bindings: [],
  started_at: null, finished_at: null,
  next_action: { next_node: '', next_title: '', next_gate: '', next_hint: '', action: 'wait' },
  review_summary: {
    review: { total: 0, need_review: 0 },
    slots: { total: 0, need_review: 0 },
    units: { total: 0, infeasible: 0 },
    gate: '', at_gate: false, blocked: false, pending: false,
  },
  ...extra,
})

const STATUS = {
  run: { id: 118, status: 'RUNNING', pipeline_key: 'remake.h3.local_to_api.v1' },
  pipeline: {
    key: 'remake.h3.local_to_api.v1', version: 1, title: 'R 链',
    definition_sha256: 'd'.repeat(64),
    human_gates: ['N1'], machine_gates: ['L0'],
    decision_budget: { count: 6, max: 6, exceeded: false, machine_gates: ['L0'] },
  },
  nodes: [
    node('R0', '准备：源选择与授权', 'DONE', {
      next_action: { next_node: 'R1', next_title: '深度拆解与人工复核', next_gate: 'N1',
                     next_hint: '待人工闸门 N1 决策', action: 'start_next_node' },
    }),
    node('R1', '深度拆解与人工复核', 'AWAIT_HUMAN', {
      gates: ['N1'], gate_target_hash: 'b'.repeat(64),
      review_packet: [{ index: 1, start: 0, end: 4.8, duration: 4.8, layout: 'single',
                        label: 'ai_video', confidence: 0.69, description: '测试描述',
                        needs_review: true }],
      review_summary: {
        review: { total: 22, need_review: 20 },
        slots: { total: 0, need_review: 0 },
        units: { total: 0, infeasible: 0 },
        gate: 'N1', at_gate: true, blocked: false, pending: true,
      },
      next_action: { next_node: 'R1', next_title: '', next_gate: 'N1',
                     next_hint: '待人工闸门 N1 决策（在下方复核表单给出结论）', action: 'wait' },
    }),
    node('R2', '求解：单元划分与成本档', 'PENDING', {
      next_action: { next_node: 'R2', next_title: '', next_gate: '',
                     next_hint: '启动该节点继续', action: 'start_this_node' },
    }),
    node('R4', '提示词与工作流定稿', 'PENDING', {
      next_action: { next_node: 'R4', next_title: '', next_gate: '',
                     next_hint: '定稿：需先完成「N7 brief → 创作槽位」转换',
                     action: 'start_this_node' },
    }),
  ],
  assets: [], attempts: [],
  gates: [
    { gate: 'N1', kind: 'human', approved: false, decision_count: 0 },
    { gate: 'N2', kind: 'human', approved: false, decision_count: 0 },
  ],
  completion: { available: false },
  plan: { available: false, unresolved: [], units: [] },
  orchestration: { active: false, state: '', stage: '' },
}

function mockGet(map) {
  client.get.mockImplementation(async (path) => {
    for (const key of Object.keys(map)) if (path.includes(key)) return map[key]
    return null
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  client.post.mockResolvedValue({ ok: true })
  mockGet({
    '/remake/status': STATUS,
    '/remake/decompose/status': { state: '', phase: 'idle' },
    '/remake/plan': { available: false },
    '/remake/sources/candidates': { candidates: [], material_classes: [] },
    '/services': { services: [], blocking: [], all_ok: false },
  })
})

describe('N1 提交反馈 + N7 brief 归属', () => {
  it('① 提交 N1 后节点状态更新 + 显示下一步指引', async () => {
    client.post.mockImplementation(async (path) => {
      if (path === '/decisions') {
        return {
          id: 41, gate: 'N1', verdict: 'approve', advanced: true,
          node_key: 'R1', node_status: 'DONE',
          next_action: { action: 'start_next_node', next_node: 'R2',
                         next_title: '求解：单元划分与成本档',
                         next_hint: '启动该节点继续' },
        }
      }
      return { ok: true }
    })
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    // 指向 Run#118
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') {
        return { run: { id: 118, pipeline_key: 'remake.h3.local_to_api.v1' } }
      }
      if (path === '/decisions') {
        return { id: 41, gate: 'N1', verdict: 'approve', advanced: true,
                 node_key: 'R1', node_status: 'DONE',
                 next_action: { action: 'start_next_node', next_node: 'R2',
                                next_hint: '启动该节点继续' } }
      }
      return { ok: true }
    })
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()

    // 下一步指引区存在（内容来自后端 next_action）
    const hint = page.find('[data-cp-next-hint]')
    expect(hint.exists()).toBe(true)
    expect(hint.find('[data-cp-next-node]').text()).toBe('R1')
    expect(hint.find('[data-cp-next-text]').text()).toContain('N1')
  })

  it('② 提交后把后端返回的「下一步」说清楚', async () => {
    client.post.mockImplementation(async (path) => {
      if (path === '/decisions') {
        return { id: 41, gate: 'N1', verdict: 'approve', advanced: true,
                 node_key: 'R1', node_status: 'DONE',
                 next_action: { action: 'start_next_node', next_node: 'R2',
                                next_hint: '启动该节点继续' } }
      }
      return { ok: true }
    })
    const panel = mount(RemakePanel, { props: { runId: 118, showPipeline: false } })
    await flushPromises()
    await panel.find('[data-rp-verdict]').setValue('approve')
    await panel.find('[data-rp-frames]').setValue('t=0.30 sha256=ab12cd34ef56')
    await panel.find('[data-rp-submit]').trigger('click')
    await flushPromises()
    const ok = panel.find('.rf-ok')
    expect(ok.exists()).toBe(true)
    expect(ok.text()).toContain('N1')
    // 提交请求带上了被审对象的哈希（绑定对象，不改写它）
    const call = client.post.mock.calls.find(([p]) => p === '/decisions')
    expect(call).toBeTruthy()
    expect(call[1].target_hash).toBe('b'.repeat(64))
  })

  it('③ N1 面板内**不再有**「N7 brief → 创作槽位」按钮', async () => {
    const panel = mount(RemakePanel, { props: { runId: 118, showPipeline: false } })
    await flushPromises()
    expect(panel.find('[data-rp-brief-btn]').exists()).toBe(false)
  })

  it('④ R4 的创作语义映射入口在**节点弹层**里（不再是页面常驻区）', async () => {
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') return { run: { id: 118 } }
      return { ok: true }
    })
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()

    // 页面**不再**有常驻的 R4 映射区（2026-11-27：改为节点弹层）
    expect(page.find('[data-r4-brief-mapping]').exists()).toBe(false)

    // 点 R4 节点卡 → 弹层里出现该入口（精确匹配 `data-r-node="R4"`）
    const r4card = page.find('[data-r-node="R4"]')
    expect(r4card.exists()).toBe(true)
    await r4card.trigger('click')
    await flushPromises()
    const box = page.find('[data-r4-brief-mapping]')
    expect(box.exists()).toBe(true)
    expect(box.find('[data-r4-brief-btn]').text()).toContain('创作槽位')
  })

  it('⑤ 节点卡显示后端给的下一步', async () => {
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') return { run: { id: 118 } }
      return { ok: true }
    })
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()
    const cards = page.findAll('[data-r-node-next]')
    expect(cards.length).toBeGreaterThan(0)
    const texts = cards.map((c) => c.text()).join(' | ')
    expect(texts).toContain('N1')          // R0 → 指向 R1 的 N1 闸门
    expect(texts).toContain('创作槽位')      // R4 → brief 映射
  })

  it('⑥ 点 R1 卡片弹层出 N1 表单；提交成功后弹层关闭', async () => {
    client.post.mockImplementation(async (path) => {
      if (path === '/decisions') {
        return { id: 41, gate: 'N1', verdict: 'approve', advanced: true,
                 node_key: 'R1', node_status: 'DONE',
                 next_action: { action: 'start_next_node', next_node: 'R2',
                                next_hint: '启动该节点继续' } }
      }
      return { ok: true }
    })
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') {
        return { run: { id: 118, pipeline_key: 'remake.h3.local_to_api.v1' } }
      }
      if (path === '/decisions') {
        return { id: 41, gate: 'N1', verdict: 'approve', advanced: true,
                 node_key: 'R1', node_status: 'DONE',
                 next_action: { action: 'start_next_node', next_node: 'R2',
                                next_hint: '启动该节点继续' } }
      }
      return { ok: true }
    })
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()

    // 页面**不再**常驻 N1 表单
    expect(page.find('[data-rnd-review]').exists()).toBe(false)

    // 点 R1 卡片 → 弹层出现 N1 表单
    // ⚠️ 用 `data-r-node="R1"` **精确**匹配：卡片文本里 R0 也会出现「R1」（下一步文案）
    const findR1 = () => page.find('[data-r-node="R1"]')
    expect(findR1().exists()).toBe(true)
    await findR1().trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-review]').exists()).toBe(true)
    expect(page.find('[data-rp-verdict]').exists()).toBe(true)
    // 弹层标题说明是哪个节点
    expect(page.find('[data-rnd-title]').text()).toContain('深度拆解')

    // 提交 → 弹层自动关闭
    await page.find('[data-rp-verdict]').setValue('approve')
    await page.find('[data-rp-frames]').setValue('t=0.30 sha256=ab12cd34ef56')
    await page.find('[data-rp-submit]').trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-review]').exists()).toBe(false)

    // 再次点 R1 卡片 → **能重新弹出**（有未处理事项时可继续看）
    await findR1().trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-review]').exists()).toBe(true)
  })

  it('⑦ 节点卡显示后端给的「待处理」标识', async () => {
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') return { run: { id: 118 } }
      return { ok: true }
    })
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()
    const badges = page.findAll('[data-r-node-pending]')
    expect(badges.length).toBeGreaterThan(0)
    expect(badges.map((b) => b.text()).join(' | ')).toContain('N1')
  })
})
