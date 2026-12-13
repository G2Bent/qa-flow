# Playwright 规则（编写 + 生成 + 执行）

合并自旧 `playwright-conventions.md` + `playwright-generation.md`，作为 Playwright 自动化的唯一执行参考。断言强度规则（R0-R4 网络契约断言、weak-assertion 清单等）在 `../core/automation-common-standards.md` §3，本文件不复述。

## 1. 前置条件

- `qa-execution-design` 已完成
- `qa-execution-review` 已通过
- Playwright 执行清单已经完成
- 用户已经确认进入自动化整理
- 若要执行，用户已明确确认执行

## 2. 选择器

- 优先使用语义化选择器（`getByRole` / `getByText` / `getByLabel`）
- 避免依赖脆弱的纯样式 class
- 只有在页面没有更稳定锚点时，才退回到结构选择器

## 3. 断言

- 断言面向用户可观察结果
- 主流程至少覆盖：页面可达、关键操作、结果落地
- 视觉或布局缺陷需要用边界、位置或可见性断言兜底
- 数据交互型场景按 `automation-common-standards.md` §3.2 执行 R0-R4 网络契约断言

## 4. 脚本命名与文件粒度

- 文件名表达业务意图，不写 `test1`
- 一个 spec 文件覆盖同一子模块的一组强相关场景
- **一个 functional case 对应一个独立 `test(...)`**，不允许多 case 共享同一 `test_title`
- 场景名应可直接映射到 QA 用例或风险点
- `test_title` 必须显式包含 `case_id`，能唯一追溯
- 文件按子模块组织，例如：
  - `order-list-search.spec.ts`
  - `order-list-filter.spec.ts`
  - `order-list-delete.spec.ts`
  - `order-detail-timeline.spec.ts`

推荐示例：

- 文件：`order-list-search.spec.ts`
- 测试名：`TC-OSR-002 search by order no returns exact match`

## 5. 数据来源

- `specs/live/`：使用 **catalog 真实数据**，**禁止** `page.route()`
- `specs/boundary/`：使用 `page.route()` mock，仅用于 401 / null / empty 等真实 API 无法触发的边界场景

Live spec 数据接入规则：

- catalog source of truth：`tests/qa/test-data/seeds/catalog.json`
- 通过 typed loader 取值：`tests/e2e/seeds/loader.ts` 的 `seed(<key>)`，`key` 必须在 catalog 里有对应条目
- **断言值直接引用 catalog 字段**（`title` / `likeCount` / `commentCount` 等），不从接口实时拉取后再断言
- 禁止硬编码订单号或 ID
- Seed 缺失时使用 `test.skip()`，不使用 `test.fail()`
- 真实环境只用于 `seeds/discover.ts` 验证 catalog 仍可复现（drift detect）

完整 catalog 规则后续收口到 `catalog-management.md`（P2 新增）。

## 6. test.skip 作用域规则

`test.skip()` **只允许**在 `test()` 回调函数内部调用。

**禁止**在 `test.describe()` 块的顶层调用 `test.skip()`，因为 Playwright 会把它当成 describe 级别的 skip，导致整个 suite 中所有测试被跳过——包括不依赖该条件的测试。

```typescript
// WRONG — skips ALL tests in the describe block
test.describe('order list', () => {
  test.skip(!hasSeed('withReturns'), 'no returns seed')
  test('unrelated test', async ({ page }) => { ... })  // also skipped!
})

// CORRECT — only skips the specific test
test.describe('order list', () => {
  test('returns badge appears', async ({ page }) => {
    test.skip(!hasSeed('withReturns'), 'no returns seed')
    ...
  })
  test('unrelated test', async ({ page }) => { ... })  // runs normally
})
```

这个规则是硬性要求，code review 必须检查。

## 7. 编写要求

- Playwright 场景默认使用 `async ({ page, request })`，不要只拿 `page`
- 对需要唯一测试数据的场景，优先通过 `request` 做 API 造数；常规断言应优先用 catalog 已有 seed
- cleanup 默认放在 `try / finally` 中，确保失败也能执行
- 页面断言之外，可补一层接口辅助断言，校验关键字段与页面展示一致
- 如果无法自动 cleanup，必须在执行设计或 QA Gate 中明确记录风险和残留影响
- 页面型功能测试用例默认进入 Playwright；若某条未进入，应先在执行设计阶段说明原因，而不是在脚本阶段临时跳过

## 8. 工作顺序

1. 按子模块拆分 Playwright 文件范围
2. 把每条 `Playwright` / `Playwright + HTTPRunner` case 映射成独立 `test(...)`
3. 确认本次脚本会进入哪些 `quick / full / release` profile tags
4. 判断 live / boundary 分类：正常流进 `specs/live/`（使用 catalog typed loader），边界进 `specs/boundary/`（允许 mock）
5. 生成脚本草案；默认采用 `API setup -> UI act -> UI/API assert -> API cleanup`
6. 若用户确认执行，再运行 Playwright
7. 记录结果并传入 QA 执行结果汇总，不在本参考中直接给发布判断

## 9. 输出

生成脚本时使用：

- `../../assets/playwright-template.md`
