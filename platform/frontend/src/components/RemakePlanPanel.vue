<script setup>
/**
 * RemakePlanPanel —— R4「提示词与工作流定稿」的展开面板（2026-11-29）。
 *
 * **归属**：R4 产出 ExecutionPlan（冻结在 N3 落定）、发布画布工作流、
 * 并在冻结前消化原创风险闸 → 四件事都归 R4，故同属一个节点，**点 R4 卡片展开**。
 *
 * 呈现范式**对齐 R1「深度拆解与人工复核」的展开效果**（`RemakePanel.vue`）：
 *   每块都是「**表格**（事实）+ **确认项**（人工动作）」的上下两段式。
 *
 * 口径纪律：
 *   - **前端不做本地判定**：冻结三闸的每一闸、失败原因码，全部由后端给；
 *   - 「冻结方案」是 N3 的**落定动作**——没有 N3 批准就冻结 → 后端 409
 *     `n3_not_approved`（证据四元组的 D 分量）；
 *   - 画布编辑**不自动回流**平台（v3 §8.7 配方版本化）——界面明示。
 */
import { computed, ref, watch } from 'vue'
import { get, post } from '../api/client'
import RemakeBriefMapping from './RemakeBriefMapping.vue'
import CanvasPanel from './CanvasPanel.vue'
import RiskEvidencePanel from './RiskEvidencePanel.vue'

const props = defineProps({
  runId: { type: [Number, String], default: null },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['updated'])

const plan = ref(null)
const status = ref(null)
const loading = ref(false)
const failed = ref(false)
const busy = ref(false)
const msg = ref('')
const err = ref('')
const errCode = ref('')
const freezeReasons = ref([])

async function load() {
  if (props.runId == null) { plan.value = null; return }
  loading.value = true
  failed.value = false
  const p = await get(`/runs/${props.runId}/remake/plan`, `remakePlan:${props.runId}`)
  plan.value = p && p.available ? p : null
  const s = await get(`/runs/${props.runId}/remake/status`, `remakeStatus:${props.runId}`)
  status.value = s && !s.__error ? s : null
  loading.value = false
  if (!p || p.__error) {
    // 「还没产出方案」是**正常状态**（不是错误）——后端按契约返回
    // 404 + {available:false, reason_code:"plan_not_ready"}
    if (p && p.__error && p.reason_code !== 'plan_not_ready') failed.value = true
  }
}

watch(() => props.runId, load, { immediate: true })

const planInfo = computed(() => plan.value?.plan || null)
const bindings = computed(() => planInfo.value?.reference_bindings || [])
const unresolved = computed(() => planInfo.value?.unresolved || [])

/**
 * **冻结三闸**（后端判定的三件事，前端只呈现）：
 *   ① 资产就绪 —— 有没有槽位绑定（reference_bindings）
 *   ② 未决为空 —— plan.unresolved 是否为空
 *   ③ 单元合规 —— 有没有无解单元（infeasible）
 */
const gates = computed(() => {
  const node = (status.value?.nodes || []).find((n) => n.node_key === 'R4') || null
  const infeasible = (node?.infeasible_units || []).length
  return [
    { key: 'assets', label: '资产就绪', ok: bindings.value.length > 0,
      detail: bindings.value.length
        ? bindings.value.map((b) => `${b.slot}→${b.asset_id}`).join('；')
        : '没有槽位绑定（先跑 R3 资产就绪）' },
    { key: 'unresolved', label: '未决为空', ok: unresolved.value.length === 0,
      detail: unresolved.value.length
        ? `${unresolved.value.length} 条未决项`
        : '无未决项' },
    { key: 'units', label: '单元合规', ok: infeasible === 0,
      detail: infeasible ? `${infeasible} 个无解单元` : '全部单元可行' },
  ]
})

async function freezePlan() {
  if (props.runId == null) return
  busy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  freezeReasons.value = []
  const r = await post(`/runs/${props.runId}/remake/plan/freeze`, {})
  busy.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '冻结失败（后端不可达）'
    freezeReasons.value = (r && r.reasons) || []
    return
  }
  msg.value = `方案已冻结（plan_sha256 ${(r.plan?.plan_sha256 || '').slice(0, 12)}）`
  emit('updated', r)
  await load()
}
</script>

<template>
  <div class="rpp" data-rnd-plan>
    <!-- ① 创作语义映射（N7 brief → 创作槽位）：R4 的输入侧 -->
    <RemakeBriefMapping :run-id="runId" @updated="(r) => { emit('updated', r); load() }" />

    <!-- ② 执行方案：冻结三闸（表格） + 冻结动作（确认项） -->
    <div class="rp-report" data-cp-plan data-rpp-plan>
      <div class="rr-head">
        执行方案
        <span class="muted" style="font-weight: 400">
          冻结三闸：资产就绪 · 未决为空 · 单元合规
        </span>
        <span class="spacer"></span>
        <span class="muted" style="font-weight: 400; font-size: 11.5px">
          <template v-if="planInfo">
            状态 {{ planInfo.state || 'draft' }} ·
            plan_sha256 <code>{{ (planInfo.plan_sha256 || '').slice(0, 16) }}</code>
          </template>
          <template v-else>尚未产出执行方案（先跑 R4 定稿）</template>
        </span>
      </div>

      <div v-if="loading && !planInfo" class="muted" style="font-size: 12px">读取执行方案…</div>
      <div v-else-if="failed" class="muted" style="font-size: 12px">执行方案取不到（后端不可达）</div>

      <div v-else class="rr-table-wrap">
        <table class="rr-table">
          <thead>
            <tr><th>冻结闸</th><th>结论</th><th>依据</th></tr>
          </thead>
          <tbody>
            <tr v-for="g in gates" :key="g.key" :class="{ need: !g.ok }" :data-freeze-gate="g.key">
              <td><b>{{ g.label }}</b></td>
              <td>
                <span class="st" :class="g.ok ? 'DONE' : 'BLOCKED'">
                  {{ g.ok ? '通过' : '未通过' }}
                </span>
              </td>
              <td class="desc">{{ g.detail }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 未决项 / 绑定明细（表格） -->
      <div v-if="bindings.length" class="rpp-sub">
        <div class="rr-head" style="font-weight: 600">槽位绑定（{{ bindings.length }}）</div>
        <div class="rr-table-wrap">
          <table class="rr-table">
            <thead><tr><th>槽位</th><th>资产</th><th>哈希</th><th>视图</th></tr></thead>
            <tbody>
              <tr v-for="b in bindings" :key="b.slot" :data-binding-slot="b.slot">
                <td><b>{{ b.slot }}</b></td>
                <td>{{ b.asset_id }}</td>
                <td><code>{{ (b.content_sha256 || '').slice(0, 12) }}</code></td>
                <td>{{ (b.views_used || []).join('、') || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="unresolved.length" class="rpp-sub">
        <div class="rr-head" style="font-weight: 600">未决项（{{ unresolved.length }}）</div>
        <div class="rr-table-wrap">
          <table class="rr-table">
            <thead><tr><th>原因码</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="(u, i) in unresolved" :key="i" class="need" data-unresolved-item>
                <td><b>{{ u.code }}</b></td>
                <td class="desc">{{ u.detail }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 冻结动作（确认项） -->
      <div class="rf-toolbar" style="margin-top: 10px">
        <b>冻结方案</b>
        <span class="muted" style="font-weight: 400">
          冻结 = N3 的落定动作（v3 §7.1：没有 N3 批准就冻结 = 产出没人批过的方案）
        </span>
        <span class="spacer"></span>
        <span v-if="msg" class="rf-ok">{{ msg }}</span>
        <span v-if="err" class="rf-err" data-cp-error data-rpp-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</span>
      </div>
      <div class="rf-actions">
        <button class="btn primary sm" data-cp-freeze
                :disabled="busy || disabled || runId == null" @click="freezePlan">
          {{ busy ? '冻结中…' : '冻结方案' }}
        </button>
        <a v-if="plan?.download_url" :href="plan.download_url" class="btn sm ghost"
           data-cp-download>下载方案</a>
      </div>

      <!-- 冻结被拒：逐条呈现后端原因码（前端不解释、不改判） -->
      <div v-if="freezeReasons.length" class="rpp-sub" data-cp-reasons>
        <div class="rr-head" style="font-weight: 600">冻结被拒（原因码）</div>
        <div class="rr-table-wrap">
          <table class="rr-table">
            <thead><tr><th>原因码</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="(r, i) in freezeReasons" :key="i" class="need" data-cp-reason>
                <td><b>{{ r.code }}</b></td>
                <td class="desc">{{ r.detail }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ③ 画布入口：workflow JSON → ComfyUI 画布（可打开、可编辑） -->
    <CanvasPanel :run-id="runId" />

    <!-- ④ 原创风险改写证据：高风险 brief 冻结前必填（候选 to 留空待人填） -->
    <RiskEvidencePanel :run-id="runId" @applied="(r) => { emit('updated', r); load() }" />
  </div>
</template>

<style scoped>
.rpp { display: flex; flex-direction: column; gap: 12px; }
.rp-report { border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; background: var(--card); }
.rr-head { font-size: 12px; font-weight: 700; margin-bottom: 6px; display: flex; gap: 8px; flex-wrap: wrap; align-items: baseline; }
.rr-table-wrap { overflow-x: auto; }
.rr-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.rr-table th, .rr-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.rr-table th { color: var(--muted); font-weight: 600; }
.rr-table td.desc { max-width: 420px; }
.rr-table tr.need { background: var(--amber-bg); }
.rpp-sub { margin-top: 9px; padding-top: 8px; border-top: 1px dashed var(--line); }
.rf-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.rf-actions { margin-top: 8px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.rf-ok { font-size: 12px; color: var(--green); }
.rf-err { font-size: 12px; color: var(--red); }
.st { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px; }
.st.DONE { background: var(--green-bg); color: var(--green); }
.st.BLOCKED { background: var(--amber-bg); color: var(--amber); }
</style>
