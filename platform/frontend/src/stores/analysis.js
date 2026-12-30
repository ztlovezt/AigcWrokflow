/**
 * analysisStore —— N4.5「产物分析」的发起与进度（方案 §3.4）。
 *
 * 职责：analyzingRunIds / analysisByRun / latestBatchByRun / 分析错误。
 * 关键约束：
 *   - 复用既有 analyze / analyze-status 端点，**不改后端语义**；
 *   - 同一 Run 不重复发起（后端幂等 + 前端 analyzing 集合双重保证）；
 *   - 组件卸载不遗留重复定时器（stopAll 由 WorkbenchPage 生命周期调用）。
 *
 * 阶段 2（L-5）新增：
 *   - progress_stage / progress_text —— 来自 analyzer 自己的 stdout 标记解析，
 *     是**真实阶段信号**（阶段一 / 阶段二 / 降级 / 完成），不是前端臆造的进度；
 *   - cancel() —— 真正取消分析（后端终止子进程），取消后停表、不留悬挂定时器；
 *   - retry() —— 失败后可重试，且不产生重复任务。
 */
import { defineStore } from 'pinia'
import { get, post } from '../api/client'

/** 分析进度轮询间隔（与阶段 0 基线 B-23 一致）。 */
export const POLL_ANALYZE_MS = 1500

export const useAnalysisStore = defineStore('analysis', {
  state: () => ({
    analyzingRunIds: [],
    analysisByRun: {},
    latestBatchByRun: {},
    error: '',
    /** 定时器句柄：按 runId 存，组件卸载时统一清理。 */
    timers: {},
  }),

  actions: {
    isAnalyzing(runId) {
      return this.analyzingRunIds.includes(runId)
    },

    /** 发起分析：POST → 起轮询。
     *  opts.force：显式重跑（报告已产出时列表页入口被冻结，只有显式入口才传）。 */
    async start(runId, opts = {}) {
      if (this.isAnalyzing(runId)) return { ok: false, reason: '分析进行中' }
      const r = await post(`/runs/${runId}/analyze`, { mode: 'llm', ...(opts.force ? { force: true } : {}) })
      if (!r || r.blocked) {
        const reason = !r
          ? '后端不可达'
          : r.reason || r.reason_text || r.detail || '未知原因'
        // 幂等：服务端说「正在分析中」不是失败 —— 它确实在跑。
        // 刷新页面后再点「产物分析」时，若按失败处理就只会弹一个错误框，
        // 页面上看不到进行态与取消入口（用户会以为分析没起来）。
        if (/正在分析中/.test(reason)) {
          if (!this.isAnalyzing(runId)) {
            this.analyzingRunIds = [...this.analyzingRunIds, runId]
          }
          this.error = ''
          this.startPolling(runId)
          return { ok: true, batch: '' }
        }
        this.error = reason
        return { ok: false, reason: this.error }
      }
      this.analyzingRunIds = [...this.analyzingRunIds, runId]
      this.error = ''
      this.startPolling(runId)
      return { ok: true, batch: (r.status && r.status.batch) || r.batch || '' }
    },

    /**
     * 失败后重试（L-5）。
     * 关键：先确保旧定时器停掉、analyzing 集合里没有本 Run，再重新发起——
     * 否则会出现「同一 Run 重复发起」或旧轮询把新结果覆盖。
     */
    async retry(runId) {
      this.stopPolling(runId)
      this.analyzingRunIds = this.analyzingRunIds.filter((x) => x !== runId)
      this.error = ''
      const next = { ...this.analysisByRun }
      delete next[runId]
      this.analysisByRun = next
      return await this.start(runId)
    },

    /**
     * **显式重跑**（2026-11-14）：报告已产出后的重跑通道。
     * 列表页「产物分析」入口在报告已产出时被冻结（后端也会 409 兜底），
     * 重跑只能从这里发起——带 force + 调用方二次确认。
     */
    async rerun(runId) {
      this.stopPolling(runId)
      this.analyzingRunIds = this.analyzingRunIds.filter((x) => x !== runId)
      this.error = ''
      return await this.start(runId, { force: true })
    },

    /** 单次拉取分析状态。 */
    async poll(runId) {
      const d = await get(`/runs/${runId}/analyze-status`, 'analyzeStatus')
      if (!d) return null // 后端不可达，下轮再试
      if (d.running) {
        // 进行中：把真实阶段信号带进 store（供 UI 显示可区分的文案）
        this.analysisByRun = {
          ...this.analysisByRun,
          [runId]: { ...(this.analysisByRun[runId] || {}), ...d },
        }
        return d
      }
      this.analyzingRunIds = this.analyzingRunIds.filter((x) => x !== runId)
      this.analysisByRun = { ...this.analysisByRun, [runId]: d }
      if (d.batch) {
        this.latestBatchByRun = { ...this.latestBatchByRun, [runId]: d.batch }
      }
      if (d.phase === 'failed') {
        this.error = d.error || '未知原因'
      }
      return d
    },

    /** 起轮询（1500ms，与既有工作台一致）。 */
    startPolling(runId) {
      if (this.timers[runId]) clearInterval(this.timers[runId])
      this.timers[runId] = setInterval(async () => {
        const d = await this.poll(runId)
        if (d && !d.running) this.stopPolling(runId)
      }, POLL_ANALYZE_MS)
    },

    stopPolling(runId) {
      if (this.timers[runId]) {
        clearInterval(this.timers[runId])
        delete this.timers[runId]
      }
    },

    /**
     * 取消分析（L-5）。
     * 调后端取消端点真正终止 analyzer 子进程，然后立即停表、清理状态——
     * **不留悬挂定时器**。
     */
    async cancel(runId) {
      this.stopPolling(runId)
      this.analyzingRunIds = this.analyzingRunIds.filter((x) => x !== runId)
      const res = await post(`/runs/${runId}/analyze-cancel`, {})
      const cancelled = !!(res && res.cancelled)
      this.analysisByRun = {
        ...this.analysisByRun,
        [runId]: {
          ...(this.analysisByRun[runId] || {}),
          running: false,
          phase: cancelled ? 'cancelled' : 'failed',
          error: cancelled ? '分析已取消' : (res && res.reason) || '取消失败',
        },
      }
      return { ok: cancelled, reason: (res && res.reason) || '' }
    },

    stopAll() {
      Object.keys(this.timers).forEach((k) => clearInterval(this.timers[k]))
      this.timers = {}
    },
  },
})
