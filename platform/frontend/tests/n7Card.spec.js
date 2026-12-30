/**
 * N7「拉片表与生产 brief」接入平台后的前端行为（G-1~G-5）。
 *
 * 锁住五条：
 *   ① N6 已产出但未拉片时给出「开始拉片」按钮，发起 POST /runs/{id}/n7/start；
 *   ② 发起被拒（409）时显示**服务端原因**，不静默失败；
 *   ③ 草稿待人审时渲染逐帧表单（帧图 / 待核验 / sidecar 语义三列），
 *     「保存修订」按镜号 POST /runs/{id}/n7/draft；
 *   ④ 草稿待人审时给「提升为正式卡」，发起 POST /runs/{id}/n7/promote；
 *   ⑤ 已产出时给正式卡 + brief 下载链接与 brief 镜头数提示。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import N7Panel from '../src/components/N7Panel.vue'

const client = await import('../src/api/client')

const N7_READY = {
  available: false, batch: 'T1-X', aweme_id: '7694187934047636736',
  selected: { aweme_id: '7694187934047636736', title: '傲娇马尔芙' },
  n6_ready: true, status: '未生成',
  files: {}, draft_stats: { total: 0, dist: {}, must_check: 0 },
  brief_shots: null, readonly: true,
}

const N7_DRAFT = {
  ...N7_READY,
  status: '草稿待人审',
  // R53（2026-11-25）：「提升为正式卡」按钮的判据是**草稿就绪度**
  // （后端 draft_readiness），不再看节点状态/失败原因码。
  draft_ready: true, draft_missing_count: 0, draft_missing: [],
  files: {
    skeleton: { key: 'skeleton', label: '拉片骨架', exists: true, url: '/api/runs/43/n7/download?file=skeleton' },
    draft: { key: 'draft', label: '拉片草稿', exists: true, url: '/api/runs/43/n7/download?file=draft' },
    sidecar: { key: 'sidecar', label: '拉片证据', exists: true, url: '/api/runs/43/n7/download?file=sidecar' },
    card: { key: 'card', label: '拉片表·正式卡', exists: false, url: '' },
    brief: { key: 'brief', label: '生成输入契约', exists: false, url: '' },
  },
  draft_stats: { total: 2, dist: { 无: 1, 轻微: 0, 关键: 1, 失败: 0 }, must_check: 1 },
}

const N7_DONE = {
  ...N7_DRAFT,
  available: true,
  status: '已产出',
  files: {
    ...N7_DRAFT.files,
    card: { key: 'card', label: '拉片表·正式卡', exists: true, url: '/api/runs/43/n7/download?file=card' },
    brief: { key: 'brief', label: '生成输入契约', exists: true, url: '/api/runs/43/n7/download?file=brief' },
  },
  brief_shots: 8,
}

const FORM = {
  available: true, aweme_id: '7694187934047636736',
  columns: [],
  stats: { total: 2, dist: { 无: 1, 关键: 1 }, must_check: 1 },
  endpoint_model: 'MiniMax-M3.1-Flash-Preview', elapsed_s: 26.1,
  rows: [
    { index: 0, shot_id: 'S01', timecode: '00:00-00:02', duration_s: 2,
      frame_url: '/api/runs/43/n6/frame?index=0',
      画面: '金发女子持细杖指向男子', 景别: '中景', '内容/动作': '持杖指人',
      '台词/字幕': '', 情绪功能: '亲近', 叙事功能: '钩子', 生成提示词: '',
      待核验: '关键', 需人工确认: '端点把「细杖」说成「魔杖」', 证据来源: '端点',
      variable_slot: '人物身份', reuse_type: '可复用结构', original_risk: '低' },
    { index: 1, shot_id: 'S02', timecode: '00:02-00:05', duration_s: 3,
      frame_url: '/api/runs/43/n6/frame?index=1',
      画面: '走廊全景', 景别: '全景', '内容/动作': '行走',
      '台词/字幕': '', 情绪功能: '正式', 叙事功能: '剧情', 生成提示词: '',
      待核验: '无', 需人工确认: '', 证据来源: '端点',
      variable_slot: '场景', reuse_type: '可复用结构', original_risk: '低' },
  ],
}

function mountPanel(statusPayload, formPayload = null) {
  client.get.mockImplementation(async (path) => {
    if (path.includes('/n7/exec-status')) return { running: false, phase: 'idle' }
    if (path.includes('/n7/draft')) return formPayload
    if (path.includes('/n7/status')) return statusPayload
    return null
  })
  return mount(N7Panel, {
    props: { runId: 43 },
    global: { directives: { loading: {} } },
  })
}

describe('N7 拉片接入平台（前端）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('① N6 已产出未拉片时给出「开始拉片」按钮并发起 POST /n7/start', async () => {
    client.post.mockResolvedValue({ started: true, aweme_id: '7694187934047636736' })
    const wrapper = mountPanel(N7_READY)
    await flushPromises()

    const btn = wrapper.find('[data-n7-start="43"]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toContain('开始拉片')
    await btn.trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/n7/start', {})
  })

  it('② 发起被拒时显示服务端原因，不静默失败', async () => {
    client.post.mockResolvedValue({ blocked: true, reason_code: 'no_manifest',
                                    reason_text: 'N6 深挖产物未产出' })
    const wrapper = mountPanel(N7_READY)
    await flushPromises()

    await wrapper.find('[data-n7-start="43"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('N6 深挖产物未产出')
  })

  it('③ 草稿待人审：渲染逐帧表单 + 「保存修订」按镜号 POST /n7/draft', async () => {
    client.post.mockResolvedValue({ saved: true, updated: 1,
                                    stats: { total: 2, dist: {}, must_check: 0 } })
    const wrapper = mountPanel(N7_DRAFT, FORM)
    await flushPromises()

    // 表单渲染：帧图 / 待核验 / 语义三列 / 必查分布
    expect(wrapper.findAll('.nf-shot').length).toBe(2)
    expect(wrapper.text()).toContain('必查（关键+失败）')
    const img = wrapper.find('.nf-left img')
    expect(img.attributes('src')).toBe('/api/runs/43/n6/frame?index=0')

    // 人工修订 S01：待核验改「无」
    const tierSelect = wrapper.findAll('.nf-tier select')[0]
    await tierSelect.setValue('无')
    const saveBtn = wrapper.find('[data-n7-save]')
    await saveBtn.trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/n7/draft', {
      rows: expect.arrayContaining([
        expect.objectContaining({ shot_id: 'S01', 待核验: '无', variable_slot: '人物身份' }),
      ]),
    })
    expect(wrapper.text()).toContain('已保存 1 镜修订')
  })

  it('④ 草稿待人审时给「提升为正式卡」并发起 POST /n7/promote', async () => {
    client.post.mockResolvedValue({ started: true, aweme_id: '7694187934047636736' })
    const wrapper = mountPanel(N7_DRAFT, FORM)
    await flushPromises()

    const btn = wrapper.find('[data-n7-promote="43"]')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    await flushPromises()

    expect(client.post).toHaveBeenCalledWith('/runs/43/n7/promote', {})
  })

  it('⑤ 已产出：给正式卡 + brief 下载链接与 brief 镜头数提示', async () => {
    const wrapper = mountPanel(N7_DONE)
    await flushPromises()

    const links = wrapper.findAll('.n7-files a')
    const hrefs = links.map((a) => a.attributes('href'))
    expect(hrefs).toContain('/api/runs/43/n7/download?file=card')
    expect(hrefs).toContain('/api/runs/43/n7/download?file=brief')
    expect(wrapper.text()).toContain('brief 已含 8 个镜头')
    // 已产出不再给「开始拉片」
    expect(wrapper.find('[data-n7-start="43"]').exists()).toBe(false)
  })
})
