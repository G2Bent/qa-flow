#!/usr/bin/env bash
# 跑一次压测场景，把结果落到门禁认的位置：
#   tests/qa/reports/<feature>/perf/<scenario>.json
#
#   scripts/perf-run.sh rednote-lite smoke
#   scripts/perf-run.sh rednote-lite load --script tests/performance/load/rednote-lite.js
#
# 依赖 k6（brew install k6 / 官方二进制）。缺 k6 时脚本自己会说怎么装。
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
FEATURE="${1:-}"; SCENARIO="${2:-smoke}"
shift 2 2>/dev/null || true

# 与 qa.sh 同一套解释器选择：QA_PYTHON > .venv > python3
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

# 复用 qa.env 里的被测地址；压测不该另起一套配置。
if [ -f "$ROOT_DIR/qa.env" ]; then
  set -a; . "$ROOT_DIR/qa.env"; set +a
fi
# 优先级：PERF_BASE_URL（专给压测）→ API_BASE_URL → BACKEND_API_URL → E2E_BASE_URL → APP_BASE_URL
BASE_URL="${PERF_BASE_URL:-${API_BASE_URL:-${BACKEND_API_URL:-${E2E_BASE_URL:-${APP_BASE_URL:-http://localhost:4000}}}}}"
SCRIPT="${SCRIPT:-tests/performance/load/${FEATURE}.js}"
OUT_DIR="tests/qa/reports/${FEATURE}/perf"
OUT="${OUT_DIR}/${SCENARIO}.json"

cd "$ROOT_DIR"
if [ ! -f "$SCRIPT" ]; then
  echo "FAIL: 找不到压测脚本 $SCRIPT" >&2
  echo "  照 assets/k6-load.example.js 建一份，或 --script 指定" >&2
  exit 1
fi
if ! command -v k6 >/dev/null 2>&1; then
  echo "FAIL: 没有 k6" >&2
  echo "  macOS: brew install k6    Linux: 官方二进制或包管理器" >&2
  echo "  装完再跑：scripts/qa.sh doctor --for execution" >&2
  exit 1
fi

# 阈值以 manifest 为准：k6 侧算 verdict 用的就是同一组数，避免两边各说各话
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
    echo "阈值: p95<=${TH_P95:-未设}ms  err<=${TH_ERR:-未设}  rps>=${TH_RPS:-未设}"
  fi
fi

mkdir -p "$ROOT_DIR/$OUT_DIR"
echo "场景: $SCENARIO"
echo "目标: $BASE_URL"
echo "脚本: $SCRIPT"
echo "结果: $OUT"
echo

BASE_URL="$BASE_URL" PERF_SCENARIO="$SCENARIO" PERF_OUT="$OUT" PERF_ENV="$ENV_NAME" k6 run "$SCRIPT"

echo
echo "结果已写入 $OUT"
echo "把该场景登记进 manifest 的 performance.scenarios，再跑 ./scripts/qa.sh can-close $FEATURE"
