# QA Execution (Full) — <feature_slug> — <YYYY-MM-DD> (<round note, optional>)

<!-- This template maps one-to-one onto the data contract in references/html-report.md §3.
     Copy it and fill each section; never delete a section. -->

- **Node**: `qa execution`
- **Branch**: `<branch>` (based on <base>)
- **Run at**: <YYYY-MM-DD HH:MM TZ>
- **Verdict**: <pass / fail> — <one-line reason>
- **Visual report**: `<feature>-full-qa-report-<date>.html` · <the online link, or UPLOAD_BLOCKED: reason>

## Execution profile

<!-- A has_section hard check in `qa.sh complete execution`; do not remove -->

- Requested profile: `full` / actual profile: `full` (HTTPRunner -> Playwright -> Lighthouse)
- <describe any degradation or waiver here>

## Key findings this round

<!-- Plain end-to-end language; tags: [bug] red [risk] amber [fixed] green [info] blue.
     Never over-report or under-report a bug -->

- [bug] <title>: <what the user did -> what they expected -> what they saw> (<spec/Case ID>)
- [risk] <title>: <description>
- [fixed] <title>: <the user-visible effect>
- [info] <title>: <note>

## Changes this round (vs the previous rerun)

<!-- Kept for the record; not rendered into the HTML -->

- <change>

## Execution environment

- Frontend `<url>` (<note>)
- Backend `<url>` (<note>)
- Order data: <what HTTPRunner points at / where Playwright's truth comes from>
- Login state: <where globalSetup's account comes from>

## Test results

<!-- The data source for the three KPI cards; a duration in parentheses is extracted automatically -->

| Layer | Result | Note |
| --- | --- | --- |
| Playwright E2E | **<n> passed / <n> failed / <n> skipped** (<duration>, <workers>) | <note> |
| HTTPRunner | **<n> passed / <n> failed** (<duration>) | <note> |
| Lighthouse | <page-a PASS/FAIL / page-b PASS/FAIL> | <note> |

## Pass rate by priority

| Priority | Total | passed | failed | skipped |
| --- | --- | --- | --- | --- |
| P0 | <n> | <n> | <n> | <n> |
| P1 | <n> | <n> | <n> | <n> |
| P2 | <n> | <n> | <n> | <n> |

## §Lighthouse performance monitoring

- Thresholds: LCP <= 2500ms / TBT <= 200ms / CLS <= 0.1 (median of 3 runs)
- Full report: `tests/performance/lighthouse/reports/<ts>.md`

| Page | LCP (<=2500ms) | INP·TBT (<=200ms) | CLS (<=0.100) | Verdict |
| --- | --- | --- | --- | --- |
| <page> `<path>` | <n>ms PASS | <n>ms FAIL | <v> PASS | FAIL |

## §HTTPRunner Response Time

- Threshold: <the assertion form> (<n>ms)
- Sample: <n> steps carrying rt data; rt assertions pass <n> / fail <n>
- Distribution: p50 <n>ms · p95 <n>ms · p99 <n>ms · max <n>ms · avg <n>ms
- Verdict: <the overall conclusion>

### rt over-threshold endpoints

<!-- Row count = the rt fail count; with none, write "no endpoint over threshold this round" -->

| Endpoint | Note | YAML step | Measured | Threshold |
| --- | --- | --- | --- | --- |
| `<method> <path> · <operation>` | <what it does, in plain language> | `<file>.yaml · <step>` | <n>ms | <n>ms |

## Failure detail

<!-- Row count = the PW failed count; the failing expectation is plain end-to-end language;
     titles carry the Case ID so screenshots can be matched -->

### <spec>.spec.ts

| P | Case ID | Module | Title | Failing expectation | File:line |
| --- | --- | --- | --- | --- | --- |
| P0 | TC-XXX-NNN | <Module / Sub> | <title> | <what the user did -> expected -> actual> | `live/<spec>.spec.ts:<n>` |

## API automation failure detail

<!-- Row count = the HR failed count minus rt over-threshold rows; rt rows are not repeated here -->

### <failure class> (<n>)

| Endpoint | YAML step | Failing assertion | Expected vs actual | Verdict |
| --- | --- | --- | --- | --- |
| `<method> <path> · <operation>` | `<file>.yaml · <step>` | `<field>` | expected <x>, actual <y> | <a plain end-to-end judgment> |

## Skip detail

<!-- Grouped by functional module, not item by item; the total = the PW skipped count
     (the total row is computed, do not write it by hand) -->

| Functional module | Skipped | Plain-language explanation |
| --- | --- | --- |
| <module> | <n> | <what was skipped, why, and what restores it> |

## Failure summary

<!-- Consumed by steps 05/06; format per the step prompt's failure-summary rules
     (five root-cause classes plus the hard rules for bug descriptions) -->

### Failing Playwright tests (<n> total, grouped by root cause)

<!-- One table each for bug_sentinel / cascade / assertion_failure / test_infra_issue / data_insufficient -->

### Failing HTTPRunner steps (<n> total)

| YAML path | step name | Case ID | Failing validator | Actual vs expected | Root-cause class | Bug description |
| --- | --- | --- | --- | --- | --- | --- |

### Step 05 incremental rerun guide

```
spec: <spec>.spec.ts    bug_sentinel: <ids>    test_infra: <ids>    cascade: <ids>
```

## Not-executed notes

- Actual profile: `full`, <how each of the three layers went>
- <skipped items / skip reasons / waivers>
- Close gate <satisfied / not satisfied> because: <one line>
