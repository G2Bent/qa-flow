## 执行设计范围

- Feature：
- Module：
- In scope：
- Out of scope：
- Default execution profile：`full`
- Close gate requires：`full` 或 `release`

## 输入资料

- PRD：
- Reviewed functional cases：
- Backend implementation：
- Frontend implementation：
- Contract / data model：
- Historical risks：

## 功能用例执行归属映射

| case_id | title | priority | execution_type | must_automate | blocked_reason |
| --- | --- | --- | --- | --- | --- |

填写规则：

- `execution_type`：`Playwright / HTTPRunner / Playwright+HTTPRunner / Manual / Blocked`
- `must_automate`：`yes / no`
- `priority`：`P0 / P1 / P2`
- 所有优先级的 functional case 都必须有执行归属
- `Blocked` 必须写 `blocked_reason`
- 若 `execution_type` 包含 `Playwright`，后续必须细化到独立 `file + test_title`
- Playwright 文件按子模块组织，不要求“一条 case 一个文件”，但要求“一条 case 一个 test`

## 接口测试用例

| api_case_id | source_case_id | endpoint | scenario_type | field_path | assertion_category | expected_rule | priority | must_automate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

填写规则：

- `scenario_type`：`happy-path / business-rule / boundary / negative / fallback`
- `assertion_category`：`required / type / nullable / enum / format / length / range / exact / aggregation / consistency / fallback`
- 每条接口用例必须落到具体 `field_path`
- 不允许只写“请求成功 / 返回 200 / 字段存在”

## 字段覆盖矩阵

| endpoint | field_path | source_type | data_type | required | nullable | enum_or_format | length_or_range | default_or_fallback | business_rule | priority | covered_by_api_case | automation_type | file | locator | status | blocked_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

填写规则：

- `source_type`：`direct / mapped / derived / aggregated`
- `automation_type`：`HTTPRunner / Playwright / Manual / Blocked`
- `status`：`covered / manual / blocked`
- 每个关键字段一行
- 每个 `covered` 字段必须有 `file + locator`
- 每个 `blocked` 字段必须有 `blocked_reason`

## 自动化文件映射

| automation_type | file_path | locator_or_test_title | covered_cases | covered_fields | profile_tags |
| --- | --- | --- | --- | --- | --- |

填写规则：

- `profile_tags`：`quick / full / release`
- 默认所有 completion-grade 自动化都必须进入 `full`
- `quick` 只能是显式 opt-in 的快速子集，不是默认基线
- 对 `Playwright`：
  - `locator_or_test_title` 必填，写独立 `test_title`
  - 一个 `covered_case` 对应一个独立 `test_title`
- 对 `HTTPRunner`：
  - `locator_or_test_title` 写 `step`

## 执行 Profile 计划

| profile | goal | include_rule | must_pass | can_skip |
| --- | --- | --- | --- | --- |
| quick | explicit fast feedback | P0 + changed-area high risk only | changed-area P0 | P1/P2, manual |
| full | default completion-grade execution | all covered automated cases | all automated covered items | manual-only |
| release | pre-release final validation | full + required manual checks | all automated covered items + required manual | none without waiver |

## blocker 与风险

-

## 人工验收建议

-

## 未覆盖项

-

## 待 Review 确认点

-
