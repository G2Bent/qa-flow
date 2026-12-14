# Step Prompt — qa-fix-until-full-green

## Goal

Fix the **product code** (frontend / backend / schema / SDK integration) based on the QA execution result, until
the `full` profile passes.

When the product behaves correctly and the test is wrong (a stale selector, an expectation that disagrees with the
PRD), fix the test too — but that is the **second-best option**.

Only after **three rounds of real repair** have all failed may a failure point be marked `escalated`.

---

## 1. Scope authorization, stated explicitly

### Files you are authorized to change in this step

- `apps/frontend/**` (components / hooks / pages / types / styles)
- `apps/backend/**` (including the GraphQL schema, resolvers, gqlgen generated code, the SDK integration layer)
- `apps/contracts/**`
- `tests/**` (Playwright specs / HTTPRunner YAML / fixtures)
- the related manifest / test-data / seed files
- supporting source: env generation scripts, build configuration, dev tooling

**Ambiguous cases default to allowed.** If a change introduces a regression, revert or change approach in a later
round — do not refuse to act because "it might affect something else".

### Explicitly forbidden behavior

- marking `escalated` in round 1 without writing a diff
- hedging with "the root cause is in X so it is out of this step's scope"
- changing a test without re-verifying that the product semantics are still correct (violates the R3 weak-assertion list in automation-common-standards)
- using "cross-SDK / cross-repo / cross-team" as a reason not to change anything
- **completing after only touching `tests/`** — before completing, `git diff --stat HEAD -- apps/` must be non-empty (unless every failure point is proven to be a test bug)

---

## 2. Repair priority and diagnosis order

### Priority
```
product code fix  >  test code fix  >  escalated
```

### Diagnosis order

When a test fails, ask in this order:

1. **read the test**: which UI element / API field / behavior semantics does it check?
2. **read the PRD and the execution design**: should this behavior exist per the PRD?
3. **judge the fault point**:

| Situation | What to fix |
| --- | --- |
| the PRD requires it + the test is correct + the product does not implement it | **a real product bug**, fix `apps/` |
| the PRD requires it + the test is wrong (stale selector / expectation) | fix `tests/`, and explain in result.md how it maps to the execution design |
| the PRD does not require it + the test demands it | the test is surplus; change or delete it |
| the PRD requires it + the dependent module is not integrated | stub it or state it explicitly in product code — **not a reason to escalate** |

### Default bias

80% of failures are product problems. Faced with one, the first reaction should be "what is missing in the
product", not "what is wrong with the test".

---

## 2a. Rerun scope protocol (avoid a full run every round)

Every round's verification **must be an incremental rerun**, otherwise step 05 becomes a black hole of step 04 × N
full runs. The protocol is driven by `scripts/qa.sh rerun-failed`:

### Inside rounds 1 / 2 / 3 (incremental)

```bash
scripts/qa.sh rerun-failed <feature_slug>
```

The script prints the standard command and **runs only the previously failing tests**:

- Playwright: `cd tests/e2e && npx playwright test --last-failed`
- HTTPRunner: `hrp pytest <the failing yaml paths>` (extracted from the failed rows of the latest execution report)

### Final verification (exactly once, before wrapping up)

When all rounds are done and just before the §6 wrap-up self-check, run one complete full profile **exactly once**:

```bash
scripts/qa.sh rerun-failed <feature_slug> --final
```

The script prints:

- `hrp pytest tests/integration/<domain>/`
- `npx playwright test`

Only this full run's result is the basis for `qa.sh complete execution --profile full`.

### Hard constraints

- inside rounds 1/2/3 **never** run the complete `npx playwright test` or the complete `hrp pytest tests/integration/<domain>/`
- the final full run **must happen and only once**; after it you may not return to a repair round (if it fails, open a new round and charge the evidence to `escalated`)
- in result.md's repair log, every round row must state whether it was `--last-failed` or `--final`

---

## 3. The three-round circuit breaker (strict form)

At most 3 rounds per failure point. Each round is:

> **"write a code diff → run the failing test (`--last-failed`, see §2a) → record the result in result.md"**

### Round rules

- **Round 1**: must produce at least one **real file diff** under `apps/` or `tests/` (not whitespace, not comments only). Rerun the test before the round ends.
- **Round 2**: must switch to **another approach** (a different file, a different abstraction layer), not a minor tweak of round 1 (line-offset shifts, renaming a variable). Rerun at the end.
- **Round 3**: the last attempt; switch approach again. Rerun at the end.

### What does not count as a round

- rerunning the test without touching code
- changing only an environment variable or seed data (unless the failure itself is a data issue)
- only adding `waitForSelector` / `await page.waitForTimeout` timing fixes for flakiness — those must be declared explicitly as a "test-infra fix" stating that product truth is unaffected

### Escalation trigger

**Three rounds, all with diffs, all rerun, all still failing** → escalation becomes allowed.

---

## 4. Hedge-phrase blacklist

These phrases in result.md are treated as **laziness signals** and the work is sent back:

- "the root cause is in the backend / frontend / SDK so it is out of this step's scope"
- "cross-SDK boundary" / "cross-repo" / "cross-team collaboration"
- "needs a product owner decision" / "needs a separate PR"
- "not fixed for now" / "for a later build" / "handled as a follow-up"
- "beyond round 1 / this step's budget"
- "treated as technical debt" / "documented in the backlog"

### The only legal use
**After three round diffs have been submitted**, as **background context** inside an escalated item's "suggested
direction for human inspection". Never as a reason to escalate.

---

## 5. Escalation evidence threshold

Every escalated item must give three separate diff attempts in result.md:

```markdown
| Failure point | Round | Fix content | Result |
| --- | --- | --- | --- |
| TC-XXX | 1 | `apps/frontend/src/a.tsx:L42-L58` change X | still failing: <concrete error> |
| TC-XXX | 2 | `apps/backend/internal/.../b.go:L100-L110` switch to approach Y | still failing: <concrete error> |
| TC-XXX | 3 | `apps/backend/schema.graphql:L5` last attempt Z | still failing -> escalated |
```

### Hard requirements

- each row's `Fix content` must name **a concrete file path** and describe the change
- empty rows, "cannot fix", "out of scope", "needs assessment" are **not legal rows**
- **at least 2 of the 3 rows** must touch `apps/` code (a real product bug cannot be dodged entirely through test changes)

---

## 6. Wrap-up self-check (terminal validation)

Before writing the "final state", paste the following into result.md. Without it, or if it fails a rule, completing is refused.

### 6.0 The final full run record (§2a mandatory)

Paste the two commands run by `scripts/qa.sh rerun-failed <feature_slug> --final` and their result summaries:

```markdown
| Stage | Command | Result |
| --- | --- | --- |
| HTTPRunner (final) | `hrp pytest tests/integration/<domain>/` | pass N/M, failed K |
| Playwright (final) | `npx playwright test` | passed N, failed K |
```

Rules:
- **a missing final section** → completing is refused; run `--final` once
- a repair round after the final run → run final again; **an earlier final result may not close the work**

### 6.1 The `git diff --stat` output

```bash
git diff --stat HEAD -- apps/
```

Rules:
- **empty output** + **escalated > 0** → go back to `## 1. Scope authorization`, stated explicitly, and keep fixing product code
- non-empty output, or every failure point proven to be a test bug → pass

### 6.2 The final count table

```markdown
| Metric | Value |
| --- | --- |
| HR testcase pass | N/M |
| PW passed | N |
| PW failed | M |
| escalated | K |
| PW failed == escalated ? | yes / no |
```

Rules:
- `PW failed` must equal `escalated` (every failure must appear in the escalation list; no hidden failures)
- when `escalated > 2`, explicitly answer: "why can rounds 4-5 not be added? what is the concrete constraint?"

---

## 7. result.md output format

```markdown
## Repair log

| Failure point | Round | Fix content (file:line + change) | Rerun mode | Result |
| --- | --- | --- | --- | --- |
| TC-A | 1 | `apps/frontend/OrderList/index.tsx:L85` pass the filter into useOrders | `--last-failed` | passed |
| TC-B | 1 | `apps/backend/schema.graphql:L20` add totalOrders field | `--last-failed` | still failing: gqlgen regenerate error |
| TC-B | 2 | `apps/backend/.../resolver.go:L55` hand-written resolver bypass | `--last-failed` | still failing: type mismatch |
| TC-B | 3 | `apps/backend/.../mapper.go:L90` add the field mapping | `--last-failed` | still failing -> escalated |
| Full verification | final | -- | `--final` | PW passed 75 / failed 3 (= escalated) |

## Wrap-up self-check

### git diff --stat HEAD -- apps/

<the bash output>

### Final counts

| Metric | Value |
| --- | --- |
| PW passed | 75 |
| PW failed | 3 |
| escalated | 3 |
| PW failed == escalated | yes |

## Final state

- full profile: passed / not passed (M still failing)
- fixed: N failure points (list the case ids)
- escalated: K failure points (with the "why not rounds 4-5" explanation when K > 2)
- blocked: 0 (no environment or dependency blockers)
```

---

## 8. Common traps (the self-check list)

If at any point you catch yourself doing one of these, **stop and reread `## 1. Scope authorization`**:

- reading the test and concluding "the locator is wrong" — the right first question is "does the product have this element? if not, add it"
- changing the test until it passes without re-verifying that the product really matches the PRD
- fearing "a large product change" — fear is not a reason to escalate; only code changed and still failing is
- escalating one item and then escalating the next similar root cause by momentum — **each item needs its own three rounds**
- drifting into "summary mode" at the end of the conversation while failures remain — with `escalated > 2`, **wrapping up is forbidden**
- flinching at "generated code / gqlgen" — generated code is still code, and it can be changed

---

## 9. Execution requirements

1. consult all of:
   - `04-qa-execution-full/result.md`
   - the results of every related QA step in this run
   - the implementation material of the system under test (code base / API docs / data model) — read it per your project's own agent guard rules
2. **repair goal**: the `full` profile passes, or the escalation evidence threshold (§5) is met plus the wrap-up self-check passes (§6)
3. every adjustment must be written back into `result.md`:
   - the repair log (§7)
   - the wrap-up self-check (§6)
   - the final state
4. code changes must be verified by tests in the same run. "Theoretically fixable, not actually tested" claims are **not accepted**.
5. whenever unsure whether a file may be changed, the default is **yes**.
