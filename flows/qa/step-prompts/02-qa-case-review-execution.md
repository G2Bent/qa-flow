# Step Prompt — qa-case-review-execution

目标：对 execution design 做 `Execution review`，判断其是否允许进入 `qa-automation`。

## 权威规则（本 prompt 不复述，冲突以下列为准）

- `.agents/skills/qa-skill/SKILL.md`
  - §QA Gate、§脚本入口、Review 决策集（Pass / Revise / Blocked）。
- `.agents/skills/qa-skill/sub-skills/qa-execution-review/SKILL.md`
  - review 检查项、结论书写规范（含 `## 结论` 段落与 token 唯一性）。

## 必读前置

1. `01-qa-execution-design/result.md`
2. execution design 文档
3. manifest、field matrix、automation mapping

## 本步流程约束

1. 使用 `qa-execution-review` sub-skill。
2. 进入 QA 动作前输出 `QA Gate`。
3. 运行：`scripts/qa.sh enter <feature_slug> case-review-execution`
4. 结论语义：
   - `Pass` 仅表示允许进入下一 QA 节点，**不**等同功能已完成或可发布。
   - `Revise` 必须给出修改指令，并明确退回 `qa-execution-design`。
   - `Blocked` 必须说明 blocker 与影响面。
5. review artifact 里的 `## 结论` 段落应只出现一个合法 token（`Pass` / `Revise` / `Blocked`），否则 qa.sh 将要求显式 `--decision`。
6. 完成后运行：`scripts/qa.sh complete <feature_slug> case-review-execution --artifact <path> --decision <Pass|Revise|Blocked>`
7. 把 review 结论、主要问题和 blocker 写入当前 step 的 `result.md`。
