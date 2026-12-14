## Baseline documents

- Document path:
- Current coverage:

## Inputs

- PRD:
- Design references / design doc:
- Historical knowledge base:
- Gap analysis result (if any):

## Test scope

- Requirement or bug background:
- Blast radius:
- Key risks:

## Review outcome

- `Keep`:
- `Update`:
- `Add`:

## Traceability matrix

| Requirement / rule | Test point | Priority |
| --- | --- | --- |

## Test assumptions

- Only when the PRD, design references, knowledge base or existing docs leave it open:

## Functional test cases

| Case ID | Clause / obligation | Scenario | Title | Priority | Module | Preconditions | Steps | Expected result | Execution owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

Writing rules:

- `Case ID`: unique
- `Clause / obligation`: a `US-xx` id or a rule id; when no user story exists, name the requirement source
- `Scenario`: only `happy path / negative path / boundary / business error`
- `Title`: one sentence describing a user-observable behavior or the defect being checked
- `Priority`: `P0 / P1 / P2` at minimum
- `Module`: `<level-1 module> / <level-2 module>`
- `Preconditions`: data, environment, role, filter state
- `Steps`: in order; use `1. 2. 3.` inside one cell when needed
- `Expected result`: the observable page, data or business outcome. For query, search, filter, detail, list and report requirements, prefer business outcomes and key fields such as `id`, `title`, status, `likeCount`, `commentCount`; never settle for "the page renders" or "a list appears"
- `Execution owner`: one of
  - `Playwright`
  - `HTTPRunner`
  - `Pytest`
  - `Playwright + HTTPRunner`
  - `Playwright + Pytest`
  - `Manual`
- This owner is a pre-development design hint; it is not the final automation mapping

## Control and field reminders

- Tabs / views:
  - default selection
  - result set after switching
  - whether page, filters, search and sort reset after switching
- Buttons / CTA:
  - click, cancel, double click, loading, disabled, copy change
- Selectors / checkboxes:
  - single select, invert, select all, clear all, reset
- Fields that drive the display:
  - normal value, empty value, `null`, missing field, empty array, fallback copy

## Risks and coverage gaps

-

## Not covered

-

## Maintenance note

- Keep in the same document / restructure / start a new one:
- Why:

## Points for the requester to confirm

-
