---
name: qa-automation
description: Use when reviewed execution design results need to be converted into complete Playwright and HTTPRunner assets with full mapping closure.
---

# qa-automation

## Positioning

`qa-automation` turns reviewed execution design into real automation assets.

It owns:

- landing `Playwright`-owned cases as specs
- landing `HTTPRunner`-owned cases as YAML
- filling `file / locator` back into the `field_matrix`
- closing the automation mapping loop

It does not re-decide execution ownership.

## Core responsibilities

1. every `must_automate` functional / api case must land
2. every field with `field_matrix.status=covered` must trace to a file and a step
3. `quick / full / release` are labels, not the basis for landing
4. the default completion standard is full coverage

## Rules for existing automation assets

When a case's final owner in the execution design is:

- `Playwright`
- `HTTPRunner`
- `Playwright + HTTPRunner`

then on entering `qa-automation` you must first check whether the repository already holds the matching
asset, and only then decide the action.

Only these three outcomes are allowed:

1. `Reuse`
   - an existing spec / YAML already covers the case completely
   - only the manifest / field_matrix needs the existing target filled in or confirmed
2. `Update`
   - the existing spec / YAML covers part of the assertions, or the requirement / case has changed
   - update the existing asset instead of assuming "a file with that name" means covered
   - an existing Playwright file without an independent `test_title` for this case is also `Update`
3. `Add`
   - no matching asset exists
   - a new spec / YAML must be added

When `Reuse / Update / Add` is not possible, mark the case `Blocked` with a stated reason.

Not allowed:

- marking a case `Playwright` / `HTTPRunner` without checking existing assets
- judging coverage by "there seems to be a file with that name"
- leaving an automation-owned case at "will add later"

## Playwright output granularity rules

For functional cases owned by:

- `Playwright`
- `Playwright + HTTPRunner`

`qa-automation` must land them like this:

1. one functional case maps to one independent Playwright `test(...)`
2. one `test(...)` serves one functional case's primary traceability
3. `test title` must trace uniquely back to the `case_id`
4. spec files are organized by sub-module, not as smoke roll-ups

File organization examples:

- `order-list-search.spec.ts`
- `order-list-filter.spec.ts`
- `order-list-delete.spec.ts`

One `order-list-smoke.spec.ts` covering an entire sub-domain while cases only map to the file name may
no longer be presented as complete.

## Input and output paths

### Input

- execution design artifacts from `tests/qa/functional/<feature>/` (`04-execution-manifest.json` + `05-execution-design.md`)
- the functional baseline `tests/qa/functional/<feature>/02-functional-cases.md`

### Output: infrastructure and generated files under tests/e2e/

Files under `tests/e2e/` fall into two classes, and qa-automation must treat them differently:

#### Infrastructure files (leave alone, maintained by the generic setup)

| File | Purpose |
| --- | --- |
| `env.ts` | dynamic service address resolution |
| `seeds/loader.ts` | catalog typed loader: `seed(key)` resolves catalog + `current.json` |
| `seeds/discover.ts` | seed discovery engine: finds data in a real environment per `requirements.ts`, writes `current.json` |
| `playwright.config.ts` | Playwright configuration |
| `tests/e2e/scripts/global-setup.ts` | global setup (login state, `E2E_SEED_CMD`) |
| `package.json` | script entry points |
| `.gitignore` | ignore rules |

qa-automation **must not modify** these files unless there is an explicit infrastructure change request.

#### Generated files (created or updated by qa-automation from the execution design)

| Directory / file | Purpose |
| --- | --- |
| `seeds/requirements.ts` | seed discovery declarations (what data is needed, how to find it; not a data source) |
| `specs/live/*.spec.ts` | generated from Playwright-owned cases; reference the catalog through `seed(key)` from `seeds/loader.ts` |
| `specs/boundary/*.spec.ts` | generated from mock:boundary cases; only boundaries a real API cannot trigger, such as 401 / null / empty |
| `fixtures/*.ts` | mock data for boundary specs (the catalog typed loader is not generated here) |

Rules for generated files:
- when a file with that name exists, decide Reuse / Update / Add by the rules above
- generated files may be overwritten by later qa-automation runs
- `seeds/current.json` is a runtime product of live verification (drift detection) and is not committed; it is **not a data source**

> The data source is the catalog `tests/qa/test-data/seeds/catalog.json` (see `references/catalog-management.md`). Specs read the catalog through `seed(key)`; `current.json` only affects value precedence for the same key.

### Output: tests/integration/

HTTPRunner YAML goes into `tests/integration/{domain}/`, named and organized by module.

## Prerequisites

- `qa-execution-review` has reviewed the execution design with a passing verdict
- `qa-execution-design` has finished
- the Playwright execution checklist has been reviewed
- the HTTPRunner execution checklist has been reviewed
- the field coverage matrix is complete
- the `Execution gate` conditions of `qa-skill` have been checked
- `scripts/qa.sh enter <feature> automation` has been run

If a prerequisite fails, stop and state the reason. Never enter the asset stage while the execution
design has not passed review.

## Hard rules

### 1. Never land the quick subset only

Automation must aim at full coverage closure. Profile and smoke-baseline rules live in `qa-skill/SKILL.md`.

### 2. Every `must_automate` item must land or be blocked

For every case with `must_automate=true`:

- either a real file exists
- or it is explicitly `Blocked`
- staying "planned" is not allowed

### 3. The `field_matrix` must get its targets filled in

Every field with `status=covered` must have:

- `file`
- `locator`

where:

- HTTPRunner uses `step`
- Playwright uses `test_title` or an equivalent identifier

### 4. Organize files by responsibility, not by smoke naming

Recommended splits:

- `contract-*`
- `business-*`
- `boundary-*`
- or by sub-module, e.g.:
  - `order-list-search.spec.ts`
  - `order-list-filter.spec.ts`
  - `order-list-delete.spec.ts`

Avoid stuffing a complete API verification into one `*-smoke.yaml`.
Avoid stuffing whole Playwright coverage into one vague `*-smoke.spec.ts` without filling `test_title`.

### 5. Minimum assertion depth for HTTPRunner teststeps

Every HTTPRunner teststep's `validate` block must meet this minimum:

1. **at least one field-level assertion on a `body.*` path**. A teststep with only `status_code=200` is not complete.
2. **every `covered` row in the field_matrix that points at this teststep must have a matching assertion path in the `validate` block**. E.g. if the field_matrix says `orders[].orderNumber` is covered by `API-OL-001`, then `API-OL-001`'s validate block must assert on `body.data.orders.orders[0].orderNumber`.
3. **the assertion type must match the field property** (see `qa-execution-design` SKILL.md §2):
   - `required` field: assert non-empty (`length_greater_than: 0` or equivalent)
   - `enum` field: assert the value is within the allowed set
   - `nullable` field: assert the fallback behavior when the value is null
   - aggregated field: assert the computed result matches its source
4. **`qa.sh complete automation` checks all of this automatically**:
   - every HTTPRunner-owned case in the manifest has a teststep whose name contains the case_id
   - every teststep's validate block contains at least one `body.*` assertion
   - any violation is rejected by the gate

### 6. Profile tag rules

Profile definitions are in `qa-skill/SKILL.md`. `full` must include every covered automation item by default.

### 7. Live / Boundary classification

Automation assets are classified by data origin:

- `specs/live/`: uses real catalog data; `page.route()` is **forbidden**
- `specs/boundary/`: only boundaries a real API cannot trigger (401, null fields, empty state)

Full rules in `references/catalog-management.md`: the catalog `catalog.json` is the source of truth;
live specs take values via `seed(key)` and assert exact strings against catalog fields (`title` /
`likeCount` / `commentCount` ...); HTTPRunner declares `seed_*` in `config.variables` with a minimum
query per step plus `equals` on the truth; when a seed is missing use `test.skip()` (not `test.fail()`);
a real environment is used only for drift checks in `seeds/discover.ts`.

### 8. A spec is a mechanical translation of AC (behavior level) plus field_matrix (wire level)

This node introduces no new assertion-writing constraints. The spec author's job is to merge two upstream
artifacts mechanically, not to improvise — **behavior intent comes from the behavior-level AC in the
functional md, wire-level detail from the field_matrix of the execution design** (Layer 1/2 of the
functional md is behavior level and holds no operation name or field path; find the latter by `case_id`
in the field_matrix):

- AC Layer 1 (behavior level: which query or mutation is triggered, with which conditions) + field_matrix (operation name / `variables.*` paths) → `waitForRequest` for that operation plus parameter checks in the spec
- AC Layer 2 (behavior level: success or not, what the result satisfies) + field_matrix (`data.*` paths / status) → `waitForResponse` plus response.status / response.body checks in the spec
- AC Layer 3 → the corresponding DOM locator's `toBeVisible` / `not.toBeVisible` / `toHaveText`
- AC Layer 4 → `await page.reload()` followed by the Layer 3 assertion again

If an AC lacks a layer → STOP at the spec stage and go back to case-design to complete it; **never bypass
with a weak assertion** (this is the root cause of build-004 Bug #6/#7).

Full AC writing standards: [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1-§3.

### 9. Mandatory performance-monitoring injection (hard constraint)

Authoritative rules: [`../../references/core/performance-monitoring.md`](../../references/core/performance-monitoring.md).
This step must:

- **HTTPRunner**: every teststep's `validate` block must include `- {check: '${rt($response)}', comparator: less_than, expect: 700}`, or a `# rt-exempt: <reason>` comment on the step (only the exemption types listed in §2.3 of the standard). `scripts/lint-httprunner-rt.py` scans this in the close gate and a missing injection is rejected by [CLOSE-GATE-10].
- **Lighthouse**: every user-visible page this feature touches must be registered in `tests/performance/lighthouse/pages.<feature_slug>.ts` (each entry tagged with `feature`). A new file needs an import plus an entry in `ALL_PAGES` inside `pages.ts`.
- thresholds are not decided here (use the defaults in [`thresholds.ts`](../../../../../tests/performance/lighthouse/thresholds.ts)); override a page only with a justified reason and a rationale comment at the top of the file.

## Completion checklist

- every `must_automate` item landed or blocked
- every case owned by `Playwright` / `HTTPRunner` / `Playwright + HTTPRunner` has a `Reuse / Update / Add / Blocked` decision
- every case owned by `Playwright` / `Playwright + HTTPRunner` has its own Playwright `test_title`
- every case owned by `HTTPRunner` / `Playwright + HTTPRunner` has a teststep in YAML whose name contains the case_id
- every HTTPRunner teststep's validate block contains at least one `body.*` field assertion
- **every P0 data-interaction Playwright spec asserts the network contract via `waitForRequest` or `waitForResponse`** (see `references/core/automation-common-standards.md` §3.2.1)
- **every asset that writes data to a shared live environment meets the self-cleaning standard**: self-provided data, in-case `finally` or a trailing cleanup step in YAML (with assertions), spec-level prefix cleanup, capture-and-restore for shared state (see `references/core/automation-common-standards.md` §3.5)
- every `covered` field traces to a file and a locator
- Live / Boundary classification is correct and no live spec calls `page.route()`
- automation files are split clearly by responsibility
- the manifest has been filled in
