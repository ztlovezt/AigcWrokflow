/**
 * R52（2026-11-24）· N7 拉片失败恢复 + 发起页续跑状态明示。
 *
 * 背景（Run #91 · T1-20261123-持械入宋）：
 *   promote 失败（节点 FAILED，11 个语义格为空），但 draft CSV 仍在磁盘 →
 *   磁盘口径 status 仍是「草稿待人审」。前端因此：
 *     ① canStart 被 status!=='草稿待人审' 排除 → 「开始拉片」不显示；
 *     ② canPromote 只看磁盘 status → 仍显示「提升为正式卡」（必然再次失败）；
 *     ③ 没有任何「重跑 draft」出口 → 用户无路可走。
 *   发起页 resume 到 N7 步后，`newRunVisible=true` 只渲染「新建任务」按钮，
 *   没有任何「续跑 Run #91」标识 → 用户以为弹层显示的是新建任务。
 *
 * 锁住的不变量：
 *   ① 节点 FAILED 时显示真实原因（来自 node_reason_code/text）；
 *   ② 节点 FAILED 时给「重跑 draft」按钮，且复用 /n7/start 覆盖语义；
 *   ③ 节点 FAILED 时不再给「提升为正式卡」（避免重复撞同一道闸门）；
 *   ④ 节点正常 AWAIT_HUMAN 时行为不变（仍可保存 + 提升，无重跑按钮）；
 *   ⑤ 发起页恢复态明示「续跑 Run #id」，N7 失败时额外标注失败。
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

import N7Panel from '../src/components/N7Panel.vue'
const client = await import('../src/api/client')

const FILES = {
  skeleton: { exists: true, url: '/f/skeleton', label: '骨架', desc: '' },
  draft: { exists: true, url: '/f/draft', label: '草稿', desc: '' },
  sidecar: { exists: true, url: '/f/sidecar', label: '证据', desc: '' },
  card: { exists: false, url: '', label: '正式卡', desc: '' },
  brief: { exists: false, url: '', label: 'brief', desc: '' },
}

/** Run #91 真实形态：磁盘=草稿待人审，节点=FAILED（promote 失败） */
const N7_FAILED = {
  available: false, batch: 'T1-20261123-持械入宋', aweme_id: '7696912553154235682',
  selected: { aweme_id: '7696912553154235682', title: '持械入宋' },
  n6_ready: true, status: '草稿待人审',
  node_status: 'FAILED', node_reason_code: 'promote_failed',
  node_reason_text: '提升正式卡失败（退出码 2）：有 11 个语义格为空',
  draft_ready: false, draft_missing_count: 2,
  draft_missing: [
    { shot_id: 'S04', column: 'variable_slot', source: 'sidecar' },
    { shot_id: 'S07', column: 'reuse_type', source: 'sidecar' },
  ],
  files: FILES,
  draft_stats: { total: 9, dist: { 无: 0, 轻微: 0, 关键: 3, 失败: 6 }, must_check: 9 },
  brief_shots: null, readonly: true,
}

/** R53：草稿已补齐 → 后端报「可提交正式卡」，节点仍是 FAILED（历史失败留痕） */
const N7_READY = {
  ...N7_FAILED,
  status: '可提交正式卡',
  node_reason_code: 'draft_failed',
  draft_ready: true, draft_missing_count: 0, draft_missing: [],
  draft_stats: { total: 9, dist: { 无: 8, 轻微: 1, 关键: 0, 失败: 0 }, must_check: 0 },
}

/** 正常草稿态：节点 AWAIT_HUMAN（人审中，未失败） */
const N7_DRAFT_OK = {
  ...N7_FAILED,
  status: '草稿待人审',
  node_status: 'AWAIT_HUMAN', node_reason_code: '', node_reason_text: '',
  draft_ready: true, draft_missing_count: 0, draft_missing: [],
  draft_stats: { total: 2, dist: { 无: 1, 轻微: 0, 关键: 1, 失败: 0 }, must_check: 1 },
}

describe('R52 N7 拉片失败恢复', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n7/status')) return N7_FAILED
      if (path.includes('/n7/draft')) return { available: false, rows: [] }
      if (path.includes('/n7/exec-status')) return { running: false, phase: 'failed' }
      return null
    })
  })

  it('① 节点 FAILED 时显示真实失败原因（含 11 格为空的具体信息）', async () => {
    const w = mount(N7Panel, { props: { runId: 91 } })
    await flushPromises()
    const box = w.find('[data-n7-failure="91"]')
    expect(box.exists()).toBe(true)
    expect(box.text()).toContain('promote_failed')
    expect(box.text()).toContain('11 个语义格为空')
  })

  it('② 节点 FAILED 时给「重跑 draft」按钮，点击复用 /n7/start', async () => {
    client.post.mockResolvedValue({ started: true })
    const w = mount(N7Panel, { props: { runId: 91 } })
    await flushPromises()
    const btn = w.find('[data-n7-rerun-draft="91"]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toContain('重跑 draft')
    await btn.trigger('click')
    expect(client.post).toHaveBeenCalledWith('/runs/91/n7/start', {})
  })

  it('③ 语义格未补齐：按钮仍可见但禁用，并列出缺哪几格', async () => {
    // R53（2026-11-25）：按钮**始终可见**（草稿在就算），不就绪则禁用并说明原因。
    // 此前按 status/节点状态隐藏 → 用户看不到「提升为正式卡」这个出口。
    const w = mount(N7Panel, { props: { runId: 91 } })
    await flushPromises()
    const btn = w.find('[data-n7-promote="91"]')
    expect(btn.exists()).toBe(true)
    expect(btn.attributes('disabled')).toBeDefined()
    // 提示要说清缺哪几格
    const box = w.find('[data-n7-failure="91"]')
    expect(box.text()).toContain('S04')
    expect(box.text()).toContain('S07')
  })

  it('③b 草稿已补齐（就绪）：按钮可用 + 状态翻成「可提交正式卡」', async () => {
    // R53 核心：判据是**草稿就绪度**，不是历史失败原因码。
    // Run #91 实测：节点 reason_code 永远停在 draft_failed（promote 的失败
    // 因节点已 FAILED 被静默吞掉），但用户补齐后草稿实际已可提升。
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n7/status')) return N7_READY
      if (path.includes('/n7/draft')) return { available: false, rows: [] }
      if (path.includes('/n7/exec-status')) return { running: false, phase: 'failed' }
      return null
    })
    const w = mount(N7Panel, { props: { runId: 91 } })
    await flushPromises()
    const btn = w.find('[data-n7-promote="91"]')
    expect(btn.exists()).toBe(true)
    expect(btn.attributes('disabled')).toBeUndefined()
    // 状态徽标不再显示失败态
    expect(w.find('.n7-state').text()).toContain('可提交正式卡')
    expect(w.find('.n7-state').text()).not.toContain('拉片失败')
  })

  it('④ 正常 AWAIT_HUMAN 草稿：可提升、无重跑按钮、无失败块', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n7/status')) return N7_DRAFT_OK
      if (path.includes('/n7/draft')) return { available: false, rows: [] }
      if (path.includes('/n7/exec-status')) return { running: false, phase: 'await_human' }
      return null
    })
    const w = mount(N7Panel, { props: { runId: 43 } })
    await flushPromises()
    expect(w.find('[data-n7-promote="43"]').exists()).toBe(true)
    expect(w.find('[data-n7-rerun-draft="43"]').exists()).toBe(false)
    expect(w.find('[data-n7-failure="43"]').exists()).toBe(false)
  })
})
