/** 通用格式化工具（与原单 HTML 工作台的同名函数口径一致）。 */

/** HTML 转义（模板里用 v-text / 插值已自动转义，此处保留给需要拼字符串的场景）。 */
export const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"]/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c],
  )

/** 时间格式化：无效值原样返回。 */
export function fmtT(s) {
  if (!s) return '–'
  const d = new Date(s)
  return isNaN(d.getTime()) ? s : d.toLocaleString('zh-CN', { hour12: false })
}

/** 字节数 → 人类可读。 */
export function fmtSize(b) {
  if (b == null) return ''
  if (b < 1024) return b + ' B'
  if (b < 1024 * 1024) return (b / 1024).toFixed(1) + ' KB'
  return (b / 1024 / 1024).toFixed(1) + ' MB'
}

/** Run 列表的节点排序顺序（与原页面 NODE_ORDER 一致）。 */
export const NODE_ORDER = [
  'N0',
  'N1',
  'N2',
  'N3',
  'N4',
  'N4.5',
  'N5',
  'N6',
  'N7',
  'N8',
  'N9',
]

export function sortNodes(nodes) {
  return (nodes || []).slice().sort(
    (a, b) => NODE_ORDER.indexOf(a.node_key) - NODE_ORDER.indexOf(b.node_key),
  )
}

/** 阶段状态 → 语义色类名（与原页面 STAGE_STATUS_CLS 一致）。 */
export const STAGE_STATUS_CLS = {
  DONE: 'st-DONE',
  IN_PROGRESS: 'st-RUNNING',
  PENDING: 'st-PENDING',
}

/** 采集阶段的中文说明（与原页面 PHASE_TEXT 一致）。 */
export const PHASE_TEXT = {
  starting: '正在准备采集…',
  connecting: '正在接管调试浏览器（CDP）…',
  searching: '正在抖音页检索关键词…',
  collecting: '正在采集内容与评论…',
  done: '采集完成',
  failed: '采集失败',
  idle: '等待采集开始…',
}

/** 阶段进度回退静态文案（后端不可达时用；必须保留「展示态」标记）。 */
export const STAGE_FACTS = [
  ['P0 准备', '对标池 234/30 ✅ · T1 search 累计见台账（≥255 条）'],
  ['P1 对标', '—（后端不可达，实况未知）'],
  ['P2 定位', '—'],
  ['P3 起量', '—'],
  ['P4 迭代', '—'],
  ['P5 转化', '—'],
  ['P6 收口', '—'],
]
