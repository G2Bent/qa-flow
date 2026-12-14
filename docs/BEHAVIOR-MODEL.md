# The behavior model: why it exists and how to write one

## The problem it solves

A case set is always a subset of the set that *should* be tested, and that larger set is impossible to enumerate
by hand — think of filters and you forget sort; think of sort and you forget "the paging cursor expires after
re-sorting". Every attempt to add another case type is still missing one shape nobody imagined.

The behavior model takes the opposite route: **do not enumerate cases; declare the controls and the constraints
and let the machine mechanically derive what must be verified.**

```
requirement clauses -> 00-behavior-model.yaml (controls + invariants) -> derive-obligations emits obligations
        -> every case names its OBL-id in the "user story" column -> coverage is reconciled mechanically
```

One `exclusive_enum` with 3 values makes the machine think of "the behavior of each value" plus "how the values
transition", six obligations in all. One `toggle` yields on / off / persist directly — and persist is the one people
forget most often.

## Where it lives, and the commands

```bash
tests/qa/functional/<feature>/00-behavior-model.yaml     # fixed path (the 00- prefix marks a meta file)

python3 scripts/derive-obligations.py <feature> --init    # emit an annotated skeleton
python3 scripts/derive-obligations.py <feature>           # see how many were derived and covered
python3 scripts/derive-obligations.py <feature> --strict  # exit 1 on any uncovered obligation (most used for self-checks)
python3 scripts/derive-obligations.py <feature> --out tests/qa/reports/<feature>/obligations.md
```

Template: `assets/behavior-model-template.yaml`; a complete runnable example: `assets/behavior-model.example.yaml`.

## Five control kinds — do not force a fit

| kind | What it derives | When to use it | Cost of misusing it |
| --- | --- | --- | --- |
| `exclusive_enum` | N static values plus transition edges | the values **really do switch** between each other (None / Applied / Expired) | `transitions: full` explodes with large N; use `representative` |
| `variant_set` | N independent variants | N mutually independent shapes (5 file formats, 3 currencies) | forcing an enum invents N×(N-1) phantom transition obligations |
| `toggle` | on / off / persist | a boolean switch | hand-written cases almost always miss persist |
| `number_input` | in-range works + out-of-range rejected on both sides + non-numeric / empty | a number the user can type | declaring only max derives only the max side; `source: derived` skips the two invalid-input obligations |
| `capacity` | up to the limit works / the frontend blocks beyond / the backend rejects beyond | capacities, counts, quotas | verifying only the greyed-out button passes even when the backend fails to reject |

Given no slot for a shape, people force a fit — and a forced fit creates **fake gaps**, which are worse than no
gaps at all: they bury the real ones in noise.

## Three slots that are easy to forget

- `effect_chains`: does a configuration change actually take effect at runtime? Persisting correctly is not the
  same as behaving correctly, and that mismatch is the most expensive class of bug. With a cache layer, write
  `cache:`, and an extra "cache invalidation" obligation is derived.
- `events`: subscribable events derive both directions — "subscribed -> received" and "not subscribed -> not
  received". Verifying only the first hides double-delivery.
- `lifecycle_events`: events that merely *happen* (a file was archived, a parse failure was quarantined); there is
  no "not subscribed" side, so using `events` for them creates fake gaps.

## Hard rules

1. The only allowed top-level keys are: `feature` / `jira` / `controls` / `effect_chains` / `events` /
   `lifecycle_events` / `invariants` / `waivers` / `notes`. A wrong key **fails loudly** instead of being silently
   ignored.
2. Every control needs `id` and `kind`; every `invariants` entry needs `id` and `text` (`CON-xxx` ids are the
   convention).
3. Deriving zero obligations means the model is not acceptable and the node does not pass.
4. Cases for new requirements **must name an OBL-id explicitly**. The `matches` keyword rule only backstops
   pre-existing requirements and breaks the moment the wording changes (a coverage report marks those `via=keyword`).
5. A waiver needs `obligation` + `reason` + `approved_by` (plus `date`), and the reason cannot be a refusal such as
   "cannot do it / none". A waiver means "not this round, because X, and it gets covered then", not "we skip it".

## Error-to-fix reference

| Message | Cause | Fix |
| --- | --- | --- |
| `unknown top-level key` | a typo or an unsupported slot | follow the allowed list above; use `variant_set` for "format families" |
| `derived 0 obligations` | `controls` written as comments, or everything skipped | at least one control with a legal kind |
| `N obligations uncovered` | the case rows' user-story column holds no OBL-id | write that obligation id into the matching case row |
| `case row dropped with only N columns` | the case table has fewer than 9 columns (the spec is 10) | fill all 10, in the order shown in `assets/functional-cases-template.md` |
