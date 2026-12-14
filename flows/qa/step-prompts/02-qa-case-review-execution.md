# Step Prompt — qa-case-review-execution

Goal: run the `Execution review` over the execution design and decide whether it may enter `qa-automation`.

## Authoritative rules (not repeated here; on conflict these win)

- `.agents/skills/qa-skill/SKILL.md`
  - §QA Gate, §script entry points, the review decision set (Pass / Revise / Blocked).
- `.agents/skills/qa-skill/sub-skills/qa-execution-review/SKILL.md`
  - the review checklist and how the verdict is written (including the `## Verdict` section and the single-token rule).

## Required reading

1. `01-qa-execution-design/result.md`
2. the execution design document
3. the manifest, field matrix and automation mapping

## Process constraints for this step

1. use the `qa-execution-review` sub-skill.
2. output the `QA Gate` before any QA action.
3. run `scripts/qa.sh enter <feature_slug> case-review-execution`.
4. verdict semantics:
   - `Pass` only means the next QA node may start; it **does not** mean the feature is done or shippable.
   - `Revise` must carry change instructions and send the work back to `qa-execution-design`.
   - `Blocked` must state the blocker and its blast radius.
5. the review artifact's `## Verdict` section should contain exactly one legal token (`Pass` / `Revise` / `Blocked`); otherwise qa.sh requires an explicit `--decision`.
6. when done, run `scripts/qa.sh complete <feature_slug> case-review-execution --artifact <path> --decision <Pass|Revise|Blocked>`.
7. write the verdict, the main problems and any blocker into the step's `result.md`.
