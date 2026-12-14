# Verification record

This page records a full verification run of the framework against the runnable example
(`examples/rednote-lite`). It exists so anyone can tell what was actually executed, on what
environment, and what the numbers were — not just that "tests pass".

- Date: 2026-12-14
- Platform: macOS 14 (arm64), Node 22.23.2, Python 3.14.7 in `.venv`, k6 v0.57.0, Playwright 1.52.0 with chromium / firefox / webkit installed
- Subject: `rednote-lite` (a demo site: TypeScript/Express API on :4000, Vite frontend on :5173)

## 1. Environment self-check

```bash
python3 scripts/qa-doctor.py
```

Reports each dependency per stage, with a paste-ready fix command for every gap. A checkout of this
repository with nothing installed correctly reports PyYAML, an API runner and `qa.env` as missing, and
still reports python / git / node as satisfied.

## 2. Framework self-test

```bash
python3 scripts/qa-flow-selftest.py
```

Result: **69 passed / 0 failed**. The suite covers the state machine (enter/complete ordering, author
and reviewer separation, blocked nodes), the 14 close gates, manifest validation, the bilingual section
and field aliases used by English artifacts, and the performance gate (G14) including the
"no `performance` declared → G14 does not fire" branch.

## 3. Document and artifact lints

```bash
bash scripts/qa.sh lint-docs                  # 0 hits
python3 scripts/gen-cases-report.py --check rednote-lite
python3 scripts/derive-obligations.py rednote-lite
```

- `lint-docs`: 0 hits
- cases report: 23 cases, artifact consistent with the source of truth
- obligations: 21 derived, 21 covered, 0 waived, 0 uncovered

## 4. Real execution against the demo site

Start the demo site first:

```bash
cd examples/rednote-lite && npm run dev     # API :4000, frontend :5173
```

### 4.1 UI (Playwright, browser matrix)

```bash
cd tests/e2e
QA_BROWSERS=chromium,firefox,webkit npx playwright test specs/rednote-lite --workers=1
```

Result: **45 passed in 1.1 min** — 15 cases (`community.spec.ts` 12 + `locale.spec.ts` 3) on each of
chromium / firefox / webkit. On chromium alone the same suite takes 12.9 s, which is why one engine is
the default and the matrix is opt-in. Each case resets the server through
`POST /api/dev/reset?keepSessions=1` and asserts only `data-testid` locators.

Engines are installed per name (`npx playwright install firefox webkit`); `qa.sh doctor` reports each
declared engine as its own item and gives the install command for the missing one.

### 4.2 API (pytest)

```bash
.venv/bin/python -m pytest tests/integration/api -q
```

Result: **15 passed in 0.29 s**. Covers feed paging, note detail, likes idempotence, comment limits,
tag limits, title length, and the locale contract (translated messages with a stable error code,
explicit fallback for an unsupported locale, one instant rendered per locale, region-less tag mapping).

### 4.3 Load (k6, opt-in layer)

```bash
PATH=/tmp/gobin:$PATH PERF_BASE_URL=http://localhost:4000 \
  scripts/perf-run.sh rednote-lite smoke
```

Result: `verdict=pass`, p95 4 ms, error rate 0, 5.3 rps over 10 s at 5 VUs. Written to
`tests/qa/reports/rednote-lite/perf/smoke.json` and consumed by close gate G14.

## 5. Close gate

```bash
./scripts/qa.sh can-close rednote-lite
```

Result: **PASS — close gate satisfied** (feature `rednote-lite`, last profile `full`), with the
assertion-strength lint reporting 0 new errors against its baseline.

Two gates were exercised negatively on the same run, because a gate nobody has seen reject anything is
a guess:

- the report originally declared performance, security, cross-browser, mobile and persistence out of
  scope in a single bullet and still closed — CLOSE-GATE-07 now rejects that report until an
  `Unverified dimensions` table names, per dimension, who accepted the gap and what forces a re-test;
- adding `webkit` to `matrix.browsers` without running it makes `can-close` fail with
  `CLOSE-GATE-15 ... never mentions it`, which is the difference between declaring a matrix and having one.

## 6. Problems found during this run, and what changed

| Observation | Cause | Change |
| --- | --- | --- |
| Playwright suite failed with `Timed out waiting for getByTestId('nav-feed')` on 15 tests | A stale, empty `.auth-state.json` was reused, so every test started on the login page | `AUTH_STATE_MAX_AGE_MIN` in the config template plus a re-login produced the correct state; documented below |
| Login step timed out on `input[name="username"]` | The demo site exposes `data-testid` login fields, and `qa.env.example` pointed at a generic form | `qa.env.example` values are generic on purpose; set your own selectors — see the note below |
| `pytest tests/integration/api` failed at import: `No module named 'requests'` | The example API suite needs `requests` and `pytest`, which `scripts/requirements.txt` did not pin | `pytest` and `requests` are now pinned in `scripts/requirements.txt` with a comment naming their only consumer |

### 6.1 Defects the English build surfaced, fixed in the same pass

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python3 scripts/qa-flow-selftest.py` reported expectations that never appeared in the output | The self-test expected Chinese prose from gates that now speak English | The expectations were re-pointed at the English messages; behavior was unchanged |
| The placeholder-section gate stopped firing on English documents | Guarded section titles were matched case-sensitively, so `## Risks` never matched `risks` | Match is case-insensitive through one shared regex |
| The enum-versus-control reconciliation never ran | Its table-header pattern was written as an empty alternation, so it matched any line and collected nothing | The pattern now requires a real cell (`| Enum |`, `| Value domain |`), and English headers are accepted |
| `QA_FLOW` refused a compliant case table with "missing priority fields" | The pattern check was case-sensitive (`priority` vs `Priority`) | `contains_any` compares case-insensitively |
| The close gate rejected a freshly generated HTML report with a sha mismatch | The generator hashed the markdown *after* rewriting its headings, so the hash never matched the raw file | The fingerprint is taken from the file as written on disk, before normalization |
| A `release` run rejected `Confirmed` as a checklist conclusion | The conclusion vocabulary held only pass/fail/N-A | `Confirmed` / `Verified` / `Done` / `Ready` are accepted |
| The report generator crashed with `TypeError: expected string or bytes-like object` on any report | The section pattern glued an ungrouped alternation to the capture group, so the group came back empty whenever a non-first title matched | The alternation is wrapped in `(?:...)`, and `_parse_open_bugs` reads the group defensively |
| A report could declare half its quality dimensions out of scope and still close with an unconditional `Pass` | The final-report check verified section presence, never what a narrowed scope implies; the exclusions lived as one bullet in `Test scope` | A declared exclusion now requires an `Unverified dimensions` table — reason, impact of the gap, who accepted the risk, re-test trigger — and a verdict that names the scope. Enforced on `rednote-lite`: the gate rejected the original report until the table existed |
| Open defects were only recognised with a single hard-coded id prefix | The bug-id pattern was written for one project's numbering scheme | The pattern accepts any `PREFIX-123` id (`PROJ-1234`, `JIRA-88`, `BUG-7`), in both `[bug] X-1` and `**X-1**` shapes |

Two operational notes worth keeping:

- If the saved login state is stale, delete `.auth-state.json` and run again; every stage reads it from
  `AUTH_STATE`.
- The demo site's login page is at `/`, not `/login`, and its fields are `data-testid` based. A
  `qa.env` for this demo therefore sets `APP_LOGIN_PATH=/` plus the three `data-testid` selectors.

## 7. Language coverage at the time of this run

The framework's reader-facing layer is English: the three agent entry documents, all eight sub-skills, every
reference document under `.agents/skills/qa-skill/references/`, the step prompts under `flows/`, the operator
docs under `docs/`, and the `qa-doctor` output. Chinese heading and field names remain accepted everywhere the
engine reads them, so mixed-language artifacts still parse.

Still Chinese today, and deliberately so:

- `README.zh-CN.md`, kept as the Chinese mirror of the README
- the example artifacts (`tests/qa/functional/rednote-lite/02-functional-cases.md`, `result.md`, the Playwright
  spec titles), which describe a Chinese-language demo product and are outputs of the flow rather than part of it
- the compatibility tables inside the engine (`SECTION_ALIASES`, `FIELD_ALIASES`, the verdict and placeholder
  vocabularies), which still accept Chinese headings and values from older artifacts
