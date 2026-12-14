# Automation common standards

## §1 General

This file defines the shared quality bar for every automation asset (Playwright and HTTPRunner).
The `qa.sh` gates judge against this file.

## §1.1 First principle: the case design is the source of truth for assertions

**Assertions always come from the case design (the catalog), never from whatever the API or the frontend
happens to return today.**

- ✅ case design = catalog field value = test assertion; agreement across the three is the default expectation
- ✅ implementation diverges from the design → the test fails → a real bug (failing is the test doing its job)
- ❌ "the API returns X so assert X" / "the frontend renders Y so assert Y" — implementation-driven assertions, forbidden
- ❌ when FE/BE is not ready, assert how it looks today — stay RED as a bug_sentinel

Full rules, catalog `displayXxx` design, which catalog field types HTTPRunner and Playwright each own, and
the boundary "a display-only case should not be written in HTTPRunner" live in
[`../catalog-management.md` §0](../catalog-management.md). This section is only a cross-reference.

On conflict, **§1.1 outranks every other assertion-strength rule**. R0–R4, filter value selection and the
template DRY ban regulate "how to write it stably" *after* the case-design truth is settled; they never
license "degrade the assertion because the implementation is limited".

## §2 HTTPRunner assertion depth

See `qa-automation` SKILL.md §minimum assertion depth for HTTPRunner teststeps.

## §3 Playwright assertion standard

### §3.1 Basic assertions

- assert user-observable results
- a main flow covers at least: the page is reachable, the key action, the result landing

### §3.2 Network-contract assertions for data-interaction cases

#### §3.2.1 Definition and scope

**A data-interaction case** is an action that changes the page's data content:

- filter
- search
- view / tab switch
- sort
- delete
- export
- create
- update
- sync

**Two implementations, two assertion paths (this is the key):**

| Shape | Trait | Assertion family |
|---|---|---|
| **server-side** | every action fires a backend/GraphQL request, the result set comes from the backend | **R1–R4** (network-contract assertions) |
| **client-side** | one bulk fetch, then filter/search/sort/pagination happen in the browser (**no request per action**) | **R5** (result-set invariant assertion) |

> ⚠️ **Do not assume "data interaction = a network round trip".** A client-side design (PRD explicitly says
> "fetch once, process in the browser") fires **no request** per action, so R0–R4 never trigger → without R5
> the assertion degrades to "the control exists", and "is the filtered/searched result set actually right" is
> never checked — exactly the root cause of a location-list filter/search suite that only verified UI presence.

#### §3.2.2 The P0 data-interaction triad (mandatory)

A P0 data-interaction Playwright test must contain all three:

1. **positive assertion**: after the action, the expected data is visible
2. **negative assertion**: after the action, unexpected data is invisible or the count changed
3. **network-contract assertion**: the GraphQL request parameters are correct **and** the response data meets the condition

#### §3.2.3 What counts as a valid network-contract assertion

Everything below must hold:

**Rule R1 — no empty catch swallowing a network assertion**

The await of `waitForRequest` / `waitForResponse` **must not** be wrapped in an empty `catch` or a
comment-only `catch`. An empty catch disguises "the server never received the request" as a pass.

```typescript
// WRONG — the empty catch hides the "no request fired" failure
try {
  const response = await responsePromise
  expect(response.status()).toBe(200)
} catch {
  // client-side only
}

// WRONG — a catch that only holds a comment
try {
  const response = await responsePromise
} catch (e) {
  // TODO: handle later
}
```

```typescript
// CORRECT — await directly; a timeout fails
const response = await responsePromise
```

```typescript
// CORRECT — an explicit test.fail or test.skip inside the catch
try {
  const response = await responsePromise
} catch {
  test.fail(true, 'Expected GraphQL request was not fired')
}
```

**Rule R2 — assert the request parameters or the response data**

Checking only `response.status() === 200` is not an assertion. Do at least one of:

- assert the request body carries the expected parameters: `expect(request.postDataJSON().query).toContain('filter')`
- assert the response body matches the condition: `expect(order.fulfillmentStatus).toBe('unfulfilled')`

```typescript
// WRONG — status code only
const response = await responsePromise
expect(response.status()).toBe(200)

// CORRECT — assert the response data
const response = await responsePromise
const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
for (const order of orders) {
  expect(order.fulfillmentStatus).not.toBe('fulfilled')
}
```

**Rule R3 — weak assertions never stand in for data correctness**

These assertions cannot carry data correctness:

| Weak assertion | Problem |
|--------|---------|
| `countAfter <= countBefore` | vacuously true when nothing changed |
| `expect(searchInput).toHaveValue(v)` | proves the input holds a value, not that data was filtered |
| `expect(tab).toContainClass('active')` | proves CSS changed, not data |
| `if (count > 0) { expect(...) }` | count = 0 skips the core assertion entirely |
| `if (count >= N) { ...core assertion... }` (without `else` / `test.fail`) | a missed selector short-circuits the assertion; the test passes vacuously forever |
| `await locator.isVisible({ timeout }).catch(() => false)` as the only guard of a core assertion | a timeout is swallowed; hit or miss, nothing fails |
| `expect(text.length).toBeGreaterThan(0)` instead of an order / equality / containment assertion | proves "there is text", not that it is right |

**Rule R4 — assertions need a hard failure path**

Core assertions (network contract plus business result) must **hard-fail** when a selector matches nothing,
a response is empty or an element is invisible; none of these patterns may swallow that:

1. wrapped in `if (count >= N)` / `if (element).isVisible()` with **no `test.fail()` / `throw` / alternative `expect().toXxx()`** in the false branch
2. swallowed by `.catch(() => false)` / `.catch(() => undefined)`
3. only a secondary "exists so it is fine" assertion (`expect(x.length).toBeGreaterThan(0)`) with no primary assertion matching the test title

Judgment: **if the implementation is replaced by a stub that always returns an empty state and the test still
passes, the test violates R4.**

**Rule R5 — client-side data interaction must assert a result-set invariant**

When the interaction is **client-side** (no request per action, so R1–R4 do not apply), asserting only that
"the control exists" (`toBeVisible()` on the filter/search/tab widget) or that "one known row appears or
disappears" is **not allowed**. Assert an **invariant over the visible result set** after the action:

- **positive invariant**: after filtering / searching / switching tabs, **every currently visible row satisfies the condition** (not just the fixture you inserted). E.g. the Warehouse tab → read each visible row's Type column and assert **all** equal Warehouse; searching "wareh" → assert **every visible row's** name/address contains that substring
- **non-empty guard**: first assert `visible rows ≥ 1` (positive scenario), otherwise "all rows satisfy" is **vacuously true over zero rows** — the same hole as R4
- **negative scenario**: when nothing matches, assert the empty state / 0 rows (searching a non-existent keyword → empty state)
- **AND/OR semantics**: with multiple conditions, assert every visible row satisfies all of them (AND) or at least one (OR)

```typescript
// WRONG — only proves the control exists (the original hole in location-list filtering)
await expect(page.getByRole('menuitem', { name: 'Capability' })).toBeVisible()

// WRONG — only proves "the row I inserted is there" (single-fixture presence; whether the rest were filtered is untested)
await expect(page.getByText(myFixtureName)).toBeVisible()

// CORRECT — result-set invariant: every visible row satisfies it, and there is at least one row
const rows = await visibleRows(page)
expect(rows.length, 'result set is non-empty (anti-vacuous)').toBeGreaterThan(0)
for (const r of rows) expect(await typeCell(r), 'Type of every row on the Warehouse tab').toBe('Warehouse')
```

> Judgment (same origin as R4): **if the filter/search implementation is changed to a stub that filters
> nothing and returns everything, and the test still passes, the test violates R5.** Checking only that a
> control exists, or that one fixture row exists, still passes under that stub.

#### §3.2.3b Either-or coverage gate (R2 ∨ R5, mandatory)

Every **P0/P1 data-interaction case** must satisfy **R2 (server-side network-contract assertion) or R5
(client-side result-set invariant)**:

- server-side → R1–R4 (R2 being the core result assertion)
- client-side → R5
- **neither** (only control presence / CSS change / single-row existence) → **the gate refuses**

> This is the gate that closes the location-style hole: R0–R4 used to trigger only when a request fired, so a
> client-side filter escaped the whole family. The either-or gate guarantees the result set is asserted
> whether it is server-side or client-side.

#### §3.2.4 Recommended patterns

**Search**

```typescript
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  searchInput.press('Enter'),
])

// verify the request parameters
const body = request.postDataJSON()
expect(body.query).toContain('search')  // or toContain a specific filter variable

// verify the response data
const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
expect(orders.every(o => o.name.includes(searchTerm))).toBe(true)
```

> Note: `'/graphql'` is the default convention. If your project mounts GraphQL elsewhere (`GRAPHQL_BFF_PATH`)
> or behind a gateway (`GRAPHQL_FALLBACK_URL`), configure it in `qa.env`; the assertion still matches on the
> path fragment.

**Tab / view switch**

```typescript
const [response] = await Promise.all([
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  page.locator('button', { hasText: 'Unfulfilled' }).click(),
])

const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
for (const order of orders) {
  expect(order.fulfillmentStatus).not.toBe('fulfilled')
}
```

**Filter**

```typescript
// Convention: filterField is the field being filtered, filterValue is the value
// (e.g. filterField = 'financialStatus', filterValue = 'paid')
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  applyFilterButton.click(),
])

// Request parameters: the frontend must carry the filter into the request body
const reqBody = request.postDataJSON()
const rawQuery = reqBody.query ?? ''
const vars = reqBody.variables ?? {}
// Assert the filter field or value appears in the query/variables (structural evidence that the UI intent
// was translated into GraphQL input)
expect(
  rawQuery.includes(filterField) ||
  JSON.stringify(vars).includes(filterField)
).toBe(true)
expect(
  rawQuery.includes(filterValue) ||
  JSON.stringify(vars).includes(filterValue)
).toBe(true)

// Response data: hard-assert row by row that every order satisfies the filter (the anti-stub failure path)
const json = await response.json()
const orders = json.data.orders.orders
expect(orders.length).toBeGreaterThan(0)
for (const order of orders) {
  expect(order[filterField]).toBe(filterValue)
}
```

> **Key**: a filter block needs both (1) an assertion on the filter parameters in the request body and (2) a
> hard row-by-row assertion on the response. If the frontend filters client-side (no request) or the backend
> ignores the filter (returns majority data), this template hard-fails. **Do not** use a soft assertion such
> as `expect(allMajority).toBe(false)` (a stub that always returns majority still passes it, violating R4).

#### §3.2.4a Filter value selection (with R3)

A NET test's filter / search / view value must satisfy one of:

1. **minority value**: at most 20% of the live data snapshot (recommended)
2. **independent fixture value**: data the test injects itself through setup-api (no dependence on live distribution)
3. **explicit waiver**: the manifest declares `filter_value_waiver: "<reason>"` (edge cases only)

**Counter-example**: testing a filter with `financialStatus:"paid"`, which is 96% of rows. Even if the
frontend forgets to filter client-side, 96% of the first 20 are paid, so `expect(order.financialStatus).toBe('paid')`
still passes roughly 44% of the time.

#### §3.2.4b Template DRY ban

The `Promise.all([waitForRequest, waitForResponse, action])` triple **must be written inline in every NET
test**; it may not be extracted into a helper, a shared utility or a `waitForXxxResponse(page, trigger)` wrapper.

**Why**: when an LLM or a developer abstracts it, the `waitForRequest` side is easily dropped, degrading the
bilateral network contract to a unilateral response-only assertion. Inline writing resists that drift.

The only allowed helper is a business-logic function inside an `expect(...)` block (a pure function that takes no `page`).

#### §3.2.5 What the qa.sh gate checks

`qa.sh complete automation` runs these checks on every P0 data-interaction Playwright spec:

| Rule | Check | How | On failure |
|------|--------|----------|----------|
| R0 | contains a network-assertion keyword | the file contains `waitForRequest` / `waitForResponse` / `expectGraphQLRequest` | refuse |
| R1 | nothing swallowed by an empty catch | within 30 lines after `waitForResponse`, no empty `catch {}` or comment-only catch | refuse |
| R2 | contains a response-body assertion | the file combines `*Response.json()` or `postDataJSON()` with `expect` | refuse |
| R4 | assertion not short-circuited by a condition | in a test body containing `waitForResponse` / `waitForRequest`, if any `expect(...)` is guarded only by `if (count [<>=] N)` / `.isVisible(...).catch(() => false)` with no `test.fail` / `throw` / `else` branch | refuse |
| R5 | client-side data interaction asserts a result-set invariant | `scripts/lint-clientside-resultset.py` scans tests containing data-interaction keywords (filter/search/sort/tab); a test with **no** network assertion (`waitForResponse`/`waitForRequest`), **no** result-set invariant helper (`expectEveryVisibleRowMatches` / `visibleRows`) and **no** `// result-set-exempt: <reason>` marker (a pure control-presence structural case) → hit | **warn-only (initially)**: list the violations without blocking the close gate; once existing specs carry waivers or assertions, QA-lead flips it to strict |

Note: R3 (the weak-assertion list) is a hard criterion for case review and is not scanned automatically by
`qa.sh`; the human review stage of `02-qa-case-review-execution` enforces it.

## §3.5 Shared-environment test data lifecycle (self-cleaning)

Applies to every automation asset that performs real writes against a **shared live environment** (shared
org / store / account). The principle in one line: **data a case creates is deleted by that case's own final
step**; no reliance on manual cleanup afterwards, and no assertions built on long-lived rows in a shared environment.

### §3.5.1 Self-provision

- data an assertion depends on is created by the case itself (setup-api or a prerequisite step); it never references a long-lived row that "happens to exist" in the shared environment. Long-lived rows get renamed, deleted or restated — the historical lesson: cases asserting duplicate-name triggers or type display on existing rows either failed falsely or skipped wrongly once those rows drifted
- the only exception is an **explicitly declared environment baseline** (documented invariant data); a case using a baseline must produce a locatable failure when the baseline drifts, never a silent skip

### §3.5.2 Cleanup lines (stated per runner's failure semantics)

The two runners have **different** cleanup coverage and must not be conflated:

| Layer | Mechanism | What it covers |
|---|---|---|
| inside an e2e case | `try/finally` deletes the case's own fixture and restores changed shared state (e.g. capture-and-restore of a default flag) | normal execution **and assertion failures** — a thrown assertion still runs the finally |
| inside an HTTPRunner case | a fixed `(cleanup)` / `(restore)` step at the end of the YAML | **only paths that reach the end** — HTTPRunner has no finally semantics, so a mid-way step failure aborts and skips the trailing cleanup; that gap is covered by the unique prefix (§3.5.3) plus the next-round or pre-start sweep (below) |
| spec level | `afterEach` sweeps by fixture prefix plus a `beforeAll` startup sweep | remnants of a **hard crash** (finally / afterEach never ran) and of HTTPRunner mid-way failures |
| script level | temporary diagnostic, screenshot and probe scripts that create data also clean up in `try/finally` | ad-hoc script crashes (in practice the most common source of residue) |

- HTTPRunner cleanup / restore steps **must carry assertions** (the delete returns the target id, the restore is read back); a silent cleanup failure is no cleanup.

### §3.5.3 Fixture naming convention

- self-created data always uses a **recognizable, runtime-unique** prefix (`<QA marker>-<runner>-<purpose>-<timestamp>`); deletion by prefix is the only safe operation, and data without a prefix may never be touched by any sweep
- e2e and HTTPRunner use distinguishable prefixes so neither sweeps the other's in-flight data

### §3.5.4 Conditional self-heal of shared resource pools

For pools that **saturate or drift across rounds** (quota-based resources, catalog-type resources where
adding an entry changes global visibility), the spec-level `beforeAll` performs a **conditional restore**:

- trigger only in the degraded state (pool saturated / invariant broken); a healthy state is a strict no-op
- delete only data recognizable as a test artifact or non-baseline (by the §3.5.3 prefix plus an explicit baseline allowlist)
- the self-heal granularity must match the case precondition (e.g. a case assumes "each group has at least one available item", so self-heal judges per group, not on the global total — a mismatched granularity still breaks the case under manual handling)

### §3.5.5 Net-state closure verification

- when a full run closes, verify through the API that the environment is back to baseline (zero residue from self-created data, changed shared state restored) and record it in the execution report (a "data net state" line).
- any "residue awaiting manual cleanup" in the report counts as a case defect and is fixed at the §3.5.2 layer that owns it; habitual manual sweeping is not accepted.

## §4 Change log

| Date | Change |
|------|--------|
| 2026-04-16 | First version. Added §3.2 network-contract assertions: R1 empty-catch ban, R2 body assertion requirement, R3 weak-assertion list |
| 2026-04-17 | Expanded the R3 weak-assertion list (`if (count >= N)` / `.isVisible().catch()` / `text.length > 0`). Added R4 hard-failure-path requirement. Added the R4 check to the §3.2.5 gate table |
| 2026-04-20 | Completed the hard assertions in the §3.2.4 filter block (replaced the placeholder comment with request-body parameter assertions plus row-by-row response assertions). Added §3.2.4a filter value selection (minority / fixture / waiver). Added §3.2.4b template DRY ban (the Promise.all triple stays inline). Root cause: runs 002 TC-OF-NET-001 / TC-OL-VIEW-NET-001 lost `waitForRequest` through a helper and picked a majority filter value, so an architectural bug slipped through |
| 2026-06-12 | Added §3.5 shared-environment test data lifecycle (self-cleaning): self-provision / cleanup lines (in-case, spec-level prefix sweep, ad-hoc script discipline) / unique prefix naming / conditional self-heal with matching granularity / net-state closure. Root cause: one acceptance round was repeatedly broken by leftover fixtures and a saturated pool (cases relying on long-lived data failed falsely, saturated business catalogs made tags vanish and caused wrong skips) |
| 2026-06-12 (b) | Per the review of PR #577, §3.5.2 split into e2e and HTTPRunner rows: e2e finally covers assertion-failure paths, HTTPRunner's trailing cleanup covers only paths reaching the end (no finally semantics, mid-way failure skips cleanup, covered by the unique prefix plus next-round / pre-start sweeps), removing the conflict with the bullets below the table |
| 2026-06-26 | Added §3.2.1 server-side versus client-side interaction shapes, §3.2.3a R5 (client-side result-set invariant), §3.2.3b the either-or coverage gate (R2 ∨ R5) and §3.2.5's R5 lint (`scripts/lint-clientside-resultset.py`, **warn-only initially**, strict close-gate wiring pending the QA lead). Root cause: location-list filter/search is client-side with no request, so R0–R4 never triggered, and the suite only verified control presence instead of the result set, missing a batch of filter/search behavior defects |
