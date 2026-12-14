# RUNBOOK — how to run one QA round

This manual is for the **operator** (a person, or an agent running the flow for one): from receiving a
requirement to declaring "ready to ship", it says where each step lives, what it produces, and where to look
when stuck. The detailed rules live in `.agents/skills/qa-skill/`; this file only gives the operating order.

## 0. One-time setup

Check the environment first and fill the gaps on the spot — do not discover a missing browser at execution:

```bash
./scripts/qa.sh doctor --install   # creates .venv, installs PyYAML/tsx/browsers, judged per stage
```

Then fill in the business configuration:

```bash
cp qa.env.example qa.env     # target site, account, API base URLs
cd tests/e2e && npm install  # only when you will run UI automation
```

`doctor` only warns by default; export `QA_STRICT_ENV=1` to make it block (for CI, for example).

The fastest way to validate the configuration is to let the login run once:

```bash
cd tests/e2e && npx playwright test --list    # no browser launched, only config resolution
```

Typical symptoms of a broken config: `E2E_BASE_URL` does not open, login selectors match nothing,
`APP_USERNAME` empty so global-setup throws.

## 1. Create a feature

A feature is one complete QA cycle for one requirement; the slug is lowercase kebab-case (`checkout-coupon`).

```bash
./scripts/qa.sh enter checkout-coupon gap-analysis
```

`enter` creates `tests/qa/functional/<feature>/` and records state in `tests/qa/workflows/<feature>.json`.
The examples below use `checkout-coupon`.

## 2. Before development: turn the requirement into something verifiable

| Step | Node | What you are actually doing | Completion command |
|---|---|---|---|
| 1 | `gap-analysis` | **judge the requirement type first** (product / technical; ask the requester when unsure) → record it under `product/prds/{product,technical}/<feature>.md` → break it into **numbered clauses** (`AC-n` for product, `SPEC-n` for technical) → produce the gap list | `complete … gap-analysis` |
| 2 | `behavior-model` | define controls / effect_chains / events / invariants so the tooling can derive the obligations | `complete … behavior-model` |
| 3 | `case-design` | write functional cases per clause, each case tied to a clause id | `complete … case-design --author <id>` |
| 4 | `case-review-design` | **a different person reviews** (reviewer ≠ author), every checklist row carries evidence, zero findings state the checked scope | `complete … case-review-design --reviewer <id> --decision Pass` |
| 5 | `development` | a placeholder: record "in development", **design no API tests or automation yet** | `complete … development` |

The step templates are in `flows/qa/step-prompts/`; follow them.

**The two most common mistakes here**: skipping the requirement record and writing the gap analysis directly
(`complete` blocks it — the requirement source file must exist in the matching subdirectory); and writing
clauses too coarse ("supports coupons"), so cases cannot point at a concrete judgment. A clause must be
decidable in one sentence.

Getting the requirement type wrong is expensive: a product requirement asks "what does the user see", a
technical one asks "does the system behave per the spec", and the two templates differ completely. `qa.sh`
checks that `Requirement type` agrees with the directory the file landed in.

## 3. After development: from cases to evidence

| Step | Node | What you are actually doing | Completion command |
|---|---|---|---|
| 6 | `execution-design` | map cases onto API / UI automation, stating data and preconditions | `complete … execution-design --manifest <path>` |
| 7 | `case-review-execution` | review the mapping: any case missing, do the assertions hit the declared fields | `complete … case-review-execution --decision Pass` |
| 8 | `automation` | write the Playwright / HTTPRunner code | `complete … automation --manifest <path>` |
| 9 | `execution` | a real run (`full` profile), recording each result; keep screenshots on failure | `complete … execution --profile full` |
| 10 | `report` | summarize the final verdict and the risks | `complete … report` |

Refresh the test data before running:

```bash
cd tests/e2e && npx tsx seeds/discover.ts    # checks seed gaps for execution-design
```

Profiles:

```bash
./scripts/qa.sh profile checkout-coupon      # which profile this feature should run
```

- `quick`: smoke only, fast feedback, **cannot close**;
- `full`: API + UI + performance, the only profile that can close;
- `release`: full plus a `## Manual release checklist` section (at least 3 items, each with a verdict and evidence; a missing section or too few items fails the close gate).

## 4. Produce the report

```bash
python3 scripts/qa-html-report.py checkout-coupon --date 2026-12-13
```

This writes a single-file HTML (screenshots inlined); then replace the "visual report" line at the top of
result.md with its online link (publishing is described in `references/html-report.md` §5). **Write result.md
first, then generate** — the report is a deterministic derivative of result.md, and reversing the order means redoing it.

## 4.1 Performance (opt-in)

Three layers, kept apart: page experience goes through Lighthouse (every `full` run), single-endpoint SLA
through the rt assertion (every automation run), and capacity/concurrency through k6 (**only when declared**):

```bash
scripts/perf-run.sh <feature> smoke      # 10 seconds, catches "it falls over right after the change"
scripts/perf-run.sh <feature> load       # p95 and error rate at the target concurrency
```

Results land in `tests/qa/reports/<feature>/perf/<scenario>.json`; then register the scenario in the
manifest's `performance.scenarios`. With no load-testing need, write
`{"performance": {"status": "opt_out", "reason": "..."}}` — the reason may not be empty.
Details in `docs/PERFORMANCE.md`.

## 5. Closing

```bash
./scripts/qa.sh can-close checkout-coupon
./scripts/qa.sh lint-docs        # also scans banned words and whether every referenced path exists
```

It prints the verdict of each of the 14 gates. A FAIL is not scary; not knowing where to fix it is — every
FAIL names the node:

| What the gate says | Which node to fix |
|---|---|
| missing clause ids / placeholder sections | `gap-analysis` |
| obligations uncovered | `behavior-model` or `case-design` |
| assertions too weak / wrong fields | `automation` |
| missing negative-control evidence | `automation` |
| missing rt assertion | `automation` |
| missing Lighthouse entries or `LH_OPT_OUT` | `execution` |
| report fingerprint mismatch / reconciliation mismatch / no screenshots | rewrite result.md, then **regenerate the report** |

All green means `done`.

## 6. Common failures

**"The service will not start / the port is wrong"** — this kit does not start the system under test. Either
start it first (recommended) or set `E2E_WEB_SERVER_CMD` so Playwright starts it.

**"Login keeps jumping to SSO"** — a two-stage form: fill the account, wait until the page moves to SSO, then
fill the password. `APP_SSO_URL_RE` decides when "SSO has been reached". When a site has both cookies and SSO,
the second `goto` should authorize silently.

**"Lighthouse wiped my screenshots"** — it clears `test-results/` on every run. Back the screenshots up first,
or generate the report before the performance run and regenerate afterwards.

**"The report generated, but the gate says the fingerprint disagrees"** — result.md was edited after
generating. Regenerate after every edit, except the line holding the report URL (already exempted by normalization).

**"One case is green locally and red in CI"** — check `E2E_WORKERS` (small CI machines need 1–2) and the data
dependency (whether a catalog fallback value was used instead of a live one).

## 7. Let an agent run it

Hand `AGENTS.md` (Codex) or `CLAUDE.md` (Claude Code) to the agent and let it read
`.agents/skills/qa-skill/SKILL.md` and walk the nodes. You only decide three things:

1. whether the **clauses** in the gap analysis are complete (a missing clause invalidates everything downstream);
2. the **Pass / Revise** of each case review (this is the quality gate; do not let the agent decide it alone);
3. whether the **uncovered items and risks** in the report are acceptable.

Node step prompts live in `flows/qa/step-prompts/` and can be fed separately to any agent that can read files.

## Always run the end-to-end self-test after changing a gate

A gate behaving correctly as a unit does not prove the chain really blocks at the critical moment. Before
every commit that touches `scripts/qa.sh`, `scripts/qa-gates.py`, `scripts/negative-control.py` or a fixture
of `qa-flow-selftest.py`, run:

```bash
python3 scripts/qa-flow-selftest.py          # 65 assertions; only rc=0 counts as passing
python3 scripts/qa-flow-selftest.py --keep   # leave the tree behind for inspection
```

It builds a synthetic feature (`flowselftest`) and walks it from gap-analysis to done, injecting counter-examples
along the way (missing clause ids, TBD sections, bypassing the behavior model, manifest drift, hollow stub
scripts, fake negative controls ...); anything it fails to block is a regression. It cleans up afterwards and
leaves no artifacts behind.
