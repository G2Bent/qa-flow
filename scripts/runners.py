#!/usr/bin/env python3
"""Runner registry — the QA flow never assumes an automation framework.

Every gate that used to hardcode "Playwright" or "HTTPRunner" now reads the runners declared
in `qa.runners.yaml` (at the repository root). A project that runs Selenium for UI and a
home-grown requests wrapper for API declares those two; the state machine, the manifest
validation, G5/G6 and `qa-doctor` all follow that declaration instead of insisting on a
framework the project does not use.

When `qa.runners.yaml` is absent the DEFAULT_RUNNERS below apply, so an existing checkout
(and the bundled example) behaves exactly as before. Declaring a file replaces the defaults —
nothing is added implicitly.

Schema (each entry):
    name            the value written in a case's execution owner column and in
                    manifest functional_cases[].execution_type (matched case-insensitively,
                    substring allowed: "playwright" matches "Playwright (matrix)")
    layer           ui | api | other
    artifact_globs  repo-relative globs that identify this runner's automation files
                    (`**` crosses directories)
    run_cmd         how to run the full suite (shown by `qa.sh rerun-failed`)
    rerun_cmd       how to rerun only what failed last time
    checks          built-in gates that only make sense for this runner (optional):
                      playwright-network-assertions  P0 data-interaction UI specs must assert the network layer
                      playwright-spec-lints         TypeScript assertion-strength / fidelity / case-design lints
                      httprunner-coverage-depth     YAML teststep coverage + body.* assertion depth
                      httprunner-rt                 ${rt($response)} response-time assertion per step
                      python-case-reference         every case id appears in the runner's Python files
    doctor          environment profile for `qa.sh doctor` (optional):
                      playwright | httprunner | pytest | generic
    python_modules  Python packages this runner needs (optional; doctor checks importability)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MANUAL_WORDS = {
    "manual", "manually", "manual test", "手工", "手动", "人工", "人工执行", "未自动化",
    "n/a", "na", "none", "-", "--", "", "tbd",
}

DEFAULT_RUNNERS: list[dict[str, Any]] = [
    {
        "name": "playwright",
        "layer": "ui",
        "artifact_globs": ["tests/e2e/**/*.spec.ts", "tests/e2e/**/*.spec.js"],
        "run_cmd": "cd tests/e2e && npx playwright test",
        "rerun_cmd": "cd tests/e2e && npx playwright test --last-failed",
        "checks": ["playwright-network-assertions", "playwright-spec-lints"],
        "doctor": "playwright",
        "python_modules": [],
    },
    {
        "name": "httprunner",
        "layer": "api",
        "artifact_globs": ["tests/integration/**/*.yaml", "tests/integration/**/*.yml"],
        "run_cmd": "hrp pytest tests/integration",
        "rerun_cmd": "hrp pytest <failing-yaml-path> [...]",
        "checks": ["httprunner-coverage-depth", "httprunner-rt"],
        "doctor": "httprunner",
        "python_modules": [],
    },
    {
        "name": "pytest",
        "layer": "api",
        "artifact_globs": ["tests/integration/**/*.py"],
        "run_cmd": "python3 -m pytest tests/integration -q",
        "rerun_cmd": "python3 -m pytest --lf tests/integration -q",
        "checks": ["python-case-reference"],
        "doctor": "pytest",
        "python_modules": [],
    },
]

CONFIG_NAMES = ("qa.runners.yaml", "qa.runners.yml", "qa.runners.json")
LAYERS = {"ui", "api", "other"}
KNOWN_CHECKS = {
    "playwright-network-assertions", "playwright-spec-lints",
    "httprunner-coverage-depth", "httprunner-rt", "python-case-reference",
}
KNOWN_DOCTOR = {"playwright", "httprunner", "pytest", "generic"}


def config_path(root: Path) -> Path | None:
    """Where the runner declaration lives (QA_RUNNERS_FILE overrides the default names)."""
    override = os.environ.get("QA_RUNNERS_FILE", "").strip()
    if override:
        p = Path(override)
        return p if p.is_absolute() else (root / p)
    for name in CONFIG_NAMES:
        p = root / name
        if p.exists():
            return p
    return None


def _read_config(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    try:
        import yaml  # type: ignore
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise ValueError(
            f"{path.name} needs PyYAML to parse — install it (qa.sh doctor --install) or use qa.runners.json"
        ) from exc
    return yaml.safe_load(text)


def _normalize(raw: Any, source: str) -> list[dict[str, Any]]:
    if not isinstance(raw, dict) or not isinstance(raw.get("runners"), list):
        raise ValueError(f"{source}: expected a mapping with a 'runners' list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, item in enumerate(raw["runners"]):
        if not isinstance(item, dict):
            raise ValueError(f"{source}: runners[{i}] must be an object")
        name = str(item.get("name") or "").strip()
        if not name:
            raise ValueError(f"{source}: runners[{i}] is missing name")
        key = name.lower()
        if key in seen:
            raise ValueError(f"{source}: duplicate runner name '{name}'")
        seen.add(key)
        layer = str(item.get("layer") or "other").strip().lower()
        if layer not in LAYERS:
            raise ValueError(f"{source}: runner '{name}' layer must be ui / api / other (got '{layer}')")
        globs = item.get("artifact_globs") or []
        if isinstance(globs, str):
            globs = [globs]
        if not isinstance(globs, list) or not all(isinstance(g, str) and g.strip() for g in globs):
            raise ValueError(f"{source}: runner '{name}' artifact_globs must be a list of non-empty globs")
        checks = item.get("checks") or []
        if not isinstance(checks, list):
            raise ValueError(f"{source}: runner '{name}' checks must be a list")
        unknown = [c for c in checks if c not in KNOWN_CHECKS]
        if unknown:
            raise ValueError(
                f"{source}: runner '{name}' declares unknown check(s) {', '.join(map(str, unknown))} — "
                f"known: {', '.join(sorted(KNOWN_CHECKS))}"
            )
        doctor = str(item.get("doctor") or "generic").strip()
        if doctor not in KNOWN_DOCTOR:
            raise ValueError(f"{source}: runner '{name}' doctor must be one of {sorted(KNOWN_DOCTOR)}")
        modules = item.get("python_modules") or []
        if not isinstance(modules, list):
            raise ValueError(f"{source}: runner '{name}' python_modules must be a list")
        out.append({
            "name": name,
            "layer": layer,
            "artifact_globs": [g.strip().replace("\\", "/") for g in globs],
            "run_cmd": str(item.get("run_cmd") or "").strip(),
            "rerun_cmd": str(item.get("rerun_cmd") or "").strip(),
            "checks": [str(c) for c in checks],
            "doctor": doctor,
            "python_modules": [str(m).strip() for m in modules if str(m).strip()],
        })
    return out


def load_runners(root: Path) -> list[dict[str, Any]]:
    """The declared runners, or DEFAULT_RUNNERS when no config file exists."""
    path = config_path(root)
    if path is None:
        return [dict(r, artifact_globs=list(r["artifact_globs"]), checks=list(r["checks"]),
                     python_modules=list(r["python_modules"])) for r in DEFAULT_RUNNERS]
    if not path.exists():
        raise ValueError(f"QA_RUNNERS_FILE points at a missing file: {path}")
    return _normalize(_read_config(path), path.name)


# ---------------------------------------------------------------------------
# Queries used by the gates
# ---------------------------------------------------------------------------

def is_manual(value: Any) -> bool:
    return str(value or "").strip().lower() in MANUAL_WORDS


def find_by_name(runners: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    key = name.lower()
    for r in runners:
        if r["name"].lower() == key:
            return r
    return None


def match_execution_type(runners: list[dict[str, Any]], value: Any) -> list[str]:
    """Runner names a case's execution owner refers to (substring, case-insensitive, longest first)."""
    text = str(value or "").strip().lower()
    if not text or text in MANUAL_WORDS:
        return []
    hits = [r["name"] for r in runners if r["name"].lower() in text]
    hits.sort(key=len, reverse=True)
    return hits


def needs_automation(runners: list[dict[str, Any]], value: Any) -> bool:
    return bool(match_execution_type(runners, value))


def has_runner(runners: list[dict[str, Any]], name: str) -> bool:
    return find_by_name(runners, name) is not None


def has_check(runners: list[dict[str, Any]], check: str) -> bool:
    return any(check in r["checks"] for r in runners)


def names(runners: list[dict[str, Any]]) -> list[str]:
    return [r["name"] for r in runners]


def names_with_layer(runners: list[dict[str, Any]], layer: str) -> list[str]:
    return [r["name"] for r in runners if r["layer"] == layer]


def _glob_to_re(pattern: str) -> re.Pattern[str]:
    out = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif pattern[i] == "*":
            out += "[^/]*"
            i += 1
        elif pattern[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.compile("^" + out + "$")


_GLOB_CACHE: dict[str, re.Pattern[str]] = {}


def rel_posix(root: Path, path: Path) -> str | None:
    try:
        return path.resolve(strict=False).relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def runners_for_path(runners: list[dict[str, Any]], root: Path, path: Path) -> list[str]:
    """Runner names whose artifact_globs match this file."""
    rel = rel_posix(root, path)
    if rel is None:
        return []
    hits: list[str] = []
    for r in runners:
        for g in r["artifact_globs"]:
            rx = _GLOB_CACHE.get(g)
            if rx is None:
                rx = _glob_to_re(g)
                _GLOB_CACHE[g] = rx
            if rx.match(rel):
                hits.append(r["name"])
                break
    return hits


def layers_for_path(runners: list[dict[str, Any]], root: Path, path: Path) -> set[str]:
    return {r["layer"] for r in runners if r["name"] in runners_for_path(runners, root, path)}


# ---------------------------------------------------------------------------
# CLI: what qa.sh's bash parts need
# ---------------------------------------------------------------------------

def _print_run_cmds(root: Path, final: bool) -> int:
    runners = load_runners(root)
    print("## FINAL verification (run exactly once before `qa.sh complete execution`)" if final
          else "## INCREMENTAL rerun (use for every Round 1/2/3 diff verification)")
    print()
    for r in runners:
        cmd = r["run_cmd"] if final else r["rerun_cmd"]
        if not cmd:
            continue
        print(f"# {r['name']} ({r['layer']})")
        print(cmd)
        print()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect the runner declaration (qa.runners.yaml)")
    parser.add_argument("command", choices=["list", "run-cmds", "path"], nargs="?", default="list")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if args.command == "path":
        p = config_path(root)
        print(p if p else "(none — using built-in defaults)")
        return 0
    try:
        if args.command == "run-cmds":
            return _print_run_cmds(root, args.final)
        runners = load_runners(root)
    except ValueError as exc:
        print(f"[runners] {exc}", file=sys.stderr)
        return 2
    for r in runners:
        print(f"{r['name']}\t{r['layer']}\t{', '.join(r['artifact_globs'])}\tchecks={','.join(r['checks']) or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())