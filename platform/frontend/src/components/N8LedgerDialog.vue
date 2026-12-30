<script setup>
/**
 * N8LedgerDialog —— N8「台账回填闭环」弹层（R55，2026-11-25）。
 *
 * 归属：Run 列表的 N8 摘要条「回填台账 →」按钮。与 N7CardDialog 同一交互模式
 * （单弹层、可发起动作、不改动口径）。
 */
import N8LedgerPanel from './N8LedgerPanel.vue'

defineProps({
  visible: { type: Boolean, default: false },
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['close', 'done'])
</script>

<template>
  <div v-if="visible" class="n8-modal" @click.self="emit('close')">
    <div class="n8-box" role="dialog" aria-modal="true" aria-label="N8 台账回填闭环">
      <span class="n8-close" @click="emit('close')">×</span>
      <h3>台账回填闭环 · N8</h3>
      <div class="muted n8-sub">
        Run #{{ runId }} · 平台预填 14 列 → 本人确认异常与备注 → 回填台账并关闭审计链
      </div>
      <N8LedgerPanel :run-id="runId" @done="emit('done')" />
    </div>
  </div>
</template>

<style scoped>
.n8-modal {
  position: fixed; inset: 0; z-index: 55;
  background: rgba(20, 18, 14, 0.45);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.n8-box {
  background: var(--card); border-radius: 12px;
  width: 100%; max-width: 820px; max-height: 90vh; overflow: auto; padding: 18px 20px;
}
.n8-box h3 { font-size: 16px; margin-bottom: 4px; }
.n8-sub { font-size: 11px; margin-bottom: 10px; }
.n8-close { float: right; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
</style>
