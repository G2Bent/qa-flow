/**
 * Helpers for console-error assertions in Playwright specs.
 *
 * Why this exists
 * ---------------
 * Many specs assert "no JS error in console" as a smoke / robustness check.
 * The naive form
 *
 *     page.on('console', (msg) => { if (msg.type() === 'error') errors.push(msg.text()) })
 *     expect(errors.length).toBe(0)
 *
 * fails on every page because of *third-party noise* that is unrelated to the
 * product:
 *
 *   - `<i18n-cdn>/.../latest.json?v=1` 404 — i18n CDN missing in the test env
 *   - "Chrome's Built-In AI features (LanguageDetector)" — browser-side advisory
 *   - `[Auth SDK]: Get organization from server` — informational log mistakenly
 *      typed as `error` by the auth-sdk-client lib
 *   - PostHog telemetry failures
 *   - generic `Failed to load resource: ... 404` for CDN-served assets
 *
 * `trackFirstPartyConsoleErrors(page)` filters these noise patterns out and
 * returns only the messages that warrant a regression alert.
 *
 * Add new third-party noise patterns here as they appear — keep them tightly
 * scoped (use the source / message phrase) so we don't accidentally swallow
 * a real product error.
 */
import type { Page } from '@playwright/test'

/** Patterns that match the console.error message text. */
const MESSAGE_NOISE_PATTERNS: RegExp[] = [
  // i18n CDN — the test env doesn't host the i18n bundle, every page logs 404
  /i18n\..*\.json/i,
  // Chrome built-in advisory (browser feature, not a product issue)
  /Chrome.*Built[- ]?In AI/i,
  // Auth SDK informational logs (mistakenly typed as `error` by the lib)
  /\[Auth SDK\]/i,
  /\[Auth\]\s+skip apply Shopify overrides/i,
  // PostHog telemetry — product-analytics layer, not the feature under test
  /PostHog/i,
  // OpenReplay session-replay tracker (same analytics class as PostHog). Its
  // "one tracker instance has been initialised already" double-init warning is
  // an intermittent init race in the analytics layer, NOT a functional error.
  // Scoped tightly to the OpenReplay lib name so we don't swallow product errors.
  /OpenReplay/i,
  // Generic resource-load failures that the browser reports without a URL
  // in the message text — we cross-check the source URL against the patterns
  // below in MessageHandler. Keep this loose so the noise check still kicks in
  // when the URL probe also matches.
  /^Failed to load resource:\s*the server responded with a status of \d+\b/i,
]

/** Patterns that match the source URL of the console event (msg.location().url). */
const URL_NOISE_PATTERNS: RegExp[] = [
  // Third-party CDN / analytics origins — anything coming out of these is noise.
  // Extend per project with E2E_URL_NOISE_RE (comma-separated regexes).
  /\.posthog\.com/i,
  /posthog/i,
  /\/(sso|auth|login)\//i,
  /www\.recaptcha\.net/i,
  /doubleclick\.net/i,
  /googletagmanager/i,
  /googleapis\.com/i,
  // Static auth + CDN routes inside our own SSR build that are known to 404
  // in testing env (i18n bundles, analytics shims, etc.)
  /\.json\?v\d/i,
]

function isNoise(message: string, sourceUrl: string): boolean {
  if (MESSAGE_NOISE_PATTERNS.some((p) => p.test(message))) {
    // For "Failed to load resource: ... 404" we need a corroborating URL
    // pattern so we don't accidentally swallow product 4xx surfaces. If the
    // message itself is a specific product/lib log, message-only match is
    // enough.
    if (/^Failed to load resource:/i.test(message)) {
      return URL_NOISE_PATTERNS.some((p) => p.test(sourceUrl))
    }
    return true
  }
  if (URL_NOISE_PATTERNS.some((p) => p.test(sourceUrl))) {
    return true
  }
  return false
}

/**
 * Start tracking first-party (product) console errors on `page`. Returns the
 * mutable array; assert `.length === 0` (or whatever bound makes sense) at the
 * end of the test.
 *
 * The returned array only contains errors that did NOT match the third-party
 * noise allowlist. Useful for "page renders without product-side JS errors"
 * smoke assertions.
 */
export function trackFirstPartyConsoleErrors(page: Page): string[] {
  const errors: string[] = []
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return
    const text = msg.text()
    const sourceUrl = msg.location()?.url ?? ''
    if (isNoise(text, sourceUrl)) return
    errors.push(`${text} | source=${sourceUrl}`)
  })
  return errors
}

/**
 * For tests that need to inspect ALL console errors (including noise) but
 * still want a separate "first-party only" view — same idea, but returns both.
 */
export function trackConsoleErrors(page: Page): {
  all: string[]
  firstParty: string[]
} {
  const all: string[] = []
  const firstParty: string[] = []
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return
    const text = msg.text()
    const sourceUrl = msg.location()?.url ?? ''
    const decorated = `${text} | source=${sourceUrl}`
    all.push(decorated)
    if (!isNoise(text, sourceUrl)) firstParty.push(decorated)
  })
  return { all, firstParty }
}
