# Seed and catalog data management

This file is the single authority on test data: where it comes from, what schema it has, how cases consume
it, and how drift is detected.

> **Scope boundary**: this file owns the **data layer** — where data comes from, how to fetch it, how to
> reference truth when asserting.
> Assertion-strength rules (R0–R4 network-contract assertions, the weak-assertion list, concurrency
> templates) live in [`core/automation-common-standards.md`](core/automation-common-standards.md) and are
> not repeated here.
> Their relationship: this file decides **which value to assert**, automation-common-standards decides
> **how an assertion must be written to count as strong**.

## 0. The case design is the source of truth for assertions (highest-priority principle)

**Assertions always come from the case design, never from whatever the implementation happens to return today.**

1. **case design = catalog field value = test assertion**. Agreement across the three is the default expectation.
2. **implementation divergence = test failure = a real defect**. Failing is what the test is for.
3. Do not assert X because "the API returns X". If the design says "Pending approval" and the API returns raw `submitted`, the test asserts "Pending approval" and fails — the failure means "the implementation does not meet the design".
4. Do not assert Y because "the frontend renders Y". If the design says `$1,234.56` and the frontend drops the thousands separator, the test asserts `$1,234.56` and fails.

### Anti-patterns

- ❌ seeing the API return `"refunded"` and writing `equals: "refunded"` — implementation-driven assertion
- ❌ seeing the frontend render the raw enum `"submitted"` and changing the spec to `getByText("submitted")` — abandoning the case design
- ❌ "the frontend is not ready, assert what it shows today and fix it later" — a sentinel-style RED is the correct output
- ❌ copying the current value into the catalog because the catalog lacks the field — the catalog is derived from the PRD and the design

### Correct practice

- ✓ derive catalog fields from the PRD, the design references or the case description ("show Pending approval" → `displayReturnStatus: "Pending approval"`)
- ✓ probing the real environment only **verifies** that the catalog is still reproducible (drift detection); it never decides a field value
- ✓ a failing case marks a divergence between implementation and design; record it in the risk section of `result.md`
- ✓ when the design is open, mark the catalog field `data_insufficient` / `pending_design`; never park an implementation value there as a placeholder

### How the two assertion layers divide the work

| Layer | What it asserts | Source |
|---|---|---|
| API cases (HTTPRunner / pytest) | contract-verifiable fields (raw enums, ids, numbers, array shape) | catalog truth |
| Playwright | user-visible display fields (label copy, formatted strings, counts) | catalog truth |

Both layers assert against the catalog and neither is led by the implementation. A case that only cares
about frontend display exists only in Playwright; do not force a raw-enum assertion for it.

## 1. Three seeding strategies (by priority)

| Priority | Strategy | When to use it | Where it lands |
|---|---|---|---|
| 1 | **API seeding** | the system supports creating or resetting test data, and precise boundaries are needed (empty list, over-long title, 4 tags) | `E2E_SEED_CMD` in `qa.env` (e.g. `npm run seed:qa`), executed once after login by `global-setup.ts` |
| 2 | **seed discovery** | data volume is large or seeding is costly, so existing data must be found in the real environment | declared in `tests/e2e/seeds/requirements.ts` → `npx tsx seeds/discover.ts` → writes `seeds/current.json` (gitignored) |
| 3 | **static catalog** | the environment is unreachable or unscannable, yet cases must still run | `tests/qa/test-data/seeds/catalog.json` (committed) |

The three compose: the catalog gives baseline values, discovery gives real values, API seeding controls
boundaries. **The loader resolves catalog before `current.json`**, so the catalog holds reproducible baselines,
never values grabbed from a live system.

Seeding is **not a separate node**: it is declared at execution design (the field_matrix labels each case's
data origin), implemented at automation (scripts, fixtures, the reset entry point) and verified at execution
(real run plus baseline diff).

## 2. Directory layout

```
tests/qa/test-data/seeds/
└── catalog.json              # committed fallback truth (source of truth)

tests/e2e/seeds/
├── requirements.ts           # declares "what data I need" (the file you edit)
├── discover.ts               # the generic discovery engine, writes current.json
├── loader.ts                 # seed(key) / hasSeed(key) / semantic(key)
└── current.json              # runtime product, gitignored
```

Once a business domain grows, split into `seeds/<domain>.json`; this document uses the single `catalog.json` as the example.

## 3. Schema conventions

### 3.1 Required shape

```json
{
  "seeds": [
    {
      "seedKey": "sample-active",
      "notes": "a published note that can be liked",
      "status": "active",
      "envs": { "staging": { "likeCount": 88 } }
    }
  ]
}
```

- `seedKey`: the stable identifier. **Cases write only this**; instance values (`n001`) appear only in the catalog and in code
- `notes`: human-readable meaning, so a reader sees at once which scenario the seed represents
- `envs.<env>`: only the fields that differ from the baseline; the loader deep-merges
- one `seedKey` must denote the same business state in the catalog and in `current.json`, otherwise it counts as drift

### 3.2 Expected-value fields

Every display field an assertion needs (counts, formatted text, time) must be stated in the catalog, e.g.
`likeCount: 88`, `displayTime: "3 days ago"`. A script may not compute "what it should be" by itself.

### 3.3 Missing or null fields

Fields a real API genuinely allows to be null (e.g. `viewerLike` when signed out) need their own boundary
case; "the value is unavailable" is no reason to skip writing the case.

## 4. Typed loader

### 4.1 Current implementation

`tests/e2e/seeds/loader.ts`:

```ts
import { seed, hasSeed, semantic } from './loader'

const note = seed('sample-active')        // catalog first, current.json as fallback, throws when neither has it
if (hasSeed('sample-tagged-4')) { ... }    // guard conditional cases first; do not call seed() blindly
const label = semantic('sample-active')    // { seedKey, notes }
```

### 4.2 Integration constraints

- a spec takes values only through `seed(key)`; it may **not** read `catalog.json` itself with `readFileSync`
- the key must be declared in the catalog or in requirements first; a reference to an unknown key must fail `lint-manifest`
- when a condition is not met use `test.skip()`, **not** `test.fail()`

## 5. Playwright integration rules

- `specs/live/`: assert against catalog truth; `page.route()` fabricating data is **forbidden**
- `specs/boundary/`: `page.route()` is allowed, only for 401 / null / empty cases a real API cannot trigger
- assertion values come straight from the fields of `seed(key)`, never from a live API call made just before asserting
- hard-coding note ids, titles or counts is forbidden

```ts
test('TC-RN-006 feed sorted by popularity', async ({ page }) => {
  const s0 = seed('sample-hottest')
  await page.goto('/feed?sort=hottest')
  await expect(page.getByTestId(`note-card-${s0.noteId}`)).toBeVisible()
  await expect(page.getByTestId(`note-like-${s0.noteId}`)).toHaveText(String(s0.likeCount))
})
```

## 6. API case integration rules

- each step issues a **minimal query** (only the fields the assertion needs)
- expected values use a per-case `equals` pointing at a catalog field, not `length_greater_than: 0`
- the step name must contain the case id (`TC-RN-006`), so manifest validation and three-way alignment stay machine-traceable

### 6.1 Anti-patterns

- `length_greater_than: 0` as the only assertion: equivalent to asserting nothing
- one big query pulling every field and asserting only `status_code=200`: using API cases as smoke tests
- `equals` expected values that disagree with the catalog: either fix the catalog (the implementation is right) or fix the implementation (the catalog is right); "it passes anyway, so change the expectation" is not allowed

## 7. Who owns drift detection

| Stage | Who | What |
|---|---|---|
| `case-design` | the case author | write only `seedKey`; when the key is missing from the catalog, add it first and then continue |
| `execution-design` | QA | the field_matrix labels each case's data origin: `catalog` / `setup-api` / `mock:boundary` |
| `automation` | QA | land the loader calls, `requirements.ts` and `E2E_SEED_CMD`; make sure every referenced key resolves |
| `execution` | QA | real run; compare `current.json` with the catalog; record drift in `result.md` |

| Drift | Handling |
|---|---|
| the real environment returns something other than the catalog field | P0: either fix the catalog (the environment is right) or fix the implementation (the catalog is right). No hand-waving |
| the real environment has no matching data | the loader falls back to the catalog value; the report notes "this round used the catalog value" |
| neither has it | mark `data_insufficient` or `environment_blocked` and write it into the report's risk section |

## 8. Who may change the catalog

- **adding a seedKey** (a new product scenario): QA and the product owner of that feature agree together
- **adding an expected-value field**: the QA writing that spec adds it, with the spec diff in the PR
- **renaming a seedKey or changing its meaning**: requires review, since it forces the functional cases, Playwright and API cases to change together

## 9. Relationship with other documents

| Document | Responsibility |
|---|---|
| this file | the data layer: where data comes from, its schema, how to fetch it, how to assert |
| `core/automation-common-standards.md` | assertion strength: R0–R4 network-contract assertions, the weak-assertion list |
| `execution/playwright-rules.md` | Playwright engineering rules: selectors, naming, file granularity, `test.skip` scope |
| `execution/httprunner-standard.md` | HTTPRunner engineering rules: YAML structure, how to run |
| `design/functional-cases.md` | the 10-column table rules for functional cases |
| `docs/INTEGRATION.md` | how to wire the three seeding strategies and the `qa.env` variables |

When they conflict: this file wins on data sources and reference rules; `automation-common-standards.md`
wins on assertion strength.
