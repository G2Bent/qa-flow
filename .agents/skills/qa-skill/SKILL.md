---
name: qa-skill
description: Use when a task needs QA workflow control, including scope judgment, QA Gate output, sub-skill routing, automation planning, execution, or release validation.
---

# QA controller

This skill is the control entry point for the QA workflow. It only owns:

- Preflight
- QA Gate
- node routing
- script entry constraints

Do not expand functional cases, API cases, automation mapping, execution detail or report templates here. Those belong to the corresponding sub-skill.

## Core principles

1. The only design baseline is the complete test baseline
2. A smoke baseline is no longer a design or completion standard
3. `quick / full / release` are execution profiles only
4. The default execution profile is `full`
5. Every prioritized functional case must have an execution owner
6. `quick` can never justify a close gate

## Sub-skill map

| Sub-skill | Responsibility | SKILL.md path |
| --- | --- | --- |
| `qa-gap-analysis` | Diff analysis across PRD, design and the historical knowledge base | `sub-skills/qa-gap-analysis/SKILL.md` |
| `qa-case-design` | Pre-development complete functional cases, risks and known gaps | `sub-skills/qa-case-design/SKILL.md` |
| `qa-design-review` | Pre-development review of functional case design | `sub-skills/qa-design-review/SKILL.md` |
| `qa-execution-review` | Post-development review of execution design | `sub-skills/qa-execution-review/SKILL.md` |
| `qa-execution-design` | Post-development execution design, field matrix, automation mapping and profile plan | `sub-skills/qa-execution-design/SKILL.md` |
| `qa-automation` | Turn the execution design into automation files for the declared runners (default: Playwright specs, HTTPRunner YAML) | `sub-skills/qa-automation/SKILL.md` |
| `qa-execution` | Run the declared runners per profile and collect results | `sub-skills/qa-execution/SKILL.md` |
| `qa-report` | Consolidate results, blockers and release recommendation | `sub-skills/qa-report/SKILL.md` |

## Default workflow

The default QA workflow in this repository is:

`qa-gap-analysis -> qa-case-design -> qa-design-review -> development -> qa-execution-design -> qa-execution-review -> qa-automation -> qa-execution -> qa-report`

Rules:

- functional QA design happens before development
- execution design happens after development
- automation frameworks are **declared, not assumed**: `qa.runners.yaml` at the repository root lists the runners this project uses (name, layer `ui|api`, `artifact_globs`, `run_cmd`, `rerun_cmd`, optional `checks` / `doctor`). Gates read that declaration; a project running Selenium + a home-made requests runner declares those two, and no Playwright/HTTPRunner gate fires. When the file is absent, the built-in default (Playwright, HTTPRunner, pytest) applies; see `docs/RUNNERS.md`
- an execution owner in the case table / manifest must name a declared runner (or `Manual`); an undeclared owner blocks with the list of declared names

### About the `development` node

`STATE_NODES` inside `scripts/qa.sh` carries a `development` placeholder. It only expresses "the development window between a passing case-review-design and the start of execution-design"; **it is not an artifact node of the QA workflow**, therefore:

- it has no sub-skill and no step prompt
- it is not in `COMPLETABLE_NODES` and cannot be ended with `scripts/qa.sh complete`
- its only forward move is `scripts/qa.sh enter <feature> execution-design` straight from `development` — the script has a dedicated transition branch for this
- do not treat it as "a QA sub-node of the development phase" and give it artifacts or reviews

If `status` / `route` reports `development` as the current node, the only legal action is to enter `execution-design`.

## Execution profiles

- `quick`
  - explicit opt-in
  - fast feedback during development only
- `full`
  - default profile
  - the standard yardstick after development completes
- `release`
  - `full` plus required manual checks

When no profile is specified, `full` applies.

## Preflight

Before any QA action, confirm:

1. Current change surface
   - frontend
   - backend
   - both
   - docs / knowledge base only
2. Current stage
   - pre-development
   - post-development
   - automation authoring
   - automation execution
   - report closure
3. Whether the inputs exist
   - PRD
   - design references / design doc
   - historical knowledge base
   - existing functional baseline
   - actual implementation (when post-development)
4. Whether system-level specification knowledge is needed: read `knowledge/spec/index.md` when present. It is the long-lived picture of the system, not an artifact of this feature.

If Preflight is missing critical inputs, state the blocker first and then decide whether to continue.

If a task depends on test-environment accounts, shops, `app-key` or other integration material, look in `tests/qa/test-data/` first.

That directory is the shared index of test-environment material for QA and development; it must not hold plaintext credentials. Usage rules are in `tests/qa/test-data/README.md`.

The source of truth for test data (notes, comments, accounts and other business entities) is the catalog at `tests/qa/test-data/seeds/catalog.json`, documented in `references/catalog-management.md`. Functional cases, Playwright specs and API cases all consume that one catalog; seed discovery (`tests/e2e/seeds/discover.ts`) only finds data in a real environment and checks whether the catalog still holds — it is not a data source.

> Data seeding is not a separate node: the declaration lands in `execution-design`, the implementation and consumption land in `automation`. The three strategies are in `docs/INTEGRATION.md`.

## QA Gate

Before entering any QA node, output a `QA Gate` containing at least:

- `Preflight`
- `Review gate`
- `Execution gate`
- `Release gate`

and state explicitly:

- the current scope
- the current stage
- that the default execution profile is `full`
- that running only `quick` is explicitly not a completion basis

Until the `QA Gate` is given, do not run Playwright, HTTPRunner or any other test execution.

## Script entry points

The fixed entry point for the QA workflow is:

- `scripts/qa.sh`

When entering any QA node, always follow this order:

1. output the `QA Gate` in the conversation
2. then run:
   - `scripts/qa.sh enter <feature> <node> [--frontend] [--backend]`

Once the node's artifacts are complete, run:

- `scripts/qa.sh complete <feature> <node> --artifact <path> [...]`

To resume after an interruption:

- `scripts/qa.sh status <feature>`

To see which transitions are legal now:

- `scripts/qa.sh route <feature>`

To inspect the default profile and close gate requirements:

- `scripts/qa.sh profile <feature>`

Before describing the whole task as "done", you must also run:

- `scripts/qa.sh can-close <feature>`

The only authoritative workflow state is what `scripts/qa.sh` writes into `tests/qa/workflows/*.json`.
The only authoritative coverage facts come from the machine-readable manifest produced by execution-design.

## Routing rules

- ambiguity, conflict or coverage doubt between PRD, design and history → `qa-gap-analysis`
- pre-development QA design stage → `qa-case-design`
- pre-development design artifacts produced → `qa-design-review`
- after development, turning functional design into execution design → `qa-execution-design`
- execution design artifacts produced → `qa-execution-review`
- execution design reviewed and automation ready to be built → `qa-automation`
- automation assets ready and tests need to run → `qa-execution`
- results available and the QA verdict needs closing → `qa-report`

## Hard constraints

General rules:

- The first step of `gap-analysis` is confirming the **requirement type** (product / technical). If you cannot tell, ask the requester once — "who raised it, who accepts it, what is the source of truth" — **never guess**, and never write two versions of the same document
- Whatever the requester hands over — a PRD, a ticket, meeting minutes or a verbal description — it must first be recorded under `product/prds/{product|technical}/<feature>.md` before any diff analysis; a `complete` whose requirement source cannot be resolved to a real file is rejected
- Every prioritized functional case must have an execution owner
- Every key field must appear in `field_matrix`
- Every `must_automate` item must land or be explicitly blocked
- `quick` must never be described as "full verification"

The complete gate list behind `scripts/qa.sh can-close <feature>` (one-to-one with the script's `close_gate_errors`):

1. `current_node` must be `report` or `done`
2. the `report` node must be `done`
3. all of these must be `done`: `case-design` / `case-review-design` / `execution-design` / `case-review-execution` / `automation` / `execution` / `report`
4. `manifest_path` must exist, point at a real file and parse into a structured object
5. the manifest passes `validate_manifest` (validity of `functional_cases` / `api_cases` / `field_matrix` / `automation_files` / `scope`, HTTPRunner teststep coverage, HTTPRunner `body.*` assertion depth, Playwright R0/R1/R2/R4 gates)
6. `last_execution_profile` must be `full` or `release`
7. the `execution` artifacts pass `validate_execution_report` (presence of `## 执行 Profile`, `## 测试执行结果`)
8. the `report` artifacts pass `validate_final_report` (presence of `## 测试范围`, `## 执行 Profile`, `## 覆盖摘要`, `## 测试执行结果`, `## 发布结论`, the assertion-strength lint summary, and — when the scope excludes anything — a `## 未覆盖维度` table with a named risk owner and re-test trigger per dimension)
9. **assertion-strength lint** ([CLOSE-GATE-09]): runs `scripts/lint-spec-assertions.ts` against the baseline. Rules live in [`references/core/assertion-strength.md`](references/core/assertion-strength.md) §4 — only three minimal red lines (F1 vacuous constant / F2 empty catch swallowing network assertions / F12 fewer than 2 expects). Higher assertion quality is protected upstream by the four-layer AC conventions. Behaviour is controlled by `references/core/assertion-strength-config.yaml`:
   - `warn-only` (default): never blocks the close gate, only surfaces violations
   - `strict`: any **new** error against the baseline → close gate refused
   - `off`: skipped entirely (emergency only)
10. **HTTPRunner rt assertion lint** ([CLOSE-GATE-10]): runs `scripts/lint-httprunner-rt.py`. Rules live in [`references/core/performance-monitoring.md`](references/core/performance-monitoring.md) §2/§5 — every step under `tests/integration/**/*.yaml` must carry a `${rt($response)}` assertion or a `# rt-exempt: <reason>` marker. **Always strict**; there is no warn-only mode, because performance monitoring is not opt-in.
11. **Lighthouse performance coverage** ([CLOSE-GATE-11]): rules live in [`references/core/performance-monitoring.md`](references/core/performance-monitoring.md) §3.3/§4:
    - if `tests/performance/lighthouse/pages.<feature>.ts` exists → the feature's execution report must contain a `## §Lighthouse` section (grep signal)
    - if it does not exist → the report must carry a `LH_OPT_OUT: <reason>` marker, otherwise the feature owner has to register at least one user-visible page in `pages.<feature>.ts`
12. **visual HTML report** ([CLOSE-GATE-12]): contract in [`sub-skills/qa-execution/references/html-report.md`](sub-skills/qa-execution/references/html-report.md). The execution `result.md` must link back to the `<feature>-full-qa-report-<date>.html` produced by the generator (the gate validates exactly the linked file, not any file in the directory), and the embedded `qa-source-sha256` fingerprint must match a fresh hash of the current `result.md` (a reused same-named HTML or an edit after generation both get blocked), and:
    - the report must not contain the generator's orange "条数对账不一致" warning (reconciliation of failures / skipped detail / rt list against execution counts, including whole-section absence and rt internal contradictions)
    - the report must not contain a "no screenshot" placeholder (every end-to-end failure is matched to a screenshot by case id)
    - `result.md` carries the URL of the published report **whose file name matches the linked report** (a link from an earlier round counts as stale and is blocked), or an explicit `UPLOAD_BLOCKED: <reason>` marker. Publishing is controlled by `qa.env`: `QA_REPORT_UPLOAD=required|optional|off` (default `optional`) and `QA_REPORT_URL_RE=<regex>` (default `https?://\S+\.html`)
13. **manual release checklist** ([CLOSE-GATE-13]): applies only when `last_execution_profile` is `release`.
    The report must contain a `## 人工发布检查` section with at least three entries, each with a recognizable verdict (pass / fail / confirmed / not applicable) and evidence (who and when / ticket id / screenshot). Choosing `release` and checking nothing extra is just `full` wearing a different name.
14. **load-test results** ([CLOSE-GATE-14]): applies only when the manifest carries a `performance` block. Contract in [`docs/PERFORMANCE.md`](../../../docs/PERFORMANCE.md).
    Each declared scenario needs `tests/qa/reports/<feature>/perf/<scenario>.json` with all metrics present (p50/p95/p99, error rate, rps), `type` matching the declaration, `p95` / `error_rate` / `rps` within thresholds, `verdict=pass` and `duration_s ≥ 5`;
    the final report must contain a `## 性能结果` section. With `status=opt_out`, only a non-empty reason is required.
    Nothing is declared → nothing triggers: load testing needs a real environment and a time window, so it cannot be on by default.

When any check fails, `can-close` exits `FAIL` and lists the unmet items one by one. Go back to the owning node and repair them — do not bypass.

## Prohibited

When executing this skill, do not:

- skip the `QA Gate`
- jump from functional design straight to automation execution
- design API tests or automation mapping before development
- re-decide automation ownership during `qa-automation`
- leave API cases as documents only
- describe a task as "done" when only `quick` ran
