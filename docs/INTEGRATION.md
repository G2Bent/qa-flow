# INTEGRATION — hooking this kit into your project

Two shapes; pick one. The only difference is whether the cases live in the same repository as the code under test.

## Option A: embed it (recommended for one person or a small team)

Drop this repository into a subdirectory of the project under test:

```
your-product/
  src/ ...
  qa/                 <- this kit
    qa.env
    scripts/ flows/ tests/ .agents/
```

Why: cases and code share one PR and one commit history, so regression triage is fastest.

Notes:

- every script resolves itself with `ROOT_DIR="$(dirname $0)/.."`, so it never reaches into a parent directory — it behaves the same wherever you put it.
- point `qa.env` at your local service (`http://localhost:3000`); in CI switch to your service hostname.
- add `qa/qa.env`, `qa/tests/**/test-results`, `qa/tests/e2e/.auth-state.json` to the product repository's `.gitignore`.

## Option B: sit alongside (multiple repositories / microservices)

The kit is its own repository and `qa.env` points at a deployed environment:

```bash
APP_BASE_URL=https://staging.example.com
GRAPHQL_URL=https://staging.example.com/graphql
BACKEND_API_URL=https://api-staging.example.com
```

Why: one case set spans several services, and QA needs no write access to the product repositories.

The cost: triage crosses repositories (cases in A, code in B), so the report must always name which service and
which endpoint.

## The configuration checklist

Minimum viable (a UI smoke run):

```bash
APP_BASE_URL / E2E_BASE_URL      the site under test
APP_USERNAME / APP_PASSWORD      the login account
APP_LOGIN_PATH                   the login page path
```

Adding API automation:

```bash
GRAPHQL_URL or BACKEND_API_URL
API_TOKEN / ORG_ID               (when the backend requires them)
HTTPRUNNER_DIR                   (the artifact directory name)
```

Adding performance monitoring:

```bash
LH_FEATURE                       matches tests/performance/lighthouse/pages.<feature>.ts
LH_WEB_SERVER_CMD                set when Playwright must start a production build (e.g. `npm run build && npm start`)
```

Adding report publishing: see `references/html-report.md` §5; `QA_REPORT_UPLOAD` has three levels of strictness.

Declaring your automation frameworks (instead of the default Playwright / HTTPRunner / pytest):

```yaml
# qa.runners.yaml — see docs/RUNNERS.md
runners:
  - name: selenium
    layer: ui
    artifact_globs: ["tests/ui/**/test_*.py"]
    run_cmd: "pytest tests/ui"
    rerun_cmd: "pytest tests/ui --lf"
    doctor: generic
    python_modules: [selenium, pytest]
```

`QA_RUNNERS_FILE` points at a different file when needed; `qa.sh doctor` then checks only the
runners you declared. To hand the cases to a test-case platform, `scripts/export-cases.py <feature>`
writes `tests/qa/reports/<feature>/cases-export.csv` and, when `QA_CASE_SYNC_CMD` is set, runs that
command with `{csv}` and `{feature}` substituted.

## How authentication plugs in

`tests/e2e/scripts/global-setup.ts` is a **generic login driver** built entirely out of environment variables; it
assumes nothing about your product:

| Variable | Effect |
|---|---|
| `APP_LOGIN_PATH` | opens `${E2E_BASE_URL}${APP_LOGIN_PATH}` |
| `APP_USERNAME_SELECTOR` / `APP_PASSWORD_SELECTOR` / `APP_SUBMIT_SELECTOR` | the form selectors |
| `APP_READY_SELECTOR` | the success signal (defaults to `body`; prefer a business element such as `[data-testid="nav"]`) |
| `APP_SSO_URL_RE` | matching it means the SSO domain has been reached, triggering the second password stage |
| `AUTH_STATE_MAX_AGE_MIN` | how long a saved login state may be reused before logging in again |

When your login is more complex (captcha, SMS, MFA), change only the `login()` function in `global-setup.ts`; the
rest of the flow stays untouched.

On the API side, authentication lives in `getAccessToken()` in `tests/e2e/env.ts`: by default it performs an OAuth2
ROPC password grant for a JWT. With an API key, mTLS or a self-signed token, replace that function and keep its
`Promise<string>` signature.

## Data preparation

Three priorities; pick according to your constraints:

1. **API seeding** (most reliable): `E2E_SEED_CMD` in `qa.env`, executed before the tests, e.g. `E2E_SEED_CMD='npm run seed:qa'`.
2. **seed discovery** (least effort): declare "what data I want" in `tests/e2e/seeds/requirements.ts` and run `npx tsx seeds/discover.ts` to find it in the real environment. Best for systems with a lot of data or costly seeding.
3. **static catalog** (the fallback): `tests/qa/test-data/seeds/catalog.json`, used when live discovery finds nothing, so cases do not all fail on an unreachable environment.

The three compose: API seeding first, then live discovery, then the catalog.

## Running it in CI

```yaml
# pseudo-code; rewrite for your platform
steps:
  - checkout
  - run: npm ci --prefix tests/e2e
  - run: cp qa.env.example qa.env   # or inject secrets as environment variables without writing a file
  - run: ./scripts/qa.sh status <feature>
  - run: cd tests/e2e && npx tsx seeds/discover.ts && npx playwright test
  - run: python3 scripts/qa-html-report.py <feature>
  - run: ./scripts/qa.sh can-close <feature>
```

In CI prefer `QA_REPORT_UPLOAD=optional` (no forced publishing, so an unavailable bucket does not turn the build
red), but still run `can-close` — the gates are part of the process, not an optional local step.

## What this kit does not do

- it does not start the system under test (use `E2E_WEB_SERVER_CMD`, or let CI or your containers start it);
- it does not replace exploratory testing (it governs repeatable regression);
- it does not dictate your business model (`requirements.ts`, the catalog and the case content are yours).

## Common integration questions

**"Will every path break once it sits in a subdirectory?"** No — the scripts resolve the root from their own
location. If you change the directory depth (e.g. `qa/kit/scripts`), update the relative `ROOT` depth in the
`scripts/*.py` files.

**"Can I use only one layer?"** Yes. `scripts/qa.sh` plus `.agents/skills/qa-skill/` alone runs the state machine;
`tests/e2e/` and `tests/performance/` are an optional execution layer. Remove them and set the `execution` node's
profile to `quick` (but `quick` cannot close).

**"Can I change the gates?"** Before you do, read `tests/qa/_FLOW-GATES-GUIDE.md`: every gate maps to a real trap
somebody already fell into, so be clear about how you intend to prevent the same trap before deleting one.
