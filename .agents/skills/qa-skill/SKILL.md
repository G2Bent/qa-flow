---
name: qa-skill
description: Use when a task needs QA workflow control, including scope judgment, QA Gate output, sub-skill routing, automation planning, execution, or release validation.
---

# QA 总控

这个 skill 是 QA workflow 的总控入口，只负责：

- Preflight
- QA Gate
- 节点路由
- 脚本入口约束

不要在这里展开功能测试用例、接口测试用例、自动化映射、执行细节或报告模板。这些内容应下沉到对应 sub-skill。

## 核心原则

1. QA 的唯一设计基线是完整测试基线
2. 不再以 smoke baseline 作为设计或完成标准
3. `quick / full / release` 仅是执行 profile
4. 默认执行 profile 为 `full`
5. 所有优先级 functional case 都必须有执行归属
6. `quick` 不能作为 close gate 依据

## Sub-skill 全景

| Sub-skill | 职责 | SKILL.md 路径 |
| --- | --- | --- |
| `qa-gap-analysis` | PRD、设计与历史知识库差异分析 | `sub-skills/qa-gap-analysis/SKILL.md` |
| `qa-case-design` | 开发前完整 functional 用例、风险和不覆盖项设计 | `sub-skills/qa-case-design/SKILL.md` |
| `qa-design-review` | 开发前功能测试用例设计评审 | `sub-skills/qa-design-review/SKILL.md` |
| `qa-execution-review` | 开发后执行设计评审 | `sub-skills/qa-execution-review/SKILL.md` |
| `qa-execution-design` | 开发后完整执行设计、field matrix、自动化映射与执行 profile 计划 | `sub-skills/qa-execution-design/SKILL.md` |
| `qa-automation` | 将执行设计落成 Playwright 脚本与 HTTPRunner YAML | `sub-skills/qa-automation/SKILL.md` |
| `qa-execution` | 按 profile 执行 Playwright / HTTPRunner 并收集结果 | `sub-skills/qa-execution/SKILL.md` |
| `qa-report` | 汇总结果、blocker 与发版建议 | `sub-skills/qa-report/SKILL.md` |

## 默认 Workflow

仓库默认 QA workflow 为：

`qa-gap-analysis -> qa-case-design -> qa-design-review -> 开发 -> qa-execution-design -> qa-execution-review -> qa-automation -> qa-execution -> qa-report`

规则：

- 开发前只做 functional QA 设计
- 开发后才做 execution design
- 页面型验证默认进入 Playwright
- 接口自动化默认且唯一使用 HTTPRunner

### `development` 节点说明

`scripts/qa.sh` 的 `STATE_NODES` 中存在一个 `development` 占位节点。它只用来表达 "case-review-design 通过后、execution-design 开始前的开发窗口"，**不属于 QA workflow 的任何产物节点**，因此：

- 它没有对应的 sub-skill，也没有对应的 step-prompt
- 它不在 `COMPLETABLE_NODES` 中，不能通过 `scripts/qa.sh complete` 结束
- 它唯一的推进方式是：从 `development` 直接 `scripts/qa.sh enter <feature> execution-design` —— 脚本内有专门的过渡分支处理这一步
- 不要把它当作 "开发阶段的 QA 子节点" 去给它安排 artifact 或 review

如果你看到 `status` / `route` 里当前节点是 `development`，唯一的正向动作就是进入 `execution-design`。

## 默认执行 Profile

- `quick`
  - 显式 opt-in
  - 仅用于开发中快速反馈
- `full`
  - 默认 profile
  - 作为开发完成后的标准执行口径
- `release`
  - 在 `full` 基础上增加 required manual checks

若未显式指定 profile，统一按 `full` 解释。

## Preflight

进入任何 QA 动作前，先确认：

1. 当前改动范围
   - 前端
   - 后端
   - 前后端同时
   - 仅文档 / 仅知识库
2. 当前阶段
   - 开发前
   - 开发后
   - 自动化整理
   - 自动化执行
   - 报告收口
3. 输入资料是否具备
   - PRD
   - 设计稿 / 设计文档
   - 历史知识库
   - 现有 functional 基线
   - 实际实现结果（若处于开发后）
4. 是否需要系统规格知识：读 `knowledge/spec/index.md`（存在时），它是长期沉淀的系统全貌，不是本 feature 的产物

若 Preflight 缺失关键输入，应先说明阻塞项，再决定是否继续。

若任务依赖测试环境账号、店铺、`app-key` 或其他联调资料，优先查看 `tests/qa/test-data/`。

该目录是 QA 与开发共用的测试环境资料索引，不应存放明文敏感凭证；详细使用规则见 `tests/qa/test-data/README.md`。

测试数据（笔记、评论、账号等业务实体）的 source of truth 是 catalog `tests/qa/test-data/seeds/catalog.json`，详见 `references/catalog-management.md`。功能用例 / Playwright spec / 接口用例三个面共同消费同一份 catalog；seed discovery（`tests/e2e/seeds/discover.ts`）只用于从真实环境找出数据并核对 catalog 是否仍然成立，不是数据源。

> 造数（seed）不是独立节点：声明落在 `execution-design`，实现与消费落在 `automation`。三种策略见 `docs/INTEGRATION.md`。

## QA Gate

进入任何 QA 节点前，必须先给出 `QA Gate`，至少包含：

- `Preflight`
- `Review gate`
- `Execution gate`
- `Release gate`

且明确：

- 当前 scope
- 当前阶段
- 默认执行 profile 为 `full`
- 若只打算执行 `quick`，必须显式说明这不是完成依据

未给出 `QA Gate` 前，不得直接运行 Playwright、HTTPRunner 或其他测试执行动作。

## 脚本入口

QA workflow 的固定入口为：

- `scripts/qa.sh`

进入任一 QA 节点时，统一按以下顺序执行：

1. 先在对话里输出 `QA Gate`
2. 再运行：
   - `scripts/qa.sh enter <feature> <node> [--frontend] [--backend]`

当前节点产物完成后，运行：

- `scripts/qa.sh complete <feature> <node> --artifact <path> [...]`

中断后恢复任务使用：

- `scripts/qa.sh status <feature>`

查看 feature 当前允许流向时，运行：

- `scripts/qa.sh route <feature>`

查看默认 profile 与 close gate 要求时，运行：

- `scripts/qa.sh profile <feature>`

在准备把整个任务表述为“已完成”前，必须再运行：

- `scripts/qa.sh can-close <feature>`

唯一允许的 workflow state 由 `scripts/qa.sh` 写入 `tests/qa/workflows/*.json`。
唯一允许的覆盖事实由 execution-design 产出的 machine-readable manifest 提供。

## 路由规则

- 当 PRD、设计或历史知识之间存在模糊点、冲突点或覆盖疑问时，进入 `qa-gap-analysis`
- 当任务处于开发前 QA 设计阶段时，进入 `qa-case-design`
- 当开发前 QA 设计产物已生成时，进入 `qa-design-review`
- 当开发完成后需要把功能测试设计转成执行设计时，进入 `qa-execution-design`
- 当执行设计产物已生成时，进入 `qa-execution-review`
- 当执行设计已 review 通过，需要落地自动化时，进入 `qa-automation`
- 当自动化资产已准备完成，需要运行测试时，进入 `qa-execution`
- 当执行结果已具备，需要收口 QA 结论时，进入 `qa-report`

## 强约束

通用规则：

- `gap-analysis` 第一步必须确认**需求类型**（产品需求 / 技术需求）。判定不了就问需求方，一次问清「谁提的、谁验收、以什么为准」，**不得猜测**，也不得两套模板各写一份
- 无论需求方给的是 PRD、工单、会议纪要还是口头描述，都必须先落库到 `product/prds/{product|technical}/<feature>.md`，再做差异分析；需求来源不可解析到真实文件的 `complete` 会被拒绝
- 所有优先级 functional case 必须有执行归属
- 所有关键字段必须进入 `field_matrix`
- 所有 `must_automate` 项必须落地或 blocked
- `quick` 不得被表述为“完整验证”

`scripts/qa.sh can-close <feature>` 的完整门禁清单（与脚本 `close_gate_errors` 一一对应）：

1. `current_node` 必须为 `report` 或 `done`
2. `report` 节点状态必须为 `done`
3. 以下节点必须全部 `done`：`case-design` / `case-review-design` / `execution-design` / `case-review-execution` / `automation` / `execution` / `report`
4. `manifest_path` 必须存在、指向真实文件、能被解析为结构化对象
5. manifest 通过 `validate_manifest`（含 `functional_cases` / `api_cases` / `field_matrix` / `automation_files` / `scope` 合法性，以及 HTTPRunner teststep 覆盖、HTTPRunner body.* 断言深度、Playwright R0/R1/R2/R4 门禁）
6. `last_execution_profile` 必须为 `full` 或 `release`
7. `execution` 节点 artifact 通过 `validate_execution_report`（存在 `## 执行 Profile`、`## 测试执行结果`）
8. `report` 节点 artifact 通过 `validate_final_report`（存在 `## 测试范围`、`## 执行 Profile`、`## 覆盖摘要`、`## 测试执行结果`、`## 发布结论`）
9. **断言强度 lint**（[CLOSE-GATE-09]）：跑 `scripts/lint-spec-assertions.ts` 对照 baseline。规则定义见 [`references/core/assertion-strength.md`](references/core/assertion-strength.md) §4 — 仅 3 条最小红线（F1 vacuous constant / F2 空 catch 吞网络断言 / F12 < 2 expect）。更高层断言质量由上游 AC 4 层写法保障。模式由 `references/core/assertion-strength-config.yaml` 控制：
   - `warn-only`（默认）：永不阻塞 close-gate，仅 surface 违规清单
   - `strict`：相对 baseline 出现任何**新增**错误 → 拒绝 close-gate
   - `off`：完全跳过（紧急临时）
10. **HTTPRunner rt 断言 lint**（[CLOSE-GATE-10]）：跑 `scripts/lint-httprunner-rt.py`。规则定义见 [`references/core/performance-monitoring.md`](references/core/performance-monitoring.md) §2/§5 — `tests/integration/**/*.yaml` 每个 step 必须含 `${rt($response)}` 断言或 `# rt-exempt: <reason>` 标记。**始终 strict 模式**，没有 warn-only 选项——性能监控不是 opt-in。
11. **Lighthouse 性能监控覆盖**（[CLOSE-GATE-11]）：规则定义见 [`references/core/performance-monitoring.md`](references/core/performance-monitoring.md) §3.3/§4：
    - 若 `tests/performance/lighthouse/pages.<feature>.ts` 存在 → 当前 feature 的 execution 报告必须含 `## §Lighthouse` section（grep 信号）
    - 若该文件不存在 → 报告必须含 `LH_OPT_OUT: <理由>` 标记，否则要求 feature 拥有人在 `pages.<feature>.ts` 登记至少 1 个用户可见页面
12. **可视化 HTML 报告**（[CLOSE-GATE-12]）：契约见 [`sub-skills/qa-execution/references/html-report.md`](sub-skills/qa-execution/references/html-report.md)。execution 的 result.md 必须回链生成器产出的 `<feature>-full-qa-report-<date>.html`（门禁校验的就是回链的那份，不是目录里任意一份），报告内嵌的 `qa-source-sha256` 指纹必须与当前 result.md 重算一致（同名旧 HTML 复用 / 生成后改 result.md 都会被拦），且：
    - 报告内无生成器渲染的橙色"条数对账不一致"警告（失败 / Skip 明细 / rt 清单 ↔ 执行数多处对账，含整节缺失与 rt 内部矛盾防呆）
    - 报告内无"无截图"占位（每条端到端失败都按 Case ID 匹配到截图）
    - result.md 含已发布报告的 URL 且 **URL 文件名与回链报告同名**（旧轮链接视为 stale 拦截），或显式 `UPLOAD_BLOCKED: <原因>` 留痕。发布要求由 `qa.env` 控制：`QA_REPORT_UPLOAD=required|optional|off`（默认 optional）、`QA_REPORT_URL_RE=<正则>`（默认 `https?://\S+\.html`）

13. **release 人工发布检查**（[CLOSE-GATE-13]）：仅当 `last_execution_profile` 为 `release` 时生效。
    报告必须含 `## 人工发布检查` 段，至少 3 项，每项给出可识别的结论（通过 / 不通过 / 已确认 / 不适用）
    与证据（执行人+时间 / 单号 / 截图）。选了 `release` 却什么都不多查，等于把 release 当 full 用。

14. **压测结果**（[CLOSE-GATE-14]）：仅当 manifest 含 `performance` 段时生效。契约见
    [`docs/PERFORMANCE.md`](../../../docs/PERFORMANCE.md)。
    每个声明的场景必须有 `tests/qa/reports/<feature>/perf/<scenario>.json`，指标齐（p50/p95/p99、错误率、rps）、
    `type` 与声明一致、`p95` / `error_rate` / `rps` 不超阈值、`verdict=pass`、`duration_s ≥ 5`；
    最终报告须含 `## 性能结果` 段。`status=opt_out` 时只要求理由非空。
    没声明就完全不触发 —— 压测要真环境与时间窗，不能默认开。

任一检查未通过时，`can-close` 会以 `FAIL` 退出，并逐条列出未满足项；应依据列出项回到对应节点补齐，而不是绕过。

## 禁止事项

执行本 skill 时，不要做以下事情：

- 不要跳过 `QA Gate`
- 不要直接从 functional 设计跳到自动化执行
- 不要在开发前阶段提前设计接口测试和自动化映射
- 不要在 `qa-automation` 阶段重新决定自动化归属
- 不要让接口测试用例停留在文档层
- 不要在仅执行 `quick` 的情况下把任务表述为“已完成”
