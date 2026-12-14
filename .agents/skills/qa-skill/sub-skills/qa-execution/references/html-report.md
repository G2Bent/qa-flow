# The visual HTML test report — result.md data contract and publishing

This document is the **single source of truth** for the visual HTML report of step 04 (qa-execution full). The
step prompt only points here; this file wins on format and rules.

## 1. The render pipeline (not to be bypassed)

```
result.md (written in full per §3) + tests/e2e/test-results/**/test-failed-*.png
        │
        ▼  python3 scripts/qa-html-report.py <feature> --date <YYYY-MM-DD>
a single-file HTML (screenshots base64-inlined, click to zoom)
        │
        ▼  publish to wherever you host it (§5)
a reachable URL -> written back into the "visual report" line at the top of result.md
```

- **The only render path is `scripts/qa-html-report.py`; hand-built HTML is forbidden** — hand-building makes
  structure drift between rounds and screenshots appear or vanish (a past round shipped 2.3 MB with screenshots,
  the next 22 KB without).
- The report is a **deterministic derivative** of result.md: a module missing from the report means a section
  missing from result.md. Fix result.md; never edit the HTML.
- **Content fingerprint binding**: the generator embeds the sha256 of result.md (normalized by dropping the
  report's own back-link line, the upload URL and any `UPLOAD_BLOCKED` marker) into the HTML's `qa-source-sha256`
  meta tag; [CLOSE-GATE-12] recomputes and compares. **Any substantive edit to result.md after generating
  requires regenerating** (the URL write-back line is exempt, since normalization already drops it).
- Entry point: `python3 scripts/qa-html-report.py --feature <feature> [--date YYYY-MM-DD]` (`--help` lists every flag).

## 2. Report module ↔ result.md section mapping

| Report module (in body order) | result.md source | Reconciliation (checked automatically) |
| --- | --- | --- |
| The three KPI cards (executed total + duration / pass rate + Pass·Fail·Skip / Lighthouse) | the `## Test results` table (PW/HR/LH rows) | — |
| Key findings this round (colored alerts, same tags merged) | `## Key findings this round` | — |
| Execution overview (info grid plus a verdict badge) | the top meta bullets + `## Execution environment` | — |
| Pass rate by priority (bar chart plus summary table) | `## Pass rate by priority` | the basis box explains case dimension vs executed count automatically |
| Lighthouse Web Vitals detail | the `## §Lighthouse performance monitoring` table | — |
| API automation response time | `### rt over-threshold endpoints` inside `## §HTTPRunner Response Time` | row count = the declared rt assertion fail count, and ≤ the HR failed total |
| Failure detail (grouped by spec, one screenshot per row) | `## Failure detail` | row count = the PW failed count |
| API automation failure detail (grouped by class) | `## API automation failure detail` | row count = the HR failed count minus rt over-threshold rows |
| Skip detail (grouped by functional module) | `## Skip detail` | the per-module total = the PW skipped count |

**Any reconciliation mismatch renders an orange "row-count reconciliation mismatch" warning — a report carrying
that warning means step 04 is unfinished** (close gate `[CLOSE-GATE-12]` blocks it mechanically).

**Mandatory result.md sections that are not rendered into the HTML**: `## Changes this round` (for the record),
`## Test results` (the KPI source), `## Failure summary` (consumed by steps 05/06 for root-cause classes),
`## Not-executed notes` (the close gate's not-executed obligation).

## 3. Writing contract for each section

Copy the skeleton from [`../templates/result-template.md`](../templates/result-template.md) and fill it in, so no
section goes missing in the first place. Both the English and the Chinese headings are accepted by the generator.

### 3.1 `## Key findings this round`

```markdown
## Key findings this round

- [bug] <one-line title>: <end-to-end business language — what the user did, what they saw, what it means for the merchant> (<spec/Case ID>)
- [risk] <title>: <the risk, e.g. what an unmet performance threshold costs in experience>
- [fixed] <title>: <the user-visible effect of what this round fixed>
- [info] <title>: <something to note that is not a product problem, e.g. data drift>
```

- tag mapping: `[bug]` red (a key bug), `[risk]` amber, `[fixed]` green, `[info]` blue; several entries under the
  same tag merge into one card carrying a count.
- **descriptions use plain end-to-end language** (same rule as the design-check): write "a merchant typing the
  order number gets no result", not "locator not visible / waitForRequest timeout". Engineering terms belong only
  in a trailing parenthesis for locating.
- key bugs come only from this round's `bug_sentinel` / `assertion_failure` summary: never omit a real bug, and
  never dress test_infra flakiness up as a product bug (the catalog truth is the judge, see
  catalog-management.md §0).

### 3.2 `## Pass rate by priority`

```markdown
## Pass rate by priority

| Priority | Total | passed | failed | skipped |
| --- | --- | --- | --- | --- |
| P0 | <n> | <n> | <n> | <n> |
| P1 | <n> | <n> | <n> | <n> |
| P2 | <n> | <n> | <n> | <n> |
```

- The total row and both pass rates (by executable / by total) are computed by the generator; do not write them.
- **Aggregate this round's results in the catalog case dimension** (each priority-tagged case takes its PW/HR
  result from this round); never quote numbers from an earlier round.
- The case-dimension total and the KPI executed count **may legitimately differ** (one case may map to several
  executions, and executions without a priority tag are not counted); the generator explains the cross-reference
  in its basis box, provided both come from the same round.

### 3.3 `## Failure detail` (end-to-end page tests)

Group by spec, one `###` subsection per spec with 6 columns:

```markdown
## Failure detail

### order-list-search.spec.ts

| P | Case ID | Module | Title | Failing expectation | File:line |
| --- | --- | --- | --- | --- | --- |
| P0 | TC-OSR-016 | Order List / Search | bare order number finds the target order | Typing the digits 1259 (no #) into the search box should match that order; the list shows 0 results | `live/order-list-search.spec.ts:88` |
```

- **cover every end-to-end failure this round**: the row count = the Playwright failed count in `## Test results`
  (19 failed means 19 rows).
- **the failing expectation speaks the user's language**: "what the user did → what they expected → what they saw";
  raw assertion wording is forbidden there (raw assertions live in `## Failure summary` for step 05).
- **every failure needs a screenshot**: the generator matches `test-results/` by Case ID and inlines a thumbnail,
  which a Case ID in the title guarantees. A "no screenshot" placeholder in the report means the match failed —
  check that `test-results/` was kept and the title carries the Case ID (the close gate blocks a "no screenshot"
  placeholder).

### 3.4 `## API automation failure detail` (HTTPRunner)

Group by failure class (test-data drift / catalog truth drift / a genuine assertion failure ...), one `###`
subsection per class with 5 columns:

```markdown
## API automation failure detail

### Test data drift (8)

| Endpoint | YAML step | Failing assertion | Expected vs actual | Verdict |
| --- | --- | --- | --- | --- |
| `POST /graphql · order(id){milestones}` | `order-detail-milestones.yaml · milestone check` | `milestones.firstShippedAt` | expected None, actual 2026-05-07T07:49:21Z | the order was reshipped upstream, so the test baseline is stale; the endpoint itself is correct |
```

- the endpoint column names method + path + GraphQL operation or field, never the step name alone.
- the `Verdict` column uses plain end-to-end language — whether it is a product problem must be obvious at a glance.
- **rt over-threshold rows never enter this table** (the response-time module shows them separately);
  **row count = the HR failed count minus rt over-threshold rows**.

### 3.5 `### rt over-threshold endpoints` (inside `## §HTTPRunner Response Time`)

```markdown
### rt over-threshold endpoints

| Endpoint | Note | YAML step | Measured | Threshold |
| --- | --- | --- | --- | --- |
| `POST /graphql · orders(first:50)` | order list first paint | `order-list-core.yaml · list first paint` | 1377ms | 700ms |
```

- every step whose rt assertion failed must appear (row count = the rt fail count); the "over" column is
  computed by the generator.
- with nothing over threshold, write "no endpoint over threshold this round".

### 3.6 `## Skip detail`

Grouped by functional module, **not item by item** — say which functionality went untested this round, why, and
what restores it:

```markdown
## Skip detail

| Functional module | Skipped | Plain-language explanation |
| --- | --- | --- |
| Order edit | 28 | The whole edit flow cannot be verified yet — the backend edit endpoint has not shipped and the page entry is greyed out; it resumes automatically once the endpoint lands |
```

The per-module total = the PW skipped count; do not write the total row by hand.

## 4. Generating the report

```bash
python3 scripts/qa-html-report.py <feature_slug> --date <YYYY-MM-DD>
# without --date it defaults to today; the artifact lands beside result.md:
#   .../steps/04-qa-execution-full/<feature_slug>-full-qa-report-<date>.html
```

- **write result.md in full per §3 first, then generate**, or the KPI cards / alert area / modules will be empty.
- screenshots are taken from `tests/e2e/test-results/**/test-failed-*.png` automatically; Lighthouse clears
  `test-results/`, so back the screenshots up and restore them first (or generate the report before the Lighthouse
  run and regenerate afterwards).
- use `--results-dir <path>` for a non-default screenshot directory, and `--no-screenshots` when there are truly
  no failure screenshots.

## 5. Publishing (immediately after generating)

This kit **binds no publishing service**. Upload the generated HTML wherever you can serve a URL:

| Method | How |
|---|---|
| Static hosting / object storage | `aws s3 cp`, `gsutil cp`, OSS, GitHub Pages ... then take the reachable URL |
| Artifact server / internal file service | your existing CLI (e.g. `your-cli upload --file …`) |
| Team wiki / docs system | upload the attachment and take its direct link |
| Not publishing yet | write `UPLOAD_BLOCKED: <reason>` into result.md (unacceptable when `QA_REPORT_UPLOAD=required`) |

Publishing rules (the close gate reconciles on these):

- the URL written back into result.md must match `QA_REPORT_URL_RE` (any `https?://…*.html` by default);
- **the URL's file name must match the local artifact** (`<feature_slug>-full-qa-report-<date>.html`); otherwise
  it is treated as a stale link from an earlier round and [CLOSE-GATE-12] blocks it;
- when rerunning on the same day, overwrite the same link rather than producing a second file name;
- after publishing, verify with `curl -s -o /dev/null -w "%{http_code}" <url>` returning 200.

Configure it in `qa.env`:

```bash
# required: must publish; optional: the default, may record UPLOAD_BLOCKED; off: skip this layer entirely
QA_REPORT_UPLOAD=optional
QA_REPORT_URL_RE='https?://\S+\.html'
```

## 6. Completion self-check (mirrors close gate `[CLOSE-GATE-12]`)

- [ ] result.md holds every section from §3 (grep signals in the step prompt's grep self-check)
- [ ] the HTML was produced by the generator, landed in the step directory, named `<feature>-full-qa-report-<date>.html`
- [ ] the report carries no orange "row-count reconciliation mismatch" warning (all three reconciliations pass)
- [ ] the report carries no "no screenshot" placeholder (every end-to-end failure matched a screenshot)
- [ ] it was published and verified 200 with curl, and the URL was written back into result.md (or `UPLOAD_BLOCKED: <reason>` recorded)
