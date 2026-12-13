#!/usr/bin/env python3
"""
qa-gates — flow 层面的通用门禁（feature 无关，零新增声明文件）。

由来（2026-08-19 flow 审计）：
  逐个读 qa.sh 的 validator 后发现，**每个节点的门禁只校验「文档里有没有这个标题」**：
    gap-analysis → 有「差异清单」「风险」「待确认项」三个标题
    case-design  → 有「功能测试用例」标题 + 文中出现「优先级」「执行归属」
    execution    → 有「执行 Profile」「测试执行结果」标题
    report       → 有 5 个标题
  没有任何一个看内容。于是「风险和不覆盖项」写个「无」就能过，整条 flow 对漏测完全透明。
  这跟具体是哪个需求无关 —— 所以修法也必须 feature 无关。

本脚本实现两个通用门禁：

  G1 条款覆盖对账
     需求文档里的条款编号（AC-n / US-n / FLOW-x / REQ-n / SPEC-n）必须被 ≥1 条 case 引用。
     条款来源 = domain 的 00-*.md + 它们用 markdown 链接指向的文档（gap-analysis / PRD），零新增声明。
     - 未被引用     → error（该需求条款无用例守护）
     - 元文档零条款 → error（覆盖率根本算不出来；给条款编号是 gap-analysis 的本职）
     - case 引用了元文档里不存在的条款 → warn（笔误或条款已删）
     - 行内标注「非目标 / 不覆盖 / out-of-scope」的条款 → 记为「声明不覆盖」，不要求用例

  G2 空章节拒收
     「风险和不覆盖项」「待确认项」这类章节，内容只有「无 / N/A / 暂无 / TBD / -」时 → error。
     占位式通过是最廉价的漏测入口。要么列出内容，要么给出理由（写明原因或给出引用链接）。

用法：
  python3 scripts/qa-gates.py clauses <domain> [--strict]
  python3 scripts/qa-gates.py sections <domain> [--strict]
  python3 scripts/qa-gates.py audit-all            # 全部 domain 矩阵
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FUNC_DIR = os.path.join(REPO_ROOT, "tests", "qa", "functional")

# 需求条款编号：各需求习惯不同（demo-e 用 AC-n，demo-b 用 FLOW-x/§x.y，其它用 US-n）
# 负向前瞻 (?<![A-Za-z0-9-]) 是必须的：否则会把用例 ID `TC-AC-002` 里的 `AC-002`
# 当成条款编号，demo-b 一次就误报 13 条（实测踩过）。
# 只认「显式编号的需求 id」。**故意不认 §x.y** —— 实测它会把散文里的文档章节号
# （「见 §4.1」、runbook 自己的 §2.9）当成需求条款，demo-b 一次误报 7 条。
CLAUSE = re.compile(r"(?<![A-Za-z0-9-])(?:AC|US|FLOW|REQ|SPEC)(?:-[A-Za-z]+)*-?0*\d+\b")


def norm_clause(c: str) -> str:
    """归一化成「前缀族-数字」。

    同一条款在不同文档里写法常常不一致（demo-b：scope 文档写 FLOW-002，
    用例写 FLOW-OPS-002）。按「首个字母前缀 + 末尾数字」归并，避免把写法差异
    误报成覆盖缺口。AC-002 / AC-2 同理。
    """
    m = re.match(r"^([A-Za-z]+)(?:-[A-Za-z]+)*-?0*(\d+)$", c)
    return f"{m.group(1).upper()}-{int(m.group(2))}" if m else c.upper()
# 领域自有编号族的自动发现。
# 用一份编号自带领域前缀的需求验证时发现：它的条款编号是
# RULE-XLS-001 / FMT-XLS-001 / GAP-VXLS-001 / FLOW-VXLS-001，全都不在
# CLAUSE 的 5 个内置前缀里 → 23 条真实条款只认出 6 条，却报出「覆盖率 85%」。
# 一个编出来的覆盖率比没有覆盖率更危险，所以必须认领域自己的编号法。
#
# 收紧条件（缺一不可），否则噪音会淹掉信号：
#   - 前缀必须**含连字符**：挡掉 P0/P1（优先级）、G1/B1/Q1（各种标签）等单段前缀
#   - 族内必须有 **≥3 个不同编号**：挡掉散文里一次性提到的编号
#   - 不能以 TC 开头：那是用例 ID
# 按此规则在示例与常见写法上跑：捞出的是 FLOW-* / RULE-* / FMT-* / GAP-*
# 这类真条款族，没有把 P0 / G1 / Q1 之类的标签当成条款。
PREFIX_TOKEN = re.compile(r"(?<![A-Za-z0-9-])([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+?)-0*(\d{1,4})\b")
MIN_FAMILY_MEMBERS = 3

# 引用**别的文档**里的条款（PRD/技术方案/设计稿…）不是本需求要守护的条款。
# 实测 demo-e 的 00-execution-preflight.md 写「须符合 PRD AC-52 的人员访问限制」，
# AC-52 被当成本需求条款 → 报「没有任何 case 引用」的假 error。
EXTERNAL_DOC = re.compile(r"PRD|tech[- ]design|技术方案|设计稿|需求文档|上游|另见")

# 评审 / 预检 / 清单 / runbook 这类**过程文档**不是需求规格，里面的编号是过程条目
# 而不是需求条款。demo-e 的评审文档里有 DR-XXX-001..004 这类发现项编号
# （带 resolved/deferred 状态），被当成需求条款后会报出 4 条假的
# 「无用例守护」。这些文档仍参与 G2 章节检查，只是不作为条款**声明源**。
NON_SPEC_META = re.compile(r"review|preflight|readiness|checklist|runbook|report|handoff", re.I)


def discover_prefixes(texts: list[str]) -> set[str]:
    fam: dict[str, set[int]] = {}
    for text in texts:
        for pre, num in PREFIX_TOKEN.findall(text):
            # TC = 用例 ID；CON = 硬约束锚点 [[CON-x]]，那是 C9（lint-case-design）的职责。
            # 给 RULE-XLS-00x 补 [[CON-RULE-XLS-00x]] 锚点后，G1 曾把 CON-RULE-XLS
            # 当成新条款族，同一条规则被计两次（23 → 30 条），
            # 覆盖率从 68% 假跌到 53%。
            if pre.startswith(("TC", "CON", "OBL")):
                continue
            fam.setdefault(pre, set()).add(int(num))
    return {p for p, nums in fam.items() if len(nums) >= MIN_FAMILY_MEMBERS}


def clause_ids(line: str, extra_prefixes: set[str]) -> list[str]:
    """内置前缀 + 本 domain 自有编号族。"""
    ids = list(CLAUSE.findall(line))
    for pre, num in PREFIX_TOKEN.findall(line):
        if pre in extra_prefixes:
            ids.append(f"{pre}-{num}")
    return ids


# 行内声明「不覆盖」的标记 —— 这类条款不要求用例，但要单独列出来
OUT_OF_SCOPE = re.compile(r"非目标|不覆盖|不测|out[- ]of[- ]scope|超出范围|N/?A（|已废弃")

# G2 要检查的章节（按标题关键词匹配，feature 无关）
GUARDED_SECTIONS = ["风险和不覆盖项", "风险与覆盖缺口", "风险", "待确认项", "待确认问题", "未覆盖", "遗留"]
# 只有这些内容 = 等于没写
PLACEHOLDER = re.compile(r"^(无|暂无|没有|N/?A|NA|None|-{1,3}|—|TBD|待补|待定|/)$", re.I)
# 有理由/引用就算写了
REASON_SIGNAL = re.compile(r"因为|原因|理由|已确认|见 |参见|详见|\[.+\]\(.+\)|批准|waive|豁免")


def domains() -> list[str]:
    if not os.path.isdir(FUNC_DIR):
        return []
    return sorted(d for d in os.listdir(FUNC_DIR)
                  if os.path.isdir(os.path.join(FUNC_DIR, d)) and not d.startswith("_"))


MD_LINK = re.compile(r"\]\(([^)]+\.md)[^)]*\)")


def linked_md(meta_paths: list[str]) -> list[str]:
    """把 00-* 文档里 markdown 链接指向的 .md 也算作条款来源。

    需求条款常常声明在 gap-analysis 产物里（如 demo-b 的
    tests/qa/gap-analysis/demo-b-endpoint-detail.md），而它的文件名与 domain 名
    并不一致（demo-b-notification ≠ demo-b-endpoint-detail），无法按命名约定推导。
    跟着已有的链接走 —— 不需要任何新增声明。
    """
    out = []
    for rel in meta_paths:
        p = os.path.join(REPO_ROOT, rel)
        try:
            text = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for link in MD_LINK.findall(text):
            if link.startswith(("http://", "https://")):
                continue
            tgt = os.path.normpath(os.path.join(os.path.dirname(p), link))
            if tgt.startswith(REPO_ROOT) and os.path.isfile(tgt):
                out.append(os.path.relpath(tgt, REPO_ROOT))
    return sorted(set(out))


def walk_md(root: str):
    for dirpath, _, files in os.walk(root):
        for fn in sorted(files):
            if fn.endswith(".md"):
                yield os.path.join(dirpath, fn)


# ---------------------------------------------------------------------------
# G1
# ---------------------------------------------------------------------------

def g1(domain: str) -> dict:
    root = os.path.join(FUNC_DIR, domain)
    declared: dict[str, str] = {}      # clause -> 出现位置
    out_of_scope: set[str] = set()
    external_ref: dict[str, str] = {}  # 引用别的文档里的条款 → 不计入本需求
    referenced: set[str] = set()
    meta_files, case_files = [], []

    # ---- 第一遍：收齐所有元文档正文，先发现本 domain 自有的编号族 ----
    # 必须先做：不知道 RULE-FTP 是条款族，第二遍就只会认出内置的 5 个前缀。
    meta_texts: dict[str, str] = {}
    case_texts: dict[str, str] = {}
    for path in walk_md(root):
        base = os.path.basename(path)
        rel = os.path.relpath(path, REPO_ROOT)
        text = open(path, encoding="utf-8", errors="ignore").read()
        if base.startswith("00-"):
            meta_texts[rel] = text
        elif not base.startswith("_"):
            case_texts[rel] = text
    for rel in linked_md(list(meta_texts)):
        if rel in meta_texts:
            continue
        try:
            meta_texts[rel] = open(os.path.join(REPO_ROOT, rel), encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
    prefixes = discover_prefixes(list(meta_texts.values()))

    # ---- 第二遍：抽条款 ----
    for rel, text in meta_texts.items():
        meta_files.append(rel)
        if NON_SPEC_META.search(os.path.basename(rel)):
            continue          # 过程文档：不声明条款（仍计入元文档数与 G2 章节检查）
        for line in text.split("\n"):
            ids = clause_ids(line, prefixes)
            if not ids:
                continue
            oos = bool(OUT_OF_SCOPE.search(line))
            # 只在散文里引用外部文档的条款（「须符合 PRD AC-52」）不是本需求条款。
            # 判定要窄：仅当该行点名了外部文档，且该条款的前缀族不是本 domain 的编号族。
            ext = bool(EXTERNAL_DOC.search(line))
            for i in ids:
                fam_own = any(i.startswith(pre + "-") for pre in prefixes)
                i = norm_clause(i)
                if ext and not fam_own and i not in declared:
                    external_ref.setdefault(i, rel)
                    continue
                declared.setdefault(i, rel)
                external_ref.pop(i, None)
                if oos:
                    out_of_scope.add(i)

    for rel, text in case_texts.items():
        has_case = False
        for line in text.split("\n"):
            if line.strip().startswith("| TC-"):
                has_case = True
                referenced |= {norm_clause(i) for i in clause_ids(line, prefixes)}
        if has_case:
            case_files.append(rel)

    required = set(declared) - out_of_scope
    unreferenced = sorted(required - referenced)
    dangling = sorted(referenced - set(declared))
    errors, warns = [], []

    for cid, rel in sorted(external_ref.items()):
        warns.append(f"{rel} 里的 {cid} 判为**引用外部文档的条款**（该行点名了 PRD/技术方案等），"
                     f"不计入本需求覆盖；若它确实是本轮要守护的条款，请在 00-* 里正式登记并补用例")
    if not declared:
        errors.append(
            "需求文档里没有任何条款编号（AC-n / US-n / FLOW-x / REQ-n / SPEC-n）"
            " —— 覆盖率无法计算，漏测不可见。给条款编号是 gap-analysis 的本职工作")
    for c in unreferenced:
        errors.append(f"条款 {c}（声明于 {declared[c]}）没有任何 case 引用 —— 该需求点无用例守护")
    for c in dangling:
        warns.append(f"case 引用了元文档里不存在的条款 {c} —— 笔误，或条款已删但用例没更新")

    return {
        "domain": domain, "declared": len(declared), "out_of_scope": sorted(out_of_scope),
        "required": len(required), "referenced": len(required & referenced),
        "unreferenced": unreferenced, "dangling": dangling,
        "meta_files": len(meta_files), "case_files": len(case_files),
        "prefixes": sorted(prefixes), "external_refs": sorted(external_ref),
        "errors": errors, "warns": warns,
    }


# ---------------------------------------------------------------------------
# G2
# ---------------------------------------------------------------------------

def sections_of(text: str) -> list[tuple[str, str]]:
    """返回 [(标题, 正文)]，正文**包含其子章节**，到同级或更高级标题为止。

    必须包含子章节：实测 demo-a 的「## 风险与覆盖缺口」正文全部写在 `### 4. …` 子章节的
    表格里，若遇到任意级别标题就截断，父章节会被误判为空 —— 一次误报 5 条。
    """
    lines = text.split("\n")
    heads = []  # (行号, 级别, 标题)
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    out = []
    for idx, (ln, lvl, title) in enumerate(heads):
        end = len(lines)
        next_lvl = 0            # 0 = 后面没有标题了
        for ln2, lvl2, _ in heads[idx + 1:]:
            if lvl2 <= lvl:      # 同级或更高级标题 → 本节结束
                end, next_lvl = ln2, lvl2
                break
        out.append((title, "\n".join(lines[ln + 1:end]), lvl, next_lvl))
    return out


def classify_body(body: str, lvl: int, next_lvl: int) -> str:
    """判定章节内容状态。

    区分两件事很重要（否则误报）：
      placeholder   —— 明确写了「无 / N/A / TBD」→ 这才是占位式通过，判 error
      group_header  —— 正文空但紧跟**同级**标题，内容大概率写在同级兄弟节点里
                       （实测 demo-a 的「### 5. 待确认项汇总」后面就是同级的「### 🔴 阻塞项」）
                       → 只判 warn，属于文档结构问题不是漏测
      truly_empty   —— 正文空且后面再无内容 → error
      ok            —— 有内容，或有理由/引用
    """
    lines = [l.strip().lstrip("-*>| ").strip() for l in body.split("\n")]
    lines = [l for l in lines if l and not re.match(r"^[-|: ]+$", l)]
    if lines:
        if REASON_SIGNAL.search(body):
            return "ok"
        return "placeholder" if all(PLACEHOLDER.match(l) for l in lines) else "ok"
    return "group_header" if next_lvl == lvl else "truly_empty"


def g1_g2_for_paths(paths: list[str]) -> dict:
    """不依赖 functional 目录，直接对给定文档跑 G1「有没有条款编号」+ G2「占位章节」。

    2026-08-19 端到端实测发现的致命缺口：全新需求在 gap-analysis 阶段
    `tests/qa/functional/<feature>/` 还不存在（那个目录是 case-design 才建的），
    于是 audit-all 的 domain 列表里没有它 → qa_gate_errors 里 `row is None` → return []
    → **门禁在最需要它的时刻自动关闭**：无条款编号 + 风险写 TBD 也一路放行（已实测放行）。
    这个函数是那条路径的兜底，取材直接用本次提交的 artifact。
    """
    declared: dict[str, str] = {}
    errors, warns = [], []
    checked = 0
    for rel in sorted(set(paths)):
        p = rel if os.path.isabs(rel) else os.path.join(REPO_ROOT, rel)
        try:
            text = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        shown = os.path.relpath(p, REPO_ROOT)
        for line in text.split("\n"):
            if OUT_OF_SCOPE.search(line):
                continue
            for i in CLAUSE.findall(line):
                declared.setdefault(norm_clause(i), shown)
        for title, body, lvl, next_lvl in sections_of(text):
            if not any(k in title for k in GUARDED_SECTIONS):
                continue
            checked += 1
            kind = classify_body(body, lvl, next_lvl)
            if kind == "placeholder":
                errors.append(f"{shown} 的「{title}」只写了占位词（无/N/A/TBD）—— "
                              f"占位式通过是最廉价的漏测入口；要么列出内容，要么写明原因或给出引用")
            elif kind == "truly_empty":
                errors.append(f"{shown} 的「{title}」章节完全没有内容")
            elif kind == "group_header":
                warns.append(f"{shown} 的「{title}」正文为空、内容疑似写在同级兄弟章节里（不阻断）")
    if not declared:
        errors.append("提交的需求文档里没有任何条款编号（AC-n / US-n / FLOW-x / REQ-n / SPEC-n）—— "
                      "覆盖率无法计算、漏测不可见；给条款编号是 gap-analysis 的本职工作")
    return {"declared": sorted(declared), "checked_sections": checked,
            "errors": errors, "warns": warns}


def g2(domain: str) -> dict:
    root = os.path.join(FUNC_DIR, domain)
    errors, warns = [], []
    checked = 0
    metas = [os.path.relpath(p, REPO_ROOT) for p in walk_md(root)
             if os.path.basename(p).startswith("00-")]
    targets = metas + linked_md(metas)
    for rel in sorted(set(targets)):
        path = os.path.join(REPO_ROOT, rel)
        text = open(path, encoding="utf-8", errors="ignore").read()
        for title, body, lvl, next_lvl in sections_of(text):
            if not any(k in title for k in GUARDED_SECTIONS):
                continue
            checked += 1
            kind = classify_body(body, lvl, next_lvl)
            if kind == "placeholder":
                errors.append(f"{rel} 的「{title}」只写了占位词（无/N/A/TBD）—— "
                              f"占位式通过是最廉价的漏测入口；要么列出内容，要么写明原因或给出引用")
            elif kind == "truly_empty":
                errors.append(f"{rel} 的「{title}」章节完全没有内容")
            elif kind == "group_header":
                warns.append(f"{rel} 的「{title}」正文为空、内容疑似写在同级兄弟章节里 —— "
                             f"文档结构问题，建议改成子章节（不阻断）")
    return {"domain": domain, "checked_sections": checked, "errors": errors, "warns": warns}



# ---------------------------------------------------------------------------
# G3 逐条判定 + 证据 / G4 数字自洽
# ---------------------------------------------------------------------------

CASE_ID = re.compile(r"(?<![A-Za-z0-9-])TC-[A-Z]+(?:-[A-Z]+)*-\d{3}[A-Z]?\b")
# 判定词。中文判定必须是**独立记号**（表格单元、加粗、或行尾/标点收尾），
# 否则会把散文当判定：2026-08-20 实测「命中 TC-D-003 的失败前提」被算成一条
# `失败` 判定。反向更危险 —— 只在散文里被提到的用例会被算成「已判定」，虚增判定率，
# 而「逐条判定」这个门禁的全部价值就在于判定率是真的。
_CN_VERDICT = r"通过|失败|阻塞|跳过|未执行"
VERDICT = re.compile(
    r"\b(PASS|FAIL|BLOCKED|SKIP|OBSERVED|N/?A)\b"              # 英文判定：词边界即可
    # OBSERVED = 执行过、行为已记录，但需求未定义期望行为。harness 自己会产出这个
    # 状态；词表里没有它，这类用例就会被判成「未判定」，逼人把需求缺口写成 PASS。
    rf"|\*\*\s*(?:{_CN_VERDICT})\s*\*\*"                     # **通过**
    rf"|\|\s*(?:{_CN_VERDICT})\s*\|"                          # | 通过 |
    rf"|(?:{_CN_VERDICT})(?=\s*(?:$|[|。；;，,、）)】\]]))",      # 行尾或标点收尾
    re.I | re.M)
# 证据信号：链接 / 截图 / 单号 / SQL / 接口回读 / 日志
EVIDENCE = re.compile(r"\[[^\]]+\]\([^)]+\)|\.(?:png|jpg|jpeg|html|json|jsonl|log|csv)\b"
                      r"|`[0-9A-Z]{8,}`|SELECT |trace_id|request_id|接口回读|截图|日志")
# 「用例总数」类数字断言。**必须带「用例」字样** —— 裸「共 N 条」会捞到
# 「共创建 20 条」「共 34 条」，实测一次误报 6 条。
TOTAL_CLAIM = re.compile(r"用例(?:总数|数|共)\D{0,6}(\d{1,5})|共\D{0,4}(\d{1,5})\s*条用例")


def report_files(domain: str) -> list[str]:
    """domain 下的执行/报告类 md（排除合并产物与用例评审）。"""
    root = os.path.join(REPO_ROOT, "tests", "qa", "reports", domain)
    if not os.path.isdir(root):
        return []
    out = []
    for path in walk_md(root):
        base = os.path.basename(path)
        if base in ("ALL-CASES.md",) or base.startswith(("_", "coverage-", "case-review", "BE-ASK")):
            continue
        out.append(os.path.relpath(path, REPO_ROOT))
    return sorted(out)


def sot_case_ids(domain: str) -> set[str]:
    ids = set()
    root = os.path.join(FUNC_DIR, domain)
    for path in walk_md(root):
        base = os.path.basename(path)
        if base.startswith(("00-", "_")):
            continue
        for line in open(path, encoding="utf-8", errors="ignore"):
            s = line.strip()
            if s.startswith("| TC-") and not re.search(r"\[(SUPERSEDED|DEPRECATED)\b", s, re.I):
                ids |= set(CASE_ID.findall(s))
    return ids


def g3(domain: str, reports: list[str] | None = None, profile: str | None = None) -> dict:
    """逐条判定 + 证据。

    formats 差异很大（实测：demo-a 一行一条带 verdict 列；demo-b 是 `TC-A/B/C PASS` 分组），
    所以按「同一行里出现 case id + 判定词」认定，不绑定表格结构。
    """
    files = reports if reports else report_files(domain)
    judged: set[str] = set()
    judged_no_ev: set[str] = set()
    mentioned: set[str] = set()
    verdict_counts: dict[str, int] = {}
    per_case: dict[str, set[str]] = {}
    for rel in files:
        try:
            text = open(os.path.join(REPO_ROOT, rel), encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for line in text.split("\n"):
            ids = set(CASE_ID.findall(line))
            if not ids:
                continue
            mentioned |= ids
            if VERDICT.search(line):
                judged |= ids
                # 证据只在「一行一条」时检查：分组写法（`TC-A/B/C PASS`）的证据
                # 天然不在同一行，一律标记会产生大量无区分度的噪音（demo-b 85/85 全中）
                if len(ids) == 1 and not EVIDENCE.search(line):
                    judged_no_ev |= ids
                m = VERDICT.search(line)
                key = (m.group(0) or "").upper()
                verdict_counts[key] = verdict_counts.get(key, 0) + len(ids)
                for _cid in ids:
                    per_case.setdefault(_cid, set()).add(key)

    # 判定冲突：同一 case 既 PASS 又 FAIL。2026-08-20 实测：两份报告一份判 PASS
    # 一份判 FAIL，分布同时显示两者、judged=1、**零报错** —— 「逐条判定」的结论
    # 因此不唯一，等于没有结论。
    def _pole(v: str) -> str:
        u = v.strip().upper().strip("|* ")
        if u in ("PASS", "通过"):
            return "PASS"
        if u in ("FAIL", "失败"):
            return "FAIL"
        return ""

    conflicts = sorted(c for c, vs in per_case.items()
                       if {"PASS", "FAIL"} <= {_pole(v) for v in vs})

    sot = sot_case_ids(domain)
    unjudged = sorted(sot - judged)
    errors, warns = [], []
    if not files:
        return {"domain": domain, "files": 0, "sot": len(sot), "judged": 0,
                "unjudged": sorted(sot), "no_evidence": [], "errors": [], "warns": [],
                "verdicts": {}}
    # 报告若已把跨轮冲突**显式消歧**，就不该再报「自相矛盾」。
    # 判据：报告里同时出现「判定变更史」表和该用例 ID。这不是放水 —— 它要求的正是
    # 门禁本来索求的东西（标明哪次为准并说明原因），只是换成机器可识别的形式。
    # 不这么做的后果实测过：demo-e 的 5 条冲突全部已在报告里逐条列出轮次与终判，
    # 门禁仍报警 —— 这种消不掉的告警会训练人无视告警。
    disambiguated: set[str] = set()
    for p in (reports or []):
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if "判定变更史" not in txt:
            continue
        for blk in txt.split("### ")[1:]:
            if "判定变更史" not in blk:
                continue
            m = re.match(r"(TC-[A-Z]{2,6}-\d{1,4})", blk)
            if m:
                disambiguated.add(m.group(1))
    if disambiguated:
        conflicts = [c for c in conflicts if c not in disambiguated]

    if conflicts:
        # 跨轮次冲突（修完复测：旧报告 FAIL、新报告 PASS）是正常历史，问题在于
        # 读者分不出哪次为准。沿用 G4 的分档：扫全部历史报告时只 warn，
        # 本轮显式提交的产物里出现冲突才 error —— 那是同一次交付自相矛盾。
        _sink = errors if reports else warns
        _sink.append(f"{len(conflicts)} 条用例的判定自相矛盾（同时存在 PASS 与 FAIL）："
                      f"{', '.join(conflicts[:6])}{' …' if len(conflicts) > 6 else ''} —— "
                      f"逐条判定的结论必须唯一，否则「已判定」这个状态没有意义；"
                      f"请标明哪次为准并说明原因（复跑 / 环境问题 / 用例改动）"
                      + ("" if reports else "【跨历史报告，仅提示】"))
    if sot and not judged:
        errors.append("执行/报告产物里没有任何逐条判定（case id + PASS/FAIL/BLOCKED 同行）"
                      " —— 只有「全部通过」式整体陈述，无法判断哪条真被执行过")
    mentioned_unjudged = sorted(mentioned - judged)
    if mentioned_unjudged:
        warns.append(f"{len(mentioned_unjudged)} 条 case 在报告里被提到但没有判定："
                     f"{', '.join(mentioned_unjudged[:8])}{' …' if len(mentioned_unjudged) > 8 else ''}")
    if unjudged:
        msg = (f"SoT 共 {len(sot)} 条，报告里只有 {len(judged)} 条有判定，"
               f"{len(unjudged)} 条无判定：{', '.join(unjudged[:8])}"
               f"{' …' if len(unjudged) > 8 else ''}")
        # full/release 声称全量覆盖 → 未判定必须显式列出，否则算错误
        if profile in ("full", "release"):
            errors.append(msg + "（profile=%s 声称全量执行，未判定项必须在报告里显式列出并说明）" % profile)
        else:
            warns.append(msg + "（可能是分模块/分轮次执行；profile=full/release 时会升级为 error）")
    if judged_no_ev:
        warns.append(f"{len(judged_no_ev)} 条判定所在行没有证据信号（链接/截图/单号/SQL/日志）："
                     f"{', '.join(sorted(judged_no_ev)[:8])}{' …' if len(judged_no_ev) > 8 else ''}")
    return {"domain": domain, "files": len(files), "sot": len(sot), "judged": len(judged),
            "judged_ids": sorted(judged),
            "unjudged": unjudged, "no_evidence": sorted(judged_no_ev),
            "errors": errors, "warns": warns, "verdicts": verdict_counts}


def g4(domain: str, reports: list[str] | None = None) -> dict:  # noqa: C901
    """数字自洽：报告里声称的「用例总数」必须等于 SoT 实际条数；判定数不得超过总数。

    实证价值：demo-b 的 ALL-CASES.md 与 scope 文档长期停在 83，而 SoT 已 85 —— 差点
    按错误总数上传 报告平台，还从旧产物里读出一条早已修好的「用例矛盾」白报了一个缺陷。
    """
    files = reports if reports else report_files(domain)
    sot = len(sot_case_ids(domain))
    errors, warns = [], []
    checked = 0
    for rel in files:
        try:
            text = open(os.path.join(REPO_ROOT, rel), encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for m in TOTAL_CLAIM.finditer(text):
            n = int(m.group(1) or m.group(2))
            if n < 5 or n > 5000:      # 太小/太大的数字大概率不是用例总数，跳过避免误报
                continue
            checked += 1
            if sot and n != sot:
                msg = (f"{rel} 声称用例总数 {n}，SoT 实际 {sot} 条 —— 数字不自洽"
                       f"（原文：{m.group(0).strip()}）")
                # 只有「本次提交的报告」才判 error。历史执行报告是当时的快照，
                # 用今天的 SoT 去判它不自洽是错的（实测会把 8/04 的报告冤枉成错）。
                (errors if reports else warns).append(
                    msg if reports else msg + "【历史快照，仅提示】")
    r3 = g3(domain, reports)
    if sot and r3["judged"] > sot:
        errors.append(f"{domain}: 判定条数 {r3['judged']} 超过 SoT 总数 {sot} —— 统计口径不可信")
    return {"domain": domain, "sot": sot, "claims_checked": checked,
            "errors": errors, "warns": warns}



# ---------------------------------------------------------------------------
# G6 接口证据
# ---------------------------------------------------------------------------

# 「接口层」归属 —— 这些用例的结论来自 API/协议层读回，不是肉眼可见的 UI
INTERFACE_ATTR = re.compile(r"HTTPRunner|Pytest", re.I)


def g6(domain: str, reports: list[str] | None = None) -> dict:
    """接口层用例：有判定就必须有含断言字段的证据载荷。

    2026-08-20 评审提出的一条约束：接口自动化的报告只写「PASS + 单号」，
    看报告的人**无法判断断言到底比了什么** —— 「执行通过」不可信。
    G3 的证据信号检查只看行里有没有链接/单号/日志，而**一个单号不是验证载荷**：
    它证明「有这条数据」，不证明「我比对了哪几个字段、期望什么、实测什么」。

    UI 用例可以靠截图，接口用例只能靠响应片段。所以对接口归属的用例要求：
      reports/evidence/<case_id>.json 存在，且含 asserted 段（字段路径 → 期望/实测）

    存量基线放在 interface-evidence-baseline.json，只卡新增。
    """
    md_types = execution_types_from_cases(domain)
    iface = {c for c, v in md_types.items() if INTERFACE_ATTR.search(v)}
    judged = set(g3(domain, reports).get("judged_ids") or [])
    if not judged:
        # g3 没回传 id 时退化为「报告里出现过判定词的 case」
        judged = iface
    need = sorted(iface & judged)
    ev_dir = os.path.join(REPO_ROOT, "tests", "qa", "reports", domain, "evidence")
    have, thin = [], []
    for cid in need:
        p = os.path.join(ev_dir, f"{cid}.json")
        if not os.path.isfile(p):
            continue
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            thin.append(f"{cid}（证据文件不是合法 JSON）")
            continue
        # 2026-08-20 用户进一步要求：报告要能让别的同事复核 ——
        # 「执行了哪些用例、如何执行、预期与实际、API 的请求体与响应体」。
        # 所以证据文件必须凑齐四样，缺一样都不算能复核：
        #   how       怎么执行的（runner / fixture / 上传路径 / 读回方式）
        #   request   请求体（传了什么 / 查询用了什么 body）
        #   response  响应体（读回的关键字段）
        #   asserted  期望 vs 实测 的逐字段对照
        missing_parts = [k for k in ("how", "request", "response", "asserted")
                         if not (isinstance(data.get(k), dict) and data.get(k))]
        if missing_parts:
            thin.append(f"{cid}（证据缺 {'/'.join(missing_parts)} 段 —— "
                        f"别人无法据此复核「如何执行、请求什么、返回什么、比了什么」）")
            continue
        have.append(cid)
    missing = [c for c in need if c not in have and not any(c in x for x in thin)]

    base = set()
    bf = os.path.join(REPO_ROOT, ".agents", "skills", "qa-skill", "references",
                      "core", "interface-evidence-baseline.json")
    try:
        base = set((json.load(open(bf, encoding="utf-8")).get("baseline") or {}).get(domain) or [])
    except Exception:
        pass
    fresh_missing = [c for c in missing if c not in base]
    errors, warns = [], []
    if fresh_missing:
        errors.append(
            f"{len(fresh_missing)}/{len(need)} 条接口层用例有判定但没有证据载荷 —— "
            f"报告里只有「判定 + 单号」，读者无法判断断言比了哪几个字段、期望什么、实测什么。"
            f"跑 runner 落 tests/qa/reports/{domain}/evidence/<case_id>.json（需含 asserted 段）："
            f"{', '.join(fresh_missing[:8])}{' …' if len(fresh_missing) > 8 else ''}")
    if thin:
        errors.append(f"{len(thin)} 条证据文件存在但内容不成立：{'; '.join(thin[:4])}")
    covered_by_base = [c for c in missing if c in base]
    if covered_by_base:
        warns.append(f"{len(covered_by_base)} 条在存量基线内、暂不阻断（欠的是技术债，修一条从基线删一条）")
    return {"domain": domain, "interface_cases": len(iface), "need": len(need),
            "with_evidence": len(have), "missing": missing, "thin": thin,
            "errors": errors, "warns": warns}


# ---------------------------------------------------------------------------
# G5 automation 覆盖对账
# ---------------------------------------------------------------------------

AUTOMATION_SUFFIXES = (".spec.ts", ".ts", ".yml", ".yaml", ".py", ".go", ".mjs")
NEEDS_AUTOMATION = re.compile(r"Playwright|HTTPRunner|Pytest", re.I)

MIN_STUB_UNITS = 5       # 同质样板的最小单元数（per-file 与跨文件共用）

# 豁免不是通过方式 —— 与 derive-obligations 的规则保持一致
REFUSAL_REASON = re.compile(r"不想|懒|没时间|没空|以后再说|再说吧|TODO|待补|先跳过|忽略|无所谓|算了")
MIN_REASON_LEN = 12
STALE_WAIVER_DAYS = 90
# 自称「计划中/被阻塞/草稿」的文件不算覆盖 —— 实测 demo-a 的
# 99-blocked.planned.yml 一个文件就"覆盖"了 52 条 case，把没测的说成测了。
PLACEHOLDER_FILE = re.compile(r"(planned|blocked|todo|draft|disabled|\.skip)", re.I)
# case id 必须出现在**测试声明行**上，出现在注释/映射表里不算
TEST_DECL = re.compile(r"\btest\s*\(|\btest\.\w+\s*\(|\bit\s*\(|^\s*-?\s*name:\s|def test_|func Test")


# 断言行（yaml 的 validate 项 / ts 的 expect / py 的 assert）
# 请求行 —— 断言签名必须连请求一起看。
# 2026-08-20 误报教训：demo-a 有 5 条「校验失败」用例共享 422/42200/errors>0
# 这套断言，跨文件检测把它们判成空心壳。但那是负向用例**正当的共同断言** ——
# 5 条各自打不同接口、不同非法输入。真空心壳的特征是**请求也一模一样**
# （demo-b 那 163 个 step 全打同一个 GET /v1/recommendation-settings）。
# 所以签名 = 请求 + 断言；只有两者都相同才是样板。
REQUEST_LINE = re.compile(r"^\s*-?\s*(?:method|url|request|params|json|data|body)\s*:"
                          r"|\b(?:GET|POST|PUT|PATCH|DELETE)\s+[/\w$]", re.I)

ASSERT_LINE = re.compile(r"^\s*-?\s*(?:check|assert|expect|validate)\b.*|.*\bexpect\s*\(.*|^\s*assert\s+.*")


def execution_types_from_cases(domain: str) -> dict[str, str]:
    """从用例 md 读每条 case 的「建议执行归属」—— 需求侧数据的唯一来源。

    不用 manifest 的 execution_type：实测 demo-b 的 manifest 里 63/85 条被执行状态
    污染成 Blocked/Manual（Blocked 是执行结果，不是归属类型），拿它算需求会大幅少算。

    抽成共用函数是因为**同一个坑被踩了两次**：G5 早就改成读用例 md，而
    negative-control 仍从 manifest 读 —— 2026-08-20 实测把 manifest 砍到 3 条，
    负控的「需自证」就从 8 变 3，门禁被一行删除绕过。需求侧数据必须单一来源。
    """
    out: dict[str, str] = {}
    for path in walk_md(os.path.join(FUNC_DIR, domain)):
        if os.path.basename(path).startswith(("00-", "_")):
            continue
        for line in open(path, encoding="utf-8", errors="ignore"):
            s = line.strip()
            if not s.startswith("| TC-"):
                continue
            if re.search(r"\[(SUPERSEDED|DEPRECATED)\b", s, re.I):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 9:
                continue
            ids = CASE_ID.findall(cells[0])
            if ids:
                out[ids[0]] = cells[-1]
    return out


def needs_automation_from_cases(domain: str) -> dict[str, str]:
    """需要自动化的 case → 归属类型。供 G5 与 negative-control 共用。"""
    return {c: v for c, v in execution_types_from_cases(domain).items()
            if NEEDS_AUTOMATION.search(v)}


def homogeneous_stub_cases(path: str) -> tuple[set[str], int, int]:
    """检测「同质断言样板」——为满足门禁而批量生成的空心壳。

    实证（2026-08-19）：tests/integration/demo-b/99-functional-http-mapping.yml
    有 163 个 step，**全部打同一个 URL**、断言全是同一套样板
    （status_code=200 / meta.code=20000 / id length>0），而 step 名里带着各自的 case id
    「so qa.sh can verify mapping closure」。163 条 case 因此被算成已自动化，
    但断言与各自的预期结果毫无关系。

    返回 (该文件里的样板 case id, 单元数, 不同断言签名数)。
    """
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return set(), 0, 0
    lines = text.split("\n")
    starts = [i for i, l in enumerate(lines) if TEST_DECL.search(l)]
    units = []
    for idx, s in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
        ids = set(CASE_ID.findall(lines[s]))
        sig = tuple(re.sub(r"\s+", " ", l.strip())
                    for l in lines[s:end]
                    if ASSERT_LINE.match(l) or REQUEST_LINE.search(l))
        units.append((ids, sig))
    sigs = {u[1] for u in units if u[1]}
    # 阈值判断放在算完真实签名数之后 —— 原先 <5 就提前 return，把 len(starts)
    # 当签名数返回（占位值），报告里显示的「N 种签名」是假的。
    if len(starts) < MIN_STUB_UNITS:
        return set(), len(units), len(sigs)
    if len(sigs) == 1:          # 所有单元断言完全一样 → 整份都是样板
        return set().union(*[u[0] for u in units]) if units else set(), len(units), 1
    return set(), len(units), len(sigs)


def cross_file_stub_cases(paths: list[str]) -> dict[tuple, set[str]]:
    """跨文件同质检测 —— 堵住「拆成小文件规避阈值」这条路。

    2026-08-20 实测：per-file 阈值是 5 个单元，而 HTTPRunner 的 `config: name:` 会让
    计数 +1，所以真实阈值是 4 个 step；把同一套样板拆成每份 3 个 step 就能绕过。
    同质样板的本质与文件边界无关 —— 所以按签名跨文件聚合：同一个断言签名覆盖
    ≥MIN_STUB_UNITS 个单元，就是样板，不管它分散在几个文件里。
    """
    buckets: dict[tuple, set[str]] = {}
    counts: dict[tuple, int] = {}
    for path in paths:
        try:
            lines = open(path, encoding="utf-8", errors="ignore").read().split("\n")
        except OSError:
            continue
        starts = [i for i, l in enumerate(lines) if TEST_DECL.search(l)]
        for idx, s in enumerate(starts):
            end = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
            sig = tuple(re.sub(r"\s+", " ", l.strip())
                        for l in lines[s:end]
                        if ASSERT_LINE.match(l) or REQUEST_LINE.search(l))
            if not sig:
                continue
            buckets.setdefault(sig, set()).update(CASE_ID.findall(lines[s]))
            counts[sig] = counts.get(sig, 0) + 1
    return {sig: ids for sig, ids in buckets.items()
            if counts.get(sig, 0) >= MIN_STUB_UNITS and len(ids) >= MIN_STUB_UNITS}


def case_ids_in_automation(path: str) -> set[str]:
    """只从「测试声明行」上取 case id。"""
    if PLACEHOLDER_FILE.search(os.path.basename(path)):
        return set()
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        raise
    out: set[str] = set()
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if not TEST_DECL.search(line):
            continue
        out |= set(CASE_ID.findall(line))
        # Python 的 case ID 只能写在**装饰器或紧跟的 docstring** 里 ——
        # `TC-D-001` 含连字符，Python 函数名里放不进去（标识符不允许 `-`）。
        # 2026-08-20 实测：G5 原先只看声明行，于是 pytest 用例永远判 0 覆盖，
        # 门禁在结构上不可能被满足 —— 那不是覆盖缺口，是门禁自己的缺陷。
        # 往上看装饰器、往下看 docstring 头几行。断言签名逻辑不受影响。
        if not line.lstrip().startswith("def test"):
            continue
        for j in range(max(0, i - 4), i):
            if lines[j].lstrip().startswith("@"):
                out |= set(CASE_ID.findall(lines[j]))
        for j in range(i + 1, min(len(lines), i + 4)):
            out |= set(CASE_ID.findall(lines[j]))
            if '"""' in lines[j] and j > i + 1:
                break
    return out


def find_manifest(domain: str) -> str | None:
    """manifest 的位置由 workflow 契约决定：tests/qa/functional/<feature>/04-execution-manifest.json。

    早期版本按 tests/qa/api/<domain>/ 找 —— 那个目录在现行布局里根本不存在，
    于是 audit-all 的 G5/G6 对任何合规 feature 都「看不见 manifest」：
    豁免、field_matrix、负控台账全部静默失效（只剩 qa.sh can-close 那条路径在查）。
    """
    for sub in ("functional", "api"):
        root = os.path.join(REPO_ROOT, "tests", "qa", sub, domain)
        if not os.path.isdir(root):
            continue
        cands = [f for f in sorted(os.listdir(root)) if "manifest" in f and f.endswith(".json")]
        if cands:
            return os.path.join(root, cands[-1])
    return None


def g5(domain: str) -> dict:
    """标了 Playwright / HTTPRunner 的用例，必须真有脚本引用它。

    2026-08-19 审计发现：用例上写着「建议执行归属：Playwright / HTTPRunner」，但
    demo-a 一条脚本都没有、demo-b 只有 6/81 —— 而 automation 节点的门禁同样只校验
    「产物文件存在」，从不检查这些用例到底有没有被脚本覆盖。「归属」于是变成一句空话。

    对账来源用 manifest（qa.sh 已经在校验它），豁免也写 manifest：
      - functional_cases[].execution_type 决定「需不需要自动化」
      - automation_files[] 是脚本清单；逐个文件读出里面引用的 case id
      - automation_waivers: [{case_id, reason, approved_by, date}] 显式豁免
    """
    mf = find_manifest(domain)
    errors, warns = [], []
    # 没有 manifest 也必须查 —— 否则「没 manifest = 没门禁」，实测 demo-a
    # （124 条用例 / 120 条标了自动化 / 0 个脚本）就是这么整体逃过检查的。
    if mf:
        data = json.load(open(mf, encoding="utf-8"))
        rel_mf = os.path.relpath(mf, REPO_ROOT)
    else:
        data, rel_mf = {}, None

    md_types = execution_types_from_cases(domain)
    needs: set[str] = {c for c, v in md_types.items() if NEEDS_AUTOMATION.search(v)}

    # manifest 的 execution_type 与用例 md 的归属列必须一致 —— 两个真相源打架时，
    # 「归属」这件事就没人说得清了
    mf_types = {c["case_id"]: str(c.get("execution_type") or "")
                for c in (data.get("functional_cases") or [])}
    # SoT 里需自动化、manifest 里却没登记 → 任何 manifest 驱动的门禁都管不到它
    # （field_matrix / automation_waivers / 负控台账）。2026-08-20 实测：
    # TC-D-009/010/011 在 SoT 里、manifest 里没有，无人报错。
    if rel_mf:
        drift = sorted(needs - set(mf_types))
        if drift:
            errors.append(
                f"{len(drift)} 条用例在用例 md 里标了自动化归属，但 manifest 的 "
                f"functional_cases 里没有 —— manifest 驱动的门禁（field_matrix / 豁免 / "
                f"负控台账）对它们完全失效：{', '.join(drift[:8])}"
                f"{' …' if len(drift) > 8 else ''}")
    mismatch = [k for k, v in mf_types.items() if md_types.get(k) and md_types[k] != v]
    if mismatch:
        warns.append(
            f"{len(mismatch)}/{len(mf_types)} 条用例的 execution_type 在 manifest 与用例 md 里不一致"
            f"（manifest 常被执行状态污染成 Blocked/N/A）：{', '.join(mismatch[:6])}"
            f"{' …' if len(mismatch) > 6 else ''}")
    waived = {}
    for w in (data.get("automation_waivers") or []):
        if not isinstance(w, dict):
            warns.append(f"{rel_mf} 的 automation_waivers 条目不是对象，不生效：{w!r}")
            continue
        # 2026-08-19 端到端实测：门禁提示用 automation_waivers，但只认 `case_id`，
        # 写 `case`/`id` 会被判无效且报「缺 reason/approved_by」（与真实原因不符），
        # 于是唯一的合法出口不可用、错误信息还指错方向。这里接受常见写法并如实报缺失。
        cid = w.get("case_id") or w.get("case") or w.get("id")
        missing = [k for k in ("reason", "approved_by") if not w.get(k)]
        if not cid:
            missing.insert(0, "case_id")
        if missing:
            warns.append(f"{rel_mf} 的 automation_waivers 条目缺 {'/'.join(missing)}，不生效：{w}")
            continue
        # 豁免理由必须成立。2026-08-20 实测：用「就是不想写」把 49/52 全豁免，
        # G5 只剩没登记的 3 条在报 —— 门禁可以被合法归零。
        reason = str(w.get("reason") or "").strip()
        if REFUSAL_REASON.search(reason) or len(reason) < MIN_REASON_LEN:
            errors.append(f"automation_waivers 里 {cid} 的豁免理由不成立（拒测式或过短）："
                          f"{reason!r} —— 豁免是「这轮不自动化，因为 X」，不是「不写」")
            continue
        d = str(w.get("date") or "")
        try:
            age = (_dt.date.today() - _dt.date.fromisoformat(d)).days
            if age > STALE_WAIVER_DAYS:
                warns.append(f"{cid} 的自动化豁免已 {age} 天未复查（>{STALE_WAIVER_DAYS} 天）")
        except ValueError:
            warns.append(f"{cid} 的自动化豁免 date 不是 ISO 日期：{d!r}")
        waived[cid] = w

    covered: set[str] = set()
    stubs: set[str] = set()
    unreadable = []
    files = [a.get("file") for a in (data.get("automation_files") or []) if a.get("file")]
    # 除 manifest 声明的文件外，也扫该 domain 目录下的自动化文件（宽松，避免漏判）
    for sub in ("tests/e2e/specs", "tests/integration"):
        d = os.path.join(REPO_ROOT, sub, domain)
        if os.path.isdir(d):
            for dp, _, fns in os.walk(d):
                files += [os.path.join(dp, fn) for fn in fns if fn.endswith(AUTOMATION_SUFFIXES)]
    skipped_placeholder = []
    for f in dict.fromkeys(files):
        path = f if os.path.isabs(f) else os.path.join(REPO_ROOT, f)
        if PLACEHOLDER_FILE.search(os.path.basename(path)):
            skipped_placeholder.append(os.path.basename(path))
            continue
        try:
            ids = case_ids_in_automation(path)
        except OSError:
            unreadable.append(f)
            continue
        stub_ids, units, sigs = homogeneous_stub_cases(path)
        if stub_ids:
            stubs |= stub_ids
            errors.append(
                f"{os.path.relpath(path, REPO_ROOT) if not os.path.isabs(f) else f}："
                f"{units} 个测试单元的断言**完全相同**（只有 {sigs} 种断言签名）—— "
                f"这是为满足门禁批量生成的空心壳，断言与各用例的预期结果无关；"
                f"其覆盖的 {len(stub_ids)} 条 case 不计入自动化覆盖")
            ids -= stub_ids
        covered |= ids
    if skipped_placeholder:
        warns.append(f"以下文件自称 planned/blocked/draft，不计入覆盖："
                     f"{', '.join(sorted(set(skipped_placeholder))[:4])}")
    if unreadable:
        warns.append(f"{len(unreadable)} 个 automation 文件读不到（可能在别的仓库）："
                     f"{', '.join(unreadable[:3])}")

    # 跨文件同质检测 —— per-file 阈值可以靠拆小文件规避（实测 3 文件 × 4 单元全部
    # 逃过原 per-file 判定的边界）。同质样板的本质与文件边界无关。
    scanned = [f if os.path.isabs(f) else os.path.join(REPO_ROOT, f)
               for f in dict.fromkeys(files)
               if not PLACEHOLDER_FILE.search(os.path.basename(f))]
    for sig, ids in cross_file_stub_cases(scanned).items():
        fresh = (ids & covered) - stubs
        if len(fresh) >= MIN_STUB_UNITS:
            stubs |= fresh
            covered -= fresh
            errors.append(
                f"跨文件同质样板：{len(fresh)} 条 case 的断言签名**完全相同**"
                f"（{' / '.join(list(sig)[:2])}…），分散在多个文件里但本质是同一套空心壳；"
                f"不计入自动化覆盖")

    uncovered = sorted(needs - covered - set(waived))
    if needs and not (needs & covered) and waived:
        errors.append(f"{len(waived & needs) if isinstance(waived, set) else len([c for c in waived if c in needs])}"
                      f"/{len(needs)} 条**全部靠豁免**、零脚本覆盖 —— 这不是「部分自动化」，"
                      f"是「没有自动化」。豁免是少数例外，不是通过方式")
    elif needs and len([c for c in waived if c in needs]) * 100 // len(needs) > 50:
        warns.append(f"自动化豁免占比 {len([c for c in waived if c in needs])}/{len(needs)} = "
                     f"{len([c for c in waived if c in needs])*100//len(needs)}%（>50%）—— "
                     f"「脚本覆盖率」这个数字已基本失真，交付时须显式说明")
    if uncovered:
        errors.append(
            f"{len(uncovered)}/{len(needs)} 条标了自动化归属的用例没有任何脚本引用它 —— "
            f"「建议执行归属」形同虚设。要么补脚本，要么把 execution_type 改成 Manual（诚实），"
            f"要么在 manifest 的 automation_waivers 里显式豁免（需 reason + approved_by）"
            + (f"[manifest: {rel_mf}]" if rel_mf else "[该 domain 尚无 manifest，无法登记豁免]") + "："
            f"{', '.join(uncovered[:10])}{' …' if len(uncovered) > 10 else ''}")
    return {"domain": domain, "manifest": rel_mf, "needs": len(needs),
            "covered": len(needs & covered), "waived": len(waived),
            "stub_cases": len(needs & stubs),
            "uncovered": uncovered, "errors": errors, "warns": warns}


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def print_one(r1: dict, r2: dict, r3: dict | None = None, r4: dict | None = None,
              r5: dict | None = None) -> int:
    d = r1["domain"]
    print(f"════════ {d}")
    # 单门禁子命令会把没跑的门禁用 0 填充；照样打印会让「G2 受检章节 0 个」
    # 看起来像量过（实测 clauses 子命令打 0、sections 子命令打 2，自相矛盾）。
    ran1 = r1.get("_ran", True)
    ran2 = r2.get("_ran", True)
    if ran1:
        print(f"  元文档 {r1['meta_files']} 份 / 用例文件 {r1['case_files']} 份")
    if ran1 and r1["declared"]:
        cov = r1["referenced"] * 100 // r1["required"] if r1["required"] else 100
        print(f"  G1 条款：声明 {r1['declared']}（其中声明不覆盖 {len(r1['out_of_scope'])}）"
              f"→ 需覆盖 {r1['required']}，已引用 {r1['referenced']}，覆盖率 {cov}%")
    elif ran1:
        print("  G1 条款：**元文档零条款编号**")
    if ran2:
        print(f"  G2 受检章节 {r2['checked_sections']} 个")
    if r3:
        print(f"  G3 报告 {r3['files']} 份：SoT {r3['sot']} 条 / 已判定 {r3['judged']} 条"
              + (f"，判定分布 {r3['verdicts']}" if r3.get("verdicts") else ""))
    if r4:
        print(f"  G4 数字断言 {r4['claims_checked']} 处")
    if r5 and r5.get("needs"):
        print(f"  G5 自动化：需自动化 {r5['needs']} 条 / 脚本已覆盖 {r5['covered']} 条"
              + (f" / 已豁免 {r5.get('waived', 0)}" if r5.get("waived") else ""))
    for e in (r1["errors"] + r2["errors"] + ((r3 or {}).get("errors") or [])
              + ((r4 or {}).get("errors") or []) + ((r5 or {}).get("errors") or [])):
        print(f"    ❌ {e}")
    for w in (r1["warns"] + r2.get("warns", []) + ((r3 or {}).get("warns") or [])
              + ((r4 or {}).get("warns") or []) + ((r5 or {}).get("warns") or [])):
        print(f"    ⚠ {w}")
    if not (r1["errors"] or r2["errors"] or r1["warns"] or r2.get("warns")
            or (r3 or {}).get("errors") or (r3 or {}).get("warns")
            or (r4 or {}).get("errors")):
        print("    ✅ 通过")
    return sum(len((r or {}).get("errors") or []) for r in (r1, r2, r3, r4, r5))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["clauses", "sections", "verdicts", "numbers", "automation", "audit-all"])
    ap.add_argument("domain", nargs="?")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.cmd == "audit-all":
        rows = []
        total_err = 0
        for d in domains():
            r1, r2, r3, r4, r5 = g1(d), g2(d), g3(d), g4(d), g5(d)
            rows.append((r1, r2, r3, r4, r5))
            total_err += sum(len(r["errors"]) for r in (r1, r2, r3, r4, r5))
        if args.json:
            print(json.dumps([{**a, "g2": b, "g3": c, "g4": d, "g5": e}
                              for a, b, c, d, e in rows], ensure_ascii=False, indent=2))
        else:
            print("=" * 78)
            print(f"{'domain':<28}{'条款覆盖':>9}{'用例':>6}{'判定率':>7}{'需自动化':>9}{'脚本覆盖':>9}{'错误':>6}")
            print("-" * 78)
            for r1, r2, r3, r4, r5 in rows:
                cov = (f"{r1['referenced']*100//r1['required']}%" if r1["required"] else "—")
                jr = f"{r3['judged']*100//r3['sot']}%" if r3["sot"] else "—"
                ar = f"{r5['covered']*100//r5['needs']}%" if r5.get("needs") else "—"
                errs = sum(len(r["errors"]) for r in (r1, r2, r3, r4, r5))
                print(f"{r1['domain']:<28}{cov:>9}{r3['sot']:>6}{jr:>7}"
                      f"{r5.get('needs', 0):>9}{ar:>9}{errs:>6}")
            print("=" * 78)
            for r1, r2, r3, r4, r5 in rows:
                if any(r["errors"] for r in (r1, r2, r3, r4, r5)) or any(r.get("warns") for r in (r1, r2, r3, r4, r5)):
                    print()
                    print_one(r1, r2, r3, r4, r5)
            print(f"\n合计错误 {total_err} 条")
        sys.exit(1 if (args.strict and total_err) else 0)

    if not args.domain:
        sys.exit("[ERR] 需要 domain 参数")
    r1 = g1(args.domain) if args.cmd == "clauses" else {"_ran": False, "domain": args.domain, "declared": 0, "required": 0,
                                                        "referenced": 0, "out_of_scope": [], "unreferenced": [],
                                                        "dangling": [], "meta_files": 0, "case_files": 0,
                                                        "errors": [], "warns": []}
    r2 = g2(args.domain) if args.cmd == "sections" else {"_ran": False, "domain": args.domain, "checked_sections": 0, "errors": [], "warns": []}
    n = print_one(r1, r2)
    sys.exit(1 if (args.strict and n) else 0)


if __name__ == "__main__":
    main()
