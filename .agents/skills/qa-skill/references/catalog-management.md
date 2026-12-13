# Seed / Catalog 数据管理

本文件是测试数据的唯一权威参考：从哪来、长什么 schema、怎么被用例消费、怎么检测漂移。

> **范围边界**：本文件管**数据层**——数据从哪来、怎么取、断言时怎么引用真值。
> 断言强度规则（R0–R4 网络契约断言、弱断言清单、并发模板）在 [`core/automation-common-standards.md`](core/automation-common-standards.md)，本文件不复述。
> 两者的关系：本文件决定「断言什么值」，automation-common-standards 决定「断言怎么写才算强」。

## 0. 断言以用例设计为真值（最高优先级原则）

**断言的来源永远是用例设计，不是实现今天碰巧返回什么。**

1. **用例设计 = catalog 字段值 = 测试断言**。三方一致是默认期望。
2. **实现偏离 = 测试失败 = 真缺陷**。失败本身就是测试的功能。
3. 不要因为「接口返回 X 所以断言 X」。设计是「Pending approval」而接口返 raw `submitted`，测试就该断言「Pending approval」并失败——失败信号是「实现没满足设计」。
4. 不要因为「前端渲染 Y 所以断言 Y」。设计是 `$1,234.56`，前端漏了千分位，测试就该断言 `$1,234.56` 并失败。

### 反模式

- ❌ 看到接口返回 `"refunded"` 就在接口用例里写 `equals: "refunded"`——实现驱动断言
- ❌ 看到前端渲染 raw enum `"submitted"` 就把 spec 改成 `getByText("submitted")`——放弃用例设计
- ❌ 「前端暂时没实现，先断言它当前的样子，后续再改」——sentinel 式 RED 才是正确产出
- ❌ catalog 没有该字段就抓当前值倒灌进 catalog——catalog 必须从 PRD / 设计反推

### 正确实践

- ✓ catalog 字段从 PRD / 设计稿 / 用例描述反推（「展示 Pending approval」→ `displayReturnStatus: "Pending approval"`）
- ✓ 真实环境探查只用于**验证** catalog 是否仍可复现（drift detection），不用于决定字段值
- ✓ 用例失败 = 实现与设计的差异点，写进 `result.md` 的风险段
- ✓ 设计未定时，catalog 字段显式标 `data_insufficient` / `pending_design`，不允许拿实现值占位

### 两层断言的分工

| 层 | 断言什么 | 来源 |
|---|---|---|
| 接口用例（HTTPRunner / pytest） | 契约可验证的字段（raw enum、ID、数值、数组结构） | catalog 真值 |
| Playwright | 用户可见的展示字段（标签文案、格式化字符串、计数） | catalog 真值 |

两层都按 catalog 断言，不被实现牵着走。用例只关心前端显示时，就只在 Playwright 里存在，不为它强写 raw enum 断言。

## 1. 三种造数策略（按优先级）

| 优先级 | 策略 | 何时用 | 落点 |
|---|---|---|---|
| 1 | **API 造数** | 系统支持创建/重置测试数据；需要控制精确边界（空列表、超长标题、4 标签） | `qa.env` 的 `E2E_SEED_CMD`，如 `npm run seed:qa`；`global-setup.ts` 登录后执行一次 |
| 2 | **seed discovery** | 数据量大、造数成本高，只能从真实环境「找」出现成数据 | `tests/e2e/seeds/requirements.ts` 声明 → `npx tsx seeds/discover.ts` → 写 `seeds/current.json`（gitignore） |
| 3 | **静态 catalog** | 环境不可达、扫不到，但用例仍需可跑 | `tests/qa/test-data/seeds/catalog.json`（入库） |

三者可叠加：catalog 给基准值，discovery 给真实值，API 造数控制边界。**loader 的优先级是 catalog > current.json**，所以 catalog 里放可复现的基准，不要放随手从线上抓的值。

造数**不是独立节点**：声明在 `execution-design`（`field_matrix` 标注每条用例的数据来源），实现在 `automation`（脚本、fixture、reset 入口），验证在 `execution`（真跑 + 基线 diff）。

## 2. 目录结构

```
tests/qa/test-data/seeds/
└── catalog.json              # 入库的兜底真值（source of truth）

tests/e2e/seeds/
├── requirements.ts           # 声明「我要什么数据」（你要改的就是这个）
├── discover.ts               # 通用发现引擎，输出 current.json
├── loader.ts                 # seed(key) / hasSeed(key) / semantic(key)
└── current.json              # 运行时产物，gitignore
```

业务域变大后可拆成 `seeds/<domain>.json`，本文以单文件 `catalog.json` 为例。

## 3. Schema 约定

### 3.1 必备结构

```json
{
  "seeds": [
    {
      "seedKey": "sample-active",
      "notes": "已发布、可被点赞的笔记",
      "status": "active",
      "envs": { "staging": { "likeCount": 88 } }
    }
  ]
}
```

- `seedKey`：稳定标识符。**用例里只写它**；实例值（`n001`）只出现在 catalog 与代码里
- `notes`：人类可读语义，让人一眼看出这条 seed 代表什么场景
- `envs.<env>`：只放与基准不同的字段，loader 做深合并
- 同一 `seedKey` 在 catalog 与 `current.json` 里必须指向同一种业务状态，否则算 drift

### 3.2 期望值字段

断言需要的展示字段（计数、格式化文本、时间）应在 catalog 中显式给出，例如 `likeCount: 88`、`displayTime: "3 天前"`。不允许让脚本自己推算「应该是几」。

### 3.3 字段缺失或为 null

真实接口里确实允许为 null 的字段（例如未登录时的 `viewerLike`），必须有单独的边界用例覆盖，不能因为「取不到」就不写用例。

## 4. Typed Loader

### 4.1 当前实现

`tests/e2e/seeds/loader.ts`：

```ts
import { seed, hasSeed, semantic } from './loader'

const note = seed('sample-active')        // catalog 优先，回退 current.json，都没有则抛错
if (hasSeed('sample-tagged-4')) { ... }    // 条件用例先守卫，不要直接 seed()
const label = semantic('sample-active')    // { seedKey, notes }
```

### 4.2 接入约束

- spec 只能通过 `seed(key)` 取值，**不得**自己 `readFileSync('.../catalog.json')`
- key 必须先在 catalog 或 requirements 里声明；引用不存在的 key，`lint-manifest` 应报错
- 条件不满足时用 `test.skip()`，**不要** `test.fail()`

## 5. Playwright 接入规则

- `specs/live/`：用 catalog 真值断言，**禁止** `page.route()` 造假数据
- `specs/boundary/`：允许 `page.route()`，仅用于 401 / null / empty 这类真实接口无法触发的场景
- 断言值直接引用 `seed(key)` 的字段，不从接口实时拉取后再断言
- 禁止硬编码笔记 id、标题、计数

```ts
test('TC-RN-006 信息流按热度排序', async ({ page }) => {
  const s0 = seed('sample-hottest')
  await page.goto('/feed?sort=hottest')
  await expect(page.getByTestId(`note-card-${s0.noteId}`)).toBeVisible()
  await expect(page.getByTestId(`note-like-${s0.noteId}`)).toHaveText(String(s0.likeCount))
})
```

## 6. 接口用例接入规则

- 每个 step 用**最小 query**（只取断言需要的字段）
- 期望值用 per-case 的 `equals` 指向 catalog 字段，而不是 `length_greater_than: 0`
- step name 必须含 Case ID（`TC-RN-006`），让 manifest 校验与三方对齐可机器追溯

### 6.1 反模式

- `length_greater_than: 0` 作为唯一断言：等于没断言
- 一个大 query 拉全字段，只断言 `status_code=200`：把接口用例当 smoke 用
- `equals` 期望值与 catalog 不一致：要么改 catalog（实现是对的），要么修实现（catalog 是对的）；不允许「反正能跑过就改 expect」

## 7. Drift 检测责任分工

| 阶段 | 谁做 | 做什么 |
|---|---|---|
| `case-design` | 用例作者 | 只写 `seedKey`；需要的 key 不在 catalog 时，先补 catalog 再继续 |
| `execution-design` | QA | `field_matrix` 标注每条用例的数据来源：`catalog` / `setup-api` / `mock:boundary` |
| `automation` | QA | 落 loader 调用、`requirements.ts`、`E2E_SEED_CMD`；保证引用的 key 能解析 |
| `execution` | QA | 真跑；对比 `current.json` 与 catalog；把漂移写进 `result.md` |

| Drift | 处理 |
|---|---|
| 真实环境返回值 ≠ catalog 字段 | P0：要么修 catalog（真实环境是对的），要么修实现（catalog 是对的）。不允许 hand-wave |
| 真实环境找不到对应数据 | loader 回退 catalog 值，报告注明「本轮用的是 catalog 值」 |
| 两边都没有 | 标 `data_insufficient` 或 `environment_blocked`，写进报告风险段 |

## 8. 谁有权改 catalog

- **新增 seedKey**（产品场景增加）：QA + 该 feature 的产品负责人共同确认
- **新增期望值字段**：写该 spec 的 QA 自行加，PR 内附 spec diff
- **改 seedKey 名 / 改语义**：必须评审，会触发功能用例 / Playwright / 接口用例三方同步改

## 9. 与其他文档的关系

| 文档 | 职责 |
|---|---|
| 本文件 | 数据层：从哪来、什么 schema、怎么取、怎么断言 |
| `core/automation-common-standards.md` | 断言强度：R0–R4 网络契约断言、弱断言清单 |
| `execution/playwright-rules.md` | Playwright 工程规则：选择器、命名、文件粒度、`test.skip` 作用域 |
| `execution/httprunner-standard.md` | HTTPRunner 工程规则：YAML 结构、运行方式 |
| `design/functional-cases.md` | 功能用例的 10 列表格规则 |
| `docs/INTEGRATION.md` | 三种造数策略的接入方式与 `qa.env` 变量 |

冲突时：数据源与引用规则以本文件为准；断言强度问题以 `automation-common-standards.md` 为准。
