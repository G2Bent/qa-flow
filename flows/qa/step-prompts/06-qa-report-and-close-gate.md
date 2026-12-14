# Step Prompt

Goal: consolidate the final QA result, produce the QA report, and check whether this feature satisfies the close gate.

## Core principle: if the PRD and the cases cover it and it did not pass, it is a bug

The report never hides problems behind vague labels such as "risk", "environment limitation" or "insufficient
data". The test is simple:

- the PRD defines the behavior + a case verifies it + verification did not pass → **a bug**
- what differs is the bug's **cause class**, not whether it counts as a bug

## Requirements

1. consult all of:
   - `04-qa-execution-full/result.md`
   - `05-fix-until-full-green/result.md` (watch the `escalated` items especially)
   - the results of every related QA step in this run
   - the qa-design-review result.md (for risk items and open questions, when present)
   - `02-qa-execution-review/result.md` (for its risk items)
   - `.agents/skills/qa-skill/sub-skills/qa-report/SKILL.md`
2. use `qa-report`.
3. output the `QA Gate` before any QA action.
4. run before executing:
   - `scripts/qa.sh enter <feature_slug> report`
5. produce the final QA report, which must contain these sections:
   - Test scope
   - Execution profile
   - Coverage summary
   - Mapping drift
   - Test results
   - **Bug list** (the core section)
   - **Upstream risk summary**: trace each risk, test assumption and open question from the review steps, marking it `resolved / still open / escalated`
   - **Fix log for this round**: cite the fix step's record, marking the `escalated` items explicitly (three rounds of repair without resolution; needs human inspection)
   - **Assertion-strength lint summary** (mandatory): run `npx tsx scripts/lint-spec-assertions.ts --json` and record the mode plus the delta against the baseline (only the three minimal lints F1/F2/F12). See [`.agents/skills/qa-skill/references/core/assertion-strength.md`](../../../.agents/skills/qa-skill/references/core/assertion-strength.md) §4.
   - Uncovered and skipped items
   - **Unverified dimensions** (mandatory whenever `Test scope` names anything out of scope): one row per excluded
     quality dimension — why it is not verified, what a defect there would leak, **who accepted the risk**, and what
     would force a re-test. `can-close` blocks the report when this table is missing or a row has no owner
   - Release verdict

## Bug list rules

6. **Every case that did not pass verification is a bug.** That includes:
   - cases whose automation failed
   - cases that could not be verified sufficiently for lack of test data
   - cases whose feature does not work because the backend did not implement an API parameter
   - cases whose feature is unavailable because a dependent module is not integrated
   - cases that cannot work because a connector capability is missing

   If the PRD defines it and a case covers it, and the result is not an explicit pass, it goes into the bug list.

7. Every bug lists:
   - Case ID
   - case title
   - priority
   - module
   - the cause class (table below)
   - a concrete cause description
   - who must act (frontend / backend / QA / data preparation)

8. **Cause classes**:

   | Class | Meaning | Example |
   | --- | --- | --- |
   | `missing_test_data` | the test environment lacks the data needed to verify | no unpaid orders, no orders with a return |
   | `backend_not_implemented` | the backend API does not implement what the PRD requires | GraphQL has no search/filter parameter |
   | `frontend_not_implemented` | the frontend does not implement what the PRD requires | the UI entry exists but is not wired |
   | `dependency_not_integrated` | a dependent module is not integrated | the returns module is missing, the shipment module is missing |
   | `connector_limitation` | an upstream connector cannot do it | the connector does not support tag filtering |
   | `assertion_failure` | an assertion failed during automation | selector mismatch, value off expectation |
   | `test_infra_issue` | test-infrastructure problem (not a product bug) | stale Playwright selector, insufficient wait |

   Note: only `test_infra_issue` is not a product bug. Every other class is a product-side problem.

9. Group the bug list by cause class, with a count per group:

   ```markdown
   ## Bug list

   ### backend_not_implemented (5 bugs)

   | Case ID | Title | Priority | Module | Concrete cause | Owner |
   | --- | --- | --- | --- | --- | --- |
   | TC-OSR-002 | search by order no | P0 | Search | the GraphQL orders query has no search parameter | backend |
   | ... | | | | | |

   ### missing_test_data (9 bugs)

   | Case ID | Title | Priority | Module | Missing data | Owner |
   | --- | --- | --- | --- | --- | --- |
   | TC-OL-VIEW-003 | Unpaid tab | P0 | Views | no unpaid orders | data preparation |
   | ... | | | | | |

   ### Bug summary

   | Cause class | Count | Owner |
   | --- | --- | --- |
   | backend_not_implemented | 5 | backend |
   | missing_test_data | 9 | data preparation |
   | connector_limitation | 3 | backend / platform |
   | test_infra_issue | 0 | QA |
   | **total** | **17** | |
   ```

10. **Release verdict rules**:
    - the verdict never claims more than the scope verified: state it as "pass **within the declared scope**" and
      point at `Unverified dimensions`. Zero failed cases in a narrow scope is not evidence about the excluded
      dimensions (performance, security, cross-browser, mobile, persistence are the usual ones)
    - the bug list contains `backend_not_implemented` or `frontend_not_implemented` → the verdict must be **Not Pass**
    - the bug list contains only `missing_test_data` → **Conditional Pass**, stating "re-verify after adding the data"
    - the bug list contains only `test_infra_issue` → **Pass** is allowed, stating "test infrastructure to be fixed, functionality unaffected"
    - an unaccepted `escalated` item → the verdict may not be `Pass`

11. When done, run:
    - `scripts/qa.sh complete <feature_slug> report --artifact <path> --manifest <path>`
12. Finally run:
    - `scripts/qa.sh can-close <feature_slug>`
13. Write the QA report path, the close-gate result and any blocker into the step's `result.md`.
