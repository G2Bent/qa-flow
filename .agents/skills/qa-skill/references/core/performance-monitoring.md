# Performance monitoring standard

> This file covers **one thing**: QA automation must cover performance monitoring by default, so a new
> feature / page / endpoint can no longer "forget the perf check".
>
> It is a sibling of [`assertion-strength.md`](assertion-strength.md) — that one asks "are the assertions
> strong enough", this one asks "is the performance dimension covered". They never override each other.

## §0 Why this standard exists

Performance debt has one trait: **it turns neither e2e nor HTTPRunner red, but it turns users red**. An
LCP of 5s in production, a backend endpoint past 1s — functional tests still PASS, because nobody
asserted "≤ 2.5s".

Historically these issues were handled by "do RCA after the incident, add a monitor, then slowly forget
it". This standard pins performance monitoring into the **default automation artifacts**, as impossible
to omit as a status_code assertion or a catalog truth value.

Three core constraints:

1. **every HTTPRunner step carries an rt assertion** (700 ms by default) — hard, enforced by lint
2. **every new user-visible page is registered in lighthouse `pages.<feature>.ts`** — soft (flagged at review)
3. **the `full` profile runs the lighthouse stage by default, and result.md must record the performance
   data** — hard, checked by the close gate

## §1 Default thresholds

| Dimension | Metric | Threshold | Source |
| --- | --- | --- | --- |
| **single backend endpoint** | HTTPRunner response_time | ≤ 700 ms | repository default; overridable per step |
| **frontend Web Vitals** | LCP (median of N) | ≤ 2500 ms | Web Vitals "Good" boundary |
| **frontend Web Vitals** | TBT (median of N, as the INP lab proxy) | ≤ 200 ms | INP cannot be measured in a synthetic audit; TBT is the official lab proxy |
| **frontend Web Vitals** | CLS (median of N) | ≤ 0.1 | Web Vitals "Good" boundary |

`N` defaults to 3 and follows `LH_RUNS`. The comparison basis is the **median**, not the mean — it
absorbs cold starts and outliers.

## §2 HTTPRunner rt assertion (hard constraint)

### §2.1 Requirement

Every `teststeps[*].validate` array in `tests/integration/<domain>/*.yaml` must contain at least:

```yaml
- {check: '${rt($response)}', comparator: less_than, expect: 700}
```

`rt($response)` is the helper exposed by `tests/integration/<feature>/debugtalk.py`; it returns the
response time of the current step in milliseconds.

### §2.2 Per-step override and waiver

A step may override the threshold (**a concrete number, never an arbitrarily large one**):

```yaml
- {check: '${rt($response)}', comparator: less_than, expect: 1500}   # CSV export case
```

A waiver must state the reason and the tracking ticket in a step comment:

```yaml
# rt-waiver: bulk aggregation, 3s ceiling above 50k rows — tracked in INFRA-1284
- {check: '${rt($response)}', comparator: less_than, expect: 3000}
```

**Never delete the rt assertion line** — the lint scans for it and blocks the close gate. Even waived to
30s, the assertion line plus its comment must stay.

### §2.3 Scope (which steps need rt)

All HTTPRunner steps by default. Explicit exemption types:

| Exemption | Reason | Alternative monitoring |
| --- | --- | --- |
| long polling / SSE | rt is meaningless | e2e assertion on message arrival latency |
| file download (CSV / PDF / archive) | rt includes streaming time | file size plus time to first byte |
| callback verification | the receiver is not the test target | e2e assertion on callback arrival |

An exempt step may omit the rt assertion but must carry `# rt-exempt: <reason>` in a YAML comment; the
lint skips a step carrying that marker.

## §3 Lighthouse page registration (soft constraint, backstopped by the close gate)

### §3.1 File organization: `pages.<feature>.ts`

One file per feature:

```
tests/performance/lighthouse/
├── pages.ts                        # aggregation + filtering by LH_FEATURE
├── pages.my-feature.ts             # pages of the feature module
├── pages.my-settings.ts            # another module (added later)
└── pages.<feature>.ts              # one file per new feature
```

`pages.<feature>.ts` exports `PAGES: PageDef[]`, each entry tagged with `feature` (matching the file name):

```ts
import type { PageDef } from './pages.js'
import { seed } from '../../e2e/seeds/loader.js'

export const PAGES: PageDef[] = [
  { feature: 'my-feature', name: 'note-detail',
    path: `/note/${seed('sample-active').noteId}` },
]
```

`pages.ts` statically aggregates every `pages.<feature>.ts` and filters by `LH_FEATURE` — `scripts/qa.sh
execution` sets that environment variable automatically.

### §3.2 What case design must confirm

At design time check the user-visible page list:

- a brand new page (absent from every `pages.*.ts`) → add the entry during design
- a reused page with a new tab or route → treat it as a new page (a different path is a different audit target)
- internal dev / debug pages and one-off onboarding flows → no registration needed

Soft constraint: the reviewer (qa-design-review) diffs "user-visible pages vs registered pages" and asks
for the missing ones; it does not block close.

### §3.3 Close-gate backstop (hard constraint)

`scripts/qa.sh can-close <feature> --profile full` must pass:

- after `LH_FEATURE` filtering, the feature has **at least one entry** in pages.ts — otherwise an explicit `LH_OPT_OUT=1` with the reason written in result.md is required (equivalent to a close-gate waiver)
- result.md contains the §Lighthouse subsection
- the feature's latest lighthouse run has a report artifact (`tests/performance/lighthouse/reports/<ts>.md`)

### §3.4 Per-page threshold override

```ts
{ feature: 'my-feature', name: 'order-bulk-report',
  path: '/os/orders/reports/bulk',
  thresholds: { lcp: 4000 } }   // large report, relaxed LCP; the rest stay default
```

Every override needs a reason — a `// thresholds-override-rationale:` comment block at the top of
`pages.<feature>.ts`.

## §4 Execution stage (qa-execution, full profile)

### §4.1 Default order

After `scripts/qa.sh enter <feature> execution`, the `full` profile runs three stages:

1. HTTPRunner (with rt assertions)
2. Playwright e2e
3. **Lighthouse** (triggered automatically, `LH_FEATURE=<feature>` injected)

A stage 3 failure does not abort immediately — result.md must first capture every stage. All stage
results merge into a single result.md.

The `quick` profile skips the lighthouse stage (performance is not in the fast-feedback window).

### §4.2 The §Lighthouse subsection of result.md

```markdown
## §Lighthouse performance monitoring

- Thresholds: LCP ≤ 2500ms / TBT ≤ 200ms / CLS ≤ 0.1 (median of 3 runs)
- Full report: `tests/performance/lighthouse/reports/<ts>.md`

| Page | LCP (median) | INP·TBT (median) | CLS (median) | Verdict |
| --- | --- | --- | --- | --- |
| order-list | ✅ 2387ms | ❌ 533ms | ✅ 0.002 | ❌ FAIL |
| order-detail | ❌ 3158ms | ❌ 520ms | ✅ 0.056 | ❌ FAIL |

Failure detail: see the failure summary / `assertion_failure` or `bug_sentinel` sub-table.
```

The heading must contain the word `Lighthouse`; the report generator detects the section by that token,
so keep the `## §Lighthouse` prefix and translate the rest freely.

### §4.3 Failure classification — reuse the five existing classes

Performance failures (rt / LCP / TBT / CLS over threshold) follow the existing five-class scheme:

- historical debt / first integration below the bar → `bug_sentinel`, with `Bug description` reading "`<metric>` measured X, threshold Y"
- passed before, regressed now → `assertion_failure`, with the suggested fix direction "performance (BE slow query / FE bundle / caching)"
- one-off jitter that repeats stably → `test_infra_issue`, requiring a serial `--workers=1` rerun to confirm

No `performance_regression` class: the handling path matches `bug_sentinel` / `assertion_failure` exactly,
and an extra class only adds load.

## §5 Lint implementation (hard backstop)

[`scripts/lint-httprunner-rt.py`](../../../../../scripts/lint-httprunner-rt.py) scans every
`tests/integration/<domain>/*.yaml` and requires that each `teststeps[*]` meets one of:

- its `validate` array holds at least one `check` containing `${rt($response)}`
- the step carries a `# rt-exempt: <reason>` marker in a YAML comment

Violations exit non-zero with file + step name + line number.

`scripts/qa.sh can-close` calls this script inside the close gate and refuses to close on any violation.

## §6 Out of scope (no scope creep)

- **real user monitoring (RUM)**: this standard covers synthetic / lab monitoring only; production RUM (INP, sampled Web Vitals, APM) belongs to the infrastructure team's own system
- **backend service-level SLOs**: CPU / memory / GC / connection pools are out of QA automation scope
- **load testing**: hammering one endpoint or concurrent-scenario load testing is not covered here — this standard covers single-request and single-page-load metrics, not capacity

Those are built separately through other channels when needed.

## §7 Change log

- 2026-05-09 first version: rt / LCP / TBT / CLS defaults, `pages.<feature>.ts` organization, lighthouse
  auto-run in the `full` profile, lint hard constraint
