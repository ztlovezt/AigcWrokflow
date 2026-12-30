/**
 * 阶段 F：导读图 v2 的四类新图元（质量徽章 / 分组色卡 / 构成比 / 四段发现）。
 *
 * 校验点：
 *   - 四类图元均能生成且无 ID 重复；
 *   - 缺数据时返回空 SVG + 明确 warning（降级渲染，不伪造）；
 *   - 数值只取后端字段，前端不重算；
 *   - SMIL 动画参数合规（repeatCount=indefinite / dur / keyTimes 首尾为 0 与 1）。
 */
import { describe, it, expect } from 'vitest'
import {
  buildQualityBadgeGraphic,
  buildGroupCardGraphic,
  buildRatioGraphic,
  buildFindingGraphic,
  collectSvgIds,
  svgIdPrefix,
} from '../src/utils/smilGraphic.js'

const detail = {
  batch: 'T1-测试批次',
  stats: { n_contents: 167, n_comments: 1319, like_median: 10575, hit_line: 31725, hit_count: 70, comment_coverage: 121 },
  audit: {
    dedup: { contents: [248, 167, 81], comments: [1864, 1319, 545], multi_snapshot_contents: 61 },
    coverage: { contents_total: 167, with_comment_sample: 121, without_comment_sample: 46, orphan_comments: 0 },
    comment_types: { text: 1102, picture: 177, emoji: 23, empty: 2, spam_suspect: 15 },
    sampling_limits: ['搜索结果不是全平台随机样本', '评论为每作品固定数量的热门顶层样本'],
    keywords: [{ keyword: '马尔芙', rows: 80 }],
  },
  // v2.0：分组带 Top3 作品与原帖链接（分组色卡要完整展示全部分组 + Top3）
  report: {
    report_title: '性转女主这条线跑出来了：爆款很猛，但观众在玩梗不是在提需求',
    report_highlights: ['头部十条拿走四成赞', '212 条评论只有 11 条在提具体需求'],
    report_value: '能用来判断这条线值不值得继续投；不能用来判断全平台市场规模。',
    report_scale: '23 条作品 · 212 条评论',
  },
  summary: [
    {
      conclusion: '《傲娇马尔福大小姐想让我告白？》以 397,438 赞领跑，是典型水平的 100 倍。',
      action: '先拆这条爆款的开头和转折。',
      works: ['a1', 'a2'],
    },
  ],
  groups: [
    {
      id: 'g1', name: '马尔芙AI短剧', nature: 'target', count: 66, members: ['a1'], form: 'AI短剧',
      top_works: [
        { aweme_id: 'a1', title: '傲娇马尔福大小姐想让我告白？', like: 397438, collect: 57817, comment: 21702, aweme_url: 'https://www.douyin.com/video/a1' },
        { aweme_id: 'a4', title: '马尔芙小姐PART4预告', like: 220627, collect: 12000, comment: 8785, aweme_url: 'https://www.douyin.com/video/a4' },
      ],
    },
    { id: 'g2', name: '原创AI漫剧', nature: 'control', count: 28, members: ['a2'], form: 'AI漫剧' },
    { id: 'g3', name: '噪声组', nature: 'noise', count: 73, members: ['a3'], form: '工具/测试' },
  ],
  compare: {
    groups: [
      {
        id: 'g1', name: '马尔芙AI短剧', nature: 'target', count: 66,
        like: { p25: 2885.25, p50: 89999, p75: 268063.5, max: 2241962 },
        top10_like_share: 0.5015,
        ratios: {
          collect_over_like: { median: 0.158, zero_like_excluded: 0, n: 66 },
          comment_over_like: { median: 0.02, zero_like_excluded: 0, n: 66 },
          share_over_like: { median: 0.107, zero_like_excluded: 0, n: 66 },
        },
        comment_coverage: { with_sample: 55, total_comments: 716 },
      },
    ],
    table: { columns: ['指标', '马尔芙AI短剧'], rows: [{ 指标: '作品数', 马尔芙AI短剧: 66 }] },
    notes: ['互动构成比 = 收藏/评论/分享 ÷ 点赞'],
  },
  // v2.0：发现改为**直白结构**（一句判断 + 点名的作品 + 一句该做什么）
  findings: [
    {
      title: '性转女主占据头部',
      insight: '《傲娇马尔福大小姐想让我告白？》397,438 赞，是第二名的 1.7 倍。',
      lens: '作品表现',
      plain_action: '拆它的开头与转折。',
      works: [{ aweme_id: 'a1', title: '傲娇马尔福大小姐想让我告白？', note: '397,438 赞' }],
    },
  ],
  actions: [
    { basis: 'like_median', step: '复核各组中位水平', purpose: '排除单组拉偏', risk: '样本量小', status: 'verified' },
  ],
  validation: {
    verified: 1, unverified: 0, error: 0,
    checks_v2: [
      { name: '自检1 去重口径一致', problems: [], passed: true },
      { name: '自检2 跨组不重复计数', problems: [], passed: true },
    ],
  },
}

/** 通用断言：SMIL 动画参数合规 + ID 不重复。 */
function assertSvgOk(svg, label) {
  expect(svg, `${label} 应产出 SVG`).toBeTruthy()
  const { ids, duplicates } = collectSvgIds(svg)
  expect(duplicates, `${label} 不应有重复 ID`).toEqual([])
  expect(ids.length, `${label} 应有唯一 ID 前缀`).toBeGreaterThan(0)
  // 每个 animate 都要 repeatCount="indefinite" 且 dur 以秒为单位
  const animates = svg.match(/<animate[^>]*>/g) || []
  for (const a of animates) {
    expect(a, `${label} 的 animate 须 repeatCount="indefinite"`).toContain('repeatCount="indefinite"')
    expect(a, `${label} 的 animate 须有秒制 dur`).toMatch(/dur="[\d.]+s"/)
  }
  // values + keyTimes 同时存在时，keyTimes 首尾必须是 0 与 1
  const keyTimes = svg.match(/keyTimes="([^"]+)"/g) || []
  for (const kt of keyTimes) {
    const vals = kt.match(/keyTimes="([^"]+)"/)[1].split(';')
    expect(vals[0].trim(), `${label} keyTimes 首项须为 0`).toBe('0')
    expect(vals[vals.length - 1].trim(), `${label} keyTimes 末项须为 1`).toBe('1')
  }
  expect(svg, `${label} 须设置 preserveAspectRatio`).toContain('preserveAspectRatio="xMidYMid meet"')
  expect(svg, `${label} 须有 role="img"`).toContain('role="img"')
  expect(svg, `${label} 须有 aria-label`).toContain('aria-label=')
}

describe('图元① 质量徽章（v2.0 已整章移除）', () => {
  it('不再产出 SVG（方案 v2.0 调整项 3）', () => {
    const r = buildQualityBadgeGraphic(detail)
    expect(r.svg).toBe('')
    expect(r.warnings.length).toBeGreaterThan(0)
    expect(r.warnings.some((w) => w.includes('下线'))).toBe(true)
  })
})

describe('图元② 分组色卡', () => {
  it('按性质着色并显示作品数', () => {
    const r = buildGroupCardGraphic(detail)
    assertSvgOk(r.svg, '分组色卡')
    expect(r.svg).toContain('马尔芙AI短剧')
    // v2.0 调整项 4：**完整展示全部分组**（不再只画前 5 组）
    expect(r.svg).toContain('原创AI漫剧')
    expect(r.svg).toContain('噪声组')
    expect(r.warnings.some((w) => w.includes('仅展示前'))).toBe(false)
    // 每组 Top3 作品
    expect(r.svg).toContain('傲娇马尔福大小姐想让我告白')
    expect(r.svg).toContain('397,438')
    // SVG 内不放外链（validate_svg 禁止），链接在 HTML 层
    expect(r.svg).not.toContain('https://')
    expect(r.svg).toContain('原创AI漫剧')
    expect(r.svg).toContain('噪声组')
    expect(r.svg).toContain('73')
  })

  it('无分组时降级', () => {
    const r = buildGroupCardGraphic({ batch: 'b' })
    expect(r.svg).toBe('')
    expect(r.warnings.length).toBeGreaterThan(0)
  })

  it('零成员组不展示', () => {
    const r = buildGroupCardGraphic({
      batch: 'b',
      groups: [{ id: 'g1', name: '空组', nature: 'target', count: 0, members: [] }],
    })
    expect(r.svg).toBe('')
    expect(r.warnings.length).toBeGreaterThan(0)
  })
})

describe('图元③ 互动构成比', () => {
  it('展示藏/评/享三条构成比', () => {
    const r = buildRatioGraphic(detail)
    assertSvgOk(r.svg, '构成比图')
    expect(r.svg).toContain('藏/赞')
    expect(r.svg).toContain('评/赞')
    expect(r.svg).toContain('享/赞')
    expect(r.svg).toContain('15.8%')
    expect(r.svg).toContain('2.0%')
    expect(r.svg).toContain('10.7%')
    // 命名纪律：不得把构成比**称作**播放互动率（但必须出现「不产出播放互动率」的免责说明）
    expect(r.svg).toContain('不产出播放互动率')
    expect(r.svg).not.toMatch(/播放互动率\s*[:：=]/)
  })

  it('无 compare 时降级', () => {
    const r = buildRatioGraphic({ batch: 'b' })
    expect(r.svg).toBe('')
    expect(r.warnings.length).toBeGreaterThan(0)
  })
})

describe('图元④ 直白发现卡（v2.0：取消四段结构）', () => {
  it('一句直白判断 + 点名作品 + 该做什么；不再有结论/证据/解释/边界四段', () => {
    const r = buildFindingGraphic(detail)
    assertSvgOk(r.svg, '直白发现卡')
    expect(r.svg).toContain('核心发现：从作品表现与互动反馈看')
    expect(r.svg).toContain('性转女主占据头部')
    expect(r.svg).toContain('397,438')
    expect(r.svg).toContain('支撑作品')
    expect(r.svg).toContain('所以你该')
    expect(r.svg).not.toContain('结论')
    expect(r.svg).not.toContain('解释')
    expect(r.svg).not.toContain('边界')
  })

  it('无 findings 时降级', () => {
    const r = buildFindingGraphic({ batch: 'b' })
    expect(r.svg).toBe('')
    expect(r.warnings.length).toBeGreaterThan(0)
  })
})

describe('ID 前缀唯一性', () => {
  it('同批次不同图类型不撞 ID', () => {
    const a = buildQualityBadgeGraphic(detail).idPrefix
    const b = buildGroupCardGraphic(detail).idPrefix
    const c = buildRatioGraphic(detail).idPrefix
    const d = buildFindingGraphic(detail).idPrefix
    expect(new Set([a, b, c, d]).size).toBe(4)
    expect(svgIdPrefix('T1-测试批次', 'quality')).toBe(a)
  })
})
