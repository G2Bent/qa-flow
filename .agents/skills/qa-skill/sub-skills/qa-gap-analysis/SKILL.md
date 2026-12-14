---
name: qa-gap-analysis
description: QA gap analysis. The first step before any case design: classify the requirement (product or technical — ask a human when unclear), record it under product/prds/ and number its clauses, then compare spec against implementation, design references and historical knowledge to produce the gap list, risks and open questions.
---

# QA gap analysis

The earliest stage of the flow. Before writing a single case, turn **the requirement itself** into a
traceable, numbered, decidable document, then find the gaps, ambiguities and historical risks between
spec and implementation.

## When to use it

- before QA steps in, to align requirement (PRD or technical proposal) with implementation and design
- to identify requirement detail that never landed in implementation or design
- to bring in historical risk for this requirement from the knowledge base
- to collect "unknowns" and "open questions" before case design starts

## Scope

Owns:

- **classifying the requirement and recording it** (`product/prds/`), turning it into numbered clauses
- comparing the requirement against implementation and design references, and naming what is missing, inconsistent or vague
- identifying interaction states, boundary rules and error handling the spec describes but the implementation ignores
- identifying behavior present in the implementation but absent from the spec (implicit behavior, common in technical requirements)
- using the historical knowledge base to surface known risks and defect patterns for similar features
- producing a gap list the requester can confirm

Does not own: writing cases (`qa-case-design`), preflight environment checks (`qa-skill`), reviewing cases (`qa-design-review`).

## Node entry

```bash
scripts/qa.sh enter <feature> gap-analysis
```

---

## Step zero: classify the requirement (ask when unsure, never guess)

There are only two kinds, and they run different comparison logic:

| Kind | Definition | Typical input | Baseline | Where it lands |
|---|---|---|---|---|
| **Product requirement** | describes what the user wants | PRD, requirement doc, user story, acceptance criteria | product intent + acceptance criteria | `product/prds/product/<feature>.md` |
| **Technical requirement** | describes what the system must become | technical proposal, ADR / RFC, API contract change, refactor, performance or security governance, dependency upgrade | technical spec + contract | `product/prds/technical/<feature>.md` |

Judge by **who raised it and what decides acceptance**, not by the document title:

- raised by PM / business / support / operations, accepted on "is the user happy" → product requirement
- raised by engineering / architecture / SRE / security, accepted on "does the system match the spec" → technical requirement
- mixed (e.g. "add analytics" with both product intent and technical constraints) → classify by **who sets the acceptance criteria**, and note the mixed part in the document

**When you cannot tell, ask — and ask all three things at once** (do not drip-feed over three rounds):

1. Was this raised by the product side or the technical side? Who accepts it?
2. Are there acceptance criteria? Who defines them?
3. Is the baseline the document, or the API contract / code?

Forbidden:

- guessing a kind and moving on
- writing both templates "to be safe"
- inferring from the presence of a PRD (technical requirements often have formal docs; product requirements often only have a ticket)

**The classification is a hard prerequisite**: no cases, no modeling, no next node before it is confirmed.
`scripts/qa.sh complete` verifies both the kind and where the requirement was recorded.

---

## Step one: record the requirement and number its clauses

Whatever arrives — a formal document, a ticket, meeting minutes, a chat log or a verbal description —
**record it first**, then analyse.

1. Create the file in the matching directory: `product/prds/{product|technical}/<feature-slug>.md`
2. Write the metadata header (`qa.sh` reads it; without it `complete` fails):

```md
- Requirement type: product        <- only product or technical
- Requirement source: <original link / ticket id / minutes / chat log>
- Recorded on: <YYYY-MM-DD>
- Baseline: <PRD section / API contract / design reference / code diff>
```

3. Keep the raw material verbatim for later reconciliation, and add a layer of **numbered clauses**. The
   prefixes are meaningful — the engine counts coverage and references by them:

   - product requirements use `AC-n` (acceptance criteria) or `US-n` (user story)
   - technical requirements use `SPEC-n`
   - process-style requirements may use `FLOW-x`, anything else `REQ-n`

Product requirement:

```
AC-01 submitting an expired coupon shows "coupon expired" on checkout and leaves the total unchanged
AC-02 a coupon stacks with the member discount, capped at 30% of the order total
```

Technical requirement:

```
SPEC-01 the status field of /orders may be empty; empty means "unknown" and renders as a grey tag
SPEC-02 list queries stay under 800ms p95, timeout at 3s, respond 504 with retry-after on timeout
```

A clause must be **decidable in one sentence**. "Supports coupons" is not a clause; "submitting an
expired coupon leaves the total unchanged and shows the expiry notice" is.

> With no formal requirement document, do not skip recording — write a **compiled draft** that states
> "this document was compiled by QA, it is not the original requirement", annotates every source and
> lists what is missing under open questions.

---

## Step two: compare (pick the template by kind)

### A. Product requirement: three comparison lines

**A1. Requirement → design references**, checking six dimensions:

1. **Feature coverage**: does every clause have a matching UI state or interaction description
2. **Boundary rules**: do maximum, minimum, disabled conditions and blocking rules map to a page state
3. **Error handling**: are error, empty and loading states designed
4. **Field semantics**: names, definitions and display formats consistent
5. **Flow consistency**: the described user path matches the interaction flow in the design
6. **Permissions and roles**: do permission rules surface as disabled / hidden / notice states

**A2. Design references → requirement** (reverse): things the design defines that the requirement never
authorized (hover/selected/disabled states, empty-state copy, default paging and sort, toast copy) are
marked "design addition" — defined on one side only.

**A3. Historical knowledge base**: search by domain / entity / capability for past defects in similar
features, known data-correctness risks, historical field anomalies and regression points — the risks
that bit us before and are missing from this requirement.

### B. Technical requirement: three comparison lines

**B1. Spec → implementation**: clause by clause against the code. The usual mismatches:

- the contract says nullable, the implementation treats it as required
- the doc says 3s timeout, the constant is 5s
- the error table defines six codes, the implementation throws four
- idempotency keys, retry policy and rate limits are documented but not implemented

**B2. Implementation → spec** (reverse): behavior in the code the spec never defines — fallback
defaults, implicit casts, swallowed exceptions, silent degradation, feature-flag branches. This is the
largest risk source for a technical requirement: **nobody defined it, so nobody tested it**.

**B3. Compatibility and regression surface**: who depends on this change?

- caller list (internal services / frontend / external integrations)
- data compatibility (does existing data satisfy the new constraints, is the migration reversible)
- protocol compatibility (fields added/removed/redefined, what happens to old clients)
- historical failure modes for this module from the knowledge base

**A technical requirement must state two risks explicitly** (in the risk section, never omitted):

1. "No product-side acceptance criteria; this round verifies the technical spec and contract only, not whether user expectations are met"
2. "The regression surface is derived from the diff and its callers, not a complete dependency analysis; implicit callers may be missing"

---

## Output format

Write the gap analysis to `tests/qa/<feature>/gap-analysis/` (`--artifact` points there). The section
levels are hard requirements: `Gap list` / `Risks` / `Open questions` must be **`##` headings**
(written as `###` the engine will not match them).

### Quality dimensions are decided here, not at report time

gap-analysis draws the boundary of the round, so **each quality dimension gets a decision in this
document** — not in the final report, and not by omission:

| Dimension | In scope means | Out of scope means |
| --- | --- | --- |
| functional behaviour | clauses exist and map to cases | the requirement does not exist — do not invent it |
| performance | a load scenario and thresholds go into the manifest | an `LH_OPT_OUT` reason, plus a `未覆盖维度` row in the final report |
| security | authentication / authorisation / injection cases exist | said explicitly, with an owner |
| cross-browser | `matrix.browsers` in the manifest, evidence in the report | name the engines dropped and why |
| i18n / locales | `matrix.locales`, fallback covered | name the locales dropped and why |
| mobile / responsive | a device profile in the matrix | say whether it is "no responsive design yet" or "not this round" |

A dimension nobody decided is the one that turns a green run into "we thought that was covered".
The report gate already refuses to close on a scope that excludes something without naming who
accepted it — this is the node where that answer is cheap to produce.

Rules for the two that are easiest to fake:
[`../../references/core/browser-and-locale-matrix.md`](../../references/core/browser-and-locale-matrix.md).

### Product version

```md
## Requirement metadata

- Requirement type: product
- Requirement source: product/prds/product/<feature>.md
- Recorded on: <YYYY-MM-DD>
- Baseline: <PRD version / design version>

## Gap list

### 1. Defined in the requirement, missing from the design
| ID | Source (clause) | What | Impact | Suggested handling |

### 2. Present in the design, no rule in the requirement
| ID | Source (design element) | What | Current assumption | Needs confirmation |

### 3. Requirement and design disagree
| ID | Requirement | Design | Difference | Which one should win |

### 4. Risks found in the historical knowledge base
| ID | Historical source | Risk | Covered this round | Suggested handling |

## Risks

### Coverage gaps
- <what this round does not cover and why; "none" alone is forbidden>

### Historical risks not covered
- <...>

## Open questions

- for the PM: <...>
- for design: <...>
- for engineering: <...>

## Impact on case design

- ready to write: <AC-xx...>
- wait for confirmation: <...>
- treat as test assumptions: <...>
```

### Technical version

```md
## Requirement metadata

- Requirement type: technical
- Requirement source: product/prds/technical/<feature>.md
- Recorded on: <YYYY-MM-DD>
- Baseline: <API contract / technical proposal / code diff>

## Gap list

### 1. Defined in the spec, missing from the implementation
| ID | Spec source (clause) | Required | Actual implementation | Impact | Suggested handling |

### 2. Present in the implementation, undefined in the spec (implicit behavior)
| ID | Code location | Actual behavior | Why the risk is high | Suggestion (amend spec / add test / change code) |

### 3. Spec and implementation disagree (highest priority)
| ID | Spec says | Code does | Difference | Which one should win | Suggested handling |

## Risks

- Risk 1: no product-side acceptance criteria; this round verifies the technical spec and contract only
- Risk 2: the regression surface is derived from the diff and callers, not a complete dependency analysis
- Compatibility gaps: <dependents / existing data / old clients>

### Compatibility and regression surface
| ID | Dependent | What it depends on | Impact of this change | Regression to run |

## Open questions

- for engineering: <...>
- for architecture / SRE: <...>

## Impact on case design

- ready to write: <SPEC-xx...>
- wait for confirmation: <...>
```

## Completion criteria

`complete` only passes when all of these hold:

- [ ] **the requirement kind is confirmed** (the requester answered; not inferred) and matches the directory
- [ ] the requirement is recorded under `product/prds/{product|technical}/<feature>.md` with all four metadata fields
- [ ] clauses are numbered and each is decidable in one sentence
- [ ] every comparison line for that kind ran (three for product / three for technical)
- [ ] gap list, risks and open questions are all present
- [ ] a technical requirement states its two risks explicitly
- [ ] the gap list was shown to the requester

Then:

```bash
scripts/qa.sh complete <feature> gap-analysis --artifact tests/qa/<feature>/gap-analysis/<name>.md
```

`complete` verifies: the three sections exist, the requirement type is legal, and the requirement
source points at a real file inside the matching subdirectory. Any failure is refused.

## What comes next

Enter `qa-case-design`. Handling of open items:

- items that need confirmation before cases: wait for the answer, do not write first and repair later
- items treated as test assumptions: mark the assumption and its source clause inside the case
