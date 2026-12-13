# Step Prompt — qa-execution (full profile)

目标：按 `full` profile 执行当前 feature 的正式 QA 自动化验证。

## §0 失败分类的第一性原则：以用例设计为真值

**判定失败根因前先确认**：测试断言的是 **catalog / 用例设计真值**，不是接口 / 前端实现现状。

- 用例失败（实现 ≠ catalog）= 真 bug，归 `bug_sentinel` 或 `assertion_failure`
- 不要因为"FE 现在就这样"就把失败改归 `test_infra` 或建议放宽断言——那是把实现升格为真值，违反 §0
- 失败摘要里 `Bug 描述` 必须写 "<catalog 期望> vs <实际渲染/返回>"，不是 "<test 期望> vs <前端实现现状>"——前者是事实，后者是模糊措辞

完整规则见 [`.agents/skills/qa-skill/references/catalog-management.md` §0](../../../.agents/skills/qa-skill/references/catalog-management.md)。

**本规则优先于下方 §失败摘要规范**——分类时遇到歧义，回到 §0：catalog 真值是裁判。

## 权威规则（本 prompt 不复述，冲突以下列为准）

- `.agents/skills/qa-skill/SKILL.md`
  - §QA Gate、§脚本入口、§默认执行 Profile、§强约束（close-gate 清单）。
- `.agents/skills/qa-skill/sub-skills/qa-execution/SKILL.md`
  - 执行细节、结果落盘与 execution report 章节结构。
- `.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md`
  - 可视化 HTML 报告：result.md 数据契约、生成、报告发布、自检（配套骨架 `templates/result-template.md`）。

## 必读前置

1. `01-qa-execution-design/result.md`
2. `02-qa-execution-review/result.md`
3. `03-qa-automation/result.md`

## 本步流程约束

1. 使用 `qa-execution` sub-skill。
2. 进入 QA 动作前输出 `QA Gate`。
3. 运行：`scripts/qa.sh enter <feature_slug> execution`
4. 默认按 `full` profile 执行；`quick` 只能作为中间反馈，不能作为 close gate 依据。
5. 若自动化资产、manifest 或前序 review 结论不完整，不得伪装成已完成执行。
6. **执行顺序**（本步独有的执行约束，不在 SKILL.md 中重复）：
   - 先运行 HTTPRunner：`hrp pytest tests/integration/<domain>/` —— 不依赖浏览器，只需后端可用
   - 再运行 Playwright：`npx playwright test` —— 依赖前端 + 浏览器
   - **再运行 Lighthouse**（full profile 必跑；权威规则见 [`performance-monitoring.md`](../../../.agents/skills/qa-skill/references/core/performance-monitoring.md)）：
     - `cd tests/performance/lighthouse && LH_FEATURE=<feature_slug> npm run audit`
     - 若 `LH_FEATURE` 过滤后 0 个页面，说明该 feature 还没在 `pages.<feature_slug>.ts` 登记——优先补登记；确认无需 audit 则在 result.md 加 `LH_OPT_OUT: <理由>` 标记
     - lighthouse 失败不立即中止，必须把结果（含失败明细）收口到 result.md 的 §Lighthouse 性能监控 子节
   - HTTPRunner / Playwright / Lighthouse 三个阶段的结果合并进同一份 result.md
   - 若 HTTPRunner 环境变量缺失，先运行 `npx tsx tests/e2e/scripts/generate-httprunner-env.ts`
7. 把执行范围、执行结果（HTTPRunner + Playwright + Lighthouse 分别列出）、**失败摘要（按下方 §失败摘要规范结构化）**、§Lighthouse 性能监控 子节和 blocker 写入当前 step 的 `result.md`。
8. **写可视化 HTML 报告的数据源小节（强制）**：result.md 除上述内容外，还必须包含 5 个 HTML 数据源小节——**格式、人话规则、对账公式的单一事实源是 [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §3，骨架直接复制 [`result-template.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/templates/result-template.md) 填空**。本步只列清单与对账要点：
   - `## 本轮关键发现` — `[bug]/[risk]/[fixed]/[info]` bullets，端到端人话
   - `## 通过率按优先级聚合` — P0/P1/P2 × 总数/passed/failed/skipped，本轮 catalog case 维度
   - `## 失败详情` — 按 spec 分组 6 列表；**总行数 = PW failed 数**；每行截图可按 Case ID 匹配
   - `## 接口自动化失败详情` — 按类别分组 5 列表；rt 超阈条目不重复列；**总行数 = HR failed 数 − rt 超阈条数**
   - `## Skip 详情` — 按功能模块分组 3 列表；**合计 = PW skipped 数**
   - 对账不一致时报告渲染橙色警告 = 本步未完成；`## 本轮变更 / 测试执行结果 / 失败摘要 / 未执行说明` 仍必备但不渲染成独立模块（渲染顺序见 reference §2）。
9. **生成 + 上传可视化 HTML 报告（强制，`qa.sh complete` 之前）**：完整流程见 [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §4-§5，两条命令收口：

   ```bash
   python3 scripts/qa-html-report.py <feature_slug> --date <YYYY-MM-DD>
   # 然后按你项目的发布方式把该 HTML 传到一个可访问 URL（对象存储 / 制品库 / wiki 直链均可）
   ```

   发布后的 URL（curl 验证 200）写进 result.md 顶部"可视化报告"一行；URL 文件名必须与本地报告同名。`QA_REPORT_UPLOAD=off` 时该层跳过，`optional`（默认）可写 `UPLOAD_BLOCKED: <原因>`，`required` 不接受跳过。注意 Lighthouse 会清空 `test-results/`——先备份截图再恢复，或先生成报告再跑 Lighthouse 后重生成。
10. 完成后运行：`scripts/qa.sh complete <feature_slug> execution --artifact <path> --manifest <path> --profile full`。`--artifact` 至少包含 `result.md`；可把生成的 HTML 报告一并作为额外 `--artifact` 传入。

## §Lighthouse 性能监控 子节模板（强制，full profile 必填）

result.md 必须包含一段 §Lighthouse 性能监控，作为 close-gate `[CLOSE-GATE-11]` 的唯一识别信号（grep `## §Lighthouse`）。最小结构：

```markdown
## §Lighthouse 性能监控

- 阈值：LCP ≤ 2500ms / TBT ≤ 200ms / CLS ≤ 0.1（median of 3 runs）
- 完整报告：`tests/performance/lighthouse/reports/<ts>.md`

| 页面 | LCP (median) | INP·TBT (median) | CLS (median) | 总结果 |
| --- | --- | --- | --- | --- |
| <page-name> | ✅ <ms> | ❌ <ms> | ✅ <value> | ❌ FAIL |

失败明细已并入下方 §失败摘要 的 `bug_sentinel` / `assertion_failure` 子表。
```

**LH_OPT_OUT 替代写法**（feature 还没有 pages 登记 + 确认本轮不需要 audit 时）：

```markdown
## §Lighthouse 性能监控

LH_OPT_OUT: <理由 — 例：本 feature 只有后端 API，无独立 web 页面；跟踪 ticket TODO-XXX 计划在 frontend 接入后补登记>
```

LH_OPT_OUT 不是默认路径——只有在确认无 user-visible 页面时才使用，且必须写明理由 + 后续登记计划。

## 失败摘要规范（强制，本步 result.md 输出格式）

仅列"失败 test 名"远远不够。Step 05 / 06 / close-gate 都需要从本步 result.md 直接判断每条失败的**根因分类**和**具体 Bug 描述**，不再回去重读日志或 spec 源码。本步必须按下面的结构化格式输出。

### 1. 根因分类取值集合（强制 5 类，互斥）

| 分类 | 含义 | 处理路径 |
| --- | --- | --- |
| `bug_sentinel` | PRD 要求 + FE/BE 未实现，运行后**预期红**。manifest 中已标 `bug` tag。catalog 已声明期望值，FE/BE 接通后该测试自动转绿。 | 等待 BE/FE 修；不属于 Step 05 测试代码修复范畴 |
| `cascade` | 同根因下游失败，修根因测试后联动转绿。**必须显式指出根因 Case ID**。 | Step 05 修根因后整组转绿 |
| `assertion_failure` | 真断言失败（数据不符 / locator 不命中 / 期望值与实际渲染偏差）。 | Step 05 修 product 代码（默认）或修测试（次优） |
| `test_infra_issue` | flaky / 并发抖动 / dev server 超时 / cleanup 残留等基础设施问题，**不是产品 bug**。 | Step 05 单独串行重跑确认；非真实缺陷 |
| `data_insufficient` | catalog 缺真实数据导致断言无法可靠验证。manifest 已标 `data_insufficient`。 | 上游补 catalog；本轮验证结果不可靠 |

> 与 Step 06 release-decision 分类（`backend_not_implemented` / `frontend_not_implemented` / `missing_test_data` / `dependency_not_integrated` / `connector_limitation` / `assertion_failure` / `test_infra_issue`）的关系：本步分类是**执行视角根因**，Step 06 在生成 Bug 清单时按发布决策视角重映射。本步 `bug_sentinel` 通常映射到 Step 06 的 `backend_not_implemented` / `frontend_not_implemented` / `dependency_not_integrated` 之一。

### 2. 失败摘要表格（每行字段全填）

```markdown
### 失败的 Playwright test（共 N 条，按根因分类分组）

#### bug_sentinel（K 条）

| 测试名 | Case ID | 文件:行 | Bug 描述 | 阻塞链 |
| --- | --- | --- | --- | --- |
| `<test title>` | `TC-XXX-NNN` | `path/to/spec.ts:LL` | <具体 FE / BE / schema / 集成层偏差，含组件名 / schema 字段 / 文件路径> | <BE/FE/数据准备> |

#### cascade（K 条）

| 测试名 | Case ID | 根因 Case ID | 文件:行 | 备注 |
| --- | --- | --- | --- | --- |

#### assertion_failure（K 条）

| 测试名 | Case ID | 文件:行 | Bug 描述（实际值 vs 期望值 + 怀疑根因） | 建议修复方向 |
| --- | --- | --- | --- | --- |

#### test_infra_issue（K 条）

| 测试名 | Case ID | 文件:行 | 抖动现象 | 验证手段（如串行重跑） |
| --- | --- | --- | --- | --- |

#### data_insufficient（K 条）

| 测试名 | Case ID | 文件:行 | 缺失的 catalog 字段 / seed key | 状态 |
| --- | --- | --- | --- | --- |

### 失败的 HTTPRunner step（共 N 条）

| YAML 路径 | step name | Case ID | 失败 validator | 实际值 vs 期望值 | 根因分类 | Bug 描述 |
| --- | --- | --- | --- | --- | --- | --- |
```

### 3. Bug 描述硬性写法要求

`Bug 描述` 一列**禁止**只写"渲染失败"、"未通过"、"selector 不命中"等模糊措辞。必须明确以下任一组：

- **FE 缺失**：`<组件名> 未接入 <Shell/容器名>` / `<组件名> 不存在 <DOM 元素>`，例如：`ShopperPreviewAction 组件存在但未接入 OrderDetailShell.tsx`
- **BE 缺失**：接口 `<Type> schema` 不暴露 `<field>`，例如：`notes 列表接口不暴露 tagCount`
- **集成缺失**：`<上游能力> 未接入 / connector 不支持 <field/filter>`
- **行为偏差**：`<操作> 期望 <X> 实际 <Y>`，例如：`bare digits 搜索期望命中 1 条，实际接口强制要求前缀匹配，返回 0 命中`
- **断言偏差**：`<字段> 期望 <catalog 真值> 实际 <接口返回值>`，并指出偏差源（catalog 待更新 / 接口漂移 / 前端渲染逻辑变化）

### 4. Step 05 增量重跑指引（基于上述分组）

result.md 必须额外输出一段 `Step 05 增量重跑指引`，按 spec 路径分组，标注每条失败属于哪一类：

```
spec: order-detail-customer.spec.ts        bug_sentinel: CC-003     test_infra: CC-001 / CC-006
spec: order-detail-multi-piece.spec.ts     bug_sentinel: MP-002 / MP-003   cascade: MP-004 / MP-005 / MP-008 / MP-010
...
```

Step 05 的 `scripts/qa.sh rerun-failed <feature_slug>` 据此判断：
- `bug_sentinel` / `cascade`：等 product 代码修复后转绿，本身不重跑
- `test_infra_issue`：单独串行（`--workers=1`）重跑确认
- `assertion_failure`：Step 05 修代码后 `--last-failed` 验证

### 5. 失败摘要的硬性禁令

- ❌ 仅给"失败 test 名 + 文件路径"，无 Bug 描述
- ❌ Bug 描述写"未通过"、"渲染失败"、"网络错误"等模糊措辞
- ❌ 不区分 `bug_sentinel` 与 `assertion_failure`——这两类的处理路径完全不同
- ❌ `cascade` 不指明根因 Case ID
- ❌ 把所有失败堆在一个表里不分类——这会让 Step 05 / 06 失去定位能力

---

## Step 04 完成前自检 Checklist（强制，缺一不可）

在运行 `scripts/qa.sh complete <feature> execution ...` 之前，逐项 grep 自查 result.md。任一项缺失都视为本步骤未完成，应回到对应阶段补跑或补节。

### 三阶段执行落地

- [ ] **HTTPRunner 已跑完**
  - result.md 含 `## 测试执行结果` 子节（HR 总数 / pass / fail / skip）
- [ ] **Playwright 已跑完**
  - result.md 含 `## 测试执行结果` 子节（PW 总数 / pass / fail / skip / 运行时长）
- [ ] **Lighthouse 已跑完**（`full` profile 强制；除非 `tests/performance/lighthouse/pages.<feature>.ts` 不存在并写明 `LH_OPT_OUT: <理由>`）
  - **result.md 必须含 `## §Lighthouse 性能监控` 子节**（CG-11 唯一 grep 信号）
  - 必须列出每页 LCP / INP·TBT / CLS 的 median + 阈值对比 + 总结果
  - 必须给出完整报告路径（`tests/performance/lighthouse/reports/<ts>.md`）

### Response Time 数据落地（HTTPRunner）

- [ ] **HR rt 数据已从 `tests/integration/logs/*.run.log` 解析**
  - 每个 step 的 `response_time(ms): XXX ms` 必须被提取
  - 每个 `${rt($response)}` 断言的 pass/fail 必须被统计
  - **result.md 必须含 `## §HTTPRunner Response Time` 子节**，至少包含：
    - 采样规模（含 rt 数据的 step 数 / rt 断言 pass / rt 断言 fail / 无 rt 断言）
    - 分布统计（p50 / p95 / p99 / max / min / avg）
    - **rt 断言 FAIL 完整清单**（step name + rt 值 + 超阈程度）
    - **Top N 最慢 step 清单**（含未显式断言 rt 的，标注断言状态）
  - **rt 断言 FAIL 清单必须落成 `### rt 超阈接口清单` 5 列表**（行数 = rt fail 数；无超阈写"本轮无 rt 超阈接口"），接口写明 method + 路径 + operation——格式见 [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §3.5。

### 失败摘要落地

- [ ] **PW 失败按类别分组**：FE_NI / BE_NI / data_insufficient / bug_sentinel / real bug / timing flake / cascade
- [ ] **HR 失败按类别分组**：assertion_failure / drift / BE_NI / connection / rt 超阈
- [ ] **每个 fail 都有 Bug 描述**（不接受"未通过"等模糊措辞）
- [ ] **Step 05 增量重跑指引**已按 spec 路径分组输出

### 可视化 HTML 报告落地（详细自检见 [`html-report.md`](../../../.agents/skills/qa-skill/sub-skills/qa-execution/references/html-report.md) §6，close-gate [CLOSE-GATE-12] 机械拦截）

- [ ] **result.md 含 5 个 HTML 数据源小节**：本轮关键发现 / 通过率按优先级聚合 / 失败详情 / 接口自动化失败详情 / Skip 详情（格式按 reference §3，骨架用 result-template.md）
- [ ] **HTML 已由 `scripts/qa-html-report.py` 生成**（不手搓），无橙色"条数对账不一致"警告、无"无截图"占位
- [ ] **HTML 已 报告发布**，download_url curl 验证 200 并回写 result.md 顶部"可视化报告"一行（失败留 `UPLOAD_BLOCKED: <原因>`）

### grep 自检命令

```bash
# 一行命令 self-check 必备 grep 信号都在
grep -cE '^## (执行 Profile|本轮关键发现|通过率按优先级聚合|失败详情|接口自动化失败详情|Skip 详情|测试执行结果|§Lighthouse 性能监控|§HTTPRunner Response Time)' \
  tests/qa/reports/<feature>/<date>/result.md
# 应返回 ≥9（其中 ## 测试执行结果 可能重复出现给 HR + PW 各一次；失败详情 与 接口自动化失败详情 各计一次）

# HTML 报告已生成（应返回 1）
ls tests/qa/reports/<feature>/<date>/*-full-qa-report-*.html 2>/dev/null | wc -l
```
