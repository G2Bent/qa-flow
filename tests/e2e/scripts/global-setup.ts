/**
 * Global setup: log in once with the QA test account and persist the browser
 * state so every spec reuses one session instead of re-authenticating.
 *
 * Everything product-specific is configuration, not code:
 *
 *   APP_USERNAME / APP_PASSWORD      test account (required)
 *   APP_READY_SELECTOR               selector proving the app shell mounted
 *                                    (default: body)
 *   APP_LOGIN_PATH                   path of the login page when the app does
 *                                    not redirect on its own (default: '')
 *   APP_USERNAME_SELECTOR            default: input[type=email],
 *                                    input[name=username], #username
 *   APP_PASSWORD_SELECTOR            default: input[type=password],
 *                                    input[name=password], #password
 *   APP_SUBMIT_SELECTOR              default: button[type=submit],
 *                                    input[type=submit], #kc-login
 *   APP_SSO_URL_RE                   regex that identifies "still on the
 *                                    identity provider" (default: login|sso|
 *                                    auth|signin|openid|keycloak|sign-in)
 *   AUTH_STATE_MAX_AGE_MIN           reuse window for a saved state (default 5)
 *   E2E_SEED_CMD                     optional command run after login to build a
 *                                    data snapshot (e.g. `npx tsx discover.ts`)
 *   E2E_HTTPRUNNER_ENV_CMD           optional command to regenerate the
 *                                    HTTPRunner env file from that snapshot
 *   APP_AUTH_PROBE                   optional authenticated endpoint, e.g.
 *                                    `/api/auth/me`. Set it when the app shell
 *                                    renders before the token is validated —
 *                                    otherwise "ready" only proves the page
 *                                    painted, not that the session is alive.
 *   APP_AUTH_TOKEN_STORAGE_KEY       localStorage key holding the bearer token
 *                                    for APP_AUTH_PROBE (optional). When set,
 *                                    the probe is sent with `Authorization`.
 *
 * Nothing here may assume a specific product's DOM.
 */
import { chromium, type Page } from '@playwright/test'
import { fileURLToPath } from 'url'
import * as path from 'path'
import * as fs from 'fs'
import { E2E_BASE_URL } from '../env.js'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const AUTH_STATE_PATH = path.join(__dirname, '../.auth-state.json')
const BASE_URL = E2E_BASE_URL

const READY_SELECTOR = process.env.APP_READY_SELECTOR?.trim() || 'body'
const LOGIN_PATH = process.env.APP_LOGIN_PATH?.trim() || ''
const SSO_URL_RE = new RegExp(
  process.env.APP_SSO_URL_RE?.trim() || 'login|sso|auth|signin|openid|keycloak|sign-in',
  'i',
)
const MAX_AGE_MS = Number(process.env.AUTH_STATE_MAX_AGE_MIN ?? 5) * 60 * 1000

function resolveCredentials(): { username: string; password: string } {
  // Credentials only ever come from the environment — never from source.
  const username = process.env.APP_USERNAME?.trim() ?? ''
  const password = process.env.APP_PASSWORD?.trim() ?? ''
  if (!username || !password) {
    throw new Error(
      'APP_USERNAME / APP_PASSWORD 未设置 — 先 `cp qa.env.example qa.env` 填值并 source，凭证绝不硬编码',
    )
  }
  return { username, password }
}

function looksLoggedOut(url: string): boolean {
  return SSO_URL_RE.test(url)
}

const AUTH_PROBE = process.env.APP_AUTH_PROBE?.trim() || ''
const AUTH_TOKEN_KEY = process.env.APP_AUTH_TOKEN_STORAGE_KEY?.trim() || ''

/**
 * 有些应用把「已登录」的判定放在客户端（localStorage 里有 user 就渲染外壳），
 * 令牌过期后页面照样是「就绪」的 —— 只有拿它去打一个受保护的接口才看得出来。
 * 配置了 APP_AUTH_PROBE 时才做这一步；不配置就退化成只看就绪选择器。
 */
async function authProbePasses(page: Page): Promise<boolean> {
  if (!AUTH_PROBE) return true
  const token = AUTH_TOKEN_KEY
    ? await page.evaluate((key) => window.localStorage.getItem(key), AUTH_TOKEN_KEY)
    : ''
  if (AUTH_TOKEN_KEY && !token) {
    console.log('[global-setup] auth probe: no token in storage — will re-login')
    return false
  }
  const res = await page.request.get(
    AUTH_PROBE.startsWith('http') ? AUTH_PROBE : `${BASE_URL}${AUTH_PROBE}`,
    { headers: token ? { Authorization: `Bearer ${token}` } : {} },
  )
  if (!res.ok()) {
    console.log(`[global-setup] auth probe ${AUTH_PROBE} → ${res.status()} — will re-login`)
    return false
  }
  return true
}

async function isAuthStateValid(): Promise<boolean> {
  if (!fs.existsSync(AUTH_STATE_PATH)) return false

  const mtime = fs.statSync(AUTH_STATE_PATH).mtimeMs
  if (Date.now() - mtime > MAX_AGE_MS) {
    console.log('[global-setup] auth state expired — will re-login')
    return false
  }

  try {
    const state = JSON.parse(fs.readFileSync(AUTH_STATE_PATH, 'utf8'))
    const hasCookies = Array.isArray(state.cookies) && state.cookies.length > 0
    const hasOrigins = Array.isArray(state.origins) && state.origins.length > 0
    if (!hasCookies && !hasOrigins) {
      console.log('[global-setup] auth state empty — will re-login')
      return false
    }
  } catch {
    console.log('[global-setup] auth state corrupted — will re-login')
    return false
  }

  // Live validation: an unexpired state file can still be logged out server-side.
  const browser = await chromium.launch()
  try {
    const context = await browser.newContext({ storageState: AUTH_STATE_PATH })
    const page = await context.newPage()
    await page.goto(BASE_URL, { timeout: 30_000 })
    await page.waitForTimeout(1_500)

    if (looksLoggedOut(page.url())) {
      console.log('[global-setup] auth state redirected to SSO — will re-login')
      return false
    }
    try {
      await page.locator(READY_SELECTOR).first().waitFor({ timeout: 15_000 })
    } catch {
      console.log('[global-setup] auth state did not reach a ready app — will re-login')
      return false
    }
    // 就绪 ≠ 已授权：外壳渲染出来之后才轮到令牌被校验
    return await authProbePasses(page)
  } finally {
    await browser.close()
  }
}

async function performLogin(): Promise<void> {
  const { username, password } = resolveCredentials()
  const browser = await chromium.launch()
  const context = await browser.newContext()
  const page = await context.newPage()

  console.log('[global-setup] logging in…')
  await page.goto(LOGIN_PATH ? `${BASE_URL}${LOGIN_PATH}` : BASE_URL, { timeout: 30_000 })

  await page.fill(
    process.env.APP_USERNAME_SELECTOR?.trim() ||
      'input[type="email"], input[name="username"], #username',
    username,
  )
  await page.fill(
    process.env.APP_PASSWORD_SELECTOR?.trim() ||
      'input[type="password"], input[name="password"], #password',
    password,
  )
  await page.click(
    process.env.APP_SUBMIT_SELECTOR?.trim() ||
      'button[type="submit"], input[type="submit"], #kc-login',
  )

  // 不要求登录后发生整页导航：SPA（React/Vue）登录只换渲染树、URL 可以完全不变，
  // 用 waitForURL 会把这类应用全部卡死。改为等「登录后才会出现的就绪选择器」。
  if (looksLoggedOut(page.url())) {
    // 有的实现登录后会跳到身份提供方再跳回；给一次短暂等待的机会
    await page.waitForSelector(READY_SELECTOR, { timeout: 15_000 }).catch(() => undefined)
    if (looksLoggedOut(page.url())) {
      throw new Error(`登录后仍停留在身份提供方：${page.url()}（检查账号或选择器配置）`)
    }
  }
  await page.waitForSelector(READY_SELECTOR, { timeout: 60_000 })
  if (!(await authProbePasses(page))) {
    throw new Error(`登录后 ${AUTH_PROBE} 仍未通过，检查账号是否被禁用或探针路径是否正确`)
  }
  await context.storageState({ path: AUTH_STATE_PATH })
  console.log('[global-setup] auth state saved →', AUTH_STATE_PATH)
  await browser.close()
}

function runOptional(cmdEnv: string, label: string, timeoutMs = 120_000): void {
  const cmd = process.env[cmdEnv]?.trim()
  if (!cmd) {
    console.log(`[global-setup] ${label} skipped (${cmdEnv} 未设置)`)
    return
  }
  const { execSync } = require('child_process') as typeof import('child_process')
  try {
    console.log(`[global-setup] ${label}…`)
    execSync(cmd, {
      cwd: path.join(__dirname, '..'),
      stdio: 'inherit',
      timeout: timeoutMs,
      env: process.env,
    })
  } catch (err) {
    console.warn(`[global-setup] ${label} failed — 依赖数据的 spec 会被 skip`)
    console.warn(err)
  }
}

export default async function globalSetup(): Promise<void> {
  if (!(await isAuthStateValid())) {
    if (fs.existsSync(AUTH_STATE_PATH)) fs.unlinkSync(AUTH_STATE_PATH)
    await performLogin()
  }
  runOptional('E2E_SEED_CMD', 'seed discovery')
  runOptional('E2E_HTTPRUNNER_ENV_CMD', 'HTTPRunner env generation', 60_000)
}