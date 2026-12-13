# 行为模型：为什么要有它，怎么写

## 它解决什么问题

用例集合天然是「应测集合」的子集。而应测集合列不全 —— 你想到 filter 就想不起 sort，
想到 sort 就想不起「sort 之后分页游标失效」。补用例类型永远差一个没想到的形状。

行为模型的思路是：**别列用例，先声明控件与约束，让机器把该验的东西机械地推出来**。

```
需求条款 → 00-behavior-model.yaml（控件 + 不变式）→ derive-obligations 派生 obligations
        → 每条用例在「对应用户故事」列写 OBL-id → 覆盖率机械对账
```

一条 `exclusive_enum` 写 3 个档位，机器就替你想到了「每档的行为」+「档位之间怎么切」，共 6 条义务。
一条 `toggle` 直接产出 on / off / persist 三条 —— 其中 persist 是人最容易漏的。

## 位置与命令

```bash
tests/qa/functional/<feature>/00-behavior-model.yaml     # 路径固定（00- 前缀 = 元文件）

python3 scripts/derive-obligations.py <feature> --init    # 生成带注释的骨架
python3 scripts/derive-obligations.py <feature>           # 看派生了几条、覆盖了几条
python3 scripts/derive-obligations.py <feature> --strict  # 有未覆盖就 exit 1（★ 最常用于自检）
python3 scripts/derive-obligations.py <feature> --out tests/qa/reports/<feature>/obligations.md
```

模板：`assets/behavior-model-template.yaml`；可跑的完整示例：`assets/behavior-model.example.yaml`。

## 5 种控件，别硬套

| kind | 派生什么 | 什么时候用 | 用错的后果 |
| --- | --- | --- | --- |
| `exclusive_enum` | N 个静态态 + 转换边 | 档位之间**真的会切换**（None / Applied / Expired） | `transitions: full` 在 N 大时义务爆炸，用 `representative` |
| `variant_set` | N 个独立变体 | N 种互相独立的形态（5 种文件格式、3 种货币） | 硬套 enum 会凭空生出 N×(N-1) 条假转换义务 |
| `toggle` | on / off / persist | 布尔开关 | 手写用例时几乎总会漏 persist |
| `number_input` | 上下界可用 + 越界被拒（双侧）+ 非数字 / 空值 | 用户能敲进去的数字 | 只声明 max 也只派生 max 侧；`source: derived` 可跳过非法输入两条 |
| `capacity` | 至上限可用 / 超限前端拦 / 超限后端拒 | 容量、条数、配额 | 只验前端置灰 → 后端没拦住也判 PASS |

缺槽位时人会硬套，硬套就产生**假缺口**。假缺口比没缺口更糟：它让真缺口淹没在噪音里。

## 三个容易漏的槽位

- `effect_chains`：配置改完运行时是否真的生效。落库正确 ≠ 行为正确，这是最贵的一类 bug。有缓存层就写 `cache:`，会额外派生「缓存失效」义务。
- `events`：可订阅事件，派生「订阅→收到」+「未订阅→收不到」双向。只验前者会漏掉多推。
- `lifecycle_events`：只是「会发生」的事件（文件已归档、解析失败已隔离），不存在「未订阅」，用 `events` 会造假缺口。

## 硬规则

1. 顶层键只允许：`feature` / `jira` / `controls` / `effect_chains` / `events` / `lifecycle_events` / `invariants` / `waivers` / `notes`。写错键**直接报错**，不会静默忽略。
2. 每个 control 必须有 `id` 和 `kind`；`invariants` 每条必须有 `id` 和 `text`（id 建议 `CON-xxx`）。
3. 派生 0 条义务 = 模型不合格，节点不放行。
4. 新需求的用例**必须显式写 OBL-id**。`matches` 关键词规则只是给存量需求兜底，文案一改就失效（覆盖报告里 `via=keyword` 会标出来）。
5. 豁免必须写 `obligation` + `reason` + `approved_by`（+ `date`），且理由不能是「做不了/无」这类拒测式说法。豁免是「这轮不做，因为 X，何时补」，不是「不做」。

## 常见报错对照

| 报错 | 原因 | 修法 |
| --- | --- | --- |
| `未知顶层键` | 键名打错或用了不支持的槽位 | 按上面的允许清单改；「格式族」类用 `variant_set` |
| `派生 0 条 obligation` | controls 写成了注释 / 全部被跳过 | 至少一个 control 且 kind 合法 |
| `未覆盖 N 条` | 用例行的「对应用户故事」列没写 OBL-id | 把那行义务 id 写进对应用例行 |
| `用例行只有 N 列被丢弃` | 用例表列数 < 9（规范是 10 列） | 补齐 10 列，顺序见 `assets/functional-cases-template.md` |