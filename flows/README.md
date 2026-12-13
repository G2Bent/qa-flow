# flows/ —— 编排层

这里只有一件事：**每个节点的执行说明（step prompt）**。

`step-prompts/` 覆盖开发后那一段节点（execution-design 之后），写的是「这个节点要做什么、
产物长什么样、完成前自检什么」。开发前的四个节点由 sub-skill 承担，对应关系见下表。

编排入口只有一个，就是仓库根目录的 `scripts/qa.sh`：

```bash
./scripts/qa.sh status <feature>            # 现在在哪
./scripts/qa.sh route <feature>             # 下一步能做哪些动作
./scripts/qa.sh enter <feature> <node>      # 进入节点（节点前置条件不满足会被拒）
./scripts/qa.sh complete <feature> <node> --artifact <path> --manifest <path>
```

不要再引入第二套流程脚手架（第二套编排 = 两种状态真相，必然对不上）。

## 节点与 step prompt 的对应

| 节点 | step prompt | 关键产物 |
| --- | --- | --- |
| gap-analysis | —— 规则见 sub-skill `qa-gap-analysis` | `product/prds/{product,technical}/<feature>.md` + 差异分析文档 |
| behavior-model | —— 规则见 `docs/BEHAVIOR-MODEL.md` | `00-behavior-model.yaml` |
| case-design | —— 规则见 `.agents/skills/qa-skill/sub-skills/qa-case-design/SKILL.md` | `02-functional-cases.md`（10 列用例表） |
| case-review-design | —— 同上（评审段） | 评审文档（`## 结论` 里要有 `Pass`） |
| development | —— 占位节点，产物是代码本身 | 无硬产物 |
| execution-design | `01-qa-execution-design.md` | `05-execution-design.md` + `04-execution-manifest.json` |
| case-review-execution | `02-qa-case-review-execution.md` | 执行评审 |
| automation | `03-qa-automation.md` | Playwright spec / HTTPRunner YAML |
| execution | `04-qa-execution-full.md`、`05-fix-until-full-green.md` | `result.md` + 基线 diff + 可视化报告 |
| report | `06-qa-report-and-close-gate.md` | 最终报告 + 12 条 close-gate 逐条结论 |

**前 4 个节点的规则不在 step prompt 里**，而是分三处：

- 判定与写法：`.agents/skills/qa-skill/sub-skills/` 下对应的 sub-skill
- 可直接抄的骨架：`assets/`（条款登记、差异分析、行为模型、用例表、manifest）
- 为什么这么设计：`docs/`（`MANIFEST.md`、`BEHAVIOR-MODEL.md`）

后段（execution-design 之后）的 step prompt 保留原来的详细版，因为那几段涉及
真实执行、报告对账和发布口，细节多且改一次就要整段重读。