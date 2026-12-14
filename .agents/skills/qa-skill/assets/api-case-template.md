## Execution-design scope

- Feature:
- Module:
- In scope:
- Out of scope:
- Default execution profile: `full`
- Close gate requires: `full` or `release`

## Inputs

- PRD:
- Reviewed functional cases:
- Backend implementation:
- Frontend implementation:
- Contract / data model:
- Historical risks:

## Case-to-execution mapping

| case_id | title | priority | execution_type | must_automate | blocked_reason |
| --- | --- | --- | --- | --- | --- |

Rules:

- `execution_type`: `Playwright / HTTPRunner / Playwright+HTTPRunner / Manual / Blocked`
- `must_automate`: `yes / no`
- `priority`: `P0 / P1 / P2`
- every functional case, whatever its priority, needs an execution owner
- `Blocked` requires `blocked_reason`
- if `execution_type` includes `Playwright`, the mapping must later resolve to a concrete `file + test_title`
- Playwright files are organised by submodule: one file per case is not required, one test per case is

## API cases

| api_case_id | source_case_id | endpoint | scenario_type | field_path | assertion_category | expected_rule | priority | must_automate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

Rules:

- `scenario_type`: `happy-path / business-rule / boundary / negative / fallback`
- `assertion_category`: `required / type / nullable / enum / format / length / range / exact / aggregation / consistency / fallback`
- every API case resolves to a concrete `field_path`
- "request succeeded / returned 200 / field exists" is not an assertion

## Field coverage matrix

| endpoint | field_path | source_type | data_type | required | nullable | enum_or_format | length_or_range | default_or_fallback | business_rule | priority | covered_by_api_case | automation_type | file | locator | status | blocked_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

Rules:

- `source_type`: `direct / mapped / derived / aggregated`
- `automation_type`: `HTTPRunner / Playwright / Manual / Blocked`
- `status`: `covered / manual / blocked`
- one row per key field
- every `covered` field needs `file + locator`
- every `blocked` field needs `blocked_reason`

## Automation file mapping

| automation_type | file_path | locator_or_test_title | covered_cases | covered_fields | profile_tags |
| --- | --- | --- | --- | --- | --- |

Rules:

- `profile_tags`: `quick / full / release`
- every completion-grade automation must include `full`
- `quick` is an explicitly opted-in subset, never the default baseline
- for `Playwright`:
  - `locator_or_test_title` is required and holds an independent `test_title`
  - one `covered_case` maps to one independent `test_title`
- for `HTTPRunner`:
  - `locator_or_test_title` holds a `step`

## Execution profile plan

| profile | goal | include_rule | must_pass | can_skip |
| --- | --- | --- | --- | --- |
| quick | explicit fast feedback | P0 plus high-risk changed areas only | changed-area P0 | P1/P2, manual |
| full | default completion-grade execution | all covered automated cases | all automated covered items | manual-only |
| release | pre-release final validation | full plus required manual checks | all automated covered items plus required manual | none without a waiver |

## Blockers and risks

-

## Manual acceptance suggestions

-

## Not covered

-

## Points for review to confirm

-
