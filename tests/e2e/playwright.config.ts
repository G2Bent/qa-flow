import { defineConfig, devices } from '@playwright/test'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'
import { E2E_BASE_URL } from './env.js'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

/**
 * 被测前端如何启动，由环境变量决定，本 kit 不假设你的仓库结构：
 *
 *   E2E_WEB_SERVER_CMD   启动被测站点的命令（如 `npm run dev`）。留空 = 不启动，
 *                        直接对 E2E_BASE_URL 跑（服务已在跑、或在 CI 里另行拉起时用这种）。
 *   E2E_WEB_SERVER_CWD  该命令的工作目录，默认本目录。
 *   E2E_BASE_URL        被测站点地址（webServer 就绪探测与 baseURL 都用它）。
 *   E2E_SKIP_WEBSERVER  设为 true 时强制忽略上面的命令。
 */
const webServerCommand = process.env.E2E_WEB_SERVER_CMD?.trim() || ''
const webServerCwd = process.env.E2E_WEB_SERVER_CWD?.trim() || __dirname
const webServerUrl = E2E_BASE_URL

const skipWebServer =
  process.env.E2E_SKIP_WEBSERVER === 'true' || webServerCommand === ''

// 默认让 Playwright 按机器 CPU 数决定 worker（M1 Pro 10 核 ≈ 5 worker），
// 但容器化 e2e 在 16 GB 宿主机上跑会因为 Chromium × 5 + Go build + bun
// build 内存峰值同时叠加 OOM 整机。entrypoint.sh 显式 export
// E2E_WORKERS=2 把容器化场景的 worker 压到 2。本地直接 `npx playwright
// test` 不受影响（env 不设 → undefined → 用 Playwright 默认）。
const explicitWorkers = process.env.E2E_WORKERS
  ? Number(process.env.E2E_WORKERS)
  : undefined

export default defineConfig({
  testDir: './specs',
  timeout: 90_000,
  ...(explicitWorkers ? { workers: explicitWorkers } : {}),
  expect: {
    timeout: 5_000,
  },
  globalSetup: './scripts/global-setup.ts',
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: E2E_BASE_URL,
    storageState: '.auth-state.json',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  // 只有配置了启动命令且未显式 skip 时才暴露 webServer block。Playwright 看到
  // 没有 webServer 就完全不管 server 生命周期，直接对 baseURL 跑 spec。
  ...(skipWebServer
    ? {}
    : {
        webServer: {
          command: webServerCommand,
          cwd: webServerCwd,
          url: webServerUrl,
          // 本地直接 `npx playwright test` 时 reuse 已经在跑的 dev/preview
          // server；没有就 spawn。
          reuseExistingServer: true,
          timeout: 120_000,
        },
      }),
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
      },
    },
  ],
})
