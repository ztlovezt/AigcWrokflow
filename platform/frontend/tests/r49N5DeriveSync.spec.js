/**
 * R49 · N5「派生指标与候选清单」两处入口的同步关系。
 *
 * 问题（Run #91 实证）：发起页 N5 步只渲染只读条，未产出时显示
 * 「⏳ 待产出…脚本侧跑完派生脚本后，此处会自动翻牌」——页面上**没有任何动作**
 * 能推进，用户必须自己去终端敲派生脚本；且 N5 没有自己的重跑通道
 * （唯一重跑入口在「N4.5 批次报告」区，那是 N4.5 的）。
 *
 * 修复：N5Strip 组件自身承载「生成/重跑派生」动作，Run 列表与发起页
 * **共用同一组件** → 两处状态天然同步；派生完成后冒泡 done → 刷新 Run。
 *
 * 本文件锁住：
 *   ① 未产出时渲染「生成派生指标与候选清单」按钮（不是一句没用的提示）；
 *   ② 已产出时渲染「重跑派生」+「查看候选与交付物」；
 *   ③ 点击生成 → 调 POST /n5/derive/start，并轮询 /n5/derive/status；
 *   ④ 派生完成后冒泡 done 事件（上层据此刷新 Run，两处同源）；
 *   ⑤ 失败时给出可读原因，不静默。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import N5Strip from '../src/components/N5Strip.vue'
const client = await import('../src/api/client')

const N5_READY = {
  available: true, batch: 'T1-20261123-持械入宋', files: 3,
  sample_count: 24, candidate_count: 24, hit_count: 8, readonly: true,
}
const N5_PENDING = {
  available: false, batch: 'T1-20261123-持械入宋', files: 0,
  sample_count: null, candidate_count: null, hit_count: null, readonly: true,
}

describe('R49 · N5 派生两处入口同步', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n5/derive/status')) return { running: false, phase: 'idle' }
      return null
    })
  })

  it('① 未产出时给出「生成派生」动作（而不是一句没用的提示）', async () => {
    const w = mount(N5Strip, { props: { n5: N5_PENDING, runId: 91 } })
    await flushPromises()
    const btn = w.find('[data-n5-derive]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toContain('生成派生')
    // 未产出时不给「查看候选」（没东西可看）
    expect(w.find('[data-n5-open]').exists()).toBe(false)
  })

  it('② 已产出时给出「重跑派生」+「查看候选与交付物」', async () => {
    const w = mount(N5Strip, { props: { n5: N5_READY, runId: 91 } })
    await flushPromises()
    expect(w.find('[data-n5-derive]').text()).toContain('重跑派生')
    expect(w.find('[data-n5-open]').exists()).toBe(true)
    // 数值来自后端 n5 摘要（前端不重算）
    expect(w.text()).toContain('24')
    expect(w.text()).toContain('候选')
  })

  it('③ 点击生成 → 调 POST /n5/derive/start 并轮询状态', async () => {
    const post = vi.fn(async () => ({ started: true, batch: 'T1-20261123-持械入宋' }))
    client.post.mockImplementation(post)
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n5/derive/status')) {
        return { running: false, phase: 'done', files: 3 }
      }
      return null
    })
    const w = mount(N5Strip, { props: { n5: N5_PENDING, runId: 91 } })
    await flushPromises()
    await w.find('[data-n5-derive]').trigger('click')
    await flushPromises()
    expect(post).toHaveBeenCalledWith('/runs/91/n5/derive/start', {})
  })

  it('④ 派生完成后冒泡 done（上层据此刷新 Run，两处同源）', async () => {
    client.post.mockImplementation(async () => ({ started: true }))
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n5/derive/status')) {
        return { running: false, phase: 'done', files: 3 }
      }
      return null
    })
    const w = mount(N5Strip, { props: { n5: N5_PENDING, runId: 91 } })
    await flushPromises()
    await w.find('[data-n5-derive]').trigger('click')
    // 等轮询到终态（轮询间隔 1s，两轮足够）
    for (let i = 0; i < 3; i++) {
      await new Promise((r) => setTimeout(r, 1000))
      await flushPromises()
    }
    expect(w.emitted('done')).toBeTruthy()
  }, 15000)

  it('⑤ 发起失败时给出可读原因，不静默', async () => {
    client.post.mockImplementation(async () => ({
      blocked: true, reason_text: '缺少可作为派生输入的产物：视频内容表',
    }))
    const w = mount(N5Strip, { props: { n5: N5_PENDING, runId: 91 } })
    await flushPromises()
    await w.find('[data-n5-derive]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('缺少可作为派生输入的产物')
  })
})
