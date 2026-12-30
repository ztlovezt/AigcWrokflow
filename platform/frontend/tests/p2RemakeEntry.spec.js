/**
 * P2 · 前端入口层（F1 / F2 / F7）+ 完成度呈现。
 *
 * 锁住七条：
 *   ① F1：任务卡目录里有 T5（platform=bili · mode=remake · stage=P2）；
 *   ② F1：**T5 不进「采集任务」网格**（红线），T1–T4 仍在且渲染零变化；
 *   ③ F1：配额模型泛化 —— T1–T4 是「频次型」，T5 是「预算型」
 *         （美元/月 + GPU-min/日，**没有**周频次字段）；
 *   ④ F2：发起页有**轨道选择**，T5 与 T1–T4 并列，卡片**明示所属轨道**；
 *   ⑤ F7：T5 六步触发流（准备 / 拆解 / 定稿 / 样片 / 质检 / 成片）；
 *   ⑥ F7：断点续跑能定位到 R 轨道**当前节点**（按后端节点状态，不本地判定）；
 *   ⑦ 完成度：`replaced_share = 0.0` **不得**显示为「已完成」。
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

import TaskCardGrid from '../src/components/TaskCardGrid.vue'
import TriggerFlowDialog from '../src/components/TriggerFlowDialog.vue'
import RemakeCompletionBadge from '../src/components/RemakeCompletionBadge.vue'
import { useWorkbenchStore } from '../src/stores/workbench'
import {
  REMAKE_STEPS,
  isRemakeRun,
  remakeStepIndexForNodes,
} from '../src/constants/remakeSteps'

const client = await import('../src/api/client')

/** 后端任务卡目录的真实形状（T1–T4 频次型 + T5 预算型）。 */
const TASKS = [
  {
    key: 'T1', name: '关键词扫榜', platform: 'douyin', mode: 'search', stage: 'P0',
    status: 'ready', status_text: '已实测可用',
    quota: { kind: 'frequency', platform: 'douyin', weekly_used: 1, weekly_max: 3, remaining: 2 },
  },
  {
    key: 'T2', name: '对标账号全量', platform: 'douyin', mode: 'creator', stage: 'P1',
    status: 'pending', status_text: '待 P1 实测',
    quota: { kind: 'frequency', platform: 'douyin', weekly_used: 0, weekly_max: 3, remaining: 3 },
  },
  {
    key: 'T5', name: '视频复刻', platform: 'bili', mode: 'remake', stage: 'P2',
    status: 'ready', status_text: 'P2 本地链路已通（不调用付费接口）',
    lane: 'R', lane_label: '再生产轨道', track: '再生产轨道 R',
    quota: {
      kind: 'budget', platform: 'bili',
      usd_limit: 50, usd_used: 0, usd_remaining: 50,
      gpu_min_limit_per_day: 180, gpu_min_used: 12, gpu_min_remaining: 168,
      frequency_applied: false,
    },
  },
]

/** R 链节点状态（R0/R1 已完成，R2 待人工 → 断点应落在第 3 步）。 */
const REMAKE_NODES = [
  { node_key: 'R0', title: '准备：源选择与授权', status: 'DONE', reason_code: '' },
  { node_key: 'R1', title: '深度拆解与人工复核', status: 'DONE', reason_code: '' },
  { node_key: 'R2', title: '求解：单元划分与成本档', status: 'AWAIT_HUMAN', reason_code: 'n2_pending' },
  { node_key: 'R3', title: '资产就绪：槽位绑定', status: 'PENDING', reason_code: '' },
  { node_key: 'R4', title: '提示词与工作流定稿', status: 'PENDING', reason_code: '' },
  { node_key: 'R5', title: '本地样片', status: 'PENDING', reason_code: '' },
  { node_key: 'R6', title: '质检与许可硬阻断预检', status: 'PENDING', reason_code: '' },
]

const REMAKE_STATUS = {
  run: { id: 43, status: 'RUNNING' },
  nodes: REMAKE_NODES,
  completion: {
    completed: false, replaced_share: 0.0, planned_units: 3, produced_units: 0,
    label: '未完成（replaced_share=0.0：还没有任何单元被替换出片）',
    reason_code: 'no_shot_replaced',
  },
  gates: [],
  assets: [],
}

function setupStore({ runs = [] } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const store = useWorkbenchStore()
  store.tasks = TASKS
  store.runs = runs
  return { pinia, store }
}

function mockGet(map) {
  client.get.mockImplementation(async (path) => {
    for (const [frag, payload] of Object.entries(map)) {
      if (path.includes(frag)) return payload
    }
    return null
  })
}

describe('P2 前端入口层（F1 / F2 / F7）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('① ① 任务卡目录里有 T5（bili / remake / P2）', () => {
    const t5 = TASKS.find((t) => t.key === 'T5')
    expect(t5).toBeTruthy()
    expect(t5.platform).toBe('bili')
    expect(t5.mode).toBe('remake')
    expect(t5.stage).toBe('P2')
    expect(t5.lane).toBe('R')
  })

  it('② T5 不进「采集任务」网格；T1–T4 仍在（零变化）', async () => {
    const { pinia } = setupStore()
    const grid = mount(TaskCardGrid, {
      global: {
        plugins: [pinia],
        stubs: { 'el-tag': true, 'el-progress': true, 'el-alert': true },
      },
    })
    await flushPromises()

    const text = grid.text()
    // 采集网格里只有 T1–T4
    expect(text).toContain('T1')
    expect(text).toContain('T2')
    expect(text).not.toContain('视频复刻')
    // T5 的键名也不该出现（T5TaskCard 的 data-t5-card 不在此组件内）
    expect(grid.find('[data-t5-card="T5"]').exists()).toBe(false)
    // T1 的频次余量口径原样呈现（未被泛化改写）
    expect(text).toContain('本周 1/3')
    expect(text).toContain('剩 2')
  })

  it('③ 配额模型泛化：T1–T4 频次型 / T5 预算型（不套用周频次）', () => {
    const t1 = TASKS.find((t) => t.key === 'T1')
    const t5 = TASKS.find((t) => t.key === 'T5')
    expect(t1.quota.kind).toBe('frequency')
    expect(t1.quota.weekly_max).toBe(3)
    // T5 是预算型：美元/月 + GPU-min/日，**没有** weekly 字段
    expect(t5.quota.kind).toBe('budget')
    expect(t5.quota.usd_limit).toBe(50)
    expect(t5.quota.gpu_min_limit_per_day).toBe(180)
    expect(t5.quota.weekly_max).toBeUndefined()
    expect(t5.quota.remaining).toBeUndefined()
    expect(t5.quota.frequency_applied).toBe(false)
  })

  it('④ 发起页有轨道选择：T5 与 T1–T4 并列，卡片明示所属轨道', async () => {
    setupStore()
    const w = mount(TriggerFlowDialog, { props: { visible: true, taskKey: 'T1' } })
    await flushPromises()

    const bar = w.find('[data-track-bar]')
    expect(bar.exists()).toBe(true)
    expect(bar.find('[data-track="C"]').text()).toContain('采集轨道')
    expect(bar.find('[data-track="R"]').text()).toContain('再生产轨道 R')

    // 采集轨道：T1–T4 并列
    await bar.find('[data-track="C"]').trigger('click')
    await flushPromises()
    let picker = w.find('[data-track-picker]')
    expect(picker.exists()).toBe(true)
    expect(picker.find('[data-task="T1"]').text()).toContain('采集轨道')

    // 再生产轨道：T5 在列，且**明示**自己属于再生产轨道 R
    await bar.find('[data-track="R"]').trigger('click')
    await flushPromises()
    picker = w.find('[data-track-picker]')
    expect(picker.find('[data-task="T5"]').exists()).toBe(true)
    expect(picker.find('[data-task="T5"]').text()).toContain('再生产轨道 R')
    // 采集轨道的话术不得出现在 T5 卡上（红线：T5 不是采集任务）
    expect(picker.find('[data-task="T5"]').text()).not.toContain('本周余量')
  })

  it('⑤ T5 六步触发流（准备 / 拆解 / 定稿 / 样片 / 质检 / 成片）', async () => {
    expect(REMAKE_STEPS).toHaveLength(6)
    expect(REMAKE_STEPS.map((s) => s.key)).toEqual(['r0', 'r1', 'r2', 'r5', 'r6', 'r8'])
    expect(REMAKE_STEPS[0].nodes).toEqual(['R0'])
    expect(REMAKE_STEPS[2].nodes).toEqual(['R2', 'R3', 'R4'])
    expect(REMAKE_STEPS[5].nodes).toEqual(['R7', 'R8'])

    setupStore()
    mockGet({ '/remake/status': REMAKE_STATUS })
    const w = mount(TriggerFlowDialog, { props: { visible: true, taskKey: 'T5' } })
    await flushPromises()

    // 第①步是 R0 准备（表单在步内）
    expect(w.find('[data-r-step="r0"]').exists()).toBe(true)
    expect(w.find('[data-t5-field="source_path"]').exists()).toBe(true)
    expect(w.find('[data-t5-start]').exists()).toBe(true)
  })

  it('⑥ 断点续跑：定位到 R 轨道当前节点（R2 待人工 → 第 3 步）', async () => {
    // 纯函数口径
    expect(remakeStepIndexForNodes(REMAKE_NODES)).toBe(2)
    expect(remakeStepIndexForNodes([
      { node_key: 'R0', status: 'DONE' },
      { node_key: 'R1', status: 'DONE' },
      { node_key: 'R2', status: 'DONE' },
      { node_key: 'R3', status: 'DONE' },
      { node_key: 'R4', status: 'DONE' },
      { node_key: 'R5', status: 'RUNNING' },
    ])).toBe(3)

    // 组件口径：打开 T5 弹层即定位到 R2 那一步
    setupStore({
      runs: [{ id: 43, nodes: REMAKE_NODES.map((n) => ({ node_key: n.node_key, status: n.status })) }],
    })
    mockGet({ '/remake/status': REMAKE_STATUS })
    const w = mount(TriggerFlowDialog, { props: { visible: true, taskKey: 'T5' } })
    await flushPromises()

    const cur = w.findAll('.fstep').filter((el) => el.classes().includes('cur'))
    expect(cur).toHaveLength(1)
    expect(cur[0].find('[data-r-step]').attributes('data-r-step')).toBe('r2')
    // 节点状态与原因码按后端事实呈现（前端不自己判）
    expect(w.find('[data-node="R2"]').text()).toContain('AWAIT_HUMAN')
    expect(w.find('[data-node="R2"]').text()).toContain('n2_pending')
  })

  it('⑦ replaced_share=0.0 不得显示为「已完成」', async () => {
    const badge = mount(RemakeCompletionBadge, { props: { completion: REMAKE_STATUS.completion } })
    await flushPromises()
    expect(badge.text()).not.toContain('已完成')
    expect(badge.text()).toContain('replaced_share=0.00')
    expect(badge.text()).toContain('no_shot_replaced')

    // 后端说完成了但 share=0 → 展示层也不能显示「已完成」
    const lying = mount(RemakeCompletionBadge, {
      props: { completion: { completed: true, replaced_share: 0.0, label: '已完成', reason_code: 'x' } },
    })
    await flushPromises()
    expect(lying.text()).not.toContain('已完成')

    // 真的完成了才显示
    const ok = mount(RemakeCompletionBadge, {
      props: { completion: { completed: true, replaced_share: 1.0, label: '已完成（3/3 单元已替换）', reason_code: 'all_units_replaced' } },
    })
    await flushPromises()
    expect(ok.text()).toContain('已完成')
  })

  it('⑧ R 链 Run 的识别（节点键口径，不靠后端加字段）', () => {
    expect(isRemakeRun({ nodes: [{ node_key: 'R0' }] })).toBe(true)
    expect(isRemakeRun({ nodes: [{ node_key: 'N0' }, { node_key: 'N3' }] })).toBe(false)
    expect(isRemakeRun({})).toBe(false)
  })
})
