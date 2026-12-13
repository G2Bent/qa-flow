---
name: qa-report
description: Use when execution results, blockers, coverage summary, and release recommendation need to be summarized into the final QA report.
---

# qa-report

## 定位

`qa-report` 负责基于完整测试基线和实际执行结果，输出最终 QA 结论。

它负责：

- 覆盖摘要
- 执行 profile 说明
- 上游风险汇总（review 阶段暴露的风险透传）
- 本轮修复记录（含熔断升级项）
- blocker / waiver / skipped 说明
- 映射漂移检查
- 发布建议

它不负责：

- 重新定义测试范围
- 用 `quick` 掩盖未完成验证
- 在缺失覆盖摘要时直接给 Pass

## 报告落盘路径（强约束）

最终 QA 报告必须落在：

```
tests/qa/reports/<feature>/<build-xxx>-qa-report.md
```

- `<feature>` 与 `tests/qa/workflows/<feature>.json`、`tests/qa/functional/<feature>/`、`tests/qa/reports/<feature>/` 保持一致
- `<build-xxx>` 为本次 build 的 tag（例如 `build-0416`），同一 build 只保留一份最终报告
- 不要把最终报告写到 `tests/qa/functional/<feature>/` 下 —— 该目录是设计与 manifest 的归属；报告统一放 `tests/qa/reports/<feature>/`
- 传给 `scripts/qa.sh complete report --artifact <path>` 与 `can-close` 的路径必须与本约定一致；现有 feature 路径已按本规则迁移。

## 报告核心原则

### 1. 报告必须区分"完整基线"和"本次执行"

报告中必须同时写清：

- 完整测试基线覆盖面
- 本次实际执行的 profile
- 本次未执行项
- 本次 blocked 项

### 2. 默认 profile 为 full

- 若执行报告未显式说明 profile，按 `full` 解释
- 若本次不是 `full/release`，必须写明原因
- 只有 `quick` 时，不得给出可 close 的最终完成结论

### 3. 所有优先级 functional case 都必须有归属

报告中必须能回答：

- 所有 functional case 是否已有执行归属
- 哪些是 `Manual`
- 哪些是 `Blocked`
- 哪些仍未自动化

### 4. 覆盖摘要基于 execution-design manifest

覆盖摘要的事实来源为 `qa-execution-design` 产出的 machine-readable manifest。

至少要汇总：

- `total_functional_cases`
- `automated_cases`（Playwright + HTTPRunner）
- `manual_cases`
- `blocked_cases`
- `total_key_fields`
- `covered_key_fields`

如果 manifest 中包含 `field_matrix`，则额外汇总 `manual_key_fields` 和 `blocked_key_fields`。

## 必填章节

最终报告必须包含：

1. `测试范围`
2. `执行 Profile`
3. `覆盖摘要`
4. `映射漂移`
5. `测试执行结果`
6. `上游风险汇总`
7. `本轮修复记录`
8. `未覆盖项与跳过项`
9. `风险与阻塞项`
10. `发布结论`

### 各章节说明

#### 测试范围

写明 feature、input artifacts、tested scope、skipped scope。

#### 执行 Profile

写明 requested_profile、effective_profile。默认 profile 为 `full`，若不是 full 必须写明原因。

#### 覆盖摘要

基于 manifest 汇总 functional case 和 key field 的覆盖数字。

#### 映射漂移

对比 functional case 归属条数与实际 test/step 数：

- 统计 `tests/qa/functional/` 下当前 feature 模块的 functional case 条数
- 统计 `tests/e2e/specs/` 下对应模块的 Playwright test 条数
- 统计 `tests/integration/` 下对应模块的 HTTPRunner step 条数

判定结果：

| 状态 | 含义 |
| --- | --- |
| `aligned` | 归属条数 = 实际 test/step 数 |
| `over-automated` | 实际 > 归属 |
| `under-automated` | 实际 < 归属 |

`under-automated` 时必须在「风险与阻塞项」中列出缺失的 case ID。

#### 测试执行结果

Playwright、HTTPRunner、Manual 的执行结果。

#### 上游风险汇总

回溯 qa-design-review 和 qa-execution-review 步骤产出的风险项、测试假设、待确认项，逐条标注当前状态：

| 风险来源 | 风险描述 | 当前状态 |
| --- | --- | --- |
| qa-design-review | ... | `已消解` / `仍存在` / `升级` |
| qa-execution-review | ... | `已消解` / `仍存在` / `升级` |

规则：
- 必须读取 review 步骤的 result.md（如 `02-qa-design-review/result.md`、`02-qa-execution-review/result.md`）
- `已消解`：开发或测试过程中已验证或修复
- `仍存在`：未处理但风险可接受，需在报告中说明
- `升级`：风险扩大或发现新影响，必须进入「风险与阻塞项」

#### 本轮修复记录

引用 `05-fix-until-full-green/result.md`，列出本轮修复的失败项：

| 失败点 | 修复轮次 | 最终状态 | 说明 |
| --- | --- | --- | --- |
| ... | 1 | `fixed` | ... |
| ... | 3 | `escalated` | 3 轮未解决，升级为人工检查 |

最终状态只能是：
- `fixed`：修复后通过
- `escalated`：达到 3 次修复上限仍未通过，停止自动修复，升级为人工检查项
- `blocked`：因环境/依赖等外部原因无法修复

`escalated` 项必须同时出现在「风险与阻塞项」中，并附上 3 轮修复的摘要记录。

#### 未覆盖项与跳过项

用一张表统一呈现：

| 项目 | 原因类型 | 说明 | 风险 | 后续动作 |
| --- | --- | --- | --- | --- |
| ... | `out_of_scope` | 不在本轮范围 | ... | ... |
| ... | `blocked` | 环境/依赖阻塞 | ... | ... |
| ... | `skipped` | profile 不要求 | ... | ... |
| ... | `manual_only` | 不适合自动化 | ... | ... |

#### 风险与阻塞项

汇总所有风险来源：上游 review 升级项、修复熔断升级项、执行 blocker、环境问题等。

#### 发布结论

只使用以下三种结论：`Pass` / `Conditional Pass` / `Fail`

## 发布结论规则

### 可以 Pass 的前提

- 至少完成一次 `full` 或 `release`
- 所有 required 节点已通过
- 所有关键 blocker 已关闭或被明确接受
- 覆盖摘要完整
- 无 `escalated` 修复项

### 只能 Conditional Pass 的情况

- 存在已接受 waiver
- 存在可接受的 Manual / Blocked 项
- 存在 `escalated` 修复项但业务方明确接受风险
- 上游 review 风险中有 `仍存在` 项但影响可控

### 必须 Fail 的情况

- 只有 `quick`
- 覆盖摘要缺失
- 关键 blocker 未关闭
- required manual checks 未完成
- 存在未被接受的 `escalated` 修复项
- final report 无法解释关键未覆盖项

## 完成检查清单

- 已声明 `requested_profile` 与 `effective_profile`
- 已说明默认 profile 为 `full`
- 已给出覆盖摘要
- 已执行映射漂移检查
- 已回溯上游 review 风险并逐条标注状态
- 已列出本轮修复记录（含 escalated 项）
- 已说明所有未覆盖项与跳过项（含 reason_type）
- 已明确 release decision
- 未把 `quick` 当成完成依据
- **报告含断言强度 lint 摘要**：mode + 与 baseline 的差值。`scripts/qa.sh can-close` 自动跑 3 条最小 lint，详见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §4。
