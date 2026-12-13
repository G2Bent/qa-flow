# 功能用例设计标准流程（5 步硬流程）

本文件定义 `qa-case-design` 阶段产出功能测试用例的**强制执行顺序**与**强制产出物**，避免典型设计反模式（先按按钮展开 §8.x、再补"主流程"）。

> 与 [`functional-cases.md`](../design/functional-cases.md) 的关系：本文件管"**怎么排顺序、产出哪些文件**"（流程层）；`functional-cases.md` 管"**单条 case 怎么写**"（内容层）。两者互补不互替。

## §0 为什么需要这套流程

历史观察（典型反模式）：

1. 直接按页面有什么按钮 / 控件展开 §8.x（hover / active / loading / success / error 5 态） → 产出大量原子 case，但**没有一条 case 串起完整 user journey**
2. 把 "design 待定" 当作不写 case 的理由 → 风险段堆满 `待 design 终稿`，PRD 期望行为反而没断言
3. `qa-design-review` 阶段只跑自动化门禁（格式 / 黑名单 / ID 唯一）就放行 → §2 主流程是否覆盖、PRD 是否逐句追溯**没人验**
4. PRD 一次性读完后凭记忆写 case → PRD bullet 里的隐含规则被漏掉（例：动态字段回退值、跨产品影响等）

根因：把 §8.x 当主线，把 §2 主流程当附带。

修复思路：**强制流程顺序 + 强制产出物 + 双层 review**，让设计起点是"用户做什么"，不是"页面有什么按钮"。

## §1 5 步硬流程

### Step 1 — PRD 主流程清单
- **输入**：PRD §6.x、user stories
- **输出**：`tests/qa/functional/<domain>/00-main-flows.md`（schema 见 §3）
- **内容**：从 PRD 抽出"用户做 X"的流程列表，每条 1 行；不写 case 内容、只列名
- **完成标准**：PRD 每个 user-visible 子功能至少有 1 条主流程登记

### Step 2 — 每条主流程 1 条 E2E composite case
- **输入**：Step 1 清单
- **输出**：写入 `tests/qa/functional/<domain>/<module>/01-<module>.md` 的 **`### 1. 端到端主流程`** section（H3 结构见 §2）
- **内容**：用户从空白起点到持久化终点的完整 user journey 串成 1 条 case；4 层 AC 含 Layer 4 持久化必填；P0；归属 `Playwright + HTTPRunner`
- **完成标准**：Step 1 每条都有对应 E2E case；E2E case 标题以 "端到端主流程：" 开头

### Step 3 — §8.x 控件类完备性补丁
- **输入**：scope 内每个页面 / 表单 / 弹窗的**完整控件清单（inventory）**——见 [`functional-cases.md`](../design/functional-cases.md) §8.0.1。**不是**只取 Step 2 主流程触达的控件；未进入主流程的表单子区块（独立配置区 / 折叠面板 / 二级开关后才出现的子表单 / 条件渲染子选项）同样必须先列入清单再展开。
- **输出**：写入同 `01-<module>.md` 的 `### 2. 结构性存在` / `### 3. PRD delta 业务规则` / `### 4. §8.x 控件类完备性补丁` sections
- **内容**：按 [`functional-cases.md`](../design/functional-cases.md) §8.1 ~ §8.10 展开（每个 button 4-5 态、每个 input 各类输入、每个 selector 各类状态等）
- **完成标准**：§2A 控件类 checklist 全绿；控件清单 inventory 已覆盖 scope 内全部页面/表单/弹窗（含非主流程子区块）

### Step 4 — PRD 逐句追溯矩阵
- **输入**：PRD §6.x 每个 bullet（包括卡片描述内的子 bullet、表格行、列表项）
- **输出**：`tests/qa/functional/<domain>/00-prd-coverage.md`（schema 见 §4）
- **内容**：每个 PRD bullet → 覆盖的 case ID（多对多）；找不到对应的标 `gap` 或 `out-of-scope` 并登记原因
- **字段表 / 配置 schema 逐行追溯（硬规则）**：当 PRD 某节是**字段表 / 属性清单 / 配置 schema**（实体字段表、运营/配置项表等）时，**每一行（每个字段）= 一个独立 bullet，必须单独成一行追溯**——**禁止**把整张字段表聚合成一行 `字段清单 → covered`。可编辑 / 有 UI 控件的字段尤其必须逐行落到 case 或显式 `out-of-scope`；聚合行会让"表里某些字段其实没 case"被一行 `covered` 掩盖。
- **完成标准**：无 `gap` 未登记；所有 `out-of-scope` 在风险段有显式说明；字段表 / 配置 schema 已逐行（逐字段）追溯，无聚合掩盖

### §1.5 阶段责任分配（与 execution-design 的衔接契约）

5 步流程产出的功能 case 文件，在四层 AC 中填 **Layer 1/2（行为级）+ Layer 3 + Layer 4 + 失败前提（DOM 层）**。Layer 1/2 写**行为级**契约（触发哪类查询/变更 + 带什么条件 + 调用次数 + 成功与否 + 结果满足什么），**不写 wire-level**（operation 名 / `variables.*` / `data.*` / 字段路径 / 分页值）——wire-level 待开发完成后由 `qa-execution-design` 落到**独立的 field_matrix**（不回写本文件，functional md 的 Layer 1/2 永久保持行为级）。

| 文件 | qa-case-design 写什么 | qa-execution-design 写什么 |
| --- | --- | --- |
| `tests/qa/functional/<domain>/<module>/01-<module>.md` | Layer 1/2（行为级）+ Layer 3 + Layer 4 + 失败前提（DOM 层） | **不动（只读）**——wire-level 不回写本文件，落到下方独立 field_matrix 文档，按 `case_id` 关联 |
| `tests/qa/functional/<domain>/00-main-flows.md` | 全部 | 不动 |
| `tests/qa/functional/<domain>/00-prd-coverage.md` | 全部 | 不动 |
| execution design 独立文档（manifest / field matrix） | 不存在 | 全部 |

**为什么这样划分**：

- case-design 阶段输入只有 PRD + 设计稿 + 历史知识库，**没有真实实现可读**——见 [`../../SKILL.md`](../../SKILL.md) §"工作流总览"硬规则 "不要在开发前阶段提前设计接口测试和自动化映射"
- execution-design 阶段前置条件明示 "**当前功能已有真实实现可供分析**"、"**已能读取页面行为、接口结构、响应字段和数据模型**"——见 [`../../sub-skills/qa-execution-design/SKILL.md`](../../sub-skills/qa-execution-design/SKILL.md) §前置条件 5/6
- 强行在 case-design 阶段写具体接口 operation 名，等于让 QA 凭空想象 schema → 写出的 Layer 1/2 与实际实现不符，反而需要 execution-design 阶段全部推翻重写

**行为级写法（case-design 阶段合法格式）**：

```markdown
| 用例ID | ... | 预期结果 | ... |
| TC-XX-001 | ... | [Layer 1] 点击 Save 触发 1 次保存变更请求，带当前编辑的 sync 规则 [Layer 2] 保存成功、无业务错误 [Layer 3] 点击 Save 后页面顶部出现 banner `Order sync rules saved...`；... [Layer 4] 刷新页面后选中状态保持 失败前提：① banner 文案不一致 ② 刷新后回退 | ... |
```

### Step 5 — `qa-design-review` 双层验证
- **自动化层**（grep / awk 可验证）：§2B 黑名单 / 4 层 AC / ID 唯一 / 场景类型 / 表头格式 / 归属合法值
- **人工对照层**（必须手动验证）：00-main-flows.md 与 00-prd-coverage.md 存在性、Step 1 → Step 2 一一对应、PRD coverage 无未登记 gap、4 个 H3 section 完整
- **完成标准**：两层都全绿才能 Pass；任一层 fail → `Revise`

## §2 每份 functional 用例文件的 4 个 H3 Section 结构

每份 `01-<module>.md` 内部按以下 4 个 H3 section 顺序组织（**section 顺序 = 读者认知顺序，不允许颠倒**）：

```markdown
## 功能测试用例

### 1. 端到端主流程（P0，§2 主流程）
> Step 2 产物。完整 user journey，4 层 AC + Layer 4 持久化必填。
| 用例ID | ... |

### 2. 结构性存在 + 接口字段驱动展示（P0/P1，§8.10）
> 页面静态结构、表头、badge 枚举、空态、字段映射。
| 用例ID | ... |

### 3. PRD delta 业务规则（P0/P1，§8.6 + PRD-only delta）
> 高风险拦截、引用保护、跨模块约束、PRD 明示的特殊规则。
| 用例ID | ... |

### 4. §8.x 控件类完备性补丁（P1/P2，§8.1 / 8.4 / 8.5 等子状态）
> hover / active / loading / success / error 等控件子状态。
| 用例ID | ... |
```

**ID 不重编号原则**：与 [`functional-cases.md`](../design/functional-cases.md) §11 一致——case ID 在 module 缩写空间内单调续号，**与 section 无关**。Section 1 的 E2E case 可能 ID 大于 Section 4 的 atomic case（取决于新增顺序），这是允许的。IDs 是追溯键，section 是 narrative，两者职能不同。

## §3 `00-main-flows.md` Schema

```markdown
# <Domain> 主流程清单
> Step 1 产物。不写 case 内容、只列名。每条 1 行。

## 输入资料
- PRD 路径：
- 用户故事路径：

## 主流程清单

| 流程 ID | 主流程名 | PRD 节 | 涉及子模块 | E2E case ID（Step 2 填回） |
| --- | --- | --- | --- | --- |
| FLOW-XXX-001 | 用户 <动作> 完整流程 | §6.x.x | <module> | TC-XX-### |
```

- **流程 ID 格式**：`FLOW-<domain 缩写>-{NNN}`（与 case ID 区分）
- **主流程名**：动词 + 宾语 + 范围限定（如"发布带 3 个标签的笔记并验证出现在信息流"、"删除笔记后评论一并消失"）
- **PRD 节**：精确到 §x.x.x，方便 reviewer 回溯
- **涉及子模块**：1 个 module 或 cross-module
- **E2E case ID**：Step 2 完成后回填，确保 Step 1 与 Step 2 形成闭环

## §4 `00-prd-coverage.md` Schema

```markdown
# <Domain> PRD 逐句追溯矩阵
> Step 4 产物。每行 1 个 PRD bullet（含卡片描述、表格行、列表项等任何 user-visible 规则）。

## PRD 覆盖矩阵

| PRD 节 | PRD 原文 / 摘要 | 覆盖的 case ID | 状态 |
| --- | --- | --- | --- |
| §6.1.3 | 动态字段回退值（`{{note.title}}` 缺失时的兜底文案） | TC-CP-### | covered |
| §6.1.4 | 一处配置，全局影响各产品买家通知 | — | out-of-scope（跨域，由 cross-product QA 承接） |
```

**状态合法值**：
- `covered`：至少 1 条 case 直接断言了该 PRD bullet
- `partial`：仅断言了 bullet 的一部分，剩余部分有 gap
- `gap`：当前 functional 文档没有 case 覆盖（必须补，或转为 out-of-scope）
- `out-of-scope`：明确不在本轮范围（必须在 functional 文件风险段或 traceability 文档说明原因）

任何 `gap` 未登记 → `qa-design-review` 直接 `Revise`。

## §5 反模式速查（设计阶段自我检查）

- ❌ 跳过 Step 1 直接进 §8.x（症状：全部 case 是原子按钮、没有 E2E、读者看不出主流程）
- ❌ 把"design 待定"当作不写 case 的理由（症状：风险段堆满 `待 design 终稿`；正确做法：写 skeleton case + `设计输入：xxx` 标注，参见 [`functional-cases.md`](../design/functional-cases.md) §4.4 例外条款）
- ❌ qa-design-review 阶段只跑自动化门禁就 pass（症状：grep 全绿但 §2 主流程漏掉、PRD bullet 未追溯）
- ❌ 把 `Manual` 当默认归属（CRUD 类操作的 success / loading-error 应该是 `Playwright + HTTPRunner`，不是 `Manual`；`Manual` 仅用于设计稿 fidelity / 外链 / 视觉回归等真的不能自动化的场景）
- ❌ 一次性读完 PRD 后凭记忆写 case（症状：卡片描述里的子 bullet 被漏；解决：Step 4 强制逐句追溯）
- ❌ 把 case 颗粒度默认为 "1 click = 1 case"（症状：E2E 流程被切碎成多个原子 case 但拼不起来；正确：composite case 一条覆盖完整 user journey）
- ❌ E2E case 退化成 atomic case 的简单串联（Layer 1 没写整链路的**行为级序列**（依次触发哪些查询/变更 + 依赖关系）、Layer 4 没写持久化校验、失败前提 < 3 条）
- ❌ §8.x 控件展开"流程驱动"——只展开主流程触达的控件，遗漏未进入主流程的表单子区块（独立配置区 / 折叠面板 / 二级开关后才出现的子表单）；正确：按 [`functional-cases.md`](../design/functional-cases.md) §8.0.1 以"页面/表单完整控件 inventory"驱动展开
- ❌ Step 4 把 PRD 字段表 / 配置 schema 聚合成一行 `covered`（症状：表里某些可编辑字段其实没 case，被一行 `covered` 掩盖；正确：逐字段成行追溯）
- ❌ 用 `partial（归 P2/P3）` 给"当前可测、无 blocker"的子功能当挡箭牌（priority 只决定执行顺序，不决定要不要有 case；`partial` 若覆盖可测子功能，必须给补案 case ID 或非优先级的降级理由）

## §6 与其他文件的引用关系

| 关心点 | 来源 |
| --- | --- |
| 5 步流程 + 4 H3 section + 2 份元文档 schema | 本文件 |
| 每条 case 怎么写（10 列格式、§8.x 控件类） | [`../design/functional-cases.md`](../design/functional-cases.md) |
| 4 层 AC + 失败前提 + E2E case 强化要求 | [`../core/assertion-strength.md`](../core/assertion-strength.md) |
| `qa-case-design` SKILL 强制声明 | [`../../sub-skills/qa-case-design/SKILL.md`](../../sub-skills/qa-case-design/SKILL.md) |
| `qa-design-review` 双层验证 | [`../../sub-skills/qa-design-review/SKILL.md`](../../sub-skills/qa-design-review/SKILL.md) |
