# demo-checkout 全量功能用例（合并视图 · 生成产物）

> 由分模块 SoT 文件自动合并生成（`scripts/gen-cases-report.py`），仅供 review。
> source of truth 仍是 `tests/qa/functional/demo-checkout/` 下分模块文件，勿在本文件直接改。
> 用例总数：14


## (root) — 功能用例：结算页优惠码（demo-checkout）

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
|---|---|---|---|---|---|---|---|---|---|
| TC-DEMO-001 | AC-01；OBL-coupon_state-state-applied；OBL-coupon_state-transition-none__applied；OBL-CON-01 | 正向流程 | 结算页 / 优惠码 | 有效券正常抵扣 | P0 | 小计 100，存在面额 20 的有效券 | 输入券码并提交 | 展示「已优惠 ¥20.00」，订单金额 80.00，接口 discount=20、applied=true | Web E2E |
| TC-DEMO-002 | AC-02；OBL-coupon_state-state-expired；OBL-coupon_state-transition-applied__expired | 异常流程 | 结算页 / 优惠码 | 过期券被拒绝且金额不变 | P0 | 小计 100，券码已过期 | 输入过期券码并提交 | 提示「优惠码已失效」，金额仍为 100.00，折扣区不出现，接口 applied=false | Web E2E |
| TC-DEMO-003 | AC-02；OBL-coupon_state-state-none；OBL-coupon_state-transition-expired__none | 异常流程 | 结算页 / 优惠码 | 清空输入回到未填状态 | P1 | 已成功应用一张有效券 | 清空输入框不提交 | 折扣回滚，金额恢复小计，「已优惠」文案消失 | Web E2E |
| TC-DEMO-014 | AC-06；OBL-coupon_amount-empty | 异常流程 | 结算页 / 优惠码 | 空输入不发起请求 | P1 | 输入框为空 | 点击「使用优惠码」 | 不发请求，提示「请输入优惠码」 | Web E2E |
| TC-DEMO-004 | AC-03；OBL-CON-01；OBL-CON-02 | 边界 | 结算页 / 抵扣计算 | 券面额大于小计 | P0 | 小计 20，券面额 100 | 提交券码 | 抵扣被 clamp 到 20，订单金额 0，不出现负数 | API |
| TC-DEMO-005 | AC-04；OBL-CON-02 | 边界 | 结算页 / 抵扣计算 | 面额超过 30 元按 30 抵扣 | P0 | 小计 100，券面额 50 | 提交券码 | 实际抵扣 30，订单金额 70 | API |
| TC-DEMO-006 | AC-05；OBL-auto_apply-on | 正向流程 | 结算页 / 自动应用 | 自动应用开关开启 | P1 | 账号有可用券，开关默认关 | 打开开关后进入结算页 | 自动套用可用券并展示折扣 | 人工 |
| TC-DEMO-007 | AC-05；OBL-auto_apply-off | 异常流程 | 结算页 / 自动应用 | 自动应用开关关闭 | P1 | 开关为开 | 关闭开关后进入结算页 | 不自动套用，折扣为空 | 人工 |
| TC-DEMO-008 | AC-05；OBL-auto_apply-persist | 正向流程 | 结算页 / 自动应用 | 开关状态持久化 | P2 | 开关已开启 | 刷新页面或重新进入结算页 | 开关仍为开启，自动套用行为保持 | 人工 |
| TC-DEMO-009 | AC-01；OBL-coupon_amount-boundary_min | 边界 | 券配置 / 面额 | 券面额取下界 1 元 | P1 | 后台配置券面额 1 | 保存并在结算页使用 | 保存成功，抵扣 1.00 | API |
| TC-DEMO-010 | AC-01；OBL-coupon_amount-invalid_below_min | 异常流程 | 券配置 / 面额 | 券面额小于下界 | P2 | 后台配置券面额 0 | 提交保存 | 返回 400，error.code=AMOUNT_BELOW_MIN | API |
| TC-DEMO-011 | AC-04；OBL-coupon_amount-boundary_max | 边界 | 券配置 / 面额 | 券面额取上界 500 元 | P1 | 后台配置券面额 500 | 提交保存 | 保存成功，回读 amount=500 | API |
| TC-DEMO-012 | AC-04；OBL-coupon_amount-invalid_above_max | 异常流程 | 券配置 / 面额 | 券面额大于上界 | P2 | 后台配置券面额 501 | 提交保存 | 返回 400，error.code=AMOUNT_ABOVE_MAX | API |
| TC-DEMO-013 | AC-01；OBL-coupon_amount-invalid_nonnumeric | 异常流程 | 券配置 / 面额 | 券面额填非数字 | P2 | 面额输入框填入 abc | 提交保存 | 保存被拒并提示请输入数字 | Web E2E |