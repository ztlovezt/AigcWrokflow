/**
 * R33 修复④：HTTP 404 **不得**把工作台标成「后端不可达」。
 *
 * 背景（2026-11-14）：`client.get()` 把 404 与网络失败混为一谈 →
 * 任何"服务端可达但这笔业务不成立"的请求（如 N7 草稿尚未生成的 404）
 * 都会触发 setOffline(true) → 整个工作台弹「后端不可达」离线横幅。
 *
 * 本文件**不 mock client**（要测真实实现），只 mock fetch。
 */
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

describe('R33 修复④ 404 不置离线', () => {
  let offlineCalls = []
  let unhook = null

  beforeEach(async () => {
    offlineCalls = []
    const client = await import('../src/api/client')
    unhook = client.onOfflineChange((v) => offlineCalls.push(v))
  })

  afterEach(() => {
    if (unhook) unhook()
    delete global.fetch
  })

  it('404（业务不成立）→ 不置离线，返回服务端给的 JSON', async () => {
    global.fetch = vi.fn(async () => ({
      ok: false, status: 404,
      json: async () => ({ detail: '没有草稿' }),
    }))
    const { get } = await import('../src/api/client')
    const d = await get('/runs/43/n7/draft', 'probe404')
    expect(d).toEqual({ detail: '没有草稿' })
    expect(offlineCalls).not.toContain(true)
  })

  it('5xx（服务端故障）→ 置离线', async () => {
    global.fetch = vi.fn(async () => ({
      ok: false, status: 503, json: async () => ({ detail: '服务不可用' }),
    }))
    const { get } = await import('../src/api/client')
    await get('/runs/43/n7/draft', 'probe503')
    expect(offlineCalls).toContain(true)
  })

  it('网络异常（fetch 抛错）→ 置离线', async () => {
    global.fetch = vi.fn(async () => { throw new Error('ECONNREFUSED') })
    const { get } = await import('../src/api/client')
    await get('/runs/43/n7/draft', 'probeNet')
    expect(offlineCalls).toContain(true)
  })

  it('200 → 正常返回并解除离线', async () => {
    global.fetch = vi.fn(async () => ({
      ok: true, status: 200, json: async () => ({ available: true }),
    }))
    const { get } = await import('../src/api/client')
    const d = await get('/runs/43/n7/draft', 'probe200')
    expect(d).toEqual({ available: true })
    expect(offlineCalls).toContain(false)
  })
})
