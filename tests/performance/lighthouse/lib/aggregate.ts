/**
 * Aggregate N Lighthouse runs into per-metric stats (median, mean, min, max,
 * raw runs). Median is what gates the threshold check; mean/min/max are
 * captured for context (run-to-run variance is real).
 */

export interface RunMetrics {
  /** Lighthouse Performance category score, 0-100 (rounded). */
  performance: number
  /** Largest Contentful Paint, milliseconds. */
  lcp: number
  /** First Contentful Paint, milliseconds. */
  fcp: number
  /** Total Blocking Time, milliseconds. */
  tbt: number
  /** Cumulative Layout Shift, unitless. */
  cls: number
  /** Speed Index, milliseconds. */
  speedIndex: number
  /** Time to Interactive, milliseconds. */
  tti: number
}

export interface MetricStats {
  median: number
  mean: number
  min: number
  max: number
  /** Raw values, in run order. */
  runs: number[]
}

export interface AggregatedMetrics {
  performance: MetricStats
  lcp: MetricStats
  fcp: MetricStats
  tbt: MetricStats
  cls: MetricStats
  speedIndex: MetricStats
  tti: MetricStats
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 === 1
    ? sorted[mid]
    : (sorted[mid - 1] + sorted[mid]) / 2
}

function mean(values: number[]): number {
  return values.reduce((sum, v) => sum + v, 0) / values.length
}

function statsFor(values: number[]): MetricStats {
  return {
    median: median(values),
    mean: mean(values),
    min: Math.min(...values),
    max: Math.max(...values),
    runs: values,
  }
}

export function aggregate(runs: RunMetrics[]): AggregatedMetrics {
  return {
    performance: statsFor(runs.map((r) => r.performance)),
    lcp: statsFor(runs.map((r) => r.lcp)),
    fcp: statsFor(runs.map((r) => r.fcp)),
    tbt: statsFor(runs.map((r) => r.tbt)),
    cls: statsFor(runs.map((r) => r.cls)),
    speedIndex: statsFor(runs.map((r) => r.speedIndex)),
    tti: statsFor(runs.map((r) => r.tti)),
  }
}

/** Pull the metrics we care about out of a Lighthouse Result (LHR). */
export function extractMetrics(lhr: unknown): RunMetrics {
  const r = lhr as {
    categories: { performance?: { score: number | null } }
    audits: Record<string, { numericValue?: number }>
  }
  const numeric = (id: string): number => r.audits[id]?.numericValue ?? Number.NaN
  return {
    performance: Math.round((r.categories.performance?.score ?? 0) * 100),
    lcp: numeric('largest-contentful-paint'),
    fcp: numeric('first-contentful-paint'),
    tbt: numeric('total-blocking-time'),
    cls: numeric('cumulative-layout-shift'),
    speedIndex: numeric('speed-index'),
    tti: numeric('interactive'),
  }
}
