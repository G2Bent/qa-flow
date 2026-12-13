---
name: qa-automation
description: Use when reviewed execution design results need to be converted into complete Playwright and HTTPRunner assets with full mapping closure.
---

# qa-automation

## 定位

`qa-automation` 负责把已 review 的执行设计结果落成自动化资产。

它负责：

- 将 `Playwright` 归属的 case 落成 spec
- 将 `HTTPRunner` 归属的 case 落成 YAML
- 回填 `field_matrix` 中的 `file / locator`
- 确保自动化映射闭环

它不负责重新决定执行归属。

## 核心职责

1. 所有 `must_automate` 的 functional / api case 都要落地
2. 所有 `field_matrix.status=covered` 的字段都要能追到文件和 step
3. `quick / full / release` 只是标签，不是是否落地的依据
4. 默认完成标准按 `full` 覆盖要求理解

## 既有自动化资产处理规则

当执行设计中某条 case 的最终执行归属为：

- `Playwright`
- `HTTPRunner`
- `Playwright + HTTPRunner`

进入 `qa-automation` 时，必须先检查仓库内是否已经存在对应自动化资产，再决定后续动作。

允许的处理结果只有以下三类：

1. `Reuse`
   - 已有 spec / YAML 已完整覆盖当前 case
   - 仅需在 manifest / field_matrix 中回填或确认已有落点
2. `Update`
   - 已有 spec / YAML 只覆盖部分断言，或当前需求 / 用例已发生变化
   - 必须更新现有自动化资产，而不是假设“已有文件名”就等于已覆盖
   - 若已有 Playwright 文件存在，但当前 case 没有独立 `test_title`，也属于 `Update`
3. `Add`
   - 仓库内不存在对应自动化资产
   - 必须新增 spec / YAML

若无法 `Reuse / Update / Add`，则必须明确标记为 `Blocked` 并说明原因。

不允许出现以下情况：

- case 已标成 `Playwright` / `HTTPRunner`，但未检查仓库现有资产
- 仅因仓库里“看起来有同名文件”就判定为已覆盖
- case 已进入自动化归属，却停留在“后续再补”

## Playwright 产出粒度规则

对归属为：

- `Playwright`
- `Playwright + HTTPRunner`

的 functional case，`qa-automation` 阶段必须按以下标准落地：

1. 一条 functional case 对应一个独立 Playwright `test(...)`
2. 一个 `test(...)` 只能服务一条 functional case 的主追溯关系
3. `test title` 必须能唯一追溯回 `case_id`
4. spec 文件按子模块组织，不按 smoke 汇总组织

文件组织示例：

- `order-list-search.spec.ts`
- `order-list-filter.spec.ts`
- `order-list-delete.spec.ts`

不允许继续使用“一个 `order-list-smoke.spec.ts` 覆盖整个子域、但 case 只映射到文件名”的做法作为完成说明。

## 输入与输出路径

### 输入

- execution design 产物来自 `tests/qa/functional/<feature>/`（`04-execution-manifest.json` + `05-execution-design.md`）
- functional case 基线来自 `tests/qa/functional/<feature>/02-functional-cases.md`

### 输出：tests/e2e/ 中的基础设施与生成文件

`tests/e2e/` 下的文件分为两类，qa-automation 必须区分对待：

#### 基础设施文件（不动，由通用方案维护）

| 文件 | 作用 |
| --- | --- |
| `env.ts` | 动态服务地址解析 |
| `seeds/loader.ts` | catalog typed loader：`seed(key)` 解析 catalog + `current.json` |
| `seeds/discover.ts` | seed discovery 引擎：按 `requirements.ts` 去真实环境找数据，写 `current.json` |
| `playwright.config.ts` | Playwright 配置 |
| `tests/e2e/scripts/global-setup.ts` | 全局 setup（登录态、`E2E_SEED_CMD`） |
| `package.json` | 脚本入口 |
| `.gitignore` | 忽略规则 |

qa-automation **不得修改**这些文件，除非有明确的基础设施变更需求。

#### 生成文件（由 qa-automation 根据 execution design 创建或更新）

| 目录/文件 | 作用 |
| --- | --- |
| `seeds/requirements.ts` | seed discovery 的声明（要什么数据、怎么查；非数据源） |
| `specs/live/*.spec.ts` | 根据 Playwright 归属的 case 生成；通过 `seeds/loader.ts` 的 `seed(key)` 引用 catalog |
| `specs/boundary/*.spec.ts` | 根据 mock:boundary 策略的 case 生成；仅 401 / null / empty 等真实 API 无法触发的边界 |
| `fixtures/*.ts` | 根据 boundary spec 需要的 mock 数据生成（catalog typed loader 不在此处生成） |

生成文件的规则：
- 已存在同名文件时，按「既有自动化资产处理规则」判断 Reuse / Update / Add
- 生成文件可以被后续 qa-automation 运行覆盖
- `seeds/current.json` 是 live verification 的运行时产物（drift detect 输出），不提交到 git；**不是数据源**

> 数据源是 catalog `tests/qa/test-data/seeds/catalog.json`（详见 `references/catalog-management.md`）。spec 通过 `seed(key)` 读 catalog；`current.json` 只影响同一 key 的取值优先级。

### 输出：tests/integration/

HTTPRunner YAML 写入 `tests/integration/{domain}/`，命名按模块组织。

## 前置条件

- `qa-execution-review` 已完成执行设计 review，评审结论为通过
- `qa-execution-design` 已完成
- Playwright 执行清单已 review
- HTTPRunner 执行清单已 review
- 字段覆盖矩阵已完成
- `qa-skill` 总控的 `Execution gate` 条件已核查
- 已运行：`scripts/qa.sh enter <feature> automation`

如果前置条件未满足，停止并说明原因。不允许在执行设计尚未通过评审的情况下进入脚本整理阶段。

## 硬性规则

### 1. 不允许只落 quick 子集

自动化整理必须面向完整覆盖闭环。Profile 和 smoke baseline 规则见 `qa-skill/SKILL.md`。

### 2. 所有 `must_automate` 项都必须落地或 blocked

对每个 `must_automate=true` 的 case：

- 要么存在真实文件
- 要么明确 `Blocked`
- 不允许停留在“计划中”

### 3. `field_matrix` 必须回填落点

每个 `status=covered` 的字段必须回填：

- `file`
- `locator`

其中：

- HTTPRunner 用 `step`
- Playwright 用 `test_title` 或等效标识

### 4. 文件组织按职责拆分，不按 smoke 命名

推荐拆分：

- `contract-*`
- `business-*`
- `boundary-*`
- 或按子模块拆分，例如：
  - `order-list-search.spec.ts`
  - `order-list-filter.spec.ts`
  - `order-list-delete.spec.ts`

避免把完整接口验证塞进一个 `*-smoke.yaml`。
避免把整块 Playwright 覆盖都塞进一个笼统 `*-smoke.spec.ts` 但不回填到 `test_title`。

### 5. HTTPRunner teststep 断言深度下限

每个 HTTPRunner teststep 的 `validate` 块必须满足以下最低标准：

1. **必须包含至少一条 `body.*` 路径的字段级断言**。不允许整个 teststep 只有 `status_code=200` 就算完成。
2. **field_matrix 中指向该 teststep 的 `covered` 行，必须在 `validate` 块中有对应的断言路径**。例如：如果 field_matrix 说 `orders[].orderNumber` 由 `API-OL-001` 覆盖，那 `API-OL-001` 的 validate 块中必须有对 `body.data.orders.orders[0].orderNumber` 的断言。
3. **断言类型必须与字段属性匹配**（参照 `qa-execution-design` SKILL.md §2）：
   - `required` 字段：断言非空（`length_greater_than: 0` 或等效）
   - `enum` 字段：断言值在允许范围内
   - `nullable` 字段：当值为 null 时断言 fallback 行为
   - 聚合字段：断言计算结果与来源一致
4. **`qa.sh complete automation` 门禁会自动检查**：
   - manifest 中每条 HTTPRunner 归属的 case 在 YAML 中必须有 name 包含 case_id 的 teststep
   - 每个 teststep 的 validate 块必须包含至少一条 `body.*` 断言
   - 不满足以上任一条件，门禁直接拒绝

### 6. profile 标签规则

Profile 定义见 `qa-skill/SKILL.md`。`full` 默认必须包含所有 covered 自动化项。

### 7. Live / Boundary 分类

自动化资产必须按数据来源分类：

- `specs/live/`：使用 catalog 真实数据，**禁止** `page.route()`
- `specs/boundary/`：仅用于真实 API 无法触发的边界场景（401、null 字段、空状态）

完整规则见 `references/catalog-management.md`：catalog `catalog.json` 是 source of truth；live spec 通过 `seed(key)` 取值并对 catalog 字段（`title` / `likeCount` / `commentCount` 等）做 exact-string 断言；HTTPRunner 在 `config.variables` 声明 `seed_*`、每步 minimum query + `equals` 真值；当 seed 缺失时使用 `test.skip()`（非 `test.fail()`）；真实环境只用于 `seeds/discover.ts` 的 drift 核对。

### 8. spec 写法 = AC（行为级）+ field_matrix（wire-level）的机械翻译

本节点不引入新的"断言写法"约束。spec 作者的工作是把两个上游产物机械合成，不做创造性发挥——**行为意图取自 functional md 的行为级 AC，wire-level 取自 execution-design 的 field_matrix**（functional md 的 Layer 1/2 是行为级，不含 operation 名 / 字段路径；后者按 case_id 在 field_matrix 查）：

- AC Layer 1（行为级：触发什么查询/变更 + 条件）+ field_matrix（operation 名 / `variables.*` 路径）→ spec 中 `waitForRequest` 抓对应 operation + 校验参数
- AC Layer 2（行为级：成功与否 + 结果满足什么）+ field_matrix（`data.*` 路径 / status）→ spec 中 `waitForResponse` + 校验 response.status / response.body
- AC Layer 3 → spec 中对应 DOM locator 的 `toBeVisible` / `not.toBeVisible` / `toHaveText`
- AC Layer 4 → spec 中 `await page.reload()` 后再断 Layer 3

如果 AC 缺某一层 → spec 阶段 STOP，回 case-design 补 AC，**禁止用弱断言绕过**（这是 build-004 Bug #6/#7 的根因）。

完整 AC 写法标准见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1-§3。

### 9. 性能监控强制注入（硬约束）

权威规则见 [`../../references/core/performance-monitoring.md`](../../references/core/performance-monitoring.md)。本步必须做的：

- **HTTPRunner**：每个 teststep 的 `validate` 块必须包含一行 `- {check: '${rt($response)}', comparator: less_than, expect: 700}`，或在 step 注释里加 `# rt-exempt: <reason>`（仅限标准 §2.3 列出的豁免类型）。`scripts/lint-httprunner-rt.py` 在 close-gate 强制扫，没注入会被 [CLOSE-GATE-10] 拒绝。
- **Lighthouse**：本 feature 涉及的用户可见页面必须在 `tests/performance/lighthouse/pages.<feature_slug>.ts` 登记（每条带 `feature` tag）。新建文件需配套在 `pages.ts` 加 import + 加入 `ALL_PAGES`。
- 阈值默认值不在本步决定（用 [`thresholds.ts`](../../../../../tests/performance/lighthouse/thresholds.ts) 默认值），仅在已知页面有正当理由时单步 override + 文件顶部注释说明 rationale。

## 完成检查清单

- 所有 `must_automate` 项均已落地或 blocked
- 所有归属为 `Playwright` / `HTTPRunner` / `Playwright + HTTPRunner` 的 case 都已完成 `Reuse / Update / Add / Blocked` 判定
- 所有归属为 `Playwright` / `Playwright + HTTPRunner` 的 case 都已有独立 Playwright `test_title`
- 所有归属为 `HTTPRunner` / `Playwright + HTTPRunner` 的 case 在 YAML 中都有 name 包含 case_id 的 teststep
- 所有 HTTPRunner teststep 的 validate 块包含至少一条 `body.*` 字段断言
- **所有 P0 数据交互型 Playwright spec 包含 `waitForRequest` 或 `waitForResponse` 网络契约断言**（参照 `references/core/automation-common-standards.md` §3.2.1）
- **所有对共享 live 环境写数据的资产满足 self-cleaning 标准**：数据自给、用例内 finally / YAML 末尾 cleanup step（带断言）、spec 级前缀清扫、共享状态 capture-and-restore（参照 `references/core/automation-common-standards.md` §3.5）
- 所有 `covered` 字段均能追溯到文件和 locator
- Live / Boundary 分类正确，live spec 无 `page.route()` 调用
- 自动化文件按职责拆分清楚
- manifest 已回填
