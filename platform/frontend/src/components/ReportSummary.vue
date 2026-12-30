<script setup>
/**
 * ReportSummary —— 报告元信息、headline、结论与证据回查总览（方案 §3.1）。
 *
 * 状态边界：**不重新计算结论数或核验数**——全部取自后端详情出口的原样字段。
 * 呈现约束：
 *   - headline、证据回查、降级原因均以**文本**呈现（不只依赖颜色）；
 *   - 模式真实反映后端 mode/model——规则版不得包装成 LLM 版（T1-20a）。
 */
import { computed } from 'vue'

const props = defineProps({
  detail: { type: Object, default: null },
})

const d = computed(() => props.detail || {})
const meta = computed(() => d.value.meta || {})
const validation = computed(() => d.value.validation || {})
const stage2 = computed(() => d.value.stage2 || {})
/** v2.0：单次调用产出的导读元信息与执行摘要。 */
const report = computed(() => d.value.report || {})
const summary = computed(() => d.value.summary || [])
const v2Findings = computed(() => d.value.findings || [])

/** 一句话结论：v2 优先用导读的主题标题 / 价值判断；旧批次退回 stage2.headline。 */
const headline = computed(() =>
  report.value.report_value || report.value.report_title || stage2.value.headline || '（报告未给出 headline）',
)

/** 结论条数：v2 用摘要条数（每条点名作品）；旧批次用 stage2.findings。 */
const conclusionCount = computed(() => {
  if (summary.value.length) return summary.value.length
  if (v2Findings.value.length) return v2Findings.value.length
  return stage2.value.findings?.length ?? '?'
})

/** 数据核对总条数：三项全为 0 时这一行不渲染。 */
const evidenceTotal = computed(() => {
  const e = evidenceText.value || {}
  return (e.verified || 0) + (e.unverified || 0) + (e.error || 0)
})

/** 报告主旨（v2 的 report_title）——摘要视图第一屏就该看到。 */
const subject = computed(() => report.value.report_title || '')

/** 模式文案：与既有完成弹层同一口径。 */
const modeText = computed(() => {
  if (meta.value.mode === 'llm') {
    return 'AI 分析' + (meta.value.model ? `（${meta.value.model}）` : '')
  }
  if (meta.value.mode === 'rule') return '规则生成（LLM 不可用时自动降级）'
  return meta.value.mode || '未知模式'
})

const evidenceText = computed(() => {
  const v = validation.value
  if (v.verified == null) return null
  return {
    verified: v.verified ?? 0,
    unverified: v.unverified ?? 0,
    error: v.error ?? 0,
  }
})
</script>

<template>
  <section class="report-summary" aria-label="报告摘要">
    <div class="headline-box">
      <div class="muted label">一句话结论</div>
      <p class="headline">{{ headline }}</p>
      <p v-if="subject" class="subject">{{ subject }}</p>
    </div>

    <el-descriptions class="detail-dl" :column="1" border size="small">
      <el-descriptions-item label="批次">{{ d.batch || '—' }}</el-descriptions-item>
      <el-descriptions-item label="生成时间">{{ meta.generated_at || '—' }}</el-descriptions-item>
      <el-descriptions-item label="模式／模型">{{ modeText }}</el-descriptions-item>
      <el-descriptions-item label="结论条数">
        {{ conclusionCount }} 条
      </el-descriptions-item>
      <!-- v2.0：三项全为 0 时不显示（避免「对得上 0 条 · 无证据 0 条」这种空指标噪声） -->
      <el-descriptions-item v-if="evidenceTotal > 0" label="数据核对">
        <template v-if="evidenceText">
          <span class="ok-text">对得上 {{ evidenceText.verified }} 条</span> ·
          无证据 {{ evidenceText.unverified }} 条 ·
          <span :class="{ 'bad-text': evidenceText.error > 0 }">
            引用有误 {{ evidenceText.error }} 条
          </span>
        </template>
        <template v-else>—</template>
      </el-descriptions-item>
    </el-descriptions>

    <!-- T1-20a：降级原因必须可见，不得把规则版包装成 LLM 版 -->
    <el-alert
      v-if="meta.fallback_reason"
      class="fallback"
      type="warning"
      :closable="false"
      show-icon
      :title="`降级原因：${meta.fallback_reason}`"
    />
  </section>
</template>

<style scoped>
.report-summary { display: flex; flex-direction: column; gap: 12px; }
.headline-box {
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--blue-bg);
  border-left: 3px solid var(--blue);
}
.label { font-size: 12px; margin-bottom: 4px; }
.headline { font-size: 15px; font-weight: 700; color: var(--text); line-height: 1.6; }
.subject { font-size: 12px; color: var(--muted); line-height: 1.6; margin-top: 4px; }
.detail-dl :deep(.el-descriptions__label) { width: 104px; color: var(--muted); }
.detail-dl :deep(.el-descriptions__content) { word-break: break-word; }
.ok-text { color: var(--green); font-weight: 600; }
.bad-text { color: var(--red); font-weight: 600; }
.fallback :deep(.el-alert__title) { font-size: 13px; word-break: break-word; }
</style>
