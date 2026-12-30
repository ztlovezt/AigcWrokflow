<script setup>
/**
 * 附件「?」说明组件。
 *
 * 阶段 4（L-4 / P2-L3 / P3-L2）：
 *   - 自绘 tooltip 统一改为 Element Plus Tooltip；
 *   - 说明内容仍**只读后端 type_desc**（连同 type_label / type），前端不另写解释；
 *   - 桌面支持 hover / focus，窄屏可聚焦触发，不依赖 hover、不越界。
 */
const props = defineProps({
  rows: { type: Array, default: () => [] },
})
</script>

<template>
  <el-tooltip
    v-if="props.rows.length"
    class="help help-wrap"
    :trigger="['hover', 'focus']"
    placement="top"
    :teleported="false"
    popper-class="tip"
  >
    <span class="help" tabindex="0" role="button" aria-label="查看附件说明">?</span>
    <template #content>
      <div v-for="r in props.rows" :key="r.key" class="trow">
        <span class="tk">{{ r.label }}</span>（{{ r.type }}）<br />{{ r.desc }}
      </div>
    </template>
  </el-tooltip>
</template>

<style scoped>
.help {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--muted);
  font-size: 10.5px;
  font-weight: 700;
  cursor: help;
  flex: none;
  line-height: 1;
  user-select: none;
}
.help:hover,
.help:focus {
  border-color: var(--blue);
  color: var(--blue);
  background: var(--blue-bg);
  outline: none;
}
/* Element Plus Tooltip 的 popper 类（teleported=false 时仍在组件边界内）。
   宽度受 76vw 约束，避免窄屏越界。 */
:deep(.tip) {
  max-width: min(320px, 76vw);
  box-sizing: border-box;
}
:deep(.tip .trow) {
  padding: 3px 0;
  border-top: 1px solid rgba(255, 255, 255, 0.14);
  line-height: 1.6;
  text-align: left;
  white-space: normal;
}
:deep(.tip .trow:first-child) {
  border-top: none;
  padding-top: 0;
}
:deep(.tip .tk) {
  color: #9ecbff;
  font-weight: 700;
}

/* 窄屏：说明层宽度随视口收缩，避免右侧越界。 */
@media (max-width: 560px) {
  :deep(.tip) {
    max-width: calc(100vw - 20px);
  }
}
</style>
