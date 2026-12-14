# Case review template (used by both review nodes)

> Copy it to `tests/qa/functional/<feature>/03-case-review-design.md` (design review)
> or `tests/qa/functional/<feature>/06-case-review-execution.md` (execution review).
>
> This structure is **required by the gate**, not suggested: `scripts/qa.sh complete <feature>
> case-review-*` validates it item by item and refuses anything incomplete. Self-check it first —
> one second, no state change:
>
> ```bash
> ./scripts/qa.sh check-review <feature> case-review-design \
>   --artifact tests/qa/functional/<feature>/03-case-review-design.md \
>   --reviewer <reviewer id> --decision Pass
> ```

```markdown
# Case review (<design|execution> stage): <feature name>

- Reviewed artifact: `tests/qa/functional/<feature>/<artifact>.md`
- Reviewer: <reviewer id>          <!-- must equal --reviewer and differ from the reviewed node's author -->
- Author of the reviewed node: <author id>   <!-- must equal the author recorded by case-design / execution-design -->
- Review date: <YYYY-MM-DD>

## Checklist

<!-- At least 3 rows; the last cell of every row needs a verifiable evidence pointer, otherwise the whole node is rejected -->
| Check | Verdict | Evidence |
| --- | --- | --- |
| Clause coverage completeness | pass | `tests/qa/reports/<feature>/coverage-obligations.md`; `cmd: python3 scripts/derive-obligations.py <feature>` |
| Case format and scenario types | pass | `tests/qa/functional/<feature>/02-functional-cases.md:14` |
| Assertions are observable | pass | TC-XXX-011 asserts "no request was sent" through request interception |
| ... (expand per this stage's checklist) |  |  |

## Review notes (do not affect the verdict)

<!-- Optional: explanations for humans and follow-up suggestions. Not machine checked. -->

## Findings

<!--
Pick one of the two forms below; both pass. "Confirmed item by item, nothing wrong" does not.

(A) No findings — state the search scope, at least 3 evidence pointers (file:line / id / cmd:)
No findings. Checked <where>, and <why they are sound>:
- compared AC and OBL line by line across `tests/qa/functional/<feature>/02-functional-cases.md`
- the uncovered section of `tests/qa/reports/<feature>/coverage-obligations.md` is empty
- `cmd: python3 scripts/derive-obligations.py <feature> --strict` exited 0

(B) Findings — each carries a severity (P0/P1/P2/Blocker) plus an evidence pointer
- [P1] <one sentence>. Evidence: `tests/qa/functional/<feature>/02-functional-cases.md:34`
- [P2] <one sentence>. Evidence: TC-XXX-005
-->

## Verdict

- Decision: Pass        <!-- exactly one word: Pass / Revise / Blocked -->
```

## Why the three hard constraints exist

| Constraint | What it blocks | How people try to bypass it (not allowed) |
| --- | --- | --- |
| `--reviewer` is required and must differ from the reviewed node's author | self-review: the conclusion always agrees with the author's own artifact | changing case or adding a space to spell your own id — identities are normalized, so it fails |
| every checklist row carries an evidence pointer | "confirmed / conforms to spec" assertions that prove nothing was checked | citing a file or id that does not exist — each is verified |
| no findings require the search scope | zero findings presented as zero risk | writing only "found nothing" — fewer than 3 evidence pointers is rejected |

## Commands

```bash
# 1) declare the author when the reviewed node completes (required for case-design / execution-design)
./scripts/qa.sh complete <feature> case-design --artifact <path> --author <author id>

# 2) self-check the review document before completing it
./scripts/qa.sh check-review <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md \
  --reviewer <reviewer id> --decision Pass

# 3) advance the state machine once it passes
./scripts/qa.sh complete <feature> case-review-design \
  --artifact tests/qa/functional/<feature>/03-case-review-design.md \
  --reviewer <reviewer id> --decision Pass
```
