<script setup>
/**
 * N5Strip —— N5「派生指标与候选清单」的**唯一板式**（琥珀摘要条）。
 *
 * 背景（联调问题 T1-21）：Run 列表的 N5 展示（徽标 / 琥珀摘要条 / 按钮 → N5DeriveDialog）
 * 已在阶段 1 交付并可用；但执行页（T1 发起弹层）此前**没有任何 N5 渲染路径**，
 * 复刻时容易出现第二套样式。此组件把板式抽成单一真相源，Run 列表与执行页**共用**，
 * 保证「同一设计、同一表单、同一数值口径」。
 *
 * R49（2026-11-24）扩出「未产出」态：
 *   原契约是「未产出时不渲染琥珀条（由调用方给灰态说明）」——于是**发起页**
 *   在 N5 未产出时只有一句「⏳ 待产出…脚本侧跑完派生脚本后，此处会自动翻牌」，
 *   页面上**没有任何动作**能推进（用户必须自己去终端敲派生脚本），
 *   且 N5 没有自己的重跑通道。
 *   现在组件自身承载「生成/重跑派生」动作，**两处入口共用同一组件即自动同步**：
 *     · 未产出 → 「生成派生指标与候选清单」（POST /n5/derive/start）
 *     · 已产出 → 「重跑派生」+「查看候选与交付物 →」
 *
 * 约束：
 *   - **只读数值**：不重算数字；全部数值来自 RunSerializer.n5（后端汇总 JSON）；
 *   - 未产出时也渲染本条（带动作），不再由调用方各写一份灰态说明。
 */
import { computed, ref } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  /** RunSerializer.n5 摘要：{available, batch, files, sample_count, candidate_count, hit_count} */
  n5: { type: Object, default: null },
  /** 所属 Run id（用于 data 属性定位与埋点） */
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['open', 'done'])

/** 派生执行态（进程级：跑没跑、到第几步） */
const exec = ref(null)
const starting = ref(false)
const actionError = ref('')

const available = computed(() => !!(props.n5 && props.n5.available))

async function loadExec() {
  if (props.runId == null) return
  const d = await get(`/runs/${props.runId}/n5/derive/status`, `n5DeriveStatus:${props.runId}`)
  if (d) exec.value = d
}

/**
 * 生成/重跑派生：调后端执行器（口径与 N4.5 同源，产物落批次目录）。
 * 完成后通知上层刷新 Run（n5.available 翻牌）。
 */
async function derive() {
  if (props.runId == null) return
  starting.value = true
  actionError.value = ''
  const r = await post(`/runs/${props.runId}/n5/derive/start`, {})
  starting.value = false
  if (!r || r.blocked) {
    actionError.value =
      (r && (r.reason_text || r.reason || r.detail)) || '发起派生失败（后端不可达）'
    return
  }
  await loadExec()
  // 后台执行器很快；轮询到终态后通知上层刷新
  pollUntilDone()
}

async function pollUntilDone() {
  for (let i = 0; i < 60; i++) {
    await new Promise((r) => setTimeout(r, 1000))
    await loadExec()
    if (!exec.value || exec.value.phase !== 'deriving') break
  }
  if (exec.value && exec.value.phase === 'done') {
    emit('done', props.runId)
  }
}

const execText = computed(() => {
  const e = exec.value
  if (!e || e.phase === 'idle') return ''
  if (e.phase === 'done') return '派生完成'
  if (e.phase === 'failed') return `派生失败：${e.error || '未知原因'}`
  if (e.phase === 'cancelled') return '派生已取消'
  return e.progress_text || '派生中…'
})
</script>

<template>
  <div
    v-if="props.n5"
    class="n5-strip"
    :class="{ pending: !available }"
    :data-n5-strip="props.runId"
  >
    <span class="n5-tag">N5 派生指标与候选清单</span>
    <span class="n5-stat">
      <template v-if="available">
        样本 <b>{{ props.n5.sample_count ?? '–' }}</b> ·
        候选 <b>{{ props.n5.candidate_count ?? '–' }}</b> 条 ·
        爆款 <b>{{ props.n5.hit_count ?? '–' }}</b> 条 ·
        交付物 <b>{{ props.n5.files }}</b> 份
      </template>
      <template v-else>待产出（交付物由脚本侧派生脚本产出，平台可代跑）</template>
    </span>
    <span v-if="execText" class="muted" style="font-size: 11.5px">{{ execText }}</span>
    <span class="spacer"></span>
    <button
      class="btn sm"
      :data-n5-derive="props.runId"
      :disabled="starting || (exec && exec.phase === 'deriving')"
      :title="available
        ? '重跑派生脚本，重新生成三份交付物（口径与 N4.5 同源，会覆盖既有交付物）'
        : '由平台跑派生脚本，生成派生指标表、候选清单与汇总 JSON（口径与 N4.5 同源）'"
      @click.stop="derive"
    >
      {{ starting ? '正在派生…' : (available ? '重跑派生' : '生成派生指标与候选清单') }}
    </button>
    <button
      v-if="available"
      class="btn sm ghost"
      :data-n5-open="props.runId"
      title="查看候选清单、集合级指标与三份交付物（只读）"
      @click.stop="emit('open', props.runId)"
    >
      查看候选与交付物 →
    </button>
    <span v-if="actionError" class="n5-err">⚠️ {{ actionError }}</span>
  </div>
</template>

<style scoped>
.n5-strip {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-top: 10px; padding: 7px 10px;
  border: 1px solid var(--amber); border-radius: 8px;
  background: var(--amber-bg); font-size: 11.5px;
}
/* 未产出态：虚线 + 弱化底色，区别于「已产出」的实线琥珀条 */
.n5-strip.pending { border-style: dashed; background: var(--bg-soft, #fafbfc); }
.n5-err { color: var(--danger, #c0392b); font-size: 11.5px; }
.n5-tag {
  flex: none; padding: 1px 8px; border-radius: 8px;
  background: var(--amber); color: #fff; font-weight: 700; font-size: 10.5px;
}
.n5-stat { color: var(--text); }
.n5-stat b { color: var(--amber); }
.n5-strip .spacer { flex: 1; }
@media (max-width: 560px) {
  .n5-strip .spacer { display: none; }
}
</style>
