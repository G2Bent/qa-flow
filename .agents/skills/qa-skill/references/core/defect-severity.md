# Defect severity

Severity decides the test conclusion and the release gate. It is not a substitute for root-cause analysis.

## Suggested levels

- `High`
  - blocks a main flow
  - prevents a real user from completing a key task
  - causes core data, aggregation or permission errors
  - makes the automation main path fail

- `Medium`
  - does not block a main flow, but affects an important branch
  - page or API behavior contradicts the rules
  - carries a clear experience or regression risk

- `Low`
  - does not affect a main flow
  - an alternative path exists
  - local display, copy or edge-interaction issue

## Usage principles

- a data-correctness issue is at least `Medium`, and goes up to `High` when it affects reporting or a primary decision chain
- permission, API-contract and main-flow failures are handled as `High` first
- when a defect level contradicts the release conclusion, the reason must be stated
