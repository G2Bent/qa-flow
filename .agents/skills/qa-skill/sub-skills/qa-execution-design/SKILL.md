---
name: qa-execution-design
description: Use when QA needs to turn reviewed functional test cases and implemented behavior into complete API test cases, field coverage matrix, automation mapping, and execution profile planning after development.
---

# qa-execution-design

## Positioning

`qa-execution-design` owns the complete execution design after development finishes.

Based on the reviewed functional cases and the real implementation it produces:

- complete API test cases
- a complete field coverage matrix
- the automation file mapping
- the Playwright / HTTPRunner execution checklist
- the execution profile plan

Profile definitions and smoke-baseline rules live in `qa-skill/SKILL.md`.

## Core responsibilities

1. every functional case of any priority must have an execution owner
2. every key field must enter the `field_matrix`
3. every `must_automate` item must enter the automation plan or a blocker
4. the output must support the hard gates that `qa.sh` runs later

## Input and output paths

### Input: where functional cases come from

The single source of truth for functional cases is `tests/qa/functional/`; locate them like this:

1. read `tests/qa/functional/README.md` for the directory layout
2. locate the module subdirectory for this feature via `{domain}/{module}/`
3. read the standard 10-column tables in every `.md` file under the module subdirectory as the functional baseline
4. read the catalog `tests/qa/test-data/seeds/catalog.json` for the data the cases cite
5. when a discovery snapshot exists (`tests/e2e/seeds/current.json`), read it as well for drift and gap markers

Functional cases may not be read from any other location.

### Output: execution design artifacts

Execution design artifacts live **in the same feature directory** as the functional cases, numbered by
stage; do not open a separate API-only directory:

```
tests/qa/functional/<feature>/
  00-requirement-clauses.md
  00-behavior-model.yaml
  01-gap-analysis.md
  02-functional-cases.md
  03-case-review-design.md
  04-execution-manifest.json      ← produced by this node (machine-readable)
  05-execution-design.md          ← produced by this node (the execution design document)
  06-case-review-execution.md
```

Pass the paths explicitly on `complete`: `--artifact 05-execution-design.md --manifest 04-execution-manifest.json`.

## Prerequisites

Before using this skill, all of these must hold:

1. `qa-case-design` has finished
2. the functional cases have passed `Design review`
3. `tests/qa/functional/README.md` has been read for the directory layout
4. the functional baseline under `tests/qa/functional/{domain}/{module}/` has been located
5. the feature has a real implementation to analyze
6. current page behavior, API structure, response fields and data model are readable
7. `qa-skill` has moved the workflow into the `Execution gate`
8. these have been run:
   - `scripts/qa.sh enter <feature> execution-design [--frontend] [--backend]`
   - `scripts/qa.sh route <feature>`

If any condition fails, stop and state the missing items explicitly.

## Hard rules

### 1. Every functional case must have an execution owner

Every functional case must finally be assigned to one of:

- `Playwright`
- `HTTPRunner`
- `Playwright + HTTPRunner`
- `Manual`
- `Blocked`

A case without an owner is not allowed.

### 1.C Browser and locale matrix

If the requirement declares multiple browsers or locales, the manifest records them once:

```json
"matrix": { "browsers": ["chromium", "firefox", "webkit"], "locales": ["zh-CN", "en-US"], "default_locale": "zh-CN" }
```

- `browsers`: `chromium` / `firefox` / `webkit` are downloaded by Playwright; `msedge` / `chrome` are
  channel builds and only work where that browser is installed. `qa.sh doctor` checks each entry.
- `default_locale` must be one of `locales`; it is pinned on every browser context so the suite does
  not inherit the machine's locale.
- A dimension the requirement does **not** cover goes to `未覆盖维度` in the final report instead —
  never silently missing from both places.

Full rules, including when a dedicated engine-specific case is worth writing, are in
[`../../references/core/browser-and-locale-matrix.md`](../../references/core/browser-and-locale-matrix.md).

### 1A. Playwright ownership must resolve to one case per test

For functional cases finally owned by:

- `Playwright`
- `Playwright + HTTPRunner`

the execution design stage must satisfy:

- every case maps to its own Playwright `test(...)`
- several functional cases may not share one Playwright `test_title`
- the automation mapping must state `file + test_title`
- a vague spec file name alone is not enough

File granularity:

- spec files are organized by sub-module
- one sub-module, one file
- "one case, one file" is not required

Recommended examples:

- `order-list-search.spec.ts`
- `order-list-filter.spec.ts`
- `order-list-delete.spec.ts`
- `order-detail-timeline.spec.ts`

That is: several cases of one sub-module may share a spec file, but every case still needs its own
`test_title`.

### 2. API test cases must be designed field by field

Writing only these is not acceptable:

- the request succeeds
- the response is 200
- the field exists

Cover field by field:

- required
- type
- nullable
- enum
- format
- length / range
- fallback
- aggregation
- consistency

### 3. A complete field coverage matrix must be produced

Every key field must state:

- `field_path`
- `data_type`
- `required`
- `nullable`
- `business_rule`
- `covered_by_api_case`
- `automation_type`
- `file`
- `locator`
- `status`
- `blocked_reason`

### 4. The execution profile affects running only, not design scope

Profile definitions are in `qa-skill/SKILL.md`. Design for complete coverage; never shrink fields or
cases because a later run only uses `quick`.

### 5. Catalog plus seed-verification results must be consumed

Data-layer rules live in `references/catalog-management.md`. The catalog
`tests/qa/test-data/seeds/catalog.json` is the source of truth for test data; a real environment is
used only for drift checks (`tests/e2e/seeds/discover.ts`). The execution design must:

- read the catalog `<domain>.json` and relate every functional case to a concrete seed key
- read the `unmatched[]` of `tests/e2e/seeds/current.json` (seed keys even the catalog cannot cover) and mark the matching case `data_insufficient: true` or `Blocked` (following the `data_insufficient_cases` / `environment_blocked_cases` rules)
- label the data origin (the value set) in the field_matrix: `catalog` / `setup-api` / `mock:boundary`
  - `catalog`: the default — the spec references catalog fields through the typed loader
  - `setup-api`: an independent fixture the test injects itself
  - `mock:boundary`: boundaries a real API cannot trigger, such as 401 / null / empty
- prefer catalog `displayXxx` truth values as the expected values of field assertions

If no `<domain>.json` exists for that domain, state "catalog missing" as a blocker, go back upstream to
add the catalog and then continue; never invent expected values on the fly during execution design.

### 6. Layer 1/2 wire-level detail lands in the field_matrix, never written back into the functional md

The Layer 1/2 of the functional md is the **behavior-level end state** produced by `qa-case-design`
(which query, with what conditions, call count, success or not, what the result satisfies). This stage
treats it as **read-only**:

- **read** the behavior-level Layer 1/2 of the functional md plus the real implementation, and put the
  corresponding **wire-level** detail (operation name / `variables.*` input paths / `data.*` response
  paths / status code / `body.errors`) into an **independent field_matrix** (`tests/qa/api/{domain}/`),
  associated by `case_id`
- **never write back** into the functional md's Layer 1/2 — it stays behavior-level and is never
  overwritten with wire-level detail (consistent with this skill's "execution design artifacts must not
  be written into tests/qa/functional/")
- downstream `qa-automation` takes wire-level detail (operation / field path / response value) from the
  field_matrix, and the behavior-level intent plus Layer 3/4 DOM assertions from the functional md

This matches [`../../references/core/assertion-strength.md` §1](../../references/core/assertion-strength.md)
stage allocation and the handoff contract in [`../../references/process/case-design-workflow.md` §1.5](../../references/process/case-design-workflow.md).

## Output requirements

When running this skill, produce:

1. the complete execution design document
2. the complete field coverage matrix
3. the automation file mapping
4. the execution profile plan
5. the machine-readable manifest

## Completion checklist

- every functional case of any priority has an execution owner
- every `Playwright` / `Playwright + HTTPRunner` case is resolved to its own `test_title`
- every key field is in the `field_matrix`
- every `blocked` item has a reason
- every `must_automate` item is in the automation plan or a blocker
- the default profile is marked `full`
- document and manifest agree
