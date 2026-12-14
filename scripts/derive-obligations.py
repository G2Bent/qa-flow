#!/usr/bin/env python3
"""
derive-obligations — mechanically derive the case points that must be covered from the behavior model, and reconcile them with the real cases.

The problem it solves (2026-08-17 review):
  \"what to test\" used to be listed from human or agent understanding; lint could check the **form** of written cases
  but never what **should have been written but was not**. Coverage was self-declared rather than a verifiable fact -> gaps invisible -> risk unquantifiable.

Now:
  behavior-model.yaml (describes behavior elements only)
    -> mechanically derives obligations (enum levels and transition edges, toggles, numeric domains, capacity limits, invariants)
    -> reconciles them with the case rows under tests/qa/functional/<domain>/
    -> every obligation lands in covered / waived / uncovered
    -> exit 1 when uncovered > 0 (the gate)

Derivation rules:
  exclusive_enum   N static states plus transition edges (full = N x (N-1); representative = each value as source and target once)
  toggle           on / off / persist
  number_input     boundary_min / invalid_below_min / invalid_nonnumeric / empty
  capacity         at_limit / over_limit_frontend / over_limit_backend
  invariant        one obligation per entry

Coverage decision (either form counts as covered):
  1. explicit: the case row carries the obligation id (OBL-xxx) or the invariant id (CON-xxx)
  2. declarative match: every matches rule declared for that obligation in the model hits
     - all: every keyword appears   - any: any appears   - scenario: restrict to a scenario type
     - behavior: true -> the case must assert runtime behavior (push / trigger / received / effective ...); a static UI check does not count

Usage:
  python3 scripts/derive-obligations.py <domain> [--json] [--strict] [--out <md>]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# Keywords that signal \"asserted runtime behavior\" — they separate \"checked a static UI state\" from \"checked real behavior\"
# Refusal-style waiver reasons — a waiver says \"not this round, because X\", never \"do not want to\".
# Measured on 2026-08-20: waiving 3 obligations with \"just do not want to write them\" let case-design pass
# (0 covered / 3 waived / uncovered 0 / exit 0). With no reason-quality check and no ratio cap,
# the whole obligation gate could be legally zeroed out.
REFUSAL_REASON = re.compile(r"不想|懒|没时间|没空|以后再说|再说吧|TODO|待补|先跳过|忽略|无所谓|算了|do ?n[o']t want|no time|lazy|later|skip for now|whatever", re.I)
MIN_REASON_LEN = 12
STALE_WAIVER_DAYS = 90

BEHAVIOR_SIGNALS = re.compile(
    r"推送|触发|收到|未收|不收|投递|生效|demo-b\s*(?:到|发)|发出|下发|payload|push|trigger|received|delivered|effective|delivery")


# ---------------------------------------------------------------------------
# 1. Derivation
# ---------------------------------------------------------------------------

KNOWN_TOP_KEYS = {"feature", "jira", "controls", "effect_chains", "events",
                  "lifecycle_events", "invariants", "waivers", "notes"}
MODEL_ERRORS: list[str] = []


ENUM_TABLE_HDR = re.compile(r"\|\s*(枚举|值域|取值|枚举清单|enum|enum list|enumeration|value domain|values|allowed values|value)\s*\|", re.I)


def reconcile_enums(domain: str, model: dict) -> list[str]:
    """Reconcile the enums a requirement declares against the controls the model declares, entry by entry.

    Measured in the 2026-08-20 redo round: building the model twice for the same demo-e requirement derived
    **22 versus 47 obligations**, a factor of two. Every missing one was a control that the requirement's enum list declared but the model never built
    (tag input 3 values, time format 3 values, required-error 4 shapes, page-size 5 values, sort 2 values).
    The obligation mechanism guarantees \"an element that is modeled gets cases\", but not \"every element in the requirement is modeled\" —
    that is a model-completeness gap, and it is mechanically reconcilable: the enum tables in the requirement document are the list.

    Matching uses bidirectional substrings (requirement label vs control id/name): loose enough to tolerate wording differences,
    tight enough not to pair unrelated entries. Unmatched ones are reported so the model gets filled or the omission explained.
    """
    labels: list[str] = []
    base = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    for path in sorted(glob.glob(os.path.join(base, "**", "*.md"), recursive=True)):
        if not os.path.basename(path).startswith("00-"):
            continue
        rows = open(path, encoding="utf-8", errors="ignore").read().split("\n")
        in_enum = False
        for line in rows:
            if ENUM_TABLE_HDR.search(line):
                in_enum = True
                continue
            if in_enum:
                if not line.startswith("|"):
                    in_enum = False
                    continue
                cells = [c.strip() for c in line.strip("|").split("|")]
                if not cells or set(cells[0]) <= set("- :"):
                    continue
                lab = re.sub(r"[`\[\]]", "", cells[0]).strip()
                if lab and lab not in ("枚举", "值域", "取值"):
                    labels.append(lab)
    if not labels:
        return []

    declared = []
    for c in model.get("controls") or []:
        if isinstance(c, dict):
            declared.append(f"{c.get('id','')} {c.get('name','')}".strip())

    def bigrams(s: str) -> set[str]:
        return {s[i:i + 2] for i in range(len(s) - 1)}

    def matched(lab: str) -> bool:
        key = re.sub(r"\s+", "", lab).lower()
        if not key:
            return True
        kb = bigrams(key)
        for d in declared:
            dk = re.sub(r"\s+", "", d).lower()
            if key in dk or dk_contains(dk, key):
                return True
            # bigram overlap — tolerates wording differences (requirement says file family, model says file-format family)
            # without pairing unrelated entries (threshold 0.5; measured, the old model still reported 6 real gaps)
            if kb and len(kb & bigrams(dk)) / len(kb) >= 0.5:
                return True
        return False

    def dk_contains(dk: str, key: str) -> bool:
        # the reverse: any Chinese or alphanumeric fragment of the control name appearing in the enum label
        for seg in re.split(r"[-_/、]", dk):
            if len(seg) >= 2 and seg in key:
                return True
        return False

    unmatched = [l for l in labels if not matched(l)]
    if not unmatched:
        return []
    return [f"{len(unmatched)}/{len(labels)} item(s) in the requirement's enum list have"
            f" no corresponding control in behavior-model — only modeled elements derive obligations, and unmodeled ones **never get any case**:"
            + ", ".join(unmatched[:8]) + ("…" if len(unmatched) > 8 else "")]


def derive(model: dict) -> list[dict]:
    obls: list[dict] = []
    # Unknown top-level keys must be reported: measured, controls written as toggles/number_inputs were silently ignored,
    # the model looked complete, and it actually derived 0 obligations.
    for k in sorted(set(model or {}) - KNOWN_TOP_KEYS):
        MODEL_ERRORS.append(f"unrecognized top-level key `{k}:` — controls belong under `controls:` with a `kind:`"
                            f"(valid top-level keys: {', '.join(sorted(KNOWN_TOP_KEYS))})")
    for c in model.get("controls") or []:
        if not isinstance(c, dict) or "id" not in c or "kind" not in c:
            MODEL_ERRORS.append(f"controls entry missing id or kind: {c!r}")

    def add(oid, kind, desc, match_key=None, control=None, need_behavior=False):
        obls.append({
            "id": oid, "kind": kind, "desc": desc,
            "control": control, "match_key": match_key,
            "need_behavior": need_behavior,
        })

    for c in model.get("controls") or []:
        if not isinstance(c, dict) or "id" not in c or "kind" not in c:
            continue
        cid, kind, name = c["id"], c["kind"], c.get("name", c["id"])
        m = c.get("matches") or {}

        if kind == "exclusive_enum":
            values = c.get("values") or []
            labels = c.get("value_labels") or {}
            state_m = (m.get("state") or {})
            for v in values:
                add(f"OBL-{cid}-state-{v}", "enum_state",
                    f"behavior is correct when {name} = {labels.get(v, v)}",
                    match_key=("state", v), control=cid)

            mode = (c.get("transitions") or "full").lower()
            edges: list[tuple[str, str]] = []
            if mode == "full":
                edges = [(a, b) for a in values for b in values if a != b]
            elif mode == "representative":
                # each value is source once and target once: one ring pass satisfies it
                edges = [(values[i], values[(i + 1) % len(values)]) for i in range(len(values))]
            for a, b in edges:
                add(f"OBL-{cid}-transition-{a}__{b}", "enum_transition",
                    f"{name}: behavior changes when switching {labels.get(a, a)} -> {labels.get(b, b)}",
                    match_key=("transition", (a, b)), control=cid,
                    need_behavior=bool(m.get("transition_behavior")))

        elif kind == "variant_set":
            # A type gap found on 2026-08-20 while validating a batch-import requirement:
            # \"5 file-format families\" are N **independent variants**, each of which must be verified once,
            # but there is no state-transition semantics between them — each uploaded file is independent, nobody goes
            # \"from standard to voicecomm\". Forcing exclusive_enum derives N x (N-1) transition edges out of thin air,
            # mixing 7 fake gaps into the risk list (measured).
            # A fake gap is worse than none: it drowns the real ones in noise.
            labels = c.get("value_labels") or {}
            for v in c.get("values") or []:
                add(f"OBL-{cid}-variant-{v}", "variant",
                    f"behavior is correct when {name} = {labels.get(v, v)}",
                    match_key=("variant", v), control=cid,
                    need_behavior=bool((m.get("variant") or {}).get("behavior")))

        elif kind == "toggle":
            for k, desc in (("on", "behavior applies once on"), ("off", "behavior does not apply once off"),
                            ("persist", "the checked state is saved and reads back after a refresh")):
                add(f"OBL-{cid}-{k}", "toggle", f"{name}：{desc}",
                    match_key=("toggle", k), control=cid,
                    need_behavior=bool((m.get(k) or {}).get("behavior")))

        elif kind == "number_input":
            dom = c.get("domain") or {}
            items = []
            if dom.get("min") is not None:
                items += [
                    ("boundary_min", f"the lower bound (min={dom['min']}) works"),
                    ("invalid_below_min", f"below the lower bound (< {dom['min']}) is rejected with a clear message"),
                ]
            # A gap measured on 2026-08-19: declaring max still only derived the min side, leaving the upper bound uncovered.
            # \"only the happy path plus only the lower bound\" is a shape that keeps slipping through; both sides must be derived.
            if dom.get("max") is not None:
                items += [
                    ("boundary_max", f"the upper bound (max={dom['max']}) works"),
                    ("invalid_above_max", f"above the upper bound (> {dom['max']}) is rejected with a clear message"),
                ]
            # source: derived means the number is not typed by the user (e.g. \"row count\" is computed),
            # so \"non-numeric\" and \"empty\" cannot be constructed at all — deriving them only creates fake gaps.
            if (c.get("source") or "input") != "derived":
                items += [
                    ("invalid_nonnumeric", "non-numeric input is rejected with a clear message"),
                    ("empty", "an empty value is rejected with a clear message"),
                ]
            for k, desc in items:
                add(f"OBL-{cid}-{k}", "number_input", f"{name}：{desc}",
                    match_key=("number", k), control=cid)

        elif kind == "capacity":
            lim, src = c.get("limit"), c.get("limit_source")
            for k, desc in (
                ("at_limit", f"usable at the limit N={lim}"),
                ("over_limit_frontend", f"the frontend blocks over the limit (the block point must equal {lim})"),
                ("over_limit_backend", f"the backend rejects over the limit too (greying out the frontend is not blocking; limit_source={src})"),
            ):
                add(f"OBL-{cid}-{k}", "capacity", f"{name}：{desc}",
                    match_key=("capacity", k), control=cid)

        else:
            print(f"  [warn] unknown control kind={kind} (control={cid}) — no obligation derived")

    # ---- effect_chain: after the config changes, does runtime really change ----
    # Both real bugs in 2026-08 were this kind: the config read model was perfectly correct, but runtime behavior did not change
    # (after a Specific->All switch, other statuses could not be triggered). Checking only \"persisted correctly\" never catches it.
    for ch in model.get("effect_chains") or []:
        ctl = ch.get("control", "?")
        path_desc = " → ".join(ch.get("path") or [])
        add(f"OBL-{ctl}-effect-takes-effect", "effect_chain",
            f"{ctl}: runtime behavior really changes after the config change (chain {path_desc}) — persisted correctly is not the same as correct behavior",
            match_key=("effect", "takes_effect"), control=ctl, need_behavior=True)
        for layer in ch.get("cache") or []:
            add(f"OBL-{ctl}-effect-cache-{layer}", "effect_chain",
                f"{ctl}: cache layer `{layer}` expires or refreshes after the config change (otherwise the change never applies)",
                match_key=("effect", f"cache:{layer}"), control=ctl, need_behavior=True)
        for consumer in (ch.get("path") or [])[1:]:
            add(f"OBL-{ctl}-effect-consumer-{consumer}", "effect_chain",
                f"{ctl}: consumer `{consumer}` reads the changed value",
                match_key=("effect", f"consumer:{consumer}"), control=ctl)

    # ---- event_subscription: every event verified both ways, subscribed and not subscribed ----
    # Checking \"subscribed means it arrives\" is not enough; \"not subscribed means it must not arrive\" is also a contract (under- and over-delivery are both defects)
    for ev in model.get("events") or []:
        eid = ev["id"] if isinstance(ev, dict) else str(ev)
        name = (ev.get("name") if isinstance(ev, dict) else None) or eid
        add(f"OBL-event-{eid}-subscribed-delivered", "event_subscription",
            f"event {name}: a push must arrive once subscribed",
            match_key=("event", (eid, "subscribed")), control=f"event:{eid}", need_behavior=True)
        add(f"OBL-event-{eid}-unsubscribed-not-delivered", "event_subscription",
            f"event {name}: no push may arrive when not subscribed",
            match_key=("event", (eid, "unsubscribed")), control=f"event:{eid}", need_behavior=True)

    # ---- lifecycle_events: events that merely happen, with no subscription semantics ----
    # The second type gap found in the 2026-08-20 redo round (the first was variant_set):
    # `events:` means **subscribable** events (subscribed -> arrives / not subscribed -> does not arrive). But
    # \"a file is imported and archived\" and \"parsing failed and the file was quarantined\" are lifecycle events — there is no \"not subscribed\".
    # With no slot for this type in the vocabulary people misuse events:, deriving 4 fake \"not subscribed -> cannot arrive\"
    # gaps out of nothing. The pattern is identical to variant_set: **a missing slot -> misuse -> fake gaps drown real ones**.
    for ev in model.get("lifecycle_events") or []:
        eid = ev["id"] if isinstance(ev, dict) else str(ev)
        name = (ev.get("name") if isinstance(ev, dict) else None) or eid
        add(f"OBL-lifecycle-{eid}-happens", "lifecycle",
            f"lifecycle event {name}: something observable results when it happens (state / placement / record)",
            match_key=("lifecycle", (eid, "happens")), control=f"lifecycle:{eid}",
            need_behavior=True)
        add(f"OBL-lifecycle-{eid}-observable-on-failure", "lifecycle",
            f"lifecycle event {name}: the failure result is equally observable (never silently traceless)",
            match_key=("lifecycle", (eid, "failure")), control=f"lifecycle:{eid}",
            need_behavior=True)

    for inv in model.get("invariants") or []:
        if not isinstance(inv, dict) or "id" not in inv or "text" not in inv:
            # This used to raise KeyError with a traceback, so nobody could tell a bad model from a broken script
            MODEL_ERRORS.append(f"invariants entry missing id or text (correct form: - id: CON-xxx / text: one-sentence constraint)"
                                f", received: {inv!r}")
            continue
        add(f"OBL-{inv['id']}", "invariant", f"invariant: {inv['text']}",
            match_key=("invariant", inv["id"]), control=inv["id"])

    return obls


# ---------------------------------------------------------------------------
# 2. Read the case rows
# ---------------------------------------------------------------------------

DROPPED: list[tuple[str, int, int]] = []   # case rows dropped for the wrong column count (reported, never silent)


def load_cases(domain: str) -> list[dict]:
    base = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    rows = []
    for path in sorted(glob.glob(os.path.join(base, "**", "*.md"), recursive=True)):
        if os.path.basename(path).startswith(("00-", "_")):
            continue
        text = open(path, encoding="utf-8").read()
        if "## 功能测试用例" not in text and "## Functional test cases" not in text:
            continue
        for i, line in enumerate(text.split("\n"), 1):
            s = line.strip()
            if not s.startswith("| TC-"):
                continue
            if re.search(r"\[(SUPERSEDED|DEPRECATED)\b", s, re.I):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 9:
                # A silent failure measured end to end on 2026-08-19: a case table with too few columns was dropped entirely,
                # so obligation coverage was always 0/N with no hint at all — it looked as if the cases simply never cited an OBL.
                # G1 parses the same file more leniently (any line starting with `| TC-`), so the two gates disagreed.
                DROPPED.append((os.path.relpath(path, REPO_ROOT), i, len(cells)))
                continue
            rows.append({
                "id": cells[0], "scenario": cells[2], "text": s,
                "file": os.path.relpath(path, REPO_ROOT), "line": i,
            })
    return rows


# ---------------------------------------------------------------------------
# 3. Reconciliation
# ---------------------------------------------------------------------------

def match_rule(model: dict, obl: dict) -> dict:
    """Read the matches rules declared for that obligation in the model."""
    key = obl["match_key"]
    if not key:
        return {}
    if obl["kind"] == "lifecycle":
        for ev in model.get("lifecycle_events") or []:
            if isinstance(ev, dict) and ev.get("id") == key[1][0]:
                return (ev.get("matches") or {}).get(key[1][1], {})
        return {}
    if obl["kind"] == "variant":
        for c in model.get("controls") or []:
            if isinstance(c, dict) and c.get("id") == obl["control"]:
                mv = (c.get("matches") or {}).get("variant") or {}
                # per-value declarations are supported: matches.variant.<value>, otherwise the shared rule applies
                return mv.get(key[1], mv) if isinstance(mv, dict) else {}
        return {}
    if obl["kind"] == "invariant":
        return {"all": [key[1]]}          # invariants are cited explicitly through the CON id
    if obl["kind"] == "effect_chain":
        for ch in model.get("effect_chains") or []:
            if ch.get("control") != obl["control"]:
                continue
            return (ch.get("matches") or {}).get(key[1], {})
        return {}
    if obl["kind"] == "event_subscription":
        eid, side = key[1]
        for ev in model.get("events") or []:
            if not isinstance(ev, dict) or ev.get("id") != eid:
                continue
            return (ev.get("matches") or {}).get(side, {})
        return {}
    for c in model.get("controls") or []:
        if c["id"] != obl["control"]:
            continue
        m = c.get("matches") or {}
        kind, sub = key
        if kind == "state":
            states = m.get("state") or {}
            if sub in states:
                return states[sub]
            # `_template` support: use a {value} placeholder so N rules need not be written by hand
            tpl = states.get("_template")
            if tpl:
                return {k: ([w.replace("{value}", str(sub)) for w in v] if isinstance(v, list) else v)
                        for k, v in tpl.items()}
            return {}
        if kind == "transition":
            # transition edge: both the source and the target label must appear
            labels = c.get("value_labels") or {}
            a, b = sub
            la, lb = labels.get(a, a), labels.get(b, b)
            return {"all": [la, lb]} if (la and lb) else {}
        if kind in ("toggle", "number", "capacity"):
            return m.get(sub, {})
    return {}


def covered_by(cases: list[dict], obl: dict, rule: dict) -> tuple[list[dict], str]:
    """Return (matched case, how it matched).

    How it matched matters:
      explicit — the case row cites OBL-xxx / CON-xxx directly. **New requirements should always use this**:
                 no ambiguity, and it cannot break when copy changes.
      keyword — matched through the keyword rules declared in the model. Only a fallback when back-filling a model
                 for an existing requirement; too loose gives fake coverage, too tight gives fake gaps, so it is a new trust point.
    """
    hits: list[dict] = []
    via = "none"
    for cs in cases:
        t = cs["text"]
        # 1) explicit citation first
        if obl["id"] in t or (obl["kind"] == "invariant" and obl["control"] in t):
            hits.append(cs)
            via = "explicit"
            continue
        # 2) declarative keyword match as a fallback
        if not rule:
            continue
        if any(w not in t for w in (rule.get("all") or [])):
            continue
        anys = rule.get("any") or []
        if anys and not any(w in t for w in anys):
            continue
        if rule.get("scenario") and cs["scenario"] != rule["scenario"]:
            continue
        if (obl["need_behavior"] or rule.get("behavior")) and not BEHAVIOR_SIGNALS.search(t):
            continue
        hits.append(cs)
        if via == "none":
            via = "keyword"
    return hits, via



SCAFFOLD = """# behavior-model — <feature>
#
# Describes behavior elements only, never cases. The case points that must be covered are derived by scripts/derive-obligations.py.
# Modeling guide: tests/qa/_BEHAVIOR-MODEL-GUIDE.md
#
# Coverage is best decided by citing the OBL id directly in the case row (zero ambiguity). matches keyword rules are only
# a fallback when back-filling an existing requirement — new requirements should cite the OBL id.

feature: <feature>
jira: <KEY-1234>

controls:
  # ---- mutually exclusive levels (derives N static states plus transition edges; edges are the easiest to miss) ----
  # - id: some-mode
  #   name: display name
  #   kind: exclusive_enum
  #   values: [a, b, c]
  #   transitions: full          # full = N x (N-1) all covered; representative = each value as source/target once
  #   value_labels: {a: "copy shown for A", b: "copy B", c: "copy C"}
  #   matches:
  #     transition_behavior: true   # transition edges must verify behavior; a UI expand/collapse check does not count

  # ---- toggle (derives on / off / persist) ----
  # - id: some-toggle
  #   name: display name
  #   kind: toggle
  #   default: off

  # ---- numeric input (derives boundary / out of range / non-numeric / empty) ----
  # - id: some-number
  #   name: display name
  #   kind: number_input
  #   domain: {min: 1, max: 100, unit: hour}

  # ---- capacity limit (derives at limit / frontend block / backend reject) ----
  # - id: some-limit
  #   name: display name
  #   kind: capacity
  #   limit: 15
  #   limit_source: backend       # the frontend block point must equal the real backend limit

# ---- events (each event derives both subscribed -> arrives and not subscribed -> does not arrive) ----
# events:
#   - id: some_event
#     name: display name

# ---- effect chain (config -> storage -> consumer, plus cache layers) ----
# \"persisted correctly is not the same as correct behavior\". A correct config read model with an inert runtime is the most expensive kind of bug.
# effect_chains:
#   - control: some-mode
#     path: [admin_ui, some_store, some_worker]
#     cache: [worker_in_memory]

# ---- invariants (hard constraints from the PRD or design; one obligation per entry) ----
invariants: []
  # - id: CON-some-rule
  #   text: one sentence stating the constraint

# ---- explicit waivers: a reason, an approver and a date are required, otherwise the gate does not pass ----
waivers: []
"""


def scaffold(domain: str) -> int:
    d = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    if not os.path.isdir(d):
        print(f"[ERR] domain directory does not exist: {os.path.relpath(d, REPO_ROOT)}")
        return 2
    out = os.path.join(d, "00-behavior-model.yaml")
    if os.path.exists(out):
        print(f"[SKIP] already present, not overwritten: {os.path.relpath(out, REPO_ROOT)}")
        return 0
    open(out, "w", encoding="utf-8").write(SCAFFOLD.replace("<feature>", domain))
    print(f"[OK] scaffold generated: {os.path.relpath(out, REPO_ROOT)}")
    print("     fill it in following tests/qa/_BEHAVIOR-MODEL-GUIDE.md, then run:")
    print(f"     python3 scripts/derive-obligations.py {domain}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 when uncovered > 0")
    ap.add_argument("--out", help="write a markdown coverage report")
    ap.add_argument("--init", action="store_true",
                    help="generate a behavior-model scaffold for that domain (never overwrites an existing file)")
    args = ap.parse_args()

    if args.init:
        sys.exit(scaffold(args.domain))

    model_path = os.path.join(REPO_ROOT, "tests", "qa", "functional", args.domain, "00-behavior-model.yaml")
    if not os.path.exists(model_path):
        # Explicit exemption for already-shipped requirements: back-filling a model for something in production has no value. But it must be
        # a recorded decision, not domains stuck at exit=2 forever — a permanent red trains people to ignore warnings.
        ex = os.path.join(REPO_ROOT, ".agents", "skills", "qa-skill", "references",
                          "core", "behavior-model-exemptions.json")
        try:
            reason = (json.load(open(ex, encoding="utf-8")).get("exempt") or {}).get(args.domain)
        except Exception:
            reason = None
        if reason:
            print(f"[EXEMPT] {args.domain} is explicitly exempt from behavior-model: {reason}")
            print("         the obligation layer stays off and only G1-G5 guard it; new domains always require a model. "
                  "To enable it, remove that domain from behavior-model-exemptions.json.")
            sys.exit(0)
        print(f"[ERR] missing behavior-model: {os.path.relpath(model_path, REPO_ROOT)}")
        sys.exit(2)
    model = yaml.safe_load(open(model_path, encoding="utf-8"))

    obls = derive(model)
    cases = load_cases(args.domain)
    hard: list[str] = list(MODEL_ERRORS) + reconcile_enums(args.domain, model)
    soft: list[str] = []
    if DROPPED:
        for rel, ln, ncol in DROPPED[:8]:
            hard.append(f"{rel}:{ln} the case row has only {ncol} column(s) (canonical is >=9) and was dropped — "
                        f"such rows never enter obligation reconciliation, so coverage is falsely low")
        if len(DROPPED) > 8:
            hard.append(f"...{len(DROPPED)-8} more row(s) dropped the same way")
    waivers = {}
    for w in (model.get("waivers") or []):
        if not isinstance(w, dict) or not w.get("obligation"):
            hard.append(f"waiver entry missing obligation: {w!r}")
            continue
        reason = str(w.get("reason") or "").strip()
        if not reason or not w.get("approved_by"):
            hard.append(f"waiver {w['obligation']} misses reason or approved_by, so it has no effect")
            continue
        if REFUSAL_REASON.search(reason) or len(reason) < MIN_REASON_LEN:
            hard.append(f"waiver {w['obligation']} gives an unacceptable reason (a refusal or too short): {reason!r} — "
                        f"a waiver says \"not this round because X\", not \"not done\"; state the blocker and when it will be added")
            continue
        waivers[w["obligation"]] = w

    results = []
    for o in obls:
        rule = match_rule(model, o)
        hits, via = covered_by(cases, o, rule)
        if hits:
            state = "covered"
        elif o["id"] in waivers:
            state = "waived"
        else:
            state = "uncovered"
        results.append({**o, "state": state, "via": via,
                        "cases": [h["id"] for h in hits],
                        "waiver": waivers.get(o["id"])})

    n = len(results)
    cov = [r for r in results if r["state"] == "covered"]
    wav = [r for r in results if r["state"] == "waived"]
    unc = [r for r in results if r["state"] == "uncovered"]

    # Waiver ratio: passing entirely by waiver means no case covered this round, and the gate is legally zeroed out.
    if n and not cov and wav:
        hard.append(f"{len(wav)}/{n} obligation(s) pass **entirely by waiver** with zero case coverage — "
                    f"that is not \"delivering with risk\", it is \"not tested\". A waiver is a rare exception, never the way to pass")
    elif n and len(wav) * 100 // n > 30:
        soft.append(f"waivers cover {len(wav)}/{n} = {len(wav)*100//n}% (>30%) — "
                    f"the coverage number is badly distorted; hand the waiver list to the PM when delivering")
    # Stale waivers: a waiver nobody re-reviewed for three months is permanent debt
    import datetime as _dt
    for r in wav:
        d = str((r.get("waiver") or {}).get("date") or "")
        try:
            age = (_dt.date.today() - _dt.date.fromisoformat(d)).days
        except ValueError:
            soft.append(f"waiver {r['id']} has a date that is not ISO: {d!r}, so staleness cannot be judged")
            continue
        if age > STALE_WAIVER_DAYS:
            soft.append(f"waiver {r['id']} has not been re-reviewed for {age} day(s) (>{STALE_WAIVER_DAYS}) — "
                        f"add the case or change the requirement?")

    if args.json:
        print(json.dumps({"domain": args.domain, "total": n, "covered": len(cov),
                          "waived": len(wav), "uncovered": len(unc),
                          "model_errors": hard,
                          "results": results}, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"--- derive-obligations --- domain={args.domain}")
        if hard:
            print("  model or case-table structural error (fix it first, coverage is untrustworthy otherwise):")
            for h in hard:
                print(f"    - {h}")
        for s_ in soft:
            print(f"  ⚠ {s_}")
        print(f"  obligations {n} | covered {len(cov)} | waived {len(wav)} | uncovered {len(unc)}")
        kw = [r for r in cov if r["via"] == "keyword"]
        print(f"  coverage {len(cov)}/{n} = {len(cov)*100//n if n else 0}% (waivers do not count as covered)")
        if kw:
            print(f"  ⚠ {len(kw)} of them decided by keyword rules (not an explicit OBL id in the case) —"
                  f" a copy change can break them; new requirements should cite the OBL id directly")
        if unc:
            print("\n  overlapping gaps (the gate does not pass):")
            for r in unc:
                print(f"    [{r['kind']}] {r['id']}")
                print(f"        {r['desc']}")
        if wav:
            print("\n  ⏸ waived:")
            for r in wav:
                w = r["waiver"]
                print(f"    {r['id']} — {w['reason']}（{w['approved_by']} {w['date']}）")

    if args.out:
        lines = [f"# Coverage report — {args.domain}", "",
                 f"> Derived and reconciled from `00-behavior-model.yaml` by `scripts/derive-obligations.py`.",
                 f"> obligations **{n}** ｜ covered **{len(cov)}** ｜ waived **{len(wav)}** ｜ **uncovered {len(unc)}**", "",
                 "## Uncovered (risk list)", ""]
        if unc:
            lines += ["| obligation | type | note |", "|---|---|---|"]
            lines += [f"| `{r['id']}` | {r['kind']} | {r['desc']} |" for r in unc]
        else:
            lines.append("none")
        lines += ["", "## Waived", ""]
        if wav:
            lines += ["| obligation | reason | approver | date |", "|---|---|---|---|"]
            lines += [f"| `{r['id']}` | {r['waiver']['reason']} | {r['waiver']['approved_by']} | {r['waiver']['date']} |" for r in wav]
        else:
            lines.append("none")
        lines += ["", "## Covered", "",
                  "> `via=keyword` means the match came from keyword rules, not an explicit OBL id in the case — a copy change can break it.",
                  "", "| obligation | type | via | matched cases |", "|---|---|---|---|"]
        lines += [f"| `{r['id']}` | {r['kind']} | {r['via']} | {', '.join(r['cases'][:6])}{' …' if len(r['cases'])>6 else ''} |" for r in cov]
        out = os.path.join(REPO_ROOT, args.out) if not os.path.isabs(args.out) else args.out
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        # in --json mode the report path goes to stderr so the parseable stdout stays clean
        print(f"\n  report: {os.path.relpath(out, REPO_ROOT)}",
              file=sys.stderr if args.json else sys.stdout)

    # Structural errors must fail with or without --strict: coverage is untrustworthy in that state, and
    # returning 0 silently would let the gate read a fake 100% or 0%.
    if hard:
        sys.exit(2)
    if args.strict and unc:
        sys.exit(1)


if __name__ == "__main__":
    main()
