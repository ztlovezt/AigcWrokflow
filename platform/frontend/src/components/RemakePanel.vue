<script setup>
/**
 * RemakePanel —— R 链「拆解报告 + 复核表单」。
 *
 * 复用 `N7Panel.vue` 的逐镜复核形态（镜号 / 证据 / 判断 / 待核验分布），
 * **不引入新交互范式**（v3 §9 P1.5 F3：复用面 > 70%）。
 *
 * 口径纪律：
 *   - **前端不做本地判定**：阻断原因、是否可批准、单元是否可行，全部由后端给
 *     原因码，本组件只呈现（v3 §9 P1.5 验收关注点「前端不替后端做判定」）；
 *   - 复核表单提交的是**人工批准记录**（`/api/decisions`，gate=N1），
 *     绑定的是被批准对象的哈希（`gate_target_hash`）——批准不改写被批准对象；
 *   - 「抽帧清单」由人填（每行 `t=秒 sha256=...`）：缺 sha256 的批准会被后端
 *     判为「形式批准」（不计入有效决策），前端**不替人补**。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
  /** 紧凑模式：只给状态条 */
  compact: { type: Boolean, default: false },
  /** 是否渲染「流水线头 + 节点链」。
   *
   * 默认 true（独立使用时的完整形态）。
   * 当宿主页面**已经有**一条页级节点时间线时（如 CreativeProductionPage 的
   * T5RunNodeCard 时间线），传 false——否则同一份 remake/status 的节点数据
   * 会被两套组件**各渲染一遍**（2026-11-26 用户实拍：上、下各出现一条
   * R0–R8 状态栏）。「同一事实一份呈现」是页面的硬纪律。
   */
  showPipeline: { type: Boolean, default: true },
  /** 本面板负责的闸门（默认 N1：拆解复核） */
  gate: { type: String, default: 'N1' },
})
const emit = defineEmits(['updated', 'decided'])

const data = ref(null)
const loading = ref(false)
const failed = ref(false)
const saving = ref(false)
const msg = ref('')
const err = ref('')
const errCode = ref('')
let timer = null

/* ---------------- 复核表单（人工侧输入） ----------------
 *
 * **默认值一律不给**（2026-11-26 用户反馈修复）：
 * 此前 `verdict` 预设为 'approve'、`diffNotes` 留空却在界面上像「已填」。
 * 复核结论与「看过哪些镜、有没有出入」是**人工事实**——
 * 预填等于替人签字（v3 §10「不许 Agent 替人签 N1–N6」）。
 * 结论必须由人选；「看过的镜号」与「抽帧清单」必须由人填（缺 sha256 会被判形式批准）。
 */
const verdict = ref('')
const shotsViewed = ref([])
const framesText = ref('')
const diffNotes = ref('')

const VERDICTS = [
  { value: 'approve', label: '通过' },
  { value: 'partial', label: '部分通过' },
  { value: 'reject', label: '驳回' },
]

async function load() {
  if (props.runId == null) return
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/remake/status`, `remakeStatus:${props.runId}`)
  loading.value = false
  if (!d) {
    failed.value = true
    return
  }
  data.value = d
}

function stopPolling() {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}
function syncPolling() {
  stopPolling()
  if (!data.value) return
  timer = setInterval(load, 5000)
}

watch(() => props.runId, load, { immediate: true })
onMounted(syncPolling)
onBeforeUnmount(stopPolling)

/* ---------------- 派生数据（只做呈现，不做判定） ---------------- */
/* 注：「N7 brief → 创作槽位」的转换逻辑已移至 `RemakeBriefMapping.vue`
   （挂到 R4 节点 —— 它服务的是 R4 定稿，不是 N1 复核）。 */

const shotsViewedList = computed(() =>
  String(shotsViewed.value || '')
    .split(/[,，\s]+/)
    .map((s) => Number(s))
    .filter((n) => !Number.isNaN(n)))

const nodes = computed(() => data.value?.nodes || [])
const pipeline = computed(() => data.value?.pipeline || null)
const budget = computed(() => pipeline.value?.decision_budget || null)

/** 本面板负责的闸门所在节点（取它的复核包与目标哈希）。 */
const gateNode = computed(() => {
  for (const n of nodes.value) {
    if ((n.gates || []).includes(props.gate)) return n
  }
  return null
})
/** 该闸门所在的节点 key（用于提示「先启动哪个节点」）。 */
const gateNodeKey = computed(() => gateNode.value?.node_key || '（未知节点）')
const reviewPacket = computed(() => gateNode.value?.review_packet || [])
const targetHash = computed(() => gateNode.value?.gate_target_hash || '')
const needReviewShots = computed(() => reviewPacket.value.filter((s) => s.needs_review))

/** 节点状态的中文名（后端给的是状态枚举，前端只做展示映射）。 */
const NODE_STATUS = {
  PENDING: '待启动',
  RUNNING: '执行中',
  BLOCKED: '已阻断',
  AWAIT_HUMAN: '待人工',
  COOLDOWN: '熔断冷却',
  QUARANTINED: '月度停采',
  FAILED: '失败',
  DONE: '已完成',
}
const nodeStatusText = (s) => NODE_STATUS[s] || s || '—'

/** 提交人工批准（绑定对象哈希；后端判形式批准与否）。 */
async function submit() {
  if (!targetHash.value) {
    errCode.value = 'no_target'
    err.value = '该闸门还没有绑定对象（缺少 gate_target_hash）'
    return
  }
  // **结论必须由人选**（2026-11-26）：不预填「通过」，也不默认替人选一个。
  if (!verdict.value) {
    errCode.value = 'verdict_required'
    err.value = '请先选择复核结论（通过 / 部分通过 / 驳回）'
    return
  }
  saving.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const frames = framesText.value
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .map((line) => {
      const m = line.match(/t=([0-9.]+)\s+sha256=([0-9a-fA-F]{8,})/)
      return m ? { t: Number(m[1]), sha256: m[2] } : { raw: line }
    })
  const r = await post('/decisions', {
    gate: props.gate,
    target_type: props.gate === 'N1' ? 'breakdown' : 'plan',
    target_hash: targetHash.value,
    verdict: verdict.value,
    reason: diffNotes.value || (verdict.value === 'approve' ? '人工复核通过' : '人工复核未通过'),
    operator: '本人',
    review_evidence: {
      frames_sampled: frames,
      shots_viewed: shotsViewedList.value,
      duration_s: reviewPacket.value.reduce((a, s) => a + (s.duration || 0), 0),
      diff_notes: diffNotes.value,
    },
  })
  saving.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '提交失败（后端不可达）'
    return
  }
  msg.value = `已记录 ${props.gate} 批准（${r.verdict}）`
  // **下一步**（2026-11-27）：后端已在提交时推进节点状态并给出出口，
  // 这里直接呈现——「提交完不知道该干嘛」是本次修的核心。
  const na = r.next_action || {}
  if (na.next_hint) {
    msg.value += `；下一步：${na.next_node || ''} ${na.next_hint}`
  } else if (r.node_key && r.node_status) {
    msg.value += `；${r.node_key} → ${r.node_status}`
  }
  emit('decided', r)
  await load()
}
</script>

<template>
  <div class="rp">
    <!-- 紧凑态：状态条 -->
    <template v-if="props.compact">
      <div v-if="loading" class="muted" style="font-size: 12px">读取 R 链状态…</div>
      <div v-else-if="failed" class="muted" style="font-size: 12px">R 链状态取不到（后端不可达）</div>
      <div v-else class="rp-compact">
        <span class="st" :class="data?.run?.status">{{ data?.run?.status || '—' }}</span>
        <span class="muted" style="font-size: 11.5px">
          {{ nodes.filter((n) => n.status === 'DONE').length }}/{{ nodes.length }} 节点 ·
          {{ budget?.count ?? 0 }}/{{ budget?.max ?? 6 }} 人工闸门
        </span>
      </div>
    </template>

    <!-- 完整态 -->
    <template v-else>
      <div v-if="loading && !data" class="empty">读取 R 链状态…</div>
      <div v-else-if="failed" class="empty">取不到 R 链状态（后端不可达）</div>
      <template v-else-if="data">
        <!-- ① 流水线头 + ② 六阶段节点链：
             **仅当宿主没有时间线时渲染**（show-pipeline）。
             CreativeProductionPage 已在页级渲染 T5RunNodeCard 时间线，
             这里若再渲染就是「同一状态两条栏」（重复且容易读成两条链）。 -->
        <template v-if="props.showPipeline">
        <div class="rp-head">
          <span class="rp-title">{{ pipeline?.title || 'R 链' }}</span>
          <span class="muted" style="font-size: 11.5px">
            {{ pipeline?.key }} v{{ pipeline?.version }} ·
            定义哈希 {{ (pipeline?.definition_sha256 || '').slice(0, 12) }}
          </span>
          <span class="spacer"></span>
          <span class="muted" style="font-size: 11.5px" data-rp-budget>
            人工闸门 {{ budget?.count ?? 0 }}/{{ budget?.max ?? 6 }} ·
            机器闸门 {{ (budget?.machine_gates || []).join('、') || '无' }}
          </span>
        </div>

        <!-- ② 六阶段节点链 -->
        <div class="rp-chain" data-rp-chain>
          <div v-for="n in nodes" :key="n.node_key" class="rp-node"
               :class="{ done: n.status === 'DONE', wait: n.status === 'AWAIT_HUMAN',
                        bad: n.status === 'BLOCKED' || n.status === 'FAILED' }">
            <div class="rn-top">
              <b>{{ n.node_key }}</b>
              <span class="rn-stage">{{ n.stage }}</span>
              <span class="spacer"></span>
              <span class="st" :class="n.status">{{ nodeStatusText(n.status) }}</span>
            </div>
            <div class="rn-title">{{ n.title }}</div>
            <div v-if="n.gates && n.gates.length" class="rn-gates">
              闸门：{{ n.gates.join('、') }}
            </div>
            <div v-if="n.reason_code" class="rn-reason" data-rp-reason>
              {{ n.reason_code }}：{{ n.reason_text }}
            </div>
            <div v-else-if="n.hint" class="rn-hint">{{ n.hint }}</div>
          </div>
        </div>
        </template>

        <!-- ③ 拆解报告（逐镜复核包） -->
        <div class="rp-report" data-rp-report>
          <div class="rr-head">
            拆解复核包（{{ reviewPacket.length }} 镜 · 需人工确认 {{ needReviewShots.length }} 镜）
            <span class="muted" style="font-weight: 400">
              版式是一等公民：判「画面里有什么」必须看原片单帧
            </span>
          </div>
          <div v-if="!reviewPacket.length" class="muted" style="font-size: 12px">
            尚未产出拆解复核包（先启动 R1 拆解节点）
          </div>
          <div v-else class="rr-table-wrap">
            <table class="rr-table">
              <thead>
                <tr><th>镜</th><th>时间</th><th>时长</th><th>版式</th><th>标签</th><th>置信度</th><th>描述</th></tr>
              </thead>
              <tbody>
                <tr v-for="s in reviewPacket" :key="s.index"
                    :class="{ need: s.needs_review }"
                    :data-review-shot="s.index">
                  <td>#{{ s.index }}</td>
                  <td>{{ s.start }}–{{ s.end }}</td>
                  <td>{{ s.duration }}s</td>
                  <td>{{ s.layout || '—' }}</td>
                  <td>{{ s.label || '—' }}</td>
                  <td>{{ s.confidence ?? '—' }}</td>
                  <td class="desc" :title="s.description">{{ s.description || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- ④ 复核表单（复用 N7Panel 的逐镜判断形态） -->
        <div class="rp-form" data-rp-form>
          <div class="rf-toolbar">
            <b>{{ gate }} 人工复核</b>
            <span class="muted" style="font-weight: 400">
              批准绑定对象哈希 {{ targetHash ? targetHash.slice(0, 12) : '（未就绪）' }}
            </span>
            <span class="spacer"></span>
            <span v-if="msg" class="rf-ok">{{ msg }}</span>
            <span v-if="err" class="rf-err" data-rp-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</span>
          </div>

          <!--
            **闸门未就绪时：表单禁用 + 明确指引**（2026-11-26 用户反馈修复）。

            此前表单在节点还没跑时就是「可填可交」的样子（结论/看过的镜号/差异记录/
            抽帧清单都给了默认值），用户填完一点提交就撞上
            `no_target · 该闸门还没有绑定对象（缺少 gate_target_hash）`——
            报错说的是后端真相，但**界面在骗人**：它让人以为「填了就能交」。

            现在：**没有 gate_target_hash 就不给可填的表单**，而是告诉他
            「先启动哪个节点」。表单本身的默认值也全部去掉——默认的
            「结论=通过 / 看过的镜号=空 / 差异记录=没有出入」不是事实，
            让它看起来像已完成复核就是伪造留痕。
          -->
          <div v-if="!targetHash" class="rf-notready" data-rp-not-ready>
            <b>{{ gate }} 闸门未就绪</b>
            <span>
              该闸门绑定的是{{ gate === 'N1' ? '拆解复核包' : '当前方案'}}，
              要先启动 <b>{{ gateNodeKey }}</b> 节点产出被审对象，才会生成可批准的哈希。
            </span>
            <span class="muted" style="font-size: 11px">
              提示：{{ gateNode?.reason_code ? `${gateNode.reason_code}：${gateNode.reason_text || ''}` : (gateNode?.hint || '在下方「启动节点」里点对应节点即可') }}
            </span>
          </div>

          <template v-else>
            <div class="rf-row">
              <label class="rf-field">
                <span>结论</span>
                <select v-model="verdict" data-rp-verdict>
                  <option value="" disabled>请选择…</option>
                  <option v-for="v in VERDICTS" :key="v.value" :value="v.value">{{ v.label }}</option>
                </select>
              </label>
              <label class="rf-field wide">
                <span>看过的镜号（逗号分隔）</span>
                <input v-model="shotsViewed" data-rp-shots placeholder="1,2,3" />
              </label>
              <label class="rf-field wide">
                <span>差异记录</span>
                <input v-model="diffNotes" data-rp-notes placeholder="看了什么、有什么出入" />
              </label>
            </div>

            <label class="rf-field wide">
              <span>抽帧清单（每行 <code>t=秒 sha256=...</code>；缺 sha256 会被判为形式批准）</span>
              <textarea v-model="framesText" rows="3" data-rp-frames
                        placeholder="t=0.30 sha256=ab12cd34ef56"></textarea>
            </label>

            <div class="rf-actions">
              <button class="btn primary sm" data-rp-submit :disabled="saving" @click="submit">
                {{ saving ? '提交中…' : `提交${gate}复核` }}
              </button>
            </div>
          </template>
        </div>

        <!--
          **「N7 brief → 创作槽位」已移出本面板**（2026-11-27 归属修正）：
          它的产物写进的是 **R4 定稿**构造的 ExecutionPlan
          （`remake_views._build_plan`，属 `_body_R4`），原创风险闸也在 R4 生效
          （高风险 brief 未改写 → plan 冻结 409）。
          挂在 N1 复核面板里属于「位置与归属不匹配」→ 已改挂到 R4 节点
          （`RemakeBriefMapping.vue`，见 `CreativeProductionPage.vue`）。
        -->
      </template>
    </template>
  </div>
</template>

<style scoped>
.rp-brief {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--line);
}
.rp-brief-err {
  margin-left: 10px;
  font-size: 12px;
  color: var(--amber, #e8bd76);
}
.rp { display: flex; flex-direction: column; gap: 12px; }
.rp-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.rp-title { font-weight: 700; font-size: 14px; }
.spacer { flex: 1; }
.rp-chain {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(178px, 1fr));
  gap: 8px;
}
.rp-node {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 10px;
  background: var(--bg);
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.rp-node.done { border-color: var(--green); background: var(--green-bg); }
.rp-node.wait { border-color: var(--pink); background: var(--pink-bg); }
.rp-node.bad { border-color: var(--amber); background: var(--amber-bg); }
.rn-top { display: flex; align-items: center; gap: 6px; }
.rn-stage { font-size: 11px; color: var(--muted); }
.rn-title { font-size: 12px; font-weight: 600; }
.rn-gates { font-size: 11px; color: var(--muted); }
.rn-reason { font-size: 11px; color: var(--red); }
.rn-hint { font-size: 11px; color: var(--muted); }
.rp-report { border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; background: var(--card); }
.rr-head { font-size: 12px; font-weight: 700; margin-bottom: 6px; display: flex; gap: 8px; flex-wrap: wrap; }
.rr-table-wrap { overflow-x: auto; }
.rr-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.rr-table th, .rr-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.rr-table th { color: var(--muted); font-weight: 600; }
.rr-table td.desc { max-width: 340px; }
.rr-table tr.need { background: var(--amber-bg); }
.rp-form { border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; background: var(--bg); }
.rf-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
/* 闸门未就绪：不给可填的表单，改为明确指引（2026-11-26） */
.rf-notready {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 9px 11px;
  border: 1px dashed var(--amber);
  border-radius: 7px;
  background: var(--amber-bg);
  font-size: 12px;
  color: var(--text);
}
.rf-notready b { color: var(--amber); }
.rf-notready span { line-height: 1.6; }
.rf-ok { font-size: 12px; color: var(--green); }
.rf-err { font-size: 12px; color: var(--red); }
.rf-row { display: flex; gap: 10px; flex-wrap: wrap; }
.rf-field { display: flex; flex-direction: column; gap: 3px; flex: 1; min-width: 140px; }
.rf-field.wide { min-width: 220px; }
.rf-field span { font-size: 11px; color: var(--muted); }
.rf-field input, .rf-field select, .rf-field textarea {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
}
.rf-actions { margin-top: 8px; }
</style>
