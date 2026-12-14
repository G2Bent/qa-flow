#!/usr/bin/env python3
"""
gen-cases-report.py — 功能用例合并 review 视图生成器（生成产物助手，非引擎）

从 tests/qa/functional/<domain>/ 下的分模块用例文件（10 列标准表格）
自动合并生成：
  - tests/qa/reports/<domain>/ALL-CASES.md               （合并 Markdown）
  - tests/qa/reports/<domain>/<domain>-cases-review.html  （自包含可筛选 HTML）

分模块文件是 source of truth；本脚本只读不改它们，产物仅供 review / 分享。
跳过 00-* 元文档（main-flows / prd-coverage / scope 等）。

用法：
  python3 scripts/gen-cases-report.py <feature>
  python3 scripts/gen-cases-report.py --check <feature>   # 只校验计数是否一致
"""
import re, os, sys, html, json, glob
from collections import Counter

COLS = ["用例ID", "对应用户故事", "场景类型", "模块", "标题",
        "优先级", "前置条件", "步骤", "预期结果", "建议执行归属"]
# 部分 domain（如 demo-a）在 建议执行归属 前多一列 org 形态
COLS_ORG = COLS[:-1] + ["org 形态", "建议执行归属"]

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 用例小节中英文都认：英文是新产物的默认，中文留给存量产物。
CASE_SECTION = re.compile(r"## (?:功能测试用例|Functional test cases)")


def discover(domain):
    base = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    if not os.path.isdir(base):
        sys.exit(f"[ERR] 找不到 domain 目录: {base}")
    files = []
    for p in sorted(glob.glob(os.path.join(base, "**", "*.md"), recursive=True)):
        if os.path.basename(p).startswith("00-"):
            continue
        txt = open(p).read()
        if not CASE_SECTION.search(txt):
            continue
        files.append(p)
    return base, files


def parse(base, files):
    rows = []
    for path in files:
        txt = open(path).read()
        m = re.search(r"^# (.+)$", txt, re.M)
        doc_title = m.group(1).strip() if m else os.path.basename(path)
        rel = os.path.relpath(path, base)
        group = rel.split(os.sep)[0] if os.sep in rel else "(root)"
        section = ""
        in_cases = False
        for line in txt.splitlines():
            if line.startswith("## "):
                in_cases = bool(CASE_SECTION.fullmatch(line.strip()))
                continue
            if not in_cases:
                continue
            hs = re.match(r"^### \d+\.\s*(.+)$", line)
            if hs:
                section = hs.group(1).strip()
                continue
            if line.strip().startswith("| TC-"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) == 10:
                    d = dict(zip(COLS, cells))
                    d["org 形态"] = ""
                elif len(cells) == 11:
                    d = dict(zip(COLS_ORG, cells))
                else:
                    print(f"[WARN] 跳过非 10/11 列行 ({os.path.basename(path)}): {cells[0] if cells else '?'}")
                    continue
                d["_group"] = group
                d["_doc"] = doc_title
                d["_section"] = section
                rows.append(d)
    return rows


def cols_for(rows):
    """有任一行带 org 形态 → 用 11 列表头，否则保持原 10 列。"""
    return COLS_ORG if any(r.get("org 形态") for r in rows) else COLS


def write_md(domain, rows, out_dir):
    cols = cols_for(rows)
    md = [f"# {domain} 全量功能用例（合并视图 · 生成产物）", "",
          "> 由分模块 SoT 文件自动合并生成（`scripts/gen-cases-report.py`），仅供 review。",
          "> source of truth 仍是 `tests/qa/functional/{}/` 下分模块文件，勿在本文件直接改。".format(domain),
          f"> 用例总数：{len(rows)}", ""]
    cur = None
    for r in rows:
        key = (r["_group"], r["_doc"])
        if key != cur:
            cur = key
            md.append(f"\n## {r['_group']} — {r['_doc']}\n")
            md.append("| " + " | ".join(cols) + " |")
            md.append("|" + "---|" * len(cols))
        md.append("| " + " | ".join(r.get(c, "") for c in cols) + " |")
    path = os.path.join(out_dir, "ALL-CASES.md")
    open(path, "w").write("\n".join(md))
    return path


def write_html(domain, rows, out_dir):
    pri = Counter(r["优先级"] for r in rows)
    scene = Counter(r["场景类型"] for r in rows)
    own = Counter(r["建议执行归属"] for r in rows)
    grp = Counter(r["_group"] for r in rows)

    def chips(c):
        return " ".join(f'<span class="chip">{html.escape(k)}: {v}</span>' for k, v in c.items())

    data_json = json.dumps(rows, ensure_ascii=False)
    doc = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__DOMAIN__ 功能用例 review</title>
<style>
 :root{--bd:#e1e3e5;--mut:#6d7175;--p0:#d72c0d;--p1:#b98900;--p2:#2c6ecb;}
 *{box-sizing:border-box}
 body{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;margin:0;color:#202223;background:#f6f6f7}
 header{background:#1a1a1a;color:#fff;padding:16px 24px}
 header h1{margin:0;font-size:18px}
 header .sub{color:#b5b5b5;font-size:13px;margin-top:4px}
 header .stats{margin-top:10px;display:flex;flex-wrap:wrap;gap:6px}
 .chip{display:inline-block;background:#2b2b2b;border:1px solid #3a3a3a;border-radius:999px;padding:2px 10px;font-size:12px;color:#d5d5d5}
 .controls{position:sticky;top:0;z-index:20;background:#fff;border-bottom:1px solid var(--bd);
   padding:10px 24px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;box-shadow:0 1px 4px rgba(0,0,0,.06)}
 select,input{padding:7px 10px;border:1px solid var(--bd);border-radius:6px;font-size:13px;background:#fff}
 input#q{flex:1;min-width:200px}
 .count{color:var(--mut);font-size:12px;margin-left:auto}
 .wrap{padding:16px 24px 60px}
 table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--bd);border-radius:8px;overflow:hidden}
 th,td{border-bottom:1px solid var(--bd);padding:9px 10px;text-align:left;vertical-align:top;font-size:12.5px}
 th{background:#fafbfb;white-space:nowrap;font-weight:600}
 td.exp{white-space:pre-wrap;min-width:360px;max-width:560px;color:#2b2f33}
 td.pre{white-space:pre-wrap;min-width:150px;max-width:240px;color:#5c6266}
 td.title{min-width:180px;max-width:280px;font-weight:500}
 tr:hover td{background:#fbfcfd}
 .id{font-family:ui-monospace,Menlo,monospace;font-weight:600;white-space:nowrap}
 .badge{display:inline-block;border-radius:4px;padding:1px 7px;font-size:11px;font-weight:700;color:#fff}
 .P0{background:var(--p0)}.P1{background:var(--p1)}.P2{background:var(--p2)}.P3{background:#6d7175}
 .sc{font-size:11px;padding:1px 6px;border-radius:4px;background:#f1f1f1;color:#42474c;white-space:nowrap}
 .own{font-size:11px;color:var(--mut);white-space:nowrap}
 tr.grphdr td{background:#eef1f4;font-weight:700;color:#1a1a1a;font-size:13px;padding:10px}
</style></head><body>
<header>
 <h1>__DOMAIN__ 功能用例 · Review 视图</h1>
 <div class="sub">开发前功能设计合并视图 · 生成产物（scripts/gen-cases-report.py），SoT 为分模块 md</div>
 <div class="stats">__STATS__</div>
</header>
<div class="controls">
 <input id="q" placeholder="搜索：ID / 标题 / 步骤 / 预期结果…">
 <select id="gfilter"><option value="">全部分组</option></select>
 <select id="pfilter"><option value="">全部优先级</option><option>P0</option><option>P1</option><option>P2</option><option>P3</option></select>
 <select id="sfilter"><option value="">全部场景</option><option>正向流程</option><option>逆向流程</option><option>边界场景</option><option>业务错误</option></select>
 <span class="count" id="cnt"></span>
</div>
<div class="wrap">
 <table id="tbl"><thead><tr>
  <th>ID</th><th>Section</th><th>模块</th><th>标题</th><th>优先级</th><th>场景</th>
  <th>前置条件</th><th>步骤</th><th>预期结果（4 层 AC + 失败前提）</th>__ORGTH__<th>归属</th>
 </tr></thead><tbody></tbody></table>
</div>
<script>
const DATA = __DATA__;
const gf=document.getElementById('gfilter');
[...new Set(DATA.map(r=>r._group))].forEach(g=>{const o=document.createElement('option');o.value=g;o.textContent=g;gf.appendChild(o);});
const esc=s=>(s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function render(){
 const q=document.getElementById('q').value.toLowerCase();
 const gv=gf.value,pv=document.getElementById('pfilter').value,sv=document.getElementById('sfilter').value;
 const tb=document.querySelector('#tbl tbody');tb.innerHTML='';let n=0,cur=null;
 DATA.forEach(r=>{
  if(gv&&r._group!==gv)return;if(pv&&r['优先级']!==pv)return;if(sv&&r['场景类型']!==sv)return;
  if(q){const b=(r['用例ID']+r['标题']+r['步骤']+r['预期结果']+r['模块']+r['前置条件']).toLowerCase();if(!b.includes(q))return;}
  if(r._group!==cur){cur=r._group;const h=document.createElement('tr');h.className='grphdr';h.innerHTML=`<td colspan="__NCOL__">${esc(r._group)} — ${esc(r._doc)}</td>`;tb.appendChild(h);}
  const tr=document.createElement('tr');
  tr.innerHTML=`<td class="id">${esc(r['用例ID'])}</td><td>${esc(r._section)}</td><td>${esc(r['模块'])}</td>`+
   `<td class="title">${esc(r['标题'])}</td><td><span class="badge ${r['优先级']}">${esc(r['优先级'])}</span></td>`+
   `<td><span class="sc">${esc(r['场景类型'])}</span></td><td class="pre">${esc(r['前置条件'])}</td>`+
   `<td class="pre">${esc(r['步骤'])}</td><td class="exp">${esc(r['预期结果'])}</td>__ORGTD__<td class="own">${esc(r['建议执行归属'])}</td>`;
  tb.appendChild(tr);n++;
 });
 document.getElementById('cnt').textContent=`显示 ${n} / ${DATA.length} 条`;
}
['q','gfilter','pfilter','sfilter'].forEach(id=>document.getElementById(id).addEventListener('input',render));
render();
</script>
</body></html>"""
    stats = chips(grp) + " " + chips(pri) + " " + chips(scene) + " " + chips(own)
    has_org = cols_for(rows) is COLS_ORG
    doc = (doc.replace("__DOMAIN__", html.escape(domain))
              .replace("__STATS__", stats)
              .replace("__ORGTH__", "<th>org 形态</th>" if has_org else "")
              .replace("__ORGTD__", "<td class=\"own\">${esc(r['org 形态'])}</td>" if has_org else "")
              .replace("__NCOL__", "11" if has_org else "10")
              .replace("__DATA__", data_json))
    path = os.path.join(out_dir, f"{domain}-cases-review.html")
    open(path, "w").write(doc)
    return path, pri, scene, own, grp


def check_fresh(domain, base, files, rows, out_dir):
    """--check：只校验不写盘。产物滞后于 SoT 时 exit 1。

    2026-08-13 demo-b 复盘根因：ALL-CASES.md 停在 83 条而 SoT 已有 85 条，
    导致 ① 上传 报告平台 时差点用错总数 ② 从旧产物里读到一条早已修好的"用例矛盾"，
    白报了一个缺陷。产物一致性必须是门禁，不能靠人记得重新生成。
    """
    problems = []
    md_path = os.path.join(out_dir, "ALL-CASES.md")
    if not os.path.exists(md_path):
        problems.append(f"产物不存在：{os.path.relpath(md_path, REPO_ROOT)}（需先生成）")
    else:
        committed = open(md_path, encoding="utf-8").read()
        # 产物里声明的用例总数 vs SoT 实际条数
        m = re.search(r"用例总数：(\d+)", committed)
        if not m:
            problems.append("ALL-CASES.md 未声明「用例总数：N」，无法校验")
        elif int(m.group(1)) != len(rows):
            problems.append(
                f"ALL-CASES.md 声明用例总数 {m.group(1)}，SoT 实际 {len(rows)} 条 —— 产物滞后，请重新生成")
        # 逐条 ID 比对（抓新增/删除/改 ID 但总数恰好没变的情况）
        art_ids = set(re.findall(r"^\|\s*(TC-[A-Z]+(?:-[A-Z]+)*-\d{3}[A-Z]?)\s*\|", committed, re.M))
        sot_ids = {r["用例ID"] for r in rows}
        missing = sorted(sot_ids - art_ids)
        extra = sorted(art_ids - sot_ids)
        if missing:
            problems.append(f"产物缺 SoT 中的 case：{', '.join(missing[:10])}{' …' if len(missing) > 10 else ''}")
        if extra:
            problems.append(f"产物含 SoT 中已不存在的 case：{', '.join(extra[:10])}{' …' if len(extra) > 10 else ''}")

    # scope / traceability 元文档里手写的总数也必须与 SoT 一致
    for meta in sorted(glob.glob(os.path.join(base, "00-*.md"))):
        txt = open(meta, encoding="utf-8").read()
        for m in re.finditer(r"用例总数\s*\*{0,2}\s*(\d+)", txt):
            if int(m.group(1)) != len(rows):
                problems.append(
                    f"{os.path.relpath(meta, REPO_ROOT)} 写着用例总数 {m.group(1)}，SoT 实际 {len(rows)} 条")

    print(f"--- gen-cases-report --check --- domain={domain} SoT={len(rows)} 条")
    if problems:
        for p in problems:
            print(f"  [STALE] {p}")
        sys.exit(1)
    print("  产物与 SoT 一致 ✅")
    return 0


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith("--")]
    check_only = "--check" in sys.argv
    if not argv:
        sys.exit("用法：python3 scripts/gen-cases-report.py [--check] <feature>")
    domain = argv[0]
    base, files = discover(domain)
    if not files:
        sys.exit(f"[ERR] {base} 下未发现含「## 功能测试用例」的模块文件")
    rows = parse(base, files)
    if not rows:
        sys.exit("[ERR] 未解析到任何 10 列用例行")
    out_dir = os.path.join(REPO_ROOT, "tests", "qa", "reports", domain)
    if check_only:
        return check_fresh(domain, base, files, rows, out_dir)
    os.makedirs(out_dir, exist_ok=True)
    md_path = write_md(domain, rows, out_dir)
    html_path, pri, scene, own, grp = write_html(domain, rows, out_dir)
    print(f"domain: {domain}")
    print(f"扫描模块文件: {len(files)} 份")
    print(f"用例总数: {len(rows)}")
    print(f"分组: {dict(grp)}")
    print(f"优先级: {dict(pri)} | 场景: {dict(scene)} | 归属: {dict(own)}")
    print(f"生成: {os.path.relpath(md_path, REPO_ROOT)}")
    print(f"生成: {os.path.relpath(html_path, REPO_ROOT)}")


if __name__ == "__main__":
    main()
