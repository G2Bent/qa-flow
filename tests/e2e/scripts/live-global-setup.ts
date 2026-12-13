import { chromium } from '@playwright/test'
import * as path from 'path'

/**
 * Login global-setup for **already-deployed** environments (staging / preview / prod-like).
 *
 * Use it together with `live.playwright.config.ts`. It does exactly one thing:
 * SSO-login to a deployed target and persist the auth state.
 *
 * Difference from `scripts/global-setup.ts` (why this file exists):
 *   - the default setup assumes a local dev stack (seed discovery, HTTPRunner
 *     env generation, product shell selectors);
 *   - this one only needs "we are back on the app domain + network idle + we
 *     have cookies", so it works against any deployed frontend.
 *
 * Project-configurable via env:
 *   APP_BASE_URL / APP_TARGET_URL   target (no hardcoding)
 *   APP_USERNAME / APP_PASSWORD    credentials (never in source)
 *   APP_AUTH_RETURN_RE             regex the post-login URL must match
 *   APP_SSO_URL_RE                 regex that identifies an SSO/login page
 *   APP_USERNAME_SELECTOR / APP_PASSWORD_SELECTOR / APP_SUBMIT_SELECTOR
 */

const AUTH = path.resolve(process.cwd(), '.auth-state.json')
const BASE = process.env.APP_BASE_URL || 'http://localhost:3000'
const TARGET = process.env.APP_TARGET_URL || BASE

const SSO_RE = new RegExp(
  process.env.APP_SSO_URL_RE?.trim() || 'openid-connect|keycloak|/auth/|login|signin|sso',
  'i',
)

const USERNAME_SELECTOR =
  process.env.APP_USERNAME_SELECTOR?.trim() ||
  'input[type="email"], input[name="username"], #username'
const PASSWORD_SELECTOR =
  process.env.APP_PASSWORD_SELECTOR?.trim() ||
  'input[type="password"], input[name="password"], #password'
const SUBMIT_SELECTOR =
  process.env.APP_SUBMIT_SELECTOR?.trim() ||
  'button[type="submit"], input[type="submit"], #kc-login'

// 登录成功后期望回到的域名（正则）。默认从 BASE 推断 host，可用 APP_AUTH_RETURN_RE 覆盖。
const RETURN_RE = process.env.APP_AUTH_RETURN_RE
  ? new RegExp(process.env.APP_AUTH_RETURN_RE)
  : (() => {
      try {
        const h = new URL(BASE).hostname.replace(/^[^.]+\./, '') // 取主域
        return new RegExp(h.replace(/\./g, '\\.'))
      } catch {
        return /localhost/
      }
    })()

export default async function globalSetup() {
  const user = process.env.APP_USERNAME
  const pass = process.env.APP_PASSWORD
  if (!user || !pass) {
    throw new Error('APP_USERNAME / APP_PASSWORD 未设置 —— 先 `set -a && source qa.env && set +a`')
  }

  const browser = await chromium.launch()
  const ctx = await browser.newContext()
  const page = await ctx.newPage()

  console.log('[live-setup] navigating to target…')
  await page.goto(TARGET, { waitUntil: 'domcontentloaded', timeout: 60_000 })

  // SSO 跳转常由前端 JS 触发：domcontentloaded 时还停在应用域，立刻判 URL 会误判「已登录」，
  // 存下未登录的 state（这是「登录成功但整轮 UI 全挂」的经典根因）。
  await page.waitForURL(SSO_RE, { timeout: 15_000 }).catch(() => {})

  if (SSO_RE.test(page.url())) {
    console.log('[live-setup] SSO login page, filling credentials…')
    await page.fill(USERNAME_SELECTOR, user).catch(() => {})
    // 部分 SSO 分两步（先邮箱 → Next → 密码）
    const pwd = page.locator(PASSWORD_SELECTOR)
    if (!(await pwd.first().isVisible().catch(() => false))) {
      await page
        .click(`${SUBMIT_SELECTOR}, button:has-text("Next"), button:has-text("Continue")`)
        .catch(() => {})
      await page.waitForTimeout(2_000)
    }
    await page.fill(PASSWORD_SELECTOR, pass).catch(() => {})
    await page.click(SUBMIT_SELECTOR).catch(() => {})
  } else {
    console.log('[live-setup] no SSO redirect (already authed or direct)')
  }

  // 通用就绪：回到应用域名（非 SSO 页）+ 网络静默
  await page.waitForURL(RETURN_RE, { timeout: 60_000 }).catch(() => {})
  await page.waitForLoadState('networkidle', { timeout: 60_000 }).catch(() => {})

  // 子应用可能持有独立 OAuth client：会话就绪后再访问一次目标页，让其静默授权完成。
  await page.goto(TARGET, { waitUntil: 'domcontentloaded', timeout: 60_000 }).catch(() => {})
  await page.waitForLoadState('networkidle', { timeout: 60_000 }).catch(() => {})
  if (SSO_RE.test(page.url())) {
    console.log('[live-setup] ⚠️ 二次授权仍停在 SSO 页 —— 登录未完成，state 不可信')
  }

  const cookies = (await ctx.storageState()).cookies?.length ?? 0
  console.log(`[live-setup] post-login url=${page.url()} cookies=${cookies}`)
  if (cookies === 0) {
    await browser.close()
    throw new Error('[live-setup] 登录后无 cookie —— 认证失败（检查凭证 / SSO 流程 / selector）')
  }
  await ctx.storageState({ path: AUTH })
  console.log('[live-setup] auth state saved →', AUTH)
  await browser.close()
}