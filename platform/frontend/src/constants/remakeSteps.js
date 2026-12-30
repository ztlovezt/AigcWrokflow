/**
 * R 轨道（T5 视频复刻）的六步触发流定义。
 *
 * **为什么要单独一份**：采集五步（`FLOW_STEPS`）与复刻六步是两条不同的链路，
 * 步骤编号、闸门、节点全不一样。把它们塞进同一份数组里，早晚有人改错一格。
 * 两份定义各自独立，但**轨道标识是同一套口径**（`R` = 再生产轨道）。
 *
 * **断点续跑**：R 链是「一条 Run 走完六步」，刷新页面/关掉弹层再打开，
 * 必须能**定位到当前节点**——`remakeStepIndexForNodes` 就是干这个的，
 * 它只读后端给的节点状态，**不自己判断**（前端不做本地判定）。
 */

export const REMAKE_TRACK = 'R'
export const REMAKE_TRACK_LABEL = '再生产轨道 R'
export const COLLECT_TRACK = 'C'
export const COLLECT_TRACK_LABEL = '采集轨道'
export const REMAKE_PIPELINE_KEY = 'remake.h3.local_to_api.v1'

/** 六步（对应 R 链六个阶段：准备 / 拆解 / 定稿 / 样片 / 质检 / 成片）。 */
export const REMAKE_STEPS = [
  {
    key: 'r0',
    title: '准备：源选择与授权',
    desc: '登记源视频与素材级别（自有 / 公开 / 客户），算全文件哈希',
    nodes: ['R0'],
    step: '①',
    gates: [],
  },
  {
    key: 'r1',
    title: '拆解与人工复核（N1）',
    desc: '深度拆解 → 抽帧复核包 → N1 人工批准',
    nodes: ['R1'],
    step: '②',
    gates: ['N1'],
  },
  {
    key: 'r2',
    title: '定稿：单元 · 资产 · 提示词（N2 / N3）',
    desc: '版式同质划分单元 → 定妆资产就绪 → 提示词与工作流定稿 → N2 / N3 批准',
    nodes: ['R2', 'R3', 'R4'],
    step: '③',
    gates: ['N2', 'N3'],
  },
  {
    key: 'r5',
    title: '本地样片（R5）',
    desc: '本地 ComfyUI 出片（不调用任何付费接口）',
    nodes: ['R5'],
    step: '④',
    gates: [],
  },
  {
    key: 'r6',
    title: '质检与放行（N4 / L0）',
    desc: 'E4 机器评分 + 人工必查项复核 → N4 批准；L0 许可硬阻断预检',
    nodes: ['R6'],
    step: '⑤',
    gates: ['N4', 'L0'],
  },
  {
    key: 'r8',
    title: '成本与成片（N5 / N6）',
    desc: '成本批准 → 2K 成片与发布终审（P4 阶段，缺 Key 即阻断）',
    nodes: ['R7', 'R8'],
    step: '⑥',
    gates: ['N5', 'N6'],
  },
]

/** 某节点属于第几步（0 基）。 */
export function remakeStepIndexForNode(nodeKey) {
  const i = REMAKE_STEPS.findIndex((s) => s.nodes.includes(nodeKey))
  return i < 0 ? 0 : i
}

/**
 * 断点续跑：按**后端给的节点状态**定位当前步。
 *
 * 规则：按步骤顺序找**第一个还没 DONE 的节点**所在的那一步——它就是当前步
 * （AWAIT_HUMAN 也算「还没完成」，正等着人）。
 * 全部 DONE → 停在最后一步。
 *
 * @param {Array} nodes 后端 `/remake/status` 返回的 nodes（node_key + status）
 */
export function remakeStepIndexForNodes(nodes) {
  const list = Array.isArray(nodes) ? nodes : []
  const byKey = new Map(list.map((n) => [n.node_key, n]))
  for (let i = 0; i < REMAKE_STEPS.length; i += 1) {
    for (const key of REMAKE_STEPS[i].nodes) {
      const n = byKey.get(key)
      if (!n) continue
      if (n.status !== 'DONE') return i
    }
  }
  return REMAKE_STEPS.length - 1
}

/**
 * 是不是 R 链的 Run（只读节点键判断，不依赖后端加字段）。
 *
 * 采集链的节点是 N0–N9，复刻链是 R0–R8——节点键是最省事也最不容易错的判据。
 */
export function isRemakeRun(run) {
  const nodes = (run && run.nodes) || []
  return nodes.some((n) => typeof n.node_key === 'string' && /^R\d/.test(n.node_key))
}

export default REMAKE_STEPS
