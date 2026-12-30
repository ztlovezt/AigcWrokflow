<script setup>
/**
 * 任务卡网格 —— T1–T4 四张卡（方案 §3.1 TaskCardGrid）。
 *
 * 约束：
 *   - 不新增任务类型，不改状态判定——状态与文案全部来自后端 /api/task-templates；
 *   - 频次余量与后端口径一致（weekly_used / weekly_max / remaining / reset_at）；
 *   - pending 卡按钮禁用并透出 status_detail。
 *
 * Element Plus 承担通用交互容器（标签 / 进度条 / 警示），主题变量已对齐工作台语义色。
 */
import { computed } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'

const emit = defineEmits(['trigger'])
const store = useWorkbenchStore()

/**
 * 只渲染**采集轨道**的任务卡。
 *
 * 为什么过滤：`/api/task-templates` 是**任务卡目录**（T1–T5 都在里面），
 * 但本网格是「采集任务」语境——T5 属于**再生产轨道 R**，出现在这里就等于
 * 把两条轨道混成一条（红线）。T5 的入口在「创作生产」工作区。
 *
 * 判据用后端给的 `lane` 字段（T5 = "R"）；T1–T4 没有该字段 → 一律保留，
 * **它们的卡片内容一个字节都没改**。
 */
const collectTasks = computed(() =>
  (store.tasks || []).filter((t) => (t && t.lane) !== 'R'),
)

function quotaOf(t) {
  const q = t.quota || {}
  const used = q.weekly_used ?? 0
  const max = q.weekly_max ?? 3
  const rem = q.remaining ?? max - used
  const pct = max ? Math.round((used / max) * 100) : 0
  const cls = rem <= 0 ? 'out' : rem <= 1 ? 'low' : ''
  return { q, used, max, rem, pct, cls }
}

/** 余量进度条状态色：绿 / 琥珀（余 1 次）/ 红（已用尽）——对齐工作台语义色。 */
function quotaStatus(rem) {
  if (rem <= 0) return 'exception'
  if (rem <= 1) return 'warning'
  return 'success'
}
</script>

<template>
  <div class="tasks" id="tasks">
    <div v-if="!collectTasks.length" class="empty">暂无任务卡</div>
    <div
      v-for="t in collectTasks"
      :key="t.key"
      class="tcard"
      :class="t.status !== 'ready' ? 'pending' : 'ready'"
    >
      <div class="thead">
        <span class="tkey">{{ t.key }}</span>
        <span class="tname">{{ t.name }}</span>
        <span style="margin-left: auto">
          <el-tag
            class="pill"
            :class="t.status !== 'ready' ? 'pending' : ''"
            :type="t.status === 'ready' ? 'success' : 'info'"
            size="small"
            effect="light"
          >
            {{ t.status_text }}
          </el-tag>
        </span>
      </div>
      <div class="tdesc">{{ t.desc }}</div>
      <div class="quota">
        <span class="qnums">本周 {{ quotaOf(t).used }}/{{ quotaOf(t).max }}</span>
        <span class="qbar" :class="quotaOf(t).cls">
          <el-progress
            :percentage="quotaOf(t).pct"
            :status="quotaStatus(quotaOf(t).rem)"
            :stroke-width="7"
            :show-text="false"
          />
        </span>
        <span class="qnums">剩 {{ quotaOf(t).rem }}</span>
      </div>
      <div class="qreset">
        平台 {{ quotaOf(t).q.platform || t.platform }} · {{ t.stage || '' }} ·
        重置 {{ (quotaOf(t).q.reset_at || '').slice(0, 10) }}
      </div>

      <!-- pending：按钮禁用 + 真实状态文案（T2/T4「业务已实测·接入中」） -->
      <el-alert
        v-if="t.status !== 'ready'"
        class="tbtn disabled alert"
        type="warning"
        :closable="false"
        show-icon
        :title="t.status_text || '暂不可用'"
      />
      <div v-else class="tbtn" :data-trigger="t.key" :title="`确认后触发 ${t.key} 业务工作流`"
        @click="emit('trigger', t.key)">
        ▶ 发起{{ t.name }}
      </div>
      <div v-if="t.status !== 'ready' && t.status_detail" class="qreset warn"
        :title="t.status_detail">
        ⚠️ {{ t.status_detail }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.tasks {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(232px, 1fr));
  gap: 12px;
}
.tcard {
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 13px 14px;
  background: var(--bg);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tcard.ready { border-color: #bcd8ef; background: var(--blue-bg); }
.tcard.pending { opacity: 0.92; }
.thead { display: flex; align-items: center; gap: 8px; }
.tkey { font-weight: 800; font-size: 15px; color: var(--blue); }
.tcard.pending .tkey { color: var(--gray); }
.tname { font-weight: 600; }
.tdesc { font-size: 12px; color: var(--muted); min-height: 32px; }
.quota { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.qbar {
  flex: 1;
  min-width: 70px;
  height: 7px;
  border-radius: 4px;
  background: var(--line);
  overflow: hidden;
}
.qbar i { display: block; height: 100%; background: var(--green); }
.qbar.low i { background: var(--amber); }
.qbar.out i { background: var(--red); }
.qnums { font-size: 12px; color: var(--muted); white-space: nowrap; }
.qreset { font-size: 11px; color: var(--muted); }
.qreset.warn { color: var(--amber); }
.pill {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--green-bg);
  color: var(--green);
  font-weight: 600;
}
.pill.pending { background: var(--gray-bg); color: var(--gray); }
.tbtn {
  margin-top: auto;
  padding: 5px 0;
  text-align: center;
  border-radius: 7px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid var(--blue);
  color: #fff;
  background: var(--blue);
}
.tbtn:hover { background: #134a82; }
.tbtn.disabled {
  background: var(--gray-bg);
  color: var(--gray);
  border-color: var(--line);
  cursor: not-allowed;
}
/* Element Plus 进度条嵌在原有 .qbar 轨道里，保持既有视觉占比 */
.qbar :deep(.el-progress-bar__outer) { background: var(--line); }
.qbar :deep(.el-progress-bar__inner) { border-radius: 4px; }
/* pending 卡的 Element Plus 警示条对齐原 .tbtn.disabled 外观 */
.alert :deep(.el-alert__title) { font-size: 13px; font-weight: 600; }
</style>
