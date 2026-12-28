#!/usr/bin/env python3
"""export-cases — hand the functional cases to whatever test-case platform you use (optional).

The flow keeps the cases in the repository (`tests/qa/functional/<feature>/*.md`) as the source
of truth and assumes no test-case management platform. When a team does use one (TCAP, TestRail,
Xray, Zephyr, a home-grown sheet...), this script produces a platform-neutral CSV and can call
one command of your choosing to push it — the kit ships no vendor integration.

Usage:
    python3 scripts/export-cases.py <feature>
    python3 scripts/export-cases.py <feature> --out tests/qa/reports/<feature>/cases-export.csv

Pushing to a platform (all optional; set in qa.env or the environment):
    QA_CASE_SYNC_CMD='curl -sS -F file=@{csv} -F feature={feature} https://tcap.example.com/api/import'
    QA_CASE_SYNC_CMD='python3 ci/push_to_tcap.py --csv {csv} --feature {feature}'

`{csv}` and `{feature}` are substituted before the command runs through the shell. A non-zero
exit turns the export into a failure, so a broken push is never reported as done.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ["QA_FLOW_HOME"]).resolve() if os.environ.get("QA_FLOW_HOME") else Path(__file__).resolve().parent.parent


def _load_report_module():
    spec = importlib.util.spec_from_file_location("gen_cases_report", ROOT / "scripts" / "gen-cases-report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Export functional cases as a platform-neutral CSV")
    ap.add_argument("feature")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    mod = _load_report_module()
    base, files = mod.discover(args.feature)
    rows = mod.parse(base, files)
    if not rows:
        print(f"[export-cases] no cases found under {os.path.relpath(base, ROOT)}", file=sys.stderr)
        return 1

    out = Path(args.out) if args.out else ROOT / "tests" / "qa" / "reports" / args.feature / "cases-export.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    header = ["Case ID", "Module", "Section", "Title", "Priority", "Preconditions",
              "Steps", "Expected result", "Execution owner", "Clause / obligation"]
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for r in rows:
            w.writerow([
                r.get("Case ID", ""), r.get("_group", ""), r.get("_section", ""), r.get("Title", ""),
                r.get("Priority", ""), r.get("Preconditions", ""), r.get("Steps", ""),
                r.get("Expected result", ""), r.get("Execution owner", ""), r.get("User story", ""),
            ])
    print(f"[export-cases] wrote {os.path.relpath(out, ROOT)} ({len(rows)} case(s))")

    cmd_tpl = os.environ.get("QA_CASE_SYNC_CMD", "").strip()
    if not cmd_tpl:
        print("[export-cases] QA_CASE_SYNC_CMD is not set — CSV only, nothing pushed to a case platform")
        return 0
    cmd = cmd_tpl.replace("{csv}", str(out)).replace("{feature}", args.feature)
    print(f"[export-cases] running QA_CASE_SYNC_CMD: {cmd}")
    proc = subprocess.run(cmd, shell=True, cwd=str(ROOT))
    if proc.returncode != 0:
        print(f"[export-cases] sync command failed with exit code {proc.returncode}", file=sys.stderr)
        return proc.returncode or 1
    print("[export-cases] sync command finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())