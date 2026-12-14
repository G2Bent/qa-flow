# flow 通用门禁 G1–G5

> 工具：`scripts/qa-gates.py`（`audit <feature>` / `audit-all` / 供 qa.sh 调用的 `g1`..`g5`）
> **与 feature 无关**。任何需求都受同一套约束，不需要为某个需求单独写规则。

由来：2026-08 复盘发现 qa.sh 原有的所有校验都只检查「章节标题在不在」。
标题在、内容空、数字不自洽、用例没判定、标了自动化其实没脚本 —— 全部一路绿灯。
这就是漏测看不见的根因：**覆盖度靠人声明，没有一处是可验证的。**

## 门禁总览

| 门禁 | 卡什么 | 挂在哪个节点 |
| --- | --- | --- |
| **G1** 条款覆盖 | 需求文档里每个条款编号（`AC-n`/`US-n`/`FLOW-x`/`REQ-n`/`SPEC-n`）必须被至少一条用例引用 | gap-analysis、case-design |
| **G2** 空章节 | 章节存在但正文是占位符（TBD/待补/TODO）或纯空 = 不放行 | gap-analysis、case-design |
| **G3** 逐条判定 | 每条用例在报告里必须有判定（PASS/FAIL/BLOCKED/N/A），判定行应带证据信号 | execution、report |
| **G4** 数字自洽 | 报告里「共 N 条用例」必须等于 SoT 实际条数 | execution、report |
| **G5** 自动化覆盖 | 用例 md 里标了「建议执行归属 = Playwright/HTTPRunner/Pytest」的，脚本里必须真有引用 | **automation** |
| **G6** 接口证据 | 接口层归属（HTTPRunner/Pytest）的用例有判定，就必须有含 `asserted` 段的证据载荷 | execution、report |
| **G14** 压测结果 | manifest 声明 `performance` 时，每个场景一份结果 JSON，指标与阈值达标，报告含 `## 性能结果` | report（`can-close`） |

## G1 的坑（都已修）

条款正则是 `(?<![A-Za-z0-9-])(?:AC|US|FLOW|REQ|SPEC)(?:-[A-Za-z]+)*-?0*\d+\b`：

- 前置否定 `(?<![A-Za-z0-9-])` —— 否则 `TC-AC-002` 这种用例 ID 会被当成条款 `AC-002`（曾在 demo-b 误报 13 条）
- 不匹配 `§x.y` —— 那是散文里的章节引用（曾误报 7 条）
- `norm_clause()` 归一化 —— `FLOW-002` ≡ `FLOW-OPS-002`，`AC-002` ≡ `AC-2`（曾误报 3 条）

## G1 的条款词表（用真实需求验证时补的）

内置前缀只有 `AC/US/FLOW/REQ/SPEC`。**真需求不一定用这套编号** ——
有的需求用的是 `RULE-XLS-001` / `FMT-XLS-001` / `GAP-VXLS-001`，
结果 23 条条款只认出 6 条，却算出「覆盖率 85%」。**编出来的覆盖率比没有更危险。**

现在自动发现领域自有编号族，条件收得很紧（缺一不可）：

| 条件 | 挡掉什么 |
| --- | --- |
| 前缀**含连字符** | `P0/P1`（优先级）、`G1/B1/Q1`（各种标签）—— 实测这些单段前缀会淹掉信号 |
| 族内 **≥3 个不同编号** | 散文里一次性提到的编号 |
| 不以 `TC` 开头 | 用例 ID |

另外两条降级规则：

- **散文里引用外部文档的条款不算本需求条款**：某需求的前置检查文档写「须符合 PRD AC-52 的人员访问限制」，`AC-52` 曾被当成本需求条款报假 error。现在判为外部引用 → warn。
- **过程文档不作为条款声明源**（文件名含 `review|preflight|readiness|checklist|runbook|report|handoff`）：某需求的 `03-case-review-design.md` 里 `DR-A-001..004` 是带 resolved/deferred 状态的**评审发现项**，曾报出 4 条假的「无用例守护」。这些文档仍参与 G2 章节检查。

实测按新规则跑 7 个 feature：存量 6 个条款数完全不变（12/7/12 等），只有 demo-e 从假的 85% 变成真实的 59%。

## G2 的坑

章节正文要包含**所有嵌套子章节**（到同级或更高级标题为止），否则「父章节只有标题、内容都在子章节里」会被判空。
纯分组标题（下面直接跟同级兄弟标题）分类为 `group_header`，只 warn 不 block。

## G3 / G4 的严格度分档

- G3 未判定：`profile ∈ {full, release}` 时升级为 error，否则 warn（分模块/分轮次执行是合法的）
- G4：**历史报告只 warn**，本轮提交物才 error —— 8/04 那份报告写 83 在当时是对的，不该被今天的 SoT 判错

## G5 最重要的一条：同质空心壳检测

真实案例：`tests/integration/api/<feature>/99-functional-http-mapping.yml`
—— 163 个 HTTPRunner step，全部打同一个 `GET /api/settings`，
断言块**一字不差**（status_code=200 / meta.code=20000 / id length>0），
文件自己的注释还写着 step name 里放 case_id「so qa.sh can verify mapping closure」。

这就是为了满足门禁批量生产的壳。它让自动化覆盖率从 17% 虚报到 74%。

`homogeneous_stub_cases()` 的判定：按测试声明行切分单元 → 每个单元算断言签名 →
**一个文件 ≥5 个单元且只有 1 种签名** → 该文件覆盖的 case 全部不计入覆盖，并报 error。

另外两个来源约束：

- 「需自动化」取自**用例 md 的建议执行归属**，不取 manifest 的 `execution_type`
  （manifest 那个字段被执行状态污染成 `Blocked`/`N/A`，demo-b 有 63/85 条不一致 —— 会报 warn）
- 「已覆盖」只认**测试声明行**（`test(`/`it(`/`- name:`/`def test_`/`func Test`），不认文档里提到 case id
- 文件名含 `planned|blocked|todo|draft|disabled|.skip` 的不计入覆盖

覆盖不了就显式豁免，不允许静默（`case` / `case_id` / `id` 三种键名都认，缺字段会如实报出缺哪个）：

```json
"automation_waivers": [
  { "case_id": "TC-WEM-001", "reason": "需跨 11 个 version endpoint 造数，本轮手工", "approved_by": "<you>", "date": "2026-08-19" }
]
```

## G6：一个单号不是验证载荷

需求评审中提出的一条约束：接口层自动化的报告只写「PASS + 单号」，
**看报告的人无法判断断言到底比了什么** —— 「执行通过」不可信。

G3 已经在查「判定行有没有证据信号」（链接/截图/单号/SQL/日志），但那不够：
单号证明「有这条数据」，不证明「我比对了哪几个字段、期望什么、实测什么」。
UI 用例可以靠截图，**接口用例只能靠响应片段**。

所以 G6 要求：接口归属的用例有判定 ⇒ `tests/qa/reports/<domain>/evidence/<case_id>.json`
存在且含 `asserted` 段（字段路径 → 期望/实测）。**有文件不等于有载荷** —— 空 `asserted`
会被单独识破报错。

runner 侧配套：跑用例时把断言比对的那几个字段落成证据文件，报告贴其中的关键片段。
- 证据文件带 `captured_at` / `oracle` / `note_id`，让读者知道这是什么时候、
从哪个接口读回来的。

开启时在一批存量用例上跑：几乎所有已有判定的接口用例都没有证据载荷。
存量记进 `interface-evidence-baseline.json` 不阻断，只卡新增；
示例 feature 里补了真证据，靠事后只读复查已存在的数据，不重新造数。

## 断言强度 lint：baseline 只卡新增

`scripts/lint-spec-assertions.ts` + `.agents/skills/qa-skill/references/core/`：

```bash
npx tsx scripts/lint-spec-assertions.ts --new-only        # CI 用：只卡 baseline 之外的新违规
npx tsx scripts/lint-spec-assertions.ts --update-baseline # 存量清零/重新快照时用
```

`mode: strict` + baseline（当前快照 34 条存量违规：F1 ×1、F12 ×33）。
存量不阻断，**新写的恒真断言 / 空断言立刻 exit 1**。
已实测：现状 `--new-only` exit 0；注入一条 `expect(true).toBe(true)` → exit 1。

存量那 34 条是技术债，不是豁免 —— 修一条就从 baseline 里删一条，只能单调减少。

## 端到端自检（必读）

门禁逐个单测都「通过」不等于流程有效。2026-08-19 把一个全新需求真正走完 10 个节点，
发现 8 类问题，其中 3 类是**门禁在最需要它的时刻静默失效**：

| # | 问题 | 后果 |
| --- | --- | --- |
| F1 | 新需求在 gap-analysis 时 `tests/qa/functional/<feature>/` 还不存在（那是 case-design 才建的），`audit-all` 的 domain 列表里没有它 → `row is None` → `return []` | **全新需求零门禁**：无条款编号 + 风险写 TBD 一路放行（已实测）。已改为对本次提交产物做路径直检 |
| F2 | `load_cases` 丢弃列数 <9 的用例行，不报任何东西 | obligation 覆盖恒为 0/N，看着像「用例没引用 OBL」。同一文件 G1 用更宽松的解析，两个门禁标准不一致。已改为报错并 exit 2 |
| F3 | `number_input` 只派生 min 侧，声明了 `max` 也不派生上界 | 上界越界零覆盖 —— 正是这套机制本该防的形状。已补 `boundary_max` / `invalid_above_max` |
| F4 | behavior-model 未知顶层键（把 `controls` 写成 `toggles`）静默忽略；`invariants` 缺 `text` 抛 KeyError traceback | 模型看着填满了实际派生 0 条。已改为明确报错 |
| F5 | `qa.sh --help` 的 Nodes 列表缺 `behavior-model` | 新人不知道有这个节点 |
| F7 | C1（场景类型非法）是 warn-only，而 C10 按字符串比对 `scenario === '边界场景'` | **一个 warn 让另一个门禁静默失效**：写「边界值」→ C10 报「缺边界场景类用例」（误导）。已让 C1 阻断 + C10 在此情形直说「无法判定」 |
| F8 | rt lint 全仓扫，且扫自称 `planned` 的占位文件 | `can-close <新feature>` 被 demo-a 的存量债堵死。已加 `--feature` 作用域 + 占位文件排除 |
| — | G5 的 `automation_waivers` 只认 `case_id`，写 `case` 判无效且报「缺 reason/approved_by」（原因指错） | 门禁指出的唯一合法出口不可用 |

这些全部固化成回归套件，每条断言对应一个真实缺陷：

```bash
python3 scripts/qa-flow-selftest.py
```

它造一个合成 feature 走完 10 个节点、逐个注入反例验证阻断、最后清理干净（不打真实环境）。
**改任何门禁后必须重跑**：31 项断言，任一失败即说明某个门禁又变成了装饰。

## 怎么保证断言符合用例预期

这是四层，越往下越强，**没有任何一层能单独解决**：

| 层 | 机制 | 能保证什么 | 挡不住什么 |
| --- | --- | --- | --- |
| 1 | `lint-spec-assertions`（baseline + strict） | 断言不是恒真/空的 | 有力度但指错地方 |
| 2 | G5 同质空心壳 + `lint-spec-fidelity` S1 | 不是批量生产的壳、不是「渲染成功」式断言 | 同上 |
| 3 | **`[F-MATRIX]` 契约闭环** | 断言真的打在 `field_matrix` 声明的 `field_path` 上 | 断言逻辑本身是否正确 |
| 4 | 负控 / 变异（**尚未实现**） | 断言真的有力量 —— 行为坏掉时它会红 | 需要能构造出「坏掉」的状态 |

### 走不通的那条路（别再试）

「从用例的预期结果文本挖记号，跟脚本比对」—— 实测不成立。拿 demo-e 8 条真用例试：
6 条抽出 **0 个可断言记号**（预期结果是给人读的自然语言），极性判定 **8/8 全判「负」**
（长文本里总有「不/未」）。这条路只会造噪音。原因是预期结果和断言之间**没有共享词汇**
可供 join。

### 第 3 层：契约在 `field_matrix`，不在文本

`field_matrix` 本来就是那份机器可读契约：`field_path` + `covered_by_api_case` + `file` + `locator`。
问题是门禁**只校验 file 存在 + locator 非空，`field_path` 从没被拿去比对脚本内容**。

实测后果（就在本仓）：`TC-D-001` 断言写成「这个值出现在笔记的**某个**
路径上」而不是「出现在 `note.tagCount`」—— 值落错字段照样 PASS。
它不空、不同质、引用了 case ID，**前两层三个门禁全过**。

`[F-MATRIX]` 补上这一步：声明 `covered` 的行，其 `field_path` 必须出现在 `file` 里
（允许分段命中，因为脚本常按父路径 + 键名两段拼）。存量 116 条记进
`field-matrix-baseline.json` 不阻断，只卡新增 —— 修一条删一条，单调减少。

配套做法：让**本仓的测试入口自己持有那份路径清单**并断言它，而不是只在 manifest 里声明。
`tests/integration/api/test_<feature>.py` 里的 `FIELD_PATHS` 就是这么做的 ——
实际断言命中的路径集合必须等于声明集合，少一条=有字段没验，多一条=声明没跟上实现。

### 第 4 层：红灯自证（负控）

前三层都只能证明断言**形式上**指对了地方，证明不了它**真的会红**。
活例：`TC-D-002` 首跑 FAIL，但**失败原因是错的**（断言的是异步生成的字段，与该用例要验的文件无关）——
靠读 diff 才发现，不是靠机制。它若恰好 PASS，这个断言缺陷就带着绿灯上线了。

唯一的证明是：**让被断言的事实坏掉一次，看断言是否变红，并核对红的原因**。

```bash
python3 scripts/negative-control.py check <domain>     # 门禁（挂在 automation 节点）
python3 scripts/negative-control.py baseline           # 存量快照，只卡新增
```

**关键设计：把断言从取数里剥出来。** `observe()` 负责造数取数，`judge(obs)` 负责断言。
于是正常跑 = `judge(observe())`，负控 = `judge(mutate(obs))` —— 变异作用在**观测**上，
不动产品，也不用为每个变异重新造数一次。

**证据必须由 runner 产出，不能是人填的复选框。** 台账
`tests/qa/reports/<domain>/negative-controls.json` 里一条记录要算证据，五个条件缺一不可：

| 字段 | 为什么 |
| --- | --- |
| `went_red: true` | 变异后没变红 = 断言没有力量 |
| `red_reason` 非空 | 红了但没记原因，无法核对是否红对了地方 |
| `expect_reason_contains` 且被 `red_reason` 命中 | **红了但因为别的原因** = TC-D-002 那个形状 |
| `produced_by` 非空 | 人手填的不算 |
| `mutation` 机器可读 | 说不清改了什么，就复现不了 |

`OBSERVED` 判定的用例走**显式豁免**（`exempt` + `exempt_reason`）—— 期望行为未定义时
断言本就没声明期望，负控无从构造；但这件事要显式记录，不能静默跳过。

变异要针对**用例真正声明的性质**，不是随便改点东西。例：

| 用例 | 变异 | 期望红的原因 |
| --- | --- | --- |
| TC-D-001 | 把 likeCount 从 `note.likeCount` 挪到 `note.title` | 落错字段 |
| TC-D-001 | 删掉 likeCount 字段 | 值丢失 |
| TC-D-002 | 列表少返回一条 | 截断 |
| TC-D-003 | 评论数缓存未刷新 | 与 catalog 真值不一致 |
| TC-D-004 | 已归档笔记仍出现在信息流 | 状态过滤失效 |

第一条尤其重要：它专门证明「断言指对了地方」这个性质 —— 值还在，只是落错字段，
断言必须因此变红。这正是 `[F-MATRIX]` 那一层想要的东西，现在有了运行时证明。

**边界（必须说清）**：变异作用在观测上，证明的是断言能区分「对的观测」和「坏的观测」。
它**不证明**取数链路真的把真实数据送过来了 —— 那是 `observe()` 的职责，由
由 `TC-D-003` 这类链路用例守。两件事都要有，缺一不可。

## 豁免不是通过方式

2026-08-20 实测的漏洞：用「就是不想写」把 3 条 obligation 全豁免，case-design **直接放行**
（0 覆盖 / 3 豁免 / uncovered 0 / exit 0）。G5 同理 —— 49/52 全豁免后只剩没登记的 3 条在报。
豁免既无理由质量校验也无比例上限，整个门禁可以被**合法地**归零。

三条约束（obligation waivers 与 automation_waivers 共用）：

| 约束 | 判据 |
| --- | --- |
| 理由必须成立 | 命中 `不想\|懒\|没时间\|以后再说\|TODO\|待补\|先跳过\|忽略\|算了` 或长度 <12 字 → error |
| 不能全靠豁免 | 覆盖 0 且有豁免 → error（「这不是有风险地交付，是没测」）；obligation >30% / 自动化 >50% → warn |
| 豁免会过期 | `date` 超过 90 天未复查 → warn（「该补用例还是该改需求？」） |

存量实测不误伤：demo-e 41/52 自动化豁免（78%）正确拿到 warn —— 它的「脚本覆盖率 15%」
才是真数字，豁免只是让它不阻断。

## 同质样板：签名必须连请求一起看

per-file 阈值是 5 个单元，而 HTTPRunner 的 `config: name:` 会让计数 +1 —— 真实阈值是
**4 个 step**，把同一套样板拆成每份 3 个就能绕过（实测 3 文件 × 4 单元）。
所以加了跨文件聚合：同一签名覆盖 ≥5 个单元就是样板，不管分散在几个文件。

**但签名只看断言会误报。** 第一版跨文件检测把 demo-a 的 5 条「校验失败」用例判成
空心壳 —— 它们共享 `422 / 42200 / errors>0`，那是负向用例**正当的共同断言**，
5 条各自打不同接口、不同非法输入。真样板的特征是**请求也一模一样**
（demo-b 那 164 个单元全打同一个 `GET /v1/settings`）。
所以签名 = 请求 + 断言，两者都相同才算。修完：demo-a 误报归零、demo-b 的
164 个仍被抓。

## 判定必须唯一

实测：同一 case 在两份报告里一份 PASS 一份 FAIL —— 分布同时显示两者、`judged=1`、
**零报错**。「逐条判定」的结论因此不唯一，等于没有结论。

分档同 G4：扫全部历史报告只 warn（修完复测本来就会一份 FAIL 一份 PASS），
**本轮显式提交的产物里出现冲突才 error** —— 那是同一次交付自相矛盾。

开启后立刻在存量查出 6 条真冲突（demo-c 2 / demo-d 3 / demo-e 1）。demo-e 那条
`TC-D-002` 是本轮的：首跑 FAIL（断言缺陷）、修完复跑 PASS —— 报告里已注明以复跑为准。

## 需求侧数据只有一个来源：用例 md

「哪些用例需要自动化」必须从**用例 md 的建议执行归属**读，不能从 manifest 的
`execution_type` 读。两个理由：

1. manifest 那个字段被执行状态污染（demo-d 63/85 条写成 `Blocked`/`N/A`）
2. **manifest 可以被改小**。2026-08-20 实测：把 manifest 的 `functional_cases`
   砍到 3 条，负控的「需自证」就从 8 变 3 —— 门禁被一行删除绕过。
   G5 早就改成读用例 md，negative-control 仍从 manifest 读，**同一个坑踩了两次**。

所以抽了共用函数 `execution_types_from_cases()` / `needs_automation_from_cases()`，
G5 与负控共用。新写门禁时凡是要「需求侧数量」的，一律走这两个函数。

配套的漂移检查：SoT 里标了自动化归属、manifest 里却没登记的用例 → error。
否则 manifest 驱动的门禁（field_matrix / 豁免 / 负控台账）对它们**完全失效**。
开启后实测：demo-a 58 条、demo-f 2 条、demo-e 3 条真漂移。
连自检自己的 fixture 都被抓到在说谎（manifest 列 3 条、用例 md 有 14 条）。

## 报告的终判来自哪一轮：必须显式声明，不能推断

同一条用例常常跑过多轮（首跑 → 修断言 → 修 fixture → 带证据重跑）。**哪一轮算终判**
决定报告写 PASS 还是 FAIL，是最不该靠猜的部分。2026-08-20 连着栽了两次：

1. **按文件名推断** —— 曾把「名字里带 `retry`/`fix`」当作后续轮次。结果
   `retry-matrix.json`（较早的重试轮）排到了 `rerun-matrix.json`（最新一轮）之后，
   把新判定覆盖回旧的。TC-VRC-002 的真实回归 FAIL 被一个过期 PASS 盖掉，
   报告会**稳定地**显示过期结论 —— 这种错不会报警，只会让人相信错的东西。
2. **按 mtime 推断** —— 改用 mtime 后才发现 mtime 同样不可靠：这批历史文件早前被
   一次不带 `-p` 的 `cp` 拷进仓库，四个文件的 mtime 全等于同一个拷贝时刻，真实轮次
   时间已经丢了。靠 mtime 排序等于做时间戳考古。

所以轮次顺序写进 `reports/<domain>/rounds.json`，由人裁定、逐轮注明「这一轮是干什么的」，
报告把它整段渲出来供读者自查。未声明的结果文件会按 mtime 追加到末尾**并在报告里告警**，
而不是静默参与覆盖。

配套两条：

- **判定变更史**：某条用例跨轮结论不一致时，报告列出完整的「轮次 → 判定」序列。
  终判仍取最后一行，但读者能自己判断可不可信。TC-VRC-002 的
  `15:28 PASS → 17:20 FAIL` 正是靠这个机制成为回归的机器可见证据（PROJ-1234）。
- **归档而不是覆盖**：`cp -p` 覆盖旧结果文件会毁掉「之前」那一半证据。被覆盖前的那轮
  应从 git 取回存成独立文件（本轮 `round-1528-matrix.json` 取自 commit 57eb6ed）。

### 更隐蔽的一种：不适用的 harness 也能产出终判

`TC-VMG-006` 的预期是「重复上传后状态不变」，而 `runner` 每步都等
「笔记被更新」—— 对这条用例**必然超时报 FAIL**。它早已被移出 sequence、
改由 `runner` 的 `idempotent_reupload` 覆盖，但**那条说明只写在 spec 的 `_note` 注释里**，
机器查不到。于是新一轮 sequence 又把它跑了一遍，一个 harness 缺陷造成的 FAIL
就凭「文件更新」成了终判。

判定变更史能把这种情况暴露出来（`FAIL → PASS → FAIL`，中间那次才是对的 harness），
但根治要靠**用例声明自己归哪个 harness 执行**，非授权 harness 的产出不得作终判。
这一层还没做，是已知缺口。

## 局限

- G1 只保证条款**被引用**，不保证引用它的用例真的验到了那个条款的语义
- G5 只保证脚本**引用了 case id 且断言不同质**，不保证断言验的是对的东西（这需要 behavior-model / obligation 那一层）
- 都挡不住「需求本身漏写了一条」—— 那靠 `_BEHAVIOR-MODEL-GUIDE.md` 的反向对账和 `_BASELINE-GUIDE.md` 的行为差分
