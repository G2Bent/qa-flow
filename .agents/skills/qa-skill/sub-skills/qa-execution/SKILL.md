---
name: qa-execution
description: Use when reviewed Playwright and HTTPRunner automation assets need to be executed under an explicit execution profile and turned into structured QA execution results.
---

# qa-execution

## Role

`qa-execution` runs the automation assets and collects the results.

This stage only owns:

- running per profile
- summarising pass / fail / skipped / blocked
- producing the execution report

This stage does not own:

- redesigning cases
- re-deciding automation ownership
- substituting `quick` for the completion standard

## Execution profile rules

### Defaults

- with no explicit profile, `full` applies
- `quick` must be explicitly opted in
- `release` must be named explicitly

### Definitions

See `qa-skill/SKILL.md` for the full profile definitions.

## Inputs

Before executing, all of these must exist:

- a reviewed execution design
- automation assets already written
- a filled-in manifest
- an explicit execution profile
  - `full` when none was passed

## Outputs

The execution report must contain at least:

- `requested_profile`
- `effective_profile`
- `executed_assets`
- `executed_cases`
- `failed_cases`
- `skipped_cases`
- `blocked_cases`
- `waivers`
- `summary`

## Hard rules

### 1. quick never justifies a close gate

When the run profile is `quick`:

- it may serve as feedback during development
- it cannot go straight to the close gate
- at least one `full` or `release` run is still required

### 2. full covers every covered automation item by default

When the profile is `full`:

- every automation item with `field_matrix.status=covered` that the profile selects must run
- anything not run is recorded as `skipped` with a reason

### 3. release adds the required manual checks

When the profile is `release`:

- beyond `full` automation, the required manual checks must be completed
- without them, no final release conclusion may be given

### 4. full always includes the Lighthouse stage (hard constraint)

The authoritative rule is [`../../references/core/performance-monitoring.md`](../../references/core/performance-monitoring.md) §4. `full` runs three stages in this order:

1. HTTPRunner (with rt assertions)
2. Playwright e2e
3. **Lighthouse**: `cd tests/performance/lighthouse && LH_FEATURE=<feature_slug> npm run audit`

A failure in stage 3 does not abort the run — the result, failure detail included, must be folded into the execution report's `## §Lighthouse 性能监控` subsection, otherwise [CLOSE-GATE-11] refuses. `quick` skips Lighthouse; `release` behaves like `full`.

When `LH_FEATURE` selects zero pages: either register pages in `pages.<feature_slug>.ts` or write an `LH_OPT_OUT: <reason>` marker into the execution report.

### 5. full/release must produce and publish the visual HTML report (hard constraint)

The contract lives in [`references/html-report.md`](references/html-report.md) (result.md data contract / generation / publishing / self-check); start from [`templates/result-template.md`](templates/result-template.md) and fill it in. The essentials:

- write the execution report (result.md) to contract → `scripts/qa-html-report.py` renders it deterministically → publish to a reachable URL and write it back into result.md. **Hand-written HTML is forbidden**.
- the report reconciles three counts (end-to-end failures / API failures minus rt / skipped); any mismatch renders an orange warning, and [CLOSE-GATE-12] mechanically rejects "no HTML / reconciliation warning / missing-screenshot placeholder / no upload link and no UPLOAD_BLOCKED".
- everything written for humans (key findings / failing expectations / skip notes / verdict columns) is plain end-to-end language; raw assertion copy stays in `## 失败摘要` for steps 05/06.

## Completion checklist

- the execution profile is declared
- if it was not declared, `full` was applied
- every result is folded into the execution report
- `quick` was not described as a completion basis
- only `full/release` may enter the final close gate
- for `full` / `release`, the report carries the `## §Lighthouse 性能监控` subsection (or the `LH_OPT_OUT: <reason>` marker instead)
- the visual HTML report passed the self-check in [`references/html-report.md`](references/html-report.md) §6: produced by the generator, no reconciliation warning, no missing-screenshot placeholder, uploaded with its download_url written back into result.md
