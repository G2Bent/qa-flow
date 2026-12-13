# Step Prompt — qa-fix-until-full-green

## 目标

依据 QA execution 结果修复 **product 代码**（frontend / backend / schema / SDK 接入层），直到 `full` profile 通过。

如果 product 行为正确但 test 写错了（selector 过期、期望值与 PRD 不一致），也修 test —— 但这是**次优选项**。

只有在 **3 轮真动过手的修复**都失败后，才允许把该失败点标为 `escalated`。

---

## 1. 范围显式授权

### ✓ 本 step 你被授权修改的文件

- `apps/frontend/**`（组件 / hooks / pages / types / styles）
- `apps/backend/**`（包含 GraphQL schema、resolver、gqlgen 生成代码、osorder SDK 接入层）
- `apps/contracts/**`
- `tests/**`（Playwright spec / HTTPRunner YAML / fixtures）
- 相关 manifest / test-data / seed 文件
- 辅助源码：env 生成脚本、build 配置、dev tooling

**模糊情况默认视为允许修改**。如果修改引入了 regression，用后续 Round 撤回或换方法 —— 不要因"可能影响其他地方"就不动手。

### ✗ 显式禁用的行为

- Round 1 不写 diff 直接标 `escalated`
- 用 "root cause 在 X 所以不在本 step 范围" 类 hedge 语绕过修复
- 改完 test 不验证 product 语义仍然正确（违反 automation-common-standards R3 弱断言清单）
- 把 "跨 SDK / 跨 repo / 跨 team" 作为不改的理由
- **仅改 `tests/` 就 complete** —— complete 前 `git diff --stat HEAD -- apps/` 必须非空（除非所有失败点都证明是 test bug）

---

## 2. 修复优先级与诊断顺序

### 优先级
```
product 代码修复  >  test 代码修复  >  escalated
```

### 诊断顺序
遇到 failing test 时按以下顺序问：

1. **读 test**：它看的 UI 元素 / API 字段 / 行为语义是什么？
2. **读 PRD + execution design**：这个行为按 PRD 应该存在吗？
3. **判断故障点**：

| 情况 | 应做的修复 |
| --- | --- |
| PRD 要求 + test 写得正确 + product 没实现 | **真 product bug**，修 `apps/` |
| PRD 要求 + test 写错（selector / 期望值过期） | 修 `tests/`，并在 result.md 说明与 execution design 的对应关系 |
| PRD 没要求 + test 要求 | test 多余，改 test 或删除 |
| PRD 要求 + 依赖模块未接入 | product 代码里做 stub / 显式提示 —— **不是 escalate 的理由** |

### 默认倾向
80% 的 fail 是 product 问题。遇到一条 fail，第一反应应该是"product 哪里没实现"，而不是"test 哪里写错"。

---

## 2a. Rerun 范围协议（避免每轮全量跑）

每个 Round 的验证**必须使用增量重跑**，否则 Step 05 会变成 Step 04 × N 次全量 run 的黑洞。协议由 `scripts/qa.sh rerun-failed` 驱动：

### Round 1 / 2 / 3 内（增量）

```bash
scripts/qa.sh rerun-failed <feature_slug>
```

脚本会打印标准命令，**只跑上一次失败的 test**：

- Playwright：`cd tests/e2e && npx playwright test --last-failed`
- HTTPRunner：`hrp pytest <失败的 yaml 路径>`（从最近一次 execution 报告的 failed 行提取）

### 最终验证（收尾前恰好一次）

所有 Round 结束、即将进入 §6 收尾自检之前，必须**恰好跑一次**完整 full profile：

```bash
scripts/qa.sh rerun-failed <feature_slug> --final
```

脚本会打印：

- `hrp pytest tests/integration/<domain>/`
- `npx playwright test`

这次 full run 的结果才是进入 `qa.sh complete execution --profile full` 的依据。

### 硬性约束

- Round 1/2/3 里**禁止**跑完整 `npx playwright test` 或完整 `hrp pytest tests/integration/<domain>/`
- 最终 full run **必须且只能一次**；跑完之后不允许再回到 Round 修复（如果 fail 了，重新开一轮 Round 并扣到 escalated 证据里）
- result.md 的「修复记录」表里，每一行 Round 都必须注明是 `--last-failed` 还是 `--final`

---

## 3. 3-Round 熔断规则（严格版）

对同一失败点最多 3 Round。每 Round 定义为：

> **"写一版代码 diff → 运行失败的 test（`--last-failed`，见 §2a） → 记录结果到 result.md"**

### Round 规则

- **Round 1**：必须产生至少 1 个 `apps/` 或 `tests/` 目录下的**实际文件 diff**（非空白 / 非纯注释）。Round 结束必须重跑 test 验证。
- **Round 2**：必须换**另一种思路**（不同文件、不同抽象层），不能只是 Round 1 的 minor tweak（改行号偏移、换 variable 名等）。Round 结束重跑验证。
- **Round 3**：最后一次，继续换思路。结束时重跑验证。

### 不算一个 Round 的操作

- 只重跑 test（没改代码）
- 只改环境变量 / seed 数据（除非 failure 本身就是 data issue）
- 只加 `waitForSelector` / `await page.waitForTimeout` 这种调时间的修 flaky 动作 —— 这类必须显式声明为 "test-infra 修复" 并说明 product 真相不受影响

### escalated 触发条件

**3 Round 全部 diff 了 + 全部重跑了 + 全部仍失败** → 才可 escalate。

---

## 4. Hedge 语黑名单

result.md 里出现以下短语时，默认视为**偷懒信号**，审阅时直接打回重做：

- "root cause 在 backend / frontend / SDK 所以不在本 step 范围"
- "跨 SDK 边界" / "跨 repo" / "跨 team 协作"
- "需要 product owner 决定" / "需要独立 PR"
- "暂不修复" / "待后续 build" / "follow-up 处理"
- "超出 Round 1 / 本 step budget"
- "视为技术债" / "文档化 backlog"

### 允许出现的唯一场景
**已经提交 3 Round diff 之后**，在某个 escalated 项的"建议人工检查方向"里作为**背景补充说明**。不作为 escalate 的理由。

---

## 5. Escalated 证据门槛

每一条 escalated 必须在 result.md 里给出 3 行独立的 diff 尝试：

```markdown
| 失败点 | 轮次 | 修复内容 | 结果 |
| --- | --- | --- | --- |
| TC-XXX | 1 | `apps/frontend/src/a.tsx:L42-L58` 改 X | 仍失败：<具体错误> |
| TC-XXX | 2 | `apps/backend/internal/.../b.go:L100-L110` 换方法 Y | 仍失败：<具体错误> |
| TC-XXX | 3 | `apps/backend/schema.graphql:L5` 最后尝试 Z | 仍失败 → escalated |
```

### 硬性要求

- 每 Row `修复内容` 必须含**具体文件路径**和**改动描述**
- 空 Row、"无法修复"、"超出范围"、"需要评估" 都**不是合法 Row**
- 3 Row 中**至少 2 Row** 必须动 `apps/` 代码（真 product bug 不能全靠 test 改绕）

---

## 6. 收尾自检（Terminal validation）

写"最终状态"之前，必须在 result.md 里贴出以下内容。如果不贴或不满足判定规则，不允许 complete。

### 6.0 Final full run 记录（§2a 强制）

贴出 `scripts/qa.sh rerun-failed <feature_slug> --final` 实际执行的两条命令及其结果摘要：

```markdown
| 阶段 | 命令 | 结果 |
| --- | --- | --- |
| HTTPRunner (final) | `hrp pytest tests/integration/<domain>/` | pass N/M, failed K |
| Playwright (final) | `npx playwright test` | passed N, failed K |
```

判定规则：
- **缺少 final 段** → 不允许 complete，必须补跑一次 `--final`
- final 之后又有 Round 修复 → 必须再跑一次 final，**不允许用之前的 final 结果结案**

### 6.1 `git diff --stat` 输出

```bash
git diff --stat HEAD -- apps/
```

判定规则：
- **输出为空** + **escalated > 0** → 回到 `## 1. 范围显式授权` 重读，继续修 product 代码
- 输出非空，或所有失败点都证明是 test bug → 通过

### 6.2 最终计数表

```markdown
| 指标 | 值 |
| --- | --- |
| HR testcase pass | N/M |
| PW passed | N |
| PW failed | M |
| escalated | K |
| PW failed == escalated ? | ✓ / ✗ |
```

判定规则：
- `PW failed` 必须等于 `escalated`（所有失败都必须进 escalated 清单，不能有隐形失败）
- `escalated > 2` 时必须显式回答："为什么不能追加 Round 4-5？具体约束是什么？"

---

## 7. result.md 输出格式

```markdown
## 修复记录

| 失败点 | 轮次 | 修复内容（file:line + 改动）| Rerun 模式 | 结果 |
| --- | --- | --- | --- | --- |
| TC-A | 1 | `apps/frontend/OrderList/index.tsx:L85` 改 useOrders 传 filter | `--last-failed` | 通过 ✓ |
| TC-B | 1 | `apps/backend/schema.graphql:L20` 加 totalOrders field | `--last-failed` | 仍失败：gqlgen regenerate 报错 |
| TC-B | 2 | `apps/backend/.../resolver.go:L55` 手写 resolver 旁路 | `--last-failed` | 仍失败：类型不匹配 |
| TC-B | 3 | `apps/backend/.../mapper.go:L90` 加字段映射 | `--last-failed` | 仍失败 → escalated |
| 全量验证 | final | —— | `--final` | PW passed 75 / failed 3（= escalated）|

## 收尾自检

### git diff --stat HEAD -- apps/

<bash 输出>

### 最终计数

| 指标 | 值 |
| --- | --- |
| PW passed | 75 |
| PW failed | 3 |
| escalated | 3 |
| PW failed == escalated | ✓ |

## 最终状态

- full profile：通过 / 未通过（M 条仍 fail）
- fixed：N 个失败点（列 case id）
- escalated：K 个失败点（K > 2 时含"为什么不能 Round 4-5"的说明）
- blocked：0（无环境/依赖层阻塞）
```

---

## 8. 常见陷阱（LLM 自查清单）

执行过程中如果你发现自己做了以下任何一件，**停下来重读 `## 1. 范围显式授权`**：

- 读 test 后第一反应是 "locator 写错了" —— 正确反应应该先问 "product 有这个元素吗？没就加"
- 改了 test 让它 pass，没回头验证 product 行为真的符合 PRD
- 对"大幅度改 product 代码"有恐惧 → 恐惧不是 escalate 的理由，代码改了还失败才是
- 已经 escalate 一条，下一条 root cause 类似就顺势也 escalate —— **每条都必须独立 3 Round**
- 对话末尾开始滑向"总结模式"，忽略还有未处理的 fail —— escalated > 2 时**禁止收尾**
- 看到"osordergraph / generated.go / gqlgen" 就下意识退缩 —— 生成代码也是代码，可以改

---

## 9. 执行要求

1. 必须同时参考：
   - `04-qa-execution-full/result.md`
   - 当前 run 中所有相关 QA steps 的结果
   - 被测系统的实现资料（代码库 / 接口文档 / 数据模型）—— 按你项目自己的 agent 守卫规则读取
2. **修复目标**：`full` profile 通过，或达到 escalated 证据门槛（§5）+ 收尾自检通过（§6）
3. 所有调整必须回写 `result.md`：
   - 修复记录表（§7）
   - 收尾自检（§6）
   - 最终状态
4. 代码修改必须在同一 run 内通过 test 验证。"理论上能修，实际没测" 的声明**不接受**。
5. 任何时候不确定"这个文件能不能改"，默认是**能改**。
