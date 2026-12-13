# 用例评审（设计阶段）：图文社区 rednote-lite

- 评审对象: `tests/qa/functional/rednote-lite/02-functional-cases.md`
- 评审人: review-agent-b
- 被审节点作者: author-agent-a
- 评审日期: 2026-12-13

## 检查项

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 条款覆盖完整性 | 通过 | `tests/qa/reports/rednote-lite/coverage-obligations.md`；`cmd: python3 scripts/derive-obligations.py rednote-lite` 输出 21/21 |
| 行为模型义务落地 | 通过 | `tests/qa/functional/rednote-lite/00-behavior-model.yaml` 派生 21 条，uncovered 0 |
| 用例表格式与场景类型 | 通过 | `tests/qa/functional/rednote-lite/02-functional-cases.md:14` 起为 10 列；场景类型仅取 4 个合法值 |
| 边界与非法输入覆盖 | 通过 | TC-RN-016 / TC-RN-017 / TC-RN-018 / TC-RN-019 覆盖评论 1 字、200 字、空白、201 字 |
| 执行归属无待定 | 通过 | `tests/qa/functional/rednote-lite/04-execution-manifest.json` 中 23 条均落到 playwright 或 pytest |
| 断言可观测 | 通过 | TC-RN-011 要求用请求监听证明「没发请求」；TC-RN-014 要求直查接口而非只看前端 |
| 待确认项是否阻断 | 通过 | `tests/qa/functional/rednote-lite/01-gap-analysis.md` 的 Q1~Q4 不阻断设计，仅 Q1/Q4 阻断发布结论 |

## 评审意见（不影响结论）

- TC-RN-003 与 TC-RN-006 都验排序，一个走 UI 一个走接口：UI 验「看到什么」，接口验「返回什么」，不能互相替代。
- TC-RN-011 必须用 `page.on('request')` 证明没发请求，用「提示出现」只能证明前端拦了。
- TC-RN-012 与 TC-RN-014 合并会丢掉缓存层风险（`react_state`），保持拆分。
- TC-RN-021 与 TC-RN-022 分别验后端拒绝与前端提示：前端置灰不等于后端拦住。
- 建议新增（本轮不做，登记为后续）：多用户隔离专项（alice 点赞不影响 bob 的 liked 状态）。

## 评审发现

零发现。判断依据：把上面 7 项逐条对到证据上，没有找到与 PRD / 行为模型冲突的用例，也没有找到无法断言的预期结果。查证范围：

- `tests/qa/functional/rednote-lite/02-functional-cases.md` 全文 23 行，逐行比对 AC 与 OBL 引用
- `tests/qa/reports/rednote-lite/coverage-obligations.md` 的 uncovered 一节为空
- `cmd: python3 scripts/derive-obligations.py rednote-lite --strict` 退出码 0
- `cmd: ./scripts/qa.sh lint-manifest tests/qa/functional/rednote-lite/04-execution-manifest.json`

零发现不等于没问题，只代表按这 7 个维度、对着上述 4 处证据没有找到问题。

## 结论

- 评审结论: Pass
- 允许进入开发与执行设计
