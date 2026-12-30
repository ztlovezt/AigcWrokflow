<script setup>
/**
 * RiskEvidencePanel —— 原创风险改写证据（2026-11-28）。
 *
 * 背景：brief 的 `ai_blueprint` 在 N7 是**硬编码空串**（v3 R-8 断点），
 * 高风险 brief 永远凑不齐改写证据 → 方案冻结必被拒（`unresolved_not_empty`）。
 *
 * 本组件：
 *   ① 展示闸门现状（等级 / 阻断 / 每镜缺口）；
 *   ② 拉取**候选**改写证据草稿（`GET .../risk-evidence`）——`to` 留空待人填；
 *   ③ 让人**逐镜填写「换成什么」**（`swaps[].to`），并可改 `originality_guard`；
 *   ④ 提交（`POST .../risk-evidence`）→ 写回 brief → 重置 R4。
 *
 * 纪律：
 *   · **不替人编**：候选的 `to` 是空的，填什么是人的决定；
 *   · 未填完不许提交（前端只做「必填」提示，判定仍在后端）；
 *   · 这是**人工决策点**（改写是创作判断），不是机器能替的。
 */
import { computed, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['applied'])

const draft = ref(null)
const gate = ref(null)
const loading = ref(false)
const failed = ref(false)
const busy = ref(false)
const msg = ref('')
const err = ref('')
const errCode = ref('')

/** 可编辑的证据副本（候选 → 人改）。 */
const guardText = ref('')
const swaps = ref([])          // [{shot_id, from, to, note}]
const rewrittenIds = ref([])

async function load() {
  if (props.runId == null) { draft.value = null; return }
  loading.value = true
  failed.value = false
  msg.value = ''
  err.value = ''
  const d = await get(`/runs/${props.runId}/remake/risk-evidence`, `riskEvidence:${props.runId}`)
  loading.value = false
  if (!d || d.__error) { failed.value = true; return }
  draft.value = d.draft
  gate.value = d.gate
  const ab = (d.draft && d.draft.ai_blueprint) || {}
  guardText.value = ab.originality_guard || ''
  rewrittenIds.value = (ab.rewritten_shot_ids || []).slice()
  swaps.value = (ab.swaps || []).map((s) => ({ ...s }))
}

watch(() => props.runId, load, { immediate: true })

/** 是否每镜都填了「换成什么」。 */
const allFilled = computed(() =>
  swaps.value.length > 0 && swaps.value.every((s) => String(s.to || '').trim()))

const filledCount = computed(() =>
  swaps.value.filter((s) => String(s.to || '').trim()).length)

async function submit() {
  if (!allFilled.value) {
    errCode.value = 'evidence_incomplete'
    err.value = '还有 %d 镜没填「换成什么」'.replace('%d', String(swaps.value.length - filledCount.value))
    return
  }
  busy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${props.runId}/remake/risk-evidence`, {
    ai_blueprint: {
      originality_guard: guardText.value,
      rewritten_shot_ids: rewrittenIds.value,
      swaps: swaps.value.map((s) => ({
        shot_id: s.shot_id, from: s.from, to: String(s.to || '').trim(), note: s.note,
      })),
    },
  })
  busy.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '提交失败（后端不可达）'
    return
  }
  msg.value = (r.next_action || '证据已写回 brief') +
    (r.gate && !r.gate.blocking ? '（闸门已通过）' : '')
  emit('applied', r)
  await load()
}
</script>

<template>
  <div class="rep" data-risk-evidence>
    <div class="rep-head">
      <b>原创风险改写证据</b>
      <span v-if="gate" class="st" :class="gate.blocking ? 'BLOCKED' : 'DONE'">
        {{ gate.blocking ? 'BLOCKED' : '通过' }}
      </span>
      <span class="muted" style="font-size: 11px">
        等级 {{ gate?.level || '—' }} · 需改写 {{ gate?.shot_stats?.shots_requiring_rewrite ?? 0 }} 镜
      </span>
      <span class="spacer"></span>
      <button class="btn sm ghost" data-risk-refresh @click="load">刷新</button>
    </div>

    <div v-if="loading && !draft" class="muted" style="font-size: 12px">读取候选草稿…</div>
    <div v-else-if="failed" class="muted" style="font-size: 12px">候选草稿取不到（后端不可达）</div>

    <template v-else-if="draft">
      <div class="rep-tip" data-risk-tip>
        {{ draft.note }} 候选已按 brief 现有信息填好 `from`，**`to`（换成什么）留空待人填**——
        改写是创作判断，平台不替你编。
      </div>

      <!-- 改写原则（可改） -->
      <label class="rep-field">
        <span>改写原则（originality_guard，可修改）</span>
        <textarea v-model="guardText" rows="4" data-risk-guard></textarea>
      </label>

      <!-- 逐镜 swaps：表格（2026-11-29：与 R1 复核包表格同一套排布） -->
      <div class="rr-table-wrap">
        <table class="rr-table">
          <thead>
            <tr><th>镜</th><th>原片元素</th><th>说明</th><th style="width: 40%">换成什么（to · 必填）</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in swaps" :key="s.shot_id" :data-risk-swap="s.shot_id">
              <td><b>{{ s.shot_id }}</b></td>
              <td class="desc">{{ s.from }}</td>
              <td class="desc">{{ s.note || '—' }}</td>
              <td>
                <input v-model="s.to" :data-risk-to="s.shot_id"
                       placeholder="例如：换成银发女战士，场景改为雪原营地" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="rep-actions">
        <span class="muted" style="font-size: 11px" data-risk-progress>
          已填 {{ filledCount }}/{{ swaps.length }} 镜
        </span>
        <button class="btn primary sm" data-risk-submit
                :disabled="busy || !allFilled" @click="submit">
          {{ busy ? '提交中…' : '提交改写证据并重跑 R4' }}
        </button>
      </div>

      <div v-if="msg" class="rep-ok" data-risk-msg>{{ msg }}</div>
      <div v-if="err" class="rep-err" data-risk-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</div>
    </template>
  </div>
</template>

<style scoped>
.rep {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 9px 11px;
  background: var(--card);
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.rep-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.rep-tip {
  font-size: 11.5px;
  color: var(--muted);
  background: var(--amber-bg);
  border: 1px solid var(--amber);
  border-radius: 7px;
  padding: 6px 9px;
  line-height: 1.6;
}
.rep-field { display: flex; flex-direction: column; gap: 3px; }
.rep-field span { font-size: 11px; color: var(--muted); }
.rep-field input, .rep-field textarea {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
  background: var(--bg);
  color: var(--text);
}
/* 表格沿用 R1 复核包的类名与视觉 */
.rr-table-wrap { overflow-x: auto; }
.rr-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.rr-table th, .rr-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.rr-table th { color: var(--muted); font-weight: 600; }
.rr-table td.desc { max-width: 300px; }
.rr-table input {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
  background: var(--bg);
  color: var(--text);
}
.rep-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.rep-ok { font-size: 12px; color: var(--green); }
.rep-err { font-size: 12px; color: var(--red); }
.st { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px; }
.st.BLOCKED { background: var(--amber-bg); color: var(--amber); }
.st.DONE { background: var(--green-bg); color: var(--green); }
</style>
