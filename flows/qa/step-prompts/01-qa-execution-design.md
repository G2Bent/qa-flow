# Step Prompt — qa-execution-design

Goal: produce the execution design for this feature's existing implementation, as the formal input to automation
and the real execution.

## Authoritative rules (not repeated here; on conflict these win)

- `.agents/skills/qa-skill/SKILL.md`: §QA Gate, §script entry points, §hard constraints (including the close-gate list), §default execution profiles.
- `.agents/skills/qa-skill/sub-skills/qa-execution-design/SKILL.md`: the execution design document structure, field matrix, automation mapping, manifest schema.
- `.agents/skills/qa-skill/references/catalog-management.md`: the catalog schema, `seed(key)` resolution, the three-layer assertion split, drift responsibilities.

## Required reading

1. this feature's PRD (`product/prds/`)
2. this feature's functional cases (`02-functional-cases.md`)
3. the real implementation in the repository
4. catalog truth: `tests/qa/test-data/seeds/catalog.json`
5. the seed discovery declarations and snapshot: `tests/e2e/seeds/requirements.ts`, `tests/e2e/seeds/current.json` (when present)
6. `tests/e2e/seeds/loader.ts`: confirm the fields available from `seed(key)` / `hasSeed(key)`

## Catalog versus live (the loader already falls back; do not run a merge script)

The resolution order in `tests/e2e/seeds/loader.ts` is fixed; **do not hand-edit `current.json` during design**:

| catalog has | current.json has | result of `seed(key)` |
|---|---|---|
| ✔ | ✔ or ✘ | use the catalog (deep-merged with `envs.<env>`) |
| ✘ | ✔ | use `current.json` |
| ✘ | ✘ | throws; conditional cases should guard with `hasSeed(key)` → `test.skip()` |

So design has only three jobs:

1. **confirm every key a case references exists in the catalog or in requirements**. A key that exists only in requirements must be registered in the report as "discovery-dependent".
2. **record drift**: a real-environment value differing from the catalog is a P0; write it into `result.md` and either fix the catalog (the implementation is right) or fix the implementation (the catalog is right).
3. **record real gaps**: a key neither side has → mark that case `data_insufficient: true`; when the cause is "the environment cannot seed it", mark `Blocked`.

> Do not record a gap as `Blocked` just because "the local service is not running": a key with a catalog value
> needs no real environment at all.

## Seed gaps, passed through

Mark them in the manifest per the rules, and **never mark a key the catalog already covers as `data_insufficient`**:

- **`data_insufficient_cases`**: mark the case `data_insufficient: true`, still assign an execution owner and automation, do not mark `Blocked`. The unreliable result flows through to the final report.
- **`environment_blocked_cases`**: mark the case `Blocked` with a stated reason.

## Process constraints for this step

1. use the `qa-execution-design` sub-skill.
2. output the `QA Gate` before any QA action.
3. `./scripts/qa.sh enter <feature> execution-design`
4. the execution design must verify the existing implementation; it may not redefine requirements or architecture at this stage.
5. deliverables:
   - the execution design document (`05-execution-design.md`)
   - `04-execution-manifest.json`: the field matrix (the wire level that takes over the behavior-level Layer 1/2 of the functional cases: operation name / input paths / response paths / status code / error body, keyed by case_id), the automation mapping, the profile plan, data and isolation, the assertion basis
   - each case's data origin label: `catalog` / `setup-api` / `mock:boundary`
6. `./scripts/qa.sh complete <feature> execution-design --artifact <doc> --manifest <manifest>`
7. write the artifact path, the main conclusions and any blocker into the step's `result.md`, including:
   - `catalog_sourced_cases`: the seed keys whose values come from the catalog, with their case ids
   - `discovery_dependent_cases`: the keys resolvable only through discovery, with their case ids
   - `still_unmatched`: the keys neither side has
   - `data_insufficient_cases` / `environment_blocked_cases`
