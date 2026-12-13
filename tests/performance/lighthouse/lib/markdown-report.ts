/**
 * Render the run summary as a single Markdown file under `reports/`.
 * One file per `npm run audit` invocation, named by ISO timestamp.
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'
import type { AggregatedMetrics } from './aggregate.js'
import type { Thresholds } from '../thresholds.js'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const REPORTS_DIR = path.resolve(__dirname, '../reports')

/**
 * Per-metric gate result. Kept JSON-serializable (no function fields) so
 * the accumulator can survive Playwright worker recycling between tests
 * by round-tripping through `reports/<ts>.json`. Use `metricFormatters` /
 * `metricLabels` at render time to look up presentation.
 */
export interface MetricGate {
  metric: keyof Thresholds
  /** Aggregated median observed in this run. */
  median: number
  /** Threshold used to gate. */
  threshold: number
  /** Whether median ≤ threshold. */
  passed: boolean
}

export interface PageResult {
  name: string
  path: string
  metrics: AggregatedMetrics
  /** Per-metric gate results — every gated metric appears here. */
  gates: MetricGate[]
  /** True iff every gate passed. */
  passed: boolean
  /** If the audit threw before metrics were captured. */
  error?: string
}

export interface ReportMeta {
  baseUrl: string
  runs: number
  mode: string
}

const fmtMs = (v: number): string => (Number.isFinite(v) ? `${Math.round(v)}ms` : 'n/a')
const fmtScore = (v: number): string => (Number.isFinite(v) ? `${Math.round(v)}` : 'n/a')
const fmtCls = (v: number): string => (Number.isFinite(v) ? v.toFixed(3) : 'n/a')

function tableRow(
  label: string,
  stats: { median: number; mean: number; min: number; max: number; runs: number[] },
  fmt: (v: number) => string,
  gate?: MetricGate,
): string {
  const gateCol = gate
    ? `${gate.passed ? '✅' : '❌'} ≤ ${metricFormatters[gate.metric](gate.threshold)}`
    : '—'
  return `| ${label} | ${fmt(stats.median)} | ${fmt(stats.mean)} | ${fmt(stats.min)} | ${fmt(stats.max)} | ${stats.runs.map(fmt).join(', ')} | ${gateCol} |`
}

export function writeReport(timestamp: string, pages: PageResult[], meta: ReportMeta): string {
  if (!fs.existsSync(REPORTS_DIR)) fs.mkdirSync(REPORTS_DIR, { recursive: true })
  const filePath = path.join(REPORTS_DIR, `${timestamp}.md`)

  // Strip trailing `/` and base path suffix so we can rebuild a clean
  // `<origin><path>` for each page (path already starts with `/os/...`).
  const baseUrlNoSlash = meta.baseUrl.endsWith('/') ? meta.baseUrl.slice(0, -1) : meta.baseUrl
  const origin = baseUrlNoSlash.replace(/\/os$/, '')
  const fullUrl = (path: string): string => `${origin}${path}`

  const lines: string[] = []
  lines.push(`# Lighthouse 性能报告`)
  lines.push('')
  lines.push(`- 生成时间：\`${new Date().toISOString()}\``)
  lines.push(`- 运行模式：\`${meta.mode}\``)
  lines.push(`- Base URL：\`${meta.baseUrl}\``)
  lines.push(`- 每页运行次数：${meta.runs}`)
  lines.push(`- 阈值断言基准：median`)
  lines.push('')

  // ---- Threshold legend ----
  lines.push('## 监控指标与阈值')
  lines.push('')
  lines.push('| 指标 | 阈值 | 说明 |')
  lines.push('| --- | --- | --- |')
  lines.push('| LCP | ≤ 2500ms | Largest Contentful Paint，Web Vitals "Good" 边界 |')
  lines.push('| INP（TBT 代理） | ≤ 200ms | INP 需要真实交互，合成审计测不到；Web Vitals 官方推荐用 TBT 作为实验室代理，相同 200ms 阈值 |')
  lines.push('| CLS | ≤ 0.1 | Cumulative Layout Shift，Web Vitals "Good" 边界 |')
  lines.push('')
  lines.push('单页可在 `pages.ts` 的 `thresholds` 字段单独覆盖。')
  lines.push('')

  // ---- Overview ----
  lines.push('## 概览')
  lines.push('')
  lines.push('| 页面 | LCP (median) | INP·TBT (median) | CLS (median) | 总结果 |')
  lines.push('| --- | --- | --- | --- | --- |')
  for (const p of pages) {
    if (p.error) {
      lines.push(`| \`${p.name}\` | — | — | — | ⚠️ ERROR |`)
      continue
    }
    const lcpGate = p.gates.find((g) => g.metric === 'lcp')
    const tbtGate = p.gates.find((g) => g.metric === 'tbt')
    const clsGate = p.gates.find((g) => g.metric === 'cls')
    const cell = (g: MetricGate | undefined): string =>
      g ? `${g.passed ? '✅' : '❌'} ${metricFormatters[g.metric](g.median)}` : '—'
    const verdict = p.passed ? '✅ PASS' : '❌ FAIL'
    lines.push(`| \`${p.name}\` | ${cell(lcpGate)} | ${cell(tbtGate)} | ${cell(clsGate)} | ${verdict} |`)
  }
  lines.push('')

  // ---- Per-page detail ----
  for (const p of pages) {
    lines.push(`## \`${p.name}\``)
    lines.push('')
    lines.push(`- 访问 URL：[${fullUrl(p.path)}](${fullUrl(p.path)})`)
    lines.push(`- 路径：\`${p.path}\``)
    if (p.error) {
      lines.push(`- 状态：⚠️ ERROR — ${p.error}`)
      lines.push('')
      continue
    }
    lines.push(`- 总结果：${p.passed ? '✅ PASS' : '❌ FAIL'}`)
    lines.push('')
    lines.push('| 指标 | median | mean | min | max | 各次运行 | 门禁 |')
    lines.push('| --- | --- | --- | --- | --- | --- | --- |')

    const gateFor = (key: keyof Thresholds): MetricGate | undefined =>
      p.gates.find((g) => g.metric === key)

    lines.push(tableRow('Performance score', p.metrics.performance, fmtScore))
    lines.push(tableRow('LCP', p.metrics.lcp, fmtMs, gateFor('lcp')))
    lines.push(tableRow('FCP', p.metrics.fcp, fmtMs))
    lines.push(tableRow('TBT (INP 实验室代理)', p.metrics.tbt, fmtMs, gateFor('tbt')))
    lines.push(tableRow('TTI', p.metrics.tti, fmtMs))
    lines.push(tableRow('Speed Index', p.metrics.speedIndex, fmtMs))
    lines.push(tableRow('CLS', p.metrics.cls, fmtCls, gateFor('cls')))
    lines.push('')
  }

  fs.writeFileSync(filePath, lines.join('\n'))
  return filePath
}

/** Helper for callers — build the standard formatter map for the three gated metrics. */
export const metricFormatters: Record<keyof Thresholds, (v: number) => string> = {
  lcp: fmtMs,
  tbt: fmtMs,
  cls: fmtCls,
}

/** Display labels for gate output (console + report). */
export const metricLabels: Record<keyof Thresholds, string> = {
  lcp: 'LCP',
  tbt: 'INP·TBT',
  cls: 'CLS',
}

// ---------------------------------------------------------------------------
// JSON-backed accumulator
//
// Playwright recycles workers between tests in `default` mode (each failed
// test triggers a fresh worker), which re-imports the spec module and drops
// any module-level state. Persisting the accumulated PageResult[] to disk
// keyed on a stable `LH_REPORT_TS` (set in global-setup.ts) lets every
// subsequent test merge its own row into the previously-written set.
// ---------------------------------------------------------------------------

function accumulatorPath(timestamp: string): string {
  return path.join(REPORTS_DIR, `${timestamp}.json`)
}

export function loadAccumulator(timestamp: string): PageResult[] {
  const p = accumulatorPath(timestamp)
  if (!fs.existsSync(p)) return []
  try {
    return JSON.parse(fs.readFileSync(p, 'utf8')) as PageResult[]
  } catch {
    return []
  }
}

/** Merge `result` into the on-disk accumulator (dedupe by `name`) and persist. */
export function persistResult(timestamp: string, result: PageResult): PageResult[] {
  if (!fs.existsSync(REPORTS_DIR)) fs.mkdirSync(REPORTS_DIR, { recursive: true })
  const prior = loadAccumulator(timestamp)
  const merged = [...prior.filter((r) => r.name !== result.name), result]
  fs.writeFileSync(accumulatorPath(timestamp), JSON.stringify(merged, null, 2))
  return merged
}
