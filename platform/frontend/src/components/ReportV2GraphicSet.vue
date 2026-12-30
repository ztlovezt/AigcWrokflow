<script setup>
/**
 * ReportV2GraphicSet —— 导读图 v2 的四类图元宿主（阶段 F）。
 *
 * 职责：
 *   - 把「分组色卡 / 互动构成比 / 直白发现」三张 SVG 挂到报告正文里
 *     （v2.0：质量徽章整章移除，四段发现改为直白发现卡）；
 *   - 每张图都是**独立**的 SmilGraphicFrame，图类型参与 ID 前缀，互不串 ID；
 *   - 缺数据时该图整段不渲染（降级），**不伪造空图**；
 *   - 数值全部来自 /api/review/reports/{batch} 的只读详情，前端不重算。
 */
import { computed } from 'vue'
import {
  buildGroupCardGraphic,
  buildRatioGraphic,
  buildFindingGraphic,
} from '../utils/smilGraphic'
import SmilGraphicFrame from './SmilGraphicFrame.vue'

const props = defineProps({
  detail: { type: Object, default: null },
})

const emit = defineEmits(['error'])

/** 四类图元：生成失败或缺数据 → 整段跳过。 */
const figures = computed(() => {
  const d = props.detail
  if (!d) return []
  const builders = [
    // v2.0 调整项 3：质量徽章**整章移除** —— 图元由 4 张减为 3 张。
    { key: 'groups', title: '分组色卡', build: buildGroupCardGraphic },
    { key: 'ratio', title: '互动构成比', build: buildRatioGraphic },
    { key: 'finding', title: '核心发现', build: buildFindingGraphic },
  ]
  const out = []
  for (const b of builders) {
    try {
      const r = b.build(d, { chartType: b.key })
      if (!r.svg) continue
      out.push({ key: b.key, title: b.title, ...r })
    } catch (e) {
      out.push({
        key: b.key, title: b.title, svg: '', ariaLabel: '', idPrefix: '',
        warnings: ['导读生成异常：' + (e && e.message)],
      })
    }
  }
  return out
})

function onError(reason) {
  emit('error', reason)
}
</script>

<template>
  <div v-if="figures.length" class="graphic-set">
    <section v-for="f in figures" :key="f.key" class="g-item" :data-chart-type="f.key">
      <h4 class="g-title">{{ f.title }}</h4>
      <SmilGraphicFrame
        :svg="f.svg"
        :aria-label="f.ariaLabel"
        :caption="`批次 ${(detail && detail.batch) || '—'}`"
        @error="onError"
      />
      <p v-if="f.warnings && f.warnings.length" class="g-warn">{{ f.warnings.join('；') }}</p>
    </section>
  </div>
</template>

<style scoped>
.graphic-set {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.g-item {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--bg);
}
.g-title { font-size: 13px; color: var(--blue); margin-bottom: 8px; }
.g-warn { font-size: 11.5px; color: var(--amber); margin-top: 6px; }
</style>
