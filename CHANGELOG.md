# Changelog

版本号只表示「契约变了没有」：`0.x` 阶段门禁与目录契约仍可能调整，接入方以 `docs/` 为准。

## Unreleased

### 执行器解耦（qa.runners.yaml）

- 新增 `qa.runners.yaml`：声明项目使用的自动化框架（name / layer / artifact_globs / run_cmd / rerun_cmd /
  checks / doctor / python_modules），门禁不再写死 Playwright / HTTPRunner / pytest；文件缺省时沿用内置默认三者
- `scripts/runners.py`：共享注册表，`qa.sh`、`qa-gates.py`、`qa-doctor.py`、`gen-execution-report.py`、
  `lint-case-design.ts` 均按声明工作；`qa.sh rerun-failed` 的重跑命令来自声明的 `rerun_cmd`
- 执行归属校验：manifest 的 `execution_type` 必须是已声明的 runner（或 Manual），否则报错并列出可选项；
  前端/后端范围检查改为按 runner 的 `layer` 与 `artifact_globs` 判断
- Playwright / HTTPRunner 专属校验（网络断言 R0–R4、断言强度 lint、spec 保真 lint、HR step 覆盖/深度、rt lint）
  只在声明了对应 `checks` 时触发
- `qa-doctor.py` 按声明的 runner 检查：Playwright 浏览器、`hrp`、pytest、`python_modules`、`run_cmd` 命令
- 新增 `docs/RUNNERS.md`，含 Selenium + 自研 requests 框架的完整声明示例
- 新增 `scripts/export-cases.py`：把功能用例导出为平台无关 CSV，并可用 `QA_CASE_SYNC_CMD` 调用自有命令推送到用例平台（如 TCAP）
- 自检套件加 5 条断言（R1–R5，共 74 条）：自定义 runner 声明可通过、未声明归属被拦、默认声明下不匹配被拦、
  重跑命令来自声明、doctor 不再要求未声明的框架

### 节点更名

- 节点 `behavior-model` 更名为 `test-points`，产物 `00-behavior-model.yaml` 更名为 `00-test-points.yaml`
- 同步更名：`docs/TEST-POINTS.md`、`tests/qa/_TEST-POINTS-GUIDE.md`、`assets/test-points-template.yaml`、
  `assets/test-points-example.yaml`、`references/core/test-points-exemptions.json`
- 已有工作流状态文件里的旧节点名需一并迁移（示例 `tests/qa/workflows/*.json` 已更新）

### 压测（性能第三层）

- 新增 `[CLOSE-GATE-14]`：manifest 声明 `performance` 时必须给结果——每场景一份 JSON，p95/错误率/rps
  不超阈值，`verdict=pass`，最终报告含 `## 性能结果` 段；`opt_out` 必须写理由
- `scripts/perf-run.sh <feature> [smoke|load|stress|soak]`：跑 k6 并把结果写到门禁认的路径，地址复用 `qa.env`
- k6 模板与结果契约：`assets/k6-load.example.js`、`assets/perf-result.example.json`、`assets/perf-scenarios.example.json`
- 示例：`tests/performance/load/rednote-lite.js`（四场景共用，只打只读接口）
- 文档 `docs/PERFORMANCE.md`：三层分工、场景选择、阈值怎么定、CI 频率、常见坑

### 环境自检

- 新增 `scripts/qa.sh doctor`：按阶段判定依赖（design 只要 python + PyYAML；automation 加 Node/tsx；
  execution 加 Playwright 或接口 runner），缺项直接给可粘贴命令
- `--install` 按最新版本补齐（自动建 `.venv`、`pip install -U`、`npm install`、
  `npx playwright install chromium`；Node/python 这类系统级依赖只给命令不代装）
- `enter` / `complete` 在 `automation`、`execution` 边界自动查一次，缺项当场提示；
  默认只警告（允许「本地写产物、CI 跑执行、报告回填」），`QA_STRICT_ENV=1` 时硬阻断
- `qa.sh` 自动选择解释器（`QA_PYTHON` > `.venv` > 系统 `python3`），建了 venv 不必 `source`
- 新增 `docs/DEPENDENCIES.md`；自检套件加一条 doctor 断言（61 条）

## v0.1.0 — 2026-12-13

首个可接入版本。

### 流程

- 10 节点状态机：`gap-analysis → test-points → case-design → case-review-design → development → execution-design → case-review-execution → automation → execution → report → done`
- 节点内前置条件、完成条件、自动推进与人工 `enter` 并存；`development` 只作占位，不产生 QA 产物
- 首次接入时任一初始节点（`gap-analysis` / `test-points` / `case-design`）都可以先做

### 产物契约

- 目录固定为 `tests/qa/functional/<feature>/`，报告 `tests/qa/reports/<feature>/`，状态 `tests/qa/workflows/<feature>.json`
- 需求起点 `product/prds/<product|technical>/<feature>.md`，gap-analysis 先判需求类型再取材
- 用例表 10 列固定，`02-functional-cases.md` 同时是覆盖与自动化映射的 SoT
- `04-execution-manifest.json` 作为执行设计的机器契约，字段规格见 `docs/MANIFEST.md`

### 门禁

- `can-close` 13 条，release profile 额外要求报告含 `## 人工发布检查`（≥3 项，含结论与证据）
- 两次评审强制换人、检查项必须带证据指针、零发现必须写明查证过程
- 字段矩阵校验：断言指向的字段必须在字段规格里真实存在
- 行为差分：开发前快照 vs 执行后快照，非预期差异必须为零或显式登记
- 文档校验：禁用词、引用路径、站内链接

### 工具

- `qa.sh`：`init | enter | complete | status | route | profile | can-close | lint-manifest | check-review | lint-docs | rerun-failed`
- `derive-obligations.py`（测试点推义务）、`baseline.py`（快照采集与差分）、`qa-gates.py`（批量审计）、`negative-control.py`（负控台账）、`gen-cases-report.py`（用例报告一致性）、`qa-html-report.py`（可视化报告）
- 端到端自检 `scripts/qa-flow-selftest.py`：60 条断言，含反例注入
- GitHub Actions：push / PR 跑文档校验、自检、示例产物一致性

### 示例

- `demo-checkout`：静态示例，预期停在 `case-review-execution`，用于看产物格式与门禁报错
- `examples/rednote-lite`：可运行的完整示例（Express API + React 前端），23 条用例走完 10 个节点
