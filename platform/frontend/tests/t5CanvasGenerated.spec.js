/**
 * T5 复刻链 R4 画布（2026-11-30）· 真实出片状态与单单元操作。
 * 全部 API / window.open 打桩，不启动 worker、不占 GPU。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  get: vi.fn(),
  post: vi.fn(),
}))

import CanvasPanel from '../src/components/CanvasPanel.vue'
const client = await import('../src/api/client')

const AUTO_G1 = '镜#1：灰发少年在古堡走廊回头。'
const AUTO_G2 = '镜#2：金发女巫举起魔杖。；镜#3：两人隔空对峙。'

function makeCanvas() {
  // 2026-11-30：画布响应新增出片守卫字段（plan_frozen / r4_done / can_generate /
  // generate_block_reason）——与后端 `_start_node_impl` 同源。默认「已冻结 + R4 完成」，
  // 个别用例再覆盖成未冻结来验证置灰与原因码。
  const guard = { plan_frozen: true, plan_state: 'frozen', r4_done: true,
                  can_generate: true, generate_block_reason: '' }
  return {
    run_id: 118,
    comfyui_available: true,
    note: '画布改动不自动回流平台执行链。',
    workflows: [
      {
        unit: 'G1', frames: 124, layout: 'single', sha256: 'a'.repeat(64),
        canvas_filename: 'R链复刻_G1.json', canvas_dir: 'C:/ComfyUI/workflows',
        canvas_open_url: 'http://127.0.0.1:8188/?workflow=G1',
        // 故意与 generated 相反：状态必须看样片 Artifact，不看 workflow 发布标记。
        published: false, generated: true,
        sample_path: 'out/runs/run-118/samples/remake_g1_00002_.mp4',
        storyboard: 'Shot 1: creator English text stays verbatim.',
        storyboard_auto: AUTO_G1,
        ...guard,
      },
      {
        unit: 'G2', frames: 175, layout: 'single', sha256: 'b'.repeat(64),
        canvas_filename: 'R链复刻_G2.json', canvas_dir: 'C:/ComfyUI/workflows',
        canvas_open_url: '', published: true, generated: false, sample_path: '',
        storyboard: '', storyboard_auto: AUTO_G2,
        ...guard,
      },
    ],
  }
}

function mockPostSuccess() {
  client.post.mockImplementation(async (path, body) => {
    if (path.includes('/remake/canvas/storyboard')) {
      return {
        ok: true, unit: body.unit, cleared: !body.text,
        storyboard: body.text ? { [body.unit]: body.text } : {},
      }
    }
    if (path.includes('/remake/nodes/R5/start')) {
      return { queued: true, jobs: (body.units || []).map((unit) => ({ unit, job_key: `job-${unit}` })) }
    }
    return { ok: true }
  })
}

async function mountPanel(payload = makeCanvas()) {
  client.get.mockResolvedValue(payload)
  const panel = mount(CanvasPanel, { props: { runId: 118 } })
  await flushPromises()
  return panel
}

describe('T5 R4 画布 · generated / storyboard_auto / ComfyUI 监控', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.open = vi.fn()
    mockPostSuccess()
  })

  it('① 表格删除哈希列，并保留重新出片与既有面板选择器', async () => {
    const panel = await mountPanel()
    expect(panel.find('[data-canvas-panel]').exists()).toBe(true)
    expect(panel.find('[data-canvas-refresh]').exists()).toBe(true)
    expect(panel.find('thead').text()).not.toContain('哈希')
    expect(panel.find('thead').text()).toContain('重新出片')
    expect(panel.find('tbody').text()).not.toContain('aaaaaaaaaa')
  })

  it('② 人工英文原样优先；无人工时展示中文 storyboard_auto 与系统生成角标', async () => {
    const panel = await mountPanel()
    expect(panel.find('[data-storyboard-input="G1"]').element.value)
      .toBe('Shot 1: creator English text stays verbatim.')
    expect(panel.find('[data-storyboard-auto="G1"]').exists()).toBe(false)
    expect(panel.find('[data-storyboard-input="G2"]').element.value).toBe(AUTO_G2)
    expect(panel.find('[data-storyboard-auto="G2"]').text()).toBe('系统生成')
  })

  it('③ 自动文本仍可编辑，失焦即存后以人工文本为准', async () => {
    const panel = await mountPanel()
    const input = panel.find('[data-storyboard-input="G2"]')
    await input.setValue('人工修改：女巫放下魔杖。')
    await input.trigger('change')
    await flushPromises()
    expect(client.post).toHaveBeenCalledWith('/runs/118/remake/canvas/storyboard', {
      unit: 'G2', text: '人工修改：女巫放下魔杖。',
    })
    expect(panel.find('[data-storyboard-auto="G2"]').exists()).toBe(false)
    expect(input.element.value).toBe('人工修改：女巫放下魔杖。')
  })

  it('④ 清空人工分镜后回到系统展示文本，而不是留下空白', async () => {
    const panel = await mountPanel()
    const input = panel.find('[data-storyboard-input="G1"]')
    input.element.value = ''
    await input.trigger('input')
    await input.trigger('change')
    await flushPromises()
    expect(input.element.value).toBe(AUTO_G1)
    expect(panel.find('[data-storyboard-auto="G1"]').text()).toBe('系统生成')
    expect(client.post).toHaveBeenCalledTimes(1)
  })

  it('⑤ 状态只按 generated：已生成已发布绿，未生成未发布琥珀', async () => {
    const panel = await mountPanel()
    const done = panel.find('[data-unit-status="G1"]')
    const blocked = panel.find('[data-unit-status="G2"]')
    expect(done.text()).toBe('已发布')
    expect(done.classes()).toContain('st-DONE')
    expect(blocked.text()).toBe('未发布')
    expect(blocked.classes()).toContain('st-BLOCKED')
  })

  // 2026-11-30 口径变更（用户要求）：「生成视频」**不再入队出片**，改为跳到该单元
  // 在 ComfyUI 里的工作流页面去操作；平台出片仍由「重新出片」承担（守卫照旧）。
  // ⑥⑦⑦b⑩ 因此按新口径改写（断言对象从 POST 换成 window.open / 提示）。
  it('⑥ 已生成的单元：生成视频仍可点（跳 ComfyUI），并保留去本地样片卡片查看', async () => {
    const panel = await mountPanel()
    const button = panel.find('[data-generate-unit="G1"]')
    expect(button.attributes('disabled')).toBeUndefined()
    const hint = panel.find('[data-view-sample="G1"]')
    expect(hint.text()).toBe('去本地样片卡片查看')
    expect(hint.attributes('title')).toContain('remake_g1_00002_.mp4')
    await button.trigger('click')
    await flushPromises()
    // 跳 ComfyUI（老后端没有 canvas_deep_url 时退回 canvas_open_url），不入队出片。
    expect(window.open).toHaveBeenCalledWith(
      'http://127.0.0.1:8188/?workflow=G1', '_blank', 'noopener')
    expect(client.post).not.toHaveBeenCalled()
  })

  it('⑦ 未生成的生成视频按钮高亮可点，点击跳到该单元的 ComfyUI 页面（不再 POST）', async () => {
    const panel = await mountPanel()
    const button = panel.find('[data-generate-unit="G2"]')
    expect(button.attributes('disabled')).toBeUndefined()
    expect(button.classes()).toContain('primary')
    await button.trigger('click')
    await flushPromises()
    expect(window.open).toHaveBeenCalledWith('http://127.0.0.1:8188', '_blank', 'noopener')
    expect(client.post).not.toHaveBeenCalled()
  })

  it('⑦b plan 未冻结时：生成视频仍可点（跳 ComfyUI 不受冻结闸约束）+ 如实提示；重新出片仍置灰', async () => {
    const canvas = makeCanvas()
    for (const w of canvas.workflows) {
      w.plan_frozen = false
      w.plan_state = 'draft'
      w.r4_done = false
      w.can_generate = false
      w.generate_block_reason = 'plan_not_frozen'
    }
    const panel = await mountPanel(canvas)
    const gen = panel.find('[data-generate-unit="G2"]')
    // 冻结闸管的是平台出片，不管用户在 ComfyUI 里手动执行 → 不置灰。
    expect(gen.attributes('disabled')).toBeUndefined()
    expect(panel.find('[data-generate-hint="G2"]').text()).toContain('方案未冻结')
    expect(panel.find('[data-generate-hint="G2"]').text())
      .toContain('你在 ComfyUI 里手动执行不受影响')
    expect(panel.find('[data-generate-blocked="G2"]').text()).toContain('plan_not_frozen')
    const regen = panel.find('[data-regenerate-unit="G1"]')
    expect(regen.attributes('disabled')).toBeDefined()
    expect(regen.classes()).toContain('ghost')
    // 平台出片那条路仍被守卫挡着（不发请求）。
    await regen.trigger('click')
    expect(client.post).not.toHaveBeenCalled()
  })

  it('⑧ 已生成的重新出片按钮高亮可点，复用 R5 单单元端点', async () => {
    const panel = await mountPanel()
    const button = panel.find('[data-regenerate-unit="G1"]')
    expect(button.attributes('disabled')).toBeUndefined()
    expect(button.classes()).toContain('primary')
    await button.trigger('click')
    await flushPromises()
    expect(client.post).toHaveBeenCalledWith('/runs/118/remake/nodes/R5/start', { units: ['G1'] })
    expect(panel.find('[data-canvas-msg]').text()).toContain('已入队 G1（1 个作业），等待 worker 出片')
  })

  it('⑨ 未生成的重新出片按钮置灰，点击不发请求', async () => {
    const panel = await mountPanel()
    const button = panel.find('[data-regenerate-unit="G2"]')
    expect(button.attributes('disabled')).toBeDefined()
    expect(button.classes()).toContain('ghost')
    await button.trigger('click')
    expect(client.post).not.toHaveBeenCalled()
  })

  it('⑩ 生成视频已改为跳转（不再入队）→ 不发请求、不显示入队/失败反馈；平台出片原因码由「重新出片」承担', async () => {
    client.post.mockResolvedValue({ blocked: true, reason_code: 'plan_not_frozen', reason_text: '执行方案未冻结' })
    const panel = await mountPanel()
    await panel.find('[data-generate-unit="G2"]').trigger('click')
    await flushPromises()
    expect(client.post).not.toHaveBeenCalled()
    expect(panel.find('[data-canvas-error]').exists()).toBe(false)
    expect(panel.find('[data-canvas-msg]').exists()).toBe(false)
    expect(window.open).toHaveBeenCalled()
  })

  it('⑪ 重新出片失败同样显示后端原因码', async () => {
    client.post.mockResolvedValue({ blocked: true, reason_code: 'plan_not_frozen', reason_text: '执行方案未冻结' })
    const panel = await mountPanel()
    await panel.find('[data-regenerate-unit="G1"]').trigger('click')
    await flushPromises()
    expect(panel.find('[data-canvas-error]').text()).toContain('plan_not_frozen')
  })

  it('⑫ 操作列直接 window.open 本单元 canvas_open_url，不再复制指引', async () => {
    const panel = await mountPanel()
    await panel.find('[data-canvas-open-unit="G1"]').trigger('click')
    expect(window.open).toHaveBeenCalledWith('http://127.0.0.1:8188/?workflow=G1', '_blank', 'noopener')
    expect(panel.find('[data-canvas-copy]').exists()).toBe(false)
    expect(panel.text()).not.toContain('复制打开指引')
  })

  it('⑬ 单元缺 canvas_open_url 时退化打开 ComfyUI 站点根', async () => {
    const panel = await mountPanel()
    await panel.find('[data-canvas-open-unit="G2"]').trigger('click')
    expect(window.open).toHaveBeenCalledWith('http://127.0.0.1:8188', '_blank', 'noopener')
  })

  it('⑭ ComfyUI 可用显示绿色与在线提示，顶部旧打开按钮取消', async () => {
    const panel = await mountPanel()
    const status = panel.find('[data-comfyui-status]')
    expect(status.text()).toBe('ComfyUI 画布：可用')
    expect(status.classes()).toContain('st-DONE')
    expect(panel.find('[data-comfyui-help]').attributes('title'))
      .toBe('ComfyUI 在线，可在画布里打开本单元工作流并编辑（画布改动不自动回流平台执行链）。')
    expect(panel.find('[data-canvas-open]').exists()).toBe(false)
    expect(panel.text()).not.toContain('打开 ComfyUI 画布 ↗')
  })

  it('⑮ ComfyUI 不可用显示琥珀与启动指引，刷新后可恢复可用状态', async () => {
    const payload = makeCanvas()
    payload.comfyui_available = false
    const panel = await mountPanel(payload)
    const status = panel.find('[data-comfyui-status]')
    expect(status.text()).toBe('ComfyUI 画布：不可用')
    expect(status.classes()).toContain('st-BLOCKED')
    expect(panel.find('[data-comfyui-help]').attributes('title'))
      .toBe('ComfyUI 未打开 → 画布不可用。请先启动 ComfyUI（127.0.0.1:8188），再回来点刷新。')
    client.get.mockResolvedValue(makeCanvas())
    await panel.find('[data-canvas-refresh]').trigger('click')
    await flushPromises()
    expect(panel.find('[data-comfyui-status]').text()).toBe('ComfyUI 画布：可用')
  })

  it('⑯ 去本地样片卡片查看会触发既有 R5 节点卡', async () => {
    const r5 = document.createElement('button')
    r5.setAttribute('data-r-node', 'R5')
    const clicked = vi.fn()
    r5.addEventListener('click', clicked)
    document.body.appendChild(r5)
    const panel = await mountPanel()
    await panel.find('[data-view-sample="G1"]').trigger('click')
    expect(clicked).toHaveBeenCalledTimes(1)
    r5.remove()
  })
})
