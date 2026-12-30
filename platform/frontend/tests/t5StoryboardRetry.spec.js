/**
 * T5（2026-11-30）· 分镜「重试自动分镜」按钮。
 *
 * 口径：
 *   - **有回落提示时**才出现按钮（没失败时不必显眼）；
 *   - 点击顺序固定：**先调 invalidate 端点 → 再重新拉一次 canvas**；
 *   - **人工分镜不受影响**（人工文本存在 Run.params["storyboard"]，与自动缓存无关）。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  get: vi.fn(),
  post: vi.fn(),
}))

import CanvasPanel from '../src/components/CanvasPanel.vue'
const client = await import('../src/api/client')

const LLM_TEXT = '雪原营地中，银发女战士以长枪拦住旅人，冷峻对峙建立冲突，情绪正式而紧绷。'

function row(unit, extra = {}) {
  return {
    unit, frames: 124, layout: 'single', canvas_filename: `R链复刻_${unit}.json`,
    canvas_dir: 'C:/ComfyUI/workflows', canvas_open_url: '',
    generated: false, sample_path: '', storyboard: '', ...extra,
  }
}

function payload(overrides = {}) {
  return {
    run_id: 118,
    comfyui_available: true,
    storyboard_llm: { model: 'MiniMax-M3.1-Flash', cache_hits: 0, llm_calls: 2,
                      llm_units_generated: 2 },
    workflows: [
      row('G1', { storyboard_auto: LLM_TEXT, storyboard_auto_source: 'llm_brief',
                  llm_error: '' }),
      row('G2', { storyboard_auto: '镜#2：金发女巫举起魔杖。',
                  storyboard_auto_source: 'breakdown_fallback', llm_error: 'http_402' }),
    ],
    ...overrides,
  }
}

async function mountPanel(data = payload()) {
  client.get.mockResolvedValue(data)
  const panel = mount(CanvasPanel, { props: { runId: 118 } })
  await flushPromises()
  return panel
}

describe('T5 · 分镜「重试自动分镜」', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    client.get.mockResolvedValue(payload())
    client.post.mockResolvedValue({ ok: true, invalidated: 3 })
  })

  it('① 有回落提示时才出现「重试自动分镜」按钮', async () => {
    const panel = await mountPanel()
    const btn = panel.find('[data-storyboard-retry]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toContain('重试自动分镜')
  })

  it('② 全部成功时不显示按钮（不必显眼）', async () => {
    const data = payload()
    data.workflows = [row('G1', { storyboard_auto: LLM_TEXT,
                                 storyboard_auto_source: 'llm_brief', llm_error: '' })]
    const panel = await mountPanel(data)
    expect(panel.find('[data-storyboard-retry]').exists()).toBe(false)
  })

  it('③ 点击先调 invalidate 端点，再重新拉一次 canvas', async () => {
    const panel = await mountPanel()
    client.get.mockClear()
    const btn = panel.find('[data-storyboard-retry]')
    await btn.trigger('click')
    await flushPromises()

    // 先失效
    expect(client.post).toHaveBeenCalledTimes(1)
    expect(client.post.mock.calls[0][0])
      .toBe('/runs/118/remake/canvas/storyboard/invalidate')
    // 再拉画布
    expect(client.get).toHaveBeenCalledTimes(1)
    expect(client.get.mock.calls[0][0]).toBe('/runs/118/remake/canvas')
    // 顺序：post 在 get 之前（失效在前、重算在后）
    expect(client.post.mock.invocationCallOrder[0])
      .toBeLessThan(client.get.mock.invocationCallOrder[0])
  })

  it('④ 失效失败时如实报原因码，不假装成功', async () => {
    client.post.mockResolvedValue({
      blocked: true, reason_code: 'unit_not_in_plan',
      reason_text: '方案里没有单元 G99',
    })
    const panel = await mountPanel()
    client.get.mockClear()          // 清掉挂载时的首次加载
    await panel.find('[data-storyboard-retry]').trigger('click')
    await flushPromises()
    expect(panel.find('[data-canvas-error]').text()).toContain('unit_not_in_plan')
    // 失效失败 → 不重新拉画布（避免拿旧缓存再糊弄一次）
    expect(client.get).toHaveBeenCalledTimes(0)
  })

  it('⑤ 回落提示带上后端给的原因码，不自己猜', async () => {
    const panel = await mountPanel()
    const tip = panel.find('[data-storyboard-fallback-tip]')
    expect(tip.exists()).toBe(true)
    expect(tip.text()).toContain('自动分镜已回落')
    expect(tip.text()).toContain('http_402')
  })

  it('⑥ 人工分镜不受影响：重试后人工文本仍原样显示', async () => {
    const data = payload()
    data.workflows = [
      row('G1', { storyboard: 'Creator English storyboard stays verbatim.',
                  storyboard_auto: '不应覆盖人工文本',
                  storyboard_auto_source: 'llm_brief', llm_error: '' }),
      row('G2', { storyboard_auto: '镜#2：金发女巫举起魔杖。',
                  storyboard_auto_source: 'breakdown_fallback', llm_error: 'http_402' }),
    ]
    const panel = await mountPanel(data)
    await panel.find('[data-storyboard-retry]').trigger('click')
    await flushPromises()
    expect(panel.find('[data-storyboard-input="G1"]').element.value)
      .toBe('Creator English storyboard stays verbatim.')
    // invalidate 端点的 body 不带任何分镜文本 → 人工分镜不会被清空
    expect(client.post.mock.calls[0][1]).toEqual({})
  })
})
