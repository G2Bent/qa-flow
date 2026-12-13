# tests/qa/reports/

一个 feature 一个目录，放**跑完之后的证据**。这里是「结果」，不是「设计」——设计在 `tests/qa/functional/<feature>/`。

```
tests/qa/reports/<feature>/
  result.md                 逐条用例的实测结论（带载荷证据，不接受「PASS + 单号」）
  ALL-CASES.md              由功能用例 md 合并生成（gen-cases-report.py）
  coverage-obligations.md   条款 / 义务 / 用例的覆盖对账
  baseline-diff.md          before/after 行为快照差异
  baselines/
    before.json
    after.json
  *.html                    可视化报告（本地生成，默认不入库）
```

## 规则

- `result.md` 里每条用例必须写**实际观测到的值**，以及期望值来自哪条条款
- 非预期基线差异必须为 0；有差异就要么修，要么在 `result.md` 显式登记为已知变更
- 报告路径显式传给 `complete report --artifact <path>`，`can-close` 会核对
- 生成的 HTML 报告是本地产物，不入库；需要分享时上传后把链接写进报告

## 相关命令

```bash
./scripts/qa.sh can-close <feature>          # 12 条 close-gate 逐条判定
python3 scripts/gen-cases-report.py <feature>
python3 scripts/qa-html-report.py <feature>
```
