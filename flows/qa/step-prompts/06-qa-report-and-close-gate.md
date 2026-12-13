# Step Prompt

目标：汇总最终 QA 结果，生成 QA report，并检查当前 feature 是否满足 close gate。

## 核心原则：只要 PRD 和用例里有的，没通过就是 Bug

报告不使用"风险"、"环境限制"、"数据不充分"等模糊分类来掩盖问题。判断标准很简单：

- PRD 定义了这个功能 + 用例要求验证 + 验证没通过 → **Bug**
- 区别只在 Bug 的**原因分类**，而不是它是否算 Bug

## 要求

1. 必须同时参考：
   - `04-qa-execution-full/result.md`
   - `05-fix-until-full-green/result.md`（特别关注 `escalated` 项）
   - 当前 run 中所有相关 QA steps 的结果
   - qa-design-review 的 result.md（如存在，提取风险项和待确认项）
   - `02-qa-execution-review/result.md`（提取 execution review 风险项）
   - `.agents/skills/qa-skill/sub-skills/qa-report/SKILL.md`
2. 必须使用 `qa-report`。
3. 在进入 QA 动作前，必须先输出 `QA Gate`。
4. 执行前运行：
   - `scripts/qa.sh enter <feature_slug> report`
5. 产出最终 QA report，必须包含以下章节：
   - 测试范围
   - 执行 Profile
   - 覆盖摘要
   - 映射漂移
   - 测试执行结果
   - **Bug 清单**（核心章节）
   - **上游风险汇总**：回溯 review 步骤的风险、测试假设、待确认项，逐条标注 `已消解 / 仍存在 / 升级`
   - **本轮修复记录**：引用 fix 步骤记录，特别标注 `escalated` 项（3 轮修复未解决，需人工检查）
   - **断言强度 lint 摘要**（必填）：跑 `npx tsx scripts/lint-spec-assertions.ts --json`，记录 mode + 与 baseline 差值（仅 F1/F2/F12 三条最小 lint）。详见 [`.agents/skills/qa-skill/references/core/assertion-strength.md`](../../../.agents/skills/qa-skill/references/core/assertion-strength.md) §4。
   - 未覆盖项与跳过项
   - 发布结论

## Bug 清单章节规则

6. **所有未通过验证的用例都是 Bug。** 包括以下所有情况：
   - 自动化执行失败的用例
   - 因缺少测试数据而无法充分验证的用例
   - 因后端未实现 API 参数而功能不生效的用例
   - 因依赖模块未集成而功能不可用的用例
   - 因 connector 能力缺失而功能无法工作的用例

   只要 PRD 定义了、用例写了、但验证结果不是明确通过的，全部进入 Bug 清单。

7. Bug 清单必须逐条列出，每条包含：
   - Case ID
   - 用例名称
   - 优先级
   - 所属模块
   - Bug 原因分类（见下方分类表）
   - 具体原因描述
   - 需要谁处理（前端 / 后端 / QA / 数据准备）

8. **Bug 原因分类**：

   | 分类 | 含义 | 示例 |
   | --- | --- | --- |
   | `missing_test_data` | 测试环境缺少验证所需的数据 | 没有 unpaid 订单、没有有退货的订单 |
   | `backend_not_implemented` | 后端 API 未实现 PRD 要求的功能 | GraphQL 不支持 search/filter 参数 |
   | `frontend_not_implemented` | 前端未实现 PRD 要求的功能 | UI 入口存在但功能未接通 |
   | `dependency_not_integrated` | 依赖模块未集成 | Returns 模块未接入、Shipment 模块未接入 |
   | `connector_limitation` | 上游 connector 能力不支持 | connector 不支持 tag 筛选 |
   | `assertion_failure` | 自动化执行时断言失败 | selector 不匹配、值不符合预期 |
   | `test_infra_issue` | 测试基础设施问题（不是产品 bug） | Playwright selector 过时、等待时间不够 |

   注意：只有 `test_infra_issue` 不算产品 Bug。其余所有分类都是产品侧需要处理的问题。

9. Bug 清单必须按原因分类分组展示，每组统计数量。示例格式：

   ```markdown
   ## Bug 清单

   ### backend_not_implemented (5 bugs)

   | Case ID | 用例名称 | 优先级 | 模块 | 具体原因 | 处理方 |
   | --- | --- | --- | --- | --- | --- |
   | TC-OSR-002 | 按 Order No 搜索 | P0 | Search | GraphQL orders query 无 search 参数 | 后端 |
   | ... | | | | | |

   ### missing_test_data (9 bugs)

   | Case ID | 用例名称 | 优先级 | 模块 | 缺失数据 | 处理方 |
   | --- | --- | --- | --- | --- | --- |
   | TC-OL-VIEW-003 | Unpaid 标签页 | P0 | Views | 无 unpaid 订单 | 数据准备 |
   | ... | | | | | |

   ### Bug 汇总

   | 原因分类 | 数量 | 处理方 |
   | --- | --- | --- |
   | backend_not_implemented | 5 | 后端 |
   | missing_test_data | 9 | 数据准备 |
   | connector_limitation | 3 | 后端/平台 |
   | test_infra_issue | 0 | QA |
   | **合计** | **17** | |
   ```

10. **发布结论规则**：
    - Bug 清单中存在 `backend_not_implemented` 或 `frontend_not_implemented` → 发布结论必须为 **Not Pass**
    - Bug 清单中只有 `missing_test_data` → 发布结论为 **Conditional Pass**，注明"补充数据后重新验证"
    - Bug 清单中只有 `test_infra_issue` → 发布结论可以为 **Pass**，注明"测试基础设施待修复但不影响功能"
    - 存在未被接受的 `escalated` 项 → 发布结论不得为 `Pass`

11. 完成后运行：
    - `scripts/qa.sh complete <feature_slug> report --artifact <path> --manifest <path>`
12. 最后运行：
    - `scripts/qa.sh can-close <feature_slug>`
13. 把 QA report 路径、close gate 结果和任何 blocker 写入当前 step 的 `result.md`。
