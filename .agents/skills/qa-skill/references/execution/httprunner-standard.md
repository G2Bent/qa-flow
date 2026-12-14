# HTTPRunner standard

When QA decides an interface, aggregation logic, report endpoint or data-correctness problem needs automation,
HTTPRunner is the default choice.

## Control priority

This file defines only how HTTPRunner is written and executed; it never overrides the `qa-skill` gates.

Always:

- output the `QA Gate` first
- complete the Preflight and review gates first
- design the API cases and get user review first
- never enter an actual execution without user confirmation
- never claim "ready to release" while blockers, failures or key gaps exist
- re-read the current repository's HTTPRunner standard and templates before every run; never reuse stale assumptions
- profile definitions live in `qa-skill/SKILL.md`

## Directory structure

When creating or restructuring, organize by business plus sub-module, and **keep the same granularity and
naming as the Playwright spec and the functional markdown**:

```text
tests/
  integration/
    <business_name>/
      <business_name>-<sub_module>.yaml
```

Example:

```text
tests/integration/my-feature/
  order-detail-overview.yaml
  order-detail-timeline.yaml
  note-detail-comment.yaml
  order-detail-returns.yaml
  order-list-order-sync.yaml
  order-list-core.yaml
  order-list-delete.yaml
  order-list-csv-export.yaml
  order-list-search.yaml
  order-list-views-tabs.yaml
  order-list-filter.yaml
```

### Same granularity, same naming

| Functional markdown | Playwright spec | HTTPRunner YAML |
| --- | --- | --- |
| `tests/qa/functional/<domain>/<area>/<NN>-<sub_module>.md` | `tests/e2e/specs/live/<area>-<sub_module>.spec.ts` | `tests/integration/<domain>/<area>-<sub_module>.yaml` |

Example: `note-detail/10-comment-card.md` ↔ `note-detail-comment.spec.ts` ↔ `note-detail-comment.yaml`.

### Anti-patterns (forbidden)

- ❌ one YAML spanning several sub-modules (e.g. `order-detail.yaml` holding 24 steps of OV / TL / SC / RT): failures locate badly, three-way alignment cannot line up, PR review gets noisy
- ❌ several YAMLs for one sub-module (e.g. `comment-1.yaml` / `comment-2.yaml`): artificial splitting breaks the case mapping
- ❌ a YAML name that disagrees with its Playwright spec (yaml=`comments.yaml` while the spec is `note-detail-comment.spec.ts`)

### Handling repeated `config.variables`

The `seed_*` declarations at the top of every YAML repeat (HTTPRunner has no import mechanism). **Accept that
repetition** in exchange for file-granularity alignment. Every seed key in a YAML must agree with
`tests/qa/test-data/seeds/catalog.json`; when the catalog changes an id, every YAML is updated with it (a grep
finds them all).

### Compatibility with historical layouts

When the repository already has a stable, accepted older HTTPRunner layout (predating this rule), new features
still follow this rule for new files; there is no obligation to reorder every old file — unless the user
explicitly asks for that refactor.

## Writing principles

- one testcase covers one main scenario
- one user journey maps to one YAML file
- contract, business-rule, boundary and defect-regression stay separately organized
- the default structure is a chain: `Setup -> Action -> Assert -> Cleanup`
- `config` and `teststeps` are the only executable skeleton
- file-level and step-level long explanations live in YAML comments
- `extract` and response assertions both use JMESPath
- array indexes always use `[0]`, never `.0`
- never assert only that "the field exists"; assert the key rule of this requirement
- when the case creates, syncs, filters or deletes objects, those stages belong in the same YAML
- cleanup after the test is mandatory by default; when it cannot be automated, the QA Gate must flag the risk
- prefer HTTPRunner built-ins and validators over inventing a custom plugin

## YAML comment block rules

Every YAML file starts with a file-level comment block:

- `Summary`
- `Description`
- `User Flow`
- `Data Lifecycle`

Every test step is preceded by a step-level comment block:

- `Step Summary`
- `Step Description`

The comments must be precise enough that a reviewer understands the business intent without reading the request body first.

## Generation rules

For a new flow file, start from `../../assets/httprunner-template.yml`.

When modifying an existing case:

- inspect the current YAML first
- confirm the repository's current standard still allows reusing the existing layout
- keep the business boundaries, file names and route coverage unless the user asks for a wider refactor
- when the YAML is executable and only lacks explanatory comments, add the comments first and change no logic
- when the YAML is executable but its flow scope is wrong, prefer the smallest change that matches the business flow

## References

When writing YAML, prefer:

- `../../api_references/httprunner-baseline.md`
- `../../api_references/builtin-functions.md`
- `../../api_references/builtin-validators.md`
- `../../api_references/jmespath-syntax.md`

## Execution order

1. output the API automation design for user review
2. by default write seeding, actions, full validation and cleanup into one flow file
3. after user confirmation, assemble the testcase and templates
4. after explicit user confirmation, run `hrp pytest`
5. when an API change affects user-visible results, follow with the E2E / page verification

## Known differences in the Go build of hrp

This kit is written for the Go HTTPRunner (`hrp` binary), whose behavior differs from the Python edition as
follows (with your own fork, defer to the actual build):

### 1. JMESPath `|length` is unavailable

The Go hrp does not support the JMESPath pipe `body.data.orders|length`; it returns `null`.

Use the built-in length validators:

```yaml
# WRONG — returns null, the assertion fails
- gt: ["body.data.orders.orders|length", 0]

# CORRECT
- length_greater_than: ["body.data.orders.orders", 0]
- length_equals: ["body.data.orders.orders", 5]
```

### 2. `type_match` returns `int64` for JSON numbers

Go deserializes a JSON number as `int64`, not `int`, so `type_match` against `"int"` fails.

Do not use `type_match` on integer fields; use a value-range assertion instead:

```yaml
# WRONG — int64 ≠ int, the assertion fails
- type_match: ["body.data.count", "int"]

# CORRECT
- greater_or_equals: ["body.data.count", 0]
```

### 3. GraphQL `variables` keys are subject to hrp variable substitution

hrp scans every `$key`-shaped string in the YAML and tries to substitute a variable. The key names inside a
GraphQL `variables` object (`page`, `limit`) are mistaken for hrp variable references, producing
`variable not found`.

Inline the GraphQL values into the query string instead of using a `variables` object:

```yaml
# WRONG — hrp tries to resolve $page and $limit as hrp variables
json:
  query: |
    query ($page: Int, $limit: Int) {
      orders(page: $page, limit: $limit) { total }
    }
  variables:
    page: 1
    limit: 20

# CORRECT — values inlined into the query
json:
  query: |
    {
      orders(page: 1, limit: 20) { total }
    }
```

For dynamic values, inline them with `${ENV(var)}`:

```yaml
json:
  query: |
    {
      orderDetail(id: "${ENV(order_id)}", organizationId: "${ENV(organization_id)}") { id }
    }
```

## How to run

Run only after the execution gate opens. With the Go `hrp` binary, **the entry point is always `hrp pytest`**:

- one file: `hrp pytest path/to/testcase.yaml`
- all tests in a directory: `hrp pytest path/to/directory`
- several files: `cd <dir> && hrp pytest a.yaml b.yaml`

> Older docs used `hrp run`, which has been replaced everywhere. Under the current fork `hrp run` parses
> validators differently, letting catalog-driven `equals` assertions pass or fail unexpectedly; it is **no
> longer used**.

## Output

Use:

- `../../assets/httprunner-template.yml`
