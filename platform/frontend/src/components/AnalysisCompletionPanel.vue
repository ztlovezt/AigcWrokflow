<script setup>
/**
 * N4.5「产物分析」完成摘要面板（方案 §3.1 AnalysisCompletionPanel）。
 *
 * 约束：
 *   - 作为**同一弹层的摘要视图**，不另开第二层弹窗；
 *   - 展示 headline、结论条数、证据回查、模式／模型、降级原因与下载动作；
 *   - 模式文案必须真实反映后端返回的 mode/model——规则版**不得**包装成 LLM 版（T1-20a）；
 *   - 下载出口保持三份已知产物，白名单与路径安全由后端保证（T1-20 下载与安全）。
 *
 * 最终方案 v1.0 §2.3：分组确认闸门——GROUP 产出后、数字被引用前，人工核对分组并锁定：
 * 复用 T1 步④「接受产物」的人工闸门交互（完成后由人点一下，平台才收口）。
 */
import { computed, ref, watch } from 'vue'
import { useReportStore } from '../stores/report'

const props = defineProps({
  visible: { type: Boolean, default: false },
  result: { type: Object, default: null },
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['close', 'view-report', 'retry'])

const reportStore = useReportStore()

/** 分组确认区数据：弹窗打开且分析完成时取批次详情（含 groups 与 groups_lock）。 */
const detail = ref(null)
const lockBusy = ref(false)
const lockError = ref('')

watch(
  () => [props.visible, (props.result || {}).batch, (props.result || {}).phase],
  async ([vis, batch, phase]) => {
    detail.value = null
    lockError.value = ''
    if (vis && batch && phase === 'done') {
      const res = await reportStore.fetchDetail(batch)
      detail.value = res.ok ? res.data : null
    }
  },
  { immediate: true },
)

const groups = computed(() => (detail.value && detail.value.groups) || [])
const hasGroups = computed(() => groups.value.length > 0)
const groupsLock = computed(
  () => (detail.value && detail.value.meta && detail.value.meta.groups_lock) || { locked: false },
)
const groupsLocked = computed(() => !!groupsLock.value.locked)

/** 组行告警：空组 / 关键词重叠标注——锁定时必须被看见（问题一的空组可见性）。 */
const groupWarn = (g) => (g.count === 0) || !!(g.overlap_note)

const NATURE = { target: '目标', control: '对照', noise: '噪声', unknown: '未归类' }
const natureLabel = (g) => NATURE[g.nature] || g.nature || '—'
const natureCls = (g) => `nat-${g.nature || 'unknown'}`

async function doLock() {
  lockBusy.value = true
  lockError.value = ''
  try {
    await reportStore.lockGroups((props.result || {}).batch)
    const res = await reportStore.fetchDetail((props.result || {}).batch)
    if (res.ok) detail.value = res.data
  } catch (e) {
    lockError.value = (e && e.message) || '锁定失败'
  } finally {
    lockBusy.value = false
  }
}

async function doRelock() {
  if (!window.confirm('解除锁定后：重新分析将走新分组（原锁定失效），数字可能变化。确认解除？')) return
  lockBusy.value = true
  lockError.value = ''
  try {
    await reportStore.relockGroups((props.result || {}).batch)
    const res = await reportStore.fetchDetail((props.result || {}).batch)
    if (res.ok) detail.value = res.data
  } catch (e) {
    lockError.value = (e && e.message) || '解除锁定失败'
  } finally {
    lockBusy.value = false
  }
}

/** 是否有可查看的批次（无批次时不显示「查看完整报告」入口）。 */
const hasBatch = computed(() => !!d.value.batch)

/** 失败态：给出真实原因 + 重试入口（L-5）。 */
const failed = computed(() => d.value.phase === 'failed' || d.value.phase === 'cancelled')
const failText = computed(() => {
  if (d.value.phase === 'cancelled') return '分析已取消'
  return d.value.error || '分析失败'
})

const d = computed(() => props.result || {})
const validation = computed(() => d.value.validation || {})

const modeText = computed(() => {
  if (d.value.mode === 'llm') {
    return 'AI 分析' + (d.value.model ? `（${d.value.model}）` : '')
  }
  return '规则生成（LLM 不可用时自动降级）'
})

const reportUrl = computed(() => d.value.report_url || '')
</script>

<template>
  <div v-if="visible" id="modal" class="modal show" @click.self="emit('close')">
    <div class="box" role="dialog" aria-modal="true" aria-label="产物分析完成">
      <span class="close" id="modal-close" @click="emit('close')">×</span>
      <h3 id="m-title">{{ failed ? '产物分析未完成' : '产物分析完成' }}</h3>
      <div class="muted" id="m-sub">
        Run #{{ runId }} · 批次 <code>{{ d.batch || '' }}</code> ·
        <template v-if="!failed">{{ modeText }} · 用时 {{ d.elapsed_sec ?? '?' }}s</template>
        <template v-else>{{ failText }}</template>
      </div>
      <div id="m-body">
        <!-- 失败态：真实原因 + 重试（L-5） -->
        <el-alert
          v-if="failed"
          type="error"
          :closable="false"
          show-icon
          :title="failText"
        />
        <div v-if="failed" style="margin-top: 10px">
          <el-button type="primary" size="small" id="btn-retry-analyze"
            @click="emit('retry', runId)">
            重试分析
          </el-button>
          <span class="muted" style="font-size: 11.5px; margin-left: 8px">
            重试不会产生重复任务（同一 Run 只会有一轮分析在跑）
          </span>
        </div>

        <el-descriptions v-else class="detail-dl" :column="1" border size="small">
          <el-descriptions-item label="一句话结论">
            <b>{{ d.headline || '（报告未给出 headline）' }}</b>
          </el-descriptions-item>
          <el-descriptions-item label="结论条数">
            {{ d.findings_count ?? '?' }} 条
          </el-descriptions-item>
          <el-descriptions-item label="数据核对">
            <template v-if="validation.verified != null">
              对得上 <b style="color: var(--green)">{{ validation.verified }}</b> 条 · 无证据
              {{ validation.unverified ?? 0 }} 条 · 引用有误 {{ validation.error ?? 0 }} 条
            </template>
            <template v-else>—</template>
          </el-descriptions-item>
        </el-descriptions>

        <!-- T1-20a：降级原因必须可见 -->
        <div v-if="!failed && d.fallback_reason" class="muted" style="margin-top: 6px">
          降级原因：{{ d.fallback_reason }}
        </div>

        <!-- 最终方案 v1.0 §2：分组确认闸门（人工锁定，复用 T1 步④「接受产物」交互模式） -->
        <section v-if="!failed && hasGroups" class="group-confirm">
          <div class="gc-head">
            <b>内容分组核对</b>
            <span class="pill" :class="groupsLocked ? 'ok' : 'warn'">
              {{ groupsLocked ? '已锁定' : '待确认分组' }}
            </span>
          </div>
          <div class="muted gc-note">
            分组由模型判定、每次可能不同；锁定后本次分法固定，同一输入复跑数字逐字节一致。
            <template v-if="!groupsLocked">请核对组名、性质与部数后锁定。</template>
          </div>
          <table class="gc-table">
            <thead>
              <tr><th>组名</th><th>性质</th><th>部数</th><th>判定依据</th></tr>
            </thead>
            <tbody>
              <tr v-for="g in groups" :key="g.id || g.name" :class="{ warn: groupWarn(g) }">
                <td>{{ g.name }}</td>
                <td><span class="nat" :class="natureCls(g)">{{ natureLabel(g) }}</span></td>
                <td>{{ g.count }}</td>
                <td class="muted">{{ g.rationale || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="!groupsLocked" class="gc-actions">
            <el-button type="primary" size="small" id="btn-lock-groups"
                       :disabled="lockBusy" @click="doLock">
              {{ lockBusy ? '锁定中…' : '确认锁定分组' }}
            </el-button>
            <span class="muted" style="font-size: 11.5px; margin-left: 8px">
              锁定不影响本次报告内容；未锁定时数字可能被复跑改写
            </span>
          </div>
          <div v-else class="gc-actions">
            <span class="muted" style="font-size: 11.5px">
              锁定于 {{ groupsLock.locked_at || '—' }} · {{ groupsLock.operator || '本人' }}
              · 指纹 {{ (groupsLock.fingerprint || '').slice(0, 12) }}
            </span>
            <el-button size="small" text type="primary" id="btn-relock-groups"
                       :disabled="lockBusy" @click="doRelock">
              解除锁定（重新分组）
            </el-button>
          </div>
          <div v-if="lockError" class="gc-error">⚠️ {{ lockError }}</div>
        </section>

        <div v-if="!failed" class="muted" style="margin-top: 8px; font-size: 11.5px">
          报告含：报告导读 → 执行摘要（逐条点名作品）→ 数据概况与质量审计 → 内容分组（每组 Top3 + 原帖）→ 互动与评论深读 → 核心发现 → 行动建议 →
          三档决议（通过/修改后通过/驳回重跑）。
        </div>

        <div v-if="!failed && reportUrl" style="margin-top: 10px">
          <a class="btn primary" :href="reportUrl" download>下载分析报告（.md）</a>
          <a class="btn sm" style="margin-left: 6px" :href="`${reportUrl}?file=findings.json`" download>
            结构化结果
          </a>
          <a class="btn sm" style="margin-left: 6px" :href="`${reportUrl}?file=stats.json`" download>
            统计明细
          </a>
        </div>

        <!-- §5.1：在摘要与下载之外提供「查看完整报告」——页内阅读，不触发下载 -->
        <div v-if="!failed && hasBatch" style="margin-top: 12px">
          <el-button type="primary" size="small" id="btn-view-full-report"
            @click="emit('view-report', d.batch)">
            查看完整报告
          </el-button>
          <span class="muted" style="font-size: 11.5px; margin-left: 8px">
            在页面内阅读全文、证据与时效性（不触发下载）
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.modal {
  position: fixed;
  inset: 0;
  background: rgba(20, 18, 14, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 50;
  padding: 20px;
}
.box {
  background: var(--card);
  border-radius: 12px;
  max-width: 720px;
  width: 100%;
  max-height: 84vh;
  overflow: auto;
  padding: 20px 22px;
}
.box h3 { font-size: 16px; margin-bottom: 4px; }
.close { float: right; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
dl { display: grid; grid-template-columns: 104px 1fr; gap: 6px 12px; font-size: 13px; margin-top: 12px; }
dt { color: var(--muted); }
dd { word-break: break-all; }
.detail-dl { margin-top: 12px; }
.detail-dl :deep(.el-descriptions__label) { width: 104px; color: var(--muted); }
.detail-dl :deep(.el-descriptions__content) { word-break: break-all; }

/* 分组确认闸门（最终方案 v1.0 §2.3） */
.group-confirm { margin-top: 14px; border: 1px dashed var(--line); border-radius: 10px; padding: 10px 12px; }
.gc-head { display: flex; align-items: center; gap: 10px; font-size: 13.5px; }
.gc-note { font-size: 11.5px; margin: 4px 0 8px; }
.pill { font-size: 11px; padding: 1px 9px; border-radius: 9px; font-weight: 600; }
.pill.ok { background: var(--green-bg); color: var(--green); }
.pill.warn { background: var(--pink-bg); color: var(--pink); }
.gc-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.gc-table th, .gc-table td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line); }
.gc-table th { color: var(--muted); font-weight: 600; background: var(--bg); }
.gc-table tr.warn td { background: var(--amber-bg); }
.nat { font-size: 11px; padding: 0 7px; border-radius: 8px; font-weight: 600; }
.nat-target { background: var(--blue-bg); color: var(--blue); }
.nat-control { background: var(--green-bg); color: var(--green); }
.nat-noise { background: var(--amber-bg); color: var(--amber); }
.nat-unknown { background: var(--gray-bg); color: var(--gray); }
.gc-actions { margin-top: 10px; display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
.gc-error { margin-top: 6px; font-size: 12px; color: var(--red); }
</style>
