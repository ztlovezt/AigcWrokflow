/**
 * 数据层：API 或 mock；失败进入离线兜底并保留最后一份数据。
 *
 * 阶段 1 等价迁移要求（方案 §8.2）：
 *   - GET 失败 → 置离线标志 + 返回该接口的「最后一份有效数据」；
 *   - 任一 GET 成功 → 解除离线标志；
 *   - mock 模式仅在 ?mock=1 时启用，mock 数据不得落入真实链路。
 */

const API = '/api'

export const isMock = (() => {
  if (typeof window === 'undefined') return false
  const qs = new URLSearchParams(window.location.search)
  return qs.get('mock') === '1'
})()

/** 每个接口键的「最后一份有效数据」。 */
const lastGood = new Map()

/** 离线标志的订阅者（由 workbenchStore 注册）。 */
let offlineHandler = null
export function onOfflineChange(fn) {
  offlineHandler = fn
}
function setOffline(v) {
  if (offlineHandler) offlineHandler(v)
}

export function getLastGood(key) {
  return lastGood.get(key)
}

/**
 * 取数据。mock 模式直接返回 mock 数据；真实模式 fetch，失败则离线兜底。
 * @param {string} path  API 路径（不含 /api 前缀）
 * @param {string} mockKey  mock 数据键；也是 lastGood 的缓存键
 * @param {object} [opts] {signal} 供请求取消使用
 */
export async function get(path, mockKey, opts = {}) {
  if (isMock) return mockPayload(mockKey, path)
  let r
  try {
    r = await fetch(API + path, { cache: 'no-store', signal: opts.signal })
  } catch (e) {
    // **网络层失败**（断网 / 服务未起 / 请求被中断）→ 置离线，用最后一份有效数据兜底
    if (e && e.name === 'AbortError') throw e
    setOffline(true)
    return lastGood.has(mockKey) ? lastGood.get(mockKey) : null
  }
  if (!r.ok) {
    // **服务端可达但这笔业务不成立**（404 产物不存在 / 409 冲突 / 5xx 暂时故障）
    // → 不是离线！2026-11-14 修复：此前 404 被当成网络故障，会把整个工作台
    //   标成「后端不可达」并弹离线横幅（例如 N7 草稿尚未生成时的 404）。
    // 5xx 仍按离线兜底（服务端确实不可用）。
    if (r.status >= 500) setOffline(true)
    // **404 且响应体不是 JSON**（Django 的默认 404 页面是 HTML）→ 解析失败 → null。
    // 这会让调用方把「路由不存在（例如后端进程未重启，旧代码没这条路由）」
    // 误判成「后端不可达」——2026-11-26 实测踩到：dev server 用 `--noreload`
    // 启动时，新增路由不生效，页面报「候选列表读取失败（后端不可达）」，
    // 而真相是 404（路由未加载）。此处**保留状态码**，让调用方能说清真相。
    const d = await r.json().catch(() => null)
    if (d) lastGood.set(mockKey, d)
    if (!d && r.status === 404) {
      return {
        __error: true,
        status: 404,
        reason_code: 'route_not_found',
        reason_text: '后端无此路由（可能服务进程未重启，未加载新增路由）',
      }
    }
    return d
  }
  const d = await r.json()
  lastGood.set(mockKey, d)
  setOffline(false)
  return d
}

/**
 * POST。mock 模式返回固定桩；真实模式失败返回 null（调用方按「后端不可达」处理）。
 */
export async function post(path, body) {
  if (isMock) return mockPost(path, body)
  try {
    const r = await fetch(API + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
      signal: body && body.signal,
    })
    const d = await r.json().catch(() => ({}))
    if (r.status === 409 || d.blocked) return { blocked: true, ...d }
    if (!r.ok) {
      return {
        blocked: true,
        reason_code: d.reason_code || 'http_error',
        reason_text: d.detail || d.reason_text || 'HTTP ' + r.status,
      }
    }
    return d
  } catch (e) {
    if (e && e.name === 'AbortError') throw e
    return null
  }
}

/**
 * GET（带结果元信息）——用于「可能真实失败」的只读请求。
 *
 * 与 get() 的区别：get() 失败一律返回 null（用于可降级的看板数据）；
 * 本函数把**状态码与后端给出的原因**一并返回，供页内预览展示真实错误：
 *   - 404 → 报告不存在或已失效
 *   - 422 → 报告结构损坏
 *   - 网络异常 → 后端不可达（置离线标志）
 *
 * 非 2xx 说明**服务端可达**（只是这笔业务不成立），因此不置离线标志。
 */
export async function getWithMeta(path, opts = {}) {
  if (isMock) {
    const d = mockPayload(opts.mockKey, path)
    return d
      ? { ok: true, status: 200, data: d, reason: '', reasonCode: '' }
      : { ok: false, status: 404, data: null, reason: '报告不存在（mock）', reasonCode: 'report_missing' }
  }
  try {
    const r = await fetch(API + path, { cache: 'no-store', signal: opts.signal })
    if (r.ok) {
      const d = await r.json()
      lastGood.set(opts.mockKey || path, d)
      setOffline(false)
      return { ok: true, status: r.status, data: d, reason: '', reasonCode: '' }
    }
    // 服务端可达但这笔业务不成立 → 不是离线
    const body = await r.json().catch(() => ({}))
    setOffline(false)
    return {
      ok: false,
      status: r.status,
      data: body,
      reason: body.reason || '',
      reasonCode: body.reason_code || '',
    }
  } catch (e) {
    if (e && e.name === 'AbortError') throw e
    setOffline(true)
    return { ok: false, status: 0, data: null, reason: '后端不可达', reasonCode: 'offline' }
  }
}

// ---------------------------------------------------------------- mock 数据

import { MOCK_DATA } from './mockData'

function mockPayload(key, path) {
  // analyze-status / collect-status 等按 run 维度取；mock 统一给固定桩
  if (key === 'analyzeStatus') return MOCK_DATA.analyzeStatus
  if (key === 'collectStatus') return MOCK_DATA.collectStatus
  // N5 派生交付物：弹层全量与 CSV 行级预览各给一份同构固定桩
  if (typeof key === 'string' && key.startsWith('n5Derive:')) return MOCK_DATA.n5Derive
  if (typeof key === 'string' && key.startsWith('n5Rows:')) return MOCK_DATA.n5Rows
  return MOCK_DATA[key]
}

function mockPost(path, body) {
  if (path === '/runs/create') {
    return {
      id: 99,
      stage: body.stage,
      params: body.params,
      status: 'RUNNING',
      created_at: new Date().toISOString(),
    }
  }
  if (path === '/ledger/intent') {
    return { ok: true, id: 88, task_id: body.task_id, run_task_id: body.task_id }
  }
  if (path.endsWith('/start')) {
    return {
      started: true,
      semi_managed: true,
      preflight: [{ cmd: 'python scripts/lib/start_debug_browser.py --check' }],
      commands: [
        {
          cmd: 'uv run main.py --platform dy --lt qrcode --type search --keywords "AI短剧,AI漫剧,短剧制作" --crawler_max_notes_count 20 --get_comment yes --save_data_option jsonl',
          jitter_after_sec: 4,
        },
      ],
      node: { status: 'RUNNING', progress: {} },
    }
  }
  if (path.endsWith('/collect')) return { collected: true, registered: [{ id: 1 }] }
  if (path.endsWith('/analyze')) {
    return {
      started: true,
      batch: 'T1-W45-01',
      status: { running: true, phase: 'analyzing', batch: 'T1-W45-01' },
    }
  }
  return { ok: true }
}
