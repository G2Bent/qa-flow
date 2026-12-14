# Functional case design and writing standard

Turns requirements, acceptance criteria, UX states and known risks into reviewable functional test cases.

> This file covers **how to write a single case** (the 10 columns, the §8.x control classes, the four-layer
> AC and other content-layer rules).
> **Process-layer rules** (the five-step hard flow, the four H3 sections, the `00-main-flows.md` /
> `00-prd-coverage.md` meta documents) live in
> [`../process/case-design-workflow.md`](../process/case-design-workflow.md).

## 1. Purpose

This document defines a reusable standard for writing functional test cases: the pre-development QA review,
manual test design, and the baseline input for the later execution design stage.

The goal is that cases are:

- traceable to a requirement
- structurally uniform
- detailed enough to execute
- complete across happy path, negative path, boundary and business-error scenarios

## 2. When it applies

These outputs use this standard by default:

- functional test cases at feature level
- PRD-based QA review drafts
- executable manual test cases
- the input baseline for post-development execution design

## 3. Inputs

- the requirement or bug background
- acceptance criteria
- the affected page or feature scope
- key user paths
- known risks

When inputs are incomplete, list the gaps first.

## 4. Hard rules

### 4.1 Traceability first

Every case must trace to at least one of:

- a PRD user story
- an acceptance criterion
- a UX behavior note
- a business rule
- a known risk
- an explicitly written boundary case

### 4.2 Organize by module layers

The `Module` column must use this format:

```text
<level-1 module> / <level-2 module>
```

Examples:

- `Order List / List`
- `Order List / Filter`
- `Order List / Search`
- `Order List / CSV Export`
- `Order List / Delete`
- `Order List / Order Sync`

### 4.3 Write only directly verifiable assertions

The expected result must be something a reader can judge true or false immediately.

Do not write:

- matches the PRD
- displays correctly
- shows normally
- handled per the rules
- the result is correct
- the feature works

Write instead:

- a concrete field name
- concrete copy
- a concrete button state change
- a concrete list change
- a concrete file name
- concrete empty-state copy
- which data should appear
- which data should not appear

### 4.4 Case purity (implementation-layer isolation, hard requirement)

**A case is the basis for testing, not a message board for implementation state.** A case row (title /
preconditions / steps / expected result / priority / scenario type / owner) may draw only on:

1. **PRD truth**: business rules, expected behavior of an AC, field semantics, display copy, staged limitations (including `Coming soon`, but only when the PRD states it)
2. **catalog data state**: whether a seed exists or suffices (a `data_insufficient` note is legal)
3. **test-technique conventions**: the four-layer assertion, seed markers, the owner (`Playwright` / `HTTPRunner` / `Pytest` / `Playwright + HTTPRunner` / `Manual`)
4. **design-input state**: an explicit `design missing` note used to flag assertion refinement

Implementation-layer information that may **not** appear in a case:

- ❌ `bug_sentinel` / `RED today` / `GREEN today` / `expected to fail` — execution results; the design layer does not predict them
- ❌ `BE not implemented` / `BE silently dropping` / `BE to be completed` / `BE missing field` / `backend_not_implemented`
- ❌ `FE not rendered` / `FE not implemented` / `FE_NI` / `frontend_not_implemented`
- ❌ compounds such as `Coming soon → bug_sentinel` or `Coming soon → BE missing field`
- ❌ process metadata such as `owner decided not to implement this round` / `PR #137 removed the dead param` / `pending-qa-skip`
- ❌ time-relative conditions such as `if the BE is not ready during testing` / `once the FE lands`
- ❌ execution predictions such as `RED today because the BE silently drops it` / `the case turns GREEN once the BE adds the field`

#### Also forbidden: conclusions reverse-engineered from code/data, and engineering tricks (2026-06 extension)

The blacklist above targets **implementation-state** pollution. This group targets another kind: a case
that embeds **a conclusion reached only by reading code or instance data**, or **a trick invented to force
a state**. Both detach the case from PRD/catalog truth and are very easy to get wrong.

- ❌ **data-distribution conclusions**: "this filter combination is empty per the catalog", "paid is 96% of rows", "no orders have this status right now" — reverse-engineered from **instance data distribution**, which regularly misfires (an `unpaid+fulfilled` set once assumed empty turned out non-empty in the tenant), and is neither PRD truth nor a catalog-declared seed state
- ❌ **engineering tricks to force a state**: far-future dates, a keyword that cannot exist, hand-built special ids — an empty / boundary / no-result scenario should **describe the PRD behavior plus normal steps**; "which deterministic input produces that state" is the test-data choice of `qa-execution-design` and does not enter a case

**Headline principle**: a case describes only "**what the PRD wants + how a user normally acts**", never a
conclusion reached by reading code or instance data. The only legal data sources are the four listed at the
start of this section (PRD truth / catalog data state / test conventions / design-input state).

#### Anti-patterns and replacements

| ❌ Wrong (polluted case) | ✅ Correct |
|---|---|
| Preconditions: `catalog lacks a pending seed = data_insufficient; Coming soon → BE silently drops → bug_sentinel` | Preconditions: `catalog lacks a pending seed = data_insufficient` |
| Expected result: `RED when the API returns 5xx; GREEN once the backend catches up` | Expected result: the expected successful result per PRD truth; the failure path becomes its own "business error" case |
| Note: `owner decided on 2026-04-17 not to implement this round` | (delete — the decision process is not case truth; if the PRD already says "Coming soon this round", cite the PRD section) |
| Title: `(BE not implemented) filter by X` | Title: `filtering by X returns only X-class orders` (describe behavior, not implementation state) |

#### The `Coming soon` vs `bug_sentinel` boundary

They **look alike but come from different places** and must be kept apart:

| Label | Source | May enter a case |
|---|---|---|
| `Coming soon` | **stated by the PRD** (e.g. the "state this round" column in PRD §4.2.5 says `Coming soon`) | ✅ yes — it is PRD truth today, so the case asserts placeholder behavior |
| `bug_sentinel` | **an execution-layer observation** (implementation lags the PRD, hence RED today) | ❌ no — it is execution-stage state, handled by the manifest, execution results and report (**never inside `tests/qa/functional/`**) |

How to tell: search the PRD for that field's "state this round". If the PRD never says `Coming soon`, the
word may not appear in a case.

#### Where execution-state labels belong (**not** in functional documents)

Documents under `tests/qa/functional/` are **case-design stage** artifacts (pre-dev design) — **the whole
document** (case rows plus `## Risks and gaps` / `## Out of scope` / `## Maintenance note` /
`## Open points for user review` and every other section) must **not** carry execution-state information.
This is the output-side mirror of the §4.5 input-side rule (do not read the implementation layer): it closes
the side channel where case rows stay clean while other sections leak implementation state.

Legal homes for execution-state labels (**outside** case-design artifacts):

- **the manifest produced by `qa-execution-design`** (machine-readable; paths and naming in its `Output` section): `bug_sentinel: true` / `status: backend_not_implemented` / `data_insufficient: true` land here
- **artifacts of the later execution stages** (`qa-execution` / `qa-report` producing results and reports; the step prompts live in `flows/qa/step-prompts/`): may list `bug_sentinel (K)` / `backend_not_implemented (N)` classifications
- **risk register / ADR**: decisions that persist across stages (e.g. "decided on a given date not to implement X this round")

#### What the risk sections of a functional document may say (design-stage viewpoint)

`## Risks and gaps` / `## Out of scope` / `## Maintenance note` may carry **only** design-stage risk:

- ✅ missing design input (token names, icon spacing, menu placement awaiting design)
- ✅ insufficient catalog seeds (`data_insufficient`, stating what the catalog covers and what is missing)
- ✅ internal PRD ambiguity (PRD §A contradicts §B → awaiting PM clarification)
- ✅ a staged limitation the PRD states (`Coming soon`, citing the PRD section)
- ✅ known risk from the historical knowledge base or an ADR

**Not allowed**, even in a risk section:

- ❌ `bug_sentinel` / `RED today` / `expected to fail`
- ❌ `backend_not_implemented` / `frontend_not_implemented` / `BE not implemented` / `FE_NI`
- ❌ `pending-qa-skip` / `BE silently dropping` / `BE to be completed`
- ❌ any state that only comes from running code, a spec or a yaml

The case-design layer owns "what the PRD wants + which data I test with". Whether today's run is RED or
GREEN is execution work after the manifest, **fully decoupled from case-design artifacts**.

#### Derived principle

This section is the reverse of [`catalog-management.md` §0](../catalog-management.md) "the case design is
the source of truth for assertions":

- `catalog-management.md` §0: assertion **values** follow the case design and are not polluted by implementation
- this §4.4: the case **content** also comes only from PRD truth + catalog data + design input, not from implementation

Together: **case design is an artifact fully detached from the implementation layer** — read the PRD and the
data, not the code and the run results.

`qa-design-review` scans every case against the §4.4 blacklist — any hit forces a `Revise` verdict.

### 4.5 Workflow isolation from implementation (clean input side, hard requirement)

§4.4 keeps implementation information out of the case document **content** (clean output side).
This section keeps implementation information out of the **workflow** as well (clean input side).

#### Legal working inputs (allowlist)

`qa-case-design` and `qa-design-review` may read only:

1. **the PRD** (ACs, field tables, staged limitations, design intent)
2. **design references / design doc** (Figma, visual review notes)
3. **the historical knowledge base** (`catalog-management.md` / ADR / cross-domain knowledge / risk register)
4. **catalog seed data** (`tests/qa/test-data/seeds/catalog.json`)
5. **the existing functional baseline** (`tests/qa/functional/`, for the Keep / Update / Add classification)

#### Forbidden inputs for case design / review

- ❌ source code under `apps/frontend/`
- ❌ source code under `apps/backend/`
- ❌ actual GraphQL schema fields under `apps/contracts/`
- ❌ the actual content of Playwright specs (execution artifacts)
- ❌ the actual content of HTTPRunner yaml (execution artifacts)
- ❌ the actual RED / GREEN state of existing specs
- ❌ conclusions from agent code exploration ("the BE does not implement X", "the FE does not render Y", "the component exists but is not wired into OrderDetailShell")
- ❌ implementation detail from git log / commit history ("PR #N removed / fixed the X field")

#### Why

- if case design knows "the BE does not implement X", the case silently degrades to "do not test X today" → **PRD truth replaced by the current implementation**
- if review knows "indeterminate is already implemented in code", it marks Keep without re-reading the PRD → **the reviewer trusted the implementation over the PRD**
- cases must be **PRD-driven**, not **implementation-driven** — the latter turns them into a mirror of the current implementation and **destroys the ability to find the PRD-versus-implementation gap**

#### Anti-patterns (forbidden)

- ❌ "I explored `apps/frontend/` with an agent, indeterminate is implemented → change the case to Keep"
- ❌ "the code confirms the BE does not expose returnStatuses → change the case to a Coming soon placeholder"
- ❌ "the Playwright spec skips this case right now → remove it from the functional cases"
- ❌ "let me run the specs to see which are RED → add bug_sentinel to the cases"
- ❌ "the schema has no X field → write no cases about X"

#### Boundary with the execution layer

| Stage | May read code |
|---|---|
| `qa-gap-analysis` | ❌ no (only PRD / design / knowledge base / existing cases) |
| **`qa-case-design`** | **❌ no** |
| **`qa-design-review`** | **❌ no** |
| `qa-execution-design` | ✅ yes — landing cases into the manifest / field_matrix / automation_mapping needs code |
| `qa-automation` | ✅ yes — writing specs and yaml needs the real selectors and fields |
| `qa-execution` / `qa-report` | ✅ yes |

Only from the manifest onward does "code fact" become a legal input, feeding annotations such as
`bug_sentinel: true` / `status: backend_not_implemented`. The case-design layer is fully detached from code.

#### Exceptions (still legal)

- ✅ catalog seed data is a legal input (data layer, unrelated to implementation)
- ✅ the existing functional baseline is a legal input (for classification, but **the basis is PRD versus existing cases by meaning, not PRD versus code by state**)
- ✅ when the PRD is internally inconsistent or a field is ambiguously named, record the risk and ask the PM — code facts may not decide for the PM

#### Derived principle

§4.4 (output side) and §4.5 (input side) together mean **case design is a pure product of PRD + catalog + design**:

- **input (§4.5)**: read only the PRD, design references, catalog and historical cases
- **output (§4.4)**: write only PRD truth, catalog data state and test conventions

The code layer (frontend / backend / spec / yaml) is **invisible** during case design.

`qa-design-review` checks the input source per §4.5 — if the reviewer or author cites code facts ("the code
confirms X", "exploring apps/X shows Y"), the verdict must be `Revise` and the work re-evaluated from PRD truth.

## 5. Scenario types that must be covered

Every module must cover:

- happy path
- negative path
- boundary
- business-error validation

If a class is not covered, state the gap explicitly.

## 6. Inputs required before writing

Collect first:

- the PRD or requirement document
- user stories
- acceptance criteria
- explicitly written boundary cases
- design references or interaction notes
- known risks

When inputs are incomplete, never fill the gaps silently — either:

- block the final draft, or
- write the assumption explicitly as a **test assumption**

## 7. Writing rules

### 7.1 Every acceptance criterion becomes a case

Each acceptance criterion is decomposed into one or more executable cases; a high-level bullet alone is not enough.

### 7.2 Boundary cases stated in the PRD get their own cases

For example:

- no match → the specified empty-state illustration and copy
- the aging-days input accepts positive integers only
- delete has a maximum batch size
- export has a maximum data volume

### 7.3 Steps must be complete

Steps state at least:

1. how the user reaches the page
2. what the user clicks
3. what the user types
4. what the user selects
5. how the user confirms or cancels

### 7.4 The expected result covers the final state

The expected result covers both:

- the immediate feedback
- the final page / data state once the action completes

### 7.5 Items the PRD mentions without defining: risk first, extension cases second

When the PRD mentions a capability, field, entry point or interaction whose rules, definitions, boundaries
or UX detail are unclear:

- do not turn it into a formal assertion yet
- record it under `risks / open points` first
- state what is uncertain and why it cannot become a final case yet
- if the capability sits on a high-traffic path, a high-risk operation or a critical business chain, add a set of "extension cases" or "draft cases based on test assumptions"
- a draft case must name the assumption it depends on, and is upgraded to a formal case only after product or engineering confirms

### 7.6 Field-driven display must cover null, defensive display and missing fields

Whenever a page renders from API fields, "the normal value" is not enough.

Cover at least one or more of the following, as the business requires:

- an empty string
- `null`
- a missing field
- an empty array
- an empty object
- a placeholder or fallback copy

Fields this usually applies to:

- entity basics (id / title / author / time)
- counts and aggregates (likeCount / commentCount / tagCount)
- list and ordering fields (sort / order / cursor / limit)
- related-entity fields (comment author, tags, topics)

When the design or implementation specifies a fallback copy such as `-`, `--` or `nothing yet`, that
fallback copy gets its own case.

### 7.7 This stage only suggests an execution owner; no automation mapping

Before development a functional case only carries a **suggested execution owner**, hinting at which kind of
verification fits later:

- `Playwright`
- `HTTPRunner`
- `Pytest`
- `Playwright + HTTPRunner`
- `Playwright + Pytest`
- `Manual`

Final automation mapping, script paths, test names and YAML steps are not required here.

## 8. Rules for specific feature classes

### §8.0 General rule: every coverage item needs at least one independent case (hard requirement)

Every coverage item listed in §8.1–§8.10 is a **mandatory floor for case design**:

- each coverage item → at least one independent case
- when an item says **"each X"** or **"N Xs"** (e.g. §8.3 ③ "how the result set changes after clicking a tab" — every clickable tab is a separate click behavior), produce **N cases**, one per enumerated value — the shortcut "test one representative, the rest are logically isomorphic" is **not allowed**

#### §8.0.1 Expand from the complete control inventory of the page, not from controls a main flow touches

The input set for §8.x expansion is the **complete control inventory** of every page, form and dialog in
scope — **not** only the controls that the main flows (Step 1/2) happen to touch.

Hard flow:

1. list **every control** of each page, form and dialog one by one — each input, toggle, radio/checkbox group, date field, add/remove list, **collapsible area, second-level config sub-area, conditionally rendered sub-form** counts, whether or not it appears in any main flow.
2. then apply §8.1–§8.10 to **each** inventory item and expand it into cases.
3. "this control or sub-area is in no main flow" is **not** a reason to skip expansion — standalone config areas, collapsed panels and sub-forms behind a second-level toggle are the most common blind spots.

> Why: if §8.x anchors on "controls the main flows touch", any form sub-block that never entered a headline
> flow (standalone config area, collapsed area, second-level toggle sub-form) silently evaporates — main-flow
> driving cannot see them by construction. Only control-inventory driving guarantees that everything clickable
> on the page is enumerated.

**Anti-patterns (forbidden)**:

- ❌ 4 active tabs (All / Fulfilled / Partially fulfilled / Unfulfilled) with one "click Unfulfilled" case, claimed as covering §8.3 ③ — 3 tabs have no case
- ❌ a filter group with 5 enum values, one tested, claimed as covering "the options of each group"
- ❌ checkbox select / invert / select-all / clear-all / indeterminate compressed into "checking behaves normally"
- ❌ §8.x expanding only controls a main flow touches and missing form sub-blocks outside the main flow (standalone config area / collapsed panel / sub-form behind a second-level toggle / conditionally rendered sub-option) — violates the §8.0.1 inventory rule

When a coverage item genuinely cannot be verified for a technical or business reason (e.g. a `Coming soon`
placeholder tab cannot be clicked, so §8.3 ③ does not apply while §8.3 ⑧ on unsupported-tab behavior does),
state it explicitly under `## Risks and gaps`; silently skipping is not allowed.

> This section derives from [`catalog-management.md` §0](../catalog-management.md) "the case design is the
> source of truth for assertions": every enum value is part of that truth, so omitting one substitutes the
> implementation's "logical isomorphism" assumption for design. `qa-design-review` walks §8.x item by item —
> a missing coverage item forces a `Revise` verdict.

### 8.1 Inputs

Each needs at least one independent case (per §8.0):

- maximum length
- **supported / unsupported character classes** — separate cases for supported and unsupported, and split the classes within each (CJK / unicode / emoji / special characters)
- empty input
- whitespace-only input
- special characters
- over-long input
- invalid numeric input

### 8.2 Lists and tables

Each needs at least one independent case (per §8.0):

- default page size
- pagination behavior
- the last-page rule
- first render with no data
- no results after filtering
- multi-row and sub-row display rules
- display rules with no related data
- interaction with search / filter / tabs / sort / pagination

### 8.3 Tabs and views

Each needs at least one independent case (per §8.0):

- which tab is selected by default
- tab order
- **how the result set changes after clicking a tab** — **N cases** (N = clickable tabs; every active tab needs its own case verifying the request and the resulting set)
- whether the page number resets after a tab switch
- whether search / filter / sort survive, clear or reset after a tab switch
- the highlight state of the current tab
- whether tab counts are shown and whether they match the result definition
- unsupported tabs (e.g. a `Coming soon` placeholder) — disabled, hidden or a hint; **each unsupported tab** needs a case verifying its disabled behavior

### 8.4 Buttons and CTAs

Each needs at least one independent case (per §8.0):

- default clickable or disabled state
- hover / active / loading / success / error states — **5 cases** (one per state)
- a single click versus repeated clicks
- copy changes after clicking
- whether cancel restores the previous state
- whether clicking affects other controls or data blocks
- whether a high-risk button has a confirmation, warning or interception

### 8.5 Selectors and check controls

Each needs at least one independent case (per §8.0):

- checkbox: select, invert, select-all, clear-all, indeterminate — **5 cases** (one per state)
- radio: default value, switching value, repeated click — **3 cases**
- select / multi-select: select, deselect, clear, repeated selection — **4 cases**
- tag selector: add, remove one, clear all, duplicate handling — **4 cases**
- date picker: start, end, clear, invalid range — **4 cases**
- the final state of any selector after save, apply, cancel and reset — **4 cases** (one per action)

### 8.6 High-risk operations

Each needs at least one independent case (per §8.0):

- warning prompt
- second confirmation
- disabled state
- business interception conditions — **N cases** (one per condition)
- the final result of the operation

### 8.7 Exports

Each needs at least one independent case (per §8.0):

- export scope
- export mode — **N cases** (one per supported mode)
- exported fields
- file name
- download behavior
- data-volume limit interception
- loading state during export
- content verification after opening the file

### 8.8 Filters

Each needs at least one independent case (per §8.0):

- filter groups
- group order
- **the options of each group and their order** — **N cases** (one per option, verifying the resulting set after applying it)
- how applying takes effect
- how multi-condition combinations compose — **M cases** (one per typical combination)
- the applied-tag display
- removing a single tag
- `Clear all`
- no-match display
- invalid input handling

### 8.9 Search

Each needs at least one independent case (per §8.0):

- search entry point
- **which fields are searchable** — **N cases** (one per supported field)
- maximum length
- **which characters are supported** — at least one case per character class (special characters / CJK / unicode / digits)
- whether leading and trailing whitespace is trimmed
- invalid input handling
- which records should appear
- which records should not appear

### 8.10 API field-driven display

When the page renders from API fields, each needs at least one independent case (per §8.0):

- normal value display
- empty / null / missing-field fallback — **3 cases** (empty string, null and missing field are separate, since their semantics differ)
- consistency of the same field's definition between list and detail pages
- error display when the API returns a wrong type or is unavailable
- consistency of the fallback copy for one field across components

## 9. Design principles

- cases trace to a requirement, rule or risk
- separate main flows, boundary scenarios, error scenarios and out-of-scope items
- cover at least `P0 / P1 / P2`
- state preconditions, steps and expected results explicitly
- every high-traffic control covers "select / deselect / clear / reset / disable / repeat"
- every list page covers the `tabs + search + filter + sort + pagination` interplay
- every field-driven display covers "normal value + defensive fallback"
- cases handed to the user for review use the standard template:
  - `../../assets/functional-case-template.md`
- field definitions, the legal owner values, automation suggestions and manual-acceptance suggestions all follow the template
- even with automation in place, keep some manual execution advice — at least for main flows, style changes and interaction experience

## 10. Mandatory output structure

Every functional case file **must** follow this order and this H3 structure, so reviewers can compare files mechanically.

### 10.1 Document-level H2 order

```markdown
# <Module title>

## Test scope
## Inputs
## Review verdict
## Functional test cases   ← H3 sections in §10.2
## Risks and gaps
## Maintenance note
```

The engine accepts the Chinese headings (`## 测试范围` / `## 输入资料` / `## Review 结论` / `## 功能测试用例` /
`## 风险与覆盖缺口` / `## 维护建议`) as aliases for these, so either set parses.

### 10.2 The four mandatory H3 sections inside `## Functional test cases`

| H3 title | Scope | Default priority | Source |
| --- | --- | --- | --- |
| `### 1. End-to-end main flows` | the full user journey (enter → fill fields → submit → UI update → persistence), one case walking the whole flow | P0 | Step 2 output, see [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §1 |
| `### 2. Structural presence + field-driven display` | page static structure, headers, badge enums, empty states, §8.10 field-driven display | P0/P1 | the static page anatomy + §8.10 |
| `### 3. PRD delta business rules` | high-risk interception, reference protection, cross-module constraints, special rules the PRD states | P0/P1 | §8.6 + PRD-only delta |
| `### 4. §8.x control completeness patches` | control sub-states such as hover / active / loading / success / error | P1/P2 | §8.1 / §8.4 / §8.5 / §8.8 / §8.9 |

**Section order mirrors how a reader thinks (user journey → static structure → business rules → control
detail)** and may not be reordered.

### 10.3 Ids are decoupled from sections

Case ids increase monotonically within the module abbreviation space (see §11 on id continuity); an id has
nothing to do with its section. A Section 1 E2E case may carry a higher id than a Section 4 atomic case,
depending on the order they were added. Ids are the traceability key, sections are the narrative.

### 10.4 Meta documents (domain-level artifacts)

Every `tests/qa/functional/<domain>/` root must hold:

- `00-scope-and-traceability.md`: scope and traceability (already present)
- `00-main-flows.md`: Step 1 output, the PRD main-flow list (schema in [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §3)
- `00-prd-coverage.md`: Step 4 output, the sentence-by-sentence PRD traceability matrix (schema in [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §4)

`qa-design-review` passes only when "both meta documents exist and hold no unregistered `gap`" — missing or
incomplete → `Revise`.

## 11. Mandatory table format

Functional cases **must** use this 10-column markdown table; names and order may not change:

| Case ID | Clause / obligation | Scenario | Module | Title | Priority | Preconditions | Steps | Expected result | Execution owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

The engine detects case rows by the `| TC-` prefix and reads cells by position, and it accepts the Chinese
column names (`用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属`)
position for position, so either header set works. Only the position matters — never reorder the columns.

### 11.1 Mandatory columns (any missing makes the document invalid)

| Column | Format |
| --- | --- |
| Case ID | `TC-{MODULE}-{NNN}`, zero-padded to three digits, e.g. `TC-OL-001` |
| Title | non-empty, one sentence describing observable behavior |
| Execution owner | one of `Playwright` / `HTTPRunner` / `Pytest` / `Playwright + HTTPRunner` / `Playwright + Pytest` / `Manual` |

### 11.2 Machine-checkable compliance rules

1. every row has exactly 10 cells
2. `Case ID` is unique within the document
3. `Scenario` is one of `happy path` / `negative path` / `boundary` / `business error` (the Chinese values `正向流程` / `逆向流程` / `边界场景` / `业务错误` are accepted as aliases)
4. `Priority` is one of `P0` / `P1` / `P2` / `P3`
5. `Execution owner` is one of the legal values above
6. a simplified table (6 columns, preconditions or steps omitted) is not allowed

A document that violates this format is sent straight back to `Revise` by qa-design-review.

## 12. Preferred references

- `references/checklists/functional-checklist.md`
- this feature's PRD, design notes, frontend design or related change files

## 13. Output

When generating, use:

- `../../assets/functional-case-template.md`

## 14. Pre-final checklist

- every case traces to a requirement / rule / risk
- every acceptance criterion is covered
- every PRD boundary case is covered
- happy path / negative path / boundary / business error are all covered
- the module column uses `level-1 module / level-2 module`
- the expected results carry no vague wording
- the steps are complete and executable
- high-risk operations include warning, confirmation and final state
