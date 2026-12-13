#!/usr/bin/env python3
"""
negative-control — 第 4 层：断言的「红灯自证」台账与门禁。

由来（2026-08-20）：
  前三层只能证明断言**形式上**指对了地方 ——
    lint-spec-assertions  断言不是恒真/空的
    G5 + fidelity S1      不是批量生产的空心壳
    [F-MATRIX]            断言打在 field_matrix 声明的 field_path 上
  都证明不了它**真的会红**。

  本轮踩到活的一例：TC-D-002 首跑 FAIL，但**失败原因是错的**（异步 异步字段 字段，
  与被测行为无关）。靠读 diff 才发现，不是靠机制。它当时若恰好 PASS，
  这个断言缺陷就带着绿灯上线了。

  唯一的证明是：**让行为坏掉一次，看断言是否变红，并核对红的原因**。

台账格式（每 domain 一份 tests/qa/reports/<domain>/negative-controls.json）：

  {
    "records": [
      {
        "case_id": "TC-D-001",
        "mutation": "move-value-to-wrong-path",      # 机器可读的变异标识
        "mutation_desc": "把 alpha 值从 note.tagCount 挪到 title",
        "went_red": true,                             # 变异后断言是否变红
        "red_reason": "落错字段: 期望在 note.tagCount...",
        "expect_reason_contains": "落错字段",         # 断言红的**原因**必须含它
        "observed_at": "2026-08-20T09:00:00+08:00",
        "produced_by": "runner.py --prove"           # 必须由 runner 产出
      }
    ]
  }

合法记录的硬条件（缺一不算）：
  - went_red == true                    变异后没变红 = 断言没有力量
  - red_reason 非空且包含 expect_reason_contains
                                        红了但原因不对 = 断言指错地方（TC-D-002 的形状）
  - produced_by 非空                    人手填的复选框不算证据

用法：
  python3 scripts/negative-control.py check <domain> [--json]
  python3 scripts/negative-control.py baseline           # 快照存量，只卡新增
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BASELINE = os.path.join(REPO_ROOT, ".agents", "skills", "qa-skill", "references",
                        "core", "negative-control-baseline.json")

NEEDS_AUTOMATION = ("playwright", "httprunner", "pytest")


def ledger_path(domain: str) -> str:
    return os.path.join(REPO_ROOT, "tests", "qa", "reports", domain, "negative-controls.json")


def load_ledger(domain: str) -> dict:
    try:
        with open(ledger_path(domain), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def find_manifest(domain: str) -> str | None:
    """manifest 在 tests/qa/functional/<feature>/ 下；api 子目录只作历史兜底。

    此前这里抄了一份按 tests/qa/api/<domain>/ 找的实现 —— 现行布局里那个目录不存在，
    于是 waive 集合永远为空，负控把「已豁免的用例」也算进「必须自证」。
    """
    for sub in ("functional", "api"):
        root = os.path.join(REPO_ROOT, "tests", "qa", sub, domain)
        if not os.path.isdir(root):
            continue
        cands = sorted(f for f in os.listdir(root) if "manifest" in f and f.endswith(".json"))
        if cands:
            return os.path.join(root, cands[-1])
    return None


def load_baseline() -> dict:
    try:
        with open(BASELINE, encoding="utf-8") as fh:
            return json.load(fh).get("baseline") or {}
    except (OSError, json.JSONDecodeError):
        return {}


def valid_record(r: dict) -> tuple[bool, str]:
    """一条记录是否算有效证据。"""
    if not isinstance(r, dict):
        return False, "不是对象"
    if not r.get("case_id"):
        return False, "缺 case_id"
    if r.get("exempt"):
        # 显式豁免：基线判定是 OBSERVED（期望行为未定义）时，断言本就没声明期望，
        # 负控无从构造。必须带理由 + 由 runner 产出，不能是人手勾的。
        if not str(r.get("exempt_reason") or "").strip():
            return False, "exempt 记录缺 exempt_reason"
        if not str(r.get("produced_by") or "").strip():
            return False, "exempt 记录缺 produced_by —— 豁免也必须由 runner 判定"
        return True, ""
    if not r.get("mutation"):
        return False, "缺 mutation（变异标识）"
    if r.get("went_red") is not True:
        return False, "went_red != true —— 变异后断言没变红，说明它没有力量"
    reason = str(r.get("red_reason") or "")
    if not reason.strip():
        return False, "缺 red_reason —— 红了但没记原因，无法核对是否红对了地方"
    want = str(r.get("expect_reason_contains") or "").strip()
    if not want:
        return False, "缺 expect_reason_contains —— 不声明期望的失败原因，就无法判断红对没红对"
    if want not in reason:
        return False, (f"红的原因与期望不符：期望含 {want!r}，实际 {reason[:80]!r} —— "
                       f"这正是 TC-D-002 的形状（红了，但因为别的原因）")
    if not str(r.get("produced_by") or "").strip():
        return False, "缺 produced_by —— 证据必须由 runner 产出，人手填的不算"
    return True, ""


def needs_from_sot(domain: str) -> dict[str, str]:
    """需自证的用例取自**用例 md（SoT）**，不取 manifest。

    2026-08-20 实测：原实现从 manifest 读 needs —— 把 manifest 砍到 3 条，
    「需自证」就从 8 变成 3，负控门禁被一行删除绕过。G5 早就避开了这个坑
    （它从用例 md 读），负控又踩了一次。同一个坑踩两次，说明「需求侧数据的
    唯一来源是用例 md」这条要写进门禁的共用逻辑，不能各自实现。
    """
    import importlib.util as u
    spec = u.spec_from_file_location("g", os.path.join(REPO_ROOT, "scripts", "qa-gates.py"))
    g = u.module_from_spec(spec)
    spec.loader.exec_module(g)
    return {cid: et for cid, et in (g.needs_automation_from_cases(domain) or {}).items()}


def check(domain: str) -> dict:
    mf = find_manifest(domain)
    needs: dict[str, str] = needs_from_sot(domain)
    waived: set[str] = set()
    if mf:
        try:
            with open(mf, encoding="utf-8") as fh:
                m = json.load(fh)
        except (OSError, json.JSONDecodeError):
            m = {}
        for w in m.get("automation_waivers") or []:
            if isinstance(w, dict):
                cid = w.get("case_id") or w.get("case") or w.get("id")
                if cid and w.get("reason") and w.get("approved_by"):
                    waived.add(str(cid))

    ledger = load_ledger(domain)
    proven: dict[str, list] = {}
    bad: list[str] = []
    for r in ledger.get("records") or []:
        ok, why = valid_record(r)
        cid = str((r or {}).get("case_id") or "?")
        if ok:
            proven.setdefault(cid, []).append(r)
        else:
            bad.append(f"{cid}: {why}")

    base = set(load_baseline().get(domain) or [])
    required = {c for c in needs if c not in waived}
    missing = sorted(required - set(proven) - base)
    grandfathered = sorted((required - set(proven)) & base)

    errors, warns = [], []
    for b in bad:
        errors.append(f"[NEG-CTRL] 台账里有无效记录 —— {b}")
    if missing:
        errors.append(
            f"[NEG-CTRL] {len(missing)}/{len(required)} 条自动化用例没有红灯自证 —— "
            f"断言只被证明「形式上指对了地方」，没被证明「行为坏掉时会红」。"
            f"跑 runner 的 --prove 模式产出证据，或登记豁免："
            f"{', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}")
    if grandfathered:
        warns.append(f"{len(grandfathered)} 条在存量基线内，本次不阻断（修一条从 baseline 删一条）")
    return {"domain": domain, "required": len(required), "proven": len(proven),
            "missing": missing, "grandfathered": grandfathered,
            "waived": len(waived), "errors": errors, "warns": warns}


def domains() -> list[str]:
    root = os.path.join(REPO_ROOT, "tests", "qa", "functional")
    if not os.path.isdir(root):
        return []
    return sorted(d for d in os.listdir(root)
                  if os.path.isdir(os.path.join(root, d)) and not d.startswith("_"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "baseline"])
    ap.add_argument("domain", nargs="?")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.cmd == "baseline":
        base = {}
        for d in domains():
            r = check(d)
            if r["missing"]:
                base[d] = r["missing"]
        os.makedirs(os.path.dirname(BASELINE), exist_ok=True)
        with open(BASELINE, "w", encoding="utf-8") as fh:
            json.dump({
                "_why": ("红灯自证的存量基线。2026-08-20 开启第 4 层时，存量自动化用例"
                         "一条都没有负控证据 —— 全部记进这里不阻断，只卡新增。"
                         "修一条从这里删一条，只能单调减少。"),
                "_generated": "2026-08-20",
                "baseline": base,
            }, fh, ensure_ascii=False, indent=2)
        total = sum(len(v) for v in base.values())
        print(f"[baseline] 记录 {total} 条（{len(base)} 个 domain）→ "
              f"{os.path.relpath(BASELINE, REPO_ROOT)}")
        return 0

    if not args.domain:
        sys.exit("[ERR] check 需要 domain")
    r = check(args.domain)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 1 if r["errors"] else 0
    print(f"--- 红灯自证 --- domain={r['domain']}")
    print(f"  需自证 {r['required']} 条 / 已自证 {r['proven']} 条"
          f" / 豁免 {r['waived']} / 存量基线内 {len(r['grandfathered'])}")
    for w in r["warns"]:
        print(f"  ⚠ {w}")
    for e in r["errors"]:
        print(f"  ❌ {e}")
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
