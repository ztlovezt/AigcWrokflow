/**
 * smilTemplates —— 导读模板库（阶段 5：方案 §13.5 第 3 项）。
 *
 * 三条硬约束（与方案 §2.2「呈现与计算分离」一致）：
 *   ① **只读同一份报告详情**（meta / stats / stage1 / stage2 / validation / freshness），
 *      不读接口、不重算统计、不另判时效性——与页内预览、下载报告同源；
 *   ② **不新增伪阶段、不造第二份业务真相**：阶段名只用既有业务定义
 *      （T1 五步来自共享常量 FLOW_STEPS；其余阶段名是文档已定的「采集→分析→确认→复用」）；
 *   ③ 每个模板声明自己的 chartType，ID 前缀由生成器统一加，天然不串图。
 *
 * 模板只决定「画什么结构」，数值与文案全部来自 detail；
 * detail 缺字段时给出 warnings 而不是编造数字。
 */
import { FLOW_STEPS } from '../constants/flowSteps.js'
import {
  buildContinuousLoopGraphic,
  buildReportSummaryGraphic,
  buildSequentialFlowGraphic,
} from './smilGraphic.js'

/** 模板清单：id 稳定（产物文件名与 ID 前缀都用它）。 */
export const TEMPLATES = [
  {
    id: 'batch-overview',
    chartType: 'overview',
    kind: 'data',
    title: '批次概览',
    desc: '样本规模、时间分布与核心结论（数据观测图）',
    build: (detail) => buildReportSummaryGraphic(detail, { chartType: 'overview' }),
  },
  {
    id: 't1-chain',
    chartType: 'flow',
    kind: 'flow',
    title: 'T1 采集五步链路',
    desc: '触发流的五个人工确认闸门（顺序流程图）',
    build: (detail) => {
      const d = detail || {}
      const stats = d.stats || {}
      return buildSequentialFlowGraphic(
        {
          batch: d.batch,
          title: 'T1 采集五步链路',
          subtitle: '每一步都是人工确认闸门',
          status: '参数 → 台账 → 采集 → 产物',
          nodes: FLOW_STEPS.map((s) => ({ title: s.short, desc: s.shortDesc })),
          conclusion: stats.n_contents
            ? `本批已落盘 ${stats.n_contents} 条内容（统计以报告为准）`
            : '先登记再采集，最后由平台登记产物。',
        },
        { chartType: 'flow' },
      )
    },
  },
  {
    id: 'analysis-loop',
    chartType: 'loop',
    kind: 'loop',
    title: '从采集到复用的闭环',
    desc: '采集→分析→确认→复用（持续闭环图）',
    build: (detail) => {
      const d = detail || {}
      const stats = d.stats || {}
      const stage2 = d.stage2 || {}
      const validation = d.validation || {}
      const findings = stage2.findings || []
      const verified = validation.verified
      const total = verified != null
        ? verified + (validation.unverified || 0) + (validation.error || 0)
        : null
      return buildContinuousLoopGraphic(
        {
          batch: d.batch,
          title: '从采集到复用的闭环',
          subtitle: '结论回到下一轮关键词与选片',
          center: '一条批次结论',
          stages: [
            { title: '采集', desc: stats.n_contents != null ? `${stats.n_contents} 条内容` : '内容已入库' },
            { title: '分析', desc: findings.length ? `${findings.length} 条结论` : '结论待生成' },
            {
              title: '确认',
              desc: total != null ? `证据回查 ${verified}/${total}` : '证据回查待回查',
            },
            {
              title: '复用',
              desc: (stage2.next_steps || []).length
                ? `${stage2.next_steps.length} 条下一步`
                : '下一步待补',
            },
          ],
          feedback: stage2.headline ? `本批结论：${stage2.headline}` : '结论回流到下一轮关键词与选片。',
        },
        { chartType: 'loop' },
      )
    },
  },
]

/** 按 id 取模板；未知 id 返回 null（调用方给真实错误，不静默兜底）。
 *  为方便命令行使用，也接受 **chartType**（如 `overview` → `batch-overview`）。 */
export function templateById(id) {
  const key = String(id || '')
  return TEMPLATES.find((t) => t.id === key || t.chartType === key) || null
}

/**
 * 渲染一批模板。
 * @param {object} detail 报告详情（同一份，页内预览同源）
 * @param {string[]} ids  模板 id 列表；空则渲染全部
 * @returns {{items: Array, warnings: string[]}}
 */
export function renderTemplates(detail, ids = []) {
  const wanted = ids.length ? ids : TEMPLATES.map((t) => t.id)
  const items = []
  const warnings = []
  for (const id of wanted) {
    const tpl = templateById(id)
    if (!tpl) {
      warnings.push(`未知模板：${id}`)
      continue
    }
    try {
      const r = tpl.build(detail)
      items.push({
        id: tpl.id,
        chartType: tpl.chartType,
        kind: tpl.kind,
        title: tpl.title,
        svg: r.svg,
        ariaLabel: r.ariaLabel,
        idPrefix: r.idPrefix,
        warnings: r.warnings || [],
      })
    } catch (e) {
      warnings.push(`模板 ${id} 生成失败：${(e && e.message) || e}`)
    }
  }
  return { items, warnings }
}
