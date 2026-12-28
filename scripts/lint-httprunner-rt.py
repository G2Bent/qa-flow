#!/usr/bin/env python3
"""
Lint: every HTTPRunner step in tests/integration/**/*.yaml must have an
rt response-time assertion (or be explicitly exempted).

Standard: .agents/skills/qa-skill/references/core/performance-monitoring.md §2

A step PASSES the lint if either:
  - its `validate` block contains a `check` field that includes
    `${rt($response)}`; or
  - the step body has a `# rt-exempt: <reason>` comment — used for the
    long-poll / SSE / file download cases listed in the standard.

Implementation note: stdlib-only — we deliberately avoid PyYAML so this lint
runs out-of-the-box in a fresh clone without `pip install`. We only need to
locate validate blocks and check string presence, which is a line-based job.

If a future scripts/ helper DOES need a third-party Python dep, the canonical
install path is `scripts/requirements.txt`
(`python3 -m venv .venv && pip install -r scripts/requirements.txt`).
Don't add untracked `pip install <x>` hidden in some commit — adding the dep to
that file is the only acceptable path.

Usage:
    python3 scripts/lint-httprunner-rt.py [--root <dir>] [--quiet]

Exit codes:
    0  every step passes
    1  one or more steps missing rt assertion
    2  internal error (e.g. integration dir not found)
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(os.environ["QA_FLOW_HOME"]).resolve() if os.environ.get("QA_FLOW_HOME") else Path(__file__).resolve().parent.parent

PLACEHOLDER_FILE = re.compile(r"(planned|blocked|todo|draft|disabled|\.skip)", re.I)

DEFAULT_ROOTS = [REPO_ROOT / "tests" / "integration"]
RT_MARKER = "${rt($response)}"
EXEMPT_RE = re.compile(r"#\s*rt-exempt:\s*(.+)", re.IGNORECASE)

# Match a top-level `teststeps:` key (any indent). We later validate that
# the indent is consistent with the file's other top-level keys.
TESTSTEPS_RE = re.compile(r"^(\s*)teststeps:\s*(?:#.*)?$")

# Match a step start — `- name:` line at the indent expected for teststeps
# children. We accept any indent and rely on indent-tracking to know we're
# still in the teststeps block.
STEP_NAME_RE = re.compile(r"^(\s*)-\s+name\s*:\s*[\"']?(.+?)[\"']?\s*(?:#.*)?$")

# `validate:` line under a step
VALIDATE_RE = re.compile(r"^(\s*)validate\s*:\s*(?:#.*)?$")


def display_path(path: Path) -> str:
    """Render `path` relative to repo root when possible — keeps lint output
    consistent with other close-gate diagnostics."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def lint_file(path: Path) -> list[str]:
    """Return list of human-readable error messages (empty = pass)."""
    rel = display_path(path)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        return [f"{rel}: failed to read — {e}"]

    # Detect file shape: there must be a `teststeps:` block. If not, this
    # isn't an HTTPRunner testcase YAML — skip silently (matches our previous
    # PyYAML-based behaviour).
    teststeps_indent: int | None = None
    teststeps_line: int | None = None
    for i, line in enumerate(lines):
        m = TESTSTEPS_RE.match(line)
        if m:
            teststeps_indent = len(m.group(1))
            teststeps_line = i
            break
    if teststeps_indent is None:
        return []

    errors: list[str] = []

    # Walk lines starting after `teststeps:`. Each step begins with a
    # `- name:` line at indent > teststeps_indent. The step body extends
    # until the next sibling step or until indentation drops back to (or
    # below) teststeps_indent + 2.
    i = teststeps_line + 1
    step_child_indent: int | None = None
    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip()
        if not stripped.strip():
            i += 1
            continue

        # Has indentation dropped out of the teststeps block?
        leading_ws = len(line) - len(line.lstrip(" "))
        if leading_ws <= teststeps_indent and stripped.strip():
            break

        m = STEP_NAME_RE.match(line)
        if not m:
            i += 1
            continue

        # Establish the step-list indent on the first step we see.
        cur_indent = len(m.group(1))
        if step_child_indent is None:
            step_child_indent = cur_indent
        elif cur_indent != step_child_indent:
            # A `- name:` line at unexpected indent — likely a nested
            # request body element, not a real step. Skip.
            i += 1
            continue

        step_name = m.group(2).strip()
        step_line_no = i + 1

        # Locate the step body — lines from i+1 up to (exclusive) the next
        # `- name:` at the same indent, or until indent drops out.
        j = i + 1
        step_body_end = len(lines)
        while j < len(lines):
            child = lines[j]
            child_stripped = child.rstrip().strip()
            if not child_stripped:
                j += 1
                continue
            child_indent = len(child) - len(child.lstrip(" "))
            if child_indent <= teststeps_indent:
                # left the teststeps block entirely
                step_body_end = j
                break
            m_step = STEP_NAME_RE.match(child)
            if m_step and len(m_step.group(1)) == step_child_indent:
                # next sibling step starts here
                step_body_end = j
                break
            j += 1
        else:
            step_body_end = len(lines)

        body_lines = lines[i:step_body_end]

        # Look for rt-exempt comment anywhere in body.
        exempt = None
        for bl in body_lines:
            em = EXEMPT_RE.search(bl)
            if em:
                exempt = em.group(1).strip()
                break

        if exempt is not None:
            i = step_body_end
            continue

        # Find the validate block within body_lines and check for rt marker.
        validate_indent: int | None = None
        rt_present = False
        for k, bl in enumerate(body_lines):
            if validate_indent is None:
                vm = VALIDATE_RE.match(bl)
                if vm:
                    validate_indent = len(vm.group(1))
                continue
            # Inside validate block: child must be indented deeper than
            # validate_indent and start with `- `. Else we've left it.
            bl_stripped = bl.rstrip().strip()
            if not bl_stripped:
                continue
            child_indent = len(bl) - len(bl.lstrip(" "))
            if child_indent <= validate_indent:
                # Left the validate block.
                validate_indent = None
                # Don't break — there may be additional validate blocks
                # (unusual but legal); also re-scan from this line.
                vm = VALIDATE_RE.match(bl)
                if vm:
                    validate_indent = len(vm.group(1))
                continue
            if not bl.lstrip().startswith("-"):
                # not a list item; could be `errors:` etc.
                continue
            if RT_MARKER in bl:
                rt_present = True
                break

        if not rt_present:
            errors.append(
                f"{rel}:{step_line_no}: step '{step_name}' missing rt assertion "
                f"(add `- {{check: '{RT_MARKER}', comparator: less_than, expect: 700}}` "
                f"or `# rt-exempt: <reason>` per performance-monitoring.md §2)"
            )

        i = step_body_end

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        action="append",
        type=Path,
        help="Override scan root (default: tests/integration). Repeatable.",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress success summary.")
    parser.add_argument(
        "--feature",
        help="scan only this feature's directory (tests/integration/<feature>/). "
             "close-gate uses it to avoid cross-feature pollution: measured on 2026-08-19, can-close <new feature> "
             "was blocked by demo-a's legacy violations, which have nothing to do with this requirement.",
    )
    args = parser.parse_args()

    roots = args.root or DEFAULT_ROOTS
    if args.feature:
        roots = [r / args.feature for r in roots if (r / args.feature).is_dir()]
        if not roots:
            if not args.quiet:
                print(f"lint-httprunner-rt: feature {args.feature!r} has no HTTPRunner directory, skipped")
            return 0
    yaml_files: list[Path] = []
    for root in roots:
        if not root.exists():
            print(f"error: scan root not found: {root}", file=sys.stderr)
            return 2
        yaml_files.extend(sorted(root.rglob("*.yaml")))
        yaml_files.extend(sorted(root.rglob("*.yml")))

    all_errors: list[str] = []
    files_scanned = 0
    for path in yaml_files:
        if path.name in {".env", "config.yaml"}:
            continue
        # Files that call themselves planned/blocked/draft/disabled are placeholders, not this round's delivery.
        # G5 already excluded them; this lint did not -> the same file was ignored in one place and blocked the close in another.
        if PLACEHOLDER_FILE.search(path.name):
            continue
        files_scanned += 1
        all_errors.extend(lint_file(path))

    if all_errors:
        for e in all_errors:
            print(e, file=sys.stderr)
        print(
            f"\nlint-httprunner-rt: {len(all_errors)} violation(s) across "
            f"{files_scanned} YAML(s) — see "
            f".agents/skills/qa-skill/references/core/performance-monitoring.md §2",
            file=sys.stderr,
        )
        return 1

    if not args.quiet:
        print(f"lint-httprunner-rt: ✓ {files_scanned} YAML(s) clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
