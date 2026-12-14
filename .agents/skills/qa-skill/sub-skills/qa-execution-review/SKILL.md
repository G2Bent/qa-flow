---
name: qa-execution-review
description: Use when execution design (api test cases, field matrix, automation mapping) needs review before entering automation phase.
---

# Execution design review

This skill owns the post-development review of QA execution design output. The working loop is:
**review → find problems → write change instructions → send back to qa-execution-design → review
again → until it passes.**

The review skill does not edit documents. Finding problems, writing instructions and verifying the
fixes is the whole job.

## When to use it

When the API test cases, field coverage matrix, automation mapping and execution checklist from
`qa-execution-design` have a first draft and need a quality review before `qa-automation` starts.

This skill does not edit documents, does not produce new test artifacts and does not run automation.

## Prerequisites

- `qa-execution-design` produced a first draft
- `qa-skill` has moved the workflow into the Execution Review gate
- `scripts/qa.sh enter <feature> case-review-execution` has been run

## Review focus

### 1. Is the execution ownership complete

- does every reviewed functional case have a final execution owner
- is any case left without an owner
- are dual-layer cases explicitly marked `Playwright + HTTPRunner`

### 2. Do page-level scenarios enter Playwright as they should

- do display, interaction, linkage and navigation scenarios enter `Playwright`
- if not, is there a stated reason

### 3. Are API test cases designed field by field

- are cases written beyond the API main flow only
- are key fields covered item by item
- are field origin, assertion type and expected rule stated

### 4. Is the field coverage matrix complete

- is every key field recorded
- is any key field left without a matching case
- is any field left without a file target and without a blocker note

### 4A. Layer 1/2 handoff check (wire-level in the field_matrix, not written back into the functional md)

The hard constraint of the execution-design stage: wire-level detail (operation name / `variables.*` /
`data.*` / status code / `body.errors`) lands in an **independent field_matrix** and is **never written
back into the Layer 1/2 of the functional md** (which stays the behavior-level end state of case design).
This review checks that it was not violated:

- does the field_matrix carry the wire-level detail (operation / field path / response value) and relate
  it to the functional case by `case_id`
- is the Layer 1/2 of the functional md **still behavior-level** — run the same lint used by
  case-review-design to confirm execution-design wrote nothing back:

```bash
npx tsx scripts/lint-case-design.ts --files <this feature's functional md>
```

If wire-level detail appears in the functional md (a C5 hit) → execution-design violated the rule →
`Revise` (move wire-level detail back to the field_matrix and restore the behavior-level md). Rule source:
[`../../references/core/assertion-strength.md` §1](../../references/core/assertion-strength.md) +
[`qa-execution-design` SKILL §6](../qa-execution-design/SKILL.md).

### 4B. Automation drift guard (spec/yaml fidelity lint)

When this review finishes, `qa.sh complete case-review-execution` **automatically runs**
`scripts/lint-spec-fidelity.ts` (warn-only output; it can also be run by hand with
`npx tsx scripts/lint-spec-fidelity.ts --files <spec/yaml>`). It turns two recurring traps — "green
does not mean covered" and "multiple copies of the truth drift apart" — into deterministic checks:

- **S1 hollow stub (error)**: the test's only assertion is `expect(body).toBeVisible()` or "Verify page rendered" — green, but no Layer 3 AC is asserted. A hit is **invalid coverage**: add a real assertion or label it explicitly (never count it as pass coverage).
- **S2 ambiguous-key navigation (warn)**: navigation via `a[href*="/note/"] ….first()` or "the first card + `.first()`". List order changes, so `.first()` may click an uncertain row → data mismatch. Use `a[href*="/note/${seed.id}"]` or the unique id from `seed(key)`.
- **S3 / Y1 hard-coded instance values (warn)**: the spec/yaml hard-codes catalog instance values (note id / title / counters ...) as literals instead of referencing `seed.<field>`. That is a **third copy** of the truth and will drift from catalog/live — reference the seed or generate from the field_matrix.
- **S4 inline-skip (warn)**: `test.skip(true, '…')` (FE_NI / data_insufficient) is legal but **never runs**; the report must count the skip plus its reason explicitly and may not bury it under "N passed".

**Single source of truth principle**: one piece of expected data lives in one place only (`catalog.json`
expected values plus the API contract); specs and yaml **reference**, never **copy**. An S3/Y1 hit tells
you where another copy was stored. Decisions: S1 → lean `Revise` (add a real assertion); S2 / S3 / Y1 / S4
→ record in the review gap list and require a fix or an explicit trace, never silently pass.

### 5. Is the HTTPRunner scope complete

- does every API test case appear in the HTTPRunner checklist
- is any API case "in the document but missing from the YAML plan"
- are blockers stated

### 6. Are the Playwright / HTTPRunner checklists executable

- are key assertions identified
- are modules or pages identified
- are `quick / full / release` profile tags identified
- can downstream `qa-automation` consume them directly
- for `Playwright` / `Playwright + HTTPRunner` cases, is the mapping resolved to `file + test_title`
- is the "one functional case, one independent Playwright test" rule met

### 7. Is the handling of existing automation assets explicit

- for cases owned by `Playwright` / `HTTPRunner` / `Playwright + HTTPRunner`
- is `Reuse` / `Update` / `Add` / `Blocked` stated
- is "a file with that name already exists" kept from being mistaken for "this case is covered"
- for Playwright cases, is the mapping more than a file name, with its own `test_title`

### 8. Is the manual-acceptance advice restrained

- is only the genuinely non-automatable part kept
- is the reason for keeping `Manual` explained
- are main-flow scenarios kept from being smuggled into `Manual` in bulk

### 9. Assertion-strength backstop (3 minimal lints only)

The substance of this review is already guaranteed upstream by `qa-design-review` (four-layer AC writing)
and `qa-automation` (mechanical AC translation); this section runs only 3 minimal lints to catch low-level
coding errors:

```bash
npx tsx scripts/lint-spec-assertions.ts
```

Only 3 rules (see [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §4):

- F1 vacuous constant assertion (`expect(<literal>).toBe(<same>)` / `expect(localConst.length).toBe(N)`)
- F2 empty catch swallowing `waitForRequest` / `waitForResponse`
- F12 fewer than 2 expects in a single test

Any new error versus the baseline → REVISE. Other advanced problems (mutation probes / affordance-only /
sentinels) are covered automatically by the upstream AC writing rules.

## Pass criteria

`qa-automation` may start only when all of these hold:

- every functional case of any priority has a final execution owner
- page-level scenarios enter Playwright by default, or have a reasonable exception
- every `Playwright` / `Playwright + HTTPRunner` case is resolved to its own `test_title`
- API test cases are designed field by field
- the field coverage matrix is complete
- every API test case is in the HTTPRunner checklist or a blocker
- every automation-owned case states `Reuse / Update / Add / Blocked`
- the automation mapping is complete
- the output is clear enough to hand straight to the downstream automation stage

## Output structure

1. review scope
2. verdict: `Pass` / `Revise` / `Blocked`
3. main problems
4. change instructions
5. whether qa-automation may start

## Three hard constraints (the script verifies each one)

Same rules as the design review, with the reviewed node swapped to `execution-design`:

| Constraint | Requirement | Error you will see |
| --- | --- | --- |
| different person | the document writes `- Reviewer: <id>`; `--reviewer` must match it and must not equal the `execution-design` author | `reviewer X equals the execution-design author X: a different person is required` |
| evidence pointer | every row of the `## Checklist` table carries `file:line`, a `TC-xxx`, or `cmd: <re-runnable command>` | `item N "X" has no verifiable evidence pointer` |
| zero-finding justification | when `## Findings` declares zero findings, at least 3 pieces of evidence must be given | `zero findings declared but only N pieces of evidence (≥3 required)` |

With findings, each carries a severity (`P0` / `P1` / `P2` / `Blocker`) plus an evidence pointer. The
most common real findings at this stage are "a field matrix row says covered but the script never
touches that field" and "a P0 case has only one expect" — both point straight at a row of
`04-execution-manifest.json` or a `TC-xxx`.

Self-check:

```bash
./scripts/qa.sh check-review <feature> case-review-execution \
  --artifact tests/qa/functional/<feature>/06-case-review-execution.md \
  --reviewer <reviewer id> --decision Pass
```

Template: `assets/case-review-template.md`.

## Completion criteria

- the review focus has been covered in full
- a clear review verdict has been produced
- executable change instructions have been produced (when problems exist)
- documents were not edited on behalf of qa-execution-design
- the review did not overstep into automation mapping, execution or release conclusions

Then run:

- `scripts/qa.sh complete <feature> case-review-execution --artifact <path> --reviewer <id> --decision <Pass|Revise|Blocked>`
- the script compares reviewer and author; `status` shows `by=<author> rev=<reviewer>` per node

Only `Pass` advances the workflow; `Revise` sends it back to qa-execution-design; `Blocked` stays on the node.
