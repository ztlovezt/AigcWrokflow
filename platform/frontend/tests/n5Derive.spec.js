/**
 * N5 派生交付物前端整合单测（R26）。
 *
 * 锁住三条不变量：
 *   ① 弹层只读：只发起 GET /runs/{id}/n5/derive，不发任何写请求；
 *   ② 数值/交付物标签全部渲染后端给的值（前端不重算、不另造中文名）；
 *   ③ 无交付物时给可读原因且不给死链。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

vi.mock('../src/api/client', () => {
  const state = { payload: null }
  return {
    isMock: false,
    get: vi.fn(async () => state.payload),
    post: vi.fn(async () => ({ ok: true })),
    onOfflineChange: () => {},
    __state: state,
  }
})

import N5DeriveDialog from '../src/components/N5DeriveDialog.vue'
import ArtifactRowsPreview from '../src/components/ArtifactRowsPreview.vue'
import { CANDIDATE_COLS, CANDIDATE_PLAIN_COLS, CANDIDATE_LINK_COLS } from '../src/constants/n5Columns'
import { MOCK_DATA } from '../src/api/mockData.js'

const client = await import('../src/api/client')

const STUBS = {
  'el-table': true,
  'el-table-column': true,
  'el-pagination': true,
}

function openDialog(payload) {
  client.__state.payload = payload
  return mount(N5DeriveDialog, {
    props: { visible: true, runId: 43 },
    global: { stubs: STUBS, directives: { loading: {} } },
  })
}

describe('N5DeriveDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    client.__state.payload = null
  })

  it('只发只读 GET（N5 详情 + N6 状态回显），渲染集合级指标与三份交付物', async () => {
    const wrapper = openDialog(MOCK_DATA.n5Derive)
    await flushPromises()

    // 两个 GET：N5 交付物 + N6 状态（回显已选片）；**不发任何写请求**
    expect(client.get).toHaveBeenCalledTimes(2)
    expect(client.get).toHaveBeenCalledWith('/runs/43/n5/derive', 'n5Derive:43')
    expect(client.get).toHaveBeenCalledWith('/runs/43/n6/status', 'n6Status:43')
    expect(client.post).not.toHaveBeenCalled()

    const text = wrapper.text()
    expect(text).toContain('派生指标与候选清单（N5）')
    expect(text).toContain('集合级指标')
    expect(text).toContain('样本数')
    expect(text).toContain('3,972')          // 后端给 3972，仅格式化不重算
    expect(text).toContain('候选清单（22 条）')
    expect(text).toContain('待深挖·报告点名')
    expect(text).toContain('派生指标表')
    expect(text).toContain('候选清单')
    expect(text).toContain('派生汇总口径')
    expect(wrapper.findAll('.n5-file')).toHaveLength(3)
    const links = wrapper.findAll('.n5-file a')
    expect(links).toHaveLength(3)
    expect(links[0].attributes('href')).toContain('/n5/derive-download?file=derived')
  })

  it('无交付物时给原因，不渲染下载链接', async () => {
    const wrapper = openDialog({
      available: false, batch: 'T1-X', reason_code: 'n5_missing',
      reason_text: '未找到完整的 N5 派生交付物', readonly: true,
      files: [], summary: {}, metrics: {}, candidate_stats: {}, candidates: [],
    })
    await flushPromises()

    expect(wrapper.text()).toContain('未找到完整的 N5 派生交付物')
    expect(wrapper.findAll('.n5-file a')).toHaveLength(0)
  })

  it('后端不可达时给失败态，不伪装成空交付物', async () => {
    const wrapper = openDialog(null)
    await flushPromises()
    expect(wrapper.text()).toContain('取不到 N5 交付物（后端不可达）')
  })

  it('候选表列定义含「作品链接」列（aweme_url，标记为 link）', () => {
    // 列定义是契约：独立在 src/constants/n5Columns.js，才能被单测直接引用
    const linkCol = CANDIDATE_COLS.find((c) => c.prop === 'aweme_url')
    expect(linkCol).toBeTruthy()
    expect(linkCol.label).toBe('作品链接')
    expect(linkCol.link).toBe(true)
    // 链接列单独分组（需 row 作用域渲染），普通列不含它
    expect(CANDIDATE_LINK_COLS.map((c) => c.prop)).toEqual(['aweme_url'])
    expect(CANDIDATE_PLAIN_COLS.some((c) => c.prop === 'aweme_url')).toBe(false)
    // 其余 7 列保持不变（状态标记 / 入选依据 / ID / 标题 / 点赞 / 倍数 / 分组）
    expect(CANDIDATE_PLAIN_COLS.map((c) => c.prop)).toEqual([
      '状态标记', '入选依据', 'aweme_id', 'title', 'like_count', 'hit_multiple', '分组',
    ])
  })

  it('候选行自带 aweme_url，且与 aweme_id 尾号一致（前端不拼路径）', () => {
    for (const c of MOCK_DATA.n5Derive.candidates) {
      expect(c.aweme_url).toBeTruthy()
      expect(c.aweme_url.startsWith('https://www.douyin.com/video/')).toBe(true)
      expect(c.aweme_url.endsWith(c.aweme_id)).toBe(true)
    }
  })

  it('行级预览去掉重复的 /api 前缀（后端返回的是绝对路径）', async () => {
    client.__state.payload = MOCK_DATA.n5Rows
    const wrapper = mount(ArtifactRowsPreview, {
      props: { rowsUrl: '/api/runs/43/n5/derive-rows?file=candidates' },
      global: { stubs: STUBS, directives: { loading: {} } },
    })
    await flushPromises()
    expect(client.get).toHaveBeenCalledWith(
      '/runs/43/n5/derive-rows?file=candidates&offset=0&limit=20',
      expect.stringContaining('n5Rows:'),
    )
    expect(wrapper.text()).toContain('共 3 行')
  })
})
