<script setup>
/**
 * RemakeSamplePanel —— R5「本地样片」的展开面板（2026-11-29）。
 *
 * **归属**：样片是 R5 的产出 → 挂在 R5 节点，点 R5 卡片才展开。
 * 呈现范式**与 R1/R4 一致**（`rp-report` / `rr-table` / `rp-form` / `rf-toolbar` /
 * `rf-actions`）：上半「表格（事实）」，下半「确认项（人工动作）」。
 *
 * 数据源（后端只读）：
 *   - `GET /api/runs/{id}/remake/samples` → `samples[]`（unit/path/sha256/prompt_id/
 *     frames/qa_verdict…）+ `qa_reports[]`（unit/verdict/path/sha256）。
 *
 * **样片怎么播**（2026-11-29 查证结论）：
 *   样片在 R5 出片时就被登记成 Artifact（type=`sample_video`），所以**有产物 id**：
 *     · `<video>` 源用 `/api/artifacts/{id}/stream` —— 平台里唯一为「浏览器 <video>」
 *       造的端点（HTTP Range 分片，可拖动进度条，不整文件下载）；
 *     · 「下载样片」链接用 `/api/artifacts/{id}/download`（整文件附件）。
 *   `samples[]` 里没有 artifact_id 时，用 `GET /api/runs/{id}/artifacts` 的清单
 *   按 **path** 反查（同一张 Artifact 表，同一份事实）→ 仍然拿得到 id。
 *   万一两条路都拿不到（后端没登记 / 清单取不到）→ **不拼一个不存在的静态路径**，
 *   显示占位与真实路径，把缺口留给后端补端点。
 *
 * 口径纪律：
 *   - **前端不做本地判定**：QA 结论、能否退回、能否出片全部由后端给；
 *   - 「退回 R4 重编」= 人工动作 → 交给后端改状态，前端只负责把弹层切到 R4。
 */
import { computed, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['updated', 'rework'])

const samples = ref([])
const qaReports = ref([])
const artifacts = ref([])
const loading = ref(false)
const failed = ref(false)
const busy = ref(false)
const msg = ref('')
const err = ref('')
const errCode = ref('')

async function load() {
  if (props.runId == null) { samples.value = []; qaReports.value = []; return }
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/remake/samples`, `remakeSamples:${props.runId}`)
  // 产物清单：用于把样片路径反查成 artifact id（样片本身已登记为 Artifact）
  const arts = await get(`/runs/${props.runId}/artifacts`, `runArtifacts:${props.runId}`)
  loading.value = false
  if (!d || d.__error) {
    failed.value = true
    samples.value = []
    qaReports.value = []
    return
  }
  samples.value = d.samples || []
  qaReports.value = d.qa_reports || []
  artifacts.value = Array.isArray(arts) ? arts : []
}

watch(() => props.runId, load, { immediate: true })

/** 该 Run 的样片产物（按 path 建索引；只认 sample_video 类型）。 */
const sampleArtifacts = computed(() => {
  const m = {}
  for (const a of artifacts.value) {
    if (!a || !a.path) continue
    if (a.type && a.type !== 'sample_video') continue
    m[a.path] = a
  }
  return m
})

/** 样片对应的 artifact id（后端直接给了就用；否则按路径反查同一张 Artifact 表）。 */
function artifactIdOf(s) {
  if (s.artifact_id) return s.artifact_id
  const a = sampleArtifacts.value[s.path]
  return a ? a.id : null
}

/** `<video>` 源：平台的媒体预览流端点（Range 分片，可拖进度条）。 */
function videoSrcOf(s) {
  // 后端若直接给了可播放 URL，就用它（前端不替后端拼路径）
  if (s.stream_url) return s.stream_url
  const id = artifactIdOf(s)
  return id ? `/api/artifacts/${id}/stream` : ''
}

/** 下载链接（整文件附件）。 */
function downloadHrefOf(s) {
  if (s.download_url) return s.download_url
  const id = artifactIdOf(s)
  return id ? `/api/artifacts/${id}/download` : ''
}

/** QA 结论：样片行自带优先；否则按单元去 qa_reports 里找。 */
function verdictOf(s) {
  if (s.qa_verdict) return s.qa_verdict
  const q = qaReports.value.find((r) => r && r.unit === s.unit)
  return (q && q.verdict) || ''
}

/** 结论 → 中文（判定在后端，这里只做展示映射）。 */
const VERDICT_TEXT = { PASS: '通过', WARN: '待复核', FAIL: '回炉', SKIPPED: '未质检' }
/** 结论 → 徽标样式（沿用 st-DONE / st-BLOCKED / st-PENDING 这一套）。 */
const VERDICT_CLASS = { PASS: 'DONE', WARN: 'PENDING', FAIL: 'BLOCKED', SKIPPED: 'PENDING' }

function verdictText(s) {
  const v = verdictOf(s)
  return VERDICT_TEXT[v] || v || '未质检'
}
function verdictClass(s) {
  return VERDICT_CLASS[verdictOf(s)] || 'PENDING'
}

/** 表格行（事实 + 展示派生）。 */
const rows = computed(() => (samples.value || []).map((s) => ({
  unit: s.unit,
  path: s.path,
  sha: (s.sha256 || '').slice(0, 12),
  frames: s.frames == null ? '—' : s.frames,
  prompt_id: s.prompt_id || '—',
  video: videoSrcOf(s),
  download: downloadHrefOf(s),
  verdict: verdictText(s),
  verdictClass: verdictClass(s),
})))

/**
 * **退回 R4 重编**（样片不满意 → 回 R4 改提示词与工作流 → R5 再出片）。
 *
 * 成功后把弹层切到 R4（`emit('rework')` → 父组件 `openNodeByKey('R4')`），
 * 让创作者直接改提示词；失败如实显示原因码。
 */
async function reworkR4() {
  if (props.runId == null) return
  busy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${props.runId}/remake/nodes/R5/rework`, {})
  busy.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '退回失败（后端不可达）'
    return
  }
  msg.value = '已退回 R4，可重新编辑提示词与工作流'
  emit('rework', { rework_to: r.rework_to || 'R4', nodes: r.nodes || null })
}
</script>

<template>
  <div class="rsp" data-cp-samples data-rsp-panel>
    <!-- ① 样片清单（表格 · 事实来自后端 /remake/samples） -->
    <div class="rp-report" data-rsp-report>
      <div class="rr-head">
        样片（{{ rows.length }} 条）
        <span class="muted" style="font-weight: 400">
          R5 出片后登记的产物；样片不满意 → 退回 R4 重编（见下方确认项）
        </span>
      </div>

      <div v-if="loading && !rows.length" class="muted" style="font-size: 12px">读取样片清单…</div>
      <div v-else-if="failed" class="muted" style="font-size: 12px">样片清单取不到（后端不可达）</div>
      <div v-else-if="!rows.length" class="muted" style="font-size: 12px">
        尚无样片（在 R4 的画布表格里点「生成视频」入队 R5）
      </div>

      <template v-else>
        <div class="rr-table-wrap">
          <table class="rr-table">
            <thead>
              <tr>
                <th>单元</th><th>样片</th><th>帧数</th><th>QA 结论</th>
                <th>哈希</th><th>prompt_id</th><th>路径</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in rows" :key="r.unit" :data-sample-row="r.unit">
                <td><b>{{ r.unit }}</b></td>
                <td class="rsp-video-cell">
                  <video
                    v-if="r.video"
                    class="rsp-video"
                    :src="r.video"
                    :data-sample-video="r.unit"
                    controls
                    preload="metadata"
                  ></video>
                  <!-- 拿不到产物 id 时**不拼不存在的静态路径**：显示占位 + 真实路径 -->
                  <div v-else class="rsp-novideo" :data-sample-novideo="r.unit">
                    样片暂不可预览（未定位到产物附件）· 路径 {{ r.path }}
                  </div>
                  <a v-if="r.download" class="btn sm ghost rsp-dl"
                     :href="r.download" :data-sample-download="r.unit">下载样片</a>
                </td>
                <td>{{ r.frames }}</td>
                <td>
                  <span class="st" :class="r.verdictClass" :data-sample-verdict="r.unit">
                    {{ r.verdict }}
                  </span>
                </td>
                <td><code>{{ r.sha || '—' }}</code></td>
                <td class="rsp-pid">{{ r.prompt_id }}</td>
                <td class="rsp-path">{{ r.path }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- QA 报告（表格 · 后端 qa_reports[]） -->
        <div v-if="qaReports.length" class="rsp-sub">
          <div class="rr-head" style="font-weight: 600">质检报告（{{ qaReports.length }}）</div>
          <div class="rr-table-wrap">
            <table class="rr-table">
              <thead><tr><th>单元</th><th>结论</th><th>哈希</th><th>路径</th></tr></thead>
              <tbody>
                <tr v-for="q in qaReports" :key="q.unit" :data-qa-row="q.unit">
                  <td><b>{{ q.unit }}</b></td>
                  <td>{{ q.verdict || '—' }}</td>
                  <td><code>{{ (q.sha256 || '').slice(0, 12) || '—' }}</code></td>
                  <td class="rsp-path">{{ q.path || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
    </div>

    <!-- ② 退回 R4 重编（确认项 · 人工动作） -->
    <div class="rp-form" data-rsp-rework>
      <div class="rf-toolbar">
        <b>样片不满意？退回 R4 重编</b>
        <span class="muted" style="font-weight: 400">
          退回 = 回到 R4 重新编辑提示词与工作流，再由 R5 重新出片
        </span>
        <span class="spacer"></span>
        <span v-if="msg" class="rf-ok" data-rsp-msg>{{ msg }}</span>
        <span v-if="err" class="rf-err" data-rsp-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</span>
      </div>
      <div class="rf-actions">
        <button class="btn sm" data-rework-r4
                :disabled="busy || disabled || runId == null"
                @click="reworkR4">
          {{ busy ? '退回中…' : '退回 R4 重编' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rsp { display: flex; flex-direction: column; gap: 12px; }
/* 表格与确认项沿用 R1/R4 复核面板的类名与视觉（rp-report / rr-table / rp-form / rf-*） */
.rp-report { border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; background: var(--card); }
.rr-head { font-size: 12px; font-weight: 700; margin-bottom: 6px; display: flex; gap: 8px; flex-wrap: wrap; align-items: baseline; }
.rr-table-wrap { overflow-x: auto; }
.rr-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.rr-table th, .rr-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.rr-table th { color: var(--muted); font-weight: 600; }
.rsp-sub { margin-top: 9px; padding-top: 8px; border-top: 1px dashed var(--line); }
.rsp-video-cell { min-width: 220px; }
.rsp-video { width: 220px; max-width: 100%; border-radius: 6px; background: #000; display: block; }
.rsp-novideo {
  font-size: 11px; color: var(--muted); line-height: 1.5;
  border: 1px dashed var(--line); border-radius: 6px; padding: 6px 8px;
}
.rsp-dl { margin-top: 5px; display: inline-block; }
.rsp-pid, .rsp-path { font-size: 11px; color: var(--muted); font-family: Consolas, monospace; word-break: break-all; }
.rp-form { border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; background: var(--bg); }
.rf-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.rf-actions { margin-top: 8px; }
.rf-ok { font-size: 12px; color: var(--green); }
.rf-err { font-size: 12px; color: var(--red); }
.st { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px; }
.st.DONE { background: var(--green-bg); color: var(--green); }
.st.BLOCKED { background: var(--amber-bg); color: var(--amber); }
.st.PENDING { background: var(--gray-bg); color: var(--gray); }
</style>
