# AGENTS.md — integration guide for AI coding agents (Codex / Claude Code / others)

This repository is a **portable, AI-native QA flow framework**. It turns the chain
"requirement → gap analysis → test points → case design → review → execution design →
automation → execution → report → close" into a flow with a **state machine, close gates and
artifact contracts**, so an agent can run it end to end instead of improvising each time.

All QA work you (the agent) do in this repo goes through exactly one entry point:

```
.agents/skills/qa-skill/SKILL.md
```

**Read it in full before starting any QA task**, then follow its dispatch to the sub-skill and
references you need. Do not work from memory or from a flow copied from somewhere else.

## 1. Three rules you cannot break

1. **State is advanced by the tool, not by you.** Entering or completing a node must go through
   `scripts/qa.sh enter|complete`. That is what writes `tests/qa/workflows/<feature>.json` and
   validates the artifacts. Writing those files yourself means the flow never happened.
2. **Artifacts come from generators, not from your hands.** The HTML execution report may only be
   derived from `result.md` by `scripts/qa-html-report.py`; hand-written HTML is rejected by
   `[CLOSE-GATE-12]`, which compares the sha256 of `result.md` embedded in the report.
3. **When a gate fails, go back and fix the artifact — never bypass.** `scripts/qa.sh can-close
   <feature>` lists every unmet item. Return to the owning node and repair it. Do not edit the gate
   scripts, do not fake `UPLOAD_BLOCKED`, do not downgrade `strict` to `warn-only`.

## 2. Ten nodes and their artifact contracts

| # | Node | Key artifacts | What you do |
|---|---|---|---|
| 1 | `gap-analysis` | requirement recorded + gap analysis doc | **Classify the requirement first** (product vs technical; ask the human if unclear), record it under `product/prds/{product,technical}/<feature>.md`, split it into numbered clauses (`AC-n` / `SPEC-n`), then produce the gap list |
| 2 | `test-points` | `00-test-points.yaml` | Model controls / effect_chains / events / invariants; `derive-obligations` must yield more than zero obligations |
| 3 | `case-design` | functional case doc | Cases reference clause ids and cover every obligation or carry an explicit waiver; completing it requires `--author <your id>` (`QA_AUTHOR` works too), otherwise the later review cannot prove a different person reviewed |
| 4 | `case-review-design` | review doc + `--reviewer` + `--decision` | **A different person must review**: the reviewer cannot be the case-design author; every checklist row carries an evidence pointer; zero findings require stating the scope you searched (see `assets/case-review-template.md`) |
| 5 | `development` | placeholder node | Only records "in development"; no interface or automation design here |
| 6 | `execution-design` | execution design + `--manifest` | Map cases onto API / UI automation, stating data and preconditions; `--author` is required here too |
| 7 | `case-review-execution` | review doc + `--reviewer` + `--decision` | Review whether the mapping drops cases and whether assertions hit the declared fields; the same three checks (different person, evidence, zero-finding rationale) apply |
| 8 | `automation` | automation code + `--manifest` | Write the files for the runners declared in `qa.runners.yaml` (default: Playwright / HTTPRunner / pytest); assertion strength and evidence payloads must pass the linters |
| 9 | `execution` | `result.md` + visual HTML | Actually run, record case by case, screenshot failures, and link the published report back into the report |
| 10 | `report` | final QA report | Summarize the verdict, risks and leftovers, then hand it to `can-close` |

`qa.sh` also carries supporting commands (see `scripts/qa.sh help`):

- `status` / `route` / `profile` / `rerun-failed`: inspect state, see what is legal next, inspect the execution profile;
- `lint-manifest <path>`: **validates a manifest without advancing the state machine**. Run it after
  every edit while writing a manifest — it is two orders of magnitude faster than a full
  `complete`; field spec in `docs/MANIFEST.md`.

## 2.1 The three `00-` meta files every feature directory must have

Gates do not read your mind, they read these files. Miss one and they turn red, sometimes without
a friendly message:

| File | Who reads it | What happens if missing |
| --- | --- | --- |
| `00-<name>.md` (clause registry) | G1 clause coverage | nothing to count — coverage cannot be computed |
| `qa.runners.yaml` | every automation gate, G5/G6, `doctor` | an undeclared execution owner or a file matching no declared runner glob blocks |
| `00-test-points.yaml` | test-points node + obligation reconciliation | zero obligations derived, node does not pass |
| `00-baseline-probes.yaml` | behavior snapshot taken after case-review-design | missing probe declarations / missing pre-development snapshot |

Clause registry only recognizes the `AC` / `US` / `FLOW` / `REQ` / `SPEC` prefixes. The
"对应用户故事" column of the case table must carry both the clause id and the `OBL-` obligation id.

The case table must have **10 columns**, and `场景类型` accepts only `正向流程 / 逆向流程 / 边界场景 /
业务错误`. Get either wrong and rows are silently dropped or the gate turns red.

Templates live in `assets/`; a worked example lives in `tests/qa/functional/demo-checkout/`
(the first six nodes were really run, so it can be compared line by line).

## 3. Profile semantics

- `quick`: fast feedback only, **never satisfies the close gate**;
- `full`: the default execution profile (HTTPRunner → Playwright → Lighthouse); closing requires it;
- `release`: full plus the mandatory manual release checklist.

## 3.1 Preflight

**Run `./scripts/qa.sh doctor --for <design|automation|execution>` before starting.** If required
items are missing, report what is missing and the command that fixes it, then ask the user whether to
run `--install` — and only continue after they confirm. Do not discover missing pieces halfway
through; that is the most common reason people abandon this flow.

`qa.sh` picks its own interpreter (`QA_PYTHON` > `.venv` > system `python3`), so creating a venv is
enough — no `source` step. `test-points` and `baseline` parse YAML; without PyYAML they fail with
ImportError, and on macOS the system Python cannot install it, which is why `doctor` builds a venv.

## 4. Configuration

Everything external goes through environment variables, written once in `qa.env`
(`cp qa.env.example qa.env`, fill it in — it is gitignored). `scripts/qa.sh` loads it on start;
e2e and Lighthouse read `process.env` directly, so one file serves both. In CI, inject the same
variables as environment variables — no `qa.env` file needed.

## 5. Directory responsibilities

```
.agents/skills/qa-skill/   rule layer: top-level controller + 9 sub-skills + reference contracts
flows/qa/                  orchestration layer: per-node step prompts (the only entry is scripts/qa.sh)
assets/                    template layer: skeletons and runnable examples for clause registry / gap analysis /
                           test points / case table / manifest
scripts/                   engine layer: qa.sh (state machine, gates), report generators, linters
tests/{qa,integration,e2e,performance}/   artifact layer: cases, API tests, UI automation, load tests
knowledge/spec/            specification knowledge about the system under test (persistent, not an artifact)
product/prds/              where requirements start: product/ for product requirements, technical/ for technical ones
design/                    design references and UX notes
```

## 6. When you are changing this repository itself

- `scripts/` and `.agents/skills/` are the **engine**: changes must benefit every feature; do not add a
  special-case branch for one feature;
- adding a gate means three things together: a `[CLOSE-GATE-N]` in `qa.sh`, the rule written in
  `tests/qa/_FLOW-GATES-GUIDE.md`, and the contract in `references`. Two out of three is not a gate;
- never commit `qa.env`, `.env.local`, binary artifacts under `tests/qa/reports/**`, `node_modules`,
  or `playwright-report`.

## 7. Reporting to the user

Verdict first: pass / fail, the one-line reason, then uncovered areas and risks. Do not substitute
"done" or "handled" for evidence; every claim must point at a concrete artifact (case id, log,
screenshot, report section).
