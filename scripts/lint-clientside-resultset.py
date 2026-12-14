#!/usr/bin/env python3
"""
lint-clientside-resultset — the R5 / §3.2.3b either-or coverage gate (automation-common-standards.md).

A data-interaction Playwright case (filter / search / sort / tab) must assert the result set — server shape via a network
assertion (R1-R4), client shape via R5 (a DOM result-set invariant). The standard applies to **every P0/P1 data-interaction case**,
so this lint decides **per test()**, not per file — per file would let one case's assertion clear other weak cases in the same spec,
producing a false negative).

Decision (per test): for a test whose title carries a data-interaction keyword, its **own body** passes if any of these holds:
  - network assertion: waitForResponse / waitForRequest / expectGraphQLRequest
  - result-set assertion: calls expectEveryVisibleRowMatches / visibleRows, or a toHaveCount on a row or text
  - waiver: `// result-set-exempt: <reason>` inside the body (or a file-level waiver declared at the top)
otherwise the case is a violation (it likely checks only that a control exists, CSS, or a single row).

Usage: python3 scripts/lint-clientside-resultset.py [--path tests/e2e/specs] [--json]
Exit code: violations -> 1; clean -> 0.
"""
import argparse
import json
import re
import sys
from pathlib import Path

DATA_KW = re.compile(r"filter|search|sort|\btab\b|\bview\b|筛选|搜索|排序|切换|视图|过滤", re.IGNORECASE)
# Match real test definitions only (test( / test.skip|only|fixme|fail( ), excluding test.step(/describe(/info( and the like
TEST_START = re.compile(r"""\btest(?:\.(?:skip|only|fixme|fail))?\(\s*(['"`])(?P<title>(?:\\.|(?!\1).)*)\1""")
# Network / response-contract assertion signals: direct waitForResponse/Request, or a helper returning a response that the test
# body then asserts on (response.json() / postDataJSON) — the latter covers order's applyFilterViaUI and friends.
NET = re.compile(r"waitForResponse|waitForRequest|expectGraphQLRequest|\.json\s*\(\s*\)|postDataJSON")
RESULTSET = re.compile(r"expectEveryVisibleRowMatches|visibleRows\s*\(")
# count assertions on rows or text (covering negative "0 rows" and "exactly 1 row" result-set decisions)
COUNT_ON_ROWS = re.compile(r"toHaveCount\s*\(")
ROWISH = re.compile(r"getByRole\(\s*['\"]row['\"]|tbody tr|getByText|visibleRows")
EXEMPT = re.compile(r"result-set-exempt\s*:", re.IGNORECASE)


def split_tests(text: str):
    """Split into [(title, body)]; body runs from this test( to the next test(."""
    starts = [(m.start(), m.group("title")) for m in TEST_START.finditer(text)]
    out = []
    for i, (pos, title) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        out.append((title, text[pos:end], pos))
    return out, (starts[0][0] if starts else len(text))


def body_has_resultset(body: str) -> bool:
    if NET.search(body) or RESULTSET.search(body) or EXEMPT.search(body):
        return True
    # count assertion plus a row/text locator = an assertion on the result set (negative form included)
    if COUNT_ON_ROWS.search(body) and ROWISH.search(body):
        return True
    return False


def scan_file(p: Path):
    text = p.read_text(encoding="utf-8", errors="ignore")
    tests, first_test_pos = split_tests(text)
    if not tests:
        return []
    # A result-set-exempt marker before the first test -> the whole file is waived (a purely structural spec)
    if EXEMPT.search(text[:first_test_pos]):
        return []
    violations = []
    for title, body, _pos in tests:
        if not DATA_KW.search(title):
            continue
        if body_has_resultset(body):
            continue
        violations.append({"file": str(p), "test": title.strip()})
    return violations


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default="tests/e2e/specs")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = Path(args.path)
    if not root.exists():
        print(f"lint-clientside-resultset: path not found: {root}", file=sys.stderr)
        return 0

    violations = []
    for p in sorted(root.rglob("*.spec.ts")):
        violations.extend(scan_file(p))

    if args.json:
        print(json.dumps({"violations": violations}, ensure_ascii=False, indent=2))
    elif not violations:
        print("lint-clientside-resultset: OK - no violation (every data-interaction case has a network assertion, a result-set assertion or a waiver)")
    else:
        by_file: dict[str, list[str]] = {}
        for v in violations:
            by_file.setdefault(v["file"], []).append(v["test"])
        print(f"lint-clientside-resultset: {len(violations)} data-interaction case(s) possibly violate the R5 / either-or gate (decided per test):")
        for f, tests in by_file.items():
            print(f"  [R5] {f}")
            for t in tests:
                print(f"        · {t[:88]}")
        print("  -> add an expectEveryVisibleRowMatches result-set assertion, a network assertion, or `// result-set-exempt: <reason>` to each")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
