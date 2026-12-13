/**
 * Lighthouse global setup.
 *
 * Three responsibilities:
 *   1. Refuse to run with `E2E_MODE=local` — Vite dev metrics are misleading
 *      and would poison the trend. Force preview (production build) mode.
 *   2. **Auth bootstrap** — re-use `tests/e2e/.auth-state.json` as
 *      storageState. If missing or stale (older than 5 min, matching e2e's
 *      TTL), refresh it by spawning a no-op e2e Playwright run that triggers
 *      e2e's own globalSetup. Subprocess isolation avoids the
 *      "Requiring @playwright/test second time" error you hit if you import
 *      e2e's globalSetup directly across two separate playwright installs.
 *   3. **Service preflight** — log the resolved base URL and probe every
 *      page in `pages.ts`. If the SSR server isn't running, or a path 5xx's,
 *      fail fast (saves the ~2-minute round of audits we'd otherwise burn).
 */
import { execSync } from 'node:child_process'
import * as fs from 'node:fs'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'
import { E2E_BASE_URL } from '../../../e2e/env.js'
import { PAGES } from '../pages.js'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const E2E_DIR = path.resolve(__dirname, '../../../e2e')
const AUTH_STATE = path.join(E2E_DIR, '.auth-state.json')
/** Match e2e's globalSetup TTL — keeps the two packages on the same refresh cadence. */
const AUTH_TTL_MS = 5 * 60 * 1000

export default async function globalSetup(): Promise<void> {
  // ---- 0. Pin the report timestamp ----------------------------------------
  // Playwright recycles workers between failed tests in `default` mode, which
  // re-imports the spec module. Pinning the report TS here (and exporting via
  // env) keeps every reload writing into the same `reports/<ts>.{md,json}`.
  if (!process.env.LH_REPORT_TS) {
    process.env.LH_REPORT_TS = new Date().toISOString().replace(/[:.]/g, '-')
  }

  // ---- 1. Mode guard -------------------------------------------------------
  const mode = (process.env.E2E_MODE ?? 'preview').trim().toLowerCase()
  if (mode === 'local') {
    throw new Error(
      [
        '[lighthouse] refusing to run with E2E_MODE=local.',
        'Lighthouse must measure the production build (preview mode), otherwise',
        'LCP/TBT numbers reflect Vite dev overhead, not the shipped app.',
        'Unset E2E_MODE or set E2E_MODE=preview.',
      ].join(' '),
    )
  }

  // ---- 2. Auth bootstrap ---------------------------------------------------
  await ensureFreshAuthState()

  // ---- 3. Preflight URL probe ---------------------------------------------
  const baseUrl = E2E_BASE_URL.endsWith('/') ? E2E_BASE_URL.slice(0, -1) : E2E_BASE_URL
  const origin = baseUrl.replace(/\/os$/, '')

  console.log(`[lighthouse] resolved base origin: ${origin}`)
  console.log(`[lighthouse] auditing ${PAGES.length} page(s):`)

  const failures: string[] = []
  for (const page of PAGES) {
    const url = `${origin}${page.path}`
    try {
      const ctrl = new AbortController()
      const timer = setTimeout(() => ctrl.abort(), 5_000)
      const res = await fetch(url, { method: 'GET', redirect: 'manual', signal: ctrl.signal })
      clearTimeout(timer)
      const ok = res.status >= 200 && res.status < 400
      const flag = ok ? '✓' : '✗'
      console.log(`  ${flag} ${page.name.padEnd(20)} ${res.status}  ${url}`)
      if (!ok) failures.push(`${page.name}: ${res.status} on ${url}`)
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      console.log(`  ✗ ${page.name.padEnd(20)} ERR   ${url} — ${msg}`)
      failures.push(`${page.name}: ${msg} (${url})`)
    }
  }

  if (failures.length > 0) {
    throw new Error(
      [
        `[lighthouse] preflight failed for ${failures.length} page(s):`,
        ...failures.map((f) => `  - ${f}`),
        `Make sure the frontend preview server is running on ${origin} before audit.`,
      ].join('\n'),
    )
  }
}

async function ensureFreshAuthState(): Promise<void> {
  let needsRefresh = !fs.existsSync(AUTH_STATE)
  if (!needsRefresh) {
    const age = Date.now() - fs.statSync(AUTH_STATE).mtimeMs
    needsRefresh = age > AUTH_TTL_MS
    if (needsRefresh) {
      console.log(`[lighthouse] auth state stale (${Math.round(age / 1000)}s old) — refreshing`)
    } else {
      console.log(`[lighthouse] auth state fresh (${Math.round(age / 1000)}s old) — reusing`)
      return
    }
  } else {
    console.log('[lighthouse] auth state missing — bootstrapping via e2e')
  }

  // Subprocess: run e2e's playwright with a grep that never matches, so its
  // globalSetup runs (refreshing the auth state) but no real tests execute.
  // Subprocess isolation prevents the dual-playwright "second time" error.
  console.log(`[lighthouse] running e2e auth bootstrap in ${E2E_DIR}…`)
  try {
    execSync('npx playwright test --grep __lighthouse_auth_bootstrap_no_match__', {
      cwd: E2E_DIR,
      stdio: 'inherit',
      timeout: 5 * 60 * 1000,
    })
  } catch (err) {
    // Playwright exits non-zero when no tests match (--grep filters everything out),
    // even though globalSetup ran successfully. We tolerate that — what matters is
    // whether the auth state file was written.
    if (!fs.existsSync(AUTH_STATE)) {
      throw new Error(
        `[lighthouse] e2e auth bootstrap failed and ${AUTH_STATE} is still missing.\n${err instanceof Error ? err.message : String(err)}`,
      )
    }
  }

  if (!fs.existsSync(AUTH_STATE)) {
    throw new Error(`[lighthouse] e2e bootstrap completed but ${AUTH_STATE} not found`)
  }
}
