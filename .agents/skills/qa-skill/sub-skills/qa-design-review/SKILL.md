---
name: qa-design-review
description: Use when functional test case design needs review before entering development. Reviews qa-case-design output against the same case-design-stage inputs (PRD / design / catalog / existing baseline) — never reads implementation code (apps/frontend, apps/backend, spec, yaml).
---

# Functional case design review

This skill owns the pre-development review of QA design output. The working loop is:
**review → find problems → write change instructions → send back to qa-case-design → review again →
until it passes.**

The review skill does not edit documents. Finding problems, writing instructions and verifying the
fixes is the whole job.

## Reviewer input contract (identical to qa-case-design)

`qa-design-review` shares the input constraints of `qa-case-design` (see
[`../../references/design/functional-cases.md` §4.5](../../references/design/functional-cases.md)):

**Legal inputs** (what the reviewer may read):

1. the functional case documents produced by `qa-case-design` (the review subject)
2. the PRD (to check the cases against the PRD AC)
3. design references / design doc (to check the assertions against the design)
4. the historical knowledge base (`catalog-management.md` / ADR / risk register)
5. catalog seed data (`tests/qa/test-data/seeds/catalog.json`)
6. the existing functional baseline (to check the Keep / Update / Add classification)

**Forbidden inputs** (unreadable to the reviewer, same rule as qa-case-design):

- ❌ source code under `apps/frontend/` / `apps/backend/` / `apps/contracts/`
- ❌ the actual content of Playwright specs or HTTPRunner yaml
- ❌ the actual RED / GREEN state produced by running specs
- ❌ conclusions from agent code exploration such as "the BE does not implement X" / "the FE does not render Y"

**If the reviewer cites code facts in the review report** (e.g. "the code confirms X is implemented",
"exploring apps/X shows Y", "the spec actually skips"), the verdict must **self-demote to `Revise`** —
re-evaluate strictly from the legal inputs above.

## When to use it

When the functional cases, risks and uncovered areas from `qa-case-design` have a first draft and the
stage needs a quality review before development starts.

This skill does not edit documents, does not produce new test artifacts and does not run automation.

## Prerequisites

- `qa-case-design` produced a first draft
- `qa-skill` has moved the workflow into the Design Review gate
- `scripts/qa.sh enter <feature> case-review-design` has been run

## Checklist

### 1. Format compliance

- the case table uses the standard 10 columns (`references/design/functional-cases.md` §11)
- every case id is unique and follows `TC-{MODULE}-{NNN}`
- the scenario type uses only the four legal values
- the suggested execution owner uses only the legal values

### 2. Coverage completeness

- the functional cases are complete
- the risks and uncovered areas are complete
- happy path / negative path / boundary / business error are all covered
- every acceptance criterion is decomposed into cases
- **control-inventory driven** ([`functional-cases.md`](../../references/design/functional-cases.md) §8.0.1): does the §8.x expansion cover the **complete control inventory** of every page, form and dialog in scope, not only the controls a main flow reaches — check especially **form sub-blocks that never entered a main flow** (standalone config areas, collapsed panels, sub-forms revealed only after a second-level toggle, conditional sub-options)

### 2A. Mandatory §8.x control-type checklist (hard gate)

When the functional document under review involves §8.x control types (inputs, lists, tabs, buttons,
selectors, high-risk operations, exports, filters, search, field-driven display), check item by item
against [`references/design/functional-cases.md` §8.0 and §8.1–§8.10](../../references/design/functional-cases.md):

| Class | Mandatory check | Typical gap |
|---|---|---|
| §8.1 inputs | ≥ 1 case per coverage item; supported / unsupported character classes split out (CJK / unicode / emoji / special) | one special character tested, claimed as coverage |
| §8.2 lists / tables | ≥ 1 case per coverage item | pagination tested once, claimed as "list behavior complete" |
| §8.3 tabs / views | "**the result set after clicking a tab**" needs **N cases** (N = clickable tabs); unsupported tabs get their own case | **4 active tabs, 1 case for Unfulfilled, 3 tabs uncovered** |
| §8.4 buttons / CTA | hover / active / loading / success / error states as 5 separate cases | "the button is clickable" written once |
| §8.5 selectors / checkboxes | checkbox five-state, radio three-state, date picker four-state, save / apply / cancel / reset as 4 separate actions | "checking behaves normally" in one line |
| §8.6 high risk | one case per interception condition | one interception, claimed as "business interception covered" |
| §8.7 exports | one case per export mode | one CSV tested, claimed as "all modes covered" |
| §8.8 filters | "**the options of each group**" expanded per option, N cases; typical multi-condition combinations, M cases | one enum tested, claimed as "the filter group covered" |
| §8.9 search | N cases per searchable field; each supported character class separate | order number tested once, claimed as "search dimensions covered" |
| §8.10 field-driven display | empty / null / missing field each separate (different semantics) | three states merged into "fallback copy is shown" |

**Verdict rules**:

- a gap in any §8.x class (a coverage item without a case, or an enum value not expanded) → verdict must be `Revise`
- "logically isomorphic" is not an accepted reason to merge cases
- when a coverage item genuinely does not apply for a technical or business reason (e.g. a `Coming soon` placeholder tab cannot be clicked), verify that `## Risks and gaps` in the functional markdown states it explicitly; not stated → `Revise`

**Derived principle**: [`../../references/catalog-management.md` §0](../../references/catalog-management.md)
"the case design is the source of truth for assertions" — every enum value is part of that truth.
Omitting one substitutes an implementation's "logical isomorphism" assumption for design.

> **§8.8 value-selection note** (cross-reference [`../../references/core/automation-common-standards.md` §3.2.4a](../../references/core/automation-common-standards.md)):
> each enum value still gets one case; but when a case uses a **majority value** (live share >20%, e.g.
> `paid`) for a "only this status is returned" assertion, the Layer 2 behavior assertion must say
> "**every row** satisfies it" rather than "the first row / first N rows satisfy it", otherwise majority
> data produces a false positive. design-review only flags this; pinning rows and picking minority
> values belong to execution / automation.

### 2B. Boundary between case design and implementation (two-way isolation hard gate)

Case design is **decoupled both ways** from the implementation layer — review in two layers:

- **Input side** (§2B.1): the reviewer must not judge from code facts either, and must check whether the author did
- **Output side** (§2B.2): grep the case rows against the blacklist

Full rules: [`../../references/design/functional-cases.md` §4.4 and §4.5](../../references/design/functional-cases.md).

#### 2B.1 Input-source review (did the author cite code facts)

The reviewer's own boundary is defined under `## Reviewer input contract` above; this section checks
whether the **case author** used code facts as the basis for classification or assertions.

**Review items**:

- did the author write things like `the code confirms X is implemented`, `exploring apps/X`,
  `the spec actually skips`, `the BE schema has no X field` in the review report or case documents
- did the author use "code facts" as the basis for Keep / Update / Add
- did the author let a code-layer gap feed back into a case assertion (e.g. "the BE does not expose X → change the case to Coming soon")

**Verdict**: any hit → `Revise`, and re-classify / re-assert strictly from PRD / design / catalog / historical cases.

#### 2B.2 Output-side grep blacklist (case-row content pollution)

**Core principle**: a case is the basis for testing, not a message board for implementation state. A
case row may carry only PRD truth / catalog data state / test-technique conventions / design-input state —
**no** implementation-layer information.

**Whole-document scan (any hit anywhere in the functional document → `Revise`)**:

| Blacklist word / pattern | Nature |
|---|---|
| `bug_sentinel` | execution-layer prediction |
| `RED today` / `GREEN today` / `expected to fail` / `expected to pass` | same |
| `BE not implemented` / `BE silently dropping` / `BE to be completed` / `BE missing field` | BE implementation judgment |
| `backend_not_implemented` | same |
| `FE not rendered` / `FE not implemented` / `FE_NI` | FE implementation judgment |
| `frontend_not_implemented` | same |
| `pending-qa-skip` | execution-layer skip label |
| `Coming soon → bug_sentinel` and similar compounds | implementation pollution |
| `owner decided` / `PR #N removed` / `repo#N silently drops` | decision-process metadata |
| `if the BE is not ready during testing` / `once the FE lands` / `the case turns GREEN once the BE adds the field` | time-relative conditions / execution predictions |

**Exceptions (legally allowed)**:

| Word | Source | Why legal |
|---|---|---|
| `Coming soon` without a `→ bug_sentinel` compound | the PRD states the field is `Coming soon` this round | ✅ PRD truth |
| `data_insufficient` | catalog data-layer judgment | ✅ unrelated to implementation |
| `design missing` | design-input state | ✅ a hint for assertion refinement |

**How to judge whether `Coming soon` is legal**: search the PRD for that field's "state this round" column —

- the PRD says `Coming soon` → the case may cite it
- the PRD does not → the case may not say `Coming soon` (it would be the reviewer's own implementation-layer judgment)

**Scan scope (the whole functional document)**:

Per `functional-cases.md` §4.4, the **entire** functional document (case table rows plus
`## Risks and gaps` / `## Out of scope` / `## Maintenance note` / `## Open points for user review` /
the top banner and every other section) may carry no execution-state label. Execution state belongs to
artifacts outside the case-design stage: the step-01 manifest, the step-04 result, the step-06 report.

So the §2B.2 grep scans **the whole functional markdown file** (no longer limited to case table rows).

**grep command**:

```bash
grep -nE "bug_sentinel|RED today|GREEN today|expected to fail|expected to pass|BE not implemented|BE silently dropping|BE to be completed|BE missing field|FE not rendered|FE not implemented|FE_NI|frontend_not_implemented|backend_not_implemented|pending-qa-skip|Coming soon → bug_sentinel|owner decided|PR #[0-9]+ removed|repo#[0-9]+ silently drops|if the BE is not ready during testing|once the FE lands|the case turns GREEN" path/to/<feature>.md
```

**Verdict**:

- any hit anywhere in the functional document → `Revise`
- execution-state labels must move to the step-01 manifest (`qa-execution-design` skill), the step-04 result or the step-06 report
- a risk item that describes an implementation gap must be rewritten from the design-stage viewpoint
  (e.g. "the PRD states the field is Coming soon this round" / "catalog seeds are insufficient =
  data_insufficient" / "PRD §A vs §B is internally ambiguous, awaiting PM clarification") and must not
  cite execution-layer labels such as `bug_sentinel` / `backend_not_implemented`

**Derived principle**: this pairs with the §2A control gate —

- §2A: every PRD enum value must have a case (no "logical isomorphism" merging)
- §2B: every case's content must be clean (no implementation pollution)

Together: **case design is a pure artifact of PRD truth plus catalog data**.

#### 2B.3 Wire-level contract leakage grep (case rows only)

Parallel to §2B.2 (execution-state pollution, **whole document**) but with a **different scope**: case
rows (`^| TC-`) may carry no wire-level contract identifiers — operation names, GraphQL field paths,
`variables.*`, `data.*`, invented URL filter parameters. Those belong to the field matrix of
`qa-execution-design`; writing them into a case row makes the case break whenever the contract renames
(granularity separation, see §5 and `assertion-strength.md` §1).

**Scan scope**: **case table rows only** (`^| TC-`). Prose sections such as `## Risks and gaps`,
`## Maintenance note` and `## Review notes` may legally explain a field mapping (e.g. "the timestamp
maps to `filter.sortByLikes`") and are out of scope here.

```bash
grep -nE "^\| TC-" path/to/<feature>.md | \
  grep -oE "GetOrdersList|GetOrderFacets|searchOrders|deleteOrders|exportOrdersCsv|saveOrderSyncRule|variables\.[a-zA-Z]|data\.orders|filter\.[a-z][a-zA-Z]+"
```

**Verdict**: any hit in a case row → `Revise`, downgrade to behavior level (e.g. `filter.storeSlugs` →
"the selected Store filter"; `?filter.financialStatus=paid` → the real URL parameter or a behavior-level phrasing).

### 3. Baseline handling

- related historical files under `tests/qa/functional/` were checked
- whether existing coverage needs Keep / Update / Add is stated
- no unexplained parallel documents

### 4. Suggested execution owner

- every case has a suggested owner
- the owner is reasonable (page-level → Playwright, data-level → HTTPRunner)
- any `Manual` owner has a stated reason

### 5. Assertion quality (four-layer AC check)

See [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1.

- the expected result carries no vague wording ("displays normally", "matches the PRD")
- the steps are complete and executable
- **every AC is written in all four layers**:
  - **Layer 1 API contract (behavior level)**: which kind of query / mutation is triggered + with what conditions + call count + success or not (**no** operation name, field path or pagination value; display-only cases write "none (display only)")
  - **Layer 2 API response (behavior level)**: the query succeeds without a business error + whether the result meets the business condition (e.g. "every row satisfies Payment=Paid") (**no** status code or body field path)
  - **Layer 3 DOM end state**: a locatable element appearing / disappearing / text / state badge
  - **Layer 4 persistence check** (mandatory for write cases): state survives a refresh or re-entry
- **the case must end with ≥ 2 failure preconditions**: which implementation error makes which layer fail
- reverse self-check: after writing the AC, ask "if the implementation becomes a noop or a fake success, would this AC still pass?" — if yes → REVISE

Any missing layer, or fewer than 2 failure preconditions → REVISE.

### 6. Seed markers

- do cases that cite concrete data write **only the `seedKey`** (e.g. `seed \`sample-active\``) and **never a literal instance value** (note id, title, email, displayXxx); the legacy `<!-- seed:key -->` comment marker is deprecated and its presence must be flagged for migration to seedKey-only
- does the `seedKey` exist in `tests/e2e/seeds/requirements.ts` and in the catalog
- **machine check (C8, must run)**: `npx tsx scripts/lint-case-design.ts --files <md>`, whose **C8** rule scans case rows for catalog-known instance values (noteId / title / email / likeCount). The lint only covers wire-level (C5) plus format, so **literal instance values are caught only by C8** — any C8 hit → `Revise`, rewrite as a seedKey reference (e.g. "type `n001`" → "open the note for seed `sample-active`")
- cases asserting "no match / empty state / empty result": describe **only the PRD's no-result scenario plus normal steps** (e.g. "stacking filters narrows the result to nothing"). **Forbidden**: ① a concrete data-fact conclusion (e.g. "this catalog combination yields nothing" — it may be wrong and it is reverse-engineering code or data) ② code tricks (far-future date, non-existent keyword). "Which deterministic input produces the empty result" is the test-data choice of `qa-execution-design` and does not enter a case. A hit on ① or ② → `Revise`

### 7. Stage overreach

- no API cases
- no automation mapping
- no Playwright / HTTPRunner execution checklist

## Pass criteria (two-layer verification)

`qa-design-review` passes only when **both** layers are fully green; any layer failing → `Revise`.

> **Key fix**: previously the review released on the automated layer alone (grep / awk), which let
> missing §2 main flows and untraced hidden PRD bullets through — from now on the human comparison
> layer is mandatory.

### Layer 1: automated gate (machine-verifiable)

- **format compliant**: 10 standard columns, correct names and order ([`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §11)
- **ids unique**: `TC-{MODULE}-{NNN}` zero-padded to three digits, no duplicates in the document
- **scenario type legal**: only `happy path` / `negative path` / `boundary` / `business error`
- **owner legal**: only `Playwright` / `HTTPRunner` / `Pytest` / `Playwright + HTTPRunner` / `Playwright + Pytest` / `Manual`
- **Layer 3 / Layer 4 present**: every case carries the Layer 3 tag (DOM end state); write cases also carry the Layer 4 tag (persistence)
- **Layer 1 / Layer 2 behavior-level legal**: every case carries Layer 1 / Layer 2 tags whose content is **behavior level** (which query, with what conditions, success or not, what the result satisfies; read-only cases write `none (display only)`). **Two extremes are forbidden**: ① the layer is missing entirely ② it contains wire-level content (operation name / `variables.*` / `data.*` / field path / `filter.<field>`) — those belong to the execution-design field matrix
- **failure preconditions ≥ 2 (DOM layer)**: every case carries a failure-precondition block whose assertions land on Layer 3 / Layer 4 (case-design need not describe mid-chain API step errors — that is the execution-design stage)
- **§2A control-type gate green**: with §8.x involved, every coverage item has a case, enum values are expanded by count, no "logical isomorphism" merging
- **§2B case purity green**: 0 blacklist hits (`bug_sentinel` / `BE not implemented` / `FE_NI` / `owner decided` / `once the BE lands` and similar)
- **§2B.3 wire-level leakage green**: 0 hits for operation names / `filter.<field>` / `variables.*` / `data.*` in case rows (`^| TC-`)
- **C8 literal instances green**: 0 hits from the `lint-case-design.ts` C8 rule (no catalog-known instance value in case rows — noteId / title / email / likeCount; the mechanical form of §6)

Any failure → `Revise`.

### Layer 2: human comparison (must be done by hand; grep cannot see it)

- **meta documents exist**: `tests/qa/functional/<domain>/00-main-flows.md` and `00-prd-coverage.md` both exist and are non-empty
- **00-main-flows.md complete**: it covers every user-visible sub-feature of the PRD and every flow lists its E2E case id
- **00-prd-coverage.md has no gap**: every PRD bullet is `covered`, `partial` (with a plan for the missing cases) or `out-of-scope` (with an explicit note); no unregistered `gap` entry
- **field tables and config schemas traced row by row** ([`../../references/process/case-design-workflow.md`](../../references/process/case-design-workflow.md) Step 4): every field table / attribute list / config schema in the PRD appears **row by row (field by field)** in 00-prd-coverage.md rather than collapsed into a single `field list → covered` line; a whole table masked by one line → `Revise`
- **`partial` as a shield**: when a `partial` covers a **currently testable sub-feature with no blocker** (assertable already, merely downgraded), it must give the **supplementary case id** or a **stated non-priority reason** (design not final / catalog data_insufficient / dependency not implemented); "assigned to P2 / P3" alone is an invalid partial → `Revise` (priority decides execution order, not whether a case exists)
- **Step 1 → Step 2 one to one**: every main flow in 00-main-flows.md has a matching E2E case under `### 1. End-to-end main flows`, titled with the `E2E main flow:` prefix
- **four H3 sections present**: every `01-<module>.md` carries `### 1. End-to-end main flows` / `### 2. Structural presence` / `### 3. PRD delta business rules` / `### 4. §8.x control completeness patches` (an empty section still keeps its H3 header plus a one-line reason)
- **E2E case meets the case-design-stage strengthening rules**: Section 1 cases satisfy the case-design-stage part of [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1 (Layer 3 DOM sequence includes the start state, the key intermediate DOM transitions and the end state; Layer 4 mandatory; ≥ 3 failure preconditions covering the intermediate DOM steps). **The Layer 1 / Layer 2 whole-chain operations belong to `qa-execution-design`** and are out of scope here
- **§2 coverage complete**: main flows / key branches / important boundaries / business errors all covered ([`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §5)
- **every acceptance criterion decomposed**: every AC bullet in the PRD has a case id in 00-prd-coverage.md

Any failure → `Revise`, **even when the whole automated layer is green**.

## Output structure

1. review scope
2. verdict: `Pass` / `Revise` / `Blocked`
3. main problems
4. change instructions
5. whether development may start

## Three hard constraints (the script verifies each one)

These are not style advice: both `complete` and `check-review` refuse. The reason is simple — a verdict
from the same author who produced the work is bound to agree with it, and "pass" in free text is not evidence.

| Constraint | Requirement | Error you will see |
| --- | --- | --- |
| different person | the document writes `- Reviewer: <id>`; `--reviewer` must match it and must not equal the `case-design` author | `reviewer X equals the case-design author X: a different person is required` |
| evidence pointer | every row of the `## Checklist` table carries `file:line`, an `TC-xxx` / `OBL-xxx` id, or `cmd: <re-runnable command>` | `item N "X" has no verifiable evidence pointer` |
| zero-finding justification | when `## Findings` declares zero findings, at least 3 pieces of evidence must be given | `zero findings declared but only N pieces of evidence (≥3 required)` |

Additional rules:

- each finding under `## Findings` carries a severity (`P0` / `P1` / `P2` / `Blocker`) plus an evidence pointer
- fewer than 3 checklist rows is refused: format, coverage and assertion each need at least one row
- ids cited as evidence must really appear in this feature's artifacts, and cited files must really
  exist — "confirmed" is not evidence

Self-check first; it returns in a second, no need to rerun the whole node:

```bash
./scripts/qa.sh check-review <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md \
  --reviewer <reviewer id> --decision Pass
```

Template: `assets/case-review-template.md`.

## Completion criteria

- the checklist has been reviewed in full
- a clear review verdict has been produced
- executable change instructions have been produced (when problems exist)
- the reviewer did not edit the documents on behalf of qa-case-design

Then run:

- `scripts/qa.sh complete <feature> case-review-design --artifact <path> --reviewer <id> --decision <Pass|Revise|Blocked>`
- the script compares reviewer and author; `status` shows `by=<author> rev=<reviewer>` per node

Only `Pass` advances the workflow; `Revise` sends it back to qa-case-design; `Blocked` stays on the node.
