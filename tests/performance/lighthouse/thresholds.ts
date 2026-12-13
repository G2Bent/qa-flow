/**
 * Performance thresholds — assertions are made against the **median** of N runs.
 * Pages can override individual thresholds in `pages.ts`.
 *
 * Three Web Vitals gates are enforced:
 *
 *   - **LCP** ≤ 2500ms — Largest Contentful Paint, "Good" boundary.
 *   - **TBT** ≤ 200ms  — Total Blocking Time, used as the **lab proxy for INP**.
 *                        INP requires real user interaction events and cannot
 *                        be measured by synthetic Lighthouse runs without
 *                        scripted clicks. Web Vitals docs explicitly recommend
 *                        TBT as the lab-side equivalent (correlates closely
 *                        with field INP on the same threshold).
 *   - **CLS** ≤ 0.1    — Cumulative Layout Shift, "Good" boundary.
 *
 * If you need stricter or looser values for a specific page (heavy report
 * pages, etc.), override in `pages.ts` via `PageDef.thresholds`.
 */
export interface Thresholds {
  /** Largest Contentful Paint, milliseconds. Web Vitals "Good" ≤ 2500ms. */
  lcp: number
  /**
   * Total Blocking Time, milliseconds. Used as the lab proxy for INP — INP
   * itself isn't measurable in synthetic audits (no real interactions).
   * Web Vitals "Good" boundary for both INP and its TBT lab proxy is 200ms.
   */
  tbt: number
  /** Cumulative Layout Shift, unitless. Web Vitals "Good" ≤ 0.1. */
  cls: number
}

export const defaultThresholds: Thresholds = {
  lcp: 2500,
  tbt: 200,
  cls: 0.1,
}
