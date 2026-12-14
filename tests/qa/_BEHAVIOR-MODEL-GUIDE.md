# The behavior-model guide

> One `tests/qa/functional/<feature>/00-behavior-model.yaml` per feature.
> **It is not a case set; it is the mechanical source of "what must be tested".**
>
> Origin: a requirement kept escaping coverage — switching a scope from Specific to All stopped triggering the
> other statuses, a pending threshold had zero coverage, "select at least one" had no case guarding it, and the
> backend accepted 15 while the frontend stopped at 10. The root cause was not one missing case, it was that
> **coverage was asserted by a human and could not be verified** — so gaps were invisible and risk was
> unquantifiable. Patch-style lint rules can never catch up: whatever class I guess becomes a rule, and whatever I
> fail to guess still slips through.

## Where it sits in the flow

```
gap-analysis → behavior-model → case-design → case-review-design → …
                    ↑                ↑
              modeling (this doc)   gate: uncovered > 0 does not pass
```

Getting started:

```bash
python3 scripts/derive-obligations.py <feature> --init   # emit the scaffold
python3 scripts/derive-obligations.py <feature>          # see how many obligations were derived
```

## What to extract from a requirement (7 element classes)

While reading a PRD or design, **look only for these 7 classes; do not think about cases yet**:

| # | Element | Signal in the text | Derived automatically |
| --- | --- | --- | --- |
| 1 | `exclusive_enum` | radio groups, mutually exclusive values, mode switches | N static values + **transition edges** |
| 2 | `toggle` | switch, checkbox, enable/disable | on / off / persist |
| 3 | `number_input` | numeric field, threshold, duration, count | bounds / out of bounds / non-numeric / empty |
| 4 | `capacity` | "up to N", maximum, quota | up to the limit / frontend blocks beyond / **backend rejects beyond** |
| 5 | `events` | a business event that notifies, pushes or calls back | subscribed -> received / **not subscribed -> not received** |
| 6 | `effect_chains` | who consumes a configuration change, and whether a cache sits between | **actually takes effect** / cache invalidation / each consumer sees the new value |
| 7 | `invariants` | hard constraints: "must", "at least", "is not allowed", "上限" | one obligation per entry |

**The bolded halves are the ones history actually missed.** Transition edges were missed once (a customer reported
it after release), the backend rejection beyond the limit once, "not subscribed must not receive" once, and
"actually takes effect" once (the deep cause of that bug).

## Three hard rules

**1. A transition edge is verified by behavior, not by UI**

`transition_behavior: true` means: after switching the value, **the push or trigger behavior changes with it**.
Verifying only "the matching block expands and the others collapse" is not coverage — that is exactly how the
production bug got through: a case verified that the three values were mutually exclusive in the UI while nothing
verified whether behavior followed the switch.

**2. Persisting correctly is not behaving correctly**

Every configuration-class element must declare an `effect_chains` entry: where the config is written, who reads it,
and whether a cache sits in between. "Read the config back after the change and it is correct" is only the first
layer; an `effect_chain` obligation demands proof that **runtime behavior actually changed**.

**3. Cases for new requirements must reference an OBL-id directly**

Coverage can be decided two ways:

| Way | When to use it | Risk |
| --- | --- | --- |
| **Explicit**: the case row names `OBL-xxx` | **always, for new requirements** | none |
| Keyword: the model's `matches` rules | only when retrofitting a model onto existing requirements | breaks the moment the wording changes; too loose fakes coverage, too tight fakes a gap |

Coverage reports mark those `via=keyword`: seeing that means the coverage verdict is fragile.

## The schema is strict (a wrong key errors instead of being ignored)

Controls always live under `controls:` and carry a `kind:`. The only legal top-level keys are:
`feature` / `jira` / `controls` / `effect_chains` / `events` / `lifecycle_events` / `invariants` / `waivers` / `notes`.

Before this was enforced, writing `controls` as `toggles:` / `number_inputs:` was **silently ignored** — the model
looked filled in while deriving 0 obligations; and an `invariants` entry missing `text` threw a raw KeyError
traceback. Both now fail loudly with `exit 2` (coverage under a structural error is untrustworthy, so the tool
refuses to print a fake number).

In `number_input`, the `domain` **needs both `min` and `max`**: declaring only `min` derives only the lower bound,
leaving upper-bound overflow with zero coverage.

## Model completeness: reconcile the requirement's enumeration against the controls

**The obligation mechanism guarantees "every modeled element has a case"; it does not guarantee "every element in
the requirement got modeled".**

Measured on one requirement: modeling it twice produced **22 obligations versus 47** — a factor of two. Everything
missing was a control listed in the requirement's enumeration tables but absent from the model (three tag-input
values, three time formats, four required-field error shapes, two sort values, pagination buckets). The points were
documented, the model did not declare them, so no obligation was derived and **coverage was unprovable**.

So the requirement document's enumeration tables now take part in reconciliation: `derive-obligations.py` scans
`00-*.md` for tables whose headers mention enumeration, value domain or value range, and matches each row label
against the model's `controls[].id/name` both ways (substring plus a bigram overlap of at least 0.5, tolerating
wording drift such as "file family" versus "file format family"). A mismatch means `exit 2` — either add the
control or reword the requirement to explain why it is not modeled.

Measured: adding the six controls the check surfaced took obligations from 22 to 37, and the existing 49 cases
covered all 15 newly derived ones — **the coverage number did not change; its provability did**. Adding
`lifecycle_events` took it from 37 to 41.

## Lifecycle events are not subscribable events

`events:` means **subscribable** events, deriving both "subscribed -> received" and "not subscribed -> not
received". "A file was imported and archived" or "a parse failure was quarantined" are **lifecycle events** —
there is no "not subscribed" side. Misusing `events` invents fake gaps out of thin air (four of them in one redo).
Write those under `lifecycle_events:`, which derives "the outcome is observable when it happens" and "the outcome is
equally observable when it fails (never silently traceless)".

The pattern mirrors `variant_set`: **a missing slot in the type library leads people to misuse an existing slot,
and fake gaps drown the real ones.** When a derived obligation "does not look like something worth testing", suspect
a missing type before reaching for a waiver.

## What if something cannot be covered

Silently leaving it empty is not allowed. Either add a case or waive it explicitly in the model:

```yaml
waivers:
  - obligation: OBL-pending-time-subscription-on
    reason: the threshold minimum is one hour, so verification means waiting at least that long; deferred this round
    approved_by: <you>
    date: 2026-08-13
```

That makes risk explicit at delivery: **coverage rate + waiver list + uncovered list** — readable, weightable, and
handable to a PM for a decision.

## Let the obligation type library grow (the most important rule)

**Turn every bug that reached production into an obligation type, not just an extra case.**

Two types were added this way — `enum_transition` (transition edges) and `effect_chain` (effect chains) — and from
then on **every mutually exclusive control and every configuration item in every feature** benefited
automatically. This is the only mechanism that makes escaped defects converge; adding a case alone lets the same
shape return under a different name in the next requirement.

The procedure: production bug → decide which element class it belongs to → does that type already exist? (then the
model was incomplete, so fix the model) → not yet? (add a class to `derive()` in `derive-obligations.py` and the
whole repository benefits)

## Limits (do not expect it to catch everything)

This guarantees only that **structurally enumerable things are not missed**: values, toggles, input domains,
limits, events, effect chains, hard constraints.

It does **not** guarantee coverage of business semantics — "this status means something different under another
tab", "this count is computed differently per environment". Those still rely on domain judgment and review.

The model itself is also hand-written, so **a gap in the model still derives incomplete coverage**. Reverse
reconciliation (deriving the control list from the UI DOM or API fields, erroring when the implementation has
something the model does not) is planned but not built yet.
