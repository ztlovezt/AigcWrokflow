/**
 * R50 · N6 深挖产物展示（Run #91 实证修复）。
 *
 * 问题（用户反馈）：
 *   ① 「查看深挖产物」表单的抽帧时间轴标题写死 aweme_id
 *      （「N6 抽帧时间轴 · 7696912553154235682」）——用户要看作品名称，编号只作兜底；
 *   ② 入选依据（basis）是「；」分隔的长句，被塞在灰色小字里不显眼——
 *      拆成徽标段 + 高亮卡片，让「为什么选这条」一眼可见。
 *
 * 本文件锁住：
 *   ① 抽帧时间轴标题优先作品名称（长标题截断），无标题才回落编号；
 *   ② 入选依据渲染为高亮卡 + 分段徽标（不再是一行灰色小字）；
 *   ③ 深挖素材区主标题也是作品名称，编号降为次要位。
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

import N6Panel from '../src/components/N6Panel.vue'
const client = await import('../src/api/client')

const WORK_TITLE = '《持械入宋：第一季》100集完整版 #AI漫剧#漫剧#漫剧推荐#《耘荒记》70集完整版#耘荒记'

const N6_DONE = {
  available: true, batch: 'T1-20261123-持械入宋',
  aweme_id: '7696912553154235682',
  selected: {
    aweme_id: '7696912553154235682',
    title: WORK_TITLE,
    basis: '分组 Top 作品；点赞 39,451 ≥ 爆款线 18,211；收藏/赞 71.9% ≥ 15%（工具价值型）；评论/赞 4.2% ≥ 3%（高互动争议型）',
  },
  status: '已产出', candidates_available: true,
  frames: [{ sec: 0, path: 'p0', bytes: 10, exists: true, url: '/f0' }],
  frame_count: 1, frame_times: [0], duration_sec: 3218.97, size_mb: 418.31,
  metrics: {}, video: { path: 'v', exists: true, size_bytes: 1, url: '/v' },
  manifest_url: '/m', items: [], other_batch_artifacts: [], readonly: true,
}

describe('R50 · N6 标题用作品名 + 入选依据高亮', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n6/status')) return N6_DONE
      if (path.includes('/n6/exec-status')) return { running: false, phase: 'done' }
      return null
    })
  })

  it('① 抽帧时间轴标题优先作品名称（编号只作兜底）', async () => {
    const w = mount(N6Panel, { props: { runId: 91 } })
    await flushPromises()
    // 图标题用截断后的作品名（图内已有「N6 单条深挖」标签，不再重复前缀）
    const title = w.vm.graphicTitle
    expect(title).toContain('持械入宋')
    expect(title).not.toContain('7696912553154235682')
    // 画布 750px / 34px 主标题最多约 20 个全角字符 → 截断到 16+…
    expect(title.length).toBeLessThan(20)
  })

  it('①b 无标题时回落 aweme_id（编号兜底仍可用）', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/n6/status')) {
        return { ...N6_DONE, selected: { aweme_id: 'w-no-title' }, aweme_id: 'w-no-title' }
      }
      if (path.includes('/n6/exec-status')) return { running: false, phase: 'done' }
      return null
    })
    const w = mount(N6Panel, { props: { runId: 91 } })
    await flushPromises()
    expect(w.vm.graphicTitle).toContain('w-no-title')
  })

  it('② 入选依据渲染为高亮卡 + 分段徽标（不再是一行灰色小字）', async () => {
    const w = mount(N6Panel, { props: { runId: 91 } })
    await flushPromises()
    const card = w.find('.n6-basis')
    expect(card.exists()).toBe(true)
    expect(card.find('.nb-label').text()).toBe('入选依据')
    const chips = card.findAll('.nb-chip')
    expect(chips.length).toBe(4)                       // 「；」分隔的四段
    expect(chips[0].text()).toBe('分组 Top 作品')
    expect(chips[1].text()).toContain('39,451')
    expect(chips[2].text()).toContain('工具价值型')
    expect(chips[3].text()).toContain('高互动争议型')
  })

  it('③ 深挖素材区主标题是作品名称，编号降为次要位', async () => {
    const w = mount(N6Panel, { props: { runId: 91 } })
    await flushPromises()
    const picked = w.find('.n6-picked')
    expect(picked.find('.np-title').text()).toBe(WORK_TITLE)
    expect(picked.find('.np-id').text()).toContain('7696912553154235682')
  })
})
