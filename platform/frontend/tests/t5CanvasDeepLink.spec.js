/**
 * T5 R4 画布 · **逐单元深链**（2026-11-30）。
 *
 * 查证结论（Playwright 实测 ComfyUI 0.45）：
 *   - `?workflow=<文件名>` / `#<uuid>` 都**不生效**（落回默认图）；
 *   - 唯一生效的是 **`?workflows=<文件夹名>`**（前端 `useFolderWorkflowsUrlLoader`
 *     会去 `workflows/<文件夹>/` 下找 *.json 载入画布）。
 * 所以平台给每个单元建专属文件夹 + 同名工作流副本，深链即 `?workflows=<文件夹>`。
 *
 * 本文件只测**前端行为**（不启动 ComfyUI、不占 GPU）：
 *   ①「生成视频」按钮跳转的是**该单元**的深链（URL 含该单元 canvas_filename 所在文件夹）；
 *   ② 顶部旧按钮与旧长说明已移除；
 *   ③ 逐单元 URL 各不相同；
 *   ④ can_generate=false 时按钮**仍可点**（跳 ComfyUI 不受冻结闸约束）但旁边有未冻结提示；
 *   ⑤ 操作列用同一个深链；
 *   ⑥ 平台出片能力（重新出片 → R5 单点端点）仍在。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  get: vi.fn(),
  post: vi.fn(),
}))

import CanvasPanel from '../src/components/CanvasPanel.vue'
const client = await import('../src/api/client')

function makeCanvas() {
  const guard = { plan_frozen: true, plan_state: 'frozen', r4_done: true,
                  can_generate: true, generate_block_reason: '' }
  return {
    run_id: 118,
    comfyui_available: true,
    // 后端 2026-11-30 起给的**简洁**指引（不再回传那段长说明）。
    note: '点各行的「生成视频」→ 直接跳到该单元在 ComfyUI 里的工作流，可在里面调参并手动执行。',
    workflows: [
      {
        unit: 'G1', frames: 124, layout: 'single', sha256: 'a'.repeat(64),
        canvas_filename: 'R链复刻_G1.json', canvas_dir: 'C:/ComfyUI/user/default/workflows',
        canvas_open_url: 'http://127.0.0.1:8188',
        canvas_deep_url: 'http://127.0.0.1:8188/?workflows=R4_G1',
        canvas_deep_folder: 'R4_G1',
        canvas_deep_ready: true,
        published: true, generated: true,
        sample_path: 'out/runs/run-118/samples/remake_g1_00002_.mp4',
        storyboard: 'Shot 1', storyboard_auto: '镜#1：灰发少年在古堡走廊回头。',
        ...guard,
      },
      {
        unit: 'G2', frames: 175, layout: 'single', sha256: 'b'.repeat(64),
        canvas_filename: 'R链复刻_G2.json', canvas_dir: 'C:/ComfyUI/user/default/workflows',
        canvas_open_url: 'http://127.0.0.1:8188',
        canvas_deep_url: 'http://127.0.0.1:8188/?workflows=R4_G2',
        canvas_deep_folder: 'R4_G2',
        canvas_deep_ready: true,
        published: true, generated: false, sample_path: '',
        storyboard: '', storyboard_auto: '镜#2：金发女巫举起魔杖。',
        ...guard,
      },
      {
        unit: 'G3', frames: 192, layout: 'single', sha256: 'c'.repeat(64),
        canvas_filename: 'R链复刻_G3.json', canvas_dir: 'C:/ComfyUI/user/default/workflows',
        canvas_open_url: 'http://127.0.0.1:8188',
        canvas_deep_url: 'http://127.0.0.1:8188/?workflows=R4_G3',
        canvas_deep_folder: 'R4_G3',
        canvas_deep_ready: true,
        published: true, generated: false, sample_path: '',
        storyboard: '', storyboard_auto: '镜#3：两人隔空对峙。',
        ...guard,
      },
    ],
  }
}

async function mountPanel(payload = makeCanvas()) {
  client.get.mockResolvedValue(payload)
  const panel = mount(CanvasPanel, { props: { runId: 118 } })
  await flushPromises()
  return panel
}

describe('T5 R4 画布 · 逐单元深链（跳 ComfyUI 操作）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.open = vi.fn()
    client.post.mockResolvedValue({ ok: true, jobs: [] })
  })

  it('① 「生成视频」跳到**该单元**的 ComfyUI 深链（新标签页），不再入队出片', async () => {
    const panel = await mountPanel()
    await panel.find('[data-generate-unit="G3"]').trigger('click')
    await flushPromises()
    expect(window.open).toHaveBeenCalledTimes(1)
    const [url, target, features] = window.open.mock.calls[0]
    expect(url).toBe('http://127.0.0.1:8188/?workflows=R4_G3')
    expect(target).toBe('_blank')
    expect(features).toBe('noopener')
    // **不再**走「入队出片」那条路：点生成视频不发 R5 请求。
    expect(client.post).not.toHaveBeenCalled()
  })

  it('② 顶部旧「打开 ComfyUI 画布」按钮与旧长说明已移除', async () => {
    const panel = await mountPanel()
    expect(panel.find('[data-canvas-open]').exists()).toBe(false)
    expect(panel.text()).not.toContain('打开 ComfyUI 画布 ↗')
    // 旧的长说明（画布内容 = 平台生成的 workflow JSON；…不自动回流…）不再出现。
    expect(panel.text()).not.toContain('画布内容 = 平台生成的 workflow JSON')
    expect(panel.text()).not.toContain('不自动回流')
    // 换成一句简洁的操作指引。
    expect(panel.find('[data-canvas-tip]').text()).toContain('跳到该单元在 ComfyUI 里的工作流')
  })

  it('③ 逐单元深链各不相同：点谁跳谁', async () => {
    const panel = await mountPanel()
    await panel.find('[data-generate-unit="G1"]').trigger('click')
    await panel.find('[data-generate-unit="G2"]').trigger('click')
    await panel.find('[data-generate-unit="G3"]').trigger('click')
    await flushPromises()
    const urls = window.open.mock.calls.map((c) => c[0])
    expect(urls).toEqual([
      'http://127.0.0.1:8188/?workflows=R4_G1',
      'http://127.0.0.1:8188/?workflows=R4_G2',
      'http://127.0.0.1:8188/?workflows=R4_G3',
    ])
    expect(new Set(urls).size).toBe(3)
    // 深链 URL 里带的是该单元的**专属文件夹**（其下放同名工作流副本）。
    expect(urls[2]).toContain('R4_G3')
  })

  it('④ plan 未冻结时按钮**仍可点**（跳 ComfyUI 不受冻结闸约束），但旁边如实提示', async () => {
    const canvas = makeCanvas()
    for (const w of canvas.workflows) {
      w.plan_frozen = false
      w.plan_state = 'draft'
      w.r4_done = false
      w.can_generate = false
      w.generate_block_reason = 'plan_not_frozen'
    }
    const panel = await mountPanel(canvas)
    const btn = panel.find('[data-generate-unit="G2"]')
    expect(btn.attributes('disabled')).toBeUndefined()
    await btn.trigger('click')
    await flushPromises()
    expect(window.open).toHaveBeenCalledWith(
      'http://127.0.0.1:8188/?workflows=R4_G2', '_blank', 'noopener')
    const hint = panel.find('[data-generate-hint="G2"]')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toContain('方案未冻结')
    expect(hint.text()).toContain('你在 ComfyUI 里手动执行不受影响')
  })

  it('⑤ 操作列用**同一个**逐单元深链', async () => {
    const panel = await mountPanel()
    await panel.find('[data-canvas-open-unit="G3"]').trigger('click')
    expect(window.open).toHaveBeenCalledWith(
      'http://127.0.0.1:8188/?workflows=R4_G3', '_blank', 'noopener')
  })

  it('⑥ 平台出片能力保留：「重新出片」仍走 R5 单点端点', async () => {
    const panel = await mountPanel()
    const regen = panel.find('[data-regenerate-unit="G1"]')
    expect(regen.attributes('disabled')).toBeUndefined()
    await regen.trigger('click')
    await flushPromises()
    expect(client.post).toHaveBeenCalledWith('/runs/118/remake/nodes/R5/start', { units: ['G1'] })
  })

  it('⑦ 深链未就绪时不返回那个链接（ComfyUI 会静默落回默认图），退回站点根并说明', async () => {
    const canvas = makeCanvas()
    canvas.workflows[2].canvas_deep_ready = false
    const panel = await mountPanel(canvas)
    await panel.find('[data-generate-unit="G3"]').trigger('click')
    await flushPromises()
    expect(window.open).toHaveBeenCalledWith(
      'http://127.0.0.1:8188', '_blank', 'noopener')
    expect(panel.find('[data-canvas-error]').text()).toContain('canvas_deep_unavailable')
  })
})
