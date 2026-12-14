# QA Preflight

Complete the preflight before any test design, automation mapping or execution.

## Must-check items

### Inputs and materials

- is the PRD, requirement description or acceptance criteria of this feature locatable
- are the design references, UX notes or page-state notes of this feature locatable
- are the frontend design, implementation notes or related change files locatable
- are the backend design, contract notes, implementation notes or related change files locatable
- are existing QA documents, E2E, API automation or execution-profile conventions locatable

### Test subject

- can you tell whether this is a page, API or mixed requirement
- can you identify the main flow, key boundaries, error handling and data-correctness risk
- does the bug fix state its affected scope and regression points

### Environment and tools

- is the page environment reachable
- is the API environment reachable
- can Playwright run
- can HTTPRunner run

### Test data

- does the catalog `tests/qa/test-data/seeds/catalog.json` exist (the data source of truth, see `references/catalog-management.md`)
- does the catalog cover the seed keys and fields this feature needs (if not, add them at test-data planning or case design)
- does a live-verification snapshot exist (`tests/e2e/seeds/current.json`, produced by `tests/e2e/seeds/discover.ts`, used for drift detection only)
- is there any catalog ↔ live drift (any drift counts as P0)
- is main-flow data available
- is exception-flow and boundary data available
- are specific accounts, merchants, projects, orders or other business entities missing

## Result levels

Only three conclusions are allowed:

1. all clear: enter the full workflow
2. partly missing: enter degraded mode and state the skipped items explicitly
3. critically missing: stop, and report the gaps and blocking reasons first

## Suggested output

```md
## Preflight Check

- Input documents: pass / missing
- Design references: pass / missing
- Frontend and backend materials: pass / missing
- Existing QA baseline: pass / missing
- Page environment: pass / missing
- API environment: pass / missing
- Catalog `<domain>.json`: pass / missing / partially covering
- Live verification snapshot: pass / missing (drift detection only)
- Catalog ↔ live drift: none / present (list the seed keys)
- Test data: pass / missing
- Automation tools: pass / missing

Verdict: full execution / degraded execution / blocked
```
