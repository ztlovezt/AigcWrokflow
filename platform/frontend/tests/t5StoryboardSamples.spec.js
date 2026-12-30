/**
 * T5 复刻链 · 两个界面能力（2026-11-29）。
 *
 * 锁住十条（外加三条边界回归）：
 *   ① 画布表格每行有「分镜」输入框，值取自 `GET /remake/canvas` 返回的 `storyboard`；
 *   ② 改分镜 → `POST /remake/canvas/storyboard`（body 带 unit + text）；
 *   ③ 分镜保存失败（如 `unit_not_in_plan`）→ **界面显示原因码**（不静默吞掉）；
 *   ④ 点「生成视频」→ **跳到该单元的 ComfyUI 深链**（2026-11-30 口径变更：
 *     不再 `POST /remake/nodes/R5/start`；平台出片改由「重新出片」承担）；
 *   ⑤ 方案未冻结时生成视频**仍可跳**（冻结闸只管平台出片），并如实提示未冻结；
 *   ⑥ R5 弹层：样片表格 + `<video>` 元素 + QA 结论徽标 + sha256 前 12；
 *   ⑦ 点「退回 R4」→ `POST /remake/nodes/R5/rework`，且弹层切到 R4；
 *   ⑧ 退回失败 → 显示原因码；
 *   ⑨ 未点击节点卡时，画布表格 / 样片预览**都不在 DOM 里**（2026-11-29 口径）；
 *   ⑩ R4 弹层里**包含**画布表格（含分镜列）；R5 弹层里**不包含**画布表格；
 *   ⑪ 既有 `data-canvas-*` 选择器不被破坏；
 *   ⑫ 样片找不到产物附件 → 占位提示（**不拼不存在的静态路径**）。
 *
 * 既有 `tests/p1Remake.spec.js` 的 7 条口径不变、仍全绿（本次未改动该文件）。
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

import CanvasPanel from '../src/components/CanvasPanel.vue'
import CreativeProductionPage from '../src/views/CreativeProductionPage.vue'

const client = await import('../src/api/client')

/* --------------------------------------------------------------- 后端事实（桩） */

/** `GET /api/runs/{id}/remake/canvas`（2026-11-29 新增 storyboard 字段；
 *  2026-11-30 新增出片守卫字段 plan_frozen/r4_done/can_generate/generate_block_reason）。 */
const CANVAS = {
  run_id: 43,
  note: '画布内容 = 平台生成的 workflow JSON；编辑后的画布不自动回流。',
  count: 2,
  workflows: [
    {
      unit: 'G1', frames: 124, layout: 'single', sha256: 'a'.repeat(64),
      path: 'out/runs/run-43/workflows/g1.json',
      canvas_filename: 'R链复刻_G1.json',
      canvas_dir: 'C:/ComfyUI/user/default/workflows',
      published: true,
      storyboard: '花园里的年轻女性，逆光特写',
      plan_frozen: true, plan_state: 'frozen', r4_done: true,
      can_generate: true, generate_block_reason: '',
    },
    {
      unit: 'G2', frames: 73, layout: 'triptych_3panel', sha256: 'b'.repeat(64),
      path: 'out/runs/run-43/workflows/g2.json',
      canvas_filename: 'R链复刻_G2.json',
      canvas_dir: 'C:/ComfyUI/user/default/workflows',
      published: false,
      storyboard: '',
      plan_frozen: true, plan_state: 'frozen', r4_done: true,
      can_generate: true, generate_block_reason: '',
    },
  ],
}

/** `GET /api/runs/{id}/remake/samples`。 */
const SAMPLES = {
  samples: [
    {
      unit: 'G1', path: 'out/runs/run-43/samples/g1.mp4', sha256: 'c'.repeat(64),
      prompt_id: 'prompt-001', frames: 124, layout: 'single', qa_verdict: 'PASS',
    },
    {
      unit: 'G2', path: 'out/runs/run-43/samples/g2.mp4', sha256: 'd'.repeat(64),
      prompt_id: 'prompt-002', frames: 73, layout: 'triptych_3panel', qa_verdict: 'FAIL',
    },
  ],
  qa_reports: [
    { unit: 'G1', verdict: 'PASS', path: 'out/runs/run-43/qa/qa_g1.json', sha256: 'e'.repeat(64) },
    { unit: 'G2', verdict: 'FAIL', path: 'out/runs/run-43/qa/qa_g2.json', sha256: 'f'.repeat(64) },
  ],
  note: '样片产物在 Run 级受管目录 out/runs/run-<id>/samples/',
}

/** `GET /api/runs/{id}/artifacts` —— 样片已登记为 Artifact（type=sample_video）。 */
const ARTIFACTS = [
  {
    id: 31, type: 'sample_video', path: 'out/runs/run-43/samples/g1.mp4',
    checksum: 'c'.repeat(64), exists: true, download_url: '/api/artifacts/31/download',
  },
  {
    id: 32, type: 'sample_video', path: 'out/runs/run-43/samples/g2.mp4',
    checksum: 'd'.repeat(64), exists: true, download_url: '/api/artifacts/32/download',
  },
  {
    id: 33, type: 'sample_qa', path: 'out/runs/run-43/qa/qa_g1.json',
    checksum: 'e'.repeat(64), exists: true,
  },
]

/** `GET /api/runs/{id}/remake/status`（9 个 R 节点）。 */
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
      gate_target_hash: 'b'.repeat(64), hint: '拆解已就绪，待 N1 人工复核' },
    { node_key: 'R2', title: '求解：单元划分与成本档', stage: '定稿', status: 'AWAIT_HUMAN', gates: ['N2'],
      gate_target_hash: 'c'.repeat(64), units: [], content_map: {}, infeasible_units: [] },
    { node_key: 'R3', title: '资产就绪：槽位绑定', stage: '定稿', status: 'DONE', gates: [], hint: '资产就绪' },
    { node_key: 'R4', title: '提示词与工作流定稿', stage: '定稿', status: 'AWAIT_HUMAN', gates: ['N3'],
      gate_target_hash: 'd'.repeat(64), hint: '待 N3 批准后冻结方案' },
    { node_key: 'R5', title: '本地样片', stage: '样片', status: 'DONE', gates: [], hint: '样片已出' },
    { node_key: 'R6', title: '质检与许可硬阻断预检', stage: '质检', status: 'PENDING', gates: ['N4', 'L0'], hint: '' },
    { node_key: 'R7', title: '成本确认', stage: '质检', status: 'PENDING', gates: ['N5'], hint: '' },
    { node_key: 'R8', title: '2K 拼回与发布终审', stage: '成片', status: 'PENDING', gates: ['N6'], hint: '' },
  ],
  attempts: [],
  gates: [
    { gate: 'N1', kind: 'human', approved: false, decision_count: 0 },
    { gate: 'L0', kind: 'machine', approved: false, decision_count: 0 },
  ],
  plan: { available: true, state: 'frozen', plan_sha256: 'e'.repeat(64),
          reference_bindings: [], unresolved: [], units: [] },
  assets: [],
}

/** `GET /api/runs/{id}/remake/plan`。 */
const PLAN = {
  available: true,
  plan: {
    plan_sha256: 'e'.repeat(64),
    revision: 1,
    unresolved: [],
    reference_bindings: [
      { slot: 'subject', asset_id: 'AST-SUBJ-01', content_sha256: 'f'.repeat(64), views_used: ['front'] },
    ],
  },
  download_url: '/api/artifacts/7/download',
  artifact_id: 7,
}

/* --------------------------------------------------------------- mock 装载 */

function mockGet(overrides = {}) {
  client.get.mockImplementation(async (path) => {
    for (const [frag, payload] of Object.entries(overrides)) {
      if (path.includes(frag)) return payload
    }
    if (path.includes('/remake/canvas')) return CANVAS
    if (path.includes('/remake/samples')) return SAMPLES
    if (path.includes('/artifacts')) return ARTIFACTS
    if (path.includes('/remake/decompose/status')) return { active: false, stage: '' }
    if (path.includes('/remake/risk-evidence')) return { available: false }
    if (path.includes('/remake/status')) return STATUS
    if (path.includes('/remake/plan')) return PLAN
    return null
  })
}

/** POST 的默认桩（成功路径）；`overrides` 可按路径覆盖成失败响应。 */
function mockPost(overrides = {}) {
  client.post.mockImplementation(async (path, body) => {
    if (overrides[path]) return overrides[path]
    if (path.includes('/runs/remake/create')) {
      return { run: { id: 43, pipeline_key: 'remake.h3.local_to_api.v1' } }
    }
    if (path.includes('/remake/canvas/storyboard')) {
      return { ok: true, unit: body.unit, storyboard: { [body.unit]: body.text } }
    }
    if (path.includes('/remake/nodes/R5/start')) {
      const units = (body && body.units) || []
      return { queued: true, jobs: units.map((u) => ({ unit: u, job_key: 'job-' + u })) }
    }
    if (path.includes('/remake/nodes/R5/rework')) {
      return { ok: true, rework_to: 'R4', nodes: { R4: 'PENDING', R5: 'PENDING' } }
    }
    return { ok: true }
  })
}

/** 打开工作区并发起一条 R 链 Run（返回已挂载的 page）。 */
async function mountPage() {
  const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
  await flushPromises()
  await page.find('[data-t5-start]').trigger('click')
  await flushPromises()
  return page
}

describe('T5 复刻链 · 分镜 + 生成视频 + R5 样片面板', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGet()
    mockPost()
  })

  it('① 画布表格每行有分镜输入框，值取自 canvas 返回的 storyboard', async () => {
    const panel = mount(CanvasPanel, { props: { runId: 43 } })
    await flushPromises()

    const inputs = panel.findAll('[data-storyboard-input]')
    expect(inputs.length).toBe(2)
    expect(inputs[0].attributes('data-storyboard-input')).toBe('G1')
    expect(inputs[0].element.value).toBe('花园里的年轻女性，逆光特写')
    expect(inputs[1].attributes('data-storyboard-input')).toBe('G2')
    expect(inputs[1].element.value).toBe('')
    // 占位提示语（写进 placeholder）
    expect(inputs[0].attributes('placeholder')).toContain('描述该分镜的主题内容')
  })

  it('② 改分镜 → POST canvas/storyboard（unit + text 正确）+ 成功反馈', async () => {
    const panel = mount(CanvasPanel, { props: { runId: 43 } })
    await flushPromises()

    await panel.find('[data-storyboard-input="G1"]').setValue('新的分镜：女孩在花海中回头')
    await panel.find('[data-storyboard-input="G1"]').trigger('change')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/remake/canvas/storyboard', {
      unit: 'G1',
      text: '新的分镜：女孩在花海中回头',
    })
    expect(panel.find('[data-canvas-msg]').text()).toContain('G1')
    expect(panel.find('[data-canvas-error]').exists()).toBe(false)
  })

  it('③ 分镜保存失败（unit_not_in_plan）→ 界面显示原因码（不静默）', async () => {
    mockPost({
      '/runs/43/remake/canvas/storyboard': {
        blocked: true, reason_code: 'unit_not_in_plan', reason_text: '方案里没有单元 G9',
      },
    })
    const panel = mount(CanvasPanel, { props: { runId: 43 } })
    await flushPromises()

    await panel.find('[data-storyboard-input="G1"]').setValue('x')
    await panel.find('[data-storyboard-input="G1"]').trigger('change')
    await flushPromises()

    expect(panel.find('[data-storyboard-error="G1"]').text()).toContain('unit_not_in_plan')
    expect(panel.find('[data-canvas-error]').text()).toContain('unit_not_in_plan')
    expect(panel.find('[data-canvas-msg]').exists()).toBe(false)
  })

  // 2026-11-30 口径变更（用户要求）：「生成视频」**不再入队出片**，改为跳到
  // 该单元在 ComfyUI 里的工作流页面去操作。平台出片改由「重新出片」承担。
  // ④⑤ 因此从「POST R5/start」改成「跳转深链」，原用例在此按新口径改写。
  it('④ 点「生成视频」→ 跳到该单元的 ComfyUI 深链（不再 POST R5/start）', async () => {
    window.open = vi.fn()
    const panel = mount(CanvasPanel, { props: { runId: 43 } })
    await flushPromises()

    await panel.find('[data-generate-unit="G1"]').trigger('click')
    await flushPromises()

    // 不再走平台出片那条路（平台出片仍在「重新出片」按钮上）。
    expect(client.post).not.toHaveBeenCalledWith('/runs/43/remake/nodes/R5/start',
      expect.anything())
    // 跳到 ComfyUI（老后端没有 canvas_deep_url 时退回站点根）。
    expect(window.open).toHaveBeenCalled()
    const [url, target, features] = window.open.mock.calls[0]
    expect(url).toContain('127.0.0.1:8188')
    expect(target).toBe('_blank')
    expect(features).toBe('noopener')
  })

  it('⑤ plan_not_frozen 时生成视频仍可跳（如实提示未冻结），平台出片被拒的原因码仍如实显示', async () => {
    window.open = vi.fn()
    const canvas = JSON.parse(JSON.stringify(CANVAS))
    canvas.workflows[0].can_generate = false
    canvas.workflows[0].plan_frozen = false
    canvas.workflows[0].generate_block_reason = 'plan_not_frozen'
    mockGet({ '/remake/canvas': canvas })
    mockPost({
      '/runs/43/remake/nodes/R5/start': {
        blocked: true, reason_code: 'plan_not_frozen', reason_text: '执行方案尚未冻结',
      },
    })
    const panel = mount(CanvasPanel, { props: { runId: 43 } })
    await flushPromises()

    // 跳 ComfyUI 不受冻结闸约束 → 按钮仍可点，并如实提示平台出片会被拒。
    const btn = panel.find('[data-generate-unit="G1"]')
    expect(btn.attributes('disabled')).toBeUndefined()
    await btn.trigger('click')
    await flushPromises()
    expect(window.open).toHaveBeenCalled()
    expect(panel.find('[data-generate-hint="G1"]').text()).toContain('方案未冻结')
    expect(panel.find('[data-generate-blocked="G1"]').text()).toContain('plan_not_frozen')
  })

  it('⑥ R5 弹层：样片表格 + video 元素 + QA 结论徽标 + sha256 前 12', async () => {
    const page = await mountPage()

    await page.find('[data-r-node="R5"]').trigger('click')
    await flushPromises()

    expect(page.find('[data-rnd-samples]').exists()).toBe(true)
    const rows = page.findAll('[data-sample-row]')
    expect(rows.length).toBe(2)

    // 视频播放器：源是产物预览流（不是裸路径）
    const video = page.find('[data-sample-video="G1"]')
    expect(video.exists()).toBe(true)
    expect(video.attributes('src')).toBe('/api/artifacts/31/stream')
    // 整文件下载链接另给
    expect(page.find('[data-sample-download="G1"]').attributes('href'))
      .toBe('/api/artifacts/31/download')

    // QA 结论徽标（PASS → 通过 / DONE；FAIL → 回炉 / BLOCKED）
    expect(page.find('[data-sample-verdict="G1"]').text()).toContain('通过')
    expect(page.find('[data-sample-verdict="G1"]').classes()).toContain('DONE')
    expect(page.find('[data-sample-verdict="G2"]').text()).toContain('回炉')
    expect(page.find('[data-sample-verdict="G2"]').classes()).toContain('BLOCKED')

    // sha256 前 12 + 单元 id
    expect(rows[0].text()).toContain('cccccccccccc')
    expect(rows[0].text()).toContain('G1')
  })

  it('⑦ 点「退回 R4」→ POST nodes/R5/rework，且弹层切到 R4', async () => {
    const page = await mountPage()

    await page.find('[data-r-node="R5"]').trigger('click')
    await flushPromises()

    await page.find('[data-rework-r4]').trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/remake/nodes/R5/rework', {})
    // 弹层切到 R4（创作者接着改提示词与工作流）
    expect(page.find('[data-rnd-plan]').exists()).toBe(true)
    expect(page.find('[data-rnd-samples]').exists()).toBe(false)
    expect(page.text()).toContain('已退回 R4')
  })

  it('⑧ 退回失败 → 显示原因码（不静默）', async () => {
    mockPost({
      '/runs/43/remake/nodes/R5/rework': {
        blocked: true, reason_code: 'no_sample_to_rework', reason_text: '还没有样片',
      },
    })
    const page = await mountPage()

    await page.find('[data-r-node="R5"]').trigger('click')
    await flushPromises()

    await page.find('[data-rework-r4]').trigger('click')
    await flushPromises()

    expect(page.find('[data-rsp-error]').text()).toContain('no_sample_to_rework')
    // 失败时**不**切走（还停在 R5）
    expect(page.find('[data-rnd-samples]').exists()).toBe(true)
  })

  it('⑨ 未点击节点卡时，画布表格 / 样片预览都不在 DOM 里', async () => {
    const page = await mountPage()

    expect(page.find('[data-canvas-panel]').exists()).toBe(false)
    expect(page.find('[data-storyboard-input]').exists()).toBe(false)
    expect(page.find('[data-rnd-samples]').exists()).toBe(false)
    expect(page.find('[data-sample-row]').exists()).toBe(false)
    expect(page.find('video').exists()).toBe(false)
    // 节点卡本身仍在（概览）
    expect(page.findAll('[data-r-node]').length).toBeGreaterThanOrEqual(9)
  })

  it('⑩ R4 弹层里包含画布表格（含分镜列）；R5 弹层里不包含画布表格', async () => {
    const page = await mountPage()

    await page.find('[data-r-node="R4"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-canvas-panel]').exists()).toBe(true)
    expect(page.find('[data-storyboard-input="G1"]').exists()).toBe(true)
    expect(page.find('[data-generate-unit="G1"]').exists()).toBe(true)

    await page.find('[data-rnd-close]').trigger('click')
    await flushPromises()
    await page.find('[data-r-node="R5"]').trigger('click')
    await flushPromises()
    expect(page.find('[data-canvas-panel]').exists()).toBe(false)
    expect(page.find('[data-storyboard-input]').exists()).toBe(false)
    expect(page.find('[data-rnd-samples]').exists()).toBe(true)
  })

  it('⑪ 既有 data-canvas-* 选择器不被破坏', async () => {
    const page = await mountPage()

    await page.find('[data-r-node="R4"]').trigger('click')
    await flushPromises()

    expect(page.find('[data-canvas-panel]').exists()).toBe(true)
    expect(page.find('[data-canvas-open]').exists()).toBe(true)
    expect(page.find('[data-canvas-refresh]').exists()).toBe(true)
    expect(page.find('[data-canvas-tip]').exists()).toBe(true)
    expect(page.findAll('[data-canvas-unit]').length).toBe(2)
    expect(page.find('[data-canvas-copy="G1"]').exists()).toBe(true)
    expect(page.findAll('[data-canvas-panel]').length).toBe(1)
  })

  it('⑫ 样片找不到产物附件 → 占位提示（不拼不存在的静态路径）', async () => {
    mockGet({ '/artifacts': [] })
    const page = await mountPage()

    await page.find('[data-r-node="R5"]').trigger('click')
    await flushPromises()

    expect(page.find('[data-sample-video]').exists()).toBe(false)
    const ph = page.find('[data-sample-novideo="G1"]')
    expect(ph.exists()).toBe(true)
    expect(ph.text()).toContain('out/runs/run-43/samples/g1.mp4')
    // 仍然给得出 QA 结论与哈希（事实来自后端）
    expect(page.find('[data-sample-verdict="G1"]').text()).toContain('通过')
  })

  it('⑬ R5 弹层打开时节点卡仍在（既有口径未破坏）', async () => {
    const page = await mountPage()

    await page.find('[data-r-node="R5"]').trigger('click')
    await flushPromises()

    expect(page.findAll('[data-r-node]').length).toBeGreaterThanOrEqual(9)
    expect(page.find('[data-rnd-title]').text()).toContain('本地样片')
    expect(page.find('[data-rnd-sub]').text()).toContain('R5')
  })
})
