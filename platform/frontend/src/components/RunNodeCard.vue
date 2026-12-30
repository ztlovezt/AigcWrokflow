<script setup>
/**
 * Run 节点卡（时间线上的一个节点）。
 *
 * 呈现口径（方案 §3.1）：
 *   - 业务步骤名为主展示位，技术编号（N0/N3…）降为次要位；
 *   - 阶段归属标签保留；状态用语义色标签；
 *   - 适配器职责一句话说明「这个节点由谁干活」；
 *   - 原因码与进度摘要来自后端，前端不自行推导。
 */
import { computed } from 'vue'
import { fmtT } from '../utils/format'

const props = defineProps({
  node: { type: Object, required: true },
  labels: { type: Object, default: () => ({ nodes: {} }) },
  /** N5 交付物摘要（来自 RunSerializer.n5）——只用于 N5 节点卡的入口徽标 */
  n5: { type: Object, default: null },
  /** N6 深挖摘要（来自 RunSerializer.n6）——只用于 N6 节点卡的入口徽标 */
  n6: { type: Object, default: null },
  /** N7 拉片摘要（来自 RunSerializer.n7）——只用于 N7 节点卡的入口徽标 */
  n7: { type: Object, default: null },
})
const emit = defineEmits(['open', 'open-n5', 'open-n6', 'open-n7'])

/** 业务视角标签：优先用后端 biz，其次用 /api/node-labels 的兜底映射。 */
const biz = computed(() => {
  const b = props.node.biz || {}
  const fb = (props.labels && props.labels.nodes && props.labels.nodes[props.node.node_key]) || {}
  return {
    name: b.name || fb.name || props.node.node_key,
    stage: b.stage || fb.stage || '—',
    desc: b.desc || fb.desc || '',
    step: b.step || fb.step || '',
    technical_id: b.technical_id || props.node.node_key,
    summary: b.summary || fb.summary || '',
    adapter: b.adapter || null,
  }
})

const progress = computed(() => {
  const p = props.node.progress || {}
  if (p.done == null) return null
  return `${p.done}/${p.total ?? '?'} ${p.unit || ''}`
})

/**
 * 状态 → Element Plus 标签类型。
 * 语义色由 tokens.css 覆盖到工作台既有色板（蓝=进行中 / 绿=完成 / 琥珀=阻塞 / 红=失败）。
 */
const statusType = computed(() => {
  const map = {
    DONE: 'success',
    RUNNING: 'primary',
    BLOCKED: 'warning',
    AWAIT_HUMAN: 'danger',
    COOLDOWN: 'warning',
    QUARANTINED: 'danger',
    FAILED: 'danger',
    PENDING: 'info',
    GATE_REVIEW: 'info',
  }
  return map[props.node.status] || 'info'
})
</script>

<template>
  <div
    class="node"
    :class="{ blocked: node.status === 'BLOCKED' }"
    :data-task="node.id"
    @click.stop="emit('open', node.id)"
  >
    <div class="nrow">
      <span class="bizname">{{ biz.name }}</span>
      <span class="stage">{{ biz.stage }}</span>
      <el-tag class="st" :class="'st-' + node.status" :type="statusType" size="small" effect="light">
        {{ node.status }}
      </el-tag>
    </div>
    <div class="nrow" style="margin-top: 4px">
      <span class="tech">{{ biz.technical_id }}</span>
      <span class="muted">{{ String(biz.desc).slice(0, 22) }}</span>
    </div>
    <div v-if="biz.adapter && biz.adapter.name" class="adapter"
      :title="`${biz.adapter.role || ''}：${biz.adapter.desc || ''}`">
      ⚙ {{ biz.adapter.name }}<span class="arole">{{ biz.adapter.role || '' }}</span>
    </div>
    <div v-if="progress" class="summary">{{ progress }}</div>
    <div v-if="node.reason_code" class="reason" :title="node.reason_text || ''">
      {{ node.reason_code }}
    </div>
    <div class="summary" :title="biz.summary">{{ biz.summary }}</div>
    <!-- N5 节点专属入口：脚本侧三份交付物已落盘时才出现（只读回看） -->
    <button
      v-if="node.node_key === 'N5' && n5 && n5.available"
      class="n5-badge"
      :data-n5-node="node.id"
      title="查看 N5 派生指标与候选清单交付物（只读，不推进节点）"
      @click.stop="emit('open-n5')"
    >
      📊 N5 交付物 {{ n5.files }} 份 · 候选 {{ n5.candidate_count }} 条
    </button>
    <!-- N6 节点专属入口：已选片或已有深挖产物时出现（阶段 2，只读回看） -->
    <button
      v-if="node.node_key === 'N6' && n6 && (n6.selected || n6.available)"
      class="n6-badge"
      :data-n6-node="node.id"
      :title="
        n6.available
          ? `深挖产物：${n6.frames} 帧 / ${n6.duration_sec}s`
          : '已选为深挖素材，产物待产出'
      "
      @click.stop="emit('open-n6')"
    >
      🎬 N6 {{ n6.available ? `已产出 ${n6.frames} 帧 / ${n6.duration_sec}s` : '已选片·待深挖' }}
    </button>
    <!-- N7 节点专属入口：已选片（可拉片）或已有拉片产物时出现（阶段 3） -->
    <button
      v-if="node.node_key === 'N7' && n7 && n7.selected"
      class="n7-badge"
      :data-n7-node="node.id"
      :title="
        n7.available
          ? '拉片产物：正式卡 + brief 已产出'
          : n7.status === '草稿待人审'
            ? `拉片草稿待人审（必查 ${n7.must_check} 行）`
            : '已选片，可发起拉片'
      "
      @click.stop="emit('open-n7')"
    >
      📋 N7 {{
        n7.available
          ? '已产出 正式卡+brief'
          : n7.status === '草稿待人审'
            ? `草稿待人审·必查 ${n7.must_check} 行`
            : '可拉片'
      }}
    </button>
    <div class="muted" style="margin-top: 4px; font-size: 11px">
      {{ fmtT(node.started_at) }} → {{ fmtT(node.finished_at) }}
    </div>
  </div>
</template>

<style scoped>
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
.node:hover { border-color: var(--blue); background: var(--blue-bg); }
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
/* el-tag 覆写为工作台状态标签外观（保留 .st 语义类） */
.st.el-tag { border: none; font-size: 12px; font-weight: 600; }
.tech { font-size: 10px; color: var(--muted); font-family: Consolas, monospace; }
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
.adapter {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-top: 5px;
  padding: 1px 8px;
  border-radius: 9px;
  font-size: 10.5px;
  background: var(--gray-bg);
  color: var(--gray);
  border: 1px dashed #c9c7c0;
  cursor: help;
  max-width: 100%;
}
.arole { color: var(--blue); font-weight: 600; margin-left: 2px; }
/* N5 节点卡上的交付物入口徽标（与节点详情点击分离，避免误开节点弹层） */
.n5-badge {
  display: block; width: 100%; margin-top: 6px; padding: 2px 6px;
  border: 1px solid var(--amber); border-radius: 8px;
  background: var(--amber-bg); color: var(--amber);
  font-size: 10.5px; font-family: inherit; font-weight: 600;
  text-align: left; cursor: pointer; line-height: 1.6;
}
.n5-badge:hover { background: var(--amber); color: #fff; }
/* N7 节点卡上的拉片入口徽标（紫色系，区别于 N5 琥珀 / N6 绿） */
.n7-badge {
  margin-top: 6px;
  font-size: 11px;
  padding: 2px 9px;
  border-radius: 10px;
  border: 1px solid var(--purple, #7c5cbf);
  background: transparent;
  color: var(--purple, #7c5cbf);
  cursor: pointer;
  font-weight: 600;
}
.n7-badge:hover { background: var(--purple, #7c5cbf); color: #fff; }
/* N6 节点卡上的深挖入口徽标（与 N5 同款样式，绿色系区分「深挖产物」） */
.n6-badge {
  display: block; width: 100%; margin-top: 6px; padding: 2px 6px;
  border: 1px solid var(--green); border-radius: 8px;
  background: var(--green-bg); color: var(--green);
  font-size: 10.5px; font-family: inherit; font-weight: 600;
  text-align: left; cursor: pointer; line-height: 1.6;
}
.n6-badge:hover { background: var(--green); color: #fff; }

@media (max-width: 560px) {
  .node { min-width: 0; max-width: none; width: 100%; }
}
</style>
