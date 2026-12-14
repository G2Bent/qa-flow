# Step Prompt — qa-automation

Goal: turn the reviewed execution design into real Playwright / HTTPRunner assets and close the automation mapping loop.

## §0 First principle: the case design is the source of truth for assertions (highest priority)

**The first rule when writing automation**: assertion values come from the catalog and the case design, **not**
from whatever the API or the frontend returns right now.

- the API returns `"submitted"` → catalog `displayStatus="published"` → the spec writes `getByText("published")`, **not** `getByText("submitted")`
- the FE renders a raw enum / drops the thousands separator / falls back wrongly → still assert per the catalog and let the test go RED; that is the bug_sentinel
- never force a raw-enum assertion into an HTTPRunner case for a "FE display case" (that is implementation-driven); display-only cases appear in Playwright only

Full rules in [`.agents/skills/qa-skill/references/catalog-management.md` §0](../../../.agents/skills/qa-skill/references/catalog-management.md).
**This rule outranks every other rule in this prompt** — including the §P0 NET templates, the Self-Check section
and the profile rules below.

## Authoritative rules (not repeated here; on conflict these win)

- `.agents/skills/qa-skill/sub-skills/qa-automation/SKILL.md`
  - behavior rules, existing-asset handling `Reuse / Update / Add / Blocked`, the completion checklist, Playwright output granularity, the HTTPRunner assertion-depth floor (§5), profile and live-boundary classification (§7).
- `.agents/skills/qa-skill/references/core/automation-common-standards.md`
  - §2 HTTPRunner assertion depth, §3 Playwright assertion standard, §3.2 the P0 data-interaction triad, the R1/R2/R3/R4 anti-patterns, §3.2.4 recommended patterns, §3.2.4a filter value selection, §3.2.4b the template DRY ban, §3.2.5 the gate checklist.
- `.agents/skills/qa-skill/references/execution/playwright-rules.md`
  - selectors, test naming and case_id mapping, file granularity, `test.skip` scope, catalog typed-loader integration, working order.
- `.agents/skills/qa-skill/references/execution/httprunner-standard.md`
  - YAML writing principles, comment-block rules, how to run (`hrp pytest`; `hrp run` is **no longer used**), known Go-fork differences.
- `.agents/skills/qa-skill/references/catalog-management.md`
  - catalog `<domain>.json` as source of truth, the displayXxx convention, the typed loader, Playwright catalog-driven exact-string assertions, HTTPRunner `config.variables` plus a minimum query per step plus `equals` on the truth, drift responsibilities.

## Writing a spec = mechanically translating the AC

This node introduces no new assertion rules. The spec author mechanically composes **behavior intent (the
behavior-level AC in the functional md) + wire level (the execution design's field_matrix, looked up by case_id
for operation names and field paths)** into code:

- AC Layer 1 (behavior level) + field_matrix (operation name / `variables.*` paths) → `waitForRequest` for that operation plus parameter checks
- AC Layer 2 (behavior level) + field_matrix (`data.*` / status) → `waitForResponse` plus status and body checks
- AC Layer 3 (DOM end state) → `toBeVisible` / `not.toBeVisible` / `toHaveText` on the matching locator
- AC Layer 4 (persistence check) → `page.reload()` then assert Layer 3 again

**If a layer is missing from the AC, STOP** and go back to `qa-case-design` to complete it; never bypass it with
a weak assertion (that was the root cause of build-004 bugs #6/#7 slipping through 4 builds).

The full AC standard is in
[`.agents/skills/qa-skill/references/core/assertion-strength.md`](../../../.agents/skills/qa-skill/references/core/assertion-strength.md) §1–§3.

## The mandatory P0 data-interaction NET template (inline, must read, no drift)

This prompt deliberately inlines the three canonical templates from §3.2.4, because **"go read §3.2.4" is far
more likely to be skipped than an inline code block**. Every P0 data-interaction Playwright test (search / filter /
view / sort / delete / export / create / update / sync) must start from one of these verbatim, and every deviation
must be explained line by line in the automation artifact's `## Self-Check` section.

### Template A — search

```typescript
// in the context of searchInput.press('Enter'), searchTerm is the string being searched
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  searchInput.press('Enter'),
])

// (1) verify the request parameters: the frontend must put the term into query / variables
const body = request.postDataJSON()
expect(body.query ?? '').toContain('search')  // or toContain a concrete filter key such as 'keyword' / 'tag'

// (2) verify the response data row by row (anti-stub)
const json = await response.json()
const notes = json.data.notes
expect(notes.length).toBeGreaterThan(0)
expect(notes.every(n => n.title.includes(searchTerm))).toBe(true)
```

> Note: the templates match `'/graphql'` throughout. If your GraphQL mounts elsewhere (`GRAPHQL_BFF_PATH`) or
> behind a gateway (`GRAPHQL_FALLBACK_URL`), configure it in `qa.env`; assert on the path fragment and never
> hard-code a domain.

### Template B — tab / view switch

```typescript
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  page.locator('button', { hasText: 'Unfulfilled' }).click(),
])

// (1) request parameter assertion: a tab switch must carry the matching filter
const reqBody = request.postDataJSON()
expect(
  (reqBody.query ?? '').includes('fulfillmentStatus') ||
  JSON.stringify(reqBody.variables ?? {}).includes('unfulfilled')
).toBe(true)

// (2) row-by-row response assertion (if the frontend really filters, everything should be unfulfilled)
const json = await response.json()
const items = json.data.notes
expect(items.length).toBeGreaterThan(0)
for (const item of items) {
  expect(item.fulfillmentStatus).not.toBe('fulfilled')
}
```

### Template C — filter

```typescript
// Convention: filterField is the field being filtered (e.g. 'financialStatus'), filterValue the value (e.g. 'partially_refunded')
const [request, response] = await Promise.all([
  page.waitForRequest(req =>
    req.url().includes('/graphql') && req.method() === 'POST'
  ),
  page.waitForResponse(resp =>
    resp.url().includes('/graphql') && resp.status() === 200
  ),
  applyFilterButton.click(),
])

// (1) request parameter assertions
const reqBody = request.postDataJSON()
const rawQuery = reqBody.query ?? ''
const vars = reqBody.variables ?? {}
expect(
  rawQuery.includes(filterField) ||
  JSON.stringify(vars).includes(filterField)
).toBe(true)
expect(
  rawQuery.includes(filterValue) ||
  JSON.stringify(vars).includes(filterValue)
).toBe(true)

// (2) hard row-by-row response assertions
const json = await response.json()
const items = json.data.notes
expect(items.length).toBeGreaterThan(0)
for (const item of items) {
  expect(item[filterField]).toBe(filterValue)
}
```

### Filter / search / view value selection (§3.2.4a)

A NET test's filter / search / view value **must** satisfy one of:

1. **minority value**: at most 20% of the live data snapshot (recommended)
2. **independent fixture value**: data the test injects itself through setup-api
3. **explicit waiver**: the manifest declares `filter_value_waiver: "<reason>"` (edge cases only)

Counter-example: `financialStatus:"paid"` is 96% of the order pool, so 96% of the first 20 rows are paid; even
with the frontend failing to translate client→server, `expect(...).toBe('paid')` still passes ~44% of the time
(a stub always passes → violates the R4 judgment).

### Ban: never extract the `Promise.all` triple into a helper (§3.2.4b)

```typescript
// (x) forbidden
async function waitForOrdersResponse(page, trigger) {
  const [response] = await Promise.all([page.waitForResponse(...), trigger()])
  return await response.json()
}

// (x) forbidden
const body = await waitForOrdersResponse(page, () => searchInput.press('Enter'))
```

**Why**: abstraction drops the `waitForRequest` side very easily, degrading a bilateral network contract to a
unilateral response-only assertion. Run 002's TC-OSR-NET-001 / TC-OF-NET-001 / TC-OL-VIEW-NET-001 lost the request
side through a `waitForOrdersResponse` helper; only the search one was caught by luck when it timed out.

**Inline writing is deliberately anti-DRY.** Every NET test copies `Promise.all([waitForRequest, waitForResponse, action])` verbatim.

### The `## Self-Check` section (mandatory in the automation artifact)

The step 03 automation artifact must contain a `## Self-Check` section answering, for each new NET-xxx test:

| Test | Q1: if the backend is replaced by a stub returning the first 20 live rows without applying the filter, would the assertion still pass? | Q2: what share of the live snapshot does the filter value have? Reason when above 20%? | Q3: was template A/B/C used verbatim? What deviates? |
| --- | --- | --- | --- |
| TC-XX-NET-001 | yes/no + the basis | % + why this value | deviation list + reason |

Q1 answered "yes" → the test violates the R4 judgment and must be rewritten.
Q3 with a non-empty deviation list containing "changed to a helper" or "dropped waitForRequest" → violates §3.2.4b and must return to the inline bilateral form.

> Where the authoritative `automation-common-standards.md §3.2.4 / §3.2.4a / §3.2.4b` disagrees with the inline
> content above, that document wins. This section is the working copy of the high-frequency items.

## Required reading

1. `01-qa-execution-design/result.md`
2. `02-qa-execution-review/result.md`
3. this feature's execution design document / manifest / field matrix / automation mapping

## Process constraints for this step

1. output the `QA Gate` before any QA action.
2. run `scripts/qa.sh enter <feature_slug> automation` before executing.
3. use the `qa-automation` sub-skill.
4. consume only the reviewed execution ownership; never re-decide which case runs where.
5. write the assets against the implementation already in the repository; do not reverse-design product behavior to fit the QA flow.
6. **Playwright and HTTPRunner land in the same step**: completing with Playwright done and HTTPRunner "added later" is not allowed.
7. when a case genuinely cannot land, mark it `Blocked` explicitly with the reason in the manifest / result.md.
8. when done, run `scripts/qa.sh complete <feature_slug> automation --artifact <path> --manifest <path>`.
9. write what landed, the asset paths and any blocker into the step's `result.md`.

## Gate behavior

`qa.sh complete automation` hard-validates per the gate table in `automation-common-standards.md` §3.2.5 (R1 / R2 /
R3 / R4 plus the HTTPRunner `body.*` assertion plus teststep ↔ case_id traceability). That table governs rule
changes; this prompt does not restate it.
