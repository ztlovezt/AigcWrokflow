#!/usr/bin/env node
/**
 * gen_graphics.mjs —— 导读图批量生成（阶段 5：方案 §13.5 第 3 项）。
 *
 * 用法：
 *   # 单批次（详情 JSON 由后端只读出口导出，保证与页内预览同源）
 *   node scripts/gen_graphics.mjs --detail output/graphics/P1-batch-1104/detail.json \
 *        --out output/graphics/P1-batch-1104
 *
 *   # 批量（扫描目录下所有含 findings.json 的批次）
 *   node scripts/gen_graphics.mjs --batches-dir output/review --out output/graphics
 *
 *   # 只生成指定模板
 *   node scripts/gen_graphics.mjs --detail <detail.json> --out <dir> --templates overview,flow
 *
 * 三条硬约束：
 *   ① **同源**：直接调用前端生产代码（src/utils/smilGraphic.js + smilTemplates.js），
 *      与页内预览是同一份生成器、同一份 detail——不存在“另画一张”的第二版；
 *   ② **不造数据**：detail 缺字段 → warnings，不编造数字；
 *   ③ **不新增伪阶段**：模板只用既有业务定义（见 smilTemplates.js 头注释）。
 *
 * 输出：<out>/<batch>/<template-id>.svg + graphics-manifest.json
 */
import { readFileSync, writeFileSync, mkdirSync, readdirSync, existsSync } from 'node:fs'
import { join, resolve, basename } from 'node:path'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'

import { renderTemplates, TEMPLATES } from '../src/utils/smilTemplates.js'

const FRONTEND = resolve(fileURLToPath(new URL('..', import.meta.url)))
const sha256 = (s) => createHash('sha256').update(s, 'utf8').digest('hex')

function parseArgs(argv) {
  const out = { detail: '', batchesDir: '', out: '', templates: [] }
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i]
    if (a === '--detail') out.detail = argv[++i]
    else if (a === '--batches-dir') out.batchesDir = argv[++i]
    else if (a === '--out') out.out = argv[++i]
    else if (a === '--templates') out.templates = String(argv[++i] || '').split(',').map((s) => s.trim()).filter(Boolean)
  }
  return out
}

function readDetail(path) {
  const doc = JSON.parse(readFileSync(path, 'utf-8'))
  if (!doc || typeof doc !== 'object') throw new Error('detail 不是对象')
  if (doc.ok === false) throw new Error(`detail 不可用：${doc.reason || '未知原因'}（reason_code=${doc.reason_code || '-'}）`)
  return doc
}

/** 从 findings.json + stats.json 复原后端详情结构（后端不可用时的**降级**路径，
 *  字段口径与 analyzer_runner.report_detail 保持一致；正常路径应使用 --detail）。 */
function detailFromBatchDir(dir) {
  const f = join(dir, 'findings.json')
  const s = join(dir, 'stats.json')
  if (!existsSync(f) || !existsSync(s)) return null
  const findings = JSON.parse(readFileSync(f, 'utf-8'))
  const stats = JSON.parse(readFileSync(s, 'utf-8'))
  const yd = stats.year_dist || {}
  const total = Object.values(yd).reduce((a, b) => a + b, 0)
  return {
    batch: basename(dir),
    ok: true,
    meta: findings.meta || {},
    stats,
    stage1: findings.stage1 || {},
    stage2: findings.stage2 || {},
    validation: findings.validation || {},
    freshness: {
      date_from: stats.date_from,
      date_to: stats.date_to,
      date_missing: stats.date_missing,
      date_span_days: stats.date_span_days,
      date_year_span: stats.date_year_span,
      years: Object.entries(yd).sort().map(([year, count]) => ({
        year,
        count,
        ratio: count / Math.max(1, total),
      })),
      n_recent_90d: stats.n_recent_90d,
      n_older_90d: stats.n_older_90d,
      older_ratio: stats.older_ratio,
      stale_mix: stats.stale_mix,
      warning: '',
      note: '',
    },
    downloads: [],
  }
}

function renderOne(detail, outDir, templateIds) {
  const { items, warnings } = renderTemplates(detail, templateIds)
  mkdirSync(outDir, { recursive: true })
  const files = []
  for (const it of items) {
    const file = join(outDir, `${it.id}.svg`)
    writeFileSync(file, it.svg, 'utf-8')
    files.push({
      id: it.id,
      chart_type: it.chartType,
      kind: it.kind,
      title: it.title,
      file: `${it.id}.svg`,
      bytes: Buffer.byteLength(it.svg, 'utf-8'),
      sha256: sha256(it.svg),
      id_prefix: it.idPrefix,
      warnings: it.warnings,
    })
  }
  const manifest = {
    generated_at: new Date().toISOString(),
    batch: detail.batch || '',
    source: '前端生产生成器（src/utils/smilGraphic.js + smilTemplates.js）——与页内预览同源',
    templates: files,
    warnings,
  }
  writeFileSync(join(outDir, 'graphics-manifest.json'), JSON.stringify(manifest, null, 2), 'utf-8')
  return manifest
}

function main() {
  const args = parseArgs(process.argv)
  const outRoot = resolve(args.out || join(FRONTEND, '..', '..', 'output', 'graphics'))
  const results = []
  const errors = []

  if (args.detail) {
    const detailPath = resolve(args.detail)
    try {
      const detail = readDetail(detailPath)
      const batchDir = join(outRoot, detail.batch || 'batch')
      const m = renderOne(detail, batchDir, args.templates)
      results.push({ batch: detail.batch, dir: batchDir, templates: m.templates.length })
    } catch (e) {
      errors.push(`${args.detail}: ${e.message}`)
    }
  } else if (args.batchesDir) {
    const base = resolve(args.batchesDir)
    if (!existsSync(base)) {
      errors.push(`批次目录不存在：${base}`)
    } else {
      for (const name of readdirSync(base)) {
        const dir = join(base, name)
        if (!existsSync(join(dir, 'findings.json'))) continue
        let detail = null
        try {
          detail = detailFromBatchDir(dir)
        } catch (e) {
          errors.push(`${name}: ${e.message}`)
          continue
        }
        if (!detail) continue
        const batchDir = join(outRoot, name)
        const m = renderOne(detail, batchDir, args.templates)
        results.push({ batch: name, dir: batchDir, templates: m.templates.length })
      }
    }
  } else {
    errors.push('必须给 --detail 或 --batches-dir')
  }

  const summary = {
    out_root: outRoot,
    available_templates: TEMPLATES.map((t) => ({ id: t.id, kind: t.kind, title: t.title })),
    rendered: results,
    errors,
  }
  console.log(JSON.stringify(summary, null, 2))
  process.exit(errors.length ? 1 : 0)
}

main()
