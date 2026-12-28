<p align="center">
  <img src="assets/qa-flow-cover.jpg" alt="qa-flow" width="760">
</p>

# qa-flow

[English](README.md) · [简体中文](README.zh-CN.md)

A portable QA workflow for coding agents — Claude Code, Codex, or anything that can run shell commands.

Ten gated nodes, one state file, artifact contracts, fourteen close-gates. The agent cannot skip a node,
cannot fake an artifact, and cannot call a feature "done" while something is still unverified.

Two examples ship with the repo, so you can see exactly what each node must produce and what the gates reject:

| Example | What it is | Start here if you want to… |
|---|---|---|
| [`examples/rednote-lite`](examples/rednote-lite) | A runnable XHS-style site (Express + React + TS). All ten nodes completed, close-gate **passed**, 23 cases fully automated and green | see the workflow applied to a real running site |
| `demo-checkout` | A static example (one spec + one artifact set). Stops at `case-review-execution` **by design** | learn the artifact formats and gate error messages in five minutes |

## Why this exists

Asking a model to "do QA" usually fails in three ways that have nothing to do with writing test cases:

| Failure | What it looks like |
|---|---|
| **Drift** | Cases designed before requirements are settled, then the order flips next time — results are not comparable |
| **Missing evidence** | The report says "verified", but nobody can point to the assertion, the screenshot, or the run |
| **Gates on paper** | Everything is "green", except the API never ran, performance was never measured, failures were skipped |

qa-flow answers with three mechanisms: **a state machine that enforces order**, **artifact contracts that enforce
evidence**, and **13 close-gates that enforce closure**.

## The flow

```
gap-analysis → test-points → case-design → case-review-design → development
   → execution-design → case-review-execution → automation → execution → report → done
```

Each node is advanced with `scripts/qa.sh enter|complete`. Completion validates that the artifact exists and
actually satisfies its contract. Skipping a node, faking an artifact, or routing around a gate is rejected.

| Phase | What happens |
|---|---|
| Before development | Classify the requirement (product / technical — ask a human when it is unclear) → land it in `product/prds/` and number the clauses → write the test points and derive obligations → design cases, align them in a design review |
| After development | Map cases to API/UI automation, write the code, actually run it, produce the report, close the feature |

Three execution profiles: `quick` (fast feedback, cannot close a feature), `full` (default), `release`
(`full` plus a mandatory human sign-off section — see close-gate 13).

## Reviews are machine-checked

"The reviewer looked at it and it's fine" is not reviewable. Both review nodes are enforced by three constraints
that a script can re-check in a second (`check-review`):

| Constraint | What it blocks |
|---|---|
| **Different person**: `--reviewer` is required and must differ from the author of the reviewed node | Self-review, where the conclusion is guaranteed to match the output |
| **Evidence pointers**: every checklist row carries `file:line`, a `TC-xxx` / `OBL-xxx` id, or `cmd: <rerunnable command>` | "Confirmed / compliant" empty assertions |
| **Zero findings must be justified**: claiming zero findings requires at least three verifiable checks | Zero findings used as a way of saying "no risk this round" |

Author identity is recorded when `case-design` / `execution-design` completes (`--author` or `QA_AUTHOR`);
without it, a later review cannot prove the person changed. Template: [`assets/case-review-template.md`](assets/case-review-template.md).

## What "done" means: 13 close-gates

`./scripts/qa.sh can-close <feature>` evaluates them one by one and tells you which node to return to.

| Gates | Subject |
|---|---|
| G1–G3 | Clause numbering completeness; every derived obligation covered; evidence signals (each verdict carries a payload, not just `PASS` + an id) |
| G4–G6 | Case traceability; assertion field matrix; API evidence |
| G7–G8 | Assertion strength (no `toBeTruthy`-style placeholders); negative controls prove a failure can actually go red |
| G9–G10 | Assertion strength only decreases against the baseline, never increases; every HTTPRunner step carries a `${rt($response)}` performance assertion |
| G11 | Lighthouse coverage: either `pages.<feature>.ts` or an explicit `LH_OPT_OUT` |
| G12 | Visual HTML report: generated, fingerprinted against `result.md`, three-way count reconciliation, failure screenshots, publish link |
| G13 | `## 人工发布检查` (human release checklist) when the profile is `release`: at least 3 items, each with a conclusion and evidence |
| G14 | Load results when the manifest declares `performance`: one JSON per scenario, p95 / error rate / rps within thresholds, plus a `## 性能结果` section in the final report |

Report structure is checked too. The final report must carry `Test scope`, `Execution profile`, `Coverage summary`,
`Test results`, `Release verdict` and the assertion-strength lint summary — and as soon as the scope excludes anything,
an `Unverified dimensions` table naming, per excluded quality dimension, why it was not verified, what a defect there
would leak, **who accepted the risk** and what would force a re-test. A narrowed scope never renders as a full pass;
`can-close` fails the report instead.

Full rules: `tests/qa/_FLOW-GATES-GUIDE.md` and `.agents/skills/qa-skill/references/`.

### Browser and locale matrices

Two dimensions that are cheap to claim and expensive to fake. Both are declared once, in `qa.env`:

```bash
QA_BROWSERS=chromium,firefox,webkit   # one Playwright project per entry; msedge / chrome drive the installed build
QA_LOCALES=zh-CN,en-US                # each entry is a run axis
QA_DEFAULT_LOCALE=zh-CN               # pinned on every context so the suite never inherits the machine's locale
```

`playwright.config.ts` turns that into projects, so the same case runs on every engine instead of being
copy-pasted per browser. The manifest records the same thing in `matrix`, and the close gate refuses a
report that declares an engine or locale the run never shows — a matrix that lives only in `qa.env` is a
wish, not evidence. Rules: `.agents/skills/qa-skill/references/core/browser-and-locale-matrix.md`.

## Quick start

### 0. Install without cloning (pick one)

Give your agent the QA flow directly:

**Codex / any Agent Skills host** (installs into the project's `.agents/skills/`):

```bash
npx skills add G2Bent/qa-flow --skill qa-skill --agent codex --yes
```

**Claude Code** (installs as a plugin with the three roles and `/qa-skill`):

```bash
claude plugin marketplace add G2Bent/qa-flow
claude plugin install qa-flow-team@qa-flow
```

**WorkBuddy**: Expert Center → My Experts → import `qa-flow-team.zip`, then summon “QA 流程专家团”.

After installing, run `export QA_FLOW_HOME=$(pwd)` inside **your project**: the engine and rules are read
from the install location, while artifacts land in your project.

### 1. Check the environment

```bash
git clone <this-repo> my-qa && cd my-qa
./scripts/qa.sh doctor              # what is missing, and whether it blocks
./scripts/qa.sh doctor --install    # install what is missing (latest), then re-check
```

`doctor` is stage-aware: it does not demand a browser up front.

| Stage | Needs |
|---|---|
| Design (gap-analysis → execution-design) | python3.9+, PyYAML |
| automation | plus Node 20+, tsx (`npm ci`) |
| execution | plus the Playwright package and **every browser in `QA_BROWSERS`**, or an API runner (pytest / hrp, either one). `doctor` checks each engine separately: chromium / firefox / webkit are downloads, `msedge` / `chrome` need the vendor build installed |

Once it creates `.venv`, `qa.sh` uses it automatically — no need to remember `source`. Details: `docs/DEPENDENCIES.md`.

### 2. Look at a completed run

Open the two committed samples first — plain files, no setup: `examples/sample-reports/rednote-lite-full-qa-report.html`
(the end-of-run report) and `examples/sample-reports/rednote-lite-cases-review.html` (the filterable case browser).
Then reproduce them:

```bash
cd examples/rednote-lite && npm install && npm run dev   # API :4000, web :5173
cd ../.. && ./scripts/qa.sh status rednote-lite          # ten nodes, all done

# reports are regenerable artifacts under tests/qa/reports/, which is git-ignored — rebuild before closing
python3 scripts/qa-html-report.py rednote-lite \
  --result tests/qa/reports/rednote-lite/result.md \
  --out tests/qa/reports/rednote-lite/rednote-lite-full-qa-report-2026-12-13.html

./scripts/qa.sh can-close rednote-lite                   # Close gate: pass
```

The 30 cases were genuinely executed — 15 API (pytest) and 15 UI (Playwright) — and the UI half ran on
**chromium / firefox / webkit** (45 executions), with the locale cases checking `zh-CN` and `en-US`. Execution
reports and the behavior-snapshot diff live under `tests/qa/reports/rednote-lite/`.

### 3. Inspect a static example (no services needed)

```bash
./scripts/qa.sh status demo-checkout                     # stops at case-review-execution, as designed
python3 scripts/derive-obligations.py demo-checkout      # 17 obligations, coverage 17/17
```

`can-close demo-checkout` fails on purpose at that point — those error lines are the fastest way to learn what
each gate watches.

### 4. Start your own feature

```bash
cp qa.env.example qa.env                 # target site, accounts, API base URL
./scripts/qa.sh init <feature>           # minimal metadata files; add --requirement-type technical if needed
./scripts/qa.sh enter <feature> gap-analysis
```

`init` only fills in missing files and never overwrites; it changes no directory convention. So both
"standalone repo" and "embedded in the repo under test" work — and you can skip `init` entirely and copy the
skeletons in [`assets/`](assets/), because the gates only read artifact content.

### 5. Run the checks before advancing

```bash
./scripts/qa.sh check-review <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md --reviewer <id>
./scripts/qa.sh lint-manifest tests/qa/functional/<feature>/04-execution-manifest.json
./scripts/qa.sh lint-docs        # banned terms + every referenced repo path and link must exist
```

CI (`.github/workflows/qa.yml`) runs the same three checks on every push and pull request: doc lint,
end-to-end self-test, and example consistency.

After changing a gate or the state machine, run the end-to-end self-test before committing. It creates a
synthetic feature, walks all ten nodes, injects counter-examples proving each gate really rejects, then cleans
up (61 assertions):

```bash
python3 scripts/qa-flow-selftest.py            # full run
python3 scripts/qa-flow-selftest.py --keep     # keep artifacts for debugging
```

## Integrating into an existing project

Two shapes, both documented in `docs/INTEGRATION.md`:

- **Embedded** — put this repo in a subdirectory (e.g. `qa/`) of the project under test, so implementation and
  cases live in one repo.
- **Sidecar** — this repo stays standalone and points at the target environment through `qa.env`, which suits
  multi-repo projects.

Either way you only supply: site URL and login, API base, a seed command (optional), and a report publish
mechanism (optional).

## Adapting to your stack

No framework is hardcoded: declare your runners in `qa.runners.yaml` (name, layer `ui|api`,
`artifact_globs`, `run_cmd`, `rerun_cmd`) and every gate follows that declaration — a Selenium +
in-house `requests` setup needs no script edits. Without the file, the default (Playwright,
HTTPRunner, pytest) applies. See [`docs/RUNNERS.md`](docs/RUNNERS.md).

| Location | Default runner | Replace when |
|---|---|---|
| `qa.runners.yaml` | Playwright (ui), HTTPRunner + pytest (api) | Any other stack: declare Selenium / Cypress / your own runner here |
| `tests/e2e/` | Playwright + TS | Example layer for the default Playwright declaration |
| `tests/integration/` | HTTPRunner (`hrp`) / pytest | Example layer for the default API declarations |
| `scripts/lint-*` | Generic rules with configurable thresholds | Playwright-only lints fire only when that check is declared |
| Report publishing | Not bound to anything | `QA_REPORT_UPLOAD=off` skips that layer entirely |
| Test-case platform | Not bound to anything (cases stay in the repo) | `scripts/export-cases.py` + `QA_CASE_SYNC_CMD` pushes an export wherever you keep cases |

## Requirements

| Dependency | Needed when | Notes |
|---|---|---|
| bash, python3.9+ | Always | The state machine and gates are Python; `qa.sh` is a thin shell |
| **PyYAML** (installed into a venv by `doctor --install`) | `test-points` / `baseline` nodes | System Python on macOS is externally managed; `qa.sh` picks `.venv` automatically |
| Node 20+ | Playwright / Lighthouse / `npx tsx` lint | First `npx` run downloads; pre-install in offline environments |
| `hrp` (HTTPRunner) | Only when `httprunner` is a declared runner | `doctor` checks whichever runners `qa.runners.yaml` declares |
| `k6` | Only when a feature declares load scenarios | One binary; `doctor` checks it once `tests/performance/load` has scripts |

## Repository layout

```
AGENTS.md / CLAUDE.md       agent integration rules (Codex reads the first, Claude Code the second)
qa.env.example              single config source (copy to qa.env, gitignored)
qa.runners.yaml             declared automation runners (frameworks are never assumed)
.agents/skills/qa-skill/    rule layer: main SKILL + 9 sub-skills + reference contracts
flows/qa/                   orchestration layer: per-node step prompts, flow scripts, artifact templates
scripts/                    engine: qa.sh state machine and gates, report generators, lints, banned-terms.txt
tests/qa/                   artifact layer: per-feature cases, reports, workflow state
tests/integration/          API automation (HTTPRunner)
tests/e2e/                  UI automation (Playwright)
tests/performance/          Lighthouse performance monitoring
knowledge/spec/             long-lived system knowledge (not per-feature output)
product/prds/               requirement source: product/ or technical/
design/                     design files and UX notes
examples/rednote-lite/      demo site the walkthrough runs against
examples/sample-reports/    two committed HTML reports (report + case browser)
```

## Where to read next

| Document | Read it when |
|---|---|
| [`examples/README.md`](examples/README.md) | **First time here, start from this**: boot the example site, run a cycle against it, see which constraints bite |
| [`CHANGELOG.md`](CHANGELOG.md) | You want to know which release introduced a gate, or whether the contract changed |
| `docs/RUNNERS.md` | Using Selenium, Cypress or a home-grown runner: declaring frameworks in `qa.runners.yaml` |
| `docs/DEMO.md` | Five-minute walkthrough of the static example, with the real cause of seven common errors |
| `docs/INTEGRATION.md` | Wiring this into an existing project, plus the config checklist |
| `docs/MANIFEST.md` | Writing `04-execution-manifest.json`: field spec and seven error classes |
| `docs/TEST-POINTS.md` | Writing `00-test-points.yaml`: how to pick among the five control types |
| `docs/RUNBOOK.md` | Human runbook: where a cycle starts, where it stops, how to debug |
| `docs/PERFORMANCE.md` | Performance needs: three layers, k6 scenarios, the result contract, and G14 |
| `docs/DEPENDENCIES.md` | Before installing anything: the three dependency tiers, `doctor`, offline setup |
| `AGENTS.md` / `CLAUDE.md` | Complete rules for coding agents |
| `flows/README.md` | Which instruction file covers which node |
| `.agents/skills/qa-skill/SKILL.md` | Single entry point of the rule layer |

## Templates

Everything under `assets/` is a copy-ready skeleton; `assets/*.example.*` are complete versions that already
pass the gates.

| File | Node |
|---|---|
| `requirement-clauses-template.md` | Clause registry (`tests/qa/functional/<feature>/00-*.md`) |
| `gap-analysis-product-template.md` | gap-analysis, product requirement |
| `gap-analysis-technical-template.md` | gap-analysis, technical requirement (no PRD) |
| `test-points-template.yaml` / `.example.yaml` | test-points |
| `functional-cases-template.md` / `.example.md` | case-design (10-column case table) |
| `manifest-template.json` / `.example.json` | execution-design |
| `baseline-probes.example.yaml` | Behavior snapshot declarations |

## Scope and license

qa-flow is a standalone implementation: the state machine, artifact contracts and gate rules do not depend on
any specific product. The only business content in the repo is the two fictional examples (`demo-checkout` and
`examples/rednote-lite`), included to show what each artifact looks like — not a regression suite for you to run.

MIT License.
