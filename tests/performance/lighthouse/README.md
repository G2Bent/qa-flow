# tests/performance/lighthouse

针对被测系统用户可见页面的 Lighthouse 性能监控。每个被监控的页面跑 N 次（默认 3），按 **median** 聚合后断言 **LCP / TBT / CLS** 三个 Web Vitals 门禁，结果写入 `reports/<timestamp>.md`。

> **权威规则在 [`.agents/skills/qa-skill/references/core/performance-monitoring.md`](../../../.agents/skills/qa-skill/references/core/performance-monitoring.md)**。本 README 只覆盖"怎么用"，标准文档冲突时以前者为准。

## 设计决策

- **每个 feature 一份 pages 文件**：`pages.<feature>.ts` 各自维护本 feature 的页面清单，`pages.ts` 是聚合器，通过静态 `import + spread` 串起所有 feature。新增 feature **必须改两个文件**——见下方"添加新 feature"。
- **复用 e2e 登录态**：直接读 `tests/e2e/.auth-state.json` 作为 storageState，不重复实现登录。
- **必须 preview 模式**：`global-setup.ts` 拒绝 `E2E_MODE=local` —— Vite dev 模式的 LCP/TBT 与生产构建差距过大，会污染趋势。
- **断言用 median**：N=3 时单次抖动很大，median 抗冷启离群；mean / min / max / 每次运行都会写进报告。
- **LCP / TBT / CLS 全部是硬阈值**：默认 `LCP ≤ 2500ms` / `TBT ≤ 200ms`（作为 INP 实验室代理）/ `CLS ≤ 0.1`。任一超阈值整页 FAIL；单页可在 [`pages.<feature>.ts`](pages.ts) 通过 `thresholds` 字段 override（需写明理由）。
- **每次运行一份 .md**：报告路径 `reports/<ISO 时间戳>.md`，整个目录已 `.gitignore`，本地查看为主。
- **`LH_FEATURE` 过滤**：QA 流程通过 `LH_FEATURE=<feature_slug>` 环境变量把跑测范围收敛到单 feature。`scripts/qa.sh execution` 会自动注入。

## 文件结构

```
tests/performance/lighthouse/
├── package.json                    # @playwright/test, playwright-lighthouse, lighthouse
├── playwright.config.ts            # 单 worker、串行、preview webServer、CDP 端口 9222
├── pages.ts                        # ★ 聚合器：import + spread 所有 pages.<feature>.ts，按 LH_FEATURE 过滤
├── pages.checkout.ts        # ★ 某 feature 的页面清单
├── pages.<feature>.ts              # ★ 每个新 feature 一份
├── thresholds.ts                   # 默认 LCP / TBT / CLS 阈值
├── lib/
│   ├── aggregate.ts                # median / mean / min / max
│   └── markdown-report.ts          # 渲染 .md 报告
├── scripts/
│   └── global-setup.ts             # 模式校验 + 调用 e2e 的 globalSetup 刷登录态
├── specs/
│   └── pages.spec.ts               # 参数化 spec：每个 page 跑 N 次
└── reports/                        # 输出目录（.gitignore，仅留 .gitkeep）
```

## 跑一次

前置：
- 后端已起好（地址写进 `qa.env` 的 `BACKEND_API_URL` / `GRAPHQL_URL`）
- 前端已起生产构建（或用 `LH_WEB_SERVER_CMD` 让 Playwright 代起；其余 endpoint，不需要 backend proxy 配置）
- `tests/e2e/` 至少跑过一次（5 分钟内）或 `.auth-state.json` 仍有效

```sh
cd tests/performance/lighthouse
npm install
npm run install:browsers      # 第一次需要安装 chromium

# 默认全部 feature × 3 runs
npm run audit

# 收敛到单 feature（QA 流程默认走这条）
LH_FEATURE=checkout npm run audit

# 自定义运行次数（更稳的趋势用 5）
LH_RUNS=5 LH_FEATURE=checkout npm run audit
```

跑完会看到：

```
[feed] run 1/3: LCP=2317ms FCP=1518ms TBT=449ms CLS=0.002 score=84
[feed] 门禁结果：LCP=2317ms ✅ | INP·TBT=449ms ❌ | CLS=0.002 ✅ → FAIL
...
📊 Lighthouse 报告：/.../reports/2026-05-14T02-17-12-531Z.md
```

## 添加新 feature（两步硬要求）

**第 1 步**：新建 `pages.<feature>.ts`，导出 `PAGES: PageDef[]`，每条带 `feature` tag：

```ts
// tests/performance/lighthouse/pages.checkout.ts
import type { PageDef } from './pages.js'

export const PAGES: PageDef[] = [
  { feature: 'checkout', name: 'settings-shipping', path: '/checkout/settings' },
  { feature: 'checkout', name: 'settings-developers', path: '/checkout/dev' },
]
```

**第 2 步**：在 `pages.ts` 加 import + spread 进 `ALL_PAGES`：

```ts
// pages.ts
import { PAGES as CHECKOUT_PAGES } from './pages.checkout.js'
import { PAGES as CHECKOUT_PAGES } from './pages.checkout.js'   // ← 新增 import

export const ALL_PAGES: PageDef[] = [
  ...CHECKOUT_PAGES,
  ...CHECKOUT_PAGES,                                                       // ← 新增 spread
]
```

> ⚠️ **两步都要做**。`scripts/qa.sh can-close` 的 `[CLOSE-GATE-11]` 会校验"文件存在 + 已 import + 已 spread"，少做任何一步都会被拦下。"只建了文件忘了 wire 进 aggregator" 是常见错误，gate 会明确报 `registered but not wired`。

### 在单 feature 加新页面

只改对应的 `pages.<feature>.ts`，加一行 PageDef。例：

```ts
export const PAGES: PageDef[] = [
  { feature: 'checkout', name: 'feed', path: '/feed' },
  { feature: 'checkout', name: 'note-detail', path: `/note/${seed.id}` },
  { feature: 'checkout', name: 'compose',  path: '/compose',
    thresholds: { lcp: 4000 } },              // ← 大批量页面，放宽 LCP；其他保持默认
]
```

## 调整阈值

- **全局默认** ：[`thresholds.ts`](thresholds.ts)
- **单页 override**：在 `pages.<feature>.ts` 的 `PageDef.thresholds` 字段，**必须**在文件顶部加 `// thresholds-override-rationale: <理由>` 注释说明
- **加新指标进门禁**（如 Performance score 总分）：扩展 `Thresholds` 接口 → 在 `pages.spec.ts` 的 `expect()` 链里加断言 → 在标准文档 `performance-monitoring.md` §1 登记

## 报告结构

每次执行生成 `reports/<timestamp>.md`：

- **概览**：每个页面一行，LCP / TBT / CLS median + 是否过阈 + 整体 PASS/FAIL
- **每页详情**：median / mean / min / max / 每次运行原始值，覆盖 Performance score / LCP / FCP / TBT / TTI / Speed Index / CLS
- **错误兜底**：某页 audit throw（auth 过期 / 页面 5xx 等）会以 ⚠️ ERROR 行出现在报告中，其他页不受影响

## 已知约束

- **必须 preview 模式**：dev 模式被 globalSetup 直接拒绝
- **单 worker**：Lighthouse 通过 CDP 占用端口 9222，并发会互相干扰，CPU 抢占会让指标失真
- **测试超时 8 分钟/页**：3 runs × (~30s audit + 导航/启动) + 缓冲，CI 慢节点也够用
- **浏览器版本**：Lighthouse 一定要用 Playwright 自带的 Chromium，请确保跑过 `npm run install:browsers`
- **离群值靠 median 抑制**：N=3 时如果三次都偏慢，是真的慢；如果一两次偏慢、一次正常，median 会按正常那次走——这是有意为之

## 与 close-gate 的关系

`scripts/qa.sh can-close <feature>` 执行 `[CLOSE-GATE-11]` 校验（详见 `performance-monitoring.md` §3.3）：

1. 如果 `pages.<feature>.ts` 不存在 → 报告必须含 `LH_OPT_OUT: <理由>` 标记
2. 如果存在 → 必须**已 import + 已 spread** 进 `pages.ts` 的 `ALL_PAGES`（不允许"建了文件没接进来"）
3. execution 报告必须含 `## §Lighthouse` 段
4. `reports/` 目录里必须有 **< 24h** 且覆盖本 feature 全部页面的 lighthouse 报告产物（不允许手写假章节）

漏任意一条都会拒绝 close-gate。

## 与 e2e 的关系

- 共用 `.auth-state.json`、`env.ts` 里的 `E2E_BASE_URL` / `FRONTEND_PREVIEW_URL`、`seeds/loader.ts` 的 `seed()`
- 完全独立的 Playwright 配置和测试目录，互不影响：e2e 改动不会触发 lighthouse，反之亦然
- 详情页用的固定笔记来自 `tests/qa/test-data/seeds/catalog.json` 的 `sample-active` 条目，跟 e2e 的真值一致
