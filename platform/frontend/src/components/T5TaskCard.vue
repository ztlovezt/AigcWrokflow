<script setup>
/**
 * T5TaskCard —— T5「视频复刻」任务卡（再生产轨道 R）。
 *
 * 归属纪律（v3 §9 P1.5 验收关注点）：
 *   - T5 与 T1–T4 **并列但不同轨**：卡片上明示「再生产轨道 R」，**不得**出现在
 *     「采集任务」语境里——所以本卡只挂在「创作生产」工作区，不进 TaskCardGrid；
 *   - T1–T4 的现有文案 / 入口 / 状态显示**零变化**（本卡不碰它们）；
 *   - **前端不做本地判定**（P1.5）：来源候选、可用性、三件套齐备度、缺口、
 *     阻断原因、下一步动作**全部**由后端返回，前端只呈现。
 *
 * L1 来源选择器（三态互斥，方案 §2.2）：
 *   ① 我的采集产物 —— 下拉选择，选中即自动带 brief_path（零手工抄路径）；
 *   ② 本地视频     —— 路径 + material_class（own / client / public）；
 *   ③ B 站链接     —— URL/BV 号 + 画质（**下载端点由 P-③ 另接**，此处仅骨架 +
 *                     「下载中 / 未下载」呈现位）。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { get, post } from '../api/client'

const emit = defineEmits(['started', 'brief-view'])

/** 服务三态的中文标签（与后端 service_registry 的三态一一对应）。 */
const STATE_LABEL = {
  ok: '就绪',
  failed: '不可用',
  not_configured: '未配置',
}
const STATE_CLS = { ok: 'ok', failed: 'bad', not_configured: 'warn' }

/** 三态来源选择器的态（互斥）。 */
const MODES = [
  { key: 'artifact', label: '我的采集产物', hint: 'T1/N6 已登记的视频 + 配套 brief' },
  { key: 'local', label: '本地视频', hint: '我方已有的视频文件' },
  { key: 'bili', label: 'B 站链接', hint: '从 B 站取素材（下载端点待接入）' },
]

const pipelineKey = 'remake.h3.local_to_api.v1'
const services = ref(null)
const loading = ref(false)
const err = ref('')
const errCode = ref('')

/** 态：'artifact' | 'local' | 'bili' */
const mode = ref('artifact')

/** 态①候选池（后端返回，**只呈现**）。 */
const candData = ref(null)
const candLoading = ref(false)
const candErr = ref('')
const selectedArtifactId = ref('')

/** 态②本地视频。 */
const localPath = ref('')
const localBreakdown = ref('')
const materialClass = ref('own')

/** 态③ B 站链接（骨架；下载端点待接入）。 */
const biliUrl = ref('')
const biliQuality = ref(64)
/** 下载呈现位：'not_downloaded' | 'downloading' | 'ready' | 'failed' */
const biliState = ref('not_downloaded')
const biliProgress = ref(0)
const biliNote = ref('')

async function loadServices() {
  const d = await get('/services', 'services')
  services.value = d || null
}

/** 候选池：后端枚举（已登记 Artifact）+ 三件套齐备度 + 溯源 + brief 覆盖报告。 */
async function loadCandidates() {
  candLoading.value = true
  candErr.value = ''
  const d = await get('/remake/sources/candidates', 'remakeSourceCandidates')
  candLoading.value = false
  if (!d || d.__error) {
    // **区分两种失败**（2026-11-26 实测踩到）：
    //   · 404 → 后端**没有这条路由**（多半是服务进程未重启、未加载新增路由）；
    //     说成「后端不可达」会把排查方向带偏——真相是 404，不是网络断。
    //   · 网络失败 → 真的是后端不可达。
    candErr.value = (d && d.__error)
      ? (d.reason_text || '后端无此路由（可能服务进程未重启）')
      : '候选列表读取失败（后端不可达）'
    candData.value = null
    return
  }
  candData.value = d
  // 默认选中第一条（有候选就选第一条，省一次点击）
  const rows = d.candidates || []
  if (rows.length && !rows.some((c) => String(c.artifact_id) === String(selectedArtifactId.value))) {
    selectedArtifactId.value = String(rows[0].artifact_id)
  }
}

onMounted(async () => {
  await loadServices()
  await loadCandidates()
  await refreshBackendReadiness()
})

/** 三件套齐备度的中文标签（来自后端；前端只排版）。 */
const READINESS_LABEL = {
  source: '源',
  brief: 'brief',
  breakdown: 'breakdown',
}

/** 当前选中候选（后端返回的原始对象，前端不做判定）。 */
const selectedCandidate = computed(() => {
  const rows = (candData.value && candData.value.candidates) || []
  return rows.find((c) => String(c.artifact_id) === String(selectedArtifactId.value)) || null
})

/** 本地视频态是否带了 brief（用户可手填 brief 路径）。 */
const localBriefPath = ref('')
const hasBriefLocal = computed(() => !!localBriefPath.value.trim())

/**
 * 当前态的齐备度视图（**全部来自后端**）。
 *
 * 纪律（v3 §11.1 / P1.5「前端不做本地判定」）：态① 的齐备度由候选端点直接带回；
 * 态②/态③ 由 `POST /api/remake/sources/readiness` 判定后带回——
 * **前端不自己算** breakdown 是否就绪（填了路径 ≠ 带 VLM 逐镜描述）。
 * 后端尚未返回时（请求在途），显示「判定中」而不是前端猜测。
 */
const backendReadiness = ref(null)
const readinessPending = ref(false)

async function refreshBackendReadiness() {
  if (mode.value === 'artifact') { backendReadiness.value = null; return }
  const kind = mode.value === 'local' ? 'local_file' : 'bilibili_url'
  readinessPending.value = true
  const r = await post('/remake/sources/readiness', {
    kind,
    source_path: localPath.value.trim(),
    breakdown_path: localBreakdown.value.trim(),
    brief_path: localBriefPath.value.trim(),
    material_class: materialClass.value,
    url_or_bvid: biliUrl.value.trim(),
    quality: biliQuality.value,
  })
  readinessPending.value = false
  backendReadiness.value = (r && r.readiness) ? r.readiness : null
}

const readiness = computed(() => {
  if (mode.value === 'artifact') {
    return (selectedCandidate.value && selectedCandidate.value.readiness) || null
  }
  if (readinessPending.value) {
    return { source: null, brief: null, breakdown: null, ready: false,
             missing: [], missing_labels: [], next_action: '后端判定中…' }
  }
  return backendReadiness.value
})

/** 本地视频态是否带了 brief（用户可手填 brief 路径）。 */
const localNextAction = computed(() => {
  const missing = []
  if (!localPath.value.trim()) missing.push('源视频')
  if (!hasBriefLocal.value) missing.push('brief（创作侧）')
  if (!localBreakdown.value.trim()) missing.push('breakdown（事实侧）')
  if (!missing.length) return '三件套齐备 → 可直接发起复刻 Run'
  return '缺 ' + missing.join(' / ') + ' → ' + (
    missing.includes('breakdown（事实侧）')
      ? '点「一键拆解」产出 breakdown.json'
      : '补齐后即可发起'
  )
})

/** 素材级别三值（后端给说明；前端只呈现）。 */
const materialClassOptions = computed(() => {
  const rows = (candData.value && candData.value.material_classes) || []
  if (rows.length) return rows
  return [{ value: 'own', label: '自有素材', note: '', egress: 'external_ok' }]
})
const materialClassNote = computed(() => {
  const row = materialClassOptions.value.find((m) => m.value === materialClass.value)
  return row ? row.note || '' : ''
})
const materialClassEgress = computed(() => {
  const row = materialClassOptions.value.find((m) => m.value === materialClass.value)
  return row ? row.egress || '' : ''
})

/** 当前态要落进 Run.params 的 source_path（选中候选即自动带出，零手工抄路径）。 */
const effectiveSourcePath = computed(() => {
  if (mode.value === 'artifact') {
    return (selectedCandidate.value && selectedCandidate.value.uri) || ''
  }
  if (mode.value === 'local') return localPath.value.trim()
  return ''   // 态③下载完成前没有本地源路径
})

/** 当前态要落进 Run.params 的 brief_path。 */
const effectiveBriefPath = computed(() => {
  if (mode.value === 'artifact') {
    return (selectedCandidate.value && selectedCandidate.value.brief_path) || ''
  }
  if (mode.value === 'local') return localBriefPath.value.trim()
  return ''
})

const effectiveBreakdownPath = computed(() => {
  if (mode.value === 'local') return localBreakdown.value.trim()
  return ''
})

/** 发起时的 material_class：态①用候选自己的；态②用用户所选；态③默认 public。 */
const effectiveMaterialClass = computed(() => {
  if (mode.value === 'artifact') {
    return (selectedCandidate.value && selectedCandidate.value.material_class) || 'public'
  }
  if (mode.value === 'local') return materialClass.value
  return 'public'
})

/** 态②/态③ 的输入变化 → 重新向后端要齐备度（前端不自己判断）。
 *  放在所有 ref 声明之后，避免 TDZ（Cannot access before initialization）。 */
watch(
  [mode, localPath, localBreakdown, localBriefPath, materialClass, biliUrl, biliQuality],
  () => { refreshBackendReadiness() },
)

/** 溯源信息（后端给的 origin；前端只呈现）。 */
const origin = computed(() => (selectedCandidate.value && selectedCandidate.value.origin) || null)

/** brief 覆盖报告摘要（后端给：coverage / lossy / missing）。
 *  **卡片里不放长报告**（267px 的卡片放不下），通过 emit 交给父组件的「来源详情」区呈现。 */
const briefView = computed(() => (selectedCandidate.value && selectedCandidate.value.brief) || null)

watch(briefView, (v) => { emit('brief-view', v) }, { immediate: true })

/** 覆盖报告是否折叠（**默认收起**——清单全文在右侧「来源详情」区默认展开；
 *  卡片上只留一行摘要，避免同一份清单出现两遍）。 */
const covOpen = ref(false)

/** 发起复刻 Run。source_path / brief_path 由后端给的候选**自动落位**。 */
async function start() {
  loading.value = true
  err.value = ''
  errCode.value = ''
  const params = {
    source_path: effectiveSourcePath.value,
    breakdown_path: effectiveBreakdownPath.value,
    material_class: effectiveMaterialClass.value,
  }
  const brief = effectiveBriefPath.value
  if (brief) params.brief_path = brief
  const r = await post('/runs/remake/create', {
    pipeline_key: pipelineKey,
    params,
  })
  loading.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '发起失败（后端不可达）'
    return
  }
  // 方案 A（2026-11-26）：一次点击 = 建 Run + 启动后端自动编排。
  // 编排是否推进、卡在哪一步，全部由后端判；前端不预判、不替人批准 N1。
  if (r.run && r.run.id) {
    const orch = await post(`/runs/${r.run.id}/remake/orchestrate/start`, {})
    if (!orch || orch.blocked) {
      errCode.value = (orch && orch.reason_code) || 'orchestrate_failed'
      err.value = (orch && (orch.reason_text || orch.detail))
        || 'Run 已建立，但自动编排未启动（可手动启动节点）'
    }
  }
  emit('started', r)
}

/** 态③：下载占位（端点未接入前只呈现「未下载 / 下载中」）。 */
function startBiliDownload() {
  if (!biliUrl.value.trim()) {
    biliState.value = 'failed'
    biliNote.value = '请先填 B 站链接或 BV 号'
    return
  }
  biliState.value = 'downloading'
  biliProgress.value = 0
  biliNote.value = '下载中…（下载端点待接入：POST /api/remake/sources/bili/download）'
}
</script>

<template>
  <div class="t5card" data-t5-card="T5">
    <!-- ① 卡头：与 T1 采集卡同一版式（T 编号 + 名称 + 轨道徽标 + 状态徽标） -->
    <div class="thead">
      <span class="tkey">T5</span>
      <span class="tname">视频复刻</span>
      <span class="rail" data-t5-rail="R">再生产轨道 R</span>
      <span class="spacer"></span>
      <!-- 状态徽标：与 T1 采集卡 .pill 同一形态（右上角 el-tag）——
           文案来自**后端给的齐备度**（前端不自己判定能不能发起）。 -->
      <el-tag
        class="pill"
        :class="readiness?.ready ? '' : 'pending'"
        :type="readiness?.ready ? 'success' : 'info'"
        size="small"
        effect="light"
        :data-t5-status="readiness?.ready ? 'ready' : 'pending'"
      >
        {{ readiness?.ready ? '可发起' : '待补齐' }}
      </el-tag>
    </div>

    <!-- ①b 卡头右侧的流程提示（与 T1 的 .qreset 同一位置/字号） -->
    <div class="qreset">
      既有素材 → 拆解 → 人工定稿 → 获批工作流 → 样片
    </div>

    <!-- ② 卡片描述（**纯文本**，不写 Markdown 标记——那在 DOM 里是字面量） -->
    <div class="tdesc">
      用一条既有视频（自有素材 / 参考片帧）起一条复刻链：拆解复核 → 单元划分 →
      资产就绪 → 提示词与工作流定稿 → 冻结执行方案。本阶段不调用任何付费接口。
    </div>

    <!-- ③ 服务四探针：三态（缺 Key / 服务不可达是环境前置，不是业务缺陷） -->
    <div class="probes" data-t5-probes>
      <span v-if="!services" class="muted" style="font-size: 12px">服务状态读取中…</span>
      <span
        v-for="s in (services?.services || [])"
        :key="s.name"
        class="probe"
        :class="STATE_CLS[s.state] || 'warn'"
        :title="s.detail + (s.remedy ? '｜' + s.remedy : '')"
      >
        {{ s.label }} · {{ STATE_LABEL[s.state] || s.state }}
      </span>
    </div>

    <!-- ④ L1 来源选择器（三态互斥，做成**分段按钮组**——与 T1 的入口层级一致） -->
    <div class="modes" data-t5-modes>
      <button
        v-for="m in MODES"
        :key="m.key"
        class="mode"
        :class="{ on: mode === m.key }"
        :data-t5-mode="m.key"
        :title="m.hint"
        @click="mode = m.key"
      >
        {{ m.label }}
      </button>
    </div>

    <!-- ⑤ 来源内容区（按态切换；容器带当前态名，便于定位与测试）
         —— **卡片内的紧凑版**：只留「选什么 + 缺什么」，不放长报告。
         详细报告（brief 覆盖报告全文、原始路径）在下方「来源详情」区呈现，
         避免把 267px 的卡片撑成一大列（与 T1 采集卡同一信息密度）。 -->
    <div class="mode-body" :data-t5-mode-body="mode" data-t5-mode-body>
      <!-- ① 我的采集产物 -->
      <template v-if="mode === 'artifact'">
        <label class="fld">
          <span>采集产物（已登记的视频 + 配套 brief）</span>
          <select v-model="selectedArtifactId" data-t5-candidate>
            <option v-if="candLoading" value="">候选读取中…</option>
            <option v-if="!candLoading && !(candData?.candidates || []).length" value="">
              （暂无已登记的采集产物）
            </option>
            <option
              v-for="c in (candData?.candidates || [])"
              :key="c.artifact_id"
              :value="String(c.artifact_id)"
              :title="`Run#${c.run_id} · ${c.uri}`"
            >
              {{ c.work_title || c.origin?.title || `Run#${c.run_id}` }}
              （源{{ c.readiness?.source ? '✓' : '✗' }}/brief{{ c.readiness?.brief ? '✓' : '✗' }}/bd{{ c.readiness?.breakdown ? '✓' : '✗' }}）
            </option>
          </select>
        </label>
        <div v-if="candErr" class="err" data-t5-cand-error>⚠️ {{ candErr }}</div>
        <!-- 摘要：作品名 + 源路径 + brief 路径 + 溯源（关键溯源事实必须在卡片上可见；
             覆盖报告全文在右侧「来源详情」区） -->
        <div v-if="selectedCandidate" class="picked" data-t5-picked>
          <div class="pk-line"><b>作品</b> {{ selectedCandidate.work_title || selectedCandidate.origin?.title || '—' }}</div>
          <div class="pk-line"><b>源</b> {{ selectedCandidate.uri }}</div>
          <div class="pk-line"><b>brief</b> {{ selectedCandidate.brief_path || '（无）' }}</div>
          <div class="pk-line" data-t5-origin>
            <b>溯源</b> T1 Run#{{ origin?.t1_run_id }} · {{ origin?.t1_task_id }} ·
            N7 #{{ origin?.n7_artifact_id }} · aweme {{ origin?.aweme_id }}
          </div>
        </div>
        <!-- 原创风险闸（高风险 brief 在**计划期**就要提示——不是冻结期才被拒）。
             这是护栏信号，必须留在卡片上（不能只放在详情区）。 -->
        <div
          v-if="briefView && briefView.original_risk && briefView.original_risk.blocking"
          class="risk"
          data-t5-risk
        >
          ⚠️ 原创风险闸 <b>BLOCKED</b>：等级 {{ briefView.original_risk.level }}，
          {{ briefView.original_risk.shot_stats?.shots_requiring_rewrite }} 镜需改写但缺证据
        </div>
        <!-- 覆盖报告：**折叠式**（卡片高度可控；清单全文在右侧「来源详情」区默认展开）——
             护栏信号（缺什么、有损）仍直接可见，清单本身不重复占版面。 -->
        <div v-if="briefView && briefView.available" class="cov" data-t5-brief-view>
          <button class="cov-toggle" data-t5-cov-toggle @click="covOpen = !covOpen">
            <span class="cov-arrow">{{ covOpen ? '▾' : '▸' }}</span>
            brief 覆盖 {{ briefView.coverage }} · 有损 {{ briefView.lossy ? '是' : '否' }} ·
            缺 {{ briefView.missing_count }} 项
          </button>
          <ul v-if="covOpen" class="bv-list">
            <li v-for="m in (briefView.missing || []).slice(0, 5)" :key="m.field">
              {{ m.title }}（{{ m.status }}）— {{ m.how_to_get || m.why }}
            </li>
          </ul>
        </div>
      </template>

      <!-- ② 本地视频 -->
      <template v-else-if="mode === 'local'">
        <label class="fld">
          <span>源视频（工作区相对路径）</span>
          <input v-model="localPath" data-t5-source placeholder="downloads/xxx.mp4" />
        </label>
        <label class="fld">
          <span>素材级别</span>
          <select v-model="materialClass" data-t5-material-class>
            <option v-for="m in materialClassOptions" :key="m.value" :value="m.value">
              {{ m.label }}（{{ m.value }}）
            </option>
          </select>
        </label>
        <label class="fld">
          <span>已有拆解（可留空）</span>
          <input v-model="localBreakdown" data-t5-breakdown placeholder="out/.../breakdown.json" />
        </label>
        <div class="muted" style="font-size: 11px" data-t5-egress-note>{{ materialClassNote }}</div>
      </template>

      <!-- ③ B 站链接（骨架；下载端点待接入） -->
      <template v-else>
        <label class="fld">
          <span>B 站链接 / BV 号</span>
          <input v-model="biliUrl" data-t5-bili-url placeholder="BV1xx…" />
        </label>
        <label class="fld">
          <span>画质</span>
          <select v-model="biliQuality" data-t5-bili-quality>
            <option :value="64">720P</option>
            <option :value="32">480P</option>
            <option :value="80">1080P</option>
            <option :value="116">1080P60</option>
          </select>
        </label>
        <div class="actions" style="margin-top: 2px">
          <button class="btn sm" data-t5-bili-download @click="startBiliDownload">
            {{ biliState === 'downloading' ? '下载中…' : '下载' }}
          </button>
          <span class="bili-state" :data-t5-bili-state="biliState">{{ biliState }}</span>
        </div>
        <div class="muted" style="font-size: 11px" data-t5-bili-note>
          {{ biliNote || '下载端点由 P-③ 接入；未下载前不能发起。' }}
        </div>
      </template>
    </div>

    <!-- ⑥ 三件套齐备度（**全部来自后端**：可用性 / 缺口 / 下一步动作） -->
    <div class="readiness" data-t5-readiness>
      <span class="rd-label">齐备度</span>
      <span
        v-for="k in ['source', 'brief', 'breakdown']"
        :key="k"
        class="rd-item"
        :class="readiness?.[k] ? 'ok' : 'no'"
        :data-t5-ready="k"
      >
        {{ READINESS_LABEL[k] }} {{ readiness?.[k] ? '✓' : '✗' }}
      </span>
      <span class="rd-next" data-t5-next-action>{{ readiness?.next_action || '' }}</span>
    </div>

    <!-- ⑧ CTA：与 T1 采集卡同一形态（整宽按钮 + `margin-top:auto` 贴底） -->
    <div class="tbtn" data-t5-start
         :class="{ disabled: loading || !readiness?.source }"
         :title="readiness?.next_action || '选择来源后发起复刻'"
         @click="start">
      {{ loading ? '发起中…' : '▶ 发起视频复刻' }}
    </div>
    <span v-if="err" class="err" data-t5-error>
      ⚠️ <b>{{ errCode }}</b> · {{ err }}
    </span>
  </div>
</template>

<style scoped>
/* ============================================================================
   T5 卡片版式：**与 T1 采集卡（TaskCardGrid）同一套视觉**——
   同一网格容器、同一卡片边框/圆角/内距、同一卡头层级（T 编号 + 名称 + 徽标）、
   同一 CTA 形态（整宽按钮贴底）、同一语义色板。
   与 T1 的唯一差别是轨道徽标（紫系）——T5 不是采集任务，红线不许混轨。
   ============================================================================ */
.t5card {
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 13px 14px;
  background: var(--card);
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  height: 100%;   /* 网格等高时 CTA 的 margin-top:auto 才真正贴底 */
}
.thead { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.tkey { font-weight: 800; font-size: 15px; color: var(--purple); }
.tname { font-weight: 600; }
/* 轨道标识：T5 唯一的「新 UI 语言」——明示它不是采集任务 */
.rail {
  font-size: 11px;
  font-weight: 700;
  color: var(--purple);
  background: var(--purple-bg);
  border: 1px solid var(--purple);
  border-radius: 10px;
  padding: 1px 8px;
}
.spacer { flex: 1; }
.tdesc { font-size: 12px; color: var(--muted); min-height: 32px; }
/* 状态徽标：与 T1 采集卡 .pill 同一形态 */
.pill {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--green-bg);
  color: var(--green);
  font-weight: 600;
}
.pill.pending { background: var(--gray-bg); color: var(--gray); }
/* 流程提示：与 T1 采集卡 .qreset 同一位置/字号 */
.qreset { font-size: 11px; color: var(--muted); }
.probes { display: flex; gap: 6px; flex-wrap: wrap; }
.probe {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--gray-bg);
  color: var(--gray);
  cursor: help;
}
.probe.ok { background: var(--green-bg); color: var(--green); border-color: var(--green); }
.probe.warn { background: var(--amber-bg); color: var(--amber); border-color: var(--amber); }
.probe.bad { background: var(--red-bg); color: var(--red); border-color: var(--red); }

/* ── L1 来源选择器（分段按钮组） ── */
.modes { display: flex; gap: 6px; flex-wrap: wrap; }
.mode {
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 6px;
  border: 1px solid var(--line);
  background: var(--gray-bg);
  color: var(--gray);
  cursor: pointer;
  font-family: inherit;
}
.mode.on {
  background: var(--purple-bg);
  color: var(--purple);
  border-color: var(--purple);
  font-weight: 700;
}
.mode-body { display: flex; gap: 10px; flex-wrap: wrap; align-items: flex-start; }
.picked {
  flex: 1 1 100%;
  border: 1px dashed var(--line);
  border-radius: 6px;
  padding: 6px 9px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.pk-line { font-size: 11.5px; color: var(--muted); word-break: break-all; }
.pk-line b { color: var(--text, inherit); margin-right: 4px; }
/* 覆盖报告：一行可展开摘要（全文在右侧「来源详情」区） */
.cov { display: flex; flex-direction: column; gap: 3px; }
.cov-toggle {
  font-size: 11px;
  color: var(--muted);
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
}
.cov-toggle:hover { color: var(--blue); }
.cov-arrow { display: inline-block; width: 10px; }
.bv-list { margin: 0; padding-left: 18px; font-size: 11px; color: var(--muted); }
.bv-list li { margin: 1px 0; }
.risk {
  font-size: 11.5px;
  color: var(--red);
  background: var(--red-bg);
  border: 1px solid var(--red);
  border-radius: 6px;
  padding: 5px 8px;
}
.risk {
  font-size: 11.5px;
  color: var(--red);
  background: var(--red-bg);
  border: 1px solid var(--red);
  border-radius: 6px;
  padding: 5px 8px;
}
.bili-state { font-size: 11px; color: var(--muted); }

/* ── 齐备度 ── */
.readiness {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  border-top: 1px solid var(--line);
  padding-top: 7px;
}
.rd-label { font-size: 11px; color: var(--muted); }
.rd-item {
  font-size: 11.5px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid var(--line);
}
.rd-item.ok { background: var(--green-bg); color: var(--green); border-color: var(--green); }
.rd-item.no { background: var(--red-bg); color: var(--red); border-color: var(--red); }
.rd-next { font-size: 11.5px; color: var(--muted); flex: 1 1 100%; }

/* ── brief 覆盖报告 ── */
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

.form { display: flex; gap: 10px; flex-wrap: wrap; }
.fld { display: flex; flex-direction: column; gap: 3px; flex: 1; min-width: 220px; }
.fld span { font-size: 11px; color: var(--muted); }
.fld input, .fld select {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
  background: var(--bg);
  color: var(--text);
}
.actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.err { font-size: 12px; color: var(--red); }

/* ── CTA：与 T1 采集卡 .tbtn 同一形态（整宽、蓝色主按钮、贴底） ── */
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
  user-select: none;
}
.tbtn:hover { background: #134a82; }
.tbtn.disabled {
  background: var(--gray-bg);
  color: var(--gray);
  border-color: var(--line);
  cursor: not-allowed;
}
</style>
