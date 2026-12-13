# tests/qa/functional/

每个 feature 一个目录，目录里按阶段编号放产物。**没有二级 domain/module 嵌套**，一眼能看到这条需求走到哪一步。

```
tests/qa/functional/<feature>/
  00-requirement-clauses.md   需求条款（AC/US/FLOW/REQ/SPEC 编号）
  00-behavior-model.yaml      行为模型（推 obligations）
  00-baseline-probes.yaml     行为基线探针（可选）
  01-gap-analysis.md          差异分析（产品需求 / 技术需求两套模板）
  02-functional-cases.md      功能用例（10 列表格）
  03-case-review-design.md    设计评审（必须换人）
  04-execution-manifest.json  执行契约（field_matrix / automation_files / profile）
  05-execution-design.md      执行设计（断言口径 / 数据与隔离 / 退出标准）
  06-case-review-execution.md 执行评审（必须换人）
```

## 规则

- **编号即阶段**：文件名前缀对应状态机节点，不要另起名字
- **路径必须显式传**：`./scripts/qa.sh complete <feature> <node> --artifact <path>`，脚本不猜文件名
- **功能用例表固定 10 列**，列序见 `references/design/functional-cases.md`
- **只写 `seedKey`，不写实例值**：具体笔记 id / 标题 / 计数由 `tests/qa/test-data/seeds/catalog.json` + `tests/e2e/seeds/loader.ts` 解析
- **评审文档按 `assets/case-review-template.md` 写**，改完先跑 `check-review` 再 `complete`

## 相关命令

```bash
./scripts/qa.sh status <feature>
./scripts/qa.sh route <feature>
./scripts/qa.sh check-review <feature> case-review-design --artifact tests/qa/functional/<feature>/03-case-review-design.md --reviewer <id>
./scripts/qa.sh lint-manifest tests/qa/functional/<feature>/04-execution-manifest.json
```
