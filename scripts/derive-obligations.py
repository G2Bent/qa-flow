#!/usr/bin/env python3
"""
derive-obligations — 从 behavior-model 机械派生「必须覆盖的用例点」，并与实际用例对账。

解决的问题（2026-08-17 复盘）：
  原来「该测什么」靠人/agent 凭理解列举，lint 只能校验已写用例的**形式**，查不出
  **该写而没写的**。于是覆盖度是自我声明、不是可验证事实 → 缺口看不见 → 风险算不出来。

现在：
  behavior-model.yaml（只描述行为要素）
    → 机械派生 obligations（枚举档位/转换边、开关、数值域、容量上限、不变式）
    → 与 tests/qa/functional/<domain>/ 下的 case 行对账
    → 每条 obligation 落到 covered / waived / uncovered
    → uncovered > 0 时 exit 1（门禁）

派生规则：
  exclusive_enum   N 个静态态 + 转换边（full = N×(N-1)；representative = 每值各当一次源/目标）
  toggle           on / off / persist
  number_input     boundary_min / invalid_below_min / invalid_nonnumeric / empty
  capacity         at_limit / over_limit_frontend / over_limit_backend
  invariant        每条 1 个

覆盖判定（两种，任一命中即 covered）：
  1. 显式：case 行里出现 obligation id（OBL-xxx）或不变式 id（CON-xxx）
  2. 声明式匹配：model 里该 obligation 的 matches 规则全部命中
     - all: 关键词全部出现   - any: 任一出现   - scenario: 限定场景类型
     - behavior: true → case 必须断言运行时行为（推送/触发/收到/生效…），只验 UI 静态态不算

用法：
  python3 scripts/derive-obligations.py <domain> [--json] [--strict] [--out <md>]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 「断言了运行时行为」的信号词 —— 用于区分"验 UI 静态态"和"验真实行为"
# 拒测式豁免理由 —— 豁免是「这轮不做，理由是 X」，不是「不想做」。
# 2026-08-20 实测：用「就是不想写」把 3 条 obligation 全豁免，case-design 直接放行
# （0 覆盖 / 3 豁免 / uncovered 0 / exit 0）。豁免既无理由质量校验也无比例上限，
# 于是整个 obligation 门禁可以被合法地归零。
REFUSAL_REASON = re.compile(r"不想|懒|没时间|没空|以后再说|再说吧|TODO|待补|先跳过|忽略|无所谓|算了")
MIN_REASON_LEN = 12
STALE_WAIVER_DAYS = 90

BEHAVIOR_SIGNALS = re.compile(
    r"推送|触发|收到|未收|不收|投递|生效|demo-b\s*(?:到|发)|发出|下发|payload")


# ---------------------------------------------------------------------------
# 1. 派生
# ---------------------------------------------------------------------------

KNOWN_TOP_KEYS = {"feature", "jira", "controls", "effect_chains", "events",
                  "lifecycle_events", "invariants", "waivers", "notes"}
MODEL_ERRORS: list[str] = []


ENUM_TABLE_HDR = re.compile(r"\|\s*(枚举|值域|取值|枚举清单)\s*\|")


def reconcile_enums(domain: str, model: dict) -> list[str]:
    """需求里声明的枚举 ↔ 模型里声明的控件，逐条对账。

    2026-08-20 重做轮实证：同一份 demo-e 需求，我先后建了两次模型 —— 派生
    **22 条 vs 47 条**，差 2 倍。差的全是需求「枚举清单」里写了、模型里没建的控件
    （标签输入 3 值、时间格式 3 值、必填错误 4 形态、分页档位 5 值、排序 2 值）。
    obligation 机制能保证「建了模的要素一定有用例」，但保证不了「需求里的要素都建了模」——
    这是模型完整性的缺口，而它是可机械对账的：需求文档里的枚举表就是清单。

    匹配用双向子串（需求标签 ↔ 控件 id/name），够宽松以容忍措辞差异，
    又不会把无关项配上。对不上的报出来，让人补模型或显式说明为何不建模。
    """
    labels: list[str] = []
    base = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    for path in sorted(glob.glob(os.path.join(base, "**", "*.md"), recursive=True)):
        if not os.path.basename(path).startswith("00-"):
            continue
        rows = open(path, encoding="utf-8", errors="ignore").read().split("\n")
        in_enum = False
        for line in rows:
            if ENUM_TABLE_HDR.search(line):
                in_enum = True
                continue
            if in_enum:
                if not line.startswith("|"):
                    in_enum = False
                    continue
                cells = [c.strip() for c in line.strip("|").split("|")]
                if not cells or set(cells[0]) <= set("- :"):
                    continue
                lab = re.sub(r"[`\[\]]", "", cells[0]).strip()
                if lab and lab not in ("枚举", "值域", "取值"):
                    labels.append(lab)
    if not labels:
        return []

    declared = []
    for c in model.get("controls") or []:
        if isinstance(c, dict):
            declared.append(f"{c.get('id','')} {c.get('name','')}".strip())

    def bigrams(s: str) -> set[str]:
        return {s[i:i + 2] for i in range(len(s) - 1)}

    def matched(lab: str) -> bool:
        key = re.sub(r"\s+", "", lab).lower()
        if not key:
            return True
        kb = bigrams(key)
        for d in declared:
            dk = re.sub(r"\s+", "", d).lower()
            if key in dk or dk_contains(dk, key):
                return True
            # 二元组重叠 —— 容忍措辞差异（需求写「文件家族」、模型写「文件格式家族」），
            # 但不至于把无关项配上（阈值 0.5，实测原模型仍能报出 6 项真缺口）
            if kb and len(kb & bigrams(dk)) / len(kb) >= 0.5:
                return True
        return False

    def dk_contains(dk: str, key: str) -> bool:
        # 反向：控件名的任一中文/字母片段出现在枚举标签里
        for seg in re.split(r"[-_/、]", dk):
            if len(seg) >= 2 and seg in key:
                return True
        return False

    unmatched = [l for l in labels if not matched(l)]
    if not unmatched:
        return []
    return [f"需求「枚举清单」里的 {len(unmatched)}/{len(labels)} 项在 behavior-model 里"
            f"没有对应控件 —— 建了模的要素才会派生 obligation，没建模的要素**不会有任何用例**："
            + "、".join(unmatched[:8]) + ("…" if len(unmatched) > 8 else "")]


def derive(model: dict) -> list[dict]:
    obls: list[dict] = []
    # 未知顶层键必须报出来：实测把 controls 写成 toggles/number_inputs 时会被静默忽略，
    # 模型看起来填满了，实际派生 0 条 obligation。
    for k in sorted(set(model or {}) - KNOWN_TOP_KEYS):
        MODEL_ERRORS.append(f"未识别的顶层键 `{k}:` —— 控件一律写在 `controls:` 下并带 `kind:`"
                            f"（合法顶层键：{', '.join(sorted(KNOWN_TOP_KEYS))}）")
    for c in model.get("controls") or []:
        if not isinstance(c, dict) or "id" not in c or "kind" not in c:
            MODEL_ERRORS.append(f"controls 条目缺 id 或 kind：{c!r}")

    def add(oid, kind, desc, match_key=None, control=None, need_behavior=False):
        obls.append({
            "id": oid, "kind": kind, "desc": desc,
            "control": control, "match_key": match_key,
            "need_behavior": need_behavior,
        })

    for c in model.get("controls") or []:
        if not isinstance(c, dict) or "id" not in c or "kind" not in c:
            continue
        cid, kind, name = c["id"], c["kind"], c.get("name", c["id"])
        m = c.get("matches") or {}

        if kind == "exclusive_enum":
            values = c.get("values") or []
            labels = c.get("value_labels") or {}
            state_m = (m.get("state") or {})
            for v in values:
                add(f"OBL-{cid}-state-{v}", "enum_state",
                    f"{name} = {labels.get(v, v)} 时的行为正确",
                    match_key=("state", v), control=cid)

            mode = (c.get("transitions") or "full").lower()
            edges: list[tuple[str, str]] = []
            if mode == "full":
                edges = [(a, b) for a in values for b in values if a != b]
            elif mode == "representative":
                # 每个值至少当一次源、一次目标：环形串一遍即可满足
                edges = [(values[i], values[(i + 1) % len(values)]) for i in range(len(values))]
            for a, b in edges:
                add(f"OBL-{cid}-transition-{a}__{b}", "enum_transition",
                    f"{name}：{labels.get(a, a)} → {labels.get(b, b)} 切换后行为随之改变",
                    match_key=("transition", (a, b)), control=cid,
                    need_behavior=bool(m.get("transition_behavior")))

        elif kind == "variant_set":
            # 2026-08-20 用 某批量导入类需求 验证时发现的类型缺口：
            # 「5 个文件格式家族」是 N 个**互相独立的变体**，每个都要被验一次，
            # 但它们之间没有状态转换语义 —— 每个上传的文件是独立的，不存在
            # 「从 standard 切到 voicecomm」。硬套 exclusive_enum 会凭空派生出
            # N×(N-1) 条转换边，把 7 条假缺口混进风险清单（实测）。
            # 假缺口比没有缺口更糟：它让真缺口淹没在噪音里。
            labels = c.get("value_labels") or {}
            for v in c.get("values") or []:
                add(f"OBL-{cid}-variant-{v}", "variant",
                    f"{name} = {labels.get(v, v)} 时的行为正确",
                    match_key=("variant", v), control=cid,
                    need_behavior=bool((m.get("variant") or {}).get("behavior")))

        elif kind == "toggle":
            for k, desc in (("on", "打开后行为生效"), ("off", "关闭后行为不生效"),
                            ("persist", "勾选态保存并刷新回显")):
                add(f"OBL-{cid}-{k}", "toggle", f"{name}：{desc}",
                    match_key=("toggle", k), control=cid,
                    need_behavior=bool((m.get(k) or {}).get("behavior")))

        elif kind == "number_input":
            dom = c.get("domain") or {}
            items = []
            if dom.get("min") is not None:
                items += [
                    ("boundary_min", f"下界值（min={dom['min']}）可用"),
                    ("invalid_below_min", f"小于下界（< {dom['min']}）被拒且有明确提示"),
                ]
            # 2026-08-19 实测缺口：声明了 max 也只派生 min 侧，上界越界零覆盖。
            # 「只写正向 + 只验下界」是历史上反复漏测的形状，必须双侧都派生。
            if dom.get("max") is not None:
                items += [
                    ("boundary_max", f"上界值（max={dom['max']}）可用"),
                    ("invalid_above_max", f"大于上界（> {dom['max']}）被拒且有明确提示"),
                ]
            # source: derived 表示这个数不是用户敲进来的（如「文件行数」是解析得出的），
            # 「填非数字」「填空」这两类根本构造不出来 —— 派生它们只会制造假缺口。
            if (c.get("source") or "input") != "derived":
                items += [
                    ("invalid_nonnumeric", "非数字输入被拒且有明确提示"),
                    ("empty", "空值被拒且有明确提示"),
                ]
            for k, desc in items:
                add(f"OBL-{cid}-{k}", "number_input", f"{name}：{desc}",
                    match_key=("number", k), control=cid)

        elif kind == "capacity":
            lim, src = c.get("limit"), c.get("limit_source")
            for k, desc in (
                ("at_limit", f"到达上限 N={lim} 时正常可用"),
                ("over_limit_frontend", f"超出上限时前端拦截（拦截点须等于 {lim}）"),
                ("over_limit_backend", f"超出上限时后端同样拒绝（前端置灰≠后端拦住，limit_source={src}）"),
            ):
                add(f"OBL-{cid}-{k}", "capacity", f"{name}：{desc}",
                    match_key=("capacity", k), control=cid)

        else:
            print(f"  [warn] 未知控件类型 kind={kind}（control={cid}）—— 未派生 obligation")

    # ---- effect_chain：配置改完，运行时是否真的生效 ----
    # 2026-08 两个真实 bug 都是这一类：配置读模型完全正确，但运行时行为不变
    # （Specific→All 切换后其他 status 触发不了）。只验"落库正确"永远抓不到。
    for ch in model.get("effect_chains") or []:
        ctl = ch.get("control", "?")
        path_desc = " → ".join(ch.get("path") or [])
        add(f"OBL-{ctl}-effect-takes-effect", "effect_chain",
            f"{ctl}：配置变更后运行时行为真的改变（链路 {path_desc}）—— 落库正确 ≠ 行为正确",
            match_key=("effect", "takes_effect"), control=ctl, need_behavior=True)
        for layer in ch.get("cache") or []:
            add(f"OBL-{ctl}-effect-cache-{layer}", "effect_chain",
                f"{ctl}：缓存层 `{layer}` 在配置变更后失效/刷新（否则改了不生效）",
                match_key=("effect", f"cache:{layer}"), control=ctl, need_behavior=True)
        for consumer in (ch.get("path") or [])[1:]:
            add(f"OBL-{ctl}-effect-consumer-{consumer}", "effect_chain",
                f"{ctl}：消费方 `{consumer}` 读到的是变更后的值",
                match_key=("effect", f"consumer:{consumer}"), control=ctl)

    # ---- event_subscription：每个事件 × 订阅/未订阅 的双向验证 ----
    # 只验"订阅了能收到"是不够的；"没订阅不能收到"同样是契约（漏推和多推都是缺陷）
    for ev in model.get("events") or []:
        eid = ev["id"] if isinstance(ev, dict) else str(ev)
        name = (ev.get("name") if isinstance(ev, dict) else None) or eid
        add(f"OBL-event-{eid}-subscribed-delivered", "event_subscription",
            f"事件 {name}：订阅后必须收到推送",
            match_key=("event", (eid, "subscribed")), control=f"event:{eid}", need_behavior=True)
        add(f"OBL-event-{eid}-unsubscribed-not-delivered", "event_subscription",
            f"事件 {name}：未订阅时必须收不到推送",
            match_key=("event", (eid, "unsubscribed")), control=f"event:{eid}", need_behavior=True)

    # ---- lifecycle_events：只是「会发生」的事件，没有订阅语义 ----
    # 2026-08-20 用 重做轮验出的第二个类型缺口（第一个是 variant_set）：
    # `events:` 的语义是**可订阅**事件（订阅→收到 / 未订阅→收不到）。但
    # 「文件被导入并归档」「文件解析失败并隔离」是生命周期事件 —— 不存在「未订阅」。
    # 类型库缺这个槽位，人就会误用 events:，于是凭空派生出 4 条「未订阅→收不到」的
    # 假缺口。规律和 variant_set 完全一样：**缺槽位 → 误用 → 假缺口淹没真缺口**。
    for ev in model.get("lifecycle_events") or []:
        eid = ev["id"] if isinstance(ev, dict) else str(ev)
        name = (ev.get("name") if isinstance(ev, dict) else None) or eid
        add(f"OBL-lifecycle-{eid}-happens", "lifecycle",
            f"生命周期事件 {name}：发生时有可观测的结果（状态/落位/记录）",
            match_key=("lifecycle", (eid, "happens")), control=f"lifecycle:{eid}",
            need_behavior=True)
        add(f"OBL-lifecycle-{eid}-observable-on-failure", "lifecycle",
            f"生命周期事件 {name}：失败时结果同样可观测（不得静默无痕）",
            match_key=("lifecycle", (eid, "failure")), control=f"lifecycle:{eid}",
            need_behavior=True)

    for inv in model.get("invariants") or []:
        if not isinstance(inv, dict) or "id" not in inv or "text" not in inv:
            # 曾经这里直接 KeyError 抛 traceback，看不出是模型写错还是脚本坏了
            MODEL_ERRORS.append(f"invariants 条目缺 id 或 text（正确写法：- id: CON-xxx / text: 一句话约束）"
                                f"，实际收到：{inv!r}")
            continue
        add(f"OBL-{inv['id']}", "invariant", f"不变式：{inv['text']}",
            match_key=("invariant", inv["id"]), control=inv["id"])

    return obls


# ---------------------------------------------------------------------------
# 2. 读 case 行
# ---------------------------------------------------------------------------

DROPPED: list[tuple[str, int, int]] = []   # 列数不符被丢弃的用例行（用于报错，不允许静默）


def load_cases(domain: str) -> list[dict]:
    base = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    rows = []
    for path in sorted(glob.glob(os.path.join(base, "**", "*.md"), recursive=True)):
        if os.path.basename(path).startswith(("00-", "_")):
            continue
        text = open(path, encoding="utf-8").read()
        if "## 功能测试用例" not in text:
            continue
        for i, line in enumerate(text.split("\n"), 1):
            s = line.strip()
            if not s.startswith("| TC-"):
                continue
            if re.search(r"\[(SUPERSEDED|DEPRECATED)\b", s, re.I):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 9:
                # 2026-08-19 端到端实测的静默失败：列数不足的用例表被整体丢弃，
                # 于是 obligation 覆盖恒为 0/N 却没有任何提示，看上去像「用例没引用 OBL」。
                # 同一份文件 G1 用的是更宽松的解析（只要 `| TC-` 开头），两个门禁标准不一致。
                DROPPED.append((os.path.relpath(path, REPO_ROOT), i, len(cells)))
                continue
            rows.append({
                "id": cells[0], "scenario": cells[2], "text": s,
                "file": os.path.relpath(path, REPO_ROOT), "line": i,
            })
    return rows


# ---------------------------------------------------------------------------
# 3. 对账
# ---------------------------------------------------------------------------

def match_rule(model: dict, obl: dict) -> dict:
    """取出该 obligation 在 model 里声明的 matches 规则。"""
    key = obl["match_key"]
    if not key:
        return {}
    if obl["kind"] == "lifecycle":
        for ev in model.get("lifecycle_events") or []:
            if isinstance(ev, dict) and ev.get("id") == key[1][0]:
                return (ev.get("matches") or {}).get(key[1][1], {})
        return {}
    if obl["kind"] == "variant":
        for c in model.get("controls") or []:
            if isinstance(c, dict) and c.get("id") == obl["control"]:
                mv = (c.get("matches") or {}).get("variant") or {}
                # 支持逐值声明：matches.variant.<value>，否则用统一规则
                return mv.get(key[1], mv) if isinstance(mv, dict) else {}
        return {}
    if obl["kind"] == "invariant":
        return {"all": [key[1]]}          # 不变式靠 CON-id 显式引用
    if obl["kind"] == "effect_chain":
        for ch in model.get("effect_chains") or []:
            if ch.get("control") != obl["control"]:
                continue
            return (ch.get("matches") or {}).get(key[1], {})
        return {}
    if obl["kind"] == "event_subscription":
        eid, side = key[1]
        for ev in model.get("events") or []:
            if not isinstance(ev, dict) or ev.get("id") != eid:
                continue
            return (ev.get("matches") or {}).get(side, {})
        return {}
    for c in model.get("controls") or []:
        if c["id"] != obl["control"]:
            continue
        m = c.get("matches") or {}
        kind, sub = key
        if kind == "state":
            states = m.get("state") or {}
            if sub in states:
                return states[sub]
            # `_template` 支持：用 {value} 占位，避免枚举值多时手写 N 份规则
            tpl = states.get("_template")
            if tpl:
                return {k: ([w.replace("{value}", str(sub)) for w in v] if isinstance(v, list) else v)
                        for k, v in tpl.items()}
            return {}
        if kind == "transition":
            # 转换边：源与目标的标签都要出现
            labels = c.get("value_labels") or {}
            a, b = sub
            la, lb = labels.get(a, a), labels.get(b, b)
            return {"all": [la, lb]} if (la and lb) else {}
        if kind in ("toggle", "number", "capacity"):
            return m.get(sub, {})
    return {}


def covered_by(cases: list[dict], obl: dict, rule: dict) -> tuple[list[dict], str]:
    """返回 (命中的 case, 命中方式)。

    命中方式很重要：
      explicit —— case 行里直接写了 OBL-xxx / CON-xxx。**新需求应该一律用这种**，
                  零歧义、不会因为文案改动而失效。
      keyword  —— 靠 model 里声明的关键词规则匹配。只用于给存量需求补建模型时兜底；
                  规则写松了会假 covered、写紧了会假 uncovered，属于新的信任点。
    """
    hits: list[dict] = []
    via = "none"
    for cs in cases:
        t = cs["text"]
        # 1) 显式引用（优先）
        if obl["id"] in t or (obl["kind"] == "invariant" and obl["control"] in t):
            hits.append(cs)
            via = "explicit"
            continue
        # 2) 声明式关键词匹配（兜底）
        if not rule:
            continue
        if any(w not in t for w in (rule.get("all") or [])):
            continue
        anys = rule.get("any") or []
        if anys and not any(w in t for w in anys):
            continue
        if rule.get("scenario") and cs["scenario"] != rule["scenario"]:
            continue
        if (obl["need_behavior"] or rule.get("behavior")) and not BEHAVIOR_SIGNALS.search(t):
            continue
        hits.append(cs)
        if via == "none":
            via = "keyword"
    return hits, via



SCAFFOLD = """# behavior-model — <feature>
#
# 只描述「行为要素」，不写用例。必须覆盖的用例点由 scripts/derive-obligations.py 机械派生。
# 建模指南：tests/qa/_BEHAVIOR-MODEL-GUIDE.md
#
# 覆盖判定优先用「case 行里直接写 OBL-id」（零歧义）。matches 关键词规则只用于
# 给存量需求补建模型时兜底 —— 新需求请让 case 直接引用 OBL-id。

feature: <feature>
jira: <KEY-1234>

controls:
  # ---- 互斥档位（派生 N 个静态态 + 转换边；转换边是最容易漏的一类）----
  # - id: some-mode
  #   name: 中文名
  #   kind: exclusive_enum
  #   values: [a, b, c]
  #   transitions: full          # full = N×(N-1) 全覆盖；representative = 每值各当一次源/目标
  #   value_labels: {a: "UI 上的文案 A", b: "文案 B", c: "文案 C"}
  #   matches:
  #     transition_behavior: true   # 转换边必须验行为，只验 UI 展开/收起不算

  # ---- 开关（派生 on / off / persist）----
  # - id: some-toggle
  #   name: 中文名
  #   kind: toggle
  #   default: off

  # ---- 数值输入（派生 边界 / 越界 / 非数字 / 空值）----
  # - id: some-number
  #   name: 中文名
  #   kind: number_input
  #   domain: {min: 1, max: 100, unit: hour}

  # ---- 容量上限（派生 至上限 / 超限前端拦 / 超限后端拒）----
  # - id: some-limit
  #   name: 中文名
  #   kind: capacity
  #   limit: 15
  #   limit_source: backend       # 前端拦截点必须等于后端实际上限

# ---- 事件（每个事件派生 订阅→收到 / 未订阅→收不到 双向）----
# events:
#   - id: some_event
#     name: 中文名

# ---- 生效链路（配置→存储→消费方 + 缓存层）----
# 「落库正确 ≠ 行为正确」。配置读模型对、运行时不生效，是最贵的一类 bug。
# effect_chains:
#   - control: some-mode
#     path: [admin_ui, some_store, some_worker]
#     cache: [worker_in_memory]

# ---- 不变式（PRD/设计里的硬约束，每条派生 1 条 obligation）----
invariants: []
  # - id: CON-some-rule
  #   text: 一句话说清约束

# ---- 显式豁免：必须带理由 + 批准人 + 日期，否则门禁不放行 ----
waivers: []
"""


def scaffold(domain: str) -> int:
    d = os.path.join(REPO_ROOT, "tests", "qa", "functional", domain)
    if not os.path.isdir(d):
        print(f"[ERR] domain 目录不存在：{os.path.relpath(d, REPO_ROOT)}")
        return 2
    out = os.path.join(d, "00-behavior-model.yaml")
    if os.path.exists(out):
        print(f"[SKIP] 已存在，不覆盖：{os.path.relpath(out, REPO_ROOT)}")
        return 0
    open(out, "w", encoding="utf-8").write(SCAFFOLD.replace("<feature>", domain))
    print(f"[OK] 已生成脚手架：{os.path.relpath(out, REPO_ROOT)}")
    print("     按 tests/qa/_BEHAVIOR-MODEL-GUIDE.md 填写，再跑：")
    print(f"     python3 scripts/derive-obligations.py {domain}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="uncovered > 0 时 exit 1")
    ap.add_argument("--out", help="写出 markdown 覆盖报告")
    ap.add_argument("--init", action="store_true",
                    help="为该 domain 生成 behavior-model 脚手架（不覆盖已有文件）")
    args = ap.parse_args()

    if args.init:
        sys.exit(scaffold(args.domain))

    model_path = os.path.join(REPO_ROOT, "tests", "qa", "functional", args.domain, "00-behavior-model.yaml")
    if not os.path.exists(model_path):
        # 已发布需求显式豁免：回头给上了产线的需求补建模没价值。但要是一次有记录的
        # 决定，而不是让这些域永久 exit=2 —— 永久红会训练人忽略告警。
        ex = os.path.join(REPO_ROOT, ".agents", "skills", "qa-skill", "references",
                          "core", "behavior-model-exemptions.json")
        try:
            reason = (json.load(open(ex, encoding="utf-8")).get("exempt") or {}).get(args.domain)
        except Exception:
            reason = None
        if reason:
            print(f"[EXEMPT] {args.domain} 已显式豁免 behavior-model：{reason}")
            print("         obligation 层不启用，只由 G1–G5 守；新域一律要求建模。"
                  "要启用请从 behavior-model-exemptions.json 移除该域。")
            sys.exit(0)
        print(f"[ERR] 缺 behavior-model：{os.path.relpath(model_path, REPO_ROOT)}")
        sys.exit(2)
    model = yaml.safe_load(open(model_path, encoding="utf-8"))

    obls = derive(model)
    cases = load_cases(args.domain)
    hard: list[str] = list(MODEL_ERRORS) + reconcile_enums(args.domain, model)
    soft: list[str] = []
    if DROPPED:
        for rel, ln, ncol in DROPPED[:8]:
            hard.append(f"{rel}:{ln} 用例行只有 {ncol} 列（规范 ≥9 列），被丢弃 —— "
                        f"这类行不会参与 obligation 对账，覆盖率会假性偏低")
        if len(DROPPED) > 8:
            hard.append(f"...另有 {len(DROPPED)-8} 行同样被丢弃")
    waivers = {}
    for w in (model.get("waivers") or []):
        if not isinstance(w, dict) or not w.get("obligation"):
            hard.append(f"waivers 条目缺 obligation：{w!r}")
            continue
        reason = str(w.get("reason") or "").strip()
        if not reason or not w.get("approved_by"):
            hard.append(f"豁免 {w['obligation']} 缺 reason 或 approved_by，不生效")
            continue
        if REFUSAL_REASON.search(reason) or len(reason) < MIN_REASON_LEN:
            hard.append(f"豁免 {w['obligation']} 的理由不成立（拒测式或过短）：{reason!r} —— "
                        f"豁免是「这轮不做，因为 X」，不是「不做」；要说清阻塞原因与何时补")
            continue
        waivers[w["obligation"]] = w

    results = []
    for o in obls:
        rule = match_rule(model, o)
        hits, via = covered_by(cases, o, rule)
        if hits:
            state = "covered"
        elif o["id"] in waivers:
            state = "waived"
        else:
            state = "uncovered"
        results.append({**o, "state": state, "via": via,
                        "cases": [h["id"] for h in hits],
                        "waiver": waivers.get(o["id"])})

    n = len(results)
    cov = [r for r in results if r["state"] == "covered"]
    wav = [r for r in results if r["state"] == "waived"]
    unc = [r for r in results if r["state"] == "uncovered"]

    # 豁免比例：全靠豁免通过 = 这轮根本没有用例覆盖，门禁被合法归零。
    if n and not cov and wav:
        hard.append(f"{len(wav)}/{n} 条 obligation **全部靠豁免**通过、零用例覆盖 —— "
                    f"这不是「有风险地交付」，是「没测」。豁免是少数例外，不是通过方式")
    elif n and len(wav) * 100 // n > 30:
        soft.append(f"豁免占比 {len(wav)}/{n} = {len(wav)*100//n}%（>30%）—— "
                    f"覆盖率数字会显著失真，交付时必须把豁免清单一起交给 PM 判断")
    # 陈旧豁免：三个月没复查的豁免就是永久债
    import datetime as _dt
    for r in wav:
        d = str((r.get("waiver") or {}).get("date") or "")
        try:
            age = (_dt.date.today() - _dt.date.fromisoformat(d)).days
        except ValueError:
            soft.append(f"豁免 {r['id']} 的 date 不是 ISO 日期：{d!r}，无法判断是否陈旧")
            continue
        if age > STALE_WAIVER_DAYS:
            soft.append(f"豁免 {r['id']} 已 {age} 天未复查（>{STALE_WAIVER_DAYS} 天）—— "
                        f"该补用例还是该改需求？")

    if args.json:
        print(json.dumps({"domain": args.domain, "total": n, "covered": len(cov),
                          "waived": len(wav), "uncovered": len(unc),
                          "model_errors": hard,
                          "results": results}, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"--- derive-obligations --- domain={args.domain}")
        if hard:
            print("  ❌ 模型/用例表结构错误（必须先修，否则覆盖率不可信）：")
            for h in hard:
                print(f"    - {h}")
        for s_ in soft:
            print(f"  ⚠ {s_}")
        print(f"  obligations {n} | covered {len(cov)} | waived {len(wav)} | uncovered {len(unc)}")
        kw = [r for r in cov if r["via"] == "keyword"]
        print(f"  覆盖率 {len(cov)}/{n} = {len(cov)*100//n if n else 0}%（豁免不计入覆盖）")
        if kw:
            print(f"  ⚠ 其中 {len(kw)} 条靠关键词规则判定（非 case 显式引用 OBL-id）——"
                  f"文案一改就可能失效，新需求请让 case 直接写 OBL-id")
        if unc:
            print("\n  ❌ 未覆盖（门禁不放行）：")
            for r in unc:
                print(f"    [{r['kind']}] {r['id']}")
                print(f"        {r['desc']}")
        if wav:
            print("\n  ⏸ 已豁免：")
            for r in wav:
                w = r["waiver"]
                print(f"    {r['id']} — {w['reason']}（{w['approved_by']} {w['date']}）")

    if args.out:
        lines = [f"# 覆盖报告 — {args.domain}", "",
                 f"> 由 `scripts/derive-obligations.py` 从 `00-behavior-model.yaml` 机械派生并对账生成。",
                 f"> obligations **{n}** ｜ covered **{len(cov)}** ｜ waived **{len(wav)}** ｜ **uncovered {len(unc)}**", "",
                 "## 未覆盖（风险清单）", ""]
        if unc:
            lines += ["| obligation | 类型 | 说明 |", "|---|---|---|"]
            lines += [f"| `{r['id']}` | {r['kind']} | {r['desc']} |" for r in unc]
        else:
            lines.append("无 ✅")
        lines += ["", "## 已豁免", ""]
        if wav:
            lines += ["| obligation | 理由 | 批准人 | 日期 |", "|---|---|---|---|"]
            lines += [f"| `{r['id']}` | {r['waiver']['reason']} | {r['waiver']['approved_by']} | {r['waiver']['date']} |" for r in wav]
        else:
            lines.append("无")
        lines += ["", "## 已覆盖", "",
                  "> `via=keyword` 表示靠关键词规则判定、不是 case 显式引用 OBL-id —— 文案一改就可能失效。",
                  "", "| obligation | 类型 | via | 命中 case |", "|---|---|---|---|"]
        lines += [f"| `{r['id']}` | {r['kind']} | {r['via']} | {', '.join(r['cases'][:6])}{' …' if len(r['cases'])>6 else ''} |" for r in cov]
        out = os.path.join(REPO_ROOT, args.out) if not os.path.isabs(args.out) else args.out
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        # --json 模式下报告路径打到 stderr，避免污染可解析的 stdout
        print(f"\n  报告: {os.path.relpath(out, REPO_ROOT)}",
              file=sys.stderr if args.json else sys.stdout)

    # 结构错误无论是否 --strict 都要挂：覆盖率在这种状态下不可信，
    # 静默返回 0 会让门禁读到一个假的 100%/0%。
    if hard:
        sys.exit(2)
    if args.strict and unc:
        sys.exit(1)


if __name__ == "__main__":
    main()
