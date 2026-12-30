/**
 * 方案 A（2026-11-26）· 前端验收
 *   ① 一次点击 = 建 Run + 启动后端编排（两次 HTTP，用户只点一次）；
 *   ② 拆解期间只呈现后端事实（阶段名 + 已用时），不估算、不编造剩余；
 *   ③ 不暴露取消按钮；N1 仍由人给结论（RemakePanel 既有断言另见 p1Remake.spec.js）。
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
import CreativeProductionPage from '../src/views/CreativeProductionPage.vue'

const client = await import('../src/api/client')
const SERVICES = {
  checked_at: '2026-11-26T00:00:00', all_ok: false,
  services: [
    { name: 'comfyui', label: 'ComfyUI', state: 'failed', detail: '', remedy: '' },
    { name: 'rea_venv', label: 'rea', state: 'ok', detail: '', remedy: '' },
    { name: 'vlm', label: 'VLM', state: 'ok', detail: '', remedy: '' },
    { name: 'minimax_key', label: 'Key', state: 'not_configured', detail: '', remedy: '' },
  ],
  blocking: [], note: '',
}

function mockGet(map) {
  client.get.mockImplementation(async (path) => {
    for (const key of Object.keys(map)) if (path.includes(key)) return map[key]
    return null
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  client.post.mockResolvedValue({ ok: true })
  mockGet({
    '/services': SERVICES,
    '/remake/sources/candidates': { candidates: [], material_classes: [] },
  })
})

describe('方案 A · T5 自动编排', () => {
  it('① 发起一次点击调用 create + orchestrate/start（编排由后端驱动）', async () => {
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') {
        return { run: { id: 113, pipeline_key: 'remake.h3.local_to_api.v1' }, nodes: [] }
      }
      return { state: 'DECOMPOSE_RUNNING', active: true }
    })
    const card = mount(T5TaskCard, { global: { plugins: [createPinia()] } })
    await flushPromises()
    await card.find('[data-t5-start]').trigger('click')
    await flushPromises()
    const calls = client.post.mock.calls.map(([p]) => p)
    expect(calls).toContain('/runs/remake/create')
    expect(calls).toContain('/runs/113/remake/orchestrate/start')
    expect(card.emitted('started')[0][0].run.id).toBe(113)
  })

  it('② 拆解进度只呈现后端阶段与已用时，且不提供取消按钮', async () => {
    mockGet({
      '/services': SERVICES,
      '/remake/status': {
        orchestration: { active: true, state: 'DECOMPOSE_RUNNING', stage: '拆解中', reason_code: '' },
        nodes: [], assets: [], gates: [],
      },
      '/remake/decompose/status': { stage: '执行中：切镜 + ASR + OCR + VLM', elapsed_sec: 125 },
      '/remake/plan': { available: false },
    })
    const page = mount(CreativeProductionPage, { global: { plugins: [createPinia()] } })
    await flushPromises()
    // 让页面指向一个 Run（onStarted 由 T5 卡片触发）
    client.post.mockImplementation(async (path) => {
      if (path === '/runs/remake/create') return { run: { id: 113 } }
      return { state: 'DECOMPOSE_RUNNING', active: true }
    })
    await page.find('[data-t5-start]').trigger('click')
    await flushPromises()
    const box = page.find('[data-cp-decompose-progress]')
    expect(box.exists()).toBe(true)
    expect(box.find('[data-cp-decompose-stage]').text()).toContain('切镜')
    expect(box.find('[data-cp-decompose-elapsed]').text()).toContain('2 分 5 秒')
    expect(box.find('[data-cp-decompose-elapsed]').text()).not.toContain('预计剩余')
    expect(page.find('[data-cp-decompose-cancel]').exists()).toBe(false)
  })
})
