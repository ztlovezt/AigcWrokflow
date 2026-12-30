<script setup>
/**
 * N4.5 批次报告列表（方案 §3.1 ReportHistoryPanel）。
 *
 * 约束：
 *   - 列表只存摘要，不复制完整报告；
 *   - 区块顺序在页面中位于「阶段进度」与「浏览器调试通道」之间；
 *   - §5.1：点击批次标题或「查看报告」在**页面内**打开对应报告，不触发下载、
 *     也不重新发起分析。
 *
 * M2 B-3（新增，**不改动既有「查看报告」「重跑分析」行为**）：
 *   - 每行加**决议状态徽标**（未裁决 / 已通过 / 部分通过 / 待修改 / 已驳回）——
 *     状态来自后端 `GET /api/decisions?gate=N4.5` 的 verdict，**前端不自判**；
 *   - 加「裁决」按钮 → 打开报告弹层的决议区（M2 三档决议写回入口）；
 *   - 加「确认分组」按钮 → `POST /api/reviews/<batch>/groups/confirm`
 *     → 徽标由「待确认分组」翻转为「已锁定」。
 */
import { onMounted } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'
import { useAnalysisStore } from '../stores/analysis'
import { useReportStore, DECISION_STATUS_CN, VERDICT_TO_STATUS } from '../stores/report'

const emit = defineEmits(['view-report'])
const store = useWorkbenchStore()
const analysis = useAnalysisStore()
const reports = useReportStore()

/**
 * 批次 → Run（批次名即 Run.params.task_id，见 analyzer_runner.batch_name）。
 * 用于「显式重跑分析」——列表页的「产物分析」入口在报告已产出后被冻结，
 * 重跑只能从这里发起（带二次确认）。
 */
function runIdOfBatch(batch) {
  const r = (store.runs || []).find((x) => x.params?.task_id === batch)
  return r ? r.id : null
}

async function rerunAnalyze(batch) {
  const runId = runIdOfBatch(batch)
  if (runId == null) return
  const ok = window.confirm(
    `确认重跑这批（${batch}）的 N4.5 分析吗？\n\n` +
      `重跑会**覆盖**该批次目录里的 findings.json / stats.json / review_request.md，` +
      `并重写报告结论（含分组与数据回查结果）。`,
  )
  if (!ok) return
  const res = await analysis.rerun(runId)
  if (!res.ok) window.alert('重跑失败：' + (res.reason || '未知原因'))
}

/** 该批次的决议徽标（未裁决 / 已通过 / 部分通过 / 待修改 / 已驳回）。 */
function decisionStatusOf(batch) {
  // 红队 H3：**优先用后端给的 `decision_status`**——后端取的是最新一条决议，
  // 前端自己按数组顺序覆盖会把「最旧」那条当成当前状态。
  const row = (store.reports || []).find((r) => r.batch === batch)
  if (row && row.decision_status) return row.decision_status
  const d = reports.decisionByBatch[batch]
  if (!d) return 'none'
  return d.decision_status || VERDICT_TO_STATUS[d.verdict] || 'none'
}

function decisionLabelOf(batch) {
  return DECISION_STATUS_CN[decisionStatusOf(batch)] || DECISION_STATUS_CN.none
}

/** 裁决详情（鼠标悬停给真实信息：谁、何时、哪一版）。 */
function decisionTitleOf(batch) {
  const d = reports.decisionByBatch[batch]
  if (!d) return '该批次尚无决议记录'
  return `裁决：${d.verdict}｜${d.operator || '—'}｜${d.decided_at || d.at || ''}` +
    `｜审阅版本 ${(d.target_hash || '').slice(0, 12)}`
}

/** 打开裁决界面（报告弹层的决议区）。 */
async function openDecision(batch) {
  await reports.openDecision(batch)
}

/** 确认分组 → 徽标由「待确认分组」翻转为「已锁定」。 */
async function confirmGroups(batch) {
  try {
    await reports.confirmGroups(batch)
  } catch (e) {
    window.alert('确认分组失败：' + (e && e.message ? e.message : '未知原因'))
    return
  }
  // 徽标来自后端列表口径（meta.groups_lock）→ 重新拉一次列表
  await store.renderReports()
}

onMounted(async () => {
  // 决议徽标：一次请求拉全部 N4.5 决议（后端给 verdict，前端只映射文案）
  try {
    await reports.loadDecisionIndex()
  } catch (e) {
    /* 读不到就显示「未裁决」，不阻断列表 */
  }
})
</script>

<template>
  <div id="review-reports">
    <div v-if="!store.reports.length" class="empty">
      暂无批次报告（跑完一次 N4.5 分析后此处自动出现）
    </div>
    <div v-for="r in store.reports" :key="r.batch" class="run">
      <div class="run-head">
        <span
          class="title link"
          role="button"
          tabindex="0"
          :data-view-report="r.batch"
          :title="`在页面内查看 ${r.batch} 的完整报告`"
          @click="emit('view-report', r.batch)"
          @keydown.enter.prevent="emit('view-report', r.batch)"
          @keydown.space.prevent="emit('view-report', r.batch)"
        >{{ r.batch }}</span>
        <span class="pill">{{ r.mode || '分析' }}</span>
        <!-- 分组锁定徽标（最终方案 v1.0 §2）：v2 批次才有 groups 数据，旧批次不显示 -->
        <span v-if="r.groups_locked === true" class="pill lock ok" :title="`锁定于 ${r.groups_locked_at || '—'} · ${r.groups_locked_by || ''}`">已锁定</span>
        <span v-else-if="r.groups_locked === false" class="pill lock warn">待确认分组</span>
        <!-- M2 B-3：决议状态徽标（状态由后端给，前端只呈现） -->
        <span
          class="pill dec"
          :class="`dec-${decisionStatusOf(r.batch)}`"
          :data-decision-status="r.batch"
          :data-decision-state="decisionStatusOf(r.batch)"
          :title="decisionTitleOf(r.batch)"
        >{{ decisionLabelOf(r.batch) }}</span>
        <span class="params">
          <template v-if="r.n_contents != null">
            {{ r.n_contents }} 条内容 · {{ r.n_comments ?? '?' }} 条评论 · 爆款线命中
            {{ r.hit_count ?? '?' }} · 潜力 {{ r.potential_count ?? '?' }}
          </template>
          <template v-else>（stats.json 摘要缺失）</template>
        </span>
        <el-button
          class="view-btn"
          size="small"
          text
          type="primary"
          :data-view-report-btn="r.batch"
          @click="emit('view-report', r.batch)"
        >
          查看报告
        </el-button>
        <!-- 显式重跑入口（列表页「产物分析」在报告已产出后被冻结，这里是唯一重跑通道） -->
        <el-button
          v-if="runIdOfBatch(r.batch) != null"
          class="view-btn"
          size="small"
          text
          type="warning"
          :data-rerun-report="r.batch"
          title="重跑这批的 N4.5 分析（会覆盖既有报告，需二次确认）"
          @click="rerunAnalyze(r.batch)"
        >
          重跑分析
        </el-button>
        <!-- M2 B-3：裁决入口（写回 N4.5 三档决议） -->
        <el-button
          class="view-btn"
          size="small"
          text
          type="success"
          :data-decide-report="r.batch"
          title="对这批 N4.5 报告做裁决（通过 / 修改后通过 / 驳回 + 逐论点）"
          @click="openDecision(r.batch)"
        >
          裁决
        </el-button>
        <!-- M2 B-3：确认分组（徽标「待确认分组」→「已锁定」） -->
        <el-button
          v-if="r.groups_locked === false"
          class="view-btn"
          size="small"
          text
          type="warning"
          :data-confirm-groups="r.batch"
          title="确认这批的分组（确认后分组锁定，数字可复现）"
          @click="confirmGroups(r.batch)"
        >
          确认分组
        </el-button>
        <span class="toggle">{{ r.generated_at || '' }}</span>
      </div>
      <div v-if="r.findings_count != null" class="timeline">
        <span class="muted">
          {{ r.headline || '' }}　结论 {{ r.findings_count }} 条<template
            v-if="r.evidence_verified != null">
            （数据核对 {{ r.evidence_verified }}/{{ r.findings_count }} 通过）</template>
          <template v-if="r.model"> · 模型 {{ r.model }}</template>
          · 产物 output/review/{{ r.batch }}/（含 findings.json / stats.json / review_request.md）
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.run {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px 14px;
  margin-bottom: 10px;
}
.run-head {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  user-select: none;
  flex-wrap: wrap;
}
.title { font-weight: 600; }
.title.link {
  cursor: pointer;
  color: var(--blue);
  border-bottom: 1px dashed var(--blue);
}
.title.link:hover { background: var(--blue-bg); }
.view-btn { margin-left: auto; }
.params { font-size: 12px; color: var(--muted); }
.toggle { color: var(--muted); font-size: 12px; }
.timeline {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--line);
}
.pill {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--green-bg);
  color: var(--green);
  font-weight: 600;
}
.pill.lock.ok { background: var(--green-bg); color: var(--green); }
.pill.lock.warn { background: var(--pink-bg); color: var(--pink); }
/* 决议状态徽标：文字是主，颜色只是辅助（§6.2） */
.pill.dec { background: var(--gray-bg); color: var(--muted); }
.pill.dec.dec-approved { background: var(--green-bg); color: var(--green); }
.pill.dec.dec-partial { background: var(--amber-bg); color: var(--amber); }
.pill.dec.dec-revised { background: var(--amber-bg); color: var(--amber); }
.pill.dec.dec-rejected { background: var(--pink-bg); color: var(--pink); }
</style>
