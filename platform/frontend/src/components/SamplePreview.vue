<script setup>
/**
 * SamplePreview —— 样片预览 + E4 质检分数墙（P2 / F5）。
 *
 * 职责：
 *   - 展示 R5 样片产物（视频路径 + 质检 JSON 摘录）；
 *   - 呈现 E4 分数与档位（pass / review / fail）；
 *   - ≥85 分才显示「可进付费」提示（人工放行闸门 N4 由后端判，前端只呈现）；
 *   - 前端不做本地判定：所有状态由后端返回原因码。
 *
 * 数据源：GET /api/runs/{id}/remake/samples（后端只读）
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
})

const data = ref(null)
const loading = ref(false)
const failed = ref(false)
let timer = null

async function load() {
  if (props.runId == null) return
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/remake/samples`, `samples:${props.runId}`)
  loading.value = false
  if (!d) { failed.value = true; return }
  data.value = d
}

/** E4 分数 → 档位（纯呈现映射，判定在后端） */
function tierOf(score) {
  if (score == null) return 'none'
  if (score >= 85) return 'pass'
  if (score >= 70) return 'review'
  return 'fail'
}

const TIER_LABEL = { pass: '通过', review: '待复核', fail: '回炉', none: '—' }
const TIER_CLASS = { pass: 'ok', review: 'warn', fail: 'err', none: '' }

/** 是否有任何一个单元达到放行线 */
const anyPass = computed(() =>
  (data.value?.qa_reports || []).some(r => tierOf(r.e4_score) === 'pass'))

/** 人工必查项（存在时不得显示「可进付费」） */
const humanRequired = computed(() =>
  (data.value?.qa_reports || []).flatMap(r => r.human_required || []))

onMounted(() => {
  load()
  // 5 秒轮询（与 workbench 节奏一致）
  timer = setInterval(load, 5000)
})
onBeforeUnmount(() => { if (timer) clearInterval(timer) })
</script>

<template>
  <div class="sp-panel">
    <div v-if="loading && !data" class="sp-empty">加载中…</div>
    <div v-else-if="failed" class="sp-empty">后端不可达，无法读取样片状态</div>
    <div v-else-if="!data || !data.samples || !data.samples.length" class="sp-empty">
      尚无样片（先完成 R5 样片节点）
    </div>

    <template v-else>
      <!-- 分数墙 -->
      <div class="sp-scores">
        <div
          v-for="r in data.qa_reports"
          :key="r.unit_id"
          class="sp-score-card"
          :class="TIER_CLASS[tierOf(r.e4_score)]"
        >
          <div class="sp-unit">{{ r.unit_id }}</div>
          <div class="sp-score">{{ r.e4_score ?? '—' }}</div>
          <div class="sp-tier">{{ TIER_LABEL[tierOf(r.e4_score)] }}</div>
          <div v-if="r.exemptions && r.exemptions.length" class="sp-exempt">
            豁免 {{ r.exemptions.length }} 项
          </div>
        </div>
      </div>

      <!-- 人工必查项 -->
      <div v-if="humanRequired.length" class="sp-human">
        ⚠ 人工必查 {{ humanRequired.length }} 项：{{ humanRequired.slice(0, 3).join('、') }}
        {{ humanRequired.length > 3 ? '…' : '' }}
      </div>

      <!-- 放行提示（仅呈现，判定在后端） -->
      <div v-if="anyPass && !humanRequired.length" class="sp-pass-hint">
        ✓ 有单元达到 85 分放行线（人工放行闸门 N4 由后端判）
      </div>

      <!-- 样片列表 -->
      <div class="sp-list">
        <div v-for="s in data.samples" :key="s.unit_id" class="sp-item">
          <span class="sp-name">{{ s.unit_id }}</span>
          <span class="sp-path">{{ s.path }}</span>
          <span v-if="s.qa_verdict" class="sp-verdict" :class="TIER_CLASS[tierOf(s.e4_score)]">
            {{ TIER_LABEL[tierOf(s.e4_score)] }}
          </span>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.sp-panel { padding: 4px 0; }
.sp-empty { padding: 16px; text-align: center; color: var(--muted); font-size: 13px; }
.sp-scores { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
.sp-score-card {
  min-width: 90px; padding: 10px 14px; border-radius: 10px;
  background: var(--card); border: 1px solid var(--line); text-align: center;
}
.sp-score-card.ok   { border-color: #15C578; }
.sp-score-card.warn { border-color: #E8BD76; }
.sp-score-card.err  { border-color: #E86A6A; }
.sp-unit { font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.sp-score { font-size: 28px; font-weight: 700; color: var(--text); }
.sp-tier { font-size: 13px; margin-top: 2px; }
.sp-exempt { font-size: 11px; color: var(--muted); margin-top: 4px; }
.sp-human {
  padding: 8px 12px; border-radius: 8px; background: rgba(232,189,118,0.12);
  border: 1px solid #E8BD76; color: #E8BD76; font-size: 13px; margin-bottom: 8px;
}
.sp-pass-hint {
  padding: 8px 12px; border-radius: 8px; background: rgba(21,197,120,0.1);
  border: 1px solid #15C578; color: #15C578; font-size: 13px; margin-bottom: 8px;
}
.sp-list { display: flex; flex-direction: column; gap: 6px; }
.sp-item {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 12px; border-radius: 8px;
  background: var(--card); border: 1px solid var(--line);
}
.sp-name { font-weight: 600; font-size: 13px; min-width: 40px; }
.sp-path { flex: 1; font-size: 12px; color: var(--muted); word-break: break-all; }
.sp-verdict { font-size: 12px; font-weight: 600; padding: 2px 8px; border-radius: 10px; }
.sp-verdict.ok   { background: rgba(21,197,120,0.15); color: #15C578; }
.sp-verdict.warn { background: rgba(232,189,118,0.15); color: #E8BD76; }
.sp-verdict.err  { background: rgba(232,106,106,0.15); color: #E86A6A; }
</style>
