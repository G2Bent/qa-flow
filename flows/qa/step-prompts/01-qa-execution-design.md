# Step Prompt — qa-execution-design

目标：为当前 feature 的现有实现产出执行设计，作为自动化与正式执行的正式输入。

## 权威规则（本 prompt 不复述，冲突以下列为准）

- `.agents/skills/qa-skill/SKILL.md`：§QA Gate、§脚本入口、§强约束（含 close-gate 清单）、§默认执行 Profile。
- `.agents/skills/qa-skill/sub-skills/qa-execution-design/SKILL.md`：执行设计文档结构、field matrix、automation mapping、manifest schema。
- `.agents/skills/qa-skill/references/catalog-management.md`：catalog 的 schema、`seed(key)` 取值、三层断言分工、drift 责任分工。

## 必读前置

1. 当前 feature 的 PRD（`product/prds/`）
2. 当前 feature 的功能用例（`02-functional-cases.md`）
3. 仓库里的实际实现
4. catalog 真值：`tests/qa/test-data/seeds/catalog.json`
5. seed discovery 的声明与快照：`tests/e2e/seeds/requirements.ts`、`tests/e2e/seeds/current.json`（存在时）
6. `tests/e2e/seeds/loader.ts`：确认 `seed(key)` / `hasSeed(key)` 的可用字段

## Catalog 与 live 的关系（loader 已内置兜底，不要跑合流脚本）

`tests/e2e/seeds/loader.ts` 的取值顺序是固定的，**设计阶段不要手工改 `current.json`**：

| catalog 有 | current.json 有 | `seed(key)` 的结果 |
|---|---|---|
| ✔ | ✔ 或 ✘ | 用 catalog（按 `envs.<env>` 深合并） |
| ✘ | ✔ | 用 `current.json` |
| ✘ | ✘ | 抛错；条件用例应先用 `hasSeed(key)` 守卫 → `test.skip()` |

因此设计阶段要做的只有三件事：

1. **确认每个用例引用的 key 在 catalog 或 requirements 里存在**。只存在于 requirements 的 key，必须在报告里登记「依赖 discovery」。
2. **记录漂移**：真实环境值与 catalog 不同 → 这是 P0，写进 `result.md`，要么修 catalog（实现是对的）要么修实现（catalog 是对的）。
3. **记录真缺口**：两边都没有的 key → 该用例标 `data_insufficient: true`；若原因是环境无法造数则标 `Blocked`。

> 不要因为「本地服务没起」就把缺口记成 `Blocked`：catalog 里有值的 key 根本不需要真实环境。

## Seed 缺口透传

在 manifest 里按规则标记，**已被 catalog 覆盖的 key 不要标 `data_insufficient`**：

- **`data_insufficient_cases`**：case 上标 `data_insufficient: true`，照常分配执行归属与自动化，不标 `Blocked`。这些不可靠结果会透传到最终报告。
- **`environment_blocked_cases`**：case 上标 `Blocked` 并写明原因。

## 本步流程约束

1. 使用 `qa-execution-design` sub-skill。
2. 进入 QA 动作前输出 `QA Gate`。
3. `./scripts/qa.sh enter <feature> execution-design`
4. 执行设计必须围绕「验证当前已有实现」展开，不得在此阶段重新定义需求或架构。
5. 产出：
   - execution design 文档（`05-execution-design.md`）
   - `04-execution-manifest.json`：field matrix（承接功能用例行为级 Layer 1/2 的 wire-level：operation 名 / 入参路径 / 响应路径 / status code / 错误体，keyed by case_id）、automation mapping、profile 计划、数据与隔离、断言口径
   - 每条用例的数据来源标记：`catalog` / `setup-api` / `mock:boundary`
6. `./scripts/qa.sh complete <feature> execution-design --artifact <doc> --manifest <manifest>`
7. 把 artifact 路径、主要结论和 blocker 写入当前 step 的 `result.md`，同时包含：
   - `catalog_sourced_cases`：由 catalog 提供值的 seed key 与对应 Case ID
   - `discovery_dependent_cases`：只靠 discovery 才能取到值的 key 与 Case ID
   - `still_unmatched`：两边都没有的 key
   - `data_insufficient_cases` / `environment_blocked_cases`
