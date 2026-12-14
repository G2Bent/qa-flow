---
name: qa-report
description: Use when execution results, blockers, coverage summary, and release recommendation need to be summarized into the final QA report.
---

# qa-report

## Role

`qa-report` turns the complete test baseline and the actual execution results into the final QA conclusion.

It owns:

- the coverage summary
- the execution profile statement
- the upstream risk summary (risks surfaced during review pass through)
- the fix record for this round (including escalated items)
- the blocker / waiver / skipped statement
- the mapping-drift check
- the release recommendation

It does not own:

- redefining the test scope
- hiding unfinished verification behind `quick`
- returning Pass while the coverage summary is missing

## Where the report lands (hard constraint)

The final QA report must land at:

```
tests/qa/reports/<feature>/<build-xxx>-qa-report.md
```

- `<feature>` matches `tests/qa/workflows/<feature>.json`, `tests/qa/functional/<feature>/` and `tests/qa/reports/<feature>/`
- `<build-xxx>` is the build tag (e.g. `build-0416`); one final report per build
- do not write the final report under `tests/qa/functional/<feature>/` — that directory owns designs and manifests; reports all live under `tests/qa/reports/<feature>/`
- the path passed to `scripts/qa.sh complete report --artifact <path>` and to `can-close` must follow this convention; existing features were migrated to it

## Core principles

### 1. The report separates "complete baseline" from "this run"

It must state all of:

- what the complete test baseline covers
- the profile actually executed
- what was not executed this round
- what was blocked this round

### 2. The default profile is full

- with no profile stated in the execution report, `full` applies
- when the run was not `full/release`, the reason must be written down
- a `quick`-only run can never close

### 3. Every prioritized functional case has an owner

The report must answer:

- does every functional case have an execution owner
- which ones are `Manual`
- which ones are `Blocked`
- which are still not automated

### 4. The coverage summary comes from the execution-design manifest

The facts come from the machine-readable manifest produced by `qa-execution-design`.

Summarise at least:

- `total_functional_cases`
- `automated_cases` (Playwright + HTTPRunner)
- `manual_cases`
- `blocked_cases`
- `total_key_fields`
- `covered_key_fields`

When the manifest carries a `field_matrix`, also summarise `manual_key_fields` and `blocked_key_fields`.

## Required sections

The final report must contain:

1. `Test scope`
2. `Execution profile`
3. `Coverage summary`
4. `Mapping drift`
5. `Test results`
6. `Upstream risk summary`
7. `Fix record for this round`
8. `Uncovered and skipped items`
9. `Risks and blockers`
10. `Unverified dimensions` (required as soon as `Test scope` excludes anything)
11. `Release verdict`

### Section notes

#### Unverified dimensions

A scope boundary is a risk decision, so it needs a name against it. When `Test scope` says anything is out of
scope, write one row per excluded quality dimension:

| dimension | why it is not verified | impact of the gap | risk accepted by | re-test trigger |
| --- | --- | --- | --- | --- |

`-` is not a value for `risk accepted by` — if nobody owns the gap, the feature is not ready to close. The
fourth and fifth columns are what turn "we did not test performance" from a footnote into something the
release owner actually signed. `can-close` rejects a report whose scope excludes something while this table
is missing, whose rows are incomplete, or whose release verdict never mentions the unverified dimensions.

Report only what was verified. Ten green cases in a narrow scope say nothing about the dimensions outside it.

#### Test scope

Feature, input artifacts, tested scope, skipped scope.

#### Execution profile

Requested profile and effective profile. The default is `full`; anything else needs a reason.

#### Coverage summary

The functional-case and key-field coverage numbers, taken from the manifest.

#### Mapping drift

Compare the number of owned functional cases with the actual test/step count:

- count functional cases in the current feature module under `tests/qa/functional/`
- count Playwright tests for that module under `tests/e2e/specs/`
- count HTTPRunner steps for that module under `tests/integration/`

Verdicts:

| Status | Meaning |
| --- | --- |
| `aligned` | owned cases = actual tests/steps |
| `over-automated` | actual > owned |
| `under-automated` | actual < owned |

Under `under-automated`, the missing case ids must appear under "Risks and blockers".

#### Test results

What Playwright, HTTPRunner and manual runs produced.

#### Upstream risk summary

Walk back through qa-design-review and qa-execution-review, and mark each risk, test assumption and open question with its current state:

| Source | Risk | Current state |
| --- | --- | --- |
| qa-design-review | ... | `resolved` / `open` / `escalated` |
| qa-execution-review | ... | `resolved` / `open` / `escalated` |

Rules:
- read the review step's result.md (`02-qa-design-review/result.md`, `02-qa-execution-review/result.md`)
- `resolved`: verified or fixed during development or testing
- `open`: not handled but the risk is acceptable; it must be explained in the report
- `escalated`: the risk grew or new impact appeared, so it must also appear under "Risks and blockers"

#### Fix record for this round

Consume `05-fix-until-full-green/result.md` and list the failures fixed this round:

| Failure | Fix round | Final state | Notes |
| --- | --- | --- | --- |
| ... | 1 | `fixed` | ... |
| ... | 3 | `escalated` | unresolved after 3 rounds, escalated to manual check |

Final states are limited to:
- `fixed`: passes after the fix
- `escalated`: still failing after 3 rounds, automated fixing stops and it becomes a manual check
- `blocked`: unfixable for external reasons such as environment or dependencies

`escalated` items must also appear under "Risks and blockers", with a summary of all three rounds.

#### Uncovered and skipped items

One table for all of them:

| Item | Reason type | Notes | Risk | Next action |
| --- | --- | --- | --- | --- |
| ... | `out_of_scope` | outside this round | ... | ... |
| ... | `blocked` | environment or dependency blocked | ... | ... |
| ... | `skipped` | the profile does not require it | ... | ... |
| ... | `manual_only` | not worth automating | ... | ... |

#### Risks and blockers

Aggregate every risk source: escalated review items, escalated fix items, execution blockers, environment issues.

#### Release verdict

Only three verdicts: `Pass` / `Conditional Pass` / `Fail`.

## Verdict rules

### What allows Pass

- at least one `full` or `release` run completed
- every required node passed
- every critical blocker is closed or explicitly accepted
- the coverage summary is complete
- no `escalated` fix items

### What only allows Conditional Pass

- an accepted waiver exists
- acceptable manual / blocked items exist
- `escalated` fix items exist but the business side explicitly accepts the risk
- upstream review risks remain `open` with controlled impact

### What forces Fail

- `quick` only
- the coverage summary is missing
- critical blockers are not closed
- required manual checks are incomplete
- an unaccepted `escalated` fix item exists
- the final report cannot explain a critical uncovered area

## Completion checklist

- `requested_profile` and `effective_profile` are stated
- the default profile `full` is explained
- the coverage summary is present
- the mapping-drift check ran
- upstream review risks are walked back and each carries a state
- the fix record lists this round, escalated items included
- every uncovered and skipped item carries a reason type
- the release decision is explicit
- `quick` was not used as a completion basis
- **the report carries the assertion-strength lint summary**: the mode plus the delta against the baseline. `scripts/qa.sh can-close` runs the three minimal lint rules; see [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §4.
