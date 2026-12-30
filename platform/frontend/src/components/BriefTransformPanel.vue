<!--
  BriefTransformPanel.vue · P3 · agent B
  N7 brief → 创作槽位转换的**有损可见**面板。

  口径（v3 §7.2 铁律 5 / §8.5）：
    · brief ↔ content_map 是**单向有损**转换，不是等价；
    · 面板必须让「这是有损的」一眼可见（lossy 徽标 + coverage 数值）；
    · brief 给不了的东西（真实运镜 / 真实切点 / 声音分轨 / 镜次边界 …）
      一律列进 missing，**不填占位值**。

  用法：
    <BriefTransformPanel :slots="slots" :report="report" :original-risk="originalRisk" />

  props:
    slots       —— 转换结果槽位（{value, evidence, needs_review, …}）
    report      —— 覆盖报告（{coverage, coverage_detail, missing, dropped, warnings}）
    originalRisk—— 原创风险闸结论（{blocking, level, required_evidence, reasons}）

  本组件**不引入 Element Plus**（纯 Vue），便于任何页面直接挂载。
-->
<template>
  <section class="btp">
    <!-- ① 有损徽标 + 覆盖率 -->
    <header class="btp__head">
      <span class="btp__badge" :class="{ 'btp__badge--on': lossy }">
        {{ lossy ? '有损转换' : '（未知）' }}
      </span>
      <span class="btp__coverage">
        覆盖率
        <b>{{ coverageText }}</b>
      </span>
      <span v-if="version" class="btp__ver">转换器 {{ version }}</span>
    </header>

    <!-- ② 覆盖构成 -->
    <div v-if="detail" class="btp__bars">
      <div v-for="row in barRows" :key="row.key" class="btp__bar">
        <span class="btp__bar-label">{{ row.label }}</span>
        <span class="btp__bar-track">
          <span class="btp__bar-fill" :class="'btp__fill--' + row.key"
                :style="{ width: (row.ratio * 100).toFixed(1) + '%' }"></span>
        </span>
        <span class="btp__bar-num">{{ row.count }}</span>
      </div>
    </div>

    <!-- ③ 闸门结论 -->
    <div v-if="originalRisk" class="btp__gate" :class="originalRisk.blocking ? 'btp__gate--bad' : 'btp__gate--ok'">
      <b>原创风险闸：{{ originalRisk.blocking ? 'BLOCKED' : '通过' }}</b>
      <span>等级 {{ originalRisk.level || '—' }}</span>
      <ul v-if="(originalRisk.required_evidence || []).length" class="btp__evidence">
        <li v-for="ev in originalRisk.required_evidence" :key="ev.shot_id">
          <b>{{ ev.shot_id }}</b>：{{ (ev.needed || []).join('；') }}
        </li>
      </ul>
    </div>

    <!-- ④ 槽位 -->
    <h4 class="btp__h">创作槽位<span class="btp__sub">（只取自 brief，不臆造）</span></h4>
    <table class="btp__table">
      <thead>
        <tr><th>槽位</th><th>值</th><th>需要复核</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in slotRows" :key="row.key">
          <td class="btp__k">{{ row.key }}</td>
          <td>
            <template v-if="row.text">{{ row.text }}</template>
            <span v-else class="btp__empty">（brief 给不了 → 空值，不填占位）</span>
          </td>
          <td>{{ row.needs_review ? '是' : '—' }}</td>
        </tr>
      </tbody>
    </table>

    <!-- ⑤ missing -->
    <h4 class="btp__h">
      缺失清单 <span class="btp__sub">（{{ (missing || []).length }} 项：brief 给不了 / brief 里是空的）</span>
    </h4>
    <ul class="btp__missing">
      <li v-for="m in missing" :key="m.field">
        <span class="btp__tag" :class="'btp__tag--' + m.status">{{ statusLabel(m.status) }}</span>
        <b>{{ m.title }}</b>
        <div class="btp__why">{{ m.why }}</div>
        <div v-if="m.impact" class="btp__impact">影响：{{ m.impact }}</div>
        <div v-if="m.how_to_get" class="btp__how">怎么补：{{ m.how_to_get }}</div>
      </li>
    </ul>

    <!-- ⑥ 警告 -->
    <ul v-if="(warnings || []).length" class="btp__warns">
      <li v-for="(w, i) in warnings" :key="i">{{ w }}</li>
    </ul>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  slots: { type: Object, default: () => ({}) },
  report: { type: Object, default: () => ({}) },
  originalRisk: { type: Object, default: null },
})

const lossy = computed(() => props.report?.lossy === true)
const coverage = computed(() => props.report?.coverage)
const coverageText = computed(() =>
  typeof coverage.value === 'number' ? (coverage.value * 100).toFixed(1) + '%' : '—')
const version = computed(() => props.report?.transformer_version || '')
const detail = computed(() => props.report?.coverage_detail || null)
const missing = computed(() => props.report?.missing || [])
const warnings = computed(() => props.report?.warnings || [])

const STATUS_LABEL = {
  adopted: '采用',
  partial: '部分',
  dropped: '丢失',
  not_derivable: '不可得',
}
function statusLabel(s) {
  return STATUS_LABEL[s] || s || ''
}

const barRows = computed(() => {
  const d = detail.value
  if (!d || !d.ratios) return []
  return [
    { key: 'adopted', label: '采用', count: d.adopted ?? 0, ratio: d.ratios.adopted ?? 0 },
    { key: 'partial', label: '部分', count: d.partial ?? 0, ratio: d.ratios.partial ?? 0 },
    { key: 'dropped', label: '丢失', count: d.dropped ?? 0, ratio: d.ratios.dropped ?? 0 },
    { key: 'not_derivable', label: '不可得', count: d.not_derivable ?? 0, ratio: d.ratios.not_derivable ?? 0 },
  ]
})

const slotRows = computed(() => {
  const s = props.slots || {}
  return Object.keys(s).map((key) => {
    const entry = s[key] || {}
    return {
      key,
      text: formatValue(entry.value),
      needs_review: !!entry.needs_review,
    }
  })
})

function formatValue(v) {
  if (v === null || v === undefined || v === '') return ''
  if (typeof v === 'string') return v
  if (Array.isArray(v)) {
    if (!v.length) return ''
    return v
      .map((x) => {
        if (typeof x === 'string') return x
        if (x && typeof x === 'object') {
          const label = x.label || ''
          const cands = Array.isArray(x.candidates) && x.candidates.length
            ? '（' + x.candidates.join(' / ') + '）'
            : ''
          return label + cands
        }
        return String(x)
      })
      .join('；')
  }
  if (typeof v === 'object') {
    if (v.level !== undefined && v.shot_count !== undefined) {
      return `等级 ${v.level}；${v.high_risk_shot_count}/${v.shot_count} 镜高风险；` +
        `${v.must_rewrite_shot_count} 镜必须改写`
    }
    if (v.shot_id !== undefined) {
      return `${v.shot_id} ${v.timecode || ''} ${v.narrative_function || ''}`.trim()
    }
    return JSON.stringify(v)
  }
  return String(v)
}
</script>

<style scoped>
.btp {
  font-size: 13px;
  line-height: 1.6;
  color: var(--el-text-color-primary, #303133);
}
.btp__head {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--el-border-color-lighter, #ebeef5);
}
.btp__badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 10px;
  background: #f0f2f5;
  color: #909399;
}
.btp__badge--on {
  background: #fef0f0;
  color: #f56c6c;
  border: 1px solid #fbc4c4;
}
.btp__coverage b {
  font-variant-numeric: tabular-nums;
}
.btp__ver, .btp__sub {
  color: #909399;
  font-weight: normal;
  font-size: 12px;
}
.btp__bars {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  margin: 10px 0;
}
.btp__bar {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 190px;
}
.btp__bar-track {
  flex: 1;
  height: 8px;
  background: #ebeef5;
  border-radius: 4px;
  overflow: hidden;
}
.btp__bar-fill {
  display: block;
  height: 100%;
}
.btp__fill--adopted { background: #67c23a; }
.btp__fill--partial { background: #e6a23c; }
.btp__fill--dropped { background: #909399; }
.btp__fill--not_derivable { background: #c0c4cc; }
.btp__bar-num { font-variant-numeric: tabular-nums; color: #606266; }
.btp__gate {
  border-radius: 6px;
  padding: 8px 12px;
  margin: 10px 0;
}
.btp__gate--bad { background: #fef0f0; border: 1px solid #fbc4c4; color: #c45656; }
.btp__gate--ok { background: #f0f9eb; border: 1px solid #c2e7b0; color: #529b2e; }
.btp__evidence { margin: 6px 0 0; padding-left: 18px; }
.btp__h { margin: 14px 0 6px; font-size: 13px; }
.btp__table { width: 100%; border-collapse: collapse; }
.btp__table th, .btp__table td {
  border: 1px solid var(--el-border-color-lighter, #ebeef5);
  padding: 4px 8px;
  text-align: left;
  vertical-align: top;
}
.btp__k { white-space: nowrap; color: #606266; }
.btp__empty { color: #c0c4cc; font-style: italic; }
.btp__missing, .btp__warns { padding-left: 18px; margin: 6px 0; }
.btp__tag {
  display: inline-block;
  font-size: 11px;
  padding: 0 6px;
  border-radius: 8px;
  margin-right: 6px;
  background: #f4f4f5;
  color: #909399;
}
.btp__tag--partial { background: #fdf6ec; color: #b88230; }
.btp__tag--dropped { background: #f4f4f5; color: #73767a; }
.btp__tag--not_derivable { background: #f4f4f5; color: #a8abb2; }
.btp__why { color: #606266; }
.btp__impact { color: #b88230; }
.btp__how { color: #909399; }
.btp__warns { color: #e6a23c; }
</style>
