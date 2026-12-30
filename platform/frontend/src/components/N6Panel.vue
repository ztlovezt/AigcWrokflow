<script setup>
/**
 * N6Panel —— N6「单条深挖（下载抽帧）」的运行情况面板（阶段 2）。
 *
 * 归属：① 「发起 T1 关键词扫榜」页的 N6 步骤体内；② Run 列表 N6 交付物入口弹层。
 *
 * 数据源：GET /api/runs/{id}/n6/status（后端只读扫描 manifest/视频/帧 + Run.params 选片）。
 * 执行态：GET /api/runs/{id}/n6/exec-status（深挖进程跑到第几步）。
 * 口径纪律：
 *   - **不重算**：时长、帧数、帧秒点、metrics 全部来自 manifest，前端不另算；
 *   - **状态文案由服务端判定**（未选择 / 已选择·待深挖 / 已产出 / 产物失效）；
 *   - 帧图按**序号**回传（/n6/frame?index=N），前端不拼磁盘路径。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { get, post } from '../api/client'
import SmilGraphicFrame from './SmilGraphicFrame.vue'
import { buildN6FramesGraphic } from '../utils/smilGraphic'

const props = defineProps({
  runId: { type: [Number, String], default: null },
  /** 紧凑模式：只给状态条与入口（Run 列表用） */
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['select'])

const data = ref(null)
const loading = ref(false)
const failed = ref(false)
/** 深挖执行态（进程级：跑没跑、到第几步） */
const exec = ref(null)
/** 发起深挖 */
const starting = ref(false)
const startError = ref('')
let execTimer = null

async function load() {
  if (props.runId == null) return
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/n6/status`, `n6Status:${props.runId}`)
  loading.value = false
  if (!d) {
    failed.value = true
    return
  }
  data.value = d
}

async function loadExec() {
  if (props.runId == null) return
  const d = await get(`/runs/${props.runId}/n6/exec-status`, `n6Exec:${props.runId}`)
  if (d) exec.value = d
}

/** 深挖进行中时按 2s 轮询执行态，结束后停表并刷新交付物。 */
function syncExecPolling() {
  stopExecPolling()
  if (!exec.value || !exec.value.running) return
  execTimer = setInterval(async () => {
    await loadExec()
    if (exec.value && !exec.value.running) {
      stopExecPolling()
      await load()
    }
  }, 2000)
}

function stopExecPolling() {
  if (execTimer) {
    clearInterval(execTimer)
    execTimer = null
  }
}

/**
 * 发起深挖（平台侧调度）。
 * 动作本身由后端执行（scripts/07_media/fetch_video.py），前端只负责发起 + 反馈。
 */
async function startDeep() {
  if (props.runId == null) return
  starting.value = true
  startError.value = ''
  const r = await post(`/runs/${props.runId}/n6/start`, {})
  starting.value = false
  if (!r || r.blocked) {
    startError.value =
      (r && (r.reason_text || r.reason || r.detail)) || '发起深挖失败（后端不可达）'
    return
  }
  await loadExec()
  syncExecPolling()
}

watch(() => [props.runId, props.compact], load, { immediate: true })
watch(() => props.runId, loadExec, { immediate: true })
watch(exec, syncExecPolling)

onBeforeUnmount(stopExecPolling)

const status = computed(() => data.value?.status || '—')
/** 选片对象：无选片时后端返回空对象 {}，这里按「有没有 aweme_id」判空——
    否则 {} 为真值，会渲染出一个空的「深挖素材」块。 */
const selected = computed(() => {
  const s = data.value?.selected
  if (!s || typeof s !== 'object') return null
  return s.aweme_id ? s : null
})

/** 标题显示口径（2026-11-24 修）：优先**作品名称**，编号只作兜底。
 *  此前抽帧时间轴标题写死 aweme_id，用户看到的是一串数字而不是自己选的作品。 */
const displayTitle = computed(() => {
  const t = String(selected.value?.title || '').trim()
  if (t) return t
  return data.value?.aweme_id ? String(data.value.aweme_id) : ''
})

/** 图标题（SmilGraphicFrame）用的截断标题。
 *  画布 750px、主标题 34px ≈ 最多放 20 个全角字符；图内顶部已有「N6 单条深挖」
 *  类型标签，主标题不再重复前缀，只放作品名（超长截断）。 */
const graphicTitle = computed(() => {
  const t = displayTitle.value
  if (!t) return '抽帧时间轴'
  const short = t.length > 16 ? t.slice(0, 16) + '…' : t
  return short
})

/** 入选依据拆段：后端给的是「；」分隔的长句，拆成徽标段做高亮展示。 */
const basisSegments = computed(() =>
  String(selected.value?.basis || '')
    .split('；')
    .map((s) => s.trim())
    .filter(Boolean),
)
const frames = computed(() => data.value?.frames || [])
const manifest = computed(() => (data.value && data.value.frames ? data.value : null))
/** 磁盘上其他批次的深挖产物（只读诊断：本 Run 无产物时解释「产物没丢」） */
const otherBatch = computed(() => data.value?.other_batch_artifacts || [])

/** 抽帧时间轴图（数据同源：manifest.frames）。 */
const graphic = computed(() => {
  const d = data.value
  if (!d || !d.available) return { svg: '', ariaLabel: '', warnings: [] }
  return buildN6FramesGraphic(
    {
      aweme_id: d.aweme_id,
      duration_sec: d.duration_sec,
      size_mb: d.size_mb,
      frames: d.frames,
    },
    {
      // 标题优先作品名称（编号只在无标题时兜底），见 displayTitle/graphicTitle
      title: graphicTitle.value,
      subtitle: `视频 ${d.duration_sec || '?'} 秒 · ${d.frame_count || 0} 帧 · 按时长比例抽取`,
    },
  )
})

const STATUS_CLS = {
  已产出: 'ok',
  '已选择 · 待深挖（平台未驱动 N6 执行）': 'wait',
  未选择: 'idle',
  待深挖: 'wait',
}
const statusCls = computed(() => STATUS_CLS[status.value] || 'idle')

/** 是否已有选片、但还没产出交付物——此时给「开始深挖」按钮。 */
const canStart = computed(
  () => !!data.value?.aweme_id && !data.value?.available && !exec.value?.running,
)
/** 执行态文案（阶段码 + 服务端给的进度文案）。 */
const execText = computed(() => {
  const e = exec.value
  if (!e || e.phase === 'idle') return ''
  if (e.phase === 'done') return '深挖完成'
  if (e.phase === 'failed') return `深挖失败：${e.error || '未知原因'}`
  if (e.phase === 'cancelled') return '深挖已取消'
  return e.progress_text || '深挖进行中…'
})
</script>

<template>
  <div class="n6-panel">
    <!-- 紧凑态：Run 列表里的一行状态 -->
    <template v-if="props.compact">
      <div v-if="loading" class="muted" style="font-size: 12px">读取 N6 状态…</div>
      <div v-else-if="failed" class="muted" style="font-size: 12px">N6 状态取不到（后端不可达）</div>
      <div v-else class="n6-compact">
        <span class="n6-state" :class="statusCls">{{ status }}</span>
        <span v-if="selected" class="muted" style="font-size: 11.5px">
          {{ selected.title ? selected.title.slice(0, 18) : selected.aweme_id }}
          <template v-if="data?.frame_count"> · {{ data.frame_count }} 帧 · {{ data.duration_sec }}s</template>
        </span>
        <span v-else class="muted" style="font-size: 11.5px">未在 N5 候选清单中选片</span>
      </div>
    </template>

    <!-- 完整态：发起页 N6 步骤 / Run 列表弹层 -->
    <template v-else>
      <div v-if="loading" class="empty">读取 N6 状态…</div>
      <div v-else-if="failed" class="empty">取不到 N6 状态（后端不可达）</div>
      <template v-else-if="data">
        <!-- ① 处理状态 -->
        <div class="n6-status">
          <span class="n6-state" :class="statusCls">{{ status }}</span>
          <span v-if="data.fetched_at" class="muted" style="font-size: 11.5px">
            抓取于 {{ data.fetched_at }}
          </span>
          <span v-if="execText" class="muted" style="font-size: 11.5px">{{ execText }}</span>
        </div>

        <!-- ② 说明文字（口径与异常处置见《T1关键词扫榜剩余待联调链路梳理.md》§5.2） -->
        <p class="n6-desc">
          <b>单条深挖（N6 · 步号⑧⑨）</b>：从 N5 候选清单里选定 1 条作品 → 下载原视频 →
          按时长比例抽取 9 帧（片头密、其余等分）→ 产出「视频 + 帧目录 + 抽帧清单」。
          抽帧结果供 N7 拉片表逐帧填写语义列。
          <template v-if="!data.aweme_id">
            请先到 <b>N5 派生指标与候选清单</b> 勾选一条内容作为深挖素材。
          </template>
          <template v-else-if="!data.available">
            已选定 <code>{{ data.aweme_id }}</code>，点「开始深挖」由平台下载原视频并抽帧，
            完成后此处自动出现帧清单与下载入口。
          </template>
        </p>

        <!-- ②b 执行动作：开始深挖（平台侧 MediaAdapter 调度） -->
        <div v-if="data.aweme_id" class="n6-actions">
          <button
            v-if="canStart"
            id="btn-n6-start"
            class="btn primary sm"
            :disabled="starting"
            :data-n6-start="runId"
            title="下载原视频并按时长比例抽帧（平台调度 scripts/07_media/fetch_video.py）"
            @click="startDeep"
          >
            {{ starting ? '正在发起…' : '开始深挖' }}
          </button>
          <span v-else-if="exec && exec.running" class="muted" style="font-size: 11.5px">
            深挖进行中{{ exec.progress_stage ? `（${exec.progress_stage}）` : '' }}…
          </span>
          <span v-if="startError" class="n6-start-err">⚠️ {{ startError }}</span>
        </div>

        <!-- ③ 已选对象：作品名称为主标题（编号降为次要位），入选依据高亮卡 -->
        <div v-if="selected" class="n6-picked">
          <span class="np-label">深挖素材</span>
          <span v-if="displayTitle" class="np-title">{{ displayTitle }}</span>
          <span class="np-id" :title="selected.aweme_id">#{{ selected.aweme_id }}</span>
          <span v-if="selected.group" class="muted" style="font-size: 11.5px">
            · 分组 {{ selected.group }}
          </span>
        </div>
        <!-- ③b 入选依据高亮卡（2026-11-24 修）：后端给「；」分隔长句，
             拆成徽标段 + 渐变高亮背景，让「为什么选这条」一眼可见。 -->
        <div v-if="basisSegments.length" class="n6-basis">
          <span class="nb-label">入选依据</span>
          <span v-for="(seg, i) in basisSegments" :key="i" class="nb-chip">{{ seg }}</span>
        </div>

        <!-- ④ 图表：抽帧时间轴 -->
        <div v-if="data.available" class="n6-chart">
          <SmilGraphicFrame
            :svg="graphic.svg"
            :aria-label="graphic.ariaLabel"
            caption="抽帧时间轴：每个点是 1 帧，横轴为视频时长"
          />
        </div>

        <!-- ⑤ 帧清单 -->
        <div v-if="frames.length" class="n6-frames">
          <div class="nf-head">
            帧清单（{{ frames.length }} 帧）
            <span class="muted" style="font-weight: 400">秒点与磁盘逐帧一致</span>
          </div>
          <div class="nf-grid">
            <div v-for="(f, i) in frames" :key="i" class="nf-cell" :class="{ bad: !f.exists }">
              <img v-if="f.exists" :src="f.url" :alt="`第 ${i + 1} 帧（${f.sec} 秒）`" loading="lazy" />
              <div v-else class="nf-missing">帧已失效</div>
              <div class="nf-cap">#{{ i + 1 }} · {{ f.sec }}s</div>
            </div>
          </div>
        </div>

        <!-- ⑥ 交付物下载 -->
        <div v-if="data.available" class="n6-files">
          <a v-if="data.video?.exists" class="btn sm" :href="data.video.url" download>
            下载深挖视频
          </a>
          <a v-if="data.manifest_url" class="btn sm ghost" :href="data.manifest_url" download>
            下载抽帧清单
          </a>
          <span class="muted" style="font-size: 11px">
            视频 {{ data.size_mb ? `${data.size_mb} MB` : '—' }} · 帧 {{ data.frame_count }} 张
          </span>
        </div>

        <!-- ⑦ 其他批次的深挖产物（诊断块，只读）
             本 Run 没有产物时说明「产物没丢，是别的批次的」，
             并明确归属，避免把别人的交付物误认成自己的（2026-11-24 修复）。 -->
        <div v-if="otherBatch.length" class="n6-other">
          <div class="no-head">
            其他批次的深挖产物（<b>{{ otherBatch.length }}</b> 条 · 不属于本 Run）
          </div>
          <div class="no-note">
            深挖产物按内容 ID 落在共享目录里，本 Run 未选片时不会认领它们。
            需要用某条产物，请到对应批次重跑深挖。
          </div>
          <div v-for="o in otherBatch" :key="o.aweme_id" class="no-row">
            <span class="no-id">{{ o.aweme_id }}</span>
            <span class="muted" style="font-size: 11.5px">
              · 批次 {{ o.batch || '（未标注）' }} · {{ o.frames }} 帧
              <template v-if="o.fetched_at"> · 抓取于 {{ o.fetched_at }}</template>
            </span>
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.n6-status { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.n6-state {
  font-size: 11.5px; padding: 2px 10px; border-radius: 9px; font-weight: 700;
  background: var(--gray-bg); color: var(--gray);
}
.n6-state.ok { background: var(--green-bg); color: var(--green); }
.n6-state.wait { background: var(--amber-bg); color: var(--amber); }
.n6-state.idle { background: var(--gray-bg); color: var(--gray); }
.n6-desc {
  font-size: 12.5px; line-height: 1.8; color: var(--text);
  background: var(--bg); border: 1px solid var(--line);
  border-radius: 8px; padding: 8px 10px; margin-bottom: 8px;
}
.n6-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.n6-start-err { color: var(--red); font-size: 12px; }
/* 入选依据高亮卡：渐变底 + 徽标段，让「为什么选这条」一眼可见 */
.n6-basis {
  margin-top: 8px; padding: 9px 11px; border-radius: 9px;
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  background: linear-gradient(120deg, rgba(255, 214, 102, 0.16), rgba(255, 167, 38, 0.10));
  border: 1px solid rgba(224, 172, 0, 0.35);
}
.nb-label {
  flex: none; font-size: 11px; font-weight: 700; color: #8a6d00;
  padding: 2px 8px; border-radius: 8px; background: rgba(255, 214, 102, 0.55);
}
.nb-chip {
  font-size: 11.5px; color: var(--text);
  padding: 2px 9px; border-radius: 10px;
  background: var(--card); border: 1px solid rgba(224, 172, 0, 0.30);
}

.n6-picked {
  display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap;
  font-size: 12px; margin-bottom: 8px;
  padding: 6px 10px; border-radius: 8px;
  background: var(--blue-bg); border: 1px solid var(--blue);
}
.np-label { flex: none; font-size: 10.5px; font-weight: 700; color: var(--blue); }
.np-id { font-family: Consolas, monospace; font-size: 11.5px; color: var(--text); }
.np-title { color: var(--text); font-size: 12px; max-width: 340px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.n6-chart { margin: 10px 0; }
.n6-frames { margin-top: 10px; }
.nf-head { font-size: 12.5px; font-weight: 700; color: var(--blue); margin-bottom: 6px; }
.nf-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 8px; }
.nf-cell { border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: var(--card); }
.nf-cell.bad { border-color: var(--red); background: var(--red-bg); }
.nf-cell img { width: 100%; height: 74px; object-fit: cover; display: block; }
.nf-missing { height: 74px; display: flex; align-items: center; justify-content: center; font-size: 11px; color: var(--red); }
.nf-cap { font-size: 11px; color: var(--muted); padding: 3px 6px; text-align: center; }
.n6-files { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.n6-compact { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }

/* 其他批次的深挖产物（诊断块） */
.n6-other {
  margin-top: 12px; padding: 9px 11px; border-radius: 8px;
  border: 1px dashed var(--line, #d8dbe2); background: var(--bg-soft, #fafbfc);
}
.no-head { font-size: 12px; font-weight: 700; color: var(--text); }
.no-head b { color: var(--amber, #b8860b); }
.no-note { margin-top: 4px; font-size: 11.5px; color: var(--text-sub, #6b7280); line-height: 1.5; }
.no-row { margin-top: 5px; font-size: 11.5px; }
.no-id { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--text); }
</style>
