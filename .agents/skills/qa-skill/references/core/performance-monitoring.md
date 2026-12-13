# 性能监控公共标准

> 本文件聚焦**一件事**：QA 自动化必须默认覆盖性能监控，新增 feature / 页面 / endpoint **不应再有"忘了加 perf 检查"的可能**。
>
> 与 [`assertion-strength.md`](assertion-strength.md) 是兄弟节——前者管"断言够不够强"，本文件管"性能维度有没有覆盖"。冲突时各管各的，互不覆盖。

## §0 为什么需要这套标准

性能债的特点：**不会让 e2e 红、不会让 HTTPRunner 红，但会让用户红**。线上 LCP 飙到 5s、后端接口超 1s，功能测试照样 PASS——因为没有人显式断言 "≤ 2.5s"。

历史上同类问题的处置方式都是"出事之后做 RCA、补一个监控、然后慢慢忘掉"。这套标准的目标是把性能监控钉在**自动化的默认产物里**，让它跟 status_code 断言、catalog 真值一样不可能漏。

三条核心约束：

1. **HTTPRunner 每个 step 必须带 rt 断言**（默认 ≤ 700ms）——硬约束，lint 强制
2. **每个新增用户可见页面必须在 lighthouse `pages.<feature>.ts` 登记**——软约束（review 阶段提醒）
3. **`full` profile 默认执行 lighthouse 阶段，result.md 必须收口性能数据**——硬约束，close-gate 检查

## §1 默认阈值

| 维度 | 指标 | 阈值 | 来源 |
| --- | --- | --- | --- |
| **后端单接口** | HTTPRunner response_time | ≤ 700ms | 本仓库默认值；可单步 override |
| **前端 Web Vitals** | LCP（median of N） | ≤ 2500ms | Web Vitals "Good" 边界 |
| **前端 Web Vitals** | TBT（median of N，作为 INP 实验室代理） | ≤ 200ms | INP 合成审计测不到，TBT 是 Web Vitals 官方推荐的 lab proxy |
| **前端 Web Vitals** | CLS（median of N） | ≤ 0.1 | Web Vitals "Good" 边界 |

`N` 默认为 3，可通过 `LH_RUNS` 环境变量调整。断言基准统一是 **median**，不是 mean——抗冷启 / 离群值。

## §2 HTTPRunner rt 断言（硬约束）

### §2.1 强制要求

`tests/integration/<domain>/*.yaml` 里**每一个** `teststeps[*].validate` 数组必须至少包含一行：

```yaml
- {check: '${rt($response)}', comparator: less_than, expect: 700}
```

`rt($response)` 是 `tests/integration/<feature>/debugtalk.py` 里暴露的辅助函数，返回当前 step 的 response time（ms）。

### §2.2 单步 override 与豁免

阈值可以单步 override（**写死数字，不允许放任意大**）：

```yaml
- {check: '${rt($response)}', comparator: less_than, expect: 1500}   # CSV 导出场景
```

豁免必须在 step 注释里说明原因 + 关联 ticket：

```yaml
# rt-waiver: bulk aggregation, 数据量 5w+ 时上限 3s — 跟踪 INFRA-1284 优化
- {check: '${rt($response)}', comparator: less_than, expect: 3000}
```

**禁止**整段删除 rt 断言行——lint 会扫描并阻断 close-gate。即便豁免到 30s，也必须保留断言行 + 注释说明。

### §2.3 适用范围（哪些 step 必须带 rt）

默认所有 HTTPRunner step 都必须带。明确的豁免类型：

| 豁免类型 | 理由 | 替代监控 |
| --- | --- | --- |
| 长轮询 / SSE | rt 没有意义 | 用 e2e 验证消息到达延迟 |
| 文件下载（CSV / PDF / 压缩包） | rt 包含 stream 时间 | 用文件大小 + 起始 byte 时间 |
| 回调验证 | 接受方非测试目标 | 用 e2e 验证回调到达 |

豁免类型的 step 可以不带 rt 断言，但 YAML 注释里必须写 `# rt-exempt: <reason>`，lint 见到此标记则跳过。

## §3 Lighthouse 页面登记（软约束 + close-gate 兜底）

### §3.1 文件组织：`pages.<feature>.ts`

每个 feature 自己一个文件：

```
tests/performance/lighthouse/
├── pages.ts                        # 聚合 + 按 LH_FEATURE 过滤
├── pages.my-feature.ts        # Order 模块的页面
├── pages.my-settings.ts     # Settings 模块（未来新增）
└── pages.<feature>.ts              # 每个新 feature 一份
```

`pages.<feature>.ts` 导出 `PAGES: PageDef[]`，每条带 `feature` tag（与文件名一致）：

```ts
import type { PageDef } from './pages.js'
import { seed } from '../../e2e/seeds/loader.js'

export const PAGES: PageDef[] = [
  { feature: 'my-feature', name: 'note-detail',
    path: `/note/${seed('sample-active').noteId}` },
]
```

`pages.ts` 静态聚合所有 `pages.<feature>.ts`，并按 `LH_FEATURE` 过滤——`scripts/qa.sh execution` 会自动设此环境变量。

### §3.2 设计阶段（qa-case-design）必须确认

每个 feature 设计时检查"用户可见页面"清单：

- 完全新页面（不在 `pages.*.ts` 任何一个文件里）→ 设计阶段就要把条目加进去
- 复用现有页面但加新 tab / 路由 → 视为新页面（不同 path 即不同 audit 目标）
- 内部 dev / debug 页面、单次 onboarding flow → 不需登记

软约束：reviewer agent（qa-design-review）扫"用户可见页面 vs pages 注册情况"差集，缺失的提醒补登记，不阻塞 close。

### §3.3 close-gate 兜底（硬约束）

`scripts/qa.sh can-close <feature> --profile full` 必须通过：

- 当前 feature 在 pages.ts 经 LH_FEATURE 过滤后**至少有 1 个条目**——否则要求显式 `LH_OPT_OUT=1` 并在 result.md 里写明理由（与 close-gate waiver 等价）
- result.md 包含 §Lighthouse 性能监控 子节
- 该 feature 的最近一次 lighthouse 运行有报告产物（`tests/performance/lighthouse/reports/<ts>.md`）

### §3.4 单页阈值 override

```ts
{ feature: 'my-feature', name: 'order-bulk-report',
  path: '/os/orders/reports/bulk',
  thresholds: { lcp: 4000 } }   // 大报表，放宽 LCP；其他保持默认
```

override 必须有理由——pages.<feature>.ts 文件顶部 `// thresholds-override-rationale:` 注释一段说明。

## §4 执行阶段（qa-execution full profile）

### §4.1 默认执行顺序

`scripts/qa.sh enter <feature> execution` 后，`full` profile 执行三阶段：

1. HTTPRunner（含 rt 断言）
2. Playwright e2e
3. **Lighthouse**（自动调起，`LH_FEATURE=<feature>` 自动注入）

第 3 阶段失败不立即中止——要让 result.md 收口收齐。所有阶段结果合并到一份 result.md。

`quick` profile 跳过 lighthouse 阶段（perf 不在快速反馈窗口）。

### §4.2 result.md §Lighthouse 性能监控 子节

```markdown
## §Lighthouse 性能监控

- 阈值：LCP ≤ 2500ms / TBT ≤ 200ms / CLS ≤ 0.1（median of 3 runs）
- 完整报告：`tests/performance/lighthouse/reports/<ts>.md`

| 页面 | LCP (median) | INP·TBT (median) | CLS (median) | 总结果 |
| --- | --- | --- | --- | --- |
| order-list | ✅ 2387ms | ❌ 533ms | ✅ 0.002 | ❌ FAIL |
| order-detail | ❌ 3158ms | ❌ 520ms | ✅ 0.056 | ❌ FAIL |

失败明细见 §失败摘要 / `assertion_failure` 或 `bug_sentinel` 子表。
```

### §4.3 失败归类——沿用 5 类，不新增

性能失败（rt / LCP / TBT / CLS 超阈值）按现有 5 类失败分类处理：

- 历史负债 / 首次接入未达标 → `bug_sentinel`，`Bug 描述` 写"`<指标>` 实测 X，超阈值 Y"
- 之前过线、本次回归 → `assertion_failure`，建议修复方向写"性能优化（BE 慢查询 / FE bundle / 缓存）"
- 单次抖动、多次重跑稳定 → `test_infra_issue`，要求 `--workers=1` 串行重跑确认

不新增 `performance_regression` 分类——性能失败的处理路径与 `bug_sentinel` / `assertion_failure` 一致，分裂分类只增加负担。

## §5 lint 实现（硬约束兜底）

[`scripts/lint-httprunner-rt.py`](../../../../../scripts/lint-httprunner-rt.py) 扫所有 `tests/integration/<domain>/*.yaml`，规则：

- 每个 `teststeps[*]` 必须满足下列任一：
  - `validate` 数组中至少 1 条 `check` 字段含 `${rt($response)}`
  - 该 step 在 YAML 注释里有 `# rt-exempt: <reason>` 标记

违反则非零退出，列出 file + step name + 行号。

`scripts/qa.sh can-close` 在 close-gate 检查里调用此脚本，任一违反即拒绝 close。

## §6 不在本标准范围内（避免 scope creep）

- **真实用户监控（RUM）**：本标准只管合成 / 实验室监控；线上 RUM（INP、Web Vitals 真实采样、APM）走基础设施团队的另一套体系
- **后端服务级 SLO**：CPU / memory / GC / 数据库连接池等不在 QA 自动化范围
- **压测**：单接口连续打、并发场景压测不在本标准——本标准管"单次请求 / 单次页面加载"的指标，不管承载能力

需要时这些通过其他渠道独立建设。

## §7 变更记录

- 2026-05-09 初版：定义 rt / LCP / TBT / CLS 默认阈值、`pages.<feature>.ts` 组织、`full` profile 自动跑 lighthouse、lint 硬约束
