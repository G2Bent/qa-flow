# AGENTS.md — 给 AI 编码代理（Codex / Claude Code / 其他）的接入说明

这个仓库是一套**可移植的 AI-native QA 流程框架**：把「需求 → 差距分析 → 行为建模 → 用例设计 → 评审 → 执行设计 → 自动化 → 执行 → 报告 → 收口」这条链路固化成**有状态机、有门禁、有产物契约**的流程，让 AI 代理能稳定跑完而不是每次自由发挥。

你（代理）在本仓库里的一切 QA 工作，入口只有一个 skill：

```
.agents/skills/qa-skill/SKILL.md
```

**开始任何 QA 任务前，必须先完整读它**，再按其分派读对应的 sub-skill 与 references。不要凭记忆或从别处抄流程。

## 1. 三条不可违反的规则

1. **状态由工具推进，不由你宣布。** 进入/完成一个节点必须走 `scripts/qa.sh enter|complete`，它会把状态写进 `tests/qa/workflows/<feature>.json` 并校验产物。绕过它写文件等于流程不存在。
2. **产物由生成器产出，不由你手搓。** 执行报告 HTML 只能由 `scripts/qa-html-report.py` 从 `result.md` 派生；手写 HTML 会被 `[CLOSE-GATE-12]` 的指纹校验拦下（报告里嵌了 result.md 的 sha256）。
3. **门禁 FAIL 时回去补齐，不许绕过。** `scripts/qa.sh can-close <feature>` 逐条列出未满足项，回到对应节点修；不要改门禁脚本、不要伪造 `UPLOAD_BLOCKED`、不要把 `strict` 降成 `warn-only`。

## 2. 十个节点与产物契约

| # | 节点 | 关键产物 | 你要做的事 |
|---|---|---|---|
| 1 | `gap-analysis` | 需求落库 + 差距分析文档 | **先判需求类型**（产品 / 技术，判不出就问人），落库到 `product/prds/{product,technical}/<feature>.md`，再拆成编号条款（`AC-n` / `SPEC-n`）并产出差异清单 |
| 2 | `behavior-model` | `00-behavior-model.yaml` | 建模 controls / effect_chains / events / invariants，`derive-obligations` 必须推出 >0 条义务 |
| 3 | `case-design` | 功能用例文档 | 用例按条款编号，覆盖全部义务或有显式豁免；完成时必须 `--author <你的 id>`（`QA_AUTHOR` 亦可），否则后面的 review 无法证明换了人 |
| 4 | `case-review-design` | 评审文档 + `--reviewer` + `--decision` | **必须换人**：评审人不能等于 case-design 作者；检查表每行带证据指针；零发现要写查证范围（见 `assets/case-review-template.md`） |
| 5 | `development` | 占位节点 | 只做「开发中」登记，不设计接口与自动化 |
| 6 | `execution-design` | 执行设计 + `--manifest` | 把用例映射到接口 / UI 自动化，写明数据与前置；完成时同样必须 `--author` |
| 7 | `case-review-execution` | 评审文档 + `--reviewer` + `--decision` | 审映射是否漏用例、断言是否打在声明的字段上；换人 + 证据 + 零发现说明三条同样校验 |
| 8 | `automation` | 自动化代码 + `--manifest` | 写 Playwright / HTTPRunner，断言强度与证据载荷都要过 lint |
| 9 | `execution` | `result.md` + 可视化 HTML | 真跑，逐条记录；失败要截图；报告发布后回链 |
| 10 | `report` | 最终 QA 报告 | 汇总结论、风险、遗留项，交给 `can-close` |

`qa.sh` 里还有这些辅助命令，用法见 `scripts/qa.sh help`：

- `status` / `route` / `profile` / `rerun-failed`：看状态、看下一步能做什么、看执行档；
- `lint-manifest <path>`：**只校验 manifest、不推进状态机**。写 manifest 时每改一处就跑一次，
  比跑完整 `complete` 快两个数量级；字段规格见 `docs/MANIFEST.md`。

## 2.1 每个 feature 目录里必须有的三个 `00-` 元文件

门禁不读你的脑子，只读这几个文件。缺一个就会红，而且报错信息不一定直白：

| 文件 | 谁在读 | 缺了会怎样 |
| --- | --- | --- |
| `00-<name>.md`（条款登记） | G1 条款覆盖率 | `需求文档里没有任何条款编号` —— 条款数算不出来 |
| `00-behavior-model.yaml` | behavior-model 节点 + obligation 对账 | 派生 0 条义务，节点不放行 |
| `00-baseline-probes.yaml` | case-review-design 之后的行为快照 | `缺行为快照 probe 声明` / `缺开发前行为快照` |

条款登记只认 `AC` / `US` / `FLOW` / `REQ` / `SPEC` 前缀；用例表的「对应用户故事」列要同时写条款编号和 `OBL-` 义务编号。
用例表必须是 **10 列**，`场景类型` 只能是 `正向流程 / 逆向流程 / 边界场景 / 业务错误` —— 这两条踩了就静默丢行或直接红。

模板都在 `assets/`，示例都在 `tests/qa/functional/demo-checkout/`（前 6 个节点真跑过，可直接对照）。

## 3. Profile 语义

- `quick`：只为快速反馈，**永远不能满足 close gate**；
- `full`：默认执行档（HTTPRunner → Playwright → Lighthouse），收口必须用它；
- `release`：full + 必做的人工发布检查。

## 3.1 前置

**开工前先跑 `./scripts/qa.sh doctor --for <design|automation|execution>`。** 缺必需项时，把缺项和补齐命令
告诉用户，问一句要不要执行 `--install`；用户确认后再继续。不要一边跑一边发现缺东西——
那是别人放弃这套流程最常见的原因。

`qa.sh` 会自动选择解释器（`QA_PYTHON` > `.venv` > 系统 `python3`），所以建了 venv 不必 `source`。
`behavior-model` 与 `baseline` 读 YAML，缺 PyYAML 会 ImportError；macOS 系统 python 装不上，`doctor` 会建 venv。

## 4. 配置

所有外部依赖走环境变量，统一写在 `qa.env`（`cp qa.env.example qa.env` 后填空，已被 gitignore）。
`scripts/qa.sh` 启动时自动加载它；e2e / lighthouse 直接读 `process.env`，所以同一份文件对两边都生效。
CI 里通过环境变量注入即可，无需 qa.env 文件。

## 5. 目录职责

```
.agents/skills/qa-skill/   规则层：总控 + 9 个 sub-skill + references 契约
flows/qa/                  编排层：节点 step prompt（编排入口只有 scripts/qa.sh）
assets/                    模板层：条款登记 / 差异分析 / 行为模型 / 用例表 / manifest 的骨架与可跑示例
scripts/                   引擎层：qa.sh（状态机/门禁）、报告生成器、各类 lint
tests/{qa,integration,e2e,performance}/  产物层：用例、接口、UI 自动化、性能
knowledge/spec/            被测系统的规格知识库（持久化，不是产物）
product/prds/              需求起点：product/ 放产品需求，technical/ 放技术需求
design/                    设计稿与 UX 说明
```

## 6. 你在改这个仓库本身时

- `scripts/`、`.agents/skills/` 是**引擎**：改动要让所有 feature 受益，不要为一个 feature 加特例分支；
- 新增一条门禁 = 在 `qa.sh` 里加一个 `[CLOSE-GATE-N]` + 在 `tests/qa/_FLOW-GATES-GUIDE.md` 写规则 + 在 `references` 写契约，三处齐了才算加完；
- 不要提交 `qa.env`、`.env.local`、`tests/qa/reports/**` 的二进制产物、`node_modules`、`playwright-report`。

## 7. 交付给用户时

报告结论先行：通过 / 未通过 + 一句话原因 + 未覆盖项与风险。不要用「已完成」「已处理」这类空话代替证据；每条结论要能指到具体产物（用例 ID、日志、截图、报告章节）。