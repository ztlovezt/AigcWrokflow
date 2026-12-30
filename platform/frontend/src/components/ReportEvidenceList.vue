<script setup>
/**
 * ReportEvidenceList —— 每条结论的证据、状态、状态说明和行动建议（方案 §3.1）。
 *
 * 约束：
 *   - **不只显示标题，不隐藏失败证据**——每条结论都展开证据明细与核验状态；
 *   - 核验状态用**文本 + 标签**表达，不只靠颜色（§6.2）；
 *   - 证据原样呈现后端文本，前端不做二次判定。
 */
const props = defineProps({
  findings: { type: Array, default: () => [] },
})

/** 核验状态 → 展示文案与语义色（颜色只作辅助，文字是主）。 */
function statusOf(f) {
  const s = f.status || 'unknown'
  if (s === 'verified') return { text: '已核对', cls: 'st-DONE', tag: 'success' }
  if (s === 'unverified') return { text: '证据不足', cls: 'st-BLOCKED', tag: 'warning' }
  if (s === 'error') return { text: '引用有误', cls: 'st-FAILED', tag: 'danger' }
  return { text: '未核验', cls: 'st-PENDING', tag: 'info' }
}

// ---- v2（方案 v2.0 直白结构）兼容 ----
//
// 旧结构：{title, plain/finding, evidence[键名], interpretation, boundary, action}
// 新结构：{title, insight, works[{aweme_id,title,note}], plain_action}
//
// 关键差异：**证据位不再放统计键名**（like_median=…），改放**点名的具体作品** ——
// 这正是方案 v2.0 调整项 2/5 的要求（「去除证据等偏技术化的指标表述，改为用户视角」）。
// DOM 结构保持不变（.finding / .evidence li / .fplain / .faction），
// 阶段 2/3 专项验收依赖这些选择器。

function isV2(f) {
  return !!(f && (f.insight || (f.works && f.works.length)))
}

function plainOf(f) {
  return f.plain || f.finding || f.insight || ''
}

function evidenceOf(f) {
  if ((f.evidence || []).length) return f.evidence
  return (f.works || []).map((w) => {
    if (typeof w === 'string') return w
    return w.title || w.note || w.aweme_id || ''
  }).filter(Boolean)
}

function actionOf(f) {
  return f.action || f.plain_action || ''
}
</script>

<template>
  <ol class="evidence-list">
    <li v-for="(f, i) in findings" :key="i" class="finding">
      <div class="fhead">
        <span class="fnum">{{ i + 1 }}</span>
        <span class="ftitle">{{ f.title || f.finding || '（无标题结论）' }}</span>
        <span v-if="!isV2(f)" class="st" :class="statusOf(f).cls">{{ statusOf(f).text }}</span>
      </div>

      <p v-if="plainOf(f)" class="fplain">{{ plainOf(f) }}</p>

      <!-- 证据明细：不能只显示结论标题。
           v2 结构下这一栏放的是**点名的具体作品**（用户视角），不是统计键名。 -->
      <div v-if="evidenceOf(f).length" class="evidence">
        <span class="elabel">{{ isV2(f) ? '涉及作品' : '证据' }}</span>
        <ul>
          <li v-for="(e, j) in evidenceOf(f)" :key="j">
            <code>{{ e }}</code>
          </li>
        </ul>
      </div>

      <div v-if="f.status_detail" class="fdetail">{{ f.status_detail }}</div>

      <div v-if="actionOf(f)" class="faction">
        <span class="alabel">所以你该</span>{{ actionOf(f) }}
      </div>
    </li>
  </ol>
</template>

<style scoped>
.evidence-list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 14px; }
.finding {
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--bg);
}
.fhead { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.fnum {
  flex: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--blue);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
}
.ftitle { font-weight: 700; font-size: 13px; flex: 1; min-width: 0; }
.fplain { font-size: 13px; line-height: 1.75; margin-top: 8px; color: var(--text); }
.evidence { margin-top: 8px; }
.elabel, .alabel {
  display: inline-block;
  font-size: 11px;
  color: var(--muted);
  margin-right: 6px;
}
.evidence ul { margin: 4px 0 0; padding-left: 18px; }
.evidence li { margin-bottom: 3px; }
.evidence code {
  font-size: 11.5px;
  background: var(--gray-bg);
  color: var(--text);
  padding: 1px 6px;
  border-radius: 4px;
  word-break: break-all;
}
.fdetail { font-size: 11.5px; color: var(--muted); margin-top: 6px; }
.faction {
  margin-top: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--green);
}
</style>
