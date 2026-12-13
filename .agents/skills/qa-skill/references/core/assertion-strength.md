# 断言强度公共标准

> 本文件聚焦**一件事**：让"功能用例 → e2e spec / HTTPRunner yaml"的翻译变成机械确定的过程。
>
> 核心思想：**把功能用例 AC 写到足够具体，下游就不会偷懒**。如果 AC 模糊、AC 只写"用户看到提示"，下游 spec 作者就有空间用 affordance-only 断言绕过；如果 AC 写到接口契约 + DOM 终态 + 持久化，下游就**没有自由度可言**。
>
> 与 [`automation-common-standards.md`](automation-common-standards.md) §1.1（第一性原则）一致。冲突时本文件优先。

## §0 为什么需要这套标准

build-004 暴露了 2 个 HIGH 级 Bug（#6 Delete stub / #7 Export CSV 422），共同特征：

- **AC 大致写对了**："#1259 从列表消失 + 刷新仍不显示"、"表头列数恰好 44"
- **但作者偷懒**写出了 `expect(modal).toBeVisible()` 和 `expect(constArr.length).toBe(44)` 这种 stub 也能 PASS 的弱断言
- 假 PASS 通过 close-gate，**漏 4 个 build**

根本原因：AC 没把"**用户事后必须能观察到什么**"和"**实现错了会怎样失败**"显式列出来，作者凭借良心选择是否补全。

解决思路（**唯一一条**）：每条 AC 必须按四层结构写完整，让下游翻译变成机械动作。

## §1 AC 四层写法（按阶段分配填充责任）

四层 AC 是一个**跨两个 QA 阶段累积填充**的契约。每条 functional case 的"预期结果"列最终包含 4 层，但每层的填入时机不同：

| Layer | 内容 | 填入阶段 | 填入时责任 skill |
| --- | --- | --- | --- |
| Layer 1 接口契约（行为级） | 触发哪类查询/变更 + 带什么条件 + 调用次数 + 成功与否 | **开发前** | `qa-case-design` |
| Layer 1 接口契约（wire-level） | 接口 operation 名 / 必传参数 / 字段路径 | **开发后** | `qa-execution-design`（落 field_matrix） |
| Layer 2 接口响应（行为级） | 查询成功无业务错误 + 结果是否满足业务条件（每条/总数） | **开发前** | `qa-case-design` |
| Layer 2 接口响应（wire-level） | status code / body 字段路径值 / `body.errors` 不存在 | **开发后** | `qa-execution-design`（落 field_matrix） |
| Layer 3 DOM 终态 | 可定位元素 / 文案 / 状态徽标 / 起点态 + 终点态 | **开发前** | `qa-case-design` |
| Layer 4 持久化校验 | 刷新页面 / 重新进入页面后状态保持 | **开发前** | `qa-case-design`（W 类必填） |

**阶段规则（硬约束）**：

- `qa-case-design` 阶段：每条 case 必须写完 **Layer 1/2（行为级）+ Layer 3 + Layer 4 + 失败前提（DOM 层）**。Layer 1/2 写**行为级**契约——触发了哪类查询/变更、带什么筛选/输入条件、调用次数、成功与否、结果是否满足业务条件（如"每条都满足 Payment=Paid"）。**不写 wire-level**（operation 名 / `variables.*` / `data.*` / 字段路径 / 默认分页值）。
- 不允许在 `qa-case-design` 阶段填具体接口 operation 名或响应字段，原因见 [`../../SKILL.md`](../../SKILL.md) §"工作流总览"硬规则"不要在开发前阶段提前设计接口测试和自动化映射"。
- `qa-execution-design` 阶段：基于开发完成后的实际实现，把 Layer 1/2 的 wire-level（operation 名 + 字段路径 + 响应字段值断言）落到**独立的 field_matrix**（在 `tests/qa/api/{domain}/`，keyed by case_id），**不回写 functional md 的 Layer 1/2**——后者保持 case-design 的行为级终态。
- `qa-execution-design` 阶段**不修改**功能 case 文件本身的其它内容（Layer 3/4、标题、ID、归属），只补 Layer 1/2。

下面每层的具体内容定义如下。**注意：下列 Layer 1/2 定义是 wire-level 终态（由 `qa-execution-design` 落到 field_matrix）；`qa-case-design` 阶段只写其行为级形态（触发什么查询 + 条件 + 调用次数 + 成功与否 + 结果满足什么），不写 operation 名 / 字段路径**：

### Layer 1 — 接口契约（动作触发了什么后端调用）

只对 R-input / W 类 case 必填；R-only 类（仅初始展示）这一层留空写"无（仅展示）"。

需要写的内容：

- **operation 名 / mutation 名**（如 `deleteOrders` / `ExportOrders` / `searchOrders`）
- **必传参数 + 字段路径**（如 `variables.ids` 包含 #1260 ID / `variables.filter.financialStatus = "paid"`）
- **请求次数约束**（如"防连续点击：单次操作最多 1 次请求"）

### Layer 2 — 接口响应（成功时响应应该长什么样）

需要写的内容：

- **status code**（一般 200）
- **`body.errors` 必须不存在**（GraphQL 接口）
- **关键字段值约束**（如 `body.data.orders.orders.every(o => o.financialStatus === "paid")`，引用 catalog 真值）

### Layer 3 — DOM 终态（动作完成后页面应该呈现什么）

需要写的内容：

- 元素出现 / 消失 / 文本内容（用具体可定位的元素，如"`#1260` 行不再出现在表格 tbody"）
- 状态徽标 / 提示 banner 文案（catalog 真值）
- 对所有 R-input / W 类必填

### Layer 4 — 持久化校验（仅 W 类）

需要写的内容：

- 刷新页面 / 重新进入页面后，状态依然如 Layer 3 所述
- 如不持久化（只刷新当前内存），写"无（不需要持久化）"

### 末尾 — 失败前提（强制）

每条 AC 末尾必须列出 ≥ 2 个"实现错误会让本 AC 哪一层不通过"，例：

```
失败前提：
  - FE 不发出 deleteOrders 请求（含 stub 实现）→ Layer 1 不满足
  - 接口收到请求但没真删 → Layer 4 不满足
  - DOM 渲染没刷新 → Layer 3 不满足
```

写不出 ≥ 2 条 = AC 没设计清楚 → 必须先回上游补 AC。

### E2E composite case 的强化（**Step 2 产物专用**）

当 case 来自 [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §1 Step 2（端到端主流程 composite case），上述 4 层 AC 必须满足以下**额外约束**——否则该 case 退化为 atomic case 的串联，失去 E2E 价值。

**阶段适用性**：本节强化约束按 §1 的阶段规则分配——`qa-case-design` 阶段填 Layer 1/2 行为级整链路序列（依次触发哪些查询/变更 + 依赖关系）+ Layer 3 / Layer 4 强化（DOM 序列 + 持久化必填 + 失败前提 ≥ 3 条覆盖中间 DOM 转换点）；`qa-execution-design` 阶段补 Layer 1 / Layer 2 的 wire-level（整链路 BFF operation 名顺序 + 每次响应字段，并追加 ≥ 1 条"任一中间 BFF 步骤错误"失败前提）。

| Layer | atomic case 要求 | E2E composite case 额外要求 |
| --- | --- | --- |
| Layer 1 接口契约（行为级 @case-design / wire-level @execution-design） | 单次查询/变更 | **case-design**：写整链路的**行为级序列**（依次触发哪些查询/变更 + 依赖关系，如：先按条件查列表 → 提交创建 → 重新查列表），**不写 operation 名**。**execution-design**：补整链路 BFF operation 名顺序（如 `1. validateHostname → 2. createCustomDomain → 3. listCustomDomains`）+ 字段路径。 |
| Layer 2 接口响应（行为级 @case-design / wire-level @execution-design） | 单次响应 | **case-design**：写每步的行为级判定（成功与否 + 结果是否满足业务条件）。**execution-design**：补每次响应字段（与 Layer 1 的 N 次 operation 一一对应），至少 1 次含**最终持久化字段**（如新建实体 id）。 |
| Layer 3 DOM 终态（case-design 阶段必填） | 单次动作的最终页面状态 | **整条流程的 DOM 序列**：流程**起点态**（如空态文案 / 列表为空）+ 中间**关键 DOM 转换点**（如 modal 打开、字段填入、提交期间 disable + spinner）+ **终点态**（如新增行显示 + 关键字段值 + 关闭 modal 后回到列表）必须都写。中间 modal / drilldown 关闭状态可省略，但**不允许只写起点态和终点态而省略中间状态**。 |
| Layer 4 持久化校验 | W 类必填、R-only 可写"无" | **永远必填**——E2E 主流程必然涉及持久化，不允许写"无（不需要持久化）" |
| 失败前提 | ≥ 2 条 | **≥ 3 条**，case-design 阶段必须覆盖"任一中间 DOM 步骤未达到预期"场景（如 modal 未打开 / 提交期间无 loading 视觉 / 终点态未刷新 / 持久化回退）；execution-design 阶段追加"任一中间 BFF 步骤错误"场景（如 Layer 1 第 2 步失败、Layer 2 partial 响应等）。 |

#### E2E case 反模式（禁止）

- ❌ Layer 1 在 case-design 阶段就硬塞具体 operation 名 → 违反 [`../../SKILL.md`](../../SKILL.md) 硬规则"不要在开发前阶段提前设计接口测试和自动化映射"
- ❌ Layer 1 在 execution-design 阶段只写最后一次 mutation（漏前面的校验 query）→ 失去整链路追溯能力
- ❌ Layer 3 只写起点态和终点态，省略中间 DOM 转换点 → 无法验证 user journey 的关键节点
- ❌ Layer 4 写"无（前端 state）"→ E2E 主流程必然涉及持久化，不允许豁免
- ❌ 失败前提全部聚焦在终点态 → 失去对中间步骤错误的覆盖
- ❌ 把多个原子 case 直接 concat 当成 E2E case → 没有整链路追溯，只是 atomic 罗列

## §2 范例对照

### 反例（build-004 实际写法）

```
TC-OD-001 删除普通订单后从列表消失
预期结果：
  1. 弹窗文案 "此操作将从系统中移除所选订单..."
  2. #1259 从列表消失
  3. 刷新仍不显示
```

**问题**：第 2、3 条像"DOM 终态"和"持久化"，但没写"FE 必须发什么请求"——给 spec 作者留下选择"只查 modal 文案就完了"的空间。

### 正例（按本标准写）

```
TC-RN-020 删除已归档笔记后从列表消失
输入：seed sample-archived（已归档笔记，无评论、不可点赞）
用户动作：
  1. 在 #1260 行勾选 row checkbox
  2. 点击批量栏 Delete 按钮
  3. 在弹出 modal 中点击 Delete 确认按钮

预期结果：

[Layer 1 接口契约]
  - 接口收到 mutation，operation=deleteNote
  - variables.ids 包含 seed sample-archived 的 id
  - 整个动作触发恰好 1 次 deleteNote 请求

[Layer 2 接口响应]
  - HTTP 200
  - body.errors 不存在
  - body.data.deleteOrders.success === true

[Layer 3 DOM 终态]
  - 弹窗文案 = "此操作将从系统中移除所选订单，不影响上游原始数据"
  - 点 Delete 确认后 modal 关闭
  - #1260 行不再出现在订单列表 table tbody

[Layer 4 持久化校验]
  - 重新加载 /os/orders 后，#1260 不在列表中

失败前提：
  - FE 不发 deleteOrders 请求（含 stub 实现）→ Layer 1 不满足
  - 请求 variables.ids 不含 #1260 → Layer 1 不满足
  - 响应 errors 字段非空 → Layer 2 不满足
  - DOM 仍显示 #1260 → Layer 3 不满足
  - 刷新后 #1260 重新出现 → Layer 4 不满足
```

下游 spec 作者面对正例 AC，**没有偷懒空间**：每个 Layer 都对应一条具体可写的断言。

## §3 下游翻译规则（spec / yaml 作者读 AC 后怎么写）

### Playwright spec 翻译

```typescript
test('TC-OD-001 ...', async ({ page }) => {
  let mutationRequest = null
  page.on('request', (r) => {
    const body = r.postData() ?? ''
    if (/deleteOrders/.test(body)) mutationRequest = r
  })

  // [用户动作 1-3] 直接映射成 click 序列
  await loadOrdersPage(page)
  await rowCheckbox(page, orderId).click()
  await page.getByRole('button', { name: /^Delete$/ }).first().click()
  await page.locator('[role=dialog]').getByRole('button', { name: /^Delete$/ }).click()

  // [Layer 1 接口契约]
  await expect.poll(() => mutationRequest, { timeout: 5_000 }).not.toBeNull()
  const reqBody = JSON.parse(mutationRequest.postData()!)
  expect(reqBody.variables.ids).toContain(orderId)

  // [Layer 2 接口响应] — 通过 waitForResponse 抓
  // (此处也可在 page.on('response') 中验)

  // [Layer 3 DOM 终态]
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(rowOf(page, orderId)).not.toBeVisible()

  // [Layer 4 持久化校验]
  await page.reload()
  await expect(rowOf(page, orderId)).not.toBeVisible()
})
```

每个 Layer 对应代码块都是机械翻译，**没有"我觉得这样断言够了"的判断**。

### HTTPRunner yaml 翻译

yaml 通常只能 cover Layer 1 / Layer 2（接口层），不能 cover Layer 3 / Layer 4（DOM 终态）。所以：

```yaml
- name: "TC-OD-001 — Layer 1+2 接口契约 + 响应（Layer 3/4 由 Playwright 担保）"
  request:
    url: /graphql
    method: POST
    json:
      query: 'mutation DeleteOrders($ids: [ID!]!) { deleteOrders(ids: $ids) { success } }'
      variables:
        ids: ["${seed_paid_unfulfilled_id}"]
  validate:
    - {check: status_code, comparator: equals, expect: 200}
    - {check: 'body.errors', comparator: not_exists}        # Layer 2
    - {check: 'body.data.deleteOrders.success', comparator: equals, expect: true}  # Layer 2
```

> 注：当前 BE 没有 deleteOrders mutation（Bug #6），上面这个 yaml step 会 fail — **这正是 R4 反推自检的体现**：测试该红就红，证明实现缺口。

## §4 兜底 lint（仅 3 条最小红线）

绝大多数"测试形态错误"由 §1 AC 写法防住。Lint 只兜底 3 类**纯代码异味**——它们与 case 设计无关，是写代码时的低级错误：

| 规则 | 含义 | 示例 |
|---|---|---|
| **F1 vacuous constant** | `expect(<literal>).toBe(<same literal>)` 或 `expect(<localConst>.length).toBe(N)` 中常量同文件定义 | `expect(44).toBe(44)` / `expect(FIELDS.length).toBe(3)` |
| **F2 空 catch 吞网络断言** | `waitForRequest` / `waitForResponse` 后接空 catch | `await responsePromise.catch(() => null)` |
| **F12 < 2 expect** | 单个 test 内业务 expect 少于 2 条 | "只 expect 一个 toBeVisible 就完了"——不可能验证动作+结果 |

**故意只留 3 条**：F1/F2/F12 是"作者就算 AC 写得对，写代码时也容易踩"的低级错误，需要机械兜住。其它"高级"问题（mutation probe、affordance-only、sentinel）由 §1 AC 写法上游解决，不需要 lint 重复检查。

## §5 节点引用矩阵（精简版）

只有 2 个节点强制依赖本标准：

| 节点 | 引用本文件第几条 | 检查动作 |
|---|---|---|
| `qa-case-design` | §1 + §2 | AC 必须按 4 层结构写；末尾必须 ≥ 2 条失败前提；写不出来 → 拒绝合并，回头补 AC |
| `qa-design-review` | §1 + §2 | review 时审 AC 是否齐 4 层；任一层缺失 → REVISE |
| `qa.sh can-close` | §4 | 跑 3 条 lint，按 `assertion-strength-config.yaml` mode 决定阻塞 |

下游 `qa-execution-design` / `qa-automation` / `qa-report` **不需要**额外引用——它们只是按 §1 AC 翻译，没有自由度，无需独立约束。

## §6 执行模式

由 [`assertion-strength-config.yaml`](assertion-strength-config.yaml) 控制：

```yaml
mode: warn-only   # 默认；lint 输出违规但不阻塞
# 或 strict      # 任一新增 error vs baseline → 拒绝 close-gate
# 或 off         # 完全跳过
```

baseline 存放在 `assertion-strength-baseline.json`（rolling 文件，永远只有一份），跑 `npx tsx scripts/lint-spec-assertions.ts --update-baseline` 滚动更新。

## §7 例外

如有正当理由临时豁免某条规则，spec 顶部加注释：

```typescript
/**
 * @lint-allow F1
 * 理由：常量数组本身就是接口契约的一部分，断言 length=44 等价于"接口契约长度匹配"
 * 关联 issue：#XXXX
 */
```

`@lint-allow` 必须 + 关联 issue；review 时人工核验合理性。
