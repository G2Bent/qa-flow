#!/usr/bin/env python3
"""
qa-gates — feature-agnostic flow gates (no extra declaration files).

Origin (flow audit):
  reading every validator in qa.sh showed that **each node's gate only checks whether a heading exists**:
    gap-analysis -> has the gap list / risks / open questions headings
    case-design  -> has the functional-cases heading + the words priority / execution owner
    execution    -> has the execution profile / test results headings
    report       -> has 5 headings
  None of them looked at the content, so writing "none" under risks and uncovered areas passed and the
  whole flow was blind to missed coverage. That is unrelated to any single requirement, so the fix must be too.

This script implements two shared gates:

  G1 clause coverage reconciliation
      every clause id in the requirement documents (AC-n / US-n / FLOW-x / REQ-n / SPEC-n) must be referenced by >=1 case.
      Sources = the domain's 00-*.md files plus the documents they link to (gap analysis / PRD); no new declarations.
      - unreferenced     -> error (that clause has no case guarding it)
      - meta file with zero clauses -> error (coverage cannot be computed; numbering clauses is gap-analysis' job)
      - a case citing a clause absent from the meta files -> warning (typo or deleted clause)
      - a clause marked non-goal / out of scope inline -> recorded as declared-out, no case required

  G2 empty section rejection
      a risks / open questions section whose content is only "none / N-A / TBD / -" -> error.
      Placeholder passes are the cheapest way to miss coverage: list the content, or give a reason or a link.

Usage:
  python3 scripts/qa-gates.py clauses <domain> [--strict]
  python3 scripts/qa-gates.py sections <domain> [--strict]
  python3 scripts/qa-gates.py audit-all            # the matrix across all domains
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = os.path.abspath(os.environ.get("QA_FLOW_HOME") or os.path.join(os.path.dirname(__file__), ".."))
FUNC_DIR = os.path.join(REPO_ROOT, "tests", "qa", "functional")

# Runner declaration: which frameworks this project uses (qa.runners.yaml). No framework is assumed.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import runners as _runners  # noqa: E402

_RUNNERS = _runners.load_runners(Path(REPO_ROOT))


def needs_automation(owner: str) -> bool:
    """True when the execution owner names a declared runner (Manual / blank does not count)."""
    return _runners.needs_automation(_RUNNERS, owner)


def is_interface_owner(owner: str) -> bool:
    """True when the owner names a runner declared with layer: api."""
    for name in _runners.match_execution_type(_RUNNERS, owner):
        meta = _runners.find_by_name(_RUNNERS, name)
        if meta and meta.get("layer") == "api":
            return True
    return False

# Clause ids: each requirement numbers differently (AC-n, FLOW-x/§x.y, US-n ...).
# The negative lookbehind (?<![A-Za-z0-9-]) is required: otherwise the `AC-002` inside a case id
# such as `TC-AC-002` reads as a clause (13 false positives in one demo).
# Only explicit requirement ids count. **§x.y is deliberately excluded** — measured, it turns prose
# chapter references ("see §4.1") into requirement clauses (7 false positives in one demo).
CLAUSE = re.compile(r"(?<![A-Za-z0-9-])(?:AC|US|FLOW|REQ|SPEC)(?:-[A-Za-z]+)*-?0*\d+\b")


def norm_clause(c: str) -> str:
    """Normalize to "prefix family + number".

    The same clause is often written differently across documents (FLOW-002 versus
    FLOW-OPS-002). Merging by first letter prefix plus trailing number avoids reporting that
    wording difference as a coverage gap; AC-002 / AC-2 likewise.
    """
    m = re.match(r"^([A-Za-z]+)(?:-[A-Za-z]+)*-?0*(\d+)$", c)
    return f"{m.group(1).upper()}-{int(m.group(2))}" if m else c.upper()
# Automatic discovery of domain-owned id families.
# Validating a requirement that numbers its own clauses showed its ids were
# RULE-XLS-001 / FMT-XLS-001 / GAP-VXLS-001 / FLOW-VXLS-001 — none matching the five built-in
# prefixes, so only 6 of 23 real clauses were recognized while the report claimed 85% coverage.
# An invented coverage number is more dangerous than no number, so domain numbering must be honored.
#
# Tight conditions (all required), otherwise noise drowns the signal:
#   - the prefix must **contain a hyphen**: blocks single-segment prefixes such as P0/P1 or G1/Q1
#   - the family must hold **>=3 distinct ids**: blocks an id mentioned once in prose
#   - it must not start with TC: that is a case id
# Running this rule over real and common shapes surfaced genuine families (FLOW-*, RULE-*, FMT-*, GAP-*)
# without mistaking labels such as P0 / G1 / Q1 for clauses.
PREFIX_TOKEN = re.compile(r"(?<![A-Za-z0-9-])([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+?)-0*(\d{1,4})\b")
MIN_FAMILY_MEMBERS = 3

# A clause quoted from **another document** (PRD, technical design, mockup ...) is not this requirement's
# clause. A measured example: a preflight document said "must comply with PRD AC-52", and AC-52 was
# treated as a clause of this requirement, producing a false "no case references it" error.
EXTERNAL_DOC = re.compile(r"PRD|tech[- ]design|技术方案|设计稿|需求文档|上游|另见")

# Review / preflight / checklist / runbook **process documents** are not specifications: the ids in them
# are process items, not requirement clauses. A review document carried DR-XXX-001..004 findings
# (with resolved/deferred states) and produced four false "clause unguarded by a case" errors.
# Those documents still take part in G2 section checks, they are only excluded as clause **sources**.
NON_SPEC_META = re.compile(r"review|preflight|readiness|checklist|runbook|report|handoff", re.I)


def discover_prefixes(texts: list[str]) -> set[str]:
    fam: dict[str, set[int]] = {}
    for text in texts:
        for pre, num in PREFIX_TOKEN.findall(text):
            # TC = case id; CON = hard-constraint anchor [[CON-x]], which belongs to C9 (lint-case-design).
            # After adding [[CON-RULE-XLS-00x]] anchors, G1 treated CON-RULE-XLS as a new clause family
            # and counted the same rule twice (23 -> 30), dropping coverage from a real 68% to a fake 53%.
            if pre.startswith(("TC", "CON", "OBL")):
                continue
            fam.setdefault(pre, set()).add(int(num))
    return {p for p, nums in fam.items() if len(nums) >= MIN_FAMILY_MEMBERS}


def clause_ids(line: str, extra_prefixes: set[str]) -> list[str]:
    """The built-in prefixes plus the domain's own id families."""
    ids = list(CLAUSE.findall(line))
    for pre, num in PREFIX_TOKEN.findall(line):
        if pre in extra_prefixes:
            ids.append(f"{pre}-{num}")
    return ids


# The inline marker declaring a clause out of scope — no case required, but it is listed separately
OUT_OF_SCOPE = re.compile(r"非目标|不覆盖|不测|out[- ]of[- ]scope|超出范围|not covered|dropped|N/?A（|已废弃", re.I)

# The sections G2 checks (matched by title keyword, feature-agnostic)
GUARDED_SECTIONS = ["风险和不覆盖项", "风险与覆盖缺口", "风险", "待确认项", "待确认问题", "未覆盖", "遗留",
                    "risks and out-of-scope", "risks and coverage gaps", "risks", "open questions",
                    "to confirm", "not covered", "leftover", "out of scope", "gaps"]
GUARDED_SECTION_MATCH = re.compile("|".join(GUARDED_SECTIONS), re.I)
# These values alone mean nothing was written
PLACEHOLDER = re.compile(r"^(无|暂无|没有|N/?A|NA|None|-{1,3}|—|TBD|待补|待定|/)$", re.I)
# A reason or a reference counts as written
REASON_SIGNAL = re.compile(r"因为|原因|理由|已确认|见 |参见|详见|\[.+\]\(.+\)|批准|waive|豁免")


def domains() -> list[str]:
    if not os.path.isdir(FUNC_DIR):
        return []
    return sorted(d for d in os.listdir(FUNC_DIR)
                  if os.path.isdir(os.path.join(FUNC_DIR, d)) and not d.startswith("_"))


MD_LINK = re.compile(r"\]\(([^)]+\.md)[^)]*\)")


def linked_md(meta_paths: list[str]) -> list[str]:
    """Treat the .md files linked from a 00-* document as clause sources too.

    Requirements often state their clauses inside a gap-analysis artifact whose file name does not
    match the domain name, so it cannot be derived from the naming convention. Follow the existing
    links — no new declaration needed.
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
    declared: dict[str, str] = {}      # clause -> where it appears
    out_of_scope: set[str] = set()
    external_ref: dict[str, str] = {}  # a clause citing another document -> not part of this requirement
    referenced: set[str] = set()
    meta_files, case_files = [], []

    # ---- Pass 1: read every meta document first, discovering this domain's own id families ----
    # This has to come first: without knowing RULE-FTP is a clause family, pass 2 only sees the 5 built-in prefixes.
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

    # ---- Pass 2: extract clauses ----
    for rel, text in meta_texts.items():
        meta_files.append(rel)
        if NON_SPEC_META.search(os.path.basename(rel)):
            continue          # a process document: declares no clauses (still counted for meta files and G2)
        for line in text.split("\n"):
            ids = clause_ids(line, prefixes)
            if not ids:
                continue
            oos = bool(OUT_OF_SCOPE.search(line))
            ext = bool(EXTERNAL_DOC.search(line))
            # A clause quoted from an external document in prose ("must comply with PRD AC-52") is not
            # this requirement's clause. Keep the test narrow: only when the line names an external document
            # and the clause prefix family is not this domain's.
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
        warns.append(f"{rel}: {cid} treated as **a clause quoted from an external document** (that line names a PRD or design),"
                     f"so it does not count toward this requirement's coverage; if it is actually guarded this round, register it in the 00-* files and add a case")
    if not declared:
        errors.append(
            "The requirement documents declare no clause ids (AC-n / US-n / FLOW-x / REQ-n / SPEC-n)"
            " — coverage cannot be computed and missed coverage stays invisible; numbering clauses is gap-analysis' job")
    for c in unreferenced:
        errors.append(f"clause {c} (declared in {declared[c]}) is referenced by no case — that requirement point is unguarded")
    for c in dangling:
        warns.append(f"a case cites clause {c}, which no meta document declares — a typo, or the clause was deleted without updating the case")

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
    """Return [(title, body)] where the body **includes its subsections**, up to a heading of the same or higher level.

    Including subsections matters: measured, a risks section whose entire content lived in a `### 4. ...` child
    table was judged empty when truncating at any heading — 5 false positives in one run.
    """
    lines = text.split("\n")
    heads = []  # (line number, level, title)
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    out = []
    for idx, (ln, lvl, title) in enumerate(heads):
        end = len(lines)
        next_lvl = 0            # 0 = no further heading after this
        for ln2, lvl2, _ in heads[idx + 1:]:
            if lvl2 <= lvl:      # same or higher level heading -> section ends
                end, next_lvl = ln2, lvl2
                break
        out.append((title, "\n".join(lines[ln + 1:end]), lvl, next_lvl))
    return out


def classify_body(body: str, lvl: int, next_lvl: int) -> str:
    """Decide the state of a section body.

    Distinguishing these avoids false positives:
      placeholder   — explicitly "none / N-A / TBD": a placeholder pass, an error
      group_header  — empty body immediately followed by a **sibling** heading, so the content lives in
                      that sibling (measured in one document) -> warning only; a structure problem, not missed coverage
      truly_empty   — empty body with nothing after it -> error
      ok            — content, or a reason / reference
    """
    lines = [l.strip().lstrip("-*>| ").strip() for l in body.split("\n")]
    lines = [l for l in lines if l and not re.match(r"^[-|: ]+$", l)]
    if lines:
        if REASON_SIGNAL.search(body):
            return "ok"
        return "placeholder" if all(PLACEHOLDER.match(l) for l in lines) else "ok"
    return "group_header" if next_lvl == lvl else "truly_empty"


def g1_g2_for_paths(paths: list[str]) -> dict:
    """Run G1 (are there clause ids) and G2 (placeholder sections) directly on given documents, without the functional directory.

    A critical gap measured end to end: for a brand-new requirement the functional directory does not exist
    yet at gap-analysis (case-design creates it), so the domain list omits it, qa_gate_errors sees no row and
    returns [] — **the gate shuts itself off exactly when it is needed most**: no clause ids plus a TBD risk
    section passed. This function backstops that path, reading straight from the artifacts submitted this round.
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
            if not GUARDED_SECTION_MATCH.search(title):
                continue
            checked += 1
            kind = classify_body(body, lvl, next_lvl)
            if kind == "placeholder":
                errors.append(f"{shown} section '{title}' holds only a placeholder (none/N-A/TBD) — "
                              f"placeholder passes are the cheapest way to miss coverage; list the content, or state why and cite")
            elif kind == "truly_empty":
                errors.append(f"{shown} section '{title}' is completely empty")
            elif kind == "group_header":
                warns.append(f"{shown} section '{title}' is an empty parent whose content sits in sibling sections (not blocking)")
    if not declared:
        errors.append("the submitted requirement document declares no clause ids (AC-n / US-n / FLOW-x / REQ-n / SPEC-n) — "
                      "coverage cannot be computed and missed coverage stays invisible; numbering clauses is gap-analysis' job")
    return {"declared": sorted(declared), "checked_sections": checked,
            "errors": errors, "warns": warns}


def g2(domain: str) -> dict:
    root = os.path.join(FUNC_DIR, domain)
    errors, warns = [], []
    checked = 0
    metas = [os.path.relpath(p, REPO_ROOT) for p in walk_md(root)
             if os.path.basename(p).startswith("00-")]
    targets = metas + linked_md(metas)
    # The gap-analysis document is the requirement's entry point and carries the risk / open-item sections;
    # it is not a 00-* meta file, so it has to be added explicitly or those placeholders go unchecked.
    gap_doc = os.path.join(root, "01-gap-analysis.md")
    if os.path.exists(gap_doc):
        targets.append(os.path.relpath(gap_doc, REPO_ROOT))
    for rel in sorted(set(targets)):
        path = os.path.join(REPO_ROOT, rel)
        text = open(path, encoding="utf-8", errors="ignore").read()
        for title, body, lvl, next_lvl in sections_of(text):
            if not GUARDED_SECTION_MATCH.search(title):
                continue
            checked += 1
            kind = classify_body(body, lvl, next_lvl)
            if kind == "placeholder":
                errors.append(f"{rel} section '{title}' holds only a placeholder (none/N-A/TBD) — "
                              f"placeholder passes are the cheapest way to miss coverage; list the content, or state why and cite")
            elif kind == "truly_empty":
                errors.append(f"{rel} section '{title}' is completely empty")
            elif kind == "group_header":
                warns.append(f"{rel} section '{title}' is an empty parent whose content sits in sibling sections — "
                             f"a document structure issue; prefer child sections (not blocking)")
    return {"domain": domain, "checked_sections": checked, "errors": errors, "warns": warns}



# ---------------------------------------------------------------------------
# G3 per-case verdict + evidence / G4 numeric consistency
# ---------------------------------------------------------------------------

CASE_ID = re.compile(r"(?<![A-Za-z0-9-])TC-[A-Z]+(?:-[A-Z]+)*-\d{3}[A-Z]?\b")
# Verdict words. A Chinese verdict must be a **standalone token** (table cell, bold, or end of line / before punctuation),
# otherwise prose is counted as a verdict: measured, the sentence "the failing premise of TC-D-003" was counted
# as a `failed` verdict. The reverse is worse — a case merely mentioned in prose counted as judged inflates the
# judged rate, and the whole value of this gate is that the rate is real.
_CN_VERDICT = r"通过|失败|阻塞|跳过|未执行"

# Heading titles that count as an explicit verdict-change history table
VERDICT_HISTORY_HEADS = ("判定变更史", "verdict change history")
VERDICT = re.compile(
    r"\b(PASS|FAIL|BLOCKED|SKIP|OBSERVED|NOT RUN|N/?A)\b"              # English verdicts: a word boundary is enough
    # OBSERVED = executed and the behavior recorded, but the requirement defines no expected behavior. The harness
    # emits it; without it in the vocabulary such cases read as unjudged, pushing people to write PASS over a gap.
    rf"|\*\*\s*(?:{_CN_VERDICT})\s*\*\*"                     # **通过**
    rf"|\|\s*(?:{_CN_VERDICT})\s*\|"                          # | 通过 |
    rf"|(?:{_CN_VERDICT})(?=\s*(?:$|[|。；;，,、）)】\]]))",      # end of line or closing punctuation
    re.I | re.M)
# Evidence signals: link / screenshot / ticket id / SQL / API read-back / log
EVIDENCE = re.compile(r"\[[^\]]+\]\([^)]+\)|\.(?:png|jpg|jpeg|html|json|jsonl|log|csv)\b"
                      r"|`[0-9A-Z]{8,}`|SELECT |trace_id|request_id|接口回读|截图|日志|screenshot|see log|read-?back")
# a "total cases" style claim. It **must contain the word for cases** — a bare "N in total" also catches
# "created 20 in total" (6 false positives in one run).
TOTAL_CLAIM = re.compile(r"用例(?:总数|数|共)\D{0,6}(\d{1,5})|共\D{0,4}(\d{1,5})\s*条用例"
                        r"|(\d{1,5})\s+(?:test |functional )?cases?\s+(?:in total|overall)"
                        r"|case\s+total\s*[:：]?\s*(\d{1,5})", re.I)


def report_files(domain: str) -> list[str]:
    """Execution and report markdown under the domain (excluding merged artifacts and case reviews)."""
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
    """Per-case verdicts plus evidence.

    The formats vary a lot (one row per case with a verdict column in one demo; `TC-A/B/C PASS` groups in another),
    so the rule is "a case id and a verdict word on the same line", never a table shape.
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
                # Evidence is checked only for one-row-per-case: grouped forms keep the evidence
                # off the same line by nature, and flagging them all produces undifferentiated noise
                if len(ids) == 1 and not EVIDENCE.search(line):
                    judged_no_ev |= ids
                m = VERDICT.search(line)
                key = (m.group(0) or "").upper()
                verdict_counts[key] = verdict_counts.get(key, 0) + len(ids)
                for _cid in ids:
                    per_case.setdefault(_cid, set()).add(key)

    # Verdict conflicts: the same case both PASS and FAIL. Measured: two reports disagreed, the breakdown
    # showed both, judged=1 and **zero errors** — so the per-case conclusion was not unique, which is no
    # conclusion at all.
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
    # When the report has **explicitly disambiguated** a cross-round conflict, complaining again is wrong.
    # The test: a verdict-change-history table and this case id both appear in the report. That is not leniency —
    # it asks for exactly what the gate wanted (state which round decides and why), in a machine-readable form.
    # Measured consequence of skipping it: five conflicts already listed per round in a report still raised
    # warnings, and warnings nobody can clear train people to ignore warnings.
    disambiguated: set[str] = set()
    for p in (reports or []):
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if not any(h in txt for h in VERDICT_HISTORY_HEADS):
            continue
        for blk in txt.split("### ")[1:]:
            if not any(h in blk for h in VERDICT_HISTORY_HEADS):
                continue
            m = re.match(r"(TC-[A-Z]{2,6}-\d{1,4})", blk)
            if m:
                disambiguated.add(m.group(1))
    if disambiguated:
        conflicts = [c for c in conflicts if c not in disambiguated]

    if conflicts:
        # A cross-round conflict (FAIL before the fix, PASS after) is normal history; the problem is that a
        # reader cannot tell which round decides. Tiered like G4: scanning all historical reports only warns,
        # while a conflict inside artifacts submitted this round errors — one delivery contradicting itself.
        _sink = errors if reports else warns
        _sink.append(f"{len(conflicts)} case(s) carry contradictory verdicts (both PASS and FAIL present): "
                      f"{', '.join(conflicts[:6])}{' …' if len(conflicts) > 6 else ''} — "
                      "the per-case conclusion must be unique, otherwise judged means nothing; "
                      f"state which round decides and why (rerun / environment / case change)"
                      + ("" if reports else " [historical report: advisory only]"))
    if sot and not judged:
        errors.append("the execution or report artifacts hold no per-case verdicts (case id and PASS/FAIL/BLOCKED on one line)"
                      "— only an all-passed summary, so which cases really ran cannot be told")
    mentioned_unjudged = sorted(mentioned - judged)
    if mentioned_unjudged:
        warns.append(f"{len(mentioned_unjudged)} case(s) are mentioned in the report but never judged: "
                     f"{', '.join(mentioned_unjudged[:8])}{' …' if len(mentioned_unjudged) > 8 else ''}")
    if unjudged:
        msg = (f"the source of truth holds {len(sot)}, the report judges only {len(judged)}, "
        # full/release claims a full run -> unjudged cases must be listed, otherwise it is an error
               f"{' …' if len(unjudged) > 8 else ''}")
        if profile in ("full", "release"):
            errors.append(msg + " (profile=%s claims a full run, so unjudged cases must be listed explicitly and explained)" % profile)
        else:
            warns.append(msg + " (possibly partial or per-round execution; it becomes an error under profile full/release)")
    if judged_no_ev:
        warns.append(f"{len(judged_no_ev)} verdict row(s) carry no evidence signal (link/screenshot/id/SQL/log): "
                     f"{', '.join(sorted(judged_no_ev)[:8])}{' …' if len(judged_no_ev) > 8 else ''}")
    return {"domain": domain, "files": len(files), "sot": len(sot), "judged": len(judged),
            "judged_ids": sorted(judged),
            "unjudged": unjudged, "no_evidence": sorted(judged_no_ev),
            "errors": errors, "warns": warns, "verdicts": verdict_counts}


def g4(domain: str, reports: list[str] | None = None) -> dict:  # noqa: C901
    """Numeric consistency: the claimed case total must equal the real row count, and judged cases cannot exceed it.

    Evidence: one demo's merged artifact and scope document stayed at 83 while the source of truth held 85 — an
    upload nearly used the wrong total, and a conflict read from the stale artifact reported a defect that had
    long been fixed."""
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
            n = int(next(g for g in m.groups() if g))
            if n < 5 or n > 5000:      # too small or too large is unlikely a case total; skip to avoid false positives
                continue
            checked += 1
            if sot and n != sot:
                msg = (f"{rel} claims {n} cases, the source of truth holds {sot} — numbers disagree "
                       f"(quoted: {m.group(0).strip()})")
                # Only reports submitted this round error. A historical report is a snapshot of that moment,
                # and judging it against today's source of truth is wrong.
                (errors if reports else warns).append(
                    msg if reports else msg + " [historical snapshot: advisory only]")
    r3 = g3(domain, reports)
    if sot and r3["judged"] > sot:
        errors.append(f"{domain}: judged cases {r3['judged']} exceed the source of truth {sot} — the counting standard is untrustworthy")
    return {"domain": domain, "sot": sot, "claims_checked": checked,
            "errors": errors, "warns": warns}



# ---------------------------------------------------------------------------
# G6 interface evidence
# ---------------------------------------------------------------------------

# The interface-layer owners come from qa.runners.yaml (layer: api): those cases conclude from an
# API or protocol read-back, not from visible UI.


def g6(domain: str, reports: list[str] | None = None) -> dict:
    """Interface-layer cases: a verdict implies an evidence payload carrying asserted fields.

    A constraint raised in review: an interface automation report saying only "PASS + id" leaves the reader
    **unable to judge what the assertion compared** — "it passed" is not credible.
    G3 only checks the row for a link, id or log, and **an id is not a verification payload**: it proves the
    data exists, not which fields were compared, what was expected and what was measured.

    A UI case can lean on a screenshot; an interface case can only lean on a response fragment. So such a case needs
    reports/evidence/<case_id>.json containing an asserted block (field path -> expected/measured).

    The backlog lives in interface-evidence-baseline.json; only new ones block.
    """
    md_types = execution_types_from_cases(domain)
    iface = {c for c, v in md_types.items() if is_interface_owner(v)}
    judged = set(g3(domain, reports).get("judged_ids") or [])
    if not judged:
        # when g3 returned no ids, fall back to cases whose verdict word appears in the report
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
            thin.append(f"{cid} (the evidence file is not valid JSON)")
            continue
        # A further requirement: the report must let a colleague re-check it —
        # which cases ran, how, expected versus actual, and the API request and response bodies.
        # So an evidence file needs all four parts; missing one means no re-check is possible:
        #   how        how it ran (runner / fixture / upload path / read-back)
        #   request    the request body (what was sent, what query body was used)
        #   response   the response body (the key fields read back)
        #   asserted   per-field expected vs measured
        missing_parts = [k for k in ("how", "request", "response", "asserted")
                         if not (isinstance(data.get(k), dict) and data.get(k))]
        if missing_parts:
            thin.append(f"{cid} (evidence misses the {'/'.join(missing_parts)} block(s) — "
                        f"a reader cannot re-check how it ran, what was sent, what came back, what was compared)")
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
            f"{len(fresh_missing)}/{len(need)} interface-layer case(s) carry a verdict but no evidence payload — "
            f"the report holds only verdict + id, so a reader cannot tell which fields were compared, expected, measured. "
            f"Run the runner to write tests/qa/reports/{domain}/evidence/<case_id>.json (with an asserted block): "
            f"{', '.join(fresh_missing[:8])}{' …' if len(fresh_missing) > 8 else ''}")
    if thin:
        errors.append(f"{len(thin)} evidence file(s) exist but hold nothing usable: {'; '.join(thin[:4])}")
    covered_by_base = [c for c in missing if c in base]
    if covered_by_base:
        warns.append(f"{len(covered_by_base)} sit inside the legacy baseline and do not block yet (technical debt: each fix removes one)")
    return {"domain": domain, "interface_cases": len(iface), "need": len(need),
            "with_evidence": len(have), "missing": missing, "thin": thin,
            "errors": errors, "warns": warns}


# ---------------------------------------------------------------------------
# G5 automation coverage reconciliation
# ---------------------------------------------------------------------------

AUTOMATION_SUFFIXES = (".spec.ts", ".ts", ".yml", ".yaml", ".py", ".go", ".mjs")

MIN_STUB_UNITS = 5       # minimum units for a homogeneous stub (shared by per-file and cross-file checks)

# A waiver is not a way to pass — kept consistent with derive-obligations.
REFUSAL_REASON = re.compile(r"不想|懒|没时间|没空|以后再说|再说吧|TODO|待补|先跳过|忽略|无所谓|算了"
                            r"|do ?n[o']t want|no time|lazy|later|skip for now|whatever|never mind", re.I)
MIN_REASON_LEN = 12
STALE_WAIVER_DAYS = 90
# Files that call themselves planned / blocked / draft do not count as coverage — measured, a single file
# named 99-blocked.planned.yml "covered" 52 cases, turning untested into tested.
PLACEHOLDER_FILE = re.compile(r"(planned|blocked|todo|draft|disabled|\.skip)", re.I)
# The case id must appear on a **test declaration line**; a mention in a comment or mapping table does not count.
TEST_DECL = re.compile(r"\btest\s*\(|\btest\.\w+\s*\(|\bit\s*\(|^\s*-?\s*name:\s|def test_|func Test")


# Assertion lines (yaml validate entries / ts expect / py assert)
# Request lines — an assertion signature must include the request.
# Measured false positive: five "validation failure" cases shared the assertions 422/42200/errors>0,
# and cross-file detection judged them hollow shells. But that is the legitimate shared assertion of a
# negative case — each hits a different endpoint with different illegal input. Real boilerplate is identical
# **in the request too** (those 163 steps all hit the same GET /api/settings).
# So the signature is request plus assertion; only both matching means boilerplate.
REQUEST_LINE = re.compile(r"^\s*-?\s*(?:method|url|request|params|json|data|body)\s*:"
                          r"|\b(?:GET|POST|PUT|PATCH|DELETE)\s+[/\w$]", re.I)

ASSERT_LINE = re.compile(r"^\s*-?\s*(?:check|assert|expect|validate)\b.*|.*\bexpect\s*\(.*|^\s*assert\s+.*")


def execution_types_from_cases(domain: str) -> dict[str, str]:
    """Read each case's suggested execution owner from the case markdown — the only source for requirement-side data.

    Never the manifest's execution_type: measured, 63/85 manifest rows were polluted by execution state
    into Blocked/Manual (Blocked is an outcome, not an owner), which badly under-counts the requirement.

    Extracted into a shared function because **the same trap was hit twice**: G5 had already moved to the case
    markdown while the negative control still read the manifest — cutting the manifest to 3 rows shrank the
    "needs proof" count from 8 to 3, so one deleted line bypassed the gate. Requirement-side data needs one source.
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
    """Cases needing automation -> owner type. Shared by G5 and the negative control."""
    return {c: v for c, v in execution_types_from_cases(domain).items()
            if needs_automation(v)}


def homogeneous_stub_cases(path: str) -> tuple[set[str], int, int]:
    """Detect "homogeneous assertion stubs" — hollow shells mass-produced to satisfy a gate.

    Evidence: one YAML held 163 steps, **all hitting the same URL** with an identical assertion block
    (status_code=200 / meta.code=20000 / id length>0), while each step name carried its own case id
    "so qa.sh can verify mapping closure". Those 163 cases therefore counted as automated even though the
    assertions had nothing to do with each case's expected result.

    Returns (stub case ids in this file, unit count, distinct assertion signature count).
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
    # The threshold test runs after the real signature count — it used to return early below 5, reporting
    # len(starts) as the signature count, so the "N signatures" in the report was fiction.
    if len(starts) < MIN_STUB_UNITS:
        return set(), len(units), len(sigs)
    if len(sigs) == 1:          # every unit asserts the same thing -> the whole file is boilerplate
        return set().union(*[u[0] for u in units]) if units else set(), len(units), 1
    return set(), len(units), len(sigs)


def cross_file_stub_cases(paths: list[str]) -> dict[tuple, set[str]]:
    """Cross-file homogeneity — closing the "split into small files to dodge the threshold" route.

    Measured: the per-file threshold is 5 units, and HTTPRunner's `config: name:` adds one, so the real
    threshold is 4 steps; splitting identical boilerplate into files of 3 steps bypassed it. Homogeneity
    has nothing to do with file boundaries, so signatures are aggregated across files: one signature spanning
    >=MIN_STUB_UNITS units is boilerplate, wherever the units live.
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
    """Collect case ids from **test declaration lines** only."""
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
        # A Python case id can only live in a **decorator or the adjacent docstring** —
        # `TC-D-001` contains hyphens, which Python identifiers forbid.
        # Measured: G5 used to read declaration lines only, so pytest cases always counted as 0 covered and
        # the gate was structurally impossible to satisfy — not a coverage gap but a defect in the gate.
        # Look up for decorators and down for the first docstring lines; signature logic is unaffected.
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
    """The manifest path is fixed by the workflow contract: tests/qa/functional/<feature>/04-execution-manifest.json.

    An earlier version looked under tests/qa/api/<domain>/ — a directory that does not exist in the current
    layout, so audit-all's G5/G6 saw no manifest for any compliant feature: waivers, field_matrix and the
    negative-control ledger all went silently dead (only `qa.sh can-close` still checked).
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
    """A case marked Playwright / HTTPRunner must really be referenced by a script.

    Audit finding: cases said "suggested owner: Playwright / HTTPRunner" while one demo had no scripts at all
    and another had 6 of 81 — and the automation gate likewise only checked that artifact files exist, never
    whether those cases were covered by a script. "Owner" had become an empty phrase.

    Reconciliation uses the manifest (qa.sh already validates it) and waivers live there too:
      - functional_cases[].execution_type decides whether automation is needed
      - automation_files[] is the script list; read the case ids each file references
      - automation_waivers: [{case_id, reason, approved_by, date}] for explicit waivers
    """
    mf = find_manifest(domain)
    errors, warns = [], []
    # It must be checked even without a manifest — otherwise "no manifest means no gate", which is how one
    # demo (124 cases, 120 marked automated, zero scripts) escaped inspection entirely.
    if mf:
        data = json.load(open(mf, encoding="utf-8"))
        rel_mf = os.path.relpath(mf, REPO_ROOT)
    else:
        data, rel_mf = {}, None

    md_types = execution_types_from_cases(domain)
    needs: set[str] = {c for c, v in md_types.items() if needs_automation(v)}

    # The manifest's execution_type and the case markdown's owner column must agree — when two sources of
    # truth disagree, nobody can say what the owner was.
    mf_types = {c["case_id"]: str(c.get("execution_type") or "")
                for c in (data.get("functional_cases") or [])}
    # Marked for automation in the source of truth but absent from the manifest -> no manifest-driven gate
    # can see it (field_matrix / automation_waivers / the negative-control ledger). Measured: three cases were
    # in the source of truth and missing from the manifest, and nothing complained.
    if rel_mf:
        drift = sorted(needs - set(mf_types))
        if drift:
            errors.append(
                f"{len(drift)} case(s) carry an automation owner in the case markdown but are missing from the "
                f"manifest's functional_cases — the manifest-driven gates (field_matrix / waivers / "
                f"the negative-control ledger) cannot see them: {', '.join(drift[:8])}"
                f"{' …' if len(drift) > 8 else ''}")
    mismatch = [k for k, v in mf_types.items() if md_types.get(k) and md_types[k] != v]
    if mismatch:
        warns.append(
            f"{len(mismatch)}/{len(mf_types)} case(s) disagree on execution_type between the manifest and the case markdown"
            f" (the manifest is often polluted by execution state into Blocked/N-A): {', '.join(mismatch[:6])}"
            f"{' …' if len(mismatch) > 6 else ''}")
    waived = {}
    for w in (data.get("automation_waivers") or []):
        if not isinstance(w, dict):
            warns.append(f"{rel_mf}: an automation_waivers entry is not an object, so it has no effect: {w!r}")
            continue
        # Measured: the gate told people to use automation_waivers but accepted only `case_id`, so writing
        # `case`/`id` was judged invalid and reported "missing reason/approved_by" (the wrong cause) — the only
        # legal escape hatch was unusable and the message pointed the wrong way. Accept the common spellings and report honestly.
        cid = w.get("case_id") or w.get("case") or w.get("id")
        missing = [k for k in ("reason", "approved_by") if not w.get(k)]
        if not cid:
            missing.insert(0, "case_id")
        if missing:
            warns.append(f"{rel_mf}: an automation_waivers entry misses {'/'.join(missing)}, so it has no effect: {w}")
            continue
        # A waiver reason must hold up. Measured: waiving 49 of 52 with "just do not want to write them" left
        # G5 complaining only about the 3 unregistered ones — a gate could be legally zeroed out.
        reason = str(w.get("reason") or "").strip()
        if REFUSAL_REASON.search(reason) or len(reason) < MIN_REASON_LEN:
            errors.append(f"automation_waivers entry {cid} gives an unacceptable reason (a refusal or too short): "
                          f"{reason!r} — a waiver is 'not automated this round because X', never 'not written'")
            continue
        d = str(w.get("date") or "")
        try:
            age = (_dt.date.today() - _dt.date.fromisoformat(d)).days
            if age > STALE_WAIVER_DAYS:
                warns.append(f"{cid}: the automation waiver has not been reviewed in {age} day(s) (>{STALE_WAIVER_DAYS})")
        except ValueError:
            warns.append(f"{cid}: the automation waiver date is not an ISO date: {d!r}")
        waived[cid] = w

    covered: set[str] = set()
    stubs: set[str] = set()
    unreadable = []
    files = [a.get("file") for a in (data.get("automation_files") or []) if a.get("file")]
    # Besides the files the manifest declares, also scan this domain's automation directory (lenient, to avoid misses)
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
                f"{units} test units share **identical assertions** (only {sigs} distinct signature(s)) — "
                f"this is a hollow shell mass-produced to satisfy the gate, its assertions unrelated to each case; "
                f"the {len(stub_ids)} case(s) it covers do not count as automated")
            ids -= stub_ids
        covered |= ids
    if skipped_placeholder:
        warns.append(f"these files call themselves planned/blocked/draft and do not count as coverage: "
                     f"{', '.join(sorted(set(skipped_placeholder))[:4])}")
    if unreadable:
        warns.append(f"{len(unreadable)} automation file(s) cannot be read (possibly in another repository): "
                     f"{', '.join(unreadable[:3])}")

    # Cross-file homogeneity — the per-file threshold can be dodged by splitting into small files (measured:
    # 3 files x 4 units each escaped the per-file rule). Homogeneity has nothing to do with file boundaries.
    scanned = [f if os.path.isabs(f) else os.path.join(REPO_ROOT, f)
               for f in dict.fromkeys(files)
               if not PLACEHOLDER_FILE.search(os.path.basename(f))]
    for sig, ids in cross_file_stub_cases(scanned).items():
        fresh = (ids & covered) - stubs
        if len(fresh) >= MIN_STUB_UNITS:
            stubs |= fresh
            covered -= fresh
            errors.append(
                f"cross-file homogeneous stubs: {len(fresh)} case(s) share **identical assertion signatures** "
                f"(one signature spanning {len(ids)} case(s) across several files, the same hollow shell); "
                f"they do not count as automated")

    uncovered = sorted(needs - covered - set(waived))
    if needs and not (needs & covered) and waived:
        errors.append(
            f"{len([c for c in waived if c in needs])}/{len(needs)} rely **entirely on waivers** with zero script coverage — "
            "that is not partially automated, it is not automated. A waiver is a rare exception, never the way to pass")
    elif needs and len([c for c in waived if c in needs]) * 100 // len(needs) > 50:
        warns.append(f"automation waivers cover {len([c for c in waived if c in needs])}/{len(needs)} = "
                     f"{len([c for c in waived if c in needs])*100//len(needs)}% (>50%) — "
                     f"the script-coverage number is mostly fiction and the delivery must say so explicitly")
    if uncovered:
        errors.append(
            f"{len(uncovered)}/{len(needs)} case(s) marked for automation are referenced by no script — "
            f"the suggested owner is an empty phrase. Add scripts, set execution_type to Manual (honest), "
            f"or waive them explicitly in the manifest's automation_waivers (reason + approved_by required)"
            + (f"[manifest: {rel_mf}]" if rel_mf else "[this domain has no manifest, so no waiver can be registered]") + ": "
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
    # A single-gate subcommand zero-fills gates that did not run; printing them makes "G2 checked 0 sections"
    # look measured (measured: the clauses subcommand printed 0 while the sections one printed 2).
    ran1 = r1.get("_ran", True)
    ran2 = r2.get("_ran", True)
    if ran1:
        print(f"  meta documents {r1['meta_files']} / case files {r1['case_files']}")
    if ran1 and r1["declared"]:
        cov = r1["referenced"] * 100 // r1["required"] if r1["required"] else 100
        print(f"  G1 clauses: declared {r1['declared']} (of which declared out of scope {len(r1['out_of_scope'])})"
              f" -> required {r1['required']}, referenced {r1['referenced']}, coverage {cov}%")
    elif ran1:
        print("  G1 clauses: **the meta documents declare no clause ids**")
    if ran2:
        print(f"  G2 sections checked: {r2['checked_sections']}")
    if r3:
        print(f"  G3 reports: {r3['files']} -> source of truth {r3['sot']} / judged {r3['judged']}"
              + (f", verdicts {r3['verdicts']}" if r3.get("verdicts") else ""))
    if r4:
        print(f"  G4 numeric claims checked: {r4['claims_checked']}")
    if r5 and r5.get("needs"):
        print(f"  G5 automation: needed {r5['needs']} / covered by scripts {r5['covered']}"
              + (f" / waived {r5.get('waived', 0)}" if r5.get("waived") else ""))
    for e in (r1["errors"] + r2["errors"] + ((r3 or {}).get("errors") or [])
              + ((r4 or {}).get("errors") or []) + ((r5 or {}).get("errors") or [])):
        print(f"    ❌ {e}")
    for w in (r1["warns"] + r2.get("warns", []) + ((r3 or {}).get("warns") or [])
              + ((r4 or {}).get("warns") or []) + ((r5 or {}).get("warns") or [])):
        print(f"    ⚠ {w}")
    if not (r1["errors"] or r2["errors"] or r1["warns"] or r2.get("warns")
            or (r3 or {}).get("errors") or (r3 or {}).get("warns")
            or (r4 or {}).get("errors")):
        print("    PASS")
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
            print(f"{'domain':<28}{'coverage':>9}{'cases':>6}{'judged':>7}{'needed':>9}{'covered':>9}{'errors':>6}")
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
            print(f"\n total errors: {total_err}")
        sys.exit(1 if (args.strict and total_err) else 0)

    if not args.domain:
        sys.exit("[ERR] a domain argument is required")
    r1 = g1(args.domain) if args.cmd == "clauses" else {"_ran": False, "domain": args.domain, "declared": 0, "required": 0,
                                                        "referenced": 0, "out_of_scope": [], "unreferenced": [],
                                                        "dangling": [], "meta_files": 0, "case_files": 0,
                                                        "errors": [], "warns": []}
    r2 = g2(args.domain) if args.cmd == "sections" else {"_ran": False, "domain": args.domain, "checked_sections": 0, "errors": [], "warns": []}
    n = print_one(r1, r2)
    sys.exit(1 if (args.strict and n) else 0)


if __name__ == "__main__":
    main()
