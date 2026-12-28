#!/usr/bin/env bash

set -euo pipefail

# QA_FLOW_HOME lets the engine live outside the project (expert package / global install):
# artifacts and the state file land under the project it points at. Default: the repo this script is in.
QA_ENGINE_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ -n "${QA_FLOW_HOME:-}" ]; then
  ROOT_DIR="$(cd "$QA_FLOW_HOME" && pwd)"
else
  ROOT_DIR="$QA_ENGINE_ROOT"
fi

# After qa-doctor installs dependencies, subprocesses (baseline / derive-obligations, ...) should use the same interpreter.
export QA_FLOW_ROOT="$ROOT_DIR"
# Where this engine's own files live (scripts/, .agents/, assets/): used to find the tools when
# QA_FLOW_HOME points at a different project.
export QA_ENGINE_ROOT="$QA_ENGINE_ROOT"

# Optional config file qa.env (bash syntax). Loaded when it exists; exported variables win over the file.
if [ -f "$ROOT_DIR/qa.env" ]; then
  _qa_env_pre="$(export -p)"
  set -a
  # shellcheck disable=SC1091
  . "$ROOT_DIR/qa.env"
  set +a
  eval "$_qa_env_pre"
  unset _qa_env_pre
fi

usage() {
  cat <<'EOF'
Usage:
  scripts/qa.sh init <feature> [--requirement-type product|technical]
  scripts/qa.sh enter <feature> <node> [--frontend] [--backend]
  scripts/qa.sh complete <feature> <node> --artifact <path> [--artifact <path> ...] [--manifest <path>] [--profile <quick|full|release>] [--decision <Pass|Revise|Blocked>] [--author <id>] [--reviewer <id>] [--frontend] [--backend]
  scripts/qa.sh status <feature>
  scripts/qa.sh route <feature>
  scripts/qa.sh profile <feature>
  scripts/qa.sh can-close <feature>
  scripts/qa.sh lint-manifest <path> [--allow-missing-files]
  scripts/qa.sh check-review <feature> <node> --artifact <path> --reviewer <id> [--decision]
  scripts/qa.sh lint-docs [path ...]
  scripts/qa.sh doctor [--for design|automation|execution] [--install]
  scripts/qa.sh rerun-failed <feature> [--final]
  scripts/qa.sh help [command]

Nodes:
  gap-analysis
  test-points
  case-design
  case-review-design
  development
  execution-design
  case-review-execution
  automation
  execution
  report
  done

Profiles:
  quick    explicit fast feedback only; cannot satisfy close gate
  full     default execution profile; required for completion
  release  full plus required manual release checks

Decisions:
  Pass
  Revise
  Blocked
EOF
}

command_help() {
  case "${1:-}" in
    complete)
      cat <<'EOF'
Usage:
  scripts/qa.sh complete <feature> <node> --artifact <path> [--artifact <path> ...] [--manifest <path>] [--profile <quick|full|release>] [--decision <Pass|Revise|Blocked>] [--frontend] [--backend]

Rules:
  - gap-analysis requires the requirement to be recorded (product/prds/{product|technical}/<feature>.md) +
    a gap analysis declaring requirement type / source / baseline (G1/G2: clause ids + non-placeholder sections)
  - test-points requires 00-test-points.yaml and must derive >0 obligations
  - case-design requires a functional case document (G1 + obligations fully covered or explicitly waived)
  - case-design / execution-design require --author (or QA_AUTHOR): review nodes
    compare the reviewer against it, so "who wrote it" must be on record
  - case-review-design requires a review document, --reviewer, and --decision
  - execution-design requires an execution design document and --manifest
  - case-review-execution requires a review document, --reviewer, and --decision
  - review documents must carry evidence pointers per checklist row and explain
    zero findings (see assets/case-review-template.md)
  - automation requires automation artifacts and --manifest
  - execution requires an execution report and --manifest; default profile is full
  - report requires a final QA report and --manifest

Notes:
  - quick must be explicitly selected
  - quick cannot satisfy can-close
  - all priorities of functional cases must have execution ownership
EOF
      ;;
    enter)
      cat <<'EOF'
Usage:
  scripts/qa.sh enter <feature> <node> [--frontend] [--backend]

Marks a QA node as in progress. New workflows can only start from:
  - gap-analysis
  - test-points
  - case-design
EOF
      ;;
    status)
      cat <<'EOF'
Usage:
  scripts/qa.sh status <feature>

Shows the current workflow node, scope, manifest binding, execution profile, and per-node status from the workflow state file.
EOF
      ;;
    route)
      cat <<'EOF'
Usage:
  scripts/qa.sh route <feature>

Shows the current node and the next valid action based on workflow state and review decisions.
EOF
      ;;
    profile)
      cat <<'EOF'
Usage:
  scripts/qa.sh profile <feature>

Shows default execution profile, last execution profile, and close-gate requirement for a feature.
EOF
      ;;
    can-close)
      cat <<'EOF'
Usage:
  scripts/qa.sh can-close <feature>

Checks whether the feature satisfies the QA close gate. Requires at least one full or release execution and a valid final QA report.
EOF
      ;;
    rerun-failed)
      cat <<'EOF'
Usage:
  scripts/qa.sh rerun-failed <feature> [--final]

Prints the canonical incremental rerun recipe for the fix-until-full-green loop
(Step 05). Does NOT execute anything — just echoes the commands the agent
should run, so the Round 1 / Round 2 / Round 3 diff loop does not trigger a
full-profile re-run each time.

The recipe is read from qa.runners.yaml — one block per declared runner:
  - incremental: that runner's rerun_cmd (default: Playwright --last-failed, HTTPRunner failing YAMLs, pytest --lf)
  - --final:     that runner's run_cmd (the one-shot full re-verification before `complete`)

Rules (enforced by Step 05 prompt, not by this script):
  - Round 1/2/3 MUST use the default (incremental) recipe
  - Exactly one --final run is required before `qa.sh complete execution`
  - The --final run's result is what satisfies the close gate, not round N
EOF
      ;;
    check-review)
      cat <<'EOF'
Usage:
  scripts/qa.sh check-review <feature> <node> --artifact <path> --reviewer <id> [--decision <Pass|Revise|Blocked>]

Validates the review documents only; it does not advance the state machine. Three things are checked:
  1. --reviewer is required and must differ from the reviewed node's author (case-design / execution-design)
  2. every row of the `## Checklist` table carries an evidence pointer (file:line / TC-xxx / cmd: <rerunnable command>)
  3. when `## Findings` declares zero findings, the checked scope must be stated (at least 3 evidence points)

The document writes `- Reviewer: <id>`, and it must equal --reviewer.
Template: assets/case-review-template.md
EOF
      ;;
    *)
      usage
      ;;
  esac
}

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

# Interpreter selection: QA_PYTHON > .venv > system python3.
# With this step, "created a venv but forgot to source it" is no longer a trap — qa.sh uses it itself.
pick_python() {
  if [ -n "${QA_PYTHON:-}" ] && [ -x "${QA_PYTHON}" ]; then
    echo "${QA_PYTHON}"
    return
  fi
  if [ -x "$ROOT_DIR/.venv/bin/python" ]; then
    echo "$ROOT_DIR/.venv/bin/python"
    return
  fi
  if [ -x "$QA_ENGINE_ROOT/.venv/bin/python" ]; then
    echo "$QA_ENGINE_ROOT/.venv/bin/python"
    return
  fi
  echo "python3"
}
PYTHON_BIN="$(pick_python)"

run_state_machine() {
  local cmd="$1"
  shift

  "$PYTHON_BIN" - "$cmd" "$ROOT_DIR" "$@" <<'PY'
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

CMD = sys.argv[1]
ROOT = Path(sys.argv[2])

# Where the engine's own files live: the project root when run from the repo, or the
# installed engine (QA_ENGINE_ROOT) when QA_FLOW_HOME points at a separate project.
def engine_root() -> Path:
    return Path(os.environ.get("QA_ENGINE_ROOT") or str(ROOT))


ENGINE_TEMPLATE_DIRS = {
    "assets": ("templates", "assets"),
    "flows": ("templates", "flows"),
    "docs": ("templates", "docs"),
}


def engine_file(*parts: str) -> Path:
    """Locate an engine-owned file, tolerating the expert-package layout (templates/assets, ...)."""
    rel = [str(part) for part in parts] if parts else []
    if rel:
        norm = "/".join(part.strip("/") for part in rel)
        for flat, nested in ENGINE_TEMPLATE_DIRS.items():
            if norm == flat or norm.startswith(flat + "/"):
                rest = parts[1:]
                candidate = engine_root().joinpath(*nested, *rest)
                if candidate.exists():
                    return candidate
                if norm == flat and candidate.is_dir():
                    return candidate  # directory used even when still empty
                break
    p = engine_root().joinpath(*parts)
    if not p.exists():
        p = ROOT.joinpath(*parts)
    return p


def engine_script(name: str) -> str:
    """Command-line path for a script that may live in the engine (expert package) rather than the project."""
    p = engine_file("scripts", name)
    if not p.exists():
        return f"scripts/{name}"  # let the caller report the missing script itself
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


# Nodes the environment can block: checked once before entering, so a gap is reported up front instead of failing halfway.
PREFLIGHT_TARGETS = {"automation": "automation", "execution": "execution"}


def env_preflight(node: str) -> None:
    target = PREFLIGHT_TARGETS.get(node)
    if not target:
        return
    script = engine_file("scripts", "qa-doctor.py")
    if not script.exists():
        return
    try:
        proc = subprocess.run(
            [sys.executable, str(script), "--for", target, "--json"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        report = json.loads(proc.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return
    blocking = [it for it in report.get("items", []) if it["id"] in report.get("blocking", [])]
    if not blocking:
        return
    names = "、".join(it["name"] for it in blocking)
    fixes = [f"{it['name']}：{it['fix']}" for it in blocking]
    if os.environ.get("QA_STRICT_ENV") == "1":
        fail(
            f"Node: {node}\nenvironment is not ready (QA_STRICT_ENV=1)",
            [f"{len(blocking)} item(s) missing: {names}"] + fixes,
            [f"scripts/qa.sh doctor --for {target} --install", "or export QA_STRICT_ENV=0 to run elsewhere and backfill artifacts"],
        )
    print(f"  ! environment check: {node} still misses {len(blocking)} item(s) — {names}")
    for line in fixes:
        print(f"     - {line}")
    print(f"      fix: scripts/qa.sh doctor --for {target} --install")
    print("      if this phase runs on another machine or in CI and the artifacts are backfilled, ignore this note.")
# Several call sites (case-design lint, fidelity lint) reference REPO_ROOT;
# keep it as an alias of ROOT so both names resolve to the repo root.
REPO_ROOT = ROOT
ARGS = sys.argv[3:]

# Runner declaration (qa.runners.yaml): every gate below reads this instead of naming a framework.
sys.path.insert(0, str(engine_file("scripts")))
try:
    import runners as runner_registry  # noqa: E402
    RUNNERS = runner_registry.load_runners(ROOT)
except ValueError as _exc:  # a broken declaration must fail loudly, never fall back silently
    print(f"FAIL: runner declaration: {_exc}", file=sys.stderr)
    sys.exit(2)
RUNNER_NAMES = runner_registry.names(RUNNERS)

STATE_NODES = [
    "gap-analysis",
    "test-points",
    "case-design",
    "case-review-design",
    "development",
    "execution-design",
    "case-review-execution",
    "automation",
    "execution",
    "report",
    "done",
]
COMPLETABLE_NODES = {
    "gap-analysis",
    "test-points",
    "case-design",
    "case-review-design",
    "execution-design",
    "case-review-execution",
    "automation",
    "execution",
    "report",
}
INITIAL_NODES = {"gap-analysis", "test-points", "case-design"}
# These two nodes get reviewed afterwards; their author must be traceable, otherwise "a different person" cannot be judged.
AUTHOR_REQUIRED_NODES = {"case-design", "execution-design"}
CURRENT_AUTHOR = ""
CURRENT_REVIEWER: str | None = None
REVIEW_NODES = {"case-review-design", "case-review-execution"}
REVIEW_UPSTREAM = {
    "case-review-design": "case-design",
    "case-review-execution": "execution-design",
}
NEXT_NODE = {
    "gap-analysis": "test-points",
    "test-points": "case-design",
    "case-design": "case-review-design",
    "case-review-design": "development",
    "development": "execution-design",
    "execution-design": "case-review-execution",
    "case-review-execution": "automation",
    "automation": "execution",
    "execution": "report",
    "report": "done",
    "done": "done",
}
SUB_SKILL = {
    "gap-analysis": "qa-gap-analysis",
    "test-points": "qa-test-points",
    "case-design": "qa-case-design",
    "case-review-design": "qa-case-review",
    "development": "development",
    "execution-design": "qa-execution-design",
    "case-review-execution": "qa-case-review",
    "automation": "qa-automation",
    "execution": "qa-execution",
    "report": "qa-report",
    "done": "done",
}
PHASE_NAME = {
    "gap-analysis": "gap analysis before test design",
    "test-points": "test point derivation (derives the case points that must be covered)",
    "case-design": "QA design before development",
    "case-review-design": "pre-development review",
    "development": "development",
    "execution-design": "execution design after development",
    "case-review-execution": "post-development execution-design review",
    "automation": "QA automation build-out",
    "execution": "QA automated execution",
    "report": "QA report close-out",
    "done": "done",
}
ALLOWED_PROFILES = {"quick", "full", "release"}
ALLOWED_DECISIONS = {"Pass", "Revise", "Blocked"}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def workflow_dir() -> Path:
    return ROOT / "tests" / "qa" / "workflows"


def workflow_path(feature: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "__", feature)
    return workflow_dir() / f"{safe}.json"


def rel_display(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return normalize_text(value).lower() in {"1", "true", "yes", "y"}


def normalize_status(value: Any) -> str:
    value = normalize_text(value).lower()
    if value in {"covered", "manual", "blocked"}:
        return value
    return value


def blank_node_record() -> dict[str, Any]:
    return {
        "status": "not_started",
        "artifacts": [],
        "decision": None,
        "profile": None,
        "author": None,
        "reviewer": None,
        "started_at": None,
        "completed_at": None,
    }


def make_state(feature: str) -> dict[str, Any]:
    return {
        "version": 2,
        "feature": feature,
        "scope": {"frontend": False, "backend": False},
        "default_profile": "full",
        "close_gate_requires": "full",
        "manifest_path": None,
        "current_node": "",
        "last_execution_profile": None,
        "passed_nodes": [],
        "nodes": {node: blank_node_record() for node in STATE_NODES},
    }


def load_state(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    return upgrade_state(raw)


def upgrade_state(state: dict[str, Any]) -> dict[str, Any]:
    upgraded = make_state(state.get("feature", ""))
    upgraded["feature"] = state.get("feature", upgraded["feature"])
    upgraded["scope"] = {
        "frontend": normalize_bool(state.get("scope", {}).get("frontend", False)),
        "backend": normalize_bool(state.get("scope", {}).get("backend", False)),
    }
    upgraded["default_profile"] = normalize_text(state.get("default_profile")) or "full"
    upgraded["close_gate_requires"] = normalize_text(state.get("close_gate_requires")) or "full"
    upgraded["manifest_path"] = state.get("manifest_path")
    upgraded["current_node"] = normalize_text(state.get("current_node"))
    upgraded["last_execution_profile"] = normalize_text(state.get("last_execution_profile")) or None

    raw_nodes = state.get("nodes")
    if isinstance(raw_nodes, dict):
        for node in STATE_NODES:
            record = raw_nodes.get(node, {})
            upgraded["nodes"][node].update(
                {
                    "status": normalize_text(record.get("status")) or "not_started",
                    "artifacts": list(record.get("artifacts", [])),
                    "decision": record.get("decision"),
                    "profile": record.get("profile"),
                    "author": record.get("author"),
                    "reviewer": record.get("reviewer"),
                    "started_at": record.get("started_at"),
                    "completed_at": record.get("completed_at"),
                }
            )
    else:
        for node in state.get("passed_nodes", []):
            if node in upgraded["nodes"]:
                upgraded["nodes"][node]["status"] = "done"
        for node, artifacts in state.get("artifacts", {}).items():
            if node in upgraded["nodes"]:
                upgraded["nodes"][node]["artifacts"] = list(artifacts)
        for node, decision in state.get("reviews", {}).items():
            if node in upgraded["nodes"]:
                upgraded["nodes"][node]["decision"] = decision
                if decision == "Blocked":
                    upgraded["nodes"][node]["status"] = "blocked"
        current = upgraded["current_node"]
        if current in upgraded["nodes"] and upgraded["nodes"][current]["status"] == "not_started":
            upgraded["nodes"][current]["status"] = "in_progress"

    rebuild_passed_nodes(upgraded)
    if not upgraded["current_node"]:
        for node in STATE_NODES:
            if upgraded["nodes"][node]["status"] == "in_progress":
                upgraded["current_node"] = node
                break
    return upgraded


def save_state(path: Path, state: dict[str, Any]) -> None:
    rebuild_passed_nodes(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def rebuild_passed_nodes(state: dict[str, Any]) -> None:
    state["passed_nodes"] = [
        node for node in STATE_NODES if state["nodes"][node]["status"] == "done" and node != "done"
    ]


def apply_scope(state: dict[str, Any], frontend: bool, backend: bool) -> None:
    if frontend:
        state["scope"]["frontend"] = True
    if backend:
        state["scope"]["backend"] = True


def ensure_node_in_progress(state: dict[str, Any], node: str) -> None:
    record = state["nodes"][node]
    record["status"] = "in_progress"
    record["started_at"] = record["started_at"] or now_iso()
    # The reviewer of a review node is the person who reviews; the previous step's author
    # must not stamp it, which would create a fake independence in status (author == reviewer).
    if node not in REVIEW_NODES and CURRENT_AUTHOR and not record.get("author"):
        record["author"] = CURRENT_AUTHOR
    state["current_node"] = node


def complete_node_record(
    state: dict[str, Any],
    node: str,
    *,
    artifacts: list[str] | None = None,
    decision: str | None = None,
    profile: str | None = None,
    status: str = "done",
) -> None:
    record = state["nodes"][node]
    record["status"] = status
    record["artifacts"] = artifacts or []
    record["decision"] = decision
    record["profile"] = profile
    if node in REVIEW_NODES:
        if CURRENT_REVIEWER:
            record["reviewer"] = CURRENT_REVIEWER
            if not record.get("author"):
                record["author"] = CURRENT_AUTHOR or CURRENT_REVIEWER
    elif CURRENT_AUTHOR and not record.get("author"):
        record["author"] = CURRENT_AUTHOR
    record["completed_at"] = now_iso()
    record["started_at"] = record["started_at"] or record["completed_at"]


def fail(message: str, details: list[str] | None = None, next_actions: list[str] | None = None, *, exit_code: int = 1) -> None:
    print("FAIL: validation failed")
    print(message)
    if details:
        print("Reason:")
        for item in details:
            print(f"  - {item}")
    if next_actions:
        print("Next action:")
        for item in next_actions:
            print(f"  - {item}")
    sys.exit(exit_code)


def succeed(title: str, lines: list[str]) -> None:
    print(title)
    for line in lines:
        print(line)
    sys.exit(0)


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def section_body(text: str, title: str) -> str | None:
    pattern = rf"(?ms)^## {re.escape(title)}\s*$\n(.*?)(?=^## |\Z)"
    match = re.search(pattern, text)
    if not match:
        return None
    return match.group(1)


def has_section(path: Path, title: str) -> bool:
    text = read_text(path)
    if text is None:
        return False
    return any(section_body(text, candidate) is not None for candidate in section_titles(title))


def has_any_section(path: Path, titles: list[str]) -> bool:
    return any(has_section(path, title) for title in titles)


def contains_any(path: Path, patterns: list[str]) -> bool:
    text = read_text(path)
    if text is None:
        return False
    low = text.lower()
    return any(pattern.lower() in low for pattern in patterns)


def absolute_paths(values: list[str]) -> list[Path]:
    resolved = []
    for value in values:
        path = Path(value)
        if not path.is_absolute():
            path = ROOT / value
        resolved.append(path.resolve(strict=False))
    return resolved


def record_artifacts_display(paths: list[Path]) -> list[str]:
    return [rel_display(path) for path in paths]


def state_artifact_paths(state: dict[str, Any], node: str) -> list[Path]:
    return [ROOT / value for value in state["nodes"].get(node, {}).get("artifacts", [])]


def artifact_runner_names(path: Path) -> list[str]:
    """Declared runner(s) whose artifact_globs match this file."""
    return runner_registry.runners_for_path(RUNNERS, ROOT, path)


def is_ui_artifact(path: Path) -> bool:
    return "ui" in runner_registry.layers_for_path(RUNNERS, ROOT, path)


def is_api_artifact(path: Path) -> bool:
    return "api" in runner_registry.layers_for_path(RUNNERS, ROOT, path)


def _is_runner_file(path: Path, name: str) -> bool:
    return any(n.lower() == name.lower() for n in artifact_runner_names(path))


_FM_BASELINE_CACHE: dict[str, set[str]] = {}


def _field_matrix_baseline(manifest_path: Path | None) -> set[str]:
    """Load the legacy F-MATRIX baseline for this domain (derived from the manifest directory)."""
    dom = ""
    if manifest_path is not None:
        parts = Path(manifest_path).resolve(strict=False).parts
        for marker in ("functional", "api"):
            if marker in parts:
                i = parts.index(marker)
                if i + 1 < len(parts):
                    dom = parts[i + 1]
                break
    if dom in _FM_BASELINE_CACHE:
        return _FM_BASELINE_CACHE[dom]
    f = engine_file(".agents", "skills", "qa-skill", "references", "core", "field-matrix-baseline.json")
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        out = set((data.get("baseline") or {}).get(dom) or [])
    except Exception:
        out = set()
    _FM_BASELINE_CACHE[dom] = out
    return out


def load_structured_data(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        data = json.loads(text)
    else:
        try:
            import yaml  # type: ignore
        except ImportError:
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "manifest parsing for .yaml/.yml requires PyYAML; alternatively provide a .json manifest"
                ) from exc
        else:
            data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("structured file must contain a top-level object")
    return data


def resolve_manifest(state: dict[str, Any], manifest_arg: str | None, *, required: bool) -> tuple[Path | None, dict[str, Any] | None]:
    manifest_value = manifest_arg or state.get("manifest_path")
    if not manifest_value:
        if required:
            raise ValueError("manifest is required")
        return None, None
    manifest_path = Path(manifest_value)
    if not manifest_path.is_absolute():
        manifest_path = ROOT / manifest_value
    manifest_path = manifest_path.resolve(strict=False)
    if not manifest_path.exists():
        raise ValueError(f"manifest file does not exist: {rel_display(manifest_path)}")
    try:
        data = load_structured_data(manifest_path)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(str(exc)) from exc
    return manifest_path, data


def validate_manifest(
    manifest_path: Path,
    manifest: dict[str, Any],
    *,
    require_automation_files: bool,
    additional_artifacts: list[Path] | None = None,
) -> list[str]:
    errors: list[str] = []
    default_profile = normalize_text(manifest.get("default_profile")) or "full"
    if default_profile != "full":
        errors.append("manifest default_profile must be full")

    profiles = manifest.get("profiles")
    if not isinstance(profiles, dict) or "full" not in profiles:
        errors.append("manifest must define profiles.full")

    functional_cases = manifest.get("functional_cases")
    if not isinstance(functional_cases, list) or not functional_cases:
        errors.append("manifest must define functional_cases")
        functional_cases = []
    for case in functional_cases:
        if not isinstance(case, dict):
            errors.append("functional_cases entries must be objects")
            continue
        case_id = normalize_text(case.get("case_id")) or "<unknown>"
        if not normalize_text(case.get("title")):
            errors.append(f"functional case {case_id} is missing title")
        if not normalize_text(case.get("priority")):
            errors.append(f"functional case {case_id} is missing priority")
        execution_type = normalize_text(case.get("execution_type"))
        if not execution_type or execution_type.upper() == "TBD":
            errors.append(f"functional case {case_id} is missing execution_type")
        elif not runner_registry.is_manual(execution_type) and not runner_registry.match_execution_type(RUNNERS, execution_type):
            errors.append(
                f"functional case {case_id} execution_type '{execution_type}' does not match any declared runner "
                f"(declared: {', '.join(RUNNER_NAMES)}) — declare your framework in qa.runners.yaml, or mark the case Manual"
            )

    api_cases = manifest.get("api_cases")
    if not isinstance(api_cases, list):
        errors.append("manifest must define api_cases")
        api_cases = []

    field_matrix = manifest.get("field_matrix")
    if not isinstance(field_matrix, list) or not field_matrix:
        errors.append("manifest must define field_matrix")
        field_matrix = []

    covered_by_case: dict[str, int] = {}
    found_runners: set[str] = set()
    for row in field_matrix:
        if not isinstance(row, dict):
            errors.append("field_matrix entries must be objects")
            continue
        field_path = normalize_text(row.get("field_path")) or "<unknown field>"
        if not normalize_text(row.get("endpoint")):
            errors.append(f"field_matrix row {field_path} is missing endpoint")
        if not normalize_text(row.get("data_type")):
            errors.append(f"field_matrix row {field_path} is missing data_type")
        if not normalize_text(row.get("priority")):
            errors.append(f"field_matrix row {field_path} is missing priority")
        status = normalize_status(row.get("status"))
        if status not in {"covered", "manual", "blocked"}:
            errors.append(f"field_matrix row {field_path} has invalid status")
            continue
        if status == "covered":
            api_case_id = normalize_text(row.get("covered_by_api_case"))
            if not api_case_id:
                errors.append(f"field_matrix row {field_path} is missing covered_by_api_case")
            else:
                covered_by_case[api_case_id] = covered_by_case.get(api_case_id, 0) + 1
            file_value = normalize_text(row.get("file"))
            locator = normalize_text(row.get("locator"))
            if not file_value:
                errors.append(f"field_matrix row {field_path} is missing file")
            if not locator:
                errors.append(f"field_matrix row {field_path} is missing locator")
            if file_value:
                mapped_path = Path(file_value)
                if not mapped_path.is_absolute():
                    mapped_path = ROOT / file_value
                mapped_path = mapped_path.resolve(strict=False)
                if require_automation_files and not mapped_path.exists():
                    errors.append(f"field_matrix row {field_path} points to missing file {rel_display(mapped_path)}")
                # [F-MATRIX] the script must actually assert the declared field_path.
                #
                # field_matrix was meant to be the machine-readable contract
                # (case -> field -> file -> locator), but the gate only checked that the
                # file exists and the locator is non-empty; field_path appeared in error
                # text and was never compared against the script.
                # Measured: TC-D-001 asserted "the value appears somewhere on the note"
                # rather than "at note.tagCount" — a value in the wrong field still passed.
                # Not empty, not homogeneous, the case id present, so all three gates passed,
                # yet it verified less than the case demanded: forceful but aimed elsewhere.

                if require_automation_files and mapped_path.exists():
                    try:
                        body = mapped_path.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        body = ""
                    if body and field_path not in body:
                        # Segmented matches are allowed (`note` + `tagCount` separately),
                        # since scripts often join a parent path and a key.
                        segs = [s for s in re.split(r"[.\[\]]+", field_path) if len(s) > 2]
                        if not segs or not all(s in body for s in segs):
                            # Legacy baseline: 116 rows failed when this check was switched on
                            # (some real defects, some field_path used as prose). Blocking all
                            # would freeze every domain; only new rows block, and each fix removes one entry.
                            if field_path in _field_matrix_baseline(manifest_path):
                                continue
                            errors.append(
                                f"[F-MATRIX] field_matrix row {field_path} is declared covered by "
                                f"{rel_display(mapped_path)}, but that file contains no such field path — "
                                f"the assertion may verify something else (e.g. \"the value appears anywhere\" "
                                f"rather than \"in this field\"). Point the assertion at {field_path}, or mark the row manual/blocked and explain")
                found_runners.update(artifact_runner_names(mapped_path))
        if status == "blocked" and not normalize_text(row.get("blocked_reason")):
            errors.append(f"field_matrix row {field_path} is blocked without blocked_reason")

    for api_case in api_cases:
        if not isinstance(api_case, dict):
            errors.append("api_cases entries must be objects")
            continue
        api_case_id = normalize_text(api_case.get("api_case_id")) or "<unknown api_case>"
        if normalize_bool(api_case.get("must_automate")) and covered_by_case.get(api_case_id, 0) == 0:
            errors.append(f"must_automate api case {api_case_id} has no covered field mapping")

    automation_files = manifest.get("automation_files")
    if isinstance(automation_files, list):
        for item in automation_files:
            if not isinstance(item, dict):
                errors.append("automation_files entries must be objects")
                continue
            file_value = normalize_text(item.get("file") or item.get("file_path"))
            if not file_value:
                errors.append("automation_files entry is missing file")
                continue
            mapped_path = Path(file_value)
            if not mapped_path.is_absolute():
                mapped_path = ROOT / file_value
            mapped_path = mapped_path.resolve(strict=False)
            if require_automation_files and not mapped_path.exists():
                errors.append(f"automation_files points to missing file {rel_display(mapped_path)}")
            found_runners.update(artifact_runner_names(mapped_path))

    for artifact in additional_artifacts or []:
        found_runners.update(artifact_runner_names(artifact))

    scope = manifest.get("scope")
    frontend_required = False
    backend_required = False
    if isinstance(scope, dict):
        frontend_required = normalize_bool(scope.get("frontend"))
        backend_required = normalize_bool(scope.get("backend"))
    ui_declared = set(runner_registry.names_with_layer(RUNNERS, "ui"))
    api_declared = set(runner_registry.names_with_layer(RUNNERS, "api"))
    if frontend_required and require_automation_files and not (found_runners & ui_declared):
        errors.append(
            "manifest requires an automation file for the UI scope — no file matched a declared UI runner "
            f"({', '.join(sorted(ui_declared)) or 'none declared'}; check artifact_globs in qa.runners.yaml)"
        )
    if backend_required and require_automation_files and not (found_runners & api_declared):
        errors.append(
            "manifest requires an automation file for the API scope — no file matched a declared API runner "
            f"({', '.join(sorted(api_declared)) or 'none declared'}; check artifact_globs in qa.runners.yaml)"
        )

    if require_automation_files:
        # Runner-specific gates fire only when the runner that owns them is declared.
        if runner_registry.has_check(RUNNERS, "httprunner-coverage-depth"):
            errors.extend(
                _validate_httprunner_coverage_and_depth(
                    manifest_path, manifest, functional_cases, additional_artifacts,
                )
            )
        if runner_registry.has_check(RUNNERS, "python-case-reference"):
            errors.extend(
                _validate_python_case_reference(manifest, functional_cases, additional_artifacts)
            )
        if runner_registry.has_check(RUNNERS, "playwright-network-assertions"):
            errors.extend(
                _validate_playwright_network_assertions(
                    manifest_path, manifest, functional_cases, additional_artifacts,
                )
            )

    return errors


def _validate_httprunner_coverage_and_depth(
    manifest_path: Path,
    manifest: dict[str, Any],
    functional_cases: list[dict[str, Any]],
    additional_artifacts: list[Path] | None,
) -> list[str]:
    """Check that HTTPRunner YAMLs have matching teststeps for each case and sufficient assertion depth."""
    errors: list[str] = []

    # Collect HTTPRunner-attributed case IDs from manifest
    httprunner_case_ids: set[str] = set()
    for case in functional_cases:
        execution_type = normalize_text(case.get("execution_type", ""))
        case_id = normalize_text(case.get("case_id", ""))
        if not case_id:
            continue
        hits = [n.lower() for n in runner_registry.match_execution_type(RUNNERS, execution_type)]
        if "httprunner" in hits:
            httprunner_case_ids.add(case_id)

    if not httprunner_case_ids:
        return errors

    # Discover all HTTPRunner YAML files referenced by manifest or provided as artifacts
    yaml_paths: set[Path] = set()
    field_matrix = manifest.get("field_matrix")
    if isinstance(field_matrix, list):
        for row in field_matrix:
            if not isinstance(row, dict):
                continue
            file_value = normalize_text(row.get("file"))
            if file_value:
                p = Path(file_value) if Path(file_value).is_absolute() else ROOT / file_value
                p = p.resolve(strict=False)
                if _is_runner_file(p, "httprunner") and p.exists():
                    yaml_paths.add(p)
    automation_files = manifest.get("automation_files")
    if isinstance(automation_files, list):
        for item in automation_files:
            if not isinstance(item, dict):
                continue
            file_value = normalize_text(item.get("file") or item.get("file_path"))
            if file_value:
                p = Path(file_value) if Path(file_value).is_absolute() else ROOT / file_value
                p = p.resolve(strict=False)
                if _is_runner_file(p, "httprunner") and p.exists():
                    yaml_paths.add(p)
    for artifact in additional_artifacts or []:
        a = artifact.resolve(strict=False)
        if _is_runner_file(a, "httprunner") and a.exists():
            yaml_paths.add(a)

    if not yaml_paths:
        if httprunner_case_ids:
            errors.append(
                f"{len(httprunner_case_ids)} functional cases are attributed to "
                "HTTPRunner but no artifact matched its artifact_globs in qa.runners.yaml"
            )
        return errors

    # Parse YAML files to extract teststep names and validate blocks
    all_step_names: list[str] = []
    steps_missing_body_assert: list[str] = []

    for yaml_path in sorted(yaml_paths):
        try:
            content = yaml_path.read_text(encoding="utf-8")
        except Exception:
            continue

        # Lightweight YAML parsing for teststeps — look for `- name:` patterns
        # and `validate:` blocks with `check:` lines
        current_step_name: str | None = None
        current_step_has_body_assert = False
        in_validate = False

        for line in content.splitlines():
            stripped = line.strip()

            # Detect step name
            if stripped.startswith("- name:"):
                # Flush previous step
                if current_step_name is not None:
                    all_step_names.append(current_step_name)
                    if not current_step_has_body_assert:
                        steps_missing_body_assert.append(current_step_name)
                current_step_name = stripped.split(":", 1)[1].strip().strip("\"'")
                current_step_has_body_assert = False
                in_validate = False
                continue

            if stripped == "validate:" or stripped.startswith("validate:"):
                in_validate = True
                continue

            # Check for body.* assertions in validate block
            if in_validate and "check:" in stripped:
                check_value = stripped.split("check:", 1)[1].strip().strip("\"'")
                if check_value.startswith("body."):
                    current_step_has_body_assert = True

            # Exit validate block on next top-level key
            if in_validate and not stripped.startswith("-") and not stripped.startswith("check:") \
               and not stripped.startswith("assert:") and not stripped.startswith("expect:") \
               and ":" in stripped and not stripped.startswith("#"):
                in_validate = False

        # Flush last step
        if current_step_name is not None:
            all_step_names.append(current_step_name)
            if not current_step_has_body_assert:
                steps_missing_body_assert.append(current_step_name)

    # Check 1: teststep coverage — each HTTPRunner case must have a matching step
    matched_case_ids: set[str] = set()
    for case_id in httprunner_case_ids:
        for step_name in all_step_names:
            if case_id in step_name:
                matched_case_ids.add(case_id)
                break

    # Measured gate inconsistency: G5 honoured the manifest's automation_waivers (an explicit
    # waiver with reason + approved_by) while HR-COVERAGE did not — two standards for one thing,
    # so the only documented escape hatch failed one of them and people lied about execution_type.
    waived_ids: set[str] = set()
    for w in (manifest.get("automation_waivers") or []):
        if not isinstance(w, dict):
            continue
        cid = normalize_text(w.get("case_id") or w.get("case") or w.get("id"))
        if cid and normalize_text(w.get("reason")) and normalize_text(w.get("approved_by")):
            waived_ids.add(cid)

    unmatched = httprunner_case_ids - matched_case_ids - waived_ids
    if unmatched:
        sample = sorted(unmatched)[:5]
        errors.append(
            f"[HR-COVERAGE] {len(unmatched)} HTTPRunner-attributed cases have no matching teststep in YAML files. "
            "Teststep name must contain the case_id as a substring to count as covered. "
            f"(first {len(sample)}: {', '.join(sample)})"
        )

    # Check 2: assertion depth — no step should only assert status_code
    if steps_missing_body_assert:
        sample = steps_missing_body_assert[:5]
        errors.append(
            f"[HR-DEPTH] {len(steps_missing_body_assert)} HTTPRunner teststeps only assert status_code without body.* field assertions. "
            "See qa-automation SKILL.md §HTTPRunner assertion-depth requirements. "
            f"(first {len(sample)}: {', '.join(sample)})"
        )

    return errors


def _validate_python_case_reference(
    manifest: dict[str, Any],
    functional_cases: list[dict[str, Any]],
    additional_artifacts: list[Path] | None,
) -> list[str]:
    """Cases owned by a python-file runner must have their case id in one of that runner's files.

    Case ids contain hyphens that Python function names cannot hold, so requiring a test name to
    contain the case_id is impossible — the id appearing in one of the runner's files is enough.
    """
    errors: list[str] = []
    waived_ids: set[str] = set()
    for w in (manifest.get("automation_waivers") or []):
        if not isinstance(w, dict):
            continue
        cid = normalize_text(w.get("case_id") or w.get("case") or w.get("id"))
        if cid and normalize_text(w.get("reason")) and normalize_text(w.get("approved_by")):
            waived_ids.add(cid)

    for r in [r for r in RUNNERS if "python-case-reference" in r["checks"]]:
        rname = r["name"].lower()
        owned: set[str] = set()
        for case in functional_cases:
            execution_type = normalize_text(case.get("execution_type", ""))
            case_id = normalize_text(case.get("case_id", ""))
            if not case_id:
                continue
            hits = [n.lower() for n in runner_registry.match_execution_type(RUNNERS, execution_type)]
            if rname in hits:
                owned.add(case_id)
        if not owned:
            continue

        files: list[Path] = []
        for p in (additional_artifacts or []):
            if p.exists() and _is_runner_file(p, r["name"]):
                files.append(p)
        for section, key in (("field_matrix", "file"), ("automation_files", "file")):
            rows = manifest.get(section)
            for row in (rows if isinstance(rows, list) else []):
                if not isinstance(row, dict):
                    continue
                f = normalize_text(row.get(key) or row.get("file_path"))
                if not f:
                    continue
                cand = (Path(f) if Path(f).is_absolute() else ROOT / f).resolve(strict=False)
                if cand.exists() and _is_runner_file(cand, r["name"]):
                    files.append(cand)
        blob = ""
        for p_ in dict.fromkeys(files):
            try:
                blob += p_.read_text(encoding="utf-8")
            except OSError:
                continue
        unmatched = sorted(c for c in owned if c not in blob and c not in waived_ids)
        if unmatched:
            errors.append(
                f"[{r['name'].upper()}-COVERAGE] {len(unmatched)} {r['name']}-attributed cases are not "
                f"referenced in any {r['name']} automation file (first 5: {', '.join(unmatched[:5])})"
            )
    return errors


def _validate_playwright_network_assertions(
    manifest_path: Path,
    manifest: dict[str, Any],
    functional_cases: list[dict[str, Any]],
    additional_artifacts: list[Path] | None,
) -> list[str]:
    """Check that P0 data-interaction Playwright specs contain effective network assertions.

    Enforces automation-common-standards.md §3.2.3:
      R1 — no empty catch swallowing waitForResponse/waitForRequest
      R2 — must assert request params (postDataJSON) or response body (response.json) with expect
      R3 — weak assertions alone do not count as data correctness proof (case-review only)
      R4 — core assertions must not be short-circuited by `if (count [<>=] N)` /
           `.isVisible(...).catch(() => false)` without a test.fail/throw/else fallback
    """
    errors: list[str] = []

    # Keywords that identify data-interaction cases
    DATA_INTERACTION_KEYWORDS = {
        "filter", "search", "view", "sort", "delete", "export",
        "create", "update", "sync",
        "筛选", "搜索", "切换", "排序", "删除", "导出", "创建", "更新", "同步",
    }

    def is_data_interaction(case: dict[str, Any]) -> bool:
        title = (case.get("title") or "").lower()
        case_id = (case.get("case_id") or "").lower()
        combined = f"{title} {case_id}"
        return any(kw in combined for kw in DATA_INTERACTION_KEYWORDS)

    # Collect P0 data-interaction cases that have Playwright attribution
    p0_data_interaction_specs: dict[str, list[str]] = {}  # spec_file -> [case_ids]
    for case in functional_cases:
        execution_type = normalize_text(case.get("execution_type", ""))
        if "playwright" not in [n.lower() for n in runner_registry.match_execution_type(RUNNERS, execution_type)]:
            continue
        priority = normalize_text(case.get("priority", "")).upper()
        if priority != "P0":
            continue
        if not is_data_interaction(case):
            continue
        spec_file = normalize_text(case.get("spec_file", ""))
        case_id = normalize_text(case.get("case_id", ""))
        if spec_file and case_id:
            p0_data_interaction_specs.setdefault(spec_file, []).append(case_id)

    if not p0_data_interaction_specs:
        return errors

    # Discover Playwright spec files
    spec_paths: dict[str, Path] = {}
    for artifact in additional_artifacts or []:
        a = artifact.resolve(strict=False)
        if _is_runner_file(a, "playwright") and a.exists():
            spec_paths[a.name] = a
    # Also check standard locations
    for spec_name in p0_data_interaction_specs:
        if spec_name not in spec_paths:
            for search_dir in [ROOT / "tests" / "e2e" / "specs" / "live", ROOT / "tests" / "e2e" / "specs" / "boundary"]:
                candidate = search_dir / spec_name
                if candidate.exists():
                    spec_paths[spec_name] = candidate

    # ---- Check 1: file must contain network assertion keywords ----
    NETWORK_ASSERTION_PATTERNS = ["waitForRequest", "waitForResponse", "expectGraphQLRequest"]
    specs_missing_network: list[str] = []

    # ---- Check 2 (R1): detect empty catch blocks within 30 lines of waitForResponse ----
    # Pattern: } catch { ... } or } catch (e) { ... } where body is empty or comment-only
    EMPTY_CATCH_RE = re.compile(
        r"}\s*catch\s*(?:\([^)]*\))?\s*\{"  # opening of catch block
        r"((?:\s*//[^\n]*\n)*\s*)"           # body: only whitespace and // comments
        r"}",                                 # closing brace
        re.MULTILINE,
    )
    specs_with_empty_catch: list[str] = []

    # ---- Check 3 (R2): must have .json() on a response variable or postDataJSON() paired with expect ----
    # Match any variable ending in "response" or "Response" followed by .json(),
    # or postDataJSON() anywhere in the file.
    BODY_ACCESS_RE = re.compile(r"\w*[Rr]esponse\s*\.\s*json\s*\(\s*\)|postDataJSON\s*\(\s*\)")
    specs_missing_body_assert: list[str] = []

    # ---- Check 4 (R4): core assertions must not be short-circuited ----
    # Pattern 1: `if (...count >= N) { ...expect... }` where expect only appears inside
    #            a count-guarded if block and the file has no `test.fail` / `throw` / `else`
    #            fallback for the false branch.
    # Pattern 2: `.isVisible({...}).catch(() => false)` used directly as an if guard
    #            containing the only core expect in the test body.
    COUNT_GATED_IF_RE = re.compile(
        r"if\s*\(\s*[\w.]*[Cc]ount\s*[<>=!]=?\s*\d+\s*\)\s*\{",
    )
    ISVISIBLE_CATCHFALSE_RE = re.compile(
        r"\.isVisible\s*\([^)]*\)\s*\.catch\s*\(\s*\(\s*\)\s*=>\s*(?:false|undefined|null)\s*\)",
    )
    specs_with_short_circuit: list[str] = []

    for spec_name, case_ids in p0_data_interaction_specs.items():
        spec_path = spec_paths.get(spec_name)
        if not spec_path or not spec_path.exists():
            continue  # Missing file is caught by other validators

        try:
            content = spec_path.read_text(encoding="utf-8")
        except Exception:
            continue

        lines = content.split("\n")
        case_label = f"{spec_name} ({len(case_ids)} P0 data-interaction cases: {', '.join(case_ids[:3])})"

        # Check 1: has any network assertion keyword at all
        has_network_assertion = any(pattern in content for pattern in NETWORK_ASSERTION_PATTERNS)
        if not has_network_assertion:
            specs_missing_network.append(case_label)
            continue  # no point checking R1/R2 if no network assertions exist

        # Check 2 (R1): find waitForResponse/waitForRequest, then scan ±30 lines for empty catch
        for i, line in enumerate(lines):
            if "waitForResponse" in line or "waitForRequest" in line:
                # Extract the surrounding 30-line window
                window_start = max(0, i)
                window_end = min(len(lines), i + 30)
                window_text = "\n".join(lines[window_start:window_end])
                if EMPTY_CATCH_RE.search(window_text):
                    specs_with_empty_catch.append(case_label)
                    break  # one violation per file is enough

        # Check 3 (R2): file must contain response body access + expect
        has_body_access = bool(BODY_ACCESS_RE.search(content))
        has_expect = "expect(" in content
        if not (has_body_access and has_expect):
            specs_missing_body_assert.append(case_label)

        # Check 4 (R4): detect short-circuited assertions.
        # Heuristic: for each individual test(...) body that references waitForResponse or
        # waitForRequest, walk the body and determine if every expect(...) is nested inside
        # a count-gated `if (...count ... N) {` or an isVisible(...).catch(() => false)
        # without a test.fail / throw / else fallback.
        #
        # We segment the file into test() bodies by matching top-level `test(` or
        # `test.only(` / `test.skip(` / `test(..., async ({...}) => {` and balancing braces.
        # Match the full `test(..., async ({ ... }) => {` header so that `body_open`
        # lands on the arrow-function body brace, not on the destructuring brace
        # inside the parameter list.
        TEST_BODY_OPEN_RE = re.compile(
            r"\btest(?:\.only|\.skip)?\s*\([\s\S]*?=>\s*\{",
            re.MULTILINE,
        )
        for m in TEST_BODY_OPEN_RE.finditer(content):
            body_open = m.end() - 1
            # Balance braces to find the body closing
            depth = 1
            i = body_open + 1
            in_str = None
            while i < len(content) and depth > 0:
                ch = content[i]
                if in_str:
                    if ch == "\\":
                        i += 2
                        continue
                    if ch == in_str:
                        in_str = None
                elif ch in ("'", '"', "`"):
                    in_str = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                i += 1
            body = content[body_open + 1 : i - 1]

            # Only care about tests that reference network waits
            if "waitForResponse" not in body and "waitForRequest" not in body:
                continue

            count_ifs = list(COUNT_GATED_IF_RE.finditer(body))
            isvis_catches = list(ISVISIBLE_CATCHFALSE_RE.finditer(body))
            if not count_ifs and not isvis_catches:
                continue

            # If there is an explicit fallback on the false branch, R4 is not violated:
            #   - `else` block
            #   - `test.fail(`
            #   - standalone `throw ` statement
            has_fallback = (
                re.search(r"}\s*else\s*\{", body) is not None
                or "test.fail(" in body
                or re.search(r"\bthrow\s+", body) is not None
            )
            if has_fallback:
                continue

            # Check whether expect(...) calls that look like core business assertions
            # appear ONLY inside a gated if/catch region. We approximate "gated region"
            # by matching the line ranges of count-gated `if (...) {...}` bodies.
            gated_ranges: list[tuple[int, int]] = []
            for cm in count_ifs:
                brace_open = body.find("{", cm.end() - 1)
                if brace_open < 0:
                    continue
                depth2 = 1
                j = brace_open + 1
                while j < len(body) and depth2 > 0:
                    c = body[j]
                    if c == "{":
                        depth2 += 1
                    elif c == "}":
                        depth2 -= 1
                    j += 1
                gated_ranges.append((brace_open, j))

            expect_positions = [em.start() for em in re.finditer(r"\bexpect\s*\(", body)]
            if not expect_positions:
                continue

            def in_gated(p: int) -> bool:
                return any(a <= p < b for a, b in gated_ranges)

            gated = [p for p in expect_positions if in_gated(p)]
            ungated = [p for p in expect_positions if not in_gated(p)]

            # Heuristic violation:
            #   (a) there is at least one count-gated region, AND
            #   (b) every expect is inside such a region, OR the only ungated expects are
            #       trivial (length > 0 / toBeVisible on the gate subject)
            if count_ifs and gated and not ungated:
                specs_with_short_circuit.append(case_label)
                continue

            # Extra violation: isVisible(...).catch(() => false) used as the sole guard
            # for every expect in the body.
            if isvis_catches and ungated:
                # If every ungated expect is literally just expect(truthy).toBeTruthy()-ish,
                # treat as violation. We approximate by checking the text around each
                # ungated expect for obvious business assertions (toEqual / toContain /
                # toBe / toHaveText / toHaveCount / toMatch). If none are found, flag.
                meaningful = False
                for p in ungated:
                    snippet = body[p : p + 160]
                    if re.search(
                        r"\.(toEqual|toContain|toBe(?:Greater|Less)?(?:ThanOrEqual)?"
                        r"|toBeVisible|toBeHidden|toBeEnabled|toBeDisabled|toBeChecked"
                        r"|toBeTruthy|toBeFalsy|toBeNull|toBeDefined"
                        r"|toMatch|toHaveCount|toHaveText|toHaveValue|toHaveURL"
                        r"|toHaveAttribute|toHaveProperty|toHaveClass|not)\b",
                        snippet,
                    ):
                        meaningful = True
                        break
                if not meaningful:
                    specs_with_short_circuit.append(case_label)

    # Emit errors. Each message is prefixed with a stable rule id so that
    # downstream tooling and reviewers can map failures to
    # automation-common-standards.md §3.2.2 / §3.2.3 directly.
    if specs_missing_network:
        sample = specs_missing_network[:5]
        errors.append(
            f"[R0] {len(specs_missing_network)} Playwright spec(s) contain P0 data-interaction cases "
            "but lack network request assertions (waitForRequest/waitForResponse). "
            "See automation-common-standards.md §3.2.2. "
            f"Files: {'; '.join(sample)}"
        )

    if specs_with_empty_catch:
        sample = specs_with_empty_catch[:5]
        errors.append(
            f"[R1] {len(specs_with_empty_catch)} Playwright spec(s) have empty catch blocks that swallow "
            "waitForResponse/waitForRequest failures — this hides 'server never received the request' bugs. "
            "See automation-common-standards.md §3.2.3 R1. "
            f"Files: {'; '.join(sample)}"
        )

    if specs_missing_body_assert:
        sample = specs_missing_body_assert[:5]
        errors.append(
            f"[R2] {len(specs_missing_body_assert)} Playwright spec(s) have network assertions but never check "
            "response body (response.json()) or request body (postDataJSON()) with expect(). "
            "Only checking status code is not a valid data assertion. "
            "See automation-common-standards.md §3.2.3 R2. "
            f"Files: {'; '.join(sample)}"
        )

    if specs_with_short_circuit:
        # Deduplicate while preserving order
        seen: set[str] = set()
        unique_specs: list[str] = []
        for s in specs_with_short_circuit:
            if s not in seen:
                seen.add(s)
                unique_specs.append(s)
        sample = unique_specs[:5]
        errors.append(
            f"[R4] {len(unique_specs)} Playwright spec(s) contain core assertions that are short-circuited "
            "by `if (count [<>=] N)` or `.isVisible(...).catch(() => false)` with no "
            "test.fail / throw / else fallback — a selector miss silently passes the test. "
            "See automation-common-standards.md §3.2.3 R4. "
            f"Files: {'; '.join(sample)}"
        )

    return errors


def review_conclusion(path: Path) -> str | None:
    text = read_text(path)
    if text is None:
        return None
    body = next((b for t in section_titles("结论") if (b := section_body(text, t)) is not None), None)
    if body is None:
        return None
    matches = re.findall(r"\b(Pass|Revise|Blocked)\b", body)
    unique = sorted(set(matches))
    if len(unique) == 1:
        return unique[0]
    return None


# ---------------------------------------------------------------------------
# The three hard constraints of a review: a different person, evidence pointers, zero findings explained
# ---------------------------------------------------------------------------
#
# Why they are hard: when the demo was run, both reviews were a single agent reviewing itself,
# concluding Pass with zero findings, while every real defect was caught by a gate or by the actual
# execution. Free-text "passed" is not evidence, so these three become machine-checkable conditions:
#
#   1. --reviewer is required and must differ from the reviewed node's author (self-review is no review);
#   2. every checklist row carries an evidence pointer (file:line / case or obligation id / rerunnable command);
#   3. zero findings must state the checked scope (at least 3 evidence points), otherwise it counts as unchecked.

EVIDENCE_ID_RE = re.compile(r"\b(?:TC|OBL|CON|AC|US|FLOW|REQ|SPEC)[-_][A-Za-z0-9][A-Za-z0-9_-]*\b")
EVIDENCE_PATH_RE = re.compile(r"`([^`\s]+)`")
EVIDENCE_CMD_RE = re.compile(r"cmd:\s*([^`\n]+)")
PATH_ROOTS = (
    "tests/", "scripts/", "docs/", "product/", "assets/", "examples/",
    "flows/", ".agents/", "design/", "knowledge/", "examples/",
)
ZERO_FINDINGS_RE = re.compile(r"(零发现|0\s*条?(?:发现|问题)|无发现|未发现问题|no\s+findings|zero\s+findings?)", re.I)
SEVERITY_RE = re.compile(r"\b(P0|P1|P2|Blocker)\b")

_FEATURE_CORPUS_CACHE: dict[str, str] = {}


def norm_identity(value: str | None) -> str:
    """Normalize an identity: case, spaces and underscores do not count, so `Alice` cannot pass as ` alice `."""
    return re.sub(r"[\s_]+", "", (value or "")).lower()


def feature_corpus(feature: str) -> str:
    """Concatenate all artifacts of this feature, to prove the ids cited as evidence really exist."""
    if feature in _FEATURE_CORPUS_CACHE:
        return _FEATURE_CORPUS_CACHE[feature]
    chunks: list[str] = []
    for rel in (f"tests/qa/functional/{feature}", f"tests/qa/reports/{feature}",
                f"product/prds"):
        base = ROOT / rel
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix in {".md", ".yaml", ".yml", ".json"}:
                try:
                    chunks.append(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    continue
    _FEATURE_CORPUS_CACHE[feature] = "\n".join(chunks)
    return _FEATURE_CORPUS_CACHE[feature]


def strip_line_suffix(token: str) -> str:
    token = token.strip()
    token = re.sub(r"#L\d+(?:-L\d+)?$", "", token)
    token = re.sub(r":(?:行|line)\d+(?:-\d+)?$", "", token)
    token = re.sub(r":\d+(?:-\d+)?$", "", token)
    return token


def token_exists(token: str) -> bool:
    cleaned = strip_line_suffix(token)
    if not cleaned:
        return False
    if cleaned.startswith(("/", "~")):
        return Path(os.path.expanduser(cleaned)).exists()
    return (ROOT / cleaned).exists()


def evidence_state(text: str, corpus: str) -> tuple[bool, list[str]]:
    """Decide whether a piece of text holds at least one **verifiable** evidence pointer.

    Three things count: a file that exists (optionally with :line), an id that appears in this
    feature's artifacts, or `cmd: <rerunnable command>`. Adjectives such as "confirmed" do not.
    """
    ok = False
    problems: list[str] = []
    for m in EVIDENCE_CMD_RE.finditer(text):
        if m.group(1).strip():
            ok = True
    for m in EVIDENCE_ID_RE.finditer(text):
        ident = m.group(0)
        if ident in corpus:
            ok = True
        else:
            problems.append(f"{ident} does not appear in this feature's artifacts")
    for m in EVIDENCE_PATH_RE.finditer(text):
        token = m.group(1).strip()
        if token.startswith("cmd:"):
            continue
        if not (token.startswith(PATH_ROOTS) or "/" in token or token.startswith(("/", "~"))):
            continue
        if token_exists(token):
            ok = True
        else:
            problems.append(f"path does not exist {token}")
    return ok, problems


def count_valid_pointers(text: str, corpus: str) -> int:
    hits = 0
    for m in EVIDENCE_ID_RE.finditer(text):
        if m.group(0) in corpus:
            hits += 1
    for m in EVIDENCE_PATH_RE.finditer(text):
        token = m.group(1).strip()
        if token.startswith("cmd:"):
            continue
        if (token.startswith(PATH_ROOTS) or "/" in token or token.startswith(("/", "~"))) and token_exists(token):
            hits += 1
    for m in EVIDENCE_CMD_RE.finditer(text):
        if m.group(1).strip():
            hits += 1
    return hits


def review_table_rows(text: str) -> list[list[str]]:
    """Collect the data rows whose header is a checklist (Check / Checklist equals 检查项)."""
    rows: list[list[str]] = []
    header: list[str] | None = None
    for raw in text.split("\n"):
        line = raw.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if header is None:
            if any("检查项" in c or c.strip().lower() in {"check", "checks", "checklist"} for c in cells):
                header = cells
            continue
        if any(re.fullmatch(r":?-{2,}:?", c) for c in cells if c) and all(
            re.fullmatch(r":?-{2,}:?", c) for c in cells if c
        ):
            continue
        if any(cells):
            rows.append(cells)
    return rows


def review_evidence_errors(path: Path, feature: str) -> list[str]:
    text = read_text(path) or ""
    corpus = feature_corpus(feature)
    rel = rel_display(path)
    rows = review_table_rows(text)
    if len(rows) < 3:
        return [f"{rel} checklist has fewer than 3 rows ({len(rows)}): a review needs at least format, coverage and assertions"]
    errors: list[str] = []
    for index, cells in enumerate(rows, start=1):
        item = cells[0]
        payload = " | ".join(cells[1:])
        ok, problems = evidence_state(payload, corpus)
        if not ok:
            hint = " (" + "; ".join(problems[:2]) + ")" if problems else ""
            errors.append(
                f"{rel} row {index} '{item}' has no verifiable evidence pointer{hint} — "
                "write `file:line`, `TC-xxx`/`OBL-xxx` or `cmd: <rerunnable command>`"
            )
    return errors


def review_findings_errors(path: Path, feature: str) -> list[str]:
    text = read_text(path) or ""
    corpus = feature_corpus(feature)
    rel = rel_display(path)
    body = None
    for title in ("评审发现", "发现清单", "Findings"):
        body = section_body(text, title)
        if body is not None:
            break
    if body is None:
        return [f"{rel} is missing `## Findings`: zero findings need a checked scope, findings need level + evidence"]

    bullets = [m.group(2).strip() for m in re.finditer(r"^([-*])\s+(.+)$", body, re.MULTILINE)]
    has_severity = any(SEVERITY_RE.search(b) for b in bullets)
    declares_zero = bool(ZERO_FINDINGS_RE.search(body))
    if declares_zero and not has_severity:
        pointers = count_valid_pointers(body, corpus)
        if pointers < 3:
            return [
                f"{rel} declares zero findings but cites only {pointers} evidence point(s) (>=3 required) — "
                "zero findings must state where it looked and why those places are fine"
            ]
        return []
    if not bullets:
        return [f"{rel} `## Findings` has neither a zero-findings statement nor per-item findings: cannot tell whether anything was checked"]
    errors: list[str] = []
    for bullet in bullets:
        if not SEVERITY_RE.search(bullet):
            errors.append(f"{rel} finding has no level (P0/P1/P2/Blocker): {bullet[:60]}")
            continue
        ok, problems = evidence_state(bullet, corpus)
        if not ok:
            hint = f"（{'; '.join(problems[:1])}）" if problems else ""
            errors.append(f"{rel} finding has no evidence pointer{hint}: {bullet[:60]}")
    return errors


def review_independence_errors(
    path: Path, *, node: str, reviewer: str | None, upstream_author: str | None
) -> list[str]:
    rel = rel_display(path)
    upstream = REVIEW_UPSTREAM[node]
    errors: list[str] = []
    if not reviewer:
        errors.append(
            f"a review node requires --reviewer <reviewer id>: self-review is no review ({rel})"
        )
        return errors
    doc_reviewer = parse_field(read_text(path) or "", "评审人")
    if not doc_reviewer:
        errors.append(f"{rel} is missing the `- Reviewer: <id>` field (it must equal --reviewer `{reviewer}`)")
    elif norm_identity(doc_reviewer) != norm_identity(reviewer):
        errors.append(f"{rel} reviewer `{doc_reviewer}` differs from --reviewer `{reviewer}`")
    if not upstream_author:
        errors.append(
            f"{upstream} records no author — it needs --author on complete (or QA_AUTHOR set beforehand), "
            "otherwise the reviewer being a different person cannot be proven"
        )
    elif norm_identity(reviewer) == norm_identity(upstream_author):
        errors.append(
            f"reviewer `{reviewer}` equals {upstream}'s author `{upstream_author}`: a different person is required (another agent, another human, or another independent session)"
        )
    return errors


REQUIREMENT_TYPES = {
    "产品需求": "product",
    "技术需求": "technical",
}

# Artifacts may use English headings and fields; the engine accepts both. English is the default for new artifacts, Chinese remains for existing ones.
SECTION_ALIASES = {
    "差异清单": ["Gap list", "Gap analysis"],
    "差异分析": ["Gap analysis"],
    "风险": ["Risks", "Risk"],
    "风险和不覆盖项": ["Risks and uncovered areas"],
    "风险与覆盖缺口": ["Risks and coverage gaps"],
    "待确认项": ["Open questions", "Items to confirm"],
    "待确认问题": ["Open questions"],
    "功能测试用例": ["Functional test cases", "Test cases"],
    "测试范围": ["Test scope"],
    "执行 Profile": ["Execution profile"],
    "覆盖摘要": ["Coverage summary"],
    "测试执行结果": ["Test results", "Execution results"],
    "发布结论": ["Release verdict", "Release conclusion"],
    "性能结果": ["Performance results"],
    "人工发布检查": ["Manual release checklist"],
    "未覆盖维度": ["Unverified dimensions", "Unverified areas", "Excluded dimensions"],
    "断言强度 lint 摘要": ["Assertion-strength lint summary", "Assertion strength lint"],
    "断言强度 Lint 摘要": ["Assertion-strength lint summary", "Assertion strength lint"],
    "断言强度 lint": ["Assertion-strength lint summary", "Assertion strength lint"],
    "结论": ["Decision", "Verdict", "Conclusion"],
    "执行设计范围": ["Execution design scope"],
    "功能用例执行归属映射": ["Functional case ownership mapping"],
    "接口测试用例": ["API test cases"],
    "字段覆盖矩阵": ["Field coverage matrix"],
    "自动化文件映射": ["Automation file mapping"],
    "执行 Profile 计划": ["Execution profile plan"],
}

FIELD_ALIASES = {
    "需求类型": ["Requirement type"],
    "需求来源": ["Requirement source", "Source"],
    "判定基线": ["Baseline", "Decision baseline"],
    "落库日期": ["Recorded on", "Recorded date"],
    "评审人": ["Reviewer"],
    "评审结论": ["Decision", "Review decision"],
}

REQUIREMENT_TYPE_ALIASES = {
    "product": "product",
    "产品需求": "product",
    "product requirement": "product",
    "technical": "technical",
    "技术需求": "technical",
    "technical requirement": "technical",
}


def normalize_requirement_type(value: Any) -> str | None:
    """Normalize product/technical requirement types; both languages accepted, None when unrecognized (callers treat that as illegal)."""
    if value is None:
        return None
    key = normalize_text(value).strip().lower()
    return REQUIREMENT_TYPE_ALIASES.get(key)


def field_names(name: str) -> list[str]:
    return [name] + FIELD_ALIASES.get(name, [])


def section_titles(title: str) -> list[str]:
    return [title] + SECTION_ALIASES.get(title, [])

# gap-analysis placeholder detection: same reading as qa-gates.GUARDED_SECTIONS
GAP_PLACEHOLDER_LINE = re.compile(r"^(无|暂无|没有|N/?A|NA|None|-{1,3}|—|TBD|待补|待定|/)$", re.I)
GAP_REASON_SIGNAL = re.compile(r"因为|原因|理由|已确认|见 |参见|详见|\[.+\]\(.+\)|批准|waive|豁免")


def parse_field(text: str, name: str) -> str | None:
    """Read a single-value `- <name>: <value>` field (full or half-width colon, field name in either language)."""
    for candidate in field_names(name):
        m = re.search(rf"^[\s>*\-]*{re.escape(candidate)}\s*[:：]\s*(.+?)\s*$", text, re.MULTILINE)
        if m:
            return m.group(1).strip()
    return None


def validate_gap_analysis(artifacts: list[Path]) -> list[str]:
    """gap-analysis gate.

    Beyond the gap list / risks / open questions sections it hard-checks the requirement type and
    where the requirement was recorded: the requirement is the origin of the whole chain, and a wrong
    type (product vs technical) sends every later comparison to the wrong template, so the file must
    really exist in the matching subdirectory rather than the report merely asserting it."""
    errors: list[str] = []
    if not artifacts:
        return ["gap-analysis requires at least one artifact"]
    for path in artifacts:
        if not path.exists():
            errors.append(f"missing file {rel_display(path)}")
            continue
        if not has_any_section(path, ["差异清单", "差异分析"]):
            errors.append(f"{rel_display(path)} is missing Gap list / Gap analysis")
        if not has_any_section(path, ["风险", "风险与覆盖缺口"]):
            errors.append(f"{rel_display(path)} is missing Risks / Risks and coverage gaps")
        if not has_any_section(path, ["待确认项", "待确认问题"]):
            errors.append(f"{rel_display(path)} is missing Open questions / Items to confirm")

        text = read_text(path) or ""
        # Placeholder passes ("none / TBD / to be filled") must be blocked: these two sections are
        # where gap evidence comes from, and a placeholder word declares "no gaps this round" when
        # the truth is that nothing was looked at.
        for titles in (["风险", "风险与覆盖缺口"], ["待确认项", "待确认问题"]):
            body = None
            used = titles[0]
            for t in titles:
                body = section_body(text, t)
                if body is not None:
                    used = t
                    break
            if body is None:
                continue
            lines = [l.strip().lstrip("-*>| ").strip() for l in body.split("\n")]
            lines = [l for l in lines if l and not re.match(r"^[-|: ]+$", l)]
            if lines and GAP_REASON_SIGNAL.search(body):
                continue
            if lines and all(GAP_PLACEHOLDER_LINE.match(l) for l in lines):
                errors.append(
                    f"{rel_display(path)} section '{used}' holds only a placeholder (none/N-A/TBD) — "
                    "placeholder passes are the cheapest way to miss coverage; list the content, or state why and cite"
                )


        req_type = parse_field(text, "需求类型")
        req_source = parse_field(text, "需求来源")
        baseline = parse_field(text, "判定基线")

        if req_type is None:
            errors.append(
                f"{rel_display(path)} is missing Requirement type — decide first whether this is a product or a technical requirement"
                " (if you cannot tell, ask the requester; never guess) because the two use different comparison templates"
            )
        elif normalize_requirement_type(req_type) is None:
            errors.append(
                f"{rel_display(path)} Requirement type '{req_type}' is illegal — it must be product or technical"
                " (write product / technical in English)"
            )

        if baseline is None:
            errors.append(
                f"{rel_display(path)} is missing Baseline — state what this is judged against (PRD section / API contract / design / code diff)"
            )

        if req_source is None:
            errors.append(
                f"{rel_display(path)} is missing Requirement source — point at product/prds/{'{product|technical}'}/<feature>.md"
            )
            continue

        # The requirement source may read "path (original link: ...)"; the first segment is the path
        raw_path = re.split(r"[（(]", req_source, maxsplit=1)[0].strip().strip("`").strip()
        source_path = Path(raw_path)
        if not source_path.is_absolute():
            source_path = REPO_ROOT / raw_path

        if not source_path.exists():
            errors.append(
                f"{rel_display(path)} Requirement source points at a file that does not exist: {raw_path}"
                " — a requirement must be recorded under product/prds/ before gap analysis"
            )
            continue

        kind = normalize_requirement_type(req_type)
        if kind:
            # kind is already the directory name: product or technical
            expected_dir = (REPO_ROOT / "product" / "prds" / kind).resolve()
            try:
                source_path.resolve().relative_to(expected_dir)
            except ValueError:
                errors.append(
                    f"Requirement type '{req_type}' does not match where it was recorded: {rel_display(source_path)} "
                    f"must sit under {rel_display(expected_dir)}/ (product -> product/, technical -> technical/)"
                )
    return errors


def precheck_case_design_format(feature: str) -> list[str]:
    """Non-blocking format scan for existing functional case files when entering case-design."""
    warnings: list[str] = []
    functional_dir = REPO_ROOT / "tests" / "qa" / "functional" / feature
    if not functional_dir.is_dir():
        return warnings
    for md in sorted(functional_dir.rglob("*.md")):
        if md.name.startswith("00-"):
            continue
        text = read_text(md)
        if text is None:
            continue
        if not has_section(md, "功能测试用例"):
            continue
        if contains_any(md, ["是否自动化", "Automated?", "Is automated"]):
            warnings.append(f"{rel_display(md)}: uses the legacy column 是否自动化 — use the execution-owner column instead")
        if not contains_any(md, ["执行归属", "execution_candidate", "建议执行归属", "Execution owner", "Suggested owner"]):
            warnings.append(f"{rel_display(md)}: missing the execution-owner column")
    return warnings


def validate_case_design(artifacts: list[Path]) -> list[str]:
    errors: list[str] = []
    if not artifacts:
        return ["case-design requires at least one artifact"]
    for path in artifacts:
        if not path.exists():
            errors.append(f"missing file {rel_display(path)}")
            continue
        if not has_section(path, "功能测试用例"):
            errors.append(f"{rel_display(path)} is missing the functional test cases section")
        if not contains_any(path, ["优先级", "priority"]):
            errors.append(f"{rel_display(path)} is missing priority fields")
        if not contains_any(path, ["执行归属", "execution_candidate", "建议执行归属", "Execution owner", "Suggested owner"]):
            errors.append(f"{rel_display(path)} is missing execution ownership fields")
        if not has_any_section(path, ["风险和不覆盖项", "风险与覆盖缺口"]):
            errors.append(f"{rel_display(path)} is missing the risks and uncovered areas section")
    return errors


def validate_execution_design_doc(artifacts: list[Path]) -> list[str]:
    errors: list[str] = []
    if not artifacts:
        return ["execution-design requires at least one artifact"]
    for path in artifacts:
        if not path.exists():
            errors.append(f"missing file {rel_display(path)}")
            continue
        required_sections = [
            "执行设计范围",
            "功能用例执行归属映射",
            "接口测试用例",
            "字段覆盖矩阵",
            "自动化文件映射",
            "执行 Profile 计划",
        ]
        for section in required_sections:
            if not has_section(path, section):
                errors.append(f"{rel_display(path)} is missing {section}")
    return errors


def validate_review_artifacts(
    artifacts: list[Path],
    decision_arg: str | None,
    *,
    feature: str = "",
    node: str = "",
    reviewer: str | None = None,
    upstream_author: str | None = None,
) -> tuple[list[str], str | None]:
    errors: list[str] = []
    if not artifacts:
        return ["review node requires at least one artifact"], None
    parsed: set[str] = set()
    for path in artifacts:
        if not path.exists():
            errors.append(f"missing file {rel_display(path)}")
            continue
        if path.suffix != ".md":
            continue
        # The three hard constraints apply to the markdown body only (an HTML attachment just has to exist)
        if node in REVIEW_NODES:
            errors.extend(
                review_independence_errors(
                    path, node=node, reviewer=reviewer, upstream_author=upstream_author
                )
            )
            errors.extend(review_evidence_errors(path, feature))
            errors.extend(review_findings_errors(path, feature))
        inferred = review_conclusion(path)
        if inferred:
            parsed.add(inferred)
    if decision_arg:
        if decision_arg not in ALLOWED_DECISIONS:
            errors.append("decision must be Pass / Revise / Blocked")
            return errors, None
        if parsed and any(item != decision_arg for item in parsed):
            errors.append("explicit decision does not match review artifact conclusion")
        return errors, decision_arg
    if len(parsed) != 1:
        errors.append("review decision must be provided via --decision or a single ## 结论 / Decision token in artifacts")
        return errors, None
    return errors, next(iter(parsed))


def validate_execution_report(artifacts: list[Path]) -> list[str]:
    errors: list[str] = []
    if not artifacts:
        return ["execution requires at least one artifact"]
    md_artifacts = [p for p in artifacts if p.suffix == ".md"]
    if not md_artifacts:
        errors.append("execution requires at least one .md report artifact")
    for path in artifacts:
        if not path.exists():
            errors.append(f"missing file {rel_display(path)}")
            continue
        # Section-structure checks apply to markdown reports only; non-md
        # artifacts (e.g. the generated *-full-qa-report-*.html) are
        # attachments — existence is enough.
        if path.suffix != ".md":
            continue
        if not has_section(path, "执行 Profile"):
            errors.append(f"{rel_display(path)} is missing the execution profile section")
        if not has_section(path, "测试执行结果"):
            errors.append(f"{rel_display(path)} is missing the test results section")
    return errors


RELEASE_CHECK_TITLES = ["人工发布检查", "发布前人工检查", "人工检查项", "Manual release checklist"]
RELEASE_CONCLUSION_RE = re.compile(r"通过|不通过|已确认|不适用|Pass|Fail|Confirmed|Verified|Done|Ready|N/?A", re.I)


def validate_release_manual_checks(artifacts: list[Path]) -> list[str]:
    """The manual release check of the release profile.

    The profile decides how much ran, and release means full plus a manual pre-release confirmation.
    Checking only the profile field reads it as a label, so picking release without checking anything
    extra treats release as full. This requires each item's conclusion and evidence in the report."""
    errors: list[str] = []
    found = False
    for path in artifacts:
        if path.suffix != ".md" or not path.exists():
            continue
        text = read_text(path) or ""
        body = None
        used = RELEASE_CHECK_TITLES[0]
        for title in RELEASE_CHECK_TITLES:
            body = section_body(text, title)
            if body is not None:
                used = title
                break
        if body is None:
            errors.append(
                f"{rel_display(path)} is missing the `## 人工发布检查` (manual release checklist) section — "
                "release profile requires a per-item pre-release confirmation, not just a profile label"
            )
            continue
        found = True
        rows = []
        for line in body.splitlines():
            line = line.strip()
            if not line.startswith("|"):
                continue
            if re.fullmatch(r"\|[\s:|-]+\|", line):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if cells and ("检查项" in cells[0] or cells[0].strip().lower() in {"check", "checklist"}):
                continue
            rows.append(cells)
        if len(rows) < 3:
            errors.append(
                f"{rel_display(path)} section '{used}' holds only {len(rows)} item(s) — "
                "list at least 3: release preconditions, rollback, monitoring and alerting"
            )
        for cells in rows:
            item = cells[0] if cells else ""
            if len(cells) < 3:
                errors.append(f"{rel_display(path)} manual check item '{item}' lacks a conclusion or evidence column")
                continue
            if not RELEASE_CONCLUSION_RE.search(cells[1]):
                errors.append(f"{rel_display(path)} manual check item '{item}' has an unrecognizable conclusion (use pass/fail/confirmed/N-A)")
            if not cells[2] or cells[2] in {"-", "无", "TBD", "none", "n/a"}:
                errors.append(f"{rel_display(path)} manual check item '{item}' has no evidence (who + when / id / screenshot)")
    if not found and errors:
        return errors
    return errors


# A report may narrow its own scope, but narrowing it is a risk decision, not a free pass: every
# excluded quality dimension has to name who accepted it and what would force a re-test. Without that,
# "Pass" in the release verdict silently reads as full coverage.
EXCLUDED_SCOPE_RE = re.compile(
    r"不在(本期)?范围|不在本期|未覆盖|不覆盖|不属于本期|out\s+of\s+scope|outside\s+the\s+scope|"
    r"not\s+covered|not\s+in\s+scope|excluded|out\s+of\s+the\s+scope",
    re.I,
)
VERDICT_SCOPE_RE = re.compile(
    r"未覆盖|不在(本期)?范围|unverified|un-?tested|out\s+of\s+scope|declared\s+scope|"
    r"已声明范围|within\s+scope|scope\s+limit",
    re.I,
)
UNVERIFIED_SECTION = "未覆盖维度"
UNVERIFIED_COLUMN_RES = [
    re.compile(r"维度|dimension|area", re.I),
    re.compile(r"为什么|理由|原因|why|reason|rationale", re.I),
    re.compile(r"后果|影响|漏测|impact|consequence|risk\s+if", re.I),
    re.compile(r"接受|负责|owner|accepted", re.I),
    re.compile(r"触发|补测|何时|when|trigger|re-?test", re.I),
]
EMPTY_CELLS = {"", "-", "—", "–", "无", "tbd", "n/a", "na", "none", "待定"}


def _aligned_body(text: str, title: str) -> str | None:
    """Section body honouring the English aliases of `SECTION_ALIASES`."""
    for candidate in section_titles(title):
        body = section_body(text, candidate)
        if body is not None:
            return body
    return None


def _table_rows(body: str) -> list[list[str]]:
    rows = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        if re.fullmatch(r"\|[\s:|-]+\|", line):
            continue
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


def validate_unverified_dimensions(path: Path, text: str) -> list[str]:
    """When the scope excludes something, make the exclusion auditable."""
    errors: list[str] = []
    scope = _aligned_body(text, "测试范围")
    if scope is None or not EXCLUDED_SCOPE_RE.search(scope):
        return errors
    body = _aligned_body(text, UNVERIFIED_SECTION)
    if body is None:
        errors.append(
            f"{rel_display(path)} declares out-of-scope areas but has no `## 未覆盖维度` (unverified dimensions) "
            "section — each excluded dimension needs a reason, the impact of not verifying it, who accepted the "
            "risk and what would force a re-test; otherwise the release verdict reads as full coverage"
        )
        return errors
    rows = _table_rows(body)
    if not rows:
        errors.append(f"{rel_display(path)} section '{UNVERIFIED_SECTION}' has no table — one row per excluded dimension is required")
        return errors
    header = rows[0]
    if len(header) < len(UNVERIFIED_COLUMN_RES) or not all(
        col.search(cell) for col, cell in zip(UNVERIFIED_COLUMN_RES, header)
    ):
        errors.append(
            f"{rel_display(path)} section '{UNVERIFIED_SECTION}' header must be "
            "`| dimension | why not verified | impact of the gap | risk accepted by | re-test trigger |`"
        )
        return errors
    data = rows[1:]
    if not data:
        errors.append(f"{rel_display(path)} section '{UNVERIFIED_SECTION}' lists the header only — at least one excluded dimension is required")
    for cells in data:
        name = cells[0] if cells else ""
        if len(cells) < len(UNVERIFIED_COLUMN_RES):
            errors.append(f"{rel_display(path)} unverified dimension '{name}' has {len(cells)} column(s), expected 5")
            continue
        for idx, label in ((1, "why it is out of scope"), (2, "impact of the gap"), (3, "who accepted the risk"), (4, "what forces a re-test")):
            if cells[idx].lower() in EMPTY_CELLS:
                errors.append(f"{rel_display(path)} unverified dimension '{name}' leaves '{label}' empty")
    # The verdict must be qualified by the scope, not read as unconditional
    verdict = _aligned_body(text, "发布结论") or ""
    if not VERDICT_SCOPE_RE.search(verdict):
        errors.append(
            f"{rel_display(path)} release verdict does not mention the unverified dimensions — "
            "qualify it (within the declared scope) instead of an unconditional pass"
        )
    return errors


# A browser or locale matrix only means something if the run actually covered it. Declaring
# `matrix.browsers: [chromium, firefox, webkit]` and then running one engine is the most
# expensive kind of false confidence: the report says "cross-browser" and nobody checks.
KNOWN_BROWSER_ENGINES = {"chromium", "firefox", "webkit", "msedge", "chrome"}


def validate_run_matrix(manifest: dict[str, Any] | None, report_artifacts: list[Path]) -> list[str]:
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return errors
    matrix = manifest.get("matrix") or {}
    if not matrix:
        return errors
    browsers = [b for b in (matrix.get("browsers") or []) if b]
    locales = [l for l in (matrix.get("locales") or []) if l]
    default_locale = matrix.get("default_locale") or ""

    if not browsers:
        errors.append("manifest declares a `matrix` block but `matrix.browsers` is empty — name the engines or drop the block")
    unknown = [b for b in browsers if b not in KNOWN_BROWSER_ENGINES]
    if unknown:
        errors.append(
            f"manifest matrix.browsers names unknown engine(s) {', '.join(unknown)} — "
            f"expected any of {', '.join(sorted(KNOWN_BROWSER_ENGINES))}"
        )
    if default_locale and locales and default_locale not in locales:
        errors.append(
            f"manifest matrix.default_locale '{default_locale}' is not in matrix.locales — "
            "the product default has to be one of the locales the run covers"
        )

    text = ""
    for path in report_artifacts:
        if path.exists() and path.suffix == ".md":
            text += (read_text(path) or "") + "\n"
    if not text.strip():
        return errors  # structural checks already reported a missing report
    low = text.lower()
    for engine in browsers:
        if engine.lower() not in low:
            errors.append(
                f"matrix declares browser '{engine}' but the execution report never mentions it — "
                "a declared engine with no evidence behind it reads as tested"
            )
    for locale in locales:
        if locale.lower() not in low:
            errors.append(
                f"matrix declares locale '{locale}' but the execution report never mentions it — "
                "state which locales actually ran and what each one asserted"
            )
    return errors


def validate_final_report(artifacts: list[Path]) -> list[str]:
    errors: list[str] = []
    if not artifacts:
        return ["report requires at least one artifact"]
    for path in artifacts:
        if not path.exists():
            errors.append(f"missing file {rel_display(path)}")
            continue
        required_sections = ["测试范围", "执行 Profile", "覆盖摘要", "测试执行结果", "发布结论"]
        for section in required_sections:
            if not has_section(path, section):
                errors.append(f"{rel_display(path)} is missing {section}")
        # Assertion-strength lint summary is required per
        # `references/core/assertion-strength.md` §5 (节点引用矩阵: qa-report)
        # and step-prompt 06. Accept any of the canonical phrasings so reports
        # written before this gate landed (or in slightly different style) still
        # pass once the section exists.
        lint_section_titles = [
            "断言强度 lint 摘要",
            "断言强度 Lint 摘要",
            "Assertion-strength lint summary",
            "断言强度 lint",
        ]
        if not has_any_section(path, lint_section_titles):
            errors.append(
                f"{rel_display(path)} is missing the assertion-strength lint summary — "
                "report must include the assertion-strength lint summary "
                "(mode + total / new vs baseline). See assertion-strength.md §5."
            )
        errors.extend(validate_unverified_dimensions(path, read_text(path) or ""))
    return errors


def _read_assertion_strength_mode() -> str:
    """Read mode directly from the config yaml without invoking the lint script.

    Falls back to `warn-only` if the config file is missing or unparseable.
    Used as a safety net so that even when the lint script crashes we can
    still decide whether to block close-gate (strict mode) or pass-through
    (warn-only).
    """
    cfg_path = engine_file(".agents/skills/qa-skill/references/core/assertion-strength-config.yaml")
    if not cfg_path.exists():
        return "warn-only"
    try:
        for raw in cfg_path.read_text(encoding="utf-8").splitlines():
            stripped = raw.strip()
            if stripped.startswith("#") or not stripped:
                continue
            if stripped.startswith("mode:"):
                value = stripped.split(":", 1)[1].strip().split("#", 1)[0].strip()
                value = value.strip("'\"")
                if value in ("warn-only", "strict", "off"):
                    return value
    except Exception:  # noqa: BLE001
        pass
    return "warn-only"


def _run_assertion_lint() -> tuple[dict[str, Any] | None, str | None]:
    """Run lint-spec-assertions.ts and return (parsed_json, error_reason).

    Returns (None, "<reason>") if the lint failed to execute. The reason is a
    short string surfaced to the caller so close-gate can either:
      - in warn-only mode: log and continue
      - in strict mode: block close-gate (lint failure must NOT silently pass)
    """
    import subprocess
    import json as _json

    lint_script = engine_file("scripts", "lint-spec-assertions.ts")
    if not lint_script.exists():
        return None, "lint script missing at scripts/lint-spec-assertions.ts"
    try:
        proc = subprocess.run(
            ["npx", "tsx", str(lint_script), "--json"],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            timeout=120,
        )
    except Exception as exc:  # noqa: BLE001
        return None, f"lint subprocess raised: {exc}"
    if not proc.stdout:
        snippet = (proc.stderr or "").strip()[:200]
        return None, f"lint produced empty stdout (stderr: {snippet!r})"
    try:
        return _json.loads(proc.stdout), None
    except Exception as exc:  # noqa: BLE001
        return None, f"lint output not parseable as JSON: {exc}"


def assertion_strength_errors() -> list[str]:
    """Return ONLY blocking errors (emptied in warn-only / off / no-new-errors).

    Behavior matrix:
      mode=off                                 → never blocking
      mode=warn-only + lint OK                 → never blocking; surface summary
      mode=warn-only + lint failed             → never blocking; surface warning
      mode=strict    + lint OK + 0 new errors  → never blocking
      mode=strict    + lint OK + N new errors  → block with N error lines
      mode=strict    + lint FAILED             → block with explicit reason
                                                 (lint-failure must NOT silently pass)

    Informational summary is emitted to stderr by emit_assertion_strength_summary().
    """
    if not runner_registry.has_check(RUNNERS, "playwright-spec-lints"):
        sys.stderr.write("[assertion-strength] skipped: no runner declares the playwright-spec-lints check\n")
        return []
    payload, error_reason = _run_assertion_lint()
    if payload is None:
        mode = _read_assertion_strength_mode()
        sys.stderr.write(
            f"[assertion-strength] lint did not run: {error_reason}. mode={mode}.\n"
        )
        if mode == "strict":
            return [
                f"assertion-strength lint failed to run (mode=strict): {error_reason}. "
                "Refusing to silently pass — fix the lint runner or set mode=warn-only/off explicitly."
            ]
        # warn-only or off → non-blocking
        return []

    summary = payload.get("summary", {}) or {}
    mode = summary.get("mode") or "warn-only"
    new_errors_count = summary.get("new_errors_vs_baseline", 0) or 0

    # ALWAYS emit summary to stderr so users see lint state during can-close
    emit_assertion_strength_summary(payload)

    # Block ONLY in strict mode with new errors
    if mode == "strict" and new_errors_count > 0:
        blocking: list[str] = [
            f"assertion-strength lint detected {new_errors_count} new error(s) vs baseline (mode=strict)"
        ]
        for v in (payload.get("new_violations") or []):
            if v.get("severity") != "error":
                continue
            blocking.append(
                f"{v.get('rule')} {v.get('file')}:{v.get('line')} :: {v.get('testTitle') or ''} — {v.get('message')}"
            )
        return blocking

    return []


def emit_assertion_strength_summary(payload: dict[str, Any]) -> None:
    """Print a one-screen summary of lint state to stderr (always shown)."""
    summary = payload.get("summary", {}) or {}
    mode = summary.get("mode") or "warn-only"
    total_errors = summary.get("errors", 0) or 0
    total_warns = summary.get("warnings", 0) or 0
    new_total = summary.get("new_violations_vs_baseline", 0) or 0
    new_errors = summary.get("new_errors_vs_baseline", 0) or 0
    baseline = summary.get("baseline_path") or "<none>"

    sys.stderr.write("\n--- assertion-strength lint summary ---\n")
    sys.stderr.write(f"mode={mode}  baseline={baseline}\n")
    sys.stderr.write(
        f"total: {total_errors} error(s) + {total_warns} warning(s); "
        f"new vs baseline: {new_total} ({new_errors} error(s))\n"
    )

    if mode == "off":
        sys.stderr.write("(mode=off — not enforced. Re-enable via assertion-strength-config.yaml.)\n")
    elif mode == "warn-only":
        if new_total > 0:
            sys.stderr.write("(warn-only — close-gate NOT blocked. Switch to 'strict' to enforce.)\n")
            for v in (payload.get("new_violations") or [])[:10]:
                sys.stderr.write(
                    f"  [{v.get('rule')}] {v.get('severity')} "
                    f"{v.get('file')}:{v.get('line')} :: {v.get('testTitle') or ''}\n"
                )
        else:
            sys.stderr.write("(warn-only — 0 new violations vs baseline)\n")
    elif mode == "strict":
        if new_errors == 0:
            sys.stderr.write("(strict — 0 new errors vs baseline; close-gate not blocked by lint)\n")
        else:
            sys.stderr.write(f"(strict — {new_errors} new error(s) → close-gate BLOCKED)\n")
    sys.stderr.write("---\n\n")


def httprunner_rt_lint_errors(feature: str | None = None) -> list[str]:
    """Run scripts/lint-httprunner-rt.py and surface its violations.

    The lint enforces performance-monitoring.md §2 — every HTTPRunner step
    must declare an rt response-time assertion or be explicitly exempted.
    Always strict: there is no warn-only mode.
    """
    lint_script = engine_file("scripts", "lint-httprunner-rt.py")
    if not lint_script.exists():
        return ["lint-httprunner-rt.py is missing — perf gate cannot run"]
    try:
        proc = subprocess.run(
            ["python3", str(lint_script), "--quiet"]
            + (["--feature", feature] if feature else []),
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return [f"lint-httprunner-rt failed to run: {exc}"]
    if proc.returncode == 0:
        return []
    # Surface each individual violation; lint already prints `path:line: …`.
    out: list[str] = []
    for raw in (proc.stderr or "").splitlines():
        line = raw.rstrip()
        if not line or line.startswith("lint-httprunner-rt:"):
            continue
        out.append(line)
    if not out:
        out.append("lint-httprunner-rt failed but produced no detail (see stderr)")
    return out


def _lighthouse_feature_pages(feature_slug: str) -> tuple[bool, bool, list[str]]:
    """Source-parse `pages.<feature>.ts` + `pages.ts` aggregator.

    Returns (file_exists, wired_in_aggregator, page_names).

    This is a quick pre-check based on static source inspection. It catches
    "file exists but never imported" cases at design time. The authoritative
    runtime validation happens via `_lighthouse_runtime_registry` (subprocess
    invocation of `playwright test --list`) and `_lighthouse_artifact_check`
    (machine-readable JSON sidecar from an actual lighthouse run).
    """
    pages_file = ROOT / "tests" / "performance" / "lighthouse" / f"pages.{feature_slug}.ts"
    aggregator = ROOT / "tests" / "performance" / "lighthouse" / "pages.ts"
    if not pages_file.exists():
        return (False, False, [])

    name_re = re.compile(r"""name:\s*['"]([^'"]+)['"]""")
    feature_src = pages_file.read_text(encoding="utf-8")
    names = name_re.findall(feature_src)

    wired = False
    if aggregator.exists():
        agg_src = aggregator.read_text(encoding="utf-8")
        import_re = re.compile(
            r"import\s*\{\s*PAGES(?:\s+as\s+(\w+))?\s*\}\s*from\s*['\"]\./pages\."
            + re.escape(feature_slug)
            + r"\.js['\"]"
        )
        m = import_re.search(agg_src)
        if m:
            binding = m.group(1) or "PAGES"
            for line in agg_src.splitlines():
                stripped = line.strip()
                if stripped.startswith("//"):
                    continue
                if f"...{binding}" in line:
                    wired = True
                    break

    return (True, wired, names)


def _lighthouse_runtime_registry(feature_slug: str) -> tuple[int | None, list[str], str]:
    """**Runtime registry check.** Invoke `LH_FEATURE=<slug> npx playwright
    test --list` inside `tests/performance/lighthouse/` and parse the output
    to see what tests the spec actually discovers after import + filter.

    Returns (test_count_or_None, registered_test_names, reason_if_unavailable).

    `test_count_or_None == None` means the check could not run (e.g.,
    node_modules missing, network, OS-level error). Callers MUST treat that
    as "not blocking, but warn" — runtime check is best-effort; the artifact
    check (JSON sidecar) is the authoritative pass condition.

    `test_count_or_None == 0` is a definitive failure: even though the source
    files claim to be wired, the actual TypeScript module load + LH_FEATURE
    filter produced zero tests.
    """
    lh_dir = ROOT / "tests" / "performance" / "lighthouse"
    if not lh_dir.exists():
        return (None, [], "tests/performance/lighthouse dir not present")
    if not (lh_dir / "node_modules").exists():
        return (
            None,
            [],
            "tests/performance/lighthouse/node_modules missing — "
            "`cd tests/performance/lighthouse && npm install` to enable runtime registry check",
        )

    env = {**os.environ, "LH_FEATURE": feature_slug}
    try:
        proc = subprocess.run(
            ["npx", "playwright", "test", "--list"],
            cwd=str(lh_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        return (None, [], f"`npx playwright test --list` failed to run: {exc}")

    output = (proc.stdout or "") + (proc.stderr or "")
    if "No tests found" in output:
        return (0, [], "")
    # Test lines look like: "  [lighthouse-desktop] › specs/pages.spec.ts:73:3 › order-list — 3 runs"
    name_re = re.compile(r"›\s+(\S[^›\n]*?)\s+—\s+\d+\s+runs", re.M)
    names = [m.strip() for m in name_re.findall(output)]
    return (len(names), names, "")


def _lighthouse_artifact_check(expected_pages: list[str], max_age_hours: int = 24) -> tuple[Path | None, list[str], str]:
    """**Real artifact check.** Look for the machine-readable JSON sidecar
    that the lighthouse spec writes alongside each run
    (`tests/performance/lighthouse/reports/<ts>.json`). The sidecar is an
    array of `PageResult` records with `name` fields — direct proof that a
    real audit happened for each listed page.

    Returns (path_or_None, page_names_in_artifact, reason_if_missing).

    Pass condition: a `<ts>.json` file exists, mtime within max_age_hours,
    and its `name` set is a superset of `expected_pages`. Hand-written
    `## §Lighthouse` markdown sections without a real run cannot fake this.
    """
    reports_dir = ROOT / "tests" / "performance" / "lighthouse" / "reports"
    if not reports_dir.exists():
        return (None, [], "tests/performance/lighthouse/reports/ does not exist — lighthouse has never run")

    candidates = sorted(reports_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        return (None, [], "no JSON sidecar found in tests/performance/lighthouse/reports/ — lighthouse has not run, or run produced no artifact")

    import time as _time

    age_limit = max_age_hours * 3600
    for report in candidates:
        if _time.time() - report.stat().st_mtime > age_limit:
            continue
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, list):
            continue
        names = [r.get("name") for r in data if isinstance(r, dict) and isinstance(r.get("name"), str)]
        missing = [n for n in expected_pages if n not in names]
        if not missing:
            return (report, names, "")

    most_recent = candidates[0]
    age_h = (_time.time() - most_recent.stat().st_mtime) / 3600
    try:
        latest_names = [
            r.get("name")
            for r in (json.loads(most_recent.read_text(encoding="utf-8")) or [])
            if isinstance(r, dict)
        ]
    except (OSError, json.JSONDecodeError):
        latest_names = []
    return (
        None,
        [],
        f"most recent JSON artifact {most_recent.relative_to(ROOT)} "
        f"(age {age_h:.1f}h, limit {max_age_hours}h) covers pages {latest_names}, "
        f"missing expected {[n for n in expected_pages if n not in latest_names]}",
    )


def lighthouse_coverage_errors(state: dict[str, Any]) -> list[str]:
    """Close-gate check for lighthouse coverage (performance-monitoring.md §3.3 / §4).

    The gate has four progressively-stronger layers; each addresses a way the
    coverage signal can be faked:

      1. **File existence**: `pages.<feature>.ts` is on disk (or `LH_OPT_OUT`
         marker present in report). Trivial check, catches "no pages
         registered, no opt-out documented" oversight.

      2. **Source-level wiring** (`_lighthouse_feature_pages`): the feature
         file is imported AND spread into `pages.ts`'s ALL_PAGES. Catches
         the "built the file but forgot to wire it" mistake at design time.

      3. **Runtime registry** (`_lighthouse_runtime_registry`, subprocess):
         actually run `LH_FEATURE=<slug> npx playwright test --list` and
         confirm the filter yields ≥ 1 test. Source-level checks can be
         fooled by conditional imports, type errors, etc.; runtime cannot.
         Best-effort — if `npm install` not done, this layer can't run and
         we don't block on it.

      4. **Artifact** (`_lighthouse_artifact_check`): a machine-readable
         JSON sidecar in `tests/performance/lighthouse/reports/` < 24h old
         must list every page name from `pages.<feature>.ts`. This is THE
         authoritative proof that lighthouse actually ran with the filter;
         hand-written `## §Lighthouse` sections cannot fake the JSON shape.

      5. **Execution report marker**: result.md contains `## §Lighthouse`
         as a grep target for tooling + signal to reviewers. Cheap UX check.
    """
    feature_slug = state.get("feature") or ""
    if not feature_slug:
        return []

    execution_artifacts = [
        ROOT / value for value in state["nodes"].get("execution", {}).get("artifacts", [])
    ]
    report_artifacts = [
        ROOT / value for value in state["nodes"].get("report", {}).get("artifacts", [])
    ]

    def _scan(paths: list[Path], needle: str) -> bool:
        for p in paths:
            try:
                if needle in p.read_text(encoding="utf-8"):
                    return True
            except (OSError, UnicodeDecodeError):
                continue
        return False

    errors: list[str] = []

    # Layer 1: file existence + opt-out path
    file_exists, wired, page_names = _lighthouse_feature_pages(feature_slug)
    if not file_exists:
        if not _scan(report_artifacts + execution_artifacts, "LH_OPT_OUT"):
            errors.append(
                f"feature '{feature_slug}' has no pages.{feature_slug}.ts and no "
                f"`LH_OPT_OUT: <reason>` marker in execution/final report — register "
                f"at least one page or document the opt-out per performance-monitoring.md §3.3"
            )
        return errors

    # Layer 2: source-level wiring
    if not wired:
        errors.append(
            f"feature '{feature_slug}' has pages.{feature_slug}.ts but it is NOT "
            f"imported + spread into tests/performance/lighthouse/pages.ts's ALL_PAGES — "
            f"the LH_FEATURE filter would yield 0 pages. Add the import + "
            f"`...XX_PAGES` spread per performance-monitoring.md §3.1"
        )

    if not page_names:
        errors.append(
            f"feature '{feature_slug}' pages.{feature_slug}.ts declares 0 "
            f"`name: '<...>'` entries — file is empty or malformed"
        )

    # Layer 3: runtime registry (best-effort)
    if file_exists and wired:
        registry_count, registry_names, registry_why = _lighthouse_runtime_registry(feature_slug)
        if registry_count is None:
            # Can't run — don't block, but surface as warning context only when
            # the artifact check (layer 4) also can't verify.
            pass
        elif registry_count == 0:
            errors.append(
                f"feature '{feature_slug}' runtime registry check FAILED: "
                f"`LH_FEATURE={feature_slug} npx playwright test --list` returns 0 tests "
                f"even though source parse says wired. Suspect: empty PAGES export, "
                f"type error during module load, or spread under a comment. Inspect "
                f"with `cd tests/performance/lighthouse && LH_FEATURE={feature_slug} "
                f"npx playwright test --list`"
            )

    # Layer 4: artifact check (machine-readable JSON sidecar)
    if file_exists and wired and page_names:
        artifact, _found, why = _lighthouse_artifact_check(page_names)
        if artifact is None:
            errors.append(
                f"feature '{feature_slug}' lighthouse artifact check FAILED: {why}. "
                f"Run `cd tests/performance/lighthouse && LH_FEATURE={feature_slug} "
                f"npm run audit` to generate a real JSON sidecar; do NOT hand-write "
                f"the `## §Lighthouse` section"
            )

    # Layer 5: execution-report marker
    if not _scan(execution_artifacts, "§Lighthouse"):
        errors.append(
            f"feature '{feature_slug}' has pages.{feature_slug}.ts but the execution "
            f"report does not contain a `## §Lighthouse` section — add the section "
            f"per the template in 04-qa-execution-full.md"
        )

    return errors


def report_source_fingerprint(md_text: str) -> str:
    """sha256 over result.md normalized to exclude self-referential lines.

    MUST stay byte-identical to scripts/qa-html-report.py::source_fingerprint —
    the generator embeds this hash as <meta name="qa-source-sha256">, and
    CLOSE-GATE-12 recomputes it here to prove the HTML was generated from the
    CURRENT result.md (a stale same-named HTML cannot carry the right hash).
    The 可视化报告 (visual report) link line / uploaded URL / UPLOAD_BLOCKED marker are
    excluded because they are written back AFTER generation.
    """
    lines = [
        line for line in md_text.split("\n")
        if "-full-qa-report-" not in line
        and not re.search(r"https?://\S+", line)
        and "UPLOAD_BLOCKED" not in line
    ]
    return hashlib.sha256("\n".join(lines).rstrip().encode("utf-8")).hexdigest()


def html_report_errors(state: dict[str, Any]) -> list[str]:
    """[CLOSE-GATE-12] visual HTML report: generated + reconciled + uploaded.

    Authoritative contract: sub-skills/qa-execution/references/html-report.md.
    Three layers, each catching a distinct way the report deliverable can be
    silently incomplete:

      1. **existence**: a `<feature>-full-qa-report-*.html` sits beside the
         execution result.md (the generator's output-naming contract). Catches
         "wrote result.md, skipped the report".
      2. **reconciliation**: the HTML contains neither the generator-rendered
         orange `条数对账不一致` (count mismatch) warning nor a `无截图` (no screenshot) placeholder
         (`class="fd-noshot"`). Both strings are emitted ONLY by
         scripts/qa-html-report.py when the result.md detail tables do not
         reconcile with the execution counts / screenshots — hand-written
         result.md text cannot fake them away.
      3. **share link**: result.md carries a published report URL (matched by
         `QA_REPORT_URL_RE`, default any `https?://…*.html`), or an explicit
         `UPLOAD_BLOCKED:` marker when publishing is optional. Catches
         "generated locally, never published".

    Publishing is project-specific, so it is configuration, not vendor logic:
      QA_REPORT_UPLOAD=required|optional|off   (default: optional)
      QA_REPORT_URL_RE=<regex>                 (default: https?://\\S+\\.html)
    """
    artifacts = state_artifact_paths(state, "execution")
    result_mds = [p for p in artifacts if p.name == "result.md"]
    if not result_mds:
        return ["execution node has no result.md artifact; cannot verify the visual HTML report"]
    errors: list[str] = []
    result_md = result_mds[0]
    try:
        md_text = result_md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        md_text = ""

    # Bind the gate to the exact HTML that result.md links back to —
    # picking "any html in the dir" could validate a stale file from an
    # earlier regeneration.
    ref = re.search(r"([\w.-]+-full-qa-report-[\w.-]+\.html)", md_text)
    if not ref:
        errors.append(
            f"{rel_display(result_md)} does not link back a *-full-qa-report-*.html — "
            "generate the report and write the 可视化报告 (visual report) line"
        )
        report_path = None
    else:
        report_path = result_md.parent / ref.group(1)
    if report_path is not None:
        if not report_path.exists():
            errors.append(
                f"linked report {rel_display(report_path)} does not exist — "
                "regenerate with scripts/qa-html-report.py"
            )
        else:
            try:
                content = report_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                errors.append(f"cannot read {rel_display(report_path)}: {exc}")
                content = ""
            if "条数对账不一致" in content:
                errors.append(
                    f"{rel_display(report_path)} renders the 条数对账不一致 (count mismatch) warning — "
                    "failed/Skip rows are not aligned with the execution count; fill in result.md then regenerate"
                )
            if 'class="fd-noshot"' in content:
                errors.append(
                    f"{rel_display(report_path)} renders the 无截图 (no screenshot) placeholder — "
                    "no screenshot matched the failing rows; check what test-results kept and the Case ID naming"
                )
            # Content binding: the embedded fingerprint must match the
            # CURRENT result.md — a stale same-named HTML cannot pass.
            fp_m = re.search(r'name="qa-source-sha256" content="([0-9a-f]{64})"', content)
            if fp_m is None:
                errors.append(
                    f"{rel_display(report_path)} lacks qa-source-sha256 metadata — "
                    "regenerate with the current scripts/qa-html-report.py"
                )
            elif fp_m.group(1) != report_source_fingerprint(md_text):
                errors.append(
                    f"{rel_display(report_path)} qa-source-sha256 does not match the "
                    "current result.md — result.md changed after generation (or a "
                    "stale HTML was reused); regenerate the report"
                )
    upload_mode = os.environ.get("QA_REPORT_UPLOAD", "optional").strip().lower()
    url_re = os.environ.get("QA_REPORT_URL_RE", r"https?://\S+\.html")
    url_match = None if upload_mode == "off" else re.search(url_re, md_text)

    if upload_mode == "required" and url_match is None:
        errors.append(
            f"{rel_display(result_md)} lacks a published report URL "
            "(QA_REPORT_UPLOAD=required) — publish the HTML and write the link back"
        )
    elif upload_mode == "optional" and url_match is None and "UPLOAD_BLOCKED" not in md_text:
        errors.append(
            f"{rel_display(result_md)} has neither a published report URL nor an "
            "explicit `UPLOAD_BLOCKED: <reason>` marker — publish the HTML and write "
            "the link back, or record why publishing was skipped"
        )
    elif url_match is not None and ref is not None:
        # The uploaded link must be THIS report, not a leftover from an
        # earlier round — upload convention names the remote file identically
        # to the local artifact, so a filename mismatch means a stale URL.
        url_name = url_match.group(0).rsplit("/", 1)[-1]
        if url_name != ref.group(1):
            errors.append(
                f"published URL filename {url_name} does not match the linked "
                f"report {ref.group(1)} — stale link; republish this round's report "
                "and update the 可视化报告 (visual report) line"
            )
    return errors


PERF_TYPES = {"smoke", "load", "stress", "soak"}
PERF_METRIC_KEYS = ("p50_ms", "p95_ms", "p99_ms", "error_rate", "rps")


def performance_errors(state: dict[str, Any], manifest: dict[str, Any] | None) -> list[str]:
    """[CLOSE-GATE-14] Performance / capacity results.

    With no performance block in the manifest nothing triggers at all — load tests need a real environment and a time window, so they are off by default.
    Once declared, results are mandatory: one JSON per declared scenario, every metric present, within thresholds, verdict=pass,
    and a `## 性能结果` (performance results) section in the final report. An opt-out needs a stated reason.
    """
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return errors
    perf = manifest.get("performance")
    if perf is None:
        return errors
    if not isinstance(perf, dict):
        return ["[PERF-SCHEMA] performance must be an object"]

    if normalize_text(perf.get("status")) == "opt_out":
        if not normalize_text(perf.get("reason")):
            errors.append("[PERF-OPT-OUT] performance opt_out requires a reason")
        return errors

    scenarios = perf.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        return ["[PERF-SCHEMA] performance.scenarios must be a non-empty list (or status=opt_out with a reason)"]

    feature = state.get("feature") or ""
    perf_dir = ROOT / "tests" / "qa" / "reports" / feature / "perf"
    names: list[str] = []
    for idx, sc in enumerate(scenarios):
        if not isinstance(sc, dict):
            errors.append(f"[PERF-SCHEMA] scenarios[{idx}] must be an object")
            continue
        name = normalize_text(sc.get("name"))
        kind = normalize_text(sc.get("type"))
        script = normalize_text(sc.get("script"))
        thresholds = sc.get("thresholds") if isinstance(sc.get("thresholds"), dict) else {}
        label = name or f"scenarios[{idx}]"
        if not name:
            errors.append(f"[PERF-SCHEMA] {label}: name is required")
            continue
        if kind not in PERF_TYPES:
            errors.append(f"[PERF-SCHEMA] {label}: type must be one of {sorted(PERF_TYPES)}, got {kind or '-'}")
        if not script:
            errors.append(f"[PERF-SCHEMA] {label}: script is required")
        elif not (ROOT / script).exists():
            errors.append(f"[PERF-SCRIPT] {label}: script does not exist: {script}")
        names.append(name)

        result_path = perf_dir / f"{name}.json"
        if not result_path.exists():
            errors.append(
                f"[CLOSE-GATE-14] {label}: missing perf result {rel_display(result_path)}"
                f"(run k6 once and write the result to this path, or drop that scenario from performance.scenarios)"
            )
            continue
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"[CLOSE-GATE-14] {label}: result is not valid JSON ({exc})")
            continue
        for key in ("scenario", "type", "started_at", "environment", "duration_s", "vus"):
            if data.get(key) in (None, "", 0) and key != "vus":
                errors.append(f"[PERF-RESULT] {label}: missing `{key}`")
        if normalize_text(data.get("scenario")) != name:
            errors.append(f"[PERF-RESULT] {label}: result.scenario must be `{name}`")
        if normalize_text(data.get("type")) != kind:
            errors.append(f"[PERF-RESULT] {label}: result.type must be `{kind}`")

        metrics = data.get("metrics")
        if not isinstance(metrics, dict):
            errors.append(f"[PERF-RESULT] {label}: missing metrics object")
            continue
        missing = [k for k in PERF_METRIC_KEYS if not isinstance(metrics.get(k), (int, float))]
        if missing:
            errors.append(f"[PERF-RESULT] {label}: metrics missing numeric {', '.join(missing)}")
            continue

        p95 = metrics["p95_ms"]
        err_rate = metrics["error_rate"]
        rps = metrics["rps"]
        p95_limit = thresholds.get("p95_ms")
        err_limit = thresholds.get("error_rate")
        rps_min = thresholds.get("rps_min")
        if isinstance(p95_limit, (int, float)) and p95 > p95_limit:
            errors.append(f"[PERF-THRESHOLD] {label}: p95 {p95}ms exceeds {p95_limit}ms")
        if isinstance(err_limit, (int, float)) and err_rate > err_limit:
            errors.append(f"[PERF-THRESHOLD] {label}: error_rate {err_rate} exceeds {err_limit}")
        if isinstance(rps_min, (int, float)) and rps < rps_min:
            errors.append(f"[PERF-THRESHOLD] {label}: rps {rps} below {rps_min}")
        if normalize_text(data.get("verdict")) != "pass":
            errors.append(f"[PERF-RESULT] {label}: verdict must be `pass`, got `{data.get('verdict') or '-'}`")
        if isinstance(data.get("duration_s"), (int, float)) and data["duration_s"] < 5:
            errors.append(f"[PERF-RESULT] {label}: duration_s < 5s, a result that short is no evidence")

    # The final report must carry the performance numbers, so nothing is run but never seen
    report_artifacts = [ROOT / value for value in (state.get("nodes", {}).get("report", {}) or {}).get("artifacts", [])]
    report_text = ""
    for art in report_artifacts:
        try:
            report_text += art.read_text(encoding="utf-8")
        except OSError:
            continue
    if "## 性能结果" not in report_text and "## Performance results" not in report_text:
        errors.append("[PERF-REPORT] performance was declared, so the final report must contain a `## 性能结果` section (one line per scenario)")
    else:
        for name in names:
            if name not in report_text:
                errors.append(f"[PERF-REPORT] the report's performance section has no scenario `{name}`")
    return errors


def close_gate_errors(state: dict[str, Any], path: Path) -> list[str]:
    """Close-gate validation. Each emitted error is prefixed with a stable id
    ([CLOSE-GATE-01] … [CLOSE-GATE-12]) that maps 1:1 to the checklist in
    qa-skill/SKILL.md §hard constraints.
    """
    errors: list[str] = []

    # [CLOSE-GATE-01] current node must be report or done
    if state["current_node"] not in {"report", "done"}:
        errors.append(
            f"[CLOSE-GATE-01] current node must be report or done before close gate, got {state['current_node']}"
        )

    # [CLOSE-GATE-02] report node must be done
    if state["nodes"]["report"]["status"] != "done":
        errors.append("[CLOSE-GATE-02] report node must be completed before close gate")

    # [CLOSE-GATE-03] each required node must be done
    # A gap measured on 2026-08-20: the old checklist had neither gap-analysis nor test-points, while
    # INITIAL_NODES allowed starting straight at case-design -> **the whole test-points + obligation
    # mechanism could be bypassed completely and the case still closed**. They are in the list now; older workflows
    # without the key (built before that node existed) only warn, so existing ones are not cut off at once.
    for node in [
        "gap-analysis",
        "test-points",
        "case-design",
        "case-review-design",
        "execution-design",
        "case-review-execution",
        "automation",
        "execution",
        "report",
    ]:
        entry = state["nodes"].get(node)
        if entry is None:
            continue
        # Grace for old workflows: `test-points` was added later, and load_state fills it into existing
        # state (status=not_started). The test is later nodes done but this one never started —
        # which means the workflow predates that node rather than someone skipping it.
        if (node == "test-points" and entry.get("status") == "not_started"
                and state["nodes"].get("case-design", {}).get("status") == "done"):
            print("  ⚠ [CLOSE-GATE-03] this workflow predates the test-points node,"
                  " so it is not checked this time; new requirements always require it to be done")
            continue
        if entry.get("status") != "done":
            errors.append(f"[CLOSE-GATE-03] required node {node} is not done")

    # [CLOSE-GATE-04] manifest path must exist and parse
    # [CLOSE-GATE-05] manifest must pass validate_manifest (errors bubble up without id rewrite)
    manifest: dict[str, Any] | None = None
    manifest_ref = state.get("manifest_path")
    if not manifest_ref:
        errors.append("[CLOSE-GATE-04] manifest_path is missing")
    else:
        manifest_path = Path(manifest_ref)
        if not manifest_path.is_absolute():
            manifest_path = ROOT / manifest_ref
        manifest_path = manifest_path.resolve(strict=False)
        if not manifest_path.exists():
            errors.append(
                f"[CLOSE-GATE-04] manifest file does not exist: {rel_display(manifest_path)}"
            )
        else:
            try:
                manifest = load_structured_data(manifest_path)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"[CLOSE-GATE-04] {exc}")
            else:
                manifest_errors = validate_manifest(
                    manifest_path,
                    manifest,
                    require_automation_files=True,
                    additional_artifacts=state_artifact_paths(state, "automation"),
                )
                for err in manifest_errors:
                    # Preserve existing [Rx] / [HR-*] prefixes; otherwise tag with CLOSE-GATE-05.
                    if err.startswith("["):
                        errors.append(err)
                    else:
                        errors.append(f"[CLOSE-GATE-05] {err}")

    # [CLOSE-GATE-06] last execution profile must be full or release
    last_profile = normalize_text(state.get("last_execution_profile"))
    if last_profile not in {"full", "release"}:
        errors.append(
            "[CLOSE-GATE-06] close gate requires the last execution profile to be full or release"
        )

    # [CLOSE-GATE-07] final report artifact structure
    report_artifacts = [ROOT / value for value in state["nodes"]["report"]["artifacts"]]
    # [CLOSE-GATE-15] a declared browser / locale matrix has to be visible in the run itself
    for err in validate_run_matrix(manifest, report_artifacts):
        errors.append(f"[CLOSE-GATE-15] {err}")
    for err in validate_final_report(report_artifacts):
        errors.append(f"[CLOSE-GATE-07] {err}")

    # [CLOSE-GATE-13] the manual release checklist for the release profile
    if last_profile == "release":
        for err in validate_release_manual_checks(report_artifacts):
            errors.append(f"[CLOSE-GATE-13] {err}")

    # [CLOSE-GATE-08] execution report artifact structure
    execution_artifacts = [ROOT / value for value in state["nodes"]["execution"]["artifacts"]]
    for err in validate_execution_report(execution_artifacts):
        errors.append(f"[CLOSE-GATE-08] {err}")

    # [CLOSE-GATE-09] assertion-strength lint
    # Universal check, see .agents/skills/qa-skill/references/core/assertion-strength.md
    # Mode is governed by assertion-strength-config.yaml:
    #   warn-only — emit informational lines, never block (default)
    #   strict    — any new error vs baseline → block close-gate
    #   off       — skip entirely
    for err in assertion_strength_errors():
        errors.append(f"[CLOSE-GATE-09] {err}")

    # [CLOSE-GATE-10] HTTPRunner rt assertion lint
    # See .agents/skills/qa-skill/references/core/performance-monitoring.md §2/§5.
    # Every HTTPRunner step must carry an `${rt($response)}` validate or be
    # explicitly exempted via `# rt-exempt: <reason>`. Always strict — perf
    # monitoring is not opt-in.
    # Feature scope: measured on 2026-08-19, can-close <new feature> was blocked by demo-a's
    # legacy violations (including placeholder files calling themselves planned) — debt unrelated to this requirement must not block someone else's close.
    if runner_registry.has_check(RUNNERS, "httprunner-rt"):
        for err in httprunner_rt_lint_errors(state.get("feature")):
            errors.append(f"[CLOSE-GATE-10] {err}")

    # [CLOSE-GATE-11] Lighthouse perf coverage in execution report
    # See .agents/skills/qa-skill/references/core/performance-monitoring.md §3/§4.
    # If the feature has a registered pages.<feature>.ts the execution report
    # must contain a §Lighthouse performance monitoring section; if not, an explicit
    # LH_OPT_OUT marker with a reason must be present.
    for err in lighthouse_coverage_errors(state):
        errors.append(f"[CLOSE-GATE-11] {err}")

    # [CLOSE-GATE-12] visual HTML report: generated + reconciled + uploaded
    # Authoritative contract: sub-skills/qa-execution/references/html-report.md §6.
    for err in html_report_errors(state):
        errors.append(f"[CLOSE-GATE-12] {err}")

    # [CLOSE-GATE-14] Performance results: only triggered when the manifest declares performance, see docs/PERFORMANCE.md
    for err in performance_errors(state, locals().get("manifest")):
        errors.append(err if err.startswith("[") and not err.startswith("[CLOSE-GATE") else err)

    return errors


def status_lines(state: dict[str, Any], path: Path) -> list[str]:
    next_value = next_valid_action(state)
    close_errors = close_gate_errors(state, path) if state["nodes"]["report"]["status"] == "done" else ["pending"]
    manifest_ref = state.get("manifest_path") or "-"
    lines = [
        f"Feature: {state['feature']}",
        f"Workflow file: {rel_display(path)}",
        f"Current: {state['current_node']}",
        f"Next: {next_value}",
        f"Default profile: {state.get('default_profile', 'full')}",
        f"Last execution profile: {state.get('last_execution_profile') or '-'}",
        f"Manifest: {manifest_ref}",
        f"Close gate: {'pass' if not close_errors else 'pending' if close_errors == ['pending'] else 'blocked'}",
        "",
        "Nodes:",
    ]
    for node in STATE_NODES:
        if node == "done":
            continue
        record = state["nodes"][node]
        line = f"- {node}: {record['status']}"
        if record.get("decision"):
            line += f" ({record['decision']})"
        if record.get("profile"):
            line += f" [{record['profile']}]"
        if record.get("author"):
            line += f" by={record['author']}"
        if record.get("reviewer"):
            line += f" rev={record['reviewer']}"
        lines.append(line)
    return lines


def next_valid_action(state: dict[str, Any]) -> str:
    current = state["current_node"]
    if current == "done":
        return "done"
    if current == "report" and state["nodes"]["report"]["status"] == "done":
        return "can-close"
    if current in REVIEW_NODES and state["nodes"][current]["status"] == "blocked":
        decision = state["nodes"][current].get("decision")
        if decision == "Blocked":
            return "clear blocker and rerun review"
    return NEXT_NODE.get(current, "unknown")


def do_enter(args: argparse.Namespace) -> None:
    feature = args.feature
    node = args.node
    if node not in STATE_NODES:
        fail(f"Feature: {feature}\nNode: {node}", ["unknown node"], ["use `scripts/qa.sh help` to inspect supported nodes"])
    env_preflight(node)

    path = workflow_path(feature)
    state = load_state(path)
    if state is None:
        if node not in INITIAL_NODES:
            fail(
                f"Feature: {feature}\nNode: {node}",
                ["no workflow state exists yet", "new workflows can only start from gap-analysis or case-design"],
                ["run `scripts/qa.sh enter <feature> gap-analysis` or `scripts/qa.sh enter <feature> case-design`"],
            )
        state = make_state(feature)
        apply_scope(state, args.frontend, args.backend)
        ensure_node_in_progress(state, node)
        save_state(path, state)
        succeed("PASS: node entered", status_lines(state, path))

    apply_scope(state, args.frontend, args.backend)

    current = state["current_node"]
    if current == "done":
        fail(
            f"Feature: {feature}",
            ["workflow is already done"],
            ["run `scripts/qa.sh can-close <feature>` to verify the final close gate state"],
        )
    if current == "development" and node == "execution-design":
        ensure_node_in_progress(state, node)
        save_state(path, state)
        succeed("PASS: node entered", status_lines(state, path))
    # Re-run channel: execution / report naturally run several rounds (a quick pass first, then a full one;
    # or one more round after fixing defects). Measured on 2026-08-20 -- once execution finished with quick,
    # `enter execution` was refused and there was no other path, **the only way was deleting the workflow and replaying it**,
    # which loses the whole audit trail. That is a gap, not the intent.
    # Allow re-entering a done execution/report and archiving the previous round into rounds.
    RERUNNABLE = {"execution", "report"}
    entry = state["nodes"].get(node) or {}
    if current != node and node in RERUNNABLE and entry.get("status") == "done":
        entry.setdefault("rounds", []).append({
            "completed_at": entry.get("completed_at"),
            "artifacts": entry.get("artifacts"),
            "profile": state.get("last_execution_profile"),
            "decision": entry.get("decision"),
        })
        state["current_node"] = node
        for later in STATE_NODES[STATE_NODES.index(node) + 1:]:
            if state["nodes"].get(later, {}).get("status") == "done":
                state["nodes"][later]["status"] = "not_started"
        print(f"  ⚠ re-entering {node} (round {len(entry['rounds']) + 1}) — the previous round is archived in rounds,"
              f" and the nodes after it are reset to not_started")
        ensure_node_in_progress(state, node)
        save_state(path, state)
        succeed("PASS: node re-entered", status_lines(state, path))
    if current != node:
        fail(
            f"Feature: {feature}",
            [f"current node is {current}", f"requested node is {node}"],
            ["run `scripts/qa.sh status <feature>` before entering another node"],
        )
    ensure_node_in_progress(state, node)
    save_state(path, state)

    # Non-blocking format precheck for case-design
    if node == "case-design":
        format_warnings = precheck_case_design_format(feature)
        if format_warnings:
            lines = status_lines(state, path)
            lines.append("")
            lines.append("Format warnings (non-blocking):")
            for w in format_warnings:
                lines.append(f"  - {w}")
            lines.append("")
            lines.append("Fix these before running `scripts/qa.sh complete`.")
            succeed("PASS: node entered (with warnings)", lines)

    succeed("PASS: node entered", status_lines(state, path))


def _generate_cases_review_html(feature: str) -> None:
    """After case-design completes, generate a merged HTML case sheet for human review.

    Runs scripts/gen-cases-report.py <feature> (best effort) and surfaces the HTML path, so that
    generating or updating functional cases always leaves a reviewable HTML artifact.
    A failure (missing python, missing script) only warns and never blocks the gate.
    """
    gen = engine_file("scripts", "gen-cases-report.py")
    if not gen.exists():
        return
    html_rel = f"tests/qa/reports/{feature}/{feature}-cases-review.html"
    md_rel = f"tests/qa/reports/{feature}/ALL-CASES.md"
    print("--- case HTML review (for human review) ---")
    try:
        proc = subprocess.run(
            [sys.executable, engine_script("gen-cases-report.py"), feature],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode == 0 and (REPO_ROOT / html_rel).exists():
            print(f"  generated: {html_rel}")
            print(f"  merged MD: {md_rel}")
            print(f"  open: open {html_rel}")
        else:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()
            print(f"  [warn] generation failed, run it manually: python3 scripts/gen-cases-report.py {feature}")
            if tail:
                print("  " + tail[-1])
    except Exception:
        print(f"  [warn] could not generate it automatically, run it manually: python3 scripts/gen-cases-report.py {feature}")


def baseline_spec_path(feature):
    return REPO_ROOT / "tests" / "qa" / "functional" / feature / "00-baseline-probes.yaml"


def baseline_snapshot_path(feature, label):
    return REPO_ROOT / "tests" / "qa" / "reports" / feature / "baselines" / f"{label}.json"


def baseline_before_errors(feature: str) -> list[str]:
    """development gate: a `before` behavior snapshot is required before development starts, otherwise there is nothing to diff.

    Conclusion from the 2026-08-19 review: the root cause of missed coverage is that the set of things to test
    cannot be enumerated -- enumerating case types always misses one shape nobody thought of. The only mechanism
    that also works on unknown shapes is a diff, and a diff needs a baseline **before** development; miss that
    """
    if not baseline_spec_path(feature).exists():
        return [
            f"missing the behavior-snapshot probe declaration: tests/qa/functional/{feature}/00-baseline-probes.yaml",
            "  a diff is the only backstop that also works on behaviors nobody thought of; without it regression can only list cases (incomplete)",
        ]
    snap = baseline_snapshot_path(feature, "before")
    if not snap.exists():
        return [
            f"missing the pre-development behavior snapshot: {snap.relative_to(REPO_ROOT)}",
            f"  run first: python3 scripts/baseline.py capture {feature} --label before --include-mutating",
            "  a snapshot taken after development starts is not a baseline, and missing this point in time cannot be fixed later",
        ]
    return []


def baseline_diff_errors(feature: str) -> list[str]:
    """execution gate: the unexpected before -> after behavior diff must be zero.

    \"What the requirement did not ask to change must not change\". Expected changes go on the
    expected_changes allowlist in 00-baseline-probes.yaml; everything else BLOCKs.
    """
    if not baseline_spec_path(feature).exists():
        return []
    for label in ("before", "after"):
        if not baseline_snapshot_path(feature, label).exists():
            return [
                f"missing the `{label}` behavior snapshot, so no diff regression is possible",
                f"  run: python3 scripts/baseline.py capture {feature} --label {label} --include-mutating",
            ]
    out_rel = f"tests/qa/reports/{feature}/baseline-diff.md"
    proc = subprocess.run(
        [sys.executable, engine_script("baseline.py"), "diff", feature,
         "--from", "before", "--to", "after", "--out", out_rel],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=300,
    )
    stdout = proc.stdout or ""
    print("--- behavior diff ---")
    for line in stdout.strip().splitlines()[:6]:
        print("  " + line)
    print(f"  report: {out_rel}")
    if proc.returncode == 0:
        return []
    unexpected = [l.strip() for l in stdout.splitlines() if "→" in l]
    return [
        "unexpected behavior changes exist (the requirement did not ask for them, but they happened) — either fix them or add them to the expected_changes allowlist with a reason:",
        f"  details: {out_rel}",
    ]


def qa_gate_paths_errors(artifacts: list[Path]) -> list[str]:
    """Path-level backstop for G1/G2: when the feature has no functional directory yet, check the documents submitted this round directly.

    Measured end to end on 2026-08-19: for a brand-new requirement the functional directory does not exist at
    gap-analysis, the audit-all domain list omits it -> the old implementation returned [] on `row is None`
    -> the gate shut itself off exactly when it was needed most (measured: no clause id plus a TBD risk section passed).
    """
    rels = [str(p.relative_to(REPO_ROOT)) for p in artifacts
            if p.exists() and p.suffix == ".md" and str(p).startswith(str(REPO_ROOT))]
    if not rels:
        return ["gap-analysis submitted no .md artifact, so G1/G2 have nothing to read — passing with no artifact is not allowed"]
    code = (
        "import json,importlib.util as u;"
        "s=u.spec_from_file_location('g','scripts/qa-gates.py');m=u.module_from_spec(s);s.loader.exec_module(m);"
        f"print(json.dumps(m.g1_g2_for_paths({rels!r}),ensure_ascii=False,default=str))"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT),
                          capture_output=True, text=True, timeout=180)
    try:
        r = json.loads(proc.stdout)
    except Exception:
        return [f"the G1/G2 path-level check could not run: {(proc.stderr or '').strip().splitlines()[-1:] or 'unknown'}"]
    print(f"--- G1/G2 (path-level check, the feature has no functional directory yet) --- "
          f"clauses {len(r['declared'])} / sections checked {r['checked_sections']}")
    for w in r.get("warns") or []:
        print(f"  ⚠ {w}")
    errs = list(r.get("errors") or [])
    if errs:
        errs.insert(0, "the generic flow gates G1/G2 failed (path-level check):")
    return errs


def qa_gate_errors(feature: str, phase: str, artifacts: list[Path] | None = None) -> list[str]:
    """Generic flow gates G1/G2 (feature-agnostic, no new declaration file).

    2026-08-19 flow audit: every previous validator only checked \"does the document carry this heading\",
    none of them looked at content — so writing \"none\" under \"risks and uncovered areas\" passed, and the whole flow was blind to missed coverage.
      G1: requirement clause ids must be referenced by cases (at gap-analysis it only checks that clause ids exist)
      G2: protected sections may not hold only a placeholder
    """
    script = engine_file("scripts", "qa-gates.py")
    if not script.exists():
        return []
    proc = subprocess.run(
        [sys.executable, engine_script("qa-gates.py"), "audit-all", "--json"],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=180,
    )
    try:
        rows = json.loads(proc.stdout)
    except Exception:
        return [f"qa-gates could not run: {(proc.stderr or proc.stdout or '').strip().splitlines()[-1:] or 'unknown'}"]
    row = next((r for r in rows if r.get("domain") == feature), None)
    if row is None:
        # Never skip silently: degrade to a path-level check over this round's artifacts
        return qa_gate_paths_errors(artifacts or [])
    errs: list[str] = []
    if phase == "gap-analysis":
        # At this stage only the presence of clause ids matters, since cases are not written yet
        if not row.get("declared"):
            errs.append("the requirement documents declare no clause ids (AC-n / US-n / FLOW-x) — "
                        "coverage cannot be computed and missed coverage stays invisible; assigning clause ids is gap-analysis's own job")
    else:
        errs.extend(row.get("errors") or [])
    errs.extend((row.get("g2") or {}).get("errors") or [])
    if errs:
        errs.insert(0, "the generic flow gates G1/G2 failed (see python3 scripts/qa-gates.py audit-all):")
    return errs


def qa_gate_g3_g4_errors(feature: str, artifacts: list[Path], phase: str,
                         profile: str | None = None) -> list[str]:
    """G3 per-case verdict plus evidence / G4 numeric consistency — errors only for **the report submitted this round**.

    A historical report is a snapshot of that moment (measured: a report claiming 83 on 08/04 was right then),
    and judging it against today's SoT would blame the wrong person, so audit-all only warns over history while this check errors.
    """
    script = engine_file("scripts", "qa-gates.py")
    if not script.exists():
        return []
    rels = [str(p.relative_to(REPO_ROOT)) for p in artifacts
            if p.exists() and p.suffix == ".md" and str(p).startswith(str(REPO_ROOT))]
    if not rels:
        return []
    code = (
        f"import json,sys;sys.path.insert(0,{str(script.parent)!r});"
        "import importlib.util as u;"
        f"s=u.spec_from_file_location('g',{str(script)!r});m=u.module_from_spec(s);s.loader.exec_module(m);"
        f"r3=m.g3({feature!r},{rels!r},{profile!r});r4=m.g4({feature!r},{rels!r});"
        f"r6=m.g6({feature!r},{rels!r});"
        "print(json.dumps({'g3':r3,'g4':r4,'g6':r6},ensure_ascii=False,default=str))"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT),
                          capture_output=True, text=True, timeout=180)
    try:
        data = json.loads(proc.stdout)
    except Exception:
        return [f"G3/G4 could not run: {(proc.stderr or '').strip().splitlines()[-1:] or 'unknown'}"]
    r3, r4, r6 = data["g3"], data["g4"], data.get("g6") or {}
    print(f"--- G3 per-case verdicts --- SoT {r3['sot']} / judged in this report {r3['judged']}"
          + (f", breakdown {r3['verdicts']}" if r3.get("verdicts") else ""))
    print(f"--- G4 numeric consistency --- {r4['claims_checked']} case-total claim(s) checked")
    if r6.get("need"):
        print(f"--- G6 interface evidence --- interface-layer cases with a verdict {r6['need']} / with an asserted payload "
              f"{r6['with_evidence']}")
    errs = (list(r3.get("errors") or []) + list(r4.get("errors") or [])
            + list(r6.get("errors") or []))
    for w in (r3.get("warns") or []) + (r4.get("warns") or []) + (r6.get("warns") or []):
        print(f"  ⚠ {w}")
    if errs:
        errs.insert(0, f"the generic flow gates G3/G4/G6 failed ({phase}):")
    return errs


def automation_coverage_errors(feature: str) -> list[str]:
    """G5: a case marked Playwright / HTTPRunner must really be referenced by a script, and must not be a homogeneous hollow shell."""
    script = engine_file("scripts", "qa-gates.py")
    if not script.exists():
        return []
    code = (
        f"import json,sys,importlib.util as u;sys.path.insert(0,{str(script.parent)!r});"
        f"s=u.spec_from_file_location('g',{str(script)!r});m=u.module_from_spec(s);s.loader.exec_module(m);"
        f"print(json.dumps(m.g5({feature!r}),ensure_ascii=False,default=str))"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT),
                          capture_output=True, text=True, timeout=180)
    try:
        r = json.loads(proc.stdout)
    except Exception:
        return [f"G5 could not run: {(proc.stderr or '').strip().splitlines()[-1:] or 'unknown'}"]
    if not r.get("needs"):
        return []
    print(f"--- G5 automation coverage --- needs automation {r['needs']} / covered by scripts {r['covered']}"
          + (f" / excluded as homogeneous stubs {r['stub_cases']}" if r.get("stub_cases") else "")
          + (f" / waived {r['waived']}" if r.get("waived") else ""))
    for w in r.get("warns") or []:
        print(f"  ⚠ {w}")
    errs = list(r.get("errors") or [])
    if errs:
        errs.insert(0, "the generic flow gate G5 failed (automation):")
    return errs


def negative_control_errors(feature: str) -> list[str]:
    """Layer 4: red-light proof. An assertion must be shown to go red when the behavior breaks, and for the right reason.

    The first three layers (assertion strength / homogeneous stubs / [F-MATRIX] field paths) only prove the assertion
    **formally** points at the right place, not that it **really goes red**. Measured live on 2026-08-20: TC-D-002 failed
    on its first run, but for the wrong reason (an async / field mismatch unrelated to the behavior under test) — only reading the diff revealed it.
    Had it happened to pass, that assert defect would have shipped with a green light.
    """
    script = engine_file("scripts", "negative-control.py")
    if not script.exists():
        return []
    proc = subprocess.run(
        [sys.executable, engine_script("negative-control.py"), "check", feature, "--json"],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120,
    )
    try:
        r = json.loads(proc.stdout)
    except Exception:
        return []
    if not r.get("required"):
        return []
    print(f"--- red-light proof --- needs proof {r['required']} / proven {r['proven']}"
          + (f" / inside the legacy baseline {len(r['grandfathered'])}" if r.get("grandfathered") else ""))
    for w in r.get("warns") or []:
        print(f"  ⚠ {w}")
    return list(r.get("errors") or [])


def cases_report_freshness_errors(feature: str) -> list[str]:
    """report gate: the case total in the merged artifact and meta document must match the SoT (gen-cases-report --check).

    Difference from _generate_cases_review_html: that one generates at case-design completion (best effort, warning only);
    this one validates when report closes (blocking). If the SoT changed afterwards without regenerating, the case total
    in the report fights the SoT — exactly the 83 vs 85 trap from the 2026-08-13 demo-b review.
    """
    gen = engine_file("scripts", "gen-cases-report.py")
    base = REPO_ROOT / "tests" / "qa" / "functional" / feature
    if not gen.exists() or not base.is_dir():
        return []  # this feature has no functional case tree (API or performance only), skip
    try:
        proc = subprocess.run(
            [sys.executable, engine_script("gen-cases-report.py"), feature, "--check"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
    except Exception as exc:
        return [f"the case-artifact consistency check could not run: {exc}"]
    if proc.returncode == 0:
        return []
    stale = [
        line.strip().replace("[STALE] ", "")
        for line in (proc.stdout or "").splitlines()
        if "[STALE]" in line
    ]
    if not stale:
        stale = [(proc.stderr or proc.stdout or "gen-cases-report --check failed").strip().splitlines()[-1]]
    return [
        "case artifacts lag behind the SoT (they must be regenerated before report):"
        + "".join(f"\n    - {s}" for s in stale)
        + f"\n    fix: python3 scripts/gen-cases-report.py {feature}"
    ]


def test_points_path(feature: str):
    return REPO_ROOT / "tests" / "qa" / "functional" / feature / "00-test-points.yaml"


def validate_test_points(feature: str) -> list[str]:
    """test-points gate: the model must exist and must be able to derive obligations."""
    mp = test_points_path(feature)
    if not mp.exists():
        return [
            f"missing test-points: {mp.relative_to(REPO_ROOT)}",
            "  the test points file is the only mechanical source of what to test; without it coverage is declared by hand and missed coverage stays invisible",
        ]
    proc = subprocess.run(
        [sys.executable, engine_script("derive-obligations.py"), feature, "--json"],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120,
    )
    if proc.returncode not in (0, 1):
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        return [f"test-points could not derive obligations: {tail[-1] if tail else 'unknown error'}"]
    try:
        data = json.loads(proc.stdout)
    except Exception:
        return ["the derive-obligations output cannot be parsed"]
    if not data.get("total"):
        return ["test-points derived 0 obligations — the model describes no behavior element"]
    print(f"--- test-points --- derived {data['total']} obligation(s)")
    return []


def obligation_coverage_errors(feature: str) -> list[str]:
    """case-design gate: every obligation must be covered or waived, uncovered ones do not pass.

    This is the core gate against missed coverage. From the 2026-08-17 review: cases used to be listed from
    human understanding, and lint could only check the form of written cases, never what should have been written —
    so the flow missed, in a row, the exclusive_enum transition edges (after a Specific->All switch no other status
    could be triggered), number_input boundaries (zero coverage on the pending threshold), invariants, and capacity
    """
    if not test_points_path(feature).exists():
        # No more returning empty silently: the test-points node does gate itself, but it is **not on the close checklist**
        # (added on 2026-08-20), and a workflow starting at case-design never passes that node.
        # Passing silently = the whole obligation mechanism can be bypassed. Say it out loud here.
        return [f"missing test-points: {test_points_path(feature).relative_to(REPO_ROOT)}",
                "  without a test points file there is no mechanical source of what to test, so obligation coverage cannot be computed;"
                " write it and re-run, or go through the test-points node first"]
    out_rel = f"tests/qa/reports/{feature}/coverage-obligations.md"
    proc = subprocess.run(
        [sys.executable, engine_script("derive-obligations.py"), feature, "--json", "--out", out_rel],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120,
    )
    try:
        data = json.loads(proc.stdout)
    except Exception:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        return [f"the coverage reconciliation could not run: {tail[-1] if tail else 'unknown error'}"]
    total, cov = data.get("total", 0), data.get("covered", 0)
    unc = [r for r in data.get("results", []) if r["state"] == "uncovered"]
    print(f"--- obligation coverage --- {cov}/{total} covered, {data.get('waived',0)} waived, {len(unc)} uncovered")
    print(f"  report: {out_rel}")
    if not unc:
        return []
    lines = [f"{len(unc)} obligation(s) uncovered (add cases, or waive them explicitly in the test-points waivers):"]
    for r in unc[:15]:
        lines.append(f"  - [{r['kind']}] {r['id']} — {r['desc']}")
    if len(unc) > 15:
        lines.append(f"  - … {len(unc)-15} more, see {out_rel}")
    return lines


def case_design_lint_structural_errors(feature: str) -> list[str]:
    """C1 (scenario type validity) must block — it is the precondition for other rules to decide anything.

    A cascading silent failure measured end to end on 2026-08-19: when the scenario type was written as \"boundary value\"
    (C1 judged it illegal but only warned), C10 \"an input control needs a boundary scenario plus a business error\" stopped
    working — it compares the string `scenario === 'boundary scenario'`, illegal values never match, and it reported a misleading
    \"missing boundary-scenario cases\". A structural rule that does not block -> the coverage rule depending on it fails silently,
    which is the very mechanism by which missed coverage becomes invisible. Only C1 blocks; the rest stay warn-only, so existing domains are not cut off at once.
    """
    func_dir = REPO_ROOT / "tests" / "qa" / "functional" / feature
    if not func_dir.exists():
        return []
    md_files = [str(p) for p in sorted(func_dir.rglob("*.md")) if not p.name.startswith("00-")]
    if not md_files:
        return []
    try:
        proc = subprocess.run(
            ["npx", "tsx", engine_script("lint-case-design.ts"), "--files", ",".join(md_files), "--json"],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120,
        )
        data = json.loads(proc.stdout or "{}")
    except Exception:
        return []   # when the lint is unavailable do not block (same as the warn-only version)
    c1 = [f for f in data.get("findings", []) if f.get("rule") == "C1"]
    if not c1:
        return []
    errs = ["illegal case scenario type (C1) — it makes the C10 input-control coverage decision fail silently, fix it first:"]
    for f in c1[:10]:
        errs.append(f"  {f.get('file')}:{f.get('line')} ({f.get('caseId')}) {f.get('msg')}")
    if len(c1) > 10:
        errs.append(f"  … {len(c1)-10} more")
    return errs


def _run_case_design_lint_warn_only(feature: str) -> None:
    """Informational case-design mechanical lint (warn-only; never blocks the gate).

    Runs scripts/lint-case-design.ts over the feature's functional markdown and
    prints a summary. Any failure (missing tsx/node, timeout, etc.) is swallowed
    so the case-review-design gate is never broken by the lint being unavailable.
    Enforces the mechanical half of qa-design-review (§2B / §2B.3 / §4.4 / format);
    semantic review stays manual.
    """
    func_dir = REPO_ROOT / "tests" / "qa" / "functional" / feature
    if not func_dir.exists():
        return
    md_files = [str(p) for p in sorted(func_dir.rglob("*.md")) if not p.name.startswith("00-")]
    if not md_files:
        return
    try:
        proc = subprocess.run(
            ["npx", "tsx", engine_script("lint-case-design.ts"), "--files", ",".join(md_files), "--json"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        data = json.loads(proc.stdout or "{}")
        errs = data.get("errors", 0)
        warns = data.get("warns", 0)
        print("--- case-design mechanical lint (warn-only · §2B/§2B.3/§4.4/format) ---")
        print(f"  {data.get('files', 0)} file(s): {errs} error(s) + {warns} warn(s)")
        # rule breakdown (concise — avoid dumping every finding)
        by_rule: dict[str, int] = {}
        for f in data.get("findings", []):
            by_rule[f.get("rule", "?")] = by_rule.get(f.get("rule", "?"), 0) + 1
        if by_rule:
            print("  by rule: " + ", ".join(f"{k}={v}" for k, v in sorted(by_rule.items())))
        if errs:
            print("  full list: npx tsx scripts/lint-case-design.ts --files <md> (warn-only, does not block this review)")
    except Exception:
        # lint unavailable (no tsx/node) or errored — skip silently; gate never broken
        pass


def _changed_spec_yaml_files() -> list[str]:
    """The Playwright specs and HTTPRunner yamls this branch changed relative to the integration baseline (dev/master).

    A merge-base diff gives the changes this branch introduced (committed plus working tree); only specs/yamls are kept,
    `_`-prefixed scratch files are skipped. Returning [] means git/base is unavailable — callers then skip rather than scan the whole repo.
    So the fidelity lint's review signal only covers files changed here and does not mix in unrelated old problems.
    """
    base = None
    for cand in [os.environ.get("QA_LINT_BASE"), "origin/dev", "dev", "origin/master", "master"]:
        if not cand:
            continue
        try:
            subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", cand],
                cwd=str(REPO_ROOT), capture_output=True, check=True, timeout=15,
            )
            base = cand
            break
        except Exception:
            continue
    if not base:
        return []
    try:
        mb = subprocess.run(
            ["git", "merge-base", base, "HEAD"],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=15,
        )
        ref = mb.stdout.strip() or base
        out = subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=d", ref],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=20,
        )
    except Exception:
        return []
    keep: list[str] = []
    for f in (line.strip() for line in out.stdout.splitlines()):
        if not f or os.path.basename(f).startswith("_"):
            continue
        is_spec = f.endswith(".spec.ts") and f.startswith("tests/e2e/specs/")
        is_yaml = f.endswith((".yaml", ".yml")) and f.startswith("tests/integration/")
        if (is_spec or is_yaml) and (REPO_ROOT / f).exists():
            keep.append(f)
    return keep


def _run_spec_fidelity_lint_warn_only(feature: str) -> None:
    """Informational spec/yaml fidelity lint (warn-only; never blocks the gate).

    Runs scripts/lint-spec-fidelity.ts over the **files changed on this branch**
    (Playwright specs + HTTPRunner yamls) and prints a summary. Mechanizes the §4A
    handoff anti-drift gates so "green ≠ covered" and the multi-copy / ambiguous-key
    drifts are surfaced at automation review:
      S1 hollow stub · S2 fuzzy-key navigation · S3 spec hardcodes instance values · S4 inline-skip counted explicitly · Y1 single source for yaml.
    Scoped to changed files (not a full-repo scan) so unrelated pre-existing findings
    don't pollute the review signal. Any failure (missing tsx/node, timeout) is
    swallowed so the gate is never broken.
    """
    if not runner_registry.has_check(RUNNERS, "playwright-spec-lints"):
        return
    changed = _changed_spec_yaml_files()
    if not changed:
        print("--- spec/yaml fidelity lint (warn-only · S1/S2/S3·Y1/S4) ---")
        print("  skipped: no spec/yaml changed by this branch (avoids scanning the whole repo and mixing in unrelated old problems)")
        return
    try:
        proc = subprocess.run(
            ["npx", "tsx", engine_script("lint-spec-fidelity.ts"), "--files", ",".join(changed), "--json"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        data = json.loads(proc.stdout or "{}")
        errs = data.get("errors", 0)
        warns = data.get("warns", 0)
        print("--- spec/yaml fidelity lint (warn-only · this branch's changed files only · S1 hollow stub / S2 navigation keys / S3·Y1 single source / S4 inline-skip) ---")
        print(f"  {data.get('files', 0)} changed file(s): {errs} error(s) + {warns} warn(s)")
        by_rule: dict[str, int] = {}
        for f in data.get("findings", []):
            by_rule[f.get("rule", "?")] = by_rule.get(f.get("rule", "?"), 0) + 1
        if by_rule:
            print("  by rule: " + ", ".join(f"{k}={v}" for k, v in sorted(by_rule.items())))
        if errs:
            print("  S1 hollow stub = error: it runs green without asserting an AC; add real assertions or annotate. Full list: npx tsx scripts/lint-spec-fidelity.ts --files <changed file> (warn-only, does not block this review)")
    except Exception:
        pass


def do_complete(args: argparse.Namespace) -> None:
    feature = args.feature
    node = args.node
    env_preflight(node)
    if node not in COMPLETABLE_NODES:
        fail(
            f"Feature: {feature}\nNode: {node}",
            [f"node `{node}` cannot be completed through scripts/qa.sh"],
            ["complete the surrounding workflow node instead"],
        )
    path = workflow_path(feature)
    state = load_state(path)
    if state is None:
        fail(
            f"Feature: {feature}",
            ["no workflow state exists yet"],
            ["run `scripts/qa.sh enter <feature> <node>` first"],
        )
    apply_scope(state, args.frontend, args.backend)

    # Author and reviewer identity must be traceable: the review node uses it to decide whether the reviewer changed.
    # case-design / execution-design are the two reviewed nodes, and a missing author becomes a dead end at review,
    # so it is blocked when the node completes rather than asking people to come back and fill it in later.
    global CURRENT_AUTHOR, CURRENT_REVIEWER
    CURRENT_AUTHOR = normalize_text(getattr(args, "author", None)) or normalize_text(
        os.environ.get("QA_AUTHOR")
    )
    CURRENT_REVIEWER = normalize_text(getattr(args, "reviewer", None)) or None
    if node in AUTHOR_REQUIRED_NODES and not CURRENT_AUTHOR:
        fail(
            f"Feature: {feature}\nNode: {node}",
            [
                f"node {node} must declare its author: --author <your id>, or export QA_AUTHOR",
                "reason: the review node right after it relies on the author to tell whether the same person reviewed their own work; unrecorded here, it cannot be proven later",
            ],
            ["scripts/qa.sh complete <feature> <node> --author <id> ..."],
        )

    current = state["current_node"]
    if current != node:
        fail(
            f"Feature: {feature}",
            [f"current node is {current}", f"completed node is {node}"],
            ["only the current node can be completed"],
        )

    artifacts = absolute_paths(args.artifact or [])
    artifact_display = record_artifacts_display(artifacts)

    if node == "gap-analysis":
        errors = validate_gap_analysis(artifacts)
        errors.extend(qa_gate_errors(feature, "gap-analysis", artifacts))
        if errors:
            fail(f"Feature: {feature}\nNode: {node}", errors, ["update the gap-analysis document and rerun complete"])
        complete_node_record(state, node, artifacts=artifact_display)
        ensure_node_in_progress(state, NEXT_NODE[node])
        save_state(path, state)
        succeed("PASS: node completed", status_lines(state, path))

    if node == "test-points":
        errors = validate_test_points(feature)
        if errors:
            fail(f"Feature: {feature}\nNode: {node}", errors,
                 ["write tests/qa/functional/<feature>/00-test-points.yaml, then re-run complete"])
        complete_node_record(state, node, artifacts=artifact_display)
        ensure_node_in_progress(state, NEXT_NODE[node])
        save_state(path, state)
        succeed("PASS: node completed", status_lines(state, path))

    if node == "case-design":
        errors = validate_case_design(artifacts)
        errors.extend(qa_gate_errors(feature, "case-design", artifacts))
        errors.extend(obligation_coverage_errors(feature))
        if errors:
            fail(f"Feature: {feature}\nNode: {node}", errors, ["update the functional case document and rerun complete"])
        complete_node_record(state, node, artifacts=artifact_display)
        ensure_node_in_progress(state, NEXT_NODE[node])
        save_state(path, state)
        _generate_cases_review_html(feature)
        succeed("PASS: node completed", status_lines(state, path))

    if node in REVIEW_NODES:
        if node == "case-review-design":
            _run_case_design_lint_warn_only(feature)
        if node == "case-review-execution":
            _run_spec_fidelity_lint_warn_only(feature)
        errors, decision = validate_review_artifacts(
            artifacts,
            args.decision,
            feature=feature,
            node=node,
            reviewer=normalize_text(getattr(args, "reviewer", None)) or None,
            upstream_author=normalize_text(
                state["nodes"][REVIEW_UPSTREAM[node]].get("author")
            ) or None,
        )
        if node == "case-review-design":
            errors.extend(case_design_lint_structural_errors(feature))
        if errors:
            fail(f"Feature: {feature}\nNode: {node}", errors, ["provide a valid review document and --decision"])
        assert decision is not None
        # Hard pre-development gate: a `before` behavior snapshot must exist before entering development.
        # Miss this point in time and it cannot be fixed — a snapshot taken after development starts is not a baseline.
        if decision == "Pass" and node == "case-review-design":
            errors.extend(baseline_before_errors(feature))
            if errors:
                fail(f"Feature: {feature}\nNode: {node}", errors,
                     [f"python3 scripts/baseline.py capture {feature} --label before --include-mutating"])
        if decision == "Pass":
            complete_node_record(state, node, artifacts=artifact_display, decision=decision)
            next_node = NEXT_NODE[node]
            state["current_node"] = next_node
            if next_node != "done":
                ensure_node_in_progress(state, next_node)
                state["nodes"][node]["status"] = "done"
            save_state(path, state)
            succeed("PASS: node completed", status_lines(state, path))
        if decision == "Revise":
            complete_node_record(state, node, artifacts=artifact_display, decision=decision, status="blocked")
            upstream = REVIEW_UPSTREAM[node]
            ensure_node_in_progress(state, upstream)
            save_state(path, state)
            fail(
                f"Feature: {feature}\nNode: {node}",
                ["review decision is Revise"],
                [f"address review feedback and continue from {upstream}"],
            )
        complete_node_record(state, node, artifacts=artifact_display, decision=decision, status="blocked")
        save_state(path, state)
        fail(
            f"Feature: {feature}\nNode: {node}",
            ["review decision is Blocked"],
            ["clear blockers before re-running the review node"],
        )

    if node == "execution-design":
        errors = validate_execution_design_doc(artifacts)
        try:
            manifest_path, manifest = resolve_manifest(state, args.manifest, required=True)
        except ValueError as exc:
            errors.append(str(exc))
            manifest_path = None
            manifest = None
        if manifest_path and manifest:
            errors.extend(validate_manifest(manifest_path, manifest, require_automation_files=False))
        if errors:
            fail(
                f"Feature: {feature}\nNode: {node}",
                errors,
                ["rerun complete with a valid execution design artifact and --manifest"],
            )
        state["manifest_path"] = rel_display(manifest_path)
        state["default_profile"] = normalize_text(manifest.get("default_profile")) or "full"
        state["close_gate_requires"] = "full"
        complete_node_record(state, node, artifacts=artifact_display)
        ensure_node_in_progress(state, NEXT_NODE[node])
        save_state(path, state)
        succeed("PASS: node completed", status_lines(state, path))

    if node == "automation":
        errors = []
        errors.extend(automation_coverage_errors(feature))
        errors.extend(negative_control_errors(feature))
        if not artifacts:
            errors.append("automation requires at least one artifact")
        for artifact in artifacts:
            if not artifact.exists():
                errors.append(f"missing file {rel_display(artifact)}")
        try:
            manifest_path, manifest = resolve_manifest(state, args.manifest, required=True)
        except ValueError as exc:
            errors.append(str(exc))
            manifest_path = None
            manifest = None
        if manifest_path and manifest:
            errors.extend(validate_manifest(manifest_path, manifest, require_automation_files=True, additional_artifacts=artifacts))
        if errors:
            fail(
                f"Feature: {feature}\nNode: {node}",
                errors,
                ["ensure covered fields map to real files and rerun automation complete"],
            )
        state["manifest_path"] = rel_display(manifest_path)
        complete_node_record(state, node, artifacts=artifact_display)
        ensure_node_in_progress(state, NEXT_NODE[node])
        save_state(path, state)
        succeed("PASS: node completed", status_lines(state, path))

    if node == "execution":
        errors = validate_execution_report(artifacts)
        errors.extend(baseline_diff_errors(feature))
        try:
            manifest_path, manifest = resolve_manifest(state, args.manifest, required=True)
        except ValueError as exc:
            errors.append(str(exc))
            manifest_path = None
            manifest = None
        if manifest_path and manifest:
            execution_context_artifacts = artifacts + state_artifact_paths(state, "automation")
            errors.extend(
                validate_manifest(
                    manifest_path,
                    manifest,
                    require_automation_files=True,
                    additional_artifacts=execution_context_artifacts,
                )
            )
        requested_profile = normalize_text(args.profile)
        if requested_profile and requested_profile not in ALLOWED_PROFILES:
            errors.append("profile must be quick / full / release")
        effective_profile = requested_profile or state.get("default_profile") or "full"
        errors.extend(qa_gate_g3_g4_errors(feature, artifacts, "execution", effective_profile))
        errors.extend(performance_errors(state, manifest if manifest_path else None))
        if effective_profile == "quick" and not requested_profile:
            errors.append("quick must be explicitly selected via --profile quick")
        if errors:
            fail(
                f"Feature: {feature}\nNode: {node}",
                errors,
                ["provide a valid execution report, manifest, and profile"],
            )
        state["manifest_path"] = rel_display(manifest_path)
        state["last_execution_profile"] = effective_profile
        complete_node_record(state, node, artifacts=artifact_display, profile=effective_profile)
        ensure_node_in_progress(state, NEXT_NODE[node])
        save_state(path, state)
        title = "PASS: node completed" if effective_profile in {"full", "release"} else "PASS: node completed with non-closeable profile"
        lines = status_lines(state, path)
        if effective_profile == "quick":
            lines.extend(["", "Close gate: not satisfied until a full or release execution is completed"])
        succeed(title, lines)

    if node == "report":
        errors = validate_final_report(artifacts)
        if normalize_text(state.get("last_execution_profile")) == "release":
            errors.extend(validate_release_manual_checks(artifacts))
        # Artifact consistency gate: the case total in ALL-CASES.md and the meta documents must match the SoT.
        # 2026-08-13 demo-b review: artifacts stayed at 83 while the SoT was already 85, so an upload nearly
        # carried the wrong total, and a stale artifact made the upload report a case conflict that had long been fixed.
        errors.extend(cases_report_freshness_errors(feature))
        errors.extend(qa_gate_g3_g4_errors(feature, artifacts, "report"))
        try:
            manifest_path, manifest = resolve_manifest(state, args.manifest, required=True)
        except ValueError as exc:
            errors.append(str(exc))
            manifest_path = None
            manifest = None
        if manifest_path and manifest:
            report_context_artifacts = artifacts + state_artifact_paths(state, "automation")
            errors.extend(
                validate_manifest(
                    manifest_path,
                    manifest,
                    require_automation_files=True,
                    additional_artifacts=report_context_artifacts,
                )
            )
        if errors:
            fail(
                f"Feature: {feature}\nNode: {node}",
                errors,
                ["provide a valid final QA report and manifest"],
            )
        state["manifest_path"] = rel_display(manifest_path)
        complete_node_record(state, node, artifacts=artifact_display)
        state["current_node"] = "report"
        save_state(path, state)
        succeed("PASS: node completed", status_lines(state, path))

    fail(f"Feature: {feature}\nNode: {node}", ["unsupported node"], ["run `scripts/qa.sh help complete`"])


# The term list lives in its own file so it can be edited by hand; that file is not scanned itself.
BANNED_TERMS_FILE = engine_file("scripts", "banned-terms.txt")
BANNED_TERMS = [
    line.strip()
    for line in BANNED_TERMS_FILE.read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.lstrip().startswith("#")
] if BANNED_TERMS_FILE.exists() else []
DOC_SUFFIXES = {".md", ".json", ".sh", ".py", ".ts", ".tsx", ".yaml", ".yml"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".venv", ".auth-state.json"}
SKIP_NAMES = {"package-lock.json", "qa.env", "current.json", "banned-terms.txt"}

# Repository paths cited in documents must really exist (runtime artifacts excepted).
PATH_ROOTS = ("tests/", "scripts/", "docs/", "assets/", "examples/", "product/",
              "flows/", "knowledge/", ".agents/")
PATH_TOKEN_RE = re.compile(r"`([^`\n]+)`")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
PATH_PLACEHOLDER = set("<>{}*$|")
RUNTIME_ARTIFACTS = {
    "tests/e2e/seeds/current.json",   # discover.ts runtime output, gitignored
    "tests/e2e/.auth-state.json",     # login state, gitignored
    "qa.env",                         # local configuration, gitignored
}


def dangling_doc_path_hits(roots: list[Path]) -> list[str]:
    """Report repository paths written in backticks inside .md files that do not exist.

    Only .md files: paths inside scripts are mostly relative to their own directory, which invites false positives.
    Placeholders (<feature> / {domain}), wildcards and runtime artifacts are skipped — otherwise templates could not be written.
    """
    hits: list[str] = []
    for root in roots:
        files = [root] if root.is_file() else [p for p in root.rglob("*.md") if p.is_file()]
        for p in files:
            if p.suffix != ".md" or any(part in SKIP_DIRS for part in p.parts):
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                for token in PATH_TOKEN_RE.findall(line):
                    t = token.strip()
                    if not t.startswith(PATH_ROOTS):
                        continue
                    if any(c in PATH_PLACEHOLDER for c in t):
                        continue
                    t = re.sub(r":\d+(-\d+)?$", "", t.split(" ")[0]).rstrip(".,)）")
                    if not t or t in RUNTIME_ARTIFACTS:
                        continue
                    parts = Path(t).parts
                    target = REPO_ROOT / t
                    # a path may point at an existing directory (including the trailing-slash form)
                    if t.endswith("/") or (len(parts) <= 2 and target.is_dir()):
                        ok = target.is_dir()
                    else:
                        ok = target.exists()
                    if not ok:
                        hits.append(f"{rel_display(p)}:{lineno} cites a path that does not exist `{t}`")
                # Markdown links: only in-repo relative links are checked, external ones are not
                for target in MD_LINK_RE.findall(line):
                    if target.startswith(("http://", "https://", "mailto:", "#")):
                        continue
                    link = target.split("#")[0].strip()
                    if not link or any(c in PATH_PLACEHOLDER for c in link):
                        continue
                    if not (p.parent / link).exists():
                        hits.append(f"{rel_display(p)}:{lineno} links to a target that does not exist `{link}`")
    return hits


def do_lint_docs(args: argparse.Namespace) -> None:
    """Scan the repo's documents and scripts and report banned terms or dead paths.

    This guards against regression: paths can be edited by hand, but they drift again once nobody re-checks.
    """
    roots = [REPO_ROOT / p for p in args.path] if args.path else [REPO_ROOT]
    hits: list[str] = []
    for root in roots:
        files = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file()]
        for p in files:
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if p.suffix not in DOC_SUFFIXES or p.name in SKIP_NAMES:
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                for term in BANNED_TERMS:
                    if term in line:
                        hits.append(f"{rel_display(p)}:{lineno} hits `{term}`")
    if not args.terms_only:
        hits.extend(dangling_doc_path_hits(roots))
    if hits:
        fail(
            "Feature: -",
            hits[:40] + ([f"... {len(hits) - 40} more"] if len(hits) > 40 else []),
            [
                "banned terms / retired node names: reword them neutrally; the list is in scripts/banned-terms.txt",
                "non-existent paths: point at the real path, or use a placeholder such as <feature> (placeholders are not checked)",
            ],
        )
    if args.terms_only:
        succeed("PASS: no banned term found (path existence not checked)", [f"scan scope: {len(roots)} path(s)", "hits: 0"])
    else:
        succeed(
            "PASS: no banned term found, and every repository path cited by the documents exists",
            [f"scan scope: {len(roots)} path(s)", "hits: 0"],
        )


def do_check_review(args: argparse.Namespace) -> None:
    """Validate a review document only (reviewer change / evidence / zero findings); the state machine does not advance.

    Same positioning as lint-manifest: review rules hide inside complete, and a newcomer needs 3-5 rounds to get the first
    document through; this cuts the loop to a second so the author need not re-run the whole node.
    """
    feature = args.feature
    node = args.node
    if node not in REVIEW_NODES:
        fail(
            f"Feature: {feature}\nNode: {node}",
            [f"`{node}` is not a review node"],
            ["available: " + " / ".join(sorted(REVIEW_NODES))],
        )
    artifacts = absolute_paths(args.artifact or [])
    if not artifacts:
        fail(f"Feature: {feature}", ["check-review requires --artifact <review document>"], None)

    upstream_author = normalize_text(getattr(args, "upstream_author", None))
    if not upstream_author:
        state = load_state(workflow_path(feature))
        if state is not None:
            upstream_author = normalize_text(
                state["nodes"][REVIEW_UPSTREAM[node]].get("author")
            )
    reviewer = normalize_text(getattr(args, "reviewer", None)) or None

    errors, decision = validate_review_artifacts(
        artifacts,
        args.decision,
        feature=feature,
        node=node,
        reviewer=reviewer,
        upstream_author=upstream_author or None,
    )
    if errors:
        fail(
            f"Feature: {feature}\nNode: {node}",
            errors,
            [
                "fix the document as suggested, re-run check-review, then complete",
                "an evidence pointer can be `file:line`, `TC-xxx`/`OBL-xxx`, or `cmd: <re-runnable command>`",
            ],
        )
    succeed(
        "PASS: review document valid",
        [
            f"Feature: {feature}",
            f"Node: {node}",
            f"Reviewer: {reviewer}",
            f"Upstream author: {upstream_author or '-'}",
            f"Decision: {decision}",
        ],
    )


def do_status(args: argparse.Namespace) -> None:
    path = workflow_path(args.feature)
    state = load_state(path)
    if state is None:
        succeed(
            "QA Workflow Status",
            [
                f"Feature: {args.feature}",
                "Workflow file: not created",
                "Current: not-started",
                "Next: gap-analysis or case-design",
                "Default profile: full",
                "Last execution profile: -",
                "Manifest: -",
                "Close gate: pending",
            ],
        )
    succeed("QA Workflow Status", status_lines(state, path))


def do_route(args: argparse.Namespace) -> None:
    path = workflow_path(args.feature)
    state = load_state(path)
    if state is None:
        succeed(
            "QA Workflow Route",
            [
                f"Feature: {args.feature}",
                "Current node: not-started",
                "Allowed start nodes:",
                "- gap-analysis",
                "- case-design",
            ],
        )
    current = state["current_node"]
    record = state["nodes"].get(current, {})
    lines = [
        f"Feature: {state['feature']}",
        f"Current node: {current}",
        f"Current sub-skill: {SUB_SKILL.get(current, 'unknown')}",
        f"Current phase: {PHASE_NAME.get(current, 'unknown phase')}",
        f"Current status: {record.get('status', 'unknown')}",
        f"Next valid action: {next_valid_action(state)}",
    ]
    if current in REVIEW_NODES and record.get("decision") == "Blocked":
        lines.extend(["", "Blocked transitions:", "- downstream QA nodes until blocker is cleared"])
    elif current == "report" and record.get("status") == "done":
        lines.extend(["", "Allowed next:", "- can-close"])
    else:
        lines.extend(
            [
                "",
                "Allowed next on successful completion:",
                f"- {NEXT_NODE.get(current, 'unknown')}",
            ]
        )
    succeed("QA Workflow Route", lines)


def do_profile(args: argparse.Namespace) -> None:
    path = workflow_path(args.feature)
    state = load_state(path)
    if state is None:
        succeed(
            "QA Workflow Profile",
            [
                f"Feature: {args.feature}",
                "Default profile: full",
                "Close gate requires: full",
                "Last execution profile: -",
                "Close gate satisfied: no",
                "",
                "Allowed profiles:",
                "- quick: explicit fast feedback only",
                "- full: default completion-grade execution",
                "- release: full plus required manual checks",
            ],
        )
    close_errors = close_gate_errors(state, path)
    succeed(
        "QA Workflow Profile",
        [
            f"Feature: {state['feature']}",
            f"Default profile: {state.get('default_profile', 'full')}",
            f"Close gate requires: {state.get('close_gate_requires', 'full')}",
            f"Last execution profile: {state.get('last_execution_profile') or '-'}",
            f"Close gate satisfied: {'yes' if not close_errors else 'no'}",
            "",
            "Allowed profiles:",
            "- quick: explicit fast feedback only",
            "- full: default completion-grade execution",
            "- release: full plus required manual checks",
        ],
    )


def do_can_close(args: argparse.Namespace) -> None:
    path = workflow_path(args.feature)
    state = load_state(path)
    if state is None:
        fail(
            f"Feature: {args.feature}",
            ["no workflow state exists yet"],
            ["start the workflow before evaluating close gate"],
        )
    errors = close_gate_errors(state, path)
    if errors:
        fail(
            f"Feature: {state['feature']}",
            errors,
            [
                "complete the missing QA nodes or rerun execution/report with a full profile",
                "update the manifest or final report if close-gate details are missing",
            ],
        )
    # Legacy workflow grace: review independence is enforced at the review node entry, and workflows
    # built before this change carry no reviewer record. Only a hint here, never a block — but the next review round must supply it.
    legacy_warnings = [
        f"⚠ review node {node} records no reviewer (the workflow predates the reviewer check); re-running that node requires --reviewer"
        for node in sorted(REVIEW_NODES)
        if state["nodes"][node]["status"] == "done" and not state["nodes"][node].get("reviewer")
    ]
    # Idempotent: re-running can-close must not modify state (otherwise every gate run dirties a file)
    if state["nodes"].get("done", {}).get("status") != "done":
        complete_node_record(state, "done", status="done")
    state["current_node"] = "done"
    save_state(path, state)
    lines = [
        f"Feature: {state['feature']}",
        f"Workflow file: {rel_display(path)}",
        f"Manifest: {state.get('manifest_path')}",
        f"Last execution profile: {state.get('last_execution_profile')}",
        "Close gate: pass",
    ]
    lines.extend(legacy_warnings)
    succeed("PASS: close gate satisfied", lines)


def do_lint_manifest(args: argparse.Namespace) -> None:
    """Validate the manifest on its own: the state machine does not advance, and the failing rule shows up immediately."""
    path = Path(args.path)
    if not path.is_absolute():
        path = ROOT / args.path
    path = path.resolve(strict=False)
    if not path.exists():
        fail("manifest lint", [f"file does not exist: {args.path}"], ["pass a manifest path relative to repo root"])
    try:
        data = load_structured_data(path)
    except Exception as exc:  # noqa: BLE001
        fail("manifest lint", [f"cannot parse manifest: {exc}"], ["manifest must be valid JSON (or YAML with PyYAML installed)"])
    errors = validate_manifest(
        path, data, require_automation_files=not args.allow_missing_files,
    )
    if errors:
        fail(f"manifest: {rel_display(path)}", errors, [
            "fix it field by field as specified in docs/MANIFEST.md",
            "to validate structure only while files are not written yet, add --allow-missing-files",
        ])
    succeed("PASS: manifest valid", [
        f"manifest: {rel_display(path)}",
        f"functional_cases: {len(data.get('functional_cases') or [])}",
        f"api_cases: {len(data.get('api_cases') or [])}",
        f"field_matrix: {len(data.get('field_matrix') or [])}",
    ])


REQUIREMENT_TYPE_DIRS = {"product": "product", "technical": "technical"}


def do_init(args: argparse.Namespace) -> None:
    """Generate the minimal meta files a feature's nodes need. Only fills gaps, never overwrites existing files.

    init only saves copying templates by hand; it introduces no new directory convention: artifacts still land under
    tests/qa/functional/<feature>/ and product/prds/<product|technical>/ only.
    So both \"use it standalone\" and \"embed it in another repo\" work the same way: it changes no project structure.
    """
    feature = args.feature
    req_dir = REQUIREMENT_TYPE_DIRS[args.requirement_type]
    func_dir = ROOT / "tests" / "qa" / "functional" / feature
    prd_path = ROOT / "product" / "prds" / req_dir / f"{feature}.md"

    created: list[str] = []
    kept: list[str] = []

    def put(path: Path, content: str) -> None:
        if path.exists():
            kept.append(rel_display(path))
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        created.append(rel_display(path))

    tpl_dir = engine_file("assets")
    clauses_tpl = (tpl_dir / "requirement-clauses-template.md").read_text(encoding="utf-8")
    put(func_dir / "00-requirement-clauses.md", clauses_tpl.replace("<feature>", feature))

    put(func_dir / "00-test-points.yaml", f"""# Test points: declare the requirement's constraints as controls so obligations can be derived mechanically
# Then run: python3 scripts/derive-obligations.py {feature} --strict
feature: {feature}

controls: []        # every entry needs id and kind (one of 5, see docs/TEST-POINTS.md)
invariants: []      # cross-control constraints, e.g. \"the threshold is inert while the switch is off\"
waivers: []         # explicit waivers: {{obligation, reason, approved_by, date}}
""")

    put(func_dir / "00-baseline-probes.yaml", f"""# Behavior snapshot declaration: capture once before development, capture again after, then diff
#   python3 scripts/baseline.py capture {feature} --label before --include-mutating
#   python3 scripts/baseline.py capture {feature} --label after  --include-mutating
#   python3 scripts/baseline.py diff    {feature} --from before --to after
feature: {feature}
vars:
  env: staging
probes: []          # each entry: id / cmd / extract / sort_by / keep
expected_changes: []  # behaviors the requirement does want changed, as path prefixes
""")

    put(prd_path, f"""# {feature} requirement

## Requirement description
- What changes: one sentence on the user-visible difference

## Acceptance criteria
| Clause | How it is judged |
| --- | --- |
| AC-001 | one judgeable sentence (assertable or screenshot-verifiable) |

## Risks
- What is out of scope and why: state the boundary so it is not read as missed coverage later

## Open questions
- None: the requester confirmed the criteria above (list who and when)
""")

    lines = [f"feature: {feature}", f"requirement type: {args.requirement_type}"]
    if created:
        lines.append("created:")
        lines.extend(f"  - {c}" for c in created)
    if kept:
        lines.append("already present, left untouched:")
        lines.extend(f"  - {k}" for k in kept)
    lines.extend([
        "",
        "next steps:",
        f"  1. Turn {rel_display(prd_path)} into a real requirement, clause ids starting at AC-001",
        "  2. Fill the controls in 00-test-points.yaml and run derive-obligations --strict",
        f"  3. ./scripts/qa.sh doctor --for design     # install what the environment lacks in one pass, not halfway through",
        f"  4. ./scripts/qa.sh enter {feature} gap-analysis",
    ])
    succeed("PASS: feature initialized" if created else "PASS: artifacts already present, nothing to initialize", lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(add_help=False)
    subparsers = parser.add_subparsers(dest="command")

    enter = subparsers.add_parser("enter", add_help=False)
    enter.add_argument("feature")
    enter.add_argument("node")
    enter.add_argument("--frontend", action="store_true")
    enter.add_argument("--backend", action="store_true")

    complete = subparsers.add_parser("complete", add_help=False)
    complete.add_argument("feature")
    complete.add_argument("node")
    complete.add_argument("--artifact", action="append")
    complete.add_argument("--manifest")
    complete.add_argument("--profile")
    complete.add_argument("--decision")
    complete.add_argument("--author", help="author of this node (required for case-design / execution-design; QA_AUTHOR also works)")
    complete.add_argument("--reviewer", help="reviewer identity (required for review nodes, and must differ from the reviewed node's author)")
    complete.add_argument("--frontend", action="store_true")
    complete.add_argument("--backend", action="store_true")

    init_cmd = subparsers.add_parser("init", add_help=False)
    init_cmd.add_argument("feature")
    init_cmd.add_argument("--requirement-type", dest="requirement_type",
                          choices=["product", "technical"], default="product",
                          help="product requirement (product, default) or technical requirement (technical, used when there is no PRD)")

    for name in ["status", "route", "profile", "can-close"]:
        sub = subparsers.add_parser(name, add_help=False)
        sub.add_argument("feature")

    # Validate the manifest only, without advancing the state machine.
    # Why: all manifest rules live inside complete, so changing one field means running a whole
    # node to see if it is right; a first-time author needs 3-5 rounds. This command cuts that loop to a second.
    lint_manifest = subparsers.add_parser("lint-manifest", add_help=False)
    lint_manifest.add_argument("path")
    lint_manifest.add_argument("--allow-missing-files", action="store_true")

    # Validate review documents only (reviewer change / evidence pointers / zero-finding reasons), without advancing state.
    check_review = subparsers.add_parser("check-review", add_help=False)
    check_review.add_argument("feature")
    check_review.add_argument("node")
    check_review.add_argument("--artifact", action="append")
    check_review.add_argument("--decision")
    check_review.add_argument("--reviewer")
    check_review.add_argument("--upstream-author", dest="upstream_author")

    # Scan documents and scripts for banned terms and dead paths (guards against regression)
    lint_docs = subparsers.add_parser("lint-docs", add_help=False)
    lint_docs.add_argument("path", nargs="*")
    lint_docs.add_argument("--terms-only", dest="terms_only", action="store_true")
    return parser


parser = build_parser()
namespace = parser.parse_args([CMD] + ARGS)

if CMD == "enter":
    do_enter(namespace)
elif CMD == "complete":
    do_complete(namespace)
elif CMD == "status":
    do_status(namespace)
elif CMD == "route":
    do_route(namespace)
elif CMD == "profile":
    do_profile(namespace)
elif CMD == "can-close":
    do_can_close(namespace)
elif CMD == "check-review":
    do_check_review(namespace)
elif CMD == "lint-manifest":
    do_lint_manifest(namespace)
elif CMD == "init":
    do_init(namespace)
elif CMD == "lint-docs":
    do_lint_docs(namespace)
else:
    fail(f"Feature: -", [f"unsupported command: {CMD}"], ["run `scripts/qa.sh help`"])
PY
}

run_rerun_failed() {
  local feature=""
  local final_mode=0

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --final)
        final_mode=1
        shift
        ;;
      -*)
        fail "rerun-failed: unknown flag: $1"
        ;;
      *)
        if [[ -z "$feature" ]]; then
          feature="$1"
        else
          fail "rerun-failed: unexpected argument: $1"
        fi
        shift
        ;;
    esac
  done

  if [[ -z "$feature" ]]; then
    fail "rerun-failed requires <feature> (e.g. scripts/qa.sh rerun-failed my-feature)"
  fi

  local state_file="$ROOT_DIR/tests/qa/workflows/${feature}.json"
  local manifest_path=""
  local domain_hint=""
  if [[ -f "$state_file" ]]; then
    manifest_path=$(
      python3 - "$state_file" <<'PY'
import json, sys
p = sys.argv[1]
try:
    s = json.load(open(p))
except Exception:
    sys.exit(0)
exec_node = (s.get("nodes") or {}).get("execution") or {}
arts = exec_node.get("artifacts") or []
mp = s.get("manifest_path") or ""
if mp:
    print(mp)
elif arts:
    print(arts[-1])
PY
    )
    domain_hint="$feature"
  fi

  echo "# qa.sh rerun-failed  feature=${feature}"
  if [[ -n "$manifest_path" ]]; then
    echo "# manifest: $manifest_path"
  else
    echo "# manifest: (not found — showing generic recipe)"
  fi
  echo

  if [[ "$final_mode" -eq 1 ]]; then
    "$PYTHON_BIN" "$QA_ENGINE_ROOT/scripts/runners.py" run-cmds --final || true
    echo "# After every runner passes, record the result and run:"
    echo "#   scripts/qa.sh complete ${feature} execution --artifact <path> --manifest <path> --profile full"
  else
    "$PYTHON_BIN" "$QA_ENGINE_ROOT/scripts/runners.py" run-cmds || true
    echo "# When all rounds are done and you are ready for final validation:"
    echo "scripts/qa.sh rerun-failed ${feature} --final"
  fi
}

main() {
  local cmd="${1:-help}"

  case "$cmd" in
    help)
      if [[ $# -gt 1 ]]; then
        command_help "$2"
      else
        usage
      fi
      ;;
    init|enter|complete|status|route|profile|can-close|lint-manifest|check-review|lint-docs)
      run_state_machine "$cmd" "${@:2}"
      ;;
    doctor)
      shift
      exec "$PYTHON_BIN" "$QA_ENGINE_ROOT/scripts/qa-doctor.py" "$@"
      ;;
    rerun-failed)
      shift
      run_rerun_failed "$@"
      ;;
    check)
      fail "legacy command \`check\` has been replaced. Use \`scripts/qa.sh enter <feature> <node>\` before node work, then \`scripts/qa.sh complete <feature> <node> --artifact <path>\` after node work."
      ;;
    next)
      fail "legacy command \`next\` has been replaced. Use \`scripts/qa.sh route <feature>\` to inspect the next valid action from workflow state."
      ;;
    *)
      usage
      exit 1
      ;;
  esac
}

main "$@"
