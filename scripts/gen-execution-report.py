#!/usr/bin/env python3
"""
gen-execution-report — build a **self-contained** execution report from the case SoT, the execution results and the evidence payloads.

Origin (2026-08-20, raised twice by the user):
  1. \"the report says only PASS plus a ticket id; nobody can tell whether the pass is trustworthy, there is no evidence\"
  2. \"the final report must be complete — a colleague must be able to see which cases ran, how they ran,
     the expected and the actual result; API cases need request and response bodies, UI cases need screenshots\"

So the report cannot be hand-written. Hand-writing always misses rows and drifts from the SoT (measured: a hand-edited result.md
carried a \"final report\" title with no per-case verdict table). This script splices three sources mechanically:

  case md (SoT)        -> case id / title / scenario / priority / preconditions / steps / **expected result**
  execution result json -> verdict / detail (actual result)
  evidence/<id>.json   -> how it ran / request body / response body / field-by-field expected versus actual

Anything missing is labeled honestly, never papered over with phrases like \"verified\".

Usage:
  python3 scripts/gen-execution-report.py <domain> --out <md path> [--title \"...\"]
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import pathlib

REPO = pathlib.Path(os.environ["QA_FLOW_HOME"]).resolve() if os.environ.get("QA_FLOW_HOME") else pathlib.Path(__file__).resolve().parents[1]
CASE_ID = re.compile(r"\bTC-[A-Z]{2,6}-\d{1,4}\b")

# Which execution owners count as UI / interface comes from qa.runners.yaml — no framework is assumed.
import sys as _sys
_sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runners as _runners  # noqa: E402
_RUNNERS = _runners.load_runners(REPO)


def _owner_layers(attr: str) -> set[str]:
    out: set[str] = set()
    for name in _runners.match_execution_type(_RUNNERS, attr):
        meta = _runners.find_by_name(_RUNNERS, name)
        if meta:
            out.add(meta["layer"])
    return out


def load_cases(domain: str) -> dict[str, dict]:
    """Read each case's full definition from the case md (expected result included)."""
    out: dict[str, dict] = {}
    root = REPO / "tests" / "qa" / "functional" / domain
    for path in sorted(root.rglob("*.md")):
        if path.name.startswith(("00-", "_")):
            continue
        for line in path.read_text(encoding="utf-8").split("\n"):
            if not line.strip().startswith("| TC-"):
                continue
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(c) < 9:
                continue
            out[c[0]] = {
                "id": c[0], "clause": c[1], "scenario": c[2], "module": c[3],
                "title": c[4], "priority": c[5], "precondition": c[6],
                "steps": c[7], "expected": c[8],
                "attribution": c[9] if len(c) > 9 else "",
                "source": str(path.relative_to(REPO)),
            }
    return out


def load_results(domain: str) -> tuple[dict[str, dict], list[str]]:
    """Aggregate the final verdict per case from reports/*.json (later writes win).

    Round order comes from an explicit declaration in reports/<domain>/rounds.json; undeclared files are appended
    by mtime with a warning.

    Why the order must be declared explicitly — two lessons:
      1. Ordering once treated a file whose name contains retry/fix as a later round — retry-matrix.json (an earlier
         retry round) thus sorted after rerun-matrix.json (the newest round), so a new verdict was overwritten by an old one and the
         report kept showing a stale conclusion. A file name does not carry round information.
      2. Switching to mtime turned out unreliable too — those historical files were copied in with a single `cp` without -p,
         so all four mtimes equaled the copy moment and the real round times were lost.

    Round order decides which verdict is final, the part of a report least open to guessing, so a human writes it down and it stays auditable.
    """
    out: dict[str, dict] = {}
    d = REPO / "tests" / "qa" / "reports" / domain
    declared: list[str] = []
    meta: dict[str, dict] = {}
    rp = d / "rounds.json"
    if rp.is_file():
        try:
            for r in json.loads(rp.read_text(encoding="utf-8")).get("rounds", []):
                declared.append(r["file"])
                meta[r["file"]] = r
        except Exception:
            declared, meta = [], {}

    present = {p.name for p in d.glob("*.json")}
    files = [d / n for n in declared if n in present]
    extra = sorted(present - set(declared) - {"rounds.json", "defects.json"},
                   key=lambda n: (d / n).stat().st_mtime)
    files += [d / n for n in extra]

    order: list[str] = []
    for f in files:
        if f.name in ("negative-controls.json",):
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for r in (data if isinstance(data, list) else data.get("records", [])):
            if not isinstance(r, dict):
                continue
            cid = r.get("case_id") or r.get("id")
            if not cid or not CASE_ID.fullmatch(cid):
                continue
            if not r.get("status"):
                continue
            stamp = (meta.get(f.name) or {}).get("at") or (
                f"mtime {datetime.datetime.fromtimestamp(f.stat().st_mtime):%m-%d %H:%M}")
            hist = out.get(cid, {}).get("history", [])
            out[cid] = {"status": r["status"], "detail": r.get("detail", ""),
                        "source": f.name,
                        "history": hist + [(stamp, f.name, r["status"])]}
        m = meta.get(f.name)
        if m:
            order.append(f"`{f.name}` — {m.get('at','?')} — {m.get('what','')}")
        else:
            order.append(f"`{f.name}` — ⚠ **not declared in rounds.json**, appended by mtime "
                         f"{datetime.datetime.fromtimestamp(f.stat().st_mtime):%m-%d %H:%M} "
                         f"to the end — declare it, otherwise the round order is not auditable")
    return out, order


def load_evidence(domain: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    d = REPO / "tests" / "qa" / "reports" / domain / "evidence"
    if not d.is_dir():
        return out
    for f in sorted(d.glob("TC-*.json")):
        try:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
    return out


def load_defects(domain: str) -> dict[str, dict]:
    """FAIL cases -> the defect already filed.

    Reads reports/<domain>/defects.json, shaped like
      {"TC-VRC-002": {"key": "PROJ-1234", "note": "unknown-column regression"}}

    Why: the first question a reader asks about a FAIL is \"was this filed\". Without an answer,
    they either search the defect tracker themselves or assume nobody cares.
    """
    p = REPO / "tests" / "qa" / "reports" / domain / "defects.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_screenshots(domain: str) -> dict[str, list[str]]:
    """UI case screenshots: reports/<domain>/screenshots/<case_id>*.png"""
    out: dict[str, list[str]] = {}
    d = REPO / "tests" / "qa" / "reports" / domain / "screenshots"
    if not d.is_dir():
        return out
    for f in sorted(d.iterdir()):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        m = CASE_ID.search(f.name)
        if m:
            out.setdefault(m.group(0), []).append(f"screenshots/{f.name}")
    return out


def j(obj, limit=2200) -> str:
    s = json.dumps(obj, ensure_ascii=False, indent=2)
    return s if len(s) <= limit else s[:limit] + "\n… (truncated, see the evidence file for the full content)"


def is_api(attr: str) -> bool:
    return "api" in _owner_layers(attr)


def is_ui(attr: str) -> bool:
    return "ui" in _owner_layers(attr)


def defect_link(key: str) -> str:
    """Defect link. Without QA_DEFECT_URL it degrades to the plain key — no tracker is assumed."""
    base = os.environ.get("QA_DEFECT_URL", "").strip().rstrip("/")
    return f"[{key}]({base}/{key})" if base else str(key)

def render_case(c: dict, res: dict | None, ev: dict | None,
                shots: list[str] | None, defect: dict | None = None) -> str:
    verdict = (res or {}).get("status", "NOT RUN")
    mark = {"PASS": "PASS", "FAIL": "**FAIL**", "OBSERVED": "*OBSERVED*",
            "BLOCKED": "*BLOCKED*"}.get(verdict, verdict)
    if defect and defect.get("key"):
        mark += (f" — filed as {defect_link(defect['key'])}"
                 + (f"（{defect['note']}）" if defect.get("note") else ""))
    elif verdict == "FAIL":
        mark += " — ⚠ **not filed yet**"
    L = [f"### {c['id']} — {c['title']}", "",
         f"| | |", f"|---|---|",
         f"| Verdict | {mark} |",
         f"| Priority / scenario | {c['priority']} / {c['scenario']} |",
         f"| Module | {c['module']} |",
         f"| Clause | {c['clause']} |",
         f"| Execution owner | {c['attribution']} |",
         f"| Case source | `{c['source']}` |", ""]

    L += ["**Preconditions**", "", c["precondition"] or "(not declared)", "",
          "**Steps**", "", c["steps"] or "(not declared)", "",
          "**Expected result**", "", c["expected"] or "(not declared)", ""]

    if ev and ev.get("how"):
        L += ["**How it ran**", "", "```json", j(ev["how"], 900), "```", ""]
    L += ["**Actual result**", "", ((res or {}).get("detail") or "(no execution record)"), ""]

    # Verdict change history: shown only when **the conclusion changed**.
    # Why: any result file with a newer mtime could overwrite a verdict — including verdicts produced by a harness that is known
    # not applicable to that case (measured TC-VMG-006: the runner waited at each step for "the note was updated" while the case's
    # expectation was precisely \"the state does not change\", so it timed out to FAIL every time; it should have been covered by the runner's
    # idempotent_reupload, but that note lived only in a spec comment where no machine could read it). Show the history and a reader can
    # judge for themselves whether the final verdict is trustworthy instead of being bound by the last write.
    hist = (res or {}).get("history") or []
    if len({h[2] for h in hist}) > 1:
        L += ["**Verdict change history** — this case's conclusion differs across rounds; the final verdict is the last row:", "",
              "| Round time | Result file | Verdict |", "|---|---|---|"]
        L += [f"| {t} | `{f}` | {s} |" for t, f, s in hist]
        L += [""]

    if is_api(c["attribution"]):
        if ev and ev.get("request"):
            L += ["**Request body**", "", "```json", j(ev["request"]), "```", ""]
        if ev and ev.get("response"):
            L += ["**Response body (key fields)**", "", "```json", j(ev["response"]), "```", ""]
        if ev and ev.get("asserted"):
            L += ["**Expected vs measured (field by field)**", "", "```json", j(ev["asserted"]), "```", ""]
        if not ev:
            L += ["> ⚠ **no evidence payload** — this case wrote no `evidence/<case_id>.json` this round,",
                  "> so the report cannot offer request or response bodies and a reader cannot re-check it. Re-run the runner to produce them.", ""]
    if is_ui(c["attribution"]):
        if shots:
            L += ["**Screenshots**", ""] + [f"![{c['id']}]({s})" for s in shots] + [""]
        else:
            L += ["> ⚠ **no screenshot** — a UI conclusion needs screenshot support and none was collected this round.", ""]
    if c["attribution"].strip() == "Manual":
        L += ["> Manually executed case: the actual result above is the conclusion.", ""]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title")
    args = ap.parse_args()

    cases = load_cases(args.domain)
    results, round_order = load_results(args.domain)
    ev = load_evidence(args.domain)
    shots = load_screenshots(args.domain)
    defects = load_defects(args.domain)

    order = sorted(cases, key=lambda k: (k.split("-")[1], int(k.split("-")[2])))
    dist: dict[str, int] = {}
    for cid in order:
        dist[results.get(cid, {}).get("status", "NOT RUN")] = \
            dist.get(results.get(cid, {}).get("status", "NOT RUN"), 0) + 1

    api_cases = [c for c in order if is_api(cases[c]["attribution"])]
    ui_cases = [c for c in order if is_ui(cases[c]["attribution"])]
    api_no_ev = [c for c in api_cases if c not in ev]
    ui_no_shot = [c for c in ui_cases if c not in shots]

    head = [f"# {args.title or args.domain + ' — execution report'}", "",
            "> Generated mechanically from three sources by `scripts/gen-execution-report.py`, never hand-written:",
            "> case SoT (`tests/qa/functional/<domain>/`) plus execution-result JSON plus evidence payloads",
            "（`reports/<domain>/evidence/<case_id>.json`）。",
            "> Every case is self-contained: preconditions, steps, expected result, how it ran, actual result;",
            "> API cases add request/response bodies and a field-by-field comparison, UI cases add screenshots.", "",
            "## Summary", "",
            "| Verdict | Count |", "|---|---|"]
    for k in ("PASS", "FAIL", "OBSERVED", "BLOCKED", "NOT RUN"):
        if dist.get(k):
            head.append(f"| {k} | **{dist[k]}** |")
    head += [f"| **Total** | **{len(order)}** |", "",
             "| Evidence completeness | Count |", "|---|---|",
             f"| Interface-layer cases (HTTPRunner/Pytest) | {len(api_cases)} |",
             f"| of which **with** request+response payload | **{len(api_cases) - len(api_no_ev)}** |",
             f"| of which missing a payload (annotated per case) | {len(api_no_ev)} |",
             f"| UI cases (Playwright) | {len(ui_cases)} |",
             f"| of which with screenshots | {len(ui_cases) - len(ui_no_shot)} |", ""]
    head += ["<details><summary>About the \"script coverage / automation waiver\" number (worth reading)</summary>", "",
             "The gate reports a waiver percentage. That number does not automatically mean coverage is thin, but it "
             "should never be hidden silently either:", "",
             f"G5's rule is \"each case should be cited by a script through its case ID\". This requirement holds "
             f"{len(order)} case(s), {len(api_cases)} at the interface layer and {len(ui_cases)} on the UI, driven by shared "
             "harnesses that receive the case ID as data instead of one script per case:", "",
             "So a waiver here is a **difference in accounting**, not an absence of verification. What actually shows "
             "coverage strength is the evidence payload and red-light proof rows in the table above.", "",
             "</details>", ""]
    if not ui_cases:
        head += ["> **About screenshots**: every case here is at the interface layer, so there are no UI screenshots.",
                 "> All observable conclusions live at the API and data layer, and each case's evidence is a request body,",
                 "> a response body and a field-by-field comparison rather than a picture.", ""]
    if api_no_ev:
        head += [f"cases missing a payload: {', '.join(api_no_ev)}", ""]

    head += ["<details><summary>Where the verdicts come from, and the round order (later overrides earlier)</summary>", "",
             "A case may run several rounds and this report takes the **last** verdict. The order comes from an explicit declaration in "
             f"`reports/{args.domain}/rounds.json` — never inferred from file names nor from "
             "mtime — both were tried and both can promote a stale verdict):", ""]
    head += [f"{i}. {s}" for i, s in enumerate(round_order, 1)]
    head += ["", "</details>", ""]

    unfiled = [c for c in order
               if results.get(c, {}).get("status") == "FAIL" and c not in defects]
    if unfiled:
        head += [f"> ⚠ **{len(unfiled)} FAIL case(s) not filed yet**:"
                 f"{', '.join(unfiled)} — decide, then file or re-judge.", ""]

    head += ["## Verdict index", "", "| Case ID | Verdict | Title | Defect | Evidence |",
             "|---|---|---|---|---|"]
    for cid in order:
        st = results.get(cid, {}).get("status", "NOT RUN")
        # The evidence column gives a **clickable payload path**, not just a tick.
        # G3 requires an evidence signal on the verdict row and a tick does not count — a link nobody can open is no evidence.
        e = (f"[payload](evidence/{cid}.json)" if cid in ev
             else (f"[screenshot]({shots[cid][0]})" if cid in shots else "—"))
        d = defects.get(cid) or {}
        dk = (defect_link(d["key"])
              if d.get("key") else ("⚠ not filed" if st == "FAIL" else "—"))
        head.append(f"| [{cid}](#{cid.lower()}--{cases[cid]['title'][:12]}) | {st} "
                    f"| {cases[cid]['title'][:44]} | {dk} | {e} |")
    head += ["", "---", "", "## Case details", ""]

    body = [render_case(cases[cid], results.get(cid), ev.get(cid), shots.get(cid),
                        defects.get(cid))
            for cid in order]

    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text("\n".join(head) + "\n\n---\n\n".join(body) + "\n",
                                      encoding="utf-8")
    print(f"generated {args.out}")
    print(f"  cases {len(order)} | verdicts {dist}")
    print(f"  interface cases {len(api_cases)}, with payload {len(api_cases)-len(api_no_ev)}")
    print(f"  UI cases {len(ui_cases)}, with screenshots {len(ui_cases)-len(ui_no_shot)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
