/**
 * T1 关键词扫榜 · 表单参数绑定与提交链路回归。
 *
 * 覆盖三处真实缺陷（均为浏览器复现确认）：
 *   ① 关键词「切分后为空」（纯标点「，，，」）曾被当作有效值提交成 `keywords: []`
 *      —— 后端拆批得空命令列表 → 任务无法继续执行；
 *   ② N0 台账的 task_id / purpose / account 曾把默认值错译成 placeholder，
 *      任务 ID 恒为空 → ② 步骤必然卡在「任务 ID 不能为空」；
 *   ③ 恢复进行中任务时表单不回显已保存参数，与服务端数据不一致。
 *
 * 分两层：
 *   - 纯函数层（utils/triggerParams）：切分 / 校验 / 组装 / 回显；
 *   - 组件层（TriggerFlowDialog）：真实输入 → 真实提交载荷 → 真实回显。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

// ---- api/client 打桩：排除词为空；/runs/create 回一个带 params 的假 Run ----
const client = await import('../src/api/client')

vi.mock('../src/api/client', () => ({
  get: vi.fn(async (path) => {
    if (path === '/analysis/exclusions') return { keywords: [] }
    return null
  }),
  post: vi.fn(async (path, body) => {
    if (path === '/runs/create') {
      return { id: 99, status: 'PENDING', params: body.params, nodes: [] }
    }
    return { ok: true }
  }),
  isMock: false,
  onOfflineChange: () => {},
}))

import TriggerFlowDialog from '../src/components/TriggerFlowDialog.vue'
import { useWorkbenchStore } from '../src/stores/workbench'
import {
  buildRunParams,
  echoParams,
  ledgerDefaults,
  normalizeList,
  validateParams,
  valuesFromRun,
} from '../src/utils/triggerParams'

const T1_FIELDS = [
  { key: 'keywords', label: '关键词（逗号分隔，每批 ≤3 词）', type: 'text', required: true, parse: 'csv', list: true },
  { key: 'planned_count', label: '单批条数上限', type: 'number', value: 20, min: 1, max: 300 },
  { key: 'planned_minutes', label: '预估耗时（分钟）', type: 'number', value: 10, min: 1, max: 40 },
]
const T3_FIELDS = [
  { key: 'specified_ids', label: '内容 ID（逗号分隔）', type: 'text', required: true, parse: 'csv' },
  { key: 'planned_count', label: '单批条数上限', type: 'number', value: 1, min: 1, max: 300 },
]

// ---------------------------------------------------------------- 纯函数层

describe('triggerParams · 纯逻辑', () => {
  it('normalizeList 按中英文逗号/分号/空白切分，去空保序去重', () => {
    expect(normalizeList('AI短剧,AI漫剧')).toEqual(['AI短剧', 'AI漫剧'])
    expect(normalizeList('AI短剧，AI漫剧')).toEqual(['AI短剧', 'AI漫剧'])
    expect(normalizeList('AI短剧 AI漫剧')).toEqual(['AI短剧', 'AI漫剧'])
    expect(normalizeList('AI短剧,,， AI漫剧,AI短剧')).toEqual(['AI短剧', 'AI漫剧'])
  })

  it('normalizeList 对纯标点返回空数组（无效输入的识别依据）', () => {
    expect(normalizeList('，，，')).toEqual([])
    expect(normalizeList('   ')).toEqual([])
    expect(normalizeList('')).toEqual([])
  })

  it('validateParams：关键词为空 → 不通过并给出明确提示', () => {
    const r = validateParams(T1_FIELDS, { keywords: '', planned_count: 20, planned_minutes: 10 })
    expect(r.ok).toBe(false)
    expect(r.error).toContain('请填写')
    expect(r.error).toContain('关键词')
  })

  it('validateParams：关键词纯标点 → 不通过（回归：曾提交出空数组）', () => {
    const r = validateParams(T1_FIELDS, { keywords: '，，，', planned_count: 20, planned_minutes: 10 })
    expect(r.ok).toBe(false)
    expect(r.error).toContain('没有有效内容')
    expect(r.values.keywords).toBeUndefined()
  })

  it('validateParams：关键词正常 → 通过且归一为列表', () => {
    const r = validateParams(T1_FIELDS, { keywords: ' AI短剧 , AI漫剧 ', planned_count: 20, planned_minutes: 10 })
    expect(r.ok).toBe(true)
    expect(r.values.keywords).toEqual(['AI短剧', 'AI漫剧'])
    expect(r.values.planned_count).toBe(20)
  })

  it('validateParams：数字越界 → 不通过（≤300 条 / ≤40 分钟）', () => {
    const over = validateParams(T1_FIELDS, { keywords: 'A', planned_count: 999, planned_minutes: 10 })
    expect(over.ok).toBe(false)
    expect(over.error).toContain('300')
    const over2 = validateParams(T1_FIELDS, { keywords: 'A', planned_count: 20, planned_minutes: 999 })
    expect(over2.ok).toBe(false)
    expect(over2.error).toContain('40')
  })

  it('validateParams：T3 的 specified_ids 存回字符串（后端要字符串）', () => {
    const r = validateParams(T3_FIELDS, { specified_ids: '7700063781140942080', planned_count: 1 })
    expect(r.ok).toBe(true)
    expect(r.values.specified_ids).toBe('7700063781140942080')
  })

  it('buildRunParams：结构与归档版一致，demo 标记只在勾选时带', () => {
    const params = buildRunParams({
      tpl: { platform: 'douyin' },
      mode: 'search',
      values: { keywords: ['AI短剧'] },
      taskId: 'T1-20261110-1200',
      demo: false,
    })
    expect(params).toEqual({
      platform: 'douyin',
      mode: 'search',
      task_id: 'T1-20261110-1200',
      keywords: ['AI短剧'],
    })
    const demo = buildRunParams({
      tpl: { platform: 'douyin' }, mode: 'search', values: { keywords: ['A'] }, taskId: 'T', demo: true,
    })
    expect(demo.demo).toBe(true)
  })

  it('ledgerDefaults：台账字段必须有真实初值（回归：曾只有 placeholder）', () => {
    const d = ledgerDefaults({ tpl: { name: '关键词扫榜' }, run: null, taskId: 'T1-20261110-1200' })
    expect(d.task_id).toBe('T1-20261110-1200')
    expect(d.purpose).toBe('关键词扫榜｜页面触发')
    expect(d.account).toBe('socks-A')
  })

  it('ledgerDefaults：已有 Run 时回显 Run 里保存的 task_id', () => {
    const d = ledgerDefaults({
      tpl: { name: '关键词扫榜' },
      run: { params: { task_id: 'T1-哈利波特' } },
      taskId: 'T1-20261110-1200',
    })
    expect(d.task_id).toBe('T1-哈利波特')
  })

  it('valuesFromRun：回显已保存参数（数组回填为逗号串，可直接进文本框）', () => {
    const out = valuesFromRun({ params: { keywords: ['AI短剧', 'AI漫剧'], planned_count: 30 } }, T1_FIELDS)
    expect(out.keywords).toBe('AI短剧,AI漫剧')
    expect(out.planned_count).toBe(30)
  })

  it('valuesFromRun：也接受含 .fields 的表单定义对象（防止传错形态导致不可迭代）', () => {
    const out = valuesFromRun(
      { params: { keywords: ['AI短剧'] } },
      { fields: T1_FIELDS },
    )
    expect(out.keywords).toBe('AI短剧')
  })

  it('echoParams：回显直接取自 Run.params（回显 ≡ 已保存数据）', () => {
    const rows = echoParams({
      params: {
        mode: 'search',
        keywords: ['AI短剧', 'AI漫剧'],
        planned_count: 20,
        planned_minutes: 10,
        platform: 'douyin',
        task_id: 'T1-20261110-1200',
      },
    })
    const m = Object.fromEntries(rows.map((r) => [r.k, r.v]))
    expect(m['关键词']).toBe('AI短剧、AI漫剧')
    expect(m['单批条数上限']).toBe('20')
    expect(m['平台']).toBe('douyin')
    expect(m['任务 ID']).toBe('T1-20261110-1200')
  })
})

// ---------------------------------------------------------------- 组件层

describe('TriggerFlowDialog · T1 参数链路', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    const store = useWorkbenchStore()
    store.tasks = [
      {
        key: 'T1', name: '关键词扫榜', platform: 'douyin', mode: 'search',
        stage: 'P0', status: 'ready', quota: { remaining: 3 },
      },
    ]
    store.runs = []
    client.post.mockClear()
    client.get.mockClear()
  })

  async function openT1() {
    const w = mount(TriggerFlowDialog, { props: { visible: true, taskKey: 'T1' } })
    await flushPromises()
    return w
  }

  it('① 关键词为空 → 提交前提示并阻止提交（不发请求）', async () => {
    const w = await openT1()
    await w.find('#fld-keywords').setValue('')
    await w.find('#btn-confirm').trigger('click')
    await flushPromises()
    expect(w.find('#ferr').text()).toContain('请填写')
    expect(client.post).not.toHaveBeenCalled()
  })

  it('② 关键词为纯标点 → 拦截，不提交空数组（回归核心用例）', async () => {
    const w = await openT1()
    await w.find('#fld-keywords').setValue('，，，')
    await w.find('#btn-confirm').trigger('click')
    await flushPromises()
    expect(w.find('#ferr').text()).toContain('没有有效内容')
    const calls = client.post.mock.calls.filter((c) => c[0] === '/runs/create')
    expect(calls).toHaveLength(0)
  })

  it('③ 关键词输入值正确带入任务参数并随表单提交', async () => {
    const w = await openT1()
    await w.find('#fld-keywords').setValue('AI短剧,AI漫剧,短剧制作')
    await w.find('#btn-confirm').trigger('click')
    await flushPromises()
    const call = client.post.mock.calls.find((c) => c[0] === '/runs/create')
    expect(call).toBeTruthy()
    expect(call[1].params.keywords).toEqual(['AI短剧', 'AI漫剧', '短剧制作'])
    expect(call[1].params.mode).toBe('search')
    expect(call[1].params.platform).toBe('douyin')
    expect(call[1].params.task_id).toMatch(/^T1-\d{8}-\d{4}$/)
  })

  it('④ 进入②后：任务 ID 有真实初值（可继续登记，不再卡「任务 ID 不能为空」）', async () => {
    const w = await openT1()
    await w.find('#fld-keywords').setValue('AI短剧')
    await w.find('#btn-confirm').trigger('click')
    await flushPromises()
    const taskIdInput = w.find('#fld-task_id')
    expect(taskIdInput.exists()).toBe(true)
    expect(taskIdInput.element.value).toMatch(/^T1-\d{8}-\d{4}$/)
    expect(w.find('#fld-purpose').element.value).toBe('关键词扫榜｜页面触发')
    expect(w.find('#fld-account').element.value).toBe('socks-A')
  })

  it('⑤ ②步骤回显已保存参数，且与已保存任务数据一致', async () => {
    const w = await openT1()
    await w.find('#fld-keywords').setValue('AI短剧,AI漫剧')
    await w.find('#btn-confirm').trigger('click')
    await flushPromises()
    const echo = w.find('#param-echo')
    expect(echo.exists()).toBe(true)
    const text = echo.text()
    expect(text).toContain('AI短剧')
    expect(text).toContain('AI漫剧')
    expect(text).toContain('20') // planned_count
    // 回显值与已保存 Run.params 逐项一致
    const saved = client.post.mock.calls.find((c) => c[0] === '/runs/create')[1].params
    expect(text).toContain(String(saved.planned_count))
    expect(text).toContain(String(saved.platform))
  })

  it('⑥ 恢复进行中任务：回显服务端已保存的关键词，不空白、不报错', async () => {
    const store = useWorkbenchStore()
    store.runs = [
      {
        id: 77,
        status: 'RUNNING',
        params: {
          platform: 'douyin',
          mode: 'search',
          task_id: 'T1-20261110-哈利波特',
          keywords: ['马尔芙', '哈利波特'],
          planned_count: 30,
          planned_minutes: 10,
        },
        nodes: [
          { node_key: 'N0', status: 'DONE' },
          { node_key: 'N3', status: 'PENDING' },
          { node_key: 'N4', status: 'PENDING' },
        ],
      },
    ]
    const w = await openT1()
    // 恢复路径不得抛错（曾因传错字段形态导致整个弹层渲染失败）
    expect(w.find('#modal').exists()).toBe(true)
    const echo = w.find('#param-echo')
    expect(echo.exists()).toBe(true)
    const text = echo.text()
    expect(text).toContain('马尔芙')
    expect(text).toContain('哈利波特')
    expect(text).toContain('30') // 服务端已存的 planned_count
    // 已保存的 task_id 也要回显（恢复后可能停在任意后续步骤，故断言回显区而非输入框）
    expect(text).toContain('T1-20261110-哈利波特')
  })
})
