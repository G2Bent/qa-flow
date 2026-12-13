---
name: qa-execution
description: Use when reviewed Playwright and HTTPRunner automation assets need to be executed under an explicit execution profile and turned into structured QA execution results.
---

# qa-execution

## 定位

`qa-execution` 负责执行自动化资产并收集结果。

本阶段只负责：

- 按 profile 执行
- 汇总 pass / fail / skipped / blocked
- 输出执行报告

本阶段不负责：

- 重新设计测试用例
- 重新决定自动化归属
- 用 `quick` 替代完成标准

## 执行 Profile 规则

### 默认规则

- 未显式指定 profile 时，默认使用 `full`
- `quick` 必须显式 opt-in
- `release` 必须显式指定

### profile 定义

Profile 详细定义见 `qa-skill/SKILL.md`。

## 执行输入

执行前必须具备：

- 已 review 的 execution design
- 已落地的自动化资产
- 已回填的 manifest
- 明确的 execution profile
  - 未传时按 `full`

## 执行输出

必须输出执行报告，至少包含：

- `requested_profile`
- `effective_profile`
- `executed_assets`
- `executed_cases`
- `failed_cases`
- `skipped_cases`
- `blocked_cases`
- `waivers`
- `summary`

## 硬性规则

### 1. quick 不能作为 close gate 依据

若本次执行 profile 为 `quick`：

- 可以用于开发中反馈
- 不能直接进入 close gate
- 后续仍需至少一次 `full` 或 `release`

### 2. full 默认要求覆盖所有 covered 自动化项

若 profile 为 `full`：

- 所有 `field_matrix.status=covered` 且 profile 命中的自动化项都应执行
- 若未执行，必须记录为 `skipped` 并说明原因

### 3. release 必须补 required manual checks

若 profile 为 `release`：

- 除 `full` 自动化外，还必须补充 required manual checks
- 未完成 manual checks，不得给出最终放行结论

### 4. full profile 默认包含 Lighthouse 阶段（硬约束）

权威规则见 [`../../references/core/performance-monitoring.md`](../../references/core/performance-monitoring.md) §4。`full` profile 三阶段执行顺序：

1. HTTPRunner（含 rt 断言）
2. Playwright e2e
3. **Lighthouse**：`cd tests/performance/lighthouse && LH_FEATURE=<feature_slug> npm run audit`

第 3 阶段失败不立即中止——必须把结果（含失败明细）收口进执行报告的 `## §Lighthouse 性能监控` 子节，否则 close-gate 的 [CLOSE-GATE-11] 会拒绝。`quick` profile 跳过 lighthouse；`release` 与 `full` 同。

`LH_FEATURE` 过滤后 0 个页面时：要么补 `pages.<feature_slug>.ts` 登记，要么在执行报告里写 `LH_OPT_OUT: <理由>` 标记。

### 5. full/release 必产出可视化 HTML 报告并发布（硬约束）

权威契约见 [`references/html-report.md`](references/html-report.md)（result.md 数据契约 / 生成 / 发布 / 自检），骨架用 [`templates/result-template.md`](templates/result-template.md) 填空。要点：

- 执行报告（result.md）按契约写全 → `scripts/qa-html-report.py` 确定性渲染 → 发布到可访问 URL 并回写 result.md。**禁止手搓 HTML**。
- 报告含三处条数对账（端到端失败 / 接口失败−rt / Skip），任一不齐渲染橙色警告；close-gate 的 [CLOSE-GATE-12] 会机械拦截"无 HTML / 有对账警告 / 有无截图占位 / 无上传链接且无 UPLOAD_BLOCKED"。
- 面向人的描述（关键发现 / 不通过的预期 / Skip 说明 / 判断列）一律端到端人话，原始断言文案只留在 `## 失败摘要` 给 Step 05/06。

## 完成检查清单

- 本次执行 profile 已声明
- 若未声明，已按 `full` 处理
- 所有执行结果已归档到执行报告
- `quick` 未被误表述为完成依据
- `full/release` 才能进入最终 close gate
- `full` / `release` profile 时执行报告含 `## §Lighthouse 性能监控` 子节（或 `LH_OPT_OUT: <理由>` 替代标记）
- 可视化 HTML 报告已按 [`references/html-report.md`](references/html-report.md) §6 自检：生成器产出、无对账警告、无"无截图"占位、已上传且 download_url 回写 result.md
