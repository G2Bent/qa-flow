# Run the example in 5 minutes

The example feature is `demo-checkout` (a checkout coupon). It genuinely runs **6 of the 10 nodes**, and every
artifact stays in the repository: requirement → gap analysis → behavior model → cases → design review →
execution design plus manifest.

After running it you know what each node "actually has to deliver and what the gate really blocks" — faster
than reading ten pages of documentation.

## 0. Prerequisites

```bash
python3 --version            # 3.9+
python3 -m venv .venv && source .venv/bin/activate
pip install -r scripts/requirements.txt
```

`behavior-model` and `baseline` need PyYAML. **The python3 shipped with macOS usually has no PyYAML**, and
without it `derive-obligations.py` fails with an ImportError — the most common first-use blocker.

Node is needed only for Playwright / Lighthouse runs (`npx tsx`, `npx playwright`).

## 1. See what it looks like first

```bash
./scripts/qa.sh status demo-checkout
```

You see the state of the 10 nodes; `demo-checkout` stops at `case-review-execution` (node 7): the first 5 are
`done`, `development` and `case-review-execution` are `in_progress`, the last 3 have not started.

**That is the intended end state, not a broken run.** Going further means really running tests, and the example
has no service under test, so it deliberately stops here. `can-close` therefore fails — the
`[CLOSE-GATE-03]` (execution/report incomplete), `[CLOSE-GATE-06]` (no full or release execution profile),
`[CLOSE-GATE-07/08/12]` (no execution artifacts or report) and `[CLOSE-GATE-11]` (no registered pages and no
performance waiver) lines are exactly where "execution never ran" should be blocked. Comparing those lines
against the close-gate table teaches more about what the gates watch than a fully green report would.

Artifacts live in `tests/qa/functional/demo-checkout/`:

| File | Node |
| --- | --- |
| `00-requirement-clauses.md` | clause registry (G1 reads this) |
| `00-behavior-model.yaml` | behavior-model |
| `00-baseline-probes.yaml` | behavior snapshot declarations |
| `01-gap-analysis.md` | gap-analysis |
| `02-functional-cases.md` | case-design (the 10-column case table) |
| `03-case-review-design.md` | case-review-design |
| `04-execution-manifest.json` | the execution-design machine contract |
| `05-execution-design.md` | the execution-design document |

## 2. Let the machine derive what should be verified

```bash
python3 scripts/derive-obligations.py demo-checkout
```

```
obligations 17 | covered 17 | waived 0 | uncovered 0
coverage 17/17 = 100% (waivers are not counted as coverage)
```

The 17 obligations are derived mechanically from 3 controls and 2 invariants in `00-behavior-model.yaml`, not
listed by hand. Delete an `OBL-xxx` from any case row and rerun: coverage drops immediately — that is what
makes it stronger than "listing cases from experience".

## 3. Validate the manifest (the easiest file to get wrong)

```bash
./scripts/qa.sh lint-manifest tests/qa/functional/demo-checkout/04-execution-manifest.json
# PASS: manifest valid
```

Now change one row's `field_path` to a field the spec does not contain, and rerun:

```bash
# [F-MATRIX] field_matrix row body.data.coupon.xxx declares coverage by ..., but that file has no such field path
```

This rule is the most valuable in the whole framework: it does not catch "there is no assertion", it catches
**an assertion aimed at the wrong place** — strong enough, but verifying another field, so everything looks green.
The field spec is in `docs/MANIFEST.md`.

## 4. Walk it yourself from scratch (optional, about 3 minutes)

```bash
rm -f tests/qa/workflows/demo-checkout.json     # clear the state and restart from the first node

./scripts/qa.sh enter demo-checkout gap-analysis
./scripts/qa.sh complete demo-checkout gap-analysis \
  --artifact tests/qa/functional/demo-checkout/01-gap-analysis.md
# -> advances to behavior-model

./scripts/qa.sh complete demo-checkout behavior-model \
  --artifact tests/qa/functional/demo-checkout/00-behavior-model.yaml
# -> derives the 17 obligations

./scripts/qa.sh complete demo-checkout case-design \
  --artifact tests/qa/functional/demo-checkout/02-functional-cases.md \
  --author demo-author          # mandatory: later review uses it to prove a different person

./scripts/qa.sh complete demo-checkout case-review-design \
  --artifact tests/qa/functional/demo-checkout/03-case-review-design.md \
  --reviewer demo-reviewer --decision Pass    # the reviewer may not equal demo-author

./scripts/qa.sh enter demo-checkout development
./scripts/qa.sh enter demo-checkout execution-design
./scripts/qa.sh complete demo-checkout execution-design \
  --artifact tests/qa/functional/demo-checkout/05-execution-design.md \
  --manifest tests/qa/functional/demo-checkout/04-execution-manifest.json \
  --author demo-author --frontend --backend
```

Before `case-review-design` you must capture a behavior snapshot, or it is refused:

```bash
python3 scripts/baseline.py capture demo-checkout --label before --include-mutating
```

The logic is "the pre-development state must be stored first" — capturing after development has started is no
longer a baseline, and missing that moment cannot be recovered later.

## 5. The pitfalls, told upfront

| Error | Real cause | Fix |
| --- | --- | --- |
| `the requirement document has no clause ids` | no clause registry at `tests/qa/functional/<feature>/00-*.md` | create one from `assets/requirement-clauses-template.md` |
| `case row has N columns, row dropped` | the case table is not 10 columns | add the columns per `assets/functional-cases-template.md` |
| `scenario value "异常流程" is invalid` | only happy path / negative path / boundary / business error are allowed | change the value |
| `review decision must be provided` | the review's `## Verdict` holds no `Pass`/`Revise`/`Blocked` word | write `- Reviewer decision: Pass` |
| `missing behavior snapshot probe declarations` | no `00-baseline-probes.yaml` | write one per `assets/baseline-probes.example.yaml` |
| `ModuleNotFoundError: yaml` | PyYAML not installed | use a venv plus `pip install -r scripts/requirements.txt` |
| `qa.sh` hangs for ten seconds with no output | the gate scans the whole repository (clause coverage, lint) | expected; use `./scripts/qa.sh status` when you only want state |

## 6. The example's limits

- the example stops at `case-review-execution` (node 7), and that review has no real execution artifacts to
  review. `automation → execution → report` needs a real service under test, a real API and a Playwright
  environment, which does not belong in a repository as an example. For a full 10-node walkthrough use
  `examples/rednote-lite`.
- `coupon.spec.ts` and `demo-coupon.yml` are **contract samples for the gates** (assertion shape, naming, depth),
  not business scripts that run end to end.
- When copying, copy only the structure: directory shape, the 10 case columns, manifest fields, assertion
  shape. Replace all business content.
