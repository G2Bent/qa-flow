#!/usr/bin/env python3
"""
baseline — 行为快照 + 差分门禁（零枚举回归检测）。

为什么要它（2026-08-19 复盘结论）：
  漏测 = 用例集合 ⊂ 应测集合。而「应测集合」不可枚举 —— 靠不断补用例类型永远差一个
  没想到的形状。唯一对**未知形状**也有效的机制是差分：
      不声明「应该怎样」，只声明「需求没说要变的，就必须不变」。
  这不需要任何人列举用例。

  实证：demo-b 那个线上 bug（Specific→All 切换后其他 status 不推）——
  配置读模型完全干净，任何"改完回读配置"的检查都判 PASS；但**行为快照**会立刻暴露。
  TC-WEM-001 早就写了「迁移前后逐 endpoint 推送结果完全一致」，从没真跑过，
  因为缺的就是这个工具。

用法：
  # 开发前抓基线
  python3 scripts/baseline.py capture <feature> --label before
  # 开发后再抓，并与基线 diff（非白名单差异 → exit 1）
  python3 scripts/baseline.py capture <feature> --label after
  python3 scripts/baseline.py diff <feature> --from before --to after

  # 只跑只读 probe（默认）；带上 --include-mutating 才跑会造数的 probe
  python3 scripts/baseline.py capture <feature> --label before --include-mutating

probe 声明：tests/qa/functional/<feature>/00-baseline-probes.yaml
预期变更白名单：同文件的 expected_changes（或 --expect 传入 probe_id / 路径前缀）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 默认洗掉的易变值 —— 否则每次快照都不同，diff 全是噪音。
# 只洗「形态固定但值每次不同」的东西，不洗业务值。
DEFAULT_SCRUB = [
    (r"\b[0-9a-f]{32}\b", "<ID32>"),
    (r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<UUID>"),
    (r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?", "<TS>"),
    (r"\b\d{4}-\d{2}-\d{2}\b", "<DATE>"),
]


SENSITIVE_VAR_RE = re.compile(r"(token|secret|password|passwd|api[_-]?key|session|cookie)", re.I)


def redact_vars(variables: dict[str, str]) -> dict[str, str]:
    """快照会入库，变量里的令牌/密码一律不落盘。

    名字命中敏感词的直接替换成 <REDACTED>，其余值仍过一遍默认脱敏正则 ——
    有人把令牌塞进 base_url 里也能兜住。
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
    """login+interactive zsh：拿得到 API_TOKEN 等本地 env；部分 CLI 输出走 stderr。"""
    p = subprocess.run(["zsh", "-lic", cmd], capture_output=True, text=True, timeout=timeout)
    return p.stdout if p.stdout.strip() else p.stderr


# ---------------------------------------------------------------------------
# 规范化：让两次快照可比
# ---------------------------------------------------------------------------

def jpath(obj, path: str):
    """极简 jq 路径：.a.b[0].c —— 够用，不引依赖。"""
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
    """规范化：挑字段 / 稳定排序 / 递归排序标量列表 —— 消除顺序与无关字段噪音。

    关键：声明了 sort_by 的对象列表会转成**以该字段值为 key 的映射**，而不是数组。
    否则一旦新增/删除一个元素，后面所有数组下标平移，diff 会炸出一堆假差异；
    转成映射后，新增只多一个 key，其余元素的路径不变，且路径自带业务标识
    （`demo-b-config-shape.2024-07.xxx` 而不是 `[3].xxx`）。
    """
    if isinstance(value, list):
        items = [canon(v, keep) for v in value]
        if sort_by and items and all(isinstance(i, dict) for i in items):
            keyed = {}
            for i, it in enumerate(items):
                k = it.get(sort_by)
                k = json.dumps(k, sort_keys=True, default=str) if isinstance(k, (dict, list)) else str(k)
                if k in keyed:               # key 撞了就退化成带序号，避免静默丢数据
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
    """从命令输出里取出 JSON 载荷，容忍 shell 启动横幅/告警混在输出里。

    login shell（zsh）的 oh-my-zsh 主题缺失、conda/direnv 提示等都会混进输出，
    整段 json.loads 直接失败 —— 于是 probe 退化成「按行文本」、extract 拿到 None，
    两张快照永远相等，差分门禁静默失效。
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
    # pretty-print 的多行 JSON：从最后一个 '{' / '[' 起截断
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
    # 支持 runner 的 {status_code, body:"<json>"} 信封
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
        # 非 JSON：退化成按行文本快照（仍可 diff）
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
    """摊平成 path -> scalar，便于精确定位差异位置。"""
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
    """返回 (unexpected, expected_hits)；每项 = (path, before, after)。"""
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
            classify(f"{pid}", "<probe 不存在>", "<新增 probe>")
            continue
        if pid not in pb:
            classify(f"{pid}", "<probe 存在>", "<probe 消失>")
            continue
        fa, fb = flatten(pa[pid]["value"]), flatten(pb[pid]["value"])
        for key in sorted(set(fa) | set(fb)):
            va, vb = fa.get(key, "<缺失>"), fb.get(key, "<缺失>")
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
        sys.exit(f"[ERR] 缺 probe 声明：{os.path.relpath(p, REPO_ROOT)}\n"
                 f"      行为快照需要声明「抓什么」；见 tests/qa/_BASELINE-GUIDE.md")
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
        print(f"  [skip] 会造数的 probe（加 --include-mutating 才跑）: {', '.join(skipped)}")

    os.makedirs(snap_dir(args.feature), exist_ok=True)
    out = {"feature": args.feature, "label": args.label, "vars": redact_vars(variables),
           "skipped_mutating": skipped, "probes": results}
    with open(snap_path(args.feature, args.label), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2, sort_keys=True, default=str)
    print(f"  已存: {os.path.relpath(snap_path(args.feature, args.label), REPO_ROOT)}")
    return 0


def cmd_diff(args):
    spec = load_spec(args.feature)
    for label in (args.from_label, args.to_label):
        if not os.path.exists(snap_path(args.feature, label)):
            sys.exit(f"[ERR] 缺快照 `{label}`：先跑 capture --label {label}")
    a = json.load(open(snap_path(args.feature, args.from_label), encoding="utf-8"))
    b = json.load(open(snap_path(args.feature, args.to_label), encoding="utf-8"))

    expected = list(spec.get("expected_changes") or []) + list(args.expect or [])
    unexpected, hits = diff_snapshots(a, b, expected)

    print(f"--- baseline diff --- {args.feature}: {args.from_label} → {args.to_label}")
    print(f"  预期变更白名单 {len(expected)} 条；命中 {len(hits)} 处；**非预期差异 {len(unexpected)} 处**")
    if hits:
        print("\n  ✅ 预期内变更（白名单命中）：")
        for path, x, y in hits[:20]:
            print(f"    {path}\n        {x!r} → {y!r}")
    if unexpected:
        print("\n  ❌ 非预期行为变更（需求没说要变，但变了）：")
        for path, x, y in unexpected[:40]:
            print(f"    {path}\n        {x!r} → {y!r}")
        if len(unexpected) > 40:
            print(f"    …另有 {len(unexpected)-40} 处")
    else:
        print("\n  ✅ 无非预期差异")

    if args.out:
        out = os.path.join(REPO_ROOT, args.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        lines = [f"# 行为差分报告 — {args.feature}", "",
                 f"> `{args.from_label}` → `{args.to_label}`　｜　非预期差异 **{len(unexpected)}** 处｜预期内 {len(hits)} 处", ""]
        lines += ["## 非预期行为变更（需求没说要变）", ""]
        if unexpected:
            lines += ["| 位置 | 变更前 | 变更后 |", "|---|---|---|"]
            lines += [f"| `{p}` | `{x}` | `{y}` |" for p, x, y in unexpected]
        else:
            lines.append("无 ✅")
        lines += ["", "## 预期内变更（白名单）", ""]
        lines += (["| 位置 | 变更前 | 变更后 |", "|---|---|---|"] +
                  [f"| `{p}` | `{x}` | `{y}` |" for p, x, y in hits]) if hits else ["无"]
        open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print(f"\n  报告: {os.path.relpath(out, REPO_ROOT)}")

    return 1 if unexpected else 0


def main():
    ap = argparse.ArgumentParser(description="行为快照 + 差分门禁")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("capture", help="抓行为快照")
    c.add_argument("feature")
    c.add_argument("--label", required=True, help="快照标签，如 before / after")
    c.add_argument("--var", action="append", help="覆盖 probe 变量，k=v")
    c.add_argument("--include-mutating", action="store_true", help="同时跑会造数的 probe")
    c.set_defaults(func=cmd_capture)

    d = sub.add_parser("diff", help="对比两份快照")
    d.add_argument("feature")
    d.add_argument("--from", dest="from_label", default="before")
    d.add_argument("--to", dest="to_label", default="after")
    d.add_argument("--expect", action="append", help="额外的预期变更路径前缀")
    d.add_argument("--out", help="写出 markdown 差分报告")
    d.set_defaults(func=cmd_diff)

    args = ap.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
