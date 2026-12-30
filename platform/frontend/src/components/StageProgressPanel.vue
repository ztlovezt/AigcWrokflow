<script setup>
/**
 * 阶段进度面板 —— P0–P6 阶段条（方案 §3.1 StageProgressPanel）。
 *
 * 约束：
 *   - 不新增伪阶段、不自行推导阶段——事实全部来自 /api/stage-progress；
 *   - 后端不可达时回退静态文案，并**必须**显式标注「展示态……不得作阶段验收依据」。
 */
import { computed } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'
import { STAGE_FACTS, STAGE_STATUS_CLS } from '../utils/format'

const store = useWorkbenchStore()

const live = computed(() => store.stages && Array.isArray(store.stages.stages))
const rows = computed(() =>
  live.value
    ? store.stages.stages.map((s) => ({
        cls: 'st ' + (STAGE_STATUS_CLS[s.status] || 'st-PENDING'),
        label: `${s.stage} ${s.name}`,
        fact: s.fact,
      }))
    : STAGE_FACTS.map(([k, v], i) => ({
        cls: 'st ' + (i === 0 ? 'st-DONE' : 'st-PENDING'),
        label: k,
        fact: v,
      })),
)
const footer = computed(() =>
  live.value
    ? `数据驱动 · 实况来自台账合并口径 / 对标池 / N4.5 批次报告聚合 · ${(store.stages.generated_at || '')
        .slice(0, 16)
        .replace('T', ' ')}`
    : '⚠️ 展示态：后端不可达，以上为静态文案（可能过期），不得作阶段验收依据',
)
</script>

<template>
  <div id="stage-bar">
    <div v-for="(r, i) in rows" :key="i" style="display: flex; gap: 10px; align-items: center; padding: 4px 0">
      <span :class="r.cls" style="min-width: 74px; text-align: center">{{ r.label }}</span>
      <span class="muted">{{ r.fact }}</span>
    </div>
    <div class="muted" style="margin-top: 6px">{{ footer }}</div>
  </div>
</template>
