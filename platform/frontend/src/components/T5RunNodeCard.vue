<script setup>
/**
 * T5RunNodeCard —— R 链节点卡（T5「视频复刻」工作流的节点状态展示）。
 *
 * 视觉与交互**与 T1 采集轨完全一致**（复用 RunNodeCard 的板式与语义色），
 * 但数据源是 R 链的 `GET /api/runs/{id}/remake/status`（而非采集轨的 /api/runs）。
 *
 * 口径（v3 §9 P1.5 / 架构纪律）：
 *   - **前端不做本地判定**：节点状态、原因码、闸门、进度全部来自后端 `_node_view`；
 *   - 业务步骤名为主展示位，技术编号（R0/R1…）降为次要位；
 *   - 状态用语义色标签（与 RunNodeCard 同一套映射）；
 *   - 闸门 kind（human/machine）显式标注——**L0 是机器闸门，不占 M6 决策预算**；
 *   - 点击节点 → 进入节点详情（由父组件决定弹层或滚动定位）。
 */
import { computed } from 'vue'
import { fmtT } from '../utils/format'

const props = defineProps({
  /** R 链节点（后端 `_node_view` 的真实形状） */
  node: { type: Object, required: true },
  /** 节点定义里的闸门 kind 映射（gate -> 'human'|'machine'），来自后端 pipeline 定义 */
  gateKinds: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['open'])

/**
 * 状态 → Element Plus 标签类型（与 RunNodeCard 同一套，保证两条轨道视觉一致）。
 * R 链节点状态集合与采集轨相同（PENDING/RUNNING/BLOCKED/AWAIT_HUMAN/DONE/FAILED…）。
 */
const statusType = computed(() => {
  const map = {
    DONE: 'success',
    RUNNING: 'primary',
    BLOCKED: 'warning',
    AWAIT_HUMAN: 'danger',
    FAILED: 'danger',
    PENDING: 'info',
    COOLDOWN: 'warning',
  }
  return map[props.node.status] || 'info'
})

/** 闸门标注：human / machine（L0 是机器闸门，不占 M6 决策预算）。 */
const gateBadges = computed(() => {
  const gs = props.node.gates || []
  return gs.map((g) => ({
    gate: g,
    kind: props.gateKinds[g] || 'human',
  }))
})

/** 进度摘要（后端 progress 里的 done/total/unit，若提供）。 */
const progress = computed(() => {
  const p = props.node.progress || {}
  if (p.done == null) return null
  return `${p.done}/${p.total ?? '?'} ${p.unit || ''}`
})

/** 节点状态的中文名（后端给的是状态枚举，前端只做展示映射——与采集轨同口径）。 */
const STATUS_TEXT = {
  PENDING: '待启动',
  RUNNING: '执行中',
  BLOCKED: '已阻断',
  AWAIT_HUMAN: '待人工',
  FAILED: '失败',
  DONE: '已完成',
  COOLDOWN: '冷却中',
}
const statusText = computed(() => STATUS_TEXT[props.node.status] || props.node.status || '—')

/**
 * **待处理摘要**（后端 `review_summary`）——
 * 「点开这个节点能看到什么」要一眼看见；内容全部由后端算，前端只拼文案。
 *
 * ⚠️ 口径：`review.need_review` / `slots.need_review` 是**逐项低置信提示**
 * （不是「还没人处理」）；后端 `pending` 已按「闸门未批准 / 硬阻断」判定。
 */
const pendingBadge = computed(() => {
  const rs = props.node.review_summary || null
  if (!rs || !rs.pending) return ''
  const parts = []
  if (rs.at_gate && rs.gate) parts.push(`待 ${rs.gate} 决策`)
  if (rs.blocked) parts.push('已阻断')
  if (rs.units?.infeasible) parts.push(`无解 ${rs.units.infeasible} 单元`)
  return parts.join(' · ')
})

/**
 * **下一步**（后端 `next_action.next_hint` + `next_node`）——
 * 后端判定「下一个该谁做、为什么」，这里只做文案拼接（前端不判定业务）。
 */
const nextText = computed(() => {
  const na = props.node.next_action || null
  if (!na) return ''
  if (na.action === 'done') return na.next_hint || '已是最后一个节点'
  if (na.action === 'start_next_node') {
    // 节点号 + 出口说明（标题在页面上另有呈现，这里不重复）
    return `${na.next_node || ''} · ${na.next_hint || ''}`.trim()
  }
  if (na.action === 'start_this_node') {
    // 本节点该做什么 + 它后面是谁（一句说清出口）
    const after = na.after_node ? ` → 之后 ${na.after_node}` : ''
    return `${na.next_hint || ''}${after}`
  }
  return na.next_hint || ''
})
</script>

<template>
  <div
    class="node"
    :class="{ blocked: node.status === 'BLOCKED' }"
    :data-r-node="node.node_key"
    @click.stop="emit('open', node)"
  >
    <div class="nrow">
      <span class="bizname">{{ node.title }}</span>
      <span class="stage">{{ node.stage }}</span>
      <el-tag class="st" :class="'st-' + node.status" :type="statusType" size="small" effect="light">
        {{ statusText }}
      </el-tag>
    </div>
    <div class="nrow" style="margin-top: 4px">
      <span class="tech">{{ node.node_key }}</span>
      <span v-if="node.adapter" class="adapter" :title="node.adapter">
        ⚙ {{ node.adapter }}
      </span>
    </div>
    <div v-if="gateBadges.length" class="gates">
      <span
        v-for="g in gateBadges"
        :key="g.gate"
        class="gate"
        :class="g.kind"
        :title="g.kind === 'machine' ? '机器闸门（不占人工决策预算）' : '人工闸门'"
      >
        {{ g.gate }} · {{ g.kind === 'machine' ? '机器' : '人工' }}
      </span>
    </div>
    <!-- **待处理标识**（2026-11-27）：点开这个节点能看到什么，要一眼看见。
         内容全部来自后端 `review_summary`（前端不判定）。 -->
    <div v-if="pendingBadge" class="pending" data-r-node-pending>
      <span class="pending__tag">待处理</span>
      <span class="pending__text">{{ pendingBadge }}</span>
    </div>
    <div v-if="progress" class="summary">{{ progress }}</div>
    <div v-if="node.reason_code" class="reason" :title="node.reason_text || ''">
      {{ node.reason_code }}
    </div>
    <div v-if="node.hint" class="summary" :title="node.hint">{{ node.hint }}</div>
    <!-- **下一步**（2026-11-27）：后端 `next_action` 给的出口，后端判定、前端只呈现。
         「提交 N1 后不知道该干嘛」→ 节点卡上直接写明下一站在哪。 -->
    <div v-if="nextText" class="next" data-r-node-next>
      <span class="next__tag">下一步</span>
      <span class="next__text">{{ nextText }}</span>
    </div>
    <div class="muted" style="margin-top: 4px; font-size: 11px">
      {{ fmtT(node.started_at) }} → {{ fmtT(node.finished_at) }}
    </div>
  </div>
</template>

<style scoped>
/* 与 RunNodeCard 同一套板式（保证两条轨道视觉一致） */
.node {
  min-width: 186px;
  max-width: 250px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--bg);
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}
.node:hover { border-color: var(--purple); background: var(--purple-bg); }
.node.blocked { border-color: var(--amber); background: var(--amber-bg); }
.nrow { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.bizname { font-weight: 700; font-size: 12px; }
.stage {
  font-size: 10px;
  padding: 0 6px;
  border-radius: 8px;
  background: var(--purple-bg);
  color: var(--purple);
  font-weight: 600;
}
.st.el-tag { border: none; font-size: 12px; font-weight: 600; }
.tech { font-size: 10px; color: var(--muted); font-family: Consolas, monospace; }
.adapter {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 1px 8px;
  border-radius: 9px;
  font-size: 10.5px;
  background: var(--gray-bg);
  color: var(--gray);
  border: 1px dashed #c9c7c0;
  cursor: help;
  max-width: 100%;
}
.gates { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 5px; }
.gate {
  font-size: 10px;
  padding: 0 6px;
  border-radius: 8px;
  border: 1px solid var(--line);
  background: var(--gray-bg);
  color: var(--gray);
  font-weight: 600;
}
.gate.machine { border-style: dashed; color: var(--blue); border-color: var(--blue); background: var(--blue-bg); }
.summary {
  font-size: 11px;
  color: var(--muted);
  margin-top: 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.reason {
  font-size: 11px;
  color: var(--amber);
  margin-top: 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* 待处理标识（后端 review_summary；前端只呈现） */
.pending {
  display: flex; gap: 5px; align-items: baseline;
  margin-top: 5px; font-size: 11px; color: var(--amber);
}
.pending__tag {
  font-size: 9.5px; font-weight: 700; padding: 0 5px; border-radius: 7px;
  background: var(--amber-bg); border: 1px solid var(--amber); color: var(--amber);
  flex: 0 0 auto;
}
.pending__text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 下一步（后端 next_action；前端只呈现） */
.next {
  display: flex; gap: 5px; align-items: baseline;
  margin-top: 5px; font-size: 11px; color: var(--green);
}
.next__tag {
  font-size: 9.5px; font-weight: 700; padding: 0 5px; border-radius: 7px;
  background: var(--green-bg); border: 1px solid var(--green); color: var(--green);
  flex: 0 0 auto;
}
.next__text {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
@media (max-width: 560px) {
  .node { min-width: 0; max-width: none; width: 100%; }
}
</style>
