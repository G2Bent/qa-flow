# 执行设计（execution-design）：图文社区 rednote-lite

## 执行设计范围

- 被测对象：`examples/rednote-lite`（Express + React + Vite 的示例站点），仓库内自带的可跑样例，不是真实业务系统。
- 覆盖：02-functional-cases.md 的 23 条功能用例，全部落到 Web E2E 与接口两层自动化。
- 不在范围：性能压测、安全扫描、跨浏览器（只跑 Chromium）、移动端适配、持久化存储验证（内存态）。

## 功能用例执行归属映射

| 层 | 载体 | 条数 | 放这层的理由 |
| --- | --- | --- | --- |
| Web E2E（playwright） | `tests/e2e/specs/rednote-lite/community.spec.ts` | 12 | 只有浏览器能证明「用户看到的就是这个」，比如排序切换后首屏真的换了 |
| 接口（pytest） | `tests/integration/api/test_rednote_lite.py` | 11 | 边界值与错误码必须由后端拒绝；UI 层的前端拦截证明不了服务端拦住 |
| 手工 | — | 0 | 本轮全部可自动化 |

用例归属明细：

- Web E2E：TC-RN-001、002、003、004、005、007、008、011、012、013、014、022
- 接口：TC-RN-006、009、010、015、016、017、018、019、020、021、023

同一要求常常两层都要：TC-RN-021（后端拒 4 标签）与 TC-RN-022（前端提示）就是这样拆的 —— 前端置灰 ≠ 后端拦住。

## 接口测试用例

必须自动化的接口用例（manifest `api_cases`）：

| 用例 | 接口 | 要点 |
| --- | --- | --- |
| TC-RN-006 | `GET /api/feed?sort=hottest` | 同赞时按 createdAt 倒序，不能靠插入顺序碰巧对上 |
| TC-RN-021 | `POST /api/notes` | 标签上限 3 必须后端拒绝 |
| TC-RN-023 | `POST /api/notes` | 标题 30 字上限，错误码与 TOO_MANY_TAGS 可区分 |
| TC-RN-019 | `POST /api/notes/{id}/comments` | 评论 200 字上界，错误码与 COMMENT_EMPTY 可区分 |

其余接口用例（009/010/015/016/017/018/020）同样跑在 pytest 里，只是没有「必须自动化」标记。

## 字段覆盖矩阵

见 `04-execution-manifest.json` 的 `field_matrix`，共 15 行，摘要：

| 接口 | 字段 | 状态 | 承载用例 |
| --- | --- | --- | --- |
| GET /api/feed | `body.data.items[].likeCount` | covered | TC-RN-006 |
| GET /api/feed | `body.data.items[].createdAt` | covered | TC-RN-006 |
| GET /api/feed | `body.data.total` | covered | TC-RN-009 |
| GET /api/feed | `body.data.nextCursor` | covered | TC-RN-006 |
| POST /api/notes | `body.data.title` | covered | TC-RN-023 |
| POST /api/notes | `body.data.tags` / `body.data.id` | covered | TC-RN-021 |
| POST /api/notes/{id}/comments | `body.data.content` / `body.error.code` | covered | TC-RN-019 |
| POST /api/notes/{id}/like | `body.data.liked` / `body.data.likeCount` | covered | TC-RN-006 |
| GET / | `feed-item` / `note-like-count` / `publish-error` | covered | TC-RN-006 / TC-RN-021 |
| GET /api/notes/{id} | `body.data.collected` | blocked | 收藏链路不在本期范围 |

## 自动化文件映射

| 文件 | 类型 | 用例 |
| --- | --- | --- |
| `tests/e2e/specs/rednote-lite/community.spec.ts` | playwright | 12 条 Web E2E |
| `tests/integration/api/test_rednote_lite.py` | pytest | 11 条接口用例 |

## 执行 Profile 计划

- `default_profile: full` —— 前端 + 接口都要跑，缺一不可。
- 跑法（站点已启动时）：

```bash
# 接口层（快、定位准，先跑）
REDNOTE_API_URL=http://localhost:4000 REDNOTE_USERNAME=alice REDNOTE_PASSWORD=alice123 \
pytest tests/integration/api/test_rednote_lite.py -v

# Web E2E
cd tests/e2e && APP_USERNAME=alice APP_PASSWORD=alice123 \
APP_USERNAME_SELECTOR='[data-testid=login-username]' \
APP_PASSWORD_SELECTOR='[data-testid=login-password]' \
APP_SUBMIT_SELECTOR='[data-testid=login-submit]' \
APP_READY_SELECTOR='[data-testid=nav-feed]' APP_SSO_URL_RE='__never__' \
E2E_BASE_URL=http://localhost:5173 E2E_SKIP_WEBSERVER=true \
npx playwright test specs/rednote-lite/community.spec.ts
```

- 前置：`cd examples/rednote-lite && npm run dev`（API :4000 / Web :5173）；跑前 `curl -X POST http://localhost:4000/api/dev/reset` 回种子态。
- `@playwright/test` 固定 `1.52.0`：更高版本不支持 macOS 13。

## 数据与隔离

- 每条 E2E 用例前打 `/api/dev/reset?keepSessions=1`：回滚业务数据但保留登录态，避免逐条重登；接口用例用 `/api/dev/reset`（清会话）。
- 断言基于种子数据固定 id（n001 / n002 / n024），不「随便取第一条」。
- 点赞是 toggle 而不是幂等接口：连续两次点赞等于取消，用例按两态断言，不当幂等写。

## 断言口径

- 只断 `data-testid`，不按文案找元素。
- 排序类断言与接口返回顺序逐项对比，不只断条数。
- 「没有发请求」用 `page.on('request')` 证明，不用提示出现倒推。
- 错误码断言，不断提示文案；不同错误之间必须可区分。
- 服务端状态直查接口，不能只看前端（TC-RN-014 就是守这条）。

## 退出标准

- 23 条 100% 有结果（通过 / 失败 / 阻塞），无「未执行」。
- P0 全通过；P1 失败必须带结论与跟进人。
- 行为快照 diff 无非预期变更。
- 差异分析待确认项 Q1 有答复或登记为已知风险。