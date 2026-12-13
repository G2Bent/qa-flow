# 自动化公共标准

## §1 总则

本文件定义所有自动化资产（Playwright、HTTPRunner）的公共质量标准。
`qa.sh` 门禁以本文件为判定依据。

## §1.1 第一性原则：测试断言以用例设计为真值

**测试断言永远来自用例设计（catalog），不是来自接口 / 前端实现今天碰巧返回什么。**

- ✅ 用例设计 = catalog 字段值 = 测试断言；三者一致是默认期望
- ✅ 实现偏离设计 → 测试失败 → 真 bug（失败本身就是测试的功能）
- ❌ "接口返回 X 所以断言 X" / "前端渲染 Y 所以断言 Y"——这是实现驱动断言，禁止
- ❌ FE/BE 暂时没实现就先断言它当下的样子——必须保持 RED 作为 bug_sentinel

完整规则、catalog `displayXxx` 设计、HTTPRunner / Playwright 各自负责的 catalog 字段类型、"display-only 用例不应写 HTTPRunner"等边界，详见 [`../catalog-management.md` §0](../catalog-management.md)。本节仅作交叉提示。

冲突时，**§1.1 优先于其他所有断言强度规则**。R0-R4、Filter 值选择、模板 DRY 等都是在"用例设计真值已确定"的前提下规范"怎么写得稳"，不能反过来允许"因实现限制就降级断言"。

## §2 HTTPRunner 断言深度

见 `qa-automation` SKILL.md §HTTPRunner 断言深度要求。

## §3 Playwright 断言标准

### §3.1 基本断言

- 断言面向用户可观察结果
- 主流程至少覆盖：页面可达、关键操作、结果落地

### §3.2 数据交互型 Case 网络契约断言

#### §3.2.1 定义与适用范围

**数据交互型 Case** 指执行后会改变页面数据内容的操作：

- 筛选（filter）
- 搜索（search）
- 视图切换（view/tab switch）
- 排序（sort）
- 删除（delete）
- 导出（export）
- 创建（create）
- 更新（update）
- 同步（sync）

**两种实现形态，断言路径不同（关键）：**

| 形态 | 特征 | 断言归属 |
|---|---|---|
| **服务端（server-side）** | 每次操作发一次后端/GraphQL 请求，结果集由后端返回 | 走 **R1–R4**（网络契约断言） |
| **客户端（client-side）** | 一次拉全量后，筛选/搜索/排序/分页在浏览器内完成（**操作时不发请求**） | 走 **R5**（DOM 结果集不变式断言） |

> ⚠️ **不要假设"数据交互 = 网络往返"。** 客户端方案（如 PRD 明确"一次拉全量、浏览器内处理"）操作时**没有网络请求**，R0–R4 全部不触发 → 若没有 R5，断言就只剩"控件存在"，会漏掉"筛选/搜索结果集到底对不对"——这正是 location 列表筛选/搜索整组用例只验 UI 存在、没验结果的根因。**每条数据交互型 case 必须明确属于哪种形态，并满足对应规则（见 §3.2.3b 二选一闸）。**

#### §3.2.2 P0 数据交互型三件套（强制）

P0 优先级的数据交互型 Playwright test 必须同时包含：

1. **正向断言**：验证操作后预期数据可见
2. **负向断言**：验证操作后非预期数据不可见或数量变化
3. **网络契约断言**：验证 GraphQL 请求参数正确 **且** 响应数据符合条件

#### §3.2.3 有效网络契约断言的判定标准

以下条件 **全部满足** 才算有效：

**规则 R1 — 禁止空 catch 吞掉网络断言**

`waitForRequest` / `waitForResponse` 的 await **不得**被空 `catch` 或仅含注释的 `catch` 包裹。
空 catch 会把"服务端根本没收到请求"这个 bug 伪装成测试通过。

```typescript
// WRONG — 空 catch 吞掉了"没发请求"的失败
try {
  const response = await responsePromise
  expect(response.status()).toBe(200)
} catch {
  // client-side only
}

// WRONG — catch 里只有注释
try {
  const response = await responsePromise
} catch (e) {
  // TODO: handle later
}
```

```typescript
// CORRECT — 直接 await，超时即失败
const response = await responsePromise
```

```typescript
// CORRECT — catch 里有显式的 test.fail 或 test.skip
try {
  const response = await responsePromise
} catch {
  test.fail(true, 'Expected GraphQL request was not fired')
}
```

**规则 R2 — 必须断言请求参数或响应数据**

仅检查 `response.status() === 200` 不算有效断言。必须至少做到以下之一：

- 断言请求 body 包含预期参数：`expect(request.postDataJSON().query).toContain('filter')`
- 断言响应 body 的数据符合条件：`expect(order.fulfillmentStatus).toBe('unfulfilled')`

```typescript
// WRONG — 只检查 status code
const response = await responsePromise
expect(response.status()).toBe(200)

// CORRECT — 检查响应数据
const response = await responsePromise
const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
for (const order of orders) {
  expect(order.fulfillmentStatus).not.toBe('fulfilled')
}
```

**规则 R3 — 弱断言不替代数据正确性断言**

以下断言不能作为数据正确性的依据：

| 弱断言 | 问题 |
|--------|------|
| `countAfter <= countBefore` | 数据没变时恒成立 |
| `expect(searchInput).toHaveValue(v)` | 只证明输入框有值，不证明数据被过滤 |
| `expect(tab).toContainClass('active')` | 只证明 CSS 变了，不证明数据变了 |
| `if (count > 0) { expect(...) }` | count = 0 时直接跳过了核心断言 |
| `if (count >= N) { ...核心断言... }`（无 `else` / `test.fail`） | 选择器未命中时断言被条件短路，测试永远 vacuously pass |
| `await locator.isVisible({ timeout }).catch(() => false)` 作为核心断言的唯一守卫 | 超时即被吞掉，命中与否都不会 failing |
| `expect(text.length).toBeGreaterThan(0)` 作为"顺序 / 相等 / 包含"类业务断言的替代 | 只证明"有字"，没证明"对" |

**规则 R4 — 断言必须有硬失败路径**

核心断言（网络契约断言 + 业务结果断言）必须在选择器命中为 0、响应为空、元素不可见等反例情况下**硬失败**，不得被以下任一模式吞掉：

1. 被 `if (count >= N)` / `if (element).isVisible()` 等条件包裹，且条件不成立时**没有 `test.fail()` / `throw` / `expect().toXxx()` 的替代断言**
2. 被 `.catch(() => false)` / `.catch(() => undefined)` 吞掉
3. 仅存在"存在即 OK"的次级断言（`expect(x.length).toBeGreaterThan(0)`），不存在与 test title 语义一致的主断言

判定口径：**如果把被测实现改成一个恒返回空状态的 stub，测试仍然通过，则该测试违反 R4。**

**规则 R5 — 客户端数据交互必须断言「结果集不变式」**

当数据交互是**客户端方案**（操作时不发网络请求，R1–R4 不适用）时，**不得**只断言"控件存在"（`toBeVisible()` on filter/search/tab 控件）或"某一条已知行出现/消失"。必须对**操作后的可见结果集**断言**不变式**：

- **正向不变式**：筛选/搜索/切 tab 后，**当前可见的每一行都满足该条件**（不是只看自己塞的那条 fixture）。例如 Warehouse tab → 读每个可见行的 Type 列，断言**全部** = Warehouse；搜 "wareh" → 断言**每个可见行**的 name/address 都含该子串。
- **非空守卫**：必须先断言 `可见行数 ≥ 1`（正向场景），否则"所有行都满足"在 0 行时 **vacuously pass** —— 等同 R4 反例。
- **负向场景**：无匹配时断言空态 / 0 行（如搜不存在关键词 → empty state）。
- **AND/OR 语义**：多条件组合时断言每个可见行同时满足（AND）或命中其一（OR）。

```typescript
// WRONG — 只验控件存在（location 列表筛选的原始漏洞）
await expect(page.getByRole('menuitem', { name: 'Capability' })).toBeVisible()

// WRONG — 只验"我塞的那条在/不在"（单 fixture 存在性，漏掉"其余行是否被正确过滤"）
await expect(page.getByText(myFixtureName)).toBeVisible()

// CORRECT — 结果集不变式：每个可见行都满足，且至少 1 行
const rows = await visibleRows(page)
expect(rows.length, '结果非空（防 vacuous）').toBeGreaterThan(0)
for (const r of rows) expect(await typeCell(r), 'Warehouse tab 下每行 Type').toBe('Warehouse')
```

> 判定口径（与 R4 同源）：**如果把筛选/搜索实现改成"什么都不过滤、原样返回全量"，测试仍然通过，则该测试违反 R5。** 只验控件存在 / 单 fixture 存在性 都会在这个 stub 下仍通过。

#### §3.2.3b 二选一覆盖闸（R2 ∨ R5，强制）

每条 **P0/P1 数据交互型 case** 必须满足 **R2（服务端网络契约断言）或 R5（客户端结果集不变式断言）之一**：

- 服务端形态 → R1–R4（其中 R2 为结果断言核心）
- 客户端形态 → R5
- **两者都没有**（即只验了控件存在 / CSS 变化 / 单条存在性）→ **门禁拒绝**

> 这是堵住 location 这类漏洞的关键闸：以前 R0–R4 只在有网络请求时触发，客户端筛选无请求 → 整组从缝里漏过去。二选一闸保证「无论服务端还是客户端，结果集都必须被断言」。

#### §3.2.4 推荐模式

**搜索**

```typescript
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  searchInput.press('Enter'),
])

// 验证请求参数
const body = request.postDataJSON()
expect(body.query).toContain('search')  // 或 toContain 具体 filter 变量

// 验证响应数据
const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
expect(orders.every(o => o.name.includes(searchTerm))).toBe(true)
```

> 注：这里用 `'/graphql'` 是默认约定。若你的项目把 GraphQL 挂在别的路径（`GRAPHQL_BFF_PATH`）或由网关托管（`GRAPHQL_FALLBACK_URL`），按 `qa.env` 配置即可，断言仍按路径片段匹配。

**Tab / 视图切换**

```typescript
const [response] = await Promise.all([
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  page.locator('button', { hasText: 'Unfulfilled' }).click(),
])

const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
for (const order of orders) {
  expect(order.fulfillmentStatus).not.toBe('fulfilled')
}
```

**筛选**

```typescript
// 约定：filterField 是本次筛选的字段名，filterValue 是筛选值
// （例如 filterField = 'financialStatus', filterValue = 'paid'）
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  applyFilterButton.click(),
])

// 验证请求参数：frontend 必须把 filter 真的带到 request body
const reqBody = request.postDataJSON()
const rawQuery = reqBody.query ?? ''
const vars = reqBody.variables ?? {}
// 断言 filter 字段或其值出现在 query/variables 中（结构性证据：frontend 把 UI 意图翻译成了 GraphQL 入参）
expect(
  rawQuery.includes(filterField) ||
  JSON.stringify(vars).includes(filterField)
).toBe(true)
expect(
  rawQuery.includes(filterValue) ||
  JSON.stringify(vars).includes(filterValue)
).toBe(true)

// 验证响应数据：逐条硬断言每个订单都满足 filter（反-stub 硬失败路径）
const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
for (const order of orders) {
  expect(order[filterField]).toBe(filterValue)
}
```

> **关键**：筛选段必须同时具备（1）对 request body 的 filter 参数断言；（2）对 response 的逐条硬断言。
> 只要 frontend 是 client-side filter（不发请求）或 backend 忽略 filter（返回 majority 数据），本模板就会硬失败。
> **不要**用 `expect(allMajority).toBe(false)` 这类软断言（stub 恒返回 majority 时仍通过，违反 R4 判定口径）。

#### §3.2.4a Filter 值选择规则（R3 配套）

NET test 的 filter / search / view 值必须满足以下之一：

1. **Minority 值**：在 live data snapshot 中占比 ≤ 20%（推荐）
2. **独立 fixture 值**：由测试自己 setup-api 注入的专用数据（避免依赖 live 分布）
3. **显式豁免**：manifest 显式声明 `filter_value_waiver: "<reason>"`（仅用于 edge case）

**反例**：用占比 96% 的 `financialStatus:"paid"` 做 filter 测试。即使 frontend client-side filter 漏掉，前 20 条里 96% 是 paid，assertion `expect(order.financialStatus).toBe('paid')` 有 ~44% 概率仍全部通过。

#### §3.2.4b Template DRY 禁令

`Promise.all([waitForRequest, waitForResponse, action])` 三元组**必须在每个 NET test 内 inline 写出**，不得抽成 helper / shared utility / `waitForXxxResponse(page, trigger)` 类封装。

**理由**：LLM / 开发者抽象时极易丢掉 `waitForRequest` 这一边，把 bilateral network contract 退化为 unilateral response-only 断言。inline 写法对抗这种漂移。

唯一允许封装的：`expect(...)` 断言块里的业务逻辑辅助函数（纯函数，不接收 page）。

#### §3.2.5 qa.sh 门禁检查项

`qa.sh complete automation` 会对每个 P0 数据交互型 Playwright spec 执行以下检查：

| 规则 | 检查项 | 检查方式 | 不通过时 |
|------|--------|----------|----------|
| R0 | 包含网络断言关键词 | 文件中存在 `waitForRequest` / `waitForResponse` / `expectGraphQLRequest` | 拒绝 |
| R1 | 无空 catch 吞掉 | 检测 `waitForResponse` 后 30 行内无空 `catch {}` / 仅含注释的 catch 模式 | 拒绝 |
| R2 | 包含 response body 断言 | 文件中存在 `*Response.json()` 或 `postDataJSON()` 与 `expect` 的组合 | 拒绝 |
| R4 | 断言未被条件短路 | 检测文件内存在 `waitForResponse` 或 `waitForRequest` 的 test 体里，若任一 `expect(...)` 的唯一控制流守卫是 `if (count [<>=] N)` / `.isVisible(...).catch(() => false)` 且无 `test.fail` / `throw` / `else` 分支，则拒绝 | 拒绝 |
| R5 | 客户端数据交互必须断言结果集不变式 | 由 `scripts/lint-clientside-resultset.py` 扫描：spec 含数据交互关键词（filter/search/sort/tab 及中文同义）的 test，若**既无**网络断言（`waitForResponse`/`waitForRequest`）**又无**结果集不变式 helper（`expectEveryVisibleRowMatches` / `visibleRows`）**又无** `// result-set-exempt: <理由>` 标注（纯控件存在性结构用例）→ 命中 | **warn-only（初始）**：列出违规清单、暂不阻断 close-gate；存量 spec 补豁免/补断言后，由 QA-lead 转 strict 阻断 |

注：R3（弱断言清单）作为 case review 的硬口径，不由 qa.sh 自动扫描；由 `02-qa-case-review-execution` 人工审查阶段严格执行。

## §3.5 共享环境测试数据生命周期（self-cleaning）

适用范围：所有对**共享 live 环境**（共用 org / 店铺 / 账号）做真实写操作的自动化资产。原则一句话：**用例生成的数据，由用例自身的最后步骤删除**；不依赖事后人工清理，也不把断言建立在共享环境的长期数据行上。

### §3.5.1 数据自给（self-provision）

- 用例断言所依赖的数据，由用例自己创建（setup-api / 前置 step），不引用共享环境中"恰好存在"的长期行。长期行会被改名、删除、改状态——历史教训：依赖既有行做重名触发 / 类型展示断言的 case，都在共享行漂移后假失败或误 skip。
- 例外仅限**显式声明的环境基线**（如文档化的不变量数据）；引用基线的用例必须能在基线漂移时给出可定位的失败信息，而不是静默 skip。

### §3.5.2 清理防线（按 runner 的失败语义分别表述）

两种 runner 的清理覆盖能力**不同**，不可混为一谈：

| 层 | 机制 | 兜住什么 |
|---|---|---|
| e2e 用例内 | `try/finally` 删除本用例自建 fixture、还原被改动的共享状态（如 default 标志的 capture-and-restore） | 正常执行 **和断言失败**路径——断言抛错仍会走 finally |
| HTTPRunner 用例内 | YAML 末尾固定 `(cleanup)` / `(restore)` step | **仅覆盖能执行到末尾的路径**——HTTPRunner 无 finally 语义，中途 step 失败即中止、跳过末尾 cleanup；该缺口由唯一前缀（§3.5.3）+ 下轮 / 启动前清扫（下行）兜底 |
| spec 级 | `afterEach` 按 fixture 前缀清扫 + `beforeAll` 启动清扫 | 上一次进程**硬崩**（finally / afterEach 未触发）以及 HTTPRunner 中途失败留下的遗留 |
| 脚本级 | 临时诊断 / 截图 / 探查脚本凡造数，同样 `try/finally` 清理 | ad-hoc 脚本中途崩溃（实践中最常见的残留来源） |

- HTTPRunner 的 cleanup / restore step **必须带断言**（删除返回目标 id、还原后读回校验），静默清理失败等于没清理。

### §3.5.3 fixture 命名约定

- 自建数据统一使用**可识别、运行期唯一**的前缀命名（`<QA 标识>-<runner>-<用途>-<时间戳>` 形态），按前缀删除才是安全操作；无前缀的数据不允许被任何自动清扫触碰。
- e2e 与 HTTPRunner 使用可区分的前缀，避免互相清扫对方运行中的数据。

### §3.5.4 共享资源池的条件自愈（self-heal）

对"跨轮次会饱和或漂移的共享资源池"（配额型、添加后影响全局可见性的目录类资源），spec 级 `beforeAll` 做**条件性恢复**：

- 只在退化态触发（资源池饱和 / 前置不变量被破坏），健康态严格 no-op；
- 只删除可识别为测试产物或非基线的数据（按 §3.5.3 前缀 + 显式基线白名单判定）；
- 自愈的判定粒度要与用例前置一致（例：用例假设"每个分组至少 1 个可用项"，自愈就按分组判定，不能只看全局总量——粒度不匹配时手动操作仍会把用例打挂）。

### §3.5.5 净态闭环验证

- full 执行收口时，经 API 实测环境回到基线（自建数据零残留、被改动的共享状态已还原），结果记入 execution 报告（"数据净态"一行）。
- 报告中任何"残留待人工清理"都视为用例缺陷，按 §3.5.2 对应层修复，不接受常态化人工扫尾。

## §4 变更记录

| 日期 | 变更 |
|------|------|
| 2026-04-16 | 初始版本。新增 §3.2 网络契约断言标准，覆盖 R1 空 catch 禁令、R2 body 断言要求、R3 弱断言清单 |
| 2026-04-17 | 扩展 §3.2.3 R3 弱断言清单（`if (count >= N)` / `.isVisible().catch()` / `text.length > 0`）。新增 §3.2.3 R4 硬失败路径要求。§3.2.5 门禁表新增 R4 检测项 |
| 2026-04-20 | §3.2.4 筛选段补齐硬断言代码（原占位注释 `// 逐条验证筛选条件` 替换为 request body 参数断言 + 逐条 response 硬断言）。新增 §3.2.4a Filter 值选择规则（minority / fixture / 豁免 三选一）。新增 §3.2.4b Template DRY 禁令（Promise.all 三元组必须 inline，不得抽 helper）。根因：Run 002 TC-OF-NET-001 / TC-OL-VIEW-NET-001 因抽 helper 丢 waitForRequest + 选 majority filter 值导致架构级 bug 漏网 |
| 2026-06-12 | 新增 §3.5 共享环境测试数据生命周期（self-cleaning）：数据自给 / 清理防线（用例内 + spec 级前缀清扫 + ad-hoc 脚本纪律）/ 唯一前缀命名 / 共享资源池条件自愈（粒度与用例前置一致）/ 净态闭环验证。根因：a-module 验收轮共享环境 多次被遗留 fixture 与资源池饱和打挂（依赖长期行的用例假失败、business 目录饱和致 tab 消失误 skip），QA lead 确认为公共标准 |
| 2026-06-12 (b) | §3.5.2 按 PR #577 review 意见拆分 e2e / HTTPRunner 两行：e2e finally 覆盖断言失败路径，HTTPRunner 末尾 cleanup 仅覆盖能执行到末尾的路径（无 finally 语义，中途失败跳过 cleanup，由唯一前缀 + 下轮/启动前清扫兜底），消除原表格与下方 bullet 的口径冲突 |
| 2026-06-26 | 新增 §3.2.1 服务端/客户端数据交互形态区分 + §3.2.3a R5（客户端结果集不变式断言）+ §3.2.3b 二选一覆盖闸（R2 ∨ R5）+ §3.2.5 R5 lint（`scripts/lint-clientside-resultset.py`，**warn-only 初始**，strict close-gate 接线待 QA-lead 拍板）。根因：location 列表筛选/搜索为客户端方案、无网络请求，R0–R4 全不触发，整组用例只验控件存在未验结果集，漏掉一批筛选/搜索行为缺陷 |
