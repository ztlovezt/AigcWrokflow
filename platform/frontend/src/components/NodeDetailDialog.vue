<script setup>
/**
 * 节点详情弹层（方案 §3.1 的既有弹层之一）。
 *
 * 内容口径：这一步做什么 / 图 B 对应 / 适配器 / 是否值守 / 起止时间 / 原因码与出路，
 * 以及前置脚本步骤、采集命令计划、处理说明、本节点的产物附件。
 *
 * 呈现约束：
 *   - 不直接注入未清洗 Markdown —— 全部走 Vue 插值（自动转义）；
 *   - 关闭后焦点回到原触发按钮（由父组件记录触发元素实现）。
 */
import { computed, ref, watch } from 'vue'
import { get } from '../api/client'
import { fmtT } from '../utils/format'
import ArtifactPanel from './ArtifactPanel.vue'
import ArtifactRowsPreview from './ArtifactRowsPreview.vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  taskId: { type: [Number, String], default: null },
  labels: { type: Object, default: () => ({ nodes: {} }) },
})
const emit = defineEmits(['close'])

const task = ref(null)
const loading = ref(false)
const failed = ref(false)

/** 产物行级预览（只读） */
const previewArtifact = ref(null)
function openArtifactPreview(a) {
  previewArtifact.value = a
}
function closeArtifactPreview() {
  previewArtifact.value = null
}

const biz = computed(() => {
  const t = task.value || {}
  const b = t.biz || {}
  const fb = (props.labels && props.labels.nodes && props.labels.nodes[t.node_key]) || {}
  return {
    name: b.name || fb.name || t.node_key || '',
    stage: b.stage || fb.stage || '—',
    desc: b.desc || fb.desc || '',
    step: b.step || fb.step || '',
    technical_id: b.technical_id || t.node_key || '',
  }
})

const progress = computed(() => task.value?.progress || {})

watch(
  () => [props.visible, props.taskId],
  async ([vis, id]) => {
    if (!vis || id == null) return
    loading.value = true
    failed.value = false
    task.value = null
    const t = await get(`/tasks/${id}`, 'nodeDetail')
    loading.value = false
    if (!t) {
      failed.value = true
      return
    }
    task.value = t
  },
  { immediate: true },
)
</script>

<template>
  <div v-if="visible" id="modal" class="modal show" @click.self="emit('close')">
    <div class="box" role="dialog" aria-modal="true" aria-label="节点详情">
      <span class="close" id="modal-close" @click="emit('close')">×</span>
      <h3 id="m-title">{{ biz.name || '节点详情' }}</h3>
      <div class="muted" id="m-sub">
        <template v-if="loading">加载中…</template>
        <template v-else-if="task">
          {{ biz.stage }} 阶段 · 技术编号 <code>{{ biz.technical_id }}</code> ·
          状态 <span class="st" :class="'st-' + task.status">{{ task.status }}</span>
        </template>
      </div>
      <div id="m-body">
        <div v-if="loading" class="empty">加载中…</div>
        <div v-else-if="failed" class="empty">取不到节点详情</div>
        <template v-else-if="task">
          <el-descriptions class="detail-dl" :column="1" border size="small">
            <el-descriptions-item label="这一步做什么">{{ biz.desc || '—' }}</el-descriptions-item>
            <el-descriptions-item label="图 B 对应">{{ biz.step || '—' }}</el-descriptions-item>
            <el-descriptions-item label="适配器">{{ task.adapter || '—' }}</el-descriptions-item>
            <el-descriptions-item label="需本人值守">
              {{ task.attended ? '是（人工闸门）' : '否' }}
            </el-descriptions-item>
            <el-descriptions-item label="开始">{{ fmtT(task.started_at) }}</el-descriptions-item>
            <el-descriptions-item label="结束">{{ fmtT(task.finished_at) }}</el-descriptions-item>
            <el-descriptions-item v-if="task.reason_code" label="原因码">
              <b>{{ task.reason_code }}</b>
            </el-descriptions-item>
            <el-descriptions-item v-if="task.reason_code" label="出路">
              {{ task.reason_text || '—' }}
            </el-descriptions-item>
            <el-descriptions-item v-if="task.cooldown_remaining_sec" label="冷却剩余">
              {{ task.cooldown_remaining_sec }} 秒
            </el-descriptions-item>
          </el-descriptions>

          <div v-if="progress.preflight && progress.preflight.length" class="sec">
            <h4>前置脚本步骤（先跑它，再跑采集）</h4>
            <div v-for="(x, i) in progress.preflight" :key="i">
              <b>{{ x.title || '前置检查' }}</b>
              <span class="cmdline">{{ x.cmd }}</span>
              <div class="muted">{{ x.hint || '' }}</div>
            </div>
          </div>

          <div v-if="progress.plan && progress.plan.length" class="sec">
            <h4>采集命令计划（半托管，需你在自己终端执行）</h4>
            <div v-for="(x, i) in progress.plan" :key="i">
              <b>命令 {{ i + 1 }}</b>
              <span class="cmdline">{{ x.cmd }}</span>
              <div class="muted">
                工作目录：{{ x.cwd || '' }}　抖动：{{ x.jitter_after_sec ?? 0 }}s
              </div>
            </div>
            <div class="muted" style="margin-top: 8px">{{ progress.hint || '' }}</div>
          </div>

          <div v-if="progress.hint && !(progress.plan || []).length" class="sec">
            <h4>处理说明</h4>
            <div>{{ progress.hint }}</div>
          </div>

          <div v-if="(task.artifacts || []).length" class="sec">
            <h4>产物附件（{{ task.artifacts.length }}）</h4>
            <ArtifactPanel :artifacts="task.artifacts" @preview="openArtifactPreview" />
          </div>
        </template>
      </div>
    </div>

    <!-- 产物行级预览（只读弹层） -->
    <div v-if="previewArtifact" class="rp-overlay" @click.self="closeArtifactPreview">
      <div class="rp-box" role="dialog" aria-modal="true" aria-label="产物明细预览">
        <div class="rp-head">
          <h4>产物明细 · {{ previewArtifact.type_label || previewArtifact.type }}</h4>
          <span class="rp-name">{{ previewArtifact.filename || previewArtifact.path }}</span>
          <span class="rp-close" @click="closeArtifactPreview">×</span>
        </div>
        <ArtifactRowsPreview :artifact-id="previewArtifact.id" />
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
.sec { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--line); }
.sec h4 { font-size: 13px; margin-bottom: 8px; color: var(--blue); }
.cmdline {
  display: block;
  padding: 7px 10px;
  background: #26241f;
  color: #e8e6e1;
  border-radius: 6px;
  font-size: 12px;
  word-break: break-all;
  margin: 4px 0;
  user-select: all;
}
/* 产物行级预览弹层（只读） */
.rp-overlay {
  position: fixed;
  inset: 0;
  background: rgba(20, 18, 14, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 60;
  padding: 20px;
}
.rp-box {
  background: var(--card);
  border-radius: 12px;
  max-width: 1040px;
  width: 100%;
  max-height: 86vh;
  overflow: auto;
  padding: 16px 18px;
}
.rp-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; }
.rp-head h4 { font-size: 14px; font-weight: 700; }
.rp-name { font-size: 11px; color: var(--muted); word-break: break-all; }
.rp-close { margin-left: auto; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
</style>
