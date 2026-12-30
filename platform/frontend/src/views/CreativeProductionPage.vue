<script setup>
/**
 * CreativeProductionPage —— 新「创作生产」工作区（v3 §9 P1：独立工作区）。
 *
 * 纪律：
 *   - **独立入口**：本工作区与「采集任务」并列而不嵌入——T5 复刻卡**不进**
 *     TaskCardGrid（采集语境），避免把两条轨道混成一条；
 *   - **前端不做本地判定**：能否发起、能否冻结、有没有资产，全部由后端给原因码，
 *     本页只呈现原因码与出口；
 *   - 复用面 > 70%：复核表单复用 N7Panel 形态（RemakePanel）、时间轴/单元表
 *     复用 N6Panel 的事实表（UnitConfirm）、服务三态复用浏览器卡的表达。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get, post } from '../api/client'
import { useWorkbenchStore } from '../stores/workbench'
import T5TaskCard from '../components/T5TaskCard.vue'
import RemakeNodeDialog from '../components/RemakeNodeDialog.vue'
import T5RunNodeCard from '../components/T5RunNodeCard.vue'
// 2026-11-29：画布入口（CanvasPanel）与原创风险改写证据（RiskEvidencePanel）
// 已随「执行方案」一起搬进 **R4 节点的展开弹层**（RemakePlanPanel）——
// 页面底部不再常驻铺开，点击 R4 卡片才展开。

/** 工作台 store：R 链 Run 的**列表状态**与「Run 列表」模块同源（5s 轮询）。
 *
 * 纪律（用户要求 + v3 P1.5）：节点状态页与「Run 列表」模块的**执行状态必须一致**。
 * 做法：本页的节点状态从 `remake/status` 端点读（**同一份后端事实**），
 * Run 列表的 R 链 Run 行由 workbenchStore 的 `/api/runs` 轮询提供——
 * 两者读的是**同一张表**（Run / NodeTask），因此状态天然一致；
 * 本页再**主动触发**一次 store.renderRuns()，让「刚发起的 Run」立即出现在列表里，
 * 不必等 5 秒轮询。
 */
const store = useWorkbenchStore()

/** 当前 R 链 Run（一次只盯一条；要换 Run 就重发 T5）。 */
const runId = ref(null)
const status = ref(null)
/** 方案 A：拆解进度（后端事实：阶段名 + 已用时）；前端只呈现，不估算剩余。 */
const decompose = ref(null)
const plan = ref(null)
const assets = ref([])
const busy = ref(false)
const msg = ref('')
const err = ref('')
const errCode = ref('')
let timer = null

function stopPolling() {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}
function syncPolling() {
  stopPolling()
  if (runId.value == null) return
  timer = setInterval(refresh, 5000)
}

async function refresh() {
  if (runId.value == null) return
  const d = await get(`/runs/${runId.value}/remake/status`, `remakeStatus:${runId.value}`)
  if (d) {
    status.value = d
    assets.value = d.assets || []
  }
  const dp = await get(`/runs/${runId.value}/remake/decompose/status`,
                       `decomposeStatus:${runId.value}`)
  decompose.value = dp && !dp.__error ? dp : null
  const p = await get(`/runs/${runId.value}/remake/plan`, `remakePlan:${runId.value}`)
  plan.value = p && p.available ? p : null
}

onMounted(refresh)
onBeforeUnmount(stopPolling)

/* ---------------- 事件 ---------------- */
/** T5 发起成功 → 记住 Run 并进入工作流；**同步刷新 Run 列表**（同一份后端事实）。 */
function onStarted(payload) {
  runId.value = payload.run.id
  msg.value = `已建 R 链 Run#${payload.run.id}（${payload.run.pipeline_key}）`
  err.value = ''
  errCode.value = ''
  refresh()
  syncPolling()
  // 让「Run 列表」模块立即看到这条新 Run（不必等 5s 轮询）——
  // 节点状态页与列表读的是同一张 Run/NodeTask 表，状态天然一致。
  store.renderRuns()
  store.highlightRun(runId.value)
}

/** 启动某个节点（后端守卫链判定，前端不预判）。 */
async function startNode(nodeKey) {
  if (runId.value == null) return
  busy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${runId.value}/remake/nodes/${nodeKey}/start`, {})
  busy.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '启动失败（后端不可达）'
    await refresh()
    return
  }
  msg.value = `${nodeKey} 已启动（${r.hint || r.node?.status || ''}）`
  await refresh()
}

/** 人工批准（N1 / N2 …）——由 RemakePanel / UnitConfirm 抛出。 */
async function onConfirm(payload) {
  if (runId.value == null) return
  busy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post('/decisions', {
    gate: payload.gate,
    target_type: payload.gate === 'N1' ? 'breakdown' : 'plan',
    target_hash: payload.target_hash,
    verdict: payload.verdict,
    reason: payload.reason,
    operator: '本人',
    review_evidence: payload.review_evidence,  })
  busy.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '提交失败（后端不可达）'
    return
  }
  msg.value = `已记录 ${payload.gate} 批准（${r.verdict}）`
  await refresh()
}

/** 改写证据提交成功 → 刷新（R4 已重置，需重跑 + 重批 N3）。 */
async function onRiskApplied(r) {
  msg.value = (r && r.next_action) || '改写证据已写回 brief'
  await refresh()
  store.renderRuns()
}

/* ---------------- 派生 ---------------- */
/** 方案 A 编排进度：阶段名与已用时都来自后端（decompose/status + remake/status）。
 *  不提供「预计剩余」——材料没有算法，前端不编造；也不提供取消按钮（Step 0 裁定）。 */
const orchestration = computed(() => status.value?.orchestration || null)
const decomposeProgress = computed(() => {
  const o = orchestration.value
  const d = decompose.value
  if (!o || !o.active) return null
  const stage = (d && d.stage) || o.stage || ''
  const elapsed = d && d.elapsed_sec
  const elapsedText = typeof elapsed === 'number'
    ? `${Math.floor(elapsed / 60)} 分 ${elapsed % 60} 秒`
    : ''
  return {
    state: o.state,
    stage,
    elapsedText,
    reasonCode: o.reason_code || (d && d.reason_code) || '',
    reasonText: o.reason_text || (d && d.reason_text) || '',
  }
})
const nodes = computed(() => status.value?.nodes || [])
const r2 = computed(() => nodes.value.find((n) => n.node_key === 'R2') || null)
const r3 = computed(() => nodes.value.find((n) => n.node_key === 'R3') || null)
const planInfo = computed(() => status.value?.plan || null)
const gates = computed(() => status.value?.gates || [])

/** 流水线信息（与 RemakePanel 的 rp-head **同源**——同一端点 `remake/status`
 *  的 pipeline 字段；页面只在这一处呈现，不再让 RemakePanel 重复渲染）。 */
const pipeline = computed(() => status.value?.pipeline || null)
const budget = computed(() => pipeline.value?.decision_budget || null)
const pipelineTitle = computed(() => {
  const p = pipeline.value
  if (!p) return ''
  return `${p.title || 'R 链'} · ${p.key} v${p.version} · 定义哈希 ${(p.definition_sha256 || '').slice(0, 12)}`
})

/** 闸门 kind 映射（gate -> 'human'|'machine'），来自后端 pipeline 定义——
 *  **L0 是机器闸门，不占 M6 决策预算**，前端只呈现不推断。 */
const gateKinds = computed(() => {
  const out = {}
  for (const g of gates.value) {
    if (g && g.gate) out[g.gate] = g.kind || 'human'
  }
  return out
})

/**
 * **点节点卡 → 打开该节点的弹层**（2026-11-27 用户实拍反馈）。
 *
 * 此前是「滚动定位到对应操作区」——但那些表单**常驻铺在整页上**，
 * 点卡片时用户看到的是「整页都铺着」，而且**已提交的 N1 表单持续露出**。
 * 现在改为：内容只在**弹层**里呈现，提交成功后弹层自动关闭；
 * 若该节点**仍有待处理事项**（后端 `review_summary.pending`），
 * 再次点该卡片可**重新弹出**继续处理。
 */
const focusedNodeKey = ref('')
const nodeDialogVisible = ref(false)
const activeNode = ref(null)

function onNodeOpen(node) {
  focusedNodeKey.value = node.node_key
  activeNode.value = node
  nodeDialogVisible.value = true
}

function closeNodeDialog() {
  nodeDialogVisible.value = false
  activeNode.value = null
}

/** Run 列表里的 R 链 Run（与「Run 列表」模块同源，供本页快速切换）。 */
const remakeRuns = computed(() =>
  (store.runs || []).filter((r) => r.pipeline_key),
)

/** 当前 R 链 Run 的展示编号（**后端给的统一口径**：复刻·作品名#id）——
 *  不在前端拼字符串（两条轨道各拼各的会漂移，用户正是为此反馈）。 */
const currentRunLabel = computed(() => {
  const r = (store.runs || []).find((x) => x.id === runId.value)
  if (r && r.display_name) return r.display_name
  return runId.value ? `复刻#${runId.value}` : ''
})

/** brief 覆盖报告（由 T5TaskCard 抛出——卡片里放不下长报告，落到「来源详情」区）。 */
const briefView = ref(null)
function onBriefView(v) {
  briefView.value = v
}

/**
 * **下一步指引**（2026-11-27）：后端 `nodes[].next_action` 已经算好了
 * 「该谁做、为什么、下一步是什么」——这里只挑出**当前该动的那一个**来呈现。
 *
 * 挑选口径（前端只做呈现，不做判定）：
 *   ① 有节点处于 AWAIT_HUMAN → 提示「等这个节点的人工决策」；
 *   ② 否则取第一个 PENDING 节点 → 提示「启动它」；
 *   ③ 否则取第一个 DONE 节点的 next_action（它指向下一个）。
 */
const nextHint = computed(() => {
  const list = nodes.value || []
  if (!list.length) return null
  const waiting = list.find((n) => n.status === 'AWAIT_HUMAN')
  if (waiting) {
    const na = waiting.next_action || {}
    return {
      next_node: waiting.node_key,
      next_title: waiting.title || '',
      next_hint: na.next_hint || '待人工闸门决策',
    }
  }
  const pending = list.find((n) => n.status === 'PENDING')
  if (pending) {
    const na = pending.next_action || {}
    return {
      next_node: pending.node_key,
      next_title: pending.title || '',
      next_hint: na.next_hint || '启动该节点继续',
    }
  }
  const done = list.find((n) => n.status === 'DONE')
  if (done && done.next_action && done.next_action.action === 'start_next_node') {
    return {
      next_node: done.next_action.next_node,
      next_title: done.next_action.next_title || '',
      next_hint: done.next_action.next_hint || '',
    }
  }
  return null
})

/** 下一步指引区里的**标题**（避免与 hint 重复显示同一句话）。 */
const nextTitleText = computed(() => {
  const list = nodes.value || []
  const byKey = (k) => list.find((n) => n.node_key === k)
  if (!nextHint.value) return ''
  const n = byKey(nextHint.value.next_node)
  return n ? (n.title || '') : (nextHint.value.next_title || '')
})

/** N1 提交完成：后端已同步推进节点状态 → 刷新并把「下一步」说清楚。 */
async function onN1Decided(r) {
  const na = (r && r.next_action) || {}
  if (r && r.advanced) {
    msg.value = `已记录 N1 复核（${r.verdict}）· ${r.node_key} → ${nodeStatusText(r.node_status)}`
  } else if (r && r.already_applied) {
    // **重复提交**：节点早已推进 → 仍要说清「现在该干嘛」，不能只报「已记录」
    msg.value = `N1 复核（${r.verdict}）已记录（${r.node_key} 已是${nodeStatusText(r.node_status)}）`
  } else {
    msg.value = `已记录 ${(r && r.verdict) || ''} 复核`
  }
  if (na.next_hint) {
    msg.value += `；下一步：${na.next_node || ''} ${na.next_hint}`
  }
  err.value = ''
  errCode.value = ''
  await refresh()
}

/** 下一步那个节点是否还有待处理事项（后端 `review_summary.pending` 判定）。 */
const nextNodePending = computed(() => {
  const k = nextHint.value?.next_node
  if (!k) return false
  const n = (nodes.value || []).find((x) => x.node_key === k)
  return !!(n && (n.review_summary || {}).pending)
})

/** 按节点号打开弹层（「下一步」横条上的快捷入口）。 */
function openNodeByKey(key) {
  const n = (nodes.value || []).find((x) => x.node_key === key)
  if (n) onNodeOpen(n)
}

/**
 * **R5 样片不满意 → 退回 R4 重编**（2026-11-29）。
 *
 * 后端已把 R4/R5 置回 PENDING；这里做两件事：
 *   ① 刷新节点状态（让弹层里看到的是**退回之后**的事实）；
 *   ② 把弹层切到 R4 —— 创作者下一步就是改提示词与工作流。
 * 复用既有的 `openNodeByKey`（按 node_key 在节点列表里找节点对象）。
 */
async function onReworkR4(payload) {
  const to = (payload && payload.rework_to) || 'R4'
  msg.value = '已退回 R4，可重新编辑提示词与工作流'
  err.value = ''
  errCode.value = ''
  await refresh()
  closeNodeDialog()
  openNodeByKey(to)
}

/** 节点状态 → 中文（与 T5RunNodeCard 同一套映射，避免两处口径漂移）。 */
const NODE_STATUS_TEXT = {
  PENDING: '待启动', RUNNING: '执行中', BLOCKED: '已阻断',
  AWAIT_HUMAN: '待人工', FAILED: '失败', DONE: '已完成',
  COOLDOWN: '冷却中', QUARANTINED: '月度停采',
}
function nodeStatusText(s) {
  return NODE_STATUS_TEXT[s] || s || '—'
}
</script>

<template>
  <div class="cp" data-creative-production>
    <!-- ① 上排：T5 发起入口 + 当前 R 链 Run —— **两栏并列**，与 T1 采集卡的网格版式一致 -->
    <div class="cp-top">
      <!-- T5 入口（独立于采集任务卡）——**与 T1 采集卡同一网格容器**，
           卡片视觉（边框/圆角/内距/卡头层级/CTA 形态）完全一致，
           唯一差别是轨道徽标（紫系「再生产轨道 R」）——T5 不是采集任务。 -->
      <div class="tasks t5-tasks" data-t5-grid>
        <T5TaskCard @started="onStarted" @brief-view="onBriefView" />
      </div>

      <!-- 当前 R 链 Run -->
      <div class="cp-block cp-run-block" data-cp-run>
        <div class="cp-head">
          <b>当前 R 链 Run</b>
          <span v-if="runId" class="muted" style="font-size: 12px" data-cp-run-label>{{ currentRunLabel }}</span>
          <span v-else class="muted" style="font-size: 12px">尚未发起</span>
          <span class="spacer"></span>
          <!-- R 链 Run 快速切换（与「Run 列表」模块同源，同一份后端事实） -->
          <select
            v-if="remakeRuns.length"
            class="run-switch"
            data-cp-run-switch
            :value="runId"
            @change="(e) => { runId = Number(e.target.value); refresh(); syncPolling() }"
          >
            <option v-for="r in remakeRuns" :key="r.id" :value="r.id">
              {{ r.display_name || `复刻#${r.id}` }} · {{ r.status }}
            </option>
          </select>
          <button class="btn sm ghost" data-cp-refresh @click="refresh">刷新</button>
        </div>

        <div v-if="msg" class="cp-msg">{{ msg }}</div>
        <div v-if="err" class="cp-err" data-cp-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</div>

        <!-- 方案 A：自动编排进度（只呈现后端事实：阶段名 + 已用时） -->
        <div v-if="decomposeProgress" class="cp-orchestrate" data-cp-decompose-progress>
          <span class="cp-stage" data-cp-decompose-stage>{{ decomposeProgress.stage }}</span>
          <span v-if="decomposeProgress.elapsedText" class="muted"
                data-cp-decompose-elapsed>已用时 {{ decomposeProgress.elapsedText }}</span>
          <span class="muted" data-cp-orchestrate-state>{{ decomposeProgress.state }}</span>
          <span v-if="decomposeProgress.reasonCode" class="cp-err"
                data-cp-orchestrate-reason>{{ decomposeProgress.reasonCode }} · {{ decomposeProgress.reasonText }}</span>
        </div>

        <div v-if="!runId" class="muted" style="font-size: 12px">
          尚未发起复刻 —— 在左侧卡片选好来源后点「发起视频复刻」，这里会显示该 Run 的
          工作流节点状态（R0 准备 → R1 拆解 → … → R8 成片）。
        </div>

        <!-- 来源详情：卡片里只放摘要，长内容在这里呈现（与 T1「卡片摘要 + 详情区」同结构） -->
        <div v-if="briefView && briefView.available" class="briefview" data-t5-brief-view>
          <div class="bv-head">
            <b>brief 覆盖报告</b>
            <span class="muted" style="font-size: 11px">
              覆盖率 {{ briefView.coverage }} · 有损 {{ briefView.lossy ? '是' : '否' }} ·
              缺 {{ briefView.missing_count }} 项
            </span>
          </div>
          <ul class="bv-list">
            <li v-for="m in (briefView.missing || []).slice(0, 6)" :key="m.field">
              {{ m.title }}（{{ m.status }}）— {{ m.how_to_get || m.why }}
            </li>
          </ul>
          <div
            v-if="briefView.original_risk && briefView.original_risk.blocking"
            class="risk"
            data-t5-risk
          >
            ⚠️ 原创风险闸 <b>BLOCKED</b>：等级 {{ briefView.original_risk.level }}，
            {{ briefView.original_risk.shot_stats?.shots_requiring_rewrite }} 镜需改写但缺证据
            → 方案冻结会被拒（先补 originality_guard / rewritten_shot_ids / swaps）
          </div>
        </div>

        <template v-if="runId">
          <!-- 工作流节点状态时间线（与 T1 采集轨同一视觉：RunNodeCard 板式 + 语义色）
               **全页唯一一条节点状态链**——RemakePanel 的自带节点链已由
               :show-pipeline="false" 关闭（2026-11-26 用户实拍：上、下各出现一条
               R0–R8 状态栏，同一数据被渲染两遍）。 -->
          <div class="cp-pipeline-head" data-cp-pipeline-head>
            <span class="muted" style="font-size: 11.5px">
              {{ pipelineTitle }}
            </span>
            <span class="spacer"></span>
            <span class="muted" style="font-size: 11.5px" data-cp-budget>
              人工闸门 {{ budget?.count ?? 0 }}/{{ budget?.max ?? 6 }} ·
              机器闸门 {{ (budget?.machine_gates || []).join('、') || '无' }}
            </span>
          </div>
          <div class="cp-nodes" data-cp-nodes>
          <T5RunNodeCard
            v-for="n in nodes"
            :key="n.node_key"
            :node="n"
            :gate-kinds="gateKinds"
            @open="onNodeOpen"
          />
        </div>

        <!-- 节点启动（守卫链在服务端；前端不预判能不能启动） -->
        <div class="cp-node-actions" data-cp-node-actions>
          <span class="muted" style="font-size: 11px">启动节点：</span>
          <button
            v-for="n in nodes"
            :key="n.node_key"
            class="btn sm"
            :class="{ primary: n.status === 'PENDING' }"
            :data-start="n.node_key"
            :disabled="busy || n.status === 'DONE'"
            @click="startNode(n.node_key)"
          >
            {{ n.node_key }}
          </button>
        </div>

        <!-- **下一步指引**（2026-11-27 修复「提交 N1 后不知道该干嘛」）：
             内容全部来自后端 `remake/status` 的 `nodes[].next_action`
             （后端判定、前端只呈现）。显示当前该动的那个节点。 -->
        <div v-if="nextHint" class="cp-next" data-cp-next-hint>
          <span class="cp-next__tag">下一步</span>
          <b v-if="nextHint.next_node" data-cp-next-node>{{ nextHint.next_node }}</b>
          <span class="cp-next__title" data-cp-next-title>{{ nextTitleText }}</span>
          <span class="cp-next__hint" data-cp-next-text>{{ nextHint.next_hint }}</span>
          <span class="spacer"></span>
          <!-- 该节点有待处理事项 → 直接打开它的弹层（不必先找节点卡） -->
          <button
            v-if="nextNodePending"
            class="btn sm"
            data-cp-next-open
            @click="openNodeByKey(nextHint.next_node)"
          >
            打开 {{ nextHint.next_node }} 复核
          </button>
          <button
            v-if="nextHint.next_node && nextHint.next_node !== 'R1'"
            class="btn sm primary"
            data-cp-next-start
            :disabled="busy"
            @click="startNode(nextHint.next_node)"
          >
            启动 {{ nextHint.next_node }}
          </button>
        </div>

        <!--
          **R 链的表单一律不再常驻铺在页面上**（2026-11-27 用户实拍反馈）：
          · 拆解复核包 + N1 表单 → **点 R1 卡片弹层**（`RemakeNodeDialog`）
          · content_map 槽位 + 单元 → **点 R2 卡片弹层**
          · 创作语义映射（N7 brief）→ **点 R4 卡片弹层**
          · 本地样片（样片预览 + 退回 R4 重编）→ **点 R5 卡片弹层**
          理由：① 点节点卡期望「看这个节点」，不是「整页铺着」；
          ② **已提交的 N1 表单不该在页面上持续露出**（v3 §10「界面在骗人」类）；
          ③ 页面只留「节点卡网格 + 下一步横条」，与 T1「RUN 列表」版式一致。
        -->

        <!-- 闸门批准一览 -->
        <div class="cp-gates" data-cp-gates>
          <span v-for="g in gates" :key="g.gate" class="cp-gate"
                :class="{ ok: g.approved, machine: g.kind === 'machine' }">
            {{ g.gate }} · {{ g.kind === 'machine' ? '机器闸门' : '人工闸门' }} ·
            {{ g.approved ? '已批准' : '待批准' }}
          </span>
        </div>
      </template>
    </div><!-- /.cp-block -->

    <!-- **R 链节点弹层**（点节点卡触发；提交成功自动关闭） -->
    <RemakeNodeDialog
      :visible="nodeDialogVisible"
      :node="activeNode"
      :run-id="runId"
      :gates="gates"
      :disabled="busy"
      @close="closeNodeDialog"
      @decided="onN1Decided"
      @confirm="onConfirm"
      @updated="refresh"
      @rework="onReworkR4"
    />
    </div><!-- /.cp-top -->
    <!--
      **2026-11-29**：原页面底部的四个常驻区块
      「执行方案（冻结三闸）」「画布入口」「原创风险改写证据」「资产登记」
      已按节点归属搬进**流程视图的对应节点卡片内**
      （R3 → 资产登记；R4 → 执行方案 + 画布入口 + 原创风险改写证据），
      内容与交互一字未改，只是不再与节点脱节地满页铺开、也不再渲染两遍。
    -->
  </div>
</template>

<style scoped>
.cp { display: flex; flex-direction: column; gap: 14px; }
/* 上排两栏：T5 发起卡（**宽度与 T1 采集卡一致**——T1 网格实测 267px/张）
   + 当前 R 链 Run（剩余宽度，节点时间线要放得下）。
   同一套节奏：12px 间距，与 T1 的 .tasks 网格对齐。 */
.cp-top {
  display: grid;
  grid-template-columns: 267px 1fr;
  gap: 12px;
  align-items: start;
}
@media (max-width: 900px) {
  .cp-top { grid-template-columns: 1fr; }
}
/* T5 网格容器：**与 TaskCardGrid 的 .tasks 同一套网格**——
   auto-fit + minmax(232px, 1fr) + 12px 间距，卡片版式因此与 T1 采集卡一致。
   `align-items: stretch` 让卡片在网格里等高 → CTA 的 margin-top:auto 真正贴底。 */
.t5-tasks {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(232px, 1fr));
  gap: 12px;
  align-items: stretch;
  height: 100%;
}
.t5-tasks > * { min-height: 0; }
.cp-run-block { min-width: 0; }
/* 来源详情：brief 覆盖报告（与 T5TaskCard 同一套样式语汇） */
.briefview {
  border: 1px solid var(--line);
  border-radius: 7px;
  padding: 7px 9px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.bv-head { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; font-size: 12px; }
.bv-list { margin: 0; padding-left: 18px; font-size: 11.5px; color: var(--muted); }
.bv-list li { margin: 1px 0; }
.risk {
  font-size: 11.5px;
  color: var(--red);
  background: var(--red-bg);
  border: 1px solid var(--red);
  border-radius: 6px;
  padding: 5px 8px;
}
.cp-block {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 12px 14px;
  background: var(--card);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
/* **卡片内嵌变体**（2026-11-29）：区块搬进节点卡片后不再自带外框
   （卡片本身已经是框），避免双层边框。**内容与间距保持原样。** */
.cp-block--in-node {
  border: none;
  border-radius: 0;
  padding: 0;
  background: transparent;
}
.cp-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.spacer { flex: 1; }
.cp-msg { font-size: 12px; color: var(--green); }
.cp-err { font-size: 12px; color: var(--red); }
.cp-orchestrate {
  display: flex; gap: 10px; align-items: center; flex-wrap: wrap;
  font-size: 12px; padding: 5px 9px; margin-bottom: 7px;
  border: 1px solid var(--line); border-radius: 7px; background: var(--blue-bg);
}
.cp-orchestrate .cp-stage { color: var(--blue); font-weight: 600; }
/* 下一步指引（后端 next_action；前端只呈现） */
.cp-next {
  display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
  font-size: 12px; padding: 6px 10px; margin-bottom: 8px;
  border: 1px solid var(--green); border-radius: 7px; background: var(--green-bg);
}
.cp-next__tag {
  font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px;
  background: var(--green); color: #fff;
}
.cp-next__title { font-weight: 600; }
.cp-next__hint { color: var(--muted); }
.cp-nodes { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 8px; align-items: start; }
.cp-pipeline-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cp-node-actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.run-switch {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 3px 8px;
  font-size: 12px;
  font-family: inherit;
  background: var(--bg);
  color: var(--text);
  max-width: 280px;
}
.cp-gates { display: flex; gap: 6px; flex-wrap: wrap; }
.cp-gate {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--gray-bg);
  color: var(--gray);
}
.cp-gate.ok { background: var(--green-bg); color: var(--green); border-color: var(--green); }
.cp-gate.machine { border-style: dashed; }
.cp-plan-line { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: 12px; }
.cp-plan-line code { font-size: 11px; color: var(--blue); }
.cp-bindings { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.cp-binding code { font-size: 11px; color: var(--muted); }
.cp-unresolved, .cp-reasons { display: flex; flex-direction: column; gap: 3px; }
.cp-unres-item, .cp-reason { font-size: 12px; color: var(--red); }
.cp-asset-form { display: flex; gap: 8px; flex-wrap: wrap; }
.cp-asset-form input, .cp-asset-form select {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
}
.cp-asset-list { display: flex; flex-direction: column; gap: 4px; }
.cp-asset { display: flex; gap: 8px; align-items: center; font-size: 12px; flex-wrap: wrap; }
.cp-asset code { font-size: 11px; color: var(--muted); }
</style>
