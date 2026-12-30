<script setup>
/**
 * CanvasPanel —— R 链 workflow 的「画布入口」（2026-11-30：生成视频改为跳 ComfyUI）。
 *
 * 职责：
 *   - 列出本 Run 各单元的 workflow JSON（平台产物，唯一真相源）；
 *   - **生成视频 = 跳到该单元在 ComfyUI 里的工作流页面**（逐单元深链
 *     `?workflows=<专属文件夹>`），用户在 ComfyUI 里调参 / 手动执行；
 *   - 按 sample_video Artifact 展示出片状态（已发布 / 未发布）与文件名；
 *   - **分镜**（storyboard）：逐单元一句话描述，**失焦即存**；保存到后端后
 *     会随生成带入提示词（后端负责拼装，前端不预判内容）；
 *   - **重新出片**：逐单元入队 R5（只入队该单元，不动 Run 级 params）——
 *     平台侧出片能力**保留**，与「跳 ComfyUI」是两条不同的路。
 *
 * 口径（2026-11-30 用户要求）：点「生成视频」**统一跳到 ComfyUI 页面操作**，
 * 不再从平台入队出片；原先那段「画布内容 = 平台生成的 workflow JSON；发布到…」
 * 的长说明已取消，改成一句操作指引。
 *
 * **前端不做本地判定**：平台出片能不能跑（方案是否冻结 / 单元是否在方案里）全部由
 * 后端给原因码；失败时**如实显示原因码**，不静默吞掉。跳 ComfyUI **不受**冻结闸约束
 * （冻结闸管的是平台出片，不是用户在 ComfyUI 里手动执行），所以按钮不置灰，只提示。
 */
import { computed, reactive, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
})

const data = ref(null)
const loading = ref(false)
const failed = ref(false)

/** 编辑框里的内容（草稿）：unit → 文本。 */
const drafts = reactive({})
/** 后端已存的人工内容：unit → 文本（保存成功后以服务端返回为准）。 */
const saved = reactive({})
/** 系统自动分镜展示副本：LLM 按 brief 生成，失败时由后端回落到 breakdown。 */
const autoStoryboards = reactive({})
/** 逐单元自动分镜出处与 LLM 原因码：仅呈现后端事实，不在前端猜成功或失败。 */
const autoSources = reactive({})
const autoErrors = reactive({})
/** 逐行保存失败的原因码：unit → {code, text}（不静默——要让创作者看见为什么没存上）。 */
const rowErrors = reactive({})
/** 逐单元忙碌态：unit → true（生成视频入队中）。 */
const busyUnits = reactive({})
/** 「重试自动分镜」忙碌态（清失败缓存 + 重算，整个面板一次）。 */
const retryBusy = ref(false)
/** 面板级反馈（沿用 R1 复核面板的 rf-ok / rf-err 视觉）。 */
const msg = ref('')
const err = ref('')
const errCode = ref('')

async function load() {
  if (props.runId == null) { data.value = null; return }
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/remake/canvas`, `remakeCanvas:${props.runId}`)
  loading.value = false
  if (!d || d.__error) { failed.value = true; data.value = null; return }
  data.value = d
  // 人工分镜优先；没人写时才以系统拼接文本作为草稿起点（仍可按人工意图修改）。
  for (const w of (d.workflows || [])) {
    saved[w.unit] = w.storyboard || ''
    autoStoryboards[w.unit] = w.storyboard_auto || ''
    autoSources[w.unit] = w.storyboard_auto_source || ''
    autoErrors[w.unit] = w.llm_error || ''
    drafts[w.unit] = saved[w.unit] || autoStoryboards[w.unit]
  }
}

/** 是否有单元的自动分镜处于「回落」状态（LLM 出过问题）。 */
const hasAutoFallback = computed(() => Object.values(autoErrors).some((c) => !!c))

/** 回落原因码（去重后合并展示；前端只呈现后端事实，不自己判定成功失败）。 */
const fallbackCodes = computed(() => {
  const set = new Set()
  for (const [u, code] of Object.entries(autoErrors)) {
    if (code) set.add(`${u}: ${code}`)
  }
  return Array.from(set)
})

/** 是否正在展示系统文本：一旦人工保存过，即使用英文也原样优先，不自动翻译。 */
function isAutoStoryboard(w) {
  return !saved[w.unit] && !!autoStoryboards[w.unit]
}

/** 新后端区分 LLM / 回落；旧响应缺 source 时保留原「系统生成」兼容口径。 */
function autoStoryboardLabel(w) {
  const source = autoSources[w.unit]
  if (source === 'llm_brief') return 'LLM 生成'
  if (source === 'breakdown_fallback' || source === 'brief_unavailable_fallback') return '拆解回落'
  return '系统生成'
}

function autoStoryboardHint(w) {
  const code = autoErrors[w.unit]
  return code ? `自动分镜来源：${autoStoryboardLabel(w)}；原因码：${code}` : autoStoryboardLabel(w)
}

// immediate 已承担首次加载；不要再叠 onMounted，否则旧响应可能覆盖刚保存的分镜。
watch(() => props.runId, load, { immediate: true })

/** ComfyUI 站点根（画布在其中打开）。 */
const comfyuiUrl = computed(() => 'http://127.0.0.1:8188')
const comfyuiAvailable = computed(() => data.value?.comfyui_available === true)
// 旧后端没有监控字段时保留入口兼容；新响应绝不渲染已取消的顶部打开按钮。
const legacyCanvas = computed(() => !!data.value
  && !Object.prototype.hasOwnProperty.call(data.value, 'comfyui_available'))
const comfyuiHint = computed(() => (comfyuiAvailable.value
  ? 'ComfyUI 在线，可在画布里打开本单元工作流并编辑（画布改动不自动回流平台执行链）。'
  : 'ComfyUI 未打开 → 画布不可用。请先启动 ComfyUI（127.0.0.1:8188），再回来点刷新。'))

/** 顶部/表格里的操作指引（取代原先那段「画布内容 = 平台生成的 workflow JSON…」长说明）。 */
const canvasGuide = '点各行的「生成视频」→ 直接跳到该单元在 ComfyUI 里的工作流，'
  + '可在里面调参并手动执行。'

/**
 * **逐单元深链**（2026-11-30）。
 *
 * 后端给的是 `canvas_deep_url`（`?workflows=<专属文件夹>`）——ComfyUI 0.45 只支持
 * 按**文件夹**深链，点开就是该单元自己的工作流页面。
 * 老后端 / 缺字段时退回 `canvas_open_url`，再退回 ComfyUI 站点根。
 *
 * 深链「未就绪」（后端写不进 ComfyUI 目录）时**不返回那个链接**：ComfyUI 打不开
 * 指定工作流时会静默落回默认图，给一个「看着能开、其实没开」的链接比明说没就绪更糟。
 */
function deepUrl(w) {
  if (w && w.canvas_deep_ready === false) {
    return w.canvas_open_url || comfyuiUrl.value
  }
  return (w && w.canvas_deep_url) || (w && w.canvas_open_url) || comfyuiUrl.value
}

/** 操作列直达本单元画布（与「生成视频」用同一个逐单元深链）。 */
function openUnitCanvas(w) {
  window.open(deepUrl(w), '_blank', 'noopener')
}

/** 已生成单元的入口直接复用现有 R5 节点卡，避免在 R4 里另造一份样片面板。 */
function openSampleCard() {
  const card = document.querySelector('[data-r-node="R5"]')
  if (card) card.click()
}

/**
 * **保存分镜**（失焦即存）。
 *
 * 后端返回**全量**分镜字典（`{"G1": "..."}`）→ 以它为准覆盖本地；
 * 空字符串 = 清除该单元的分镜（同样走这个端点）。
 * 失败时**保留创作者刚输入的文字**（不吞掉），但明确标出「未保存 + 原因码」。
 */
async function saveStoryboard(unit) {
  if (props.runId == null) return
  const text = drafts[unit] ?? ''
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${props.runId}/remake/canvas/storyboard`, { unit, text })
  if (!r || r.blocked) {
    const code = (r && r.reason_code) || 'backend_unreachable'
    const detail = (r && (r.reason_text || r.detail)) || '保存失败（后端不可达）'
    rowErrors[unit] = { code, text: detail }
    errCode.value = code
    err.value = detail
    return
  }
  const dict = (r && r.storyboard) || {}
  for (const [u, v] of Object.entries(dict)) {
    saved[u] = v
    drafts[u] = v || autoStoryboards[u] || ''
  }
  // 空串是「清除人工分镜」：清除后回到系统展示文本，而不是留下一个假空白。
  if (!Object.prototype.hasOwnProperty.call(dict, unit)) {
    saved[unit] = r.cleared ? '' : text
    drafts[unit] = r.cleared ? (autoStoryboards[unit] || '') : text
  }
  delete rowErrors[unit]
  msg.value = `已保存 ${unit} 的分镜`
}

/**
 * **入队出片**（平台侧出片，唯一入口是「重新出片」按钮）。
 *
 * `POST /runs/{id}/remake/nodes/R5/start` body `{"units": [unit]}`——
 * 不污染 Run 级 params；能不能生成由后端判定（plan_not_frozen 等）。
 */
async function queueUnit(w) {
  if (props.runId == null) return
  busyUnits[w.unit] = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${props.runId}/remake/nodes/R5/start`, { units: [w.unit] })
  busyUnits[w.unit] = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '入队失败（后端不可达）'
    return
  }
  const n = Array.isArray(r.jobs) ? r.jobs.length : 0
  msg.value = `已入队 ${w.unit}${n ? `（${n} 个作业）` : ''}，等待 worker 出片`
  // 后端在 202 里也可能附原因码（如 worker_required：没有常驻 worker）→ 如实带出
  if (r.reason_code) {
    errCode.value = r.reason_code
    err.value = r.detail || r.reason_text || ''
  }
}

/**
 * **生成视频 = 跳到该单元在 ComfyUI 里的工作流页面**（2026-11-30 用户口径）。
 *
 * 与平台出片是两条不同的路：
 *   - 跳 ComfyUI：用户在 ComfyUI 里调参 / 手动执行，**不受 plan 冻结闸约束**
 *     （冻结闸管的是平台出片那条路），所以按钮不因 can_generate=false 而置灰；
 *   - 平台出片：仍由「重新出片」按钮走 R5 单点端点，守卫照旧。
 */
function generateUnit(w) {
  // 历史遗留单元（不在当前方案里）→ 不跳：跳过去跑它没有对应的单元与成本口径
  if (w && w.in_current_plan === false) {
    errCode.value = 'unit_not_in_plan'
    err.value = `单元 ${w.unit} 不在当前方案里（历史遗留产物）——请先在 R2/R4 重新划单元`
    return
  }
  if (w && w.canvas_deep_ready === false) {
    // 深链没就绪 → 退回站点根并**如实说明**，别让用户以为「跳过去就是它」。
    errCode.value = 'canvas_deep_unavailable'
    err.value = `ComfyUI 深链未就绪（写不进 ${w.canvas_dir || 'ComfyUI 用户工作流目录'}），`
      + `已退回站点根；请在 ComfyUI 里 Load → 选 ${w.canvas_filename || '该单元工作流'}`
  }
  window.open(deepUrl(w), '_blank', 'noopener')
}

async function regenerateUnit(w) {
  if (!w.generated) return
  if (!w.can_generate) return
  await queueUnit(w)
}

/**
 * **重试自动分镜**（2026-11-30）。
 *
 * 顺序固定：**先失效失败缓存 → 再重新拉一次画布**。
 *   - 失效端点只删**失败结果**（回落类）缓存，成功结果一律保留（省调用）；
 *   - 再拉画布时，未命中的单元会重新走 LLM（批量一次调用覆盖多单元）。
 *
 * **人工分镜不受影响**：它存在 `Run.params["storyboard"]`，与自动缓存是两套东西，
 * 这里既不写回也不清空（画布刷新时人工文本仍然优先显示）。
 */
async function retryAutoStoryboard() {
  if (props.runId == null || retryBusy.value) return
  retryBusy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(
    `/runs/${props.runId}/remake/canvas/storyboard/invalidate`, {})
  if (!r || r.blocked) {
    const code = (r && r.reason_code) || 'backend_unreachable'
    const detail = (r && (r.reason_text || r.detail)) || '清失败缓存失败（后端不可达）'
    errCode.value = code
    err.value = detail
    retryBusy.value = false
    return
  }
  const n = Number(r.invalidated || 0)
  await load()      // 重新拉画布 → 未命中的单元会重新走 LLM
  retryBusy.value = false
  msg.value = n
    ? `已清除 ${n} 条失败缓存，正在重新生成自动分镜`
    : '没有需要清除的失败缓存，已重新读取画布'
}
</script>

<template>
  <div class="cpv" data-canvas-panel>
    <div class="cpv-head">
      <b>画布入口</b>
      <span class="muted" style="font-size: 12px">
        点各行「生成视频」→ 跳到该单元在 ComfyUI 里的工作流
      </span>
      <span class="spacer"></span>
      <template v-if="!legacyCanvas">
        <span class="st" :class="comfyuiAvailable ? 'st-DONE' : 'st-BLOCKED'"
              data-comfyui-status>
          ComfyUI 画布：{{ comfyuiAvailable ? '可用' : '不可用' }}
        </span>
        <span class="cpv-help" data-comfyui-help tabindex="0"
              :title="comfyuiHint" :aria-label="comfyuiHint">?</span>
      </template>
      <!--
        顶部「打开 ComfyUI 画布 ↗」按钮已取消（2026-11-30）：它只能打开站点根，
        还得人自己在 ComfyUI 里找文件；现在统一走各行的「生成视频」逐单元深链。
        旧的 `data-canvas-open` / `data-canvas-copy` 选择器改挂在操作列的逐单元
        按钮上（仅旧后端兼容分支），避免打断既有选择器契约。
      -->
      <button class="btn sm ghost" data-canvas-refresh @click="load">刷新</button>
      <!--
        重试自动分镜（2026-11-30）：只在**有回落提示**时出现。
        没有失败时不必显眼（自动分镜本来就是后台悄悄算的）。
      -->
      <button v-if="hasAutoFallback" class="btn sm" data-storyboard-retry
              :disabled="retryBusy" @click="retryAutoStoryboard">
        {{ retryBusy ? '重试中…' : '重试自动分镜' }}
      </button>
    </div>

    <!-- 分镜 / 生成视频的说明与反馈（事实来自后端，不在前端预判） -->
    <div class="rf-toolbar">
      <span class="muted" style="font-weight: 400; font-size: 11.5px">
        分镜：人工优先，未填写时展示「系统生成」中文文本 · 失焦即存 ·
        「生成视频」跳 ComfyUI，「重新出片」只入队该单元
      </span>
      <span class="spacer"></span>
      <span v-if="msg" class="rf-ok" data-canvas-msg>{{ msg }}</span>
      <span v-if="err" class="rf-err" data-canvas-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</span>
    </div>

    <!--
      自动分镜回落提示（2026-11-30）：只有**真的回落**才提示。
      原因码来自后端（http_402 / timeout / invalid_output …），前端不自己猜。
      配「重试自动分镜」按钮：配额恢复后点一下就能重新算（人工分镜不受影响）。
    -->
    <div v-if="hasAutoFallback" class="cpv-fallback-tip" data-storyboard-fallback-tip>
      自动分镜已回落 ·
      <span v-for="(code, i) in fallbackCodes" :key="code" class="cpv-fallback-code">
        {{ code }}<template v-if="i < fallbackCodes.length - 1"> · </template>
      </span>
      <button class="btn sm ghost" data-storyboard-retry-inline
              :disabled="retryBusy" @click="retryAutoStoryboard">
        {{ retryBusy ? '重试中…' : '重试' }}
      </button>
    </div>

    <div v-if="loading && !data" class="muted" style="font-size: 12px">读取画布清单…</div>
    <div v-else-if="failed" class="muted" style="font-size: 12px">画布清单取不到（后端不可达）</div>
    <div v-else-if="!data || !data.workflows || !data.workflows.length" class="muted" style="font-size: 12px">
      尚无 workflow（先跑 R4 定稿产出）
    </div>

    <template v-else>
      <div class="cpv-tip muted" data-canvas-tip>
        {{ canvasGuide }}
      </div>
      <!-- 表格（2026-11-29：与 R1 复核包表格同一套排布） -->
      <div class="rr-table-wrap">
        <table class="rr-table">
          <thead>
            <tr>
              <th>单元</th><th>帧数</th><th>版式</th><th>画布文件</th>
              <th>分镜</th><th>状态</th><th>生成视频</th><th>重新出片</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="w in data.workflows" :key="w.unit" :data-canvas-unit="w.unit">
              <td><b>{{ w.unit }}</b></td>
              <td>{{ w.frames }}</td>
              <td>{{ w.layout || '—' }}</td>
              <td class="cpv-file" :title="w.canvas_dir">{{ w.canvas_filename }}</td>
              <td class="cpv-sb-cell">
                <span v-if="isAutoStoryboard(w)" class="cpv-auto"
                      :class="{ 'cpv-auto-fallback': autoSources[w.unit] && autoSources[w.unit] !== 'llm_brief' }"
                      :data-storyboard-auto="w.unit"
                      :data-storyboard-source="autoSources[w.unit] || 'legacy'"
                      :title="autoStoryboardHint(w)">{{ autoStoryboardLabel(w) }}</span>
                <input
                  class="cpv-sb"
                  type="text"
                  :data-storyboard-input="w.unit"
                  :value="drafts[w.unit] || ''"
                  placeholder="描述该分镜的主题内容（会随生成带入提示词）"
                  @input="drafts[w.unit] = $event.target.value"
                  @change="saveStoryboard(w.unit)"
                />
                <!-- LLM 失败 / brief 缺失不静默：保留回落文本，同时给出轻量原因码。 -->
                <div v-if="isAutoStoryboard(w) && autoErrors[w.unit]" class="cpv-auto-error"
                     :data-storyboard-llm-error="w.unit">
                  自动分镜回落 · {{ autoErrors[w.unit] }}
                </div>
                <!-- 保存失败：原因码如实呈现（前端不替后端判定、也不静默吞掉） -->
                <div v-if="rowErrors[w.unit]" class="rf-err"
                     :data-storyboard-error="w.unit">
                  ⚠️ <b>{{ rowErrors[w.unit].code }}</b> · {{ rowErrors[w.unit].text }}（未保存）
                </div>
              </td>
              <td>
                <span class="st" :class="w.generated ? 'st-DONE' : 'st-BLOCKED'"
                      :data-unit-status="w.unit">
                  {{ w.generated ? '已发布' : '未发布' }}
                </span>
              </td>
              <td>
                <!--
                  **生成视频 = 跳到 ComfyUI 里这个单元的工作流**（2026-11-30 用户口径）。
                  跳转**不受 plan 冻结闸约束**（冻结闸管的是平台出片那条路），
                  所以这里**不置灰**；但方案没冻结时要如实提示平台出片会被拒。
                -->
                <button class="btn sm" :class="w.in_current_plan === false ? 'ghost' : 'primary'"
                        :data-generate-unit="w.unit"
                        :disabled="w.in_current_plan === false"
                        :title="w.in_current_plan === false
                          ? '该单元不在当前方案里（历史遗留产物）——先在 R2/R4 重新划单元'
                          : '跳到该单元在 ComfyUI 里的工作流（' + (w.canvas_filename || '') + '）'"
                        @click="generateUnit(w)">
                  生成视频 ↗
                </button>
                <!-- 历史遗留单元：产物不可变，但它已不属于当前方案 → 明确说清 -->
                <div v-if="w.in_current_plan === false" class="rf-err"
                     :data-not-in-plan="w.unit">
                  ⚠️ 不在当前方案里（历史遗留产物）——先在 R2/R4 重新划单元
                </div>
                <!-- 冻结闸只影响平台出片：如实说清，别让用户以为「跳过去也跑不了」。 -->
                <div v-if="!w.can_generate" class="rf-err"
                     :data-generate-hint="w.unit">
                  {{ w.generate_block_reason === 'plan_not_frozen'
                     ? '方案未冻结：平台出片会被拒绝，你在 ComfyUI 里手动执行不受影响'
                     : '平台出片被拦（' + (w.generate_block_reason || '前置未满足')
                       + '），你在 ComfyUI 里手动执行不受影响' }}
                </div>
                <div v-if="!w.can_generate && w.generate_block_reason" class="rf-err"
                     :data-generate-blocked="w.unit">
                  ⚠️ <b>{{ w.generate_block_reason }}</b> ·
                  {{ w.generate_block_reason === 'plan_not_frozen'
                     ? '方案未冻结（先在 R4 批准 N3 并冻结）'
                     : '前置节点未完成（先完成 R4 定稿）' }}
                </div>
                <button v-if="w.generated" type="button" class="cpv-sample-view"
                        :data-view-sample="w.unit" :title="w.sample_path || '本地样片'"
                        @click="openSampleCard">
                  去本地样片卡片查看
                </button>
              </td>
              <td>
                <button class="btn sm" :class="(w.generated && w.can_generate) ? 'primary' : 'ghost'"
                        :data-regenerate-unit="w.unit"
                        :disabled="!w.generated || !w.can_generate || !!busyUnits[w.unit]"
                        :title="!w.can_generate ? (w.generate_block_reason || '出片前置未满足') : ''"
                        @click="regenerateUnit(w)">
                  {{ busyUnits[w.unit] && w.generated ? '入队中…' : '重新出片' }}
                </button>
              </td>
              <td>
                <!-- 操作列与「生成视频」用**同一个逐单元深链**（旧选择器保留）。 -->
                <button class="btn sm ghost" :data-canvas-open-unit="w.unit"
                        :data-canvas-open="legacyCanvas ? true : null"
                        :data-canvas-copy="legacyCanvas ? w.unit : null"
                        @click="openUnitCanvas(w)">
                  打开本单元画布 ↗
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>

<style scoped>
.cpv {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 9px 11px;
  background: var(--card);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cpv-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cpv-help {
  display: inline-flex; align-items: center; justify-content: center;
  width: 17px; height: 17px; border: 1px solid var(--line); border-radius: 50%;
  color: var(--muted); font-size: 11px; cursor: help; user-select: none;
}
.cpv-tip { font-size: 11px; line-height: 1.6; }
/* 表格沿用 R1 复核包的类名与视觉 */
.rr-table-wrap { overflow-x: auto; }
.rr-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.rr-table th, .rr-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.rr-table th { color: var(--muted); font-weight: 600; }
.cpv-file { font-size: 11px; color: var(--muted); font-family: Consolas, monospace; }
/* 分镜输入框：窄列里也要能写一句话；角标明确系统文本不是人工事实。 */
.cpv-sb-cell { min-width: 240px; }
.cpv-auto {
  display: inline-block; margin-bottom: 3px; padding: 0 5px;
  border-radius: 4px; background: var(--blue-bg); color: var(--blue); font-size: 10px;
}
.cpv-auto.cpv-auto-fallback { background: var(--amber-bg); color: var(--amber); }
.cpv-auto-error { margin: 3px 0; color: var(--amber); font-size: 10.5px; line-height: 1.4; }
/* 自动分镜回落提示（2026-11-30）：只在真回落时出现，附「重试」入口。 */
.cpv-fallback-tip {
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  padding: 4px 8px; border: 1px solid var(--amber); border-radius: 6px;
  background: var(--amber-bg); color: var(--amber); font-size: 11.5px;
}
.cpv-fallback-code { font-family: Consolas, monospace; font-size: 11px; }
.cpv-sb {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 3px 6px;
  font-size: 12px;
  font-family: inherit;
  background: var(--bg);
  color: var(--text);
}
.st { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px; }
.btn.ghost:disabled { background: var(--gray-bg); color: var(--gray); cursor: not-allowed; opacity: .75; }
.cpv-sample-view {
  display: block; margin-top: 4px; padding: 0; border: 0; background: transparent;
  color: var(--blue); font-size: 11px; cursor: pointer; text-align: left;
}
.cpv-sample-view:hover { text-decoration: underline; }
/* 反馈沿用 R1 复核面板的 rf-ok / rf-err 视觉 */
.rf-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.rf-ok { font-size: 12px; color: var(--green); }
.rf-err { font-size: 11.5px; color: var(--red); margin-top: 3px; }
</style>
