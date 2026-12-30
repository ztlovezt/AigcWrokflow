<script setup>
/**
 * N7Panel —— N7「拉片表与生产 brief」的运行情况面板（阶段 3）。
 *
 * 归属：① Run 列表 N7 节点卡徽标 / 摘要条 /「查看拉片产物」按钮弹层；
 *       ② （预留）发起页 N7 步骤体。
 *
 * 数据源：
 *   GET /api/runs/{id}/n7/status       —— 交付物只读扫描（阶段 + 待核验分布 + 文件族）
 *   GET /api/runs/{id}/n7/exec-status  —— 拉片进程执行态
 *   GET /api/runs/{id}/n7/draft        —— 拉片表单数据（草稿行 + 语义三列 + 帧图）
 * 动作：
 *   POST /n7/start    发起 init → draft（节点 → AWAIT_HUMAN 待人审）
 *   POST /n7/draft    人工修订写回（draft CSV 可改列 + sidecar 语义三列）
 *   POST /n7/promote  提升为正式卡 + brief（节点 → DONE）
 *
 * 口径纪律：
 *   - **不重算**：待核验分布、时长、帧数全部来自服务端；前端只编辑人工可改列；
 *   - **语义三列在 sidecar**（variable_slot / reuse_type / original_risk），
 *     写回由后端同时落 draft CSV 与 sidecar，promote 才重新装配正式卡；
 *   - 「声音/镜头运动/转场」三列物理上填不了（静帧），不在表单里出现。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
  /** 紧凑模式：只给状态条（Run 列表摘要条用） */
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['updated'])

const data = ref(null)
const loading = ref(false)
const failed = ref(false)
const exec = ref(null)
/** 拉片表单（草稿：过程产物，可修订） */
const form = ref(null)
/** 正式卡 + brief（交付物：已产出态的主体视图） */
const card = ref(null)
/** 是否展开草稿表单（已产出时默认折叠，只看交付物） */
const showDraft = ref(false)
const formLoading = ref(false)
const saving = ref(false)
const saveMsg = ref('')
const saveError = ref('')
/** 动作态 */
const starting = ref(false)
const promoting = ref(false)
const actionError = ref('')
let execTimer = null

async function load() {
  if (props.runId == null) return
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/n7/status`, `n7Status:${props.runId}`)
  loading.value = false
  if (!d) {
    failed.value = true
    return
  }
  data.value = d
  if (d.status === '已产出') {
    // 交付物主体：正式卡 + brief（草稿折叠，可展开回看/再修订）
    await loadCard()
    if (!showDraft.value) form.value = null
  } else if (d.status === '草稿待人审') {
    await loadForm()
  }
}

/** 正式卡 + brief 摘要（已产出态）。 */
async function loadCard() {
  if (props.runId == null) return
  const d = await get(`/runs/${props.runId}/n7/card`, `n7Card:${props.runId}`)
  if (d && d.available) card.value = d
}

async function loadExec() {
  if (props.runId == null) return
  const d = await get(`/runs/${props.runId}/n7/exec-status`, `n7Exec:${props.runId}`)
  if (d) exec.value = d
}

async function loadForm() {
  if (props.runId == null) return
  formLoading.value = true
  const d = await get(`/runs/${props.runId}/n7/draft`, `n7Draft:${props.runId}`)
  formLoading.value = false
  if (d && d.available) form.value = d
}

function syncExecPolling() {
  stopExecPolling()
  if (!exec.value || !exec.value.running) return
  execTimer = setInterval(async () => {
    await loadExec()
    if (exec.value && !exec.value.running) {
      stopExecPolling()
      form.value = null
      await load()
      emit('updated')
    }
  }, 2000)
}

function stopExecPolling() {
  if (execTimer) {
    clearInterval(execTimer)
    execTimer = null
  }
}

/** 发起拉片（init → draft）。 */
async function startCard() {
  starting.value = true
  actionError.value = ''
  const r = await post(`/runs/${props.runId}/n7/start`, {})
  starting.value = false
  if (!r || r.blocked) {
    actionError.value =
      (r && (r.reason_text || r.reason || r.detail)) || '发起拉片失败（后端不可达）'
    return
  }
  await loadExec()
  syncExecPolling()
}

/** 保存人工修订（写回 draft CSV + sidecar）。 */
async function saveDraft() {
  if (!form.value) return
  saving.value = true
  saveMsg.value = ''
  saveError.value = ''
  const rows = form.value.rows.map((r) => ({
    shot_id: r.shot_id,
    画面: r['画面'], 景别: r['景别'], '内容/动作': r['内容/动作'],
    '台词/字幕': r['台词/字幕'], 情绪功能: r['情绪功能'], 叙事功能: r['叙事功能'],
    生成提示词: r['生成提示词'], 待核验: r['待核验'], 需人工确认: r['需人工确认'],
    variable_slot: r.variable_slot, reuse_type: r.reuse_type,
    original_risk: r.original_risk,
  }))
  const r = await post(`/runs/${props.runId}/n7/draft`, { rows })
  saving.value = false
  if (!r || r.blocked) {
    saveError.value =
      (r && (r.reason_text || r.reason || r.detail)) || '保存失败（后端不可达）'
    return
  }
  saveMsg.value = `已保存 ${r.updated} 镜修订（必查降至 ${r.stats?.must_check ?? 0} 行）`
  await load()
}

/** 提升为正式卡 + brief。 */
async function promote() {
  promoting.value = true
  actionError.value = ''
  const r = await post(`/runs/${props.runId}/n7/promote`, {})
  promoting.value = false
  if (!r || r.blocked) {
    actionError.value =
      (r && (r.reason_text || r.reason || r.detail)) || '提升失败（后端不可达）'
    return
  }
  await loadExec()
  syncExecPolling()
}

watch(() => [props.runId, props.compact], load, { immediate: true })
watch(() => props.runId, loadExec, { immediate: true })
watch(exec, syncExecPolling)
onBeforeUnmount(stopExecPolling)

/** R53：状态徽标取后端算好的 status（已含「拉片失败 / 可提交正式卡」判定）。
 *  后端按**草稿就绪度**判定，就绪时不再显示失败态——用户补齐草稿后状态自动跟上。 */
const status = computed(() => data.value?.status || '—')
const STATUS_CLS = {
  已产出: 'ok',
  可提交正式卡: 'ok',
  草稿待人审: 'wait',
  骨架已生成: 'wait',
  拉片失败: 'bad',
  未生成: 'idle',
  未选择: 'idle',
  'N6 未产出': 'idle',
}
const statusCls = computed(() => STATUS_CLS[status.value] || 'idle')

const canStart = computed(
  () => data.value?.n6_ready && !data.value?.available
    && data.value?.status !== '草稿待人审' && !exec.value?.running,
)
/** R52（2026-11-24）：草稿在磁盘上还在，但节点曾 FAILED——
 *  「开始拉片」被排除、「提升为正式卡」又只会再次失败 → 用户**无路可走**。
 *  这里给出独立的「重跑 draft」入口，复用 /n7/start 的覆盖语义。 */
const canRerunDraft = computed(
  () => data.value?.node_status === 'FAILED' && data.value?.n6_ready
    && !data.value?.available && !exec.value?.running,
)
/**
 * R53（2026-11-25）：「能不能提升正式卡」的**唯一判据是草稿就绪度**
 * （后端 `n7_card.draft_readiness` 复刻 promote 的语义格装配逐列检查）。
 *
 * 为什么不能用 `node_reason_code`：它会被**历史失败**污染——Run #91 实测
 * draft 先失败（draft_failed → 节点 FAILED），之后 promote 又失败，
 * 但节点已是 FAILED、`error` 事件不再合法 → 原因被静默吞掉，
 * reason_code 永远停在 draft_failed。用户补齐全部语义格后，草稿实际已可提升，
 * 按 reason_code 判断却给出「不可提升」→ **「提升为正式卡」按钮消失**。
 *
 * 用就绪度后：草稿缺格 → 按钮禁用并列出缺哪几格；补齐 → 按钮自动恢复可用，
 * 且状态从「拉片失败」自动翻成「可提交正式卡」。
 */
const draftReady = computed(() => data.value?.draft_ready === true)
const missingCells = computed(() => data.value?.draft_missing || [])
const canPromote = computed(
  () => (data.value?.status === '草稿待人审' || data.value?.status === '可提交正式卡')
    && draftReady.value
    && !exec.value?.running,
)
/** R53：按钮**始终可见**（草稿在就算），就绪即可点；不就绪则禁用并说明原因。
 *  此前按 status/节点状态隐藏，导致用户看不到「提升为正式卡」这个出口。 */
const showPromote = computed(
  () => data.value?.status === '草稿待人审' || data.value?.status === '可提交正式卡'
    || data.value?.status === '拉片失败',
)
const promoteTitle = computed(() => {
  if (!draftReady.value) {
    return `草稿语义格未补齐（缺 ${data.value?.draft_missing_count ?? 0} 个）——` +
      '请先在下方表单补齐并「保存修订」'
  }
  return '草稿 + sidecar → 正式 13 列卡 + 完整 brief（请先保存修订）'
})
/** 失败但草稿已就绪 → 可提升（此时提示语要说的是「之前失败过，但已补齐」） */
const failedButReady = computed(
  () => data.value?.node_status === 'FAILED' && draftReady.value,
)
/** 节点 FAILED 的真实原因（与磁盘 status 分开，重启后仍在——来自 NodeTask.reason_text） */
const failureText = computed(() => {
  if (data.value?.node_status !== 'FAILED') return ''
  return (data.value?.node_reason_code || 'FAILED')
    + (data.value?.node_reason_text ? '：' + data.value.node_reason_text : '')
})
/** 缺格提示：精确到「哪一镜的哪一列」，供人工补齐 */
const missingText = computed(() => {
  if (!missingCells.value.length) return ''
  const byShot = {}
  missingCells.value.forEach((m) => {
    byShot[m.shot_id] = byShot[m.shot_id] || []
    byShot[m.shot_id].push(m.column)
  })
  return Object.keys(byShot)
    .map((sid) => `${sid} 缺 ${byShot[sid].join('、')}`)
    .join('；')
})

const execText = computed(() => {
  const e = exec.value
  if (!e || e.phase === 'idle') return ''
  if (e.phase === 'done') return '拉片完成'
  if (e.phase === 'await_human') return e.progress_text || '草稿待人审'
  if (e.phase === 'failed') return `拉片失败：${e.error || '未知原因'}`
  if (e.phase === 'cancelled') return '拉片已取消'
  return e.progress_text || '拉片进行中…'
})

/** 表单脏标记（有未保存修订时提示） */
const dirty = ref(false)
watch(form, () => { saveMsg.value = '' }, { deep: true })

const TIER_OPTIONS = ['无', '轻微', '关键', '失败']
const REUSE_OPTIONS = ['可复用结构', '必须改写']
const RISK_OPTIONS = ['低', '中', '高']
const NARRATIVE_VOCAB = ['钩子', '立论', '转折', '情绪', '剧情', '高潮', '收尾']
const EMOTIONAL_VOCAB = ['肃穆', '沉重', '苦难', '亲近', '悲壮', '孤寂', '温暖', '挫败', '正式']
const SHOT_SIZE_VOCAB = ['远景', '大全景', '全景', '中景', '中近景', '近景',
  '特写', '大特写', '空镜', '图文卡']

const files = computed(() => (data.value?.files) || {})
</script>

<template>
  <div class="n7-panel">
    <!-- 紧凑态：Run 列表摘要条 -->
    <template v-if="props.compact">
      <div v-if="loading" class="muted" style="font-size: 12px">读取 N7 状态…</div>
      <div v-else-if="failed" class="muted" style="font-size: 12px">N7 状态取不到（后端不可达）</div>
      <div v-else class="n7-compact">
        <span class="n7-state" :class="statusCls">{{ status }}</span>
        <span v-if="data?.draft_stats?.total" class="muted" style="font-size: 11.5px">
          {{ data.draft_stats.total }} 镜 · 必查 {{ data.draft_stats.must_check }} 行
        </span>
      </div>
    </template>

    <!-- 完整态 -->
    <template v-else>
      <div v-if="loading" class="empty">读取 N7 状态…</div>
      <div v-else-if="failed" class="empty">取不到 N7 状态（后端不可达）</div>
      <template v-else-if="data">
        <!-- ① 状态条 -->
        <div class="n7-status">
          <span class="n7-state" :class="statusCls">{{ status }}</span>
          <span v-if="execText" class="muted" style="font-size: 11.5px">{{ execText }}</span>
        </div>

        <!-- ② 说明 -->
        <p class="n7-desc">
          <b>拉片表与生产 brief（N7 · 步号⑩）</b>：对 N6 深挖的视频逐帧识别
          （画面 / 景别 / 字幕）→ 生成带证据的拉片草稿 → 人工核对修订 →
          提升为正式 13 列拉片表与生产 brief。
          <template v-if="!data.aweme_id">请先在 N5 候选清单选片，并完成 N6 深挖。</template>
          <template v-else-if="!data.n6_ready">N6 深挖产物未产出，请先在 N6 节点完成「开始深挖」。</template>
        </p>

        <!-- ③ 动作区 -->
        <div class="n7-actions">
          <button
            v-if="canStart"
            id="btn-n7-start"
            class="btn primary sm"
            :disabled="starting"
            :data-n7-start="runId"
            title="生成骨架并逐帧多模态识别（平台调度 make_card init + fill_card draft）"
            @click="startCard"
          >
            {{ starting ? '正在发起…' : '开始拉片' }}
          </button>
          <button
            v-if="showPromote"
            id="btn-n7-promote"
            class="btn primary sm"
            :disabled="promoting || saving || !canPromote"
            :data-n7-promote="runId"
            :title="promoteTitle"
            @click="promote"
          >
            {{ promoting ? '正在提升…' : '提升为正式卡' }}
          </button>
          <button
            v-if="canRerunDraft"
            id="btn-n7-rerun-draft"
            class="btn primary sm"
            :disabled="starting || saving"
            :data-n7-rerun-draft="runId"
            title="重跑逐帧多模态识别（覆盖旧草稿 + sidecar；节点 FAILED 时的恢复出口）"
            @click="startCard"
          >
            {{ starting ? '正在重跑…' : '重跑 draft' }}
          </button>
          <span v-if="exec && exec.running" class="muted" style="font-size: 11.5px">
            拉片进行中{{ exec.progress_stage ? `（${exec.progress_stage}）` : '' }}…
          </span>
          <span v-if="actionError" class="n7-err">⚠️ {{ actionError }}</span>
        </div>

        <!-- ③b 节点 FAILED / 草稿缺格：显示真实失败原因与补齐指引 -->
        <div v-if="failureText || missingCells.length" class="n7-failed"
             :class="{ ok: draftReady }" :data-n7-failure="runId">
          <b v-if="failureText">拉片失败</b>：{{ failureText }}
          <span v-if="missingCells.length" class="muted">
            — 仍缺 <b>{{ data.draft_missing_count }}</b> 个语义格：{{ missingText }}。
            请在下方表单逐镜补齐后点「保存修订」。
          </span>
          <span v-else-if="failedButReady" class="muted">
            — <b>草稿已补齐，语义格全部就绪</b>，可直接点「提升为正式卡」；
            若不确定改对没有，可点「重跑 draft」重新识别。
          </span>
        </div>

        <!-- ④ 待核验分布 -->
        <div v-if="data.draft_stats && data.draft_stats.total" class="n7-stats">
          <span class="ns-item">共 <b>{{ data.draft_stats.total }}</b> 镜</span>
          <span v-for="t in ['无','轻微','关键','失败']" :key="t" class="ns-item">
            {{ t }} <b :class="{ bad: t==='关键'||t==='失败' }">{{ data.draft_stats.dist[t] || 0 }}</b>
          </span>
          <span class="ns-item muted">必查（关键+失败）<b class="bad">{{ data.draft_stats.must_check }}</b> 行</span>
        </div>

        <!-- ⑤ 交付物主体：正式卡 + brief 摘要（已产出态） -->
        <div v-if="card && card.available" class="n7-card">
          <div class="nc-head">
            正式拉片表（{{ card.shot_count }} 镜 · {{ card.columns.length }} 列）
            <span class="muted" style="font-weight: 400">promote 产出，即 N8 二创的直接输入</span>
            <span class="spacer"></span>
            <button class="btn sm ghost" :data-n7-toggle-draft="runId"
                    @click="showDraft = !showDraft; if (showDraft) loadForm()">
              {{ showDraft ? '收起草稿' : '查看/修订草稿' }}
            </button>
          </div>
          <div class="nc-table-wrap">
            <table class="nc-table">
              <thead>
                <tr>
                  <th v-for="c in card.columns" :key="c">{{ c }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, i) in card.rows" :key="i">
                  <td v-for="c in card.columns" :key="c" :title="row[c]">{{ row[c] || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- brief 摘要 -->
          <div v-if="card.brief" class="nc-brief">
            <div class="nc-brief-head">生产 brief 摘要</div>
            <div class="nc-brief-grid">
              <div><span>报告号</span><b>{{ card.brief.source?.report_id || '—' }}</b></div>
              <div><span>标题</span><b>{{ card.brief.source?.title || '—' }}</b></div>
              <div><span>时长</span><b>{{ card.brief.source?.duration || '—' }}</b></div>
              <div><span>赞/藏/评</span><b>{{ card.brief.source?.likes || '—' }}/{{ card.brief.source?.favorites || '—' }}/{{ card.brief.source?.comments || '—' }}</b></div>
              <div><span>来源</span><b>{{ card.brief.source?.source_url || '—' }}</b></div>
              <div><span>镜头数</span><b>{{ (card.brief.shots || []).length }}</b></div>
            </div>
            <div v-if="card.brief.core_formula || card.brief.summary" class="nc-brief-text">
              <div v-if="card.brief.core_formula"><span>核心公式</span>{{ card.brief.core_formula }}</div>
              <div v-if="card.brief.summary"><span>摘要</span>{{ card.brief.summary }}</div>
              <div v-if="card.brief.originality_guard">
                <span>原创护栏</span>{{ card.brief.originality_guard }}
              </div>
            </div>
            <div v-if="Object.keys(card.brief.variables || {}).length" class="nc-brief-text">
              <div><span>变量槽</span>{{ Object.keys(card.brief.variables).join('、') }}</div>
            </div>
          </div>
        </div>

        <!-- ⑥ 拉片表单（草稿：过程产物） -->
        <div v-if="formLoading" class="empty">读取拉片草稿…</div>
        <div v-else-if="form && form.available && (!card || showDraft)" class="n7-form">
          <div class="nf-toolbar">
            <span class="nf-title">
              拉片草稿（{{ form.rows.length }} 镜）
              <span class="muted" style="font-weight: 400">
                端点 {{ form.endpoint_model || '—' }} · 耗时 {{ form.elapsed_s ?? '—' }}s
              </span>
            </span>
            <span class="spacer"></span>
            <span v-if="saveMsg" class="nf-ok">{{ saveMsg }}</span>
            <span v-if="saveError" class="n7-err">⚠️ {{ saveError }}</span>
            <button class="btn sm" :disabled="saving" data-n7-save
                    title="写回 draft CSV 与 sidecar（不改动正式卡，需再「提升为正式卡」）"
                    @click="saveDraft">
              {{ saving ? '保存中…' : '保存修订' }}
            </button>
          </div>

          <div v-for="row in form.rows" :key="row.shot_id" class="nf-shot"
               :class="{ must: row['待核验'] === '关键' || row['待核验'] === '失败' }">
            <div class="nf-left">
              <img :src="row.frame_url" :alt="`${row.shot_id} 帧图`" loading="lazy" />
              <div class="nf-meta">
                <b>{{ row.shot_id }}</b> · {{ row.timecode }} · {{ row.duration_s }}s
              </div>
              <div class="nf-tier">
                待核验
                <select v-model="row['待核验']" @change="dirty = true">
                  <option v-for="t in TIER_OPTIONS" :key="t" :value="t">{{ t }}</option>
                </select>
              </div>
            </div>
            <div class="nf-right">
              <label class="nf-field wide">
                <span>画面</span>
                <textarea v-model="row['画面']" rows="2" @input="dirty = true"></textarea>
              </label>
              <label class="nf-field wide">
                <span>内容/动作</span>
                <textarea v-model="row['内容/动作']" rows="1" @input="dirty = true"></textarea>
              </label>
              <label class="nf-field wide">
                <span>台词/字幕</span>
                <textarea v-model="row['台词/字幕']" rows="1" @input="dirty = true"></textarea>
              </label>
              <div class="nf-grid">
                <label class="nf-field">
                  <span>景别</span>
                  <input v-model="row['景别']" list="n7-shotsize" @input="dirty = true" />
                </label>
                <label class="nf-field">
                  <span>叙事功能</span>
                  <input v-model="row['叙事功能']" list="n7-narrative" @input="dirty = true" />
                </label>
                <label class="nf-field">
                  <span>情绪功能</span>
                  <input v-model="row['情绪功能']" list="n7-emotional" @input="dirty = true" />
                </label>
                <label class="nf-field">
                  <span>变量槽（sidecar）</span>
                  <input v-model="row.variable_slot" @input="dirty = true" />
                </label>
                <label class="nf-field">
                  <span>复用类型</span>
                  <select v-model="row.reuse_type" @change="dirty = true">
                    <option value="">—</option>
                    <option v-for="o in REUSE_OPTIONS" :key="o" :value="o">{{ o }}</option>
                  </select>
                </label>
                <label class="nf-field">
                  <span>原创风险</span>
                  <select v-model="row.original_risk" @change="dirty = true">
                    <option value="">—</option>
                    <option v-for="o in RISK_OPTIONS" :key="o" :value="o">{{ o }}</option>
                  </select>
                </label>
              </div>
              <div v-if="row['需人工确认']" class="nf-evidence" :title="row['证据来源']">
                需人工确认：{{ row['需人工确认'] }}
              </div>
            </div>
          </div>

          <datalist id="n7-shotsize">
            <option v-for="v in SHOT_SIZE_VOCAB" :key="v" :value="v" />
          </datalist>
          <datalist id="n7-narrative">
            <option v-for="v in NARRATIVE_VOCAB" :key="v" :value="v" />
          </datalist>
          <datalist id="n7-emotional">
            <option v-for="v in EMOTIONAL_VOCAB" :key="v" :value="v" />
          </datalist>
        </div>

        <!-- ⑥ 交付物下载 -->
        <div class="n7-files">
          <template v-for="(f, key) in files" :key="key">
            <a v-if="f.exists" class="btn sm" :class="{ ghost: key !== 'card' && key !== 'brief' }"
               :href="f.url" download :title="f.desc">
              {{ f.label }}
            </a>
          </template>
          <span v-if="data.brief_shots != null" class="muted" style="font-size: 11px">
            brief 已含 {{ data.brief_shots }} 个镜头（N8 二创的直接输入）
          </span>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.n7-status { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.n7-state {
  font-size: 11.5px; padding: 2px 10px; border-radius: 9px; font-weight: 700;
  background: var(--gray-bg); color: var(--gray);
}
.n7-state.ok { background: var(--green-bg); color: var(--green); }
.n7-state.wait { background: var(--amber-bg); color: var(--amber); }
.n7-state.bad { background: var(--red-bg, rgba(200, 40, 40, 0.08)); color: var(--red); }
.n7-state.idle { background: var(--gray-bg); color: var(--gray); }
.n7-desc {
  font-size: 12.5px; line-height: 1.8; color: var(--text);
  background: var(--bg); border: 1px solid var(--line);
  border-radius: 8px; padding: 8px 10px; margin-bottom: 8px;
}
.n7-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.n7-err { color: var(--red); font-size: 12px; }
.n7-failed {
  font-size: 12px; line-height: 1.7; color: var(--red);
  background: var(--red-bg, rgba(200, 40, 40, 0.06)); border: 1px solid var(--red);
  border-radius: 8px; padding: 7px 10px; margin-bottom: 8px;
}
/* R53：草稿已补齐（就绪）→ 提示转绿，不再是失败态 */
.n7-failed.ok {
  color: var(--green); border-color: var(--green);
  background: var(--green-bg, rgba(40, 160, 80, 0.07));
}
.n7-stats { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
.ns-item { font-size: 12px; color: var(--text); }
.ns-item b { color: var(--blue); }
.ns-item b.bad { color: var(--red); }
.n7-form { margin-top: 6px; }
/* 正式卡 + brief 摘要（交付物主体） */
.n7-card { margin-top: 8px; }
.nc-head {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  font-size: 12.5px; font-weight: 700; color: var(--purple, #7c5cbf); margin-bottom: 6px;
}
.nc-head .spacer { flex: 1; }
.nc-table-wrap { overflow: auto; max-height: 320px; border: 1px solid var(--line); border-radius: 8px; }
.nc-table { border-collapse: collapse; width: 100%; font-size: 11.5px; }
.nc-table th, .nc-table td {
  border-bottom: 1px solid var(--line); border-right: 1px solid var(--line);
  padding: 4px 7px; text-align: left; vertical-align: top; white-space: nowrap;
  max-width: 260px; overflow: hidden; text-overflow: ellipsis;
}
.nc-table th { position: sticky; top: 0; background: var(--bg); font-weight: 700; color: var(--text); }
.nc-brief { margin-top: 10px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); }
.nc-brief-head { font-size: 12.5px; font-weight: 700; color: var(--blue); margin-bottom: 6px; }
.nc-brief-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px 12px; font-size: 12px; }
.nc-brief-grid div { display: flex; gap: 6px; align-items: baseline; min-width: 0; }
.nc-brief-grid span { color: var(--muted); font-size: 11px; flex: none; }
.nc-brief-grid b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nc-brief-text { margin-top: 6px; font-size: 12px; line-height: 1.7; }
.nc-brief-text span { color: var(--muted); font-size: 11px; margin-right: 6px; }
@media (max-width: 720px) {
  .nc-brief-grid { grid-template-columns: repeat(2, 1fr); }
}
.nf-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.nf-title { font-size: 12.5px; font-weight: 700; color: var(--blue); }
.nf-toolbar .spacer { flex: 1; }
.nf-ok { font-size: 12px; color: var(--green); }
.nf-shot {
  display: flex; gap: 10px; padding: 8px; margin-bottom: 8px;
  border: 1px solid var(--line); border-radius: 10px; background: var(--card);
}
.nf-shot.must { border-color: var(--amber); background: var(--amber-bg); }
.nf-left { flex: none; width: 148px; }
.nf-left img { width: 148px; height: 88px; object-fit: cover; border-radius: 6px; display: block; }
.nf-meta { font-size: 11px; color: var(--muted); margin: 4px 0; }
.nf-tier { font-size: 11.5px; color: var(--text); display: flex; align-items: center; gap: 4px; }
.nf-tier select { font-size: 11.5px; }
.nf-right { flex: 1; min-width: 0; }
.nf-field { display: flex; flex-direction: column; gap: 2px; margin-bottom: 6px; }
.nf-field span { font-size: 10.5px; color: var(--muted); }
.nf-field textarea, .nf-field input, .nf-field select {
  font-size: 12px; padding: 4px 6px; border: 1px solid var(--line);
  border-radius: 6px; background: var(--bg); color: var(--text);
  font-family: inherit; resize: vertical;
}
.nf-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px 10px; }
.nf-evidence {
  font-size: 11px; color: var(--amber); background: var(--bg);
  border: 1px dashed var(--amber); border-radius: 6px; padding: 4px 6px;
}
.n7-files { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.n7-compact { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.empty { padding: 20px; text-align: center; color: var(--muted); font-size: 12.5px; }
@media (max-width: 720px) {
  .nf-shot { flex-direction: column; }
  .nf-left { width: 100%; }
  .nf-left img { width: 100%; height: auto; }
  .nf-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
