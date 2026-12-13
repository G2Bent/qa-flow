# 5 分钟跑通示例

示例 feature 叫 `demo-checkout`（结算页优惠码），它把 **10 个节点里的前 6 个真跑过一遍**，
产物全部留在仓库里：需求 → 差异分析 → 行为模型 → 用例 → 设计评审 → 执行设计 + manifest。

跑完你会知道每个节点「到底要交什么、门禁到底卡什么」—— 这比读十页文档快。

## 0. 前置

```bash
python3 --version            # 3.9+
python3 -m venv .venv && source .venv/bin/activate
pip install -r scripts/requirements.txt
```

`behavior-model` 与 `baseline` 依赖 PyYAML。**系统自带的 python3 通常没有 PyYAML**，
不装的话 `derive-obligations.py` 会直接 ImportError —— 这是第一次用最常见的卡点。

Node 只在跑 Playwright / Lighthouse 时才需要（`npx tsx`、`npx playwright`）。

## 1. 先看它长什么样

```bash
./scripts/qa.sh status demo-checkout
```

会看到 10 个节点的状态，`demo-checkout` 停在 `case-review-execution`（第 7 个节点）：
前 5 个 `done`，`development` 与 `case-review-execution` 是 `in_progress`，后面 3 个还没开始。

**这是预期终点，不是跑挂了。** 再往下要真跑测试，示例里没有被测服务，所以故意停在这里。
此时 `can-close` 必然 FAIL —— 它列出的 `[CLOSE-GATE-03]`（execution/report 未完成）、
`[CLOSE-GATE-06]`（没有 full/release 的执行 profile）、`[CLOSE-GATE-07/08/12]`（没有执行产物与报告）、
`[CLOSE-GATE-11]`（没注册页面也没写性能监控豁免）正是「没跑过执行」该被卡的地方。
拿这几行去对照 13 条 close-gate 表，比看一份全绿的报告更能理解门禁在盯什么。

产物在 `tests/qa/functional/demo-checkout/`：

| 文件 | 对应节点 |
| --- | --- |
| `00-requirement-clauses.md` | 条款登记（G1 取这里） |
| `00-behavior-model.yaml` | behavior-model |
| `00-baseline-probes.yaml` | 行为快照声明 |
| `01-gap-analysis.md` | gap-analysis |
| `02-functional-cases.md` | case-design（10 列用例表） |
| `03-case-review-design.md` | case-review-design |
| `04-execution-manifest.json` | execution-design 的机器契约 |
| `05-execution-design.md` | execution-design 的文档 |

## 2. 让机器把该验的东西自己推出来

```bash
python3 scripts/derive-obligations.py demo-checkout
```

```
obligations 17 | covered 17 | waived 0 | uncovered 0
覆盖率 17/17 = 100%（豁免不计入覆盖）
```

17 条义务是从 `00-behavior-model.yaml` 里 3 个控件 + 2 条不变式机械推出来的，
不是人手列的。把任意一条用例行里的 `OBL-xxx` 删掉再跑，覆盖率立刻掉下来 —— 这就是它比「凭经验列用例」强的地方。

## 3. 校验 manifest（最容易写错的一份东西）

```bash
./scripts/qa.sh lint-manifest tests/qa/functional/demo-checkout/04-execution-manifest.json
# PASS: manifest valid
```

故意把某行的 `field_path` 改成一个 spec 里不存在的字段，再跑：

```bash
# [F-MATRIX] field_matrix row body.data.coupon.xxx 声明由 ... 覆盖，但该文件里找不到这个字段路径
```

这条规则是整套框架里最值钱的一条：它拦的不是「没断言」，而是**断言指错了地方** ——
断言有力度，但验的是别的字段，看上去全绿。字段规格见 `docs/MANIFEST.md`。

## 4. 自己从零走一遍（可选，约 3 分钟）

```bash
rm -f tests/qa/workflows/demo-checkout.json     # 清掉状态，从第一个节点重来

./scripts/qa.sh enter demo-checkout gap-analysis
./scripts/qa.sh complete demo-checkout gap-analysis \
  --artifact tests/qa/functional/demo-checkout/01-gap-analysis.md
# → 自动推进到 behavior-model

./scripts/qa.sh complete demo-checkout behavior-model \
  --artifact tests/qa/functional/demo-checkout/00-behavior-model.yaml
# → 派生 17 条 obligation

./scripts/qa.sh complete demo-checkout case-design \
  --artifact tests/qa/functional/demo-checkout/02-functional-cases.md \
  --author demo-author          # 必填：后面的 review 要靠它判定「是否换人」

./scripts/qa.sh complete demo-checkout case-review-design \
  --artifact tests/qa/functional/demo-checkout/03-case-review-design.md \
  --reviewer demo-reviewer --decision Pass    # 评审人不能等于 demo-author

./scripts/qa.sh enter demo-checkout development
./scripts/qa.sh enter demo-checkout execution-design
./scripts/qa.sh complete demo-checkout execution-design \
  --artifact tests/qa/functional/demo-checkout/05-execution-design.md \
  --manifest tests/qa/functional/demo-checkout/04-execution-manifest.json \
  --author demo-author --frontend --backend
```

`case-review-design` 之前必须先抓一次行为快照，否则会被拒：

```bash
python3 scripts/baseline.py capture demo-checkout --label before --include-mutating
```

它的逻辑是「开发前的样子必须先存下来」—— 开发开始后再抓就不是基线了，这个时间点错过无法补救。

## 5. 踩过的坑，直接告诉你

| 报错 | 真实原因 | 怎么修 |
| --- | --- | --- |
| `需求文档里没有任何条款编号` | 没建 `tests/qa/functional/<feature>/00-*.md` 条款登记 | 用 `assets/requirement-clauses-template.md` 建一份 |
| `用例行只有 N 列，被丢弃` | 用例表不是 10 列 | 照 `assets/functional-cases-template.md` 补列 |
| `场景类型 "异常流程" 非法` | 只允许 正向流程/逆向流程/边界场景/业务错误 | 改字段值 |
| `review decision must be provided` | 评审文档的 `## 结论` 里没有 `Pass`/`Revise`/`Blocked` 单词 | 写 `- 评审结论: Pass` |
| `缺行为快照 probe 声明` | 没有 `00-baseline-probes.yaml` | 照 `assets/baseline-probes.example.yaml` 写 |
| `ModuleNotFoundError: yaml` | 没装 PyYAML | 用 venv + `pip install -r scripts/requirements.txt` |
| `qa.sh` 卡住十几秒没输出 | 门禁要扫全仓（条款覆盖、lint） | 正常现象；嫌慢就 `./scripts/qa.sh status` 单独看状态 |

## 6. 示例的边界

- 示例止步 `case-review-execution`（第 7 个节点），且执行评审没有真实执行产物可审。
  `automation → execution → report` 需要真实被测服务、真实 API 与 Playwright 环境，
  不适合塞进仓库当示例。想看走完整流程的示例，用 `examples/rednote-lite`。
- `coupon.spec.ts` 与 `demo-coupon.yml` 是**给门禁看的契约样例**（断言写法、命名、深度），不是能直接跑通的业务脚本。
- 抄的时候只抄结构：目录形状、用例表 10 列、manifest 字段、断言写法。业务内容全部换掉。