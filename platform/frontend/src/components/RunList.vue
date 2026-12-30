<script setup>
/**
 * Run 列表（方案 §3.1 RunList / RunCard）。
 *
 * 约束：
 *   - Run 列表、阶段条、浏览器通道等既有区块不因信息图嵌入而移位或改变轮询语义；
 *   - 默认展开（业务节点名是主展示位，不能被轮询收起来）；只有用户手动点过「收起」才保持收起；
 *   - 轮询更新不得重置报告预览（预览属阶段 2，报告状态在 reportStore 独立持有）。
 */
import { computed, ref } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'
import { useAnalysisStore } from '../stores/analysis'
import { sortNodes } from '../utils/format'
import ArtifactPanel from './ArtifactPanel.vue'
import ArtifactHelp from './ArtifactHelp.vue'
import ArtifactRowsPreview from './ArtifactRowsPreview.vue'
import N5Strip from './N5Strip.vue'
import RunNodeCard from './RunNodeCard.vue'

const emit = defineEmits(['open-node', 'analyze', 'cancel-analyze', 'open-n5', 'open-n6', 'open-n7', 'open-n8', 'n5-done'])
const store = useWorkbenchStore()
const analysis = useAnalysisStore()

const runs = computed(() => store.runs || [])
const analyzingIds = computed(() => analysis.analyzingRunIds || [])

/** 产物行级预览（只读）：点附件旁的「预览」打开。 */
const previewArtifact = ref(null)
function openArtifactPreview(a) {
  previewArtifact.value = a
}
function closeArtifactPreview() {
  previewArtifact.value = null
}

/**
 * 「产物分析」入口的**冻结判据**（阶段 4，2026-11-14）。
 *
 * 生效条件：后端 `RunSerializer.n45.available === true` —— 即该 Run 的 N4.5
 * 报告产物（review_request.md / findings.json / stats.json）已落盘。
 * 判断依据：findings.json 存在且可解析、meta.generated_at 有值（analyzer_runner.
 * report_summary 判定，前端不自行读盘、不臆造）。
 *
 * 为什么要冻结：重跑分析会**覆盖既有报告**并连带改写批次目录里的产物
 * （findings/stats/review_request），列表页一键误触的代价太大；
 * 需要重跑时走节点详情弹层的显式入口（带上下文与二次确认）。
 */
function analyzeFrozen(run) {
  return !!(run && run.n45 && run.n45.available)
}

/**
 * 分析进行中的状态文案（L-5）。
 * 阶段来自后端 analyze-status 的 progress_stage / progress_text——
 * 那是 analyzer 自己 stdout 标记解析出的**真实阶段**，不是前端臆造。
 */
function analyzingText(runId) {  const d = analysis.analysisByRun[runId] || {}
  const stage = d.progress_text || '分析进行中…'
  const sec = d.elapsed_sec != null ? `（${d.elapsed_sec}s）` : ''
  return `${stage}${sec}`
}

function blockedOf(r) {
  return (r.nodes || []).filter((n) => n.status === 'BLOCKED')
}

/** 「?」说明：按 type 去重，内容来自后端 type_desc。 */
function helpRowsOf(arts) {
  const seen = new Set()
  const rows = []
  for (const a of arts || []) {
    if (seen.has(a.type)) continue
    seen.add(a.type)
    if (!a.type_desc) continue
    rows.push({
      key: a.type,
      label: a.type_label || a.type,
      type: a.type,
      desc: a.type_desc,
    })
  }
  return rows
}
</script>

<template>
  <div id="runs">
    <div v-if="!runs.length && store.firstLoad" class="empty">后端不可达，暂无数据</div>
    <div v-else-if="!runs.length" class="empty">暂无 Run</div>

    <div
      v-for="r in runs"
      :key="r.id"
      class="run"
      :class="{ hl: store.highlightRunId === r.id }"
      :id="`run-${r.id}`"
    >
      <div class="run-head" :data-run="r.id" @click="store.toggleRun(r.id)">
        <!-- 展示编号：后端给的统一口径（复刻·作品名#id / 扫榜·作品名#id）——
             **不在前端拼字符串**（两条轨道各拼各的会漂移）。保留 stage 作为次要信息。 -->
        <span class="title" :data-run-title="r.id">{{ r.display_name || `Run #${r.id}` }}</span>
        <span class="st" :class="'st-' + r.status">{{ r.status }}</span>
        <span class="params">
          <template v-if="r.track === 'remake'">再生产轨道 R</template>
          <template v-else>{{ r.params?.platform || '' }} · {{ r.params?.mode || '' }}</template>
          <template v-if="r.params?.task_id"> · {{ r.params.task_id }}</template>
        </span>
        <span v-if="blockedOf(r).length" class="st st-BLOCKED">
          {{ blockedOf(r).length }} 个节点阻塞
        </span>
        <span v-if="(r.artifacts || []).length" class="pill">📎 {{ r.artifacts.length }}</span>
        <span class="toggle">{{ store.isRunClosed(r.id) ? '▸ 展开' : '▾ 收起' }}</span>
      </div>

      <div class="timeline" v-show="!store.isRunClosed(r.id)" :data-tl="r.id">
        <RunNodeCard
          v-for="n in sortNodes(r.nodes)"
          :key="n.id"
          :node="n"
          :labels="store.labels"
          :n5="r.n5"
          :n6="r.n6"
          :n7="r.n7"
          @open="emit('open-node', n.id)"
          @open-n5="emit('open-n5', r.id)"
          @open-n6="emit('open-n6', r.id)"
          @open-n7="emit('open-n7', r.id)"
        />
      </div>

      <!-- N5 派生指标与候选清单：脚本侧交付物已落盘时的 Run 维度摘要条（只读回看） -->
      <N5Strip :n5="r.n5" :run-id="r.id" @open="(id) => emit('open-n5', id)"
                @done="emit('n5-done', r.id)" />

      <!-- N6 单条深挖：已选片 / 已有深挖产物时的 Run 维度摘要条（只读回看） -->
      <div v-if="r.n6 && (r.n6.selected || r.n6.available)" class="n6-strip" :data-n6-strip="r.id">
        <span class="n6-tag">N6 单条深挖（下载抽帧）</span>
        <span class="n6-stat">
          素材 <b>{{ r.n6.aweme_id || '—' }}</b> ·
          <template v-if="r.n6.available">
            帧 <b>{{ r.n6.frames }}</b> 张 · 时长 <b>{{ r.n6.duration_sec ?? '—' }}</b>s
          </template>
          <template v-else-if="r.n6.exec && r.n6.exec.running">
            深挖进行中{{ r.n6.exec.progress_stage ? `（${r.n6.exec.progress_stage}）` : '' }}…
          </template>
          <template v-else>已选片 · 产物待产出</template>
        </span>
        <span class="spacer"></span>
        <button class="btn sm ghost" :data-n6-open="r.id"
                title="查看深挖状态、抽帧时间轴与帧清单（只读）"
                @click.stop="emit('open-n6', r.id)">
          查看深挖产物 →
        </button>
      </div>

      <!-- N7 拉片表与生产 brief：已选片（可拉片）/ 已有拉片产物时的 Run 维度摘要条 -->
      <div v-if="r.n7 && r.n7.selected" class="n7-strip" :data-n7-strip="r.id">
        <span class="n7-tag">N7 拉片表与生产 brief</span>
        <span class="n7-stat">
          <template v-if="r.n7.available">正式卡 + brief 已产出</template>
          <template v-else-if="r.n7.exec && r.n7.exec.running">
            拉片进行中{{ r.n7.exec.progress_stage ? `（${r.n7.exec.progress_stage}）` : '' }}…
          </template>
          <template v-else-if="r.n7.status === '草稿待人审'">
            草稿待人审 · 必查 <b>{{ r.n7.must_check }}</b> 行
          </template>
          <template v-else>已选片 · 可发起拉片</template>
        </span>
        <span class="spacer"></span>
        <button class="btn sm ghost" :data-n7-open="r.id"
                title="查看拉片状态、逐帧表单与交付物（可发起/修订/提升）"
                @click.stop="emit('open-n7', r.id)">
          查看拉片产物 →
        </button>
      </div>

      <!-- N8 台账回填闭环（R55 接入）：intent/receipt 双段状态 + 回填入口。
           与 N7 摘要条同板式纪律：状态来自后端 n8 摘要，两处同源。 -->
      <div v-if="r.n8 && r.n8.has_intent" class="n8-strip" :data-n8-strip="r.id">
        <span class="n8-tag">N8 台账回填闭环</span>
        <span class="n8-stat">
          <template v-if="r.n8.has_receipt">
            已回填 · 第 {{ r.n8.count }} 条 · {{ r.n8.minutes }} min · {{ r.n8.date }}
            <template v-if="r.n8.violation">（⚠ violation）</template>
          </template>
          <template v-else-if="r.n8.has_void">
            已作废 · 采集未执行 · {{ r.n8.date }}
            <template v-if="r.n8.void_reason">（{{ r.n8.void_reason }}）</template>
          </template>
          <template v-else>待回填 · N8 节点 {{ r.n8.node_status }}</template>
        </span>
        <span class="spacer"></span>
        <button class="btn sm ghost" :data-n8-open="r.id"
                title="回填本次采集的条数、耗时、落地路径、脱敏与异常（平台预填，本人确认异常与备注）"
                @click.stop="emit('open-n8', r.id)">
          {{ (r.n8.has_receipt || r.n8.has_void) ? '查看台账 →' : '回填台账 →' }}
        </button>
      </div>

      <!-- 产物附件：以 Run 维度集中展示（与原工作台一致，避免同批附件重复两遍） -->
      <div v-if="(r.artifacts || []).length" class="sec" style="margin-top: 10px">
        <div class="arthead">
          <h4>产物附件（{{ r.artifacts.length }}）</h4>
          <ArtifactHelp :rows="helpRowsOf(r.artifacts)" />
          <span class="spacer"></span>
          <!-- 阶段 2（L-5）：分析进行中——按钮与状态文本真实反映进度，并给出取消入口 -->
          <span v-if="analyzingIds.includes(r.id)" class="analyzing">
            <span class="spin" aria-hidden="true"></span>
            {{ analyzingText(r.id) }}
          </span>
          <button
            v-if="analyzingIds.includes(r.id)"
            class="btn sm ghost"
            :data-cancel-analyze="r.id"
            title="取消本次分析（只终止平台自己起的分析进程）"
            @click.stop="emit('cancel-analyze', r.id)"
          >
            取消
          </button>
          <!-- 链路梳理 §5.1：产物附件区右侧的「派生候选」入口（N5 节点交付物） -->
          <button
            v-if="r.n5 && r.n5.available"
            class="btn sm"
            :data-n5-derive="r.id"
            title="查看 N5 派生指标与候选清单（只读回看，不推进节点）"
            @click.stop="emit('open-n5', r.id)"
          >
            派生候选
          </button>
          <!-- 「产物分析」入口（阶段 4 冻结规则，2026-11-14）：
               N4.5 报告已产出时**禁用**——重跑会覆盖既有报告（且会连带改写批次产物），
               必须走节点详情弹层里的显式「重跑分析」入口，避免列表页误触发。 -->
          <button
            class="btn sm"
            :data-analyze="r.id"
            :disabled="analyzingIds.includes(r.id) || analyzeFrozen(r)"
            :data-analyze-frozen="analyzeFrozen(r) ? r.id : null"
            :title="
              analyzingIds.includes(r.id)
                ? '分析进行中…'
                : analyzeFrozen(r)
                  ? `N4.5 报告已产出（${r.n45.generated_at || '时间未知'}｜${r.n45.mode || '模式未知'}｜${r.n45.findings_count} 条结论）——入口已冻结，重跑请到节点详情里显式执行`
                  : '按 N4.5 v2.0 分析这两份 jsonl：整份规范 + 全量原文单次调用 → 十章报告 → 数字与作品回查'
            "
            @click.stop="emit('analyze', r.id)"
          >
            {{ analyzingIds.includes(r.id) ? '分析中…' : (analyzeFrozen(r) ? '产物分析（已冻结）' : '产物分析') }}
          </button>
        </div>
        <ArtifactPanel :artifacts="r.artifacts" :owner="String(r.id)" @preview="openArtifactPreview" />
      </div>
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
      <p class="muted rp-note">
        只读预览：分页与筛选都走后端逐行扫描，不会整文件读入内存。
      </p>
    </div>
  </div>
</template>

<style scoped>
.run {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px 14px;
  margin-bottom: 10px;
}
.run.hl {
  border-color: var(--blue);
  box-shadow: 0 0 0 3px var(--blue-bg);
  animation: hlflash 1.6s ease-out;
}
@keyframes hlflash {
  0% { background: var(--blue-bg); }
  100% { background: transparent; }
}
.run-head {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  user-select: none;
  flex-wrap: wrap;
}
.title { font-weight: 600; }
.params { font-size: 12px; color: var(--muted); }
.toggle { margin-left: auto; color: var(--muted); font-size: 12px; }
.timeline {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--line);
}
.arthead {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}
.arthead h4 { font-size: 12px; margin: 0; }
.spacer { flex: 1; }
.analyzing {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: var(--blue);
  font-weight: 600;
}
.spin {
  width: 10px;
  height: 10px;
  border: 2px solid var(--blue-bg);
  border-top-color: var(--blue);
  border-radius: 50%;
  display: inline-block;
  animation: spin 0.9s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
@media (prefers-reduced-motion: reduce) {
  .spin { animation: none; }
}
.pill {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--green-bg);
  color: var(--green);
  font-weight: 600;
}
/* N5 摘要条：位于节点时间线与产物附件之间，随 5s 轮询更新（板式见 N5Strip.vue） */
/* N7 摘要条：拉片状态（紫系，区别于 N5 琥珀 / N6 绿） */
.n7-strip {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-top: 10px; padding: 7px 10px;
  border: 1px solid var(--purple, #7c5cbf); border-radius: 8px;
  background: rgba(124, 92, 191, 0.08); font-size: 11.5px;
}
.n7-tag { flex: none; font-size: 10.5px; font-weight: 700; color: var(--purple, #7c5cbf); }
.n7-stat { color: var(--text); }
.n7-stat b { color: var(--purple, #7c5cbf); }
/* N8 台账回填条（R55）——琥珀系，与 N7 的紫系区分 */
.n8-strip {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-top: 10px; padding: 7px 10px;
  border: 1px solid var(--amber); border-radius: 8px;
  background: var(--amber-bg); font-size: 11.5px;
}
.n8-tag { flex: none; font-size: 10.5px; font-weight: 700; color: var(--amber); }
.n8-stat { color: var(--text); }
.n8-stat b { color: var(--amber); }
.n7-strip .spacer { flex: 1; }
/* N6 摘要条：深挖状态（绿系，区别于 N5 的琥珀） */
.n6-strip {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-top: 10px; padding: 7px 10px;
  border: 1px solid var(--green); border-radius: 8px;
  background: var(--green-bg); font-size: 11.5px;
}
.n6-tag {
  flex: none; padding: 1px 8px; border-radius: 8px;
  background: var(--green); color: #fff; font-weight: 700; font-size: 10.5px;
}
.n6-stat { color: var(--text); }
.n6-stat b { color: var(--green); }
.n6-strip .spacer { flex: 1; }
@media (max-width: 560px) {
  .n6-strip .spacer { display: none; }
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
.rp-note { font-size: 11px; margin-top: 8px; }
</style>
