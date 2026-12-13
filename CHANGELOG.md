# Changelog

版本号只表示「契约变了没有」：`0.x` 阶段门禁与目录契约仍可能调整，接入方以 `docs/` 为准。

## v0.1.0 — 2026-12-13

首个可接入版本。

### 流程

- 10 节点状态机：`gap-analysis → behavior-model → case-design → case-review-design → development → execution-design → case-review-execution → automation → execution → report → done`
- 节点内前置条件、完成条件、自动推进与人工 `enter` 并存；`development` 只作占位，不产生 QA 产物
- 首次接入时任一初始节点（`gap-analysis` / `behavior-model` / `case-design`）都可以先做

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
- `derive-obligations.py`（行为模型推义务）、`baseline.py`（快照采集与差分）、`qa-gates.py`（批量审计）、`negative-control.py`（负控台账）、`gen-cases-report.py`（用例报告一致性）、`qa-html-report.py`（可视化报告）
- 端到端自检 `scripts/qa-flow-selftest.py`：60 条断言，含反例注入
- GitHub Actions：push / PR 跑文档校验、自检、示例产物一致性

### 示例

- `demo-checkout`：静态示例，预期停在 `case-review-execution`，用于看产物格式与门禁报错
- `examples/rednote-lite`：可运行的完整示例（Express API + React 前端），23 条用例走完 10 个节点
