---
name: qa-design-review
description: Use when functional test case design needs review before entering development. Reviews qa-case-design output against the same case-design-stage inputs (PRD / design / catalog / existing baseline) — never reads implementation code (apps/frontend, apps/backend, spec, yaml).
---

# 功能测试用例设计评审

这个 skill 负责开发前 QA 设计产物评审。核心工作模式是：**审查 -> 发现问题 -> 整理修改指令 -> 传回 qa-case-design 修正 -> 重新 review -> 直到通过为止。**

review skill 本身不改文档。识别问题、整理指令、验证修改结果，是它的全部职责。

## Reviewer 输入合约（与 qa-case-design 一致）

`qa-design-review` 与 `qa-case-design` 共用同一组输入约束（详见 [`../../references/design/functional-cases.md` §4.5](../../references/design/functional-cases.md)）：

**合法输入**（reviewer 可读）：

1. `qa-case-design` 产出的 functional 用例文档（review 主体）
2. PRD 文档（用于核对 case 是否符合 PRD AC）
3. 设计稿 / 设计文档（用于核对断言是否符合 design）
4. 历史知识库（catalog-management.md / ADR / risk register）
5. catalog seed 数据（`tests/qa/test-data/seeds/catalog.json`）
6. 现有 functional 用例基线（用于核对 Keep / Update / Add 分类）

**禁止输入**（reviewer 不可读，与 qa-case-design 同口径）：

- ❌ `apps/frontend/` / `apps/backend/` / `apps/contracts/` 源代码
- ❌ Playwright spec / HTTPRunner yaml 实际内容
- ❌ spec 跑出来的 RED / GREEN 实际状态
- ❌ Agent 探索代码库返回的"BE 未实现 X" / "FE 未渲染 Y" 等结论

**如果 reviewer 在 review 报告中引用了代码事实**（如"代码确认 X 已实现"、"Agent 探索 apps/X 发现 Y"、"spec 实际 skip"），review 结论必须**自行 `Revise`**——重新基于上述合法输入评估。

## 何时使用

当 `qa-case-design` 产出的功能测试用例、风险和不覆盖项已完成初稿，需要在进入开发阶段前做质量评审时使用。

本 skill 不直接修改文档，不直接生成新的测试产物，也不执行自动化。

## 前置条件

- `qa-case-design` 已完成初稿
- `qa-skill` 总控已明确进入 Design Review gate
- 已运行：`scripts/qa.sh enter <feature> case-review-design`

## 检查清单

### 1. 格式合规性

- 功能测试用例表是否使用 10 列标准格式（见 `references/design/functional-cases.md` § 11）
- 用例 ID 是否唯一且符合 `TC-{模块缩写}-{序号}` 格式
- 场景类型是否只使用 4 个合法值
- 建议执行归属是否只使用 4 个合法值

### 2. 覆盖完整性

- 功能测试用例完整
- 风险和不覆盖项完整
- 正向/逆向/边界/业务错误四类场景都覆盖
- 每条验收标准都被拆成用例
- **控件清单驱动**（[`functional-cases.md`](../../references/design/functional-cases.md) §8.0.1）：§8.x 展开是否覆盖了 scope 内每个页面/表单/弹窗的**完整控件清单**，而不仅是主流程触达的控件——重点核**未进入主流程的表单子区块**（独立配置区 / 折叠面板 / 二级开关后才出现的子表单 / 条件渲染子选项）有没有被整段漏掉

### 2A. §8.x 控件类强制 checklist（硬门禁）

当被 review 的 functional 文档涉及 §8.x 控件类（输入 / 列表 / Tabs / 按钮 / 选择器 / 高风险 / 导出 / 筛选 / 搜索 / 接口字段驱动展示），必须按 [`references/design/functional-cases.md` §8.0 总则 + §8.1–§8.10](../../references/design/functional-cases.md) 逐条检查：

| 类别 | 强制检查 | 常见缺口示例 |
|---|---|---|
| §8.1 输入 | 每条覆盖项 ≥ 1 case，"支持/不支持字符集" 拆类（中文/unicode/emoji/特殊字符）独立 | 只测一个特殊字符就算覆盖 |
| §8.2 列表 / 表格 | 每条覆盖项 ≥ 1 case | 只测分页就算"列表行为完整" |
| §8.3 Tabs / Views | "**点击 tab 后结果集**" 必须 **N case**（N = 可点击 tab 数量）；不支持 tab 每个独立 case | **4 active tabs 只写 1 条 Unfulfilled，3 个 tab 没 case** |
| §8.4 按钮 / CTA | "hover/active/loading/success/error 后状态" 5 case 独立 | 只写"按钮可点击"概括 |
| §8.5 选择器 / 勾选 | checkbox 5 态、radio 3 态、date picker 4 态、save/apply/cancel/reset 4 action 各独立 | "勾选行为正常"一句带过 |
| §8.6 高风险 | 每个拦截条件独立 case | 只写一个拦截就算"业务拦截覆盖" |
| §8.7 导出 | 每个导出模式独立 case | 只测一个 csv 就算"全模式覆盖" |
| §8.8 筛选 | "**每组的选项**" 按选项展开，N case；多条件组合典型场景 M case | 只测一个 enum 就算"该筛选组覆盖" |
| §8.9 搜索 | 每个支持搜索的字段 N case；每类支持字符独立 | 只测 order number 就算"搜索维度覆盖" |
| §8.10 接口字段驱动展示 | 空值 / null / 缺字段 各独立（语义不同） | 三态合并成"fallback 文案显示" |

**判定**：

- 任一 §8.x 类别中有缺口（覆盖项缺 case 或枚举值未展开） → review 结论必须为 `Revise`
- 不允许用"逻辑同构"为合并 case 的理由
- 如果某条覆盖项确因技术/业务原因不适用（例 Coming soon 占位 tab 不可点击），必须验证 functional markdown 的 `## 风险与覆盖缺口` 段已显式声明；未声明 → `Revise`

**衍生原则**：[`../../references/catalog-management.md` §0](../../references/catalog-management.md) "测试断言以用例设计为真值"——每个枚举值都是用例设计真值的一部分；省略 = 用实现的"逻辑同构"假设替代设计。

> **§8.8 值选择补充**（交叉引用 [`../../references/core/automation-common-standards.md` §3.2.4a](../../references/core/automation-common-standards.md)）：每个枚举值 1 条覆盖 case 照常写；但当某 case 用 **majority 值**（live 占比 >20%，如 `paid`）做"只返回该状态"断言时，Layer 2 行为级断言必须写成"**每条**都满足"（而非"结果首条/前 N 条满足"），否则 majority 数据下会假阳性。design-review 只负责 flag 这一点；钉行 / minority 选择的落地属 execution/automation。

### 2B. Case 设计与实现的边界检查（双向隔离硬门禁）

Case 设计与实现层**双向脱钩**——review 时分两层检查：

- **输入端**（§2B.1）：reviewer 自己也不能用代码事实做判断；用例作者是否引用了代码事实需查
- **输出端**（§2B.2）：grep case 行黑名单

完整规则：[`../../references/design/functional-cases.md` §4.4 + §4.5](../../references/design/functional-cases.md)。

#### 2B.1 输入来源审查（检查作者是否引用代码事实）

reviewer 自身的输入边界已在文档顶部 `## Reviewer 输入合约` 定义；本节聚焦**审查 case 作者是否引用了代码事实**作为分类 / 断言依据。

**审查项**：

- 作者是否在 review 报告或 case 文档里引用 `代码确认 X 已实现` / `Agent 探索 apps/X` / `spec 实际 skip` / `BE schema 没有 X 字段` 等表述
- 作者是否把"代码事实"作为 Keep / Update / Add 分类的依据
- 作者是否用代码层 gap 反向影响 case 断言（如"BE 没暴露 X → case 改为 Coming soon"）

**判定**：上述任一命中 → `Revise`，要求重新仅基于 PRD / 设计 / catalog / 历史用例做分类与断言。

#### 2B.2 输出端 grep 黑名单（case 行内容污染检查）

**核心原则**：Case 是测试的依据，不是实现状态的留言板。case 行内容只允许包含 PRD 真值 / catalog 数据状态 / 测试技术规范 / 设计输入状态——**禁止**任何实现层信息污染。

**全文扫描黑名单（functional 文档任何位置命中即 `Revise`）**：

| 黑名单词 / 模式 | 性质 |
|---|---|
| `bug_sentinel` | 执行层结果预测 |
| `今日 RED` / `今日 GREEN` / `预期失败` / `预期通过` | 同上 |
| `BE 未实现` / `BE 静默丢弃` / `BE 待补齐` / `BE 缺字段` / `BE 没补` | BE 实现层判断 |
| `backend_not_implemented` | 同上 |
| `FE 未渲染` / `FE 未实现` / `FE_NI` | FE 实现层判断 |
| `frontend_not_implemented` | 同上 |
| `pending-qa-skip` | 执行层 skip 标注 |
| `Coming soon → bug_sentinel` / `Coming soon → BE 缺` 等复合 | 实现层污染 |
| `负责人 决策` / `PR #N 删除` / `repo#N 静默丢弃` | 决策过程性元信息 |
| `测试时如果 BE 没补齐` / `当 FE 落地后` / `BE 补齐字段后用例自然 GREEN` | 时间相关条件 / 执行结果预测 |

**例外（合法保留）**：

| 词 | 来源 | 合法性 |
|---|---|---|
| `Coming soon` 不带"→ bug_sentinel"等复合 | PRD 文档明示该字段"本期 Coming soon" | ✅ PRD 真值 |
| `data_insufficient` | catalog 数据层判断 | ✅ 与实现无关 |
| `design 缺失` | 设计输入状态 | ✅ 用于断言细化提示 |

**判别 `Coming soon` 是否合法**：去 PRD 原文搜该字段的"本期状态"列——

- PRD 写了 `Coming soon` → case 引用合法
- PRD 没写 → case 不能出现 `Coming soon`（说明是"reviewer 自己加的实现层判断"）

**扫描范围（functional 文档全文）**：

按 `functional-cases.md §4.4` 修订：functional 文档**全文**（含 case 表格行 + `## 风险与覆盖缺口` / `## 不覆盖项` / `## 维护建议` / `## 待用户 review 的确认点` / 顶部 banner 等所有段落）都不允许出现 execution-state 标签。execution-state 必须留给 step-01 manifest / step-04 result / step-06 report 等 case-design 阶段之外的产物。

因此 §2B.2 grep **扫整个 functional markdown 文件**（不再限定 case 表格行）。

**grep 命令**：

```bash
grep -nE "bug_sentinel|今日 RED|今日 GREEN|预期失败|预期通过|BE 未实现|BE 静默丢弃|BE 待补齐|BE 缺字段|BE 没补|FE 未渲染|FE 未实现|FE_NI|frontend_not_implemented|backend_not_implemented|pending-qa-skip|Coming soon → bug_sentinel|Coming soon → BE 缺|负责人 决策|PR #[0-9]+ 删除|repo#[0-9]+ 静默丢弃|测试时如果 BE 没补齐|当 FE 落地后|BE 补齐字段后用例自然 GREEN" path/to/<feature>.md
```

**判定**：

- 整个 functional 文档任一行命中黑名单 → `Revise`
- execution-state 标签必须迁移到 step-01 manifest（`qa-execution-design` SKILL）/ step-04 result / step-06 report，不在 functional 文档任何位置
- 风险段如要描述实现层 gap → 改写为 design 阶段视角（如 "PRD 明示该字段本期 Coming soon" / "catalog seed 不足 = data_insufficient" / "PRD §A vs §B 内部歧义待 PM 澄清"），**不引用** `bug_sentinel` / `backend_not_implemented` 等执行层标签

**衍生原则**：与 §2A 控件类硬门禁互为补充——

- §2A：每个 PRD 枚举值都必须有 case（不允许逻辑同构合并）
- §2B：每条 case 内容必须纯净（不允许实现层污染）

两者合在一起 = **case 设计是 PRD 真值 + catalog 数据的纯粹工件**。

#### 2B.3 wire-level 契约泄漏 grep（仅扫 case 行）

与 §2B.2（execution-state 污染，扫**全文**）并列，但**扫描范围不同**：case 行（`^| TC-`）禁止出现 wire-level 契约标识——operation 名 / GraphQL 字段路径 / `variables.*` / `data.*` / 虚构 URL filter 参数。这些归 `qa-execution-design` 的 field_matrix；写进 case 行会让 case 随 contract 改名而失效（颗粒度分离原则，见 §5 + `assertion-strength.md §1`）。

**扫描范围**：**仅 case 表格行**（`^| TC-`）。`## 风险与覆盖缺口` / `## 维护建议` / `## Review 备注` 等 prose 可合法解释字段映射（如"时间戳映射为 `filter.sortByLikes`"），不在此 grep 范围。

```bash
grep -nE "^\| TC-" path/to/<feature>.md | \
  grep -oE "GetOrdersList|GetOrderFacets|searchOrders|deleteOrders|exportOrdersCsv|saveOrderSyncRule|variables\.[a-zA-Z]|data\.orders|filter\.[a-z][a-zA-Z]+"
```

**判定**：case 行任一命中 → `Revise`，要求降级为行为级（如 `filter.storeSlugs` → "所选 Store 筛选条件"；`?filter.financialStatus=paid` → 真实 URL 参数或行为级表述）。

### 3. 基线处理

- 已检查相关历史 `tests/qa/functional/` 文件
- 说明既有覆盖是否需要 Keep / Update / Add
- 无未经说明的平行文档

### 4. 建议执行归属

- 每条用例都有建议执行归属
- 归属合理（页面类 → Playwright，数据类 → HTTPRunner）
- Manual 归属有合理解释

### 5. 断言质量（AC 4 层写法检查）

详见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1。

- 预期结果无模糊措辞（"正常显示"、"符合 PRD"）
- 步骤完整可执行
- **每条 AC 必须按 4 层写完整**：
  - **Layer 1 接口契约（行为级）**：触发哪类查询/变更 + 带什么条件 + 调用次数 + 成功与否（**不写** operation 名 / 字段路径 / 分页值；仅展示型写"无（仅展示）"）
  - **Layer 2 接口响应（行为级）**：查询成功无业务错误 + 结果是否满足业务条件（如"每条都满足 Payment=Paid"）（**不写** status code / body 字段路径）
  - **Layer 3 DOM 终态**：可定位元素的出现/消失/文本/状态徽标
  - **Layer 4 持久化校验**（仅 W 类必填）：刷新 / 重新进入后状态保持
- **末尾必须列 ≥ 2 条"失败前提"**：列出哪种实现错误会让本 AC 哪一层不通过
- 反推自检：写完 AC 自问"如果实现被改成 noop / 假成功，本 AC 还能验收通过吗" — 能通过 → REVISE

任一层缺失或失败前提 < 2 条 → REVISE。

### 6. Seed 标记

- 引用具体数据的用例是否**只写 seedKey**（如 `seed \`sample-active\``）、**不写死实例值**（笔记 id / 标题 / 邮箱 / displayXxx 等）；旧的 `<!-- seed:key -->` 注释标记已废弃，出现即提示迁移到 seedKey-only
- seedKey 是否对应 `tests/e2e/seeds/requirements.ts` + catalog 中的声明
- **机械校验（C8，必跑）**：`npx tsx scripts/lint-case-design.ts --files <md>` 的 **C8** 规则扫 case 行里是否出现 catalog 已知实例值（noteId / title / email / likeCount 等）。lint 只抓 wire-level（C5）+ 格式，**写死实例值必须靠 C8 兜**——C8 任一命中 → `Revise`，改为 seedKey 引用（如"输入 `n001`"→"打开 seed \`sample-active\` 的笔记"）
- 断言"无匹配 / 空态 / 结果为空"的 case：只描述 **PRD 的无结果场景 + 正常操作步骤**（如"叠加筛选条件收窄到无匹配"）。**禁止**写入 ① 具体数据事实结论（如"按 catalog 某组合为空"——既可能推错、又属代码/数据反推）或 ② 代码技巧（far-future date / 不存在的 keyword 等工程 hack）。"用哪个确定性输入产生空结果"由 `qa-execution-design` 选 test-data 负责，不进 case。命中 ① 或 ② → `Revise`

### 7. 阶段越界

- 无接口测试用例
- 无自动化映射
- 无 Playwright / HTTPRunner 执行清单

## 通过标准（双层验证）

`qa-design-review` 通过条件分为**两层**——必须两层都全绿才能 Pass。任一层 fail → `Revise`。

> **关键修复**：以往 review 只跑自动化层（grep / awk）就放行，导致 §2 主流程缺失、PRD 隐藏 bullet 未追溯等问题——这次起强制人工对照层共同把关。

### 第一层：自动化门禁（grep / awk 可机械验证）

- **格式合规**：10 列标准表格、列名列序正确（[`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §11）
- **ID 唯一**：`TC-{模块缩写}-{NNN}` 三位补零，全文档不重复
- **场景类型合法**：仅 `正向流程` / `逆向流程` / `边界场景` / `业务错误` 四值
- **建议执行归属合法**：仅 `Playwright` / `HTTPRunner` / `Playwright + HTTPRunner` / `Manual` 四值
- **Layer 3 / Layer 4 完整**：每条 case 含 Layer 3 标签（DOM 终态）；W 类 case 额外含 Layer 4 标签（持久化）
- **Layer 1 / Layer 2 行为级合法**：每条 case 含 Layer 1 / Layer 2 标签，内容为**行为级**描述（触发什么查询 + 带什么条件 + 成功与否 + 结果满足什么；R-only 类写 `无（仅展示）`）。**禁止两种极端**：① 段完全缺失；② 含 wire-level（operation 名 / `variables.*` / `data.*` / 字段路径 / `filter.<field>`）——后者归 execution-design field_matrix
- **失败前提 ≥ 2（DOM 层）**：每条 case 含"失败前提"段，且断言均落在 Layer 3 / Layer 4（不要求 case-design 阶段写"中间接口步骤错误"——那是 execution-design 阶段的任务）
- **§2A 控件类强制 checklist 通过**：涉及 §8.x 时每条覆盖项均有 case，枚举值已按数量展开，无"逻辑同构"合并
- **§2B Case 内容纯净度通过**：grep 黑名单 0 命中（`bug_sentinel` / `BE 未实现` / `FE_NI` / `负责人 决策` / `当 BE 落地后` 等实现层污染词）
- **§2B.3 wire-level 泄漏通过**：case 行（`^| TC-`）grep operation 名 / `filter.<field>` / `variables.*` / `data.*` 0 命中
- **C8 写死实例值通过**：`lint-case-design.ts` C8 规则 0 命中（case 行无 catalog 已知实例值——noteId / title / email / likeCount；§6 的机械化）

任一项 fail → `Revise`。

### 第二层：人工对照（必须手动验证，grep 验不出）

- **元文档存在**：`tests/qa/functional/<domain>/00-main-flows.md` 与 `00-prd-coverage.md` 均存在且非空
- **00-main-flows.md 完备**：覆盖 PRD 每个 user-visible 子功能，每条流程都填了对应的 E2E case ID
- **00-prd-coverage.md 无 gap**：所有 PRD bullet 状态为 `covered` / `partial`（partial 有补 case 计划）/ `out-of-scope`（且有显式说明）；不允许出现 `gap` 状态的未登记条目
- **字段表 / 配置 schema 逐行追溯**（[`../../references/process/case-design-workflow.md`](../../references/process/case-design-workflow.md) Step 4）：PRD 里的字段表 / 属性清单 / 配置 schema 是否**逐行（逐字段）**在 00-prd-coverage.md 出现，而非聚合成一行 `字段清单 → covered`；发现整张字段表被一行掩盖 → `Revise`
- **`partial` 不得当挡箭牌**：若某 `partial` 覆盖的是**当前可测、无 blocker**的子功能（功能已可断言，只是被降级），必须给出**补案 case ID** 或**非优先级的降级理由**（如 design 未定稿 / catalog data_insufficient / 依赖未实现）；仅写"归 P2 / P3"= 无效 partial → `Revise`（priority 只决定执行顺序，不决定要不要有 case）
- **Step 1 → Step 2 一一对应**：00-main-flows.md 每条主流程都能在 functional 文件 `### 1. 端到端主流程` section 找到对应 E2E case，标题以"端到端主流程："开头
- **4 个 H3 section 完整**：每份 `01-<module>.md` 含 `### 1. 端到端主流程` / `### 2. 结构性存在` / `### 3. PRD delta 业务规则` / `### 4. §8.x 控件类完备性补丁`（即使某 section 当前为空也要保留 H3 header + 一句话说明原因）
- **E2E case 在 case-design 阶段的强化要求满足**：Section 1 的 case 满足 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1 E2E 强化在 case-design 阶段的部分（Layer 3 DOM 序列含起点态 + 中间关键 DOM 转换点 + 终点态、Layer 4 必填、失败前提 ≥ 3 条覆盖中间 DOM 步骤）。**Layer 1 / Layer 2 整链路 operations 是 `qa-execution-design` 阶段的强化要求，不在 `qa-design-review` 范围内**
- **§2 覆盖完整性**：主流程 / 关键分支 / 重要边界 / 业务错误四类场景都覆盖（见 [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §5）
- **每条验收标准被拆成用例**：PRD 的每个 AC bullet 在 00-prd-coverage.md 中有对应 case ID

任一项 fail → `Revise`，**即使第一层自动化门禁全绿也不允许放行**。

## 输出结构

1. Review 范围
2. 结论：`Pass` / `Revise` / `Blocked`
3. 主要问题
4. 修改指令
5. 是否允许进入开发阶段

## 三条硬约束（脚本会逐条校验）

这三条不是风格建议：`complete` 与 `check-review` 都会拒。原因很直接 —— 同一作者自审的
结论必然与自己的产出一致，而自由文本里的「通过」不构成证据。

| 约束 | 具体要求 | 会看到的报错 |
| --- | --- | --- |
| 换人 | 文档写 `- 评审人: <id>`，`--reviewer` 必须与之一致，且不能等于 `case-design` 作者 | `评审人 X 与 case-design 的作者 X 相同：必须换人` |
| 证据指针 | `## 检查项` 表每一行都要带 `文件:行`、`TC-xxx`/`OBL-xxx`，或 `cmd: <可复跑命令>` | `第 N 项「X」没有可核实的证据指针` |
| 零发现说明 | `## 评审发现` 声明零发现时，必须给出至少 3 处查证证据 | `声明零发现，但只给到 N 处证据（要求 ≥3）` |

补充规则：

- `## 评审发现` 里写发现时，每条要带级别（`P0`/`P1`/`P2`/`Blocker`）+ 证据指针。
- 检查表不足 3 行会被拒：格式、覆盖、断言三个维度至少各占一行。
- 证据里引用的 ID 必须真出现在本 feature 的产物里，引用的文件必须真实存在 —— 写「已确认」不算证据。

写完先自检，1 秒出结果，不必反复跑整节点：

```bash
./scripts/qa.sh check-review <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md \
  --reviewer <评审人 id> --decision Pass
```

模板：`assets/case-review-template.md`。

## 完成标准

- 已按检查清单完成审查
- 已输出清晰的 review 结论
- 已输出可执行的修改指令（如有问题）
- 未替 qa-case-design 直接修改文档

完成后运行：

- `scripts/qa.sh complete <feature> case-review-design --artifact <path> --reviewer <id> --decision <Pass|Revise|Blocked>`
- 评审人与作者由脚本比对；`status` 里每个节点会显示 `by=<作者> rev=<评审人>`

其中只有 `Pass` 会推进工作流；`Revise` 会退回 qa-case-design；`Blocked` 停留在当前节点。
