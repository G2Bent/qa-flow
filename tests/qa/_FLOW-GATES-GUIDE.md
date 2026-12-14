# The shared flow gates G1-G14

> Tool: `scripts/qa-gates.py` (`audit <feature>` / `audit-all` / the `g1`..`g5` entry points qa.sh calls).
> **Feature-agnostic.** Every requirement obeys the same constraints; no requirement needs its own rules.

Origin: a retrospective found that every check qa.sh had only verified "is the section heading present?".
A present heading over empty content, self-inconsistent numbers, cases with no verdict, automation claimed but
never scripted — all of it went green. That is the root cause of invisible coverage gaps: **coverage was asserted
by a human and nothing about it was verifiable.**

## Gate overview

| Gate | What it blocks | Nodes |
| --- | --- | --- |
| **G1** clause coverage | every clause id in the requirement document (`AC-n`/`US-n`/`FLOW-x`/`REQ-n`/`SPEC-n`) must be referenced by at least one case | gap-analysis, case-design |
| **G2** empty section | a section that exists but holds placeholder text (TBD/TODO) or nothing at all does not pass | gap-analysis, case-design |
| **G15** matrix evidence | a `matrix` block in the manifest is a promise: every engine in `matrix.browsers` and every locale in `matrix.locales` has to appear in the execution report, unknown engines are rejected, and `default_locale` must be one of `locales` | report (`can-close`, CLOSE-GATE-15) |
| **G-scope** unverified dimensions | when `Test scope` excludes anything, the report needs a `## Unverified dimensions` table — one row per excluded quality dimension with who accepted the risk and what forces a re-test — and a release verdict that names the scope instead of an unconditional pass | report (`can-close`, CLOSE-GATE-07) |
| **G3** per-case verdict | every case needs a verdict in the report (PASS/FAIL/BLOCKED/N-A), and the verdict row should carry an evidence signal | execution, report |
| **G4** numeric consistency | "N cases in total" in the report must equal the real row count in the source of truth | execution, report |
| **G5** automation coverage | a case marked Playwright/HTTPRunner/Pytest must actually be referenced by a script | **automation** |
| **G6** interface evidence | an interface-layer case with a verdict must have an evidence payload containing an `asserted` block | execution, report |
| **G14** load results | with `performance` declared in the manifest, every scenario needs a result JSON, metrics within threshold, and a `## Performance results` section in the report | report (`can-close`) |

## G1's traps (all fixed)

The clause regex is `(?<![A-Za-z0-9-])(?:AC|US|FLOW|REQ|SPEC)(?:-[A-Za-z]+)*-?0*\d+\b`:

- the leading negation `(?<![A-Za-z0-9-])` — otherwise a case id like `TC-AC-002` reads as clause `AC-002` (13 false positives in one demo)
- it does not match `§x.y` — that is a prose cross-reference (7 false positives)
- `norm_clause()` normalization — `FLOW-002` ≡ `FLOW-OPS-002`, `AC-002` ≡ `AC-2` (3 false positives)

## G1's clause vocabulary (extended while validating real requirements)

The built-in prefixes are only `AC/US/FLOW/REQ/SPEC`, and **a real requirement does not necessarily use them** —
one used `RULE-XLS-001` / `FMT-XLS-001` / `GAP-VXLS-001`, so only 6 of 23 clauses were recognized while the report
claimed "85% coverage". **An invented coverage number is more dangerous than no number at all.**

Domain-owned id families are now discovered automatically, under strict conditions (all required):

| Condition | What it filters out |
| --- | --- |
| the prefix **contains a hyphen** | `P0/P1` (priorities), `G1/B1/Q1` (labels) — single-segment prefixes drown the signal |
| **at least 3 distinct ids** in the family | an id mentioned once in prose |
| does not start with `TC` | case ids |

Two further downgrades:

- **a clause from an external document quoted in prose is not this requirement's clause**: a preflight doc said
  "must comply with PRD AC-52", and `AC-52` was reported as a missing clause. It is now flagged as an external
  reference and downgraded to a warning.
- **process documents are not clause sources** (file names containing `review|preflight|readiness|checklist|runbook|report|handoff`):
  in one requirement's `03-case-review-design.md`, `DR-A-001..004` are review findings with resolved/deferred
  states, and they produced four false "unguarded clause" errors. Those documents still take part in G2.

Measured across seven features: the six pre-existing clause counts are unchanged (12/7/12 and so on), and only one
demo moved from a fake 85% to a real 59%.

## G2's trap

A section's body must include **all nested subsections** (up to the next heading of the same or higher level);
otherwise "the parent holds only a title while the content lives in its children" counts as empty. A pure grouping
heading (immediately followed by sibling headings) is classed `group_header` and only warns.

## G3 / G4 strictness tiers

- G3 missing verdict: an error under `profile ∈ {full, release}`, a warning otherwise (partial or per-round execution is legitimate)
- G4: **historical reports only warn**, while artifacts submitted this round error — a report that said 83 on an old date was right then and should not be judged against today's source of truth

## G5's most important rule: homogeneous hollow-stub detection

A real case: `tests/integration/api/<feature>/99-functional-http-mapping.yml` — 163 HTTPRunner steps all hitting
the same `GET /api/settings`, with an **identical** assertion block (status_code=200 / meta.code=20000 / id
length>0), and the file's own comment claiming step names carry case ids "so qa.sh can verify mapping closure".

That is a shell mass-produced to satisfy a gate. It inflated automation coverage from 17% to 74%.

`homogeneous_stub_cases()` splits the file into units by test declaration, computes an assertion signature per
unit, and **when one file holds at least 5 units sharing exactly 1 signature**, every case it covers is excluded
and an error is raised.

Two further source constraints:

- "needs automation" comes from **the case markdown's suggested execution owner**, not the manifest's
  `execution_type` (that field gets polluted by execution state into `Blocked`/`N-A`; one demo had 63/85 mismatches, reported as a warning)
- "covered" counts only **test declaration lines** (`test(`/`it(`/`- name:`/`def test_`/`func Test`), never a case id mentioned in documentation
- files named with `planned|blocked|todo|draft|disabled|.skip` do not count

What cannot be covered is waived explicitly, never silently (`case` / `case_id` / `id` are all accepted, and a
missing field is reported by name):

```json
"automation_waivers": [
  { "case_id": "TC-WEM-001", "reason": "needs seeded data across 11 version endpoints; manual this round", "approved_by": "<you>", "date": "2026-08-19" }
]
```

## G6: an order number is not a verification payload

A constraint raised in review: an interface-layer report that says only "PASS + order number" leaves **the reader
unable to judge what the assertion actually compared** — "it passed" is not credible.

G3 already looks for an evidence signal in the verdict row (link, screenshot, order number, SQL, log), but that is
not enough: an order number proves "this data exists", not "which fields I compared, what I expected, what I
measured". A UI case can lean on a screenshot; **an interface case can only lean on a response fragment.**

So G6 requires: an interface-owned case with a verdict implies `tests/qa/reports/<domain>/evidence/<case_id>.json`
exists and contains an `asserted` block (field path -> expected/actual). **A file is not a payload** — an empty
`asserted` is detected and reported separately.

The runner side pairs with it: while running a case, write the compared fields into an evidence file and paste the
key fragment into the report. Evidence files carry `captured_at` / `oracle` / `note_id`, so a reader knows when it
was read and from which endpoint.

When this was switched on, nearly every pre-existing interface case with a verdict had no payload. Those were
baselined in `interface-evidence-baseline.json` so only new ones block, and the example feature got real evidence
through a later read-only re-check of existing data rather than by seeding again.

## The assertion-strength lint: the baseline blocks only what is new

`scripts/lint-spec-assertions.ts` plus `.agents/skills/qa-skill/references/core/`:

```bash
npx tsx scripts/lint-spec-assertions.ts --new-only        # for CI: block only violations beyond the baseline
npx tsx scripts/lint-spec-assertions.ts --update-baseline # when clearing the backlog or re-snapshotting
```

`mode: strict` plus a baseline (currently 34 inherited violations: F1 ×1, F12 ×33). The backlog does not block, and
**a newly written always-true or empty assertion exits 1 immediately**. Verified: `--new-only` exits 0 today, and
injecting one `expect(true).toBe(true)` exits 1.

Those 34 are technical debt, not a waiver — each fix removes one entry from the baseline, so the count only
decreases.

## The end-to-end self-check (required reading)

Gates passing their unit tests one by one does not prove the flow works. Running a brand-new requirement through
all ten nodes once surfaced eight classes of problem, three of them **gates going silent at the moment they were
most needed**:

| # | Problem | Consequence |
| --- | --- | --- |
| F1 | at gap-analysis the new requirement's `tests/qa/functional/<feature>/` does not exist yet (case-design creates it), so `audit-all`'s domain list omits it and `row is None` returns `[]` | **zero gates for a brand-new requirement**: no clause ids plus a TBD risk section passed. Now the artifacts of this round are path-checked directly |
| F2 | `load_cases` dropped case rows with fewer than 9 columns without saying anything | obligation coverage read as 0/N, looking like "no case references an OBL", while G1 parsed the same file more loosely — two gates using different standards. Now it errors with exit 2 |
| F3 | `number_input` derived only the min side, ignoring a declared `max` | upper-bound overflow had zero coverage — exactly the shape this mechanism exists to prevent. `boundary_max` / `invalid_above_max` added |
| F4 | an unknown top-level key (writing `controls` as `toggles`) was silently ignored, and an `invariants` entry missing `text` threw a KeyError traceback | the model looked complete while deriving 0 obligations. Both now fail loudly |
| F5 | `qa.sh --help`'s node list omitted `behavior-model` | newcomers never learned the node existed |
| F7 | C1 (illegal scenario type) was warning-only, while C10 compared the string `scenario === '<boundary>'` | **one warning silently disabled another gate**: writing "boundary values" made C10 report a missing boundary case (misleading). C1 now blocks, and C10 says "undeterminable" in that case |
| F8 | the rt lint scanned the whole repository, including files claiming to be `planned` placeholders | `can-close <new feature>` was blocked by another demo's debt. A `--feature` scope plus placeholder exclusion was added |
| - | G5's `automation_waivers` only accepted `case_id`, so writing `case` was judged invalid and reported "missing reason/approved_by" (pointing at the wrong cause) | the only legal escape hatch was unusable |

All of these are frozen into a regression suite where each assertion maps to a real defect:

```bash
python3 scripts/qa-flow-selftest.py
```

It builds a synthetic feature, walks all ten nodes, injects a counterexample per gate, and cleans up afterwards
(without touching a real environment). **Rerun it after changing any gate**: every failing assertion means some
gate turned back into decoration.

## How do you know the assertions match the case's expectation?

Four layers, each stronger than the last, and **no single layer suffices**:

| Layer | Mechanism | Guarantees | Cannot catch |
| --- | --- | --- | --- |
| 1 | `lint-spec-assertions` (baseline + strict) | the assertion is not always-true or empty | forceful but aimed at the wrong thing |
| 2 | G5 homogeneous stubs plus `lint-spec-fidelity` S1 | not a mass-produced shell, not a "rendered successfully" style assertion | as above |
| 3 | the **`[F-MATRIX]` contract closure** | the assertion really targets the `field_path` declared in `field_matrix` | whether the assertion logic itself is right |
| 4 | negative control / mutation (**not implemented yet**) | the assertion really has force — it goes red when behavior breaks | needs a way to construct the broken state |

### The dead end (do not retry it)

"Extract markers from the case's expected-result text and match them against the script" does not work. On eight
real cases: six yielded **0 assertable markers** (expected results are natural language for humans) and polarity
detection judged **8/8 as negative** (long prose always contains "not" or "never"). That path only produces noise,
because expected results and assertions share no vocabulary to join on.

### Layer 3: the contract lives in `field_matrix`, not in prose

`field_matrix` already is the machine-readable contract: `field_path` + `covered_by_api_case` + `file` + `locator`.
The problem was that the gate **only verified the file exists and the locator is non-empty; `field_path` was never
compared against the script.**

The measured consequence, inside this repository: `TC-D-001` asserted "this value appears on **some** path of the
note" rather than "appears at `note.tagCount`" — the value landing in the wrong field still passed. It was not
empty, not homogeneous, and did reference the case id, so **all three gates of the first two layers passed**.

`[F-MATRIX]` adds that step: for a row marked `covered`, its `field_path` must appear in `file` (segmented matches
allowed, since scripts often join a parent path and a key). The 116 inherited rows are baselined in
`field-matrix-baseline.json` so only new ones block — each fix removes one entry, so the count only decreases.

The companion practice: **let the test entry point own that path list and assert it**, rather than only declaring it
in the manifest. `FIELD_PATHS` in `tests/integration/api/test_<feature>.py` does exactly that — the set of paths the
assertions actually hit must equal the declared set; one missing means a field is unverified, one extra means the
declaration lagged the implementation.

### Layer 4: proving the red light (negative control)

The first three layers only prove the assertion **formally** aims at the right place, not that it **really goes
red**. Live example: `TC-D-002` failed on its first run but **for the wrong reason** (it asserted an
asynchronously generated field unrelated to the file under test) — found by reading the diff, not by any
mechanism. Had it happened to pass, that defect would have shipped green.

The only proof is: **break the asserted fact once, confirm the assertion goes red, and check why it went red.**

```bash
python3 scripts/negative-control.py check <domain>     # the gate (mounted on the automation node)
python3 scripts/negative-control.py baseline           # snapshot the backlog, block only new entries
```

**The key design: separate the assertion from the observation.** `observe()` fetches data, `judge(obs)` asserts. So
a normal run is `judge(observe())` and the negative control is `judge(mutate(obs))` — the mutation acts on the
**observation**, never on the product, and no seeding is repeated per mutation.

**Evidence must be produced by the runner, never a checkbox a human ticks.** To count, a record in
`tests/qa/reports/<domain>/negative-controls.json` needs all five:

| Field | Why |
| --- | --- |
| `went_red: true` | an assertion that stays green after the mutation has no force |
| a non-empty `red_reason` | going red without recording why leaves the reason unverifiable |
| `expect_reason_contains` actually matched by `red_reason` | **red for a different reason** is the `TC-D-002` shape |
| a non-empty `produced_by` | hand-filled records do not count |
| a machine-readable `mutation` | if you cannot state what changed, it cannot be reproduced |

Cases whose verdict is `OBSERVED` take an **explicit exemption** (`exempt` + `exempt_reason`) — when the expected
behavior is undefined the assertion never declared an expectation, so no mutation can be constructed; but it must
be recorded, never silently skipped.

A mutation must target **the property the case actually declares**, not some random edit. Examples:

| Case | Mutation | Expected reason for going red |
| --- | --- | --- |
| TC-D-001 | move likeCount from `note.likeCount` to `note.title` | wrong field |
| TC-D-001 | delete the likeCount field | value lost |
| TC-D-002 | return one fewer item in the list | truncation |
| TC-D-003 | leave the comment count cache stale | disagrees with the catalog truth |
| TC-D-004 | an archived note still appears in the feed | state filtering broken |

The first one matters most: it proves precisely the "assertion aims at the right place" property — the value still
exists, only in the wrong field, and the assertion must go red. That is what the `[F-MATRIX]` layer wanted, and now
there is runtime proof.

**The boundary (must be stated)**: mutations act on the observation, so what they prove is that the assertion can
tell a good observation from a broken one. They do **not** prove the fetch path really delivered real data — that is
`observe()`'s job, guarded by chain cases such as `TC-D-003`. Both are needed.

## A waiver is not a way to pass

A hole measured directly: waiving all three obligations with "just do not want to write them" let case-design
**pass straight through** (0 covered / 3 waived / 0 uncovered / exit 0). G5 behaves the same — 49 of 52 waived,
leaving only 3 unregistered ones complaining. With no reason-quality check and no ratio ceiling, a whole gate could
be **legally** zeroed out.

Three constraints (shared by obligation and automation waivers):

| Constraint | Test |
| --- | --- |
| the reason must hold up | hitting `do not want to / lazy / no time / later / TODO / to be filled / skip for now / ignore / never mind` or shorter than 12 characters → error |
| it cannot rest on waivers alone | 0 covered with waivers → error ("this is not delivering with risk, it is not testing"); obligations over 30% or automation over 50% → warning |
| waivers expire | a `date` older than 90 days without review → warning ("should this be a case or a requirement change?") |

Measured on the backlog without false positives: one demo's 41/52 automation waivers (78%) correctly drew a
warning — its "script coverage 15%" is the honest number, and the waiver merely stops it from blocking.

## Homogeneous boilerplate: a signature must include the request

The per-file threshold is 5 units, and HTTPRunner's `config: name:` inflates the count by one — so the real
threshold is **4 steps**, and splitting identical boilerplate into files of 3 bypasses it (measured with 3 files ×
4 units). Cross-file aggregation was therefore added: one signature spanning at least 5 units is boilerplate
regardless of how many files hold it.

**But a signature built from assertions alone produces false positives.** The first cross-file pass judged five
"validation failure" cases in one demo as hollow shells — they share `422 / 42200 / errors>0`, which is the
legitimate common assertion of a negative case, while each of the five hits a different endpoint with different
illegal input. Real boilerplate is identical **in the request too** (those 164 units all hit the same
`GET /v1/settings`). So the signature is request plus assertion, and only both matching counts. After the fix: that
demo's false positives went to zero and the 164 units were still caught.

## A verdict must be unique

Measured: one case was PASS in one report and FAIL in another — the breakdown showed both, `judged=1`, and **zero
errors**. The "per-case verdict" conclusion was therefore not unique, which amounts to no conclusion.

Tiered like G4: scanning all historical reports only warns (a rerun after a fix does legitimately leave one FAIL and
one PASS), while **a conflict inside artifacts submitted this round errors** — that is one delivery contradicting
itself.

Switch-on found six real conflicts in the backlog (2 / 3 / 1 across three demos). One of them was this round's own:
`TC-D-002` FAILed first (assertion defect) and PASSed on the rerun, with the report noting the rerun as decisive.

## One source for requirement-side data: the case markdown

"Which cases need automation" must come from **the case markdown's suggested owner**, never the manifest's
`execution_type`. Two reasons:

1. that field is polluted by execution state (one demo wrote `Blocked`/`N-A` into 63 of 85 rows)
2. **the manifest can be shrunk**. Measured: cutting the manifest's `functional_cases` to 3 shrunk the negative
   control's "needs proof" count from 8 to 3 — a gate bypassed by one deleted line. G5 had already been moved to
   the case markdown while the negative control still read the manifest, so **the same trap was hit twice**.

Shared functions `execution_types_from_cases()` / `needs_automation_from_cases()` now serve both G5 and the negative
control. Any future gate needing a requirement-side count goes through those two.

A companion drift check: a case marked for automation in the source of truth but absent from the manifest → error.
Otherwise manifest-driven gates (field_matrix, waivers, the negative-control ledger) **silently ignore it**. Switch-on
found 58 / 2 / 3 real drifts across three demos — including the self-test's own fixture, which listed 3 rows in the
manifest while the case markdown held 14.

## Which round decides the verdict: declare it, never infer it

The same case often runs several rounds (first run, assertion fix, fixture fix, rerun with evidence), and **which
round counts as final** decides PASS versus FAIL. It is the last thing that should be guessed, and two guesses
failed in a row:

1. **inferring from the file name** — a name containing `retry`/`fix` was treated as a later round. So
   `retry-matrix.json` (an earlier retry) sorted after `rerun-matrix.json` (the newest), overwriting the new verdict
   with the old one. A real regression FAIL was buried under a stale PASS, and the report would **reliably** show
   the stale conclusion — that kind of error raises no alarm, it just makes people believe the wrong thing.
2. **inferring from mtime** — mtime turned out just as unreliable: these historical files had been copied in with a
   `cp` lacking `-p`, so four files shared one copy timestamp and the real round order was already lost. Sorting by
   mtime is timestamp archaeology.

So the round order is written into `reports/<domain>/rounds.json`, decided by a human, with each round saying what
it was for, and the report renders that list so a reader can check it. An undeclared result file is appended by
mtime **and flagged in the report** rather than silently taking part.

Two companions:

- **verdict change history**: when a case's conclusion differs across rounds, the report lists the full round ->
  verdict sequence. The final verdict is still the last row, but a reader can judge its credibility. A
  `15:28 PASS -> 17:20 FAIL` sequence is exactly how a regression became machine-visible evidence.
- **archive, do not overwrite**: `cp -p` over an old result file destroys the "before" half of the evidence. The
  overwritten round should be recovered from git into its own file (`round-1528-matrix.json` came back from an
  earlier commit that way).

### A subtler version: an inapplicable harness can also produce a verdict

`TC-VMG-006` expects "state is unchanged after a duplicate upload", while the runner waited each step for "the note
was updated" — which **necessarily times out and FAILs** for that case. It had long been removed from the sequence
and covered instead by the runner's `idempotent_reupload`, but **that note lived only in the spec's `_note`
comment**, where no machine could see it. So a new round ran it again, and a harness defect became the final verdict
on the strength of "the file was updated".

The change history exposes this (`FAIL -> PASS -> FAIL`, the middle one being the right harness), but the cure is
**each case declaring which harness executes it**, with an unauthorized harness's output barred from being final.
That layer is not built yet and is a known gap.

## Limits

- G1 guarantees only that a clause is **referenced**, not that the referencing case verifies its semantics
- G5 guarantees only that the script **references a case id and its assertions are not homogeneous**, not that the
  assertion verifies the right thing (that needs the behavior-model / obligation layer)
- none of them catches "the requirement itself omitted something" — that is the job of the reverse reconciliation in
  `_BEHAVIOR-MODEL-GUIDE.md` and the behavior diffing in `_BASELINE-GUIDE.md`
