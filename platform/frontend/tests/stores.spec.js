/**
 * workbenchStore 单测（方案 §8.3「Store 单测」层）。
 *
 * 必测内容（对应方案验收口径）：
 *   - 轮询节拍常量与既有工作台一致（5000 / 60000）；
 *   - 离线兜底：保留最后一份有效数据；
 *   - Run 折叠态跨轮询存活；
 *   - 任务卡状态文案不改判定。
 */
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'

vi.mock('../src/api/client', () => {
  const state = {
    responses: {},
    offlineHandler: null,
    isMock: false,
    lastGood: new Map(),
  }
  return {
    isMock: false,
    get: vi.fn(async (path, key) => {
      if (state.responses[key] === undefined) return null
      return state.responses[key]
    }),
    post: vi.fn(async () => ({ ok: true })),
    onOfflineChange: (fn) => {
      state.offlineHandler = fn
    },
    __state: state,
  }
})

import { useWorkbenchStore, POLL_FAST_MS, POLL_BROWSER_MS } from '../src/stores/workbench'
import { useAnalysisStore, POLL_ANALYZE_MS } from '../src/stores/analysis'
import { useReportStore } from '../src/stores/report'

const client = await import('../src/api/client')

describe('workbenchStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.__state.responses = {}
    client.__state.offlineHandler = null
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('轮询节拍常量与既有工作台一致', () => {
    expect(POLL_FAST_MS).toBe(5000)
    expect(POLL_BROWSER_MS).toBe(60000)
  })

  it('任务卡状态文案原样透出，不在 store 内改判定', async () => {
    client.__state.responses.taskTemplates = {
      tasks: [
        { key: 'T1', name: '关键词扫榜', status: 'ready', status_text: '已实测可用' },
        {
          key: 'T2',
          name: '对标账号全量',
          status: 'pending',
          status_text: '业务已实测·接入中',
          status_detail: '业务已实测 2 次（scripts 侧，共 402 条）',
        },
      ],
    }
    const store = useWorkbenchStore()
    await store.tickFast()
    expect(store.tasks).toHaveLength(2)
    expect(store.tasks[0].status_text).toBe('已实测可用')
    expect(store.tasks[1].status).toBe('pending')
    expect(store.tasks[1].status_detail).toContain('业务已实测')
  })

  it('离线兜底：GET 返回 null 时保留最后一份有效数据', async () => {
    client.__state.responses.runs = [{ id: 1, stage: 'P0', status: 'DONE', nodes: [] }]
    const store = useWorkbenchStore()
    await store.renderRuns()
    expect(store.runs).toHaveLength(1)

    // 后端不可达：get 返回 null
    client.__state.responses.runs = null
    await store.renderRuns()
    // 关键：不清空既有数据
    expect(store.runs).toHaveLength(1)
  })

  it('Run 折叠态跨轮询存活（5 秒轮询不得重置用户操作）', async () => {
    const store = useWorkbenchStore()
    store.toggleRun(7)
    expect(store.isRunClosed(7)).toBe(true)
    await store.renderRuns() // 模拟一次轮询
    expect(store.isRunClosed(7)).toBe(true)
    store.toggleRun(7)
    expect(store.isRunClosed(7)).toBe(false)
  })

  it('高亮 Run 后自动清除高亮态', async () => {
    vi.useFakeTimers()
    const store = useWorkbenchStore()
    store.highlightRun(3)
    expect(store.highlightRunId).toBe(3)
    vi.advanceTimersByTime(4100)
    expect(store.highlightRunId).toBeNull()
  })

  it('startPolling 注册定时器，stopPolling 清理干净', () => {
    vi.useFakeTimers()
    const store = useWorkbenchStore()
    store.startPolling()
    expect(vi.getTimerCount()).toBeGreaterThan(0)
    store.stopPolling()
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('analysisStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.__state.responses = {}
  })

  afterEach(() => {
    useAnalysisStore().stopAll()
    // 必须恢复真实定时器：否则 fake timers 会泄漏到后续用例，
    // 使 reportStore 用例里的 setTimeout 永不触发。
    vi.useRealTimers()
  })

  it('分析轮询节拍 1500ms', () => {
    expect(POLL_ANALYZE_MS).toBe(1500)
  })

  it('同一 Run 不重复发起分析', async () => {
    const store = useAnalysisStore()
    store.analyzingRunIds = [...store.analyzingRunIds, 5]
    const r = await store.start(5)
    expect(r.ok).toBe(false)
    expect(client.post).not.toHaveBeenCalled()
  })

  it('分析完成后记录批次并退出 analyzing 集合', async () => {
    client.__state.responses.analyzeStatus = {
      running: false,
      phase: 'done',
      batch: 'T1-W45-01',
      mode: 'llm',
      findings_count: 4,
      validation: { verified: 4, unverified: 0, error: 0 },
      headline: 'x',
    }
    const store = useAnalysisStore()
    store.analyzingRunIds = [9]
    await store.poll(9)
    expect(store.analyzingRunIds).not.toContain(9)
    expect(store.latestBatchByRun[9]).toBe('T1-W45-01')
    expect(store.analysisByRun[9].findings_count).toBe(4)
  })

  it('stopAll 清理全部定时器（组件卸载不残留）', () => {
    vi.useFakeTimers()
    const store = useAnalysisStore()
    store.startPolling(1)
    store.startPolling(2)
    expect(vi.getTimerCount()).toBe(2)
    store.stopAll()
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('reportStore（阶段 2：页内预览）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.__state.responses = {}
  })

  it('关闭只改预览状态，不清空共享缓存', async () => {
    const store = useReportStore()
    store.reportDetailsByBatch = { 'B1': { headline: 'x' } }
    store.activeBatch = 'B1'
    store.previewVisible = true
    store.close()
    expect(store.previewVisible).toBe(false)
    expect(store.reportDetailsByBatch.B1).toBeTruthy()
  })

  it('快速切换批次时旧响应被作废（不串报告）', async () => {
    const store = useReportStore()
    let seq = 0
    // 先替换实现再发起请求，避免 openBatch 内部先命中缓存分支。
    // 阶段 2 契约：fetchDetail 返回 {ok, data, reason, reasonCode}。
    store.fetchDetail = async (batch) => {
      seq += 1
      const mine = seq
      await new Promise((r) => setTimeout(r, mine === 1 ? 30 : 5))
      return { ok: true, data: { batch, headline: 'x' }, reason: '', reasonCode: '' }
    }
    // 两个请求并发发出：先发 OLD（慢），再发 NEW（快）
    const p1 = store.openBatch('OLD')
    const p2 = store.openBatch('NEW')
    const r1 = await p1
    const r2 = await p2
    expect(r1).toBeNull() // 旧响应被丢弃
    expect(r2.batch).toBe('NEW')
    expect(store.activeBatch).toBe('NEW')
    // 被作废的旧响应不得写入缓存
    expect(store.reportDetailsByBatch.OLD).toBeUndefined()
    expect(store.reportDetailsByBatch.NEW).toBeTruthy()
  })

  it('openBatch 接入只读详情端点并按 batch 缓存', async () => {
    const store = useReportStore()
    const calls = []
    store.fetchDetail = async (batch) => {
      calls.push(batch)
      return { ok: true, data: { batch, headline: 'h' }, reason: '', reasonCode: '' }
    }
    await store.openBatch('B1')
    expect(calls).toEqual(['B1'])
    expect(store.activeDetail.batch).toBe('B1')
    expect(store.previewVisible).toBe(true)
    expect(store.viewMode).toBe('detail')
    // 二次打开走缓存，不再请求
    await store.openBatch('B1')
    expect(calls).toEqual(['B1'])
  })

  it('加载失败时给出真实错误，不返回空报告伪装成功', async () => {
    const store = useReportStore()
    store.fetchDetail = async () => ({
      ok: false, data: null, reason: '报告不存在或已失效', reasonCode: 'report_missing',
    })
    const r = await store.openBatch('GONE')
    expect(r).toBeNull()
    expect(store.error).toContain('报告不存在或已失效')
    expect(store.errorCode).toBe('report_missing')
    expect(store.loading).toBe(false)
    expect(store.reportDetailsByBatch.GONE).toBeUndefined()
  })

  it('两种视图共享 activeBatch，不互相覆盖数据', async () => {
    const store = useReportStore()
    store.fetchDetail = async (batch) => ({
      ok: true, data: { batch, headline: 'h' }, reason: '', reasonCode: '',
    })
    await store.openBatch('B1')
    store.showSummary()
    expect(store.viewMode).toBe('summary')
    expect(store.activeBatch).toBe('B1')
    // 返回详情视图时正文缓存仍在（不重新请求）
    const before = store.reportDetailsByBatch.B1
    await store.showDetail()
    expect(store.viewMode).toBe('detail')
    expect(store.reportDetailsByBatch.B1).toBe(before)
  })

  it('关闭后作废在途请求', async () => {
    const store = useReportStore()
    let resolved = false
    store.fetchDetail = async () => {
      await new Promise((r) => setTimeout(r, 40))
      resolved = true
      return { ok: true, data: { batch: 'B1' }, reason: '', reasonCode: '' }
    }
    const p = store.openBatch('B1')
    store.close()
    await p
    expect(resolved).toBe(true)
    expect(store.previewVisible).toBe(false)
    expect(store.loading).toBe(false)
  })

  it('invalidate 清除指定批次缓存（报告失效后重载）', async () => {
    const store = useReportStore()
    store.reportDetailsByBatch = { B1: { a: 1 }, B2: { b: 2 } }
    store.invalidate('B1')
    expect(store.reportDetailsByBatch.B1).toBeUndefined()
    expect(store.reportDetailsByBatch.B2).toBeTruthy()
  })
})

describe('analysisStore（L-5：长耗时交互）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.__state.responses = {}
    client.post.mockClear()
  })

  afterEach(() => {
    useAnalysisStore().stopAll()
    vi.useRealTimers()
  })

  it('分析进行中保留真实阶段信号（progress_stage / progress_text）', async () => {
    client.__state.responses.analyzeStatus = {
      running: true,
      phase: 'analyzing',
      batch: 'B1',
      progress_stage: 'stage1',
      progress_text: '阶段一：两张表各自有什么（调用模型中）',
      elapsed_sec: 12,
    }
    const store = useAnalysisStore()
    store.analyzingRunIds = [3]
    await store.poll(3)
    expect(store.analysisByRun[3].progress_stage).toBe('stage1')
    expect(store.analysisByRun[3].progress_text).toContain('阶段一')
    // 仍在分析中 → 不退出 analyzing 集合
    expect(store.analyzingRunIds).toContain(3)
  })

  it('cancel 停表、退出 analyzing 集合，且不留悬挂定时器', async () => {
    client.post.mockResolvedValue({ cancelled: true, batch: 'B1' })
    const store = useAnalysisStore()
    store.analyzingRunIds = [4]
    store.startPolling(4)
    const r = await store.cancel(4)
    expect(r.ok).toBe(true)
    expect(store.analyzingRunIds).not.toContain(4)
    expect(store.timers[4]).toBeUndefined()
    expect(store.analysisByRun[4].phase).toBe('cancelled')
  })

  it('retry 前先清理旧定时器与状态，不产生重复任务', async () => {
    client.post.mockResolvedValue({ started: true, batch: 'B1', status: {} })
    const store = useAnalysisStore()
    store.analyzingRunIds = [5]
    store.analysisByRun = { 5: { phase: 'failed' } }
    store.startPolling(5)
    const r = await store.retry(5)
    expect(r.ok).toBe(true)
    expect(store.analyzingRunIds).toContain(5)   // 新一轮已发起
    expect(store.error).toBe('')
    // 同一 Run 再次 start 会被拒绝（不重复发起）
    const again = await store.start(5)
    expect(again.ok).toBe(false)
  })
})
