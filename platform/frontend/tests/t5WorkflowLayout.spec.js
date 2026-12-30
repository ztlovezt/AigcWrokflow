/**
 * T5「视频复刻」工作流执行版式（2026-11-26 用户要求）。
 *
 * 锁住五条：
 *   ① 视觉与 T1 采集轨一致：节点卡用 RunNodeCard 同一板式（业务名为主、技术编号次要、
 *      语义色状态标签、闸门 kind 标注）；
 *   ② 发起入口（T5TaskCard）→ 点击「发起复刻」→ 进入节点状态页（runId 落位 + 节点时间线出现）；
 *   ③ 节点状态与「Run 列表」模块**同源**：发起后主动调 store.renderRuns()，
 *      节点状态页与列表读的是同一张 Run/NodeTask 表；
 *   ④ 闸门 kind 显式标注（human / machine——L0 是机器闸门，不占 M6 决策预算）；
 *   ⑤ R 链 Run 快速切换器（与 Run 列表同源，同一份后端事实）。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import T5RunNodeCard from '../src/components/T5RunNodeCard.vue'
import CreativeProductionPage from '../src/views/CreativeProductionPage.vue'

const client = await import('../src/api/client')

/** R 链节点的真实形状（后端 `_node_view`）。 */
function mkNode(key, status, extra = {}) {
  return {
    node_key: key,
    id: 100 + key.charCodeAt(1),
    title: { R0: '准备：源选择与授权', R1: '深度拆解与人工复核', R2: '求解：单元划分与成本档',
             R3: '资产就绪：槽位绑定', R4: '提示词与工作流定稿', R5: '本地样片',
             R6: '质检与许可硬阻断预检', R7: '成本确认', R8: '2K 拼回与发布终审' }[key] || key,
    stage: { R0: '准备', R1: '拆解', R2: '定稿', R3: '定稿', R4: '定稿',
             R5: '样片', R6: '质检', R7: '质检', R8: '成片' }[key] || '',
    adapter: 'source_adapter',
    status,
    gates: extra.gates || [],
    depends_on: extra.depends_on || [],
    reason_code: extra.reason_code || '',
    reason_text: extra.reason_text || '',
    hint: extra.hint || '',
    progress: extra.progress || {},
    started_at: null,
    finished_at: null,
  }
}

describe('T5RunNodeCard · 节点状态展示（与 T1 采集轨同一视觉）', () => {
  it('① 业务名为主展示位，技术编号次要，状态语义色标签', () => {
    const w = mount(T5RunNodeCard, {
      props: { node: mkNode('R1', 'RUNNING', { gates: ['N1'] }) },
    })
    expect(w.find('.bizname').text()).toBe('深度拆解与人工复核')
    expect(w.find('.tech').text()).toBe('R1')
    expect(w.find('.st').text()).toBe('执行中')
    expect(w.find('.st').classes()).toContain('st-RUNNING')
  })

  it('② 闸门 kind 显式标注：human / machine（L0 是机器闸门）', () => {
    const w = mount(T5RunNodeCard, {
      props: {
        node: mkNode('R6', 'PENDING', { gates: ['N4', 'L0'] }),
        gateKinds: { N4: 'human', L0: 'machine' },
      },
    })
    const gates = w.findAll('.gate')
    expect(gates.length).toBe(2)
    expect(gates[0].text()).toContain('N4 · 人工')
    expect(gates[1].text()).toContain('L0 · 机器')
    expect(gates[1].classes()).toContain('machine')
  })

  it('③ BLOCKED 节点带琥珀色警示 + 原因码', () => {
    const w = mount(T5RunNodeCard, {
      props: { node: mkNode('R1', 'BLOCKED', { reason_code: 'breakdown_not_ready' }) },
    })
    expect(w.find('.node').classes()).toContain('blocked')
    expect(w.find('.reason').text()).toBe('breakdown_not_ready')
  })

  it('④ 点击节点 → emit open（由父组件决定滚动定位或弹层）', async () => {
    const w = mount(T5RunNodeCard, { props: { node: mkNode('R2', 'PENDING') } })
    await w.find('.node').trigger('click')
    expect(w.emitted('open')).toBeTruthy()
    expect(w.emitted('open')[0][0].node_key).toBe('R2')
  })
})

describe('CreativeProductionPage · T5 工作流执行版式', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.get.mockReset()
    client.post.mockReset()
    client.get.mockResolvedValue(null)
    client.post.mockResolvedValue({ ok: true })
  })

  it('⑤ 发起复刻 → 进入节点状态页 + 同步刷新 Run 列表（同源）', async () => {
    // T5 发起返回真实形状
    client.post.mockResolvedValue({
      run: { id: 96, pipeline_key: 'remake.h3.local_to_api.v1', status: 'RUNNING' },
      nodes: [],
    })
    // remake/status 返回节点
    client.get.mockImplementation(async (path) => {
      if (path.includes('/remake/status')) {
        return {
          run: { id: 96, status: 'RUNNING' },
          nodes: [mkNode('R0', 'DONE'), mkNode('R1', 'RUNNING', { gates: ['N1'] })],
          gates: [{ gate: 'N1', kind: 'human', approved: false }],
          assets: [],
        }
      }
      if (path.includes('/remake/plan')) return { available: false }
      if (path === '/services') return { services: [] }
      if (path.includes('/candidates')) return { candidates: [], material_classes: [] }
      return null
    })

    const w = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()

    // 发起前：无节点时间线
    expect(w.find('[data-cp-nodes]').exists()).toBe(false)

    // 点「发起复刻」（T5TaskCard 内部按钮）
    const t5 = w.findComponent({ name: 'T5TaskCard' })
    // 直接调 T5TaskCard 的 start（模拟用户点击）
    await t5.vm.start?.() ?? t5.find('[data-t5-start]').trigger('click')
    await flushPromises()

    // 节点时间线出现
    expect(w.find('[data-cp-nodes]').exists()).toBe(true)
    expect(w.findAllComponents(T5RunNodeCard).length).toBe(2)
  })

  it('⑥ R 链 Run 快速切换器与 Run 列表同源', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const { useWorkbenchStore } = await import('../src/stores/workbench')
    const store = useWorkbenchStore()
    store.runs = [
      { id: 96, pipeline_key: 'remake.h3.local_to_api.v1', status: 'RUNNING', params: { task_id: 'T5-x' } },
      { id: 91, pipeline_key: '', status: 'DONE', params: { task_id: 'T1-x' } },  // 采集轨，不该出现
    ]

    const w = mount(CreativeProductionPage, { global: { plugins: [pinia] } })
    await flushPromises()

    const sw = w.find('[data-cp-run-switch]')
    expect(sw.exists()).toBe(true)
    const opts = sw.findAll('option')
    expect(opts.length).toBe(1)   // 只有 R 链 Run
    expect(opts[0].text()).toContain('复刻')
  })
})
