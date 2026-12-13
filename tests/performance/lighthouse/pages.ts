/**
 * Lighthouse audit page registry — aggregator.
 *
 * Pages are organized per-feature in sibling files `pages.<feature>.ts`,
 * each exporting a `PAGES: PageDef[]` constant. This file imports them
 * statically (no dynamic globbing — feature additions are explicit code
 * changes a reviewer can see in the diff) and exposes:
 *
 *   - `ALL_PAGES`: every registered page across every feature.
 *   - `PAGES`: filtered by `LH_FEATURE` env var. `scripts/qa.sh execution`
 *     sets `LH_FEATURE=<feature_slug>` so a feature-scoped QA run only
 *     audits its own pages. Unset → audit everything.
 *
 * Adding a new feature:
 *   1. Create `pages.<feature>.ts` exporting `PAGES: PageDef[]`, each entry
 *      tagged with `feature: '<feature>'`.
 *   2. Add 2 lines below: an import + a spread into `ALL_PAGES`.
 *   3. (Optional) update `tests/performance/lighthouse/README.md` examples.
 *
 * Standard reference: `.agents/skills/qa-skill/references/core/performance-monitoring.md`.
 */
import type { Thresholds } from './thresholds.js'
// 模板态：仓库不带任何页面登记。接入项目按下方「Adding a new feature」
// 为自己的 feature 建 pages.<feature>.ts，并在此 import + 展开进 ALL_PAGES。

export interface PageDef {
  /**
   * Feature slug owning this page — must match the directory used by
   * `scripts/qa.sh enter <feature> ...` (e.g. `checkout`).
   * Used by `LH_FEATURE` filtering and by close-gate to confirm a feature
   * has at least one registered page.
   */
  feature: string
  /** Stable identifier — used in report tables and filenames. */
  name: string
  /** Path relative to E2E_BASE_URL. */
  path: string
  /** Per-page threshold overrides. Falls back to `defaultThresholds`. */
  thresholds?: Partial<Thresholds>
}

export const ALL_PAGES: PageDef[] = [
  // 🌱 接入项目在此展开各 feature 的页面，如：...ORDER_PAGES,
]

const featureFilter = process.env.LH_FEATURE?.trim()

export const PAGES: PageDef[] = featureFilter
  ? ALL_PAGES.filter((p) => p.feature === featureFilter)
  : ALL_PAGES
