/**
 * 「发起关键词扫榜」第④步「本次采集产物明细」的展示层修复（2026-11-23，Run91/T1-20261123-持械入宋）。
 *
 * 锁住四条：
 *   ① collect 变体隐藏 6 个原始技术字段（aweme_type/create_time/creator_hash/
 *      last_modify_ts/cover_url/note_download_url），其余表头换准确中文名；
 *   ② 四个 URL 字段以图标呈现——链接跳转、封面点开查看、视频/音乐下载，
 *      且不显示原始 URL 文本；
 *   ③ desc 字段整体停用（抖音 title/desc 同源重复，采集器已停写）；title 全文进
 *      title 属性（悬停完整）；
 *   ④ **纯展示**：不触发「接受产物」、不发任何写请求、不改任务状态
 *      （组件本身只 import get，未 import post）；
 *   ⑤ 视频/音乐下载走同源只读代理 /api/runs/{id}/collect-media（补 Referer 绕开
 *      抖音 play URL 的 403 Forbid_code 020200），不直跳裸外链。
 *
 * 同时验证 raw 变体（RunList / NodeDetail / N5 三处调用）行为不变。
 */
import { describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

vi.mock('../src/api/client', () => ({
  isMock: false,
  get: vi.fn(async () => null),
  post: vi.fn(async () => ({ ok: true })),
  getWithMeta: vi.fn(async () => ({ ok: false, data: null })),
  onOfflineChange: vi.fn(),
}))

import ArtifactRowsPreview from '../src/components/ArtifactRowsPreview.vue'

const RAW_COLS = [
  'aweme_id', 'aweme_type', 'title', 'desc', 'create_time', 'creator_hash',
  'nickname', 'liked_count', 'collected_count', 'comment_count', 'share_count',
  'last_modify_ts', 'aweme_url', 'cover_url', 'video_download_url',
  'music_download_url', 'note_download_url', 'source_keyword',
]

const LONG_TITLE = '一天影视没干过的宝妈、职员、司机……搓出了全网爆火的短剧？ #持械入宋 #看见短剧新一面 #即梦短剧工作室 #草根团队频出AI爆款短剧 #即梦ai'
const LONG_DESC = '这是视频介绍字段的独立内容，用于验证 title 与 desc 不被混用：' + '很长的介绍文本'.repeat(20)

const sample = [{
  aweme_id: '7706935307534355739',
  aweme_type: '0',
  title: LONG_TITLE,
  desc: LONG_DESC,
  create_time: 1794457356,
  creator_hash: 'f23c118232bb08b9',
  nickname: '布***案',
  liked_count: '234551',
  collected_count: '17180',
  comment_count: '7307',
  share_count: '10360',
  last_modify_ts: 1795441223203,
  aweme_url: 'https://www.douyin.com/video/7706935307534355739',
  cover_url: 'https://p9-pc-sign.douyinpic.com/obj/cover.jpg',
  video_download_url: 'https://www.douyin.com/aweme/v1/play/?video_id=v0d',
  music_download_url: 'https://sf11-cdn-tos.douyinstatic.com/obj/ies-music/abc.mp3',
  note_download_url: '',
  source_keyword: '持械入宋',
}]

const preview = {
  total: 1, n_contents: 1, n_comments: 0,
  files: [{ kind: 'contents', filename: 'search_contents_2026-11-23.jsonl', path: 'x', lines: 1 }],
  columns: RAW_COLS,
  sample,
}

function mountPreview(variant) {
  return mount(ArtifactRowsPreview, {
    props: { preview, runId: 91, ...(variant ? { variant } : {}) },
    global: {
      stubs: {
        'el-table': { template: '<div class="stub-table"><slot /></div>' },
        'el-table-column': {
          props: ['label'],
          template: '<div class="stub-col" :data-label="label"><slot :row="rowObj" /></div>',
          data() { return { rowObj: sample[0] } },
        },
      },
    },
  })
}

describe('collect 预览变体（发起页采集明细）', () => {
  it('① 隐藏 6 个原始字段，其余表头换准确中文名', () => {
    const w = mountPreview('collect')
    const labels = w.findAll('.stub-col').map((c) => c.attributes('data-label'))
    expect(labels).toContain('作品ID')
    expect(labels).toContain('视频标题')
    expect(labels).not.toContain('视频介绍')
    expect(labels).toContain('作者昵称')
    expect(labels).toContain('点赞数')
    expect(labels).toContain('媒体 / 链接')
    for (const hidden of ['aweme_type', 'create_time', 'creator_hash',
      'last_modify_ts', 'note_download_url', 'desc']) {
      expect(labels).not.toContain(hidden)
    }
    // cover_url 不作为列出现（只用于封面图标）
    expect(labels).not.toContain('cover_url')
    // 中文皮肤下不出现任何原始英文表头
    for (const c of RAW_COLS) expect(labels).not.toContain(c)
  })

  it('② 四个 URL 字段以图标呈现：跳转/封面/下载，且无原始 URL 文本', () => {
    const w = mountPreview('collect')
    const icons = w.findAll('.arp-ico')
    expect(icons.length).toBe(4)
    const texts = icons.map((i) => i.text())
    expect(texts).toContain('🔗 视频链接')
    expect(texts).toContain('🖼️ 视频封面')
    expect(texts).toContain('⬇️ 视频下载')
    expect(texts).toContain('🎵 视频音乐')
    // 视频链接仍直跳原 URL；视频/音乐下载走同源只读代理（补 Referer 绕开 403）
    const hrefs = icons.map((i) => i.attributes('href'))
    expect(hrefs).toContain(sample[0].aweme_url)
    expect(hrefs).toContain('/api/runs/91/collect-media?aweme_id=7706935307534355739&kind=video')
    expect(hrefs).toContain('/api/runs/91/collect-media?aweme_id=7706935307534355739&kind=music')
    expect(hrefs).not.toContain(sample[0].video_download_url)  // 不直跳裸外链
    // 页面文本里不出现 URL 原文
    expect(w.text()).not.toContain('douyinpic.com')
    expect(w.text()).not.toContain('aweme/v1/play')
  })

  it('②b 点击封面图标弹出只读查看层', async () => {
    const w = mountPreview('collect')
    const cover = w.findAll('.arp-ico')[1]
    await cover.trigger('click')
    expect(w.find('[aria-label="视频封面查看"]').exists()).toBe(true)
    expect(w.find('[aria-label="视频封面查看"] img').attributes('src')).toBe(sample[0].cover_url)
  })

  it('③ desc 停用，仅保留视频标题；全文进 title 属性', () => {
    const w = mountPreview('collect')
    const full = w.findAll('.arp-full')
    expect(full.length).toBe(1)
    expect(full[0].text()).toBe(LONG_TITLE)
    // 悬停全文 === 单元格全文，未截断
    expect(full[0].attributes('title')).toBe(full[0].text())
    // 独立的视频介绍内容不出现在表格里（证明 desc 不再展示）
    expect(w.text()).not.toContain(LONG_DESC)
  })

  it('④ 纯展示：组件不 import post、不触发接受产物', async () => {
    const w = mountPreview('collect')
    await flushPromises()
    const client = await import('../src/api/client')
    expect(client.post).not.toHaveBeenCalled()
    expect(w.emitted()).toEqual({})
  })

  it('raw 变体（默认）保持原样：表头仍是后端原始字段名', () => {
    const w = mountPreview(undefined)
    const labels = w.findAll('.stub-col').map((c) => c.attributes('data-label'))
    expect(labels).toContain('aweme_type')
    expect(labels).toContain('cover_url')
    expect(labels).not.toContain('视频标题')
    expect(w.findAll('.arp-ico').length).toBe(0)
  })
})
