# Performance testing

Performance in qa-flow has three layers, each answering a different question. Never let one layer stand in for
another: their tools, their duration and the meaning of a failure all differ.

| Layer | What it governs | Tool | Gate | When it runs |
|---|---|---|---|---|
| **Page experience** | whether LCP / TBT / CLS regressed | Lighthouse (driven by Playwright) | G11: pages must be registered in `pages.<feature>.ts`, or `LH_OPT_OUT: <reason>` | every `full` round |
| **Single-endpoint latency** | whether one request exceeds 700ms | HTTPRunner's `${rt($response)}` assertion | G10: every step carries an rt assertion | every API automation run |
| **Capacity / concurrency** | p95 at 50 concurrent users, where degradation starts, whether 30 minutes leaks | k6 | **G14**: once declared, a result must exist and stay within threshold | on declaration; stress/soak belong to nightly |

The first two layers are on by default (opting out takes an explicit waiver); the third opens only on **explicit
declaration** — load testing needs a real environment, a time window and a dedicated machine, so defaulting it on
would put a multi-minute wait on every feature.

## When to declare `performance`

| Situation | Suggestion |
|---|---|
| A new endpoint / a changed query or index / an added cache | run at least `smoke` and register it in the manifest |
| A sale, a campaign, a bulk import — bursty traffic | `load` (p95 and error rate at target concurrency) |
| You do not know where the system bends | `stress` to find the knee; use it for decisions and keep the threshold loose |
| Long-running processes (pollers, workers, long connections) | `soak`, watching memory and connections for monotonic growth |
| A purely internal tool with no real traffic | `opt_out` plus a reason (the endpoint SLA is already covered by rt assertions) |

## Five integration steps

```bash
# 1. copy the script skeleton and adapt it to your endpoint
cp assets/k6-load.example.js tests/performance/load/<feature>.js

# 2. run one smoke pass (the service under test must be running)
scripts/perf-run.sh <feature> smoke

# 3. the result has landed in tests/qa/reports/<feature>/perf/smoke.json

# 4. register the scenario in the manifest (fragment form: assets/perf-scenarios.example.json)
#    "performance": { "scenarios": [ { "name": "smoke", "type": "smoke", ... } ] }

# 5. close
./scripts/qa.sh can-close <feature>
```

`perf-run.sh` reads the address from `qa.env` in this order: `PERF_BASE_URL` > `API_BASE_URL` > `BACKEND_API_URL`
> `E2E_BASE_URL` > `APP_BASE_URL`. Load testing hits the service itself, so check what those values point at and
override with `PERF_BASE_URL=http://host:port` when needed — never treat the browser address (`:3000`/`:5173`) as
the API.

Thresholds also come from the manifest, handed to k6 by `perf-run.sh` (`p95_ms` / `error_rate` / `rps_min`), so
k6's own verdict and the gate compare the same numbers and you never see "the script says pass, the gate says fail".

Without k6 installed it tells you what to install instead of letting you discover it halfway; `scripts/qa.sh doctor
--for execution` also lists k6 as an execution-level check.

## The result contract

One JSON per scenario, at `tests/qa/reports/<feature>/perf/<scenario>.json`:

| Field | Meaning | How the gate uses it |
|---|---|---|
| `scenario` / `type` | scenario name and type (smoke/load/stress/soak) | must match the manifest declaration |
| `script` | the script that produced it | traceability only, not part of the verdict |
| `started_at` / `environment` | time and environment name | cannot be empty — a result with no known origin is worthless |
| `duration_s` | run duration | < 5s counts as no evidence (the run had not warmed up) |
| `vus` | concurrency or target rate | for display |
| `metrics.p50/p95/p99_ms`, `error_rate`, `rps` | the core metrics | compared item by item against manifest thresholds |
| `thresholds` | the thresholds used | if they disagree with the manifest, the manifest wins |

Full example: `assets/perf-result.example.json`. k6's `handleSummary` produces it (already written in the skeleton).

## What G14 checks

With a `performance` block in the manifest, `can-close` runs this gate:

1. every declared scenario has a result file, and the JSON parses;
2. `scenario` / `type` match the declaration, and `type` is one of the four legal values;
3. required fields are present and all five metrics are numbers;
4. `p95_ms`, `error_rate` and `rps` (when declared) stay within threshold;
5. `verdict` must be `pass`, and `duration_s >= 5`;
6. the final report carries a `## Performance results` section naming every scenario.

Any miss reports `[CLOSE-GATE-14]` / `[PERF-THRESHOLD]` / `[PERF-RESULT]` / `[PERF-SCRIPT]` / `[PERF-REPORT]` and
names the missing scenario or breached metric.

With `performance.status = "opt_out"` and a `reason`, only a non-empty reason is checked. The reason cannot be
empty — "not applicable" is not a reason; "internal tool page, no real traffic" is.

## How to set thresholds

Do not guess. Two steps:

1. run `smoke` **against the target environment** and take the real p95;
2. set the `load` threshold from it, usually leaving 1.5–2x headroom; `error_rate` defaults to ≤ 1% (public
   endpoints) or ≤ 0.5% (core paths).

Thresholds live in the manifest rather than the script because **a threshold is a requirement**: changing it
should be a reviewable commit. `PERF_P95_MS` inside the script only seeds k6's own verdict; the manifest decides.

## How to schedule it in CI

| Scenario | Frequency | Notes |
|---|---|---|
| `smoke` | every PR | 10 seconds, catches "it collapses right after the change" |
| `load` | daily / pre-release | around 2 minutes |
| `stress` / `soak` | nightly | 30 minutes and up; keep it out of the PR path |

Never run the load generator on the same machine as the service under test — it steals CPU, and p95 becomes noise.
That is what the `environment` field is for: `ci-nightly` or `staging-load` says far more than `local`.

## Common traps

- **registering a load scenario after only running smoke**: the gate asks for a result per declared scenario and
  blocks on a missing one; equally, never fill a load file with smoke results — the `type` mismatch blocks it.
- **load testing against dirty data**: the scripts hit read-only endpoints. Pressure-testing writes requires
  seeding and cleanup, plus an `environment` that names the isolated environment.
- **celebrating a local score**: loopback, no network, no CDN — those numbers show a trend, not an SLA. Manifest
  thresholds belong on the target environment.
- **loosening thresholds over time**: a raised threshold should ride along with a requirement change, never with
  a desire to turn the gate green.

## What the example measured

Both `examples/rednote-lite` scenarios were really run (single-process Express on in-memory data, anonymous
read-only endpoints):

| Scenario | Concurrency | p50 | p95 | p99 | Error rate | rps | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| smoke | 5 VU / 11s | 1ms | 5ms | 9ms | 0 | 5.2 | pass |
| load | 50 VU / 91s | 2ms | 4ms | 8ms | 0 | 43.7 | pass |

These numbers only prove the plumbing and the gate work, **not production capacity** — one machine on in-memory
data proves nothing about scale. Raw results live in `tests/qa/reports/rednote-lite/perf/`, and the report closes
them out under `## Performance results`.

## Not covered yet

- backend resource usage (CPU / memory / GC / connection pool) — k6 only sees externally observable latency and
  error rates; machine internals need separate monitoring;
- real user interaction latency (INP) — Lighthouse uses TBT as a proxy; true INP needs RUM;
- long cross-service transactions — that needs distributed tracing data, outside this framework's scope.
