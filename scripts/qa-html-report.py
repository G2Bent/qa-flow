#!/usr/bin/env python3
"""
Generate the Step 04 (qa-execution-full) visual HTML report from result.md.

Deterministic, stdlib-only. Given a feature slug it locates the step-04
``result.md``, renders it into a single self-contained HTML file matching the
reference report style (KPI grid + section cards + failure-screenshot gallery
with click-to-zoom lightbox), and writes it next to result.md.

Failure screenshots are auto-discovered from the Playwright output dir
(``test-failed-*.png`` under ``tests/e2e/test-results``) and base64-embedded so
the report stays portable (no external file refs).

Usage:
  python3 scripts/qa-html-report.py <feature_slug>
  python3 scripts/qa-html-report.py <feature_slug> --date 2026-06-10
  python3 scripts/qa-html-report.py <feature_slug> --result <result.md> --out <report.html>
  python3 scripts/qa-html-report.py <feature_slug> --results-dir tests/e2e/test-results --no-screenshots

Why a script (not hand-authored HTML): past Step 04 runs hand-built the report
ad hoc, producing inconsistent output (one run 2.3MB with screenshots, the next
22KB with none) and was easy to skip. This makes the report reproducible and
embeds screenshots — the part that cannot be authored by hand.
"""
from __future__ import annotations

import argparse
import base64
import datetime as _dt
import hashlib
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CSS = """* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif; background: #f0f2f5; color: #1a1a1a; }
.header { background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%); color: white; padding: 36px 48px; }
.header h1 { font-size: 28px; font-weight: 700; }
.container { max-width: 1400px; margin: 0 auto; padding: 32px 24px; }
.section { background: white; border-radius: 12px; padding: 28px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); margin-bottom: 24px; }
.section-title { font-size: 16px; font-weight: 700; color: #1a1a2e; margin-bottom: 20px; display: flex; align-items: center; gap: 8px; }
.section h3 { font-size: 14px; font-weight: 700; color: #1a1a2e; margin: 18px 0 10px; }
.section h4 { font-size: 13px; font-weight: 700; color: #444; margin: 14px 0 8px; }
.section p { font-size: 13px; line-height: 1.6; color: #444; margin: 8px 0; }
.section ul { margin: 8px 0 8px 22px; }
.section li { font-size: 13px; line-height: 1.7; color: #444; }
.section blockquote { border-left: 3px solid #c7d2fe; background: #f8faff; padding: 10px 14px; margin: 10px 0; font-size: 12.5px; color: #555; line-height: 1.6; border-radius: 0 6px 6px 0; }
.kpi-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px; }
.kpi-card { background: white; border-radius: 12px; padding: 20px 24px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); border-top: 4px solid; }
.kpi-card.total { border-color: #4361ee; }
.kpi-card.pass { border-color: #2a9d8f; }
.kpi-card.fail { border-color: #e63946; }
.kpi-card.skip { border-color: #f4a261; }
.kpi-card.perf { border-color: #9d4edd; }
.kpi-label { font-size: 11px; font-weight: 600; letter-spacing: 1px; text-transform: uppercase; color: #888; margin-bottom: 8px; }
.kpi-value { font-size: 36px; font-weight: 800; line-height: 1; margin-bottom: 8px; }
.kpi-card.total .kpi-value { color: #4361ee; }
.kpi-card.pass .kpi-value { color: #2a9d8f; }
.kpi-card.fail .kpi-value { color: #e63946; }
.kpi-card.skip .kpi-value { color: #f4a261; }
.kpi-card.perf .kpi-value { color: #9d4edd; }
.kpi-change { font-size: 13px; font-weight: 600; }
.kpi-compare { font-size: 11px; color: #aaa; margin-top: 2px; }
.kpi-tags { display: flex; gap: 6px; margin-top: 10px; flex-wrap: wrap; }
.tag { display: inline-block; border-radius: 4px; padding: 2px 8px; font-size: 11px; font-weight: 700; }
.tag.pass { background: #dcfce7; color: #15803d; }
.tag.fail { background: #fee2e2; color: #b91c1c; }
.tag.skip { background: #fef3c7; color: #b45309; }
.kpi-rows { margin-top: 12px; border-top: 1px solid #f0f0f0; }
.kpi-row { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; font-size: 12px; padding: 7px 0; border-bottom: 1px solid #f6f6f6; }
.kpi-row .k { color: #888; flex-shrink: 0; }
.kpi-row .v { font-weight: 600; color: #333; text-align: right; }
.prio-row { margin-bottom: 20px; }
.prio-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 8px; }
.prio-name { font-size: 16px; font-weight: 800; color: #1a1a2e; }
.prio-meta { font-size: 12px; color: #888; }
.prio-rate { font-size: 16px; font-weight: 800; color: #1a1a2e; }
.prio-bar { display: flex; height: 34px; border-radius: 8px; overflow: hidden; background: #f1f5f9; }
.prio-seg { display: flex; align-items: center; justify-content: center; color: #fff; font-size: 12px; font-weight: 700; white-space: nowrap; overflow: hidden; }
.prio-seg.pass { background: #2a9d8f; }
.prio-seg.fail { background: #e63946; }
.prio-seg.skip { background: #f4a261; }
.prio-chip { display: inline-block; padding: 2px 9px; border-radius: 5px; font-size: 11px; font-weight: 800; color: #fff; background: #1a1a2e; }
.prio-chip.p1 { background: #52525b; }
.prio-chip.p2 { background: #e5e7eb; color: #555; }
.prio-chip.sum { background: transparent; color: #1a1a2e; padding-left: 0; font-size: 13px; }
.lh-val { display: inline-block; padding: 2px 8px; border-radius: 5px; font-weight: 700; font-size: 12px; font-family: "SF Mono", Menlo, monospace; }
.lh-val.ok { background: #dcfce7; color: #15803d; }
.lh-val.bad { background: #fee2e2; color: #b91c1c; }
.lh-thresh { font-size: 13px; color: #333; margin: 0 4px 0 8px; }
.lh-path { font-size: 11px; color: #888; margin-top: 4px; }
.lh-verdict { font-weight: 800; font-size: 13px; white-space: nowrap; }
.lh-verdict.pass { color: #15803d; }
.lh-verdict.fail { color: #e63946; }
.fd-spec { display: flex; align-items: baseline; gap: 10px; margin: 26px 0 10px; }
.fd-spec:first-of-type { margin-top: 18px; }
.fd-spec code { font-size: 13px; font-weight: 700; }
.fd-spec-meta { font-size: 12px; color: #888; }
.fd-expect { color: #c1121f; font-size: 12.5px; line-height: 1.6; }
.fd-shot img { height: 76px; border: 1px solid #e5e7eb; border-radius: 6px; cursor: zoom-in; display: block; }
.fd-noshot { height: 76px; width: 120px; border: 1px dashed #d1d5db; border-radius: 6px; display: flex; align-items: center; justify-content: center; font-size: 11px; color: #aaa; }
.fd-nocid { color: #aaa; font-style: italic; font-size: 12px; }
.rt-over { color: #b91c1c; font-weight: 800; white-space: nowrap; }
.ov-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }
.ov-item { background: #f8f9fb; border: 1px solid #eef0f4; border-radius: 10px; padding: 14px 16px; }
.ov-item.wide { grid-column: 1 / -1; }
.ov-k { font-size: 11px; font-weight: 600; letter-spacing: 1px; text-transform: uppercase; color: #888; margin-bottom: 6px; }
.ov-v { font-size: 13px; color: #333; line-height: 1.6; word-break: break-word; }
.verdict-badge { display: inline-block; padding: 3px 10px; border-radius: 6px; font-weight: 700; font-size: 12px; margin-right: 8px; }
.verdict-badge.fail { background: #fee2e2; color: #b91c1c; }
.verdict-badge.pass { background: #dcfce7; color: #15803d; }
.action-table { width: 100%; border-collapse: collapse; font-size: 13px; margin: 8px 0; }
.action-table th { background: #f8f9fa; font-weight: 700; font-size: 11px; letter-spacing: 0.5px; text-transform: uppercase; color: #666; padding: 8px 10px; text-align: left; border-bottom: 2px solid #e9ecef; }
.action-table td { padding: 8px 10px; border-bottom: 1px solid #f0f0f0; vertical-align: top; line-height: 1.5; }
.action-table tr:hover td { background: #fafafa; }
.alert-box { border-radius: 10px; padding: 16px 20px; margin-bottom: 16px; display: flex; gap: 12px; align-items: flex-start; }
.alert-box.blue { background: #eff6ff; border: 1px solid #bfdbfe; }
.alert-box.orange { background: #fffbeb; border: 1px solid #fde68a; }
.alert-box.red { background: #fff5f5; border: 1px solid #fecaca; }
.alert-box.green { background: #f0fdf4; border: 1px solid #bbf7d0; }
.alert-icon { font-size: 20px; margin-top: 1px; }
.alert-title { font-size: 14px; font-weight: 700; margin-bottom: 4px; }
.alert-box.blue .alert-title { color: #1d4ed8; }
.alert-box.orange .alert-title { color: #b45309; }
.alert-box.red .alert-title { color: #b91c1c; }
.alert-box.green .alert-title { color: #15803d; }
.alert-body { font-size: 13px; color: #555; line-height: 1.6; }
.alert-list { margin: 4px 0 0 18px; }
.alert-list li { margin-bottom: 8px; }
.alert-list li:last-child { margin-bottom: 0; }
code { background: #f1f5f9; padding: 1px 6px; border-radius: 3px; font-size: 12px; font-family: "SF Mono", Menlo, monospace; color: #0f3460; }
/* 围栏代码块：请求体/响应体载荷。限高 + 可滚动 —— 有些响应体上百行，
   不限高的话单条用例就把整页撑爆，读者要滚半天才看到下一条。 */
pre.codeblock { background: #0f172a; border: 1px solid #1e293b; border-radius: 6px; padding: 12px 14px; overflow: auto; max-height: 420px; margin: 10px 0 14px; }
pre.codeblock code { background: transparent; color: #e2e8f0; padding: 0; font-size: 11.5px; line-height: 1.55; white-space: pre; display: block; }
pre.codeblock::-webkit-scrollbar { height: 9px; width: 9px; }
pre.codeblock::-webkit-scrollbar-thumb { background: #334155; border-radius: 5px; }
.shot-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 16px; }
.shot-card { border: 1px solid #eee; border-radius: 8px; overflow: hidden; background: #fafafa; }
.shot-card img { width: 100%; max-height: 120px; object-fit: cover; cursor: zoom-in; display: block; border-bottom: 1px solid #eee; }
.shot-cap { font-size: 11px; color: #555; padding: 8px 10px; line-height: 1.4; word-break: break-all; }
.lightbox { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.85); z-index: 999; align-items: center; justify-content: center; padding: 24px; cursor: zoom-out; }
.lightbox img { max-width: 95%; max-height: 95%; border-radius: 4px; box-shadow: 0 8px 40px rgba(0,0,0,0.5); }
"""

LIGHTBOX_JS = """
  function openLightbox(src){var lb=document.getElementById('lightbox');document.getElementById('lightbox-img').src=src;lb.style.display='flex';document.body.style.overflow='hidden';}
  function closeLightbox(e){if(e)e.stopPropagation();document.getElementById('lightbox').style.display='none';document.body.style.overflow='';}
  document.addEventListener('keydown',function(e){if(e.key==='Escape')closeLightbox();});
"""


# --------------------------------------------------------------------------
# Minimal Markdown -> HTML (subset used by result.md)
# --------------------------------------------------------------------------

def _inline(text: str) -> str:
    """Render inline markdown (escape -> code -> bold -> links)."""
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                 lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
                 out)
    return out


def _is_table_row(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and s.count("|") >= 2


def _is_table_sep(line: str) -> bool:
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line)) and "-" in line


def _split_row(line: str) -> list[str]:
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def md_to_html(md: str) -> str:
    """Convert a markdown body (no top-level ## headings) into HTML blocks."""
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)
    para: list[str] = []

    def flush_para():
        if para:
            joined = " ".join(p.strip() for p in para if p.strip())
            if joined:
                out.append(f"<p>{_inline(joined)}</p>")
            para.clear()

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # blank line
        if not stripped:
            flush_para()
            i += 1
            continue

        # 围栏代码块 ```lang … ```
        #
        # 原来完全没处理：```json 块被当普通段落，多行 JSON 被 " ".join 压成一行长
        # 文本塞进 <p>，等于不可读。2026-08-20 实测 —— HTML 报告里 52 条用例的请求体
        # 与响应体全部糊成单行，而这些载荷正是报告存在的理由。
        if stripped.startswith("```"):
            flush_para()
            lang = stripped[3:].strip()
            i += 1
            buf: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # 跳过收尾的 ```
            body = html.escape("\n".join(buf), quote=False)
            cls = f' class="lang-{html.escape(lang, quote=True)}"' if lang else ""
            out.append(f'<pre class="codeblock"><code{cls}>{body}</code></pre>')
            continue

        # table block
        if _is_table_row(line) and i + 1 < n and _is_table_sep(lines[i + 1]):
            flush_para()
            header = _split_row(line)
            i += 2  # skip header + separator
            rows = []
            while i < n and _is_table_row(lines[i]):
                rows.append(_split_row(lines[i]))
                i += 1
            th = "".join(f"<th>{_inline(c)}</th>" for c in header)
            trs = []
            for r in rows:
                tds = "".join(f"<td>{_inline(c)}</td>" for c in r)
                trs.append(f"<tr>{tds}</tr>")
            out.append(
                f'<table class="action-table"><thead><tr>{th}</tr></thead>'
                f'<tbody>{"".join(trs)}</tbody></table>'
            )
            continue

        # H1 already rendered in the page header — drop it from the body
        if re.match(r"^#\s+(?!#)", stripped):
            i += 1
            continue

        # headings (### / #### inside a section body)
        m = re.match(r"^(#{3,6})\s+(.*)$", stripped)
        if m:
            flush_para()
            level = min(len(m.group(1)), 4)  # cap at h4 visual
            out.append(f"<h{level}>{_inline(m.group(2))}</h{level}>")
            i += 1
            continue

        # blockquote (collapse consecutive > lines)
        if stripped.startswith(">"):
            flush_para()
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner = "<br>".join(_inline(b) for b in buf if b.strip())
            out.append(f"<blockquote>{inner}</blockquote>")
            continue

        # unordered / ordered list
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            flush_para()
            items = []
            while i < n and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                item = re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i])
                items.append(f"<li>{_inline(item)}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # plain paragraph line
        para.append(line)
        i += 1

    flush_para()
    return "\n".join(out)


# --------------------------------------------------------------------------
# result.md parsing
# --------------------------------------------------------------------------

HEADING_ALIASES = [
    ("## Execution overview", "## 执行概览"),
    ("## Key findings this round", "## 本轮关键发现"),
    ("## Pass rate by priority", "## 通过率按优先级聚合"),
    ("## Failure detail", "## 失败详情"),
    ("## API automation failure detail", "## 接口自动化失败详情"),
    ("## Skip detail", "## Skip 详情"),
    ("## Test results", "## 测试执行结果"),
    ("## Changes this round", "## 本轮变更"),
    ("## Failure summary", "## 失败摘要"),
    ("## Not-executed notes", "## 未执行说明"),
    ("## §Lighthouse performance monitoring", "## §Lighthouse 性能监控"),
    ("## §HTTPRunner Response Time", "## §HTTPRunner Response Time"),
    ("### rt over-threshold endpoints", "### rt 超阈接口清单"),
]


def normalize_headings(md: str) -> str:
    """Accept English result.md headings by mapping them onto the canonical ones.

    The renderers below key on the canonical Chinese headings, and result.md may
    be written in either language: map whole heading lines before parsing so both
    read the same. The fingerprint is computed on the raw text and stays untouched.
    """
    out = []
    for line in md.split("\n"):
        stripped = line.strip()
        replaced = None
        for en, zh in HEADING_ALIASES:
            if stripped == en or stripped.startswith(en + " "):
                replaced = line.replace(en, zh, 1)
                break
        out.append(replaced if replaced is not None else line)
    return "\n".join(out)


def parse_sections(md: str):
    """Return (preamble_md, [(title, body_md), ...]) split on '## ' headings."""
    lines = md.split("\n")
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    cur: list[str] | None = None
    for line in lines:
        m = re.match(r"^##\s+(?!#)(.*)$", line)  # '## ' but not '### '
        if m:
            cur = []
            sections.append((m.group(1).strip(), cur))
        elif cur is None:
            preamble.append(line)
        else:
            cur.append(line)
    return "\n".join(preamble), [(t, "\n".join(b)) for t, b in sections]


def _nums(pattern: str, text: str):
    m = re.search(pattern, text)
    return m.group(1) if m else None


def extract_kpis(md: str) -> list[dict]:
    """KPI cards from execution rows and the optional functional baseline summary.

    Card 1: 本轮实际执行数 (Playwright + HTTPRunner + 本轮人工验证)
    Card 2: 完整基线闭环率 (when baseline/evidence/blocked counts are present)
    Card 3: 本轮已执行通过率 (合并通过率 + 两类细分; 跳过不计入分母)
    Card 4: 性能测试 Lighthouse (页面通过数 / 通过率)
    """
    pw_row = hr_row = lh_row = mv_row = functional_row = ""
    for line in md.split("\n"):
        if not _is_table_row(line):
            continue
        low = line.lower()
        # 2026-07-31 扩展：除 Playwright 外，也认「浏览器实测 / 人工核对」这类端到端行。
        # 起因：本轮主体是 Claude in Chrome 驱动真实会话逐条核对，不是 Playwright。
        # 先前为迁就本解析器把该行标成 "Playwright" —— 那是**为了工具而扭曲事实**，已纠正：
        # 正确做法是让工具认识真实的执行方式。
        if ("playwright" in low or "浏览器实测" in line or "人工核对" in line) and not pw_row:
            pw_row = line
        elif "httprunner" in low and not hr_row:
            hr_row = line
        elif "lighthouse" in low and not lh_row:
            lh_row = line
        elif "functional business cases" in low and not functional_row:
            functional_row = line
        # 2026-07-31 新增第三类证据来源：**人工验证**。
        # 起因：本需求 241 条用例中 178 条由需求负责 QA 人工验证通过，自动化未覆盖。
        # 若 KPI 只算自动化两层，首屏会显示 93 —— 读者会误以为只测了 93 条。
        # 这一层单独识别、单独展示，**不与自动化混为一谈**。
        elif ("人工验证" in line or "人工实测" in line) and not mv_row:
            mv_row = line

    def _int(pat, row):
        v = _nums(pat, row)
        return int(v) if v is not None else None

    def _duration(row):
        """Pull a human duration out of the row, e.g. '20.3 min, 2 workers' / '~58s'."""
        for m in re.finditer(r"[（(]([^（）()]+)[）)]", row):
            seg = m.group(1)
            if re.search(r"\d\s*(?:min|分钟|h|小时|s|秒|ms)\b|\d\s*s\b|~\s*\d", seg):
                return seg.strip()
        return None

    pw_p = _int(r"(\d+)\s*passed", pw_row) if pw_row else None
    pw_f = _int(r"(\d+)\s*failed", pw_row) if pw_row else None
    pw_s = _int(r"(\d+)\s*skipped", pw_row) if pw_row else None
    hr_p = _int(r"(\d+)\s*passed", hr_row) if hr_row else None
    hr_f = _int(r"(\d+)\s*failed", hr_row) if hr_row else None
    mv_p = _int(r"(\d+)\s*passed", mv_row) if mv_row else None
    mv_f = _int(r"(\d+)\s*failed", mv_row) if mv_row else None
    pw_dur = _duration(pw_row) if pw_row else None
    hr_dur = _duration(hr_row) if hr_row else None

    kpis: list[dict] = []

    designed_match = re.search(r"\|\s*Designed functional cases\s*\|\s*(\d+)\s*\|", md, re.IGNORECASE)
    applicable_match = re.search(r"\|\s*Applicable / executed cases\s*\|\s*(\d+)\s*\|", md, re.IGNORECASE)
    functional_pass = _int(r"(\d+)\s*passed", functional_row) if functional_row else None
    functional_fail = _int(r"(\d+)\s*failed", functional_row) if functional_row else None
    functional_blocked = _int(r"(\d+)\s*BLOCKED", functional_row) if functional_row else None
    functional_na = _int(r"(\d+)\s*N/A", functional_row) if functional_row else None

    if designed_match and functional_row:
        designed = int(designed_match.group(1))
        applicable = int(applicable_match.group(1)) if applicable_match else designed - (functional_na or 0)
        kpis.append({
            "cls": "total",
            "label": "功能用例总数",
            "value": str(designed),
            "change": "逐 Case ID 对账，非自动化脚本数量",
            "rows": [
                ("适用并已尝试", f"{applicable} 条"),
                ("N/A（保留追溯）", f"{functional_na or 0} 条"),
            ],
            "sub": "完整结果以功能 case 为口径；Playwright 仅作为其中一部分执行证据",
        })
        kpis.append({
            "cls": "fail" if functional_fail else ("skip" if functional_blocked else "pass"),
            "label": "功能验收结论",
            "value": "FAIL" if functional_fail else ("BLOCKED" if functional_blocked else "PASS"),
            "change": f"PASS {functional_pass or 0} / FAIL {functional_fail or 0} / BLOCKED {functional_blocked or 0}",
            "tags": [
                ("pass", f"✅ Pass {functional_pass or 0}"),
                ("fail", f"❌ Fail {functional_fail or 0}"),
                ("skip", f"⏭ Blocked {functional_blocked or 0}"),
            ],
            "rows": [("N/A", f"{functional_na or 0} 条")],
            "sub": "存在未修缺陷，因此本需求不能关闭",
        })

    pw_total = (pw_p or 0) + (pw_f or 0) + (pw_s or 0) if pw_row else None
    hr_total = (hr_p or 0) + (hr_f or 0) if hr_row else None
    mv_total = (mv_p or 0) + (mv_f or 0) if mv_row else None

    # Card 1 — 自动化/人工执行证据数量（含每层执行时长）。
    # 当 result.md 提供完整 functional inventory 时，不再把脚本数称为“本轮实际执行数”。
    if pw_total is not None or hr_total is not None or mv_total is not None:
        grand = (pw_total or 0) + (hr_total or 0) + (mv_total or 0)
        rows = []
        if pw_total is not None:
            rows.append(("端到端页面测试（Playwright）",
                         f"{pw_total} 条" + (f" · 耗时 {pw_dur}" if pw_dur else "")))
        if hr_total is not None:
            rows.append(("接口自动化测试（HTTPRunner）",
                         f"{hr_total} 条" + (f" · 耗时 {hr_dur}" if hr_dur else "")))
        if mv_total is not None:
            rows.append(("人工验证（QA 逐条核对）", f"{mv_total} 条"))
        # grand == 0 时不能就这么摆一个「0」上去。
        #
        # 这张卡只认 Playwright spec 与 HTTPRunner yml 两种载体。用自研 harness 执行的
        # 需求（demo-e 的 52 条走 runner / runner / runner）在这里恒为 0 ——
        # 而这是同事打开报告看到的**第一个数字**，读成「什么都没跑」。
        # 2026-08-20 实测：52 条全部执行完毕、52 条有四段证据载荷，卡片却显示 0。
        # 所以退回到报告自己声明的证据载荷数，并把口径写清楚。
        if grand:
            kpis.append({"cls": "total", "label": "自动化与人工执行证据", "value": str(grand),
                         "change": "这是执行载体数量，不是功能用例总数", "rows": rows,
                         "sub": f"含条件跳过 {pw_s} 条" if pw_s else ""})
        else:
            m_ev = re.search(r"其中\*{0,2}有\*{0,2}请求体\+响应体载荷\s*\|\s*\*{0,2}(\d+)", md)
            m_api = re.search(r"接口层用例（HTTPRunner/Pytest）\s*\|\s*(\d+)", md)
            if m_ev and m_api:
                kpis.append({
                    "cls": "total", "label": "接口证据载荷", "value": m_ev.group(1),
                    "change": f"{m_ev.group(1)}/{m_api.group(1)} 条接口用例附完整载荷",
                    "rows": [("载荷内容", "如何执行 / 请求体 / 响应体 / 逐字段对照"),
                             ("执行载体", "自研 harness（runner / runner / runner），"
                                          "非 Playwright / HTTPRunner yml")],
                    "sub": "本需求无 UI 面，故无截图；证据形式为接口载荷"})

    # Card 2 — 完整 functional baseline 的闭环率。
    # 这张卡避免 "1/1 passed = 100%" 被误读成整个需求 100% 通过。
    baseline_match = re.search(r"Functional\s*(?:baseline|基线)\s*[：:]\s*(\d+)", md, re.IGNORECASE)
    coverage_match = re.search(
        r"自动化\s*PASS\s*=\s*(\d+)\s*/\s*历史\s*live evidence\s*=\s*(\d+)\s*/\s*Blocked\s*=\s*(\d+)",
        md,
        re.IGNORECASE,
    )
    if baseline_match and coverage_match:
        baseline = int(baseline_match.group(1))
        automated_pass = int(coverage_match.group(1))
        historical_evidence = int(coverage_match.group(2))
        blocked = int(coverage_match.group(3))
        closed = automated_pass + historical_evidence
        closure_rate = closed / baseline * 100 if baseline else 0
        kpis.append({
            "cls": "skip" if blocked else "pass",
            "label": "完整基线闭环率",
            "value": f"{closure_rate:.1f}%",
            "change": f"{closed} / {baseline} 条已有可接受验证证据",
            "tags": [("pass", f"已有证据 {closed}"), ("skip", f"Blocked {blocked}")],
            "rows": [
                ("本轮自动化通过", f"{automated_pass} 条"),
                ("历史 live evidence", f"{historical_evidence} 条"),
                ("尚未闭环", f"{blocked} 条"),
            ],
            "sub": "闭环率 =（本轮通过 + 可复用 live evidence）÷ Functional baseline；Blocked 计入未闭环",
        })

    # Card 3 — 本轮已执行通过率（跳过不计入分母）
    executed = (pw_p or 0) + (pw_f or 0) + (hr_p or 0) + (hr_f or 0) + (mv_p or 0) + (mv_f or 0)
    passed_all = (pw_p or 0) + (hr_p or 0) + (mv_p or 0)
    failed_all = (pw_f or 0) + (hr_f or 0) + (mv_f or 0)
    if executed:
        # ⚠️ 有失败时**绝不**显示 100% —— 215/216 四舍五入会变 100%，读者会误判"全通过"。
        # 规则：failed>0 时保留 1 位小数并向下取整（math.floor），确保 <100。
        import math as _math
        _raw = passed_all / executed * 100
        rate = round(_raw) if failed_all == 0 else _math.floor(_raw * 10) / 10
        tags = [("pass", f"✅ Pass {passed_all}"), ("fail", f"❌ Fail {failed_all}")]
        if pw_s:
            tags.append(("skip", f"⏭ Skip {pw_s}"))
        rows = []
        if pw_row:
            rows.append(("端到端页面测试",
                         f"✅ {pw_p or 0} · ❌ {pw_f or 0} · ⏭ {pw_s or 0}"))
        if hr_row:
            rows.append(("接口自动化测试", f"✅ {hr_p or 0} · ❌ {hr_f or 0}"))
        if mv_row:
            rows.append(("人工验证（QA 逐条核对）", f"✅ {mv_p or 0} · ❌ {mv_f or 0}"))
        kpis.append({"cls": "pass", "label": "自动化通过率（非整体）", "value": f"{rate}%",
                     "change": f"{passed_all} / {executed} 条已执行用例通过",
                     "tags": tags, "rows": rows,
                     "sub": "通过率 = Pass ÷ (Pass + Fail)，Skip 不计入分母"
                            + "；仅反映已执行子集，不能作为完整需求通过率"})

    # Card — 未修缺陷（open bugs）
    # 为什么要这张卡：通过率只统计"本次执行的自动化结果"。若缺陷的复现依赖不稳定前提
    # （如后端候选池非空），或该缺陷根本没有自动化覆盖，就会出现「100% 通过 + 仍有未修 Bug」
    # 的误导性组合。此卡把 result.md 里已登记的缺陷单独提出来，与通过率并列展示。
    bugs = _parse_open_bugs(md)
    if bugs:
        kpis.append({"cls": "fail", "label": "未修缺陷（阻塞发布）", "value": str(len(bugs)),
                     "change": "本次执行未必触发 —— 通过率不反映这些缺陷",
                     "rows": [(b["id"], b["title"][:46]) for b in bugs],
                     "sub": "缺陷是否修复须独立复核；哨兵用例转绿≠缺陷消除"})

    # Card 3 — 性能测试（Lighthouse）
    if lh_row:
        fails = len(re.findall(r"\bFAIL\b", lh_row, re.IGNORECASE))
        passes = len(re.findall(r"\bPASS\b", lh_row, re.IGNORECASE))
        seen = fails + passes
        if seen:
            lh_rate = round(passes / seen * 100)
            kpis.append({"cls": "perf", "label": "性能测试（Lighthouse）", "value": f"{lh_rate}%",
                         "change": f"{passes} / {seen} 个页面通过性能门禁",
                         "tags": [("pass", f"✅ Pass {passes}"), ("fail", f"❌ Fail {fails}")],
                         "sub": "门禁阈值：LCP ≤ 2500ms · TBT ≤ 200ms · CLS ≤ 0.1（median of 3 runs）"})
        else:
            kpis.append({"cls": "perf", "label": "性能测试（Lighthouse）", "value": "—",
                         "change": "", "sub": "LCP / TBT / CLS 门禁"})
    return kpis


def _parse_open_bugs(md: str) -> list[dict]:
    """从 result.md 抽取已登记的未修缺陷。

    识别两种写法（本仓 execution result.md 现行格式）：
      - `**[bug] PROJ-1234** — <title>`
      - `- **[bug] PROJ-1234**（...）— <title>`
    只取 `## 本轮关键发现` 之后、下一个 `## ` 之前的区块，避免误抓正文提及。
    """
    # 优先在「发布结论」区找（那里列的就是阻塞发布的缺陷）；否则退回「本轮关键发现」；再否则全文。
    zone = md
    for head in (r"发布结论", r"本轮关键发现"):
        m = re.search(r"^##\s*" + head + r"\s*$(.*?)(?=^##\s|\Z)", md, re.M | re.S)
        if m and re.search(r"SA-\d+", m.group(1)):
            zone = m.group(1)
            break
    out, seen = [], set()
    # 兼容三种写法：`[bug] SA-x — t` / `**SA-x** — t` / `1. **SA-x** — t`
    pat = r"(?:\[bug\]\s*)?\*{0,2}(SA-\d+)\*{0,2}\s*(?:（[^）]*）)?\s*[—\-–:：]\s*([^\n]+)"
    for mm in re.finditer(pat, zone):
        bid = mm.group(1)
        if bid in seen:
            continue
        seen.add(bid)
        title = re.sub(r"[*`]", "", mm.group(2)).strip()
        out.append({"id": bid, "title": title})
    return out


# --------------------------------------------------------------------------
# Screenshot discovery
# --------------------------------------------------------------------------

def discover_screenshots(results_dir: Path) -> list[tuple[str, Path]]:
    """Find failure screenshots; return [(caption, path), ...] sorted by path."""
    if not results_dir.exists():
        return []
    shots = []
    # Playwright on-failure default name is test-failed-*.png; fall back to any png.
    candidates = sorted(results_dir.rglob("test-failed-*.png"))
    if not candidates:
        candidates = sorted(results_dir.rglob("*.png"))
    for p in candidates:
        # caption: parent folder name (the test slug) is more meaningful than file
        cap = p.parent.name if p.parent != results_dir else p.stem
        shots.append((cap, p))
    return shots


def embed_png(path: Path) -> str:
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"


def source_fingerprint(md_text: str) -> str:
    """sha256 over result.md normalized to exclude self-referential lines.

    可视化报告 回链行（本地报告文件名 + 上传 URL）和 UPLOAD_BLOCKED 标记是在
    报告生成 **之后** 才回写进 result.md 的——把这些行剔除后再哈希，指纹在
    回写前后保持稳定；而 result.md 的任何其他改动都会使指纹失效，迫使重新
    生成报告。close-gate [CLOSE-GATE-12] 用同一归一化口径校验。
    """
    lines = [
        line for line in md_text.split("\n")
        if "-full-qa-report-" not in line
        and not re.search(r"https?://\S+", line)
        and "UPLOAD_BLOCKED" not in line
    ]
    return hashlib.sha256("\n".join(lines).rstrip().encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# 本轮关键发现 -> alert boxes
# --------------------------------------------------------------------------

HIGHLIGHT_SECTION_PAT = re.compile(r"本轮关键发现|关键发现|本轮执行重点|执行重点")

# bullet 前缀 tag -> (box color, icon, 默认标题前缀)
HIGHLIGHT_TAGS = {
    "bug": ("red", "🐞", "重点 Bug"),
    "fixed": ("green", "✅", "已修复"),
    "risk": ("orange", "⚠️", "风险"),
    "info": ("blue", "ℹ️", "说明"),
}


def render_highlights(body_md: str) -> str:
    """Render a 关键发现 section body into alert boxes, one box per tag type.

    Bullet convention:
      - [bug] <标题>：<端到端业务语言描述>
      - [fixed] / [risk] / [info] 同理
    同一 tag 的多条 bullet 合并进同一张卡片（如 3 个 bug 合成一张红卡）。
    Bullets without a recognized tag fall back to the info group.
    Non-bullet lines are rendered as regular markdown below the boxes.
    """
    grouped: dict[str, list[tuple[str, str]]] = {}
    order: list[str] = []
    rest: list[str] = []
    for line in body_md.split("\n"):
        m = re.match(r"^\s*[-*]\s+\[(\w+)\]\s*(.*)$", line)
        if not m:
            m2 = re.match(r"^\s*[-*]\s+(.*)$", line)
            if m2 and m2.group(1).strip():
                tag, text = "info", m2.group(1)
            else:
                rest.append(line)
                continue
        else:
            tag, text = m.group(1).lower(), m.group(2)
        if tag not in HIGHLIGHT_TAGS:
            tag = "info"
        _, _, fallback = HIGHLIGHT_TAGS[tag]
        # split 标题：正文 (full-width or ascii colon)
        sp = re.split(r"[：:]", text, maxsplit=1)
        if len(sp) == 2 and sp[0].strip():
            item_title, item_body = sp[0].strip(), sp[1].strip()
        else:
            item_title, item_body = fallback, text.strip()
        if tag not in grouped:
            grouped[tag] = []
            order.append(tag)
        grouped[tag].append((item_title, item_body))

    boxes: list[str] = []
    for tag in order:
        color, icon, label = HIGHLIGHT_TAGS[tag]
        items = grouped[tag]
        if len(items) == 1:
            t, b = items[0]
            body_html = (f'<div class="alert-title">{_inline(t)}</div>'
                         f'<div class="alert-body">{_inline(b)}</div>')
        else:
            lis = "".join(f'<li><b>{_inline(t)}</b>：{_inline(b)}</li>' for t, b in items)
            body_html = (f'<div class="alert-title">{html.escape(label)}（{len(items)} 个）</div>'
                         f'<div class="alert-body"><ul class="alert-list">{lis}</ul></div>')
        boxes.append(
            f'<div class="alert-box {color}"><div class="alert-icon">{icon}</div><div>'
            f"{body_html}</div></div>"
        )
    out = "".join(boxes)
    rest_html = md_to_html("\n".join(rest)).strip()
    if rest_html:
        out += rest_html
    return out


# --------------------------------------------------------------------------
# 通过率按优先级聚合 -> stacked bars + summary table
# --------------------------------------------------------------------------

PRIORITY_SECTION_PAT = re.compile(r"优先级")


def render_priority(body_md: str, exec_total: int | None = None,
                    exec_detail: str = "") -> str:
    """Render the per-priority pass-rate module from a markdown table.

    Expects rows like `| P0 | 153 | 100 | 17 | 36 |`
    (优先级 / 总数 / passed / failed / skipped). 合计 row is recomputed.

    exec_total/exec_detail: KPI 卡的执行条数口径，用于在数据口径框里做交叉说明，
    避免读者拿 case 维度的数字去对执行维度的 KPI。
    """
    rows = []
    for line in body_md.split("\n"):
        if not _is_table_row(line) or _is_table_sep(line):
            continue
        cells = _split_row(line)
        if len(cells) < 5 or not re.match(r"^P\d$", cells[0].strip(), re.IGNORECASE):
            continue
        try:
            rows.append({
                "prio": cells[0].strip().upper(),
                "total": int(cells[1]), "p": int(cells[2]),
                "f": int(cells[3]), "s": int(cells[4]),
            })
        except ValueError:
            continue
    if not rows:
        return ""

    sample = sum(r["total"] for r in rows)
    out: list[str] = []

    # 数据口径 info box（与 KPI 卡的执行条数口径交叉说明）
    cross_note = ""
    if exec_total is not None and exec_total != sample:
        detail = f"（{exec_detail}）" if exec_detail else ""
        cross_note = (
            f'<br><b>与上方 KPI 卡的关系</b>：KPI 按执行条数统计（本轮 {exec_total} 条{detail}），'
            f'本模块按 catalog case 维度统计（{sample} 个）。一个 case 可对应多条执行'
            '（live + boundary 双跑、接口双目录采集），未标优先级的执行不计入本表——两边数字不要求相等。'
        )
    out.append(
        '<div class="alert-box blue"><div class="alert-icon">📐</div><div>'
        '<div class="alert-title">数据口径</div>'
        f'<div class="alert-body">样本：{sample} 个有优先级标记的 catalog cases。<br>'
        '<b>通过率（按可执行）</b> = pass ÷ (pass + fail)，不含 skip；推荐看这个判断回归健康度。<br>'
        '<b>通过率（按总数）</b> = pass ÷ total，含 skip；反映整体功能覆盖。'
        f'{cross_note}</div></div></div>'
    )

    # stacked bars
    for r in rows:
        execu = r["p"] + r["f"]
        rate_exec = (r["p"] / execu * 100) if execu else 100.0
        segs = []
        for key, cls, name in (("p", "pass", "pass"), ("f", "fail", "fail"), ("s", "skip", "skip")):
            n = r[key]
            if not n:
                continue
            pct = n / r["total"] * 100
            segs.append(f'<div class="prio-seg {cls}" style="width:{pct:.1f}%">'
                        f'{n} {name} ({pct:.0f}%)</div>')
        out.append(
            '<div class="prio-row">'
            f'<div class="prio-head"><span class="prio-name">{html.escape(r["prio"])}</span>'
            f'<span class="prio-meta">{r["total"]} cases · 通过率 (按可执行)</span>'
            f'<span class="prio-rate">{rate_exec:.1f}%</span></div>'
            f'<div class="prio-bar">{"".join(segs)}</div></div>'
        )

    # summary table（合计自动重算）
    tp = sum(r["p"] for r in rows)
    tf = sum(r["f"] for r in rows)
    ts = sum(r["s"] for r in rows)
    trs = []
    chip_cls = {"P0": "", "P1": " p1", "P2": " p2"}
    for r in rows:
        execu = r["p"] + r["f"]
        rate_exec = (r["p"] / execu * 100) if execu else 100.0
        rate_total = r["p"] / r["total"] * 100 if r["total"] else 0.0
        trs.append(
            f'<tr><td><span class="prio-chip{chip_cls.get(r["prio"], " p2")}">{html.escape(r["prio"])}</span></td>'
            f'<td><b>{r["total"]}</b></td>'
            f'<td style="color:#2a9d8f;font-weight:700">{r["p"]}</td>'
            f'<td style="color:#e63946;font-weight:700">{r["f"]}</td>'
            f'<td style="color:#f4a261;font-weight:700">{r["s"]}</td>'
            f'<td><b>{rate_exec:.1f}%</b></td><td>{rate_total:.1f}%</td></tr>'
        )
    t_exec = tp + tf
    t_rate_exec = (tp / t_exec * 100) if t_exec else 100.0
    t_rate_total = tp / sample * 100 if sample else 0.0
    trs.append(
        f'<tr style="background:#f8f9fa"><td><span class="prio-chip sum">合计</span></td>'
        f'<td><b>{sample}</b></td>'
        f'<td style="color:#2a9d8f;font-weight:700">{tp}</td>'
        f'<td style="color:#e63946;font-weight:700">{tf}</td>'
        f'<td style="color:#f4a261;font-weight:700">{ts}</td>'
        f'<td><b>{t_rate_exec:.1f}%</b></td><td><b>{t_rate_total:.1f}%</b></td></tr>'
    )
    out.append(
        '<table class="action-table"><thead><tr>'
        '<th>优先级</th><th>总数</th>'
        '<th style="color:#2a9d8f">Passed</th><th style="color:#e63946">Failed</th>'
        '<th style="color:#f4a261">Skipped</th>'
        '<th>通过率（可执行）</th><th>通过率（总数）</th>'
        f'</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    )
    return "".join(out)


# --------------------------------------------------------------------------
# Lighthouse 性能监控 -> per-page metric tiles
# --------------------------------------------------------------------------

LH_SECTION_PAT = re.compile(r"Lighthouse")


def render_lighthouse(body_md: str) -> str:
    """Render the Lighthouse section: one row card per page with metric tiles.

    Parses the markdown table（| 页面 | LCP… | TBT… | CLS… | 结论 |）whose
    metric cells look like `2453ms ✅` / `463ms ❌`. Non-table content
    (报告路径 blockquote 等) renders below the cards. Falls back to plain
    markdown if no table is found (e.g. LH_OPT_OUT).
    """
    lines = body_md.split("\n")
    header: list[str] | None = None
    rows: list[list[str]] = []
    rest: list[str] = []
    i = 0
    while i < len(lines):
        if header is None and _is_table_row(lines[i]) and i + 1 < len(lines) and _is_table_sep(lines[i + 1]):
            header = _split_row(lines[i])
            i += 2
            while i < len(lines) and _is_table_row(lines[i]):
                rows.append(_split_row(lines[i]))
                i += 1
            continue
        rest.append(lines[i])
        i += 1

    if not header or not rows:
        return md_to_html(body_md)

    def metric_label(h: str) -> tuple[str, str]:
        """'LCP (≤2500ms)' -> ('LCP', '≤2500ms'); 'INP·TBT (median)' -> ('INP·TBT', 'median')"""
        m = re.match(r"([^（(]+)[（(]([^）)]*)[）)]", h.strip())
        if m:
            return m.group(1).strip(), m.group(2).strip()
        return h.strip(), ""

    ths = ["<th>页面</th>"]
    for h in header[1:-1]:
        label, _ = metric_label(h)
        ths.append(f"<th>{html.escape(label)} (median)</th>")
    ths.append("<th>总结果</th>")

    trs: list[str] = []
    for r in rows:
        if len(r) != len(header) or len(r) < 3:
            continue
        name, verdict = r[0], r[-1]
        is_pass = bool(re.search(r"PASS|通过", verdict, re.IGNORECASE)) and not re.search(r"FAIL|未通过", verdict, re.IGNORECASE)
        # 'order-list `/os/orders`' -> chip + path line
        m = re.match(r"^(\S+)\s+`([^`]+)`\s*$", name.strip())
        if m:
            name_html = (f"<code>{html.escape(m.group(1))}</code>"
                         f'<div class="lh-path">{html.escape(m.group(2))}</div>')
        else:
            name_html = _inline(name)
        tds = [f"<td>{name_html}</td>"]
        for h, cell in zip(header[1:-1], r[1:-1]):
            _, threshold = metric_label(h)
            ok = "✅" in cell and "❌" not in cell
            value = cell.replace("✅", "").replace("❌", "").strip()
            thresh_html = ""
            if threshold:
                pretty = re.sub(r"^≤\s*", "≤ ", threshold)
                thresh_html = f'<span class="lh-thresh">{html.escape(pretty)}</span>'
            tds.append(
                f'<td style="white-space:nowrap"><span class="lh-val {"ok" if ok else "bad"}">{html.escape(value)}</span>'
                f'{thresh_html}{"✅" if ok else "❌"}</td>'
            )
        v_cls = "pass" if is_pass else "fail"
        v_txt = "✅ PASS" if is_pass else "❌ FAIL"
        tds.append(f'<td><span class="lh-verdict {v_cls}">{v_txt}</span></td>')
        trs.append(f'<tr>{"".join(tds)}</tr>')

    out = [f'<table class="action-table"><thead><tr>{"".join(ths)}</tr></thead>'
           f'<tbody>{"".join(trs)}</tbody></table>']
    rest_html = md_to_html("\n".join(rest)).strip()
    if rest_html:
        out.append(rest_html)
    return "".join(out)


# --------------------------------------------------------------------------
# 失败详情 -> per-spec tables with inline screenshots
# --------------------------------------------------------------------------

FAILDETAIL_SECTION_PAT = re.compile(r"失败详情")


def render_fail_details(body_md: str, shots_data: list[tuple[str, str]],
                        expected_count: int | None = None
                        ) -> tuple[str, int, set[int]]:
    """Render the 失败详情 section: spec-grouped failure tables, one screenshot per row.

    Expects `### <spec>.spec.ts` subsections each holding a table:
      | P | Case ID | 模块 | 用例标题 | 不通过的预期 | 文件:行 |
    不通过的预期 must already be authored in end-to-end user language.

    shots_data: [(label, datauri)] — rows are matched to screenshots by Case ID
    substring in the Playwright result-dir label. Returns (html, fail_count,
    used_shot_indices) so the bottom gallery can show only unmatched shots.
    """
    groups: list[tuple[str, list[list[str]]]] = []
    for line in body_md.split("\n"):
        m = re.match(r"^###\s+(.+)$", line.strip())
        if m:
            groups.append((m.group(1).strip(), []))
            continue
        if groups and _is_table_row(line) and not _is_table_sep(line):
            cells = _split_row(line)
            if len(cells) >= 6 and cells[0].strip() not in ("P", "优先级"):
                groups[-1][1].append(cells)

    groups = [(spec, rows) for spec, rows in groups if rows]
    if not groups:
        return md_to_html(body_md), 0, set()

    used: set[int] = set()

    def find_shot(case_id: str) -> int | None:
        cid = case_id.strip().strip("`").lower()
        if not cid or not re.search(r"\d", cid):
            return None
        for pool in (set(range(len(shots_data))) - used, range(len(shots_data))):
            for i in pool:
                if cid in shots_data[i][0].lower():
                    return i
        if len(shots_data) == 1 and not used:
            return 0
        return None

    chip_cls = {"P0": "", "P1": " p1", "P2": " p2"}
    total = sum(len(rows) for _, rows in groups)
    out: list[str] = []

    # 条数对账：失败详情必须逐条覆盖本轮全部端到端失败
    if expected_count is not None and total != expected_count:
        out.append(
            '<div class="alert-box orange"><div class="alert-icon">⚠️</div><div>'
            '<div class="alert-title">条数对账不一致</div>'
            f'<div class="alert-body">本轮端到端页面测试共 <b>{expected_count}</b> 条失败，'
            f'下表仅列出 <b>{total}</b> 条——还差 <b>{expected_count - total}</b> 条未逐条说明。'
            '回查 result.md 的 <code>## 失败详情</code> 小节补齐缺行后重新生成本报告。</div></div></div>'
        )

    # 怎么看截图 info box
    out.append(
        '<div class="alert-box red"><div class="alert-icon">🖼</div><div>'
        '<div class="alert-title">怎么看截图</div>'
        '<div class="alert-body">每行右侧缩略图 = 端到端页面测试（Playwright）'
        '<code>screenshot: \'only-on-failure\'</code> 在断言失败时刻自动抓的浏览器画面。'
        '<br><b>点击缩略图放大查看</b>（Esc 关闭）；'
        '截图已内嵌本 HTML，单文件即可分享，无需附带目录。</div></div></div>'
    )

    for spec, rows in groups:
        pcount = {"P0": 0, "P1": 0, "P2": 0}
        for r in rows:
            p = r[0].strip().upper()
            if p in pcount:
                pcount[p] += 1
        out.append(
            '<div class="fd-spec">📁 '
            f"<code>{html.escape(spec)}</code>"
            f'<span class="fd-spec-meta">({len(rows)} fail · '
            f'P0={pcount["P0"]} P1={pcount["P1"]} P2={pcount["P2"]})</span></div>'
        )
        trs = []
        for r in rows:
            p, cid, module, title_c, expect, fileline = (c.strip() for c in r[:6])
            p_up = p.upper()
            if p_up in chip_cls:
                p_html = f'<span class="prio-chip{chip_cls[p_up]}">{html.escape(p_up)}</span>'
            else:
                p_html = '<span class="fd-nocid">—</span>'
            cid_html = (_inline(f"`{cid.strip('`')}`") if re.search(r"\d", cid)
                        else '<span class="fd-nocid">no-cid</span>')
            si = find_shot(cid)
            if si is not None:
                used.add(si)
                label, uri = shots_data[si]
                shot_html = (f'<div class="fd-shot"><img src="{uri}" '
                             f'onclick="openLightbox(this.src)" loading="lazy" '
                             f'title="{html.escape(label, quote=True)}" /></div>')
            else:
                shot_html = '<div class="fd-noshot">无截图</div>'
            trs.append(
                "<tr>"
                f"<td>{p_html}</td>"
                f"<td>{cid_html}</td>"
                f"<td>{_inline(module)}</td>"
                f"<td>{_inline(title_c)}</td>"
                f'<td><div class="fd-expect">{_inline(expect)}</div></td>'
                f"<td>{shot_html}</td>"
                f"<td>{_inline(f'`{fileline.strip(chr(96))}`')}</td>"
                "</tr>"
            )
        out.append(
            '<table class="action-table"><thead><tr>'
            "<th>P</th><th>Case ID</th><th>模块</th><th>用例标题</th>"
            "<th>不通过的预期</th><th>失败截图</th><th>文件:行</th>"
            f'</tr></thead><tbody>{"".join(trs)}</tbody></table>'
        )
    return "".join(out), total, used


# --------------------------------------------------------------------------
# 接口自动化响应耗时 -> 超阈接口清单表
# --------------------------------------------------------------------------

RT_SECTION_PAT = re.compile(r"HTTPRunner Response Time|Response Time", re.IGNORECASE)


def render_rt(body_md: str) -> tuple[str, int]:
    """Render the HTTPRunner response-time section.

    Expects a table of threshold-exceeding APIs:
      | 接口 | 说明 | YAML step | 实测 | 阈值 |
    实测/阈值 cells contain ms numbers; 超出 column is computed. Bullets and
    other prose render above the table. Falls back to plain markdown when no
    such table exists (e.g. 本轮无 rt 超阈).
    """
    lines = body_md.split("\n")
    rows: list[list[str]] = []
    rest: list[str] = []
    in_rt_sub = False  # 只有 '### rt 超阈接口清单' 子节内的表才进超阈清单；
    i = 0              # 其他表（如 Top N 最慢 step）原样渲染，不混入
    while i < len(lines):
        m = re.match(r"^###\s+(.*)$", lines[i].strip())
        if m:
            in_rt_sub = "rt 超阈" in m.group(1)
            if not in_rt_sub:
                rest.append(lines[i])  # 其他子节标题保留，模块只吞超阈清单标题
            i += 1
            continue
        if in_rt_sub and _is_table_row(lines[i]) and i + 1 < len(lines) and _is_table_sep(lines[i + 1]):
            i += 2
            while i < len(lines) and _is_table_row(lines[i]):
                cells = _split_row(lines[i])
                if len(cells) >= 5:
                    rows.append(cells)
                i += 1
            continue
        rest.append(lines[i])
        i += 1

    out: list[str] = []
    rest_html = md_to_html("\n".join(rest)).strip()
    if rest_html:
        out.append(rest_html)

    if not rows:
        return ("".join(out) if out else md_to_html(body_md)), 0

    def ms(cell: str) -> int | None:
        m = re.search(r"(\d+)", cell)
        return int(m.group(1)) if m else None

    trs = []
    for r in rows:
        api, desc, step, actual_c, thresh_c = (c.strip() for c in r[:5])
        actual, thresh = ms(actual_c), ms(thresh_c)
        over_html = "—"
        if actual is not None and thresh is not None:
            over_html = f'<span class="rt-over">+{actual - thresh}ms</span>'
        trs.append(
            "<tr>"
            f"<td>{_inline(api)}</td>"
            f"<td>{_inline(desc)}</td>"
            f"<td>{_inline(step)}</td>"
            f'<td style="white-space:nowrap"><span class="lh-val bad">{html.escape(actual_c)}</span></td>'
            f'<td style="white-space:nowrap">{html.escape(thresh_c)}</td>'
            f"<td>{over_html}</td>"
            "</tr>"
        )
    out.append(f"<h3>响应耗时超阈接口清单（{len(rows)} 个）</h3>")
    out.append(
        '<table class="action-table"><thead><tr>'
        "<th>接口</th><th>说明</th><th>YAML step</th>"
        "<th>实测</th><th>阈值</th><th>超出</th>"
        f'</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    )
    return "".join(out), len(rows)


# --------------------------------------------------------------------------
# 接口自动化失败详情 -> 按类别分组的 HR 失败清单
# --------------------------------------------------------------------------

HR_FAIL_SECTION_PAT = re.compile(r"接口自动化失败详情|HTTPRunner 失败详情")


def render_hr_fail_details(body_md: str) -> tuple[str, int]:
    """Render HTTPRunner failure details: category-grouped tables.

    Expects `### <类别>` subsections each holding a table:
      | 接口 | YAML step | 失败断言 | 期望 vs 实际 | 判断 |
    Returns (html, row_count). 耗时超阈条目不在此表（由"接口自动化响应耗时"
    模块单独展示）；条数对账在 build_html 做（明细行数 = HR failed − rt 超阈数）。
    """
    groups: list[tuple[str, list[list[str]]]] = []
    for line in body_md.split("\n"):
        m = re.match(r"^###\s+(.+)$", line.strip())
        if m:
            groups.append((m.group(1).strip(), []))
            continue
        if groups and _is_table_row(line) and not _is_table_sep(line):
            cells = _split_row(line)
            if len(cells) >= 5 and cells[0].strip() not in ("接口", "类别"):
                groups[-1][1].append(cells)

    groups = [(t, rows) for t, rows in groups if rows]
    if not groups:
        return md_to_html(body_md), 0

    total = sum(len(rows) for _, rows in groups)
    out: list[str] = []

    for cat, rows in groups:
        out.append(
            '<div class="fd-spec">🧪 '
            f"<b>{_inline(cat)}</b>"
            f'<span class="fd-spec-meta">({len(rows)} 条)</span></div>'
        )
        trs = []
        for r in rows:
            api, step, assertion, diff, verdict = (c.strip() for c in r[:5])
            trs.append(
                "<tr>"
                f"<td>{_inline(api)}</td>"
                f"<td>{_inline(step)}</td>"
                f"<td>{_inline(assertion)}</td>"
                f'<td><div class="fd-expect">{_inline(diff)}</div></td>'
                f"<td>{_inline(verdict)}</td>"
                "</tr>"
            )
        out.append(
            '<table class="action-table"><thead><tr>'
            "<th>接口</th><th>YAML step</th><th>失败断言</th>"
            "<th>期望 vs 实际</th><th>判断（端到端说明）</th>"
            f'</tr></thead><tbody>{"".join(trs)}</tbody></table>'
        )
    return "".join(out), total


# --------------------------------------------------------------------------
# Skip 详情 -> 按功能模块分组的跳过清单
# --------------------------------------------------------------------------

SKIPDETAIL_SECTION_PAT = re.compile(r"Skip 详情|跳过详情", re.IGNORECASE)


def render_skip_details(body_md: str, expected_count: int | None = None) -> str:
    """Render the skip-details module: per-module skip counts with e2e descriptions.

    Expects a table `| 功能模块 | Skip 数 | 端到端说明 |`. The 合计 row is
    recomputed; when expected_count (KPI skipped) is given and the sum
    mismatches, an orange reconciliation warning renders on top.
    """
    rows = []
    rest: list[str] = []
    for line in body_md.split("\n"):
        if _is_table_row(line):
            if _is_table_sep(line):
                continue
            cells = _split_row(line)
            if len(cells) >= 3 and cells[0].strip() not in ("功能模块", "模块") \
                    and "合计" not in cells[0]:
                rows.append(cells)
            continue
        rest.append(line)

    out: list[str] = []
    if not rows:
        return md_to_html(body_md)

    def cnt(cell: str) -> int:
        m = re.search(r"(\d+)", cell)
        return int(m.group(1)) if m else 0

    total = sum(cnt(r[1]) for r in rows)
    if expected_count is not None and total != expected_count:
        out.append(
            '<div class="alert-box orange"><div class="alert-icon">⚠️</div><div>'
            '<div class="alert-title">条数对账不一致</div>'
            f'<div class="alert-body">本轮端到端页面测试共 <b>{expected_count}</b> 条跳过，'
            f'下表各模块合计 <b>{total}</b> 条——回查 result.md 的 '
            '<code>## Skip 详情</code> 小节补齐缺口后重新生成本报告。</div></div></div>'
        )

    trs = []
    for r in rows:
        module, n, desc = r[0].strip(), cnt(r[1]), r[2].strip()
        trs.append(
            "<tr>"
            f"<td><b>{_inline(module)}</b></td>"
            f'<td style="white-space:nowrap"><span class="tag skip">⏭ {n} 条</span></td>'
            f"<td>{_inline(desc)}</td>"
            "</tr>"
        )
    trs.append(
        f'<tr style="background:#f8f9fa"><td><b>合计</b></td>'
        f'<td style="white-space:nowrap"><span class="tag skip">⏭ {total} 条</span></td>'
        "<td></td></tr>"
    )
    out.append(
        '<table class="action-table"><thead><tr>'
        "<th>功能模块</th><th>Skip 数</th><th>跳过了什么 · 为什么没跑（端到端说明）</th>"
        f'</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    )
    rest_html = md_to_html("\n".join(rest)).strip()
    if rest_html:
        out.append(rest_html)
    return "".join(out)


# --------------------------------------------------------------------------
# 执行概览 -> info grid (执行时间/分支/结论 + 前端/后端/订单数据)
# --------------------------------------------------------------------------

ENV_SECTION_PAT = re.compile(r"执行环境")


def render_overview(preamble_md: str, env_md: str) -> str:
    """Build the 执行概览 grid from preamble meta bullets + 执行环境 bullets."""
    meta = {}
    for line in preamble_md.split("\n"):
        m = re.match(r"^\s*-\s*\*\*([^*]+)\*\*[:：]\s*(.*)$", line)
        if m:
            meta[m.group(1).strip()] = m.group(2).strip()
    env = {}
    for line in env_md.split("\n"):
        m = re.match(r"^\s*-\s*(前端|后端|订单数据)[：:\s]\s*(.*)$", line)
        if m:
            env[m.group(1)] = m.group(2).strip()

    def item(label, value, wide=False, raw_html=None):
        cls = "ov-item wide" if wide else "ov-item"
        v = raw_html if raw_html is not None else _inline(value)
        return (f'<div class="{cls}"><div class="ov-k">{html.escape(label)}</div>'
                f'<div class="ov-v">{v}</div></div>')

    items: list[str] = []
    if meta.get("执行时间"):
        items.append(item("执行时间", meta["执行时间"]))
    if meta.get("分支"):
        items.append(item("分支", meta["分支"]))
    if env.get("前端"):
        items.append(item("前端", env["前端"]))
    if env.get("后端"):
        items.append(item("后端", env["后端"]))
    if env.get("订单数据"):
        items.append(item("订单数据", env["订单数据"], wide=True))
    if meta.get("结论"):
        verdict = meta["结论"]
        is_pass = bool(re.match(r"^\s*\*{0,2}(通过|Pass)", verdict))
        badge_cls = "pass" if is_pass else "fail"
        badge_txt = "通过" if is_pass else "未通过"
        # strip the leading 通过/未通过 word from the body text
        body = re.sub(r"^\s*\*{0,2}(未通过|通过|Pass|Fail)\*{0,2}\s*[—\-–:：]?\s*", "", verdict)
        items.append(item("结论", "", wide=True,
                          raw_html=f'<span class="verdict-badge {badge_cls}">{badge_txt}</span>{_inline(body)}'))
    if not items:
        return ""
    return f'<div class="ov-grid">{"".join(items)}</div>'


# --------------------------------------------------------------------------
# HTML assembly
# --------------------------------------------------------------------------

def build_html(feature: str, date: str, result_md: str,
               shots: list[tuple[str, Path]]) -> str:
    # Fingerprint the text exactly as it sits on disk: normalization below rewrites headings,
    # and hashing the rewritten text makes the hash disagree with the close gate's recomputation
    # over the raw file (which is the contract).
    raw_md = result_md
    result_md = normalize_headings(result_md)
    preamble, sections = parse_sections(result_md)
    title = f"{feature} — {date} 测试报告"
    kpis = extract_kpis(result_md)

    # pull 关键发现 / 执行环境 / 优先级聚合 out of the normal flow:
    # 关键发现 -> alert boxes after KPI; 执行环境 -> merged into 执行概览;
    # 优先级聚合 -> bars+table after 执行概览.
    # 本轮变更 / 测试执行结果 不进 HTML（测试执行结果 已被 KPI 卡片消化）。
    skip_pat = re.compile(r"本轮变更|测试执行结果|失败摘要|未执行说明")

    # KPI 卡的本轮执行条数口径，供优先级模块的数据口径框做交叉说明
    exec_total = None
    exec_detail = ""
    for k in kpis:
        if k["label"] in {"执行用例总数", "本轮实际执行数"}:
            try:
                exec_total = int(k["value"])
            except ValueError:
                break
            bits = []
            for rk, rv in k.get("rows", []):
                m = re.match(r"(\d+)", rv)
                if m:
                    bits.append(f"{rk.split('（')[0]} {m.group(1)}")
            exec_detail = " + ".join(bits)
            break

    shots_data = [(cap, embed_png(p)) for cap, p in shots]

    # PW / HR failed、skipped 数（来自测试执行结果表），用于各失败/Skip 详情条数对账
    pw_failed = pw_skipped = hr_failed = None
    for line in result_md.split("\n"):
        if not _is_table_row(line):
            continue
        low = line.lower()
        if "playwright" in low and pw_failed is None:
            v = _nums(r"(\d+)\s*failed", line)
            if v is not None:
                pw_failed = int(v)
            v = _nums(r"(\d+)\s*skipped", line)
            if v is not None:
                pw_skipped = int(v)
        elif "httprunner" in low and hr_failed is None:
            v = _nums(r"(\d+)\s*failed", line)
            if v is not None:
                hr_failed = int(v)

    highlights_html = None
    priority_html = None
    lighthouse_html = None
    rt_html = None
    rt_count = 0
    rt_body = ""
    fail_details_html = None
    hr_fail_html = None
    hr_fail_count = 0
    skip_details_html = None
    fail_count = 0
    used_shots: set[int] = set()
    env_body = ""
    remaining_sections = []
    for stitle, body in sections:
        if highlights_html is None and HIGHLIGHT_SECTION_PAT.search(stitle):
            highlights_html = render_highlights(body)
        elif not env_body and ENV_SECTION_PAT.search(stitle):
            env_body = body
        elif priority_html is None and PRIORITY_SECTION_PAT.search(stitle):
            priority_html = render_priority(body, exec_total, exec_detail)
        elif rt_html is None and RT_SECTION_PAT.search(stitle):
            rt_html, rt_count = render_rt(body)
            rt_body = body
        elif lighthouse_html is None and LH_SECTION_PAT.search(stitle):
            lighthouse_html = render_lighthouse(body)
        elif skip_details_html is None and SKIPDETAIL_SECTION_PAT.search(stitle):
            skip_details_html = render_skip_details(body, pw_skipped)
        elif hr_fail_html is None and HR_FAIL_SECTION_PAT.search(stitle):
            hr_fail_html, hr_fail_count = render_hr_fail_details(body)
        elif fail_details_html is None and FAILDETAIL_SECTION_PAT.search(stitle):
            fail_details_html, fail_count, used_shots = render_fail_details(
                body, shots_data, pw_failed)
        elif skip_pat.search(stitle):
            continue
        else:
            remaining_sections.append((stitle, body))
    sections = remaining_sections

    # 整节缺失防呆：有失败/跳过却没写对应明细小节时，必须渲染"条数对账不一致"
    # 警告（CLOSE-GATE-12 的拦截信号），否则缺整节反而比缺行更容易溜过门禁。
    def _missing_section_warning(layer: str, expected: int, section: str) -> str:
        return (
            '<div class="alert-box orange"><div class="alert-icon">⚠️</div><div>'
            '<div class="alert-title">条数对账不一致</div>'
            f'<div class="alert-body">本轮{layer}共 <b>{expected}</b> 条，'
            f'但 result.md 缺 <code>## {section}</code> 小节——逐条明细未提供。'
            '按契约补齐该小节后重新生成本报告。</div></div></div>'
        )

    if fail_details_html is None and (pw_failed or 0) > 0:
        fail_details_html = _missing_section_warning("端到端页面测试失败", pw_failed, "失败详情")
    if hr_fail_html is None and hr_failed is not None and hr_failed - rt_count > 0:
        hr_fail_html = _missing_section_warning(
            "接口自动化测试失败（不含耗时超阈）", hr_failed - rt_count, "接口自动化失败详情")
    if skip_details_html is None and (pw_skipped or 0) > 0:
        skip_details_html = _missing_section_warning("端到端页面测试跳过", pw_skipped, "Skip 详情")

    # rt 超阈清单独立对账：清单行数 ↔ 声明的 rt 断言 fail 数 ↔ HR failed 总数。
    # 没有这道检查，"HR 0 failed 但 rt 表 1 行"这类内部矛盾报告会静默通过。
    rt_warns: list[str] = []
    m = re.search(r"rt 断言[^\n]*?pass\s*(\d+)\s*/\s*fail\s*(\d+)", rt_body)
    declared_rt_fail = int(m.group(2)) if m else None
    if declared_rt_fail is not None and rt_count != declared_rt_fail:
        rt_warns.append(f"rt 超阈清单 {rt_count} 条 ≠ 声明的 rt 断言 fail {declared_rt_fail} 条")
    if hr_failed is not None and rt_count > hr_failed:
        rt_warns.append(f"rt 超阈清单 {rt_count} 条 &gt; 本轮接口自动化 failed 总数 {hr_failed} 条——内部矛盾")
    if rt_warns and rt_html is not None:
        rt_html = (
            '<div class="alert-box orange"><div class="alert-icon">⚠️</div><div>'
            '<div class="alert-title">条数对账不一致</div>'
            f'<div class="alert-body">{"；".join(rt_warns)}。'
            '回查 result.md 的 §HTTPRunner Response Time 小节后重新生成本报告。</div></div></div>'
        ) + rt_html

    overview_html = render_overview(preamble, env_body)

    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="zh-CN"><head><meta charset="UTF-8">')
    parts.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    parts.append(f'<meta name="qa-source-sha256" content="{source_fingerprint(raw_md)}">')
    parts.append(f"<title>{html.escape(title)}</title>")
    parts.append(f"<style>{CSS}</style></head><body>")

    # header
    parts.append('<div class="header">')
    parts.append(f"  <h1>{html.escape(title)}</h1>")
    parts.append("</div>")

    parts.append('<div class="container">')

    # KPI grid
    if kpis:
        parts.append('<div class="kpi-grid">')
        for k in kpis:
            parts.append(f'<div class="kpi-card {k["cls"]}">')
            parts.append(f'  <div class="kpi-label">{html.escape(k["label"])}</div>')
            parts.append(f'  <div class="kpi-value">{html.escape(str(k["value"]))}</div>')
            if k.get("change"):
                parts.append(f'  <div class="kpi-change" style="color:#555">{html.escape(k["change"])}</div>')
            if k.get("tags"):
                tag_html = "".join(f'<span class="tag {c}">{html.escape(t)}</span>'
                                   for c, t in k["tags"])
                parts.append(f'  <div class="kpi-tags">{tag_html}</div>')
            if k.get("rows"):
                row_html = "".join(
                    f'<div class="kpi-row"><span class="k">{html.escape(rk)}</span>'
                    f'<span class="v">{html.escape(rv)}</span></div>'
                    for rk, rv in k["rows"])
                parts.append(f'  <div class="kpi-rows">{row_html}</div>')
            if k.get("sub"):
                parts.append(f'  <div class="kpi-compare" style="margin-top:8px">{html.escape(k["sub"])}</div>')
            parts.append("</div>")
        parts.append("</div>")

    # 本轮关键发现 — alert boxes right under the KPI cards
    if highlights_html:
        parts.append('<div class="section">')
        parts.append('<div class="section-title">🔍 本轮关键发现</div>')
        parts.append(highlights_html)
        parts.append("</div>")

    # 执行概览 — 执行时间/分支 + 前端/后端/订单数据 + 结论（带状态徽章）
    if overview_html:
        parts.append('<div class="section">')
        parts.append('<div class="section-title">📋 执行概览</div>')
        parts.append(overview_html)
        parts.append("</div>")

    # 通过率按优先级聚合 — 数据口径 + P0/P1/P2 堆叠条 + 汇总表
    if priority_html:
        parts.append('<div class="section">')
        parts.append('<div class="section-title">🎯 通过率按优先级聚合</div>')
        parts.append(priority_html)
        parts.append("</div>")

    # Lighthouse Web Vitals — 紧凑表格：页面 / 指标色丸 + 阈值 / 总结果
    if lighthouse_html:
        parts.append('<div class="section">')
        parts.append('<div class="section-title">💡 Lighthouse Web Vitals 详情</div>')
        parts.append(lighthouse_html)
        parts.append("</div>")

    # 接口自动化响应耗时 — rt 超阈接口清单
    if rt_html:
        parts.append('<div class="section">')
        parts.append('<div class="section-title">⏱ 接口自动化响应耗时（HTTPRunner）</div>')
        parts.append(rt_html)
        parts.append("</div>")

    # 失败详情 — 按 spec 分组，每行内嵌失败截图（点击放大）
    if fail_details_html:
        parts.append('<div class="section">')
        parts.append(f'<div class="section-title">❌ 失败详情（{fail_count} 个端到端页面测试（Playwright）失败 · 含截图）</div>')
        parts.append(fail_details_html)
        parts.append("</div>")

    # 接口自动化失败详情 — 按类别分组的 HR 失败清单（耗时超阈条目在上方 rt 模块，不重复列）
    if hr_fail_html:
        if hr_failed is not None:
            expected_rest = hr_failed - rt_count
            if hr_fail_count != expected_rest:
                hr_fail_html = (
                    '<div class="alert-box orange"><div class="alert-icon">⚠️</div><div>'
                    '<div class="alert-title">条数对账不一致</div>'
                    f'<div class="alert-body">本轮接口自动化测试共 <b>{hr_failed}</b> 条失败，'
                    f'其中 <b>{rt_count}</b> 条响应耗时超阈已在"接口自动化响应耗时"模块列出，'
                    f'本表应列出其余 <b>{expected_rest}</b> 条，当前仅 <b>{hr_fail_count}</b> 条。'
                    '回查 result.md 的 <code>## 接口自动化失败详情</code> 小节补齐缺行后重新生成本报告。'
                    '</div></div></div>'
                ) + hr_fail_html
        sub = f'，另有耗时超阈 {rt_count} 条见上方' if rt_count else ''
        parts.append('<div class="section">')
        parts.append(f'<div class="section-title">❌ 接口自动化失败详情（{hr_fail_count} 条 · HTTPRunner{sub}）</div>')
        parts.append(hr_fail_html)
        parts.append("</div>")

    # Skip 详情 — 按功能模块分组的跳过清单（端到端说明）
    if skip_details_html:
        skip_n = f"（{pw_skipped} 条未执行 / 条件跳过）" if pw_skipped is not None else ""
        parts.append('<div class="section">')
        parts.append(f'<div class="section-title">⏭ Skip 详情{skip_n}</div>')
        parts.append(skip_details_html)
        parts.append("</div>")

    # each '## ' section as a card
    for stitle, body in sections:
        parts.append('<div class="section">')
        parts.append(f'<div class="section-title">{_inline(stitle)}</div>')
        parts.append(md_to_html(body))
        parts.append("</div>")

    # screenshot gallery:
    # - 有 失败详情 模块时，截图已逐行内嵌，这里只兜底展示未匹配到用例的截图
    # - 无 失败详情 模块（旧格式 result.md）时，保持完整截图墙
    leftover = [shots_data[i] for i in range(len(shots_data)) if i not in used_shots]
    if fail_details_html is None or leftover:
        gallery = leftover if fail_details_html is not None else shots_data
        gtitle = ("📸 其他失败截图（未匹配到用例行，共 {} 张）" if fail_details_html is not None
                  else "📸 失败截图（{} 张）").format(len(gallery))
        parts.append('<div class="section">')
        parts.append(f'<div class="section-title">{gtitle}</div>')
        if gallery:
            parts.append('<p>点击任意截图放大；按 Esc 关闭。截图取自 Playwright <code>only-on-failure</code> 输出。</p>')
            parts.append('<div class="shot-grid">')
            for cap, src in gallery:
                parts.append('<div class="shot-card">')
                parts.append(f'<img src="{src}" onclick="openLightbox(this.src)" loading="lazy" title="点击放大" />')
                parts.append(f'<div class="shot-cap">{html.escape(cap)}</div>')
                parts.append("</div>")
            parts.append("</div>")
        else:
            parts.append('<div class="alert-box blue"><div class="alert-icon">ℹ️</div><div>'
                         '<div class="alert-title">本轮无失败截图</div>'
                         '<div class="alert-body">test-results 目录为空或本轮全部通过 / 失败未触发截图。'
                         '若预期应有截图，确认 Playwright 已用 <code>screenshot: only-on-failure</code> 跑过本轮，'
                         '且 Lighthouse 阶段未清空 <code>test-results/</code>。</div></div></div>')
        parts.append("</div>")

    parts.append("</div>")  # container

    # lightbox
    parts.append('<div id="lightbox" class="lightbox" onclick="closeLightbox(event)">')
    parts.append('<img id="lightbox-img" src="" onclick="event.stopPropagation()" /></div>')
    parts.append(f"<script>{LIGHTBOX_JS}</script>")
    parts.append("</body></html>")
    return "\n".join(parts)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate Step 04 QA HTML report from result.md")
    ap.add_argument("feature", help="feature slug, e.g. my-feature")
    ap.add_argument("--date", default=_dt.date.today().isoformat(),
                    help="qa-run date (YYYY-MM-DD), default today")
    ap.add_argument("--result", help="path to result.md (overrides default location)")
    ap.add_argument("--results-dir", help="Playwright output dir for screenshots "
                    "(default tests/e2e/test-results)")
    ap.add_argument("--out", help="output html path (default beside result.md)")
    ap.add_argument("--no-screenshots", action="store_true",
                    help="skip screenshot embedding")
    args = ap.parse_args(argv)

    if args.result:
        result_path = Path(args.result)
    else:
        # 默认落点与 tests/qa/reports/ 约定一致：reports/<feature>/<date>/result.md
        result_path = (ROOT / "tests" / "qa" / "reports" / args.feature /
                       args.date / "result.md")
    if not result_path.exists():
        sys.exit(f"[qa-html-report] result.md not found: {result_path}")

    result_md = result_path.read_text(encoding="utf-8")

    if args.no_screenshots:
        shots = []
    else:
        results_dir = Path(args.results_dir) if args.results_dir else (ROOT / "tests" / "e2e" / "test-results")
        shots = discover_screenshots(results_dir)

    out_path = Path(args.out) if args.out else (
        result_path.parent / f"{args.feature}-full-qa-report-{args.date}.html")

    html_out = build_html(args.feature, args.date, result_md, shots)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")

    size_kb = len(html_out.encode("utf-8")) / 1024
    print(f"[qa-html-report] wrote {out_path} ({size_kb:.0f} KB, {len(shots)} screenshots)")


if __name__ == "__main__":
    main()
