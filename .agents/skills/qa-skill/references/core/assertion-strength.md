# Assertion strength standard

> This file covers **one thing**: make the translation from "functional case → e2e spec / HTTPRunner yaml"
> a mechanical, deterministic step.
>
> Core idea: **write the AC specific enough that downstream has no room to cut corners**. A vague AC ("the
> user sees a prompt") leaves the spec author space to escape through affordance-only assertions. An AC
> written to the API contract, the DOM end state and persistence leaves downstream **no freedom at all**.
>
> Consistent with [`automation-common-standards.md`](automation-common-standards.md) §1.1 (first principles).
> Where they conflict, this file wins.

## §0 Why this standard exists

build-004 surfaced two HIGH-severity bugs (#6 Delete stub / #7 Export CSV 422). Their common shape:

- **the AC was roughly right**: "#1259 disappears from the list and is still gone after a refresh", "the header has exactly 44 columns"
- **but the author cut corners** and wrote `expect(modal).toBeVisible()` and `expect(constArr.length).toBe(44)` — assertions a stub implementation also passes
- the false PASS cleared the close gate and **4 builds were missed**

Root cause: the AC never listed explicitly **what the user must be able to observe afterwards** and **how a
wrong implementation would fail**; whether to fill that in was left to the author's conscience.

The fix (**one rule**): every AC is written complete in four layers, which makes the downstream translation
mechanical.

## §1 The four-layer AC (responsibility split by stage)

The four layers are a contract **filled in across two QA stages**. Every functional case's expected-result
column ends up with four layers, but each layer is filled at a different point:

| Layer | Content | Filled at | Skill responsible |
| --- | --- | --- | --- |
| Layer 1 API contract (behavior level) | which query / mutation is triggered, with what conditions, how many calls, success or not | **before development** | `qa-case-design` |
| Layer 1 API contract (wire level) | operation name, required parameters, field paths | **after development** | `qa-execution-design` (into the field_matrix) |
| Layer 2 API response (behavior level) | the query succeeds without a business error, and the result meets the business condition (every row / total) | **before development** | `qa-case-design` |
| Layer 2 API response (wire level) | status code, body field paths and values, absence of `body.errors` | **after development** | `qa-execution-design` (into the field_matrix) |
| Layer 3 DOM end state | locatable elements, copy, state badges, start state plus end state | **before development** | `qa-case-design` |
| Layer 4 persistence check | state survives a page reload or re-entry | **before development** | `qa-case-design` (mandatory for write cases) |

**Stage rules (hard constraints)**:

- at `qa-case-design`: every case writes **Layer 1/2 (behavior level) + Layer 3 + Layer 4 + failure preconditions (DOM level)**. Layer 1/2 states the **behavior-level** contract — which kind of query/mutation, with which filter/input conditions, how many calls, success or not, whether the result meets the business condition ("every row satisfies Payment=Paid"). **No wire-level** content (operation name / `variables.*` / `data.*` / field path / default pagination).
- concrete operation names and response fields may not be filled at `qa-case-design`; the reason is the hard rule "do not design API tests and automation mapping before development" in [`../../SKILL.md`](../../SKILL.md) §workflow overview.
- at `qa-execution-design`: against the implemented behavior, put the wire-level form of Layer 1/2 (operation name + field paths + response value assertions) into an **independent field_matrix** (`tests/qa/api/{domain}/`, keyed by `case_id`), and **never write it back into the functional md's Layer 1/2** — those stay behavior-level.
- `qa-execution-design` **does not change** anything else in the functional case file (Layer 3/4, title, id, owner); it only adds Layer 1/2 wire-level detail.

The per-layer definitions below are the wire-level end state (landed by `qa-execution-design` in the
field_matrix); `qa-case-design` writes only the behavior-level form (which query, conditions, call count,
success or not, what the result satisfies), never an operation name or field path:

### Layer 1 — API contract (which backend call the action triggers)

Mandatory only for read-input / write cases; a display-only case leaves it as "none (display only)".

State:

- **operation / mutation name** (e.g. `deleteOrders` / `ExportOrders` / `searchOrders`)
- **required parameters and field paths** (e.g. `variables.ids` contains the id of #1260, `variables.filter.financialStatus = "paid"`)
- **call-count constraint** (e.g. "double-click protection: at most one request per action")

### Layer 2 — API response (what a successful response looks like)

State:

- **status code** (usually 200)
- **`body.errors` must be absent** (GraphQL APIs)
- **key value constraints** (e.g. `body.data.orders.orders.every(o => o.financialStatus === "paid")`, citing catalog truth)

### Layer 3 — DOM end state (what the page shows when the action finishes)

State:

- an element appears / disappears / its text content (a locatable element, e.g. "row `#1260` no longer appears in the table tbody")
- state badge or banner copy (catalog truth)
- mandatory for every read-input / write case

### Layer 4 — persistence check (write cases only)

State:

- after a reload or re-entry the state still matches Layer 3
- when it is genuinely not persisted (memory only), write "none (no persistence needed)"

### Trailing — failure preconditions (mandatory)

Every AC ends with ≥ 2 statements of "which implementation error makes which layer fail", e.g.:

```
Failure preconditions:
  - the FE sends no deleteOrders request (stubbed implementation) → Layer 1 unmet
  - the API receives the request but does not delete → Layer 4 unmet
  - the DOM does not re-render → Layer 3 unmet
```

Fewer than two means the AC is not designed → go back upstream and complete it.

### Strengthening for E2E composite cases (**Step 2 output only**)

When a case comes from [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §1 Step 2
(the end-to-end main-flow composite case), the four layers must additionally satisfy the constraints below —
otherwise the case degrades into a chain of atomic cases and loses its E2E value.

**Stage applicability**: these constraints follow the §1 stage rules — `qa-case-design` fills the
behavior-level whole-chain sequence for Layer 1/2 (which queries/mutations in which order plus their
dependencies) and the Layer 3 / Layer 4 strengthening (DOM sequence, mandatory persistence, ≥ 3 failure
preconditions covering intermediate DOM transitions); `qa-execution-design` adds the Layer 1 / Layer 2 wire
level (the ordered BFF operations of the whole chain plus each response's fields, and at least one
"any intermediate BFF step errors" failure precondition).

| Layer | Atomic case | E2E composite case extra requirement |
| --- | --- | --- |
| Layer 1 API contract (behavior level @case-design / wire level @execution-design) | a single query or mutation | **case-design**: write the whole-chain **behavior-level sequence** (which queries/mutations in order plus dependencies, e.g. query the list by condition → submit a create → re-query the list), **no operation names**. **execution-design**: add the ordered BFF operation names (`1. validateHostname → 2. createCustomDomain → 3. listCustomDomains`) plus field paths. |
| Layer 2 API response (behavior level @case-design / wire level @execution-design) | a single response | **case-design**: write each step's behavior-level verdict (success or not, whether the result meets the business condition). **execution-design**: add each response's fields (one per Layer 1 operation), at least one containing the **final persisted field** (e.g. the id of the created entity). |
| Layer 3 DOM end state (mandatory at case-design) | the final page state of one action | **the DOM sequence of the whole flow**: the **start state** (empty copy / empty list) + the **key intermediate DOM transitions** (modal opened, fields filled, disabled plus spinner while submitting) + the **end state** (new row shown with its key field values, back on the list after the modal closes). Closing intermediate modals or drilldowns may be omitted, but **writing only start and end states and skipping the middle is not allowed**. |
| Layer 4 persistence check | mandatory for write cases, "none" allowed for display-only | **always mandatory** — an E2E main flow always persists something; "none (no persistence needed)" is not allowed |
| Failure preconditions | ≥ 2 | **≥ 3**, and at case-design they must cover "any intermediate DOM step misses its expectation" (modal never opens / no loading visual while submitting / end state not refreshed / persistence lost); execution-design adds "any intermediate BFF step errors" (Layer 1 step 2 fails, Layer 2 partial response ...). |

#### E2E case anti-patterns (forbidden)

- ❌ stuffing concrete operation names into Layer 1 at case-design → violates the hard rule "do not design API tests and automation mapping before development" in [`../../SKILL.md`](../../SKILL.md)
- ❌ writing only the last mutation in Layer 1 at execution-design (dropping the earlier validation queries) → the whole chain is no longer traceable
- ❌ writing only start and end states in Layer 3 → the key nodes of the user journey cannot be verified
- ❌ writing "none (frontend state)" in Layer 4 → an E2E main flow always persists something, no exemption
- ❌ concentrating every failure precondition on the end state → no coverage of intermediate step errors
- ❌ concatenating several atomic cases and calling it an E2E case → no whole-chain traceability, just a list

## §2 Contrast

### Counter-example (what build-004 actually wrote)

```
TC-OD-001 delete a normal order and it disappears from the list
Expected result:
  1. dialog copy "this removes the selected orders from the system..."
  2. #1259 disappears from the list
  3. still gone after a refresh
```

**Problem**: items 2 and 3 look like "DOM end state" and "persistence", but nothing says which request the
FE must send — leaving the spec author free to check only the dialog copy.

### Good example (written to this standard)

```
TC-RN-020 delete an archived note and it disappears from the list
Input: seed sample-archived (an archived note, no comments, not likeable)
User actions:
  1. tick the row checkbox on row #1260
  2. click the Delete button in the bulk bar
  3. click the Delete confirm button in the modal

Expected result:

[Layer 1 API contract]
  - the API receives a mutation with operation=deleteNote
  - variables.ids contains the id of seed sample-archived
  - the whole action triggers exactly 1 deleteNote request

[Layer 2 API response]
  - HTTP 200
  - body.errors absent
  - body.data.deleteOrders.success === true

[Layer 3 DOM end state]
  - dialog copy = "this removes the selected orders from the system, the upstream source data is untouched"
  - after confirming Delete the modal closes
  - row #1260 no longer appears in the order list table tbody

[Layer 4 persistence check]
  - after reloading /os/orders, #1260 is not in the list

Failure preconditions:
  - the FE sends no deleteOrders request (stubbed implementation) → Layer 1 unmet
  - variables.ids excludes #1260 → Layer 1 unmet
  - the response errors field is not empty → Layer 2 unmet
  - the DOM still shows #1260 → Layer 3 unmet
  - #1260 reappears after the refresh → Layer 4 unmet
```

Faced with the good example, the downstream spec author **has no room to cut corners**: every layer maps to
one concrete assertion.

## §3 Downstream translation rules (how spec / yaml authors consume an AC)

### Playwright spec translation

```typescript
test('TC-OD-001 ...', async ({ page }) => {
  let mutationRequest = null
  page.on('request', (r) => {
    const body = r.postData() ?? ''
    if (/deleteOrders/.test(body)) mutationRequest = r
  })

  // [user actions 1-3] map straight to a click sequence
  await loadOrdersPage(page)
  await rowCheckbox(page, orderId).click()
  await page.getByRole('button', { name: /^Delete$/ }).first().click()
  await page.locator('[role=dialog]').getByRole('button', { name: /^Delete$/ }).click()

  // [Layer 1 API contract]
  await expect.poll(() => mutationRequest, { timeout: 5_000 }).not.toBeNull()
  const reqBody = JSON.parse(mutationRequest.postData()!)
  expect(reqBody.variables.ids).toContain(orderId)

  // [Layer 2 API response] — captured through waitForResponse
  // (this can also be verified inside page.on('response'))

  // [Layer 3 DOM end state]
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(rowOf(page, orderId)).not.toBeVisible()

  // [Layer 4 persistence check]
  await page.reload()
  await expect(rowOf(page, orderId)).not.toBeVisible()
})
```

Each layer maps to one code block — a mechanical translation, **no "I think this is enough" judgment**.

### HTTPRunner yaml translation

yaml can usually cover only Layer 1 / Layer 2 (the API layer), not Layer 3 / Layer 4 (DOM end state). So:

```yaml
- name: "TC-OD-001 — Layer 1+2 contract and response (Layer 3/4 guaranteed by Playwright)"
  request:
    url: /graphql
    method: POST
    json:
      query: 'mutation DeleteOrders($ids: [ID!]!) { deleteOrders(ids: $ids) { success } }'
      variables:
        ids: ["${seed_paid_unfulfilled_id}"]
  validate:
    - {check: status_code, comparator: equals, expect: 200}
    - {check: 'body.errors', comparator: not_exists}                                # Layer 2
    - {check: 'body.data.deleteOrders.success', comparator: equals, expect: true}   # Layer 2
```

> Note: when the BE does not implement the `deleteOrders` mutation (bug #6), this yaml step fails — **which
> is exactly the reverse self-check working**: a test that should be red is red, proving the gap.

## §4 Backstop lints (3 minimal red lines only)

Almost every "wrong test shape" is prevented by the §1 AC writing rule. The lint only backstops three
**pure code smells** — unrelated to case design, low-level mistakes made while writing code:

| Rule | Meaning | Example |
|---|---|---|
| **F1 vacuous constant** | `expect(<literal>).toBe(<same literal>)`, or `expect(<localConst>.length).toBe(N)` where the constant is defined in the same file | `expect(44).toBe(44)` / `expect(FIELDS.length).toBe(3)` |
| **F2 empty catch swallowing a network assertion** | `waitForRequest` / `waitForResponse` followed by an empty catch | `await responsePromise.catch(() => null)` |
| **F12 fewer than 2 expects** | a single test with fewer than 2 business expects | "one toBeVisible and done" — cannot verify both action and result |

**Deliberately only 3**: F1/F2/F12 are mistakes an author makes while writing code even with a correct AC, so
they need mechanical coverage. The "advanced" problems (mutation probes, affordance-only, sentinels) are
solved upstream by the §1 AC rule and need no duplicate lint.

## §5 Node reference matrix (condensed)

Only two nodes depend on this standard directly:

| Node | Sections referenced | Check performed |
|---|---|---|
| `qa-case-design` | §1 + §2 | the AC must be written in four layers and end with ≥ 2 failure preconditions; if not, refuse to merge and send it back |
| `qa-design-review` | §1 + §2 | review whether all four layers are present; a missing layer → REVISE |
| `qa.sh can-close` | §4 | runs the 3 lints, and the `assertion-strength-config.yaml` mode decides whether it blocks |

The downstream `qa-execution-design` / `qa-automation` / `qa-report` need **no** extra reference — they
translate the §1 AC mechanically, have no freedom, and need no separate constraint.

## §6 Execution modes

Controlled by [`assertion-strength-config.yaml`](assertion-strength-config.yaml):

```yaml
mode: warn-only   # default: report violations without blocking
# or strict      # any new error versus the baseline refuses the close gate
# or off         # skip entirely
```

The baseline lives in `assertion-strength-baseline.json` (a rolling file, always exactly one); refresh it
with `npx tsx scripts/lint-spec-assertions.ts --update-baseline`.

## §7 Exceptions

To waive a rule temporarily with a justified reason, add a comment at the top of the spec:

```typescript
/**
 * @lint-allow F1
 * Reason: the constant array is itself part of the API contract, so asserting length=44 means
 * "the contract length matches".
 * Issue: #XXXX
 */
```

`@lint-allow` requires an issue reference; review verifies it by hand.
