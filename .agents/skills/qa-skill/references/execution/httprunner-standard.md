# HTTPRunner 规范

当 QA 判断需要为接口、聚合逻辑、报表接口或数据正确性问题补自动化时，默认优先使用 HTTPRunner。

## 总控优先级

本文件只定义 HTTPRunner 的编写与执行模式，不覆盖 `qa-skill` 总控门禁。

始终遵守：

- 先输出 `QA Gate`
- 先完成 Preflight 和 review gate
- 先生成接口测试用例并完成用户 review
- 未经用户确认，不进入实际执行
- 有 blocker、失败项或关键缺口时，不给出“可以发布”
- 每次执行前重新读取当前仓库最新的 HTTPRunner 规范和模板，不复用旧假设
- Profile 定义见 `qa-skill/SKILL.md`

## 目录结构

新建或重构时，按业务 + 子模块组织，**与 Playwright spec / functional markdown 保持同粒度同命名**：

```text
tests/
  integration/
    <business_name>/
      <business_name>-<sub_module>.yaml
```

例：

```text
tests/integration/my-feature/
  order-detail-overview.yaml
  order-detail-timeline.yaml
  note-detail-comment.yaml
  order-detail-returns.yaml
  order-list-order-sync.yaml
  order-list-core.yaml
  order-list-delete.yaml
  order-list-csv-export.yaml
  order-list-search.yaml
  order-list-views-tabs.yaml
  order-list-filter.yaml
```

### 同粒度同命名规则

| Functional markdown | Playwright spec | HTTPRunner YAML |
| --- | --- | --- |
| `tests/qa/functional/<domain>/<area>/<NN>-<sub_module>.md` | `tests/e2e/specs/live/<area>-<sub_module>.spec.ts` | `tests/integration/<domain>/<area>-<sub_module>.yaml` |

例：`note-detail/10-comment-card.md` ↔ `note-detail-comment.spec.ts` ↔ `note-detail-comment.yaml`。

### 反模式（禁止）

- ❌ 一个 YAML 跨多个子模块（例如 `order-detail.yaml` 同时塞 OV / TL / SC / RT 24 步）：失败定位差、3-way alignment 无法对齐、PR review 噪声大
- ❌ 一个子模块多个 YAML（例如 `comment-1.yaml` / `comment-2.yaml`）：人为切分破坏 case 对应关系
- ❌ YAML 名与对应 Playwright spec 名不一致（例如 yaml=`comments.yaml` 而 spec=`note-detail-comment.spec.ts`）

### 重复 `config.variables` 的处理

每个 YAML 顶部 `config.variables` 的 seed_* 声明会重复多次（HTTPRunner 没有 import 机制）。**接受这点重复**，换文件粒度对齐。所有 YAML 内的 seed key 必须与 catalog `tests/qa/test-data/seeds/catalog.json` 保持一致；catalog 改 ID 时所有 YAML 同步更新（grep 即可定位）。

### 历史目录布局兼容

如果仓库已有稳定且被团队接受的旧 HTTPRunner 目录布局（早于本规则），引入新功能时仍按本规则建新文件，不强制把旧文件全部重排——除非用户显式要求重构。

## 编写原则

- 一个 testcase 覆盖一个主场景
- 一个用户旅程对应一个 YAML 文件
- contract、business-rule、boundary、defect-regression 分开组织
- 默认使用链路型结构：`Setup -> Action -> Assert -> Cleanup`
- `config` 和 `teststeps` 是唯一可执行骨架
- 文件级和步骤级长说明统一写在 YAML 注释中
- `extract` 和响应断言统一使用 JMESPath
- 数组下标统一使用 `[0]`，不要写 `.0`
- 不要只断言“字段存在”；必须断言本次需求关键规则
- 如果这条用例会创建、同步、筛选、删除对象，就必须把这些阶段放进同一个 YAML
- 测试结束后的 cleanup 默认必填；若无法自动 cleanup，必须在 QA Gate 里明确标记风险
- 优先使用 HTTPRunner 内建函数和断言，不要先发明自定义插件

## YAML 注释块规则

每个 YAML 文件顶部都必须包含文件级注释块：

- `Summary`
- `Description`
- `User Flow`
- `Data Lifecycle`

每个测试步骤前都必须包含步骤级注释块：

- `Step Summary`
- `Step Description`

注释应足够精确，使评审人无需先看请求体细节，也能理解业务意图。

## 生成规则

新建流程文件时，从 `../../assets/httprunner-template.yml` 作为起始模板。

修改已有用例时：

- 先检查当前 YAML
- 先确认当前仓库最新规范是否仍允许复用现有目录布局
- 除非用户要求更大范围重构，否则保留业务边界、文件名和路由覆盖范围
- 如果 YAML 已可执行，只是缺少说明性注释，则先补注释，不改逻辑
- 如果 YAML 可执行，但流程范围不对，优先用最小改动使其符合业务流程

## 参考资料

写 YAML 时优先参考：

- `../../api_references/httprunner-baseline.md`
- `../../api_references/builtin-functions.md`
- `../../api_references/builtin-validators.md`
- `../../api_references/jmespath-syntax.md`

## 执行顺序

1. 先输出接口自动化设计，交给用户 review
2. 默认把造数、动作、全量校验和 cleanup 写进同一个流程文件
3. 用户确认后，再整理 testcase 或对应模板
4. 用户明确确认执行后，再运行 `hrp pytest`
5. 如果接口改动影响用户可见结果，再继续执行 E2E / 页面验证

## hrp Go 版已知差异

本 kit 按 Go 版 HTTPRunner（`hrp` 二进制）约定编写，它与 Python 版行为有以下差异（若你的团队用自建 fork，以实际版本为准）：

### 1. JMESPath `|length` 不可用

Go 版 hrp 不支持 JMESPath 管道语法 `body.data.orders|length`，会返回 `null`。

必须使用 hrp 内建的 length 类断言：

```yaml
# WRONG — 返回 null，断言失败
- gt: ["body.data.orders.orders|length", 0]

# CORRECT
- length_greater_than: ["body.data.orders.orders", 0]
- length_equals: ["body.data.orders.orders", 5]
```

### 2. `type_match` 对 JSON number 返回 `int64`

Go 反序列化 JSON number 为 `int64`，不是 `int`。`type_match` 断言对 `"int"` 会失败。

不要用 `type_match` 校验整数字段，改用值范围断言：

```yaml
# WRONG — int64 ≠ int，断言失败
- type_match: ["body.data.count", "int"]

# CORRECT
- greater_or_equals: ["body.data.count", 0]
```

### 3. GraphQL `variables` 对象的键会被 hrp 变量替换

hrp 会扫描 YAML 中所有 `$key` 形式的字符串并尝试变量替换。GraphQL 请求中 `variables` 对象的键名（如 `page`、`limit`）会被误认为 hrp 变量引用，导致 `variable not found` 错误。

必须把 GraphQL 变量值内联到 query 字符串中，不使用 `variables` 对象：

```yaml
# WRONG — hrp 会尝试解析 $page 和 $limit 为 hrp 变量
json:
  query: |
    query ($page: Int, $limit: Int) {
      orders(page: $page, limit: $limit) { total }
    }
  variables:
    page: 1
    limit: 20

# CORRECT — 值直接内联到 query
json:
  query: |
    {
      orders(page: 1, limit: 20) { total }
    }
```

对需要动态值的场景，使用 `${ENV(var)}` 内联：

```yaml
json:
  query: |
    {
      orderDetail(id: "${ENV(order_id)}", organizationId: "${ENV(organization_id)}") { id }
    }
```

## 运行方式

仅在 execution gate 放行后运行。使用 Go 版 `hrp` 二进制时，**入口统一为 `hrp pytest`**：

- 运行单个测试文件：`hrp pytest path/to/testcase.yaml`
- 运行目录下所有测试：`hrp pytest path/to/directory`
- 同时运行多个文件：`cd <dir> && hrp pytest a.yaml b.yaml`

> 历史文档曾使用 `hrp run`，已统一替换为 `hrp pytest`。`hrp run` 在当前 fork 下对 validator 解析行为不同，会让 catalog-driven `equals` 断言以非预期方式通过或失败，**不再使用**。

## 输出

使用：

- `../../assets/httprunner-template.yml`
