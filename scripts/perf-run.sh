#!/usr/bin/env bash
# Run one load-test scenario and write the result where the gate expects it:
#   tests/qa/reports/<feature>/perf/<scenario>.json
#
#   scripts/perf-run.sh rednote-lite smoke
#   scripts/perf-run.sh rednote-lite load --script tests/performance/load/rednote-lite.js
#
# Needs k6 (brew install k6, or the official binary). When k6 is missing the script says how to install it.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
QA_ENGINE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ROOT_DIR="${QA_FLOW_HOME:-$QA_ENGINE_ROOT}"
FEATURE="${1:-}"; SCENARIO="${2:-smoke}"
shift 2 2>/dev/null || true

# Same interpreter selection as qa.sh: QA_PYTHON > .venv > python3
if [ -n "${QA_PYTHON:-}" ] && command -v "$QA_PYTHON" >/dev/null 2>&1; then
  PYTHON_BIN_DEFAULT="$QA_PYTHON"
elif [ -x "$ROOT_DIR/.venv/bin/python" ]; then
  PYTHON_BIN_DEFAULT="$ROOT_DIR/.venv/bin/python"
else
  PYTHON_BIN_DEFAULT="python3"
fi

SCRIPT=""
ENV_NAME="local"
while [ $# -gt 0 ]; do
  case "$1" in
    --script) SCRIPT="$2"; shift 2 ;;
    --env) ENV_NAME="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [ -z "$FEATURE" ]; then
  echo "usage: scripts/perf-run.sh <feature> [smoke|load|stress|soak] [--script <path>] [--env <name>]" >&2
  exit 2
fi
case "$SCENARIO" in
  smoke|load|stress|soak) ;;
  *) echo "scenario must be one of smoke / load / stress / soak, got: $SCENARIO" >&2; exit 2 ;;
esac

# Reuse the target address from qa.env; a load test should not keep its own configuration.
if [ -f "$ROOT_DIR/qa.env" ]; then
  set -a; . "$ROOT_DIR/qa.env"; set +a
fi
# Precedence: PERF_BASE_URL (load test only) -> API_BASE_URL -> BACKEND_API_URL -> E2E_BASE_URL -> APP_BASE_URL
BASE_URL="${PERF_BASE_URL:-${API_BASE_URL:-${BACKEND_API_URL:-${E2E_BASE_URL:-${APP_BASE_URL:-http://localhost:4000}}}}}"
SCRIPT="${SCRIPT:-tests/performance/load/${FEATURE}.js}"
OUT_DIR="tests/qa/reports/${FEATURE}/perf"
OUT="${OUT_DIR}/${SCENARIO}.json"

cd "$ROOT_DIR"
if [ ! -f "$SCRIPT" ]; then
  echo "FAIL: load-test script not found: $SCRIPT" >&2
  echo "  create one from assets/k6-load.example.js, or pass --script" >&2
  exit 1
fi
if ! command -v k6 >/dev/null 2>&1; then
  echo "FAIL: k6 is not installed" >&2
  echo "  macOS: brew install k6    Linux: the official binary or your package manager" >&2
  echo "  then run: scripts/qa.sh doctor --for execution" >&2
  exit 1
fi

# Thresholds come from the manifest: k6 computes the verdict from the same numbers, so the two never disagree
MANIFEST="tests/qa/functional/${FEATURE}/04-execution-manifest.json"
if [ -f "$MANIFEST" ]; then
  THRESH="$("$PYTHON_BIN_DEFAULT" - "$MANIFEST" "$SCENARIO" <<'PYEOF'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    sys.exit(0)
perf = data.get("performance") or {}
for sc in perf.get("scenarios") or []:
    if isinstance(sc, dict) and sc.get("name") == sys.argv[2]:
        th = sc.get("thresholds") or {}
        parts = [
            str(th.get("p95_ms", "")),
            str(th.get("error_rate", "")),
            str(th.get("rps_min", "")),
        ]
        print("\t".join(parts))
        break
PYEOF
)" || THRESH=""
  if [ -n "${THRESH:-}" ]; then
    IFS=$'\t' read -r TH_P95 TH_ERR TH_RPS <<< "$THRESH"
    [ -n "${TH_P95:-}" ] && export PERF_P95_MS="$TH_P95"
    [ -n "${TH_ERR:-}" ] && export PERF_ERROR_RATE="$TH_ERR"
    [ -n "${TH_RPS:-}" ] && export PERF_RPS_MIN="$TH_RPS"
    echo "thresholds: p95<=${TH_P95:-unset}ms  err<=${TH_ERR:-unset}  rps>=${TH_RPS:-unset}"
  fi
fi

mkdir -p "$ROOT_DIR/$OUT_DIR"
echo "scenario: $SCENARIO"
echo "target: $BASE_URL"
echo "script: $SCRIPT"
echo "result: $OUT"
echo

BASE_URL="$BASE_URL" PERF_SCENARIO="$SCENARIO" PERF_OUT="$OUT" PERF_ENV="$ENV_NAME" k6 run "$SCRIPT"

echo
echo "result written to $OUT"
echo "register that scenario in the manifest's performance.scenarios, then run ./scripts/qa.sh can-close $FEATURE"
