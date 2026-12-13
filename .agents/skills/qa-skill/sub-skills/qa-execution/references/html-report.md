# 可视化 HTML 测试报告 — result.md 数据契约与发布流程

本文是 Step 04（qa-execution full）可视化 HTML 报告的**单一事实源**。step prompt 只保留指针，格式与规则以本文为准；冲突时本文优先。

## 1. 渲染管线（不可绕过）

```
result.md（按 §3 契约写全） + tests/e2e/test-results/**/test-failed-*.png
        │
        ▼  python3 scripts/qa-html-report.py <feature> --date <YYYY-MM-DD>
单文件 HTML（截图 base64 内嵌、点击放大）
        │
        ▼  发布到你自己的托管位置（§5）
可访问 URL → 回写 result.md 顶部"可视化报告"一行
```

- **唯一渲染路径是 `scripts/qa-html-report.py`，禁止手搓 HTML**——手搓导致各轮结构漂移、截图时有时无（历史教训：一轮 2.3MB 带截图、下一轮 22KB 没截图）。
- 报告由 result.md **确定性派生**：报告缺模块 = result.md 缺小节，回去补 result.md，不改 HTML。
- **内容指纹绑定**：生成器把 result.md 的 sha256 指纹（归一化口径：剔除可视化报告回链行 / 上传 URL / UPLOAD_BLOCKED 标记后哈希）嵌入 HTML 的 `qa-source-sha256` meta；[CLOSE-GATE-12] 重算比对，**生成报告之后再改 result.md 任何实质内容都必须重新生成**（回写 URL 行除外，已在归一化中豁免）。
- 入口：`python3 scripts/qa-html-report.py --feature <feature> [--date YYYY-MM-DD]`（`python3 scripts/qa-html-report.py --help` 看全部参数）。

## 2. 报告模块 ↔ result.md 小节映射

| 报告模块（按正文顺序） | result.md 数据源 | 对账规则（生成器自动校验） |
| --- | --- | --- |
| KPI 三卡（执行总数+耗时 / 通过率+Pass·Fail·Skip / Lighthouse） | `## 测试执行结果` 表（PW/HR/LH 三行） | — |
| 🔍 本轮关键发现（彩色 alert，同类合并） | `## 本轮关键发现` | — |
| 📋 执行概览（信息网格 + 结论徽章） | 顶部 meta bullets + `## 执行环境` | — |
| 🎯 通过率按优先级聚合（条形图 + 汇总表） | `## 通过率按优先级聚合` | 数据口径框自动交叉说明 case 维度 vs 执行条数 |
| 💡 Lighthouse Web Vitals 详情 | `## §Lighthouse 性能监控` 表 | — |
| ⏱ 接口自动化响应耗时 | `## §HTTPRunner Response Time` 的 `### rt 超阈接口清单` | 行数 = 声明的 rt 断言 fail 数，且 ≤ HR failed 总数 |
| ❌ 失败详情（按 spec 分组 + 逐行截图） | `## 失败详情` | 总行数 = PW failed 数 |
| ❌ 接口自动化失败详情（按类别分组） | `## 接口自动化失败详情` | 总行数 = HR failed 数 − rt 超阈条数 |
| ⏭ Skip 详情（按功能模块分组） | `## Skip 详情` | 各模块合计 = PW skipped 数 |

**任一对账不一致，报告渲染橙色"条数对账不一致"警告——出现该警告视为 Step 04 未完成**（close-gate `[CLOSE-GATE-12]` 会机械拦截）。

**不渲染进 HTML 但仍是 result.md 必备小节**：`## 本轮变更`（留档）、`## 测试执行结果`（KPI 数据源）、`## 失败摘要`（Step 05/06 根因分类消费）、`## 未执行说明`（close-gate 未执行说明义务）。

## 3. 各小节写作契约

骨架直接复制 [`../templates/result-template.md`](../templates/result-template.md) 填空，从源头避免漏小节。

### 3.1 `## 本轮关键发现`

```markdown
## 本轮关键发现

- [bug] <一句话标题>：<端到端业务语言描述——用户做了什么、看到什么、对商家意味着什么>（<spec/Case ID>）
- [risk] <标题>：<风险描述，如性能门禁未过对体验的影响>
- [fixed] <标题>：<本轮已修复项的用户可见效果>
- [info] <标题>：<需要说明但非产品问题的事项，如数据漂移>
```

- tag 映射：`[bug]`=红卡（重点 Bug）、`[risk]`=橙卡（风险）、`[fixed]`=绿卡（已修复）、`[info]`=蓝卡（说明）；同 tag 多条自动合并进同一张卡并带计数。
- **描述必须用端到端人话**（与 design-check 人话规则同源）：写"商家直接输入订单号数字搜不到订单"，不写"locator not visible / waitForRequest 超时"；研发术语只允许放在句末括号里做定位。
- 重点 bug 全部来自本轮失败摘要的 `bug_sentinel` / `assertion_failure`，不要漏真 bug、也不要把 test_infra 抖动写成产品 bug（catalog 真值裁判，见 catalog-management.md §0）。

### 3.2 `## 通过率按优先级聚合`

```markdown
## 通过率按优先级聚合

| 优先级 | 总数 | passed | failed | skipped |
| --- | --- | --- | --- | --- |
| P0 | <n> | <n> | <n> | <n> |
| P1 | <n> | <n> | <n> | <n> |
| P2 | <n> | <n> | <n> | <n> |
```

- 合计行与两种通过率（按可执行 / 按总数）由生成器自动计算，不用手写。
- **必须用本轮执行结果按 catalog case 维度聚合**（每个有优先级标记的 case 取本轮 PW/HR 结果归并），不得引用历史轮次数字。
- case 维度总数与 KPI 执行条数**允许不相等**（一个 case 对应多条执行、未标优先级的执行不计入）；生成器在数据口径框自动交叉说明，但前提是两边来自同一轮。

### 3.3 `## 失败详情`（端到端页面测试）

按 spec 分组，每个 spec 一个 `###` 子节 + 6 列表：

```markdown
## 失败详情

### order-list-search.spec.ts

| P | Case ID | 模块 | 用例标题 | 不通过的预期 | 文件:行 |
| --- | --- | --- | --- | --- | --- |
| P0 | TC-OSR-016 | Order List / Search | 裸订单号搜索命中目标订单 | 在搜索框输入订单号数字 1259（不带 #），预期列表命中这条订单，实际显示 0 条结果 | `live/order-list-search.spec.ts:88` |
```

- **逐条覆盖本轮全部端到端失败**：总行数 = `## 测试执行结果` 里 Playwright 的 failed 数（19 failed 就要 19 行）。
- **`不通过的预期` 用端到端用户操作语言**："用户做了什么 → 预期看到什么 → 实际看到什么"；禁止原始断言文案（原始断言留在 `## 失败摘要` 给 Step 05）。
- **每条失败必须有截图**：生成器按 Case ID 匹配 `test-results/` 目录名内嵌缩略图；用例标题带 Case ID 即可保证可匹配。报告里出现"无截图"占位 = 匹配失败，回查 test-results 是否保留、标题是否带 Case ID（close-gate 会拦"无截图"占位）。

### 3.4 `## 接口自动化失败详情`（HTTPRunner）

按失败类别分组（测试数据漂移 / catalog 真值漂移 / 真断言失败……），每类一个 `###` 子节 + 5 列表：

```markdown
## 接口自动化失败详情

### 测试数据漂移（8 条）

| 接口 | YAML step | 失败断言 | 期望 vs 实际 | 判断 |
| --- | --- | --- | --- | --- |
| `POST /aos-bff/graphql · order(id){milestones}` | `order-detail-milestones.yaml · 里程碑校验` | `milestones.firstShippedAt` | 期望 None，实际 2026-05-07T07:49:21Z | 订单在上游被重新发货，测试基线过期；接口返回本身正确 |
```

- 接口列写明 method + 路径 + GraphQL operation/字段，不得只写 step 名。
- `判断` 列用端到端人话——是不是产品问题要一眼能看出。
- **rt 超阈条目不进此表**（由"接口自动化响应耗时"模块单独展示）；**总行数 = HR failed 数 − rt 超阈条数**。

### 3.5 `### rt 超阈接口清单`（`## §HTTPRunner Response Time` 内）

```markdown
### rt 超阈接口清单

| 接口 | 说明 | YAML step | 实测 | 阈值 |
| --- | --- | --- | --- | --- |
| `POST /aos-bff/graphql · orders(first:50)` | 订单列表首屏查询 | `order-list-core.yaml · 列表首屏拉取` | 1377ms | 700ms |
```

- 所有 rt 断言 FAIL 的 step 都要出现（行数 = rt fail 数）；`超出` 列生成器自动算。
- 本轮无超阈时写"本轮无 rt 超阈接口"。

### 3.6 `## Skip 详情`

按功能模块分组，**不逐条罗列**——说清楚哪些功能这轮没测、为什么、什么条件下恢复：

```markdown
## Skip 详情

| 功能模块 | Skip 数 | 端到端说明 |
| --- | --- | --- |
| 订单编辑（Order Edit） | 28 | 编辑订单的整套操作暂时没法验证——后端编辑接口还没上线，页面入口是灰的；接口上线后自动恢复执行 |
```

各模块合计 = PW skipped 数；合计行不用手写。

## 4. 生成报告

```bash
python3 scripts/qa-html-report.py <feature_slug> --date <YYYY-MM-DD>
# 省略 --date 默认今天；产物写到 result.md 同目录：
#   .../steps/04-qa-execution-full/<feature_slug>-full-qa-report-<date>.html
```

- **先把 result.md 按 §3 写全再生成**，否则 KPI 卡 / alert 区 / 各模块缺值。
- 截图自动取 `tests/e2e/test-results/**/test-failed-*.png`；Lighthouse 会清空 `test-results/`，须先备份截图再恢复（或先生成报告再跑 Lighthouse 后重生成）。
- 非默认截图目录用 `--results-dir <path>`；确认无失败截图加 `--no-screenshots`。

## 5. 发布（生成后立即执行）

本 kit **不绑定任何发布服务**。把生成好的 HTML 传到你能提供 URL 的任意位置即可：

| 方式 | 做法 |
|---|---|
| 静态托管 / 对象存储 | `aws s3 cp`、`gsutil cp`、OSS、GitHub Pages … 取回可访问 URL |
| 制品服务器 / 内部文件服务 | 用你们现成的 CLI（如 `your-cli upload --file …`） |
| 团队 wiki / 文档系统 | 上传附件后取其直链 |
| 暂不发布 | 在 result.md 写 `UPLOAD_BLOCKED: <原因>`（`QA_REPORT_UPLOAD=required` 时不被接受） |

发布规则（close-gate 按此对账）：

- 回写进 result.md 的 URL 必须匹配 `QA_REPORT_URL_RE`（默认任意 `https?://…*.html`）；
- **URL 文件名必须与本地产物同名**（`<feature_slug>-full-qa-report-<date>.html`），否则视为旧轮链接被 [CLOSE-GATE-12] 拦截；
- 复跑同一天请覆盖同一链接，不要产生第二个文件名；
- 发布后 `curl -s -o /dev/null -w "%{http_code}" <url>` 验证 200。

在 `qa.env` 里配置：

```bash
# required: 必须发布；optional: 默认，可写 UPLOAD_BLOCKED 留痕；off: 完全跳过该层校验
QA_REPORT_UPLOAD=optional
QA_REPORT_URL_RE='https?://\S+\.html'
```

## 6. 完成自检（与 close-gate `[CLOSE-GATE-12]` 对应）

- [ ] result.md 含 §3 全部小节（grep 信号见 step prompt 的 grep 自检命令）
- [ ] HTML 已由生成器产出，落在 step 目录、命名 `<feature>-full-qa-report-<date>.html`
- [ ] 报告无橙色"条数对账不一致"警告（三处对账全过）
- [ ] 报告无"无截图"占位（每条端到端失败都匹配到截图）
- [ ] 已发布并 curl 验证 200，URL 回写 result.md（或 `UPLOAD_BLOCKED: <原因>` 留痕）
