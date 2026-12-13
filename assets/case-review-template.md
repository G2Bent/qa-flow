# 评审模板（两个 review 节点通用）

> 复制到 `tests/qa/functional/<feature>/03-case-review-design.md`（设计评审）
> 或 `tests/qa/functional/<feature>/06-case-review-execution.md`（执行评审）。
>
> 这份模板的结构是**门禁要求的**，不是建议：`scripts/qa.sh complete <feature> case-review-*`
> 会逐条校验，缺一项就拒。写完可以先自检，1 秒出结果：
>
> ```bash
> ./scripts/qa.sh check-review <feature> case-review-design \
>   --artifact tests/qa/functional/<feature>/03-case-review-design.md \
>   --reviewer <评审人 id> --decision Pass
> ```

```markdown
# 用例评审（<设计|执行>阶段）：<feature 名称>

- 评审对象: `tests/qa/functional/<feature>/<被审产物>.md`
- 评审人: <评审人 id>          <!-- 必须等于 --reviewer，且不能等于被审节点的作者 -->
- 被审节点作者: <作者 id>       <!-- 必须等于 case-design / execution-design 记录的作者 -->
- 评审日期: <YYYY-MM-DD>

## 检查项

<!-- 至少 3 行；每一行的最后一格都要带可核实的证据指针，否则整节点被拒 -->
| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 条款覆盖完整性 | 通过 | `tests/qa/reports/<feature>/coverage-obligations.md`；`cmd: python3 scripts/derive-obligations.py <feature>` |
| 用例格式与场景类型 | 通过 | `tests/qa/functional/<feature>/02-functional-cases.md:14` |
| 断言可观测 | 通过 | TC-XXX-011 要求用请求监听证明「没发请求」 |
| …（按本阶段 skill 的检查清单展开） |  |  |

## 评审意见（不影响结论）

<!-- 可选：写给人看的解释、后续建议。这一节不做机器校验。 -->

## 评审发现

<!--
两种写法二选一，都过；写成「已逐条确认，没有问题」不过。

(A) 零发现 —— 必须写明查证范围，至少 3 处证据（文件:行 / ID / cmd:）
零发现。查了 <哪几处>、<为什么它们没问题>：
- `tests/qa/functional/<feature>/02-functional-cases.md` 全文逐行比对 AC 与 OBL
- `tests/qa/reports/<feature>/coverage-obligations.md` 的 uncovered 一节为空
- `cmd: python3 scripts/derive-obligations.py <feature> --strict` 退出码 0

(B) 有发现 —— 每条都要带级别（P0/P1/P2/Blocker）+ 证据指针
- [P1] <问题一句话>。证据：`tests/qa/functional/<feature>/02-functional-cases.md:34`
- [P2] <问题一句话>。证据：TC-XXX-005
-->

## 结论

- 评审结论: Pass        <!-- 只能有一个词：Pass / Revise / Blocked -->
```

## 三条硬约束背后的理由

| 约束 | 拦的是什么 | 怎么绕过（不允许） |
| --- | --- | --- |
| `--reviewer` 必填且 ≠ 被审节点作者 | 同一作者自审：结论必然与自己的产出一致 | 换个大小写、加个空格写自己 —— 身份已归一化，绕不过 |
| 每行检查项带证据指针 | 「已确认 / 符合规范」式空断言，看不出真查过 | 引用不存在文件或不存在 ID —— 会逐个核实 |
| 零发现必须写查证范围 | 零发现被当成本轮没有风险 | 只写「没有发现问题」—— 证据不足 3 处直接拒 |

## 命令

```bash
# 1) 被审节点完成时声明作者（case-design / execution-design 必填）
./scripts/qa.sh complete <feature> case-design --artifact <path> --author <作者 id>

# 2) 评审文档写完，先自检
./scripts/qa.sh check-review <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md \
  --reviewer <评审人 id> --decision Pass

# 3) 通过后推进状态机
./scripts/qa.sh complete <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md \
  --reviewer <评审人 id> --decision Pass
```
