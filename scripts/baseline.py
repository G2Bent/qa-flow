#!/usr/bin/env python3
"""
baseline — behavior snapshot plus diff gate (zero-enumeration regression detection).

Why it exists (conclusion from the 2026-08-19 review):
  missed coverage = the case set is a subset of the set that should be tested. That set cannot be enumerated — adding
  more case types always misses one shape nobody thought of. The only mechanism that also works on **unknown shapes** is a diff:
      do not declare \"how it should be\", only declare \"what the requirement did not ask to change must not change\".
  Nobody has to enumerate cases for that.

  Evidence: the demo-b production bug (after a Specific->All switch, other statuses stopped being pushed) —
  the config read model was perfectly clean, and any \"change then read the config back\" check would say PASS; a **behavior snapshot** exposes it at once.
  TC-WEM-001 already said \"push results per endpoint are identical before and after the migration\" and had never really run,
  because this tool was the missing piece.

Usage:
  # capture the baseline before development
  python3 scripts/baseline.py capture <feature> --label before
  # capture again after development and diff against the baseline (a difference outside the allowlist -> exit 1)
  python3 scripts/baseline.py capture <feature> --label after
  python3 scripts/baseline.py diff <feature> --from before --to after

  # read-only probes only (default); add --include-mutating to also run probes that create data
  python3 scripts/baseline.py capture <feature> --label before --include-mutating

Probe declaration: tests/qa/functional/<feature>/00-baseline-probes.yaml
Expected-change allowlist: expected_changes in the same file (or probe_id / path prefixes via --expect)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

import yaml

REPO_ROOT = os.path.abspath(os.environ.get("QA_FLOW_HOME") or os.path.join(os.path.dirname(__file__), ".."))

# Volatile values scrubbed by default — otherwise every snapshot differs and the diff is pure noise.
# Only scrub things whose shape is fixed but whose value changes every run; business values are left alone.
DEFAULT_SCRUB = [
    (r"\b[0-9a-f]{32}\b", "<ID32>"),
    (r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<UUID>"),
    (r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?", "<TS>"),
    (r"\b\d{4}-\d{2}-\d{2}\b", "<DATE>"),
]


SENSITIVE_VAR_RE = re.compile(r"(token|secret|password|passwd|api[_-]?key|session|cookie)", re.I)


def redact_vars(variables: dict[str, str]) -> dict[str, str]:
    """Snapshots get committed, so tokens and passwords inside variables never reach the disk.

    A name that hits a sensitive word is replaced wholesale with <REDACTED>, and every other value still passes the default scrub regex —
    that also covers someone stuffing a token into base_url.
    """
    out: dict[str, str] = {}
    for key, value in variables.items():
        if SENSITIVE_VAR_RE.search(key):
            out[key] = "<REDACTED>"
            continue
        text = str(value)
        for pattern, replace in DEFAULT_SCRUB:
            text = re.sub(pattern, replace, text)
        out[key] = text
    return out


def sh(cmd: str, timeout: int = 600) -> str:
    """login + interactive zsh: picks up local env such as API_TOKEN; some CLIs print to stderr."""
    p = subprocess.run(["zsh", "-lic", cmd], capture_output=True, text=True, timeout=timeout)
    return p.stdout if p.stdout.strip() else p.stderr


# ---------------------------------------------------------------------------
# Normalization: make two snapshots comparable
# ---------------------------------------------------------------------------

def jpath(obj, path: str):
    """A minimal jq path: .a.b[0].c — good enough, no dependency."""
    cur = obj
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", path.strip().lstrip(".")):
        if cur is None:
            return None
        if part.startswith("["):
            i = int(part[1:-1])
            cur = cur[i] if isinstance(cur, list) and len(cur) > i else None
        else:
            cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def scrub(value, patterns):
    if isinstance(value, str):
        for pat, repl in patterns:
            value = re.sub(pat, repl, value)
        return value
    if isinstance(value, dict):
        return {k: scrub(v, patterns) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, patterns) for v in value]
    return value


def canon(value, keep=None, sort_by=None):
    """Normalize: project fields, sort stably, sort scalar lists recursively — removes ordering and irrelevant-field noise.

    Key detail: an object list with sort_by becomes a **map keyed by that field's value** instead of an array.
    Otherwise adding or removing one element shifts every later array index and the diff explodes into fake differences;
    as a map, an addition only adds a key, every other element keeps its path, and the path carries the business identity
    (`demo-b-config-shape.2024-07.xxx` instead of `[3].xxx`).
    """
    if isinstance(value, list):
        items = [canon(v, keep) for v in value]
        if sort_by and items and all(isinstance(i, dict) for i in items):
            keyed = {}
            for i, it in enumerate(items):
                k = it.get(sort_by)
                k = json.dumps(k, sort_keys=True, default=str) if isinstance(k, (dict, list)) else str(k)
                if k in keyed:               # a key collision degrades to an index suffix instead of silently losing data
                    k = f"{k}#{i}"
                keyed[k] = it
            return dict(sorted(keyed.items()))
        if all(not isinstance(i, (dict, list)) for i in items):
            items.sort(key=lambda x: json.dumps(x, default=str))
        return items
    if isinstance(value, dict):
        d = {k: canon(v, keep) for k, v in value.items() if (keep is None or k in keep)}
        return dict(sorted(d.items()))
    return value


def json_payload(raw: str):
    """Extract the JSON payload from command output, tolerating shell banners and warnings mixed in.

    A login shell (zsh) with a missing oh-my-zsh theme, conda or direnv notices and so on all leak into the output,
    so json.loads on the whole blob fails — the probe then degrades to line text, extract gets None,
    the two snapshots are always equal, and the diff gate fails silently.
    """
    try:
        return json.loads(raw), True
    except Exception:
        pass
    for line in reversed([l.strip() for l in raw.splitlines() if l.strip()]):
        try:
            return json.loads(line), True
        except Exception:
            continue
    # pretty-printed multi-line JSON: cut from the last '{' or '['
    for idx in range(len(raw) - 1, -1, -1):
        if raw[idx] in "{[":
            try:
                return json.loads(raw[idx:]), True
            except Exception:
                continue
    return None, False


def run_probe(pr: dict, variables: dict, patterns) -> dict:
    cmd = pr["cmd"]
    for k, v in variables.items():
        cmd = cmd.replace("{" + k + "}", str(v))
    raw = sh(cmd, timeout=int(pr.get("timeout", 600)))

    data = None
    # accept a runner envelope of {status_code, body: "<json>"}
    parsed, ok = json_payload(raw)
    try:
        if not ok:
            raise ValueError("not json")
        if isinstance(parsed, dict) and "body" in parsed and isinstance(parsed["body"], str):
            try:
                parsed = json.loads(parsed["body"])
            except Exception:
                pass
        data = parsed
    except Exception:
        # not JSON: degrade to a line-text snapshot (still diffable)
        data = [l.rstrip() for l in raw.strip().split("\n") if l.strip()]

    if pr.get("extract"):
        data = jpath(data, pr["extract"])
    data = scrub(data, patterns)
    data = canon(data, keep=pr.get("keep"), sort_by=pr.get("sort_by"))
    return {"id": pr["id"], "desc": pr.get("desc", ""), "mutating": bool(pr.get("mutating")), "value": data}


# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------

def flatten(value, prefix=""):
    """Flatten into path -> scalar so a difference can be located precisely."""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out.update(flatten(v, f"{prefix}[{i}]"))
    else:
        out[prefix] = value
    return out


def diff_snapshots(a: dict, b: dict, expected: list[str]):
    """Return (unexpected, expected_hits); each item is (path, before, after)."""
    pa = {p["id"]: p for p in a["probes"]}
    pb = {p["id"]: p for p in b["probes"]}
    unexpected, expected_hits = [], []

    def classify(path, before, after):
        for pref in expected:
            if path == pref or path.startswith(pref):
                expected_hits.append((path, before, after))
                return
        unexpected.append((path, before, after))

    for pid in sorted(set(pa) | set(pb)):
        if pid not in pa:
            classify(f"{pid}", "<probe missing>", "<new probe>")
            continue
        if pid not in pb:
            classify(f"{pid}", "<probe present>", "<probe gone>")
            continue
        fa, fb = flatten(pa[pid]["value"]), flatten(pb[pid]["value"])
        for key in sorted(set(fa) | set(fb)):
            va, vb = fa.get(key, "<missing>"), fb.get(key, "<missing>")
            if va != vb:
                classify(f"{pid}.{key}" if key else pid, va, vb)
    return unexpected, expected_hits


# ---------------------------------------------------------------------------
# I/O
# ---------------------------------------------------------------------------

def spec_path(feature): return os.path.join(REPO_ROOT, "tests/qa/functional", feature, "00-baseline-probes.yaml")
def snap_dir(feature): return os.path.join(REPO_ROOT, "tests/qa/reports", feature, "baselines")
def snap_path(feature, label): return os.path.join(snap_dir(feature), f"{label}.json")


def load_spec(feature):
    p = spec_path(feature)
    if not os.path.exists(p):
        sys.exit(f"[ERR] missing the probe declaration: {os.path.relpath(p, REPO_ROOT)}\n"
                 f"      a behavior snapshot needs to declare what to capture; see tests/qa/_BASELINE-GUIDE.md")
    return yaml.safe_load(open(p, encoding="utf-8"))


def cmd_capture(args):
    spec = load_spec(args.feature)
    variables = dict(spec.get("vars") or {})
    for kv in args.var or []:
        k, _, v = kv.partition("=")
        variables[k] = v
    patterns = DEFAULT_SCRUB + [(p["pattern"], p.get("replace", "<X>")) for p in (spec.get("scrub") or [])]

    probes = spec.get("probes") or []
    picked = [p for p in probes if args.include_mutating or not p.get("mutating")]
    skipped = [p["id"] for p in probes if p not in picked]

    print(f"--- baseline capture --- feature={args.feature} label={args.label}")
    results = []
    for pr in picked:
        print(f"  [probe] {pr['id']} …", flush=True)
        results.append(run_probe(pr, variables, patterns))
    if skipped:
        print(f"  [skip] probes that create data (run them with --include-mutating): {', '.join(skipped)}")

    os.makedirs(snap_dir(args.feature), exist_ok=True)
    out = {"feature": args.feature, "label": args.label, "vars": redact_vars(variables),
           "skipped_mutating": skipped, "probes": results}
    with open(snap_path(args.feature, args.label), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2, sort_keys=True, default=str)
    print(f"  saved: {os.path.relpath(snap_path(args.feature, args.label), REPO_ROOT)}")
    return 0


def cmd_diff(args):
    spec = load_spec(args.feature)
    for label in (args.from_label, args.to_label):
        if not os.path.exists(snap_path(args.feature, label)):
            sys.exit(f"[ERR] missing the `{label}` snapshot: run capture --label {label} first")
    a = json.load(open(snap_path(args.feature, args.from_label), encoding="utf-8"))
    b = json.load(open(snap_path(args.feature, args.to_label), encoding="utf-8"))

    expected = list(spec.get("expected_changes") or []) + list(args.expect or [])
    unexpected, hits = diff_snapshots(a, b, expected)

    print(f"--- baseline diff --- {args.feature}: {args.from_label} → {args.to_label}")
    print(f"  expected-change allowlist {len(expected)} entr(ies); {len(hits)} hit(s); **unexpected differences {len(unexpected)}**")
    if hits:
        print("\n  expected changes (allowlist hits):")
        for path, x, y in hits[:20]:
            print(f"    {path}\n        {x!r} → {y!r}")
    if unexpected:
        print("\n  unexpected behavior changes (the requirement did not ask for them, but they happened):")
        for path, x, y in unexpected[:40]:
            print(f"    {path}\n        {x!r} → {y!r}")
        if len(unexpected) > 40:
            print(f"    … {len(unexpected)-40} more")
    else:
        print("\n  no unexpected difference")

    if args.out:
        out = os.path.join(REPO_ROOT, args.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        lines = [f"# Behavior diff report — {args.feature}", "",
                 f"> `{args.from_label}` -> `{args.to_label}` | unexpected differences **{len(unexpected)}** | expected {len(hits)}", ""]
        lines += ["## Unexpected behavior changes (not requested)", ""]
        if unexpected:
            lines += ["| Path | Before | After |", "|---|---|---|"]
            lines += [f"| `{p}` | `{x}` | `{y}` |" for p, x, y in unexpected]
        else:
            lines.append("none")
        lines += ["", "## Expected changes (allowlist)", ""]
        lines += (["| Path | Before | After |", "|---|---|---|"] +
                  [f"| `{p}` | `{x}` | `{y}` |" for p, x, y in hits]) if hits else ["none"]
        open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print(f"\n  report: {os.path.relpath(out, REPO_ROOT)}")

    return 1 if unexpected else 0


def main():
    ap = argparse.ArgumentParser(description="behavior snapshot plus diff gate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("capture", help="capture a behavior snapshot")
    c.add_argument("feature")
    c.add_argument("--label", required=True, help="snapshot label, e.g. before / after")
    c.add_argument("--var", action="append", help="override probe variables, k=v")
    c.add_argument("--include-mutating", action="store_true", help="also run probes that create data")
    c.set_defaults(func=cmd_capture)

    d = sub.add_parser("diff", help="compare two snapshots")
    d.add_argument("feature")
    d.add_argument("--from", dest="from_label", default="before")
    d.add_argument("--to", dest="to_label", default="after")
    d.add_argument("--expect", action="append", help="extra expected-change path prefixes")
    d.add_argument("--out", help="write a markdown diff report")
    d.set_defaults(func=cmd_diff)

    args = ap.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
