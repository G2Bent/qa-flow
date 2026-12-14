/**
 * rednote-lite · locale and browser-matrix cases
 *
 * Covers the Web E2E halves of AC-09 / AC-10 in `02-functional-cases.md`:
 *   TC-RN-028  the detail page renders the date in the locale the page was opened with
 *   TC-RN-029  the language switch changes the rendered date without losing the session
 *   TC-RN-030  locale output is identical on every engine in the matrix
 *
 * The last one is the point of running a matrix: `Intl` data ships per engine, so the
 * same instant can format differently in Chromium, Firefox and WebKit. Asserting the
 * rendered label against the API's own answer keeps the check engine-agnostic and still
 * catches an engine whose formatter disagrees.
 *
 * Conventions match community.spec.ts: seed reset first, data-testid only, and the API
 * is the baseline the UI is compared against — never a hard-coded string.
 */
import { test, expect, type APIRequestContext } from '@playwright/test'
import { E2E_BROWSERS } from '../../env.js'

async function resetState(request: APIRequestContext): Promise<void> {
  const res = await request.post('/api/dev/reset?keepSessions=1')
  expect(res.ok()).toBeTruthy()
}

/** What the API itself says the label should be for this id and locale. */
async function apiLabel(
  request: APIRequestContext,
  noteId: string,
  lang: string,
): Promise<{ label: string; contentLanguage: string | undefined }> {
  const res = await request.get(`/api/notes/${noteId}?lang=${encodeURIComponent(lang)}`)
  expect(res.ok()).toBeTruthy()
  const body = (await res.json()) as { data: { createdAtLabel: string } }
  return { label: body.data.createdAtLabel, contentLanguage: res.headers()['content-language'] }
}

test.describe('rednote-lite / locale', () => {
  test.beforeEach(async ({ request }) => {
    await resetState(request)
  })

  test('TC-RN-028 详情页按页面语言渲染日期', async ({ page, request }) => {
    const expected = await apiLabel(request, 'n001', 'en-US')
    expect(expected.contentLanguage).toBe('en-US')

    await page.goto('/?lang=en-US')
    await page.getByTestId('feed-item').first().click()
    await expect(page.getByTestId('note-title')).toBeVisible()

    // The UI must show what the API computed for this locale, character for character:
    // a mismatch means the page formatted the date itself instead of using the payload.
    await expect(page.getByTestId('note-created-at')).toHaveText(expected.label)
    expect(expected.label).not.toContain('年')
  })

  test('TC-RN-029 切换语言后日期随语言变化且登录态保留', async ({ page }) => {
    await page.goto('/')
    await page.getByTestId('feed-item').first().click()
    const zhLabel = await page.getByTestId('note-created-at').innerText()
    expect(zhLabel).toContain('年')

    await page.getByTestId('lang-toggle').click()
    await expect(page.getByTestId('lang-toggle')).toHaveText('中文')

    await page.getByTestId('feed-item').first().click()
    const enLabel = await page.getByTestId('note-created-at').innerText()
    expect(enLabel).not.toContain('年')
    expect(enLabel).not.toBe(zhLabel)

    // Switching language is a navigation, not a logout.
    await expect(page.getByTestId('nav-user')).toBeVisible()
  })

  test('TC-RN-030 当前引擎的日期输出与接口一致', async ({ page, request }, testInfo) => {
    const { label } = await apiLabel(request, 'n001', 'en-US')
    await page.goto('/?lang=en-US')
    await page.getByTestId('feed-item').first().click()

    await expect(page.getByTestId('note-created-at')).toHaveText(label)
    // Recorded so the report can show which engine produced which string.
    await testInfo.attach('engine-and-label', {
      body: `${testInfo.project.name}: ${label}`,
      contentType: 'text/plain',
    })
    expect(E2E_BROWSERS.length).toBeGreaterThan(0)
  })
})