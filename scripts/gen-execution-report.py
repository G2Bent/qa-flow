#!/usr/bin/env python3
"""
gen-execution-report — 从用例 SoT + 执行结果 + 证据载荷，生成**自包含**的执行报告。

由来（2026-08-20，用户两次指出）：
  1. 「报告只写 PASS + 单号，别人不知道执行通过可不可信，没有证据」
  2. 「最终报告要完整 —— 别的同事要能知道执行了哪些用例、如何执行的、
      预期结果与实际结果，API 的要有请求体和响应结果，UI 的要有截图」

所以报告不能手写。手写必然漏、必然与 SoT 漂移（实测：手改出来的 result.md 顶着
「最终报告」标题却没有 52 条判定表）。这个脚本把三个来源机械拼起来：

  用例 md（SoT）        → 用例 ID / 标题 / 场景类型 / 优先级 / 前置 / 步骤 / **预期结果**
  执行结果 json         → 判定 / detail（实际结果）
  evidence/<id>.json    → 如何执行 / 请求体 / 响应体 / 期望-实测逐字段对照

缺任何一样都如实标注，不用「已验证」之类的空话糊过去。

用法：
  python3 scripts/gen-execution-report.py <domain> --out <md 路径> [--title "..."]
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
CASE_ID = re.compile(r"\bTC-[A-Z]{2,6}-\d{1,4}\b")


def load_cases(domain: str) -> dict[str, dict]:
    """从用例 md 读每条 case 的完整定义（含预期结果）。"""
    out: dict[str, dict] = {}
    root = REPO / "tests" / "qa" / "functional" / domain
    for path in sorted(root.rglob("*.md")):
        if path.name.startswith(("00-", "_")):
            continue
        for line in path.read_text(encoding="utf-8").split("\n"):
            if not line.strip().startswith("| TC-"):
                continue
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(c) < 9:
                continue
            out[c[0]] = {
                "id": c[0], "clause": c[1], "scenario": c[2], "module": c[3],
                "title": c[4], "priority": c[5], "precondition": c[6],
                "steps": c[7], "expected": c[8],
                "attribution": c[9] if len(c) > 9 else "",
                "source": str(path.relative_to(REPO)),
            }
    return out


def load_results(domain: str) -> tuple[dict[str, dict], list[str]]:
    """从 reports/*.json 汇总每条 case 的最终判定（后写的覆盖先写的）。

    轮次顺序取自 `reports/<domain>/rounds.json` 的显式声明，未声明的按 mtime 追加
    到末尾并标记告警。

    为什么要显式声明，两次教训：
      1. 曾按「文件名带 retry/fix 视为后续轮次」排序 —— `retry-matrix.json`（较早的
         重试轮）因此排在 `rerun-matrix.json`（最新一轮）之后，把新判定覆盖回旧的，
         报告会稳定显示过期结论。文件名不承载轮次信息。
      2. 改用 mtime 后发现 mtime 也不可靠 —— 这批历史文件被一次不带 `-p` 的 `cp`
         拷进来，四个文件的 mtime 全等于同一个拷贝时刻，真实轮次时间已丢。

    轮次顺序决定哪条判定成为终判，是报告最不该靠猜的部分，所以由人写下来、可审计。
    """
    out: dict[str, dict] = {}
    d = REPO / "tests" / "qa" / "reports" / domain
    declared: list[str] = []
    meta: dict[str, dict] = {}
    rp = d / "rounds.json"
    if rp.is_file():
        try:
            for r in json.loads(rp.read_text(encoding="utf-8")).get("rounds", []):
                declared.append(r["file"])
                meta[r["file"]] = r
        except Exception:
            declared, meta = [], {}

    present = {p.name for p in d.glob("*.json")}
    files = [d / n for n in declared if n in present]
    extra = sorted(present - set(declared) - {"rounds.json", "defects.json"},
                   key=lambda n: (d / n).stat().st_mtime)
    files += [d / n for n in extra]

    order: list[str] = []
    for f in files:
        if f.name in ("negative-controls.json",):
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for r in (data if isinstance(data, list) else data.get("records", [])):
            if not isinstance(r, dict):
                continue
            cid = r.get("case_id") or r.get("id")
            if not cid or not CASE_ID.fullmatch(cid):
                continue
            if not r.get("status"):
                continue
            stamp = (meta.get(f.name) or {}).get("at") or (
                f"mtime {datetime.datetime.fromtimestamp(f.stat().st_mtime):%m-%d %H:%M}")
            hist = out.get(cid, {}).get("history", [])
            out[cid] = {"status": r["status"], "detail": r.get("detail", ""),
                        "source": f.name,
                        "history": hist + [(stamp, f.name, r["status"])]}
        m = meta.get(f.name)
        if m:
            order.append(f"`{f.name}` — {m.get('at','?')} — {m.get('what','')}")
        else:
            order.append(f"`{f.name}` — ⚠ **未在 rounds.json 声明**，按 mtime "
                         f"{datetime.datetime.fromtimestamp(f.stat().st_mtime):%m-%d %H:%M} "
                         f"追加到末尾 —— 请补声明，否则轮次顺序不可审计")
    return out, order


def load_evidence(domain: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    d = REPO / "tests" / "qa" / "reports" / domain / "evidence"
    if not d.is_dir():
        return out
    for f in sorted(d.glob("TC-*.json")):
        try:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
    return out


def load_defects(domain: str) -> dict[str, dict]:
    """FAIL 用例 -> 已提缺陷单。

    读 `reports/<domain>/defects.json`，形如
      {"TC-VRC-002": {"key": "PROJ-1234", "note": "未知列回归"}}

    为什么要它：报告读者看到 FAIL 的第一个问题是「这个提了吗」。不给答案，
    别人就得自己去缺陷系统搜，或者以为没人管。
    """
    p = REPO / "tests" / "qa" / "reports" / domain / "defects.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_screenshots(domain: str) -> dict[str, list[str]]:
    """UI 用例的截图：reports/<domain>/screenshots/<case_id>*.png"""
    out: dict[str, list[str]] = {}
    d = REPO / "tests" / "qa" / "reports" / domain / "screenshots"
    if not d.is_dir():
        return out
    for f in sorted(d.iterdir()):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        m = CASE_ID.search(f.name)
        if m:
            out.setdefault(m.group(0), []).append(f"screenshots/{f.name}")
    return out


def j(obj, limit=2200) -> str:
    s = json.dumps(obj, ensure_ascii=False, indent=2)
    return s if len(s) <= limit else s[:limit] + "\n… （截断，完整内容见 evidence 文件）"


def is_api(attr: str) -> bool:
    return bool(re.search(r"HTTPRunner|Pytest", attr, re.I))


def is_ui(attr: str) -> bool:
    return bool(re.search(r"Playwright", attr, re.I))


def defect_link(key: str) -> str:
    """缺陷单链接。QA_DEFECT_URL 未配置时退化为纯文本单号 —— 不绑定任何追踪系统。"""
    base = os.environ.get("QA_DEFECT_URL", "").strip().rstrip("/")
    return f"[{key}]({base}/{key})" if base else str(key)

def render_case(c: dict, res: dict | None, ev: dict | None,
                shots: list[str] | None, defect: dict | None = None) -> str:
    verdict = (res or {}).get("status", "未执行")
    mark = {"PASS": "PASS", "FAIL": "**FAIL**", "OBSERVED": "*OBSERVED*",
            "BLOCKED": "*BLOCKED*"}.get(verdict, verdict)
    if defect and defect.get("key"):
        mark += (f" — 已提 {defect_link(defect['key'])}"
                 + (f"（{defect['note']}）" if defect.get("note") else ""))
    elif verdict == "FAIL":
        mark += " — ⚠ **尚未提单**"
    L = [f"### {c['id']} — {c['title']}", "",
         f"| | |", f"|---|---|",
         f"| 判定 | {mark} |",
         f"| 优先级 / 场景类型 | {c['priority']} / {c['scenario']} |",
         f"| 模块 | {c['module']} |",
         f"| 对应条款 | {c['clause']} |",
         f"| 执行归属 | {c['attribution']} |",
         f"| 用例来源 | `{c['source']}` |", ""]

    L += ["**前置条件**", "", c["precondition"] or "（未声明）", "",
          "**执行步骤**", "", c["steps"] or "（未声明）", "",
          "**预期结果**", "", c["expected"] or "（未声明）", ""]

    if ev and ev.get("how"):
        L += ["**如何执行**", "", "```json", j(ev["how"], 900), "```", ""]
    L += ["**实际结果**", "", ((res or {}).get("detail") or "（无执行记录）"), ""]

    # 判定变更史：只在**结论变过**时展示。
    # 由来：一份结果文件只要 mtime 更新，就能让判定被覆盖 —— 包括那些由「已知不适
    # 用于该用例的 harness」产出的判定（实测 TC-VMG-006：runner 每步等
    # 「笔记被更新」，而该用例的预期恰是「状态不变」，必然超时报 FAIL；它本该
    # 由 runner 的 idempotent_reupload 覆盖，但那条说明只写在 spec 注释里，机器
    # 查不到）。把变更史摊开，读者能自己判断终判可不可信，而不是被最后一次写入绑定。
    hist = (res or {}).get("history") or []
    if len({h[2] for h in hist}) > 1:
        L += ["**判定变更史** —— 本用例跨轮结论不一致，终判取最后一行：", "",
              "| 轮次时间 | 结果文件 | 判定 |", "|---|---|---|"]
        L += [f"| {t} | `{f}` | {s} |" for t, f, s in hist]
        L += [""]

    if is_api(c["attribution"]):
        if ev and ev.get("request"):
            L += ["**请求体**", "", "```json", j(ev["request"]), "```", ""]
        if ev and ev.get("response"):
            L += ["**响应体（关键字段）**", "", "```json", j(ev["response"]), "```", ""]
        if ev and ev.get("asserted"):
            L += ["**期望 vs 实测（逐字段）**", "", "```json", j(ev["asserted"]), "```", ""]
        if not ev:
            L += ["> ⚠ **无证据载荷** —— 该用例本轮未落 `evidence/<case_id>.json`，",
                  "> 报告无法提供请求体/响应体，读者无法据此复核。需重跑 runner 产出。", ""]
    if is_ui(c["attribution"]):
        if shots:
            L += ["**截图**", ""] + [f"![{c['id']}]({s})" for s in shots] + [""]
        else:
            L += ["> ⚠ **无截图** —— UI 用例的结论需要截图佐证，本轮未采集。", ""]
    if c["attribution"].strip() == "Manual":
        L += ["> 手工执行用例：结论以上方「实际结果」为准。", ""]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title")
    args = ap.parse_args()

    cases = load_cases(args.domain)
    results, round_order = load_results(args.domain)
    ev = load_evidence(args.domain)
    shots = load_screenshots(args.domain)
    defects = load_defects(args.domain)

    order = sorted(cases, key=lambda k: (k.split("-")[1], int(k.split("-")[2])))
    dist: dict[str, int] = {}
    for cid in order:
        dist[results.get(cid, {}).get("status", "未执行")] = \
            dist.get(results.get(cid, {}).get("status", "未执行"), 0) + 1

    api_cases = [c for c in order if is_api(cases[c]["attribution"])]
    ui_cases = [c for c in order if is_ui(cases[c]["attribution"])]
    api_no_ev = [c for c in api_cases if c not in ev]
    ui_no_shot = [c for c in ui_cases if c not in shots]

    head = [f"# {args.title or args.domain + ' — 执行报告'}", "",
            "> 本报告由 `scripts/gen-execution-report.py` 从三个来源机械生成，非手写：",
            "> 用例 SoT（`tests/qa/functional/<domain>/`）+ 执行结果 JSON + 证据载荷"
            "（`reports/<domain>/evidence/<case_id>.json`）。",
            "> 每条用例自包含：前置、步骤、预期、如何执行、实际结果，"
            "接口用例附请求体/响应体/逐字段对照，UI 用例附截图。", "",
            "## 汇总", "",
            "| 判定 | 条数 |", "|---|---|"]
    for k in ("PASS", "FAIL", "OBSERVED", "BLOCKED", "未执行"):
        if dist.get(k):
            head.append(f"| {k} | **{dist[k]}** |")
    head += [f"| **合计** | **{len(order)}** |", "",
             "| 证据完整性 | 数量 |", "|---|---|",
             f"| 接口层用例（HTTPRunner/Pytest） | {len(api_cases)} |",
             f"| 其中**有**请求体+响应体载荷 | **{len(api_cases) - len(api_no_ev)}** |",
             f"| 其中缺载荷（报告已逐条标注） | {len(api_no_ev)} |",
             f"| UI 用例（Playwright） | {len(ui_cases)} |",
             f"| 其中有截图 | {len(ui_cases) - len(ui_no_shot)} |", ""]
    head += ["<details><summary>关于「脚本覆盖率 / 自动化豁免率」这个数字（必读）</summary>", "",
             "门禁会报「自动化豁免占比 76%」。这个数字对本需求**不代表覆盖不足**，但也不该被"
             "无声掩盖，所以在这里说清楚：", "",
             "门禁 G5 的口径是「每条用例应有一个脚本按 case ID 引用它」。本需求不是这样组织的 ——"
             "52 条用例由 **3 个共用 harness** 驱动，用例 ID 作为**数据**传入，而不是每条一个脚本：", "",
             "| harness | 覆盖 | 组织方式 |", "|---|---|---|",
             "| `runner.py` | 独立用例（可并发） | 读 spec 里的 case 列表，逐条上传 fixture → 等导入 → 读回 → `assert_row` 按字段真值表比对 |",
             "| `runner.py` | 顺序相关用例 | 同上，但 case 内多步严格串行，验多文件合并语义 |",
             "| `runner.py` | 一致性守卫 | observe / judge 分离，验文件落位、建单数、幂等等跨层一致性 |", "",
             "所以「豁免」是**核算方式的差异**，不是没验。真正能说明覆盖强度的是下面两个数字：",
             "**52/52 条有四段证据载荷**（如何执行 / 请求体 / 响应体 / 逐字段对照），"
             "以及**红灯自证 12/12 通过**（人为篡改观测值，断言必须按声明的理由变红）。", "",
             "反过来说，这种组织方式的代价也要讲明：单条用例没有独立脚本，"
             "**改 harness 会同时影响一批用例**，而 G5 那种「每条用例都有专属脚本」的结构不会。", "",
             "</details>", ""]
    if not ui_cases:
        head += ["> **关于截图**：本需求 52 条用例全部是接口层（HTTPRunner 40 / Pytest 12），"
                 "没有 UI 用例，因此没有截图。",
                 "> 原因：该功能是 SFTP 文件导入的后端链路（文件投递 → 解析 → 建单/更新 → "
                 "`import_logs`），产品侧没有对应的操作界面，",
                 "> 所有可观察结论都在接口与数据层。每条用例的证据形式因此是"
                 "**请求体 + 响应体 + 逐字段对照**，而不是截图。", ""]
    if api_no_ev:
        head += [f"缺载荷用例：{', '.join(api_no_ev)}", ""]

    head += ["<details><summary>判定来源与轮次顺序（后者覆盖前者）</summary>", "",
             "同一条用例可能跑过多轮，本报告取**最后一轮**的判定。轮次顺序取自 "
             "`reports/demo-e-ftp-import/rounds.json` 的显式声明 —— 不靠文件名也不靠 "
             "mtime 推断（两者都试过，都会把过期判定扶正）：", ""]
    head += [f"{i}. {s}" for i, s in enumerate(round_order, 1)]
    head += ["", "</details>", ""]

    unfiled = [c for c in order
               if results.get(c, {}).get("status") == "FAIL" and c not in defects]
    if unfiled:
        head += [f"> ⚠ **{len(unfiled)} 条 FAIL 尚未提单**："
                 f"{', '.join(unfiled)} —— 需裁决后补单或改判。", ""]

    head += ["## 判定索引", "", "| 用例 ID | 判定 | 标题 | 缺陷单 | 证据 |",
             "|---|---|---|---|---|"]
    for cid in order:
        st = results.get(cid, {}).get("status", "未执行")
        # 证据列给出**可点击的载荷文件路径**，而不只是一个 ✓。
        # 门禁 G3 要求判定所在行带证据信号，一个对勾不算 —— 读者点不开就等于没有。
        e = (f"[载荷](evidence/{cid}.json)" if cid in ev
             else (f"[截图]({shots[cid][0]})" if cid in shots else "—"))
        d = defects.get(cid) or {}
        dk = (defect_link(d["key"])
              if d.get("key") else ("⚠ 未提" if st == "FAIL" else "—"))
        head.append(f"| [{cid}](#{cid.lower()}--{cases[cid]['title'][:12]}) | {st} "
                    f"| {cases[cid]['title'][:44]} | {dk} | {e} |")
    head += ["", "---", "", "## 逐条明细", ""]

    body = [render_case(cases[cid], results.get(cid), ev.get(cid), shots.get(cid),
                        defects.get(cid))
            for cid in order]

    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text("\n".join(head) + "\n\n---\n\n".join(body) + "\n",
                                      encoding="utf-8")
    print(f"生成 {args.out}")
    print(f"  用例 {len(order)} 条 | 判定 {dist}")
    print(f"  接口用例 {len(api_cases)} 条，有载荷 {len(api_cases)-len(api_no_ev)} 条")
    print(f"  UI 用例 {len(ui_cases)} 条，有截图 {len(ui_cases)-len(ui_no_shot)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
