<script setup>
/**
 * N6DeepDialog —— N6「单条深挖（下载抽帧）」交付物弹层（阶段 2）。
 *
 * 归属：Run 列表的 N6 节点卡徽标 / Run 卡片摘要条 /「深挖产物」按钮。
 * 内容：N6Panel（状态 + 说明 + 抽帧时间轴图 + 帧清单 + 下载）。
 * 与 N5DeriveDialog 同一交互模式（单弹层、只读回看、不推进节点）。
 */
import N6Panel from './N6Panel.vue'

defineProps({
  visible: { type: Boolean, default: false },
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['close'])
</script>

<template>
  <div v-if="visible" class="n6-modal" @click.self="emit('close')">
    <div class="n6-box" role="dialog" aria-modal="true" aria-label="N6 单条深挖（下载抽帧）">
      <span class="n6-close" @click="emit('close')">×</span>
      <h3>单条深挖（下载抽帧）· N6</h3>
      <div class="muted n6-sub">
        Run #{{ runId }} · 交付物只读回看；可在本面板发起深挖（平台调度，不改口径）
      </div>
      <N6Panel :run-id="runId" />
    </div>
  </div>
</template>

<style scoped>
.n6-modal {
  position: fixed; inset: 0; z-index: 55;
  background: rgba(20, 18, 14, 0.45);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.n6-box {
  background: var(--card); border-radius: 12px;
  width: 100%; max-width: 1040px; max-height: 88vh; overflow: auto; padding: 18px 20px;
}
.n6-box h3 { font-size: 16px; margin-bottom: 4px; }
.n6-sub { font-size: 11px; margin-bottom: 10px; }
.n6-close { float: right; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
</style>
