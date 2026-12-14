/**
 * 统一的环境解析层。**所有外部地址、账号、令牌只从这里出**，spec / helper /
 * 脚本都不应自己读 process.env 或猜测端口。
 *
 * 配置来源优先级（高 → 低）：
 *   1. 进程环境变量（CI 注入、命令行 `KEY=value npm test`）
 *   2. 仓库根的 qa.env（由 scripts/qa.sh 加载；本模块也补读一次，方便直接跑 Playwright）
 *   3. 这里写死的通用默认值（只在本地开发有意义）
 *
 * 没有任何一项从被测仓库的文件里反推 —— 换项目只改 qa.env，不改代码。
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '../..')

/** 读取 qa.env（bash 语法）里尚未由进程环境提供的键。 */
function loadQaEnv(): void {
  const file = process.env.QA_ENV?.trim() || path.join(repoRoot, 'qa.env')
  if (!fs.existsSync(file)) return
  for (const raw of fs.readFileSync(file, 'utf8').split('\n')) {
    const line = raw.trim()
    if (!line || line.startsWith('#')) continue
    const eq = line.indexOf('=')
    if (eq <= 0) continue
    const key = line.slice(0, eq).trim()
    if (process.env[key] !== undefined) continue
    let value = line.slice(eq + 1).trim()
    if (
      (value.startsWith("'") && value.endsWith("'")) ||
      (value.startsWith('"') && value.endsWith('"'))
    ) {
      value = value.slice(1, -1)
    }
    process.env[key] = value
  }
}
loadQaEnv()

const str = (key: string, fallback = ''): string =>
  (process.env[key] ?? '').trim() || fallback
const num = (key: string, fallback: number): number => {
  const v = Number(str(key))
  return Number.isFinite(v) && v > 0 ? v : fallback
}

/** local | preview | remote —— 仅用于日志与可选逻辑分支，不改变地址来源。 */
export const E2E_MODE = str('E2E_MODE', 'local')

const LOCAL = 'http://localhost:3000'

// ---------------------------------------------------------------------------
// 被测站点
// ---------------------------------------------------------------------------

/** 被测站点基准地址（Playwright baseURL、webServer 探活都用它）。 */
export const E2E_BASE_URL: string = str('E2E_BASE_URL', str('APP_BASE_URL', LOCAL))

/** dev server（与 preview 分开展示时用；默认同 E2E_BASE_URL）。 */
export const FRONTEND_DEV_URL: string = str('FRONTEND_DEV_URL', E2E_BASE_URL)

/** 生产构建 / preview server。 */
export const FRONTEND_PREVIEW_URL: string = str('FRONTEND_PREVIEW_URL', E2E_BASE_URL)

/** 登录路径（拼到 baseURL 上）。 */
export const APP_LOGIN_PATH: string = str('APP_LOGIN_PATH', '/login')

// ---------------------------------------------------------------------------
// 接口
// ---------------------------------------------------------------------------

/**
 * GraphQL 端点。解析顺序：显式 GRAPHQL_URL → 本地约定 `${E2E_BASE_URL}${GRAPHQL_BFF_PATH}`
 * → 网关兜底 GRAPHQL_FALLBACK_URL。spec 直接用它，不要自己拼路径。
 */
export const GRAPHQL_URL: string = (() => {
  const explicit = str('GRAPHQL_URL')
  if (explicit) return explicit
  const bffPath = str('GRAPHQL_BFF_PATH', '/graphql')
  const local = `${E2E_BASE_URL.replace(/\/$/, '')}${bffPath}`
  return local || str('GRAPHQL_FALLBACK_URL')
})()

/** 后端 REST / 其他端点（用于接口探测）。 */
export const BACKEND_API_URL: string = str('BACKEND_API_URL', 'http://localhost:8080')

/** 远程托管环境（可选，用于对照探测）。 */
export const HOSTED_BASE_URL: string = str('HOSTED_BASE_URL')
export const HOSTED_LOGIN_URL: string = str('HOSTED_LOGIN_URL')
export const HOSTED_REMOTE_GRAPHQL_BASE_URL: string = str('HOSTED_REMOTE_GRAPHQL_BASE_URL')

// ---------------------------------------------------------------------------
// 账号与令牌
// ---------------------------------------------------------------------------

export interface TestAccount {
  username: string
  password: string
}

/** 登录账号：环境变量优先；缺失时返回 null（调用方决定是否报错）。 */
export function resolveTestAccount(): TestAccount | null {
  const username = str('APP_USERNAME') || str('SSO_USERNAME')
  const password = str('APP_PASSWORD') || str('SSO_PASSWORD')
  if (!username || !password) return null
  return { username, password }
}

/** 组织 / 租户 ID（多租户系统的接口探测常用）。 */
export const ORG_ID: string = str('ORG_ID')

/** 服务令牌（后端 → 第三方 / 内部 API）。 */
export const API_TOKEN: string = str('API_TOKEN')

// ---------------------------------------------------------------------------
// SSO / 网关：为直连 GraphQL 探测铸一个真实用户 JWT
// ---------------------------------------------------------------------------
//
// 有些后端在 GraphQL 前面挂了网关，只认用户 JWT 而不认服务令牌。这时
// page.request 直发的 GraphQL 探测必须用与浏览器登录同一账号铸出的 token
// （见 resolveTestAccount）。不需要网关的项目留空即可，getAccessToken 不会被调用。

/** OAuth2 / OIDC 的 token 端点（ROPC password grant）。 */
export const SSO_TOKEN_ENDPOINT: string = str('SSO_TOKEN_ENDPOINT')

/** 该 grant 的 client_id。 */
export const SSO_CLIENT_ID: string = str('SSO_CLIENT_ID')

export const SSO_USERNAME: string = str('SSO_USERNAME')
export const SSO_PASSWORD: string = str('SSO_PASSWORD')

let _accessTokenCache: { token: string; exp: number } | null = null

/**
 * 取（并缓存）一个真实用户 JWT，用于直连 GraphQL 探测的 `Authorization: Bearer …`。
 * 不要用 {@link API_TOKEN} 顶替 —— 网关会拒。
 */
export async function getAccessToken(): Promise<string> {
  const now = Date.now() / 1000
  if (_accessTokenCache && now < _accessTokenCache.exp - 60) {
    return _accessTokenCache.token
  }
  if (!SSO_TOKEN_ENDPOINT || !SSO_CLIENT_ID) {
    throw new Error(
      'getAccessToken: SSO_TOKEN_ENDPOINT / SSO_CLIENT_ID 未配置。' +
        '如果你的后端不需要用户 JWT，请不要在探测里调用本函数。',
    )
  }
  const account = resolveTestAccount()
  const username = SSO_USERNAME || account?.username || ''
  const password = SSO_PASSWORD || account?.password || ''
  if (!username || !password) {
    throw new Error(
      'getAccessToken: 缺少账号。请在 qa.env 里设置 APP_USERNAME / APP_PASSWORD 或 SSO_USERNAME / SSO_PASSWORD。',
    )
  }

  const resp = await fetch(SSO_TOKEN_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'password',
      client_id: SSO_CLIENT_ID,
      username,
      password,
      scope: 'openid',
    }),
  })
  if (!resp.ok) {
    throw new Error(`getAccessToken: token 端点返回 ${resp.status} ${resp.statusText}`)
  }
  const body = (await resp.json()) as { access_token: string; expires_in?: number }
  _accessTokenCache = { token: body.access_token, exp: now + (body.expires_in ?? 300) }
  return body.access_token
}

// ---------------------------------------------------------------------------
// 其它运行参数
// ---------------------------------------------------------------------------

/** Playwright worker 数（容器 / CI 里压到 1–2 防 OOM）。0 = 交给 Playwright 决定。 */
export const E2E_WORKERS = num('E2E_WORKERS', 0)

/** 登录态过期阈值（分钟）。 */
export const AUTH_STATE_MAX_AGE_MIN = num('AUTH_STATE_MAX_AGE_MIN', 720)

/** 接口自动化产物目录名（tests/integration/<HTTPRUNNER_DIR>）。 */
export const HTTPRUNNER_DIR = str('HTTPRUNNER_DIR', 'adapter')

// ---------------------------------------------------------------------------
// Browser / locale matrix
// ---------------------------------------------------------------------------

/**
 * Engines this run covers (`QA_BROWSERS=chromium,firefox,webkit`). Playwright ships
 * all three engines; `msedge` and `chrome` drive the locally installed Edge / Chrome
 * through `channel` and are therefore opt-in — they need the real browser present.
 *
 * Default is chromium alone: a matrix multiplies the wall clock by its size, so it
 * has to be a deliberate choice, not something a default drags in.
 */
export const E2E_BROWSERS: string[] = str('QA_BROWSERS', 'chromium')
  .split(',')
  .map((b) => b.trim())
  .filter(Boolean)

/** Locales this run covers (`QA_LOCALES=en-US,zh-CN`). Empty = the product default only. */
export const E2E_LOCALES: string[] = str('QA_LOCALES', '')
  .split(',')
  .map((l) => l.trim())
  .filter(Boolean)

/**
 * The locale the product ships by default. Pinned on every context so a suite does not
 * silently inherit the machine's locale: the same spec would otherwise pass on a zh-CN
 * laptop and fail on en-US CI, which is a test defect, not a product one.
 */
export const E2E_DEFAULT_LOCALE: string = str('QA_DEFAULT_LOCALE', 'zh-CN')

/** The locale matrix: the product default (empty) first, then each declared locale. */
export const E2E_LOCALE_MATRIX: string[] = ['', ...E2E_LOCALES.filter((l) => l !== '')]
