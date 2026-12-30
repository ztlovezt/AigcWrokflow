<script setup>
/**
 * ReportBody —— 报告正文十章（Phase F，方案 §六 F 行 + 规范 §十 输出格式）。
 *
 * 章节映射（规范十章 → 后端字段）：
 *   一、执行摘要            ← stats + validation（代码算出，不重算）
 *   二、数据概况与质量审计   ← audit（去重前后差异表 / 覆盖 / 评论类型）
 *   三、检索批次与自然内容分组 ← groups（内容分组）+ audit.keywords（检索词分组）
 *   四、内容题材、叙事与生产模式 ← groups.form + nature
 *   五、互动表现与内容差异    ← compare.groups（分位数 / 构成比 / 集中度）
 *   六、评论主题与典型用户话语 ← themes（高频词 + 需求类样本 + 典型原话）
 *   七、核心发现              ← findings（一句直白判断 + 点名作品 + 该做什么）
 *   八、机会、风险与行动建议  ← actions（依据—动作—用途—风险）
 *   九、研究限制与补数建议    ← audit.sampling_limits
 *   十、附录                 ← 方法口径 / 代表作品 / 关键指标
 *
 * v2.0（2026-11-12）章节级调整：
 *   - 执行摘要改为**逐条点名具体作品**（summary[]，证据位放作品而非统计键名）；
 *   - **质量徽章图元整章移除**（图元集 4→3）；
 *   - 分组色卡**完整展示全部分组** + 每组 Top3 作品与原帖链接；
 *   - 核心发现**取消四段结构**（结论—证据—解释—边界）；
 *   - 评论主题去掉「解释/反向意见/适用范围」等系统判定句，改出三类真实内容；
 *   - **分组对照整章移除**；**附录里的交付前自检结果整章移除**。
 *
 * 关键约束：
 *   - **不产生第二份数字**：全部取自 /api/review/reports/{batch} 的只读详情，
 *     前端不重算统计、不重做证据回查、不重判时效性；
 *   - **向后兼容**：v1 旧批次缺 audit/groups/themes/compare/findings/actions 时，
 *     对应章节整段不渲染（降级渲染），不伪造空结构。
 */
import { computed } from 'vue'
import ReportEvidenceList from './ReportEvidenceList.vue'
import ReportV2GraphicSet from './ReportV2GraphicSet.vue'
import WorkLinkCell from './WorkLinkCell.vue'

const props = defineProps({
  detail: { type: Object, default: null },
})

const d = computed(() => props.detail || {})
const stats = computed(() => d.value.stats || {})
const stage1 = computed(() => d.value.stage1 || {})
const stage2 = computed(() => d.value.stage2 || {})
const audit = computed(() => d.value.audit || null)
const groups = computed(() => d.value.groups || null)
const themes = computed(() => d.value.themes || [])
const compare = computed(() => d.value.compare || null)
const eFindings = computed(() => d.value.findings || [])
const actions = computed(() => d.value.actions || null)
const validation = computed(() => d.value.validation || {})
/** v2.0：报告导读元信息（主题标题 / 精华 / 价值判断）。 */
const reportMeta = computed(() => d.value.report || null)
/** v2.0：执行摘要（每条点名具体作品）。 */
const summaryItems = computed(() => d.value.summary || [])

const NATURE_CN = { target: '目标', control: '对照', noise: '无关', unknown: '未定' }

/** 分组锁定状态（最终方案 v1.0 §2）：批次级生产闸门，meta.groups_lock 由后端只读透出。 */
const groupsLock = computed(() => (d.value.meta && d.value.meta.groups_lock) || { locked: false })
const scopeFilter = computed(() => (audit.value && audit.value.scope) || null)

/** 一、执行摘要：只看代码算好的数字。 */
const summaryRows = computed(() => {
  const s = stats.value
  const rows = []
  if (s.n_contents != null) {
    rows.push({
      k: '样本规模',
      v: `${Number(s.n_contents).toLocaleString('zh-CN')} 条视频 · ${Number(s.n_comments ?? 0).toLocaleString('zh-CN')} 条评论`,
    })
  }
  if (s.like_median != null) {
    rows.push({ k: '中间水平', v: `${Number(s.like_median).toLocaleString('zh-CN')} 赞` })
  }
  if (s.hit_line != null) {
    rows.push({
      k: '爆款线',
      v: `${Number(s.hit_line).toLocaleString('zh-CN')} 赞 · 过线 ${s.hit_count} 条`,
    })
  }
  if (s.comment_coverage != null) {
    rows.push({ k: '评论覆盖', v: `${s.comment_coverage} / ${s.n_contents} 部` })
  }
  const v = validation.value
  // v2.0：直白结构下没有逐条「证据核验」状态（结论靠作品与数字回查闸门把关），
  // 三项全为 0 时这一行只会是「0 条已核对 / 0 条待核对 / 0 条有误」的噪声，直接不显示。
  const _vTotal = (v.verified || 0) + (v.unverified || 0) + (v.error || 0)
  if (v.verified != null && _vTotal > 0) {
    rows.push({
      k: '核验状态',
      v: `${v.verified} 条已核对 / ${v.unverified ?? 0} 条待核对 / ${v.error ?? 0} 条有误`,
    })
  }
  return rows
})

/** 一、执行摘要里的 3–5 条最重要发现（v2：直白结构，点名作品）。 */
const topFindings = computed(() => (eFindings.value || []).slice(0, 5))

/**
 * 作品标题映射：aweme_id → 标题。
 * 来源：分组色卡的 top_works 与核心发现里点名的作品 —— 前端不重算，只做标题映射。
 */
const workTitles = computed(() => {
  const m = {}
  for (const g of groups.value || []) {
    for (const w of g.top_works || []) m[String(w.aweme_id)] = w.title || ''
  }
  for (const f of eFindings.value || []) {
    for (const w of f.works || []) {
      const id = String(typeof w === 'string' ? w : w.aweme_id || '')
      if (id && !m[id]) m[id] = typeof w === 'string' ? '' : w.title || ''
    }
  }
  return m
})

function titleOf(id) {
  const key = String(id || '')
  return workTitles.value[key] || key.slice(-8)
}

/** 把 v2 的 summary[] 转成 ReportEvidenceList 认识的直白结构。 */
const summaryFindings = computed(() =>
  (summaryItems.value || []).map((s) => ({
    title: s.title || (s.conclusion || '').slice(0, 26),
    insight: s.conclusion || '',
    works: (s.works || []).map((w) => ({ title: titleOf(w) })),
    plain_action: s.action || '',
  })),
)

/**
 * 分组色卡配套：每组 Top3 作品（**只给「原帖」一个入口**）。
 *
 * 2026-11-13：原帖列与内容列功能实质重合（内容直链指向的就是同一条作品的视频），
 * 且内容直链是抖音 CDN 的带签名一次性链接（Referer 防盗链 + 时效），
 * 稳定性远不如详情页 —— 故只保留「原帖」列，不再呈现内容直链。
 */
const groupTopRows = computed(() => {
  const out = []
  for (const g of contentGroups.value) {
    for (const w of (g.top_works || []).slice(0, 3)) {
      out.push({
        group: g.name,
        title: w.title || w.aweme_id || '',
        like: Number(w.like || 0).toLocaleString('zh-CN'),
        collect: Number(w.collect || 0).toLocaleString('zh-CN'),
        comment: Number(w.comment || 0).toLocaleString('zh-CN'),
        url: w.aweme_url || '',
      })
    }
  }
  return out
})

/** 二、审计表：去重前后差异 + 覆盖 + 评论类型。 */
const auditRows = computed(() => {
  const a = audit.value
  if (!a) return []
  const ded = a.dedup || {}
  const c = ded.contents || []
  const m = ded.comments || []
  const cov = a.coverage || {}
  const ct = a.comment_types || {}
  const rows = []
  if (c.length) {
    rows.push({
      k: '作品',
      raw: Number(c[0]).toLocaleString('zh-CN'),
      now: Number(c[1]).toLocaleString('zh-CN'),
      note: `去掉 ${c[2]} 条重复`,
    })
  }
  if (m.length) {
    rows.push({
      k: '评论',
      raw: Number(m[0]).toLocaleString('zh-CN'),
      now: Number(m[1]).toLocaleString('zh-CN'),
      note: `去掉 ${m[2]} 条重复`,
    })
  }
  if (a.creators != null) {
    rows.push({
      k: '创作者',
      raw: '—',
      now: String(a.creators),
      note: `另有 ${a.comment_creators ?? 0} 个独立评论者`,
    })
  }
  if (cov.contents_total != null) {
    rows.push({
      k: '评论覆盖',
      raw: '—',
      now: `${cov.with_comment_sample ?? 0} / ${cov.contents_total}`,
      note: `另有 ${cov.without_comment_sample ?? 0} 部无样本，孤儿评论 ${cov.orphan_comments ?? 0} 条`,
    })
  }
  if (ct.text != null) {
    rows.push({
      k: '评论构成',
      raw: '—',
      now: `有效文本 ${ct.text}`,
      note: `图片 ${ct.picture ?? 0} · 表情 ${ct.emoji ?? 0} · 空 ${ct.empty ?? 0} · 疑似刷屏 ${ct.spam_suspect ?? 0}`,
    })
  }
  return rows
})

/** 三、检索词分组（采集来源）——与内容分组分开呈现，避免混淆。 */
const keywordRows = computed(() =>
  (audit.value?.keywords || []).map((k) => ({ keyword: k.keyword, rows: k.rows })),
)

/** 三、内容分组（真实内容组）——只展示有成员的组。 */
const contentGroups = computed(() =>
  (groups.value || []).filter((g) => (g.members || []).length),
)

/** 四、题材 / 形态 / 生产模式。 */
const formRows = computed(() =>
  contentGroups.value.map((g) => ({
    name: g.name,
    nature: NATURE_CN[g.nature] || g.nature,
    form: g.form || '—',
    ip: g.ip || '—',
    rationale: g.rationale || '—',
  })),
)

/** 五、互动表现与内容差异（per-group 指标）。 */
const interactionRows = computed(() => {
  const gs = compare.value?.groups || []
  return gs.map((g) => {
    const r = g.ratios || {}
    const pct = (x) => (x == null ? '—' : `${(x * 100).toFixed(1)}%`)
    return {
      name: g.name,
      nature: NATURE_CN[g.nature] || g.nature,
      count: g.count,
      creators: g.creators,
      p50: Number(g.like?.p50 ?? 0).toLocaleString('zh-CN'),
      p25p75: `${Number(g.like?.p25 ?? 0).toLocaleString('zh-CN')}~${Number(g.like?.p75 ?? 0).toLocaleString('zh-CN')}`,
      cl: pct(r.collect_over_like?.median),
      cm: pct(r.comment_over_like?.median),
      sh: pct(r.share_over_like?.median),
      top10: pct(g.top10_like_share),
      coverage: `${g.comment_coverage?.with_sample ?? 0}/${g.count}`,
    }
  })
})

/** 五、组间对照表（代码算好的 table 行列直接渲染）。 */
const compareTable = computed(() => {
  const t = compare.value?.table
  if (!t || !t.columns || !t.rows) return null
  return { columns: t.columns, rows: t.rows }
})

/** 对照表的口径说明（compare 可能为 null → 必须走 ?.）。 */
const compareNotes = computed(() => compare.value?.notes || [])

/** 六、评论主题。 */
const themeList = computed(() => themes.value || [])

/** 八、行动建议。 */
const actionList = computed(() => actions.value || [])

/** 九、研究限制。 */
const limits = computed(() => audit.value?.sampling_limits || [])

/** 十、附录：自检结果（v2.0 已整章移除；字段仍在 validation 里，供回看与接口核对）。 */
const checks = computed(() => validation.value.checks_v2 || [])

/** 十、附录：关键指标（代码算好的值，前端只做格式化）。 */
const keyMetricRows = computed(() => {
  const s = stats.value
  const out = []
  const push = (k, v) => {
    if (v !== null && v !== undefined) out.push({ k, v: String(v) })
  }
  push('作品数', s.n_contents)
  push('评论数', s.n_comments)
  push('创作者数', s.creator_count)
  push('中位赞', s.like_median)
  push('最高赞', s.like_max)
  push('爆款线', s.hit_line)
  push('过线作品数', s.hit_count)
  push('需求类评论命中', s.intent_hits)
  push('头部集中度', s.top10_like_share != null ? `${(s.top10_like_share * 100).toFixed(1)}%` : null)
  return out
})

/** 旧的「值什么」结论（stage2.findings）——保留为摘要区的补充。 */
const legacyFindings = computed(() => stage2.value.findings || [])
const risks = computed(() => stage2.value.risks || [])
const nextSteps = computed(() => stage2.value.next_steps || [])
</script>

<template>
  <div class="report-body">
    <!-- 一、执行摘要 -->
    <section class="sec">
      <h3>一、执行摘要</h3>
      <p v-if="stage2.headline" class="what">{{ stage2.headline }}</p>
      <div v-if="summaryRows.length" class="block">
        <h4 class="sub-title">一眼看数</h4>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item v-for="r in summaryRows" :key="'g' + r.k" :label="r.k">
            {{ r.v }}
          </el-descriptions-item>
        </el-descriptions>
      </div>
      <!-- v2.0：执行摘要逐条**点名具体作品**（证据位放作品，不是统计键名） -->
      <div v-if="summaryFindings.length" class="block">
        <h4 class="sub-title">最重要的几条发现</h4>
        <ReportEvidenceList :findings="summaryFindings" />
      </div>
      <div v-else-if="topFindings.length" class="block">
        <h4 class="sub-title">最重要的几条发现</h4>
        <ol class="plain-list numbered">
          <li v-for="(f, i) in topFindings" :key="i">
            <b>{{ f.insight || f.conclusion }}</b>
            <div v-if="(f.works || []).length" class="dim">
              涉及作品：{{ f.works.map((w) => titleOf(typeof w === 'string' ? w : w.aweme_id)).join('、') }}
            </div>
          </li>
        </ol>
      </div>
      <p v-if="!summaryFindings.length && !topFindings.length && legacyFindings.length" class="what">
        本批次未产出直白发现，以下为旧格式结论。
      </p>
      <!-- 旧格式结论（stage2.findings）——保留 ReportEvidenceList 的既有 DOM 结构
           （.finding / .evidence li / .fplain / .faction），阶段 2/3 专项验收依赖这些选择器。 -->
      <div v-if="legacyFindings.length" class="block">
        <h4 class="sub-title">值什么：逐条结论与证据</h4>
        <ReportEvidenceList :findings="legacyFindings" />
      </div>
    </section>

    <!-- 二、数据概况与质量审计 -->
    <section v-if="auditRows.length" class="sec">
      <h3>二、数据概况与质量审计</h3>
      <el-table :data="auditRows" border size="small">
        <el-table-column prop="k" label="项" width="96" />
        <el-table-column prop="raw" label="原始" width="96" />
        <el-table-column prop="now" label="去重后" width="110" />
        <el-table-column prop="note" label="说明" />
      </el-table>
      <p class="dim footnote">
        上表所有数字直接来自清洗层（audit），正文与统计明细用的是同一份数据。
      </p>
      <div class="block">
        <ReportV2GraphicSet :detail="d" />
      </div>
    </section>

    <!-- 三、检索批次与自然内容分组 -->
    <section v-if="keywordRows.length || contentGroups.length" class="sec">
      <h3>三、检索批次与自然内容分组</h3>
      <!-- 锁定徽标（最终方案 v1.0 §2.3）：未锁定时数字带「未定稿」水位 -->
      <p v-if="contentGroups.length" class="lock-line">
        <span class="lock-pill" :class="groupsLock.locked ? 'ok' : 'warn'">
          {{ groupsLock.locked ? '✅ 分组已锁定' : '⏳ 分组未确认（数字可能随复跑变化）' }}
        </span>
        <span v-if="groupsLock.locked" class="muted" style="font-size: 11.5px">
          锁定于 {{ groupsLock.locked_at }} · {{ groupsLock.operator }}
          · 指纹 {{ (groupsLock.fingerprint || '').slice(0, 12) }}
        </span>
      </p>
      <div v-if="keywordRows.length" class="block">
        <h4 class="sub-title">按检索词分组（采集来源）</h4>
        <div class="chip-row">
          <span v-for="k in keywordRows" :key="k.keyword" class="chip">
            {{ k.keyword }} <b>{{ k.rows }}</b>
          </span>
        </div>
      </div>
      <div v-if="contentGroups.length" class="block">
        <h4 class="sub-title">按真实内容分组（一个作品只归一组）</h4>
        <el-table :data="contentGroups" border size="small">
          <el-table-column prop="name" label="组" />
          <el-table-column label="性质" width="64">
            <template #default="{ row }">{{ NATURE_CN[row.nature] || row.nature }}</template>
          </el-table-column>
          <el-table-column prop="count" label="作品数" width="76" />
          <el-table-column prop="form" label="形态" />
          <el-table-column prop="rationale" label="判定依据" />
        </el-table>
      </div>
      <!-- v2.0 调整项 4：每组 Top3 作品 + 原帖链接（链接只在 HTML 层，SVG 内不放外链） -->
      <div v-if="groupTopRows.length" class="block">
        <h4 class="sub-title">每组表现最好的作品</h4>
        <el-table :data="groupTopRows" border size="small">
          <el-table-column prop="group" label="分组" width="130" />
          <el-table-column prop="title" label="作品" min-width="180" show-overflow-tooltip />
          <el-table-column prop="like" label="赞" width="88" />
          <el-table-column prop="collect" label="藏" width="88" />
          <el-table-column prop="comment" label="评" width="80" />
          <!-- 原帖列：作品详情页（稳定、不过期、不经 CDN）。
               渲染逻辑集中在 WorkLinkCell.vue，便于单测。 -->
          <el-table-column label="原帖" width="88">
            <template #default="{ row }">
              <WorkLinkCell :row="{ aweme_url: row.url }" />
            </template>
          </el-table-column>
        </el-table>
      </div>
      <p v-if="contentGroups.some((g) => g.nature === 'noise') && scopeFilter" class="warn">
        ⚠️ 有作品与本次研究问题无关（工具教程、测试数据等）——已按「登记证据制」从分析口径剔除
        （{{ scopeFilter.dropped_contents }} 部，剔除量完整记入数据质量审计章），原始数据不物理删除。
      </p>
      <p v-else-if="contentGroups.some((g) => g.nature === 'noise')" class="warn">
        ⚠️ 有作品与本次研究问题无关（工具教程、测试数据等），已按组标注但未从样本中删除——规范要求不得静默改变样本口径。统计仍包含这批内容，解读时只看「目标」「对照」组。
      </p>
      <p v-else-if="contentGroups.length && !contentGroups.some((g) => g.nature === 'control')" class="warn">
        本批没有可用的对照组，结论只描述目标内容本身，不做「AI vs 传统」的高低比较。
      </p>
    </section>

    <!-- 四、内容题材、叙事与生产模式 -->
    <section v-if="formRows.length" class="sec">
      <h3>四、内容题材、叙事与生产模式</h3>
      <el-table :data="formRows" border size="small">
        <el-table-column prop="name" label="组" />
        <el-table-column prop="nature" label="性质" width="64" />
        <el-table-column prop="form" label="内容形态" />
        <el-table-column prop="ip" label="主要 IP / 角色" />
        <el-table-column prop="rationale" label="判定依据" />
      </el-table>
    </section>

    <!-- 五、互动表现与内容差异 -->
    <section v-if="interactionRows.length" class="sec">
      <h3>五、互动表现与内容差异</h3>
      <el-table :data="interactionRows" border size="small">
        <el-table-column prop="name" label="组" />
        <el-table-column prop="nature" label="性质" width="64" />
        <el-table-column prop="count" label="作品数" width="76" />
        <el-table-column prop="creators" label="创作者" width="76" />
        <el-table-column prop="p50" label="中位赞" width="90" />
        <el-table-column prop="p25p75" label="赞 P25~P75" width="150" />
        <el-table-column prop="cl" label="藏/赞" width="76" />
        <el-table-column prop="cm" label="评/赞" width="76" />
        <el-table-column prop="sh" label="享/赞" width="76" />
        <el-table-column prop="top10" label="头部集中" width="84" />
        <el-table-column prop="coverage" label="评论覆盖" width="90" />
      </el-table>
      <p class="dim footnote">
        藏/评/享为「互动构成比」（相对点赞的结构），不是播放互动率也不是转化率；零赞作品已单独排除，不参与构成比计算。
      </p>
    </section>

    <!-- 六、评论主题与典型用户话语 -->
    <section v-if="themeList.length" class="sec">
      <h3>六、评论主题与典型用户话语</h3>
      <div v-for="(t, i) in themeList" :key="i" class="theme-block">
        <h4 class="sub-title">{{ i + 1 }}. {{ t.name }}</h4>
        <div class="theme-meta">
          <span>样本数：{{ t.count }}</span>
          <span v-if="t.denominator">分母：{{ t.denominator }}</span>
        </div>
        <!-- v2.0 调整项 6：只给**内容**（高频词 / 需求类样本 / 典型原话），
             不再呈现「解释：规则降级…」「反向意见：…需人工复核…」这类系统判定句 -->
        <p v-if="(t.high_freq_words || []).length" class="what">
          高频词：{{ t.high_freq_words.map((w) => `${w[0]}（${w[1]}次）`).join('、') }}
        </p>
        <div v-if="(t.sample_quotes || []).length" class="quote-block">
          <div class="quote-head">典型用户原话</div>
          <div v-for="(q, j) in t.sample_quotes" :key="j" class="quote">
            <p class="quote-text">{{ q.text }}</p>
          </div>
        </div>
        <div v-if="(t.intent_samples || []).length" class="quote-block">
          <div class="quote-head">需求类评论样本</div>
          <div v-for="(q, j) in t.intent_samples" :key="j" class="quote">
            <p class="quote-text">{{ q.text }}</p>
          </div>
        </div>
        <div v-if="(t.quotes || []).length && !(t.sample_quotes || []).length" class="quote-block">
          <div v-for="(q, j) in t.quotes" :key="j" class="quote">
            <p class="quote-text">{{ q.text }}</p>
            <p class="quote-meta">— 评论 ID …{{ q.comment_id }}（{{ q.like ?? 0 }} 赞）</p>
          </div>
        </div>
      </div>
      <p class="dim footnote">
        主题之间不是互斥的（一条评论可同时属于多个主题），各主题比例不能相加当成 100%。
      </p>
    </section>

    <!-- 七、核心发现（v2.0：分组对照整章移除；发现改为直白结构） -->
    <section v-if="eFindings.length" class="sec">
      <h3>七、核心发现</h3>
      <div class="block">
        <h4 class="sub-title">从作品表现与互动反馈看</h4>
        <ReportEvidenceList :findings="eFindings" />
      </div>
    </section>

    <!-- 八、机会、风险与行动建议 -->
    <section v-if="actionList.length || risks.length || nextSteps.length" class="sec">
      <h3>八、机会、风险与行动建议</h3>
      <div v-if="actionList.length" class="block">
        <h4 class="sub-title">行动建议（依据—动作—用途—风险）</h4>
        <el-table :data="actionList" border size="small">
          <el-table-column type="index" width="44" />
          <el-table-column prop="basis" label="依据" />
          <el-table-column prop="step" label="动作" />
          <el-table-column prop="purpose" label="用途" />
          <el-table-column prop="risk" label="风险" />
        </el-table>
        <p class="dim footnote">建议均带风险栏——没有验证过的东西不要当成结论用。</p>
      </div>
      <div v-if="risks.length" class="block">
        <h4 class="risk-title">风险与下一步 · ⚠️ 风险</h4>
        <ul class="plain-list">
          <li v-for="(r, i) in risks" :key="'r' + i">{{ r }}</li>
        </ul>
      </div>
      <div v-if="nextSteps.length" class="block">
        <h4 class="next-title">风险与下一步 · → 下一步</h4>
        <ul class="plain-list">
          <li v-for="(s, i) in nextSteps" :key="'s' + i">{{ s }}</li>
        </ul>
      </div>
    </section>

    <!-- 九、研究限制与补数建议 -->
    <section v-if="limits.length" class="sec">
      <h3>九、研究限制与补数建议</h3>
      <ul class="plain-list">
        <li v-for="(l, i) in limits" :key="'l' + i">{{ l }}</li>
      </ul>
      <p class="dim footnote">
        搜索样本不是全平台总体；互动构成比不是播放互动率；单点快照不能证明增长；本批不做统计显著性宣称。
      </p>
    </section>

    <!-- 十、附录（v2.0：**交付前自检结果整章移除**；改为方法口径 / 代表作品 / 关键指标） -->
    <section class="sec">
      <h3>十、附录</h3>
      <div class="block">
        <h4 class="sub-title">方法口径</h4>
        <ul class="plain-list">
          <li>互动构成比 = 收藏/评论/分享 ÷ 点赞，只称「互动构成比」，不称播放互动率/转化率；零赞作品单独排除。</li>
          <li>无播放量/曝光量分母，不产出播放互动率等比率。</li>
          <li>评论为每作品固定数量的热门顶层样本，非全量评论。</li>
          <li>样本由搜索相关度返回（非随机），不做统计显著性宣称。</li>
          <li>跨组总量按作品唯一计算，同一作品不重复计入多个组。</li>
        </ul>
      </div>
      <div v-if="groupTopRows.length" class="block">
        <h4 class="sub-title">代表作品</h4>
        <el-table :data="groupTopRows" border size="small">
          <el-table-column prop="group" label="分组" width="130" />
          <el-table-column prop="title" label="作品" min-width="180" show-overflow-tooltip />
          <el-table-column prop="like" label="赞" width="88" />
          <el-table-column label="原帖" width="88">
            <template #default="{ row }">
              <WorkLinkCell :row="{ aweme_url: row.url }" />
            </template>
          </el-table-column>
        </el-table>
      </div>
      <div v-if="keyMetricRows.length" class="block">
        <h4 class="sub-title">关键指标</h4>
        <el-table :data="keyMetricRows" border size="small">
          <el-table-column prop="k" label="指标" width="180" />
          <el-table-column prop="v" label="值" />
        </el-table>
      </div>
    </section>

    <!-- 决议边界（阶段 5 / 任务 4）：M2 三档决议端点尚未落地，
         本预览**只读**——不提供 approve/partial/revise/reject 写回，
         也不允许借只读预览越权实现决议（同 B11「展示态」的诚实口径）。 -->
    <section class="sec decision-note">
      <h3>待确认（本页只读）</h3>
      <p class="what">
        本报告已按 N4.5 单次长上下文结构产出（导读 + 十章，结论均点名具体作品），但
        <b>通过 / 修改后通过 / 驳回重跑</b>三档决议入口
        <b>尚未接入平台</b>（决议端点属 M2 的 B-2／B-3，依赖决议留痕表与写回端点）。
        当前只能阅读与下载；需要给出结论时，请对照报告原文的「待确认」表在
        <code>review_request.md</code> 里标注，随 M2 决议端点落地后再在页面内直接决议。
      </p>
    </section>
  </div>
</template>

<script>
export default { name: 'ReportBody' }
</script>

<style scoped>
.report-body { display: flex; flex-direction: column; gap: 18px; }
.sec h3 {
  font-size: 14px;
  color: var(--blue);
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
}
.sub-title {  font-size: 13px;
  color: var(--text);
  margin: 10px 0 6px;
  font-weight: 500;
}
.what { font-size: 13px; color: var(--text); margin-bottom: 10px; line-height: 1.7; }
.dim { font-size: 12px; color: var(--muted); line-height: 1.7; }
.footnote { margin-top: 8px; }
.warn {
  font-size: 12px;
  color: var(--amber);
  background: var(--amber-bg, #faeeda);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 10px;
  margin-top: 10px;
  line-height: 1.7;
}
.block { margin-top: 10px; }
/* 分组锁定徽标（最终方案 v1.0 §2.3） */
.lock-line { display: flex; align-items: center; gap: 10px; margin: 2px 0 8px; flex-wrap: wrap; }
.lock-pill { font-size: 11.5px; padding: 1px 10px; border-radius: 9px; font-weight: 600; }
.lock-pill.ok { background: var(--green-bg); color: var(--green); }
.lock-pill.warn { background: var(--pink-bg); color: var(--pink); }
.risk-title { font-size: 13px; color: var(--amber); margin-bottom: 6px; }
.next-title { font-size: 13px; color: var(--green); margin-bottom: 6px; }
.plain-list {
  margin: 0;
  padding-left: 20px;
  font-size: 13px;
  color: var(--text);
  line-height: 1.8;
}
.plain-list li { margin-bottom: 4px; }
.numbered li { margin-bottom: 8px; }
.chip-row { display: flex; flex-wrap: wrap; gap: 8px; }
.chip {
  font-size: 12px;
  color: var(--text);
  background: var(--gray-bg, #f1efe8);
  border-radius: 999px;
  padding: 3px 10px;
}
.theme-block {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px 12px;
  margin-bottom: 10px;
}
.theme-meta {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: var(--muted);
  margin-bottom: 6px;
}
.quote-block { margin-top: 8px; }
.quote {
  border-left: 3px solid var(--line);
  padding: 2px 0 2px 10px;
  margin-bottom: 8px;
}
.quote-text { font-size: 13px; color: var(--text); line-height: 1.7; margin: 0; }
.quote-meta { font-size: 11px; color: var(--muted); margin: 2px 0 0; }
.finding-block {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px 12px;
  margin-bottom: 10px;
}
.finding-title { font-size: 13px; color: var(--text); font-weight: 500; margin: 0 0 6px; }
.finding-line { font-size: 13px; color: var(--text); line-height: 1.8; margin-bottom: 2px; }
.finding-line .label {
  display: inline-block;
  min-width: 30px;
  color: var(--muted);
  font-size: 12px;
}
.evidence-chip {
  display: inline-block;
  font-size: 11px;
  background: var(--gray-bg, #f1efe8);
  border-radius: 4px;
  padding: 1px 6px;
  margin-right: 6px;
}
.finding-status { font-size: 11px; color: var(--muted); margin-top: 4px; }
.finding-status.error { color: var(--red); }
.finding-status.verified { color: var(--green); }
.finding-status.unverified { color: var(--amber); }
.ok { color: var(--green); }
.bad { color: var(--red); }
.decision-note {
  padding: 10px 12px;
  border: 1px dashed var(--line);
  border-radius: 8px;
  background: var(--bg);
}
.decision-note h3 { border-bottom: none; color: var(--muted); }
.decision-note code {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--gray-bg);
  font-size: 12px;
}
</style>
