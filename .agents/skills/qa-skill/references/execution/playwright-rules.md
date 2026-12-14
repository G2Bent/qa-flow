# Playwright rules (writing, generation, execution)

Merged from the former `playwright-conventions.md` and `playwright-generation.md`; the single execution
reference for Playwright automation. Assertion-strength rules (R0–R4 network-contract assertions, the
weak-assertion list) live in `../core/automation-common-standards.md` §3 and are not repeated here.

## 1. Prerequisites

- `qa-execution-design` is finished
- `qa-execution-review` has passed
- the Playwright checklist is complete
- the user has confirmed entering automation
- for an actual run, the user has explicitly confirmed execution

## 2. Selectors

- prefer semantic selectors (`getByRole` / `getByText` / `getByLabel`)
- avoid depending on brittle styling-only classes
- fall back to structural selectors only when the page offers no steadier anchor

## 3. Assertions

- assert user-observable results
- a main flow covers at least: the page is reachable, the key action, the result landing
- visual or layout defects need boundary, position or visibility assertions as a backstop
- data-interaction scenarios follow the R0–R4 network-contract assertions in `automation-common-standards.md` §3.2

## 4. Naming and file granularity

- file names express business intent, never `test1`
- one spec file covers a group of strongly related scenarios of the same sub-module
- **one functional case maps to one independent `test(...)`**; several cases may not share one `test_title`
- scenario names should map straight onto a QA case or risk point
- `test_title` must contain the `case_id` explicitly so it traces uniquely
- files are organized by sub-module, e.g.:
  - `order-list-search.spec.ts`
  - `order-list-filter.spec.ts`
  - `order-list-delete.spec.ts`
  - `order-detail-timeline.spec.ts`

Recommended example:

- file: `order-list-search.spec.ts`
- test name: `TC-OSR-002 search by order no returns exact match`

## 5. Data sources

- `specs/live/`: uses **real catalog data**; `page.route()` is **forbidden**
- `specs/boundary/`: `page.route()` mocks, only for 401 / null / empty boundaries a real API cannot trigger

Live spec data rules:

- catalog source of truth: `tests/qa/test-data/seeds/catalog.json`
- take values through the typed loader: `seed(<key>)` from `tests/e2e/seeds/loader.ts`, where the key must exist in the catalog
- **assertion values reference catalog fields directly** (`title` / `likeCount` / `commentCount` ...), never pulled from a live API just before asserting
- hard-coding order numbers or ids is forbidden
- when a seed is missing use `test.skip()`, not `test.fail()`
- the real environment serves only `seeds/discover.ts`, to verify the catalog is still reproducible (drift detection)

The full catalog rules live in `catalog-management.md`.

## 6. `test.skip` scope rule

`test.skip()` may be called **only inside a `test()` callback**.

Calling `test.skip()` at the top level of a `test.describe()` block is **forbidden**, because Playwright treats
it as a describe-level skip and skips every test in the suite — including tests that do not depend on that condition.

```typescript
// WRONG — skips ALL tests in the describe block
test.describe('order list', () => {
  test.skip(!hasSeed('withReturns'), 'no returns seed')
  test('unrelated test', async ({ page }) => { ... })  // also skipped!
})

// CORRECT — skips only that specific test
test.describe('order list', () => {
  test('returns badge appears', async ({ page }) => {
    test.skip(!hasSeed('withReturns'), 'no returns seed')
    ...
  })
  test('unrelated test', async ({ page }) => { ... })  // runs normally
})
```

This rule is hard; code review must check it.

## 7. Writing requirements

- Playwright scenarios default to `async ({ page, request })`; do not take only `page`
- for scenarios needing unique data, prefer API seeding through `request`; routine assertions should prefer existing catalog seeds
- cleanup belongs in `try / finally` by default, so it runs even on failure
- beyond page assertions, add one layer of API-assisted assertions checking that key fields agree with the page
- when cleanup cannot be automated, the execution design or the QA Gate must record the risk and the residue it leaves
- page-type functional cases enter Playwright by default; when one does not, the reason is stated at execution design, not quietly skipped at the scripting stage

## 8. Working order

1. split the Playwright file scope by sub-module
2. map every `Playwright` / `Playwright + HTTPRunner` case onto its own `test(...)`
3. decide which `quick / full / release` profile tags this script belongs to
4. classify live versus boundary: normal flows into `specs/live/` (catalog typed loader), boundaries into `specs/boundary/` (mocks allowed)
5. draft the script; the default shape is `API setup -> UI act -> UI/API assert -> API cleanup`
6. run Playwright only after the user confirms execution
7. record the results and feed them into the execution summary; this reference never issues a release verdict

## 9. Output

When generating scripts use:

- `../../assets/playwright-template.md`
