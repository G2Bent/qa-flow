# 覆盖报告 — rednote-lite

> 由 `scripts/derive-obligations.py` 从 `00-behavior-model.yaml` 机械派生并对账生成。
> obligations **21** ｜ covered **21** ｜ waived **0** ｜ **uncovered 0**

## 未覆盖（风险清单）

无 ✅

## 已豁免

无

## 已覆盖

> `via=keyword` 表示靠关键词规则判定、不是 case 显式引用 OBL-id —— 文案一改就可能失效。

| obligation | 类型 | via | 命中 case |
|---|---|---|---|
| `OBL-sort_mode-state-latest` | enum_state | explicit | TC-RN-003 |
| `OBL-sort_mode-state-hottest` | enum_state | explicit | TC-RN-006 |
| `OBL-sort_mode-transition-latest__hottest` | enum_transition | explicit | TC-RN-007 |
| `OBL-sort_mode-transition-hottest__latest` | enum_transition | explicit | TC-RN-008 |
| `OBL-like-on` | toggle | explicit | TC-RN-012 |
| `OBL-like-off` | toggle | explicit | TC-RN-013 |
| `OBL-like-persist` | toggle | explicit | TC-RN-014 |
| `OBL-comment_length-boundary_min` | number_input | explicit | TC-RN-016 |
| `OBL-comment_length-invalid_below_min` | number_input | explicit | TC-RN-018 |
| `OBL-comment_length-boundary_max` | number_input | explicit | TC-RN-017 |
| `OBL-comment_length-invalid_above_max` | number_input | explicit | TC-RN-019 |
| `OBL-tag_count-at_limit` | capacity | explicit | TC-RN-020 |
| `OBL-tag_count-over_limit_frontend` | capacity | explicit | TC-RN-022 |
| `OBL-tag_count-over_limit_backend` | capacity | explicit | TC-RN-021 |
| `OBL-like-effect-takes-effect` | effect_chain | explicit | TC-RN-012 |
| `OBL-like-effect-cache-react_state` | effect_chain | explicit | TC-RN-014 |
| `OBL-like-effect-consumer-api_notes_like` | effect_chain | explicit | TC-RN-015 |
| `OBL-like-effect-consumer-server_memory` | effect_chain | explicit | TC-RN-015 |
| `OBL-CON-01` | invariant | explicit | TC-RN-015 |
| `OBL-CON-02` | invariant | explicit | TC-RN-003, TC-RN-004, TC-RN-005 |
| `OBL-CON-03` | invariant | explicit | TC-RN-023 |
