<script setup>
/**
 * N8LedgerPanel —— N8「台账回填闭环」的表单入口（R55，2026-11-25）。
 *
 * 归属：Run 列表的 N8 节点卡 / 发起页 N8 步。与 N5Strip 同一板式纪律：
 * **单一真相源、状态与动作同源**。
 *
 * 为什么需要它（文档 §5.4 N8）：
 *   - 文档要求「平台自动预填 12–14 列，本人只确认异常与备注」，
 *     但此前页面上**没有任何 N8 入口**——只有 `/api/ledger/receipt` 这个 API，
 *     用户得自己敲接口，且 Run 列表看不到台账状态。
 *
 * 流程：
 *   GET  /runs/{id}/ledger/prefill → 预填 14 列（条数/耗时/路径/脱敏/异常…）
 *   POST /ledger/receipt           → 写台账 receipt + N8 节点 DONE
 *
 * 口径纪律：
 *   - 日期取**采集日**（后端从 intent 继承），不是回填日——周频次按日期算本周；
 *   - 耗时是**实测作业时间**（采集 + 深挖 + 拉片），不含人工审阅等待；
 *   - 脱敏 / 异常 / 备注三列是**人工确认项**，预填只给建议值，可改；
 *   - **已回填时表单默认关闭**（R57）：回填是终态动作，不该每次打开都摆一张
 *     可编辑表单在面前（那等于在问「还要再填一次吗」）。此时只读展示**已落库的
 *     台账内容**（receipt 为真相源，不是平台预填建议），需要改时再点「修改回填」。
 */
import { computed, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['done'])

const loading = ref(false)
const submitting = ref(false)
const failed = ref(false)
const err = ref('')
const okMsg = ref('')
const prefill = ref(null)
const done = ref(false)
/** R56：作废（登记了但采集从未执行）的填写项 */
const voidForm = ref({ reason: '', note: '' })
const voiding = ref(false)
const voided = ref(false)
/** R57：已回填时的只读展示开关（默认关闭表单） */
const editing = ref(false)
/** R57：已落库的实际回填值（后端 receipt 段，receipt 行是真相源） */
const receipt = ref(null)

/** 人工确认的三列（预填只给建议值） */
const form = ref({
  desensitize: '',
  anomaly: '无',
  note: '',
})

async function load() {
  if (props.runId == null) return
  loading.value = true
  failed.value = false
  err.value = ''
  okMsg.value = ''
  const d = await get(`/runs/${props.runId}/ledger/prefill`, `n8Prefill:${props.runId}`)
  loading.value = false
  if (!d) {
    failed.value = true
    return
  }
  prefill.value = d
  const p = d.prefill || {}
  form.value = {
    desensitize: p.desensitize || '',
    anomaly: p.anomaly || '无',
    note: p.note || '',
  }
  done.value = !!d.has_receipt
  voided.value = !!d.has_void
  // R57：已回填 → 读 receipt 段（落库真相源）并**关闭表单**；
  // 未回填 → 沿用 prefill 建议值填表单。
  receipt.value = d.receipt || null
  if (done.value) {
    form.value = {
      desensitize: (receipt.value && receipt.value.desensitize) || '',
      anomaly: (receipt.value && receipt.value.anomaly) || '无',
      note: (receipt.value && receipt.value.note) || '',
    }
    editing.value = false
  } else {
    editing.value = true
  }
  if (d.has_void && d.void_reason && !voidForm.value.reason) {
    voidForm.value.reason = d.void_reason
  }
}

/**
 * 作废（R56）：登记了但采集**从未执行**（N3 被配额闸门拦截 / 人工放弃）。
 * 写 void 行而不是 receipt —— receipt 的语义是「执行结果」，
 * 给没跑的 task 写 receipt 等于把「没跑」记成「跑了零产出」。
 */
async function submitVoid() {
  if (!prefill.value) return
  if (!voidForm.value.reason.trim()) {
    err.value = '作废必须写明未执行原因'
    return
  }
  voiding.value = true
  err.value = ''
  okMsg.value = ''
  const p = prefill.value.prefill || {}
  const r = await post('/ledger/void', {
    run_id: props.runId,
    task_id: p.task_id,
    reason: voidForm.value.reason.trim(),
    note: voidForm.value.note,
  })
  voiding.value = false
  if (!r) {
    err.value = '作废失败（后端不可达）'
    return
  }
  okMsg.value = `已作废（第 ${r.id} 行）｜N8 节点 ${r.node?.status || 'DONE'}` +
                `｜Run 状态 ${r.run_status || 'VOID'}`
  voided.value = true
  emit('done')
  await load()
  okMsg.value = `已作废（第 ${r.id} 行）｜N8 节点 ${r.node?.status || 'DONE'}` +
                `｜Run 状态 ${r.run_status || 'VOID'}`
}

async function submit() {
  if (!prefill.value) return
  submitting.value = true
  err.value = ''
  okMsg.value = ''
  const p = prefill.value.prefill || {}
  const r = await post('/ledger/receipt', {
    run_id: props.runId,
    task_id: p.task_id,
    count: p.count,
    minutes: p.minutes,
    path: p.path,
    desensitize: form.value.desensitize,
    anomaly: form.value.anomaly,
    note: form.value.note,
  })
  submitting.value = false
  if (!r) {
    err.value = '回填失败（后端不可达）'
    return
  }
  if (r.warning) {
    err.value = r.warning
    return
  }
  okMsg.value = `已回填（第 ${r.id} 行）｜N8 节点 ${r.node?.status || 'DONE'}`
  done.value = true
  emit('done')
  // 重载预填（拿到回填后的最新状态），但**不要清掉成功提示**——
  // load() 开头会清 okMsg，所以这里先重载再写回提示。
  await load()
  okMsg.value = `已回填（第 ${r.id} 行）｜N8 节点 ${r.node?.status || 'DONE'}`
}

watch(() => props.runId, load, { immediate: true })

const statusText = computed(() => {
  if (done.value) return '已回填'
  if (voided.value) return '已作废'
  if (prefill.value?.has_intent) return '待回填'
  return '缺 N0 登记'
})
const STATUS_CLS = { 已回填: 'ok', 已作废: 'idle', 待回填: 'wait', 缺N0登记: 'bad' }
const statusCls = computed(() => STATUS_CLS[statusText.value] || 'idle')
const minutesText = computed(() => {
  const bd = prefill.value?.prefill?.minutes_breakdown || []
  if (!bd.length) return '—'
  return bd.map((x) => `${x.stage} ${x.minutes}`).join(' + ') +
    ` = ${prefill.value.prefill.minutes} min`
})
</script>

<template>
  <div class="n8-panel">
    <div v-if="loading" class="empty">读取台账预填…</div>
    <div v-else-if="failed" class="empty">取不到台账预填（后端不可达）</div>
    <template v-else-if="prefill">
      <div class="n8-status">
        <span class="n8-state" :class="statusCls" data-n8-state>{{ statusText }}</span>
        <span class="muted" style="font-size: 11.5px">
          任务 {{ prefill.task_id || '—' }} · {{ prefill.prefill?.date || '—' }}
          · 账号 {{ prefill.prefill?.account || '—' }}
        </span>
      </div>

      <div class="n8-grid">
        <div><span>条数</span><b>{{ prefill.prefill?.count ?? 0 }}</b></div>
        <div><span>耗时</span><b>{{ prefill.prefill?.minutes ?? 0 }} min</b></div>
        <div><span>平台/模式</span><b>{{ prefill.prefill?.platform || '—' }}/{{ prefill.prefill?.mode || '—' }}</b></div>
        <div><span>关键词</span><b>{{ prefill.prefill?.query || '—' }}</b></div>
        <div><span>用途</span><b>{{ prefill.prefill?.purpose || '—' }}</b></div>
        <div><span>执行人</span><b>{{ prefill.prefill?.operator || '—' }}</b></div>
      </div>
      <div class="n8-sub muted">
        耗时构成：{{ minutesText }}（实测作业时间，不含人工审阅等待）
      </div>
      <div class="n8-path muted">
        落地路径：{{ (prefill.prefill?.path || '—').slice(0, 160) }}
        <template v-if="(prefill.prefill?.path || '').length > 160">…</template>
      </div>

      <!-- R57 · 已回填：只读展示**已落库的台账内容**（receipt 段 = 真相源），
           表单默认关闭；需要改写再点「修改回填」（幂等更新，不新增行）。 -->
      <div v-if="done && receipt" class="n8-closed" data-n8-closed>
        <div class="nc-head">
          <span class="nc-title">台账信息（已回填 · 第 {{ receipt.id }} 行）</span>
          <span class="muted" style="font-size: 11px">
            回填于 {{ (receipt.created_at || '').replace('T', ' ').slice(0, 19) }}
          </span>
          <span class="spacer"></span>
          <button class="btn ghost sm" data-n8-edit @click="editing = !editing">
            {{ editing ? '收起修改' : '修改回填' }}
          </button>
        </div>
        <div class="n8-grid">
          <div><span>条数</span><b>{{ receipt.count ?? 0 }}</b></div>
          <div><span>耗时</span><b>{{ receipt.minutes ?? 0 }} min</b></div>
          <div><span>平台/模式</span><b>{{ receipt.platform || '—' }}/{{ receipt.mode || '—' }}</b></div>
          <div><span>关键词</span><b>{{ receipt.query || '—' }}</b></div>
          <div><span>用途</span><b>{{ receipt.purpose || '—' }}</b></div>
          <div><span>执行人</span><b>{{ receipt.operator || '—' }}</b></div>
        </div>
        <div class="nc-field"><span>脱敏处理</span><p>{{ receipt.desensitize || '—' }}</p></div>
        <div class="nc-field"><span>异常</span><p>{{ receipt.anomaly || '—' }}</p></div>
        <div class="nc-field"><span>备注</span><p>{{ receipt.note || '—' }}</p></div>
        <div class="nc-path muted">落地路径：{{ (receipt.path || '—').slice(0, 200) }}</div>
        <div v-if="receipt.violation" class="n8-err">⚠️ 本次回填被标记为 violation（事后补录视为流程违规）</div>
      </div>

      <!-- 未回填（或已点「修改回填」）→ 表单展开 -->
      <div v-if="!done || editing" class="n8-form">
        <label class="nf-field">
          <span>脱敏处理（本人确认）</span>
          <textarea v-model="form.desensitize" rows="2" data-n8-desensitize></textarea>
        </label>
        <label class="nf-field">
          <span>异常（本人确认）</span>
          <input v-model="form.anomaly" data-n8-anomaly />
        </label>
        <label class="nf-field">
          <span>备注（本人确认）</span>
          <textarea v-model="form.note" rows="3" data-n8-note></textarea>
        </label>
      </div>

      <div class="n8-actions">
        <button v-if="!done || editing" class="btn primary sm"
                :disabled="submitting || !prefill.has_intent"
                data-n8-submit @click="submit">
          {{ submitting ? '回填中…' : (done ? '更新回填' : '回填台账') }}
        </button>
        <span v-if="okMsg" class="n8-ok" data-n8-ok>{{ okMsg }}</span>
        <span v-if="err" class="n8-err">⚠️ {{ err }}</span>
        <span v-if="!prefill.has_intent" class="n8-err">
          ⚠️ 缺 N0 事前登记 —— 回填会标 violation（事后补录视为流程违规）
        </span>
      </div>

      <!-- R56：作废 —— 登记了但采集从未执行（N3 被配额闸门拦截 / 人工放弃）。
           写 void 行而不是 receipt：receipt 的语义是「执行结果」，
           给没跑的 task 写 receipt 等于把「没跑」记成「跑了零产出」。
           void 行不计入采集频次（没采集就不该占周额度）。 -->
      <div class="n8-void" v-if="prefill.has_intent && !done">
        <div class="n8-void-hd muted">
          采集从未执行（N3 被拦截 / 人工放弃）？→ 作废本次登记
        </div>
        <label class="nf-field">
          <span>未执行原因（必填，审计凭据）</span>
          <input v-model="voidForm.reason" data-n8-void-reason
                 placeholder="如：N3 BLOCKED：weekly_max（本周 douyin 已 3/3 次）" />
        </label>
        <label class="nf-field">
          <span>备注</span>
          <textarea v-model="voidForm.note" rows="2" data-n8-void-note></textarea>
        </label>
        <div class="n8-actions">
          <button class="btn ghost sm" :disabled="voiding" data-n8-void @click="submitVoid">
            {{ voiding ? '作废中…' : (voided ? '更新作废' : '作废本次登记') }}
          </button>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.n8-panel { margin-top: 6px; }
.n8-status { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.n8-state {
  font-size: 11.5px; padding: 2px 10px; border-radius: 9px; font-weight: 700;
  background: var(--gray-bg); color: var(--gray);
}
.n8-state.ok { background: var(--green-bg); color: var(--green); }
.n8-state.wait { background: var(--amber-bg); color: var(--amber); }
.n8-state.bad { background: var(--red-bg, rgba(200, 40, 40, 0.08)); color: var(--red); }
.n8-grid {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px 12px;
  font-size: 12px; margin-bottom: 6px;
}
.n8-grid div { display: flex; gap: 6px; align-items: baseline; min-width: 0; }
.n8-grid span { color: var(--muted); font-size: 11px; flex: none; }
.n8-grid b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.n8-sub { font-size: 11.5px; margin-bottom: 3px; }
.n8-path { font-size: 11px; margin-bottom: 8px; word-break: break-all; }
/* R57 · 已回填的只读台账展示（表单关闭态） */
.n8-closed {
  margin: 8px 0; padding: 9px 11px;
  border: 1px solid var(--green); border-radius: 9px;
  background: var(--green-bg);
}
.nc-head { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; margin-bottom: 7px; }
.nc-title { font-size: 12.5px; font-weight: 700; color: var(--green); }
.nc-head .spacer { flex: 1; }
.nc-field { margin-top: 6px; font-size: 11.5px; line-height: 1.7; }
.nc-field > span { color: var(--muted); margin-right: 6px; }
.nc-field > p { margin: 0; color: var(--text); white-space: pre-wrap; word-break: break-word; }
.nc-path { margin-top: 7px; font-size: 11px; word-break: break-all; }
.n8-form { margin-bottom: 8px; }
.nf-field { display: flex; flex-direction: column; gap: 2px; margin-bottom: 6px; }
.nf-field span { font-size: 10.5px; color: var(--muted); }
.nf-field textarea, .nf-field input {
  font-size: 12px; padding: 4px 6px; border: 1px solid var(--line);
  border-radius: 6px; background: var(--bg); color: var(--text);
  font-family: inherit; resize: vertical;
}
.n8-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.n8-void {
  margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line);
}
.n8-void-hd { font-size: 11.5px; margin-bottom: 5px; }
.n8-ok { font-size: 12px; color: var(--green); }
.n8-err { color: var(--red); font-size: 12px; }
.empty { padding: 20px; text-align: center; color: var(--muted); font-size: 12.5px; }
@media (max-width: 720px) {
  .n8-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
