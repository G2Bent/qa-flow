/**
 * Seed Discovery — 通用发现引擎
 *
 * 按 `requirements.ts` 的声明，去真实环境里翻页扫描，为每个 key 选一条真实数据，
 * 结果写入 `seeds/current.json`（已被 gitignore）。spec 通过 `loader.ts` 的
 * `seed(key)` 消费 —— 用例里永远不出现真实 ID。
 *
 * 用法：
 *   cd tests/e2e && npx tsx seeds/discover.ts
 *
 * 相关环境变量（写在 qa.env）：
 *   GRAPHQL_URL      接口地址（默认取 env.ts 的解析结果）
 *   AUTH_STATE       Playwright 登录态文件，用于带 cookie 请求（默认 .auth-state.json）
 *   SEED_PAGES       最多翻几页（默认 5）
 *   SEED_PAGE_SIZE   每页条数（默认 20）
 *   SEED_OUT         输出路径（默认 seeds/current.json）
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'
import { pickList, requirements, type SeedRecord, type SeedSnapshot } from './requirements.js'
import { GRAPHQL_URL, ORG_ID, getAccessToken } from '../env.js'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const OUTPUT_PATH = process.env.SEED_OUT?.trim() || path.join(__dirname, 'current.json')
const MAX_PAGES = Number(process.env.SEED_PAGES) || 5
const PAGE_SIZE = Number(process.env.SEED_PAGE_SIZE) || 20
const AUTH_STATE = process.env.AUTH_STATE?.trim() || '.auth-state.json'

/** 从 Playwright 的 storageState 里拼出 Cookie 头。 */
function cookieHeaderFromState(file: string): string | null {
  if (!fs.existsSync(file)) return null
  try {
    const state = JSON.parse(fs.readFileSync(file, 'utf8')) as {
      cookies?: Array<{ name: string; value: string }>
    }
    if (!state.cookies?.length) return null
    return state.cookies.map(c => `${c.name}=${c.value}`).join('; ')
  } catch {
    return null
  }
}

/**
 * 认证头。顺序：服务令牌 → 用户 JWT → 浏览器 cookie。
 * 换了后端鉴权方式时，只改这一个函数。
 */
async function resolveAuthHeaders(): Promise<Record<string, string>> {
  const headers: Record<string, string> = {}
  if (ORG_ID) headers['X-ORG-ID'] = ORG_ID
  try {
    const token = await getAccessToken()
    headers['Authorization'] = `Bearer ${token}`
  } catch {
    const cookie = cookieHeaderFromState(path.resolve(__dirname, '..', AUTH_STATE))
    if (cookie) headers['Cookie'] = cookie
  }
  return headers
}

async function gqlFetch(
  query: string,
  variables: Record<string, unknown>,
  headers: Record<string, string>,
): Promise<Record<string, unknown>> {
  const resp = await fetch(GRAPHQL_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers },
    body: JSON.stringify({ query, variables }),
  })
  if (!resp.ok) {
    throw new Error(`GraphQL ${resp.status} ${resp.statusText} — ${GRAPHQL_URL}`)
  }
  const body = (await resp.json()) as Record<string, unknown>
  if (body.errors) {
    throw new Error(`GraphQL errors: ${JSON.stringify(body.errors)}`)
  }
  return body
}

async function discover(): Promise<SeedSnapshot> {
  const headers = await resolveAuthHeaders()
  const matched: Record<string, SeedRecord | null> = {}
  const unmatched: string[] = []
  let scanned = 0

  // 同一条 gql 可能被多个 requirement 共用，按查询串缓存扫描结果，避免重复翻页。
  const cache = new Map<string, Array<Record<string, unknown>>>()

  for (const req of requirements) {
    const cacheKey = `${req.gql}|${JSON.stringify(req.variables ?? {})}`
    let pool = cache.get(cacheKey)
    if (!pool) {
      pool = []
      for (let page = 1; page <= MAX_PAGES; page++) {
        const body = await gqlFetch(
          req.gql,
          { ...(req.variables ?? {}), page, limit: PAGE_SIZE },
          headers,
        )
        const items = pickList(body, req.dataPath)
        if (items.length === 0) break
        pool.push(...items)
      }
      scanned += pool.length
      cache.set(cacheKey, pool)
    }

    const hit = pool.find(item => {
      try {
        return req.match(item)
      } catch {
        return false
      }
    })
    if (hit) {
      matched[req.key] = { ...hit, seedKey: req.key }
      console.log(`  [seed] ${req.key} -> ${String(hit.id ?? hit.name ?? '(matched)')}`)
    } else {
      matched[req.key] = null
      unmatched.push(req.key)
      console.warn(`  [seed] UNMATCHED: ${req.key} — ${req.label}`)
    }
  }

  if (unmatched.length === 0) {
    console.log(`[seed] 全部命中（扫描 ${scanned} 条）`)
  }

  return {
    discoveredAt: new Date().toISOString(),
    apiUrl: GRAPHQL_URL,
    seeds: matched,
    unmatched,
  }
}

if (requirements.length === 0) {
  console.log('[seed] requirements 为空，跳过（先在 seeds/requirements.ts 声明你的测试数据需求）')
  process.exit(0)
}

const snapshot = await discover()
fs.mkdirSync(path.dirname(OUTPUT_PATH), { recursive: true })
fs.writeFileSync(OUTPUT_PATH, JSON.stringify(snapshot, null, 2) + '\n')
console.log(
  `[seed] 快照写入 ${OUTPUT_PATH}（${Object.keys(snapshot.seeds).length} 个 key，${snapshot.unmatched.length} 个未命中）`,
)

const requiredMissing = snapshot.unmatched.filter(
  key => requirements.find(r => r.key === key)?.required,
)
if (requiredMissing.length > 0) {
  console.error(`[seed] REQUIRED seed 缺失：${requiredMissing.join(', ')}`)
  process.exit(1)
}