<script setup>
/**
 * UnitConfirm —— 单元划分确认（v3 §9 P1.5 F4）。
 *
 * 两块内容：
 *   ① **content_map 槽位**：值 / 证据 / `needs_review` 高亮——需要人工确认的槽位
 *      一眼可见（内容抽象没命中映射表时必须有人拍板）；
 *   ② **单元与帧数**：镜次 / 帧数 / 时长 / 版式 / 可行性——无解单元直接标红并
 *      附「最小不可满足集」（v3 §7.6：不给一句「求解失败」）。
 *
 * 口径纪律：**前端不做本地判定**——本组件不判断「能不能过」，只把后端给的
 * 事实摆出来（needs_review / infeasible 都是后端算好的），确认动作提交给后端，
 * 由后端决定收不收。
 */
import { computed, ref } from 'vue'

const props = defineProps({
  /** 后端给的单元列表 */
  units: { type: Array, default: () => [] },
  /** 后端给的 content_map（含 slots / structure） */
  contentMap: { type: Object, default: () => ({}) },
  /** 无解单元 [{unit, reasons:[{code,detail}]}] */
  infeasibleUnits: { type: Array, default: () => [] },
  /** 本组件负责的闸门（默认 N2：单元与成本档） */
  gate: { type: String, default: 'N2' },
  /** 被批准对象的哈希（绑定对象，不是绑定人） */
  targetHash: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm'])

const VERDICTS = [
  { value: 'approve', label: '通过' },
  { value: 'partial', label: '部分通过' },
  { value: 'reject', label: '驳回' },
]
/** 结论**不预填**（与 N1 同口径，2026-11-26/28 两次修正）：
 *  预填「通过」等于替人签字（v3 §10「不许 Agent 替人签 N1–N6」）。 */
const verdict = ref('')
const reason = ref('')

/** 槽位（content_map.slots）：值 + 证据 + 是否需要人工确认。 */
const slots = computed(() => {
  const raw = props.contentMap?.slots || {}
  return Object.entries(raw).map(([key, v]) => ({
    key,
    value: Array.isArray(v?.value) ? (v.value || []).join('、') : (v?.value || ''),
    original: v?.value_original || '',
    needsReview: !!v?.needs_review,
    evidence: v?.evidence || [],
  }))
})
const needReviewSlots = computed(() => slots.value.filter((s) => s.needsReview))

/** 无解单元的最小不可满足集（按 unit 归并）。 */
const unsatByUnit = computed(() => {
  const map = {}
  for (const bad of props.infeasibleUnits || []) {
    map[bad.unit] = bad.reasons || []
  }
  return map
})
const hasUnsat = computed(() => Object.keys(unsatByUnit.value).length > 0)

/** 本次提交会记录多少个「复核过的对象」（复核痕迹的可审计事实）。 */
const reviewedCount = computed(() => (props.units || []).length + slots.value.length)

function unitClass(u) {
  if (unsatByUnit.value[u.id]) return 'bad'
  if (u.layout_homogeneous === false) return 'bad'
  if (u.frames_in_trained_range === false) return 'bad'
  return ''
}

/**
 * 提交 N2 确认。
 *
 * **复核痕迹的口径（2026-11-28 修复）**：N2 审的是**单元划分方案本身**，
 * 不是原片单帧——所以痕迹是 `reviewed_objects`（复核过哪些单元/槽位），
 * **不是** `frames_sampled`。此前这里硬编码 `frames_sampled: []`，
 * 而 schema 的 `frames_sampled` 有 `minItems: 1` → **提交必被后端 400 拒**
 * （实测 Run#118 的 N2「提交 N2 确认」与「启动 R2」双双失败）。
 * 硬塞假抽帧来骗过校验是伪造，不做。
 */
function confirm() {
  const reviewed = (props.units || []).map((u) => ({
    kind: 'unit',
    id: String(u.id || ''),
    label: u.label || u.layout || '',
    note: u.layout || '',
  }))
  // 槽位也计入「看过的东西」——槽位是内容抽象的产物，同样要人拍板
  for (const s of slots.value) {
    reviewed.push({ kind: 'slot', id: String(s.key || ''),
                    label: s.value || '', note: Array.isArray(s.evidence) ? s.evidence.join('、') : '' })
  }
  emit('confirm', {
    gate: props.gate,
    target_hash: props.targetHash,
    verdict: verdict.value,
    reason: reason.value || '单元与成本档确认',
    review_evidence: {
      reviewed_objects: reviewed,
      shots_viewed: (props.units || []).flatMap((u) => u.shots || []),
      duration_s: (props.units || []).reduce((a, u) => a + (u.actual_duration_s || 0), 0),
      diff_notes: reason.value,
    },
  })
}
</script>

<template>
  <div class="uc">
    <!-- ① 槽位 -->
    <div class="uc-block" data-uc-slots>
      <div class="uc-head">
        content_map 槽位（{{ slots.length }} 个 · 需人工确认 {{ needReviewSlots.length }} 个）
        <span class="muted" style="font-weight: 400">
          不可变特征由图承担（资产），可变特征由提示词承担
        </span>
      </div>
      <table class="uc-table">
        <thead>
          <tr><th>槽位</th><th>值</th><th>原文</th><th>证据</th><th>人工确认</th></tr>
        </thead>
        <tbody>
          <tr v-for="s in slots" :key="s.key" :class="{ need: s.needsReview }"
              :data-slot="s.key">
            <td>{{ s.key }}</td>
            <td class="val">{{ s.value || '—' }}</td>
            <td class="orig">{{ s.original || '—' }}</td>
            <td class="ev">{{ (s.evidence || []).join('；') || '—' }}</td>
            <td>
              <span v-if="s.needsReview" class="flag" data-slot-need="1">需确认</span>
              <span v-else class="muted">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- ② 单元与帧数 -->
    <div class="uc-block" data-uc-units>
      <div class="uc-head">
        生成单元（{{ units.length }} 个）
        <span class="muted" style="font-weight: 400">
          版式同质 + 帧网格双硬约束；无解即给最小不可满足集
        </span>
      </div>
      <table class="uc-table">
        <thead>
          <tr><th>单元</th><th>镜次</th><th>帧数</th><th>实际时长</th><th>版式</th><th>可行性</th></tr>
        </thead>
        <tbody>
          <tr v-for="u in units" :key="u.id" :class="unitClass(u)" :data-unit="u.id">
            <td>{{ u.id }}</td>
            <td>{{ (u.shots || []).join(',') }}</td>
            <td>{{ u.frames }}</td>
            <td>{{ u.actual_duration_s }}s</td>
            <td>{{ u.layout }}</td>
            <td>
              <div v-if="unsatByUnit[u.id] && unsatByUnit[u.id].length" class="unsat">
                <div v-for="(r, i) in unsatByUnit[u.id]" :key="i" class="unsat-item">
                  <b>{{ r.code }}</b> · {{ r.detail }}
                </div>
              </div>
              <span v-else class="muted">可解</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- ③ 确认 -->
    <div class="uc-block uc-actions" data-uc-actions>
      <label class="uc-field">
        <span>结论</span>
        <select v-model="verdict" data-uc-verdict>
          <option value="" disabled>请选择…</option>
          <option v-for="v in VERDICTS" :key="v.value" :value="v.value">{{ v.label }}</option>
        </select>
      </label>
      <label class="uc-field wide">
        <span>意见</span>
        <input v-model="reason" data-uc-reason placeholder="例如：接受排除 G2（无解镜次）" />
      </label>
      <button class="btn primary sm" data-uc-confirm :disabled="props.disabled || !verdict" @click="confirm">
        提交{{ gate }}确认
      </button>
      <span class="muted" style="font-size: 11px" data-uc-reviewed>
        复核对象 {{ reviewedCount }} 项（{{ units.length }} 单元 + {{ slots.length }} 槽位）
      </span>
      <span v-if="hasUnsat" class="uc-warn">
        存在无解单元——后端会按最小不可满足集判定能否冻结
      </span>
    </div>
  </div>
</template>

<style scoped>
.uc { display: flex; flex-direction: column; gap: 10px; }
.uc-block { border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; background: var(--card); }
.uc-head { font-size: 12px; font-weight: 700; margin-bottom: 6px; display: flex; gap: 8px; flex-wrap: wrap; }
.uc-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.uc-table th, .uc-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.uc-table th { color: var(--muted); font-weight: 600; }
.uc-table tr.need { background: var(--amber-bg); }
.uc-table tr.bad { background: var(--red-bg); }
.uc-table td.val { font-weight: 600; }
.uc-table td.orig, .uc-table td.ev { color: var(--muted); }
.flag {
  font-size: 11px;
  font-weight: 700;
  color: var(--amber);
  background: var(--amber-bg);
  border: 1px solid var(--amber);
  border-radius: 9px;
  padding: 0 6px;
}
.unsat-item { font-size: 11px; color: var(--red); }
.uc-actions { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; background: var(--bg); }
.uc-field { display: flex; flex-direction: column; gap: 3px; min-width: 130px; }
.uc-field.wide { min-width: 240px; flex: 1; }
.uc-field span { font-size: 11px; color: var(--muted); }
.uc-field input, .uc-field select {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
}
.uc-warn { font-size: 11.5px; color: var(--amber); }
</style>
