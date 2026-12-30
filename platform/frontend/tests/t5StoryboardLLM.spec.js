/** T5 R4（2026-11-30）· LLM brief 分镜来源徽标与失败不静默。 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  get: vi.fn(),
  post: vi.fn(),
}))

import CanvasPanel from '../src/components/CanvasPanel.vue'
const client = await import('../src/api/client')

const LLM_TEXT = '雪原营地中，银发女战士以长枪拦住旅人，冷峻对峙建立冲突，情绪正式而紧绷。'
const FALLBACK_TEXT = '镜#2：金发女巫举起魔杖。；镜#3：两人隔空对峙。'

function row(unit, extra = {}) {
  return {
    unit, frames: 124, layout: 'single', canvas_filename: `R链复刻_${unit}.json`,
    canvas_dir: 'C:/ComfyUI/workflows', canvas_open_url: '',
    generated: false, sample_path: '', storyboard: '',
    // 2026-11-30：出片守卫字段（与后端同源；本文件的用例都默认已冻结 + R4 完成）
    plan_frozen: true, plan_state: 'frozen', r4_done: true,
    can_generate: true, generate_block_reason: '',
    ...extra,
  }
}

function payload() {
  return {
    run_id: 118,
    comfyui_available: true,
    storyboard_llm: { model: 'MiniMax-M3.1-Flash', cache_hits: 0, llm_calls: 4 },
    workflows: [
      row('G1', {
        storyboard_auto: LLM_TEXT, storyboard_auto_source: 'llm_brief', llm_error: '',
      }),
      row('G2', {
        storyboard_auto: FALLBACK_TEXT, storyboard_auto_source: 'breakdown_fallback',
        llm_error: 'http_402',
      }),
      row('G3', {
        storyboard: 'Creator English storyboard stays verbatim.',
        storyboard_auto: '不应覆盖人工文本', storyboard_auto_source: 'llm_brief', llm_error: '',
      }),
      row('G4', {
        storyboard_auto: '镜#4（无描述）', storyboard_auto_source: 'brief_unavailable_fallback',
        llm_error: 'brief_unavailable',
      }),
    ],
  }
}

async function mountPanel(data = payload()) {
  client.get.mockResolvedValue(data)
  const panel = mount(CanvasPanel, { props: { runId: 118 } })
  await flushPromises()
  return panel
}

describe('T5 R4 · storyboard_auto_source / llm_error', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    client.post.mockResolvedValue({ ok: true, storyboard: {} })
  })

  it('① llm_brief 显示「LLM 生成」并暴露真实 source', async () => {
    const panel = await mountPanel()
    const badge = panel.find('[data-storyboard-auto="G1"]')
    expect(badge.text()).toBe('LLM 生成')
    expect(badge.attributes('data-storyboard-source')).toBe('llm_brief')
    expect(badge.classes()).not.toContain('cpv-auto-fallback')
    expect(panel.find('[data-storyboard-llm-error="G1"]').exists()).toBe(false)
  })

  it('② breakdown_fallback 显示「拆解回落」，不是伪装成 LLM 成功', async () => {
    const panel = await mountPanel()
    const badge = panel.find('[data-storyboard-auto="G2"]')
    expect(badge.text()).toBe('拆解回落')
    expect(badge.attributes('data-storyboard-source')).toBe('breakdown_fallback')
    expect(badge.classes()).toContain('cpv-auto-fallback')
  })

  it('③ brief_unavailable_fallback 同样标拆解回落并给出缺失原因', async () => {
    const panel = await mountPanel()
    const badge = panel.find('[data-storyboard-auto="G4"]')
    expect(badge.text()).toBe('拆解回落')
    expect(badge.attributes('data-storyboard-source')).toBe('brief_unavailable_fallback')
    expect(panel.find('[data-storyboard-llm-error="G4"]').text()).toContain('brief_unavailable')
  })

  it('④ http_402 轻提示可见且 badge title 也含原因码，不静默', async () => {
    const panel = await mountPanel()
    const hint = panel.find('[data-storyboard-llm-error="G2"]')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toContain('自动分镜回落')
    expect(hint.text()).toContain('http_402')
    expect(panel.find('[data-storyboard-auto="G2"]').attributes('title')).toContain('http_402')
  })

  it('⑤ 人工英文分镜原样优先，来源徽标和自动错误都不抢人工内容', async () => {
    const panel = await mountPanel()
    expect(panel.find('[data-storyboard-input="G3"]').element.value)
      .toBe('Creator English storyboard stays verbatim.')
    expect(panel.find('[data-storyboard-auto="G3"]').exists()).toBe(false)
    expect(panel.find('[data-storyboard-llm-error="G3"]').exists()).toBe(false)
  })

  it('⑥ 无人工时输入框展示 LLM 中文创作意图全文', async () => {
    const panel = await mountPanel()
    expect(panel.find('[data-storyboard-input="G1"]').element.value).toBe(LLM_TEXT)
    expect(panel.find('[data-storyboard-input="G1"]').element.value).toMatch(/[\u4e00-\u9fff]/)
    expect(panel.find('[data-storyboard-input="G1"]').element.value).not.toContain('镜#1')
  })

  it('⑦ 回落时仍展示中文事实拼接，不出现空白分镜', async () => {
    const panel = await mountPanel()
    expect(panel.find('[data-storyboard-input="G2"]').element.value).toBe(FALLBACK_TEXT)
    expect(panel.find('[data-storyboard-input="G2"]').element.value).toContain('金发女巫')
  })

  it('⑧ 旧响应缺 source 时保留「系统生成」兼容徽标', async () => {
    const data = payload()
    data.workflows = [row('G1', { storyboard_auto: '镜#1：旧版事实描述。' })]
    const panel = await mountPanel(data)
    const badge = panel.find('[data-storyboard-auto="G1"]')
    expect(badge.text()).toBe('系统生成')
    expect(badge.attributes('data-storyboard-source')).toBe('legacy')
  })
})
