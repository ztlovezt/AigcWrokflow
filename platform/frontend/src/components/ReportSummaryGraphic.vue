<script setup>
/**
 * ReportSummaryGraphic —— 把同一批次摘要映射为可选 SVG 导读（方案 §3.1）。
 *
 * 状态边界：
 *   - 数据来源与 ReportSummary / ReportBody **完全同一份** findings / stats，
 *     不生成第二份数字；
 *   - **加载或校验失败不阻塞报告正文**——导读属增强内容，失败只显示提示；
 *   - 只做「规模 / 时效 / 结论」三件事，**不承载正文**。
 */
import { computed } from 'vue'
import { buildReportSummaryGraphic } from '../utils/smilGraphic'
import SmilGraphicFrame from './SmilGraphicFrame.vue'

const props = defineProps({
  detail: { type: Object, default: null },
  /** 图类型（参与 ID 前缀，保证不同图类型不串 ID） */
  chartType: { type: String, default: 'overview' },
})

const emit = defineEmits(['error'])

/** 生成结果（纯函数，detail 变化才重算）。 */
const graphic = computed(() => {
  if (!props.detail) return { svg: '', ariaLabel: '', idPrefix: '', warnings: [] }
  try {
    return buildReportSummaryGraphic(props.detail, { chartType: props.chartType })
  } catch (e) {
    return { svg: '', ariaLabel: '', idPrefix: '', warnings: ['导读生成异常：' + (e && e.message)] }
  }
})

const caption = computed(() => {
  const d = props.detail || {}
  const f = d.freshness || {}
  const v = d.validation || {}
  const parts = [`批次 ${d.batch || '—'}`]
  // v2.0：这是给用户看的 caption，不再出现「证据回查」这类工程指标表述
  if (v.verified != null) parts.push('数据已核对')
  if (f.date_from) parts.push(`${f.date_from} ~ ${f.date_to}`)
  return parts.join(' · ')
})

function onError(reason) {
  emit('error', reason)
}
</script>

<template>
  <div class="summary-graphic" :data-chart-type="chartType" :data-id-prefix="graphic.idPrefix">
    <h4 class="g-title">报告导读</h4>
    <SmilGraphicFrame
      :svg="graphic.svg"
      :aria-label="graphic.ariaLabel"
      :caption="caption"
      @error="onError"
    />
    <p v-if="graphic.warnings && graphic.warnings.length" class="g-warn">
      {{ graphic.warnings.join('；') }}
    </p>
  </div>
</template>

<style scoped>
.summary-graphic {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--bg);
}
.g-title { font-size: 13px; color: var(--blue); margin-bottom: 8px; }
.g-warn { font-size: 11.5px; color: var(--amber); margin-top: 6px; }
</style>
