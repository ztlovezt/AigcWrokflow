<script setup>
/**
 * ReportFreshnessAlert —— 「这批数据有多新？」、近 90 天与老内容警示（方案 v2.0 §①：取消年份分布）。
 *
 * 约束：
 *   - **时效性判断沿用 analyzer 结果**——本组件只呈现后端给的 freshness 分组，
 *     不在前端重算近 90 天、不重判 stale_mix（T1-20b 不得被摘要省略）；
 *   - 警示以**文本**呈现（不只靠颜色）；v2.0 起**不再给年份分布表**。
 */
import { computed } from 'vue'

const props = defineProps({
  freshness: { type: Object, default: null },
})

const fr = computed(() => props.freshness || {})
const years = computed(() => fr.value.years || [])
const stale = computed(() => !!fr.value.stale_mix)

/** 百分比：仅做展示格式化，数值来自后端 ratio。 */
function pct(r) {
  return `${Math.round((r || 0) * 100)}%`
}
</script>

<template>
  <section class="freshness" aria-label="这批数据有多新">
    <h3>这批数据有多新？</h3>

    <div class="meta-line muted">
      <span v-if="fr.date_from">{{ fr.date_from }} 至 {{ fr.date_to }}</span>
      <span v-if="fr.date_span_days">· 跨度 {{ fr.date_span_days }} 天</span>
      <span v-if="fr.date_year_span">· 跨了 {{ fr.date_year_span }} 个年</span>
      <span v-if="fr.date_missing">· {{ fr.date_missing }} 条缺发布时间</span>
    </div>

    <!-- v2.0 调整项 1：**取消按年份分布的展示形式**。
         时间维度只保留「近 90 天 / 更早」这一层口径（判断时效性够用），
         不再画逐年条数与占比 —— 年份分布是数据展示，不是价值判断。 -->

    <!-- 近 90 天 / 老内容 -->
    <div class="counts">
      <span class="count-box fresh">
        近 90 天 <b>{{ fr.n_recent_90d ?? 0 }}</b> 条
      </span>
      <span class="count-box old">
        更早 <b>{{ fr.n_older_90d ?? 0 }}</b> 条
        <template v-if="fr.older_ratio != null">（占 {{ pct(fr.older_ratio) }}）</template>
      </span>
    </div>

    <!-- 警示：文本呈现，不只靠颜色 -->
    <el-alert
      v-if="stale && fr.warning"
      class="warn"
      type="warning"
      :closable="false"
      show-icon
      :title="fr.warning"
    />
    <el-alert
      v-else-if="fr.note"
      class="ok"
      type="success"
      :closable="false"
      show-icon
      :title="fr.note"
    />
  </section>
</template>

<style scoped>
.freshness { display: flex; flex-direction: column; gap: 10px; }
.freshness h3 {
  font-size: 14px;
  color: var(--blue);
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
}
.meta-line { font-size: 12px; }
.years { width: 100%; }
.ratio-cell { display: flex; align-items: center; gap: 8px; }
.ratio-bar {
  flex: 1;
  height: 7px;
  border-radius: 4px;
  background: var(--line);
  overflow: hidden;
  min-width: 40px;
}
.ratio-bar i { display: block; height: 100%; background: var(--blue); }
.ratio-num { font-size: 12px; color: var(--muted); white-space: nowrap; width: 38px; }
.counts { display: flex; gap: 10px; flex-wrap: wrap; }
.count-box {
  padding: 4px 12px;
  border-radius: 7px;
  font-size: 12.5px;
  border: 1px solid var(--line);
}
.count-box b { font-size: 14px; font-weight: 700; }
.count-box.fresh { background: var(--green-bg); color: var(--green); border-color: #b6e2d3; }
.count-box.old { background: var(--amber-bg); color: var(--amber); border-color: #ecd9b4; }
.warn :deep(.el-alert__title) { font-size: 12.5px; line-height: 1.7; word-break: break-word; }
.ok :deep(.el-alert__title) { font-size: 12.5px; }
</style>
