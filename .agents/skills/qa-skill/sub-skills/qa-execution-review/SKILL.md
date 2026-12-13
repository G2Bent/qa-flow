---
name: qa-execution-review
description: Use when execution design (api test cases, field matrix, automation mapping) needs review before entering automation phase.
---

# 执行设计评审

这个 skill 负责开发后 QA 执行设计产物评审。核心工作模式是：**审查 -> 发现问题 -> 整理修改指令 -> 传回 qa-execution-design 修正 -> 重新 review -> 直到通过为止。**

review skill 本身不改文档。识别问题、整理指令、验证修改结果，是它的全部职责。

## 何时使用

当 `qa-execution-design` 产出的接口测试用例、字段覆盖矩阵、自动化映射和执行清单已完成初稿，需要在进入 `qa-automation` 前做质量评审时使用。

本 skill 不直接修改文档，不直接生成新的测试产物，也不执行自动化。

## 前置条件

- `qa-execution-design` 已完成初稿
- `qa-skill` 总控已明确进入 Execution Review gate
- 已运行：`scripts/qa.sh enter <feature> case-review-execution`

## 检查重点

### 1. 执行归属是否完整

- 每条已 review 的功能测试用例是否都分配了最终执行归属
- 是否存在没有归属的用例
- 双层覆盖场景是否明确标记 `Playwright + HTTPRunner`

### 2. 页面型场景是否合理进入 Playwright

- 页面展示、交互、联动、导航类场景是否进入 `Playwright`
- 若未进入，是否有明确原因

### 3. 接口测试用例是否逐字段设计

- 是否不是只按接口主流程写 case
- 是否对关键字段逐项覆盖
- 是否明确字段来源、断言类型和预期规则

### 4. 字段覆盖矩阵是否完整

- 关键字段是否都有记录
- 是否存在无对应用例的关键字段
- 是否存在无文件落点、且无 blocker 说明的字段

### 4A. Layer 1/2 handoff 校验（wire-level 落 field_matrix，未回写 functional md）

execution-design 阶段的硬约束是：wire-level（operation 名 / `variables.*` / `data.*` / status code / `body.errors`）落到**独立 field_matrix**，**不回写 functional md 的 Layer 1/2**（后者保持 case-design 的行为级终态）。本 review 校验这条没被违反：

- field_matrix 是否承接了 wire-level（operation / 字段路径 / 响应值），并按 `case_id` 关联到 functional case
- functional md 的 Layer 1/2 是否**仍是行为级**——跑与 case-review-design 同一支 lint 确认 execution-design 没把 wire-level 回写进 functional md：

```bash
npx tsx scripts/lint-case-design.ts --files <本 feature 的 functional md>
```

若 functional md 出现 wire-level（C5 命中）→ execution-design 违规回写 → `Revise`（wire-level 应移回 field_matrix，functional md 恢复行为级）。规则源见 [`../../references/core/assertion-strength.md` §1](../../references/core/assertion-strength.md) + [`qa-execution-design` SKILL §6](../qa-execution-design/SKILL.md)。

### 4B. automation 层防漂移闸（spec/yaml fidelity lint）

本 review 完成时 `qa.sh complete case-review-execution` 会**自动跑** `scripts/lint-spec-fidelity.ts`（warn-only 打印；可手动 `npx tsx scripts/lint-spec-fidelity.ts --files <spec/yaml>`）。它把"跑绿 ≠ 覆盖"和"真值多份拷贝相互漂移"这两类反复踩的坑做成确定性检查：

- **S1 空心桩（error）**：test 唯一断言是 `expect(body).toBeVisible()` / "Verify page rendered"——跑绿但没断言任何 Layer 3 AC。命中即**无效覆盖**，须补真断言或显式标注（不得当作 pass 计入覆盖）。
- **S2 模糊键导航（warn）**：用 `a[href*="/note/"] ….first()` 或"第一条卡片 + `.first()`"导航。列表顺序会变，`.first()` 会点到不确定的那条 → 数据错配。改用 `a[href*="/note/${seed.id}"]` 或 `seed(key)` 的唯一 id 定位。
- **S3 / Y1 写死实例值（warn）**：spec/yaml 把 catalog 实例值（笔记 id/标题/计数…）**写死成字面量**而非引用 `seed.<field>`。这是真值的**第 3 份拷贝**，会与 catalog/live 漂移——应引用 seed / 从 field_matrix 生成。
- **S4 inline-skip（warn）**：`test.skip(true, '…')`（FE_NI / data_insufficient）合法但**永不执行**；报告口径必须**显式计入 skip + reason**，禁止只报 "N passed" 把它盖住。

**单一事实源原则**：同一份期望数据只应有一处（`catalog.json` 期望值 + 接口契约），spec/yaml 一律**引用**不**拷贝**；S3/Y1 命中即在提醒哪里又多存了一份。决策：S1 命中 → 倾向 `Revise`（补真断言）；S2/S3/Y1/S4 命中 → 记入 review 缺口清单并要求修或留痕，不静默放过。

### 5. HTTPRunner 范围是否完整

- 所有接口测试用例是否都已进入 HTTPRunner 清单
- 是否存在"文档有，YAML 计划没有"的接口用例
- blocker 是否明确

### 6. Playwright / HTTPRunner 清单是否可执行

- 是否标识关键断言
- 是否标识模块或页面
- 是否标识 `quick / full / release` profile tags
- 是否能被下游 `qa-automation` 直接消费
- 对 `Playwright` / `Playwright + HTTPRunner` case，是否已经细化到 `file + test_title`
- 是否满足"一条 functional case 对应一个独立 Playwright test"

### 7. 既有自动化资产处理是否明确

- 对归属为 `Playwright` / `HTTPRunner` / `Playwright + HTTPRunner` 的 case
- 是否明确区分：`Reuse` / `Update` / `Add` / `Blocked`
- 是否避免把"已有同名文件"误判为"当前 case 已覆盖"
- 若是 Playwright case，是否避免只映射到文件名而没有独立 `test_title`

### 8. 人工验收建议是否克制

- 是否只保留不适合自动化的部分
- 是否解释为什么保留 Manual
- 是否避免把大量主流程场景偷渡成 Manual

### 9. 断言强度兜底（仅 3 条最小 lint）

本 review 的核心已经在上游 `qa-design-review`（AC 4 层写法）+ `qa-automation`（机械翻译 AC）保证；本节只跑 3 条最小 lint 兜住低级编码错误：

```bash
npx tsx scripts/lint-spec-assertions.ts
```

只查 3 条规则（详见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §4）：

- F1 vacuous constant 断言（`expect(<literal>).toBe(<same>)` / `expect(localConst.length).toBe(N)`）
- F2 空 catch 吞 `waitForRequest` / `waitForResponse`
- F12 单个 test 内 expect < 2 条

任一新增 error vs baseline → REVISE。其它高级问题（mutation probe / affordance-only / sentinel）由上游 AC 写法自动覆盖。

## 通过标准

只有当以下条件满足时，才允许进入 `qa-automation`：

- 所有优先级功能测试用例都有最终执行归属
- 页面型场景默认已进入 Playwright 或有合理例外
- 所有 `Playwright` / `Playwright + HTTPRunner` case 都已明确到独立 `test_title`
- 接口测试用例已逐字段设计
- 字段覆盖矩阵完整
- 所有接口测试用例都已进入 HTTPRunner 清单或 blocker
- 所有自动化归属 case 都已明确 `Reuse / Update / Add / Blocked`
- 自动化映射完整
- 输出足够清晰，能直接交给下游自动化整理

## 输出结构

1. Review 范围
2. 结论：`Pass` / `Revise` / `Blocked`
3. 主要问题
4. 修改指令
5. 是否允许进入 qa-automation

## 三条硬约束（脚本会逐条校验）

与设计评审同一套规则，只是被审节点换成 `execution-design`：

| 约束 | 具体要求 | 会看到的报错 |
| --- | --- | --- |
| 换人 | 文档写 `- 评审人: <id>`，`--reviewer` 必须与之一致，且不能等于 `execution-design` 作者 | `评审人 X 与 execution-design 的作者 X 相同：必须换人` |
| 证据指针 | `## 检查项` 表每一行都要带 `文件:行`、`TC-xxx`，或 `cmd: <可复跑命令>` | `第 N 项「X」没有可核实的证据指针` |
| 零发现说明 | `## 评审发现` 声明零发现时，必须给出至少 3 处查证证据 | `声明零发现，但只给到 N 处证据（要求 ≥3）` |

有发现时每条要带级别（`P0`/`P1`/`P2`/`Blocker`）+ 证据指针。这一阶段最常见的真发现是
「字段矩阵某行 covered 但脚本里根本没有该字段」和「某条 P0 用例只有 1 个 expect」——
这两类都可直接指向 `04-execution-manifest.json` 的行或 `TC-xxx`。

自检：

```bash
./scripts/qa.sh check-review <feature> case-review-execution \
  --artifact tests/qa/functional/<feature>/06-case-review-execution.md \
  --reviewer <评审人 id> --decision Pass
```

模板：`assets/case-review-template.md`。

## 完成标准

- 已按检查重点完成审查
- 已输出清晰的 review 结论
- 已输出可执行的修改指令（如有问题）
- 未替 qa-execution-design 直接修改文档
- 未越权进入自动化整理、执行或发布结论

完成后运行：

- `scripts/qa.sh complete <feature> case-review-execution --artifact <path> --reviewer <id> --decision <Pass|Revise|Blocked>`
- 评审人与作者由脚本比对；`status` 里每个节点会显示 `by=<作者> rev=<评审人>`

其中只有 `Pass` 会推进工作流；`Revise` 会退回 qa-execution-design；`Blocked` 停留在当前节点。
