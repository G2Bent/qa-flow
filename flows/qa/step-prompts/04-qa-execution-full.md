# Step Prompt — qa-execution (full profile)

Goal: execute this feature's formal QA automation verification under the `full` profile.

## §0 First principle of failure classification: the case design is the source of truth

**Before judging a root cause, confirm** the test asserts the **catalog / case-design truth**, not the current
state of the API or frontend.

- a failing case (implementation ≠ catalog) is a real bug, classed `bug_sentinel` or `assertion_failure`
- do not reclassify a failure as `test_infra` or propose weakening the assertion because "this is how the FE
  behaves today" — that promotes the implementation to truth and violates §0
- the failure summary's `Bug description` must read "<catalog expectation> vs <what was rendered/returned>",
  not "<test expectation> vs <current frontend behavior>" — the former is a fact, the latter is vagueness

Full rules in [`.agents/skills/qa-skill/references/catalog-management.md` §0](../../../.agents/skills/qa-skill/references/catalog-management.md).

**This rule outranks the failure-summary rules below** — when classification is ambiguous, return to §0: the
catalog truth is the judge.

## Authoritative rules (not repeated here; on conflict these win)

- `.agents/skills/qa-skill/SKILL.md`
  - §QA Gate, §script entry points, §default execution profiles, §hard constraints (the close-gate list).
- `.agents/skills/qa-skill/sub-skills/qa-execution/SKILL.md`
  - execution detail, result persistence and the execution report section structure.
- `.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md`
  - the visual HTML report: the result.md data contract, generation, publishing, self-check (with `templates/result-template.md` as the skeleton).

## Required reading

1. `01-qa-execution-design/result.md`
2. `02-qa-execution-review/result.md`
3. `03-qa-automation/result.md`

## Process constraints for this step

1. use the `qa-execution` sub-skill.
2. output the `QA Gate` before any QA action.
3. run `scripts/qa.sh enter <feature_slug> execution`.
4. execute the `full` profile by default; `quick` is intermediate feedback only and never the basis for a close gate.
5. when the automation assets, the manifest or the prior review verdict are incomplete, never pretend execution is done.
6. **Execution order** (specific to this step, not repeated in SKILL.md):
   - run HTTPRunner first: `hrp pytest tests/integration/<domain>/` — no browser needed, only a working backend
   - then Playwright: `npx playwright test` — needs the frontend plus a browser
   - **then Lighthouse** (mandatory in the full profile; authoritative rules in [`performance-monitoring.md`](../../../.agents/skills/qa-skill/references/core/performance-monitoring.md)):
     - `cd tests/performance/lighthouse && LH_FEATURE=<feature_slug> npm run audit`
     - when `LH_FEATURE` filters down to zero pages, the feature is not registered in `pages.<feature_slug>.ts` — register it first; if no audit is truly needed, add an `LH_OPT_OUT: <reason>` marker to result.md
     - a Lighthouse failure does not abort immediately; its result (including the failure detail) must land in the §Lighthouse performance monitoring subsection of result.md
   - merge the HTTPRunner / Playwright / Lighthouse results into one result.md
   - when HTTPRunner environment variables are missing, first run `npx tsx tests/e2e/scripts/generate-httprunner-env.ts`
7. write the execution scope, the results (HTTPRunner + Playwright + Lighthouse listed separately), the **failure summary (structured per the rules below)**, the §Lighthouse performance monitoring subsection and any blocker into the step's `result.md`.
8. **Write the visual HTML report data-source sections (mandatory)**: beyond the above, result.md must contain the five HTML data-source sections — **the format, plain-language rules and reconciliation formulas have a single source of truth in [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §3; copy the skeleton from [`result-template.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/templates/result-template.md) and fill it in**. This step only lists them and the reconciliation points:
   - `## Key findings this round` — `[bug]/[risk]/[fixed]/[info]` bullets, plain end-to-end language
   - `## Pass rate by priority` — P0/P1/P2 × total/passed/failed/skipped, in this round's catalog case dimension
   - `## Failure detail` — grouped by spec, 6 columns; **row count = the PW failed count**; each row's screenshot matches by Case ID
   - `## API automation failure detail` — grouped by class, 5 columns; rt-over-threshold items are not repeated; **row count = HR failed count − rt over-threshold count**
   - `## Skip detail` — grouped by functional module, 3 columns; **total = the PW skipped count**
   - a reconciliation mismatch renders an orange warning in the report = this step is not finished; `## Changes this round / Test results / Failure summary / Not-executed notes` stay mandatory but do not render as separate modules (render order in reference §2).
9. **Generate and publish the visual HTML report (mandatory, before `qa.sh complete`)**: the full flow is in [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §4–§5; two commands close it out:

   ```bash
   python3 scripts/qa-html-report.py <feature_slug> --date <YYYY-MM-DD>
   # then publish that HTML to a reachable URL in whatever way your project uses
   # (object storage, artifact store, a wiki link on the intranet are all fine)
   ```

   Write the published URL (verified by `curl` returning 200) into the "visual report" line at the top of
   result.md; the URL's file name must match the local report. With `QA_REPORT_UPLOAD=off` this layer is skipped;
   `optional` (the default) may write `UPLOAD_BLOCKED: <reason>`; `required` accepts no skip. Note that Lighthouse
   clears `test-results/` — back the screenshots up first and restore them, or generate the report before the
   Lighthouse run and regenerate afterwards.
10. when done, run `scripts/qa.sh complete <feature_slug> execution --artifact <path> --manifest <path> --profile full`. `--artifact` includes at least `result.md`; the generated HTML report may be passed as an additional `--artifact`.

## The §Lighthouse performance monitoring subsection (mandatory in the full profile)

result.md must carry a §Lighthouse performance monitoring section as the single recognition signal for close gate
`[CLOSE-GATE-11]` (it greps for `## §Lighthouse`). Minimum structure:

```markdown
## §Lighthouse performance monitoring

- Thresholds: LCP <= 2500ms / TBT <= 200ms / CLS <= 0.1 (median of 3 runs)
- Full report: `tests/performance/lighthouse/reports/<ts>.md`

| Page | LCP (median) | INP·TBT (median) | CLS (median) | Verdict |
| --- | --- | --- | --- | --- |
| <page-name> | PASS <ms> | FAIL <ms> | PASS <value> | FAIL |

Failure detail is merged into the `bug_sentinel` / `assertion_failure` sub-tables of the failure summary below.
```

**The LH_OPT_OUT alternative** (when the feature has no pages registered and no audit is needed this round):

```markdown
## §Lighthouse performance monitoring

LH_OPT_OUT: <reason — e.g. this feature is backend API only with no standalone web page; tracking ticket TODO-XXX plans registration once the frontend lands>
```

LH_OPT_OUT is not the default path — use it only after confirming there is no user-visible page, and always state
the reason plus the plan to register later.

## Failure summary rules (mandatory result.md format for this step)

Listing "the names of failing tests" is far from enough. Steps 05 / 06 and the close gate all need to judge each
failure's **root-cause class** and **concrete bug description** straight from this result.md, without re-reading
logs or spec source. So this step must output the structure below.

### 1. Root-cause classes (exactly five, mutually exclusive)

| Class | Meaning | Handling path |
| --- | --- | --- |
| `bug_sentinel` | the PRD requires it, FE/BE has not implemented it, so it **fails as expected**. Tagged `bug` in the manifest. The catalog already declares the expectation, so the test turns green automatically once FE/BE lands. | wait for the BE/FE fix; outside step 05's test-code repair |
| `cascade` | downstream failures with the same root cause; they turn green once the root is fixed. **The root-case id must be named explicitly.** | step 05 fixes the root and the group turns green |
| `assertion_failure` | a genuine assertion failure (data mismatch / locator miss / expected value vs actual render). | step 05 fixes product code (default) or the test (second best) |
| `test_infra_issue` | flakiness, concurrency jitter, dev-server timeout, cleanup residue and similar infrastructure problems, **not product bugs**. | step 05 reruns serially in isolation to confirm; not a real defect |
| `data_insufficient` | the catalog lacks real data, so the assertion cannot verify reliably. Marked `data_insufficient` in the manifest. | upstream adds to the catalog; this round's result is unreliable |

> Relationship with step 06's release-decision classes (`backend_not_implemented` / `frontend_not_implemented` /
> `missing_test_data` / `dependency_not_integrated` / `connector_limitation` / `assertion_failure` /
> `test_infra_issue`): this step's classes are **execution-view root causes**, and step 06 remaps them into the
> release-decision view when building the bug list. A `bug_sentinel` here usually maps to one of
> `backend_not_implemented` / `frontend_not_implemented` / `dependency_not_integrated` in step 06.

### 2. Failure summary tables (every field in every row filled)

```markdown
### Failing Playwright tests (N total, grouped by root cause)

#### bug_sentinel (K)

| Test | Case ID | File:line | Bug description | Blocking chain |
| --- | --- | --- | --- | --- |
| `<test title>` | `TC-XXX-NNN` | `path/to/spec.ts:LL` | <the concrete FE / BE / schema / integration divergence, naming the component, schema field or file path> | <BE/FE/data preparation> |

#### cascade (K)

| Test | Case ID | Root case ID | File:line | Note |
| --- | --- | --- | --- | --- |

#### assertion_failure (K)

| Test | Case ID | File:line | Bug description (actual vs expected + suspected cause) | Suggested fix direction |
| --- | --- | --- | --- | --- |

#### test_infra_issue (K)

| Test | Case ID | File:line | Jitter symptom | Verification (e.g. a serial rerun) |
| --- | --- | --- | --- | --- |

#### data_insufficient (K)

| Test | Case ID | File:line | Missing catalog field / seed key | Status |
| --- | --- | --- | --- | --- |

### Failing HTTPRunner steps (N total)

| YAML path | step name | Case ID | Failing validator | Actual vs expected | Root-cause class | Bug description |
| --- | --- | --- | --- | --- | --- | --- |
```

### 3. Hard rules for the bug description

The `Bug description` column may **not** hold vague wording such as "render failed", "did not pass" or "selector
mismatch". It must state one of these groups:

- **missing FE**: `<component> is not wired into <shell/container>` / `<component> is not creating <DOM element>`, e.g. `the ShopperPreviewAction component exists but is not wired into OrderDetailShell.tsx`
- **missing BE**: the `<Type> schema` does not expose `<field>`, e.g. `the notes list API does not expose tagCount`
- **missing integration**: `<upstream capability> is not integrated / the connector does not support <field/filter>`
- **behavior divergence**: `<action> expected <X>, actual <Y>`, e.g. `bare-digit search expected 1 hit; the API forces prefix matching and returns 0`
- **assertion divergence**: `<field> expected <catalog truth>, actual <API value>`, naming the source (catalog to be updated / API drift / frontend rendering logic changed)

### 4. Step 05 incremental rerun guide (based on the groups above)

result.md must also output a `Step 05 incremental rerun guide`, grouped by spec path and labelling each failure:

```
spec: order-detail-customer.spec.ts        bug_sentinel: CC-003     test_infra: CC-001 / CC-006
spec: order-detail-multi-piece.spec.ts     bug_sentinel: MP-002 / MP-003   cascade: MP-004 / MP-005 / MP-008 / MP-010
...
```

Step 05's `scripts/qa.sh rerun-failed <feature_slug>` uses it to decide:
- `bug_sentinel` / `cascade`: turn green once the product code is fixed; not rerun by themselves
- `test_infra_issue`: rerun serially in isolation (`--workers=1`) to confirm
- `assertion_failure`: after step 05's fix, verify with `--last-failed`

### 5. Hard bans for the failure summary

- only "failing test names + file paths" with no bug description
- vague wording in a bug description ("did not pass", "render failed", "network error")
- failing to separate `bug_sentinel` from `assertion_failure` — their handling paths differ completely
- a `cascade` without the root case id
- dumping every failure into one table without classes — that destroys step 05 / 06's ability to locate anything

---

## Pre-completion self-check for step 04 (mandatory, all items required)

Before `scripts/qa.sh complete <feature> execution ...`, grep result.md item by item. Any missing item means the
step is unfinished; go back to the matching stage and rerun or add the section.

### The three execution stages landed

- [ ] **HTTPRunner ran**
  - result.md carries a `## Test results` subsection (HR total / pass / fail / skip)
- [ ] **Playwright ran**
  - result.md carries a `## Test results` subsection (PW total / pass / fail / skip / duration)
- [ ] **Lighthouse ran** (mandatory in `full`, unless `tests/performance/lighthouse/pages.<feature>.ts` does not exist and `LH_OPT_OUT: <reason>` is stated)
  - **result.md must carry a `## §Lighthouse performance monitoring` subsection** (the only CG-11 grep signal)
  - each page's LCP / INP·TBT / CLS median, its comparison against the thresholds and the overall verdict
  - the full report path (`tests/performance/lighthouse/reports/<ts>.md`)

### Response time data landed (HTTPRunner)

- [ ] **HR rt data parsed from `tests/integration/logs/*.run.log`**
  - every step's `response_time(ms): XXX ms` extracted
  - the pass/fail of every `${rt($response)}` assertion counted
  - **result.md must carry a `## §HTTPRunner Response Time` subsection** with at least:
    - sample size (steps with rt data / rt assertions passed / failed / steps without an rt assertion)
    - distribution (p50 / p95 / p99 / max / min / avg)
    - **the complete list of rt assertion failures** (step name + rt value + how far over)
    - **the top N slowest steps** (including those without an explicit rt assertion, labelled as such)
  - **the rt failure list lands as a `### rt over-threshold endpoints` 5-column table** (row count = the rt fail count; with none, write "no endpoint over threshold this round"), naming method + path + operation — format in [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §3.5.

### Failure summary landed

- [ ] **PW failures grouped by class**: FE_NI / BE_NI / data_insufficient / bug_sentinel / real bug / timing flake / cascade
- [ ] **HR failures grouped by class**: assertion_failure / drift / BE_NI / connection / rt over threshold
- [ ] **every failure has a bug description** (no vague wording)
- [ ] **the step 05 incremental rerun guide is output, grouped by spec path**

### Visual HTML report landed (detailed self-check in [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §6; close gate [CLOSE-GATE-12] enforces it mechanically)

- [ ] **result.md carries the five HTML data-source sections**: key findings this round / pass rate by priority / failure detail / API automation failure detail / skip detail (format per reference §3, skeleton from result-template.md)
- [ ] **the HTML was generated by `scripts/qa-html-report.py`** (never by hand), with no orange "row-count reconciliation mismatch" warning and no "no screenshot" placeholder
- [ ] **the HTML was published**, the download URL returned 200 on curl, and the "visual report" line at the top of result.md was updated (on failure write `UPLOAD_BLOCKED: <reason>`)

### The grep self-check

```bash
# one command proves the required grep signals are present
grep -cE '^## (Execution profile|Key findings this round|Pass rate by priority|Failure detail|API automation failure detail|Skip detail|Test results|§Lighthouse performance monitoring|§HTTPRunner Response Time)' \
  tests/qa/reports/<feature>/<date>/result.md
# should return >= 9 (Test results may appear twice, once for HR and once for PW; failure detail and API automation failure detail count once each)

# the HTML report exists (should return 1)
ls tests/qa/reports/<feature>/<date>/*-full-qa-report-*.html 2>/dev/null | wc -l
```
