<script setup>
/**
 * 产物行级预览（只读）。
 *
 * 三种数据源：
 *   ① `artifactId` —— 已注册产物：走 GET /api/artifacts/{id}/rows，
 *      支持分页 + 关键字筛选（后端逐行扫描，不是一次性读全文件）；
 *   ② `rowsUrl` —— N5 派生 CSV（未注册为 Artifact）：走
 *      GET /api/runs/{id}/n5/derive-rows，与 ① 同款分页 + 筛选语义；
 *   ③ `preview` —— 收产物**之前**的只读预览：直接用
 *      GET /api/runs/{id}/collect-preview 返回的样本行与文件清单。
 *
 * 硬约束：
 *   - **只读**：本组件不发起任何写请求、不注册产物、不推进节点状态；
 *   - 列名与数据默认都来自后端，前端不另造字段解释；
 *   - 长文本（标题 / 描述 / URL）截断显示，悬停看全文，避免表格被撑爆。
 *
 * `variant="collect"`（**仅**「发起 T1 关键词扫榜」第④步的「本次采集产物明细」使用，
 * 2026-11-23）是一层**纯展示/交互皮肤**：隐藏 6 个原始技术字段、其余表头换准确中文名、
 * 四个 URL 字段改图标按钮（跳转 / 看封面 / 下载）。它：
 *   - 不改写行数据、不重算字段、不互换 title/desc（各读各的键）；
 *   - 不发起「接受产物」、不调用任何写端点、不改节点状态；
 *   - 不影响 RunList / NodeDetailDialog / N5DeriveDialog 三处既有调用（默认 variant='raw'）。
 */
import { computed, ref, watch } from 'vue'
import { get } from '../api/client'

const props = defineProps({
  /** 已注册产物 id（数字或字符串）；给了就走分页模式 */
  artifactId: { type: [Number, String], default: null },
  /** 收产物前的预览载荷（collect-preview 接口返回） */
  preview: { type: Object, default: null },
  /** N5 派生 CSV 的行级预览路径（不含 /api 前缀，可带查询串） */
  rowsUrl: { type: String, default: '' },
  /** 每页行数 */
  pageSize: { type: Number, default: 20 },
  /** 展示变体：raw=沿用后端原始列名（默认）；collect=发起页采集明细的中文/图标皮肤 */
  variant: { type: String, default: 'raw' },
  /** Run id（collect 变体必填）：媒体下载走同源只读代理，补 Referer 绕开抖音 403 */
  runId: { type: [Number, String], default: null },
})

const loading = ref(false)
const err = ref('')
const rows = ref([])
const columns = ref([])
const total = ref(0)
const matched = ref(0)
const offset = ref(0)
const q = ref('')
/** 媒体产物（kind=media）：行解析无意义，改给流式播放器（2026-11-24） */
const mediaInfo = ref(null)

/** 长文本列：表格里截断 + 悬停看全文。 */
const LONG_FIELDS = new Set(['title', 'desc', 'aweme_url', 'cover_url', 'content',
  'video_download_url', 'music_download_url', 'note_download_url'])

const shortCols = computed(() => columns.value.filter((c) => !LONG_FIELDS.has(c)))
const longCols = computed(() => columns.value.filter((c) => LONG_FIELDS.has(c)))

/** collect 变体：隐藏的原始技术字段（覆盖 URL 字段——它们改由图标承载）。 */
const COLLECT_HIDDEN = new Set([
  'aweme_type', 'create_time', 'creator_hash', 'last_modify_ts', 'cover_url', 'note_download_url',
  'desc',  // 2026-11-23：抖音 title/desc 同源重复，采集器已停写 desc，表单也不再展示
])
/** collect 变体：其余字段的准确中文表头。 */
const COLLECT_LABELS = {
  aweme_id: '作品ID',
  title: '视频标题',
  nickname: '作者昵称',
  liked_count: '点赞数',
  collected_count: '收藏数',
  comment_count: '评论数',
  share_count: '分享数',
  source_keyword: '来源关键词',
  // 以下四个不显示原始 URL，只以图标呈现（标签见 ICON_LABELS）
  aweme_url: '视频链接',
  video_download_url: '视频下载',
  music_download_url: '视频音乐',
}
const ICON_KEYS = ['aweme_url', 'video_download_url', 'music_download_url']
const isCollect = computed(() => props.variant === 'collect')

function visibleCols(cols) {
  if (!isCollect.value) return cols
  return cols.filter((c) => !COLLECT_HIDDEN.has(c))
}
function colLabel(c) {
  return isCollect.value ? (COLLECT_LABELS[c] || c) : c
}
function isIconCol(c) {
  return isCollect.value && ICON_KEYS.includes(c)
}
/** 标题/介绍：完整值与展示值分离——表格内可省略，悬停/点开必须给全文。 */
function cellText(v) {
  if (v === null || v === undefined) return ''
  const s = typeof v === 'object' ? JSON.stringify(v) : String(v)
  return s.length > 60 ? s.slice(0, 60) + '…' : s
}

function cellFull(v) {
  if (v === null || v === undefined) return ''
  return typeof v === 'object' ? JSON.stringify(v) : String(v)
}

/** 标题/介绍专用：表格里两行省略，悬停用原生 title 给完整内容（不截断、不省略）。 */
function longText(v) {
  return cellFull(v)
}

const mode = computed(() => {
  if (props.artifactId !== null && props.artifactId !== undefined) return 'artifact'
  if (props.rowsUrl) return 'url'
  return 'preview'
})

async function load() {
  if (mode.value === 'preview') return
  // 后端返回的 rows_url 是浏览器可直接用的绝对路径（/api/...），
  // 而 get() 自己会补 /api 前缀——这里去掉重复的 /api，避免 /api/api/... 404。
  const base = (mode.value === 'artifact'
    ? `/artifacts/${props.artifactId}/rows`
    : props.rowsUrl).replace(/^\/api/, '')
  loading.value = true
  err.value = ''
  const params = new URLSearchParams({
    offset: String(offset.value),
    limit: String(props.pageSize),
  })
  if (q.value.trim()) params.set('q', q.value.trim())
  const sep = base.includes('?') ? '&' : '?'
  const cacheKey = mode.value === 'artifact'
    ? `artifactRows:${props.artifactId}`
    : `n5Rows:${base}`
  const d = await get(`${base}${sep}${params.toString()}`, cacheKey)
  loading.value = false
  if (!d) {
    err.value = '读取失败（后端不可达或文件已不在磁盘）'
    return
  }
  // 媒体产物：不做行解析，给流式播放器（视频/音频/图片）
  if (d.kind === 'media') {
    mediaInfo.value = d
    rows.value = []
    columns.value = []
    total.value = 0
    matched.value = 0
    return
  }
  mediaInfo.value = null
  rows.value = d.rows || []
  columns.value = d.columns || []
  total.value = d.total ?? 0
  matched.value = d.matched ?? 0
}

/** 目录产物里是否有图片缩略图（决定表格是否加「预览」列） */
const hasThumbs = computed(() => rows.value.some((r) => r.thumb_url))

/** 字节数 → 可读体积 */
function fmtBytes(n) {
  if (n == null) return '—'
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  if (n < 1024 * 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + ' MB'
  return (n / 1024 / 1024 / 1024).toFixed(2) + ' GB'
}

function onSearch() {
  offset.value = 0
  load()
}

function onPage(p) {
  offset.value = (p - 1) * props.pageSize
  load()
}

/** 预览模式：直接吃 collect-preview 的样本行与文件清单。 */
const previewRows = computed(() => (props.preview?.sample) || [])
const previewColumns = computed(() => (props.preview?.columns) || [])
const previewFiles = computed(() => (props.preview?.files) || [])

watch(() => [props.artifactId, props.rowsUrl], () => {
  offset.value = 0
  q.value = ''
  load()
}, { immediate: true })

watch(() => props.preview, (p) => {
  if (mode.value === 'preview' && p) {
    rows.value = []
    columns.value = []
  }
})

/** 封面查看：纯前端只读弹层，不写库、不推进流程。 */
const coverVisible = ref(false)
const coverUrl = ref('')
function openCover(url) {
  coverUrl.value = url
  coverVisible.value = true
}

/**
 * 媒体下载走**同源只读代理**：抖音 play URL 必须带 Referer 才不被 403，
 * 浏览器直链跳转不带该头（实测 Forbid_code 020200）。代理按 aweme_id 从本 Run
 * 已落盘数据查 URL、补头后流式转发，不接受前端传裸 URL（防 SSRF）。
 */
function mediaHref(row, kind) {
  if (!props.runId || !row?.aweme_id) return '#'
  return `/api/runs/${props.runId}/collect-media?aweme_id=${encodeURIComponent(row.aweme_id)}&kind=${kind}`
}
</script>

<template>
  <div class="arp">
    <!-- 文件清单（预览模式：展示本次落盘了哪些文件、各多少行） -->
    <div v-if="mode === 'preview' && previewFiles.length" class="arp-files">
      <div v-for="f in previewFiles" :key="f.path" class="arp-file">
        <span class="af-kind" :class="f.kind">{{ f.kind === 'contents' ? '作品' : '评论' }}</span>
        <span class="af-name" :title="f.path">{{ f.filename }}</span>
        <span class="af-lines">{{ f.lines }} 行</span>
        <span v-if="f.bad_lines" class="af-bad">坏行 {{ f.bad_lines }}</span>
      </div>
    </div>

    <!-- 已注册产物：筛选 + 分页 -->
    <!-- 已注册产物：筛选 + 分页（媒体产物没有行，不显示） -->
    <div v-if="mode !== 'preview' && !mediaInfo" class="arp-bar">
      <input
        class="arp-q"
        type="search"
        placeholder="关键字筛选（匹配整行文本）"
        v-model="q"
        @keyup.enter="onSearch"
      />
      <button class="btn sm" :disabled="loading" @click="onSearch">筛选</button>
      <span class="muted arp-count">
        共 {{ total }} 行<template v-if="q">，命中 {{ matched }} 行</template>
      </span>
    </div>

    <div v-if="err" class="arp-err">{{ err }}</div>

    <!-- 媒体产物：流式播放器（Range 分片，大文件也不整段下载；2026-11-24） -->
    <div v-if="mediaInfo" class="arp-media">
      <video
        v-if="mediaInfo.media_kind === 'video'"
        class="arp-player"
        controls
        preload="metadata"
        :src="mediaInfo.media_url"
      />
      <img
        v-else-if="mediaInfo.media_kind === 'image'"
        class="arp-player"
        :src="mediaInfo.media_url"
        :alt="mediaInfo.filename"
      />
      <audio
        v-else
        controls
        preload="metadata"
        :src="mediaInfo.media_url"
      />
      <div class="arp-media-meta muted">
        {{ mediaInfo.filename }} · {{ fmtBytes(mediaInfo.size_bytes) }}
        <a :href="mediaInfo.download_url" class="arp-media-dl">下载文件</a>
      </div>
    </div>

    <!-- 表格 -->
    <el-table
      v-else-if="mode !== 'preview' && columns.length"
      :data="rows"
      border
      size="small"
      height="420"
      v-loading="loading"
    >
      <el-table-column type="index" label="#" width="46" />
      <!-- 图片缩略图列：目录产物（如抽帧目录）的图片行直接渲染 <img> -->
      <el-table-column v-if="hasThumbs" label="预览" width="96" align="center">
        <template #default="{ row }">
          <img
            v-if="row.thumb_url"
            class="arp-thumb"
            :src="row.thumb_url"
            :alt="row.file"
            loading="lazy"
          />
        </template>
      </el-table-column>
      <el-table-column
        v-for="c in shortCols"
        :key="c"
        :prop="c"
        :label="c"
        min-width="110"
        show-overflow-tooltip
      >
        <template #default="{ row }">{{ cellText(row[c]) }}</template>
      </el-table-column>
      <el-table-column
        v-for="c in longCols"
        :key="c"
        :prop="c"
        :label="c"
        min-width="200"
        show-overflow-tooltip
      >
        <template #default="{ row }">{{ cellText(row[c]) }}</template>
      </el-table-column>
    </el-table>

    <!-- 采集明细样本表（variant=collect：中文表头 + 媒体图标列，仅发起第④步使用） -->
    <el-table
      v-else-if="isCollect && mode === 'preview' && previewColumns.length"
      :data="previewRows"
      border
      size="small"
      max-height="360"
    >
      <el-table-column type="index" label="#" width="46" />
      <el-table-column
        v-for="c in visibleCols(previewColumns).filter((x) => !ICON_KEYS.includes(x))"
        :key="c"
        :prop="c"
        :label="colLabel(c)"
        :min-width="c === 'title' ? 320 : 110"
      >
        <!-- 视频标题：完整值入格 + 原生 title，悬停看全文，绝不截断 -->
        <template #default="{ row }">
          <span
            v-if="c === 'title'"
            class="arp-full"
            :title="longText(row[c])"
          >{{ longText(row[c]) }}</span>
          <span v-else :title="cellFull(row[c])">{{ cellText(row[c]) }}</span>
        </template>
      </el-table-column>
      <!-- 媒体/链接统一图标列：只取值做交互，不显示原始 URL 文本 -->
      <el-table-column label="媒体 / 链接" min-width="220" fixed="right">
        <template #default="{ row }">
          <span class="arp-icons">
            <a
              class="arp-ico"
              :href="row.aweme_url || '#'"
              target="_blank"
              rel="noopener noreferrer"
              :title="row.aweme_url ? '点击跳转视频' : '无视频链接'"
              :class="{ disabled: !row.aweme_url }"
              @click="!row.aweme_url && $event.preventDefault()"
            >🔗 视频链接</a>
            <a
              class="arp-ico"
              href="javascript:void(0)"
              :title="row.cover_url ? '点击查看视频封面' : '无封面'"
              :class="{ disabled: !row.cover_url }"
              @click="row.cover_url && openCover(row.cover_url)"
            >🖼️ 视频封面</a>
            <a
              class="arp-ico"
              :href="row.video_download_url ? mediaHref(row, 'video') : '#'"
              :title="row.video_download_url ? '点击下载视频（经只读代理）' : '无视频下载地址'"
              :class="{ disabled: !row.video_download_url }"
              @click="!row.video_download_url && $event.preventDefault()"
            >⬇️ 视频下载</a>
            <a
              class="arp-ico"
              :href="row.music_download_url ? mediaHref(row, 'music') : '#'"
              :title="row.music_download_url ? '点击下载视频音乐（经只读代理）' : '无音乐下载地址'"
              :class="{ disabled: !row.music_download_url }"
              @click="!row.music_download_url && $event.preventDefault()"
            >🎵 视频音乐</a>
          </span>
        </template>
      </el-table-column>
    </el-table>

    <!-- 预览模式的样本表（raw 变体：保持原样） -->
    <el-table
      v-else-if="mode === 'preview' && previewColumns.length"
      :data="previewRows"
      border
      size="small"
      max-height="360"
    >
      <el-table-column type="index" label="#" width="46" />
      <el-table-column
        v-for="c in previewColumns.filter((x) => !LONG_FIELDS.has(x))"
        :key="c"
        :prop="c"
        :label="c"
        min-width="110"
        show-overflow-tooltip
      >
        <template #default="{ row }">{{ cellText(row[c]) }}</template>
      </el-table-column>
      <el-table-column
        v-for="c in previewColumns.filter((x) => LONG_FIELDS.has(x))"
        :key="c"
        :prop="c"
        :label="c"
        min-width="220"
        show-overflow-tooltip
      >
        <template #default="{ row }">{{ cellText(row[c]) }}</template>
      </el-table-column>
    </el-table>

    <div v-else-if="!loading" class="muted arp-empty">暂无可预览的数据</div>

    <!-- 分页 -->
    <div v-if="mode !== 'preview' && !mediaInfo && total > pageSize" class="arp-page">
      <el-pagination
        layout="prev, pager, next"
        :total="matched"
        :page-size="pageSize"
        :current-page="offset / pageSize + 1"
        @current-change="onPage"
      />
    </div>

    <p v-if="mode === 'preview'" class="muted arp-note">
      上表为前 {{ previewRows.length }} 行样本。完整数据需在点「接受产物」后到 Run 列表下载原文件。
    </p>

    <!-- 视频封面查看层（只读）：只展示用户点选的那张封面 URL，不发任何写请求 -->
    <div v-if="coverVisible" class="arp-cover-overlay" @click.self="coverVisible = false">
      <div class="arp-cover-box" role="dialog" aria-modal="true" aria-label="视频封面查看">
        <div class="arp-cover-head">
          <span>视频封面</span>
          <span class="arp-cover-close" @click="coverVisible = false">×</span>
        </div>
        <img :src="coverUrl" alt="视频封面" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.arp { font-size: 12px; }
.arp-files { margin-bottom: 8px; }
.arp-file { display: flex; gap: 6px; align-items: baseline; padding: 2px 0; }
.af-kind {
  flex: none;
  padding: 0 6px;
  border-radius: 8px;
  font-size: 10px;
  font-weight: 600;
  background: var(--blue-bg);
  color: var(--blue);
}
.af-kind.comments { background: var(--green-bg); color: var(--green); }
.af-name { word-break: break-all; }
.af-lines { color: var(--muted); white-space: nowrap; }
.af-bad { color: var(--red); white-space: nowrap; }
.arp-bar { display: flex; gap: 6px; align-items: center; margin-bottom: 8px; flex-wrap: wrap; }

/* 媒体产物在线预览（Range 分片流，2026-11-24） */
.arp-media { display: flex; flex-direction: column; gap: 6px; }
.arp-player { max-width: 100%; max-height: 60vh; background: #000; border-radius: 8px; }
.arp-media-meta { font-size: 11.5px; display: flex; align-items: center; gap: 10px; }
.arp-media-dl { color: var(--blue, #3a6ea5); text-decoration: none; }
.arp-media-dl:hover { text-decoration: underline; }

/* 目录产物图片缩略图列 */
.arp-thumb {
  width: 72px; height: 72px; object-fit: cover;
  border-radius: 6px; border: 1px solid var(--line, #d8dbe2); cursor: zoom-in;
}
.arp-q {
  flex: 1;
  min-width: 180px;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  font-size: 12px;
  font-family: inherit;
}
.arp-count { font-size: 11px; white-space: nowrap; }
.arp-err { color: var(--red); margin-bottom: 6px; }
.arp-empty { padding: 10px 0; }
.arp-page { margin-top: 8px; display: flex; justify-content: flex-end; }
.arp-note { margin-top: 8px; font-size: 11px; }
/* ---- collect 变体：标题/介绍完整文本 + 媒体图标列 ---- */
.arp-full {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-all;
  cursor: help;
}
.arp-icons { display: flex; flex-wrap: wrap; gap: 4px 8px; }
.arp-ico {
  display: inline-flex; align-items: center; gap: 2px;
  padding: 2px 5px; border: 1px solid var(--line); border-radius: 5px;
  color: var(--blue); text-decoration: none; white-space: nowrap;
  font-size: 11px; font-weight: 600;
}
.arp-ico:hover { background: var(--blue-bg); }
.arp-ico.disabled { color: var(--muted); border-color: transparent; pointer-events: none; }
/* 封面查看层 */
.arp-cover-overlay {
  position: fixed; inset: 0; z-index: 80;
  background: rgba(20, 18, 14, 0.55);
  display: flex; align-items: center; justify-content: center;
}
.arp-cover-box {
  background: #fff; border-radius: 10px; padding: 10px;
  max-width: 90vw; max-height: 90vh; box-shadow: 0 12px 40px rgba(0,0,0,.25);
}
.arp-cover-head {
  display: flex; justify-content: space-between; align-items: center;
  font-weight: 600; padding: 0 2px 8px;
}
.arp-cover-close { cursor: pointer; font-size: 20px; line-height: 1; }
.arp-cover-box img {
  display: block; max-width: 86vw; max-height: 78vh; border-radius: 6px;
}
</style>
