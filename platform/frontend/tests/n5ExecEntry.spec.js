/**
 * 执行页（T1 触发流弹层）N5「派生指标与候选清单」渲染 + 任务恢复选择回归。
 *
 * 背景（联调问题 T1-21，三项）：
 *   ① 节点标识逻辑错误：弹层只恢复 `status === 'RUNNING'` 的 Run，于是
 *      「采集链已完成、N5 派生未做」的 Run（status=DONE，N5=PENDING）不在候选里，
 *      弹层会退而恢复更早的、早已卡死的旧 Run（场景任务 T1-20261110-哈利波特AI二创）。
 *      修复：候选 = 同一任务前缀 且 任务未完成（RUNNING 或 N5 未 DONE），取最新一个。
 *   ② 指向步骤错误：N3 BLOCKED 的 Run 会被错误回落到第 1 步（N0 台账登记）。
 *      修复：BLOCKED/FAILED 的 N3 → 第 2 步（N3 启动采集）。
 *   ③ 板式不一致：N5 的琥珀摘要条只在 Run 列表有，执行页是复刻的第二套样式。
 *      修复：抽出 N5Strip.vue 单一板式，Run 列表与执行页共用。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => null),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import TriggerFlowDialog from '../src/components/TriggerFlowDialog.vue'
import { useWorkbenchStore } from '../src/stores/workbench'

const N5_OK = {
  available: true, batch: 'T1-20261111-马尔芙小姐', files: 3,
  sample_count: 23, candidate_count: 22, hit_count: 9, readonly: true,
}

/** 场景 Run：采集链（N0/N3/N4）已完成，N5 仍 PENDING —— Run#43 同构。 */
const RUN_43 = {
  id: 43, stage: 'P0', status: 'DONE', current_node: 'N4',
  params: { task_id: 'T1-20261111-马尔芙小姐', platform: 'douyin', mode: 'search', keywords: ['马尔芙小姐'] },
  nodes: [
    { id: 1, node_key: 'N0', status: 'DONE' },
    { id: 2, node_key: 'N3', status: 'DONE' },
    { id: 3, node_key: 'N4', status: 'DONE' },
    { id: 4, node_key: 'N5', status: 'PENDING' },
  ],
  n5: N5_OK,
}

/** 旧 Run：N3 阻塞、早已卡死 —— Run#14 同构（T1-20261110-哈利波特AI二创）。 */
const RUN_14 = {
  id: 14, stage: 'P0', status: 'RUNNING', current_node: 'N3',
  params: { task_id: 'T1-20261110-哈利波特AI二创', platform: 'douyin', mode: 'search', keywords: ['马尔芙', '哈利波特'] },
  nodes: [
    { id: 11, node_key: 'N0', status: 'DONE' },
    { id: 12, node_key: 'N3', status: 'BLOCKED', reason_code: 'interval_24h', reason_text: '与上次任务同日，间隔 <24h' },
    { id: 13, node_key: 'N4', status: 'PENDING' },
  ],
  n5: { available: false, batch: 'T1-20261110-哈利波特AI二创', files: 0 },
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

function mountDialog() {
  return mount(TriggerFlowDialog, {
    props: { visible: true, taskKey: 'T1' },
    global: { stubs: { ArtifactRowsPreview: { template: '<div />' } } },
    attachTo: document.body,
  })
}

describe('执行页 N5 渲染与任务恢复（T1-21）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    document.body.innerHTML = ''
  })

  it('恢复「当前未完成任务」：DONE 但 N5 未完成的 Run 优先于更早的 RUNNING Run', async () => {
    seedStore([RUN_14, RUN_43])          // 旧 Run 在前、新 Run 在后
    const wrapper = mountDialog()
    await flushPromises()

    const echo = wrapper.find('#param-echo .pe-task').text()
    expect(echo).toContain('T1-20261111-马尔芙小姐')
    expect(echo).toContain('Run #43')
    // 不该恢复旧的卡死任务
    expect(wrapper.text()).not.toContain('T1-20261110-哈利波特AI二创')
    wrapper.unmount()
  })

  it('N5 成为当前步：采集五步全部 done，N5 步 cur，且板式与 Run 列表一致（琥珀条 + 入口）', async () => {
    seedStore([RUN_43])
    const wrapper = mountDialog()
    await flushPromises()

    const steps = wrapper.findAll('.fstep')
    // 采集五步 + N5 步 + N6 步（N5 有候选清单 → N6 步也出现）
    expect(steps).toHaveLength(7)
    for (const s of steps.slice(0, 5)) expect(s.classes()).toContain('done')
    const n5 = steps[5]
    expect(n5.classes()).toContain('n5-step')
    expect(n5.classes()).toContain('cur')
    expect(n5.find('.ftitle').text()).toBe('N5 派生指标与候选清单')

    // 琥珀摘要条（与 Run 列表同一组件 N5Strip）
    const strip = n5.find('[data-n5-strip]')
    expect(strip.exists()).toBe(true)
    expect(strip.text()).toContain('N5 派生指标与候选清单')
    expect(strip.text()).toContain('候选 22 条')
    expect(strip.text()).toContain('交付物 3 份')
    const btn = n5.find('[data-n5-open]')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    expect(wrapper.emitted('open-n5')[0]).toEqual([43])
    wrapper.unmount()
  })

  it('N3 阻塞的旧 Run：指向 N3 启动采集（第 2 步），不回落成 N0 台账登记', async () => {
    seedStore([RUN_14])
    const wrapper = mountDialog()
    await flushPromises()

    const cur = wrapper.find('.fstep.cur')
    expect(cur.exists()).toBe(true)
    expect(cur.find('.ftitle').text()).toBe('N3 启动采集')
    // 采集链未闭环 → 不出现 N5 步
    expect(wrapper.find('.fstep.n5-step').exists()).toBe(false)
    wrapper.unmount()
  })

  it('N5 交付物未产出：N5 步仍在（pending 态），给「生成派生」按钮（R49 平台代跑）', async () => {
    seedStore([{ ...RUN_43, n5: { available: false, batch: 'B', files: 0 } }])
    const wrapper = mountDialog()
    await flushPromises()

    const n5 = wrapper.find('.fstep.n5-step')
    expect(n5.exists()).toBe(true)
    // R49：N5Strip 在 pending 态仍渲染（虚线琥珀条），文案带「待产出」
    expect(n5.text()).toContain('待产出')
    // 未产出时不给「查看候选」入口，但给「生成派生」平台代跑入口
    expect(n5.find('[data-n5-open]').exists()).toBe(false)
    expect(n5.find('[data-n5-derive]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('轮询翻牌：N5 交付物产出后，入口按钮自动出现（数据取实时 store）', async () => {
    const store = seedStore([{ ...RUN_43, n5: { available: false, batch: 'B', files: 0 } }])
    const wrapper = mountDialog()
    await flushPromises()
    expect(wrapper.find('.fstep.n5-step [data-n5-open]').exists()).toBe(false)

    store.runs = [{ ...RUN_43, n5: N5_OK }]
    await flushPromises()
    expect(wrapper.find('.fstep.n5-step [data-n5-open]').exists()).toBe(true)
    wrapper.unmount()
  })
})
