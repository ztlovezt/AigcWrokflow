/**
 * 回归：T5 来源选择器的失败诊断（2026-11-26 实测缺陷）。
 *
 * 缺陷：dev server 用 `--noreload` 启动时，新增路由不生效 →
 * `GET /api/remake/sources/candidates` 返回 **404**（Django 默认 HTML 页面）
 * → `client.get()` 里 `r.json()` 解析失败 → `d = null`
 * → 页面报「候选列表读取失败（**后端不可达**）」。
 *
 * 真相是 **404（路由未加载）**，不是网络断——错误文案把排查方向带偏了。
 *
 * 本用例钉住两件事：
 *   ① 后端 404（非 JSON 体）→ 页面提示「后端无此路由」，**不是**「后端不可达」；
 *   ② 真的网络失败 → 仍报「后端不可达」。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const client = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  isOffline: false,
}))

vi.mock('../src/api/client', () => ({
  get: client.get,
  post: client.post,
  getLastGood: () => null,
  isOffline: () => false,
}))

import T5TaskCard from '../src/components/T5TaskCard.vue'

/** 造一个「Django 404 HTML 页」的响应（JSON 解析必失败） */
function html404Response() {
  return {
    ok: false,
    status: 404,
    json: async () => { throw new SyntaxError('Unexpected token < in JSON') },
  }
}

describe('T5 来源选择器 · 失败诊断（2026-11-26 缺陷回归）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    client.get.mockReset()
    client.post.mockReset()
    client.get.mockResolvedValue(null)
  })

  it('① 后端 404（路由未加载）→ 提示「后端无此路由」，不误报为「后端不可达」', async () => {
    // 复现 client.get 的真实行为：404 + HTML 体 → 返回带 __error 的对象
    client.get.mockResolvedValue({
      __error: true,
      status: 404,
      reason_code: 'route_not_found',
      reason_text: '后端无此路由（可能服务进程未重启，未加载新增路由）',
    })

    const w = mount(T5TaskCard, { global: { plugins: [createPinia()] } })
    await new Promise(r => setTimeout(r, 60))
    await w.vm.$nextTick()

    const err = w.find('[data-t5-cand-error]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('后端无此路由')
    expect(err.text()).not.toContain('后端不可达')
  })

  it('② 真·网络失败 → 仍报「后端不可达」', async () => {
    client.get.mockResolvedValue(null)   // 网络层失败：client.get 返回 null

    const w = mount(T5TaskCard, { global: { plugins: [createPinia()] } })
    await new Promise(r => setTimeout(r, 60))
    await w.vm.$nextTick()

    const err = w.find('[data-t5-cand-error]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('后端不可达')
  })
})
