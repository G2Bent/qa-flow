#!/usr/bin/env python3
"""
qa-flow-selftest — end-to-end self-check that every gate in the qa flow really blocks.

Origin (2026-08-19): each unit test of a gate said \"pass\", yet running one brand-new requirement through
the flow showed the gates were inert at the moments that mattered. This file turns that end-to-end verification into a re-runnable suite —
**every assertion maps to a defect that really existed**, and the comment carries its number.

It builds a synthetic feature (`flowselftest` by default) inside the real tree, runs the 10 nodes,
injects a counter-example per gate to verify blocking, and cleans up afterwards. No real environment is touched (probes use local synthetic JSON).

Usage:
  python3 scripts/qa-flow-selftest.py            # run everything, clean up afterwards
  python3 scripts/qa-flow-selftest.py --keep     # keep the artifacts for debugging
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.environ.get("QA_FLOW_HOME") or os.path.join(os.path.dirname(__file__), ".."))
F = "flowselftest"

FUNC = f"tests/qa/functional/{F}"
REPORTS = f"tests/qa/reports/{F}"
API = f"tests/qa/functional/{F}"
SPECS = f"tests/e2e/specs/{F}"
INTEG = f"tests/integration/{F}"
GAP = f"tests/qa/functional/{F}"
WF = f"tests/qa/workflows/{F}.json"

PASSED: list[str] = []
FAILED: list[str] = []


def sh(cmd: list[str], timeout: int = 240) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def qa(*args: str) -> tuple[int, str]:
    return sh(["bash", "scripts/qa.sh", *args])


def write(rel: str, text: str) -> None:
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASSED if ok else FAILED).append(name)
    print(f"  {'✓' if ok else '✗'} {name}")
    if not ok and detail:
        print("      " + detail.strip().replace("\n", "\n      ")[:600])


def expect_block(name: str, out: str, rc: int, must_contain: str) -> None:
    """The gate must block, and its reason must contain the given keyword (so it did not block for some other cause)."""
    check(name, rc != 0 and must_contain in out,
          f"rc={rc} expected to contain {must_contain!r}\n{out}")


def expect_pass(name: str, out: str, rc: int) -> None:
    check(name, rc == 0, f"rc={rc}\n{out}")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

PRD_PATH = "product/prds/product/flowselftest.md"

PRD = """# selftest synthetic requirement

## Requirement description
- Push switch X: when on, a triggered event is pushed; when off it is not; the value persists across a refresh
- Threshold: the user may enter 1-720 (hours), which sets the aggregation window for pushes

## Acceptance criteria
| Clause | How it is judged |
| --- | --- |
| AC-001 | on / off / persist all behave correctly, and the change really takes effect at runtime |
| AC-002 | the threshold accepts 1-720; 0 / 721 / non-numeric / empty are rejected with a clear message |

## Hard constraints
- while the switch is off the threshold takes no part in the decision

## Risks
- the threshold is in hours, so end-to-end waiting is expensive; this round reads the backend model instead

## Open questions
- None: the combination state is covered by the CON-combo constraint and registered in the test points
"""

SCOPE_BAD_NO_CLAUSE = """# selftest gap analysis

- Requirement type: product
- Requirement source: product/prds/product/flowselftest.md
- Baseline: the AC clauses in the PRD's acceptance criteria section

## Gap list
- new switch X: on = push, off = no push

## Risks
TBD

## Open questions
- none
"""

SCOPE_BAD_PLACEHOLDER = """# selftest scope

- Requirement type: product
- Requirement source: product/prds/product/flowselftest.md
- Baseline: the AC clauses in the PRD's acceptance criteria section

## Gap list
- AC-001 new switch X: on = push, off = no push
- AC-002 threshold input, range 1-720

## Risks
TBD

## Open questions
- none
"""

SCOPE_GOOD = """# selftest scope

- Requirement type: product
- Requirement source: product/prds/product/flowselftest.md
- Baseline: the AC clauses in the PRD's acceptance-criteria section

## Gap list
- AC-001 adds switch X: on = push, off = no push
- AC-002 adds a threshold input, range 1-720

## Hard constraints
- [[CON-combo]] the threshold does not apply while the switch is off

## Risks
- AC-001 and AC-002 interact: the combined state is undefined in the requirement, so behavior is ambiguous
- The 720 upper bound needs consistent handling on both sides

## Open questions
- none: the PRD defines both clauses and the upstream review left nothing open
"""

ENUM_DOC = """# selftest enums

## Enum list
| Enum | Value domain |
| --- | --- |
| File family | A, B, C |
| Channel type | X, Y |

## Risks
- the combination state of the two enums is undefined

## Open questions
- None: review left nothing open (see the upstream PRD)
"""

MODEL_BAD_KEYS = """feature: flowselftest
toggles:
  - id: push-switch
    name: Push switch X
number_inputs:
  - id: threshold
invariants:
  - id: CON-x
    desc: key name is wrong (should be text)
"""

MODEL_GOOD = """feature: flowselftest
jira: SELFTEST-1

controls:
  - id: push-switch
    name: Push switch X
    kind: toggle
    default: off

  - id: threshold
    name: Threshold
    kind: number_input
    domain: {min: 1, max: 720, unit: hour}

effect_chains:
  - control: push-switch
    path: [admin_ui, subscription_store, push_worker]
    cache: [worker_in_memory]

invariants:
  - id: CON-combo
    text: while the switch is off the threshold takes no effect

waivers: []
"""

# V1/V2: a domain's own id family (>=3 members and a hyphen in the prefix) plus external-document citations in prose
OWN_NUMBERING = """# selftest own numbering

## Product rules
| Id | Rule |
| --- | --- |
| RULE-ST-001 [[CON-RULE-ST-001]] | the switch controls whether events are pushed |
| RULE-ST-002 [[CON-RULE-ST-002]] | the threshold range is 1-720 |
| RULE-ST-003 [[CON-RULE-ST-003]] | while the switch is off the threshold takes no effect |

## Risks
- the combination state of the three rules is not defined in the requirement
- the execution account must meet the access limits of PRD AC-99 (cites an external document, not this requirement's clause)

## Open questions
- None: review left nothing open (see the upstream PRD review record)
"""

# V2: the ids inside a review document are process items, not requirement clauses
REVIEW_DOC = """# selftest case design review

## Findings
| Id | Status | Severity | Location | Note |
| --- | --- | --- | --- | --- |
| DR-ST-001 | resolved | High | 01-cases.md | both sides of the boundary are covered |
| DR-ST-002 | resolved | Medium | 01-cases.md | scenario types are valid |
| DR-ST-003 | deferred | Low | 00-scope.md | the combination state is ambiguous, waiting on the PM |

## Risks
- until DR-ST-003 settles, the combination assertion stays Conditional

## Open questions
- None: the other two are resolved (see the table above)
"""

CASE_ROWS = [
    ("TC-FS-001", "AC-001", "happy path", "switch", "a triggered event is pushed once the switch is on", "P0",
     "a comment exists and the endpoint is valid", "1. turn switch X on 2. Save 3. trigger an event",
     "[Layer 2] Save returns 200 [Layer 3] DOM final state: switch on, save confirmed [Layer 4] the push arrives; OBL-push-switch-on"),
    ("TC-FS-002", "AC-001", "negative path", "switch", "no push arrives while the switch is off", "P0", "same as above",
     "1. turn switch X off 2. Save 3. trigger an event",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: switch off, save confirmed [Layer 4] no push arrives; OBL-push-switch-off"),
    ("TC-FS-003", "AC-001", "happy path", "switch", "the switch reads back the same after a refresh", "P1", "same as above",
     "1. Save 2. refresh the page",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: still the saved value after refresh [Layer 4] nothing reverts; OBL-push-switch-persist"),
    ("TC-FS-004", "AC-001", "happy path", "switch", "the config really takes effect at runtime (not only persisted)", "P0", "same as above",
     "1. change the switch 2. trigger an event without restarting",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: the new value reads back [Layer 4] pushes follow the new value; OBL-push-switch-effect-takes-effect"),
    ("TC-FS-005", "AC-001", "happy path", "switch", "subscription_store reads the changed value", "P1", "same as above",
     "1. change the switch and save 2. read the store",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: the new value reads back [Layer 4] the store reads the new value; OBL-push-switch-effect-consumer-subscription_store"),
    ("TC-FS-006", "AC-001", "happy path", "switch", "push_worker reads the changed value", "P1", "same as above",
     "1. change the switch and save 2. read the worker config",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: the new value reads back [Layer 4] the worker reads the new value; OBL-push-switch-effect-consumer-push_worker"),
    ("TC-FS-007", "AC-001", "happy path", "switch", "the worker's in-memory cache expires after the change", "P1", "same as above",
     "1. change the switch and save 2. trigger an event without restarting the worker",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: the new value reads back [Layer 4] the cache expires and pushes follow the new value; OBL-push-switch-effect-cache-worker_in_memory"),
    ("TC-FS-008", "AC-002", "boundary", "threshold", "the lower bound 1 saves and takes effect", "P0", "same as above",
     "1. enter 1 2. Save 3. trigger",
     "[Layer 2] Save returns 200 [Layer 3] DOM final state: 1 shown, save confirmed [Layer 4] takes effect as 1; OBL-threshold-boundary_min"),
    ("TC-FS-009", "AC-002", "boundary", "threshold", "the upper bound 720 saves and takes effect", "P0", "same as above",
     "1. enter 720 2. Save 3. trigger",
     "[Layer 2] Save returns 200 [Layer 3] DOM final state: 720 shown, save confirmed [Layer 4] takes effect as 720; OBL-threshold-boundary_max"),
    ("TC-FS-010", "AC-002", "business error", "threshold", "a threshold of 0 is rejected with a clear message", "P0", "same as above",
     "1. enter 0 2. Save",
     "[Layer 2] no request is sent, or the response fails [Layer 3] DOM final state: the error \"range 1-720\" shows [Layer 4] the config is unchanged; OBL-threshold-invalid_below_min"),
    ("TC-FS-011", "AC-002", "business error", "threshold", "a threshold of 721 is rejected with a clear message", "P0", "same as above",
     "1. enter 721 2. Save",
     "[Layer 2] no request is sent, or the response fails [Layer 3] DOM final state: the error \"range 1-720\" shows [Layer 4] the config is unchanged; OBL-threshold-invalid_above_max"),
    ("TC-FS-012", "AC-002", "business error", "threshold", "a non-numeric threshold is rejected with a clear message", "P1", "same as above",
     "1. enter abc 2. Save",
     "[Layer 2] Save fails [Layer 3] DOM final state: an error message shows [Layer 4] the config is unchanged; OBL-threshold-invalid_nonnumeric"),
    ("TC-FS-013", "AC-002", "business error", "threshold", "an empty threshold is rejected with a clear message", "P1", "same as above",
     "1. clear the field 2. Save",
     "[Layer 2] Save fails [Layer 3] DOM final state: the error \"cannot be empty\" shows [Layer 4] the config is unchanged; OBL-threshold-empty"),
    ("TC-FS-014", "AC-001", "negative path", "combination", "the threshold takes no effect while the switch is off", "P0", "same as above",
     "1. turn the switch off 2. change the threshold and save 3. trigger an event",
     "[Layer 2] Save succeeds [Layer 3] DOM final state: the threshold plays no part in the decision [Layer 4] the threshold is inert and nothing is pushed; OBL-CON-combo CON-combo"),
]

RISK_BLOCK = """
## Risks and uncovered areas
- the worker cache TTL was not proven from code, and TC-FS-007 relies on a manual wait, so a timing false negative is possible
- the threshold is in hours, so TC-FS-008/009 need >=1h end to end; this round reads the backend model plus worker logs instead
"""


def cases_md(cols: int = 10) -> str:
    """cols=10 is the canonical layout; cols=7 reproduces \"rows are silently dropped when columns are short\"."""
    if cols == 10:
        hdr = "| Case ID | Clause | Scenario | Module | Title | Priority | Preconditions | Steps | Expected result | Execution owner |"
        sep = "|" + "---|" * 10
        body = "\n".join("| " + " | ".join([*r, "Playwright"]) + " |" for r in CASE_ROWS)
    else:
        hdr = "| Case ID | Title | Priority | Precondition | Steps | Expected result | Execution owner |"
        sep = "|" + "---|" * 7
        body = "\n".join(
            f"| {r[0]} | {r[4]} | {r[5]} | {r[6]} | {r[7]} | {r[8]} | Playwright |" for r in CASE_ROWS)
    return f"# selftest cases\n\n## Functional test cases\n\n{hdr}\n{sep}\n{body}\n{RISK_BLOCK}"


PROBES = """feature: flowselftest
vars:
  env: staging
probes:
  - id: switch-config-shape
    desc: synthetic probe (no real environment is touched), used only to verify the diff gate
    cmd: python3 -c "import json;print(json.dumps({'data':{'endpoints':[{'version':'v1','push_enabled':True,'threshold':24}]}}))"
    extract: .data.endpoints
    sort_by: version
    keep: [version, push_enabled, threshold]
expected_changes: []
"""

SPEC = """import { test, expect } from '@playwright/test'

// TC-FS-001
test('TC-FS-001 a push arrives once the switch is on', async ({ page }) => {
  await page.goto('/settings')
  await page.getByTestId('push-switch').check()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved')).toBeVisible()
  await expect(page.getByTestId('push-switch')).toBeChecked()
})

// TC-FS-002
test('TC-FS-002 nothing is pushed while the switch is off', async ({ page }) => {
  await page.goto('/settings')
  await page.getByTestId('push-switch').uncheck()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved')).toBeVisible()
  await expect(page.getByTestId('push-switch')).not.toBeChecked()
})
"""

API_YML = """config:
  name: flowselftest api
teststeps:
      - name: "TC-FS-005 subscription_store reads the new value"
    request:
      method: GET
      url: "/v1/settings"
    validate:
      - check: status_code
        assert: equals
        expect: 200
      - check: body.data.push_enabled
        assert: equals
        expect: true
      - {check: '${rt($response)}', comparator: less_than, expect: 700}
"""


def stub_yml() -> str:
    """Homogeneous hollow shell: N steps assert exactly the same things — G5 must see through it."""
    ids = [r[0] for r in CASE_ROWS[2:]]
    steps = "\n".join(f"""  - name: "{i} coverage"
    request:
      method: GET
      url: "/v1/settings"
    validate:
      - check: status_code
        assert: equals
        expect: 200
      - {{check: '${{rt($response)}}', comparator: less_than, expect: 700}}""" for i in ids)
    return f"config:\n  name: stub\nteststeps:\n{steps}\n"


def manifest(waiver_key: str = "case_id", drop_approver: bool = False) -> str:
    ids = [r[0] for r in CASE_ROWS[2:]]
    w = []
    for i in ids:
        e = {waiver_key: i, "reason": "synthetic selftest feature, example scripts only", "date": "2026-08-19"}
        if not drop_approver:
            e["approved_by"] = "selftest"
        w.append(e)
    return json.dumps({
        "feature": F, "build": "001", "default_profile": "full",
        "profiles": {"full": {"desc": "full run"}},
        # The manifest must list every case in the SoT — the drift check added on 2026-08-20 caught this fixture
        # lying: the manifest listed 3 rows while the case markdown held 14, so the manifest-driven gates
        # (field_matrix / waivers / the negative-control ledger) were blind to the other 11.
        "functional_cases": [
            {"case_id": r[0], "title": r[4], "priority": r[5],
             "execution_type": "Playwright"}
            for r in CASE_ROWS
        ],
        "api_cases": [{"case_id": "TC-FS-005", "title": "settings read model", "priority": "P1"}],
        # A declared matrix is a promise the report has to keep (CLOSE-GATE-15)
        "matrix": {"browsers": ["chromium", "firefox"], "locales": ["zh-CN", "en-US"],
                   "default_locale": "zh-CN"},
        "field_matrix": [
            {"field_path": "data.push_enabled", "endpoint": "GET /v1/settings", "data_type": "bool",
             "priority": "P0", "status": "covered", "covered_by_api_case": "TC-FS-005",
             "file": f"{INTEG}/99-api.yml", "locator": "body.data.push_enabled"},
            {"field_path": "ui.push-switch", "endpoint": "UI /settings", "data_type": "bool",
             "priority": "P0", "status": "covered", "covered_by_api_case": "TC-FS-001",
             "file": f"{SPECS}/switch.spec.ts", "locator": "getByTestId('push-switch')"},
        ],
        "automation_waivers": w,
    }, ensure_ascii=False, indent=2)


REVIEW_DESIGN = """# selftest case design review

- Reviewer: selftest-reviewer
- Reviewing node: case-design
- Review inputs: requirement clauses / test points / case table (never implementation code, per contract)

## Checklist
| Check | Decision | Evidence |
| --- | --- | --- |
| every requirement clause turned into a case | Pass | AC-001 in TC-FS-001 / TC-FS-004, AC-002 in TC-FS-008 / TC-FS-011 |
| test-points obligations fully covered | Pass | all 14 obligations map to TC-FS-001..TC-FS-014 |
| boundaries covered as pairs | Pass | TC-FS-008 / TC-FS-009 pair with TC-FS-010 / TC-FS-011 |
| does it verify the change really takes effect, not only persistence | Pass | TC-FS-004 Layer 4 covers the runtime chain |

## Findings
- Zero findings: this round checked clause mapping, obligation wiring, both sides of each boundary and the effect chain, and found nothing blocking
- Check point 1: AC-001 -> TC-FS-001 / TC-FS-002 / TC-FS-003
- Check point 2: AC-002 -> TC-FS-008 / TC-FS-009 / TC-FS-010 / TC-FS-011
- Check point 3: OBL-push-switch-effect-takes-effect -> TC-FS-004, and OBL-CON-combo -> TC-FS-014

## Decision
Pass
"""

REVIEW_EXEC = """# selftest execution design review

- Reviewer: selftest-reviewer-2
- Reviewing node: execution-design
- Review inputs: manifest / execution design document / existing scripts (wire-level implementation design)

## Checklist
| Check | Decision | Evidence |
| --- | --- | --- |
| the field matrix points at real locators | Pass | the two field_matrix rows map to TC-FS-005 and TC-FS-001 scripts |
| API cases land in HTTPRunner | Pass | TC-FS-005 maps to the integration case 99-api.yml |
| automation ownership is executable | Pass | TC-FS-001 / TC-FS-002 map to Playwright scripts |
| what was not built is explicitly waived | Pass | TC-FS-003 through TC-FS-014 are all in the manifest waiver list with approved_by |

## Findings
- Zero findings: field matrix, script mapping and waiver list were checked item by item, nothing blocking
- Check point 1: data.push_enabled is asserted in TC-FS-005
- Check point 2: ui.push-switch is asserted in TC-FS-001
- Check point 3: OBL-threshold-boundary_max maps to TC-FS-009

## Decision
Pass
"""

EXEC_DESIGN = f"""# selftest execution design

## Execution design scope
- 14 functional cases + 1 API case

## Functional case ownership mapping
| Case ID | Owner | File |
| --- | --- | --- |
| TC-FS-001 | Playwright | {SPECS}/switch.spec.ts |
| TC-FS-002 | Playwright | {SPECS}/switch.spec.ts |
| TC-FS-005 | HTTPRunner | {INTEG}/99-api.yml |

## API test cases
| Case ID | Endpoint | Note |
| --- | --- | --- |
| TC-FS-005 | GET /v1/settings | the read model returns the changed push_enabled |

## Field coverage matrix
See the manifest field_matrix: data.push_enabled and ui.push-switch are both covered

## Automation file mapping
- {SPECS}/switch.spec.ts
- {INTEG}/99-api.yml

## Execution profile plan
- full: all 14 cases

## Risks and uncovered areas
- the threshold is in hours, so end-to-end waiting is replaced by worker logs and a timing false negative is possible
"""


def verdict_table(prefix: str = "") -> str:
    rows = ["| Case ID | Verdict | Evidence |", "| --- | --- | --- |"]
    rows += [f"| {r[0]} | PASS | {REPORTS}/baselines/before.json |" for r in CASE_ROWS]
    return prefix + "\n".join(rows)


def exec_report(total: int = 14) -> str:
    return f"""# selftest execution report 2026-08-19

## Execution profile
- full

## Test results
- case total {total}: 14 PASS / 0 FAIL

## Per-case results
{verdict_table()}

## Lighthouse performance monitoring
LH_OPT_OUT: synthetic selftest feature, no real page to register

## Visual report
- local: [flowselftest-full-qa-report-2026-08-19.html](flowselftest-full-qa-report-2026-08-19.html)
UPLOAD_BLOCKED: synthetic selftest feature, synthetic reports are not uploaded

## Risks and uncovered areas
- 11 automation items are explicitly waived in the manifest; a real requirement must add the scripts
"""


FINAL_REPORT = f"""# selftest final test report

## Test scope
- 14 functional cases (AC-001 / AC-002)
- Browser matrix: chromium, firefox; locales: zh-CN, en-US
- Out of scope: performance, security, persistence (synthetic feature, no real service)

## Execution profile
- full

## Test results
- case total 14: 14 PASS / 0 FAIL / 0 BLOCKED

## Per-case results
{verdict_table()}

## Coverage summary
- clauses AC-001 / AC-002 fully covered; obligations 14/14; automation 3/14 plus 11 explicit waivers

## Coverage detail
- behavior diff: 0 unexpected differences between before and after

## Assertion-strength lint summary
- mode: strict，new vs baseline 0

## Manual release checklist
| Check | Decision | Evidence |
| --- | --- | --- |
| release preconditions | Confirmed | selftest 2026-12-13 re-checked that the environment is reachable |
| rollback | Pass | rollback script is in RUNBOOK section 6 |
| monitoring and alerting | Pass | dashboard screenshot selftest-dashboard.png |

## Lighthouse performance monitoring
LH_OPT_OUT: synthetic selftest feature, no real page to register

## Performance results
| Scenario | Type | p95 | Error rate | rps | Verdict |
| --- | --- | --- | --- | --- | --- |
| smoke | smoke | 88ms | 0 | 42.7 | pass |

## Defect list
- no defects: synthetic selftest requirement

## Unverified dimensions
| Dimension | Why it is not verified | Impact of the gap | Risk accepted by | Re-test trigger |
| --- | --- | --- | --- | --- |
| Performance | synthetic feature, no real traffic | a slow endpoint would not be caught | maintainer | a real service is wired in |
| Security | no auth backend in the fixture | privilege and injection defects stay unverified | maintainer | a real auth model exists |

## Release verdict
- ready to ship within the declared scope; performance and security are unverified (see Unverified dimensions)

## Risks and uncovered areas
- 11 automation items are explicitly waived; a real requirement must add the scripts before trusting regression
"""


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

def cleanup() -> None:
    for rel in [FUNC, REPORTS, API, SPECS, INTEG, "tests/ui/flowselftest", "tests/api/flowselftest"]:
        shutil.rmtree(os.path.join(ROOT, rel), ignore_errors=True)
    for rel in [WF, PRD_PATH, f"{GAP}/01-gap-analysis.md", "qa.runners.selftest.yaml"]:
        try:
            os.remove(os.path.join(ROOT, rel))
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Main flow
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="keep the artifacts afterwards, for debugging")
    args = ap.parse_args()

    for rel in (FUNC, PRD_PATH):
        if os.path.exists(os.path.join(ROOT, rel)):
            print(f"[ERR] {rel} already exists — clean it up before running (leftover from an earlier --keep?)")
            return 2

    print(f"=== qa flow self-test (feature={F}) ===\n")

    # ---- Environment check: doctor must decide per phase, and the design phase must not require a browser ----
    print("[0] doctor · environment check")
    rc, out = sh([sys.executable, "scripts/qa-doctor.py", "--for", "design", "--json"])
    detail = out
    try:
        report = json.loads(out)
        ok = rc == 0 and report.get("target") == "design" and isinstance(report.get("items"), list)
    except json.JSONDecodeError:
        ok = False
    check("doctor passes in the design phase (no browser required)", ok, detail)

    try:
        # ---- Defect F1: a brand-new requirement has no functional directory yet, and G1/G2 used to return [] silently ----
        print("[1] gap-analysis · brand-new feature, no functional directory")
        write(PRD_PATH, PRD)          # the requirement has to land first, otherwise its source cannot be resolved
        write(f"{GAP}/01-gap-analysis.md", SCOPE_BAD_NO_CLAUSE)
        qa("enter", F, "gap-analysis")
        rc, out = qa("complete", F, "gap-analysis", "--artifact", f"{GAP}/01-gap-analysis.md")
        expect_block("F1 must block when no clause ids exist (direct path check as a fallback)", out, rc, "declare no clause ids")
        expect_block("G2 must block a placeholder section", out, rc, "holds only a placeholder")
        os.remove(os.path.join(ROOT, f"{GAP}/01-gap-analysis.md"))

        # ---- G1/G2 when the functional directory already exists ----
        print("\n[2] gap-analysis · functional directory already exists")
        write(f"{FUNC}/00-scope.md", SCOPE_BAD_PLACEHOLDER)
        rc, out = qa("complete", F, "gap-analysis", "--artifact", f"{FUNC}/00-scope.md")
        expect_block("G2 must block a TBD in the risks / open items section", out, rc, "holds only a placeholder")
        write(f"{FUNC}/00-scope.md", SCOPE_GOOD)
        rc, out = qa("complete", F, "gap-analysis", "--artifact", f"{FUNC}/00-scope.md")
        expect_pass("gap-analysis passes on a compliant artifact", out, rc)

        # ---- V1/V2/V3: G1's clause vocabulary (found while validating against a real requirement) ----
        print("\n[2b] G1 clause vocabulary")
        write(f"{FUNC}/00-own-numbering.md", OWN_NUMBERING)
        write(f"{FUNC}/00-case-review-design.md", REVIEW_DOC)
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g1({F!r}),ensure_ascii=False,default=str))"])
        try:
            g1r = json.loads(out)
        except Exception:
            g1r = {}
        check("V1 a domain's own numbering family is recognized (RULE-ST-001..003)",
              "RULE-ST" in (g1r.get("prefixes") or []), out)
        check("V1 a single-segment prefix like P0/P1 is never taken as a clause",
              not any(p in (g1r.get("prefixes") or []) for p in ("P", "L", "B", "Q")), out)
        check("V2 a clause quoted in prose counts as an external reference, not as coverage",
              "AC-99" in (g1r.get("external_refs") or []), out)
        check("V1 a [[CON-x]] anchor is never taken as a new clause family (the same rule would count twice)",
              "CON-RULE-ST" not in (g1r.get("prefixes") or [])
              and not any(str(c).startswith("CON-") for c in (g1r.get("unreferenced") or [])), out)
        check("V2 a DR-ST-00x in a review document is not a requirement clause",
              not any(str(c).startswith("DR-") for c in (g1r.get("unreferenced") or [])), out)
        rc, out = sh([sys.executable, "scripts/qa-gates.py", "sections", F])
        check("V3 a single-gate subcommand never prints a fake zero for gates it did not run",
              "G1" not in out and "document(s)" not in out, out)
        for f_ in ("00-own-numbering.md", "00-case-review-design.md"):
            os.remove(os.path.join(ROOT, FUNC, f_))

        # ---- V4: the bypass path (a real hole measured on 2026-08-20) ----
        # INITIAL_NODES allows starting straight at case-design while CLOSE-GATE-03 used to require neither
        # gap-analysis nor test-points → the whole obligation machinery could be bypassed and the requirement still closed.
        print("\n[2c] bypass path")
        write(f"{FUNC}/01-cases.md", cases_md(cols=10))
        rc, out = sh(["bash", "scripts/qa.sh", "enter", F + "-bypass", "case-design"])
        _bp = F + "-bypass"
        os.makedirs(os.path.join(ROOT, "tests/qa/functional", _bp), exist_ok=True)
        write(f"tests/qa/functional/{_bp}/00-scope.md", SCOPE_GOOD)
        write(f"tests/qa/functional/{_bp}/01-cases.md", cases_md(cols=10))
        rc, out = qa("complete", _bp, "case-design", "--artifact",
                     f"tests/qa/functional/{_bp}/01-cases.md", "--author", "selftest-bypass")
        expect_block("V4 starting at case-design without a test-points must block (never pass silently)",
                     out, rc, "missing test-points")
        shutil.rmtree(os.path.join(ROOT, "tests/qa/functional", _bp), ignore_errors=True)
        for _f in (f"tests/qa/workflows/{_bp}.json",):
            try:
                os.remove(os.path.join(ROOT, _f))
            except OSError:
                pass
        os.remove(os.path.join(ROOT, FUNC, "01-cases.md"))

        # ---- test-points ----
        print("\n[3] test-points")
        rc, out = qa("complete", F, "test-points", "--artifact", f"{FUNC}/00-scope.md")
        expect_block("a missing test-points must block", out, rc, "missing test-points")

        # Defect F4: unknown top-level keys were ignored silently / a missing `text` on invariants raised a raw KeyError
        write(f"{FUNC}/00-test-points.yaml", MODEL_BAD_KEYS)
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("F4 an unrecognized top-level key must be reported (it used to be ignored silently)", "unrecognized top-level key" in out, out)
        check("F4 an invariant without text must be an error, not a KeyError",
              "missing id or text" in out and "Traceback" not in out, out)
        rc, out = qa("complete", F, "test-points", "--artifact", f"{FUNC}/00-test-points.yaml")
        check("a structurally broken model must block (0 obligations / cannot derive)",
              rc != 0 and ("could not derive obligations" in out or "0 obligation" in out), out)

        # V9: a new requirement must not skip test-points (both bypass paths have to be closed).
        # An already-shipped requirement may be explicitly exempted (with a date and a reason), but a new domain always needs one — the mechanism guards whatever comes next.
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", "brandnew_unregistered"])
        check("V9 a new, unregistered domain without a model must be an error (never pass silently)",
              rc != 0 and ("missing test-points" in out or "domain directory does not exist" in out), out)

        # V8: reconciliation between the requirement's enums and the model's controls.
        # Measured in the 2026-08-20 redo round: building the model twice for the same requirement derived 22 versus 47 obligations —
        # every missing one was a control the requirement's enum list declared but the model never built. The obligation machinery guarantees
        # "a modeled element gets cases", not "every element in the requirement is modeled".
        write(f"{FUNC}/00-enums.md", ENUM_DOC)
        write(f"{FUNC}/00-test-points.yaml", MODEL_GOOD)   # no file-format control here
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("V8 an element in the requirement's enum list with no control in the model must be reported (otherwise it gets zero cases)",
              "have no corresponding control" in out, out)
        os.remove(os.path.join(ROOT, FUNC, "00-enums.md"))

        # Defect F3: a declared max never derived an upper-bound obligation
        write(f"{FUNC}/00-test-points.yaml", MODEL_GOOD)
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("F3 a number_input with a declared max must derive the upper-bound obligation",
              "OBL-threshold-boundary_max" in out and "OBL-threshold-invalid_above_max" in out, out)
        rc, out = qa("complete", F, "test-points", "--artifact", f"{FUNC}/00-test-points.yaml")
        expect_pass("test-points passes on a compliant artifact", out, rc)

        # ---- case-design ----
        print("\n[4] case-design")
        # Defect F2: a case table with too few columns was dropped wholesale, so coverage was falsely 0
        write(f"{FUNC}/01-cases.md", cases_md(cols=7))
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("F2 a case row with too few columns must be reported (it used to be dropped silently)", "column(s)" in out, out)

        write(f"{FUNC}/01-cases.md", cases_md(cols=10))
        rc, out = qa("complete", F, "case-design", "--artifact", f"{FUNC}/01-cases.md",
                     "--author", "selftest-author")
        expect_pass("case-design passes at full coverage (obligations 14/14)", out, rc)

        # ---- case-review-design: baseline `before` + C1 structural rules ----
        print("\n[5] case-review-design")
        write(f"{REPORTS}/review-design.md", REVIEW_DESIGN)
        rc, out = qa("complete", F, "case-review-design",
                     "--artifact", f"{REPORTS}/review-design.md",
                     "--reviewer", "selftest-reviewer", "--decision", "Pass")
        expect_block("a missing `before` behavior snapshot must block", out, rc, "behavior-snapshot probe declaration")

        write(f"{FUNC}/00-baseline-probes.yaml", PROBES)
        rc, out = sh([sys.executable, "scripts/baseline.py", "capture", F, "--label", "before"])
        check("the `before` baseline snapshot can be captured", rc == 0, out)

        # Defect F7: an illegal scenario type did not block, so C10's input-control coverage verdict went silently dead
        bad = cases_md(cols=10).replace("| boundary |", "| boundary value |")
        write(f"{FUNC}/01-cases.md", bad)
        rc, out = sh(["npx", "tsx", "scripts/lint-case-design.ts", "--files", f"{FUNC}/01-cases.md"])
        check("F7 with an illegal scenario type C10 must say \"cannot be decided\" instead of reporting missing cases",
              "cannot be decided" in out, out)
        rc, out = qa("complete", F, "case-review-design",
                     "--artifact", f"{REPORTS}/review-design.md",
                     "--reviewer", "selftest-reviewer", "--decision", "Pass")
        expect_block("F7 an illegal scenario type must block (every other rule depends on it)", out, rc, "is invalid (only")

        write(f"{FUNC}/01-cases.md", cases_md(cols=10))
        rc, out = qa("complete", F, "case-review-design",
                     "--artifact", f"{REPORTS}/review-design.md",
                     "--reviewer", "selftest-reviewer", "--decision", "Pass")
        expect_pass("case-review-design passes", out, rc)

        # ---- execution-design ----
        print("\n[6] execution-design")
        write(f"{SPECS}/switch.spec.ts", SPEC)
        write(f"{INTEG}/99-api.yml", API_YML)
        write(f"{API}/04-execution-manifest.json", manifest())
        write(f"{REPORTS}/execution-design.md", EXEC_DESIGN)
        qa("enter", F, "execution-design")
        rc, out = qa("complete", F, "execution-design",
                     "--artifact", f"{REPORTS}/execution-design.md",
                     "--manifest", f"{API}/04-execution-manifest.json",
                     "--author", "selftest-architect")
        expect_pass("execution-design passes", out, rc)

        write(f"{REPORTS}/review-execution.md", REVIEW_EXEC)
        rc, out = qa("complete", F, "case-review-execution",
                     "--artifact", f"{REPORTS}/review-execution.md",
                     "--reviewer", "selftest-reviewer-2", "--decision", "Pass")
        expect_pass("case-review-execution passes", out, rc)

        # ---- automation: G5 ----
        print("\n[7] automation · G5 automation coverage")
        write(f"{API}/04-execution-manifest.json", json.dumps(
            {**json.loads(manifest()), "automation_waivers": []}, ensure_ascii=False, indent=2))
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_block("G5 must block when a case is marked for automation but no script exists", out, rc, "referenced by no script")

        # V6: a field_path declared in field_matrix must actually be asserted in the script ([F-MATRIX]).
        # Measured on 2026-08-20: field_path only ever appeared inside error messages and was never compared against the scripts —
        # so when an assertion pointed at the wrong field ("the value is somewhere" instead of "the value is on that field"),
        # lint-spec-assertions / G5 / lint-spec-fidelity all passed.
        bad = json.loads(manifest())
        bad["field_matrix"].append({
            "field_path": "data.never_asserted_anywhere", "endpoint": "GET /v1/settings",
            "data_type": "string", "priority": "P1", "status": "covered",
            "covered_by_api_case": "TC-FS-005",
            "file": f"{INTEG}/99-api.yml", "locator": "body.data.never_asserted_anywhere"})
        write(f"{API}/04-execution-manifest.json", json.dumps(bad, ensure_ascii=False, indent=2))
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_block("V6 a field_matrix field the script never asserts must block ([F-MATRIX])",
                     out, rc, "F-MATRIX")
        write(f"{API}/04-execution-manifest.json", manifest())

        # V7: red-light self-proof (layer 4). A false proof must be caught — it is the only mechanism that shows an assertion really goes red.
        import importlib.util as _u
        _s = _u.spec_from_file_location("nc", os.path.join(ROOT, "scripts/negative-control.py"))
        _nc = _u.module_from_spec(_s)
        _s.loader.exec_module(_nc)
        good = {"case_id": "TC-FS-001", "mutation": "m1", "went_red": True,
                "red_reason": "field X landed in the wrong place", "expect_reason_contains": "wrong place",
                "produced_by": "runner --prove"}
        check("V7 a valid negative-control record passes", _nc.valid_record(good)[0] is True, str(_nc.valid_record(good)))
        for lbl, mut in (
            ("did not go red (the assertion has no power)", {"went_red": False}),
            ("went red for the wrong reason (the TC-D-002 shape)", {"red_reason": "a different reason: connection timeout"}),
            ("filled in by hand (no produced_by)", {"produced_by": ""}),
            ("no expected failure reason declared", {"expect_reason_contains": ""}),
            ("exempt without a reason", {"exempt": True, "exempt_reason": ""}),
        ):
            ok, why = _nc.valid_record({**good, **mut})
            check(f"V7 false proof must be caught: {lbl}", ok is False, f"it was let through, why={why}")

        # Give the synthetic feature a **valid** ledger — this also exercises the gates' passing path
        write(f"{REPORTS}/negative-controls.json", json.dumps({"records": [
            {"case_id": cid, "mutation": "flip-asserted-value",
             "mutation_desc": "flip the asserted value to something wrong",
             "went_red": True, "red_reason": "assertion failed: the value does not match",
             "expect_reason_contains": "does not match",
             "observed_at": "2026-08-19T00:00:00+08:00",
             "produced_by": "selftest fixture"}
            for cid in ("TC-FS-001", "TC-FS-002", "TC-FS-005")
        ]}, ensure_ascii=False, indent=2))

        # V10: a waiver is not a way to pass. Measured on 2026-08-20: waiving all 3 obligations with \"just don't want to write it\"
        # made case-design pass outright (0 covered / 3 waived / 0 uncovered / exit 0).
        _wp = "waiveselftest"
        os.makedirs(os.path.join(ROOT, "tests/qa/functional", _wp), exist_ok=True)
        for lbl, reason, expect in (
            ("a refusal-style reason", "just don't want to write it", "unacceptable reason"),
            ("a valid reason but 100% waived", "the downstream service is not deployed to the test environment yet, so the trigger cannot be constructed this round", "entirely by waiver"),
        ):
            write(f"tests/qa/functional/{_wp}/00-test-points.yaml",
                  "feature: waiveselftest\ncontrols:\n  - id: sw\n    name: push switch\n"
                  "    kind: toggle\ninvariants: []\nwaivers:\n"
                  + "".join(f"  - {{obligation: OBL-sw-{k}, reason: {reason}, "
                            f"approved_by: selftest, date: 2026-08-20}}\n"
                            for k in ("on", "off", "persist")))
            rc, out = sh([sys.executable, "scripts/derive-obligations.py", _wp])
            check(f"V10 waiver abuse must block: {lbl}", rc != 0 and expect in out, out)
        shutil.rmtree(os.path.join(ROOT, "tests/qa/functional", _wp), ignore_errors=True)

        # V11: homogeneous stubs across files — a per-file threshold can be dodged by splitting into small files
        for i in range(3):
            steps = "\n".join(
                f'  - name: "TC-ST-{i*4+j:03d} cover"\n    request: {{method: GET, url: "/v1/x"}}\n'
                f'    validate:\n      - check: status_code\n        assert: equals\n'
                f'        expect: 200' for j in range(4))
            write(f"{INTEG}/8{i}-split.yml", f"config:\n  name: p{i}\nteststeps:\n{steps}\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json,glob;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"fs=sorted(glob.glob('{INTEG}/8*-split.yml'));"
                      "print(json.dumps(sum(len(v) for v in m.cross_file_stub_cases(fs).values())))"])
        try:
            n_stub = int(out.strip().splitlines()[-1])
        except Exception:
            n_stub = 0
        check("V11 homogeneous stubs split across small files are caught across files", n_stub >= 5, out)
        for i in range(3):
            os.remove(os.path.join(ROOT, INTEG, f"8{i}-split.yml"))

        # V13: what the negative-control gate requires must come from the case md (the SoT), never from the manifest.
        # Measured on 2026-08-20: the original read the manifest — trimming it to 3 entries took \"must self-prove\" from 8 down to 3,
        # so one deleted line bypassed the negative-control gate.
        _mf = json.loads(manifest())
        _full = len([c for c in _mf["functional_cases"]
                     if any(k in c["execution_type"].lower()
                            for k in ("playwright", "httprunner", "pytest"))])
        _mf["functional_cases"] = _mf["functional_cases"][:1]
        _mf["automation_waivers"] = []
        write(f"{API}/04-execution-manifest.json", json.dumps(_mf, ensure_ascii=False, indent=2))
        rc, out = sh([sys.executable, "scripts/negative-control.py", "check", F, "--json"])
        try:
            need = json.loads(out).get("required", -1)
        except Exception:
            need = -1
        check("V13 trimming the manifest never lowers what the negative-control gate requires (it comes from the SoT)",
              need >= _full, f"required={need} expected >= {_full}\n{out}")
        write(f"{API}/04-execution-manifest.json", manifest())

        # V14: a case the SoT needs automated but the manifest never registers → every manifest-driven gate goes blind on it
        _mf2 = json.loads(manifest())
        _mf2["functional_cases"] = [c for c in _mf2["functional_cases"]
                                    if c["case_id"] != "TC-FS-005"]
        write(f"{API}/04-execution-manifest.json", json.dumps(_mf2, ensure_ascii=False, indent=2))
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g5({F!r}),ensure_ascii=False,default=str))"])
        try:
            errs = json.loads(out).get("errors") or []
        except Exception:
            errs = []
        check("V14 a case present in the SoT but missing from the manifest must be reported (otherwise the gate cannot see it)",
              any("missing from the manifest" in e for e in errs), out)
        write(f"{API}/04-execution-manifest.json", manifest())

        # V15: an interface-layer case with a verdict must carry a verification payload (G6).
        # Review comment on 2026-08-20: interface automation that only says \"PASS + ticket id\" leaves the reader unable to tell which fields were compared
        # — a ticket id is not a payload. When this gate was switched on, nearly every existing interface case had zero payload.
        # The probe needs one case whose owner is the **interface layer** (HTTPRunner/Pytest): the synthetic feature's
        # 14 cases are all Playwright, and G6 does not apply to them (UI cases rely on screenshots, not a JSON payload).
        IFACE_CASE = (
            "# selftest interface cases\n\n## Functional test cases\n\n"
            "| Case ID | Clause | Scenario | Module | Title | Priority | Preconditions | Steps | Expected result | Execution owner |\n"
            + "|" + "---|" * 10 + "\n"
            "| TC-FS-015 | AC-001 | happy path | interface | the store reads back push_enabled | P0 | a ticket exists | 1. read the store |"
            " [Layer 3] DOM final state: the new value reads back; OBL-push-switch-effect-consumer-subscription_store | Pytest |\n"
            "\n## Risks and uncovered areas\n- probe case, verifying the G6 interface-evidence gate\n")
        write(f"{FUNC}/02-iface-cases.md", IFACE_CASE)
        write(f"{REPORTS}/_g6probe.md",
              "# probe\n\n| Case | Verdict |\n|---|---|\n| TC-FS-015 | PASS |\n")

        def g6probe():
            rc_, out_ = sh([sys.executable, "-c",
                            "import importlib.util as u,json;"
                            "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                            "m=u.module_from_spec(s);s.loader.exec_module(m);"
                            f"print(json.dumps(m.g6({F!r},['{REPORTS}/_g6probe.md']),"
                            "ensure_ascii=False,default=str))"])
            try:
                return json.loads(out_), out_
            except Exception:
                return {}, out_

        j6, raw = g6probe()
        check("V15 an interface-layer case with a verdict but no evidence payload must be reported (G6)",
              bool(j6.get("errors")) and j6.get("need") == 1, raw)

        os.makedirs(os.path.join(ROOT, REPORTS, "evidence"), exist_ok=True)
        write(f"{REPORTS}/evidence/TC-FS-015.json", json.dumps({
            "case_id": "TC-FS-015", "captured_at": "2026-08-20T00:00:00+00:00",
            "oracle": "probe",
            "how": {"runner": "curl", "endpoint": "GET /v1/settings", "read_back": "read data.push_enabled"},
            "request": {"method": "GET", "url": "/v1/settings"},
            "response": {"status": 200, "body": {"data": {"push_enabled": True}}},
            "asserted": {"data.push_enabled": {"expected": True, "actual": True}},
        }, ensure_ascii=False))
        j6b, raw_b = g6probe()
        check("V15 an evidence file with an asserted block passes", not j6b.get("errors"), raw_b)

        # A file is not a payload: an empty asserted block must be caught
        write(f"{REPORTS}/evidence/TC-FS-015.json",
              json.dumps({"case_id": "TC-FS-015", "asserted": {}}, ensure_ascii=False))
        j6c, raw_c = g6probe()
        check("V15 an evidence file that exists but holds an empty asserted block must be caught (a file is not a payload)",
              any("asserted" in e and "nothing usable" in e for e in (j6c.get("errors") or [])), raw_c)

        os.remove(os.path.join(ROOT, FUNC, "02-iface-cases.md"))
        os.remove(os.path.join(ROOT, REPORTS, "_g6probe.md"))
        shutil.rmtree(os.path.join(ROOT, REPORTS, "evidence"), ignore_errors=True)

        # V12: contradictory verdicts (the same case both PASS and FAIL)
        write(f"{REPORTS}/_cf1.md", "# A\n| Case | Verdict |\n|---|---|\n| TC-FS-001 | PASS |\n")
        write(f"{REPORTS}/_cf2.md", "# B\n| Case | Verdict |\n|---|---|\n| TC-FS-001 | FAIL |\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"r=m.g3({F!r},['{REPORTS}/_cf1.md','{REPORTS}/_cf2.md'],'quick');"
                      "print(json.dumps(r,ensure_ascii=False,default=str))"])
        try:
            j = json.loads(out)
        except Exception:
            j = {"errors": []}
        check("V12 the same case with both PASS and FAIL must block (an artifact submitted this round)",
              any("contradictory verdicts" in e for e in j.get("errors") or []), out)
        for f_ in ("_cf1.md", "_cf2.md"):
            os.remove(os.path.join(ROOT, REPORTS, f_))

        write(f"{INTEG}/98-stub.yml", stub_yml())
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_block("G5 must see through a homogeneous hollow shell", out, rc, "identical assertions")
        os.remove(os.path.join(ROOT, f"{INTEG}/98-stub.yml"))

        # Defect: the waiver only recognized case_id, so writing `case` silently failed and the error pointed the wrong way
        write(f"{API}/04-execution-manifest.json", manifest(waiver_key="case", drop_approver=True))
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g5({F!r}),ensure_ascii=False,default=str))"])
        check("a waiver without approved_by must report the missing field honestly", "approved_by" in out, out)

        write(f"{API}/04-execution-manifest.json", manifest(waiver_key="case"))
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_pass("writing the `case` key in a waiver must work too", out, rc)

        # ---- execution：baseline diff + G3/G4 ----
        print("\n[8] execution · behavior diff + G3/G4")
        write(f"{REPORTS}/execution-2026-08-19-full/result.md", exec_report())
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "full")
        expect_block("a missing `after` snapshot must block", out, rc, "the `after` behavior snapshot")

        sh([sys.executable, "scripts/baseline.py", "capture", F, "--label", "after"])
        # Inject an unexpected behavior change
        ap_ = os.path.join(ROOT, REPORTS, "baselines", "after.json")
        with open(ap_, encoding="utf-8") as fh:
            snap = json.load(fh)

        def flip(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k.endswith("push_enabled"):
                        o[k] = False
                    else:
                        flip(v)
            elif isinstance(o, list):
                for i in o:
                    flip(i)

        flip(snap)
        with open(ap_, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False, indent=2)
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "full")
        expect_block("behavior diff: an unexpected change must block", out, rc, "unexpected behavior changes")

        sh([sys.executable, "scripts/baseline.py", "capture", F, "--label", "after"])
        # G4: totals that do not add up
        write(f"{REPORTS}/execution-2026-08-19-full/result.md", exec_report(total=12))
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "full")
        expect_block("G4 a case total that does not add up must block", out, rc, "numbers disagree")

        write(f"{REPORTS}/execution-2026-08-19-full/result.md", exec_report())
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "release")
        expect_pass("execution passes (release profile)", out, rc)

        # ---- V5: verdict-word recognition (measured on 2026-08-20) ----
        print("\n[8b] verdict-word recognition")
        write(f"{REPORTS}/_verdict_probe.md",
              "# probe\n\nThe failure precondition for TC-FS-001 is X.\nThe passing condition for TC-FS-002 is still unconfirmed.\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g3({F!r},['{REPORTS}/_verdict_probe.md'],'quick'),default=str))"])
        try:
            j = json.loads(out)
        except Exception:
            j = {"judged": -1}
        check("V5 a case merely mentioned in prose is not counted as judged (otherwise the judged rate is inflated)",
              j.get("judged") == 0, out)
        write(f"{REPORTS}/_verdict_probe.md",
              "# probe\n\n| Case | Verdict |\n|---|---|\n| TC-FS-001 | OBSERVED |\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g3({F!r},['{REPORTS}/_verdict_probe.md'],'quick'),default=str))"])
        try:
            j2 = json.loads(out)
        except Exception:
            j2 = {"judged": -1}
        check("V5 OBSERVED is a legal verdict (harnesses emit it; omitting it from the vocabulary pushes people to write PASS)",
              j2.get("judged") == 1, out)
        os.remove(os.path.join(ROOT, REPORTS, "_verdict_probe.md"))

        # ---- report ----
        print("\n[9] report")
        no_verdict = FINAL_REPORT.replace(verdict_table(), "- everything passed")
        write(f"{REPORTS}/result.md", no_verdict)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_block("G3 a report with no per-case verdicts must block", out, rc, "no per-case verdicts")

        # The release profile's manual checklist: setting the profile without writing the checklist is the same as using release as full
        no_release = FINAL_REPORT.split("## Manual release checklist")[0] + "## Risks and uncovered areas\n- 11 automation items are explicitly waived\n"
        write(f"{REPORTS}/result.md", no_release)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_block("G13 release without the manual checklist must block", out, rc, "manual release checklist")

        # A narrowed scope is a risk decision: the excluded dimension has to name an owner and a re-test trigger
        no_dims = FINAL_REPORT.replace("## Unverified dimensions", "## Not used")
        write(f"{REPORTS}/result.md", no_dims)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_block("an out-of-scope declaration without the unverified-dimensions table must block",
                     out, rc, "unverified dimensions")

        no_owner = FINAL_REPORT.replace("| Performance | synthetic feature, no real traffic | a slow endpoint would not be caught | maintainer |",
                                        "| Performance | synthetic feature, no real traffic | a slow endpoint would not be caught | - |")
        write(f"{REPORTS}/result.md", no_owner)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_block("an unverified dimension with no risk owner must block", out, rc, "who accepted the risk")

        write(f"{REPORTS}/result.md", FINAL_REPORT)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_pass("report passes", out, rc)

        # ---- close gate ----
        print("\n[10] can-close")
        # Defect F8: the rt lint used to scan the whole repo, so another feature's legacy debt could block this feature's close
        rc, out = sh([sys.executable, "scripts/lint-httprunner-rt.py", "--feature", F])
        check("F8 the rt lint only scans this feature (it used to scan the whole repo)",
              "demo-a" not in out, out)

        # --date must be passed explicitly: qa-html-report names its artifact after "today" by default, while the self-test's report
        # path and its links use a fixed date — running across midnight produced ...-<today>.html while the links still pointed at the old name,
        # and the close gate reported \"linked report does not exist\". Such failures used to be swallowed silently.
        rc, out = sh([sys.executable, "scripts/qa-html-report.py", F,
                      "--result", f"{REPORTS}/execution-2026-08-19-full/result.md",
                      "--date", "2026-08-19", "--no-screenshots"])
        check("the HTML visualization report can be generated (a failure is never swallowed silently)", rc == 0, out)
        # V8: a declared engine the report never shows is not coverage (CLOSE-GATE-15). Lives in can-close,
        # not in `complete report`: the report node does not own the manifest promise.
        matrix_bad = json.loads(manifest())
        matrix_bad["matrix"]["browsers"].append("webkit")
        write(f"{API}/04-execution-manifest.json", json.dumps(matrix_bad, ensure_ascii=False, indent=2))
        rc, out = qa("can-close", F)
        expect_block("V8 a declared browser missing from the report must block", out, rc, "never mentions it")
        write(f"{API}/04-execution-manifest.json", manifest())

        unknown_engine = json.loads(manifest())
        unknown_engine["matrix"]["browsers"] = ["netscape"]
        write(f"{API}/04-execution-manifest.json", json.dumps(unknown_engine, ensure_ascii=False, indent=2))
        rc, out = qa("can-close", F)
        expect_block("V8 an engine the runner does not know must block", out, rc, "unknown engine")
        write(f"{API}/04-execution-manifest.json", manifest())

        rc, out = qa("can-close", F)
        expect_pass("the whole flow reaches the close gate (no deadlocked gate)", out, rc)

        # ---- G14: the declared performance run and its results must match, and thresholds must really block ----
        print("[11] G14 performance results")
        mp = os.path.join(ROOT, f"{API}/04-execution-manifest.json")
        with open(mp, encoding="utf-8") as fh:
            base_manifest = json.load(fh)
        perf_manifest = dict(base_manifest)
        perf_manifest["performance"] = {
            "scenarios": [{
                "name": "smoke", "type": "smoke",
                "script": "tests/performance/load/rednote-lite.js",
                "thresholds": {"p95_ms": 300, "error_rate": 0.01},
            }]
        }
        with open(mp, "w", encoding="utf-8") as fh:
            json.dump(perf_manifest, fh, ensure_ascii=False, indent=2)

        rc, out = qa("can-close", F)
        expect_block("G14 a declared performance run with no results must block", out, rc, "CLOSE-GATE-14")

        perf_result = {
            "scenario": "smoke", "type": "smoke",
            "script": "tests/performance/load/rednote-lite.js",
            "started_at": "2026-12-14T10:00:00.000Z",
            "duration_s": 10, "vus": 5, "environment": "local",
            "metrics": {"p50_ms": 31, "p95_ms": 88, "p99_ms": 140, "error_rate": 0, "rps": 42.7},
            "thresholds": {"p95_ms": 300, "error_rate": 0.01},
            "verdict": "pass",
        }
        write(f"{REPORTS}/perf/smoke.json", json.dumps(perf_result, ensure_ascii=False, indent=2))
        rc, out = qa("can-close", F)
        expect_pass("G14 passes on a compliant performance result", out, rc)

        perf_result["metrics"]["p95_ms"] = 900
        write(f"{REPORTS}/perf/smoke.json", json.dumps(perf_result, ensure_ascii=False, indent=2))
        rc, out = qa("can-close", F)
        expect_block("G14 a p95 over the threshold must block", out, rc, "PERF-THRESHOLD")

        # Remove the declaration: no declaration, no gate (greenfield projects must not inherit a load test)
        with open(mp, "w", encoding="utf-8") as fh:
            json.dump(base_manifest, fh, ensure_ascii=False, indent=2)
        rc, out = qa("can-close", F)
        expect_pass("G14 stays off when no performance run is declared", out, rc)

        # ---- [12] runner declaration: the flow assumes no framework ----
        print("\n[12] runner declaration (qa.runners.yaml)")
        write("qa.runners.selftest.yaml", """runners:
  - name: selenium
    layer: ui
    artifact_globs: ["tests/ui/**/*.py"]
    run_cmd: "pytest tests/ui"
    rerun_cmd: "pytest tests/ui --lf"
    doctor: generic
    python_modules: [selenium]
  - name: corp-api-runner
    layer: api
    artifact_globs: ["tests/api/**/*.py"]
    run_cmd: "python3 -m corp_runner tests/api"
    rerun_cmd: "python3 -m corp_runner --failed"
    doctor: generic
""")
        write("tests/ui/flowselftest/test_login.py",
              "def test_login():\n    # TC-FS-001 TC-FS-002\n    assert True\n")
        write("tests/api/flowselftest/test_order.py",
              "def test_order():\n    # TC-FS-005 data.token\n    assert True\n")
        custom_manifest = {
            "feature": F, "default_profile": "full",
            "profiles": {"full": {"desc": "full"}},
            "scope": {"frontend": True, "backend": True},
            "functional_cases": [
                {"case_id": "TC-FS-001", "title": "login works", "priority": "P0", "execution_type": "selenium"},
                {"case_id": "TC-FS-002", "title": "login rejects", "priority": "P1", "execution_type": "selenium"},
                {"case_id": "TC-FS-005", "title": "order read", "priority": "P0", "execution_type": "corp-api-runner"},
                {"case_id": "TC-FS-006", "title": "manual step", "priority": "P2", "execution_type": "Manual"},
            ],
            "api_cases": [],
            "field_matrix": [
                {"field_path": "data.token", "endpoint": "POST /login", "data_type": "str", "priority": "P0",
                 "status": "covered", "covered_by_api_case": "TC-FS-005",
                 "file": "tests/api/flowselftest/test_order.py", "locator": "/data/token"},
            ],
            "automation_files": [
                {"file": "tests/ui/flowselftest/test_login.py", "type": "selenium", "cases": ["TC-FS-001", "TC-FS-002"]},
                {"file": "tests/api/flowselftest/test_order.py", "type": "corp-api-runner", "cases": ["TC-FS-005"]},
            ],
        }
        cm_path = f"{API}/04-execution-manifest.custom.json"
        write(cm_path, json.dumps(custom_manifest, ensure_ascii=False, indent=2))
        rc, out = sh(["env", "QA_RUNNERS_FILE=qa.runners.selftest.yaml",
                      "bash", "scripts/qa.sh", "lint-manifest", cm_path])
        expect_pass("R1 a Selenium + in-house API runner declaration validates (no framework-specific gate fires)", out, rc)

        undeclared = json.loads(json.dumps(custom_manifest))
        undeclared["functional_cases"][0]["execution_type"] = "cypress"
        write(cm_path, json.dumps(undeclared, ensure_ascii=False, indent=2))
        rc, out = sh(["env", "QA_RUNNERS_FILE=qa.runners.selftest.yaml",
                      "bash", "scripts/qa.sh", "lint-manifest", cm_path])
        expect_block("R2 an execution owner that is not declared must block with the declared list",
                     out, rc, "does not match any declared runner")

        write(cm_path, json.dumps(custom_manifest, ensure_ascii=False, indent=2))
        rc, out = qa("lint-manifest", cm_path)
        expect_block("R3 under the default declaration those files match no runner and the UI/API scope check blocks",
                     out, rc, "declared UI runner")

        rc, out = sh(["env", "QA_RUNNERS_FILE=qa.runners.selftest.yaml",
                      sys.executable, "scripts/runners.py", "run-cmds"])
        check("R4 the rerun recipe comes from the declared runners",
              rc == 0 and "pytest tests/ui --lf" in out and "npx playwright test" not in out, out)

        rc, out = sh(["env", "QA_RUNNERS_FILE=qa.runners.selftest.yaml",
                      sys.executable, "scripts/qa-doctor.py", "--for", "automation", "--json"])
        try:
            ids = [it["id"] for it in json.loads(out).get("items", [])]
        except Exception:
            ids = []
        check("R5 doctor checks the declared runner's python modules and no longer demands Playwright",
              "runner-py-selenium" in ids and "playwright-pkg" not in ids, out)

    finally:
        if not args.keep:
            cleanup()
        else:
            print(f"\n[--keep] artifacts kept at {FUNC} / {REPORTS} / {API} / {SPECS} / {INTEG}")

    print(f"\n=== result: {len(PASSED)} passed / {len(FAILED)} failed ===")
    for f in FAILED:
        print(f"  ✗ {f}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
