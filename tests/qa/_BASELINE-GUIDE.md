# 行为快照 + 差分门禁

> 每个 feature 一份 `tests/qa/functional/<feature>/00-baseline-probes.yaml`。
> 工具：`scripts/baseline.py`

## 为什么要它

漏测 = **用例集合 ⊂ 应测集合**。而「应测集合」**不可枚举** —— 靠不断补用例类型（转换边、边界、静默降级……）永远差一个没想到的形状，因为每一类都是从已经见过的 bug 反推出来的。

差分是唯一对**未知形状**也有效的机制：

> 不声明「应该怎样」，只声明「**需求没说要变的，就必须不变**」。

它不需要任何人列举用例。

**实证**：2026-08 那个线上 bug（Specific→All 切换后其他 status 不推）—— 配置读回来完全干净（`enable_all=true`、`status_tags=[]` 无残留），任何「改完回读配置」的检查都判 PASS。但**行为快照**会立刻暴露。

`TC-WEM-001` 早就写了「迁移前后逐 endpoint 推送结果完全一致」这个意图，**从没真跑过** —— 因为缺的就是这个工具。

## 流程位置（三个卡点）

```
case-review-design ──Pass──> development ──> … ──> execution
        ↑                                            ↑
   ① 必须已有 before 快照                      ② diff 非预期差异 = 0
```

| 卡点 | 门禁 | 为什么在这里 |
| --- | --- | --- |
| ① 进 development 前 | `before` 快照必须存在 | **错过这个时间点永远补不回来** —— 开发开始后抓的不是基线 |
| ② execution 完成时 | `before → after` 非预期差异必须为 0 | 需求没说要变的都变了就 BLOCK |

```bash
# ① 开发前
python3 scripts/baseline.py capture <feature> --label before --include-mutating
# ② 开发后
python3 scripts/baseline.py capture <feature> --label after --include-mutating
python3 scripts/baseline.py diff <feature>          # 非预期差异 → exit 1
```

## probe 怎么写

**核心原则：probe 抓的是「行为」，不是「配置」。**

配置快照抓不到上面那个 bug。必须有「给定事件 → 实际发生了什么」这种 probe：

```yaml
probes:
  # 只读：配置形状。抓不到运行时 bug，但能抓到「配置被意外改动」
  - id: demo-b-config-shape
    cmd: runner tool --env {env} query demo-b-settings --tenant-id {tenant}
    extract: .data.push_targets
    sort_by: version        # ← 重要，见下
    keep: [version, push_enabled, batch_size, ...]

  # 真行为：会造数，默认不跑（--include-mutating 才跑）
  - id: push-fanout-per-event
    mutating: true
    cmd: python3 scripts/run-matrix.py --env {env} --org {org} --substatuses {substatuses} --json
    extract: .results
    sort_by: substatus
    keep: [substatus, expected, actual, missing, unexpected, verdict]
```

| 字段 | 作用 |
| --- | --- |
| `cmd` | 任何输出 JSON 的命令（支持 `{var}` 占位，取自 `vars:` 或 `--var k=v`） |
| `extract` | 极简 jq 路径，`.a.b[0].c` |
| `keep` | 只保留这些字段 —— 挡掉无关字段的噪音 |
| `sort_by` | **必填（对象列表）**：把列表转成以该字段为 key 的映射 |
| `mutating` | 会造数/写数据的 probe，默认跳过 |

### `sort_by` 为什么必填

不写它，列表按数组下标摊平成 `[3].xxx`。**新增/删除一个元素，后面所有下标平移，diff 会炸出一堆假差异**。写了之后：

- 路径变成 `demo-b-config-shape.2024-07.push_enabled`（自带业务标识，一眼看出是哪个）
- 新增元素只多它自己的路径，其余元素路径不变

实测：注入「2 处修改 + 新增 1 个 endpoint」→ 只报 3 处真实回归 + 新 endpoint 自己的路径，其余 10 个 endpoint 零噪音。

### 易变值会被自动洗掉

默认洗：32 位 id、UUID、ISO 时间戳、日期。不洗业务值。
额外的自己加：

```yaml
scrub:
  - pattern: '\bQAWM\d+\b'      # 快照运行时生成的单号
    replace: '<TN>'
```

## 预期内的变更怎么办

需求明确要变的行为，写进白名单，diff 时不算非预期：

```yaml
expected_changes:
  - demo-b-config-shape.2026-07.dedupe_enabled   # 精确到字段
  - demo-b-config-shape.2027-01                        # 或整个前缀
```

也可以临时用 `--expect <前缀>` 传。

**写白名单等于显式承认「我知道这里会变」** —— 这比默默改用例强得多，因为它留下了痕迹。

## 局限（说清楚）

- **差分抓不到「该有的功能从来没有过」** —— 它只管「不该变的变了」。新功能本身的正确性靠别的机制（性质函数 / obligation 覆盖）。
- **probe 覆盖不到的地方，差分也看不到** —— 但 probe 是「抓什么输出」而不是「列什么用例」，写起来是常数级工作量，且一次写好长期复用。
- **mutating probe 会造数** —— 必须在测试环境跑（`vars.env`），不要对着产线跑基线。
