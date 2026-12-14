# Functional cases: <feature>

> The table is a **machine-read contract**, not a document for humans. Three hard rules:
> 1. It must be the standard 10-column table, in this exact order;
> 2. `Scenario` accepts only `happy path / negative path / boundary / business error`;
> 3. Clause ids (AC-n) and behavior-model obligation ids (OBL-xxx) both go in the `Clause / obligation` column.
>
> A row with a missing column or a wrong order is dropped entirely: coverage looks low and **nothing
> reports an error**.

- Requirement source: <product/prds/product/<feature>.md>
- Clause registry: <tests/qa/functional/<feature>/00-requirement-clauses.md>
- Behavior model: <tests/qa/functional/<feature>/00-behavior-model.yaml>
- Table format: standard 10 columns

## Functional test cases

### 1. <group name, e.g. discount and expiry>

| Case ID | Clause / obligation | Scenario | Module | Title | Priority | Preconditions | Steps | Expected result | Execution owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-<F>-001 | AC-01; OBL-<control>-state-<a> | happy path | <module / submodule> | <one-line title> | P0 | <data, switches, account state> | <1. ... 2. ...> | <what a test can observe: copy, field value, end state> | Playwright |

## Risks and uncovered areas

- <what this round does not cover and why (out of scope / dependency not ready / definition unsettled)>
- <cases known to be flaky or environment-dependent, with the reason>

---

## Writing notes (delete once used)

- **Priority**: P0 = main flow plus money/state hard constraints; P1 = main branches; P2 = boundaries and copy.
- **Expected result** must be assertable: write "shows '20.00 off' and the order total is 80.00", not "displays correctly".
- **One case may carry several obligations**, but do not stuff unrelated obligations into one case to inflate coverage.
- **Obligations must be written as explicit OBL ids**: keyword matching breaks as soon as the copy changes and only exists as a fallback for legacy requirements.
- Do not add an `automated?` column (legacy format; case-design warns when it appears).
