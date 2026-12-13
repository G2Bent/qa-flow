/**
 * Seed Discovery — 需求声明（**这是你要改的文件**）
 *
 * 「seed」= 一批真实存在的测试数据，用例需要它作为前置（例如「一笔已发货的订单」、
 * 「一个已激活的租户」）。每次跑 QA 前用 discover.ts 去真实环境里把它们找出来，
 * 结果写进 current.json，spec 用 loader.ts 的 `seed(key)` 取。
 *
 * 本文件是模板：下面两条 requirement 只是形状示例，请按你的业务替换。
 *
 * 三件事：
 *   1. 类型：`SeedRecord` / `SeedSnapshot` / `SeedRequirement`（loader 与 discover 共用）
 *   2. `requirements` 数组：每个 key 一条，声明怎么查、怎么匹配
 *   3. key 的命名要稳定 —— 用例里写的是 key，不是具体 ID
 *
 * 新增一个 seed：
 *   a) 在 `requirements` 里加一项（key / label / required / gql / dataPath / match）
 *   b) 在 `tests/qa/test-data/seeds/catalog.json` 加同 key 的兜底样本
 *      （环境不可达或扫不到时，loader 用 catalog 的值，保证用例仍可跑）
 */

/** 一条 seed 数据。字段随业务自定义，用索引签名保留灵活性。 */
export type SeedRecord = Record<string, unknown> & {
  /** 稳定 key，与 requirements 里的 key 一致 */
  seedKey: string
  /** 人类可读说明，进报告 */
  notes?: string
  /** 按环境覆盖（只放与基准有差异的字段），键为 QA_ENV 的值 */
  envs?: Record<string, Partial<SeedRecord>>
}

export interface SeedSnapshot {
  discoveredAt: string
  apiUrl: string
  seeds: Record<string, SeedRecord | null>
  unmatched: string[]
}

export interface SeedRequirement {
  /** 用例里引用的稳定 key */
  key: string
  /** 人话说明，写进报告与日志 */
  label: string
  /** true = 找不到就整体失败（exit 1）；false = 警告并继续 */
  required: boolean
  /** GraphQL 查询串。分页变量用 $page / $limit，discover 会自动翻页。 */
  gql: string
  /** 从响应里取出列表的路径，如 'items' / 'data.orders'，默认 'items' */
  dataPath?: string
  /** 固定变量（与 $page / $limit 合并） */
  variables?: Record<string, unknown>
  /** 匹配函数：命中即选中。抛错视为不匹配。 */
  match: (item: Record<string, unknown>) => boolean
}

/**
 * 示例：两条 requirement。
 * 换成你的查询后，把 `match` 里的字段也一起换掉。
 */
export const requirements: SeedRequirement[] = [
  {
    key: 'sample-active',
    label: '一个处于激活状态的实体（示例）',
    required: false,
    dataPath: 'items',
    gql: /* GraphQL */ `
      query SeedItems($page: Int!, $limit: Int!) {
        items(page: $page, limit: $limit) {
          id
          name
          status
        }
      }
    `,
    match: item => item.status === 'active',
  },
  {
    key: 'sample-archived',
    label: '一个已归档的实体（示例）',
    required: false,
    dataPath: 'items',
    gql: /* GraphQL */ `
      query SeedItems($page: Int!, $limit: Int!) {
        items(page: $page, limit: $limit) {
          id
          name
          status
        }
      }
    `,
    match: item => item.status === 'archived',
  },
]

/** 把 GraphQL 响应按 dataPath 取出列表，容错处理缺字段。 */
export function pickList(
  response: Record<string, unknown>,
  dataPath = 'items',
): Array<Record<string, unknown>> {
  const root = (response.data ?? response) as Record<string, unknown>
  const node = dataPath.split('.').reduce<unknown>((acc, seg) => {
    if (acc && typeof acc === 'object') return (acc as Record<string, unknown>)[seg]
    return undefined
  }, root)
  return Array.isArray(node) ? (node as Array<Record<string, unknown>>) : []
}