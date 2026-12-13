# 功能测试用例设计与编写标准

用于把需求、验收标准、UX 状态和已知风险整理成可 review 的功能测试用例。

> 本文件聚焦**单条 case 怎么写**（10 列格式、§8.x 控件类、AC 4 层等内容层规则）。  
> **流程层规则**（5 步硬流程、4 个 H3 section、`00-main-flows.md` / `00-prd-coverage.md` 元文档）见 [`../process/case-design-workflow.md`](../process/case-design-workflow.md)。

## 1. 目的

本文档定义一套可复用的功能测试用例编写标准，用于开发前 QA review、人工测试用例设计，以及后续执行设计阶段的基线输入。

目标是确保测试用例具备以下特点：

- 可追溯到需求
- 结构统一
- 细节足够执行
- 能完整覆盖正向、逆向、边界和业务错误场景

## 2. 适用场景

以下产出默认使用本标准：

- 功能级功能测试用例
- 基于 PRD 的 QA review 草案
- 可执行的人工测试用例
- 开发后执行设计的输入基线

## 3. 输入

- 需求或 Bug 背景
- 验收标准
- 页面或功能影响范围
- 关键用户路径
- 已知风险

如果输入不完整，先列缺口。

## 4. 硬性规则

### 4.1 先保证可追溯性

每条测试用例都必须至少追溯到以下任一来源：

- PRD 用户故事
- 验收标准
- UX 行为说明
- 业务规则
- 已知风险
- 明确写出的边界情况

### 4.2 按模块分层组织

测试用例表中的 `模块` 列必须统一使用以下格式：

```text
<1级模块> / <2级模块>
```

示例：

- `Order List / List`
- `Order List / Filter`
- `Order List / Search`
- `Order List / CSV Export`
- `Order List / Delete`
- `Order List / Order Sync`

### 4.3 只写可直接验证的断言

预期结果必须写成可直接判断对错的内容。

不要写：

- 符合 PRD
- 正确展示
- 正常显示
- 按规则处理
- 结果正确
- 功能正常

应写：

- 具体字段名
- 具体文案
- 具体按钮状态变化
- 具体列表变化
- 具体文件名
- 具体空态文案
- 哪些数据应该出现
- 哪些数据不应该出现

### 4.4 Case 内容纯净度（实现层信息隔离，硬要求）

**Case 是测试的依据，不是实现状态的留言板**。功能用例文档的 case 行内容（标题 / 前置条件 / 步骤 / 预期结果 / 优先级 / 场景类型 / 归属）只允许包含以下来源：

1. **PRD 真值**：业务规则、AC 期望行为、字段语义、显示文案、阶段限制（含 `Coming soon`，但只有 PRD 文档明示时才能入 case）
2. **catalog 数据状态**：seed 是否存在 / 是否充分（`data_insufficient` 标注合法）
3. **测试技术规范**：R4 逐条断言、seed 标记、归属（`Playwright` / `HTTPRunner` / `Playwright + HTTPRunner` / `Manual`）
4. **设计稿输入状态**：`design 缺失` 明示，用于断言细化提示

**禁止**写入 case 内容的实现层信息：

- ❌ `bug_sentinel` / `今日 RED` / `今日 GREEN` / `预期失败` —— 执行层结果，case 设计层不预判
- ❌ `BE 未实现` / `BE 静默丢弃` / `BE 待补齐` / `BE 缺字段` / `backend_not_implemented`
- ❌ `FE 未渲染` / `FE 未实现` / `FE_NI` / `frontend_not_implemented`
- ❌ `Coming soon → bug_sentinel` / `Coming soon → BE 缺字段` 等复合实现层注释
- ❌ `负责人 决策本期不实现` / `PR #137 删除 dead param` / `pending-qa-skip` 等过程性元信息
- ❌ `测试时如果 BE 没补齐` / `当 FE 落地后` / 时间相关条件
- ❌ `今日 BE 静默丢弃所以 RED` / `BE 补齐字段后用例自然 GREEN` 等执行结果预测

#### 禁止：从代码/数据反推的结论 与 工程技巧（2026-06 扩展）

§4.4 上面的黑名单针对**实现状态**污染；本组针对另一类——**case 嵌入了"看了代码/翻了实例数据才得出的结论"或"为强制某状态而设计的工程技巧"**。两者都让 case 脱离 PRD/catalog 真值，且极易推错。

- ❌ **数据分布反推结论**：如"按 catalog 某 filter 组合为空"、"paid 占比 96%"、"该 status 当前无订单"——这是对**实例数据分布**的反推（实测常翻车，如曾把 `unpaid+fulfilled` 当空集、实际租户里非空），既非 PRD 真值、也非 catalog 声明的 seed 状态
- ❌ **强制状态的工程技巧**：如 far-future 日期、不存在的 keyword、构造特殊 ID 等 hack——空态 / 边界 / 无结果场景应**描述 PRD 行为 + 正常操作步骤**；"用哪个确定性输入产生该状态"由 `qa-execution-design` 选 test-data 负责，不进 case

**头部原则**：case 只描述「**PRD 想要什么 + 用户正常怎么操作**」，绝不嵌入任何"看了代码 / 翻了实例数据才得出的结论"。允许的数据来源仅限本节开头列的 4 类（PRD 真值 / catalog 数据状态 / 测试技术规范 / 设计输入状态）。

#### 反模式与替代写法

| ❌ 错误写法（污染 case） | ✅ 正确写法 |
|---|---|
| 前置条件：`catalog 缺 pending seed = data_insufficient；Coming soon → BE 静默丢弃 → bug_sentinel` | 前置条件：`catalog 缺 pending seed = data_insufficient` |
| 预期结果：`接口返 5xx 时 RED；后端补齐后 GREEN` | 预期结果：直接写期望返回的成功结果（按 PRD 真值），失败路径单独成"业务错误"类 case |
| 备注：`负责人 2026-04-17 决策本期不实现` | （删除——决策过程不属于 case 真值；如 PRD 文档已写"本期 Coming soon"，引用 PRD 章节即可） |
| 标题：`(BE 未实现) 按 X 筛选` | 标题：`按 X 筛选只返回 X 类订单`（标题描述行为，不描述实现状态） |

#### `Coming soon` vs `bug_sentinel` 的边界

两者**外形相似但来源不同**，必须严格区分：

| 标注 | 来源 | 是否可入 case |
|---|---|---|
| `Coming soon` | **PRD 文档明示**（如 PRD §4.2.5 表中"本期状态"列写 `Coming soon`）| ✅ 可——这是 PRD 当下真值，case 可以按"占位行为"断言 |
| `bug_sentinel` | **执行层观察**（实现没跟上 PRD，导致今日 RED）| ❌ 不可——这是 execution 阶段的状态，由 step-01 之后的 manifest / step 执行 result / step 报告处理（**不在 `tests/qa/functional/` 任何文件内**） |

判别方法：去 PRD 原文检索该字段的"本期状态"——如果 PRD 没写 `Coming soon`，就不能在 case 里出现这个词。

#### Execution-state 标签的承接处（**不在** functional 文档里）

`tests/qa/functional/` 下的文档是 **case-design 阶段** 的产物（pre-dev design）——**全文**（含 case 表格行 + `## 风险与覆盖缺口` / `## 不覆盖项` / `## 维护建议` / `## 待用户 review 的确认点` 等所有段落）都**不应**承接 execution-state 信息。这是 §4.5 输入端规则（不读实现层）在输出端的对称约束——避免同文档内部 case 行纯净但其他段落被实现层信息污染的 side channel。

execution-state 标签的合法承接处（**在** case-design 阶段产物之外）：

- **step-01 `qa-execution-design` 产出的 manifest**（machine-readable，路径与命名规则详见 `qa-execution-design` SKILL `输出` 一节）：`bug_sentinel: true` / `status: backend_not_implemented` / `data_insufficient: true` 等字段在这里落地
- **后续 step 执行阶段的产物**（如 step-04 `qa-execution` / step-06 `qa-report` 产出的 result / report；具体 step prompt 见 `flows/qa/step-prompts/`）：可写 `bug_sentinel (K 条)` / `backend_not_implemented (N 条)` 分类清单
- **risk register / ADR**：跨阶段沉淀的决策（如"某日决策本期不实现 X"等）

#### functional 文档风险段允许写什么（design 阶段视角）

`## 风险与覆盖缺口` / `## 不覆盖项` / `## 维护建议` 段**只允许**承载 design 阶段视角的 risk，包括：

- ✅ design 输入缺失（如 token 名 / icon 间距 / 菜单位置待 design 输入）
- ✅ catalog seed 不足（`data_insufficient`，明示 catalog 当前覆盖了什么、还缺什么）
- ✅ PRD 内部歧义（如 PRD §A 与 §B 描述冲突 → 待 PM 澄清）
- ✅ PRD 明示的阶段限制（`Coming soon`，引用 PRD 章节即可）
- ✅ 历史知识库 / ADR 中的已知 risk

**不允许**承载（即使在风险段也禁止）：

- ❌ `bug_sentinel` / `今日 RED` / `预期失败`
- ❌ `backend_not_implemented` / `frontend_not_implemented` / `BE 未实现` / `FE_NI`
- ❌ `pending-qa-skip` / `BE 静默丢弃` / `BE 待补齐`
- ❌ 任何代码 / spec / yaml 实际跑出来的状态

case 设计层只负责"PRD 想要什么 + 我用什么数据测"。今日测出来 RED / GREEN 是 step-01 之后执行阶段的事，**与 case 设计阶段产物完全脱钩**。

#### 衍生原则

本节衍生自 [`catalog-management.md` §0](../catalog-management.md) 「测试断言以用例设计为真值」的反方向：

- `catalog-management.md` §0：测试**断言值**应以用例设计为真值，不被实现污染
- 本节 §4.4：用例**内容本身**也应以 PRD 真值 + catalog 数据 + 设计输入为来源，不被实现污染

合在一起：**case 设计是一个完全脱离实现层的工件**——只看 PRD 与数据，不看代码与执行结果。

`qa-design-review` 会按 §4.4 黑名单逐 case 扫描——任一污染词命中 → review 结论必须 `Revise`。

### 4.5 Case 设计与实现的工作流程隔离（输入端纯净，硬要求）

§4.4 规定 case 文档**内容**不能写实现层信息（**输出端**纯净）。
本节规定 case 设计 / review 的**工作流程**也不能参考实现层信息（**输入端**纯净）。

#### 合法工作输入（白名单）

`qa-case-design` 与 `qa-design-review` 在执行时**只允许**读以下来源：

1. **PRD 文档**（含 AC、字段表、阶段限制说明、设计意图）
2. **设计稿 / 设计文档**（Figma / 视觉评审记录）
3. **历史知识库**（`catalog-management.md` / ADR / 跨域知识 / 历史 risk register）
4. **catalog seed 数据**（`tests/qa/test-data/seeds/catalog.json`）
5. **现有 functional 用例基线**（`tests/qa/functional/`，用于 Keep / Update / Add 分类）

#### 禁止作为 case design / review 的输入

- ❌ `apps/frontend/` 源代码
- ❌ `apps/backend/` 源代码
- ❌ `apps/contracts/` GraphQL schema 实际字段
- ❌ Playwright spec 文件实际内容（执行层产物）
- ❌ HTTPRunner yaml 文件实际内容（执行层产物）
- ❌ 已有 spec 跑出来的 RED / GREEN 实际状态
- ❌ Agent 探索代码库返回的"BE 未实现 X" / "FE 未渲染 Y" / "组件已开发但没接入 OrderDetailShell" 等结论
- ❌ git log / commit 历史中关于"PR #N 删除 / 修复 X 字段"的实现层细节

#### 为什么

- case 设计参考了"代码层 BE 未实现 X" → case 自动降级为"今日不测 X" → **PRD 真值被实现现状替代**
- review 参考了"代码层 indeterminate 已实现" → 标 Keep 而不按 PRD 重新评估 → **reviewer 默认信任了实现而非 PRD**
- case 应该是 **PRD-driven**，不是 **implementation-driven**——后者会让 case 退化成"实现现状的镜子"，**失去发现 PRD 与实现 gap 的能力**

#### 反模式（禁止）

- ❌ "我用 Agent 探索 `apps/frontend/` 发现 indeterminate 已实现 → case 改为 Keep"
- ❌ "代码确认 BE 没暴露 returnStatuses → case 改为 Coming soon 占位"
- ❌ "Playwright spec 现在 skip 这个 case → 我把它从 functional 用例删除"
- ❌ "我跑一遍 spec 看哪些 RED → 给 case 加 bug_sentinel"
- ❌ "看接口 schema 没有 X 字段 → 不写 X 相关 case"

#### 与执行层的边界

| 阶段 | 是否可读代码 |
|---|---|
| `qa-gap-analysis` | ❌ 不可（只对照 PRD / 设计 / 知识库 / 现有用例） |
| **`qa-case-design`** | **❌ 不可** |
| **`qa-design-review`** | **❌ 不可** |
| `qa-execution-design` (step-01) | ✅ 可——把 case 落到 manifest / field_matrix / automation_mapping 时需要参考代码 |
| `qa-automation` (step-03) | ✅ 可——写 spec / yaml 必须参考代码选择器与字段 |
| `qa-execution` / `qa-report` | ✅ 可 |

只有进入 step-01 后，"代码事实"才作为合法输入参与 manifest / risk register 的标注（如 `bug_sentinel: true` / `status: backend_not_implemented`）。case 设计层与代码完全脱钩。

#### 例外（仍合法）

- ✅ catalog seed 数据是合法输入（数据层，与实现无关）
- ✅ 现有 functional 用例基线是合法输入（基线分类用，但**分类依据是 PRD vs 现有用例的语义比对，不是 PRD vs 代码的状态比对**）
- ✅ 阅读 PRD 时如发现 PRD 内部不一致或字段命名歧义，标 risk 并请 PM 澄清——不能用代码事实替 PM 拍板

#### 衍生原则

§4.4（输出端） + §4.5（输入端） 合在一起 = **case 设计是 PRD + catalog + design 的纯粹产物**：

- **输入端（§4.5）**：只读 PRD / 设计稿 / catalog / 历史用例
- **输出端（§4.4）**：只写 PRD 真值 / catalog 数据状态 / 测试技术规范

代码层（前端 / 后端 / spec / yaml）在 case 设计阶段**完全不可见**。

`qa-design-review` 会按 §4.5 检查输入来源——如发现 reviewer / 作者引用了代码事实（如"代码层确认 X"、"agent 探索 apps/X 发现 Y"），结论必须 `Revise` 并要求重新基于 PRD 真值评估。

## 5. 必须覆盖的场景类型

每个功能模块必须覆盖：

- 正向流程
- 逆向流程
- 边界场景
- 业务错误校验

如果某一类没有覆盖，必须显式说明缺失项。

## 6. 编写前的必备输入

优先收集：

- PRD 或需求文档
- 用户故事
- 验收标准
- 明确写出的边界情况
- UX 设计稿或交互说明
- 已知风险

如果输入不完整，不要默默脑补，必须：

- 阻塞最终定稿，或
- 显式写成“测试假设”

## 7. 编写规则

### 7.1 验收标准必须拆开落成用例

每条验收标准都应拆成一条或多条可执行测试用例，不能只保留高层 bullet。

### 7.2 PRD 中写明的边界情况必须单独成用例

例如：

- 无匹配结果时展示空态插图和指定文案
- 滞留天数输入框仅接受正整数
- 删除操作有最大批量限制
- 导出有最大数据量限制

### 7.3 步骤必须完整

步骤至少应写清楚：

1. 用户如何进入页面
2. 用户点击了什么
3. 用户输入了什么
4. 用户选择了什么
5. 用户如何确认或取消

### 7.4 预期结果必须覆盖最终状态

预期结果必须同时覆盖：

- 即时反馈
- 操作完成后的最终页面 / 数据状态

### 7.5 PRD 已出现但定义不完整的项先列风险，再决定是否补扩展性用例

如果 PRD 中已经出现某个能力、字段、入口或交互，但规则、口径、边界或 UX 细节没有写清楚：

- 不要直接把它写成正式断言
- 先把它列为 `风险项 / 待确认项`
- 明确指出当前不确定的点是什么，以及为什么还不能定成最终用例
- 如果该能力属于高频路径、高风险操作或关键业务链路，可以补一组“扩展性测试用例”或“基于测试假设的草案用例”
- 草案用例必须显式标注依赖的测试假设，待产品或研发确认后再升级为正式用例

### 7.6 前端依赖接口字段展示时必须覆盖空值、防御性展示和字段缺失

只要页面依赖接口字段渲染，就不能只覆盖“正常值”。

至少根据实际业务覆盖以下一项或多项：

- 返回空字符串
- 返回 `null`
- 字段缺失
- 返回空数组
- 返回空对象
- 使用占位值或回退文案

常见适用字段：

- 实体基础字段（id / 标题 / 作者 / 时间）
- 计数与聚合字段（likeCount / commentCount / tagCount）
- 列表与排序相关字段（sort / order / cursor / limit）
- 关联实体字段（评论作者、标签、话题）

如果某字段在设计或实现上依赖特定回退文案，例如 `-`、`--`、`暂无内容`，必须把回退文案单独落成测试用例。

### 7.7 本阶段只给建议执行归属，不做自动化映射

功能测试用例在开发前阶段只需要补充“建议执行归属”，用于提示后续执行设计更适合走哪类验证：

- `Playwright`
- `HTTPRunner`
- `Playwright + HTTPRunner`
- `Manual`

这里不要求写最终自动化映射，也不要求提前写脚本路径、case 名称或 YAML step。

## 8. 特殊功能规则

### §8.0 总则：每条覆盖项必须对应至少 1 个独立 case（硬要求）

§8.1–§8.10 列出的每条覆盖项都是 **case-design 的强制下限**：

- 每条覆盖项 → 至少 1 个独立 case
- 覆盖项里出现 **"每个 X"** / **"N 个 X"** 等枚举语义时（如 §8.3 ③ "点击 tab 后结果集如何变化"——每个可点击 tab 都是一个独立的"点击行为"），必须按枚举值数量产出 **N 个 case**——**不允许**用"测一个代表 + 其余逻辑同构"的捷径合并

#### §8.0.1 展开以「页面/表单完整控件 inventory」为基准（不是主流程触达的控件）

§8.x 的展开输入集，必须是**当前 scope 内每个页面 / 表单 / 弹窗的完整控件清单（inventory）**，而**不是**主流程（Step 1/2）恰好触达的那些控件。

硬流程：
1. 先对每个页面 / 表单 / 弹窗**逐一列出全部控件**——每个输入框、开关、单/多选、日期、增删列表、**折叠区 / 二级配置子区 / 条件出现的子表单**都算一项，无论它是否出现在任何主流程里。
2. 再对清单里的**每一项**套 §8.1–§8.10 展开成 case。
3. "这个控件 / 子区不在任何主流程里" **不是**跳过展开的理由——独立配置区、折叠面板、二级开关后才出现的子表单是最常见的漏点。

> 为什么：§8.x 若锚在"主流程触达的控件"上，任何没进 headline flow 的表单子区块（独立配置区 / 折叠区 / 二级开关子表单）就会整段静默蒸发——主流程驱动天然看不见它们。控件清单驱动才能保证"页面上能点到的东西"都被枚举。

**反模式（禁止）**：

- ❌ 4 个 active tab（All / Fulfilled / Partially fulfilled / Unfulfilled）只写 1 条"点击 Unfulfilled"案例就声称覆盖了 §8.3 ③——3 个 tab 没有 case
- ❌ filter 组里 5 个枚举值只测 1 个值就声称覆盖了"每组的选项"
- ❌ checkbox 单选/反选/全选/取消全选/半选态只写"勾选行为正常"一句概括
- ❌ §8.x 只展开主流程触达的控件，遗漏未进入主流程的表单子区块（独立配置区 / 折叠面板 / 二级开关后才出现的子表单 / 条件渲染的子选项）——违反 §8.0.1 控件清单驱动

如某条覆盖项确实因技术或业务原因无法验证（如 Coming soon 占位 tab 不可点击 → §8.3 ③ 不适用，§8.3 ⑧ 不支持 tab 行为适用），必须在 functional markdown 的「风险与覆盖缺口」段显式声明，不允许默默跳过。

> 本节衍生自 [`catalog-management.md` §0](../catalog-management.md) "测试断言以用例设计为真值"原则：每个枚举值都是用例设计真值的一部分，省略 = 用实现的"逻辑同构"假设替代设计。`qa-design-review` 会按 §8.x 逐条强制 checklist——任一覆盖项缺失 → review 结论必须 `Revise`。

### 8.1 输入类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 最大长度
- **支持 / 不支持的字符集** —— **支持** + **不支持** 各独立 case，且支持/不支持中的不同字符类（中文 / unicode / emoji / 特殊字符等）应进一步拆分
- 空输入
- 纯空格输入
- 特殊字符输入
- 超长输入
- 非法数字输入

### 8.2 列表 / 表格类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 默认每页条数
- 分页行为
- 最后一页展示规则
- 首次无数据展示
- 筛选无结果展示
- 多行 / 子行展示规则
- 无关联数据展示规则
- 列表与 search / filter / tabs / sort / pagination 的联动行为

### 8.3 Tabs / Views 类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 默认选中哪个 tab
- tab 展示顺序
- **点击 tab 后结果集如何变化** —— **N case**（N = 可点击 tab 数量；每个 active tab 必须有独立 case 验证接口请求 + 响应结果集）
- tab 切换后页码是否重置
- tab 切换后 search / filter / sort 是否保留、清空或重置
- 当前 tab 的高亮状态
- tab count 是否展示，以及 count 是否与结果口径一致
- 不支持的 tab（如 Coming soon 占位）是否禁用、隐藏或给出提示——**每个不支持的 tab** 都需 case 验证其 disabled 行为

### 8.4 按钮 / CTA 类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 默认可点击或禁用状态
- hover / active / loading / success / error 后状态—— **5 case**（每个状态独立）
- 点击一次与重复点击
- 点击后文案变化
- 点击取消后是否恢复原状态
- 点击后是否联动影响其他控件或数据区块
- 高风险按钮是否有确认、警告或拦截

### 8.5 选择器 / 勾选控件类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- checkbox：单选、反选、全选、取消全选、半选态—— **5 case**（每个状态独立）
- radio：默认值、切换值、重复点击—— **3 case**
- select / multi-select：选择、取消、清空、重复选择—— **4 case**
- tag selector：新增、单删、批量清空、重复值处理—— **4 case**
- date picker：开始、结束、清空和非法区间—— **4 case**
- 任意选择器在保存、应用、取消、重置后的最终状态—— **4 case**（每个 action 独立）

### 8.6 高风险操作

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 警告提示
- 二次确认
- 禁用状态
- 业务拦截条件—— **N case**（每个拦截条件独立）
- 操作后的最终结果

### 8.7 导出类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 导出范围
- 导出模式—— **N case**（每个支持的导出模式独立）
- 导出字段
- 文件名
- 下载行为
- 数据量上限拦截
- 导出中的 Loading 状态
- 打开文件后的内容验证

### 8.8 筛选类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 筛选组
- 筛选组顺序
- **每组的选项和选项顺序** —— **N case**（每个选项独立验证应用后结果集）
- 应用后如何生效
- 多条件组合生效方式—— **M case**（每种典型组合独立）
- 已应用 tag 展示
- 单个 tag 删除
- `Clear all`
- 无匹配结果展示
- 非法输入处理

### 8.9 搜索类

每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 搜索入口
- **支持搜索哪些字段** —— **N case**（每个支持搜索的字段独立）
- 最大长度
- **支持哪些字符** —— **每类字符** 至少 1 case（特殊字符 / 中文 / unicode / 数字 等独立）
- 是否 trim 首尾空格
- 非法输入处理
- 哪些记录应该出现
- 哪些记录不应该出现

### 8.10 接口字段驱动展示类

如果页面展示依赖接口字段，每条都必须有至少 1 个独立 case（按 §8.0 总则）：

- 正常值展示
- 空值 / null / 缺字段回退—— **3 case**（空字符串 / null / 字段缺失各独立，区分语义不同）
- 列表页与详情页的字段口径一致性
- 接口返回类型错误或不可用时的错误展示
- 同一字段在多个组件中的回退文案是否一致

## 9. 设计原则

- 用例必须可追溯到需求、规则或风险
- 区分主流程、边界场景、错误场景和不覆盖项
- 至少覆盖 `P0 / P1 / P2`
- 明确前置条件、步骤和预期结果
- 所有高频控件默认要求覆盖“选中 / 取消 / 清空 / 重置 / 禁用 / 重复操作”
- 所有列表页默认要求覆盖 `tabs + search + filter + sort + pagination` 的联动
- 所有接口字段驱动的展示默认要求覆盖“正常值 + 防御性回退”
- 给用户 review 的功能测试用例必须直接使用统一模板：
  - `../../assets/functional-case-template.md`
- 字段定义、`建议执行归属` 的合法写法、自动化覆盖建议和人工验收建议，全部以模板内容为准
- 即使已有自动化，也要保留一部分人工执行建议，至少覆盖主流程、样式变更和交互体验

## 10. 强制输出结构

每份 functional 用例文件**必须**按以下顺序与 H3 section 结构组织。各文件结构 hash 必须一致，方便 reviewer 机械对照。

### 10.1 文档级 H2 section 顺序

```markdown
# <Module 标题>

## 测试范围
## 输入资料
## Review 结论
## 功能测试用例   ← H3 section 见 §10.2
## 风险与覆盖缺口
## 维护建议
```

### 10.2 `## 功能测试用例` 内部强制使用 4 个 H3 section

| H3 标题 | 内容范围 | 默认优先级 | 来源 |
| --- | --- | --- | --- |
| `### 1. 端到端主流程` | 完整 user journey（进入 → 填字段 → 提交 → UI 更新 → 持久化），1 条 case 串完整个流程 | P0 | Step 2 产物，详见 [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §1 |
| `### 2. 结构性存在 + 接口字段驱动展示` | 页面静态结构、表头、badge 枚举、空态、§8.10 字段驱动展示 | P0/P1 | 页面静态部分 + §8.10 |
| `### 3. PRD delta 业务规则` | 高风险拦截、引用保护、跨模块约束、PRD 明示的特殊规则 | P0/P1 | §8.6 + PRD-only delta |
| `### 4. §8.x 控件类完备性补丁` | hover / active / loading / success / error 等控件子状态 | P1/P2 | §8.1 / §8.4 / §8.5 / §8.8 / §8.9 |

**section 顺序 = 读者认知顺序（用户视角 → 静态结构 → 业务规则 → 控件细节）**，不允许颠倒。

### 10.3 ID 与 section 解耦

case ID 在 module 缩写空间内**单调续号**（见 §11 ID 连续性规则）；ID 与所在 section 无关。Section 1 的 E2E case 可能 ID 大于 Section 4 的 atomic case（取决于新增顺序）。IDs 是追溯键，section 是 narrative，两者职能不同。

### 10.4 元文档（domain 层产物）

每个 `tests/qa/functional/<domain>/` 根目录必须有：

- `00-scope-and-traceability.md`：范围与传统追踪（已存在）
- `00-main-flows.md`：Step 1 产物，PRD 主流程清单（schema 见 [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §3）
- `00-prd-coverage.md`：Step 4 产物，PRD 逐句追溯矩阵（schema 见 [`../process/case-design-workflow.md`](../process/case-design-workflow.md) §4）

`qa-design-review` 通过条件含"这两份元文档存在且无 `gap` 未登记"——缺失或不完整 → `Revise`。

## 11. 必须遵守的表格格式

功能测试用例**必须**使用以下 10 列 Markdown 表格，列名和列序不得更改：

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

### 11.1 必填列（缺失任一则文档不合格）

| 列 | 格式要求 |
| --- | --- |
| 用例ID | `TC-{模块缩写}-{序号}`，序号三位补零，如 `TC-OL-001` |
| 标题 | 非空，一句话描述可观察行为 |
| 建议执行归属 | 只能为 `Playwright` / `HTTPRunner` / `Playwright + HTTPRunner` / `Manual` |

### 11.2 机器可检查的合规规则

1. 每行必须恰好 10 列（含分隔符 `|`）
2. `用例ID` 全文档内唯一，不得重复
3. `场景类型` 只能为 `正向流程` / `逆向流程` / `边界场景` / `业务错误`
4. `优先级` 只能为 `P0` / `P1` / `P2` / `P3`
5. `建议执行归属` 只能为上述 4 个合法值
6. 不得使用简化表格（如 6 列、省略前置条件/步骤的简写格式）

不符合上述格式的文档，qa-design-review 应直接退回 `Revise`。

## 12. 优先参考

- `references/checklists/functional-checklist.md`
- 当前 feature 的 PRD、设计说明、前端设计或相关改动文件

## 13. 输出

生成时使用：

- `../../assets/functional-case-template.md`

## 14. 定稿前检查清单

- 每条用例都能追溯到需求 / 规则 / 风险
- 每条验收标准都被覆盖
- 每条 PRD 边界情况都被覆盖
- 正向 / 逆向 / 边界 / 业务错误四类场景都覆盖
- 模块列统一使用 `1级模块 / 2级模块`
- 预期结果没有模糊措辞
- 步骤完整可执行
- 高风险操作包含警告 / 确认 / 最终状态
