/**
 * T5 准备入口 · L1 来源选择器（P-① + P-④）前端行为。
 *
 * 锁住七条：
 *   ① 三态来源选择器互斥（我的采集产物 / 本地视频 / B 站链接）；
 *   ② 态①：候选列表来自后端端点 `GET /remake/sources/candidates`，
 *      选中即**自动带出** source_path + brief_path（零手工抄路径，A1）；
 *   ③ A2：建 Run 前显示「源 ✓ / brief ✓ / breakdown ✗」+ **后端给的** next_action
 *      （前端不自己判可用性 / 缺口）；
 *   ④ 发起时 source_path + brief_path 自动落进 params，material_class 取用户所选
 *      （不再写死 'own'）；
 *   ⑤ 溯源（origin）与 brief 覆盖报告在选择器里直接可见；
 *   ⑥ A7：高风险 brief 的原创风险闸提示在**计划期**就出现（不是冻结期才拒）；
 *   ⑦ 态③ B 站只留骨架 + 「未下载 / 下载中」呈现位（下载端点由 P-③ 另接）。
 *
 * 红线：**T5 不进采集卡网格**（由 p2RemakeEntry.spec.js 锁，本文件不碰 T1–T4）。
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

import T5TaskCard from '../src/components/T5TaskCard.vue'

const client = await import('../src/api/client')

/** 后端 `GET /api/remake/sources/candidates` 的真实形状（Run91 低风险 + Run43 高风险）。 */
const CANDIDATES = {
  schema: 'video/remake-sources/1',
  count: 2,
  ready_count: 0,
  candidates: [
    {
      artifact_id: 73,
      run_id: 91,
      uri: 'output/media/dy/7696912553154235682/video.mp4',
      material_class: 'public',
      content_sha256: '98f2a7b53cdb4fca1c61160bab4737bbf84ab6e14d350e202ded78b2eed06377',
      status: 'ok',
      source_exists: true,
      aweme_id: '7696912553154235682',
      brief_artifact_id: 77,
      brief_path: 'output/cards/T1-20261123-持械入宋/对标卡-dy-7696912553154235682_confirmed_brief.json',
      brief: {
        available: true,
        brief_path: 'output/cards/T1-20261123-持械入宋/对标卡-dy-7696912553154235682_confirmed_brief.json',
        shot_count: 9,
        summary: '',
        coverage: 0.4359,
        lossy: true,
        coverage_detail: { total_fields: 39, adopted: 14, partial: 6, dropped: 6, not_derivable: 13 },
        missing: [
          { field: 'form_camera_move', title: '形式层 · 真实运镜', status: 'not_derivable',
            why: 'brief 只有静态画面描述', impact: '运镜不可控',
            how_to_get: '从拆解产物的 form 层 camera_move 取' },
          { field: 'cut_points_exact', title: '真实切点', status: 'not_derivable',
            why: 'brief 的 timecode 是区间', impact: '不能按提示词时间对齐剪辑',
            how_to_get: '从拆解产物逐镜 start/end 取' },
        ],
        missing_count: 2,
        transform_error: '',
        original_risk: {
          schema: 'video/original-risk/1',
          gate_version: 'p3-original-risk/1',
          level: '低',
          blocking: false,
          reasons: [],
          required_evidence: [],
          shot_stats: { shot_count: 9, high_risk_count: 0, must_rewrite_count: 0,
            shots_requiring_rewrite: 0, shots_with_ok_evidence: 0 },
          evidence: { has_originality_guard: false, originality_guard: '',
            rewritten_shot_ids: [], swaps_shot_ids: [] },
          policy: '没有改写证据就不能生成',
        },
        risk_error: '',
        reason_code: '',
        reason_text: '',
      },
      origin: {
        t1_run_id: 91,
        t1_task_id: 'T1-20261123-持械入宋',
        n7_artifact_id: 77,
        aweme_id: '7696912553154235682',
        brief_path: 'output/cards/T1-20261123-持械入宋/对标卡-dy-7696912553154235682_confirmed_brief.json',
        video_artifact_id: 73,
        batch: 'T1-20261123-持械入宋',
        title: '《持械入宋：第一季》100集完整版',
        like_count: '39451',
        basis: '分组 Top 作品',
      },
      // 2026-11-26：后端给的**作品名**（下拉框显示用；不再是 Run#91 这种工程编号）
      work_title: '持械入宋',
      readiness: {
        source: true,
        brief: true,
        breakdown: false,
        ready: false,
        missing: ['breakdown'],
        missing_labels: ['breakdown（事实侧）'],
        next_action: '缺 breakdown（事实侧）→ 点「一键拆解」产出 breakdown.json，回填后 R1 才推得动',
        breakdown_reason_code: 'breakdown_not_ready',
      },
    },
    {
      artifact_id: 16,
      run_id: 43,
      uri: 'output/media/dy/7694187934047636736/video.mp4',
      material_class: 'public',
      content_sha256: '601b1639833f' + '0'.repeat(52),
      status: 'ok',
      source_exists: true,
      aweme_id: '7694187934047636736',
      brief_artifact_id: 22,
      brief_path: 'output/cards/T1-20261111-马尔芙小姐/对标卡-dy-7694187934047636736_confirmed_brief.json',
      brief: {
        available: true,
        shot_count: 8,
        coverage: 0.5,
        lossy: true,
        coverage_detail: { total_fields: 39 },
        missing: [{ field: 'ai_blueprint_originality_guard', title: 'AI 蓝图 · 原创性护栏',
          status: 'dropped', why: 'originality_guard 是空串',
          impact: '**没有改写证据 → 原创风险闸直接 BLOCKED（不能生成）**',
          how_to_get: '人工写必须改写项清单 + 逐镜 swaps' }],
        missing_count: 1,
        original_risk: {
          level: '高',
          blocking: true,
          shot_stats: { shot_count: 8, shots_requiring_rewrite: 8, shots_with_ok_evidence: 0 },
          reasons: [],
          required_evidence: [],
        },
        risk_error: '',
      },
      origin: {
        t1_run_id: 43,
        t1_task_id: 'T1-20261111-马尔芙小姐',
        n7_artifact_id: 22,
        aweme_id: '7694187934047636736',
        brief_path: 'output/cards/T1-20261111-马尔芙小姐/对标卡-dy-7694187934047636736_confirmed_brief.json',
        video_artifact_id: 16,
        batch: 'T1-20261111-马尔芙小姐',
        title: '傲娇马尔福大小姐想让我告白？',
        like_count: '397438',
        basis: '',
      },
      work_title: '傲娇马尔福大小姐想让我告…',
      readiness: {
        source: true,
        brief: true,
        breakdown: false,
        ready: false,
        missing: ['breakdown'],
        missing_labels: ['breakdown（事实侧）'],
        next_action: 'brief 的原创风险闸未通过（高风险镜次缺改写证据）→ 先补 ai_blueprint 的 originality_guard / rewritten_shot_ids / swaps，否则方案冻结会被拒',
        breakdown_reason_code: 'breakdown_not_ready',
      },
    },
  ],
  material_classes: [
    { value: 'own', label: '自有素材', egress: 'external_ok', note: '我方自有素材，可按需出网（外部接口可用）。' },
    { value: 'client', label: '客户素材', egress: 'local_only',
      note: '客户素材：**默认不出网**（EGRESS_LOCAL_ONLY）—— 外部接口调用被拒。' },
    { value: 'public', label: '公开采集', egress: 'external_ok', note: '自采的公开内容（第三方作品）。' },
  ],
  readiness_keys: ['source', 'brief', 'breakdown'],
  readiness_labels: { source: '源视频', brief: 'brief（创作侧）', breakdown: 'breakdown（事实侧）' },
  note: '候选池只含已登记的 Artifact',
}

function mockGet(map) {
  client.get.mockImplementation(async (path) => {
    for (const [frag, payload] of Object.entries(map)) {
      if (path.includes(frag)) return payload
    }
    return null
  })
}

async function mountCard(extra = {}) {
  const w = mount(T5TaskCard, { ...extra })
  await flushPromises()
  return w
}

describe('T5 准备入口 · L1 来源选择器（P-① + P-④）', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGet({
      '/remake/sources/candidates': CANDIDATES,
      '/services': { services: [] },
    })
  })

  it('① 三态来源选择器互斥（我的采集产物 / 本地视频 / B 站链接）', async () => {
    const w = await mountCard()
    const modes = w.findAll('[data-t5-mode]')
    expect(modes).toHaveLength(3)
    expect(modes.map((m) => m.attributes('data-t5-mode'))).toEqual(['artifact', 'local', 'bili'])

    // 默认态①
    expect(w.find('[data-t5-mode-body="artifact"]').exists()).toBe(true)
    expect(w.find('[data-t5-mode-body="local"]').exists()).toBe(false)
    expect(w.find('[data-t5-mode-body="bili"]').exists()).toBe(false)

    // 切到态②
    await w.find('[data-t5-mode="local"]').trigger('click')
    expect(w.find('[data-t5-mode-body="local"]').exists()).toBe(true)
    expect(w.find('[data-t5-mode-body="artifact"]').exists()).toBe(false)

    // 切到态③
    await w.find('[data-t5-mode="bili"]').trigger('click')
    expect(w.find('[data-t5-mode-body="bili"]').exists()).toBe(true)
    expect(w.find('[data-t5-mode-body="local"]').exists()).toBe(false)
  })

  it('② 态①：候选列表来自后端端点，选中即自动带出 source + brief 路径', async () => {
    const w = await mountCard()
    // 确实调了候选端点
    const called = client.get.mock.calls.map((c) => c[0])
    expect(called.some((p) => p.includes('/remake/sources/candidates'))).toBe(true)

    const sel = w.find('[data-t5-candidate]')
    expect(sel.exists()).toBe(true)
    // 两条候选都在（Run91 / Run43）
    const opts = sel.findAll('option')
    expect(opts.length).toBeGreaterThanOrEqual(2)
    const texts = opts.map((o) => o.text())
    // 2026-11-26：下拉项显示**作品名**（不再显示 Run#91 这类工程编号）
    expect(texts.some((t) => t.includes('持械入宋'))).toBe(true)
    expect(texts.some((t) => t.includes('马尔福'))).toBe(true)
    // **不再**以 Run# 开头显示
    expect(texts.some((t) => /^\s*Run#/.test(t))).toBe(false)

    // 默认选中第一条（Run91）→ 面板直接显示源路径 + brief 路径（零手工抄路径）
    const picked = w.find('[data-t5-picked]')
    expect(picked.exists()).toBe(true)
    expect(picked.text()).toContain('output/media/dy/7696912553154235682/video.mp4')
    expect(picked.text()).toContain('_confirmed_brief.json')
  })

  it('③ A2：三件套齐备度可见（源 ✓ / brief ✓ / breakdown ✗）+ 后端的下一步动作', async () => {
    const w = await mountCard()
    const rd = w.find('[data-t5-readiness]')
    expect(rd.exists()).toBe(true)
    expect(w.find('[data-t5-ready="source"]').text()).toContain('✓')
    expect(w.find('[data-t5-ready="brief"]').text()).toContain('✓')
    expect(w.find('[data-t5-ready="breakdown"]').text()).toContain('✗')
    // next_action 是**后端给的文案**，逐字呈现
    expect(w.find('[data-t5-next-action]').text())
      .toContain('缺 breakdown（事实侧）→ 点「一键拆解」产出 breakdown.json')
  })

  it('④ 发起时 source_path + brief_path 自动落进 params，material_class 不再写死 own', async () => {
    client.post.mockResolvedValueOnce({ run: { id: 99 }, nodes: [] })
    const w = await mountCard()
    await w.find('[data-t5-start]').trigger('click')
    await flushPromises()

    const body = client.post.mock.calls[0][1]
    expect(body.pipeline_key).toBe('remake.h3.local_to_api.v1')
    expect(body.params.source_path).toBe('output/media/dy/7696912553154235682/video.mp4')
    expect(body.params.brief_path).toBe(
      'output/cards/T1-20261123-持械入宋/对标卡-dy-7696912553154235682_confirmed_brief.json')
    // 态① 用候选自己的 material_class（public），不是写死的 'own'
    expect(body.params.material_class).toBe('public')
    expect(body.params.material_class).not.toBe('own')
  })

  it('④-2 态②：material_class 由用户所选决定（三值可选）', async () => {
    // 齐备度判定走后端端点（前端不做本地判定）→ 先给一个明确的 readiness 响应，
    // 再给「发起 Run」的响应。mockResolvedValueOnce 按调用顺序消耗。
    client.post.mockResolvedValueOnce({
      kind: 'local_file',
      readiness: {
        source: false, brief: false, breakdown: false, ready: false,
        missing: ['source', 'brief', 'breakdown'],
        missing_labels: ['源（视频）', 'brief（创作侧）', 'breakdown（事实侧）'],
        next_action: '源视频缺失 → 选一个已登记的采集产物，或改用「本地视频」填路径',
        breakdown_reason_code: 'breakdown_not_ready',
      },
      checked_by: 'backend',
    })
    client.post.mockResolvedValueOnce({ run: { id: 99 }, nodes: [] })
    const w = await mountCard()
    await w.find('[data-t5-mode="local"]').trigger('click')

    const mc = w.find('[data-t5-material-class]')
    expect(mc.exists()).toBe(true)
    const values = mc.findAll('option').map((o) => o.attributes('value'))
    expect(values).toEqual(['own', 'client', 'public'])

    // 选 client → 提示里出现后端给的出网约束说明（前端只呈现）
    await mc.setValue('client')
    expect(w.find('[data-t5-egress-note]').text()).toContain('EGRESS_LOCAL_ONLY')

    await w.find('[data-t5-source]').setValue('downloads/mine.mp4')
    await w.find('[data-t5-start]').trigger('click')
    await flushPromises()
    // 发起请求 = 最后一个 post 调用
    const calls = client.post.mock.calls.filter((c) => c[1] && c[1].params)
    const body = calls[calls.length - 1][1]
    expect(body.params.material_class).toBe('client')
    expect(body.params.source_path).toBe('downloads/mine.mp4')
  })

  it('⑤ 溯源（origin）与 brief 覆盖报告在选择器里直接可见', async () => {
    const w = await mountCard()
    // 溯源：t1_run_id / t1_task_id / n7_artifact_id / aweme_id
    const o = w.find('[data-t5-origin]')
    expect(o.exists()).toBe(true)
    expect(o.text()).toContain('Run#91')
    expect(o.text()).toContain('T1-20261123-持械入宋')
    expect(o.text()).toContain('#77')
    expect(o.text()).toContain('7696912553154235682')

    // 覆盖报告摘要（省一次手点）
    // 2026-11-26 版式修正：卡片上只留**一行摘要**（清单全文在右侧「来源详情」区
    // 默认展开，避免同一份清单出现两遍）；摘要行仍必须可见。
    const bv = w.find('[data-t5-brief-view]')
    expect(bv.exists()).toBe(true)
    expect(bv.text()).toContain('0.4359')
    expect(bv.text()).toContain('缺')
    // 清单默认收起（可展开）
    expect(bv.findAll('.bv-list li').length).toBe(0)
    // 展开后清单可见
    await bv.find('[data-t5-cov-toggle]').trigger('click')
    expect(w.find('[data-t5-brief-view]').text()).toContain('真实运镜')
  })

  it('⑥ A7：高风险 brief 的原创风险闸在计划期就提示（不是冻结期才拒）', async () => {
    const w = await mountCard()
    // 选中 Run43（高风险）那条
    await w.find('[data-t5-candidate]').setValue('16')
    await flushPromises()
    const risk = w.find('[data-t5-risk]')
    expect(risk.exists()).toBe(true)
    expect(risk.text()).toContain('BLOCKED')
    expect(risk.text()).toContain('高')
    // 下一步动作也提到风险（后端口径）
    expect(w.find('[data-t5-next-action]').text()).toContain('原创风险')
  })

  it('⑦ 态③ B 站：只有骨架 + 「未下载 / 下载中」呈现位', async () => {
    const w = await mountCard()
    await w.find('[data-t5-mode="bili"]').trigger('click')
    expect(w.find('[data-t5-bili-url]').exists()).toBe(true)
    expect(w.find('[data-t5-bili-quality]').exists()).toBe(true)
    // 未下载
    expect(w.find('[data-t5-bili-state]').attributes('data-t5-bili-state')).toBe('not_downloaded')
    // 点下载 → 呈现位变成「下载中」
    await w.find('[data-t5-bili-url]').setValue('https://www.bilibili.com/video/BV1xx411c7mD')
    await w.find('[data-t5-bili-download]').trigger('click')
    expect(w.find('[data-t5-bili-state]').attributes('data-t5-bili-state')).toBe('downloading')
  })

  it('⑧ 后端不可达时给出明确提示（不静默）', async () => {
    client.get.mockImplementation(async (path) => {
      if (path.includes('/remake/sources/candidates')) return null
      return { services: [] }
    })
    const w = await mountCard()
    expect(w.find('[data-t5-cand-error]').exists()).toBe(true)
  })

  it('⑨ 发起被拒时显示服务端原因码（前端不自己判）', async () => {
    client.post.mockResolvedValueOnce({
      blocked: true, reason_code: 'source_missing', reason_text: 'params.source_path 必填',
    })
    const w = await mountCard()
    await w.find('[data-t5-start]').trigger('click')
    await flushPromises()
    const e = w.find('[data-t5-error]')
    expect(e.exists()).toBe(true)
    expect(e.text()).toContain('source_missing')
    expect(e.text()).toContain('params.source_path 必填')
  })
})
