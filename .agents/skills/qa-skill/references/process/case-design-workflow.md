# Functional case design workflow (the five hard steps)

This file defines the **mandatory order** and **mandatory outputs** of the `qa-case-design` stage, so the
classic anti-pattern (expand §8.x button by button, then bolt a "main flow" on afterwards) cannot happen.

> Relationship with [`functional-cases.md`](../design/functional-cases.md): this file owns "**what order,
> which files**" (process layer); `functional-cases.md` owns "**how to write a single case**" (content layer).
> They complement each other and never replace each other.

## §0 Why this workflow exists

Observed anti-patterns:

1. expand §8.x straight from whatever buttons and controls the page has (5 hover / active / loading / success / error states) → a pile of atomic cases with **no single case walking a complete user journey**
2. treat "design pending" as a reason not to write cases → the risk section fills with `awaiting final design` while the PRD's expected behavior is never asserted
3. at `qa-design-review` only run the automated gate (format / blacklist / unique ids) and release → whether the §2 main flows are covered and whether the PRD was traced sentence by sentence is **never checked**
4. read the PRD once, then write cases from memory → implicit rules inside PRD bullets are missed (dynamic field fallbacks, cross-product impact)

Root cause: treating §8.x as the trunk and the §2 main flows as an afterthought.

The fix: **a mandatory order, mandatory outputs and a two-layer review**, so design starts from "what the
user does", not from "which buttons the page has".

## §1 The five hard steps

### Step 1 — PRD main-flow list
- **Input**: PRD §6.x, user stories
- **Output**: `tests/qa/functional/<domain>/00-main-flows.md` (schema in §3)
- **Content**: extract every "user does X" flow from the PRD, one line each; names only, no case content
- **Done when**: every user-visible sub-feature of the PRD has at least one registered main flow

### Step 2 — one E2E composite case per main flow
- **Input**: the Step 1 list
- **Output**: the **`### 1. End-to-end main flows`** section of `tests/qa/functional/<domain>/<module>/01-<module>.md` (H3 structure in §2)
- **Content**: the complete user journey from an empty start to a persisted end as one case; four-layer AC with Layer 4 persistence mandatory; P0; owner `Playwright + HTTPRunner`
- **Done when**: every Step 1 flow has its E2E case, and each case title starts with `E2E main flow:`

### Step 3 — §8.x control-completeness patches
- **Input**: the **complete control inventory** of every page, form and dialog in scope — see [`functional-cases.md`](../design/functional-cases.md) §8.0.1. **Not** only the controls Step 2 touched; form sub-blocks outside the main flow (standalone config areas, collapsed panels, sub-forms behind a second-level toggle, conditionally rendered sub-options) must be listed first as well, then expanded.
- **Output**: the `### 2. Structural presence + field-driven display` / `### 3. PRD delta business rules` / `### 4. §8.x control completeness patches` sections of the same `01-<module>.md`
- **Content**: expand per [`functional-cases.md`](../design/functional-cases.md) §8.1–§8.10 (4-5 states per button, each input class per input, each state per selector)
- **Done when**: the §2A control checklist is green and the inventory covers every page, form and dialog in scope, including sub-blocks outside the main flow

### Step 4 — sentence-by-sentence PRD traceability matrix
- **Input**: every bullet in PRD §6.x (including sub-bullets inside card descriptions, table rows, list items)
- **Output**: `tests/qa/functional/<domain>/00-prd-coverage.md` (schema in §4)
- **Content**: each PRD bullet → the case ids covering it (many to many); anything without a case is marked `gap` or `out-of-scope` with a reason
- **Field tables and config schemas are traced row by row (hard rule)**: when a PRD section is a **field table / attribute list / config schema** (entity field tables, operations and config tables), **every row (every field) is its own bullet and needs its own traceability line** — collapsing a whole table into one `field list → covered` line is **forbidden**. Editable fields and fields with a UI control especially must reach a case or an explicit `out-of-scope`; a collapsed line hides "some fields in that table have no case" behind a single `covered`.
- **Done when**: no unregistered `gap`; every `out-of-scope` is explained in the risk section; field tables and config schemas are traced field by field with nothing collapsed

### §1.5 Stage responsibility (the handoff contract with execution-design)

The functional files produced by the five steps fill **Layer 1/2 (behavior level) + Layer 3 + Layer 4 +
failure preconditions (DOM level)**. Layer 1/2 states the **behavior-level** contract (which kind of query
or mutation, with what conditions, how many calls, success or not, what the result satisfies) and **no
wire-level** content (operation name / `variables.*` / `data.*` / field path / pagination). The wire level
is landed after development by `qa-execution-design` into an **independent field_matrix**, never written
back; the functional md's Layer 1/2 stays behavior-level forever.

| File | What qa-case-design writes | What qa-execution-design writes |
| --- | --- | --- |
| `tests/qa/functional/<domain>/<module>/01-<module>.md` | Layer 1/2 (behavior level) + Layer 3 + Layer 4 + failure preconditions (DOM level) | **untouched (read-only)** — wire level goes to the separate field_matrix document below, associated by `case_id` |
| `tests/qa/functional/<domain>/00-main-flows.md` | everything | untouched |
| `tests/qa/functional/<domain>/00-prd-coverage.md` | everything | untouched |
| execution design documents (manifest / field matrix) | does not exist yet | everything |

**Why the split**:

- case design has only the PRD, design references and the historical knowledge base — **no real implementation to read**; see the hard rule "do not design API tests and automation mapping before development" in [`../../SKILL.md`](../../SKILL.md)
- execution design explicitly requires "**the feature has a real implementation to analyze**" and "**current page behavior, API structure, response fields and data model are readable**"; see [`../../sub-skills/qa-execution-design/SKILL.md`](../../sub-skills/qa-execution-design/SKILL.md) prerequisites 5/6
- forcing concrete operation names into case design makes QA imagine the schema; the resulting Layer 1/2 contradicts the real implementation and is thrown away wholesale at execution design

**A legal behavior-level form (case-design stage)**:

```markdown
| Case ID | ... | Expected result | ... |
| TC-XX-001 | ... | [Layer 1] clicking Save triggers exactly 1 save mutation carrying the edited sync rule [Layer 2] the save succeeds without a business error [Layer 3] after clicking Save a banner `Order sync rules saved...` appears at the top of the page; ... [Layer 4] the selection survives a page reload Failure preconditions: (1) the banner copy differs (2) the state rolls back after a reload | ... |
```

### Step 5 — `qa-design-review` two-layer verification
- **Automated layer** (machine-checkable): §2B blacklist / four-layer AC / unique ids / scenario values / table format / legal owners
- **Human comparison layer** (must be done by hand): the existence of 00-main-flows.md and 00-prd-coverage.md, the Step 1 → Step 2 one-to-one mapping, no unregistered coverage gap, all four H3 sections present
- **Done when**: both layers are green; any layer failing → `Revise`

## §2 The four H3 sections of every functional file

Every `01-<module>.md` is organized in this H3 order (**section order mirrors the reader's thinking; no
reordering**):

```markdown
## Functional test cases

### 1. End-to-end main flows (P0, §2 main flows)
> Step 2 output. The complete user journey with four-layer AC and mandatory Layer 4 persistence.
| Case ID | ... |

### 2. Structural presence + field-driven display (P0/P1, §8.10)
> Static page structure, headers, badge enums, empty states, field mapping.
| Case ID | ... |

### 3. PRD delta business rules (P0/P1, §8.6 + PRD-only delta)
> High-risk interception, reference protection, cross-module constraints, special rules the PRD states.
| Case ID | ... |

### 4. §8.x control completeness patches (P1/P2, §8.1 / 8.4 / 8.5 and other sub-states)
> Control sub-states such as hover / active / loading / success / error.
| Case ID | ... |
```

**Ids are never renumbered**: consistent with [`functional-cases.md`](../design/functional-cases.md) §11 —
case ids increase monotonically inside the module abbreviation space, **independent of section**. A Section 1
E2E case may carry a higher id than a Section 4 atomic case, depending on the order things were added. That
is allowed. Ids are the traceability key, sections are the narrative.

## §3 `00-main-flows.md` schema

```markdown
# <Domain> main-flow list
> Step 1 output. Names only, no case content. One line per flow.

## Inputs
- PRD path:
- User story path:

## Main flows

| Flow ID | Main flow | PRD section | Sub-modules | E2E case ID (filled by Step 2) |
| --- | --- | --- | --- | --- |
| FLOW-XXX-001 | the user <action> end to end | §6.x.x | <module> | TC-XX-### |
```

- **Flow id format**: `FLOW-<domain abbreviation>-{NNN}` (distinct from case ids)
- **Main flow name**: verb + object + scope qualifier (e.g. "publish a note with 3 tags and verify it appears in the feed", "delete a note and its comments disappear too")
- **PRD section**: down to §x.x.x so the reviewer can trace it
- **Sub-modules**: one module or cross-module
- **E2E case id**: filled in after Step 2, closing the loop between Step 1 and Step 2

## §4 `00-prd-coverage.md` schema

```markdown
# <Domain> sentence-by-sentence PRD traceability

> Step 4 output. One row per PRD bullet, including anything user-visible inside card descriptions, table rows and list items.

## PRD coverage matrix

| PRD section | PRD text / summary | Covering case ids | Status |
| --- | --- | --- | --- |
| §6.1.3 | dynamic field fallback (the fallback copy when `{{note.title}}` is missing) | TC-CP-### | covered |
| §6.1.4 | one setting with global impact on every product's buyer notification | — | out-of-scope (cross-domain, owned by cross-product QA) |
```

**Legal status values**:
- `covered`: at least one case asserts this PRD bullet directly
- `partial`: only part of the bullet is asserted, the rest has a gap
- `gap`: no case covers it yet (must add one, or convert it to out-of-scope)
- `out-of-scope`: explicitly outside this round (the reason must be stated in the functional file's risk section or the traceability document)

Any unregistered `gap` → `qa-design-review` returns `Revise` immediately.

## §5 Anti-pattern quick check (design-stage self-check)

- ❌ skipping Step 1 and jumping into §8.x (symptom: every case is an atomic button, no E2E, the main flow is invisible to a reader)
- ❌ treating "design pending" as a reason not to write cases (symptom: the risk section fills with `awaiting final design`; correct: write a skeleton case annotated `design input: xxx`, see the exception clause in [`functional-cases.md`](../design/functional-cases.md) §4.4)
- ❌ releasing at qa-design-review on the automated gate alone (symptom: grep is green while §2 main flows are missing and PRD bullets are untraced)
- ❌ treating `Manual` as the default owner (success / loading-error for CRUD belongs to `Playwright + HTTPRunner`, not `Manual`; `Manual` is only for design fidelity, external links and visual regression that genuinely cannot be automated)
- ❌ reading the PRD once and writing cases from memory (symptom: sub-bullets inside card descriptions are missed; fix: the Step 4 forced sentence-by-sentence trace)
- ❌ defaulting case granularity to "1 click = 1 case" (symptom: the E2E flow is shattered into atomic cases that no longer compose; correct: one composite case covers the whole journey)
- ❌ degrading an E2E case into a plain concatenation of atomic cases (Layer 1 without the whole-chain **behavior-level sequence** and its dependencies, Layer 4 without a persistence check, fewer than 3 failure preconditions)
- ❌ driving §8.x expansion "by the flow" — expanding only the controls the main flow touches and missing form sub-blocks outside it (standalone config area / collapsed panel / sub-form behind a second-level toggle); correct: drive expansion from the complete page/form control inventory per [`functional-cases.md`](../design/functional-cases.md) §8.0.1
- ❌ collapsing a PRD field table or config schema into one `covered` line at Step 4 (symptom: some editable fields have no case and the single `covered` hides it; correct: trace field by field)
- ❌ using `partial (assigned to P2/P3)` as a shield for a testable sub-feature with no blocker (priority decides execution order, not whether a case exists; a `partial` covering a testable sub-feature must give the supplementary case id or a non-priority reason)

## §6 Relationship with other files

| Concern | Source |
| --- | --- |
| five steps + four H3 sections + the two meta-document schemas | this file |
| how to write a single case (10 columns, §8.x classes) | [`../design/functional-cases.md`](../design/functional-cases.md) |
| four-layer AC + failure preconditions + E2E strengthening | [`../core/assertion-strength.md`](../core/assertion-strength.md) |
| the `qa-case-design` hard declarations | [`../../sub-skills/qa-case-design/SKILL.md`](../../sub-skills/qa-case-design/SKILL.md) |
| the `qa-design-review` two-layer verification | [`../../sub-skills/qa-design-review/SKILL.md`](../../sub-skills/qa-design-review/SKILL.md) |
