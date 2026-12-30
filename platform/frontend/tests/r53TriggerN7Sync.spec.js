/**
 * R53（2026-11-25）· 发起页 N7 状态同步与「不回退到新建任务页」。
 *
 * 背景（Run #91 · T1-20261123-持械入宋）：
 *   后端 R53 把 N7 状态改为按**草稿就绪度**判定，就绪时报「可提交正式卡」、
 *   未就绪报「拉片失败」。但发起页的 `n7Reached` 只认「草稿待人审 / 已产出」
 *   → 新状态**不在白名单** → N7 步整步消失 → 弹层退回 N6 步，甚至看起来
 *   像「显示为新的创建扫榜任务」。
 *
 * 锁住的不变量：
 *   ① 「可提交正式卡」「拉片失败」都属于「已走到 N7」→ N7 步必须出现；
 *   ② resume 落到 N7 步（不是 N5/N6 步）；
 *   ③ 标题栏明示「续跑 Run #id」与 N7 状态（不得看起来像新建任务页）；
 *   ④ N7 状态为「已产出」时同样落在 N7 步（不回归）。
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

/** Run #91 同构：采集链闭环 + 已选片 + N6 已产出 + N7 拉片失败/就绪 */
function makeRun(n7Status, n7Extra = {}) {
  return {
    id: 91, stage: 'P0', status: 'DONE', current_node: 'N7',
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
      { id: 6, node_key: 'N7', status: 'FAILED', reason_code: 'draft_failed' },
    ],
    n5: { available: true, batch: 'T1-20261123-持械入宋', files: 3 },
    n6: { available: true, selected: true, aweme_id: '7696912553154235682', status: '已产出' },
    n7: { available: false, selected: true, aweme_id: '7696912553154235682',
          status: n7Status, must_check: 0, ...n7Extra },
  }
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

describe('R53 发起页 N7 状态同步', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    document.body.innerHTML = ''
  })

  it('① 「可提交正式卡」时 N7 步出现且为当前步', async () => {
    seedStore([makeRun('可提交正式卡', { draft_ready: true })])
    const w = mountDialog()
    await flushPromises()
    expect(w.find('.fstep.n7-step').exists()).toBe(true)
    expect(w.find('.fstep.n7-step.cur').exists()).toBe(true)
    w.unmount()
  })

  it('② 「拉片失败」时 N7 步同样出现（不退回 N6 步）', async () => {
    seedStore([makeRun('拉片失败', { draft_ready: false })])
    const w = mountDialog()
    await flushPromises()
    expect(w.find('.fstep.n7-step').exists()).toBe(true)
    expect(w.find('.fstep.n7-step.cur').exists()).toBe(true)
    w.unmount()
  })

  it('③ 标题栏明示续跑 Run 与 N7 状态（不像新建任务页）', async () => {
    seedStore([makeRun('可提交正式卡', { draft_ready: true })])
    const w = mountDialog()
    await flushPromises()
    const sub = w.find('#m-sub').text()
    expect(sub).toContain('续跑 Run #91')
    expect(sub).toContain('N7 可提交正式卡')
    // 不是新建态：仍能拿到恢复的 Run
    expect(w.find('#btn-new-run').exists()).toBe(true)   // 出口仍在（允许开新任务）
    expect(w.find('.fstep.n7-step').exists()).toBe(true) // 但内容是续跑的 N7
    w.unmount()
  })

  it('④ 「已产出」= 任务已完成 → R55 起**仍恢复**（回看态），不再回落新建任务页', async () => {
    // R55（2026-11-25）订正本例：R53 时认为「已产出 → 不 resume」是正确的，
    // 但用户要求「任务完成后仍应保持与该 Run 相关的节点展示和状态一致性，
    // 除非用户明确确认执行新的扫榜任务，不得切换、清空或替换为新任务节点」。
    // 因此 isTaskRecoverable 与 isTaskUnfinished 拆分：已完成也恢复，只是不显示「未完成」态。
    seedStore([makeRun('已产出', { available: true, draft_ready: true })])
    const w = mountDialog()
    await flushPromises()
    // 恢复态：明示续跑 Run #91
    expect(w.find('#m-sub').text()).toContain('续跑 Run #91')
    // N7 步仍出现（节点展示保持一致）
    expect(w.find('.fstep.n7-step').exists()).toBe(true)
    w.unmount()
  })
})
