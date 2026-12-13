/**
 * rednote-lite · Web E2E 用例
 *
 * 覆盖 02-functional-cases.md 里 execution_type = Web E2E 的 12 条：
 * TC-RN-001/002/003/004/005/007/008/011/012/013/014/022
 *
 * 约定：
 * - 每条用例开始前打 /api/dev/reset?keepSessions=1 回到种子态，避免用例之间互相污染；
 * - 登录类用例单独把 localStorage 清空，走真实登录表单；
 * - 断言只用 data-testid，不按文案类选择器找元素（文案属于产品可改的自由度）；
 * - 「没有发请求」这类断言必须用 page.on('request') 证明，不用「提示出现」倒推。
 */
import { test, expect, type Page, type APIRequestContext } from '@playwright/test'
import { resolveTestAccount } from '../../env.js'

const account = resolveTestAccount()
if (!account) {
  throw new Error('缺少 APP_USERNAME / APP_PASSWORD：本套用例需要真实登录账号')
}

const SEED_TOTAL = 24
const PAGE_SIZE = 10

async function resetState(request: APIRequestContext): Promise<void> {
  const res = await request.post('/api/dev/reset?keepSessions=1')
  expect(res.ok()).toBeTruthy()
}

/** 清掉本地登录态，回到登录页（用于登录相关用例）。 */
async function clearSession(page: Page): Promise<void> {
  await page.goto('/')
  await page.evaluate(() => window.localStorage.clear())
  await page.reload()
  await expect(page.getByTestId('login-submit')).toBeVisible()
}

async function uiLogin(page: Page, username: string, password: string): Promise<void> {
  await page.getByTestId('login-username').fill(username)
  await page.getByTestId('login-password').fill(password)
  await page.getByTestId('login-submit').click()
}

/** 走接口拿一页，作为 UI 渲染结果的对照基线。 */
async function feedTitles(
  request: APIRequestContext,
  query: string,
): Promise<string[]> {
  const res = await request.get(`/api/feed?${query}`)
  expect(res.ok()).toBeTruthy()
  const body = (await res.json()) as { data: { items: { title: string }[] } }
  return body.data.items.map((n) => n.title)
}

async function uiTitles(page: Page): Promise<string[]> {
  return page.getByTestId('feed-item-title').allInnerTexts()
}

test.describe('rednote-lite / Web E2E', () => {
  test.beforeEach(async ({ page, request }) => {
    await resetState(request)
    await page.goto('/')
    await expect(page.getByTestId('nav-feed')).toBeVisible()
  })

  /* ---------------------------------------------------------------- 认证 */

  test('TC-RN-001 错误密码被拒绝且停留登录页', async ({ page }) => {
    await clearSession(page)
    await uiLogin(page, account.username, 'wrongpass')

    await expect(page.getByTestId('login-error')).toHaveText('用户名或密码错误')
    await expect(page.getByTestId('login-submit')).toBeVisible()
    await expect(page.getByTestId('nav-feed')).toHaveCount(0)

    const token = await page.evaluate(() => window.localStorage.getItem('rednote.token'))
    expect(token).toBeNull()
  })

  test('TC-RN-002 登录成功进入信息流', async ({ page }) => {
    await clearSession(page)
    await uiLogin(page, account.username, account.password)

    await expect(page.getByTestId('nav-feed')).toBeVisible()
    await expect(page.getByTestId('nav-user')).toHaveText('Alice')
    await expect(page.getByTestId('feed-item')).toHaveCount(PAGE_SIZE)
  })

  /* ------------------------------------------------------------ 信息流 */

  test('TC-RN-003 首屏按最新返回 10 条', async ({ page, request }) => {
    const expected = await feedTitles(request, `limit=${PAGE_SIZE}&sort=latest`)

    await expect(page.getByTestId('feed-item')).toHaveCount(PAGE_SIZE)
    const rendered = await uiTitles(page)
    // 顺序也要一致：只比条数会漏掉「前端又按别的字段排了一遍」这种偏差
    expect(rendered).toEqual(expected)

    const first = page.getByTestId('feed-item').first()
    await expect(first).toHaveAttribute('data-note-id', 'n024')
  })

  test('TC-RN-004 加载更多在末尾追加下一页', async ({ page }) => {
    const firstPage = await uiTitles(page)
    expect(firstPage).toHaveLength(PAGE_SIZE)

    await page.getByTestId('feed-more').click()

    await expect(page.getByTestId('feed-item')).toHaveCount(PAGE_SIZE * 2)
    const secondPage = await uiTitles(page)
    expect(secondPage.slice(0, PAGE_SIZE)).toEqual(firstPage)
    // 追加而不是整体重排：前 10 条必须原地不动
    expect(new Set(secondPage).size).toBe(secondPage.length)
  })

  test('TC-RN-005 翻到最后展示没有更多', async ({ page }) => {
    for (let i = 0; i < 6; i += 1) {
      const more = page.getByTestId('feed-more')
      if ((await more.count()) === 0) break
      const before = await page.getByTestId('feed-item').count()
      await more.click()
      // 按钮在最后一页会自己消失，所以等「条数变多」而不是等按钮可见
      await expect
        .poll(async () => page.getByTestId('feed-item').count())
        .toBeGreaterThan(before)
      if ((await page.getByTestId('feed-item').count()) >= SEED_TOTAL) break
    }

    await expect(page.getByTestId('feed-item')).toHaveCount(SEED_TOTAL)
    await expect(page.getByTestId('feed-end')).toBeVisible()
    await expect(page.getByTestId('feed-more')).toHaveCount(0)
  })

  /* -------------------------------------------------------------- 排序 */

  test('TC-RN-007 最新切到最热后列表重排', async ({ page, request }) => {
    const expected = await feedTitles(request, 'limit=10&sort=hottest')
    const beforeFirstId = await page
      .getByTestId('feed-item')
      .first()
      .getAttribute('data-note-id')
    expect(beforeFirstId).toBe('n024')

    await page.getByTestId('feed-sort-hottest').click()

    await expect
      .poll(async () => page.getByTestId('feed-item').first().getAttribute('data-note-id'))
      .not.toBe('n024')
    // 与接口一致，且不等于时间序
    expect(await uiTitles(page)).toEqual(expected)
    expect(expected[0]).not.toBe('n024')
  })

  test('TC-RN-008 最热切回最新恢复时间序', async ({ page, request }) => {
    const latest = await feedTitles(request, 'limit=10&sort=latest')

    await page.getByTestId('feed-sort-hottest').click()
    await expect
      .poll(async () => page.getByTestId('feed-item').first().getAttribute('data-note-id'))
      .not.toBe('n024')

    await page.getByTestId('feed-sort-latest').click()

    await expect
      .poll(async () => page.getByTestId('feed-item').first().getAttribute('data-note-id'))
      .toBe('n024')
    expect(await uiTitles(page)).toEqual(latest)
    // 切回后按钮态也要跟着回来，避免「列表对了但选中态还停在上一个档位」
    await expect(page.getByTestId('feed-sort-latest')).toHaveClass(/active/)
  })

  /* -------------------------------------------------------------- 搜索 */

  test('TC-RN-011 空关键词不发起请求', async ({ page }) => {
    const hits: string[] = []
    page.on('request', (req) => {
      const url = req.url()
      if (url.includes('/api/feed')) hits.push(url)
    })

    await page.getByTestId('feed-search-input').fill('   ')
    await page.getByTestId('feed-search-submit').click()

    await expect(page.getByTestId('feed-error')).toHaveText('请输入搜索关键词')
    // 给事件循环一点时间，避免「其实发了但还没到」被误判为没发
    await page.waitForTimeout(500)
    expect(hits).toEqual([])
  })

  /* -------------------------------------------------------------- 点赞 */

  test('TC-RN-012 点赞后计数 +1', async ({ page }) => {
    await page.getByTestId('feed-item').first().click()
    await expect(page.getByTestId('note-title')).toBeVisible()

    const before = Number(await page.getByTestId('note-like-count').innerText())
    const noteId = 'n024'

    const [response] = await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes(`/api/notes/${noteId}/like`) && res.request().method() === 'POST',
      ),
      page.getByTestId('note-like').click(),
    ])
    const body = (await response.json()) as { data: { liked: boolean; likeCount: number } }

    expect(body.data.liked).toBe(true)
    expect(body.data.likeCount).toBe(before + 1)
    await expect(page.getByTestId('note-like')).toHaveText(/已赞/)
    await expect(page.getByTestId('note-like-count')).toHaveText(String(before + 1))
  })

  test('TC-RN-013 取消点赞后计数 -1', async ({ page }) => {
    await page.getByTestId('feed-item').first().click()
    const before = Number(await page.getByTestId('note-like-count').innerText())

    await page.getByTestId('note-like').click()
    await expect(page.getByTestId('note-like-count')).toHaveText(String(before + 1))

    const [response] = await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes('/like') && res.request().method() === 'POST',
      ),
      page.getByTestId('note-like').click(),
    ])
    const body = (await response.json()) as { data: { liked: boolean; likeCount: number } }

    expect(body.data.liked).toBe(false)
    expect(body.data.likeCount).toBe(before)
    await expect(page.getByTestId('note-like')).toHaveText(/^点赞/)
    await expect(page.getByTestId('note-like-count')).toHaveText(String(before))
  })

  test('TC-RN-014 刷新后点赞态与计数保持', async ({ page, request }) => {
    await page.getByTestId('feed-item').first().click()
    const before = Number(await page.getByTestId('note-like-count').innerText())
    await page.getByTestId('note-like').click()
    await expect(page.getByTestId('note-like-count')).toHaveText(String(before + 1))

    // 该站点没有 URL 路由，刷新会回到信息流（见 01-gap-analysis 的已知限制 G4）。
    // 所以「刷新后仍已赞」按真实可达路径验证：重新进入详情，再看点赞态。
    await page.reload()
    await expect(page.getByTestId('nav-feed')).toBeVisible()
    await page.getByTestId('feed-item').filter({ has: page.getByTestId('feed-item-title') }).first().click()
    await expect(page.getByTestId('note-title')).toBeVisible()
    await expect(page.getByTestId('note-like')).toHaveText(/已赞/)
    await expect(page.getByTestId('note-like-count')).toHaveText(String(before + 1))

    // 前端 state 正确不代表服务端记住了：直接查接口。接口按登录态返回 liked，
    // 所以要带上浏览器里的同一个令牌，匿名请求拿到的是 liked=false。
    const token = await page.evaluate(() => window.localStorage.getItem('rednote.token'))
    expect(token).toBeTruthy()
    const res = await request.get('/api/notes/n024', {
      headers: { Authorization: `Bearer ${token}` },
    })
    const body = (await res.json()) as {
      data: { liked: boolean; likeCount: number }
    }
    expect(body.data.liked).toBe(true)
    expect(body.data.likeCount).toBe(before + 1)
  })

  /* -------------------------------------------------------------- 发布 */

  test('TC-RN-022 前端展示 4 标签的拒绝提示', async ({ page }) => {
    await page.getByTestId('nav-publish').click()
    await expect(page.getByTestId('publish-submit')).toBeVisible()

    await page.getByTestId('publish-title').fill('四个标签')
    await page.getByTestId('publish-content').fill('正文内容足够长，用于验证标签上限提示。')
    await page.getByTestId('publish-tags').fill('美食,旅行,穿搭,数码')
    await page.getByTestId('publish-submit').click()

    await expect(page.getByTestId('publish-error')).toHaveText('标签最多 3 个')
    await expect(page.getByTestId('publish-submit')).toBeVisible()
  })
})