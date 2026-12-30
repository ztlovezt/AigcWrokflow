<script setup>
/**
 * SmilGraphicFrame —— 统一 SVG 宿主（方案 §3.1）。
 *
 * 职责：清洗、无障碍标题、静态态、暂停态、减少动态、尺寸和 ID 检查。
 *
 * 硬约束（§2.1 / §2.2 / §6.1）：
 *   - **不获取业务 API**——只渲染传入的 SVG 字符串；
 *   - **不修改 SVG 业务内容**——只做安全清洗与无障碍补全，不改文案与数值；
 *   - 清洗：去 `<script>` / `<foreignObject>` / `<image>` / `<style>` / 事件属性 /
 *     外部引用 / `javascript:` —— 报告正文与 SVG 都按不可信内容处理；
 *   - 尺寸检查：根元素须有合法 `viewBox`（正宽高）与 `preserveAspectRatio`；
 *   - ID 检查：图内 ID 不得重复；页内唯一性由生成器的「业务名＋批次／图类型」前缀保证；
 *   - 减少动态：系统 `prefers-reduced-motion` **优先于**默认播放 → 直接渲染静态态；
 *   - 暂停态：用户主动暂停 → 冻结当前帧（`pauseAnimations()`），可恢复；
 *   - 静态首帧完整可读——动效只是增强，去掉动画后信息不丢。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { usePreferencesStore } from '../stores/preferences'

const props = defineProps({
  /** 待渲染的 SVG 源码字符串（已由生成器产出） */
  svg: { type: String, default: '' },
  /** 无障碍标题（aria-label）；为空则取 SVG 自身属性 */
  ariaLabel: { type: String, default: '' },
  /** 图注（可选，显示在图下方） */
  caption: { type: String, default: '' },
})
const emit = defineEmits(['error', 'ready'])

const prefs = usePreferencesStore()

/** 宿主的渲染状态 */
const sanitized = ref('')      // 清洗后的 SVG 字符串
const hostError = ref('')      // 真实错误（清洗失败 / 尺寸不合法 / ID 重复）
const containerRef = ref(null)

/** 清洗结果里的诊断信息（供测试与调试） */
const diagnostics = ref({ removed: [], ids: [], duplicates: [] })

const FORBIDDEN_TAGS = ['script', 'foreignObject', 'image', 'style', 'link', 'iframe']
const FORBIDDEN_ATTR = /^on/i

/**
 * 清洗 SVG 字符串。
 * 用 DOMParser 解析后逐项剔除，保证不把不可信内容带进页面。
 */
function sanitizeSvg(svgText) {
  if (!svgText || !svgText.trim()) {
    return { ok: false, reason: 'SVG 内容为空', svg: '', removed: [], ids: [], duplicates: [] }
  }
  let doc
  try {
    doc = new DOMParser().parseFromString(svgText, 'image/svg+xml')
  } catch (e) {
    return { ok: false, reason: 'SVG 解析失败：' + (e && e.message), svg: '', removed: [], ids: [], duplicates: [] }
  }
  const parseError = doc.querySelector('parsererror')
  if (parseError) {
    return { ok: false, reason: 'SVG 结构损坏（XML 解析失败）', svg: '', removed: [], ids: [], duplicates: [] }
  }
  const root = doc.documentElement
  if (!root || root.nodeName.toLowerCase() !== 'svg') {
    return { ok: false, reason: '根元素不是 <svg>', svg: '', removed: [], ids: [], duplicates: [] }
  }

  const removed = []

  // ① 去掉禁止标签
  for (const tag of FORBIDDEN_TAGS) {
    const nodes = Array.from(doc.getElementsByTagName(tag))
    for (const n of nodes) {
      n.parentNode && n.parentNode.removeChild(n)
      removed.push(tag)
    }
  }

  // ② 逐属性清洗：事件属性、javascript:、外部引用
  const all = Array.from(root.querySelectorAll('*'))
  all.push(root)
  for (const el of all) {
    for (const attr of Array.from(el.attributes || [])) {
      const name = attr.name
      const value = attr.value || ''
      let drop = false
      if (FORBIDDEN_ATTR.test(name)) drop = true
      if (/^(href|src|xlink:href)$/i.test(name) && !value.trim().startsWith('#')) drop = true
      if (/javascript:|data:text\/html|vbscript:/i.test(value)) drop = true
      if (/^\s*url\(\s*['"]?(?!#)/i.test(value)) drop = true
      if (drop) {
        el.removeAttribute(name)
        removed.push(`${name}`)
      }
    }
  }

  // ③ 尺寸与无障碍检查
  const viewBox = (root.getAttribute('viewBox') || '').trim()
  const nums = viewBox.split(/[\s,]+/).filter(Boolean).map(Number)
  if (nums.length !== 4 || nums.some((n) => !isFinite(n)) || nums[2] <= 0 || nums[3] <= 0) {
    return {
      ok: false,
      reason: 'SVG 尺寸不合法：viewBox 缺失或宽高非正',
      svg: '', removed, ids: [], duplicates: [],
    }
  }
  if (!root.getAttribute('preserveAspectRatio')) {
    root.setAttribute('preserveAspectRatio', 'xMidYMid meet')
  }

  // ④ 无障碍：role="img" + 非空 aria-label + <title>
  root.setAttribute('role', 'img')
  const label = (props.ariaLabel || root.getAttribute('aria-label') || '').trim()
  if (!label) {
    return {
      ok: false,
      reason: 'SVG 缺少无障碍描述（aria-label 为空）',
      svg: '', removed, ids: [], duplicates: [],
    }
  }
  root.setAttribute('aria-label', label)
  if (!root.querySelector('title')) {
    const t = doc.createElementNS('http://www.w3.org/2000/svg', 'title')
    t.textContent = label
    root.insertBefore(t, root.firstChild)
  }

  // ⑤ ID 检查（重复 ID 是硬错误）
  const ids = []
  for (const el of Array.from(root.querySelectorAll('[id]'))) ids.push(el.getAttribute('id'))
  const seen = new Set()
  const duplicates = []
  for (const id of ids) {
    if (seen.has(id)) duplicates.push(id)
    else seen.add(id)
  }
  if (duplicates.length) {
    return {
      ok: false,
      reason: 'SVG 内 ID 重复：' + duplicates.join('、'),
      svg: '', removed, ids, duplicates,
    }
  }

  return { ok: true, reason: '', svg: root.outerHTML, removed, ids, duplicates }
}

/** 重新清洗（svg 变化时）。 */
function refresh() {
  const r = sanitizeSvg(props.svg)
  diagnostics.value = { removed: r.removed, ids: r.ids, duplicates: r.duplicates }
  if (!r.ok) {
    sanitized.value = ''
    hostError.value = r.reason
    emit('error', r.reason)
    return
  }
  sanitized.value = r.svg
  hostError.value = ''
  emit('ready', diagnostics.value)
}

watch(() => props.svg, refresh, { immediate: true })

/**
 * 动效状态：
 *   - 系统减少动态 → 静态态（移除动画元素，信息不丢）
 *   - 用户暂停     → 冻结当前帧（pauseAnimations），可恢复
 *   - 否则         → 正常播放
 */
const isStatic = computed(() => prefs.systemReducedMotion)
const isPaused = computed(() => prefs.userPaused && !prefs.systemReducedMotion)

/** 静态态：把动画元素摘掉——静态首帧的内容全部保留。 */
const renderedSvg = computed(() => {
  if (!isStatic.value) return sanitized.value
  if (!sanitized.value) return ''
  try {
    const doc = new DOMParser().parseFromString(sanitized.value, 'image/svg+xml')
    const root = doc.documentElement
    const animTags = ['animate', 'animateTransform', 'animateMotion', 'set', 'animateColor']
    for (const tag of animTags) {
      for (const n of Array.from(doc.getElementsByTagName(tag))) {
        n.parentNode && n.parentNode.removeChild(n)
      }
    }
    return root.outerHTML
  } catch (e) {
    return sanitized.value
  }
})

/** 暂停态：冻结 SVG 动画（保留元素与当前帧）。 */
function syncPauseState() {
  const el = containerRef.value
  if (!el) return
  const svg = el.querySelector('svg')
  if (!svg) return
  try {
    if (isPaused.value && typeof svg.pauseAnimations === 'function') svg.pauseAnimations()
    else if (!isPaused.value && typeof svg.unpauseAnimations === 'function') svg.unpauseAnimations()
  } catch (e) {
    /* 某些环境不支持 SMIL 控制，忽略即可（静态首帧仍完整） */
  }
}

watch([isPaused, renderedSvg], () => {
  // 下一帧再同步，确保 DOM 已更新
  setTimeout(syncPauseState, 0)
})

// 初始就是暂停态时，watch 的 immediate 触发发生在 ref 挂载前——
// 挂载后再同步一次，保证「刷新前已暂停」的偏好也能冻结首帧。
onMounted(() => {
  setTimeout(syncPauseState, 0)
})

onBeforeUnmount(() => {
  const el = containerRef.value
  const svg = el && el.querySelector('svg')
  if (svg && typeof svg.pauseAnimations === 'function') svg.pauseAnimations()
})

/** 对外的可读状态文本（供无障碍与测试用）。 */
const stateText = computed(() => {
  if (hostError.value) return '导读不可用'
  if (isStatic.value) return '静态态（系统减少动态）'
  if (isPaused.value) return '已暂停'
  return '动效播放中'
})
</script>

<template>
  <figure class="smil-frame" :data-state="stateText">
    <!-- 错误态：真实原因 + 不阻塞正文 -->
    <el-alert
      v-if="hostError"
      class="frame-error"
      type="warning"
      :closable="false"
      show-icon
      :title="`导读图不可用：${hostError}`"
    />

    <!-- 正常态 -->
    <template v-else>
      <div ref="containerRef" class="frame-body">
        <div class="svg-host" v-html="renderedSvg"></div>
      </div>

      <figcaption class="frame-caption">
        <span class="cap-text">{{ caption }}</span>
        <span class="cap-state">{{ stateText }}</span>
        <el-button
          v-if="!isStatic"
          size="small"
          text
          type="primary"
          id="btn-toggle-motion"
          :aria-pressed="isPaused"
          @click="prefs.togglePause()"
        >
          {{ isPaused ? '播放动效' : '暂停动效' }}
        </el-button>
      </figcaption>
    </template>
  </figure>
</template>

<style scoped>
.smil-frame { margin: 0; display: flex; flex-direction: column; gap: 6px; }
.frame-body { display: flex; flex-direction: column; gap: 6px; }
.svg-host { width: 100%; }
.svg-host :deep(svg) { width: 100%; height: auto; display: block; }
.frame-caption {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 11.5px;
  color: var(--muted);
  flex-wrap: wrap;
}
.cap-text { flex: 1; min-width: 0; }
.cap-state {
  padding: 1px 8px;
  border-radius: 9px;
  background: var(--gray-bg);
  color: var(--gray);
  white-space: nowrap;
}
.frame-error :deep(.el-alert__title) { font-size: 12.5px; }
</style>
