---
name: qa-case-design
description: Use when QA needs to design or update functional test cases before development based on PRD, design inputs, and historical knowledge.
---

# Functional case design

This skill owns the pre-development QA design stage: based on the PRD, design references, gap
analysis and historical knowledge, it maintains the functional case baseline under
`tests/qa/functional/`, produces the cases, the risks and uncovered areas, and gives each case a
suggested execution owner for the later stages.

## When to use it

- before new feature development, to write functional cases
- when an existing feature's scope changes, to update the existing functional cases
- when a bug fix touches user behavior, system behavior, page rendering or business rules, so the design needs extending
- after a requirement review, to turn the PRD and design inputs into a QA-executable baseline

This skill only owns pre-development QA design. It does not own API cases, automation mapping,
Playwright / HTTPRunner design or test execution.

## Prerequisites

- `qa-skill` finished its Preflight check
- `scripts/qa.sh enter <feature> case-design [--frontend] [--backend]` has been run
- `tests/qa/functional/README.md` has been read for directory layout and naming rules
- **[`../../references/process/case-design-workflow.md`](../../references/process/case-design-workflow.md) has been read**: the five-step hard flow, the four H3 sections and the two mandatory meta documents
- a PRD or requirement description is available
- design references or UX notes are available; when they are missing, the gap must be recorded explicitly
- for existing domains, state models, cross-module dependencies or historical risk, the knowledge base is reachable
- when `qa-gap-analysis` ran, its gap list and open questions are resolved or marked as test assumptions

With incomplete prerequisites you may continue on reasonable assumptions, but you must state which
inputs are missing and which judgments they affect.

## Inputs

Before starting, at least check:

- the PRD
- design references / design doc
- the historical knowledge base (when applicable)
- the gap analysis result (when it exists)
- the existing functional case baseline

"Existing baseline" is not only the document for this feature. Every time you enter case design you
must also scan the related historical files under `tests/qa/functional/` and answer two questions:

1. is this requirement already covered by existing functional cases
2. if it is, are the existing cases still sufficient, or do they need updating, extending or rewriting

Skipping the historical scan and writing a "looks complete" new document straight from the PRD is not
allowed.

For cross-feature system context, prefer `knowledge/spec/index.md` (when present); it records the
system picture and existing conventions and is not an artifact of this feature.

## Design flow (five hard steps, no skipping, no reordering)

The full definition is in [`../../references/process/case-design-workflow.md`](../../references/process/case-design-workflow.md). This skill enforces the five steps and their outputs.

| Step | Content | Required output |
| --- | --- | --- |
| **Step 1** | PRD main-flow list: pull every "user does X" flow out of the PRD, one line each | `tests/qa/functional/<domain>/00-main-flows.md` |
| **Step 2** | One E2E composite case per main flow (four-layer AC with Layer 4 persistence mandatory, P0, owner `Playwright + HTTPRunner`) | the `### 1. 端到端主流程` section of `01-<module>.md` |
| **Step 3** | §8.x control-completeness pass: first list a **complete inventory** of every page, form and dialog in scope, then expand buttons, inputs and selector sub-states — including form sub-blocks that never reached a main flow; see [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §8.0.1 | the `### 2. 结构性存在` / `### 3. PRD delta 业务规则` / `### 4. §8.x 控件类完备性补丁` sections of `01-<module>.md` |
| **Step 4** | PRD sentence-by-sentence traceability (every PRD bullet maps many-to-many to case ids) | `tests/qa/functional/<domain>/00-prd-coverage.md` |
| **Step 5** | `qa-design-review` two-layer verification (automated gate plus human comparison) | the review verdict Pass / Revise |

### Four H3 sections inside every case file

Inside the `## 功能测试用例` section of every functional file, keep these four H3 sections in this order (see [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §10.2):

```markdown
## Functional test cases

### 1. 端到端主流程（P0，§2 主流程）
### 2. 结构性存在 + 接口字段驱动展示（P0/P1，§8.10）
### 3. PRD delta 业务规则（P0/P1，§8.6 + PRD-only delta）
### 4. §8.x 控件类完备性补丁（P1/P2，§8.1 / §8.4 / §8.5 等子状态）
```

**The section order mirrors how a reader thinks; reordering is not allowed.** Ids increment within the
module abbreviation space and are independent of the section they sit in.

### Anti-patterns (strictly forbidden)

- jumping to the §8.x control expansion and skipping Step 1 (symptom: every case is an atomic button, no E2E)
- skipping the Step 2 E2E composite case (symptom: §8.x controls are fully covered but the user-level main flow is absent)
- skipping Step 4 sentence-by-sentence traceability (symptom: implicit rules inside PRD bullets are missed)
- treating "design pending" as a reason not to write a case (write a skeleton case and annotate `设计输入：xxx`, see [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §4.4)
- treating `Manual` as the default owner (CRUD operations belong to `Playwright + HTTPRunner`)
- letting an E2E case degrade into a chain of atomic cases (see [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1 on E2E strength)

## Cross-browser and locale cases

Both dimensions are quality dimensions, so the first question is not "how do I write the case" but
"did the requirement put this in scope". If it did, cover it; if it did not, the final report must
carry it in `未覆盖维度` with an owner. Silence is a third option that the flow does not allow.

When they are in scope:

- **Cross-browser does not add cases, it multiplies them.** The manifest declares the engines and one
  case runs on each. Write a dedicated case only for a risk that is engine-specific (`Intl`
  formatting data, layout and scroll metrics, IME, media APIs), and assert the divergence itself.
- **Locale cases assert against the API's own answer**, never against a hard-coded formatted string:
  a spec that expects `Jan 1, 2026` breaks the day the format option changes, and meanwhile it proves
  nothing about the product's contract.
- **Always cover the fallback**: an unsupported locale must fall back visibly (header or field), not
  silently — silent fallback is how an "internationalised" product ships in the wrong language.
- **Do not localise the seed data.** Fixtures stay in the language the product seeds them in;
  otherwise every locale case needs its own fixture and the case count explodes for no coverage.

Recipes and the reason each assertion is shaped that way:
[`../../references/core/browser-and-locale-matrix.md`](../../references/core/browser-and-locale-matrix.md).

## What this skill produces

1. functional test cases
2. risks and uncovered areas
3. suggested execution owners

The suggested owner only hints at which verification suits the case later; it is not the final
automation mapping.

### Format rules

The case table **must** use the standard 10 columns defined in `references/design/functional-cases.md`:

```
| Case ID | Clause / obligation | Scenario | Module | Title | Priority | Preconditions | Steps | Expected result | Execution owner |
```

The legacy `是否自动化 | 自动化映射` two-column format is **forbidden**. `scripts/qa.sh enter <feature>
case-design` scans existing files at the entry point and warns about the format, and `complete` refuses
non-conforming files outright.

This skill does not produce:

- API cases
- automation mapping
- Playwright scenario lists
- HTTPRunner scenario lists
- Playwright scripts
- HTTPRunner YAML
- execution results
- release conclusions

## Handling existing functional cases

The default job of `qa-case-design` is maintaining and evolving the baseline under
`tests/qa/functional/`, not creating a fresh document each time.

When cases already exist for the user story, module or scope:

1. scan the related historical files first and treat the hits as the current baseline
2. confirm clause by clause whether the requirement is covered — not by document title or file name
3. then gap-review against the latest PRD, design references and knowledge base
4. classify the outcome:
   - `Keep`: the existing case stands as it is
   - `Update`: the existing case needs more, corrected or rewritten assertions
   - `Add`: the requirement brings a test point nothing covers yet
5. update the existing baseline rather than starting a parallel document for no reason
6. update the risks and uncovered areas together

"Looks covered" still requires an explicit update check of:

- whether business rules changed
- whether page state or interaction changed
- whether historical assertions lack the new boundary / empty / error state
- whether the suggested execution owner needs adjusting

So "already covered" never means "nothing to do"; the update check still runs.

### Quantitative rules for new vs update

1. **No parallel documents for one module**: `tests/qa/functional/` must not hold two independent
   functional documents for the same module (e.g. `order-list`). With `order-list/02-order-list.md`
   present, do not add `order-list-build-001-case-design.md`.
2. **Keep/Update/Add ratio triggers restructuring**: when `Update` + `Add` exceed 80% of the existing
   baseline and the current structure can no longer layer the new content, restructuring is allowed.
3. **Document length cap**: beyond 500 lines, split by module (e.g. `order-list/02-list.md`, `order-list/03-filter.md`).
4. **Id continuity**: new cases continue the existing sequence (max `TC-OL-018` → start at `TC-OL-019`), never a parallel numbering scheme.

A new or restructured document is allowed only when one of these holds:

- the quantitative trigger above fires (more than 80% changing and the structure no longer fits)
- the document's scope is no longer the same module or level as the requirement
- the document is so distorted that patching costs more than rebuilding
- the user explicitly asks for a restructure

## Bootstrapping a new module

When no directory exists for the module yet:

1. **Confirm the domain directory**: check whether the domain directory exists under `tests/qa/functional/` (e.g. `my-feature`); create it if missing.
2. **Create the module subdirectory**: lowercase kebab-case (e.g. `order-list`, `order-detail`).
3. **Number files from 01**: the first case file is `01-{description}.md` (e.g. `01-order-list.md`); splitting by module increments (`02-filter.md`, `03-search.md`).
4. **Assign the case-id prefix**: follow the abbreviation table in `tests/qa/functional/README.md`. If the module is missing there, pick a short (2-3 letter) abbreviation that does not collide, register it in README.md, and start ids at `TC-{ABBR}-001`.
5. **Never place case files at the domain root**: case files live in the module subdirectory; the domain root only holds non-case documents such as `00-scope-and-traceability.md`.

The full layout rules are in `tests/qa/functional/README.md`.

## Design principles

### 1. Design from three inputs

- `PRD`
- `design references / design doc`
- `historical knowledge base`

where:

- the `PRD` defines business goals, rules, scope and the acceptance direction
- design references define page structure, state changes, interaction behavior and display constraints
- the knowledge base adds existing domains, state models, aggregation definitions, cross-module dependencies and historical risk

If the knowledge base applies but was not consulted, say so under "risks and uncovered areas".

### 2. Cases target user-visible behavior and business rules

Cover:

- main flows
- key branches
- important boundaries
- error states
- empty states
- user-visible state changes
- key business rules
- cross-module consistency

### 2.1 AC must be written in four layers (assertion-strength §1)

See [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1.

Every case's expected-result column states four layers in order, none compressed or omitted:

- **Layer 1 — API contract**: which backend call does the action trigger? (operation or mutation name, required params, field paths, call count)
  - display-only cases write "none (display only)" in this layer
- **Layer 2 — API response**: what does a successful response look like? (status code, absence of `body.errors`, constraints on key values)
- **Layer 3 — DOM end state**: what does the page show afterwards? (a locatable element appearing / disappearing, copy, state badge)
- **Layer 4 — persistence check** (write cases only): the state survives a refresh or re-entry

**End with at least two "failure preconditions"**, e.g.:

```
Failure preconditions:
  - the FE never sends deleteOrders (including a stubbed implementation) → Layer 1 unmet
  - the API receives the request but does not delete → Layer 4 unmet
```

**Fewer than two means the AC is not designed yet**; go back and finish it.

#### Contrast

Weak AC (build-004 style):

```
Expected result: 1. dialog copy X  2. #1259 disappears from the list  3. still gone after refresh
```

Strong AC (four layers):

```
[Layer 1] the API receives mutation operation=deleteNote with variables.ids containing the id of seed `sample-archived`
[Layer 2] HTTP 200 + no body.errors + body.data.deleteOrders.success=true
[Layer 3] modal closes + #1259 leaves the order list tbody
[Layer 4] after refreshing /os/orders, #1259 is still absent
Failure preconditions: (1) the FE sends no request (stub) (2) ids exclude #1259 (3) the DOM still shows #1259 (4) it reappears after refresh
```

A strong AC translates mechanically downstream; the spec author has **no room to escape through
affordance-only assertions**.

### 3. Do not enter API and automation detail early

Do not expand here:

- API cases
- field coverage matrix
- automation mapping
- Playwright / HTTPRunner execution checklists

Those belong to `qa-execution-design` after development.

### 4. Test data strategy

Full rules in `references/catalog-management.md`; this section lists only the case-design hard rules.

**Source of truth**: the catalog at `tests/qa/test-data/seeds/catalog.json`. Every concrete value a case
cites (note id, title, likeCount, commentCount ...) must resolve to a seed declared in the catalog.

**Data origin label** (used later by field_matrix): each case's data belongs to one of three kinds:

- `catalog`: the default — the case references an existing seed key
- `setup-api`: a fixture the test injects itself through the API (not part of the catalog)
- `mock:boundary`: only boundaries a real API cannot trigger, such as 401, null or empty

At case-design you only label `catalog` vs `setup-api` / `mock:boundary`; the field_matrix comes later.

**Hard rules before writing a case**:

1. read the catalog first and see whether existing seeds suffice; if not, add a seed (`seedKey` plus a
   fallback real value) to `tests/qa/test-data/seeds/catalog.json` and then return to case design
2. **never invent concrete values** (note id, title, email, displayXxx ...) — every value must be
   traceable by machine to a field of a catalog seed key
3. the historical "phantom seed" anti-pattern (invented id ranges, invented people, invented emails) is forbidden

#### Seed references: seedKey only, never literal instances (canonical)

When a case needs concrete data, write **only the catalog `seedKey`** (e.g. `seed \`sample-active\``),
never the instance value (note id, title, email). The typed loader (`tests/e2e/seeds/loader.ts`, `seed(key)`)
resolves the instance for the current environment; `seedKey` is the stable identifier shared by
functional cases, Playwright and HTTPRunner (see [`../../references/catalog-management.md` §3.1](../../references/catalog-management.md)).

```markdown
Preconditions: on `/feed`; reference seed `sample-active` (published, likeable)
Steps: ... locate the note for seed `sample-active` in the feed ...
```

Rules:
- write only `seedKey`; **never** a literal instance value (`n001`, `n024` ...)
- **never** wrap instance values in the legacy `<!-- seed:key -->...<!-- /seed:key -->` markers — deprecated (nothing consumes them and they contradict "no literal instances")
- the `seedKey` must already be declared in `tests/e2e/seeds/requirements.ts` and the catalog file for that domain
- pure logic descriptions (e.g. "filter paid orders") reference no seed

#### When to reference a seedKey

- the preconditions column needs a certain kind of entity (e.g. a Paid+Fulfilled order)
- the steps column needs to search or locate one concrete entity (the loader resolves it for the environment)
- pure logic descriptions reference none

### 5. Every case carries a suggested execution owner

Values:

- `Playwright`
- `HTTPRunner`
- `Pytest`
- `Playwright + HTTPRunner`
- `Playwright + Pytest`
- `Manual`

It is a pre-development suggestion, not the post-development execution design.

### 6. Control cases follow §8.x, item by item (hard requirement)

`references/design/functional-cases.md §8.0`: every coverage item listed under §8.x → at least one
independent case; when an item says "each" or "N", produce N cases, one per enumerated value.

Scope (§8.1–§8.10 in full):

- inputs (§8.1)
- lists and tables (§8.2)
- tabs and views (§8.3) — "**how does the result set change after clicking a tab**" is a common gap; 4 active tabs → 4 cases
- buttons and CTAs (§8.4)
- selectors and checkboxes (§8.5) — enumerate checkbox five-state, radio three-state, date picker four-state, etc.
- high-risk operations (§8.6)
- exports (§8.7)
- filters (§8.8) — "**the options of each group**" must be enumerated, never "one value represents the group"
- search (§8.9) — one case per supported field
- field-driven display (§8.10) — empty / null / missing field need three separate cases (different semantics)

#### Anti-patterns (forbidden)

- four active tabs, one case "click Unfulfilled", claimed as covering §8.3 ③
- a filter group with five enum values, one tested, claimed as covering "the options of each group"
- checkbox five-state compressed into "checking behaves normally"
- merging several enumerated values under "logically isomorphic"

#### Why this exists

Derived from [`../../references/catalog-management.md` §0](../../references/catalog-management.md)
"the case design is the source of truth for assertions": every enum value is part of that truth.
Omitting one substitutes an implementation assumption for design — leaving a blind spot that stays
silent when a future enum value maps wrongly.

#### Unguardable items

When an item truly cannot be verified for technical or business reasons (e.g. a "Coming soon"
placeholder tab cannot be clicked, so §8.3 ③ does not apply while §8.3 ⑧ does), state it explicitly
under `## 风险与覆盖缺口`; **silently skipping is not allowed**.

`qa-design-review` enforces §8.x item by item — a missing coverage item forces a `Revise` verdict.

### 7. The boundary between case design and implementation (two-way isolation, hard requirement)

Case design is a pure product of PRD + catalog + design, and is **decoupled both ways** from the
implementation layer (code, specs, yaml).

- **Inbound** (§7.1): do not read frontend or backend code while writing cases; see [`../../references/design/functional-cases.md` §4.5](../../references/design/functional-cases.md)
- **Outbound** (§7.2): cases carry no implementation-layer information; see [`../../references/design/functional-cases.md` §4.4](../../references/design/functional-cases.md)

#### 7.1 Clean inbound (no code reading)

`qa-case-design` may read only: the PRD, design references, the historical knowledge base, catalog
seeds and the existing functional baseline.

**Never read**:

- frontend, backend or contract source code
- Playwright specs or HTTPRunner yaml
- RED/GREEN state of existing specs
- conclusions from code exploration such as "the BE does not implement X"

**Why**: cases that mirror code facts become a mirror of the current implementation and lose the
ability to find the gap between PRD and implementation.

#### 7.2 Clean outbound (no implementation-layer information)

**Core principle**: a case is the basis for testing, not a message board for implementation state.
Case rows (title, preconditions, steps, expected result) may contain only:

1. **PRD truth** (business rules, expected behavior, field semantics, display copy, including a `Coming soon` limitation the PRD states)
2. **catalog data state** (a `data_insufficient` note is legal)
3. **test-technique conventions** (four-layer assertions, seed markers, owner)
4. **design-input state** (an explicit `design missing` note)

Forbidden pollution words in case content:

```
- bug_sentinel            - RED today / GREEN today
- BE not implemented      - BE silently dropping
- BE to be completed      - BE missing field
- FE not rendered         - frontend_not_implemented
- backend_not_implemented - pending-qa-skip
- Coming soon -> bug_sentinel (compound)
- owner decided not to implement this round
- PR #N removed the dead param
- if the BE is not ready during testing
- once the FE lands
```

#### `Coming soon` vs `bug_sentinel`

| Label | Source | Belongs in a case |
|---|---|---|
| `Coming soon` | stated by the PRD | yes — it is the PRD's current truth |
| `bug_sentinel` | an execution-layer observation (implementation lags the PRD) | no — that is execution-stage state |

Test: search the PRD for that field's current state. If the PRD does not say `Coming soon`, the case
cannot say it either.

#### Where execution-state labels belong (**not** in functional documents)

Nothing under `tests/qa/functional/` — risk section included — carries execution state. It belongs to:

- the manifest produced by `qa-execution-design`
- the result and report artifacts of the execution stages (`qa-execution`, `qa-report`; step prompts under `flows/qa/step-prompts/`)
- the risk register or ADR

The functional risk section may only carry design-stage risk: missing design, catalog `data_insufficient`,
PRD-internal ambiguity, a `Coming soon` limitation stated by the PRD, historical ADR risk.

#### Quick anti-pattern check

- preconditions reading `Coming soon -> BE silently drops -> bug_sentinel`
- expected result reading "the case turns GREEN once the BE adds the field"
- a title reading "(BE not implemented) filter by X"
- a note reading "owner decided on 2026-04-17 not to implement this round"

### 8. Owner selection

#### `Playwright`

When the core assertions come from page rendering, interaction, page-level linkage, state changes,
cross-page navigation or user-visible layout and visual feedback.

#### `HTTPRunner`

When the core assertions come from data correctness, field values, enum mapping, aggregation results,
statistics definitions, nullable/fallback logic or permission and validation rules.

#### `Pytest`

When the assertions belong to the API layer but need Python (external services, polling imports,
custom fields) that YAML cannot express. It is a first-class API runner, not a fallback.

#### `Playwright + HTTPRunner`

When the case affects both user-visible results and data correctness.

#### `Manual`

Only for what cannot be automated now, has too little automation value or depends too heavily on the
environment. `Manual` is never the default.

## Output structure

1. baseline documents
2. inputs
3. review outcome
4. functional cases
5. risks and uncovered areas
6. maintenance note

## Output when updating existing cases

At minimum:

### Baseline documents

- document path
- current coverage
- scan result of related historical documents: what is covered, what needs `Update`, what needs `Add`

### Inputs

- PRD path
- design references path
- knowledge base path or reference

### Review outcome

- `Keep`
- `Update`
- `Add`

### Risks and uncovered areas

- new risks
- resolved risks
- what remains uncovered

### Maintenance note

- keep in the same document, or restructure / create a new one, with the reason

## Recommended case fields

- case id
- source
- scenario type
- title
- priority
- preconditions
- steps
- expected result
- suggested execution owner

When the team already has a fixed template, follow the repository's existing template first.

## Risks and uncovered areas requirements

This stage must explicitly record:

- which risks come from missing inputs
- which design detail cannot be verified yet
- which cross-domain knowledge is only weakly checked
- which scope is out of this round
- what must wait for development before execution design

Missing inputs, unreachable knowledge or an unfinalized design may never be swallowed silently.

## Performance-monitoring coverage

Authoritative rules: [`references/core/performance-monitoring.md`](../../references/core/performance-monitoring.md).
At design time this skill must:

- list the **user-visible pages** this feature touches (standalone routes and new tabs count)
- compare against `tests/performance/lighthouse/pages.<feature>.ts` and mark anything missing as "register during automation"
- backend endpoints enter HTTPRunner rt monitoring by default (≤ 700 ms), so no separate suggestion is needed here; exemptions (long polling, SSE, file download) must be called out in the case design

Soft constraint: the reviewer checks these two points in `qa-design-review`; missing them is reported but
does not block completion of case-design.

## Completion criteria

### Flow layer (five-step outputs)

- `tests/qa/functional/<domain>/00-main-flows.md` exists (Step 1)
- `tests/qa/functional/<domain>/00-prd-coverage.md` exists with no unreconciled `gap` (Step 4)
- every main flow has a matching E2E case under `### 1. 端到端主流程` (Steps 1 and 2 correspond one to one)
- every `01-<module>.md` carries the four H3 sections

### Content layer (per-case quality)

- PRD, design references and the knowledge base were checked
- related historical functional files were scanned and existing coverage stated
- the existing baseline was reused, or the reason for a new/restructured document is stated
- `Keep / Update / Add` classification is done
- cases are written (four-layer AC plus at least two failure preconditions; E2E cases also meet the E2E strengthening rules in [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1)
- risks and uncovered areas are written
- every case carries a suggested execution owner
- the page list and the Lighthouse registration delta are stated
- no API cases or automation mapping were produced early
- the output is ready for the requester to review

Once the documents are updated:

- `scripts/qa.sh complete <feature> case-design --artifact <path> [...]`

> Enhancement in this repository: after a successful `complete case-design`, a merged HTML case
> review is generated automatically (`scripts/gen-cases-report.py <feature>` →
> `tests/qa/reports/<feature>/<feature>-cases-review.html`). Generation failures only warn; they do not
> block the gate.

## Prohibited

- writing API cases under `tests/qa/functional/`
- writing automation mapping under `tests/qa/functional/`
- producing Playwright / HTTPRunner detail early
- ignoring the existing baseline
- creating a parallel document for no reason
- treating `Manual` as the default owner
- pretending coverage is sufficient while inputs are clearly missing
- skipping risks and uncovered areas
- **skipping any of the five hard steps**
- **reordering the four H3 sections**
- **treating "design pending" as a reason not to write a case** (write a skeleton plus a `设计输入：xxx` note)
- **writing an E2E composite case as a chain of atomic cases** (see [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1)

## Boundaries with other sub-skills

- `qa-gap-analysis`: finds gaps, ambiguities and historical risk between PRD, design and knowledge before design starts
- `qa-design-review`: reviews the cases, risks and uncovered areas produced here
- `qa-execution-design`: after development, adds API cases, the field matrix, automation mapping and execution checklists
- `qa-automation`: turns the reviewed execution design into Playwright and HTTPRunner
- `qa-execution`: runs the automation
- `qa-report`: produces the report and release verdict
