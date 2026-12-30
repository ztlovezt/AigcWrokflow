<!--
  RemakeBriefMapping.vue · 2026-11-27

  **「N7 brief → 创作槽位」的归属修正**：此前该入口挂在 **R1（N1 复核）** 面板里，
  但它的产物（`source_brief_sha256` / `brief_transformer_version` /
  `brief_transform_report_sha256`）写进的是 **R4 定稿**构造的 ExecutionPlan
  （`remake_views._build_plan`，属 `_body_R4`），原创风险闸也在这一步生效
  （高风险 brief 未改写 → plan 冻结 409）。
  → **挂在 N1 面板里是「位置与归属不匹配」**（v3 §10「界面在骗人」类）。
  本组件把它挂到**真正归属它的 R4 节点**上。

  口径：
  - **前端不做本地判定**：转换/阻断全由后端 `POST /api/runs/{id}/remake/brief-transform` 判；
  - **不新增人工决策点**：这是执行动作（生成 plan 字段），不是 N1–N6 闸门（M6 ≤6 不破）；
  - **有副作用要说明**：转换会写 ExecutionPlan 并产生新 revision → 点击前明示。

  用法：<RemakeBriefMapping :run-id="runId" />
-->
<script setup>
import { ref } from 'vue'
import { post } from '../api/client'
import BriefTransformPanel from './BriefTransformPanel.vue'

const props = defineProps({
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['updated'])

const busy = ref(false)
const err = ref('')
const errCode = ref('')
const result = ref(null)

async function run() {
  if (props.runId == null) return
  busy.value = true
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${props.runId}/remake/brief-transform`, {})
  busy.value = false
  if (!r) {
    errCode.value = 'backend_unreachable'
    err.value = '后端不可达'
    return
  }
  if (r.blocked) {
    errCode.value = r.reason_code || 'brief_transform_blocked'
    err.value = r.reason_text || r.detail || '转换被阻断'
    result.value = {
      lossy: true,
      slots: r.slots || {},
      report: r.report || {},
      originalRisk: r.original_risk || { blocking: true, reasons: [err.value] },
    }
    emit('updated', r)
    return
  }
  result.value = {
    lossy: r.lossy !== false,
    slots: r.slots || {},
    report: r.report || {},
    originalRisk: r.original_risk || null,
    version: r.transformer_version || '',
  }
  emit('updated', r)
}
</script>

<template>
  <div class="rbm" data-r4-brief-mapping>
    <div class="rbm__head">
      <b>创作语义映射（N7 brief → 创作槽位）</b>
      <span class="muted" style="font-weight: 400; font-size: 11px">
        brief 是创作侧输入、breakdown 是事实侧输入；两者在 R4 定稿前汇流
      </span>
      <span class="spacer"></span>
      <button class="btn sm" data-r4-brief-btn :disabled="busy" @click="run">
        {{ busy ? '转换中…' : 'N7 brief → 创作槽位' }}
      </button>
    </div>
    <div v-if="err" class="rbm__err" data-r4-brief-err>
      ⚠️ <b>{{ errCode }}</b> · {{ err }}
    </div>
    <BriefTransformPanel
      v-if="result"
      :slots="result.slots"
      :report="result.report"
      :original-risk="result.originalRisk"
    />
  </div>
</template>

<style scoped>
.rbm {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 10px;
  border: 1px dashed var(--line);
  border-radius: 7px;
  background: var(--bg);
}
.rbm__head {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  font-size: 12px;
}
.rbm__err { font-size: 12px; color: var(--amber, #e8bd76); }
.spacer { flex: 1; }
</style>
