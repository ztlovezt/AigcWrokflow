<script setup>
/**
 * ReportPreviewDialog —— 页面内预览容器（方案 §3.1）。
 *
 * 职责：管理加载、错误、返回摘要、关闭与焦点恢复。
 *
 * 硬约束（§5.2 / §5.3 / §6.2）：
 *   - **同一弹层只存在两种视图**：分析摘要 / 完整报告；二者共享 activeBatch，
 *     不互相覆盖数据，也不叠加第二层弹窗；
 *   - 「返回摘要」在同层切换，保留正文缓存与阅读上下文；
 *   - 打开中显示明确加载态；报告缺失 / 结构损坏 / 附件失效时显示**真实错误**，
 *     并保留可用下载入口，不出现空白弹窗；
 *   - 支持关闭按钮、Esc、点击遮罩关闭；关闭后焦点回到原触发按钮；
 *   - 弹层打开期间后台轮询继续，但**不得重绘销毁当前预览**；
 *   - 正文用正常文档流 + 局部滚动，**不以多个 Tabs 隐藏关键证据**；
 *   - 窄屏转为接近全屏的阅读视图。
 *
 * M2 B-3（新增）：**N4.5 三档决议区**——通过 / 修改后通过 / 驳回 + 逐论点勾选
 * + 理由 + 提交。**前端不做本地判定**：阻断与状态一律由后端返回原因码，
 * 前端只呈现（v3 §9 P1.5 硬约束）；提交成功后回显的是**后端落库的决议**。
 */
import { computed, ref, watch } from 'vue'
import { useReportStore, VIEW_DETAIL, VIEW_SUMMARY, DECISION_STATUS_CN } from '../stores/report'
import ReportSummary from './ReportSummary.vue'
import ReportBody from './ReportBody.vue'
import ReportFreshnessAlert from './ReportFreshnessAlert.vue'
import ReportEvidenceList from './ReportEvidenceList.vue'
import ReportDownloadActions from './ReportDownloadActions.vue'
import ReportSummaryGraphic from './ReportSummaryGraphic.vue'

const store = useReportStore()

const visible = computed({
  get: () => store.previewVisible,
  set: (v) => {
    if (!v) store.close()
  },
})

const isDetail = computed(() => store.viewMode === VIEW_DETAIL)
const detail = computed(() => store.activeDetail)
const loading = computed(() => store.loading)

/** 弹层标题：两种视图各有标题（标题关联明确，便于读屏）。 */
const title = computed(() =>
  isDetail.value ? `完整报告 · ${store.activeBatch || ''}` : `分析摘要 · ${store.activeBatch || ''}`,
)

/** 错误态文案：按错误码给不同的真实原因。 */
const errorText = computed(() => {
  if (!store.error) return ''
  if (store.errorCode === 'report_missing') return `报告不存在或已失效：${store.error}`
  if (store.errorCode === 'report_corrupted') return `报告结构损坏：${store.error}`
  if (store.errorCode === 'offline') return '后端不可达，无法加载报告。请恢复连接后重试。'
  return store.error
})

/** 失败时仍保留可用下载入口（§5.3）。 */
const fallbackDownloads = computed(() => {
  if (!store.activeBatch) return []
  return [
    {
      key: 'report',
      label: '分析报告（.md）',
      filename: 'review_request.md',
      url: `/api/review/reports/${encodeURIComponent(store.activeBatch)}/download?file=review_request.md`,
      available: true,
    },
  ]
})

function onClose() {
  store.close()
}

/**
 * 视图切换（同一弹层内切换，不叠加第二层）。
 * 切到「完整报告」时若详情尚未加载 → 走 openBatch 拉取（带加载态）。
 */
async function onViewChange(val) {
  if (val === VIEW_DETAIL) {
    await store.showDetail()
  } else if (val === VIEW_SUMMARY) {
    store.showSummary()
  }
}

// ---------------------------------------------------------------- M2：N4.5 裁决区

/** 三按钮的当前选择（approve / revise / reject）。 */
const verdictChoice = ref('approve')
/** 逐论点决议：{f1: {verdict, reason, title}} */
const perFinding = ref({})
/** 理由输入。 */
const reasonText = ref('')
/** 是否处于「重新裁决」（覆盖已有决议 → force）。 */
const overriding = ref(false)
/** 本次裁决的起算时刻（秒 → 复核痕迹里的用时）。 */
const startedAt = ref(Date.now())

/** 逐论点清单（用后端给的结论，不在前端重算任何数字）。 */
const findingItems = computed(() => {
  const d = detail.value || {}
  const list = (d.findings && d.findings.length)
    ? d.findings
    : ((d.stage2 && d.stage2.findings) || [])
  return list.map((f, i) => ({
    id: `f${i + 1}`,
    title: f.title || f.finding || `论点 ${i + 1}`,
    insight: f.insight || f.plain || '',
  }))
})

/** 每条论点的当前裁决（未动过 = 通过）。 */
function findingVerdict(id) {
  return (perFinding.value[id] || {}).verdict || 'approve'
}

/** 标记某条论点（通过 / 否决）。 */
function setFinding(id, verdict) {
  const item = findingItems.value.find((x) => x.id === id)
  const prev = perFinding.value[id] || {}
  perFinding.value = {
    ...perFinding.value,
    [id]: {
      verdict,
      title: item ? item.title : '',
      reason: verdict === 'reject' ? (prev.reason || '') : '',
    },
  }
}

/** 否决理由输入。 */
function setFindingReason(id, text) {
  const prev = perFinding.value[id] || { verdict: 'reject', title: '' }
  perFinding.value = { ...perFinding.value, [id]: { ...prev, reason: text } }
}

/** 被否决的论点（回显用）。 */
const rejectedItems = computed(() =>
  findingItems.value.filter((f) => findingVerdict(f.id) === 'reject'),
)

/** 逐论点决议载荷（每条论点都带上它的裁决，审计可回溯）。 */
const perFindingPayload = computed(() => {
  const out = {}
  for (const f of findingItems.value) {
    const item = perFinding.value[f.id] || {}
    const v = item.verdict || 'approve'
    const entry = { verdict: v, title: f.title }
    if (v === 'reject' && item.reason) entry.reason = item.reason
    out[f.id] = entry
  }
  return out
})

/**
 * 实际提交的 verdict。
 * 「通过」但勾了否决 → 部分通过（partial）；其余按三按钮原样提交。
 * 这是**表单到枚举的映射**，不是对报告的判定——最终状态以后端落库的为准。
 */
const effectiveVerdict = computed(() => {
  if (verdictChoice.value === 'approve' && rejectedItems.value.length > 0) return 'partial'
  return verdictChoice.value
})

/** 提交前的自述（让人看清这次会落成什么），状态本身仍以后端为准。 */
const verdictPreview = computed(() => {
  const v = effectiveVerdict.value
  if (v === 'approve') return '通过'
  if (v === 'partial') return `部分通过（${rejectedItems.value.length} 条论点被否决）`
  if (v === 'revise') return '修改后通过'
  return '驳回'
})

/** 已写回的决议（后端给的；null = 尚未裁决）。 */
const existingDecision = computed(() => store.activeDecision)

/** 徽标状态（后端 decision_status；列表端点只给 verdict 时按枚举映射）。 */
const decisionStatus = computed(() => store.activeDecisionStatus)
const decisionStatusLabel = computed(() => DECISION_STATUS_CN[decisionStatus.value] || '未裁决')
const decidedAt = computed(() => {
  const d = existingDecision.value
  return d ? (d.decided_at || d.at || '') : ''
})

/** 已裁决态下被否决的论点（来自后端落库的逐论点决议）。 */
const decidedRejected = computed(() => {
  const d = existingDecision.value
  if (!d) return []
  const per = d.per_finding_decisions || {}
  return Object.keys(per)
    .filter((k) => (per[k] || {}).verdict === 'reject')
    .map((k) => ({ id: k, title: (per[k] || {}).title || '', reason: (per[k] || {}).reason || '' }))
})

/** 重置表单（打开新批次 / 重新裁决时）。 */
function resetForm() {
  verdictChoice.value = 'approve'
  perFinding.value = {}
  reasonText.value = ''
  overriding.value = false
  startedAt.value = Date.now()
}

/** 从已落库的决议回填表单（重新裁决时）。 */
function startOver() {
  const d = existingDecision.value
  overriding.value = true
  verdictChoice.value = d.verdict === 'revise' ? 'revise'
    : (d.verdict === 'reject' ? 'reject' : 'approve')
  reasonText.value = d.reason || ''
  const per = d.per_finding_decisions || {}
  const next = {}
  for (const k of Object.keys(per)) {
    next[k] = { verdict: (per[k] || {}).verdict || 'approve', title: (per[k] || {}).title || '',
                reason: (per[k] || {}).reason || '' }
  }
  perFinding.value = next
  startedAt.value = Date.now()
}

/** 提交决议——**只送不判**，阻断与原因码由后端给。 */
async function submitDecision() {
  const batch = store.activeBatch
  if (!batch) return
  const res = await store.submitDecision(batch, {
    verdict: effectiveVerdict.value,
    reason: reasonText.value,
    per_finding_decisions: perFindingPayload.value,
    review_evidence: {
      diff_notes: reasonText.value,
      duration_s: Math.max(0, Math.round((Date.now() - startedAt.value) / 1000)),
    },
    target_hash: store.decisionHashByBatch[batch] || '',
    force: overriding.value,
  })
  if (!res.ok) {
    // 原因码与原因文本已由 store 落到 store.decisionErrorCode / decisionErrorText
    return
  }
  overriding.value = false
}

// 打开/切换批次 → 读回该批次决议（后端给状态，前端不自判）
// （同一批次的并发读回由 store 合并，不会重复发请求）
watch(
  () => store.activeBatch,
  async (b) => {
    if (!b) return
    await store.loadDecision(b)
    resetForm()
  },
)
</script>

<template>
  <el-dialog
    v-model="visible"
    class="report-dialog"
    :title="title"
    width="900px"
    append-to-body
    destroy-on-close
    :close-on-click-modal="true"
    :close-on-press-escape="true"
    @close="onClose"
  >
    <!-- 视图切换：同一弹层内切换，不叠加第二层 -->
    <div class="viewbar">
      <el-radio-group
        :model-value="store.viewMode"
        size="small"
        @change="onViewChange"
      >
        <el-radio-button :value="VIEW_SUMMARY" label="分析摘要" />
        <el-radio-button :value="VIEW_DETAIL" label="完整报告" />
      </el-radio-group>

      <el-button v-if="isDetail" size="small" text type="primary" id="btn-back-summary"
        @click="store.showSummary()">
        ← 返回摘要
      </el-button>
    </div>

    <!-- 加载态：明确文案，不显示空弹窗 -->
    <div v-if="loading" class="state-box" role="status" aria-live="polite">
      <el-icon class="is-loading"><Loading /></el-icon>
      <span>正在加载报告…</span>
    </div>

    <!-- 错误态：真实原因 + 可用下载入口 -->
    <div v-else-if="errorText" class="state-box error" role="alert">
      <el-alert type="error" :closable="false" show-icon :title="errorText" />
      <ReportDownloadActions :downloads="fallbackDownloads" />
    </div>

    <!-- 摘要视图 -->
    <div v-else-if="!isDetail" class="view summary-view">
      <ReportSummary :detail="detail" />
      <div v-if="detail" class="summary-actions">
        <el-button type="primary" size="small" id="btn-view-report" @click="store.showDetail()">
          查看完整报告
        </el-button>
      </div>
      <div v-else class="state-box">该批次暂无摘要数据</div>
    </div>

    <!-- 详情视图 -->
    <div v-else class="view detail-view">
      <!-- M2 B-3：N4.5 三档决议区（写回 core_decision，gate=N4.5） -->
      <section v-if="store.activeBatch" id="n45-decision" class="decide-box">
        <div class="decide-head">
          <span class="dtitle">裁决</span>
          <span class="dpill" :class="`dpill-${decisionStatus}`" data-decision-result>
            {{ decisionStatusLabel }}
          </span>
          <span v-if="decidedAt" class="dmeta" data-decided-at>
            {{ decidedAt }} · {{ existingDecision?.operator || '—' }}
          </span>
        </div>

        <!-- 已裁决：回显后端落库的决议（只读） -->
        <div v-if="existingDecision && !overriding" class="decided-view" data-decided-view>
          <p class="dreason">
            理由：{{ existingDecision.reason || '（未填）' }}
          </p>
          <ul v-if="decidedRejected.length" class="dfind-list">
            <li v-for="f in decidedRejected" :key="f.id" class="dfind rejected">
              <span class="dnum">{{ f.id }}</span>
              <span class="dftext">{{ f.title }}</span>
              <span class="dwhy">否决原因：{{ f.reason }}</span>
            </li>
          </ul>
          <el-button size="small" text type="primary" data-redo-decision @click="startOver">
            重新裁决（覆盖）
          </el-button>
        </div>

        <!-- 未裁决 / 重新裁决：表单 -->
        <div v-else class="decide-form">
          <div class="dbtns">
            <el-button size="small" data-verdict="approve"
              :type="verdictChoice === 'approve' ? 'primary' : 'default'"
              @click="verdictChoice = 'approve'">通过</el-button>
            <el-button size="small" data-verdict="revise"
              :type="verdictChoice === 'revise' ? 'primary' : 'default'"
              @click="verdictChoice = 'revise'">修改后通过</el-button>
            <el-button size="small" data-verdict="reject"
              :type="verdictChoice === 'reject' ? 'danger' : 'default'"
              @click="verdictChoice = 'reject'">驳回</el-button>
            <span class="dhint" data-verdict-preview>本次提交：{{ verdictPreview }}</span>
          </div>

          <div v-if="findingItems.length" class="dfind-wrap">
            <div class="dfind-cap">逐论点（每条独立通过 / 否决；否决必填原因）</div>
            <ul class="dfind-list">
              <li v-for="f in findingItems" :key="f.id" class="dfind">
                <span class="dnum">{{ f.id }}</span>
                <span class="dftext">{{ f.title }}</span>
                <span class="dfbtns">
                  <el-button size="small" text type="success"
                    :data-finding-approve="f.id"
                    @click="setFinding(f.id, 'approve')">通过</el-button>
                  <el-button size="small" text type="danger"
                    :data-finding-reject="f.id"
                    @click="setFinding(f.id, 'reject')">否决</el-button>
                </span>
                <input
                  v-if="findingVerdict(f.id) === 'reject'"
                  class="dinput dreason-input"
                  type="text"
                  :data-finding-reason="f.id"
                  :placeholder="`否决「${f.title}」的原因`"
                  :value="(perFinding[f.id] || {}).reason || ''"
                  @input="(e) => setFindingReason(f.id, e.target.value)"
                />
              </li>
            </ul>
          </div>

          <textarea
            class="dinput"
            rows="2"
            data-decision-reason
            placeholder="理由（驳回必填；部分通过需至少否决一条论点或写清说明）"
            :value="reasonText"
            @input="(e) => reasonText = e.target.value"
          ></textarea>

          <div class="dfoot">
            <el-button type="primary" size="small" :loading="store.decisionSaving"
              data-submit-decision @click="submitDecision">
              提交决议
            </el-button>
            <span v-if="store.decisionErrorCode" class="derr" data-decision-error>
              {{ store.decisionErrorCode }} · {{ store.decisionErrorText }}
            </span>
          </div>
        </div>
      </section>

      <template v-if="detail">
        <ReportSummary :detail="detail" />
        <!-- 阶段 3：SMIL 导读（增强内容——失败不阻塞正文与既有下载） -->
        <ReportSummaryGraphic :detail="detail" chart-type="overview" />
        <ReportFreshnessAlert :freshness="detail.freshness" />
        <ReportBody :detail="detail" />
        <div class="dl-row">
          <ReportDownloadActions :downloads="detail.downloads" />
        </div>
      </template>
      <div v-else class="state-box">该批次暂无报告内容</div>
    </div>
  </el-dialog>
</template>

<script>
import { Loading } from '@element-plus/icons-vue'
export default { components: { Loading } }
</script>

<style scoped>
.viewbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--line);
}
.view { display: flex; flex-direction: column; gap: 16px; }
.state-box {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 24px 12px;
  justify-content: center;
  color: var(--muted);
  font-size: 13px;
  flex-direction: column;
}
.state-box.error { align-items: stretch; }
.summary-actions { display: flex; gap: 8px; }
.dl-row { padding-top: 12px; border-top: 1px solid var(--line); }

/* ---- M2：N4.5 裁决区 ---- */
.decide-box {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px 14px;
  background: var(--bg);
}
.decide-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.dtitle { font-weight: 700; font-size: 13px; }
.dpill {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--gray-bg);
  color: var(--muted);
  font-weight: 600;
}
.dpill-approved { background: var(--green-bg); color: var(--green); }
.dpill-partial { background: var(--amber-bg); color: var(--amber); }
.dpill-revised { background: var(--amber-bg); color: var(--amber); }
.dpill-rejected { background: var(--pink-bg); color: var(--pink); }
.dmeta { color: var(--muted); font-size: 12px; }
.dreason { margin: 8px 0 0; font-size: 13px; color: var(--text); }
.decide-form { margin-top: 10px; display: flex; flex-direction: column; gap: 10px; }
.dbtns { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.dhint { color: var(--muted); font-size: 12px; }
.dfind-wrap { border-top: 1px dashed var(--line); padding-top: 10px; }
.dfind-cap { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
.dfind-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.dfind {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 13px;
}
.dfind.rejected { border-color: var(--pink); }
.dnum {
  flex: none;
  min-width: 26px;
  text-align: center;
  font-size: 11px;
  font-weight: 700;
  color: var(--muted);
}
.dftext { flex: 1; min-width: 160px; }
.dfbtns { display: flex; gap: 4px; }
.dwhy { color: var(--pink); font-size: 12px; }
.dinput { width: 100%; }
.dreason-input { max-width: 520px; }
textarea.dinput {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 13px;
  font-family: inherit;
  color: var(--text);
  background: var(--bg);
  resize: vertical;
}
.dfoot { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.derr { color: var(--pink); font-size: 12px; }
</style>

<style>
/* 正文用正常文档流 + 局部滚动；窄屏转接近全屏的阅读视图（非 scoped，作用于 teleport 后的弹层） */
.report-dialog .el-dialog__body {
  max-height: 74vh;
  overflow-y: auto;
  padding-top: 8px;
}
@media (max-width: 700px) {
  .report-dialog {
    width: 96% !important;
    margin-top: 2vh !important;
  }
  .report-dialog .el-dialog__body {
    max-height: 82vh;
    padding-left: 12px;
    padding-right: 12px;
  }
}
</style>
