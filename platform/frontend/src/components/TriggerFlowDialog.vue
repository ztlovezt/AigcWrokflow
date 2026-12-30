<script setup>
/**
 * T1/T3 触发流弹层 —— 五步流程（方案 §3.1 等价迁移范围）。
 *
 * 步骤与图 B 对齐：
 *   ① 确认参数（用户填）→ ② N0 台账登记（用户确认）→ ③ N3 启动采集（用户点启动）
 *   → ④ 终端执行 + 收产物（进度感知 + 接受产物）→ ⑤ N4 产物登记（平台自动）
 *
 * 等价要点（与原单 HTML 一致）：
 *   - 弹层关闭再开**不重置**：表单值与当前步骤原样保留；
 *   - 页面刷新后可从服务端恢复进行中的任务（tryResumeRun），并给「新建任务」出口；
 *   - 扫码等待：登录态恢复后自动继续启动采集，无需用户点按钮；
 *   - 组件卸载时清理全部定时器（不遗留轮询）。
 */
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { get, post } from '../api/client'
import { useWorkbenchStore } from '../stores/workbench'
import { PHASE_TEXT } from '../utils/format'
import { FLOW_STEPS, FLOW_STEP_N5, FLOW_STEP_N6, FLOW_STEP_N7, FLOW_STEP_N8 } from '../constants/flowSteps'
import {
  COLLECT_TRACK,
  COLLECT_TRACK_LABEL,
  REMAKE_PIPELINE_KEY,
  REMAKE_STEPS,
  REMAKE_TRACK,
  REMAKE_TRACK_LABEL,
  isRemakeRun,
  remakeStepIndexForNodes,
} from '../constants/remakeSteps'
import ArtifactRowsPreview from './ArtifactRowsPreview.vue'
import N5Strip from './N5Strip.vue'
import N6Panel from './N6Panel.vue'
import N7Panel from './N7Panel.vue'
import N8LedgerPanel from './N8LedgerPanel.vue'
import RemakeCompletionBadge from './RemakeCompletionBadge.vue'
import {
  buildRunParams,
  echoParams,
  ledgerDefaults,
  validateParams,
  valuesFromRun,
} from '../utils/triggerParams'

const props = defineProps({
  visible: { type: Boolean, default: false },
  taskKey: { type: String, default: '' },
})
const emit = defineEmits(['close', 'goto-run', 'open-n5', 'n5-done'])

const store = useWorkbenchStore()

/** 各任务卡的参数表单定义（与后端 build_commands 的参数对齐）。 */
const TRIGGER_FORMS = {
  T1: {
    title: 'T1 关键词扫榜',
    stage: 'P0',
    mode: 'search',
    fields: [
      {
        key: 'keywords',
        label: '关键词（逗号分隔，每批 ≤3 词）',
        type: 'text',
        placeholder: 'AI短剧,AI漫剧,短剧制作',
        required: true,
        // parse:'csv' —— 真正生效的是切分后的数组；list:true —— Run.params 收列表
        // （后端 build_commands 按 split_batches(keywords) 拆批）
        parse: 'csv',
        list: true,
        hint: '超过 3 词会自动拆成多批（频次规则 ⑥）',
      },
      {
        key: 'planned_count',
        label: '单批条数上限',
        type: 'number',
        value: 20,
        min: 1,
        max: 300,
        hint: '≤300 条（频次规则 ②）',
      },
      {
        key: 'planned_minutes',
        label: '预估耗时（分钟）',
        type: 'number',
        value: 10,
        min: 1,
        max: 40,
        hint: '≤40 分钟（频次规则 ⑤）',
      },
    ],
  },
  T3: {
    title: 'T3 爆款评论深挖',
    stage: 'P1',
    mode: 'detail',
    fields: [
      {
        key: 'specified_ids',
        label: '内容 ID（逗号分隔）',
        type: 'text',
        placeholder: '7700063781140942080',
        required: true,
        parse: 'csv',
        hint: '对应 derived.csv 里人工选中的那条爆款',
      },
      { key: 'planned_count', label: '单批条数上限', type: 'number', value: 1, min: 1, max: 300 },
      { key: 'planned_minutes', label: '预估耗时（分钟）', type: 'number', value: 10, min: 1, max: 40 },
    ],
  },
  /**
   * T5 视频复刻（再生产轨道 R）。
   *
   * **与采集表单刻意不同**：没有关键词、没有条数上限——T5 起的是一条**复刻链**，
   * 入口是「已有素材」。字段口径与后端 `remake_create` 的 params 一一对应。
   */
  T5: {
    title: 'T5 视频复刻',
    stage: 'P2',
    mode: 'remake',
    lane: REMAKE_TRACK,
    fields: [
      {
        key: 'source_path',
        label: '源视频（工作区相对路径）',
        type: 'text',
        placeholder: 'downloads/xxx.mp4',
        required: true,
        hint: '已有素材起步；R0 会算全文件哈希并登记授权级别',
      },
      {
        key: 'breakdown_path',
        label: '既有拆解（breakdown.json，可留空）',
        type: 'text',
        placeholder: 'out/.../breakdown.json',
        hint: '留空则走完整拆解；已有拆解时只做人工复核',
      },
      {
        key: 'route',
        label: '片线类型',
        type: 'select',
        value: 'visual',
        options: [
          { value: 'visual', label: '纯视觉路线（无人声 · 不含口播专属质检项）' },
          { value: 'narrated', label: '口播路线（含口播专属质检项）' },
        ],
        hint: '决定 E4 的**适用项与豁免**（豁免会显式列出，不静默跳过）',
      },
      {
        key: 'material_class',
        label: '素材级别',
        type: 'select',
        value: 'own',
        options: [
          { value: 'own', label: '自有素材' },
          { value: 'public', label: '公开素材' },
          { value: 'client', label: '客户素材（默认不出网）' },
        ],
      },
    ],
  },
}

/** 触发流上下文：{tpl, form, run, step, values, resumed} */
const flow = reactive({ tpl: null, form: null, run: null, step: 0, values: {}, resumed: false })
const formValues = reactive({})
const err = ref('')
const okMsg = ref('')
const newRunVisible = ref(false)
const demoChecked = ref(false)

const collectState = reactive({
  phase: '',
  progress: {},
  visible: false,
  btnDisabled: true,
  btnText: '采集中…',
  stopHidden: false,
  hint: '　完成后按钮会自动亮起，点击即接受产物并进入下一步',
})
const n3StartBusy = ref(false)
const confirmBusy = ref(false)
const n0Busy = ref(false)

/* ---------------- T5 · 再生产轨道 R（复刻六步） ---------------- */
/**
 * 轨道选择（F2）：发起页上 T5 与 T1–T4 **并列**，但每张卡都**明示自己属于哪条轨道**。
 * T5 的卡上写的是「再生产轨道 R」——它**不是采集任务**，不出现采集配额话术。
 */
const track = ref(COLLECT_TRACK)
const showTrackPicker = ref(false)

/** R 链当前 Run（一条 Run 走完六步）。 */
const remakeRunId = ref(null)
const remakeStatus = ref(null)
const remakeBusy = ref(false)
const remakeErr = ref('')
const remakeErrCode = ref('')
let remakeTimer = null

/** R 链 Run 的展示编号（后端给的统一口径：复刻·作品名#id）——
 *  不在前端拼字符串（两条轨道各拼各的会漂移）。 */
const remakeRunLabel = computed(() => {
  const r = (remakeStatus.value && remakeStatus.value.run) || null
  if (r && r.display_name) return r.display_name
  return remakeRunId.value ? `复刻#${remakeRunId.value}` : ''
})

/** 是否处在 R 轨道（T5 流程）。 */
const isRemake = computed(() => track.value === REMAKE_TRACK || props.taskKey === 'T5')

/** 当前轨道下的任务卡（来自后端目录；卡片自带轨道标识）。 */
const trackCards = computed(() => {
  const all = store.tasks || []
  if (track.value === REMAKE_TRACK) {
    return all.filter((t) => (t && t.lane) === REMAKE_TRACK)
  }
  return all.filter((t) => !(t && t.lane === REMAKE_TRACK))
})

/** R 链节点视图（按 node_key 取）。 */
function remakeNode(nodeKey) {
  const nodes = (remakeStatus.value && remakeStatus.value.nodes) || []
  return nodes.find((n) => n.node_key === nodeKey) || null
}

/** 当前步涉及的后端节点（可能多个，如 R2/R3/R4 同属一步）。 */
function remakeStepNodes(stepDef) {
  return (stepDef?.nodes || []).map((k) => remakeNode(k)).filter(Boolean)
}

/**
 * 本次收集的统计结果（只读预览）。
 *
 * 数据源：GET /api/runs/{id}/collect-preview —— 从磁盘实况统计本次采集新增的
 * jsonl 行数，**不注册产物、不改节点状态、不推进流程**。
 * 「已落盘 N 条」= 作品数 + 评论数合并计数，与采集期进度计数器口径一致
 * （都按有效行、跳过空行）。
 */
const collectPreview = ref({
  total: 0,
  n_contents: 0,
  n_comments: 0,
  files: [],
  sample: [],
  columns: [],
})
const previewVisible = ref(false)
let previewTick = 0

async function fetchCollectPreview() {
  if (!flow.run || !flow.run.id) return
  const d = await get(`/runs/${flow.run.id}/collect-preview`, `collectPreview:${flow.run.id}`)
  if (!d) return
  collectPreview.value = { ...collectPreview.value, ...d }
}

/** 排除词登记表（最终方案 v1.0 §一③）：打开弹窗时取一次，命中关键词需显式确认。 */
const exclusionKeywords = ref([])
const exclHits = ref([])
const exclAck = ref(false)
async function loadExclusions() {
  const d = await get('/analysis/exclusions', 'analysisExclusions')
  exclusionKeywords.value = (d && d.keywords) || []
}

/** 定时器句柄——不进 Pinia，组件卸载时统一清理。 */
let collectTimer = null
let loginTimer = null

/** N5 派生指标与候选清单（联调阶段 1 已交付，与 Run 列表同一设计/同一弹层）。 */
const liveRun = computed(() => (store.runs || []).find((r) => r.id === flow.run?.id) || null)
const n5Info = computed(() => (liveRun.value || flow.run || {}).n5 || null)
const n5Available = computed(() => !!(n5Info.value && n5Info.value.available))
/** N6 深挖状态（阶段 2）：选片结果 + 交付物就绪。 */
const n6Info = computed(() => (liveRun.value || flow.run || {}).n6 || null)
const n6Selected = computed(() => !!(n6Info.value && n6Info.value.selected))

/** 取某节点的当前状态（缺节点按 PENDING —— N5 是占位节点，从未 DONE）。 */
function nodeStatusOf(run, key) {
  const n = ((run && run.nodes) || []).find((x) => x.node_key === key)
  return n ? n.status : 'PENDING'
}

/** N4 已完成、N5 未完成 → 步骤条上出现 N5 步（作为当前步）。 */
const showN5Step = computed(
  () => !!flow.run && nodeStatusOf(flow.run, 'N4') === 'DONE' && nodeStatusOf(flow.run, 'N5') !== 'DONE',
)

/** N5 候选清单已产出 → 出现 N6 步（选片 + 深挖产物查看）。 */
const showN6Step = computed(() => !!flow.run && nodeStatusOf(flow.run, 'N4') === 'DONE' && n5Available.value)

/** N7 拉片状态（阶段 3）：草稿待人审 / 可提交正式卡 / 拉片失败 / 已产出 → 出现 N7 步。
 *  R53（2026-11-25）：原先只认「草稿待人审 / 已产出」，而 R52 后端在草稿就绪时
 *  报「可提交正式卡」、失败时报「拉片失败」→ 这两种状态会让 N7 步**整步消失**，
 *  发起页退回到 N6 步甚至「新建任务」页。 */
const N7_STATUSES = ['草稿待人审', '可提交正式卡', '拉片失败', '已产出']
const n7Info = computed(() => (liveRun.value || flow.run || {}).n7 || null)
const n7Reached = computed(() => {
  const s = n7Info.value
  return !!(s && N7_STATUSES.includes(s.status))
})

/** R55（2026-11-25）：N8 台账状态（intent/receipt 双段 + 待回填判定）。 */
const n8Info = computed(() => (liveRun.value || flow.run || {}).n8 || null)
const n8Reached = computed(() => {
  const s = n8Info.value
  // N8 步在 N7 之后出现；台账摘要缺失（后端未升级）时也按节点状态兜底
  if (!s) return nodeStatusOf(flow.run || {}, 'N8') !== 'PENDING'
  return s.has_intent !== undefined ? true : s.node_status !== 'PENDING'
})

/** 步骤条：采集五步（FLOW_STEPS）+ 可选的 N5 / N6 / N7 / N8 后续步。R 轨道走六步复刻流。 */
const steps = computed(() => {
  if (isRemake.value) return REMAKE_STEPS
  const out = [...FLOW_STEPS]
  if (showN5Step.value) out.push(FLOW_STEP_N5)
  if (showN6Step.value) out.push(FLOW_STEP_N6)
  if (showN6Step.value && n7Reached.value) out.push(FLOW_STEP_N7)
  // R55：N8 台账回填步——N7 到位后出现（N8 是 T1 的审计闭环，与 N5/N6/N7 串行）
  if (showN6Step.value && n7Reached.value && n8Reached.value) out.push(FLOW_STEP_N8)
  return out
})

/** N6 步在 steps 里的下标（用于「当前步」定位）。 */
const n6StepIndex = computed(() => FLOW_STEPS.length + (showN5Step.value ? 1 : 0))

/** N7 步在 steps 里的下标。 */
const n7StepIndex = computed(
  () => FLOW_STEPS.length + (showN5Step.value ? 1 : 0) + (showN6Step.value ? 1 : 0),
)

/** N5 阻塞/失败原因（若有）——直接取后端节点字段，不臆造。 */
const n5Reason = computed(() => {
  const n = ((flow.run && flow.run.nodes) || []).find((x) => x.node_key === 'N5')
  return n && n.reason_code ? `${n.reason_code}：${n.reason_text || ''}` : ''
})

// 五步定义来自共享常量（阶段 5：信息图模板与弹层共用同一份，避免第二套口径）
const STEPS = FLOW_STEPS

const tpl = computed(() => {
  if (flow.tpl) return flow.tpl
  return (store.tasks || []).find((x) => x.key === props.taskKey) || null
})
const form = computed(() => (flow.form ? flow.form : TRIGGER_FORMS[props.taskKey] || null))

const title = computed(() => (form.value ? `发起 ${form.value.title}` : '发起任务'))
const subtitle = computed(() => {
  const t = tpl.value
  if (!t) return ''
  // T5 属再生产轨道：**没有**采集频次余量这回事（配额模型是「预算型」）
  if ((t.lane || '') === REMAKE_TRACK) {
    const q = t.quota || {}
    return `${t.stage || ''} 阶段 · ${t.name} · ${REMAKE_TRACK_LABEL} · 预算 ${q.usd_used ?? 0}/${q.usd_limit ?? '–'} 美元 · 今日 GPU ${q.gpu_min_used ?? 0}/${q.gpu_min_limit_per_day ?? '–'} 分钟`
  }
  // R52（2026-11-24）：恢复态必须**明示**在续跑哪个 Run，否则用户看到
  // 「新建任务」按钮（resumed 时给它作为出口）会误以为这是一张新建表单。
  // Run #91 拉片失败后实测：弹层 resume 到 N7 步，但标题栏只有「新建任务」，
  // 没有任何「正在续跑 Run #91」的提示 → 被读成「显示为新任务」。
  const base = `${t.stage || ''} 阶段 · ${t.name} · 本周余量 ${t.quota?.remaining ?? '–'} 次`
  if (!flow.resumed || !flow.run) return base
  const tid = String((flow.run.params || {}).task_id || '')
  const n7 = flow.run.n7 || {}
  // R53：N7 状态直接透出（拉片失败 / 可提交正式卡 / 已产出…），
  // 让发起页与 N7 面板显示同一个状态，不再各说各话。
  const mark = n7.status ? ` ｜ N7 ${n7.status}` : ''
  return `${base} ｜ 续跑 Run #${flow.run.id}${tid ? ' · ' + tid : ''}${mark}`
})

/**
 * ② 台账步骤的「已保存参数回显」——直接取自 Run.params（Run 是权威值），
 * 不从表单反推，保证「回显 ≡ 已保存任务数据」。
 */
const echoedRows = computed(() => echoParams(flow.run))

function makeTaskId() {
  const d = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  const t = tpl.value || {}
  return `${t.key}-${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}`
}

/** 打开时初始化 / 复用上下文。 */
watch(
  () => [props.visible, props.taskKey],
  async ([vis, key]) => {
    if (!vis || !key) return
    err.value = ''
    okMsg.value = ''
    exclHits.value = []
    exclAck.value = false
    loadExclusions()
    const tplObj = (store.tasks || []).find((x) => x.key === key)
    const formDef = TRIGGER_FORMS[key]
    if (!tplObj || !formDef) {
      // 平台侧尚未接入的任务：给出与原页面一致的提示，不进入流程
      err.value =
        '该任务平台侧尚未接入（页面仅支持 T1 关键词扫榜 / T3 单条深挖；T2/T4 业务已实测，变体随 M2/M3 适配器开放）'
      return
    }
    // ① 复用既有上下文（弹窗关过再开 → 表单与步骤原样保留）
    if (flow.tpl && flow.tpl.key === key) {
      newRunVisible.value = flow.resumed
      return
    }
    // ② 尝试从服务端恢复进行中的任务
    const resumed = key === 'T5' ? null : tryResumeRun(key, tplObj, formDef)
    if (resumed) {
      Object.assign(flow, resumed)
      // 回显：把服务端**已保存**的参数灌回表单，保证「回显 ≡ 已保存数据」，
      // 而不是给一张空白表单让用户以为之前的参数丢了。
      resetFormValues(formDef)
      Object.assign(formValues, valuesFromRun(flow.run, formDef.fields))
      newRunVisible.value = true
      // 恢复态若停在第④步（采集进行中或已完成）→ 必须补启动进度轮询。
      // 旧实现只在 startN3() 里启动轮询，页面一刷新按钮就永远卡在
      // 「采集中…」且禁用，用户看到采集早已完成却点不了「接受产物」。
      // 这里只读轮询 /collect-status，**不发起任何写请求**。
      if (flow.step === 3) {
        collectState.visible = true
        startCollectWatch()
      }
    } else {
      Object.assign(flow, { tpl: tplObj, form: formDef, run: null, step: 0, values: {}, resumed: false })
      newRunVisible.value = false
      resetFormValues(formDef)
    }
    // ③ T5（R 轨道）：断点续跑——定位到 R 链**当前节点**所在的那一步
    if (key === 'T5') {
      track.value = REMAKE_TRACK
      await resumeRemakeRun()
    }
  },
  { immediate: true },
)

/**
 * 重置表单值。
 *
 * 两类字段都要**落到 value 上**（表单初值），不能只放 placeholder：
 *   - 采集参数（keywords / planned_*）：来自字段定义的 value 或已保存 Run；
 *   - 台账参数（task_id / purpose / account）：来自 ledgerDefaults()。
 *
 * 归档版原始实现是 `<input id="fld-task_id" value="${esc(p.task_id||makeTaskId(ctx))}">`，
 * Vue 移植时错译成 `:placeholder` → 任务 ID 恒为空 → ② 步骤必然卡在
 * 「任务 ID 不能为空」，流程无法继续。
 */
function resetFormValues(formDef) {
  for (const k of Object.keys(formValues)) delete formValues[k]
  for (const f of formDef.fields) formValues[f.key] = f.value ?? ''
  Object.assign(formValues, ledgerDefaults({ tpl: tpl.value, run: flow.run, taskId: makeTaskId() }))
  demoChecked.value = false
}

/**
 * 从服务端恢复**当前未完成任务**（页面刷新后重开弹层也能回到原步骤）。
 *
 * 联调修复（T1-21）：原实现只认 `status === 'RUNNING'`，于是
 *   - 「采集链已完成、N5 派生未做」的 Run（status=DONE，N5=PENDING）**不在候选里**；
 *   - 弹层会退而恢复更早的、早已卡死的旧 Run（例：T1-20261110-哈利波特AI二创）。
 * 现在候选口径 =「同一任务前缀 **且** 任务尚未完成」，取**最新**一个：
 *   - 未完成 = Run 仍 RUNNING，或 N5 节点尚未 DONE；
 *   - N5 是占位节点、从未 DONE，故采集链跑完的任务自然落在「未完成」里。
 *
 * 步骤映射（steps 下标）：1=N0 台账登记 / 2=N3 启动采集 / 3=执行与收产物 /
 * 4=N4 产物登记 / 5=N5 派生指标与候选清单。
 */
/**
 * 按 Run **当前实况**计算流程应停在哪一步（steps 下标）。
 *
 * 2026-11-24 抽取（修复「发起页 N6 步置灰」）：旧实现只在弹层打开时算一次
 * `flow.step`，之后用户去 Run 列表完成选片/深挖/拉片，本弹层的当前步仍停在
 * 打开时的位置——N6/N7 步永远置灰（显示为普通数字而非高亮「当前步」）。
 * 现在抽成纯函数，打开时与实况变化时都走同一份判定。
 *
 * 步骤映射（steps 下标）：1=N0 台账登记 / 2=N3 启动采集 / 3=执行与收产物 /
 * 4=N4 产物登记 / 5=N5 派生指标与候选清单 / 6=N6 单条深挖 / 7=N7 拉片表与 brief。
 */
function resumeStepForRun(run) {
  if (!run) return 0
  const st = (k) => nodeStatusOf(run, k)
  if (st('N0') !== 'DONE') return 1                             // N0 台账登记
  if (st('N3') === 'RUNNING') return 3                          // 采集中
  if (st('N3') === 'DONE' && st('N4') !== 'DONE') return 3      // 待接受产物
  if (st('N4') === 'DONE' && st('N5') !== 'DONE') {
    // 采集链已闭环。后续步的当前步定位：
    //   已选片 + N7 已有草稿/正式卡 → N7 步；否则已选片 → N6 步；未选片 → N5 选片步。
    const picked = String((run.params || {}).selected_aweme_id || '').trim()
    const n7 = run.n7 || {}
    // R53：与 n7Reached 用同一份状态表——「可提交正式卡 / 拉片失败」也属于
    // 「已经走到 N7」，必须落在 N7 步，否则发起页会退回 N6 步或新建任务页。
    const n7Ready = N7_STATUSES.includes(n7.status)
    // 已选片 → N6 步（N5 步占一位，故 +1）；已选片且 N7 就绪 → N7 步；
    // 未选片 → N5 选片步本身（N5 是占位节点恒 PENDING，占下标 FLOW_STEPS.length）。
    if (picked && n7Ready) {
      // R55：N8 台账步（未回填 → 停在 N8 步等用户回填；已回填 → 仍停在 N8 步回看）
      const n8 = run.n8 || {}
      const n8Done = n8.has_receipt === true || st('N8') === 'DONE'
      const base = FLOW_STEPS.length + (st('N5') !== 'DONE' ? 1 : 0) + 1
      return n8Done ? base + 1 : base
    }
    if (picked) return FLOW_STEPS.length + (st('N5') !== 'DONE' ? 1 : 0)
    return FLOW_STEPS.length
  }
  if (st('N3') === 'DONE') return 4                             // N4 产物登记（闭环）
  return 2                                                      // N3 启动采集（含 BLOCKED/FAILED）
}

/**
 * 流程步随 Run **实况**前进（2026-11-24 修「发起页 N6 步置灰」）。
 *
 * `flow.step` 此前只在弹层打开时定一次；用户在 Run 列表完成选片/深挖/拉片后，
 * 本弹层仍停在打开时的位置，N6/N7 步因此置灰（与 Run 列表状态不同步）。
 * 这里监听 liveRun（store 5s 轮询会替换 runs 数组引用），按同一判定函数
 * **只前进不回退**地更新当前步——绝不把用户已看到的进度往回拉。
 */
watch(liveRun, (r) => {
  if (!r || !flow.run || r.id !== flow.run.id || !flow.resumed) return
  const target = resumeStepForRun(r)
  // 只在「采集链之后的后续步」（N5/N6/N7，下标 ≥ FLOW_STEPS.length）内前进：
  // 采集五步由用户动作驱动（启动/收产物等），不抢；第 4 步「闭环确认」画面
  // 也必须保留给用户读完——否则刚点完「接受产物」就被拽走。
  if (target > flow.step
      && target >= FLOW_STEPS.length
      && flow.step >= FLOW_STEPS.length) {
    flow.step = target
  }
})

function tryResumeRun(taskKey, tplObj, formDef) {
  const prefix = taskKey + '-'
  const cand = (store.runs || [])
    .filter(
      (r) =>
        r.params?.task_id &&
        String(r.params.task_id).startsWith(prefix) &&
        // R55：可恢复 = 未完成 **或** 已完成但同前缀（回看态）。
        // 之前只用 isTaskUnfinished → 任务完成后弹层回落成「新建任务」页。
        isTaskRecoverable(r),
    )
    .sort((a, b) => b.id - a.id)
  if (!cand.length) return null
  const run = cand[0]
  return { tpl: tplObj, form: formDef, run, step: resumeStepForRun(run),
           values: {}, resumed: true }
}

/**
 * 任务是否「尚未完成」。
 *
 * 判据（2026-11-14 修）：此前只看 N5 是否 DONE，而 **N5 是占位节点、平台从不
 * 驱动它、恒为 PENDING** → 任何已闭环的任务都被判成「未完成」，
 * 每次打开发起页都 resume 到 N6 步（看起来像"卡在 N6"）。
 * 现在按**链路实际进度**判定：采集中 / 未选片 / N6 未产出 / N7 未产出 → 未完成。
 */
function isTaskUnfinished(run) {
  if (run.status === 'RUNNING') return true
  if (nodeStatusOf(run, 'N4') !== 'DONE') return true
  const picked = String((run.params || {}).selected_aweme_id || '').trim()
  if (!picked) return true                        // 还没选片 → 未完成
  const n6 = run.n6 || {}
  if (!n6.available) return true                  // 深挖未产出 → 未完成
  const n7 = run.n7 || {}
  if (n7.status !== '已产出') return true         // 拉片未完成 → 未完成
  return false
}

/**
 * R55（2026-11-25）：任务**完成后**重开发起页，仍须恢复该 Run 的节点展示。
 *
 * 事故：Run #91（T1-20261123-持械入宋）在 N4.5→N5→N6→N7→N8 全部完成后，
 * `isTaskUnfinished` 返回 false → `tryResumeRun` 不恢复 → 弹层开成
 * **「新建任务」页**（第①步空表单），用户看到的是「又要从头扫一遍」，
 * 而 Run #91 的 N7/N8 节点状态、台账回填入口**全部消失**。
 *
 * 用户要求：**除非明确点「新建任务」，否则不得切换、清空或替换为新任务节点。**
 *
 * 修复：把「是否可恢复」从「是否未完成」里拆出来——
 *   · `isTaskUnfinished` 保持原义（决定步骤条停在第几步、走不走「未完成」态）；
 *   · 新增 `isTaskRecoverable`：只要**这个任务前缀下有 Run**，就可恢复并展示
 *     它的节点与产物状态——包括已完成的任务（回看态）。
 *   · 「新建任务」按钮保留为**显式出口**，只有用户点了才切走（`startNewRun`）。
 */
function isTaskRecoverable(run) {
  if (!run) return false
  if (!run.params?.task_id) return false
  if (String(run.params.task_id).startsWith('T1-')) return true
  return isTaskUnfinished(run)
}

/**
 * R53（2026-11-25）：拉片**失败**时也算「未完成」——已由上面的
 * `n7.status !== '已产出'` 覆盖（「拉片失败」「可提交正式卡」「草稿待人审」
 * 都不是「已产出」）。此处补一条显式说明，避免后续有人误加白名单。
 */

function startNewRun() {
  Object.assign(flow, { tpl: tpl.value, form: TRIGGER_FORMS[props.taskKey], run: null, step: 0, values: {}, resumed: false })
  newRunVisible.value = false
  resetFormValues(TRIGGER_FORMS[props.taskKey])
}

/* ---------------------------------------------------------------- T5 · R 轨道 */

/** 停止 R 链轮询。 */
function stopRemakeWatch() {
  if (remakeTimer) {
    clearInterval(remakeTimer)
    remakeTimer = null
  }
}

/** 拉一次 R 链状态（只读）。 */
async function refreshRemake() {
  if (remakeRunId.value == null) return
  const d = await get(`/runs/${remakeRunId.value}/remake/status`, `remakeStatus:${remakeRunId.value}`)
  if (d) remakeStatus.value = d
}

/** R 链状态轮询（5 秒，与工作台同节奏）。 */
function startRemakeWatch() {
  stopRemakeWatch()
  remakeTimer = setInterval(refreshRemake, 5000)
}

/**
 * 断点续跑：找到**最近一条 R 链 Run**，把步骤定位到它当前所在的节点。
 *
 * 判据是后端给的节点状态（第一个还没 DONE 的节点）——**前端不自己判断**。
 */
async function resumeRemakeRun() {
  const cand = (store.runs || []).filter(isRemakeRun).sort((a, b) => b.id - a.id)
  const run = cand[0]
  if (!run) {
    remakeRunId.value = null
    remakeStatus.value = null
    flow.step = 0
    return
  }
  remakeRunId.value = run.id
  await refreshRemake()
  const nodes = (remakeStatus.value && remakeStatus.value.nodes) || []
  flow.step = remakeStepIndexForNodes(nodes)
  startRemakeWatch()
}

/** 发起复刻 Run（后端拒绝时显示**服务端原因码**）。 */
async function createRemakeRun() {
  remakeErr.value = ''
  remakeErrCode.value = ''
  const src = String(formValues.source_path ?? '').trim()
  if (!src) {
    remakeErr.value = '请填写源视频路径'
    return
  }
  remakeBusy.value = true
  const r = await post('/runs/remake/create', {
    pipeline_key: REMAKE_PIPELINE_KEY,
    params: {
      source_path: src,
      breakdown_path: String(formValues.breakdown_path ?? '').trim(),
      material_class: formValues.material_class || 'own',
      route: formValues.route || 'visual',
    },
  })
  remakeBusy.value = false
  if (!r || r.blocked) {
    remakeErrCode.value = (r && r.reason_code) || 'backend_unreachable'
    remakeErr.value = (r && (r.reason_text || r.detail)) || '发起失败（后端不可达）'
    return
  }
  remakeRunId.value = r.run ? r.run.id : null
  // 方案 A（2026-11-26）：与 T5TaskCard 同一口径——建 Run 后启动后端自动编排，
  // 两个入口不得漂移（各自只点一次，后续由后端推进）。
  if (remakeRunId.value != null) {
    const orch = await post(`/runs/${remakeRunId.value}/remake/orchestrate/start`, {})
    if (!orch || orch.blocked) {
      remakeErrCode.value = (orch && orch.reason_code) || 'orchestrate_failed'
      remakeErr.value = (orch && (orch.reason_text || orch.detail))
        || 'Run 已建立，但自动编排未启动（可手动启动节点）'
    }
  }
  await refreshRemake()
  startRemakeWatch()
  flow.step = 1
}

/** 启动某个 R 链节点（能否启动、为何被拦，全部由后端判）。 */
async function startRemakeNode(nodeKey) {
  if (remakeRunId.value == null) return
  remakeBusy.value = true
  remakeErr.value = ''
  remakeErrCode.value = ''
  const r = await post(`/runs/${remakeRunId.value}/remake/nodes/${nodeKey}/start`, {})
  remakeBusy.value = false
  if (!r || r.blocked) {
    remakeErrCode.value = (r && r.reason_code) || 'backend_unreachable'
    remakeErr.value = (r && (r.reason_text || r.detail)) || '启动失败（后端不可达）'
    await refreshRemake()
    return
  }
  await refreshRemake()
}

/** 轨道切换（发起页的轨道选择）。 */
function selectTrack(t) {
  track.value = t
  showTrackPicker.value = true
  err.value = ''
}

/** 选中某张任务卡 → 切到那条任务的触发流。 */
function selectTask(key) {
  const tplObj = (store.tasks || []).find((x) => x.key === key)
  const formDef = TRIGGER_FORMS[key]
  if (!tplObj || !formDef) {
    err.value = '该任务平台侧尚未接入'
    return
  }
  track.value = (tplObj.lane || COLLECT_TRACK) === REMAKE_TRACK ? REMAKE_TRACK : COLLECT_TRACK
  showTrackPicker.value = false
  err.value = ''
  okMsg.value = ''
  Object.assign(flow, { tpl: tplObj, form: formDef, run: null, step: 0, values: {}, resumed: false })
  newRunVisible.value = false
  resetFormValues(formDef)
  if (key === 'T5') resumeRemakeRun()
}

// ---------------------------------------------------------------- 各步动作

async function confirmParams() {
  err.value = ''
  // 校验 + 归一化：keywords 以**切分后的数组**为准（切分后为空＝无效参数），
  // number 字段做范围校验。任何一项不过就地提示并**阻止提交**，不发请求。
  const { ok, error, values } = validateParams(form.value.fields, formValues, {
    mode: form.value.mode,
  })
  if (!ok) {
    err.value = error
    return
  }
  // 排除词拦截（最终方案 v1.0 §一③）：命中已登记技术测试词 → 警示 + 显式确认
  if (form.value.mode === 'search') {
    const kws = values.keywords || []
    const hits = kws.filter((k) => exclusionKeywords.value.includes(k))
    if (hits.length && !exclAck.value) {
      err.value = ''
      exclHits.value = hits
      return
    }
    exclHits.value = []
  }
  const params = buildRunParams({
    tpl: tpl.value,
    mode: form.value.mode,
    values,
    taskId: makeTaskId(),
    demo: demoChecked.value,
  })
  confirmBusy.value = true
  const r = await post('/runs/create', { stage: tpl.value.stage || 'P0', params })
  confirmBusy.value = false
  if (!r) {
    err.value = '创建失败：后端不可达'
    return
  }
  flow.run = r
  flow.step = 1
}

async function registerLedger() {
  err.value = ''
  const payload = {
    run_id: flow.run.id,
    task_id: String(formValues.task_id ?? '').trim(),
    platform: tpl.value.platform,
    mode: form.value.mode,
    query:
      form.value.mode === 'search'
        ? (flow.run.params.keywords || []).join(',')
        : flow.run.params.specified_ids || '',
    planned_count: flow.run.params.planned_count || 1,
    planned_minutes: flow.run.params.planned_minutes || 10,
    purpose: String(formValues.purpose ?? '').trim() || tpl.value.name,
    account: String(formValues.account ?? '').trim() || 'socks-A',
  }
  if (!payload.task_id) {
    err.value = '任务 ID 不能为空'
    return
  }
  n0Busy.value = true
  const r = await post('/ledger/intent', payload)
  n0Busy.value = false
  if (!r || r.blocked) {
    err.value = '登记失败：' + ((r && (r.reason_text || r.detail)) || '后端不可达')
    return
  }
  // 用户填的 id 即权威值——同步到 Run 侧，保证后续展示与台账一致
  flow.run.params.task_id = r.run_task_id || payload.task_id
  flow.step = 2
}

async function startN3() {
  err.value = ''
  n3StartBusy.value = true
  const r = await post(`/runs/${flow.run.id}/nodes/N3/start`, { semi_managed: true })
  n3StartBusy.value = false
  if (!r) {
    err.value = '启动失败：后端不可达'
    return
  }
  if (!r.blocked) {
    flow.n3start = r
    flow.step = 3
    startCollectWatch()
    return
  }
  const code = r.reason_code || ''
  if (r.qr_required || code === 'login_expired') {
    err.value =
      '⚠️ 登录态已失效：平台已自动打开抖音登录页。' +
      '请在调试浏览器窗口用【小号】扫码登录，完成后会自动继续，无需点任何按钮。'
    waitForLogin()
    return
  }
  if (['browser_launch_timeout', 'browser_launch_failed', 'browser_no_chrome', 'browser_down'].includes(code)) {
    err.value =
      '⚠️ 调试浏览器未就绪：' +
      (r.reason_text || '') +
      (code === 'browser_launch_timeout' ? '　可再次点「启动 N3 采集」重试。' : '')
    return
  }
  err.value = `已拦截（${code}）：${r.reason_text || ''}`
}

/** 扫码等待：登录态恢复后自动继续启动采集。 */
function waitForLogin() {
  stopLoginPoll()
  let tick = 0
  loginTimer = setInterval(async () => {
    tick++
    const s = await get('/browser/login-check', 'loginCheck')
    if (s && s.login_ok === true) {
      stopLoginPoll()
      err.value = '✅ 登录态已恢复，正在继续启动采集…'
      startN3()
    } else if (tick >= 150) {
      stopLoginPoll()
      err.value = '等待扫码超时（5 分钟）。可重新点「启动 N3 采集」，平台会再次拉起并打开登录页。'
    }
  }, 2000)
}

function stopLoginPoll() {
  if (loginTimer) {
    clearInterval(loginTimer)
    loginTimer = null
  }
}

/** 采集进度感知：完成 → 按钮由灰转蓝（可点「接受产物」）。 */
function startCollectWatch() {
  stopCollectWatch()
  collectState.visible = true
  collectState.btnDisabled = true
  collectState.btnText = '采集中…'
  collectState.stopHidden = false
  collectState.hint = '　完成后按钮会自动亮起，点击即接受产物并进入下一步'
  const tick = async () => {
    const st = await get(`/runs/${flow.run.id}/collect-status`, 'collectStatus')
    if (!st) return
    // 落盘统计：每 3 个 tick 取一次（≈4.5s）——collect-preview 会重扫磁盘数行，
    // 采集期不必太频繁；采集结束后它就是按钮旁那个数的权威来源。
    previewTick += 1
    if (previewTick % 3 === 0) fetchCollectPreview()
    collectState.phase = st.phase || st.progress?.phase || 'starting'
    collectState.progress = st.progress || {}
    if (st.phase === 'done') {
      stopCollectWatch()
      collectState.btnDisabled = false
      collectState.btnText = '收集完成，接受产物'
      collectState.stopHidden = true
      collectState.hint = '　采集已完成，点击按钮接受产物并进入下一步'
      fetchCollectPreview()
    } else if (st.phase === 'failed') {
      stopCollectWatch()
      collectState.btnDisabled = true
      collectState.btnText = '采集失败'
      collectState.stopHidden = true
      collectState.hint = '　' + (st.error || '采集失败，可重新点「启动 N3 采集」')
      err.value = '采集失败：' + (st.error || '未知原因')
    } else if (st.phase === 'stopped') {
      stopCollectWatch()
      collectState.btnDisabled = true
      collectState.btnText = '已停止'
      collectState.stopHidden = true
      collectState.hint = '　采集已停止，可重新点「启动 N3 采集」'
    }
  }
  tick()
  collectTimer = setInterval(tick, 1500)
}

function stopCollectWatch() {
  if (collectTimer) {
    clearInterval(collectTimer)
    collectTimer = null
  }
}

async function acceptArtifacts() {
  err.value = ''
  collectState.btnDisabled = true
  collectState.btnText = '正在接受产物…'
  const r = await post(`/runs/${flow.run.id}/nodes/N3/collect`, {})
  if (!r) {
    err.value = '收产物失败：后端不可达'
    collectState.btnDisabled = false
    collectState.btnText = '收集完成，接受产物'
    return
  }
  if (r.collected === false) {
    err.value = `未收到产物：${r.detail || (r.node && r.node.reason_text) || ''}`
    collectState.btnDisabled = false
    collectState.btnText = '收集完成，接受产物'
    return
  }
  stopCollectWatch()
  flow.step = 4
}

async function stopCollect() {
  err.value = ''
  const r = await post(`/runs/${flow.run.id}/collect-stop`, {})
  stopCollectWatch()
  collectState.btnDisabled = true
  collectState.btnText = '已停止'
  collectState.hint = '　采集已停止；可重新点「启动 N3 采集」再跑一次'
  err.value = r && r.stopped ? '采集已停止。' : '采集未在运行，无需停止。'
}

function gotoRuns() {
  if (!flow.run || !flow.run.id) {
    err.value = '尚未创建任务，无可定位的 Run'
    return
  }
  emit('goto-run', flow.run.id)
}

/** 进度面板文案（与原页面 PHASE_TEXT 一致）。 */
const progressBits = computed(() => {
  const p = collectState.progress || {}
  const bits = []
  if (p.current_keyword) bits.push('当前关键词：' + p.current_keyword)
  if (p.pages && Object.keys(p.pages).length) {
    bits.push(
      '翻页：' +
        Object.entries(p.pages)
          .map(([k, v]) => `${k}→${v}页`)
          .join('，'),
    )
  }
  if (p.batch_total) bits.push(`批次 ${p.batch || 0}/${p.batch_total}`)
  // 落盘条数统一由「接受产物」按钮旁的 collect-stat 展示（collect-preview 的磁盘实况），
  // 这里只列产物文件名——避免同一个数字出现两处、口径却可能不一致。
  const files = Object.keys(p.files || {})
  if (files.length) bits.push('产物文件：' + files.join('、'))
  if (p.elapsed_sec != null) bits.push(`用时 ${p.elapsed_sec}s`)
  return bits
})
const progressHead = computed(() => PHASE_TEXT[collectState.phase] || collectState.phase)

onBeforeUnmount(() => {
  stopCollectWatch()
  stopLoginPoll()
  stopRemakeWatch()
})
</script>

<template>
  <div v-if="visible" id="modal" class="modal show" @click.self="emit('close')">
    <div class="box" role="dialog" aria-modal="true" :aria-label="title">
      <span class="close" id="modal-close" @click="emit('close')">×</span>
      <h3 id="m-title">{{ title }}</h3>
      <div class="muted" id="m-sub">
        {{ subtitle }}
        <button v-if="newRunVisible" id="btn-new-run" class="btn ghost sm" @click="startNewRun">
          新建任务
        </button>
      </div>

      <div id="m-body">
        <!-- 轨道选择（F2）：T5 与 T1–T4 并列；每张卡**明示所属轨道** -->
        <div class="trackbar" data-track-bar>
          <button class="tb" :class="{ on: track === COLLECT_TRACK }" data-track="C"
                  @click="selectTrack(COLLECT_TRACK)">
            {{ COLLECT_TRACK_LABEL }}
          </button>
          <button class="tb" :class="{ on: track === REMAKE_TRACK }" data-track="R"
                  @click="selectTrack(REMAKE_TRACK)">
            {{ REMAKE_TRACK_LABEL }}
          </button>
          <span v-if="showTrackPicker" class="muted tb-hint">选一条任务开始（卡片上的标签即所属轨道）</span>
        </div>

        <div v-if="showTrackPicker" class="trackpick" data-track-picker>
          <div v-for="t in trackCards" :key="t.key" class="tp" :data-task="t.key"
               @click="selectTask(t.key)">
            <span class="tkey">{{ t.key }}</span>
            <span class="tname">{{ t.name }}</span>
            <span class="rail" :class="t.lane === REMAKE_TRACK ? 'r' : 'c'">
              {{ t.track || t.lane_label || (t.lane === REMAKE_TRACK ? REMAKE_TRACK_LABEL : COLLECT_TRACK_LABEL) }}
            </span>
            <span class="muted stt">{{ t.status_text }}</span>
          </div>
          <div v-if="!trackCards.length" class="muted" style="font-size: 12px">
            该轨道暂无任务卡
          </div>
        </div>

        <div v-if="err && !form" class="ferr">{{ err }}</div>
        <div v-else class="flow">
          <!-- 已保存参数回显：取自 Run.params（Run 是权威值），不随步骤切换而消失 -->
          <div v-if="flow.run" class="param-echo" id="param-echo">
            <div class="pe-title">
              本次采集参数（已保存值）
              <span v-if="flow.run.params?.task_id" class="pe-task">
                · 当前任务 <b>{{ flow.run.params.task_id }}</b>（{{ flow.run.display_name || `Run #${flow.run.id}` }}）
              </span>
            </div>
            <div v-for="r in echoedRows" :key="r.k" class="pe-row">
              <span class="pe-k">{{ r.k }}</span><span class="pe-v">{{ r.v }}</span>
            </div>
          </div>
          <div
            v-for="(s, i) in steps"
            :key="s.key"
            class="fstep"
            :class="{ done: i < flow.step, cur: i === flow.step, 'n5-step': s.key === 'n5', 'n6-step': s.key === 'n6', 'n7-step': s.key === 'n7', 'n8-step': s.key === 'n8' }"
          >
            <span class="fnum">{{ i < flow.step ? '✓' : i + 1 }}</span>
            <div style="flex: 1">
              <div class="ftitle">{{ s.title }}</div>
              <div class="fdesc">{{ s.desc }}</div>

              <!-- ① 确认参数 -->
              <div v-if="i === flow.step && s.key === 'params'">
                <template v-for="f in form.fields" :key="f.key">
                  <label style="font-size: 12px; color: var(--muted)">
                    {{ f.label }}{{ f.required ? ' *' : '' }}
                  </label>
                  <input
                    :id="`fld-${f.key}`"
                    :type="f.type"
                    v-model="formValues[f.key]"
                    :placeholder="f.placeholder || ''"
                  />
                  <div class="muted" style="font-size: 11px">{{ f.hint || '' }}</div>
                </template>
                <label
                  style="font-size: 12px; color: var(--muted); display: flex; gap: 6px; align-items: center; margin-top: 10px"
                >
                  <input id="fld-demo" type="checkbox" v-model="demoChecked" style="width: auto" />
                  演示任务（跳过采集配额上限，仅演示模式开启时生效）
                </label>
                <div class="muted" style="font-size: 11px">
                  勾选后本任务不受「每周 ≤3 次 / 间隔 ≥24h / 单次条数与时长上限」限制；需服务端开启
                  PIPELINE_DEMO_MODE。生产任务请勿勾选。
                </div>
                <!-- 排除词警示（最终方案 v1.0 §一③）：命中已登记技术测试词，显式确认才放行 -->
                <div v-if="exclHits.length" class="excl-warn">
                  ⚠️ 关键词「{{ exclHits.join('」「') }}」已登记为技术测试词——
                  采集可以照跑，但这些词的结果<strong>不进入分析口径</strong>（源头剔除，报告不含）。
                  <label style="display: flex; gap: 6px; align-items: center; margin-top: 6px">
                    <input id="fld-excl-ack" type="checkbox" v-model="exclAck" style="width: auto" />
                    确认仍要用这些词采集
                  </label>
                </div>
                <div class="ferr" id="ferr">{{ err }}</div>
                <div class="faction">
                  <button id="btn-confirm" class="btn primary" :disabled="confirmBusy" @click="confirmParams">
                    {{ confirmBusy ? '创建中…' : '确认参数，创建 Run' }}
                  </button>
                </div>
              </div>

              <!-- ② N0 台账登记 -->
              <div v-else-if="i === flow.step && s.key === 'n0'">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px">
                  按「先登记再跑」铁律，这一步把本次采集写进台账（intent）。字段已按参数预填，确认即可。
                </div>
                <label style="font-size: 12px; color: var(--muted)">任务 ID</label>
                <input id="fld-task_id" type="text" v-model="formValues.task_id" :placeholder="makeTaskId()" />
                <div class="muted" style="font-size: 11px">
                  默认按「任务-日期-时刻」自动生成，可<strong>改成你习惯的编号</strong>（如
                  <code>T1-哈利波特</code>）便于记忆——登记后平台以你写的为准并全程沿用；全局唯一，重复会被拒。
                </div>
                <label style="font-size: 12px; color: var(--muted)">用途</label>
                <input id="fld-purpose" type="text" v-model="formValues.purpose" :placeholder="`${tpl?.name || ''}｜页面触发`" />
                <label style="font-size: 12px; color: var(--muted)">采集账号</label>
                <input id="fld-account" type="text" v-model="formValues.account" placeholder="socks-A" />
                <div class="ferr" id="ferr">{{ err }}</div>
                <div class="faction">
                  <button id="btn-n0" class="btn primary" :disabled="n0Busy" @click="registerLedger">
                    {{ n0Busy ? '登记中…' : '登记台账（intent）' }}
                  </button>
                </div>
              </div>

              <!-- ③ N3 启动采集 -->
              <div v-else-if="i === flow.step && s.key === 'n3start'">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px">
                  点「启动」后平台会先做浏览器与登录态预检（失效会拦截），通过后给你一份命令计划。
                </div>
                <div class="ferr" id="ferr">{{ err }}</div>
                <div class="faction">
                  <button id="btn-n3start" class="btn primary" :disabled="n3StartBusy" @click="startN3">
                    {{ n3StartBusy ? '正在启动…（自动拉起调试浏览器，最多约 25s）' : '启动 N3 采集' }}
                  </button>
                </div>
              </div>

              <!-- ④ 终端执行 + 收产物 -->
              <div v-else-if="i === flow.step && s.key === 'n3run'">
                <div id="n3run-area">
                  <div class="muted" style="font-size: 12px; margin-bottom: 6px">
                    平台已在服务端自动拉起调试浏览器并开始采集，页面实时反馈进度…
                  </div>
                  <div id="collect-progress" class="muted" style="font-size: 12px">
                    <div style="font-weight: 600">{{ progressHead }}</div>
                    <div v-if="progressBits.length" style="margin-top: 4px">
                      {{ progressBits.join(' · ') }}
                    </div>
                    <details v-if="collectState.progress?.log_tail" style="margin-top: 6px">
                      <summary class="muted" style="font-size: 11px; cursor: pointer">
                        爬虫日志（点击展开）
                      </summary>
                      <pre class="cmdline" style="white-space: pre-wrap; max-height: 160px; overflow: auto">
                        {{ collectState.progress.log_tail }}</pre
                      >
                    </details>
                  </div>
                  <div class="ferr" id="ferr">{{ err }}</div>
                  <div class="faction" style="display: block" id="collect-area">
                    <!-- 本次收集统计：紧邻「接受产物」按钮。
                         数字取自 GET /api/runs/{id}/collect-preview 的磁盘实况
                         （作品 + 评论合并计数），不是写死的。 -->
                    <div v-if="collectPreview.total > 0" class="collect-stat" id="collect-stat">
                      <span class="cs-main">已落盘 <b>{{ collectPreview.total }}</b> 条</span>
                      <span class="cs-split">（作品 {{ collectPreview.n_contents }} · 评论 {{ collectPreview.n_comments }}）</span>
                      <button class="btn sm ghost cs-more" id="btn-preview-collect" @click="previewVisible = true">
                        查看产物明细 →
                      </button>
                    </div>
                    <button id="btn-collect" class="btn primary" :disabled="collectState.btnDisabled" @click="acceptArtifacts">
                      {{ collectState.btnText }}
                    </button>
                    <button
                      id="btn-stop"
                      class="btn ghost"
                      style="margin-left: 8px"
                      v-show="!collectState.stopHidden"
                      @click="stopCollect"
                    >
                      停止采集
                    </button>
                    <span class="muted" style="font-size: 11px" id="collect-hint">{{ collectState.hint }}</span>
                  </div>
                  <div class="faction">
                    <button id="btn-goto-runs" class="btn sm" @click="gotoRuns">去 Run 列表查看 →</button>
                    <span class="muted" style="font-size: 11px">　查看节点状态与产物附件</span>
                  </div>
                </div>
              </div>

              <!-- ⑤ N4 产物登记 -->
              <div v-else-if="i === flow.step && s.key === 'n4'">
                <div class="fok">✓ 产物已登记，工作流闭环。</div>
                <div class="faction">
                  <button id="btn-goto-runs" class="btn sm" @click="gotoRuns">去 Run 列表查看产物附件 →</button>
                  <span class="muted" style="font-size: 11px">　下载采集到的文件</span>
                </div>
              </div>

              <!-- ⑥ N5 派生指标与候选清单（板式与 Run 列表共用 N5Strip · R49 两处同源） -->
              <div v-else-if="i === flow.step && s.key === 'n5'" class="n5-body">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px">
                  采集链已闭环。N5 从 N4.5 的分析结论排出「哪些作品值得进 N6 深挖」的候选清单——
                  口径与 N4.5 同源（复用同一套清洗与去重），不推进节点、不改口径。
                </div>
                <!-- N5Strip 自带「生成/重跑派生」动作：未产出时可点平台代跑，
                     已产出时可重跑；与 Run 列表同组件 → 两处状态天然同步。 -->
                <N5Strip :n5="n5Info" :run-id="flow.run?.id" @open="(id) => emit('open-n5', id)"
                          @done="(id) => emit('n5-done', id)" />
                <div v-if="n5Reason" class="n5-reason">⚠️ {{ n5Reason }}</div>
              </div>

              <!-- ⑦ N6 单条深挖（下载抽帧）：状态 + 说明 + 抽帧时间轴图 + 帧清单 -->
              <div v-else-if="i === flow.step && s.key === 'n6'" class="n6-body">
                <N6Panel :run-id="flow.run?.id" />
              </div>

              <!-- ⑧ N7 拉片表与生产 brief（阶段 3）：逐帧表单 + 正式卡与 brief -->
              <div v-else-if="i === flow.step && s.key === 'n7'" class="n7-body">
                <N7Panel :run-id="flow.run?.id" />
              </div>

              <!-- ⑨ N8 台账回填闭环（R55 接入）：预填 14 列 → 本人确认异常与备注 → 回填 -->
              <div v-else-if="i === flow.step && s.key === 'n8'" class="n8-body">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px">
                  采集链与生产链已闭环。N8 回填本次采集的条数、耗时、落地路径、脱敏与异常，
                  让这次采集**可复算**并计入周频次——与 N7 的 brief 是两条独立的收尾。
                </div>
                <N8LedgerPanel :run-id="flow.run?.id" @done="emit('updated')" />
              </div>

              <!-- ── R 轨道（T5 复刻）六步 ───────────────────────────────── -->
              <!-- ① R0 准备：源选择与授权（表单） -->
              <div v-else-if="i === flow.step && s.key === 'r0'" class="r-body" data-r-step="r0">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px">
                  用一条**既有视频**起一条复刻链。本阶段**不调用任何付费接口**。
                </div>
                <template v-for="f in form.fields" :key="f.key">
                  <label style="font-size: 12px; color: var(--muted)">
                    {{ f.label }}{{ f.required ? ' *' : '' }}
                  </label>
                  <select v-if="f.type === 'select'" v-model="formValues[f.key]" :data-t5-field="f.key">
                    <option v-for="o in f.options" :key="o.value" :value="o.value">{{ o.label }}</option>
                  </select>
                  <input
                    v-else
                    :id="`fld-t5-${f.key}`"
                    :type="f.type"
                    v-model="formValues[f.key]"
                    :placeholder="f.placeholder || ''"
                    :data-t5-field="f.key"
                  />
                  <div class="muted" style="font-size: 11px">{{ f.hint || '' }}</div>
                </template>
                <div v-if="remakeErr" class="ferr" data-remake-error>
                  ⚠️ <b>{{ remakeErrCode }}</b> · {{ remakeErr }}
                </div>
                <div class="faction">
                  <button class="btn primary" :disabled="remakeBusy" data-t5-start @click="createRemakeRun">
                    {{ remakeBusy ? '发起中…' : '发起复刻（R0 准备）' }}
                  </button>
                  <span v-if="remakeRunId" class="muted" style="font-size: 11px">
                    　{{ remakeRunLabel }}
                  </span>
                </div>
              </div>

              <!-- ②–⑥ R 链节点步：状态 / 原因码 / 完成度全部来自后端 -->
              <div v-else-if="i === flow.step && s.key.startsWith('r')" class="r-body"
                   :data-r-step="s.key">
                <div class="muted" style="font-size: 12px; margin-bottom: 6px">{{ s.desc }}</div>
                <div v-if="remakeErr" class="ferr" data-remake-error>
                  ⚠️ <b>{{ remakeErrCode }}</b> · {{ remakeErr }}
                </div>
                <div v-for="n in remakeStepNodes(s)" :key="n.node_key" class="rnode"
                     :data-node="n.node_key">
                  <span class="rk">{{ n.node_key }}</span>
                  <span class="rt">{{ n.title }}</span>
                  <span class="st" :class="n.status">{{ n.status }}</span>
                  <span v-if="n.reason_code" class="rc" :title="n.reason_text">
                    {{ n.reason_code }}
                  </span>
                  <button v-if="n.status !== 'DONE'" class="btn sm" :disabled="remakeBusy"
                          :data-start="n.node_key" @click="startRemakeNode(n.node_key)">
                    启动 {{ n.node_key }}
                  </button>
                </div>
                <div class="rmeta">
                  <RemakeCompletionBadge :completion="remakeStatus?.completion" />
                  <span v-if="remakeRunId" class="muted" style="font-size: 11px">
                    　R 链 Run#{{ remakeRunId }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 产物明细预览（只读）：不注册产物、不推进流程 -->
        <div v-if="previewVisible" class="pv-overlay" @click.self="previewVisible = false">
          <div class="pv-box" role="dialog" aria-modal="true" aria-label="产物明细预览">
            <div class="pv-head">
              <h4>本次采集产物明细</h4>
              <span class="pv-close" @click="previewVisible = false">×</span>
            </div>
            <ArtifactRowsPreview
              :preview="collectPreview"
              variant="collect"
              :run-id="flow.run?.id"
            />
            <p class="muted pv-note">
              只读预览：不会注册产物、不会触发「接受产物」、不会推进任务状态；封面/下载仅跳转到原始链接。
            </p>
          </div>
        </div>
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
.flow { display: flex; flex-direction: column; gap: 0; }
.fstep {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 10px 0;
  border-bottom: 1px dashed var(--line);
}
.fstep:last-child { border-bottom: none; }
.fnum {
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 700;
  background: var(--gray-bg);
  color: var(--gray);
}
.fstep.cur .fnum { background: var(--blue); color: #fff; }
.fstep.done .fnum { background: var(--green); color: #fff; }
.ftitle { font-weight: 600; }
.fdesc { font-size: 12px; color: var(--muted); }
.faction { margin-top: 8px; }
input {
  width: 100%;
  padding: 6px 9px;
  border: 1px solid var(--line);
  border-radius: 6px;
  font-size: 13px;
  font-family: inherit;
  margin: 3px 0;
}
.ferr { color: var(--red); font-size: 12px; margin-top: 4px; min-height: 16px; }
/* 已保存参数回显区：让用户在登记前看到「这次到底要采什么」 */
.param-echo {
  margin: 6px 0 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--gray-bg);
  border: 1px solid var(--line);
}
.pe-title { font-size: 11px; color: var(--muted); margin-bottom: 4px; }
.pe-task { color: var(--blue); }
.pe-task b { font-weight: 700; }
.pe-row { display: flex; gap: 8px; font-size: 12px; line-height: 1.8; }
.pe-k { color: var(--muted); flex: none; min-width: 84px; }
.pe-v { color: var(--text); word-break: break-all; }
.excl-warn {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--amber-bg);
  border: 1px solid var(--amber);
  color: var(--amber);
  font-size: 12px;
  line-height: 1.7;
}
.fok { color: var(--green); font-size: 12px; margin-top: 4px; }
/* 轨道选择条（F2）：T5 与 T1–T4 并列，卡片标签即所属轨道 */
.trackbar { display: flex; align-items: center; gap: 6px; margin-bottom: 8px; flex-wrap: wrap; }
.tb {
  font-size: 11.5px;
  padding: 2px 10px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--gray-bg);
  color: var(--gray);
  cursor: pointer;
}
.tb.on { border-color: var(--blue); color: var(--blue); background: var(--blue-bg); font-weight: 700; }
.tb-hint { font-size: 11px; }
.trackpick {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-bottom: 10px;
  padding: 8px;
  border: 1px dashed var(--line);
  border-radius: 8px;
}
.tp {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 5px 8px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: var(--bg);
  cursor: pointer;
}
.tp:hover { border-color: var(--blue); }
.tp .tkey { font-weight: 800; color: var(--blue); }
.tp .tname { font-weight: 600; }
.tp .stt { margin-left: auto; font-size: 11px; }
.rail {
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 9px;
  border: 1px solid var(--line);
}
.rail.c { color: var(--gray); background: var(--gray-bg); }
.rail.r { color: var(--purple); background: var(--purple-bg); border-color: var(--purple); }
/* R 轨道步骤体 */
.r-body { padding-top: 2px; display: flex; flex-direction: column; gap: 6px; }
.rnode {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 5px 8px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: var(--bg);
  flex-wrap: wrap;
}
.rnode .rk { font-weight: 800; color: var(--purple); }
.rnode .rt { flex: 1; min-width: 120px; }
.rnode .rc { font-size: 11px; color: var(--red); }
.rnode .st { font-size: 11px; color: var(--muted); }
.rmeta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
/* N5 派生指标与候选清单（步骤体内；琥珀条板式见 N5Strip.vue，与 Run 列表共用） */
.n5-body { padding-top: 2px; }
.n5-reason { margin-top: 8px; font-size: 12px; color: var(--amber); }
/* 「已落盘 N 条」统计块：紧邻「接受产物」按钮 */
.collect-stat {
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 6px;
  padding: 6px 10px;
  border-radius: 8px;
  background: var(--green-bg);
  border: 1px solid var(--green);
  font-size: 12px;
}
.cs-main { color: var(--green); font-weight: 600; }
.cs-main b { font-size: 15px; }
.cs-split { color: var(--muted); }
.cs-more { margin-left: auto; }
/* 产物明细预览层（只读） */
.pv-overlay {
  position: fixed;
  inset: 0;
  background: rgba(20, 18, 14, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 60;
  padding: 20px;
}
.pv-box {
  background: var(--card);
  border-radius: 12px;
  max-width: 1040px;
  width: 100%;
  max-height: 86vh;
  overflow: auto;
  padding: 16px 18px;
}
.pv-head { display: flex; align-items: center; margin-bottom: 8px; }
.pv-head h4 { font-size: 14px; font-weight: 700; }
.pv-close { margin-left: auto; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
.pv-note { font-size: 11px; margin-top: 8px; }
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
</style>
