---
name: qa-case-design
description: Use when QA needs to design or update functional test cases before development based on PRD, design inputs, and historical knowledge.
---

# 测试用例设计

这个 skill 负责开发前 QA 设计阶段：基于 PRD、设计稿 / 设计文档、差异分析结果和历史知识库，维护 `tests/qa/functional/` 下的功能测试用例基线，产出功能测试用例、风险和不覆盖项，并为后续执行阶段提供建议执行归属。

## 何时使用

- 新功能开发前，需要整理功能测试用例
- 现有功能范围变化，需要更新已有 functional 用例
- Bug 修复涉及用户行为、系统行为、页面表现或业务规则变化，需要补功能测试设计
- 需求评审后，需要把 PRD / 设计输入沉淀成 QA 可执行的功能测试基线

本 skill 只负责开发前 QA 设计，不负责接口测试用例、自动化映射、Playwright / HTTPRunner 设计或测试执行。

## 前置条件

- `qa-skill` 总控已完成 Preflight 检查
- 已运行：`scripts/qa.sh enter <feature> case-design [--frontend] [--backend]`
- 已读取 `tests/qa/functional/README.md`，了解目录结构和命名规范
- **已读取 [`../../references/process/case-design-workflow.md`](../../references/process/case-design-workflow.md)**，理解 5 步硬流程、4 个 H3 section 结构、两份元文档强制要求
- 已有可参考的 PRD 或需求说明
- 已有可参考的设计稿或 UX 说明；若缺失，必须明确记录设计缺失
- 若涉及已有业务域、状态模型、跨模块依赖或历史风险，已可访问历史知识库
- 若已运行 `qa-gap-analysis`，差异清单和待确认项应已处理或已标注为测试假设

若前置条件不完整，可以基于合理假设继续，但必须明确说明哪些输入缺失，以及这些缺失会影响哪些测试判断。

## 输入资料

开始执行前，至少检查以下输入：

- PRD
- 设计稿 / 设计文档
- 历史知识库参考（如适用）
- 差异分析结果（如已有）
- 当前已有的 functional 用例基线

这里的“当前已有的 functional 用例基线”不只指当前 feature 新建或正在编辑的那一份文档。

每次进入功能测试用例设计时，都必须额外检查相关历史 `tests/qa/functional/` 文件，至少回答两件事：

1. 当前需求点是否已经被历史 functional 用例覆盖
2. 若已覆盖，现有用例是否仍然足够，还是需要更新、补充或重写

不允许跳过历史基线扫描，直接从 PRD/设计稿重新写一份“看起来完整”的新用例。

跨 feature 的系统背景优先读 `knowledge/spec/index.md`（存在时）；它记录系统全貌与既有约定，不是本 feature 的产物。

## 设计流程（5 步硬流程，不允许跳跃 / 逆序）

完整定义见 [`../../references/process/case-design-workflow.md`](../../references/process/case-design-workflow.md)。本 skill 强制执行其中的 5 步顺序与产出物要求。

| Step | 内容 | 强制产出物 |
| --- | --- | --- |
| **Step 1** | PRD 主流程清单（从 PRD 抽出"用户做 X"流程，每条 1 行） | `tests/qa/functional/<domain>/00-main-flows.md` |
| **Step 2** | 每条主流程 1 条 E2E composite case（4 层 AC 含 Layer 4 持久化必填、P0、归属 `Playwright + HTTPRunner`） | 写入 `01-<module>.md` 的 `### 1. 端到端主流程` section |
| **Step 3** | §8.x 控件类完备性补丁（先列 scope 内每个页面/表单/弹窗的**完整控件清单 inventory**，再逐项展开按钮 / 输入 / 选择器子状态——含未进主流程的表单子区块；见 [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §8.0.1） | 写入 `01-<module>.md` 的 `### 2. 结构性存在` / `### 3. PRD delta 业务规则` / `### 4. §8.x 控件类完备性补丁` sections |
| **Step 4** | PRD 逐句追溯（PRD 每个 bullet → case ID 多对多映射） | `tests/qa/functional/<domain>/00-prd-coverage.md` |
| **Step 5** | `qa-design-review` 双层验证（自动化门禁 + 人工对照） | review 结论 Pass / Revise |

### 文件内 4 个 H3 section 结构（每份 `01-<module>.md` 强制）

每份 functional 用例文件 `## 功能测试用例` 段内部按以下 4 个 H3 section 顺序组织（详见 [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §10.2）：

```markdown
## 功能测试用例

### 1. 端到端主流程（P0，§2 主流程）
### 2. 结构性存在 + 接口字段驱动展示（P0/P1，§8.10）
### 3. PRD delta 业务规则（P0/P1，§8.6 + PRD-only delta）
### 4. §8.x 控件类完备性补丁（P1/P2，§8.1 / §8.4 / §8.5 等子状态）
```

**section 顺序 = 读者认知顺序，不允许颠倒**。ID 在 module 缩写空间内单调续号，与所在 section 无关。

### 反模式（严格禁止）

- ❌ 跳过 Step 1 直接进 Step 3 §8.x 控件展开（症状：全部 case 是原子按钮、没有 E2E）
- ❌ 跳过 Step 2 E2E composite case（症状：§8.x 控件覆盖完备但没有"用户视角主流程"）
- ❌ 跳过 Step 4 PRD 逐句追溯（症状：PRD bullet 里的隐含规则被漏）
- ❌ 把 "design 待定" 当作不写 case 的理由（应该写 skeleton case + `设计输入：xxx` 标注，参见 [`../../references/design/functional-cases.md`](../../references/design/functional-cases.md) §4.4）
- ❌ 把 `Manual` 当默认归属（CRUD 类操作应该是 `Playwright + HTTPRunner`）
- ❌ E2E case 退化为 atomic case 串联（详见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1 E2E 强化要求）

## 核心职责

本 skill 只负责产出以下内容：

1. 功能测试用例
2. 风险和不覆盖项
3. 建议执行归属

其中”建议执行归属”仅用于提示后续执行阶段更适合走哪类验证，不等同于最终自动化映射。

### 格式强制规则

功能测试用例表**必须**使用 `references/design/functional-cases.md` 定义的 10 列标准格式：

```
| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
```

**禁止**使用旧的 `是否自动化 | 自动化映射` 两列格式。`scripts/qa.sh enter <feature> case-design` 会在入口处扫描已有文件并给出格式警告，`complete` 阶段会硬性拒绝不合规文件。

本 skill 不负责：

- 接口测试用例
- 自动化映射
- Playwright 场景清单
- HTTPRunner 场景清单
- Playwright 脚本
- HTTPRunner YAML
- 测试执行结果
- 发布结论

## 现有 functional 用例的处理规则

`qa-case-design` 的默认职责是维护和演进 `tests/qa/functional/` 下的功能测试用例基线，而不是每次从零创建新的测试文档。

如果 `tests/qa/functional/` 下已经存在对应 US、模块或功能范围的测试用例，执行时应优先遵循以下流程：

1. 先扫描相关历史 `tests/qa/functional/` 文件，将命中的现有 functional 用例视为当前基线
2. 逐条确认当前需求点是否已经被覆盖，而不是只看文档标题或文件名
3. 再对照最新的 PRD、设计稿 / 设计文档和历史知识库进行 gap review
4. 将 review 结果归类为：
   - `Keep`：现有用例可直接沿用
   - `Update`：现有用例需要补充、修正或重写部分断言
   - `Add`：当前需求新增了现有用例未覆盖的测试点
5. 在原 functional 用例基线上完成更新，而不是无理由新建一份平行文档
6. 同步更新风险和不覆盖项

若某需求点“看起来已覆盖”，也必须显式检查以下内容是否需要更新：

- 业务规则是否变化
- 页面状态或交互是否变化
- 历史断言是否缺少新的边界 / 空态 / 错误态
- 建议执行归属是否需要调整

也就是说，“已有覆盖”不等于“无需处理”；仍必须完成一次更新性检查。

### 量化判断标准

以下定量规则用于辅助判断"新建 vs 更新"：

1. **同模块平行文档禁止**：`tests/qa/functional/` 下同一模块（如 `order-list`）不得存在两份独立的 functional 用例文档。如果已有 `order-list/02-order-list.md`，不得另建 `order-list-build-001-case-design.md`。
2. **Keep/Update/Add 比例触发重组**：当 `Update` + `Add` 条数超过现有基线总条数的 80%，且现有文档结构已无法分层组织新内容时，允许重组。
3. **文档行数上限**：单个 functional 用例文档超过 500 行时，建议按模块拆分为子文档（如 `order-list/02-list.md`、`order-list/03-filter.md`）。
4. **用例 ID 连续性**：新增用例必须延续现有文档的 ID 序列（如现有最大 `TC-OL-018`，新增从 `TC-OL-019` 开始），不得另起编号体系。

只有在以下情况之一成立时，才允许新建或重组 functional 用例文档：

- 满足上述量化触发条件（80% 以上需变更 + 结构不适配）
- 原文档覆盖范围与当前需求不再属于同一模块或同一层级
- 原文档质量严重失真，继续修补的成本高于重建
- 用户明确要求重新整理文档结构

## 新模块初始化规则

当 `tests/qa/functional/` 下尚不存在对应模块目录时，按以下规则创建：

1. **确认业务域目录**：检查 `tests/qa/functional/` 下是否已有对应业务域目录（如 `my-feature`）。若没有，先创建业务域目录。
2. **创建模块子目录**：在业务域目录下创建模块子目录，命名使用小写 kebab-case（如 `order-list`、`order-detail`）。
3. **文件编号从 01 开始**：第一个用例文件命名为 `01-{描述}.md`（如 `01-order-list.md`）。按模块粒度拆分时依次递增（`02-filter.md`、`03-search.md`）。
4. **分配用例 ID 前缀**：参考 `tests/qa/functional/README.md` 中的模块缩写表。若表中没有当前模块，选择一个简短（2-3 字母）且不与已有缩写冲突的缩写，并在 README.md 中补充登记。用例 ID 从 `TC-{缩写}-001` 开始。
5. **不在业务域根级创建用例文件**：用例文件必须放在模块子目录内，业务域根级只放 `00-scope-and-traceability.md` 等非用例文档。

完整目录规范见 `tests/qa/functional/README.md`。

## 设计原则

### 1. 功能测试设计必须基于 3 类输入

功能测试用例设计应优先结合以下输入：

- `PRD`
- `设计稿 / 设计文档`
- `历史知识库参考`

其中：

- `PRD` 用于定义业务目标、规则、范围和验收方向
- `设计稿 / 设计文档` 用于定义页面结构、状态变化、交互行为和展示约束
- `历史知识库` 用于补充已有业务域、状态模型、聚合口径、跨模块依赖和历史风险

若历史知识库适用但未引用，必须在“风险和不覆盖项”中明确说明。

### 2. 功能测试用例优先关注用户可见行为和业务规则

功能测试用例应覆盖：

- 主流程
- 关键分支
- 重要边界
- 异常态
- 空态
- 用户可见状态变化
- 关键业务规则
- 跨模块行为一致性

### 2.1 AC 必须按 4 层结构写（断言强度公共标准 §1）

详见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1。

每条 functional case 的"预期结果"列必须分 4 层写清楚（按顺序，不允许压缩或省略）：

- **Layer 1 — 接口契约**：动作触发了什么后端调用？（operation 名 / mutation 名、必传参数、字段路径、调用次数）
  - 仅展示型 case 这一层留空写"无（仅展示）"
- **Layer 2 — 接口响应**：成功响应应该是什么样？（status code、body.errors 不存在、关键字段值约束）
- **Layer 3 — DOM 终态**：动作完成后页面应该呈现什么？（具体可定位元素的出现/消失/文案/状态徽标）
- **Layer 4 — 持久化校验**（仅 W 类）：刷新 / 重新进入页面后状态保持

**末尾必须列出 ≥ 2 条"失败前提"**，例：

```
失败前提：
  - FE 不发出 deleteOrders 请求（含 stub 实现）→ Layer 1 不满足
  - 接口收到请求但没真删 → Layer 4 不满足
```

**写不出 ≥ 2 条 = AC 没设计清楚**，必须先回头补 AC。

#### 范例对照

❌ 弱 AC（build-004 风格）：
```
预期结果：1. 弹窗文案 X  2. #1259 从列表消失  3. 刷新仍不显示
```

✅ 强 AC（4 层结构）：
```
[Layer 1] 接口收到 mutation operation=deleteNote，variables.ids 含 seed `sample-archived` 的 id
[Layer 2] HTTP 200 + body.errors 不存在 + body.data.deleteOrders.success=true
[Layer 3] modal 关闭 + #1259 从订单列表 tbody 消失
[Layer 4] 刷新 /os/orders 后 #1259 仍不在列表
失败前提：① FE 不发请求（stub） ② 请求 ids 不含 #1259 ③ DOM 仍显示 #1259 ④ 刷新后又出现
```

强 AC 落到下游就是机械翻译，spec 作者**没有空间用 affordance-only 断言绕过**。

### 3. 不提前进入接口和自动化细节

本阶段不要提前展开：

- 接口测试用例
- 字段覆盖矩阵
- 自动化映射
- Playwright / HTTPRunner 执行清单

这些内容属于开发完成后的 `qa-execution-design`。

### 4. 测试数据策略

完整规则见 `references/catalog-management.md`。本节只列 case-design 阶段的硬约束。

**数据来源**：catalog `tests/qa/test-data/seeds/catalog.json` 是 source of truth。每条功能测试用例引用的具体值（笔记 id、标题、likeCount、commentCount 等）必须能在 catalog 已声明的 seed 中查到。

**数据来源标注（field_matrix 阶段会用到）**：每条 case 的数据来源最终归到下列三类之一：

- `catalog`：默认值——case 引用 catalog 中已存在的 seed key
- `setup-api`：测试自己 setup-api 注入的独立 fixture（不放入 catalog 的临时数据）
- `mock:boundary`：仅 401 / null / empty 等真实 API 无法触发的边界场景

case-design 阶段只标 `catalog` 还是 `setup-api` / `mock:boundary` 即可，不需要落 field_matrix（那是 execution-design 的事）。

**case 写入前的硬约束**：

1. 编写用例前，先读 catalog 看现有 seed 能不能满足；不能时，先在 `tests/qa/test-data/seeds/catalog.json` 里补一条 seed（`seedKey` + 兜底真值），再回到 case-design
2. **不允许凭空写笔记 id / 标题 / 邮箱 / displayXxx 等具体值**——所有具体值必须可机器追溯到 catalog 某个 seed key 的某个字段
3. 历史"phantom seed"反模式（虚构 n1000-n1033 / Alice Chen / vip_buyer@example.com）一律禁止

#### Seed 引用：只写 seedKey，不写死实例值（canonical）

功能用例引用具体数据时，**只写 catalog 的 `seedKey`**（如 `seed \`sample-active\``），**不写死实例值**（笔记 id / 标题 / 邮箱）。具体实例值由 typed loader（`tests/e2e/seeds/loader.ts` 的 `seed(key)`）按当前环境解析；`seedKey` 是 functional / Playwright / HTTPRunner 三方共同引用的稳定标识符（见 [`../../references/catalog-management.md` §3.1](../../references/catalog-management.md)）。

```markdown
前置条件：已进入 `/feed`；引用 seed `sample-active`（已发布、可被点赞的笔记）
步骤：... 在信息流里定位 seed `sample-active` 的笔记 ...
```

规则：
- 只写 `seedKey`；**禁止**写死实例值（`n001` / `n024` 等）
- **禁止**用旧的 `<!-- seed:key -->...<!-- /seed:key -->` 注释标记包裹实例值——已废弃（无工具消费、且与"不写死实例值"冲突）
- `seedKey` 必须在 `tests/e2e/seeds/requirements.ts` + catalog `<domain>.json` 中已声明
- 纯逻辑描述（如"筛选已付款订单"）不引用 seed
- 多环境实例值差异由 loader 解析，case 不感知（per-env 数据架构属 Theme 2，详见 `catalog-management.md`）

#### 何时引用 seedKey

- 用例的「前置条件」列需要某类具体订单（如 Paid+Fulfilled 订单）时，引用对应 `seedKey`
- 用例的「步骤」列需要搜索 / 定位某条具体订单时，引用 `seedKey`（loader 解析为当前环境实例值）
- 纯逻辑描述（如"筛选已付款订单"）不引用 seed

### 5. 每条功能测试用例都应给出建议执行归属

虽然本阶段不做最终自动化映射，但每条功能测试用例都应补充一列“建议执行归属”，可选值为：

- `Playwright`
- `HTTPRunner`
- `Playwright + HTTPRunner`
- `Manual`

这只是开发前的建议，不等同于开发后的最终执行设计。

### 6. 控件类用例必须按 §8.x 逐条枚举展开（硬要求）

`references/design/functional-cases.md §8.0` 总则：§8.x 列出的每条覆盖项 → 至少 1 个独立 case；覆盖项里出现"每个 / N 个"枚举语义时，必须按枚举值数量产出 N 个 case。

适用范围（§8.1–§8.10 全覆盖）：

- 输入类（§8.1）
- 列表 / 表格类（§8.2）
- Tabs / Views（§8.3）—— "**点击 tab 后结果集如何变化**" 是常见缺口；4 active tab → 必须 4 case
- 按钮 / CTA（§8.4）
- 选择器 / 勾选控件（§8.5）—— checkbox 5 态、radio 3 态、date picker 4 态等枚举展开
- 高风险操作（§8.6）
- 导出（§8.7）
- 筛选（§8.8）—— "**每组的选项**" 必须按选项展开，不允许"测一个值代表整组"
- 搜索（§8.9）—— 每个支持的字段独立 case
- 接口字段驱动展示（§8.10）—— 空值 / null / 缺字段 必须独立 3 case（语义不同）

#### 反模式（禁止）

- ❌ 4 active tabs 只写 1 条"点击 Unfulfilled"就声称覆盖了 §8.3 ③
- ❌ Filter 选项有 5 个 enum 值只测 1 个就声称覆盖了"每组的选项"
- ❌ checkbox 5 态写 1 句"勾选行为正常"概括过去
- ❌ 用"逻辑同构"为由合并多个枚举值的 case

#### 衍生原则

本节衍生自 [`../../references/catalog-management.md` §0](../../references/catalog-management.md) "测试断言以用例设计为真值"：每个枚举值都是用例设计真值的一部分。省略 = 用实现的"逻辑同构"假设替代设计——即放任了一个未来某个 enum 值映射错时测不出的盲区。

#### 不可覆盖项的处理

如某条覆盖项确实因技术或业务原因无法验证（例：Coming soon 占位 tab 不可点击 → §8.3 ③ "点击后结果集" 不适用，但 §8.3 ⑧ "不支持 tab 行为" 适用），必须在 functional markdown 的 `## 风险与覆盖缺口` 段显式声明，**不允许默默跳过**。

`qa-design-review` 会按 §8.x 逐条强制 checklist——任一覆盖项缺失 → review 结论必须 `Revise`。

### 7. Case 设计与实现的边界（双向隔离，硬要求）

Case 设计是 PRD + catalog + design 的纯粹产物，与实现层（代码、spec、yaml）**双向脱钩**。

- **输入端**（§7.1）：写 case 时不读前后端代码；详见 [`../../references/design/functional-cases.md` §4.5](../../references/design/functional-cases.md)
- **输出端**（§7.2）：case 内容不写实现层信息；详见 [`../../references/design/functional-cases.md` §4.4](../../references/design/functional-cases.md)

#### 7.1 输入端纯净（不读代码）

`qa-case-design` 执行时**只允许**读：PRD / 设计稿 / 历史知识库 / catalog seed / 现有 functional 用例基线。

**禁止**读：

- ❌ `apps/frontend/` / `apps/backend/` / `apps/contracts/` 源代码
- ❌ Playwright spec / HTTPRunner yaml 实际内容
- ❌ 已有 spec 跑出来的 RED/GREEN 状态
- ❌ Agent 探索代码库返回的"BE 未实现 X"等结论

**为什么**：case 参考代码事实 → case 退化为"实现现状的镜子" → 失去发现 PRD vs 实现 gap 的能力。

完整规则、为什么、反模式、与执行层边界 → §4.5。

#### 7.2 输出端纯净（不写实现层信息）

**核心原则**：Case 是测试的依据，不是实现状态的留言板。case 行内容（标题 / 前置条件 / 步骤 / 预期结果）只允许包含：

1. **PRD 真值**（业务规则、AC 期望行为、字段语义、显示文案，含 PRD 文档明示的 `Coming soon` 阶段限制）
2. **catalog 数据状态**（`data_insufficient` 标注合法）
3. **测试技术规范**（R4 逐条断言、seed 标记、归属）
4. **设计稿输入状态**（`design 缺失` 明示）

**禁止**写入 case 内容的实现层污染词：

```
❌ bug_sentinel             ❌ 今日 RED / 今日 GREEN
❌ BE 未实现 / BE 静默丢弃    ❌ BE 待补齐 / BE 缺字段
❌ FE 未渲染 / FE_NI         ❌ frontend_not_implemented
❌ backend_not_implemented   ❌ pending-qa-skip
❌ Coming soon → bug_sentinel（复合）
❌ 负责人 决策本期不实现       ❌ PR #N 删除 dead param
❌ 测试时如果 BE 没补齐        ❌ 当 FE 落地后
```

#### `Coming soon` vs `bug_sentinel` 边界

| 标注 | 来源 | 是否可入 case |
|---|---|---|
| `Coming soon` | **PRD 文档明示** | ✅ 可——是 PRD 当下真值 |
| `bug_sentinel` | **执行层观察**（实现没跟上 PRD）| ❌ 不可——execution 阶段状态 |

判别：去 PRD 原文搜该字段"本期状态"——如果 PRD 没写 `Coming soon`，case 里也不能出现。

#### Execution-state 标签的承接处（**不在** functional 文档里）

`tests/qa/functional/` 下文档**全文**（含风险段）都不写 execution-state——execution-state 标签必须留给以下产物：

- step-01 `qa-execution-design` 产出的 manifest（路径与命名详见 `qa-execution-design` SKILL `输出` 一节）
- 后续 step 执行阶段的 result / report（如 step-04 `qa-execution` / step-06 `qa-report`；具体 step prompt 见 `flows/qa/step-prompts/`）
- risk register / ADR

functional 文档的风险段**只允许**写 design 阶段视角的 risk：design 缺失 / catalog `data_insufficient` / PRD 内部歧义 / PRD 明示的 `Coming soon` 阶段限制 / 历史 ADR risk。详见 [`../../references/design/functional-cases.md` §4.4](../../references/design/functional-cases.md)。

#### 反模式速查

- ❌ 前置条件写 `Coming soon → BE 静默丢弃 → bug_sentinel`
- ❌ 预期结果写 `BE 补齐字段后用例自然 GREEN`
- ❌ 标题写 `(BE 未实现) 按 X 筛选`
- ❌ 备注写 `负责人 2026-04-17 决策本期不实现`

#### 衍生原则

与 `catalog-management.md` §0 互为镜像：

- §0：测试**断言值**以用例设计为真值，不被实现污染
- §7：用例**内容本身**以 PRD + catalog + design 为来源，不被实现污染

两者合在一起 = **case 设计完全脱离实现层**。

`qa-design-review` 会按 §4.4 黑名单逐 case 扫描——任一污染词命中 → review 结论必须 `Revise`。

## 建议执行归属规则

### `Playwright`

适用于核心断言主要来自：

- 页面展示
- 用户交互
- 页面联动
- 页面状态变化
- 跨页面导航
- 用户可见布局或视觉反馈

### `HTTPRunner`

适用于核心断言主要来自：

- 数据正确性
- 字段值校验
- 枚举映射
- 聚合结果
- 统计口径
- nullable / fallback 逻辑
- 权限 / 校验规则

### `Playwright + HTTPRunner`

适用于既影响用户可见结果，又强依赖数据正确性的场景。

### `Manual`

仅用于当前不适合自动化、自动化价值过低或环境依赖过重的场景。不得把 `Manual` 当作默认归属。

## 输出结构

本 skill 的输出建议统一采用以下结构：

1. 基线文档
2. 输入资料
3. Review 结论
4. 功能测试用例
5. 风险和不覆盖项
6. 维护建议

## 更新现有 functional 用例时的输出格式

当 `tests/qa/functional/` 下已经存在对应 US、模块或功能范围的测试用例时，输出应至少包含以下内容：

### 基线文档

- 文档路径
- 文档当前覆盖范围
- 相关历史 `qa/functional` 文档扫描结果
  - 哪些需求点已覆盖
  - 哪些需求点需要 `Update`
  - 哪些需求点需要 `Add`

### 输入资料

- PRD 路径
- 设计稿 / 设计文档路径
- 历史知识库路径或引用说明

### Review 结论

- `Keep`
- `Update`
- `Add`

### 风险和不覆盖项

- 新增风险
- 已消除风险
- 当前仍不覆盖的范围

### 维护建议

- 继续在原文档维护
- 或重组 / 新建文档，并说明原因

## 功能测试用例推荐字段

功能测试用例建议至少包含以下字段：

- 用例 ID
- 来源
- 场景类型
- 标题
- 优先级
- 前置条件
- 步骤
- 预期结果
- 建议执行归属

如果当前团队已有固定模板，应优先沿用仓库现有模板。

## 风险和不覆盖项要求

本阶段必须显式记录：

- 哪些风险是由输入缺失导致的
- 哪些设计细节暂时无法验证
- 哪些跨域知识当前只做了弱校验
- 哪些范围不在本轮覆盖内
- 哪些内容需要等开发完成后再进入执行设计

不允许把缺失输入、历史知识未接入或设计未定稿的情况默默吞掉。

## 性能监控覆盖

权威规则见 [`references/core/performance-monitoring.md`](../../references/core/performance-monitoring.md)。本 skill 在设计阶段必须做的事：

- 列出本次 feature 涉及的**用户可见页面**清单（独立路由、新 tab 都算）
- 比对 `tests/performance/lighthouse/pages.<feature>.ts` 是否已登记；缺失项在交付物里标记 "需在 automation 阶段登记"
- 后端 endpoint 默认进入 HTTPRunner rt 监控（≤ 700ms），无需在设计阶段单独建议；豁免类型（长轮询、SSE、文件下载）需在 case 设计中显式注明

软约束——reviewer agent 在 `qa-design-review` 阶段会扫这两点；本步漏掉会被指出但不阻塞当前 case-design 节点完成。

## 完成标准

仅当以下条件全部满足时，本 skill 才能视为完成：

### 流程层（5 步硬流程产出物）

- 已产出 `tests/qa/functional/<domain>/00-main-flows.md`（Step 1 PRD 主流程清单）
- 已产出 `tests/qa/functional/<domain>/00-prd-coverage.md`（Step 4 PRD 逐句追溯矩阵），无 `gap` 未登记
- 每条 main-flows 都能在 functional 文件 `### 1. 端到端主流程` section 找到对应 E2E case（Step 1 与 Step 2 一一对应）
- 每份 `01-<module>.md` 含 4 个 H3 section（详见上文"文件内 4 个 H3 section 结构"）

### 内容层（每条 case 质量）

- 已检查 PRD、设计稿 / 设计文档和历史知识库输入
- 已检查相关历史 `tests/qa/functional/` 文件，并明确当前需求点的既有覆盖情况
- 已定位并复用现有 functional 用例基线，或明确说明为什么必须新建 / 重组
- 已完成 `Keep / Update / Add` 分类
- 已产出功能测试用例（4 层 AC + ≥ 2 失败前提，E2E case 额外满足 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1 E2E 强化要求）
- 已产出风险和不覆盖项
- 每条功能测试用例都已补充建议执行归属
- 已对照性能监控覆盖小节列出本 feature 的页面清单与 lighthouse 登记差集
- 未提前产出接口测试用例或自动化映射
- 输出内容已准备好供用户 review

功能测试文档更新完成后，运行：

- `scripts/qa.sh complete <feature> case-design --artifact <path> [...]`

> 本项目增强：`complete case-design` 成功后会**自动生成一份合并 HTML 用例**（`scripts/gen-cases-report.py <feature>` → `tests/qa/reports/<feature>/<feature>-cases-review.html`）交用户 review，无需手动触发。生成失败只告警、不阻断门禁。

## 禁止事项

执行本 skill 时，不要做以下事情：

- 不要把接口测试用例写进 `tests/qa/functional/`
- 不要把自动化映射写进 `tests/qa/functional/`
- 不要提前生成 Playwright / HTTPRunner 方案细节
- 不要忽略已有 US 的 functional 用例基线
- 不要无理由新建平行文档
- 不要把 `Manual` 作为默认归属（详见上文"反模式"）
- 不要在输入明显缺失时仍假装覆盖充分
- 不要跳过风险和不覆盖项
- **不要跳过 5 步硬流程的任意一步**（详见上文"设计流程"反模式段）
- **不要颠倒 4 个 H3 section 顺序**（section 顺序 = 读者认知顺序，不允许调换）
- **不要把 "design 待定" 当作不写 case 的理由**（应写 skeleton + `设计输入：xxx` 标注）
- **不要把 E2E composite case 写成 atomic case 的串联**（详见 [`../../references/core/assertion-strength.md`](../../references/core/assertion-strength.md) §1 E2E 强化要求）

## 与其他 sub-skill 的边界

- `qa-gap-analysis`
  负责在测试设计前识别 PRD、设计和知识库之间的差异、模糊点和历史风险

- `qa-design-review`
  负责 review 本阶段产出的功能测试用例、风险和不覆盖项

- `qa-execution-design`
  负责开发完成后，基于已 review 的功能测试用例补接口测试用例、字段覆盖矩阵、自动化映射和执行清单

- `qa-automation`
  负责把已 review 的执行设计结果转成 Playwright 和 HTTPRunner

- `qa-execution`
  负责执行自动化

- `qa-report`
  负责测试报告和发布结论
