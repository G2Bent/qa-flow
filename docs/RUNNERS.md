# Runners: declare your frameworks, the flow assumes none

The QA flow is a gate layer, not an automation framework. Nothing in the state machine requires
Playwright, HTTPRunner or pytest — those three are only the **built-in default** when a project has
not declared anything. A team that uses Selenium for UI and a home-made `requests` wrapper for API
writes both into `qa.runners.yaml` and the flow follows that.

## Where the declaration lives

`qa.runners.yaml` at the repository root (`qa.runners.yml` / `qa.runners.json` also work, and
`QA_RUNNERS_FILE=<path>` overrides all of them). When the file is absent the built-in default applies:

| runner | layer | artifact_globs | checks |
| --- | --- | --- | --- |
| `playwright` | ui | `tests/e2e/**/*.spec.ts` / `.spec.js` | playwright-network-assertions, playwright-spec-lints |
| `httprunner` | api | `tests/integration/**/*.yaml` / `.yml` | httprunner-coverage-depth, httprunner-rt |
| `pytest` | api | `tests/integration/**/*.py` | python-case-reference |

Declaring the file **replaces** the defaults — nothing is added implicitly, so a Selenium project
never gets a "Playwright file required" error.

## Fields

| field | meaning |
| --- | --- |
| `name` | what a case's execution owner column and `manifest.functional_cases[].execution_type` write (case-insensitive; substring allowed, so `"selenium (grid)"` matches `selenium`) |
| `layer` | `ui` / `api` / `other` — decides which scope check (`scope.frontend` / `scope.backend`) the runner's files satisfy, and which cases count as interface-layer in G6 |
| `artifact_globs` | repo-relative globs identifying this runner's files (`**` crosses directories) |
| `run_cmd` / `rerun_cmd` | printed by `qa.sh rerun-failed` (full run vs. incremental rerun in the fix loop) |
| `checks` | runner-specific gates, see below (optional) |
| `doctor` | environment profile for `qa.sh doctor`: `playwright` \| `httprunner` \| `pytest` \| `generic` |
| `python_modules` | Python packages the runner imports; `doctor` checks they import and `--install` installs them |

### Built-in checks

| check | fires when | what it verifies |
| --- | --- | --- |
| `python-case-reference` | always available | every case owned by this runner has its case id inside one of the runner's files |
| `playwright-network-assertions` | Playwright only | P0 data-interaction specs assert the network layer (R0/R1/R2/R4) |
| `playwright-spec-lints` | Playwright only | `lint-spec-assertions.ts` (assertion strength) and `lint-spec-fidelity.ts` (hollow stubs, navigation keys) |
| `httprunner-coverage-depth` | HTTPRunner only | YAML teststep per case + `body.*` assertion depth |
| `httprunner-rt` | HTTPRunner only | `${rt($response)}` response-time assertion per step (CLOSE-GATE-10) |

Whatever the runner, these gates always apply: the execution owner must be a declared runner or
`Manual`; every case attributed to a runner must be referenced by a file under that runner's globs
(G5); interface-layer cases need an evidence payload (G6); the manifest must point at existing files.

## Example: Selenium + an in-house requests framework

```yaml
runners:
  - name: selenium
    layer: ui
    artifact_globs: ["tests/ui/**/test_*.py"]
    run_cmd: "pytest tests/ui"
    rerun_cmd: "pytest tests/ui --lf"
    doctor: generic
    python_modules: [selenium, pytest]

  - name: requests-framework
    layer: api
    artifact_globs: ["tests/api/**/*.py"]
    run_cmd: "python3 -m qa_runner tests/api"
    rerun_cmd: "python3 -m qa_runner tests/api --failed"
    doctor: generic
    python_modules: [requests]
```

With that file in place:

- the case table's execution owner column accepts `Selenium`, `Requests-framework`, `Selenium + Requests-framework`, `Manual`
- `qa.sh doctor --for automation` checks `selenium`, `pytest`, `requests` and the `qa_runner` command; it no longer mentions Playwright browsers or `hrp`
- `manifest.scope.frontend` is satisfied by a file under `tests/ui/`, `scope.backend` by one under `tests/api/`
- `qa.sh rerun-failed <feature>` prints your `rerun_cmd` lines
- G6 treats `requests-framework` cases as interface-layer (they need `reports/<feature>/evidence/<case_id>.json`)

If someone writes `cypress` into the manifest without declaring it, the gate blocks with
`execution_type 'cypress' does not match any declared runner (declared: selenium, requests-framework)`.
That message is the point: the old vocabulary forced people to lie about the owner.

## What stays the same

- the node sequence, the artifact contracts (`00-test-points.yaml`, `02-functional-cases.md`,
  `04-execution-manifest.json`, `result.md`) and the close gates are unchanged
- `00-baseline-probes.yaml` and the behavior snapshot diff are runner-agnostic
- the performance layer (k6 scenarios, G14) is opt-in and independent of the UI/API runners
- the Lighthouse coverage gate (CLOSE-GATE-11) drives `npx playwright test --list`; leave
  `LH_FEATURE` empty if your UI runner is not Playwright

## Optional: import the cases into a test-case platform

The source of truth stays in the repository. If your company keeps cases in a platform (TCAP,
TestRail, Xray, Zephyr, an internal sheet), export them as a neutral CSV and let your own command
push it:

```bash
python3 scripts/export-cases.py <feature>          # writes tests/qa/reports/<feature>/cases-export.csv
QA_CASE_SYNC_CMD='python3 ci/push_tcap.py --csv {csv} --feature {feature}' \
  python3 scripts/export-cases.py <feature>        # then runs your command
```

`{csv}` and `{feature}` are substituted; a non-zero exit fails the export. No vendor SDK is bundled.