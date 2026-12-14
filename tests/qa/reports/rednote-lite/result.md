# 图文社区 rednote-lite · 测试执行报告

- 执行日期：2026-12-13
- 被测版本：`examples/rednote-lite`（本地工作区，未打 tag）
- 执行人：QA（自动化执行）
- 关联用例：`02-functional-cases.md`（23 条）
- 关联清单：`04-execution-manifest.json`（profile = full）
- 可视化报告：`rednote-lite-full-qa-report-2026-12-13.html`（同目录，由 `scripts/qa-html-report.py` 生成）
- UPLOAD_BLOCKED: 示例仓库不对接报告托管，HTML 仅本地生成；接入方按自己的静态托管补链接即可

## 测试范围

- 覆盖：登录、信息流（最新/最热/分页/搜索）、详情（点赞、评论）、发布（标题长度、标签上限）。
- 分层：Web E2E 12 条（Playwright + Chromium）、接口 11 条（pytest + requests）。
- 不在范围：性能、安全、跨浏览器、移动端、数据持久化（示例站点为内存存储，重启即回种子态）。
- `LH_OPT_OUT: 示例站点为本地样例，无 SLA 与线上流量，性能审计不属于本期验证目标；接入真实产品时需按 performance-monitoring.md §3.3 注册页面。`

## 执行 Profile

| 项 | 值 |
| --- | --- |
| profile | `full`（前端 + 接口） |
| 前端用例 | 12 条 / `tests/e2e/specs/rednote-lite/community.spec.ts` |
| 接口用例 | 11 条 / `tests/integration/api/test_rednote_lite.py` |
| 浏览器 | Chromium（`@playwright/test` 1.52.0） |
| 站点 | API `http://localhost:4000`、Web `http://localhost:5173` |
| 数据前置 | 每条用例前 `POST /api/dev/reset`（E2E 带 `keepSessions=1` 保留登录态） |
| 认证 | alice / 种子账号；就绪探针 `APP_AUTH_PROBE=/api/auth/me` |

## 覆盖摘要

| 维度 | 结果 |
| --- | --- |
| 用例总数 | 23 |
| 已执行 | 23（100%，无「未执行」） |
| 通过 | 23 |
| 失败 | 0 |
| 阻塞 | 0 |
| 条款覆盖 | AC-01 ~ AC-08，100% |
| 行为模型义务覆盖 | 21 / 21（100%，0 豁免） |
| 字段覆盖矩阵 | 15 行：14 covered、1 blocked（收藏链路，不在本期范围） |
| 行为快照 diff | before → after 非预期差异 0 处（见 `baseline-diff.md`） |

## 测试执行结果

### 接口层（pytest）

命令：`pytest tests/integration/api/test_rednote_lite.py -v`
结果：**11 passed in 0.22s**

| 用例 | 场景 | 结果 | 关键断言 |
| --- | --- | --- | --- |
| TC-RN-006 | 最热排序 | 通过 | 前 4 条同赞 88 且按 createdAt 倒序，第 5 条 42，整体非递增 |
| TC-RN-009 | 搜索命中标题 | 通过 | `q=n001` → total=1，仅返回 n001 |
| TC-RN-010 | 搜索命中正文 | 通过 | `q=第 7 条` → 命中 n007 |
| TC-RN-015 | 点赞计数自洽 | 通过 | 点赞 +1、再点回原点、来回切换不漂移 |
| TC-RN-016 | 评论下界 | 通过 | 1 字 → 201，且出现在详情评论列表 |
| TC-RN-017 | 评论上界 | 通过 | 200 字 → 201，长度未被截断 |
| TC-RN-018 | 空评论 | 通过 | 400 `COMMENT_EMPTY`，评论数不变 |
| TC-RN-019 | 超长评论 | 通过 | 400 `COMMENT_TOO_LONG`，与空值错误码可区分 |
| TC-RN-020 | 标签恰好 3 个 | 通过 | 201，且出现在最新首条 |
| TC-RN-021 | 标签 4 个 | 通过 | 400 `TOO_MANY_TAGS`，笔记总数不变 |
| TC-RN-023 | 标题 31 字 | 通过 | 400 `TITLE_TOO_LONG`，与 `TOO_MANY_TAGS` 可区分 |

### Web E2E（Playwright）

命令：`npx playwright test specs/rednote-lite/community.spec.ts`
结果：**12 passed in 12.9s**

| 用例 | 场景 | 结果 | 关键断言 |
| --- | --- | --- | --- |
| TC-RN-001 | 错误密码 | 通过 | 提示「用户名或密码错误」，仍在登录页，localStorage 无 token |
| TC-RN-002 | 登录成功 | 通过 | 导航显示 Alice，首屏 10 条 |
| TC-RN-003 | 首屏最新 | 通过 | 条数 + 顺序均与接口一致，首条 n024 |
| TC-RN-004 | 加载更多 | 通过 | 10 → 20，前 10 条原地不动且无重复 |
| TC-RN-005 | 翻到末页 | 通过 | 24 条后出现「没有更多了」，按钮消失 |
| TC-RN-007 | 最新→最热 | 通过 | 首条不再是 n024，顺序与接口一致 |
| TC-RN-008 | 最热→最新 | 通过 | 首条回到 n024，恢复时间倒序 |
| TC-RN-011 | 空关键词 | 通过 | 提示出现且 `page.on('request')` 未捕获任何 `/api/feed` 请求 |
| TC-RN-012 | 点赞 +1 | 通过 | 响应 `liked=true`、计数 +1，按钮变「已赞」 |
| TC-RN-013 | 取消点赞 | 通过 | 响应 `liked=false`、计数回到原值 |
| TC-RN-014 | 点赞保持 | 通过 | 重新进入详情仍「已赞」，且带令牌查接口确认服务端记住 |
| TC-RN-022 | 4 标签前端提示 | 通过 | 页面提示「标签最多 3 个」，停留发布页 |

失败 / Skip 明细：无。

## 执行期发现的问题与处理

| # | 现象 | 性质 | 处理 |
| --- | --- | --- | --- |
| 1 | E2E 中途 401，前 8 条通过后 4 条全挂 | 框架缺陷：`/api/dev/reset` 连会话一起清 | 示例站点加 `keepSessions=1`，只回滚业务数据 |
| 2 | 登录态文件看似有效，实际令牌已失效，用例才报错 | 框架缺陷：`就绪 ≠ 已授权`，SPA 外壳先渲染 | global-setup 新增 `APP_AUTH_PROBE` + `APP_AUTH_TOKEN_STORAGE_KEY` 二次校验，失效即重登 |
| 3 | 刷新详情页回到信息流 | 产品限制（无 URL 路由） | TC-RN-014 改为「重新进入详情后仍保持」，限制写入执行设计第 7 节 |
| 4 | 点赞连点两次变取消 | 契约事实（toggle，非幂等） | 用例按两态断言，并守「来回切换计数不漂移」 |
| 5 | Playwright 的 `request` fixture 不带浏览器令牌 | 工具事实 | 查服务端状态时显式带 `Authorization` |

前两条是通用 QA 框架层面的修复，已回写到 `tests/e2e/scripts/global-setup.ts`，对所有接入方生效。

## 断言强度 lint 摘要

- 运行 `./scripts/qa.sh lint-manifest tests/qa/functional/rednote-lite/04-execution-manifest.json`：**PASS**（23 functional_cases / 4 api_cases / 15 field_matrix 行）。
- P0 用例均具备：可观测断言、明确错误码或数值；排序类与接口顺序逐项比对；「无请求」用网络监听证明。
- 无空 `catch`、无「仅截图不断言」、无「断言文案替代错误码」。

## 性能结果

| 场景 | 并发 | p50 | p95 | p99 | 错误率 | rps | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| smoke | 5 VU × 11s | 1ms | 5ms | 9ms | 0 | 5.2 | pass |
| load | 50 VU × 91s | 2ms | 4ms | 8ms | 0 | 43.7 | pass |

阈值：p95 ≤ 300ms、错误率 ≤ 1%、load 场景 rps ≥ 20（取自 `04-execution-manifest.json` 的 `performance`）。
被测环境为本地示例站点（单进程 Express + 内存数据），只打匿名只读接口，结果不代表生产容量，
只用来证明链路和门禁是通的。原始数据：`tests/qa/reports/rednote-lite/perf/`。

## 未覆盖维度

| 维度 | 为什么不验证 | 漏测的后果 | 风险接受人 | 补测触发条件 |
| --- | --- | --- | --- | --- |
| 性能 | 示例站点本地运行，无 SLA、无线上流量，`LH_OPT_OUT` 已声明 | 真实数据量下的 LCP 与接口 p95 劣化不会被发现 | 仓库维护者 | 接入真实产品并注册 Lighthouse 页面，或任一接口写入 P95 目标 |
| 安全 | 示例无真实认证后端与权限模型，用例只校验登录态存在 | 越权、注入、凭据泄漏类问题完全未验证 | 仓库维护者 | 接入真实认证与多租户权限后，作为独立需求再走一遍 flow |
| 跨浏览器 | 只跑 Chromium，Playwright 单浏览器 | Safari / Firefox 的兼容性缺陷不会被发现 | 仓库维护者 | 目标用户浏览器分布覆盖到 Safari 或 Firefox，或线上出现兼容缺陷 |
| 移动端 | 示例无响应式断点设计，未注册移动端 viewport | 小屏布局与触摸交互缺陷不会被发现 | 仓库维护者 | 上线移动端 Web 或小程序形态 |
| 数据持久化 | 示例站点为内存存储，重启即回种子态 | 事务、并发写、迁移失败等问题不会被发现 | 仓库维护者 | 存储层换成数据库，或出现跨重启的数据一致性问题 |

## 发布结论

- **建议发布：是——仅在已声明的验证范围内**（功能行为，5 个模块 23 条用例）。性能、安全、跨浏览器、移动端、数据持久化未验证，清单见「未覆盖维度」，不要读成整体质量结论。
- 依据：23/23 通过，P0 8 条全过，条款与义务覆盖 100%，行为快照无非预期变更。
- 已知风险（不阻断）：
  1. `limit=100` 被后端静默 clamp 到 20，无提示无错误码（差异分析 Q1 未答复）。
  2. 内存存储：重启即回种子态，无持久化验证。
  3. 无并发控制：同一笔记被两个会话同时点赞时以最后一次为准。
  4. 收藏链路只有展示页，未纳入用例。
- 上线前建议：把 Q1 的语义（clamp 还是报错）写进契约，并补一条 `limit` 越界的接口用例。