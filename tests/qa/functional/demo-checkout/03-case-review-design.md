# 用例评审（设计阶段）：结算页优惠码

- 评审对象: `tests/qa/functional/demo-checkout/02-functional-cases.md`
- 评审人: demo-reviewer
- 被审节点作者: demo-author
- 评审日期: 示例数据

## 检查项

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 条款覆盖完整性 | 通过 | `tests/qa/functional/demo-checkout/00-requirement-clauses.md`；`cmd: python3 scripts/derive-obligations.py demo-checkout` 输出 17/17 |
| 行为模型义务覆盖 | 通过 | `tests/qa/functional/demo-checkout/00-behavior-model.yaml` 派生 17 条，uncovered 0 |
| 用例表格式与场景类型 | 通过 | `tests/qa/functional/demo-checkout/02-functional-cases.md` 为 10 列，场景类型仅取 4 个合法值 |
| 执行归属明确 | 通过 | `tests/qa/functional/demo-checkout/04-execution-manifest.json` 中 14 条均有 execution_type |
| 边界与非法输入 | 通过 | TC-DEMO-009 / TC-DEMO-011 / TC-DEMO-013 / TC-DEMO-014 覆盖面额上下界、非数字、空值 |
| 待确认项是否阻断 | 通过 | `tests/qa/functional/demo-checkout/01-gap-analysis.md` 的 Q1/Q3 不阻断设计，仅阻断发布结论 |

## 评审意见（不影响结论）

- TC-DEMO-004 与 TC-DEMO-005 建议在接口层用同一份 YAML 参数化，避免 clamp 逻辑两处各写一遍。
- TC-DEMO-003 的「无残留已优惠文案」需要断言文案消失，不能用「金额正确」代替。

## 评审发现

零发现。示例产物是按模板正向写出来的，没有与实际需求冲突的地方。查证范围：

- `tests/qa/functional/demo-checkout/02-functional-cases.md` 全文，逐行比对 AC 引用
- `tests/qa/reports/demo-checkout/coverage-obligations.md` 的 uncovered 一节为空
- `cmd: python3 scripts/derive-obligations.py demo-checkout --strict` 退出码 0

## 结论

- 评审结论: Pass
- 允许进入开发与执行设计
