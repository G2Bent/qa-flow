# The manifest specification

The manifest is the machine-readable contract for **case → automation file → field assertion**, produced by the
`execution-design` node. Its only purpose: turn "I tested everything" into "a machine can check which file each
case landed in and which assertion guards each field".

- template: `assets/manifest-template.json`
- a complete runnable example: `assets/manifest.example.json` (the `demo-checkout` example, which really passes validation)
- self-check: `./scripts/qa.sh lint-manifest <path>`

```bash
./scripts/qa.sh lint-manifest tests/qa/functional/<feature>/04-execution-manifest.json
# file not finished yet, only checking structure:
./scripts/qa.sh lint-manifest <path> --allow-missing-files
```

JSON rather than YAML is deliberate: JSON goes through the Python standard library, whereas a YAML manifest
would need PyYAML installed — one more trap for a newcomer.

## Fields

| Field | Required | Rule |
| --- | --- | --- |
| `default_profile` | yes | must be `full` |
| `profiles` | yes | must contain the `full` key; its value lists which files this execution includes |
| `functional_cases[]` | yes | at least one entry. Each needs `case_id` / `title` / `priority` / `execution_type` |
| `functional_cases[].execution_type` | yes | **substring match**: containing `playwright` / `httprunner` / `pytest` is recognized; `manual` means human execution |
| `functional_cases[].spec_file` | recommended | file name only. Searched under `tests/e2e/specs/<feature>/`, `specs/live/`, `specs/boundary/` |
| `api_cases[]` | yes (an empty array is fine) | the key must exist; the value may be empty |
| `api_cases[].must_automate` | optional | when `true`, a `field_matrix` row's `covered_by_api_case` must point at it |
| `field_matrix[]` | yes (non-empty) | one row per field to assert. Needs `endpoint` / `field_path` / `data_type` / `priority` / `status` |
| `field_matrix[].status` | yes | only `covered` / `manual` / `blocked` |
| `field_matrix[].status=covered` | — | also needs `covered_by_api_case` + `file` + `locator`, and **`field_path` must really appear inside `file`** |
| `field_matrix[].status=blocked` | — | must give `blocked_reason` |
| `automation_files[]` | recommended | every entry's `file` must exist |
| `scope.frontend` | optional | `true` → the manifest must contain at least one Playwright file |
| `scope.backend` | optional | `true` → the manifest must contain at least one HTTPRunner file |

## What validation blocks (ordered by how often it bites)

1. **a `field_matrix` `field_path` is not found in the file** — the most common. `field_path` is not a description, it is "the field path the assertion must point at". Partial matching is allowed across segments (`data.coupon` and `code` each appearing).
2. **a `must_automate` API case has no field pointing at it** — declared for automation, nobody did it.
3. **an HTTPRunner case never landed as a teststep** — every `httprunner` case needs a step whose `- name:` contains that `case_id` (or an entry in `automation_waivers` with `reason` plus `approved_by`).
4. **HTTPRunner assertion depth is short** — each teststep's `validate:` needs at least one `check: body.*`. Asserting only `status_code` counts as no assertion.
5. **a P0 data-interaction case has no network assertion** — a P0 case whose title contains filter/search/view/sort/delete/export/create/update/sync and whose `execution_type` contains `playwright` must have its spec contain `waitForRequest|waitForResponse|expectGraphQLRequest`.
6. **empty catch / short-circuited assertion** — an empty `catch {}` within 30 lines after `waitForResponse`; or `response.json()` used with no `expect(` at all; or a core assertion gated by `if (count >= N)` with no failing branch.
7. **`scope` declared but the file types disagree** — frontend declared without a Playwright file, or the reverse.

## How it relates to the case table

```
02-functional-cases.md   the 10-column case table (written by a person, the SoT)
        ↓ case_id / title / priority / execution_type
04-execution-manifest.json   (written by a person, read by machines)
        ↓ file + locator
coupon.spec.ts / demo-coupon.yml   (the assertion must hit field_path)
```

Cases present in the table but absent from the manifest are not an error by themselves, but G4/G6 at
`can-close` reconcile clause coverage and the field matrix — the omissions surface as "no case guards this"
or as field gaps.
