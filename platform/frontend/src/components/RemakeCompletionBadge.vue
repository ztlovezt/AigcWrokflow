<script setup>
/**
 * RemakeCompletionBadge —— R 链完成度徽标（**只呈现后端算好的事实**）。
 *
 * 纪律：
 *   - **前端不做本地判定**：完成与否、replaced_share、原因码全部来自后端
 *     （`GET /api/runs/{id}/remake/status` 的 `completion` 段）；
 *   - **`replaced_share = 0.0` 绝不能显示成「已完成」**——一个单元都没替换出片，
 *     就不是完成。后端已经把它判成 `completed=false` + `reason_code=no_shot_replaced`，
 *     本组件只把那个结论呈现出来。
 *
 * 组件本身**不判断** `replaced_share`：即便后端误传了 `completed=true`，
 * 只要 `replaced_share` 为 0，本组件也不显示「已完成」——
 * 这是展示层的最后一道保险（口径与后端一致，但不被后端单点带偏）。
 */
import { computed } from 'vue'

const props = defineProps({
  completion: { type: Object, default: null },
})

/** 后端给什么就显示什么；没有数据时显示「—」，不猜。 */
const share = computed(() => {
  const s = props.completion && props.completion.replaced_share
  return typeof s === 'number' ? s : null
})

/** 是否可以显示「已完成」：后端说完成了，**且**确实替换出了东西。 */
const done = computed(() => {
  if (!props.completion) return false
  if (!props.completion.completed) return false
  return !(share.value !== null && share.value <= 0)
})

const label = computed(() => {
  if (!props.completion) return '—'
  if (done.value) return props.completion.label || '已完成'
  const raw = props.completion.label || '未完成'
  // 后端文案里带「已完成」但实际没替换出东西 → 这里挡下来，改成「未完成」
  if (/已完成/.test(raw)) {
    const s = share.value !== null ? share.value.toFixed(2) : '—'
    return `未完成（replaced_share=${s}）`
  }
  return raw
})

const reasonCode = computed(() => (props.completion && props.completion.reason_code) || '')

const cls = computed(() => (done.value ? 'ok' : 'warn'))
</script>

<template>
  <span class="rcb" :class="cls" data-remake-completion>
    <b>{{ label }}</b>
    <span v-if="share !== null" class="share" data-remake-share>
      replaced_share={{ share.toFixed(2) }}
    </span>
    <span v-if="reasonCode" class="code" data-remake-reason>{{ reasonCode }}</span>
  </span>
</template>

<style scoped>
.rcb {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  font-size: 11.5px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--gray-bg);
  color: var(--gray);
}
.rcb.ok { background: var(--green-bg); color: var(--green); border-color: var(--green); }
.rcb.warn { background: var(--amber-bg); color: var(--amber); border-color: var(--amber); }
.share { font-size: 11px; opacity: 0.9; }
.code { font-size: 10.5px; opacity: 0.75; }
</style>
