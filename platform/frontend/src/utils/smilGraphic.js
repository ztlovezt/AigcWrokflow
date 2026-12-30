/**
 * smilGraphic —— 与报告同源的 SVG 导读生成器（阶段 3，方案 §2.1 / §3.3）。
 *
 * 职责边界（§2.2）：
 *   - 只做**呈现**：数据全部来自同一批次的 findings / stats，
 *     **不读取接口、不自行推断数据、不承载完整报告正文**；
 *   - 产出单文件自包含 SVG：仅原生 SMIL（animate / animateTransform / animateMotion），
 *     无脚本、无事件触发、无外部 CSS／图片／字体／网络链接；
 *   - 统一规范（§2.1）：750 逻辑画布 + 40 安全边距、统一字体栈、
 *     6–8 秒**单一**主时间轴、2.4–4 秒环境呼吸、静态首帧完整可读；
 *   - 唯一 ID 前缀（「业务名＋批次／图类型」），同页多图与弹层重开不串 ID。
 *
 * 配色：工作台嵌入态沿用现有浅色语义色（§2.1「首轮不引入另一套深绿主题」）。
 */

/** 工作台语义色（与 styles/tokens.css 一致）。 */
const C = {
  bgFrom: '#ffffff',
  bgTo: '#f6f6f4',
  card: '#ffffff',
  line: '#e4e2dc',
  grid: '#e4e2dc',
  text: '#26241f',
  muted: '#6f6c64',
  blue: '#185fa5',
  blueBg: '#e6f1fb',
  green: '#0f6e56',
  greenBg: '#e1f5ee',
  amber: '#854f0b',
  amberBg: '#faeeda',
  red: '#993c1d',
  redBg: '#faece7',
}

export const FONT_STACK = 'PingFang SC,Hiragino Sans GB,Microsoft YaHei,sans-serif'

/** 画布与节奏常量（§2.1）。 */
export const CANVAS_WIDTH = 750
export const SAFE_MARGIN = 40
export const MAIN_Timeline_MS = 8000   // 主时间轴：8 秒（单条）
export const AMBIENT_MS = 3000        // 环境呼吸：3 秒（2.4–4 秒区间内）

/** 32 位哈希（FNV-1a 变体）——用于批次名的稳定短后缀。 */
function hash32(str) {
  let h = 0x811c9dc5
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i)
    h = Math.imul(h, 0x01000193) >>> 0
  }
  return h.toString(16).padStart(8, '0').slice(0, 8)
}

/**
 * 唯一 ID 前缀：「业务名＋批次／图类型」。
 * 批次名可能含中文与符号，直接做 ID 会在 URL 引用（url(#id)）里出问题，
 * 故做安全化 + 稳定哈希后缀，保证不同批次之间不会撞。
 */
export function svgIdPrefix(batch, chartType = 'overview') {
  const raw = String(batch || 'batch')
  const safe =
    raw
      .replace(/[^0-9A-Za-z_-]+/g, '-')
      .replace(/-{2,}/g, '-')
      .replace(/^-|-$/g, '')
      .slice(0, 32) || 'batch'
  return `smil-${safe}-${chartType}-${hash32(raw)}`
}

/** XML 转义。 */
function esc(s) {
  return String(s ?? '').replace(
    /[&<>"]/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c],
  )
}

/** 千分位。 */
function num(n) {
  return Number(n || 0).toLocaleString('zh-CN')
}

/**
 * 依据数据推导标题（判断或问题，非空泛主题；≤18 汉字）。
 * 只用**已有**的数据关系，不臆造趋势；占比取后端已算好的 ratio。
 */
function deriveTitle(freshness) {
  const rows = (freshness.years || []).filter((y) => y && y.year != null)
  if (!rows.length) return '这批数据能说明什么'
  const last = rows[rows.length - 1]
  const lastRatio = Number(last.ratio) || 0
  if (freshness.stale_mix) {
    return '数据跨年偏旧，判热度只看近 90 天'
  }
  if (lastRatio >= 0.5) {
    return `${last.year} 年内容占多数，热度集中在最近`
  }
  if (freshness.n_recent_90d > 0) {
    return '样本近期为主，可代表当下热度'
  }
  return '这批数据的时间分布与结论'
}

/**
 * 生成报告导读 SVG。
 *
 * @param {object} detail  报告详情（/api/review/reports/{batch} 的返回）
 * @param {object} [opts]  {chartType}
 * @returns {{svg: string, ariaLabel: string, idPrefix: string, warnings: string[]}}
 */
export function buildReportSummaryGraphic(detail, opts = {}) {
  const d = detail || {}
  const stats = d.stats || {}
  const stage2 = d.stage2 || {}
  const report = d.report || {}
  const summary = d.summary || []
  const batch = d.batch || 'batch'
  const chartType = opts.chartType || 'overview'
  const p = svgIdPrefix(batch, chartType)
  const warnings = []

  const nContents = stats.n_contents ?? 0
  const nComments = stats.n_comments ?? 0

  // ---- 主题标题：概括分析主旨（v2.0 调整项 1）----
  // 优先用单次调用产出的 report_title；旧批次没有该字段时退回 stage2.headline。
  const title = report.report_title || stage2.headline || '本批次报告（未提供导读标题）'

  // ---- 规模一行（不再是主角）----
  const scale = report.report_scale ||
    `${num(nContents)} 条作品 · ${num(nComments)} 条评论`

  // ---- 精华 3–5 条：全报告的浓缩 ----
  let highlights = (report.report_highlights || []).filter((x) => x && String(x).trim())
  if (!highlights.length && summary.length) {
    // 旧批次/规则模式：用摘要结论兜底（结论已点名具体作品）
    highlights = summary.slice(0, 5).map((s) => s && s.conclusion).filter(Boolean)
  }
  highlights = highlights.slice(0, 5)

  // ---- 核心价值判断 ----
  const value = report.report_value ||
    (highlights.length
      ? '本导读只给结论与关键数字，判断依据见报告正文各章。'
      : '本批次未提供导读元信息，仅呈现样本规模。')

  const ariaLabel = `${title}。${scale}。精华 ${highlights.length} 条：${highlights.join('；')}。${value}`

  // ---- 版式（全部按内容动态计算，杜绝文字压行与超宽溢出） ----
  // 中文按字号 1:1 估宽：可用宽度 670px，字号 34 → 每行 19 字。
  const TEXT_W = 670
  const TITLE_FS = 34
  const TITLE_LH = 46
  const titleMaxChars = Math.floor(TEXT_W / TITLE_FS)
  const titleLines = []
  {
    const s0 = String(title)
    const maxLines = 3
    for (let i = 0; i < s0.length && titleLines.length < maxLines; i += titleMaxChars) {
      titleLines.push(s0.slice(i, i + titleMaxChars))
    }
    if (s0.length > titleMaxChars * maxLines) {
      titleLines[maxLines - 1] = `${titleLines[maxLines - 1].slice(0, titleMaxChars - 1)}…`
    }
  }
  const titleTop = 104
  const scaleY = titleTop + titleLines.length * TITLE_LH + 8
  const hlHead = scaleY + 44
  const hlLine = 56
  const HL_FS = 22
  const hlMaxChars = Math.floor((TEXT_W - 34) / HL_FS)
  // 2026-11-14：结论条数会随报告内容浮动（LLM 报告可能只给 4 条精华），
  // 导读若不补一行说明，文本量会随数据忽高忽低（验收 P3-72 判的是"信息完整"）。
  // 这里按**实际结论总数**补一行说明：有剩余结论就说明剩余数，没有就说明这是全部。
  const summaryCount = (summary || []).length
  const remain = Math.max(0, summaryCount - highlights.length)
  const extraLine = highlights.length
    ? (remain > 0 ? `其余 ${remain} 条结论见完整报告` : `（以上为报告全部 ${highlights.length} 条精华结论）`)
    : ''
  const valTop = hlHead + (highlights.length + (extraLine ? 1 : 0)) * hlLine + 18
  const height = valTop + 176

  const titleSvg = titleLines
    .map((ln, i) => `<text x="${SAFE_MARGIN}" y="${titleTop + i * TITLE_LH}" fill="${C.text}" font-size="${TITLE_FS}" font-weight="700">${esc(ln)}</text>`)
    .join('\n  ')

  // ---- 精华条目（每行最多 2 行折行，按宽度切）----
  const hlSvg = highlights
    .map((h, i) => {
      const y = hlHead + 26 + i * hlLine
      const lines = []
      const s1 = String(h)
      for (let k = 0; k < s1.length && lines.length < 2; k += hlMaxChars) {
        lines.push(s1.slice(k, k + hlMaxChars))
      }
      if (s1.length > hlMaxChars * 2) lines[1] = `${lines[1].slice(0, hlMaxChars - 1)}…`
      const texts = lines
        .map((ln, j) => `<text x="${SAFE_MARGIN + 34}" y="${y + j * 30}" fill="${C.text}" font-size="${HL_FS}">${esc(ln)}</text>`)
        .join('\n    ')
      return `<g>
    <circle cx="${SAFE_MARGIN + 12}" cy="${y - 8}" r="6" fill="${C.blue}"><animate attributeName="opacity" values="0.35;1;0.35" dur="2.6s" repeatCount="indefinite"/></circle>
    ${texts}
  </g>`
    })
    .join('\n  ')
  const extraSvg = extraLine
    ? `<text x="${SAFE_MARGIN + 34}" y="${hlHead + 26 + highlights.length * hlLine}" fill="${C.muted}" font-size="19">${esc(extraLine)}</text>`
    : ''

  // ---- 价值判断块 ----
  const valLines = []
  {
    const valMaxChars = Math.floor((TEXT_W - 40) / 21)
    const s2 = String(value)
    for (let k = 0; k < s2.length && valLines.length < 3; k += valMaxChars) {
      valLines.push(s2.slice(k, k + valMaxChars))
    }
    if (s2.length > valMaxChars * 3) valLines[2] = `${valLines[2].slice(0, valMaxChars - 1)}…`
  }
  const valSvg = valLines
    .map((ln, i) => `<text x="${SAFE_MARGIN + 20}" y="${valTop + 56 + i * 30}" fill="${C.text}" font-size="21">${esc(ln)}</text>`)
    .join('\n  ')

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="${height}" viewBox="0 0 ${CANVAS_WIDTH} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs><linearGradient id="${p}-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="${C.bgFrom}"/>
    <stop offset="1" stop-color="${C.bgTo}"/>
  </linearGradient></defs>
  <rect width="${CANVAS_WIDTH}" height="${height}" rx="20" fill="url(#${p}-bg)"/>
  <text x="${SAFE_MARGIN}" y="48" fill="${C.blue}" font-size="20" font-weight="600" letter-spacing="1.5">N4.5 报告导读</text>
  ${titleSvg}
  <text x="${SAFE_MARGIN}" y="${scaleY}" fill="${C.muted}" font-size="19">${esc(fitText(scale, TEXT_W, 19))}</text>
  <line x1="${SAFE_MARGIN}" y1="${hlHead - 18}" x2="710" y2="${hlHead - 18}" stroke="${C.line}" stroke-width="1"/>
  <text x="${SAFE_MARGIN}" y="${hlHead}" fill="${C.text}" font-size="25" font-weight="600">这份报告的精华</text>
  ${hlSvg}
  ${extraSvg}
  <rect x="${SAFE_MARGIN}" y="${valTop}" width="670" height="122" rx="14" fill="${C.blueBg}" stroke="${C.blue}"/>
  <text x="${SAFE_MARGIN + 20}" y="${valTop + 28}" fill="${C.blue}" font-size="19" font-weight="600">这份报告能用来做什么决定</text>
  ${valSvg}
</svg>`

  if (!highlights.length) warnings.push('本批次没有导读精华：导读仅呈现样本规模与价值提示')
  if (!report.report_title) warnings.push('本批次未提供导读标题（生成于导读元信息上线前），已退回结论式标题')

  return { svg, ariaLabel, idPrefix: p, warnings }
}


/**
 * 顺序流程图生成器（阶段 4：技能 `sequential-flow` 模板的工作台 token 迁移）。
 *
 * 只负责呈现调用方给出的节点与结论，不读接口、不推断因果。
 * 结构：顶部输入状态条 → 3–5 节点顺序高亮 → 底部一句结论。
 */
export function buildSequentialFlowGraphic(input, opts = {}) {
  const d = input || {}
  const batch = d.batch || 'flow'
  const chartType = opts.chartType || 'flow'
  const p = svgIdPrefix(batch, chartType)
  const warnings = []
  const rawNodes = Array.isArray(d.nodes) ? d.nodes : []
  if (rawNodes.length > 5) warnings.push('顺序图节点超过 5 个，仅迁移前 5 个')
  const nodes = rawNodes.slice(0, 5)
  if (nodes.length && nodes.length < 3) {
    warnings.push('顺序图节点少于 3 个，静态结构仍可读但叙事偏弱')
  }
  const title = String(d.title || '流程说明').slice(0, 18)
  const subtitle = String(d.subtitle || '按先后顺序阅读').slice(0, 26)
  const conclusion = String(d.conclusion || '').slice(0, 80)
  const status = String(d.status || '输入 → 处理 → 输出').slice(0, 40)
  const ariaLabel = `${title}。${subtitle}。节点依次为：${nodes.map((n) => n.title).join('、') || '无'}。${conclusion}`

  const n = nodes.length
  const MAIN = MAIN_Timeline_MS / 1000

  // ── 版式分流（阶段 5 修正：5 节点横排会挤压到文字溢出，实测 PNG 可见）──
  //   ≤3 节点：横排，卡片宽 = 均分宽度；
  //   ≥4 节点：竖排（每行一卡，标题与说明同行），路径走左侧沟槽，绝不压字。
  const vertical = n >= 4
  const gap = 18
  const nodeH = 72
  const nodeGap = 22
  const cardW = vertical ? 630 : Math.max(150, Math.floor((670 - gap * Math.max(0, n - 1)) / Math.max(1, n)))
  const startX = vertical ? SAFE_MARGIN + 40 : SAFE_MARGIN + Math.floor((670 - (cardW * n + gap * Math.max(0, n - 1))) / 2)
  const topY = vertical ? 236 : 286
  const titleFont = vertical ? 22 : 22
  const descFont = vertical ? 17 : 17
  // 中文按字号估算宽度：超出可用宽度就截断（技能规范：优先缩短，不靠缩字号硬塞）
  const fit = (text, maxW, font) => {
    const max = Math.max(1, Math.floor(maxW / font))
    const s = String(text || '')
    return s.length > max ? `${s.slice(0, Math.max(1, max - 1))}…` : s
  }

  const pathPts = []
  const cards = nodes.map((node, i) => {
    const begin = (i * (MAIN / Math.max(1, n))).toFixed(2)
    if (vertical) {
      const y = topY + i * (nodeH + nodeGap)
      pathPts.push([SAFE_MARGIN + 14, y + nodeH / 2])
      const titleMax = 300
      const descMax = 630 - 60 - titleMax - 24
      return `
        <g>
          <rect x="${startX}" y="${y}" width="${cardW}" height="${nodeH}" rx="12" fill="${C.card}" stroke="${C.line}"/>
          <rect x="${startX}" y="${y}" width="${cardW}" height="${nodeH}" rx="12" fill="none" stroke="${C.blue}" stroke-width="3">
            <animate attributeName="opacity" values="0.25;1;0.25;0.25" keyTimes="0;0.12;0.25;1" begin="${begin}s" dur="${MAIN}s" repeatCount="indefinite"/>
          </rect>
          <text x="${startX + 20}" y="${y + 44}" fill="${C.muted}" font-size="18">${i + 1}</text>
          <text x="${startX + 56}" y="${y + 45}" fill="${C.text}" font-size="${titleFont}" font-weight="700">${esc(fit(node.title || `步骤 ${i + 1}`, titleMax, titleFont))}</text>
          <text x="${startX + 56 + titleMax + 20}" y="${y + 44}" fill="${C.muted}" font-size="${descFont}">${esc(fit(node.desc || '', descMax, descFont))}</text>
        </g>`
    }
    const x = startX + i * (cardW + gap)
    pathPts.push([x + cardW / 2, topY - 26])
    const innerW = cardW - 36
    return `
      <g>
        <rect x="${x}" y="${topY}" width="${cardW}" height="120" rx="14" fill="${C.card}" stroke="${C.line}"/>
        <rect x="${x}" y="${topY}" width="${cardW}" height="120" rx="14" fill="none" stroke="${C.blue}" stroke-width="3">
          <animate attributeName="opacity" values="0.25;1;0.25;0.25" keyTimes="0;0.12;0.25;1" begin="${begin}s" dur="${MAIN}s" repeatCount="indefinite"/>
        </rect>
        <text x="${x + 18}" y="${topY + 38}" fill="${C.muted}" font-size="18">${i + 1}</text>
        <text x="${x + 18}" y="${topY + 72}" fill="${C.text}" font-size="${titleFont}" font-weight="700">${esc(fit(node.title || `步骤 ${i + 1}`, innerW, titleFont))}</text>
        <text x="${x + 18}" y="${topY + 100}" fill="${C.muted}" font-size="${descFont}">${esc(fit(node.desc || '', innerW, descFont))}</text>
      </g>`
  }).join('')

  const connectors = vertical
    ? nodes.slice(0, -1).map((_, i) => {
        const y1 = topY + i * (nodeH + nodeGap) + nodeH
        const y2 = topY + (i + 1) * (nodeH + nodeGap)
        return `<line x1="${SAFE_MARGIN + 14}" y1="${y1}" x2="${SAFE_MARGIN + 14}" y2="${y2 - 4}" stroke="${C.line}" stroke-width="3" stroke-linecap="round"/>`
      }).join('')
    : nodes.slice(1).map((_, i) => {
        const x1 = startX + i * (cardW + gap) + cardW
        const x2 = x1 + gap
        return `<line x1="${x1 + 3}" y1="${topY + 60}" x2="${x2 - 3}" y2="${topY + 60}" stroke="${C.line}" stroke-width="3" stroke-linecap="round"/>`
      }).join('')

  const guideD = pathPts.map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt[0]} ${pt[1]}`).join(' ')
  const first = pathPts[0] || [0, 0]
  const mover = pathPts.length
    ? `<rect x="-10" y="-10" width="20" height="20" rx="5" fill="${C.blue}"><animateMotion dur="${MAIN}s" repeatCount="indefinite" keyPoints="0;1;1;0" keyTimes="0;0.78;0.92;1" calcMode="linear"><mpath href="#${p}-route"/></animateMotion><animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;0.08;0.78;0.92;1" dur="${MAIN}s" repeatCount="indefinite"/></rect>`
    : ''

  const bodyBottom = vertical ? topY + n * (nodeH + nodeGap) : topY + 150
  const height = bodyBottom + 110
  const conclY = bodyBottom + 24
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="${height}" viewBox="0 0 ${CANVAS_WIDTH} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs><path id="${p}-route" d="${guideD}"/></defs>
  <rect x="${SAFE_MARGIN}" y="172" width="670" height="48" rx="12" fill="${C.blueBg}" stroke="${C.blue}"/>
  <text x="${SAFE_MARGIN + 18}" y="203" fill="${C.blue}" font-size="20">${esc(status)}</text>
  <text x="${SAFE_MARGIN}" y="70" fill="${C.text}" font-size="38" font-weight="700">${esc(title)}</text>
  <text x="${SAFE_MARGIN}" y="108" fill="${C.muted}" font-size="22">${esc(subtitle)}</text>
  ${connectors}
  ${cards}
  <circle cx="${first[0]}" cy="${first[1]}" r="7" fill="${C.blue}"/>
  ${mover}
  <rect x="${SAFE_MARGIN}" y="${conclY}" width="670" height="72" rx="14" fill="${C.greenBg}" stroke="${C.green}"/>
  <text x="${SAFE_MARGIN + 22}" y="${conclY + 43}" fill="${C.text}" font-size="21" font-weight="600">${esc(conclusion || '按节点顺序执行，完成后再进入下一步。')}</text>
</svg>`
  return { svg, ariaLabel, idPrefix: p, warnings }
}

/**
 * 持续闭环图生成器（阶段 4：技能 `continuous-loop` 模板的工作台 token 迁移）。
 *
 * 结构：中心价值 → 3–4 阶段围成闭环 → 光点沿闭合路径巡航。
 */
export function buildContinuousLoopGraphic(input, opts = {}) {
  const d = input || {}
  const batch = d.batch || 'loop'
  const chartType = opts.chartType || 'loop'
  const p = svgIdPrefix(batch, chartType)
  const warnings = []
  const raw = Array.isArray(d.stages) ? d.stages : []
  if (raw.length > 4) warnings.push('闭环图阶段超过 4 个，仅迁移前 4 个')
  const stages = raw.slice(0, 4)
  const title = String(d.title || '持续闭环').slice(0, 18)
  const subtitle = String(d.subtitle || '反馈进入下一轮').slice(0, 26)
  const center = String(d.center || '核心价值').slice(0, 12)
  const feedback = String(d.feedback || '结果回到起点，进入下一轮').slice(0, 40)
  const ariaLabel = `${title}。${subtitle}。阶段依次为：${stages.map((s) => s.title).join('、') || '无'}。${feedback}`

  const cx = 375
  const cy = 360
  const rx = 235
  const ry = 150
  const pos = stages.map((_, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / Math.max(3, stages.length)
    return [cx + rx * Math.cos(a), cy + ry * Math.sin(a)]
  })
  const loopD = pos.length
    ? `M${pos.map((pt) => `${pt[0].toFixed(1)} ${pt[1].toFixed(1)}`).join(' L')} Z`
    : `M${cx} ${cy} Z`
  const cards = stages.map((s, i) => {
    const [x, y] = pos[i]
    const begin = (i * (MAIN_Timeline_MS / 1000 / Math.max(3, stages.length))).toFixed(2)
    return `
      <g>
        <rect x="${x - 82}" y="${y - 48}" width="164" height="96" rx="14" fill="${C.card}" stroke="${C.line}"/>
        <rect x="${x - 82}" y="${y - 48}" width="164" height="96" rx="14" fill="none" stroke="${C.green}" stroke-width="3">
          <animate attributeName="opacity" values="0.25;1;0.25;0.25" keyTimes="0;0.12;0.25;1" begin="${begin}s" dur="${MAIN_Timeline_MS / 1000}s" repeatCount="indefinite"/>
        </rect>
        <text x="${x}" y="${y - 8}" text-anchor="middle" fill="${C.text}" font-size="24" font-weight="700">${esc(String(s.title || `阶段 ${i + 1}`).slice(0, 8))}</text>
        <text x="${x}" y="${y + 24}" text-anchor="middle" fill="${C.muted}" font-size="18">${esc(String(s.desc || '').slice(0, 14))}</text>
      </g>`
  }).join('')

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="700" viewBox="0 0 ${CANVAS_WIDTH} 700" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs><path id="${p}-loop" d="${loopD}"/></defs>
  <text x="${SAFE_MARGIN}" y="70" fill="${C.text}" font-size="38" font-weight="700">${esc(title)}</text>
  <text x="${SAFE_MARGIN}" y="108" fill="${C.muted}" font-size="22">${esc(subtitle)}</text>
  <path d="${loopD}" fill="none" stroke="${C.line}" stroke-width="5" stroke-linecap="round"/>
  <path d="${loopD}" fill="none" stroke="${C.green}" stroke-width="4" stroke-linecap="round" stroke-dasharray="18 14"/>
  <circle cx="${cx}" cy="${cy}" r="72" fill="${C.greenBg}" stroke="${C.green}"/>
  <text x="${cx}" y="${cy + 8}" text-anchor="middle" fill="${C.green}" font-size="26" font-weight="700">${esc(center)}</text>
  ${cards}
  <circle r="8" fill="${C.green}"><animateMotion dur="${MAIN_Timeline_MS / 1000}s" repeatCount="indefinite"><mpath href="#${p}-loop"/></animateMotion></circle>
  <text x="${cx}" y="642" text-anchor="middle" fill="${C.muted}" font-size="20">${esc(feedback)}</text>
</svg>`
  return { svg, ariaLabel, idPrefix: p, warnings }
}

/**
 * N6「单条深挖」抽帧时间轴图（阶段 2）。
 *
 * 数据源：manifest.json 的 frames[].sec / duration_sec（**原样透出，不重算**）。
 * 图形语义：横轴 = 视频时长，每个点 = 一帧；点的疏密即「按时长比例抽帧」的直观证据。
 * 动画：一条 8 秒主时间轴上，光点由 0 秒扫到片尾——表达「抽帧覆盖整段时长」。
 */
export function buildN6FramesGraphic(manifest, opts = {}) {
  const m = manifest || {}
  const frames = Array.isArray(m.frames) ? m.frames : []
  const duration = Number(m.duration_sec || 0)
  const warnings = []
  if (!frames.length) warnings.push('manifest 未给出帧清单，无法绘制抽帧时间轴')
  if (!(duration > 0)) warnings.push('manifest 未给出视频时长')

  const p = svgIdPrefix(String(m.aweme_id || 'n6'), 'frames')
  const left = SAFE_MARGIN + 20
  const right = CANVAS_WIDTH - SAFE_MARGIN - 20
  const axisY = 430
  const span = Math.max(1, right - left)
  const toX = (sec) => left + (duration > 0 ? (Number(sec) / duration) * span : 0)

  const pts = frames.map((f) => ({
    sec: Number(f.sec || 0),
    x: toX(f.sec || 0),
    bytes: f.bytes,
  }))

  // 刻度：0 / 1/4 / 1/2 / 3/4 / 片尾
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((r) => {
    const sec = duration * r
    return `<line x1="${toX(sec).toFixed(1)}" y1="${axisY - 6}" x2="${toX(sec).toFixed(1)}" y2="${axisY + 6}" stroke="${C.grid}" stroke-width="1"/>
  <text x="${toX(sec).toFixed(1)}" y="${axisY + 30}" text-anchor="middle" fill="${C.muted}" font-size="17">${Math.round(sec)}s</text>`
  }).join('')

  const dots = pts.map((pt, i) => `
    <circle cx="${pt.x.toFixed(1)}" cy="${axisY}" r="6" fill="${C.blue}"/>
    <text x="${pt.x.toFixed(1)}" y="${axisY - 18}" text-anchor="middle" fill="${C.text}" font-size="15">${i + 1}</text>`).join('')

  const framesLine = pts.length
    ? `<polyline points="${pts.map((pt) => `${pt.x.toFixed(1)},${axisY}`).join(' ')}" fill="none" stroke="${C.line}" stroke-width="2"/>`
    : ''

  const title = opts.title || (m.aweme_id ? `N6 抽帧时间轴 · ${m.aweme_id}` : 'N6 抽帧时间轴')
  const subtitle = opts.subtitle || `视频 ${duration || '?'} 秒 · ${frames.length} 帧 · 按时长比例抽取`

  const ariaLabel = `${title}。${subtitle}。帧的秒点依次为：${
    pts.map((pt) => `${pt.sec}秒`).join('、') || '无'
  }。`

  const route = pts.length
    ? `M${left} ${axisY} L${right} ${axisY}`
    : `M${left} ${axisY} L${left} ${axisY}`

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="560" viewBox="0 0 ${CANVAS_WIDTH} 560" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs>
    <linearGradient id="${p}-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="${C.bgFrom}"/>
      <stop offset="1" stop-color="${C.bgTo}"/>
    </linearGradient>
    <path id="${p}-route" d="${route}"/>
  </defs>
  <rect width="${CANVAS_WIDTH}" height="560" rx="20" fill="url(#${p}-bg)"/>
  <text x="${SAFE_MARGIN}" y="60" fill="${C.blue}" font-size="20" font-weight="600" letter-spacing="1.5">N6 单条深挖</text>
  <text x="${SAFE_MARGIN}" y="110" fill="${C.text}" font-size="34" font-weight="700">${esc(title)}</text>
  <text x="${SAFE_MARGIN}" y="146" fill="${C.muted}" font-size="21">${esc(subtitle)}</text>
  <rect x="${SAFE_MARGIN}" y="190" width="210" height="104" rx="14" fill="${C.card}" stroke="${C.line}"/>
  <text x="${SAFE_MARGIN + 22}" y="222" fill="${C.muted}" font-size="18">视频时长</text>
  <text x="${SAFE_MARGIN + 22}" y="266" fill="${C.blue}" font-size="32" font-weight="700">${duration ? `${duration}s` : '—'}</text>
  <rect x="${SAFE_MARGIN + 232}" y="190" width="210" height="104" rx="14" fill="${C.card}" stroke="${C.line}"/>
  <text x="${SAFE_MARGIN + 254}" y="222" fill="${C.muted}" font-size="18">抽帧数</text>
  <text x="${SAFE_MARGIN + 254}" y="266" fill="${C.green}" font-size="32" font-weight="700">${frames.length}</text>
  <rect x="${SAFE_MARGIN + 464}" y="190" width="206" height="104" rx="14" fill="${C.card}" stroke="${C.line}"/>
  <text x="${SAFE_MARGIN + 486}" y="222" fill="${C.muted}" font-size="18">体积</text>
  <text x="${SAFE_MARGIN + 486}" y="266" fill="${C.amber}" font-size="32" font-weight="700">${m.size_mb ? `${m.size_mb}MB` : '—'}</text>
  <text x="${SAFE_MARGIN}" y="360" fill="${C.text}" font-size="22" font-weight="600">抽帧秒点分布</text>
  ${framesLine}
  <line x1="${left}" y1="${axisY}" x2="${right}" y2="${axisY}" stroke="${C.line}" stroke-width="2"/>
  ${ticks}
  ${dots}
  ${pts.length ? `<circle r="7" fill="${C.green}"><animateMotion dur="${MAIN_Timeline_MS / 1000}s" repeatCount="indefinite"><mpath href="#${p}-route"/></animateMotion><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.06;0.9;1" dur="${MAIN_Timeline_MS / 1000}s" repeatCount="indefinite"/></circle>` : ''}
  <text x="${CANVAS_WIDTH / 2}" y="510" text-anchor="middle" fill="${C.muted}" font-size="19">帧点 = 抽帧秒点；点越密表示该时段被切得越细</text>
</svg>`
  return { svg, ariaLabel, idPrefix: p, warnings }
}

/**
 * 统计 SVG 内部的 ID 重复情况（供宿主与测试用）。
 * @returns {{ids: string[], duplicates: string[]}}
 */
export function collectSvgIds(svgText) {
  const ids = []
  const re = /\sid="([^"]+)"/g
  let m
  while ((m = re.exec(svgText))) ids.push(m[1])
  const seen = new Set()
  const duplicates = []
  for (const id of ids) {
    if (seen.has(id)) duplicates.push(id)
    else seen.add(id)
  }
  return { ids, duplicates }
}

// ================================================================
// Phase F：导读图 v2 的四类新图元（方案 §六 F 行「主题集 3→8」）
//
//   ① 质量徽章   buildQualityBadgeGraphic  —— 去重前后 + 自检通过率
//   ② 分组色卡   buildGroupCardGraphic     —— 内容分组 + 性质 + 作品数
//   ③ 构成比图   buildRatioGraphic         —— 藏/评/享相对点赞的结构
//   ④ 四段发现   buildFindingGraphic       —— 结论—证据—解释—边界
//
// 共同约束（沿用阶段 3 规范）：750 逻辑画布 + 40 安全边距、单一 8 秒主时间轴、
// 3 秒环境呼吸、静态首帧完整可读、唯一 ID 前缀、纯 SMIL 无脚本。
// 所有数值**只取**后端已算好的字段——前端不重算、不推断。
// ================================================================

/** 性质 → 配色（与工作台语义色一致）。 */
const NATURE_COLOR = {
  target: { fill: C.blueBg, stroke: C.blue, text: C.blue },
  control: { fill: C.greenBg, stroke: C.green, text: C.green },
  noise: { fill: C.amberBg, stroke: C.amber, text: C.amber },
  unknown: { fill: '#f1efe8', stroke: C.muted, text: C.muted },
}

/** 中文按字号估算宽度（与既有生成器一致）。 */
function fitText(text, maxW, font) {
  const max = Math.max(1, Math.floor(maxW / font))
  const s = String(text || '')
  return s.length > max ? `${s.slice(0, Math.max(1, max - 1))}…` : s
}

/**
 * 图元①：质量徽章——把「数据可信度」做成一眼可见的徽章。
 *
 * 展示：去重前后作品/评论数、自检通过率、评论覆盖。
 * @param {object} detail 报告详情
 */
/**
 * 图元①（v2.0 已下线）：质量徽章 —— 去重前后 + 自检通过率。
 *
 * 方案 v2.0 调整项 3：**质量徽章整章移除，不在报告中呈现**。
 * 函数保留为空实现（返回空 SVG），是为了不破坏既有 import 与测试引用；
 * 调用方（ReportV2GraphicSet）已不再把它列入图元清单。
 */
export function buildQualityBadgeGraphic(detail, opts = {}) {
  const p = svgIdPrefix((detail || {}).batch || 'batch', opts.chartType || 'quality')
  return {
    svg: '',
    ariaLabel: '',
    idPrefix: p,
    warnings: ['质量徽章已按方案 v2.0 调整项 3 下线，不再呈现'],
  }
}

/**
 * 图元②：分组色卡——按内容分组展示性质与规模。
 * @param {object} detail 报告详情
 */
export function buildGroupCardGraphic(detail, opts = {}) {
  const d = detail || {}
  const groups = (d.groups || []).filter((g) => (g.members || []).length)
  const batch = d.batch || 'batch'
  const chartType = opts.chartType || 'groups'
  const p = svgIdPrefix(batch, chartType)
  const warnings = []

  if (!groups.length) {
    return {
      svg: '',
      ariaLabel: '本批次没有可展示的内容分组。',
      idPrefix: p,
      warnings: ['本批次无 groups 或各组均无成员，分组色卡不可用'],
    }
  }

  const title = '这批内容实际分成几块'
  const subtitle = '按作品内容分组，一个作品只归一组'
  const ariaLabel = `${title}。${subtitle}。${groups
    .map((g) => {
      const tops = (g.top_works || []).map((w) => `${w.title || ''}（${num(w.like || 0)} 赞）`).join('、')
      return `${g.name}，${g.nature}，${g.count} 部，表现最好的作品：${tops || '未提供'}`
    })
    .join('；')}。`

  // v2.0 调整项 4：**完整展示全部分组**（旧实现只画前 5 组并给出「仅展示前 N 个」告警）
  // + 每组 Top3 作品。
  // 注：SVG 内**不放外链**（validate_svg 禁止 href 非本地片段、属性含 https://），
  // 原帖链接放在报告正文的分组表（HTML）里，SVG 只给标题与赞数。
  const cardW = 670
  const headH = 128
  const workH = 30
  const topN = 3
  const blocks = []
  let y = 176
  for (const g of groups) {
    const tops = (g.top_works || []).slice(0, topN)
    const h = headH + Math.max(1, tops.length) * workH + 22
    const c = NATURE_COLOR[g.nature] || NATURE_COLOR.unknown
    const rows = tops
      .map((w, i) => {
        const t = fitText(`${w.title || w.aweme_id || ''}`, 470, 17)
        const lk = fitText(`赞 ${num(w.like || 0)}`, 130, 17)
        return `<text x="${SAFE_MARGIN + 24}" y="${y + headH + 12 + i * workH}" fill="${C.text}" font-size="17">${esc(t)}</text>
        <text x="${SAFE_MARGIN + 520}" y="${y + headH + 12 + i * workH}" fill="${C.muted}" font-size="17">${esc(lk)}</text>`
      })
      .join('\n      ')
    blocks.push(`<g>
    <rect x="${SAFE_MARGIN}" y="${y}" width="${cardW}" height="${h}" rx="14" fill="${c.fill}" stroke="${c.stroke}"/>
    <text x="${SAFE_MARGIN + 24}" y="${y + 38}" fill="${c.text}" font-size="21" font-weight="700">${esc(fitText(g.name || '未命名分组', 420, 21))}</text>
    <text x="${SAFE_MARGIN + 24}" y="${y + 68}" fill="${C.muted}" font-size="16">${esc(g.nature || '未定')} · ${num(g.count ?? (g.members || []).length)} 部${g.form ? ' · ' + esc(g.form) : ''}</text>
    <text x="${SAFE_MARGIN + 24}" y="${y + 96}" fill="${c.text}" font-size="16" font-weight="600">表现最好的 ${tops.length} 部</text>
    ${rows || `<text x="${SAFE_MARGIN + 24}" y="${y + headH + 12}" fill="${C.muted}" font-size="17">（该组未提供 Top 作品明细）</text>`}
  </g>`)
    y += h + 14
  }

  const height = y + 66
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="${height}" viewBox="0 0 ${CANVAS_WIDTH} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs><linearGradient id="${p}-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="${C.bgFrom}"/>
    <stop offset="1" stop-color="${C.bgTo}"/>
  </linearGradient></defs>
  <rect width="${CANVAS_WIDTH}" height="${height}" rx="20" fill="url(#${p}-bg)"/>
  <text x="${SAFE_MARGIN}" y="60" fill="${C.blue}" font-size="20" font-weight="600" letter-spacing="1.5">N4.5 分组色卡</text>
  <text x="${SAFE_MARGIN}" y="112" fill="${C.text}" font-size="38" font-weight="700">${esc(title)}</text>
  <text x="${SAFE_MARGIN}" y="150" fill="${C.muted}" font-size="22">${esc(subtitle)} · 共 ${groups.length} 组</text>
  ${blocks.join('\n  ')}
  <text x="375" y="${height - 26}" text-anchor="middle" fill="${C.muted}" font-size="19">原帖链接见报告正文「检索批次与自然内容分组」表。</text>
</svg>`

  const missingTop = groups.filter((g) => !(g.top_works || []).length).length
  if (missingTop) warnings.push(`${missingTop} 个分组未提供 Top 作品明细（该组只画了组名与部数）`)

  return { svg, ariaLabel, idPrefix: p, warnings }
}


/**
 * 图元③：互动构成比——藏/评/分享相对点赞的结构。
 * @param {object} detail 报告详情
 */
export function buildRatioGraphic(detail, opts = {}) {
  const d = detail || {}
  const compare = d.compare || null
  const groups = (compare?.groups || []).filter((g) => (g.ratios?.collect_over_like?.median != null))
  const batch = d.batch || 'batch'
  const chartType = opts.chartType || 'ratio'
  const p = svgIdPrefix(batch, chartType)
  const warnings = []

  if (!groups.length) {
    return {
      svg: '',
      ariaLabel: '本批次没有可展示的互动构成比数据。',
      idPrefix: p,
      warnings: ['本批次无 compare 数据，互动构成比图不可用'],
    }
  }

  const shown = groups.slice(0, 3)
  const SERIES = [
    { key: 'collect_over_like', label: '藏/赞', color: C.blue },
    { key: 'comment_over_like', label: '评/赞', color: C.green },
    { key: 'share_over_like', label: '享/赞', color: C.amber },
  ]

  const title = '互动构成比：相对点赞的结构'
  const subtitle = '藏 / 评 / 分享 ÷ 点赞；不是播放互动率'
  const ariaLabel = `${title}。${subtitle}。${shown
    .map((g) => {
      const r = g.ratios || {}
      return `${g.name}：藏赞比 ${((r.collect_over_like?.median ?? 0) * 100).toFixed(1)}%，`
        + `评赞比 ${((r.comment_over_like?.median ?? 0) * 100).toFixed(1)}%，`
        + `分享赞比 ${((r.share_over_like?.median ?? 0) * 100).toFixed(1)}%`
    })
    .join('；')}。`

  // 条形图：每组一行三条，条长按最大值归一
  const maxVal = Math.max(
    0.0001,
    ...shown.flatMap((g) => SERIES.map((s) => (g.ratios?.[s.key]?.median ?? 0))),
  )
  const barX = 200
  const barMaxW = 430
  const rowH = 118
  const rows = shown
    .map((g, gi) => {
      const y = 210 + gi * rowH
      const bars = SERIES.map((s, si) => {
        const v = g.ratios?.[s.key]?.median ?? 0
        const w = Math.max(3, (v / maxVal) * barMaxW)
        const by = y + si * 32
        return `
          <text x="${barX - 12}" y="${by + 14}" text-anchor="end" fill="${C.muted}" font-size="16">${esc(s.label)}</text>
          <rect x="${barX}" y="${by}" width="${barMaxW}" height="20" rx="6" fill="#f1efe8"/>
          <rect x="${barX}" y="${by}" width="${w.toFixed(1)}" height="20" rx="6" fill="${s.color}"><animate attributeName="width" values="0;${w.toFixed(1)};${w.toFixed(1)};0" keyTimes="0;0.30;0.85;1" begin="${(gi * 0.4 + si * 0.12).toFixed(1)}s" dur="${MAIN_Timeline_MS / 1000}s" repeatCount="indefinite"/></rect>
          <text x="${barX + barMaxW + 12}" y="${by + 15}" fill="${s.color}" font-size="17" font-weight="600">${(v * 100).toFixed(1)}%</text>`
      }).join('\n')
      return `
          <g>
            <text x="${SAFE_MARGIN}" y="${y + 30}" fill="${C.text}" font-size="20" font-weight="600">${esc(fitText(g.name, 140, 20))}</text>
            <text x="${SAFE_MARGIN}" y="${y + 56}" fill="${C.muted}" font-size="15">${esc(g.nature || '')} · ${esc(num(g.count ?? 0))} 部</text>
            ${bars}
          </g>`
    })
    .join('\n')

  const height = 210 + shown.length * rowH + 70
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="${height}" viewBox="0 0 ${CANVAS_WIDTH} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs><linearGradient id="${p}-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="${C.bgFrom}"/>
    <stop offset="1" stop-color="${C.bgTo}"/>
  </linearGradient></defs>
  <rect width="${CANVAS_WIDTH}" height="${height}" rx="20" fill="url(#${p}-bg)"/>
  <text x="${SAFE_MARGIN}" y="60" fill="${C.blue}" font-size="20" font-weight="600" letter-spacing="1.5">N4.5 互动构成比</text>
  <text x="${SAFE_MARGIN}" y="112" fill="${C.text}" font-size="36" font-weight="700">${esc(title)}</text>
  <text x="${SAFE_MARGIN}" y="150" fill="${C.muted}" font-size="21">${esc(subtitle)}</text>
${rows}
  <text x="375" y="${height - 44}" text-anchor="middle" fill="${C.muted}" font-size="18">零赞作品已单独排除；无播放分母，不产出播放互动率。</text>
</svg>`

  if (groups.length > shown.length) warnings.push(`分组超过 ${shown.length} 个，仅展示前 ${shown.length} 个`)
  return { svg, ariaLabel, idPrefix: p, warnings }
}

/**
 * 图元④：四段发现——结论—证据—解释—边界的可视化。
 * @param {object} detail 报告详情
 */
export function buildFindingGraphic(detail, opts = {}) {
  const d = detail || {}
  const findings = d.findings || []
  const batch = d.batch || 'batch'
  const chartType = opts.chartType || 'finding'
  const p = svgIdPrefix(batch, chartType)
  const warnings = []

  if (!findings.length) {
    return {
      svg: '',
      ariaLabel: '本批次没有可展示的核心发现。',
      idPrefix: p,
      warnings: ['本批次无 findings，直白发现图不可用'],
    }
  }

  const shown = findings.slice(0, 3)

  // v2.0 调整项 5：**取消「结论—证据—解释—边界」四段结构**，
  // 改为「一句直白判断 + 支撑它的具体作品 + 一句该做什么」。
  // 旧批次没有 insight 字段时退回 conclusion。
  const insightOf = (f) => f.insight || f.plain || f.conclusion || ''
  const worksOf = (f) =>
    (f.works || [])
      .map((w) => (typeof w === 'string' ? w : `${w.title || ''}${w.note ? '（' + w.note + '）' : ''}`))
      .filter(Boolean)

  const title = '核心发现：从作品表现与互动反馈看'
  const subtitle = '每条都点名具体作品，不讲抽象指标'
  const ariaLabel = `${title}。${subtitle}。${shown
    .map((f, i) => `发现 ${i + 1}：${f.title || ''} ${insightOf(f)}`)
    .join('；')}。`

  const cardH = 176
  const cards = shown
    .map((f, i) => {
      const y = 190 + i * (cardH + 16)
      const insight = fitText(insightOf(f) || '—', 560, 18)
      const works = worksOf(f)
      const workLine = works.length
        ? fitText(`支撑作品：${works.slice(0, 2).join('、')}`, 560, 17)
        : '（本条未点名具体作品）'
      const action = f.plain_action || f.action || ''
      const actionLine = action ? fitText(`所以你该：${action}`, 560, 17) : ''
      return `
          <g>
            <rect x="${SAFE_MARGIN}" y="${y}" width="670" height="${cardH}" rx="14" fill="${C.card}" stroke="${C.line}"/>
            <text x="${SAFE_MARGIN + 20}" y="${y + 30}" fill="${C.blue}" font-size="20" font-weight="700">${esc(fitText(f.title || `发现 ${i + 1}`, 560, 20))}</text>
            <circle cx="${SAFE_MARGIN + 640}" cy="${y + 24}" r="6" fill="${C.blue}"><animate attributeName="opacity" values="0.35;1;0.35" begin="${(i * 0.5).toFixed(1)}s" dur="${AMBIENT_MS / 1000}s" repeatCount="indefinite"/></circle>
            <text x="${SAFE_MARGIN + 20}" y="${y + 66}" fill="${C.text}" font-size="18">${esc(insight)}</text>
            <text x="${SAFE_MARGIN + 20}" y="${y + 100}" fill="${C.muted}" font-size="17">${esc(workLine)}</text>
            ${actionLine ? `<text x="${SAFE_MARGIN + 20}" y="${y + 134}" fill="${C.green}" font-size="17" font-weight="600">${esc(actionLine)}</text>` : ''}
          </g>`
    })
    .join('\n')

  const height = 190 + shown.length * (cardH + 16) + 40
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS_WIDTH}" height="${height}" viewBox="0 0 ${CANVAS_WIDTH} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(ariaLabel)}" font-family="${FONT_STACK}" style="display:block;max-width:100%;height:auto;">
  <title>${esc(title)}</title>
  <defs><linearGradient id="${p}-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="${C.bgFrom}"/>
    <stop offset="1" stop-color="${C.bgTo}"/>
  </linearGradient></defs>
  <rect width="${CANVAS_WIDTH}" height="${height}" rx="20" fill="url(#${p}-bg)"/>
  <text x="${SAFE_MARGIN}" y="60" fill="${C.blue}" font-size="20" font-weight="600" letter-spacing="1.5">N4.5 核心发现</text>
  <text x="${SAFE_MARGIN}" y="112" fill="${C.text}" font-size="36" font-weight="700">${esc(title)}</text>
  <text x="${SAFE_MARGIN}" y="150" fill="${C.muted}" font-size="22">${esc(subtitle)}</text>
  ${cards}
</svg>`

  const noWorks = shown.filter((f) => !worksOf(f).length).length
  if (noWorks) warnings.push(`${noWorks} 条发现未点名具体作品（只给了判断）`)

  return { svg, ariaLabel, idPrefix: p, warnings }
}
