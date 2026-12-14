# Behavior snapshots and the diff gate

> One `tests/qa/functional/<feature>/00-baseline-probes.yaml` per feature. Tool: `scripts/baseline.py`.

## Why it exists

Missed coverage means **the case set ⊂ the set that should be tested**, and that larger set **cannot be
enumerated** — adding more case types (transition edges, boundaries, silent degradation ...) always leaves one
shape nobody imagined, because every type was reverse-engineered from a bug already seen.

Diffing is the only mechanism that also works on **unknown shapes**:

> do not declare "how it should be"; only declare "**anything the requirement did not ask to change must not change**".

It requires nobody to enumerate cases.

**Evidence**: a production bug where switching a scope from Specific to All stopped pushing the other statuses.
Reading the config back showed it perfectly clean (`enable_all=true`, no stale `status_tags`), so every "read the
config back after the change" check passed. A **behavior snapshot** would have exposed it instantly.

A case had long carried the intent "per-endpoint push results are identical before and after migration" and was
**never actually executed** — because this tool did not exist.

## Where it sits in the flow (two checkpoints)

```
case-review-design ──Pass──> development ──> … ──> execution
        ↑                                            ↑
   ① a `before` snapshot must exist            ② unexpected diff must be 0
```

| Checkpoint | Gate | Why here |
| --- | --- | --- |
| ① before entering development | the `before` snapshot must exist | **miss that moment and it can never be recovered** — a capture after development starts is not a baseline |
| ② when execution completes | unexpected `before -> after` differences must be 0 | if anything the requirement did not ask for changed, block |

```bash
# before development
python3 scripts/baseline.py capture <feature> --label before --include-mutating
# after development
python3 scripts/baseline.py capture <feature> --label after --include-mutating
python3 scripts/baseline.py diff <feature>          # unexpected differences -> exit 1
```

## How to write a probe

**Core principle: a probe captures behavior, not configuration.**

A configuration snapshot would have missed the bug above. You need probes of the form "given this event, what
actually happened":

```yaml
probes:
  # read-only: the shape of the configuration. Blind to runtime bugs, but catches
  # an accidental configuration change
  - id: demo-b-config-shape
    cmd: runner tool --env {env} query demo-b-settings --tenant-id {tenant}
    extract: .data.push_targets
    sort_by: version        # <- important, see below
    keep: [version, push_enabled, batch_size, ...]

  # real behavior: it seeds data, so it is skipped by default (only --include-mutating runs it)
  - id: push-fanout-per-event
    mutating: true
    cmd: python3 scripts/run-matrix.py --env {env} --org {org} --substatuses {substatuses} --json
    extract: .results
    sort_by: substatus
    keep: [substatus, expected, actual, missing, unexpected, verdict]
```

| Field | Effect |
| --- | --- |
| `cmd` | any command that outputs JSON (`{var}` placeholders come from `vars:` or `--var k=v`) |
| `extract` | a minimal jq path, `.a.b[0].c` |
| `keep` | keep only these fields — this filters out noise from irrelevant ones |
| `sort_by` | **required for lists of objects**: turns the list into a map keyed by that field |
| `mutating` | a probe that seeds or writes data; skipped by default |

### Why `sort_by` is required

Without it, a list is flattened by array index into `[3].xxx`. **Add or remove one element and every later index
shifts, so the diff explodes with phantom differences.** With it:

- paths become `demo-b-config-shape.2024-07.push_enabled` (carrying a business identity, so you can see which one)
- a new element adds only its own paths, and the others keep theirs

Measured: injecting two changes plus one new endpoint reported only the three real regressions and the new
endpoint's own paths, with zero noise across the other ten endpoints.

### Volatile values are scrubbed automatically

Scrubbed by default: 32-character ids, UUIDs, ISO timestamps, dates. Business values are not. Add your own:

```yaml
scrub:
  - pattern: '\bQAWM\d+\b'      # order numbers generated while the snapshot runs
    replace: '<TN>'
```

## What about changes you expect?

Behavior the requirement explicitly asks to change goes on a whitelist, so the diff does not count it as
unexpected:

```yaml
expected_changes:
  - demo-b-config-shape.2026-07.dedupe_enabled   # down to the field
  - demo-b-config-shape.2027-01                  # or a whole prefix
```

You can also pass `--expect <prefix>` for a one-off.

**Writing a whitelist entry is an explicit admission that you know this changes** — far stronger than quietly
adjusting a case, because it leaves a trace.

## Limits (stated plainly)

- **diffing cannot catch functionality that never existed** — it only guards "what should not change did not".
  New functionality is validated by other mechanisms (property functions, obligation coverage).
- **where no probe looks, the diff sees nothing** — but a probe declares "what output to capture" rather than
  "which cases to enumerate", so the writing cost is constant and one good probe serves for good.
- **mutating probes seed data** — run them against a test environment (`vars.env`), never a baseline against
  production.
