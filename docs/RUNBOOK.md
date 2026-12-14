# RUNBOOK — 一轮 QA 怎么跑

这份手册是给**操作者**（人，或替人跑流程的代理）的：从拿到需求到能宣布「可以上线」，每一步在哪、产出什么、卡住了看哪里。规则细节在 `.agents/skills/qa-skill/`，这里只给操作顺序。

## 0. 一次性准备

先自检环境，缺什么当场补齐——不要等跑到 execution 才发现没浏览器：

```bash
./scripts/qa.sh doctor --install   # 建 .venv、装 PyYAML/tsx/浏览器，按阶段判断
```

再填业务配置：

```bash
cp qa.env.example qa.env     # 填被测站点、账号、接口地址
cd tests/e2e && npm install  # 只有要跑 UI 自动化时
```

`doctor` 默认只警告；想让它硬阻断（比如 CI），导出 `QA_STRICT_ENV=1`。

验证配置对不对，最快的办法是让登录跑一遍：

```bash
cd tests/e2e && npx playwright test --list    # 不启动浏览器，只检查配置能否解析
```

配置错误的典型症状：`E2E_BASE_URL` 打不开、登录表单选择器匹配不到、`APP_USERNAME` 为空导致 global-setup 直接抛错。

## 1. 创建 feature

一个 feature = 一个被测需求的完整 QA 周期，slug 用小写连字符（`checkout-coupon`）。

```bash
./scripts/qa.sh enter checkout-coupon gap-analysis
```

`enter` 会建 `tests/qa/functional/<feature>/`，状态记录在 `tests/qa/workflows/<feature>.json`。下文的示例 slug 是 `checkout-coupon`。

## 2. 开发前：把需求变成可验证的东西

| 步骤 | 节点 | 你实际在做什么 | 完成命令 |
|---|---|---|---|
| 1 | `gap-analysis` | **先判需求类型**（产品 / 技术，判不出就问需求方）→ 需求落库 `product/prds/{product,technical}/<feature>.md` → 拆成**带编号条款**（产品 `AC-n`、技术 `SPEC-n`）→ 出差异清单 | `complete … gap-analysis` |
| 2 | `behavior-model` | 建 controls / effect_chains / events / invariants，让工具推出义务清单 | `complete … behavior-model` |
| 3 | `case-design` | 按条款写功能用例，每条用例挂到条款编号 | `complete … case-design --author <id>` |
| 4 | `case-review-design` | **换人评审**（评审人 ≠ 作者），每行检查项带证据，零发现写查证范围 | `complete … case-review-design --reviewer <id> --decision Pass` |
| 5 | `development` | 占位：登记「开发中」，**此时不要设计接口与自动化** | `complete … development` |

产物模板在 `flows/qa/step-prompts/`，按提示词走即可。

**这一步最容易犯的错**：一是**跳过需求落库直接写差异分析**（`complete` 会拦：需求来源文件必须真实存在且落在对应子目录）；二是条款写得太粗（「支持优惠券」），后面用例无法指向具体判定。条款要能一句话判定真假。

需求类型判错的代价很大：产品需求要问「用户看到什么」，技术需求要问「系统行为是否符合规格」，两套比对模板完全不同。`qa.sh` 会校验 `需求类型` 与落库目录是否一致。

## 3. 开发后：从用例到证据

| 步骤 | 节点 | 你实际在做什么 | 完成命令 |
|---|---|---|---|
| 6 | `execution-design` | 把用例映射到接口 / UI 自动化，写明数据与前置 | `complete … execution-design --manifest <path>` |
| 7 | `case-review-execution` | 审映射：有没有漏用例、断言是否打在声明字段上 | `complete … case-review-execution --decision Pass` |
| 8 | `automation` | 写 Playwright / HTTPRunner 代码 | `complete … automation --manifest <path>` |
| 9 | `execution` | 真跑（`full` profile），逐条记结果；失败留截图 | `complete … execution --profile full` |
| 10 | `report` | 汇总最终结论与风险 | `complete … report` |

跑之前先刷新测试数据：

```bash
cd tests/e2e && npx tsx seeds/discover.ts    # 为 execution-design 核对 seed 缺口
```

执行档位：

```bash
./scripts/qa.sh profile checkout-coupon      # 看当前 feature 该跑哪一档
```

- `quick`：只跑冒烟，给快速反馈，**不能收口**；
- `full`：接口 + UI + 性能，收口必须这一档；
- `release`：full + `## 人工发布检查` 段（至少 3 项，每项带结论与证据；缺段或项数不足会被 close-gate 拦）。

## 4. 出报告

```bash
python3 scripts/qa-html-report.py checkout-coupon --date 2026-12-13
```

生成单文件 HTML（截图内嵌），然后把 result.md 顶部「可视化报告」那一行改成它的在线链接（发布方式见 `references/html-report.md` §5）。**先写完 result.md 再生成** —— 报告是 result.md 的确定性派生，顺序反了就要重来。

## 4.1 性能（按需）

三层分开看：页面体验走 Lighthouse（每轮 full 都跑），单接口 SLA 走 rt 断言（每次自动化都跑），
容量/并发走 k6（**要显式声明**才跑）：

```bash
scripts/perf-run.sh <feature> smoke      # 10 秒，抓「改完直接崩」
scripts/perf-run.sh <feature> load       # 目标并发下的 p95 与错误率
```

结果落到 `tests/qa/reports/<feature>/perf/<scenario>.json`，再把场景登记进 manifest 的 `performance.scenarios`。
没有压测需求就写 `{"performance": {"status": "opt_out", "reason": "..."}}`——理由不能为空。
细节见 `docs/PERFORMANCE.md`。

## 5. 收口

```bash
./scripts/qa.sh can-close checkout-coupon
./scripts/qa.sh lint-docs        # 顺手扫一遍：禁用词 + 文档里引用的路径是否都存在
```

它会逐条打印 12 条门禁的判定。FAIL 不可怕，可怕的是不知道回哪补 —— 每条 FAIL 都带节点名：

| 门禁报的 | 回哪个节点补 |
|---|---|
| 条款编号缺失 / 占位章节 | `gap-analysis` |
| 义务未覆盖 | `behavior-model` 或 `case-design` |
| 断言太弱 / 字段不对 | `automation` |
| 缺负控证据 | `automation` |
| 缺 rt 断言 | `automation` |
| 缺 Lighthouse 或 `LH_OPT_OUT` | `execution` |
| 报告指纹不一致 / 对账不一致 / 无截图 | 重写 result.md 后**重新生成报告** |

全绿即 `done`。

## 6. 常见故障

**「服务起不来 / 端口不对」** —— 本 kit 不负责启动被测系统。要么先把服务起好再跑（推荐），要么设 `E2E_WEB_SERVER_CMD` 让 Playwright 代起。

**「登录一直跳 SSO」** —— 两步式填表：先填账号，等页面跳到 SSO 再填密码。`APP_SSO_URL_RE` 决定什么时候算「到了 SSO」。若站点同时有 cookie 与 SSO，第二次 `goto` 应静默授权。

**「Lighthouse 把截图清空了」** —— 它每次跑都清 `test-results/`。先备份截图再跑 Lighthouse，或先生成报告再跑性能后重生成。

**「报告生成了但门禁说指纹不一致」** —— 生成后又改了 result.md。改完必须重新生成，回写 URL 那一行除外（已在归一化中豁免）。

**「同一条用例本地绿、CI 红」** —— 查 `E2E_WORKERS`（CI 内存小要压到 1–2）与数据依赖（是否用了 catalog 兜底值而非 live 值）。

## 7. 让代理替你跑

把 `AGENTS.md`（Codex）或 `CLAUDE.md`（Claude Code）交给代理，让它读 `.agents/skills/qa-skill/SKILL.md` 后按节点推进。你只需要在三个地方拍板：

1. 差距分析里的**条款是否齐全**（漏条款 = 后面全白做）；
2. 用例评审的 **Pass / Revise**（这是质量闸门，别让它自己说了算）；
3. 报告里的**未覆盖项与风险**是否可接受。

节点 step prompt 在 `flows/qa/step-prompts/`，可以单独喂给任意支持文件读取的代理。

## 改门禁之后必跑：端到端自检

门禁的单元行为对了，不代表整条链在关键时刻真的拦得住。每次动 `scripts/qa.sh`、
`scripts/qa-gates.py`、`scripts/negative-control.py` 或 `qa-flow-selftest.py` 的夹具，
提交前跑一遍：

```bash
python3 scripts/qa-flow-selftest.py          # 59 条断言；rc=0 才算过
python3 scripts/qa-flow-selftest.py --keep   # 留在目录树里排查
```

它会造一个合成 feature（`flowselftest`）从 gap-analysis 走到 done，中途逐个注入反例
（无条款编号、TBD 章节、绕过 behavior-model、manifest 漂移、空心壳脚本、伪负控……），
任何一条没拦住就是回归。跑完自动清理，不留产物。
