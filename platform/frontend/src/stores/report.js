/**
 * reportStore —— N4.5 批次报告列表与按批次的详情缓存（方案 §3.4）。
 *
 * 职责：reportList / reportDetailsByBatch / activeBatch / previewVisible / viewMode / loading / error。
 * 关键约束：
 *   - 按 batch 缓存详情；
 *   - 打开新批次时作废旧请求，防止慢响应覆盖新报告；
 *   - 关闭只改变预览状态，不清空共享缓存；
 *   - **不产生第二份数字**：详情全部来自后端只读出口 /api/review/reports/{batch}，
 *     前端不重算统计、不重做证据回查、不重判时效性。
 *
 * 阶段 2 起：fetchDetail 接入真实详情端点；viewMode 支持 summary / detail 两种视图。
 *
 * M2 B-2′/B-3（新增）：N4.5 三档决议 —— loadDecision / submitDecision /
 * confirmGroups。**前端不做本地判定**：阻断与状态一律由后端返回原因码，
 * 前端只呈现（v3 §9 P1.5 硬约束）。
 */
import { defineStore } from 'pinia'
import { get, getWithMeta, post } from '../api/client'

/** 视图模式：分析摘要 / 完整报告——同一弹层的两种视图（方案 §5.3）。 */
export const VIEW_SUMMARY = 'summary'
export const VIEW_DETAIL = 'detail'

/**
 * 决议徽标文案（**只呈现后端给的 verdict/decision_status，不自判**）。
 * 后端 `core.review_decision.DECISION_STATUS` 与 VERDICT_TO_STATUS 同一口径。
 */
export const DECISION_STATUS_CN = {
  none: '未裁决',
  approved: '已通过',
  partial: '部分通过',
  revised: '待修改',
  rejected: '已驳回',
}

/** verdict → 徽标状态（列表徽标用；列表端点只给 verdict 字段）。 */
export const VERDICT_TO_STATUS = {
  approve: 'approved',
  partial: 'partial',
  revise: 'revised',
  reject: 'rejected',
}

/** 在途的决议读回（同一批次并发调用只发一次请求）。 */
const decisionInflight = new Map()

export const useReportStore = defineStore('report', {
  state: () => ({
    reportList: [],
    reportDetailsByBatch: {},
    activeBatch: null,
    previewVisible: false,
    /** 'summary' | 'detail' —— 同一弹层的两种视图 */
    viewMode: VIEW_SUMMARY,
    loading: false,
    error: '',
    /** 错误码：'report_missing' | 'report_corrupted' | 'offline' | '' */
    errorCode: '',
    /** 请求序号：只有最新一次请求的结果可以落地（作废旧响应）。 */
    requestSeq: 0,
    // ---- M2：N4.5 决议 ----
    /** batch → 决议（后端返回；null = 该批次尚无决议） */
    decisionByBatch: {},
    /** batch → 当前 findings.json 的内容哈希（提交时回传做版本闸门） */
    decisionHashByBatch: {},
    /** 决议提交中（防重复提交） */
    decisionSaving: false,
    /** 决议提交失败的原因码（后端给的，前端只呈现） */
    decisionErrorCode: '',
    decisionErrorText: '',
    /** 弹层是否处于「裁决模式」（从列表「裁决」按钮进来） */
    decisionMode: false,
  }),

  getters: {
    /** 当前批次的详情（可能为空——尚未加载或加载失败）。 */
    activeDetail: (s) => (s.activeBatch ? s.reportDetailsByBatch[s.activeBatch] || null : null),
    /** 当前批次是否已有缓存（决定打开时是秒开还是显示加载态）。 */
    hasCachedDetail: (s) => (s.activeBatch ? !!s.reportDetailsByBatch[s.activeBatch] : false),
    /** 是否处于报告详情视图。 */
    isDetailView: (s) => s.viewMode === VIEW_DETAIL,
    /** 当前批次的决议（无则 null）。 */
    activeDecision: (s) => (s.activeBatch ? s.decisionByBatch[s.activeBatch] || null : null),
    /** 当前批次的徽标状态（none / approved / partial / revised / rejected）。 */
    activeDecisionStatus: (s) => {
      if (!s.activeBatch) return 'none'
      const d = s.decisionByBatch[s.activeBatch]
      if (!d) return 'none'
      return d.decision_status || VERDICT_TO_STATUS[d.verdict] || 'none'
    },
  },

  actions: {
    /** 刷新批次报告列表（分析完成后由 WorkbenchPage 调用）。 */
    async refreshList() {
      const d = await get('/review/reports', 'reviewReports')
      if (!d) return
      this.reportList = d.reports || []
    },

    /**
     * 打开某批次并加载详情。
     *
     * 并发保护：每次调用递增 requestSeq，响应回来时若 seq 已过期则**丢弃**，
     * 防止慢响应覆盖新报告（方案 §5.4「快速切换批次 → 作废旧响应」）。
     * 缓存命中时不发请求，秒开。
     */
    async openBatch(batch) {
      const seq = ++this.requestSeq
      this.activeBatch = batch
      this.previewVisible = true
      this.viewMode = VIEW_DETAIL
      this.error = ''
      this.errorCode = ''

      const cached = this.reportDetailsByBatch[batch]
      if (cached) {
        this.loading = false
        return cached
      }

      this.loading = true
      const res = await this.fetchDetail(batch)
      if (seq !== this.requestSeq) return null // 已被更新的请求取代 → 丢弃
      this.loading = false
      if (!res.ok) {
        this.error = res.reason || '报告加载失败'
        this.errorCode = res.reasonCode || ''
        return null
      }
      this.reportDetailsByBatch = { ...this.reportDetailsByBatch, [batch]: res.data }
      return res.data
    },

    /**
     * 取批次详情（只读端点）。
     * 返回 {ok, data, reason, reasonCode}——失败时带真实原因，不返回空报告。
     */
    async fetchDetail(batch) {
      if (!batch) {
        return { ok: false, data: null, reason: '未指定批次', reasonCode: 'bad_batch' }
      }
      return await getWithMeta(`/review/reports/${encodeURIComponent(batch)}`, {
        mockKey: 'reportDetail',
      })
    },

    /**
     * 切到「完整报告」视图（从分析完成弹窗进入）。
     * 已有缓存则秒开；否则展示加载态。
     */
    async showDetail() {
      this.viewMode = VIEW_DETAIL
      if (!this.activeBatch) return null
      if (this.reportDetailsByBatch[this.activeBatch]) {
        return this.reportDetailsByBatch[this.activeBatch]
      }
      return await this.openBatch(this.activeBatch)
    },

    /**
     * 返回「分析摘要」视图（同一弹层内切换，不叠加第二层弹窗）。
     * 保留正文缓存与阅读上下文（方案 §5.4）。
     */
    showSummary() {
      this.viewMode = VIEW_SUMMARY
    },

    /** 关闭：只改状态，不清缓存（方案 §3.4）。 */
    close() {
      this.previewVisible = false
      this.requestSeq++ // 作废在途请求
      this.loading = false
      this.error = ''
      this.errorCode = ''
      this.decisionMode = false
      this.decisionErrorCode = ''
      this.decisionErrorText = ''
    },

    /** 清掉某个批次的缓存（报告失效后重新加载用）。 */
    invalidate(batch) {
      if (!batch) return
      const next = { ...this.reportDetailsByBatch }
      delete next[batch]
      this.reportDetailsByBatch = next
    },

    /**
     * 人工确认锁定分组（最终方案 v1.0 §2）——生产闸门，非 M2 三档决议。
     * 成功后刷新该批次缓存与列表徽标；失败抛给调用方显示真实原因。
     */
    async lockGroups(batch) {
      const d = await post(`/review/reports/${encodeURIComponent(batch)}/groups/lock`, {})
      if (!d || d.blocked || d.reason_code) {
        throw new Error((d && (d.reason_text || d.detail)) || '锁定失败')
      }
      this.invalidate(batch)
      await this.refreshList()
      return d
    },

    /** 解除锁定（需显式 confirm，由调用方的二次确认对话框保证）。 */
    async relockGroups(batch) {
      const d = await post(`/review/reports/${encodeURIComponent(batch)}/groups/relock`,
                           { confirm: true })
      if (!d || d.blocked || d.reason_code) {
        throw new Error((d && (d.reason_text || d.detail)) || '解除锁定失败')
      }
      this.invalidate(batch)
      await this.refreshList()
      return d
    },

    // ---- M2 B-3：N4.5 三档决议 ----

    /**
     * 读回某批次已写回的决议。
     *
     * 「该批次尚无决议」是**正常态**（404 report_decision_missing），
     * 不是错误；此时把当前报告哈希一并带出，供提交时做版本闸门。
     * 返回 {ok, data, currentHash, reasonCode, reasonText}——reasonCode 一律来自后端。
     */
    async loadDecision(batch) {
      if (!batch) {
        return { ok: false, data: null, currentHash: '', reasonCode: 'bad_batch',
                 reasonText: '未指定批次' }
      }
      if (decisionInflight.has(batch)) return decisionInflight.get(batch)
      const p = this._loadDecisionOnce(batch)
      decisionInflight.set(batch, p)
      try {
        return await p
      } finally {
        decisionInflight.delete(batch)
      }
    },

    /** loadDecision 的实际取数（同一批次的并发调用由 loadDecision 合并）。 */
    async _loadDecisionOnce(batch) {
      const res = await getWithMeta(`/reviews/${encodeURIComponent(batch)}/decision`, {
        mockKey: `decision:${batch}`,
      })
      const body = res.data || {}
      if (res.ok) {
        const d = body
        this.decisionByBatch = { ...this.decisionByBatch, [batch]: d }
        this.decisionHashByBatch = {
          ...this.decisionHashByBatch,
          [batch]: d.current_report_hash || d.target_hash || '',
        }
        return { ok: true, data: d, currentHash: d.current_report_hash || d.target_hash || '',
                 reasonCode: '', reasonText: '' }
      }
      if (res.status === 404 && res.reasonCode === 'report_decision_missing') {
        this.decisionByBatch = { ...this.decisionByBatch, [batch]: null }
        this.decisionHashByBatch = {
          ...this.decisionHashByBatch,
          [batch]: body.current_report_hash || '',
        }
        return { ok: true, data: null, currentHash: body.current_report_hash || '',
                 reasonCode: 'report_decision_missing',
                 reasonText: body.reason_text || '该批次尚无决议记录' }
      }
      return { ok: false, data: null, currentHash: '',
               reasonCode: res.reasonCode || 'offline',
               reasonText: body.reason_text || res.reason || '决议读取失败' }
    },

    /**
     * 提交决议（后端裁决，前端只送不判）。
     *
     * payload：{verdict, reason, per_finding_decisions, review_evidence,
     *           target_hash, force}
     * 返回 {ok, data} 或 {ok:false, reasonCode, reasonText}——原因码一律后端给。
     */
    async submitDecision(batch, payload) {
      if (!batch) {
        return { ok: false, reasonCode: 'bad_batch', reasonText: '未指定批次' }
      }
      this.decisionSaving = true
      this.decisionErrorCode = ''
      this.decisionErrorText = ''
      try {
        const d = await post(`/reviews/${encodeURIComponent(batch)}/decision`, payload || {})
        if (!d) {
          return { ok: false, reasonCode: 'offline', reasonText: '后端不可达' }
        }
        if (d.blocked || d.reason_code) {
          const code = d.reason_code || 'blocked'
          const text = d.reason_text || d.detail || '提交被阻断'
          this.decisionErrorCode = code
          this.decisionErrorText = text
          return { ok: false, reasonCode: code, reasonText: text }
        }
        this.decisionByBatch = { ...this.decisionByBatch, [batch]: d }
        this.decisionHashByBatch = {
          ...this.decisionHashByBatch,
          [batch]: d.current_report_hash || d.target_hash || '',
        }
        return { ok: true, data: d }
      } finally {
        this.decisionSaving = false
      }
    },

    /**
     * 确认分组（徽标「待确认分组」→「已锁定」）。
     * 复用后端既有 groups/lock 能力；失败抛给调用方显示真实原因。
     */
    async confirmGroups(batch) {
      const d = await post(`/reviews/${encodeURIComponent(batch)}/groups/confirm`, {})
      if (!d) throw new Error('后端不可达')
      if (d.blocked || d.reason_code) {
        throw new Error(d.reason_text || d.detail || '确认分组失败')
      }
      this.invalidate(batch)
      return d
    },

    /**
     * 批量读回所有 N4.5 决议（列表徽标用）——一次请求 /api/decisions?gate=N4.5。
     * 列表端点只给 verdict，徽标状态由 VERDICT_TO_STATUS 做**纯呈现映射**。
     */
    async loadDecisionIndex() {
      const rows = await get('/decisions?gate=N4.5', 'decisionsN45')
      if (!Array.isArray(rows)) return
      const map = {}
      const hashMap = { ...this.decisionHashByBatch }
      // 红队 H3：接口按 -id 倒序返回（**最新在前**），若直接写覆盖，
      // 最后留下的会是**最旧**那条 → 列表徽标显示「已通过」而详情显示「已驳回」。
      // 正确做法：同批次取 id 最大的一条。
      for (const r of rows) {
        const batch = r.target_id || r.batch || ''
        if (!batch) continue
        const prev = map[batch]
        if (!prev || Number(r.id || 0) > Number(prev.id || 0)) {
          map[batch] = r
          hashMap[batch] = r.target_hash || hashMap[batch] || ''
        }
      }
      this.decisionByBatch = { ...this.decisionByBatch, ...map }
      this.decisionHashByBatch = hashMap
      return map
    },

    /**
     * 打开某批次的裁决界面（列表「裁决」按钮入口）：
     * 打开报告弹层 + 读回该批次决议。
     */
    async openDecision(batch) {
      this.decisionMode = true
      await this.openBatch(batch)
      return await this.loadDecision(batch)
    },
  },
})
