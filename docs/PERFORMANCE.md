# 性能测试

性能在 qa-flow 里分三层，各自管不同的问题。别用一层去覆盖三层——它们的工具、时长、失败含义都不一样。

| 层 | 管什么 | 工具 | 门禁 | 什么时候跑 |
|---|---|---|---|---|
| **页面体验** | LCP / TBT / CLS 是否回退 | Lighthouse（Playwright 驱动） | G11：页面必须登记 `pages.<feature>.ts`，或 `LH_OPT_OUT: <理由>` | `full` profile 每轮都跑 |
| **单接口耗时** | 某个接口单次请求是否超过 700ms | HTTPRunner 的 `${rt($response)}` 断言 | G10：每个 step 必须带 rt 断言 | 每次接口自动化 |
| **容量 / 并发** | 50 并发下 p95 是多少、多少并发开始劣化、跑 30 分钟会不会漏 | k6 | **G14**：声明了就必须有结果且不超阈值 | 按需声明；stress/soak 放 nightly |

前两层是默认开的（想不做要显式放弃），第三层是**要显式声明才开**——压测需要真环境、时间窗和独立机器，默认开会让每个 feature 都背上一轮几分钟到几十分钟的等待。

## 什么时候该声明 `performance`

| 情况 | 建议 |
|---|---|
| 新接口 / 改了查询或索引 / 加了缓存 | 至少跑 `smoke`，登记进 manifest |
| 有大促、活动、批量导入这类突发流量 | `load`（目标并发下的 p95 与错误率） |
| 拿不准系统拐点在哪 | `stress`，找拐点，结果只用于决策，阈值可放宽 |
| 长期运行的进程（轮询、worker、长连接） | `soak`，看内存/连接是否单调增长 |
| 纯内部工具、无真实流量 | `opt_out` + 理由（接口 SLA 已由 rt 断言覆盖） |

## 接入五步

```bash
# 1. 抄脚本骨架，改成你的接口
cp assets/k6-load.example.js tests/performance/load/<feature>.js

# 2. 跑一次冒烟（需要被测服务在跑）
scripts/perf-run.sh <feature> smoke

# 3. 结果已落在 tests/qa/reports/<feature>/perf/smoke.json

# 4. 把场景登记进 manifest（片段照 assets/perf-scenarios.example.json）
#    "performance": { "scenarios": [ { "name": "smoke", "type": "smoke", ... } ] }

# 5. 收口
./scripts/qa.sh can-close <feature>
```

`perf-run.sh` 会自动读 `qa.env` 里的地址，优先级 `PERF_BASE_URL` > `API_BASE_URL` > `BACKEND_API_URL` >
`E2E_BASE_URL` > `APP_BASE_URL`。压测要打的是服务本身，所以看清 `qa.env` 里这几个值指向哪里，
不对就用 `PERF_BASE_URL=http://host:port` 临时覆盖，别把浏览器地址（`:3000`/`:5173`）当成 API。

阈值也由 `perf-run.sh` 从 manifest 里读出来传给 k6（`p95_ms` / `error_rate` / `rps_min`），
这样 k6 自己算的 verdict 和门禁用的是同一组数，不会出现「脚本说 pass、门禁说 fail」。

没有 k6 时它会直接告诉你装什么，不会让你跑到一半才发现；`scripts/qa.sh doctor --for execution`
也会把 k6 列为执行档检查项。

## 结果契约

一份 JSON，一行场景一份，落在 `tests/qa/reports/<feature>/perf/<scenario>.json`：

| 字段 | 含义 | 门禁怎么用 |
|---|---|---|
| `scenario` / `type` | 场景名与类型（smoke/load/stress/soak） | 必须和 manifest 里声明的一致 |
| `script` | 产生这份结果的脚本 | 可追溯，不参与判定 |
| `started_at` / `environment` | 时间与环境名 | 不能为空——不知道在哪跑的结结果没有意义 |
| `duration_s` | 持续时间 | < 5s 视为无效证据（跑完还没热身） |
| `vus` | 并发或目标速率 | 展示用 |
| `metrics.p50/p95/p99_ms`、`error_rate`、`rps` | 核心指标 | 与 manifest 阈值逐项比较 |
| `thresholds` | 本次用的阈值 | 与 manifest 不一致时以 manifest 为准 |

完整示例：`assets/perf-result.example.json`。k6 的 `handleSummary` 负责生成它（骨架里已经写好）。

## G14 检查什么

manifest 里有 `performance` 段时，`can-close` 才会跑这条：

1. 每个声明的场景都有结果文件，且 JSON 可解析；
2. `scenario` / `type` 与声明一致，`type` 只能是四个合法值；
3. 必备字段不缺，五个指标都是数值；
4. `p95_ms`、`error_rate`、`rps`（声明了才有）不超阈值；
5. `verdict` 必须是 `pass`，`duration_s ≥ 5`；
6. 最终报告含 `## 性能结果` 段，且每个场景名都出现在里面。

任一条不满足 → `[CLOSE-GATE-14]` / `[PERF-THRESHOLD]` / `[PERF-RESULT]` / `[PERF-SCRIPT]` / `[PERF-REPORT]`，报错里直接写清缺哪个场景、超了哪个指标。

`performance.status = "opt_out"` 且带 `reason` 时只校验理由非空，不要求结果。理由不能是空的——"不适用"不是理由，"内部工具页，无真实流量"才是。

## 阈值怎么定

不要拍脑袋。两步：

1. 先在**目标环境**跑 `smoke`，拿到真实 p95；
2. 以此为基础设 `load` 阈值，通常留 1.5–2 倍余量；`error_rate` 默认 ≤ 1%（对外接口）或 ≤ 0.5%（核心链路）。

阈值写在 manifest 里而不是脚本里，是因为**阈值属于需求**，改阈值应该是一次可 review 的提交。脚本里的 `PERF_P95_MS` 只是 k6 自身出 verdict 的默认值，最终判定以 manifest 为准。

## CI 怎么放

| 场景 | 频率 | 说明 |
|---|---|---|
| `smoke` | 每个 PR | 10 秒，能抓到"改完直接崩"这类问题 |
| `load` | 每日 / 发版前 | 2 分钟左右 |
| `stress` / `soak` | nightly | 30 分钟起，别塞进 PR 流程 |

压测机器与被测服务**不要同机**——同机会把 CPU 抢成瓶颈，p95 变成噪音。结果里的 `environment` 就是为这件事留的：`ci-nightly`、`staging-load` 这类名字比 `local` 有意义得多。

## 常见坑

- **只跑 smoke 就登记 load**：门禁按声明的场景逐个要结果，缺了会拦；但反过来，别用 smoke 的结果去填 load 的文件——`type` 对不上会拦。
- **压测打脏数据**：脚本只打只读接口。要压写接口，就必须带造数与清理，且结果里的 `environment` 写清是哪个隔离环境。
- **在本地压出好成绩**：本机回环、无网络、无 CDN，数字只能看趋势，不能当 SLA。manifest 阈值应基于目标环境。
- **阈值越调越松**：阈值上调应该跟着需求变更一起 commit，而不是为了让门禁变绿。

## 示例跑出来的数

`examples/rednote-lite` 的两个场景是真跑过的（本地单进程 Express + 内存数据，只打匿名只读接口）：

| 场景 | 并发 | p50 | p95 | p99 | 错误率 | rps | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| smoke | 5 VU / 11s | 1ms | 5ms | 9ms | 0 | 5.2 | pass |
| load | 50 VU / 91s | 2ms | 4ms | 8ms | 0 | 43.7 | pass |

这组数只证明链路和门禁是通的，**不代表生产容量** —— 单机 + 内存数据的数字没有参考价值。
原始结果在 `tests/qa/reports/rednote-lite/perf/`，报告里收口在 `## 性能结果` 段。

## 还没覆盖的

- 后端资源占用（CPU / 内存 / GC / 连接池）——k6 只测外部可观测的延迟与错误率，机器内部指标需要另接监控；
- 前端真实用户交互延迟（INP）——Lighthouse 用 TBT 代理，真实 INP 要 RUM；
- 长链路事务（跨服务）——需要分布式追踪数据，不在本框架范围。
