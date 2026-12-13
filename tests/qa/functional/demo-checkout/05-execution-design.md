# 执行设计：结算页优惠码（demo-checkout）

- 用例来源: tests/qa/functional/demo-checkout/02-functional-cases.md
- 机器可读契约: tests/qa/functional/demo-checkout/04-execution-manifest.json
- 用例总数: 14（P0 4 / P1 6 / P2 4）

## 执行设计范围

- 覆盖范围：结算页优惠码的抵扣计算、失效拒绝、自动应用开关、券面额输入域边界。
- 执行方式：Playwright 覆盖前端交互与提示文案，HTTPRunner 覆盖接口金额与字段契约，其余 3 条人工用例（自动应用开关）保留人工执行。
- 不覆盖范围：支付链路、多券叠加、券审批流（与用例文档「风险和不覆盖项」一致）。

## 功能用例执行归属映射

| 用例ID | 优先级 | 执行归属 | 落点 |
| --- | --- | --- | --- |
| TC-DEMO-001 | P0 | Playwright | coupon.spec.ts |
| TC-DEMO-002 | P0 | Playwright | coupon.spec.ts |
| TC-DEMO-003 | P1 | Playwright | coupon.spec.ts（待补） |
| TC-DEMO-004 | P0 | HTTPRunner | demo-coupon.yml |
| TC-DEMO-005 | P0 | HTTPRunner | demo-coupon.yml |
| TC-DEMO-006 | P1 | 人工 | 手工验证清单 |
| TC-DEMO-007 | P1 | 人工 | 手工验证清单 |
| TC-DEMO-008 | P2 | 人工 | 手工验证清单 |
| TC-DEMO-009 | P1 | HTTPRunner | demo-coupon.yml |
| TC-DEMO-010 | P2 | HTTPRunner | demo-coupon.yml |
| TC-DEMO-011 | P1 | HTTPRunner | demo-coupon.yml |
| TC-DEMO-012 | P2 | HTTPRunner | demo-coupon.yml |
| TC-DEMO-013 | P2 | Playwright | coupon.spec.ts（待补） |
| TC-DEMO-014 | P1 | Playwright | coupon.spec.ts |

## 接口测试用例

| 接口用例 | 接口 | 断言要点 |
| --- | --- | --- |
| TC-DEMO-004 | POST /api/coupon/apply | 面额 100 / 小计 20 → discount=20、order_total=0，不得为负 |
| TC-DEMO-005 | POST /api/coupon/apply | 面额 50 / 小计 100 → discount=30、order_total=70 |
| TC-DEMO-009 | POST /api/coupon/config | amount=1 保存成功，回读 amount=1 |
| TC-DEMO-010 | POST /api/coupon/config | amount=0 → 400，error.code=AMOUNT_BELOW_MIN |
| TC-DEMO-011 | POST /api/coupon/config | amount=500 保存成功 |
| TC-DEMO-012 | POST /api/coupon/config | amount=501 → 400，error.code=AMOUNT_ABOVE_MAX |

## 字段覆盖矩阵

| 字段路径 | 接口 | 类型 | 优先级 | 状态 | 落点 |
| --- | --- | --- | --- | --- | --- |
| body.data.coupon.code | POST /api/coupon/apply | string | P0 | covered | demo-coupon.yml |
| body.data.coupon.discount | POST /api/coupon/apply | number | P0 | covered | demo-coupon.yml |
| body.data.coupon.applied | POST /api/coupon/apply | boolean | P0 | covered | demo-coupon.yml |
| body.data.order_total | POST /api/coupon/apply | number | P0 | covered | demo-coupon.yml |
| body.data.coupon.amount | POST /api/coupon/config | number | P1 | covered | demo-coupon.yml |
| body.error.code | POST /api/coupon/apply | string | P2 | covered | demo-coupon.yml |
| couponError | GET /checkout | string | P1 | covered | coupon.spec.ts |
| body.data.coupon.stackable | POST /api/coupon/config | boolean | P2 | blocked | 见 manifest blocked_reason |

## 自动化文件映射

| 文件 | 类型 | 承接用例 |
| --- | --- | --- |
| tests/e2e/specs/demo-checkout/coupon.spec.ts | Playwright | TC-DEMO-001 / 002 / 014 |
| tests/integration/adapter/demo-coupon.yml | HTTPRunner | TC-DEMO-004 / 005 / 009 / 010 / 011 / 012 |

## 执行 Profile 计划

| Profile | 范围 | 通过标准 |
| --- | --- | --- |
| quick | P0 自动化用例（TC-DEMO-001 / 002 / 004 / 005） | 全部通过，无 flaky |
| full | 全部自动化 + 人工用例 | P0 全通过，P1 允许已知问题，人工用例逐条留痕 |
| release | full + 回归面（订单金额、支付入口） | 零 P0/P1 缺陷，待确认项 Q1/Q3 已闭环 |
