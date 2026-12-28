<p align="center">
  <img src="assets/qa-flow-cover.jpg" alt="qa-flow" width="760">
</p>

# qa-flow

[English](README.md) · [简体中文](README.zh-CN.md)

一套**可移植的 QA 流程框架**，给 Claude Code、Codex 这类能跑命令的编码代理用。

十个节点由状态机串起来，一份状态文件记住跑到哪，产物有契约，收口有十三条 close-gate。代理跳不过节点、
伪造不了产物，也交不出「其实没验证」的完成态。

仓库自带两套示例，clone 下来就能看清每个节点要交什么、门禁到底卡什么：

| 示例 | 是什么 | 适合先看 |
|---|---|---|
| [`examples/rednote-lite`](examples/rednote-lite) | 真能跑起来的类小红书站点（Express + React + TS）。十个节点全走完，close-gate **通过**，23 条用例全自动化且全绿 | 想看清「这套流程放到一个真站点上是什么样」 |
| `demo-checkout` | 静态示例（一份需求 + 一套产物），**设计上**停在 `case-review-execution` | 想五分钟看懂产物格式与门禁报错 |

## 它解决什么问题

让模型「做 QA」，最常见的失败不在写用例，而在这三处：

| 失败 | 具体表现 |
|---|---|
| **流程漂移** | 需求还没定就设计用例，下次顺序又反过来，结果没法比 |
| **证据缺失** | 报告写「已验证」，但指不出是哪条断言、哪张截图、哪次运行 |
| **门禁虚设** | 嘴上全绿：接口没跑、性能没测、失败被 Skip 掉 |

qa-flow 的答案是三件事：**状态机强制顺序**、**产物契约强制证据**、**14 条 close-gate 强制收口**。

## 流程

```
gap-analysis → test-points → case-design → case-review-design → development
   → execution-design → case-review-execution → automation → execution → report → done
```

节点用 `scripts/qa.sh enter|complete` 推进。完成时会校验产物是否真的存在、是否满足契约；跳节点、
补假产物、绕开门禁都会被拒。

| 阶段 | 发生什么 |
|---|---|
| 开发前 | 判定需求类型（产品 / 技术，判不出来问人）→ 落到 `product/prds/` 并给条款编号 → 写测试点并推出义务 → 设计用例，在设计评审里对齐 |
| 开发后 | 把用例映射成接口/UI 自动化，写脚本，真跑，出报告，收口 |

三种执行 profile：`quick`（快反馈，不能收口）、`full`（默认）、`release`（`full` 再加一段必填的
人工发布检查；压测结果见第 14 条 close-gate）。

## 评审靠机器复核

「看过了，没问题」不可复核。两个评审节点各由三条硬约束兜住，`check-review` 一秒就能重查：

| 约束 | 拦的是什么 |
|---|---|
| **换人**：`--reviewer` 必填，且不能等于被审节点的作者 | 自审：结论必然与自己的产出一致 |
| **证据指针**：检查表每行都要带 `文件:行`、`TC-xxx` / `OBL-xxx`，或 `cmd: <可复跑命令>` | 「已确认 / 符合规范」式空断言 |
| **零发现须说明**：声明零发现时要写出至少三处查证 | 把「零发现」当成「这轮没风险」 |

作者身份在 `case-design` / `execution-design` 完成时写进 workflow（`--author` 或 `QA_AUTHOR`），
不记就无法证明后来换了人。模板见 [`assets/case-review-template.md`](assets/case-review-template.md)。

## 什么算「做完」：14 条 close-gate

`./scripts/qa.sh can-close <feature>` 逐条判定，FAIL 时告诉你缺什么、回哪个节点补。

| 门禁 | 管什么 |
|---|---|
| G1–G3 | 条款编号完整、测试点推出的义务全覆盖、证据信号（每条判定要带载荷，不能只写 `PASS` + 单号） |
| G4–G6 | 用例可追溯、断言字段矩阵、接口证据 |
| G7–G8 | 断言强度（不许 `toBeTruthy` 式占位）、负控自证（失败必须真能变红） |
| G9–G10 | 断言强度相对基线只减不增；HTTPRunner 每个 step 带 `${rt($response)}` 性能断言 |
| G11 | Lighthouse 覆盖：要么有 `pages.<feature>.ts`，要么显式写 `LH_OPT_OUT` |
| G12 | 可视化 HTML 报告：由生成器产出、指纹绑定 `result.md`、三处条数对账、失败截图、发布链接 |
| G13 | profile 为 `release` 时的 `## 人工发布检查`：至少 3 项，每项带结论与证据 |
| G14 | manifest 声明了 `performance` 时的压测结果：每个场景一份 JSON，p95 / 错误率 / rps 不超阈值，最终报告含 `## 性能结果` 段 |

报告结构同样受检。最终报告必须含 `测试范围`、`执行 Profile`、`覆盖摘要`、`测试执行结果`、`发布结论` 与断言强度 lint 摘要；
一旦范围里声明了「不在范围」，还必须有一张 `未覆盖维度` 表：每个被排除的质量维度都要写清为什么不验证、漏了会漏掉什么、
**谁接受了这个风险**、什么情况必须补测。收窄范围不会渲染成一次全绿，`can-close` 会直接拦下报告。

规则细节见 `tests/qa/_FLOW-GATES-GUIDE.md` 与 `.agents/skills/qa-skill/references/`。

### 浏览器与语言矩阵

两个「声明很便宜、验证很贵」的维度，都只在 `qa.env` 里声明一次：

```bash
QA_BROWSERS=chromium,firefox,webkit   # 每个条目生成一个 Playwright project；msedge / chrome 驱动本机已装的版本
QA_LOCALES=zh-CN,en-US                # 每个条目是一条运行轴
QA_DEFAULT_LOCALE=zh-CN               # 钉在每次上下文上，用例不会继承宿主机的语言
```

`playwright.config.ts` 把它变成 project，所以同一条用例在三个引擎上各跑一遍，而不是按浏览器复制三份用例。
manifest 里用 `matrix` 记录同一件事，收口门禁会拒绝「声明了某个引擎/语言、但报告里从没出现过」的情况——
只在 `qa.env` 里的矩阵只是愿望，不是证据。规则见
`.agents/skills/qa-skill/references/core/browser-and-locale-matrix.md`。

## 快速开始

### 0. 不改仓库直接装（任选一种）

不用 clone，让 Agent 直接拥有这套 QA 流程：

**Codex / 任意读取 Agent Skills 的 Agent**（安装到当前项目的 `.agents/skills/`）：

```bash
npx skills add G2Bent/qa-flow --skill qa-skill --agent codex --yes
```

**Claude Code**（作为插件安装，带三个角色与 `/qa-skill`）：

```bash
claude plugin marketplace add G2Bent/qa-flow
claude plugin install qa-flow-team@qa-flow
```

**WorkBuddy**：专家中心 → 我的专家 → 导入 `qa-flow-team.zip`，召唤「QA 流程专家团」。

装完后在**你的项目**里让 Agent 执行 `export QA_FLOW_HOME=$(pwd)`，引擎与规则从安装位置读取，产物落在你的项目里。

### 1. 环境自检（clone 之后第一件事）

```bash
git clone <this-repo> my-qa && cd my-qa
./scripts/qa.sh doctor              # 缺什么一目了然；必需项缺失时返回非零
./scripts/qa.sh doctor --install    # 缺什么装什么（按最新版本），装完自动复查
```

`doctor` 按阶段判定依赖，不会一上来就要求装浏览器：

| 阶段 | 需要 |
|---|---|
| 设计（gap-analysis → execution-design） | python3.9+、PyYAML |
| automation | 再加 Node 20+、tsx（`npm ci`） |
| execution | 再加 Playwright 包与浏览器，或接口 runner（pytest / hrp 二选一） |

它建好 `.venv` 之后，`qa.sh` 会自动使用它——不必记得 `source`。细节见 `docs/DEPENDENCIES.md`。

### 2. 看一次完整跑完的结果

先直接打开两份已入库的样板，不用装任何东西：`examples/sample-reports/rednote-lite-full-qa-report.html`
（收口报告）和 `examples/sample-reports/rednote-lite-cases-review.html`（可筛选用例浏览器）。再自己复现：

```bash
cd examples/rednote-lite && npm install && npm run dev   # API :4000 / Web :5173
cd ../.. && ./scripts/qa.sh status rednote-lite          # 十个节点全 done

# 报告是可再生产物，落在 git-ignored 的 tests/qa/reports/ 下 —— 先重新生成再收口
python3 scripts/qa-html-report.py rednote-lite \
  --result tests/qa/reports/rednote-lite/result.md \
  --out tests/qa/reports/rednote-lite/rednote-lite-full-qa-report-2026-12-13.html

./scripts/qa.sh can-close rednote-lite                   # Close gate: pass
```

那 30 条用例是真跑过的：15 条接口（pytest）+ 15 条 UI（Playwright），UI 侧在 **chromium / firefox / webkit** 三引擎各跑一遍（45 次执行），语言用例覆盖 `zh-CN` 与 `en-US`。执行报告与行为快照 diff 都在
`tests/qa/reports/rednote-lite/` 下。

### 3. 看静态示例（不需要起服务）

```bash
./scripts/qa.sh status demo-checkout                     # 停在 case-review-execution，这是预期
python3 scripts/derive-obligations.py demo-checkout      # 17 条义务，覆盖 17/17
```

此时 `can-close demo-checkout` 必然 FAIL —— 那几行报错是理解「每条门禁在盯什么」最快的入口。

### 4. 开始自己的需求

```bash
cp qa.env.example qa.env                 # 填被测站点、账号、接口地址
./scripts/qa.sh init <feature>           # 建最小元文件；技术需求加 --requirement-type technical
./scripts/qa.sh enter <feature> gap-analysis
```

`init` 只补缺、不覆盖，也不改变目录约定。所以「独立仓库」和「把本仓库嵌进被测仓库」两种用法都成立；
也可以完全跳过它，直接抄 [`assets/`](assets/) 的骨架——门禁只认产物内容。

### 5. 推进前先跑校验

```bash
./scripts/qa.sh check-review <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md --reviewer <id>
./scripts/qa.sh lint-manifest tests/qa/functional/<feature>/04-execution-manifest.json
./scripts/qa.sh lint-docs        # 扫禁用词，并校验文档里引用的仓库路径与站内链接是否真实存在
```

CI（`.github/workflows/qa.yml`）在每次 push / PR 上跑同样三件事：文档校验、端到端自检、示例产物一致性。

改过门禁或状态机，提交前先跑端到端自检：它造一个合成 feature 走完十个节点，逐个注入反例证明门禁
真的会拦，最后清理干净（61 条断言）。

```bash
python3 scripts/qa-flow-selftest.py            # 跑全部
python3 scripts/qa-flow-selftest.py --keep     # 保留产物便于排查
```

## 接进已有项目

两种姿势，详见 `docs/INTEGRATION.md`：

- **嵌入**：把本仓库放进被测项目的子目录（如 `qa/`），实现代码与用例同仓；
- **旁挂**：本仓库独立存在，用 `qa.env` 指向被测环境，适合多仓项目。

两种都只需要你提供：站点地址与登录方式、接口地址、造数命令（可选）、报告发布方式（可选）。

## 适配到你的技术栈

框架不是写死的：在 `qa.runners.yaml` 里声明你们实际用的 runner（名称、层 `ui|api`、`artifact_globs`、
`run_cmd`、`rerun_cmd`），门禁按声明走 —— Selenium + 自研 requests 框架不需要改任何脚本。
没有这个文件时沿用默认（Playwright、HTTPRunner、pytest）。详见 [`docs/RUNNERS.md`](docs/RUNNERS.md)。

| 位置 | 默认 runner | 什么时候换 |
|---|---|---|
| `qa.runners.yaml` | Playwright（ui）、HTTPRunner + pytest（api） | 换任意技术栈：在这里声明 Selenium / Cypress / 自研 runner |
| `tests/e2e/` | Playwright + TS | 默认 Playwright 声明对应的示例层 |
| `tests/integration/` | HTTPRunner（`hrp`）/ pytest | 默认接口声明对应的示例层 |
| `scripts/lint-*` | 通用规则（阈值可配） | Playwright 专属 lint 只在声明了对应 check 时才生效 |
| 报告发布 | 不绑定任何平台 | `QA_REPORT_UPLOAD=off` 可整层跳过 |
| 用例平台 | 不绑定任何平台（用例留在仓库） | `scripts/export-cases.py` + `QA_CASE_SYNC_CMD` 导出并推送到你们的平台 |

## 环境要求

| 依赖 | 何时必需 | 说明 |
|---|---|---|
| bash、python3.9+ | 总是 | 状态机与门禁是 python 写的，`qa.sh` 只是外壳 |
| **PyYAML**（`doctor --install` 会建 venv 装） | 走 `test-points` / `baseline` 节点 | macOS 系统自带 python 是 externally-managed，装不上，必须 venv；`qa.sh` 会自动挑 `.venv` |
| Node 20+ | Playwright / Lighthouse / `npx tsx` lint | 首次 `npx` 会联网下载，离线环境需预装 |
| `hrp`（HTTPRunner） | 只在声明了 `httprunner` 这个 runner 时 | `doctor` 按 `qa.runners.yaml` 的声明逐项检查 |
| `k6` | 只在声明了压测场景时 | 单二进制；`tests/performance/load` 有脚本后 `doctor` 会检查它 |

## 目录结构

```
AGENTS.md / CLAUDE.md       代理接入说明（Codex 读前者，Claude Code 读后者）
qa.env.example              唯一配置源（cp 成 qa.env，已 gitignore）
qa.runners.yaml             声明的自动化 runner（不预设任何框架）
.agents/skills/qa-skill/    规则层：总控 SKILL + 9 个 sub-skill + references 契约
flows/qa/                   编排层：节点 step prompt、流程脚本、产物模板
scripts/                    引擎层：qa.sh 状态机与门禁、报告生成器、各类 lint、banned-terms.txt
tests/qa/                   产物层：每个 feature 的用例、报告、workflow 状态
tests/integration/          接口自动化（HTTPRunner）
tests/e2e/                  UI 自动化（Playwright）
tests/performance/          Lighthouse 性能监控
knowledge/spec/             被测系统规格知识库（长期沉淀，不是产物）
product/prds/               需求起点：product/（产品需求）· technical/（技术需求）
design/                     设计稿与 UX 说明
examples/rednote-lite/      走查用的示例站点
examples/sample-reports/    两份入库的 HTML 报告（收口报告 + 用例浏览器）
```

## 接下来读什么

| 文档 | 读它的时机 |
|---|---|
| [`examples/README.md`](examples/README.md) | **第一次用，从这里开始**：起示例站点、对着它跑一轮、看哪些约束最容易漏 |
| [`CHANGELOG.md`](CHANGELOG.md) | 想知道某条门禁是哪一版加的、契约有没有变 |
| `docs/RUNNERS.md` | 用 Selenium / Cypress / 自研框架：在 `qa.runners.yaml` 里声明 |
| `docs/DEMO.md` | 静态示例的五分钟路径，含 7 个常见报错的真实原因 |
| `docs/INTEGRATION.md` | 接进现有项目的两种方式与配置清单 |
| `docs/MANIFEST.md` | 写 `04-execution-manifest.json`：字段规格 + 7 类报错 |
| `docs/TEST-POINTS.md` | 写 `00-test-points.yaml`：5 种控件怎么选、用错什么后果 |
| `docs/RUNBOOK.md` | 人肉操作手册：一轮从哪开始、在哪停、出问题怎么排 |
| `docs/PERFORMANCE.md` | 有性能需求时：三层怎么分、k6 场景、结果契约、G14 |
| `docs/DEPENDENCIES.md` | 装依赖之前：三档依赖、`doctor` 用法、离线环境怎么预置 |
| `AGENTS.md` / `CLAUDE.md` | 给编码代理的完整规则 |
| `flows/README.md` | 每个节点对应哪份执行说明 |
| `.agents/skills/qa-skill/SKILL.md` | 规则层的唯一入口 |

## 模板

`assets/` 下都是可直接抄的骨架，`assets/*.example.*` 是能真实通过门禁的完整版本。

| 文件 | 对应节点 |
|---|---|
| `requirement-clauses-template.md` | 条款登记（`tests/qa/functional/<feature>/00-*.md`） |
| `gap-analysis-product-template.md` | gap-analysis（产品需求） |
| `gap-analysis-technical-template.md` | gap-analysis（技术需求，没有 PRD 时用） |
| `test-points-template.yaml` / `.example.yaml` | test-points |
| `functional-cases-template.md` / `.example.md` | case-design（10 列用例表） |
| `manifest-template.json` / `.example.json` | execution-design |
| `baseline-probes.example.yaml` | 行为快照声明 |

## 范围与许可

qa-flow 是一套独立实现：状态机、产物契约与门禁规则都不依赖具体产品。仓库里的业务内容只有
`demo-checkout` 与 `examples/rednote-lite` 两个虚构示例，用来展示每类产物长什么样，不是给你直接跑的回归集。

MIT License.
