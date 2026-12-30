/**
 * P1 · 创作生产工作区（前端）。
 *
 * 锁住六条：
 *   ① T5 任务卡明示「再生产轨道 R」，且**不在**采集任务卡网格里（T1–T4 零变化）；
 *   ② 服务四探针三态按后端事实呈现（前端不自己判 ok/failed）；
 *   ③ 发起复刻被拒时显示**服务端原因码**，不静默失败；
 *   ④ RemakePanel：逐镜复核包 + `needs_review` 高亮 + 复核表单提交人工批准
 *      （绑定 gate_target_hash，带复核痕迹）；
 *   ⑤ UnitConfirm：content_map 槽位 + `needs_review` 高亮 + 单元帧数/无解最小集；
 *   ⑥ 冻结方案被拒时**逐条呈现后端原因码**（前端不替后端判定）。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import T5TaskCard from '../src/components/T5TaskCard.vue'
import RemakePanel from '../src/components/RemakePanel.vue'
import UnitConfirm from '../src/components/UnitConfirm.vue'
import CreativeProductionPage from '../src/views/CreativeProductionPage.vue'
import TaskCardGrid from '../src/components/TaskCardGrid.vue'

const client = await import('../src/api/client')

const SERVICES = {
  checked_at: '2026-11-22T00:00:00',
  all_ok: false,
  services: [
    { name: 'comfyui', label: 'ComfyUI 服务', state: 'failed', detail: '端点不可达', remedy: '启动 ComfyUI' },
    { name: 'rea_venv', label: 'rea-video 解释器', state: 'ok', detail: '解释器可用', remedy: '' },
    { name: 'vlm', label: 'VLM 多模态端点', state: 'ok', detail: '配置齐备', remedy: '' },
    { name: 'minimax_key', label: 'MiniMax API Key', state: 'not_configured', detail: '未设置', remedy: '配置环境变量' },
  ],
  blocking: [],
  note: '探针只报告事实',
}

const STATUS = {
  run: { id: 43, status: 'RUNNING', pipeline_key: 'remake.h3.local_to_api.v1', pipeline_version: 1 },
  pipeline: {
    key: 'remake.h3.local_to_api.v1',
    version: 1,
    title: '视频复刻链（本地 H3 样片 → 2K 成片）',
    definition_sha256: 'd'.repeat(64),
    human_gates: ['N1', 'N2', 'N3', 'N4', 'N5', 'N6'],
    machine_gates: ['L0'],
    decision_budget: { count: 6, max: 6, exceeded: false, machine_gates: ['L0'] },
  },
  nodes: [
    { node_key: 'R0', title: '准备：源选择与授权', stage: '准备', status: 'DONE', gates: [], hint: '源文件已登记' },
    { node_key: 'R1', title: '深度拆解与人工复核', stage: '拆解', status: 'AWAIT_HUMAN', gates: ['N1'],
      gate_target_hash: 'b'.repeat(64), reason_code: '', reason_text: '', hint: '拆解已就绪，待 N1 人工复核',
      review_packet: [
        { index: 1, start: 0, end: 5.067, duration: 5.067, label: 'ai_video', confidence: 0.79,
          layout: 'single', description: '特写，花园中的年轻女性', needs_review: false },
        { index: 2, start: 5.067, end: 5.9, duration: 0.833, label: 'ai_video', confidence: 0.737,
          layout: 'triptych_3panel', description: '三联画版式', needs_review: true },
      ],
      units: [], content_map: {}, infeasible_units: [], reference_bindings: [],
    },
    { node_key: 'R2', title: '求解：单元划分与成本档', stage: '定稿', status: 'AWAIT_HUMAN', gates: ['N2'],
      gate_target_hash: 'c'.repeat(64),
      units: [
        { id: 'G1', shots: [1], frames: 124, actual_duration_s: 5.167, layout: 'single',
          layout_homogeneous: true, frames_in_trained_range: true },
        { id: 'G2', shots: [2, 3], frames: 73, actual_duration_s: 3.042, layout: 'triptych_3panel',
          layout_homogeneous: true, frames_in_trained_range: false },
      ],
      content_map: {
        slots: {
          subject: { value: 'young woman', value_original: '年轻女性', needs_review: false, evidence: ['年轻女性'] },
          wardrobe: { value: 'a white lace slip dress', value_original: '白色蕾丝裙', needs_review: true, evidence: [] },
          setting: { value: 'a dense garden', value_original: '站在花海', needs_review: true, evidence: [] },
        },
      },
      infeasible_units: [
        { unit: 'G2', reasons: [{ code: 'unit_below_train_min', detail: '73 帧，低于训练下限 124 帧' }] },
      ],
    },
    { node_key: 'R3', title: '资产就绪：槽位绑定', stage: '定稿', status: 'DONE', gates: [], hint: '资产就绪' },
    // R4「提示词与工作流定稿」——**执行方案（冻结三闸）/ 画布入口 / 原创风险改写证据
    // 三块都归它**（2026-11-29：四个常驻区块按节点归属搬进节点卡片内）。
    { node_key: 'R4', title: '提示词与工作流定稿', stage: '定稿', status: 'AWAIT_HUMAN', gates: ['N3'],
      gate_target_hash: 'd'.repeat(64), hint: '待 N3 批准后冻结方案' },
    { node_key: 'R5', title: '本地样片', stage: '样片', status: 'PENDING', gates: [], hint: '' },
    { node_key: 'R6', title: '质检与许可硬阻断预检', stage: '质检', status: 'PENDING', gates: ['N4', 'L0'], hint: '' },
    { node_key: 'R7', title: '成本确认', stage: '质检', status: 'PENDING', gates: ['N5'], hint: '' },
    { node_key: 'R8', title: '2K 拼回与发布终审', stage: '成片', status: 'PENDING', gates: ['N6'], hint: '' },
  ],
  attempts: [],
  gates: [
    { gate: 'N1', kind: 'human', approved: false, decision_count: 0 },
    { gate: 'L0', kind: 'machine', approved: false, decision_count: 0 },
  ],
  plan: { available: true, state: 'draft', plan_sha256: 'e'.repeat(64), reference_bindings: [], unresolved: [], units: [] },
  assets: [
    { asset_id: 'AST-SUBJ-01', asset_type: 'character', origin: 'ref_frames', slot: 'subject',
      content_sha256: 'f'.repeat(64), usable: true, material_class: 'own' },
  ],
}

const PLAN = {
  available: true,
  plan: {
    plan_sha256: 'e'.repeat(64),
    revision: 1,
    unresolved: [{ code: 'unit_below_train_min', detail: 'G2 帧数不足' }],
    reference_bindings: [
      { slot: 'subject', asset_id: 'AST-SUBJ-01', content_sha256: 'f'.repeat(64), views_used: ['front'] },
    ],
  },
  download_url: '/api/artifacts/7/download',
  artifact_id: 7,
}

function mockGet(map) {
  client.get.mockImplementation(async (path) => {
    for (const [frag, payload] of Object.entries(map)) {
      if (path.includes(frag)) return payload
    }
    return null
  })
}

describe('P1 创作生产工作区（前端）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('① T5 卡明示「再生产轨道 R」，且不进采集任务卡网格', async () => {
    mockGet({ '/services': SERVICES })
    const card = mount(T5TaskCard)
    await flushPromises()

    expect(card.find('[data-t5-card="T5"]').exists()).toBe(true)
    expect(card.find('[data-t5-rail="R"]').text()).toContain('再生产轨道 R')
    // 四探针三态按后端事实呈现（前端不自己判）
    expect(card.text()).toContain('ComfyUI 服务 · 不可用')
    expect(card.text()).toContain('rea-video 解释器 · 就绪')
    expect(card.text()).toContain('MiniMax API Key · 未配置')

    // 采集任务网格里**没有** T5（T1–T4 仍是四张）
    mockGet({ '/task-templates': { tasks: [] } })
    const grid = mount(TaskCardGrid, {
      global: {
        plugins: [createPinia()],
        stubs: { 'el-tag': true, 'el-progress': true, 'el-alert': true },
      },
    })
    await flushPromises()
    expect(grid.find('[data-t5-card="T5"]').exists()).toBe(false)
  })

  it('② 发起复刻被拒时显示服务端原因码，不静默失败', async () => {
    mockGet({ '/services': SERVICES })
    client.post.mockResolvedValue({ blocked: true, reason_code: 'source_missing',
                                    reason_text: 'params.source_path 必填' })
    const card = mount(T5TaskCard)
    await flushPromises()

    await card.find('[data-t5-start]').trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/remake/create', expect.objectContaining({
      pipeline_key: 'remake.h3.local_to_api.v1',
    }))
    expect(card.find('[data-t5-error]').text()).toContain('source_missing')
    expect(card.text()).toContain('params.source_path 必填')
  })

  it('③ RemakePanel：逐镜复核包 + needs_review 高亮 + 复核表单提交人工批准', async () => {
    mockGet({ '/remake/status': STATUS })
    client.post.mockResolvedValue({ id: 5, gate: 'N1', verdict: 'approve' })
    const panel = mount(RemakePanel, { props: { runId: 43 } })
    await flushPromises()

    // 复核包逐镜呈现
    const rows = panel.findAll('[data-review-shot]')
    expect(rows.length).toBe(2)
    expect(panel.text()).toContain('三联画版式')
    // needs_review 的镜高亮
    expect(rows[1].classes()).toContain('need')
    expect(rows[0].classes()).not.toContain('need')
    // 决策预算：机器闸门不计入
    expect(panel.find('[data-rp-budget]').text()).toContain('人工闸门 6/6')
    expect(panel.find('[data-rp-budget]').text()).toContain('L0')

    // 复核表单 → 提交人工批准（绑定对象哈希 + 复核痕迹）
    // 2026-11-26：结论**不再预填**「通过」——必须由人选（不替人签字）
    expect(panel.find('[data-rp-verdict]').element.value).toBe('')
    await panel.find('[data-rp-verdict]').setValue('approve')
    await panel.find('[data-rp-frames]').setValue('t=0.30 sha256=ab12cd34ef56')
    await panel.find('[data-rp-shots]').setValue('1,2')
    await panel.find('[data-rp-notes]').setValue('第 2 镜是三联画，确认')
    await panel.find('[data-rp-submit]').trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/decisions', expect.objectContaining({
      gate: 'N1',
      target_type: 'breakdown',
      target_hash: 'b'.repeat(64),
      verdict: 'approve',
      review_evidence: expect.objectContaining({
        frames_sampled: [{ t: 0.3, sha256: 'ab12cd34ef56' }],
        shots_viewed: [1, 2],
      }),
    }))
  })

  it('④ UnitConfirm：槽位 needs_review 高亮 + 单元帧数 + 无解最小不可满足集', async () => {
    const uc = mount(UnitConfirm, {
      props: {
        units: STATUS.nodes[2].units,
        contentMap: STATUS.nodes[2].content_map,
        infeasibleUnits: STATUS.nodes[2].infeasible_units,
        gate: 'N2',
        targetHash: 'c'.repeat(64),
      },
    })
    await flushPromises()

    // 槽位：需人工确认的高亮
    const wardrobe = uc.find('[data-slot="wardrobe"]')
    expect(wardrobe.classes()).toContain('need')
    expect(wardrobe.find('[data-slot-need]').exists()).toBe(true)
    expect(uc.find('[data-slot="subject"]').classes()).not.toContain('need')

    // 单元：帧数 + 无解最小集
    const g2 = uc.find('[data-unit="G2"]')
    expect(g2.text()).toContain('73')
    expect(g2.text()).toContain('unit_below_train_min')
    expect(uc.find('[data-unit="G1"]').classes()).not.toContain('bad')

    // 确认动作交给父组件（前端不判能不能过）
    // 2026-11-28：结论**不预填**（预填「通过」等于替人签字）→ 必须先选才能提交
    expect(uc.find('[data-uc-verdict]').element.value).toBe('')
    expect(uc.find('[data-uc-confirm]').attributes('disabled')).toBeDefined()
    await uc.find('[data-uc-verdict]').setValue('approve')
    await uc.find('[data-uc-confirm]').trigger('click')
    expect(uc.emitted('confirm')).toBeTruthy()
    expect(uc.emitted('confirm')[0][0].gate).toBe('N2')
    // 痕迹形态：N2 审的是方案本身 → reviewed_objects（不是 frames_sampled）
    const ev = uc.emitted('confirm')[0][0].review_evidence
    expect(ev.reviewed_objects.length).toBeGreaterThan(0)
    expect(ev.reviewed_objects.some((o) => o.kind === 'unit')).toBe(true)
    expect(ev.reviewed_objects.some((o) => o.kind === 'slot')).toBe(true)
    expect(ev.frames_sampled).toBeUndefined()
  })

  it('⑤ 冻结被拒时逐条呈现后端原因码（前端不替后端判定）', async () => {
    mockGet({ '/services': SERVICES, '/remake/status': STATUS, '/remake/plan': PLAN })
    client.post.mockImplementation(async (path) => {
      if (path.includes('/runs/remake/create')) {
        return { run: { id: 43, pipeline_key: 'remake.h3.local_to_api.v1' } }
      }
      if (path.includes('/plan/freeze')) {
        return {
          blocked: true,
          reason_code: 'unit_frames_out_of_range',
          detail: '单元 G2 帧数不在训练区间内',
          reasons: [
            { code: 'unit_frames_out_of_range', detail: '单元 G2 帧数 73 不在训练区间内' },
            { code: 'unresolved_not_empty', detail: '存在 1 条未决项' },
          ],
        }
      }
      return { ok: true }
    })
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()

    // 先发起一条 R 链 Run（无 Run 时冻结按钮禁用）
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()

    // 2026-11-29：冻结动作已搬进 **R4 节点的展开弹层**（点 R4 卡片才展开）
    await page.find('[data-r-node="R4"]').trigger('click')
    await flushPromises()

    await page.find('[data-cp-freeze]').trigger('click')
    await flushPromises()

    const reasons = page.find('[data-cp-reasons]')
    expect(reasons.exists()).toBe(true)
    expect(reasons.text()).toContain('unit_frames_out_of_range')
    expect(reasons.text()).toContain('unresolved_not_empty')
    expect(page.find('[data-cp-error]').text()).toContain('unit_frames_out_of_range')
  })

  it('⑥ 工作区：T5 发起成功 → 记住 Run → 展示节点链与方案摘要', async () => {
    mockGet({ '/services': SERVICES, '/remake/status': STATUS, '/remake/plan': PLAN })
    client.post.mockResolvedValue({ run: { id: 43, pipeline_key: 'remake.h3.local_to_api.v1' } })
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()

    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()

    expect(page.text()).toContain('Run#43')
    expect(page.findAll('[data-start]').length).toBeGreaterThan(0)
    // 2026-11-29：资产清单与方案摘要都在**节点展开弹层**里，页面本身只有卡片概览
    expect(page.find('[data-cp-asset-list]').exists()).toBe(false)
    expect(page.find('[data-cp-download]').exists()).toBe(false)

    // 点 R3 → 资产登记（表格 + 登记表单）
    await page.find('[data-r-node="R3"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-assets]').exists()).toBe(true)
    expect(page.find('[data-asset-row="AST-SUBJ-01"]').text()).toContain('AST-SUBJ-01')
    expect(page.find('[data-asset-id]').exists()).toBe(true)

    // 点 R4 → 执行方案（冻结三闸 + 画布入口 + 改写证据）
    await page.find('[data-rnd-close]').trigger('click')
    await flushPromises()
    await page.find('[data-r-node="R4"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-plan]').exists()).toBe(true)
    expect(page.find('[data-freeze-gate="assets"]').text()).toContain('资产就绪')
    expect(page.find('[data-freeze-gate="unresolved"]').exists()).toBe(true)
    expect(page.find('[data-freeze-gate="units"]').exists()).toBe(true)
    expect(page.find('[data-canvas-panel]').exists()).toBe(true)
    expect(page.find('[data-risk-evidence]').exists()).toBe(true)
    // 方案摘要 + 下载链接（R4 弹层内）
    expect(page.find('[data-cp-download]').attributes('href')).toBe('/api/artifacts/7/download')
  })

  it('⑦ 四个业务区块绑定到对应卡片：未点击只有概览，点击才展开', async () => {
    mockGet({ '/services': SERVICES, '/remake/status': STATUS, '/remake/plan': PLAN })
    client.post.mockResolvedValue({ run: { id: 43, pipeline_key: 'remake.h3.local_to_api.v1' } })
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()

    // ① **未点击时**：页面只保留卡片概览，四个区块都不在页面上
    expect(page.find('[data-cp-assets]').exists()).toBe(false)
    expect(page.find('[data-cp-plan]').exists()).toBe(false)
    expect(page.find('[data-cp-freeze]').exists()).toBe(false)
    expect(page.find('[data-canvas-panel]').exists()).toBe(false)
    expect(page.find('[data-risk-evidence]').exists()).toBe(false)
    // 节点卡本身仍在（概览）
    expect(page.findAll('[data-r-node]').length).toBeGreaterThanOrEqual(8)

    // ② 点 R3 → 只展开资产登记
    await page.find('[data-r-node="R3"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-assets]').exists()).toBe(true)
    expect(page.find('[data-cp-assets]').exists()).toBe(true)
    expect(page.find('[data-cp-assets]').text()).toContain('来源优先级')
    expect(page.find('[data-canvas-panel]').exists()).toBe(false)
    expect(page.find('[data-risk-evidence]').exists()).toBe(false)
    expect(page.find('[data-cp-freeze]').exists()).toBe(false)

    // ③ 关掉 → 点 R4 → 展开执行方案 + 画布入口 + 改写证据（不含资产登记）
    await page.find('[data-rnd-close]').trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-assets]').exists()).toBe(false)
    await page.find('[data-r-node="R4"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-rnd-plan]').exists()).toBe(true)
    expect(page.find('[data-cp-plan]').exists()).toBe(true)
    expect(page.find('[data-cp-freeze]').exists()).toBe(true)
    expect(page.find('[data-canvas-panel]').exists()).toBe(true)
    expect(page.find('[data-risk-evidence]').exists()).toBe(true)
    expect(page.find('[data-cp-assets]').exists()).toBe(false)

    // ④ **不重复渲染**：同一时刻各只出现一次
    expect(page.findAll('[data-cp-plan]').length).toBe(1)
    expect(page.findAll('[data-canvas-panel]').length).toBe(1)
    expect(page.findAll('[data-risk-evidence]').length).toBe(1)

    // ⑤ 呈现范式对齐 R1：**表格**（冻结三闸逐闸一行）+ **确认项**（冻结按钮）
    const gateRows = page.findAll('[data-freeze-gate]')
    expect(gateRows.length).toBe(3)
    expect(gateRows[0].text()).toContain('资产就绪')
    expect(page.findAll('.rr-table').length).toBeGreaterThanOrEqual(2)

    // ⑥ 关键文字保留
    expect(page.find('[data-cp-plan]').text()).toContain('冻结三闸')
  })
})

