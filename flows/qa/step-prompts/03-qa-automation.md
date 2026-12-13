# Step Prompt — qa-automation

目标：把已 review 的 execution design 落成真实 Playwright / HTTPRunner 自动化资产，并完成自动化映射闭环。

## §0 第一性原则：测试断言以用例设计为真值（最高优先）

**写自动化时第一条规则**：断言值来自 catalog / 用例设计，**不是**来自接口 / 前端当下返回什么。

- 看到接口返回 `"submitted"` → catalog `displayStatus="已发布"` → spec 写 `getByText("已发布")`，**不是** `getByText("submitted")`
- 看到 FE 渲染 raw enum / 漏千分位 / fallback 不对 → 仍然按 catalog 断言，让测试 RED；这就是 bug_sentinel
- 写 HTTPRunner 时不为 "FE display 用例" 硬塞 raw-enum 断言（这是实现驱动）；display-only 用例只在 Playwright 出现

完整规则见 [`.agents/skills/qa-skill/references/catalog-management.md` §0](../../../.agents/skills/qa-skill/references/catalog-management.md)。**本规则优先于本 prompt 中任何其他规范**——发生冲突时以 §0 为准（包括下方 §P0 NET 模板、Self-Check、profile 等）。

## 权威规则（本 prompt 不复述，冲突以下列为准）

- `.agents/skills/qa-skill/sub-skills/qa-automation/SKILL.md`
  - 行为规则、既有资产处理 `Reuse / Update / Add / Blocked`、完成检查清单、Playwright 产出粒度、HTTPRunner 断言深度下限（§5）、profile / live-boundary 分类（§7）。
- `.agents/skills/qa-skill/references/core/automation-common-standards.md`
  - §2 HTTPRunner 断言深度、§3 Playwright 断言标准、§3.2 数据交互型 P0 三件套、R1/R2/R3/R4 反模式、§3.2.4 推荐模式示例、§3.2.4a Filter 值选择规则、§3.2.4b Template DRY 禁令、§3.2.5 门禁检查表。
- `.agents/skills/qa-skill/references/execution/playwright-rules.md`
  - 选择器、test 命名 + case_id 映射、文件粒度、`test.skip` 作用域、catalog typed loader 接入、工作顺序。
- `.agents/skills/qa-skill/references/execution/httprunner-standard.md`
  - YAML 编写原则、注释块规则、运行方式（`hrp pytest`，**不再使用** `hrp run`）、Go fork 已知差异。
- `.agents/skills/qa-skill/references/catalog-management.md`
  - catalog `<domain>.json` source of truth、displayXxx 约定、typed loader、Playwright catalog-driven exact-string 断言、HTTPRunner `config.variables` + per-step minimum query + `equals` 真值、drift 检测责任分工。

## spec 写法 = AC 的机械翻译

本节点不引入新断言规则。spec 作者把**行为意图（functional md 的行为级 AC）+ wire-level（execution-design 的 field_matrix，按 case_id 查 operation 名/字段路径）**机械合成成代码：

- AC Layer 1（行为级）+ field_matrix（operation 名 / `variables.*` 路径）→ `waitForRequest` 抓对应 operation + 校验参数
- AC Layer 2（行为级）+ field_matrix（`data.*` / status）→ `waitForResponse` + 校验 status + body
- AC Layer 3（DOM 终态）→ 对应 locator 的 `toBeVisible` / `not.toBeVisible` / `toHaveText`
- AC Layer 4（持久化校验）→ `page.reload()` 后再断 Layer 3

**如果 AC 缺某一层，立即 STOP** 回上游 `qa-case-design` 补 AC，禁止用弱断言绕过（这是 build-004 Bug #6/#7 漏 4 个 build 的根本原因）。

完整 AC 写法标准见 [`.agents/skills/qa-skill/references/core/assertion-strength.md`](../../../.agents/skills/qa-skill/references/core/assertion-strength.md) §1-§3。

## P0 数据交互型 NET test 必备模板（inline，必读，禁止漂移）

本 prompt 故意把 §3.2.4 三段 canonical 模板 inline 贴在下方。理由：**"去 §3.2.4 看" 的指令被 LLM/开发者 skip 的概率远高于 inline 代码块**。任何 P0 数据交互型（search / filter / view / sort / delete / export / create / update / sync）Playwright test 必须逐字以下方其中一段为基线，偏离点必须在 automation artifact 的 `## Self-Check` 小节逐条解释。

### 模板 A — 搜索

```typescript
// searchInput.press('Enter') 的上下文里 searchTerm 是本次要搜的字符串
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  searchInput.press('Enter'),
])

// ① 验证请求参数：frontend 必须把搜索词塞进 query / variables
const body = request.postDataJSON()
expect(body.query ?? '').toContain('search')  // 或 toContain 具体 filter key 如 'keyword' / 'tag'

// ② 验证响应数据：逐条硬断言（反-stub）
const json = await response.json()
const notes = json.data.notes
expect(notes.length).toBeGreaterThan(0)
expect(notes.every(n => n.title.includes(searchTerm))).toBe(true)
```

> 注：模板里统一匹配 `'/graphql'`。若你的 GraphQL 挂在别的路径（`GRAPHQL_BFF_PATH`）或走网关（`GRAPHQL_FALLBACK_URL`），按 `qa.env` 配置；断言按路径片段匹配即可，不要写死域名。

### 模板 B — Tab / 视图切换

```typescript
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  page.locator('button', { hasText: 'Unfulfilled' }).click(),
])

// ① 请求参数断言：tab 切换必须带相应 filter
const reqBody = request.postDataJSON()
expect(
  (reqBody.query ?? '').includes('fulfillmentStatus') ||
  JSON.stringify(reqBody.variables ?? {}).includes('unfulfilled')
).toBe(true)

// ② 逐条响应断言（如果 frontend 真切 tab，全部应是 unfulfilled）
const json = await response.json()
const notes = json.data.notes
expect(notes.length).toBeGreaterThan(0)
for (const note of notes) {
  expect(order.fulfillmentStatus).not.toBe('fulfilled')
}
```

### 模板 C — 筛选

```typescript
// 约定：filterField 是本次筛选的字段名（如 'financialStatus'），filterValue 是筛选值（如 'partially_refunded'）
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  applyFilterButton.click(),
])

// ① 请求参数断言
const reqBody = request.postDataJSON()
const rawQuery = reqBody.query ?? ''
const vars = reqBody.variables ?? {}
expect(
  rawQuery.includes(filterField) ||
  JSON.stringify(vars).includes(filterField)
).toBe(true)
expect(
  rawQuery.includes(filterValue) ||
  JSON.stringify(vars).includes(filterValue)
).toBe(true)

// ② 逐条响应硬断言
const json = await response.json()
const notes = json.data.notes
expect(notes.length).toBeGreaterThan(0)
for (const note of notes) {
  expect(order[filterField]).toBe(filterValue)
}
```

### Filter/Search/View 值选择规则（§3.2.4a）

NET test 的 filter/search/view 值**必须**满足以下之一：

1. **Minority 值**：在 live data snapshot 中占比 ≤ 20%（推荐）
2. **独立 fixture 值**：测试自己 setup-api 注入的数据
3. **显式豁免**：manifest 声明 `filter_value_waiver: "<reason>"`（仅 edge case）

反例：`financialStatus:"paid"` 在订单测试池占比 96%，前 20 条里 96% 是 paid，用它做 filter 测试即使 frontend 漏掉 client→server 转译，`expect(...).toBe('paid')` 也有 ~44% 概率仍通过（stub 恒通过 → 违反 R4 判定口径）。

### 禁令：不得把 Promise.all 三元组抽成 helper（§3.2.4b）

```typescript
// ❌ 禁止
async function waitForOrdersResponse(page, trigger) {
  const [response] = await Promise.all([page.waitForResponse(...), trigger()])
  return await response.json()
}

// ❌ 禁止
const body = await waitForOrdersResponse(page, () => searchInput.press('Enter'))
```

**理由**：抽象时极易丢掉 `waitForRequest` 那一边，把 bilateral network contract 退化为 unilateral response-only 断言。Run 002 的 TC-OSR-NET-001 / TC-OF-NET-001 / TC-OL-VIEW-NET-001 三条 NET test 就是因为抽了 `waitForOrdersResponse` helper 丢掉了 request 侧断言 —— 只有 search 一条侥幸因超时被抓。

**inline 写法是刻意的反 DRY**。每条 NET test 里都原样贴 `Promise.all([waitForRequest, waitForResponse, action])`。

### Self-Check 章节（automation artifact 必备）

Step 03 的 automation artifact 必须包含 `## Self-Check` 小节，对每条新增 NET-xxx test 逐条回答：

| Test | Q1: backend 换 stub 返回首 20 条 live 数据（不应用 filter），断言仍会 pass 吗？ | Q2: filter 值在 live snapshot 占比？>20% 时理由？ | Q3: 是否逐字采用模板 A/B/C？偏离点是什么？ |
| --- | --- | --- | --- |
| TC-XX-NET-001 | 是/否 + 判定依据 | % + 选用理由 | 偏离清单 + 理由 |

Q1 回答 "是" → 该 test 违反 R4 判定口径，必须重写。
Q3 偏离清单为空或有"改成 helper"、"省略 waitForRequest" 等 → 违反 §3.2.4b，必须改回 inline bilateral。

---

> 权威文档 `automation-common-standards.md §3.2.4 / §3.2.4a / §3.2.4b` 与上方 inline 内容冲突时以该文档为准。本节是高频使用项的工作副本。

## 必读前置

1. `01-qa-execution-design/result.md`
2. `02-qa-execution-review/result.md`
3. 对应 feature 的 execution design 文档 / manifest / field matrix / automation mapping

## 本步流程约束

1. 进入 QA 动作前，必须先输出 `QA Gate`。
2. 执行前运行：`scripts/qa.sh enter <feature_slug> automation`
3. 必须使用 `qa-automation` sub-skill。
4. 只消费 reviewed execution design 的既有执行归属，不得重新决定 case 执行归属。
5. 自动化资产必须围绕当前仓库里已经存在的实现来写，不要为了 QA 流程反向设计产品行为。
6. **Playwright 和 HTTPRunner 必须在同一个 step 中同步落地**：不允许只完成 Playwright 就 complete，把 HTTPRunner 留到"后续再补"。
7. 如果某条 case 确实无法落地，必须显式标记为 `Blocked` 并在 manifest / result.md 中写明原因。
8. 完成后运行：`scripts/qa.sh complete <feature_slug> automation --artifact <path> --manifest <path>`
9. 把落地结果、自动化资产路径以及 blocker 写入当前 step 的 `result.md`。

## 门禁行为

`qa.sh complete automation` 依据 `automation-common-standards.md` §3.2.5 的门禁检查表执行硬校验（R1 / R2 / R3 / R4 + HTTPRunner body.* 断言 + teststep ↔ case_id 追溯）。规则变更以该表为准，本 prompt 不另行列出。
