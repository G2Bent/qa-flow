# Gap analysis: <feature> (product requirement)

> The baseline for a product requirement is a two-way alignment between the requirement and the
> design references / expected behavior.
> The three `##` sections (Gap list / Risks / Open questions) are a hard gate requirement; miss one
> and the node does not pass.

- Requirement type: product
- Requirement source: product/prds/product/<feature>.md
- Baseline: functional clauses AC-01 .. AC-<n> in section <n> of the PRD (when design references exist, add screen <x> of <link/path>)
- Raised by: <product manager>
- Accepted by: <product manager + QA>
- Design source: <Figma / Sketch / screenshot path; if none, write "no design references for this requirement, the clauses are the baseline">

## Gap list

> Walk all three lines, not only the first one:
> (1) requirement → design: what the requirement states, does the design show it (work missing)
> (2) design → requirement: what the design shows, is it authorized by the requirement (extra work = implicit requirement nobody accepts)
> (3) history: pitfalls from similar features, past incidents, regression surface

| Clause | Requirement | Current implementation / design | Verdict |
| --- | --- | --- | --- |
| AC-01 | <clause> | <which screen, how the implementation behaves today> | feasible / **gap**: <what exactly is missing> |

## Risks

- <trigger condition + consequence + why it happens; "keep compatibility in mind" is not a risk>
- <interaction risk when two rules fire together, e.g. the order in which "cap of 30" and "never above the subtotal" are applied>

## Open questions

> Every row states what it affects and who confirms it, otherwise it turns into "product said it is
> fine" the day before release.

| ID | Question | Impact | Who confirms |
| --- | --- | --- | --- |
| Q1 | <question> | <which case or field is affected> | <product manager> |
