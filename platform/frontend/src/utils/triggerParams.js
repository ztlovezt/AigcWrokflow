/**
 * 触发流参数纯逻辑（T1 关键词扫榜 / T3 单条深挖共用）。
 *
 * 抽出理由：参数「切分 → 校验 → 组装 → 回显」本质是纯函数，没有 Vue 依赖。
 * 放在这里可以在 Vitest 里逐条锁死，不必挂载整个弹层就能守住回归。
 *
 * 三条硬约束（与后端 build_commands 对齐）：
 *   ① 真正生效的关键词是**切分后的数组**，不是原始字符串——
 *      原串非空但切分为空（纯标点「，，，」）＝ 无效参数，必须在提交前拦下；
 *   ② 台账字段的默认值必须落进 **value**（表单初值），不能只放 placeholder
 *      （placeholder 只是提示文字，不参与提交）；
 *   ③ 参数回显必须直接来自**已保存的 Run.params**，不从表单反推，
 *      保证「回显 ≡ 已保存数据」。
 */

/** 分隔符：英文逗号 / 中文逗号 / 英文分号 / 空白。 */
const SEP_RE = /[,，;；\s]+/

/**
 * 关键词切分：去空、去重、保序。
 * @param {string|string[]} text
 * @returns {string[]}
 */
export function normalizeList(text) {
  const raw = Array.isArray(text) ? text.join(',') : String(text ?? '')
  const out = []
  const seen = new Set()
  for (const part of raw.split(SEP_RE)) {
    const v = part.trim()
    if (!v) continue
    if (seen.has(v)) continue
    seen.add(v)
    out.push(v)
  }
  return out
}

/**
 * 校验并归一化表单值。
 *
 * @param {Array} fields  表单字段定义（见 TriggerFlowDialog.TRIGGER_FORMS）
 * @param {Object} formValues  当前表单值
 * @param {{mode?:string}} opts  mode 仅为调用点可读性保留（校验按字段定义逐字段执行）
 * @returns {{ok:boolean, error:string, values:Object}}
 *   values 的形状与最终 Run.params 一致：
 *     - `parse:'csv'` 的字段按分隔符切分；`list:true` 的存数组，否则存回字符串；
 *     - number 字段做 min/max 范围校验。
 */
export function validateParams(fields, formValues, opts = {}) {
  const values = {}
  for (const f of fields || []) {
    const raw = String((formValues || {})[f.key] ?? '').trim()

    if (f.type === 'number') {
      const n = raw === '' ? Number(f.value ?? 0) : Number(raw)
      if (!Number.isFinite(n)) {
        return { ok: false, error: `「${f.label}」必须填数字`, values: {} }
      }
      if (f.min != null && n < f.min) {
        return { ok: false, error: `「${f.label}」不能小于 ${f.min}`, values: {} }
      }
      if (f.max != null && n > f.max) {
        return { ok: false, error: `「${f.label}」不能大于 ${f.max}`, values: {} }
      }
      values[f.key] = n
      continue
    }

    if (f.parse === 'csv') {
      const list = normalizeList(raw)
      if (!list.length) {
        // 区分「没填」与「填了但没有有效项」——后者是原实现的漏网之鱼
        return {
          ok: false,
          error: raw
            ? `「${f.label}」里没有有效内容（请用逗号或空格分隔，例如 AI短剧,AI漫剧）`
            : `请填写「${f.label}」`,
          values: {},
        }
      }
      // 后端约定：keywords 收列表，specified_ids 收字符串
      values[f.key] = f.list ? list : list.join(',')
      continue
    }

    if (f.required && !raw) {
      return { ok: false, error: `请填写「${f.label}」`, values: {} }
    }
    values[f.key] = raw
  }
  // 注：这里**不再**按 mode 追加「必须有 keywords」的兜底——
  // 关键词的必填与「切分后非空」已由字段定义（required + parse:'csv'）逐字段把关，
  // 额外的 mode 判断会误伤 T3（detail 模式本就没有 keywords 字段）。
  return { ok: true, error: '', values }
}

/**
 * 组装 Run 参数（与归档版原始单页的 payload 结构一致）。
 * @returns {Object} params（可直接 POST /runs/create）
 */
export function buildRunParams({ tpl, mode, values, taskId, demo }) {
  const params = {
    platform: tpl?.platform,
    mode,
    task_id: taskId,
    ...values,
  }
  if (demo) params.demo = true
  return params
}

/**
 * 台账（N0）字段的**初值**——必须写进表单 value，不能只做 placeholder。
 *
 * 归档版原始实现是 `<input id="fld-task_id" value="${esc(p.task_id||makeTaskId(ctx))}">`，
 * Vue 移植时错译成了 `:placeholder`，导致任务 ID 恒为空、② 步骤必然卡死。
 *
 * @param {{tpl:Object, run:Object, taskId:string}} args
 */
export function ledgerDefaults({ tpl, run, taskId }) {
  const p = (run && run.params) || {}
  return {
    task_id: String(p.task_id || taskId || '').trim(),
    purpose: String(p.purpose || (tpl?.name ? `${tpl.name}｜页面触发` : '')),
    account: String(p.account || 'socks-A'),
  }
}

/**
 * 从已保存的 Run 回填表单值（恢复进行中任务 / 重开弹层时用）。
 * 保证「回显 ≡ 已保存数据」，不回退到空白表单。
 *
 * @param {Object} run
 * @param {Array|Object} fields  字段数组，或含 `.fields` 的表单定义对象（两者都接受）
 * @returns {Object} 可直接 Object.assign 到 formValues 的键值对
 */
export function valuesFromRun(run, fields) {
  const list = Array.isArray(fields) ? fields : (fields && fields.fields) || []
  const p = (run && run.params) || {}
  const out = {}
  for (const f of list) {
    const v = p[f.key]
    if (v == null) continue
    out[f.key] = Array.isArray(v) ? v.join(',') : v
  }
  return out
}

/**
 * N0 步骤的「已保存参数回显」——直接取自 Run.params，不从表单反推。
 * @param {Object} run
 * @returns {Array<{k:string, v:string}>}
 */
export function echoParams(run) {
  const p = (run && run.params) || {}
  const rows = []
  const kws = Array.isArray(p.keywords) ? p.keywords : p.keywords ? [p.keywords] : []
  if (p.mode === 'detail') {
    rows.push({ k: '内容 ID', v: String(p.specified_ids || p.query || '—') })
  } else {
    rows.push({ k: '关键词', v: kws.length ? kws.join('、') : '—' })
  }
  rows.push({ k: '单批条数上限', v: p.planned_count != null ? String(p.planned_count) : '—' })
  rows.push({ k: '预估耗时', v: p.planned_minutes != null ? `${p.planned_minutes} 分钟` : '—' })
  rows.push({ k: '平台', v: String(p.platform || '—') })
  rows.push({ k: '任务 ID', v: String(p.task_id || '—') })
  return rows
}
