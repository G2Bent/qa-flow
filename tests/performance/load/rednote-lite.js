/**
 * rednote-lite 压测脚本（k6）— 四个场景共用一份脚本，按 PERF_SCENARIO 选。
 *
 * 只打匿名只读接口：/api/feed、/api/notes/:id。压测不该改数据，
 * 也不该依赖登录态，否则每次跑都要先造账号、跑完还要清。
 *
 * 跑法（仓库根目录）：
 *   scripts/perf-run.sh rednote-lite smoke      # 10 秒冒烟
 *   scripts/perf-run.sh rednote-lite load       # 约 2 分钟负载
 *   scripts/perf-run.sh rednote-lite stress     # 阶梯加压找拐点
 *   scripts/perf-run.sh rednote-lite soak       # 30 分钟稳定性
 *
 * 结果落 tests/qa/reports/<feature>/perf/<scenario>.json（由 scripts/perf-run.sh 指定路径）。
 */
import http from 'k6/http'
import { check, sleep } from 'k6'
import { Rate } from 'k6/metrics'

const BASE = __ENV.BASE_URL || 'http://localhost:4000'
const SCENARIO = __ENV.PERF_SCENARIO || 'smoke'

// 阈值来自 manifest 的 performance.scenarios[].thresholds；脚本侧的默认值只用于
// k6 自己算 verdict，最终判定仍以门禁读那份结果 JSON 时的 manifest 阈值为准。
const P95_LIMIT = Number(__ENV.PERF_P95_MS || 300)
const ERR_LIMIT = Number(__ENV.PERF_ERROR_RATE || 0.01)

const business_failures = new Rate('business_failures')

const profiles = {
  smoke: {
    executor: 'constant-vus',
    vus: 5,
    duration: '10s',
    gracefulStop: '2s',
  },
  load: {
    executor: 'ramping-vus',
    startVUs: 0,
    stages: [
      { duration: '20s', target: 50 },
      { duration: '60s', target: 50 },
      { duration: '10s', target: 0 },
    ],
    gracefulStop: '5s',
  },
  stress: {
    executor: 'ramping-arrival-rate',
    startRate: 10,
    timeUnit: '1s',
    preAllocatedVUs: 30,
    maxVUs: 300,
    stages: [
      { duration: '20s', target: 50 },
      { duration: '20s', target: 100 },
      { duration: '20s', target: 200 },
      { duration: '20s', target: 0 },
    ],
    gracefulStop: '10s',
  },
  soak: {
    executor: 'constant-vus',
    vus: 10,
    duration: '30m',
    gracefulStop: '10s',
  },
}

export const options = {
  scenarios: { [SCENARIO]: profiles[SCENARIO] },
  thresholds: {
    http_req_failed: [`rate<${ERR_LIMIT}`],
    http_req_duration: [`p(95)<${P95_LIMIT}`],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(50)', 'p(95)', 'p(99)', 'max'],
}

const JSON_HEADERS = { headers: { Accept: 'application/json' } }

function feed() {
  const res = http.get(`${BASE}/api/feed?limit=10`, { ...JSON_HEADERS, tags: { endpoint: 'feed' } })
  const ok = check(res, {
    'feed 200': (r) => r.status === 200,
    'feed has items': (r) => Array.isArray(r.json('data.items')),
  })
  business_failures.add(!ok)
  return res
}

function detail() {
  const res = http.get(`${BASE}/api/feed?limit=10`, { ...JSON_HEADERS, tags: { endpoint: 'feed-for-id' } })
  if (res.status !== 200) {
    business_failures.add(true)
    return
  }
  const items = res.json('data.items') || []
  if (!items.length) {
    business_failures.add(true)
    return
  }
  const id = items[0].id
  const one = http.get(`${BASE}/api/notes/${id}`, { ...JSON_HEADERS, tags: { endpoint: 'note-detail' } })
  const ok = check(one, {
    'detail 200': (r) => r.status === 200,
    'detail has body': (r) => typeof r.json('data') === 'object',
  })
  business_failures.add(!ok)
}

export default function () {
  // 7:3 读写比——读列表多，详情少，模拟浏览行为并顺带打到两条不同 SQL 路径。
  if (Math.random() < 0.7) {
    feed()
  } else {
    detail()
  }
  sleep(Math.random() * 1.5 + 0.5)
}

export function handleSummary(data) {
  const dur = data.metrics.http_req_duration ? data.metrics.http_req_duration.values : {}
  const errRate = data.metrics.http_req_failed ? data.metrics.http_req_failed.values.rate : 1
  const rps = data.metrics.http_reqs ? data.metrics.http_reqs.values.rate : 0
  const p95 = dur['p(95)'] || 0
  const verdict = errRate <= ERR_LIMIT && p95 <= P95_LIMIT ? 'pass' : 'fail'

  const result = {
    scenario: SCENARIO,
    type: SCENARIO,
    script: 'tests/performance/load/rednote-lite.js',
    started_at: new Date(Date.now() - data.state.testRunDurationMs).toISOString(),
    duration_s: Math.round(data.state.testRunDurationMs / 1000),
    vus: SCENARIO === 'load' ? 50 : SCENARIO === 'smoke' ? 5 : SCENARIO === 'soak' ? 10 : 300,
    environment: __ENV.PERF_ENV || 'local',
    metrics: {
      p50_ms: Math.round(dur['p(50)'] || dur.med || 0),
      p95_ms: Math.round(p95),
      p99_ms: Math.round(dur['p(99)'] || 0),
      error_rate: Number(errRate.toFixed(4)),
      rps: Number(rps.toFixed(1)),
    },
    thresholds: { p95_ms: P95_LIMIT, error_rate: ERR_LIMIT },
    verdict,
  }

  const out = __ENV.PERF_OUT
  const files = {}
  if (out) files[out] = JSON.stringify(result, null, 2)
  return { ...files, stdout: `\n[perf] ${SCENARIO} verdict=${verdict} p95=${result.metrics.p95_ms}ms err=${result.metrics.error_rate} rps=${result.metrics.rps}\n` }
}
