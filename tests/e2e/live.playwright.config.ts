import { defineConfig, devices } from '@playwright/test'

/**
 * Playwright config for **already-deployed** environments (staging / preview / prod-like).
 *
 * When to use: the subject under test is a deployed frontend, not a local dev
 * server. The default `playwright.config.ts` starts a local `webServer`; that
 * 需要被测站点已在运行；本配置不负责启动它。
 * anywhere else.
 *
 * Differences from `playwright.config.ts` (only these three):
 *   1. no webServer (we test a remote target)
 *   2. baseURL comes from APP_TARGET_URL / APP_BASE_URL
 *   3. globalSetup points at scripts/live-global-setup.ts (login + generic
 *      readiness signal, no product-specific selectors)
 *
 * Usage:
 *   set -a && source qa.env && set +a
 *   npx playwright test --config=live.playwright.config.ts
 *
 * Credentials come from env only — never write them into this file.
 */
const BASE =
  process.env.APP_TARGET_URL ||
  process.env.APP_BASE_URL ||
  'http://localhost:3000' // 占位：接入项目必须用 env 覆盖成真实部署地址

export default defineConfig({
  // 接入项目按需收窄到自己 feature 的目录，如 './specs/<feature>'
  testDir: process.env.APP_SPEC_DIR || './specs',
  timeout: 90_000,
  expect: { timeout: 8_000 },
  // APP_SKIP_LOGIN=1 skips automated login and reuses APP_AUTH_STATE — needed
  // when the identity provider forbids form login (e.g. Google SSO only) and
  // the state has to be imported once by hand.
  globalSetup: process.env.APP_SKIP_LOGIN ? undefined : './scripts/live-global-setup.ts',
  fullyParallel: false,
  retries: 0,
  // list = 控制台逐行；html = 生成 playwright-report/index.html（open:'never' 不自动开浏览器，适合 headless/CI）
  // 看报告：npx playwright show-report
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: BASE,
    storageState: process.env.APP_AUTH_STATE || '.auth-state.json',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    video: 'retain-on-failure',
  },
  // 无 webServer —— 测已部署环境，不起本地 server
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        // 关掉浏览器端 CORS 检查：前端与数据接口不同域时，Playwright 的干净
        // chromium 会拦掉所有 XHR（Access to XMLHttpRequest ... blocked by CORS
        // policy），表现为「表格永远空」，极易被误判成产品缺陷。
        // 这是**测试工具层的绕过**，不代表产品 CORS 配置有问题。若前后端同域，
        // 可以删掉这两项以保持更真实的浏览器行为。
        launchOptions: {
          args: ['--disable-web-security', '--disable-site-isolation-trials'],
        },
      },
    },
  ],
})
