#!/usr/bin/env python3
"""qa-doctor：跑流程之前先把环境查清楚。

设计目标只有一个：**不要让人跑到一半才发现缺东西**。所以它按节点分组判定——
设计阶段只要求 python 与 PyYAML，写到 automation 才要求 node/tsx，真跑 execution
才要求 Playwright 浏览器或接口 runner。缺什么就给出可直接粘贴的命令，
`--install` 会按最新版本装（缺 venv 就建 venv，缺依赖就 -U / @latest）。

用法：
    scripts/qa.sh doctor                     # 查全量，必需项缺失才返回非零
    scripts/qa.sh doctor --for execution     # 只查真跑要用的那几样
    scripts/qa.sh doctor --install           # 缺什么装什么，装完复查
    python3 scripts/qa-doctor.py --json      # 给代理读的结构化输出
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

ROOT = Path(__file__).resolve().parent.parent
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


def playwright_browsers() -> list[str]:
    found: list[str] = []
    for d in cache_dirs():
        if not d.is_dir():
            continue
        for entry in d.iterdir():
            if entry.is_dir() and entry.name.startswith(("chromium", "playwright")):
                found.append(entry.name)
    return sorted(found)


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

    # —— 必需 ——
    v = sys.version_info
    add("python", f"python3 ≥ {REQ_PY}",
        "always", (v.major, v.minor) >= tuple(int(x) for x in REQ_PY.split(".")),
        f"当前 {v.major}.{v.minor}.{v.micro}",
        f"装 python {REQ_PY}+（macOS: brew install python@3.12）", manual=True)

    yaml_ok = py_has("yaml")
    yaml_venv = VENV_PY.exists() and py_has("yaml", str(VENV_PY))
    add("pyyaml", "PyYAML",
        "design", yaml_ok or yaml_venv,
        "已装" if yaml_ok else ("只在 .venv 里" if yaml_venv else "未安装"),
        "python3 -m venv .venv && .venv/bin/pip install -U pyyaml",
        manual=False)

    add("git", "git",
        "always", shutil.which("git") is not None,
        (sh(["git", "-v"])[1].splitlines() or ["?"])[0],
        "装 git（几乎都自带）", manual=True)

    # —— automation 起需要 ——
    node_ok = False
    node_detail = "未安装"
    node_bin = shutil.which("node")
    if node_bin:
        rc, out = sh([node_bin, "-v"])
        m = re.search(r"v(\d+)", out)
        if rc == 0 and m:
            major = int(m.group(1))
            node_ok = major >= REQ_NODE
            node_detail = f"{out}（要求 ≥ {REQ_NODE}）"
    add("node", f"Node ≥ {REQ_NODE}",
        "automation", node_ok, node_detail,
        "brew install node@20 或 nvm install 20", manual=True)

    npm_ok = shutil.which("npm") is not None
    add("npm", "npm",
        "automation", npm_ok, sh(["npm", "-v"])[1] if npm_ok else "未安装",
        "随 Node 安装", manual=True)

    tsx_path = ROOT / "node_modules" / ".bin" / "tsx"
    add("tsx", "tsx（TS 规则脚本）",
        "automation", tsx_path.exists(),
        "node_modules/.bin/tsx 存在" if tsx_path.exists() else "未安装（npm ci 会装）",
        "npm ci    # 已在 package.json 锁定", manual=False)

    pytest_ok = py_has("pytest") or (VENV_PY.exists() and py_has("pytest", str(VENV_PY)))
    add("pytest", "pytest",
        "automation" if repo_uses_py_api() else "optional", pytest_ok,
        "已装" if pytest_ok else "未安装",
        ".venv/bin/pip install -U pytest", manual=False)

    # —— execution 起需要 ——
    pw_dirs = [ROOT / "node_modules", ROOT / "tests" / "e2e" / "node_modules"]
    pw_pkg = any((d / "@playwright" / "test").exists() or (d / "playwright").exists() for d in pw_dirs)
    pw_fix = "cd tests/e2e && npm ci" if (ROOT / "tests" / "e2e" / "package.json").exists() else "npm install"
    add("playwright-pkg", "Playwright 包",
        "execution" if repo_uses_ui() else "optional", pw_pkg,
        "已装（tests/e2e 或根 node_modules）" if pw_pkg else "未安装",
        pw_fix, manual=False)

    browsers = playwright_browsers()
    add("playwright-browsers", "Playwright 浏览器",
        "execution" if repo_uses_ui() else "optional", bool(browsers),
        ", ".join(browsers[:3]) if browsers else "缓存目录里没有 chromium",
        "npx playwright install --with-deps chromium", manual=False)

    add("k6", "k6（压测）",
        "execution" if repo_uses_load() else "optional",
        shutil.which("k6") is not None,
        shutil.which("k6") or "未安装（只影响声明了 performance 的 feature）",
        "brew install k6    # Linux 用官方二进制或包管理器", manual=True)

    qaenv = ROOT / "qa.env"
    add("qaenv", "qa.env 配置",
        "execution", qaenv.exists(),
        "已创建" if qaenv.exists() else "未创建（被测站点、账号、接口地址都从这里读）",
        "cp qa.env.example qa.env    # 再填被测环境", manual=True)

    add("hrp", "HTTPRunner（hrp）",
        "optional",
        shutil.which("hrp") is not None,
        shutil.which("hrp") or ("未安装（接口用例可用 pytest 写，二选一）" if repo_uses_yaml_api() else "未安装（可忽略）"),
        "go install github.com/httprunner/hrp@latest    # 或 brew install hrp", manual=True)

    return items


FOR_NODES = {
    "design": {"always", "design"},
    "automation": {"always", "design", "automation"},
    "execution": {"always", "design", "automation", "execution"},
    "report": {"always", "design"},
}


def scope_of(item: dict, target: str) -> str:
    """展示用：这条在本轮算必需还是仅提示。"""
    if item["needed"] == "optional":
        return "可选"
    if target == "all":
        return "必需" if item["needed"] in {"always", "design"} else "进阶"
    return "必需" if item["needed"] in FOR_NODES[target] else "暂不需要"


def install_one(item: dict) -> bool:
    cid = item["id"]
    if cid == "pyyaml":
        if not VENV_PY.exists():
            print("  → 创建 .venv")
            rc, out = sh([PY, "-m", "venv", str(VENV)])
            if rc != 0:
                print(out)
                return False
        print(f"  → {VENV_PY} -m pip install -U pyyaml")
        rc, out = sh([str(VENV_PY), "-m", "pip", "install", "-U", "pyyaml"], timeout=300)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "pytest":
        target = str(VENV_PY) if VENV_PY.exists() else PY
        print(f"  → {target} -m pip install -U pytest")
        rc, out = sh([target, "-m", "pip", "install", "-U", "pytest"], timeout=300)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "tsx":
        print("  → npm install（按 package.json 的版本区间取最新）")
        rc, out = sh(["npm", "install", "--no-audit", "--no-fund"], timeout=900)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "playwright-pkg":
        e2e = ROOT / "tests" / "e2e"
        cwd = e2e if (e2e / "package.json").exists() else ROOT
        print(f"  → 在 {cwd.name} 下 npm install")
        rc, out = sh(["npm", "install", "--no-audit", "--no-fund"], cwd=cwd, timeout=900)
        print("   " + (out.splitlines() or [""])[-1])
        return rc == 0
    if cid == "playwright-browsers":
        print("  → npx playwright install --with-deps chromium")
        rc, out = sh(["npx", "--no-install", "playwright", "install", "--with-deps", "chromium"], timeout=1800)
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
        print("  ! 没有 go / brew，无法自动安装；改用 pytest 写接口用例即可")
        return False
    print(f"  ! {item['name']} 需要手动装：{item['fix']}")
    return False


def _w(text: str) -> int:
    """显示宽度：CJK 与全角符号占两列。"""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(width - _w(text), 0)


def print_table(items: list[dict], target: str) -> None:
    rows = []
    for it in items:
        scope = scope_of(it, target)
        mark = OK if it["ok"] else (MISSING if scope == "必需" else OPTIONAL)
        rows.append((mark, it["name"], scope, it["detail"]))
    w1 = max(_w(r[1]) for r in rows) + 2
    w2 = max(_w(r[2]) for r in rows) + 2
    print("  " + _pad("检查项", w1) + _pad("级别", w2) + "状态")
    for mark, name, scope, detail in rows:
        print(f"{mark} " + _pad(name, w1) + _pad(scope, w2) + detail)


def main() -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--for", dest="target", default="all",
                    choices=["all", "design", "automation", "execution", "report"],
                    help="只校验某个阶段需要的依赖")
    ap.add_argument("--install", action="store_true", help="缺什么装什么，装完复查")
    ap.add_argument("--json", action="store_true", help="输出机器可读结果")
    ap.add_argument("--quiet", action="store_true", help="只输出结论")
    args = ap.parse_args()

    items = check_items()
    blocking = [it for it in items if not it["ok"] and scope_of(it, args.target) == "必需"]
    if args.target in {"all", "execution"} and repo_uses_api():
        by_id = {it["id"]: it for it in items}
        if not by_id["pytest"]["ok"] and not by_id["hrp"]["ok"]:
            items.append({
                "id": "api-runner", "name": "接口 runner（pytest 或 hrp）",
                "needed": "execution", "ok": False,
                "detail": "两者都没有，接口用例无法执行",
                "fix": ".venv/bin/pip install -U pytest    # 或 go install github.com/httprunner/hrp@latest",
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
        print(f"qa-flow 环境自检（阶段：{args.target}）")
        print()
        print_table(items, args.target)
        print()

    if args.install:
        todo = [it for it in items if not it["ok"] and it["needed"] != "optional"]
        done_action: set[str] = set()
        if not todo:
            print("没有缺失项需要安装")
        for it in todo:
            action = "npm install" if it["id"] in {"tsx", "playwright-pkg"} else it["id"]
            if action in done_action:
                continue
            done_action.add(action)
            print(f"[安装] {it['name']}")
            install_one(it)
        items = check_items()
        blocking = [it for it in items if not it["ok"] and scope_of(it, args.target) == "必需"]
        print()
        if not args.quiet:
            print_table(items, args.target)
            print()

    if blocking:
        print("缺少必需项：")
        for it in blocking:
            print(f"  - {it['name']}：{it['fix']}")
        print()
        print("装完再回来跑一遍：scripts/qa.sh doctor --for " + args.target)
        return 1

    print("环境就绪。可以继续：" + "scripts/qa.sh init <feature>（新需求）或 scripts/qa.sh status <feature>（已有需求）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
