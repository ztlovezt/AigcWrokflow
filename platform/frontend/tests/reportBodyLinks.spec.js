/**
 * 作品原帖入口的渲染回归（2026-11-13）。
 *
 * 背景：
 *   「每组表现最好的作品」表原先有两列——「原帖」（`aweme_url`，作品详情页）与
 *   「内容」（`video_download_url`，抖音带签名的视频直链）。经核查两者**功能实质重合**
 *   （内容直链指向的就是同一条作品的视频），且内容直链是抖音 CDN 的**一次性签名链接**
 *   （Referer 防盗链 + 时效），稳定性远不如详情页 —— 故按决定**只保留「原帖」一列**。
 *
 *   （历史缺陷留档：内容直链从平台页面点击必带 `Referer: http://127.0.0.1:8000/...`，
 *    抖音 CDN 只放行 douyin.com 域的 Referer → 回 **403 Forbidden** 空白页。
 *    对照实验：同一 URL 不带 Referer → 200 video/mp4；带平台 Referer → 403；
 *    带 www.douyin.com Referer → 200。去掉「内容」列即从根上规避了该问题。）
 *
 * 测 WorkLinkCell 而不是 ReportBody：Element Plus 的 `el-table-column`
 * 作用域插槽在 jsdom 下拿不到 `row`（`Cannot destructure property 'row'`），
 * 链接渲染逻辑必须抽到独立组件才可单测。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import WorkLinkCell from '../src/components/WorkLinkCell.vue'

const POST_URL = 'https://www.douyin.com/video/7694187934047636736'

function cell(row) {
  return mount(WorkLinkCell, { props: { row } })
}

describe('WorkLinkCell（作品原帖入口）', () => {
  it('渲染「打开原帖」并指向作品详情页', () => {
    const w = cell({ aweme_url: POST_URL, aweme_id: '7694187934047636736' })
    const a = w.find('a')
    expect(a.exists()).toBe(true)
    expect(a.text()).toBe('打开原帖')
    expect(a.attributes('href')).toBe(POST_URL)
    expect(a.attributes('target')).toBe('_blank')
    expect(a.attributes('rel')).toContain('noopener')
  })

  it('只渲染一个入口（不再有「打开内容」—— 两列功能重合已合并）', () => {
    const w = cell({ aweme_url: POST_URL, video_download_url: 'https://www.douyin.com/aweme/v1/play/?x=1' })
    expect(w.findAll('a').length).toBe(1)
    expect(w.text()).not.toContain('打开内容')
    expect(w.text()).not.toContain('/aweme/v1/play/')
  })

  it('原帖链接不带 referrerpolicy（不经 CDN，不受防盗链影响）', () => {
    const w = cell({ aweme_url: POST_URL })
    expect(w.find('a').attributes('referrerpolicy')).toBeUndefined()
  })

  it('缺 aweme_url → 显示「—」而不是坏链接（数据缺失降级）', () => {
    const w = cell({ aweme_url: '', aweme_id: 'x' })
    expect(w.find('a').exists()).toBe(false)
    expect(w.text()).toContain('—')
  })

  it('空数据容错：不抛错，渲染占位', () => {
    const w = cell({})
    expect(w.findAll('a').length).toBe(0)
    expect(w.text()).toContain('—')
  })

  it('标题超长不影响 href', () => {
    const w = cell({ aweme_url: POST_URL, title: '长标题'.repeat(40) })
    expect(w.find('a').attributes('href')).toBe(POST_URL)
  })

  it('href 形如 douyin.com 作品详情页', () => {
    const w = cell({ aweme_url: POST_URL })
    expect(w.find('a').attributes('href')).toMatch(
      /^https:\/\/www\.douyin\.com\/video\/\d+$/,
    )
  })

  describe('各分组条目类型覆盖', () => {
    /** 三种分组形态 × 各自 Top 作品的条目类型 */
    const CASES = [
      { group: '核心AI短剧与连续叙事', n: 3, kind: '多条目组' },
      { group: '剪辑与观点解说', n: 2, kind: '少条目组' },
      { group: '节庆与旅行衍生', n: 1, kind: '单条目组' },
    ]
    for (const c of CASES) {
      it(`${c.group}（${c.kind}，${c.n} 条）每条都有可用的原帖链接`, () => {
        for (let i = 0; i < c.n; i++) {
          const w = cell({
            aweme_url: `https://www.douyin.com/video/76941879340476367${i}0`,
          })
          const a = w.find('a')
          expect(a.attributes('href')).toMatch(/douyin\.com\/video\//)
          expect(a.text()).toBe('打开原帖')
        }
      })
    }
  })
})
