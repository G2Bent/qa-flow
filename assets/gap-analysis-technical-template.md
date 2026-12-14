# Gap analysis: <feature> (technical requirement)

> A technical requirement **often has no PRD**, and that is normal. The baseline is the API contract,
> the technical proposal or the code diff, not product clauses.
> The requirement text itself still has to be recorded under product/prds/technical/<feature>.md —
> that file is where this chain starts.

- Requirement type: technical
- Requirement source: product/prds/technical/<feature>.md
- Baseline: <API contract doc / section n of the proposal / PR diff / schema change>
- Raised by: <backend / architecture / SRE>
- Accepted by: <requester + QA>
- When there is no PRD: <state what counts as the source of truth — who reviewed it and where the
  conclusion is recorded, e.g. "the technical review on 2026-12-10 is the baseline">

## Gap list

> Two lines for a technical requirement:
> (1) spec → implementation: behavior the proposal promises, is it there
> (2) implementation → spec: what the code does on the side (side effects, implicit degradation, silent fallbacks)
> Plus one more: **compatibility** — will old data, old clients or old callers be broken.

| Clause | Spec | Implementation today | Verdict |
| --- | --- | --- | --- |
| SPEC-01 | <spec point> | <code / API today> | consistent / **gap**: <what exactly is missing> |

## Risks

- **Compatibility**: <old data, old clients, dual-write/dual-read consistency during rollout; what
  happens without a rollback path>
- **Degradation and fallbacks**: <does a failure raise or degrade silently; which defects become
  "looks fine" thanks to silent degradation>
- **Observability**: <which logs or metrics locate the problem; add them first if missing>

> These three are mandatory risk statements for a technical requirement; without them the review
> never happened.

## Open questions

| ID | Question | Impact | Who confirms |
| --- | --- | --- | --- |
| Q1 | <e.g. does old data need backfilling, and how do reads behave during the backfill> | <which API cases are affected> | <backend owner> |
