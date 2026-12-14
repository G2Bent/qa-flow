# Sample reports

Two self-contained HTML files, generated from the `rednote-lite` demo that lives in
`examples/rednote-lite`. Open them directly in a browser — no server, no assets, no
network access needed. They exist so you can see the shape of the output before you
run anything.

| File | Produced by | What it shows |
| --- | --- | --- |
| `rednote-lite-full-qa-report.html` | `scripts/qa-html-report.py` | The end-of-run report: KPI cards (case total, pass rate, open defects, Lighthouse), count reconciliation, execution overview, per-priority pass rates, failure/skip detail, screenshots. Rendered from `result.md`, which the `report` node writes. |
| `rednote-lite-cases-review.html` | `scripts/gen-cases-report.py` | A filterable browser for the case inventory: filter by priority, scenario, module, execution owner; search by id or title. Produced automatically by `qa.sh` when the `case-design` node completes. |

Both are regenerated from source of truth — the report from `result.md`, the case
browser from `02-functional-cases.md` — so they are never hand-edited.

Regenerate them yourself:

```bash
python3 scripts/qa-html-report.py rednote-lite \
  --result tests/qa/reports/rednote-lite/result.md --date 2026-12-14
python3 scripts/gen-cases-report.py rednote-lite
```

Output lands in `tests/qa/reports/<feature>/`, which is git-ignored (a full run
produces tens of megabytes of screenshots and logs). The copies in this directory are
the only HTML kept in the repository, so a fresh clone can see the deliverable without
running the flow first.