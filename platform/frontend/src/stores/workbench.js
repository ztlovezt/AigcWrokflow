/**
 * workbenchStore —— 工作台共享业务状态（方案 §3.4）。
 *
 * 职责：tasks / stages / runs / browser / inbox / offline / lastGood。
 * 关键约束：
 *   - 接管现有 5 秒轮询与 60 秒浏览器轮询；
 *   - 任一 GET 失败进入离线兜底，但**保持最后一份有效数据**；
 *   - 不重建正在预览的报告（阶段 2 的 reportStore 独立持有）。
 *
 * 状态边界：DOM 节点、定时器句柄、焦点元素不进 store（见 §3.4 末段）。
 */
import { defineStore } from 'pinia'
import { get, isMock, onOfflineChange } from '../api/client'

/** 轮询节奏（与阶段 0 基线 B-23 一致，迁移不得改变频率）。 */
export const POLL_FAST_MS = 5000
export const POLL_BROWSER_MS = 60000

export const useWorkbenchStore = defineStore('workbench', {
  state: () => ({
    // --- 数据 ---
    tasks: [],
    labels: { nodes: {} },
    inbox: null,
    runs: [],
    stages: null,
    stageSource: null,
    reports: [],
    reportsReadonly: true,
    reportsNote: '',
    browser: null,
    preflight: null,

    // --- 状态 ---
    offline: false,
    firstLoad: true,
    closedRunIds: [],
    highlightRunId: null,

    // --- 定时器句柄（放模块作用域外，存于闭包而非 state） ---
    _timers: null,
  }),

  getters: {
    /** 顶栏待办数。 */
    inboxTotal: (s) => (s.inbox ? s.inbox.total : null),
    /** 阶段条是否处于「展示态」（后端不可达时的回退）。 */
    stageFallback: (s) => !s.stages || !Array.isArray(s.stages.stages),
    /** 模式标识文案（与原页面一致）。 */
    modeText: () => (isMock ? 'mock 模式（验收数据）' : '轮询 5s · 浏览器 60s'),
    /** 是否处于 mock 模式。 */
    mockMode: () => isMock,
  },

  actions: {
    /**
     * 启动轮询。返回停止函数（组件卸载时必须调用，避免残留定时器）。
     * 只在页面级调用一次。
     */
    startPolling() {
      if (this._timers) return () => this.stopPolling()
      onOfflineChange((v) => {
        this.offline = v
      })
      this.tickFast()
      this.renderBrowser()
      const fast = setInterval(() => this.tickFast(), POLL_FAST_MS)
      const browser = setInterval(() => this.renderBrowser(), POLL_BROWSER_MS)
      this._timers = { fast, browser }
      return () => this.stopPolling()
    },

    stopPolling() {
      if (!this._timers) return
      clearInterval(this._timers.fast)
      clearInterval(this._timers.browser)
      this._timers = null
    },

    /** 主轮询：与原单 HTML 的 tickFast() 顺序完全一致。 */
    async tickFast() {
      const labels = await get('/node-labels', 'labels')
      if (labels && labels.nodes) this.labels = labels
      const tt = await get('/task-templates', 'taskTemplates')
      if (tt && tt.tasks) this.tasks = tt.tasks
      await this.renderInbox()
      await this.renderRuns()
      await this.renderStage()
      await this.renderReports()
    },

    async renderInbox() {
      const d = await get('/inbox', 'inbox')
      this.inbox = d
    },

    async renderRuns() {
      const runs = await get('/runs', 'runs')
      if (!runs) {
        // 后端不可达：保留最后一份数据（state.runs 不清空），仅首屏提示
        return
      }
      this.runs = runs
      this.firstLoad = false
    },

    async renderStage() {
      const d = await get('/stage-progress', 'stageProgress')
      this.stages = d && d.stages ? d : null
    },

    async renderReports() {
      const d = await get('/review/reports', 'reviewReports')
      if (!d) return
      this.reports = d.reports || []
      this.reportsReadonly = !!d.readonly
      this.reportsNote = d.note || ''
    },

    async renderBrowser() {
      const [p, pre] = await Promise.all([
        get('/browser/state', 'browser'),
        get('/browser/preflight', 'preflight'),
      ])
      this.browser = p
      this.preflight = pre
    },

    // --- Run 折叠态与高亮（跨轮询存活，见 §4.6） ---

    isRunClosed(id) {
      return this.closedRunIds.includes(id)
    },

    toggleRun(id) {
      if (this.closedRunIds.includes(id)) {
        this.closedRunIds = this.closedRunIds.filter((x) => x !== id)
      } else {
        this.closedRunIds = [...this.closedRunIds, id]
      }
    },

    /** 跳转到指定 Run：展开 → 高亮数秒 → 清除高亮。 */
    highlightRun(id) {
      this.highlightRunId = id
      this.closedRunIds = this.closedRunIds.filter((x) => x !== id)
      setTimeout(() => {
        if (this.highlightRunId === id) this.highlightRunId = null
      }, 4000)
    },
  },
})
