/**
 * Seed Discovery — 加载器
 *
 * spec 通过这里取「当前环境的真实数据」，而不是写死 ID。
 *
 *   import { seed, hasSeed } from '../seeds/loader.js'
 *   const item = seed('sample-active')
 *
 * 解析顺序：
 *   1. catalog（`tests/qa/test-data/seeds/catalog.json`，可入库的兜底真值）
 *      · 顶层字段 = 基准视图
 *      · envs.<env> = 其他环境覆盖（只放有差异的字段）
 *   2. current.json（discover.ts 刚扫出来的 live 快照，不入库）
 *
 * 两者都没有则抛错。catalog 存在的意义：环境不可达 / 扫不到时，用例仍可跑，
 * 但报告里应注明本轮用的是 catalog 值而非 live 值。
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'
import type { SeedRecord, SeedSnapshot } from './requirements.js'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const REPO_ROOT = path.resolve(__dirname, '../../..')
const SNAPSHOT_PATH = process.env.SEED_OUT?.trim() || path.join(__dirname, 'current.json')
const CATALOG_PATH =
  process.env.SEED_CATALOG?.trim() ||
  path.join(REPO_ROOT, 'tests/qa/test-data/seeds/catalog.json')

let _snapshot: SeedSnapshot | null = null
let _catalog: Record<string, SeedRecord> | null = null

/** 当前测试环境：从 QA_ENV 推断，默认 testing。 */
export function currentEnv(): string {
  return process.env.QA_ENV || 'testing'
}

function loadCatalog(): Record<string, SeedRecord> {
  if (_catalog) return _catalog
  _catalog = {}
  if (!fs.existsSync(CATALOG_PATH)) return _catalog
  const doc = JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8')) as {
    seeds?: SeedRecord[]
  }
  for (const s of doc.seeds ?? []) {
    if (s.seedKey) _catalog[s.seedKey] = s
  }
  return _catalog
}

/** 仅普通对象走递归合并；数组 / 标量 / null 由 override 整体替换。 */
function isPlainObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

/**
 * 深合并：envs[env] 只放与基准有差异的字段，未覆盖字段递归继承。
 * 浅合并 `{...base, ...override}` 会把整个嵌套对象替换掉，是「错值」的常见来源。
 * 数组按整体替换。
 */
function deepMerge<T>(base: T, override: unknown): T {
  if (!isPlainObject(base) || !isPlainObject(override)) return override as T
  const out: Record<string, unknown> = { ...base }
  for (const [k, v] of Object.entries(override)) {
    out[k] = k in base ? deepMerge((base as Record<string, unknown>)[k], v) : v
  }
  return out as T
}

/**
 * 解析 catalog seed：基准视图 + envs[env] 深合并。
 * 非基准环境若没填 envs[env]，**显式报错** —— 绝不静默回退基准值。
 */
function resolveCatalogSeed(raw: SeedRecord, env: string): SeedRecord {
  const { envs, ...base } = raw
  if (env === 'testing') return base as SeedRecord
  const override = envs?.[env]
  if (!override) {
    throw new Error(
      `[seed-loader] seed "${raw.seedKey}": 环境 "${env}" 的数据尚未提供。` +
        `请为它跑 seeds/discover.ts 后把真值补进 catalog 的 envs.${env}。`,
    )
  }
  return deepMerge(base as SeedRecord, override)
}

function loadSnapshot(): SeedSnapshot | null {
  if (_snapshot) return _snapshot
  if (!fs.existsSync(SNAPSHOT_PATH)) return null
  _snapshot = JSON.parse(fs.readFileSync(SNAPSHOT_PATH, 'utf8')) as SeedSnapshot
  return _snapshot
}

/** 该 key 在当前环境能否解析到数据（catalog 或 current.json）。 */
export function hasSeed(key: string): boolean {
  if (loadCatalog()[key] != null) return true
  const snapshot = loadSnapshot()
  return !!snapshot && snapshot.seeds[key] != null
}

/** 取该 key 的数据：catalog（按环境解析）优先，回退 current.json，都没有则抛错。 */
export function seed(key: string): SeedRecord {
  const env = currentEnv()
  const raw = loadCatalog()[key]
  if (raw) return resolveCatalogSeed(raw, env)

  const snapshot = loadSnapshot()
  if (!snapshot) {
    throw new Error(
      `[seed-loader] seed "${key}" 不在 catalog（环境 "${env}"），也没有 current.json。` +
        `请把它加进 catalog，或先跑 "npx tsx seeds/discover.ts"。`,
    )
  }
  const item = snapshot.seeds[key]
  if (!item) {
    throw new Error(
      `[seed-loader] 环境 "${env}" 下没有 key "${key}" 的数据。` +
        `条件用例请先用 hasSeed() 守卫。`,
    )
  }
  return item
}

/** 该 seed 的人类可读语义（catalog 的 notes）。无则 null。 */
export function semantic(key: string): { seedKey: string; notes: string } | null {
  const raw = loadCatalog()[key]
  if (!raw || !raw.notes) return null
  return { seedKey: key, notes: raw.notes }
}

/** live 快照的元信息（current.json）。 */
export function snapshotMeta(): { discoveredAt: string; apiUrl: string; unmatched: string[] } | null {
  const snapshot = loadSnapshot()
  if (!snapshot) return null
  return {
    discoveredAt: snapshot.discoveredAt,
    apiUrl: snapshot.apiUrl,
    unmatched: snapshot.unmatched,
  }
}