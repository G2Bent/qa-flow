# 覆盖报告 — demo-checkout

> 由 `scripts/derive-obligations.py` 从 `00-behavior-model.yaml` 机械派生并对账生成。
> obligations **17** ｜ covered **17** ｜ waived **0** ｜ **uncovered 0**

## 未覆盖（风险清单）

无 ✅

## 已豁免

无

## 已覆盖

> `via=keyword` 表示靠关键词规则判定、不是 case 显式引用 OBL-id —— 文案一改就可能失效。

| obligation | 类型 | via | 命中 case |
|---|---|---|---|
| `OBL-coupon_state-state-none` | enum_state | explicit | TC-DEMO-003 |
| `OBL-coupon_state-state-applied` | enum_state | explicit | TC-DEMO-001 |
| `OBL-coupon_state-state-expired` | enum_state | explicit | TC-DEMO-002 |
| `OBL-coupon_state-transition-none__applied` | enum_transition | explicit | TC-DEMO-001 |
| `OBL-coupon_state-transition-applied__expired` | enum_transition | explicit | TC-DEMO-002 |
| `OBL-coupon_state-transition-expired__none` | enum_transition | explicit | TC-DEMO-003 |
| `OBL-auto_apply-on` | toggle | explicit | TC-DEMO-006 |
| `OBL-auto_apply-off` | toggle | explicit | TC-DEMO-007 |
| `OBL-auto_apply-persist` | toggle | explicit | TC-DEMO-008 |
| `OBL-coupon_amount-boundary_min` | number_input | explicit | TC-DEMO-009 |
| `OBL-coupon_amount-invalid_below_min` | number_input | explicit | TC-DEMO-010 |
| `OBL-coupon_amount-boundary_max` | number_input | explicit | TC-DEMO-011 |
| `OBL-coupon_amount-invalid_above_max` | number_input | explicit | TC-DEMO-012 |
| `OBL-coupon_amount-invalid_nonnumeric` | number_input | explicit | TC-DEMO-013 |
| `OBL-coupon_amount-empty` | number_input | explicit | TC-DEMO-014 |
| `OBL-CON-01` | invariant | explicit | TC-DEMO-001, TC-DEMO-004 |
| `OBL-CON-02` | invariant | explicit | TC-DEMO-004, TC-DEMO-005 |
