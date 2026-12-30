<!--
  RemakeNodeDialog.vue · 2026-11-27

  **R 链节点的「阅览式」弹层**——交互范式对齐 T1 的 `NodeDetailDialog` 与
  「RUN 列表」版式（用户实拍参考：节点卡网格 + 底部横条 + 右侧动作按钮）。

  ## 为什么改成弹层
  此前 R 链的三个大表单（拆解复核包 / content_map 槽位 / 创作语义映射）
  **常驻铺在页面上**：
  - 用户点 R1 卡片期望「看这个节点」，实际看到的是「整页都铺着」；
  - 已提交过的 N1 表单**仍在页面上持续露出**（v3 §10「界面在骗人」类）。

  ## 现在的交互
  - **点节点卡 → 弹层**（按节点装载对应内容）：
    · R1 → N1 人工复核表单（含拆解复核包）
    · R2 → content_map 槽位 + 单元与帧数（N2 确认）
    · R3 → 资产登记（表格 + 登记确认项）
    · R4 → 创作语义映射 + 执行方案（冻结三闸）+ 画布入口 + 原创风险改写证据
    · R5 → 本地样片（样片预览 + QA 结论 + 退回 R4 重编）
    · 其他节点 → 节点详情（状态 / 原因码 / 出路 / 下一步）
  - **呈现范式统一**：各面板都是「**表格**（事实）+ **确认项**（人工动作）」，
    与 R1 的展开效果一致；
  - **提交成功后弹层自动关闭**；
  - **仍有待处理问题时，再次点节点卡可重新弹出**（后端 `review_summary.pending` 判定）；
  - **已提交且无待办的表单不在页面上持续露出**。

  口径：**前端不做本地判定**——待处理与否由后端 `review_summary` 给。
-->
<script setup>
import { computed } from 'vue'
import RemakePanel from './RemakePanel.vue'
import UnitConfirm from './UnitConfirm.vue'
import RemakeAssetPanel from './RemakeAssetPanel.vue'
import RemakePlanPanel from './RemakePlanPanel.vue'
import RemakeSamplePanel from './RemakeSamplePanel.vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  /** 打开的节点（后端 `_node_view` 的真实形状） */
  node: { type: Object, default: null },
  runId: { type: [Number, String], default: null },
  /** 闸门批准一览（后端 `_gate_status`） */
  gates: { type: Array, default: () => [] },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'decided', 'confirm', 'updated', 'rework'])

const nodeKey = computed(() => props.node?.node_key || '')
const title = computed(() => props.node?.title || nodeKey.value || '节点详情')

/** 这个节点该显示哪块内容（**按节点归属**，不是按「页面上有哪个组件」）。 */
const panelKind = computed(() => {
  switch (nodeKey.value) {
    case 'R1': return 'review'
    case 'R2': return 'units'
    // 2026-11-29：R3 → 资产登记（登记资产就是 R3 的输入）；
    // R4 → 执行方案（冻结三闸）+ 画布入口 + 原创风险改写证据
    // + 创作语义映射——四件事都归 R4，点 R4 卡片才展开。
    // R5 → 本地样片（样片预览 + 退回 R4 重编）——样片是 R5 的产出。
    case 'R3': return 'assets'
    case 'R4': return 'plan'
    case 'R5': return 'samples'
    default: return 'detail'
  }
})

const summary = computed(() => props.node?.review_summary || null)
const nextAction = computed(() => props.node?.next_action || null)

const STATUS_TEXT = {
  PENDING: '待启动', RUNNING: '执行中', BLOCKED: '已阻断',
  AWAIT_HUMAN: '待人工', FAILED: '失败', DONE: '已完成',
  COOLDOWN: '冷却中', QUARANTINATED: '月度停采',
}

/** 本节点的闸门是否已批准（后端 `_gate_status` 给的事实）。 */
const gateApproved = computed(() => {
  const g = (summary.value?.gate) || ''
  if (!g) return null
  const row = (props.gates || []).find((x) => x.gate === g)
  return row ? !!row.approved : null
})

/** 闸门已批准（= 这一步的人工决策已经做过了）。 */
const alreadySubmitted = computed(() => gateApproved.value === true)

/**
 * 「还有低置信项」的说明（**给复刻质量看，不是待办**）。
 * 例：R1 已批准 N1，但复核包里 20 镜置信度低 → 复刻时值得再看一眼。
 */
const lowConfidenceNote = computed(() => {
  const rs = summary.value
  if (!rs) return ''
  const bits = []
  if (rs.review?.need_review) {
    bits.push(`复核包 ${rs.review.total} 镜中有 ${rs.review.need_review} 镜置信度低`)
  }
  if (rs.slots?.need_review) {
    bits.push(`${rs.slots.total} 个槽位中有 ${rs.slots.need_review} 个需人工确认`)
  }
  if (!bits.length) return ''
  return `已记录人工决策；${bits.join('、')}（复刻时值得再看一眼，不阻塞流程）`
})

function close() {
  emit('close')
}
/** 提交成功 → 关闭弹层（父组件刷新后，如仍有待处理可再次点开）。 */
function onDecided(r) {
  emit('decided', r)
  close()
}
</script>

<template>
  <div v-if="visible" class="rnd-modal" @click.self="close">
    <div class="rnd-box" role="dialog" aria-modal="true" :aria-label="title">
      <span class="rnd-close" data-rnd-close @click="close">×</span>

      <h3 class="rnd-title" data-rnd-title>{{ title }}</h3>
      <div class="rnd-sub muted" data-rnd-sub>
        <b>{{ nodeKey }}</b>
        <span class="st" :class="'st-' + (node?.status || '')">{{ STATUS_TEXT[node?.status] || node?.status }}</span>
        <span v-if="summary?.gate">· 闸门 {{ summary.gate }}
          <template v-if="gateApproved === true">（已批准）</template>
          <template v-else-if="gateApproved === false">（待批准）</template>
        </span>
        <span v-if="node?.reason_code" class="rnd-reason">{{ node.reason_code }}：{{ node.reason_text }}</span>
      </div>

      <!--
        **已提交但仍有低置信项** → 如实说明「为什么还能再打开」：
        「需人工确认 N 镜」是**逐项低置信提示**（给复刻质量看），
        不是「还没人处理」。闸门已批准 → 这一项**不阻止**关闭。
      -->
      <div v-if="alreadySubmitted && lowConfidenceNote" class="rnd-note"
           data-rnd-note>
        {{ lowConfidenceNote }}
      </div>

      <!-- 内容区 -->
      <div class="rnd-body">
        <!-- R1：拆解复核包 + N1 人工复核表单 -->
        <template v-if="panelKind === 'review'">
          <div data-rnd-review>
            <RemakePanel :run-id="runId" gate="N1" :show-pipeline="false"
                         @decided="onDecided" />
          </div>
        </template>

        <!-- R2：content_map 槽位 + 单元与帧数（N2） -->
        <template v-else-if="panelKind === 'units'">
          <div data-rnd-units>
            <UnitConfirm
              :units="node?.units || []"
              :content-map="node?.content_map || {}"
              :infeasible-units="node?.infeasible_units || []"
              gate="N2"
              :target-hash="node?.gate_target_hash || ''"
              :disabled="disabled"
              @confirm="(p) => { emit('confirm', p); close() }"
            />
          </div>
        </template>

        <!-- R3：资产登记（表格 + 确认项） -->
        <template v-else-if="panelKind === 'assets'">
          <div data-rnd-assets>
            <RemakeAssetPanel :run-id="runId" :disabled="disabled"
                              @updated="(r) => emit('updated', r)" />
          </div>
        </template>

        <!--
          R4：提示词与工作流定稿 —— 创作语义映射 + 执行方案（冻结三闸）
          + 画布入口 + 原创风险改写证据。
          2026-11-29：这四块原本常驻在页面底部（与节点脱节、渲染两遍），
          现改为**点 R4 卡片才展开**，呈现范式对齐 R1（表格 + 确认项）。
        -->
        <template v-else-if="panelKind === 'plan'">
          <div data-rnd-plan>
            <RemakePlanPanel :run-id="runId" :disabled="disabled"
                             @updated="(r) => emit('updated', r)" />
          </div>
        </template>

        <!--
          R5：本地样片 —— 样片预览（视频 + QA 结论）+「退回 R4 重编」。
          2026-11-29：样片是 R5 的产出，点 R5 卡片才展开（此前样片预览只挂在
          工作台页，R5 节点卡点开看不到自己的产出）。
        -->
        <template v-else-if="panelKind === 'samples'">
          <div data-rnd-samples>
            <RemakeSamplePanel :run-id="runId" :disabled="disabled"
                               @updated="(r) => emit('updated', r)"
                               @rework="(p) => emit('rework', p)" />
          </div>
        </template>

        <!-- 其他节点：节点详情（状态 / 事实 / 下一步） -->
        <template v-else>
          <dl class="rnd-dl">
            <dt>这一步做什么</dt>
            <dd>{{ node?.hint || node?.reason_text || '—' }}</dd>
            <dt>人工闸门</dt>
            <dd>{{ summary?.gate || '无' }}</dd>
            <dt>依赖</dt>
            <dd>{{ (node?.depends_on || []).join('、') || '—' }}</dd>
            <dt>待处理</dt>
            <dd>
              <template v-if="summary?.review?.total">
                复核包 {{ summary.review.total }} 镜（需确认 {{ summary.review.need_review }}）
              </template>
              <template v-if="summary?.slots?.total">
                槽位 {{ summary.slots.total }} 个（需确认 {{ summary.slots.need_review }}）
              </template>
              <template v-if="summary?.units?.infeasible">
                无解单元 {{ summary.units.infeasible }} 个
              </template>
              <template v-if="!summary?.pending">无</template>
            </dd>
            <dt>下一步</dt>
            <dd>{{ nextAction?.next_hint || '—' }}</dd>
          </dl>
          <div v-if="!summary?.pending" class="rnd-clean muted" data-rnd-clean>
            该节点已无待人工处理的事项。
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rnd-modal {
  position: fixed; inset: 0; z-index: 60;
  background: rgba(20, 18, 14, 0.45);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.rnd-box {
  background: var(--card); border-radius: 12px;
  width: 100%; max-width: 1120px; max-height: 90vh; overflow: auto;
  padding: 18px 20px;
}
.rnd-title { font-size: 16px; margin-bottom: 4px; }
.rnd-sub { font-size: 11.5px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.rnd-sub .st {
  font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px;
  background: var(--gray-bg); border: 1px solid var(--line); color: var(--gray);
}
.rnd-sub .st-DONE { background: var(--green-bg); border-color: var(--green); color: var(--green); }
.rnd-sub .st-AWAIT_HUMAN { background: var(--pink-bg); border-color: var(--pink); color: var(--pink); }
.rnd-sub .st-BLOCKED, .rnd-sub .st-FAILED { background: var(--amber-bg); border-color: var(--amber); color: var(--amber); }
.rnd-reason { color: var(--amber); }
.rnd-close { float: right; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
.rnd-body { margin-top: 12px; }
.rnd-dl { display: grid; grid-template-columns: 104px 1fr; gap: 6px 12px; font-size: 13px; }
.rnd-dl dt { color: var(--muted); }
.rnd-dl dd { word-break: break-word; }
.rnd-clean {
  margin-top: 12px; padding: 8px 10px; font-size: 12px;
  border: 1px dashed var(--line); border-radius: 7px;
}
.rnd-note {
  margin-top: 8px; padding: 7px 10px; font-size: 11.5px; line-height: 1.6;
  border: 1px solid var(--line); border-radius: 7px; background: var(--gray-bg);
  color: var(--muted);
}
</style>
