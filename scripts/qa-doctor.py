#!/usr/bin/env python3
"""qa-doctor: check the environment before running the workflow.

One design goal: **nobody should discover a missing dependency halfway through**. So it judges
per stage — the design stages need only python and PyYAML, automation needs node/tsx, and a real
execution run needs Playwright browsers or an API runner. Every gap comes with a command you can paste,
and `--install` installs the latest versions (creating a venv when missing, using -U / @latest).

Usage:
    scripts/qa.sh doctor                     # full check, non-zero exit only for missing required items
    scripts/qa.sh doctor --for execution     # only what a real run needs
    scripts/qa.sh doctor --install           # install whatever is missing, then re-check
    python3 scripts/qa-doctor.py --json      # structured output for agents
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ["QA_FLOW_HOME"]).resolve() if os.environ.get("QA_FLOW_HOME") else Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import runners as _runners
    RUNNERS = _runners.load_runners(ROOT)
    RUNNER_CONFIG = _runners.config_path(ROOT)
except ValueError as _exc:
    print(f"[doctor] runner declaration invalid: {_exc}", file=sys.stderr)
    sys.exit(2)

PY = sys.executable
VENV = ROOT / ".venv"
VENV_PY = VENV / "bin" / "python"
REQ_PY = "3.9"
REQ_NODE = 20

OK, MISSING, OPTIONAL = "✓", "✗", "–"


def sh(cmd: list[str], cwd: Path | None = None, timeout: int = 120) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)


def cache_dirs() -> list[Path]:
    home = Path.home()
    return [home / "Library" / "Caches" / "ms-playwright", home / ".cache" / "ms-playwright"]


# Playwright ships three engines. `msedge` / `chrome` are not downloads: they drive the
# browser installed on the machine through `channel`, so their presence is checked on disk.
BUNDLED_ENGINES = {"chromium": "chromium", "firefox": "firefox", "webkit": "webkit"}
CHANNEL_BROWSERS = {
    "msedge": Path("/Applications/Microsoft Edge.app"),
    "chrome": Path("/Applications/Google Chrome.app"),
}


def playwright_browsers() -> list[str]:
    """Every engine Playwright can actually launch here, keyed by the name QA_BROWSERS uses."""
    found: list[str] = []
    for d in cache_dirs():
        if not d.is_dir():
            continue
        for entry in d.iterdir():
            if not entry.is_dir():
                continue
            for engine, prefix in BUNDLED_ENGINES.items():
                if entry.name.startswith(prefix) and engine not in found:
                    found.append(engine)
    for engine, path in CHANNEL_BROWSERS.items():
        if path.exists() and engine not in found:
            found.append(engine)
    return sorted(found)


CONFIG_BROWSER_NAMES = {"chromium", "firefox", "webkit", "msedge", "chrome"}


def declared_browsers() -> list[str]:
    """The matrix this project asked for, read from qa.env, defaulting to chromium.

    A project that wants a cross-browser matrix writes QA_BROWSERS=chromium,firefox,webkit
    once; doctor then holds every one of them to the same bar instead of checking chromium
    and calling it done.
    """
    raw = os.environ.get("QA_BROWSERS", "").strip()
    if not raw:
        qaenv = ROOT / "qa.env"
        if qaenv.exists():
            for line in qaenv.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if stripped.startswith("QA_BROWSERS="):
                    raw = stripped.split("=", 1)[1].strip().strip('"\'')
                    break
    names = [b.strip() for b in raw.split(",") if b.strip()]
    return names or ["chromium"]


def declared_locales() -> list[str]:
    raw = os.environ.get("QA_LOCALES", "").strip()
    if not raw:
        qaenv = ROOT / "qa.env"
        if qaenv.exists():
            for line in qaenv.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if stripped.startswith("QA_LOCALES="):
                    raw = stripped.split("=", 1)[1].strip().strip('"\'')
                    break
    return [l.strip() for l in raw.split(",") if l.strip()]


def repo_uses_ui() -> bool:
    specs = ROOT / "tests" / "e2e" / "specs"
    return specs.is_dir() and any(specs.rglob("*.spec.ts"))


def repo_uses_py_api() -> bool:
    api = ROOT / "tests" / "integration"
    return api.is_dir() and any(api.rglob("*.py"))


def repo_uses_load() -> bool:
    load = ROOT / "tests" / "performance" / "load"
    return load.is_dir() and any(load.glob("*.js"))


def repo_uses_yaml_api() -> bool:
    adapter = ROOT / "tests" / "integration" / "adapter"
    return adapter.is_dir() and any(list(adapter.glob("*.y*ml")))


def repo_uses_api() -> bool:
    return repo_uses_py_api() or repo_uses_yaml_api()


def py_has(module: str, python: str = PY) -> bool:
    rc, _ = sh([python, "-c", f"import {module}"], timeout=30)
    return rc == 0


def check_items() -> list[dict]:
    items: list[dict] = []

    def add(cid, name, needed, ok, detail, fix, manual=False):
        items.append({
            "id": cid, "name": name, "needed": needed, "ok": ok,
            "detail": detail, "fix": fix, "manual": manual,
        })

    # -- required --
    v = sys.version_info
    add("python", f"python3 ≥ {REQ_PY}",
        "always", (v.major, v.minor) >= tuple(int(x) for x in REQ_PY.split(".")),
        f"current {v.major}.{v.minor}.{v.micro}",
        f"install python {REQ_PY}+ (macOS: brew install python@3.12)", manual=True)

    yaml_ok = py_has("yaml")
    yaml_venv = VENV_PY.exists() and py_has("yaml", str(VENV_PY))
    add("pyyaml", "PyYAML",
        "design", yaml_ok or yaml_venv,
        "installed" if yaml_ok else ("only inside .venv" if yaml_venv else "not installed"),
        "python3 -m venv .venv && .venv/bin/pip install -U pyyaml",
        manual=False)

    add("git", "git",
        "always", shutil.which("git") is not None,
        (sh(["git", "-v"])[1].splitlines() or ["?"])[0],
        "install git (usually preinstalled)", manual=True)

    # -- needed from automation onward --
    node_ok = False
    node_detail = "not installed"
    node_bin = shutil.which("node")
    if node_bin:
        rc, out = sh([node_bin, "-v"])
        m = re.search(r"v(\d+)", out)
        if rc == 0 and m:
            major = int(m.group(1))
            node_ok = major >= REQ_NODE
            node_detail = f"{out} (requires >= {REQ_NODE})"
    add("node", f"Node ≥ {REQ_NODE}",
        "automation", node_ok, node_detail,
        "brew install node@20 or nvm install 20", manual=True)

    npm_ok = shutil.which("npm") is not None
    add("npm", "npm",
        "automation", npm_ok, sh(["npm", "-v"])[1] if npm_ok else "not installed",
        "ships with Node", manual=True)

    tsx_path = ROOT / "node_modules" / ".bin" / "tsx"
    add("tsx", "tsx (TypeScript rule scripts)",
        "automation", tsx_path.exists(),
        "node_modules/.bin/tsx present" if tsx_path.exists() else "not installed (npm ci installs it)",
        "npm ci    # versions are locked in package.json", manual=False)

    pytest_declared = _runners.has_runner(RUNNERS, "pytest") or repo_uses_py_api()
    pytest_ok = py_has("pytest") or (VENV_PY.exists() and py_has("pytest", str(VENV_PY)))
    add("pytest", "pytest",
        "automation" if pytest_declared else "optional", pytest_ok,
        "installed" if pytest_ok else "not installed",
        ".venv/bin/pip install -U pytest", manual=False)

    # -- runner-declared checks (qa.runners.yaml; no framework is assumed) --
    pw_declared = any(r["doctor"] == "playwright" for r in RUNNERS)
    if pw_declared:
        pw_dirs = [ROOT / "node_modules", ROOT / "tests" / "e2e" / "node_modules"]
        pw_pkg = any((d / "@playwright" / "test").exists() or (d / "playwright").exists() for d in pw_dirs)
        pw_fix = "cd tests/e2e && npm ci" if (ROOT / "tests" / "e2e" / "package.json").exists() else "npm install"
        add("playwright-pkg", "Playwright package",
            "execution" if repo_uses_ui() else "optional", pw_pkg,
            "installed (tests/e2e or root node_modules)" if pw_pkg else "not installed",
            pw_fix, manual=False)

    # One item per engine the project declares: "chromium is installed" is not the same
    # answer as "the matrix you configured can actually run".
    wanted = declared_browsers()
    unknown = [b for b in wanted if b not in CONFIG_BROWSER_NAMES]
    installed = playwright_browsers() if pw_declared else []
    for engine in (wanted if pw_declared else []):
        if engine in unknown:
            add(f"playwright-browser-{engine}", f"Browser '{engine}'",
                "execution" if repo_uses_ui() else "optional", False,
                f"not a browser Playwright knows (QA_BROWSERS={','.join(wanted)})",
                "QA_BROWSERS=chromium,firefox,webkit    # or msedge / chrome for a channel build",
                manual=True)
            continue
        ok = engine in installed
        if engine in CHANNEL_BROWSERS:
            fix = f"install {engine} from the vendor (Playwright drives the installed build, it does not download one)"
            manual = True
        else:
            fix = f"npx playwright install --with-deps {engine}"
            manual = False
        add(f"playwright-browser-{engine}", f"Playwright {engine}",
            "execution" if repo_uses_ui() else "optional", ok,
            "installed" if ok else "not in the Playwright browser cache",
            fix, manual=manual)

    locales = declared_locales()
    if locales and pw_declared:
        add("playwright-locales", "Locale matrix",
            "execution" if repo_uses_ui() else "optional", True,
            f"declared: {', '.join(locales)} (each run gets E2E_LOCALE=<locale>)",
            "nothing to install — exercised through Playwright's `locale` context option",
            manual=False)

    add("k6", "k6 (load testing)",
        "execution" if repo_uses_load() else "optional",
        shutil.which("k6") is not None,
        shutil.which("k6") or "not installed (only affects features declaring performance)",
        "brew install k6    # on Linux use the official binary or your package manager", manual=True)

    qaenv = ROOT / "qa.env"
    add("qaenv", "qa.env configuration",
        "execution", qaenv.exists(),
        "created" if qaenv.exists() else "not created (target site, accounts and API base URLs are read from it)",
        "cp qa.env.example qa.env    # then fill in the target environment", manual=True)

    hrp_declared = any(r["doctor"] == "httprunner" for r in RUNNERS)
    if hrp_declared:
        add("hrp", "HTTPRunner（hrp）",
            "automation",
            shutil.which("hrp") is not None,
            shutil.which("hrp") or "not installed (declared as a runner in qa.runners.yaml)",
            "go install github.com/httprunner/hrp@latest    # or brew install hrp", manual=True)

    # Every other declared runner: check its Python packages and (for generic runners) its command.
    py_target = str(VENV_PY) if VENV_PY.exists() else PY
    for r in RUNNERS:
        for mod in r["python_modules"]:
            mod_ok = py_has(mod) or (VENV_PY.exists() and py_has(mod, str(VENV_PY)))
            add(f"runner-py-{mod}", f"{r['name']} dependency: {mod}",
                "automation", mod_ok,
                "installed" if mod_ok else "not installed",
                f"{py_target} -m pip install -U {mod}", manual=False)
        if r["doctor"] == "generic" and r["run_cmd"]:
            first = r["run_cmd"].split("&&")[-1].strip().split()[0]
            if first and first not in {"python", "python3", "cd"}:
                found = shutil.which(first) is not None
                add(f"runner-cmd-{r['name']}", f"{r['name']} command: {first}",
                    "automation", found,
                    "found on PATH" if found else f"'{first}' not found on PATH",
                    f"install {first}, or change run_cmd for runner '{r['name']}' in qa.runners.yaml",
                    manual=True)

    return items


FOR_NODES = {
    "design": {"always", "design"},
    "automation": {"always", "design", "automation"},
    "execution": {"always", "design", "automation", "execution"},
    "report": {"always", "design"},
}


def scope_of(item: dict, target: str) -> str:
    """Whether this item is blocking or advisory for this stage."""
    if item["needed"] == "optional":
        return "optional"
    if target == "all":
        return "required" if item["needed"] in {"always", "design"} else "advanced"
    return "required" if item["needed"] in FOR_NODES[target] else "not needed yet"


def install_one(item: dict) -> bool:
    cid = item["id"]
    if cid == "pyyaml":
        if not VENV_PY.exists():
            print("  -> create .venv")
            rc, out = sh([PY, "-m", "venv", str(VENV)])
            if rc != 0:
                print(out)
                return False
        print(f"  → {VENV_PY} -m pip install -U pyyaml")
        rc, out = sh([str(VENV_PY), "-m", "pip", "install", "-U", "pyyaml"], timeout=300)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid.startswith("runner-py-"):
        mod = cid[len("runner-py-"):]
        target = str(VENV_PY) if VENV_PY.exists() else PY
        print(f"  → {target} -m pip install -U {mod}")
        rc, out = sh([target, "-m", "pip", "install", "-U", mod], timeout=600)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "pytest":
        target = str(VENV_PY) if VENV_PY.exists() else PY
        print(f"  → {target} -m pip install -U pytest")
        rc, out = sh([target, "-m", "pip", "install", "-U", "pytest"], timeout=300)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "tsx":
        print("  -> npm install (resolves within the ranges in package.json)")
        rc, out = sh(["npm", "install", "--no-audit", "--no-fund"], timeout=900)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "playwright-pkg":
        e2e = ROOT / "tests" / "e2e"
        cwd = e2e if (e2e / "package.json").exists() else ROOT
        print(f"  -> npm install inside {cwd.name}")
        rc, out = sh(["npm", "install", "--no-audit", "--no-fund"], cwd=cwd, timeout=900)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid.startswith("playwright-browser-"):
        engine = cid[len("playwright-browser-"):]
        if engine in CHANNEL_BROWSERS:
            print(f"  → {engine} is a channel build: install the vendor browser, then re-run doctor")
            return False
        e2e = ROOT / "tests" / "e2e"
        cwd = e2e if (e2e / "package.json").exists() else ROOT
        print(f"  → npx playwright install --with-deps {engine}")
        rc, out = sh(["npx", "--no-install", "playwright", "install", "--with-deps", engine],
                     cwd=cwd, timeout=1800)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "hrp":
        if shutil.which("go"):
            print("  → go install github.com/httprunner/hrp@latest")
            rc, out = sh(["go", "install", "github.com/httprunner/hrp@latest"], timeout=900)
            print("   " + (out.splitlines() or [""])[-1])
            return rc == 0
        if shutil.which("brew"):
            print("  → brew install hrp")
            rc, out = sh(["brew", "install", "hrp"], timeout=1800)
            print("   " + (out.splitlines() or [""])[-1])
            return rc == 0
        print("  ! no go / brew found, cannot install automatically; write API cases in pytest instead")
        return False
    print(f"  ! {item['name']} must be installed by hand: {item['fix']}")
    return False


def _w(text: str) -> int:
    """Display width: CJK and full-width symbols take two columns."""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(width - _w(text), 0)


def print_table(items: list[dict], target: str) -> None:
    rows = []
    for it in items:
        scope = scope_of(it, target)
        mark = OK if it["ok"] else (MISSING if scope == "required" else OPTIONAL)
        rows.append((mark, it["name"], scope, it["detail"]))
    w1 = max(_w(r[1]) for r in rows) + 2
    w2 = max(_w(r[2]) for r in rows) + 2
    print("  " + _pad("item", w1) + _pad("level", w2) + "status")
    for mark, name, scope, detail in rows:
        print(f"{mark} " + _pad(name, w1) + _pad(scope, w2) + detail)


def main() -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--for", dest="target", default="all",
                    choices=["all", "design", "automation", "execution", "report"],
                    help="check only the dependencies one stage needs")
    ap.add_argument("--install", action="store_true", help="install whatever is missing, then re-check")
    ap.add_argument("--json", action="store_true", help="emit machine-readable output")
    ap.add_argument("--quiet", action="store_true", help="print the conclusion only")
    args = ap.parse_args()

    items = check_items()
    blocking = [it for it in items if not it["ok"] and scope_of(it, args.target) == "required"]
    if args.target in {"all", "execution"} and _runners.names_with_layer(RUNNERS, "api"):
        by_id = {it["id"]: it for it in items}
        api_ready = any(it["ok"] for it in items
                        if it["id"] in {"pytest", "hrp"} or it["id"].startswith("runner-"))
        if not api_ready:
            items.append({
                "id": "api-runner", "name": "API runner (pytest or hrp)",
                "needed": "execution", "ok": False,
                "detail": "neither is present, API cases cannot run",
                "fix": ".venv/bin/pip install -U pytest    # or go install github.com/httprunner/hrp@latest",
                "manual": True,
            })
            blocking.append(items[-1])

    if args.json:
        print(json.dumps({
            "target": args.target,
            "ok": not blocking,
            "blocking": [it["id"] for it in blocking],
            "items": [{k: it[k] for k in ("id", "name", "ok", "needed", "detail", "fix", "manual")} for it in items],
        }, ensure_ascii=False, indent=2))
        return 0 if not blocking else 1

    if not args.quiet:
        print(f"qa-flow environment check (stage: {args.target})")
        print()
        print_table(items, args.target)
        print()

    if args.install:
        todo = [it for it in items if not it["ok"] and it["needed"] != "optional"]
        done_action: set[str] = set()
        if not todo:
            print("nothing missing to install")
        for it in todo:
            action = "npm install" if it["id"] in {"tsx", "playwright-pkg"} else it["id"]
            if action in done_action:
                continue
            done_action.add(action)
            print(f"[install] {it['name']}")
            install_one(it)
        items = check_items()
        blocking = [it for it in items if not it["ok"] and scope_of(it, args.target) == "required"]
        print()
        if not args.quiet:
            print_table(items, args.target)
            print()

    if blocking:
        print("missing required items:")
        for it in blocking:
            print(f"  - {it['name']}：{it['fix']}")
        print()
        print("install, then run again: scripts/qa.sh doctor --for " + args.target)
        return 1

    print("environment ready. continue with: " + "scripts/qa.sh init <feature> for a new requirement, or scripts/qa.sh status <feature> for an existing one")
    return 0


if __name__ == "__main__":
    sys.exit(main())
