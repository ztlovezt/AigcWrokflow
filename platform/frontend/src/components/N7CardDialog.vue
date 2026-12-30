<script setup>
/**
 * N7CardDialog —— N7「拉片表与生产 brief」交付物弹层（阶段 3）。
 *
 * 归属：Run 列表的 N7 节点卡徽标 / Run 卡片摘要条 /「查看拉片产物」按钮。
 * 内容：N7Panel（状态 + 拉片表单 + 提升动作 + 下载）。
 * 与 N6DeepDialog 同一交互模式（单弹层、可发起动作、不改动口径）。
 */
import N7Panel from './N7Panel.vue'

defineProps({
  visible: { type: Boolean, default: false },
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['close'])
</script>

<template>
  <div v-if="visible" class="n7-modal" @click.self="emit('close')">
    <div class="n7-box" role="dialog" aria-modal="true" aria-label="N7 拉片表与生产 brief">
      <span class="n7-close" @click="emit('close')">×</span>
      <h3>拉片表与生产 brief · N7</h3>
      <div class="muted n7-sub">
        Run #{{ runId }} · 逐帧多模态识别 → 人工核对 → 正式卡与 brief（平台调度，不改口径）
      </div>
      <N7Panel :run-id="runId" />
    </div>
  </div>
</template>

<style scoped>
.n7-modal {
  position: fixed; inset: 0; z-index: 55;
  background: rgba(20, 18, 14, 0.45);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.n7-box {
  background: var(--card); border-radius: 12px;
  width: 100%; max-width: 1120px; max-height: 90vh; overflow: auto; padding: 18px 20px;
}
.n7-box h3 { font-size: 16px; margin-bottom: 4px; }
.n7-sub { font-size: 11px; margin-bottom: 10px; }
.n7-close { float: right; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
</style>
