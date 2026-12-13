# QA Execution (Full) — <feature_slug> — <YYYY-MM-DD>（<轮次说明，可选>）

<!-- 本模板与 references/html-report.md §3 数据契约一一对应；复制后逐节填空，不要删小节。 -->

- **节点**：`qa execution`
- **分支**：`<branch>`（基于 <base>）
- **执行时间**：<YYYY-MM-DD HH:MM TZ>
- **结论**：<通过 / 未通过> — <一句话原因>
- **可视化报告**：`<feature>-full-qa-report-<date>.html` · <报告在线链接，或 UPLOAD_BLOCKED: 原因>

## 执行 Profile

<!-- qa.sh complete execution 的 has_section 硬校验项，不可删 -->

- 请求 profile：`full` / 实际 profile：`full`（HTTPRunner → Playwright → Lighthouse）
- <若有降级 / waiver 在此说明>

## 本轮关键发现

<!-- 端到端人话；tag: [bug]红 [risk]橙 [fixed]绿 [info]蓝；bug 不漏报不虚报 -->

- [bug] <标题>：<用户做了什么 → 预期看到什么 → 实际看到什么>（<spec/Case ID>）
- [risk] <标题>：<描述>
- [fixed] <标题>：<用户可见效果>
- [info] <标题>：<说明>

## 本轮变更（相比上一轮复跑）

<!-- 留档用，不渲染进 HTML -->

- <变更点>

## 执行环境

- 前端 `<url>`（<说明>）
- 后端 `<url>`（<说明>）
- 订单数据：<HTTPRunner 指向 / Playwright 真值来源>
- 登录态：<globalSetup 账号来源>

## 测试执行结果

<!-- KPI 三卡数据源；耗时写进括号会被自动提取 -->

| 层 | 结果 | 备注 |
| --- | --- | --- |
| Playwright E2E | **<n> passed / <n> failed / <n> skipped**（<时长>, <workers>） | <备注> |
| HTTPRunner | **<n> passed / <n> failed**（<时长>） | <备注> |
| Lighthouse | <order-list PASS/FAIL / order-detail PASS/FAIL> | <备注> |

## 通过率按优先级聚合

| 优先级 | 总数 | passed | failed | skipped |
| --- | --- | --- | --- | --- |
| P0 | <n> | <n> | <n> | <n> |
| P1 | <n> | <n> | <n> | <n> |
| P2 | <n> | <n> | <n> | <n> |

## §Lighthouse 性能监控

- 阈值：LCP ≤ 2500ms / TBT ≤ 200ms / CLS ≤ 0.1（median of 3 runs）
- 完整报告：`tests/performance/lighthouse/reports/<ts>.md`

| 页面 | LCP (≤2500ms) | INP·TBT (≤200ms) | CLS (≤0.100) | 结论 |
| --- | --- | --- | --- | --- |
| <page> `<path>` | <n>ms ✅ | <n>ms ❌ | <v> ✅ | FAIL |

## §HTTPRunner Response Time

- 阈值：<断言写法>（<n>ms）
- 采样：<n> 个 step 带 rt 数据；rt 断言 pass <n> / fail <n>
- 分布：p50 <n>ms · p95 <n>ms · p99 <n>ms · max <n>ms · avg <n>ms
- 判断：<整体结论>

### rt 超阈接口清单

<!-- 行数 = rt fail 数；无超阈写"本轮无 rt 超阈接口" -->

| 接口 | 说明 | YAML step | 实测 | 阈值 |
| --- | --- | --- | --- | --- |
| `<method> <path> · <operation>` | <用途人话> | `<file>.yaml · <step>` | <n>ms | <n>ms |

## 失败详情

<!-- 总行数 = PW failed 数；不通过的预期 = 端到端人话；标题带 Case ID 保证截图可匹配 -->

### <spec>.spec.ts

| P | Case ID | 模块 | 用例标题 | 不通过的预期 | 文件:行 |
| --- | --- | --- | --- | --- | --- |
| P0 | TC-XXX-NNN | <Module / Sub> | <标题> | <用户做了什么 → 预期 → 实际> | `live/<spec>.spec.ts:<n>` |

## 接口自动化失败详情

<!-- 总行数 = HR failed 数 − rt 超阈条数；rt 条目不重复列 -->

### <失败类别>（<n> 条）

| 接口 | YAML step | 失败断言 | 期望 vs 实际 | 判断 |
| --- | --- | --- | --- | --- |
| `<method> <path> · <operation>` | `<file>.yaml · <step>` | `<字段>` | 期望 <x>，实际 <y> | <端到端人话判断> |

## Skip 详情

<!-- 按功能模块分组，不逐条罗列；合计 = PW skipped 数（合计行不用手写） -->

| 功能模块 | Skip 数 | 端到端说明 |
| --- | --- | --- |
| <模块名> | <n> | <跳过了什么、为什么、什么条件恢复> |

## 失败摘要

<!-- Step 05/06 消费；格式按 step prompt §失败摘要规范（根因 5 分类 + Bug 描述硬性写法） -->

### 失败的 Playwright test（共 <n> 条，按根因分类分组）

<!-- bug_sentinel / cascade / assertion_failure / test_infra_issue / data_insufficient 各一张表 -->

### 失败的 HTTPRunner step（共 <n> 条）

| YAML 路径 | step name | Case ID | 失败 validator | 实际值 vs 期望值 | 根因分类 | Bug 描述 |
| --- | --- | --- | --- | --- | --- | --- |

### Step 05 增量重跑指引

```
spec: <spec>.spec.ts    bug_sentinel: <ids>    test_infra: <ids>    cascade: <ids>
```

## 未执行说明

- 实际 profile：`full`，<三层执行情况>
- <跳过项 / 跳过原因 / waiver>
- close gate <满足/不满足> 原因：<一句话>
