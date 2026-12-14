/**
 * k6 压测脚本骨架 —— 复制到 tests/performance/load/<feature>.js 再改。
 *
 * 四个场景（smoke / load / stress / soak）共用一份脚本，用 PERF_SCENARIO 选。
 * 结果由 handleSummary 写成门禁认的 JSON（路径来自 PERF_OUT，由 scripts/perf-run.sh 注入）。
 *
 * 只打只读接口：压测不该改数据，也不该依赖登录态。
 */
import http from 'k6/http'
import { check, sleep } from 'k6'

const BASE = __ENV.BASE_URL || 'http://localhost:4000'
const SCENARIO = __ENV.PERF_SCENARIO || 'smoke'
const P95_LIMIT = Number(__ENV.PERF_P95_MS || 300)
const ERR_LIMIT = Number(__ENV.PERF_ERROR_RATE || 0.01)

const profiles = {
  smoke: { executor: 'constant-vus', vus: 5, duration: '10s' },
  load: {
    executor: 'ramping-vus', startVUs: 0,
    stages: [{ duration: '20s', target: 50 }, { duration: '60s', target: 50 }, { duration: '10s', target: 0 }],
  },
  stress: {
    executor: 'ramping-arrival-rate', startRate: 10, timeUnit: '1s', preAllocatedVUs: 30, maxVUs: 300,
    stages: [{ duration: '20s', target: 50 }, { duration: '20s', target: 100 }, { duration: '20s', target: 200 }, { duration: '20s', target: 0 }],
  },
  soak: { executor: 'constant-vus', vus: 10, duration: '30m' },
}

export const options = {
  scenarios: { [SCENARIO]: profiles[SCENARIO] },
  thresholds: {
    http_req_failed: [`rate<${ERR_LIMIT}`],
    http_req_duration: [`p(95)<${P95_LIMIT}`],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(50)', 'p(95)', 'p(99)', 'max'],
}

export default function () {
  const res = http.get(`${BASE}/api/health`, { tags: { endpoint: 'health' } })
  check(res, { 'health 200': (r) => r.status === 200 })
  sleep(1)
}

export function handleSummary(data) {
  const dur = data.metrics.http_req_duration.values
  const errRate = data.metrics.http_req_failed.values.rate
  const result = {
    scenario: SCENARIO,
    type: SCENARIO,
    script: 'tests/performance/load/<feature>.js',
    started_at: new Date(Date.now() - data.state.testRunDurationMs).toISOString(),
    duration_s: Math.round(data.state.testRunDurationMs / 1000),
    vus: SCENARIO === 'smoke' ? 5 : SCENARIO === 'load' ? 50 : SCENARIO === 'soak' ? 10 : 300,
    environment: __ENV.PERF_ENV || 'local',
    metrics: {
      p50_ms: Math.round(dur['p(50)'] || 0),
      p95_ms: Math.round(dur['p(95)'] || 0),
      p99_ms: Math.round(dur['p(99)'] || 0),
      error_rate: Number(errRate.toFixed(4)),
      rps: Number((data.metrics.http_reqs.values.rate || 0).toFixed(1)),
    },
    thresholds: { p95_ms: P95_LIMIT, error_rate: ERR_LIMIT },
    verdict: errRate <= ERR_LIMIT && (dur['p(95)'] || 0) <= P95_LIMIT ? 'pass' : 'fail',
  }
  const files = {}
  if (__ENV.PERF_OUT) files[__ENV.PERF_OUT] = JSON.stringify(result, null, 2)
  return files
}
