/**
 * 结果集不变式断言 helper（automation-common-standards.md §3.2.3a R5）。
 *
 * 客户端数据交互（筛选/搜索/排序/tab，操作时不发网络请求）必须断言「操作后可见结果集」
 * 的不变式——每个可见行都满足条件 + 至少 1 行（防 vacuous）——而不是只验控件存在或单条
 * fixture 的存在/消失。spec 里调用本文件的 helper 即满足 close-gate 的 R5 检测信号。
 */
import { expect, type Page, type Locator } from '@playwright/test'

/** 当前列表 IndexTable 的可见数据行（不含表头；Polaris 把数据行渲染在 tbody）。 */
export function visibleRows(page: Page): Locator {
  return page.getByRole('table').locator('tbody tr')
}

/** 一行内所有单元格的纯文本（已 trim）。 */
export async function rowCellTexts(row: Locator): Promise<string[]> {
  const cells = row.locator('td')
  const n = await cells.count()
  const out: string[] = []
  for (let i = 0; i < n; i++) out.push((await cells.nth(i).innerText()).trim())
  return out
}

/**
 * R5 正向不变式：当前可见行数 ≥ minRows（默认 1，防 vacuous），且**每个可见行**都满足
 * predicate。predicate 收到该行「规整后整行文本」与行 Locator，返回是否满足。
 */
export async function expectEveryVisibleRowMatches(
  page: Page,
  predicate: (rowText: string, row: Locator) => boolean | Promise<boolean>,
  label: string,
  opts: { minRows?: number } = {},
): Promise<void> {
  const minRows = opts.minRows ?? 1
  const rows = visibleRows(page)
  const n = await rows.count()
  expect(n, `${label}: 可见结果 ≥ ${minRows}（防 vacuous）`).toBeGreaterThanOrEqual(minRows)
  for (let i = 0; i < n; i++) {
    const row = rows.nth(i)
    const text = (await row.innerText()).replace(/\s+/g, ' ').trim()
    const ok = await predicate(text, row)
    expect(ok, `${label}: 第 ${i + 1}/${n} 行不满足条件 → "${text.slice(0, 90)}"`).toBe(true)
  }
}

/** 已知的 location type 列文案集合（用于在不依赖列序号的前提下定位 Type 单元格）。 */
const LOCATION_TYPE_LABELS = ['Warehouse', 'Retail store', 'Donation center']

/** 从一行里取出 Type 列的文案（按 type 文案集合精确匹配某个单元格，避免依赖列下标）。 */
export async function rowTypeLabel(row: Locator): Promise<string | null> {
  const cells = await rowCellTexts(row)
  return cells.find((c) => LOCATION_TYPE_LABELS.includes(c)) ?? null
}
