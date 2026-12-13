---
name: qa-execution-design
description: Use when QA needs to turn reviewed functional test cases and implemented behavior into complete API test cases, field coverage matrix, automation mapping, and execution profile planning after development.
---

# qa-execution-design

## 定位

`qa-execution-design` 负责开发完成后的完整执行设计。

它基于已 review 的功能测试用例和真实实现，产出：

- 完整接口测试用例
- 完整字段覆盖矩阵
- 自动化文件映射
- Playwright / HTTPRunner 执行清单
- execution profile 计划

Profile 定义和 smoke baseline 规则见 `qa-skill/SKILL.md`。

## 核心职责

1. 所有优先级的 functional case 都必须有执行归属
2. 所有关键字段都必须进入 `field_matrix`
3. 所有 `must_automate` 项都必须进入自动化计划或 blocker
4. 输出必须支持后续 `qa.sh` 做硬门禁检查

## 输入与输出路径

### 输入：functional case 来源

functional case 的唯一事实源是 `tests/qa/functional/`，按以下规则定位：

1. 先读取 `tests/qa/functional/README.md` 了解目录结构
2. 按 `{domain}/{module}/` 定位当前 feature 对应的模块子目录
3. 读取模块子目录下所有 `.md` 文件中的 10 列标准表格作为 functional case 基线
4. 读取 catalog `tests/qa/test-data/seeds/catalog.json` 拿到 case 引用的真值数据
5. 若 discovery 快照存在（`tests/e2e/seeds/current.json`），同时读取以获取 drift / 缺口标记

不允许从其他位置读取功能用例。

### 输出：execution design 产物

执行设计产物与功能用例**放在同一个 feature 目录**，按阶段编号，不为执行设计另开一个 API 专用目录：

```
tests/qa/functional/<feature>/
  00-requirement-clauses.md
  00-behavior-model.yaml
  01-gap-analysis.md
  02-functional-cases.md
  03-case-review-design.md
  04-execution-manifest.json      ← 本节点产出（machine-readable）
  05-execution-design.md          ← 本节点产出（执行设计文档）
  06-case-review-execution.md
```

`complete` 时显式传路径：`--artifact 05-execution-design.md --manifest 04-execution-manifest.json`。

## 前置条件

使用本 skill 前，以下条件必须满足：

1. `qa-case-design` 已完成
2. 功能测试用例已通过 `Design review`
3. 已读取 `tests/qa/functional/README.md`，了解目录结构
4. 已定位到 `tests/qa/functional/{domain}/{module}/` 下的 functional case 基线
5. 当前功能已有真实实现可供分析
6. 已能读取当前页面行为、接口结构、响应字段和数据模型
7. `qa-skill` 总控已明确进入 `Execution gate`
8. 已运行：
   - `scripts/qa.sh enter <feature> execution-design [--frontend] [--backend]`
   - `scripts/qa.sh route <feature>`

若上述条件不满足，应停止执行，并明确说明缺失项。

## 硬性规则

### 1. 所有 functional case 都必须有执行归属

每条 functional case 最终都必须归属到以下之一：

- `Playwright`
- `HTTPRunner`
- `Playwright + HTTPRunner`
- `Manual`
- `Blocked`

不允许出现无归属 case。

### 1A. Playwright 归属必须细化到一条 case 对应一个 test

对最终执行归属为：

- `Playwright`
- `Playwright + HTTPRunner`

的 functional case，执行设计阶段必须满足：

- 每条 case 都映射到一个独立的 Playwright `test(...)`
- 不允许多条 functional case 共享同一个 Playwright `test_title`
- 自动化映射必须写明 `file + test_title`
- 不允许只写一个笼统的 spec 文件名

文件粒度要求：

- spec 文件按子模块组织
- 一个子模块一个文件
- 不要求“一条 case 一个文件”

推荐示例：

- `order-list-search.spec.ts`
- `order-list-filter.spec.ts`
- `order-list-delete.spec.ts`
- `order-detail-timeline.spec.ts`

也就是说，允许“同一子模块多个 case 进入同一个 spec 文件”，但每条 case 仍必须有自己独立的 `test_title`。

### 2. 接口测试用例必须逐字段设计

不得只写：

- 请求成功
- 返回 200
- 字段存在

必须逐字段覆盖：

- required
- type
- nullable
- enum
- format
- length / range
- fallback
- aggregation
- consistency

### 3. 必须输出完整字段覆盖矩阵

每个关键字段都必须写明：

- `field_path`
- `data_type`
- `required`
- `nullable`
- `business_rule`
- `covered_by_api_case`
- `automation_type`
- `file`
- `locator`
- `status`
- `blocked_reason`

### 4. execution profile 只影响运行，不影响设计范围

Profile 定义见 `qa-skill/SKILL.md`。设计时必须按完整覆盖设计，不允许因为后续只跑 `quick` 而缩减字段或用例。

### 5. 必须消费 catalog + seed verification 结果

数据层规则见 `references/catalog-management.md`。catalog `tests/qa/test-data/seeds/catalog.json` 是测试数据 source of truth；真实环境只用于 drift 核对（`tests/e2e/seeds/discover.ts`）。执行设计必须：

- 读取 catalog `<domain>.json`，将每个 functional case 关联到具体 seed key
- 读取 `tests/e2e/seeds/current.json` 的 `unmatched[]`（catalog 也无法覆盖的 seed key），把对应 case 标 `data_insufficient: true` 或 `Blocked`（按 `data_insufficient_cases` / `environment_blocked_cases` 规则区分）
- 在 field_matrix 中标注数据来源（取值集合）：`catalog` / `setup-api` / `mock:boundary`
  - `catalog`：默认值，spec 通过 typed loader 引用 catalog 字段
  - `setup-api`：测试自己 setup-api 注入的独立 fixture
  - `mock:boundary`：仅 401 / null / empty 等真实 API 无法触发的边界场景
- field_matrix 字段断言期望值优先引用 catalog 中的 `displayXxx` 真值

若 catalog 不存在对应 domain 的 `<domain>.json`，应在 blocker 中说明"catalog 缺失"，回到上游补 catalog 再继续；不要在 execution-design 阶段临时凭空写期望值。

### 6. Layer 1/2 wire-level 落 field_matrix，不回写 functional md

functional md 的 Layer 1/2 是 `qa-case-design` 的**行为级终态**（触发什么查询 + 带什么条件 + 调用次数 + 成功与否 + 结果满足什么）。本阶段对它的处理是**只读不写**：

- **读** functional md 的行为级 Layer 1/2 + 真实实现，把对应 **wire-level**（operation 名 / `variables.*` 入参路径 / `data.*` 响应路径 / status code / `body.errors`）落到**独立的 field_matrix**（`tests/qa/api/{domain}/`），按 `case_id` 关联
- **不回写** functional md 的 Layer 1/2——它永远保持行为级，不被 wire-level 覆盖（与本 skill §"执行设计产物不得写入 tests/qa/functional/" 一致）
- 下游 `qa-automation` 生成断言时：wire-level（operation / 字段路径 / 响应值）取自 field_matrix，行为级意图 + Layer 3/4 DOM 断言取自 functional md

本条与 [`../../references/core/assertion-strength.md` §1](../../references/core/assertion-strength.md) 阶段分配、[`../../references/process/case-design-workflow.md` §1.5](../../references/process/case-design-workflow.md) 衔接契约一致。

## 输出要求

执行本 skill 时，必须输出：

1. 完整执行设计文档
2. 完整字段覆盖矩阵
3. 自动化文件映射
4. execution profile 计划
5. 机器可读 manifest

## 完成检查清单

- 所有优先级 functional case 均有执行归属
- 所有 `Playwright` / `Playwright + HTTPRunner` case 均已细化到独立 `test_title`
- 所有关键字段均已进入 `field_matrix`
- 所有 `blocked` 均有理由
- 所有 `must_automate` 项均已进入自动化计划或 blocker
- 默认 profile 已标记为 `full`
- 文档与 manifest 一致
