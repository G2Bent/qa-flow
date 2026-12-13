import { defineConfig } from '@playwright/test'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'
import { E2E_BASE_URL } from '../../e2e/env.js'

/**
 * Lighthouse perf config.
 *
 * - Reuses the e2e-package webServer (preview build only) and storageState.
 * - Single worker, serial — Lighthouse audits hold the CDP port (9222), and
 *   parallelism would invalidate the metrics anyway (concurrent CPU contention).
 * - Each test gets a long timeout; default Playwright 30s would fail mid-audit.
 */
const __dirname = path.dirname(fileURLToPath(import.meta.url))
const E2E_AUTH_STATE = path.resolve(__dirname, '../../e2e/.auth-state.json')

export default defineConfig({
  testDir: './specs',
  // 3 runs * ~30s + boot/teardown — give plenty of headroom and let
  // env-bound runs (cold BFF, slower CI) succeed without flaking.
  timeout: 8 * 60 * 1000,
  expect: { timeout: 5_000 },
  globalSetup: './scripts/global-setup.ts',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: E2E_BASE_URL,
    storageState: E2E_AUTH_STATE,
    // Lighthouse drives Chromium via CDP — must launch with the debugging port.
    launchOptions: {
      args: ['--remote-debugging-port=9222'],
    },
    trace: 'off',
    screenshot: 'off',
    video: 'off',
  },
  // 性能测量要求生产构建（dev server 的耗时不可信）。启动命令与目录由环境变量给：
  //   LH_WEB_SERVER_CMD / LH_WEB_SERVER_CWD；留空则不启动，直接测已在跑的服务。
  ...(process.env.LH_WEB_SERVER_CMD?.trim()
    ? {
        webServer: {
          command: process.env.LH_WEB_SERVER_CMD.trim(),
          cwd: process.env.LH_WEB_SERVER_CWD?.trim() || path.resolve(__dirname, '../../..'),
          url: E2E_BASE_URL,
          reuseExistingServer: true,
          timeout: 300_000,
        },
      }
    : {}),
  projects: [
    {
      name: 'lighthouse-desktop',
      use: {},
    },
  ],
})
