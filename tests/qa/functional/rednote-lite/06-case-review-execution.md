# 用例评审（执行阶段）：图文社区 rednote-lite

- 评审对象：`tests/qa/functional/rednote-lite/04-execution-manifest.json`、`tests/qa/functional/rednote-lite/05-execution-design.md`、两层自动化脚本
- 评审人: review-agent-b
- 被审节点作者: author-agent-d
- 评审日期: 2026-12-13

## 检查项

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 用例与脚本一一对应 | 通过 | `tests/qa/functional/rednote-lite/04-execution-manifest.json` 的 automation_files：12 条 playwright + 11 条 pytest，23 条无遗漏 |
| 归属可执行 | 通过 | `cmd: ./scripts/qa.sh lint-manifest tests/qa/functional/rednote-lite/04-execution-manifest.json` 输出 PASS |
| 字段矩阵完整 | 通过 | `tests/qa/functional/rednote-lite/04-execution-manifest.json` 的 field_matrix 共 15 行，covered 行均指到真实文件与 TC |
| 断言强度 | 通过 | TC-RN-011 用 `page.on('request')` 证明零请求；TC-RN-014 直查 `GET /api/notes/n024` |
| 数据隔离 | 通过 | `tests/e2e/specs/rednote-lite/community.spec.ts` 的 beforeEach 调 `/api/dev/reset?keepSessions=1` |
| 可重复性 | 通过 | `cmd: python3 -m pytest tests/integration/api/test_rednote_lite.py -q` 与 `cmd: npx playwright test specs/rednote-lite/community.spec.ts` 连续两次结果一致 |

## 评审发现

- [P1] `/api/dev/reset` 原来连会话一起清，E2E 跑到一半全部 401，前 8 条绿后 4 条红。证据：`examples/rednote-lite/server/index.ts:179` 已改为 `keepSessions=1` 时才保留会话；`tests/e2e/specs/rednote-lite/community.spec.ts` beforeEach 显式带该参数。
- [P1] 登录态文件看似有效但令牌已失效，用例才报错——「就绪 ≠ 已授权」。证据：`tests/e2e/scripts/global-setup.ts` 新增 `APP_AUTH_PROBE` 校验，探针 `GET /api/auth/me` 401 即重登。
- [P2] 详情页刷新会回信息流（站点无 URL 路由），原 TC-RN-014「刷新后保持」不可达。证据：`tests/qa/functional/rednote-lite/05-execution-design.md` 第 7 节已登记该限制，用例改为「重新进入详情后保持」。
- [P2] 点赞是 toggle 而非幂等接口，原断言按幂等写会误判。证据：`tests/integration/api/test_rednote_lite.py` 的 TC-RN-015 按两态断言，并守「来回切换计数不漂移」。

## 结论

- 评审结论: Pass
- 允许进入自动化补齐与正式执行
