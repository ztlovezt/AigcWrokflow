<script setup>
/**
 * WorkbenchPage —— 工作台页面容器（方案 §3.1）。
 *
 * 职责：保持工作台区块顺序和整体布局，不直接实现各业务细节。
 * 状态边界：只持有页面级生命周期（轮询启停、弹层开关）。
 *
 * 区块顺序（方案 §4 现有信息架构保护，阶段 0 基线 B-24 固化）：
 *   顶栏 → 离线横幅 → 采集任务 → 阶段进度 → N4.5 批次报告 → 浏览器调试通道 → Run 列表
 *
 * P1 追加：新增「创作生产」工作区（R 轨道 · T5 视频复刻）。它以**独立 section**
 * 挂在「采集任务」之后——既与两条轨道并列可见，又不进入既有区块顺序口径
 * （B-24 断言的是 `.container > .card`，既有 5 个区块的顺序与文案零变化）。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'
import { useAnalysisStore } from '../stores/analysis'
import { useReportStore } from '../stores/report'
import { usePreferencesStore } from '../stores/preferences'
import TopBar from '../components/TopBar.vue'
import TaskCardGrid from '../components/TaskCardGrid.vue'
import StageProgressPanel from '../components/StageProgressPanel.vue'
import ReportHistoryPanel from '../components/ReportHistoryPanel.vue'
import BrowserChannelCard from '../components/BrowserChannelCard.vue'
import RunList from '../components/RunList.vue'
import NodeDetailDialog from '../components/NodeDetailDialog.vue'
import TriggerFlowDialog from '../components/TriggerFlowDialog.vue'
import AnalysisCompletionPanel from '../components/AnalysisCompletionPanel.vue'
import ReportPreviewDialog from '../components/ReportPreviewDialog.vue'
import N5DeriveDialog from '../components/N5DeriveDialog.vue'
import N6DeepDialog from '../components/N6DeepDialog.vue'
import N7CardDialog from '../components/N7CardDialog.vue'
import N8LedgerDialog from '../components/N8LedgerDialog.vue'
import CreativeProductionPage from './CreativeProductionPage.vue'
import SamplePreview from '../components/SamplePreview.vue'

const store = useWorkbenchStore()

/** 当前聚焦的 R 链 Run（用于样片预览）：取最近一个有 pipeline_key 的 Run */
const activeRemakeRunId = computed(() => {
  const runs = store.runs || []
  const r = runs.find(x => x.params?.pipeline_key || x.pipeline_key)
  return r ? r.id : null
})
const analysis = useAnalysisStore()
const reports = useReportStore()
const prefs = usePreferencesStore()

// --- 弹层状态（页面级）---
const nodeDialogVisible = ref(false)
const nodeTaskId = ref(null)
const triggerVisible = ref(false)
const triggerKey = ref('')
const analysisVisible = ref(false)
const analysisResult = ref(null)
const analysisRunId = ref(null)
/** N5 派生交付物弹层（Run 列表 N5 节点入口，只读回看） */
const n5Visible = ref(false)
const n5RunId = ref(null)
/** N6 深挖交付物弹层（Run 列表 N6 节点入口 / 摘要条，只读回看） */
const n6Visible = ref(false)
const n6RunId = ref(null)
/** N7 拉片交付物弹层（Run 列表 N7 节点入口 / 摘要条，可发起/修订/提升） */
const n7Visible = ref(false)
const n7RunId = ref(null)
/** N8 台账回填弹层（R55：Run 列表 N8 摘要条入口） */
const n8Visible = ref(false)
const n8RunId = ref(null)
/** 焦点返回：记录触发元素，关闭弹层后焦点回到原按钮（方案 §6.2）。 */
let lastTrigger = null

onMounted(() => {
  prefs.init()
  store.startPolling()
})

onBeforeUnmount(() => {
  store.stopPolling()
  analysis.stopAll()
})

/** 打开节点详情。 */
function openNode(taskId, evt) {
  lastTrigger = evt?.currentTarget || null
  nodeTaskId.value = taskId
  nodeDialogVisible.value = true
}

/** 打开触发流。 */
function openTrigger(key, evt) {
  lastTrigger = evt?.currentTarget || null
  triggerKey.value = key
  triggerVisible.value = true
}

/** 打开 N5 派生交付物（由 Run 列表的 N5 节点卡 / 摘要条 / 「派生候选」按钮触发）。 */
function openN5(runId) {
  lastTrigger = null
  n5RunId.value = runId
  n5Visible.value = true
}

/**
 * N5 派生完成 → 刷新 Run 列表（n5.available 翻牌为「已产出」）。
 *
 * R49：发起页与 Run 列表的 N5 摘要条**共用 N5Strip 组件**，动作与状态同源；
 * 派生完成后必须刷新 Run，否则两处仍显示旧的「待产出」。
 */
async function onN5Done() {
  await store.renderRuns()
}

/** 打开 N6 深挖交付物（Run 列表 N6 节点卡 / 摘要条 / 「查看深挖产物」按钮触发）。 */
function openN6(runId) {
  lastTrigger = null
  n6RunId.value = runId
  n6Visible.value = true
}

/** 打开 N7 拉片交付物（Run 列表 N7 节点卡 / 摘要条 / 「查看拉片产物」按钮触发）。 */
function openN7(runId) {
  lastTrigger = null
  n7RunId.value = runId
  n7Visible.value = true
}

/** 打开 N8 台账回填（Run 列表 N8 摘要条「回填台账 →」触发）。 */
function openN8(runId) {
  lastTrigger = null
  n8RunId.value = runId
  n8Visible.value = true
}

/** N8 回填完成 → 刷新 Run 列表（台账徽标与 N8 节点状态同步）。 */
function onN8Done() {
  store.renderRuns()
}

/** 发起 N4.5 分析。 */
async function startAnalyze(runId) {
  const r = await analysis.start(runId)
  if (!r.ok) {
    window.alert('无法发起分析：' + r.reason)
    return
  }
  analysisRunId.value = runId
  // 与既有工作台等价：**分析完成后才弹摘要**（发起阶段只更新按钮文案「分析中…」）
  analysisResult.value = null
}

/**
 * 分析状态变化：完成 → 弹出摘要 + 批次报告列表刷新（新批次自动回看）。
 */
let lastPhase = ''
watch(
  () => analysis.analysisByRun,
  (map) => {
    const d = map[analysisRunId.value]
    if (!d) return
    if (d.phase === 'done' && lastPhase !== 'done') {
      lastPhase = 'done'
      analysisResult.value = d
      analysisVisible.value = true
      store.renderReports()
      reports.refreshList()
    }
    if ((d.phase === 'failed' || d.phase === 'cancelled') && lastPhase !== d.phase) {
      lastPhase = d.phase
      analysisResult.value = d
      analysisVisible.value = true
    }
  },
  { deep: true },
)

/**
 * 打开某批次的完整报告（页内预览，不触发下载、不重新分析）。
 *
 * §5.4：从「分析完成」弹窗进入时，**在同一弹层**切换到报告视图——
 * 这里先关掉完成弹层，再打开预览弹层（两者共用一个弹层容器，
 * 避免叠加第二层）。历史列表入口直接打开报告视图。
 */
async function openReport(batch, fromSummary = false) {
  if (!batch) return
  if (fromSummary) analysisVisible.value = false
  lastTrigger = null
  await reports.openBatch(batch)
}

/** 取消分析（L-5）：真正终止后端子进程，前端停表不留悬挂定时器。 */
async function cancelAnalyze(runId) {
  const r = await analysis.cancel(runId)
  if (!r.ok) {
    window.alert('取消失败：' + (r.reason || '未知原因'))
  }
}

/** 重试分析（L-5）：失败后可重试，且不产生重复任务。 */
async function retryAnalyze(runId) {
  analysisVisible.value = false
  const r = await analysis.retry(runId)
  if (!r.ok) {
    window.alert('重试失败：' + (r.reason || '未知原因'))
  }
}

/** 关闭弹层：焦点回到原触发按钮。 */
function closeDialogs() {
  nodeDialogVisible.value = false
  triggerVisible.value = false
  analysisVisible.value = false
  n5Visible.value = false
  n6Visible.value = false   // 修：N6 弹层此前没被关掉（× / 点遮罩都无效）
  n7Visible.value = false
  n8Visible.value = false
  if (lastTrigger && document.body.contains(lastTrigger)) {
    lastTrigger.focus()
  }
  lastTrigger = null
}

/** 从触发流跳到 Run 列表：展开目标 Run → 滚动定位 → 高亮。 */
function gotoRun(runId) {
  triggerVisible.value = false
  store.highlightRun(runId)
  setTimeout(() => {
    const el = document.getElementById('run-' + runId)
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, 100)
}
</script>

<template>
  <TopBar />

  <div class="offline" id="offline-bar" :class="{ show: store.offline && !store.mockMode }">
    <el-alert
      type="warning"
      :closable="false"
      show-icon
      title="后端不可达——已进入离线兜底（§7.5-⑤）。页面保持最后一份数据，恢复后自动续跑。"
    />
  </div>

  <div class="container">
    <div class="card" id="task-card">
      <h2>
        采集任务
        <span class="sub">T1–T4 · 用户视角的任务语言，不显示工程节点编号</span>
      </h2>
      <TaskCardGrid @trigger="openTrigger" />
    </div>

    <!--
      创作生产（R 轨道 · T5 视频复刻）：**独立工作区**，与「采集任务」并列而不嵌入。
      外层用 <section> 包一层：既保持它在主容器里的视觉位置，又不进入既有区块顺序
      的口径（`.container > .card`），T1–T4 的现有文案 / 入口 / 状态显示零变化。
    -->
    <section class="lane-r" id="remake-lane">
      <div class="card" id="remake-card">
        <h2>
          创作生产
          <span class="sub">R 轨道 · T5 视频复刻 · 既有素材 → 拆解 → 人工定稿 → 获批工作流 → 样片</span>
        </h2>
        <CreativeProductionPage />
        <!-- P2 / F5：样片预览 + E4 质检分数墙（仅呈现后端事实，不做本地判定） -->
        <div class="sample-preview-block">
          <h3 class="sample-preview-title">样片预览 · E4 质检</h3>
          <SamplePreview :run-id="activeRemakeRunId" />
        </div>
      </div>
    </section>

    <div class="card" id="stage-card">
      <h2>
        阶段进度
        <span class="sub">P0–P6 · 实况聚合（替代原静态文案）</span>
      </h2>
      <StageProgressPanel />
    </div>

    <div class="card" id="review-card">
      <h2>
        N4.5 批次报告
        <span class="sub">只读回看 · 三档决议流 M2（B-2/B-3）接入 · 数据源 output/review</span>
      </h2>
      <ReportHistoryPanel @view-report="(b) => openReport(b, false)" />
    </div>

    <div class="card fixcard" id="browser-card">
      <h2>
        浏览器调试通道
        <span class="sub">start_debug_browser 三态探测 + 登录态预检</span>
      </h2>
      <BrowserChannelCard />
    </div>

    <div class="card">
      <h2>
        Run 列表
        <span class="sub">5 秒轮询 · 节点显示业务步骤名 · 点击节点看详情</span>
      </h2>
      <RunList
      @open-node="openNode"
      @open-n5="openN5"
      @open-n6="openN6"
      @open-n7="openN7"
      @open-n8="openN8"
      @analyze="startAnalyze"
      @cancel-analyze="cancelAnalyze"
      @n5-done="onN5Done"
    />
    </div>

    <div class="foot">
      N-05a 等价迁移版 · Vite + Vue 3 + Pinia + Element Plus · 与单 HTML 工作台并存验收
    </div>
  </div>

  <NodeDetailDialog
    :visible="nodeDialogVisible"
    :task-id="nodeTaskId"
    :labels="store.labels"
    @close="closeDialogs"
  />
  <TriggerFlowDialog
    :visible="triggerVisible"
    :task-key="triggerKey"
    @close="closeDialogs"
    @goto-run="gotoRun"
    @open-n5="openN5"
    @n5-done="onN5Done"
  />
  <AnalysisCompletionPanel
    :visible="analysisVisible"
    :result="analysisResult"
    :run-id="analysisRunId"
    @close="closeDialogs"
    @view-report="(b) => openReport(b, true)"
    @retry="retryAnalyze"
  />

  <!-- 阶段 2：N4.5 报告页内预览（同一弹层的「分析摘要 / 完整报告」两种视图） -->
  <ReportPreviewDialog />

  <!-- R26：N5 派生指标与候选清单（Run 列表 N5 节点入口，严格只读） -->
  <N5DeriveDialog
    :visible="n5Visible"
    :run-id="n5RunId"
    @close="closeDialogs"
  />

  <!-- 阶段 2：N6 单条深挖（下载抽帧）交付物弹层（只读回看） -->
  <N6DeepDialog
    :visible="n6Visible"
    :run-id="n6RunId"
    @close="closeDialogs"
  />

  <!-- 阶段 3：N7 拉片表与生产 brief 交付物弹层（可发起 / 修订 / 提升） -->
  <N7CardDialog
    :visible="n7Visible"
    :run-id="n7RunId"
    @close="closeDialogs"
  />

  <!-- R55：N8 台账回填闭环弹层（预填 14 列 → 回填 → N8 DONE） -->
  <N8LedgerDialog
    :visible="n8Visible"
    :run-id="n8RunId"
    @close="closeDialogs"
    @done="onN8Done"
  />
</template>

<style scoped>
.offline {
  display: none;
  margin: 12px 20px 0;
  padding: 8px 14px;
  border-radius: 8px;
  background: var(--amber-bg);
  color: var(--amber);
  border: 1px solid var(--amber);
  font-size: 13px;
}
.offline.show { display: block; }
.offline :deep(.el-alert) { background: transparent; border: none; padding: 0; }
.foot { text-align: center; color: var(--muted); font-size: 12px; }
</style>
