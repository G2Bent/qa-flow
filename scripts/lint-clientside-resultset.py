#!/usr/bin/env python3
"""
lint-clientside-resultset — R5 / §3.2.3b 二选一覆盖闸（automation-common-standards.md）。

数据交互型 Playwright case（筛选/搜索/排序/tab）必须断言「结果集」——服务端形态走网络
断言（R1–R4），客户端形态走 R5（DOM 结果集不变式）。标准是**每条 P0/P1 数据交互 case**，
故本 lint **按 test() 粒度**判定（不是 file 级——file 级会让同一 spec 里某个 case 的断言
「连坐放行」其他弱断言 case，造成 false negative）。

判定（逐个 test）：标题含数据交互关键词的 test，其**自身 body** 若满足下列任一即放行：
  - 网络断言：waitForResponse / waitForRequest / expectGraphQLRequest
  - 结果集断言：调用 expectEveryVisibleRowMatches / visibleRows，或对行/文本做 toHaveCount
  - 豁免：body 内 `// result-set-exempt: <理由>`（或文件头部声明整文件豁免）
否则该 case 判为违规（疑似只验控件存在 / CSS / 单条存在性）。

用法：python3 scripts/lint-clientside-resultset.py [--path tests/e2e/specs] [--json]
退出码：有违规 → 1；干净 → 0。
"""
import argparse
import json
import re
import sys
from pathlib import Path

DATA_KW = re.compile(r"filter|search|sort|\btab\b|\bview\b|筛选|搜索|排序|切换|视图|过滤", re.IGNORECASE)
# 只匹配真正的 test 定义（test( / test.skip|only|fixme|fail(），排除 test.step(/describe(/info( 等
TEST_START = re.compile(r"""\btest(?:\.(?:skip|only|fixme|fail))?\(\s*(['"`])(?P<title>(?:\\.|(?!\1).)*)\1""")
# 网络/响应契约断言信号：直接 waitForResponse/Request，或经 helper 返回 response 后在 test
# body 里断言响应/请求体（response.json() / postDataJSON）——后者覆盖 order 的 applyFilterViaUI 等。
NET = re.compile(r"waitForResponse|waitForRequest|expectGraphQLRequest|\.json\s*\(\s*\)|postDataJSON")
RESULTSET = re.compile(r"expectEveryVisibleRowMatches|visibleRows\s*\(")
# row/text 上的 count 断言（覆盖负向"0 行"/"恰 1 行"等结果集判定）
COUNT_ON_ROWS = re.compile(r"toHaveCount\s*\(")
ROWISH = re.compile(r"getByRole\(\s*['\"]row['\"]|tbody tr|getByText|visibleRows")
EXEMPT = re.compile(r"result-set-exempt\s*:", re.IGNORECASE)


def split_tests(text: str):
    """切成 [(title, body)]；body = 本 test( 到下一个 test( 之间的片段。"""
    starts = [(m.start(), m.group("title")) for m in TEST_START.finditer(text)]
    out = []
    for i, (pos, title) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        out.append((title, text[pos:end], pos))
    return out, (starts[0][0] if starts else len(text))


def body_has_resultset(body: str) -> bool:
    if NET.search(body) or RESULTSET.search(body) or EXEMPT.search(body):
        return True
    # count 断言 + 行/文本定位 = 对结果集的（含负向）断言
    if COUNT_ON_ROWS.search(body) and ROWISH.search(body):
        return True
    return False


def scan_file(p: Path):
    text = p.read_text(encoding="utf-8", errors="ignore")
    tests, first_test_pos = split_tests(text)
    if not tests:
        return []
    # 文件头部（第一个 test 之前）出现 result-set-exempt → 整文件豁免（纯结构 spec）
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
        print("lint-clientside-resultset: ✅ 无违规（每条数据交互 case 都有网络断言 / 结果集断言 / 豁免）")
    else:
        by_file: dict[str, list[str]] = {}
        for v in violations:
            by_file.setdefault(v["file"], []).append(v["test"])
        print(f"lint-clientside-resultset: ⚠️ {len(violations)} 条数据交互 case 疑似违反 R5/二选一闸（按 test 粒度）：")
        for f, tests in by_file.items():
            print(f"  [R5] {f}")
            for t in tests:
                print(f"        · {t[:88]}")
        print("  → 每条加 expectEveryVisibleRowMatches 结果集断言 / 网络断言 / `// result-set-exempt: <理由>`")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
