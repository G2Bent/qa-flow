# 接口测试用例与执行设计

用于把接口契约、后端变更、数据正确性风险整理成可 review 的完整接口测试设计、字段覆盖矩阵和 HTTPRunner / Playwright 自动化映射。

## 触发条件

以下任一情况默认进入这条链路：

- 后端接口新增或变更
- 校验逻辑变化
- 聚合结果变化
- 报表接口变化
- 数据正确性缺陷修复

## 设计目标

- 接口测试设计必须完整，不再以 smoke 作为基线
- 自动化交付必须覆盖所有 `must_automate` 项
- 默认执行 profile 为 `full`
- `quick` 只是快速反馈子集，不是完成标准
- 输出必须能直接落到可执行资产和关闭门禁

## 硬性规则

### 1. 先设计完整接口用例，再整理自动化

顺序固定为：

1. 输出完整接口测试用例
2. 输出完整 `field_matrix`
3. 输出自动化文件映射
4. review 通过后再整理自动化
5. 执行时默认跑 `full`

### 2. 每个关键字段必须进入 `field_matrix`

接口测试不能只按接口或主流程写。

每个关键字段至少要记录：

- `field_path`
- `data_type`
- `required`
- `nullable`
- `enum_or_format`
- `length_or_range`
- `default_or_fallback`
- `business_rule`
- `covered_by_api_case`
- `automation_type`
- `file`
- `locator`
- `status`

### 3. 必填、类型、枚举、nullable、fallback 必须显式覆盖

至少根据实际接口覆盖：

- 必填字段缺失
- 字段类型错误
- 非法枚举值
- `null` 与字段缺失差异
- 空数组 / 空对象是否合法
- fallback 是否符合约定
- 长度与范围限制
- 聚合与明细一致性

### 4. 错误响应必须校验结构

不能只校验状态码。

至少按实际接口覆盖：

- `status_code`
- `meta.code`
- `meta.type`
- `meta.message`
- `errors[]`
- `errors[].field`
- `errors[].info`

### 5. 自动化映射必须闭环

凡 `must_automate=true` 的 case，都必须满足：

- 能追溯到 `field_matrix`
- 能追溯到自动化文件
- 能追溯到具体 step 或 test title

### 6. Profile 规则

- `quick`
  - 仅显式请求时可用
  - 只用于开发中快速反馈
- `full`
  - 默认 profile
  - 作为开发完成后的标准执行口径
- `release`
  - 在 `full` 基础上增加 required manual checks

## 输出检查清单

结束前确认：

- 已生成完整接口测试用例
- 已生成完整 `field_matrix`
- 所有优先级的 functional case 均有执行归属
- 所有关键字段均已标记为 `covered / manual / blocked`
- 所有 `blocked` 均有原因
- 所有 `must_automate` 项均已映射到文件或 blocker
- 输出中不再使用 smoke baseline 作为完成标准
