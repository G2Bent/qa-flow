#!/usr/bin/env python3
"""
negative-control — layer 4: the red-light ledger and gate for assertions.

Origin (2026-08-20):
  the first three layers only prove an assertion **formally** points at the right place —
    lint-spec-assertions   the assertion is not tautological or empty
    G5 + fidelity S1      it is not a mass-produced hollow shell
    [F-MATRIX]             it asserts the field_path declared in field_matrix
  none of them prove it **really goes red**.

  A live example this round: TC-D-002 failed on its first run, but **for the wrong reason** (an async / field mismatch
  unrelated to the behavior under test). Only reading the diff found it, not a mechanism. Had it happened to pass,
  that assert defect would have shipped with a green light.

  The only proof is: **break the behavior once, see whether the assertion goes red, and check why it went red**.

Ledger format (one per domain, tests/qa/reports/<domain>/negative-controls.json):

  {
    "records": [
      {
        "case_id": "TC-D-001",
        "mutation": "move-value-to-wrong-path",      # machine-readable mutation id
        "mutation_desc": "move the alpha value from note.tagCount to title",
        "went_red": true,                             # did the assertion go red after the mutation
        "red_reason": "wrong field: expected note.tagCount...",
        "expect_reason_contains": "wrong field",         # the **reason** it went red must contain this
        "observed_at": "2026-08-20T09:00:00+08:00",
        "produced_by": "runner.py --prove"           # must be produced by the runner
      }
    ]
  }

Hard conditions for a valid record (all required):
  - went_red == true                    not red after the mutation = the assertion has no power
  - red_reason non-empty and containing expect_reason_contains
                                        red but for the wrong reason = the assertion points at the wrong thing (TC-D-002 shape)
  - produced_by non-empty               a manually ticked box is not evidence

Usage:
  python3 scripts/negative-control.py check <domain> [--json]
  python3 scripts/negative-control.py baseline           # snapshot the backlog, block only new ones
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BASELINE = os.path.join(REPO_ROOT, ".agents", "skills", "qa-skill", "references",
                        "core", "negative-control-baseline.json")

NEEDS_AUTOMATION = ("playwright", "httprunner", "pytest")


def ledger_path(domain: str) -> str:
    return os.path.join(REPO_ROOT, "tests", "qa", "reports", domain, "negative-controls.json")


def load_ledger(domain: str) -> dict:
    try:
        with open(ledger_path(domain), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def find_manifest(domain: str) -> str | None:
    """The manifest lives under tests/qa/functional/<feature>/; the api subdirectory is only a historical fallback.

    An implementation copied here looked under tests/qa/api/<domain>/ — that directory does not exist in the current layout,
    so the waive set was always empty and the negative control counted already-waived cases as ones that must prove themselves.
    """
    for sub in ("functional", "api"):
        root = os.path.join(REPO_ROOT, "tests", "qa", sub, domain)
        if not os.path.isdir(root):
            continue
        cands = sorted(f for f in os.listdir(root) if "manifest" in f and f.endswith(".json"))
        if cands:
            return os.path.join(root, cands[-1])
    return None


def load_baseline() -> dict:
    try:
        with open(BASELINE, encoding="utf-8") as fh:
            return json.load(fh).get("baseline") or {}
    except (OSError, json.JSONDecodeError):
        return {}


def valid_record(r: dict) -> tuple[bool, str]:
    """Whether a record counts as valid evidence."""
    if not isinstance(r, dict):
        return False, "not an object"
    if not r.get("case_id"):
        return False, "missing case_id"
    if r.get("exempt"):
        # Explicit waiver: when the baseline verdict is OBSERVED (expected behavior undefined) the assertion declared no expectation,
        # so a negative control cannot be built. It needs a reason plus runner production, never a hand tick.
        if not str(r.get("exempt_reason") or "").strip():
            return False, "exempt record missing exempt_reason"
        if not str(r.get("produced_by") or "").strip():
            return False, "exempt record missing produced_by — even a waiver must be decided by the runner"
        return True, ""
    if not r.get("mutation"):
        return False, "missing mutation (mutation id)"
    if r.get("went_red") is not True:
        return False, "went_red != true — the assertion did not go red after the mutation, so it has no power"
    reason = str(r.get("red_reason") or "")
    if not reason.strip():
        return False, "missing red_reason — it went red but the reason was not recorded, so it cannot be checked"
    want = str(r.get("expect_reason_contains") or "").strip()
    if not want:
        return False, "missing expect_reason_contains — without declaring the expected failure reason there is no way to tell"
    if want not in reason:
        return False, (f"the reason does not match the expectation: expected to contain {want!r}, got {reason[:80]!r} — "
                       f"this is exactly the TC-D-002 shape (red, but for another reason)")
    if not str(r.get("produced_by") or "").strip():
        return False, "missing produced_by — evidence must come from the runner, a hand-written one does not count"
    return True, ""


def needs_from_sot(domain: str) -> dict[str, str]:
    """The cases that must prove themselves come from the **case markdown (SoT)**, not the manifest.

    Measured on 2026-08-20: the old implementation read needs from the manifest — cutting the manifest to 3 rows shrank
    \"needs proof\" from 8 to 3, and the negative-control gate was bypassed by deleting one line. G5 had long avoided this trap
    (it reads the case markdown), and the negative control hit it again. Hitting the same trap twice means \"the only source for
    requirement-side data is the case markdown\" belongs in shared gate logic, not in each implementation.
    """
    import importlib.util as u
    spec = u.spec_from_file_location("g", os.path.join(REPO_ROOT, "scripts", "qa-gates.py"))
    g = u.module_from_spec(spec)
    spec.loader.exec_module(g)
    return {cid: et for cid, et in (g.needs_automation_from_cases(domain) or {}).items()}


def check(domain: str) -> dict:
    mf = find_manifest(domain)
    needs: dict[str, str] = needs_from_sot(domain)
    waived: set[str] = set()
    if mf:
        try:
            with open(mf, encoding="utf-8") as fh:
                m = json.load(fh)
        except (OSError, json.JSONDecodeError):
            m = {}
        for w in m.get("automation_waivers") or []:
            if isinstance(w, dict):
                cid = w.get("case_id") or w.get("case") or w.get("id")
                if cid and w.get("reason") and w.get("approved_by"):
                    waived.add(str(cid))

    ledger = load_ledger(domain)
    proven: dict[str, list] = {}
    bad: list[str] = []
    for r in ledger.get("records") or []:
        ok, why = valid_record(r)
        cid = str((r or {}).get("case_id") or "?")
        if ok:
            proven.setdefault(cid, []).append(r)
        else:
            bad.append(f"{cid}: {why}")

    base = set(load_baseline().get(domain) or [])
    required = {c for c in needs if c not in waived}
    missing = sorted(required - set(proven) - base)
    grandfathered = sorted((required - set(proven)) & base)

    errors, warns = [], []
    for b in bad:
        errors.append(f"[NEG-CTRL] the ledger holds invalid record(s) — {b}")
    if missing:
        errors.append(
            f"[NEG-CTRL] {len(missing)}/{len(required)} automated case(s) have no red-light proof — "
            f"their assertions are only proven to point at the right place formally, not that they go red when behavior breaks. "
            f"Run the runner in --prove mode to produce evidence, or register a waiver:"
            f"{', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}")
    if grandfathered:
        warns.append(f"{len(grandfathered)} sit inside the legacy baseline and do not block this round (fixing one removes one line)")
    return {"domain": domain, "required": len(required), "proven": len(proven),
            "missing": missing, "grandfathered": grandfathered,
            "waived": len(waived), "errors": errors, "warns": warns}


def domains() -> list[str]:
    root = os.path.join(REPO_ROOT, "tests", "qa", "functional")
    if not os.path.isdir(root):
        return []
    return sorted(d for d in os.listdir(root)
                  if os.path.isdir(os.path.join(root, d)) and not d.startswith("_"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "baseline"])
    ap.add_argument("domain", nargs="?")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.cmd == "baseline":
        base = {}
        for d in domains():
            r = check(d)
            if r["missing"]:
                base[d] = r["missing"]
        os.makedirs(os.path.dirname(BASELINE), exist_ok=True)
        with open(BASELINE, "w", encoding="utf-8") as fh:
            json.dump({
                "_why": ("The legacy baseline for red-light proof. When layer 4 was enabled on 2026-08-20, no existing automated case"
                          " had negative-control evidence — all are recorded here without blocking, and only new ones are gated."
                          " Fix one and delete its line here; the list may only shrink."),
                "_generated": "2026-08-20",
                "baseline": base,
            }, fh, ensure_ascii=False, indent=2)
        total = sum(len(v) for v in base.values())
        print(f"[baseline] recorded {total} entr(ies) ({len(base)} domain(s)) -> "
              f"{os.path.relpath(BASELINE, REPO_ROOT)}")
        return 0

    if not args.domain:
        sys.exit("[ERR] check needs a domain")
    r = check(args.domain)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 1 if r["errors"] else 0
    print(f"--- red-light proof --- domain={r['domain']}")
    print(f"  needs proof {r['required']} / proven {r['proven']}"
          f" / waived {r['waived']} / inside the legacy baseline {len(r['grandfathered'])}")
    for w in r["warns"]:
        print(f"  ⚠ {w}")
    for e in r["errors"]:
        print(f"  ❌ {e}")
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
